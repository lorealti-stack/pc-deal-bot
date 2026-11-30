import json
import statistics
import time
from pathlib import Path

KEEP_SECONDS = 30 * 24 * 3600
DEDUP_KEEP_SECONDS = 7 * 24 * 3600
MAX_MARKET_SAMPLES = 60


class State:
    def __init__(self, path: Path):
        self.path = path
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        self.seen: dict = data.get("seen", {})
        self.tg_last: dict = data.get("tg_last", {})
        self.best: dict = data.get("best", {})
        self.fail: dict = data.get("fail", {})
        self.meta: dict = data.get("meta", {})
        self.recent_alerts: dict = data.get("recent_alerts", {})
        self.market: dict = data.get("market", {})

    def is_seen(self, key: str) -> bool:
        return key in self.seen

    def mark_seen(self, key: str) -> None:
        self.seen[key] = int(time.time())

    def is_recent_dup(
        self,
        product_id: str,
        condition: str,
        price: float | None,
        has_coupon: bool,
        cooldown_hours: float = 24,
        min_drop: float = 5.0,
    ) -> bool:
        key = f"{product_id}|{condition}"
        prev = self.recent_alerts.get(key)
        if not prev:
            return False
        if time.time() - prev.get("ts", 0) > cooldown_hours * 3600:
            return False
        if has_coupon and not prev.get("has_coupon"):
            return False
        prev_p = prev.get("price")
        if price is not None and prev_p is not None and price <= prev_p - min_drop:
            return False
        return True

    def record_alert(self, product_id: str, condition: str, price: float | None, has_coupon: bool) -> None:
        key = f"{product_id}|{condition}"
        prev = self.recent_alerts.get(key)
        best_p = price
        if prev and prev.get("price") is not None and price is not None:
            best_p = min(prev["price"], price)
        self.recent_alerts[key] = {
            "price": best_p,
            "ts": int(time.time()),
            "has_coupon": bool(has_coupon or (prev and prev.get("has_coupon"))),
        }

    def record_price(self, product_id: str, price: float, source: str, url: str, date: str) -> dict | None:
        """Aggiorna il minimo visto. Ritorna il minimo precedente."""
        prev = self.best.get(product_id)
        if prev is None or price < prev["price"]:
            self.best[product_id] = {"price": price, "source": source, "url": url, "date": date}
        return prev

    def record_market_sample(self, product_id: str, condition: str, sample_id: str, price: float) -> None:
        """Registra un prezzo osservato per calcolare la mediana reale di mercato."""
        key = f"{product_id}|{condition}"
        bucket = self.market.setdefault(key, {})
        bucket[sample_id] = {"p": round(float(price), 2), "ts": int(time.time())}

    def market_median(self, product_id: str, condition: str, min_samples: int = 5) -> tuple[float | None, int]:
        """Ritorna (mediana, n_campioni) degli ultimi 30 giorni se ci sono abbastanza annunci."""
        bucket = self.market.get(f"{product_id}|{condition}", {})
        cutoff = time.time() - KEEP_SECONDS
        prices = [
            float(v["p"])
            for v in bucket.values()
            if isinstance(v, dict) and v.get("ts", 0) >= cutoff and isinstance(v.get("p"), (int, float)) and v["p"] > 0
        ]
        if len(prices) < min_samples:
            return None, len(prices)
        return round(float(statistics.median(prices)), 2), len(prices)

    def save(self) -> None:
        now = time.time()
        cutoff = now - KEEP_SECONDS
        dedup_cutoff = now - DEDUP_KEEP_SECONDS
        self.seen = {k: v for k, v in self.seen.items() if v >= cutoff}
        self.recent_alerts = {k: v for k, v in self.recent_alerts.items() if v.get("ts", 0) >= dedup_cutoff}
        cleaned_market = {}
        for key, bucket in self.market.items():
            if not isinstance(bucket, dict):
                continue
            fresh = sorted(
                ((sid, rec) for sid, rec in bucket.items() if isinstance(rec, dict) and rec.get("ts", 0) >= cutoff),
                key=lambda x: x[1].get("ts", 0),
                reverse=True,
            )[:MAX_MARKET_SAMPLES]
            if fresh:
                cleaned_market[key] = dict(fresh)
        self.market = cleaned_market
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({
            "seen": self.seen, "tg_last": self.tg_last, "best": self.best,
            "fail": self.fail, "meta": self.meta, "recent_alerts": self.recent_alerts,
            "market": self.market,
        }, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
