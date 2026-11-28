"""Comparaison reproductible sur un jeu de métadonnées synthétique."""

import statistics
import tempfile
import time
from pathlib import Path

from .engine import Engine
from .store import Store


def demo_folder(parent: Path) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="demonstration-", dir=parent))
    for number in range(1, 5):
        (folder / f"rapport-{number}.csv").write_text(f"ligne,valeur\n{number},1\n", encoding="utf-8")
    (folder / "lisez-moi.txt").write_text("Fichiers fictifs de démonstration AgentBridge.\n", encoding="utf-8")
    return folder


def run_benchmark(repetitions: int = 12) -> dict:
    with tempfile.TemporaryDirectory(prefix="agentbridge-benchmark-") as temporary:
        base = Path(temporary)
        folder = base / "fixture"
        folder.mkdir()
        names = [f"rapport-{number:03d}.csv" for number in range(180)]
        for number, name in enumerate(names):
            (folder / name).write_bytes(b"x" * (number + 1))
        subset = names[:8]
        report = {}
        results = {}
        for mode, optimized in (("baseline", False), ("optimized", True)):
            store = Store(base / f"{mode}.sqlite3")
            store.set_option("cache", optimized)
            store.set_option("compact", optimized)
            root_id = store.grant("codex", folder)
            engine = Engine(store, "codex")
            durations, results[mode] = [], []
            for _ in range(repetitions):
                start = time.perf_counter()
                opened = engine.call("task_open")
                task_id = opened.data["task_id"]
                page = engine.call("search_files", root_id=root_id, relative=".", pattern="*.csv",
                                   recursive=True, limit=8, cursor=None, fresh=False, task_id=task_id)
                if optimized:
                    batch = engine.call("batch_metadata", root_id=root_id, paths=subset, task_id=task_id)
                    items, succeeded = batch.data.get("items", []), batch.ok
                else:
                    replies = [engine.call("file_metadata", root_id=root_id, path=path, task_id=task_id)
                               for path in subset]
                    items, succeeded = [reply.data for reply in replies], all(reply.ok for reply in replies)
                expected = list(enumerate(subset, start=1))
                success = (succeeded and page.ok and page.data.get("total") == len(names)
                           and items == page.data.get("items")
                           and [(item.get("size_bytes"), item.get("path")) for item in items] == expected)
                engine.call("task_close", task_id=task_id, success=success, retries=0)
                durations.append((time.perf_counter() - start) * 1000)
                results[mode].append((page.data, items))
            measured = store.metrics()
            report[mode] = {"completed_tasks": measured["closed"], "successful_tasks": measured["successes"],
                            "tool_calls": measured["calls"], "errors": measured["errors"], "retries": measured["retries"],
                            "tool_text_bytes": measured["bytes"], "cache_hits": measured["hits"],
                            "local_total_ms": round(sum(durations), 2), "local_median_ms": round(statistics.median(durations), 2),
                            "tokens": None, "cost_per_successful_task": None}
        report["same_results"] = results["baseline"] == results["optimized"]
        return report
