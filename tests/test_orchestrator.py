import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tests.test_tools import CPI, FX
from wealth_advisor.__main__ import main
from wealth_advisor.agents.advisor import AdvisorAgent
from wealth_advisor.agents.analyzer import AnalyzerAgent
from wealth_advisor.agents.base import Agent
from wealth_advisor.agents.data_fetcher import DataFetcherAgent
from wealth_advisor.log import close_logger, get_logger
from wealth_advisor.memory import History
from wealth_advisor.orchestrator import Orchestrator
from wealth_advisor.tools.client_data import load_client
from wealth_advisor.tools.market import make_fx_tool, make_inflation_tool
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

DATA = Path(__file__).resolve().parents[1] / "data"


class Crash:
    name = "analyzer"

    def run(self, ctx):
        raise RuntimeError("secret value 123456")


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.logger = get_logger(self.dir, "t", console=False)
        self.addCleanup(close_logger, self.logger)
        self.llm_calls = 0

    def orchestrator(self, history=None, agents=None):
        def llm(system, user, schema):
            self.llm_calls += 1
            return ToolResult(False, error="HTTP 429")

        tools = ToolRegistry(self.logger)
        tools.register("client_data", lambda client_id: ToolResult(True, load_client(DATA / "clients", client_id)))
        tools.register("fx_rates", make_fx_tool(FX, True))
        tools.register("inflation", make_inflation_tool(CPI, True))
        tools.register("llm", llm)
        return Orchestrator(tools, self.logger, history, agents)

    def logs(self):
        return (self.dir / "t.jsonl").read_text("utf-8")

    def test_missing_record_fails_and_later_clients_still_run(self):
        orchestrator = self.orchestrator()
        self.assertEqual(orchestrator.run("NOPE", "t")["status"], "failed")
        self.assertEqual(orchestrator.run("C001", "t")["status"], "ok")

    def test_bad_fields_degrade(self):
        report = self.orchestrator().run("C003", "t", no_llm=True)
        self.assertEqual(report["status"], "degraded")
        self.assertIn("data_quality", [f["code"] for f in report["findings"]])

    def test_analyzer_crash_fails_without_advice(self):
        report = self.orchestrator(agents={"analyze": Crash()}).run("C001", "t")
        self.assertEqual((report["status"], report["recommendations"]), ("failed", []))
        self.assertIn("RuntimeError", self.logs())
        self.assertIn("test_orchestrator.py", self.logs())
        self.assertNotIn("secret value", self.logs())

    def test_no_findings_skips_ai(self):
        report = self.orchestrator().run("C001", "t")
        self.assertEqual((report["status"], report["advice_source"], self.llm_calls), ("ok", "template", 0))
        self.assertIn("no findings", self.logs())

    def test_ai_failure_gives_template_and_degraded(self):
        report = self.orchestrator().run("C002", "t")
        self.assertEqual((report["status"], report["advice_source"], self.llm_calls), ("degraded", "template", 1))

    def test_every_agent_follows_the_contract(self):
        for agent in (DataFetcherAgent(), AnalyzerAgent(), AdvisorAgent(), Crash()):
            self.assertIsInstance(agent, Agent)

    def test_tool_log_lines_name_the_client(self):
        self.orchestrator().run("C002", "t")
        lines = [json.loads(line) for line in self.logs().splitlines()]
        tools = [line for line in lines if line["component"].startswith("tool:")]
        self.assertTrue(tools)
        self.assertEqual({line["client_id"] for line in tools}, {"C002"})

    def test_no_llm_is_not_degraded(self):
        report = self.orchestrator().run("C002", "t", no_llm=True)
        self.assertEqual((report["status"], self.llm_calls), ("ok", 0))

    def test_second_run_is_compared_with_the_first(self):
        orchestrator = self.orchestrator(History(self.dir / "h.db"))
        first = orchestrator.run("C002", "t", no_llm=True)["history"]
        second = orchestrator.run("C002", "t", no_llm=True)["history"]
        self.assertTrue(first["new"])
        self.assertEqual((second["new"], second["value_change"]), ([], "0.00"))

    def test_broken_history_adds_warning(self):
        (self.dir / "h.db").write_bytes(b"not a database" * 100)
        report = self.orchestrator(History(self.dir / "h.db")).run("C001", "t")
        self.assertEqual((report["status"], report["history"]), ("ok", None))
        self.assertIn("history", " ".join(report["warnings"]))

    def test_logs_hold_no_names_or_amounts(self):
        self.orchestrator().run("C002", "t")
        for secret in ("Vikram", "450000", "unrecognised", "technology"):
            self.assertNotIn(secret, self.logs())


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        shutil.copytree(DATA, self.root / "data")

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = main([*args, "--offline", "--no-llm"], root=self.root)
        return code, out.getvalue()

    def test_all_clients(self):
        code, out = self.run_cli("--all")
        self.assertEqual(code, 1)  # C004 is corrupted
        reports = [json.loads(p.read_text("utf-8")) for p in (self.root / "reports").glob("*.json")]
        self.assertEqual({r["client_id"]: r["status"] for r in reports},
                         {"C001": "ok", "C002": "ok", "C003": "degraded", "C004": "failed"})
        self.assertIn("C002: ok", out)

    def test_path_like_client_id_writes_nothing_outside(self):
        code, _ = self.run_cli("--client", "../../escape")
        self.assertEqual(code, 1)
        self.assertEqual(list(self.root.parent.rglob("escape*")), [])

    def test_empty_client_id_does_not_mean_all(self):
        code, out = self.run_cli("--client", "")
        self.assertEqual(code, 1)
        self.assertNotIn("C001", out)

    def test_wrong_case_id_leaves_the_good_report_alone(self):
        self.assertEqual(self.run_cli("--client", "C001")[0], 0)
        report = self.root / "reports" / "C001.json"
        before = report.read_text("utf-8")
        self.assertEqual(self.run_cli("--client", "c001")[0], 1)
        self.assertEqual(report.read_text("utf-8"), before)

    def test_no_clients(self):
        shutil.rmtree(self.root / "data" / "clients")
        self.assertEqual(self.run_cli("--all")[0], 1)
