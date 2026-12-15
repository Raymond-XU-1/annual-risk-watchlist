"""Regression checks for adding and resuming agent reviews."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from review_registry import read_registry, write_status


class ReviewUpdates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = self.root / "batch/results"
        self.out.mkdir(parents=True)
        (self.out/"djia_agent_audit_summary.csv").write_text("case,agent\n")
        (self.out/"djia_17_source_audit.csv").write_text("case,saved_event_decision,qc_disposition\n")
        self.run = self.root / "workswarm/runs/djia-agent-audit/ABC-2022-2023"
        self.run.mkdir(parents=True)
        self.panel = [dict(case=self.run.name,text_prior="before.txt",text_later="after.txt")]
        (self.root/"before.txt").write_text("Costs could rise.")
        (self.root/"after.txt").write_text("Costs rose.")
        (self.run/"candidates.csv").write_text("risk,decision,earlier_anchor,later_anchor,reason_en\nCosts,yes,Costs could rise.,Costs rose.,A disclosed cost occurred.\n")

    def row(self):
        return read_registry(self.root,self.panel)[0]

    def test_partial_review_then_completed_review(self):
        self.assertEqual(self.row()["review_status"], "incomplete")
        (self.run/"review.md").write_text("Reviewed both source passages.")
        (self.run/"filing_decision.txt").write_text("yes\n")
        row = self.row()
        self.assertEqual(row["model_decision"],"yes")
        write_status(self.out,[row])
        with (self.out/"remaining_agent_cases.csv").open() as f:
            self.assertEqual(list(csv.DictReader(f)),[])
        (self.run/"filing_decision.txt").write_text("review\n")
        self.assertEqual(self.row()["model_decision"],"")

    def test_accepted_recheck_replaces_review_without_losing_original(self):
        (self.run/"review.md").write_text("Original positive candidate.")
        (self.run/"filing_decision.txt").write_text("yes")
        rerun = self.root / "workswarm/runs/source-rechecks" / self.run.name
        rerun.mkdir(parents=True)
        (rerun/"review.md").write_text("Complete-source recheck remains uncertain.")
        (rerun/"filing_decision.txt").write_text("review")
        (rerun/"candidates.csv").write_text((self.run/"candidates.csv").read_text())
        folder = self.root / "batch/source_recovery"
        folder.mkdir()
        accepted = {self.run.name:dict(prior_text="before.txt",later_text="after.txt",
                                      output=str(rerun.relative_to(self.root)))}
        path = folder / "accepted_cases.json"
        path.write_text(json.dumps(accepted))
        self.assertEqual(self.row()["saved_decision"],"review")
        self.assertEqual(self.row()["model_decision"],"")
        self.assertEqual((self.run/"filing_decision.txt").read_text(),"yes")
        accepted[self.run.name]["later_text"] = "obsolete.txt"
        path.write_text(json.dumps(accepted))
        with self.assertRaisesRegex(ValueError,"Missing source"):
            self.row()

    def test_inconsistent_decision_or_unmatched_anchor_is_rejected(self):
        (self.run/"review.md").write_text("Reviewed both source passages.")
        (self.run/"filing_decision.txt").write_text("no")
        with self.assertRaisesRegex(ValueError,"conflicts"):
            self.row()
        (self.run/"filing_decision.txt").write_text("yes")
        (self.root/"after.txt").write_text("Costs stayed flat.")
        with self.assertRaisesRegex(ValueError,"anchor missing"):
            self.row()


if __name__ == "__main__":
    unittest.main()
