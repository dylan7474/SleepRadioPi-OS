import hashlib
from pathlib import Path

import pytest

from sleepradiopi import updater as up
from sleepradiopi.config import soundboard as sb
from test_updater import release  # noqa: F401  (the fixture)

REAL = Path(__file__).resolve().parents[2] / "board/sleepradiopi/config.txt"


def lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


def test_the_real_config_for_a_digi2_pro() -> None:
    std = REAL.read_text()
    digi = sb.for_board(std, "digi2pro")
    assert sb.board_of(std) == sb.STANDARD and sb.board_of(digi) == "digi2pro"
    assert "dtoverlay=hifiberry-dac" not in lines(digi)
    pins = [ln.split("gpio=")[1].split(",")[0] for ln in lines(digi) if ln.startswith("dtoverlay=gpio-key")]
    assert not {"2", "3", "5", "6", "18", "19", "20", "21"} & set(pins) and len(pins) == len(set(pins))
    assert set(lines(std)) - set(lines(digi)) == {ln for ln in lines(std) if ln == "dtoverlay=hifiberry-dac"
                                                  or "gpio=5," in ln or "gpio=6," in ln}      # nothing else changed
    assert sb.for_board(digi, "digi2pro") == digi and sb.for_board(std, sb.STANDARD) == std
    with pytest.raises(ValueError):
        sb.for_board("nothing to change\n", "digi2pro")
    with pytest.raises(ValueError):
        sb.for_board(std, "other")


def test_an_update_keeps_the_board(release) -> None:  # noqa: F811
    url, paths, image, remounts, tmp = release
    new = REAL.read_text() + "# new\n"
    (tmp / "release" / "config.txt").write_text(new)
    (paths.boot / "config.txt").write_text(sb.for_board(REAL.read_text(), "digi2pro"))
    req = up.fetch_manifest(url)
    req["config_txt"]["sha256"] = hashlib.sha256(new.encode()).hexdigest()
    up.install(req, paths)
    got = (paths.boot / "config.txt").read_text()
    assert got == sb.for_board(new, "digi2pro") and "# new" in got


def test_an_update_that_cannot_keep_the_board_changes_nothing(release) -> None:  # noqa: F811
    url, paths, image, remounts, tmp = release          # (the fixture's config.txt has no sound board line)
    digi = sb.for_board(REAL.read_text(), "digi2pro")
    (paths.boot / "config.txt").write_text(digi)
    with pytest.raises(ValueError, match="digi2pro"):
        up.install(up.fetch_manifest(url), paths)
    assert (paths.boot / "config.txt").read_text() == digi and remounts == []
    assert "root=/dev/mmcblk0p2" in (paths.boot / "cmdline.txt").read_text()
