"""The knob twisted left, right, left (not pressed): tuning mode, a dial over all the radio's
stations (io/channels.py)."""
from __future__ import annotations

import json
import random
from types import SimpleNamespace

import numpy as np

from sleepradiopi.audio import pcm
from sleepradiopi.config import backup
from sleepradiopi.config.settings import load
from sleepradiopi.io import channels as ch
from sleepradiopi.io.announce import beep, pip
from sleepradiopi.io.channels import KnobChannels, find_gesture, speak_name, spoken_names
from sleepradiopi.io.knob import Knob

from test_presets import RP, Control, _presets

STATIONS = [{"name": "BBC Radio 4", "url": "http://r4/", "info": ""},
            {"name": "Radio Paradise", "url": "http://rp/", "info": ""},
            {"name": "BritCom 3 - British Comedy Radio (Pumpkin FM OTRN)", "url": "http://bc3/", "info": ""},
            {"name": "40 m 7.150 LSB (Yarm KiwiSDR)", "url": "http://kiwi/", "info": ""}]


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def go(self, s): self.t += s


class Speaker(Control):
    """The speaker control: a volume the knob turns, and the setting."""
    def __init__(self, mode="spoken"):
        super().__init__()
        self.speaker = SimpleNamespace(volume=40)
        self.knob_channels = mode
        self.audio = []

    def knob(self, clicks):
        self.speaker.volume = max(0, min(100, self.speaker.volume + 2 * clicks))

    def set_volume(self, v):
        self.speaker.volume = v

    def play_clip(self, clip):
        super().play_clip(clip)
        self.audio.append(clip)


class Names:
    """The dial's made-ahead names: made[text] once it's made."""
    def __init__(self, made=None):
        self.made, self.wanted = dict(made or {}), []
    def clip(self, text): return self.made.get(text)
    def want(self, texts): self.wanted = list(texts)


def _setup(tmp_path, mode="spoken", stations=STATIONS, names=None):
    st, _, conf, p = _presets(tmp_path, [RP])
    ctl = Speaker(mode)
    p.control = ctl
    clock = Clock()
    return st, ctl, p, KnobChannels(ctl, p, stations=lambda: [dict(s) for s in stations], names=names, clock=clock), clock


def _twist(k, clock, legs=(-4, 4, -4), gap=0.08):
    for leg in legs:
        for _ in range(abs(leg)):
            k.turn(1 if leg > 0 else -1)
            clock.go(gap)


def _dial(k, clock, stations, per=ch.CLICKS_PER_STATION):
    """Turn the dial this many stations (+ right, - left), slowly enough not to be a flick."""
    for _ in range(abs(stations) * per):
        k.turn(1 if stations > 0 else -1)
        clock.go(0.3)


def _cues(ctl):
    return [c for c in ctl.audio if c.label == "Knob"]


def _url(st):
    return (st.source or {}).get("url")


# --- the twist ---------------------------------------------------------------------------

def test_the_twist_is_found_only_when_meant():
    t = 0.0
    ev = []
    def add(d, n, gap=0.08, vol=40):
        nonlocal t
        for _ in range(n):
            ev.append((t, d, vol)); t += gap
    add(-1, 4); add(1, 4); add(-1, 4)
    assert find_gesture(ev, t) == 40                          # left 4, right 4, left 4, quickly
    ev.clear(); t = 0
    add(-1, 1); add(1, 1); add(-1, 1)                           # fine-tuning the volume: a click each way
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 3); add(1, 3); add(-1, 3)                           # still too few
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 4, gap=0.5); add(1, 4, gap=0.5); add(-1, 4, gap=0.5)   # too slow (6 s)
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(1, 4); add(-1, 4); add(1, 4)                            # right-left-right: not it
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 25); add(1, 4); add(-1, 4)                          # a long turn down, then back up and down
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 4, gap=0.15); t += 0.8; add(1, 4, gap=0.15); add(-1, 4, gap=0.15)   # slack: a stop of 0.8 s
    assert find_gesture(ev, t) is not None
    ev.clear(); t = 0
    add(-1, 12, gap=0.3); t += 1.2                              # turned down slowly, a stop, then the twist
    add(-1, 4); add(1, 4); add(-1, 4)
    assert find_gesture(ev, t) is not None


def test_ordinary_volume_turning_never_tunes(tmp_path):
    """3000 random volume turns: never tuning mode (the rate over many more: the next test)."""
    st, ctl, p, k, clock = _setup(tmp_path)
    rnd = random.Random(7)
    for _ in range(3000):
        n = rnd.choice((1, 1, 1, 2, 2, 3, 5, 8))
        d = rnd.choice((-1, 1))
        if rnd.random() < 0.15:                                  # a nudge back the other way
            d = -d
        for _ in range(n):
            k.turn(d)
            clock.go(rnd.choice((0.05, 0.12, 0.3)))
        clock.go(rnd.choice((0.3, 0.7, 2.0, 10.0)))
        assert not k.active
    assert ctl.audio == [] and _url(st) is None


def test_accidental_twists_are_rare():
    """20000 random volume turns (1 to 8 clicks, either way, quick or slow, short or long
    stops): the twist found by chance at most twice (measured: once; 15 with 3 clicks a way)."""
    rnd, t, ev, hits = random.Random(7), 0.0, [], 0
    for _ in range(20000):
        n, d = rnd.choice((1, 1, 1, 2, 2, 3, 5, 8)), rnd.choice((-1, 1))
        for _ in range(n):
            ev.append((t, d, 40)); t += rnd.choice((0.05, 0.12, 0.3))
            ev = [e for e in ev if t - e[0] <= ch.GESTURE_WINDOW_S * 2]
            if find_gesture(ev, t) is not None:
                hits, ev = hits + 1, []
        t += rnd.choice((0.3, 0.7, 2.0, 10.0))
    assert hits <= 2


# --- the dial ----------------------------------------------------------------------------

def test_the_twist_puts_the_volume_back_and_the_dial_starts_at_whats_playing(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)                                                 # Radio Paradise on (2nd in the list)
    ctl.speaker.volume = 40
    _twist(k, clock)
    assert k.active and ctl.speaker.volume == 40 and k._on == 1
    clock.go(0.5)
    k.turn(1); clock.go(0.3)
    assert k._on == 1                                          # one click: not yet
    k.turn(1)
    assert k._on == 2 and ctl.speaker.volume == 40             # two: the next station
    assert _url(st) == "http://rp/"                            # nothing tunes while turning


def test_a_press_starts_the_station_and_the_dial_stays(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k.press()
    assert _url(st) == "http://bc3/" and k.active              # started; still the dial
    _dial(k, clock, 1)                                         # impatient (it's slow): on to the next
    k.press()
    assert _url(st) == "http://kiwi/" and k.active
    k.press()                                                  # pressed on the one playing: out
    assert not k.active and ctl.clips[-1] == "Knob" and len(_cues(ctl)[-1].audio) == len(pip())
    k.turn(1)
    assert ctl.speaker.volume == 42                            # the volume again
    k.press()
    assert ctl.calls[-1] == "toggle"                           # and a press pauses as ever


def test_a_press_straight_away_on_whats_playing_leaves(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock)
    k.press()
    assert not k.active and _url(st) == "http://rp/"


def test_there_is_no_timeout(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    _twist(k, clock)
    clock.go(3600)
    assert k.active


def test_the_dial_stops_at_the_ends_with_a_low_beep(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    low = len(beep((220.0,), each_s=0.25))
    _dial(k, clock, -1)                                        # up to the first
    assert k._on == 0
    _dial(k, clock, -1)                                        # past it
    assert k._on == 0 and len(_cues(ctl)[-1].audio) == low
    _dial(k, clock, 6)                                         # down past the last
    assert k._on == 3 and len(_cues(ctl)[-1].audio) == low


def test_from_nothing_playing_right_is_the_first_left_the_last(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    _twist(k, clock); clock.go(0.5)
    assert k._on is None
    _dial(k, clock, 1)
    assert k._on == 0
    st, ctl, p, k, clock = _setup(tmp_path / "b")
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, -1)
    assert k._on == 3


def test_turning_back_counts_from_there(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    for c in (1, -1, 1, -1, 1):
        k.turn(c); clock.go(0.3)
    assert k._on == 1                                          # (never 2 the same way)


def test_the_twists_own_flick_running_on_is_not_the_dial(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    _twist(k, clock, legs=(-4, 4, -9))
    assert k.active and k._on is None and k._acc == 0


def test_names_are_said_at_once_or_a_tick(tmp_path):
    made = np.ones((480, pcm.CHANNELS), np.int16)
    names = Names({"BritCom 3": made})
    st, ctl, p, k, clock = _setup(tmp_path, names=names)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    assert set(names.wanted) == {"BBC Radio 4", "Radio Paradise", "BritCom 3", "40 m 7.150 LSB"}
    _dial(k, clock, 1)
    assert _cues(ctl)[-1].audio is made                        # its short name, made ahead
    _dial(k, clock, 1)                                         # not made yet: a tick
    assert len(_cues(ctl)[-1].audio) == len(pip(0.03))


def test_speak_name_shortens_long_names_only():
    assert speak_name("BritCom 3 - British Comedy Radio (Pumpkin FM OTRN)") == "BritCom 3"
    assert speak_name("BBC Radio 3 (128k)") == "BBC Radio 3"
    assert speak_name("Radio Paradise — Mellow") == "Radio Paradise, Mellow"
    assert speak_name("WBEZ 91.5 Chicago Public Radio") == "WBEZ 91.5 Chicago Public Radio"
    assert speak_name("(odd)") == "(odd)"
    # two that would come out the same keep their whole names
    assert spoken_names([{"name": "Jazz FM (UK)"}, {"name": "Jazz FM (US)"}]) == ["Jazz FM (UK)", "Jazz FM (US)"]


def test_no_stations_just_says_so(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path, stations=[])
    _twist(k, clock)
    assert not k.active and ctl.clips == ["Knob"] and ctl.speaker.volume == 40


def test_off_is_off_and_the_old_names_mean_on(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path, mode="off")
    _twist(k, clock)
    assert not k.active and ctl.clips == [] and ctl.speaker.volume == 40 - 2 * 4
    for old in ("ticks", "numbers"):
        assert KnobChannels(SimpleNamespace(knob_channels=old), None).mode == "spoken"


def test_bake_only_when_on(tmp_path):
    names = Names()
    st, ctl, p, k, clock = _setup(tmp_path, mode="off", names=names)
    k.bake()
    assert names.wanted == []
    ctl.knob_channels = "spoken"
    k.bake()
    assert len(names.wanted) == 4


def test_the_service_menu_keeps_the_knob(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.menu = SimpleNamespace(active=True)
    _twist(k, clock)
    assert not k.active


def test_wired_to_the_knob_pressed_turns_still_seek(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    held = []
    knob = Knob(k.turn, k.press, devices=tmp_path, on_long_press=lambda: None, on_held_turn=held.append)
    knob.on_press()
    for c in (-1,) * 4 + (1,) * 4 + (-1,) * 4:
        knob.on_turn(c)
    knob.on_release()
    assert held and not k.active and ctl.speaker.volume == 40 and ctl.calls == []


def test_the_setting_is_kept_checked_and_synced(tmp_path):
    from sleepradiopi import sync
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({"knob_channels": "spoken", "knob_channels_press": "choose"}))   # (an old one: ignored)
    assert load(conf).knob_channels == "spoken"
    assert "knob_channels" in sync.RADIO_OWN
    assert backup.CHOICES["knob_channels"] == set(ch.MODES) | set(ch.OLD)
