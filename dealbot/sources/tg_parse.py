"""Parser condiviso per i post dei canali Telegram (web preview e MTProto)."""
from __future__ import annotations

import html
import re

from ..matcher import USED_RE, find_coupon, find_prices, match_products
from ..models import Listing

URL_RE = re.compile(r"https?://[^\s)\]>\"'<]+")
IMG_RE = re.compile(r"\.(png|jpe?g|webp|gif)(\?|$)", re.I)
SPLIT_RE = re.compile(r"^⭕")
FOOTER_RE = re.compile(
    r"^(?:ℹ️\s*)?(disclaimer|verificata da|configura il tuo pc|guida usato|segnalata su|come si usa un coupon)",
    re.I,
)
OLD_LINE_RE = re.compile(r"\b(risparm\w*|prezzo precedente|prima\s*:|di listino|prezzo di listino)\b", re.I)
COMPARE_SPLIT_RE = re.compile(r"\b(invece di|anzich[eé]|prima\s*:|listino)\b", re.I)
IGNORED_DOMAINS = ("t.me/", "telegram.me/", "telegra.ph", "hdnetwork.it", "aliensales.it", "morethantech.it")


def _offer_urls(text: str) -> list[str]:
    urls = (html.unescape(u).rstrip(".,;") for u in URL_RE.findall(text))
    return [u for u in urls if not IMG_RE.search(u) and not any(d in u for d in IGNORED_DOMAINS)]


def _extract_deal_price(window_lines: list[str]) -> float | None:
    for line in window_lines:
        if OLD_LINE_RE.search(line):
            continue
        part = COMPARE_SPLIT_RE.split(line, maxsplit=1)[0]
        prices = find_prices(part)
        if prices:
            return prices[0]
    fallback = find_prices("\n".join(window_lines))
    return fallback[0] if fallback else None


def parse_post(text: str, products, source: str, post_id: str, post_url: str) -> list[Listing]:
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    out: list[Listing] = []
    done: set[tuple] = set()
    for i, line in enumerate(lines):
        clean_line = URL_RE.sub("", line)
        for p in match_products(products, clean_line):
            # contesto intestazione (es. "♻️ AMAZON SECONDA MANO") fino a 3 righe sopra
            prev_lines = []
            for prev in reversed(lines[max(0, i - 3):i]):
                if match_products(products, URL_RE.sub("", prev)) or SPLIT_RE.match(prev):
                    break
                prev_lines.append(prev)
            header_ctx = "\n".join(reversed(prev_lines))
            # finestra: riga prodotto + max 8 righe successive, interrotta dal prodotto/footer seguente
            window = [line]
            for nxt in lines[i + 1:i + 9]:
                if match_products(products, URL_RE.sub("", nxt)) or SPLIT_RE.match(nxt) or FOOTER_RE.match(nxt):
                    break
                window.append(nxt)
            wtext = "\n".join(window)
            price = _extract_deal_price(window)
            if (p.id, price) in done:
                continue
            done.add((p.id, price))
            urls = _offer_urls(wtext)
            out.append(Listing(
                source=source,
                item_id=f"{post_id}#{i}",
                title=line,
                url=urls[0] if urls else post_url,
                product=p,
                price=price,
                condition="used" if USED_RE.search(header_ctx + "\n" + wtext) else "new",
                coupon=find_coupon(wtext),
                post_url=post_url,
            ))
    # se il post parla di un unico prodotto, recupera eventuale URL in fondo (es. pulsanti inline) o coupon globale
    if len({l.product.id for l in out}) == 1:
        post_urls = _offer_urls(text)
        msg_coupon = find_coupon(text)
        for l in out:
            if l.url == post_url and post_urls:
                l.url = post_urls[0]
                l.post_url = post_url
            if msg_coupon:
                l.coupon = l.coupon or msg_coupon
    return out
