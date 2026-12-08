"""Command line:
    telegram-alerts check --config alerts.toml --dry-run     # shows what would be sent
    telegram-alerts run --config alerts.toml --every 15      # checks every 15 minutes
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from .config import ConfigError, load
from .runner import check
from .state import State
from .telegram import Telegram, TelegramError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alerte Telegram din tabele CSV sau Google Sheets.")
    parser.add_argument("command", choices=("check", "run"))
    parser.add_argument("--config", type=Path, default=Path("alerts.toml"))
    parser.add_argument("--state", type=Path, default=Path("data/alerts.sqlite3"), help="memoria alertelor trimise")
    parser.add_argument("--dry-run", action="store_true", help="afișează mesajul, nu trimite nimic și nu marchează nimic")
    parser.add_argument("--every", type=int, default=15, help="minute între verificări, pentru „run”")
    args = parser.parse_args(argv)

    try:
        config = load(args.config)
        if args.dry_run:
            sender, state = print, _memory_state()
        else:
            telegram = Telegram(os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", ""))
            sender, state = telegram.send, State(args.state)
    except (ConfigError, TelegramError) as error:
        print(f"Eroare: {error}", file=sys.stderr)
        return 2

    while True:
        try:
            report = check(config, state, sender)
        except TelegramError as error:
            print(f"Eroare: {error}", file=sys.stderr)
            if args.command == "check":
                return 1
        else:
            for error in report.errors:
                print(f"Atenție: {error}", file=sys.stderr)
            print(f"{report.active} probleme active, {len(report.alerts)} alerte noi.", file=sys.stderr)
            if args.command == "check":
                return 1 if report.errors else 0
        time.sleep(args.every * 60)


def _memory_state() -> State:
    """A throwaway state, so a dry run shows every current problem and remembers nothing."""
    import tempfile

    return State(Path(tempfile.mkdtemp()) / "dry-run.sqlite3")


if __name__ == "__main__":
    raise SystemExit(main())
