import unittest
from decimal import Decimal

from tests.helpers import holding, raw_client, txn
from tests.test_tools import QUIET
from wealth_advisor.agents.base import RunContext
from wealth_advisor.agents.data_fetcher import DataFetcherAgent
from wealth_advisor.analysis import compute_metrics, detect
from wealth_advisor.models import parse_client
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

CPI = {"country": "IND", "year": "2025", "rate_pct": Decimal("2.4")}


def context(raw=None, fx_source="live", cpi=ToolResult(True, CPI, "live"), rates=None):
    registry = ToolRegistry(QUIET)
    if raw is not None:
        registry.register("client_data", lambda client_id: ToolResult(True, parse_client(raw)))
    registry.register("fx_rates", lambda base: ToolResult(
        True, {"base": base, "date": "d", "rates": rates or {"USD": Decimal("0.01")}}, fx_source))
    registry.register("inflation", lambda country: cpi)
    return RunContext("run", "T1", registry, QUIET)


def run(ctx):
    return DataFetcherAgent().run(ctx)


class DataFetcherTest(unittest.TestCase):
    def test_converts_to_base_currency(self):
        usd = holding(quantity=2, price=10, cost=8, currency="USD")
        spend = {**txn("2026-12-01", -5), "currency": "USD"}
        result = run(context(raw_client(holdings=[usd], transactions=[spend])))
        self.assertEqual(result.status, "ok")
        position = result.output.positions[0]
        self.assertEqual((position.value, position.cost), (Decimal("2000"), Decimal("1600")))
        self.assertEqual(result.output.flows[0].amount, Decimal("-500"))

    def test_unconvertible_items_are_excluded_and_degrade(self):
        result = run(context(raw_client(holdings=[holding(currency="XXX")])))
        self.assertEqual((result.status, len(result.output.positions)), ("degraded", 0))
        problem = result.output.problems[0]
        self.assertEqual((problem.section, problem.index), ("holdings", 0))

    def test_problem_index_refers_to_the_record_not_the_filtered_list(self):
        records = [holding(price=None), holding(currency="XXX")]
        result = run(context(raw_client(holdings=records)))
        self.assertEqual([p.index for p in result.output.problems], [0, 1])

    def test_finding_keys_do_not_move_with_exchange_rates(self):
        spend = {**txn("2026-12-01", -5), "currency": "USD"}
        raw = raw_client(transactions=[spend, spend])
        keys = []
        for rate in ("0.01", "0.02"):
            prepared = run(context(raw, rates={"USD": Decimal(rate)})).output
            keys.append([f.key for f in detect(prepared, compute_metrics(prepared))
                         if f.code == "duplicate_transaction"])
        self.assertTrue(keys[0])
        self.assertEqual(keys[0], keys[1])

    def test_sources_say_how_old_the_data_is(self):
        result = run(context(raw_client(holdings=[holding(currency="USD")])))
        self.assertEqual((result.output.sources["fx_rates"], result.output.sources["inflation"]),
                         ("live (d)", "live (2025)"))

    def test_diversified_flag_reaches_the_analyzer(self):
        result = run(context(raw_client(holdings=[holding(diversified=True)])))
        self.assertTrue(result.output.positions[0].diversified)

    def test_missing_record_fails(self):
        self.assertEqual(run(context(raw=None)).status, "failed")

    def test_live_failure_degrades_but_offline_does_not(self):
        raw = raw_client(holdings=[holding(currency="USD")])
        self.assertEqual(run(context(raw, fx_source="fallback")).status, "degraded")
        self.assertEqual(run(context(raw, fx_source="snapshot")).status, "ok")

    def test_base_currency_only_needs_no_rates(self):
        result = run(context(raw_client()))
        self.assertNotIn("fx_rates", result.output.sources)

    def test_missing_inflation_is_a_warning_not_a_guess(self):
        result = run(context(raw_client(), cpi=ToolResult(False, error="down")))
        self.assertIsNone(result.output.inflation)
        self.assertEqual(result.status, "degraded")
        self.assertTrue(result.warnings)
