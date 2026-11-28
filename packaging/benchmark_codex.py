"""Comparer les vues MCP d'AgentBridge sur des fichiers réels avec Codex CLI."""

import argparse
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agentbridge import __version__
from agentbridge.connection import SERVER_NAME, _codex_executable
from agentbridge.reporting import _check_destination, _write_csv
from agentbridge.store import BridgeError, Store


PROJECT = Path(__file__).resolve().parents[1]
COUNTERS = (
    "paire", "vue", "modèle", "fichiers", "appels", "octets_mcp", "durée_s",
    "tokens_entrée", "tokens_entrée_cache", "tokens_entrée_hors_cache", "tokens_sortie", "tokens_total",
)
OUTPUT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["paths"],
    "properties": {"paths": {"type": "array", "items": {"type": "string"}}},
}


def event_objects(stdout: str) -> list[dict]:
    events = []
    for line in stdout.splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def measured_usage(events: list[dict]) -> tuple:
    usage = next((event.get("usage") for event in reversed(events) if event.get("type") == "turn.completed"), None)
    if not isinstance(usage, dict):
        return (None,) * 5
    inbound, cached, outbound = (usage.get(key) for key in ("input_tokens", "cached_input_tokens", "output_tokens"))
    inbound, cached, outbound = (value if type(value) is int and value >= 0 else None
                                  for value in (inbound, cached, outbound))
    uncached = inbound - cached if inbound is not None and cached is not None and cached <= inbound else None
    total = inbound + outbound if inbound is not None and outbound is not None else None
    return inbound, cached, uncached, outbound, total


def verified_trace(events: list[dict], arguments: dict) -> bool:
    completed = []
    call_ids = set()
    for event in events:
        if event.get("type") in {"error", "turn.failed"}:
            return False
        if event.get("type") not in {"item.started", "item.updated", "item.completed"}:
            continue
        item = event.get("item")
        if not isinstance(item, dict):
            return False
        if item.get("type") in ("agent_message", "reasoning"):
            continue
        if (item.get("type"), item.get("server"), item.get("tool")) != ("mcp_tool_call", SERVER_NAME, "search_files"):
            return False
        if not isinstance(item.get("id"), str) or not item["id"]:
            return False
        call_ids.add(item["id"])
        if event["type"] == "item.completed":
            completed.append(item)
    if len(call_ids) != 1 or len(completed) != 1:
        return False
    (call,) = completed
    defaults = {"path": ".", "recursive": True, "view": "metadata", "cursor": None, "task_id": None}
    received = call.get("arguments")
    return (call.get("status") == "completed" and call.get("error") is None
            and isinstance(received, dict) and (defaults | received) == (defaults | arguments))


async def preflight(server: Path, scope: Path, pattern: str, expected: list[str], base: Path) -> None:
    store = Store(base / "preflight.sqlite3")
    root_id = store.grant("codex", scope)
    store.set_option("cache", False)
    launch = StdioServerParameters(command=str(server), args=["--db", str(store.path), "mcp", "--client", "codex"],
                                   cwd=base)
    sizes = {}
    exclusions = {}
    limit = 5
    with anyio.fail_after(30):
        async with stdio_client(launch) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                for view in ("metadata", "paths"):
                    cursor = None
                    sizes[view] = 0
                    exclusions[view] = []
                    for offset in range(0, len(expected), limit):
                        response = await session.call_tool("search_files", {
                            "root_id": root_id, "pattern": pattern, "view": view, "limit": limit, "cursor": cursor,
                            "fresh": True,
                        })
                        if response.isError or len(response.content) != 1 or response.content[0].type != "text":
                            raise RuntimeError(f"Précontrôle MCP en échec pour la vue {view}.")
                        payload = response.content[0].text
                        page = json.loads(payload)
                        items = page["items"]
                        paths = [item["path"] for item in items] if view == "metadata" else items
                        cursor = page["next_cursor"]
                        if (paths != expected[offset:offset + limit] or page["total"] != len(expected)
                                or page["offset"] != offset or bool(cursor) != (offset + limit < len(expected))):
                            raise RuntimeError(f"Pagination différente de l’inventaire pour la vue {view}.")
                        exclusions[view].append((page["excluded_links"], page["excluded_names"]))
                        sizes[view] += len(payload.encode("utf-8"))
    if exclusions["metadata"] != exclusions["paths"] or sizes["paths"] >= sizes["metadata"]:
        raise RuntimeError("Le précontrôle ne confirme pas l’équivalence des exclusions et les réponses plus courtes.")
    print(f"Précontrôle MCP sans modèle : {len(expected)} fichiers, {(len(expected) + limit - 1) // limit} pages par vue, "
          f"{sizes['metadata']} -> {sizes['paths']} octets.", flush=True)


def run_sample(codex: str, server: Path, model: str, scope: Path, pattern: str,
               expected: list[str], pair: int, view: str, base: Path, schema: Path) -> tuple:
    directory = base / f"{pair}-{view}"
    directory.mkdir()
    store = Store(directory / "history.sqlite3")
    root_id = store.grant("codex", scope)
    store.set_option("cache", False)
    answer = directory / "last.json"
    arguments = {"root_id": root_id, "path": ".", "pattern": pattern, "recursive": True,
                 "fresh": True, "limit": 100, "view": view}
    settings = {
        "model_reasoning_effort": "low",
        "web_search": "disabled",
        "features.apps": False,
        "features.plugins": False,
        "features.shell_tool": False,
        "analytics.enabled": False,
        "feedback.enabled": False,
        "mcp_servers.agentbridge.command": str(server),
        "mcp_servers.agentbridge.args": ["--db", str(store.path), "mcp", "--client", "codex"],
        "mcp_servers.agentbridge.enabled_tools": ["search_files"],
        "mcp_servers.agentbridge.required": True,
        "mcp_servers.agentbridge.startup_readiness": "connection",
        "mcp_servers.agentbridge.default_tools_approval_mode": "auto",
    }
    command = [codex, "-a", "never", "exec", "--json", "--ephemeral", "--ignore-user-config",
               "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(directory), "--model", model,
               "--output-schema", str(schema), "--output-last-message", str(answer)]
    for key, value in settings.items():
        command.extend(("-c", f"{key}={json.dumps(value, ensure_ascii=False)}"))
    prompt = (
        "Effectue un inventaire des chemins de la distribution AgentBridge. "
        "Appelle exactement une fois l'outil MCP agentbridge search_files. "
        f"Paramètres JSON : {json.dumps(arguments, ensure_ascii=False)}. "
        "Ne fais aucun autre appel. Retourne uniquement un objet JSON paths contenant, dans le même ordre, "
        "les chemins de items. Si les éléments sont des objets, utilise leur champ path. Garde tous les chemins."
    )
    command.append(prompt)
    api_overrides = {"OPENAI_API_KEY", "CODEX_API_KEY", "AZURE_OPENAI_API_KEY", "OPENAI_BASE_URL"}
    environment = {key: value for key, value in os.environ.items() if key.upper() not in api_overrides}
    before = time.perf_counter()
    result = subprocess.run(command, cwd=directory, env=environment, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=140)
    elapsed = round(time.perf_counter() - before, 3)
    events = event_objects(result.stdout)
    with store.connection() as db:
        calls = db.execute("SELECT tool, ok, bytes FROM calls ORDER BY id").fetchall()
    trace_ok = verified_trace(events, arguments)
    try:
        actual = json.loads(answer.read_text(encoding="utf-8"))["paths"]
    except (OSError, ValueError, KeyError, TypeError):
        actual = None
    if (result.returncode or len(calls) != 1 or calls[0]["tool"] != "search_files"
            or not calls[0]["ok"] or not trace_ok or actual != expected):
        raise RuntimeError(f"Paire {pair}, vue {view} : résultat incomplet ou différent de l’inventaire local "
                           f"(code Codex {result.returncode}, {len(calls)} appel(s) AgentBridge, "
                           f"trace {'valide' if trace_ok else 'invalide'}, inventaire {'valide' if actual == expected else 'invalide'}).")
    row = (pair, view, model, len(expected), len(calls), calls[0]["bytes"], elapsed, *measured_usage(events))
    print(json.dumps(dict(zip(COUNTERS, row, strict=True)), ensure_ascii=True), flush=True)
    return row


def main() -> None:
    release = PROJECT / "dist" / __version__ / "AgentBridge"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path, help="CSV des mesures, sans chemins ni réponses")
    parser.add_argument("--scope", type=Path, default=release / "_internal", help="dossier à inventorier")
    parser.add_argument("--pattern", default="*.tcl", help="motif du nom de fichier")
    parser.add_argument("--pairs", type=int, choices=range(1, 6), default=2, help="nombre de paires, deux tours par paire")
    parser.add_argument("--model", default="gpt-6.2-sol", help="même modèle Codex pour toutes les sessions")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model):
        parser.error("Identifiant de modèle invalide.")
    if not args.csv.parent.is_dir():
        parser.error("Le dossier de destination du CSV doit exister.")
    if any(char in args.pattern for char in "/\\") or not args.pattern or len(args.pattern) > 128:
        parser.error("Indiquez un motif de nom simple, par exemple *.tcl.")
    codex, server = _codex_executable(), release / "AgentBridgeMcp.exe"
    if not codex or not server.is_file():
        parser.error("Installez Codex CLI et construisez le paquet Windows de cette version.")
    scope = args.scope.absolute()
    paths = [path.relative_to(scope).as_posix() for path in scope.rglob(args.pattern, case_sensitive=False)
             if path.is_file()]
    if not 1 <= len(paths) <= 100:
        parser.error("Le scénario doit trouver entre 1 et 100 fichiers. Choisissez un sous-dossier ou un autre motif.")
    paths.sort(key=lambda name: (name.casefold(), name))
    rows = []
    try:
        _check_destination(args.csv, None)
        with tempfile.TemporaryDirectory(prefix="agentbridge-codex-pairs-") as folder:
            base = Path(folder)
            anyio.run(preflight, server, scope, args.pattern, paths, base)
            schema = base / "schema.json"
            schema.write_text(json.dumps(OUTPUT_SCHEMA), encoding="utf-8")
            for pair in range(1, args.pairs + 1):
                for view in (("metadata", "paths") if pair % 2 else ("paths", "metadata")):
                    rows.append(run_sample(codex, server, args.model, scope, args.pattern, paths, pair, view, base, schema))
        _write_csv(args.csv, COUNTERS, rows)
    except (BridgeError, ExceptionGroup, OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
