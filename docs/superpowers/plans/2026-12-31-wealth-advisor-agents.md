# Wealth Advisor Agents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A command-line multi-agent system that reads client financial data, adds market context, finds anomalies and writes structured advice.

**Architecture:** An orchestrator runs three agents (Data Fetcher, Analyzer, Advisor) over one `RunContext` per client. Agents reach files, APIs and the AI model only through a `ToolRegistry`. Rules produce every number; the AI model only words the advice.

**Tech Stack:** Python 3.12 standard library only; Groq `openai/gpt-oss-120b`; Frankfurter and World Bank APIs.

**Spec:** `docs/superpowers/specs/2026-12-31-wealth-advisor-agents-design.md`

## Global Constraints

- No third-party dependencies. Nothing to `pip install`.
- Money and rates are `Decimal`; JSON is loaded with `parse_float=Decimal`.
- Agents never import `wealth_advisor.tools.client_data`, `.market`, `.llm` or `.http`; they call `tools.call(name, **kwargs)`.
- Tool names: `client_data`, `fx_rates`, `inflation`, `llm`.
- HTTP: 5 s timeout for market data, 20 s for the AI; 2 retries with 0.5 s and 1 s backoff; `User-Agent: wealth-advisor/1.0`.
- `GROQ_API_KEY` comes from the environment or `.env`; it is never logged, printed or committed. Never read `.env` while building.
- Logs hold no client names or amounts.
- Text from a client record (names, descriptions, asset names, categories) is never sent to the AI model.
- Thresholds live only in `wealth_advisor/config.py`.
- Tests use `unittest` and never touch the network: `python -m unittest discover -v`.
- Commits have no co-author line. Each task is built on its own branch and merged into `main` with `git merge --no-ff`; never commit to `main` directly. Do not push without the user's yes.

## Review Focus

1. A `.env` saved by Notepad or PowerShell (BOM, UTF-16, quoted value): the key is still read. (Task 5)
2. A client with no holdings or no transactions: a normal report, no division by zero. (Task 4)
3. A client id such as `../x`: refused, nothing read or written outside the project folders. (Task 1)
4. A run where data was excluded: no "resolved" findings and no value change are claimed. (Task 6)
5. `NaN`, `Infinity`, negative prices or future-dated transactions: excluded and reported. (Task 1)

## Files

```
wealth_advisor/  __init__ __main__ models config log analysis memory report orchestrator
  tools/         __init__ registry http client_data market llm
  agents/        __init__ base data_fetcher analyzer advisor
data/clients/    C001.json .. C004.json
data/snapshots/  fx_rates.json inflation.json
tests/           __init__ helpers test_client_data test_tools test_data_fetcher
                 test_analysis test_advisor test_memory_report test_orchestrator
```

Runtime output (git-ignored): `reports/`, `logs/`, `history.db`.

---

### Task 1: Models and client loading

**Files:** Create `wealth_advisor/{__init__,models}.py`, `wealth_advisor/tools/{__init__,client_data}.py`, `data/clients/C00{1..4}.json`, `tests/{__init__,helpers,test_client_data}.py`

**Produces** (in `models.py`; dataclasses):
- `Holding(asset, asset_class, quantity, cost, price, currency)`; `cost` and `price` are per unit.
- `Transaction(date, amount, currency, category, description)`
- `Client(id, name, as_of, base_currency, country: str|None, risk_profile: str|None, holdings: list, transactions: list)`
- `Problem(section: str, index: int|None, reason: str)`; `reason` is fixed text, never a raw value.
- `Finding(id, code, severity, key, message, evidence: dict)`; `evidence` holds no free text.
- `Recommendation(action, rationale, priority, finding_ids: list[str])`
- `class InvalidClient(Exception)`
- `parse_client(raw: object) -> tuple[Client, list[Problem]]`
- In `client_data.py`: `load_client(client_dir: Path, client_id: str) -> tuple[Client, list[Problem]]`
- In `tests/helpers.py`: `raw_client(**overrides) -> dict`, a valid record: id `T1`, INR, `IND`, `balanced`, `as_of` `2026-12-31`, one cash and one equity holding, no transactions. `holding(**overrides) -> dict` and `txn(date, amount, category="food", description="x") -> dict` in the same file.

Record keys match the dataclass field names; `class` is the JSON key for `asset_class`.

- [ ] **Step 1: Write failing tests**

```python
def test_valid_record_parses(self):
    client, problems = parse_client(raw_client())
    self.assertEqual(problems, [])
    self.assertIsInstance(client.holdings[0].price, Decimal)

def test_bad_items_are_excluded_and_reported(self):
    raw = raw_client(holdings=[holding(price=None), holding(price=-1), holding(price="NaN"), holding()],
                     transactions=[txn("2027-01-01", -5), txn("not-a-date", -5), txn("2026-12-01", float("inf"))])
    client, problems = parse_client(raw)
    self.assertEqual((len(client.holdings), len(client.transactions), len(problems)), (1, 0, 6))

def test_unknown_profile_is_not_guessed(self):
    client, problems = parse_client(raw_client(risk_profile="yolo"))
    self.assertIsNone(client.risk_profile)
    self.assertEqual(problems[0].section, "risk_profile")

def test_missing_required_fields_reject_the_record(self):
    for field in ("id", "as_of", "base_currency"):
        with self.assertRaises(InvalidClient):
            parse_client({k: v for k, v in raw_client().items() if k != field})

def test_unsafe_or_mismatched_ids_and_corrupt_files_are_refused(self):
    # temp dir holds T1.json (valid), BAD.json ("{"), T2.json (whose id says T1)
    for client_id in ("../T1", "a/b", "", "BAD", "T2", "MISSING"):
        with self.assertRaises(InvalidClient):
            load_client(self.dir, client_id)
```

- [ ] **Step 2: Run** `python -m unittest discover -v`; expect import errors.
- [ ] **Step 3: Implement.** Ids match `[A-Za-z0-9_-]+`; currencies and country match `[A-Z]{3}`; classes are `equity|debt|cash|other`; profiles `conservative|balanced|aggressive`. Booleans are not numbers. Strip control characters and newlines from text and cap it at 200 characters. `load_client` reads `utf-8-sig` and turns missing file, decode and JSON errors into `InvalidClient`.
- [ ] **Step 4: Write the four client files.** C001 healthy (IND, INR, balanced, 6 months of transactions, no finding expected). C002 anomalies (IND, INR, conservative: one equity holding over 25%, one USD holding, one holding down over 20%, a duplicate payment, one spend far above the rest, cash under 3 months, latest month spending above income). C003 messy (USA, USD: missing price, bad date, a holding in currency `XXX`). C004 truncated JSON.
- [ ] **Step 5: Run tests** (pass), **commit** `feat: load and validate client records`.

---

### Task 2: Tool registry, logging and market data

**Files:** Create `wealth_advisor/log.py`, `wealth_advisor/tools/{registry,http,market}.py`, `data/snapshots/{fx_rates,inflation}.json`, `tests/test_tools.py`

**Produces:**
- `log.get_logger(log_dir: Path, run_id: str) -> logging.Logger`; `log.log_event(logger, level: str, component: str, event: str, client_id: str|None = None, reason: str = "", duration_ms: int|None = None)`. Console gets a readable line, `log_dir/<run_id>.jsonl` gets one JSON object per event with those fields plus `run_id` and time.
- `ToolResult(ok: bool, data: object = None, source: str = "local", error: str|None = None)`
- `ToolRegistry(logger)`: `register(name: str, fn: Callable[..., ToolResult])`, `call(name: str, **kwargs) -> ToolResult`
- `http.request_json(url, *, body: dict|None = None, headers: dict|None = None, timeout: float = 5.0, retries: int = 2, sleep=time.sleep, opener=urllib.request.urlopen) -> object`, raising `HttpError(message, status: int|None)`
- `market.make_fx_tool(snapshot: Path, offline: bool, fetch=request_json)` -> tool `(base: str)`; data `{"base", "date", "rates": {code: Decimal units per 1 base}}`
- `market.make_inflation_tool(snapshot: Path, offline: bool, fetch=request_json)` -> tool `(country: str)`; data `{"country", "year", "rate_pct": Decimal}`
- `source`: `live`; `fallback` when the live call failed; `snapshot` when `offline`.

- [ ] **Step 1: Write failing tests**

```python
def test_registry_turns_exceptions_and_unknown_names_into_results(self):
    reg.register("boom", lambda: 1 / 0)
    self.assertFalse(reg.call("boom").ok)
    self.assertFalse(reg.call("nope").ok)

def test_http_retries_server_errors_but_not_client_errors(self):
    # opener raising HTTPError 503 -> 3 calls, HttpError.status == 503
    # opener raising HTTPError 401 -> 1 call
    # opener raising URLError twice then returning b'{"a": 1}' -> {"a": 1}

def test_fx_falls_back_and_cross_rates_from_snapshot(self):
    result = make_fx_tool(SNAPSHOT, False, fetch=failing)(base="INR")
    self.assertEqual(result.source, "fallback")
    self.assertAlmostEqual(float(result.data["rates"]["USD"]), 1 / 93.68)

def test_bad_live_payload_uses_fallback(self):
    # fetch returns {} for fx, [{"message": "x"}] and [{}, [{"value": None}]] for inflation
    # each gives source == "fallback"

def test_offline_never_fetches_and_unknown_keys_fail(self):
    self.assertEqual(make_fx_tool(SNAPSHOT, True, fetch=must_not_run)(base="INR").source, "snapshot")
    self.assertFalse(make_fx_tool(SNAPSHOT, True)(base="ZZZ").ok)
    self.assertFalse(make_inflation_tool(SNAPSHOT2, True)(country="ZZZ").ok)
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement.** Retry on `URLError`, `TimeoutError`, 429 and 5xx only. Error messages never include headers. URLs: `https://api.frankfurter.app/latest?from={base}` and `https://api.worldbank.org/v2/country/{country}/indicator/FP.CPI.TOTL.ZG?format=json&mrnev=1`. A payload without positive numeric rates or value counts as a failure.
- [ ] **Step 4: Write snapshots** (fetched 2026-12-31): USD base dated `2026-12-30`: INR 93.68, EUR 0.94366, GBP 0.78747. Inflation: IND 2025 2.3988, USA 2024 2.9495, GBR 2025 3.8831.
- [ ] **Step 5: Run tests** (pass), **commit** `feat: add tool registry, logging and market data tools`.

---

### Task 3: Agent base and Data Fetcher

**Files:** Create `wealth_advisor/agents/{__init__,base,data_fetcher}.py`, `tests/test_data_fetcher.py`

**Produces** (`base.py`):
- `AgentResult(status: str, output: object = None, warnings: list[str])`; status `ok|degraded|failed`
- `RunContext(run_id, client_id, tools, logger, use_llm: bool = True, data: PreparedData|None = None, analysis: Analysis|None = None, advice: Advice|None = None, warnings: list[str])`
- `Position(asset, asset_class, value, cost)`, both in base currency; `Flow(date, amount, category, description)`
- `PreparedData(client: Client, positions, flows, problems: list[Problem], inflation: dict|None, sources: dict[str, str])`
- `Analysis(metrics: dict, findings: list[Finding])`; `Advice(recommendations, source: "ai"|"template")`
- Every agent has `name: str` and `run(ctx: RunContext) -> AgentResult`.

- [ ] **Step 1: Write failing tests** with a registry of fake tools.

```python
def test_converts_to_base_currency(self):
    # USD holding qty 2, price 10; rates from INR {"USD": Decimal("0.01")}
    self.assertEqual(result.output.positions[0].value, Decimal("2000"))

def test_unconvertible_items_are_excluded_and_degrade(self):
    # one holding in XXX
    self.assertEqual((result.status, len(result.output.positions)), ("degraded", 0))
    self.assertEqual(result.output.problems[0].section, "holdings")

def test_missing_record_fails(self):
    self.assertEqual(result.status, "failed")

def test_live_failure_degrades_but_offline_does_not(self):
    # fx source "fallback" -> "degraded"; source "snapshot" -> "ok"

def test_missing_inflation_is_a_warning_not_a_guess(self):
    self.assertIsNone(result.output.inflation)
    self.assertEqual(result.status, "degraded")
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement** `DataFetcherAgent`. `client_data` result data is `(Client, list[Problem])`. Base value = amount / `rates[currency]`; base currency needs no rate. Call `fx_rates` only if some item is foreign.
- [ ] **Step 4: Run tests** (pass), **commit** `feat: add data fetcher agent`.

---

### Task 4: Metrics, anomaly rules and Analyzer

**Files:** Create `wealth_advisor/{config,analysis}.py`, `wealth_advisor/agents/analyzer.py`, `tests/test_analysis.py`

**Produces:**
- `analysis.compute_metrics(data: PreparedData) -> dict` with keys `portfolio_value`, `allocation_pct` (class -> percent), `unrealised_gain`, `avg_monthly_income`, `avg_monthly_spending`, `savings_rate_pct`, `cash_months`, `cash_inflation_erosion`, `partial: bool`, `not_checked: list[str]`. Unavailable values are `None`; Decimals are rounded to 2 places.
- `analysis.detect(data: PreparedData, metrics: dict) -> list[Finding]`, sorted high to low, ids `F1..`.
- `AnalyzerAgent`; output `Analysis`.
- `config`: `OUTLIER_Z = 3.5`, `OUTLIER_MEDIAN_MULTIPLE = 3`, `MIN_COMPARABLE = 5`, `RECURRING_TOLERANCE = 0.10`, `CONCENTRATION_PCT = 25`, `DRIFT_POINTS = 10`, `EQUITY_TARGET_PCT = {"conservative": 30, "balanced": 60, "aggressive": 80}`, `MIN_CASH_MONTHS = 3`, `LOSS_PCT = 20`.

| code | severity | rule | evidence keys |
|---|---|---|---|
| `unusual_transaction` | high | spending above the median of the client's other spending with 0.6745*(x-median)/MAD > 3.5, or x > 3*median when MAD is 0; needs 5 others, else listed in `not_checked`; skipped if the same category has an amount within 10% in another month (recurring) | `date`, `amount`, `typical` |
| `duplicate_transaction` | high | same date, amount, description; one finding per group | `date`, `amount`, `count` |
| `low_emergency_fund` | high | `cash_months` < 3 | `cash_months` |
| `concentration` | medium | one non-cash holding over 25% of portfolio | `asset_class`, `share_pct` |
| `allocation_drift` | medium | equity share over 10 points from target | `equity_pct`, `target_pct` |
| `negative_cash_flow` | medium | latest month with transactions spends more than it earns | `month`, `income`, `spending` |
| `large_loss` | medium | value below 80% of cost (cost > 0) | `asset_class`, `loss_pct` |
| `data_quality` | medium | one per `Problem` | `section`, `index`, `reason` |

`key` is `code:` plus what identifies it across runs (date and amount, asset name, month, or section and index).

- [ ] **Step 1: Write failing tests.** One positive and one negative case per row, built from `Position`/`Flow` lists, plus:

```python
def test_recurring_rent_is_not_unusual(self):
    # monthly rent 30000 in 3 months plus 8 food spends near 1000
    self.assertNotIn("unusual_transaction", codes)

def test_one_off_large_spend_is_flagged(self):
    # the same data plus one spend of 500000
    self.assertEqual([f.evidence["amount"] for f in unusual], [Decimal("500000.00")])

def test_empty_client_has_metrics_and_no_crash(self):
    self.assertEqual(metrics["portfolio_value"], 0)
    self.assertIsNone(metrics["cash_months"])
    self.assertEqual(detect(empty, metrics), [])

def test_sample_clients(self):
    # load C001 and C002 with offline tools
    self.assertEqual(codes_c001, set())
    self.assertTrue({"unusual_transaction", "duplicate_transaction", "concentration",
                     "low_emergency_fund", "large_loss", "negative_cash_flow"} <= codes_c002)
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement** with `statistics.median`. The agent returns `degraded` when `metrics["partial"]`.
- [ ] **Step 4: Run tests** (pass), **commit** `feat: add metrics, anomaly rules and analyzer agent`.

---

### Task 5: AI tool and Advisor

**Files:** Create `wealth_advisor/tools/llm.py`, `wealth_advisor/agents/advisor.py`, `tests/test_advisor.py`

**Produces:**
- `llm.MODEL = "openai/gpt-oss-120b"`
- `llm.load_api_key(env: Mapping, env_file: Path) -> str|None`
- `llm.make_llm_tool(api_key: str|None, post=request_json)` -> tool `(system: str, user: str, schema: dict)`; data is the parsed JSON object, `source="live"`
- `advisor.validate_advice(obj: object, findings: list[Finding], facts: str) -> list[Recommendation]`, raising `ValueError`
- `advisor.template_advice(findings: list[Finding]) -> list[Recommendation]`: one per code, fixed wording, priority = severity; no findings gives one `"No action needed"` of priority `low`.
- `AdvisorAgent`; output `Advice`. It calls `llm` only if `ctx.use_llm` and there are findings.

Request: POST `https://api.groq.com/openai/v1/chat/completions`, header `Authorization: Bearer <key>`, body `model`, `messages`, `response_format: {"type": "json_schema", "json_schema": {"name": "advice", "strict": true, "schema": ...}}`, timeout 20. Schema: object with `recommendations`, an array of `{action, rationale, priority: enum high|medium|low, finding_ids: string[]}`; every property required, `additionalProperties: false`.

`facts` is `json.dumps` of `{risk_profile, base_currency, metrics, thresholds, findings: [{id, code, severity, evidence}]}`.

Validation: non-empty list; non-empty strings; priority in the enum; `finding_ids` non-empty and all known; every number in `action` and `rationale` (commas removed) equals some number in `facts` rounded to the same decimals. Findings the model did not cite get their template recommendation appended, with a warning.

- [ ] **Step 1: Write failing tests**

```python
def test_valid_ai_advice_is_used(self):
    self.assertEqual((result.status, result.output.source), ("ok", "ai"))

def test_invented_number_or_finding_falls_back(self):
    for bad in (rec(rationale="Move 999999 now"), rec(finding_ids=["F99"]), {"recommendations": []}, "text"):
        self.assertEqual((result.status, result.output.source), ("degraded", "template"))

def test_uncited_finding_gets_template_line(self):
    self.assertEqual({i for r in result.output.recommendations for i in r.finding_ids}, {"F1", "F2"})

def test_no_findings_or_no_llm_never_calls_the_model(self):
    self.assertEqual((result.status, fake.calls), ("ok", 0))

def test_record_text_is_not_sent(self):
    # finding message contains "SECRET-PAYEE"
    self.assertNotIn("SECRET-PAYEE", fake.last_user_prompt)

def test_key_loading(self):
    # env wins; .env read as utf-8-sig and as utf-16; quotes stripped; empty or missing file -> None

def test_llm_tool_failures(self):
    # no key -> ok False without calling post; finish_reason "length" -> ok False;
    # content "not json" -> raises or ok False; key absent from the error text
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement.** The system prompt says: word advice for a human advisor, cite finding ids, cover every finding, write no number that is not in the input, do not promise returns.
- [ ] **Step 4: Run tests** (pass), **commit** `feat: add groq tool and advisor agent with guardrails`.

---

### Task 6: Long-term memory and reports

**Files:** Create `wealth_advisor/{memory,report}.py`, `tests/test_memory_report.py`

**Produces:**
- `memory.History(path: Path)`: `latest(client_id) -> dict|None`, `save(client_id, run: dict)`; `run` has `run_at`, `as_of`, `base_currency`, `portfolio_value: str`, `finding_keys: list[str]`, `partial: bool`
- `memory.compare(previous: dict|None, current: dict) -> dict`: `{"previous_run_at", "new", "recurring", "resolved", "value_change"}`
- `report.build_report(ctx: RunContext, status: str, history: dict|None) -> dict` with `client_id`, `client_name`, `status`, `as_of`, `base_currency`, `metrics`, `findings`, `recommendations`, `advice_source`, `data_sources`, `warnings`, `history`, `needs_human_review: True`
- `report.write_report(report: dict, out_dir: Path) -> tuple[Path, Path]` (`<client_id>.json`, `<client_id>.md`)

- [ ] **Step 1: Write failing tests**

```python
def test_history_round_trip_and_comparison(self):
    self.assertEqual((delta["new"], delta["recurring"], delta["resolved"], delta["value_change"]),
                     (["c"], ["b"], ["a"], "50.00"))

def test_partial_data_claims_nothing_resolved(self):
    # current partial=True
    self.assertEqual((delta["resolved"], delta["value_change"]), ([], None))

def test_currency_change_gives_no_value_change(self):
    self.assertIsNone(delta["value_change"])

def test_corrupt_database_raises_and_is_not_deleted(self):
    path.write_bytes(b"not a database" * 100)
    with self.assertRaises(sqlite3.Error):
        History(path).latest("T1")
    self.assertTrue(path.exists())

def test_report_is_json_and_markdown(self):
    self.assertTrue(json.loads(json_path.read_text("utf-8"))["needs_human_review"])
    self.assertIn("Recommendations", md_path.read_text("utf-8"))

def test_failed_report_without_data(self):
    self.assertEqual(build_report(empty_ctx, "failed", None)["findings"], [])
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement** with `sqlite3`, closing the connection after each call. Reports use `json.dumps(default=str)` and utf-8; Markdown escapes `|`.
- [ ] **Step 4: Run tests** (pass), **commit** `feat: add run history and report output`.

---

### Task 7: Orchestrator and command line

**Files:** Create `wealth_advisor/{orchestrator,__main__}.py`, `tests/test_orchestrator.py`

**Produces:**
- `Orchestrator(tools, logger, history: History|None, agents: dict|None = None)`: `run(client_id: str, run_id: str, no_llm: bool = False) -> dict` (the report). `agents` keys: `fetch`, `analyze`, `advise`.
- `__main__.main(argv: list[str]|None = None, root: Path = PROJECT_ROOT) -> int`: `(--client ID | --all) [--offline] [--no-llm]`; exit 1 if any report is `failed` or there are no clients.

Flow: fetch (stop if failed) -> analyze -> set `use_llm` (false with a logged reason when `no_llm` or no findings) -> advise -> compare and save history (not for failed runs) -> build report. Status is the worst of the agent statuses. Any exception from an agent is logged with type and traceback frames, without the message, and gives a `failed` report. History errors add a warning and leave status alone.

- [ ] **Step 1: Write failing tests**, one per row of the spec's orchestrator table:

```python
def test_missing_record_fails_and_later_clients_still_run(self)
def test_bad_fields_degrade(self)
def test_analyzer_crash_fails_without_advice(self)
def test_no_findings_skips_ai(self)
def test_ai_failure_gives_template_and_degraded(self)
def test_no_llm_is_not_degraded(self)
def test_broken_history_adds_warning(self)
def test_logs_hold_no_names_or_amounts(self)

def test_cli_all_offline(self):
    code = main(["--all", "--offline", "--no-llm"], root=self.tmp)  # tmp has a copy of data/
    self.assertEqual(code, 1)  # C004 fails
    self.assertEqual({r["client_id"]: r["status"] for r in reports},
                     {"C001": "ok", "C002": "ok", "C003": "degraded", "C004": "failed"})
```

- [ ] **Step 2: Run tests**; expect import errors.
- [ ] **Step 3: Implement.** `main` wires tools into the registry, gives the llm tool `load_api_key(os.environ, root / ".env")`, builds one `run_id`, catches `OSError` on report writing per client and prints one summary line per client.
- [ ] **Step 4: Run tests** (pass), then `python -m wealth_advisor --all` and read the output and reports.
- [ ] **Step 5: Commit** `feat: add orchestrator and command line`.

---

### Task 8: README, sample report and live check

**Files:** Create `README.md`, `docs/sample-report.md`

- [ ] **Step 1: Live check.** If a key is set, run `python -m wealth_advisor --client C002` and confirm `advice_source` is `ai`. If Groq refuses the model or the shape, fix it and add a test. If no key, say so in the README and the final report.
- [ ] **Step 2: Write `README.md`** with: what it does, architecture diagram, agent interactions and flow, key decisions and trade-offs, assumptions and known limits (numbers written as words pass the AI check; cost basis uses today's rate; thresholds are illustrative), how to run and test.
- [ ] **Step 3: Copy the C002 report** to `docs/sample-report.md`.
- [ ] **Step 4: Verify** `python -m unittest discover -v` and `python -m wealth_advisor --all --offline --no-llm`; check `git status` shows no `.env`, logs or reports.
- [ ] **Step 5: Commit** `docs: add readme and sample report`.
