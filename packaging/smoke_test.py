"""Verify the Windows installer and its bundled MCP server in a temporary directory."""

import argparse
import asyncio
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


async def check_mcp(command: list[str]) -> list[str]:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    async def send(method: str, params: dict, request_id: int | None = None) -> dict:
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            request["id"] = request_id
        process.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
        await process.stdin.drain()
        if request_id is None:
            return {}

        while line := await process.stdout.readline():
            response = json.loads(line)
            if response.get("id") == request_id:
                if "error" in response:
                    raise RuntimeError(f"MCP {method}: {response['error']}")
                return response["result"]
        raise RuntimeError(f"MCP server exited during {method}.")

    try:
        async with asyncio.timeout(30):
            init = await send("initialize", {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "AgentBridge packaging test", "version": "1"},
            }, request_id=1)
            if "tools" not in init["capabilities"]:
                raise RuntimeError("MCP server did not advertise tool support.")
            await send("notifications/initialized", {})
            result = await send("tools/list", {}, request_id=2)
            tools = [tool["name"] for tool in result["tools"]]
            if "allowed_roots" not in tools:
                raise RuntimeError("MCP server did not register its file permissions tool.")
            permissions = await send("tools/call", {"name": "allowed_roots", "arguments": {}}, request_id=3)
            if permissions.get("isError") or json.loads(permissions["content"][0]["text"]) != {"roots": []}:
                raise RuntimeError("A fresh install did not start with an empty permission list.")
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=10)
        except TimeoutError:
            process.kill()
            await process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"MCP process stopped with code {process.returncode}.")
    return tools


def main() -> None:
    default_setup = Path(__file__).resolve().parents[1] / "dist" / "AgentBridge-Setup-x64.exe"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=Path, default=default_setup)
    setup = parser.parse_args().setup.resolve(strict=True)

    with TemporaryDirectory(prefix="AgentBridge smoke ") as directory:
        sandbox = Path(directory)
        installed = sandbox / "App"
        log = sandbox / "setup.log"
        result = subprocess.run([
            str(setup), "/PORTABLE=1", "/VERYSILENT", "/SUPPRESSMSGBOXES",
            "/NORESTART", "/SP-", f"/DIR={installed}", f"/LOG={log}",
        ], timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode != 0:
            details = log.read_text(encoding="utf-8-sig", errors="replace") if log.exists() else ""
            raise RuntimeError(f"Installer exited with code {result.returncode}.\n{details[-2500:]}")

        gui = installed / "AgentBridge.exe"
        mcp = installed / "AgentBridgeMcp.exe"
        python_runtime = installed / "_internal" / "python312.dll"
        if not all(path.is_file() for path in (gui, mcp, python_runtime)):
            raise RuntimeError("The installed bundle is missing an executable or its runtime.")
        if any(installed.glob("unins*.exe")):
            raise RuntimeError("Portable extraction created an uninstaller.")

        tools = asyncio.run(check_mcp([str(mcp), "--db", str(sandbox / "smoke.db"), "mcp", "--client", "codex"]))
        print(f"Portable installation and MCP OK ({len(tools)} tools): {', '.join(tools)}")


if __name__ == "__main__":
    main()
