"""Check the short codes the stage runner accepts."""

import unittest
from pathlib import Path

from stage_runner import stage_code


class StageCodeTests(unittest.TestCase):
    def test_plain_and_substage_codes(self):
        self.assertEqual(stage_code(Path("04_reuse_comparison")), "04")
        self.assertEqual(stage_code(Path("07_prediction")), "07")
        self.assertEqual(stage_code(Path("07_5_graph_visualization")), "07.5")


if __name__ == "__main__":
    unittest.main()
