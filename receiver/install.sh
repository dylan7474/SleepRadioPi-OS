#!/bin/sh
# Put the Sleep Radio receiver on the computer that has the dongle (Debian /
# Raspberry Pi OS), over ssh, and start it. Run it again to update.
#
#   receiver/install.sh USER@HOST [--disable-openwebrx]
#
# The dongle's own settings go in /etc/sleepradio-receiver/options on that
# computer (made the first time, never overwritten), e.g.
#   OPTIONS="--ppm 55 --gain 29"
# (--dab adds DAB digital radio: run this again after adding it, to fetch the decoder, then scan for stations).
# --ppm is its frequency error (OpenWebRX's "ppm" setting, or measure it with
# kal or rtl_test -p): get it wrong and every narrow FM channel is off tune.
# Then: sudo systemctl restart sleepradio-receiver
#
# USER needs sudo. The first time, rtl_airband is built there from source with
# narrow FM (about five minutes on a Pi 2); after that only the service is
# replaced. One program can use a dongle at a time, so anything else that
# holds it must be stopped: --disable-openwebrx stops OpenWebRX and keeps it
# from starting at boot (it isn't removed: `sudo systemctl enable --now
# openwebrx` brings it back, after `sudo systemctl disable --now
# sleepradio-receiver`).
set -eu
HOST=${1:?usage: receiver/install.sh USER@HOST [--disable-openwebrx]}
OWRX=${2:-}
HERE=$(cd "$(dirname "$0")" && pwd)

scp -q "$HERE/sleepradio_receiver.py" "$HERE/sleepradio_tuner.py" "$HERE/sleepradio_dab.py" "$HERE/sleepradio-receiver.service" "$HERE/rtl_airband_spectrum.py" "$HOST:/tmp/"
ssh "$HOST" OWRX="$OWRX" sh -s <<'REMOTE'
set -eu
# (built with the spectrum tap, for the waterfall: one built before that is built again)
if [ ! -x /usr/local/bin/rtl_airband ] || ! grep -q SPECTRUM_UDP_PORT /usr/local/bin/rtl_airband; then
	echo "building rtl_airband (a few minutes) ..."
	sudo apt-get update -qq
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential cmake pkg-config git rtl-sdr \
		libmp3lame-dev libshout3-dev libconfig++-dev libfftw3-dev librtlsdr-dev
	B=$HOME/rtl_airband-build
	[ -d "$B" ] || git clone -q --depth 1 --branch v5.4.2 https://github.com/rtl-airband/RTLSDR-Airband.git "$B"
	(cd "$B" && python3 /tmp/rtl_airband_spectrum.py)
	mkdir -p "$B/build" && cd "$B/build"
	cmake -DPLATFORM=native -DNFM=ON -DRTLSDR=ON -DSOAPYSDR=OFF -DMIRISDR=OFF -DPULSEAUDIO=OFF \
		-DCMAKE_BUILD_TYPE=Release .. >/dev/null
	make -j3 >/dev/null
	sudo install -m 755 src/rtl_airband /usr/local/bin/rtl_airband
fi
if [ "$OWRX" = "--disable-openwebrx" ] && systemctl list-unit-files openwebrx.service >/dev/null 2>&1; then
	sudo systemctl disable --now openwebrx 2>/dev/null || true
	echo "OpenWebRX stopped and disabled (not removed)"
fi
# (sideband and Morse are taken out of the dongle's signal with numpy, through rtl_tcp)
if ! python3 -c "import numpy" 2>/dev/null || ! command -v rtl_tcp >/dev/null; then
	sudo apt-get update -qq
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-numpy rtl-sdr
fi
# (the dongle is the service's to open: Debian 12's own rule gives it only to whoever is logged in, and the
# kernel's television driver would otherwise take it at every start)
RULE='SUBSYSTEM=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="283[28]", GROUP="plugdev", MODE="0660"'
if [ "$(cat /etc/udev/rules.d/61-sleepradio-receiver.rules 2>/dev/null)" != "$RULE" ]; then
	echo "$RULE" | sudo tee /etc/udev/rules.d/61-sleepradio-receiver.rules >/dev/null
	echo "blacklist dvb_usb_rtl28xxu" | sudo tee /etc/modprobe.d/sleepradio-receiver.conf >/dev/null
	sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=0bda
	sudo modprobe -r dvb_usb_rtl28xxu 2>/dev/null || true
fi
sudo install -d /opt/sleepradio-receiver /etc/sleepradio-receiver
sudo install -m 644 /tmp/sleepradio_receiver.py /opt/sleepradio-receiver/sleepradio_receiver.py
sudo install -m 644 /tmp/sleepradio_tuner.py /opt/sleepradio-receiver/sleepradio_tuner.py
sudo install -m 644 /tmp/sleepradio_dab.py /opt/sleepradio-receiver/sleepradio_dab.py
# (DAB, where --dab is among the options: welle-cli out of the welle.io package, unpacked beside the receiver and not
# installed -- the package is a desktop program and would bring all of Qt with it)
W=/opt/sleepradio-receiver/welle
if cat /etc/sleepradio-receiver/*options 2>/dev/null | grep -q -- "--dab" && [ ! -x $W/welle-cli ]; then
	sudo apt-get update -qq
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
		$(apt-cache depends welle.io | sed -n 's/.*Depends: //p' | grep -E '^lib(faad|mpg123|mp3lame|fftw3|asound|rtlsdr)')
	T=$(mktemp -d)
	(cd "$T" && apt-get download -qq welle.io $(apt-cache depends welle.io | sed -n 's/.*Depends: //p' | grep -E '^lib(airspy|soapysdr)') \
		&& for f in *.deb; do dpkg-deb -x "$f" x; done)
	sudo install -d $W
	sudo install -m 755 "$T/x/usr/bin/welle-cli" $W/welle-cli
	find "$T/x" -name "lib*.so.*" -exec sudo cp -P {} $W/ \;
	rm -rf "$T"
	if LD_LIBRARY_PATH=$W ldd $W/welle-cli | grep "not found"; then
		echo "welle-cli is missing those: DAB won't work"
	fi
fi
[ -e /etc/sleepradio-receiver/options ] || echo 'OPTIONS=""' | sudo tee /etc/sleepradio-receiver/options >/dev/null
sudo install -m 644 /tmp/sleepradio-receiver.service /etc/systemd/system/sleepradio-receiver.service
rm -f /tmp/sleepradio_receiver.py /tmp/sleepradio_tuner.py /tmp/sleepradio_dab.py /tmp/sleepradio-receiver.service /tmp/rtl_airband_spectrum.py
sudo systemctl daemon-reload
sudo systemctl enable -q sleepradio-receiver
sudo systemctl restart sleepradio-receiver
sleep 2
systemctl is-active sleepradio-receiver
REMOTE
echo "installed: http://${HOST#*@}:8074/"
