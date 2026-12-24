"""DEV: whatever the receiver is trying out, shown as it comes (a table, a log), in The world outside.

An experiment on the receiver Pi (satellites heard, ships, channel 70 calls...) has no window of its own until it has
earned one. Until then a program there serves everything it has as JSON, <the background service's host>:8077/ :
{"feeds": [{"key", "title", "about", "columns": [...], "rows": [[...]...], "lines": ["..."] (newest first)}...]}, and the
DEV tile and window show it, whatever it is (one may also have "from", "to" and "lanes": a timeline of what ran when): a new experiment needs nothing new on the radio. It uses the 433 MHz
window's address (the setting background_url) with the port changed. Like that one it comes and goes, is in memory only, and is
no reason for the "something's wrong" light (LAN). Everything in it is text from outside: cut to size here, and never HTML.
"""
from __future__ import annotations

import time
import urllib.parse
from typing import Callable

from sleepradiopi.playback import radio433
from sleepradiopi.playback.aircraft import _get, base
from sleepradiopi.playback.conditions import Kept

PORT = 8077
EVERY_S = 20.0
OLD_S = 120.0
MOST_FEEDS, MOST_COLUMNS, MOST_ROWS, MOST_LINES = 16, 20, 200, 300
MOST_LANES, MOST_SPANS = 12, 300
CELL, LINE, ABOUT = 60, 400, 600


def where(address: str) -> str | None:
    """The background service's address -> where the experiments are (the same host, port 8077), or None."""
    b = base(address)
    if b is None:
        return None
    u = urllib.parse.urlparse(b)
    host = f"[{u.hostname}]" if ":" in (u.hostname or "") else u.hostname
    return f"{u.scheme}://{host}:{PORT}"


def cell(v: object) -> str | int | float | None:
    return v if v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) else str(v)[:CELL]


def lane(x: object) -> dict | None:
    """One lane of a timeline: {"name", "on" (now), "note", "spans": [[from, to, words, something came of it]...]}, times in seconds."""
    if not isinstance(x, dict) or not isinstance(x.get("name"), str):
        return None
    spans = [[s[0], s[1], str(s[2] or "")[:CELL], bool(s[3])] for s in x.get("spans") or []
             if isinstance(s, list) and len(s) >= 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in s[:2])]
    return {"name": x["name"][:CELL], "on": x.get("on") is True, "note": str(x.get("note") or "")[:120], "spans": spans[-MOST_SPANS:]}


def clean(f: object) -> dict | None:
    """One feed as it came -> what's kept of it (None: it isn't one)."""
    if not isinstance(f, dict) or not isinstance(f.get("key"), str) or not f["key"]:
        return None
    cols = [str(c)[:CELL] for c in f.get("columns") or []][:MOST_COLUMNS]
    rows = [[cell(v) for v in r[:len(cols)]] for r in f.get("rows") or [] if isinstance(r, list)][:MOST_ROWS]
    t0, t1 = f.get("from"), f.get("to")
    lanes = [q for q in (lane(x) for x in f.get("lanes") or []) if q][:MOST_LANES] if isinstance(t0, (int, float)) and isinstance(t1, (int, float)) and t1 > t0 else []
    return {**({"from": t0, "to": t1, "lanes": lanes} if lanes else {}), "key": f["key"][:20], "title": str(f.get("title") or f["key"])[:24], "about": str(f.get("about") or "")[:ABOUT],
            "columns": cols, "rows": rows, "lines": [str(x)[:LINE] for x in f.get("lines") or []][:MOST_LINES]}


class DevFeeds(Kept):
    """{"feeds": [...], "t"}"""
    EVERY_S, RETRY_S, OLD_S = EVERY_S, EVERY_S, OLD_S
    NAME = "the receiver's experiments"
    LAN = True

    def __init__(self, get: Callable = _get, clock: Callable[[], float] = time.time, address: Callable[[], str] = lambda: radio433.ADDRESS) -> None:
        super().__init__(get, clock)
        self._address = address

    def _fetch(self) -> dict:
        url = where(self._address())
        if not url:
            raise ValueError("no address")
        d = self._get(url + "/")
        if not isinstance(d, dict) or not isinstance(d.get("feeds"), list):
            raise ValueError("no feeds")
        return {"feeds": [f for f in (clean(x) for x in d["feeds"][:MOST_FEEDS]) if f]}

    def fetch(self) -> dict | None:
        had = super().fetch()
        if had is not None and self is devfeeds:
            from sleepradiopi.playback import sats, ships
            ships.ships.take(had["feeds"])           # (some of them have windows of their own)
            sats.sats.take(had["feeds"])
        return had

    def wanted(self) -> bool:
        return where(self._address()) is not None

    def refresh(self) -> None:
        if self.wanted():
            super().refresh()

    def status(self, refresh: bool = True, old_ok: bool = False) -> dict | None:
        return super().status(refresh, False) if self.wanted() else None      # (never "old": it just goes)

    def forget(self) -> None:
        with self._lock:
            self._had, self._tried = None, 0.0

    def _says(self, had: dict) -> str:
        return "The receiver's experiments: " + (", ".join(f["title"] for f in had["feeds"]) or "none") + "."


def tile(had: dict | None) -> list[dict]:
    """The DEV tile for The world outside: there only while the receiver has something to show."""
    if not had or not had["feeds"]:
        return []
    n = len(had["feeds"])
    return [{"key": "dev", "title": "DEV", "value": str(n), "state": "good", "sub": ", ".join(f["title"].lower() for f in had["feeds"])[:80], "says": had["says"]}]


devfeeds = DevFeeds()
