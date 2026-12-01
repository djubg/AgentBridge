import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError
from mcp.types import ErrorData, ListRootsResult, Root

from agentbridge.store import Store
from agentbridge.connection import CODEX_HOME_MARKER
from agentbridge.ui import workspace_detail
from agentbridge.ui_text import translate
from agentbridge.workspace import CODEX_SANDBOX_STATE, _file_uri, _protected, _trusted_codex_workspace, client_workspaces


PROJECT = Path(__file__).resolve().parents[1]


class WorkspaceTests(unittest.IsolatedAsyncioTestCase):
    def test_connection_detail_distinguishes_manual_permissions_and_process_states(self):
        options = {"paused": 0, "enabled_claude": 1, "auto_workspace_claude": 1}
        self.assertIn("No active MCP process observed", workspace_detail("claude", options, {}, 0, tr=translate))
        observations = {"unsupported": 1, "ready": 2}
        self.assertIn("2 × Session folders accepted", workspace_detail("claude", options, observations, 1, tr=translate))
        def french(message):
            return translate(message, french=True)

        detail = workspace_detail("claude", options, observations, 1, tr=french)
        self.assertIn("1 × Le client n’annonce pas", detail)
        self.assertIn("2 × Dossiers de session acceptés", detail)
        self.assertIn("1 autorisation manuelle", detail)
        self.assertIn("arrêt d’urgence", workspace_detail("claude", dict(options, paused=1), {"ready": 1}, 0, tr=french))

    def test_ui_language_migrates_and_persists_without_revising_permissions(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.sqlite3"
            store = Store(path)
            store.set_option("cache", False)
            with store.connection() as db:
                db.execute("DELETE FROM settings WHERE name='ui_french'")
            upgraded = Store(path)
            previous = upgraded.settings()
            self.assertEqual(previous["ui_french"], 0)
            self.assertEqual(previous["cache"], 0)

            upgraded.set_ui_french(True)
            self.assertEqual(Store(path).settings(), dict(previous, ui_french=1))
            upgraded.set_ui_french(False)
            self.assertEqual(Store(path).settings(), previous)

    async def test_sdk_clients_only_gain_current_local_roots_after_opt_in(self):
        with tempfile.TemporaryDirectory(prefix=".workspace-test-", dir=PROJECT) as folder:
            area = Path(folder)
            workspace = area / "workspace"
            workspace.mkdir()
            (workspace / "été.csv").write_bytes(b"csv")
            protected = area / "AppData" / "local"
            protected.mkdir(parents=True)
            (area / "private.csv").write_bytes(b"other")
            database = area / "state.sqlite3"
            store = Store(database)
            roots = [Root(uri=workspace.as_uri()), Root(uri=Path.home().as_uri()), Root(uri=protected.as_uri())]
            queries = 0
            remove_after = None

            async def list_roots(_context):
                nonlocal queries
                queries += 1
                available = [] if queries == remove_after else roots
                return ListRootsResult(roots=available)

            command = StdioServerParameters(command=sys.executable,
                                             args=["-m", "agentbridge", "--db", str(database), "mcp", "--client", "claude"],
                                             cwd=PROJECT)
            async with stdio_client(command) as (read, write):
                async with ClientSession(read, write, list_roots_callback=list_roots) as client:
                    await client.initialize()
                    await client.list_tools()
                    self.assertEqual(store.active_session_diagnostics(), {"claude": {"waiting": 1}})

                    async def available_roots():
                        result = await client.call_tool("allowed_roots")
                        self.assertFalse(result.isError)
                        return json.loads(result.content[0].text)["roots"]

                    self.assertEqual(await available_roots(), [])
                    store.set_auto_workspace_enabled("cursor", True)
                    self.assertEqual(await available_roots(), [])
                    self.assertEqual(queries, 0)

                    store.set_auto_workspace_enabled("claude", True)
                    available = await available_roots()
                    self.assertEqual(store.active_session_diagnostics(), {"claude": {"ready": 1}})
                    await client.list_tools()
                    self.assertEqual(store.active_session_diagnostics(), {"claude": {"ready": 1}})
                    self.assertEqual(len(available), 1)
                    root_id = available[0]["id"]
                    self.assertLess(root_id, 0)
                    self.assertEqual(available, [{"id": root_id, "name": "workspace", "source": "workspace"}])
                    self.assertEqual(await available_roots(), available)
                    self.assertEqual(store.grants("claude"), [])
                    status = await client.call_tool("status")
                    self.assertEqual(json.loads(status.content[0].text)["authorized_directories"], 1)

                    result = await client.call_tool("search_files", {"root_id": root_id, "pattern": "*.csv", "view": "paths"})
                    self.assertEqual(json.loads(result.content[0].text)["items"], ["été.csv"])
                    traversal = await client.call_tool("file_metadata", {"root_id": root_id, "path": "../private.csv"})
                    self.assertTrue(traversal.isError)

                    remove_after = queries + 2
                    result = await client.call_tool("file_metadata", {"root_id": root_id, "path": "été.csv"})
                    self.assertTrue(result.isError)
                    self.assertNotIn("size_bytes", json.loads(result.content[0].text))
                    self.assertNotEqual((await available_roots())[0]["id"], root_id)
                    store.set_auto_workspace_enabled("claude", False)
                    self.assertEqual(await available_roots(), [])

    async def test_codex_fallback_depends_on_absence_of_roots_capability(self):
        session = Mock()
        session.list_roots = AsyncMock(return_value=ListRootsResult(roots=[]))
        metadata = {CODEX_SANDBOX_STATE: {"sandboxCwd": PROJECT.as_uri()}}
        with patch("agentbridge.workspace._trusted_codex_workspace", return_value=PROJECT) as fallback:
            session.check_client_capability.return_value = True
            self.assertEqual(await client_workspaces(session, codex=True, codex_metadata=metadata), ([], "empty"))
            fallback.assert_not_called()
            session.check_client_capability.return_value = False
            self.assertEqual(await client_workspaces(session), ([], "unsupported"))
            self.assertEqual(await client_workspaces(session, codex=True), ([], "empty"))
            self.assertEqual(await client_workspaces(session, codex=True, codex_metadata=metadata), ([PROJECT], "ready"))

    async def test_workspace_diagnostics_distinguish_rejection_and_client_error(self):
        session = Mock()
        session.check_client_capability.return_value = True
        session.list_roots = AsyncMock(return_value=ListRootsResult(roots=[Root(uri=Path.home().as_uri())]))
        self.assertEqual(await client_workspaces(session), ([], "rejected"))
        session.list_roots.side_effect = McpError(ErrorData(code=-32601, message="Not supported"))
        self.assertEqual(await client_workspaces(session), ([], "query_failed"))

    async def test_codex_stdio_uses_call_metadata_with_a_different_launch_directory(self):
        with tempfile.TemporaryDirectory(prefix=".workspace-codex-", dir=PROJECT) as folder:
            base = Path(folder)
            profile, trusted, untrusted = (base / name for name in ("profile", "trusted", "untrusted"))
            for directory in (profile, trusted, untrusted):
                directory.mkdir()
            (profile / "config.toml").write_text(
                f"[projects.{json.dumps(str(trusted))}]\ntrust_level = 'trusted'\n"
                f"[mcp_servers.agentbridge.env]\n{CODEX_HOME_MARKER} = {json.dumps(str(profile))}\n",
                encoding="utf-8",
            )
            (trusted / "sample.csv").touch()
            store = Store(base / "state.sqlite3")
            store.set_auto_workspace_enabled("codex", True)
            command = StdioServerParameters(command=sys.executable, cwd=trusted,
                                            args=["-m", "agentbridge", "--db", str(store.path), "mcp", "--client", "codex"],
                                            env={CODEX_HOME_MARKER: str(profile), "CODEX_HOME": ""})
            async with stdio_client(command) as (read, write):
                async with ClientSession(read, write) as client:
                    init = await client.initialize()
                    self.assertIn(CODEX_SANDBOX_STATE, init.capabilities.experimental)

                    async def roots(meta=None):
                        reply = await client.call_tool("allowed_roots", meta=meta)
                        self.assertFalse(reply.isError)
                        return json.loads(reply.content[0].text)["roots"]

                    approved = {CODEX_SANDBOX_STATE: {"sandboxCwd": trusted.as_uri()}}
                    rejected = {CODEX_SANDBOX_STATE: {"sandboxCwd": untrusted.as_uri()}}
                    self.assertEqual(await roots(), [])
                    self.assertEqual(store.active_session_diagnostics(), {"codex": {"empty": 1}})
                    self.assertEqual(await roots(rejected), [])
                    self.assertEqual(store.active_session_diagnostics(), {"codex": {"rejected": 1}})
                    (root,) = await roots(approved)
                    self.assertEqual(store.active_session_diagnostics(), {"codex": {"ready": 1}})
                    self.assertEqual(root["source"], "workspace")
                    query = {"root_id": root["id"], "pattern": "*.csv", "view": "paths"}
                    search = await client.call_tool("search_files", query, meta=approved)
                    self.assertEqual(json.loads(search.content[0].text)["items"], ["sample.csv"])
                    self.assertTrue((await client.call_tool("search_files", query, meta=rejected)).isError)
                    self.assertEqual(store.grants("codex"), [])

    def test_codex_trust_is_only_read_from_the_explicit_profile(self):
        with tempfile.TemporaryDirectory(prefix=".workspace-trust-", dir=PROJECT) as folder:
            base = Path(folder)
            profile = base / "profile"
            config = profile / ".codex"
            config.mkdir(parents=True)
            root = base / "projects" / "allowed"
            root.mkdir(parents=True)
            settings = config / "config.toml"
            trust = f"[projects.{json.dumps(str(root), ensure_ascii=False)}]\ntrust_level = 'trusted'\n"
            entry = f"[mcp_servers.agentbridge.env]\n{CODEX_HOME_MARKER} = {json.dumps(str(config))}\n"
            settings.write_text(trust + entry, encoding="utf-8")
            with patch.dict(os.environ, {CODEX_HOME_MARKER: "", "CODEX_HOME": ""}):
                with patch.object(Path, "home", return_value=profile):
                    self.assertIsNone(_trusted_codex_workspace(root))
            with patch.dict(os.environ, {CODEX_HOME_MARKER: "", "CODEX_HOME": str(config)}):
                self.assertIsNone(_trusted_codex_workspace(root))
            with patch.dict(os.environ, {CODEX_HOME_MARKER: str(config), "CODEX_HOME": str(base / "other")}):
                self.assertIsNone(_trusted_codex_workspace(root))
            with patch.dict(os.environ, {CODEX_HOME_MARKER: str(config), "CODEX_HOME": ""}):
                self.assertEqual(_trusted_codex_workspace(root), root.resolve())
                settings.write_text(trust, encoding="utf-8")
                self.assertIsNone(_trusted_codex_workspace(root))

    def test_rejects_volume_network_and_junction_roots(self):
        self.assertIsNone(_file_uri(Path(PROJECT.anchor).as_uri()))
        self.assertIsNone(_file_uri("file://server/share/path"))
        with tempfile.TemporaryDirectory(prefix=".workspace-link-test-", dir=PROJECT) as folder:
            root = Path(folder)
            target = root / "real"
            target.mkdir()
            link = root / "link"
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(target), str(link))
            else:
                link.symlink_to(target, target_is_directory=True)
            self.assertIsNone(_file_uri(link.as_uri()))

    def test_broad_profile_folders_are_blocked_but_projects_inside_are_supported(self):
        home = Path.home()
        for directory in (home / "Documents", home / "Desktop", home / "Downloads",
                          home / "OneDrive", home / "OneDrive" / "Documents", home / "OneDrive - Team" / "Desktop"):
            with self.subTest(directory=directory.name):
                self.assertTrue(_protected(directory))
                self.assertFalse(_protected(directory / "project"))
