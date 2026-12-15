import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import djia_backtest as market
import djia_build as build
from djia_order_test import StyledHeadings, adjustment
from djia_signal import _to_csv


class DjiaRegressionTests(unittest.TestCase):
    def test_adjacent_and_nested_formatting(self):
        title = "a specific risk across two reporting years"
        parser = StyledHeadings({title, "ordinary paragraph without any emphasis in it"})
        parser.feed("<div><b>A specific <span>risk</span></b> <strong>across two "
                    "reporting years</strong></div><p>Ordinary paragraph without any emphasis in it</p>")
        parser.close()
        parser.flush()
        self.assertEqual(parser.found, {title})

    def test_different_targets_can_have_opposite_slopes(self):
        train = [dict(x=x, level_change=x / 100, excess=-x / 100) for x in range(10)]
        level = adjustment(train, {"x": 10}, ["x"], "level_change")
        excess = adjustment(train, {"x": 10}, ["x"], "excess")
        self.assertGreater(level, 0)
        self.assertAlmostEqual(level, -excess)

    def test_mixed_signal_schema_retains_error_and_success(self):
        for rows in ([{"t": 0.5}, {"error": "read failed"}], [{"error": "read failed"}, {"t": 0.5}]):
            parsed = list(csv.DictReader(io.StringIO(_to_csv(rows))))
            self.assertEqual({r["t"] for r in parsed}, {"0.5", ""})
            self.assertEqual({r["error"] for r in parsed}, {"", "read failed"})

    def test_market_window_with_a_missing_session(self):
        dates = [str(day).zfill(3) for day in range(130)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spy.csv"
            path.write_text("date,adjusted_close\n" + "".join(
                f"{d},100\n" for d in dates if d != dates[80]))
            with patch.object(market, "SPY", path), patch.object(market, "datetime_date",
                    return_value=None), patch.object(market, "window_status",
                    return_value={"outcome_end": dates[127]}), patch.object(market, "calculate") as calc:
                self.assertIsNone(market.window_status_market({"filed": dates[64]}, dates))
                calc.assert_not_called()

    def test_metadata_refresh_preserves_corrected_project_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batch = root / "batch"
            batch.mkdir()
            (batch / "clean.txt").write_text("Verified extract.")
            manifest = batch / "djia_universe.json"
            manifest.write_text(json.dumps({"WMT-2022": dict(accession="a", text="batch/clean.txt",
                                    text_source="sec_extract", provenance="filing source")}))
            with patch.multiple(build, HERE=batch, ROOT=root, DJIA_CIK={"WMT": "104169"},
                                YEARS=["2022"], ANALYZER=root, PRICES=root), patch.object(
                    build, "real_filing_dates", return_value={"2022": ("2022-03-18", "a", "doc.htm")}):
                build.build()
                result = json.loads(manifest.read_text())["WMT-2022"]
                self.assertEqual(result["text"], "batch/clean.txt")
                self.assertEqual(result["provenance"], "filing source")


if __name__ == "__main__":
    unittest.main()
