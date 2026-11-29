"""Comparer les relevés sur deux tours successifs par conversation Codex."""

import argparse
import asyncio
import json
import os
import re
import subprocess
import time
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agentbridge.connection import CODEX_HOME_MARKER, SERVER_NAME, _codex_executable, _codex_home
from agentbridge.files import relative_parts
from agentbridge.reporting import _check_destination, _write_csv
from agentbridge.store import Store
from benchmark_snapshots_codex import PROJECT, STAMP, check, observed_metadata, write_file


TOOL = "compare_metadata"
FILES = 72
LIMIT = 100
DEVELOPMENT_REVISIONS = ("e8401c9", "4d55e6e", "16a8d3b")
USAGE = ("inputTokens", "cachedInputTokens", "outputTokens", "totalTokens")
COLUMNS = ("paire", "ordre", "vue", "tour", "modèle", "fichiers", "ajouts", "modifications",
           "suppressions", "appels", "octets_mcp", "durée_s", "tokens_entrée", "tokens_entrée_cache",
           "tokens_entrée_hors_cache", "tokens_sortie", "tokens_total")
RESUME_COLUMNS = ("appels_reprise", "octets_reprise")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["added", "modified", "removed"],
          "properties": {key: {"type": "integer"} for key in ("added", "modified", "removed")}}
SYSTEM_ENV = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "HOME",
              "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA"}


def mcp_arguments(root_id, view):
    return {"root_id": root_id, "view": view, "limit": LIMIT}


def validate_page(content, expected, counts, files, *, baseline=False):
    check(len(content) == 1 and content[0].get("type") == "text", "Texte de relevé absent.")
    payload = content[0]["text"]
    page = json.loads(payload)
    check(page["counts"] == counts and page["files"] == files and page["baseline_created"] == baseline
          and page["excluded_links"] == page["excluded_names"] == 0, "Compteurs du relevé inattendus.")
    cursor = None
    if expected is None:
        cursor = page["changes_cursor"]
        has_changes = any(counts.values())
        check("items" not in page and (isinstance(cursor, str) and re.fullmatch(r"c[0-9a-f]{24}:0", cursor)
                                        if has_changes else cursor is None), "Vue compteurs inattendue.")
    else:
        check(page["items"] == expected and page["total"] == len(expected)
              and page["offset"] == 0 and page["next_cursor"] is None, "Détail du relevé inattendu.")
    return len(payload.encode("utf-8")), cursor


async def prepare(binary, store, arguments, expected, counts, files, *, baseline=False):
    launch = StdioServerParameters(command=str(binary),
                                   args=["--db", str(store.path), "mcp", "--client", "codex"])
    with anyio.fail_after(20):
        async with stdio_client(launch) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            result = await client.call_tool(TOOL, arguments)
            check(not result.isError, "La préparation du relevé a échoué.")
            length, _ = validate_page([part.model_dump() for part in result.content], expected, counts, files,
                                      baseline=baseline)
            return length


def mutate(folder, turn):
    removed = range(0, turn)
    modified = range(12, 12 + turn * 2)
    added = range(72, 72 + turn)
    shift = 0 if turn == 1 else 24
    for index in removed:
        (folder / f"fichier-{index + shift:03d}.txt").unlink()
    for index in modified:
        write_file(folder, index + shift, changed=True)
    for index in added:
        write_file(folder, index + shift)
    changes = [{"path": f"fichier-{index + shift:03d}.txt", "change": change}
               for change, indices in (("added", added), ("modified", modified), ("removed", removed))
               for index in indices]
    return sorted(changes, key=lambda item: item["path"])


def development_inventory(revision):
    tree = subprocess.check_output(["git", "ls-tree", "-rlz", revision], cwd=PROJECT, timeout=15).decode("utf-8")
    inventory = {}
    for line in tree.split("\0")[:-1]:
        header, name = line.split("\t", 1)
        mode, kind, oid, size = header.split()
        check(kind == "blob" and mode in ("100644", "100755") and bool(relative_parts(name)),
              "Le scénario ne prend en charge que des fichiers Git ordinaires.")
        inventory[name] = (oid, int(size))
    check(1 <= len(inventory) <= LIMIT, "Le relevé de développement doit tenir sur une page.")
    return inventory


def materialize_revision(folder, previous, current, turn):
    changes = []
    for name in sorted(previous.keys() | current.keys(), key=lambda path: (path.casefold(), path)):
        if previous.get(name) == current.get(name):
            continue
        target = folder.joinpath(*relative_parts(name))
        if name not in current:
            target.unlink()
            change = "removed"
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as file:
                file.truncate(current[name][1])
            os.utime(target, (STAMP + turn, STAMP + turn))
            change = "modified" if name in previous else "added"
        changes.append({"path": name, "change": change})
    return changes


def check_network_routes(config):
    endpoint = config.get("chatgpt_base_url")
    check(endpoint in (None, "https://chatgpt.com/backend-api", "https://chatgpt.com/backend-api/"),
          "Le profil Codex utilise une adresse ChatGPT personnalisée.")
    overrides = ("openai_base_url", "model_providers", "model_catalog_json", "application_network",
                 "cloud", "otel", "realtime", "profile")
    check(not any(config.get(key) for key in overrides) and config.get("model_provider") in (None, "openai"),
          "Le profil Codex contient des réglages de routage ou de télémétrie personnalisés.")


def app_server_command(codex, binary, store, base, home):
    profile = home / "config.toml"
    try:
        config = tomllib.loads(profile.read_text(encoding="utf-8"))
    except FileNotFoundError:
        config = {}
    check_network_routes(config)
    entries = config.get("mcp_servers", {})
    check(isinstance(entries, dict), "La section MCP du profil Codex est invalide.")
    installed = entries.get(SERVER_NAME, {})
    expected = {"command": str(binary), "args": ["--db", str(store.path), "mcp", "--client", "codex"],
                "enabled_tools": [TOOL], "enabled": True, "required": True,
                "environment_id": "local", "tool_timeout_sec": 60,
                "startup_readiness": "connection", "default_tools_approval_mode": "auto"}
    # Codex merges nested maps. Permit only fields we replace and the stock profile marker.
    check(isinstance(installed, dict) and not set(installed) - expected.keys() - {"env"}
          and installed.get("env", {}) in ({}, {CODEX_HOME_MARKER: str(home)}),
          "Le raccordement AgentBridge du profil Codex contient des réglages personnalisés.")
    server = ",".join(f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in expected.items())
    disabled = [f'{json.dumps(name)}={{enabled=false}}' for name in entries if name != SERVER_NAME]
    settings = ["mcp_servers={" + ",".join([f"{SERVER_NAME}={{{server}}}", *disabled]) + "}"]
    for key, value in {
        "model_reasoning_effort": "low", "model_provider": "openai", "service_tier": "default",
        "web_search": "disabled", "features.apps": False, "features.plugins": False,
        "features.shell_tool": False, "features.hooks": False, "features.multi_agent_v2": False,
        "analytics.enabled": False, "feedback.enabled": False, "notify": [],
        "log_dir": str(base / "logs"), "sqlite_home": str(base / "sqlite"),
        "check_for_update_on_startup": False,
    }.items():
        settings.append(f"{key}={json.dumps(value, ensure_ascii=False)}")
    return [codex, "app-server", "--stdio", *(part for item in settings for part in ("-c", item))], expected


def validate_turn(events, arguments, expected, counts, files, previous):
    defaults = {"path": ".", "view": "changes", "limit": 30, "cursor": None, "task_id": None}
    completed = []
    call_ids = set()
    answer = None
    usage = None
    for event in events:
        method = event.get("method")
        params = event.get("params", {})
        check(method not in {"error", "model/rerouted"}, "Le tour Codex a signalé une erreur ou un changement de modèle.")
        if method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
        if method not in {"item/started", "item/completed"}:
            continue
        item = params["item"]
        kind = item["type"]
        if kind == "agentMessage" and method == "item/completed":
            answer = item["text"]
        if kind in {"agentMessage", "userMessage", "reasoning"}:
            continue
        check((kind, item.get("server"), item.get("tool")) == ("mcpToolCall", SERVER_NAME, TOOL),
              f"Action Codex supplémentaire observée ({kind}).")
        call_ids.add(item["id"])
        if method == "item/completed":
            completed.append(item)

    check(len(call_ids) == len(completed) == 1, "Le JSONL ne contient pas un unique appel MCP terminé.")
    (item,) = completed
    check(item["status"] == "completed" and not item.get("error") and isinstance(item["arguments"], dict)
          and (defaults | item["arguments"]) == (defaults | arguments), "Arguments ou état MCP inattendus.")
    octets, cursor = validate_page(item["result"]["content"], expected, counts, files)
    actual = json.loads(answer) if answer else None
    check(actual == counts and all(type(value) is int for value in actual.values()), "Les compteurs renvoyés diffèrent.")
    check(usage is not None and all(type(usage.get(key)) is int for key in USAGE), "Compteurs de tokens absents.")
    inbound, cached, outbound, total = (usage[key] - previous.get(key, 0) for key in USAGE)
    check(inbound > 0 and 0 <= cached <= inbound and outbound > 0 and total == inbound + outbound,
          "Compteurs de tokens cumulés incohérents.")
    return octets, cursor, (inbound, cached, inbound - cached, outbound, total), usage


async def conversation(codex, binary, base, pair, order, view, model, preflight=False, revisions=None):
    folder = base / f"releves-{pair}-{order}"
    folder.mkdir()
    if revisions is None:
        files = FILES
        for index in range(files):
            write_file(folder, index)
    else:
        files = len(revisions[0])
        materialize_revision(folder, {}, revisions[0], 0)
    store = Store(base / f"{pair}-{order}.sqlite3")
    root_id = store.grant("codex", folder)
    store.set_option("cache", False)
    home = _codex_home()
    command, expected_server = app_server_command(codex, binary, store, base, home)
    changes_arguments = mcp_arguments(root_id, "changes")
    await prepare(binary, store, changes_arguments, [], dict(added=0, modified=0, removed=0), files, baseline=True)
    env = {key: value for key, value in os.environ.items() if key.upper() in SYSTEM_ENV}
    env["CODEX_HOME"] = str(home)
    process = await asyncio.create_subprocess_exec(
        *command, cwd=folder, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0, limit=512 * 1024,
    )
    sequence = 0

    async def receive():
        line = await process.stdout.readline()
        check(bool(line), "Le flux JSONL de Codex est fermé.")
        return json.loads(line)

    async def request(method, params=None, *, events=None, notification=False):
        nonlocal sequence
        sequence += 1
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            message["id"] = sequence
        process.stdin.write((json.dumps(message) + "\n").encode())
        await process.stdin.drain()
        if notification:
            return None
        async with asyncio.timeout(30):
            while True:
                reply = await receive()
                if reply.get("id") == sequence and "method" not in reply:
                    check("result" in reply, f"Codex a refusé {method} (code {reply.get('error', {}).get('code')}).")
                    return reply["result"]
                if events is not None:
                    events.append(reply)

    try:
        await request("initialize", {"clientInfo": {"name": "agentbridge-snapshot-turns", "version": "1"}})
        await request("initialized", notification=True)
        effective = (await request("config/read", {"cwd": str(folder)}))["config"]
        check_network_routes(effective)
        servers = effective.get("mcp_servers", {})
        active = {name for name, settings in servers.items() if settings.get("enabled") is not False}
        server = {"startup_readiness": "connection", **servers.get(SERVER_NAME, {})}
        check(active == {SERVER_NAME} and all(server.get(key) == value for key, value in expected_server.items())
              and not set(server) - expected_server.keys() - {"env"}
              and server.get("env", {}) in ({}, {CODEX_HOME_MARKER: str(home)}),
              "Le raccordement MCP effectif diffère de la configuration du banc.")
        account = (await request("account/read", {"refreshToken": False}))["account"]
        check(isinstance(account, dict) and account.get("type") == "chatgpt", "Compte ChatGPT Codex indisponible.")
        started = await request("thread/start", {"cwd": str(folder), "ephemeral": True, "model": model,
                                                  "modelProvider": "openai", "serviceTier": "default",
                                                  "sandbox": "read-only", "approvalPolicy": "never"})
        check(started["model"] == model and started["modelProvider"] == "openai"
              and started.get("serviceTier") in {None, "default"}, "Modèle, fournisseur ou niveau de service inattendu.")
        thread = started["thread"]["id"]
        if preflight:
            catalog = await request("mcpServerStatus/list", {"serverName": SERVER_NAME})
            check(any(TOOL in entry["tools"] for entry in catalog["data"] if entry["name"] == SERVER_NAME),
                  "L’outil du banc est introuvable dans Codex.")
            print("Précontrôle Codex réussi sans tour de modèle.", flush=True)
            return []

        rows = []
        usage = {}
        arguments = mcp_arguments(root_id, view)
        for turn in (1, 2):
            if revisions is None:
                changes = mutate(folder, turn)
            else:
                changes = materialize_revision(folder, revisions[turn - 1], revisions[turn], turn)
                files = len(revisions[turn])
            counts = {key: sum(item["change"] == key for item in changes) for key in ("added", "modified", "removed")}
            expected = changes if view == "changes" else None
            if view == "full":
                expected = observed_metadata(list(folder.glob("*.txt")))
                await prepare(binary, store, changes_arguments, changes, counts, files)
            with store.connection() as database:
                before = database.execute("SELECT max(id) FROM calls").fetchone()[0]
            text = ("Relève les trois compteurs des changements du dossier. Appelle exactement une fois l’outil MCP "
                    f"AgentBridge {TOOL} avec ces paramètres JSON : {json.dumps(arguments)}. "
                    "N’utilise aucun autre outil. Recopie les trois compteurs du champ counts de cette nouvelle réponse "
                    "dans l’objet JSON final, sans texte supplémentaire.")
            events = []
            begin = time.perf_counter()
            response = await request("turn/start", {"threadId": thread, "input": [{"type": "text", "text": text}],
                                                     "effort": "low", "outputSchema": SCHEMA}, events=events)
            turn_id = response["turn"]["id"]
            async with asyncio.timeout(120):
                while True:
                    event = await receive()
                    params = event.get("params", {})
                    if event.get("method") and "id" in event:
                        raise RuntimeError("Codex a tenté une demande d’approbation imprévue.")
                    if params.get("threadId") != thread:
                        continue
                    if event.get("method") == "turn/completed" and params["turn"]["id"] == turn_id:
                        final = params["turn"]
                        failure = (final.get("error") or {}).get("codexErrorInfo") or "inconnu"
                        if isinstance(failure, dict):
                            failure = next(iter(failure), "inconnu")
                        check(final["status"] == "completed", f"Le tour Codex n’a pas abouti ({failure}).")
                        break
                    if params.get("turnId") == turn_id:
                        events.append(event)
            duration = round(time.perf_counter() - begin, 3)
            octets, cursor, tokens, usage = validate_turn(events, arguments, expected, counts, files, usage)
            with store.connection() as database:
                journal = [tuple(row) for row in database.execute(
                    "SELECT tool, ok, bytes FROM calls WHERE id > ? ORDER BY id", (before,))]
            check(journal == [(TOOL, 1, octets)], "Le journal SQLite diverge de la trace JSONL.")
            row = (pair, order, view, turn, model, files, *counts.values(), len(journal), octets, duration, *tokens)
            columns = COLUMNS
            if revisions is not None:
                columns += RESUME_COLUMNS
                resume = 0
                if cursor:
                    resume = await prepare(binary, store, changes_arguments | {"cursor": cursor}, changes, counts, files)
                    with store.connection() as database:
                        record = database.execute("SELECT tool, ok, bytes FROM calls ORDER BY id DESC LIMIT 1").fetchone()
                    check(tuple(record) == (TOOL, 1, resume), "La reprise des détails diffère du journal.")
                row += (int(bool(cursor)), resume)
            rows.append(row)
            print(json.dumps(dict(zip(columns, row, strict=True)), ensure_ascii=True), flush=True)
        return rows
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 6)
        except TimeoutError:
            process.kill()
            await process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--pairs", default=2, type=int, choices=(1, 2))
    parser.add_argument("--development", action="store_true", help="mesurer compteurs et différences sur les relevés du dépôt")
    parser.add_argument("--preflight", action="store_true", help="contrôler la configuration sans appeler le modèle")
    args = parser.parse_args()
    codex = _codex_executable()
    version_expected = "1.0.0" if args.development else "0.1.6"
    binary = PROJECT / "dist" / version_expected / "AgentBridge" / "AgentBridgeMcp.exe"
    if not codex or not binary.is_file() or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", args.model):
        parser.error(f"Vérifiez Codex CLI, le binaire AgentBridge {version_expected} et le nom du modèle.")
    try:
        version = subprocess.run([str(binary), "--version"], capture_output=True, text=True, timeout=15, check=True)
        check(version.stdout.strip() == version_expected, f"Le binaire du banc doit être AgentBridge {version_expected}.")
        _check_destination(args.csv, None)
        revisions = tuple(map(development_inventory, DEVELOPMENT_REVISIONS)) if args.development else None
        first, second = ("changes", "counts") if args.development else ("full", "changes")
        columns = COLUMNS + RESUME_COLUMNS if args.development else COLUMNS
        with TemporaryDirectory(prefix="agentbridge-releves-multitour-") as root:
            base = Path(root)
            rows = []
            for pair in range(1, args.pairs + 1):
                views = (first, second) if pair % 2 else (second, first)
                for order, view in enumerate(views, 1):
                    rows.extend(asyncio.run(conversation(codex, binary, base, pair, order, view, args.model,
                                                         args.preflight, revisions)))
                    if args.preflight:
                        return
                _write_csv(args.csv, columns, rows)
    except (OSError, RuntimeError, ValueError, TimeoutError, subprocess.SubprocessError, ExceptionGroup) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
