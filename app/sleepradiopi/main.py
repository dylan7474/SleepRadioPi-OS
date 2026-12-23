"""Entry point: run the Broadcast Radio station and its listen-in web page.

    python -m sleepradiopi.main [--config PATH] [--port N]

Settings come from ~/.config/sleepradiopi/config.json (created with the
defaults on first run). Open http://<pi>.local/ to listen.
"""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
from dataclasses import asdict
from pathlib import Path

from sleepradiopi.audio import pcm
from sleepradiopi.audio.ampmute import AmpMute
from sleepradiopi.audio.eq import Equalizer
from sleepradiopi.audio.speaker import SpeakerControl, SpeakerOutput, TeeOutput
from sleepradiopi.broadcast.station import Station
from sleepradiopi.config import atomic
from sleepradiopi.config.settings import DEFAULT_PATH, load, read_config, save, save_setting
from sleepradiopi import restart as restart_mod
from sleepradiopi import startup_sound
from sleepradiopi import wifi
from sleepradiopi.updater import Updates
from sleepradiopi.voices import STANDARD_NAME, VoiceJobs
from sleepradiopi.io.announce import Announcer, beep
from sleepradiopi.audio.eq import validate_by_type, validate_slots
from sleepradiopi.io.knob import Chord, Knob, Twist
from sleepradiopi.io import service as service_mod
from sleepradiopi.io import presets as presets_mod
from sleepradiopi.playback import radio as radio_mod
from sleepradiopi.media import MediaLibrary
from sleepradiopi.tts import plain as plain_voice
from sleepradiopi.tts.worker import TtsWorker
from sleepradiopi.web.server import serve
from sleepradiopi.web.stream import Mp3Output

REPO = Path(__file__).resolve().parent.parent
MEDIA = Path.home() / "media"
# The 70s DJ hooks ship with the app, as in SleepRadio (a copy of its
# app/src/main/assets/dj_hooks_70s.txt); hooks_file in the settings overrides.
BUNDLED_HOOKS = Path(__file__).resolve().parent / "data" / "dj_hooks_70s.txt"


def retire_artist_radio(station: Station, config_file: Path | None, presets, settings) -> bool:
    """Artist radio is retired (2026-10-01): whatever was saved as one -- the radio
    left on it, a button, a programme block -- becomes that artist's one-artist
    theme (Station.theme_for_artist: "The Beatles" -> theme "Beatles", still
    announced "Beatles Radio"). Saved. True if anything changed."""
    before = len(station.profiles)
    changed = False
    if settings.broadcast_artist:
        if not settings.broadcast_profile:
            station.set_profile(station.theme_for_artist(settings.broadcast_artist))
        if config_file is not None:
            save_setting(config_file, "broadcast_artist", None)
            save_setting(config_file, "broadcast_profile", station.profile)
        changed = True
    if presets is not None and presets.artists_to_themes(station.theme_for_artist):
        changed = True
    sched = getattr(station, "scheduler", None)
    if sched is not None and sched.artists_to_themes(station.theme_for_artist):
        if config_file is not None:
            save_setting(config_file, "programmes", sched.programmes)
        changed = True
    if len(station.profiles) != before and config_file is not None:
        save_setting(config_file, "profiles", station.profiles)
    if changed:
        logging.getLogger(__name__).info("artist radio retired: now %s", [p["name"] for p in station.profiles])
    return changed


def ensure_default_theme(station: Station, config_file: Path | None, media=None, presets=None) -> bool:
    """There's always a theme called Default (all my music unless given artists; its
    jingles are the start-up and fill-in ones when the theme playing has none). The
    "Sleep Radio" theme of all my music made before it becomes Default, taking its
    jingles folder, buttons and programmes along; otherwise Default is made, first.
    Messages with no theme become Default's. True if anything changed (saved)."""
    from sleepradiopi.broadcast.profiles import DEFAULT
    from sleepradiopi.config import brand
    from sleepradiopi.media import MediaError
    changed = False
    if not any(p["name"].lower() == DEFAULT.lower() for p in station.profiles):
        old = next((p for p in station.profiles if p.get("all") and p["name"].lower() == brand.name.lower()), None)
        if old is not None:
            name = old["name"]
            station._rename(old, DEFAULT)
            root = Path(station.jingles_dir)
            if media is not None and (root / name).is_dir() and not (root / DEFAULT).exists():
                try:
                    media.rename("jingles", name, DEFAULT)
                except MediaError as e:
                    logging.warning("Default's jingles folder: %s", e)
                finally:
                    media.done()
            if presets is not None:
                presets.rename_theme(name, DEFAULT)
            sched = getattr(station, "scheduler", None)
            if sched is not None and sched.rename_theme(name, DEFAULT) and config_file is not None:
                save_setting(config_file, "programmes", sched.programmes)
            logging.info("themes: %s is Default now", name)
        else:
            station.set_profiles([{"name": DEFAULT, "artists": [], "all": True}] + station.profiles)
            logging.info("themes: Default made")
        changed = True
    if any(not m.get("station") for m in station.messages.cfg["list"]):
        cfg = station.messages.cfg
        station.messages.set({**cfg, "list": [m if m.get("station") else {**m, "station": DEFAULT} for m in cfg["list"]]})
        if config_file is not None:
            save_setting(config_file, "messages", station.messages.cfg)
        changed = True
    if not station.artist and not station.profile:
        station.set_profile(DEFAULT)
        changed = True
    if changed and config_file is not None:
        save_setting(config_file, "profiles", station.profiles)
        save_setting(config_file, "broadcast_profile", station.profile)
    return changed


def jingle_folders(media, station: Station) -> None:
    """Each theme's jingles folder, Jingles/<theme>, made if it's missing; the old
    Power-on folder's jingles, and loose ones at the top, go into Default's (its
    jingles are the start-up ones)."""
    from sleepradiopi.broadcast.library import AUDIO_EXTENSIONS
    from sleepradiopi.broadcast.profiles import DEFAULT
    from sleepradiopi.media import MediaError
    root = Path(station.jingles_dir)
    missing = [p["name"] for p in station.profiles if not (root / p["name"]).is_dir()]
    audio = lambda d: sorted(f.name for f in d.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS) if d.is_dir() else []
    loose, old = audio(root), root / "Power-on"
    if not missing and not loose and not old.is_dir():
        return
    try:
        for name in missing:
            media.mkdir("jingles", "", name)
        if (loose or old.is_dir()) and not (root / DEFAULT).is_dir():
            media.mkdir("jingles", "", DEFAULT)
        for name in loose:
            media.move("jingles", name, "jingles", DEFAULT)
        for name in audio(old):
            media.move("jingles", "Power-on/" + name, "jingles", DEFAULT)
        if old.is_dir():
            media.delete("jingles", "Power-on")
        logging.info("jingles: folders made for %s; %d moved into %s", missing or "none", len(loose), DEFAULT)
    except MediaError as e:
        logging.warning("jingles folders: %s", e)
    finally:
        media.done()                      # (read-only again; a move rescans the jingles)


def _make_warming_up(station: Station, ready) -> None:
    """Make the start-up sound's spoken line in the DJ's voice, once (per voice),
    after the show is under way. startup_sound.py plays it at the next start."""
    path = startup_sound.speech_file(Path.home(), station.dj_voice)
    if path.is_file():
        return
    while not ready():
        time.sleep(5)
    try:
        audio = station.render_speech(startup_sound.warming_up())
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(audio.astype("<i2").tobytes())
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        logging.info("start-up line made in the %s voice (%.1f s)", station.dj_voice, len(audio) / pcm.SAMPLE_RATE)
    except Exception:
        logging.exception("couldn't make the start-up line")


def _hotspot() -> dict | None:
    """The radio's own network's details, while it's a hotspot."""
    st = wifi.status()
    return st.get("hotspot") if st.get("mode") == "hotspot" else None


def _play_if_day(control, home: Path, wait_s: float = 300.0) -> None:
    """Kept quiet because it seemed to be night, by a clock that had stopped with the power (no RTC): once the real
    time is known and it's day after all, it plays, as it would have -- unless it's been played since."""
    if restart_mod.clock_known():
        return
    end = time.monotonic() + wait_s
    while not restart_mod.clock_known():
        if time.monotonic() > end:
            return
        time.sleep(1)
    if control.paused and not restart_mod.is_night(home):
        logging.info("it's day after all: playing")
        control.play()


def _wifi_event(announcer, was: dict | None, st: dict) -> None:
    """Say what the Wi-Fi is doing while it's being set up: a tune at once, then
    the words in the plain voice (instant, and there before the DJ's is).
    Becoming a hotspot (no network set up,
    or asked for -- a visit to a radio that works without Wi-Fi) says how to join it, once each time -- in a new place you'd
    otherwise never know; a join asked for from the hotspot says it's joining,
    then that it's on (and its new address) or that it couldn't; the Wi-Fi turned
    off from the page says so, and how to get back in. Everything
    else -- a drop in the night, the regular retries -- stays silent."""
    from sleepradiopi.io import announce
    mode = st.get("mode")
    if mode == (was or {}).get("mode"):
        return
    if mode == "offline":
        if st.get("asked") and was is not None:   # (chosen just now; not the visit ending, or a start-up)
            announcer.say([announce.TRIAL if st.get("trial_until") else announce.OFFLINE], announce.cue("joining"),
                          wait=20, plain=True)
    elif mode == "hotspot":
        if st.get("again"):
            return
        if st.get("failed"):
            announcer.say([announce.failed_text(st["hotspot"], st["failed"])], announce.cue("failed"),
                          wait=20, plain=True)
        else:
            announcer.say([announce.visit_text(st["hotspot"]) if st.get("visit") else announcer.text],
                          announce.cue("setup"), wait=20, plain=True)
    elif st.get("setup") and was is not None:     # (seen happening, not found so at start-up)
        if mode == "connecting":
            announcer.say([announce.JOINING], announce.cue("joining"), wait=20, plain=True)
        elif mode == "station":
            announcer.say([announce.joined_text(st.get("ssid")), announcer.text], announce.cue("joined"),
                          wait=20, plain=True)


def _wifi_back_on() -> None:
    """The way in to a radio whose page can't be reached -- the knob held and twisted (any
    radio: one without Wi-Fi, or one moved away from its network), or the service
    menu's 2 on a radio without Wi-Fi: the Wi-Fi back on for good (nothing
    forgotten; the page turns it off again), and the radio's own network to
    join, saying how (_wifi_event). With nobody on it, it goes back to a saved
    network in range by itself (wifi.RETRY_S)."""
    logging.info("turning the Wi-Fi back on, with the radio's own network")
    try:
        if wifi.load()["offline"]:
            wifi.set_offline(False)
    except (OSError, ValueError, KeyError):
        logging.exception("wifi: couldn't turn 'without Wi-Fi' off")
    try:
        wifi.ask("hotspot")
    except OSError:
        logging.warning("no Wi-Fi manager to ask")


TWIST_AGAIN_S = 60.0   # a second twist this soon after the address: the radio's own network


def _alerts_found() -> list:
    """What's worth an alert now (conditions.alerts_now(), from the feeds as they stand)."""
    from sleepradiopi.playback import aircraft, conditions, lightning, qrzlog, quakes, ukwarnings
    return conditions.alerts_now(conditions.sun.status(), conditions.forecast.status(), conditions.aurora.status(), quakes.quakes.status(),
                                 ukwarnings.warnings.status(), qrzlog.logbook.status(), lightning.watch.status(), aircraft.aircraft.status())


def _alert_voice(station) -> str:
    from sleepradiopi.tts import flite as _flite
    return station.config.ebook_voice if _flite.is_flite(station.config.ebook_voice) else _flite.DEFAULT_VOICE


def _speak_flite(station, words: str):
    """The words in Flite's voice, levelled like the DJ's, as int16 stereo (None: no Flite on this radio)."""
    from sleepradiopi.audio import pcm as _pcm
    from sleepradiopi.tts import flite as _flite
    if not _flite.available():
        return None
    voice = _alert_voice(station)
    samples, rate = _flite.FliteTts().synth(voice, words, _flite.stretch(voice, "normal"))
    return _pcm.speech_pcm(samples, rate, station.announcer_volume)


def _say_alert(station, control, words: str, label: str) -> None:
    """An alert (playback/notify.py): its words in Flite's voice, over the show or on its own while paused."""
    from sleepradiopi.io.announce import Clip as _AlertClip
    audio = _speak_flite(station, words)
    if audio is None:
        logging.getLogger(__name__).info("notify: no Flite to say %r", words[:60])
        return
    control.play_clip(_AlertClip(audio, "alert", label))
    logging.getLogger(__name__).info("notify: said %r", words[:80])


def _say_busy(station, control, words: str) -> None:
    """A station chosen on the radio itself can't start yet (its receiver is busy): why, on the speaker, in Flite's
    voice (quick on a Zero), or the plain one without it. In the background: the show thread goes on."""
    def run():
        try:
            audio = _speak_flite(station, words)
            if audio is None:
                _say_plainly(control, words)
            elif not control.paused:
                from sleepradiopi.io.announce import Clip
                control.play_clip(Clip(audio, "notice", "Notice"))
        except Exception:
            logging.exception("couldn't say why the station is waiting")
    if control.paused:
        return
    logging.info("say: %s", words)
    threading.Thread(target=run, name="say-busy", daemon=True).start()


def _lightning_bell(station, control) -> None:
    """Lightning near (playback/lightning.py): the bell, then how near the storm is in Flite's voice, on the speaker --
    over the show, or on its own while paused -- as the notification mode allows (muted | armed while playing |
    armed while playing or paused), and never in the quiet hours (the news's: the radio's do-not-disturb)."""
    from datetime import datetime as _when
    import numpy as _np
    from sleepradiopi.audio import pcm as _pcm
    from sleepradiopi.broadcast.news import QuietHours as _Quiet
    from sleepradiopi.io.announce import Clip as _BellClip
    from sleepradiopi.playback import lightning as _lightning
    cfg = station.config
    if _lightning.WHEN == "off" or (_lightning.WHEN == "active" and control.paused):
        logging.getLogger(__name__).info("lightning: the bell not rung (%s)", "muted" if _lightning.WHEN == "off" else "the radio's paused")
        return
    if cfg.news_quiet_hours and _when.now().time() in _Quiet.of_minutes(cfg.news_quiet_start_min, cfg.news_quiet_end_min):
        logging.getLogger(__name__).info("lightning: the bell not rung (the quiet hours)")
        return
    audio = _lightning.bell()
    try:
        near = _lightning.near_words(_lightning.watch.status())
        spoken = _speak_flite(station, near) if near else None
        if spoken is not None:
            audio = _np.concatenate([audio, _pcm.silence(0.4), spoken])
    except Exception:                                # (the bell alone: the words are a extra)
        logging.getLogger(__name__).exception("lightning: the words not made")
    control.play_clip(_BellClip(audio, "bell", "Lightning"))
    logging.getLogger(__name__).info("lightning: the bell rung")


def _knob_twist(announcer, said: list) -> None:
    """The knob held and twisted right, left, right: the way in. On a network,
    the radio's address (and that twisting again makes its own network -- for
    a network whose radios can't be reached, like some care homes'); its own
    network already, how to join it; otherwise (without Wi-Fi, or none to be
    on), the Wi-Fi back on and its own network. said: [when the address was
    last said]."""
    from sleepradiopi.io import announce
    mode = wifi.status().get("mode")
    if mode == "hotspot":
        if announcer is not None:
            announcer.speak()
        return
    again = time.monotonic() - said[0] < TWIST_AGAIN_S
    if mode in ("station", "unknown") and announce.addresses() and not again:
        said[0] = time.monotonic()
        if announcer is not None:
            announcer.say([announcer.text, announce.TWIST_AGAIN], announce.beep(), "Address")
        return
    said[0] = -1e9
    _knob_wifi_on(announcer)


def _knob_wifi_on(announcer) -> None:
    """The knob twisted with no network to be on (or twice): say so at once (the radio's own network takes
    some seconds to come up, and then says how to join), then turn it on."""
    from sleepradiopi.io import announce
    if announcer is not None:
        announcer.say([announce.WIFI_ON_NOW], announce.cue("held"), plain=True)
    _wifi_back_on()


WIFI_GONE_SAY_S = 15.0   # a blip shorter than this isn't worth words


class WifiWords:
    """By day, on a radio that's playing: the Wi-Fi gone for a while, and back again, are said. Never at night (a
    router restarting at 3 am wakes nobody), nor on a paused radio. "Back" only follows a "gone" that was said."""

    def __init__(self, announcer, wanted, clock=time.monotonic) -> None:
        self.announcer, self.wanted, self.clock = announcer, wanted, clock
        self.gone_at: float | None = None
        self.said = False

    def step(self, st: dict) -> None:
        from sleepradiopi.io import announce
        if st.get("reconnecting") and not st.get("setup"):
            if self.gone_at is None:
                self.gone_at = self.clock()
            if not self.said and self.clock() - self.gone_at >= WIFI_GONE_SAY_S and self.wanted():
                self.said = self.announcer.say([announce.WIFI_GONE], announce.cue("failed"), plain=True)
            return
        if self.said and st.get("mode") == "station" and self.wanted():
            self.announcer.say([announce.WIFI_BACK], announce.cue("joined"), wait=20, plain=True)
        self.gone_at, self.said = None, False


def _wifi_watch(announcer, words: WifiWords | None = None) -> None:
    was = None
    while True:
        st = wifi.status()
        try:
            _wifi_event(announcer, was, st)
            if words is not None:
                words.step(st)
        except Exception:
            logging.exception("wifi watch")
        was = st
        time.sleep(1)


def _say_now(station: Station, control, text: str) -> None:
    """Say something on the radio's speaker now (in the background), e.g. an
    update's progress: in the DJ's voice, or the plain one on a radio that has
    no DJ's voice yet. Needs a speaker; otherwise it's only logged."""
    logging.info("say: %s", text)
    if control is None:
        return
    if not station._has_voice:
        _say_plainly(control, text)
        return

    def run():
        from sleepradiopi.io.announce import Clip
        try:
            control.play_clip(Clip(station.render_speech(text), "notice", "Notice"))
        except Exception:
            logging.exception("couldn't say it")
    threading.Thread(target=run, name="say", daemon=True).start()


def _say_plainly(control, text: str, label: str = "Notice") -> float:
    """Say it now in the plain voice (tts/plain.py: instant, and in the image),
    for what can't wait for the DJ's. Returns how long it takes to say, in
    seconds (0 if there's no plain voice here, or no speaker)."""
    from sleepradiopi.io.announce import Clip
    audio = plain_voice.render(text) if control is not None else None
    if audio is None:
        return 0.0
    control.play_clip(Clip(audio, "notice", label))
    return len(audio) / pcm.SAMPLE_RATE


NO_VOICE_YET = "I have no voice of my own yet. I'm downloading one now. It takes a few minutes."
VOICE_READY = "My voice is ready. I'm restarting to use it."


def _lock_in_memory() -> None:
    """Keep the station's code and data (as they are now) in RAM. When the
    voice reloads it reads its ~60 MB model, which pushed parts of the station
    out of memory; reading them back in stalled it long enough for the speaker
    to run dry (a blip in the music). Only what's mapped now is locked, so
    later allocations can still go to the compressed swap. Needs the memlock
    limit raised (the appliance's sleepradiopi-station does); else a no-op."""
    import ctypes
    import ctypes.util
    MCL_CURRENT, MCL_ONFAULT = 1, 4       # (ONFAULT: only pages already in RAM -- the ~100 MB
    try:                                  #  in use, not the ~240 MB of address space reserved)
        libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
        if libc.mlockall(MCL_CURRENT | MCL_ONFAULT) != 0:
            logging.info("memory not locked (errno %d): fine on a desktop", ctypes.get_errno())
            return
        logging.info("station memory locked in RAM (%s)", next((line.split(":")[1].strip()
                     for line in open("/proc/self/status") if line.startswith("VmLck")), "?"))
    except (OSError, AttributeError):
        pass


def _quiet_on_stop(amp) -> None:
    """Asked to stop (SIGTERM: a restart, or init stopping everything): the amp muted first, while its sound card
    still runs -- the silent order -- then out at once. Dying with the amp on is a click as its clock stops."""
    import signal

    def stop(signum, frame) -> None:
        try:
            if amp is not None:
                amp.mute()
                time.sleep(0.1)
        finally:
            try:                                 # (its helpers too -- the voice worker: else one left behind
                import multiprocessing           #  keeps its 150 MB while the station starts again)
                for child in multiprocessing.active_children():
                    child.terminate()
            except Exception:
                pass
            logging.getLogger(__name__).info("asked to stop: the amp muted, going")
            logging.shutdown()
            os._exit(0)
    try:
        signal.signal(signal.SIGTERM, stop)
    except ValueError:                           # (not the main thread: a test)
        pass


def _own_hooks(station: Station, settings) -> None:
    """The DJ's own lines (dj_hooks_own), with the 70s ones as changed here (dj_hooks_changes)."""
    try:
        station.set_hook_changes(getattr(settings, "dj_hooks_changes", None) or {})
    except ValueError as e:
        logging.getLogger(__name__).warning("the changes to the DJ's 70s lines ignored: %s", e)
    try:
        station.set_own_hooks(settings.dj_hooks_own or [])
    except ValueError as e:
        logging.getLogger(__name__).warning("the DJ's own lines ignored: %s", e)


def _after_first_song(station: Station, updates: Updates, then=None) -> None:
    """Once music is playing after a start-up, confirm a pending update (so the
    boot watchdog doesn't roll it back) and say how it went; and lock the
    station in memory (everything it needs is loaded by then). then(): after it
    (a quiet start-up: the unheard listener leaves)."""
    waited = 0.0
    while not _can_confirm(station, waited):
        time.sleep(2)
        waited += 2
    _lock_in_memory()
    updates.on_air()
    if then is not None:
        then()


NOTHING_TO_PLAY_CONFIRM_S = 150           # (the boot watchdog gives the new version 300 s)


def _can_confirm(station: Station, waited: float) -> bool:
    """Music has played (a song, or an internet radio station), or there is none to play (an empty
    library, no station tuned; or the station tuned is waiting for a busy receiver) and the station has now been up a couple of minutes: with no music a
    radio could never confirm, and every update to it would be rolled back."""
    return station.music_started or ((station.nothing_to_play or station.radio_busy) and waited >= NOTHING_TO_PLAY_CONFIRM_S)


def _fetch_standard_voice(jobs: VoiceJobs, control=None, online=None) -> None:
    """A radio with no voice at all (e.g. a fresh card): get the standard one
    once it's online. Tries again every minute until it works. The first time
    it's online it says so (in the plain voice), or the radio would just play
    music for a few minutes with no word of why the DJ is missing."""
    logging.warning("no voice packs: downloading the standard voice when online")
    online = online or (lambda: wifi.status().get("mode") in ("station", "unknown"))
    said = False
    while True:
        if not said and online():
            said = True
            _say_plainly(control, NO_VOICE_YET)
        try:
            jobs.download_standard(wait=True)
        except ValueError:            # one is already going (e.g. started from the page)
            pass
        if jobs.status()["state"] == "done":
            return
        time.sleep(60)


def _voice_installed(station: Station, config_file: Path, control, name: str) -> None:
    """A new voice is there. If the radio had no working voice, use it (restart)."""
    from sleepradiopi.config.settings import save_setting
    from sleepradiopi.web.server import RESTART_ENV, _restart_soon
    if station.dj_voice and station.dj_voice in station.voices() and station.dj_voice != name:
        return                         # keep the voice in use; the page can switch
    save_setting(config_file, "broadcast_voice", name)
    logging.info("using the new voice %s", name)
    if os.environ.get(RESTART_ENV):
        time.sleep(_say_plainly(control, VOICE_READY) + 0.5)      # (said before it goes quiet to restart)
        _restart_soon(control)


def _speaker_stuck() -> None:
    """The sound card won't open (a stuck driver: only a restart clears it) --
    restart the radio, at most once an hour, so it never sits there silent
    with nobody to pull the plug."""
    from sleepradiopi.config import power
    flag = Path.home() / ".local" / "state" / "sleepradiopi" / "speaker-restart"
    try:
        if time.time() - flag.stat().st_mtime < 3600:
            logging.error("speaker stuck, but restarted for that within the hour: not again")
            return
    except OSError:
        pass
    try:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
    except OSError:
        pass
    logging.error("speaker stuck: restarting the radio")
    power.request_restart()


def _service_menu(station: Station, control, presets, config_file: Path, ready=lambda: True):
    """The service menu's voice and actions (io/service.py). While it's open the
    show is paused and the speaker plays only the menu (MenuSound): its words,
    and a soft tick while they're being made. The fixed lines are made once
    per voice (in the background, after the show starts) and kept on disk, so
    they play at once; only the status report is made fresh."""
    import hashlib
    import shutil
    import numpy as np
    from sleepradiopi.audio import pcm
    from sleepradiopi.broadcast.station import _tick
    from sleepradiopi.config import power, reset
    from sleepradiopi.io.announce import Clip, addresses, spoken_ip
    from sleepradiopi.updater import this_version
    from sleepradiopi.web.server import _restart_soon
    volume_file = Path.home() / ".local" / "state" / "sleepradiopi" / "speaker.json"
    cache = Path.home() / ".cache" / "sleepradiopi" / "service-menu"
    made: dict = {}                   # the status report (made fresh), in memory
    menu_ref: list = []               # (the menu, once made: which kind of status question it asks)
    making = threading.Lock()
    sound = service_mod.MenuSound(_tick(), pcm.SAMPLE_RATE, pcm.CHANNELS)
    held = [False]                    # the menu has the speaker
    was_playing = [False]
    said = [0]                        # the latest say(): an older one's words aren't played

    def is_status(text):
        return text.startswith("Status report.")

    def kept(text):
        name = f"{station.dj_voice}-{hashlib.sha1(text.encode()).hexdigest()[:16]}.raw"
        return cache / (f"status-{name}" if is_status(text) else name)

    def render(text):
        path = kept(text)
        try:
            return np.frombuffer(path.read_bytes(), dtype=np.int16).reshape(-1, pcm.CHANNELS)
        except (OSError, ValueError):
            pass
        with making:                  # one at a time, so a line being made ahead is used, not made twice
            if text in made:
                return made[text]
            audio = station.render_speech(text)
            if text in service_mod.FIXED or is_status(text):
                try:
                    cache.mkdir(parents=True, exist_ok=True)
                    if is_status(text):          # (only the latest status report is kept)
                        for old in cache.glob("status-*.raw"):
                            old.unlink(missing_ok=True)
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(audio.astype("<i2").tobytes())
                    os.replace(tmp, path)
                except OSError:
                    logging.exception("service menu: couldn't keep a line")
            else:
                made.clear()
                made[text] = audio
            return audio

    def quick(text):
        """The words for now: the DJ's if they're already made (kept, or just
        made ahead), else the plain voice at once -- on a radio with no DJ's
        voice, or one still making its lines -- and only then the DJ's, made
        while you wait."""
        try:
            return np.frombuffer(kept(text).read_bytes(), dtype=np.int16).reshape(-1, pcm.CHANNELS)
        except (OSError, ValueError):
            pass
        if text in made:
            return made[text]
        audio = plain_voice.render(text)
        if audio is None and station._has_voice:
            audio = render(text)
        if audio is None:
            raise RuntimeError("no voice to say it with")
        return audio

    can_speak = station._has_voice or plain_voice.available()

    def make_fixed_lines():
        """Once per voice: the fixed lines, made while the show plays. (The status report is NOT made ahead: it
        says the free space, which wobbles on a nearly full card, so it was being remade every 10 minutes --
        loading a 156 MB voice on a 512 MB radio, which ran it out of memory and cut the sound. It is made when
        asked for: quick() says it in the plain voice at once.)"""
        while not ready():
            time.sleep(10)
        for text in service_mod.FIXED:
            if not kept(text).is_file():
                try:
                    render(text)
                    time.sleep(5)     # (leave the voice free for the show between them)
                except Exception:
                    logging.exception("service menu: couldn't make a line")
                    return

    def say(text):
        logging.info("service menu: %s", text)
        if not held[0]:               # (not in the menu: over the show, as a notice)
            presets._clip(beep(), "Service menu")
            if can_speak:
                threading.Thread(target=lambda: control.play_clip(Clip(quick(text), "button", "Service menu")),
                                 name="service-say", daemon=True).start()
            return
        said[0] += 1
        me = said[0]
        sound.put(beep())
        if not can_speak:
            return
        sound.making += 1

        def run():
            try:
                audio = quick(text)
                if said[0] == me:
                    sound.add(np.concatenate([pcm.silence(0.2), audio]))
            except Exception:
                logging.exception("service menu: couldn't say it")
            finally:
                sound.making -= 1
        threading.Thread(target=run, name="service-say", daemon=True).start()

    def busy():
        return sound.talking

    def prepare(text):
        if station._has_voice:
            try:
                render(text)
            except Exception:
                logging.exception("service menu: couldn't make its words")

    def on_open():
        was_playing[0] = not control.paused
        control.pause()               # the show stops while the menu is open
        held[0] = True
        control.speaker.set_hold(sound)

    def on_close(resume):
        if not resume:
            return                    # (a restart: stay quiet until it happens)

        def run():
            time.sleep(0.3)
            end = time.monotonic() + 30
            while sound.talking and time.monotonic() < end:
                time.sleep(0.1)       # its last words ("Cancelled...")
            held[0] = False
            control.speaker.set_hold(None)
            if was_playing[0]:
                control.play()        # back to what was playing
        threading.Thread(target=run, name="service-close", daemon=True).start()

    def quiet_then_say(words):
        """Say the last words (the show is already paused) and return once
        they've been said -- before a restart."""
        logging.info("service menu: %s", words)
        control.save_now()
        say(words)
        time.sleep(0.3)
        end = time.monotonic() + 60
        while sound.talking and time.monotonic() < end:
            time.sleep(0.05)

    def restart(words):
        quiet_then_say(words)
        control.leave(playing=was_playing[0])
        if not power.request_restart():
            _restart_soon(control)    # (a desktop: at least restart the station)

    def offline():
        return wifi.load()["offline"]

    def forget_wifi():
        if offline():                 # (a radio set to work without Wi-Fi: back on, nothing forgotten)
            _wifi_back_on()
            return
        reset.forget_wifi(wifi.NETWORKS)
        try:
            wifi.ask("hotspot")
        except OSError:
            logging.warning("service menu: no Wi-Fi manager to ask")

    def status():
        try:
            free = shutil.disk_usage(station.music_dir).free / 1e9
        except OSError:
            free = None
        return service_mod.status_text(addresses(), wifi.status(), this_version(), free, len(station.tracks),
                                       spoken_ip)

    def rollback(words):
        quiet_then_say(words)
        st = power.rollback_status() if power.request_rollback() else None
        return bool(st and st.get("ok"))  # (not: the menu says so, and the show carries on)

    def factory_reset(words):
        quiet_then_say(words)
        reset.factory_reset(config_file, wifi.NETWORKS, volume_file)
        try:
            wifi.ask("hotspot")
        except OSError:
            pass
        os._exit(75)                  # the supervisor restarts the station with the settings as they came

    if station._has_voice:
        threading.Thread(target=make_fixed_lines, name="service-lines", daemon=True).start()
    menu = service_mod.ServiceMenu(say, {"restart": restart, "wifi": forget_wifi, "status": status,
                                         "rollback": rollback, "reset": factory_reset}, prepare=prepare, busy=busy,
                                   on_open=on_open, on_close=on_close, offline=offline)
    menu_ref.append(menu)
    return menu


def main() -> None:
    parser = argparse.ArgumentParser(description="Sleep Radio broadcast station")
    parser.add_argument("--config", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--port", type=int, help="override http_port from the config")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if not args.config.exists():
        save(args.config, load(args.config))
        logging.info("wrote default settings to %s", args.config)
    settings = load(args.config)
    from sleepradiopi.playback import room as room_mod
    room_mod.CALLSIGN = settings.callsign
    from sleepradiopi.audio import ft8 as ft8_mod
    ft8_mod.HOME = settings.locator                  # (how far an FT8 station is: audio/ft8.py)
    ft8_mod.reader.keep_in(Path.home() / ".local" / "state" / "sleepradiopi" / "heard.json")     # who's been heard, kept over a restart
    from sleepradiopi.audio import pictures as pictures_mod
    pictures_mod.reader.keep_in(Path.home() / ".local" / "state" / "sleepradiopi" / "pictures")  # ...and the pictures read off the air
    from sleepradiopi.audio import report as report_mod
    from sleepradiopi import updater as updater_mod
    report_mod.SOFTWARE = f"Sleep Radio {updater_mod.this_version()}"
    ft8_mod.reader.report = report_mod.reporter.heard        # (what's read is handed on; it's only sent if reporting is switched on)
    from sleepradiopi.audio import heard as heard_mod      # (...and the stations the other readers hear: PSK31, RTTY, Morse)
    heard_mod.store.report, heard_mod.store.may_report = report_mod.reporter.spot, ft8_mod.reader.reports
    if settings.report_heard:
        try:
            report_mod.reporter.switch(True)
        except ValueError as e:
            log.warning("report: not switched on (%s)", e)
    room_mod.LEVEL = settings.room_level
    from sleepradiopi.audio import compressor as compressor_mod
    compressor_mod.MODE = settings.stream_evenness if settings.stream_evenness in compressor_mod.MODES else "off"
    compressor_mod.AMP_PLUS = settings.stream_amp_plus is True
    from sleepradiopi.audio import denoise as denoise_mod
    try:
        denoise_mod.LEVEL = denoise_mod.clean_level(settings.noise_reduction)
    except ValueError:
        denoise_mod.LEVEL = "off"
    from sleepradiopi.playback import monitor as monitor_mod
    monitor_mod.DUCK = max(0, min(100, settings.monitor_music)) / 100.0
    try:
        monitor = monitor_mod.Monitor(settings.monitor_rooms)       # rooms heard over whatever's playing
    except ValueError as e:
        log.warning("monitor: the saved rooms can't be used (%s)", e)
        monitor = monitor_mod.Monitor()
    from sleepradiopi.config import brand
    brand.set_name(brand.name_for(asdict(settings)))   # "Sleep Radio", "Phonosphere", or station_name
    brand.apply_hostname(brand.hostname_for(asdict(settings)))   # ...and on the network: carisbrooke.local

    cfg = asdict(settings)
    cfg["music_folder"] = Path(settings.music_folder or MEDIA / "music").expanduser()
    cfg["jingles_folder"] = Path(settings.jingles_folder or MEDIA / "jingles").expanduser()
    # (next to the music by default: /media/audiobooks on the radio, whose config names /media/music)
    cfg["audiobooks_folder"] = Path(settings.audiobooks_folder or cfg["music_folder"].parent / "audiobooks").expanduser()
    # On demand: played only when asked for, never in the show (/media/ondemand on the radio)
    cfg["ondemand_folder"] = cfg["music_folder"].parent / "ondemand"
    # Ebooks (epub / text the voice reads aloud): /media/ebooks on the radio
    cfg["ebooks_folder"] = cfg["music_folder"].parent / "ebooks"
    for folder in (Path.home() / ".cache" / "sleepradiopi", Path.home() / ".local" / "state" / "sleepradiopi"):
        for name in atomic.sweep_tmp(folder):        # (what a write left when the radio died part-way through it)
            logging.getLogger(__name__).info("removed a leftover temp file: %s/%s", folder.name, name)
    cfg["book_cache"] = Path.home() / ".cache" / "sleepradiopi" / "books.json"
    cfg["book_positions"] = Path.home() / ".local" / "state" / "sleepradiopi" / "book-positions.json"
    cfg["podcast_cache"] = Path.home() / ".cache" / "sleepradiopi" / "podcasts"
    voices = Path(settings.voices_folder or REPO / "voices").expanduser()
    cfg["hooks_file"] = str(Path(settings.hooks_file).expanduser() if settings.hooks_file else BUNDLED_HOOKS)
    cfg["scan_cache"] = Path.home() / ".cache" / "sleepradiopi" / "scans.json"
    cfg["voices_dir"] = voices
    cfg["tag_cache"] = Path.home() / ".cache" / "sleepradiopi" / "tags.json"

    # One voice only: two don't fit a Pi Zero 2 W's RAM alongside the stream.
    tts = TtsWorker(voices, settings.broadcast_voice) if settings.broadcast_voice else None
    stream = Mp3Output(enabled=settings.web_stream or not settings.speaker_enabled)
    speaker = control = announcer = lamps = None
    home = Path.home()
    quiet_why = restart_mod.quiet(home)          # (read before anything here saves the speaker's state again)
    noise_waits = bool(quiet_why) and restart_mod.noise_stays_off(home)
    if quiet_why:
        logging.getLogger(__name__).info("coming back quiet after a restart nobody asked for: %s",
                                         "it was paused" if quiet_why == "paused" else "it's night")
    at_night = lambda: restart_mod.clock_known() and restart_mod.is_night(home)
    if settings.speaker_enabled:
        # (the start-up sound chimes, then ticks, until the speaker first opens: SpeakerOutput._open)
        amp = AmpMute() if settings.amp_mute_gpio else None
        speaker = SpeakerOutput(settings.speaker_device, mono=settings.speaker_mono, amp=amp, keep_awake=settings.amp_keep_awake,
                                eq=Equalizer(pcm.SAMPLE_RATE, pcm.CHANNELS, settings.speaker_eq,
                                             settings.speaker_highpass_hz))
        station = Station(cfg, tts, TeeOutput(speaker, stream))
        _own_hooks(station, settings)
        station.monitor = monitor
        speaker.on_stuck = _speaker_stuck
        control = SpeakerControl(
            speaker, station.listener_joined, station.listener_left,
            state_file=Path.home() / ".local" / "state" / "sleepradiopi" / "speaker.json",
            default_volume=settings.speaker_volume, config_file=args.config,
            # (its setting is kept: after a power cut at night, or turned down to zero, the noise isn't started by itself either)
            noise=(settings.noise_on and not noise_waits, settings.noise_kind, settings.noise_mix),
            knob_mode=settings.knob_mode, knob_step=settings.knob_step)
        try:
            control.eq_slots = validate_slots(settings.eq_slots)      # the buttons in EQ mode
        except ValueError as e:                                       # a hand-edited config: keep the defaults
            logging.getLogger(__name__).warning("eq_slots ignored: %s", e)
        try:
            control.eq_by_type = validate_by_type(settings.eq_by_type)     # the sound by what's playing
        except ValueError as e:
            logging.getLogger(__name__).warning("eq_by_type ignored: %s", e)
        control.eq_auto = bool(settings.eq_auto)
        station.on_audio_type = control.set_audio_type
        # A long press says the radio's address (for finding the web page away from home).
        # Made only once the show is playing music, so it never holds up the opening.
        on_air = lambda: bool(tts and tts.ready) and station.music_started
        announcer = Announcer(station.render_speech if station._has_voice else None, control.play_clip,
                              voice_ready=on_air, hotspot=_hotspot,
                              plain=plain_voice.render if plain_voice.available() else None)
        announcer.start()
        # The sides test's "Left speaker" / "Right speaker": the DJ's voice once it's loaded, the
        # plain one until then (a new build's wiring is checked before there's a DJ's voice at all).
        control.speech = lambda text: station.render_speech(text) if on_air() else plain_voice.render(text)
        by_day = lambda: not control.paused and restart_mod.clock_known() and not at_night()
        threading.Thread(target=_wifi_watch, args=(announcer, WifiWords(announcer, by_day)), name="wifi-watch", daemon=True).start()
        if station._has_voice:
            threading.Thread(target=_make_warming_up, args=(station, on_air), name="warming-up",
                             daemon=True).start()
        cathedral = settings.hardware == "cathedral"
        presets = presets_mod.Presets(station, control, args.config, settings.buttons, announcer,
                                      settings.buttons_night, settings.buttons_bank, settings.buttons_auto,
                                      count=presets_mod.N if settings.hardware == "box" else presets_mod.MAX_N, selector=cathedral,
                                      slots={"knob_long": settings.knob_long, "power_on": settings.power_on})
        presets.keep_auto()   # (6 slots but on a box's 4 buttons: the selector's, and a knob-only radio's -- the page's alone)
        if station._has_voice and not cathedral:
            # A button with steps says the one it landed on: the names are made ahead, in the
            # background (again if the voice, its speed or its volume changes); pips until then.
            from sleepradiopi.io.button_names import Names
            presets.names = Names(station.render_speech, Path.home() / ".cache" / "sleepradiopi" / "buttons",
                                  key=lambda: f"{station.dj_voice}|{station.config.announcer_speed}|{station.announcer_volume}",
                                  ready=on_air)
            presets.bake()
        # An audiobook steps back a minute after the sleep timer, and pauses the radio at its end.
        station.paused_by_sleep = lambda: control.slept
        station.speaker_paused = lambda: control.paused
        station.on_book_end = control.pause
        station.wifi_gone = lambda: bool(wifi.status().get("reconnecting"))
        station.is_night = at_night
        station.on_silent_night = control.pause
        menu = presets.menu = _service_menu(station, control, presets, args.config, ready=on_air)
        menu.selector = cathedral
        from sleepradiopi.broadcast.station import _tick
        tick = _tick()
        raw_keys = {}
        if cathedral:
            # The Phonosphere: a 6-way rotary selector (a position counts once the knob
            # settles there) and a hidden button on the back -- a press swaps day and
            # night (or confirms in the service menu), a 5 s hold opens the service menu.
            raw_keys = {code: (lambda i=i: presets.selector_down(i), lambda i=i: presets.selector_up(i))
                        for code, i in presets_mod.KEYCODES.items() if i < presets.count}
            buttons = {presets_mod.BACK_KEY: (presets.back_press, presets.back_hold, presets_mod.BACK_HOLD_S)}
            chord = []
        else:
            buttons = {code: (lambda i=i: presets.press(i), lambda i=i: presets.hold(i))
                       for code, i in presets_mod.KEYCODES.items() if i < presets.count}
            # The service menu: hold buttons 1 and 4 together for 5 s.
            chord = [Chord({2, 5}, service_mod.HOLD_S, on_start=menu.holding, on_fire=lambda: (presets.eq_leave(), menu.open()),
                           on_tick=lambda: presets._clip(tick, "Button")),   # a tick a second, counting down
                     # buttons 2 and 3 held: swap the day and night sets of buttons
                     Chord(set(presets_mod.BANK_KEYS), presets_mod.BANK_HOLD_S, on_start=lambda: None,
                           on_fire=presets.toggle_bank, on_tick=lambda: presets._clip(tick, "Button"))]
        # (SLEEPRADIOPI_INPUT_DIR: somewhere else to look for the knob and buttons -- e.g. an empty
        # folder for a test run on a desktop, whose keyboard would otherwise count as buttons 1-4)
        from sleepradiopi.io.announce import Clip as _Clip
        from sleepradiopi.io.seek import KnobSeek
        station.seeker = KnobSeek(station, control, _Clip)   # (the page's knob uses it too)
        # held down and turned right, left, right (a tick after each way): the address, or the
        # Wi-Fi back on and its own network (_knob_twist)
        said = [-1e9]
        twist = Twist(lambda: _knob_twist(announcer, said), on_step=lambda: presets._clip(tick, "Button"))
        # The knob twisted left, right, left (not pressed): a tuning dial till it's pressed, if the settings say so (io/channels.py)
        from sleepradiopi.io import channels as channels_mod

        def _all_stations(saved) -> list[dict]:      # the station list, as the page's Radio has it
            if saved is None:
                return [dict(s) for s in radio_mod.DEFAULT_STATIONS]
            try:
                return radio_mod.validate_stations(saved)
            except ValueError:
                return []

        def _dial_stations() -> list[dict]:          # what the knob tunes over: the dial, or all the stations
            s = load(args.config)
            return channels_mod.dial_stations({"dial": s.dial, "dial_night": s.dial_night, "dial_tunes": s.dial_tunes},
                                              _all_stations(s.radio_stations), presets.bank)[0]
        dial_names = None
        if station._has_voice:                      # each station's name, made ahead, briskly (io/button_names.py)
            from sleepradiopi.io.button_names import Names
            dial_names = Names(lambda text: station.render_speech(text, speed=channels_mod.BRISK),
                               Path.home() / ".cache" / "sleepradiopi" / "dial",
                               key=lambda: f"{station.dj_voice}|{channels_mod.BRISK}|{station.announcer_volume}",
                               ready=on_air)
        channels = channels_mod.KnobChannels(control, presets, stations=_dial_stations, names=dial_names,
                                             tuner=settings.hardware == "tuner")
        presets.dial = channels                      # (the page's dial: where the knob's tuning is)
        channels.bake()
        knob = Knob(channels.turn, channels.press,
                    devices=Path(os.environ.get("SLEEPRADIOPI_INPUT_DIR", "/dev/input")),
                    on_long_press=presets.knob_long, buttons=buttons, chord=chord, raw_keys=raw_keys,
                    on_held_turn=lambda clicks: (twist.turn(clicks), station.seeker.turn(clicks)),
                    on_held_end=twist.end)
        presets.keys = knob.keys         # the page's buttons go down and up through the same timers
        # The VU needle and the grille's glow (hardware PWM): both on the cathedral; a box
        # may have the light alone (switched on from the page).
        from sleepradiopi.io.lamps import Lamps
        lamps = Lamps(speaker, control, bank=lambda: presets.bank, glow_day=settings.glow_day,
                      glow_night=settings.glow_night, meter_trim_db=settings.meter_trim_db,
                      glow_timer=settings.glow_timer, light=cathedral or settings.grille_light, meter=cathedral)
        if lamps.light:
            lamps.start()
        knob.start()
    else:
        station = Station(cfg, tts, stream)
        _own_hooks(station, settings)
        station.monitor = monitor
        control = None
        cathedral = settings.hardware == "cathedral"
        presets = presets_mod.Presets(station, None, args.config, settings.buttons, None,
                                      settings.buttons_night, settings.buttons_bank, settings.buttons_auto,
                                      count=presets_mod.N if settings.hardware == "box" else presets_mod.MAX_N, selector=cathedral)
        presets.keep_auto()
    # Programmes: running orders the radio plays by itself (and may start at a set time).
    from sleepradiopi.broadcast.programmes import Scheduler
    def play_jingle(name: str) -> None:        # a programme's jingle, over whatever's on
        if control is None:
            return
        path = (cfg["jingles_folder"] / name).resolve()
        if cfg["jingles_folder"].resolve() not in path.parents or not path.is_file():
            logging.getLogger(__name__).warning("programme: no jingle %s", name)
            return
        def run():
            import numpy as np
            from sleepradiopi.audio import pcm
            from sleepradiopi.io.announce import Clip
            audio = np.concatenate(list(pcm.decode(path)) or [pcm.silence(0.1)])
            control.play_clip(Clip(audio, "jingle", path.stem))
        threading.Thread(target=run, name="programme-jingle", daemon=True).start()
    presets.jingle = play_jingle              # (a jingle on a button, too)
    def time_signal(at, pips: bool, speak: bool) -> None:
        """A programme's time signal for [at]: the pips (five short, the long one on
        the minute) and/or the time said. Made ahead (the voice is slow on a Zero),
        then played on the dot; given up if it's more than half a minute late."""
        if control is None:
            return
        def run():
            import datetime as dt
            import numpy as np
            from sleepradiopi.audio import pcm
            from sleepradiopi.io.announce import Clip, pips as pips_audio
            parts = []
            if pips:
                parts.append(pips_audio())
            if speak and station._has_voice:
                try:
                    if pips:
                        parts.append(pcm.silence(0.3))
                    parts.append(station.render_speech(station.builder.time_line(at.time())))
                except Exception:
                    logging.getLogger(__name__).exception("couldn't make the time")
            if not parts:
                return
            start = at - dt.timedelta(seconds=5) if pips else at
            wait = (start - dt.datetime.now()).total_seconds()
            if wait < -30:
                logging.getLogger(__name__).warning("time signal for %s too late: skipped", at.strftime("%H:%M"))
                return
            if wait > 0:
                time.sleep(wait)
            control.play_clip(Clip(np.concatenate(parts), "time", "The time"))
        threading.Thread(target=run, name="time-signal", daemon=True).start()
    scheduler = Scheduler(station, wake=control.play if control else None,
                          sleep=(lambda: control.set_sleep(1)) if control else None,
                          pause=control.pause if control else None,
                          say=lambda text: _say_now(station, control, text),
                          jingle=play_jingle, action=presets.scheduled)
    try:
        scheduler.set_programmes(settings.programmes)
    except ValueError as e:              # a hand-edited config: don't stop the station
        logging.getLogger(__name__).warning("programmes ignored: %s", e)
    scheduler.on_change = lambda progs: save_setting(args.config, "programmes", progs)
    scheduler.quiet = settings.programme_mode
    scheduler.time_signal = time_signal
    if control is not None:
        scheduler.paused = lambda: control.paused
    station.scheduler = scheduler
    scheduler.start()
    # Podcasts: the shows followed are settings; their episode lists refresh in the background.
    station.podcasts.save = lambda shows: save_setting(args.config, "podcasts", shows)
    station.podcasts.keep_fresh()
    # A station or album playing instead of the show is kept over a restart.
    station.on_source = lambda source: save_setting(args.config, "stream_source", source)
    # ...and so is the reader for receivers that was on (Morse, FT8, PSK31...), and how (audio/readers.py).
    from sleepradiopi.audio import readers as readers_mod
    readers_mod.place_from(station.source, lambda: (station.source or {}).get("url"))     # (where the receiver is, till a page says)
    readers_mod.restore(settings.rx_reader, lambda: (station.source or {}).get("url"))
    updates = Updates(settings.update_source, say=lambda text: _say_now(station, control, text))
    if control is not None:
        updates.paused = lambda: control.paused
    if control is not None and (updates.quiet_start() or (quiet_why and (updates.state / "pending.json").exists())):   # (paused while it went in)
        # Back from an update that was installed while the radio was paused: it stays paused. The show
        # still runs, unheard (a listener, the speaker off), until music has played and the update is
        # confirmed -- or the boot watchdog would take it for a broken one and roll it back.
        logging.getLogger(__name__).info("back from an update installed while paused: staying paused")
        speaker.unheard = True                          # (real time, though nothing reaches the speaker)

        def unheard_done():
            speaker.unheard = False
            station.listener_left()
        station.listener_joined()
        threading.Thread(target=_after_first_song, args=(station, updates, unheard_done),
                         name="update-confirm", daemon=True).start()
    else:
        if control is not None and quiet_why:
            if quiet_why == "night" and not settings.programme_mode:
                threading.Thread(target=_play_if_day, args=(control, home), name="play-if-day", daemon=True).start()
        elif control is not None and not settings.programme_mode:
            # a bedside radio plays as soon as it's switched on (restart.py: but not after a power cut at night, or while paused; in programme mode: quiet until one's on):
            # what's been chosen for switch-on, if anything, else what was on last
            presets.power_on()
            control.play()
        threading.Thread(target=_after_first_song, args=(station, updates), name="update-confirm",
                         daemon=True).start()
    jobs = VoiceJobs(voices, Path.home() / "voice-inbox",
                     on_installed=lambda name: _voice_installed(station, args.config, control, name))
    if not station.voices():
        threading.Thread(target=_fetch_standard_voice, args=(jobs, control), name="voice-fetch",
                         daemon=True).start()
    # Internet radio's station search: a copy of the directory, kept fresh.
    directory = radio_mod.Directory(Path.home() / ".cache" / "sleepradiopi" / "stations.tsv")
    directory.keep_fresh()
    # The web page's music library manager (upload / delete); the library is rescanned after.
    media = MediaLibrary({"music": cfg["music_folder"], "jingles": cfg["jingles_folder"],
                          "audiobooks": cfg["audiobooks_folder"], "ondemand": cfg["ondemand_folder"],
                          "ebooks": cfg["ebooks_folder"]},
                         on_changed=station.reload_library,
                         tag_log=Path.home() / ".local" / "state" / "sleepradiopi" / "original-tags.json")
    # Every station has its jingles folder: made a minute after start-up (not to slow it), and
    # whenever the themes change
    def folders(delay=0.0):
        def run():
            time.sleep(delay)
            jingle_folders(media, station)
        threading.Thread(target=run, name="jingle-folders", daemon=True).start()
    ensure_default_theme(station, args.config, media, presets)   # (always there: Default)
    presets.pin_shows("Default")          # (buttons set to the old main show: Default)
    retire_artist_radio(station, args.config, presets, settings)
    station.on_profiles = folders
    folders(60.0)
    # Calibrate, by itself: the receivers chosen for it, at night or while they're listened to (playback/calibrate.py)
    from sleepradiopi.playback import calibrate as calibrate_mod, receiver as receiver_mod
    def a_kiwi() -> str | None:               # (a KiwiSDR among the stations: FT8 on both at once is the better yardstick)
        try:
            saved = load(args.config).radio_stations
            stations = radio_mod.DEFAULT_STATIONS if saved is None else radio_mod.validate_stations(saved)
        except (OSError, ValueError):
            return None
        for st in stations:
            spec = receiver_mod.parse(str(st.get("url", "")))
            if spec and spec["kind"] == "kiwi":
                return spec["base"]
        return None
    calibrate_mod.keeper.playing = lambda: (station.source or {}).get("url")
    calibrate_mod.keeper.kiwi = a_kiwi
    try:
        calibrate_mod.keeper.set_plan(calibrate_mod.clean_plan(settings.calibrate_itself))
    except ValueError as e:
        log.warning("calibrate: the saved plan can't be used (%s)", e)
    calibrate_mod.keeper.start()
    # The survey, by the radio: what it found is kept, and the receivers chosen are gone round on the hour (playback/survey.py)
    from sleepradiopi.playback import survey as survey_mod
    survey_mod.job._sound = lambda url: calibrate_mod._Sound(url, keep_s=135.0)      # (a WSPR slot is two minutes)
    survey_mod.job.keep_in(Path.home() / ".local" / "state" / "sleepradiopi" / "survey.json")
    survey_mod.rounds.playing = lambda: (station.source or {}).get("url")
    try:
        survey_mod.rounds.set_plan(survey_mod.clean_plan(settings.survey_itself))
    except ValueError as e:
        log.warning("survey: the saved plan can't be used (%s)", e)
    survey_mod.rounds.start()
    # Messages from away: a document of the owner's, fetched now and then, said with the radio's own (broadcast/away.py)
    from sleepradiopi.broadcast import away as away_mod
    try:
        away_mod.remote.set(settings.messages_away)
    except ValueError as e:
        log.warning("messages from away: the saved link can't be used (%s)", e)
    away_mod.remote.on_change = station.messages.set_away
    away_mod.remote.keep_in(Path.home() / ".local" / "state" / "sleepradiopi" / "messages-away.json")
    away_mod.remote.start()
    from sleepradiopi.playback import conditions as conditions_mod
    conditions_mod.sun.keep_in(Path.home() / ".cache" / "sleepradiopi" / "sun.json")      # NOAA's figures for the sun, as last had
    conditions_mod.forecast.keep_in(Path.home() / ".cache" / "sleepradiopi" / "forecast.json")   # N0NBH's band conditions
    conditions_mod.aurora.keep_in(Path.home() / ".cache" / "sleepradiopi" / "aurora.json")       # AuroraWatch UK's alert
    from sleepradiopi.playback import quakes as quakes_mod
    quakes_mod.quakes.keep_in(Path.home() / ".cache" / "sleepradiopi" / "quakes.json")          # the USGS's and the BGS's earthquakes
    from sleepradiopi.playback import spots as spots_mod, ukwarnings as warn_mod
    warn_mod.REGION = settings.warnings_region if settings.warnings_region in warn_mod.REGIONS else ""
    warn_mod.warnings.keep_in(Path.home() / ".cache" / "sleepradiopi" / "warnings.json")        # the Met Office's and the EA's warnings
    spots_mod.spots.keep_in(Path.home() / ".cache" / "sleepradiopi" / "spots.json")             # who heard my callsign (PSK Reporter)
    from sleepradiopi.playback import qrzlog as qrz_mod
    qrz_mod.KEY = settings.qrz_key or ""
    qrz_mod.logbook.keep_in(Path.home() / ".cache" / "sleepradiopi" / "qrz.json")               # the owner's QRZ logbook (not the key)
    from sleepradiopi.playback import aircraft as aircraft_mod
    aircraft_mod.WATCH = settings.aircraft_watch or ""
    aircraft_mod.RANGE = settings.aircraft_range if settings.aircraft_range in (0, *aircraft_mod.SCOPE_RANGES) else 0
    aircraft_mod.OFF = {k for k in (settings.aircraft_off or []) if k in aircraft_mod.KINDS}

    def _quiet_now() -> bool:                                 # (the news's quiet hours: the night-flights alert is for those)
        from sleepradiopi.broadcast.news import QuietHours as _QH
        from sleepradiopi.config.clock import clock_trusted as _trusted
        from datetime import datetime as _dt
        cfg = station.config
        return bool(cfg.news_quiet_hours and _trusted() and _dt.now().time() in _QH.of_minutes(cfg.news_quiet_start_min, cfg.news_quiet_end_min))
    aircraft_mod.QUIET = _quiet_now
    from sleepradiopi.playback import radio433 as radio433_mod
    radio433_mod.ADDRESS = settings.background_url or ""             # 433 MHz devices, from the receiver's background service (nothing kept on the card)
    from sleepradiopi.playback import sondes as sondes_mod
    sondes_mod.sondes.pins_in(Path.home() / ".local" / "state" / "sleepradiopi" / "sonde_pins.json")     # flights the user pinned, kept over a restart
    aircraft_mod.ADDRESS = settings.aircraft_url or ""               # aircraft overhead, from a receiver on the local network (nothing kept on the card)
    from sleepradiopi.playback import lightning as lightning_mod
    lightning_mod.ON = settings.lightning_watch is not False
    lightning_mod.WHEN = (settings.lightning_when if settings.lightning_when in lightning_mod.WHENS
                          else "always" if settings.lightning_bell is not False else "off")
    lightning_mod.BELL = lightning_mod.WHEN != "off"
    if control is not None:
        station.on_busy = lambda words: _say_busy(station, control, words)
        lightning_mod.watch.on_bell = lambda: _lightning_bell(station, control)
    from sleepradiopi.playback import notify as notify_mod
    from sleepradiopi.config.clock import clock_trusted as _clock_trusted
    notify_mod.set_default(bool(settings.conditions_alerts))
    notify_mod.modes.update(notify_mod.clean(settings.notify))
    if control is not None:
        notify_mod.notifier = notify_mod.Notifier(
            found=_alerts_found, paused=lambda: control.paused, quiet=_quiet_now, clock_ok=_clock_trusted,
            say=lambda words, label: _say_alert(station, control, words, label))
        notify_mod.notifier.start()
    lightning_mod.watch.keep_in(Path.home() / ".cache" / "sleepradiopi" / "lightning.json")    # strikes near here, from Blitzortung
    lightning_mod.watch.start()
    from sleepradiopi import health as health_mod
    health_mod.health.start()                                 # (the light in the desktop's menu bar: something wrong?)
    conditions_mod.keeper._offline = lambda: wifi.load()["offline"]                  # (the feeds behind The world outside are kept fresh all day, unless the radio works without Wi-Fi)
    conditions_mod.keeper.start()
    conditions_mod.EVERY_H = settings.conditions_every_h if settings.conditions_every_h in conditions_mod.SAY_HOURS else 0
    conditions_mod.ALERTS = settings.conditions_alerts is True
    # Other radios: found on the network, paired, and some things kept the same both ways (sync.py).
    from sleepradiopi import sync as sync_mod
    from sleepradiopi.config import auth as auth_mod, backup as backup_mod
    sync = None
    try:
        store = backup_mod.Store(args.config.parent / "backups")
        sync = sync_mod.Sync(args.config, lambda: brand.name, args.port or settings.http_port,
                             version=updates.version if updates is not None else "",
                             protected=lambda: bool(read_config(args.config).get(auth_mod.KEY)),
                             backup=lambda label: store.save(backup_mod.export(args.config, None), label),
                             media=media, voice_jobs=jobs)
        sync.voice_ok = lambda key, v: v in station.ebook_voices()
        sync.places = station.book_positions        # (where books and podcast episodes were left: synced when ticked)
        sync.playing_place = lambda: (station.book_now or {}).get("key")
        from sleepradiopi.config.clock import clock_trusted as _clock_set
        sync.clock_ok = _clock_set
        # (the media copying waits while the radio plays: the speaker, or someone listening in a browser)
        sync.busy = lambda: (control is not None and not control.paused) or bool(getattr(station, "_listeners", 0))
        if wifi.NETWORKS.parent.is_dir():          # (the appliance: its Wi-Fi networks synced too)
            sync.wifi_path = wifi.NETWORKS
        sync.start()
    except Exception:                                  # (never stops the radio starting)
        logging.getLogger(__name__).exception("sync: not started")
    _quiet_on_stop(amp if settings.speaker_enabled else None)
    serve(station, stream, args.port or settings.http_port, control, args.config, announcer, jobs, updates,
          presets, directory, media, lamps, sync)


if __name__ == "__main__":
    main()
