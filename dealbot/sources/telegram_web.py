"""Canali Telegram pubblici letti dalla anteprima web ufficiale https://t.me/s/<canale> (nessun login)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from .tg_parse import parse_post

NAME = "telegram_web"
IMG_RE = re.compile(r"\.(png|jpe?g|webp|gif)(\?|$)", re.I)


def _extract_text(node) -> str:
    for tag in node.find_all(["s", "del"]):
        tag.decompose()
    for br in node.find_all("br"):
        br.replace_with("\n")
    for a in node.find_all("a", href=True):
        href, label = a["href"], a.get_text(strip=True)
        if IMG_RE.search(href):            # immagini di anteprima: non sono link all'offerta
            a.replace_with(f"{label} ")
        elif not href.startswith("http"):
            a.replace_with(label)
        else:
            a.replace_with(f"{href} " if label.startswith("http") or not label else f"{label} {href} ")
    return node.get_text()


def fetch_channel(s, channel: str, last_id: int, max_age_h: float, max_pages: int = 4):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_h)
    posts, before = [], None
    for _ in range(max_pages):
        url = f"https://t.me/s/{channel}" + (f"?before={before}" if before else "")
        r = get(s, url, allow_redirects=False)
        if r.status_code != 200:
            raise RuntimeError(f"@{channel}: anteprima web non disponibile (canale privato o nome errato)")
        soup = BeautifulSoup(r.text, "html.parser")
        msgs = soup.select(".tgme_widget_message[data-post]")
        if not msgs:
            break
        ids = []
        stop = False
        for m in msgs:
            pid = int(m["data-post"].split("/")[-1])
            ids.append(pid)
            t = m.select_one(".tgme_widget_message_date time[datetime]")
            when = datetime.fromisoformat(t["datetime"]) if t else None
            if pid <= last_id or (when and when < cutoff):
                stop = True
                continue
            body = m.select_one(".tgme_widget_message_text")
            if body:
                text = _extract_text(body)
                btn_urls = [
                    a["href"] for a in m.select("a.tgme_widget_message_inline_button[href]")
                    if a["href"].startswith("http")
                    and not IMG_RE.search(a["href"])
                    and "t.me/" not in a["href"]
                    and "telegram.me/" not in a["href"]
                    and "telegra.ph" not in a["href"]
                ]
                if btn_urls:
                    text = text.rstrip() + "\n" + "\n".join(btn_urls)
                posts.append((pid, text))
        if stop or not ids:
            break
        before = min(ids)
        polite_pause(1, 2)
    return posts


def run(products, state, cfg) -> list:
    tcfg = cfg.get("telegram", {})
    s = session()
    out, errors = [], []
    for ch in tcfg.get("channels", []):
        ch = ch.lstrip("@")
        last = int(state.tg_last.get(ch, 0))
        try:
            posts = fetch_channel(s, ch, last, tcfg.get("max_age_hours", 12))
        except Exception as e:  # un canale rotto non deve fermare gli altri
            errors.append(str(e))
            continue
        for pid, text in posts:
            out += parse_post(text, products, f"Telegram @{ch}", f"{ch}/{pid}", f"https://t.me/{ch}/{pid}")
        if posts:
            state.tg_last[ch] = max(last, max(p for p, _ in posts))
        polite_pause(1, 2)
    if errors:
        print("[telegram_web] " + " | ".join(errors))
        if len(errors) == len(tcfg.get("channels", [])):
            raise RuntimeError("tutti i canali Telegram falliti")
    return out
