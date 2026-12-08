"""Sending messages through the Telegram Bot API."""
from __future__ import annotations

import httpx

LIMIT = 4096  # Telegram's maximum message length


class TelegramError(RuntimeError):
    pass


def split(text: str, limit: int = LIMIT) -> list[str]:
    """Split at line breaks so no message exceeds Telegram's limit."""
    parts, current = [], ""
    for line in text.splitlines():
        while len(line) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        if current and len(current) + len(line) + 1 > limit:
            parts.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


class Telegram:
    def __init__(self, token: str, chat_id: str, client: httpx.Client | None = None):
        if not token or not chat_id:
            raise TelegramError("Setează TELEGRAM_BOT_TOKEN și TELEGRAM_CHAT_ID (sau folosește --dry-run).")
        self.url = f"https://api.telegram.org/bot{token}/sendMessage"
        self.chat_id = chat_id
        self.http = client or httpx.Client(timeout=20)

    def send(self, text: str) -> int:
        sent = 0
        for part in split(text):
            try:
                response = self.http.post(self.url, json={"chat_id": self.chat_id, "text": part, "disable_web_page_preview": True})
            except httpx.HTTPError as error:
                raise TelegramError(f"Telegram nu răspunde: {error}") from error
            body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            if response.status_code != 200 or not body.get("ok"):
                # The token is part of the URL, so the error message must never include the URL.
                raise TelegramError(f"Telegram a refuzat mesajul ({response.status_code}): {body.get('description', '')}")
            sent += 1
        return sent
