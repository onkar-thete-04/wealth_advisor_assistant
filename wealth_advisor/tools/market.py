"""Exchange rates and inflation from free APIs, with a local snapshot as backup."""
import json
from decimal import Decimal
from pathlib import Path

from wealth_advisor.tools.http import HttpError, request_json
from wealth_advisor.tools.registry import ToolResult

FX_URL = "https://api.frankfurter.app/latest?from={base}"
CPI_URL = "https://api.worldbank.org/v2/country/{country}/indicator/FP.CPI.TOTL.ZG?format=json&mrnev=1"
BAD_REPLY = (HttpError, ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError)


def _number(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("not a finite number")
    return number


def _with_fallback(offline, live, snapshot):
    failure = None
    if not offline:
        try:
            return ToolResult(True, live(), "live")
        except BAD_REPLY as error:
            failure = f"live call failed: {error if isinstance(error, HttpError) else type(error).__name__}"
    data = snapshot()
    source = "snapshot" if offline else "fallback"
    if data is None:
        return ToolResult(False, source=source, error=failure or "not in the snapshot")
    return ToolResult(True, data, source, failure)


def _read(path):
    return json.loads(Path(path).read_text("utf-8"), parse_float=Decimal)


def make_fx_tool(snapshot: Path, offline: bool, fetch=request_json):
    def fx_rates(base: str):
        def live():
            reply = fetch(FX_URL.format(base=base))
            rates = {code: _number(rate) for code, rate in reply["rates"].items()}
            if not rates or min(rates.values()) <= 0:
                raise ValueError("no usable rates")
            return {"base": base, "date": str(reply["date"]), "rates": rates}

        def saved():
            stored = _read(snapshot)
            per_usd = {**{c: _number(r) for c, r in stored["rates"].items()}, "USD": Decimal(1)}
            if base not in per_usd:
                return None
            rates = {code: rate / per_usd[base] for code, rate in per_usd.items() if code != base}
            return {"base": base, "date": stored["date"], "rates": rates}

        return _with_fallback(offline, live, saved)

    return fx_rates


def make_inflation_tool(snapshot: Path, offline: bool, fetch=request_json):
    def inflation(country: str):
        def live():
            latest = fetch(CPI_URL.format(country=country))[1][0]
            return {"country": country, "year": str(latest["date"]), "rate_pct": _number(latest["value"])}

        def saved():
            entry = _read(snapshot).get(country)
            return entry and {"country": country, "year": entry["year"],
                              "rate_pct": _number(entry["rate_pct"])}

        return _with_fallback(offline, live, saved)

    return inflation
