"""Racines locales automatiques acceptées depuis la session MCP."""

import os
import tomllib
from pathlib import Path
from secrets import randbits
from urllib.parse import unquote, urlsplit

import anyio
from mcp.shared.exceptions import McpError
from mcp.types import ClientCapabilities, RootsCapability

from .connection import CODEX_HOME_MARKER, SERVER_NAME
from .files import _guard
from .store import BridgeError

ROOTS_CAPABILITY = ClientCapabilities(roots=RootsCapability())
CODEX_SANDBOX_STATE = "codex/sandbox-state"


def _protected(path: Path) -> bool:
    if len(path.parts) < 2 or any(part.casefold() == "appdata" for part in path.parts):
        return True

    try:
        profile = Path.home()
    except RuntimeError:
        return True
    if profile.is_relative_to(path) or path.parent == profile.parent:
        return True

    one_drives = {profile / "OneDrive"}
    one_drives.update(Path(os.environ[key]) for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
                      if os.environ.get(key))
    for candidate in (path, path.parent):
        if candidate.parent == profile and candidate.name.casefold().startswith("onedrive - "):
            one_drives.add(candidate)
    broad_names = ("Documents", "Desktop", "Downloads")
    broad_folders = one_drives | {parent / name for parent in (profile, *one_drives) for name in broad_names}
    if path in broad_folders:
        return True

    system_paths = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData",
                    "APPDATA", "LOCALAPPDATA")
    protected = [Path(os.environ[key]) for key in system_paths if os.environ.get(key)]
    if os.name == "nt":
        protected.extend(Path(path.anchor, name) for name in (
            "Windows", "Windows.old", "Program Files", "Program Files (x86)", "ProgramData",
            "$Recycle.Bin", "System Volume Information", "Recovery", "Boot", "PerfLogs",
        ))
    else:
        protected.extend(Path(path.anchor, name) for name in ("etc", "boot", "sys", "proc", "usr", "var", "dev"))
    return any(path.is_relative_to(folder) or folder.is_relative_to(path) for folder in protected if folder.is_absolute())


def _validated(path: Path) -> Path | None:
    if not path.is_absolute() or _protected(path):
        return None
    try:
        # Resolve Windows short names while the guard holds directory handles against substitution.
        with _guard(path):
            resolved = path.resolve(strict=True)
            return None if _protected(resolved) else resolved
    except (BridgeError, OSError, RuntimeError, ValueError):
        return None


def _file_uri(uri: str) -> Path | None:
    try:
        parsed = urlsplit(uri)
        if parsed.scheme != "file" or parsed.netloc or parsed.query or parsed.fragment:
            return None
        path = unquote(parsed.path, encoding="utf-8", errors="strict")
    except ValueError:
        return None
    if os.name == "nt" and path.startswith("/"):
        path = path[1:]
    return _validated(Path(path))


def _trusted_codex_workspace(directory: Path) -> Path | None:
    try:
        marked_home = os.environ.get(CODEX_HOME_MARKER)
        inherited_home = os.environ.get("CODEX_HOME")
        if marked_home and inherited_home and Path(marked_home) != Path(inherited_home):
            return None
        if not marked_home:
            return None
        config = Path(marked_home)
        if not config.is_absolute():
            return None
        with (config / "config.toml").open("rb") as file:
            settings = tomllib.load(file)
    except (OSError, RuntimeError, ValueError):
        return None
    servers = settings.get("mcp_servers", {})
    entry = servers.get(SERVER_NAME) if isinstance(servers, dict) else None
    if (not isinstance(entry, dict) or entry.get("enabled") is False
            or entry.get("env") != {CODEX_HOME_MARKER: marked_home}):
        return None
    projects = settings.get("projects", {})
    if not isinstance(projects, dict):
        return None
    for recorded_path, options in projects.items():
        if (Path(recorded_path.removeprefix("\\\\?\\")) == directory and isinstance(options, dict)
                and options.get("trust_level") == "trusted"):
            return _validated(directory)
    return None


async def client_workspaces(session, *, codex: bool = False,
                            codex_metadata: dict | None = None) -> tuple[list[Path], str]:
    if not session.check_client_capability(ROOTS_CAPABILITY):
        if not codex:
            return [], "unsupported"
        state = (codex_metadata or {}).get(CODEX_SANDBOX_STATE)
        uri = state.get("sandboxCwd") if isinstance(state, dict) else None
        if not isinstance(uri, str) or not uri:
            return [], "empty"
        # The process cwd can be overridden independently of the Codex turn.
        directory = _file_uri(uri)
        trusted = _trusted_codex_workspace(directory) if directory is not None else None
        return ([trusted], "ready") if trusted is not None else ([], "rejected")
    try:
        with anyio.fail_after(3):
            roots = await session.list_roots()
    except (McpError, TimeoutError, ValueError):
        return [], "query_failed"
    if not roots.roots:
        return [], "empty"
    if len(roots.roots) > 64:
        return [], "rejected"
    validated = [path for root in roots.roots if (path := _file_uri(str(root.uri))) is not None]
    return validated, "ready" if validated else "rejected"


class WorkspaceRoots:
    def __init__(self):
        self.ids: dict[Path, int] = {}
        # Avoid reusing an ID from a previous MCP process and stay within the JSON safe integer range.
        self.next_id = -(1 << 40) - randbits(40)

    def update(self, paths: list[Path]) -> dict[int, Path]:
        current = {}
        for path in dict.fromkeys(paths):
            root_id = self.ids.get(path)
            if root_id is None:
                root_id = self.next_id
                self.next_id -= 1
            current[path] = root_id
        self.ids = current
        return {root_id: path for path, root_id in current.items()}
