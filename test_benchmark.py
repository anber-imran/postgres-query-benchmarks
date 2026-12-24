import json
import unittest
from pathlib import Path
from benchmark import CASES, nodes


class Checks(unittest.TestCase):
    def test_tree(self):
        tree = {"Node Type": "Limit", "Plans": [{"Node Type": "Index Scan"}]}
        self.assertEqual(list(nodes(tree)), ["Limit", "Index Scan"])

    def test_saved_run(self):
        report = json.loads(Path("results/plans.json").read_text())
        self.assertEqual(set(report["cases"]), set(CASES))
        for item in report["cases"].values():
            self.assertGreater(item["index_bytes"], 0)
            for side in ("before", "after"):
                run = item[side]
                self.assertEqual(len(run["ms"]), report["repeats"])
                self.assertEqual(run["plan"]["Plan"]["Actual Rows"], item["result_rows"])
                self.assertTrue(run["nodes"])
        self.assertEqual(report["cases"]["summary"]["result_rows"], 53)
