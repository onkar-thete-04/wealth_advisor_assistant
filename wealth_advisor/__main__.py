"""Command line: python -m wealth_advisor (--client ID | --all) [--offline] [--no-llm]"""
import argparse
import os
import sys
import time
import uuid
from pathlib import Path

from wealth_advisor.log import close_logger, get_logger
from wealth_advisor.memory import History
from wealth_advisor.orchestrator import Orchestrator
from wealth_advisor.report import write_report
from wealth_advisor.tools.client_data import load_client
from wealth_advisor.tools.llm import load_api_key, make_llm_tool
from wealth_advisor.tools.market import make_fx_tool, make_inflation_tool
from wealth_advisor.tools.registry import ToolRegistry, ToolResult

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_tools(root, logger, offline):
    """The one place that knows which concrete implementation sits behind each tool name."""
    tools = ToolRegistry(logger)
    tools.register("client_data", lambda client_id: ToolResult(True, load_client(root / "data" / "clients", client_id)))
    tools.register("fx_rates", make_fx_tool(root / "data" / "snapshots" / "fx_rates.json", offline))
    tools.register("inflation", make_inflation_tool(root / "data" / "snapshots" / "inflation.json", offline))
    tools.register("llm", make_llm_tool(load_api_key(os.environ, root / ".env")))
    return tools


def main(argv=None, root=PROJECT_ROOT):
    parser = argparse.ArgumentParser(prog="wealth_advisor", description="Wealth Advisor Assistant")
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--client", help="client id, for example C002")
    who.add_argument("--all", action="store_true", help="every record in data/clients")
    parser.add_argument("--offline", action="store_true", help="use saved market data, no market API calls")
    parser.add_argument("--no-llm", action="store_true", help="template advice only, no AI call")
    args = parser.parse_args(argv)

    known = sorted(p.stem for p in (root / "data" / "clients").glob("*.json"))
    # exact match only: on Windows "c001" would open C001.json and overwrite its good report
    if args.client is not None and args.client not in known:
        print(f"No client record with id {args.client!r} in data/clients")
        return 1
    ids = known if args.all else [args.client]
    if not ids:
        print("No client records found in data/clients")
        return 1

    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    logger = get_logger(root / "logs", run_id)
    failed = False
    try:
        orchestrator = Orchestrator(build_tools(root, logger, args.offline), logger, History(root / "history.db"))
        for client_id in ids:
            report = orchestrator.run(client_id, run_id, args.no_llm)
            failed |= report["status"] == "failed"
            try:
                _, markdown = write_report(report, root / "reports")
            except (OSError, ValueError) as error:
                failed = True
                print(f"{client_id}: could not write the report ({type(error).__name__})")
                continue
            print(f"{client_id}: {report['status']}, {len(report['findings'])} finding(s), "
                  f"advice: {report['advice_source']} -> {markdown}")
        print(f"Log: {root / 'logs' / (run_id + '.jsonl')}")
    finally:
        close_logger(logger)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
