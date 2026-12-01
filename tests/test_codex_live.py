"""Opt-in smoke test against the installed Codex app server, using an isolated profile."""

import asyncio
import csv
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from agentbridge.connection import CODEX_HOME_MARKER, SERVER_NAME, _codex_executable
from agentbridge.reporting import export_snapshot, list_snapshots
from agentbridge.store import Store


def _isolated_env(profile: Path) -> dict[str, str]:
    system_keys = ("SystemRoot", "SystemDrive", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP")
    env = {key: os.environ[key] for key in system_keys if key in os.environ}
    for key in ("CODEX_HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"):
        env[key] = str(profile)
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env[key] = "http://127.0.0.1:1"
    return env


@unittest.skipUnless(os.environ.get("AGENTBRIDGE_TEST_CODEX") == "1", "test Codex réel sur demande")
class CodexLiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_codex_discovers_and_calls_agentbridge(self):
        codex = _codex_executable()
        self.assertIsNotNone(codex, "La CLI Codex doit être installée pour ce test.")
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix=".agentbridge-codex-", dir=project) as directory:
            area = Path(directory)
            profile = area / "profile"
            config = profile / ".codex"
            config.mkdir(parents=True)
            trusted = area / "projects" / "trusted"
            untrusted = trusted / "nested"
            untrusted.mkdir(parents=True)
            (trusted / "sample.csv").write_bytes(b"abc")
            env = _isolated_env(profile)
            env["CODEX_HOME"] = str(config)
            settings = config / "config.toml"
            settings.write_text(
                'model = "agentbridge-fixture"\n'
                'model_provider = "agentbridge_fixture"\n'
                'cli_auth_credentials_store = "ephemeral"\n'
                'chatgpt_base_url = "http://127.0.0.1:1"\n'
                'check_for_update_on_startup = false\n'
                'web_search = "disabled"\n'
                '[features]\napps = false\n'
                '[analytics]\nenabled = false\n'
                '[feedback]\nenabled = false\n'
                '[model_providers.agentbridge_fixture]\n'
                'name = "AgentBridge fixture"\n'
                'base_url = "http://127.0.0.1:1/v1"\n'
                f'[projects.{json.dumps(str(trusted), ensure_ascii=False)}]\n'
                'trust_level = "trusted"\n',
                encoding="utf-8",
            )
            database = profile / "agentbridge.sqlite3"
            store = Store(database)
            configured = await asyncio.to_thread(
                subprocess.run, [sys.executable, "-m", "agentbridge", "--db", str(database), "configure-clients"],
                cwd=project, env=env,
                stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=15,
            )
            self.assertEqual(json.loads(configured.stdout)["codex"], "configured")
            self.assertTrue(store.auto_workspace_enabled("codex"))
            self.assertEqual(tomllib.loads(settings.read_text(encoding="utf-8"))["mcp_servers"][SERVER_NAME]["env"],
                             {CODEX_HOME_MARKER: str(config.resolve())})

            # Force the same MCP launch directory for both threads before Codex loads the profile.
            heading = f"[mcp_servers.{SERVER_NAME}]\n"
            text = settings.read_text(encoding="utf-8")
            self.assertIn(heading, text)
            settings.write_text(text.replace(heading, heading + f"cwd = {json.dumps(str(trusted))}\n", 1),
                                encoding="utf-8")

            process = await asyncio.create_subprocess_exec(
                codex, "app-server", "--stdio", cwd=profile, env=env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )

            async def send(method, params=None, request_id=None):
                message = {"jsonrpc": "2.0", "method": method}
                if params is not None:
                    message["params"] = params
                if request_id is not None:
                    message["id"] = request_id
                process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
                await process.stdin.drain()

            async def request(request_id, method, params):
                async with asyncio.timeout(25):
                    await send(method, params, request_id)
                    while True:
                        line = await process.stdout.readline()
                        self.assertTrue(line, f"Codex a fermé son flux avant la réponse à {method}.")
                        response = json.loads(line)
                        if response.get("id") == request_id:
                            self.assertNotIn("error", response, method)
                            return response["result"]

            try:
                await request(1, "initialize", {"clientInfo": {"name": "agentbridge_test", "version": "0.1"}})
                await send("initialized")
                inventory = await request(2, "mcpServerStatus/list", {"serverName": SERVER_NAME})
                servers = {server["name"]: server for server in inventory["data"]}
                self.assertIn(SERVER_NAME, servers)
                server = servers[SERVER_NAME]
                self.assertIn("status", server["tools"], f"Statut MCP : {server.get('connectionStatus')}")

                thread = await request(3, "thread/start", {"cwd": str(trusted), "ephemeral": True})

                async def call(request_id, thread, tool, **arguments):
                    result = await request(request_id, "mcpServer/tool/call", {
                        "threadId": thread["thread"]["id"], "server": SERVER_NAME, "tool": tool, "arguments": arguments,
                    })
                    self.assertFalse(result.get("isError"))
                    return json.loads(result["content"][0]["text"])

                payload = await call(4, thread, "status")
                self.assertEqual(payload["client"], "Codex")
                self.assertFalse(payload["paused"])
                roots = (await call(5, thread, "allowed_roots"))["roots"]
                self.assertEqual([(root["name"], root["source"]) for root in roots], [("trusted", "workspace")])
                self.assertLess(roots[0]["id"], 0)
                search = await call(6, thread, "search_files", root_id=roots[0]["id"], pattern="*.csv", view="paths")
                self.assertEqual(search["items"], ["sample.csv"])
                baseline = await call(7, thread, "compare_metadata", root_id=roots[0]["id"], view="counts")
                self.assertTrue(baseline["baseline_created"])
                self.assertEqual(baseline["files"], 1)
                (snapshot,) = list_snapshots(store)
                csv_path = area / "snapshot.csv"
                self.assertEqual(export_snapshot(store, "codex", snapshot["tag"], "full", csv_path), 1)
                with csv_path.open(encoding="utf-8-sig", newline="") as stream:
                    (row,) = csv.DictReader(stream, delimiter=";")
                self.assertEqual((row["chemin_relatif"], row["taille_octets"]), ("sample.csv", "3"))
                other = await request(8, "thread/start", {"cwd": str(untrusted), "ephemeral": True})
                self.assertEqual((await call(9, other, "allowed_roots"))["roots"], [])
                self.assertEqual(store.grants("codex"), [])
            finally:
                process.stdin.close()
                try:
                    await asyncio.wait_for(process.wait(), 5)
                except TimeoutError:
                    process.kill()
                    await process.wait()
