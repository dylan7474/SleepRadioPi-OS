"""The knob twisted left, right, left (not pressed): tuning mode, a dial over the buttons (io/channels.py)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from sleepradiopi.audio import pcm
from sleepradiopi.config import backup
from sleepradiopi.config.settings import load
from sleepradiopi.io import channels as ch
from sleepradiopi.io import presets as presets_mod
from sleepradiopi.io.channels import KnobChannels, find_gesture
from sleepradiopi.io.knob import Knob

from test_presets import RP, RP2, RP3, Control, _presets


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def go(self, s): self.t += s


class Timers:
    """Stands in for threading.Timer: fire() runs the newest one not cancelled."""
    def __init__(self): self.made = []

    def __call__(self, after_s, fn, args=()):
        t = SimpleNamespace(after_s=after_s, fn=fn, args=args, cancelled=False, daemon=False)
        t.start = lambda: None
        t.cancel = lambda t=t: setattr(t, "cancelled", True)
        self.made.append(t)
        return t

    def live(self):
        return [t for t in self.made if not t.cancelled]

    def fire(self):
        t = self.live()[-1]
        t.cancelled = True
        t.fn(*t.args)
        return t.after_s


class Speaker(Control):
    """The speaker control: a volume the knob turns, and the two settings."""
    def __init__(self, mode="numbers"):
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


B4 = {"kind": "radio", "name": "Radio Four", "url": "http://r4/", "info": ""}


TIME = {"kind": "action", "action": "time"}


def _setup(tmp_path, mode="numbers", buttons=None):
    st, _, conf, p = _presets(tmp_path, buttons if buttons is not None else [RP, None, [RP2, RP3], TIME, B4])
    ctl = Speaker(mode)
    p.control = ctl
    clock, timers = Clock(), Timers()
    return st, ctl, p, KnobChannels(ctl, p, clock=clock, timer=timers), clock, timers


def _twist(k, clock, legs=(-4, 4, -4), gap=0.08):
    for leg in legs:
        for _ in range(abs(leg)):
            k.turn(1 if leg > 0 else -1)
            clock.go(gap)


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
    add(-1, 25)                                                 # a long turn down, then back up and down
    add(1, 4); add(-1, 4)
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 4, gap=0.15); t += 0.8; add(1, 4, gap=0.15); add(-1, 4, gap=0.15)   # slack: a stop of 0.8 s between ways
    assert find_gesture(ev, t) is not None
    ev.clear(); t = 0
    add(-1, 12, gap=0.3); t += 1.2                              # turned down slowly, a stop, then the twist
    add(-1, 4); add(1, 4); add(-1, 4)
    assert find_gesture(ev, t) is not None


def test_ordinary_volume_turning_never_changes_channel(tmp_path):
    """Hours of fiddling the volume, every pattern a listener might do: never channel mode."""
    import random
    st, ctl, p, k, clock, timers = _setup(tmp_path)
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
    assert ctl.audio == [] and (st.source or {}).get("url") is None












def test_off_is_off(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path, mode="off")
    _twist(k, clock)
    assert not k.active and ctl.clips == [] and ctl.speaker.volume == 40 - 2 * 4


def test_no_buttons_set_just_says_so(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path, buttons=[])
    _twist(k, clock)
    assert not k.active and ctl.clips == ["Knob"] and ctl.speaker.volume == 40




def test_the_service_menu_keeps_the_knob(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.menu = SimpleNamespace(active=True)
    _twist(k, clock)
    assert not k.active


def test_wired_to_the_knob_pressed_turns_still_seek(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    held = []
    knob = Knob(k.turn, k.press, devices=tmp_path, on_long_press=lambda: None, on_held_turn=held.append)
    knob.on_press()
    for c in (-1,) * 4 + (1,) * 4 + (-1,) * 4:
        knob.on_turn(c)
    knob.on_release()
    assert held and not k.active and ctl.speaker.volume == 40 and ctl.calls == []










def test_ticks_is_read_as_numbers():
    assert KnobChannels(SimpleNamespace(knob_channels="ticks"), None).mode == "numbers"


def test_accidental_twists_are_rare():
    """20000 random volume turns (1 to 8 clicks, either way, quick or slow, short or long
    stops): the twist found by chance at most twice (measured: once; 15 with 3 clicks a way)."""
    import random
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



def _dial(k, clock, channels, per=ch.CLICKS_PER_CHANNEL):
    """Turn the dial this many channels (+ right, - left), slowly enough not to be a flick."""
    for _ in range(abs(channels) * per):
        k.turn(1 if channels > 0 else -1)
        clock.go(0.3)


def _cues(ctl):
    return [c for c in ctl.audio if c.label == "Knob"]


def test_the_twist_puts_the_volume_back_and_the_dial_moves_five_clicks_a_channel(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)                                                 # button 1 (Radio Paradise) on
    ctl.speaker.volume = 40
    _twist(k, clock)
    assert k.active and ctl.speaker.volume == 40               # (the twist turned it: put back)
    clock.go(0.5)
    for _ in range(4):
        k.turn(1); clock.go(0.3)
    assert k._on == 0 and len(_cues(ctl)) == 1                 # 4 clicks: still on button 1 (just the beep in)
    k.turn(1)                                                  # the 5th: button 3 (2 is empty)
    assert k._on == 2 and ctl.speaker.volume == 40
    assert len(_cues(ctl)[-1].audio) == len(presets_mod.step_pips(3))     # (no words made: three pips)
    _dial(k, clock, 1)                                         # on: 4 is the time (an action): skipped, to 5
    assert k._on == 4


def test_it_tunes_once_left_on_a_channel_and_stays_in_tuning(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)                                         # button 3
    assert st.source["url"] == "http://rp/"                    # not yet: only after a second on it
    assert timers.fire() == ch.TUNE_AFTER_S
    assert st.source["url"] == "http://r2/" and k.active       # tuned, and still the dial
    _dial(k, clock, 1)                                         # impatient: on to 5 before 3's playing
    timers.fire()
    assert st.source["url"] == "http://r4/" and k.active
    k.turn(1)
    assert ctl.speaker.volume == 40                            # turning is still the dial


def test_passing_channels_does_not_tune_them(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 2)                                         # past 3, to 5
    assert [t.args for t in timers.live()] == [(4,)]           # only 5 waits to be tuned
    timers.fire()
    assert st.source["url"] == "http://r4/"


def test_the_dial_stops_at_the_ends_with_a_low_beep(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    n = len(_cues(ctl))
    _dial(k, clock, -1)                                        # left of button 1: the bottom
    assert k._on == 0 and len(_cues(ctl)) == n + 1
    assert len(_cues(ctl)[-1].audio) == len(presets_mod.beep((220.0,), each_s=0.25))
    _dial(k, clock, 5)                                         # 3, 5, then the top: stays on 5
    assert k._on == 4
    assert len(_cues(ctl)[-1].audio) == len(presets_mod.beep((220.0,), each_s=0.25))


def test_turning_back_counts_from_there(tmp_path):
    """A dial: 3 clicks right then back left isn't most of the way to the next one."""
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(2, step=0)                                         # button 3 on
    _twist(k, clock); clock.go(0.5)
    assert k._on == 2
    for c in (1, 1, 1, -1, 1, 1, 1):
        k.turn(c); clock.go(0.3)
    assert k._on == 2                                          # (never 5 the same way)


def test_only_a_press_leaves_and_the_volume_is_the_knob_again(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    clock.go(600)                                              # ten minutes: still tuning (no timeout)
    assert k.active and timers.live() == []
    _dial(k, clock, 1)
    k.press()                                                  # pressed before the second's up: tuned, then out
    assert st.source["url"] == "http://r2/" and not k.active and "toggle" not in ctl.calls
    assert ctl.clips[-1] == "Knob"
    k.turn(1)
    assert ctl.speaker.volume == 42                            # the volume again
    k.press()
    assert ctl.calls[-1] == "toggle"                           # and a press pauses as ever


def test_the_twists_own_flick_running_on_is_not_the_dial(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    _twist(k, clock, legs=(-4, 4, -9))                         # turned on past the last leg's clicks
    assert k.active and k._on is None and k._acc == 0


def test_from_nothing_on_the_dial_right_is_the_first_left_the_last(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    assert k._on == 0
    st, ctl, p, k, clock, timers = _setup(tmp_path / "b")
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, -1)
    assert k._on == 4


def test_a_button_with_steps_plays_its_listenable_step(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path, buttons=[RP, [TIME, RP3]])
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    timers.fire()
    assert st.source["url"] == "http://r3/"                    # (the time on it isn't something to tune)


def test_numbers_or_names_are_said_when_made(tmp_path, monkeypatch):
    st, ctl, p, k, clock, timers = _setup(tmp_path, mode="numbers")
    monkeypatch.setattr(type(st), "_has_voice", property(lambda self: True))
    st.dj_on = False                                           # (numbers even with the DJ off)
    three, four_name = np.ones((480, pcm.CHANNELS), np.int16), np.ones((240, pcm.CHANNELS), np.int16)
    made = {"Three.": three, "Radio Four": four_name}
    wanted = []
    p.names = SimpleNamespace(clip=lambda text: made.get(text), want=lambda texts: wanted.extend(texts))
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)                                         # button 1: "One." not made yet: pips
    assert len(_cues(ctl)[-1].audio) == len(presets_mod.step_pips(1))
    _dial(k, clock, 1)                                         # button 3: "Three."
    assert _cues(ctl)[-1].audio is three
    p.bake()
    assert {"One.", "Two.", "Three.", "Four.", "Five."} <= set(wanted)
    ctl.knob_channels = "spoken"
    st.dj_on = True
    _dial(k, clock, 1)                                         # button 5, by name
    assert _cues(ctl)[-1].audio is four_name


def test_the_setting_is_kept_checked_and_synced(tmp_path):
    from sleepradiopi import sync
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({"knob_channels": "spoken", "knob_channels_press": "choose"}))   # (an old one: ignored)
    assert load(conf).knob_channels == "spoken"
    assert "knob_channels" in sync.RADIO_OWN
    assert backup.CHOICES["knob_channels"] == set(ch.MODES) | set(ch.OLD)
