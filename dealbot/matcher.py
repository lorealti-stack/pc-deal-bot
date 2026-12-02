"""Prodotti, prezzi e logica di matching sui titoli."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Prezzo: "249.99€", "1.299,00 €", "€ 85", "85 euro", "85,90€"
_NUM = r"\d{1,3}(?:[.\s]\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(
    rf"(?<![\w.,\-−–])({_NUM})\s?(?:€|eur\b|euro\b)|(?<![\-−–])€\s?({_NUM})",
    re.IGNORECASE,
)
COUPON_RE = re.compile(
    r"(?:codice(?:\s+sconto)?|coupon|promo\s?code|code)\s*[:\-–]?\s*[\"'«]?([A-Z0-9][A-Z0-9_-]{3,19})\b",
    re.IGNORECASE,
)
USED_RE = re.compile(r"\b(usat[oa]|ricondizionat[oa]|refurbished|seconda mano|warehouse|amazon second)\b", re.I)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip().lower()


def parse_price(raw: str) -> float | None:
    s = raw.replace(" ", "").replace("\u00a0", "")
    if "," in s and "." in s:          # 1.234,56
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:                     # 85,90
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):  # 1.299
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def find_prices(text: str) -> list[float]:
    out = []
    for m in PRICE_RE.finditer(text or ""):
        p = parse_price(m.group(1) or m.group(2))
        if p is not None and p > 0:
            out.append(p)
    return out


def find_coupon(text: str) -> str | None:
    for m in COUPON_RE.finditer(text or ""):
        code = m.group(1)
        # deve contenere almeno una lettera maiuscola o cifra "da codice", non parole comuni
        if any(c.isdigit() for c in code) or code.isupper():
            return code
    return None


def _compile(patterns) -> list[re.Pattern]:
    return [re.compile(p, re.IGNORECASE) for p in (patterns or [])]


@dataclass
class Product:
    id: str
    name: str
    category: str
    match_any: list[re.Pattern]
    match_all: list[re.Pattern] = field(default_factory=list)
    exclude: list[re.Pattern] = field(default_factory=list)
    max_new: float | None = None
    max_used: float | None = None
    min_price: float = 0
    queries: list[str] = field(default_factory=list)
    vinted: bool = True
    ebay: bool = True
    wallapop: bool = True
    ldlc: bool = True
    mediaworld: bool = True
    optional: bool = False
    global_exclude: list[re.Pattern] = field(default_factory=list)

    def matches(self, text: str) -> bool:
        t = normalize(text)
        if not any(p.search(t) for p in self.match_any):
            return False
        if not all(p.search(t) for p in self.match_all):
            return False
        return not any(p.search(t) for p in self.exclude)

    def is_excluded_description(self, text: str) -> bool:
        t = normalize(text)
        return any(p.search(t) for p in self.global_exclude)

    def target(self, condition: str) -> float | None:
        if condition == "used":
            return self.max_used if self.max_used is not None else self.max_new
        return self.max_new

    @property
    def search_ceiling(self) -> float | None:
        vals = [v for v in (self.max_new, self.max_used) if v is not None]
        return max(vals) if vals else None


def load_products(cfg: dict) -> list[Product]:
    cats = cfg.get("categories", {})
    global_excl = cfg.get("global_exclude", [])
    compiled_global = _compile(global_excl)
    bought_cats = set(cfg.get("bought_categories") or [])
    products = []
    for p in cfg.get("products", []):
        if p.get("bought") or p["category"] in bought_cats:
            continue
        cat = cats.get(p["category"], {})
        products.append(Product(
            id=p["id"],
            name=p["name"],
            category=p["category"],
            match_any=_compile(p["match_any"]),
            match_all=_compile(p.get("match_all")),
            exclude=_compile(global_excl + cat.get("exclude", []) + p.get("exclude", [])),
            max_new=p.get("max_new"),
            max_used=p.get("max_used"),
            min_price=p.get("min_price", cat.get("min_price", 0)),
            queries=p.get("queries") or [p["name"]],
            vinted=p.get("vinted", True),
            ebay=p.get("ebay", True),
            wallapop=p.get("wallapop", True),
            ldlc=p.get("ldlc", True),
            mediaworld=p.get("mediaworld", True),
            optional=bool(p.get("optional", False)),
            global_exclude=compiled_global,
        ))
    return products


def match_products(products: list[Product], text: str) -> list[Product]:
    return [p for p in products if p.matches(text)]
