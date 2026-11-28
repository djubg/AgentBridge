"""Workflow local versionné pour les métadonnées d'une liste de chemins."""

from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from .files import batch_metadata, file_metadata, readable_error
from .store import METADATA_WORKFLOW_ID, BridgeError


READ_ERRORS = (OSError, BridgeError, OverflowError)


def _read_metadata(root: Path, path: str) -> dict:
    try:
        return file_metadata(root, path)
    except READ_ERRORS as exc:
        return {"path": path, "error": readable_error(exc)}


def run_metadata_workflow(root: Path, paths: list[str], require_revision: Callable[[], None]) -> dict:
    if not 1 <= len(paths) <= 50:
        raise BridgeError("Le workflow doit recevoir entre 1 et 50 chemins.")

    try:
        items = batch_metadata(root, paths)["items"]
    except READ_ERRORS as exc:
        items = [{"path": path, "error": readable_error(exc)} for path in paths]

    retries = 0
    for index, (path, item) in enumerate(zip(paths, items, strict=True)):
        if "error" in item:
            require_revision()
            items[index] = _read_metadata(root, path)
            retries += 1

    return {"workflow_id": METADATA_WORKFLOW_ID, "items": items, "initial_errors": retries,
            "retries": retries, "errors": sum("error" in item for item in items)}


def validate_metadata_workflow() -> None:
    """Compare deux jeux de fichiers temporaires aux lectures unitaires."""
    try:
        with TemporaryDirectory(prefix="agentbridge-workflow-") as directory:
            fixture = Path(directory)
            examples = (
                ({"source.csv": b"abc", "été.txt": b"d"}, ["été.txt", "source.csv"], 0),
                ({"sous-dossier/notes.txt": b"12345"}, ["sous-dossier/notes.txt", "absent.txt", "sous-dossier"], 1),
            )
            for index, (files, requested, expected_errors) in enumerate(examples):
                root = fixture / str(index)
                for name, content in files.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)

                expected = [_read_metadata(root, path) for path in requested]
                result = run_metadata_workflow(root, requested, require_revision=lambda: None)
                if (result["items"] != expected or result["errors"] != expected_errors
                        or result["retries"] != expected_errors):
                    raise BridgeError("Le workflow a échoué à la comparaison sur fichiers fictifs.")
    except (OSError, OverflowError) as exc:
        raise BridgeError("Impossible de terminer les essais sur fichiers fictifs.") from exc
