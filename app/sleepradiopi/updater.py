"""Updates over the internet, from GitHub releases, started from the web page.

A release (made by scripts/release.sh) has the system image (rootfs.squashfs)
and a manifest.json: {"version", "notes", "rootfs": {"file", "size",
"sha256"}, "kernel_sha256", "config_txt": {"file", "sha256"}}. The page
checks for one; Install hands it to the root helper (update-watch), which
does what scripts/update.sh does from the PC:

  1. refuse if the kernel changed (it lives on the shared boot partition:
     that needs the card in a PC, as ever);
  2. stream the image straight into the root slot the Pi isn't running from
     (p2 or p3), then read it back and check its SHA-256;
  3. bring config.txt up to date if it changed (kept for the sound board this
     radio has: config/soundboard.py);
  4. point cmdline.txt at the new slot, note the update as pending, reboot.

After the reboot the station confirms it once music is playing. If it hasn't
within CONFIRM_S, the boot watchdog (also root) points cmdline.txt back at
the old slot and reboots: a broken update undoes itself. Either way the
station says what happened, once. The DJ talks through it: downloading,
restarting, "updated to version 1.2".

The download is checked against the manifest's SHA-256 (both come from the
same release, over HTTPS).

A radio with no internet (one that works without Wi-Fi, visited on its own
network) takes the same release from a file instead: the release's
sleepradio-VERSION.update, a plain tar of manifest.json, the image and
config.txt, fetched on a phone or PC and sent from the page (Updates ->
From a file). The station keeps it in STATE (BUNDLE) and hands the helper
its manifest with "bundle" instead of URLs; from there it's the same road --
the same checks, the same spare slot, the same way back if it doesn't start.
The file is as trusted as whoever can use the page: it isn't signed.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from sleepradiopi.config import soundboard

log = logging.getLogger(__name__)

DEFAULT_SOURCE = "github:dylan7474/SleepRadioPi-OS"
VERSION_FILE = Path("/etc/sleepradiopi-version")
RUN = Path("/run/sleepradiopi")
REQUEST, STATUS, GO = RUN / "update-request", RUN / "update-status", RUN / "update-reboot"
STATE = Path("/data/radio/.update")
STAY_PAUSED = "stay-paused"                # in STATE: the radio was paused when the update was installed        # pending.json, result.json (the station can write here)
CONFIRM_S = 300                           # the new system must be on air within this
SLOT_BYTES = 256 * 1024 * 1024
UA = {"User-Agent": "SleepRadioPi-updater"}
BUNDLE = "bundle.update"                  # an update sent from the page as a file, kept in STATE
BUNDLE_SPARE = 8 * 1024 * 1024            # ...and the room that must be left there besides
BUSY = ("requested", "downloading", "writing", "verifying", "ready")


def this_version(path: Path = VERSION_FILE) -> str:
    try:
        return path.read_text().strip() or "unknown"
    except OSError:
        return "unknown"


def _get(url: str, timeout: float = 20):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)


def download(url: str, size: int, write: Callable[[bytes], None],
             progress: Callable[[int], None] = lambda got: None, attempts: int = 8) -> int:
    """Fetch exactly size bytes, handing them to write() in order. GitHub's
    download servers sometimes close the connection early -- and Python then
    just sees the end -- so a short download carries on from where it
    stopped (an HTTP Range request), up to attempts times. Returns the bytes got."""
    got = 0
    for attempt in range(attempts):
        headers = dict(UA)
        if got:
            headers["Range"] = f"bytes={got}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                if got and r.status != 206:           # the server ignored the Range
                    log.warning("the server can't resume a download (%d of %d bytes)", got, size)
                    return got                        # the caller's checksum refuses it
                while chunk := r.read(1 << 20):
                    if got + len(chunk) > size:
                        raise ValueError("the download is bigger than the release says")
                    write(chunk)
                    got += len(chunk)
                    progress(got)
        except (OSError, urllib.error.URLError, http.client.HTTPException) as e:
            log.warning("download interrupted at %d of %d bytes: %s", got, size, e)
        if got == size:
            return got
        log.warning("download stopped at %d of %d bytes; resuming (%d)", got, size, attempt + 1)
        time.sleep(min(2 ** attempt, 30))
    return got


def fetch_manifest(source: str = DEFAULT_SOURCE) -> dict:
    """The latest release's manifest, with absolute URLs filled in.
    source: "github:owner/repo" or a manifest.json URL (for testing)."""
    if source.startswith("github:"):
        repo = source.split(":", 1)[1]
        try:
            with _get(f"https://api.github.com/repos/{repo}/releases/latest") as r:
                release = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError("no releases have been published yet") from None
            raise
        assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
        if "manifest.json" not in assets:
            raise ValueError(f"release {release.get('tag_name')} has no manifest.json")
        base, manifest_url = None, assets["manifest.json"]
    else:
        assets, manifest_url = {}, source
        base = source.rsplit("/", 1)[0]
    with _get(manifest_url) as r:
        m = json.load(r)
    for key in ("version", "rootfs", "kernel_sha256"):
        if key not in m:
            raise ValueError(f"the release's manifest has no {key}")

    def url(name: str) -> str:
        return assets[name] if name in assets else f"{base}/{name}"
    m["rootfs"]["url"] = url(m["rootfs"]["file"])
    if m.get("config_txt"):
        m["config_txt"]["url"] = url(m["config_txt"]["file"])
    return m


def newer(release: str, current: str) -> bool:
    """Is the release different from (and, when both are numbers, newer than) this radio?"""
    def nums(v: str):
        m = re.match(r"v?(\d+(?:\.\d+)*)$", v.strip())
        return tuple(int(x) for x in m.group(1).split(".")) if m else None
    a, b = nums(release), nums(current)
    if a is not None and b is not None:
        return a > b
    return release.strip().lstrip("v") != current.strip().lstrip("v").split("-")[0]


def read_bundle(path: Path) -> dict:
    """The manifest of an update file, once the file has what the manifest says."""
    try:
        with tarfile.open(path, "r:") as t:
            sizes = {m.name: m.size for m in t.getmembers() if m.isfile()}
            if sizes.get("manifest.json", 1 << 30) > 1 << 20:
                raise ValueError("that isn't a Sleep Radio update file")
            m = json.load(t.extractfile("manifest.json"))
    except (tarfile.TarError, OSError, ValueError, EOFError, KeyError, AttributeError) as e:
        raise ValueError("that isn't a Sleep Radio update file") from e
    if not isinstance(m, dict) or not all(k in m for k in ("version", "rootfs", "kernel_sha256")):
        raise ValueError("that isn't a Sleep Radio update file")
    try:
        if sizes.get(m["rootfs"]["file"]) != int(m["rootfs"]["size"]):
            raise ValueError
        if m.get("config_txt") and m["config_txt"]["file"] not in sizes:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError("the update file is incomplete: fetch it again") from None
    return m


def _from_bundle(path: Path, name: str, size: int, write: Callable[[bytes], None],
                 progress: Callable[[int], None] = lambda got: None) -> int:
    """As download(), from a file inside the update file."""
    got = 0
    with tarfile.open(path, "r:") as t:
        f = t.extractfile(name)
        while got < size and (chunk := f.read(min(1 << 20, size - got))):
            write(chunk)
            got += len(chunk)
            progress(got)
    return got


# --- the root side (update-watch) ---------------------------------------------------------

class Paths:
    """Where things are; tests point these at a temporary folder."""

    def __init__(self, boot: Path = Path("/boot"), proc_cmdline: Path = Path("/proc/cmdline"),
                 state: Path = STATE, status: Path = STATUS, go: Path = GO,
                 device: Callable[[str], Path] = lambda slot: Path(f"/dev/mmcblk0{slot}"),
                 remount: Callable[[str], None] | None = None,
                 rollback_status: Path = RUN / "rollback-status") -> None:
        self.boot, self.proc_cmdline, self.state = boot, proc_cmdline, state
        self.rollback_status = rollback_status
        self.status, self.go, self.device = status, go, device
        self.remount = remount or (lambda mode: subprocess.run(["mount", "-o", f"remount,{mode}", str(boot)],
                                                               check=True))


def _sha256_file(path: Path, limit: int | None = None) -> str:
    h, left = hashlib.sha256(), limit
    with open(path, "rb") as f:
        while left is None or left > 0:
            chunk = f.read(1 << 20 if left is None else min(1 << 20, left))
            if not chunk:
                break
            h.update(chunk)
            if left is not None:
                left -= len(chunk)
    return h.hexdigest()


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass


def booted_slot(p: Paths) -> str:
    m = re.search(r"root=/dev/mmcblk0(p[23])\b", p.proc_cmdline.read_text())
    if not m:
        raise ValueError("not booted from root slot p2 or p3")
    return m.group(1)


def _set_root(p: Paths, old: str, new: str) -> None:
    """The one write that matters: cmdline.txt, replaced atomically."""
    cmdline = p.boot / "cmdline.txt"
    text = cmdline.read_text()
    if f"root=/dev/mmcblk0{old}" not in text:
        raise ValueError("cmdline.txt doesn't say what it boots")
    p.remount("rw")
    try:
        tmp = p.boot / "cmdline.new"
        tmp.write_text(text.replace(f"root=/dev/mmcblk0{old}", f"root=/dev/mmcblk0{new}"))
        with open(tmp, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp, cmdline)
        os.sync()
    finally:
        p.remount("ro")


def install(req: dict, p: Paths = Paths(), status=None) -> str:
    """Write the release into the spare slot and switch to it. Returns the slot."""
    def say(state, **kw):
        _write_json(p.status, {"state": state, "version": req["version"], **kw})
        if status:
            status(state, kw)
    kernel = p.boot / "Image"
    if kernel.is_file() and _sha256_file(kernel) != req["kernel_sha256"]:
        raise ValueError("this update changes the kernel: it needs the card in a PC (scripts/flash.sh)")
    cur = booted_slot(p)
    new = "p3" if cur == "p2" else "p2"
    size, want = int(req["rootfs"]["size"]), req["rootfs"]["sha256"]
    if not 0 < size <= SLOT_BYTES:
        raise ValueError("the image doesn't fit a root slot")
    dev = p.device(new)
    bundle = req.get("bundle")
    if bundle and Path(bundle) != p.state / BUNDLE:     # (only the one the station keeps)
        raise ValueError("that isn't where an update file is kept")
    doing = "writing" if bundle else "downloading"
    say(doing, progress=0.0)
    got, h = 0, hashlib.sha256()
    with open(dev, "r+b" if dev.exists() else "wb") as out:
        def write(chunk: bytes) -> None:
            h.update(chunk)
            out.write(chunk)
        if bundle:
            got = _from_bundle(Path(bundle), req["rootfs"]["file"], size, write,
                               lambda n: say(doing, progress=round(n / size, 3)))
        else:
            got = download(req["rootfs"]["url"], size, write,
                           lambda n: say(doing, progress=round(n / size, 3)))
        out.flush()
        os.fsync(out.fileno())
    if got != size or h.hexdigest() != want:
        raise ValueError(("the update file" if bundle else "the download") +
                         " doesn't match the release's checksum; nothing was changed")
    say("verifying")
    if _sha256_file(dev, size) != want:                 # what's actually on the card
        raise ValueError("the written image doesn't read back right; nothing was changed")
    cfg = req.get("config_txt")
    if cfg and _sha256_file(p.boot / "config.txt") != cfg["sha256"]:
        if bundle:
            with tarfile.open(bundle, "r:") as t:
                data = t.extractfile(cfg["file"]).read(1 << 20)
        else:
            with _get(cfg["url"]) as r:
                data = r.read()
        if hashlib.sha256(data).hexdigest() != cfg["sha256"]:
            raise ValueError("config.txt doesn't match the release's checksum; nothing was changed")
        have = (p.boot / "config.txt").read_text(errors="replace")
        board = soundboard.board_of(have)
        if board != soundboard.STANDARD:
            data = soundboard.for_board(data.decode(), board).encode()
        if data != have.encode():
            p.remount("rw")
            try:
                tmp = p.boot / "config.new"
                tmp.write_bytes(data)
                os.replace(tmp, p.boot / "config.txt")
                os.sync()
            finally:
                p.remount("ro")
    _write_json(p.state / "pending.json", {"from": cur, "to": new, "version": req["version"],
                                           "previous": req.get("current", "unknown"), "at": time.time()})
    _set_root(p, cur, new)
    say("ready", slot=new)
    return new


def watchdog(p: Paths = Paths(), confirm_s: float = CONFIRM_S, reboot=lambda: subprocess.run(["reboot"])) -> str:
    """At boot (root): if an update is pending, wait for the station to confirm
    it; if it doesn't in time, go back to the previous slot. Returns what it did."""
    pending_file = p.state / "pending.json"
    try:
        pending = json.loads(pending_file.read_text())
    except (OSError, ValueError):
        return "nothing pending"
    if booted_slot(p) != pending["to"]:              # it never booted the new one
        _write_json(p.state / "result.json", {"ok": False, "version": pending["version"],
                                              "reason": "the new version didn't start"})
        pending_file.unlink(missing_ok=True)
        return "not booted: gave up"
    end = time.monotonic() + confirm_s
    while time.monotonic() < end:
        if not pending_file.exists():
            return "confirmed"
        time.sleep(2)
    _set_root(p, pending["to"], pending["from"])
    _write_json(p.state / "result.json", {"ok": False, "version": pending["version"],
                                          "reason": "the new version didn't come on air"})
    pending_file.unlink(missing_ok=True)
    log.warning("update not confirmed: back to %s", pending["from"])
    reboot()
    return "rolled back"


SQUASHFS_MAGIC = b"hsqs"


def rollback(p: Paths = Paths(), reboot=lambda: subprocess.run(["reboot"])) -> str:
    """(root; the service menu's "go back to the previous version") Boot the
    other root slot, if it holds a system, and reboot. Writes ROLLBACK_STATUS."""
    cur = booted_slot(p)
    other = "p3" if cur == "p2" else "p2"
    try:
        with open(p.device(other), "rb") as f:
            ok = f.read(4) == SQUASHFS_MAGIC
    except OSError:
        ok = False
    if not ok:
        _write_json(p.rollback_status, {"ok": False, "reason": "no previous version"})
        return "nothing to go back to"
    (p.state / "pending.json").unlink(missing_ok=True)     # (not an update to confirm)
    _write_json(p.state / "result.json", {"ok": True, "rolled_back": True})
    _set_root(p, cur, other)
    _write_json(p.rollback_status, {"ok": True, "slot": other})
    log.warning("going back to the previous version in %s", other)
    reboot()
    return f"back to {other}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Install an update (root), or watch a new one boot.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("install")        # reads REQUEST
    sub.add_parser("watchdog")
    sub.add_parser("rollback")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.cmd == "watchdog":
        print(watchdog())
        return 0
    if args.cmd == "rollback":
        print(rollback())
        return 0
    req = {}
    try:
        req = json.loads(REQUEST.read_text())
        REQUEST.unlink(missing_ok=True)
        try:
            slot = install(req)
        finally:
            if req.get("bundle"):                    # (it's in the slot now, or no good)
                (STATE / BUNDLE).unlink(missing_ok=True)
        end = time.monotonic() + 30                  # let the station say it's restarting
        while not GO.exists() and time.monotonic() < end:
            time.sleep(0.5)
        GO.unlink(missing_ok=True)
        print(f"installed {req['version']} into {slot}; rebooting", flush=True)
        subprocess.run(["reboot"])
        return 0
    except Exception as e:
        _write_json(STATUS, {"state": "error", "message": str(e)})
        print(f"update failed: {e}", flush=True)
        return 1


# --- the station's side --------------------------------------------------------------

class Updates:
    """Check / install from the page; confirm and announce after the reboot.
    say(text) speaks on the radio (in the background)."""

    def __init__(self, source: str = DEFAULT_SOURCE, say: Callable[[str], None] = lambda t: None,
                 state: Path = STATE, run: Path = RUN, version_file: Path = VERSION_FILE,
                 restart_delay_s: float = 9) -> None:
        self.source, self.say = source, say
        # A paused radio stays paused through its update: no spoken progress, and back up quiet
        # (main runs the show unheard till the update confirms). paused() is set by main.
        self.paused: Callable[[], bool] = lambda: False
        self.quiet = False                        # this update (or this start-up after one) is a quiet one
        self.restart_delay_s = restart_delay_s    # time to say "restarting" before it does
        self.state, self.version_file = state, version_file
        self.request, self.status_file, self.go = run / "update-request", run / "update-status", run / "update-reboot"
        self._lock = threading.Lock()
        self._job = {"state": "idle"}
        self.available: dict | None = None
        try:                    # made by the station (radio), so it can confirm updates
            self.state.mkdir(parents=True, exist_ok=True)
            (self.state / BUNDLE).unlink(missing_ok=True)     # (a file sent and never installed)
            (self.state / (BUNDLE + ".part")).unlink(missing_ok=True)
        except OSError:
            pass

    @property
    def version(self) -> str:
        return this_version(self.version_file)

    def status(self) -> dict:
        with self._lock:
            job = dict(self._job)
        if job["state"] in BUSY:
            try:
                job.update(json.loads(self.status_file.read_text()))
            except (OSError, ValueError):
                pass
        return {"version": self.version, "job": job,
                "available": None if self.available is None else
                {"version": self.available["version"], "notes": self.available.get("notes", ""),
                 **({"from_file": True} if self.available.get("bundle") else {})}}

    def check(self) -> dict:
        m = fetch_manifest(self.source)
        with self._lock:
            self.available = m if newer(m["version"], self.version) else None
            self._job = {"state": "checked"}
        return self.status()

    def take_file(self, size: int, read: Callable[[int], bytes]) -> dict:
        """An update sent from the page as a file (size bytes, from read(n)):
        keep it, and offer it as the update to install. Any version will do --
        it's also the way to put an older one back."""
        with self._lock:
            if self._job["state"] in BUSY or self._job["state"] == "receiving":
                raise ValueError("an update is already under way")
            was, self._job = self._job, {"state": "receiving"}
        path, part = self.state / BUNDLE, self.state / (BUNDLE + ".part")
        try:
            if not 0 < size <= SLOT_BYTES + (1 << 20):
                raise ValueError("that isn't a Sleep Radio update file")
            path.unlink(missing_ok=True)
            if shutil.disk_usage(self.state).free < size + BUNDLE_SPARE:
                raise ValueError("there isn't room on the radio to take the update file")
            got = 0
            with open(part, "wb") as out:
                while got < size:
                    chunk = read(min(1 << 20, size - got))
                    if not chunk:
                        raise ValueError("the update file didn't all arrive: send it again")
                    out.write(chunk)
                    got += len(chunk)
                out.flush()
                os.fsync(out.fileno())
            m = read_bundle(part)
            os.replace(part, path)
        except BaseException:
            part.unlink(missing_ok=True)
            with self._lock:
                self._job = was
            raise
        m["bundle"] = str(path)
        with self._lock:
            self.available = m
            self._job = {"state": "checked"}
        log.info("an update file was sent: version %s", m["version"])
        return self.status()

    def install(self) -> dict:
        if self.available is None:
            raise ValueError("check for an update first")
        with self._lock:
            if self._job["state"] in BUSY:
                raise ValueError("an update is already under way")
            self._job = {"state": "requested"}
        m = self.available
        self.status_file.unlink(missing_ok=True)
        self.quiet = bool(self.paused())
        try:
            if self.quiet:                        # (one tiny file, only when an update is installed)
                (self.state / STAY_PAUSED).touch()
            else:
                (self.state / STAY_PAUSED).unlink(missing_ok=True)
        except OSError:
            pass
        _write_json(self.request, {"version": m["version"], "rootfs": m["rootfs"], "current": self.version,
                                   "kernel_sha256": m["kernel_sha256"], "config_txt": m.get("config_txt"),
                                   **({"bundle": m["bundle"]} if m.get("bundle") else {})})
        if m.get("bundle"):
            self._say(f"Installing an update: version {m['version']}. The music carries on meanwhile.")
        else:
            self._say(f"Downloading an update: version {m['version']}. "
                      "The music carries on while it downloads.")
        threading.Thread(target=self._follow, name="update", daemon=True).start()
        return self.status()

    def _follow(self) -> None:
        """Watch the root helper; speak at the end."""
        end = time.monotonic() + 1800
        while time.monotonic() < end:
            try:
                st = json.loads(self.status_file.read_text())
            except (OSError, ValueError):
                st = {}
            if st.get("state") == "ready":
                with self._lock:
                    self._job = {"state": "ready"}
                self._say(f"The update is ready. The radio is restarting now, and will be back in about a minute.")
                time.sleep(self.restart_delay_s if not self.quiet else 1)
                self.go.touch()
                return
            if st.get("state") == "error":
                with self._lock:
                    self._job = {"state": "error", "message": st.get("message", "the update failed")}
                    if (self.available or {}).get("bundle"):     # (the helper has thrown the file away)
                        self.available = None
                (self.state / STAY_PAUSED).unlink(missing_ok=True)     # (no restart: nothing to stay quiet through)
                self._say("The update didn't work, so nothing has changed.")
                return
            time.sleep(1)
        with self._lock:
            self._job = {"state": "error", "message": "the update helper didn't answer"}
        (self.state / STAY_PAUSED).unlink(missing_ok=True)

    def on_air(self) -> None:
        """Once music is playing after a start-up: confirm a pending update,
        and say how the last one went (once)."""
        pending = self.state / "pending.json"
        if pending.exists():
            try:
                version = json.loads(pending.read_text())["version"]
            except (OSError, ValueError, KeyError):
                version = self.version
            _write_json(self.state / "result.json", {"ok": True, "version": version})
            pending.unlink(missing_ok=True)
            log.info("update to %s confirmed", version)
        result = self.state / "result.json"
        try:
            r = json.loads(result.read_text())
        except (OSError, ValueError):
            return
        result.unlink(missing_ok=True)
        if r.get("rolled_back"):
            self._say(f"The radio has gone back to its previous version, {self.version}.")
        elif r.get("ok"):
            self._say(f"The radio has been updated to version {r.get('version', self.version)}.")
        else:
            self._say(f"The last update didn't work, so the radio went back to the version it had before.")

    def _say(self, text: str) -> None:
        """Say it on the radio -- unless the update began on a paused radio (then only logged)."""
        if self.quiet:
            log.info("not said (the radio was paused for the update): %s", text)
            return
        self.say(text)

    def quiet_start(self) -> bool:
        """At start-up: was the radio paused when the update it's restarting from was installed?
        (Read once, then forgotten: a later power cut plays as a radio does.)"""
        flag = self.state / STAY_PAUSED
        try:
            self.quiet = flag.exists()
            flag.unlink(missing_ok=True)
        except OSError:
            self.quiet = False
        return self.quiet


if __name__ == "__main__":
    sys.exit(main())
