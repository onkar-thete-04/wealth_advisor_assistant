"""Reads one client record from a folder of JSON files."""
import json
from decimal import Decimal
from pathlib import Path

from wealth_advisor.models import CLIENT_ID, InvalidClient, parse_client


def load_client(client_dir: Path, client_id: str):
    if not CLIENT_ID.fullmatch(client_id):
        raise InvalidClient("invalid client id")
    try:
        text = (client_dir / f"{client_id}.json").read_text("utf-8-sig")
        raw = json.loads(text, parse_float=Decimal)
    except (OSError, ValueError, RecursionError) as error:
        raise InvalidClient(f"record unreadable: {type(error).__name__}") from None
    client, problems = parse_client(raw)
    if client.id != client_id:
        raise InvalidClient("id in the record does not match the file name")
    return client, problems
