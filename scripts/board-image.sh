#!/bin/bash
# Make the card image for another sound board from the one `make` built.
#
#   scripts/board-image.sh digi2pro      -> output/images-digi2pro/
#
# Only config.txt on the boot partition differs (app/sleepradiopi/config/
# soundboard.py). Flash it with
#   sudo IMAGES=output/images-digi2pro scripts/flash.sh /dev/sdX --full
# Like any image `make` builds, it has your own Wi-Fi and ssh key on it (from
# local/) if you have them there: not one to give away.
set -euo pipefail
cd "$(dirname "$0")/.."

BOARD=${1:-}
[ -n "$BOARD" ] || { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
SRC=output/images OUT="output/images-$BOARD" MTOOLS=output/host/bin
[ -f "$SRC/sdcard.img" ] || { echo "no $SRC/sdcard.img: run make first" >&2; exit 1; }

TMP=$(mktemp); trap 'rm -f "$TMP"' EXIT
python3 app/sleepradiopi/config/soundboard.py "$BOARD" "$SRC/rpi-firmware/config.txt" > "$TMP"
rm -rf "$OUT"; mkdir -p "$OUT"
cp --reflink=auto "$SRC/boot.vfat" "$SRC/rootfs.squashfs" "$SRC/sdcard.img" "$OUT/"
"$MTOOLS/mcopy" -o -i "$OUT/boot.vfat" "$TMP" ::/config.txt

# The boot partition back into the whole-card image, where its table says p1 is.
START=$(sfdisk -d "$OUT/sdcard.img" | sed -n 's/.*img1 : start= *\([0-9]*\),.*/\1/p')
[ -n "$START" ] || { echo "can't find the boot partition in sdcard.img" >&2; exit 1; }
cmp -n "$(stat -c %s "$SRC/boot.vfat")" -i "$((START * 512)):0" "$SRC/sdcard.img" "$SRC/boot.vfat"
dd if="$OUT/boot.vfat" of="$OUT/sdcard.img" bs=512 seek="$START" conv=notrunc,fsync status=none
"$MTOOLS/mtype" -i "$OUT/sdcard.img@@$((START * 512))" ::/config.txt | cmp - "$TMP"
echo "made $OUT (config.txt checked)"
