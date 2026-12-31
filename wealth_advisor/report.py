"""The structured output: JSON for systems, Markdown for the advisor."""
import json
from dataclasses import asdict
from pathlib import Path

from wealth_advisor.models import CLIENT_ID


def build_report(ctx, status, history):
    data, analysis, advice = ctx.data, ctx.analysis, ctx.advice
    return {
        "client_id": ctx.client_id,
        "run_id": ctx.run_id,
        "client_name": data.client.name if data else None,
        "status": status,
        "as_of": str(data.client.as_of) if data else None,
        "base_currency": data.client.base_currency if data else None,
        "metrics": analysis.metrics if analysis else {},
        "findings": [asdict(f) for f in analysis.findings] if analysis else [],
        "recommendations": [asdict(r) for r in advice.recommendations] if advice else [],
        "advice_source": advice.source if advice else None,
        "data_sources": data.sources if data else {},
        "warnings": ctx.warnings,
        "history": history,
        "needs_human_review": True,
    }


def _safe(value):
    text = str(value).replace("<", "&lt;")
    for character in "|[]":
        text = text.replace(character, "\\" + character)
    return text


def _markdown(report):
    lines = [f"# Advisory report: {_safe(report['client_id'])} {_safe(report['client_name'] or '')}", "",
             f"Status: **{report['status']}**. As of: {report['as_of']}. "
             f"Currency: {report['base_currency']}. Advice source: {report['advice_source']}.", "",
             "**A human advisor must review this before acting on it.**"]

    def section(title, rows):
        if rows:
            lines.extend(["", f"## {title}", "", *rows])

    section("Warnings", [f"- {_safe(w)}" for w in report["warnings"]])
    messages = {f["id"]: f["message"] for f in report["findings"]}
    section("Recommendations", [  # the figures come from the rules, never from the model
        "\n".join([f"- **[{r['priority']}] {_safe(r['action'])}** {_safe(r['rationale'])} "
                   f"{', '.join(r['finding_ids'])}",
                   *(f"  - {i}: {_safe(messages[i])}" for i in r["finding_ids"] if i in messages)])
        for r in report["recommendations"]])
    section("Findings", [f"- {f['id']} [{f['severity']}] {_safe(f['message'])}" for f in report["findings"]])
    if report["metrics"]:
        section("Metrics", ["| Metric | Value |", "|---|---|"] + [
            f"| {name} | {_safe(json.dumps(value, default=str))} |"
            for name, value in report["metrics"].items()])
    if report["history"]:
        section("Changes since the last run", [
            f"- {name}: {_safe(json.dumps(value, default=str))}" for name, value in report["history"].items()])
    section("Data sources", [f"- {name}: {source}" for name, source in report["data_sources"].items()])
    return "\n".join(lines) + "\n"


def write_report(report, out_dir: Path):
    if not CLIENT_ID.fullmatch(report["client_id"]):  # it becomes a file name
        raise ValueError("invalid client id")
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{report['client_id']}.json"
    md_path = out_dir / f"{report['client_id']}.md"
    json_path.write_text(json.dumps(report, indent=2, default=str, ensure_ascii=False) + "\n", "utf-8")
    md_path.write_text(_markdown(report), "utf-8")
    return json_path, md_path
