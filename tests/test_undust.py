#!/usr/bin/env python3
"""Offline tests for reversible dust removal (of135i.undust and the CLI
writers that record what image.remove_dust changed).

Plain asserts, no pytest dependency. Run with:
    .venv/bin/python tests/test_undust.py

Opt-in check on real data: set OF135I_UNDUST_REAL to the path of a
`--no-clean` dual scan's `<stem>.overscan.tiff` (3600 dpi, not rotated,
`<stem>-ir.overscan.tiff` beside it).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import tifffile

from of135i import cli, digitize, holder, image, recrop, undust
from tests import test_sweep as ts
from tests.test_slide_crop import PLASTIC, _slide_ir

W = 96
ROTATIONS = (0, 90, 180, 270)


# ------------------------------------------------------------ synthetic data


def _specks(ir, vis, lines, dpi):
    """Dark specks in both channels, centred on each line of `lines`."""
    h = max(2, round(4 * dpi / 3600))
    for n, r in enumerate(lines):
        c = 20 + 17 * n % (W - 30)
        ir[r:r + h, c:c + 4] = 3000
        vis[r:r + h, c:c + 4] = 500


def _wire(ir, vis, dpi):
    """The raw buffer of an (ir, vis) line pair, each (lines, W) on the
    aligned grid: padded by the colour shift and staggered like the sensor."""
    sh = image.align_shift(dpi)
    buf = np.empty((2 * (ir.shape[0] + 2 * sh), ir.shape[1], 3), dtype=np.uint16)
    for first, plane in ((0, ir), (1, vis)):
        p = np.pad(plane, ((sh, sh), (0, 0)), mode="edge")
        buf[first::2, :, 0] = np.roll(p, sh, axis=0)
        buf[first::2, :, 1] = p
        buf[first::2, :, 2] = np.roll(p, -sh, axis=0)
    return buf.astype("<u2").tobytes()


def _strip_raw(dpi, *, aperture=(4, 34), specks=True, level=40000, seed=1):
    """One strip frame: 40 mm window, lit aperture between `aperture` mm."""
    lpm = dpi / 25.4
    n = round(40 * lpm)
    a, b = round(aperture[0] * lpm), round(aperture[1] * lpm)
    rng = np.random.default_rng(seed)
    ir = np.full((n, W), 800, dtype=np.uint16)
    ir[a:b] = 40000
    vis = np.full((n, W), 800, dtype=np.uint16)
    vis[a:b] = level
    if level < 60000:
        vis[a:b] += rng.integers(0, 900, size=(b - a, W), dtype=np.uint16)
    if specks:
        _specks(ir, vis, [round(x * lpm) for x in (9, 15, 22, 29)], dpi)
    return _wire(ir, vis, dpi), W


def _slide_raw(dpi):
    ir = _slide_ir(dpi, width=W)[0].copy()
    lit = ir[:, 0] > 20000
    vis = np.full(ir.shape, 700, dtype=np.uint16)
    rng = np.random.default_rng(2)
    vis[lit] = 30000 + rng.integers(0, 900, size=(int(lit.sum()), W), dtype=np.uint16)
    film = np.flatnonzero(ir[:, 0] == ir[len(ir) // 2, 0])
    _specks(ir, vis, [film[len(film) // 3], film[len(film) // 2]], dpi)
    assert PLASTIC < 20000
    return _wire(ir, vis, dpi), W


# ------------------------------------------------------------------ helpers


@contextlib.contextmanager
def _quiet():
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        yield out, err


@contextlib.contextmanager
def _patched(obj, name, value):
    saved = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, saved)


def _boom(*a, **k):
    raise OSError(28, "No space left on device")


def _scan(d, raw, width, dpi, *, rotate=0, no_clean=False, slide=False,
          slide_positive=False, positive=False, write_ir=True, name="f1.tiff"):
    out = str(Path(d) / name)
    args = SimpleNamespace(dpi=dpi, rotate=rotate, positive=positive, ir=write_ir,
                           slide_positive=slide_positive, no_clean=no_clean,
                           output=out, frames=None, film="135",
                           holder="slide" if slide else "strip")
    progress: dict = {}
    with _quiet():
        cov = cli._finish_dual_scan(args, raw, width, out, write_ir=write_ir,
                                    slide=slide, progress=progress)
    return cov, progress


def _dig(d, raw, width, dpi, *, rotate=0, no_clean=False, positive=False):
    args = SimpleNamespace(dpi=dpi, rotate=rotate, positive=positive, ir=True,
                           no_clean=no_clean)
    progress: dict = {}
    with _quiet():
        res = cli._finish_digitize_frame(args, raw, width, str(Path(d) / "f1.tiff"),
                                         True, progress=progress)
    return res[4], progress


def _files(d):
    return sorted(p.name for p in Path(d).iterdir())


def _snapshot(d):
    return {p.name: p.read_bytes() for p in Path(d).iterdir() if p.is_file()}


def _images(d):
    return {n: b for n, b in _snapshot(d).items()
            if not n.endswith((".npz", ".json", ".jsonl"))}


def _assert_restored(d, clean_dir, stem="f1", ext=".tiff", product=True):
    """Restore in `d` equals the --no-clean files of `clean_dir`, byte for
    byte, and no existing file was altered."""
    before = _snapshot(d)
    res = undust.restore(Path(d) / f"{stem}{ext}")
    pairs = [(res.overscan, f"{stem}.overscan{ext}")]
    if product:
        assert res.product is not None and res.note is None, res
        pairs.append((res.product, f"{stem}{ext}"))
    else:
        assert res.product is None, res
    for got, name in pairs:
        assert Path(got).read_bytes() == (Path(clean_dir) / name).read_bytes(), (got, name)
    after = _snapshot(d)
    assert {n: after[n] for n in before} == before
    assert len(after) == len(before) + len(pairs), sorted(after)


def _record(d, stem="f1"):
    with np.load(Path(d) / f"{stem}.undust.npz", allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def _refused(path, **kw):
    """restore() refuses and writes nothing."""
    d = Path(path).parent
    before = _snapshot(d)
    try:
        undust.restore(path, **kw)
    except undust.UndustError as e:
        assert _snapshot(d) == before, "a refused restore wrote something"
        return str(e)
    raise AssertionError(f"{path} must be refused")


# -------------------------------------------------------------------- tests


def test_images_are_byte_identical_with_and_without_the_record():
    raw, width = _strip_raw(600)
    for run in (_scan, _dig):
        for rotate in ROTATIONS:
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                run(a, raw, width, 600, rotate=rotate)
                with _patched(undust, "make_record", _boom):
                    _, progress = run(b, raw, width, 600, rotate=rotate)
                assert progress["dust"]["undo_file"] is None, progress
                assert _images(a) == _images(b) and len(_images(a)) == 4
                assert "f1.undust.npz" in _files(a)
                assert not [n for n in _files(b) if "undust" in n]


def test_restore_equals_no_clean_scan_and_digitize():
    for dpi, rotations in ((600, ROTATIONS), (2400, (0, 90)), (7200, (0,))):
        raw, width = _strip_raw(dpi)
        for run in (_scan, _dig):
            for rotate in rotations:
                with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                    cov, progress = run(a, raw, width, dpi, rotate=rotate)
                    run(b, raw, width, dpi, rotate=rotate, no_clean=True)
                    assert cov.verified and cov.source == "ir", cov
                    assert progress["dust"]["changed_pixels"] > 0, progress
                    assert 0 < progress["dust"]["changed_fraction"] < 1
                    assert _images(a) != _images(b), "cleaning changed nothing"
                    _assert_restored(a, b)


def test_restore_slide_and_slide_positive():
    raw, width = _slide_raw(600)
    for turned in (False, True):
        for rotate in (0, 90):
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                kw = dict(rotate=rotate, slide=True, slide_positive=turned)
                cov, progress = _scan(a, raw, width, 600, **kw)
                _scan(b, raw, width, 600, no_clean=True, **kw)
                assert cov.verified, cov
                assert progress["dust"]["changed_pixels"] > 0
                assert bool(_record(a)["turned"]) is turned
                _assert_restored(a, b)
    # turned AND anisotropic: the 2400 dpi resolution tags follow the turn
    raw, width = _slide_raw(2400)
    for rotate in (0, 90):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            kw = dict(rotate=rotate, slide=True, slide_positive=True)
            cov, progress = _scan(a, raw, width, 2400, **kw)
            _scan(b, raw, width, 2400, no_clean=True, **kw)
            assert cov.verified and progress["dust"]["changed_pixels"] > 0, cov
            _assert_restored(a, b)


def test_restore_110_frame_file():
    """digitize --film 110 frames go through the same writer: the frame file
    p<k>-f<N> is restored; the photograph hook gets the cleaned arrays."""
    raw, width = _strip_raw(600)
    seen = []
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        for d, no_clean in ((a, False), (b, True)):
            args = SimpleNamespace(dpi=600, rotate=0, positive=False, ir=True,
                                   no_clean=no_clean)
            with _quiet():
                cli._finish_digitize_frame(args, raw, width, str(Path(d) / "p1-f1.tiff"),
                                           True, progress={},
                                           film110=lambda v, i: seen.append(v.copy()))
        assert len(seen) == 2 and not np.array_equal(*seen)
        _assert_restored(a, b, stem="p1-f1")


def test_restore_digitize_with_a_positive_preview():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        _dig(a, raw, width, 600, positive=True)
        _dig(b, raw, width, 600, positive=True, no_clean=True)
        assert not _record(a)["positive"]
        _assert_restored(a, b)


def test_restore_ppm_output():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        _scan(a, raw, width, 600, rotate=90, name="f1.ppm")
        _scan(b, raw, width, 600, rotate=90, name="f1.ppm", no_clean=True)
        _assert_restored(a, b, ext=".ppm")


def test_scan_positive_record_is_refused():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        cov, progress = _scan(a, raw, width, 600, positive=True)
        _scan(b, raw, width, 600, no_clean=True)
        rec = _record(a)
        assert rec["positive"] and rec["turned"]
        # The original negative values are all there.
        full = tifffile.imread(str(Path(b) / "f1.overscan.tiff"))
        mask = np.unpackbits(rec["mask_bits"], count=full.shape[0] * full.shape[1])
        assert len(rec["original"]) > 0
        assert np.array_equal(full[mask.reshape(full.shape[:2]).view(bool)],
                              rec["original"])
        assert "--positive" in _refused(Path(a) / "f1.tiff")


def test_unverified_and_empty_frames_get_a_record():
    runs = (("unverified", dict(aperture=(0, 34))),
            ("empty", dict(level=65535)))
    for label, raw_kw in runs:
        raw, width = _strip_raw(600, **raw_kw)
        for run in (_scan, _dig):
            if label == "empty" and run is _scan:
                continue        # `scan` does not check for film
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                cov, progress = run(a, raw, width, 600)
                run(b, raw, width, 600, no_clean=True)
                assert cov.verified is (label == "empty"), (label, cov)
                assert not (Path(a) / "f1.tiff").exists(), label
                assert progress["dust"]["undo_file"], (label, progress)
                _assert_restored(a, b, product=False)


def test_nothing_changed_gives_an_empty_record():
    raw, width = _strip_raw(600, specks=False)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        _, progress = _scan(a, raw, width, 600)
        _scan(b, raw, width, 600, no_clean=True)
        assert progress["dust"]["changed_pixels"] == 0, progress
        assert _record(a)["original"].shape == (0, 3)
        _assert_restored(a, b)


def test_no_record_without_cleaning():
    raw, width = _strip_raw(600)
    for run, kw in ((_scan, dict(no_clean=True)), (_dig, dict(no_clean=True)),
                    (_scan, dict(write_ir=False))):
        with tempfile.TemporaryDirectory() as d:
            _, progress = run(d, raw, width, 600, **kw)
            assert "dust" not in progress
            assert not [n for n in _files(d) if "undust" in n], _files(d)
    with tempfile.TemporaryDirectory() as d:       # the plain 3600 path
        args = SimpleNamespace(dpi=3600, rotate=0, positive=False, ir=False,
                               no_clean=False, overscan=None)
        with _quiet():
            cli._finish_plain_scan(args, bytes(64 * 8 * 6), 8, str(Path(d) / "p.tiff"))
        assert _files(d) == ["p.tiff"]


def test_stale_wrong_and_altered_are_refused():
    raw, width = _strip_raw(600)
    other, _ = _strip_raw(600, seed=7)
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as e:
        _scan(d, raw, width, 600)
        _scan(e, other, width, 600)
        rec = Path(d) / "f1.undust.npz"
        mine = rec.read_bytes()
        rec.write_bytes((Path(e) / "f1.undust.npz").read_bytes())    # another scan's
        assert "uncleaned frame" in _refused(Path(d) / "f1.tiff")
        rec.write_bytes(b"not a record")
        assert "readable" in _refused(Path(d) / "f1.tiff")
        rec.unlink()
        assert "does not exist" in _refused(Path(d) / "f1.tiff")
        rec.write_bytes(mine)
        over = Path(d) / "f1.overscan.tiff"
        arr = tifffile.imread(str(over))
        arr[0, 0, 0] += 1
        image.write_tiff16(arr, over)
        assert "uncleaned frame" in _refused(Path(d) / "f1.tiff")
        image.write_tiff16(arr[1:], over)
        assert "size" in _refused(Path(d) / "f1.tiff")
        over.unlink()
        assert "no overscan frame" in _refused(Path(d) / "f1.tiff")


def test_existing_outputs_need_overwrite():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as d:
        _scan(d, raw, width, 600)
        undust.restore(Path(d) / "f1.tiff")
        assert "already exists" in _refused(Path(d) / "f1.tiff")
        (Path(d) / "f1-uncleaned.overscan.tiff").unlink()
        assert "already exists" in _refused(Path(d) / "f1.tiff")   # the product
        undust.restore(Path(d) / "f1.tiff", overwrite=True)


def test_command_names_exit_codes_and_edited_product():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        _scan(a, raw, width, 600)
        _scan(b, raw, width, 600, no_clean=True)
        want = (Path(b) / "f1.tiff").read_bytes()
        for name in ("f1.tiff", "f1.overscan.tiff", "f1-ir.tiff",
                     "f1-ir.overscan.tiff", "f1.undust.npz", "f1"):
            with _quiet():
                rc = cli.main(["undust", str(Path(a) / name), "--overwrite"])
            assert rc == 0, name
            assert (Path(a) / "f1-uncleaned.tiff").read_bytes() == want
        for p in Path(a).glob("f1-uncleaned*"):
            p.unlink()
        with _quiet():      # several names of one frame: restored once
            rc = cli.main(["undust", *(str(p) for p in Path(a).glob("*.overscan.tiff"))])
        assert rc == 0
        for p in Path(a).glob("f1-uncleaned*"):
            p.unlink()
        arr = tifffile.imread(str(Path(a) / "f1.tiff"))
        image.write_tiff16(arr // 2, Path(a) / "f1.tiff")           # edited
        with _quiet() as (_, err):
            rc = cli.main(["undust", str(Path(a) / "f1.tiff")])
        assert rc == 2 and "not a crop" in err.getvalue(), err.getvalue()
        assert (Path(a) / "f1-uncleaned.overscan.tiff").exists()
        assert not (Path(a) / "f1-uncleaned.tiff").exists()
        with _quiet() as (_, err):
            rc = cli.main(["undust", str(Path(a) / "f9.tiff")])
        assert rc == 2 and "does not exist" in err.getvalue()


def test_restore_after_recrop():
    raw, width = _strip_raw(600)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        for d, no_clean in ((a, False), (b, True)):
            _scan(d, raw, width, 600, rotate=90, no_clean=no_clean)
            for n in ("f1.tiff", "f1-ir.tiff"):
                (Path(d) / n).unlink()
            res = recrop.recrop(Path(d) / "f1", dpi=600, rotate=90)
            assert res.written, res
        _assert_restored(a, b)


def _specked_sweep():
    """test_sweep's 1-4 sweep with an IR speck in every aperture."""
    raw, g, t = ts._synthetic_sweep()
    buf = np.frombuffer(raw, dtype="<u2").reshape(-1, ts.W_TEST, 3).copy()
    for k, (a, b) in g.predicted_edges.items():
        r = int(round((a + b) / 2))
        buf[2 * r:2 * (r + 2):2, 30:33] = 3000      # IR lines
        buf[2 * r + 1:2 * (r + 2):2, 30:33] = 500   # visible lines
    return buf.tobytes(), g, t


def _sweep(d, raw, g, t, **over):
    return ts._run(ts._args(d, **over), ts._SweepFakeScanner(raw, g, t, []))


def test_sweep_and_from_sweep():
    raw, g, t = _specked_sweep()
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        rc, out, err = _sweep(a, raw, g, t, no_clean=False)
        assert rc == 0, (rc, err)
        rc, out, err = _sweep(b, raw, g, t, no_clean=True)
        assert rc == 0, (rc, err)
        ra, rb = digitize.roll_dir(a, "", 1), digitize.roll_dir(b, "", 1)
        assert not (ra / "sweep.raw").exists()          # every frame recorded
        for e in digitize.read_manifest(a)[-1]["per_frame"]:
            k = e["frame"]
            assert e["dust"]["changed_pixels"] > 0, e
            assert e["dust"]["undo_file"] == str(ra / f"f{k}.undust.npz")
            side = json.loads((ra / f"f{k}.diag.json").read_text())
            assert side["dust"] == e["dust"], side.get("dust")
            _assert_restored(ra, rb, stem=f"f{k}")
        assert all("dust" not in e for e in digitize.read_manifest(b)[-1]["per_frame"])

    with tempfile.TemporaryDirectory() as d:
        rc, _, err = _sweep(d, raw, g, t, no_clean=False, keep_sweep=True)
        assert rc == 0, err
        rdir = digitize.roll_dir(d, "", 1)
        records = {k: _record(rdir, f"f{k}") for k in range(1, 5)}
        rc, err = ts._forbid_hardware(ts._args(d, from_sweep=True, no_clean=False))
        assert rc == 0, err
        for k, rec in records.items():
            again = _record(rdir, f"f{k}")
            assert str(again["uncleaned_sha256"]) == str(rec["uncleaned_sha256"])


def test_a_record_that_cannot_be_made_or_written_keeps_sweep_raw():
    raw, g, t = _specked_sweep()
    for obj, name in ((np, "savez_compressed"), (undust, "make_record"),
                      (os, "replace")):
        with tempfile.TemporaryDirectory() as d:
            real = getattr(obj, name)

            def fail(*a, _real=real, _name=name, **k):
                # only the undo record: cal.npz is written through numpy too
                if _name == "savez_compressed" and isinstance(a[0], str):
                    return _real(*a, **k)
                _boom()

            with _patched(obj, name, fail):
                rc, out, err = _sweep(d, raw, g, t, no_clean=False)
            assert rc == 0, (name, rc, err)
            rdir = digitize.roll_dir(d, "", 1)
            assert (rdir / "sweep.raw").read_bytes() == raw and "sweep.raw kept" in err
            assert not [n for n in _files(rdir) if "undust" in n], _files(rdir)
            rec = digitize.read_manifest(d)[-1]
            assert rec["status"] == "ok" and rec["sweep"]["raw_kept"] is True, rec
            for e in rec["per_frame"]:
                assert e["dust"]["undo_file"] is None and e["main"], e


def test_failed_record_write_leaves_images_and_no_partial_file():
    raw, width = _strip_raw(600)

    def half(fh, **k):
        fh.write(b"PK partial")
        _boom()

    for run in (_scan, _dig):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            run(a, raw, width, 600)
            # an older record must not survive beside the new frame
            (Path(b) / "f1.undust.npz").write_bytes(b"old")
            with _patched(np, "savez_compressed", half):
                cov, progress = run(b, raw, width, 600)
            assert cov.verified and progress["dust"]["undo_file"] is None
            assert progress["dust"]["changed_pixels"] > 0
            assert _images(a) == _images(b)
            assert _files(b) == sorted(_images(a)), _files(b)

        # an image that cannot be written fails as before, with no record
        with tempfile.TemporaryDirectory() as d:
            with _patched(cli, "_write_image", _boom):
                try:
                    run(d, raw, width, 600)
                except OSError:
                    pass
                else:
                    raise AssertionError("the image write error must propagate")
            assert not [n for n in _files(d) if "undust" in n], _files(d)


class _FrameScanner:
    """Stands in for the device in `scan` and per-frame `digitize`."""

    park_mode = "verbatim"
    warmup_budget_s = 60.0
    position_offset_mm = 0.0
    last_cal_data = None

    def __init__(self):
        self.last_diag = {"gain_codes": [1, 2, 3], "offset_codes": [4, 5, 6],
                          "dark_b_substituted": False}

    def check_start_state(self): pass
    def is_magazine_present(self): return True
    def initialize(self, ir, dpi): pass
    def eject(self): pass

    def scan(self, frame, **k):
        raw, width = _strip_raw(600, seed=frame)
        return raw, width, {}


def test_scan_and_digitize_commands():
    with tempfile.TemporaryDirectory() as d:
        with _patched(cli, "_run_writing_session", lambda body, stopped=None: body(_FrameScanner())):
            for fail, out in ((False, "a.tiff"), (True, "b.tiff")):
                with _patched(np, "savez_compressed",
                              _boom if fail else np.savez_compressed), _quiet() as (_, err):
                    rc = cli.main(["scan", "--frame", "1", "--dpi", "600", "--ir",
                                   "-o", str(Path(d) / out)])
                assert rc == 0, (rc, err.getvalue())
                stem = Path(d) / out
                side = json.loads(stem.with_suffix(".diag.json").read_text())
                assert stem.exists() and side["dust"]["changed_pixels"] > 0
                assert stem.with_suffix(".undust.npz").exists() is not fail
                assert (side["dust"]["undo_file"] is None) is fail

            args = ts._args(d, sweep=False, dpi=600, no_clean=False, frames="1-2",
                            positive=False)
            with _quiet() as (_, err):
                rc = cli._cmd_digitize(args)
            assert rc == 0, (rc, err.getvalue())
        rdir = digitize.roll_dir(d, "", 1)
        for e in digitize.read_manifest(d)[-1]["per_frame"]:
            side = json.loads((rdir / f"f{e['frame']}.diag.json").read_text())
            assert e["dust"] == side["dust"] and Path(e["dust"]["undo_file"]).exists()
        (rdir / "f1-uncleaned.tiff").write_bytes(b"x")
        (rdir / "family.undust.npz").write_bytes(b"x")
        removed = digitize.clear_roll_outputs(d, "", 1)
        assert {"f1.undust.npz", "f2.undust.npz"} <= set(removed), removed
        assert (rdir / "f1-uncleaned.tiff").exists()
        assert (rdir / "family.undust.npz").exists()


def test_clear_film110_outputs_removes_records():
    with tempfile.TemporaryDirectory() as d:
        rdir = digitize.roll_dir(d, "", 1)
        rdir.mkdir(parents=True)
        for n in ("p1-f1.undust.npz", "p2-f6.undust.npz", "family.undust.npz"):
            (rdir / n).write_bytes(b"x")
        removed = digitize.clear_film110_outputs(d, "", 1)
        assert sorted(removed) == ["p1-f1.undust.npz", "p2-f6.undust.npz"], removed
        assert _files(rdir) == ["family.undust.npz"]


def test_real_data_round_trip():
    """Opt-in (see the module docstring): nothing to do without the file."""
    path = os.environ.get("OF135I_UNDUST_REAL")
    if not path or not Path(path).is_file():
        return
    paths = recrop.paths_for(path)
    visible = tifffile.imread(str(paths.overscan))
    ir = tifffile.imread(str(paths.ir_overscan))[:, :, 0]
    cleaned = image.remove_dust(visible, ir, dpi=3600)
    rec = undust.make_record(visible, cleaned, dpi=3600, rotate=0, turned=False,
                             positive=False)
    with tempfile.TemporaryDirectory() as d:
        image.write_tiff16(cleaned, Path(d) / "r.overscan.tiff")
        assert undust.write_record(Path(d) / "r.undust.npz", rec)
        res = undust.restore(Path(d) / "r")
        assert np.array_equal(tifffile.imread(res.overscan), visible)


def main():
    tests = [v for k, v in globals().items()
             if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"{t.__name__} OK")
    print(f"\n{len(tests)} tests passed")


if __name__ == "__main__":
    main()
