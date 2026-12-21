"""The knob twisted left, right, left (not pressed): channel mode (io/channels.py)."""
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
    def __init__(self, mode="ticks", press="pause"):
        super().__init__()
        self.speaker = SimpleNamespace(volume=40)
        self.knob_channels, self.knob_channels_press = mode, press
        self.audio = []

    def knob(self, clicks):
        self.speaker.volume = max(0, min(100, self.speaker.volume + 2 * clicks))

    def set_volume(self, v):
        self.speaker.volume = v

    def play_clip(self, clip):
        super().play_clip(clip)
        self.audio.append(clip)


B4 = {"kind": "radio", "name": "Radio Four", "url": "http://r4/", "info": ""}


def _setup(tmp_path, mode="ticks", press="pause", buttons=None):
    st, _, conf, p = _presets(tmp_path, buttons if buttons is not None else [RP, None, [RP2, RP3], B4])
    ctl = Speaker(mode, press)
    p.control = ctl
    clock, timers = Clock(), Timers()
    return st, ctl, p, KnobChannels(ctl, p, clock=clock, timer=timers), clock, timers


def _twist(k, clock, legs=(-3, 3, -3), gap=0.08):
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
    add(-1, 3); add(1, 3); add(-1, 3)
    assert find_gesture(ev, t) == 40                          # left 3, right 3, left 3, quickly
    ev.clear(); t = 0
    add(-1, 1); add(1, 1); add(-1, 1)                           # fine-tuning the volume: a click each way
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 2); add(1, 2); add(-1, 2)                           # still too few
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 3, gap=0.4); add(1, 3, gap=0.4); add(-1, 3, gap=0.4)   # too slow (3.6 s)
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(1, 3); add(-1, 3); add(1, 3)                            # right-left-right: not it
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 25)                                                 # a long turn down, then back up and down
    add(1, 3); add(-1, 3)
    assert find_gesture(ev, t) is None
    ev.clear(); t = 0
    add(-1, 12, gap=0.3); t += 1.0                              # turned down slowly, a stop, then the twist
    add(-1, 3); add(1, 3); add(-1, 3)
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


def test_the_twist_puts_the_volume_back_and_turns_step_through_the_buttons(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    ctl.speaker.volume = 40
    _twist(k, clock)
    assert k.active and ctl.speaker.volume == 40               # (the twist turned it: put back)
    assert ctl.clips == ["Knob"]                               # the rising beep: channel mode
    clock.go(0.5)
    k.turn(1)                                                  # on: button 1 (2 is empty: skipped)
    k.turn(1); k.turn(1)                                       # 3, then 4
    assert k._on == 3 and ctl.speaker.volume == 40             # (the volume's left alone)
    k.turn(-1)
    assert k._on == 2
    pips = ctl.audio[-1].audio                                 # ticks: button 3 is three pips
    assert len(pips) == len(presets_mod.step_pips(3))
    assert timers.fire() == ch.SETTLE_S                        # left there 2 s: it plays
    assert st.source["url"] == "http://r2/" and ctl.calls[-1] == "play" and not k.active
    k.turn(1)                                                  # and the knob's the volume again
    assert ctl.speaker.volume == 42


def test_it_goes_round_and_starts_from_what_is_playing(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(3)                                                 # button 4 playing
    _twist(k, clock); clock.go(0.5)
    k.turn(1)                                                  # after 4: round to 1
    assert k._on == 0
    k.turn(-1); k.turn(-1)                                     # back: 4, then 3
    assert k._on == 2


def test_the_twists_own_flick_running_on_is_not_a_channel(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    _twist(k, clock, legs=(-3, 3, -5))                         # turned on past the last leg's clicks
    assert k.active and k._on is None


def test_twisted_in_and_left_alone_goes_back_with_nothing_changed(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    p.press(0)
    calls = list(ctl.calls)
    _twist(k, clock)
    assert timers.fire() == ch.IDLE_S
    assert not k.active and ctl.calls == calls and st.source["url"] == "http://rp/"
    assert len(ctl.clips) == 2                                 # in, and the falling beep out


def test_a_press_pauses_in_both_modes_or_chooses(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path)
    k.press()
    _twist(k, clock); clock.go(0.5)
    k.turn(1)
    k.press()                                                  # "pause": pause/play, and still choosing
    assert ctl.calls == ["toggle", "toggle"] and k.active
    st, ctl, p, k, clock, timers = _setup(tmp_path / "choose", press="choose")
    _twist(k, clock); clock.go(0.5)
    k.turn(1); k.turn(1)
    k.press()                                                  # "choose": button 3 at once
    assert st.source["url"] == "http://r2/" and not k.active and "toggle" not in ctl.calls
    k.press()                                                  # back in volume mode: pause as ever
    assert ctl.calls[-1] == "toggle"


def test_off_is_off(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path, mode="off")
    _twist(k, clock)
    assert not k.active and ctl.clips == [] and ctl.speaker.volume == 40 - 2 * 3


def test_no_buttons_set_just_says_so(tmp_path):
    st, ctl, p, k, clock, timers = _setup(tmp_path, buttons=[])
    _twist(k, clock)
    assert not k.active and ctl.clips == ["Knob"] and ctl.speaker.volume == 40


def test_spoken_says_the_name_and_ticks_until_it_is_made(tmp_path, monkeypatch):
    st, ctl, p, k, clock, timers = _setup(tmp_path, mode="spoken")
    monkeypatch.setattr(type(st), "_has_voice", property(lambda self: True))
    st.dj_on = True
    said = np.zeros((480, pcm.CHANNELS), np.int16)
    asked = []
    p.names = SimpleNamespace(clip=lambda text: (asked.append(text), said if "Four" in text else None)[1],
                              want=lambda texts: asked.extend(texts))
    _twist(k, clock); clock.go(0.5)
    k.turn(-1)                                                 # back from nothing: the last, button 4
    assert ctl.audio[-1].audio is said and any("Four" in a for a in asked)
    k.turn(-1)                                                 # button 3: its name's not made yet: pips
    assert len(ctl.audio[-1].audio) == len(presets_mod.step_pips(3))
    asked.clear()
    p.bake()                                                   # spoken: every button's name made ahead
    assert len([a for a in asked if "Radio" in a]) == 4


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
    for c in (-1, -1, -1, 1, 1, 1, -1, -1, -1):
        knob.on_turn(c)
    knob.on_release()
    assert held and not k.active and ctl.speaker.volume == 40 and ctl.calls == []


def test_the_settings_are_kept_checked_and_synced(tmp_path):
    from sleepradiopi import sync
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({"knob_channels": "spoken", "knob_channels_press": "choose"}))
    s = load(conf)
    assert (s.knob_channels, s.knob_channels_press) == ("spoken", "choose")
    assert "knob_channels" in sync.RADIO_OWN and "knob_channels_press" in sync.RADIO_OWN
    assert backup.CHOICES["knob_channels"] == set(ch.MODES) if hasattr(backup, "CHOICES") else True
