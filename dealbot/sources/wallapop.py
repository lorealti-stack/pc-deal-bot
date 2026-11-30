"""Wallapop: legge l'API pubblica di ricerca (v3) con priorità Lombardia/Milano e spedizione."""
from __future__ import annotations

import re

from ..http import get, polite_pause, session
from ..models import Listing

NAME = "wallapop"
LOMBARDIA_RE = re.compile(
    r"\b(milan\w*|monza|bergamo|brescia|como|varese|pavia|lodi|cremona|lecco|sondrio|mantova|"
    r"sesto san giovanni|cinisello|rho|legnano|busto arsizio|gallarate|seregno|desio|lissone|"
    r"cologno|segrate|corsico|rozzano|assago|san donato|san giuliano|pioltello|melzo|cernusco|vimercate)\b",
    re.I,
)


def _snippet(text: str, limit: int = 160) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    return (clean[:limit - 1].rstrip() + "…") if len(clean) > limit else clean


def run(products, state, cfg) -> list:
    wcfg = cfg.get("wallapop", {})
    lat = wcfg.get("latitude", 45.4642)
    lon = wcfg.get("longitude", 9.1900)
    max_q = wcfg.get("queries_per_product", 1)
    s = session()
    out = []
    for p in products:
        if not p.wallapop or not p.search_ceiling:
            continue
        for q in p.queries[:max_q]:
            r = get(
                s,
                "https://api.wallapop.com/api/v3/search",
                params={
                    "source": "search_box",
                    "keywords": q,
                    "latitude": str(lat),
                    "longitude": str(lon),
                    "max_sale_price": str(int(p.search_ceiling * 1.40)),
                },
                headers={"X-DeviceOS": "0"},
            )
            items = r.json().get("data", {}).get("section", {}).get("payload", {}).get("items", [])
            for it in items:
                if (it.get("reserved") or {}).get("flag"):
                    continue
                title = it.get("title") or ""
                desc = it.get("description") or ""
                slug_txt = str(it.get("web_slug") or "").replace("-", " ")
                if not p.matches(title) or p.is_excluded_description(desc) or p.is_excluded_description(slug_txt):
                    continue
                loc = it.get("location") or {}
                city = loc.get("city") or "?"
                cc = loc.get("country_code") or "?"
                ship_ok = bool((it.get("shipping") or {}).get("user_allows_shipping"))
                is_local = cc == "IT" and bool(LOMBARDIA_RE.search(city))
                if not ship_ok and not is_local:
                    continue
                amount = (it.get("price") or {}).get("amount")
                if amount is None:
                    continue
                slug = it.get("web_slug") or it.get("id")
                if is_local and not ship_ok:
                    ship_note = "ritiro a mano zona Milano"
                elif is_local:
                    ship_note = "ritiro zona Milano o spedizione Wallapop"
                else:
                    ship_note = "spedizione Wallapop (esclusa)"
                note = f"📍 {city} ({cc}) · {ship_note}"
                if desc.strip():
                    note += f' · 💬 "{_snippet(desc)}"'
                out.append(Listing(
                    source="Wallapop",
                    item_id=str(it["id"]),
                    title=title,
                    url=f"https://it.wallapop.com/item/{slug}",
                    product=p,
                    price=float(amount),
                    condition="used",
                    note=note,
                ))
            polite_pause(0.6, 1.3)
    return out
