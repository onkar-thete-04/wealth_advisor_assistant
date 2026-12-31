"""Words the findings as advice: by AI when it passes the checks, otherwise from templates."""
import json
import re

from wealth_advisor import config
from wealth_advisor.agents.base import Advice, AgentResult
from wealth_advisor.models import Recommendation

PRIORITIES = ("high", "medium", "low")
FINDING_ID = re.compile(r"\bF\d+\b")
# digits, or a spelled-out quantity; "one" is left out because it is ordinary English
FIGURE = re.compile(
    r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|"
    r"million|billion|lakh|crore)s?\b", re.IGNORECASE)

SYSTEM = (
    "You draft advice for a human wealth advisor who will review it. Use only the facts given. "
    "Cover every finding and cite its id in finding_ids. Write no numbers, amounts, percentages or dates, "
    "in digits or words: the report prints the correct figures beside your advice. "
    "Do not name products or promise returns. Keep each action and rationale to one or two sentences.")

_STRING = {"type": "string"}
_ITEM = {"action": _STRING, "rationale": _STRING,
         "priority": {"type": "string", "enum": list(PRIORITIES)},
         "finding_ids": {"type": "array", "items": _STRING}}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["recommendations"],
    "properties": {"recommendations": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": list(_ITEM), "properties": _ITEM}}}}

TEMPLATES = {
    "unusual_transaction": ("Confirm the unusual transaction with the client",
                            "A spend is far outside the client's normal pattern."),
    "duplicate_transaction": ("Check the repeated transaction",
                              "Identical transactions appear more than once on the same day."),
    "low_emergency_fund": ("Build up the emergency fund first",
                           "Cash covers less spending than the minimum buffer."),
    "concentration": ("Plan to reduce the largest positions",
                      "A single holding carries too much of the portfolio."),
    "allocation_drift": ("Rebalance towards the target allocation",
                         "Equity exposure no longer matches the risk profile."),
    "negative_cash_flow": ("Review the latest month's budget", "Spending exceeded income."),
    "large_loss": ("Review the loss-making holding", "A holding has fallen well below its cost."),
    "data_quality": ("Correct the client record before acting",
                     "Some data was missing or invalid and was left out of the analysis."),
}


# What each rule means, so the model does not have to guess from a code.
RULES = {
    "unusual_transaction": "one spend far larger than the client's other spending",
    "duplicate_transaction": "identical transactions on the same day",
    "low_emergency_fund": "cash covers fewer months of spending than the minimum",
    "concentration": "one single holding, not an asset class, is above the share limit of the portfolio",
    "allocation_drift": "the total equity share is away from the target for the risk profile",
    "negative_cash_flow": "spending in the latest month was higher than income",
    "large_loss": "one holding is well below what was paid for it",
    "data_quality": "part of the client record was missing or invalid and was left out",
}


def template_advice(findings, not_checked=()):
    if not findings:
        rationale = "No anomaly rule was triggered on the data checked."
        if not_checked:
            rationale += f" Not checked: {'; '.join(not_checked)}."
        return [Recommendation("No action needed", rationale, "low", [])]
    by_code = {}
    for finding in findings:
        by_code.setdefault(finding.code, []).append(finding)
    return [Recommendation(*TEMPLATES[code], group[0].severity, [f.id for f in group])
            for code, group in by_code.items()]


def validate_advice(obj, findings):
    """Raise ValueError unless every line cites real findings and states no figure of its own."""
    items = obj.get("recommendations") if isinstance(obj, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("no recommendations")
    severity = {f.id: f.severity for f in findings}
    recommendations = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("recommendation is not an object")
        action, rationale = item.get("action"), item.get("rationale")
        priority, ids = item.get("priority"), item.get("finding_ids")
        if not all(isinstance(t, str) and t.strip() for t in (action, rationale)):
            raise ValueError("empty action or rationale")
        if priority not in PRIORITIES:
            raise ValueError("unknown priority")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i in severity for i in ids):
            raise ValueError("cites a finding that does not exist")
        if FIGURE.search(FINDING_ID.sub(" ", f"{action} {rationale}")):
            raise ValueError("states a figure; only the report may do that")
        # the rules set the priority: the model must not be able to play a finding down
        priority = min((severity[i] for i in ids), key=PRIORITIES.index)
        recommendations.append(Recommendation(action, rationale, priority, ids))
    return recommendations


def _facts(ctx):
    client = ctx.data.client
    return json.dumps({  # derived values only: no names, ids or text from the record
        "risk_profile": client.risk_profile,
        "base_currency": client.base_currency,
        "metrics": ctx.analysis.metrics,
        "thresholds": {name.lower(): value for name, value in vars(config).items() if name.isupper()},
        "rules": {f.code: RULES[f.code] for f in ctx.analysis.findings},
        "findings": [{"id": f.id, "code": f.code, "severity": f.severity, "evidence": f.evidence}
                     for f in ctx.analysis.findings],
    }, default=str)


class AdvisorAgent:
    name = "advisor"

    def run(self, ctx):
        findings = ctx.analysis.findings

        def template(status, *warnings):
            advice = template_advice(findings, ctx.analysis.metrics.get("not_checked", []))
            return AgentResult(status, Advice(advice, "template"), list(warnings))

        if not findings or not ctx.use_llm:
            return template("ok")
        reply = ctx.tools.call("llm", system=SYSTEM, user=_facts(ctx), schema=SCHEMA)
        if not reply.ok:
            return template("degraded", f"AI unavailable ({reply.error}), used template advice")
        try:
            recommendations = validate_advice(reply.data, findings)
        except (ValueError, TypeError) as error:
            reason = str(error) if isinstance(error, ValueError) else type(error).__name__
            return template("degraded", f"AI advice rejected ({reason}), used template advice")
        cited = {i for r in recommendations for i in r.finding_ids}
        missed = [f for f in findings if f.id not in cited]
        warnings = []
        if missed:
            recommendations += template_advice(missed)
            warnings.append(f"AI skipped {len(missed)} finding(s); added template advice for them")
        recommendations.sort(key=lambda r: PRIORITIES.index(r.priority))
        return AgentResult("ok", Advice(recommendations, "ai"), warnings)
