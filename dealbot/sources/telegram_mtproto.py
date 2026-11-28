"""(Opzionale) Canali Telegram SENZA anteprima web, letti col tuo account via API ufficiale MTProto (Telethon).

Serve: TG_API_ID, TG_API_HASH (da https://my.telegram.org) e TG_SESSION (genera con tools/gen_telegram_session.py).
Il tuo account deve essere iscritto ai canali elencati in telegram.mtproto_channels.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from .tg_parse import parse_post

NAME = "telegram_mtproto"


def enabled() -> bool:
    return all(os.getenv(k) for k in ("TG_API_ID", "TG_API_HASH", "TG_SESSION"))


def run(products, state, cfg) -> list:
    from telethon.sessions import StringSession
    from telethon.sync import TelegramClient

    tcfg = cfg.get("telegram", {})
    channels = tcfg.get("mtproto_channels", [])
    if not channels:
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=tcfg.get("max_age_hours", 12))
    out = []
    with TelegramClient(StringSession(os.environ["TG_SESSION"]), int(os.environ["TG_API_ID"]),
                        os.environ["TG_API_HASH"]) as client:
        for ch in channels:
            ch = ch.lstrip("@")
            key = f"mt:{ch}"
            last = int(state.tg_last.get(key, 0))
            newest = last
            for msg in client.iter_messages(ch, limit=150, min_id=last):
                if msg.date < cutoff:
                    break
                newest = max(newest, msg.id)
                if msg.text:
                    out += parse_post(msg.text, products, f"Telegram @{ch}", f"{ch}/{msg.id}",
                                      f"https://t.me/{ch}/{msg.id}")
            state.tg_last[key] = newest
    return out
