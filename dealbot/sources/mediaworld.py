"""MediaWorld Italia: legge la ricerca HTML server-side (tag article)."""
from __future__ import annotations

import re
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from ..matcher import find_prices
from ..models import Listing

NAME = "mediaworld"
OOS_RE = re.compile(r"\b(non disponibile|esaurito|sold out)\b", re.I)
NOISE_PRICE_RE = re.compile(
    r"[^.\n]*\b(mese|rata|rate|finanziamento|spedizion\w*|tan|taeg)\b[^.\n]*", re.I
)


def run(products, state, cfg) -> list:
    s = session()
    out = []
    for p in products:
        if not p.mediaworld or not p.max_new:
            continue
        q = p.queries[0]
        url = f"https://www.mediaworld.it/it/search.html?query={quote_plus(q)}"
        soup = BeautifulSoup(get(s, url).text, "html.parser")
        for art in soup.select("article"):
            a = art.select_one("a[href*='/it/product/']")
            if not a:
                continue
            full_txt = art.get_text(" ", strip=True)
            if OOS_RE.search(full_txt):
                continue
            title_el = art.select_one("h2, h3, [data-test*='product-title']")
            title = (title_el or a).get_text(" ", strip=True)
            if not title or not p.matches(title):
                continue
            href = a.get("href", "")
            if not href:
                continue
            for tag in art.find_all(["s", "del"]):
                tag.decompose()
            clean_txt = NOISE_PRICE_RE.sub(" ", art.get_text("\n", strip=True))
            prices = [x for x in find_prices(clean_txt) if x >= p.min_price]
            if not prices:
                continue
            full_url = f"https://www.mediaworld.it{href}" if href.startswith("/") else href
            out.append(Listing(
                source="MediaWorld",
                item_id=href,
                title=title,
                url=full_url,
                product=p,
                price=min(prices),
                condition="new",
            ))
        polite_pause(0.8, 1.5)
    return out
