import json
import logging
import tempfile
import unittest
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError

from wealth_advisor.log import close_logger, get_logger, log_event
from wealth_advisor.tools.http import HttpError, request_json
from wealth_advisor.tools.market import make_fx_tool, make_inflation_tool
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

SNAPSHOTS = Path(__file__).resolve().parents[1] / "data" / "snapshots"
FX, CPI = SNAPSHOTS / "fx_rates.json", SNAPSHOTS / "inflation.json"
QUIET = logging.getLogger("quiet")
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False


def failing(url, **kwargs):
    raise HttpError("HTTP 503", 503)


def must_not_run(url, **kwargs):
    raise AssertionError("network used")


class RegistryTest(unittest.TestCase):
    def test_turns_exceptions_and_unknown_names_into_results(self):
        registry = ToolRegistry(QUIET)
        registry.register("boom", lambda: 1 / 0)
        registry.register("fine", lambda: ToolResult(True, 5))
        self.assertFalse(registry.call("boom").ok)
        self.assertFalse(registry.call("nope").ok)
        self.assertEqual(registry.call("fine").data, 5)


class HttpTest(unittest.TestCase):
    def run_with(self, *outcomes):
        calls, queue = [], list(outcomes)

        def opener(request, timeout):
            calls.append(request)
            outcome = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(outcome, Exception):
                raise outcome
            return BytesIO(outcome)

        try:
            return request_json("https://x.test", opener=opener, sleep=lambda s: None), calls
        except HttpError as error:
            return error, calls

    def test_retries_server_errors_but_not_client_errors(self):
        for status, attempts in ((503, 3), (429, 3), (401, 1)):
            error, calls = self.run_with(HTTPError("u", status, "m", {}, None))
            self.assertEqual((error.status, len(calls)), (status, attempts))

    def test_recovers_from_network_errors(self):
        result, calls = self.run_with(URLError("down"), TimeoutError(), b'{"a": 1.5}')
        self.assertEqual((result, len(calls)), ({"a": Decimal("1.5")}, 3))
        self.assertEqual(calls[0].get_header("User-agent"), "wealth-advisor/1.0")

    def test_non_json_reply_is_an_http_error(self):
        error, _ = self.run_with(b"<html>")
        self.assertIsInstance(error, HttpError)


class MarketTest(unittest.TestCase):
    def test_live_values_are_used(self):
        live = make_fx_tool(FX, False, fetch=lambda u, **k: {"date": "d", "rates": {"USD": Decimal("0.01")}})
        result = live(base="INR")
        self.assertEqual((result.source, result.data["rates"]["USD"]), ("live", Decimal("0.01")))

    def test_fx_falls_back_and_cross_rates_from_snapshot(self):
        result = make_fx_tool(FX, False, fetch=failing)(base="INR")
        self.assertEqual(result.source, "fallback")
        self.assertAlmostEqual(float(result.data["rates"]["USD"]), 1 / 93.68)

    def test_bad_live_payload_uses_fallback(self):
        for payload in ({}, {"date": "d", "rates": {}}, {"date": "d", "rates": {"USD": -1}}, []):
            tool = make_fx_tool(FX, False, fetch=lambda u, **k: payload)
            self.assertEqual(tool(base="INR").source, "fallback")
        for payload in ([{"message": "x"}], [{}, [{"value": None, "date": "2025"}]], {}):
            tool = make_inflation_tool(CPI, False, fetch=lambda u, **k: payload)
            self.assertEqual(tool(country="IND").source, "fallback")

    def test_negative_inflation_is_accepted(self):
        tool = make_inflation_tool(CPI, False, fetch=lambda u, **k: [{}, [{"value": Decimal("-0.4"), "date": "2025"}]])
        self.assertEqual(tool(country="IND").data["rate_pct"], Decimal("-0.4"))

    def test_offline_never_fetches_and_unknown_keys_fail(self):
        self.assertEqual(make_fx_tool(FX, True, fetch=must_not_run)(base="INR").source, "snapshot")
        self.assertFalse(make_fx_tool(FX, True)(base="ZZZ").ok)
        self.assertFalse(make_inflation_tool(CPI, True)(country="ZZZ").ok)


class LogTest(unittest.TestCase):
    def test_writes_one_json_object_per_event(self):
        with tempfile.TemporaryDirectory() as temp:
            logger = get_logger(Path(temp), "run1", console=False)
            log_event(logger, "info", "tool", "called", client_id="C1", reason="why", duration_ms=3)
            close_logger(logger)
            line = json.loads((Path(temp) / "run1.jsonl").read_text("utf-8"))
        self.assertEqual((line["run_id"], line["component"], line["event"], line["client_id"],
                          line["reason"], line["duration_ms"]), ("run1", "tool", "called", "C1", "why", 3))
