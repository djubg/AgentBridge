"""Opérations locales bornées sur les métadonnées de fichiers."""

import ctypes
import fnmatch
import hashlib
import json
import os
import re
import stat
import time
from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .store import BridgeError

MAX_SCAN = 5000
MAX_DEPTH = 12
CACHE_SECONDS = 12
CACHE_SLOTS = 8
UNSAFE_COMPONENT = re.compile(r'[<>:"|?*\x00-\x1f]')
DEVICE = re.compile(r'(?i)^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])$')

if os.name == "nt":
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetDriveTypeW.argtypes = (wintypes.LPCWSTR,)
    kernel.GetDriveTypeW.restype = wintypes.UINT
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)


def _validate_parts(parts) -> None:
    for part in parts:
        if (part in {".", "..", ""} or part.endswith((" ", ".")) or UNSAFE_COMPONENT.search(part)
                or DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))):
            raise BridgeError("Composant de chemin interdit.")


def relative_parts(value: str) -> tuple[str, ...]:
    if value == ".":
        return ()
    if len(value) > 1024:
        raise BridgeError("Chemin relatif trop long.")
    parts = tuple(value.replace("\\", "/").split("/"))
    _validate_parts(parts)
    return parts


def _reparse(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


@contextmanager
def _pin_directory(path: Path):
    if os.name == "nt":
        # Open the directory itself and omit FILE_SHARE_DELETE to prevent substitution by rename.
        handle = kernel.CreateFileW(str(path), 0x80, 3, None, 3, 0x02200000, None)
        if handle == ctypes.c_void_p(-1).value:
            raise OSError(ctypes.get_last_error(), "Ouverture du dossier impossible")
        try:
            info = (ctypes.c_ulong * 2)()
            if not kernel.GetFileInformationByHandleEx(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise OSError(ctypes.get_last_error(), "Métadonnées du dossier indisponibles")
            if info[0] & 0x400 or not info[0] & 0x10:
                raise BridgeError("Dossier ordinaire requis. Liens et jonctions sont interdits.")
            yield
        finally:
            kernel.CloseHandle(handle)
    else:
        info = path.lstat()
        if _reparse(info) or not stat.S_ISDIR(info.st_mode):
            raise BridgeError("Dossier ordinaire requis. Liens et jonctions sont interdits.")
        yield


@contextmanager
def _guard(path: Path):
    if not path.is_absolute():
        raise BridgeError("Un dossier local absolu est requis.")
    _validate_parts(path.parts[1:])
    if os.name == "nt" and (not re.fullmatch(r"[A-Za-z]:\\", path.anchor)
                            or kernel.GetDriveTypeW(path.anchor) not in (2, 3, 6)):
        raise BridgeError("Les lecteurs réseau et chemins de périphérique sont interdits.")
    with ExitStack() as stack:
        for directory in (*reversed(path.parents), path):
            stack.enter_context(_pin_directory(directory))
        yield


def absolute_folder(path: Path) -> Path:
    try:
        with _guard(path):
            return path
    except OSError as exc:
        raise BridgeError("Dossier local indisponible ou non lisible.") from exc


def _metadata(name: str, info: os.stat_result) -> dict:
    if stat.S_ISDIR(info.st_mode):
        kind, size = "directory", None
    elif stat.S_ISREG(info.st_mode):
        kind, size = "file", info.st_size
    else:
        raise BridgeError("Type de fichier non pris en charge.")
    return {"path": name, "kind": kind, "size_bytes": size,
            "modified_utc": datetime.fromtimestamp(info.st_mtime, UTC).isoformat()}


def file_metadata(root: Path, relative: str) -> dict:
    parts = relative_parts(relative)
    target = root.joinpath(*parts)
    with _guard(target.parent if parts else root):
        info = target.lstat()
        if _reparse(info):
            raise BridgeError("Liens et jonctions sont interdits.")
        return _metadata("/".join(parts) or ".", info)


def batch_metadata(root: Path, paths: list[str]) -> dict:
    if not 1 <= len(paths) <= 50:
        raise BridgeError("Le lot doit contenir entre 1 et 50 chemins.")
    items = []
    for path in paths:
        try:
            items.append(file_metadata(root, path))
        except (OSError, BridgeError) as exc:
            items.append({"path": path, "error": readable_error(exc)})
    return {"items": items, "errors": sum("error" in item for item in items)}


def readable_error(exc: Exception) -> str:
    if isinstance(exc, BridgeError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "Fichier ou dossier introuvable."
    if isinstance(exc, PermissionError):
        return "Accès refusé par le système."
    return "Le système ne peut pas lire les métadonnées demandées."


def _scan(directory: Path, prefix: tuple[str, ...], recursive: bool) -> tuple[list[dict], int, int]:
    items, excluded_links, excluded_names, visited = [], 0, 0, 0

    def walk(folder: Path, parts: tuple[str, ...], depth: int) -> None:
        nonlocal excluded_links, excluded_names, visited
        if depth > MAX_DEPTH:
            raise BridgeError(f"Recherche limitée à {MAX_DEPTH} niveaux. Choisissez un sous-dossier.")
        with _pin_directory(folder), os.scandir(folder) as entries:
            for entry in entries:
                visited += 1
                if visited > MAX_SCAN:
                    raise BridgeError(f"Recherche limitée à {MAX_SCAN} entrées. Choisissez un sous-dossier.")
                try:
                    _validate_parts((entry.name,))
                except BridgeError:
                    excluded_names += 1
                    continue
                info = entry.stat(follow_symlinks=False)
                if _reparse(info):
                    excluded_links += 1
                    continue
                children = (*parts, entry.name)
                items.append(_metadata("/".join(children), info))
                if recursive and stat.S_ISDIR(info.st_mode):
                    walk(Path(entry.path), children, depth + 1)

    walk(directory, prefix, 0)
    items.sort(key=lambda item: (item["path"].casefold(), item["path"]))
    return items, excluded_links, excluded_names


class DirectoryCache:
    def __init__(self):
        self.entries = OrderedDict()
        self.revision = None

    def page(self, root: Path, relative: str, pattern: str | None, recursive: bool, limit: int,
             cursor: str | None, fresh: bool, options: dict, view: str = "metadata") -> tuple[dict, bool]:
        if not 1 <= limit <= 100:
            raise BridgeError("La taille de page doit être comprise entre 1 et 100.")
        if pattern is not None and (not pattern or len(pattern) > 128 or any(c in pattern for c in "/\\\x00")):
            raise BridgeError("Motif de nom invalide. Utilisez par exemple *.csv.")
        if view not in ("metadata", "paths"):
            raise BridgeError("Vue inconnue. Utilisez metadata ou paths.")
        parts = relative_parts(relative)
        directory = root.joinpath(*parts)
        if self.revision != options["revision"]:
            self.entries.clear()
            self.revision = options["revision"]
        with _guard(directory):
            info = directory.lstat()
            key = (root, parts, recursive, info.st_ino, info.st_mtime_ns)
            cached = self.entries.get(key) if options["cache"] and not fresh else None
            hit = cached is not None and cached[0] > time.monotonic()
            if hit:
                _, items, excluded_links, excluded_names = cached
                self.entries.move_to_end(key)
            else:
                items, excluded_links, excluded_names = _scan(directory, parts, recursive)
                if options["cache"]:
                    self.entries[key] = (time.monotonic() + CACHE_SECONDS, items, excluded_links, excluded_names)
                    self.entries.move_to_end(key)
                    if len(self.entries) > CACHE_SLOTS:
                        self.entries.popitem(last=False)
        if pattern is not None:
            items = [item for item in items if item["kind"] == "file" and
                     fnmatch.fnmatchcase(item["path"].rsplit("/", 1)[-1].casefold(), pattern.casefold())]
        scope = [str(root), parts, pattern, recursive, excluded_links, excluded_names]
        results: list[dict] | list[str] = items
        if view == "paths":
            scope.append(view)
            results = [item["path"] for item in items]
        fingerprint = hashlib.sha256(json.dumps([*scope, results], ensure_ascii=True).encode()).hexdigest()[:24]
        offset = 0
        if cursor is not None:
            match = re.fullmatch(r"([0-9a-f]{24}):([1-9][0-9]{0,3})", cursor)
            if not match or match[1] != fingerprint or int(match[2]) >= len(results):
                raise BridgeError("Curseur expiré ou filtre différent. Recommencez à la première page.")
            offset = int(match[2])
        end = offset + limit
        return {"items": results[offset:end], "total": len(results), "offset": offset,
                "next_cursor": f"{fingerprint}:{end}" if end < len(results) else None,
                "excluded_links": excluded_links, "excluded_names": excluded_names}, hit
