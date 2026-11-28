"""Points d’entrée de l’interface, du serveur MCP et du banc de mesure."""

import argparse
import json
from pathlib import Path

from . import __version__
from .store import CLIENTS, Store, default_database


def main() -> int:
    parser = argparse.ArgumentParser(prog="AgentBridge", description="Pont MCP local pour Windows")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", type=Path, help="base SQLite locale")
    commands = parser.add_subparsers(dest="command")
    mcp = commands.add_parser("mcp", help="démarrer le serveur MCP stdio")
    mcp.add_argument("--client", choices=CLIENTS, required=True)
    demo = commands.add_parser("demo", help="créer et autoriser un dossier fictif")
    demo.add_argument("--client", choices=CLIENTS, default="codex")
    commands.add_parser("benchmark", help="comparer les variantes sur des données fictives")
    commands.add_parser("configure-clients", help="raccorder les clients après installation")
    commands.add_parser("unconfigure-clients", help="retirer les raccordements créés par l’installateur")
    options = parser.parse_args()
    if options.command == "benchmark":
        from .benchmark import run_benchmark

        report = run_benchmark()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return int(not report["same_results"] or any(
            report[mode]["successful_tasks"] != report[mode]["completed_tasks"]
            for mode in ("baseline", "optimized")
        ))

    database = options.db if options.db is not None else default_database()
    if options.command == "unconfigure-clients" and not database.is_file():
        return 0
    store = Store(database)
    if options.command == "mcp":
        from .engine import Engine
        from .server import server_for

        server_for(Engine(store, options.client)).run(transport="stdio")
    elif options.command == "demo":
        from .benchmark import demo_folder

        folder = demo_folder(store.path.parent / "demos")
        print(json.dumps({"root_id": store.grant(options.client, folder), "folder": str(folder)}, ensure_ascii=True))
    elif options.command in ("configure-clients", "unconfigure-clients"):
        from .setup_clients import setup_clients

        print(json.dumps(setup_clients(store, remove=options.command == "unconfigure-clients")))
    else:
        from .ui import run

        run(store)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
