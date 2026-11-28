"""Local client detection, stdio launch configuration and Codex registration."""

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from threading import Lock


CLIENT_NAMES = {"codex": "Codex", "claude": "Claude Desktop", "cursor": "Cursor"}
SERVER_NAME = "agentbridge"
CODEX_HOME_MARKER = "AGENTBRIDGE_CODEX_HOME"
MCP_EXECUTABLE = "AgentBridgeMcp.exe"
CODEX_PACKAGE_FAMILY = "OpenAI.Codex_2p2nqsd0c76g0"
CLAUDE_PACKAGE_FAMILY = "Claude_pzs8sxrjxfjjc"
_codex_changes = Lock()


@dataclass(frozen=True)
class CodexStatus:
    state: str
    detail: str


def launch_command(db_path: Path | str, client: str) -> list[str]:
    if client not in CLIENT_NAMES:
        raise ValueError("Client AgentBridge inconnu.")
    executable = Path(sys.executable).absolute()
    if getattr(sys, "frozen", False):
        launch = [str(executable.with_name(MCP_EXECUTABLE))]
    else:
        launch = [str(executable), "-m", "agentbridge"]
    return [*launch, "--db", str(Path(db_path).resolve()), "mcp", "--client", client]


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _package_locations(family: str) -> Iterator[Path]:
    if os.name != "nt":
        return

    import ctypes
    from ctypes import wintypes

    kernel = ctypes.windll.kernel32
    size_pointer = ctypes.POINTER(wintypes.UINT)
    get_packages = kernel.GetPackagesByPackageFamily
    get_packages.argtypes = [wintypes.LPCWSTR, size_pointer, ctypes.POINTER(wintypes.LPWSTR),
                             size_pointer, wintypes.LPWSTR]
    get_path = kernel.GetPackagePathByFullName
    get_path.argtypes = [wintypes.LPCWSTR, size_pointer, wintypes.LPWSTR]

    insufficient_buffer = 122
    count = wintypes.UINT()
    length = wintypes.UINT()
    if get_packages(family, ctypes.byref(count), None, ctypes.byref(length), None) != insufficient_buffer:
        return
    names = (wintypes.LPWSTR * count.value)()
    buffer = ctypes.create_unicode_buffer(length.value)
    if get_packages(family, ctypes.byref(count), names, ctypes.byref(length), buffer) != 0:
        return
    for index in range(count.value):
        length = wintypes.UINT()
        if get_path(names[index], ctypes.byref(length), None) != insufficient_buffer:
            continue
        path = ctypes.create_unicode_buffer(length.value)
        if get_path(names[index], ctypes.byref(length), path) == 0:
            yield Path(path.value)


def _codex_executable() -> str | None:
    name = "codex.exe" if os.name == "nt" else "codex"
    # An explicit search avoids the Windows fallback to the working directory or batch shims.
    for directory in os.get_exec_path():
        base = Path(directory.strip('"'))
        candidate = base / name
        if base.is_absolute() and _is_file(candidate) and os.access(candidate, os.X_OK):
            return str(candidate)
    local = os.environ.get("LOCALAPPDATA")
    if os.name == "nt" and local:
        candidate = Path(local) / "Programs" / "OpenAI" / "Codex" / "bin" / name
        if candidate.is_absolute() and _is_file(candidate) and os.access(candidate, os.X_OK):
            return str(candidate)
    for package in _package_locations(CODEX_PACKAGE_FAMILY):
        candidate = package / "app" / "resources" / name
        if _is_file(candidate) and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _any_path(root: str, *relative_paths: str) -> bool:
    base = os.environ.get(root)
    return bool(base and any(_is_file(Path(base) / item) for item in relative_paths))


def detect_clients() -> dict[str, bool]:
    return {
        "codex": bool(_codex_executable())
        or _any_path("LOCALAPPDATA", "Microsoft/WindowsApps/Codex.exe", "Programs/Codex/Codex.exe")
        or next(_package_locations(CODEX_PACKAGE_FAMILY), None) is not None,
        "claude": _any_path("LOCALAPPDATA", "AnthropicClaude/Claude.exe",
                            "Programs/Claude/Claude.exe", "Microsoft/WindowsApps/Claude.exe")
        or _has_legacy_claude()
        or next(_package_locations(CLAUDE_PACKAGE_FAMILY), None) is not None,
        "cursor": _any_path("LOCALAPPDATA", "Programs/cursor/Cursor.exe", "Microsoft/WindowsApps/Cursor.exe")
        or _any_path("ProgramFiles", "Cursor/Cursor.exe"),
    }


def _has_legacy_claude() -> bool:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return False
    try:
        return any(_is_file(path) for path in (Path(local) / "AnthropicClaude").glob("app-*/Claude.exe"))
    except OSError:
        return False


def _codex_home() -> Path:
    return (Path.home() / (os.environ.get("CODEX_HOME") or ".codex")).resolve()


def config_snippet(client: str, db_path: Path | str) -> str:
    command, *arguments = launch_command(db_path, client)
    if client == "codex":
        return (
            f"[mcp_servers.{SERVER_NAME}]\n"
            f"command = {json.dumps(command, ensure_ascii=False)}\n"
            f"args = {json.dumps(arguments, ensure_ascii=False)}\n"
            f"\n[mcp_servers.{SERVER_NAME}.env]\n"
            f"{CODEX_HOME_MARKER} = {json.dumps(str(_codex_home()), ensure_ascii=False)}\n"
        )
    entry = {"command": command, "args": arguments}
    if client == "cursor":
        entry["type"] = "stdio"
    return json.dumps({"mcpServers": {SERVER_NAME: entry}}, ensure_ascii=False, indent=2)


def _json_config_paths(client: str, *, include_inactive: bool = False) -> Iterator[Path]:
    if client == "cursor":
        yield Path.home() / ".cursor" / "mcp.json"
    elif client == "claude":
        relative = Path("Claude", "claude_desktop_config.json")
        local = os.environ.get("LOCALAPPDATA")
        if local and (include_inactive or next(_package_locations(CLAUDE_PACKAGE_FAMILY), None) is not None):
            desktop_data = Path(local) / "Claude-Data" / CLAUDE_PACKAGE_FAMILY.lower()
            if desktop_data.is_dir():
                yield desktop_data / relative.name
                if not include_inactive:
                    return
            yield Path(local) / "Packages" / CLAUDE_PACKAGE_FAMILY / "LocalCache" / "Roaming" / relative
        roaming = os.environ.get("APPDATA")
        if roaming:
            yield Path(roaming) / relative


def _transport_state(transport: object, db_path: Path | str, client: str) -> str:
    default_type = None if client == "codex" else "stdio"
    if (
        not isinstance(transport, dict)
        or transport.get("type", default_type) != "stdio"
        or not isinstance(transport.get("command"), str)
        or any(transport.get(key) for key in ("url", "cwd", "envFile", "env_vars"))
    ):
        return "conflict"
    environment = transport.get("env")
    if environment and (client != "codex" or environment != {CODEX_HOME_MARKER: str(_codex_home())}):
        return "conflict"

    expected, *arguments = launch_command(db_path, client)
    actual = transport["command"]
    if os.path.normcase(actual) == os.path.normcase(expected):
        return "configured" if transport.get("args") == arguments else "conflict"
    path = Path(actual)
    if (
        path.is_absolute()
        and path.name.casefold() == MCP_EXECUTABLE.casefold()
        and transport.get("args") == arguments[arguments.index("--db"):]
    ):
        return "other_install"
    return "conflict"


def client_config_status(client: str, db_path: Path | str) -> CodexStatus:
    """Inspect the user's client configuration without starting its configured command."""
    if client == "codex":
        status = codex_status(db_path)
        if status.state == "unavailable":
            directory = _codex_home()
            if _is_file(directory / "config.toml"):
                return CodexStatus("file_only", "Fichier de configuration utilisateur trouvé. La CLI Codex est requise pour vérifier l’entrée MCP.")
        return status
    if client not in CLIENT_NAMES:
        raise ValueError("Client AgentBridge inconnu.")

    for path in _json_config_paths(client):
        try:
            config = json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            return CodexStatus("error", "Le fichier de configuration utilisateur est illisible ou invalide.")
        break
    else:
        return CodexStatus("not_configured", "Aucun fichier de configuration utilisateur trouvé.")

    entries = config.get("mcpServers", {}) if isinstance(config, dict) else None
    if not isinstance(entries, dict):
        return CodexStatus("error", "Le format de configuration MCP utilisateur est invalide.")
    if SERVER_NAME not in entries:
        return CodexStatus("file_only", "Fichier de configuration utilisateur trouvé, sans entrée AgentBridge.")

    state = _transport_state(entries[SERVER_NAME], db_path, client)
    details = {
        "configured": "Entrée AgentBridge de ce profil trouvée dans la configuration utilisateur.",
        "other_install": "L’entrée AgentBridge utilisateur pointe vers un autre dossier d’installation.",
        "conflict": "Une autre configuration MCP utilisateur utilise le nom agentbridge.",
    }
    return CodexStatus(state, details[state])


def _run_codex(executable: str, *arguments: str) -> str:
    try:
        result = subprocess.run(
            [executable, "mcp", *arguments],
            cwd=Path.home(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Le délai de réponse de la CLI Codex a été dépassé.") from None
    except OSError:
        raise RuntimeError("Impossible de démarrer la CLI Codex.") from None
    if result.returncode:
        # Codex diagnostics can contain paths or credentials from unrelated MCP entries.
        raise RuntimeError(f"La commande Codex MCP a échoué (code {result.returncode}).")
    return result.stdout


def _status(executable: str, db_path: Path | str) -> CodexStatus:
    try:
        entries = json.loads(_run_codex(executable, "list", "--json"))
    except json.JSONDecodeError:
        raise RuntimeError("La réponse MCP de Codex est illisible.") from None
    if not isinstance(entries, list) or any(not isinstance(item, dict) or "name" not in item for item in entries):
        raise RuntimeError("Le format de configuration MCP de Codex est inconnu.")

    entry = next((item for item in entries if item["name"] == SERVER_NAME), None)
    if entry is None:
        return CodexStatus("not_configured", "AgentBridge peut être relié à Codex.")

    state = _transport_state(entry.get("transport"), db_path, "codex")
    if state == "configured":
        if entry.get("enabled") is False:
            return CodexStatus("disabled", "Entrée MCP désactivée. Réactivez AgentBridge dans les paramètres de Codex.")
        if not entry["transport"].get("env"):
            return CodexStatus("legacy", "Entrée MCP sans profil explicite. Retirez-la puis reliez AgentBridge pour l’accès automatique aux dossiers.")
        return CodexStatus("configured", "Entrée MCP configurée. Redémarrez Codex pour l’appliquer.")
    if state == "other_install":
        return CodexStatus("other_install", "L’entrée AgentBridge de Codex pointe vers un autre dossier d’installation.")
    return CodexStatus("conflict", "Une autre configuration Codex utilise déjà le nom agentbridge.")


def codex_status(db_path: Path | str) -> CodexStatus:
    executable = _codex_executable()
    if executable is None:
        return CodexStatus("unavailable", "CLI Codex introuvable. Vous pouvez copier le bloc TOML.")
    try:
        return _status(executable, db_path)
    except RuntimeError as error:
        return CodexStatus("error", str(error))


def _change_codex(db_path: Path | str, connect: bool) -> None:
    executable = _codex_executable()
    if executable is None:
        raise RuntimeError("CLI Codex introuvable.")
    with _codex_changes:
        status = _status(executable, db_path)
        if status.state in {"conflict", "other_install"} or (connect and status.state in {"disabled", "legacy"}):
            raise RuntimeError(status.detail)
        if connect and status.state == "not_configured":
            _run_codex(executable, "add", SERVER_NAME, "--env", f"{CODEX_HOME_MARKER}={_codex_home()}",
                       "--", *launch_command(db_path, "codex"))
            status = _status(executable, db_path)
            if status.state == "disabled":
                raise RuntimeError(status.detail)
            if status.state != "configured":
                raise RuntimeError("Codex ne confirme pas l’ajout de l’entrée AgentBridge.")
        elif not connect and status.state in {"configured", "legacy", "disabled"}:
            _run_codex(executable, "remove", SERVER_NAME)
            if _status(executable, db_path).state != "not_configured":
                raise RuntimeError("Codex ne confirme pas le retrait de l’entrée AgentBridge.")


def connect_codex(db_path: Path | str) -> None:
    _change_codex(db_path, connect=True)


def disconnect_codex(db_path: Path | str) -> None:
    _change_codex(db_path, connect=False)
