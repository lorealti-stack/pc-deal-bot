"""eBay: API ufficiale Browse (gratuita) su EBAY_IT. Serve EBAY_CLIENT_ID / EBAY_CLIENT_SECRET."""
from __future__ import annotations

import os

import requests

from ..http import polite_pause
from ..models import Listing

NAME = "ebay"
NEW_IDS = {"1000", "1500"}  # Nuovo, Nuovo: altro (scatola aperta)


def enabled() -> bool:
    return bool(os.getenv("EBAY_CLIENT_ID") and os.getenv("EBAY_CLIENT_SECRET"))


def _token() -> str:
    r = requests.post(
        "https://api.ebay.com/identity/v1/oauth2/token",
        auth=(os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]),
        data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def run(products, state, cfg) -> list:
    ecfg = cfg.get("ebay", {})
    headers = {
        "Authorization": f"Bearer {_token()}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_IT",
        "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=IT,zip=20100",
    }
    min_fb = ecfg.get("min_feedback_score", 10)
    min_pct = ecfg.get("min_feedback_percent", 97)
    out = []
    for p in products:
        if not p.ebay or not p.search_ceiling:
            continue
        q = p.queries[0]
        flt = (f"price:[{int(p.min_price)}..{int(p.search_ceiling * 1.20)}],priceCurrency:EUR,"
               "buyingOptions:{FIXED_PRICE|BEST_OFFER},deliveryCountry:IT")
        r = requests.get("https://api.ebay.com/buy/browse/v1/item_summary/search", headers=headers,
                         params={"q": q, "filter": flt, "sort": "newlyListed", "limit": 50}, timeout=25)
        r.raise_for_status()
        for it in r.json().get("itemSummaries", []):
            if not p.matches(it.get("title", "")):
                continue
            seller = it.get("seller", {})
            if int(seller.get("feedbackScore", 0)) < min_fb or float(seller.get("feedbackPercentage", 0) or 0) < min_pct:
                continue
            price = float(it["price"]["value"])
            ship = None
            for so in it.get("shippingOptions", []):
                if "shippingCost" in so:
                    ship = float(so["shippingCost"]["value"])
                    break
            total = price + (ship or 0)
            out.append(Listing(
                source="eBay",
                item_id=it["itemId"],
                title=it["title"],
                url=it.get("itemWebUrl", ""),
                product=p,
                price=total,
                condition="new" if str(it.get("conditionId")) in NEW_IDS else "used",
                note=(f"{it.get('condition', '')} · venditore {seller.get('username', '?')} "
                      f"({seller.get('feedbackPercentage', '?')}%, {seller.get('feedbackScore', '?')}) · "
                      f"spedizione {'inclusa' if ship is not None else 'da verificare'}"),
            ))
        polite_pause(0.3, 0.8)
    return out
