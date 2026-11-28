"""Test du serveur local dans un état temporaire sans permissions."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from .connection import CLIENT_NAMES, launch_command


class ProbeError(RuntimeError):
    """Échec de démarrage ou de réponse affichable dans l’interface."""


def probe_local(client: str) -> int:
    with TemporaryDirectory(prefix="agentbridge-diagnostic-") as directory:
        command, *args = launch_command(Path(directory) / "test.sqlite3", client)
        if not Path(command).is_file():
            raise ProbeError("L’exécutable du serveur MCP est introuvable dans cette distribution.")
        parameters = StdioServerParameters(command=command, args=args, cwd=directory)

        async def inspect_server():
            with open(os.devnull, "w", encoding="utf-8") as stderr, anyio.fail_after(15):
                async with stdio_client(parameters, errlog=stderr) as (reader, writer):
                    async with ClientSession(reader, writer) as session:
                        info = await session.initialize()
                        tools = await session.list_tools()
                        status = await session.call_tool("status")
            return info.serverInfo.name, tools.tools, status

        try:
            server, tools, status = anyio.run(inspect_server)
        except TimeoutError:
            raise ProbeError("Le serveur MCP n’a pas répondu dans le délai de 15 secondes.") from None
        except (ExceptionGroup, OSError, ValueError):
            raise ProbeError("Le diagnostic local MCP a échoué au démarrage ou pendant l’échange.") from None

        if server != "AgentBridge" or not tools or status.isError or len(status.content) != 1:
            raise ProbeError("Le serveur MCP a renvoyé un diagnostic inattendu.")
        content = status.content[0]
        try:
            data = json.loads(content.text) if isinstance(content, TextContent) else None
        except json.JSONDecodeError:
            data = None
        if not isinstance(data, dict) or data.get("client") != CLIENT_NAMES[client]:
            raise ProbeError("Le serveur MCP a répondu avec un profil inattendu.")
        return len(tools)
