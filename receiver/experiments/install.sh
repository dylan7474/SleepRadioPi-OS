#!/bin/sh
# Put the experiments (satellites, ships, channel 70, the DEV window's data) on the computer that has the dongles, over ssh.
# Run it again to update. The receiver (../install.sh) and the background jobs (../install-background.sh) go first.
#
#   receiver/experiments/install.sh USER@HOST [rollcall] [dsc]
#
# The DEV window's data and the ships are always installed; name the others you want running as well. Without a name an
# experiment is put there but left as it is (off, the first time). To stop one: sudo systemctl disable --now sleepradio-rollcall
#
# The settings, with where your aerial is, are in /etc/sleepradio-experiments/settings.json on that computer. The first
# time an example is put there and nothing is started: put your own in it, and run this again.
#
# USER needs sudo. The first time, two decoders are built there from source (about 10 minutes on a Pi 2 for the pair):
# AIS-catcher (ships) and ft8_lib's decode_ft8 (the messages amateurs send through satellites).
set -eu
HOST=${1:?usage: receiver/experiments/install.sh USER@HOST [rollcall] [dsc]}
shift
for x in "$@"; do case $x in rollcall|dsc) ;; *) echo "no such experiment: $x (rollcall, dsc)" >&2; exit 2;; esac; done
HERE=$(cd "$(dirname "$0")" && pwd)

ssh "$HOST" 'rm -rf /tmp/sleepradio-experiments && mkdir /tmp/sleepradio-experiments'
scp -q "$HERE"/*.py "$HERE"/*.service "$HERE"/*.timer "$HERE/settings.example.json" "$HOST:/tmp/sleepradio-experiments/"
ssh "$HOST" WANT="'$*'" sh -s <<'REMOTE'
set -eu
NEW=/tmp/sleepradio-experiments; TO=/opt/sleepradio-experiments; ETC=/etc/sleepradio-experiments; ME=$(id -un)
AIS=2a0455d; FT8=9fec6ca39886edbf96f4f5e71edc76da5074e871      # (the versions these were tried with; FT8 is the radio's own, package/ft8-lib)
need=
python3 -c "import numpy" 2>/dev/null || need="$need python3-numpy"
python3 -c "import sgp4" 2>/dev/null || need="$need python3-sgp4"
command -v rtl_sdr >/dev/null || need="$need rtl-sdr"
command -v lame >/dev/null || need="$need lame"
if [ ! -x $TO/bin/AIS-catcher ] || [ ! -x $TO/bin/decode_ft8 ]; then
	for p in build-essential cmake git ca-certificates; do dpkg -s $p >/dev/null 2>&1 || need="$need $p"; done
fi
if [ -n "$need" ]; then
	sudo apt-get update -qq
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $need >/dev/null
fi
sudo install -d $TO $TO/bin $ETC
# (built on the card and not in /tmp, which is memory; the sources go afterwards)
B=$HOME/sleepradio-experiments-build
if [ ! -x $TO/bin/AIS-catcher ]; then
	echo "building AIS-catcher (several minutes) ..."
	rm -rf "$B"; git clone -q https://github.com/jvde-github/AIS-catcher "$B"
	(cd "$B" && git checkout -q $AIS && mkdir build && cd build \
		&& cmake .. -DCMAKE_BUILD_TYPE=Release -DMINIMAL=ON -DRTLSDR=OFF -DAIRSPY=OFF -DSDRPLAY=OFF -DAIRSPYHF=OFF -DHACKRF=OFF -DHYDRASDR=OFF >/dev/null \
		&& make -j2 >/dev/null 2>&1)
	sudo install -m 755 "$B/build/AIS-catcher" $TO/bin/AIS-catcher; rm -rf "$B"
fi
if [ ! -x $TO/bin/decode_ft8 ]; then
	echo "building decode_ft8 ..."
	rm -rf "$B"; git clone -q https://github.com/kgoba/ft8_lib "$B"
	# (it looks at 200-3000 Hz: here at 100-5900, so that a satellite's whole band takes half as many goes)
	(cd "$B" && git checkout -q $FT8 && sed -i 's/\.f_min = 200,/.f_min = 100,/; s/\.f_max = 3000,/.f_max = 5900,/' demo/decode_ft8.c \
		&& grep -q "f_max = 5900" demo/decode_ft8.c && make CFLAGS="-O3 -DHAVE_STPCPY -I." decode_ft8 >/dev/null 2>&1)
	sudo install -m 755 "$B/decode_ft8" $TO/bin/decode_ft8; rm -rf "$B"
fi
sudo install -m 644 $NEW/*.py $TO/
sudo install -d -o "$ME" /var/lib/sleepradio-experiments
for u in $NEW/*.service $NEW/*.timer; do sed "s/@USER@/$ME/" "$u" | sudo tee /etc/systemd/system/"$(basename "$u")" >/dev/null; done
fresh=; [ -e $ETC/settings.json ] || { sudo install -m 644 $NEW/settings.example.json $ETC/settings.json; fresh=yes; }
rm -rf $NEW
sudo systemctl daemon-reload
if [ -n "$fresh" ]; then
	echo "Nothing is started yet: put where your aerial is, and your dongle, in $ETC/settings.json"
	echo "  (sudo nano $ETC/settings.json), then run this again."
	exit 0
fi
(cd $TO && PYTHONDONTWRITEBYTECODE=1 python3 -c "import common")            # (settings it can't use: said here, not in a log)
for n in dev $WANT; do sudo systemctl enable -q sleepradio-$n; done
for n in dev rollcall dsc; do if systemctl is-enabled -q sleepradio-$n; then sudo systemctl restart sleepradio-$n; fi; done
sleep 5
for n in dev rollcall dsc; do echo "sleepradio-$n: $(systemctl is-active sleepradio-$n || true)"; done
REMOTE
echo "done: http://${HOST#*@}:8077/"
