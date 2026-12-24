"""Ships near by, from the receiver's AIS listening (receiver/experiments): a chart in The world outside.

The receiver listens for ships 2 minutes in every 10, when nothing else wants its dongle, and gives them as one of the DEV window's
feeds ("ships"). This makes sense of that table: what each ship is and is doing, in words; where it is from the aerial; and its track,
kept in memory here (nothing on the card). It asks nobody for anything: devfeeds hands over each picture as it comes. The tile and the
window are there only while the receiver gives ships. For interest only: never for navigation or safety.
"""
from __future__ import annotations

import math
import re
import threading
import time
from typing import Callable

from sleepradiopi.playback.aircraft import distance

FRESH_MIN = 30               # heard this lately: it's there now (the receiver listens every 10 minutes or so, less with satellites about)
SHOWN_MIN = 180              # on the chart until this (the balloons' hours are nearly 3 without a listen), marked with how long ago
FAR_NM = 100.0               # farther than this is a rare day, and needs hearing more than once: one garbled message puts a ship anywhere
NEVER_NM = 400.0
TRACK_S, TRACK_MOST = 6 * 3600.0, 40
MOST = 100
STILL_KN = 0.5
# UN/LOCODE, as ships give where they're bound: the ports round the North Sea, and those met so far. One that isn't here is shown as it came.
PORTS = {
    "GBTEE": "Teesport", "GBMID": "Middlesbrough", "GBHTP": "Hartlepool", "GBSEA": "Seaham", "GBSUN": "Sunderland", "GBTYN": "Tyne", "GBBLY": "Blyth", "GBIMM": "Immingham",
    "GBHUL": "Hull", "GBGSY": "Grimsby", "GBGOO": "Goole", "GBLEI": "Leith", "GBGRG": "Grangemouth", "GBABD": "Aberdeen", "GBDUN": "Dundee", "GBPHD": "Peterhead", "GBINV": "Inverness",
    "GBLON": "London", "GBFXT": "Felixstowe", "GBHRW": "Harwich", "GBIPS": "Ipswich", "GBGTY": "Great Yarmouth", "GBSOU": "Southampton", "GBPME": "Portsmouth", "GBDVR": "Dover",
    "GBLIV": "Liverpool", "GBBEL": "Belfast", "GBBRS": "Bristol", "GBMLF": "Milford Haven", "GBTIL": "Tilbury", "GBLER": "Lerwick", "IEDUB": "Dublin", "IEORK": "Cork",
    "NLRTM": "Rotterdam", "NLAMS": "Amsterdam", "NLIJM": "IJmuiden", "NLVLI": "Vlissingen", "NLTNZ": "Terneuzen", "NLMOE": "Moerdijk", "NLBEV": "Beverwijk", "NLDOR": "Dordrecht", "NLDZL": "Delfzijl",
    "NLEEM": "Eemshaven", "NLHAR": "Harlingen", "NLDHR": "Den Helder", "BEANR": "Antwerp", "BEZEE": "Zeebrugge", "BEGNE": "Ghent", "BEOST": "Ostend",
    "DEHAM": "Hamburg", "DEBRV": "Bremerhaven", "DEBRE": "Bremen", "DEWVN": "Wilhelmshaven", "DECUX": "Cuxhaven", "DEBRB": "Brunsbüttel", "DEEME": "Emden", "DEKEL": "Kiel", "DERSK": "Rostock", "DELBC": "Lübeck",
    "DKEBJ": "Esbjerg", "DKAAR": "Aarhus", "DKCPH": "Copenhagen", "DKFRC": "Fredericia", "DKAAL": "Aalborg", "NOOSL": "Oslo", "NOBGO": "Bergen", "NOSVG": "Stavanger", "NOTRD": "Trondheim", "NOKRS": "Kristiansand",
    "NOAES": "Ålesund", "NOMON": "Mongstad", "SEGOT": "Gothenburg", "SEMMA": "Malmö", "SESTO": "Stockholm", "SEHEL": "Helsingborg", "FIHEL": "Helsinki", "FIKTK": "Kotka", "FIHMN": "Hamina",
    "PLGDN": "Gdansk", "PLGDY": "Gdynia", "PLSZZ": "Szczecin", "PLSWI": "Swinoujscie", "LVRIX": "Riga", "LVVNT": "Ventspils", "LVLPX": "Liepaja", "LTKLJ": "Klaipeda", "EETLL": "Tallinn",
    "ISREY": "Reykjavik", "FRLEH": "Le Havre", "FRDKK": "Dunkirk", "FRCQF": "Calais", "FRURO": "Rouen", "FRBOD": "Bordeaux", "ESBIO": "Bilbao", "ESALG": "Algeciras", "ESGIJ": "Gijon", "PTLIS": "Lisbon", "PTLEI": "Leixoes",
    "GIGIB": "Gibraltar", "MTMLA": "Valletta", "ITGOA": "Genoa", "GRPIR": "Piraeus", "TRISK": "Iskenderun", "TRIST": "Istanbul", "EGPSD": "Port Said", "CIABJ": "Abidjan", "NGLOS": "Lagos",
    "USNYC": "New York", "USHOU": "Houston", "CAMTR": "Montreal", "SGSIN": "Singapore", "CNSHA": "Shanghai"}
PLAIN = {"TEES": "Teesport", "TEES UK": "Teesport", "TEESPORT": "Teesport", "TEES PORT": "Teesport"}
# The first three figures of a ship's number (MMSI): the flag it flies
FLAGS = {name: codes for name, codes in (
    ("UK", (232, 233, 234, 235)), ("Netherlands", (244, 245, 246)), ("Portugal", (204, 255, 263)), ("Norway", (257, 258, 259)), ("Germany", (211, 218)), ("Denmark", (219, 220)), ("Sweden", (265, 266)),
    ("Finland", (230,)), ("Iceland", (251,)), ("Faroe Islands", (231,)), ("Belgium", (205,)), ("France", (226, 227, 228)), ("Ireland", (250,)), ("Spain", (224, 225)), ("Italy", (247,)), ("Greece", (237, 239, 240, 241)),
    ("Malta", (215, 229, 248, 249, 256)), ("Cyprus", (209, 210, 212)), ("Gibraltar", (236,)), ("Poland", (261,)), ("Russia", (273,)), ("Latvia", (275,)), ("Estonia", (276,)), ("Lithuania", (277,)), ("Turkey", (271,)),
    ("Antigua and Barbuda", (304, 305)), ("Bahamas", (308, 309, 311)), ("Bermuda", (310,)), ("Barbados", (314,)), ("Cayman Islands", (319,)), ("USA", (338, 366, 367, 368, 369)),
    ("Panama", (351, 352, 353, 354, 355, 356, 357, 370, 371, 372, 373, 374)), ("St Vincent", (375, 376, 377)), ("China", (412, 413, 414)), ("Hong Kong", (477,)), ("India", (419,)), ("Japan", (431, 432)),
    ("Korea", (440, 441)), ("Marshall Islands", (538,)), ("Singapore", (563, 564, 565, 566)), ("Liberia", (636, 637)))}
FLAG = {code: name for name, codes in FLAGS.items() for code in codes}
KINDS = (("tanker", "Tanker"), ("cargo", "Cargo ship"), ("tug", "Tug"), ("towing", "Tug"), ("passenger", "Passenger ship"), ("fishing", "Fishing boat"), ("sailing", "Sailing boat"), ("pleasure", "Pleasure craft"),
         ("pilot", "Pilot boat"), ("search and rescue", "Lifeboat"), ("dredg", "Dredger"), ("diving", "Diving vessel"), ("military", "Naval ship"), ("law enforcement", "Patrol boat"), ("port tender", "Port tender"),
         ("high speed", "Fast craft"), ("wing in ground", "Fast craft"))


def kind(text: object) -> str | None:
    """The type as AIS words it ("Tanker(s) - all ships of this type") -> "Tanker"; None: it says nothing useful."""
    t = str(text or "").lower()
    return next((name for key, name in KINDS if key in t), None)


def port(text: str) -> str:
    """One place as it was typed on the bridge -> its name, or as it came."""
    t = " ".join(text.upper().split())
    code = re.sub(r"[^A-Z]", "", t)
    return PLAIN.get(t) or (PORTS.get(code) if len(code) == 5 else None) or (t.title() if len(t) > 5 and t.isalpha() else t)


def bound(text: object) -> str | None:
    """Where it says it's going: "NLRTM>GBTEE" -> "Rotterdam to Teesport"."""
    parts = [p for p in re.split(r"\s*(?:>+|<+=*|=+>)\s*", str(text or "").strip(" @")) if p.strip()]
    return " to ".join(port(p) for p in parts[:3])[:60] or None


def doing(status: object, kn: float | None) -> str:
    """"moored", "anchored", "aground", "moving" or "stopped" (under way, but going nowhere; or it doesn't say)."""
    t = str(status or "").lower()
    for word, state in (("moored", "moored"), ("anchor", "anchored"), ("aground", "aground")):
        if word in t and not (kn or 0) > 2:                       # (many forget to change it when they sail)
            return state
    return "moving" if (kn or 0) >= STILL_KN else "stopped"


def _num(v: object, low: float, high: float) -> float | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high else None


def ship(r: dict, at: tuple[float, float] | None) -> dict | None:
    """One row of the receiver's table -> a ship; None: not one (a shore station, a buoy, or a number garbled on the way)."""
    n = r.get("MMSI")
    if not isinstance(n, int) or not 200_000_000 <= n <= 799_999_999:
        return None
    kn = _num(r.get("kn"), 0, 80)
    out = {"mmsi": n, "name": str(r["name"]).strip()[:24] if r.get("name") else None, "what": kind(r.get("type")), "flag": FLAG.get(n // 1_000_000), "state": doing(r.get("status"), kn), "kn": kn,
           "course": _num(r.get("course"), 0, 359.9), "to": bound(r.get("to")), "len": _num(r.get("length m"), 1, 500), "draught": _num(r.get("draught"), .1, 30), "call": r.get("callsign") or None,
           "n": int(_num(r.get("messages"), 0, 1e9) or 0), "ago": int(_num(r.get("min ago"), 0, 1e6) or 0)}
    lat, lon = _num(r.get("lat"), -90, 90), _num(r.get("lon"), -180, 180)
    if at and lat is not None and lon is not None:
        nm, deg = distance(at[0], at[1], lat, lon)
        if nm <= FAR_NM or (nm <= NEVER_NM and out["n"] >= 3):
            out.update(lat=lat, lon=lon, nm=round(nm, 1), deg=round(deg) % 360)
    return out


class Ships:
    """The last picture, and where each ship has been."""

    def __init__(self, clock: Callable[[], float] = time.time, aerial: Callable[[], tuple | None] | None = None) -> None:
        self._clock, self._aerial = clock, aerial
        self._lock = threading.Lock()
        self._had: dict | None = None
        self._tracks: dict[int, list] = {}           # {mmsi: [(when, lat, lon)]}, a point for each new place; memory only

    def take(self, feeds: list | None) -> None:
        """The receiver's feeds as they've just come (None: it doesn't answer, or has been forgotten)."""
        f = next((f for f in feeds or [] if f.get("key") == "ships" and "MMSI" in f.get("columns", [])), None)
        if f is None:
            with self._lock:
                self._had = None
            return
        if self._aerial:
            at = self._aerial()
        else:
            from sleepradiopi.playback import sondes
            at = sondes.aerial()
        now = self._clock()
        found = [s for s in (ship(dict(zip(f["columns"], r)), at) for r in f["rows"]) if s]
        with self._lock:
            for s in found:
                if "nm" not in s:
                    continue
                tr, when = self._tracks.setdefault(s["mmsi"], []), now - 60 * s["ago"]
                if not tr or (when > tr[-1][0] and distance(tr[-1][1], tr[-1][2], s["lat"], s["lon"])[0] > .05):
                    tr.append((when, s["lat"], s["lon"]))
            for m in list(self._tracks):
                tr = self._tracks[m] = [p for p in self._tracks[m] if now - p[0] < TRACK_S][-TRACK_MOST:]
                if not tr:
                    del self._tracks[m]
            self._had = {"ships": found, "at": at, "t": now, "said": f["lines"][0] if f.get("lines") else None}

    def status(self) -> dict | None:
        """{"n" (there now), "ships": [those with a place, nearest first, each with its "trail": [[nm east, nm north, seconds ago]...]],
        "unplaced", "earlier" (how many were heard longer ago), "at", "said" (the receiver's last word on it)}, or None."""
        with self._lock:
            had, now = self._had, self._clock()
            if had is None:
                return None
            at, out = had["at"], []
            lately = [s for s in had["ships"] if s["ago"] <= SHOWN_MIN]
            for s in sorted((s for s in lately if "nm" in s), key=lambda s: s["nm"])[:MOST]:
                trail = []
                for t, lat, lon in self._tracks.get(s["mmsi"], []):
                    nm, deg = distance(at[0], at[1], lat, lon)
                    trail.append([round(nm * math.sin(math.radians(deg)), 2), round(nm * math.cos(math.radians(deg)), 2), round(now - t)])
                out.append({**{k: v for k, v in s.items() if v is not None and k not in ("lat", "lon")}, "trail": trail if len(trail) > 1 else []})
            return {"n": sum(s["ago"] <= FRESH_MIN for s in lately), "ships": out, "unplaced": sum("nm" not in s for s in lately), "earlier": len(had["ships"]) - len(lately),
                    "at": [round(at[0], 3), round(at[1], 3)] if at else None, "fresh_min": FRESH_MIN, "said": had["said"], "t": had["t"]}


def called(s: dict) -> str:
    return s.get("name") or f"{s.get('flag') or 'ship'} {s['mmsi']}"


def tile(had: dict | None) -> list[dict]:
    """The Ships tile for The world outside: there only while the receiver gives ships."""
    if not had:
        return []
    now = [s for s in had["ships"] if s["ago"] <= FRESH_MIN]
    if now:
        near = now[0]
        sub, says = f"nearest: {called(near)}, {near['nm']:g} nm", f"{had['n']} ship{'s' if had['n'] != 1 else ''} heard in the last half hour. The nearest is {called(near)}, {near['nm']:g} nautical miles away."
    else:
        last = min((s["ago"] for s in had["ships"]), default=None)
        sub = "none heard yet" if last is None else f"last heard {last // 60} h ago" if last >= 60 else f"last heard {last} min ago"
        says = f"No ships lately: {sub}."
    return [{"key": "ships", "title": "Ships", "value": str(had["n"]), "state": "good" if had["n"] else "quiet", "sub": sub, "says": says + " (your receiver's AIS)"}]


ships = Ships()
