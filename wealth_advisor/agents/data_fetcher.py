"""Loads a client record, adds market context and converts everything to one currency."""
from wealth_advisor.agents.base import AgentResult, Flow, Position, PreparedData
from wealth_advisor.models import Problem


class DataFetcherAgent:
    name = "data_fetcher"

    def run(self, ctx):
        loaded = ctx.tools.call("client_data", client_id=ctx.client_id)
        if not loaded.ok:
            return AgentResult("failed", warnings=[f"client record: {loaded.error}"])
        client, problems = loaded.data
        problems, warnings, sources = list(problems), [], {"client_data": loaded.source}
        degraded = False

        def context_data(name, label, **kwargs):
            nonlocal degraded
            result = ctx.tools.call(name, **kwargs)
            sources[name] = result.source
            if not result.ok:
                degraded = True
                warnings.append(f"{label} unavailable: {result.error}")
                return None
            if stamp := result.data.get("date") or result.data.get("year"):
                sources[name] = f"{result.source} ({stamp})"  # the report shows how old it is
            if result.source == "fallback":
                degraded = True
                warnings.append(f"{label}: live source unavailable, used the saved snapshot")
            return result.data

        rates = {}
        items = [*client.holdings, *client.transactions]
        if any(item.currency != client.base_currency for item in items):
            fx = context_data("fx_rates", "exchange rates", base=client.base_currency)
            rates = fx["rates"] if fx else {}

        def rate_for(section, item):
            rate = 1 if item.currency == client.base_currency else rates.get(item.currency)
            if rate is None:
                problems.append(Problem(section, item.row, "no exchange rate for its currency"))
            return rate

        positions, flows = [], []
        for h in client.holdings:
            if rate := rate_for("holdings", h):
                positions.append(Position(h.asset, h.asset_class, h.quantity * h.price / rate,
                                          h.quantity * h.cost / rate, h.diversified))
        for t in client.transactions:
            if rate := rate_for("transactions", t):
                flows.append(Flow(t.date, t.amount / rate, t.category, t.description,
                                  f"{t.amount} {t.currency}"))

        inflation = None
        if client.country:
            inflation = context_data("inflation", "inflation", country=client.country)

        if problems:
            warnings.append(f"{len(problems)} item(s) in the record were excluded or unusable")
        data = PreparedData(client, positions, flows, problems, inflation, sources)
        return AgentResult("degraded" if degraded or problems else "ok", data, warnings)
