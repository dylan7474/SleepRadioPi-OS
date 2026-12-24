"""Satellites: the receiver's roll-call made into a sky (playback/sats.py). The passes and calls here are made up."""
import calendar
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from sleepradiopi.playback import conditions, devfeeds, sats
from sleepradiopi.web.server import make_handler

NOW = calendar.timegm((2026, 12, 31, 23, 50, 0))
TRACK = "10 350;20 354;40 2;67 36;59 131;35 151;20 157;10 160"
NEXT = ["starts UTC", "ends", "satellite", "top deg", "listening", "track"]
SATS = ["UTC", "satellite", "top deg", "heard", "dB", "control", "for s", "Hz off", "at deg up", "bearing", "listened s", "cut", "track"]


def feeds():
    return [{"key": "next", "columns": NEXT, "lines": [], "rows": [["31/12 23:45", "23:59", "RS-44", 71, "no", TRACK], ["31/12 23:55:30", "00:05:10", "AO-7", 40, "yes", TRACK], ["01/01 04:50", "04:58", "ISS", 52, "recorded", TRACK]]},
            {"key": "sats", "columns": SATS, "lines": ["31/12 20:00 RS-44         | ▁▃| HEARD", "31/12 18:00 RS-44         |   | no", "31/12 17:00 AO-91         || not run"],
             "rows": [["31/12 20:00", "RS-44", 31, "HEARD", 2.1, 1.0, 60, 1, 30, 76, 600, "", TRACK], ["31/12 18:00", "RS-44", 25, "no", .1, .1, 0, 1, 20, 7, 600, "yes", TRACK], ["31/12 17:00", "AO-91", 25, "not run", None, None, None, None, "", "", None, "", ""]]},
            {"key": "heard", "columns": ["UTC", "satellite", "mode", "MHz", "message"], "lines": [],
             "rows": [["2026-12-31 20:05:00", "RS-44", "FT4", 435.61, "M0ABC F1XYZ R-14"], ["2026-12-31 20:04:00", "RS-44", "FT4", 435.61, "CQ F1XYZ JN18"], ["2026-12-31 20:03:00", "RS-44", "FT4", 435.61, "<...> <...> 73"]]}]


@pytest.fixture
def s():
    t = [NOW]
    x = sats.Sats(clock=lambda: t[0], home=lambda: "IO91")
    x.at = t
    return x


def test_small_things() -> None:
    assert [sats.country(c) for c in ("PA5MB", "MM0ABC", "M0ABC", "F/G0ABC", "EA8ABC", "9A1AA", "IS0ABC", "R3ABC", "K1ABC", "Q1AAA", "")] == \
        ["Netherlands", "Scotland", "England", "France", "Canary Islands", "Croatia", "Sardinia", "Russia", "USA", None, None]
    codes = [p for v in sats.PREFIXES.values() for p in v.split()]
    assert len(codes) == len(set(codes))
    assert sats.track(TRACK)[0] == [10, 350] and sats.track("") == [] and sats.track("99 10;1 2;3 4") == [] and sats.track(None) == []
    assert sats.when("01/01 00:10", NOW) - NOW == 1200
    assert sats.when("rubbish", NOW) is None
    assert sats.place([[10, 350], [20, 10], [10, 30]], .25) == [15, 0] and sats.place([[10, 350], [20, 10], [10, 30]], 1) == [10, 30] and sats.place([], .5) is None


def test_the_passes_to_come_and_the_one_up_now(s) -> None:
    s.take(feeds())
    c = s.status()["coming"]
    assert [(p["sat"], p["in_min"], p["listen"]) for p in c] == [("RS-44", 0, "no"), ("AO-7", 6, "yes"), ("ISS", 300, "recorded")]
    assert c[0]["at"] and c[0]["at"][0] > 30 and c[1]["at"] is None and c[1]["end"] - c[1]["start"] == 580
    t = sats.tile(s.status())[0]
    assert t["value"] == "6 min" and t["sub"] == "AO-7, 40° up" and t["state"] == "quiet"
    s.at[0] += 400
    assert sats.tile(s.status())[0]["value"] == "now"
    s.at[0] += 86400
    assert s.status()["coming"] == [] and sats.tile(s.status())[0]["value"] == "–"


def test_what_was_heard(s) -> None:
    s.take(feeds())
    had = s.status()
    a, b, c = had["past"]
    assert (a["result"], a["score"], a["messages"], a["best"], a["strip"]) == ("heard", [1, 2], 3, [30, 76], " ▁▃")
    assert b["result"] == "no" and b["cut"] and b["messages"] == 0 and c["result"] == "missed" and c["score"] == [0, 0] and c["best"] is None
    assert len(had["stations"]) == 1
    w = had["stations"][0]
    assert (w["call"], w["country"], w["grid"], w["n"], w["sat"]) == ("F1XYZ", "France", "JN18", 2, "RS-44") and 200 < w["km"] < 450
    assert len(had["messages"]) == 3 and had["home"] == [51.5, -1.0]
    x = sats.Sats(clock=lambda: NOW, home=lambda: "")
    x.take(feeds())
    assert x.status()["home"] is None and "km" not in x.status()["stations"][0]


def test_an_older_receiver_has_no_tile(s) -> None:
    old = [{"key": "next", "columns": NEXT[:4], "rows": [["Thu 08:42", "08:48", "AO-91", 25]], "lines": []}]
    s.take(feeds())
    s.take(old)
    assert s.status() is None and sats.tile(None) == []
    s.take(None)
    assert s.status() is None


def test_nonsense_is_left_out(s) -> None:
    f = feeds()
    f[0]["rows"] += [["99/99 10:00", "11:00", "X", 1, "yes", TRACK], ["31/12 23:55", None, "X", 1, "yes", TRACK], [None] * 6]
    f[1]["rows"] += [[None] * 13]
    f[2]["rows"] += [["not a time", "RS-44", "FT4", 1, "CQ M0ABC IO91"], [None] * 5]
    s.take(f)
    had = s.status()
    assert len(had["coming"]) == 3 and len(had["past"]) == 3 and len(had["messages"]) == 3


def test_from_the_receiver_to_the_web(tmp_path: Path, monkeypatch, s) -> None:
    d = devfeeds.DevFeeds(get=lambda url, timeout=6.0: {"feeds": feeds()}, address=lambda: "192.0.2.10:8076")
    monkeypatch.setattr(devfeeds, "devfeeds", d)
    monkeypatch.setattr(sats, "sats", s)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None, None, None, tmp_path / "config.json"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(path):
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{path}", timeout=5) as r:
            return json.loads(r.read())
    try:
        assert get("/api/sats")["up"] is False
        d.fetch()
        assert get("/api/sats")["coming"][0]["sat"] == "RS-44" and "sats" in [t["key"] for t in get("/api/outside")["tiles"]]
        d.forget()
        assert get("/api/sats")["up"] is False and "sats" not in [t["key"] for t in get("/api/outside")["tiles"]]
    finally:
        httpd.shutdown()
    assert "sats" not in [t["key"] for t in conditions.outside(conditions.summary({}, [], NOW), None, None, None, True)["tiles"]]
