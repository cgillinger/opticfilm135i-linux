#!/usr/bin/env python3
"""Offline tests for the per-session calibration cache (2026-09-17).

No hardware. Covers:
  - a second plain-3600 frame in the same session reuses the first
    frame's calibration: no CAL_DARK_A/B/WHITE/GAIN_CHECK_A/B/
    SHADING_* phase runs, but tables.CAL_REWRITE does, patched with
    the cached gain codes;
  - --recalibrate (Scanner.recalibrate) forces a full calibration on
    every frame, cache or not;
  - on the wire, a cached frame is scanned with the same AFE offset
    registers (5/6/7) as the fresh frame its calibration came from,
    and differs from the captured rewrite in those writes only; the
    sidecar's "scan_offset_codes" says what was in force;
  - a (dpi, dual) key change forces a fresh calibration;
  - an exception after calibration but before the scan completes
    clears the cache, so the NEXT scan calibrates fresh rather than
    trusting a cache a failed scan did not earn;
  - the diag sidecar's "calibration" field is "fresh"/"cached";
  - the CLI's --park default is "semantic" for both scan and digitize.

Plain asserts, no pytest. Run with:
    .venv/bin/python tests/test_calibration_cache.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

sys.path.insert(0, str(Path(__file__).resolve().parent))

from of135i import tables
from tests.test_overscan import _RecordingScanner
from test_cal_wait_scanstop import sim_time                     # noqa: E402
from test_safety import FakeUsbDevice, _cal_buffers, make_scanner  # noqa: E402

_FULL_CAL_NAMES = {
    "cal_dark_a", "cal_dark_b", "cal_gain_check_a", "cal_gain_check_b",
    "cal_shading_measure", "cal_shading_upload",
}


def _names(runs):
    return [ph.name for ph, _inj in runs]


def test_batch_second_frame_reuses_cache_and_skips_full_calibration():
    rec = _RecordingScanner()
    rec.s._scan_plain(frame=1)
    first_names = set(_names(rec.runs))
    assert _FULL_CAL_NAMES <= first_names, first_names
    assert "cal_rewrite" not in first_names, first_names
    assert rec.s.last_diag["calibration"] == "fresh"
    assert rec.s.last_diag["gain_codes"] == [0x2E, 0x21, 0x29]
    assert rec.s._cal_cache is not None
    assert rec.s._cal_cache["key"] == (3600, False)
    assert rec.s._cal_cache["gain"] == (0x2E, 0x21, 0x29)

    rec.runs.clear()
    rec.s._scan_plain(frame=2)
    second_names = set(_names(rec.runs))
    assert not (_FULL_CAL_NAMES & second_names), second_names
    assert "cal_rewrite" in second_names, second_names
    rewrite_inject = next(inj for ph, inj in rec.runs if ph.name == "cal_rewrite")
    assert rewrite_inject == {
        "gain_r": bytes([0x2E]), "gain_g": bytes([0x21]), "gain_b": bytes([0x29]),
        # CAL_SHADING_VERIFY's 0x0101/0x0005/0x0001, not offset_codes.
        "offset_r_hi": b"\x01", "offset_r_lo": b"\x01",
        "offset_g_hi": b"\x00", "offset_g_lo": b"\x05",
        "offset_b_hi": b"\x00", "offset_b_lo": b"\x01",
    }, rewrite_inject
    assert rec.s.last_diag["calibration"] == "cached"
    # The cached diag fields still describe the (unchanged) calibration.
    assert rec.s.last_diag["gain_codes"] == [0x2E, 0x21, 0x29]
    assert tuple(rec.s.last_diag["offset_codes"]) == rec.s._cal_cache["offset"]
    print("test_batch_second_frame_reuses_cache_and_skips_full_calibration OK")


def _two_frames():
    """Frame 1 (fresh) and frame 2 (cached) in one session, on the fake
    device: each frame's host->device/read log and its sidecar."""
    fake = FakeUsbDevice(reg01=0x22, cal_buffers=_cal_buffers())
    s = make_scanner(fake, gate=None)
    frames = []
    with sim_time(0.01):
        for frame in (1, 2):
            s.initialize()
            start = len(fake.wire_log)
            s.scan(frame=frame)
            frames.append((fake.wire_log[start:], s.last_diag))
    assert [d["calibration"] for _, d in frames] == ["fresh", "cached"]
    return frames


def _afe_offset_write(entry):
    """(register, value) if the transfer writes AFE register 5, 6 or 7."""
    d = entry.get("data", b"")
    if (entry["t"] == "cw" and entry["wv"] == 0x83 and len(d) == 6
            and (d[0], d[2], d[4]) == (0x51, 0x5D, 0x5E) and d[1] in (5, 6, 7)):
        return d[1], (d[3] << 8) | d[5]
    return None


def _offsets_at_scan(log):
    """AFE 5/6/7 as last written before the scan: everything up to the
    frame's last bulk OUT, which is the scan phase's slope table."""
    last_bo = max(i for i, e in enumerate(log) if e["t"] == "bo")
    found = dict(w for w in map(_afe_offset_write, log[:last_bo]) if w)
    assert not any(_afe_offset_write(e) for e in log[last_bo:])
    return [found[5], found[6], found[7]]


def test_cached_frame_scans_with_the_fresh_frames_offsets():
    (fresh, fresh_diag), (cached, cached_diag) = _two_frames()
    a, b = _offsets_at_scan(fresh), _offsets_at_scan(cached)
    assert a == b, f"AFE 5/6/7 at the scan: fresh {a}, cached {b}"
    assert fresh_diag["scan_offset_codes"] == a
    assert cached_diag["scan_offset_codes"] == b
    # "offset_codes" keeps its meaning: the dark-line codes, in both.
    assert cached_diag["offset_codes"] == fresh_diag["offset_codes"]
    print("test_cached_frame_scans_with_the_fresh_frames_offsets OK")


def test_cached_frame_differs_from_the_captured_rewrite_in_offsets_only():
    new = _two_frames()[1][0]
    # The captured rewrite: inject the gains and nothing else.
    full = tables.CAL_REWRITE.injections
    gains_only = {k: v for k, v in full.items() if k.startswith("gain_")}
    object.__setattr__(tables.CAL_REWRITE, "injections", gains_only)
    try:
        old = _two_frames()[1][0]
    finally:
        object.__setattr__(tables.CAL_REWRITE, "injections", full)
    assert len(new) == len(old), (len(new), len(old))
    changed = [(_afe_offset_write(o), _afe_offset_write(n))
               for o, n in zip(old, new) if o != n]
    # R and B; G is 0x0005 in the capture and in the calibration alike.
    assert changed == [((5, 0x0001), (5, 0x0101)), ((7, 0x0000), (7, 0x0001))], changed
    print("test_cached_frame_differs_from_the_captured_rewrite_in_offsets_only OK")


def test_dual_sidecar_records_the_scan_offsets():
    for ir, dpi in ((False, 600), (True, 3600)):
        fake = FakeUsbDevice(reg01=0x22, cal_buffers=_cal_buffers())
        s = make_scanner(fake, gate=None)
        with sim_time(0.01):
            s.initialize(ir=ir)
            start = len(fake.wire_log)
            s.scan(frame=1, ir=ir, dpi=dpi)
        assert s.last_diag["scan_offset_codes"] == _offsets_at_scan(fake.wire_log[start:])
    print("test_dual_sidecar_records_the_scan_offsets OK")


def test_recalibrate_forces_full_calibration_every_frame():
    rec = _RecordingScanner()
    rec.s.recalibrate = True
    rec.s._scan_plain(frame=1)
    assert _FULL_CAL_NAMES <= set(_names(rec.runs))
    assert rec.s.last_diag["calibration"] == "fresh"
    # A cache WAS recorded (a successful full calibration always caches),
    # but --recalibrate must still ignore it on the next frame.
    assert rec.s._cal_cache is not None

    rec.runs.clear()
    rec.s._scan_plain(frame=2)
    names = set(_names(rec.runs))
    assert _FULL_CAL_NAMES <= names, names
    assert "cal_rewrite" not in names, names
    assert rec.s.last_diag["calibration"] == "fresh"
    print("test_recalibrate_forces_full_calibration_every_frame OK")


def test_cache_key_mismatch_forces_fresh_calibration():
    rec = _RecordingScanner()
    rec.s._scan_plain(frame=1)
    assert rec.s._cal_cache["key"] == (3600, False)
    # Simulate a different (dpi, dual) kind having run in between (dual
    # scans clear the cache themselves -- see _scan_dual -- this pokes
    # the key directly to isolate the mismatch check in _scan_plain).
    rec.s._cal_cache["key"] = (600, True)

    rec.runs.clear()
    rec.s._scan_plain(frame=2)
    names = set(_names(rec.runs))
    assert _FULL_CAL_NAMES <= names, names
    assert "cal_rewrite" not in names, names
    assert rec.s.last_diag["calibration"] == "fresh"
    assert rec.s._cal_cache["key"] == (3600, False)
    print("test_cache_key_mismatch_forces_fresh_calibration OK")


def test_exception_after_calibration_clears_cache():
    rec = _RecordingScanner()
    rec.s._scan_plain(frame=1)
    assert rec.s._cal_cache is not None

    real_run_phase = rec._run_phase

    def _failing_run_phase(phase, **inject):
        if phase.name == tables.POSITION.name:
            raise RuntimeError("simulated position failure")
        return real_run_phase(phase, **inject)

    rec.s._run_phase = _failing_run_phase  # type: ignore[method-assign]
    try:
        rec.s._scan_plain(frame=2)
    except RuntimeError as e:
        assert "simulated position failure" in str(e)
    else:
        raise AssertionError("expected the simulated failure to propagate")
    assert rec.s._cal_cache is None, "a failed scan must not leave a cache"

    # Restore the recorder and confirm the NEXT scan calibrates fresh
    # rather than trusting anything from the failed attempt.
    rec.s._run_phase = real_run_phase  # type: ignore[method-assign]
    rec.runs.clear()
    rec.s._scan_plain(frame=3)
    names = set(_names(rec.runs))
    assert _FULL_CAL_NAMES <= names, names
    assert "cal_rewrite" not in names, names
    assert rec.s.last_diag["calibration"] == "fresh"
    print("test_exception_after_calibration_clears_cache OK")


def test_dual_scan_clears_any_plain_cache():
    """A dual scan's own calibration overwrites the shading table in
    scanner RAM; a same-key plain cache from earlier in the session must
    not survive it (see _scan_dual's opening comment). _scan_dual clears
    the cache as its very first action, before touching any dual table
    -- so a deliberately incomplete fake table still exercises the guard:
    whatever _scan_dual raises next (AttributeError, from the fake
    lacking real phases) is irrelevant here."""
    rec = _RecordingScanner()
    rec.s._scan_plain(frame=1)
    assert rec.s._cal_cache is not None

    class _DummyTable:
        IMAGE_WIDTH = 1
        DPI = 3600

    try:
        rec.s._scan_dual(_DummyTable)
    except Exception:
        pass
    assert rec.s._cal_cache is None
    print("test_dual_scan_clears_any_plain_cache OK")


def test_last_cal_data_fresh_then_cached():
    import numpy as np
    rec = _RecordingScanner()
    rec.s._scan_plain(frame=1)
    d = rec.s.last_cal_data
    assert d is not None
    assert set(d) == {"white_line", "dark_a", "dark_b", "shading_meas", "verify_meas",
                      "shading_table", "shading_table2", "gain_codes", "offset_codes",
                      "dpi", "dual", "gain_check_a", "gain_check_b"}, sorted(d)
    # The gain bracket is exported for offline checks, and the vendor-rule
    # comparison (SA-003, computed only) is in the diagnostics.
    assert d["gain_check_a"].dtype == np.uint16 and d["gain_check_a"].shape[1] == 3
    assert d["gain_check_b"].dtype == np.uint16 and d["gain_check_b"].shape[1] == 3
    vr = rec.s.last_diag["vendor_rule"]
    assert vr is not None and "not sent" in vr.get("source", ""), vr
    assert d["white_line"].shape == (3762, 3) and d["white_line"].dtype == np.uint16
    assert d["dark_a"].dtype == np.uint16 and d["dark_a"].shape[1] == 3
    assert d["shading_meas"].shape == (128, 3762, 3) and d["shading_meas"].dtype == np.uint16
    assert d["verify_meas"].shape == (128, 3762, 3)
    assert d["shading_table"].dtype == np.uint8 and d["shading_table2"].dtype == np.uint8
    assert d["gain_codes"].tolist() == [0x2E, 0x21, 0x29]
    assert d["offset_codes"].tolist() == list(rec.s.last_diag["offset_codes"])
    assert int(d["dpi"]) == 3600 and bool(d["dual"]) is False
    rec.s._scan_plain(frame=2)                      # cache hit: nothing measured
    assert rec.s.last_diag["calibration"] == "cached"
    assert rec.s.last_cal_data is None
    assert rec.s.last_diag["vendor_rule"] is None   # nothing measured, nothing compared
    print("test_last_cal_data_fresh_then_cached OK")


def test_cli_park_default_is_semantic():
    from of135i import cli
    parser = cli.build_parser()
    scan_defaults = parser.parse_args(["scan", "-o", "/tmp/x.tiff"])
    assert scan_defaults.park == "semantic", scan_defaults.park
    assert scan_defaults.recalibrate is False
    dig_defaults = parser.parse_args(["digitize", "-o", "/tmp/roll"])
    assert dig_defaults.park == "semantic", dig_defaults.park
    assert dig_defaults.recalibrate is False
    print("test_cli_park_default_is_semantic OK")


def main():
    tests = [
        test_batch_second_frame_reuses_cache_and_skips_full_calibration,
        test_cached_frame_scans_with_the_fresh_frames_offsets,
        test_cached_frame_differs_from_the_captured_rewrite_in_offsets_only,
        test_dual_sidecar_records_the_scan_offsets,
        test_recalibrate_forces_full_calibration_every_frame,
        test_cache_key_mismatch_forces_fresh_calibration,
        test_exception_after_calibration_clears_cache,
        test_dual_scan_clears_any_plain_cache,
        test_last_cal_data_fresh_then_cached,
        test_cli_park_default_is_semantic,
    ]
    for t in tests:
        t()
        print(f"  ok  {t.__name__}")
    print(f"\n{len(tests)} tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
