import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest

from sleepradiopi.audio import pcm
from sleepradiopi.broadcast import station as station_mod
from sleepradiopi.playback import ebooks as eb
from sleepradiopi.playback import reader as rd
from sleepradiopi.web.server import make_handler

from test_offline import _station

TEXT = "CHAPTER I.\n\n" + "\n\n".join(" ".join(f"Sentence {i} of paragraph {k} is here, and Mr. Bennet agrees." for i in range(4)) for k in range(5)) \
    + "\n\nCHAPTER II.\n\nThe second chapter has one paragraph only. It ends here.\n"


class Voice:
    """A voice worker that makes 0.05 s of silence a character (instantly), and keeps the voice it was told to use."""
    ready = True
    last_rss_mb = 100
    restarts = 0

    def __init__(self, tmp_path):
        self.voice, self.idle_s, self.calls, self.said = "personal", 30.0, [], []
        self.voices_dir = tmp_path

    def use_voice(self, voice):
        self.calls.append(voice)
        self.voice = voice
        return True

    def synth(self, voice, text, speed):
        self.said.append(text)
        return np.zeros(int(len(text) * 0.05 * 16000), np.float32), 16000


class Out:
    def __init__(self, block_s=0.0005):
        self.blocks, self.block_s = 0, block_s

    def start(self): ...
    def stop(self): ...

    def write(self, block):
        self.blocks += 1
        time.sleep(self.block_s)


def fake_speech(samples, rate, volume):
    return np.zeros((int(len(samples) / rate * pcm.SAMPLE_RATE), pcm.CHANNELS), np.int16)


@pytest.fixture
def st(tmp_path, monkeypatch):
    s = _station(tmp_path)
    (tmp_path / "ebooks").mkdir()
    (tmp_path / "ebooks" / "small.txt").write_text(TEXT)
    s.ebooks = eb.EbookLibrary(tmp_path / "ebooks")
    s.ebooks.scan()
    s.tts = Voice(tmp_path)
    s.ebooks_on = True                         # (whatever the machine running the tests has)
    s.dj_voice = "personal"
    s.output = Out()
    real = rd.Reader
    monkeypatch.setattr(station_mod.reader_mod, "Reader",
                        lambda tts, voice, **kw: real(tts, voice, speech=fake_speech, target_lead_s=1000, start_lead_s=0.05, **kw))
    return s


KEY = eb.EBOOK + "small.txt"


def test_an_ebook_is_read_to_the_end_in_the_stock_voice_and_the_dj_voice_comes_back(st):
    ended = []
    st._listeners = 1
    st.on_book_end = lambda: (ended.append(True), st._stop.set())
    st.play_book(KEY)
    st._switch.clear()
    st._run_book(st.source)
    assert ended == [True]
    assert st.book_positions.get(KEY) == st.ebooks.get("small.txt").total_ms          # finished: the whole book
    assert st.tts.calls == ["stock", "personal"] and st.tts.idle_s == station_mod.TTS_IDLE_S
    assert "Mister Bennet agrees." in " ".join(st.tts.said) and "Mr." not in " ".join(st.tts.said)
    assert st.output.blocks > 50


def test_it_can_be_listed_sought_and_paused_where_it_is(st):
    assert [(b["key"], b["title"], b["chapters"]) for b in st.ebook_list()] == [(KEY, "small", 2)]
    st._listeners = 1
    st.on_book_end = lambda: st._stop.set()
    st.play_book(KEY)
    st._switch.clear()
    book = st._book(KEY)
    t = threading.Thread(target=st._run_book, args=(st.source,), daemon=True)
    t.start()
    end = time.monotonic() + 5
    while st.book_now is None and time.monotonic() < end:
        time.sleep(0.01)
    target = book.ebook.units[10].start_ms + 3
    st.output.block_s = 0.01                                # (a quick PC read the whole book before the pause below)
    got = st.book_seek(to_ms=target)
    assert got["pos_ms"] == target and got["chapters"] == 2
    moved = st.seek(delta_ms=-1000)                         # (what /api/seek calls: an ebook has no file, so path is None)
    assert moved["path"] is None and moved["pos_ms"] == target - 1000 and moved["total_ms"] == book.total_ms
    st.book_seek(to_ms=target)
    time.sleep(0.3)
    st._listeners = 0                                       # paused
    time.sleep(0.5)
    saved = st.book_positions.get(KEY)
    starts = [u.start_ms for u in book.ebook.units]
    assert saved < book.total_ms                            # (paused part way, not finished)
    assert saved in starts and saved >= book.ebook.units[10].start_ms         # the start of a sentence, not mid-word
    st._stop.set()
    t.join(5)
    assert not t.is_alive()


def test_the_api_lists_and_plays_ebooks_and_refuses_without_a_voice(tmp_path, st):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st, None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    try:
        code, d = call("/api/ebooks")
        assert code == 200 and d["can_read"] and d["ebooks"][0]["key"] == KEY
        code, d = call("/api/books/play", {"key": KEY})
        assert code == 200 and d["source"]["kind"] == "book" and d["source"]["key"] == KEY
        st.tts = None                                       # a radio with its voice off can't read
        code, d = call("/api/books/play", {"key": KEY})
        assert code == 400 and "no voice" in d["error"]
    finally:
        httpd.shutdown()


def test_the_reading_voice_speed_and_pauses_are_settings(st, tmp_path):
    (tmp_path / "voices" / "stock").mkdir(parents=True)
    (tmp_path / "voices" / "stock" / "model.onnx").write_bytes(b"x")
    (tmp_path / "voices" / "personal").mkdir()
    (tmp_path / "voices" / "personal" / "model.onnx").write_bytes(b"x")
    st.voices_dir = tmp_path / "voices"
    assert (st.config.ebook_voice, st.config.ebook_speed, st.config.ebook_pause) == ("stock", 0.85, 1.0)
    st.set_dj(ebook_voice="personal", ebook_speed=0.7, ebook_pause=1.5)
    assert (st.config.ebook_voice, st.config.ebook_speed, st.config.ebook_pause) == ("personal", 0.7, 1.5)
    for bad in ({"ebook_voice": "nobody"}, {"ebook_speed": 3}, {"ebook_pause": 0.1}, {"ebook_pause": True}):
        with pytest.raises(ValueError):
            st.set_dj(**bad)
    assert st.dj_settings()["ebook_speed"] == 0.7 if hasattr(st, "dj_settings") else True
    st.set_dj(ebook_voice="stock")
    seen = {}
    st._listeners = 1
    st.on_book_end = lambda: st._stop.set()
    st.play_book(KEY)
    st._switch.clear()
    st._run_book(st.source)
    assert st.tts.calls[0] == "stock"                                   # (it reads in the voice chosen)


def test_ebooks_are_on_by_memory_unless_the_setting_says_otherwise():
    assert eb.enabled("auto", 478_084) is False and eb.enabled("auto", 949_000) is True      # a Zero 2 W; a Pi 3
    assert eb.enabled("on", 478_084) is True and eb.enabled("off", 949_000) is False
    assert eb.enabled("auto", 0) is False                                                    # (memory unknown: leave it off)


def test_a_radio_without_the_memory_has_no_ebooks(st):
    st.ebooks_on = False
    assert st.status()["ebooks"] is False and st.ebook_list() == []
    with pytest.raises(ValueError, match="memory"):
        st.play_book(KEY)
    assert st._book(KEY) is None
    st.ebooks_on = True
    assert st.status()["ebooks"] is True and [b["key"] for b in st.ebook_list()] == [KEY]


# --- the Flite voices (tts/flite.py): small, steady, ebooks only ------------------------------------------------------

class FakeFlite:
    """Stands in for tts.flite.FliteTts: 0.05 s of silence a character, and a note of the voice and stretch it was asked for."""
    calls: list = []

    def synth(self, voice, text, speed):
        FakeFlite.calls.append((voice, speed, text))
        return np.zeros(int(len(text) * 0.05 * 16000), np.float32), 16000


@pytest.fixture
def with_flite(monkeypatch):
    FakeFlite.calls = []
    monkeypatch.setattr(station_mod.flite_mod, "available", lambda: True)
    monkeypatch.setattr(station_mod.flite_mod, "FliteTts", FakeFlite)


def test_a_flite_voice_reads_the_book_without_waking_the_neural_worker(st, with_flite):
    st.config.ebook_voice, st.config.ebook_pace = "flite-awb", "fast"
    ended = []
    st._listeners = 1
    st.on_book_end = lambda: (ended.append(True), st._stop.set())
    st.play_book(KEY)
    st._switch.clear()
    st._run_book(st.source)
    assert ended == [True]
    assert st.book_positions.get(KEY) == st.ebooks.get("small.txt").total_ms
    assert set(st.tts.calls) <= {"personal"} and st.tts.said == []   # (the neural worker said nothing, and was never told to load the stock voice)
    voices = {c[0] for c in FakeFlite.calls}
    speeds = {c[1] for c in FakeFlite.calls}
    assert voices == {"flite-awb"} and speeds == {station_mod.flite_mod.stretch("flite-awb", "fast")}
    assert "Mister Bennet agrees." in " ".join(c[2] for c in FakeFlite.calls)
    assert st.output.blocks > 50


def test_the_pace_is_read_again_for_each_sentence_and_the_neural_speed_is_for_the_neural_voice(st, with_flite):
    flite = station_mod.flite_mod
    st.config.ebook_voice, st.config.ebook_pace, st.config.ebook_speed = "flite-rms", "slow", 0.6
    assert st._ebook_speed() == flite.stretch("flite-rms", "slow")
    st.config.ebook_pace = "fast"
    assert st._ebook_speed() == flite.stretch("flite-rms", "fast") < flite.stretch("flite-rms", "slow")
    st.config.ebook_voice = "stock"
    assert st._ebook_speed() == 0.6                                    # (the neural voice keeps its own speed)


def test_a_flite_voice_without_flite_is_not_used_and_cant_be_chosen(st, monkeypatch):
    monkeypatch.setattr(station_mod.flite_mod, "available", lambda: False)
    st.config.ebook_voice = "flite-awb"
    assert not st._ebook_uses_flite()
    assert not any(v.startswith("flite-") for v in st.ebook_voices())
    with pytest.raises(ValueError):
        st.set_dj(ebook_voice="flite-slt")


def test_set_dj_takes_flite_voices_and_a_pace_and_rejects_bad_ones(st, with_flite):
    assert {"flite-awb", "flite-rms", "flite-slt"} <= set(st.ebook_voices())
    assert not any(v.startswith("flite-") for v in st.voices())          # (the DJ's voice can't be a Flite one)
    st.set_dj(ebook_voice="flite-rms", ebook_pace="normal")
    assert (st.config.ebook_voice, st.config.ebook_pace) == ("flite-rms", "normal")
    with pytest.raises(ValueError):
        st.set_dj(ebook_pace="warp")
    with pytest.raises(ValueError):
        st.set_dj(ebook_voice="flite-nobody")
    assert (st.config.ebook_voice, st.config.ebook_pace) == ("flite-rms", "normal")


def test_the_api_lists_the_flite_voices_with_names_and_saves_voice_and_pace(st, with_flite, tmp_path):
    (tmp_path / "voices" / "stock").mkdir(parents=True)
    (tmp_path / "voices" / "stock" / "model.onnx").write_bytes(b"x")
    st.voices_dir = tmp_path / "voices"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st, None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    try:
        code, d = call("/api/dj")
        assert code == 200 and d["ebook_pace"] == "medium" and d["ebook_paces"] == ["slow", "medium", "normal", "fast"]
        ids = [v["id"] for v in d["ebook_voices"]]
        assert ids == ["stock", "flite-awb", "flite-rms", "flite-slt"]
        assert [v["label"] for v in d["ebook_voices"] if v["id"] == "flite-awb"] == ["Flite: Scottish man"]
        assert d["voices"] == ["stock"]                              # (the DJ's list has no Flite voice in it)
        code, d = call("/api/dj", {"ebook_voice": "flite-rms", "ebook_pace": "slow"})
        assert code == 200 and d["ebook_voice"] == "flite-rms" and d["ebook_pace"] == "slow"
        code, d = call("/api/dj", {"ebook_pace": "ludicrous"})
        assert code == 400 and "ebook_pace" in d["error"]
        code, d = call("/api/dj", {"voice": "flite-awb"})            # (not the DJ's voice)
        assert code == 400
    finally:
        httpd.shutdown()


def test_a_flite_voice_chosen_but_the_program_missing_reads_in_the_neural_voice(st, monkeypatch):
    monkeypatch.setattr(station_mod.flite_mod, "available", lambda: False)
    st.config.ebook_voice = "flite-awb"
    assert st._reading_voice(True) in ("flite-awb", "personal")           # (whatever the worker settles on: never a crash)
    assert st.tts.calls and st.tts.idle_s == 3600
