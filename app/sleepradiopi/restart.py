"""Back on after a restart nobody asked for (a power cut, a crash): as the radio was, and quiet at night.

On 2026-12-23 Nightingale restarted at 3 am, chimed, and played to a sleeping house: a radio used to play at every
power-on. Now the speaker's saved state (speaker.json, beside the volume) says whether it was playing:

  * paused: it stays paused, with no chime;
  * playing, at night (the page's day/night times, 21:00-07:00 unless changed): quiet too, until someone wants it;
  * playing, by day: it plays on, as before;
  * a restart asked for ("asked"), or switched on again after a proper shutdown (no "paused" at all): it plays.

Standard library only: the start-up chime asks this first, and must come out at once.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

NIGHT = (21 * 60, 7 * 60)                 # minutes after midnight, as the page's day and night (presets' auto)
CLOCK_FLAG = "SLEEPRADIOPI_CLOCK_FLAG"    # (config/clock.py; the chime runs without it set)


def _json(path: Path) -> dict:
    try:
        got = json.loads(path.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def night_hours(home: Path) -> tuple[int, int]:
    auto = _json(home / ".config" / "sleepradiopi" / "config.json").get("buttons_auto")
    auto = auto if isinstance(auto, dict) else {}
    hours = [auto.get(k, d) for k, d in zip(("night_min", "day_min"), NIGHT)]
    return tuple(h if isinstance(h, int) and not isinstance(h, bool) and 0 <= h < 1440 else d
                 for h, d in zip(hours, NIGHT))


def clock_known() -> bool:
    return Path(os.environ.get(CLOCK_FLAG) or "/run/time-synced").exists()


def is_night(home: Path, now: time.struct_time | None = None) -> bool:
    now = now or time.localtime()
    if now.tm_year < 2025:                # (no clock at all: 1970)
        return False
    start, end = night_hours(home)
    at = now.tm_hour * 60 + now.tm_min
    return start <= at < end if start <= end else at >= start or at < end


def noise_stays_off(home: Path) -> bool:
    """Coming back quiet, does the noise layer wait too? At night, or if the radio was turned down to zero."""
    return _json(home / ".local" / "state" / "sleepradiopi" / "speaker.json").get("zero") is True or is_night(home)


def quiet(home: Path, now: time.struct_time | None = None, known: bool | None = None) -> str | None:
    """Why it should come back quiet: "paused", "night", or None (it plays)."""
    was = _json(home / ".local" / "state" / "sleepradiopi" / "speaker.json")
    paused = was.get("paused")
    if paused is True:
        return "paused"
    if paused is not False or was.get("asked") or (home / ".update" / "pending.json").exists():
        return None                       # (switched off properly; a restart asked for; an update put in while it played)
    # Before the internet time the clock is the one saved minutes before the power went: right after a short cut.
    # A radio that works without Wi-Fi may have one that's days out: it isn't believed.
    if not (clock_known() if known is None else known) and _json(home / "wifi.json").get("offline"):
        return None
    return "night" if is_night(home, now) else None
