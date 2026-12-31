"""Runs the agents for one client, decides the next step from the state and contains failures."""
import sqlite3
import time
import traceback
from datetime import datetime
from pathlib import Path

from wealth_advisor.agents.advisor import AdvisorAgent
from wealth_advisor.agents.analyzer import AnalyzerAgent
from wealth_advisor.agents.base import Agent, AgentResult, RunContext
from wealth_advisor.agents.data_fetcher import DataFetcherAgent
from wealth_advisor.log import log_event
from wealth_advisor.memory import compare
from wealth_advisor.report import build_report

STATUS_ORDER = ("ok", "degraded", "failed")
HISTORY_ERRORS = (sqlite3.Error, OSError, ArithmeticError, KeyError, TypeError, ValueError)


class Orchestrator:
    def __init__(self, tools, logger, history=None, agents=None):
        self.tools, self.logger, self.history = tools, logger, history
        self.agents: dict[str, Agent] = {"fetch": DataFetcherAgent(), "analyze": AnalyzerAgent(),
                                         "advise": AdvisorAgent(), **(agents or {})}

    def _log(self, ctx, level, event, reason="", duration_ms=None, component="orchestrator"):
        log_event(self.logger, level, component, event, ctx.client_id, reason, duration_ms)

    def _step(self, key, ctx, statuses):
        agent = self.agents[key]
        self._log(ctx, "info", "started", component=agent.name)
        started = time.perf_counter()
        try:
            result = agent.run(ctx)
        except Exception as error:  # one client's crash must not stop the run
            # Type and locations only: the message or a source line could quote client data.
            frames = " <- ".join(f"{Path(f.filename).name}:{f.lineno} in {f.name}"
                                 for f in reversed(traceback.extract_tb(error.__traceback__)))
            self._log(ctx, "error", "crashed", f"{type(error).__name__} at {frames}", component=agent.name)
            result = AgentResult("failed", warnings=[f"{agent.name} crashed ({type(error).__name__})"])
        for warning in result.warnings:
            self._log(ctx, "warning", "warning", warning, component=agent.name)
        self._log(ctx, "info" if result.status == "ok" else "warning", f"finished: {result.status}",
                  duration_ms=int((time.perf_counter() - started) * 1000), component=agent.name)
        ctx.warnings.extend(result.warnings)
        statuses.append(result.status)
        return result

    def _remember(self, ctx):
        if not self.history:
            return None
        current = {
            "run_at": datetime.now().isoformat(timespec="seconds"),
            "as_of": str(ctx.data.client.as_of),
            "base_currency": ctx.data.client.base_currency,
            "portfolio_value": str(ctx.analysis.metrics["portfolio_value"]),
            "finding_keys": [f.key for f in ctx.analysis.findings],
            "partial": ctx.analysis.metrics["partial"],
        }
        delta = None
        try:
            delta = compare(self.history.latest(ctx.client_id), current)
            self.history.save(ctx.client_id, current)
        except HISTORY_ERRORS as error:
            warning = f"history unavailable ({type(error).__name__})"
            ctx.warnings.append(warning)
            self._log(ctx, "warning", "history", warning)
        return delta

    def run(self, client_id, run_id, no_llm=False):
        ctx = RunContext(run_id, client_id, self.tools, self.logger)
        self.tools.client_id = client_id
        statuses = []

        def finish(history=None):
            status = max(statuses, key=STATUS_ORDER.index)
            self._log(ctx, "info", f"client done: {status}")
            return build_report(ctx, status, history)

        fetched = self._step("fetch", ctx, statuses)
        if fetched.status == "failed":
            self._log(ctx, "warning", "stopping", "no client data to analyse")
            return finish()
        ctx.data = fetched.output

        analysed = self._step("analyze", ctx, statuses)
        if analysed.status == "failed":
            self._log(ctx, "warning", "stopping", "no analysis to advise on")
            return finish()
        ctx.analysis = analysed.output

        if no_llm:
            ctx.use_llm, reason = False, "--no-llm was given"
        elif not ctx.analysis.findings:
            ctx.use_llm, reason = False, "no findings"
        else:
            reason = f"{len(ctx.analysis.findings)} finding(s) to word"
        self._log(ctx, "info", "use AI" if ctx.use_llm else "use template", reason)

        advised = self._step("advise", ctx, statuses)
        if advised.status == "failed":
            return finish()
        ctx.advice = advised.output
        return finish(self._remember(ctx))
