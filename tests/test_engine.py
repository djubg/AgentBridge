import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from agentbridge.benchmark import run_benchmark
from agentbridge.engine import Engine
from agentbridge.files import file_metadata
from agentbridge.store import BridgeError, Store
from agentbridge.workflows import validate_metadata_workflow


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="agentbridge-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "autorisé"
        self.root.mkdir()
        (self.root / "élément.txt").write_bytes(b"abc")
        (self.root / "notes.md").write_bytes(b"xyz")
        self.nested = self.root / "dossier"
        self.nested.mkdir()
        (self.nested / "notes.txt").write_bytes(b"123")
        self.store = Store(Path(self.tmp.name) / "state.sqlite3")
        self.root_id = self.store.grant("codex", self.root)
        self.engine = Engine(self.store, "codex")

    def page(self, **kwargs):
        options = dict(root_id=self.root_id, relative=".", pattern="*.txt", recursive=True,
                       limit=1, cursor=None, fresh=False) | kwargs
        return self.engine.call("search_files", **options)

    def test_permission_and_metadata(self):
        self.assertEqual(self.engine.call("file_metadata", root_id=self.root_id, path="élément.txt").data["size_bytes"], 3)
        cursor = Engine(self.store, "cursor")
        self.assertEqual(cursor.call("allowed_roots").data["roots"], [])
        self.assertFalse(cursor.call("file_metadata", root_id=self.root_id, path="élément.txt").ok)
        for path in ("../state.sqlite3", "dossier/../élément.txt", "C:/windows", "\\\\server\\share", "élément.txt:secret"):
            with self.subTest(path=path):
                self.assertFalse(self.engine.call("file_metadata", root_id=self.root_id, path=path).ok)
        self.store.revoke(self.root_id)
        self.assertFalse(self.page().ok)

    def test_junction_or_symlink_not_followed(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "private.txt").touch()
        link = self.root / "link"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        self.assertFalse(self.engine.call("file_metadata", root_id=self.root_id, path="link/private.txt").ok)
        result = self.page(limit=20)
        self.assertTrue(result.ok)
        self.assertEqual(result.data["excluded_links"], 1)
        self.assertEqual(result.data["total"], 2)

    def test_cache_filter_pagination_and_invalidation(self):
        first = self.page()
        self.assertTrue(first.ok)
        self.assertFalse(first.cache_hit)
        self.assertEqual(first.data["total"], 2)
        cursor = first.data["next_cursor"]
        second = self.page(cursor=cursor)
        self.assertTrue(second.cache_hit)
        self.assertIsNone(second.data["next_cursor"])
        self.assertNotEqual(first.data["items"], second.data["items"])
        (self.root / "new.txt").touch()
        self.assertFalse(self.page(cursor=cursor, fresh=True).ok)
        self.store.clear_cache()
        self.assertFalse(self.page().cache_hit)
        self.assertEqual(self.page().data["total"], 3)
        self.store.set_option("compact", False)
        verbose = self.page(limit=12)
        self.store.set_option("compact", True)
        compact = self.page(limit=12)
        self.assertEqual(json.loads(verbose.text), json.loads(compact.text))
        self.assertLess(len(compact.text), len(verbose.text))

    def test_scan_does_not_open_ambiguous_names(self):
        class Entry:
            name = "dossier. "

            def stat(self, **kwargs):
                raise AssertionError("L’entrée ambiguë ne doit pas être ouverte")

        from contextlib import nullcontext

        with patch("agentbridge.files.os.scandir", return_value=nullcontext([Entry()])):
            result = self.page()
        self.assertTrue(result.ok)
        self.assertEqual(result.data["excluded_names"], 1)
        self.assertEqual(result.data["items"], [])

    def test_pause_revoke_and_delete_during_call(self):
        self.page()
        with patch("agentbridge.engine.file_metadata", side_effect=lambda *_: self.store.revoke(self.root_id) or {"size_bytes": 3}):
            result = self.engine.call("file_metadata", root_id=self.root_id, path="élément.txt")
        self.assertFalse(result.ok)
        self.assertNotIn("size_bytes", result.data)
        self.store.set_option("paused", True)
        self.assertTrue(self.engine.call("status").data["paused"])
        self.assertFalse(self.engine.call("allowed_roots").ok)
        self.store.set_option("paused", False)
        self.store.set_option("enabled_codex", False)
        self.assertFalse(self.engine.call("allowed_roots").ok)
        self.store.set_option("enabled_codex", True)
        self.root_id = self.store.grant("codex", self.root)
        with patch("agentbridge.engine.file_metadata", side_effect=lambda *_: self.store.erase_history() or {"size_bytes": 3}):
            result = self.engine.call("file_metadata", root_id=self.root_id, path="élément.txt")
        self.assertFalse(result.ok)
        self.assertEqual(self.store.metrics()["calls"], 0)
        self.assertEqual(len(self.store.grants()), 1)

    def test_learning_uses_complete_distinct_tasks(self):
        def workflow(success):
            task_id = self.engine.call("task_open").data["task_id"]
            self.page(task_id=task_id)
            self.engine.call("file_metadata", root_id=self.root_id, path="élément.txt", task_id=task_id)
            close = self.engine.call("task_close", task_id=task_id, success=success, retries=None)
            self.assertTrue(close.ok)
            return task_id

        task_id = workflow(False)
        workflow(True)
        self.store.set_option("learning", False)
        workflow(True)
        self.store.set_option("learning", True)
        self.assertEqual(self.store.suggestions(), [])
        workflow(True)
        self.assertEqual(self.store.suggestions()[0]["occurrences"], 2)
        self.assertFalse(self.engine.call("task_close", task_id=task_id, success=True, retries=None).ok)
        self.assertIsNone(self.store.metrics()["retries"])
        self.store.erase_history()
        self.assertEqual(self.store.suggestions(), [])

    def test_learning_keeps_workflow_in_the_observed_sequence(self):
        self.store.set_workflow_validated("codex", True)
        for path in ("absent.txt", "élément.txt"):
            for _ in range(2):
                task_id = self.engine.call("task_open").data["task_id"]
                self.page(task_id=task_id)
                self.engine.call("run_workflow", root_id=self.root_id, paths=[path], task_id=task_id)
                self.engine.call("file_metadata", root_id=self.root_id, path="élément.txt", task_id=task_id)
                self.engine.call("task_close", task_id=task_id, success=True, retries=None)
        suggestions = {(row["tool"], row["next_tool"]): row["occurrences"] for row in self.store.suggestions()}
        self.assertEqual(suggestions, {("search_files", "run_workflow"): 2, ("run_workflow", "file_metadata"): 2})

    def test_batch_preserves_each_error(self):
        reply = self.engine.call("batch_metadata", root_id=self.root_id, paths=["élément.txt", "absent.txt"])
        self.assertFalse(reply.ok)
        self.assertEqual(reply.data["errors"], 1)
        self.assertEqual(reply.data["items"][0]["size_bytes"], 3)
        self.assertIn("error", reply.data["items"][1])

    def test_workflow_requires_validation_for_its_profile_and_root(self):
        paths = ["élément.txt"]
        self.assertFalse(self.engine.call("run_workflow", root_id=self.root_id, paths=paths).ok)
        revision = self.store.settings()["revision"]
        with patch("agentbridge.workflows.validate_metadata_workflow", side_effect=BridgeError("Échec simulé")):
            with self.assertRaises(BridgeError):
                self.store.set_workflow_validated("codex", True)
        self.assertFalse(self.store.workflow_validated("codex"))
        self.assertEqual(self.store.settings()["revision"], revision)

        self.store.set_workflow_validated("codex", True)
        self.assertTrue(Store(self.store.path).workflow_validated("codex"))
        self.assertTrue(self.engine.call("suggest_workflows").data["workflow"]["validated"])
        self.assertEqual(self.store.settings()["revision"], revision + 1)
        self.assertTrue(self.engine.call("run_workflow", root_id=self.root_id, paths=paths).ok)
        claude = Engine(self.store, "claude")
        claude_root = self.store.grant("claude", self.root)
        self.assertFalse(self.store.workflow_validated("claude"))
        self.assertFalse(claude.call("run_workflow", root_id=claude_root, paths=paths).ok)
        self.assertFalse(self.engine.call("run_workflow", root_id=claude_root, paths=paths).ok)
        self.store.set_workflow_validated("codex", False)
        self.assertFalse(self.engine.call("run_workflow", root_id=self.root_id, paths=paths).ok)

    def test_workflow_retries_only_failed_items_and_records_retries(self):
        self.store.set_workflow_validated("codex", True)
        task_id = self.engine.call("task_open").data["task_id"]
        paths = ["notes.md", "élément.txt", "absent.txt"]
        initial = {"items": [file_metadata(self.root, paths[0]),
                             {"path": paths[1], "error": "Indisponible au premier passage."},
                             {"path": paths[2], "error": "Introuvable."}]}
        with (patch("agentbridge.workflows.batch_metadata", return_value=initial),
              patch("agentbridge.workflows.file_metadata", wraps=file_metadata) as individual):
            reply = self.engine.call("run_workflow", root_id=self.root_id, paths=paths, task_id=task_id)

        self.assertFalse(reply.ok)
        self.assertEqual(reply.data["workflow_id"], "metadata_batch_v1")
        self.assertEqual((reply.data["initial_errors"], reply.data["retries"], reply.data["errors"]), (2, 2, 1))
        self.assertEqual([call.args[1] for call in individual.call_args_list], paths[1:])
        self.assertEqual([item["path"] for item in reply.data["items"]], paths)
        self.assertEqual(reply.data["items"][1]["size_bytes"], 3)
        self.assertIn("error", reply.data["items"][2])
        journal = self.store.recent_calls()[0]
        self.assertEqual((journal["tool"], journal["task"], journal["workflow_retries"]), ("run_workflow", task_id, 2))
        self.assertNotIn("absent.txt", str(dict(journal)))
        self.assertEqual(self.store.metrics()["workflow_retries"], 2)
        self.assertIsNone(self.store.metrics()["retries"])

    def test_workflow_recovers_a_failed_batch_with_individual_reads(self):
        self.store.set_workflow_validated("codex", True)
        with patch("agentbridge.workflows.batch_metadata", side_effect=OSError):
            reply = self.engine.call("run_workflow", root_id=self.root_id, paths=["notes.md", "dossier/notes.txt"])
        self.assertTrue(reply.ok)
        self.assertEqual((reply.data["retries"], reply.data["errors"]), (2, 0))

    def test_workflow_revocation_stops_fallback_before_next_read(self):
        self.store.set_workflow_validated("codex", True)

        def revoke_during_batch(*_):
            self.store.revoke(self.root_id)
            return {"items": [{"path": "notes.md", "error": "Lecture interrompue."}]}

        with (patch("agentbridge.workflows.batch_metadata", side_effect=revoke_during_batch),
              patch("agentbridge.workflows.file_metadata") as individual):
            reply = self.engine.call("run_workflow", root_id=self.root_id, paths=["notes.md"])
        individual.assert_not_called()
        self.assertFalse(reply.ok)
        self.assertNotIn("items", reply.data)
        self.assertEqual(self.store.metrics()["calls"], 0)


class WorkflowValidationTest(unittest.TestCase):
    def test_workflow_validation_compares_two_fictitious_directories(self):
        from agentbridge.workflows import run_metadata_workflow

        with patch("agentbridge.workflows.run_metadata_workflow", wraps=run_metadata_workflow) as run:
            validate_metadata_workflow()
        self.assertEqual(run.call_count, 2)
        self.assertNotEqual(run.call_args_list[0].args[0], run.call_args_list[1].args[0])

    def test_existing_journal_survives_adding_workflow_retry_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE calls (
                        id INTEGER PRIMARY KEY, at REAL NOT NULL, client TEXT NOT NULL,
                        tool TEXT NOT NULL, task TEXT, ok INTEGER NOT NULL, ms REAL NOT NULL,
                        bytes INTEGER NOT NULL, format_bytes_saved INTEGER NOT NULL,
                        cache_hit INTEGER NOT NULL, learning INTEGER NOT NULL
                    );
                    INSERT INTO calls VALUES (1, 0, 'codex', 'status', NULL, 1, 1, 2, 0, 0, 1);
                """)
            store = Store(path)
            self.assertEqual(store.recent_calls()[0]["tool"], "status")
            self.assertEqual(store.metrics()["workflow_retries"], 0)
            self.assertFalse(store.workflow_validated("codex"))


class BenchmarkTest(unittest.TestCase):
    def test_two_variants_produce_same_results(self):
        report = run_benchmark(repetitions=3)
        self.assertTrue(report["same_results"])
        self.assertEqual(report["baseline"]["successful_tasks"], 3)
        self.assertEqual(report["optimized"]["successful_tasks"], 3)
        self.assertLess(report["optimized"]["tool_calls"], report["baseline"]["tool_calls"])
        self.assertLess(report["optimized"]["tool_text_bytes"], report["baseline"]["tool_text_bytes"])
        self.assertIsNone(report["optimized"]["cost_per_successful_task"])
