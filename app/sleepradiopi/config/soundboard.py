"""Which sound board config.txt is for, and the release's config.txt made to suit it.

Every release has one config.txt, written for the HiFiBerry MiniAmp (or anything else that takes the plain
hifiberry-dac overlay). A radio with another board differs from it in a few lines, and its own config.txt says
which board it has: so an update (updater.py, scripts/update.sh) looks there first and changes the new one to
match, or the radio would come back silent. scripts/board-image.sh makes the first card the same way.

HiFiBerry Digi2 Pro (S/PDIF out: optical and coax, to an amp or DAC with a digital input):
  - its overlay is hifiberry-digi-pro (a WM8804, set up over I2C: GPIO2/3, shared happily with the RTC);
  - GPIO5 and 6 choose between its two clocks, so preset buttons 1 and 2 move to GPIO16 (pin 36) and GPIO26
    (pin 37): the MiniAmp's MUTE and SHUTDOWN, which this board hasn't got. Leave amp_mute_gpio at 0.

Only the standard library, and nothing from the app: the scripts run this file on a PC.

    python3 soundboard.py digi2pro NEW              NEW for that board, printed
    python3 soundboard.py --like CURRENT NEW        NEW for the board CURRENT is for, printed
"""
from __future__ import annotations

import re
import sys

STANDARD = "standard"
# board -> (the overlay that says it's this one, [(line to find, what it becomes)])
BOARDS = {
    "digi2pro": ("hifiberry-digi-pro", [
        # (force_eeprom_read=0: the overlay named here, and not also one from the board's own EEPROM)
        (r"dtoverlay=hifiberry-dac", "# HiFiBerry Digi2 Pro instead (S/PDIF; made by config/soundboard.py).\n"
                                     "force_eeprom_read=0\ndtoverlay=hifiberry-digi-pro"),
        (r"dtoverlay=gpio-key,gpio=5,(.*)", r"# (GPIO5 and 6 are the Digi2 Pro's clocks: buttons 1 and 2 are on GPIO16 and 26)"
                                            "\n" r"dtoverlay=gpio-key,gpio=16,\1"),
        (r"dtoverlay=gpio-key,gpio=6,(.*)", r"dtoverlay=gpio-key,gpio=26,\1"),
    ]),
}


def board_of(config: str) -> str:
    """The board a config.txt is for."""
    for board, (overlay, _) in BOARDS.items():
        if re.search(rf"^\s*dtoverlay={re.escape(overlay)}\s*(,.*)?$", config, re.M):
            return board
    return STANDARD


def for_board(config: str, board: str) -> str:
    """The release's config.txt, for this board. ValueError if it hasn't the lines to change (better no update
    than a silent radio)."""
    if board == STANDARD or board_of(config) == board:
        return config
    if board not in BOARDS:
        raise ValueError(f"no such sound board: {board} (known: {', '.join(BOARDS)})")
    for find, become in BOARDS[board][1]:
        config, n = re.subn(rf"^{find}[ \t]*$", become, config, flags=re.M)
        if n != 1:
            raise ValueError(f"config.txt can't be changed for the {board} board: {n} lines like {find}")
    return config


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "--like":
        with open(argv[1]) as f:
            board = board_of(f.read())
    elif len(argv) == 2:
        board = argv[0]
    else:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with open(argv[-1]) as f:
            sys.stdout.write(for_board(f.read(), board))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
