"""What the radio was doing just before an underrun (a click or buzz).

aplay says "underrun!!!" when the sound card ran dry. Without knowing what
happened in the moment before, that's all anyone learns. So the speaker and
the web server note what they do here (in memory only: nothing is written to
the card), and on an underrun the last WINDOW_S is summed up in one log line
and kept for GET /api/diag/underruns (the last KEEP of them). 2026-12-21.

The notes: "show" (the programme handed the speaker a block: the gap since
the one before, and how much the card had queued), "fill" (the speaker filled
a stall with silence), "http" (a page request: what, and how long it took),
and the programme's own stages: "read" (waiting on ffmpeg for a file's next
block: the card and the decoding), "make" (from one block handed on to the
next: the read plus the sound work) and "out" (handing a block on); inside the
speaker's hand-over, "io_wait" / "lock_wait" (waiting for its locks: someone
else holding them) and "pipe" (writing to aplay: aplay not taking it).
"""

from __future__ import annotations

import collections
import os
import time

WINDOW_S = 1.5
KEEP = 20

_events: collections.deque = collections.deque(maxlen=3000)   # (when, kind, what, ms, extra)
_underruns: collections.deque = collections.deque(maxlen=KEEP)


def note(kind: str, what: str = "", ms: float = 0.0, extra: float | None = None) -> None:
    _events.append((time.monotonic(), kind, what, ms, extra))      # (deque.append is thread-safe)


def underrun(message: str, now: float | None = None) -> dict:
    """An underrun just reported: sum up the WINDOW_S before it, keep it, and return it."""
    now = time.monotonic() if now is None else now
    recent = [e for e in list(_events) if now - e[0] <= WINDOW_S]
    shows = [e for e in recent if e[1] == "show"]
    https = sorted((e for e in recent if e[1] == "http"), key=lambda e: -e[3])
    gap = max(shows, key=lambda e: e[3], default=None)
    queued = [e[4] for e in shows if e[4] is not None]
    def most(kind):
        return round(max((e[3] for e in recent if e[1] == kind), default=0)) or None
    try:
        load = round(os.getloadavg()[0], 2)
    except OSError:
        load = None
    summary = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "message": message.strip(),
        "show_writes": len(shows),
        "show_biggest_gap_ms": round(gap[3]) if gap else None,
        "show_biggest_gap_ago_s": round(now - gap[0], 2) if gap else None,
        "queued_lowest_s": round(min(queued), 3) if queued else None,
        "fills": sum(1 for e in recent if e[1] == "fill"),
        "read_longest_ms": most("read"),
        "make_longest_ms": most("make"),
        "out_longest_ms": most("out"),
        "io_wait_longest_ms": most("io_wait"),
        "lock_wait_longest_ms": most("lock_wait"),
        "pipe_longest_ms": most("pipe"),
        "page_requests": len(https),
        "page_slowest": [{"what": e[2], "ms": round(e[3])} for e in https[:3]],
        "load": load,
    }
    _underruns.append(summary)
    return summary


def describe(s: dict) -> str:
    """One log line for an underrun's summary."""
    slow = ", ".join(f"{p['what']} {p['ms']} ms" for p in s["page_slowest"]) or "none"
    gap = "none" if s["show_biggest_gap_ms"] is None else \
        f"{s['show_biggest_gap_ms']} ms, {s['show_biggest_gap_ago_s']} s before"
    return (f"the {WINDOW_S:g} s before: programme writes {s['show_writes']} (biggest gap {gap}; "
            f"least queued {s['queued_lowest_s']} s), longest file read {s.get('read_longest_ms')} ms, "
            f"longest making a block {s.get('make_longest_ms')} ms, longest handing one on {s.get('out_longest_ms')} ms "
            f"(of it: waiting for the speaker's locks {s.get('io_wait_longest_ms')} / {s.get('lock_wait_longest_ms')} ms, "
            f"writing to aplay {s.get('pipe_longest_ms')} ms), "
            f"silence fills {s['fills']}, "
            f"page requests {s['page_requests']} (slowest: {slow}), load {s['load']}")


def underruns() -> list[dict]:
    return list(_underruns)
