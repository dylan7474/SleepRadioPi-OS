"""DEV: the receiver's experiments, shown as they come (playback/devfeeds.py)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from sleepradiopi.playback import conditions, devfeeds, radio433
from sleepradiopi.web.server import make_handler

NOW = 1_792_340_000.0
FEEDS = {"feeds": [
    {"key": "ships", "title": "Ships", "about": "Two of them", "columns": ["name", "nm"], "rows": [["<b>Tug</b>", 7.2, "one too many"], [None, 3], "garbage"], "lines": ["10:00 listened"]},
    {"key": "log", "lines": ["x" * 5000] * 1000}, {"title": "no key"}, "garbage"]}


def _d(answer=FEEDS, address="192.0.2.10:8076"):
    t, asked = [NOW], []

    def get(url, timeout=6.0):
        asked.append(url)
        if answer is None:
            raise urllib.error.URLError("no route")
        return answer
    d = devfeeds.DevFeeds(get=get, clock=lambda: t[0], address=lambda: address)
    d.t, d.asked = t, asked
    return d


def test_it_is_on_the_same_computer_at_its_own_port() -> None:
    assert devfeeds.where("192.0.2.10:8076") == "http://192.0.2.10:8077" and devfeeds.where("http://pi.local") == "http://pi.local:8077"
    assert devfeeds.where("[fd00::1]:8076") == "http://[fd00::1]:8077"
    assert devfeeds.where("") is None and not _d(address="").wanted() and _d(address="").status() is None


def test_what_comes_is_cut_to_size() -> None:
    d = _d()
    assert d.LAN and d.fetch() is not None and d.asked == ["http://192.0.2.10:8077/"]
    ships, log = d.status(False)["feeds"]
    assert ships["rows"] == [["<b>Tug</b>", 7.2], [None, 3]] and ships["columns"] == ["name", "nm"]
    assert log["title"] == "log" and len(log["lines"]) == devfeeds.MOST_LINES and len(log["lines"][0]) == devfeeds.LINE and log["rows"] == []
    for bad in (None, {}, [], {"feeds": 3}):
        assert _d(bad).fetch() is None


def test_the_tile_is_there_only_while_there_is_something() -> None:
    d = _d()
    d.fetch()

    def keys(now):
        return [t["key"] for t in conditions.with_placeholders(conditions.outside(conditions.summary({}, [], NOW), None, None, None, True, dev_now=now))["tiles"]]
    assert keys(d.status(False))[-1] == "dev" and "dev" not in keys(None) and "dev" not in keys({"feeds": [], "says": ""})
    d.t[0] += devfeeds.OLD_S + 1
    assert d.status(False) is None                       # (the receiver has gone: so has the tile)
    assert devfeeds.devfeeds in conditions.outside_feeds()


def test_from_the_web(tmp_path: Path, monkeypatch) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None, None, None, tmp_path / "config.json"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(path):
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{path}", timeout=5) as r:
            return json.loads(r.read())
    try:
        monkeypatch.setattr(radio433, "ADDRESS", "")
        assert get("/api/dev") == {"up": False, "address": None, "feeds": []}
        d = _d()
        d.fetch()
        monkeypatch.setattr(devfeeds, "devfeeds", d)
        got = get("/api/dev")
        assert got["up"] is True and [f["key"] for f in got["feeds"]] == ["ships", "log"]
        assert "dev" in [t["key"] for t in get("/api/outside")["tiles"]]
    finally:
        httpd.shutdown()


def test_a_timeline() -> None:
    f = {"key": "time", "from": NOW - 100, "to": NOW, "lanes": [{"name": "Ships", "on": True, "note": "15 ships", "spans": [[NOW - 50, NOW, "242 messages", 1], ["x", 2, "", 1], [1]]}, {"no": "name"}, 7]}
    assert devfeeds.clean(f)["lanes"] == [{"name": "Ships", "on": True, "note": "15 ships", "spans": [[NOW - 50, NOW, "242 messages", True]]}]
    assert "lanes" not in devfeeds.clean({**f, "to": None}) and "lanes" not in devfeeds.clean({"key": "log"})
