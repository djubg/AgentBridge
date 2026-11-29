"""Comparer les vues d’un relevé AgentBridge dans Codex App Server, sans modèle."""

import argparse
import asyncio
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from agentbridge import __version__
from agentbridge.connection import SERVER_NAME, _codex_executable
from agentbridge.reporting import _check_destination, _write_csv
from agentbridge.store import Store


PROJECT = Path(__file__).resolve().parents[1]
FILES = 240
LIMIT = 100
STAMP = 1_767_225_600
COLUMNS = ("scénario", "essai", "fichiers", "ajouts", "modifications", "suppressions", "vue", "appels", "octets_texte")


def check(condition, detail: str) -> None:
    if not condition:
        raise RuntimeError(detail)


def write_file(folder: Path, index: int, *, changed: bool = False) -> Path:
    path = folder / f"fichier-{index:03d}.txt"
    path.write_bytes(b"version 2" if changed else b"v1")
    stamp = STAMP + int(changed)
    os.utime(path, (stamp, stamp))
    return path


def observed_metadata(paths: list[Path]) -> list[dict]:
    entries = []
    for path in sorted(paths):
        info = path.stat()
        entries.append({"path": path.name, "kind": "file", "size_bytes": info.st_size,
                        "modified_utc": datetime.fromtimestamp(info.st_mtime, UTC).isoformat()})
    return entries


async def measure(codex: str, binary: Path, base: Path, include_counts: bool) -> list[tuple]:
    home = base / "profile"
    folder = base / "releves"
    home.mkdir()
    folder.mkdir()
    store = Store(base / "state.sqlite3")
    root_id = store.grant("codex", folder)
    store.set_option("cache", False)
    (home / "config.toml").write_text(
        'model = "agentbridge-fixture"\nmodel_provider = "agentbridge_fixture"\n'
        'cli_auth_credentials_store = "ephemeral"\nchatgpt_base_url = "http://127.0.0.1:1"\n'
        'check_for_update_on_startup = false\nweb_search = "disabled"\n'
        '[features]\napps = false\nplugins = false\n[analytics]\nenabled = false\n[feedback]\nenabled = false\n'
        '[model_providers.agentbridge_fixture]\nname = "Local fixture"\nbase_url = "http://127.0.0.1:1/v1"\n'
        f'[mcp_servers.{SERVER_NAME}]\ncommand = {json.dumps(str(binary), ensure_ascii=False)}\n'
        f'args = {json.dumps(["--db", str(store.path), "mcp", "--client", "codex"], ensure_ascii=False)}\n',
        encoding="utf-8",
    )
    keys = ("SystemRoot", "SystemDrive", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env.update(dict.fromkeys(("CODEX_HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"), str(home)))
    env.update(dict.fromkeys(("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"), "http://127.0.0.1:1"))
    process = await asyncio.create_subprocess_exec(
        codex, "app-server", "--stdio", cwd=home, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    sequence = 0

    async def request(method, params=None, *, notification=False):
        nonlocal sequence
        sequence += 1
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            message["id"] = sequence
        process.stdin.write((json.dumps(message) + "\n").encode())
        await process.stdin.drain()
        if not notification:
            async with asyncio.timeout(20):
                while line := await process.stdout.readline():
                    reply = json.loads(line)
                    if reply.get("id") == sequence:
                        check("result" in reply, f"Codex a refusé {method}.")
                        return reply["result"]
            raise RuntimeError(f"Codex a fermé son flux avant {method}.")

    try:
        await request("initialize", {"clientInfo": {"name": "agentbridge-snapshot-benchmark", "version": __version__}})
        await request("initialized", notification=True)
        thread = (await request("thread/start", {"cwd": str(folder), "ephemeral": True}))["thread"]["id"]

        async def read_page(view, cursor):
            result = await request("mcpServer/tool/call", {
                "threadId": thread, "server": SERVER_NAME, "tool": "compare_metadata",
                "arguments": {"root_id": root_id, "view": view, "limit": LIMIT, "cursor": cursor},
            })
            content = result["content"]
            check(not result.get("isError") and len(content) == 1 and content[0].get("type") == "text",
                  f"Réponse MCP inattendue pour la vue {view}.")
            payload = content[0]["text"]
            return json.loads(payload), len(payload.encode("utf-8"))

        async def read_view(view, expected, counts, *, baseline=False, cursor=None):
            calls = size = 0
            for offset in range(0, max(1, len(expected)), LIMIT):
                page, length = await read_page(view, cursor)
                cursor = page["next_cursor"]
                check(page["items"] == expected[offset:offset + LIMIT] and page["offset"] == offset
                      and page["total"] == len(expected) and page["files"] == FILES and page["counts"] == counts
                      and page["baseline_created"] == baseline and page["excluded_links"] == page["excluded_names"] == 0
                      and bool(cursor) == (offset + LIMIT < len(expected)), f"Page inattendue pour la vue {view}.")
                calls += 1
                size += length
            return calls, size

        rows = []
        for scenario, changed_count in (("peu", 1), ("beaucoup", 40)):
            for trial in range(1, 6):
                paths = [write_file(folder, index) for index in range(FILES)]
                await read_view("changes", [], dict(added=0, modified=0, removed=0), baseline=True)
                removed, modified = paths[:changed_count], paths[changed_count:2 * changed_count]
                for path in removed:
                    path.unlink()
                for index in range(changed_count, 2 * changed_count):
                    write_file(folder, index, changed=True)
                added = [write_file(folder, index) for index in range(FILES, FILES + changed_count)]
                paths = paths[changed_count:] + added
                changes = sorted(({"path": path.name, "change": change}
                                  for change, items in (("added", added), ("modified", modified), ("removed", removed))
                                  for path in items), key=lambda item: item["path"])
                counts = dict(added=changed_count, modified=changed_count, removed=changed_count)
                trial_start = len(rows)
                identity = (scenario, trial, FILES, changed_count, changed_count, changed_count)
                cursor = None
                if include_counts:
                    page, size = await read_page("counts", None)
                    cursor = page["changes_cursor"]
                    check(page["counts"] == counts and page["files"] == FILES and not page["baseline_created"]
                          and page["excluded_links"] == page["excluded_names"] == 0
                          and cursor and "items" not in page, "Compteurs de changements incorrects.")
                    rows.append((*identity, "counts", 1, size))
                rows.append((*identity, "changes", *await read_view("changes", changes, counts, cursor=cursor)))
                rows.append((*identity, "full", *await read_view("full", observed_metadata(paths), counts)))
                journal = [(row["tool"], row["ok"], row["bytes"]) for row in reversed(store.recent_calls())]
                check(len(journal) == 1 + sum(row[-2] for row in rows[trial_start:])
                      and all(tool == "compare_metadata" and ok for tool, ok, _ in journal)
                      and sum(size for _, _, size in journal[1:]) == sum(row[-1] for row in rows[trial_start:]),
                      "Les appels mesurés et le journal SQLite divergent.")
                for path in paths:
                    path.unlink()
                store.erase_history()
        return rows
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 5)
        except TimeoutError:
            process.kill()
            await process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path, help="CSV de sortie, sans chemins ni contenu")
    parser.add_argument("--counts", action="store_true", help="mesurer aussi les compteurs et reprendre leur curseur")
    args = parser.parse_args()
    codex = _codex_executable()
    binary = PROJECT / "dist" / __version__ / "AgentBridge" / "AgentBridgeMcp.exe"
    try:
        if not codex or not binary.is_file():
            parser.error("Installez Codex CLI et construisez le paquet Windows de cette version.")
        _check_destination(args.csv, None)
        check(args.csv.parent.is_dir(), "Le dossier de destination doit exister.")
        version = subprocess.check_output([str(binary), "--version"], timeout=10).decode().strip()
        check(version == __version__, "La version du binaire diffère de la version du projet.")
        with TemporaryDirectory(prefix="agentbridge-snapshot-bench-") as directory:
            rows = asyncio.run(measure(codex, binary, Path(directory), args.counts))
        _write_csv(args.csv, COLUMNS, rows)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")
    for row in rows:
        print(json.dumps(dict(zip(COLUMNS, row, strict=True)), ensure_ascii=True))


if __name__ == "__main__":
    main()
