# Wealth Advisor Assistant

A small multi-agent system that reads a client's financial data, adds market context, finds
anomalies and writes structured advice for a human advisor to review.

- Python 3.12, standard library only. Nothing to install.
- Rules produce every number and every flag. An AI model (Groq free tier) only words the advice.
- Runs without an API key: advice then comes from templates.

## Run it

```bash
python -m wealth_advisor --all                      # every client in data/clients
python -m wealth_advisor --client C002              # one client
python -m wealth_advisor --all --offline --no-llm   # no network at all
python -m unittest discover -v                      # tests, no network
```

Reports are written to `reports/<client>.json` and `.md`, logs to `logs/<run>.jsonl`, and run
history to `history.db`. See a [sample report](docs/sample-report.md).

The exit code is 1 if any client failed. With `--all` that is expected: `C004` is deliberately
corrupted to show that one bad record does not stop the others.

### AI advice (optional)

Create a free key at <https://console.groq.com/keys> and put it in a `.env` file in the project
folder (git ignores it), or set it as an environment variable:

```
GROQ_API_KEY=your-key
```

| Flag | Effect |
|---|---|
| `--offline` | Market data comes from `data/snapshots`. It does not switch off the AI call. |
| `--no-llm` | Template advice only. |

## Sample clients (synthetic)

| Id | Purpose | Expected |
|---|---|---|
| C001 | Healthy portfolio | `ok`, no findings, no AI call |
| C002 | Fraud-like spend, duplicate, concentration, losses, thin cash | several findings; `ok` with AI or `--no-llm`, `degraded` without a key |
| C003 | Missing price, bad date, unknown currency | `degraded`, problems listed |
| C004 | Truncated file | `failed` |

## Architecture

```
CLI ──> Orchestrator ──> Data Fetcher ──> Analyzer ──> Advisor ──> report (JSON + Markdown)
             │                │                            │
             │          client_data, fx_rates,            llm
             │          inflation   ───────  ToolRegistry ───────
             │
             └── RunContext (short-term memory) · SQLite history (long-term) · logs
```

| Part | File | Job |
|---|---|---|
| Orchestrator | `orchestrator.py` | Runs the steps, routes on state, contains failures, records history |
| Data Fetcher | `agents/data_fetcher.py` | Loads the record, fetches rates and inflation, converts currency |
| Analyzer | `agents/analyzer.py`, `analysis.py` | Metrics and anomaly rules, pure functions |
| Advisor | `agents/advisor.py` | AI wording with checks, or templates |
| Tools | `tools/` | Files, HTTP APIs and the model, behind `ToolRegistry.call(name, ...)` |
| Memory | `agents/base.py`, `memory.py` | Per-client context and run history |

### Flow and routing

Every agent follows one contract, `Agent` in `agents/base.py`: a name and `run(context)`. Agents never call each other. Each returns an `AgentResult` (`ok`, `degraded` or `failed`), and
the orchestrator decides what happens next and logs why.

| State | Decision |
|---|---|
| Record missing or unreadable | `failed`, continue with the next client |
| Some fields invalid | Leave them out, report them as findings, `degraded` |
| Market API down | Use the saved snapshot, `degraded`, source shown as `fallback` |
| An agent raises | Log type and location, `failed` for that client only |
| No findings, or `--no-llm` | Template advice, the model is not called |
| Model down, rate limited or its answer fails the checks | Template advice, `degraded` |
| History database damaged | Warn and continue, leave the file untouched |

### Anomaly rules

| Rule | Flags when |
|---|---|
| Unusual spend | Robust z-score (median and MAD) over 3.5 against other spending. Skipped as recurring: the same description at a similar amount in another month, or a similar amount in one category in 3 months |
| Duplicate | Same date, amount and description |
| Emergency fund | Cash covers under 3 months of spending |
| Concentration | One non-cash holding over 25%, all its lots added together |
| Allocation drift | Equity over 10 points from the risk profile target (30 / 60 / 80%) |
| Cash flow | Latest month spends more than it earns |
| Large loss | Holding more than 20% below cost |
| Data quality | Anything that had to be left out |

Thresholds are in `wealth_advisor/config.py`.

### Memory

- **Short-term:** `RunContext` carries data, analysis, advice and warnings for one client's run.
- **Long-term:** each run's finding keys and portfolio value go to SQLite. The next report lists
  new, recurring and resolved findings. When data is missing, nothing is claimed as resolved.

## Decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| Rules compute, AI words | Figures are repeatable and testable | The AI cannot discover new kinds of anomaly |
| Fixed orchestrator, not AI-led | Same input, same path; easy to debug | Less "agentic" |
| No agent framework | The architecture stays visible | Routing and retries are hand-written |
| Standard library only | Nothing to install | More code than with an HTTP client library |
| AI output is checked | Cited findings must exist and numbers must appear in the facts | A good answer can be rejected over wording |
| Rules set priority | The model cannot downgrade a serious finding | The model cannot raise one either |
| Groq free tier | No cost | Small limits that can change |
| Median and MAD | One large value cannot hide itself | Sensitive when spending is very regular |
| SQLite, no vector store | History is structured and small | No semantic recall |

### Privacy

The model receives metrics, finding codes and evidence, and the risk profile. It never receives
names, client ids, transaction descriptions or asset names, so record text cannot steer it.
Logs contain no names or amounts. Groq says it does not retain inference data by default; real
client data would still need a provider agreement. Reports contain client data: protect them.

## Assumptions

- Data is synthetic, one local user, a handful of clients processed one at a time.
- Current prices come from the client record, as on a custodian statement.
- Positive transaction amounts are income, negative are spending, complete up to the as-of date.
- A human advisor reviews every report.

## Known limits

- The number check confirms a figure exists in the facts, not that the sentence uses it
  correctly. Numbers written as words are not checked.
- The model's wording can still understate a finding; its priority and the findings list cannot.
- A second large payment with the same description at a similar amount is treated as recurring.
- Cost is converted at today's rate, so gains ignore past currency moves.
- A part-month before salary day can look like negative cash flow.
- Thresholds are illustrative, not regulatory guidance.

## How this was built

The [design](docs/superpowers/specs/2026-12-31-wealth-advisor-agents-design.md) and
[plan](docs/superpowers/plans/2026-12-31-wealth-advisor-agents.md) were written first, then each
task was built test-first on its own branch and merged into `main`.
