import json
from pathlib import Path
import tempfile
import unittest

from raid_summary import summary


class SummaryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        (self.run_dir / "metrics.json").write_text(json.dumps(dict(
            version=15, episodes=4096, r15Origin=16, active=["a"], objective="test")))
        (self.run_dir / "a").mkdir()
        self.row = dict(step=1, source="human", style="policy", default=False,
                        score=[3, 100], verified=True, mode="cap5",
                        events=dict(sparky="2", freeze="0", haste="12"))

    def report(self, rows):
        (self.run_dir / "a/pairs.json").write_text(json.dumps(rows))
        return summary(self.run_dir)

    def test_window(self):
        report = self.report([self.row]*4 + [dict(self.row, score=[2, 80])]*197)
        self.assertIn("3/200 (1.5%) raw=3 avg=80.3% vs 1/1", report)
        self.assertIn("100%/0%/100%", report)

    def test_filters(self):
        report = self.report([dict(self.row, **change) for change in [
            dict(step=0), dict(step=256), dict(default=True), dict(source="mutation"),
            dict(style="archive"), dict(verified=False), dict(mode="open")]])
        self.assertIn("skipped 1", report)
        self.assertIn("cap5 0/1 (0.0%) raw=1", report)
        self.assertIn("open 1/1", report)

    def test_missing(self):
        self.assertIn("missing pairs", summary(self.run_dir))
        self.assertIn("no eligible", self.report([]))


if __name__ == "__main__":
    unittest.main()
