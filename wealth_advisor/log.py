"""Readable lines on the console and one JSON object per event in a file."""
import json
import logging
import sys
from pathlib import Path

FIELDS = ("component", "event", "client_id", "reason", "duration_ms")


class _JsonFormatter(logging.Formatter):
    def __init__(self, run_id):
        super().__init__()
        self.run_id = run_id

    def format(self, record):
        entry = {"time": self.formatTime(record), "level": record.levelname, "run_id": self.run_id}
        entry.update({name: getattr(record, name, None) for name in FIELDS})
        return json.dumps(entry)


def get_logger(log_dir: Path, run_id: str, console: bool = True) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"wealth_advisor.{run_id}")
    close_logger(logger)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    file_handler = logging.FileHandler(log_dir / f"{run_id}.jsonl", encoding="utf-8")
    file_handler.setFormatter(_JsonFormatter(run_id))
    logger.addHandler(file_handler)
    if console:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(logging.Formatter("%(levelname)-7s %(message)s"))
        logger.addHandler(stream)
    return logger


def close_logger(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


def log_event(logger, level, component, event, client_id=None, reason="", duration_ms=None):
    message = " ".join(str(part) for part in (client_id, component, event, reason) if part)
    logger.log(getattr(logging, level.upper()), message, extra={
        "component": component, "event": event, "client_id": client_id,
        "reason": reason, "duration_ms": duration_ms})
