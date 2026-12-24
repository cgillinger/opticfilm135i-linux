#!/usr/bin/env python3
"""Offline tests for of135i.image — no hardware required.

Plain asserts, no pytest dependency. Run with:
    .venv/bin/python driver/tests/test_offline.py
"""

import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from of135i import image


def _make_raw(lines: int, width: int, extra_bytes: bytes = b"") -> tuple[bytes, np.ndarray]:
    """Build a synthetic pixel-interleaved RGB16LE buffer with known,
    distinct per-pixel values, plus the expected assembled array."""
    expected = np.zeros((lines, width, 3), dtype="<u2")
    raw = bytearray()
    for y in range(lines):
        for x in range(width):
            r = (y * 1000 + x * 3 + 0) & 0xFFFF
            g = (y * 1000 + x * 3 + 1) & 0xFFFF
            b = (y * 1000 + x * 3 + 2) & 0xFFFF
            expected[y, x] = (r, g, b)
            raw += struct.pack("<HHH", r, g, b)
    raw += extra_bytes
    return bytes(raw), expected


def test_assemble_shape_and_endianness():
    width, lines = 5, 4
    raw, expected = _make_raw(lines, width)
    arr = image.assemble(raw, width)
    assert arr.shape == (lines, width, 3), f"shape {arr.shape}"
    assert arr.dtype == np.uint16, f"dtype {arr.dtype}"
    assert np.array_equal(arr, expected), "pixel values / endianness mismatch"
    print("test_assemble_shape_and_endianness OK")


def test_assemble_trims_partial_trailing_line():
    width, lines = 6, 3
    raw, expected = _make_raw(lines, width, extra_bytes=b"\x01\x02\x03")  # 3 stray bytes
    arr = image.assemble(raw, width)
    assert arr.shape == (lines, width, 3), f"shape {arr.shape} (trailing partial line not trimmed)"
    assert np.array_equal(arr, expected)
    print("test_assemble_trims_partial_trailing_line OK")


def test_assemble_single_pixel():
    raw = struct.pack("<HHH", 0x0001, 0x0203, 0x0405)
    arr = image.assemble(raw, width=1)
    assert arr.shape == (1, 1, 3)
    assert arr[0, 0, 0] == 0x0001
    assert arr[0, 0, 1] == 0x0203
    assert arr[0, 0, 2] == 0x0405
    print("test_assemble_single_pixel OK")


def test_tiff_roundtrip_via_pillow():
    from PIL import Image

    width, lines = 17, 9  # deliberately non-round dims
    xs = np.linspace(0, 65535, width, dtype="<u2")
    ys = np.linspace(0, 65535, lines, dtype="<u2")
    arr = np.zeros((lines, width, 3), dtype="<u2")
    arr[:, :, 0] = xs[None, :]                # R: horizontal gradient
    arr[:, :, 1] = ys[:, None]                # G: vertical gradient
    arr[:, :, 2] = (xs[None, :].astype(np.uint32) + ys[:, None].astype(np.uint32)) & 0xFFFF  # B: mix

    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "gradient.tiff"
        image.write_tiff16(arr, path)

        im = Image.open(path)
        assert im.size == (width, lines), f"PIL size {im.size} != {(width, lines)}"
        assert im.mode == "RGB", f"unexpected PIL mode {im.mode}"
        # Sanity-check the TIFF tags Pillow parsed out of our IFD.
        assert im.tag_v2[258] == (16, 16, 16), f"BitsPerSample {im.tag_v2[258]}"
        assert im.tag_v2[262] == 2, f"PhotometricInterpretation {im.tag_v2[262]}"
        assert im.tag_v2[277] == 3, f"SamplesPerPixel {im.tag_v2[277]}"

        # Note: Pillow has no true 16-bit-per-channel RGB mode; its
        # "RGB;16L" rawmode decoder for 16-bit RGB TIFFs truncates each
        # sample to its high byte. That's still a real, independent
        # check that width/height/strip offsets/sample order in our
        # writer are correct — compare against the same truncation.
        got = np.array(im)
        assert got.shape == (lines, width, 3), f"PIL array shape {got.shape}"
        assert got.dtype == np.uint8, f"PIL array dtype {got.dtype}"
        expected_hi = (arr >> 8).astype(np.uint8)
        assert np.array_equal(got, expected_hi), "TIFF round-trip pixel mismatch (high byte)"
    print("test_tiff_roundtrip_via_pillow OK")


def test_pnm_roundtrip_via_pillow():
    from PIL import Image

    width, lines = 11, 6
    rng = np.random.default_rng(42)
    arr = rng.integers(0, 65536, size=(lines, width, 3), dtype=np.uint32).astype("<u2")

    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "gradient.ppm"
        image.write_pnm16(arr, path)

        im = Image.open(path)
        assert im.size == (width, lines), f"PIL size {im.size} != {(width, lines)}"

        # Same Pillow limitation as the TIFF case: no true 16-bit RGB
        # mode. For a maxval=65535 PPM, Pillow's reader proportionally
        # rescales each big-endian sample to 0-255 (value/65535*255,
        # rounded) rather than truncating. Still a real, independent
        # check that our header + big-endian sample order are correct.
        got = np.array(im)
        assert got.shape == (lines, width, 3), f"PIL array shape {got.shape}"
        assert got.dtype == np.uint8, f"PIL array dtype {got.dtype}"
        expected = np.round(arr.astype(np.float64) / 65535 * 255).astype(np.uint8)
        assert np.array_equal(got, expected), "PNM round-trip pixel mismatch (rescaled)"
    print("test_pnm_roundtrip_via_pillow OK")


def test_tiff_icc_profile_via_pillow():
    from PIL import Image

    arr = np.full((5, 7, 3), 12345, dtype="<u2")
    icc = image.srgb_icc()
    assert icc[36:40] == b"acsp", "srgb.icc is not an ICC profile"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "positive.tiff"
        image.write_tiff16(arr, path, icc=icc)
        im = Image.open(path)
        assert im.info.get("icc_profile") == icc, "ICC profile not round-tripped"
        assert im.size == (7, 5) and im.tag_v2[258] == (16, 16, 16)
        # Pixel data must be untouched by the extra tag.
        raw = Path(path).read_bytes()
        assert raw[8:8 + arr.nbytes] == arr.tobytes()

        image.write_tiff16(arr, path)
        assert "icc_profile" not in Image.open(path).info
    print("test_tiff_icc_profile_via_pillow OK")


def test_tiff_resolution_tags():
    """XResolution/YResolution/ResolutionUnit are baseline-required fields
    and carry the scan's real dpi: without them a 3600 dpi scan is read as
    72 dpi and its physical size is lost. Checked through Pillow's tag
    parser, including the no-dpi fallback (unit 1 = no absolute unit, so
    the values state the pixel aspect ratio only)."""
    from PIL import Image

    arr = np.full((5, 7, 3), 4242, dtype="<u2")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "scan.tiff"
        image.write_tiff16(arr, path, dpi=3600)
        im = Image.open(path)
        assert im.tag_v2[282] == 3600 and im.tag_v2[283] == 3600, (
            im.tag_v2[282], im.tag_v2[283])
        assert im.tag_v2[296] == 2, f"ResolutionUnit {im.tag_v2[296]} != inch"
        assert im.info.get("dpi") == (3600, 3600), im.info.get("dpi")
        # The new out-of-line RATIONAL block must not have moved the pixels.
        assert Path(path).read_bytes()[8:8 + arr.nbytes] == arr.tobytes()

        # Both out-of-line blocks (resolution + ICC) in one file.
        image.write_tiff16(arr, path, icc=image.srgb_icc(), dpi=1200)
        im = Image.open(path)
        assert im.info.get("dpi") == (1200, 1200), im.info.get("dpi")
        assert im.info.get("icc_profile") == image.srgb_icc()

        # No dpi: TIFF's own "no absolute unit" -- still baseline-conformant.
        image.write_tiff16(arr, path)
        im = Image.open(path)
        assert im.tag_v2[296] == 1, f"ResolutionUnit {im.tag_v2[296]} != none"
        assert im.tag_v2[282] == 1 and im.tag_v2[283] == 1
    print("test_tiff_resolution_tags OK")


def test_tiff_anisotropic_resolution():
    """The 2400 dpi dual profile has anisotropic pixels (3600 across the
    sensor, 2400 along the film). Writing a single square dpi stretches the
    image 1.5x for a square-pixel viewer (the dual2400 proportion FAIL,
    Test 62). sampling_resolution states the true per-axis scale, and
    write_tiff16 must record X != Y so a TIFF-aware viewer shows correct
    proportions without resampling the raw pixels."""
    from PIL import Image

    assert image.sampling_resolution(2400) == (3600, 2400)
    for d in (600, 1200, 3600, 7200):
        assert image.sampling_resolution(d) == (d, d), d

    arr = np.full((5, 7, 3), 4242, dtype="<u2")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "dual2400.tiff"
        image.write_tiff16(arr, path, dpi=image.sampling_resolution(2400))
        im = Image.open(path)
        assert im.tag_v2[282] == 3600, im.tag_v2[282]   # XResolution: across
        assert im.tag_v2[283] == 2400, im.tag_v2[283]   # YResolution: along
        assert im.tag_v2[296] == 2, im.tag_v2[296]       # unit inch
        assert Path(path).read_bytes()[8:8 + arr.nbytes] == arr.tobytes()  # pixels intact

        # An int stays square (back-compat).
        image.write_tiff16(arr, path, dpi=3600)
        im = Image.open(path)
        assert im.tag_v2[282] == 3600 and im.tag_v2[283] == 3600
    print("test_tiff_anisotropic_resolution OK")


def test_axis_dpi_rotation_parity():
    """cli._axis_dpi must swap the (x, y) resolution on every odd 90 deg turn
    (Astra: anisotropic per-axis dpi must follow rotation). The delivered
    strip is (across=width, along=height); --rotate adds rotate//90 quarter-
    turns and the --positive path adds a rot90(,3). Only dpi2400 is
    anisotropic, so only it can change under rotation."""
    from types import SimpleNamespace
    from of135i import cli

    def ad(dpi, rotate, positive):
        return cli._axis_dpi(SimpleNamespace(dpi=dpi, rotate=rotate), positive)

    # 2400: (across=3600, along=2400) unrotated; swaps on odd quarter-turns.
    assert ad(2400, 0, False) == (3600, 2400)
    assert ad(2400, 90, False) == (2400, 3600)
    assert ad(2400, 180, False) == (3600, 2400)
    assert ad(2400, 270, False) == (2400, 3600)
    # --positive adds 3 quarter-turns (odd) -> swapped at rotate 0.
    assert ad(2400, 0, True) == (2400, 3600)
    assert ad(2400, 90, True) == (3600, 2400)
    # Isotropic profiles never change.
    for r in (0, 90, 180, 270):
        assert ad(3600, r, False) == (3600, 3600), r
        assert ad(600, r, True) == (600, 600), r
    print("test_axis_dpi_rotation_parity OK")


def _small_dual_raw(dpi, vis_lines, aperture, W=8, clipped=False):
    """Small-width alternating IR/visible raw for the digitize metadata
    test (mirrors tests/test_dual_overscan._small_dual_raw): bright
    aperture between aperture=(a, b) visible-line indices, an asymmetric
    across-width ramp, small W (the coverage detector reads only the
    central width band)."""
    a, b = aperture
    col = np.full(vis_lines, 800, dtype=np.uint16)
    col[max(0, a):b] = 40000
    if clipped:
        col[:b] = 40000
    wire = vis_lines * 2
    inter = np.empty(wire, dtype=np.uint16)
    inter[0::2] = col
    inter[1::2] = col
    ramp = np.linspace(1.0, 0.6, W)
    img = (inter[:, None].astype(np.float64) * ramp[None, :]).astype(np.uint16)
    return np.repeat(img[:, :, None], 3, axis=2).astype("<u2").tobytes(), W


def _xy_res(path):
    from PIL import Image
    im = Image.open(path)
    return int(im.tag_v2[282]), int(im.tag_v2[283])


def test_digitize_cleaning_receives_dpi_and_honors_no_clean():
    """Exercise the second real CLI writer with its existing dual fixture."""
    import argparse
    from of135i import cli
    calls = []
    original = cli.image.remove_dust

    def spy(visible, ir, *, dpi):
        calls.append(dpi)
        return visible.copy()

    cli.image.remove_dust = spy
    try:
        for dpi in (600, 2400):
            lpm = dpi / 25.4
            raw, width = _small_dual_raw(dpi, round(40*lpm),
                                        (round(4*lpm), round(34*lpm)))
            for no_clean in (False, True):
                calls.clear()
                args = argparse.Namespace(dpi=dpi, ir=True, no_clean=no_clean,
                                          rotate=0, positive=False)
                with tempfile.TemporaryDirectory() as d:
                    main, _, _, cleaned, coverage = cli._finish_digitize_frame(
                        args, raw, width, str(Path(d) / "f1.tiff"), dual=True)
                    assert main is not None and coverage.verified
                    assert calls == ([] if no_clean else [dpi]), calls
                    assert cleaned is not no_clean
    finally:
        cli.image.remove_dust = original
    print("test_digitize_cleaning_receives_dpi_and_honors_no_clean OK")


def test_digitize_dual_metadata_axes_follow_each_flow():
    """The real _finish_digitize_frame export, read back from disk.
    digitize keeps three separate flows with different rotation:
      - MAIN negative and the IR channel are only --rotate'd (never the
        --positive mirror), so both follow cli._axis_dpi(args, False) and
        share axes;
      - the positive PREVIEW carries the vendor mirror+rot90(,3), so it
        follows cli._axis_dpi(args, True).
    At 2400 dpi (anisotropic) the axes must differ from a naive square
    tag; at an isotropic dpi they are square. Checked for --positive off
    and on and every 90 deg rotation, plus the failed-coverage overscan
    (only the overscan frames are written, still orientation-correct)."""
    import argparse
    import os
    from of135i import cli
    raw2400, W = _small_dual_raw(2400, 3200, (300, 3000))
    for positive in (False, True):
        for rotate in (0, 90, 180, 270):
            args = argparse.Namespace(dpi=2400, ir=True, no_clean=True,
                                      rotate=rotate, positive=positive)
            want_main = cli._axis_dpi(args, False)      # main/IR: --rotate only
            want_prev = cli._axis_dpi(args, True)        # preview: +mirror/rot90
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "f1.tiff")
                main, irf, prev, cleaned, cov = cli._finish_digitize_frame(
                    args, raw2400, W, out, dual=True)
                assert cov is not None and cov.verified, (positive, rotate,
                                                           cov.reason if cov else None)
                assert _xy_res(main) == want_main, (positive, rotate)
                assert irf is not None and _xy_res(irf) == want_main, (
                    "IR follows the main negative's axes", positive, rotate)
                assert _xy_res(cli._overscan_raw_path(out)) == want_main, (positive, rotate)
                ir_over = os.path.join(d, "f1-ir.overscan.tiff")
                assert _xy_res(ir_over) == want_main, (positive, rotate)
                if positive:
                    assert prev is not None and _xy_res(prev) == want_prev, (rotate,)
                else:
                    assert prev is None

    # Failed coverage: only overscan frames, still orientation-correct.
    clip, _ = _small_dual_raw(2400, 3200, (0, 3000), clipped=True)
    args = argparse.Namespace(dpi=2400, ir=True, no_clean=True, rotate=90, positive=False)
    want_main = cli._axis_dpi(args, False)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "f1.tiff")
        main, irf, prev, cleaned, cov = cli._finish_digitize_frame(
            args, clip, W, out, dual=True)
        assert cov is not None and not cov.verified
        assert main is None and not os.path.exists(out)
        assert _xy_res(cli._overscan_raw_path(out)) == want_main
        assert _xy_res(os.path.join(d, "f1-ir.overscan.tiff")) == want_main

    # Isotropic dpi: main, IR and preview are all square.
    dpi = 600
    lpm = dpi / 25.4
    raw600, W6 = _small_dual_raw(dpi, int(round(40 * lpm)),
                                 (int(round(4 * lpm)), int(round(34 * lpm))))
    args = argparse.Namespace(dpi=dpi, ir=True, no_clean=True, rotate=90, positive=True)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "f1.tiff")
        main, irf, prev, cleaned, cov = cli._finish_digitize_frame(
            args, raw600, W6, out, dual=True)
        assert cov is not None and cov.verified, cov.reason if cov else None
        for p in (main, irf, prev):
            assert _xy_res(p) == (dpi, dpi), p
    print("test_digitize_dual_metadata_axes_follow_each_flow OK")


# ------------------------------------------------ digitize staging (Test 35)


def test_digitize_layout_and_paths():
    from of135i import digitize
    assert digitize.roll_dirname("", 1) == "roll-001"
    assert digitize.roll_dirname("boxA-", 12) == "boxA-roll-012"
    assert digitize.frame_path("/s", "boxA-", 3, 2) == \
        Path("/s") / "boxA-roll-003" / "f2.tiff"
    print("test_digitize_layout_and_paths OK")


def test_digitize_manifest_roundtrip_and_torn_line():
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        assert digitize.read_manifest(d) == []          # missing -> []
        digitize.append_manifest(d, {"roll": 1, "status": "ok"})
        digitize.append_manifest(d, {"roll": 2, "status": "failed"})
        # a torn/blank trailing line must not break resume
        with open(digitize.manifest_path(d), "a") as f:
            f.write("\n{not valid json")
        recs = digitize.read_manifest(d)
        assert [r["roll"] for r in recs] == [1, 2], recs
    print("test_digitize_manifest_roundtrip_and_torn_line OK")


def test_digitize_next_roll_and_done():
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        assert digitize.next_roll(d) == 1                 # empty
        digitize.append_manifest(d, {"roll": 1, "status": "ok"})
        digitize.append_manifest(d, {"roll": 2, "status": "failed"})
        # next is one past the HIGHEST seen (a failed roll's number is not
        # silently reused), and only 'ok' rolls count as done
        assert digitize.next_roll(d) == 3
        assert digitize.rolls_done(d) == {1}
        assert digitize.roll_is_done(d, 1) is True
        assert digitize.roll_is_done(d, 2) is False
    print("test_digitize_next_roll_and_done OK")


def test_digitize_append_after_torn_line():
    """A torn last line (an interrupted write with no trailing newline)
    must not swallow the next record: append writes a newline first, so the
    new record is readable and its roll number is seen. (Fix #1.)"""
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        digitize.append_manifest(d, {"roll": 1, "status": "ok"})
        # simulate an interrupted write: a partial JSON line, no newline
        with open(digitize.manifest_path(d), "a") as f:
            f.write('{"roll": 2, "status": "ok"')      # torn, no "}\n"
        digitize.append_manifest(d, {"roll": 3, "status": "ok"})
        recs = digitize.read_manifest(d)
        rolls = [r["roll"] for r in recs]
        assert 1 in rolls and 3 in rolls, rolls        # both valid records readable
        assert digitize.next_roll(d) == 4, digitize.next_roll(d)  # roll 3 counted
    print("test_digitize_append_after_torn_line OK")


def test_digitize_overwrite_guard():
    """A roll directory with a saved frame but no manifest entry must not be
    reused by auto-numbering, and --roll onto it without --force is refused
    without touching the file. (Fix #2.)"""
    import argparse
    from of135i import cli, digitize
    with tempfile.TemporaryDirectory() as d:
        rd = digitize.roll_dir(d, "", 1)
        rd.mkdir(parents=True)
        marker = rd / "f1.tiff"
        marker.write_bytes(b"existing")
        # auto-numbering skips roll 1 (disk-based), even with no manifest
        assert digitize.next_roll(d) == 2
        # targeting roll 1 without --force is refused, file untouched
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=False, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None)
        rc = cli._cmd_digitize(args)
        assert rc == 2, rc
        assert marker.read_bytes() == b"existing"
        assert digitize.read_manifest(d) == []          # nothing recorded
    print("test_digitize_overwrite_guard OK")


def test_digitize_records_failed_on_write_error():
    """If the scan/write flow raises (e.g. OSError writing an image) after a
    frame was saved, the roll is recorded failed with what was saved, and a
    failing manifest write does not mask the original error. (Fix #3.)"""
    import argparse
    from of135i import cli, digitize

    class _Boom(Exception):
        pass

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None)
        # _run_writing_session re-raises a generic exception; simulate that
        orig = cli._run_writing_session
        cli._run_writing_session = lambda body, stopped=None: (_ for _ in ()).throw(_Boom("disk full"))
        try:
            raised = None
            try:
                cli._cmd_digitize(args)
            except _Boom as e:
                raised = e
            assert isinstance(raised, _Boom), "original error must propagate"
            recs = digitize.read_manifest(d)
            assert len(recs) == 1 and recs[0]["status"] == "failed", recs
            assert recs[0]["stage"] == "scan"
        finally:
            cli._run_writing_session = orig
    print("test_digitize_records_failed_on_write_error OK")


def _run_busy(fn):
    """Call fn() with stderr captured; returns (result, stderr)."""
    import contextlib, io
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        res = fn()
    return res, err.getvalue()


def test_busy_lock_exits_3_without_power_cycle_advice():
    """A lock refusal (ScannerBusyError) is exit 3 with 'no power cycle
    needed', never the session-failure dump; `digitize` records nothing."""
    import argparse
    from of135i import cli, digitize, safety
    assert cli.EXIT_BUSY == 3 == safety.EXIT_BUSY

    orig_open = cli.Scanner.open
    def busy_open(*a, **k):
        raise safety.ScannerBusyError("x")
    cli.Scanner.open = staticmethod(busy_open)
    dumped = []
    orig_psf = cli._print_session_failure
    cli._print_session_failure = lambda s: dumped.append(s)
    try:
        rc, err = _run_busy(lambda: cli._run_writing_session(lambda s: 0))
    finally:
        cli.Scanner.open = orig_open
        cli._print_session_failure = orig_psf
    assert rc == 3, rc
    assert "refused: x" in err and "No power cycle is needed" in err, err
    assert "Power-cycle" not in err and not dumped, (err, dumped)

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=False, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None,
            frames="1-2", film="135", placement=None)
        orig = cli._run_writing_session
        cli._run_writing_session = lambda body, stopped=None: 3
        try:
            rc, err = _run_busy(lambda: cli._cmd_digitize(args))
        finally:
            cli._run_writing_session = orig
        assert rc == 3, rc
        assert "not started" in err and "No power cycle is needed" in err, err
        assert "Power-cycle" not in err, err
        assert digitize.read_manifest(d) == [], "a busy refusal must record nothing"
    print("test_busy_lock_exits_3_without_power_cycle_advice OK")


def test_digitize_manifest_error_does_not_mask_original():
    """If the manifest write ITSELF fails while recording a failed roll, the
    original scan error must still propagate (the manifest failure is
    swallowed with a warning, not raised over the real cause). (Fix B.)"""
    import argparse
    from of135i import cli, digitize

    class _Boom(Exception):
        pass

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None)
        orig_rws = cli._run_writing_session
        orig_app = digitize.append_manifest
        cli._run_writing_session = lambda body, stopped=None: (_ for _ in ()).throw(_Boom("disk full"))
        digitize.append_manifest = lambda out, rec: (_ for _ in ()).throw(
            OSError("manifest unwritable"))
        try:
            raised = None
            try:
                cli._cmd_digitize(args)
            except _Boom as e:
                raised = e
            except OSError as e:      # the manifest error must NOT surface here
                raised = e
            assert isinstance(raised, _Boom), (
                "the original scan error must propagate, not the manifest error")
        finally:
            cli._run_writing_session = orig_rws
            digitize.append_manifest = orig_app
    print("test_digitize_manifest_error_does_not_mask_original OK")


def test_digitize_success_tolerates_manifest_error():
    """A manifest write that fails on the SUCCESS path must not turn a good
    scan into a crash: the images are on disk, so digitize warns and returns
    the scan's rc (0) instead of raising. (Fix F.)"""
    import argparse
    from of135i import cli, digitize

    class _MockScanner:
        park_mode = "verbatim"
        warmup_budget_s = 60.0
        last_diag = {"gain_codes": None, "offset_codes": None,
                     "dark_b_substituted": False}

        def check_start_state(self): pass
        def is_magazine_present(self): return True
        def initialize(self, ir, dpi): pass
        def scan(self, frame, ir=None, dpi=None): return (b"", 0)
        def eject(self): pass

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=False, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None)
        orig_rws = cli._run_writing_session
        orig_fin = cli._finish_digitize_frame
        orig_app = digitize.append_manifest
        cli._run_writing_session = lambda body, stopped=None: body(_MockScanner())
        cli._finish_digitize_frame = (
            lambda a, raw, w, out, dual, progress=None: (out, None, None, False, None))
        digitize.append_manifest = lambda out, rec: (_ for _ in ()).throw(
            OSError("manifest unwritable"))
        try:
            rc = cli._cmd_digitize(args)     # must not raise
        finally:
            cli._run_writing_session = orig_rws
            cli._finish_digitize_frame = orig_fin
            digitize.append_manifest = orig_app
        assert rc == 0, rc
    print("test_digitize_success_tolerates_manifest_error OK")


def test_digitize_dispatch_plain_on_no_ir():
    """--no-ir + 3600 uses the PLAIN flow: initialize(ir=False) and scan()
    without ir=True (matching the scan command). Verified through
    _cmd_digitize's body with a mock scanner. (Fix #4.)"""
    import argparse
    from of135i import cli
    calls: list = []

    class _MockScanner:
        park_mode = "verbatim"
        warmup_budget_s = 60.0
        last_diag = {"gain_codes": [1, 2, 3], "offset_codes": [4, 5, 6],
                     "dark_b_substituted": False}

        def check_start_state(self): pass
        def is_magazine_present(self): return True
        def initialize(self, ir, dpi): calls.append(("init", ir, dpi))
        def scan(self, frame, ir=None, dpi=None):
            calls.append(("scan", frame, ir, dpi))
            return (b"", 0)
        def eject(self): calls.append(("eject",))

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=False, no_clean=False,
            no_diag=True, park="verbatim", warmup_budget=None)
        orig_rws = cli._run_writing_session
        orig_fin = cli._finish_digitize_frame
        cli._run_writing_session = lambda body, stopped=None: body(_MockScanner())
        cli._finish_digitize_frame = (
            lambda a, raw, w, out, dual, progress=None: (out, None, None, False, None))
        try:
            rc = cli._cmd_digitize(args)
        finally:
            cli._run_writing_session = orig_rws
            cli._finish_digitize_frame = orig_fin
        assert rc == 0, rc
        inits = [c for c in calls if c[0] == "init"]
        scans = [c for c in calls if c[0] == "scan"]
        assert inits and all(c[1] is False for c in inits), inits   # plain init
        assert scans and all(c[2] is None for c in scans), scans    # scan() no ir=True
    print("test_digitize_dispatch_plain_on_no_ir OK")


def test_digitize_preview_does_not_alter_main():
    """With --positive the main image stays the raw negative and a separate
    positive preview is written; the preview does not change the main
    pixels. (Fix #5.) Captures the arrays via _write_image."""
    import argparse
    from of135i import aperture_crop, cli, image
    # A synthetic plain-3600 overscan frame (the production contract since
    # Test 58): a bright aperture with dark plastic outside both edges, so
    # coverage verifies and the main negative is the aperture crop.
    W, lines = 8, 190 * 23
    col = np.full(lines, 800, dtype="<u2")
    col[300:4100] = 40000
    arr = np.repeat(np.repeat(col[:, None], W, axis=1)[:, :, None],
                    3, axis=2).astype("<u2")
    raw = np.ascontiguousarray(arr).tobytes()
    args = argparse.Namespace(dpi=3600, ir=False, no_clean=False, rotate=0,
                              positive=True)
    written: dict = {}
    orig = cli._write_image
    cli._write_image = lambda a, out, positive=False, dpi=None: written.__setitem__(
        out, (a.copy(), positive))
    try:
        main, irf, prev, cleaned, cov = cli._finish_digitize_frame(
            args, raw, W, "f1.tiff", dual=False)
    finally:
        cli._write_image = orig
    assert irf is None and prev is not None and cleaned is False
    assert cov is not None and cov.verified, cov.reason if cov else None
    main_arr, main_pos = written[main]
    prev_arr, prev_pos = written[prev]
    full = image.align_channels(image.assemble(raw, W), dpi=3600)
    expected = aperture_crop.crop_to_aperture(
        full, aperture_crop.measure_coverage(full, dpi=3600), dpi=3600)
    # The full overscan frame is preserved beside the main negative.
    over_arr, over_pos = written[cli._overscan_raw_path("f1.tiff")]
    assert over_pos is False and np.array_equal(over_arr, full)
    # The preview carries the vendor orientation (mirror + rot90(·,3)) applied
    # BEFORE to_positive, matching `scan --positive`; rotate=0 here so no extra
    # rotation follows. The main image is the cropped raw negative,
    # unrotated/mirrored.
    expected_prev = image.to_positive(
        np.ascontiguousarray(np.rot90(expected, 3)[:, ::-1]))
    assert main_pos is False, "main must not be written as positive"
    assert np.array_equal(main_arr, expected), (
        "main must be the aperture-cropped raw negative, unchanged")
    assert np.array_equal(prev_arr, expected_prev), "preview is the oriented positive"
    assert not np.array_equal(main_arr, prev_arr), "preview must differ from main"
    print("test_digitize_preview_does_not_alter_main OK")


def test_digitize_records_failed_load():
    """_cmd_digitize records a failed load as a failed roll (stage 'load')
    and attempts no scan. Exercised without USB by stubbing the load flow
    (the scan success path reuses _cmd_scan's tested finishers)."""
    import argparse
    from of135i import cli, digitize, loadflow
    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=None, force=False, assume_loaded=False,
            dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
            no_diag=False, park="verbatim", warmup_budget=None)
        orig = loadflow.run
        loadflow.run = lambda ask=None: 130          # simulate a load abort
        try:
            rc = cli._cmd_digitize(args)
        finally:
            loadflow.run = orig
        assert rc == 130, rc
        recs = digitize.read_manifest(d)
        assert len(recs) == 1, recs
        assert recs[0]["status"] == "failed" and recs[0]["stage"] == "load"
        assert recs[0]["roll"] == 1
        # nothing scanned: no roll dir created
        assert not (Path(d) / "roll-001").exists()
    print("test_digitize_records_failed_load OK")


def test_digitize_force_clears_stale_outputs():
    """clear_roll_outputs removes a roll's f*.tiff and f*.diag.json (visible,
    IR, preview and diag), so a --force re-scan can't leave a previous run's
    sidecars mixed in. Unrelated files are left alone; the manifest is not
    touched here. (Audit note 1.)"""
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        rd = digitize.roll_dir(d, "boxA-", 1)
        rd.mkdir(parents=True)
        for name in ("f1.tiff", "f1-ir.tiff", "f1-preview.tiff", "f1.diag.json",
                     "f2.tiff"):
            (rd / name).write_bytes(b"x")
        (rd / "notes.txt").write_bytes(b"keep me")     # unrelated, must stay
        removed = digitize.clear_roll_outputs(d, "boxA-", 1)
        assert set(removed) == {"f1.tiff", "f1-ir.tiff", "f1-preview.tiff",
                                "f1.diag.json", "f2.tiff"}, removed
        assert (rd / "notes.txt").exists()
        assert not any(rd.glob("f*.tiff")) and not any(rd.glob("f*.diag.json"))
        # a missing dir is a no-op, not an error
        assert digitize.clear_roll_outputs(d, "boxA-", 9) == []
    print("test_digitize_force_clears_stale_outputs OK")


def test_digitize_prefix_sequences_are_independent():
    """Two prefixes in one --out are independent roll sequences: next_roll,
    rolls_done and roll_is_done are all filtered on prefix, so boxA's rolls
    don't advance or 'done'-mark boxB. (Fix C.)"""
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        digitize.append_manifest(d, {"roll": 1, "status": "ok", "prefix": "boxA-"})
        digitize.append_manifest(d, {"roll": 2, "status": "ok", "prefix": "boxA-"})
        # boxB has nothing recorded: its sequence starts at 1, not 3
        assert digitize.next_roll(d, "boxB-") == 1, digitize.next_roll(d, "boxB-")
        assert digitize.next_roll(d, "boxA-") == 3
        # done-ness is per prefix
        assert digitize.rolls_done(d, "boxA-") == {1, 2}
        assert digitize.rolls_done(d, "boxB-") == set()
        assert digitize.roll_is_done(d, 1, "boxA-") is True
        assert digitize.roll_is_done(d, 1, "boxB-") is False
        # a record with no prefix field counts as prefix ""
        digitize.append_manifest(d, {"roll": 5, "status": "ok"})
        assert digitize.roll_is_done(d, 5, "") is True
        assert digitize.roll_is_done(d, 5, "boxA-") is False
    print("test_digitize_prefix_sequences_are_independent OK")


def test_digitize_frames_defaults_to_1_4_and_validates_before_hardware():
    """--frames on digitize defaults to "1-4" (verified via a spy on
    cli._parse_frames -- _run_writing_session is stubbed so the default
    can be observed without a Scanner ever being constructed) and an
    out-of-range spec exits 2 before the roll directory, the load flow
    or _run_writing_session are ever reached."""
    import argparse
    from of135i import cli

    calls = []
    orig_parse = cli._parse_frames
    orig_run = cli._run_writing_session
    cli._parse_frames = lambda spec: (calls.append(spec), orig_parse(spec))[1]
    cli._run_writing_session = lambda body, stopped=None: 0
    try:
        with tempfile.TemporaryDirectory() as d:
            args = argparse.Namespace(
                out=d, prefix="", roll=1, force=True, assume_loaded=True,
                dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
                no_diag=True, park="verbatim", warmup_budget=None, frames=None)
            cli._cmd_digitize(args)
    finally:
        cli._parse_frames = orig_parse
        cli._run_writing_session = orig_run
    assert calls == ["1-4"], calls

    with tempfile.TemporaryDirectory() as d:
        for spec in ("1-7", "0-2"):
            args = argparse.Namespace(
                out=d, prefix="", roll=1, force=True, assume_loaded=True,
                dpi=3600, positive=False, rotate=0, ir=True, no_clean=False,
                no_diag=True, park="verbatim", warmup_budget=None, frames=spec)
            rc = cli._cmd_digitize(args)
            assert rc == 2, (spec, rc)
    print("test_digitize_frames_defaults_to_1_4_and_validates_before_hardware OK")


def test_clear_roll_outputs_only_frame_files():
    """--force clears the roll's own frame outputs and NOTHING else. The
    names are matched exactly, so an operator's own file in the same
    directory survives -- an `f*.tiff` glob would delete family.tiff."""
    from of135i import digitize
    with tempfile.TemporaryDirectory() as d:
        rd = digitize.roll_dir(d, "", 1)
        rd.mkdir(parents=True)
        ours = ["f1.tiff", "f2-ir.tiff", "f3-preview.tiff", "f4.diag.json"]
        theirs = ["family.tiff", "favourite.diag.json", "f10.tiff",
                  "f1-crop.tiff", "notes.txt"]
        for name in ours + theirs:
            (rd / name).write_bytes(b"x")
        removed = digitize.clear_roll_outputs(d, "", 1)
        assert sorted(removed) == sorted(ours), removed
        left = sorted(p.name for p in rd.iterdir())
        assert left == sorted(theirs), left
    print("test_clear_roll_outputs_only_frame_files OK")


def test_digitize_records_partial_frame_progress():
    """A failure part-way through a frame must still record which frame fell,
    what had been saved and which step was running: per_frame is filled in as
    each file lands, not only once the whole frame succeeded."""
    import argparse
    from of135i import cli, digitize

    class _Boom(Exception):
        pass

    class _MockScanner:
        park_mode = "verbatim"
        warmup_budget_s = 60.0
        last_diag = {"gain_codes": None, "offset_codes": None,
                     "dark_b_substituted": False}

        def check_start_state(self): pass
        def is_magazine_present(self): return True
        def initialize(self, ir, dpi): pass
        def scan(self, frame, ir=None, dpi=None): return (b"", 0)
        def eject(self): pass

    def _fake_finish(a, raw, w, out, dual, progress=None):
        if progress is not None:      # the main image landed, the rest did not
            progress["main"] = out
        return out, None, None, False, None

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=3600, positive=False, rotate=0, ir=False, no_clean=False,
            no_diag=False, park="verbatim", warmup_budget=None)
        orig = (cli._run_writing_session, cli._finish_digitize_frame,
                cli._write_diag_sidecar)
        cli._run_writing_session = lambda body, stopped=None: body(_MockScanner())
        cli._finish_digitize_frame = _fake_finish
        cli._write_diag_sidecar = lambda a, s, out, frame, coverage=None: (
            _ for _ in ()).throw(_Boom("sidecar unwritable"))
        try:
            raised = None
            try:
                cli._cmd_digitize(args)
            except _Boom as e:
                raised = e
        finally:
            (cli._run_writing_session, cli._finish_digitize_frame,
             cli._write_diag_sidecar) = orig
        assert isinstance(raised, _Boom), "the original error must propagate"
        recs = digitize.read_manifest(d)
        assert len(recs) == 1 and recs[0]["status"] == "failed", recs
        pf = recs[0]["per_frame"]
        assert len(pf) == 1, pf                    # the frame is recorded...
        assert pf[0]["frame"] == 1
        assert pf[0]["main"].endswith("f1.tiff"), pf[0]   # ...with what was saved
        assert pf[0]["stage"] == "diag", pf[0]            # ...and where it fell
    print("test_digitize_records_partial_frame_progress OK")


# ------------------------------------------- digitize: film presence / stop


def _dual_frame_raw(kind, dpi=600, W=8):
    """Alternating IR/visible raw for one digitize frame: a lit aperture
    between dark plastic. kind "film": visible 40000 with a few saturated
    specks; "empty": visible fully saturated (open light); "hidden": film
    content hides the edge in the visible channel (flat dark) while IR
    still shows the opening."""
    lpm = dpi / 25.4
    n = int(round(40 * lpm))
    a, b = int(round(4 * lpm)), int(round(34 * lpm))
    ir_col = np.full(n, 800, dtype=np.uint16)
    ir_col[a:b] = 40000
    vis = np.repeat(ir_col[:, None], W, axis=1)
    if kind == "empty":
        vis[a:b, :] = 65000
        ir_col[a:b] = 65000
    elif kind == "film":
        vis[a + 10:a + 12, 2:4] = 65000
    elif kind == "hidden":
        vis[:, :] = 800
    ir = np.repeat(ir_col[:, None], W, axis=1)
    inter = np.empty((n * 2, W), dtype=np.uint16)
    inter[0::2] = ir
    inter[1::2] = vis
    return np.repeat(inter[:, :, None], 3, axis=2).astype("<u2").tobytes(), W


def _run_digitize(kinds, frames="1-4", stdout=None, **flags):
    """Drive _cmd_digitize with a fake scanner whose frame N returns
    kinds[N]. Returns (rc, manifest record, roll dir, scan-call list,
    captured stdout)."""
    import argparse
    import contextlib
    import io
    from of135i import cli, digitize

    scans: list = []

    class _FakeScanner:
        park_mode = "verbatim"
        warmup_budget_s = 60.0
        last_diag = {"gain_codes": [1, 2, 3], "offset_codes": [4, 5, 6],
                     "dark_b_substituted": False, "calibration": "fresh"}

        def check_start_state(self): pass
        def is_magazine_present(self): return True
        def initialize(self, ir, dpi): pass
        def scan(self, frame, ir=None, dpi=None):
            scans.append(frame)
            return _dual_frame_raw(kinds[frame]) + (None,)
        def eject(self): scans.append("eject")

    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(
            out=d, prefix="", roll=1, force=True, assume_loaded=True,
            dpi=600, positive=False, rotate=0, ir=True, no_clean=True,
            no_diag=False, park="verbatim", warmup_budget=None, frames=frames,
            **flags)
        orig = cli._run_writing_session
        cli._run_writing_session = lambda body, stopped=None: body(_FakeScanner())
        buf = stdout if stdout is not None else io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = cli._cmd_digitize(args)
        finally:
            cli._run_writing_session = orig
        rdir = digitize.roll_dir(d, "", 1)
        rec = digitize.read_manifest(d)[-1]
        files = sorted(p.name for p in rdir.iterdir())
        sidecars = {}
        for p in rdir.glob("*.diag.json"):
            import json
            sidecars[p.name] = json.loads(p.read_text())
        return rc, rec, files, scans, getattr(buf, "getvalue", lambda: "")(), sidecars


def test_digitize_wide_margin_is_flagged_not_failed():
    """The synthetic frame has 4 mm / 6 mm margins (window 40 mm, opening
    4-34 mm): far above MAX_PLAUSIBLE_MARGIN_MM, so the entry carries a
    `coverage_warning` while the frame still verifies and is written."""
    rc, rec, files, scans, out, sc = _run_digitize({1: "film"}, frames="1")
    assert rc == 0 and rec["status"] == "ok", rec
    e1 = rec["per_frame"][0]
    assert e1["coverage_verified"] is True and e1["main"], e1
    assert "margin above" in e1["coverage_warning"], e1
    print("test_digitize_wide_margin_is_flagged_not_failed OK")


def test_digitize_empty_slot_stops_strip_after_film():
    kinds = {1: "film", 2: "film", 3: "empty", 4: "film"}
    rc, rec, files, scans, out, sc = _run_digitize(kinds)
    assert rc == 0, rc
    assert rec["status"] == "ok", rec
    assert scans == [1, 2, 3, "eject"], scans       # frame 4: no hardware work
    assert rec["skipped_frames"] == [4] and rec["stop_reason"] == "empty aperture at frame 3"
    assert rec["frames"] == [1, 2, 3, 4]
    assert [e["frame"] for e in rec["per_frame"]] == [1, 2, 3]
    e1, e3 = rec["per_frame"][0], rec["per_frame"][2]
    assert e1["film_present"] is True and e1["saturated_share"] < 0.05, e1
    assert e1["coverage_source"] == "ir" and e1["main"].endswith("f1.tiff")
    assert e3["film_present"] is False and e3["saturated_share"] > 0.9, e3
    assert e3["coverage_verified"] is True and e3["coverage_reason"] == "empty aperture"
    assert e3["main"] is None and e3["ir"] is None and e3["preview"] is None
    assert "f3.tiff" not in files and "f3-ir.tiff" not in files
    assert "f3.overscan.tiff" in files and "f3-ir.overscan.tiff" in files
    assert "f1.tiff" in files and "f4.overscan.tiff" not in files
    assert sc["f3.diag.json"]["film"]["present"] is False
    assert sc["f3.diag.json"]["coverage"]["reason"] == "empty aperture"
    assert sc["f3.diag.json"]["coverage"]["verified"] is True
    assert sc["f1.diag.json"]["film"]["present"] is True
    assert sc["f1.diag.json"]["coverage"]["source"] == "ir"
    assert "EMPTY" in out
    print("test_digitize_empty_slot_stops_strip_after_film OK")


def test_digitize_empty_first_slot_does_not_stop():
    kinds = {1: "empty", 2: "film", 3: "film", 4: "film"}
    rc, rec, files, scans, out, sc = _run_digitize(kinds)
    assert rc == 0 and rec["status"] == "ok", (rc, rec)
    assert scans == [1, 2, 3, 4, "eject"], scans
    assert "skipped_frames" not in rec and "stop_reason" not in rec
    assert "f1.tiff" not in files and "f2.tiff" in files
    print("test_digitize_empty_first_slot_does_not_stop OK")


def test_digitize_no_stop_at_empty_scans_all():
    kinds = {1: "film", 2: "film", 3: "empty", 4: "film"}
    rc, rec, files, scans, out, sc = _run_digitize(kinds, no_stop_at_empty=True)
    assert rc == 0 and scans == [1, 2, 3, 4, "eject"], (rc, scans)
    assert "skipped_frames" not in rec and "f4.tiff" in files
    print("test_digitize_no_stop_at_empty_scans_all OK")


def test_digitize_ir_hidden_edge_verifies_via_ir():
    rc, rec, files, scans, out, sc = _run_digitize(
        {1: "hidden"}, frames="1")
    e = rec["per_frame"][0]
    assert e["coverage_verified"] is True and e["coverage_source"] == "ir", e
    print("test_digitize_ir_hidden_edge_verifies_via_ir OK")


def test_digitize_plain_path_records_empty_aperture():
    import argparse
    import os
    from of135i import cli
    dpi, W = 3600, 8
    lpm = dpi / 25.4
    n = int(round(34 * lpm))
    a, b = int(round(3 * lpm)), int(round(29 * lpm))
    col = np.full(n, 800, dtype=np.uint16)
    col[a:b] = 65000
    arr = np.repeat(np.repeat(col[:, None], W, axis=1)[:, :, None], 3, axis=2)
    raw = arr.astype("<u2").tobytes()
    args = argparse.Namespace(dpi=dpi, ir=False, no_clean=True, rotate=0, positive=False)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "f1.tiff")
        progress: dict = {}
        main, irf, prev, cleaned, cov = cli._finish_digitize_frame(
            args, raw, W, out, dual=False, progress=progress)
        assert cov.verified and cov.source == "visible", cov
        assert main is None and not os.path.exists(out)
        assert os.path.exists(cli._overscan_raw_path(out))
        assert progress["film_present"] is False and progress["saturated_share"] > 0.9
    print("test_digitize_plain_path_records_empty_aperture OK")


# ------------------------------------------- calibration data export


def _cal_sidecar_run(cal_data, **flags):
    import argparse
    import json
    import os
    from of135i import cli, diag

    class _Sc:
        last_diag = {"gain_codes": [1, 2, 3], "offset_codes": [4, 5, 6]}
        last_cal_data = cal_data

    args = argparse.Namespace(no_diag=False, frames="1", dpi=3600, ir=False,
                              positive=False, rotate=0, no_clean=False, **flags)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "f1.tiff")
        cli._write_diag_sidecar(args, _Sc(), out, 1)
        side = json.loads(Path(diag.sidecar_path(out)).read_text())
        npz = diag.cal_data_path(out)
        loaded = None
        if os.path.exists(npz):
            with np.load(npz) as z:
                loaded = {k: z[k] for k in z.files}
        return side, npz, loaded


def test_cal_data_written_next_to_sidecar():
    data = {"white_line": np.arange(12, dtype=np.uint16).reshape(4, 3),
            "shading_table": np.arange(10, dtype=np.uint8),
            "gain_codes": np.array([1, 2, 3], dtype=np.uint16),
            "dpi": np.int64(3600), "dual": np.bool_(False)}
    side, npz, loaded = _cal_sidecar_run(data, no_cal_data=False)
    assert npz.endswith("f1.cal.npz") and side["cal_data"] == npz, side
    assert loaded is not None and set(loaded) == set(data)
    assert loaded["white_line"].dtype == np.uint16 and loaded["shading_table"].dtype == np.uint8
    assert np.array_equal(loaded["white_line"], data["white_line"])
    assert int(loaded["dpi"]) == 3600
    print("test_cal_data_written_next_to_sidecar OK")


def test_cal_data_flag_and_missing_data_write_nothing():
    data = {"white_line": np.zeros((2, 3), dtype=np.uint16)}
    side, npz, loaded = _cal_sidecar_run(data, no_cal_data=True)
    assert loaded is None and side["cal_data"] is None, side
    side, npz, loaded = _cal_sidecar_run(None, no_cal_data=False)   # cache hit
    assert loaded is None and side["cal_data"] is None, side
    side, npz, loaded = _cal_sidecar_run(data)                      # old args object
    assert loaded is not None
    print("test_cal_data_flag_and_missing_data_write_nothing OK")


# ------------------------------------------------ resilient console output


class _PipeBreaker:
    """A fake stream that raises BrokenPipeError from write number
    `fail_at` on (1-based), recording what it accepted."""

    def __init__(self, fail_at=2):
        self.fail_at = fail_at
        self.calls = 0
        self.accepted = []
        self.flush_calls = 0

    def write(self, data):
        self.calls += 1
        if self.calls >= self.fail_at:
            raise BrokenPipeError(32, "Broken pipe")
        self.accepted.append(data)
        return len(data)

    def flush(self):
        self.flush_calls += 1
        raise BrokenPipeError(32, "Broken pipe")

    def isatty(self):
        return False


def test_resilient_stream_swallows_broken_pipe():
    from of135i import cli
    fake = _PipeBreaker(fail_at=2)
    redirects = []

    class _NoDup2(cli._ResilientStream):
        def _redirect_fd(self):
            redirects.append(True)

    st = _NoDup2(fake)
    assert st.write("one\n") == 4
    assert st.write("two\n") == 4          # raises inside; swallowed
    assert st.broken and redirects == [True]
    calls = fake.calls
    assert st.write("three\n") == 6         # dropped silently, not forwarded
    assert fake.calls == calls and fake.accepted == ["one\n"]
    st.flush()                              # no-op once broken
    assert fake.flush_calls == 0
    assert st.isatty() is False             # delegation
    # EPIPE as a plain OSError is also caught; other OSErrors are not.
    import errno

    class _Epipe:
        def write(self, d): raise OSError(errno.EPIPE, "pipe")
        def flush(self): pass
    s2 = _NoDup2(_Epipe()); s2.write("x"); assert s2.broken

    class _Eio:
        def write(self, d): raise OSError(errno.EIO, "io")
    try:
        _NoDup2(_Eio()).write("x")
    except OSError:
        pass
    else:
        raise AssertionError("a non-pipe OSError must propagate")
    # flush path
    s3 = _NoDup2(_PipeBreaker(fail_at=99)); s3.flush(); assert s3.broken
    print("test_resilient_stream_swallows_broken_pipe OK")


def test_resilient_stream_redirects_fd_to_devnull():
    import os
    from of135i import cli
    r, w = os.pipe()
    f = os.fdopen(w, "w")
    os.close(r)                              # reader gone: next write -> EPIPE
    st = cli._ResilientStream(f)
    st.write("x" * 100000)
    try:
        st.flush()
    except Exception as e:                    # pragma: no cover
        raise AssertionError(f"flush must not raise: {e!r}")
    assert st.broken
    st.write("more"); st.flush()              # silent
    try:
        f.close()                             # exit-time flush cannot fail
    except Exception as e:                    # pragma: no cover
        raise AssertionError(f"close must not raise: {e!r}")
    print("test_resilient_stream_redirects_fd_to_devnull OK")


def test_digitize_survives_broken_stdout():
    from of135i import cli
    fake = _PipeBreaker(fail_at=2)

    class _NoDup2(cli._ResilientStream):
        def _redirect_fd(self): pass

    kinds = {1: "film", 2: "film"}
    rc, rec, files, scans, out, sc = _run_digitize(
        kinds, frames="1-2", stdout=_NoDup2(fake))
    assert fake.calls >= 2, "the stream must actually have been broken"
    assert rc == 0 and rec["status"] == "ok", (rc, rec)
    for n in ("f1.tiff", "f2.tiff", "f1-ir.tiff", "f2-ir.tiff", "f1.overscan.tiff",
              "f2.overscan.tiff", "f1.diag.json", "f2.diag.json"):
        assert n in files, (n, files)
    print("test_digitize_survives_broken_stdout OK")


# ------------------------------------------------ SANE port (stage 2 tables)


def test_sane_tables_generated_and_current():
    """The generated C++ register tables must match of135i/tables*.py. They
    are the SANE backend's only source of register values, so a table change
    that is not regenerated would leave the backend writing stale values --
    silently, since nothing else reads them."""
    import subprocess
    rc = subprocess.run(
        [sys.executable, "tools/gen_sane_tables.py", "--check"],
        cwd=str(Path(__file__).resolve().parent.parent),
        capture_output=True, text=True)
    assert rc.returncode == 0, rc.stdout + rc.stderr
    print("test_sane_tables_generated_and_current OK")


def test_sane_tables_injections_land_on_value_bytes():
    """Every injection point must address the VALUE byte of the right
    register: the captured byte belongs to the reference unit, so a
    mis-indexed injection would make the backend scan with another unit's
    gain or offset -- which looks like a working scan, not like an error."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import gen_sane_tables as gen
    from of135i import tables

    by_name = {p.name: p for p in tables.PHASES}
    # (phase, injection) -> the register it must write
    expected = {
        ("cal_gain_check_a", "gain_r"): 0x5E,
        ("cal_gain_check_a", "gain_g"): 0x5E,
        ("cal_gain_check_a", "gain_b"): 0x5E,
        ("cal_shading_measure", "offset_r_hi"): 0x5D,
        ("cal_shading_measure", "offset_r_lo"): 0x5E,
        ("position", "feedl_hi"): 0x3D,
        ("position", "feedl_mid"): 0x3E,
        ("position", "feedl_lo"): 0x3F,
        ("scan", "lines_hi"): 0x26,
        ("scan", "lines_lo"): 0x27,
    }
    for (phase_name, inj), want_reg in expected.items():
        pt = gen.decode_phase(by_name[phase_name])
        idx = pt.injections[inj]
        reg, _val = pt.pairs[idx]
        assert reg == want_reg, (
            f"{phase_name}/{inj} lands on reg {reg:#04x}, expected {want_reg:#04x}")

    # Every profile must decode without the decoder's own consistency
    # checks firing (odd-length register batches, injections on a register
    # number instead of a value, a bulk write with no descriptor).
    for _key, mod, _dpi, _doc in gen.PROFILES:
        for phase in mod.PHASES:
            gen.decode_phase(phase)
    print("test_sane_tables_injections_land_on_value_bytes OK")


def test_holder_geometry_measures_a_synthetic_holder():
    """tools/holder_geometry.py reads a holder's aperture back out of a
    scan: a square-wave profile with known aperture edges must come back
    with those edges, and a single-frame window with a known
    displacement must report that displacement."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holder_geometry",
        Path(__file__).resolve().parents[1] / "tools" / "holder_geometry.py")
    hg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hg)

    # A six-aperture holder at 600 dpi: 850 lit lines, 46 dark, repeated.
    dpi, lit, dark = 600, 850, 46
    prof = np.full(400, 800.0)
    for _ in range(6):
        prof = np.concatenate([prof, np.full(lit, 39800.0),
                               np.full(dark, 800.0)])
    prof = np.concatenate([prof, np.full(300, 800.0)])
    lines_per_mm = dpi / hg.MM_PER_INCH
    _, aps = hg.apertures(prof, lines_per_mm)
    assert len(aps) == 6, len(aps)
    pitches = [((b + a) / 2) for a, b in aps]
    steps = [round(y - x, 1) for x, y in zip(pitches, pitches[1:])]
    assert all(abs(s - (lit + dark)) < 0.01 for s in steps), steps
    for a, b in aps:
        assert abs((b - a) - lit) < 1.5, (a, b)

    # One frame's window, aperture displaced 10 lines from the centre.
    win = 882
    frame = np.full(win, 800.0)
    start = (win - lit) // 2 + 10
    frame[start:start + lit] = 39800.0
    args = type("A", (), {"min_aperture_mm": hg.MIN_APERTURE_MM, "dual": False})()
    rep, _, _ = hg.report_frame(frame, dpi, args)
    assert rep["aperture_found"] is True
    assert abs(rep["centre_offset_lines"] - 10) < 1.0, rep["centre_offset_lines"]


def test_holder_geometry_ignores_edges_that_are_not_the_plastic():
    """Film in the aperture makes its own strong transitions -- a dark
    subject against a bright one -- and the first hardware run had
    several of them mid-window. A holder edge has the opaque plastic on
    one side; a picture edge has neither side anywhere near black."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holder_geometry",
        Path(__file__).resolve().parents[1] / "tools" / "holder_geometry.py")
    hg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hg)

    n, plastic, edge = 878, 1600.0, 840
    prof = np.full(n, 20000.0)
    prof[300:420] = 6000.0            # a dark subject: a real step, not plastic
    prof[299] = 13000.0
    prof[420] = 13000.0
    prof[edge:] = plastic             # the crossbar, 38 lines: 4 % of the window
    prof[edge - 1] = (20000.0 + plastic) / 2
    _, ed = hg.edges(prof)
    falls = [q for q, rising in ed if not rising]
    assert len(ed) == 1, ed
    assert abs(falls[0] - (edge - 1.5)) < 1.5, ed


def test_holder_geometry_summary_recovers_the_true_pitch():
    """The summary must tell 10752 from 10760 out of six per-frame
    reports. Built both ways: with the holder truly on each pitch while
    the driver commands 10760, the recommendation has to name the pitch
    the holder was built with, and list exactly the frames whose
    commanded FEEDL would change if the constant moved."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holder_geometry",
        Path(__file__).resolve().parents[1] / "tools" / "holder_geometry.py")
    hg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hg)

    frames = list(range(1, 7))
    commanded = [6746 + (n - 1) * 10760 for n in frames]
    for truth in (10752, 10760):
        reports = []
        for n in frames:
            abs_centre = 6746 + (n - 1) * truth
            off = abs_centre - commanded[n - 1]
            reports.append({
                "aperture_found": True,
                "centre_offset_hwdpi": off,
                "centre_offset_mm": off / 7200 * hg.MM_PER_INCH,
                "aperture_length_mm": 35.92,
            })
        out = hg.summarise(reports, frames, commanded)
        rec = out["recommendation"]
        assert rec["better_candidate"] == truth, (truth, rec)
        assert rec["verdict"] == "candidate", (truth, rec)
        assert abs(out["free_pitch_fit"]["pitch_hwdpi"] - truth) < 1.0, out
        expect = [2, 3, 4, 5, 6] if truth != 10760 else []
        assert rec["frames_whose_feedl_changes"] == expect, rec
        # The model that is wrong must be visibly worse, not marginally.
        wrong = str(10760 if truth == 10752 else 10752)
        assert out["fixed_pitch_models"][wrong]["max_abs_residual_mm"] > 0.05

    # A holder on neither candidate must not be reported as one of them.
    off_grid = 10735
    reports = []
    for n in frames:
        off = (6746 + (n - 1) * off_grid) - commanded[n - 1]
        reports.append({"aperture_found": True, "centre_offset_hwdpi": off,
                        "centre_offset_mm": off / 7200 * hg.MM_PER_INCH,
                        "aperture_length_mm": 35.92})
    rec = hg.summarise(reports, frames, commanded)["recommendation"]
    assert rec["verdict"] == "neither-candidate", rec
    assert abs(rec["measured_pitch"] - off_grid) < 1.0, rec


def test_holder_geometry_edges_survive_uneven_illumination():
    """The edge finder must not be fooled by a lit level that falls
    across the window. On the first empty-holder run frame 6's lit
    plateau dropped by a third from one end to the other, and a global
    threshold put its trailing edge 21 lines early. The threshold has to
    come from the levels either side of the transition itself."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holder_geometry",
        Path(__file__).resolve().parents[1] / "tools" / "holder_geometry.py")
    hg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hg)

    n, edge = 878, 840
    prof = np.linspace(15000.0, 7000.0, n)      # lit, falling by half
    prof[edge:] = 1600.0                        # the plastic
    prof[edge - 1] = (prof[edge - 2] + 1600.0) / 2   # a one-line ramp
    _, ed = hg.edges(prof)
    falls = [q for q, rising in ed if not rising]
    assert len(falls) == 1, ed
    assert abs(falls[0] - (edge - 1.5)) < 1.5, falls


def test_loadflow_skipped_reinsert_gets_a_human_message():
    """An operator who ignores the reinsert step gets a calm explanation
    and a short technical line -- not the raw session dump that reads
    like a crash. The exit code and the failed session are unchanged."""
    import contextlib, io as _io
    from of135i import loadflow, safety

    class _FakeIo:
        def drain_events(self): return []
        def read_reg(self, reg): return 0x1F

    class _FakeScanner:
        io = _FakeIo()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def is_magazine_present(self): return True
        def initialize(self, prep=True): pass
        def jog_magazine(self): pass
        def load_magazine(self):
            raise safety.LoadIncompleteError(
                "load feed completion mismatch: status 0xfc55, want class 0xf455. "
                "The session stops here.",
                status_word=0xFC55, expected=0xF455)

    orig = loadflow.Scanner
    err = _io.StringIO()
    try:
        loadflow.Scanner = type("S", (), {"open": staticmethod(lambda: _FakeScanner())})
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(_io.StringIO()):
            rc = loadflow.run(ask=lambda prompt: "")
    finally:
        loadflow.Scanner = orig
    text = err.getvalue()
    assert rc == 1, rc
    assert "did not engage" in text, text
    assert "reinserted to the mechanical stop" in text, text
    assert "technical cause: LoadIncompleteError" in text, text
    assert "hardware state" not in text, "the crash-style dump must not appear"
    print("test_loadflow_skipped_reinsert_gets_a_human_message OK")


def test_loadflow_next_strip_skips_jog_and_reinsert():
    """--next-strip on a warm scanner loads directly: initialize(prep=False)
    then load_magazine(), in that order -- jog_magazine() and the reinsert
    prompt (``ask``) are never called (docs/protocol-notes.md Pass 14
    addendum 4: the vendor's own between-strip load skips the jog too)."""
    import contextlib, io as _io
    from of135i import loadflow, safety

    class _FakeSession:
        state = safety.SessionState.ARMED

    class _FakeIo:
        def drain_events(self): return []
        def read_reg(self, reg): return 0x1F

    class _FakeScanner:
        io = _FakeIo()
        session = _FakeSession()

        def __init__(self): self.calls = []
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def is_magazine_present(self): return True
        def check_start_state(self): self.calls.append("check_start_state")
        def initialize(self, prep=True): self.calls.append(("initialize", prep))
        def jog_magazine(self): self.calls.append("jog_magazine")
        def load_magazine(self): self.calls.append("load_magazine")

    def _forbid_ask(prompt):
        raise AssertionError("ask must not be called in --next-strip mode")

    orig = loadflow.Scanner
    scanner = _FakeScanner()
    try:
        loadflow.Scanner = type("S", (), {"open": staticmethod(lambda: scanner)})
        with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(_io.StringIO()):
            rc = loadflow.run(ask=_forbid_ask, next_strip=True)
    finally:
        loadflow.Scanner = orig
    assert rc == 0, rc
    assert scanner.calls == ["check_start_state", ("initialize", False), "load_magazine"], scanner.calls
    print("test_loadflow_next_strip_skips_jog_and_reinsert OK")


def test_loadflow_next_strip_refuses_when_cold():
    """--next-strip refuses before any write when the scanner reads COLD
    (a power cycle happened): exit 1, a message naming the full `of135i
    load`, and initialize()/load_magazine()/jog_magazine() are never
    called."""
    import contextlib, io as _io
    from of135i import loadflow, safety

    class _FakeSession:
        state = safety.SessionState.COLD

    class _FakeIo:
        def drain_events(self): return []
        def read_reg(self, reg): return 0x1F

    class _FakeScanner:
        io = _FakeIo()
        session = _FakeSession()

        def __init__(self): self.calls = []
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def is_magazine_present(self): return True
        def check_start_state(self): self.calls.append("check_start_state")
        def initialize(self, prep=True): self.calls.append(("initialize", prep))
        def jog_magazine(self): self.calls.append("jog_magazine")
        def load_magazine(self): self.calls.append("load_magazine")

    def _forbid_ask(prompt):
        raise AssertionError("ask must not be called when refused for cold")

    orig = loadflow.Scanner
    scanner = _FakeScanner()
    err = _io.StringIO()
    try:
        loadflow.Scanner = type("S", (), {"open": staticmethod(lambda: scanner)})
        with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(err):
            rc = loadflow.run(ask=_forbid_ask, next_strip=True)
    finally:
        loadflow.Scanner = orig
    text = err.getvalue()
    assert rc == 1, rc
    assert scanner.calls == ["check_start_state"], scanner.calls
    assert "cold" in text.lower() and "power cycle" in text.lower(), text
    assert "of135i load" in text, text
    print("test_loadflow_next_strip_refuses_when_cold OK")


def test_loadflow_next_strip_feed_not_engaged_names_full_load():
    """A feed that fails to engage in --next-strip mode gets a message
    that names the FULL `of135i load` (jog + reinsert prompt) as the
    recovery -- not the plain flow's reinsert-focused message, since
    --next-strip never asked for a reinsert in the first place."""
    import contextlib, io as _io
    from of135i import loadflow, safety

    class _FakeSession:
        state = safety.SessionState.ARMED

    class _FakeIo:
        def drain_events(self): return []
        def read_reg(self, reg): return 0x1F

    class _FakeScanner:
        io = _FakeIo()
        session = _FakeSession()

        def __init__(self): self.calls = []
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def is_magazine_present(self): return True
        def check_start_state(self): self.calls.append("check_start_state")
        def initialize(self, prep=True): self.calls.append(("initialize", prep))
        def jog_magazine(self): self.calls.append("jog_magazine")
        def load_magazine(self):
            self.calls.append("load_magazine")
            raise safety.LoadIncompleteError(
                "magazine load did NOT complete: status word 0xfc55, want class "
                "0xf455. The session stops here.",
                status_word=0xFC55, expected=0xF455)

    def _forbid_ask(prompt):
        raise AssertionError("ask must not be called in --next-strip mode")

    orig = loadflow.Scanner
    scanner = _FakeScanner()
    err = _io.StringIO()
    try:
        loadflow.Scanner = type("S", (), {"open": staticmethod(lambda: scanner)})
        with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(err):
            rc = loadflow.run(ask=_forbid_ask, next_strip=True)
    finally:
        loadflow.Scanner = orig
    text = err.getvalue()
    assert rc == 1, rc
    assert scanner.calls == ["check_start_state", ("initialize", False), "load_magazine"], scanner.calls
    assert "did not engage" in text, text
    assert "of135i load" in text and "reinsert prompt" in text, text
    assert "technical cause: LoadIncompleteError" in text, text
    print("test_loadflow_next_strip_feed_not_engaged_names_full_load OK")


def test_cli_load_next_strip_excludes_release_and_double_jog():
    """`of135i load --next-strip` combined with `--release` or
    `--double-jog` is refused at the CLI (exit 2) before loadflow.run is
    ever called -- mirrors the existing --release/--double-jog check."""
    import contextlib, io as _io
    from of135i import cli, loadflow

    called = []

    def _stub_run(**kw):
        called.append(kw)
        return 0

    orig = loadflow.run
    err1 = _io.StringIO()
    err2 = _io.StringIO()
    try:
        loadflow.run = _stub_run
        with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(err1):
            rc1 = cli.main(["load", "--next-strip", "--release"])
        with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(err2):
            rc2 = cli.main(["load", "--next-strip", "--double-jog"])
    finally:
        loadflow.run = orig
    assert rc1 == 2 and rc2 == 2, (rc1, rc2)
    assert called == [], called
    assert "--next-strip" in err1.getvalue(), err1.getvalue()
    assert "--next-strip" in err2.getvalue(), err2.getvalue()
    print("test_cli_load_next_strip_excludes_release_and_double_jog OK")


def main() -> int:
    tests = [
        test_assemble_shape_and_endianness,
        test_assemble_trims_partial_trailing_line,
        test_assemble_single_pixel,
        test_tiff_roundtrip_via_pillow,
        test_tiff_icc_profile_via_pillow,
        test_tiff_resolution_tags,
        test_tiff_anisotropic_resolution,
        test_axis_dpi_rotation_parity,
        test_digitize_dual_metadata_axes_follow_each_flow,
        test_digitize_cleaning_receives_dpi_and_honors_no_clean,
        test_pnm_roundtrip_via_pillow,
        test_digitize_layout_and_paths,
        test_digitize_manifest_roundtrip_and_torn_line,
        test_digitize_next_roll_and_done,
        test_digitize_records_failed_load,
        test_digitize_append_after_torn_line,
        test_digitize_overwrite_guard,
        test_digitize_records_failed_on_write_error,
        test_digitize_manifest_error_does_not_mask_original,
        test_digitize_success_tolerates_manifest_error,
        test_digitize_dispatch_plain_on_no_ir,
        test_digitize_preview_does_not_alter_main,
        test_digitize_force_clears_stale_outputs,
        test_digitize_prefix_sequences_are_independent,
        test_digitize_frames_defaults_to_1_4_and_validates_before_hardware,
        test_clear_roll_outputs_only_frame_files,
        test_digitize_records_partial_frame_progress,
        test_loadflow_skipped_reinsert_gets_a_human_message,
        test_loadflow_next_strip_skips_jog_and_reinsert,
        test_loadflow_next_strip_refuses_when_cold,
        test_loadflow_next_strip_feed_not_engaged_names_full_load,
        test_cli_load_next_strip_excludes_release_and_double_jog,
        test_digitize_empty_slot_stops_strip_after_film,
        test_digitize_empty_first_slot_does_not_stop,
        test_digitize_no_stop_at_empty_scans_all,
        test_digitize_ir_hidden_edge_verifies_via_ir,
        test_digitize_plain_path_records_empty_aperture,
        test_digitize_wide_margin_is_flagged_not_failed,
        test_cal_data_written_next_to_sidecar,
        test_cal_data_flag_and_missing_data_write_nothing,
        test_resilient_stream_swallows_broken_pipe,
        test_resilient_stream_redirects_fd_to_devnull,
        test_digitize_survives_broken_stdout,
        test_busy_lock_exits_3_without_power_cycle_advice,
        test_sane_tables_generated_and_current,
        test_sane_tables_injections_land_on_value_bytes,
        test_holder_geometry_measures_a_synthetic_holder,
        test_holder_geometry_summary_recovers_the_true_pitch,
        test_holder_geometry_edges_survive_uneven_illumination,
        test_holder_geometry_ignores_edges_that_are_not_the_plastic,
    ]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
