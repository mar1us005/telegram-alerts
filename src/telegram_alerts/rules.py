"""Reading the data sources and evaluating the rules."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import httpx

from .config import Rule


class SourceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Alert:
    rule: str
    key: str
    text: str


def read_rows(source: str, client: httpx.Client | None = None) -> list[dict[str, str]]:
    if source.startswith(("http://", "https://")):
        http = client or httpx.Client(timeout=30, follow_redirects=True)
        try:
            response = http.get(source)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise SourceError(f"Sursa {source} nu răspunde: {error}") from error
        text = response.text
    else:
        try:
            text = Path(source).read_text(encoding="utf-8-sig")
        except OSError as error:
            raise SourceError(f"Fișierul {source} nu poate fi citit: {error}") from error
    dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in reader]


def number(value: str) -> Decimal | None:
    raw = str(value or "").replace(" ", "").replace(",", ".")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def day(value: str) -> date | None:
    for pattern in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value).strip(), pattern).date()
        except ValueError:
            continue
    return None


def evaluate(rule: Rule, rows: list[dict[str, str]], today: date) -> list[Alert]:
    alerts = []
    for row in rows:
        if any(row.get(column, "").lower() == value.lower() for column, value in rule.skip_if.items()):
            continue
        extra = _check(rule, row, today)
        if extra is None:
            continue
        values = {**row, **extra}
        try:
            text = rule.message.format(**values)
        except (KeyError, IndexError) as error:
            text = f"{rule.message} (coloana {error} lipsește)"
        alerts.append(Alert(rule.name, row.get(rule.key, ""), text))
    return alerts


def _check(rule: Rule, row: dict[str, str], today: date) -> dict | None:
    """None if the row is fine; otherwise extra values for the message template."""
    if rule.type == "below":
        value = number(row.get(rule.column, ""))
        limit = number(rule.limit) if number(rule.limit) is not None else number(row.get(rule.limit, ""))
        if value is None or limit is None or value >= limit:
            return None
        return {"lipsa": limit - value}
    when = day(row.get(rule.column, ""))
    if when is None:
        return None
    if rule.type == "overdue" and when < today:
        return _days((today - when).days)
    if rule.type == "due_soon" and today <= when <= today + timedelta(days=rule.days):
        return _days((when - today).days)
    return None


def _days(count: int) -> dict:
    """`zile` is the number; `zile_text` reads naturally: "azi", "1 zi", "5 zile"."""
    text = "azi" if count == 0 else "1 zi" if count == 1 else f"{count} zile"
    return {"zile": count, "zile_text": text}
