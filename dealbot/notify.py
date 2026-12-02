import html
import os

import requests

STORE_RULES = (
    ("amazon.it", "Amazon IT"),
    ("amazon.de", "Amazon DE"),
    ("amazon.es", "Amazon ES"),
    ("amazon.fr", "Amazon FR"),
    ("amzlink.to", "Amazon"),
    ("amzn.to", "Amazon"),
    ("link.amazon", "Amazon"),
    ("amazon.", "Amazon"),
    ("mediaworld.it", "MediaWorld"),
    ("unieuro.it", "Unieuro"),
    ("euronics.it", "Euronics"),
    ("ldlc.com", "LDLC"),
    ("aliexpress.", "AliExpress"),
    ("s.click.aliexpress", "AliExpress"),
    ("vinted.", "Vinted"),
    ("wallapop.", "Wallapop"),
    ("ebay.", "eBay"),
    ("subito.it", "Subito"),
    ("bpm-power.", "BPM Power"),
    ("redgaming.", "RedGaming"),
    ("drako.it", "Drako"),
)


def _fmt_eur(v: float) -> str:
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def detect_store(url: str, source: str) -> str:
    u = (url or "").lower()
    for needle, label in STORE_RULES:
        if needle in u:
            return label
    return source


def format_alert(
    listing,
    target,
    prev_best,
    show_ex_vat: bool = False,
    tier: str = "good",
    market_med: float | None = None,
    market_n: int = 0,
) -> tuple[str, dict | None]:
    e = html.escape
    p = listing.product
    cond = "Usato" if listing.condition == "used" else "Nuovo"
    store = detect_store(listing.url, listing.source)
    is_private = listing.source in ("Vinted", "Wallapop") or (listing.source == "eBay" and listing.condition == "used")
    if listing.price is not None:
        if tier == "steal":
            badge = "🚨 <b>AFFARE ASSURDO!</b>\n🔥"
        elif tier == "negotiate":
            badge = "🤝 <b>TRATTABILE (fai offerta)</b>\n💬"
        else:
            badge = "👍 <b>Offerta discreta</b>\n💡"
        if p.optional:
            badge = "🎲 <b>PIANO B (ERRORE PREZZO)</b>\n" + badge
        head = f"{badge} <b>{e(p.name)}</b> a <b>{_fmt_eur(listing.price)}</b>"
        if show_ex_vat and listing.condition == "new":
            head += f" (~{_fmt_eur(listing.price / 1.22)} netto IVA)"
        if tier == "negotiate" and target:
            offer = max(p.min_price, round((target * 0.88) / 5) * 5)
            if offer >= min(target, listing.price):
                offer = max(p.min_price, round(min(target, listing.price) - 5, 2))
            head += f"\n🤝 Offri ~{_fmt_eur(offer)} · 🛑 <b>Non superare {_fmt_eur(target)}</b> (sopra non prendere!)"
        elif target:
            saving = target - listing.price
            head += f"\n🎯 soglia ≤ {_fmt_eur(target)} (−{_fmt_eur(saving)})"
            if is_private:
                if tier == "good":
                    offer = max(p.min_price, round((min(listing.price * 0.90, target * 0.88)) / 5) * 5)
                    if offer < listing.price:
                        head += f"\n🤝 Prova a offrire ~{_fmt_eur(offer)} · 🛑 Max consigliato: {_fmt_eur(target)}"
                elif tier == "steal":
                    head += f"\n⚡ Prezzo top (🛑 max consigliato: {_fmt_eur(target)})"
    else:
        head = f"🎟 <b>Codice sconto per {e(p.name)}</b>"

    via = f" (via {e(listing.source)})" if store.lower() not in listing.source.lower() else ""
    lines = [head, f"🏪 {cond} · {e(store)}{via}", f"📝 {e(listing.title[:200])}"]
    if listing.coupon:
        lines.append(f"🎟 Codice: <code>{e(listing.coupon)}</code>")
    if listing.note:
        lines.append(f"ℹ️ {e(listing.note)}")
    if market_med is not None and listing.price is not None and market_med > listing.price:
        pct = round((1 - listing.price / market_med) * 100)
        margin = market_med - listing.price
        lines.append(f"📊 Mercato osservato: ~{_fmt_eur(market_med)} ({market_n} annunci · −{pct}% / margine ~{_fmt_eur(margin)})")
    if prev_best:
        lines.append(f"📉 Minimo visto prima: {_fmt_eur(prev_best['price'])} ({e(prev_best['source'])}, {prev_best['date']})")
    lines.append(f'🔗 <a href="{e(listing.url, quote=True)}">Apri offerta ({e(store)})</a>')
    has_post = bool(listing.post_url and listing.post_url != listing.url)
    if has_post:
        lines.append(f'📢 <a href="{e(listing.post_url, quote=True)}">Post originale</a>')
    lines.append("⚠️ Leggi SEMPRE tutta la descrizione (difetti, pin, ventole, accessori) e verifica venditore/feedback prima di pagare.")

    buttons = []
    if (listing.url or "").startswith("http"):
        buttons.append({"text": f"🛒 Apri offerta ({store})", "url": listing.url})
    if has_post and listing.post_url.startswith("http"):
        buttons.append({"text": "📢 Post originale", "url": listing.post_url})
    reply_markup = {"inline_keyboard": [buttons]} if buttons else None
    return "\n".join(lines), reply_markup


class Notifier:
    def __init__(self, dry_run: bool = False):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
        self.dry_run = dry_run or not (self.token and self.chat_id)

    def send(self, text: str, reply_markup: dict | None = None, silent: bool = False) -> None:
        if self.dry_run:
            btns = ""
            if reply_markup and reply_markup.get("inline_keyboard"):
                lbls = [f"[{b['text']} -> {b['url']}]" for row in reply_markup["inline_keyboard"] for b in row]
                btns = "\n[Bottoni] " + " | ".join(lbls)
            tag = " (SILENZIOSO)" if silent else ""
            print(f"\n----- [DRY-RUN{tag}] messaggio -----\n" + text + btns + "\n-------------------------------")
            return
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        if silent:
            payload["disable_notification"] = True
        if reply_markup:
            payload["reply_markup"] = reply_markup
        r = requests.post(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            json=payload,
            timeout=20,
        )
        if not r.ok:
            print(f"[notify] errore Telegram {r.status_code}: {r.text[:200]}")
