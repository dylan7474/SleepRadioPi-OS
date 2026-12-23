"""A receiver of your own that's busy (a satellite pass, a DAB scan): the radio says why, and waits for it."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from sleepradiopi import main
from sleepradiopi.broadcast import station as station_mod
from sleepradiopi.playback import radio
from test_knob_channels import _dial, _setup, _twist, _url
from test_radio import Counting, FakeStream, _drain, _station

BUSY = "the dongle is busy with a satellite pass: try again in 4 minutes"
DAB = {"name": "BBC Radio 2", "url": "http://pi2:8074/audio?band=dab&hold=225.498"}


def _refusing(body: bytes, ctype: str, code: int = 400):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): ...

        def do_GET(self):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/audio"


@pytest.mark.parametrize("body, ctype, why", [
    (json.dumps({"error": BUSY}).encode(), "application/json", BUSY),
    (b'{"error": ""}', "application/json", "the station said 400 Bad Request"),
    (b'["error"]', "application/json", "the station said 400 Bad Request"),
    (b"not json", "application/json", "the station said 400 Bad Request"),
    (b"<h1>No</h1>", "text/html", "the station said 400 Bad Request"),
])
def test_a_refusal_is_given_in_the_receivers_own_words(body, ctype, why) -> None:
    httpd, url = _refusing(body, ctype)
    try:
        s = radio.RadioStream(url)
        s.start()
        _drain(s, 10)
        assert s.ended == why
        s.close()
    finally:
        httpd.shutdown()


def test_busy_is_told_from_other_reasons() -> None:
    assert radio.busy(BUSY) == ("busy with a satellite pass", "4 minutes")
    for why in (None, "", "the station said 400 Bad Request", "no such band", "the station stopped sending"):
        assert radio.busy(why) is None


def test_every_wait_the_receiver_asks_for_is_understood() -> None:
    source = Path(__file__).parents[2] / "receiver" / "sleepradio_receiver.py"
    if not source.exists():
        pytest.skip("the receiver isn't beside the app here")
    says = re.findall(r'ValueError\(f?"(the dongle is [^\n]*try again in [^\n]*)"\)', source.read_text())
    assert len(says) >= 2 and all(radio.busy(s) for s in says)


class Refused(FakeStream):
    def __init__(self, url, why=BUSY):
        super().__init__(url, blocks=0)
        self.why = why

    def start(self):
        self.ended = self.why

    def read(self, timeout=0.1):
        return None


def _waiting(tmp_path, monkeypatch, refusals=4):
    """A station whose receiver refuses some times, for longer than a silent station is given, then plays."""
    FakeStream.made = []
    monkeypatch.setattr(radio, "RadioStream", lambda url: Refused(url) if len(FakeStream.made) < refusals else FakeStream(url, blocks=10_000))
    monkeypatch.setattr(station_mod, "RADIO_BUSY_RETRY_S", 0.1)
    monkeypatch.setattr(station_mod, "RADIO_GIVE_UP_S", 0.15)
    st = _station(tmp_path)
    st.tts = None
    said, seen = [], []
    st.on_busy = said.append

    def write(block):
        if st.radio_busy:
            seen.append((st.on_air.title, st.status()["source"]["busy"]))
        if st.radio_playing:
            st.after = (st.radio_busy, st.source)
            st.tune(None)
    st.output = Counting()
    st.output.write = write
    return st, said, seen


def test_a_busy_receiver_is_waited_for_and_said_once(tmp_path, monkeypatch) -> None:
    st, said, seen = _waiting(tmp_path, monkeypatch)
    st.tune(DAB)
    st._switch.clear()
    st._run_radio(st.source)
    words = "The receiver is busy with a satellite pass: starts in 4 minutes"
    assert seen and set(seen) == {(words, words)}
    assert said == ["The receiver is busy with a satellite pass. BBC Radio 2 should start in 4 minutes."]
    assert st.after[0] is None and st.after[1]["name"] == "BBC Radio 2" and st.source_error is None


def test_chosen_on_a_page_its_shown_not_said(tmp_path, monkeypatch) -> None:
    st, said, seen = _waiting(tmp_path, monkeypatch)
    st.page_chose = time.monotonic()
    st.tune(DAB)
    st._switch.clear()
    st._run_radio(st.source)
    assert seen and not said


def test_another_station_isnt_called_busy(tmp_path) -> None:
    st = _station(tmp_path)
    st.tune(DAB)
    st._receiver_busy(st.source, "busy with a satellite pass", "4 minutes")
    assert st.radio_busy
    st.tune({"name": "RP", "url": "http://rp/"})
    assert st.radio_busy is None


def test_a_full_receiver_says_so(tmp_path, monkeypatch) -> None:
    """Somebody else's receiver with no room: why it isn't heard is on the pages, until it plays."""
    FakeStream.made = []
    monkeypatch.setattr(radio, "RadioStream", lambda url: Refused(url, "the receiver is full") if len(FakeStream.made) < 2 else FakeStream(url, blocks=10_000))
    monkeypatch.setattr(station_mod, "RADIO_RETRY_S", 0.1)
    st = _station(tmp_path)
    st.tts = None
    waiting, after = [], []

    def write(block):
        if st.radio_playing:
            after.append(st.status()["source"]["trouble"])
            st.tune(None)
        elif st.radio_trouble:
            waiting.append((st.status()["source"]["trouble"], st.status()["source"]["busy"]))
    st.output = Counting()
    st.output.write = write
    st.tune(DAB)
    st._switch.clear()
    st._run_radio(st.source)
    assert waiting and set(waiting) == {("the receiver is full", None)} and after[0] is None


def test_the_dials_hiss_stops_when_the_receiver_is_busy(tmp_path) -> None:
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock)
    clock.go(0.5)
    _dial(k, clock, 1)
    k._timer_cls.fire()
    assert _url(st) == "http://bc3/" and ctl.speaker.hiss and not k.heard()
    st._receiver_busy(st.source, "busy with a satellite pass", "4 minutes")
    assert k.heard() and not ctl.speaker.hiss


def test_waiting_for_a_receiver_doesnt_undo_an_update() -> None:
    st = SimpleNamespace(music_started=False, nothing_to_play=False, radio_busy="The receiver is busy")
    assert not main._can_confirm(st, 1) and main._can_confirm(st, main.NOTHING_TO_PLAY_CONFIRM_S)


def test_its_said_in_flites_voice_or_the_plain_one_and_not_when_paused(monkeypatch) -> None:
    clip = np.ones((100, 2), np.int16)
    monkeypatch.setattr(main.plain_voice, "render", lambda text: clip * 7)
    for flite, paused, heard in ((clip * 3, False, [3]), (None, False, [7]), (clip * 3, True, [])):
        monkeypatch.setattr(main, "_speak_flite", lambda station, words: flite)
        played = []
        control = SimpleNamespace(paused=paused, play_clip=played.append)
        main._say_busy(None, control, "The receiver is busy.")
        for t in threading.enumerate():
            if t.name == "say-busy":
                t.join(5)
        assert [int(c.audio[0, 0]) for c in played] == heard
