"""What agents share: their result, the per-client context (short-term memory) and its data."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class AgentResult:
    status: str  # ok, degraded or failed
    output: object = None
    warnings: list = field(default_factory=list)


@runtime_checkable
class Agent(Protocol):
    """What the orchestrator needs from an agent. Agents never call each other."""
    name: str

    def run(self, ctx: "RunContext") -> AgentResult: ...


@dataclass(frozen=True)
class Position:  # base currency
    asset: str
    asset_class: str
    value: Decimal
    cost: Decimal
    diversified: bool = False


@dataclass(frozen=True)
class Flow:  # base currency
    date: date
    amount: Decimal
    category: str
    description: str
    original: str = ""  # amount and currency as recorded; does not move with exchange rates


@dataclass(frozen=True)
class PreparedData:
    client: object
    positions: list
    flows: list
    problems: list
    inflation: dict | None
    sources: dict


@dataclass(frozen=True)
class Analysis:
    metrics: dict
    findings: list


@dataclass(frozen=True)
class Advice:
    recommendations: list
    source: str  # ai or template


@dataclass
class RunContext:
    run_id: str
    client_id: str
    tools: object
    logger: object
    use_llm: bool = True
    data: PreparedData | None = None
    analysis: Analysis | None = None
    advice: Advice | None = None
    warnings: list = field(default_factory=list)
