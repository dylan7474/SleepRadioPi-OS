"""What the experiments share: this computer's settings, orbits and Doppler, the VHF dongle, and who has asked for it when.

Settings: /etc/sleepradio-experiments/settings.json (see settings.example.json). They say where the aerial is, so they stay on
the receiver. What the experiments keep is in /var/lib/sleepradio-experiments.
"""
import datetime as dt
import glob
import json
import math
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request

import numpy as np

SETTINGS = os.environ.get("SLEEPRADIO_SETTINGS", "/etc/sleepradio-experiments/settings.json")
DATA = os.environ.get("SLEEPRADIO_DATA", "/var/lib/sleepradio-experiments")
RUN = os.environ.get("SLEEPRADIO_RUN", "/run")
DEFAULTS = {"lat": None, "lon": None, "alt_km": 0.0, "device": "0", "ppm": 0, "gain": 40.2, "background": "http://127.0.0.1:8076",
            "receiver": "http://127.0.0.1:8074", "second_receiver": None, "ships": True, "rollcall_until": None, "keep_days": 30}
C = 299792.458


def settings(path: str | None = None) -> dict:
    try:
        with open(path or SETTINGS) as f:
            s = {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError) as e:
        raise SystemExit(f"no settings: {e} (copy settings.example.json there, and say where the aerial is)") from None
    if not isinstance(s["lat"], (int, float)) or not isinstance(s["lon"], (int, float)):
        raise SystemExit(f"{path or SETTINGS}: lat and lon must say where the aerial is")
    return s


S = settings()
LAT, LON, ALT = math.radians(S["lat"]), math.radians(S["lon"]), S["alt_km"]


def utc() -> dt.datetime:
    """Now, UTC, with no zone on it (as every time in here is)."""
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def folder(*names: str) -> str:
    p = os.path.join(DATA, *names)
    os.makedirs(p, exist_ok=True)
    return p


# ---- the background service (it owns the dongle when nobody is listening), and who has asked for the dongle when

def ask(path: str, base: str = "background", post: bool = False) -> dict:
    """A service's JSON; {"error": ...} if it doesn't answer."""
    try:
        r = urllib.request.Request(S[base].rstrip("/") + path, data=b"" if post else None)
        return json.load(urllib.request.urlopen(r, timeout=15 if post else 8))
    except (OSError, ValueError) as e:
        return {"error": str(e)}


def borrow(path: str) -> bool:
    return bool(ask(path, post=True).get("ok"))


WINDOWS: list = []


def balloon_hours(before: int = 2, after: int = 1) -> list:
    """The weather balloons' hours, as the background service has them (minutes of the day; one over midnight is two)."""
    global WINDOWS
    w = ask("/status").get("sonde_windows_utc")
    if w is not None:                                              # (not answering: as they last were)
        WINDOWS = [[int(h) * 60 + int(m) for h, m in (x.split(":") for x in s.split("-"))] for s in w]
    out = []
    for a, b in WINDOWS:
        a, b = (a - before) % 1440, (b + after) % 1440
        out += [(a, b)] if a <= b else [(a, 1440), (0, b)]
    return out


def in_hours(t: dt.datetime, hours: list) -> bool:
    return any(a <= t.hour * 60 + t.minute < b for a, b in hours)


def claim(name: str, start: dt.datetime | None = None, end: dt.datetime | None = None, what: str = "") -> None:
    """Say when `name` next wants the dongle, for the others to keep out of its way (no times: it wants nothing for now).
    It's in /run/sleepradio-NAME, which systemd makes for the service and removes when that ends: no stale claims."""
    p = f"{RUN}/sleepradio-{name}"
    if not os.path.isdir(p):
        return                                                     # (run by hand, not as the service)
    with open(p + "/claim.new", "w") as f:
        json.dump({"name": name, "from": start and start.isoformat(), "to": end and end.isoformat(), "what": what}, f)
    os.replace(p + "/claim.new", p + "/claim.json")


def claims(but: str = "") -> list:
    """The others' claims, soonest first: [(start, end, what)]. One that has started counts until its owner makes another."""
    out = []
    for p in glob.glob(f"{RUN}/sleepradio-*/claim.json"):
        try:
            with open(p) as f:
                c = json.load(f)
            if c["name"] != but and c["from"]:
                out.append((dt.datetime.fromisoformat(c["from"]), dt.datetime.fromisoformat(c["to"]), c["what"]))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out)


class Dongle:
    """The VHF dongle's samples, borrowed until `end`. It waits for whoever is listening to finish; then a radio that asks is
    told to try later."""

    def __init__(s, tune, fs, end, wait=True):
        s.p = None
        s.t0 = None
        s.cut = False
        s.end = end
        left = lambda: (end - utc()).total_seconds()
        while ask("/status").get("borrowed_s") or not borrow(f"/borrow?s={max(1, left() + 15):.0f}&keep=a+satellite+pass"):
            if not wait or left() < 60:
                return
            time.sleep(4)
        time.sleep(.5)
        s.p = rtl_sdr(tune, fs, left(), stderr=subprocess.PIPE)
        threading.Thread(target=lambda: [None for _ in s.p.stderr], daemon=True).start()
        if not borrow(f"/borrow?s={left() + 15:.0f}&pid={s.p.pid}&keep=a+satellite+pass"):
            s.p.terminate()

    def read(s, n):
        b = s.p.stdout.read(n)
        if b and s.t0 is None:
            s.t0 = utc() - dt.timedelta(seconds=.5)
        return b

    def close(s):
        if s.p:
            s.cut = (s.end - utc()).total_seconds() > 15
            s.p.terminate()
            s.p.wait()
            borrow("/borrow?s=0")


def rtl_sdr(tune: float, fs: int, seconds: float, stderr=subprocess.DEVNULL) -> subprocess.Popen:
    return subprocess.Popen(["rtl_sdr", "-d", str(S["device"]), "-f", str(int(tune)), "-s", str(fs), "-g", str(S["gain"]), "-p", str(S["ppm"]),
                             "-n", str(int(seconds * fs)), "-"], stdout=subprocess.PIPE, stderr=stderr, bufsize=1 << 20)


# ---- filters, a block at a time

def fir(cut, fs, n):
    h = np.sinc(2 * cut / fs * (np.arange(n) - (n - 1) / 2)) * np.hamming(n)
    return (h / h.sum()).astype(np.float32)


class Dec:
    """Low-pass and keep every d-th, block by block."""

    def __init__(s, h, d, t):
        s.h = h
        s.d = d
        s.b = np.zeros(len(h) - 1, t)
        s.p = 0

    def __call__(s, x):
        x = np.concatenate([s.b, x])
        y = np.lib.stride_tricks.sliding_window_view(x, len(s.h))[s.p::s.d] @ s.h
        n = len(x) - len(s.h) + 1
        s.p = (s.p - n) % s.d
        s.b = x[n:]
        return y


# ---- orbits (sgp4 is asked for only here: ships and channel 70 need none of it)

def gmst(jd):
    T = (jd - 2451545.0) / 36525
    return math.radians((280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * T * T) % 360)


def where(s, t):
    from sgp4.api import jday
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    return s.sgp4(jd, fr)[1], jd + fr


def look(s, t):
    """Where to look for it: (degrees up, bearing)."""
    r, jd = where(s, t)
    g = gmst(jd)
    x = r[0] * math.cos(g) + r[1] * math.sin(g)
    y = -r[0] * math.sin(g) + r[1] * math.cos(g)
    z = r[2]
    a = 6378.137
    f = 1 / 298.257223563
    e2 = f * (2 - f)
    N = a / math.sqrt(1 - e2 * math.sin(LAT) ** 2)
    dx = x - (N + ALT) * math.cos(LAT) * math.cos(LON)
    dy = y - (N + ALT) * math.cos(LAT) * math.sin(LON)
    dz = z - (N * (1 - e2) + ALT) * math.sin(LAT)
    e = -math.sin(LON) * dx + math.cos(LON) * dy
    n = -math.sin(LAT) * math.cos(LON) * dx - math.sin(LAT) * math.sin(LON) * dy + math.cos(LAT) * dz
    u = math.cos(LAT) * math.cos(LON) * dx + math.cos(LAT) * math.sin(LON) * dy + math.sin(LAT) * dz
    return math.degrees(math.atan2(u, math.hypot(e, n))), math.degrees(math.atan2(e, n)) % 360


def tle(norad, max_age_h=20):
    """The orbit, fetched when the saved copy is old; the saved copy if that fails. None: never had one."""
    from sgp4.api import Satrec
    p = f"{folder('orbits')}/{norad}.txt"
    old = None
    if os.path.exists(p):
        with open(p) as f:
            old = [x.rstrip() for x in f][:2]
        if time.time() - os.path.getmtime(p) < max_age_h * 3600:
            return Satrec.twoline2rv(*old)
    try:
        u = f"https://celestrak.org/NORAD/elements/gp.php?CATNR={norad}&FORMAT=TLE"
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read().decode()
        new = [x.rstrip() for x in r.splitlines() if x[:2] in ("1 ", "2 ")]
        if len(new) == 2:
            with open(p, "w") as f:
                f.write("\n".join(new) + "\n")
            old = new
    except (OSError, ValueError) as e:
        print(f"orbit of {norad}: the saved copy ({e})", flush=True)
    return Satrec.twoline2rv(*old) if old else None


def rng(s, t):
    r = where(s, t)[0]
    el = math.radians(look(s, t)[0])
    R = 6365.0
    d = math.sqrt(sum(x * x for x in r))
    return -R * math.sin(el) + math.sqrt(d * d - (R * math.cos(el)) ** 2)


def doppler(s, t, f0):
    h = dt.timedelta(seconds=1)
    return -(rng(s, t + h) - rng(s, t - h)) / 2 / C * f0


def passes(s, now, hours, low=5, high=10):
    """[(rises above `low` degrees, sets, highest)] of those that get to `high`."""
    out = []
    t = now
    a = None
    top = 0
    end = now + dt.timedelta(hours=hours)
    while t < end or a:
        el = look(s, t)[0]
        if el > low:
            a = a or t
            top = max(top, el)
        else:
            if a and top >= high:
                out.append((a, t, top))
            a = None
            top = 0
        t += dt.timedelta(seconds=10 if a or el > low - 8 else 60)       # (big steps while it's well below the horizon)
    return out
