"""Satellites, from the receiver's roll-call (receiver/experiments): the passes to come, the ones listened to, and who was heard through them.

Made from three of the DEV window's feeds ("next", "sats" and "heard"), as devfeeds hands them over: nobody is asked for anything more, and
nothing is kept on the card. The receiver works out the orbits; a pass comes with its track across the sky (degrees up and bearing, eight places
evenly in time). The tile and the window are there only while the receiver gives passes with tracks.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
from typing import Callable

from sleepradiopi.audio import ft8

WHAT = {"RS-44": "Amateur relay: voice, Morse and FT4", "SO-50": "Amateur FM voice repeater", "AO-73 FUNcube": "Amateur relay and school beacon", "FO-29": "Amateur relay: voice and Morse",
        "AO-7": "Amateur relay, launched in 1974", "JO-97": "Amateur relay and beacon", "AO-91": "Amateur FM voice repeater", "ISS": "Space station: amateur voice repeater",
        "Meteor M2-3": "Weather satellite", "Meteor M2-4": "Weather satellite"}
MOST_PAST, MOST_MESSAGES = 100, 40
RESULT = {"HEARD": "heard", "maybe": "maybe", "no": "no", "not run": "missed"}
# How callsigns begin, by country: those likely through an amateur satellite from Europe. The longest that fits wins; none: no country is said.
PREFIXES = {
    "England": "G M 2E", "Scotland": "GM MM 2M GS MS", "Wales": "GW MW 2W GC MC", "Northern Ireland": "GI MI 2I GN MN", "Isle of Man": "GD MD 2D", "Jersey": "GJ MJ", "Guernsey": "GU MU", "Ireland": "EI EJ",
    "Netherlands": "PA PB PC PD PE PF PG PH PI", "Belgium": "ON OO OP OQ OR OS OT", "Luxembourg": "LX", "France": "F TM", "Corsica": "TK", "Germany": "DA DB DC DD DE DF DG DH DI DJ DK DL DM DN DO DP DQ DR",
    "Switzerland": "HB", "Liechtenstein": "HB0", "Austria": "OE", "Italy": "I", "Sardinia": "IS IM", "Spain": "EA EB EC ED EE EF EG EH", "Balearic Islands": "EA6 EB6 EC6", "Canary Islands": "EA8 EB8 EC8",
    "Portugal": "CT CR CS CQ", "Madeira": "CT3 CR3", "Azores": "CU", "Denmark": "OU OV OW OX5 OZ 5P 5Q", "Faroe Islands": "OY", "Greenland": "OX", "Norway": "LA LB LC LG LJ LN", "Svalbard": "JW",
    "Sweden": "SA SB SC SD SE SF SG SH SI SJ SK SL SM 7S 8S", "Finland": "OF OG OH OI", "Iceland": "TF", "Estonia": "ES", "Latvia": "YL", "Lithuania": "LY", "Poland": "SN SO SP SQ SR 3Z HF",
    "Czechia": "OK OL", "Slovakia": "OM", "Hungary": "HA HG", "Romania": "YO YP YQ YR", "Bulgaria": "LZ", "Serbia": "YT YU", "Croatia": "9A", "Slovenia": "S5", "Bosnia": "E7", "Montenegro": "4O", "North Macedonia": "Z3",
    "Albania": "ZA", "Greece": "SV SW SX SY SZ J4", "Cyprus": "5B C4 P3", "Malta": "9H", "Turkey": "TA TB TC YM", "Ukraine": "UR US UT UU UV UW UX UY UZ EM EN EO", "Belarus": "EU EV EW", "Moldova": "ER",
    "Russia": "R UA UB UC UD UE UF UG UH UI", "Georgia": "4L", "Armenia": "EK", "Azerbaijan": "4J 4K", "Kazakhstan": "UN UO UP UQ", "Israel": "4X 4Z", "Morocco": "CN", "Algeria": "7X", "Tunisia": "3V", "Egypt": "SU",
    "USA": "K W N AA AB AC AD AE AF AG AI AJ AK", "Canada": "VE VA VO VY", "Japan": "JA JE JF JG JH JI JJ JK JL JM JN JO JP JQ JR", "India": "VU", "Brazil": "PP PQ PR PS PT PU PY"}
PREFIX = {p: name for name, ps in PREFIXES.items() for p in ps.split()}


def country(call: str) -> str | None:
    """PA5MB -> "Netherlands". Of a call with strokes, the part before the first that is a prefix (F/G0ABC is in France)."""
    parts = [p for p in call.upper().split("/") if p]
    c = parts[0] if parts else ""
    return next((PREFIX[c[:n]] for n in (3, 2, 1) if len(c) >= n and c[:n] in PREFIX), None)


def track(text: object) -> list:
    """"11 208;16 220;..." -> [[degrees up, bearing]...]; [] if it isn't one."""
    out = []
    for p in str(text or "").split(";"):
        m = re.fullmatch(r"(\d{1,2}) (\d{1,3})", p.strip())
        if not m or int(m[1]) > 90 or int(m[2]) > 360:
            return []
        out.append([int(m[1]), int(m[2]) % 360])
    return out if len(out) > 2 else []


def when(text: object, now: float) -> float | None:
    """"24/12 08:42" or "24/12 08:42:10", UTC -> the time, in whichever year puts it nearest now."""
    m = re.fullmatch(r"(\d\d)/(\d\d) (\d\d):(\d\d)(?::(\d\d))?", str(text or ""))
    if not m:
        return None
    d, mo, h, mi, sec = (int(g or 0) for g in m.groups())
    year, found = time.gmtime(now).tm_year, []
    for y in (year - 1, year, year + 1):
        try:
            found.append(dt.datetime(y, mo, d, h, mi, sec, tzinfo=dt.timezone.utc).timestamp())
        except ValueError:
            pass
    return min(found, key=lambda t: abs(t - now), default=None)


def place(tr: list, part: float) -> list | None:
    """Where on its track a pass is, `part` (0 to 1) of the way through it."""
    if not tr or not 0 <= part <= 1:
        return None
    i = min(len(tr) - 2, int(part * (len(tr) - 1)))
    f, (e0, a0), (e1, a1) = part * (len(tr) - 1) - i, tr[i], tr[i + 1]
    return [round(e0 + (e1 - e0) * f), round(a0 + ((a1 - a0 + 180) % 360 - 180) * f) % 360]


def _rows(f: dict | None) -> list[dict]:
    return [dict(zip(f["columns"], r)) for r in f["rows"]] if f else []


def _num(v: object) -> float | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class Sats:
    """The last picture."""

    def __init__(self, clock: Callable[[], float] = time.time, home: Callable[[], str] = lambda: ft8.HOME) -> None:
        self._clock, self._home = clock, home
        self._lock = threading.Lock()
        self._had: dict | None = None

    def take(self, feeds: list | None) -> None:
        """The receiver's feeds as they've just come (None: it doesn't answer, or has been forgotten)."""
        by = {f.get("key"): f for f in feeds or []}
        if "track" not in (by.get("next") or {}).get("columns", []):      # (a receiver from before there were tracks: the DEV window has what it gives)
            with self._lock:
                self._had = None
            return
        now = self._clock()
        had = {"coming": self._coming(by["next"], now), "past": self._past(by.get("sats"), now), **self._heard(by.get("heard"))}
        for p in had["past"]:
            p["messages"] = sum(m["sat"] == p["sat"] and p["start"] - 60 <= m["t"] <= p["end"] + 120 for m in had["all"])
        with self._lock:
            self._had = had

    @staticmethod
    def _coming(f: dict, now: float) -> list[dict]:
        out = []
        for r in _rows(f):
            a = when(r.get("starts UTC"), now)
            m = re.fullmatch(r"(\d\d):(\d\d)(?::(\d\d))?", str(r.get("ends") or ""))
            if a is None or not m or not r.get("satellite"):
                continue
            b = a - a % 86400 + int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0)
            out.append({"sat": str(r["satellite"]), "what": WHAT.get(r["satellite"]), "start": a, "end": b if b > a else b + 86400, "top": _num(r.get("top deg")) or 0,
                        "listen": r.get("listening") if r.get("listening") in ("yes", "recorded") else "no", "track": track(r.get("track"))})
        return sorted(out, key=lambda p: p["start"])

    @staticmethod
    def _past(f: dict | None, now: float) -> list[dict]:
        out, lines = [], (f or {}).get("lines") or []
        for i, r in enumerate(_rows(f)[:MOST_PAST]):
            a = when(r.get("UTC"), now)
            if a is None or not r.get("satellite"):
                continue
            strip = re.search(r"\|(.*)\|", lines[i]) if i < len(lines) and lines[i].startswith(f"{r['UTC']} {r['satellite']}") else None
            up, deg = _num(r.get("at deg up")), _num(r.get("bearing"))
            out.append({"sat": str(r["satellite"]), "what": WHAT.get(r["satellite"]), "start": a, "end": a + (_num(r.get("listened s")) or 0), "top": _num(r.get("top deg")) or 0,
                        "result": RESULT.get(r.get("heard"), "missed"), "db": _num(r.get("dB")), "secs": _num(r.get("for s")), "best": [up, deg] if up is not None and deg is not None else None,
                        "cut": r.get("cut") == "yes", "track": track(r.get("track")), "strip": strip[1] if strip else ""})
        for p in out:
            same = [q for q in out if q["sat"] == p["sat"] and q["result"] != "missed"]
            p["score"] = [sum(q["result"] == "heard" for q in same), len(same)]
        return out

    def _heard(self, f: dict | None) -> dict:
        msgs, who = [], {}
        for r in _rows(f):
            try:
                t = dt.datetime.fromisoformat(str(r.get("UTC"))).replace(tzinfo=dt.timezone.utc).timestamp()
            except ValueError:
                continue
            text = str(r.get("message") or "")
            msgs.append({"t": t, "sat": str(r.get("satellite") or ""), "mode": r.get("mode"), "text": text})
            call, grid, _ = ft8.who(text)
            if not call:
                continue
            w = who.setdefault(call, {"call": call, "country": country(call), "grid": None, "n": 0, "t": 0.0, "sat": ""})
            w["n"] += 1
            w["grid"] = w["grid"] or grid
            if t > w["t"]:
                w.update(t=t, sat=msgs[-1]["sat"])
        home = self._home()
        for w in who.values():
            if home and w["grid"]:
                w["km"], w["deg"] = ft8.path(home, w["grid"])
        return {"all": msgs, "stations": sorted(who.values(), key=lambda w: -w["t"]), "home": list(ft8.locate(home)) if home else None}

    def status(self) -> dict | None:
        """{"coming": [passes, soonest first, each with "in_min" and, if it's up now, "at"], "past": [newest first], "stations", "home" (the middle of the
        radio's locator square: the centre of the stations' map), "messages"}, or None."""
        with self._lock:
            had, now = self._had, self._clock()
        if had is None:
            return None
        coming = []
        for p in had["coming"]:
            if p["end"] <= now:
                continue
            on = p["start"] <= now
            coming.append({**p, "in_min": 0 if on else max(1, round((p["start"] - now) / 60)), "at": place(p["track"], (now - p["start"]) / (p["end"] - p["start"])) if on else None})
        return {"coming": coming, "past": had["past"], "stations": had["stations"], "home": had["home"], "messages": had["all"][:MOST_MESSAGES]}


def pick(coming: list[dict]) -> dict | None:
    """The pass a tile speaks of: the next to be listened to; if none will be, the next."""
    return next((p for p in coming if p["listen"] != "no"), coming[0] if coming else None)


def tile(had: dict | None) -> list[dict]:
    """The Satellites tile for The world outside: there only while the receiver gives passes."""
    if not had:
        return []
    p = pick(had["coming"])
    if p is None:
        return [{"key": "sats", "title": "Satellites", "value": "–", "state": "quiet", "sub": "no passes to come", "says": "No good satellite passes in the next day."}]
    m = p["in_min"]
    wait = "now" if not m else f"{m} min" if m < 100 else f"{round(m / 60)} h"
    return [{"key": "sats", "title": "Satellites", "value": wait, "state": "good" if not m else "quiet", "sub": f"{p['sat']}, {p['top']:g}° up",
             "says": f"{p['sat']} is {'passing now' if not m else 'next, in ' + wait}, {p['top']:g} degrees up at its highest. (your receiver's satellite roll-call)"}]


sats = Sats()
