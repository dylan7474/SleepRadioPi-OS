"""Made-up signals: a DSC call as it sounds at 24 kHz."""
import dsc
import numpy as np


def pairs(s):
    return [int(s[i:i + 2]) for i in range(0, len(s), 2)]


def call(to, frm, ch, tc=100, eos=117):
    return [120] + pairs(to + "0") + [100] + pairs(frm + "0") + [tc, 126] + pairs("9000%02d" % ch) + [126] * 3 + [eos]


def clean(m, fo=0.0):
    x = 0
    for v in m:
        x ^= v
    dx = [125] * 6 + [m[0]] + m + [x, m[-1], m[-1]]
    rx = [111 - i for i in range(8)] + [m[0]] + m + [x]
    q = []
    for i, d in enumerate(dx):
        q += [d, rx[i]] if i < len(rx) else [d]
    bits = [0, 1] * 10 + [b for s in q for b in dsc.code(s)]
    f = np.where(np.repeat(bits, 20) == 1, 1300., 2100.)
    tone = np.sin(2 * np.pi * np.cumsum(f) / 24000)
    return np.exp(2j * np.pi * np.cumsum(f / 1700 * 3400 * tone + fo) / 24000)


def heard(m, snr, fo, rng, secs=2.0):
    """The call at snr dB (in 12.5 kHz), somewhere in `secs` of noise."""
    y = clean(m, fo)
    n = int(secs * 24000)
    z = (rng.normal(size=n) + 1j * rng.normal(size=n)) / 2 ** .5
    p = int(rng.integers(2000, n - len(y) - 2000))
    z[p:p + len(y)] += y * 10 ** (snr / 20) * (12500 / 24000) ** .5
    return z
