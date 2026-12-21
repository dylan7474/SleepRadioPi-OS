"""diag.py: what the radio was doing just before an underrun, kept in memory (2026-12-21)."""
import time

import numpy as np

from sleepradiopi import diag
from sleepradiopi.audio import pcm
from sleepradiopi.audio.speaker import SpeakerOutput


def test_an_underrun_is_summed_up_from_the_moment_before():
    t = time.monotonic()
    diag.note("show", ms=20, extra=0.4)
    diag.note("show", ms=640, extra=0.05)        # a long gap, the card nearly dry
    diag.note("http", "GET /api/status", 410)
    diag.note("http", "GET /api/dial", 12)
    diag.note("fill")
    diag.note("read", ms=530)
    diag.note("make", ms=560)
    diag.note("out", ms=90)
    diag.note("pipe", ms=85)
    diag.note("io_wait", ms=3)
    s = diag.underrun("underrun!!! (at least 144.198 ms long)", now=t + 0.1)
    assert s["read_longest_ms"] == 530 and s["make_longest_ms"] == 560 and s["out_longest_ms"] == 90 and s["pipe_longest_ms"] == 85
    assert s["show_biggest_gap_ms"] == 640 and s["queued_lowest_s"] == 0.05 and s["fills"] >= 1
    assert s["page_slowest"][0] == {"what": "GET /api/status", "ms": 410}
    assert diag.underruns()[-1] is s
    line = diag.describe(s)
    assert "640 ms" in line and "GET /api/status 410 ms" in line and "longest file read 530 ms" in line and "writing to aplay 85 ms" in line


def test_old_notes_are_left_out_and_only_the_last_few_kept():
    diag.note("show", ms=999)
    s = diag.underrun("underrun", now=time.monotonic() + diag.WINDOW_S + 1)
    assert s["show_writes"] == 0 and s["show_biggest_gap_ms"] is None and "none" in diag.describe(s)
    for _ in range(diag.KEEP + 5):
        diag.underrun("underrun")
    assert len(diag.underruns()) == diag.KEEP


def test_what_aplay_says_about_an_underrun_reaches_the_log_with_the_summary(tmp_path, caplog):
    """The speaker reads aplay's stderr: an underrun line is logged with what happened before it."""
    out = tmp_path / "card.raw"
    sp = SpeakerOutput(command=["sh", "-c", f"cat > {out}; "], keep_awake=False)
    sp.command = ["sh", "-c", f"echo 'underrun!!! (at least 5.0 ms long)' >&2; cat > {out}"]
    sp._opened_once = True
    caplog.set_level("INFO")
    try:
        sp.start()
        sp.write(np.full((4096, pcm.CHANNELS), 1000, np.int16))
        end = time.monotonic() + 3
        while time.monotonic() < end and "underrun" not in caplog.text:
            time.sleep(0.02)
        assert "speaker: underrun!!! (at least 5.0 ms long) -- the 1.5 s before: programme writes" in caplog.text
    finally:
        sp.stop()


def test_the_page_lists_them_and_times_its_own_requests(tmp_path):
    import json
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from sleepradiopi.web.server import make_handler
    from test_knob_channels import RP, _presets
    st, _, conf, p = _presets(tmp_path, [RP])
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st, None, None, conf, presets=p))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        diag.underrun("underrun!!! test")
        with urllib.request.urlopen(base + "/api/diag/underruns", timeout=5) as r:
            d = json.loads(r.read())
        assert d["underruns"][-1]["message"] == "underrun!!! test"
        time.sleep(0.05)
        assert any(e[1] == "http" and e[2] == "GET /api/diag/underruns" for e in list(diag._events))
    finally:
        httpd.shutdown()


def test_a_files_reads_are_timed(tmp_path):
    """pcm.decode notes how long each wait on ffmpeg took (the card + the decoding)."""
    from sleepradiopi.audio import pcm
    import subprocess
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=0.5",
                    "-ar", "44100", "-ac", "2", str(wav)], check=True)
    before = sum(1 for e in list(diag._events) if e[1] == "read")
    blocks = list(pcm.decode(wav))
    assert blocks and sum(1 for e in list(diag._events) if e[1] == "read") > before
