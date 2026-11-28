import json
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from agentbridge import setup_clients as setup
from agentbridge.connection import CodexStatus, config_snippet
from agentbridge.store import Store


class SetupClientTests(unittest.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = Store(self.profile / "state.sqlite3")
        self.config = self.profile / "config.toml"
        self.cursor = self.profile / "cursor.json"
        self.claude = self.profile / "claude.json"
        self.enterContext(patch.object(setup, "_codex_home", return_value=self.profile))
        self.enterContext(patch("agentbridge.connection._codex_home", return_value=self.profile))
        self.enterContext(patch.object(setup, "detect_clients", return_value=dict(codex=True, claude=True, cursor=True)))
        self.enterContext(patch.object(setup, "_json_config_paths",
                                      side_effect=lambda client, **_: iter([self.cursor if client == "cursor" else self.claude])))

    def codex_state(self, _):
        entries = tomllib.loads(self.config.read_text(encoding="utf-8") if self.config.exists() else "").get("mcp_servers", {})
        entry = entries.get("agentbridge")
        expected = tomllib.loads(config_snippet("codex", self.store.path))["mcp_servers"]["agentbridge"]
        if entry is None:
            state = "not_configured"
        elif entry["command"] != expected["command"]:
            state = "other_install"
        else:
            state = "configured" if entry.get("env") else "legacy"
        return CodexStatus(state, "")

    def test_setup_is_idempotent_and_only_removes_its_own_entries(self):
        other = b'[mcp_servers.other]\ncommand = "other.exe" # Keep this formatting\n'
        self.config.write_bytes(other)
        self.cursor.write_text('{"mcpServers":{"other":{"command":"other.exe"}}, "unrelated":true}', encoding="utf-8")
        self.claude.write_text(config_snippet("claude", self.store.path), encoding="utf-8")
        with patch.object(setup, "codex_status", side_effect=self.codex_state):
            self.assertEqual(setup.setup_clients(self.store), dict(codex="configured", claude="configured", cursor="configured"))
            self.assertEqual(self.store.grants(), [])
            self.assertTrue(self.store.auto_workspace_enabled("codex"))
            self.store.set_auto_workspace_enabled("cursor", False)
            before = self.cursor.read_bytes()
            setup.setup_clients(self.store)
            self.assertEqual(self.cursor.read_bytes(), before)
            self.assertFalse(self.store.auto_workspace_enabled("cursor"))
        self.assertEqual(setup.setup_clients(self.store, remove=True), dict(codex="removed", claude="untouched", cursor="removed"))
        self.assertEqual(self.config.read_bytes(), other)
        self.assertEqual(json.loads(self.cursor.read_bytes()), {"mcpServers": {"other": {"command": "other.exe"}},
                                                               "unrelated": True})
        self.assertIn("agentbridge", json.loads(self.claude.read_bytes())["mcpServers"])

    def test_legacy_codex_entry_gains_marker_and_keeps_custom_options(self):
        legacy = config_snippet("codex", self.store.path).split("\n\n", 1)[0] + '\nenabled_tools = ["status"]\n'
        self.config.write_bytes(legacy.encode("utf-8"))
        with patch.object(setup, "codex_status", side_effect=self.codex_state):
            self.assertEqual(setup.setup_clients(self.store)["codex"], "configured")
        self.assertEqual(tomllib.loads(self.config.read_text(encoding="utf-8"))["mcp_servers"]["agentbridge"]["enabled_tools"],
                         ["status"])
        self.assertEqual(setup.setup_clients(self.store, remove=True)["codex"], "removed")
        self.assertEqual(self.config.read_bytes(), legacy.encode("utf-8"))

    def test_setup_preserves_malformed_configuration_and_disabled_profiles(self):
        malformed = b'{"mcpServers": {"other":{}, "other":{}}}'
        self.cursor.write_bytes(malformed)
        self.store.set_option("enabled_claude", False)
        with patch.object(setup, "codex_status", return_value=CodexStatus("conflict", "")):
            self.assertEqual(setup.setup_clients(self.store), dict(codex="conflict", claude="disabled", cursor="error"))
        self.assertEqual(self.cursor.read_bytes(), malformed)
        self.assertFalse(self.claude.exists())
        self.assertFalse(self.store.auto_workspace_enabled("cursor"))

    def test_setup_migrates_a_recognized_portable_bundle_and_restores_it_on_uninstall(self):
        old = self.profile / "portable" / "AgentBridgeMcp.exe"
        old.parent.mkdir()
        old.touch()
        old.with_name("AgentBridge.exe").touch()
        (old.parent / "_internal").mkdir()
        (old.parent / "_internal" / "python312.dll").touch()
        new = self.profile / "installed" / "AgentBridgeMcp.exe"
        args = ["--db", str(self.store.path), "mcp", "--client", "codex"]
        before = (f'[mcp_servers.agentbridge]\ncommand = {json.dumps(str(old))} # previous install\n'
                  f'args = {json.dumps(args)}\nenabled_tools = ["status"]\n\n[mcp_servers.other]\ncommand = "other.exe"\n')
        self.config.write_bytes(before.encode("utf-8"))
        with (patch("agentbridge.connection.launch_command", return_value=[str(new), *args]),
              patch.object(setup, "codex_status", side_effect=self.codex_state)):
            self.assertEqual(setup.setup_clients(self.store)["codex"], "configured")
            configured = tomllib.loads(self.config.read_text(encoding="utf-8"))["mcp_servers"]["agentbridge"]
            self.assertEqual(configured["command"], str(new))
            self.assertEqual(configured["enabled_tools"], ["status"])
            self.assertEqual(setup.setup_clients(self.store, remove=True)["codex"], "restored")
        self.assertEqual(self.config.read_bytes(), before.encode("utf-8"))

    def test_setup_targets_current_claude_profile_and_removes_managed_stale_entry(self):
        active = self.profile / "active" / self.claude.name
        other = {"other": {"command": "other.exe"}}
        legacy = json.loads(config_snippet("claude", self.store.path))
        legacy["mcpServers"].update(other)
        self.claude.write_text(json.dumps(legacy), encoding="utf-8")
        self.store.mark_setup_connection(setup._json_owner_key("claude", self.claude), True)

        def candidates(client, *, include_inactive=False):
            if client != "claude":
                return iter([self.cursor])
            return iter([active, self.claude] if include_inactive else [active])

        with patch.object(setup, "_json_config_paths", side_effect=candidates):
            self.assertEqual(setup._json_config(self.store, "claude", remove=False), "configured")
            self.assertEqual(json.loads(self.claude.read_bytes()), legacy)
            self.assertIn("agentbridge", json.loads(active.read_bytes())["mcpServers"])
            self.assertEqual(setup._json_config(self.store, "claude", remove=True), "removed")
        self.assertEqual(json.loads(self.claude.read_bytes())["mcpServers"], other)
        self.assertEqual(json.loads(active.read_bytes())["mcpServers"], {})
