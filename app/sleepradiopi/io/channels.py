"""Channel mode: the volume knob changing channels, for a radio with only the knob.

Twisted left, right, left -- NOT pressed, GESTURE_CLICKS or more each way, all of it
inside GESTURE_WINDOW_S -- the knob stops being the volume: the volume goes back to
where it was before the twist (the twist itself turned it), a rising beep says so,
and now each click moves on (or back) through the preset buttons that hold
something, in the set in use (day or night), round and round. Each one landed on is
said by name ("spoken": made ahead by io/button_names.py, so there's no waiting) or
by its number in pips ("ticks": three pips for button three; also when a name isn't
ready, or the DJ's switched off). Left on one for SETTLE_S it plays (the step that
button was last on) and the knob is the volume again; a twist with no turn after it
goes back to the volume after IDLE_S, nothing changed.

A press is pause / play in both modes ("pause"), or -- knob_channels_press "choose"
-- in channel mode it plays the one it's on at once. Pressed and turned (seeking,
the Wi-Fi twist: io/knob.py) is untouched, as are the page's volume and buttons.

Nothing is written to the card: the choice is a button press like any other.

Why left-right-left, and so many clicks so quickly: setting the volume often goes a
click or two down, up, down; a deliberate flick each way doesn't. (The Wi-Fi twist is
the other way round and pressed.) Off unless the radio's settings say "ticks" or
"spoken" (knob_channels): a radio like Carisbrooke keeps its one theme.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from sleepradiopi.io.announce import Clip, beep, pip
from sleepradiopi.io import presets as presets_mod

log = logging.getLogger(__name__)

MODES = ("off", "ticks", "spoken")    # knob_channels
PRESS = ("pause", "choose")           # knob_channels_press
GESTURE = (-1, 1, -1)                 # left, right, left
GESTURE_CLICKS = 3                    # at least this many clicks each way...
GESTURE_MAX = 10                      # ...and no more (a long turn down isn't the twist's first leg)
GESTURE_WINDOW_S = 2.0                # the whole twist inside this
SETTLE_S = 2.0                        # left on a channel this long: it plays, back to the volume
IDLE_S = 3.0                          # twisted in and not turned: back to the volume, nothing changed
PAUSE_S = 0.6                         # a stop this long between clicks: what went before isn't the twist
FLICK_GAP_S = 0.25                    # clicks closer than this to the last are the twist's own flick running on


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


class KnobChannels:
    """Sits between the knob and the speaker: turns go to the volume, or (in channel
    mode) to the channels; a press goes to pause / play unless it chooses."""

    def __init__(self, control, presets, clock: Callable[[], float] = time.monotonic,
                 timer: Callable = threading.Timer) -> None:
        self.control, self.presets = control, presets
        self.clock, self._timer_cls = clock, timer
        self._lock = threading.Lock()
        self._events: list = []          # recent volume turns: (when, clicks, volume before)
        self.active = False              # in channel mode
        self._on: int | None = None      # the button it's on (None: not moved yet)
        self._start: int | None = None   # the button playing when it came in (None: something else)
        self._timer = None
        self._last_click = 0.0
        self._flick = False              # the twist's last flick may still be running on

    # --- the settings (on the speaker control, as the knob's other settings are) ---
    @property
    def mode(self) -> str:
        m = getattr(self.control, "knob_channels", "off")
        return m if m in MODES else "off"

    @property
    def press_does(self) -> str:
        p = getattr(self.control, "knob_channels_press", "pause")
        return p if p in PRESS else "pause"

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
                    self._last_click = now           # (still the twist's flick: not a channel)
                    return
                self._flick = False
                self._last_click = now
                act = self._move(clicks)
            elif self.mode == "off" or self._busy():
                self._events.clear()
            else:
                self._events.append((now, clicks, self.control.speaker.volume))
                self._events = [e for e in self._events if now - e[0] <= GESTURE_WINDOW_S * 2]
        if act is not None:
            act()
            return
        if not self.active:
            self.control.knob(clicks)
            if self.mode != "off" and not self._busy():
                with self._lock:
                    before = find_gesture(self._events, now)
                    if before is not None:
                        self._events.clear()
                if before is not None:
                    self._enter(before, now)

    def press(self) -> None:
        """The knob pressed (a short press): pause / play, or in channel mode with
        "choose", play the one it's on now."""
        if self.active and self.press_does == "choose":
            with self._lock:
                on = self._on
            if on is not None:
                self._settled(on)
                return
            self._leave(quiet=False)
            return
        self.control.toggle()

    # --- channel mode ---
    def _channels(self) -> list[int]:
        return [i for i, b in enumerate(self.presets.presets) if presets_mod.steps(b)]

    def _playing(self) -> int | None:
        now = self.presets.current()
        for i in self._channels():
            if any(presets_mod.same(p, now) for p in presets_mod.steps(self.presets.presets[i])):
                return i
        return None

    def _enter(self, volume_before: int, now: float) -> None:
        self.control.set_volume(volume_before)       # (the twist turned it: back as it was)
        chans = self._channels()
        if not chans:
            log.info("knob: channel twist, but no button holds anything")
            self._clip(beep((440.0, 330.0)))
            return
        with self._lock:
            self.active, self._on, self._last_click, self._flick = True, None, now, True
            self._start = self._playing()
            self._arm(IDLE_S, None)
        log.info("knob: channel mode (%s), %d channel%s", self.mode, len(chans), "" if len(chans) == 1 else "s")
        self._clip(beep((660.0, 990.0)))

    def _move(self, clicks: int):
        """One click a channel (a quick spin still one a click: they're to be heard)."""
        chans = self._channels()
        if not chans:
            self._disarm()
            self.active = False
            return None
        at = self._on if self._on is not None else self._start
        if at in chans:
            k = (chans.index(at) + (1 if clicks > 0 else -1)) % len(chans)
        else:                                # not on a button yet: the first one this way
            k = 0 if clicks > 0 else len(chans) - 1
        self._on = chans[k]
        self._arm(SETTLE_S, self._on)
        index = self._on
        return lambda: self._cue(index)

    def _cue(self, index: int) -> None:
        """Where it's got to: the button's name, or its number in pips."""
        chain = presets_mod.steps(self.presets.presets[index])
        k = self._step_of(index, chain)
        sound = None
        if self.mode == "spoken" and chain:
            sound = self._name(chain[k])
        if sound is None:
            sound = presets_mod.step_pips(index + 1)
        log.info("knob: channel %d (%s)", index + 1, self.presets.label(chain[k]) if chain else "empty")
        self._clip(sound)

    def _name(self, preset: dict):
        p = self.presets
        if p.names is None or not getattr(p.station, "_has_voice", False) or not getattr(p.station, "dj_on", True):
            return None
        try:
            clip = p.names.clip(presets_mod.spoken(preset, p.label(preset)))
        except Exception:
            log.exception("knob: channel name")
            return None
        return clip if clip is not None and len(clip) else None

    def _step_of(self, index: int, chain: list) -> int:
        """The step a button plays here: the one it was last on (as coming back to it)."""
        k = self.presets._at.get((self.presets.bank, index), 0)
        return k if k < len(chain) else 0

    def _arm(self, after_s: float, index: int | None) -> None:
        self._disarm()
        t = self._timer = self._timer_cls(after_s, self._settled if index is not None else self._idle,
                                          args=(index,) if index is not None else ())
        t.daemon = True
        t.start()

    def _disarm(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _settled(self, index: int) -> None:
        with self._lock:
            if not self.active or self._on != index:
                return
            self._disarm()
            self.active = False
        if self._busy():
            return
        chain = presets_mod.steps(self.presets.presets[index])
        if not chain:
            return
        k = self._step_of(index, chain)
        log.info("knob: channel %d chosen; the knob is the volume again", index + 1)
        self._clip(pip())                    # (one pip: the knob is the volume again)
        self.presets._step(index, k, quiet=True)

    def _idle(self) -> None:
        self._leave(quiet=False)

    def _leave(self, quiet: bool = True) -> None:
        with self._lock:
            if not self.active:
                return
            self.active = False
            self._disarm()
        log.info("knob: channel mode left, nothing changed")
        if not quiet:
            self._clip(beep((990.0, 660.0)))

    def _clip(self, audio) -> None:
        play = getattr(self.control, "play_clip", None)
        if play is not None:
            play(Clip(audio, "button", "Knob"))
