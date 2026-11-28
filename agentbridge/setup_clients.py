"""Raccordement des clients locaux par l’installateur Windows."""

import hashlib
import json
import os
import re
import stat
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile

from .connection import (CLIENT_NAMES, SERVER_NAME, _codex_home, _json_config_paths, _transport_state,
                         codex_status, config_snippet, detect_clients)
from .files import _guard, _reparse
from .store import BridgeError, Store

CODEX_PREVIOUS_COMMAND = "# AgentBridge Windows Setup previous command: "


def _config_bytes(path: Path) -> bytes | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Fichier de configuration lié ou invalide.")
    return path.read_bytes()


def _write_config(path: Path, before: bytes | None, after: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".agentbridge-", delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(after)
        if before is None:
            os.link(temp, path)  # Publish a complete new file only if the destination is still absent.
        else:
            if _config_bytes(path) != before:
                raise ValueError("La configuration a changé pendant l’installation.")
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _codex_config(store: Store, remove: bool) -> str:
    path = _codex_home() / "config.toml"
    original = _config_bytes(path)
    content = (original or b"").decode("utf-8")
    config = tomllib.loads(content)
    servers = config.get("mcp_servers", {})
    if not isinstance(servers, dict):
        return "conflict"
    entry = servers.get(SERVER_NAME)
    snippet = config_snippet("codex", store.path)
    expected = tomllib.loads(snippet)["mcp_servers"][SERVER_NAME]
    env_snippet = snippet.split("\n\n", 1)[1]
    blocks = [f"\n\n# AgentBridge Windows Setup\n{part}# End AgentBridge Windows Setup\n"
              for part in (snippet, env_snippet)]
    if remove:
        if not isinstance(entry, dict) or entry.get("env") != expected["env"]:
            return "untouched"
        migrated = _codex_command_line(content)
        if migrated and migrated[1] is not None:
            line, previous = migrated
            if entry.get("command") == expected["command"] and entry.get("args") == expected["args"]:
                start, marker = previous
                old_line = json.loads(marker[len(CODEX_PREVIOUS_COMMAND):])
                old_command = tomllib.loads(old_line).get("command") if isinstance(old_line, str) else None
                if isinstance(old_command, str) and Path(old_command).is_absolute() and Path(old_command).name.casefold() == "agentbridgemcp.exe":
                    stripped = content[:start] + old_line + content[line.end():]
                    stripped = stripped.replace(blocks[1], "", 1)
                    remainder = dict(entry, command=old_command)
                    if blocks[1] in content:
                        remainder.pop("env")
                    if tomllib.loads(stripped) == config | {"mcp_servers": servers | {SERVER_NAME: remainder}}:
                        _write_config(path, original, stripped.encode("utf-8"))
                        return "restored"
            return "untouched"
        for index, block in enumerate(blocks):
            if block in content and (entry == expected if index == 0 else True):
                stripped = content.replace(block, "", 1)
                updated = tomllib.loads(stripped).get("mcp_servers", {}).get(SERVER_NAME)
                expected_remainder = None if index == 0 else {key: val for key, val in entry.items() if key != "env"}
                if updated == expected_remainder:
                    _write_config(path, original, stripped.encode("utf-8"))
                    return "removed"
        return "untouched"

    status = codex_status(store.path).state
    if status == "configured":
        return status
    if status == "not_configured" and entry is None:
        updated = content + blocks[0]
    elif (status == "legacy" and isinstance(entry, dict) and "env" not in entry
          and _transport_state({"type": "stdio"} | entry, store.path, "codex") == "configured"):
        updated = content + blocks[1]
    elif (status == "other_install" and isinstance(entry, dict) and entry.get("enabled") is not False
          and _transport_state({"type": "stdio"} | entry, store.path, "codex") == "other_install"
          and _is_previous_bundle(entry.get("command"))):
        position = _codex_command_line(content)
        if position is None or position[1] is not None:
            return "conflict"
        line = position[0]
        if tomllib.loads(line[0]).get("command") != entry["command"]:
            return "conflict"
        updated = (content[:line.start()] + CODEX_PREVIOUS_COMMAND + json.dumps(line[0], ensure_ascii=False) + "\n"
                   + f"command = {json.dumps(expected['command'], ensure_ascii=False)}" + content[line.end():])
        if "env" not in entry:
            updated += blocks[1]
        expected_config = config | {"mcp_servers": servers | {SERVER_NAME: entry | expected}}
        if tomllib.loads(updated) != expected_config:
            return "conflict"
    else:
        return status
    tomllib.loads(updated)
    _write_config(path, original, updated.encode("utf-8"))
    return codex_status(store.path).state


def _is_previous_bundle(command: object) -> bool:
    if not isinstance(command, str):
        return False
    path = Path(command)
    if not path.is_absolute() or path.name.casefold() != "agentbridgemcp.exe":
        return False
    runtime = path.parent / "_internal"
    try:
        with _guard(runtime):
            return all(stat.S_ISREG(info.st_mode) and not _reparse(info) for info in (
                path.lstat(), path.with_name("AgentBridge.exe").lstat(), (runtime / "python312.dll").lstat(),
            ))
    except (BridgeError, OSError):
        return False


def _codex_command_line(content: str):
    header = re.search(r"(?m)^\[mcp_servers\.agentbridge\][ \t]*(?:#[^\n]*)?\r?$", content)
    if header is None:
        return None
    next_section = re.compile(r"(?m)^[ \t]*\[").search(content, header.end())
    line = re.compile(r"(?m)^command[ \t]*=[^\r\n]+").search(content, header.end(),
                                                              next_section.start() if next_section else len(content))
    if line is None:
        return None
    start = content.rfind("\n", header.end(), line.start() - 1) + 1
    previous = content[start:line.start()].rstrip("\r\n") if start > header.end() else ""
    return line, (start, previous) if previous.startswith(CODEX_PREVIOUS_COMMAND) else None


def _unique_json(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Clé JSON en double.")
    return result


def _claude_extension_exists(paths: list[Path]) -> bool:
    for path in paths:
        for manifest in (path.parent / "Claude Extensions").glob("*agentbridge*/manifest.json"):
            if json.loads(manifest.read_text(encoding="utf-8-sig")).get("name") == SERVER_NAME:
                return True
    return False


def _json_owner_key(client: str, path: Path) -> str:
    location = hashlib.sha256(os.path.normcase(str(path.absolute())).encode()).hexdigest()
    return f"setup_connection_{client}_{location}"


def _json_settings(original: bytes | None):
    settings = json.loads((b"{}" if original is None else original).decode("utf-8-sig"), object_pairs_hook=_unique_json)
    if not isinstance(settings, dict) or not isinstance(servers := settings.setdefault("mcpServers", {}), dict):
        return None
    return settings, servers


def _write_json_config(path: Path, original: bytes | None, settings: dict):
    _write_config(path, original, (json.dumps(settings, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def _json_config(store: Store, client: str, remove: bool) -> str:
    paths = list(dict.fromkeys(_json_config_paths(client, include_inactive=remove)))
    expected = json.loads(config_snippet(client, store.path))["mcpServers"][SERVER_NAME]
    if remove:
        settings = store.settings()
        removed = False
        failed = False
        for path in paths:
            key = _json_owner_key(client, path)
            if not settings.get(key):
                continue
            try:
                original = _config_bytes(path)
                if original is None:
                    continue
                parsed = _json_settings(original)
                if parsed is None:
                    continue
                config, servers = parsed
                if servers.get(SERVER_NAME) == expected:
                    del servers[SERVER_NAME]
                    _write_json_config(path, original, config)
                    store.mark_setup_connection(key, False)
                    removed = True
            except (OSError, ValueError, RecursionError):
                failed = True
        if failed:
            return "error"
        return "removed" if removed else "untouched"

    existing = [(path, content) for path in paths if (content := _config_bytes(path)) is not None]
    if len(existing) > 1 or not paths:
        return "conflict"
    path, original = existing[0] if existing else (paths[0], None)
    parsed = _json_settings(original)
    if parsed is None:
        return "conflict"
    config, servers = parsed
    if SERVER_NAME in servers:
        entry = servers[SERVER_NAME]
        if isinstance(entry, dict) and (entry.get("enabled") is False or entry.get("disabled") is True):
            return "disabled"
        return _transport_state(entry, store.path, client)
    if client == "claude" and _claude_extension_exists(paths):
        return "existing_extension"
    servers[SERVER_NAME] = expected
    _write_json_config(path, original, config)
    store.mark_setup_connection(_json_owner_key(client, path), True)
    return "configured"


def setup_clients(store: Store, *, remove: bool = False) -> dict[str, str]:
    detected = {} if remove else detect_clients()
    settings = store.settings()
    results = {}
    for client in CLIENT_NAMES:
        if not remove and (not detected[client] or not settings[f"enabled_{client}"]):
            results[client] = "absent" if not detected[client] else "disabled"
            continue
        try:
            state = _codex_config(store, remove) if client == "codex" else _json_config(store, client, remove)
            if not remove and state in ("configured", "existing_extension"):
                store.enable_installed_workspaces(client)
        except (OSError, ValueError, RecursionError):
            state = "error"
        results[client] = state
    return results
