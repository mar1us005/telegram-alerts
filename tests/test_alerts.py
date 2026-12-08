import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from telegram_alerts.cli import main
from telegram_alerts.config import ConfigError, Rule, load
from telegram_alerts.rules import evaluate, read_rows
from telegram_alerts.runner import check
from telegram_alerts.state import State
from telegram_alerts.telegram import Telegram, TelegramError, split

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
NOW = datetime(2026, 12, 8, 9, 0)


@pytest.fixture
def workdir(tmp_path) -> Path:
    for name in ("alerts.toml", "stoc.csv", "facturi.csv"):
        shutil.copy(SAMPLES / name, tmp_path / name)
    return tmp_path


@pytest.fixture
def config(workdir):
    return load(workdir / "alerts.toml")


@pytest.fixture
def state(tmp_path) -> State:
    return State(tmp_path / "state" / "alerts.sqlite3")


def run(config, state, now=NOW):
    sent: list[str] = []
    report = check(config, state, sent.append, now=now)
    return report, sent


def test_sample_alerts(config, state):
    report, sent = run(config, state)
    assert [(a.rule, a.key) for a in report.alerts] == [
        ("stoc_mic", "P001"), ("stoc_mic", "P003"), ("facturi_restante", "FAC-0102"), ("scadente_apropiate", "FAC-0103")]
    assert len(sent) == 1
    assert "Cablu HDMI 2 m: 0 buc. în stoc, minim 20 (lipsesc 20)" in sent[0]
    assert "FAC-0102 – Beta Comert SRL: 1500,00 lei, întârziere 8 zile" in sent[0]
    assert "scadentă: 1 zi" in sent[0]
    assert "FAC-0101" not in sent[0]  # paid invoices are skipped


def test_equal_to_minimum_is_not_low_stock(config, state):
    report, _ = run(config, state)
    assert "P004" not in {alert.key for alert in report.alerts}


def test_same_problem_is_not_sent_twice(config, state):
    run(config, state)
    report, sent = run(config, state, NOW + timedelta(hours=1))
    assert report.alerts == [] and sent == [] and report.active == 4


def test_repeat_hours_reminds_only_that_rule(config, state):
    run(config, state)
    report, _ = run(config, state, NOW + timedelta(hours=25))
    assert [(a.rule, a.key) for a in report.alerts] == [("facturi_restante", "FAC-0102")]


def test_resolved_problem_alerts_again_when_it_returns(config, state, workdir):
    run(config, state)
    stock = workdir / "stoc.csv"
    original = stock.read_text(encoding="utf-8")
    stock.write_text(original.replace("P003;Cablu HDMI 2 m;0;20", "P003;Cablu HDMI 2 m;50;20"), encoding="utf-8")
    assert run(config, state, NOW + timedelta(hours=1))[0].alerts == []
    stock.write_text(original, encoding="utf-8")
    assert [a.key for a in run(config, state, NOW + timedelta(hours=2))[0].alerts] == ["P003"]


def test_fixed_limit_missing_columns_and_bad_values():
    rule = Rule(name="r", type="below", source="x", key="cod", column="stoc", limit="10", message="{cod} {nu_exista}")
    rows = [{"cod": "A", "stoc": "3"}, {"cod": "B", "stoc": "abc"}, {"cod": "C", "stoc": "10"}]
    alerts = evaluate(rule, rows, date(2026, 12, 8))
    assert [a.key for a in alerts] == ["A"] and "coloana 'nu_exista' lipsește" in alerts[0].text


def test_google_sheet_url_source():
    csv_text = "cod,stoc\nA,1\n"
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=csv_text)))
    assert read_rows("https://docs.google.com/spreadsheets/d/x/export?format=csv", client) == [{"cod": "A", "stoc": "1"}]


def test_missing_source_is_reported_without_stopping_other_rules(config, state, workdir):
    (workdir / "stoc.csv").unlink()
    report, sent = run(config, state)
    assert report.errors and "stoc_mic" in report.errors[0]
    assert {a.rule for a in report.alerts} == {"facturi_restante", "scadente_apropiate"} and sent


def test_config_errors(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text('[rules.x]\ntype = "magic"\nsource = "a.csv"\nkey = "k"\ncolumn = "c"\nmessage = "m"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="magic"):
        load(path)
    path.write_text('[rules.x]\ntype = "below"\nsource = "a.csv"\nkey = "k"\ncolumn = "c"\nmessage = "m"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="limit"):
        load(path)
    path.write_text('title = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="nicio regulă"):
        load(path)


def test_long_messages_are_split_under_the_telegram_limit():
    text = "\n".join(f"Linia {i} " + "x" * 90 for i in range(200))
    parts = split(text)
    assert len(parts) > 1 and all(len(part) <= 4096 for part in parts)
    assert "\n".join(parts) == text
    assert all(len(p) <= 4096 for p in split("y" * 10000))


def test_telegram_sends_and_hides_the_token():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    bot = Telegram("123:SECRET", "42", httpx.Client(transport=httpx.MockTransport(handler)))
    assert bot.send("salut") == 1
    assert seen[0].url.path == "/bot123:SECRET/sendMessage" and json.loads(seen[0].content)["chat_id"] == "42"

    refused = Telegram("123:SECRET", "42", httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(400, json={"ok": False, "description": "chat not found"}))))
    with pytest.raises(TelegramError) as error:
        refused.send("salut")
    assert "chat not found" in str(error.value) and "SECRET" not in str(error.value)
    with pytest.raises(TelegramError, match="TELEGRAM_BOT_TOKEN"):
        Telegram("", "")


def test_failed_send_is_retried_next_time(config, state):
    def broken(text):
        raise TelegramError("offline")

    with pytest.raises(TelegramError):
        check(config, state, broken, now=NOW)
    report, sent = run(config, state, NOW + timedelta(minutes=15))
    assert len(report.alerts) == 4 and sent


def test_cli_dry_run_and_missing_token(workdir, capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert main(["check", "--config", str(workdir / "alerts.toml"), "--dry-run"]) == 0
    assert "Alerte magazin" in capsys.readouterr().out
    assert main(["check", "--config", str(workdir / "alerts.toml")]) == 2
