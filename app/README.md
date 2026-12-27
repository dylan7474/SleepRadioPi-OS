# The radio software (app/)

This folder is the radio itself, the Python program that runs on the Pi; the
rest of the repo builds the image it runs on and the case (see the
[top-level README](../README.md) for the whole radio). It's a **bedside
radio station** on a Raspberry Pi: an auto-DJ that plays your
local music with an offline text-to-speech presenter between tracks —
back-announcements and intros, 70s-style DJ hooks, station idents, jingles,
and (when it's online) time checks and news bulletins. Plug it in and it's
on air through its own speaker; a single knob sets the volume and pauses.
It also streams to a web page on your home network.

This is a **from-scratch Python reimplementation** of the Broadcast mode of
[SleepRadio](https://github.com/dylan7474/SleepRadio), an Android app. Its
logic (track selection, DJ scripts, time checks, news, loudness levelling,
edge-silence trim, voice EQ) is ported closely, with the Android app's unit
test cases ported alongside. See [`docs/SCOPE.md`](docs/SCOPE.md).

**Status:** running every day on a Pi Zero 2 W with a HiFiBerry MiniAmp
and two 40 mm speakers in a 3D-printed cabinet (the image and the case are
in the rest of [this repo](../README.md)). It starts at power-up, has been tested with pulled plugs
and with no network, and is set up from its web page. See
[`docs/ROADMAP.md`](docs/ROADMAP.md).

## How it behaves

- **The DJ is never waited for, like a real station.** At power-on and back
  to Sleep Radio from a station, album, audiobook or podcast, a welcome that's
  ready is said as usual; if not (a Zero takes ~20 s to reload the voice,
  then 30–60 s to say it, and waiting sounded broken), one of the **short
  jingles** (40 s or less) plays at once and then the music, and the DJ joins
  at the next gap (`Station._opening_steps`). Between songs, a line not made
  by the end of the song (2 s grace) gets a jingle while it's made, once a
  gap (the station's own short ones, else Power-on's), and is said if it's
  ready by then, else skipped (`Station._run_steps(gap=True)`) — the news
  too: its time line gets the jingle, and if it's still not made the
  bulletin goes straight to the stories. A **message** that wasn't ready
  comes round again at the next gap (`Messages.unplayed`). No jingles to be
  had: a short gap.
  The fill-in jingle follows the station's jingles on/off setting (jingles
  off: none at all, not even Default's: straight to the music); it counts as
  the station's jingle (so "every 4 songs" stays every 4), never comes two
  gaps running, and a line that *failed* (rather than being slow) gets no
  jingle: there's nothing to wait for.
- **A stuck sound card restarts the radio.** If aplay keeps failing (once, the
  card refused to open after a boot until a restart), the speaker retries ever
  more slowly (0.1 s up to 5 s, logged at the 1st, 2nd, 4th... failure), and
  after 2 minutes the radio restarts itself -- at most once an hour
  (`SpeakerOutput._failed`, `main._speaker_stuck`).
- **Power on and it plays.** About 10 seconds after power-up it chimes, and
  the DJ says "Just warming up." (no name: it may be about to play any
  station), so you know it's alive; then a
  soft tick every 3 s (like a clock) until the station opens the speaker,
  and the show starts: with the DJ's welcome if it's made ("Good evening, and
  welcome to Sleep Radio..."), otherwise a short jingle and the music (above).
  No app, no phone, no button press. The chime is a small
  separate program (`startup_sound.py`, standard library only) run before
  the station; the spoken line is made once in the DJ's voice after the show
  is under way and kept in the cache, so it plays from the next start-up.
  It follows the saved volume (0 = silent) and can be turned off.
- **One knob.** Turn for volume (0–100 in 0.5 dB steps; the level is
  remembered). Press (and let go) to pause or play. **Hold it down and
  turn it right, left, then right again** (5 clicks each way, `io/knob.py`
  `Twist`; `main._knob_twist`) to get in to it. On a network, the radio
  beeps and reads out its address — handy away from home, where there's
  no screen to show where the web page is — and says that twisting again
  makes its own network: **a second twist within a minute**
  (`TWIST_AGAIN_S`) does that, for a network you can't reach it on (some
  care homes keep devices apart). Already its own network, it says how to
  join it. Set to work without Wi-Fi, or with no network to be on, the
  first twist is the way back in: the Wi-Fi comes back on for good
  (nothing forgotten) and the radio makes its own network, saying how to
  join; with nobody on it, it goes back to a saved network in range by
  itself. The way in for a radio with no buttons. A tick after each way
  (start turning within 3 seconds, or the 3-second hold acts first); at
  the end, for its own network, a rising tune and "Turning the Wi-Fi on",
  and once its network is up (about 10 seconds) it says how to join.
  Turning on past a way's 5 clicks is fine; one stray click back is let
  off, more starts it again, and so does letting go. Turning while held
  never changes the volume. **The volume's zero is off**, like an old radio's
  volume switch (every radio): turned right down to 0 it pauses, turned up
  from 0 it plays, each with a switch's click (`announce.click`, played at
  a fixed volume, so it's heard at 0) (the last click before 0 is always a single step, so a
  quick spin can't switch it off by chance; switched on at the plug, it
  comes back at the volume it had before 0, never silent). The page's
  slider to 0 is just quiet. **Tuning mode** (the *Knob only: tuning*
  style, below; `io/channels.py`): **a press while it plays** -- or **the
  knob twisted left, right, left, not pressed** (4 to 10 clicks each way
  inside 3 seconds; the volume it moved goes back, and on again if it went
  to 0) -- makes the knob a tuning dial over **all the radio's stations** (the Radio list,
  receivers too, in its order), starting from the one playing, **like an
  old radio**: a rising beep, then **a click a station**, right down the
  list, left back up (paused, a press plays). Turning off
  a station silences it at once and **a faint hiss** plays until the next
  one's sound comes (`SpeakerOutput.set_hiss`: the programme and the noise
  layer muted, nothing saved). Each station is **said by name at once** --
  made ahead in the DJ's voice but brisker, and shortened for saying
  ("BritCom 3", not the whole of "BritCom 3 - British Comedy Radio
  (Pumpkin FM OTRN)"); a tick until they're made, a minute or two after
  it's set up -- and **tuned by itself half a second after its
  name**, unless you've turned on (so spinning past only says names, and
  a slow or broken station is just turned past). It stops at the ends with
  a low beep. **It goes back to the volume by itself** once the station
  it's on has been heard for 5 seconds with the knob left alone (a soft
  tick; any click starts that wait again, and a station that never sounds
  never ends it -- turn past it), or **at a press**, wherever the dial is
  (a pip). **What it tunes over: the Dial** -- on the page, a tuner's
  radio has an old radio's backlit tuning scale under its knob: drop
  anything that plays on it (stations, receivers, audiobooks, podcasts,
  albums, playlists, themes) in the order you want to tune them, drag one
  along to move it, drag it off to take it away, click one to tune to it
  and give it its own sound, Even out and Amp+ like a button. The red
  needle follows the real knob; it opens big, with zoom. Like the
  buttons it has **a day set and a night set**: the radio's Day / Night
  keys show (and "Use it now" / the timetable switch) both; an empty night
  dial uses the day's. Settings → This radio → "The knob tunes: The dial / All
  stations" (an empty dial: all the stations). On the radio itself it's a
  slim scale with a round magnifying lens over the station under the
  needle (click it for the big one); the sound settings are in the big one. (It was first entered by the twist alone; the zero freed
  the press.) Nothing is written to the
  card but the names' sound files. **Hold it for 3 seconds** and it does what's
  on *Hold the knob* (below); empty, it's just a press (pause or play,
  when it's let go). None of this is a long hold
  (the address was 3 s, the Wi-Fi 15 s): a listener who presses and holds
  the knob a lot set them off by chance.
  **Press and turn** to go back or on through what's playing: a book or
  podcast half a minute a click, a song from an album or playlist ten
  seconds a click (a quick spin goes two or four times as far). Playing, it
  jumps; paused, it moves the place and plays a snatch of it (0.3 s) every
  half second while it moves, like a CD player's scan, and the radio stays
  paused until you press. On Theme Radio or a station it does nothing; let
  go and the press does nothing either (`io/seek.py`,
  `Station.knob_seek`; `POST /api/knob {"press": "turn", "clicks": n}`
  tries it from the page). Paused inside such a song, it keeps its place.
- **Everything else is on its web page** (below): EQ, sleep timer, artist
  radio and your own lists of artists, birthdays, test sounds, settings
  backup, restart and shut down.
- **Offline is normal.** Until the clock is known — from the internet (NTP),
  or from an optional DS3231 real-time clock module — the DJ **doesn't say
  the time, greets with "Hello" rather than "Good evening", and there's no
  news** (or birthday wishes); hooks, idents, track intros and jingles carry
  on. When Wi-Fi comes back, time checks and news return within seconds.
  A radio that lives off Wi-Fi keeps its clock to the RTC (re-read once a
  day), and how far out the RTC was is noted each time the internet time
  comes back (`/data/clock.log` on the appliance image).
- **Pull the plug any time.** On the appliance image the system and the
  music are read-only, and settings are saved atomically (temp file, fsync,
  rename), so a power cut can't leave a half-written file.

## How it sounds

The work that makes it sound like a real station, most of it ported from
SleepRadio:

- **Every track at the same loudness.** Each track is measured (the first
  two minutes' loudness, once, then cached) and turned up or down to a
  common level (~-19 dBFS), within 0.2×–4× and with a soft limit so a boost
  can't clip. No reaching for the knob between a quiet folk song and a
  loud rock one.
- **No dead air.** Silence at the start (0.3–5 s) and end (0.4–25 s) of
  tracks is trimmed, so the DJ comes in as the song ends.
- **A presenter, fully offline.** Neural text-to-speech (sherpa-onnx) in
  the stock voice or your own cloned one, with a broadcast voice EQ
  (high-pass at 120 Hz, less boom at 250 Hz, presence at 3.5 kHz, a little
  air) and levelled to sit with the music. It speaks a clause at a time with
  natural pauses, and every line is made while the previous song plays, so
  there's never a wait.
- **Real links.** Back-announcements and intros ("That was…", "Coming
  up…"), 70s-style DJ hooks, station idents, a greeting for the time of day,
  and time checks worded for the moment they'll actually be spoken (twice as
  often in the morning; a skip re-words them). How often the DJ talks is up
  to you.
- **A proper shuffle: artist first.** The next artist is picked at random,
  weighted by the square root of how many songs they have (a big catalogue is
  heard more often, but doesn't take over), and never one heard in the last
  5 songs (fewer on a theme with few artists; "The Beatles" and "Beatles" are
  one artist). Then one of their songs from their own shuffled bag: all of an
  artist's songs play once before any plays again, and a new bag doesn't open
  with a song just played. Each theme keeps its place while the radio is on,
  but nothing is written to the card: every power-on is a fresh shuffle, so
  a morning never opens with last night's songs. Songs added join the bag
  being played, and songs deleted drop out.
- **Jingles** from a shuffled bag (never the same one twice in a row); a
  short one opens the show. **Each station has its own folder** in the
  jingles folder (`Station.jingles_folder`): `Sleep Radio/` (the radio's name)
  for a radio with no themes yet, `<theme>/` for each theme -- made by
  themselves a minute after start-up and whenever the themes change
  (`main.jingle_folders`), which also moves loose jingles from before into
  the main show's. No shared jingles: an empty folder means none on that
  station. **At start-up** the station playing gets one of its own jingles
  (a short one if it has any, when jingles are on), else one from
  `Power-on/` (loose jingles at the top of the folder move there), then the
  welcome (if made) or the music (`Station._start_up_jingle`).
- **News** — BBC News bulletins at :00 (top stories) and :30 (softer
  stories), read with a time line for when they're read, and none in the
  night-time quiet hours. A bulletin still being made when its gap comes
  (a skip can bring the gap early) is read at the next gap instead of
  leaving dead air; any other wait for speech shows "Just a moment" on the
  page, and Skip ends it.
- **It plays when someone's listening.** The show starts for the speaker (or
  the first browser) and stops 30 s after the last listener goes; pressing
  play again within that carries on live.


| Part | Notes |
|---|---|
| Raspberry Pi Zero 2 W | Any Pi with a 40-pin header works; the Zero 2 W is the target (and the tight one: see memory, below). |
| HiFiBerry MiniAmp | 2 × 3 W class-D amp, powered from the Pi's 5 V. No volume control of its own: the station does it in software. |
| Speaker(s) | 4–8 Ω. |
| Rotary encoder with push switch | Volume + pause. A bare encoder or a KY-040-style module. |
| DS3231 RTC module (optional) | Keeps the time with no network. |
| 5 V supply, **2.5 A or more** | The amp draws from the Pi's 5 V. |

### Wiring

A diagram of all of it: [`hardware/wiring/wiring.svg`](../hardware/wiring/wiring.svg).

Solder a **full 2×20 header** on the Pi: the MiniAmp is a pHAT that plugs
onto all 40 pins. It covers the pins the knob and RTC need, so either solder
their wires to the underside of the Pi's header, or use a 1-to-2 GPIO
splitter (this build uses a GeeekPi 1-to-2 40-pin GPIO Edge Adapter Board) or
a stacking header between the Pi and the amp.

| Use | GPIO | Header pin |
|---|---|---|
| MiniAmp: I2S bit clock | GPIO18 | 12 |
| MiniAmp: I2S word clock | GPIO19 | 35 |
| MiniAmp: I2S data | GPIO21 | 40 |
| MiniAmp: power / ground | 5 V, GND | 2, 4 / 6 |
| Encoder A (CLK) | GPIO17 | 11 |
| Encoder B (DT) | GPIO27 | 13 |
| Encoder push switch (SW) | GPIO22 | 15 |
| Encoder ground | GND | any GND (e.g. 9, 14 or 25) |
| RTC VCC | 3.3 V | 1 |
| RTC SDA / SCL | GPIO2 / GPIO3 | 3 / 5 |
| RTC ground | GND | 9 |
| Preset buttons 1 / 2 / 3 / 4 (each to GND) | GPIO5 / 6 / 7 / 8 | 29 / 31 / 26 / 24 |
| *Cathedral:* selector positions 1–4 | GPIO5 / 6 / 7 / 8 (3 not on GPIO16: the MiniAmp's mute) | 29 / 31 / 26 / 24 |
| *Cathedral:* selector positions 5 / 6 | GPIO23 / 24 | 16 / 18 |
| *Cathedral:* selector common, back button's other side | GND | 30, 34 or 39 |
| *Cathedral:* back button | GPIO25 | 22 |
| *Cathedral:* VU needle (~5.6 k + 2 k trimmer to the meter's +) | GPIO12 (PWM0) | 32 |
| Grille light (*cathedral;* optional on the box): a logic-level MOSFET's gate, ~100 Ω; or one or two LEDs straight from the pin, 150 Ω each, to GND | GPIO13 (PWM1) | 33 |

- The Pi's internal pull-ups are enabled on the encoder pins, so a bare
  encoder works. A module with its own pull-ups (KY-040) has a `+` pin: put
  it on **3.3 V (pin 1 or 17), never 5 V**.
- Power the RTC from **3.3 V, never 5 V**: its I2C pull-ups go to its supply,
  and the Pi's I2C pins are 3.3 V only. The common ZS-042 DS3231 board has a
  charging circuit meant for a rechargeable LIR2032; with an ordinary CR2032
  remove its resistor (often marked 201) or diode.
- The MiniAmp doesn't use I2C, and none of the knob/RTC pins are its I2S
  pins. Check HiFiBerry's MiniAmp documentation in case your board uses
  GPIO16/26 for mute or shutdown; nothing else here uses them. GPIO16 is its
  MUTE (low = muted): with `amp_mute_gpio` set to 16 in config.json the
  station mutes the amp whenever the sound card is closed (paused, nothing
  playing), which stops the amp's idle hiss, and unmutes a moment after the
  card opens (`audio/ampmute.py`). Keep buttons off GPIO16 and GPIO26 (preset
  button 3 is on GPIO7, pin 26). Off by default: a radio without the amp is
  untouched.
- **A MAX98357A instead (one speaker, mono).** The same `hifiberry-dac`
  overlay drives it (BCLK GPIO18, LRC GPIO19, DIN GPIO21, VIN 5 V); set
  `speaker_mono`. It shuts itself down whenever the I2S clock stops and
  clicks loudly as it wakes, so wire its **SD** pin to GPIO16 (pin 36),
  NOT to 5 V and nothing else on it (SD driven high selects the left
  channel, which carries the whole mono mix), leave GAIN unconnected (9 dB),
  and set both `amp_mute_gpio = 16` and `amp_keep_awake = true`. Then the
  sound card is never stopped once the station has opened it (it plays
  silence while paused) and the amp is switched off by SD while nothing
  sounds: switching SD with the clock running is silent, starting the card
  isn't. At power-on the station script holds SD low, and the start-up chime
  turns the amp on just after its card opens and off before it hands over,
  so its start and the hand-over are hidden too. `amp_keep_awake` alone (no
  SD wire) also stops the pause/resume clicks, but leaves the amp on. Both
  are this radio's own settings, never saved to a settings file.
  Volume 0 is off: the amp is muted whether the radio is playing or paused,
  except for the knob's switch click (muted again once it has played); paused,
  only the noise layer above 0 keeps it on.
  Kept awake and paused, only `PAUSED_LEAD_S` (0.15 s) of silence is queued, so
  the knob's switch click comes out soon; a click while paused turns the amp
  on, and it's muted again only once the card has really played the click
  (timed from the card's own queue, `/proc/asound/.../status` "delay", plus
  the pipe: the estimate from write times ran a quarter-second short).
- **Clicks and buzzes, explained** (`diag.py`): an underrun (the card ran dry,
  which this amp clicks or buzzes on) is logged with what happened in the
  1.5 s before it: the programme's writes (the biggest gap, the least queued),
  the programme's own stages (the longest file read, making a block, handing
  it on), the silence filled in, the page's requests (the slowest) and the load. The
  last 20 are at `GET /api/diag/underruns`. In memory only: nothing is
  written to the card, and a restart clears them.

### config.txt

```ini
dtparam=audio=off
dtoverlay=hifiberry-dac                 # the MiniAmp
gpio=17,27=ip,pu                        # encoder pull-ups
dtoverlay=rotary-encoder,pin_a=17,pin_b=27,relative_axis=1
dtoverlay=gpio-key,gpio=22,active_low=1,gpio_pull=up,keycode=164,label="PLAYPAUSE"
# dtoverlay=i2c-rtc,ds3231              # once the RTC is fitted
dtoverlay=gpio-key,gpio=5,active_low=1,gpio_pull=up,keycode=2,label="PRESET1"   # ... 6/3, 16/4, 8/5
dtoverlay=gpio-key,gpio=23,active_low=1,gpio_pull=up,keycode=6,label="PRESET5"  # cathedral: 24/7
dtoverlay=gpio-key,gpio=7,active_low=1,gpio_pull=up,keycode=4,label="PRESET3B"  # cathedral position 3
dtoverlay=gpio-key,gpio=25,active_low=1,gpio_pull=up,keycode=139,label="BACK"   # cathedral
dtoverlay=pwm-2chan,pin=12,func=4,pin2=13,func2=4                                # cathedral: needle, light
```

The kernel turns the encoder and switch into input events, which the station
reads from `/dev/input` (`sleepradiopi/io/knob.py`): no GPIO library needed,
and any encoder or button the kernel knows works. The user running the
station must be in the `input` and `audio` groups.

## Running it

There are two ways:

- **The appliance image** (for the finished radio), built by the rest of
  this repo: it boots from a read-only root, keeps settings on a small data
  partition and the music on a read-only one, starts the station at
  power-up, and updates over Wi-Fi into a spare root slot. Change the code
  here, then `make && scripts/update.sh` at the top of the repo (see the
  [top-level README](../README.md)).
- **Raspberry Pi OS** (development): see [`docs/PI_SETUP.md`](docs/PI_SETUP.md).
- **On the desktop**, for the tests (from this folder):

  ```bash
  python3 -m venv .venv
  .venv/bin/pip install numpy mutagen pytest pytest-xdist sherpa-onnx
  PYTHON=.venv/bin/python scripts/test.sh          # all the tests, in parallel (without xdist: one at a time)
  PYTHON=.venv/bin/python scripts/test.sh quick    # only the tests for what has changed since the last commit
  ```

```bash
./scripts/deploy.sh                 # on the desktop: sync to the Pi, run the tests there
./scripts/install_service.sh        # on the Pi, once: start the station at boot
```

### Files

| What | Where (defaults; all can be set in the config) |
|---|---|
| Settings | `~/.config/sleepradiopi/config.json` (created on first run) |
| Music | `~/media/music/<Artist>/<Album>/NN - Title.ext` |
| Jingles | `~/media/jingles/` |
| Voice packs | `voices/<name>/` — `model.onnx`, `tokens.txt`, `espeak-ng-data/` (the same files SleepRadio uses; never committed) |
| DJ hooks | bundled: `sleepradiopi/data/dj_hooks_70s.txt` (a copy of SleepRadio's) |
| Caches | `~/.cache/sleepradiopi/` — `tags.json` (track tags, so start-up takes seconds, not a minute), `scans.json` (loudness) |
| Volume | `~/.local/state/sleepradiopi/speaker.json` |

### Two radios

The same software runs the box radio and the cathedral radio (the
[Phonosphere](https://github.com/dylan7474/Phonosphere), private for now);
`hardware` in the settings says which -- the radio's **style**: *Buttons*
(`box`), *Selector* (`cathedral`, the Phonosphere), *Knob only: simple*
(`knob`: a press pauses) or *Knob only: tuning* (`tuner`: a press is
tuning mode) -- and the "This radio" card on the page sets it (Settings →
The radio → This radio → Style). The name the DJ says, the page shows and the set-up Wi-Fi uses comes
from one place (`config/brand.py`): `station_name`, or the hardware's own.
Recorded jingles are just files, so swap in ones that say the new name.

| | Box (`"box"`) | Cathedral (`"cathedral"`) |
|---|---|---|
| Presets | 4 buttons: press plays, hold saves | A 6-way rotary selector: a position plays once the knob settles there (0.6 s), no hold-to-save (save from the page) |
| Day / night sets | Hold 2 + 3 for 1 s | Press the back button |
| Service menu | Hold 1 + 4 for 5 s; the buttons choose | Hold the back button 5 s; turn the selector to choose (it says the option), press the back button to confirm |
| VU meter | — | A 500 uA needle on GPIO12 (hardware PWM), fed the music's level before the volume; ~0 VU for normal music, falls back at rest |
| Grille light | — | Warm-white LEDs behind the cloth via a MOSFET on GPIO13: its own brightness for each set, fades on pause and with the sleep timer |

The selector's positions and the back button are GPIO keys (keycodes 2–7 and
139, see config.txt); the lamps need `dtoverlay=pwm-2chan,pin=12,func=4,pin2=13,func2=4`.
Without the PWM (a desktop, the box) they quietly do nothing.

### Settings you're likely to change

Most of these are set from the web page; the rest are in the config file.

| Key | Default | |
|---|---|---|
| `dial` | `[]` | The tuning dial: what a tuner's knob tunes over, in order -- presets of anything that plays (not actions), each with its own `sound`, `evenness`, `amp_plus` like a button; up to 60. Shared with a paired radio only if "The tuning dial" is ticked (Other radios). `io/channels.py`. |
| `dial_night` | `[]` | The night dial: used with the night buttons (empty: the day's `dial`). |
| `dial_tunes` | `"dial"` | What the knob tunes over: `dial` (the dial; empty, all the stations) or `all` (the Radio list). Each radio's own. |
| `hardware` | `"box"` | The radio's style: `"box"` (Buttons: four preset buttons), `"cathedral"` (Selector: the Phonosphere's six-way selector, back button, VU needle and grille light), `"knob"` (Knob only: simple -- a press pauses) or `"tuner"` (Knob only: tuning -- a press is tuning mode). On all of them the knob turned to 0 pauses. See *Two radios*. |
| `station_name` | `null` | The radio's name as the DJ says it and the page shows it; `null` = the hardware's own ("Sleep Radio", "Phonosphere"). A named radio is called that on the network too ("Carisbrooke" → `carisbrooke.local`); with `null` it's `sleepradiopi.local`. |
| `grille_light` | `false` | A box radio has a grille light on GPIO13 (the cathedral always does). *Settings → Speakers* turns it on. |
| `glow_timer` | `0` | Minutes the grille light stays on (up to 720), `0` = as long as the radio plays. |
| `glow_day`, `glow_night`, `meter_trim_db` | `60`, `15`, `0` | The grille light by day and night set (0–100 %), and where normal music sits on the meter (-12 to 12 dB). |
| `speaker_enabled` | `false` | Play through the sound card from start-up (the appliance turns it on). Off by default so a desktop test run doesn't play out loud. |
| `speaker_device` | `"default"` | ALSA device. |
| `speaker_volume` | `30` | Volume on the very first start; after that the knob's last setting. |
| `update_source` | `github:dylan7474/SleepRadioPi-OS` | Where updates come from, or a manifest.json URL (for testing). |
| `web_stream` | `false` | Listen in a browser too (always on without a speaker). |
| `speaker_mono` | `false` | Both speakers play left + right mixed (the web stream stays stereo). |
| `speaker_eq` | flat | `{"g31", "g62", "g125", "g250", "g500", "g1k", "g2k", "g4k", "g8k", "g16k"}` in dB, -12 to 12 (any may be missing). The old `bass` / `mid` / `treble` of earlier versions still load: each sets the bands it used to cover. |
| `eq_slots` | `["Speech", "Warm", "Rock", "Late night"]` | The sound each of buttons 1 to 4 picks in EQ mode (hold button 1 for 3 s): a ready-made sound's name, one saved in `speaker_sounds`, or `null`. |
| `eq_auto` | `true` | Give each kind of audio its own sound (see *Sound by what's playing*). |
| `eq_by_type` | `{"music": null, "radio": null, "audiobook": "Speech", "ebook": "Speech", "podcast": "Speech"}` | The sound each kind of audio gets: a ready-made sound's name, one saved in `speaker_sounds`, or `null` (keep yours). |
| `noise_on`, `noise_kind`, `noise_mix` | off, `pink`, `50` | The noise layer: on/off, its colour, and the balance with the programme (0 programme only, 50 both full, 100 noise only). |
| `speaker_highpass_hz` | `0` | Low cut for the speaker (~140 with the case's bass port); 0 = off. |
| `stream_evenness` | `"off"` | Even out the volume of stations, podcasts, audiobooks and receivers: `off`, `gentle` or `strong` (`audio/compressor.py`: after `radio.Leveller`, a two-sided compressor around -21 dBFS, ratio 2 or 4, at most +9 or +15 dB of lift fading out towards a floor of -50 or -55 dBFS, attack 20/10 ms, release 1.5/1 s, gain every 256 samples ramped, a -1 dBFS limiter from each step's first sample; read every block, so a change is heard at once; ~6% of a core on a Zero 2 W). Not the music library (levelled per song), the DJ or rooms. |
| `knob_step` | `2` | Volume steps per click (1 dB) in the knob's Normal mode. |
| `knob_mode` | `"auto"` | The volume knob: `auto` (a slow turn a step a click, a quick spin 2, 3 or 5 a click), `fine` (1), `normal` (`knob_step`) or `coarse` (5). Settings → Speakers → Knob. |
| `programmes` | `[]` | Running orders the radio plays by itself (see *Programmes*) |
| `playlists` | `[]` | `[{"name": "Sunday", "tracks": [["music" \| "ondemand", "path/in/it.mp3"], ...]}]` (see *Playlists*) |
| `broadcast_voice` | `"stock"` | `"stock"` or `"personal"` (a folder in the voices folder). |
| `buttons_night`, `buttons_bank` | `[]`, `"day"` | The night set of four (like `buttons`, which is the day set), and the set in use. Hold buttons 2 and 3 together for 1 s to swap: three notes, rising for day, falling for night. |
| `buttons_auto` | `{}` | `{"on", "night_min", "day_min"}` (defaults off, 21:00, 07:00): swap the sets by the clock, quietly; a swap by hand lasts until the next switch time. |
| `broadcast_dj` | `true` | `false`: the show is music only, no speech at all (see *The DJ*). |
| `buttons` | `[]` | The four preset buttons (the day set): `[preset or null, ...]`, each `{"kind": "show", "artist", "profile"}`, `{"kind": "radio", "name", "url"}`, `{"kind": "album", "folder", "title", "artist"}` or `{"kind": "action", "action": "time" \| "news" \| "sleep" \| "address"}`. |
| `radio_stations` | the starter set | Internet radio: your saved stations, `[{"name", "url", "info"?}]`. |
| `stream_source` | `null` | What's playing instead of the show — a station, or an album and the track it's on — kept over a restart; `null` = the show. A receiver of your own tuned from its window while it's playing is kept as where it was tuned (`…/audio?freq=18.100000&mode=usb`, `Station.retuned`), not the band the station named. Not in the settings backup. |
| `rx_reader` | `null` | The reader for receivers that's on — `{"reader": "cw" \| "ft8" \| "keyboard" \| "pictures", "mode"?, …}` (`audio/readers.py`) — switched on again after a restart; `null` = none. Not in the settings backup. |
| `broadcast_profile` | `null` | The theme playing (one of your `profiles`); `null` = the theme last played, else Default. (`broadcast_artist`, artist radio, is retired: one saved from before becomes a one-artist theme at start-up.) |
| `profiles` | `[]` | `[{"name": "Friday List", "artists": [...]}]` |
| `birthdays` | `[]` | `[{"name", "day", "month", "year"?}]` |
| `messages` | `{}` | `{"on", "every_min", "offset_min", "start_min", "end_min", "date_first", "list": [{"text", "until"?, "off"?}]}` (defaults: on, 15, 7, 480, 1260, true) |
| `broadcast_chattiness` | `"maximum"` | `maximum` (a link before every song), `chatty`, `balanced`, `minimal` (every 5). |
| `broadcast_dj_hooks`, `broadcast_jingle_enabled` / `broadcast_jingle_every`, `news_enabled` | on, on / 4, on | The DJ card sets these. |
| `broadcast_announcer_speed`, `news_speed` | `0.85`, `0.70` | Speech speed, 0.5–1.5 (1 = the voice's own pace, higher = faster). The DJ card sets these. |
| `broadcast_announcer_volume`, `news_quiet_hours`, ... | | Config file only for now; see `sleepradiopi/config/settings.py`. |

The "is the clock right?" check reads `SLEEPRADIOPI_CLOCK_FLAG`: a file that
exists once the time is known (the appliance creates `/run/time-synced` when
NTP sets the clock). If the variable isn't set, the clock is trusted.

### The web page

**http://sleepradiopi.local/** (or the address the knob reads out). Designed
for a phone, with three tabs along the bottom (and plain links: `#find`,
`#settings`, `#set-<page>`; the old `#radio` and `#media` still work):

- **Radio** — a glowing **dial window** with what's on (its needle points at
  the preset button that's playing; *Skip* or *Back to Sleep Radio*; greyed
  and "Paused" when paused), **the radio** itself (the knob and the four
  preset buttons, drawn like the real one), the sleep timer (on the phone
  remote its key fills with the time left, counting down, while it runs) and what's been
  on air.
- **Find** — one search over **artists and your themes** (*Play* a theme),
  **albums** (*Play* start to finish, or *With the DJ*), **songs** (*Play
  next*) and **internet stations** (your saved ones and the whole directory:
  *Play*, *Save*), narrowed with Everything / Artists / Albums / Songs /
  Stations. With nothing typed: tiles for Sleep Radio (everything, your lists,
  the artist playing) and your saved stations, and what's coming up.
- **Settings** — a list grouped as Sound, The show, Music and The radio, each
  row showing what it's set to now; a row opens that setting's own page. Rows
  that need a speaker only appear when the station has one.

It works with no internet (system fonts, nothing loaded from elsewhere).

**Password (optional).** Off to start with; set, change or remove it under
Settings → Password. Other phones and computers then get a login screen, and
stay logged in for 30 days (changing or removing the password logs them all
out). It's kept as a salted PBKDF2 hash in the config (`web_password`), never
in the settings backup file. The radio itself (127.0.0.1) never needs it, so
it can always be reset over ssh: `python3 -m sleepradiopi.config.auth clear`
(`sleepradio-password clear` on the appliance image), or `set` to choose a
new one. The change is picked up at once.

The cards:

- **The radio** — the top of the radio drawn as it is: the blue **knob** at
  the back and the four silver **preset buttons** along the front edge, each
  labelled with what it plays (the one playing glows), over the front face's
  grilles and lettering. The knob works like the real one: drag it round (or
  − / +, the mouse wheel, arrow keys) for volume, over a 7-to-5 o'clock sweep;
  **tap it to pause or play** (it greys out when paused). With no speaker of
  its own, a tap starts or stops listening in the browser. The sleep timer
  sits under it.

- **Now playing** with a progress bar, what's next, **⏮ Back** and **Skip**.
  Back works like a CD player: more than 5 seconds into a song it starts it
  again, sooner it goes to the one before (and then the one cut short plays
  again), with no DJ in between; while the DJ talks it replays the song that
  just ended. In an album or On demand it steps back a track. Not on stations,
  books or podcasts (they have ⏪ 1 min). **＋** adds the song on air to a
  playlist.
- **Listen here** (only when *Listen in a browser* is on, under Settings →
  Sound; off by default): an MP3 stream of the same show in the browser. Off,
  no encoder runs (it costs a Zero 2 W CPU all the time), `/stream` answers
  404, and the stream output only paces the show to real time. Without a
  speaker it's always on.
- **Play next** — search the library (every word must match the title,
  artist or album) and pick a song: it plays after the current one, and the
  DJ introduces it (the gap's talk is re-worded; a time check already worded
  is kept). Several requests play in order; one made during a gap plays
  after the song the DJ has just introduced; off air the next show opens
  with it. Requests play on any theme. The search finds
  **albums and folders** too (one per folder, in file order, matched on the
  tags and the folder's name), each with the same two buttons as everywhere:
  **Play now** plays it start to finish instead of the show, with no DJ, and
  back to the show at the end; **Play next** queues it after the song
  playing — from the music, the DJ introduces it ("an album all the way
  through: Rubber Soul, by The Beatles…"), then it's straight on like a
  record, with no talk, jingles or news between tracks, and a
  back-announcement at the end. *Stop album* goes back to the usual mix
  after the song playing.
- **Playlists** (Find → Playlists) — your own lists of songs, from the music
  or On demand: make one, press *Add songs*, then **＋** on songs in Find, on
  albums and folders (search or Browse), or beside Skip for the song on air;
  in the playlist, move songs up or down, take them out, rename or delete it.
  **Play** or **Shuffle** starts it at once, **straight through like an album:
  no DJ, jingles or news** (those are Theme Radio's), then back to the show.
  Skip and Back step through it; **Stop playlist** lets the song playing
  finish. A song whose loudness hasn't been measured yet (a whole decode,
  tens of seconds for a long track on a Zero) doesn't hold it up: after
  1.5 s it plays as it is, and the measurement is kept for next time
  (`SOURCE_SCAN_WAIT_S`; albums too). A programme's music block plays the same way. A new playlist on the
  desktop opens with its name ready to type; the name box in its window
  renames it, and buttons and programmes that play it follow. A preset button
  can hold one, in order or shuffled. A song whose file has gone is skipped. Kept in the settings (`playlists`), so *Save settings* has them
  (`broadcast/playlists.py`, `Station.play_playlist`).
- **The phone remote** (`web/remote.html`, served at `/`), styled as the
  desktop's radio but big, for eyes that aren't what they were, all on one
  screen with no scrolling. The top fifth at most is the radio's amber dial
  with **one line of large scrolling text** -- what's on (song and artist, or
  station) -- and its needle following the song. The rest is the cream case
  with the radio's silver keys (Play/Pause is the blue knob; Sleep and Noise
  get the amber ring when on), CD-player style: a thick
  **position bar** (drag it), always there so nothing moves, greyed out when
  there's nothing to move through (a station, the DJ, a jingle); **⏮ Play/Pause ⏭** -- a tap on ⏭ is the next song, held it fast-
  forwards (faster the longer it's held), and ⏮ the same backwards (a tap:
  the start, or the one before; in a book or podcast a tap is half a minute);
  volume − / the number / +; **Sleep 30 min** (tap again: off; it shows the
  minutes left) and **Noise** on/off. *Desktop* in the menu bar has the rest.
  (The four buttons are on the radio itself.) It goes dark at night by the
  clock (the buttons' *Night from* / *Day from* times, 21:00-07:00 unless
  changed) and while the radio uses its Night buttons. A computer opening `/` goes to
  the desktop. On the radio's own network (first set-up, or after a Wi-Fi
  reset) `/` is a **Wi-Fi set-up** screen instead: networks nearby, tap one,
  its password, Join (or type a hidden network's name); phones checking for
  internet there are sent to it. It uses no web fonts, so it works with no
  internet.
- **The classic page is retired** (2026-10-01): everything it had is on the
  desktop (the speaker analyser hands its results to the desktop's Speakers
  window; Stations, Test sounds and Listen in a browser are native windows),
  and the phone has the remote. `/classic` goes to the desktop.
- **The desktop** (`http://<radio>/desktop`, `web/desktop.html`) — the
  interface for a computer: opening the radio's address on a wide screen with a
  mouse goes straight to it (this page stays for phones and tablets; the
  desktop's *Classic page* link keeps you here, and this page's *Desktop* link
  goes back). A menu bar;
  icons for Music, On demand, Audiobooks, Podcasts, Stations, Playlists,
  Programmes, Theme radio, Actions and Jingles (folders load from `/api/browse` as you open
  them); windows you move and resize; every folder window shows its things as
  **icons or a list** (the switch in its toolbar; the list has Name, Details,
  Size and Kind columns (`/api/browse` gives each folder's and track's
  `bytes`), and rows drag, drop and open like icons; click a column
  heading to sort by it, again to reverse, a third time for the folder's own
  order (the icons follow the same sort, and the window's footer says when
  one is on); view and sort are kept per folder
  in the browser, and a music or On demand folder you haven't chosen for
  looks like the one it's in); **windows remember** the size and place you
  give them, in this browser (each window its own, and each kind its size
  for ones not opened yet; `srd.geom`); **pick several things** as on a Mac
  (Ctrl/Cmd-click one more or one less, Shift-click a run, drag a box over
  empty space, Ctrl+A all in the front window) and drag them together: into
  a folder (moved), onto a playlist (added), to the Trash (files: one
  question for them all; Delete does it too), or onto the radio's dial, which
  makes them an **"On the fly" playlist** (songs, albums and folders, in the
  order picked; made again each time, kept in Playlists) and plays it;
  **the radio on the desktop** showing
  what's on air (polled every 2.5 s), with **Back** (like a CD player) and **Skip** keys under the dial (pause is the knob): drop anything on its dial to play it (a theme, or a button for one, takes over at once, like turning the dial: the song playing stops and the new station opens with its welcome if it's made, else one of its short jingles, else its music -- it used to wait for the song to end; music played from the desktop -- a song, an album, a folder, a playlist, an "On the fly" one -- plays **on its own, with no DJ or jingles, and then the radio pauses**; an artist's folder plays their songs shuffled, once each; the knob then plays the theme again. Buttons keep going back to the theme),
  on one of its buttons to keep it there (including a **message**, a **jingle** or a **birthday** — said or played over what's on — an **action** from the Actions folder: the time, the pips, the news, the address, noise on/off, DJ on/off; and a **sleep time** from the Sleep timer folder (in Actions; a line under the radio's knob shows the sleep timer: faint when it's off, lit with the minutes left while it counts down): 5, 10, 15, 30, 45, 60 or 90 minutes, each a thing -- double-click one, or drop it on the radio, to start it now (again: off), or drop it on a button, the knob's folder or a programme; or pick from each button's *Change…* list in the Buttons window), a **☀ Day / ☾ Night** switch above them shows either set, and dropping on a button programmes the set shown without swapping the radio's (*Use it now* swaps), scroll the knob for the volume,
  click it to pause. Programmes are built in their window: drop things on the
  timeline for new blocks or on a block to add to it, drag a block to move it
  or its right edge to change its length, and set its rule, order, start time,
  days, what fills the gaps and what happens after; every block has a start
  time you can type, and dragging a block along the timeline moves it in time
  (the order follows). The timeline covers the **whole day**: a day strip above
  it shows where the programme's blocks are (click or drag it to move along),
  *Show* zooms to the programme, 1, 3, 12 or 24 hours (or Ctrl+scroll), the
  wheel scrolls along the day, a block dragged to an edge scrolls on, and a
  second click on a chosen block opens the keys to set its start time (every time of day on the page is set the same way: click it for big up and down keys, hours and minutes in fives, Shift for single minutes, the mouse wheel too; a length has a minus and a plus round it); *＋ Moment* and the block's *Say it / Time check / The
  news / Sleep in 30 minutes* add moments (any sleep time can be dragged in from its folder); drag a sticky note or a jingle in too.
  They're saved on the radio. It works like a Mac's desktop throughout: **Escape**
  closes the front window, **Delete** puts the chosen thing in the Trash, the
  **arrow keys** move around a folder and Enter opens; a delete that can be taken
  back (a playlist, a programme, a message, a birthday, a theme, a station, a
  block) happens at once with **Undo** on its message, and only deleting files
  (or unfollowing a podcast) asks first, with Cancel as the default; double-click
  a **jingle** to hear it or an **action** to do it now (also POST /api/instant);
  what's playing wears a small level-bars badge wherever its icon is; windows
  that were open come back after a reload. The menu bar's **New** menu makes anything: a
  programme, playlist, message, birthday, artist list, folder, station or
  podcast. Dropping a podcast **episode** on a button keeps the podcast there,
  starting from that episode. Drop songs, albums
  or folders on a playlist; the Trash deletes playlists and programmes (asks
  first) or takes shortcuts off the desktop. Settings: click the part of the
  radio they affect (the speakers, the knob, the buttons, its name) or turn it
  round (**Settings on the back**): each has its own window reading and
  writing the radio — Speakers (knob, stereo/mono, EQ, low cut, test sounds),
  the DJ (on/off, voice, how often, hooks, jingles, speeds, the news, the
  power-on chime), Noise, Voices, Wi-Fi (join, forget, its own
  network), This radio (name, case, password, listening in a browser),
  Buttons (and the day and night sets), Updates, Save & load, Power.
  **Find a setting**: the box at the top of the back (the menu bar's
  Settings puts you in it) lists every setting whose name, section or help
  has the words typed (a few other words count too: "dark" finds the night
  set, "auto" the clock swap). The words come from the settings windows
  themselves, built once out of sight from the radio's answers, so a new
  setting is found as soon as it is in its window. Enter, or a click, opens
  that window and points at the setting: an outline, an arrow and a slow
  pulse for a few seconds.
  **There's always a theme called Default** (`profiles.DEFAULT`; it can't be
  renamed or deleted): all my music (`"all": true`) unless given artists,
  first in Themes. The DJ calls it "Default Radio", a station like any
  other (`profiles.station_name`). Its jingles are the start-up ones, and
  fill gaps, when the theme playing has none of its own. Going "back" (after a station, an album,
  artist radio, a programme ending) is the theme last played, else Default
  (`Station._fallback_theme`). `main.ensure_default_theme` makes it (the
  "Sleep Radio" theme of all my music made earlier became it, jingles folder,
  buttons and programmes too) and gives it any message with no theme.
  **Messages belong to a theme**, only read while it plays.
  **A theme is a folder of its own things** (the desktop's **Themes**
  folder holds them; the radio's back has Themes too): it opens like any
  folder — its name (renaming it takes everything of its own along), ▶ Play,
  and **Artists** (shortcuts: drag an artist's folder, an album or a song in
  from Music, onto the theme or its Artists; to the Trash: off the theme; or
  all my music), **Jingles** (its own; upload or drop files in), **Messages**
  (its own; New message there, or drag a note in from another theme's) and
  **Settings**:
  how much the DJ talks, time checks, the news, how often jingles play and
  70s hooks — **each theme its own full set**, no master settings
  (`profiles.THEME_SETTINGS`, kept in the theme as `"settings"`; a new theme
  starts with Default's, `Station.complete_settings`; the phone's DJ page changes the playing theme's). The DJ window
  on the radio's back keeps the whole radio's: DJ on/off (buttons and
  programmes switch it), the voice, speaking and news speeds, the chime.
  **Renaming a theme** (`POST /api/profiles/rename {"old", "new"}`) takes its
  things with it: its jingles folder, its messages, buttons and programme
  blocks that play it, and the station if it's playing.
  **Messages** are objects: the desktop's sticky note opens a folder of notes
  (all of them), each with its own window — the words, **which station**
  (every station, or one theme's only; a theme's Messages folder shows its
  own, and its New message makes one for it), and **when it's said**: with the
  others in turn (every N minutes in the day's hours), or **at set times**;
  **on chosen days**; **once a year on a date** (e.g. Happy Christmas on 25
  December); **until** a date; paused. Hear it now, delete (or drag it to the
  Trash), drag it into a programme, or drop it on the radio to hear it. *When
  they're read…* holds the shared settings. **Birthdays** are objects too: the
  calendar opens a folder of people, soonest first (today's glows), each with
  a window (name, day, month, year for their age, hear the wish); New
  birthday, the Trash, or drop one on the radio to hear the wish. **Themes**
  (sets of artists, once called artist lists) each open their own window (rename, add and take off artists, play,
  delete). **Voices** is a folder: double-click one to make it the DJ's (the
  radio restarts), drop a voice archive on it to install it. A programme's
  window has **▶ Play now** and **Arm**: armed, it starts by itself at the time
  beside it — **once** (today, or tomorrow if that time's gone; it disarms
  itself after), unless its repeat says **every day**, **weekdays**,
  **weekends** or **chosen days**. A line says what will happen ("Armed:
  starts today at 10:00 · in 20 min", "Playing since 15:06"), kept up to date;
  while it plays, the blocks show their real times. Several programmes can be
  armed (e.g. 10:00–11:00 and 21:00–23:00); arming one that **overlaps**
  another asks first, and if two do overlap the **later start takes over**.
  The **Schedule** window (menu bar) shows the next 7 days of armed programmes
  on 24-hour lines (overlaps outlined red, chained ones after them); the menu
  bar says what's next or playing, and programme icons show ⏰ armed once, ↻
  repeats, ● playing. A chained programme whose first block is *at* a later
  time waits (with its gaps' choice: silence, the show, something) until then.
  **Programme mode** (a switch on the radio and in the Schedule window;
  setting `programme_mode`) makes it an alarm clock: quiet unless a programme
  is on — silent between programmes and at power-on, armed programmes wake
  it, gaps are silent, and when a programme ends (unless it chains on or
  repeats) it goes quiet again. The knob or Play still plays as usual.
  Each programme can **wake the radio if it's paused** (🔔, the default: an
  alarm) or not (🔕: if you've paused the radio when it's due, the pause wins
  and that start is skipped). Pausing during a programme keeps it paused for
  the rest of that programme; the next armed 🔔 programme wakes it. A programme can also repeat **every 15 minutes, 30
  minutes or hour**, from its time until a last time each day. The **pips**
  (five short and a long one on the minute) and **the time, spoken** are items
  too — made a minute ahead (the voice is slow on a Zero), then played on the
  dot — so a programme of just those, repeating every 15 minutes from 08:00 to
  21:00, is a talking clock. A programme of only moments plays over whatever's
  on (it never stops another programme, and can't clash with one); its
  moments all happen at each of its starts, and the timeline shows them there.
  Anything
  a button can do goes in a programme too. **Noise** and **the DJ** go in as
  **switches**: dropped on a programme, each is a bar in its own lane under the
  running order (dropped on a block, it covers that block). Drag the bar to
  move it, or drag either end to stretch it. It switches **on at the bar's
  start and off at its end**, whatever it was before, beside the blocks rather
  than taking a turn (the noise can run over two albums). A programme of only
  switches (noise 22:00-07:00) plays over whatever's on, and **starts when its
  first bar does** (move the bar and the programme's time follows; its window
  says "Armed: noise on 22:00 → 07:00 · today only", fades the *then* and
  *gaps* choices it doesn't use, and it doesn't end programme mode's quiet). In
  a programme with blocks a bar can't start before the programme does. A
  dashed amber line marks **midnight** on the timeline, with the next day's
  name. A bar that has
  started runs to its end even if something else is chosen; one not yet
  started is dropped. *■ Stop* switches them off at once. An open desktop
  page reloads itself when the radio has been updated with a new one. (Older programmes'
  *Noise on*/*DJ off* moments still work as before.) A sleep timer already
  counting down is left alone, and a programme dropped onto another plays
  next (its *then*). Stations and podcasts are found
  and followed from their windows (*Find a station*, *Follow a podcast*) and
  forgotten by dragging to the Trash. **Jingles** is a folder of its own
  (upload, download, delete) and **Artist lists** an editor (make a list with
  its first artist, add and take off artists, play it, delete it). Open windows ask
  the radio again every 20 s (and when you come back to the tab or close a
  setting), so changes made elsewhere show up. Your icon layout and the
  look are kept in the browser. **The look** is the menu at the top right:
  *Follow the radio* (light by day, dark at night), Light, Dark, **Walnut**
  (a wooden radio, brass and cream), **Seaside** (1950s mint and coral),
  **Newsprint** (ink on paper), **Bold** (black, white and yellow: the easiest
  to read), **Bedside** (nearly black, dim amber, for the night) and
  **Phosphor** (an old green screen). Only colours, materials and lettering
  change, never where things are. Each is a full set of the same tokens at the
  top of `web/desktop.html`; `tests/test_page_ids.py` checks that none is
  missing and that its words stand out by light and dark. The phone's page
  has light and dark only. **The media manager is built in**: in Music,
  On demand and Audiobooks windows, *Upload…* / *Upload a folder…* or drop
  files and whole folders from your computer (one at a time, with progress);
  ***Sync a folder…*** brings a folder of the radio's up to date from one
  on your computer in one go -- choose your whole music folder in the Music
  window and only what's new or changed is sent, what's already there is
  left, and what's gone from the computer is taken off the radio if you
  tick the box (it tells you how many of each before it starts);
  *New folder*; *Download* (a file, or a folder as a zip); **drag a folder,
  album or song onto another folder to move it** (Music → On demand takes it
  out of the show) — playlists, programmes and buttons that pointed at it
  follow it; drag to the Trash to delete for good (asks first). Dropping music
  into a programme asks the radio for its **real running time** (read from the
  files, `POST /api/lengths`), so the timeline is right.
- **Programmes** — a running order the radio plays **by itself**, with no
  browser open (`broadcast/programmes.py`, a `Scheduler` ticking once a
  second). Each block holds things (albums, tracks, folders, playlists,
  stations, audiobooks, podcast episodes, the show or an artist list) and a
  rule: **for** so many minutes, **until** a clock time, **until it ends**, or
  **at** a clock time sharp (the block before plays on until then and one still
  playing is cut off: the news at 13:00; too early, the show fills in). In
  order or shuffled. Blocks can also be **moments**: a message the DJ says, a
  jingle, or an action (a time check, the news now, a sleep time), done at
  their time over what's playing, then on. **In the gaps** (before an "at"
  block, or an empty block): the show, silence, or something you choose.
  After the last block: back to the show, stop, fade out and pause, start
  again, leave what's playing, or **play another programme** (chained). Or a programme can be one that **starts when you start it** (the window's *starts at a time / starts when I start it*): a routine for a button, with no time of day -- its times are counted from the moment it's started (+0:30 is half an hour in; a block "at" or "until" a time means that long after the start), and it never starts by itself. A programme can **start by itself** at its start time
  on chosen days (and plays even if the radio was paused). Blocks use what the
  radio already does, so the DJ follows its setting: music goes through the
  show's queue (the DJ as set); a station, book, episode or a single On demand
  folder plays alone, no DJ. Choosing something else stops the programme. A
  preset button can hold one; *Coming up* shows it with **Stop programme**.
  Made and edited on the new desktop page (coming: see the roadmap), or
  through `POST /api/programmes`.
- **Browse** (Find → *Albums and folders*, or *On demand*) — everything
  playable without typing: **Albums A–Z** (named from the tags) or
  **Folders**, the libraries exactly as they are on the radio, with a
  breadcrumb to step back out — for anything untagged or laid out its own
  way. A folder with tracks has *Play now* / *Play next*; a folder of
  folders (a box set's CDs, a series' episodes) has **Play all** / *Play all
  next*, everything under it in path order. **Tap an album or folder's name**
  (in Browse, A–Z or the search) to see its tracks, each with **Play** (just
  that track now: from the music, it cuts into the show and the show carries
  on, the DJ as set; from On demand, on its own with no DJ, then the show),
  **From here** (the album from that track to the end, no DJ) and **＋** (into
  a playlist) (`Station.browse`, `Station.play_track`).
- **On demand** (`/media/ondemand`) — a second library for anything to pick
  and play yourself but **never in the show**: storms, old radio shows, long
  classical pieces, your own recordings. Any layout: each folder is shown by
  its own name (the tags are used only where they give an album name). It's
  not in the show's mix, artist radio, lists or the song search; only in
  Browse and the album search. **Anything in it can remember its place, like
  an audiobook** (the desktop's *Remember its place*, on a file or a folder in
  its window; off as it comes, so a piece starts from the beginning each time):
  it's then played exactly as a book is -- from where it was left, a minute
  back after the sleep timer, the knob seeking by the minute, the radio
  pausing at its end -- a folder as one book, its files the chapters in order
  (`KeptLibrary` in `playback/audiobooks.py`; the list is the `ondemand_keep`
  setting, the places are kept with the books'). A button holding it carries
  on from its place too.
- **Tags** — the names inside the files can be changed from the desktop page
  (*Info…* in a Music or On demand window): a track's title, artist, album and
  number, or the artist and album of every track in a folder at once, and the
  folder's own name. Useful where they're long, wrong, or in letters the DJ
  can't say. The file is copied, the tags written to the copy and the copy
  swapped in, so a power cut can't leave half a song; mp3, m4a, m4b, flac, ogg
  and opus (a wav has none). What a file's tags were before the first change is
  kept on the radio (`original-tags.json`), and *Put it back as it came*
  restores them. Buttons, playlists and programmes point at files, so they're
  untouched; their labels show the new names. **Themes choose songs by the
  artist's name**, so when a song in the music gets a new artist, every theme
  that played the old name plays the new one too, and the old name leaves the
  themes once no song has it (`Station.follow_artist`, `retire_artists`).
  On demand **always plays with no DJ**: *Play now*
  starts it, and *Play next* waits for the song (or album) playing to end,
  then plays it straight through (`Station.play_next`); with a station, book
  or podcast on, or the radio off, it's simply chosen. A preset button can
  hold one (`root`, `deep` in the preset). Fill it under Settings → Media
  library → *On demand*.
- **Media library** (Settings → Media library) — browse the music, jingles,
  audiobooks and On demand folders on the radio, **add files or a whole folder**
  (e.g. an album, keeping its Disc 1 / Disc 2 folders and cover pictures),
  make folders, and **delete** files or folders (with a confirmation; no
  undo). Uploads go one file at a time with a progress bar, to a hidden
  `.part` file then renamed into place, so a dropped connection never leaves
  half a song; a file that's already there is skipped, and a different one of
  the same name is kept as "… (2)". Up to 1 GB a file, keeping 200 MB free.
  For a sync (`GET /api/media/tree?kind=&path=`: every file under a folder
  with its size, in one answer; `&replace=1` on an upload: a different file
  of that name gives way to the new one; `"prune": true` on a delete: the
  folders it leaves empty go too) the page compares the folder chosen with
  the radio's by name and size -- nothing is read to compare them -- takes
  away first (it makes the room), then sends. Any computer with a browser
  can do it; over a Zero's Wi-Fi a first full library takes hours, where a
  card reader and `scripts/provision-media.sh` take minutes, but keeping
  one up to date afterwards is quick.
  `/media` stays read-only (power-cut safe) except while you're changing
  things: the station asks the root helper `media-rw-watch` for it (a lease
  in `/run/sleepradiopi/media-rw`) and it goes read-only again ~2 minutes
  after the last change, or at once when you leave the page. The library is
  then rescanned while it plays (only new files' tags are read); songs lined
  up whose files were deleted are dropped (`media.py`,
  `Station.reload_library`).
- **Buttons** (the Radio tab; *Change what the buttons play*, or Settings →
  The radio's buttons, opens a panel to change them) — the four preset
  buttons on the case (`io/presets.py`), like a car radio's. A press plays
  what the button holds: the show (all artists, an artist or a list), an
  internet station, an album straight through, or **one track on its own**
  (a long piece from On demand, say: drag the track onto the button; when it
  ends the radio pauses). Or an action: *Say the
  time*, *The news now* (the latest top stories, made on the spot — about a
  minute on a Zero), a *sleep time* (5 to 90 minutes, each its own thing: again to cancel,
  another time's button switches to that time, and once the timer has run out
  and paused the radio a press plays it again and starts the countdown afresh:
  dozed off, woke up, another go) or *Say the
  address*. A button only ever plays: **pausing is the knob's job**, and a
  long press is just a press (buttons are set from the page, so one held too
  long can't wipe what's on it). Wired as GPIO keys (KEY_1–KEY_4,
  config.txt), read alongside the knob.
  **Steps**: a button can hold up to six things (`MAX_STEPS`), stepped
  through by pressing it again, round and round — stations on one button,
  podcasts on the next, audiobooks on a third. A button with steps waits
  `STEP_SETTLE_S` (0.8 s) after its last press before playing, so stepping
  past a book or a podcast doesn't tune it or move its place; then it says
  the step's name, or gives one pip for step one, two for step two...
  **The names are made ahead of time** (`io/button_names.py`): when the
  buttons change, the names of steps on buttons with more than one are made
  in the background, one at a time once the show is on air, and kept as
  small raw files in `~/.cache/sleepradiopi/buttons` (named by a hash of
  the voice, its speed and volume, and the words) — so a press only plays a
  file, with no speech to make and no wait. A name not made yet (or made
  for another voice: they're made again) gives the pips that once; with the
  DJ off it's always pips. Files for names no longer on a button are
  deleted. `GET /api/buttons` has `named` on each such step. **The name is
  heard at once**, even while what the button tuned to is still starting (a
  book seeking to its place, a station connecting): a clip is played by the
  speaker's pump thread whenever the show hasn't written for `SHOW_STALL_S`
  (0.25 s), and by the show's own writes otherwise (`audio/speaker.py`).
  The next press means the step after the one that's playing; coming back
  to a button from something else, the step it was last on (remembered until
  a restart). An action in the steps is done and stepped past: within 30 s
  (`STEP_RESET_S`) the next press goes on to the one after it. A second
  press within 0.15 s is a switch bounce and ignored (`PRESS_GUARD_S`).
  On the desktop there's a **Buttons folder** with **a folder for each
  button**, four for the day set and four for the night set (blue): dropping
  something on a button — on the radio's front, on its folder, or into its
  open window — adds it as the next step (dropped on a row: at that place).
  Open one (double-click its folder, or click the name under its key on the
  radio; *What the buttons play…* opens the Buttons folder) to see what's on it: drag a row up or down to change the order, to
  the Trash to take it off (with Undo), or onto another button to put it
  there too; *▶ Press it*, a ▶ on each row to play that step now, and *＋
  What's playing*. Dragged below the last row, a step goes to the end; **a button's folder
  dragged onto another button swaps what they hold**. A button's folder dragged to the Trash empties it.
  **Noise** is a folder too: each colour is a thing (`{"kind": "noise",
  "colour"}`, an instant like the actions) — double-click it to switch that
  colour on over what's playing (again: off), or drag it onto a button; on a
  button, a press switches that colour on, and off if it's the one that's on.
  Two more folders hold one thing each (`SLOTS` in `io/presets.py`, saved
  as the settings `knob_long` and `power_on`): **Hold the knob** — what a
  3-second hold of the knob does (empty: a press, pause or play; the
  address is the knob's twist) — and **When switched on** — what the radio plays when it's
  powered (something that plays, not an action; empty: what was on last;
  not used in programme mode).
  **Backups** is a folder of saved settings kept on the radio itself
  (`config/backup.py` `Store`: `backups/<name>.json` beside `config.json`,
  up to 30): *Save the settings now* (with a name, or the date and time),
  *Upload…* a settings file from the PC, *Download* one; drag one onto the
  radio (or double-click it) to load it — the settings as they were are
  kept first as *Before the last load*, so a load can be undone — or to the
  Trash to delete it. **Voices** is on the desktop too: a voice dragged
  onto **The DJ** becomes his voice (the radio restarts: only one voice
  fits in a Zero's memory, which is also why the news can't have a voice
  of its own there).
  **Speaker sounds** keeps speaker set-ups as things (the setting
  `speaker_sounds`: `[{"name", "eq", "highpass", "mono"}]`, up to 20): *Save
  the sound as it is now* under a name; drag one onto the radio's speaker
  grilles (or double-click it) and it's heard at once; to the Trash to
  delete it (with Undo). The sliders stay in the Speakers window.
  **Wi-Fi networks** shows the networks the radio knows (saved ones, and
  the ones put on the card): drag a saved one to the Trash to forget it;
  joining a new one still needs its password, in the Wi-Fi window.
  **Night buttons in a programme**: the switches' lane takes a third kind,
  `"night"` (drag *Day / night buttons* from Actions onto a programme): the
  night set of buttons is in use for the bar's stretch, then the day set,
  swapped quietly. The *Day / night buttons* action can go on a button too
  (it swaps the sets, with the three notes). The buttons' own timetable
  (*Swap by the clock*) is still there.
  The ones that set the radio up live in one **Radio** folder on the desktop
  (Buttons, Hold the knob, When switched on, Speaker sounds, Voices, Wi-Fi
  networks, Backups); what can go on a button is in **Actions**, with the
  **Sleep timer** and **Noise** folders (the times, and Noise on/off with the
  colours) inside it. So the desktop itself has the media folders, Actions and
  Radio; any of them dragged onto the desktop leaves a shortcut there. (The Buttons window
  on the radio's back keeps only the day and night sets and their
  timetable. The phone remote has none of this: it's a remote control.) The key on the radio's front shows a small
  counter (3, or 2/3 while step two plays). With one thing on a button
  nothing changes: no wait, no pips, saved as before. The cathedral's
  selector can't be pressed again, so it plays a position's first step.
- **Noise** (the Radio tab's Noise toggle, Settings → Noise, or a preset button
  set to *Noise on/off*) — coloured noise to sleep to, as in the SleepRadio app:
  White, Pink, Brown, Deep brown, Blue, Violet, or Ambient (pink with a slow
  swell), each at the music's loudness (`audio/noise.py`: FFT-shaped blocks,
  overlapped so it never repeats, fading in when switched on). It plays **on top
  of whatever's on** -- the show, a station, an album or a book -- set against it
  by a **balance** (the middle = both at full level; towards one side turns the
  other down). The **sleep timer fades and pauses the programme, not the
  noise**, and a knob pause only pauses the programme: the noise stays on until
  it's switched off (a small pump thread feeds the speaker while the programme
  is paused). Only on the radio's own speakers (not the browser stream).
  Remembered over a restart (`noise_on`, `noise_kind`, `noise_mix`).
- **Audiobooks** (Find, and the Radio tab while one plays) — books go in their
  own folder, next to the music (`/media/audiobooks` on the radio; upload them
  in the desktop's Audiobooks window: *Upload a book…* for a file, *Upload a folder of
  chapters…* for a book in chapters, or drop either on the window): a folder of mp3s or m4as is one book
  (its chapters in file order, CD1/CD2 sub-folders included), and a single
  `.m4b`, `.m4a` or `.mp3` is a book too, an m4b's or m4a's chapter markers becoming its chapters.
  A book plays **instead of the show, with nothing from the DJ** (no links,
  jingles or news), and **every book remembers its place**: saved every 30 s
  and on pause, the sleep timer, switching to something else, restarts and
  power cuts (`~/.local/state/sleepradiopi/book-positions.json`). While one
  plays, the dial window shows the book and chapter, a bar for the whole book
  (tap it to jump), the time gone and left, and **⏪ 1 min · ⏯ · 1 min ⏩**. A
  pause picks up a few seconds back; **after the sleep timer, a minute back**
  (you'd dozed off during the fade). At the end of a book the radio **pauses**
  rather than going back to the show, and next time the book starts again.
  Find shows your books (the most recently heard first, with how far through
  each is) and searches them; a preset button can hold one (one press
  carries on). Chapter lists are cached (`~/.cache/sleepradiopi/books.json`):
  reading a long m4b takes a Zero a while the first time
  (`playback/audiobooks.py`, `Station._run_book`). **A long MP3 resumes at
  once**: ffmpeg's `-ss` into an MP3 with no table of contents reads every
  frame up to the place (on a Zero, 2-6 s three hours into a book). So each
  MP3 over 20 MB gets an index (`audio/mp3index.py`): after the books are
  read, a low-priority process of its own scans its frame headers once and
  keeps the byte where every ~10 s starts (`~/.cache/sleepradiopi/mp3index`,
  named by a hash of the path, size and time). `pcm.decode` then starts more
  than a minute in from the entry a second or more before the place
  (`-skip_initial_bytes`, `-ss` for the rest; within ~25 ms of ffmpeg's own
  seek) -- for books, On demand, a song or episode resumed, and the knob's
  press-and-turn. Until a file's index is made it seeks the old way.
- **Ebooks** (the Ebooks folder, `/media/ebooks`): `playback/ebooks.py` reads epub, Gutenberg text and html
  into chapters and sentences (abbreviations spoken in full so the voice worker doesn't split "Mr. Bennet",
  footnote marks / captions / licence dropped) with an estimated millisecond position per sentence, and
  `EbookView` makes one look like a book to the station (keys start `@ebook/`, so places, seek, presets and
  `/api/books/play` all work). `playback/reader.py` keeps a 45 s buffer of speech made ahead by the voice worker
  (`tts/worker.py`, sentence by sentence, in the `ebook_voice` (default STOCK; `ebook_speed` 0.85, `ebook_pause` 1.0): `use_voice()`
  switches the worker for the book and back afterwards); `station._run_ebook` plays it. **Flite voices** (`tts/flite.py`,
  `ebook_voice` = `flite-awb` / `flite-rms` / `flite-slt`, ebooks only: `Station.ebook_voices()` lists them, `voices()` (the
  DJ's) never does): one `flite -voice X --setf duration_stretch=S -t TEXT -o /dev/stdout` process per sentence (text as
  one argument, no shell; `-f -` with a pipe hangs), WAV read back from the pipe; `FliteTts.synth(voice, text, stretch)` has
  the worker's face so `Reader` is unchanged. Pace is `ebook_pace` (`slow` / `medium` / `normal` / `fast` = 150 / 175 / 200 /
  230 wpm; `flite.stretch()` divides each voice's natural wpm (awb 221, rms 190, slt 230) by the target). Measured on a
  Zero 2 W 2026-11-03: 7.2-7.3x real time, peak 21-23 MB, against stock Piper x1.4 at 245 MB (and its voice drifting
  between clauses: pitch sd 1.37 semitones for 12-word clauses vs 1.05 for a paragraph). The neural worker is not touched
  while a Flite voice reads. The image enables Buildroot's `flite` package (`BR2_PACKAGE_FLITE=y`); a build without it
  (`flite.available()` false) hides the voices and falls back to the stock voice. Measured on a Zero 2 W: 20 minutes, no underruns, worker
  at most 248 MB.
- **Ebooks need memory** (`playback/ebooks.enabled`, `Station.ebooks_on`): the voice worker is 150-260 MB beside a
  station of 60-200 MB, so on a Pi Zero 2 W (MemTotal ~478 MB) the radio ran out of memory and the kernel killed the
  station (2026-11-02, twice in five minutes, swap full). Setting `ebooks`: `auto` (default: on when MemTotal is at least
  800 MB, i.e. a Pi 3 or better), `on`, `off`. Off: the page hides the Ebooks folder (`/api/status` carries `ebooks`),
  `/api/ebooks` says `enabled: false`, the search and download refuse, an ebook can't be played (a saved source of that kind
  is dropped) and the folder isn't scanned. The voice worker also sets its own `oom_score_adj` to 800, so if memory
  does run out it is the worker that is killed (a line reloaded), not the station.
- **Find an ebook** (Ebooks → Find an ebook...) -- Project Gutenberg's catalogue search (`playback/gutenberg.py`: its OPDS
  feed, 25 a page) and a download into the Ebooks folder (`playback/ebookdl.py`): `pg<number>.txt` (or `.epub` where
  there is no text), through `MediaLibrary.receive()` like an upload. A connection that ends early carries on where it
  stopped (`bookdl.resumable_read`, shared with the LibriVox download). It asks the server the size first; a book over 3 MB
  (`LARGE_BYTES`: a collected works) is only fetched once the page says again with `confirm`. Progress is the same corner pill
  as a LibriVox download's.
- **LibriVox books** (Audiobooks → Find a LibriVox book) — public-domain audiobooks from
  LibriVox's free feed (`playback/librivox.py`). A followed book is stored as a podcast
  whose address is `librivox:<id>` and whose chapters are its episodes (chapter 1 the
  oldest), so podcasts.py does the following, the cached part list, each part's place,
  presets and playing on; the desktop lists them in Audiobooks, first part first.
  Title search is a prefix match (the feed's `title=` is exact, so the radio sends `^`);
  author search matches the surname; genre is not offered (the feed's genre search is
  unreliable). Streams from archive.org with HTTP Range, so it needs Wi-Fi.
  *Download for offline* (`playback/bookdl.py`) saves it as an ordinary folder book in Audiobooks
  (`001 - <chapter>.mp3` ...) through `MediaLibrary.receive()`, so it needs no Wi-Fi to play.
- **Podcasts** (Find → Podcasts) — search the iTunes podcast directory (as the
  Android app does) or paste a feed's address, and **follow** a show (up to 50,
  kept in the settings as `podcasts`). Each show's episode list (the newest
  200) is fetched when you look and every 3 hours, and saved on the radio
  (`~/.cache/sleepradiopi/podcasts/`), so it's there offline. An episode plays
  **like an audiobook**: instead of the show, nothing from the DJ, its place
  remembered in the same file (a minute back after the sleep timer), with the
  same bar and **1 min** back / forward; within a minute of the end counts as
  heard, and **Heard / Unheard** marks one by hand. Episodes stream (https via
  Python, like the stations); starting part-way through an mp3 asks the server
  for just the rest (an HTTP Range), and a dropped connection picks up where it
  was. **A run on a button**: *On button…* beside any episode puts the show on
  a preset button **starting from that episode** — the button plays the first
  not yet heard from there on, oldest to newest, and when one finishes the
  radio goes straight on to the next newer episode, up to the latest, then
  pauses (as at the end of a book). A button holding just the show (Settings →
  Buttons) plays the episode part-heard, else the newest unheard; an
  episode dragged onto a button (or *＋ What's playing* while one plays)
  starts the run from that one; and
  playing any episode from the list carries on through the newer ones too
  (`playback/podcasts.py`, `Station._run_episode`).
- **Albums** (Find) — search the library's albums and play one start
  to finish **instead of the show**: no DJ, jingles or news; Skip goes to the
  next track; then back to Sleep Radio. The radio remembers the album and
  track over a restart. (Play next on the main page queues an album *in* the
  show, with the DJ's introduction.)
- **Internet radio** (Find, and Settings → Internet stations) — *My stations* (starting with the
  Android app's set: BBC Radio 4 and World Service, Radio Paradise, SomaFM)
  with ▶ Play, remove, and add one by its stream address; *Find stations*
  searches the [Radio Browser](https://www.radio-browser.info/) directory by
  name or tag (most listened-to first, as the Android app does) to play or
  save. Its servers often time out, so the radio **keeps its own copy of the
  directory** (~50,000 working stations, one per stream, ~6 MB in `~/.cache/sleepradiopi/`),
  made in the background two minutes after start-up and refreshed weekly
  (*Update the list* does it now), trying each mirror in turn; searches use
  the copy (instant, and they work when the servers don't), or go online
  until there is one.
  A station plays **instead of the show**, through the same speakers, EQ,
  volume, knob and sleep timer (and the browser stream); the main page then
  shows the station and what it's playing (Icecast/Shoutcast titles), with
  **Back to Sleep Radio**. No DJ over it — no links, time checks or news —
  and no Skip; songs picked in *Play next* wait for the show. Stations are
  levelled gently towards the show's loudness. It needs the radio online: if
  a station stays silent for 45 seconds (no Wi-Fi, or the station's gone)
  the show comes back on and the page says why; a dropped stream reconnects
  by itself. An HLS segment whose download drops is fetched again (the BBC's
  https servers drop about one connection in ten), and one that still won't
  come is skipped, so a blip never becomes a reconnect. The radio remembers the station over a restart. Plays plain
  Icecast/Shoutcast streams (MP3, AAC, Ogg), .pls/.m3u playlists and HLS
  (.m3u8, e.g. the BBC); Python fetches them (http or https) and pipes them
  to ffmpeg, which decodes them (`sleepradiopi/playback/radio.py`).
- **Artist radio is retired** (2026-10-01): themes do the same job. An
  artist is a **one-artist theme** ("The Beatles" -> a theme "Beatles",
  announced "welcome to Beatles Radio"); anything saved as artist radio
  before -- the radio left on it, a button, a programme block -- becomes one
  at start-up (`main.retire_artist_radio`, `Station.theme_for_artist`), and
  `POST /api/station {"artist": ...}` is refused. Choosing another theme
  takes over at once, like turning the dial. From the desktop, an artist's
  folder dropped on the radio plays their songs shuffled, once each, no DJ,
  then the radio pauses.
- **The DJ** — **on or off** (off: the show is music only, with no speech at
  all — no welcome, links, track intros, time checks, news, Messages or
  birthday wishes, including lines already made before it was switched off;
  the buttons' confirmations become beeps -- holding one to save what's playing
  gives four quick high notes -- while "Say the time", the service menu and the
  spoken address still talk; jingles keep their own switch; a preset button
  can toggle it too: "DJ on/off"),
  the voice (your voice packs; changing it restarts the radio,
  about a minute, because only one voice fits in a Zero 2 W's memory), how
  often it talks (before every song, or every 2, 3 or 5), 70s hooks on/off,
  jingles (off or every 2–8 songs), the **DJ speed** and **news speed**
  (sliders, 0.5–1.5×; a line or two may already be made at the old speed),
  news on/off, and the start-up sound (chime or silent). All but the voice
  are heard from the next gap.
- **Voices** — the voice packs on the radio; *Download the standard voice*
  (if it isn't there) and *Upload* your own (an archive — .zip, .tar.gz,
  .tar.bz2 or .tar.xz — of a Piper / sherpa-onnx voice folder: a .onnx
  model, tokens.txt, espeak-ng-data; the model is renamed model.onnx). Then
  pick it on the DJ card. A radio with **no voice at all** downloads the
  standard one by itself once it's online, and switches to it. On the
  appliance image the voices are on the read-only media partition: the
  station saves the archive under `~/voice-inbox` and a root helper
  (`voice-install-watch`, via `SLEEPRADIOPI_VOICE_REQUEST`) installs it
  (`sleepradiopi/voices.py`).
- **Birthdays** — starts empty; add a name, day and month, and optionally
  the year born. On the day, once the clock is known and outside the news
  quiet hours, the DJ wishes them a happy birthday first thing in a gap
  between songs, at most every 90 minutes and up to 4 times ("happy
  forty-first birthday to Sarah" when the year is known; 29 February is
  celebrated on the 28th in other years). *Hear it* plays a wish now.
- **Messages** — short notes the DJ reads between songs, each a theme's own
  (`"station": "<theme>"`, read only while it plays; none: Default's;
  `Messages.due(at, clock_ok, station)`), e.g. for someone with a poor memory:
  "You're at Willow Court, and you're safe here. Dylan lives five minutes
  away and is coming to see you on Sunday." **Each message has its own
  timing**: every 15, 20, 30 or 60 minutes or 2 hours, **7 past** (:07, :22,
  :37, :52 for 15 — well clear of the news at :00 and :30), between its own
  hours (08:00–21:00 to start with), or at set times instead; when two are
  due in one gap, one is read (a timed one first, else the one said longest
  ago) and the other waits for the next gap. A message is read first thing in
  the first gap between songs from its time on (worded 45 s before the song
  ends, for the gap's real time); if the news is due in that gap, it waits
  for the next one. With its **Day and date first** on, it opens "It's Tuesday,
  the twenty-ninth of September." Each message can have a **last day**, and
  can be **paused** without deleting it; *Hear it* plays one now. Only on the
  show (not while a station, album, audiobook or podcast plays), only once
  the clock is known, and on every theme. Kept in the settings
  as `messages` (`broadcast/messages.py`).
  **From away** (`broadcast/away.py`; the setting `messages_away`:
  `{"url", "every_min"}`, never put in the saved-settings file): a
  document elsewhere, fetched every 15, 30, 60 or 180 minutes by a thread
  of its own (five minutes after a look that failed), and its messages
  said with the radio's own -- `Messages.set_away()`; they're marked
  `"away"`, are never saved with the radio's, and one with no `[theme]`
  is said on whichever station is playing. `away.direct()` turns the
  links people copy into the address of the words themselves (a Google
  Doc's share link to its `/export?format=txt`, a Drive file, Dropbox, a
  gist); `away.parse()` reads paragraphs and their `[notes]` (or JSON, the
  same list as the radio's), each message checked by
  `messages.validate()`; a web page instead of words (a link that isn't
  shared) is refused and says so. 64 KB at most. What's fetched is kept
  in `~/.local/state/sleepradiopi/messages-away.json`; a look that fails
  changes nothing, an empty document means none, a new link forgets the
  old one's at once.
- **Volume** — the same 0–100 scale as the knob, and it follows the knob.
  **Speakers: Stereo / Mono** switches at once. **Sleep timer** (5 min to
  1½ h; on the desktop, the Sleep timer folder in Actions) runs on the radio: it fades the speakers (and the page's own stream)
  over the last minute, then pauses; every open page shows the same
  countdown, and a pause cancels it.
- **Speaker EQ** — a 10-band graphic EQ (31 Hz to 16 kHz, an octave apart,
  ±12 dB) on the Speakers window, with presets (Flat, Speech, Warm, Bright,
  Late night, and for music: Rock, Pop, Classical, Jazz, Acoustic, Dance), and
  a **Low cut** (Off / 100–160 Hz, 24 dB/octave) that
  keeps the deepest bass out of small speakers (~140 Hz with the case's bass
  port). The MiniAmp has no EQ of its own, so it's done in software
  (`audio/eq.py`: one linear-phase FIR from the ten peaking biquads, FFT per block, ~11%
  of one Zero 2 W core when not flat; changes are crossfaded, so no clicks).
  Boosts lower the overall level so they can't clip. The
  [spectrum analyser](https://dylan7474.github.io/SleepRadioPi-OS/) can suggest the settings (see *Tuning the
  speakers*, below).
- **EQ mode on the case** (box radio): hold **button 1 for 3 seconds** and the
  radio says "EQ mode" (or two rising beeps); now a short press of buttons 1 to
  4 picks the sound set for that button (Settings → Speakers → *Buttons in EQ
  mode*: any ready-made sound, or one you saved; default Speech, Warm, Rock,
  Late night). It's said by name and heard at once on whatever is playing;
  buttons 2 to 4 held are just presses, as ever. Hold **button 1 for 3 seconds
  again** and the sound that's on is kept ("EQ saved"). Nothing is written to
  the card until then, and 60 s of nothing does the same, so the buttons can't
  stay stuck in it. Setting the sounds is on the page only (`eq_slots`; the
  case has no hold-to-store). The service menu chord (1 + 4) ends it too.
  (`io/presets.py`: `eq_enter`, `eq_press`, `eq_leave`.)
- **Sound by what's playing** — each kind of audio can have its own sound
  (Settings → Speakers → *Sound by what's playing*): music (the theme, albums,
  playlists), internet radio, audiobooks, ebooks read aloud and podcasts. Any
  ready-made sound or one you saved; default Speech for audiobooks, ebooks and
  podcasts, and *Keep my sound* for music and radio. It's chosen when the kind
  of audio changes, not per track, so DJ lines in the middle of music never flip
  it. A sound you pick yourself (the sliders, a preset, EQ mode on the buttons)
  holds until the kind of audio changes; then that kind's sound takes over, and
  a kind with no sound gives your own sound back. The sound a kind gives is
  never written to the card, so a restart begins with your own. Automatic can be
  **A button can carry a sound of its own**: in a button's window each step has a *Sound* menu
  (Automatic by default). Pressing it plays the thing and gives it that sound, even between two radio
  stations, and it beats the kind's sound; Automatic goes back to the kind's rule. Day and night
  buttons have their own, so night can be quieter. It's saved in the preset (`"sound"`) and works for
  anything that plays (station, theme, album, track, playlist, programme, podcast, book); anything
  played from the page uses the kind's sound. Turned off with `eq_auto`; the kind sounds are `eq_by_type`. (`SpeakerControl.set_audio_type`,
  `Station.audio_type_of`.)
- **Knob switch** — works like the real knob: tap to pause/play, hold 3 s for
  what's on *Hold the knob*. If the radio was paused it speaks, then pauses again.
  **Open the service menu** does what holding buttons 1 and 4 for 5 s does;
  answer it with the buttons on the Radio tab. Those buttons behave like the
  real ones: each sends *down* and *up* to the radio (`/api/buttons/key`),
  through the same timers, so a tap plays (or steps on),
  and holding 1 and 4 together (two fingers) for 5 s opens the menu (the
  page counts down from 5 under the buttons, and the radio ticks once a
  second while they're held -- the same with the real buttons).
- **The service menu** (`io/service.py`; buttons 1 and 4 held together for
  5 s — the moment the second goes down, neither button's own press
  counts, so nothing plays; `io/knob.py` `Chord`).
  While it's open the show is **paused** and the speaker plays only the
  menu: its words, and a soft tick once a second while they're being made;
  leaving it (or cancelling, or the Wi-Fi reset) resumes what was playing;
  restarting, going back and the factory reset say a short line ("Rebooting.")
  and only then act, so no music comes back in between.
  Its fixed lines are made once per voice in the background after start-up
  and kept (`~/.cache/sleepradiopi/service-menu/`), so they play at once;
  only the status report is made fresh (while the buttons are held). A line
  the DJ hasn't made yet -- a new voice still making them, or a radio with no
  DJ's voice at all -- is said at once in the plain voice (eSpeak,
  `tts/plain.py`) instead, so the menu always talks.
  While it's open the four buttons answer it. **1**: restart (the Pi).
  **2**: reset the Wi-Fi — delete `/data/radio/wifi.json` (the networks
  added on the page, and a renamed hotspot) and ask the Wi-Fi manager for
  the hotspot, which then announces how to join it; the network on the card
  (`/boot/wpa_supplicant.conf`) stays, so with nobody on the hotspot the
  radio tries that again every 5 minutes. On a radio set to work without
  Wi-Fi (`"offline"` in `wifi.json`) **2** is "turn the Wi-Fi on" instead,
  as the knob's right-left-right twist is: `offline` back to false, nothing deleted,
  and the hotspot; the menu's words say so. **3**: a status report (network,
  address, version, songs, free space), then **3** again goes back to the
  previous version: the root helper (`power-request-watch` →
  `updater.py rollback`) checks the other root slot holds a system
  (squashfs), points `cmdline.txt` at it and reboots; the old version then
  says it's back (or the DJ says there's nothing to go back to).
  **4**: a factory reset, confirmed with **2** then **3**
  (`config/reset.py`): the settings file keeps only what belongs to the
  radio (`backup.LOCAL`: its folders, speaker, pins, update source) plus the
  voice in use and the speaker tuning (mono, EQ, low cut); everything else
  goes, the web password included, with the page's Wi-Fi networks and the
  saved volume; music, audiobooks (and their places), voices and caches
  stay. It asks for the hotspot and restarts the station, which then says
  how to join it. Anything else, or 45 s of nothing after the DJ stops
  talking, closes it. The menu's words and the status report are made
  while the buttons are being held, so a press answers at once.
- **Test sound** — for comparing speaker cabinets and checking wiring, on the
  speakers instead of the show for a moment, with the EQ and low cut
  bypassed: a **bass sweep** (40–600 Hz) and a **full sweep** (40 Hz–16 kHz),
  24 s each with the frequency shown live, **pink noise** (for the
  spectrum analyser, or a phone app), noise on the **left** or **right** speaker only,
  **left, then right** (the DJ says "Left speaker" with noise on that side
  only, then the same on the right, twice; noise alone if no voice is
  ready), **tune** (quiet then hiss, three times, for *Tune speakers…*;
  see below), and a **phase check** (every 3 s: both speakers the same, then the right
  one inverted — if the inverted part sounds fuller, a speaker is wired the
  wrong way round, and vocals would vanish in stereo but not in mono).
- **Receivers** — a folder that appears on the desktop once a saved
  station's address is a receiver's (straight away when one is added, no
  reload). Two of your own on one Pi are named by port (*Receiver 8074*,
  *Receiver 8075*) until you name them. A new station on a receiver of
  your own is checked with the receiver before it's saved: a band it
  doesn't have (`?band=2m` on the HF one, or `2m.`) or a frequency out of
  its reach is refused, saying what it has; a receiver that isn't answering
  can't be asked, so the station is saved as given. Each receiver in it is an object of
  its own -- one of your own (`receiver/` in the repository: an RTL-SDR
  dongle on a spare Pi, `http://HOST:8074/audio?band=…`, added with
  *Add by address* in the Stations folder's toolbar) or someone's
  **KiwiSDR** or **OpenWebRX** on the internet (a station like
  `http://HOST:8073/?f=7150.00lsb`; *Find a receiver* has a *Rig* button on
  each one too) -- and each opens
  as a **rig**, laid out like the screen of a radio amateur's transceiver:
  the frequency, an S meter, and the band's spectrum over a waterfall. Band
  keys down the left, modes down the right; *click the scope* to tune; click
  the frequency to type one, or **drag the frequency onto a radio button** to
  keep where it's tuned there (onto the radio plays it; onto the desktop
  leaves a shortcut). It's dragged as a station: a channel of your own
  receiver's band is that band held on the channel.
  - *A receiver of your own* hears a whole band at once. Press a band and the
    radio tunes in (allow ten seconds). A click on the scope is instant and
    stays on that channel (*Hold*); *Scan* goes back to whoever speaks, ◀ ▶
    step a channel, *Skip* leaves the channel out of the band. Modes: FM, AM
    or broadcast WFM for a typed frequency. *Channels…* opens the band as a
    folder of stations to drag onto buttons (a channel as a station is its
    band held on that channel: the rig looks the same as after a click on
    the scope, and *Scan* lets go); *Bands…* opens its bands as
    folders (*◂ Rig* comes back).
  - *...or tunes one frequency like a rig*, in sideband and Morse. The modes
    USB, LSB and CW, and the bands of that kind (12 m, CB, 10 m, 6 m, 2 m
    SSB), put the receiver's own demodulator to work (`receiver/
    sleepradio_tuner.py`): the scope becomes a quarter of a megahertz round
    the frequency, a click lands on it as on an internet receiver (CW to
    10 Hz, sideband to 100 Hz), ◀ ▶ and the wheel step by the step key
    (10 Hz to 5 kHz; Shift with the wheel a tenth of it), and *Zoom − / +*
    close in. It's moved where it is (`POST /tune` to the receiver), so the
    radio stays tuned in while you turn the dial; the scan pauses meanwhile.
  - *A KiwiSDR* is short wave, one frequency at a time. The radio holds the
    one connection to it -- the sound and the waterfall -- so it takes one
    listener's place, and the rig tunes it where it is: band keys for the
    amateur bands (160 m to 10 m) and the broadcast ones, LSB / USB / AM / CW /
    FM, a click on the scope, ◀ ▶ and the mouse wheel in steps of 10 Hz to
    9 kHz (the step key; Shift with the wheel moves a tenth of it), *Zoom − /
    +*, and *Save* to keep the frequency as a station. A click lands as
    finely as the mode needs: in CW within 10 Hz; in LSB / USB on the nearest
    100 Hz; AM on its channel. In CW the frequency shown, the red line on
    the scope and a saved station's frequency are all the signal's own, as
    on a KiwiSDR's own page: the radio sets the receiver the middle of its
    filter below that (500 Hz on a KiwiSDR, 800 Hz on an OpenWebRX), so the
    signal is heard as a tone. Put the line on the signal and it's tuned. Choosing CW drops the step to 100 Hz, and
    leaving it puts a kHz back. The
    meter is the receiver's own reading in dBm. Some KiwiSDRs have fewer
    waterfalls than listeners: then the scope says so and the sound carries
    on. `GET /api/rx?since=N` and `POST /api/rx/tune {"base", "freq", "mode",
    "zoom", "centre", "profile"}` are what the page uses.
  - *An OpenWebRX* (a station like `http://HOST:8073/#freq=145500000,mod=nfm`)
    works the same way, through the radio's one connection. Its band keys are
    whatever bands its owner has set up; **changing band moves everyone who
    is listening to that receiver**, so the rig asks first. Within a band:
    FM / AM / USB / LSB / CW, a click on the scope, ◀ ▶ and the wheel (steps
    from 10 Hz, fine tuning as on a KiwiSDR), a typed frequency (MHz). Narrow FM gets an automatic squelch, worked out again
    after each retune (a couple of seconds of quiet); the other modes are
    left open. Its waterfall is the whole band -- often several MHz -- so
    *Zoom +* looks closer at the part round where you're tuned (on the page:
    nothing is asked of the receiver). The radio passes the receiver's
    waterfall lines on as they come (compressed); the page works them out.
  - *A room* (radio amateurs' digital voice: see *Find a room*) is in the
    Receivers folder too, once it's a saved station, and opens as the same
    rig with nothing to tune: the screen shows who is talking, the last
    heard with how long each spoke and how long ago, and how many are
    connected. The keys down the side are your saved rooms; *Listen* joins it
    on the radio; the room's name drags onto a button. **Monitor** hears
    the room over whatever is playing instead: the radio carries on with its
    music, station or book, and when someone speaks in the room the
    programme dips (to about a quarter) and they come through, then it comes
    back a second or so after the last word. Up to four rooms can be
    monitored at once (the first to speak has the air); they're kept, and
    joined again after a restart. A paused radio stays silent. While
    someone is talking over the programme, the radio's display (and the
    phone remote's) says who and in which room (`"over"` in `/api/status`).
    `POST /api/rooms/monitor {"url", "name", "on"}`; `playback/monitor.py`.
  A receiver of your own's *Bands…* folder holds its bands, each a folder: the whole band at once, then its channels one by one,
  every one a station -- double-click to listen, drag onto a button to keep
  it there. While its window is open the page asks the receiver every few
  seconds who has the air: "On air now", "Heard 3 min ago". Whatever the
  page asks of a receiver of your own -- its bands, its waterfall, a retune
  -- it asks *through the radio* (`GET /api/rx/own/bands?base=http://the-receiver:8074`,
  and likewise `status`, `spectrum`; `POST` for `tune`, `hold`, `skip`,
  `bands`: the receiver's own answer comes back as it is), never of the
  receiver directly: so a rig works the same when the radio's page is
  reached from away from home or over https (a tunnel, a published
  address), where a browser couldn't reach a receiver at home. The radio
  asks only the receivers your saved stations play from, and only those
  things. *Tune…* listens to any frequency (narrow FM, AM or broadcast FM); *Skip it*
  leaves the channel you clicked out of its band (one that's always open).
  *New band…* makes a band of your own on the receiver: a name, where it
  starts and ends (MHz) and how far apart its channels are -- PMR 446, the
  local airband, 70 cm repeaters -- up to 64 channels within the 1.9 MHz a
  dongle hears at once; it's then a folder like the others, and *Remove this
  band* in its window takes it away again (the built-in two stay).
- **Ham radio** (`/rig`) — the amateur bands as the front panel of a
  transceiver, a page of its own: the *Ham radio* icon on the desktop (put
  there once, beside *Receivers*; also in the Receivers folder's toolbar).
  Everything on it works the receiver the radio is playing:
  - *BANDS* 80 m to 10 m, 2 m and 70 cm; *GEN* steps through the broadcast
    bands. *VFO / TUNE*: drag it round or turn the wheel over it; click the
    waterfall to go there, drag it to slide along. *LOCK*, *STEP*, *ZOOM* and
    *SWAP* (the last spot). *MODES*: CW, SSB (press again: LSB / USB), AM, FM
    and DIGI.
  - *RECEIVER* chooses yours, a saved KiwiSDR or OpenWebRX, or one found on
    the internet, on the same frequency so they can be compared; *Back to*
    returns to what the radio was playing. If a receiver is busy, full or has
    stopped, the screen says so (`source.busy` and `source.trouble` in
    `/api/status`).
  - *DECODE* reads CW, FT8, FT4, PSK31 and RTTY: one line under the waterfall,
    or *more*, which fills the screen. *LOG*: who has been heard. *NR* is the
    noise reduction.
  - *FILTER* steps through three widths for each kind of signal (speech 1.8,
    2.4 and 3 kHz; Morse 200, 400 and 800 Hz; AM 4, 6 and 9 kHz; digital 2.4
    and 3 kHz), on your own receivers, a KiwiSDR or an OpenWebRX
    (`"width"` in `POST /api/rx/tune`). *RF GAIN*, on the same knob as
    *SCOPE*, is for your own receivers, tuned (not the FM channels); press
    the figure under it for the normal gain. A receiver installed before these
    came needs `receiver/install.sh` again.
  - The sound is the radio's; the *PHONES* jack moves it to the computer or
    phone the page is on, and back (*Listen here*).
- **Find a room** — in the Stations and Receivers folders' toolbars: radio
  amateurs' digital voice rooms (Yaesu System Fusion reflectors: CQ-UK,
  America Link, ...), from the public register Pi-Star also uses (fetched
  once a day and kept). First *your callsign*: a room shows who is
  connected, so the radio joins under yours, and won't join without one.
  Then search by name, country or number, and *Listen* or *Save as a
  station*. Rooms on the FCS network are found too (it's where most of
  Yaesu's WIRES-X rooms are bridged: "CQ-UK-WiresX", "America-Link-WiresX").
  A room is a station with the address `ysf://HOST:PORT/NAME`, or
  `fcs://FCS00290/NAME` for an FCS one: it
  plays whoever speaks, with their callsign as what's playing, and silence
  in between (rooms are quiet most of the time), and it only ever listens.
  The window also says whether the *voice decoder* is on the radio: it
  isn't part of the software (the top README's "Rooms and the voice
  decoder" says why, and how to add it); without it a room shows who's
  talking but makes no sound. A key held with nobody speaking is left as
  silence, not hiss. *Room level* sets how loud rooms are beside everything
  else. A room isn't levelled like music and stations are (speech at the
  same average level as music sounds far louder, and levelling turned it up
  until it clipped), and it isn't played just as it's decoded either
  (talkers arrive at very different levels: one a little under the music,
  the next a seventh of it). Each talker is brought to the same place
  instead: the level of the loud parts of their voice is followed (up
  quickly, down slowly, the gaps between words left alone) and put where
  a voice sounds as loud as the music on the radio's own speaker (set by
  ear: a narrow radio voice on small speakers needs a good deal more level
  than the music does, and the loudest moments are squashed by the limiter
  rather than clipped). This setting is then on top of that, for every
  talker alike. A room's own window has *Voice −* and *Voice +* keys for
  it, five at a time.
  A talker who comes in over a DMR bridge arrives under their DMR ID (a
  seven-figure number) rather than a callsign: the radio looks the number up
  in radioid.net's register (Pi-Star's copy of it, fetched once a week in the
  background and kept as a small file: `playback/dmr_ids.py`) and shows the
  callsign; a number it doesn't have stays a number.
  *Noise reduction* for receivers (the **NR** key in any receiver's window:
  off, 1 light, 2 strong, 3 rig; `POST /api/rx/nr {"level"}`): the steady hiss under a
  voice is turned down -- 6 to 8 dB between words at light, 12 to 16 at
  strong, the voice itself all but untouched. It's done on what's about to
  be played, so it's the same for your own receiver, a KiwiSDR or an
  OpenWebRX, and for a receiver that's monitored. DAB and broadcast FM are
  always played without it, whatever it's set to. It's for speech in noise:
  a steady tone is taken for noise after a couple of seconds, and on a
  clean broadcast station there's nothing for it to take away but the
  programme's own quiet parts. *3, rig* is the chain a modern transceiver
  has, for a voice and nothing else: the passband narrowed to the voice with
  a little lift for clarity, an automatic notch for a whistle that stays
  put, and a noise reduction that first judges band by band whether speech
  is there at all -- as much hiss off as *strong*, with 1 to 2 dB more of
  the voice kept (measured with a clean voice in real band noise); about a
  sixth of one core on the Zero 2 W (`audio/denoise.py`).
  *Morse, read as text* (the **CW** key in a receiver's window;
  `POST /api/rx/morse {"on": true | false}`, kept over a restart):
  the radio listens to what a receiver is playing -- as it came, before the
  noise reduction (which is for the ears: its turning the level up and down
  would blur the edges of the marks, and the reader's own filter is far
  narrower) -- for keyed tones between 250 and 2800 Hz, and reads each of
  them, an over at a time: every tone found (`morse.tones()`: the
  strongest first, no two within 70 Hz, and not one within 250 Hz of
  another that's 12 dB stronger, which is that one's skirt) is followed as
  a signal of its own, up to `MOST` (4), with its own place, speed and
  overs; the strongest is looked at every step and is the one on the tape,
  the others one step in three, and of those only what's read with a
  quality of 0.7 or more is said (off the air, rubbish scored 0.2 to 0.65
  and callsigns 0.87 and up). An over read twice (the same stretch of time
  at the same place, or with the same words) is said once. The reading is
  timed: when it takes more than three quarters of the time it has (a
  busy band on a Zero 2 W) one signal fewer is followed, down to the
  strongest alone, and one more again when it's under a third (`"most"`
  and `"signals"` in the answer say how many). On a PC, four at once in a
  real 30 m pile-up took a tenth of a core; the Zero is about ten times
  slower, so there it will usually follow two or three. Real traffic comes in overs: a three-second
  call, silence, then someone else at another speed and a slightly different
  pitch; so each over is read on its own, with its own pitch and speed, when
  it has been quiet for 1.3 s (a long one every six seconds or so, at a gap
  between words), and the text arrives an over at a time. The tone is moved
  to 0 Hz and low-passed to a width matched to the sender's speed (about
  30 Hz at 22 words a minute: a station ten times as strong 150 Hz away
  makes no difference, though its key clicks can add a stray dot while this
  one is silent); the envelope is then cut into dots, dashes and gaps by the
  sequence that fits it best under Morse's own timing (a Viterbi search over
  segments), the signal's level taken again from the marks just read so
  that fading is followed, and the speed (10 to 51 words a minute) is the
  one whose strict-timing reading beats "nothing was sent" by most. Each
  letter's confidence is how far its weakest mark stood above the noise. A
  reading that doesn't stand clear of the noise, whose timing isn't
  Morse's, or with too many runs of marks that are no letter (a
  teleprinter's tone looks keyed too) is left unsaid. Measured with known
  Morse mixed into real 30 m noise (strength against the noise in 2.5 kHz):
  clean down to -6 dB, a shaky fist about 3% of letters wrong, about 15%
  wrong at -9 dB, nothing said at -12 dB -- a good ear still goes a few dB
  lower. Weak spots: a weak signal that is also fading fast, two stations
  keying at once inside the one filter, and a hand whose gaps between words are no longer than those
  between its letters. Where a word ends is judged from the sender's own
  letter gaps, not a fixed seven dits against three (the line is 1.55 times
  the usual letter gap, once eight gaps have been heard), and the gaps near
  the line are settled by what's sent on the air all the time: "CQCQDE"
  and "73ES" are parted, and a callsign sent in two pieces ("DL2 OE", or
  "GW4I MC" when GW4IMC has been read whole lately) is put together. `GET /api/rx/morse?since=N` gives whether it's on, the
  strongest tone's pitch, the signals followed, the last eight seconds of envelope for the tape, and the
  overs read after number N (each with its letters, when each began and how
  sure it is, and its marks). The page keeps the log itself (the last 120
  lines, gone when the page is closed): an over a line, a long over's parts
  joined on one, a sender told from another by pitch (within 40 Hz) and
  speed (within 15%), the tape sixteen seconds long so the letters land
  under their marks while they're still in view. The reading is done in a process of its own
  at low priority, on another core: tried as a thread of the radio's own
  process it took the processor from the sound, which stuttered on the
  Zero 2 W. There it takes about a quarter of one core in a pile-up, and
  next to nothing when all is quiet (`audio/morse.py`).
  *FT8 and FT4, read as text* (the **FT8** and **FT4** keys in a
  receiver's window; `POST /api/rx/ft8 {"on": true | false, "mode": "ft8" |
  "ft4"}`, kept over a restart): a key takes the receiver to the
  mode's frequency on the band it's on, in upper sideband (14.074 MHz for
  FT8 on 20 m, 14.080 for FT4; 20 m if it was nowhere yet; an OpenWebRX is
  tuned by hand), and the radio cuts what it plays into the mode's slots by
  the clock -- 15 seconds for FT8, 7.5 for FT4 -- and reads each one when
  it has ended: some dozens of messages a slot on a busy band, each a line
  under the waterfall with its slot's time (UTC), how strong it was (a
  rough guide, not the figure other programs give) and where in the sound,
  the calls picked out (a click copies one), a CQ in green, and a bar
  showing how far through the slot it is. The page keeps the last 300
  lines, gone when the page is closed.
  *How far, and who's been heard:* give the radio its own locator (the
  *Your locator…* key in the list's heading: IO94, or IO94kn; `POST
  /api/rx/locator {"locator": "IO94"}`, kept in the settings) and each line
  ends with how far away the station is and which way (1,408 km ESE), from
  the middle of the locator square it gave -- a station's later messages
  carry no locator, so they get the one it gave before. *Heard* turns the
  list into who has been heard on the band the receiver is on, the farthest
  first: when last, the strongest it's been, how many times, its locator
  and distance (`GET /api/rx/ft8/heard`; the page tells the reader the band
  with the switch). The radio keeps that list itself, up to 1,500 stations
  across the bands, so it grows with the page closed, and over a restart:
  it's written to `~/.local/state/sleepradiopi/heard.json` when it has
  changed, a quarter of an hour apart at most, and when the reader is
  switched off (*Clear* in Heard empties it there too). *Map* draws the
  locator squares heard on the band on a map of the world, the brighter
  the more lately heard, the radio's own square ringed (the coastlines are
  `GET /desktop/land.json`: Natural Earth's, public domain). A message that
  names the owner's callsign (the rooms' one) comes with `"me": true` and
  is shown in amber.
  *The mode keys* (FT8, FT4, WSPR, PSK, RTTY, CW, SSTV, Fax, Hell: one way
  for all, `modeKeyGo` in the page): switched on, the receiver goes to the
  mode's usual place on the band it's on, the nearest it reaches -- the
  places the Modes window has (CW: the Morse end, 14.030 MHz on 20 m, in
  CW; Fax: the nearest weather service's chart frequency; Hell: 14.062 or
  7.036) -- unless it's already in the mode's part of this band (Morse,
  teleprinters and PSK: the stretches the finder sweeps) or on its
  frequency, where it stays, so a signal you've tuned to is read where it
  is. An internet receiver tuned by hand is told where instead. Every
  reader is then told where the receiver is by the one message, `POST
  /api/rx/where {"band", "dial", "sideband", "centre", "own"}`, which the
  page sends whenever the tuning changes: FT8's reader takes its band,
  dial and whether it may report from it (own: the receiver the radio is
  playing) from it too (`ft8.Reader.place`); `/api/rx/ft8`'s own band,
  dial and own still work, but the page no longer sends them.
  *One rule for PSK* (`psk.spells()`): a signal is PSK only if the reader
  reads six letters or more from it, a second or more apart, nearly all
  printable and 0.8 sure on average -- the live reader taking up a new
  signal (so the internet receivers' survey, which counts its signals),
  the radio's own finder and What's this? all go by it. *Times*: every
  reader's lines and every Heard list are in UTC, as the bands keep time
  (the survey's times, which are the radio's own doings, stay local).
  *One look for every reader's panel*: the heading is the mode's short
  name -- the same as its key and its column in the Modes window (CW,
  FT8, PSK, RTTY, SSTV, Fax, Hell) -- with the long one beside it ("CW ·
  Morse", "RTTY · teleprinter"), then a status line that begins with the
  band and is cut to one line (all of it on hover: `rigSays`), then the
  same keys (the locator, Report, Heard, Map, Copy, Clear for the text
  readers).
  *One list for every reader* (`audio/heard.py`): the heard list isn't
  FT8's own any more. FT8, FT4 and WSPR hand in the stations their
  messages name; Morse, PSK31 and RTTY hand in the call after DE (the
  sender's, never the one being called), once it has been read twice
  within a quarter of an hour (a misread call seldom comes out the same
  again), with a locator after LOC, QRA or GRID, and where it was on the
  air when the page has said where the receiver is tuned (`POST
  /api/rx/where {"band", "dial", "sideband", "centre"}`, sent by the rig
  window as it's tuned). Stations are kept a band and a family of modes
  at a time ("wsjt", "cw", "psk", "rtty"), so FT8's list is as it was;
  the file is the same `heard.json` (an older one reads in as "wsjt").
  `GET /api/rx/heard` is all of it (each with "family", "mode", "hz"?),
  `POST /api/rx/heard {"clear": true, "families"?: [...]}` forgets some or
  all. On the page each reader's panel -- Morse, FT8, PSK31/RTTY -- has the
  same **Heard** and **Map** keys and the same Copy and Clear, drawn by the
  same code; a Morse, PSK or RTTY station's frequency in Heard is a click
  to go there, and Morse's row of recent calls comes from the same list.
  A line naming the owner's callsign is amber in every panel. The band
  conditions still go by FT8, FT4 and WSPR only.
  *Reporting what's heard* (the **Report** key; `GET /api/rx/report`, `POST
  /api/rx/report {"on": true | false}`, the setting `report_heard`): FT8,
  FT4, PSK31/PSK63/QPSK31, RTTY and Morse go to PSK Reporter (UDP, IPFIX,
  to report.pskreporter.info:4739) and WSPR spots to WSPRnet (a web request
  each), as heard by the owner's callsign at the radio's locator; it can't
  be switched on without both. FT8, FT4 and WSPR are handed over by their
  reader a slot at a time (`Reporter.heard`); PSK, RTTY and Morse by the
  heard list as each station is believed or heard again (`Reporter.spot`,
  from `heard.Text`), with the reader's own strength figure (dB over the
  noise beside the signal: a rough guide, as FT8's is). Only a receiver of
  the owner's own is reported: the page says where it is with `POST
  /api/rx/where` (`"own": true`), the radio notes the address of what it's
  playing then, and nothing is passed on once it's playing something else
  or while a survey or calibration has it (`ft8.Reader.reports()`, which
  every mode goes by). After a restart the radio knows where the receiver
  is from what it's playing (`readers.place_from`: the frequency kept by
  `Station.retuned`), before a page says.
  *Your station* (Settings, This radio): the callsign (the same one rooms
  are joined under), the locator and Report on/off in one place; every
  reader's panel has the same Locator and Report keys (`stationKeys`). PSK Reporter's rules are kept: a datagram every five
  minutes and a bit (not on the clock), a station on a band once in half
  an hour, the descriptors with the first three datagrams and then hourly.
  `GET` says how it's doing: `sent`, `waiting`, `last`, and `now` (what's
  being read is fit to report). See `audio/report.py`.
  *WSPR* (the **WSPR** key; the same reader and the same calls, with
  `"mode": "wspr"`): beacons of a watt or less, each sending its call,
  locator and power over 110 seconds from the even minute, within 200 Hz
  of 1500 Hz in the sound on each band's WSPR frequency (14.0956 MHz on 20
  m, 7.0386 on 40 m). A slot is two minutes, of which the decoder is given
  114 seconds, cut two seconds late -- it takes sound anything from four
  seconds early to four late, so there is no finding of the delay as for
  FT8. The decoder is wsprd as it was in WSJT-X 1.9.1, the last version
  that is all C (`package/wsprd`, with FFTW; later ones add a second
  decoder in Fortran, which the image's toolchain hasn't got); a slot takes
  it one to seven seconds on the Zero 2 W, and what it reads off the air
  there matches the present version's. It keeps the calls it has learnt
  and its FFT plans in the temporary directory, until the radio restarts.
  A line is the slot's time, strength, where in the sound, the call and
  locator, the power as watts, and how far and which way; Heard lists the
  beacons heard on the band. In *Where to listen* WSPR has a column of its
  own; the survey leaves it out (two minutes a band).
  *PSK31 and RTTY, read as text* (the **PSK** and **RTTY** keys in a
  receiver's window; `POST /api/rx/keyboard {"on": true | false, "mode":
  "psk31" | "rtty"}`, kept over a restart; `GET
  /api/rx/keyboard?since=N` gives what's being read now and the pieces of
  text after number N): the last eight seconds of what a receiver plays are
  read again every second and a half, in a process of its own at low
  priority as the Morse reader's is, and what's new is passed on.
  PSK31 (`audio/psk.py`): a signal is a hump 60 Hz wide in the spectrum;
  each (up to six at once) is brought to 0 Hz, filtered to its own 31 Hz,
  looked at once a symbol where its strength is greatest, and a turn of
  phase or none since the symbol before is a 0 or a 1 -- Varicode, letters
  parted by "00". What's left of a pitch error is measured from the same
  comparison squared. A letter is only said while the comparisons land
  cleanly (the "eye", over a second); a steady whistle, on pitch or half
  the symbol rate off it, has a perfect eye and is told apart by never
  turning, or never dipping when it "turns". Clean down to about -9 dB
  against the noise in 2.5 kHz. The PSK key goes to the band's PSK31
  frequency in upper sideband. PSK63 is the same at 62.5 symbols a second
  and twice the width (`baud` throughout `audio/psk.py`; clean to about -6
  dB). A signal doesn't say which it is, so a new one is tried at each
  speed: read at the wrong one PSK31 never makes the "00" that ends a
  letter and PSK63 is filtered away, so nothing comes of it. A piece of
  text and a signal say which (`"baud": 31 | 63`); the page marks a PSK63
  line. QPSK31 (`psk.read_qpsk`, `"qpsk": true`): each symbol turns the
  phase a quarter turn either way, a half, or not at all, carrying the two
  outputs of G3PLX's code (rate 1/2, five bits deep, polynomials 0x17 and
  0x19, checked against fldigi's source) fed with the same Varicode bits.
  `qpsk_bits` is a Viterbi decoder over the whole eight seconds at once;
  what's left of a pitch error comes from the turns' fourth power, and
  which of the four quarters it leaves is the one that makes sense as the
  code. A letter is said where the text read, coded again, gives back the
  symbols heard (85% of them, over a second): that test is what tells
  QPSK31 from plain PSK31, noise and a whistle, none of which says
  anything. Which way the quarter turns go depends on the sideband, so a
  new signal that's neither PSK31 nor PSK63 is tried both ways. Clean to
  about -9 dB on a made signal; not yet heard off the air.
  RTTY (`audio/rtty.py`): two humps 170, 450 or 850 Hz apart with a dip
  between; which tone is there, moment by moment, against a line half way
  between the two tones' own strengths of late (one often fades more than
  the other); then framed as a teleprinter does it, a start bit, five bits
  in their middles, a stop bit. Speed (45.45, 50 or 75 baud) and which
  tone is mark are whatever frames best, kept once found. Letters and
  figures by the shifts, as American machines and amateur programs have
  the figures, but for "=" (the weather broadcasts end every report with
  it). A character is only said where nearly all those around it have
  their stop bits: noise frames about half the time. Clean down to about
  -3 dB. The RTTY key goes where amateurs' teleprinters gather on the band
  (14.085 MHz on 20 m), or stays if the receiver is already in that part
  of the band -- see *The mode keys* below (the German weather service:
  10.1008 MHz, so 10.0993 in USB).
  Several at once (`rtty.find_all`, `RTTY_MOST` = 4 in `audio/keyboard.py`):
  each pair of tones that frames becomes a track with its own speed, sense
  and place in the figures shift; one new pair is tried each time round
  (finding costs six readings), and one that didn't frame rests 3 seconds,
  then 6, 12, 24. A signal's speed and sense are chosen by its well-framed
  characters, and its framing judged over the stretch they make, not the
  whole eight seconds (so one that has just begun is caught with its first
  words). A character is also only said while the tones are within about
  10 dB of the signal's own strength as it's been followed: once a station
  stops, its neighbour's keying leaks into its tones and frames. And two
  signals can't share a stretch of the band: the keying of a 450 Hz one
  puts energy between its tones that looks like a 170 Hz pair and reads as
  rubbish (seen on the weather service), so a pair inside a signal being
  read is left, and a wider one that frames takes over a narrower inside it.
  Callsigns in the text of either mode are picked out on the page.
  On the Zero 2 W's kind of processor (measured on a Pi 3): a fifth of
  one core with six PSK31 signals being read, a tenth for a teleprinter
  signal, and next to nothing when there's nothing there.
  *Where to listen* (the **Modes…** key in a receiver's window): a window
  with each mode's usual place on each band the receiver reaches, as keys
  -- FT8, FT4 and PSK31 on their frequencies, teleprinters and Morse at the
  bottom of where they gather, and the German weather service's five
  teleprinter frequencies (tuned 1.5 kHz under each in upper sideband, so
  that both tones are heard). A key takes the receiver there, switches the
  reader for that mode on and brings up the receiver's window. *Survey*
  (FT8 on every band, or everything) takes the receiver round them: on FT8
  and FT4 it waits for one whole slot that began after it arrived and
  counts the messages, with the farthest of them if the radio knows its
  locator; on PSK31 and the weather teleprinters it listens a quarter of a
  minute and counts the signals being read. What it found is written on
  the keys and kept in the browser, a receiver at a time; the receiver and
  the readers are put back as they were. For an internet receiver it's
  the page that runs it (close the page and it stops) and the radio plays
  each place as it goes, and amateur teleprinters and Morse aren't
  surveyed (they have no one frequency: the radio's own survey, below,
  finds them). An OpenWebRX is tuned by hand, so its keys only say where.
  *The survey, by the radio* (a receiver of your own; `POST /api/rx/survey
  {"base", "places": [{"key", "mode": "ft8" | "ft4" | "wspr" | "psk31" |
  "weather", "band", "hz"}]}`, `{"stop": true}`, `GET /api/rx/survey?base=`;
  `playback/survey.py`): the radio reads the receiver's own `/audio` (as
  Calibrate does), tunes it to each place, and listens: one whole slot by
  the clock for FT8, FT4 and WSPR, read by the reader's decoders; a few
  seconds for PSK31 (the signals that stand out) and the weather
  teleprinters (their two tones). Nothing goes through the speaker, and
  the page needn't stay open. What's found is kept in
  `~/.local/state/sleepradiopi/survey.json` (written once a round): for
  each place the latest and each finding of the last day (`"day": [[t,
  n]]`), which the key draws as bars; the page's *Last survey* line is
  worked out from the same (the latest `t`, and the places listened to
  within the hour before it). *By itself* (`{"base", "itself": 0 |
  1 | 2 | 3 | 6, "places"}`, the setting `survey_itself`): on the hour,
  that many hours apart, while the radio isn't playing that receiver and
  nobody else is listening to it (another radio in the house: a round or a
  night's calibration nobody asked for leaves such a receiver alone). A
  survey and a calibration never run together, and nothing is reported to
  PSK Reporter from a receiver being taken round.
  *The world outside* (`GET /api/outside`; `conditions.outside()`): a
  tile for each thing known from outside, `{"key", "title", "value", "state"
  (good / fair / poor / alert / quiet), "sub", "says", "alert"}` -- the
  bands (the best heard, or N0NBH's forecast when nothing is), the sun
  (the K index), the aurora, VHF openings -- each left out with nothing
  to go by; and `"alerts"`: what `alert_due()` would say, as things are
  now, with `"short"` words for the page and the `"tile"` it's on. The
  desktop's "The world outside" folder (`box:outside`) asks every two
  minutes: the tiles, a badge of alerts not yet seen (kept in the
  browser; opening the folder sees them), and the menu bar's pill while
  any alert lasts. Tiles open Band conditions; they can't be thrown away
  or put on a button.
  *Earthquakes* (`playback/quakes.py`, `GET /api/quakes`): `quakes.Quakes`
  (a `conditions.Kept`) fetches the USGS's `4.5_day.geojson` and the BGS's
  `MhSeismology.xml` every 15 minutes at most (either may fail alone; kept
  in `quakes.json`, not shown once six hours old): `"world"` the biggest
  first, `"uk"` the latest first, each `{"id", "mag", "place", "t", "lat",
  "lon", "url", "tsunami"?}` and, in `/api/quakes`, `"km"` from the
  locator; only the last `LATELY_S` (12 hours) is shown (`quakes.lately()`;
  `/api/quakes` gives `"hours"`). One tile in `/api/outside`
  (`quakes.tiles()`: `"quakes"`, the world's largest on its face, amber
  from 6, red from 7; its line the UK's latest if there's one, else where
  the largest was), opening the Earthquakes window (`set:quakes`). Alerts (`quakes.alerts()`, through `alerts_now()`):
  `WORLD_ALERT` 6.5 anywhere, `UK_ALERT` 3.0 in the UK, `UK_NEAR_ALERT`
  2.0 within `UK_NEAR_KM` 100 km, and only within `ALERT_FRESH_S` (three
  hours) of it, so one found at start-up that's old isn't said.
  *Warnings* (`playback/ukwarnings.py`, `GET /api/warnings`, `POST
  /api/warnings {"region": "ne" | ... | ""}`, the setting
  `warnings_region`): `ukwarnings.Warnings` fetches the Met Office's RSS
  for the region (`region_for()`: the chosen one, or the one of 16 whose
  middle is nearest the locator; none outside the UK) and the EA's
  `flood-monitoring/id/floods` within `FLOOD_KM` (30) of the locator,
  every 15 minutes at most, kept in `warnings.json`: `"met"` (`"level"`
  yellow / amber / red, `"what"`, `"valid"`, `"url"`), `"floods"`
  (`"severity"` 1 severe, 2 warning, 3 alert; `"where"`, `"message"`,
  `"url"`). One tile, `"warnings"` (the most serious); alerts for amber,
  red, flood warning and severe flood warning, the level in the key so a
  raised one is said again. *My signal* (`playback/spots.py`, `GET
  /api/spots`): `spots.Spots` asks PSK Reporter
  (`retrieve.pskreporter.info/query?senderCallsign=`, the last day,
  reception reports only, `appcontact` the project's page, never the
  owner's address) about `ft8.own_call()`, every 15 minutes at most
  (they ask for five), kept in `spots.json`: the latest spot from each
  station, `{"call", "grid", "km"?, "hz", "band", "mode", "snr", "t",
  "country"}`; shown only while the callsign is the same. Tile
  `"signal"`; nothing said. Each tile opens its own window: `set:sun`,
  `set:aurora`, `set:vhf` (from `/api/rx/conditions`, which now gives
  `"aurora_means"` too), `set:quakes`, `set:warnings`, `set:signal`;
  Bands opens Band conditions, which shows N0NBH's day and night table.
  *QRZ logbook* (`playback/qrzlog.py`, `GET /api/qrz`, `POST /api/qrz
  {"key": "..."}`, `""` to forget; the setting `qrz_key`, in
  `backup.LOCAL` so never in a backup file, and never in any answer:
  `"set"` says whether there is one): `qrzlog.Logbook` POSTs STATUS and
  FETCH (`MODSINCE` a year ago, 250 at a time by `AFTERLOGID`, eight pages at most, `TYPE:ADIF`; `"fetched"` keeps QRZ's reply to it, shown when the list is empty) to `logbook.qrz.com/api`
  every 30 minutes at most, with the user agent QRZ asks for
  (`SleepRadio/VERSION (CALLSIGN)`), kept in `qrz.json` (not the key):
  `"total"`, `"confirmed"`, `"dxcc"` (`pick()`: QRZ's guide doesn't name
  STATUS's fields, so the likely names; `"status"` keeps all it said),
  `"recent"` (from the ADIF: `answer()` takes it whole, plain, escaped or
  URL-encoded; `adif()` reads it by the fields' lengths), `"grew"` (new
  country counts, said as alerts for six hours). RESULT AUTH or FAIL:
  `"refused"`, QRZ's REASON (reading a book needs a QRZ Logbook
  subscription). The tile's there with no key too (`"key?"`), so its
  window can be found.
  *Aircraft* (`playback/aircraft.py`, `GET /api/aircraft`, `POST
  /api/aircraft {"address": "host:port"}`, `""` to forget; the setting
  `aircraft_url`, empty to begin with: no address is in the source):
  `aircraft.Aircraft` (a `Kept`, asked by the keeper every ~30 s, `EVERY_S`
  20) GETs `<base>/data/aircraft.json` (and `receiver.json` once for the
  aerial's place, else the radio's locator: `"from"` says which, and the window says so). `base()` takes `host:port` or
  a URL and keeps only `http(s)://netloc`. It keeps the count, the nearest
  12 with a position (nm, bearing, ft, kt, track, climb) and the callsigns
  of the rest, and any squawking 7500/7600/7700 (an alert, level 2,
  `aircraft:<hex>:<squawk>`). It is a LAN thing, so: no `keep_in` (nothing
  on the card); `status()` never returns an "old" picture (the tile goes
  `OLD_S` = 120 s after the receiver stops answering); `LAN = True` keeps it
  out of the health light's stale-feed list (a radio away from home is not
  "wrong"); `wanted()` is false with no address.
  The other alerts (`alerts(had)`, each said as Notifications allows: the kind `aircraft:<kind>`,
  see notify.py; the emergency squawk is the kind `aircraft`): `aircraft:low:<hex>` (`"low"`: under `LOW_ALERT_FT`
  2000 within `LOW_ALERT_NM` 3, in the air) and `aircraft:watch:<hex>` (`"watch"`: matches
  the setting `aircraft_watch` / `POST /api/aircraft {"watch"}`, parsed by `parse_watch()`:
  a callsign prefix, `#hex`, `#lo-hi`, `mil`; a bad one is a 400). `Aircraft.trouble()`
  (a list of `"aircraft-deaf"`, `"aircraft-range"`) is a feed's own message to the health light
  (health.py asks any feed that has `trouble()`): it answered, but with no aircraft at all for
  `DEAF_S` (an hour); or the last hour's best range is under `DRIFT_RATIO` (35%) of the median of
  the day's half-hour bests (12 h of them needed, 60 nm or more, 20 samples in the last hour).
  The other kinds (`KINDS`: name + what it is, shown in the window with a notification picker and a
  Show switch each; not shown (so never said) = the setting `aircraft_off`, `POST /api/aircraft {"off": [...]}`; `aircraft.OFF`):
  `inbound` (`cpa()`: closest approach from position, track and speed: within `INBOUND_NM` 2 inside
  `INBOUND_MIN` 8 min), `loiter` (`circling()` on the in-memory tracks: `LOITER_S` 15 min within
  `LOITER_NM` 5 of the track's middle; a gap over `GAP_S` ends a track), `descent` (baro rate under
  `DESCENT_RATE` twice running from `DESCENT_FT` less 2,000; kept `DESCENT_SHOWN_S`), `long`
  (`LONG_NM` 250, not from an mlat/TIS-B position), `night` (`near` list under `NIGHT_FT` within
  `NIGHT_NM`, only while `aircraft.QUIET()`, which main.py points at the news quiet hours), `heli`
  (category A7) and `heavy` (A5 low), `busy` (count over `BUSY_X` times the median of the half-hour
  averages, from `BUSY_NEED` of them). All of it (`_tracks`, `_rates`, `_descents`, `_hist`) is in
  memory under `Aircraft._mem`, cleared by `forget()`; `flagged()` gives the scope the aircraft
  with an alert. `GET /api/aircraft` also returns `alerts`, `recent` (`Aircraft.recent()`: the alerts that ended in the last `RECENT_S` 600 s, newest
  first, at most `RECENT_MOST` 5, `{short, hex, call, kind, first, last}`, noted at each fetch by `_note()` in memory under `_mem`), `flagged`, `off`, `kinds`, `now` (the radio's clock)
  and `trails` (`Aircraft.trails()`: each placed aircraft's latest `TRAIL_POINTS` 40 positions from `_tracks`,
  `[nm east, nm north, ft, seconds ago]` from the aerial, oldest first) for the desktop's 3D view (`Air3D`, the
  Flat / 3D switch, `srd.airview`); the desktop asks again every 15 s while the window is open (`refreshLive`).
  *433 MHz* (`playback/radio433.py`, `GET /api/radio433`, `POST /api/radio433
  {"address": "host:port"}`, `""` to forget; the setting `background_url`, empty to begin with): `radio433.Radio433`
  (a `Kept` in `outside_feeds()`, `EVERY_S` 20, `LAN = True`, no `keep_in`: nothing on the card) GETs
  `<base>/433` and `<base>/status` of the receiver's background service (`receiver/sleepradio_background.py`).
  Every device comes with its `readings` (all it says, as rtl_433 reports it), a made-up ID, `real` (the rtl_433 name, the key for
  `known.json`; absent for TPMS) and `name` if the receiver's `known.json` has it. In memory under `_mem`, cleared by `forget()`: the messages per quarter hour for a day (the
  difference of the service's running total between looks; a smaller total = it restarted: counted as none) and
  the readings of every device that reports a temperature every five minutes (`SERIES_S`, keyed by the made-up ID, at most `SERIES_DEVICES`). `status()` is never "old" (the tile goes `OLD_S` after
  the service stops answering) and adds the time since the look to each `ago_s`. `state_word()` says what the dongle
  is doing in words (Scanning / Paused: the VHF receiver is in use / Paused: listening for radiosondes / Starting
  again). Tile `"r433"`; the window is `UI.r433` in desktop.html (signal = a bar and a word, never colour alone).
  The scope's range: the setting `aircraft_range` (0 = automatic, else one of `aircraft.SCOPE_RANGES` 8, 20, 40, 80, 160, 320 nm: every one has
  four rings, range/4 apart), `POST /api/aircraft {"range": N}` (others are refused, nothing changes), returned by `GET /api/aircraft` as
  `"range"` and `"ranges"`; main.py reads it into `aircraft.RANGE` (an unknown value in the file means automatic). The page does the rest:
  at a set range an aircraft beyond it is neither drawn nor listed in the table unless it has an alert (`flagged`) or squawks, which sit on the rim labelled with their distance and stay in the list.
  The Aircraft scope's map is `data/map.json` (made by `tools/build_mapdata.py` from Natural Earth and OurAirports, both public
  domain; ~570 KB: the coast as whole-number delta-coded rings in two layers, towns, airfields), served by `GET /api/mapdata` with
  `Cache-Control: max-age=604800` (read from the image each time, not held in memory; `_send()` no longer adds `no-store` when a
  handler gives its own Cache-Control). The page projects it about the aerial (`/api/aircraft` `"at"`) with the same azimuthal
  equidistant projection as the rings (distance and bearing), so the aircraft, drawn from `nm`/`deg`, sit exactly on it. Nothing is
  fetched from a third party (an earlier build used Esri's tiles; their terms don't allow keeping them, so it was replaced).
  *DEV* (`playback/devfeeds.py`, `GET /api/dev`; no address of its own: the host of `radio433.ADDRESS`, port 8077): `devfeeds.DevFeeds` (a `Kept`,
  `EVERY_S` 20, `LAN`, nothing on the card) GETs `http://<host>:8077/`, whatever a program there is trying out:
  `{"feeds": [{"key", "title", "about", "columns", "rows", "lines"}...]}`, each a table, a log (newest first) or both, and optionally a timeline
  (`"from"`, `"to"`, `"lanes": [{"name", "on", "note", "spans": [[from, to, words, something came of it]...]}]`). Shown raw, cut to size, so a new
  experiment needs nothing new here. Tile `"dev"`, only while something answers; the window is `UI.dev` in desktop.html:
  a feed with lanes opens on `summary()` (what is on now, and a card a lane) above its timeline, its table and log folded away; the picks are in three rows, and
  a feed that has a window of its own (`WINDOWS`) is in the last, with a button to that window.
  *Satellites* (`playback/sats.py`, `GET /api/sats`; handed the same picture as Ships, and it reads the feeds `next`, `sats` and `heard` by their
  columns' names): the passes to come with their tracks (`track()`: eight places, "degrees up bearing;...") and whether the receiver will listen, those
  listened to, and the stations heard (`ft8.who()`, `ft8.path()`; the country from `PREFIXES`). The receiver works out the orbits. Only while its
  `next` feed has a `track` column: with an older receiver there is no tile. Tile `"sats"` speaks of the next pass to be listened to (`pick()`). The
  window is `UI.sats` in desktop.html: the sky as a circle, lines solid, dashed or dotted for heard, perhaps or not; what is up now glides along its
  line a step a second (`tick()`, from the track and the radio's own clock, `"now"`: nobody is asked). *Stations heard* has a map
  (`map()`: the Aircraft scope's projection about the radio's locator, `ScopeMap.ground(at, range, false)`: the coast without the towns).
  *Ships* (`playback/ships.py`, `GET /api/ships`; nothing of its own is asked for: `DevFeeds.fetch()` hands it each picture, and it reads the feed
  called `ships`, by its columns' names): each ship in words (kind, flag from its number, where it's bound: `PORTS`, a UN/LOCODE that isn't there
  is shown as it came), what it's doing (`doing()`), distance and bearing from the aerial (`sondes.aerial()`), and its trail (`_tracks`, 6 h, memory
  only). Shore stations and buoys aren't ships, and a place over `FAR_NM` needs three messages (one garbled message puts a ship anywhere). There
  now: heard within `FRESH_MIN` (30); on the chart until `SHOWN_MIN` (180), as an outline with its age. Tile `"ships"`, only while the receiver gives
  them; the window is `UI.ships` in desktop.html, on the Aircraft scope's map, a shape for each state (never colour alone). No alerts.
  *Radiosondes* (`playback/sondes.py`, `GET /api/sondes`; no address of its own: it uses `radio433.ADDRESS`, so the 433 MHz window's
  `POST /api/radio433` starts and forgets both): `sondes.Sondes` (a `Kept`, `EVERY_S` 15, `LAN`, nothing on the card) GETs `<base>/sondes`
  and `/status`. The service only knows a flight while it hears it, so the radio keeps the newest `KEEP` (8) flights in memory under `_mem`
  (each one's track, merged with the service's, and its highest point, taken from the whole track), with distance and bearing from the
  aerial (the aircraft receiver's own place, else the locator's). `judge()`: climbing / falling / steady while heard; once silent
  `LANDED_S` (300) it is `landed` (last heard under `LANDED_M` 1500 m and it came down 1000 m or more) or `lost`. Tile `"sondes"`; the
  window is `UI.sondes` (the flights table; the scope shares `ScopeMap` with the Aircraft one: built-in map, projection, rings).
  Keeping flights: `POST /api/sondes/pin` `{id, pinned}` keeps a flight (up to `MAX_PINS` 10, exempt from `KEEP`) in
  `~/.local/state/sleepradiopi/sonde_pins.json` (one write per pin/unpin, and once more when a flight pinned while still heard has gone silent);
  `GET /api/sondes/export[?id=]` downloads one flight or all as a `sleepradiopi-sondes` v1 file, `POST /api/sondes/import` reads one back
  (checked in full by `parse()`/`clean()` first; shown as imported; nothing changes if any flight is wrong). `forget()` keeps pinned
  flights, and `GET /api/sondes` shows `sondes.kept()` when the receiver isn't answering. Not part of the settings backup.
  Readings over time: the service's `/sondes` gives each flight's `series_rows`, and `<base>/sondes/series?id=` its rows (`SERIES_COLUMNS`:
  t, lat, lon, alt, vel_v, vel_h, heading, temp, humidity, pressure, batt, snr). The radio asks for a flight's series when the service has
  rows it hasn't, at most every `SERIES_EVERY_S` (300 s) while it is heard and once more when it has gone silent (outside `_mem`), keeps
  `series_from()`'s checked rows thinned evenly to `SERIES_KEEP` (600), and leaves them out of `GET /api/sondes` (only `series_rows`);
  `GET /api/sondes/profile?id=` gives one flight's track and rows. Pins and exports are `sleepradiopi-sondes` v2 (each flight may carry
  `series: {columns, rows}`; v1 files still import, with no readings; on import the copy with more readings stays). The window's
  *The flight in 3D* is `Sonde3D` in desktop.html: a canvas drawn by hand (no library: it works offline), one node kept across the
  window's redraws so the angle, zoom and moment stay; the height stretch is the browser's own (`srd.sd3exag`).
  The window's flight bar (`.sd-bar`, sticky at the top of the window as it scrolls): a carousel of flight cards (`.sd-car`, each a height sparkline from its track), ◀ ▶, Pin, and
  Delete… (`POST /api/sondes/delete {id}`: `Sondes.delete()` forgets it, pinned or not, rewriting the pins file if it was pinned; its id is
  remembered in memory so the receiver, which may still serve it, doesn't bring it back until a restart; an Import brings it back). In the
  3D view `[` and `]` change flight.
  The live console (`SondeConsole`, window `PANEL.sondelive` "Sonde console"): `GET /api/sondes/live?id=&since=` every 3 s (`Sondes.live`: the
  receiver's rows after `since`, its `decoder` and `receiver_busy`, the aerial; nothing kept) and `GET /api/sondes/now` (ids heard in the last
  `ACTIVE_S`, from memory) every 15 s, which opens the console by itself for a flight it hasn't opened for (`srd.sdconsole`). Panels: link
  (SNR, decoder, frame, battery), height, climb (gauge), temperature/humidity/pressure against height, where to point the aerial (bearing,
  elevation with the Earth's curve, slant range), drift, ground track, a landing-time estimate on the way down (2H/v0 (e^(h/2H) - 1),
  H = 7.2 km: the fall slows as the air thickens), and a log (first heard, every 5 km, burst, signal gaps, the dongle taken).
  *Lightning* (`playback/lightning.py`, `GET /api/lightning`, `POST
  /api/lightning {"on"?, "when"?, "ring"?}`, the settings
  `lightning_watch` (off to begin with), `lightning_when`: `off` (muted) | `active` (rings only while the radio plays) | `always` (playing or paused); an old `lightning_bell` is read as always/off): `lightning.Watch`, a thread of its
  own, connects to `wss://ws1|ws7.blitzortung.org/`, sends `{"a":111}`
  and reads each strike (`decode()`: the site's LZW) for `SAMPLE_S` (30)
  every `EVERY_S` (600), staying while one lands within `AREA_KM` (100):
  until `STAY_S` (1200) without one. Only those within `AREA_KM` are kept
  (three hours, `lightning.json`). Tile `"lightning"` (never hidden: "off" while not watching, "wait" until its first
  listen, "locator" with none set; switching it on listens at once). Alerts: within `ALERT_KM` (40) in the last ten minutes, once
  a storm (a gap of an hour makes a new one), "getting closer" when
  nearer than the ten minutes before. The bell (`data/lightning_bell.wav`,
  `lightning.bell()`, rung by `main._lightning_bell` with the speaker's
  `play_clip`) for a storm come within 40 km and again within `CLOSE_KM`
  (10), never in the quiet hours (nothing gets past them). *Quiet hours*: `POST /api/dj
  {"quiet_on", "quiet_start_min", "quiet_end_min"}` (`Station.set_quiet()`:
  live for the news and the birthdays; saved as `news_quiet_*`).
  *How the bands are* (`GET /api/rx/conditions?base=`;
  `playback/conditions.py`): `summary()` takes a receiver's survey (its
  FT8 places no more than two hours old) and who the FT8 reader has heard
  in the last hour, and says each band: good (15 stations or more in one
  slot), fair (5), poor, or nothing heard; open to which parts of the
  world (the survey now keeps `"to": {"EU": 10, "NA": 5}` with each
  place: `conditions.region()` puts a locator in Europe, North or South
  America, Africa, Asia or Australia and the Pacific; a part with one
  station in ten, or two, is named); "only round about" when nobody is
  past 1,500 km; and "busier", "quieter", "has opened" or "has closed"
  against the survey before. *Than usual*: the survey keeps a week of
  each place, one finding an hour (`"week"`, the most heard in the hour;
  left out of `/api/rx/survey`, which the page asks every two seconds);
  `conditions.usual()` is the mean over the earlier days surveyed within
  an hour and a half of this time of day, said once there are two such
  days and the band is 1.6 times that or that fraction of it (`"usual"`,
  `"days"`, `"than_usual"` on each band, and `"than_usual"` for the bands
  all together). *The weather teleprinters* (`"weather"`:
  `conditions.yardstick()`): the survey measures each one's two tones
  over the noise (`calibrate.strength()`, the place's `"db"`), and it's
  said strong (25 dB or more), fair (12), weak or not heard, the lowest
  frequency first; those two figures are first guesses, from one
  recording that measured 42 dB. The page's *By itself* plan includes the
  weather places from now on (choose it again to add them to a plan made
  before). Then one sentence for the lot. A band the
  survey hasn't covered lately is said from the heard list instead ("10
  stations in the last hour"). `"sun"` is NOAA's Space Weather Prediction
  Center's figures (`conditions.Sun`: the planetary K index, the 10.7 cm
  flux and the R / S / G scales, fetched in a thread of its own when
  asked and more than three hours old, kept in
  `~/.cache/sleepradiopi/sun.json`, not said once twelve hours old), with
  what they mean in words. With no internet there's simply no sun line.
  `"forecast"` is N0NBH's (`conditions.Forecast`, hamqsl.com's
  `solarxml.php`, fetched hourly, kept in `forecast.json`, not said once
  twelve hours old): `"bands"` (`"80m-40m"`... each `{"day", "night"}`),
  `"vhf"` (`"6 m"`, `"4 m"`, `"2 m"`: sporadic E in Europe; `"aurora"`),
  `"noise"`, `"xray"`, `"sunspots"`; `"says"` is the one for now,
  `"day"` the sun at the locator (`conditions.daytime()`; 7 till 7 with
  no locator). `"aurora"` is AuroraWatch UK's alert (`conditions.Aurora`:
  `"level"` green / yellow / amber / red, `"site"`, `"where"` and
  `"credit"` from the site's page, asked for only when the site changes;
  fetched every 15 minutes at most -- they ask for three at least --
  kept in `aurora.json`, not said once two hours old; the page credits
  and links them, as they ask). `spoken()` says the forecast when
  nothing has been heard to go by, then any sporadic E and the aurora
  above green.
  With no `base` it's the receiver surveyed latest (`"base"` says which).
  *Alerts* (`POST /api/rx/conditions {"alerts": true | false}`, the
  setting `conditions_alerts`, off to begin with; either key or both in
  one POST): `conditions.alert_due()`, asked first at each such gap, says
  AuroraWatch UK going to amber or red, sporadic E opening on 6, 4 or 2 m,
  or NOAA's R or G scale at 3 or more -- once when each starts or goes
  higher, not again for three hours, and not in the quiet hours.
  *Said by the DJ* (`POST /api/rx/conditions {"say_every_h": 0 | 1 | 2 | 3
  | 6}`, the setting `conditions_every_h`, 0 to begin with): the station
  asks `conditions.say_due()` at each gap between songs where no message
  is due (`Station._bands_due`); it answers once in an hour that's one of
  its hours, from a quarter past, outside the news's quiet hours, with a
  trusted clock, and only if a survey or the heard list gives something
  recent -- then `spoken()`: the two best bands, the others that are
  open, and the sun in a few words (`"spoken"` in the `GET` is what it
  would say now). On the desktop it's the **Bands** window (the menu bar).
  *The finder* (places of mode `"rtty"` or `"cw"`, with `"lo"` and `"hi"`:
  a stretch of band, 150 kHz at most; the page's `MODE_SWEEP` has each
  band's): the receiver is put in the middle of the stretch and its
  waterfall (`/spectrum`: 256 kHz, 250 Hz a bin, ten rows a second) watched
  for five seconds. `active()` keeps what comes and goes -- the best tenth
  of a bin's moments against its worst, 5 dB for Morse, 1 dB for a
  teleprinter (steady while it sends, but not dead steady, as a dongle's
  own whistles every 30 kHz are). Up to six candidates, the strongest
  first, are each tuned to the middle of what's heard and listened to (8 s
  for Morse, 4.5 s for a teleprinter), and `heard_as()` has the mode's own
  reader judge it: Morse if `morse.decode`'s quality is 0.3 or more at 8
  to 45 words a minute; a teleprinter if a pair of tones frames
  (`rtty.read`), which now also wants one tone at a time (`BOTH_MAX`: the
  weaker of the two against the stronger). What's found is `"where":
  [{"hz", "wpm"} | {"hz", "baud", "shift"}]`, the strongest first, beside
  `"n"`. Simpler tests were tried on the air and failed: a tone that comes
  and goes, even with its marks counted and timed, took a carrier with
  noise on it for Morse; framing alone took two steady tones for a
  teleprinter. About twenty seconds a stretch with nothing in it, and
  eight or so more for each candidate.
  *PSK31 found* (a place of mode `"psk31"` given `"lo"` and `"hi"`; the
  page's stretch is from 1 kHz under the PSK frequency to 4 kHz over;
  without them it's the old count of what stands out): too narrow and
  steady for the waterfall, and next to FT8 (on 17 m, 2026-10-14, PSK
  Reporter had PSK31 at 18.0969-18.0980 MHz and FT8 from 18.1003; the old
  count took FT8 for PSK31). So the stretch is listened to straight
  through, 400-2600 Hz of what's heard at a time (2.2 kHz steps), ten
  seconds each, and `psk.heard()` judges: a signal counts only if the PSK
  reader reads at least six letters from it, at least a second apart,
  0.8 sure on average -- the same rule as "What's this?". What's found is
  `"where": [{"hz", "psk" (31 or 63), "text" (the first 30 letters)}]`;
  the key goes to the strongest with it at 1000 Hz. About 35 seconds a
  band.
  *A name of your own* (the **Name…** key in a receiver's window; `POST
  /api/rx/name {"base": "http://192.168.50.4:8075", "name": "Short
  wave"}`, an empty name for its own again; kept in the settings as
  `receiver_names`, and given with `/api/radio`): what the receiver is
  called in Receivers, on its window, and in what's said about it. A
  receiver of your own is otherwise its address, and two on one computer
  differ only in the port.
  *Pictures: SSTV and weather fax* (the **SSTV** and **Fax** keys in a
  receiver's window; `POST /api/rx/pictures {"on": true | false, "mode":
  "sstv" | "fax"}`, `{"begin": true}` to read a chart from now, `{"end":
  true}` to finish the one being read; `GET /api/rx/pictures` for what
  it's doing and the pictures kept, `GET /api/rx/pictures/N.png` for one of
  them as far as it has come). Both send a picture as a tone whose pitch
  is the brightness, 1500 Hz black to 2300 Hz white, a line at a time. The
  pitch is followed by moving 1900 Hz to nothing, low-passing, and taking
  how fast the phase turns; a dot is the mean pitch over its share of the
  line (`audio/sstv.py`).
  SSTV: a picture's header (1900 Hz, then eight bits at 1100 and 1300 Hz)
  names its mode -- Martin M1 and M2, Scottie S1, S2 and DX, Robot 36, and
  PD 50, 90, 120, 160 and 180 are read -- and the lines are laid out by
  the clock from there, each nudged a quarter of the way to where its
  1200 Hz sync pulse really is, so a transmitter with a clock that's out
  doesn't give a slanted picture. The picture grows on the page as it's
  sent. One joined after its header isn't read (not yet).
  Weather fax: 120 lines a minute, 1024 dots kept to a line. A chart is
  waited for by its 300 Hz start tone; the phasing lines after it (white,
  with a black bar at the edge) say where a line begins; the 450 Hz tone
  ends it. *Start now* reads one already under way, its lines beginning
  wherever they happen to. The weather services' frequencies are keys in
  *Where to listen* (tuned 1.9 kHz under each in upper sideband, so black
  is 1500 Hz and white 2300).
  The reading is in a process of its own (`audio/pictures.py`), which
  passes back each new line; the last eight pictures are kept and made
  into PNG files when the page asks. A finished one is written to the card
  as a PNG (`~/.local/state/sleepradiopi/pictures/`, with `pictures.json`
  saying what they are: once, when it's finished) and read back at
  start-up (`unpng()` reads the PNGs `png()` writes).
  *Joined late* (`sstv.find_late`): with no header, a picture under way is
  known by its sync pulses -- the mode's length, at the sync's pitch, five
  in a row one line apart to 0.4% (446.4 ms is Martin M1, 428.2 Scottie
  S1...), with pitch between them that's nearly all between black and
  white (noise alone dips to the sync's pitch dozens of times a second,
  and some five of those are always a line apart). It's begun from the
  first of them, named "... (joined late)", and ends when eight lines in a
  row have no pulse; Robot 36 says which of a pair a line is by the pulse
  after its brightness. A picture ended by hand isn't begun again from
  what's left of it, nor a finished one from its own last lines.
  *Clean* (`GET /api/rx/pictures/N.png?clean=1`, `pictures.clean`): each
  dot becomes the middle one of the nine about it; the picture kept is as
  it was read. *Slide* (`POST /api/rx/pictures {"slide": 0.37, "n": N}`):
  chart N's lines begin that far across it, so it's turned round to put
  that at the left edge -- a finished one where it's kept, one still
  coming in the reader (`Fax.rephase`), which lays the rest out to match.
  *Hellschreiber* (`"mode": "hell"`, the **Hell** key; `sstv.Hell`): the
  strongest narrow tone in what's heard is found and its strength
  followed (the record the reader keeps is that, not the pitch); when
  it's being keyed a tape is begun. A column is fourteen dots at 245 a
  second, printed twice one above the other, 315 columns (18 seconds) to
  a strip, a dot two across and down; a strip with nothing on it isn't
  kept, the strip being printed is passed on afresh each second, and nine
  seconds without ink ends the tape.
  *One reader at a time:* Morse, FT8 / FT4 and PSK31 / RTTY each have
  their own place on a band, so switching one on switches the others off
  (each of those calls answers with all three: `{"cw", "ft8",
  "keyboard"}`).
  *What's this?* (the key in a receiver's window; `POST /api/rx/identify
  {"hz": where it's tuned, "mode": "usb"}`, then `GET /api/rx/identify`
  until its `"state"` is `"done"`; `audio/identify.py`): the radio listens
  to what it's playing for twelve seconds and names it, in a sentence.
  Three things are put together. *Where it is*: a list of what's usually
  where -- the Morse, data and speech parts of each amateur band, FT8's,
  FT4's, WSPR's and PSK31's own frequencies, the broadcast bands, the
  aircraft's and the ships' bands, the time signals, the weather charts
  and the weather teleprinters (and on VHF the airband, marine, 2 m and
  PMR). *How it sounds*: what stands out of the noise, how wide each
  thing is, whether it's there all the time or comes and goes, and
  whether the whole swells and wanders about as speech does. *What the
  readers make of it*: the readers are the judges -- it's Morse if the
  Morse reader reads it, a teleprinter if a pair of tones frames, PSK31
  if it says letters it's sure of, a picture if the header or the line
  pulses are found. How sure is always said (`"sure"`): `"read"` when a
  reader read it (with what it read), `"likely"` when it's by the place
  and the sound (FT8, FT4 and WSPR, which keep to their own frequencies;
  speech; a broadcast station; a time signal; a weather chart service
  between charts), `"guess"` for what it can only describe (a block of
  data so many Hz wide, a tone keyed any old how) and `"nothing"` for
  noise -- when it still says whose place it is. If one of the readers'
  keys reads it, it says which (`"key"`). Rules worked out against the
  air, not a trained network: it runs in a second or two, in a process
  of its own at low priority, and can say why. It listens to what the
  *radio* is playing, so the receiver has to be on the radio (not
  paused); an AM or FM detector gives it little to go by but speech and
  the place.
  *Calibrate* (the key in a short-wave receiver of your own's window;
  `POST /api/rx/calibrate {"base": "http://the-receiver:8074"}`, then `GET
  /api/rx/calibrate` until it's done; with `"ppm"` and `"trim"` it sets
  those instead, which is how it's undone): the radio takes the receiver
  round the short-wave broadcast bands (`playback/calibrate.py`). In each
  it finds the strongest carriers in the receiver's own waterfall, tunes 1
  kHz under each one's place on the 5 kHz raster in upper sideband, and
  measures the carrier as a tone: 1000 Hz when the receiver is right. The
  German weather service's teleprinters are measured too (the middle of
  their two tones). The errors lie on a line against frequency: its slope
  is what the dongle's parts-per-million setting is out by, and what's left
  is the trim. Not every transmitter is where it should be (some are 30
  or 40 Hz out, the odd one hundreds), so the line is the one most of them
  agree on -- the middle slope, the middle of what's left -- and a station
  well off it is left out. With fewer than four
  stations, or all within 4 MHz, only the trim is moved; with fewer than
  two that agree, nothing, and it says so. Nothing is changed either if
  those gone by don't come within 40 Hz of the line, or if they ask for
  more than 20 parts per million at one go: one evening every station
  above 15 MHz stood 440 Hz below the rest (why isn't known yet), a line
  went through both lots, and the receiver was left 400 Hz out.
  So the broadcast stations are the second choice now. *The first is FT8
  against a KiwiSDR:* if one is among the radio's stations (the first of
  them is used) and the radio can read FT8, each band's FT8 frequency from
  80 to 15 m is listened to a 15-second slot at a time (the same slot) on
  the receiver and on the KiwiSDR at once -- one slot if that finds three
  stations in common or the KiwiSDR hears next to nothing (a closed band),
  up to four where the KiwiSDR hears plenty and the receiver little, as on
  a poor aerial at night -- (the KiwiSDR's sound isn't played), both are decoded,
  and for every station heard by both in the same slot the difference
  between where its message is in ours and in the KiwiSDR's is the error
  there -- to a Hz or two, the KiwiSDR being on frequency by GPS. Three
  stations in common make a band count (or two that agree within 10 Hz);
  two bands are enough for the trim, four across 4 MHz for the ppm as
  well; and if only one band is open to both and the broadcast stations
  won't do either, that one band moves the trim. About three minutes. With no
  KiwiSDR saved, or fewer than two bands open to both, it's the broadcast
  stations after all. (What the "stations" above 13 MHz that stood 440 Hz
  low turned out to be: not stations. A KiwiSDR heard no carrier on any of
  those frequencies. They were made in the receiver itself, by strong
  signals on a long wire at night, which is why their error went with
  their frequency and why they came and went by the hour.) The receiver keeps what's set
  (its `POST /calibrate`). About a minute and a half; the receiver is put
  back where it was; if the radio is playing it, the round is heard.
  *By itself* (`POST /api/rx/calibrate {"base", "itself": "never" | "night"
  | "listening"}`, the setting `calibrate_itself`, `"itself": {"plan",
  "log"}` in the `GET`): the `Keeper` in `playback/calibrate.py` starts the
  same job for the receivers chosen -- `"night"`: once a night between 3 and
  5 by the radio's clock, while the radio isn't playing that receiver;
  `"listening"`: once the radio has played it for half an hour, then every
  three hours while it stays on -- never while another calibration runs,
  and keeps the last dozen results. Nothing is reported to PSK Reporter
  while a calibration has the receiver. The decoding is ft8_lib's `decode_ft8` (MIT, built into the image:
  `package/ft8-lib`), run at low priority on each slot: about half a second
  of one core on the Zero 2 W's processor. The sound a receiver sends is
  late, by how much depending on how it comes: half a second from a
  receiver the radio tunes itself, three or four from one played through
  the radio's buffer -- and the decoder only reads a slot cut within a
  second or two of right. So until something is read each slot is cut four
  ways (1, 3, 5 and 7 seconds late) and the cut that reads most is taken;
  after that the cut follows what each message says of how far into the
  slot it began, and one decoding a slot is enough. A few slots with
  nothing, or a stream begun again, and it looks all four ways again. The
  radio's clock should be right to a second or so, which it is with the
  network's time (an error is only more delay to this). `GET
  /api/rx/ft8?since=N` gives whether it's on, the mode, whether this radio
  has the decoder, the slots read, and the messages after number N (each
  with its slot's time, strength, and pitch). Receive only: nothing is
  sent, on the air or to any website (`audio/ft8.py`).
  A receiver of your own can be monitored too (the *Monitor* key in its
  window): what it's doing just then -- a band, a held channel or one
  frequency -- comes over the programme whenever a squelch opens, named by
  its channel, at the level rooms are. A transmission has to last 0.4 s to
  count (a click or a burst of noise doesn't dip the music), one receiver
  is monitored for one thing at a time, broadcast FM or a receiver with its
  squelch off can't be (they never go quiet), and while the radio is tuned
  to that receiver itself the monitor leaves it alone and comes back to it
  afterwards (`playback/monitor.py`, `ReceiverWatch`).
  *Music under a room* (0-100%, 10 to begin with) is how loud what's playing
  stays while a monitored room speaks: `POST /api/rooms/music {"level": 0-100}`,
  and the *Music −* / *Music +* keys in a room's window.
  `POST /api/rooms/level {"level": 25-150}`. `GET /api/rooms`, `/api/rooms/search?q=`,
  `POST /api/rooms/callsign {"callsign"}`; `playback/room.py`, `rooms_dir.py`.
- **Find a receiver** — in the Stations folder's toolbar (and the Receiver
  folder's): other people's receivers on the internet, from the public
  directory at receiverbook.de (fetched once a day and kept; OpenWebRX and
  KiwiSDR -- WebSDRs need a browser, so they're left out). Search by place,
  callsign or country. *Nearest to this* on any result makes that spot
  "here": from then on the nearest come first, with their distance (the
  page remembers it; the radio never needs to know where it is). *Tune…*
  asks the receiver about itself -- an OpenWebRX its bands, a KiwiSDR how
  many places are taken -- then a frequency and a mode, and *Listen* or
  *Save as a station*. `GET /api/receivers/search?q=&kind=owrx|kiwi&near=LAT,LON`
  and `/api/receivers/info?url=` (only for a receiver that's in the
  directory).
- **Wi-Fi** — the connection; saved networks (the card's, and ones added
  here — kept as WPA keys, never passwords); *Find networks*; add or remove
  one; the hotspot's name and password (SleepRadio-Setup / sleepradio to
  start with); *Try saved networks now* while it's a hotspot; **Without
  Wi-Fi** (a ten-minute trial, or off for good, for a radio that lives
  where there's none: it then starts with the Wi-Fi down; the knob held
  and turned right, left, right, or the service menu's 2, turns it back on);
  **Fixed address** (for a router with no reservations left: one network, an
  address outside the router's DHCP range, gateway and DNS; *Use what it has
  now* fills them in; checked for a clash and the gateway before it's kept,
  automatic again if not; never synced; `POST /api/wifi/static`, `{"off": true}`
  to go back; the page follows the radio to its new address). See
  `sleepradiopi/wifi.py` for how the manager decides.
- **Updates** — the radio's version; *Check for updates* looks at the latest
  GitHub release (`update_source`) and *Install* puts it on (see the
  top-level README): the music carries on while it downloads, the DJ says
  when it's restarting and afterwards that it's been updated -- or, if the
  new version didn't come on air, that it went back. Installed on a
  **paused** radio, it says nothing and comes back paused: the show runs
  unheard (speaker off, in real time) until music has played and the update
  is confirmed, then stops (a `stay-paused` file in `/data/radio/.update`,
  read once at the next start). **After a power cut** (`restart.py`) a
  radio comes back as it was: paused stays paused, with no chime; and at
  night (the day/night times of the buttons, 21:00 to 07:00 unless changed)
  one that was playing comes back quiet too, its noise included, until it's
  played. A restart asked for, or switching on after *Shut down*, plays.
- **The Wi-Fi gone** (a router restarting): a station or podcast waits for it
  (up to 10 minutes) and carries on by itself. By day a playing radio says
  the Wi-Fi has gone, and that it's back; at night nothing is said, and a
  station that stays silent is paused, never swapped for the show.
- **DJ lines** — the lines the DJ says before introducing a song when a
  theme's *70s hooks* are on: the 78 that come with the radio, and your own
  (they join the shuffle on every theme with hooks on). Every line can be
  managed: your own are added, **edited** in place and removed; each 70s line
  can be **edited** (said your way) or **switched off**, and *Restore* (or
  *Restore all*) puts it back as it came. The 70s changes are kept as this
  radio's changes over the shipped list (`dj_hooks_changes`: {the line as it
  comes: {"text"} or {"off": true}}), so a new release's lines still arrive;
  `GET/POST /api/dj/hooks` {"own"?, "changes"?}. Paired radios that share
  themes share both, edits and deletes included (an edit to your own line
  travels as one removed and one added). From The DJ, or a theme's Settings:
  *DJ lines…*.
- **Other radios** (`sleepradiopi/sync.py`) — radios find each other on the
  network (each says it's there about once a minute, and asks who's there
  when it starts: a small UDP broadcast on port 47474) and can be **paired**,
  from the list or by address. Paired radios keep **everything they can
  share** the same, **both ways** -- stations and receiver names, themes
  (Default's DJ settings too), playlists, programmes, messages and their
  times, birthdays, podcasts followed, the DJ's own lines, the **theme
  jingles** (the files themselves: one a radio hasn't got is fetched from the
  other, one deleted on either goes from both; matched by
  size and a checksum of the contents, so a changed one is caught too), the **voice packs** (only ever
  added: a voice one radio lacks is packed by the other and installed as an
  upload is; one of the same name is never replaced, none is deleted), the
  **Wi-Fi networks** added on the page (their WPA keys: only ever added, at
  the end of the list, never removed, and only told to a paired radio asking
  from its own address; never kept in the sync's own files), and the radio's other settings (the
  DJ's, alerts, the outside tiles, callsign and locator...): every few minutes (or *Sync
  now*) one reads the other's, merges the two against the state they last
  agreed on, and both take up the result -- so an add, an edit or a delete on
  either ends up on both, with no clocks involved (the same item changed
  differently on both: a change beats a delete, else the same fixed rule on
  every radio). Each kind of thing is agreed on separately: if one can't be
  brought into line (a jingle that wouldn't arrive), only that kind merges as a
  first sync does next time. The first sync with a radio only adds, never deletes, and
  each saves a backup first (*Before syncing with ...* in Backups); a sync
  that would delete much of a list is **held** until *Sync anyway*. Each
  radio's own stays its own: its hardware and how it's set up (speakers,
  amp, EQ and speaker sounds, buttons, knob, glow, meter), its volume and what
  it's playing (theme, noise), programme mode, the receiver jobs one radio
  does (reporting, surveys, calibrating), and which voice its DJ and news use
  (each radio's choice of the voices both have; the ebook voice is shared, and
  taken up once that voice is on the radio). A **programme** is copied both ways, but whether it
  starts by itself is each radio's own: one that arrives from another radio
  arrives switched off. On a first sync, a setting someone set beats one never
  set. What a sync changes is taken up at once, with no restart. A
  radio with a web password doesn't sync. Its id (`radio_id`) and the radios
  it's paired with (`sync_peers`) are its own (not in a settings file); what
  was last agreed with each is `sync-base.json` beside the config.

  **The media** -- music, On demand, audiobooks, ebooks -- are shared only
  with a paired radio both have ticked them for (*Share* in Other radios,
  `POST /api/sync/media {"id", "kinds"}`: set on both radios at once, so the
  other must be on and have this version; it asks that radio with `POST
  /api/sync/media-set`, taken only from that radio's own address; kept as
  `media` in its `sync_peers` entry). Nothing is shared until ticked, so a
  radio updated to this version shares no media until asked. Each library is
  a collection of its files by **name and size** (no checksums: a whole
  library can't be hashed on a Zero), only the files that radio's storage
  takes (what plays there, and cover pictures). A sound file counts without
  its extension, so the same track as a FLAC on one radio and an MP3 on the
  other is one item, and where two differ **the smaller wins** on both (an
  MP3 replaces the FLAC). The merge is the same three-way one: the first time
  it only adds (a replaced FLAC aside), after that a file deleted on either
  goes from both and the *held* guard applies. The copying is done in the
  background, after the exchange, by one worker: the deletes first, then a
  **room check** (all of it must fit, keeping the card's reserve, or it's held
  with what's needed, nothing half-copied), then a file at a time, **waiting
  while the radio plays** (the speaker or a browser listening). What the two
  agreed on is kept only once every file has arrived, so a copy cut short
  never turns into deletes; and a library still being copied into doesn't hold
  up the rest of a sync (it's left for the next one). A file deleted here
  from the page while a library isn't yet agreed (a copy still going) is
  remembered: it isn't taken back from the other radio, which is told to
  delete it too, until the two agree (then deletes go by what was agreed).
  Each library's file list is kept between its changes (and read again at
  least every 30 minutes), so answering a sync doesn't walk the card while
  the radio plays. **Fingerprints first:** a sync asks the other radio for
  each kind's fingerprint only (`GET /api/sync/state?for=<id>&digests=1`: a
  few hundred bytes, plus whether it's playing, `busy`), and then only the
  kinds that differ, or aren't agreed by both, in full (`&only=a,b`; `POST
  /api/sync/adopt` then carries just those, and the rest of what was agreed
  stays as it was). An unchanged library list is never sent again: a whole
  exchange of everything (280 KB on Nightingale, most of it the music list)
  every few minutes stalled the sound on a Zero for long enough to be heard.
  A library list that does differ **waits while either radio plays**, for
  at most `MEDIA_HOLD_S` (2 hours), or until *Sync now*. A radio from
  before this sends everything as it did, and it still syncs. A library
  list's fingerprint is kept with the list (`_digests()`). How it's going is shown
  under each paired radio (`media_status` in `GET /api/sync`); a sync every
  few minutes starts the copying job afresh, and its count of files carries
  on from the one before. Turning a kind
  off forgets what was agreed for it: shared again later, it starts as a first
  sync.

  **What's shared is chosen** (since 1.9.97), a tick each in the window for
  each paired radio: stations and receivers; themes with their jingles and
  your DJ lines; playlists; programmes; messages; birthdays; podcasts; voices;
  Wi-Fi networks; the settings in four groups (DJ and news, ebook reading,
  station identity, the world outside); and music, On demand, audiobooks and
  ebooks. A new pairing shares all but the media; one paired before keeps what
  it shared. A tick is set on both radios at once (`POST /api/sync/share
  {"id", "share", "paused"?}`, asking the other with `/api/sync/share-set`
  from its own address), so both must be on; something newly ticked saves a
  settings backup on each radio first (*Before sharing ...*) and its first sync
  only adds; unticked, what was agreed for it is forgotten (each keeps what it
  has). **Pause syncing** stops all syncing with that radio, both ways, copying
  too, until *Resume*. The window warns beside a tick where something shared
  uses something that isn't (a programme playing a playlist, a playlist of
  music), and for a settings group that differs it says which settings and how.

  **Places in books and podcasts** (since 1.9.99, its own tick, off until
  ticked): where each audiobook, ebook, podcast episode and kept On demand
  thing was left, and which episodes were heard (`book-positions.json`). Only
  ever added or moved on: where both radios have a place for the same thing,
  the one saved later wins, so it's shared only between radios whose clocks
  are set (`clock_trusted`: one that isn't keeps out), and the book playing on
  a radio is never moved under it. **Recent syncs** (the window's fold-out):
  the last 20 syncs with each radio and what each changed, a run of the same
  shown once; kept in memory only, so nothing more is written to the card.

  **The window** (`GET /api/sync?live=1`, asked every few seconds while it's
  open) shows, for each paired radio, every thing that can be shared: whether
  it is, how many each radio has (this radio's now; the other's as of the last
  sync, which records both sides' counts and the other card's free space), and
  a status in words -- *Same* (agreed at the last sync and unchanged since),
  *Changed here*, *Not agreed yet*, *Copying*, *Waiting* (a radio is playing),
  *Held* (no room), *Not shared*. A sync shows its steps (asking, comparing,
  sending) and a copy its progress by bytes, files and time left, whichever
  radio is doing it (each asks the other, `GET /api/sync/progress?for=`); the
  Other radios icon carries a badge meanwhile (`sync_busy` in `/api/status`).
  **Kept to each radio**, never synced, since 1.9.96 also the room's and the
  speaker's settings: news quiet hours, room level, noise reduction, the
  announcer's volume, even out the volume, the start-up sound, notifications,
  the lightning bell and the desktop picture (each radio keeps the value it
  had).
- **Backup** — *Save settings* downloads everything above plus the volume
  as one JSON file; *Load settings* puts it back (after re-flashing the
  card, or onto a second radio). The file is checked before anything is
  written, and a radio's own set-up (folders, port, sound device, pins) is
  never saved or loaded. Most settings apply at once; others restart the
  station (only where `SLEEPRADIOPI_SUPERVISED` is set, as the service and
  the appliance image do; otherwise at the next start).
- **Restart** (beside Shut down, Settings → Restart or shut down) — for when something seems stuck: the radio goes quiet, restarts and is back in about a minute; the page waits and reloads itself when it answers again (the same root helper, `power-request-watch`, watching `/run/sleepradiopi/reboot`).
- **Remote access** (Settings → Remote access, appliance image only) — off until
  switched on and given a Cloudflare tunnel token (`sleepradiopi/remote.py`:
  `/data/cloudflared/token` mode 600, never sent back; `enabled` is a file).
  The root service `remote-access-watch` runs `cloudflared` as user `radio`
  when both are there, the clock is set and the radio has been up two
  minutes; its state is in `/run/sleepradiopi/remote-status` and cloudflared
  answers `/ready` on 127.0.0.1:20241 once connected. A request that carries
  Cloudflare's headers (`Cf-Connecting-Ip`, `Cf-Ray`, `X-Forwarded-For`) is not
  "the radio itself", so the web password still applies through the tunnel.
- **Shut down** — turns the radio off safely before unplugging (appliance
  image only: the station isn't root, so it creates the file named by
  `SLEEPRADIOPI_POWER_REQUEST`, which a root service watches).
  *Every tile always shows* (`conditions.with_placeholders()`, used by `GET /api/outside`, in `TILE_ORDER`):
  one with nothing to show is a greyed empty tile (`"empty": true`: "no data yet", "no receiver set",
  "set the callsign") that still opens its window, so a setting is never hidden until something happens.
  *Notifications* (`playback/notify.py`, `GET`/`POST /api/notify {"modes": {kind: "off"|"active"|"always"}}` or
  `{"test": kind}`, the setting `notify`; lightning's is `lightning_when`): each kind of alert is muted, armed
  while the radio plays, or armed while it plays or is paused; the quiet hours beat all three (nothing breaks
  through). `Notifier` (a thread, every 30 s) takes `conditions.alerts_now()` and says each armed one once
  (again when higher, or after `ALERT_AGAIN_S`) in Flite's voice (`main._say_alert`: `FliteTts`, levelled with
  `pcm.speech_pcm`, played with `play_clip`, so it works with the DJ off and without the neural worker); a held
  back one is not marked said. Lightning keeps its bell (`main._lightning_bell`), which now says how near the
  storm is after it (`lightning.near_words`). A kind not set follows the old `conditions_alerts` switch, except
  the aircraft's own kinds (`aircraft:low`, `aircraft:watch`... one per `aircraft.KINDS`; `kind_of()` maps an
  alert's key to its kind), which start muted. `GROUPS` heads the Notifications window's sections; every
  tile's window has an "Alerts" group (`notifyGrp`) with the same picker (`notifySelect`). The modes are each
  radio's own (not synced, like the quiet hours), and so is every other notification setting since 1.9.105
  (`lightning_when`, `aircraft_off`, `conditions_alerts`: `sync.RADIO_OWN`); a settings file still takes them
  up at once (`routes_system.apply_outside`, with the aircraft's watch list and range, which do sync). The
  DJ no longer says alerts in the gap (only the periodic band report). Window: Notifications (The world
  outside's toolbar and The DJ), and each feed's own window has its row.

### Tuning the speakers

The [spectrum analyser](https://dylan7474.github.io/SleepRadioPi-OS/) (source in
[`sleepradiopi/web/analyser/`](sleepradiopi/web/analyser/)) is a web page for a laptop or a
phone. It listens through the device's microphone and suggests the speaker EQ and low cut.

**The easy way:** on the radio's desktop (a phone can open it too), the
Speakers window → **Tune speakers…**:

**With no internet** (e.g. on the radio's own hotspot) the radio serves its
own copy of the analyser at `/analyser/`. Chrome only lets a page use the
microphone on a secure (https) address, so once per phone: open
`chrome://flags`, enable **Insecure origins treated as secure** and add the
radio's addresses (`http://sleepradiopi.local`, and `http://192.168.4.1` for the
hotspot), then relaunch Chrome. After that **Tune speakers…** opens the radio's
own copy (the flag makes the radio's page count as secure, which is how it
knows); without it, it opens the GitHub copy, which needs internet. The
radio's copy explains the flag, with its own address, if the mic is blocked.

1. It opens the analyser in a new tab and the radio plays its **tune** test
   sound: 5 s of quiet, then 10 s of hiss, three times.
2. Hold the phone about 50 cm in front of the radio and tap **Start**.
3. The analyser listens for a quiet stretch followed by the hiss starting,
   measures both, and shows its suggestion.
4. **Apply on the radio** opens the radio's desktop with it in the Speakers
   window, ready to **Apply** or **Undo** (the hiss stops).

Because it detects the hiss by ear, it doesn't matter when you tap Start.
If it starts listening in the middle of a burst, it waits for the next.

**Seeing the sound:** the desktop's Speakers window → **Frequency display…**
shows what the speaker is being fed, after the EQ and low cut, as 28 bars (31 Hz to
16 kHz in thirds of an octave), live or as a slow average, each with a falling peak
mark. The phone app's **Frequencies** screen shows the same bars (**Sent**) and, with
its microphone on, **Heard**: what reaches the listening spot, lined up with Sent in
the middle, so the gaps between the two are the speaker and the room.

**The most usable bass and treble** (phone app, Radios → **Bass and treble**): over
a steady hiss through the EQ (`"steady"`), each bass band (125, 62, 31 Hz) and treble
band (4, 8, 16 kHz) is raised 2 dB at a time while the phone listens; a band stops at
the step where the boost no longer stands out in what's heard (judged against the
middle of the sound, because the radio turns everything down for its biggest boost),
makes the speaker buzz or rattle (its harmonics rise in what's heard, not what's sent),
or makes the 5 V supply dip (`power_dips`, from the Pi's `rpi_volt` alarm). It runs at
the volume you listen at, from a clean slate (the sound's cuts kept, its boosts reset).
An optional **hearing check** (three beeps per pitch, 1-16 kHz, quieter each time they're
heard; remembered on the phone for each radio) works out how much treble lift the
listener's ears want (half the loss against ISO 226 normal hearing, the hearing-aid
half-gain rule; nothing at all for a pitch not heard). The sound it suggests gives the
treble that, the bass a little (125 Hz at most +2, nothing below what the speaker plays),
never more than the speaker usefully takes, and keeps the loudness the boosts cost within
the listener's choice: **Louder** (3 dB), **Balanced** (5 dB, about the Rock preset) or
**More treble** (8 dB), the radio turning everything down by its biggest boost. Every
boost costs loudness: the first versions, without that limit, suggested +12 dB of treble
and were quieter at full volume than Rock. Needs 1.9.88.

**With the phone app** (Sleep Radio Remote, Android): Radios → **Tune the
speaker** measures whichever radio the app is controlling. The radio plays its
**sweep** test sound three times while the phone listens from three places round
where you sit (the phone's own microphone, Android's unprocessed source); the
app divides the known sweep out of each recording, averages the three, and
suggests the ten bands and a low cut: warm (a little more low bass), more
treble, and no boom: 125 and 250 Hz are only ever cut, and nothing below what
the speaker can play is boosted (a low cut goes there instead). **Listen**
switches between the radio's own sound and the new one (`"save": false`, so
nothing is written while you try), **Adjust** steps each band by ear, and
**Save** keeps it as one of the radio's sounds and uses it. Needs the radio on
1.9.87 or newer. There's no measurement microphone, so above about 7 kHz the
treble lift is a preference rather than a measurement.

**By hand** (any test sound, any timing):

1. Put the laptop about 50 cm in front of the radio and press **Measure the
   quiet room**.
2. Press **Pink noise** on the radio's page (Settings → Test sounds and the knob; it
   bypasses the EQ and low cut, so it's the bare box), then **Measure the
   radio**.
3. It suggests an EQ setting (applied to the ten bands) and a low cut, and draws the curve it
   predicts with them.
4. **Send to radio** opens the radio's page (at the address you give it,
   `sleepradiopi.local` by default) with the suggestion in the address,
   `#tune=bass,mid,treble,lowcut`. The page shows it next to the current
   settings, and nothing changes until you press **Apply**. **Undo** puts
   the old ones back, so you can compare them by ear. Or **Download
   settings file** and load it with Settings → Save or load settings → Load settings…

How it decides:
- **Sound** picks what it aims for: *Warm, like a radio* (the default: up
  to +6 dB of bass below ~350 Hz and a little treble) or *Neutral*
  (flat). Flat sounds thin on small speakers.
- The low cut is where the box has fallen 10 dB below its mids. If the mic
  can't hear the radio that low over the room's noise, it can't tell, so
  it suggests the gentlest (100 Hz) and says so. Try 120 or 140 Hz by ear.
- The EQ is the whole-dB setting that gets closest to the target. It is
  worked out through the same filters the radio uses (`audio/eq.py`).
- Boosts cost more than cuts, so small speakers aren't pushed.
- Only frequencies at least 10 dB above the room's noise count, from
  150 Hz (or just above the low cut) to 12 kHz. The bass shelf is at 200 Hz
  (the box plays little below ~150 Hz), inside what the mic hears, so the
  suggestion covers bass too; the low cut is still worth checking by ear.

A laptop mic hears little below ~150 Hz. **Mic → Typical laptop mic** adds
back a rough guess at what it misses. A measurement mic's calibration file
(like a UMIK-1's) is exact.

The page is on GitHub Pages rather than the radio because browsers only let
an HTTPS page use the microphone, and the radio's page is plain HTTP. For
the same reason it can't send the settings to the radio itself. It opens
the radio's page with them instead, and you apply them there.

### API

All JSON. What the page uses, for scripts and testing. With a password set,
everything but the page itself and the login needs the session cookie
(except from the radio itself):

| Request | Does |
|---|---|
| `GET /api/auth` | `{"protected", "logged_in", "local"}` |
| `POST /api/login` / `/api/logout` | `{"password"}` → a session cookie (401 if wrong) / forget it |
| `POST /api/password` | `{"password": "..." \| null}` — set, change or remove (needs to be logged in) |
| `GET /api/log` | The radio's log (`logview.py`; the desktop's Settings → Log): `?level=problems` (warnings and worse; else everything), `?q=text`, `?lines=n` (to 1000) → `{"exists", "lines": [{"t", "level", "who", "text"}], "matched", "shown", "truncated", "system_up_s", "program_up_s"}`. On the appliance syslog's file is in memory (`/var/log` is a link to the RAM disk `/tmp`): reading it writes nothing to the card, and a restart clears it |
| `GET /api/health` | The "something's wrong" light (`health.py`): `{"level": "ok" \| "warn" \| "bad", "issues": [{"key", "level", "short", "says"}]}` |
| `GET /api/status` | What's on air, next, history, the library, the voice, the speaker (volume, playing, mono, EQ, low cut, sleep timer, test sound), artist/list playing |
| `GET /api/spectrum` | The frequency display: `{"hz": [31.5 … 16000], "db": [...], "live": bool, "power_dips": n | null}`, the 28 third-octave bands of what the speaker is fed (after the EQ and low cut, before the volume, mono) in dB against a full-scale sine. The radio only keeps the samples for 5 s after each ask (audio/spectrum.py). |
| `POST /api/speaker` | Any of `{"volume": 0-100}`, `{"step": n}`, `{"knob_mode": "auto" \| "fine" \| "normal" \| "coarse"}`, `{"pause": true \| false \| "toggle"}`, `{"sleep": minutes}` (0 = off), `{"mono": bool}`, `{"noise": true \| false \| "toggle", "noise_kind": "pink", "noise_mix": 0-100}`, `{"eq": {"bass": dB, ...}}`, `{"eq_slots": [name \| null, x4]}` (the sound each button picks in EQ mode), `{"eq_auto": bool, "eq_by_type": {"music" \| "radio" \| "audiobook" \| "ebook" \| "podcast": name \| null}}` (the sound each kind of audio gets), `{"highpass": Hz}`, `{"evenness": "off" \| "gentle" \| "strong"}`, `{"test": "bass" \| "sweep" \| "pink" \| "left" \| "right" \| "sides" \| "phase" \| "tune" \| "stop"}` (a radio that was paused is paused again when the test ends or is stopped); `"steady"` is pink noise that goes through the EQ (the phone app's usable bass and treble), and `{"test": "tone", "hz": 20-20000, "db": -90..0}` plays three short beeps (its hearing check). Add `"save": false` to hear an EQ, low cut or mono change without saving it (the phone app's speaker tuning tries sounds this way). |
| `POST /api/stream` | `{"enabled": bool}` — listening in a browser on/off (saved as `web_stream`) |
| `POST /api/knob` | `{"press": "short" \| "long" \| "service"}` — the knob's switch; `service` opens the service menu (then `/api/buttons/press` answers it; `GET /api/buttons` has its `service` state); `{"press": "turn", "clicks": n}`: pressed and turned |
| `GET` / `POST /api/dial` | The tuning dial: `{"dial": [...], "tunes", "using", "playing", "tuner", "knob"}`; `"sets": {"day", "night"}`, `"bank"`, `"in_use"`; POST `{"dial": [presets, in order], "bank": "day" \| "night"}` (that set's whole list: dropped on, moved, taken off), `{"tunes": "dial" \| "all"}`, `{"play": i}` (tune to its i-th now). `/api/status` has `"dial": {"tuning", "on", "n", "playing"}` (the needle) |
| `GET` / `POST /api/identity` | `{"hardware": "box" \| "cathedral" \| "knob" \| "tuner", "station_name"}` — the radio's style and its name; a POST saves and restarts the station |
| `GET` / `POST /api/lamps` | The grille light and needle: `{"glow_day", "glow_night", "meter_trim_db", "glow_timer", "light", "meter", "needle", "glow"}` (the last two: is the PWM there) / any of the first five, saved |
| `POST /api/lamps/sweep` | The needle up to full scale and back over 4 s, to set the meter's trimmer |
| `POST /api/skip` | Skip what's on air (track, link, jingle or bulletin) |
| `POST /api/seek` | `{"to_ms": n}` or `{"delta_ms": n}`: move through the song (Theme Radio's, an album's or playlist's, paused too), audiobook or podcast playing → `{"moved", "position"}`. The status's `position` (`pos_ms`, `total_ms`) is where it is, or null when there's nothing to move (a station, a jingle, the DJ) |
| `GET` / `POST /api/programmes` | `{"programmes": [...], "playing"}` / `{"programmes": [{"name", "start", "auto", "days": [0-6], "then": "show" \| "sleep" \| "repeat", "blocks": [{"name", "items": [{"kind": "album", "root", "folder"} \| {"kind": "track", "root", "path"} \| {"kind": "station", "name", "url"} \| {"kind": "playlist", "name"} \| {"kind": "book", "key"} \| {"kind": "podcast", "show"} \| {"kind": "episode", "show", "guid"} \| {"kind": "show", "artist"?} \| {"kind": "list", "name"}], "rule": "for" \| "until" \| "end" \| "at", "min", "at", "until", "order"}]}]}` — the whole list, saved. The status's `programme` has the one playing (`name`, `block`, `until`, `next`, `waiting`) |
| `POST /api/programmes/play` / `/stop` | `{"name"}` — start it now (and the speaker) / stop it (what's on carries on) |
| `POST /api/programmes/mode` | `{"on": bool}` — programme mode (quiet unless a programme is on); the status has `programme_mode` |
| `POST /api/previous` | Back, like a CD player (see *Now playing*); `{"previous": false}` if there's nothing to go back to. The status's `can_previous` says when it works |
| `GET` / `POST /api/playlists` | `{"playlists": [{"name", "tracks": [{"root", "path", "title", "artist", "missing"}]}], "playing"}` / `{"playlists": [{"name", "tracks": [[root, path], ...]}]}` — the whole list, saved |
| `POST /api/playlists/add` | `{"name"` + `"root", "path"` (a song; search results have `path`) or `"root", "folder", "deep"` (a folder) or `"now": true` (the song on air)`}` — added at the end; a new name makes the playlist |
| `POST /api/playlists/play` / `/stop` | `{"name", "shuffle": bool}` — now, straight through (no DJ), then the show / end it after the song playing |
| `POST /api/playlists/rename` | `{"old", "new"}` → `{"name", "playlists", "playing"}`; buttons and programmes that play it follow |
| `GET` / `POST /api/dj` | The DJ settings (and the voices there are) / any of `{"voice", "chattiness", "dj_hooks", "jingle_every", "news_enabled", "startup_sound", "dj_speed", "news_speed"}` |
| `GET /api/wifi` | Wi-Fi: mode (station / hotspot / connecting), network and address, saved networks, nearby ones (`signal` in dBm); `setup` while a join asked for from the hotspot is under way or has worked, `failed` (the network's name) when it didn't and the hotspot came back |
| `POST /api/wifi/add` / `remove` / `scan` / `hotspot` / `try` | `{"ssid", "password"}` / `{"ssid"}` / – / `{"ssid", "password"}` / – |
| `POST /api/wifi/offline` / `trial` | `{"on": bool}`: work without Wi-Fi (off from now on and at every start; `GET /api/wifi` then has `offline`, mode `offline`, and `visit` while its hotspot is on for a visit) / –: off for ten minutes, then back (`trial_until`) |
| `GET /api/voices` | The voices, the one in use, and any download/upload/install under way |
| `POST /api/voices/standard` | Download and install the standard voice |
| `POST /api/voices/upload?name=N&file=F` | The archive as the body (up to 400 MB); installed in the background |
| `GET /api/update` | The radio's version, any update found, and one under way |
| `POST /api/update/check` / `/api/update/install` | Look for a newer release / install it (the root helper does the work) |
| `POST /api/update/file` | The release's `sleepradio-VERSION.update` as the body, for a radio with no internet: kept, checked, and offered as the update to install (`available.from_file`) |
| `GET /api/search?q=` | Up to 40 tracks and 20 albums matching every word, each with an `id` |
| `GET /api/albums` | Every album and folder with tracks: `id`, `root` (`music` \| `ondemand`), `folder`, `title`, `artist`, `tracks` |
| `GET /api/browse?root=&path=` | One folder: the `folders` in it holding audio (`name`, `tracks`, `folders`, `own`: tracks of its own) and its own `album`, if any, with its tracks in `list` (`n`, `title`, `artist`, `path`) |
| `POST /api/track/play` | `{"root", "path"}` — that one track now (music: in the show; On demand: on its own, no DJ), then the show |
| `POST /api/album` / `/api/album/stop` | `{"id": n}` or `{"root", "folder", "deep"}` — play it next (music: in the show with the DJ; On demand: no DJ, after the song playing; `up_next_source`) / drop the rest of it, or the queued one |
| `POST /api/request` | `{"id": n}` — play that track next; the status's `requests` lists what's queued |
| `GET /api/radio` | Streaming: the saved stations, what's playing instead of the show (`source`: a station with its `title`, or an album with its `track`), why the last one stopped, and the directory copy's state |
| `GET /api/radio/search?q=` | Stations by name or tag (`from`: `copy` or `online`; 400 with `{"error"}` if there's no copy and Radio Browser can't be reached) |
| `POST /api/radio/directory` | Fetch a fresh copy of the station directory now (in the background) |
| `POST /api/radio/play` / `/api/radio/stop` | `{"name", "url"}` — play that station instead of the show (starts the speaker if paused) / back to the show (from a station or an album) |
| `GET /api/books` | The audiobooks, each with `key`, `title`, `author`, `total_ms`, `pos_ms` (where it was left), `chapters` |
| `GET /api/tags?kind=&path=` | The tags (title, artist, album, track number) of a track, or of every track under a folder; `changed`: not the ones it came with |
| `POST /api/tags` / `/api/tags/restore` | `{"kind", "path", "tags": {"title", "artist", "album", "track"}}` — change one track's tags in the file (rewritten as a copy, swapped in) / `{"kind", "path"}` — as they were before they were first changed |
| `POST /api/media/rename` | `{"kind", "path", "name"}` — rename a file or folder where it is; playlists, programmes and buttons follow |
| `GET /api/ondemand/kept` / `POST /api/ondemand/keep` | The On demand files and folders that remember their place, each with where it was left / `{"path", "keep": true \| false}` — set one, or clear it |
| `POST /api/books/play` / `/api/books/seek` | `{"key"}` — that book from where it was left / `{"delta_ms": -60000}` or `{"to_ms": n}` in the book on |
| `GET /api/podcasts` | The shows followed, each with its number of episodes, how many recent ones are unheard, and the latest |
| `GET /api/librivox/search?q=&kind=title\|author&offset=` | LibriVox books, 20 a page (`id`, `title`, `author`, `about`, `duration_ms`, `sections`, `cover`, `feed_url` = `librivox:<id>`, to follow it with `/api/podcasts/follow`) |
| `GET /api/librivox/download` / `POST /api/librivox/download` | Progress (`state` idle/running/done/error/cancelled, `chapter`, `chapters`, `bytes`, `estimate`, `error`) / `{"id": <a followed LibriVox book>}` keeps it on the radio, `{"cancel": true}` stops it. A folder of its chapters in Audiobooks (`playback/bookdl.py`, through the upload path: `.part` files, room checked, card writable only meanwhile), a `.book.json` naming it, the streamed place carried over, the streamed copy unfollowed. One at a time; an interrupted one carries on |
| `GET /api/ebooks` | The ebooks the voice can read (`key` = `@ebook/<file>`, `title`, `author`, `chapters`, `total_ms` (estimated), `pos_ms`, `at`, `error`) and `can_read` (the broadcast voice is on). Play one with `POST /api/books/play {"key"}` and move in it with `/api/books/seek`, like an audiobook; upload / delete with `/api/media/upload` and `/delete` and `kind=ebooks` (epub, txt, html) |
| `GET /api/ebooks/search?q=&offset=` | Search Project Gutenberg (title or author words): `results` (`id`, `title`, `author`), `page` (25: fewer back means no more) |
| `POST /api/ebooks/download` | `{"id": <Gutenberg number>, "title", "confirm"}`: fetch that book into Ebooks (a book over 3 MB answers `{"state": "confirm", "bytes"}` and waits for the same call with `"confirm": true`); `{"cancel": true}`. Progress: `GET /api/ebooks/download` (`state` running / done / error / cancelled / idle, `bytes`, `estimate`, `title`, `error`). One at a time |
| `GET /api/podcasts/search?q=` | Shows from the podcast directory (`id`, `feed_url`, `title`, `author`) |
| `GET /api/podcasts/episodes?id=&refresh=1` | A show's episodes, newest first (`guid`, `gid`, `title`, `pub`, `duration_ms`, `pos_ms`, `done`); `refresh=1` fetches the feed first (`note` if it couldn't) |
| `POST /api/podcasts/follow` / `/unfollow` | `{"feed_url"}` / `{"id"}` |
| `POST /api/podcasts/play` / `/heard` | `{"id", "guid"?}` — that episode (none: the one part-heard, else the newest unheard), then on through the newer ones / `{"id", "guid", "heard": bool}`; seek with `/api/books/seek` |
| `POST /api/album/play` | `{"id": n}` or `{"root", "folder", "deep", "track"?}` (`deep`: everything under the folder; `track`: start at that one) — play it straight through instead of the show |
| `GET /api/media?kind=music\|jingles\|audiobooks\|ondemand&path=` | A folder of the library: its folders (with item counts) and files, and the space left |
| `POST /api/media/upload?kind=&dir=&name=` | The file as the body (`name` may include folders); `{"path", "status": "added" \| "same"}` |
| `POST /api/media/move` | `{"kind", "path", "to_kind", "to"}` — move a file or folder into the folder `to` (same library or the other: music ↔ ondemand); playlists, programmes and album buttons follow it. `{"path", "kind"}`: where it is now |
| `GET /api/media/download?kind=&path=` | The file, or the folder as a zip (stored), as a download |
| `POST /api/lengths` | `{"items": [{"kind": "track", "root", "path"} \| {"kind": "album", "root", "folder", "deep"?} \| {"kind": "playlist", "name"}]}` → `{"minutes": [n \| null]}`, read from the files' tags (cached) |
| `POST /api/media/mkdir` / `/api/media/delete` | `{"kind", "path", "name"}` / `{"kind", "path"}` (a file or a folder) |
| `POST /api/media/done` | Changes finished: /media read-only again, and the library rescanned |
| `POST /api/buttons/bank` / `/api/buttons/auto` | `{"bank": "day" \| "night"}` (or `{}` to swap), announced on the radio / `{"on", "night_min", "day_min"}`: the timetable. `GET /api/buttons` has `bank` and `auto` |
| `POST /api/buttons/key` | `{"button": 1-4, "down": bool}` — the page's button going down / up, through the real buttons' timers (tap, 1+4 for 5 s); one held over 30 s is let go |
| `GET /api/buttons` | The four preset buttons (`steps`: each `preset`, `label`, `playing`; `step`: the one playing; and, for the step playing or else the first, `preset`, `label`, `playing`), `max_steps`, what's playing now as a preset, and the actions |
| `POST /api/buttons` | `{"button": 1-4, "preset": {...} \| null, "bank"?: "day" \| "night"}` (bank: programme that set without swapping; `GET` has both in `sets`), `{"button", "steps": [{...}, ...]}` (up to six, stepped through by pressing it again), `{"button", "preset", "add": true}` (one more step on the end) or `{"button", "now": true, "add"?}` (what's playing, on it); a podcast preset is `{"kind": "podcast", "show", "title", "start": gid, "start_title"}` |
| `GET` / `POST /api/speaker/sounds` | The saved speaker set-ups: `{"sounds": [{"name", "eq": {"g31", ... "g16k"}, "highpass", "mono"}]}` (POST: the whole list, up to 20; applying one is `POST /api/speaker`) |
| `GET /api/backups` | The settings files kept on the radio: `{"backups": [{"name", "saved", "bytes"}], "max"}`; `GET /api/backups/file?name=N` downloads one |
| `POST /api/backups/save` / `/load` / `/delete` / `/upload?name=N` | `{"name"?}` keeps the settings as they are now (no name: the date and time) / `{"name"}` loads one (as `POST /api/settings`; the settings as they were are kept as "Before the last load") / `{"name"}` deletes one / a settings file as the body is kept (not loaded) |
| `POST /api/buttons/slot` | `{"slot": "knob_long" \| "power_on", "preset": {...} \| null}` — what holding the knob does / what plays at switch-on (null: as it came); `GET /api/buttons` has them in `slots` |
| `POST /api/buttons/press` | `{"button": 1-4, "step"?: 1-6}` — as if pressed on the case (a button with steps moves on one, and plays after 0.8 s); `step`: that one, at once |
| `POST /api/radio/stations` | `{"stations": [...]}` — replace the saved list |
| `GET /api/artists` | Every artist with a track count, your lists, and what's playing |
| `POST /api/station` | `{"artist": name \| null}` or `{"profile": name}` |
| `POST /api/profiles` | `{"profiles": [{"name", "artists": [...]}]}` — replace the lists |
| `GET` / `POST /api/birthdays` | The list (and whose birthday it is today) / `{"birthdays": [...]}` to replace it |
| `POST /api/birthdays/hear` | `{"name", "day", "month", "year"?}` — say that wish now |
| `GET` / `POST /api/messages` | The messages and their times, with `next` (HH:MM) and `due_now` / the same object to replace them |
| `POST /api/messages/away` / `/api/messages/away/look` | `{"url", "every_min"}`: the document messages from away are kept in ("" for none), saved, and fetched at once / fetch it now. Both answer as `GET /api/messages`, whose `away` is `{"url", "every_min", "count", "list", "t"?, "error"?, "wrong"?: paragraphs left out}` |
| `POST /api/messages/hear` | `{"text"}` — the DJ says it now (with the day and date first, if that's on) |
| `GET` / `POST /api/settings` | Download the settings file / load one (400 with `{"error"}` if it's wrong) |
| `GET` / `POST /api/remote` | Remote access: status (never the token); `{"token"}` keeps one, `{"enabled": true/false}` switches it, `{"forget": true}` removes the token (404 on POST unless this is the appliance image) |
| `POST /api/power` | Shut down, or `{"restart": true}` to restart (404 unless the appliance's watcher is there) |
| `GET /stream` | The MP3 stream (404 while listening in a browser is off) |

## Why Python

The one piece of SleepRadio that has to carry over byte-for-byte — the
on-device cloned TTS voice via `sherpa-onnx` — has a first-class Python
binding that runs unchanged on Raspberry Pi ARM, and ffmpeg does the audio
work. See `docs/SCOPE.md` for the full stack rationale.

## License

The standard voice (downloaded, not in this repo) is Piper's
"southern_english_female" (low), packaged by sherpa-onnx; its training
data is [OpenSLR 83](http://www.openslr.org/83/), CC BY-SA 4.0.

GPL-3.0-or-later — see [`NOTICE`](NOTICE) for why (short version: the offline
TTS engine statically links eSpeak-NG, which is GPL).

## Layout

```
sleepradiopi/
  broadcast/   The station: show clock, DJ scripts, track selection, news, library scan (+ tag cache),
               birthdays.py (wishes on the day), profiles.py (lists of artists)
  audio/       PCM via ffmpeg (decode, loudness, voice EQ); speaker.py (aplay, volume, mono, sleep fade),
               eq.py (3-band EQ + low cut), testsignal.py (sweeps, noise, left/right, phase check)
  tts/         sherpa-onnx voice, run in a recycled worker process
  web/         MP3 stream, the desktop and phone pages (desktop.html, remote.html) and the JSON API:
               server.py (the handler: pages, login, status, and the dispatch), then the API by area,
               each a routes_*.py whose build(ctx) gives the handler its helper methods and its GET and
               POST routes -- routes_system (settings, backups, Wi-Fi, voices, updates), routes_controls
               (transport, knob, speaker, buttons), routes_messages (the DJ, messages, birthdays),
               routes_library (albums, playlists, programmes, books, podcasts, media), routes_receivers
               (stations, receivers, the ham readers, rooms), routes_outside (conditions, lightning,
               quakes, warnings, QRZ, health); common.py holds the limits they share. A new endpoint is
               a branch in the area it belongs to: route conditions must not overlap
  config/      Settings (JSON), atomic file writes, settings backup (backup.py), the web password
               (auth.py), "is the clock right?"
  io/          knob.py (rotary encoder + push switch, short/long press, two-button chord), announce.py
               (spoken address), presets.py (the four buttons), service.py (the service menu)
  data/        dj_hooks_70s.txt
  playback/    Other sources (deferred: Broadcast is the focus)
scripts/       deploy.sh, install_service.sh, smoke_test_audio.py, dev_web.py
docs/          SCOPE.md, ROADMAP.md, PI_SETUP.md
voices/        (git-ignored) voice packs — never committed
tests/
```

## Pi Zero 2 W: memory is the limit

A neural voice is the heaviest part, and ~464 MB (after freeing the GPU's
reservation) only fits **one** voice alongside the stream. So the DJ and the
newsreader share a voice (`news_voice: "same"`), text is synthesised a
clause at a time (at most 12 words), and the TTS worker process is recycled
when it passes 250 MB after a line, or 280 MB partway through one (a fresh
worker says the rest) -- its buffers grow and never shrink. One long clause
can still take it past ~300 MB, and if the kernel's out-of-memory killer
ends it, the next line loads a fresh one (it used to stay dead until a
restart: no DJ, no spoken time). The appliance
image adds 256 MB of compressed swap in RAM (zram, lz4: `S01zram`), without
which the personal voice's ~300 MB peaks left the Zero thrashing. The CPU
is shared the same way: on the radio the station runs at nice -5 (the
speaker feed, aplay and the music decoder inherit it) and the voice worker
and library scan lower themselves to +5, with a 500 ms speaker buffer; and
the voice worker **sleeps** (its process exits, freeing 150-300 MB) after 30 s
with nothing to say or once a line leaves it over 250 MB, and the next line
wakes it (~17 s; lines are made well ahead, time checks 75 s before the song
ends, and "Say the time" wakes it before working out the time); and
once music is playing the station locks the memory it's using in RAM
(`mlockall(MCL_CURRENT | MCL_ONFAULT)`, ~100 MB), because the voice reloading
its ~60 MB model pushed the station's code out of memory and the stall while
it was read back in was a blip in the music. See `sleepradiopi/tts/worker.py`
and the "Lessons" section of `docs/PI_SETUP.md`.
