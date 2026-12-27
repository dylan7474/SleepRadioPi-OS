"""Noise reduction for receivers (audio/denoise.py)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest

from sleepradiopi.audio import denoise, pcm
from sleepradiopi.broadcast.station import _is_broadcast, _is_receiver
from sleepradiopi.config.settings import load
from sleepradiopi.web.server import make_handler

RATE = pcm.SAMPLE_RATE


def _played(d, x, size=4096):                      # (as the station gives it: a block at a time)
    return np.concatenate([d.process(x[i:i + size]) for i in range(0, len(x), size)])


def _rms(x) -> float:
    return float(np.sqrt(np.mean(x.astype(float) ** 2)))


def test_the_hiss_goes_down_and_the_voice_stays() -> None:
    rng = np.random.default_rng(1)
    t = np.arange(RATE * 8) / RATE
    hiss = rng.standard_normal(len(t)) * 1500
    # a "voice": a few tones that come and go, a syllable at a time
    said = (np.sin(2 * np.pi * 3 * t) > 0.2) * (np.sin(2 * np.pi * 400 * t) + 0.6 * np.sin(2 * np.pi * 1100 * t) + 0.4 * np.sin(2 * np.pi * 2300 * t)) * 5000
    x = np.repeat(np.clip(hiss + said, -32768, 32767).astype(np.int16)[:, None], pcm.CHANNELS, axis=1)
    speaking = (np.sin(2 * np.pi * 3 * t) > 0.5)
    gaps = (np.sin(2 * np.pi * 3 * t) < -0.3)
    left = {}
    for level in ("light", "strong"):
        y = _played(denoise.Denoiser(level), x)
        assert y.dtype == np.int16 and y.shape[1] == pcm.CHANNELS and 0 <= len(x) - len(y) < denoise.FRAME     # the same, half a frame late
        assert np.array_equal(y[:, 0], y[:, 1])
        late = denoise.FRAME // 2
        was, now = x[late * 0:len(y), 0], y[:, 0]
        keep = np.arange(len(now)) > RATE * 4                                       # (once it has learnt the noise)
        down = 20 * np.log10(_rms(was[gaps[:len(now)] & keep]) / _rms(now[gaps[:len(now)] & keep]))
        voice = 20 * np.log10(_rms(was[speaking[:len(now)] & keep]) / _rms(now[speaking[:len(now)] & keep]))
        left[level] = down
        assert voice < 2.0, (level, voice)                                           # the voice is all but untouched
    assert 5 < left["light"] < 10 and 12 < left["strong"] < 19                       # the hiss between words: down, to a floor, never gone


def test_a_fresh_one_turns_the_hiss_down_from_the_start() -> None:
    # The first frame is half silence: it once passed for the quietest moment there had ever been, so for the first 2.5 s the hiss was
    # under-estimated and turned down far less (strong: about 11 dB at first, 17 once settled). A fresh one is now within a few dB.
    rng = np.random.default_rng(12)
    t = np.arange(RATE * 6) / RATE
    hiss = rng.standard_normal(len(t)) * 1500
    on = np.sin(2 * np.pi * 3 * t)
    said = (on > 0.2) * (np.sin(2 * np.pi * 400 * t) + 0.6 * np.sin(2 * np.pi * 1100 * t) + 0.4 * np.sin(2 * np.pi * 2300 * t)) * 5000
    x = np.repeat(np.clip(hiss + said, -32768, 32767).astype(np.int16)[:, None], pcm.CHANNELS, axis=1)
    gaps = on < -0.3
    for fresh in (lambda: denoise.Denoiser("light"), lambda: denoise.Denoiser("strong"), denoise.Rig):
        y = _played(fresh(), x)
        n = len(y)

        def down(a, b):                                                             # the hiss between words, down by this many dB in a..b seconds
            m = gaps[:n] & (t[:n] >= a) & (t[:n] < b)
            return 20 * np.log10(_rms(x[:n, 0][m]) / _rms(y[:n, 0][m]))
        assert down(0.5, 1.5) > down(4.0, 6.0) - 3.5, (fresh, down(0.5, 1.5), down(4.0, 6.0))


def test_the_rig_level_keeps_the_voice_and_takes_out_a_whistle() -> None:
    rng = np.random.default_rng(4)
    t = np.arange(RATE * 10) / RATE
    hiss = rng.standard_normal(len(t)) * 1500
    on = np.sin(2 * np.pi * 3 * t)
    # a "voice": tones that come and go a syllable at a time, and move about in pitch as a voice does
    pitch = np.cumsum(1 + 0.2 * np.sin(2 * np.pi * 0.7 * t) + 0.1 * np.sin(2 * np.pi * 2.3 * t)) / RATE   # (a fifth either way: a held note is a whistle)
    said = (on > 0.2) * (np.sin(2 * np.pi * 400 * pitch) + 0.6 * np.sin(2 * np.pi * 1100 * pitch) + 0.4 * np.sin(2 * np.pi * 2100 * pitch)) * 5000
    whistle = np.sin(2 * np.pi * 1700 * t) * 4000                                   # (it stays put: a voice doesn't)
    rumble = np.sin(2 * np.pi * 60 * t) * 4000 + np.sin(2 * np.pi * 6000 * t) * 4000  # (and nothing outside the voice's band gets through)
    x = np.repeat(np.clip(hiss + said + whistle + rumble, -32768, 32767).astype(np.int16)[:, None], pcm.CHANNELS, axis=1)
    y = _played(denoise.Rig(), x)
    assert y.dtype == np.int16 and y.shape[1] == pcm.CHANNELS and 0 <= len(x) - len(y) < denoise.FRAME
    was, now = x[:, 0], y[:, 0]

    def line(sig, hz, a=RATE * 6, b=RATE * 9):                                       # how strong one frequency is, once it has settled
        seg = sig[a:b].astype(float)
        return abs(np.dot(seg, np.exp(-2j * np.pi * hz * np.arange(len(seg)) / RATE))) / len(seg)
    assert 20 * np.log10(line(was, 1700) / line(now, 1700)) > 15                     # the whistle: notched out
    assert 20 * np.log10(line(was, 60) / line(now, 60)) > 30 and 20 * np.log10(line(was, 6000) / line(now, 6000)) > 30
    settled = np.arange(len(now)) > RATE * 6
    speaking, gaps = (on[:len(now)] > 0.5) & settled, (on[:len(now)] < -0.3) & settled
    assert abs(20 * np.log10(_rms(now[speaking]) / _rms(said[:len(now)][speaking]))) < 2.5   # the voice: all but as it was
    in_band = 1500 * np.sqrt((denoise.RIG_BAND[1] - denoise.RIG_BAND[0]) / (RATE / 2))       # the hiss that's in the voice's band
    assert 20 * np.log10(in_band / _rms(now[gaps])) > 6                              # between words: down (these gaps are a tenth of a second)
    assert np.array_equal(_played(denoise.Rig(), x[:RATE], size=777), denoise.Rig().process(x[:RATE]))   # however it's cut up


def test_blocks_of_any_size_and_one_channel() -> None:
    rng = np.random.default_rng(2)
    x = (rng.standard_normal(RATE) * 3000).astype(np.int16)
    whole = denoise.Denoiser("light").process(x)
    pieces = _played(denoise.Denoiser("light"), x, size=333)
    assert whole.ndim == 1 and np.array_equal(whole, pieces)                         # however it's cut up
    assert len(denoise.Denoiser("light").process(x[:100])) == 0                      # (less than half a frame: kept for next time)
    assert denoise.Denoiser("light").process(np.zeros((0, 2), dtype=np.int16)).shape == (0, 2)


def test_the_switch_follows_the_setting(monkeypatch) -> None:
    rng = np.random.default_rng(3)
    x = np.repeat((rng.standard_normal(RATE * 4) * 3000).astype(np.int16)[:, None], 2, axis=1)
    sw = denoise.Switch()
    monkeypatch.setattr(denoise, "LEVEL", "off")
    assert sw.process(x) is x                                                        # off: the block itself
    monkeypatch.setattr(denoise, "LEVEL", "strong")
    assert _rms(sw.process(x)[-RATE:]) < _rms(x) * 0.3                               # steady noise: well down
    monkeypatch.setattr(denoise, "LEVEL", "light")
    light = sw.process(x)
    assert _rms(x) * 0.3 < _rms(light[-RATE:]) < _rms(x) * 0.6                        # a change of level: started afresh
    monkeypatch.setattr(denoise, "LEVEL", "off")
    assert sw.process(x) is x
    monkeypatch.setattr(denoise, "LEVEL", "rig")
    assert sw._denoiser is None and len(sw.process(x)) and isinstance(sw._denoiser, denoise.Rig)
    assert denoise.clean_level(None) == "off" and denoise.clean_level("Strong") == "strong" and denoise.clean_level("rig") == "rig"
    with pytest.raises(ValueError):
        denoise.clean_level("loud")


def test_it_is_for_receivers_whatever_kind() -> None:
    for url in ("http://rx.local:8074/audio?band=2m", "http://rx.local:8074/audio?band=fm&hold=96.6", "http://rx.local:8074/audio?freq=145.5",
                "http://kiwi.example:8073/?f=7150.00lsb", "http://owrx.example:8073/#freq=145500000,mod=nfm"):
        assert _is_receiver(url), url
    for url in ("http://stream.example/live.mp3", "ysf://a.example:42000/A", "fcs://FCS00290/X"):
        assert not _is_receiver(url), url


def test_the_setting_from_the_web(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(denoise, "LEVEL", "off")
    conf = tmp_path / "config.json"
    conf.write_text("{}")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None, None, None, conf))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    try:
        assert call("/api/rx/nr", {"level": "strong"}) == (200, {"nr": "strong"}) and denoise.LEVEL == "strong" and load(conf).noise_reduction == "strong"
        for bad in ({"level": "loud"}, {"level": 3}, {}):
            assert call("/api/rx/nr", bad)[0] == 400 and denoise.LEVEL == "strong"
        assert call("/api/rx/nr", {"level": "rig"}) == (200, {"nr": "rig"}) and load(conf).noise_reduction == "rig"
        assert call("/api/rx/nr", {"level": "off"}) == (200, {"nr": "off"}) and load(conf).noise_reduction == "off"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_dab_and_broadcast_fm_are_played_without_it() -> None:
    own = "http://192.168.50.4:8074/audio?"
    for q in ("band=dab", "band=dab&hold=218.722", "band=fm&hold=95.0", "freq=95.0&mode=wfm"):
        assert _is_receiver(own + q) and _is_broadcast(own + q), q
    for q in ("band=2m", "band=marine&hold=156.8", "freq=145.5", "freq=145.5&mode=nfm", "freq=7.1&mode=lsb", "freq=9.41&mode=am"):
        assert not _is_broadcast(own + q), q
    owrx = "http://sdr.example.org:8073/#freq=95000000,mod=wfm"
    assert _is_broadcast(owrx) and not _is_broadcast("http://sdr.example.org:8073/#freq=145500000,mod=nfm")
    assert not _is_broadcast("http://kiwi.example.org:8073/?f=7150.00lsbz10")

    class Moved:                                     # (retuned from the page since it started)
        spec = {"kind": "owrx", "mode": "nfm"}
    assert not _is_broadcast(owrx, Moved())


@pytest.mark.parametrize("query, cleaned", [("band=dab&hold=218.722", False), ("band=fm&hold=95.0", False), ("band=2m", True)])
def test_the_station_cleans_a_voice_channel_but_not_dab_or_fm(tmp_path: Path, monkeypatch, query, cleaned) -> None:
    """The playing itself, with the setting at "rig" (12-27: DAB came out as 250 to 2900 Hz, "like AM")."""
    from sleepradiopi.playback import radio
    from test_offline import _station
    from test_radio import Counting, FakeStream
    monkeypatch.setattr(denoise, "LEVEL", "rig")
    monkeypatch.setattr(radio, "RadioStream", lambda url: FakeStream(url, blocks=10_000))
    seen = []
    monkeypatch.setattr(denoise.Switch, "process", lambda self, block: seen.append(1) or block)
    st = _station(tmp_path)
    st.tts = None
    st.tune({"name": "It", "url": f"http://192.168.50.4:8074/audio?{query}"})
    st.output = Counting(after=20, then=lambda: st.tune(None))
    st._switch.clear()
    st._run_radio(st.source)
    assert st.output.blocks == 20 and bool(seen) == cleaned
