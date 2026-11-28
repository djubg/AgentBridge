"""Entrée commune des outils MCP et du banc de mesure."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from uuid import uuid4

from .files import DirectoryCache, batch_metadata, file_metadata, readable_error
from .snapshots import snapshot_page
from .store import CLIENTS, FILE_TOOLS, METADATA_WORKFLOW_ID, BridgeError, Store, auto_workspace_setting, workflow_setting
from .workflows import run_metadata_workflow


@dataclass
class Reply:
    data: dict
    text: str
    ok: bool
    cache_hit: bool


def render(data: dict, compact: bool) -> str:
    if compact:
        text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    else:
        text = json.dumps(data, indent=2, ensure_ascii=False)
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


class Engine:
    def __init__(self, store: Store, client: str):
        self.store = store
        self.client = client
        self.cache = DirectoryCache()

    def call(self, tool: str, *, task_id: str | None = None, workspace_roots: dict[int, Path] | None = None,
             workspace_revision: int | None = None, require_workspace: Callable[[int], None] | None = None,
             **values) -> Reply:
        start = time.perf_counter()
        options, roots = self.store.begin_call(self.client)
        change_task = None
        cache_hit = False
        linked_task = None
        validated_workflow = bool(options[workflow_setting(self.client)])
        auto_workspace = bool(options[auto_workspace_setting(self.client)])
        if workspace_roots and auto_workspace and workspace_revision == options["revision"] and require_workspace:
            roots.update({root_id: path for root_id, path in workspace_roots.items() if root_id < 0})
        try:
            if options["paused"] and tool != "status":
                raise BridgeError("AgentBridge est en pause. Reprenez les opérations depuis l’interface Windows.")
            if not options[f"enabled_{self.client}"] and tool != "status":
                raise BridgeError("Ce profil est suspendu dans AgentBridge.")
            if task_id is not None:
                self.store.require_open_task(self.client, task_id)
                linked_task = task_id
            if tool in FILE_TOOLS:
                root_id = values.pop("root_id")
                root = roots.get(root_id)
                if root is None:
                    raise BridgeError("Dossier non autorisé pour cette application. Consultez allowed_roots.")
                if tool in ("list_directory", "search_files"):
                    data, cache_hit = self.cache.page(root, options=options, **values)
                elif tool == "file_metadata":
                    data = file_metadata(root, values["path"])
                elif tool == "compare_metadata":
                    data, change_task = snapshot_page(self.store, self.client, root, root_id, **values)
                elif tool == "run_workflow":
                    if not validated_workflow:
                        raise BridgeError("Validez le workflow de ce profil dans l’interface AgentBridge.")

                    def require_revision():
                        if root_id < 0:
                            require_workspace(root_id)
                        else:
                            self.store.require_revision(options["revision"])

                    data = run_metadata_workflow(root, values["paths"], require_revision)
                else:
                    data = batch_metadata(root, values["paths"])
                if root_id < 0:
                    require_workspace(root_id)
            elif tool == "status":
                data = {"client": CLIENTS[self.client], "paused": bool(options["paused"]),
                        "profile_enabled": bool(options[f"enabled_{self.client}"]),
                        "authorized_directories": len(roots), "workflow_validated": validated_workflow,
                        "auto_workspace_enabled": auto_workspace,
                        "input_tokens": None, "output_tokens": None,
                        "api_cost": None, "subscription_cost": None, "subscription_quota": None}
            elif tool == "allowed_roots":
                data = {"roots": [{"id": key, "name": path.name, "source": "workspace"} if key < 0
                                  else {"id": key, "name": path.name or path.anchor} for key, path in roots.items()]}
            elif tool == "task_open":
                linked_task = uuid4().hex
                change_task = partial(self.store.create_task, self.client, linked_task)
                data = {"task_id": linked_task}
            elif tool == "task_close":
                success, retries = values["success"], values["retries"]
                change_task = partial(self.store.close_task, self.client, linked_task, success, retries)
                data = {"task_id": linked_task, "success_reported": success}
            elif tool == "suggest_workflows":
                data = {"sequences": self.store.suggestions(self.client),
                        "workflow": {"id": METADATA_WORKFLOW_ID, "validated": validated_workflow, "tool": "run_workflow"},
                        "rules": ["Regrouper des appels file_metadata en un seul batch_metadata. "
                                  "Si un élément du lot échoue, examiner son erreur et réessayer à l’unité si nécessaire."]}
            else:
                raise ValueError(tool)
        except (OSError, BridgeError, OverflowError) as exc:
            data = {"error": readable_error(exc)}
            change_task = None

        ok = "error" not in data and not data.get("errors", 0)
        text = render(data, bool(options["compact"]))
        size = len(text.encode("utf-8"))
        saved = len(render(data, False).encode("utf-8")) - size if options["compact"] else 0
        try:
            self.store.record(self.client, tool, linked_task, options, ok,
                              (time.perf_counter() - start) * 1000, size, saved, cache_hit, change_task,
                              workflow_retries=data.get("retries", 0) if tool == "run_workflow" else 0)
        except BridgeError as exc:
            data = {"error": str(exc)}
            return Reply(data, render(data, True), False, False)
        return Reply(data, text, ok, cache_hit)
