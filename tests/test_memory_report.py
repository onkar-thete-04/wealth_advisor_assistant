import json
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from tests.helpers import raw_client
from tests.test_tools import QUIET
from wealth_advisor.agents.base import Advice, Analysis, PreparedData, RunContext
from wealth_advisor.memory import History, compare
from wealth_advisor.models import Finding, Recommendation, parse_client
from wealth_advisor.report import build_report, write_report


def run(keys, value="100.00", currency="INR", partial=False, run_at="t1"):
    return {"run_at": run_at, "as_of": "2026-12-31", "base_currency": currency,
            "portfolio_value": value, "finding_keys": keys, "partial": partial}


class MemoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "history.db"

    def test_history_round_trip_and_comparison(self):
        history = History(self.path)
        self.assertIsNone(history.latest("T1"))
        history.save("T1", run(["x"]))
        history.save("T1", run(["a", "b"]))
        history.save("OTHER", run(["z"]))
        delta = compare(history.latest("T1"), run(["b", "c"], "150.00", run_at="t2"))
        self.assertEqual((delta["new"], delta["recurring"], delta["resolved"], delta["value_change"]),
                         (["c"], ["b"], ["a"], "50.00"))
        self.assertEqual(delta["previous_run_at"], "t1")

    def test_first_run_has_nothing_to_compare(self):
        delta = compare(None, run(["a"]))
        self.assertEqual((delta["new"], delta["previous_run_at"], delta["value_change"]), (["a"], None, None))

    def test_partial_data_claims_nothing_resolved(self):
        delta = compare(run(["a"]), run([], "10.00", partial=True))
        self.assertEqual((delta["resolved"], delta["value_change"]), ([], None))
        self.assertIsNone(compare(run([], partial=True), run([]))["value_change"])

    def test_currency_change_gives_no_value_change(self):
        self.assertIsNone(compare(run([]), run([], currency="USD"))["value_change"])

    def test_corrupt_database_raises_and_is_not_deleted(self):
        self.path.write_bytes(b"not a database" * 100)
        with self.assertRaises(sqlite3.Error):
            History(self.path).latest("T1")
        self.assertEqual(self.path.read_bytes(), b"not a database" * 100)


class ReportTest(unittest.TestCase):
    def test_report_is_json_and_markdown(self):
        client, _ = parse_client(raw_client())
        ctx = RunContext("r", "T1", None, QUIET, warnings=["careful"])
        ctx.data = PreparedData(client, [], [], [], None, {"fx_rates": "live"})
        finding = Finding("F1", "concentration", "medium", "k", "a|b <script>", {"share_pct": Decimal("40.00")})
        ctx.analysis = Analysis({"portfolio_value": Decimal("10.00")}, [finding])
        ctx.advice = Advice([Recommendation("Act", "Because", "high", ["F1"])], "ai")
        with tempfile.TemporaryDirectory() as temp:
            json_path, md_path = write_report(build_report(ctx, "ok", compare(None, run(["k"]))), Path(temp))
            saved = json.loads(json_path.read_text("utf-8"))
            text = md_path.read_text("utf-8")
        self.assertEqual((json_path.name, md_path.name), ("T1.json", "T1.md"))
        self.assertTrue(saved["needs_human_review"])
        self.assertEqual(saved["metrics"]["portfolio_value"], "10.00")
        for expected in ("Recommendations", "Act", "careful", "a\\|b &lt;script>", "Changes since the last run"):
            self.assertIn(expected, text)

    def test_computed_figures_sit_under_each_recommendation(self):
        finding = Finding("F1", "concentration", "medium", "k", "Fund is 38.19% of the portfolio", {})
        ctx = RunContext("r", "T1", None, QUIET)
        ctx.analysis = Analysis({}, [finding])
        ctx.advice = Advice([Recommendation("Trim the holding", "It is too large.", "medium", ["F1"])], "ai")
        with tempfile.TemporaryDirectory() as temp:
            _, md_path = write_report(build_report(ctx, "ok", None), Path(temp))
            advice = md_path.read_text("utf-8").split("## Findings")[0]
            self.assertIn("It is too large. F1\n  - F1: Fund is 38.19% of the portfolio", advice)

    def test_record_text_cannot_add_images_or_links(self):
        finding = Finding("F1", "concentration", "medium", "k", "![x](http://evil/p.png)", {})
        ctx = RunContext("r", "T1", None, QUIET)
        ctx.analysis = Analysis({}, [finding])
        with tempfile.TemporaryDirectory() as temp:
            _, md_path = write_report(build_report(ctx, "ok", None), Path(temp))
            self.assertNotIn("![x](", md_path.read_text("utf-8"))

    def test_failed_report_without_data(self):
        report = build_report(RunContext("r", "T1", None, QUIET), "failed", None)
        self.assertEqual((report["findings"], report["status"]), ([], "failed"))
        with tempfile.TemporaryDirectory() as temp:
            write_report(report, Path(temp))
