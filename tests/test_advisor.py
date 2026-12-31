import tempfile
import unittest
from pathlib import Path

from tests.test_tools import QUIET
from wealth_advisor.agents.advisor import AdvisorAgent, template_advice
from wealth_advisor.agents.base import Analysis, PreparedData, RunContext
from wealth_advisor.models import Finding, parse_client
from wealth_advisor.tools.llm import load_api_key, make_llm_tool
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

from tests.helpers import raw_client

FINDINGS = [Finding("F1", "concentration", "medium", "k1", "SECRET-PAYEE holds 40%", {"share_pct": 40}),
            Finding("F2", "low_emergency_fund", "high", "k2", "m", {"cash_months": "1.50"})]


def rec(rationale="The holding is too large for the portfolio.", finding_ids=("F1", "F2"), priority="high"):
    return {"recommendations": [{"action": "Review the holding", "rationale": rationale,
                                 "priority": priority, "finding_ids": list(finding_ids)}]}


class FakeModel:
    def __init__(self, reply):
        self.reply, self.calls, self.last_user_prompt = reply, 0, ""

    def __call__(self, system, user, schema):
        self.calls, self.last_user_prompt = self.calls + 1, user
        if isinstance(self.reply, ToolResult):
            return self.reply
        return ToolResult(True, self.reply, "live")


def advise(reply, findings=FINDINGS, use_llm=True):
    fake = FakeModel(reply)
    tools = ToolRegistry(QUIET)
    tools.register("llm", fake)
    ctx = RunContext("r", "T1", tools, QUIET, use_llm=use_llm)
    ctx.data = PreparedData(parse_client(raw_client())[0], [], [], [], None, {})
    ctx.analysis = Analysis({"portfolio_value": 100}, list(findings))
    return AdvisorAgent().run(ctx), fake


class AdvisorTest(unittest.TestCase):
    def test_valid_ai_advice_is_used(self):
        result, _ = advise(rec())
        self.assertEqual((result.status, result.output.source), ("ok", "ai"))

    def test_the_model_may_not_write_figures(self):
        # even a correct figure is rejected: it could be attached to the wrong thing
        for text in ("The holding is 40% of the portfolio.", "Cash covers 1.50 months.", "Keep a three-month buffer.",
                     "About fifty percent is too much.", "Spending in December 2026 was high."):
            with self.subTest(text):
                result, _ = advise(rec(text))
                self.assertEqual((result.status, result.output.source), ("degraded", "template"))

    def test_finding_ids_and_the_word_one_are_not_figures(self):
        self.assertEqual(advise(rec("F1 is one large holding; see also F2."))[0].output.source, "ai")

    def test_invented_number_or_finding_falls_back(self):
        bad_replies = (rec("Move 999999 now"), rec("Move INR999999"), rec("Sell 41% of it"), rec(finding_ids=["F99"]),
                       rec(finding_ids=[]), rec(rationale=""), {"recommendations": []},
                       {"recommendations": [1]}, "text", ToolResult(False, error="HTTP 429"))
        for bad in bad_replies:
            with self.subTest(bad=str(bad)):
                result, _ = advise(bad)
                self.assertEqual((result.status, result.output.source), ("degraded", "template"))
                self.assertTrue(result.warnings)

    def test_priority_comes_from_the_rules_not_the_model(self):
        result, _ = advise(rec(priority="low"))
        self.assertEqual([r.priority for r in result.output.recommendations], ["high"])
        two = {"recommendations": rec(finding_ids=["F1"], priority="high")["recommendations"]
               + rec(finding_ids=["F2"], priority="low")["recommendations"]}
        result, _ = advise(two)
        self.assertEqual([(r.priority, r.finding_ids) for r in result.output.recommendations],
                         [("high", ["F2"]), ("medium", ["F1"])])

    def test_model_is_told_what_each_rule_means(self):
        _, fake = advise(rec())
        self.assertIn('"rules"', fake.last_user_prompt)
        self.assertIn("single holding", fake.last_user_prompt)

    def test_uncited_finding_gets_template_line(self):
        result, _ = advise(rec(finding_ids=["F1"]))
        cited = {i for r in result.output.recommendations for i in r.finding_ids}
        self.assertEqual((cited, result.output.source), ({"F1", "F2"}, "ai"))
        self.assertTrue(result.warnings)

    def test_no_findings_or_no_llm_never_calls_the_model(self):
        for findings, use_llm in (([], True), (FINDINGS, False)):
            result, fake = advise(rec(), findings=findings, use_llm=use_llm)
            self.assertEqual((result.status, result.output.source, fake.calls), ("ok", "template", 0))

    def test_record_text_is_not_sent(self):
        _, fake = advise(rec())
        self.assertNotIn("SECRET-PAYEE", fake.last_user_prompt)
        self.assertNotIn("Test Person", fake.last_user_prompt)

    def test_template_has_one_line_per_code(self):
        twice = [*FINDINGS, Finding("F3", "concentration", "medium", "k3", "m", {})]
        lines = template_advice(twice)
        self.assertEqual([r.finding_ids for r in lines], [["F1", "F3"], ["F2"]])
        self.assertEqual(template_advice([])[0].action, "No action needed")


class TemplateWordingTest(unittest.TestCase):
    def test_repeats_are_not_called_charges(self):
        line = template_advice([Finding("F1", "duplicate_transaction", "high", "k", "m", {})])[0]
        self.assertNotIn("charge", line.action.lower())

    def test_no_action_says_what_was_not_checked(self):
        line = template_advice([], ["emergency fund: no spending data"])[0]
        self.assertIn("Not checked: emergency fund: no spending data", line.rationale)
        self.assertNotIn("Not checked", template_advice([], [])[0].rationale)


class KeyTest(unittest.TestCase):
    def test_key_loading(self):
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / ".env"
            self.assertIsNone(load_api_key({}, env_file))
            for text, encoding in (("GROQ_API_KEY=abc\n", "utf-8-sig"), ('GROQ_API_KEY="abc"\r\n', "utf-16"),
                                   ("# note\nOTHER=1\nGROQ_API_KEY = 'abc'\n", "utf-8")):
                env_file.write_text(text, encoding=encoding)
                self.assertEqual(load_api_key({}, env_file), "abc", encoding)
            self.assertEqual(load_api_key({"GROQ_API_KEY": "env"}, env_file), "env")
            env_file.write_text("GROQ_API_KEY=\n", "utf-8")
            self.assertIsNone(load_api_key({}, env_file))
            env_file.write_bytes(b"\xff\x00\x81")
            self.assertIsNone(load_api_key({}, env_file))


class LlmToolTest(unittest.TestCase):
    def call(self, key, reply):
        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs))
            return reply

        registry = ToolRegistry(QUIET)
        registry.register("llm", make_llm_tool(key, post=post))
        return registry.call("llm", system="s", user="u", schema={}), calls

    def reply(self, content, finish="stop"):
        return {"choices": [{"finish_reason": finish, "message": {"content": content}}]}

    def test_sends_a_strict_schema_request_and_parses_it(self):
        result, calls = self.call("k3y", self.reply('{"a": 1}'))
        self.assertEqual((result.ok, result.data, result.source), (True, {"a": 1}, "live"))
        url, sent = calls[0]
        self.assertEqual(url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(sent["headers"]["Authorization"], "Bearer k3y")
        self.assertTrue(sent["body"]["response_format"]["json_schema"]["strict"])
        self.assertEqual((sent["body"]["model"], sent["timeout"]), ("openai/gpt-oss-120b", 20))

    def test_failures(self):
        no_key, calls = self.call(None, {})
        self.assertEqual((no_key.ok, calls), (False, []))
        for reply in (self.reply('{"a": 1}', "length"), self.reply("not json"), {}, self.reply(None)):
            result, _ = self.call("k3y", reply)
            self.assertFalse(result.ok)
            self.assertNotIn("k3y", result.error)

    def test_key_with_a_newline_is_not_echoed_in_the_error(self):
        registry = ToolRegistry(QUIET)
        registry.register("llm", make_llm_tool("sec\nret"))
        result = registry.call("llm", system="s", user="u", schema={})
        self.assertFalse(result.ok)
        self.assertNotIn("sec", result.error)
