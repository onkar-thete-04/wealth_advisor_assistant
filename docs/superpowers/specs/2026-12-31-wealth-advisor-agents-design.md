# Wealth Advisor Assistant: design

Date: 2026-12-31. Status: approved.

## Intent

A small multi-agent system that reads client financial data, adds context from
public APIs, finds anomalies and produces structured advice for a human advisor.
It is a technical assessment for an AI Engineer role,
judged on architecture clarity, agent modularity, code quality, edge cases and
reasoned trade-offs.

## Goals

- Orchestrator plus three agents: Data Fetcher, Analyzer, Advisor.
- Agents reach the outside world only through a tool interface.
- Every failure ends in a clearly labelled result, never a crash or a guess.
- Logs that explain what ran, what was decided and why.
- Short-term and long-term memory.
- Runs for a reviewer with no API key.

## Non-goals

Real client data, trade execution, web UI, agent framework, vector database,
parallel execution, live stock prices.

## Failure even if it "works"

- The AI model invents a figure that reaches the report.
- One bad record stops the other clients.
- A report built on partial or fallback data does not say so.

## Approaches

| Approach | Trade-off | Verdict |
|---|---|---|
| Rules only | Simple and repeatable, shows no AI engineering | Rejected |
| **Hybrid: rules for numbers, AI for advice text** | Slightly more code, live AI needs a key | **Chosen** |
| AI-led orchestrator | Most agentic, routing varies between runs, needs a key, harder to test | Rejected |

No agent framework: it would hide the architecture being assessed.

| AI provider | Trade-off | Verdict |
|---|---|---|
| Claude API | Paid | Rejected on cost |
| Gemini free tier | Free-tier content is used to improve Google products | Not chosen |
| Local model (Ollama) | Free and private, but the reviewer must install it and a model | Rejected |
| **Groq free tier** | Small daily limits that change | **Chosen** |

## Architecture

```
CLI -> Orchestrator
         |-- Data Fetcher --> tools: client_data, fx_rates, inflation
         |-- Analyzer     --> pure functions: metrics, anomaly rules
         |-- Advisor      --> tool: llm  (template fallback)
         |
         shared: RunContext (short-term) | SQLite history (long-term) | logs
                                  -> report.json + report.md
```

Python 3.12, standard library only (HTTP, SQLite, logging, `Decimal`, tests),
so there is nothing to install.

## Agents

Each agent takes the RunContext and returns `AgentResult(status, output,
warnings)`, where status is `ok`, `degraded` or `failed`. Agents never call
each other and never import a concrete tool.

- **Data Fetcher:** loads and validates the client record, fetches exchange
  rates and inflation, converts to the client's base currency.
- **Analyzer:** computes metrics and runs the anomaly rules. No network, no AI.
- **Advisor:** turns findings into prioritised recommendations.

## Orchestrator

Runs one client at a time and chooses the next step from the state, logging the
reason each time.

| State | Decision |
|---|---|
| Record missing or unreadable | Report `failed`, go to next client |
| Some fields bad | Continue, mark `degraded`, list what was excluded |
| Analyzer raises | Report `failed`, no advice |
| No findings | Template "no action needed", skip the AI call |
| AI unavailable, times out, refuses or returns invalid output | Template advice, mark `degraded` |
| `--no-llm` | Template advice by request, not counted as degraded |
| History store unreadable | Continue without history, add a warning |

Any unexpected exception from an agent is caught, logged with its traceback and
turned into a `failed` result for that client only.

## Tools

Agents call `tools.call(name, **args)` on a registry and receive
`ToolResult(ok, data, source, error)`. The registry is the single place for
logging, timing and turning exceptions into results. Each HTTP tool owns a
timeout (5 seconds for market data, 20 for the AI), two retries with backoff and a local snapshot fallback.
`source` is `live` or `fallback` and appears in the report.

| Tool | Backing | Fallback |
|---|---|---|
| `client_data` | JSON files | none: a missing record fails that client |
| `fx_rates` | api.frankfurter.app, no key | dated snapshot file |
| `inflation` | World Bank CPI, no key | dated snapshot file |
| `llm` | Groq free tier, `openai/gpt-oss-120b`, strict JSON schema | Advisor's template |

`--offline` forces the snapshots, so tests and demos need no network.

## Data

Client record: id, name, as-of date, base currency, country (ISO3), risk
profile, holdings (asset, class of `equity`, `debt`, `cash` or `other`,
quantity, cost, current price, currency, optional `diversified` flag) and transactions (date, amount,
currency, category, description). Positive amounts are income, negative are
spending. Prices come from the record, as they would from a custodian
statement. A holding whose rate is unavailable live and in the snapshot is
excluded like any other bad data.

Four synthetic clients: healthy, anomaly-heavy, messy (missing price, bad date,
unknown currency) and a corrupted file.

Bad data is excluded and reported as a `data_quality` finding, never filled in.
Totals that exclude something are labelled partial.

## Analysis

Metrics: portfolio value, allocation by class, unrealised gain or loss, monthly
income, spending and savings rate, months of cash cover (cash holdings over the median month's spending) and the
yearly value cash loses to inflation.

| Rule | Flags when |
|---|---|
| Unusual transaction | robust z-score (median and MAD) over 3.5 against the client's spending and at least double the median; if MAD is 0, over 3 times the median; needs 5 or more, else noted as not checked; recurring payments such as rent are not flagged |
| Duplicate | same date, amount and description |
| Concentration | one non-cash holding over 25% of the portfolio, unless marked diversified |
| Allocation drift | equity share more than 10 points from target: conservative 30%, balanced 60%, aggressive 80% |
| Cash flow | latest finished month spends more than it earns |
| Emergency fund | cash under 3 months of spending |
| Large loss | holding down more than 20% |

Thresholds live in one config place. They are illustrative, not regulatory.
Each finding has an id, code, severity and the evidence behind it.

## Advisor and AI guardrails

- The model receives only findings, metrics and risk profile: no names or ids.
- The key is read from `GROQ_API_KEY`, set in the environment or a git-ignored
  `.env` file, and is never logged.
- A rate limit (HTTP 429) is treated like any other AI failure: template advice.
- Output must match a schema: action, rationale, priority, finding ids.
- Rejected if it cites a finding that does not exist, or states any figure, in
  digits or words. The template is used instead. The report prints the computed
  figures under each recommendation.
- Transaction descriptions and asset names are untrusted text and are removed
  from the evidence before it is sent to the model.
- A finding the model leaves out gets its template recommendation added.
- Every report says `needs_human_review: true`.

## Running it

`python -m wealth_advisor (--client ID | --all) [--offline] [--no-llm]`

## Output

`reports/<client>.json` and `.md`: status, as-of date, metrics, findings,
recommendations, advice source (`ai` or `template`), data sources, warnings and
changes since the last run.

## Memory

- **Short-term:** the RunContext for one client's run: data, results, decisions.
- **Long-term:** SQLite table of run summaries. The next run reports new,
  recurring and resolved findings and the change in portfolio value.

## Logging

Readable lines on the console and JSON lines in `logs/`, each with run id,
client id, component, event, reason and duration. No client names or amounts.

## Tests

`unittest`, no network: each anomaly rule, validation of bad data, API fallback,
every orchestrator row above, and the AI guardrails using a fake model.

## Assumptions

- Synthetic data; a single local user; a handful of clients.
- A human advisor reviews everything before it reaches a client.
- The live AI path needs a free Groq key. Without one it is verified against a
  fake model only.
- Free-tier limits are small and change. One AI call per client fits within the
  limits reported in late 2026.
- Groq states it does not retain inference data by default, with temporary logs
  for troubleshooting or abuse kept up to 30 days. Real client data would still
  need a provider agreement.

## README

Architecture, agent flow, decisions and trade-offs, assumptions, run steps and a
sample report.

## Left to the builder

Module and function names, exact thresholds wording, log formatting.
