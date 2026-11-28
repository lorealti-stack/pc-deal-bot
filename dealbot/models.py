from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .matcher import Product


@dataclass
class Listing:
    source: str            # es. "vinted", "ebay", "telegram:@canale", "shop:MediaWorld"
    item_id: str           # id univoco nella fonte
    title: str
    url: str
    product: Product
    price: float | None    # prezzo totale stimato in EUR (None = solo coupon)
    condition: str = "new"  # "new" | "used"
    coupon: str | None = None
    note: str = ""
    post_url: str = ""

    @property
    def key(self) -> str:
        price = f"{self.price:.2f}" if self.price is not None else "na"
        raw = f"{self.source}|{self.item_id}|{self.product.id}|{price}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]
