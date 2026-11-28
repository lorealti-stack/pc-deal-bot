"""Vinted: legge la pagina pubblica dei risultati di ricerca (ordinati per più recenti)."""
from __future__ import annotations

import re
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from ..matcher import find_prices
from ..models import Listing

NAME = "vinted"
BOX_RE = re.compile(r"^product-item-id-(\d+)$")


def run(products, state, cfg) -> list:
    vcfg = cfg.get("vinted", {})
    base = vcfg.get("domain", "https://www.vinted.it")
    s = session()
    get(s, base + "/")  # cookie di sessione come un normale browser
    out = []
    for p in products:
        if not p.vinted or not p.search_ceiling:
            continue
        for q in p.queries[: vcfg.get("queries_per_product", 1)]:
            url = (f"{base}/catalog?search_text={quote_plus(q)}&order=newest_first"
                   f"&price_to={int(p.search_ceiling)}&currency=EUR")
            soup = BeautifulSoup(get(s, url).text, "html.parser")
            for box in soup.find_all(attrs={"data-testid": BOX_RE}):
                iid = BOX_RE.match(box["data-testid"]).group(1)
                img = box.find("img")
                link = box.find("a", href=True)
                alt = img.get("alt", "") if img else ""
                if not alt or not link:
                    continue
                title = re.split(r", (?:Brand|Marca|Condizioni|Taglia):", alt)[0]
                if not p.matches(title):
                    continue
                prices = find_prices(alt)
                cond = re.search(r"Condizioni: ([^,]+)", alt)
                href = link["href"]
                out.append(Listing(
                    source="Vinted",
                    item_id=iid,
                    title=title,
                    url=(base + href.split("?")[0]) if href.startswith("/") else href,
                    product=p,
                    price=prices[-1] if prices else None,   # include la Protezione acquisti
                    condition="used",                       # privato = niente garanzia negozio
                    note=f"Condizioni: {cond.group(1) if cond else '?'} · prezzo con protezione acquisti, spedizione esclusa",
                ))
            polite_pause()
    return out
