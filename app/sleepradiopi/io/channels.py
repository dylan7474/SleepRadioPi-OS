"""Tuning mode: the volume knob as a radio's tuning dial, for a radio with only the knob.

Twisted left, right, left -- NOT pressed, GESTURE_CLICKS or more each way, all of it
inside GESTURE_WINDOW_S (a stop of up to PAUSE_S inside it is fine) -- the knob stops
being the volume: the volume goes back to where it was before the twist (the twist
itself turned it), a rising beep says so, and now it's a tuning dial over the preset
buttons that hold something to listen to (a station, music, a podcast, a book: the
buttons doing an action -- the time, the news, a sleep time -- aren't on the dial).

CLICKS_PER_CHANNEL clicks move one channel: right up the buttons, left down. The dial
stops at the ends -- turning past the first or the last gives a low beep. Each
channel reached is said by its number ("numbers": "Three" for button three) or by
name ("spoken") -- both made ahead by io/button_names.py, so there's no waiting --
pips until they're made, or on a radio with no voice. Left on a channel for
TUNE_AFTER_S it's tuned (the step that button was last on, or its first that's
something to listen to); turning on drops a slow or broken station at once. So
spinning past three channels doesn't start three streams.

A press of the knob is the only way out: a pip, and the knob is the volume again
(a channel just reached, not tuned yet, is tuned first). There's no timeout. In
the volume, the press is pause / play as ever. Pressed and turned (seeking, the
Wi-Fi twist: io/knob.py) is untouched, as are the page's volume and buttons.

Nothing is written to the card: tuning is a button press like any other.

How it came to be (Phonette, 2026-12-21): first one channel a click, tuned 2 s after
the last -- too quick, and slow stations made it muddled; the listener asked for a
dial: 5 clicks a channel, stops at the ends, a press to leave. The twist was found
too tightly timed: now a 3 s window and a stop allowed, with 4 clicks each way to
make up for it (counted, not guessed: test_knob_channels.py -- 1 accidental twist in
20000 random volume turns; 15 with 3 clicks).

Why left-right-left: setting the volume often goes a click or two down, up, down; a
deliberate flick each way doesn't. (The Wi-Fi twist is the other way round and
pressed.) Off unless the radio's settings say "numbers" or "spoken" (knob_channels):
a radio like Carisbrooke keeps its one theme.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from sleepradiopi.io.announce import Clip, beep, pip
from sleepradiopi.io import presets as presets_mod

log = logging.getLogger(__name__)

MODES = ("off", "numbers", "spoken")  # knob_channels ("ticks", the first name for numbers, is read as it)
OLD = {"ticks": "numbers"}
GESTURE = (-1, 1, -1)                 # left, right, left
GESTURE_CLICKS = 4                    # at least this many clicks each way...
GESTURE_MAX = 10                      # ...and no more (a long turn down isn't the twist's first leg)
GESTURE_WINDOW_S = 3.0                # the whole twist inside this
PAUSE_S = 1.0                         # a stop this long between clicks: what went before isn't the twist
FLICK_GAP_S = 0.25                    # clicks closer than this to the last are the twist's own flick running on
CLICKS_PER_CHANNEL = 5                # the dial: this many clicks a channel
TUNE_AFTER_S = 1.0                    # left on a channel this long: it's tuned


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


def number(index: int) -> str:
    """What's said for a button: "One." for the first."""
    return presets_mod.WORDS[index].capitalize() + "."


def words(count: int) -> list[str]:
    """The numbers to have made ahead."""
    return [number(i) for i in range(min(count, len(presets_mod.WORDS)))]


def listenable(button) -> list[int]:
    """The steps of a button that are something to listen to (not an action)."""
    return [k for k, p in enumerate(presets_mod.steps(button)) if p["kind"] not in presets_mod.INSTANT]


class KnobChannels:
    """Sits between the knob and the speaker: turns go to the volume, or (in tuning
    mode) to the dial; a press is pause / play, or (tuning) back to the volume."""

    def __init__(self, control, presets, clock: Callable[[], float] = time.monotonic,
                 timer: Callable = threading.Timer) -> None:
        self.control, self.presets = control, presets
        self.clock, self._timer_cls = clock, timer
        self._lock = threading.Lock()
        self._events: list = []          # recent volume turns: (when, clicks, volume before)
        self.active = False              # in tuning mode
        self._on: int | None = None      # the button the dial's on (None: none yet)
        self._tuned: int | None = None   # the button last tuned from the dial (or playing when it came in)
        self._acc = 0                    # clicks towards the next channel (+ right, - left)
        self._timer = None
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
        """The knob pressed (a short press): pause / play, or -- tuning -- back to the volume."""
        if self.active:
            self._leave()
            return
        self.control.toggle()

    # --- tuning mode ---
    def _channels(self) -> list[int]:
        return [i for i, b in enumerate(self.presets.presets) if listenable(b)]

    def _playing(self) -> int | None:
        now = self.presets.current()
        for i in self._channels():
            if any(presets_mod.same(p, now) for p in presets_mod.steps(self.presets.presets[i])):
                return i
        return None

    def _enter(self, volume_before: int, now: float) -> None:
        self.control.set_volume(volume_before)       # (the twist turned it: back as it was)
        if not self._channels():
            log.info("knob: tuning twist, but no button holds anything to listen to")
            self._clip(beep((440.0, 330.0)))
            return
        playing = self._playing()
        with self._lock:
            self.active, self._acc, self._last_click, self._flick = True, 0, now, True
            self._on = self._tuned = playing
        log.info("knob: tuning mode (%s), on %s", self.mode, "button %d" % (playing + 1) if playing is not None else "none")
        self._clip(beep((660.0, 990.0)))

    def _dial(self, clicks: int):
        """CLICKS_PER_CHANNEL clicks a channel; a low beep turning past either end."""
        chans = self._channels()
        if not chans:
            return None
        if self._acc * clicks < 0:
            self._acc = 0                    # (turned back: counts from here)
        self._acc += clicks
        if abs(self._acc) < CLICKS_PER_CHANNEL:
            return None
        way = 1 if self._acc > 0 else -1
        self._acc = 0
        if self._on in chans:
            k = chans.index(self._on) + way
        else:                                # not on a button yet: the first (right) or the last (left)
            k = 0 if way > 0 else len(chans) - 1
        if not 0 <= k < len(chans):
            log.info("knob: tuning: the %s end", "top" if way > 0 else "bottom")
            return lambda: self._clip(beep((220.0,), each_s=0.25))
        self._on = chans[k]
        self._arm(self._on)
        index = self._on
        return lambda: self._cue(index)

    def _cue(self, index: int) -> None:
        """Where the dial's got to: the button's number or name (pips till they're made)."""
        button = self.presets.presets[index]
        chain = presets_mod.steps(button)
        k = self._step_of(index, button)
        sound, said = None, "pips (the words aren't made yet)"
        if self.mode == "spoken" and chain:
            sound = self._name(presets_mod.spoken(chain[k], self.presets.label(chain[k])))
            said = "its name"
        if sound is None:
            sound, said = self._name(number(index), always=True), "its number"
        if sound is None:
            sound, said = presets_mod.step_pips(index + 1), "pips (the words aren't made yet)"
        log.info("knob: tuning: button %d (%s): %s", index + 1, self.presets.label(chain[k]) if chain else "empty", said)
        self._clip(sound)

    def _name(self, text: str, always: bool = False):
        """A made-ahead line (None till it's made). always: even with the DJ off."""
        p = self.presets
        if p.names is None or not getattr(p.station, "_has_voice", False):
            return None
        if not always and not getattr(p.station, "dj_on", True):
            return None
        try:
            clip = p.names.clip(text)
        except Exception:
            log.exception("knob: channel name")
            return None
        return clip if clip is not None and len(clip) else None

    def _step_of(self, index: int, button) -> int:
        """The step a button plays from the dial: the one it was last on, if that's
        something to listen to; else its first that is."""
        ok = listenable(button)
        k = self.presets._at.get((self.presets.bank, index), ok[0] if ok else 0)
        return k if k in ok else (ok[0] if ok else 0)

    def _arm(self, index: int) -> None:
        self._disarm()
        t = self._timer = self._timer_cls(TUNE_AFTER_S, self._tune, args=(index,))
        t.daemon = True
        t.start()

    def _disarm(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _tune(self, index: int) -> None:
        """Left on a channel: tune it (staying in tuning mode)."""
        with self._lock:
            if not self.active or self._on != index:
                return
            self._timer = None
            if self._tuned == index:
                return                       # (back where it was: it's on already)
            self._tuned = index
        if self._busy():
            return
        button = self.presets.presets[index]
        if not listenable(button):
            return
        log.info("knob: tuning: button %d tuned", index + 1)
        self.presets._step(index, self._step_of(index, button), quiet=True)

    def _leave(self) -> None:
        """The press: back to the volume (a channel just reached is tuned first)."""
        with self._lock:
            if not self.active:
                return
            pending = self._on if self._timer is not None else None
            self._disarm()
        if pending is not None:
            self._tune(pending)
        with self._lock:
            self.active = False
        log.info("knob: tuning mode left; the knob is the volume again")
        self._clip(pip())

    def _clip(self, audio) -> None:
        play = getattr(self.control, "play_clip", None)
        if play is not None:
            play(Clip(audio, "button", "Knob"))
