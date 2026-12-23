"""After a power cut: back as it was, quiet at night; and a station waits for the Wi-Fi (Nightingale, 3 am, 2026-12-23)."""
import json
import time
from pathlib import Path

import pytest

from sleepradiopi import main, restart
from sleepradiopi import startup_sound as ss
from sleepradiopi.audio.speaker import SpeakerControl, SpeakerOutput
from sleepradiopi.broadcast import station as station_mod
from sleepradiopi.io import announce
from sleepradiopi.playback import radio
from test_radio import Counting, FakeStream, _station

at = lambda h, m=0, year=2026: time.struct_time((year, 12, 23, h, m, 0, 2, 357, 0))
NIGHT, DAY = at(3), at(12)


def _home(tmp_path: Path, state: dict | None, conf: dict | None = None, offline: bool = False) -> Path:
    for d in (".config/sleepradiopi", ".local/state/sleepradiopi", ".update"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".config/sleepradiopi/config.json").write_text(json.dumps({"speaker_enabled": True, **(conf or {})}))
    if state is not None:
        (tmp_path / ".local/state/sleepradiopi/speaker.json").write_text(json.dumps(state))
    (tmp_path / "wifi.json").write_text(json.dumps({"offline": offline}))
    return tmp_path


@pytest.mark.parametrize("state, now, why", [
    ({"volume": 40, "paused": True}, DAY, "paused"),
    ({"volume": 40, "paused": True}, NIGHT, "paused"),
    ({"volume": 40, "paused": False}, NIGHT, "night"),
    ({"volume": 40, "paused": False}, DAY, None),
    ({"volume": 40, "paused": False, "asked": True}, NIGHT, None),      # a restart from the page
    ({"volume": 40, "paused": True, "asked": True}, NIGHT, "paused"),
    ({"volume": 40}, NIGHT, None),                                      # shut down properly (or saved by an older version)
    (None, NIGHT, None),                                                # a new card
    ({"volume": 40, "paused": False}, at(0, year=1970), None),          # no clock at all
])
def test_back_as_it_was_and_quiet_at_night(tmp_path, state, now, why) -> None:
    assert restart.quiet(_home(tmp_path, state), now, known=True) == why


def test_the_night_is_the_pages(tmp_path) -> None:
    home = _home(tmp_path, None)
    assert [restart.is_night(home, at(*t)) for t in ((20, 59), (21, 0), (6, 59), (7, 0))] == [False, True, True, False]
    _home(tmp_path, None, {"buttons_auto": {"on": False, "night_min": 60, "day_min": 300}})
    assert [restart.is_night(home, at(h)) for h in (0, 1, 4, 5)] == [False, True, True, False]
    _home(tmp_path, None, {"buttons_auto": {"night_min": "late", "day_min": True}})
    assert restart.night_hours(home) == restart.NIGHT


def test_a_clock_that_may_be_wrong(tmp_path) -> None:
    playing = {"volume": 40, "paused": False}
    assert restart.quiet(_home(tmp_path, playing), NIGHT, known=False) == "night"            # saved minutes before the cut
    assert restart.quiet(_home(tmp_path, playing, offline=True), NIGHT, known=False) is None  # days out, maybe: it plays


def test_an_update_put_in_while_playing_plays(tmp_path) -> None:
    home = _home(tmp_path, {"volume": 40, "paused": False})
    (home / ".update" / "pending.json").write_text("{}")
    assert restart.quiet(home, NIGHT, known=True) is None


def test_no_chime_when_coming_back_quiet(tmp_path) -> None:
    assert ss.sound(_home(tmp_path / "a", {"volume": 40, "paused": True})) is None
    assert ss.sound(_home(tmp_path / "b", {"volume": 40})) is not None


# --- what's saved ------------------------------------------------------------------------

@pytest.fixture
def control(tmp_path, monkeypatch):
    from sleepradiopi.audio import speaker as speaker_mod
    monkeypatch.setattr(speaker_mod, "SAVE_AFTER_S", 0.05)
    spk = SpeakerOutput(command=["sh", "-c", "cat > /dev/null"])
    ctl = SpeakerControl(spk, lambda: None, lambda: None, state_file=tmp_path / "speaker.json", default_volume=40)
    yield ctl
    ctl.pause()


def _saved(ctl, want: dict) -> bool:
    end = time.monotonic() + 3
    while time.monotonic() < end:
        try:
            if json.loads(ctl.state_file.read_text()) == want:
                return True
        except (OSError, ValueError):
            pass
        time.sleep(0.02)
    return False


def test_playing_and_paused_are_saved_and_the_card_is_spared(control, monkeypatch) -> None:
    control.play()
    assert _saved(control, {"volume": 40, "paused": False})
    control.pause()
    assert _saved(control, {"volume": 40, "paused": True})
    from sleepradiopi.audio import speaker as speaker_mod
    monkeypatch.setattr(speaker_mod, "write_atomic", lambda *a: pytest.fail("written with nothing changed"))
    control.save_now()


def test_noise_on_a_radio_turned_to_zero_doesnt_come_back_loud(control, tmp_path, monkeypatch) -> None:
    control.play()
    control.before_zero = 40               # (as the knob does)
    control.set_volume(0)
    control.pause()
    assert _saved(control, {"volume": 40, "paused": True, "zero": True})
    monkeypatch.setattr(restart, "is_night", lambda home: False)
    home = _home(tmp_path / "h", json.loads(control.state_file.read_text()))
    assert restart.quiet(home, DAY, known=True) == "paused" and restart.noise_stays_off(home)
    assert not restart.noise_stays_off(_home(tmp_path / "i", {"volume": 40, "paused": True}))      # heard before: heard again


@pytest.mark.parametrize("how, state", [
    ({"off": True}, {"volume": 40}),
    ({}, {"volume": 40, "paused": False, "asked": True}),
    ({"playing": False}, {"volume": 40, "paused": True, "asked": True}),
])
def test_leaving_on_purpose_is_final(control, how, state) -> None:
    control.play()
    control.leave(**how)
    control.pause()                       # (the page silences it as it goes)
    time.sleep(0.2)
    control.save_now()
    assert json.loads(control.state_file.read_text()) == state


# --- waiting for the network -------------------------------------------------------------

def _run(tmp_path, monkeypatch, night: bool, wifi_gone, sounded: bool, plays_after: float | None = None, limit=3.0):
    """A station that (after some sound, if sounded) only fails, unless plays_after s have gone. -> (station, paused?)"""
    for name, s in (("RADIO_GIVE_UP_S", 0.2), ("RADIO_RETRY_S", 0.05), ("NETWORK_WAIT_S", 1.0), ("NETWORK_BOOT_S", 0.5),
                    ("NETWORK_GRACE_S", 1.2)):
        monkeypatch.setattr(station_mod, name, s)
    t0, made = time.monotonic(), []

    def stream(url):
        made.append(url)
        back = plays_after is not None and time.monotonic() - t0 > plays_after
        s = FakeStream(url, blocks=10_000 if back else 20 if sounded and len(made) == 1 else 0)
        if not s.left:
            s.ended = "couldn't find the station (is the radio online?)"
            s.read = lambda timeout=0.1: None
        s.back = back
        return s
    monkeypatch.setattr(radio, "RadioStream", stream)
    st = _station(tmp_path)
    st.tts, paused = None, []
    st.wifi_gone, st.is_night = wifi_gone, lambda: night
    st.on_silent_night = lambda: paused.append(time.monotonic() - t0)
    st.output = Counting()
    st.output.write = lambda block: (st.radio_playing and getattr(st.radio_stream, "back", False) and st._switch.set(),
                                     time.monotonic() - t0 > limit and st._switch.set(), time.sleep(0.005))
    st.tune({"name": "RP", "url": "http://rp/"})
    st._switch.clear()
    st._network = (-1e9, -1e9, False)
    st._run_radio(st.source)
    return st, paused


def test_a_station_waits_for_the_wifi_and_carries_on(tmp_path, monkeypatch) -> None:
    st, paused = _run(tmp_path, monkeypatch, False, lambda: True, True, plays_after=0.6)
    assert st.source["name"] == "RP" and st.source_error is None and not paused


def test_by_day_the_wait_ends_in_the_show(tmp_path, monkeypatch) -> None:
    st, paused = _run(tmp_path, monkeypatch, False, lambda: True, True)
    assert st.source is None and "RP" in st.source_error and not paused


def test_at_night_it_never_turns_into_the_show(tmp_path, monkeypatch) -> None:
    """The Wi-Fi back but no internet behind it yet, say: waited for, then paused, still tuned."""
    st, paused = _run(tmp_path, monkeypatch, True, lambda: False, True)
    assert st.source["name"] == "RP" and len(paused) == 1 and paused[0] >= 1.0


def test_a_dead_station_still_gives_way_at_once(tmp_path, monkeypatch) -> None:
    for night in (False, True):
        t0 = time.monotonic()
        st, paused = _run(tmp_path / str(night), monkeypatch, night, lambda: False, False)
        assert st.source is None and not paused and time.monotonic() - t0 < 2


# --- the words ---------------------------------------------------------------------------

def test_the_wifi_gone_and_back_are_said_by_day_only() -> None:
    class Voice:
        said: list = []

        def say(self, lines, tune, wait=0, plain=False):
            self.said.append(lines[0])
            return True
    now, wanted = [0.0], [True]
    voice = Voice()
    w = main.WifiWords(voice, lambda: wanted[0], clock=lambda: now[0])
    gone, on = {"mode": "connecting", "reconnecting": True}, {"mode": "station"}

    def drop(for_s):
        voice.said.clear()
        w.step(on)
        w.step(gone)
        now[0] += for_s
        w.step(gone)
        w.step(gone)
        w.step(on)
        w.step(on)
        return list(voice.said)
    assert drop(5) == []                                               # a blip
    assert drop(60) == [announce.WIFI_GONE, announce.WIFI_BACK]
    wanted[0] = False                                                  # night, or paused
    assert drop(60) == []
    voice.said.clear()
    w.step(gone)
    now[0] += 60
    w.step(gone)
    wanted[0] = True                                                   # (it comes back after 7: nothing was said, so nothing now)
    w.step(on)
    assert voice.said == []


def test_day_after_all_plays_once_the_time_is_known(tmp_path, monkeypatch) -> None:
    class Control:
        paused, played = True, 0

        def play(self):
            self.played += 1
    for night, paused, plays in ((False, True, 1), (True, True, 0), (False, False, 0)):
        looks = iter([False, False, True])
        monkeypatch.setattr(main.restart_mod, "clock_known", lambda: next(looks, True))
        monkeypatch.setattr(main.restart_mod, "is_night", lambda home: night)
        monkeypatch.setattr(main.time, "sleep", lambda s: None)
        c = Control()
        c.paused = paused
        main._play_if_day(c, tmp_path)
        assert c.played == plays
