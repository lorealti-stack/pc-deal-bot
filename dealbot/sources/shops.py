"""Pagine prodotto specifiche dei negozi (MediaWorld, Unieuro, ecc.): legge il prezzo dai dati strutturati JSON-LD.

Se un negozio risponde con un blocco anti-bot (403 / "Just a moment") viene SALTATO, non aggirato.
"""
from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from ..matcher import parse_price
from ..models import Listing

NAME = "shops"


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def extract_offer(html: str):
    """Ritorna (prezzo, disponibile, titolo) dalla pagina prodotto."""
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.find("meta", property="og:title") or {}).get("content") or (soup.title.string if soup.title else "")
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(sc.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for d in _walk(data):
            t = d.get("@type")
            t = t if isinstance(t, list) else [t]
            if any(x in ("Offer", "AggregateOffer") for x in t):
                raw = d.get("price", d.get("lowPrice"))
                if raw is None:
                    continue
                price = float(raw) if isinstance(raw, (int, float)) else parse_price(str(raw))
                avail = str(d.get("availability", "InStock"))
                return price, ("OutOfStock" not in avail and "SoldOut" not in avail), title
    meta = soup.find("meta", attrs={"itemprop": "price"}) or soup.find("meta", property="product:price:amount")
    if meta and meta.get("content"):
        return parse_price(meta["content"]), True, title
    return None, True, title


def run(products, state, cfg) -> list:
    by_id = {p.id: p for p in products}
    s = session()
    out, errors = [], []
    for w in cfg.get("shop_urls", []) or []:
        p = by_id.get(w["product"])
        if not p:
            continue
        try:
            price, available, title = extract_offer(get(s, w["url"]).text)
        except Exception as e:
            errors.append(f"{w.get('shop', '?')}: {e}")
            continue
        if price is None or not available:
            continue
        out.append(Listing(source=f"Negozio {w.get('shop', '')}".strip(), item_id=w["url"], title=title or p.name,
                           url=w["url"], product=p, price=price, condition="new"))
        polite_pause(1, 2)
    if errors:
        print("[shops] " + " | ".join(errors))
    return out
