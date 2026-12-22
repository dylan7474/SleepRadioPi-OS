"""DAB: its stations as a band, and the decoder looked after (no dongle: a stand-in for rtl_tcp and welle-cli)."""
import json
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import sleepradio_dab as sd  # noqa: E402
import sleepradio_receiver as rx  # noqa: E402

FAKE_RTL = """#!{py}
import signal, socket, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)            # (as the real one does with a caller)
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[sys.argv.index("-p") + 1]))); s.listen(1)
time.sleep(60)
"""
FAKE_WELLE = """#!{py}
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
A = sys.argv
on = [A[A.index("-c") + 1]]
HAS = {{"12B": {{"0xc222": "BBC Radio2", "0xc224": "BBC Radio4"}}, "11B": {{"0xc3f8": "Planet Rock", "0xc999": "Brand   New "}}}}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        on[0] = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def do_GET(self):
        if self.path == "/mux.json":
            b = json.dumps({{"ensemble": {{"id": "0x" + on[0], "label": {{"label": {{"12B": "BBC National DAB", "11B": "Teesside   "}}.get(on[0], "")}}}} if on[0] in HAS else {{}}, "demodulator": {{"snr": 21.0}}, "services": [{{"sid": s, "url_mp3": "/mp3/" + s, "components": [{{"ascty": "DAB+", "subchannel": {{"bitrate": 40}}}}], "label": {{"label": n}},
                "dls": {{"label": "Now on " + n.strip()}}}} for s, n in HAS.get(on[0], {{}}).items()] + [{{"sid": "0xe1c79e5e", "label": {{"label": "Guide"}}}}]}}).encode()
            self.send_response(200); self.end_headers(); return self.wfile.write(b)
        sid = self.path.rsplit("/", 1)[1]
        if sid not in HAS.get(on[0], {{}}): return self.send_error(404)
        block = on[0]
        self.send_response(200); self.end_headers()
        while on[0] == block:
            self.wfile.write(sid.encode() + b" "); self.wfile.flush(); time.sleep(0.02)
ThreadingHTTPServer(("127.0.0.1", int(A[A.index("-w") + 1])), H).serve_forever()
"""
FAKE_POWER = """#!{py}
import sys                                               # 12B and 11B strong, 5A one with nothing in it, 8C too weak to try
BLOCKS = {{225648: 20, 218640: 18, 174928: 7, 199360: 3}}
for lo in range(174000, 240000, 2000):
    row = [-43 + max([up for k, up in BLOCKS.items() if abs(lo + i * 16 - k) < 768] + [0]) for i in range(125)]
    print("2026-12-22, 09:00:00, %d, %d, 16000, 1, " % (lo * 1000, lo * 1000 + 2000000) + ", ".join("%.2f" % v for v in row))
"""
BOOK = {"12B": ("BBC National DAB", {0xC222: "BBC Radio2", 0xC223: "BBC Radio3", 0xC224: "BBC Radio4"}), "11B": ("Teesside", {0xC3F8: "Planet Rock"})}


def book(of=BOOK) -> dict:
    out: dict = {}
    for block, (name, names) in of.items():
        out = sd.learn(out, block, name, {s: {"name": n} for s, n in names.items()})
    return out


@pytest.fixture
def radio(monkeypatch, tmp_path):
    for name, text in (("rtl_tcp", FAKE_RTL), ("welle-cli", FAKE_WELLE), ("rtl_power", FAKE_POWER)):
        (tmp_path / name).write_text(text.format(py=sys.executable))
        (tmp_path / name).chmod(0o755)
    for name, secs in (("SETTLED_S", 0.0), ("LOCK_S", 1.5), ("STEADY_S", 1.0)):
        monkeypatch.setattr(sd, name, secs)
    (tmp_path / "dab.json").write_text(json.dumps({"blocks": book()}))
    real = sd.Dab
    monkeypatch.setattr(sd, "Dab", lambda *a, **k: real(*a, **k, welle=tmp_path))
    r = rx.Receiver(rx.DEFAULT_BANDS, dab=True, dab_file=tmp_path / "dab.json", nth=17)
    r.rtl_tcp, r.rtl_power = str(tmp_path / "rtl_tcp"), str(tmp_path / "rtl_power")
    yield r
    r.rest()


def heard(lis, what: bytes, within: float = 8.0) -> bool:
    end = time.monotonic() + within
    while time.monotonic() < end:
        try:
            if what in lis.chunks.get(timeout=0.5):
                return True
        except rx.queue.Empty:
            pass
    return False


def at(r, name: str) -> int:
    return next(c["freq"] for c in r.bands["dab"]["channels"] if c["name"] == name)


def test_every_station_has_a_place_of_its_own_that_survives_an_address(tmp_path: Path) -> None:
    b = book({"12B": ("BBC", {s: f"S{s}" for s in range(0xC221, 0xC23F)}), "11B": ("T", {0xC3F8: "Rock"})})
    chans = sd.channels(b)
    assert len({c["freq"] for c in chans}) == len(chans) == 31 and chans[0]["block"] == "11B"
    for c in chans:                                       # (the page writes MHz with four decimals: it must come back the same)
        assert rx._hz(f"{c['freq'] / 1e6:.4f}") == c["freq"] and abs(c["freq"] - sd.BLOCKS[c["block"]] * 1000) < 768_000
    more = sd.learn(b, "11B", "T", {0x0001: {"name": "First"}, 0xD3F8: {"name": "Clash"}, 0xE3F8: {"name": "Again"}})
    was = {c["sid"]: c["freq"] for c in chans}
    assert all(c["freq"] == was.get(c["sid"], c["freq"]) for c in sd.channels(more))      # a new one moves nobody
    assert len({c["freq"] for c in sd.channels(more)}) == 34       # ...and ones with the same last figures are still apart
    assert next(c["freq"] for c in sd.channels(book()) if c["name"] == "BBC Radio 4") == 225_498_000    # (what's on buttons already)
    (tmp_path / "old.json").write_text('{"11B": {"51609": "Brand New"}}')
    assert sd.load_book(tmp_path / "old.json") == sd.load_book(tmp_path / "none.json") == {}
    assert "dab" not in rx.Receiver(rx.DEFAULT_BANDS).bands   # (only where it's asked for)
    with pytest.raises(ValueError, match="scan for them first"):
        rx.Receiver(rx.DEFAULT_BANDS, dab=True).listen({"band": "dab"})


def test_a_scan_finds_the_stations_and_loses_none(radio) -> None:
    r = radio
    lis = r.listen({"band": "dab", "hold": at(r, "BBC Radio 4")})
    assert heard(lis, b"0xc224")
    before = {c["name"]: c["freq"] for c in r.bands["dab"]["channels"]}
    r.scan()
    assert lis.dead and r.status()["running"] and r.status()["scan"]["on"]     # (the background jobs keep off while it's running)
    for no in (r.scan, lambda: r.listen({"band": "dab"}), lambda: r.listen({"band": "2m"})):
        with pytest.raises(ValueError, match="scan is under way|looking for DAB"):
            no()
    end = time.monotonic() + 30
    while r.status()["scan"]["on"] and time.monotonic() < end:
        time.sleep(0.1)
    s = r.status()["scan"]
    assert s["error"] is None and s["of"] == 3 and s["found"] == [{"block": "12B", "name": "BBC National DAB", "stations": 2},
                                                                  {"block": "11B", "name": "Teesside", "stations": 2}]
    chans = {c["name"]: c for c in r.bands["dab"]["channels"]}
    assert chans["BBC Radio 3"]["missing"] and not chans["BBC Radio 2"].get("missing")        # marked, still there
    assert chans["Brand New"]["type"] == "DAB+" and chans["Brand New"]["kbps"] == 40 and chans["Brand New"]["multiplex"] == "Teesside"
    assert all(chans[n]["freq"] == f for n, f in before.items())                              # nobody has moved
    assert sd.channels(sd.load_book(r.dab_file)) == r.bands["dab"]["channels"]
    assert heard(r.listen({"band": "dab", "hold": at(r, "Brand New")}), b"0xc999")             # and the dongle is free again
    r.rtl_power = "/bin/false"                            # one that can't be done leaves them as they were
    r.scan()
    while r.status()["scan"]["on"]:
        time.sleep(0.1)
    assert "didn't start" in r.status()["scan"]["error"] and len(r.bands["dab"]["channels"]) == 5


def test_stations_change_while_whoever_is_listening_stays(radio) -> None:
    r = radio
    rock, four, two = at(r, "Planet Rock"), at(r, "BBC Radio 4"), at(r, "BBC Radio 2")
    a = r.listen(rx.parse_spec({"band": ["dab"], "hold": [f"{four / 1e6:.4f}"]}, r.bands))
    assert a.kind == "mp3" and heard(a, b"0xc224")
    st = r.status()
    assert st["running"] and st["name"] == "BBC Radio 4" and st["receiving"] == {"freq": four, "mode": "wfm", "band": "dab"}
    cli, tcp = r.proc, r.dab.rtl
    r.hold(two)                                           # the same block
    assert heard(a, b"0xc222") and r.proc is cli and not a.dead
    r.hold(rock)                                          # another block: the decoder goes there
    assert heard(a, b"0xc3f8") and r.proc is cli and not a.dead and r.listeners == [a]
    b = r.listen({"band": "dab"})                         # the band alone: the station it's on
    assert r.at["dab"] == rock and r.listeners == [a, b]
    end = time.monotonic() + 8
    while time.monotonic() < end and (r.titled() == "Planet Rock" or len(r.bands["dab"]["channels"]) < 5):
        time.sleep(0.1)
    assert r.titled() == "Planet Rock: Now on Planet Rock" and r.status()["dab"]["block"] == "11B" and r.status()["dab"]["snr"] == 21.0
    again = rx.Receiver(rx.DEFAULT_BANDS, dab=True, dab_file=r.dab_file)      # (found by listening, and kept)
    assert at(again, "Brand New") == at(r, "Brand New")
    r.rest()                                              # the dongle is let go of, rtl_tcp's deaf ear or not
    assert cli.poll() is not None and tcp.poll() is not None and r.dab is None and r.status()["running"] is False


def test_what_goes_wrong_is_said(radio, monkeypatch) -> None:
    r = radio
    monkeypatch.setattr(sd, "FIND_S", 1.0)
    lis = r.listen({"band": "dab", "hold": at(r, "BBC Radio 3")})        # (the stand-in's block hasn't got it)
    end = time.monotonic() + 6
    while time.monotonic() < end and not r.error:
        time.sleep(0.1)
    assert re.search("isn't being received on block 12B", r.error or "") and not lis.dead
    r.hold(at(r, "BBC Radio 4"))                          # another station is tried, the trouble forgotten
    assert r.error is None and heard(lis, b"0xc224")
    r.rest()
    r.rtl_tcp = "/bin/false"                              # the dongle is taken
    with pytest.raises(ValueError, match="didn't start"):
        r.listen({"band": "dab"})
    assert r.spec is None and r.status()["running"] is False
