# Rebuilding the receiver computer

From a blank card to everything working: the computer with the dongles, which the radios listen to over the network. Ours is
a Raspberry Pi 2 with two RTL-SDR dongles, and this page is what it would take to make it again, or to add to it. What each part
does, and all its options, are in [README.md](README.md) and [experiments/README.md](experiments/README.md).

## What is on it

| Port | Service | What | Put there by |
|---|---|---|---|
| 8074 | `sleepradio-receiver` | the VHF dongle as a radio station; DAB | `install.sh` |
| 8075 | `sleepradio-receiver@hf` | the short-wave dongle, behind an upconverter | `install.sh`, then by hand (step 5) |
| 8076 | `sleepradio-background` | weather balloons and the 433 MHz scan; it also lends the VHF dongle out | `install-background.sh` |
| 8077 | `sleepradio-dev` | the DEV window's data, and ships (AIS) | `experiments/install.sh` |
| | `sleepradio-rollcall`, `sleepradio-dsc`, `sleepradio-iss` | satellites, marine channel 70, the space station | `experiments/install.sh` |

One VHF dongle does everything but short wave, one thing at a time. A radio comes first; then satellite passes; then the balloons'
hours; then ships and channel 70; and the 433 MHz scan has what is left.

## Keep a copy of these

They belong to one house, so they are not in this repository. With them a rebuild is an hour, most of it waiting:

- `/etc/sleepradio-receiver/` (`options`, `hf.options`, and `bands.json` if there is one)
- `/etc/sleepradio-background/` (`options`, and `known.json` if there is one)
- `/etc/sleepradio-experiments/settings.json`
- `/opt/radiosonde/radiosonde_auto_rx/auto_rx/station.cfg`
- `/var/lib/sleepradio-experiments/`, if you want what the experiments have heard so far
- `/var/lib/private/sleepradio-receiver*/` (as root): bands and skipped channels set from a radio, DAB's stations, a calibration

## 1. The hardware

- A Raspberry Pi 2 or better, wired to the network if it can be, with a power supply that has something to spare: two dongles draw
  about 0.6 A between them.
- An RTL-SDR dongle (R820T tuner) on a VHF/UHF aerial. An upright dipole does for all of it.
- For short wave, a second one behind an upconverter (ours is a Ham It Up, 125 MHz) on a dipole or a long wire.

**Give each dongle a name of its own**, or after a restart they may change places. With only that one plugged in:

```
rtl_eeprom -s SRVHF001      # (the other: SRHF0001)
```

then unplug it and plug it in again. (It needs the `rtl-sdr` package, and the receiver service stopped.)

## 2. The card

Raspberry Pi OS Lite, Debian 13 (32-bit on a Pi 2). In Raspberry Pi Imager's settings give it a name, a user, your ssh key and the time zone; the
user needs `sudo`, as the first one has. Give it a fixed address in your router: the radios have it saved.

Everything below is run **on your own computer**, from this repository, with `USER@HOST` that user and address.

## 3. The receiver

```
receiver/install.sh USER@HOST
```

Then on the Pi, `/etc/sleepradio-receiver/options`:

```
OPTIONS="--device SRVHF001 --ppm 55 --gain 29 --background http://127.0.0.1:8076 --dab"
```

`--ppm` is that dongle's own error (README: *Install*). Run `install.sh` again: it sees `--dab` and fetches the decoder.

*Check:* `http://HOST:8074/status` answers, and `http://HOST:8074/audio?freq=145.5` plays.

## 4. Balloons and 433 MHz

The balloon decoder is built by hand, on the Pi (v1.9.0 is the one ours runs):

```
sudo apt install git sox build-essential libtool cmake usbutils python3-dev python3-venv python3-numpy python3-scipy libusb-1.0-0-dev libatomic1
sudo install -d -o $USER /opt/radiosonde && cd /opt/radiosonde
git clone --branch v1.9.0 --depth 1 https://github.com/projecthorus/radiosonde_auto_rx
python3 -m venv --system-site-packages venv
cd radiosonde_auto_rx/auto_rx && ./build.sh
../../venv/bin/pip install -r requirements.txt
cp station.cfg.example station.cfg
```

In `station.cfg`:

| Section | Setting | |
|---|---|---|
| `[sdr_1]` | `device_idx`, `ppm`, `gain` | `SRVHF001`, `55`, `29`: as in step 3 |
| `[search_params]` | `max_freq` | `406.0` |
| `[location]` | `station_lat`, `station_lon`, `station_alt` | your aerial |
| `[filtering]` | `max_radius_km` | `1500` |
| `[habitat]` | `upload_listener_position` | `False` |
| `[sondehub]` | `sondehub_enabled` | `False`: it uploads nothing |
| `[oziplotter]` | `payload_summary_enabled` | `False` |
| `[logging]` | `per_sonde_log` | `False`: nothing on the card |

Then, from your own computer:

```
receiver/install-background.sh USER@HOST
```

and in `/etc/sleepradio-background/options`, followed by `sudo systemctl restart sleepradio-background`:

```
OPTIONS="--device SRVHF001 --ppm 55 --gain 29 --sonde-window 22:45-01:30 --sonde-window 10:45-13:30"
```

*Check:* `http://HOST:8076/status` says `"job": "scan433"`, or `"sondes"` in the balloons' hours.

## 5. Short wave: the second dongle

```
scp receiver/sleepradio-receiver@.service USER@HOST:/tmp/
```

and on the Pi:

```
sudo install -m 644 /tmp/sleepradio-receiver@.service /etc/systemd/system/
echo 'OPTIONS="--port 8075 --device SRHF0001 --upconverter 125 --ppm 63 --trim -376 --gain 19.7"' | sudo tee /etc/sleepradio-receiver/hf.options
sudo systemctl daemon-reload && sudo systemctl enable --now sleepradio-receiver@hf
```

`--ppm` and `--trim` are that dongle's: press **Calibrate** on a radio's page, with short wave tuned in, to find yours.

*Check:* `http://HOST:8075/status` has `"upconverter"`; a broadcast on 31 metres is easy to hear in the evening.

## 6. The experiments

```
receiver/experiments/install.sh USER@HOST
```

puts an example in `/etc/sleepradio-experiments/settings.json` and stops there. Put in where your aerial is and the dongle's
`device` and `ppm`; with short wave, `"second_receiver": "http://127.0.0.1:8075"`. Then again, naming what you want running:

```
receiver/experiments/install.sh USER@HOST rollcall dsc
```

*Check:* `http://HOST:8077/` answers. In ten minutes or so its *Ships* has a line saying it listened (or why it's waiting), and
*Next passes* has a day's satellites.

## 7. The radios

On each radio's desktop the VHF and short-wave receivers are added by address (`HOST:8074`, `HOST:8075`), and the 433 MHz window's
address is `HOST:8076`; the DEV window follows from that one. If the new computer has the old one's address there is
nothing to do.

## Adding to it

- **A third dongle:** name it (step 1), and give it a `sleepradio-receiver@NAME` with a port of its own (step 5). A Pi 2 has room for
  perhaps one more thing that decodes all the time: a band of 48 channels is a whole core. A Pi 4 has room for several.
- **A new experiment:** [experiments/README.md](experiments/README.md) says how one borrows the dongle and gets into the DEV window.

## When something's wrong

| What | Try |
|---|---|
| A service won't stay up | `journalctl -u sleepradio-NAME -n 50` |
| `usb_claim_interface error -6` | something else has the dongle: `ps aux \| grep rtl`. It may be a `rtl_test` left running, or OpenWebRX |
| Narrow FM is distorted or silent | `--ppm` is wrong, or is the other dongle's |
| The two receivers have changed places | the dongles have the same serial number (step 1) |
| "the dongle is busy with a satellite pass" | it is: ten minutes or so. `sudo systemctl stop sleepradio-rollcall` ends it now |
| A job run once with `systemd-run` goes on being complained of in the log | `sudo systemctl daemon-reload` |
