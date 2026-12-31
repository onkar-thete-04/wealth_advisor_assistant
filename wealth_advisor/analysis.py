"""Metrics and anomaly rules. Pure functions: no files, network or AI."""
from collections import Counter, defaultdict
from decimal import Context, Decimal
from statistics import median

from wealth_advisor import config
from wealth_advisor.models import Finding

SEVERITY_ORDER = ("high", "medium", "low")
MAD_TO_SIGMA = Decimal("0.6745")


def _round(value):
    # extra precision: a large amount over a tiny one must not raise
    return None if value is None else Decimal(value).quantize(Decimal("0.01"), context=Context(prec=60))


def _months(flows):
    """{'YYYY-MM': (income, spending)}, spending as a positive number."""
    months = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for f in flows:
        months[f"{f.date:%Y-%m}"][f.amount < 0] += abs(f.amount)
    return months


def compute_metrics(data):
    value = sum((p.value for p in data.positions), Decimal(0))
    by_class = defaultdict(Decimal)
    for p in data.positions:
        by_class[p.asset_class] += p.value
    months = _months(data.flows)
    income = sum((m[0] for m in months.values()), Decimal(0)) / len(months) if months else None
    spending = sum((m[1] for m in months.values()), Decimal(0)) / len(months) if months else None
    cash = by_class.get("cash", Decimal(0))

    not_checked = []
    if sum(f.amount < 0 for f in data.flows) <= config.MIN_COMPARABLE:
        not_checked.append("unusual transactions: not enough spending history")
    if not spending:
        not_checked.append("emergency fund: no spending data")
    if not data.client.risk_profile or not value:
        not_checked.append("allocation drift: needs a risk profile and holdings")

    return {
        "portfolio_value": _round(value),
        "allocation_pct": {c: _round(v / value * 100) for c, v in by_class.items()} if value else {},
        "unrealised_gain": _round(value - sum((p.cost for p in data.positions), Decimal(0))),
        "avg_monthly_income": _round(income),
        "avg_monthly_spending": _round(spending),
        "savings_rate_pct": _round((income - spending) / income * 100) if income else None,
        "cash_months": _round(cash / spending) if spending else None,
        "cash_inflation_erosion": _round(cash * data.inflation["rate_pct"] / 100) if data.inflation else None,
        "partial": bool(data.problems),
        "not_checked": not_checked,
    }


def _recurs(flow, spends):
    """A repeating payment: the same text in another month, or a similar amount in several months."""
    similar = [other for other in spends if other.category == flow.category
               and abs(other.amount - flow.amount) <= abs(flow.amount) * config.RECURRING_TOLERANCE]
    months = {(other.date.year, other.date.month) for other in similar}
    own = (flow.date.year, flow.date.month)
    same_text = flow.description and any(
        other.description == flow.description and (other.date.year, other.date.month) != own
        for other in similar)
    return bool(same_text) or bool(flow.category) and len(months) >= config.RECURRING_MONTHS


def _key_amount(flow):
    return flow.original or _round(flow.amount)


def _unusual(spends):
    for index, flow in enumerate(spends):
        others = [-f.amount for i, f in enumerate(spends) if i != index]
        if len(others) < config.MIN_COMPARABLE:
            return
        amount, typical = -flow.amount, median(others)
        if amount <= typical or _recurs(flow, spends):
            continue
        mad = median(abs(o - typical) for o in others)
        if mad:
            outlier = MAD_TO_SIGMA * (amount - typical) / mad > config.OUTLIER_Z
        else:
            outlier = amount > typical * config.OUTLIER_MEDIAN_MULTIPLE
        if outlier:
            yield ("unusual_transaction", "high", f"{flow.date}:{_key_amount(flow)}",
                   f"Unusual spend of {_round(amount)} on {flow.date}: {flow.description}",
                   {"date": str(flow.date), "amount": _round(amount), "typical": _round(typical)})


def _duplicates(flows):
    counts = Counter((f.date, f.amount, f.description, _key_amount(f)) for f in flows)
    for (when, amount, description, key_amount), count in counts.items():
        if count > 1:
            yield ("duplicate_transaction", "high", f"{when}:{key_amount}",
                   f"{count} identical transactions of {_round(amount)} on {when}: {description}",
                   {"date": str(when), "amount": _round(amount), "count": count})


def _portfolio(data, metrics):
    value = sum((p.value for p in data.positions), Decimal(0))
    assets = defaultdict(lambda: [Decimal(0), Decimal(0)])  # several lots make one holding
    for p in data.positions:
        assets[p.asset, p.asset_class][0] += p.value
        assets[p.asset, p.asset_class][1] += p.cost
    for (asset, asset_class), (held, cost) in assets.items():
        if value and asset_class != "cash":
            share = held / value * 100
            if share > config.CONCENTRATION_PCT:
                yield ("concentration", "medium", asset,
                       f"{asset} is {_round(share)}% of the portfolio",
                       {"asset_class": asset_class, "share_pct": _round(share)})
        if cost > 0 and held < cost * (100 - config.LOSS_PCT) / 100:
            loss = _round((cost - held) / cost * 100)
            yield ("large_loss", "medium", asset, f"{asset} is down {loss}% on its cost",
                   {"asset_class": asset_class, "loss_pct": loss})

    profile = data.client.risk_profile
    if profile and value:
        equity = metrics["allocation_pct"].get("equity", Decimal(0))
        target = config.EQUITY_TARGET_PCT[profile]
        if abs(equity - target) > config.DRIFT_POINTS:
            yield ("allocation_drift", "medium", "equity",
                   f"Equity is {equity}% against a {profile} target of {target}%",
                   {"equity_pct": equity, "target_pct": target})


def _cash(data, metrics):
    months = _months(data.flows)
    if months:
        month = max(months)
        income, spending = months[month]
        if spending > income:
            yield ("negative_cash_flow", "medium", "latest_month",
                   f"In {month} spending of {_round(spending)} exceeded income of {_round(income)}",
                   {"month": month, "income": _round(income), "spending": _round(spending)})
    cover = metrics["cash_months"]
    if cover is not None and cover < config.MIN_CASH_MONTHS:
        yield ("low_emergency_fund", "high", "cash",
               f"Cash covers {cover} months of spending", {"cash_months": cover})


def detect(data, metrics):
    spends = [f for f in data.flows if f.amount < 0]
    found = [*_unusual(spends), *_duplicates(data.flows), *_portfolio(data, metrics),
             *_cash(data, metrics)]
    for p in data.problems:
        where = p.section if p.index is None else f"{p.section} item {p.index + 1}"
        found.append(("data_quality", "medium", f"{p.section}:{p.index}", f"{where}: {p.reason}",
                      {"section": p.section, "index": p.index, "reason": p.reason}))
    found.sort(key=lambda item: SEVERITY_ORDER.index(item[1]))
    return [Finding(f"F{number}", code, severity, f"{code}:{key}", message, evidence)
            for number, (code, severity, key, message, evidence) in enumerate(found, start=1)]
