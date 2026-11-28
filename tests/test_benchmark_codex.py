import runpy
import unittest
from pathlib import Path


BENCHMARK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "packaging" / "benchmark_codex.py"))


class CodexBenchmarkTests(unittest.TestCase):
    def test_trace_requires_one_matching_agentbridge_call(self):
        arguments = {"root_id": 1, "pattern": "*.py", "view": "paths", "limit": 100, "fresh": True}
        item = {"id": "item_1", "type": "mcp_tool_call", "server": "agentbridge", "tool": "search_files",
                "status": "completed", "arguments": arguments, "error": None}
        completed = {"type": "item.completed", "item": item}
        started = {"type": "item.started", "item": item | {"status": "in_progress"}}
        verify = BENCHMARK["verified_trace"]
        self.assertTrue(verify([started, completed], arguments | {"path": ".", "recursive": True}))
        self.assertFalse(verify([completed, completed], arguments))
        self.assertFalse(verify([completed, started | {"item": item | {"id": "item_2"}}], arguments))
        self.assertFalse(verify([completed], arguments | {"view": "metadata"}))
        for other in ({"type": "command_execution"}, item | {"server": "another"}, item | {"tool": "list_directory"}):
            self.assertFalse(verify([completed, {"type": "item.started", "item": other}], arguments))

    def test_usage_uses_only_reported_counts(self):
        events = BENCHMARK["event_objects"](
            'not JSON\n[]\n{"type":"turn.started"}\n'
            '{"type":"turn.completed","usage":{"input_tokens":82,"cached_input_tokens":18,"output_tokens":9}}\n'
        )
        self.assertEqual(BENCHMARK["measured_usage"](events), (82, 18, 64, 9, 91))

    def test_unknown_or_invalid_usage_remains_blank(self):
        self.assertEqual(BENCHMARK["measured_usage"]([]), (None, None, None, None, None))
        events = [{"type": "turn.completed", "usage": {"input_tokens": 2, "cached_input_tokens": 3, "output_tokens": True}}]
        self.assertEqual(BENCHMARK["measured_usage"](events), (2, 3, None, None, None))
