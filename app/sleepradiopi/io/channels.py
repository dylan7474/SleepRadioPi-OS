"""Tuning mode: the volume knob as a radio's tuning dial over all its stations.

On a knob-only radio set up for it (the "Knob only: tuning" style, hardware "tuner"):
a PRESS while it's playing -- or the knob TWISTED left, right, left, not pressed
(GESTURE_CLICKS or more each way inside GESTURE_WINDOW_S; the volume the twist moved
is put back, and if it went to 0, off, it's on again: for when the front's press is
awkward to reach) -- makes the knob a tuning dial over the radio's station list
(the page's Radio: stations, receivers, the lot, in its order), starting from the
one that's playing, with a rising beep. (Paused, a press plays, as ever. Off -- the
volume turned to zero, audio/speaker.py knob() -- turning it up plays.)

Like an old radio: CLICKS_PER_STATION clicks move one station, right down the list,
left back up; turning off a station silences it at once and a faint hiss plays
(audio/speaker.py set_hiss) until the next station's sound arrives. Each station
landed on is said by name at once -- made ahead in the DJ's voice but brisker
(BRISK), shortened for saying (speak_name: "BritCom 3", not the whole of "BritCom 3 -
British Comedy Radio (Pumpkin FM OTRN)"); a tick until the names are made (a minute
or two after it's set up or the list changes) -- and TUNE_AFTER_S after its name
it's tuned by itself, unless the dial's moved on: so spinning past stations only
says their names, and a slow or broken station is just turned past. The dial stops
at the ends with a low beep.

Once the station it's on has been heard for SETTLED_S with no turn of the knob, the
knob is the volume again by itself, with a soft tick (any click starts that wait
again; a slow or broken station that never sounds never ends it -- turn past it).
Or a press, wherever the dial is: a pip, and the volume at once (the station it's on
stays; the hiss goes when its sound comes).
Pressed and turned (seeking, the Wi-Fi twist: io/knob.py) is untouched, as are the
page's volume and buttons. Every other style: a press is pause / play.

Nothing is written to the card but the names' sound files (the cache, like the
buttons' names).

How it came to be (Phonette, 2026-12-21): first one preset button a click, tuned 2 s
after the last -- too quick, muddled by slow stations; then a dial over the buttons;
then all the stations said by name, a press to start one -- which worked but
confused: the old station played on under the names, and a name heard felt like it
should play. So: an old radio's dial, with its hiss (v1.9.109), leaving by itself
once settled (v1.9.110). Until then it was entered only by the twist (a setting,
knob_channels); then the listener had the volume's zero be "off", like an old radio's
switch, which freed the press for tuning, and the radio's style (Buttons, Selector,
Knob only) says which the press is -- the twist kept too, as the front's press isn't
always easy. The twist's timing was found too tight at first: now a 3 s window and a
stop allowed, with 4 clicks each way to make up for it (counted, not guessed:
test_knob_channels.py -- 1 accidental twist in 20000 random volume turns; 15 with 3
clicks). Why left-right-left: setting the volume often goes a click or two down, up,
down; a deliberate flick each way doesn't. (The Wi-Fi twist is the other way round
and pressed.)
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable

import numpy as np

from sleepradiopi.audio import pcm
from sleepradiopi.io.announce import Clip, beep, pip
from sleepradiopi.io import presets as presets_mod

log = logging.getLogger(__name__)

GESTURE = (-1, 1, -1)                 # the other way in: twisted left, right, left (not pressed)
GESTURE_CLICKS = 4                    # at least this many clicks each way...
GESTURE_MAX = 10                      # ...and no more (a long turn down isn't the twist's first leg)
GESTURE_WINDOW_S = 3.0                # the whole twist inside this
PAUSE_S = 1.0                         # a stop this long between clicks: what went before isn't the twist
FLICK_GAP_S = 0.25                    # clicks closer than this to the last are the twist's own flick running on
CLICKS_PER_STATION = 1                # the dial: this many clicks a station (it was 2 for a while: the listener wanted 1 back)
BRISK = 1.15                          # the names' pace (x the voice's own; the DJ's is usually slower)
SHORT_WORDS = 4                       # a name longer than this is cut at its first " - " to be said
TUNE_AFTER_S = 0.5                    # a station is tuned this long after its name ends (unless the dial's moved on)
SOUND_WAIT_S = 60.0                   # the hiss goes when the station's sound comes -- or after this, whatever
STATUS_CACHE_S = 5.0                  # status() reads the dial's list at most this often
SETTLED_S = 5.0                       # the station heard this long, and no turn for this long: back to the volume
SOFT_TICK = 0.3                       # ...with a tick this quiet (x the pips' own)


def find_gesture(events: list, now: float):
    """events: (when, clicks, volume before it, paused before it), oldest first. If they
    end in the twist, the first of its events (its volume and paused: how it was before
    the twist); else None."""
    legs: list[list] = []                # [direction, clicks, its first event]
    last_when = None
    for ev in events:
        when, clicks = ev[0], ev[1]
        if last_when is not None and when - last_when >= PAUSE_S:
            legs = []                        # (a stop: a fresh start)
        last_when = when
        d = 1 if clicks > 0 else -1
        if legs and legs[-1][0] == d:
            legs[-1][1] += abs(clicks)
        else:
            legs.append([d, abs(clicks), ev])
    if len(legs) < len(GESTURE):
        return None
    last = legs[-len(GESTURE):]
    if tuple(leg[0] for leg in last) != GESTURE:
        return None
    if not all(GESTURE_CLICKS <= leg[1] <= GESTURE_MAX for leg in last):
        return None
    if now - last[0][2][0] > GESTURE_WINDOW_S:
        return None
    return last[0][2]


MAX_DIAL = 60                         # stations on the dial
TUNES = ("dial", "all")               # dial_tunes: what the knob tunes over (the dial; empty, all of them)


def validate_dial(value) -> list[dict]:
    """The dial (settings "dial"): what the knob tunes over, in order -- anything that plays (a
    station, a receiver, an audiobook, a podcast, an album, a playlist, a theme...), each a preset
    that may carry its own sound, evenness and amp_plus like a button. Not the things done at once
    (actions, messages...). The same thing twice: once."""
    if not isinstance(value, list):
        raise ValueError("the dial is a list of things that play")
    if len(value) > MAX_DIAL:
        raise ValueError(f"the dial holds up to {MAX_DIAL}")
    out: list[dict] = []
    for p in value:
        if not isinstance(p, dict) or p.get("kind") in presets_mod.INSTANT:
            raise ValueError("the dial takes things that play: stations, books, podcasts, albums...")
        v = presets_mod.validate(p)
        if not any(presets_mod.same(v, o) for o in out):
            out.append(v)
    return out


def dial_stations(conf: dict, all_stations: list[dict], bank: str = "day") -> tuple[list[dict], str]:
    """What the knob tunes over: (the stations, "dial" | "all"). The dial if it's chosen and has things on
    it -- the day dial or the night one, as the buttons' set in use (an empty night dial: the day's)."""
    def ok(key):
        try:
            return validate_dial(conf.get(key) or [])
        except ValueError:
            return []
    dial = (ok("dial_night") if bank == "night" else []) or ok("dial")
    if conf.get("dial_tunes", "dial") != "all" and dial:
        return dial, "dial"
    return all_stations, "all"


def speak_name(name: str) -> str:
    """A station's name as the dial says it: no (brackets), and a long one cut at its
    first dash ("BritCom 3 - British Comedy Radio (Pumpkin FM OTRN)" -> "BritCom 3")."""
    s = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", name).strip() or name.strip()
    if len(s.split()) > SHORT_WORDS:
        head = re.split(r"\s+[-–—|]\s+", s, maxsplit=1)[0].strip()
        if head:
            s = head
    return s.replace(" — ", ", ").replace(" – ", ", ")


def spoken_names(stations: list[dict]) -> list[str]:
    """What's said for each station: shortened, unless that makes two the same."""
    short = [speak_name(s["name"]) for s in stations]
    return [sh if short.count(sh) == 1 else s["name"].replace(" — ", ", ") for sh, s in zip(short, stations)]


class KnobChannels:
    """Sits between the knob and the speaker: turns go to the volume, or (in tuning
    mode) to the dial; a press is pause / play -- or, on a tuner playing, tuning mode
    (and in it, back to the volume)."""

    def __init__(self, control, presets, stations: Callable[[], list[dict]] = lambda: [],
                 names=None, clock: Callable[[], float] = time.monotonic,
                 timer: Callable = threading.Timer, watch: bool = True, tuner: bool = False) -> None:
        """stations(): the radio's station list, as the page has it; names: the dial's
        made-ahead names (io/button_names.Names, at BRISK), or None (ticks). timer, watch:
        for the tests (watch False: heard() isn't called by a thread of its own). tuner:
        the radio's style is "Knob only: tuning" (a press tunes)."""
        self.control, self.presets, self.stations, self.names = control, presets, stations, names
        self.clock, self._timer_cls, self._watching, self.tuner = clock, timer, watch, tuner
        self._lock = threading.Lock()
        self.active = False              # in tuning mode
        self._list: list[dict] = []      # the stations, as they were when it came in
        self._said: list[str] = []
        self._on: int | None = None      # where the dial is in them (None: nowhere yet)
        self._acc = 0                    # clicks towards the next station (+ right, - left)
        self._timer = None               # the station landed on, waiting to be tuned
        self._waiting: dict | None = None    # the station tuned, its sound not come yet (the hiss on)
        self._waiting_since = 0.0
        self._sound_since: float | None = None   # what the dial's on, heard since (None: not sounding)
        self._last_click = 0.0
        self._cache: tuple | None = None     # (when, stations()): for status()
        self._events: list = []          # recent volume turns, for the twist: (when, clicks, volume, paused) before each
        self._flick = False              # the twist's last flick may still be running on

    def _busy(self) -> bool:
        """The service menu or EQ mode has the knob and buttons: leave them be."""
        p = self.presets
        return bool((p.menu is not None and getattr(p.menu, "active", False)) or getattr(p, "eq_active", False))

    def _station_list(self) -> list[dict]:
        """What the dial goes over, each with a "name" (said, and logged): the stations (name, url), or
        the dial's presets (a station's own name; anything else, as a button calls it)."""
        try:
            out = []
            for s in self.stations():
                if s.get("kind") and s["kind"] != "radio":
                    out.append({**s, "name": self.presets.label(s)})
                elif s.get("name") and s.get("url"):
                    out.append(s)
            return out
        except Exception:
            log.exception("knob: the station list")
            return []

    def status(self) -> dict:
        """For the page's dial: in tuning mode or not, where the dial is in what it tunes over."""
        with self._lock:
            out = {"tuning": self.active, "on": self._on if self.active else None,
                   "n": len(self._list) if self.active else None}
        try:                                 # (what's playing, as a place on what it tunes over: the needle at rest)
            now = self.presets.current()
            items = self._cached_stations()
            out["playing"] = next((i for i, s in enumerate(items) if presets_mod.same(
                presets_mod.validate(s) if s.get("kind") else
                presets_mod.validate({"kind": "radio", "name": s["name"], "url": s["url"], "info": s.get("info", "")}), now)), None)
        except Exception:
            out["playing"] = None
        return out

    def _cached_stations(self) -> list[dict]:
        """stations(), read at most every STATUS_CACHE_S (the page asks for the status every second or
        two; reading and checking the settings each time is work a playing Zero can do without)."""
        now = self.clock()
        if self._cache is None or now - self._cache[0] > STATUS_CACHE_S:
            self._cache = (now, self.stations())
        return self._cache[1]

    def bake(self) -> None:
        self._cache = None                   # (the list may have changed: read it afresh)
        """Have the names made ahead (at start, and coming in: the list may have changed)."""
        if self.names is None or not self.tuner:
            return
        try:
            self.names.want(spoken_names(self._station_list()))
        except Exception:
            log.exception("knob: the dial's names")

    # --- the knob ---
    def turn(self, clicks: int) -> None:
        if not clicks:
            return
        now = self.clock()
        act = None
        with self._lock:
            if self.active:
                if self._flick and now - self._last_click < FLICK_GAP_S:
                    self._last_click = now           # (still the twist's flick: not the dial)
                    return
                self._flick = False
                self._last_click = now
                act = self._dial(clicks)
            elif not self.tuner or self._busy():
                self._events.clear()
            else:
                self._events.append((now, clicks, self.control.speaker.volume, bool(self.control.paused)))
                self._events = [e for e in self._events if now - e[0] <= GESTURE_WINDOW_S * 2]
            active = self.active
        if act is not None:
            act()
            return
        if active:
            return
        self.control.knob(clicks)
        if self.tuner and not self._busy():
            with self._lock:
                start = find_gesture(self._events, now)
                if start is not None:
                    self._events.clear()
            if start is not None and not start[3]:   # (paused before it -- off, or the sleep timer: just turns)
                self._twisted_in(start[2], now)

    def _twisted_in(self, volume_before: int, now: float) -> None:
        """The twist: the volume it moved put back (and, had it gone to 0 -- off -- on again), then tuning."""
        self.control.set_volume(volume_before)
        if self.control.paused:
            self.control.play()
        self._enter(now)
        with self._lock:
            self._flick = self.active

    def press(self) -> None:
        """The knob pressed (a short press): tuning, back to the volume; a tuner playing,
        tuning mode; else pause / play."""
        if self.active:
            self._leave()
            return
        if self.tuner and not self.control.paused and not self._busy():
            self._enter(self.clock())
            return
        with self._lock:
            waiting, self._waiting = self._waiting, None
        if waiting is not None:
            self._hiss(False)                # (paused while the hiss waited for a station: no hiss either)
        self.control.toggle()

    # --- tuning mode ---
    def _preset(self, i: int) -> dict | None:
        s = self._list[i]
        try:
            if s.get("kind"):                    # (on the dial: a preset, its own sound and all)
                return presets_mod.validate({k: v for k, v in s.items() if not (k == "name" and s["kind"] != "radio")})
            return presets_mod.validate({"kind": "radio", "name": s["name"], "url": s["url"], "info": s.get("info", "")})
        except ValueError:
            return None

    def _playing(self) -> int | None:
        now = self.presets.current()
        for i in range(len(self._list)):
            p = self._preset(i)
            if p is not None and presets_mod.same(p, now):
                return i
        return None

    def _enter(self, now: float) -> None:
        stations = self._station_list()
        if not stations:
            log.info("knob: tuning, but there are no stations: pause / play")
            self.control.toggle()
            return
        with self._lock:
            self._list, self._said = stations, spoken_names(stations)
            self.active, self._acc, self._last_click = True, 0, now
            self._on = self._playing()
            self._sound_since = None
        log.info("knob: tuning mode, %d stations, on %s", len(stations),
                 stations[self._on]["name"] if self._on is not None else "none of them")
        self._clip(beep((660.0, 990.0)))
        self.bake()
        if self._watching:
            threading.Thread(target=self._watch, name="dial-sound", daemon=True).start()

    def _dial(self, clicks: int):
        """(Under _lock.) CLICKS_PER_STATION clicks a station; a low beep turning past either end."""
        if self._acc * clicks < 0:
            self._acc = 0                    # (turned back: counts from here)
        self._acc += clicks
        if abs(self._acc) < CLICKS_PER_STATION:
            return None
        way = 1 if self._acc > 0 else -1
        self._acc = 0
        n = len(self._list)
        k = (self._on + way) if self._on is not None else (0 if way > 0 else n - 1)
        if not 0 <= k < n:
            log.info("knob: tuning: the %s of the list", "end" if way > 0 else "start")
            return lambda: self._clip(beep((220.0,), each_s=0.25))
        self._on = k
        self._disarm()
        said, name = self._said[k], self._list[k]["name"]
        return lambda: self._land(k, said, name)

    def _land(self, k: int, said: str, name: str) -> None:
        """The dial's on a station: what was playing is silenced (the hiss), its name
        said at once (a tick till it's made), and it's tuned once the name's over."""
        self._hiss(True)
        sound = None
        if self.names is not None:
            try:
                sound = self.names.clip(said)
            except Exception:
                log.exception("knob: a station's name")
        how = "its name"
        if sound is None or not len(sound):
            sound, how = pip(0.03), "a tick (its name isn't made yet)"
        log.info("knob: tuning: %s: %s", name, how)
        self._clip(sound)
        with self._lock:
            if self._on != k or not self.active:
                return
            self._disarm()
            t = self._timer = self._timer_cls(len(sound) / pcm.SAMPLE_RATE + TUNE_AFTER_S, self._tune, args=(k,))
            t.daemon = True
            t.start()

    def _disarm(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _tune(self, k: int) -> None:
        """The dial stayed on station k: tune it (or, if it's what was playing, just let it be heard)."""
        with self._lock:
            if self._on != k:
                return                       # (moved on)
            self._timer = None
            preset = self._preset(k)
        if preset is None:
            return
        if not presets_mod.same(preset, self.presets.current()):
            log.info("knob: tuning: %s tuned", self._list[k]["name"])
            self.presets._play(preset, "the dial")
        with self._lock:
            self._waiting, self._waiting_since = preset, self.clock()
        self.heard()

    def _watch(self) -> None:
        """While tuning (and after, while the hiss waits for a station): the sound, and
        the settled station that ends tuning mode."""
        while True:
            with self._lock:
                if not self.active and self._waiting is None:
                    return
            self.heard()
            self.tick()
            time.sleep(0.1)

    def _sounding(self) -> bool:
        """What the dial's on is being heard: tuned (nothing waiting to be), playing, sound coming."""
        with self._lock:
            if self._timer is not None or self._waiting is not None:
                return False
            on = self._on
            preset = self._preset(on) if on is not None else None
        if getattr(self.control, "paused", False):
            return False
        if preset is None:
            return True                      # (not on a station: what was on, playing)
        return presets_mod.same(preset, self.presets.current()) and self._has_sound(preset)

    def _has_sound(self, preset: dict) -> bool:
        """A station's sound is on air once its stream is (radio_playing); a book, an album... at once."""
        return preset["kind"] != "radio" or bool(getattr(self.presets.station, "radio_playing", False))

    def tick(self) -> None:
        """The station heard for SETTLED_S and the knob left alone as long: back to the volume."""
        if not self.active:
            return
        now, sounding = self.clock(), self._sounding()
        with self._lock:
            if not sounding:
                self._sound_since = None
                return
            if self._sound_since is None:
                self._sound_since = now
            settled = now - max(self._sound_since, self._last_click) >= SETTLED_S
        if settled:
            log.info("knob: tuning: settled on what's playing")
            self._leave(soft=True)

    def heard(self) -> bool:
        """The station tuned: once its sound's coming (or it's been replaced, or given
        up on, or its receiver is busy, or the radio's paused -- the knob turned to zero, the sleep timer), the hiss goes. True when there's nothing more to wait for."""
        with self._lock:
            preset, since = self._waiting, self._waiting_since
        if preset is None:
            return True
        playing = presets_mod.same(preset, self.presets.current())
        if (playing and self._has_sound(preset)) or not playing \
                or getattr(self.presets.station, "radio_busy", None) \
                or self.clock() - since > SOUND_WAIT_S or getattr(self.control, "paused", False):
            with self._lock:
                if self._waiting is not preset:
                    return True
                self._waiting = None
            self._hiss(False)
            return True
        return False

    def _leave(self, soft: bool = False) -> None:
        """Back to the volume (the press; soft: by itself, settled). A station landed on but
        not tuned yet is tuned now; the hiss stays until its sound comes."""
        with self._lock:
            if not self.active:
                return
            pending = self._on if self._timer is not None else None
            self._disarm()
        if pending is not None:
            self._tune(pending)
        with self._lock:
            self.active = False
            hissing_for_nothing = self._waiting is None
        if hissing_for_nothing:
            self._hiss(False)
        log.info("knob: tuning mode left; the knob is the volume again")
        self._clip((pip(0.02) * SOFT_TICK).astype(np.int16) if soft else pip())

    def _hiss(self, on: bool) -> None:
        set_hiss = getattr(getattr(self.control, "speaker", None), "set_hiss", None)
        if set_hiss is not None:
            set_hiss(on)

    def _clip(self, audio) -> None:
        play = getattr(self.control, "play_clip", None)
        if play is not None:
            play(Clip(audio, "button", "Knob"))
