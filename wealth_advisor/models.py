"""Domain types and the validation of raw client records."""
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

CLIENT_ID = re.compile(r"[A-Za-z0-9_-]+")
CODE = re.compile(r"[A-Z]{3}")
ASSET_CLASSES = ("equity", "debt", "cash", "other")
RISK_PROFILES = ("conservative", "balanced", "aggressive")
MAX_NUMBER = Decimal("1e11")
MAX_TEXT = 200


class InvalidClient(Exception):
    """The record cannot be used at all."""


@dataclass(frozen=True)
class Holding:
    asset: str
    asset_class: str
    quantity: Decimal
    cost: Decimal  # per unit
    price: Decimal  # per unit
    currency: str
    row: int = 0  # position in the record, for problem reports
    diversified: bool = False  # a broad fund, not a concentration risk


@dataclass(frozen=True)
class Transaction:
    date: date
    amount: Decimal  # positive is income, negative is spending
    currency: str
    category: str
    description: str
    row: int = 0


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    as_of: date
    base_currency: str
    country: str | None
    risk_profile: str | None
    holdings: list = field(default_factory=list)
    transactions: list = field(default_factory=list)


@dataclass(frozen=True)
class Problem:
    section: str
    index: int | None
    reason: str  # fixed wording only, never a value from the record


@dataclass(frozen=True)
class Finding:
    id: str
    code: str
    severity: str
    key: str  # stable across runs
    message: str
    evidence: dict  # no free text: this is what the AI model sees


@dataclass(frozen=True)
class Recommendation:
    action: str
    rationale: str
    priority: str
    finding_ids: list


def _text(value):
    if not isinstance(value, str):
        return ""
    return "".join(" " if unicodedata.category(c).startswith("C") else c for c in value)[:MAX_TEXT]


def _number(record, key, minimum=Decimal(0)):
    value = record.get(key)
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        number = Decimal(str(value))
        if number.is_finite() and abs(number) <= MAX_NUMBER and (minimum is None or number >= minimum):
            return number
    raise ValueError(f"missing or invalid {key}")


def _code(value, key):
    if isinstance(value, str) and CODE.fullmatch(value):
        return value
    raise ValueError(f"missing or invalid {key}")


def _date(value, key):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"missing or invalid {key}") from None


def _holding(record, as_of):
    asset, asset_class = _text(record.get("asset")), record.get("class")
    if not asset:
        raise ValueError("missing or invalid asset")
    if asset_class not in ASSET_CLASSES:
        raise ValueError("missing or invalid class")
    diversified = record.get("diversified", False)
    if not isinstance(diversified, bool):
        raise ValueError("missing or invalid diversified")
    return Holding(asset, asset_class, _number(record, "quantity"), _number(record, "cost"),
                   _number(record, "price"), _code(record.get("currency"), "currency"),
                   diversified=diversified)


def _transaction(record, as_of):
    when = _date(record.get("date"), "date")
    if when > as_of:
        raise ValueError("date is after the as-of date")
    return Transaction(when, _number(record, "amount", minimum=None),
                       _code(record.get("currency"), "currency"),
                       _text(record.get("category")), _text(record.get("description")))


def _items(raw, section, build, as_of, problems):
    records = raw.get(section)
    if not isinstance(records, list):
        problems.append(Problem(section, None, "missing or not a list"))
        return []
    items = []
    for index, record in enumerate(records):
        try:
            if not isinstance(record, dict):
                raise ValueError("not an object")
            items.append(replace(build(record, as_of), row=index))
        except ValueError as error:
            problems.append(Problem(section, index, str(error)))
    return items


def parse_client(raw):
    """Return (Client, problems). Bad parts are left out and listed, never filled in."""
    if not isinstance(raw, dict):
        raise InvalidClient("record is not an object")
    client_id = raw.get("id")
    if not (isinstance(client_id, str) and CLIENT_ID.fullmatch(client_id)):
        raise InvalidClient("missing or invalid id")
    try:
        as_of = _date(raw.get("as_of"), "as_of")
        base = _code(raw.get("base_currency"), "base_currency")
    except ValueError as error:
        raise InvalidClient(str(error)) from None

    problems = []
    country = raw.get("country")
    if not (isinstance(country, str) and CODE.fullmatch(country)):
        country = None
        problems.append(Problem("country", None, "missing or invalid country"))
    profile = raw.get("risk_profile")
    if profile not in RISK_PROFILES:
        profile = None
        problems.append(Problem("risk_profile", None, "missing or unknown risk profile"))
    holdings = _items(raw, "holdings", _holding, as_of, problems)
    transactions = _items(raw, "transactions", _transaction, as_of, problems)
    client = Client(client_id, _text(raw.get("name")), as_of, base, country, profile,
                    holdings, transactions)
    return client, problems
