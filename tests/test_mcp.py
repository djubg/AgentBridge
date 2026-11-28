import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agentbridge.connection import launch_command
from agentbridge.probe import ProbeError, probe_local
from agentbridge.store import Store


class McpTest(unittest.TestCase):
    def test_claude_no_roots_capability_is_observed_at_catalog_without_tool_call(self):
        with tempfile.TemporaryDirectory(prefix="agentbridge-mcp-claude-") as temporary:
            base = Path(temporary)
            store = Store(base / "state.sqlite3")
            store.set_auto_workspace_enabled("claude", True)
            params = StdioServerParameters(command=sys.executable, cwd=base, env=os.environ.copy(),
                                           args=["-m", "agentbridge", "--db", str(store.path), "mcp", "--client", "claude"])
            with store.connection() as db:
                # Older processes insert without naming the columns.
                db.execute("INSERT INTO sessions VALUES ('legacy', 'claude', ?)", (time.time(),))

            async def inspect():
                with anyio.fail_after(20):
                    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
                        await client.initialize()
                        await client.list_tools()
                        states = store.active_session_diagnostics()["claude"]
                        self.assertEqual(states, {"pending": 1, "unsupported": 1})
                        self.assertEqual(store.metrics()["calls"], 0)
                        self.assertEqual(store.grant_counts(), {})
                    self.assertEqual(store.active_session_diagnostics(), {"claude": {"pending": 1}})

            anyio.run(inspect)

    def test_local_diagnostic_exercises_and_removes_its_temporary_server(self):
        with patch("agentbridge.probe.launch_command", wraps=launch_command) as launch:
            self.assertEqual(probe_local("cursor"), 11)
        database, profile = launch.call_args.args
        self.assertEqual(profile, "cursor")
        self.assertFalse(database.parent.exists())

    def test_local_diagnostic_identifies_missing_packaged_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "AgentBridgeMcp.exe"
            with patch("agentbridge.probe.launch_command", return_value=[str(missing)]):
                with self.assertRaisesRegex(ProbeError, "introuvable"):
                    probe_local("codex")

    def test_workflow_can_be_validated_and_revoked_while_stdio_is_open(self):
        with tempfile.TemporaryDirectory(prefix="agentbridge-mcp-workflow-") as directory:
            base = Path(directory)
            sample = base / "dossier"
            sample.mkdir()
            (sample / "rapport.txt").write_bytes(b"data")
            store = Store(base / "state.sqlite3")
            root = store.grant("codex", sample)
            params = StdioServerParameters(command=sys.executable, cwd=str(base), env=os.environ.copy(),
                                           args=["-m", "agentbridge", "--db", str(store.path), "mcp", "--client", "codex"])

            async def exercise():
                with anyio.fail_after(20):
                    async with stdio_client(params) as (incoming, outgoing), ClientSession(incoming, outgoing) as client:
                        await client.initialize()
                        args = {"root_id": root, "paths": ["rapport.txt"]}
                        self.assertTrue((await client.call_tool("run_workflow", args)).isError)
                        store.set_workflow_validated("codex", True)
                        result = await client.call_tool("run_workflow", args)
                        self.assertFalse(result.isError)
                        self.assertEqual(json.loads(result.content[0].text)["items"][0]["size_bytes"], 4)
                        store.set_workflow_validated("codex", False)
                        self.assertTrue((await client.call_tool("run_workflow", args)).isError)

            anyio.run(exercise)

    def test_stdio_with_official_client_and_reconnect(self):
        with tempfile.TemporaryDirectory(prefix="agentbridge-mcp-") as temporary:
            base = Path(temporary)
            sample = base / "échantillon"
            sample.mkdir()
            (sample / "résultat.txt").write_bytes(b"data")
            store = Store(base / "state.sqlite3")
            root = store.grant("codex", sample)
            params = StdioServerParameters(command=sys.executable, cwd=str(base), env=os.environ.copy(),
                                           args=["-m", "agentbridge", "--db", str(store.path), "mcp", "--client", "codex"])

            async def exercise():
                with anyio.fail_after(25):
                    for attempt in range(2):
                        async with stdio_client(params) as (incoming, outgoing), ClientSession(incoming, outgoing) as client:
                            hello = await client.initialize()
                            self.assertEqual(hello.serverInfo.name, "AgentBridge")
                            self.assertEqual(store.active_clients(), {"codex": 1})
                            listed = await client.list_tools()
                            self.assertEqual(len(listed.tools), 11)
                            self.assertLessEqual({"run_workflow", "compare_metadata"}, {tool.name for tool in listed.tools})
                            allowed = await client.call_tool("allowed_roots")
                            self.assertEqual(json.loads(allowed.content[0].text)["roots"], [{"id": root, "name": sample.name}])
                            reply = await client.call_tool("file_metadata", {"root_id": root, "path": "résultat.txt"})
                            self.assertFalse(reply.isError)
                            self.assertIsNone(reply.structuredContent)
                            self.assertEqual(len(reply.content), 1)
                            self.assertEqual(json.loads(reply.content[0].text)["size_bytes"], 4)
                            failure = await client.call_tool("file_metadata", {"root_id": root, "path": "../state.sqlite3"})
                            self.assertTrue(failure.isError)
                            self.assertEqual(store.metrics()["calls"], (attempt + 1) * 3)
                        self.assertEqual(store.active_clients(), {})

            anyio.run(exercise)
