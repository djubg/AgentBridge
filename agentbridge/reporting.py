"""Exports CSV des mesures locales."""

import csv
import json
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from .store import CLIENTS, Store


TASK_COLUMNS = (
    "profil", "état", "début_utc", "fin_utc", "durée_secondes", "appels", "erreurs",
    "reprises_déclarées", "reprises_workflow", "octets_texte", "octets_format_économisés", "accès_cache",
)
BENCHMARK_FIELDS = (
    ("tâches_terminées", "completed_tasks"),
    ("tâches_réussies", "successful_tasks"),
    ("appels", "tool_calls"),
    ("erreurs", "errors"),
    ("reprises_déclarées", "retries"),
    ("octets_texte", "tool_text_bytes"),
    ("accès_cache", "cache_hits"),
    ("temps_local_total_ms", "local_total_ms"),
    ("temps_local_médian_ms", "local_median_ms"),
    ("tokens", "tokens"),
    ("coût_par_tâche_réussie", "cost_per_successful_task"),
)


def _number(value: object) -> int | str | None:
    if type(value) is int:
        return value
    if type(value) is float and isfinite(value):
        return str(value).replace(".", ",")
    return None


def _utc(timestamp: object) -> str | None:
    if not isinstance(timestamp, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="milliseconds")
    except (OverflowError, OSError, ValueError):
        return None


def _check_destination(destination: Path, database: Path | None) -> None:
    if destination.suffix.casefold() != ".csv":
        raise ValueError("Le fichier d’export doit avoir l’extension .csv.")
    if database is not None and destination.resolve() == database.resolve():
        raise ValueError("Choisissez une destination différente de la base AgentBridge.")
    try:
        with destination.open("rb") as existing:
            if existing.read(16) == b"SQLite format 3\x00":
                raise ValueError("Le fichier choisi est une base SQLite.")
    except FileNotFoundError:
        pass


def _write_csv(destination: Path, columns, rows, database: Path | None = None, *, publish=None) -> int:
    _check_destination(destination, database)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", delete=False,
                                dir=destination.parent, prefix=".agentbridge-", suffix=".tmp") as output:
            temporary = Path(output.name)
            writer = csv.writer(output, delimiter=";")
            writer.writerow(columns)
            writer.writerows(rows)
        _check_destination(destination, database)
        if publish is None:
            temporary.replace(destination)
        else:
            publish(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(rows)


def export_tasks(store: Store, destination: Path) -> int:
    """Écrit un instantané des tâches et de leurs appels associés."""
    with store.connection() as db:
        tasks = db.execute("""
            SELECT t.client, t.started, t.finished, t.success, t.retries,
                   COUNT(c.id) AS calls, COALESCE(SUM(c.ok=0),0) AS errors,
                   COALESCE(SUM(c.workflow_retries),0) AS workflow_retries,
                   COALESCE(SUM(c.bytes),0) AS text_bytes,
                   COALESCE(SUM(c.format_bytes_saved),0) AS saved,
                   COALESCE(SUM(c.cache_hit),0) AS hits
            FROM tasks t LEFT JOIN calls c ON c.task=t.id AND c.client=t.client
            GROUP BY t.id ORDER BY t.started, t.id
        """).fetchall()
    rows = []
    for task in tasks:
        started, finished = task["started"], task["finished"]
        start_text, finish_text = _utc(started), _utc(finished)
        duration = round(finished - started, 3) if start_text and finish_text and finished >= started else None
        state = "ouverte" if finished is None else {1: "réussie", 0: "échouée"}.get(task["success"], "clôturée")
        metrics = (duration, task["calls"], task["errors"], task["retries"], task["workflow_retries"],
                   task["text_bytes"], task["saved"], task["hits"])
        rows.append((CLIENTS.get(task["client"]), state, start_text, finish_text, *map(_number, metrics)))
    return _write_csv(destination, TASK_COLUMNS, rows, store.path)


def export_benchmark(report: dict, destination: Path) -> int:
    """Écrit les mesures du banc de test pour chaque variante disponible."""
    same = report.get("same_results")
    same_text = "oui" if same is True else "non" if same is False else None
    rows = []
    for key, label in (("baseline", "référence"), ("optimized", "optimisée")):
        if key in report:
            metrics = report[key]
            rows.append((label, same_text, *(_number(metrics.get(field)) for _, field in BENCHMARK_FIELDS)))
    columns = ("variante", "résultats_identiques", *(label for label, _ in BENCHMARK_FIELDS))
    return _write_csv(destination, columns, rows)


def list_snapshots(store: Store):
    with store.connection() as db:
        return db.execute("""
            SELECT s.client, s.tag, s.captured, json_extract(s.data, '$.folder') AS folder, g.path AS grant_path
            FROM snapshots s LEFT JOIN grants g ON g.id=s.grant_id AND g.client=s.client
            ORDER BY s.captured DESC, s.client, s.tag
        """).fetchall()


def export_snapshot(store: Store, client: str, tag: str, view: str, destination: Path) -> int:
    selection = (client, tag)
    unavailable = "Ce relevé a été actualisé ou supprimé. Sélectionnez à nouveau un relevé."
    with store.connection() as db:
        row = db.execute("SELECT data FROM snapshots WHERE client=? AND tag=?", selection).fetchone()
    if row is None:
        raise ValueError(unavailable)

    data = json.loads(row["data"])
    if view == "full":
        columns = ("chemin_relatif", "taille_octets", "modification_utc")
        fields = ("size_bytes", "modified_utc")
        entries = data["items"]
    elif view == "changes":
        columns = ("chemin_relatif", "changement")
        fields = ("change",)
        entries = data["changes"]
    else:
        raise ValueError("Vue du relevé inconnue.")

    rows = []
    for entry in entries:
        path = entry["path"]
        # Excel may interpret a leading formula character even in a quoted CSV cell.
        if path.lstrip().startswith(("=", "+", "-", "@")):
            path = "'" + path
        rows.append((path, *(entry[field] for field in fields)))
    def publish(temporary, output):
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM snapshots WHERE client=? AND tag=?", selection).fetchone():
                raise ValueError(unavailable)
            temporary.replace(output)

    return _write_csv(destination, columns, rows, store.path, publish=publish)
