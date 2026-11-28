"""Package the existing Windows release as a Claude Desktop MCP bundle."""

from collections.abc import Iterator
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import struct
from tempfile import NamedTemporaryFile
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


PROJECT = Path(__file__).resolve().parents[1]
EXECUTABLE = "AgentBridgeMcp.exe"
ENTRY_POINT = f"server/{EXECUTABLE}"


def local_stat(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Refusing to package a linked path: {path}")
    return info


def runtime_files(folder: Path) -> Iterator[Path]:
    for path in sorted(folder.iterdir()):
        info = local_stat(path)
        if (path.name.rstrip(". ") != path.name or PureWindowsPath(path.name).is_reserved()
                or any(char in '\\/:*?"<>|' or ord(char) < 32 for char in path.name)):
            raise ValueError(f"Unsafe Windows ZIP entry: {path.name}")
        if stat.S_ISDIR(info.st_mode):
            yield from runtime_files(path)
        elif stat.S_ISREG(info.st_mode):
            yield path
        else:
            raise ValueError(f"Unsupported file type: {path}")


def png_icon(path: Path) -> bytes | None:
    # The Windows icon already contains a PNG frame for each rendered size.
    data = path.read_bytes()
    if len(data) < 6:
        return None
    reserved, image_type, count = struct.unpack_from("<HHH", data)
    entry = struct.Struct("<BBBBHHII")
    end = 6 + count * entry.size
    if reserved or image_type != 1 or end > len(data):
        return None
    frames = entry.iter_unpack(data[6:end])
    for *_, length, start in sorted(frames, key=lambda frame: (frame[0] or 256) * (frame[1] or 256), reverse=True):
        image = data[start:start + length]
        if start >= end and len(image) == length and image.startswith(b"\x89PNG\r\n\x1a\n"):
            return image
    return None


def build(release: Path, version: str) -> Path:
    bundle = release / "AgentBridge"
    runtime = bundle / "_internal"
    executable = bundle / EXECUTABLE
    if not all(stat.S_ISDIR(local_stat(path).st_mode) for path in (release.parent, release, bundle, runtime)):
        raise ValueError("The Windows bundle directory and its runtime are required.")
    if not all(stat.S_ISREG(local_stat(path).st_mode) for path in (executable, runtime / "python312.dll")):
        raise ValueError("The bundled executable and Python runtime are required.")

    entries = [(executable, ENTRY_POINT)]
    entries.extend((path, f"server/{path.relative_to(bundle).as_posix()}") for path in runtime_files(runtime))
    if len({name.casefold() for _, name in entries}) != len(entries):
        raise ValueError("Colliding Windows ZIP entry names.")

    manifest = {
        "manifest_version": "0.3",
        "name": "agentbridge",
        "display_name": "AgentBridge",
        "version": version,
        "description": "Outils locaux de métadonnées de fichiers pour Windows x64.",
        "author": {"name": "AgentBridge"},
        "server": {
            "type": "binary",
            "entry_point": ENTRY_POINT,
            "mcp_config": {
                "command": f"${{__dirname}}${{pathSeparator}}server${{pathSeparator}}{EXECUTABLE}",
                "args": ["mcp", "--client", "claude"],
            },
        },
        "compatibility": {"platforms": ["win32"]},
    }
    icon = runtime / "agentbridge" / "AgentBridge.ico"
    png = png_icon(icon) if icon.is_file() else None
    if png is not None:
        manifest["icon"] = "icon.png"

    output = release / "AgentBridge-Claude.mcpb"
    with NamedTemporaryFile(prefix=".AgentBridge-Claude-", suffix=".tmp", dir=release, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
            if png is not None:
                archive.writestr("icon.png", png)
            for path, name in entries:
                archive.write(path, name)
        temporary.replace(output)
        return output
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    version = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise SystemExit("The Windows release requires a version in MAJOR.MINOR.PATCH format.")
    print(build(PROJECT / "dist" / version, version))
