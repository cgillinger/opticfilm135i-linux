"""Reversible dust removal: the record of what image.remove_dust changed.

A dual-light scan with cleaning writes `<stem>.undust.npz` beside the
frame: the position and the original value of every pixel the cleaning
changed, and the SHA-256 of the uncleaned frame. `of135i undust` puts the
values back into copies of the delivered files; no existing file is
altered.

The record is in the *frame grid*: the (lines, width, 3) array as it is at
the cleaning step, strip along axis 0, before any crop or orientation.

Record keys (np.savez_compressed, no pickled objects): `version` (int32,
1); `shape` (int64[3], frame grid); `mask_bits` (np.packbits of the
changed-pixel mask, C order); `original` (uint16[n, 3], the uncleaned
values under the mask, C order); `uncleaned_sha256` (of the uncleaned
frame, little-endian uint16, C order); `dpi`, `rotate` (int32); `turned`,
`positive` (bool: how the overscan file was written). An empty record
(n = 0) means cleaning ran and changed nothing.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import image, recrop

log = logging.getLogger(__name__)

RECORD_SUFFIX = ".undust.npz"
VERSION = 1
#: Lines compared and hashed at a time (bounds the temporary arrays).
_BLOCK = 256
_IMAGE_SUFFIXES = (".tiff", ".tif", ".ppm", ".pnm")
_PNM_SUFFIXES = (".ppm", ".pnm")


class UndustError(Exception):
    """A frame that cannot be restored (nothing written)."""


def record_path(out: "str | Path") -> Path:
    """foo.tiff -> foo.undust.npz (the rule of diag.cal_data_path)."""
    return Path(out).with_suffix(RECORD_SUFFIX)


def _sha256(arr: np.ndarray) -> str:
    h = hashlib.sha256()
    for i in range(0, arr.shape[0], _BLOCK):
        h.update(np.ascontiguousarray(arr[i:i + _BLOCK], dtype="<u2"))
    return h.hexdigest()


def make_record(uncleaned: np.ndarray, cleaned: np.ndarray, *, dpi: int,
                rotate: int, turned: bool, positive: bool) -> dict:
    """The record of the difference between two frame-grid arrays."""
    if (uncleaned.shape != cleaned.shape or uncleaned.ndim != 3
            or uncleaned.dtype != np.uint16 or cleaned.dtype != np.uint16):
        raise ValueError(f"expected two uint16 (lines, width, 3) arrays, got "
                         f"{uncleaned.dtype} {uncleaned.shape} and "
                         f"{cleaned.dtype} {cleaned.shape}")
    changed = np.empty(uncleaned.shape[:2], dtype=bool)
    originals = []
    for i in range(0, uncleaned.shape[0], _BLOCK):
        block = uncleaned[i:i + _BLOCK]
        mask = (block != cleaned[i:i + _BLOCK]).any(axis=-1)
        changed[i:i + _BLOCK] = mask
        originals.append(block[mask])
    return {
        "version": np.int32(VERSION),
        "shape": np.array(uncleaned.shape, dtype=np.int64),
        "mask_bits": np.packbits(changed),
        "original": np.concatenate(originals),
        "uncleaned_sha256": np.array(_sha256(uncleaned)),
        "dpi": np.int32(dpi),
        "rotate": np.int32(rotate or 0),
        "turned": np.bool_(turned),
        "positive": np.bool_(positive),
    }


def write_record(path: "str | Path", rec: dict) -> "str | None":
    """Write ``rec`` to ``path``, replacing any old record. Returns the
    path, or None (with a warning) when it could not be written: the frame
    is delivered all the same."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.unlink(missing_ok=True)
        # An open file object: given a name, numpy appends ".npz" to it.
        with open(tmp, "wb") as fh:
            np.savez_compressed(fh, **rec)
        os.replace(tmp, path)
    except Exception as e:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        log.warning("could not write %s (%s): dust removal for this frame "
                    "cannot be undone", path, e)
        return None
    return str(path)


# ------------------------------------------------------------------ restore


@dataclass(frozen=True)
class FramePaths:
    stem: str
    directory: Path
    suffix: "str | None"    #: the image suffix of the given name, if it had one

    @property
    def record(self) -> Path:
        return self.directory / f"{self.stem}{RECORD_SUFFIX}"


def frame_paths(name: "str | Path") -> FramePaths:
    """The frame behind any one of its names (product, overscan, IR, record
    or bare stem), through recrop.paths_for."""
    p = Path(name)
    base, suffix = p.name, None
    if base.endswith(RECORD_SUFFIX):
        base = base[:-len(RECORD_SUFFIX)]
    elif p.suffix.lower() in _IMAGE_SUFFIXES:
        base, suffix = base[:-len(p.suffix)], p.suffix
    stem = recrop.paths_for(p.with_name(base + ".tiff")).main.stem
    return FramePaths(stem=stem, directory=p.parent, suffix=suffix)


@dataclass(frozen=True)
class UndustResult:
    overscan: str               #: the uncleaned overscan frame written
    product: "str | None"       #: the uncleaned product written, if any
    note: "str | None" = None   #: why an existing product was not restored


def _read_image(path: Path) -> np.ndarray:
    if path.suffix.lower() in _PNM_SUFFIXES:
        # Exactly what image.write_pnm16 writes: P6, maxval 65535, BE.
        with open(path, "rb") as fh:
            magic, size, maxval = (fh.readline().split() for _ in range(3))
            if magic != [b"P6"] or maxval != [b"65535"]:
                raise ValueError("not a 16-bit binary PPM")
            width, height = int(size[0]), int(size[1])
            data = np.fromfile(fh, dtype=">u2")
        arr = data.reshape(height, width, 3).astype(np.uint16)
    else:
        import tifffile
        arr = tifffile.imread(str(path))
    if arr.ndim != 3 or arr.shape[2] != 3 or arr.dtype != np.uint16:
        raise ValueError(f"expected a 16-bit RGB image, got {arr.dtype} {arr.shape}")
    return arr


def _write_image(arr: np.ndarray, path: Path, dpi) -> None:
    if path.suffix.lower() in _PNM_SUFFIXES:
        image.write_pnm16(arr, path)
    else:
        image.write_tiff16(arr, path, dpi=dpi)


def _to_frame_grid(arr: np.ndarray, rotate: int, turned: bool) -> np.ndarray:
    """Undo the delivery orientation; a view, no copy."""
    arr = np.rot90(arr, -(rotate // 90))
    if turned:
        arr = np.rot90(arr[:, ::-1], -3)
    return arr


def _to_delivered(arr: np.ndarray, rotate: int, turned: bool) -> np.ndarray:
    if turned:
        arr = np.rot90(arr, 3)[:, ::-1]
    return np.ascontiguousarray(np.rot90(arr, rotate // 90))


def _find_lines(frame: np.ndarray, part: np.ndarray) -> "int | None":
    """The line offset at which ``part`` equals ``frame``, or None."""
    n = part.shape[0]
    if n == 0 or n > frame.shape[0] or part.shape[1:] != frame.shape[1:]:
        return None
    first = (frame[:frame.shape[0] - n + 1] == part[0]).all(axis=(1, 2))
    for o in np.flatnonzero(first):
        if np.array_equal(frame[o:o + n], part):
            return int(o)
    return None


def _load_record(path: Path) -> dict:
    if not path.is_file():
        raise UndustError(f"{path} does not exist: there is no record of this "
                          f"frame's dust removal")
    try:
        with np.load(path, allow_pickle=False) as z:
            rec = {k: z[k] for k in z.files}
        if int(rec["version"]) != VERSION:
            raise ValueError(f"record version {int(rec['version'])}")
        lines, width, channels = (int(v) for v in rec["shape"])
        mask = np.unpackbits(rec["mask_bits"], count=lines * width)
        rec["mask"] = mask.reshape(lines, width).view(bool)
        if channels != 3 or rec["original"].shape != (int(mask.sum()), 3):
            raise ValueError("mask and values do not agree")
        rec["shape"] = (lines, width, channels)
        rec["sha256"] = str(rec["uncleaned_sha256"])
        for key in ("dpi", "rotate"):
            rec[key] = int(rec[key])
        for key in ("turned", "positive"):
            rec[key] = bool(rec[key])
    except Exception as e:
        raise UndustError(f"{path} is not a readable record ({e})") from e
    return rec


def restore(name: "str | Path", *, overwrite: bool = False) -> UndustResult:
    """Write `<stem>-uncleaned.overscan.<ext>` and, when `<stem>.<ext>` is a
    crop of the cleaned overscan frame, `<stem>-uncleaned.<ext>`.

    Raises UndustError, having written nothing, when the record or the
    overscan frame is missing or unreadable, when the two do not give the
    recorded uncleaned frame back (checked by SHA-256), when an output
    exists and ``overwrite`` is false, or for a `scan --positive` frame."""
    fp = frame_paths(name)
    rec = _load_record(fp.record)
    if rec["positive"]:
        raise UndustError(
            f"{fp.record} belongs to a `scan --positive` frame: the inversion "
            f"cannot be reversed, so no uncleaned file can be rebuilt. The "
            f"original negative values are in that file (`original`, at the "
            f"pixels of `mask_bits`, unoriented frame grid)")
    d, stem = fp.directory, fp.stem
    suffixes = (fp.suffix,) if fp.suffix else _IMAGE_SUFFIXES
    suffix = next((s for s in suffixes if (d / f"{stem}.overscan{s}").is_file()), None)
    if suffix is None:
        raise UndustError(f"no overscan frame {d / f'{stem}.overscan'}"
                          f"{suffixes[0]} beside {fp.record.name}")
    overscan = d / f"{stem}.overscan{suffix}"
    rotate, turned = rec["rotate"], rec["turned"]
    try:
        stored = _read_image(overscan)
        frame = _to_frame_grid(stored, rotate, turned)
    except Exception as e:
        raise UndustError(f"{overscan} is not readable ({e})") from e
    if frame.shape != rec["shape"]:
        raise UndustError(f"{overscan} is not the frame of {fp.record.name} "
                          f"(size {frame.shape} against {rec['shape']})")

    # The product is located in the CLEANED frame, before the originals go in.
    product = d / f"{stem}{suffix}"
    offset, lines, note = None, 0, None
    if product.is_file():
        try:
            part = _to_frame_grid(_read_image(product), rotate, turned)
            offset, lines = _find_lines(frame, part), part.shape[0]
        except Exception as e:
            log.warning("%s is not readable: %s", product, e)
        if offset is None:
            note = (f"{product.name} is not a crop of {overscan.name} (edited "
                    f"or replaced?): only the overscan frame was restored")

    frame[rec["mask"]] = rec["original"]        # a view into `stored`
    if _sha256(frame) != rec["sha256"]:
        raise UndustError(
            f"{overscan.name} with {fp.record.name} does not give the recorded "
            f"uncleaned frame (altered file, or the record of another scan); "
            f"nothing was written")

    out_over = d / f"{stem}-uncleaned.overscan{suffix}"
    out_main = d / f"{stem}-uncleaned{suffix}" if offset is not None else None
    if not overwrite:
        for out in (out_over, out_main):
            if out is not None and out.exists():
                raise UndustError(f"{out} already exists; --overwrite replaces it")
    # The overscan file's own tags (cli._axis_dpi: a turned file has three
    # more quarter turns).
    dpi = recrop.axis_dpi(rec["dpi"], (270 if turned else 0) + rotate)
    _write_image(stored, out_over, dpi)
    if out_main is not None:
        _write_image(_to_delivered(frame[offset:offset + lines], rotate, turned),
                     out_main, dpi)
    return UndustResult(overscan=str(out_over),
                        product=str(out_main) if out_main is not None else None,
                        note=note)
