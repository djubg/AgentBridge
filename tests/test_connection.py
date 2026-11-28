import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import call, patch

from agentbridge import connection


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.db = Path("Données d’AgentBridge") / "历史.sqlite3"
        codex_path = patch.object(connection, "_codex_executable", return_value="codex-cli")
        codex_path.start()
        self.addCleanup(codex_path.stop)

    def configured_entry(self):
        command, *args = connection.launch_command(self.db, "codex")
        return {"name": "agentbridge", "transport": {"type": "stdio", "command": command, "args": args,
                "env": {connection.CODEX_HOME_MARKER: str(connection._codex_home())}}}

    def test_codex_config_file_is_reported_when_cli_is_missing(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, {"CODEX_HOME": directory}),
            patch.object(connection, "_codex_executable", return_value=None),
        ):
            self.assertEqual(connection.client_config_status("codex", self.db).state, "unavailable")
            (Path(directory) / "config.toml").touch()
            self.assertEqual(connection.client_config_status("codex", self.db).state, "file_only")

    def test_generated_snippets_preserve_exact_argv(self):
        for client in connection.CLIENT_NAMES:
            with self.subTest(client=client):
                snippet = connection.config_snippet(client, self.db)
                if client == "codex":
                    entry = tomllib.loads(snippet)["mcp_servers"]["agentbridge"]
                    self.assertEqual(entry["env"], {connection.CODEX_HOME_MARKER: str(connection._codex_home())})
                else:
                    entry = json.loads(snippet)["mcpServers"]["agentbridge"]
                    if client == "cursor":
                        self.assertEqual(entry["type"], "stdio")
                self.assertEqual([entry["command"], *entry["args"]], connection.launch_command(self.db, client))
                self.assertEqual(entry["args"][-4:], [str(self.db.resolve()), "mcp", "--client", client])

    def test_frozen_launcher_uses_console_executable(self):
        with patch.object(connection.sys, "frozen", True, create=True):
            command = connection.launch_command(self.db, "codex")
        self.assertEqual(Path(command[0]).name, "AgentBridgeMcp.exe")
        self.assertEqual(command[1], "--db")

    def test_connect_adds_only_missing_entry(self):
        with patch.object(connection, "_run_codex", side_effect=["[]", "", json.dumps([self.configured_entry()])]) as cli:
            connection.connect_codex(self.db)
        cli.assert_has_calls([
            call("codex-cli", "add", "agentbridge", "--env", f"{connection.CODEX_HOME_MARKER}={connection._codex_home()}",
                 "--", *connection.launch_command(self.db, "codex")),
            call("codex-cli", "list", "--json"),
        ])

    def test_legacy_entry_can_be_removed_and_foreign_profile_is_a_conflict(self):
        entry = self.configured_entry()
        del entry["transport"]["env"]
        existing = json.dumps([entry])
        with patch.object(connection, "_run_codex", side_effect=[existing, existing, existing, "", "[]"]):
            self.assertEqual(connection.codex_status(self.db).state, "legacy")
            with self.assertRaisesRegex(RuntimeError, "Retirez-la"):
                connection.connect_codex(self.db)
            connection.disconnect_codex(self.db)
        entry["transport"]["env"] = {connection.CODEX_HOME_MARKER: str(connection._codex_home() / "other")}
        with patch.object(connection, "_run_codex", return_value=json.dumps([entry])) as cli:
            with self.assertRaises(RuntimeError):
                connection.connect_codex(self.db)
            cli.assert_called_once_with("codex-cli", "list", "--json")

    def test_disconnect_requires_matching_entry(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                entry = {**self.configured_entry(), "enabled": enabled}
                with patch.object(connection, "_run_codex", side_effect=[json.dumps([entry]), "", "[]"]) as cli:
                    connection.disconnect_codex(self.db)
                cli.assert_has_calls([call("codex-cli", "remove", "agentbridge"), call("codex-cli", "list", "--json")])

    def test_disabled_entry_reports_manual_reactivation_without_mutation(self):
        entry = {**self.configured_entry(), "enabled": False}
        with patch.object(connection, "_run_codex", return_value=json.dumps([entry])) as cli:
            self.assertEqual(connection.codex_status(self.db).state, "disabled")
            with self.assertRaisesRegex(RuntimeError, "Réactivez AgentBridge"):
                connection.connect_codex(self.db)
        self.assertEqual(cli.call_args_list, [call("codex-cli", "list", "--json")] * 2)

    def test_modified_entry_is_never_replaced_or_removed(self):
        entry = self.configured_entry()
        entry["transport"]["cwd"] = "other"
        for action in (connection.connect_codex, connection.disconnect_codex):
            with patch.object(connection, "_run_codex", return_value=json.dumps([entry])) as cli:
                with self.assertRaises(RuntimeError):
                    action(self.db)
                cli.assert_called_once_with("codex-cli", "list", "--json")

    def test_other_install_is_reported_without_writing_configuration(self):
        entry = self.configured_entry()
        entry["transport"]["command"] = str(self.db.resolve().parent / "Archive" / "AgentBridgeMcp.exe")
        entry["transport"]["args"] = entry["transport"]["args"][-5:]
        with patch.object(connection, "_run_codex", return_value=json.dumps([entry])) as cli:
            self.assertEqual(connection.client_config_status("codex", self.db).state, "other_install")
            for action in (connection.connect_codex, connection.disconnect_codex):
                with self.assertRaisesRegex(RuntimeError, "autre dossier"):
                    action(self.db)
        self.assertEqual(cli.call_args_list, [call("codex-cli", "list", "--json")] * 3)

    def test_unreadable_client_config_prevents_mutations(self):
        with patch.object(connection, "_run_codex", return_value="invalid") as cli:
            self.assertEqual(connection.codex_status(self.db).state, "error")
            with self.assertRaises(RuntimeError):
                connection.connect_codex(self.db)
            self.assertTrue(all(call.args == ("codex-cli", "list", "--json") for call in cli.call_args_list))


class CodexPathTests(unittest.TestCase):
    def test_search_excludes_relative_path_and_batch_shim(self):
        name = "codex.exe" if os.name == "nt" else "codex"
        with tempfile.TemporaryDirectory() as folder:
            shim = Path(folder) / "codex.cmd"
            shim.touch()
            with (
                patch.object(connection.os, "get_exec_path", return_value=[".", folder]),
                patch.dict(os.environ, {"LOCALAPPDATA": folder}),
                patch.object(connection, "_package_locations", return_value=iter(())),
            ):
                self.assertIsNone(connection._codex_executable())
                executable = Path(folder) / name
                executable.touch()
                executable.chmod(0o755)
                self.assertEqual(connection._codex_executable(), str(executable))


class JsonClientTests(unittest.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.profile / "state.sqlite3"
        self.local = self.profile / "Local"
        self.roaming = self.profile / "Roaming"
        self.cursor = self.profile / ".cursor" / "mcp.json"
        self.claude = self.roaming / "Claude" / "claude_desktop_config.json"
        self.enterContext(patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.local), "APPDATA": str(self.roaming),
            "ProgramFiles": str(self.profile / "Program Files"),
        }))
        self.enterContext(patch.object(Path, "home", return_value=self.profile))
        self.packages = self.enterContext(patch.object(connection, "_package_locations", side_effect=lambda _: iter(())))

    def write(self, path: Path, contents: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8-sig")

    def test_app_detection_is_independent_of_mcp_files_and_updaters(self):
        self.write(self.cursor, "{}")
        self.write(self.claude, "{}")
        self.write(self.local / "AnthropicClaude" / "Update.exe", "")
        with patch.object(connection, "_codex_executable", return_value=None):
            self.assertEqual(connection.detect_clients(), {"codex": False, "claude": False, "cursor": False})
            self.assertEqual(connection.client_config_status("cursor", self.db).state, "file_only")
            self.assertEqual(connection.client_config_status("claude", self.db).state, "file_only")
            self.write(self.local / "AnthropicClaude" / "app-1.0" / "Claude.exe", "")
            self.write(self.local / "Programs" / "cursor" / "Cursor.exe", "")
            self.assertEqual(connection.detect_clients(), {"codex": False, "claude": True, "cursor": True})

    def test_generated_json_is_detected_without_running_commands(self):
        with patch.object(connection.subprocess, "run") as subprocess_run:
            for client, path in (("cursor", self.cursor), ("claude", self.claude)):
                with self.subTest(client=client):
                    self.write(path, connection.config_snippet(client, self.db))
                    self.assertEqual(connection.client_config_status(client, self.db).state, "configured")
        subprocess_run.assert_not_called()

    def test_cursor_reads_only_user_config(self):
        project = self.profile / "project"
        self.write(project / ".cursor" / "mcp.json", connection.config_snippet("cursor", self.db))
        with patch.object(Path, "cwd", return_value=project):
            self.assertEqual(connection.client_config_status("cursor", self.db).state, "not_configured")

    def test_claude_msix_config_is_used_before_classic_roaming(self):
        self.packages.side_effect = lambda _: iter([self.profile / "package"])
        self.write(self.claude, "{}")
        redirected = self.local / "Packages" / connection.CLAUDE_PACKAGE_FAMILY / "LocalCache" / "Roaming"
        self.write(redirected / "Claude" / self.claude.name, connection.config_snippet("claude", self.db))
        self.assertEqual(connection.client_config_status("claude", self.db).state, "configured")

    def test_claude_desktop_data_profile_is_authoritative_when_present(self):
        self.packages.side_effect = lambda _: iter([self.profile / "package"])
        self.write(self.claude, connection.config_snippet("claude", self.db))
        current = self.local / "Claude-Data" / connection.CLAUDE_PACKAGE_FAMILY.lower() / self.claude.name
        current.parent.mkdir(parents=True)
        self.assertEqual(connection.client_config_status("claude", self.db).state, "not_configured")
        self.assertEqual(list(connection._json_config_paths("claude")), [current])
        self.assertIn(self.claude, list(connection._json_config_paths("claude", include_inactive=True)))
        self.write(current, connection.config_snippet("claude", self.db))
        self.assertEqual(connection.client_config_status("claude", self.db).state, "configured")
        self.packages.side_effect = lambda _: iter(())
        self.assertIn(current, list(connection._json_config_paths("claude", include_inactive=True)))

    def test_invalid_user_file_keeps_its_contents_private(self):
        for text in ('{"example_secret":', '{"mcpServers": []}'):
            with self.subTest(text=text):
                self.write(self.cursor, text)
                status = connection.client_config_status("cursor", self.db)
                self.assertEqual(status.state, "error")
                self.assertNotIn("example_secret", status.detail)

    def test_alternative_packaged_command_requires_exact_profile_arguments(self):
        config = json.loads(connection.config_snippet("cursor", self.db))
        entry = config["mcpServers"][connection.SERVER_NAME]
        entry["command"] = str(self.profile / "Archive" / "AgentBridgeMcp.exe")
        entry["args"] = entry["args"][-5:]
        self.write(self.cursor, json.dumps(config))
        self.assertEqual(connection.client_config_status("cursor", self.db).state, "other_install")
        entry["args"][-1] = "claude"
        self.write(self.cursor, json.dumps(config))
        self.assertEqual(connection.client_config_status("cursor", self.db).state, "conflict")
