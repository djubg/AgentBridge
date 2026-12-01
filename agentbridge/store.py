"""État partagé par l'interface et les processus MCP."""

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

CLIENTS = {"codex": "Codex", "claude": "Claude Desktop", "cursor": "Cursor"}
SETTINGS = {"paused": 0, "cache": 1, "compact": 1, "learning": 1, **{f"enabled_{name}": 1 for name in CLIENTS}}
FILE_TOOLS = ("list_directory", "search_files", "file_metadata", "batch_metadata", "run_workflow", "compare_metadata")
METADATA_WORKFLOW_ID = "metadata_batch_v1"


class BridgeError(Exception):
    """Erreur présentable au client, sans chemin absolu ni données sensibles."""


def default_database() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "AgentBridge" / "state.sqlite3"


def workflow_setting(client: str) -> str:
    if client not in CLIENTS:
        raise ValueError(client)
    return f"{METADATA_WORKFLOW_ID}_{client}"


def auto_workspace_setting(client: str) -> str:
    if client not in CLIENTS:
        raise ValueError(client)
    return f"auto_workspace_{client}"


class Store:
    def __init__(self, path: Path):
        self.path = path.absolute()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (
                    name TEXT PRIMARY KEY, value INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grants (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, client TEXT NOT NULL,
                    path TEXT NOT NULL COLLATE NOCASE, UNIQUE(client, path)
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, client TEXT NOT NULL, seen REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS session_workspaces (
                    session_id TEXT PRIMARY KEY, state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, client TEXT NOT NULL, started REAL NOT NULL,
                    finished REAL, success INTEGER, retries INTEGER
                );
                CREATE TABLE IF NOT EXISTS calls (
                    id INTEGER PRIMARY KEY, at REAL NOT NULL, client TEXT NOT NULL,
                    tool TEXT NOT NULL, task TEXT, ok INTEGER NOT NULL, ms REAL NOT NULL,
                    bytes INTEGER NOT NULL, format_bytes_saved INTEGER NOT NULL,
                    cache_hit INTEGER NOT NULL, learning INTEGER NOT NULL,
                    workflow_retries INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS calls_task ON calls(task, id);
                CREATE TABLE IF NOT EXISTS snapshots (
                    client TEXT NOT NULL, scope TEXT NOT NULL, grant_id INTEGER,
                    tag TEXT NOT NULL, captured REAL NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(client, scope)
                );
            """)
            db.execute("BEGIN IMMEDIATE")
            if not any(row["name"] == "workflow_retries" for row in db.execute("PRAGMA table_info(calls)")):
                db.execute("ALTER TABLE calls ADD COLUMN workflow_retries INTEGER NOT NULL DEFAULT 0")
            profile_defaults = [(setting(client), 0) for setting in (workflow_setting, auto_workspace_setting)
                                for client in CLIENTS]
            db.executemany("INSERT OR IGNORE INTO settings VALUES (?, ?)",
                           [*SETTINGS.items(), *profile_defaults, ("revision", 0), ("ui_french", 0)])

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _settings(db) -> dict[str, int]:
        return dict(db.execute("SELECT name, value FROM settings").fetchall())

    @staticmethod
    def _revise(db) -> None:
        db.execute("UPDATE settings SET value=value+1 WHERE name='revision'")

    def settings(self) -> dict[str, int]:
        with self.connection() as db:
            return self._settings(db)

    def set_option(self, name: str, enabled: bool) -> None:
        if name not in SETTINGS:
            raise ValueError(name)
        self._update_option(name, enabled)

    def set_ui_french(self, enabled: bool) -> None:
        # A display preference does not invalidate in-flight MCP operations.
        with self.connection() as db:
            db.execute("UPDATE settings SET value=? WHERE name='ui_french'", (enabled,))

    def _update_option(self, name: str, enabled: bool) -> None:
        with self.connection() as db:
            if db.execute("UPDATE settings SET value=? WHERE name=? AND value<>?", (enabled, name, enabled)).rowcount:
                self._revise(db)

    def workflow_validated(self, client: str) -> bool:
        return bool(self.settings()[workflow_setting(client)])

    def auto_workspace_enabled(self, client: str) -> bool:
        return bool(self.settings()[auto_workspace_setting(client)])

    def set_auto_workspace_enabled(self, client: str, enabled: bool) -> None:
        setting = auto_workspace_setting(client)
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO settings VALUES (?, 1)", (f"setup_workspace_{client}",))
            if db.execute("UPDATE settings SET value=? WHERE name=? AND value<>?", (enabled, setting, enabled)).rowcount:
                if not enabled:
                    db.execute("DELETE FROM snapshots WHERE client=? AND grant_id IS NULL", (client,))
                self._revise(db)

    def enable_installed_workspaces(self, client: str) -> None:
        setting = auto_workspace_setting(client)
        with self.connection() as db:
            if db.execute("INSERT OR IGNORE INTO settings VALUES (?, 1)", (f"setup_workspace_{client}",)).rowcount:
                if db.execute("UPDATE settings SET value=1 WHERE name=? AND value=0", (setting,)).rowcount:
                    self._revise(db)

    def mark_setup_connection(self, key: str, owned: bool) -> None:
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, owned))

    def set_workflow_validated(self, client: str, enabled: bool) -> None:
        setting = workflow_setting(client)
        if enabled:
            from .workflows import validate_metadata_workflow

            validate_metadata_workflow()
        self._update_option(setting, enabled)

    def grant(self, client: str, path: Path) -> int:
        from .files import absolute_folder

        if client not in CLIENTS:
            raise ValueError(client)
        path = absolute_folder(path)
        with self.connection() as db:
            if db.execute("INSERT OR IGNORE INTO grants(client,path) VALUES (?,?)", (client, str(path))).rowcount:
                self._revise(db)
            return db.execute("SELECT id FROM grants WHERE client=? AND path=?", (client, str(path))).fetchone()[0]

    def revoke(self, grant_id: int) -> None:
        with self.connection() as db:
            if db.execute("DELETE FROM grants WHERE id=?", (grant_id,)).rowcount:
                db.execute("DELETE FROM snapshots WHERE grant_id=?", (grant_id,))
                self._revise(db)

    def grants(self, client: str | None = None) -> list[sqlite3.Row]:
        with self.connection() as db:
            if client is None:
                return db.execute("SELECT * FROM grants ORDER BY client, path").fetchall()
            return db.execute("SELECT * FROM grants WHERE client=? ORDER BY id", (client,)).fetchall()

    def begin_call(self, client: str) -> tuple[dict[str, int], dict[int, Path]]:
        with self.connection() as db:
            db.execute("BEGIN")
            settings = self._settings(db)
            roots = {row[0]: Path(row[1]) for row in db.execute("SELECT id,path FROM grants WHERE client=?", (client,))}
            return settings, roots

    @staticmethod
    def _require_revision(db, revision: int) -> None:
        current = db.execute("SELECT value FROM settings WHERE name='revision'").fetchone()[0]
        if current != revision:
            raise BridgeError("Réglages modifiés pendant l’appel. Relancez l’opération.")

    def require_revision(self, revision: int) -> None:
        with self.connection() as db:
            self._require_revision(db, revision)

    def record(self, client, tool, task, options, ok, ms, size, saved, hit, change_task=None, *, workflow_retries=0):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_revision(db, options["revision"])
            if task and tool not in ("task_open", "task_close"):
                if not db.execute("SELECT 1 FROM tasks WHERE id=? AND client=? AND finished IS NULL",
                                  (task, client)).fetchone():
                    raise BridgeError("La tâche a été clôturée pendant l’appel.")
            if change_task:
                change_task(db)
            db.execute("""INSERT INTO calls(at,client,tool,task,ok,ms,bytes,format_bytes_saved,cache_hit,learning,
                                           workflow_retries) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (time.time(), client, tool, task, ok, ms, size, saved, hit, options["learning"], workflow_retries))

    def require_open_task(self, client: str, task: str) -> None:
        with self.connection() as db:
            found = db.execute("SELECT 1 FROM tasks WHERE id=? AND client=? AND finished IS NULL",
                               (task, client)).fetchone()
        if not found:
            raise BridgeError("Tâche ouverte introuvable pour cette application.")

    def create_task(self, client: str, task: str, db) -> None:
        db.execute("INSERT INTO tasks(id,client,started) VALUES (?,?,?)", (task, client, time.time()))

    def close_task(self, client: str, task: str, success: bool, retries: int | None, db) -> None:
        updated = db.execute("""UPDATE tasks SET finished=?,success=?,retries=?
                                WHERE id=? AND client=? AND finished IS NULL""",
                             (time.time(), success, retries, task, client)).rowcount
        if not updated:
            raise BridgeError("Tâche ouverte introuvable pour cette application.")

    def new_session(self, client: str) -> str:
        session = uuid4().hex
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE seen < ?", (time.time() - 60,))
            db.execute("DELETE FROM session_workspaces WHERE session_id NOT IN (SELECT id FROM sessions)")
            db.execute("INSERT INTO sessions VALUES (?,?,?)", (session, client, time.time()))
        return session

    def heartbeat(self, session: str) -> None:
        with self.connection() as db:
            db.execute("UPDATE sessions SET seen=? WHERE id=?", (time.time(), session))

    def end_session(self, session: str) -> None:
        with self.connection() as db:
            db.execute("DELETE FROM session_workspaces WHERE session_id=?", (session,))
            db.execute("DELETE FROM sessions WHERE id=?", (session,))

    def observe_workspaces(self, session: str, state: str) -> None:
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO session_workspaces SELECT id, ? FROM sessions WHERE id=?", (state, session))

    def active_session_diagnostics(self) -> dict[str, dict[str, int]]:
        by_client: dict[str, dict[str, int]] = {}
        with self.connection() as db:
            for client, state, count in db.execute("""
                    SELECT s.client, coalesce(w.state,'pending'), count(*) FROM sessions s
                    LEFT JOIN session_workspaces w ON w.session_id=s.id
                    WHERE s.seen>=? GROUP BY 1,2 ORDER BY 1,2""", (time.time() - 16,)):
                by_client.setdefault(client, {})[state] = count
        return by_client

    def active_clients(self) -> dict[str, int]:
        return {client: sum(states.values()) for client, states in self.active_session_diagnostics().items()}

    def grant_counts(self) -> dict[str, int]:
        with self.connection() as db:
            return dict(db.execute("SELECT client, count(*) FROM grants GROUP BY client").fetchall())

    def metrics(self) -> dict:
        with self.connection() as db:
            calls = db.execute("""SELECT count(*) AS calls, count(*)-coalesce(sum(ok),0) AS errors,
                                   coalesce(sum(cache_hit),0) AS hits, coalesce(sum(bytes),0) AS bytes,
                                   coalesce(sum(format_bytes_saved),0) AS saved, coalesce(sum(ms),0) AS call_ms,
                                   coalesce(sum(workflow_retries),0) AS workflow_retries
                                   FROM calls""").fetchone()
            tasks = db.execute("""SELECT count(*) AS tasks, count(finished) AS closed,
                                   coalesce(sum(success),0) AS successes, sum(retries) AS retries,
                                   avg(finished-started) AS average_task_seconds FROM tasks""").fetchone()
        return dict(calls) | dict(tasks)

    def recent_calls(self) -> list[sqlite3.Row]:
        with self.connection() as db:
            return db.execute("SELECT * FROM calls ORDER BY id DESC LIMIT 60").fetchall()

    def suggestions(self, client: str | None = None) -> list[dict]:
        with self.connection() as db:
            if not self._settings(db)["learning"]:
                return []
            tool_slots = ",".join("?" for _ in FILE_TOOLS)
            rows = db.execute(f"""
                WITH observed AS (
                    SELECT c.client,c.task,c.tool,c.ok,c.learning,
                           lead(c.tool) OVER run AS next_tool, lead(c.ok) OVER run AS next_ok,
                           lead(c.learning) OVER run AS next_learning
                    FROM calls c JOIN tasks t ON t.id=c.task AND t.client=c.client
                    WHERE t.success=1 AND c.tool IN ({tool_slots})
                    WINDOW run AS (PARTITION BY c.task ORDER BY c.id)
                )
                SELECT client,tool,next_tool,count(DISTINCT task) AS occurrences FROM observed
                WHERE ok=1 AND next_ok=1 AND learning=1 AND next_learning=1 AND (? IS NULL OR client=?)
                GROUP BY client,tool,next_tool HAVING count(DISTINCT task)>=2
                ORDER BY occurrences DESC,client,tool,next_tool LIMIT 20
            """, (*FILE_TOOLS, client, client)).fetchall()
        return [dict(row) for row in rows]

    def clear_cache(self) -> None:
        with self.connection() as db:
            self._revise(db)

    def erase_history(self) -> None:
        with self.connection() as db:
            self._revise(db)
            db.execute("DELETE FROM calls")
            db.execute("DELETE FROM tasks")
            db.execute("DELETE FROM snapshots")
