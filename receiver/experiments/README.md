# The receiver's experiments

What the VHF dongle does when no radio wants it, beyond the [background jobs](../README.md#background-jobs-radiosondes-and-a-433-mhz-scan).
What they find is in a Sleep Radio's **DEV** window (*The world outside*), as tables, logs and a timeline of who had the dongle.
They are experiments: they work, on one aerial in one place, and nothing else depends on them.

| Service | What it does | Keeps |
|---|---|---|
| `sleepradio-dev` | Serves everything here as JSON on port 8077, and listens for **ships** (AIS, 162 MHz) for 2 minutes in every 10 | in memory; put away when it's stopped |
| `sleepradio-rollcall` | The **satellite roll-call**: listens to each good pass of ten satellites (amateur ones, the space station, Meteor) and says which were heard, how strongly and where in the sky. It takes a pass of an amateur one with a sideband transponder apart for **FT4 and FT8 messages** | `rollcall/`: a small `.json` a pass for good; spectra and 30 s clips for `keep_days` |
| `sleepradio-dsc` | **Marine channel 70**: digital calls between ships and coast stations | `dsc/calls.jsonl`, `dsc/clips/` |
| `sleepradio-iss` | Records the **space station's** voice repeater on 437.800 MHz, on passes you choose | `iss/`: MP3, I/Q, `.json` |

`sleepradio-dev` also works out every good pass of those satellites in the next day (with its track across the sky, and whether the roll-call will
listen), whether or not the roll-call is running. The ships and the satellites have windows of their own on the radios (*Ships*, *Satellites*): they
read the feeds `ships`, `next`, `sats` and `heard` by their columns' names, so a column may be added but not renamed.

All of it receives only, and nothing is sent anywhere; orbits are fetched from celestrak.org about once a day. **Never rely on the ships or
channel 70 for safety.** The channel 70 decoder reads made-up calls well (to about 8 dB) but has not yet met a real one.

## Install

```
receiver/experiments/install.sh USER@HOST [rollcall] [dsc]
```

after `install.sh` and `install-background.sh`. The first time it leaves an example of the settings and starts nothing; put yours in and
run it again. From nothing, see [Rebuilding the receiver computer](../REBUILD.md).

`/etc/sleepradio-experiments/settings.json` (it says where your aerial is, so it stays on that computer):

| | |
|---|---|
| `lat`, `lon`, `alt_km` | the aerial: degrees, north and east positive (two decimals are plenty) |
| `device`, `ppm`, `gain` | the VHF dongle: its serial number, its error, and the gain for weak signals |
| `second_receiver` | the address of a second receiver, to be listed too; or `null` |
| `ships` | `false`: no AIS |
| `rollcall_until` | `"2027-01-31T23:00"` (UTC) ends the roll-call then; `null`: it goes on for good |
| `keep_days` | how long spectra and clips are kept (about 15 MB a day); `0`: for good |

What they keep is in `/var/lib/sleepradio-experiments`. `rollcall.py --list` prints the passes to come.

**The space station.** `python3 /opt/sleepradio-experiments/iss_rec.py --list` prints three days of its passes. Then
`sudo systemctl edit sleepradio-iss.timer`, with a time 5 to 10 minutes before each one you want:

```
[Timer]
OnCalendar=2027-01-02 18:35:00 UTC
```

and `sudo systemctl enable --now sleepradio-iss.timer`. (Its voice repeater is not always on.)

## Who gets the dongle

The background service owns it, and lends it (`POST /borrow`: [README](../README.md#background-jobs-radiosondes-and-a-433-mhz-scan)). A radio that asks gets it at
once, except in a satellite pass, when it is told how long to wait. Between themselves the experiments leave word: one that knows
when it wants the dongle writes that in `/run/sleepradio-NAME/claim.json`, and the others are out of the way a minute before. That folder
is made by systemd and goes when the service does, so nothing waits for one that has stopped.

## A new one

1. A program here that does `from common import Dongle, claim, folder, utc`. `claim("NAME", start, end, "what")` says when it wants the
   dongle; `Dongle(tune, rate, end)` borrows it and gives the samples (8-bit I/Q, as from `rtl_sdr`), or has `p` as `None` if it never
   came free; `folder("NAME")` is where to keep things. `print` goes to its log.
2. A `sleepradio-NAME.service` like the others, with `RuntimeDirectory=sleepradio-NAME`, and its name in `install.sh`.
3. In `devfeed.py`, a function that returns `{"key", "title", "about", "columns", "rows", "lines"}`, in the list in `build()`. The radios show
   whatever is there: they need nothing new. (Something that doesn't change needs no program: a list of the same in
   `/var/lib/sleepradio-experiments/dev/extra.json`.)

A pass at 96 kHz is about 170 MB. It is kept in `/tmp`, which is memory, and removed after: the card is spared.

Tests: `python -m pytest receiver/experiments/tests` (numpy; `sgp4` and `lame` for two or three of them; no dongle, no network).
AIS-catcher and ft8_lib are other people's work (GPL-3.0 and MIT), fetched and built by `install.sh`.
