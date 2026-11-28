import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agentbridge.engine import Engine
from agentbridge.store import BridgeError, Store


class SnapshotTests(unittest.TestCase):
    def test_changes_survive_reconnect_and_pages_are_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            sample = base / "files"
            sample.mkdir()
            for name in ("gone.txt", "modified.txt", "unchanged.txt"):
                (sample / name).write_bytes(b"a")
            store = Store(base / "state.sqlite3")
            root_id = store.grant("codex", sample)
            arguments = {"root_id": root_id, "path": "."}
            command = StdioServerParameters(command=sys.executable, cwd=base, env=os.environ.copy(),
                                            args=["-m", "agentbridge", "--db", str(store.path), "mcp", "--client", "codex"])

            async def exercise():
                async def call(client, **kwargs):
                    reply = await client.call_tool("compare_metadata", arguments | kwargs)
                    self.assertFalse(reply.isError)
                    return json.loads(reply.content[0].text)

                with anyio.fail_after(25):
                    async with stdio_client(command) as (reader, writer), ClientSession(reader, writer) as client:
                        await client.initialize()
                        baseline = await call(client)
                        self.assertTrue(baseline["baseline_created"])
                        self.assertEqual(baseline["files"], 3)
                    (sample / "gone.txt").unlink()
                    (sample / "modified.txt").write_bytes(b"longer")
                    (sample / "added.txt").touch()
                    async with stdio_client(command) as (reader, writer), ClientSession(reader, writer) as client:
                        await client.initialize()
                        delta = await call(client, limit=1)
                        self.assertEqual(delta["counts"], {"added": 1, "modified": 1, "removed": 1})
                        self.assertEqual(delta["items"], [{"path": "added.txt", "change": "added"}])
                        (sample / "later.txt").touch()
                        rest = await call(client, cursor=delta["next_cursor"])
                        self.assertEqual(rest["items"], [{"path": "gone.txt", "change": "removed"},
                                                         {"path": "modified.txt", "change": "modified"}])
                        self.assertIsNone(rest["next_cursor"])
                        full = await call(client, view="full")
                        self.assertEqual([item["path"] for item in full["items"]],
                                         ["added.txt", "modified.txt", "unchanged.txt"])
                        self.assertEqual(full["items"][1]["size_bytes"], 6)
                        self.assertEqual((await call(client))["items"], [{"path": "later.txt", "change": "added"}])
                        self.assertTrue((await client.call_tool("compare_metadata", arguments | {"cursor": delta["next_cursor"]})).isError)
                        store.revoke(root_id)
                        self.assertTrue((await client.call_tool("compare_metadata", arguments)).isError)
                    with store.connection() as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 0)

            anyio.run(exercise)

    def test_workspace_revocation_during_call_never_records_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory)
            store = Store(sample / "state.sqlite3")
            store.set_auto_workspace_enabled("codex", True)

            def revoked(_):
                raise BridgeError("Dossier révoqué.")

            result = Engine(store, "codex").call("compare_metadata", root_id=-1, path=".", view="changes",
                                                 limit=30, cursor=None, workspace_roots={-1: sample},
                                                 workspace_revision=store.settings()["revision"], require_workspace=revoked)
            self.assertFalse(result.ok)
            with store.connection() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 0)
