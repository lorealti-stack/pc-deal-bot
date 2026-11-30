"""Vinted: legge la pagina pubblica dei risultati di ricerca (ordinati per più recenti)."""
from __future__ import annotations

import html
import json
import re
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..http import get, polite_pause, session
from ..matcher import find_prices
from ..models import Listing

NAME = "vinted"
BOX_RE = re.compile(r"^product-item-id-(\d+)$")
BAD_COND_RE = re.compile(r"non soddisfacente|poor|incompleto", re.I)


def _snippet(text: str, limit: int = 160) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    return (clean[:limit - 1].rstrip() + "…") if len(clean) > limit else clean


def _fetch_description(s, url: str) -> str:
    try:
        txt = get(s, url).text
    except Exception:
        return ""
    m = re.search(r'"description":"((?:[^"\\]|\\.)*)"', txt)
    if m:
        try:
            return json.loads('"' + m.group(1) + '"')
        except Exception:
            pass
    m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', txt, re.I)
    return html.unescape(m.group(1)) if m else ""


def run(products, state, cfg) -> list:
    vcfg = cfg.get("vinted", {})
    ncfg = cfg.get("notify", {})
    disc = float(ncfg.get("market_discount_ratio", 0.78))
    min_s = int(ncfg.get("market_min_samples", 5))
    neg = float(ncfg.get("negotiate_margin", 0.15))
    base = vcfg.get("domain", "https://www.vinted.it")
    s = session()
    get(s, base + "/")  # cookie di sessione come un normale browser
    out = []
    for p in products:
        if not p.vinted or not p.search_ceiling:
            continue
        target = p.target("used")
        med, _ = state.market_median(p.id, "used", min_s)
        eff_target = min(target, round(med * disc, 2)) if (target is not None and med is not None) else target
        fetch_cap = round(eff_target * (1 + neg), 2) if eff_target is not None else None
        for q in p.queries[: vcfg.get("queries_per_product", 1)]:
            url = (f"{base}/catalog?search_text={quote_plus(q)}&order=newest_first"
                   f"&price_to={int(p.search_ceiling * 1.40)}&currency=EUR")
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
                href = link["href"]
                item_url = (base + href.split("?")[0]) if href.startswith("/") else href
                if p.is_excluded_description(href.replace("-", " ")):
                    continue
                prices = find_prices(alt)
                cond = re.search(r"Condizioni: ([^,]+)", alt)
                cond_txt = cond.group(1) if cond else "?"
                if BAD_COND_RE.search(cond_txt):
                    continue
                listing = Listing(
                    source="Vinted",
                    item_id=iid,
                    title=title,
                    url=item_url,
                    product=p,
                    price=prices[-1] if prices else None,   # include la Protezione acquisti
                    condition="used",                       # privato = niente garanzia negozio
                    note=f"Condizioni: {cond_txt} · prezzo con protezione acquisti, spedizione esclusa",
                )
                if (
                    listing.price is not None
                    and fetch_cap is not None
                    and p.min_price <= listing.price <= fetch_cap
                    and not state.is_seen(listing.key)
                ):
                    polite_pause(0.4, 0.8)
                    desc = _fetch_description(s, listing.url)
                    if desc and p.is_excluded_description(desc):
                        print(f"[vinted] scartato da descrizione: {title} ({listing.url})")
                        continue
                    if desc:
                        listing.note += f' · 💬 "{_snippet(desc)}"'
                    else:
                        listing.note += " · ⚠️ descrizione non leggibile, verifica tu!"
                out.append(listing)
            polite_pause()
    return out
