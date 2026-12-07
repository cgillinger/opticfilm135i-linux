#!/usr/bin/env python3
"""Offline tests: the vendor's calibration rules (SA-003) against our own
capture of the Windows driver on the 135i (cal-data/capture).

The rules come from a third party's analysis of the macOS driver for the
OpticFilm 135; these tests are what ties them to this scanner. They show
that the rules reproduce every calibration code of our 3600 dpi capture
and its first shading upload, and that of135i.vendor_rule is computed
only (the module holds no I/O).

Run with:
    .venv/bin/python tests/test_vendor_rule.py
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from of135i import tables, vendor_rule  # noqa: E402

CAP = REPO / "cal-data" / "capture"


def _line(name: str, width: int) -> np.ndarray:
    return np.fromfile(CAP / name, dtype="<u2").reshape(-1, width, 3)


DARK_A = _line("cal-frame00285-len3072.bin", 512)[0]
DARK_B = _line("cal-frame00351-len3072.bin", 512)[0]
WHITE = _line("cal-frame00501-len31104.bin", 5184)[0]
GAIN_A = _line("cal-frame00585-len3072.bin", 512)[0]
GAIN_B = _line("cal-frame00651-len3072.bin", 512)[0]
SHADING = _line("cal-frame00797-len2889216.bin", 3762)

# What the vendor sent in that capture (register values).
CAPTURED_WHITE_OFFSET = [0x18F, 0x171, 0x183]
CAPTURED_GAIN = [0x2E, 0x21, 0x29]
CAPTURED_DARK_OFFSET = [0x10B, 0x10A, 0x10B]
CAPTURED_SCAN_OFFSET = [0x101, 0x005, 0x001]


def test_offset_register_is_sign_magnitude():
    assert vendor_rule.register_offset(0x10B) == -11
    assert vendor_rule.register_offset(0x005) == 5
    assert vendor_rule.offset_register(-143) == 0x18F
    for v in (-255, -1, 0, 1, 255):
        assert vendor_rule.register_offset(vendor_rule.offset_register(v)) == v
    print("test_offset_register_is_sign_magnitude OK")


def test_tables_send_the_captured_offsets():
    """The replay's own tables carry the captured white-line and scan
    offsets; afe_offsets_in reads them back."""
    assert vendor_rule.afe_offsets_in(tables.CAL_WHITE.ops) == CAPTURED_WHITE_OFFSET
    assert vendor_rule.afe_offsets_in(tables.CAL_SHADING_VERIFY.ops) == CAPTURED_SCAN_OFFSET
    assert vendor_rule.afe_offsets_in(tables.CAL_SHADING_MEASURE.ops) == CAPTURED_DARK_OFFSET
    assert vendor_rule.afe_offsets_in([]) is None
    print("test_tables_send_the_captured_offsets OK")


def test_zero_offsets_reproduce_the_capture():
    zero, diff = vendor_rule.zero_offsets(vendor_rule.black_level(DARK_A),
                                          vendor_rule.black_level(DARK_B))
    assert [vendor_rule.offset_register(o) for o in zero] == CAPTURED_WHITE_OFFSET
    assert all(d > 0 for d in diff)
    print("test_zero_offsets_reproduce_the_capture OK")


def test_gain_codes_reproduce_the_capture():
    white = vendor_rule.white_level(WHITE)
    assert vendor_rule.gain_codes(white) == CAPTURED_GAIN
    # The target is ours, from this capture: the whole interval that fits.
    for target in (54315, 54826):
        assert vendor_rule.gain_codes(white, target) == CAPTURED_GAIN, target
    for target in (54314, 54827, 81920):      # just outside, and the value reported for the 135
        assert vendor_rule.gain_codes(white, target) != CAPTURED_GAIN, target
    assert vendor_rule.gain_codes([0, 1, 10 ** 9]) == [63, 63, 0]
    print("test_gain_codes_reproduce_the_capture OK")


def test_dark_and_scan_offsets_reproduce_the_capture():
    from of135i import vendor_derived as vd
    zero, diff = vendor_rule.zero_offsets(vendor_rule.black_level(GAIN_A),
                                          vendor_rule.black_level(GAIN_B))
    dark = [vendor_rule.adjust_offset(o, vd.CAL_LINEDARK, d) for o, d in zip(zero, diff)]
    scan = [vendor_rule.adjust_offset(o, vd.CAL_PIXELDARK, d) for o, d in zip(dark, diff)]
    assert [vendor_rule.offset_register(o) for o in dark] == CAPTURED_DARK_OFFSET
    assert [vendor_rule.offset_register(o) for o in scan] == CAPTURED_SCAN_OFFSET
    print("test_dark_and_scan_offsets_reproduce_the_capture OK")


def test_trimmed_level_is_the_captured_dark_table():
    raw = (CAP / "shading-upload-len45856.bin").read_bytes()
    entries: list[tuple[int, int]] = []
    for i in range(0, len(raw), 512):
        block = raw[i:i + 504]
        entries += struct.iter_unpack("<HH", block[: len(block) // 4 * 4])
    captured = np.array(entries[: 3762 * 3])
    level = vendor_rule.trimmed_level(SHADING).reshape(-1)
    assert np.array_equal(captured[:, 0], level)
    assert set(np.unique(captured[:, 1])) == {0x4000}
    # The plain mean the driver uploads today is close, not equal.
    mean = np.rint(SHADING.astype(np.float64).mean(axis=0)).astype(np.int64).reshape(-1)
    assert not np.array_equal(captured[:, 0], mean)
    assert int(np.abs(captured[:, 0] - mean).max()) <= 7
    print("test_trimmed_level_is_the_captured_dark_table OK")


def test_report_on_the_capture_shows_no_difference_in_codes():
    """With the reference unit's own measurements the rules give exactly
    what the driver sends: every code difference is zero."""
    r = vendor_rule.report(
        dark_a=DARK_A, dark_b=DARK_B, white_line=WHITE,
        gain_check_a=GAIN_A, gain_check_b=GAIN_B, shading_meas=SHADING,
        applied_gain=CAPTURED_GAIN, applied_dark_offset=CAPTURED_DARK_OFFSET,
        sent_white_offset=CAPTURED_WHITE_OFFSET, sent_scan_offset=CAPTURED_SCAN_OFFSET)
    assert r["white_offset"]["difference"] == [0, 0, 0]
    assert r["gain"]["difference"] == [0, 0, 0]
    assert r["dark_offset"]["difference"] == [0, 0, 0]
    assert r["scan_offset"]["difference"] == [0, 0, 0]
    assert r["dark_table"]["entries"] == 3762 * 3
    assert r["dark_table"]["differing"] > 0
    import json
    json.dumps(r)   # JSON-ready as it stands
    print("test_report_on_the_capture_shows_no_difference_in_codes OK")


def test_report_without_sent_values_and_bad_shapes():
    r = vendor_rule.report(
        dark_a=DARK_A, dark_b=DARK_B, white_line=WHITE,
        gain_check_a=GAIN_A, gain_check_b=GAIN_B, shading_meas=SHADING,
        applied_gain=CAPTURED_GAIN, applied_dark_offset=CAPTURED_DARK_OFFSET)
    assert "sent" not in r["white_offset"] and "rule" in r["white_offset"]
    for bad in (np.zeros((3, 2)), np.zeros((10, 3))):
        try:
            vendor_rule.black_level(bad)
        except ValueError:
            continue
        raise AssertionError("black_level accepted a bad line")
    try:
        vendor_rule.trimmed_level(np.zeros((32, 4, 3)))
    except ValueError:
        pass
    else:
        raise AssertionError("trimmed_level accepted too few lines")
    print("test_report_without_sent_values_and_bad_shapes OK")


def test_flat_bracket_does_not_divide_by_zero():
    zero, diff = vendor_rule.zero_offsets([0, 0, 0], [0, 0, 0])
    assert diff == [0, 0, 0] and zero == [255, 255, 255]
    assert vendor_rule.adjust_offset(0, 10 ** 9, 0) == 255
    assert vendor_rule.adjust_offset(0, -10 ** 9, 0) == -255
    print("test_flat_bracket_does_not_divide_by_zero OK")


def test_module_has_no_io():
    src = (REPO / "of135i" / "vendor_rule.py").read_text()
    for word in ("usbio", "write_regs", "buf_write", "ctrl_transfer", "import usb"):
        assert word not in src, word
    print("test_module_has_no_io OK")


def main() -> int:
    tests = [
        test_offset_register_is_sign_magnitude,
        test_tables_send_the_captured_offsets,
        test_zero_offsets_reproduce_the_capture,
        test_gain_codes_reproduce_the_capture,
        test_dark_and_scan_offsets_reproduce_the_capture,
        test_trimmed_level_is_the_captured_dark_table,
        test_report_on_the_capture_shows_no_difference_in_codes,
        test_report_without_sent_values_and_bad_shapes,
        test_flat_bracket_does_not_divide_by_zero,
        test_module_has_no_io,
    ]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
