import random
import time

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


class BlockedError(RuntimeError):
    """La fonte ha risposto con un blocco anti-bot/403: non lo aggiriamo, la saltiamo."""


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9,en;q=0.6"})
    return s


def get(s: requests.Session, url: str, **kw) -> requests.Response:
    r = s.get(url, timeout=25, **kw)
    if r.status_code in (401, 403, 429) or "Just a moment..." in r.text[:3000]:
        raise BlockedError(f"{r.status_code} su {url.split('?')[0]}")
    r.raise_for_status()
    return r


def polite_pause(a: float = 1.5, b: float = 3.5) -> None:
    time.sleep(random.uniform(a, b))
