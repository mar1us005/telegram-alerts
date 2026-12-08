# Telegram Alerts: alerte automate din tabelele firmei

Un bot care urmărește tabele CSV sau Google Sheets și trimite pe Telegram ce cere atenție: stoc sub minim, facturi
restante, scadențe care se apropie. Regulile se scriu într-un fișier de configurare, fără cod. Fiecare problemă este
anunțată o singură dată, sau reamintită la un interval ales, și din nou dacă reapare după ce s-a rezolvat.

**Stack:** Python 3.11+ · httpx · SQLite · TOML · Telegram Bot API · pytest · GitHub Actions

## Exemplu de mesaj

```text
🔔 Alerte magazin: 4 alerte noi

Stoc mic (2):
• Monitor 24 inch IPS: 2 buc. în stoc, minim 5 (lipsesc 3)
• Cablu HDMI 2 m: 0 buc. în stoc, minim 20 (lipsesc 20)

Facturi restante (1):
• FAC-0102 – Beta Comert SRL: 1500,00 lei, întârziere 8 zile

Scadente apropiate (1):
• FAC-0103 – Gama Grup SRL: 3450,00 lei, scadentă: 1 zi
```

## Tipuri de reguli

| Tip | Când alertează | Câmpuri |
|---|---|---|
| `below` | valoarea din `column` e sub `limit` (număr fix sau altă coloană) | adaugă `{lipsa}` în mesaj |
| `overdue` | data din `column` a trecut | adaugă `{zile}` și `{zile_text}` |
| `due_soon` | data din `column` vine în următoarele `days` zile | adaugă `{zile}` și `{zile_text}` |

Pentru orice regulă:

- `skip_if` sare peste rândurile rezolvate, de exemplu `{ status = "achitat" }`.
- `repeat_hours` reamintește problema la intervalul dat cât timp există.
- `message` poate folosi orice coloană din tabel, între acolade.

Exemplul complet e în [`samples/alerts.toml`](samples/alerts.toml).

## Pornire

```bash
python -m venv .venv && source .venv/bin/activate   # pe Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1. vezi ce s-ar trimite, fără Telegram
telegram-alerts check --config samples/alerts.toml --dry-run

# 2. creează un bot la @BotFather, apoi:
export TELEGRAM_BOT_TOKEN=123456:ABC...
export TELEGRAM_CHAT_ID=-100123456789
telegram-alerts run --config samples/alerts.toml --every 15
```

În loc de `run`, `check` se poate programa din cron sau din Task Scheduler. Codul de ieșire este 0 când totul a mers
și 1 când o sursă n-a putut fi citită.

### Google Sheets

În Google Sheets: **Fișier → Partajare → Publică pe web → CSV**. Adresa primită se pune la `source` în locul unui
fișier local.

## Cum lucrează

```text
surse CSV / Google Sheets ──► reguli ──► probleme active ──► doar cele noi (memorie SQLite) ──► un mesaj Telegram grupat
```

- Dacă trimiterea eșuează, alertele nu sunt marcate ca trimise și pleacă la următoarea verificare.
- O sursă care nu răspunde nu oprește celelalte reguli.
- Mesajele lungi sunt împărțite sub limita Telegram de 4096 de caractere.
- Tokenul botului nu apare niciodată în mesajele de eroare.

## Structura

```text
src/telegram_alerts/
  config.py    citirea și validarea fișierului TOML
  rules.py     citirea surselor și evaluarea regulilor
  state.py     memoria alertelor trimise (SQLite)
  telegram.py  trimiterea prin Bot API și împărțirea mesajelor
  runner.py    o verificare completă
  cli.py       comenzile check și run
tests/         13 teste: reguli, memorie, reamintiri, surse URL, erori, Telegram simulat, CLI
```

## Teste

```bash
pytest -q
ruff check src tests
```

---

**English:** A config-driven Telegram alert bot over CSV files or published Google Sheets: low stock, overdue and
upcoming invoices. Alerts are deduplicated in SQLite, optionally repeated, re-raised when a resolved problem returns,
grouped into one message and split under Telegram's limit. 13 tests, CI with GitHub Actions.

Autor: **Dicusară Marius** · Licență: [MIT](LICENSE)
