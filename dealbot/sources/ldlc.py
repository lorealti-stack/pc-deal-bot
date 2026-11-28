"""LDLC Italia: legge la ricerca HTML server-side (li.pdt-item)."""
from __future__ import annotations

import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from ..matcher import find_prices
from ..models import Listing

NAME = "ldlc"
OOS_RE = re.compile(r"esaurit|non disponibil|rottura|out of stock", re.I)


def run(products, state, cfg) -> list:
    s = session()
    out = []
    for p in products:
        if not p.ldlc or not p.max_new:
            continue
        q = p.queries[0]
        url = f"https://www.ldlc.com/it-it/cerca/{quote(q)}/"
        soup = BeautifulSoup(get(s, url).text, "html.parser")
        for c in soup.select("li.pdt-item"):
            a = c.select_one("h3.title-3 a, .title-3 a")
            if not a:
                continue
            title = a.get_text(" ", strip=True)
            if not title or not p.matches(title):
                continue
            st = c.select_one(".stock")
            st_txt = st.get_text(" ", strip=True) if st else ""
            if OOS_RE.search(st_txt):
                continue
            pr = c.select_one(".price")
            if not pr:
                continue
            for tag in pr.find_all(["s", "del"]):
                tag.decompose()
            ptxt = re.sub(r"€\s*(\d{2})\b", r",\1€", pr.get_text(" ", strip=True))
            prices = find_prices(ptxt)
            if not prices:
                continue
            href = a.get("href", "")
            if not href:
                continue
            full_url = f"https://www.ldlc.com{href}" if href.startswith("/") else href
            out.append(Listing(
                source="LDLC",
                item_id=href,
                title=title,
                url=full_url,
                product=p,
                price=prices[0],
                condition="new",
                note=(f"Stock: {st_txt}" if st_txt else ""),
            ))
        polite_pause(0.7, 1.4)
    return out
