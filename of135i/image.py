"""Raw image assembly and file output for the of135i driver.

The scanner delivers pixel-interleaved RGB, 16-bit little-endian,
straight (no planar split) — see protocol-notes.md pass 5. This module
turns that raw byte stream into a numpy array and writes it out as
16-bit TIFF or PPM (PNM), without any image processing (no inversion,
no orange-mask removal, no gamma) — that is the application's job.
"""

from __future__ import annotations

import logging
import struct
from pathlib import Path

import numpy as np

log = logging.getLogger("of135i")

_CHANNELS = 3
_BYTES_PER_SAMPLE = 2
_BYTES_PER_PIXEL = _CHANNELS * _BYTES_PER_SAMPLE


def assemble(raw: bytes, width: int) -> np.ndarray:
    """Assemble a raw scan buffer into an (lines, width, 3) uint16 array.

    The input is pixel-interleaved RGB16LE: for each pixel, R, G, B
    samples in that order, each a 16-bit little-endian value; pixels
    run left-to-right, lines top-to-bottom, with no padding between
    lines. A trailing partial line (fewer than `width` full pixels) is
    dropped with a warning rather than raising.
    """
    line_bytes = width * _BYTES_PER_PIXEL
    n_full_lines, remainder = divmod(len(raw), line_bytes)
    if remainder:
        log.warning(
            "assemble: dropping trailing partial line (%d of %d bytes)",
            remainder, line_bytes,
        )
    usable = raw[: n_full_lines * line_bytes]
    arr = np.frombuffer(usable, dtype="<u2")
    arr = arr.reshape(n_full_lines, width, _CHANNELS)
    return arr


# --------------------------------------------------------------- TIFF writer

# Minimal classic (non-BigTIFF) little-endian writer using only stdlib
# struct — no Pillow dependency in the driver package.

_TAG_TYPE_SHORT = 3
_TAG_TYPE_LONG = 4
_TAG_TYPE_RATIONAL = 5


def _ifd_entry(tag: int, typ: int, count: int, value_bytes: bytes) -> bytes:
    assert len(value_bytes) == 4, "IFD entry value/offset field must be 4 B"
    return struct.pack("<HHI", tag, typ, count) + value_bytes


_TAG_TYPE_UNDEFINED = 7

# A plain sRGB ICC profile (588 B, generated once with Little-CMS via
# Pillow's ImageCms.createProfile("sRGB")), embedded in --positive
# output: the positive rendering is fitted to the vendor app's sRGB
# JPEGs, so that is the space the pixels are in. Raw negatives get no
# profile -- they are linear scanner data, not a display colour space.
SRGB_ICC_PATH = Path(__file__).parent / "data" / "srgb.icc"


def srgb_icc() -> bytes:
    return SRGB_ICC_PATH.read_bytes()


def sampling_resolution(dpi: int) -> tuple[int, int]:
    """(across, along) sampling resolution in dpi for a scan at `dpi`.

    Most profiles are isotropic (across == along == dpi). The exception is
    the dual-light 2400 dpi profile: it reads the sensor ACROSS at the
    3600 dpi hardware step (DPISET 1200) but delivers 2400 dpi ALONG the
    film after IR/visible separation (docs/protocol-notes.md, "Widths and
    chunking (vendor)"). Its pixels are therefore anisotropic -- 3600
    across, 2400 along -- so a viewer that assumes square pixels stretches
    the image by 3600/2400 = 1.5. The driver delivers the raw pixels
    unchanged (its raw-data principle); stating the true per-axis scale in
    the file's resolution tags lets a TIFF-aware viewer show correct
    proportions without resampling.
    """
    across = 3600 if dpi == 2400 else dpi
    return across, dpi


def write_tiff16(arr: np.ndarray, path: str | Path, icc: bytes | None = None,
                 dpi: "int | tuple[int, int] | None" = None) -> None:
    """Write an (lines, width, 3) uint16 array as an uncompressed 16-bit
    RGB TIFF, using only stdlib struct. `icc`, if given, is embedded as
    the ICCProfile tag (34675). `dpi`, if given, is written as the scan
    resolution: pass a single int for square pixels, or an
    ``(x_dpi, y_dpi)`` tuple for anisotropic pixels (the 2400 dpi dual
    profile reads 3600 across and delivers 2400 along -- see
    `sampling_resolution`). Do not assume square pixels for every profile.

    XResolution, YResolution and ResolutionUnit are baseline-required
    fields: a file without them is read as 72 dpi, so a 3600 dpi scan
    loses its physical size. They are therefore always written -- with a
    known dpi in inches, and otherwise as TIFF's own "no absolute unit"
    (unit 1, 1/1), which states the pixel aspect ratio and nothing more.
    """
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"expected (lines, width, 3) array, got shape {arr.shape}")
    height, width, _ = arr.shape

    # Pixel data, forced to little-endian, row-major, RGB-interleaved —
    # exactly the raw wire order.
    pixel_data = np.ascontiguousarray(arr, dtype="<u2")

    data_offset = 8  # right after the 8-byte header
    extra_offset = data_offset + pixel_data.nbytes  # always even (u16 * 3)

    # Out-of-line arrays for tags whose value doesn't fit in 4 bytes.
    bits_per_sample = struct.pack("<HHH", 16, 16, 16)
    bits_per_sample_offset = extra_offset
    sample_format = struct.pack("<HHH", 1, 1, 1)
    sample_format_offset = bits_per_sample_offset + len(bits_per_sample)

    # XResolution/YResolution are RATIONAL (two LONGs each), too wide for
    # the IFD's 4-byte value field, so they live out of line like the
    # arrays above: X at resolution_offset, Y 8 bytes after it.
    if dpi:
        x_dpi, y_dpi = (dpi, dpi) if isinstance(dpi, int) else (int(dpi[0]), int(dpi[1]))
        has_res = True
    else:
        x_dpi = y_dpi = 1
        has_res = False
    resolution = struct.pack("<IIII", x_dpi, 1, y_dpi, 1)
    resolution_offset = sample_format_offset + len(sample_format)

    icc_data = bytes(icc) if icc else b""
    icc_offset = resolution_offset + len(resolution)
    if len(icc_data) % 2:
        icc_data += b"\x00"  # keep the IFD word-aligned

    ifd_offset = icc_offset + len(icc_data)

    def short1(v: int) -> bytes:
        return struct.pack("<HH", v, 0)

    def long1(v: int) -> bytes:
        return struct.pack("<I", v)

    entries = [
        _ifd_entry(256, _TAG_TYPE_LONG, 1, long1(width)),       # ImageWidth
        _ifd_entry(257, _TAG_TYPE_LONG, 1, long1(height)),      # ImageLength
        _ifd_entry(258, _TAG_TYPE_SHORT, 3, long1(bits_per_sample_offset)),  # BitsPerSample
        _ifd_entry(259, _TAG_TYPE_SHORT, 1, short1(1)),         # Compression = none
        _ifd_entry(262, _TAG_TYPE_SHORT, 1, short1(2)),         # PhotometricInterpretation = RGB
        _ifd_entry(273, _TAG_TYPE_LONG, 1, long1(data_offset)),  # StripOffsets
        _ifd_entry(277, _TAG_TYPE_SHORT, 1, short1(3)),         # SamplesPerPixel
        _ifd_entry(278, _TAG_TYPE_LONG, 1, long1(height)),      # RowsPerStrip (single strip)
        _ifd_entry(279, _TAG_TYPE_LONG, 1, long1(pixel_data.nbytes)),  # StripByteCounts
        _ifd_entry(282, _TAG_TYPE_RATIONAL, 1, long1(resolution_offset)),      # XResolution
        _ifd_entry(283, _TAG_TYPE_RATIONAL, 1, long1(resolution_offset + 8)),  # YResolution
        _ifd_entry(296, _TAG_TYPE_SHORT, 1, short1(2 if has_res else 1)),  # ResolutionUnit: inch / none
        _ifd_entry(339, _TAG_TYPE_SHORT, 3, long1(sample_format_offset)),  # SampleFormat = uint
    ]
    if icc:
        entries.append(_ifd_entry(34675, _TAG_TYPE_UNDEFINED, len(icc), long1(icc_offset)))  # ICCProfile
    entries.sort(key=lambda e: struct.unpack_from("<H", e)[0])  # tags must ascend

    ifd = struct.pack("<H", len(entries))
    for e in entries:
        ifd += e
    ifd += struct.pack("<I", 0)  # no next IFD

    header = b"II" + struct.pack("<H", 42) + struct.pack("<I", ifd_offset)
    # Streamed: the pixel block (hundreds of MB at 7200 dpi) goes out from
    # the array's own buffer instead of being copied into a joined blob.
    with open(path, "wb") as f:
        f.write(header)
        f.write(pixel_data.reshape(-1).view(np.uint8))
        f.write(bits_per_sample + sample_format + resolution + icc_data + ifd)


# ---------------------------------------------------------------- PNM writer


def write_pnm16(arr: np.ndarray, path: str | Path) -> None:
    """Write an (lines, width, 3) uint16 array as a binary PPM (P6),
    maxval 65535. The PPM spec mandates big-endian samples regardless
    of the platform or the source byte order."""
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"expected (lines, width, 3) array, got shape {arr.shape}")
    height, width, _ = arr.shape

    header = f"P6\n{width} {height}\n65535\n".encode("ascii")
    pixel_data = np.ascontiguousarray(arr, dtype=">u2").tobytes()

    with open(path, "wb") as f:
        f.write(header)
        f.write(pixel_data)


def to_positive(arr, gamma: float = 2.2):
    """Convert a raw negative scan to a display-ready PREVIEW positive.

    Density-domain inversion (the same math a darkroom print performs),
    computed per frame from the frame itself: film base level per
    channel from the 99.8th percentile (the unexposed rebate is the
    brightest thing in a negative), density = log10(base/pixel), then
    per-channel black/white points at the 0.5/99.5 percentiles -- which
    also cancels the orange mask of whatever film this is -- and a
    print gamma. Returns uint16 (lines, width, 3).

    This is deliberately a convenience, not a colour pipeline: the
    driver's product is the raw linear negative (calibrated, aligned,
    unclipped); interpretation -- inversion, mask, white balance, tone
    -- is per image and per photographer and belongs in the
    application (darktable's negadoctor, VueScan, a SANE frontend). A
    per-channel LUT learned against the vendor app's rendering of ONE
    frame (2026-08-30) was shipped until 2026-09-05; it baked in that
    film's mask and exposure and rendered another strip with a strong
    red cast (test log, Test 19). Per-frame inversion adapts instead of
    matching one reference.
    """
    px = np.asarray(arr, dtype=np.float64)
    base = np.array([np.percentile(px[..., c], 99.8) for c in range(3)])
    dens = np.log10(np.clip(base, 1, None) / np.clip(px, 1.0, None))
    out = np.empty_like(dens)
    for c in range(3):
        lo, hi = np.percentile(dens[..., c], [0.5, 99.5])
        out[..., c] = np.clip((dens[..., c] - lo) / max(hi - lo, 1e-9), 0, 1)
    return (out ** (1.0 / gamma) * 65535.0).astype(np.uint16)


# ----------------------------------------------------------------- IR split


def split_ir(raw: bytes, width: int = 5184, dpi: int = 3600) -> tuple[np.ndarray, np.ndarray]:
    """De-interleave an IR-enabled scan's raw buffer into (visible, ir).

    The IR-enabled scan mode (--ir; see device.py's Scanner.scan(ir=True)
    and ../cal-data/ir/ir-analysis.md) captures visible and IR light on
    ALTERNATING physical lines at the raw sensor width (5184 px, not the
    3762 the plain visible-only scan windows to): even line index (0, 2,
    4, ...) = IR pass, odd line index (1, 3, 5, ...) = visible pass
    (normal RGB negative, clear R/G/B separation).

    The IR pass is NOT one reading per position: the three CCD rows each
    see the IR light from their own position, so an IR line's R, G and B
    are staggered along the strip by the same colour line shift as the
    visible image (R lags G and B leads G by align_shift(dpi) lines --
    measured -12/+12 at 3600 dpi on the vendor's own capture and on the
    driver's, 2026-09-12). Their LEVELS are near-equal (that is what the
    earlier "R = G = B" note described); their positions are not. Up to
    v0.1.1 the three channels were averaged unaligned, which turned every
    dust speck into a triplet in the IR image (and a wider dust mask).
    Since v0.1.2 the R and B channels are rolled into register with G
    (the same roll align_channels applies to the visible image) before
    the mean; the wrapped edge rows are the align_shift(dpi) rows at
    each end, which the caller crops off both images alike (cli.py).

    `raw` is the same pixel-interleaved RGB16LE buffer assemble() takes
    (this calls assemble() itself). Returns (visible, ir):
      visible: (lines // 2, width, 3) uint16 -- the odd lines, unchanged
        (the caller aligns and crops them with align_channels).
      ir: (lines // 2, width) uint16 -- the even lines, channels aligned,
        reduced to a single channel (round of the per-pixel mean), and
        at 7200 dpi the two pixel rows in register (align_pixel_rows;
        align_channels does the same to the visible image).
    """
    arr = assemble(raw, width)
    n_lines = arr.shape[0]
    if n_lines % 2:
        log.warning("split_ir: dropping odd trailing line (%d total lines)", n_lines)
        arr = arr[: n_lines - 1]
    ir_rgb = arr[0::2]        # even lines: IR pass
    visible = arr[1::2]       # odd lines: visible pass
    shift = align_shift(dpi)
    # Same roll as align_channels (R -shift, B +shift), no crop here.
    # Accumulate in float32 one channel at a time: integer sums below
    # 2**24 are exact, so this equals the float64 mean bit for bit at a
    # third of the memory.
    red, green, blue = (align_pixel_rows(ir_rgb[..., c], dpi) for c in range(3))
    acc = np.roll(red, -shift, axis=0).astype(np.float32) if shift else \
        red.astype(np.float32)
    acc += green
    acc += np.roll(blue, +shift, axis=0) if shift else blue
    del red, green, blue
    acc /= 3.0
    ir = np.rint(acc).astype(np.uint16)
    return visible, ir


def _integral(a: np.ndarray, pad_y: tuple[int, int],
              pad_x: tuple[int, int]) -> np.ndarray:
    """Zero-bordered summed-area table of `a`, edge-padded by (before,
    after) rows and columns: element [i, j] is the sum of the padded
    array's first i rows and j columns. float64 (precision matters: box
    sums over ~4000 terms lose too much accuracy in float32 once two
    nearby large partial sums are subtracted)."""
    ap = np.pad(a, (pad_y, pad_x), mode="edge")
    csum = np.zeros((ap.shape[0] + 1, ap.shape[1] + 1), dtype=np.float64)
    inner = csum[1:, 1:]
    np.cumsum(ap, axis=0, dtype=np.float64, out=inner)
    del ap
    np.cumsum(inner, axis=1, out=inner)
    return csum


def _box_blur(a: np.ndarray, box: int | tuple[int, int]) -> np.ndarray:
    """Box blur of a 2D array via a summed-area table (cumsum twice),
    numpy-only (no scipy). `box` is a square size or (rows, columns).
    Edge-padded so the output covers the full input shape; float32 result.
    The four corner terms are consecutive-offset slices of the table,
    combined as ((A - B) - C) + D.
    """
    h, w = a.shape
    box_y, box_x = (box, box) if isinstance(box, int) else box
    csum = _integral(a, (box_y // 2, box_y - box_y // 2),
                     (box_x // 2, box_x - box_x // 2))
    total = csum[box_y:box_y + h, box_x:box_x + w] - csum[:h, box_x:box_x + w]
    total -= csum[box_y:box_y + h, :w]
    total += csum[:h, :w]
    del csum
    total /= box_y * box_x
    return total.astype(np.float32)


def _window_means(csum: np.ndarray, pad_before: tuple[int, int],
                  ys: np.ndarray, xs: np.ndarray,
                  box: tuple[int, int]) -> np.ndarray:
    """`_box_blur(a, box)[ys, xs]` read from a table made by `_integral`
    with `pad_before` leading rows/columns of padding (at least the
    box's own): the same four corners, in the same order, for just those
    pixels. Edge replication makes a window the same set of values
    whatever the (sufficient) padding, so one table serves every box."""
    box_y, box_x = box
    r0 = ys + (pad_before[0] - box_y // 2)
    c0 = xs + (pad_before[1] - box_x // 2)
    r1 = r0 + box_y
    c1 = c0 + box_x
    total = csum[r1, c1] - csum[r0, c1]
    total -= csum[r1, c0]
    total += csum[r0, c0]
    total /= box_y * box_x
    return total.astype(np.float32)


def _dilate_bool(mask: np.ndarray, iterations: int | tuple[int, int] = 2) -> np.ndarray:
    """Binary dilation via 4-neighborhood np.roll ORs.

    `iterations` is a shared radius or (row radius, column radius).
    """
    radius_y, radius_x = (iterations, iterations) if isinstance(iterations, int) else iterations
    out = mask
    for step in range(max(radius_y, radius_x)):
        previous = out
        if step < radius_y:
            out = out | np.roll(previous, 1, axis=0) | np.roll(previous, -1, axis=0)
        if step < radius_x:
            out = out | np.roll(previous, 1, axis=1) | np.roll(previous, -1, axis=1)
    return out


# Calibrated on the real IR test pair (frame4-ir-test3*.tiff): at
# sensitivity=1.0 this covers ~0.1% of pixels with dust/scratch specks
# (see ../cal-data/ir/verify_dust.py), comfortably inside the
# 0.05-0.5% target band.
_DUST_BG_BOX = 64
_DUST_T0 = 0.12
_DUST_BORDER_FRAC = 0.3  # local bg below this fraction of the image's
                          # typical (median) bg is film-holder border,
                          # not scannable frame -- never masked as dust.

def _dust_scale(size: int, dpi: int) -> tuple[int, int]:
    """Convert a 3600 dpi footprint to (rows, columns) at this profile.

    Test 84/85 in docs/test-log.md establishes the 3600 dpi calibration:
    fixed pixel sizes turn low-resolution cleaning into mass inpainting.
    The 2400 profile samples across at 3600 dpi, along at 2400 dpi.
    """
    across, along = sampling_resolution(dpi)
    return max(1, round(size * along / 3600)), max(1, round(size * across / 3600))


def dust_mask(ir: np.ndarray, sensitivity: float = 1.0, *, dpi: int = 3600) -> np.ndarray:
    """Detect dust/scratch specks in an IR channel image.

    `ir` is a (lines, width) array (any integer/float dtype) from the
    IR pass of an --ir scan: a near-uniform bright field where dust and
    scratches on the film or platen show up as small, sharply darker
    specks (IR light passes through the film's dye layers but is
    blocked by opaque debris). Returns a boolean mask, True where a
    pixel is judged part of a speck.

    All spatial sizes are calibrated at 3600 dpi and scaled per axis by
    `dpi`, including the anisotropic 2400 dpi profile. The default keeps
    the original 3600 dpi behavior.

    Method: estimate the local IR background with a coarse (~64 px at
    3600 dpi) box blur, then flag pixels significantly darker than that local
    background (`ir < background * (1 - t)`, t scaled inversely by
    `sensitivity` -- higher sensitivity masks more). The dark
    film-holder borders (present in full-sensor-width IR-mode scans;
    see ir-analysis.md) have a near-black local background themselves
    and are excluded outright, including a halo around the border/frame
    edge as wide as the blur box -- inside that halo the box blur mixes
    border and frame content, which would otherwise register as bogus
    "specks" right along the border. The mask is then dilated 6 px at
    3600 dpi since a speck's faint penumbra usually extends past where the
    hard threshold first trips.
    """
    ir_f = np.asarray(ir, dtype=np.float32)
    bg_box = _dust_scale(_DUST_BG_BOX, dpi)
    bg = _box_blur(ir_f, bg_box)

    border = bg < (_DUST_BORDER_FRAC * float(np.median(bg)))
    # Dilate the border exclusion by the same box radius: _box_blur's
    # boxcar average blends border and frame content within half the
    # box width of the true edge, so bg is depressed there too, wide
    # enough to otherwise register as a "speck" band along the border.
    border = _box_blur(border.astype(np.float32), (bg_box[0] + 1, bg_box[1] + 1)) > 0

    t = min(_DUST_T0 / max(sensitivity, 1e-6), 0.9)
    mask = (ir_f < bg * (1.0 - t)) & ~border
    del ir_f, bg, border

    # 6 px: wide enough that the inpaint rim sits in clean film beyond
    # the stagger-colored halo around a speck (rainbow fill observed
    # with 2 px, 2026-08-30).
    return _dilate_bool(mask, iterations=_dust_scale(6, dpi))


_INPAINT_KERNELS = (5, 17, 49)  # increasing box sizes, numpy-only via
                                 # the existing cumsum box filter
_INPAINT_MIN_WEIGHT = 4.0        # a scale's fill only counts once its box
                                  # holds at least this many valid pixels


def _kernel_pad(kernels) -> tuple[tuple[int, int], tuple[int, int]]:
    """(rows, columns) edge padding (before, after) that fits every kernel."""
    return ((max(k[0] // 2 for k in kernels), max(k[0] - k[0] // 2 for k in kernels)),
            (max(k[1] // 2 for k in kernels), max(k[1] - k[1] // 2 for k in kernels)))


def _inpaint_plan(mask: np.ndarray, ys: np.ndarray, xs: np.ndarray,
                  kernels: tuple[tuple[int, int], ...]):
    """Which kernel fills which masked pixel. Each masked pixel is filled
    from the SMALLEST kernel whose box already holds at least
    `_INPAINT_MIN_WEIGHT` valid (unmasked) pixels; that depends on the
    mask only, so it is decided once for all colour channels. Returns
    (steps, unresolved): steps = [(kernel, indices into ys/xs, valid-pixel
    mean at them)], unresolved = indices no kernel could fill."""
    weight = (~mask).astype(np.float32)
    pad = _kernel_pad(kernels)
    csum = _integral(weight, *pad)
    del weight
    left = np.ones(len(ys), dtype=bool)
    steps = []
    for k in kernels:
        if not left.any():
            break
        idx = np.flatnonzero(left)
        den = _window_means(csum, (pad[0][0], pad[1][0]), ys[idx], xs[idx], k)
        good = den * (k[0] * k[1]) > _INPAINT_MIN_WEIGHT
        if good.any():
            steps.append((k, idx[good], den[good]))
            left[idx[good]] = False
    return steps, np.flatnonzero(left)


def _inpaint_values(chan: np.ndarray, mask: np.ndarray, ys: np.ndarray,
                    xs: np.ndarray, plan, exact: bool) -> np.ndarray:
    """The float32 fill value for every masked pixel of one channel, by
    multi-scale normalized convolution: for a box of size k,

        fill = boxblur(image * weight, k) / boxblur(weight, k)

    with weight = 1 on unmasked pixels and 0 on masked ones -- a weighted
    local average that only ever draws on real (unmasked) values (both
    blurs divide by k*k internally; that factor cancels in the ratio).
    The kernel for each pixel comes from `_inpaint_plan`. This avoids the
    prior flood-fill approach's directional bias and, unlike one fixed
    kernel, stays local near a speck's edge while widening toward the
    centre of a large one.

    The summed-area table of `image * weight` is only ever read at the
    masked pixels. With `exact` (integer samples of at most 16 bit: every
    partial sum is an exact integer in float64) one table serves all
    kernels; otherwise each kernel gets a table padded for itself, as the
    full-frame blur would.
    """
    steps, unresolved = plan
    img = chan.astype(np.float32)
    masked_vals = img * (~mask)            # zero at masked positions
    values = np.empty(len(ys), dtype=np.float32)
    shared = None
    for k, sel, den in steps:
        if exact:
            if shared is None:
                pad = _kernel_pad([s[0] for s in plan[0]])
                shared = (_integral(masked_vals, *pad), (pad[0][0], pad[1][0]))
            csum, before = shared
        else:
            pad = _kernel_pad([k])
            csum, before = _integral(masked_vals, *pad), (pad[0][0], pad[1][0])
        num = _window_means(csum, before, ys[sel], xs[sel], k)
        with np.errstate(divide="ignore", invalid="ignore"):
            values[sel] = num / den
    del shared, masked_vals
    if len(unresolved):
        # Only reachable for a masked region wider than the largest
        # kernel with no valid pixel anywhere inside it -- well past the
        # ~20 px specks this is calibrated for. Falls back to the
        # frame's overall valid-pixel mean rather than leaving the raw
        # dust-darkened value in place.
        values[unresolved] = float(img[~mask].mean()) if (~mask).any() else 0.0
    return values


def remove_dust(visible: np.ndarray, ir: np.ndarray, sensitivity: float = 1.0,
                *, dpi: int = 3600) -> np.ndarray:
    """Remove dust/scratches from `visible` using the IR channel's dust
    map (see `dust_mask`). `visible` is (lines, width, 3), `ir` is the
    same-shape-minus-channel (lines, width) IR image, pixel-aligned
    (the alternating-line pair from image.split_ir; see that function
    and cli.py's --ir path for how alignment is kept in sync through
    orientation transforms). Returns a same-shape, same-dtype array
    with masked pixels replaced per channel from unmasked neighbors
    (`_inpaint_values`); everything else is untouched.
    `dpi` scales the 3600 dpi mask and fill footprints to physical size.

    Processes one channel at a time (rather than all three at once) to
    keep peak memory down: a full 3-channel float copy is ~1 GB at
    3600 dpi. (Threads over the channels were measured and did not
    help: the work is memory-bandwidth bound.)
    """
    if visible.shape[:2] != ir.shape:
        raise ValueError(
            f"visible/ir line-grid mismatch: {visible.shape[:2]} vs {ir.shape}"
        )
    mask = dust_mask(ir, sensitivity=sensitivity, dpi=dpi)
    if not mask.any():
        return visible.copy()

    dtype = visible.dtype
    info = np.iinfo(dtype) if np.issubdtype(dtype, np.integer) else None
    exact = info is not None and dtype.itemsize <= 2
    kernels = tuple(_dust_scale(k, dpi) for k in _INPAINT_KERNELS)
    ys, xs = np.nonzero(mask)
    plan = _inpaint_plan(mask, ys, xs, kernels)
    out = visible.copy() if exact else np.empty_like(visible)

    for c in range(visible.shape[2]):
        values = _inpaint_values(visible[..., c], mask, ys, xs, plan, exact)
        if exact:
            out[ys, xs, c] = np.clip(np.rint(values), info.min, info.max).astype(dtype)
        else:
            filled = visible[..., c].astype(np.float32)
            filled[ys, xs] = values
            if info is not None:
                filled = np.clip(np.rint(filled), info.min, info.max)
            out[..., c] = filled.astype(dtype)
    return out


def align_shift(dpi: int = 3600) -> int:
    """Per-side line shift (and crop) applied by align_channels at `dpi`.

    R lags G and B leads G by 24*dpi/7200 lines (vendor ini
    LineSpace=-24 at the 7200 dpi base), so align_channels rolls each by
    this many lines and crops the same number off both ends. Overscan
    geometry needs the crop amount to size the delivered window
    (holder.overscan_geometry's colour_crop_lines), so it lives here as
    the single source rather than being recomputed.
    """
    return round(24 * dpi / 7200)


#: Line offset between the sensor's two pixel rows at 7200 dpi.
_ROW_STAGGER_LINES = 4


def align_pixel_rows(arr: np.ndarray, dpi: int) -> np.ndarray:
    """Bring the sensor's two pixel rows into register (7200 dpi only).

    At 7200 dpi a line holds two rows of 3600 dpi pixels, half a pixel
    apart across the film and 4 lines apart along it: what an even column
    shows on line y, its odd neighbours show on line y + 4. Measured in
    both the visible and the IR lines of the vendor's own capture and in
    the driver's scans (docs/protocol-notes.md, "Pixel-row stagger at
    7200 dpi"). Uncorrected, every edge across the strip is a comb. The
    lower resolutions carry no such offset and are returned as they are.

    `arr` is (lines, width[, 3]) at the full sensor width: column parity
    is the sensor's, so this must run before any crop or rotation. Each
    row moves half the distance in opposite directions, which leaves the
    picture where it was; the line count is unchanged and the first/last
    line is repeated for the 2 lines that have no data at each end.
    """
    if dpi != 7200:
        return arr
    half = _ROW_STAGGER_LINES // 2
    out = np.empty_like(arr, order="C")
    out[half:, 0::2] = arr[:-half, 0::2]
    out[:half, 0::2] = arr[:1, 0::2]
    out[:-half, 1::2] = arr[half:, 1::2]
    out[-half:, 1::2] = arr[-1:, 1::2]
    return out


def align_channels(arr, dpi: int = 3600):
    """Correct the staggered color-line offset of the sensor.

    The CCD reads R, G and B on physically separate lines (vendor ini
    LineSpace=-24 at 7200 dpi base): in raw scan data R lags G by
    24*dpi/7200 lines and B leads by the same amount (measured -12/+12
    at 3600 dpi, residual 0 after correction). Without this, edges show
    strong RGB fringing. The shifted-in edge lines (wrap artifacts) are
    cropped away. At 7200 dpi the sensor's two pixel rows are brought
    into register first (align_pixel_rows).
    """
    shift = align_shift(dpi)
    if shift == 0:
        return arr
    out = align_pixel_rows(arr, dpi)
    if out is arr:
        out = np.array(arr, order="C", copy=True)
    out[..., 0] = np.roll(out[..., 0], -shift, axis=0)
    out[..., 2] = np.roll(out[..., 2], +shift, axis=0)
    return out[shift:-shift]
