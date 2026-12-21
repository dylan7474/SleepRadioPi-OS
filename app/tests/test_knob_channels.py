"""Tuning mode on a "Knob only: tuning" radio: a press makes the knob a dial over all the
radio's stations (io/channels.py); and the volume's zero is off (audio/speaker.py)."""
from __future__ import annotations

import json
import random
from types import SimpleNamespace

import numpy as np

from sleepradiopi.audio import pcm
from sleepradiopi.config import backup
from sleepradiopi.config.settings import load
from sleepradiopi.io import channels as ch
from sleepradiopi.io import presets as presets_mod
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
    """The speaker control: a volume the knob turns, the hiss, and the setting."""
    def __init__(self):
        super().__init__()
        self.speaker = SimpleNamespace(volume=40, hiss=False)
        self.speaker.set_hiss = lambda on: setattr(self.speaker, "hiss", on)
        self.paused = False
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


def _setup(tmp_path, tuner=True, stations=STATIONS, names=None):
    st, _, conf, p = _presets(tmp_path, [RP])
    ctl = Speaker()
    p.control = ctl
    clock = Clock()
    k = KnobChannels(ctl, p, stations=lambda: [dict(s) for s in stations], names=names, clock=clock,
                     timer=Timers(), watch=False, tuner=tuner)
    return st, ctl, p, k, clock


def _twist(k, clock):
    """In to tuning mode: the press (it was a twist while it was tried)."""
    k.press()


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

def test_turns_are_the_volume_and_a_press_tunes_only_on_a_tuner_playing(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    for c in (-1, 1, -1, 1):                                   # (a little back and forth: the volume)
        k.turn(c)
    assert not k.active and ctl.speaker.volume == 40 and ctl.audio == []
    ctl.paused = True
    k.press()                                                  # paused: a press plays
    assert not k.active and ctl.calls == ["toggle"]
    ctl.paused = False
    k.press()
    assert k.active
    st, ctl, p, k, clock = _setup(tmp_path / "simple", tuner=False)
    k.press()                                                  # any other style: pause / play
    assert not k.active and ctl.calls == ["toggle"]


def _flick(k, clock, legs=(-4, 4, -4), gap=0.08):
    for leg in legs:
        for _ in range(abs(leg)):
            k.turn(1 if leg > 0 else -1)
            clock.go(gap)


def test_the_twist_is_found_only_when_meant():
    def ev(seq, gap=0.08, t=0.0):
        out = []
        for c in seq:
            out.append((t, c, 40, False)); t += gap
        return out, t
    e, t = ev((-1,) * 4 + (1,) * 4 + (-1,) * 4)
    assert find_gesture(e, t)[2] == 40                         # left 4, right 4, left 4, quickly
    e, t = ev((-1,) * 3 + (1,) * 4 + (-1,) * 4)
    assert find_gesture(e, t) is None                          # 3 isn't enough
    e, t = ev((-1,) * 11 + (1,) * 4 + (-1,) * 4)
    assert find_gesture(e, t) is None                          # a long turn down first isn't it
    e, t = ev((-1,) * 4 + (1,) * 4 + (-1,) * 4, gap=0.3)
    assert find_gesture(e, t) is None                          # too slow altogether
    e, t = ev((1,) * 4 + (-1,) * 4 + (1,) * 4)
    assert find_gesture(e, t) is None                          # the other way round


def test_ordinary_volume_turning_never_tunes(tmp_path):
    """3000 random volume turns: never tuning mode (the rate over many more: the next test)."""
    st, ctl, p, k, clock = _setup(tmp_path)
    rnd = random.Random(7)
    for _ in range(3000):
        n = rnd.choice((1, 1, 1, 2, 2, 3, 5, 8))
        d = rnd.choice((-1, 1))
        if rnd.random() < 0.15:
            d = -d
        for _ in range(n):
            k.turn(d)
            clock.go(rnd.choice((0.05, 0.12, 0.3)))
        clock.go(rnd.choice((0.3, 0.7, 2.0, 10.0)))
        assert not k.active
    assert ctl.audio == [] and _url(st) is None


def test_accidental_twists_are_rare():
    """20000 random volume turns: the twist found by chance at most twice (measured: once)."""
    rnd, t, ev, hits = random.Random(7), 0.0, [], 0
    for _ in range(20000):
        n, d = rnd.choice((1, 1, 1, 2, 2, 3, 5, 8)), rnd.choice((-1, 1))
        for _ in range(n):
            ev.append((t, d, 40, False)); t += rnd.choice((0.05, 0.12, 0.3))
            ev = [e for e in ev if t - e[0] <= ch.GESTURE_WINDOW_S * 2]
            if find_gesture(ev, t) is not None:
                hits, ev = hits + 1, []
        t += rnd.choice((0.3, 0.7, 2.0, 10.0))
    assert hits <= 2


def test_the_twist_tunes_too_puts_the_volume_back_and_its_flick_isnt_the_dial(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _flick(k, clock, legs=(-4, 4, -9))                         # (the last flick runs on)
    assert k.active and ctl.speaker.volume == 40 and k._on == 1 and k._acc == 0


def test_a_twist_that_went_to_zero_is_on_again(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    ctl.speaker.volume = 6
    real = ctl.knob
    def knob(c):                                               # (the real control: 0 is off)
        real(c)
        if ctl.speaker.volume == 0:
            ctl.paused = True
    ctl.knob = knob
    ctl.play = lambda: setattr(ctl, "paused", False)
    _flick(k, clock)
    assert k.active and ctl.speaker.volume == 6 and not ctl.paused


def test_no_twist_when_paused_or_not_a_tuner(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    ctl.paused = True
    _flick(k, clock)
    assert not k.active
    st, ctl, p, k, clock = _setup(tmp_path / "b", tuner=False)
    _flick(k, clock)
    assert not k.active


# --- the dial ----------------------------------------------------------------------------

def test_the_twist_puts_the_volume_back_and_the_dial_starts_at_whats_playing(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)                                                 # Radio Paradise on (2nd in the list)
    ctl.speaker.volume = 40
    _twist(k, clock)
    assert k.active and ctl.speaker.volume == 40 and k._on == 1 and not ctl.speaker.hiss
    clock.go(0.5)
    k.turn(1)
    assert k._on == 2 and ctl.speaker.volume == 40             # a click: the next station...
    assert ctl.speaker.hiss                                    # ...and Radio Paradise silenced: the hiss
    assert _url(st) == "http://rp/"                            # (not tuned while its name's said)


def test_landing_tunes_it_after_its_name_and_the_hiss_goes_when_it_sounds(tmp_path):
    made = np.ones((pcm.SAMPLE_RATE // 10, pcm.CHANNELS), np.int16)   # a 0.1 s name
    st, ctl, p, k, clock = _setup(tmp_path, names=Names({"BritCom 3": made}))
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    timer = k._timer
    assert abs(timer.after_s - (0.1 + ch.TUNE_AFTER_S)) < 1e-6   # the name, then half a second
    k._timer_cls.fire()
    assert _url(st) == "http://bc3/" and k.active and ctl.speaker.hiss    # tuned; hissing till it sounds
    assert not k.heard() and ctl.speaker.hiss
    st.radio_playing = True                                    # its sound comes
    assert k.heard() and not ctl.speaker.hiss


def test_spinning_past_stations_only_says_their_names(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 2)                                         # past BritCom, on to the KiwiSDR
    assert [t.args for t in k._timer_cls.live()] == [(3,)]     # only the last one waits to be tuned
    k._timer_cls.fire()
    assert _url(st) == "http://kiwi/"


def test_a_slow_station_is_just_turned_past(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k._timer_cls.fire()                                        # BritCom tuned, no sound yet
    _dial(k, clock, 1)
    k._timer_cls.fire()
    assert _url(st) == "http://kiwi/" and ctl.speaker.hiss


def test_back_to_what_was_playing_isnt_retuned(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    st.radio_playing = True
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    assert ctl.speaker.hiss
    _dial(k, clock, -1)                                        # back to Radio Paradise before BritCom tuned
    calls = list(ctl.calls)
    k._timer_cls.fire()
    assert _url(st) == "http://rp/" and ctl.calls == calls and not ctl.speaker.hiss   # heard again at once


def test_a_press_leaves_wherever_it_is(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k.press()                                                  # before it's tuned: tuned, then out
    assert _url(st) == "http://bc3/" and not k.active and "toggle" not in ctl.calls
    assert len(_cues(ctl)[-1].audio) == len(pip())
    assert ctl.speaker.hiss                                    # (till its sound comes)
    st.radio_playing = True
    k.heard()
    assert not ctl.speaker.hiss
    k.turn(1)
    assert ctl.speaker.volume == 42                            # the volume again
    k.press()
    assert k.active and "toggle" not in ctl.calls              # and a press tunes again


def test_a_press_straight_away_leaves_with_nothing_changed(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock)
    k.press()
    assert not k.active and _url(st) == "http://rp/" and not ctl.speaker.hiss


def test_paused_while_hissing_stops_the_hiss(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k.press()                                                  # out, BritCom tuning, hissing
    ctl.paused = True                                          # the knob to zero: off
    k.heard()
    assert not ctl.speaker.hiss


def test_the_hiss_gives_up_waiting(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k._timer_cls.fire()
    clock.go(ch.SOUND_WAIT_S + 1)
    assert k.heard() and not ctl.speaker.hiss


def _settle_on_bc3(tmp_path):
    """Twisted in, on to BritCom, tuned, and its sound come."""
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k._timer_cls.fire()
    st.radio_playing = True
    k.heard()
    return st, ctl, p, k, clock


def test_heard_five_seconds_with_no_turn_it_goes_back_to_the_volume_with_a_soft_tick(tmp_path):
    st, ctl, p, k, clock = _settle_on_bc3(tmp_path)
    k.tick()                                                   # heard from now
    clock.go(ch.SETTLED_S - 0.1); k.tick()
    assert k.active
    clock.go(0.2); k.tick()
    assert not k.active and _url(st) == "http://bc3/"
    tick = _cues(ctl)[-1].audio
    assert len(tick) == len(pip(0.02)) and np.abs(tick).max() < np.abs(pip()).max() * 0.5   # soft: not the pip
    k.turn(1)
    assert ctl.speaker.volume == 42                            # the volume again


def test_a_click_starts_the_wait_again(tmp_path, monkeypatch):
    st, ctl, p, k, clock = _settle_on_bc3(tmp_path)
    monkeypatch.setattr(ch, "CLICKS_PER_STATION", 2)          # (a click that doesn't reach the next station)
    k.tick()
    clock.go(4.0); k.tick()
    k.turn(1); clock.go(0.3)                                   # half a station: still on BritCom, but a turn
    clock.go(4.0); k.tick()
    assert k.active
    clock.go(1.0); k.tick()
    assert not k.active


def test_a_station_that_never_sounds_never_ends_it(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    _twist(k, clock); clock.go(0.5)
    _dial(k, clock, 1)
    k._timer_cls.fire()                                        # tuned; no sound comes
    for _ in range(100):
        clock.go(6); k.heard(); k.tick()
    assert k.active                                            # (the hiss gave up after a minute; still tuning)


def test_paused_it_stays_tuning(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path)
    _twist(k, clock)
    ctl.paused = True
    for _ in range(20):
        clock.go(6); k.tick()
    assert k.active


def test_pressed_in_and_left_alone_it_sorts_itself_out(tmp_path):
    """Pressed in and the knob left alone, what's on playing: back to the volume after 5 s."""
    st, ctl, p, k, clock = _setup(tmp_path)
    p.press(0)
    st.radio_playing = True
    _twist(k, clock)
    k.tick()
    clock.go(ch.SETTLED_S + 0.1); k.tick()
    assert not k.active and _url(st) == "http://rp/"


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
    assert k._on == 2                                          # (a station a click, either way)


def test_names_are_said_at_once_or_a_tick(tmp_path):
    """(The name's said the moment the dial lands; tuning waits for it.)"""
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


def test_no_stations_a_press_is_pause_play(tmp_path):
    st, ctl, p, k, clock = _setup(tmp_path, stations=[])
    _twist(k, clock)
    assert not k.active and ctl.calls == ["toggle"] and ctl.speaker.volume == 40


def test_names_made_only_on_a_tuner(tmp_path):
    names = Names()
    st, ctl, p, k, clock = _setup(tmp_path, tuner=False, names=names)
    k.bake()
    assert names.wanted == []
    k.tuner = True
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
    knob.on_press(); knob.on_release()
    assert k.active                                            # a plain press: tuning


def test_the_style_is_kept_and_checked_and_the_old_setting_ignored(tmp_path):
    from sleepradiopi.web.routes_system import HARDWARE
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({"hardware": "tuner", "knob_channels": "spoken"}))   # (the old setting: ignored)
    st = load(conf)
    assert st.hardware == "tuner" and not hasattr(st, "knob_channels")
    assert backup.CHOICES["hardware"] == set(HARDWARE) == {"box", "cathedral", "knob", "tuner"}
    assert "hardware" in backup.LOCAL


def test_the_speakers_hiss_silences_the_programme_and_goes_away(tmp_path):
    """The real speaker: the hiss on, the programme isn't heard, just a faint hiss
    (and the pump keeps it going with no show); off, the programme as it was."""
    import time as _time
    from sleepradiopi.audio.speaker import SpeakerOutput
    out = tmp_path / "played.raw"
    spk = SpeakerOutput(command=["sh", "-c", f"cat >> {out}"])
    spk.volume = 100
    spk.start()
    block = np.full((2048, 2), 10000, dtype=np.int16)
    spk.write(block)
    spk.set_hiss(True)
    for _ in range(20):                                       # ~0.9 s (the hiss fades in over its first ~0.4 s)
        spk.write(block)
    spk.set_hiss(False)
    spk.write(block)
    spk.stop()
    _time.sleep(0.2)
    played = np.frombuffer(out.read_bytes(), dtype=np.int16).reshape(-1, 2)
    assert (played[:2048] == 10000).all()
    hiss = played[2048 + 16 * 2048:2048 + 20 * 2048].astype(np.float32)     # (faded in by now)
    rms = float(np.sqrt((hiss ** 2).mean()))
    assert 300 < rms < 2000 and abs(hiss.mean()) < 300       # faint noise, not the programme (10000)
    assert (played[2048 + 20 * 2048:] == 10000).all()         # back as it was
    paused = SpeakerOutput(command=["sh", "-c", f"cat >> {tmp_path / 'p.raw'}"])
    paused.set_hiss(True)                                     # no show at all: the pump plays the hiss
    _time.sleep(0.5)
    paused.set_hiss(False)
    _time.sleep(0.2)
    assert (tmp_path / "p.raw").stat().st_size > 0


def test_the_watcher_thread_does_it_by_itself(tmp_path, monkeypatch):
    """The real thing: its own thread, real time (5 s made 0.3 s)."""
    import time as _time
    monkeypatch.setattr(ch, "SETTLED_S", 0.3)
    st, _, conf, p = _presets(tmp_path, [RP])
    ctl = Speaker()
    p.control = ctl
    k = KnobChannels(ctl, p, stations=lambda: [dict(s) for s in STATIONS], tuner=True)
    p.press(0)
    st.radio_playing = True
    k.press()
    assert k.active
    end = _time.monotonic() + 3
    while k.active and _time.monotonic() < end:
        _time.sleep(0.05)
    assert not k.active


# --- the volume's zero is off ------------------------------------------------------------

def _control(tmp_path):
    from test_speaker_and_knob import _speaker
    from sleepradiopi.audio.speaker import SpeakerControl
    spk, _ = _speaker(tmp_path)
    ctl = SpeakerControl(spk, lambda: None, lambda: None, state_file=tmp_path / "speaker.json", default_volume=40)
    ctl.play()
    return ctl, spk

def test_turned_to_zero_it_pauses_and_up_from_zero_it_plays(tmp_path, monkeypatch):
    ctl, sp = _control(tmp_path)
    ctl.knob_mode = "fine"
    ctl.set_volume(2)
    ctl.knob(-1)
    assert sp.volume == 1 and not ctl.paused
    ctl.knob(-1)
    assert sp.volume == 0 and ctl.paused                       # off
    ctl.knob(-1)
    assert sp.volume == 0 and ctl.paused
    ctl.knob(1)
    assert sp.volume == 1 and not ctl.paused                   # on again


def test_a_quick_spin_down_stops_at_one_and_zero_isnt_saved(tmp_path):
    ctl, sp = _control(tmp_path)
    ctl.knob_mode = "coarse"                                   # 5 a click
    ctl.set_volume(12)
    ctl.save_now()                                             # (listened at 12 a while)
    ctl.knob(-1); ctl.knob(-1)
    assert sp.volume == 2
    ctl.knob(-1)
    assert sp.volume == 1 and not ctl.paused                   # (not straight to 0)
    ctl.knob(-1)
    assert sp.volume == 0 and ctl.paused
    ctl.save_now()
    assert json.loads(ctl.state_file.read_text())["volume"] == 12  # switched on again: as it was listened to
                                                               # (it was 1, the last step: too quiet to hear)
    ctl.paused = True
    ctl.set_volume(0)                                          # the page's slider to 0: just quiet
    ctl.save_now()
    assert ctl.paused


def test_the_switch_clicks_off_and_on_heard_at_zero(tmp_path):
    from sleepradiopi.audio import speaker as speaker_mod
    from sleepradiopi.io.announce import click
    ctl, sp = _control(tmp_path)
    clips, play_clip = [], ctl.play_clip
    ctl.play_clip = lambda c: (clips.append(c), play_clip(c))   # (recorded: a click is over in 60 ms)
    ctl.knob_mode = "fine"
    ctl.set_volume(1)
    ctl.knob(-1)
    assert sp.volume == 0 and clips[-1].label == "Switched off" and clips[-1].at_volume == speaker_mod.SWITCH_VOLUME
    assert speaker_mod.gain(clips[-1].at_volume) >= 0.1       # heard (-20 dB), though the knob is at 0
    ctl.knob(1)
    assert clips[-1].label == "Switched on"
    off, on = click(False), click(True)
    assert len(off) < pcm.SAMPLE_RATE // 10 and np.abs(on).max() > 10000 and not np.array_equal(off, on)


# --- the dial: what the knob tunes over, in order ---------------------------------------------

BOOK = {"kind": "book", "key": "Tolkien/The Hobbit", "title": "The Hobbit"}


def test_the_dial_takes_anything_that_plays_once_not_actions():
    from sleepradiopi.io.channels import validate_dial
    r4 = {"kind": "radio", "name": "BBC Radio 4", "url": "http://r4/", "info": "", "sound": "Speech", "label": "x"}
    d = validate_dial([r4, BOOK, {**r4, "sound": "Rock"}])
    assert [p["kind"] for p in d] == ["radio", "book"] and d[0]["sound"] == "Speech" and "label" not in d[0]
    for bad in ([{"kind": "action", "action": "time"}], [{"kind": "message", "text": "hi"}], "x", [{}] * 61):
        try:
            validate_dial(bad)
            assert False, bad
        except ValueError:
            pass


def test_the_knob_tunes_over_the_dial_if_chosen_and_not_empty():
    from sleepradiopi.io.channels import dial_stations
    alls = [{"name": "A", "url": "http://a/"}]
    assert dial_stations({"dial": [BOOK], "dial_tunes": "dial"}, alls) == ([BOOK], "dial")
    assert dial_stations({"dial": [BOOK], "dial_tunes": "all"}, alls) == (alls, "all")
    assert dial_stations({"dial": [], "dial_tunes": "dial"}, alls) == (alls, "all")


def test_tuning_to_a_book_on_the_dial_needs_no_stream(tmp_path):
    """A book on the dial: its name, tuned, and the hiss goes as soon as it's on (no stream to wait for)."""
    dial = [{"kind": "radio", "name": "Radio Paradise", "url": "http://rp/", "info": ""}, BOOK]
    st, ctl, p, k, clock = _setup(tmp_path, stations=dial)
    played = []
    p._play = lambda preset, what: played.append(preset)
    p.current = lambda: played[-1] if played else presets_mod.validate(dial[0])
    _twist(k, clock); clock.go(0.5)
    assert k._on == 0
    _dial(k, clock, 1)
    assert k._on == 1 and k._list[1]["name"] == p.label(BOOK)
    k._timer_cls.fire()
    assert played == [BOOK] and not ctl.speaker.hiss          # (no radio_playing needed)
    assert k.status()["playing"] == 1


def test_the_dial_is_shared_only_if_ticked_and_kept_whole():
    from sleepradiopi import sync
    assert sync.SHARE["dial"][1] == ("dial",) and "dial" in sync.COLLECTION_KEYS and "dial_tunes" in sync.RADIO_OWN
    read, check, key, write = sync.COLLECTIONS["dial"]
    assert key is None and read({"dial": [BOOK]}) == {"stations": [BOOK], "night": []}
    assert write({}, check({"stations": [BOOK]})) == {"dial": [BOOK], "dial_night": []}     # (from a radio without a night dial)
    assert write({}, check({"stations": [], "night": [BOOK]})) == {"dial": [], "dial_night": [BOOK]}
    assert backup.CHOICES["dial_tunes"] == {"dial", "all"} and backup._check("dial", [BOOK]) == [BOOK]


def test_the_dial_over_http(tmp_path):
    """GET / POST /api/dial for real (a route not wired to the handler once got past the unit tests)."""
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    from sleepradiopi.web.server import make_handler
    st, _, conf, p = _presets(tmp_path, [RP])
    p.dial = KnobChannels(Speaker(), p, stations=lambda: [], tuner=True, watch=False)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st, None, None, conf, presets=p))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                     method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    try:
        code, d = call("/api/dial")
        assert code == 200 and d["dial"] == [] and d["using"] == "all" and d["tuner"] is True
        code, d = call("/api/dial", {"dial": [RP, BOOK]})
        assert code == 200 and [x["label"] for x in d["dial"]] == ["Radio Paradise", "The Hobbit"] and d["using"] == "dial"
        assert json.loads(conf.read_text())["dial"][1] == BOOK
        code, d = call("/api/dial", {"dial": [BOOK, RP], "tunes": "all"})
        assert d["dial"][0]["kind"] == "book" and d["using"] == "all"
        code, d = call("/api/dial", {"play": 1})
        assert code == 200 and st.source["url"] == "http://rp/"
        code, d = call("/api/dial", {"dial": [RP], "bank": "night"})
        assert d["sets"]["night"][0]["label"] == "Radio Paradise" and d["sets"]["day"][0]["kind"] == "book"
        assert json.loads(conf.read_text())["dial_night"] == [RP] and d["in_use"] == "day"
        r4 = {"kind": "radio", "name": "BBC Radio 4", "url": "http://r4/", "info": ""}
        call("/api/dial", {"dial": [r4, RP], "bank": "night"})
        code, d = call("/api/dial", {"play": 0, "bank": "night"})      # the night dial's first, not the day's
        assert code == 200 and st.source["url"] == "http://r4/"
        code, d = call("/api/dial", {"play": 1, "bank": "day"})        # (the day's: [BOOK, RP])
        assert code == 200 and st.source["url"] == "http://rp/"
        call("/api/dial", {"dial": [RP], "bank": "night"})
        code, d = call("/api/dial", {"dial": [], "bank": "dusk"})
        assert code == 400
        code, d = call("/api/dial", {"dial": [{"kind": "action", "action": "time"}]})
        assert code == 400
        code, d = call("/api/status")
        assert "dial" in d and d["dial"]["tuning"] is False
    finally:
        httpd.shutdown()


def test_the_night_dial_is_used_with_the_night_buttons_or_the_days_if_empty():
    from sleepradiopi.io.channels import dial_stations
    r4 = {"kind": "radio", "name": "BBC Radio 4", "url": "http://r4/", "info": ""}
    conf = {"dial": [r4], "dial_night": [BOOK], "dial_tunes": "dial"}
    assert dial_stations(conf, [], "day") == ([r4], "dial")
    assert dial_stations(conf, [], "night") == ([BOOK], "dial")
    assert dial_stations({**conf, "dial_night": []}, [], "night") == ([r4], "dial")


def test_something_played_while_off_at_zero_comes_back_at_the_volume_before(tmp_path):
    """2026-12-21: off at the knob, a book chosen on the page "played" at 0, silent; the knob's
    first clicks up were too quiet to hear. Played from off, the volume comes back."""
    ctl, sp = _control(tmp_path)
    ctl.knob_mode = "fine"
    ctl.set_volume(30)
    ctl.save_now()                               # (left there a while: the volume listened at)
    for _ in range(40):
        ctl.knob(-1)
    assert sp.volume == 0 and ctl.paused
    ctl.play()                                   # (the page, the phone, a press)
    assert not ctl.paused and sp.volume == 30
    ctl.set_volume(0)                            # a page mute while playing stays a mute
    assert sp.volume == 0 and not ctl.paused


def test_played_from_off_with_nothing_before_zero_uses_the_default(tmp_path):
    ctl, sp = _control(tmp_path)
    ctl.pause()
    ctl.set_volume(0)
    ctl.before_zero = None
    ctl.play()
    assert sp.volume == ctl.default_volume == 40


def test_the_pages_dial_click_says_which_dial():
    """2026-12-21: a click on the night dial played the DAY dial's station at that place (the page
    sent {"play": i} with no bank, and no bank means the day's). Every play from the page names it."""
    import re
    from pathlib import Path
    page = (Path(__file__).parent.parent / "sleepradiopi" / "web" / "desktop.html").read_text()
    plays = re.findall(r'api\("/api/dial", \{[^}]*play[^}]*\}', page)
    assert plays and all("bank" in x for x in plays)
