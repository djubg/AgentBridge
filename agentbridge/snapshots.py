"""Relevés locaux v1 et différences entre deux parcours du même dossier."""

import hashlib
import json
import os
import time
from functools import partial
from pathlib import Path
from uuid import uuid4

from .files import _guard, _scan, relative_parts
from .store import BridgeError, Store


def _save(db, client, scope, grant_id, previous_tag, tag, captured, data):
    row = db.execute("SELECT tag FROM snapshots WHERE client=? AND scope=?", (client, scope)).fetchone()
    if (row["tag"] if row else None) != previous_tag:
        raise BridgeError("Un autre appel a actualisé le relevé. Relancez la comparaison.")
    db.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?, ?)",
               (client, scope, grant_id, tag, captured, json.dumps(data, separators=(",", ":"))))
    db.execute("""DELETE FROM snapshots WHERE client=? AND scope NOT IN (
                   SELECT scope FROM snapshots WHERE client=? ORDER BY captured DESC, scope LIMIT 16)""", (client, client))


def snapshot_page(store: Store, client: str, root: Path, root_id: int, path: str,
                  view: str, limit: int, cursor: str | None):
    if (view not in ("changes", "full", "counts") or not 1 <= limit <= 100
            or (view == "counts" and cursor is not None)):
        raise BridgeError("Vue ou taille de page du relevé invalide.")
    parts = relative_parts(path)
    directory = root.joinpath(*parts)
    grant_id = root_id if root_id > 0 else None
    scope = hashlib.sha256(json.dumps([grant_id, os.path.normcase(str(root)), os.path.normcase(str(directory))])
                           .encode()).hexdigest()
    with store.connection() as db:
        row = db.execute("SELECT tag, data FROM snapshots WHERE client=? AND scope=?", (client, scope)).fetchone()

    save = None
    with _guard(directory):
        if cursor is not None or (row is not None and view == "full"):
            if row is None:
                raise BridgeError("Le relevé n’est plus disponible. Recommencez sans curseur.")
            tag = row["tag"]
            data = json.loads(row["data"])
        else:
            entries, excluded_links, excluded_names = _scan(directory, parts, True)
            items = [item for item in entries if item["kind"] == "file"]
            current = {item["path"]: item for item in items}
            counts = dict(added=0, modified=0, removed=0)
            changes = []
            if row is not None:
                previous = {item["path"]: item for item in json.loads(row["data"])["items"]}
                for name in sorted(previous.keys() | current.keys(), key=lambda path: (path.casefold(), path)):
                    if previous.get(name) == current.get(name):
                        continue
                    change = "added" if name not in previous else "removed" if name not in current else "modified"
                    counts[change] += 1
                    changes.append({"path": name, "change": change})
            tag = uuid4().hex[:24]
            data = {"version": 1, "folder": "/".join(filter(None, (root.name, *parts))),
                    "baseline_created": row is None, "items": items, "changes": changes,
                    "counts": counts, "excluded_links": excluded_links, "excluded_names": excluded_names}
            save = partial(_save, client=client, scope=scope, grant_id=grant_id, previous_tag=row["tag"] if row else None,
                           tag=tag, captured=time.time(), data=data)

    summary = {"version": data["version"], "baseline_created": data["baseline_created"],
               "files": len(data["items"]), "counts": data["counts"]}
    exclusions = {"excluded_links": data["excluded_links"], "excluded_names": data["excluded_names"]}
    if view == "counts":
        return summary | {"changes_cursor": f"c{tag}:0" if data["changes"] else None} | exclusions, save

    results = data["changes" if view == "changes" else "items"]
    prefix = f"{view[0]}{tag}:"
    offset = 0
    if cursor is not None:
        index = cursor.removeprefix(prefix)
        first_offset = 0 if view == "changes" else 1
        if (not cursor.startswith(prefix) or not index.isascii() or not index.isdecimal()
                or not first_offset <= int(index) < len(results)):
            raise BridgeError("Curseur de relevé expiré ou vue différente. Recommencez sans curseur.")
        offset = int(index)
    end = offset + limit
    return summary | {"items": results[offset:end], "total": len(results), "offset": offset,
                      "next_cursor": f"{prefix}{end}" if end < len(results) else None} | exclusions, save
