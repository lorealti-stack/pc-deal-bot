"""Entry point: python -m dealbot [--dry-run] [--test-notify] [--heartbeat] [--only vinted,telegram_web]"""
from __future__ import annotations

import argparse
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .matcher import load_products
from .notify import Notifier, format_alert
from .sources import ebay, ldlc, mediaworld, shops, telegram_mtproto, telegram_web, vinted, wallapop
from .state import State

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Rome")
CAT_LABELS = {
    "cpu": "CPU",
    "mobo": "Scheda madre",
    "psu": "Alimentatore",
    "cooler": "Dissipatore",
    "ssd": "SSD 1TB",
    "case": "Case mesh",
    "gpu": "Scheda video",
    "bonus_am5": "Piano B AM5 (errore prezzo)",
}


def build_sources(cfg: dict, only: set[str] | None):
    flags = cfg.get("sources", {})
    candidates = [
        (telegram_web, True),
        (telegram_mtproto, telegram_mtproto.enabled()),
        (vinted, True),
        (wallapop, True),
        (ldlc, True),
        (mediaworld, True),
        (ebay, ebay.enabled()),
        (shops, bool(cfg.get("shop_urls"))),
    ]
    out = []
    for mod, available in candidates:
        if only and mod.NAME not in only:
            continue
        if not flags.get(mod.NAME, True):
            continue
        if not available:
            print(f"[{mod.NAME}] disattivato (mancano credenziali/URL)")
            continue
        out.append(mod)
    return out


def evaluate(
    listing,
    state: State | None = None,
    discount_ratio: float = 0.78,
    min_samples: int = 5,
    negotiate_margin: float = 0.0,
):
    p = listing.product
    if listing.price is None:
        return listing.coupon is not None, None, None, 0
    static_target = p.target(listing.condition)
    med, n_s = state.market_median(p.id, listing.condition, min_samples) if state else (None, 0)
    eff_target = static_target
    if static_target is not None and med is not None:
        eff_target = min(static_target, round(med * discount_ratio, 2))
    if eff_target is None or listing.price < p.min_price:
        return False, eff_target, med, n_s
    is_private = listing.source in ("Vinted", "Wallapop") or (listing.source == "eBay" and listing.condition == "used")
    max_alert_price = (
        round(eff_target * (1 + negotiate_margin), 2)
        if (is_private and negotiate_margin > 0)
        else eff_target
    )
    return listing.price <= max_alert_price, eff_target, med, n_s


def build_heartbeat(now: datetime, health: dict, products, state: State, cfg: dict) -> str:
    bought = cfg.get("bought_categories") or []
    min_s = int(cfg.get("notify", {}).get("market_min_samples", 5))
    lines = [f"🤖 PC Deal Bot attivo · {now:%d/%m %H:%M}"]
    if health:
        lines += [f"• {k}: {v}" for k, v in health.items()]

    # Riepilogo avanzamento build per categoria (esclude i bonus opzionali dal totale)
    by_cat: dict[str, list] = {}
    bonus_by_cat: dict[str, list] = {}
    for p in products:
        target_map = bonus_by_cat if p.optional else by_cat
        target_map.setdefault(p.category, []).append(p)

    lines += ["", f"🧩 Build: {len(bought)} comprate · {len(by_cat)} da prendere"]
    if bought:
        lines.append("✅ Comprate: " + ", ".join(CAT_LABELS.get(c, c) for c in bought))

    est_total = 0.0
    priced_cats = 0
    for cat, plist in by_cat.items():
        bests = [(state.best[p.id], p) for p in plist if p.id in state.best]
        label = CAT_LABELS.get(cat, cat)
        if bests:
            best_rec, best_p = min(bests, key=lambda x: x[0]["price"])
            est_total += best_rec["price"]
            priced_cats += 1
            med, _ = state.market_median(best_p.id, "used", min_s)
            if med is None:
                med, _ = state.market_median(best_p.id, "new", min_s)
            med_txt = f" · med. ~{med:.0f} €" if med is not None else ""
            lines.append(f"• {label}: min {best_rec['price']:.0f} € ({best_p.name} · {best_rec['source']}{med_txt})")
        else:
            lines.append(f"• {label}: nessun minimo registrato")
    if priced_cats:
        lines.append(f"💶 Stima residua (sui minimi visti, {priced_cats}/{len(by_cat)}): ~{est_total:.0f} €")
    for cat, plist in bonus_by_cat.items():
        bests = [(state.best[p.id], p) for p in plist if p.id in state.best]
        if bests:
            best_rec, best_p = min(bests, key=lambda x: x[0]["price"])
            label = CAT_LABELS.get(cat, cat)
            lines.append(f"🎲 {label}: min {best_rec['price']:.0f} € ({best_p.name} · {best_rec['source']})")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--state", default=str(ROOT / "state" / "state.json"))
    ap.add_argument("--dry-run", action="store_true", help="stampa a video, non invia e non salva lo stato")
    ap.add_argument("--test-notify", action="store_true", help="invia solo un messaggio di prova")
    ap.add_argument("--heartbeat", action="store_true", help="invia subito anche il riepilogo giornaliero")
    ap.add_argument("--only", default="", help="fonti da eseguire, separate da virgola")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    notifier = Notifier(dry_run=args.dry_run)
    if args.test_notify:
        notifier.send("✅ PC Deal Bot collegato correttamente a Telegram!")
        return

    products = load_products(cfg)
    state = State(Path(args.state))
    ncfg = cfg.get("notify", {})
    now = datetime.now(TZ)
    today = now.strftime("%Y-%m-%d")
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None

    listings, health = [], {}
    for mod in build_sources(cfg, only):
        try:
            found = mod.run(products, state, cfg)
            listings += found
            health[mod.NAME] = f"ok ({len(found)})"
            state.fail[mod.NAME] = 0
            print(f"[{mod.NAME}] {len(found)} annunci pertinenti")
        except Exception as e:
            health[mod.NAME] = f"KO: {str(e)[:120]}"
            state.fail[mod.NAME] = state.fail.get(mod.NAME, 0) + 1
            print(f"[{mod.NAME}] ERRORE: {e}")
            if args.dry_run:
                traceback.print_exc()
            if state.fail[mod.NAME] == ncfg.get("fail_alert_after", 6):
                notifier.send(f"⚠️ La fonte <b>{mod.NAME}</b> fallisce da {state.fail[mod.NAME]} esecuzioni: {str(e)[:200]}")

    sent = 0
    max_alerts = ncfg.get("max_alerts_per_run", 15)
    dedup_hours = ncfg.get("dedup_hours", 24)
    show_ex_vat = bool(ncfg.get("show_ex_vat", False))
    steal_ratio = float(ncfg.get("steal_ratio", 0.80))
    silent_good = bool(ncfg.get("silent_good_deals", True))
    market_disc = float(ncfg.get("market_discount_ratio", 0.78))
    market_min_s = int(ncfg.get("market_min_samples", 5))
    neg_margin = float(ncfg.get("negotiate_margin", 0.15))

    for l in listings:
        if l.price is not None and l.price >= l.product.min_price:
            state.record_market_sample(l.product.id, l.condition, f"{l.source}:{l.item_id}", l.price)

    for l in sorted(listings, key=lambda x: (x.price is None, x.price or 0)):
        if state.is_seen(l.key):
            continue
        state.mark_seen(l.key)
        ok, target, med, n_s = evaluate(l, state, market_disc, market_min_s, neg_margin)
        prev = None
        if l.price is not None and l.price >= l.product.min_price:
            prev = state.record_price(l.product.id, l.price, l.source, l.url, today)
        if ok and sent < max_alerts:
            is_private = l.source in ("Vinted", "Wallapop") or (l.source == "eBay" and l.condition == "used")
            if not is_private and state.is_recent_dup(
                l.product.id, l.condition, l.price, bool(l.coupon), cooldown_hours=dedup_hours
            ):
                continue
            if l.price is not None and target is not None:
                if l.price <= target * steal_ratio:
                    tier = "steal"
                elif l.price <= target:
                    tier = "good"
                else:
                    tier = "negotiate"
            else:
                tier = "good"
            msg, markup = format_alert(
                l,
                target,
                prev if prev and prev["price"] != l.price else None,
                show_ex_vat=show_ex_vat,
                tier=tier,
                market_med=med,
                market_n=n_s,
            )
            notifier.send(msg, reply_markup=markup, silent=(silent_good and tier in ("good", "negotiate") and l.price is not None))
            sent += 1
            if not is_private:
                state.record_alert(l.product.id, l.condition, l.price, bool(l.coupon))
    print(f"Totale annunci pertinenti: {len(listings)} · avvisi inviati: {sent}")

    hb = ncfg.get("heartbeat_hour")
    if args.heartbeat or (hb is not None and now.hour >= int(hb) and state.meta.get("heartbeat") != today):
        notifier.send(build_heartbeat(now, health, products, state, cfg))
        state.meta["heartbeat"] = today

    state.meta["last_run"] = now.isoformat(timespec="seconds")
    if not args.dry_run:
        state.save()


if __name__ == "__main__":
    main()
