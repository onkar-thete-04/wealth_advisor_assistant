"""The only way agents reach files, APIs and the AI model."""
import time
from dataclasses import dataclass

from wealth_advisor.log import log_event


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    data: object = None
    source: str = "local"  # local, live, fallback or snapshot
    error: str | None = None


class ToolRegistry:
    def __init__(self, logger):
        self._tools = {}
        self._logger = logger
        self.client_id = None  # set by the orchestrator, for the log

    def register(self, name, fn):
        self._tools[name] = fn

    def call(self, name, **kwargs):
        started = time.perf_counter()
        try:
            result = self._tools[name](**kwargs)
        except Exception as error:  # a tool must never take the run down
            result = ToolResult(False, error=f"{type(error).__name__}: {error}")
        log_event(self._logger, "info" if result.ok else "warning", f"tool:{name}",
                  f"ok ({result.source})" if result.ok else "failed", self.client_id, result.error or "",
                  duration_ms=int((time.perf_counter() - started) * 1000))
        return result
