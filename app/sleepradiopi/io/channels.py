"""Tuning mode: the volume knob as a radio's tuning dial over all its stations.

Twisted left, right, left -- NOT pressed, GESTURE_CLICKS or more each way, all of it
inside GESTURE_WINDOW_S (a stop of up to PAUSE_S inside it is fine) -- the knob stops
being the volume: the volume goes back to where it was before the twist (the twist
itself turned it), a rising beep says so, and the knob is a tuning dial over the
radio's station list (the page's Radio: stations, receivers, the lot, in its order),
starting from the one that's playing.

CLICKS_PER_STATION clicks move one station: right down the list, left back up. The
dial stops at the ends -- turning past the first or the last gives a low beep. Each
station reached is said by name at once: made ahead in the DJ's voice but brisker
(BRISK), shortened for saying (speak_name: "BritCom 3", not the whole of "BritCom 3 -
British Comedy Radio (Pumpkin FM OTRN)"), and cut off by the next click; a tick
until the names are made (a minute or two after it's switched on or the list
changes), or on a radio with no voice. Nothing tunes while turning.

The press: on a station that isn't playing, it starts it -- and the dial stays, so a
slow or broken station is just turned past; on the one that's playing, it's the way
out: a pip, and the knob is the volume again. There's no timeout. In the volume, the
press is pause / play as ever. Pressed and turned (seeking, the Wi-Fi twist:
io/knob.py) is untouched, as are the page's volume and buttons.

Nothing is written to the card but the names' sound files (the cache, like the
buttons' names).

How it came to be (Phonette, 2026-12-21): first one preset button a click, tuned 2 s
after the last -- too quick, muddled by slow stations; then a dial over the buttons;
then, as the listener asked: all the stations, the name said quickly, a press to
start one, a press on the playing one to leave. The twist was found too tightly
timed: now a 3 s window and a stop allowed, with 4 clicks each way to make up for it
(counted, not guessed: test_knob_channels.py -- 1 accidental twist in 20000 random
volume turns; 15 with 3 clicks).

Why left-right-left: setting the volume often goes a click or two down, up, down; a
deliberate flick each way doesn't. (The Wi-Fi twist is the other way round and
pressed.) Off unless the radio's settings say "spoken" (knob_channels): a radio like
Carisbrooke keeps its one theme.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable

from sleepradiopi.io.announce import Clip, beep, pip
from sleepradiopi.io import presets as presets_mod

log = logging.getLogger(__name__)

MODES = ("off", "spoken")             # knob_channels (on: "spoken")
OLD = {"ticks": "spoken", "numbers": "spoken"}     # (what it was called while it was tried)
GESTURE = (-1, 1, -1)                 # left, right, left
GESTURE_CLICKS = 4                    # at least this many clicks each way...
GESTURE_MAX = 10                      # ...and no more (a long turn down isn't the twist's first leg)
GESTURE_WINDOW_S = 3.0                # the whole twist inside this
PAUSE_S = 1.0                         # a stop this long between clicks: what went before isn't the twist
FLICK_GAP_S = 0.25                    # clicks closer than this to the last are the twist's own flick running on
CLICKS_PER_STATION = 2                # the dial: this many clicks a station (about 10 a turn of the knob)
BRISK = 1.15                          # the names' pace (x the voice's own; the DJ's is usually slower)
SHORT_WORDS = 4                       # a name longer than this is cut at its first " - " to be said


def find_gesture(events: list, now: float) -> float | None:
    """events: (when, clicks, volume before it), oldest first. If they end in the
    twist, the volume from before it began; else None."""
    legs: list[list] = []                # [direction, clicks, first event's time, volume before it]
    last_when = None
    for when, clicks, vol in events:
        if last_when is not None and when - last_when >= PAUSE_S:
            legs = []                        # (a stop: a fresh start)
        last_when = when
        d = 1 if clicks > 0 else -1
        if legs and legs[-1][0] == d:
            legs[-1][1] += abs(clicks)
        else:
            legs.append([d, abs(clicks), when, vol])
    if len(legs) < len(GESTURE):
        return None
    last = legs[-len(GESTURE):]
    if tuple(leg[0] for leg in last) != GESTURE:
        return None
    if not all(GESTURE_CLICKS <= leg[1] <= GESTURE_MAX for leg in last):
        return None
    if now - last[0][2] > GESTURE_WINDOW_S:
        return None
    return last[0][3]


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
    mode) to the dial; a press is pause / play, or (tuning) starts a station or leaves."""

    def __init__(self, control, presets, stations: Callable[[], list[dict]] = lambda: [],
                 names=None, clock: Callable[[], float] = time.monotonic) -> None:
        """stations(): the radio's station list, as the page has it; names: the dial's
        made-ahead names (io/button_names.Names, at BRISK), or None (ticks)."""
        self.control, self.presets, self.stations, self.names = control, presets, stations, names
        self.clock = clock
        self._lock = threading.Lock()
        self._events: list = []          # recent volume turns: (when, clicks, volume before)
        self.active = False              # in tuning mode
        self._list: list[dict] = []      # the stations, as they were when it came in
        self._said: list[str] = []
        self._on: int | None = None      # where the dial is in them (None: nowhere yet)
        self._acc = 0                    # clicks towards the next station (+ right, - left)
        self._last_click = 0.0
        self._flick = False              # the twist's last flick may still be running on

    @property
    def mode(self) -> str:
        m = getattr(self.control, "knob_channels", "off")
        m = OLD.get(m, m)
        return m if m in MODES else "off"

    def _busy(self) -> bool:
        """The service menu or EQ mode has the knob and buttons: leave them be."""
        p = self.presets
        return bool((p.menu is not None and getattr(p.menu, "active", False)) or getattr(p, "eq_active", False))

    def _station_list(self) -> list[dict]:
        try:
            return [s for s in self.stations() if s.get("name") and s.get("url")]
        except Exception:
            log.exception("knob: the station list")
            return []

    def bake(self) -> None:
        """Have the names made ahead (when it's switched on, at start, and coming in: the list may have changed)."""
        if self.names is None or self.mode == "off":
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
            elif self.mode == "off" or self._busy():
                self._events.clear()
            else:
                self._events.append((now, clicks, self.control.speaker.volume))
                self._events = [e for e in self._events if now - e[0] <= GESTURE_WINDOW_S * 2]
            active = self.active
        if act is not None:
            act()
            return
        if not active:
            self.control.knob(clicks)
            if self.mode != "off" and not self._busy():
                with self._lock:
                    before = find_gesture(self._events, now)
                    if before is not None:
                        self._events.clear()
                if before is not None:
                    self._enter(before, now)

    def press(self) -> None:
        """The knob pressed (a short press): pause / play; tuning, start the station
        the dial's on -- or, on the one that's playing, back to the volume."""
        if not self.active:
            self.control.toggle()
            return
        with self._lock:
            on = self._on
            preset = self._preset(on) if on is not None else None
        if preset is None or presets_mod.same(preset, self.presets.current()):
            self._leave()
            return
        log.info("knob: tuning: %s started", preset["name"])
        self.presets._play(preset, "the dial")

    # --- tuning mode ---
    def _preset(self, i: int) -> dict | None:
        s = self._list[i]
        try:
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

    def _enter(self, volume_before: int, now: float) -> None:
        self.control.set_volume(volume_before)       # (the twist turned it: back as it was)
        stations = self._station_list()
        if not stations:
            log.info("knob: tuning twist, but there are no stations")
            self._clip(beep((440.0, 330.0)))
            return
        with self._lock:
            self._list, self._said = stations, spoken_names(stations)
            self.active, self._acc, self._last_click, self._flick = True, 0, now, True
            self._on = self._playing()
        log.info("knob: tuning mode, %d stations, on %s", len(stations),
                 stations[self._on]["name"] if self._on is not None else "none of them")
        self._clip(beep((660.0, 990.0)))
        self.bake()

    def _dial(self, clicks: int):
        """CLICKS_PER_STATION clicks a station; a low beep turning past either end."""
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
        said, name = self._said[k], self._list[k]["name"]
        return lambda: self._cue(said, name)

    def _cue(self, said: str, name: str) -> None:
        """The station's name, said at once (a tick till it's made)."""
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

    def _leave(self) -> None:
        with self._lock:
            if not self.active:
                return
            self.active = False
        log.info("knob: tuning mode left; the knob is the volume again")
        self._clip(pip())

    def _clip(self, audio) -> None:
        play = getattr(self.control, "play_clip", None)
        if play is not None:
            play(Clip(audio, "button", "Knob"))
