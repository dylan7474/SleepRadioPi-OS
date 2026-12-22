"""DAB and DAB+ for the Sleep Radio receiver: rtl_tcp and welle-cli, looked after.

A DAB transmission is a block 1.5 MHz wide with a dozen or more stations in it
(a multiplex: the BBC's national one is on block 12B). One dongle takes in one
block, and welle-cli (from the welle.io package) takes it apart and serves each
station as MP3 on this machine. So changing to another station of the same block
is quick, and to one in another block takes a few seconds while the dongle moves.

The receiver treats it as it does broadcast FM: a band whose channels are the
stations, one at a time. Its channels are told apart by frequency everywhere
(the radio's page included), and the stations of a block share one -- so each is
given a place of its own inside its block, worked out from its service number
(place()). It's a name, not somewhere to tune: the dongle always goes to the block.
"""

from __future__ import annotations

import json
import logging
import statistics
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger("receiver")

RTL_PORT, WEB_PORT = 47_140, 47_180       # rtl_tcp's and welle-cli's (+ which receiver this is, on a computer with two)
OPEN_S = 8.0                 # the dongle opens within this, or something else has it
FIND_S = 30.0                # a station is found in its block within this, or it isn't there
SETTLED_S = 15.0             # a block this long on the air has told all its stations' names
WELLE = Path("/opt/sleepradio-receiver/welle")       # where install.sh unpacks it (its own few libraries beside it)

BLOCKS = {"5A": 174_928, "5B": 176_640, "5C": 178_352, "5D": 180_064, "6A": 181_936, "6B": 183_648, "6C": 185_360, "6D": 187_072,
          "7A": 188_928, "7B": 190_640, "7C": 192_352, "7D": 194_064, "8A": 195_936, "8B": 197_648, "8C": 199_360, "8D": 201_072,
          "9A": 202_928, "9B": 204_640, "9C": 206_352, "9D": 208_064, "10A": 209_936, "10B": 211_648, "10C": 213_360, "10D": 215_072,
          "11A": 216_928, "11B": 218_640, "11C": 220_352, "11D": 222_064, "12A": 223_936, "12B": 225_648, "12C": 227_360, "12D": 229_072,
          "13A": 230_784, "13B": 232_496, "13C": 234_208, "13D": 235_776, "13E": 237_488, "13F": 239_200}      # centres, kHz

# DAB sends a station's name in sixteen letters at most: these in full (as they were sent on 2026-12-22 -- a station
# that changes its name is no longer the one here, and is called what it says).
FULL = {"BBC Radio1": "BBC Radio 1", "BBC Radio2": "BBC Radio 2", "BBC Radio3": "BBC Radio 3", "BBC Radio4": "BBC Radio 4",
        "BBC Radio5Live": "BBC Radio 5 Live", "BBC Radio5SX": "BBC Radio 5 Sports Extra", "BBC Radio6Music": "BBC Radio 6 Music",
        "BBC Radio1Dance": "BBC Radio 1 Dance", "BBC Radio1Anthms": "BBC Radio 1 Anthems", "BBC Radio1Xtra": "BBC Radio 1Xtra",
        "BBC Radio3Unwind": "BBC Radio 3 Unwind", "BBC Radio4Extra": "BBC Radio 4 Extra", "BBC AsianNetwork": "BBC Asian Network",
        "BBC WorldService": "BBC World Service", "Smooth NE": "Smooth North East", "Capital NE": "Capital North East",
        "Grt Hits Tees": "Greatest Hits Radio Tees", "HEAT RADIO": "Heat Radio", "KISS XTRA": "KISS Xtra", "KISS DANCE": "KISS Dance",
        "Absolute 00s": "Absolute Radio 00s", "Absolute 10s": "Absolute Radio 10s"}

SWEEP = "174M:240M:16k"      # the whole DAB band, for rtl_power
SWEEP_S = 10                 # ...listened to for this long at a time
STANDS_DB = 5.0              # a block stands this much over the gap beside it (the ones received here, 7 to 30 dB; with less it's
                             # too weak to be taken apart, and the noise makes 4 by itself: each one tried costs ten seconds)
LOCK_S = 8.0                 # a block says what it's called within this, or it can't be received
NAMES_S = 20.0               # ...and names all its stations within this
STEADY_S = 4.0               # ...which is when nothing has been added for this long


def place(block: str, sid: int, taken=()) -> int:
    """A station's own place in its block (Hz, to 100 Hz: it goes into addresses as MHz with four decimals). From
    its service number, so that it stays the same whatever else comes and goes."""
    hz = BLOCKS[block] * 1000 - 204_800 + (sid & 0xFFF) * 100
    while hz in taken:
        hz += 409_600 if hz < BLOCKS[block] * 1000 + 204_800 else 100
    return hz


def channels(book: dict) -> list[dict]:
    """The band's channels: every station of every block, a block's by service number (which has the BBC's in order)."""
    return [{"freq": st["freq"], "name": st["name"], "block": block, "sid": int(sid), "multiplex": b.get("name", ""), "kbps": st.get("kbps"),
             "type": st.get("type", "DAB"), **({"missing": True} if st.get("missing") else {})}
            for block, b in sorted(book.items(), key=lambda kv: BLOCKS[kv[0]]) for sid, st in sorted(b["stations"].items(), key=lambda kv: int(kv[0]))]


def learn(book: dict, block: str, name: str, heard: dict[int, dict]) -> dict:
    """The book with what a block was just heard to have. A station keeps its place for good; one not heard stays as it was."""
    old = book.get(block) or {"name": "", "stations": {}}
    stations = {k: dict(v) for k, v in old["stations"].items()}
    for sid, d in sorted(heard.items()):
        if d["name"]:
            freq = (stations.get(str(sid)) or {}).get("freq") or place(block, sid, {st["freq"] for st in stations.values()})
            stations[str(sid)] = {"freq": freq, "name": FULL.get(d["name"], d["name"]), "kbps": d.get("kbps"), "type": d.get("type", "DAB")}
    return {**book, block: {"name": name or old["name"], "stations": stations}}


def missed(book: dict, heard: dict[str, set[int]]) -> dict:
    """After a scan: a station it didn't hear is marked, not taken away (a bad moment mustn't lose a button its station)."""
    return {block: {**b, "stations": {sid: ({**st} if int(sid) in heard.get(block, ()) else {**st, "missing": True}) for sid, st in b["stations"].items()}}
            for block, b in book.items()}


def load_book(path: Path | None) -> dict:
    """{block: {"name", "stations": {service number: {"freq", "name", "kbps", "type", "missing"?}}}}, as it was kept."""
    try:
        book = json.loads(path.read_text())["blocks"] if path is not None else {}
        channels(book)
        return book
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return {}


def standing(csv: str) -> list[tuple[str, float]]:
    """rtl_power's rows -> the blocks with something in them, the strongest first, and by how many dB each stands out.
    A block fills its 1.5 MHz evenly and leaves a gap before the next: its middle is over the lower of its two gaps."""
    at: list[tuple[float, float]] = []
    for line in csv.splitlines():
        try:
            f = line.split(",")
            lo, step, vals = float(f[2]), float(f[4]), [float(v) for v in f[6:]]
        except (ValueError, IndexError):
            continue
        at += [(lo + i * step, v) for i, v in enumerate(vals) if v == v and abs(v) < 1e6]
    out = []
    for block, khz in BLOCKS.items():
        mid, low, high = ([v for hz, v in at if a <= hz / 1000 - khz <= b] for a, b in ((-700, 700), (-900, -800), (800, 900)))
        gaps = [statistics.median(g) for g in (low, high) if g]
        if mid and gaps and (up := statistics.median(mid) - min(gaps)) >= STANDS_DB:
            out.append((block, round(up, 1)))
    return sorted(out, key=lambda b: -b[1])


def services(mux: dict) -> dict[int, dict]:
    """welle-cli's mux.json -> {service number: {"name", "text", "kbps", "type"}}: the ones with sound (a guide or a data service has none)."""
    out = {}
    for s in mux.get("services") or []:
        try:
            if not s.get("url_mp3"):
                continue
            label = s.get("label") or {}
            name = " ".join(str(label.get("label") if isinstance(label, dict) else label).split())
            out[int(s["sid"], 16)] = {"name": name, "text": " ".join(str((s.get("dls") or {}).get("label") or "").split()),
                                      "kbps": ((s.get("components") or [{}])[0].get("subchannel") or {}).get("bitrate"),
                                      "type": (s.get("components") or [{}])[0].get("ascty") or "DAB"}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def multiplex(mux: dict) -> tuple[str, str]:
    """What a block calls itself, and its number: ("BBC National DAB", "0xce15"); empty while it isn't received."""
    e = mux.get("ensemble") or {}
    label = e.get("label") or {}
    return " ".join(str(label.get("label") if isinstance(label, dict) else label).split()), str(e.get("id") or "")


def listening(port: int) -> bool:
    """Is anything listening on this port here? (Looked up, not tried: rtl_tcp takes one caller, and a try would be it.)"""
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = Path(f).read_text().splitlines()[1:]
        except OSError:
            continue
        if any(r.split()[3] == "0A" and int(r.split()[1].rsplit(":", 1)[1], 16) == port for r in rows):
            return True
    return False


class Dab:
    """One dongle on DAB: start(block, sid), move(block, sid) while it runs, stop(). audio(bytes) is called with the
    station's MP3, found(block, its name, its services()) once a block has been on a while, failed(why) if it can't go on."""

    def __init__(self, rtl_tcp: str, audio, found, failed, device="0", ppm: int = 0, nth: int = 0, welle: Path = WELLE) -> None:
        self.rtl_tcp, self.device, self.ppm = rtl_tcp, device, ppm
        self.rtl_port, self.web_port = RTL_PORT + nth, WEB_PORT + nth
        self._audio, self._found, self._failed = audio, found, failed
        self.welle = welle
        self.rtl: subprocess.Popen | None = None
        self.proc: subprocess.Popen | None = None        # welle-cli
        self.block, self.sid = "", 0
        self.text = ""                                   # what the station says is on
        self.snr: float | None = None
        self._gen = 0                                    # bumped with every move: the thread that was playing the last one stops
        self._since = 0.0
        self._stopped = threading.Event()

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.web_port}{path}"

    def start(self, block: str, sid: int | None) -> None:
        """sid None: the block alone, nothing played (look() says what it has)."""
        cli = self.welle / "welle-cli"
        if not cli.exists():
            raise ValueError("DAB needs welle-cli on the receiver: run receiver/install.sh again")
        self.rtl = subprocess.Popen([self.rtl_tcp, "-a", "127.0.0.1", "-p", str(self.rtl_port), "-d", str(self.device), "-P", str(self.ppm)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + OPEN_S
        while not listening(self.rtl_port):
            if self.rtl.poll() is not None or time.monotonic() > deadline:
                self.stop()
                raise ValueError("the dongle didn't start (is something else using it?)")
            time.sleep(0.1)
        self.proc = subprocess.Popen([str(cli), "-c", block, "-w", str(self.web_port), "-T", "-F", f"rtl_tcp,127.0.0.1:{self.rtl_port}"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={"LD_LIBRARY_PATH": str(self.welle), "HOME": "/tmp"})
        self._go(block, sid)
        if sid is None:
            return
        threading.Thread(target=self._watch, name="dab-watch", daemon=True).start()

    def _go(self, block: str, sid: int | None) -> None:
        if block != self.block:
            self._since, self.snr = time.monotonic(), None
        self.block, self.sid, self.text = block, sid or 0, ""
        self._gen += 1
        if sid is None:
            return
        threading.Thread(target=self._play, args=(self._gen, sid), name="dab-play", daemon=True).start()

    def _mux(self) -> dict:
        with urllib.request.urlopen(self._url("/mux.json"), timeout=4) as r:
            return json.loads(r.read())

    def look(self, not_id: str = "") -> tuple[str, str, dict[int, dict]] | None:
        """What the block it's on has: (its name, its number, its services()), once that has settled; None if it can't
        be received. not_id: the block before's number (what's said of that one still, just after moving, isn't this)."""
        began = grew = time.monotonic()
        best: tuple[str, str, dict[int, dict]] | None = None
        while not self._stopped.wait(0.5):
            now = time.monotonic()
            if self.proc is None or self.proc.poll() is not None:
                raise ValueError("the DAB decoder stopped")
            try:
                mux = self._mux()
                name, ident = multiplex(mux)
                heard = {s: d for s, d in services(mux).items() if d["name"]}
            except (OSError, ValueError, AttributeError):
                name = ident = ""
                heard = {}
            if heard and name and ident != not_id and (best is None or len(heard) > len(best[2])):
                best, grew = (name, ident, heard), now
            if best is None and now - began > LOCK_S or best is not None and now - grew > STEADY_S or now - began > NAMES_S:
                return best
        return best

    def move(self, block: str, sid: int | None) -> None:
        """To another station: of this block at once, of another once the dongle is there."""
        if block != self.block:
            self._gen += 1                               # (the one playing lets go first)
            try:
                with urllib.request.urlopen(urllib.request.Request(self._url("/channel"), data=block.encode(), method="POST"), timeout=8) as r:
                    r.read()
            except (OSError, ValueError) as e:
                raise ValueError(f"the receiver couldn't move to block {block} ({e})") from None
        self._go(block, sid)

    def _play(self, gen: int, sid: int) -> None:
        """This station's MP3, for as long as it's the one wanted; asked for again if it breaks off."""
        until = time.monotonic() + FIND_S
        while gen == self._gen and not self._stopped.is_set():
            try:
                with urllib.request.urlopen(self._url(f"/mp3/0x{sid:x}"), timeout=5) as r:
                    while gen == self._gen and (data := r.read1(4096)):
                        if gen != self._gen:
                            return
                        until = time.monotonic() + FIND_S
                        self._audio(data)
            except (OSError, ValueError):                # (not there yet: it's still finding what's in the block)
                pass
            if gen == self._gen and time.monotonic() > until:
                self._failed(f"that station isn't being received on block {self.block}")
                return
            self._stopped.wait(0.5)

    def _watch(self) -> None:
        told = ""
        while not self._stopped.wait(2.0):
            for name, p in (("the dongle", self.rtl), ("the DAB decoder", self.proc)):
                if p is not None and p.poll() is not None and not self._stopped.is_set():
                    self._failed(f"{name} stopped (exit {p.returncode})")
                    self.stop()
                    return
            block, since, sid = self.block, self._since, self.sid
            try:
                mux = self._mux()
                heard, snr = services(mux), (mux.get("demodulator") or {}).get("snr")
            except (OSError, ValueError, AttributeError):
                continue
            if block != self.block or sid != self.sid:   # (moved meanwhile)
                continue
            self.snr = snr
            self.text = heard.get(sid, {}).get("text", "")
            if told != block and heard and time.monotonic() - since > SETTLED_S:
                told = block
                self._found(block, multiplex(mux)[0], heard)

    def stop(self) -> None:
        self._stopped.set()
        self._gen += 1
        for p, wait_s in ((self.proc, 3.0), (self.rtl, 0.0)):       # (rtl_tcp with a caller takes no notice of being asked)
            if p is None or p.poll() is not None:
                continue
            if wait_s:
                p.terminate()
                try:
                    p.wait(timeout=wait_s)
                    continue
                except subprocess.TimeoutExpired:
                    pass
            p.kill()
            p.wait()


def scan(dab: Dab, rtl_power: str, gain: float, say, found=lambda block, name, heard: None) -> dict[str, tuple[str, dict[int, dict]]]:
    """Every block that can be received here: {block: (its name, its services())}. The band is swept for what
    stands out (half a minute or so), and each of those is listened to until it has said what it has. say(what's
    happening, done, of) as it goes, found(block, its name, its services()) with each. ValueError if it can't be done."""
    say("Sweeping the DAB band for signals", 0, 0)
    try:
        p = subprocess.Popen([rtl_power, "-d", str(dab.device), "-p", str(dab.ppm), "-g", f"{gain:.1f}", "-f", SWEEP, "-i", str(SWEEP_S), "-1", "-"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError as e:
        raise ValueError(f"the sweep needs rtl_power on the receiver ({e})") from None
    try:
        csv = p.communicate(timeout=120)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise ValueError("the sweep never finished") from None
    if not csv.strip():
        raise ValueError("the dongle didn't start (is something else using it?)")
    time.sleep(0.5)                                      # (the dongle needs a moment before it's opened again)
    blocks = standing(csv)
    log.info("DAB scan: standing out: %s", ", ".join(f"{b} {db:g} dB" for b, db in blocks) or "nothing")
    out: dict[str, tuple[str, dict[int, dict]]] = {}
    last = ""
    for n, (block, _db) in enumerate(blocks):
        say(f"Listening to block {block}", n, len(blocks))
        if n == 0:
            dab.start(block, None)
        else:
            dab.move(block, None)
        got = dab.look(last)
        if got is not None:
            name, last, heard = got
            out[block] = (name, heard)
            found(block, name, heard)
            log.info("DAB scan: block %s: %s, %d stations", block, name, len(heard))
    return out
