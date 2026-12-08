"""One check: read the sources, evaluate the rules, send only the new alerts."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import httpx

from .config import Config
from .rules import Alert, SourceError, evaluate, read_rows
from .state import State


@dataclass
class Report:
    alerts: list[Alert] = field(default_factory=list)  # new alerts, the ones that are (or would be) sent
    active: int = 0  # all current problems, including those already reported
    errors: list[str] = field(default_factory=list)


def check(config: Config, state: State, send, now: datetime | None = None, client: httpx.Client | None = None) -> Report:
    """`send(text)` is called once with all new alerts grouped by rule; pass a no-op for a dry run."""
    now = now or datetime.now()
    today: date = now.date()
    report = Report()
    cache: dict[str, list[dict]] = {}
    for rule in config.rules:
        try:
            if rule.source not in cache:
                cache[rule.source] = read_rows(rule.source, client)
        except SourceError as error:
            report.errors.append(f"{rule.name}: {error}")
            continue
        current = evaluate(rule, cache[rule.source], today)
        report.active += len(current)
        state.clear_resolved(rule.name, {alert.key for alert in current})
        report.alerts.extend(state.new(current, {rule.name: rule.repeat_hours}, now))
    if report.alerts:
        send(message(config, report.alerts))
        state.mark_sent(report.alerts, now)
    return report


def message(config: Config, alerts: list[Alert]) -> str:
    lines = [f"🔔 {config.title}: {len(alerts)} {'alertă nouă' if len(alerts) == 1 else 'alerte noi'}"]
    for rule in config.rules:
        own = [alert for alert in alerts if alert.rule == rule.name]
        if own:
            lines.append("")
            lines.append(f"{rule.name.replace('_', ' ').capitalize()} ({len(own)}):")
            lines.extend(f"• {alert.text}" for alert in own)
    return "\n".join(lines)
