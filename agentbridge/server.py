"""Adaptateur MCP stdio via le SDK Python officiel."""

from contextlib import asynccontextmanager
from functools import partial
from sqlite3 import Error as SQLiteError
from typing import Annotated, Literal

import anyio
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from .engine import Engine
from .store import BridgeError, auto_workspace_setting
from .workspace import CODEX_SANDBOX_STATE, ROOTS_CAPABILITY, WorkspaceRoots, client_workspaces

Relative = Annotated[str, Field(max_length=1024)]
TaskId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
PageSize = Annotated[int, Field(ge=1, le=100)]
Cursor = Annotated[str, Field(max_length=32)]
MetadataPaths = Annotated[list[Relative], Field(min_length=1, max_length=50)]


class AgentBridgeMCP(FastMCP):
    def __init__(self, engine: Engine, **options):
        self.engine = engine
        self.workspace_state = None
        super().__init__("AgentBridge", **options)

    def observe_workspaces(self, context, state: str) -> None:
        if state != self.workspace_state:
            try:
                self.engine.store.observe_workspaces(context.lifespan_context, state)
            except SQLiteError:
                return
            self.workspace_state = state

    async def list_tools(self):
        if self.workspace_state is None:
            try:
                context = self.get_context().request_context
            except ValueError:
                return await super().list_tools()
            supported = context.session.check_client_capability(ROOTS_CAPABILITY) or self.engine.client == "codex"
            self.observe_workspaces(context, "waiting" if supported else "unsupported")
        return await super().list_tools()

    async def run_stdio_async(self) -> None:
        if self.engine.client != "codex":
            await super().run_stdio_async()
            return
        server = self._mcp_server
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options(
                experimental_capabilities={CODEX_SANDBOX_STATE: {}},
            ))


def server_for(engine: Engine) -> FastMCP:
    workspaces = WorkspaceRoots()
    file_calls = anyio.Lock()

    @asynccontextmanager
    async def lifespan(_server):
        session = engine.store.new_session(engine.client)

        async def heartbeat():
            while True:
                await anyio.sleep(5)
                engine.store.heartbeat(session)

        try:
            async with anyio.create_task_group() as group:
                group.start_soon(heartbeat)
                try:
                    yield session
                finally:
                    group.cancel_scope.cancel()
        finally:
            engine.store.end_session(session)

    mcp = AgentBridgeMCP(engine, instructions=(
        "Outils locaux de métadonnées en lecture seule. Commencer par allowed_roots. "
        "Lire next_cursor pour poursuivre une liste, total pour sa taille et excluded_links/excluded_names pour les exclusions. "
        "Employer task_open/task_close et le même task_id pour mesurer une tâche complète. "
        "Pour voir les changements dans un dossier autorisé depuis le dernier relevé, utiliser compare_metadata. "
        "Utiliser batch_metadata pour plusieurs fichiers ou run_workflow si le profil l’a validé. "
        "Le workflow est lancé explicitement. Aucun contenu de fichier n’est lu."
    ), lifespan=lifespan, log_level="WARNING")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
    journal = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)

    def tool_result(reply) -> CallToolResult:
        # Only one copy of the JSON goes through the model-facing channel.
        return CallToolResult(content=[TextContent(type="text", text=reply.text)], isError=not reply.ok)

    def call(tool: str, **values) -> CallToolResult:
        return tool_result(engine.call(tool, **values))

    async def call_files(ctx: Context, tool: str, **values) -> CallToolResult:
        async with file_calls:
            options = engine.store.settings()
            revision = options["revision"]
            if (not options[auto_workspace_setting(engine.client)] or options["paused"]
                    or not options[f"enabled_{engine.client}"]):
                workspaces.update([])
                return call(tool, **values)

            meta = ctx.request_context.meta
            codex_metadata = meta.model_extra if engine.client == "codex" and meta else None

            async def refresh():
                previous = workspaces.ids
                paths, state = await client_workspaces(ctx.session, codex=engine.client == "codex",
                                                       codex_metadata=codex_metadata)
                mcp.observe_workspaces(ctx.request_context, state)
                roots = workspaces.update(paths)
                if previous != workspaces.ids:
                    engine.cache.entries.clear()
                return roots

            roots = await refresh()

            def require_workspace(root_id: int):
                engine.store.require_revision(revision)
                current = anyio.from_thread.run(refresh)
                if current.get(root_id) != roots[root_id]:
                    raise BridgeError("L’espace de travail n’est plus autorisé par le client MCP.")

            reply = await anyio.to_thread.run_sync(partial(
                engine.call, tool, workspace_roots=roots, workspace_revision=revision,
                require_workspace=require_workspace, **values,
            ))
            return tool_result(reply)

    @mcp.tool(annotations=read_only, structured_output=False)
    async def status(ctx: Context) -> CallToolResult:
        """Indique si AgentBridge est en pause et quelles mesures du client sont disponibles."""
        return await call_files(ctx, "status")

    @mcp.tool(annotations=read_only, structured_output=False)
    async def allowed_roots(ctx: Context) -> CallToolResult:
        """Renvoie les identifiants et noms des dossiers autorisés pour cette application."""
        return await call_files(ctx, "allowed_roots")

    @mcp.tool(annotations=read_only, structured_output=False)
    async def list_directory(ctx: Context, root_id: int, path: Relative = ".", limit: PageSize = 30,
                             cursor: Cursor | None = None, fresh: bool = False,
                             task_id: TaskId | None = None) -> CallToolResult:
        """Liste un dossier autorisé par pages. Utilise un chemin relatif et fresh=true pour ignorer le cache."""
        return await call_files(ctx, "list_directory", root_id=root_id, relative=path, pattern=None, recursive=False,
                                limit=limit, cursor=cursor, fresh=fresh, task_id=task_id)

    @mcp.tool(annotations=read_only, structured_output=False)
    async def search_files(ctx: Context, root_id: int, pattern: Annotated[str, Field(min_length=1, max_length=128)],
                           path: Relative = ".", recursive: bool = True, limit: PageSize = 30,
                           cursor: Cursor | None = None, fresh: bool = False,
                           task_id: TaskId | None = None, view: Literal["metadata", "paths"] = "metadata") -> CallToolResult:
        """Recherche les noms de fichiers par motif glob (ex. *.csv), sans ouvrir leur contenu."""
        return await call_files(ctx, "search_files", root_id=root_id, relative=path, pattern=pattern, recursive=recursive,
                                limit=limit, cursor=cursor, fresh=fresh, task_id=task_id, view=view)

    @mcp.tool(annotations=read_only, structured_output=False)
    async def file_metadata(ctx: Context, root_id: int, path: Relative, task_id: TaskId | None = None) -> CallToolResult:
        """Retourne le type, la taille et la date de modification d’un fichier ou dossier autorisé."""
        return await call_files(ctx, "file_metadata", root_id=root_id, path=path, task_id=task_id)

    @mcp.tool(annotations=read_only, structured_output=False)
    async def batch_metadata(ctx: Context, root_id: int, paths: MetadataPaths,
                             task_id: TaskId | None = None) -> CallToolResult:
        """Retourne les métadonnées pour 1 à 50 chemins d’un même dossier autorisé, avec les erreurs par chemin."""
        return await call_files(ctx, "batch_metadata", root_id=root_id, paths=paths, task_id=task_id)

    @mcp.tool(annotations=read_only, structured_output=False)
    async def run_workflow(ctx: Context, root_id: int, paths: MetadataPaths, task_id: TaskId | None = None) -> CallToolResult:
        """Exécute le workflow metadata_batch_v1 validé pour ce profil et réessaie à l’unité les éléments en erreur."""
        return await call_files(ctx, "run_workflow", root_id=root_id, paths=paths, task_id=task_id)

    @mcp.tool(annotations=journal, structured_output=False)
    async def compare_metadata(ctx: Context, root_id: int, path: Relative = ".",
                               view: Literal["changes", "full", "counts"] = "changes",
                               limit: PageSize = 30, cursor: Cursor | None = None, task_id: TaskId | None = None) -> CallToolResult:
        """Compare le dossier au dernier relevé local et l’actualise. Le premier appel crée la référence.

        Utilise changes pour les chemins modifiés, counts pour leurs seuls nombres, full pour le dernier relevé complet.
        Avec counts, changes_cursor permet de lire les détails via changes, sans relancer le parcours.
        Passe next_cursor avec la même vue pour lire la suite.
        """
        return await call_files(ctx, "compare_metadata", root_id=root_id, path=path, view=view, limit=limit,
                                cursor=cursor, task_id=task_id)

    @mcp.tool(annotations=journal, structured_output=False)
    def task_open() -> CallToolResult:
        """Commence le chronométrage local d’une tâche et renvoie son task_id."""
        return call("task_open")

    @mcp.tool(annotations=journal, structured_output=False)
    def task_close(task_id: TaskId, success: bool,
                   retries: Annotated[int, Field(ge=0, le=100_000)] | None = None) -> CallToolResult:
        """Clôture une tâche avec sa réussite déclarée et le nombre de reprises, si connu."""
        return call("task_close", task_id=task_id, success=success, retries=retries)

    @mcp.tool(annotations=read_only, structured_output=False)
    def suggest_workflows() -> CallToolResult:
        """Retourne les séquences d’outils observées au moins deux fois et une règle de regroupement locale."""
        return call("suggest_workflows")

    return mcp
