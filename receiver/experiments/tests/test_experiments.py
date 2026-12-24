"""The experiments, on made-up signals (no dongle, no network, no orbits fetched)."""
import datetime as dt
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
import common  # noqa: E402
import devfeed  # noqa: E402
import dsc  # noqa: E402
import dsc_listen  # noqa: E402
import iss_rec  # noqa: E402
import made_up  # noqa: E402
import rollcall  # noqa: E402

lame = pytest.mark.skipif(not shutil.which("lame"), reason="needs lame")
T0 = dt.datetime(2026, 12, 22, 12)
# (the space station's orbit, as published on that day: good enough for ever, for this)
ISS = ("1 25544U 98067A   26356.50000000  .00016000  00000-0  29000-3 0  9990", "2 25544  51.6300 120.0000 0003000  90.0000 270.0000 15.49500000500000")


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", str(tmp_path / "data"))
    monkeypatch.setattr(common, "RUN", str(tmp_path / "run"))
    monkeypatch.setattr(devfeed, "RUN", str(tmp_path / "run"))
    monkeypatch.setattr(common, "WINDOWS", [])
    (tmp_path / "run").mkdir()


@pytest.fixture
def sat():
    api = pytest.importorskip("sgp4.api")
    return api.Satrec.twoline2rv(*ISS)


def test_settings_must_say_where_the_aerial_is(tmp_path):
    p = tmp_path / "s.json"
    for text in ("", "{}", '{"lat": 51}'):
        p.write_text(text)
        with pytest.raises(SystemExit):
            common.settings(str(p))
    p.write_text('{"lat": 51, "lon": 1}')
    assert common.settings(str(p))["keep_days"] == 30


def test_balloon_hours_come_from_the_background_service_and_are_kept(monkeypatch):
    monkeypatch.setattr(common, "ask", lambda p, *a, **k: {"sonde_windows_utc": ["22:45-01:30", "10:45-13:30"]})
    h = common.balloon_hours()
    assert h == [(1363, 1440), (0, 91), (643, 811)]
    at = lambda h_, m: common.in_hours(dt.datetime(2026, 1, 1, h_, m), h)
    assert at(23, 0) and at(0, 30) and at(11, 0) and not at(1, 31) and not at(9, 0)
    monkeypatch.setattr(common, "ask", lambda p, *a, **k: {"error": "no answer"})
    assert common.balloon_hours() == h


def test_claims_keep_the_others_away_only_while_the_service_runs(tmp_path):
    a, b = T0, T0 + dt.timedelta(minutes=10)
    common.claim("rollcall", a, b, "RS-44")                                      # (no folder: not run as the service)
    assert common.claims() == []
    (tmp_path / "run/sleepradio-rollcall").mkdir()
    common.claim("rollcall", a, b, "RS-44")
    assert common.claims() == [(a, b, "RS-44")] and common.claims(but="rollcall") == []
    common.claim("rollcall")
    assert common.claims() == []


def test_channel_70_and_ships_stop_a_minute_before_a_claim(tmp_path, monkeypatch):
    (tmp_path / "run/sleepradio-rollcall").mkdir()
    monkeypatch.setattr(dsc_listen, "balloon_hours", lambda: [(13 * 60, 14 * 60)])
    monkeypatch.setattr(dsc_listen, "utc", lambda: T0)
    assert dsc_listen.room() == dsc_listen.SPELL
    common.claim("rollcall", T0 + dt.timedelta(minutes=5), T0 + dt.timedelta(minutes=15), "RS-44")
    assert dsc_listen.room() == 240
    monkeypatch.setattr(devfeed, "now", lambda: T0)
    monkeypatch.setattr(devfeed, "balloon_hours", lambda: [])
    monkeypatch.setattr(devfeed, "ask", lambda *a: {"job": "scan433"})
    assert devfeed.clear(135) == "" and "RS-44" in devfeed.clear(300)
    monkeypatch.setattr(dsc_listen, "utc", lambda: T0 + dt.timedelta(minutes=20))        # (still at its messages: not yet)
    assert dsc_listen.room() < 0
    monkeypatch.setattr(dsc_listen, "utc", lambda: T0 + dt.timedelta(minutes=65))
    assert dsc_listen.room() == 0


def test_passes_and_doppler(sat):
    ps = common.passes(sat, T0, 24, 5, 10)
    assert 3 <= len(ps) <= 8
    for a, b, top in ps:
        assert dt.timedelta(minutes=2) < b - a < dt.timedelta(minutes=11) and 10 <= top <= 90
    a, b, _ = max(ps, key=lambda p: p[2])
    d = [common.doppler(sat, t, 437.8e6) for t in (a, a + (b - a) / 2, b)]
    assert 7000 < d[0] < 11000 and abs(d[1]) < 4000 and -11000 < d[2] < -7000      # (coming, overhead, going)


def test_the_plan_keeps_out_of_balloon_hours_claims_and_too_many(sat, monkeypatch):
    monkeypatch.setattr(rollcall, "SATS", [("ISS", 25544, 437.8e6, 24000, (700,), "fm")])
    monkeypatch.setattr(rollcall, "tle", lambda n: sat)
    monkeypatch.setattr(rollcall, "BOOK", {})
    monkeypatch.setattr(rollcall, "balloon_hours", lambda **k: [])
    end = T0 + dt.timedelta(hours=24)
    a, b, _, s, _ = rollcall.plan(T0, end, {})
    assert s[0] == "ISS" and a > T0
    a2 = rollcall.plan(T0, end, {}, [(a, b, "somebody")])[0]
    assert a2 >= b
    m = a.hour * 60 + a.minute
    monkeypatch.setattr(rollcall, "balloon_hours", lambda **k: [(m, m + 1)])
    assert rollcall.plan(T0, end, {})[0] >= b
    monkeypatch.setattr(rollcall, "balloon_hours", lambda **k: [])
    assert rollcall.plan(T0, end, {("ISS", T0.date()): 4, ("ISS", end.date()): 4}) is None
    assert rollcall.ends("2026-12-24T23:00") == dt.datetime(2026, 12, 24, 23) and rollcall.ends().year == 9000


@pytest.mark.parametrize("sig, want", [((-15000, 140, 3), True), (None, False)])
def test_a_satellite_is_told_from_birdies(sig, want):
    """Something moving with the Doppler is heard; steady lines and a chattering sensor are not."""
    g = np.random.default_rng(3)
    secs, bins = 480, 2 * rollcall.KEEP + 1
    f = (np.arange(bins) - bins // 2) * rollcall.BIN
    dop = 9500 * -np.tanh((np.arange(secs) - secs / 2) / 120)
    P = 10 ** ((30 + g.normal(0, .37, (secs, bins))) / 10)
    for k in range(12):
        q = g.integers(20, bins - 20)
        P[:, q] += 10 ** (g.uniform(30, 50) / 10) * (np.ones(secs) if k % 3 else (np.arange(secs) // 40 % 3 == 0))
    P[:, bins // 2 + 40] += 2000 * (g.random(secs) < .15)
    if sig:
        for i in range(150, 400):
            P[i, abs(f - sig[0] - dop[i]) < rollcall.BIN / 2] += 1000 * 10 ** (sig[2] / 10)
    r = rollcall.find(10 * np.log10(P), dop, 38000, (140, 700))
    assert r["heard"] is want
    if want:
        assert abs(r["hz"] - sig[0]) < 2 * rollcall.BIN and 150 <= r["at"] <= 400


def test_big_files_go_after_a_while_and_results_stay():
    d = common.folder("rollcall")
    for n in ("old.npz", "old.json", "new.npz"):
        open(f"{d}/{n}", "w").close()
    for n in ("old.npz", "old.json"):
        os.utime(f"{d}/{n}", (time.time() - 40 * 86400,) * 2)
    rollcall.tidy()
    assert sorted(os.listdir(d)) == ["new.npz", "old.json"]


def test_dsc_reads_calls_and_invents_none():
    rng = np.random.default_rng(1)
    for i in range(6):
        m = made_up.call("002320001", "23500%04d" % i, 10 + i)
        got = dsc.decode(made_up.heard(m, 14, 400, rng))[0]
        assert len(got) == 1 and got[0][2]["raw"] == m and got[0][2]["channel"] == 10 + i
    n = 40 * 24000
    assert dsc.decode((rng.normal(size=n) + 1j * rng.normal(size=n)).astype(np.complex64))[0] == []


def test_channel_70_from_the_dongles_bytes_to_the_file(tmp_path):
    rng = np.random.default_rng(5)
    z = np.zeros(45 * 24000, np.complex64)
    sent = []
    for i, t in enumerate((3, 9.4, 19.7, 21.0, 40.9)):                              # (some across the joins)
        m = made_up.call("002320001", "23500%04d" % (1000 + i), 10 + i)
        y = made_up.clean(m, 400) * 10 ** (14 / 20) * (12500 / 24000) ** .5
        z[int(t * 24000):int(t * 24000) + len(y)] += y
        sent.append(m)
    raw = bytearray()
    n = 120000
    osc = np.exp(2j * np.pi * dsc_listen.OFF * np.arange(n) / dsc_listen.FS) * 4
    for k in range(90):
        x = np.repeat(z[k * 12000:(k + 1) * 12000], 10) * osc + (rng.normal(size=n) + 1j * rng.normal(size=n)) / 2 ** .5 * 4 * 10 ** .5
        raw += np.clip(np.stack([x.real, x.imag], 1) + 127.5, 0, 255).astype(np.uint8).tobytes()
    q = queue.Queue(6)                                       # (a thread here: a fork after numpy has started its own threads can hang)
    w = threading.Thread(target=dsc_listen.worker, args=(q, str(tmp_path)), daemon=True)
    w.start()
    assert dsc_listen.run(io.BytesIO(raw), q, T0) == 45
    q.put(None)
    w.join(60)
    got = [json.loads(x)["raw"] for x in open(tmp_path / "calls.jsonl")]
    assert got == sent and len(os.listdir(tmp_path / "clips")) == 5


@lame
def test_the_space_stations_voice_is_followed(tmp_path):
    secs, fs = 30, iss_rec.FS
    rng = np.random.default_rng(1)
    t = np.arange(secs * fs) / fs
    f = (iss_rec.F0 - iss_rec.TUNE) + 9800 - 19600 * t / secs + 3000 * np.sin(2 * np.pi * 1000 * t)
    z = 6 * ((t >= 10) & (t < 20)) * np.exp(2j * np.pi * np.cumsum(f) / fs) + rng.normal(0, 8, len(t)) + 1j * rng.normal(0, 8, len(t))
    b = np.clip(np.stack([z.real, z.imag], 1) + 127.4, 0, 255).astype(np.uint8).tobytes()
    base = str(tmp_path / "iss")
    on = iss_rec.signal_at(iss_rec.demod(io.BytesIO(b), lambda x: 9800 - 19600 * x / secs, base))
    assert on[0] == 10 and on[-1] == 19.5 and len(on) == 20
    subprocess.run(["lame", "--quiet", "--decode", base + ".mp3", base + ".wav"], check=True)
    w = np.frombuffer(open(base + ".wav", "rb").read()[44:], np.int16)[12 * 24000:19 * 24000].astype(float)
    P = np.abs(np.fft.rfft(w * np.hanning(len(w)))) ** 2
    assert abs(np.fft.rfftfreq(len(w), 1 / 24000)[P.argmax()] - 1000) < 2


def test_every_feed_is_there_and_the_ships_outlive_a_restart(monkeypatch):
    monkeypatch.setattr(devfeed, "sh", lambda *a, **k: "")
    ship = {"mmsi": 235000001, "shipname": "MADE UP", "lat": 51.6, "lon": 0.1, "type": 1, "signalpower": -40.0, "to_bow": 50, "to_stern": 10}
    devfeed.heard(ship, time.time())
    devfeed.TURNS.append([time.time() - 200, time.time() - 80, "1 messages, 1 ships", 1])
    try:
        for again in (False, True):
            devfeed.CACHE.update(d=None, t=0)
            devfeed.build()
            feeds = {f["key"]: f for f in json.loads(devfeed.CACHE["d"])["feeds"]}
            assert {"time", "log", "sats", "next", "heard", "ships", "calls", "iss", "dongle"} == set(feeds)
            assert not [f for f in feeds.values() if "went wrong" in f["about"]]
            row = dict(zip(feeds["ships"]["columns"], feeds["ships"]["rows"][0]))
            assert row["name"] == "MADE UP" and row["length m"] == 60 and 7 < row["nm"] < 9.5
            assert [x for x in feeds["time"]["lanes"] if x["name"] == "Ships (AIS)"][0]["spans"]
            assert "not running" in feeds["next"]["about"] and feeds["next"]["rows"] == []
            devfeed.keep_memory()
            devfeed.SHIPS.clear()
            devfeed.TURNS.clear()
            devfeed.remember()
    finally:
        devfeed.SHIPS.clear()
        devfeed.TURNS.clear()


def test_the_next_passes_say_where_they_go_and_who_listens(monkeypatch):
    Satrec = pytest.importorskip("sgp4.api").Satrec
    now = dt.datetime(2026, 12, 22, 12, 0)
    monkeypatch.setattr(rollcall, "utc", lambda: now)
    monkeypatch.setattr(rollcall, "SATS", [q for q in rollcall.SATS if q[0] == "ISS"])
    monkeypatch.setattr(rollcall, "tle", lambda n: Satrec.twoline2rv(*ISS))
    monkeypatch.setattr(rollcall, "tried", lambda: {})
    monkeypatch.setattr(rollcall, "balloon_hours", lambda **k: [])
    monkeypatch.setattr(rollcall, "BOOK", {})
    monkeypatch.setattr(devfeed, "now", lambda: now)
    monkeypatch.setattr(devfeed, "PLAN", [0, [], False])
    monkeypatch.setattr(devfeed, "CALLING", lambda: True)
    monkeypatch.setattr(devfeed, "sh", lambda *a, **k: "")
    monkeypatch.setattr(rollcall, "ends", lambda: dt.datetime(9000, 1, 1))
    devfeed.work_out()
    f = devfeed.f_next()
    assert f["rows"] and {r[4] for r in f["rows"]} == {"yes"}
    for r in f["rows"]:
        points = [tuple(map(int, x.split())) for x in r[5].split(";")]
        assert len(r[5]) <= 60 and len(points) == 8 and max(e for e, _ in points) <= r[3] + 1 and all(8 <= points[i][0] <= 12 for i in (0, -1))
    first = devfeed.PLAN[1][0][0]
    start = (first - dt.timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S")
    monkeypatch.setattr(devfeed, "sh", lambda *a, **k: f"TimersCalendar={{ OnCalendar=x ; next_elapse=Tue {start} UTC }}")
    monkeypatch.setattr(devfeed, "CALLING", lambda: False)
    assert [r[4] for r in devfeed.f_next()["rows"]] == ["recorded"] + ["no"] * (len(f["rows"]) - 1)


def test_messages_and_tracks_from_what_is_kept(monkeypatch):
    base = devfeed.folder("rollcall") + "/1222-1200-RS-44"
    try:
        Path(base + ".json").write_text(json.dumps({"sat": "RS-44", "start": "2026-12-22T12:00:00", "top": 40, "heard": True, "at": 20, "sky": [[10 + i, 5 * i] for i in range(20)], "seconds": 200}))
        Path(base + ".messages.txt").write_text(json.dumps({"messages": [{"at": f"2026-12-22 12:0{i}:00", "mode": "FT4", "mhz": 435.61, "text": "CQ M0ABC IO91"} for i in (1, 2)]}))
        assert devfeed.f_heard()["rows"] == [[f"2026-12-22 12:0{i}:00", "RS-44", "FT4", 435.61, "CQ M0ABC IO91"] for i in (2, 1)]
        row = [r for r in devfeed.f_sats()["rows"] if r[0] == "22/12 12:00"][0]
        assert row[-1].startswith("10 0;") and row[-1].endswith(";29 95") and row[-1].count(";") == 7
    finally:
        os.remove(base + ".json")
        os.remove(base + ".messages.txt")


def test_the_dev_service_starts_answers_and_puts_its_memory_away(tmp_path):
    env = {**os.environ, "SLEEPRADIO_DATA": str(tmp_path / "d"), "SLEEPRADIO_RUN": str(tmp_path / "run"), "PYTHONDONTWRITEBYTECODE": "1"}
    (tmp_path / "d/orbits").mkdir(parents=True)                       # (orbits it has already: a test asks nobody)
    for sat in rollcall.SATS:
        (tmp_path / f"d/orbits/{sat[1]}.txt").write_text("\n".join(ISS) + "\n")
    p = subprocess.Popen([sys.executable, devfeed.__file__, "--port", "18077", "--no-ships"], env=env, stdout=subprocess.PIPE, text=True)
    try:
        assert "serving" in p.stdout.readline()
        assert json.load(urllib.request.urlopen("http://127.0.0.1:18077/", timeout=20))["feeds"]
    finally:
        p.terminate()
        p.wait(20)
    assert (tmp_path / "d/dev/memory.json").exists()
