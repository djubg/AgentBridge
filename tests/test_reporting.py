import codecs
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agentbridge.benchmark import run_benchmark
from agentbridge.engine import Engine
from agentbridge.reporting import _check_destination, export_benchmark, export_snapshot, export_tasks, list_snapshots
from agentbridge.store import Store


class ReportingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.store = Store(self.folder / "state.sqlite3")
        self.output = self.folder / "mesures.csv"

    def read_report(self):
        self.assertTrue(self.output.read_bytes().startswith(codecs.BOM_UTF8))
        with self.output.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter=";")
            return reader.fieldnames, list(reader)

    def test_exports_legacy_and_open_tasks_without_internal_data(self):
        start = 1700000000
        with self.store.connection() as db:
            db.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?)", [
                ("private-task-one", "codex", start, start + 1.25, 1, 0),
                ("private-task-two", "claude", start + 2, None, None, None),
                ("private-task-three", "=private-client", start + 3, start + 4, None, None),
                ("private-task-four", "cursor", start + 5, start + 6, 0, 2),
            ])
            db.executemany("""INSERT INTO calls(at,client,tool,task,ok,ms,bytes,format_bytes_saved,cache_hit,learning)
                              VALUES (?,?,?,?,?,?,?,?,?,?)""", [
                (start, "codex", "=private-payload", "private-task-one", 1, 5, 80, 10, 1, 1),
                (start, "codex", "private-token", "private-task-one", 0, 7, 60, 20, 0, 1),
                (start, "claude", "private-foreign-call", "private-task-one", 1, 5, 160, 40, 1, 1),
                (start, "codex", "private-untracked-call", None, 0, 7, 200, 10, 0, 1),
            ])
            db.execute("UPDATE calls SET workflow_retries=2 WHERE tool='=private-payload'")
            db.execute("INSERT INTO grants(client,path) VALUES (?,?)", ("codex", r"C:\private-folder"))

        self.assertEqual(export_tasks(self.store, self.output), 4)
        header, rows = self.read_report()
        self.assertEqual(rows[0], {
            "profil": "Codex", "état": "réussie", "début_utc": "2023-11-14T22:13:20.000+00:00",
            "fin_utc": "2023-11-14T22:13:21.250+00:00", "durée_secondes": "1,25", "appels": "2",
            "erreurs": "1", "reprises_déclarées": "0", "reprises_workflow": "2", "octets_texte": "140",
            "octets_format_économisés": "30", "accès_cache": "1",
        })
        opened = rows[1]
        self.assertEqual((opened["profil"], opened["état"], opened["fin_utc"], opened["durée_secondes"]),
                         ("Claude Desktop", "ouverte", "", ""))
        self.assertEqual((opened["appels"], opened["octets_texte"], opened["reprises_déclarées"]), ("0", "0", ""))
        self.assertEqual(opened["reprises_workflow"], "0")
        self.assertEqual((rows[2]["profil"], rows[2]["état"], rows[2]["reprises_déclarées"]), ("", "clôturée", ""))
        self.assertEqual((rows[3]["profil"], rows[3]["état"], rows[3]["reprises_déclarées"]), ("Cursor", "échouée", "2"))
        self.assertEqual(len(header), 12)
        self.assertNotIn("private-", self.output.read_text(encoding="utf-8-sig"))

    def test_empty_reports_keep_the_header(self):
        self.assertEqual(export_tasks(self.store, self.output), 0)
        columns, rows = self.read_report()
        self.assertEqual((columns[0], rows), ("profil", []))
        self.assertEqual(export_benchmark({}, self.output), 0)
        columns, rows = self.read_report()
        self.assertEqual((columns[0], rows), ("variante", []))

    def test_benchmark_exports_only_supported_measurements(self):
        report = run_benchmark(repetitions=2)
        report["optimized"]["argument"] = r"C:\private-path"
        report["optimized"]["cost_per_successful_task"] = "=private-secret"
        report["optimized"]["local_total_ms"] = 12.5
        report["optimized"]["tokens"] = 0
        self.assertEqual(export_benchmark(report, self.output), 2)
        _, rows = self.read_report()
        self.assertEqual([row["variante"] for row in rows], ["référence", "optimisée"])
        self.assertEqual([row["résultats_identiques"] for row in rows], ["oui", "oui"])
        self.assertEqual([row["tâches_réussies"] for row in rows], ["2", "2"])
        self.assertEqual([row["tokens"] for row in rows], ["", "0"])
        self.assertEqual([row["coût_par_tâche_réussie"] for row in rows], ["", ""])
        self.assertEqual(rows[1]["temps_local_total_ms"], "12,5")
        self.assertNotIn("private-", self.output.read_text(encoding="utf-8-sig"))

    def test_validates_destination_and_never_replaces_a_database(self):
        database = Store(self.folder / "database.csv")
        original = database.path.read_bytes()
        with self.assertRaises(ValueError):
            export_tasks(database, database.path)
        with self.assertRaises(ValueError):
            export_benchmark({}, database.path)
        with self.assertRaises(ValueError):
            export_tasks(self.store, self.folder / "output.txt")
        self.assertEqual(database.path.read_bytes(), original)

    def test_failed_replacement_preserves_existing_csv(self):
        self.output.write_bytes(b"previous report")
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                export_tasks(self.store, self.output)
        self.assertEqual(self.output.read_bytes(), b"previous report")
        self.assertEqual(list(self.folder.glob(".agentbridge-*.tmp")), [])

    def test_exports_one_saved_snapshot_and_its_changes(self):
        folder = self.folder / "workspace"
        scope = folder / "notes"
        scope.mkdir(parents=True)
        (scope / "gone.csv").touch()
        (scope / "changed.csv").touch()
        grant = self.store.grant("claude", folder)
        engine = Engine(self.store, "claude")
        arguments = {"root_id": grant, "path": "notes", "view": "changes", "limit": 100, "cursor": None}
        self.assertTrue(engine.call("compare_metadata", **arguments).ok)
        (legacy,) = list_snapshots(self.store)
        with self.store.connection() as db:
            db.execute("UPDATE snapshots SET data=json_remove(data, '$.folder')")
        self.assertIsNone(list_snapshots(self.store)[0]["folder"])
        self.assertEqual(export_snapshot(self.store, "claude", legacy["tag"], "full", self.output), 2)

        (scope / "gone.csv").unlink()
        (scope / "changed.csv").write_bytes(b"changed")
        (scope / "new.csv").touch()
        self.assertTrue(engine.call("compare_metadata", **arguments).ok)
        (current,) = list_snapshots(self.store)
        self.assertEqual(current["folder"], "workspace/notes")
        with self.assertRaises(ValueError):
            export_snapshot(self.store, "claude", legacy["tag"], "changes", self.output)
        with self.assertRaises(ValueError):
            export_snapshot(self.store, "codex", current["tag"], "changes", self.output)

        self.assertEqual(export_snapshot(self.store, "claude", current["tag"], "changes", self.output), 3)
        _, changes = self.read_report()
        self.assertEqual(changes, [
            {"chemin_relatif": "notes/changed.csv", "changement": "modified"},
            {"chemin_relatif": "notes/gone.csv", "changement": "removed"},
            {"chemin_relatif": "notes/new.csv", "changement": "added"},
        ])
        self.assertEqual(export_snapshot(self.store, "claude", current["tag"], "full", self.output), 2)
        self.assertEqual(self.read_report()[1][0]["taille_octets"], "7")
        self.assertNotIn(str(self.folder), self.output.read_text(encoding="utf-8-sig"))

        previous_csv = self.output.read_bytes()

        def revoke_before_publish(path, database):
            _check_destination(path, database)
            if list(self.folder.glob(".agentbridge-*.tmp")):
                self.store.revoke(grant)

        with patch("agentbridge.reporting._check_destination", side_effect=revoke_before_publish):
            with self.assertRaises(ValueError):
                export_snapshot(self.store, "claude", current["tag"], "changes", self.output)
        self.assertEqual(self.output.read_bytes(), previous_csv)
        self.assertEqual(list_snapshots(self.store), [])
        with self.assertRaises(ValueError):
            export_snapshot(self.store, "claude", current["tag"], "full", self.output)

    def test_csv_does_not_run_a_filename_as_a_formula(self):
        folder = self.folder / "workspace"
        folder.mkdir()
        (folder / "=1+1.csv").touch()
        grant = self.store.grant("codex", folder)
        result = Engine(self.store, "codex").call("compare_metadata", root_id=grant, path=".", view="full",
                                                  limit=100, cursor=None)
        self.assertTrue(result.ok)
        (snapshot,) = list_snapshots(self.store)
        export_snapshot(self.store, "codex", snapshot["tag"], "full", self.output)
        self.assertEqual(self.read_report()[1][0]["chemin_relatif"], "'=1+1.csv")


if __name__ == "__main__":
    unittest.main()
