import hashlib
import json
import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agentbridge.files import DirectoryCache
from agentbridge.store import BridgeError


class SearchViewTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "sample"
        (self.root / "sous-dossier").mkdir(parents=True)
        for path in ("alpha.CSV", "sous-dossier/résumé.csv", "été.csv", "notes.txt"):
            (self.root / path).write_bytes(b"sample")
        self.cache = DirectoryCache()

    def page(self, **changes):
        options = dict(relative=".", pattern="*.csv", recursive=True, limit=100,
                       cursor=None, fresh=False, options={"revision": 0, "cache": 1})
        return self.cache.page(self.root, **(options | changes))

    def test_paths_match_metadata_with_smaller_responses_without_reading_files(self):
        with (patch.object(Path, "open", side_effect=AssertionError("Lecture de contenu")),
              patch("builtins.open", side_effect=AssertionError("Lecture de contenu"))):
            metadata, first_hit = self.page()
            paths, second_hit = self.page(view="paths")
        self.assertFalse(first_hit)
        self.assertTrue(second_hit)
        expected = [entry["path"] for entry in metadata["items"]]
        self.assertEqual(paths, metadata | {"items": expected})
        self.assertEqual(expected, ["alpha.CSV", "sous-dossier/résumé.csv", "été.csv"])
        self.assertLess(len(json.dumps(paths, ensure_ascii=False).encode("utf-8")),
                        len(json.dumps(metadata, ensure_ascii=False).encode("utf-8")))

    def test_pagination_keeps_legacy_and_view_specific_cursors(self):
        metadata, _ = self.page()
        legacy_values = [str(self.root), (), "*.csv", True, 0, 0, metadata["items"]]
        old_cursor = hashlib.sha256(json.dumps(legacy_values, ensure_ascii=True).encode()).hexdigest()[:24] + ":1"
        self.assertEqual(self.page(limit=1)[0]["next_cursor"], old_cursor)
        self.assertEqual(self.page(cursor=old_cursor)[0]["items"], metadata["items"][1:])
        first, _ = self.page(view="paths", limit=1)
        remainder, _ = self.page(view="paths", limit=2, cursor=first["next_cursor"])
        self.assertEqual(first["items"] + remainder["items"], [item["path"] for item in metadata["items"]])
        self.assertEqual((remainder["offset"], remainder["total"], remainder["next_cursor"]), (1, 3, None))
        for view, cursor, pattern in (("metadata", first["next_cursor"], "*.csv"),
                                      ("paths", old_cursor, "*.csv"),
                                      ("paths", first["next_cursor"], "*.CSV")):
            with self.subTest(view=view, cursor=cursor, pattern=pattern), self.assertRaises(BridgeError):
                self.page(view=view, cursor=cursor, pattern=pattern)

    def test_path_cursor_survives_metadata_updates_but_not_new_results(self):
        metadata, _ = self.page(limit=1)
        first, _ = self.page(view="paths", limit=1)
        (self.root / "sous-dossier/résumé.csv").write_bytes(b"new-length")
        remainder, hit = self.page(view="paths", cursor=first["next_cursor"], fresh=True)
        self.assertFalse(hit)
        self.assertEqual(remainder["items"], ["sous-dossier/résumé.csv", "été.csv"])
        with self.assertRaises(BridgeError):
            self.page(cursor=metadata["next_cursor"], fresh=True)
        (self.root / "sous-dossier/new.csv").touch()
        with self.assertRaises(BridgeError):
            self.page(view="paths", cursor=first["next_cursor"], fresh=True)
        current, revision_hit = self.page(view="paths", options={"revision": 1, "cache": 1})
        self.assertFalse(revision_hit)
        self.assertEqual(current["total"], 4)

    def test_paths_keep_security_checks_and_exclusions(self):
        for changes in ({"relative": "../outside"}, {"relative": "CON"}, {"pattern": "dir/*.csv"},
                        {"view": "unsupported"}):
            with self.subTest(changes=changes), self.assertRaises(BridgeError):
                self.page(**({"view": "paths"} | changes))

        outside = self.root.with_name("outside")
        outside.mkdir()
        (outside / "private.csv").touch()
        link = self.root / "link"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        result, _ = self.page(view="paths")
        self.assertEqual((result["total"], result["excluded_links"], result["excluded_names"]), (3, 1, 0))
        with self.assertRaises(BridgeError):
            self.page(view="paths", relative="link")

        class InvalidEntry:
            name = "dossier. "

            def stat(self, **kwargs):
                raise AssertionError("Métadonnées d’un nom ambigu")

        with patch("agentbridge.files.os.scandir", return_value=nullcontext([InvalidEntry()])):
            result, _ = self.page(view="paths", fresh=True)
        self.assertEqual((result["items"], result["excluded_names"]), ([], 1))


if __name__ == "__main__":
    unittest.main()
