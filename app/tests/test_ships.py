"""Ships: the receiver's AIS table made into a chart (playback/ships.py). The ships here are made up."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from sleepradiopi.playback import conditions, devfeeds, ships
from sleepradiopi.web.server import make_handler

NOW = 1_792_340_000.0
AT = (51.5, 1.0)
COLS = ["name", "MMSI", "type", "nm", "bearing", "kn", "course", "status", "to", "length m", "callsign", "draught", "lat", "lon", "messages", "best dB", "min ago", "kinds"]


def row(mmsi=232000001, name="MADE UP", lat=51.6, lon=1.0, ago=1, n=9, **k):
    r = {"name": name, "MMSI": mmsi, "type": "Cargo ships - all ships of this type", "kn": 9.5, "course": 90, "status": "Under way using engine", "to": "NLRTM", "length m": 90, "lat": lat, "lon": lon,
         "messages": n, "min ago": ago, **k}
    return [r.get(c) for c in COLS]


def feeds(*rows, said="24 Dec 06:56:59 listened 121 s"):
    return [{"key": "log"}, {"key": "ships", "columns": COLS, "rows": list(rows), "lines": [said]}]


@pytest.fixture
def s():
    t = [NOW]
    x = ships.Ships(clock=lambda: t[0], aerial=lambda: AT)
    x.at = t
    return x


def test_words() -> None:
    assert [ships.kind(x) for x in ("Tanker(s) - all ships of this type", "Cargo ships - Hazardous category X", "Towing", "Other Type - Reserved", None)] == ["Tanker", "Cargo ship", "Tug", None, None]
    assert [ships.bound(x) for x in ("NLRTM", "NLRTM>GBTEE", "GB TEE", "TEES", "NOSLV", "KALMAR", "IMMINGHAM", "", None)] == \
        ["Rotterdam", "Rotterdam to Teesport", "Teesport", "Teesport", "NOSLV", "Kalmar", "Immingham", None, None]
    assert ships.doing("Moored", 0) == "moored" and ships.doing("At anchor", 0.1) == "anchored" and ships.doing("Moored", 11) == "moving"
    assert ships.doing("Under way using engine", 0) == "stopped" and ships.doing(None, None) == "stopped"
    codes = [c for v in ships.FLAGS.values() for c in v]
    assert len(codes) == len(set(codes)) and all(len(k) == 5 for k in ships.PORTS)


def test_only_ships_and_only_where_they_can_be(s) -> None:
    s.take(feeds(row(), row(2320001, "SHORE STATION"), row(992351000, "BUOY"), row(None), row(232000002, "GARBLED", lat=30.0, lon=70.0, n=500), row(232000003, "ONCE", lat=54.0, n=1),
                 row(232000004, "LIFT", lat=54.0, n=5), row(232000005, "NO PLACE", lat=None, lon=None), row(232000006, "NEARER", lat=51.55)))
    had = s.status()
    assert [x["name"] for x in had["ships"]] == ["NEARER", "MADE UP", "LIFT"] and had["unplaced"] == 3 and had["n"] == 6
    x = had["ships"][1]
    assert (x["nm"], x["deg"], x["what"], x["flag"], x["to"], x["state"]) == (6.0, 0, "Cargo ship", "UK", "Rotterdam", "moving") and "lat" not in x


def test_old_ones_are_told_from_new_and_go(s) -> None:
    s.take(feeds(row(), row(232000002, ago=60), row(232000003, ago=500)))
    had = s.status()
    assert had["n"] == 1 and len(had["ships"]) == 2 and had["earlier"] == 1


def test_a_ship_leaves_a_trail_only_when_it_moves(s) -> None:
    s.take(feeds(row(ago=0)))
    assert s.status()["ships"][0]["trail"] == []
    for k in range(1, 4):
        s.at[0] += 600
        s.take(feeds(row(lon=1.0 + k * .05, ago=0)))
        s.take(feeds(row(lon=1.0 + k * .05, ago=0)))
    tr = s.status()["ships"][0]["trail"]
    assert len(tr) == 4 and tr[0] == [0, 6.0, 1800] and tr[-1][2] == 0 and tr[-1][0] > 5
    s.at[0] += ships.TRACK_S + 1
    s.take(feeds())
    assert s._tracks == {}


def test_without_an_aerial_there_is_a_count_and_no_chart() -> None:
    x = ships.Ships(clock=lambda: NOW, aerial=lambda: None)
    x.take(feeds(row()))
    had = x.status()
    assert had["n"] == 1 and had["ships"] == [] and had["unplaced"] == 1 and had["at"] is None
    assert ships.tile(had)[0]["value"] == "1"


def test_the_tile(s) -> None:
    assert ships.tile(None) == [] and s.status() is None
    s.take(feeds(row()))
    t = ships.tile(s.status())[0]
    assert t["value"] == "1" and t["sub"] == "nearest: MADE UP, 6 nm" and "nautical" in t["says"]
    s.take(feeds(row(ago=130)))
    assert ships.tile(s.status())[0]["sub"] == "last heard 2 h ago"
    s.take(feeds())
    assert ships.tile(s.status())[0]["sub"] == "none heard yet"
    s.take([{"key": "log"}])
    assert s.status() is None
    keys = [t["key"] for t in conditions.with_placeholders(conditions.outside(conditions.summary({}, [], NOW), None, None, None, True, ships_now=None))["tiles"]]
    assert "ships" not in keys


def test_from_the_receiver_to_the_web(tmp_path: Path, monkeypatch, s) -> None:
    d = devfeeds.DevFeeds(get=lambda url, timeout=6.0: {"feeds": feeds(row())}, address=lambda: "192.0.2.10:8076")
    monkeypatch.setattr(devfeeds, "devfeeds", d)
    monkeypatch.setattr(ships, "ships", s)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None, None, None, tmp_path / "config.json"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(path):
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{path}", timeout=5) as r:
            return json.loads(r.read())
    try:
        assert get("/api/ships") == {"up": False, "ships": []}
        d.fetch()
        got = get("/api/ships")
        assert got["up"] and got["ships"][0]["name"] == "MADE UP" and got["said"].endswith("121 s")
        assert "ships" in [t["key"] for t in get("/api/outside")["tiles"]]
        d.forget()
        assert get("/api/ships")["up"] is False and "ships" not in [t["key"] for t in get("/api/outside")["tiles"]]
    finally:
        httpd.shutdown()
