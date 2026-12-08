"""Configuration in TOML: where the data comes from and which rules raise alerts."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RULE_TYPES = ("below", "overdue", "due_soon")


class ConfigError(ValueError):
    pass


@dataclass
class Rule:
    name: str
    type: str
    source: str  # a local CSV path or an http(s) URL, e.g. a Google Sheet published as CSV
    key: str  # column that identifies a row, so the same row is not reported twice
    message: str  # template with {column} placeholders
    column: str = ""  # value checked by "below", date checked by "overdue" / "due_soon"
    limit: str = ""  # "below": a number or the name of another column
    days: int = 3  # "due_soon": how many days ahead
    skip_if: dict[str, str] = field(default_factory=dict)  # e.g. {status = "achitat"}
    repeat_hours: int = 0  # 0 = alert once until the condition clears


@dataclass
class Config:
    rules: list[Rule]
    title: str = "Alerte"


def load(path: Path) -> Config:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"Configurația {path} nu poate fi citită: {error}") from error
    rules = []
    for name, raw in (data.get("rules") or {}).items():
        try:
            rule = Rule(name=name, **raw)
        except TypeError as error:
            raise ConfigError(f"Regula „{name}”: {error}") from error
        if rule.type not in RULE_TYPES:
            raise ConfigError(f"Regula „{name}”: tipul „{rule.type}” nu există ({', '.join(RULE_TYPES)}).")
        if not rule.column:
            raise ConfigError(f"Regula „{name}”: lipsește „column”.")
        if rule.type == "below" and not rule.limit:
            raise ConfigError(f"Regula „{name}”: tipul „below” are nevoie de „limit”.")
        if not rule.source.startswith(("http://", "https://")) and not Path(rule.source).is_absolute():
            rule.source = str((path.parent / rule.source).resolve())
        rules.append(rule)
    if not rules:
        raise ConfigError("Configurația nu are nicio regulă în secțiunea [rules].")
    return Config(rules=rules, title=str(data.get("title") or "Alerte"))
