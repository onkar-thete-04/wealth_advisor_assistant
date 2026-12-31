import time
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from tests.helpers import raw_client
from tests.test_tools import CPI, FX, QUIET
from wealth_advisor.agents.analyzer import AnalyzerAgent
from wealth_advisor.agents.base import Flow, Position, PreparedData, RunContext
from wealth_advisor.agents.data_fetcher import DataFetcherAgent
from wealth_advisor.analysis import compute_metrics, detect
from wealth_advisor.models import Problem, parse_client
from wealth_advisor.tools.client_data import load_client
from wealth_advisor.tools.market import make_fx_tool, make_inflation_tool
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

CLIENTS = Path(__file__).resolve().parents[1] / "data" / "clients"


def pos(value, asset_class="equity", asset="A", cost=None):
    return Position(asset, asset_class, Decimal(value), Decimal(value if cost is None else cost))


def flow(when, amount, category="food", description="x"):
    return Flow(date.fromisoformat(when), Decimal(amount), category, description)


def data(positions=(), flows=(), problems=(), profile="balanced", inflation="2.4", as_of="2026-12-31"):
    client, _ = parse_client(raw_client(risk_profile=profile, as_of=as_of))
    rate = None if inflation is None else {"country": "IND", "year": "2025", "rate_pct": Decimal(inflation)}
    return PreparedData(client, list(positions), list(flows), list(problems), rate, {})


def findings(prepared):
    return detect(prepared, compute_metrics(prepared))


def codes(prepared):
    return [f.code for f in findings(prepared)]


BALANCED = [pos(200, "cash", "c")] + [pos(150, asset=f"e{i}") for i in range(4)] + \
           [pos(100, "debt", "d1"), pos(100, "debt", "d2")]
SPENDS = [flow(f"2026-0{m}-05", -1000 - m) for m in range(1, 9)]
RENT = [flow(f"2026-0{m}-03", -30000, "rent", "rent") for m in range(1, 4)]


class MetricsTest(unittest.TestCase):
    def test_values(self):
        flows = [flow("2026-11-01", 1000, "salary"), flow("2026-11-02", -400),
                 flow("2026-12-01", 1000, "salary"), flow("2026-12-02", -600)]
        m = compute_metrics(data([pos(600, "cash", cost=600), pos(1400, cost=1000)], flows))
        self.assertEqual((m["portfolio_value"], m["unrealised_gain"]), (2000, 400))
        self.assertEqual(m["allocation_pct"], {"cash": 30, "equity": 70})
        self.assertEqual((m["avg_monthly_income"], m["avg_monthly_spending"]), (1000, 500))
        self.assertEqual((m["savings_rate_pct"], m["cash_months"]), (50, Decimal("1.2")))
        self.assertEqual(m["cash_inflation_erosion"], Decimal("14.4"))
        self.assertFalse(m["partial"])

    def test_empty_client_has_metrics_and_no_crash(self):
        empty = data()
        m = compute_metrics(empty)
        self.assertEqual(m["portfolio_value"], 0)
        self.assertEqual(m["allocation_pct"], {})
        self.assertIsNone(m["cash_months"])
        self.assertIsNone(m["savings_rate_pct"])
        self.assertEqual(detect(empty, m), [])


class RuleTest(unittest.TestCase):
    def test_balanced_portfolio_has_no_findings(self):
        self.assertEqual(codes(data(BALANCED, [flow("2026-01-05", -50), flow("2026-01-01", 5000, "salary")])), [])

    def test_recurring_rent_is_not_unusual(self):
        self.assertNotIn("unusual_transaction", codes(data(flows=SPENDS + RENT)))

    def test_one_off_large_spend_is_flagged(self):
        big = flow("2026-04-09", -500000, "transfer", "SECRET-PAYEE")
        unusual = [f for f in findings(data(flows=SPENDS + RENT + [big])) if f.code == "unusual_transaction"]
        self.assertEqual([f.evidence["amount"] for f in unusual], [Decimal("500000.00")])
        self.assertIn("SECRET-PAYEE", unusual[0].message)
        self.assertNotIn("SECRET-PAYEE", str(unusual[0].evidence))

    def test_identical_spends_elsewhere_use_the_median_multiple(self):
        flows = [flow(f"2026-0{m}-05", -100, description=str(m)) for m in range(1, 7)]
        self.assertIn("unusual_transaction", codes(data(flows=flows + [flow("2026-06-09", -301, "other")])))
        self.assertNotIn("unusual_transaction", codes(data(flows=flows + [flow("2026-06-09", -299, "other")])))

    def test_too_few_transactions_is_reported_not_guessed(self):
        few = data(flows=[flow("2026-01-01", -10), flow("2026-01-02", -10000, "other")])
        m = compute_metrics(few)
        self.assertNotIn("unusual_transaction", [f.code for f in detect(few, m)])
        self.assertTrue(m["not_checked"])

    def test_duplicates_are_grouped(self):
        twice = [flow("2026-01-01", -10), flow("2026-01-01", -10), flow("2026-01-01", -10)]
        found = [f for f in findings(data(flows=twice)) if f.code == "duplicate_transaction"]
        self.assertEqual([f.evidence["count"] for f in found], [3])
        self.assertNotIn("duplicate_transaction", codes(data(flows=[flow("2026-01-01", -10), flow("2026-01-02", -10)])))

    def test_concentration_ignores_cash(self):
        self.assertIn("concentration", codes(data([pos(30, asset="x"), pos(70, "cash")])))
        self.assertNotIn("concentration", codes(data([pos(25, asset="x"), pos(75, "cash")])))

    def test_allocation_drift(self):
        self.assertIn("allocation_drift", codes(data([pos(80), pos(20, "cash")], profile="conservative")))
        self.assertNotIn("allocation_drift", codes(data([pos(70), pos(30, "cash")])))
        self.assertNotIn("allocation_drift", codes(data([pos(100)], profile=None)))

    def test_cash_flow_and_emergency_fund(self):
        flows = [flow("2026-12-01", 100, "salary"), flow("2026-12-02", -101)]
        self.assertIn("negative_cash_flow", codes(data(flows=flows)))
        self.assertIn("low_emergency_fund", codes(data([pos(302, "cash")], flows)))
        self.assertNotIn("low_emergency_fund", codes(data([pos(303, "cash")], flows)))

    def test_large_loss(self):
        self.assertIn("large_loss", codes(data([pos(79, cost=100)])))
        self.assertNotIn("large_loss", codes(data([pos(80, cost=100)])))
        self.assertNotIn("large_loss", codes(data([pos(80, cost=0)])))

    def test_problems_become_findings_ordered_by_severity(self):
        prepared = data([pos(1000, "cash")],
                        [flow("2026-01-01", 100, "salary"), flow("2026-01-02", -10), flow("2026-01-02", -10)],
                        [Problem("holdings", 1, "missing or invalid price")], profile=None)
        found = findings(prepared)
        self.assertEqual([(f.id, f.severity) for f in found], [("F1", "high"), ("F2", "medium")])
        self.assertEqual(found[1].code, "data_quality")
        self.assertEqual(found[1].key, "data_quality:holdings:1")
        self.assertTrue(compute_metrics(prepared)["partial"])


class ReviewFindingsTest(unittest.TestCase):
    def test_lots_of_one_asset_are_added_together(self):
        found = codes(data([pos(20, asset="x"), pos(20, asset="x"), pos(60, "cash")], profile=None))
        self.assertEqual(found.count("concentration"), 1)
        lots = [pos(50, asset="y", cost=100), pos(100, asset="y", cost=100)]
        self.assertEqual(codes(data(lots, profile=None)).count("large_loss"), 1)

    def test_similar_large_transfers_in_two_months_are_both_flagged(self):
        for category in ("transfer", ""):
            transfers = [flow("2026-04-09", -450000, category, "payee A"),
                         flow("2026-05-09", -430000, category, "payee B")]
            found = [c for c in codes(data(flows=SPENDS + transfers)) if c == "unusual_transaction"]
            self.assertEqual(len(found), 2, category)

    def test_three_months_of_a_similar_amount_is_recurring_whatever_the_text(self):
        rent = [flow(f"2026-0{m}-03", -30000, "rent", f"rent for month {m}") for m in range(1, 4)]
        self.assertNotIn("unusual_transaction", codes(data(flows=SPENDS + rent)))

    def test_cash_flow_key_is_the_same_in_every_month(self):
        keys = set()
        for month in ("11", "12"):
            prepared = data(flows=[flow(f"2026-{month}-02", -100)])
            keys |= {f.key for f in findings(prepared) if f.code == "negative_cash_flow"}
        self.assertEqual(len(keys), 1)


class ExtremeValuesTest(unittest.TestCase):
    def test_huge_ratios_do_not_crash(self):
        flows = [flow("2026-01-01", "0.000001", "salary"), flow("2026-01-02", "-0.000001")]
        extreme = data([pos("1e22", "cash")], flows)
        self.assertGreater(compute_metrics(extreme)["cash_months"], 0)


class AccuracyTest(unittest.TestCase):
    def test_regular_spending_needs_double_the_typical_amount(self):
        spends = [flow(f"2026-0{m}-05", -1000 - m) for m in range(1, 9)]
        self.assertNotIn("unusual_transaction", codes(data(flows=spends + [flow("2026-08-09", -1500, "other")])))
        self.assertIn("unusual_transaction", codes(data(flows=spends + [flow("2026-08-09", -2100, "other")])))

    def test_unfinished_month_is_not_judged(self):
        flows = [flow("2026-11-01", 1000, "salary"), flow("2026-11-02", -500), flow("2026-12-02", -600)]
        self.assertNotIn("negative_cash_flow", codes(data(flows=flows, as_of="2026-12-15")))
        self.assertIn("negative_cash_flow", codes(data(flows=flows, as_of="2026-12-31")))
        only = compute_metrics(data(flows=flows[-1:], as_of="2026-12-15"))
        self.assertIn("cash flow: no finished month yet", only["not_checked"])

    def test_cash_cover_uses_the_typical_month(self):
        flows = [flow(f"2026-{m:02}-05", -100) for m in range(8, 12)] + [flow("2026-12-05", -10000)]
        m = compute_metrics(data([pos(400, "cash")], flows))
        self.assertEqual((m["typical_monthly_spending"], m["cash_months"]), (100, 4))

    def test_diversified_funds_are_not_a_concentration(self):
        fund = Position("Index ETF", "equity", Decimal(90), Decimal(90), True)
        self.assertNotIn("concentration", codes(data([fund, pos(10, "cash")], profile=None)))
        mixed = [fund, Position("Index ETF", "equity", Decimal(90), Decimal(90), False)]
        self.assertIn("concentration", codes(data(mixed, profile=None)))

    def test_many_transactions_stay_fast(self):
        flows = [flow("2026-01-05", -1000 - i % 50, description=str(i)) for i in range(6000)]
        started = time.perf_counter()
        codes(data(flows=flows))
        self.assertLess(time.perf_counter() - started, 5)


class AnalyzerAgentTest(unittest.TestCase):
    def analyse(self, client_id):
        tools = ToolRegistry(QUIET)
        tools.register("client_data", lambda client_id: ToolResult(True, load_client(CLIENTS, client_id)))
        tools.register("fx_rates", make_fx_tool(FX, True))
        tools.register("inflation", make_inflation_tool(CPI, True))
        ctx = RunContext("r", client_id, tools, QUIET)
        ctx.data = DataFetcherAgent().run(ctx).output
        return AnalyzerAgent().run(ctx)

    def test_sample_clients(self):
        healthy, risky, messy = (self.analyse(c) for c in ("C001", "C002", "C003"))
        self.assertEqual([f.code for f in healthy.output.findings], [])
        self.assertLessEqual({"unusual_transaction", "duplicate_transaction", "concentration",
                              "low_emergency_fund", "large_loss", "negative_cash_flow",
                              "allocation_drift"}, {f.code for f in risky.output.findings})
        self.assertEqual(messy.status, "degraded")
