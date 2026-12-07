"""The vendor's calibration rules, computed beside the driver's own.

SHADOW ONLY: nothing in this module is sent to the scanner. The driver
calibrates as before (calibrate.py); after a fresh plain calibration it
also works out what the vendor's rules would have given from the same
measurements and stores the comparison in the frame's diag.json under
"vendor_rule". The point is evidence from more than one unit before any
rule replaces a value fitted to, or replayed from, the reference unit.

The rules are finding SA-003 (docs/static-analysis.md): a third party's
static analysis of the vendor's macOS driver for the OpticFilm 135,
checked here against our own capture of the Windows driver on the 135i
(cal-data/capture, tests/test_vendor_rule.py). They are a hypothesis until
run on hardware. This module imports vendor_derived, so it must never be
imported by calibrate.py, device.py at module level, or anything the SANE
table generator loads (tests/test_vendor_isolation.py).

Offsets here are signed (-255..255). The AFE register is sign-magnitude:
bit 8 set means minus (0x10b is -11, not 267).
"""

from __future__ import annotations

import numpy as np

from . import vendor_derived as vd

OFFSET_REF_LO = 0x80    # the two offsets the bracket is measured at
OFFSET_REF_HI = 0xFF
OFFSET_LIMIT = 255
GAIN_CODE_MAX = 63

# Our own capture, not the vendor analysis: the white target that gives
# the captured gain codes (0x2e, 0x21, 0x29) from the captured white line
# on all three channels is anything from 54315 to 54826. 54613 is 2/3 of
# the 81920 reported for the 135. One capture, one unit.
GAIN_TARGET = 54613


def register_offset(value: int) -> int:
    """AFE offset register value -> signed offset."""
    value = int(value)
    return -(value & 0xFF) if value & 0x100 else value & 0xFF


def offset_register(offset: int) -> int:
    """Signed offset -> AFE offset register value."""
    offset = int(offset)
    return offset if offset >= 0 else 0x100 | -offset


def black_level(line: np.ndarray) -> list[int]:
    """Black level of a calibration line, per channel: the integer mean of
    the covered pixels. `line` is (N, 3)."""
    a = np.asarray(line)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError(f"expected (N, 3) array, got shape {a.shape}")
    first, count = vd.CAL_OPTICAL_BLACK
    if a.shape[0] < first + count:
        raise ValueError(f"line of {a.shape[0]} pixels has no {count} covered pixels from {first}")
    px = a[first:first + count].astype(np.int64)
    return [int(px[:, c].sum()) // count for c in range(3)]


def white_level(line: np.ndarray) -> list[int]:
    """White level of a calibration line, per channel: the largest integer
    mean of a block of neighbouring pixels, blocks counted from pixel 0."""
    a = np.asarray(line)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError(f"expected (N, 3) array, got shape {a.shape}")
    n = vd.CAL_WHITE_BLOCK
    whole = a.shape[0] // n * n
    if whole == 0:
        raise ValueError(f"line of {a.shape[0]} pixels is shorter than one block")
    blocks = a[:whole].astype(np.int64).reshape(-1, n, 3).sum(axis=1) // n
    return [int(blocks[:, c].max()) for c in range(3)]


def _cdiv(a: int, b: int) -> int:
    """Integer division that rounds towards zero."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def adjust_offset(offset: int, delta: int, dac_diff: int) -> int:
    """The offset that moves the black level by `delta` counts. `dac_diff`
    is the level at OFFSET_REF_HI minus the level at OFFSET_REF_LO, at the
    gain in use (1 if it is zero)."""
    step = _cdiv(int(delta) * (OFFSET_REF_HI - OFFSET_REF_LO), int(dac_diff) or 1)
    return max(-OFFSET_LIMIT, min(OFFSET_LIMIT, int(offset) + step))


def zero_offsets(black_lo: list[int], black_hi: list[int]) -> tuple[list[int], list[int]]:
    """(offsets that bring black to zero, dac_diff per channel) from the
    black levels at OFFSET_REF_LO and OFFSET_REF_HI."""
    diffs = [int(hi) - int(lo) for lo, hi in zip(black_lo, black_hi)]
    return [adjust_offset(OFFSET_REF_HI, -int(hi), d) for hi, d in zip(black_hi, diffs)], diffs


def gain_codes(white: list[int], target: int = GAIN_TARGET) -> list[int]:
    """Gain codes from the white level read at gain code 0."""
    out = []
    for w in white:
        if w <= 0:
            out.append(GAIN_CODE_MAX)
            continue
        out.append(max(0, min(GAIN_CODE_MAX, int(vd.CAL_GAIN_K - vd.CAL_GAIN_K * w / target))))
    return out


def trimmed_level(measurement: np.ndarray) -> np.ndarray:
    """Level of every sample over the shading lines: the largest and the
    smallest CAL_SHADING_TRIM values of a sample are dropped and the rest
    averaged, rounding down. `measurement` is (lines, width, 3); returns
    (width, 3) int64."""
    a = np.asarray(measurement)
    if a.ndim != 3 or a.shape[2] != 3:
        raise ValueError(f"expected (lines, width, 3) array, got shape {a.shape}")
    trim = vd.CAL_SHADING_TRIM
    keep = a.shape[0] - 2 * trim
    if keep <= 0:
        raise ValueError(f"{a.shape[0]} lines are too few to drop {trim} at each end")
    return np.sort(a.astype(np.int64), axis=0)[trim:-trim].sum(axis=0) // keep


def afe_offsets_in(ops) -> list[int] | None:
    """The last AFE offset register values (addresses 5, 6, 7) an op stream
    writes, or None if it does not write all three. Reads the driver's own
    capture-derived tables: what the replay sends for values it does not
    compute."""
    found: dict[int, int] = {}
    for op in ops:
        d = getattr(op, "data", b"")
        if getattr(op, "kind", "") != "cw" or len(d) != 6:
            continue
        if d[0] == 0x51 and d[2] == 0x5D and d[4] == 0x5E and d[1] in (5, 6, 7):
            found[d[1]] = (d[3] << 8) | d[5]
    if set(found) != {5, 6, 7}:
        return None
    return [found[5], found[6], found[7]]


def report(*, dark_a, dark_b, white_line, gain_check_a, gain_check_b,
           shading_meas, applied_gain, applied_dark_offset,
           sent_white_offset=None, sent_scan_offset=None) -> dict:
    """What the vendor's rules give from one calibration's measurements,
    beside what the driver sent. Pure; JSON-ready.

    dark_a/dark_b: the black bracket at gain code 0 (offsets 0x80, 0xff).
    white_line: the white line at gain code 0.
    gain_check_a/_b: the black bracket at the applied gain codes.
    shading_meas: the 128 dark lines.
    applied_gain / applied_dark_offset: the codes the driver computed and
    sent (register values). sent_white_offset / sent_scan_offset: the
    register values the replay sends for the white line and for the white
    lines and the scan, which the driver does not compute.

    Limits: the white line was taken at sent_white_offset, not at the
    rule's own zero offsets, and the gain bracket at applied_gain, not at
    the rule's gain codes. Where those differ from the rule's, the later
    rule values are an estimate.
    """
    b0, b1 = black_level(dark_a), black_level(dark_b)
    zero, diff0 = zero_offsets(b0, b1)
    white = white_level(white_line)
    gains = gain_codes(white)
    g0, g1 = black_level(gain_check_a), black_level(gain_check_b)
    zero_g, diff_g = zero_offsets(g0, g1)
    dark = [adjust_offset(o, vd.CAL_LINEDARK, d) for o, d in zip(zero_g, diff_g)]
    scan = [adjust_offset(o, vd.CAL_PIXELDARK, d) for o, d in zip(dark, diff_g)]

    def offsets(rule, sent):
        out = {"rule": [offset_register(o) for o in rule], "rule_signed": list(rule)}
        if sent is not None:
            signed = [register_offset(v) for v in sent]
            out["sent"] = [int(v) for v in sent]
            out["sent_signed"] = signed
            out["difference"] = [r - s for r, s in zip(rule, signed)]
        return out

    meas = np.asarray(shading_meas)
    trimmed = trimmed_level(meas)
    mean = np.rint(meas.astype(np.float64).mean(axis=0)).astype(np.int64)
    delta = trimmed - mean
    applied_gain = [int(g) for g in applied_gain]
    return {
        "source": "SA-003 (docs/static-analysis.md); hypothesis, computed only, not sent",
        "black_gain0": {"at_0x80": b0, "at_0xff": b1, "dac_diff": diff0},
        "white_offset": offsets(zero, sent_white_offset),
        "white_level": white,
        "gain": {"rule": gains, "applied": applied_gain,
                 "difference": [r - a for r, a in zip(gains, applied_gain)],
                 "target": GAIN_TARGET},
        "black_at_gain": {"at_0x80": g0, "at_0xff": g1, "dac_diff": diff_g},
        "dark_offset": offsets(dark, applied_dark_offset),
        "scan_offset": offsets(scan, sent_scan_offset),
        "dark_table": {"entries": int(delta.size),
                       "differing": int(np.count_nonzero(delta)),
                       "max_abs_difference": int(np.abs(delta).max()) if delta.size else 0},
    }
