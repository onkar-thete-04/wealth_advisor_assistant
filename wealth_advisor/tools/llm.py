"""Groq chat completion with a strict JSON schema."""
import json
from pathlib import Path

from wealth_advisor.tools.http import request_json
from wealth_advisor.tools.registry import ToolResult

MODEL = "openai/gpt-oss-120b"
URL = "https://api.groq.com/openai/v1/chat/completions"
KEY_NAME = "GROQ_API_KEY"


def load_api_key(env, env_file: Path):
    """The environment first, then .env (Windows editors may save it with a BOM or as UTF-16)."""
    if env.get(KEY_NAME, "").strip():
        return env[KEY_NAME].strip()
    try:
        raw = Path(env_file).read_bytes()
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except (OSError, UnicodeError):
        return None
    for line in text.splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() == KEY_NAME:
            return value.strip().strip("\"'").strip() or None
    return None


def make_llm_tool(api_key, post=request_json):
    def llm(system: str, user: str, schema: dict):
        if not api_key:
            return ToolResult(False, error=f"{KEY_NAME} not set")
        reply = post(URL, timeout=20, headers={"Authorization": f"Bearer {api_key}"}, body={
            "model": MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "advice", "strict": True, "schema": schema}}})
        try:
            choice = reply["choices"][0]
            if choice["finish_reason"] != "stop":
                return ToolResult(False, error="model reply was cut off")
            return ToolResult(True, json.loads(choice["message"]["content"]), "live")
        except (KeyError, IndexError, TypeError, ValueError):
            return ToolResult(False, error="unreadable reply from the model")

    return llm
