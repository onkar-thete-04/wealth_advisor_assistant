"""Turns prepared data into metrics and findings."""
from wealth_advisor.agents.base import AgentResult, Analysis
from wealth_advisor.analysis import compute_metrics, detect


class AnalyzerAgent:
    name = "analyzer"

    def run(self, ctx):
        metrics = compute_metrics(ctx.data)
        analysis = Analysis(metrics, detect(ctx.data, metrics))
        return AgentResult("degraded" if metrics["partial"] else "ok", analysis)
