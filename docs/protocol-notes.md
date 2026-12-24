# OpticFilm 135i (GL126) — protocol analysis

Status 2026-08-29: command encoding CRACKED and verified against
`Scanapi_07b3_1436.ini`. Based on `captures/segments/01-init.pcap`.

## Transport layer

The GL126 speaks the **Genesys vendor protocol over control endpoint 0**,
the same constant family as SANE's genesys backend (gl84x/gl124):

| Operation | bmRequestType | bRequest | wValue | wIndex | Payload |
|---|---|---|---|---|---|
| Register write (batch) | 0x40 (OUT) | 0x04 | 0x0083 | 0 | (reg,val) byte pairs, up to 64 B = 32 pairs |
| Register read | 0xc0 (IN) | 0x04 | 0x008e | (reg<<8)\|0x22 | 2 B response |
| Register access (short) | 0xc0 (IN) | 0x0c | 0x008e | reg | 1 B response |
| Buffer write | 0x40 (OUT) | 0x04 | 0x0082 | 1 | data (e.g. 8 B) |
| Image/table data | bulk | — | — | — | EP 0x81 IN / EP 0x02 OUT |
| Status/buttons | interrupt | — | — | — | EP 0x83 IN, 1 B |

## Cross-checks verified against the ini

- **Init register dump**: frames 130/136/140/144 in 01-init write the
  ini's `"0"` table verbatim (`01=22, 03=20, 04=02, 05=48, 06=18,
  07=00 … bf=00`) in four 64/58-byte batches. 1:1 match.
- **AFE programming**: frames 196–224 = sequence `51 <adr> 5d <hi>
  5e <lo>` — exactly `AfeWriteReg="0x0051,0x005d,0x005e"` from the ini,
  and the values match the ini's `"@"` table (AFE reg 0=0x00f8,
  1=0x0080, 2..7=0). AFE is read via 0x0050/0x0107/0x0108
  (`AfeReadReg`).
- **Status polling**: 862 reads of reg 0x01 during init (wIndex 0x0122);
  the idle loop also reads 0x31/0x32/0x35 (wIndex 0x3122/0x3222/0x3522)
  — 0x31 is the standby register (`StandbyReg=0x31,0x80`); writes
  `31 7e`/`31 fe` appear in init.
- **Motor curves**: the only bulk OUT packets with payload during init
  are identical 512 B tables of decreasing 16-bit LE step times —
  classic Genesys slope tables (cf. `Curve="30,2500,180"` in the ini).
- **Scan-start candidate**: frame 290 writes reg `0x0f=01` — in gl84x,
  0x0f is scan/motor start. To be verified against the scan segments.

## Pass 2 (2026-08-29): image data, IR, motor — SOLVED

### Image data request (question 1 — solved)
A bulk read is initiated with control `0x40/0x04/0x0082` + an **8-byte
descriptor** `[target/address u32 LE][length u32 LE]`, after which the
length is read from bulk EP 0x81 in 16384-byte chunks (last chunk
smaller). In segment 03: 223 × `00000010 f4eb0700` = read 0x7ebf4
(519,156 B) from target 0x10000000 → ≈115 MB of image data in total,
matching the segment size. Small variants for calibration data
(0xc00 = 3,072 B). Completion is marked with `0x40/0x0c/0x008c`
(BUF_ENDACCESS, wIndex 16/19).

### IR toggling (question 4 — solved)
Diff of 03 (IR off) vs 04 (IR on); registers with differing sequences:
- **reg 0x19 toggles 08/00/08/00** only in IR mode = light source
  toggle (visible light ↔ IR LED) per pass; reg 0x32 gets bit 0x20
  variants (b5/bd) = `IRMASK 0x32,0x20` confirmed.
- reg 0x0c: 0→1 (extra channel/mode bit); reg 0x26:0x27 (16-bit line
  count) doubles: 0x1411→0x297e — two full passes (MultiExposure).
- The block 0xd1–0xf7 shifts systematically (68→a8, 99→c3, 32→51 …)
  in the light-switching program. Its 0xe0–0xf7 part is buffer address
  ranges, not exposure times (the rest was not re-checked; see "Line-buffer ranges, reg 0x101 and MAXWD" under
  pass 17); nothing here shows a longer exposure for the IR pass.
- NOTE: the register space extends past 0xbf (d1–f7 are used) — the
  init table's 0x01–0xbf is only the base plate.

### Motor/feed (question 3 — solved for the eject case)
06-eject is a complete minimal command sequence:
sensor prep (36/3a/33/32 writes) → `09=08` → batch
`02=18, ae=00, af=ff, 3d=00, 3e=0c, 3f=12` → **`0f=01` = GO** →
motor runs → `09=00` (finish). Interpretation per gl84x layout:
**0x3d–0x3f = FEEDL (24-bit step count)**, 0x02 = motor mode/direction,
0x0f = execute. Init frame 270 uses the same pattern with
`3e=1a, 3f=22` (different feed length). 9 × `0f=01` in segment 03 =
calibration passes + scan pass.

## Pass 3 (2026-08-29 evening): RAM ADDRESSING — SOLVED

Source: `captures/20260829-silverfast-ramval.pcap` (48 MB; SilverFast 9
demo, prescan + scan of frames 3, 4, 1 + eject; log in
quickscan-log.md).

**The positioning model is absolute, from the home position:**

- ~~Homing after each scan: motor mode `02=0x30`, FEEDL=1, `0f=01`.~~
  CORRECTED in pass 14: mode 0x30 is the scan pass itself; there is
  no homing command, positioning is absolute.
- Positioning to frame n: `02=0x18`,
  **FEEDL = 6548 + (n−1) × 10760**, `0f=01`.
  Measured: frame 1=6548, frame 3=28052 (=6548+2×10752…10760),
  frame 4=38828 (=6548+3×10760). 10760 steps / 7200 dpi = **38.0 mm**
  = film frame pitch → FEEDL counts in 1/7200 inch (HWDPI).
  Base offset 6548 ≈ 23.1 mm (home sensor → frame 1).
- Prescan sweep: its own mode `02=0x1c`, FEEDL=71490 (long traverse).
- Eject: `02=0x18`, FEEDL=3090 (confirms the 06-eject sequence).
- Small FEEDL=1 pulses with `02=0x00` around home = sensor adjustment.
- "Reverse" does not exist as a motor command — backwards motion is
  done as homing + a new absolute feed. In practice the transport is
  still bidirectional and fast (~14 s for 4→1 incl. scan).

With this, every operation a driver needs is mapped: init, calibration
(AFE/gain framework), per-frame positioning, scan (RGB ± IR), image
data readout, homing, eject, wake/release behavior.

### Remaining open questions
1. ~~16-bit register addresses (0x101/0x107/0x108): are they read via
   the bRequest 0x0c variant or AFE-indirect?~~ — **Resolved (pass 16):**
   same wire format as normal registers but with wValue bit 0x100 set
   (0x018E instead of 0x008E); wIndex uses only the low 8 bits of the
   register address. This is the SANE GL124 extended register scheme
   (`scanner_interface_usb.cpp:52`). Reg 0x101 = the "status word" our
   `read_status()` has been reading all along (wValue=0x018E,
   wIndex=0x0122). The AfeReadReg path (0x50/0x107/0x108) is separate
   — AFE-internal, not ASIC registers.
2. ~~The calibration phase's data flow in detail~~ — mapped in pass 5.
3. ~~The magazine sensor's insertion event in 02-preview (interrupt EP +
   status bits in the reg 0x01/0x35 reads).~~ — **Resolved (pass 16):**
   see "Loader sensor and button events" section below.
4. The descriptor format's target address field (0x10000000 vs the
   0x10010400 variant) — buffer address or type flag?
5. ~~Where is motor-busy visible?~~ — **Partially resolved:** reg 0x01
   bit 0x20 clears during engine execution (0x22→0x02) and sets on
   completion (pass 4). Interrupt EP 0x83 delivers button and sensor
   events but not a motor-done signal.

## Working method (repeatable)

```bash
# register writes in a segment:
tshark -r SEG.pcap -Y "usb.bmRequestType == 0x40 && usb.setup.bRequest == 4 && usb.setup.wValue == 0x0083" \
  -T fields -e frame.number -e usb.setup.wLength -e usb.data_fragment
# register reads (reg = wIndex >> 8):
tshark -r SEG.pcap -Y "usb.bmRequestType == 0xc0 && usb.setup.bRequest == 4" \
  -T fields -e frame.number -e usb.setup.wIndex -e usb.data_fragment
```

## Pass 4 (2026-08-30): REPLAY PoC — VERIFIED AGAINST HARDWARE

`of135i_poc.py` (pyusb, venv `.venv/`) run on the reference host with the
scanner released from the VM. Results:

- **Read format confirmed**: `0xc0/0x04/0x008e`, wIndex `(reg<<8)|0x22`
  gives a 2 B response `[value, 0x55]` — the second byte is a constant
  ack (0x55).
- **probe**: reg 0x01=0x22 (the init table value), 0x31=0xfc,
  0x32=0x95, 0x35=0xbb in the post-VM state.
- **init**: the 116-pair table + the AFE sequence (51/5d/5e) written;
  readback exact for 0x03/0x05/0x06/0x1e/0xb9. Reg 0x31: wrote 0x80,
  read 0xfe (=0x7e|0x80) — the low bits are hardware/driver managed,
  matching the init capture's `31 7e`/`31 fe`. Not a read error.
- **home** (0x30, FEEDL=1): inaudible, reg 0x01 unchanged at 0x22 —
  no motor-busy bit identified in 0x01 yet (open question 5).
- **eject** (0x18, FEEDL=3090, 0f=01): the magazine was physically
  ejected. Motor protocol proven.

### Button finding (2026-08-30)
The physical eject button is DEAD without a driver — the magazine could
not be ejected with the button while no ScanApi/PoC process held the
device, but the PoC's eject command worked immediately. Conclusion: the
buttons are handled by the driver (polling of the ButtonID registers /
interrupt EP 0x83), not autonomously by firmware. Requirement for a
future Linux driver: button polling. Must be included in the Hamrick
material.

### Loader state without a driver (2026-08-30)
A cassette inserted without a driver is NOT pulled in (the autoloader
is driver-managed). Blind home/eject via the PoC does not recover from
an undefined mechanical state — **a power cycle is the safe reset**:
firmware runs its own transport init at power-on and ejected the
cassette. A future driver must handle insertion events
(LoaderSensorReg/LoaderInterruptReg + interrupt EP) for the autoloader
to work.

## Pass 5 (2026-08-30): IMAGE FORMAT CRACKED + replay tooling built

**Image format** (verified by decoding segment 03's captured image data
into a recognizable photo, `decoded-frame1-positive-preview.png`):
- Pixel-interleaved RGB, 16-bit little-endian, straight up — no planar
  split, no visible stagger correction needed.
- 3762 px/line × 5137 lines @ 3600 dpi = 26.5 × 36.2 mm.
- Line count = reg 0x26:0x27 (0x1411 = 5137). Line length 22572 B.
- Total 115,952,364 B = exactly 5137 × 22572.

**Calibration flow** (open question 2 — now mapped from the 03
sequence): dark/offset passes with AFE gain 0 and offset 0xff
(2×3072 B), white line 31104 B (=10368 px × 3 channels = PageSize),
computed gains (AFE 2-4) + offsets (AFE 5-7, 16-bit with hi byte),
2×2.89 MB shading measurement, and the driver writes back 45,856 B of
shading correction data to scanner RAM (bulk OUT, addr 0x10014000).

**Tools** (in the analysis directory):
- `compile_trace.py` — pcap segment → replayable command trace
  (JSON.gz; coalesces status polling into poll ops with target state).
  Compiled traces in `traces/`: 01-init (573 ops), 02-preview-magasin
  (3469 ops, incl. driver-managed magazine feed), 03-singel-3600
  (9540 ops, 121.8 MB bulk-in).
- `replay_trace.py` — executes a trace against the scanner (pyusb):
  cw/cr/poll/bo/bi, buffers saved per descriptor, mismatch log.
- `decode_image.py` — raw → PNG (negative/positive, normalization).

## Pass 6 (2026-08-30): FULL SCAN FLOW NATIVE ON LINUX — GOAL REACHED

Hardware replay on the reference host (scanner disconnected from the VM, power
cycled, magazine with negatives loaded):

- `of135i_poc.py init` (base register table) replaces the 01-init
  trace (that trace contains enumeration debris; unnecessary — 03
  rewrites the config anyway).
- Replay 02-preview: 100 s, 24 MB, 38 benign mismatches (status bits;
  cassette already inserted). The magazine WAS FED IN and the preview
  sweep produced real images of the strip (line period 5184 u16 =
  1728 px RGB16).
- Replay 03-scan: complete — 223×519,156 B = 115,771,788 B exactly,
  0 bulk timeouts. Decoded into a full photo (frame 1), saved as
  `replay-frame1-fullres-positive.png` + `replay-frame1-raw.bin`.

Quality note: the calibration values are replayed from the previous
day's session (AFE gains/offsets + shading data) — works, but a real
driver needs its own calibration computed from the measurement passes
for optimal image quality.

Publication rules: pcaps and decoded images are PRIVATE (personal
photos). Plustek's ini/plist/framework must not be published — derived
constants in our own code are fine (interoperability).

**Architecture decision (2026-08-30):** the driver is a middle layer
that delivers calibrated raw data (16-bit RGB); image processing
(negative inversion, orange mask, color) belongs in the application
layer (VueScan, darktable, digiKam). Same model as SANE
backend/frontend. All comments and documentation in this project are
in English (GitHub publication ahead).

## Pass 7 (2026-08-30): segment 02 motor map (loader + preview)

Motor executions in the 02-preview trace (op indices in
`traces/02-preview-magasin.trace.json.gz`):

- op 27→43: mode `02=0x18`, FEEDL=0x1a22 (6690) → run. **Magazine
  feed-in** (~23.6 mm; same FEEDL as init frame 270 — the load op).
- op 46→56: mode `02=0x1c`, FEEDL=0x011742 (71490) → run. Full-strip
  **preview sweep**; data arrives as 42 × 518,400 B chunks
  (line = 5184 u16 = 1728 px RGB16).
- mode `02=0x78`: appears around loader events (op 103, 2160) with
  FEEDL=1 — loader-specific mode (sensor-gated?), plus small
  mode-0x00 FEEDL=1 pulses = sensor adjustment.
- op 1010: mode 0x18 FEEDL=0x190e (6414) → run; op 1037: home 0x30.
- op 2233: mode 0x18 FEEDL=0x430e (17166) → run; op 2260: home —
  likely the mid-segment magazine reload the capture contains.

For `Scanner.load()`: watch loader sensor (ini: LoaderSensorReg=
0x101,0x08; LoaderInterruptReg=0x32,0x01), then feed mode 0x18
FEEDL≈0x1a22, home. To be refined when wiring device.py.

## Pass 8 (2026-08-30 afternoon): M2 hardware bring-up findings

- **Motor/engine busy bit FOUND (open question 5 resolved)**: bit 0x20
  of reg 0x01 clears while the scan/motor engine executes (0x22 → 0x02
  observed during homing) and sets again on completion. A driver can
  wait on this instead of mimicking captured poll timing.
- **Session state matters**: after a VM/vendor-driver session the
  scanner keeps its register state; a driver must program the full
  base init table + AFE base at open (of135i_poc-style), not just the
  pre-scan phases, or calibration runs in an undefined state.
- **Canonical start position**: every captured flow starts from a homed
  transport. A firmware-side magazine feed parks elsewhere → home
  before scanning.
- **Slimmed-down phase execution is NOT sufficient**: executing only
  the register batches + poll subset yields saturated white cal and
  wrong shading levels, while the verbatim replayer (full op stream:
  all single reads, exact ordering, captured dt pacing) reproduces
  capture-identical calibration levels on the same night/film. Some of
  the ~900 "status" reads and/or the pacing carry required state
  transitions (lamp settling is the prime suspect). Driver decision:
  phases carry the full op stream; the executor uses replayer
  semantics + the real engine-busy wait. Isolating WHICH ops matter is
  future work (bisection), not needed for correctness.

## Pass 9 (2026-08-30): SECOND SHADING UPLOAD DECODED — M2 complete

Root cause of the all-zero images from the driver's own calibration:
the vendor flow uploads shading TWICE, and upload #2 was being built
with upload #1's recipe (white means as offsets → the scanner
subtracted away the whole signal).

**Upload #2 format** (frames 2499-2505, 46080 B wire = 45856 B data +
USB 512-padding; same block format as upload #1):
- offset field = IDENTICAL to upload #1 (the dark map, 100% equal)
- gain field = per-pixel white uniformity:
  **gain = T_c × 0x4000 / (white_mean − offset)**, per-channel targets
  T = (81752, 83490, 87083); reproduces the vendor table with
  cv 0.0003-0.0004 (our implementation: offsets ±7, gains ±37 ≈ 0.03%).

**Other execution lessons (full-stream driver bring-up):**
- The engine-idle wait (reg 0x01 bit 0x20) must NOT be applied inside
  the trace stream: the trace's own polls carry the timing, and during
  the image pass the scanner streams while bulk reads drain it —
  waiting for idle first overflows the buffer and yields stale RAM.
  Keep the wait only for out-of-trace motor moves (home/eject).
- Verified end-to-end 2026-08-30: `of135i scan --frame 1` produces a
  clean, correctly calibrated 3600 dpi image with ALL calibration
  computed from live measurements (gains 0x2f/0x21/0x28 vs vendor's
  0x2e/0x21/0x29 on the same hardware).

## Pass 10 (2026-08-30): color pipeline — learned LUT against vendor rendering

- **Orientation**: the raw sensor image is MIRRORED relative to vendor
  output (vendor ini `HorizontalMirror=1`) and rotated; vendor-matching
  orientation = rot270 + horizontal mirror. Applied by the CLI's
  `--positive` path.
- **Color rendering**: fitted per-channel LUTs (raw u16 → display u8)
  against the vendor app's (QuickScan) rendering of the SAME frame:
  1:1 scale (both 3600 dpi), alignment by NCC search (best offset
  NCC 0.952), then quantile-binned median mapping, monotone-enforced.
  Captures inversion + orange mask + tone curve in one mapping;
  visually indistinguishable from the vendor rendering. Shipped as
  `driver/of135i/data/negative-color-lut.npy` (tone curves only, no
  image content); `image.to_positive()` uses it when present, generic
  density inversion as fallback. Fitting tooling lives in session
  history / cal-data (fit-inputs, align.npz).
- Serious color work remains app-layer (darktable etc.) — this is the
  everyday convenience path.
- **Retired 2026-09-05.** The LUT was fitted on ONE frame of one film
  and baked in its mask and exposure: on another strip (Test 19, 1980s/
  90s negatives) it rendered R/G ≈ 1.25 against the vendor's ≈ 0.92,
  a strong red cast, with identical highlight values in every frame
  where the vendor app balances per frame. `to_positive()` is now the
  per-frame density inversion only (base from the 99.8th percentile,
  black/white points per channel), a preview that adapts to the film
  instead of matching one reference. The driver's product is the raw
  linear negative; interpretation is the application's job.

### Channel alignment (pass 10 addendum, 2026-08-30)
The raw image has the color channels offset along the scan axis:
R lags G by 12 lines and B leads G by 12 lines at 3600 dpi (= vendor
ini LineSpace=-24 at the 7200 dpi base; measured empirically, residual
0 with corr 0.94-0.98 after correction). Without correction: strong
RGB fringing ("double exposure" look), dust specks appear as three
colored blobs. No even/odd pixel stagger at 3600 dpi (StaggeredLine
applies at 7200). Implemented as image.align_channels(dpi), applied by
the CLI after assemble. Remaining cosmetic gap vs vendor apps: IR
dust removal (not yet implemented).

## Pass 11 (2026-08-30): frame selection verified + IR data structure

- **Frame selection VERIFIED on hardware**: `scan --frame 2` (FEEDL
  17503) and `--frame 4` (FEEDL 39023) returned the correct motifs on
  a 4-frame strip (user-confirmed against known frame contents). The
  FEEDL formula 6743 + (n−1)×10760 holds across the strip.
- **IR scan data structure** (analysis of segment 04, details in
  cal-data/ir/ir-analysis.md): visible and IR are captured as
  ALTERNATING LINES — even index IR (R≈G≈B, flat + dust specks), odd
  index visible. Line width 5184 px (31104 B, raw sensor width; the
  non-IR scan windows to 3762 px). 659 chunks × 497664 B = 16
  lines/chunk = 10544 lines exactly (5272 + 5272). A 660th descriptor
  is issued but cancelled by the vendor driver. Open question: why the
  IR mode scans at full sensor width while plain mode windows.

## Pass 12 (2026-08-30): IR MODE WORKING — dual-light scanning verified

`scan --ir` verified on hardware: visible pass with correct orange-mask
channel separation, IR pass at mean ~50k = a near-uniform bright field
where ONLY dust and scratches are visible (image dyes transparent to
IR). Three findings on the way:

1. **IR-mode initialization matters**: trace 04's own PREP/AFE_BASE
   phases carry the IR-LED setup. Running only the plain (trace 03)
   prep gives an IR pass ~7x too dark with residual image structure.
   `initialize(ir=True)` runs the IR phase set.
2. **Dual shading tables**: IR mode calibrates BOTH light sources —
   256-line alternating dark + white measurements, two uploads per
   pass (0x10014000 = visible, 0x10034000 = IR), 63,192 B each
   (15,552 pairs = full 5184-px sensor width × RGB). Upload-2 gain
   targets derived from the vendor payloads:
   visible T=(53928, 74096, 61728), IR T=(100287, 72574, 87480)
   (gain = T×0x4000/(white−offset), cv 0.034-0.043).
3. IR mode scans at full sensor width (5184) with alternating
   visible/IR lines; frame-1 FEEDL=6746 (vs 6743 in plain mode).

## Pass 13 (2026-08-30 evening): THE LOAD PROTOCOL — scan-refusal root cause

Symptom: scans from a self-loaded magazine ran the motor but never
streamed image data (bulk-in timeout), plain and IR alike, while the
identical driver code worked on a vendor-loaded magazine.

Root cause, established with a targeted capture of the vendor app's
insert flow: loading is a three-stage, sensor-gated protocol, and a
bare mode-0x18 feed (our first loader) establishes none of the state:

1. **The user must push the cassette in** — the vendor driver idles
   until the loader sensor fires (reg 0x32 flips 0x1f→0x5b in the
   vendor session's register state; the driver acks with 0x32=0x1d).
   At app start the vendor also probes with feed+eject (the "jog").
2. **Then**: feed (0x18, FEEDL 0x1a22, speed regs 0x7d-0x7f + two
   slope tables — a naked register poke without them stalls the motor
   with a grinding noise), slow prescan traverse (0x1c, FEEDL 71490),
   six loader pulses (0x78, FEEDL 1), and draining the ~16 MB preview
   the traverse produced.
3. Only after this does the scan engine stream data.

Implemented as a verbatim replay (load_magazine.py, ops 790-3280 of
the load-only capture trace) with user-confirmed start. OPEN: reading
the loader sensor in OUR register state (0x32 reads 0x9d raw / 0x1d
with sensor-prep writes, and never changes on insertion — the real
sensor is likely 16-bit reg 0x101 bit 0x08 per the vendor config,
i.e. open question 1). Verified end-to-end: full IR scan with all-own
calibration and processing produced a clean final image immediately
after this load.

## Pass 14 (2026-09-02): INTER-FRAME SEQUENCE — batch root-cause analysis (offline)

Source: `captures/20260829-silverfast-ramval.pcap` compiled with
`tools/compile_trace.py` (28,086 ops). SilverFast scans frames 3, 4, 1
IN SEQUENCE without ejecting — the vendor reference for what a driver
must do between two frames. Pure offline analysis; no hardware touched.

**Correction to pass 3/4: mode 0x30 is the SCAN PASS, not a homing
command.** The batch `1c=00 02=30 3d/3e/3f=1 7d-7f 8a-92 ae/af ac/ad
0d=07 28-2b 25-27=<line count> 05=40` + `01=23` + `0f=01` is exactly
the batch that starts image streaming (tables.SCAN op 14, where the
line count is injected). FEEDL=1 there means one motor step per line.
"Homing after each scan" in pass 3 was this scan pass misread. The
lone `02=30` inside PARK is a plain mode-register write with no
execute pulse.

**There is NO standalone homing command anywhere in the vendor flow.**
Positioning is one mode-0x18 batch with the absolute FEEDL, issued from
wherever the carriage currently is, forwards or backwards:

| move | from | FEEDL | busy-poll duration |
|---|---|---|---|
| frame 3 | home (after load) | 28052 | 5.9 s |
| frame 4 | end of frame 3 | 38828 | 8.1 s |
| frame 1 | end of frame 4 (backwards) | 6548 | 1.6 s |

The firmware resolves the move itself (home sensor and/or tracked
position). Our POSITION phase is this batch verbatim (speed regs
0x7d-0x7f, two slope tables, `0f=01`), so it is valid from any start
position.

**The vendor inter-frame sequence (identical between 3→4 and 4→1):**

1. Scan pass ends → buffer drain (5 × 521,856 B + remainder) →
   PARK: `wv=0x8d`, `03=30`, `03=20`, `01=22`, `15=80`, `02=30`,
   `03=10`, `03=00` (lamp off), two `wv=0x8b` writes, `32=81`, `35=bb`.
   Byte-for-byte our tables.PARK. The `0x8b` payloads differ per pass
   (`16000100`/`80ff` here vs `0c000100`/`e0ff` in trace 03): they are
   the vendor's scan counter, not a park setting, and the driver no
   longer sends them (see "The scan counter in the serial flash" below).
2. Idle loop (`36=fc 3a=00 36=fc 33=0e 32=8d` + read 0x32) until the
   user starts the next frame.
3. Re-init: `32=8f`, read 0x01, ENDACCESS 16/19, `03=20`/`03=30`
   twice, read 0x01, `31=fe`, ENDACCESS 16/19 (= our PREP, which has
   the 03 toggle once) → the full base register table incl. `03=30`
   (lamp on) + AFE base regs (= our AFE_BASE table; only 0x3b/0x3c
   differ, 02/00 vs 00/01, a SilverFast-vs-QuickScan scan parameter,
   not an inter-frame thing) → ~1.25 s of reads of 0x01 (0x22 → 0xdc,
   as in our AFE_BASE poll) → `03=20`, `03=30` → exposure block
   0xd0-0xf8.
4. Calibration — frames 3 and 1 run the full dark/white/gain/shading
   flow; **frame 4 skips it entirely** and just rewrites the AFE gain/
   offset codes from frame 3 (`2e/22/29`) before positioning. Shading
   data in scanner RAM survives PARK. Calibration per frame is a
   driver policy, not a hardware requirement.
5. Position (mode 0x18, absolute FEEDL) → scan pass (mode 0x30) →
   drain → PARK. No motor command other than these two.

The vendor does NOT rewrite the power-on table (tables_base.
BASE_INIT_PAIRS) between frames; that table only appears at device
open (01-init).

**Diff against our `--frames` loop (cli.py + device.py.scan()):**

1. **`Scanner.home()` before calibration has no vendor counterpart.**
   It executes mode 0x30 with FEEDL=1 — i.e. a scan pass — with
   whatever regs 0x25-0x27/0x0d hold at the time. After frame 1's
   SCAN those are still the frame's line count (5137) and 0d=07, and
   PARK does not reset them, so frame 2's "home" is a full-length
   engine run that leaves undrained data in the buffer before the
   dark/white calibration reads. On frame 1 the same call is harmless
   only because the preceding load/preview flow leaves 0x25-0x27 = 1.
   The observed frame-2 symptom (gain codes 0x3f = the white
   measurement read as dark) is consistent with the calibration
   reading that stale buffer, but this is the diff, not a hardware-
   verified cause.
2. `initialize()` per frame writes BASE_INIT_PAIRS (power-on table:
   02=78, 3b/3c=ff, 7e/7f=15/7c, 32=1f, 33=8e ...) before PREP/
   AFE_BASE. Every one of those registers is rewritten by the
   AFE_BASE table 0.1 s later, so the end state matches the vendor's,
   but the vendor never issues these transient values between frames.
   Lower-ranked candidate for the grinding noise in the init-per-frame
   attempt (2026-09-01); the extra 0x30 execute (item 1) ran in that
   attempt too.
3. Our PREP toggles `03=20/30` once, the vendor twice, and the vendor
   precedes PREP with `32=8f` from its idle loop. Cosmetic.

**Implication for the driver (next iteration, needs hardware):** drop
the home() call from scan() (or reduce it to what the vendor does:
nothing), keep initialize() per frame but without BASE_INIT_PAIRS, and
let POSITION move the carriage from wherever the previous frame left
it. Optionally reuse calibration across frames as SilverFast does.

### Pass 14 addendum (2026-09-02): batch VERIFIED on hardware, eject fixed

- `scan --frames 1-2` and then `--frames 1-4 --eject` with the pass-14
  changes (no home() before calibration, power-on table once per
  session): all frames calibrated normally (gain codes 0x2e-0x2f/0x21/
  0x28 on every frame, vs 0x3f on frame 2 the day before), four clean,
  distinct images. Batch scanning works.
- **Eject stalled** with a grinding noise after the 4-frame batch and
  left the magazine locked (power cycle recovered it: the firmware's
  power-on transport init ejected the cassette). Cause, from the
  capture: the vendor's eject is `33=8e`, `32=8f`, `09=08`, batch
  `02=18 ae=00 af=ff 3d/3e/3f=3090`, **the positioning slope table
  uploaded to 0x1000c000 and 0x10010000**, `0f=01`, busy-poll, `09=00`.
  Our _motor_run() skipped the two table uploads. It worked on earlier
  days only because a positioning move had left the same table in RAM;
  after a scan pass (which uploads its own table to other addresses
  and streams through the buffer) it was gone. _motor_run() now
  uploads the tables.
- **Re-test with the tables (load_magazine.py, then `eject`, same
  session): STILL STALLS.** Feed-in, a short reverse move, then a
  short harsh motor sound; the button went orange (firmware: ejected)
  but the magazine was mechanically stuck. Registers read healthy
  afterwards (0x01=0x22). Power cycle alone did not free it either
  time; QuickScan's init in the VM did. So the slope tables were not
  the (only) missing piece. Facts to work from: both stalls happened
  with the carriage at a position the vendor never ejected from
  (after a 4-frame batch at frame 4; right after a load at home),
  while the ramval eject ran after a frame-1 scan + PARK, and the
  06-eject segment after a single scan. Mode 0x18 is absolute (pass
  14), so FEEDL 3090 is a target position, not a distance — from the
  loaded/home position that may be a move INTO the film path.
- **Resolution (offline, same day): the vendor has TWO eject variants
  and we had copied the wrong one for our situation.**
  - Post-scan eject (06-eject, ramval end): `09=08`, batch
    `02=18 ae/af FEEDL=3090`, positioning slope table (f5d7...), fast
    speed regs left over from the scan flow (7e/7f=36/b0), `0f=01`.
  - Loaded-magazine eject — the vendor app's start-up "jog" (feed 6690,
    then eject 3090; load-only capture ops 100-169, ramval ops 736-758,
    26 identical occurrences): `32=<ack>`, `09=08`, batch
    `1c=00 02=18 FEEDL=3090 7d=00 7e=75 7f=30 8a-92=00 ae=00 af=ff`, a
    DIFFERENT 512 B slope table (c7e5ef43...) to 0x1000c000 and
    0x10010000, `0f=01`, busy-poll (~0.9 s), `09=00`. Slower speed
    profile, and the same table/profile the magazine feed itself uses.
    This is what freed the stuck magazine three times today (vendor
    init in the VM). Now shipped as tables_base.SLOPE_TABLE_LOADER +
    LOADER_SPEED_PAIRS and Scanner.eject(); wire sequence verified
    byte-identical against the capture offline.
- Also corrected the positioning model: the busy-poll durations of the
  three ramval positioning moves (28052: 5.9 s, 38828: 8.1 s,
  6548: 1.6 s) scale linearly with FEEDL, i.e. every move starts from
  the same place. Together with frame 1 being scanned after frame 4
  with a plain forward feed, this means the transport is back at home
  after each scan pass (firmware-side; no command for it in the
  capture). "Absolute FEEDL" in practice = relative feed from home.

### Pass 14 addendum 2 (2026-09-02, afternoon): EJECT SOLVED — it is the start state

Targeted capture `20260902-vendor-eject-from-loaded.pcap` (usbmon on
the Linux host while the vendor app ran in the VM): app init (jog:
feed 6690, feed 6690, eject 3090), then a user insert -> the vendor's
load = `32=1d` ack, feed 6690, prescan traverse 71490 (loader speed
profile + loader slope table), then ONLY its idle loop (`32=05` acks),
then the physical eject button -> the same 3090 eject batch as above.
No loader pulses, no calibration pulses, no preview pass.

So the 2026-08-30 "load-only" capture that load_magazine.py replayed
(ops 790-3280) was the vendor's load PLUS its preview preparation (six
mode-0x78 pulses, calibration pulses) minus the preview pass. All
three stalled ejects were issued from that end state, which the vendor
never ejects from. The eject batch itself was never the problem: the
loaded-state variant is byte-identical to ours.

Verified on hardware, same day:
- load (feed + traverse only) -> eject: magazine out, orange button.
- load -> `scan --frame 1 --eject`: correct frame, normal calibration
  (gains 0x2f/0x21/0x28), eject completed in <1 s, registers healthy
  (0x01=0x22) afterwards.

Completion poll for the eject: the vendor reads a status word via
wValue 0x018e / wIndex 0x0122 (NOT the 0x008e register read) and
continues at 0xf8 after 0xd9 -> 0xf9 (~0.9 s). The 0x008e reg-0x01
engine bit does not set after an eject (0x02 for 90 s on a successful
eject), so eject() now polls the 0x018e word for (v & 0x21) == 0x20.
Open: what the 0x018e read space is (it also carries the 0xdc/0xec
values the calibration polls wait for).

load_magazine.py now defaults to the feed+traverse flow (`--full` keeps
the old one for reference).

### Pass 15 (2026-09-02, evening): cold-start init SOLVED — motor homing from power-on

**Problem:** after a fresh power cycle (reg 0x01=0x00, 0x32=0xc2), our
init assumed an already-homed scanner (0x01=0x22, 0x32=0x1f). Every
successful run up to this point required vendor-software pre-init in a
Windows VM.

**Source:** vendor cold-start sequence from USB capture `01-init.pcap`
(segment from session 1, captured directly after power-on).

**Vendor's cold-start structure** (573 ops total):

1. GL chip handshake: read 0x008a at wIndex=0x26fe (chip ID, returns
   0x01), write 0x008b at same wIndex.
2. Status word (0x018e) poll: initial 0x4855, settles to 0xf055.
3. Cold register table: 125 pairs, same as BASE_INIT_PAIRS except 5
   value differences (0x7e=0x75, 0x7f=0x30 = loader motor speed;
   0x4f=0x63 vs 0x03; 0x3b=0x00, 0x3c=0x00 vs 0xff) plus 9 extra regs
   0x8a-0x92 (motor slope params, 0x91=0x2a, 0x92=0xf8). Shipped as
   `COLD_INIT_PAIRS` in tables_base.py.
4. end_access(0x8c, 16), end_access(0x8c, 19).
5. AFE access enable (0x0b=0x64, 0x13=0x0f, 0x0b=0x6c), EEPROM read
   (3 B: c84013; 19 B: mostly ff), AFE reset (0x03 toggle 0x10->0x00),
   AFE base values (regs 0-7 via SPI). What is called "EEPROM" here and
   in the cold start's log line is the serial flash area described in
   the next paragraph.
6. Interrupt/sensor register toggle: reg 0x31 bit 0x80 clear then set.
7. Motor homing: 3 rounds x 3 moves each (9 GO commands total; vendor
   capture shows 10 -- an extra short move between rounds 2->3 which
   we omit). Each round: pre-move sensor prep (0x32 bit manipulation,
   0x36=0xfc, 0x33=0x8e), then:
   - Move 1: feed 6690 = 0x1a22 (0x3e=0x1a, 0x3f=0x22; earlier notes said 8730 = the same bytes read backwards), loader slope table to
     0x1000c000 + 0x10010000, GO, poll ~1.6 s
   - Resync: 0x09=0x00, 0x35 bit 0x40 clear (0xfb->0xbb), 0x32 bit 1
     dance
   - Move 2: same feed 6690, full 19-reg speed profile rewrite
   - Move 3: eject 3090 = 0x0c12 (0x3e=0x0c, 0x3f=0x12; earlier: 4620), poll ~0.9 s
   - Settle: motor disable, poll 0x35/0x32 alternating until 0xbb/0x1f
     (~30 iterations)
   Between rounds: full register table + AFE sequence rewritten.
8. End state: 0x01=0x22, 0x35=0xbb -- scanner homed, ready for
   magazine load + scan.

**Implementation:** `Scanner.cold_init()` in device.py. Auto-detected
by `initialize()`: reads reg 0x01, calls `cold_init()` when value is
0x00 (fresh power-on, never initialized).

**Hardware-verified 2026-09-02:** power cycle -> cold_init() ->
load_magazine -> scan frame 1 with IR + dust removal -> correct TIFF
output -> eject. No VM init needed. Button went orange (ready) after
eject.

**Known deviations from vendor capture:**
(a) 9 homing moves instead of 10 (missing extra short move between
rounds 2-3 -- scanner homes correctly regardless);
(b) LOADER_SPEED_PAIRS writes 0x91=0x00/0x92=0x00 in move 2's
speed-profile rewrite where the vendor's rounds 1-2 use
0x91=0x2a/0x92=0xf8 (COLD_INIT_PAIRS sets them at round start; no
observed impact);
(c) several poll timeouts on status word (0xf055 vs expected 0xf855)
and settle register (0x32=0x5d vs 0x1f) during the no-magazine cold
test -- the subsequent with-magazine scan succeeded regardless.

## Pass 16 (2026-09-02): LOADER SENSOR + BUTTON EVENTS — hardware-verified

### Extended register addressing (GL124/GL126)

Registers above 0xFF use the same control transfer as normal reads but
with wValue bit 0x100 set. For reading reg N (N > 0xFF):

    bmRequestType = 0xC0 (IN)
    bRequest      = 0x04
    wValue        = 0x018E (= 0x008E | 0x100)
    wIndex        = ((N & 0xFF) << 8) | 0x22
    wLength       = 2
    reply         = [value, 0x55]

For writing: wValue = 0x0183 (= 0x0083 | 0x100), data = [N & 0xFF, value].

This is the same scheme SANE's GL124 backend uses
(`scanner_interface_usb.cpp`). Our `read_status()` / `read_status_word()`
already read reg 0x101 via this path (wValue=0x018E, wIndex=0x0122).
Generalised as `read_ext_reg(reg)` in usbio.py.

### The scan counter in the serial flash (wValue 0x8b / 0x8a)

At every start of the recorded vendor programs: `0x8b` requests at
wIndex 0x07, 0x09 and 0x0b (the last with an address) set up and address
a read; `0x8a` wIndex 0x10 returns `c8 40 13` and `0x8a` wIndex 0x0f
returns 64 bytes. The ID bytes read as a JEDEC ID of a 4 Mbit serial NOR
flash (inference from the standard ID format). The 64 bytes are
`ff` x8, then `00` bytes, one partly cleared byte, then `ff`, and the
boundary only moves forward, across days and power cycles. Every pass end
in those captures writes an address (wIndex 0x0b) and two data bytes
(wIndex 0x0f) that clear exactly one more bit than the previous pass, so
this is a counter of passes, stored in the flash. How the bits get
cleared (NOR programming can only clear) is inference, and what the
vendor software uses the count for is not known.

PARK in this project's tables carries two such writes as captured. They
are not sent: a captured payload is a stale count. Hardware run without
them: test-log Test 128. The cold start's `0x8b` setup requests and `0x8a`
reads are still sent (they write no data); its "EEPROM data" log line is
this same area, the ID bytes and the start of the 64 bytes.

What the writes are was pointed out by the protocol notes of
[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135)
(MIT) and then checked against this project's own captures; the same
source covers the register meanings under pass 17 below. Facts only were
taken, no code.

### Loader sensor (reg 0x101 bit 0x08)

Vendor config: `LoaderSensorReg=0x101,0x08`.

| State              | reg 0x101 | bit 0x08 |
|--------------------|-----------|----------|
| No magazine        | 0xe0      | 0        |
| Magazine at stop   | 0xe8      | 1        |
| After eject        | 0xe0      | 0        |

Hardware-verified 2026-09-02. Polarity: bit set = magazine physically
present in the slot.

Reg 0x32 also reflects magazine state (0xdb without, 0x9f with magazine)
but with many co-varying bits. The vendor config names it
`LoaderInterruptReg=0x32,0x01` (bit 0). Bits 3-4 (0x18) of reg 0x32
are sensor-dependent and must be masked in trace-replay polls to avoid
timeouts.

### Reg 0x101 bit map (GL126, partial)

Read from this project's own captures (see "Line-buffer ranges, reg 0x101
and MAXWD" under pass 17 for the source). The names are the public GL84x
status-register names, whose layout the observed values fit.

| Bit  | Mask | Name (GL84x) | Observed (GL126) |
|------|------|--------------|------------------|
| 7    | 0x80 | PWRBIT       | set in idle states; not examined further |
| 6    | 0x40 | BUFEMPTY     | line buffer empty: clears while lines are buffered |
| 5    | 0x20 | FEEDFSH      | the commanded feed is complete; drops when the return starts |
| 4    | 0x10 | SCANFSH      | cleared at pass start. In the captures of the vendor's software it is set again when a pass ran to its line count (also after the start-up init and a calibration read) and not after a pass the host stopped before that. This driver's own runs do not reproduce that cleanly, so the meaning is not established: in Test 128 all four passes ran to their line count, and the park poll ended 0xe8 after the SANE backend's plain 3600 dpi pass but 0xf8 after its dual 600 dpi pass and after the Python driver's plain and dual 3600 dpi passes; the vendor's dual frame passes in the captures end 0xe8. (The first read in the next process was 0xd8 in every session of that test, so it does not show when the bit rose.) A completed park reads either 0xe8 or 0xf8, and neither value alone says a pass was interrupted |
| 3    | 0x08 | HOMESNR      | the position sensor: the **loader sensor** (above) or the transport's home sensor, selected by reg 0x32 bit 0x02 (SA-004, docs/static-analysis.md); the selection was not re-tested here |
| 2    | 0x04 | LAMPSTS      | lamp power, equal to reg 0x03 bit 0x10 (71 189 of 71 191 status reads) |
| 1    | 0x02 | FEBUSY       | never seen set |
| 0    | 0x01 | MOTORENB     | motor moving: set during every move and cleared at its end, also when no data is read, so it does not mean "data ready" |

The calibration read-back polls that this project's code calls the
data-ready polls test bit 0x01. The polls are what the captures show and
are unchanged; only the bit's name is at issue.

Upper nibble state classes (observed in status-word polls; a shorthand
for combinations of the bits above, not states of their own):
- 0x9x: busy (scanning)
- 0xDx: transitioning (motor starting/stopping)
- 0xEx: transitioning (late phase)
- 0xFx: done/idle

### Button / interrupt endpoint (EP 0x83)

The scanner has one interrupt IN endpoint (EP 0x83, 1 byte). The
vendor driver polls it in a loop; when no event is pending, the read
times out with 0 bytes. Known event codes:

| Code | Event                         | Observed in          |
|------|-------------------------------|----------------------|
| 0x48 | Eject button pressed          | 06-eject, silverfast, vendor-eject captures |
| 0x04 | Loader sensor state change    | 01-init (during homing with magazine)       |

The eject button is DEAD without a driver process holding the USB
interface — buttons are software-handled, not firmware-autonomous
(confirmed pass 4). The `of135i watch` command polls EP 0x83 and
performs an eject on 0x48 events, and on an Eject press read from reg
0x31 once that register has read at rest as measured on one unit.

Stale events can accumulate in the endpoint's queue (e.g. a 0x04 left
over from cold_init homing); the first `read_button()` drains them.

**EOVERFLOW after a driver-run load (2026-09-05).** After every magazine
load run by this driver (Tests 17-19) every read of EP 0x83 -- with a
1-, 8- or 64-byte buffer -- fails with usbfs `[Errno 75] Overflow`: the
device answers with more than its declared 1-byte packet. Never seen
before a load, and not after the vendor application's own load (doctor
2026-09-04). The state persisted through eject and 40 min of idle. The
vendor polls the endpoint continuously during its session (load-only
capture: 134 empty 1-byte completions, one 0x48); we never read it
while loading, so a backlog the device can no longer deliver in one
packet is the working hypothesis. `read_button()` raises
`InterruptOverflowError` (status/doctor report it, `watch` exits 1),
and `tools/load_magazine.py` now drains the endpoint after the jog,
the reinsert and the load, logging what it finds. Test 20 confirmed
both halves: a power cycle clears the state, and a load that drains
the endpoint does not produce it (doctor read the button normally
after the load and after the eject).

## Pass 17 — DPI register analysis (2026-09-02)

Captured four vendor scans (600, 1200, 2400, 7200 DPI) from
QuickScan 6.0 via usbmon/tcpdump. Compiled traces in `traces/`
(`20260902-vendor-<dpi>dpi.trace.json.gz`). Register diff against the
existing 3600 DPI trace reveals which registers are DPI-dependent and
which are constant.

**Correction (pass 18): the four captures are IR-mode (dual-light)
captures too — QuickScan's IR dust removal was on — so the "non-IR"
label below is wrong, and the exposure-block difference against trace
04 is a QuickScan-session difference, not an IR one. The "hardware
binning" and "2x vertical" readings below are superseded by pass 18:
the vertical line count is doubled because every physical line is
captured twice (IR pass + visible pass), and the per-dpi widths are
the plain sensor readout widths.**

### DPI-dependent registers (image scan phase)

| Register      | Role               | 600     | 1200    | 2400    | 3600*   | 7200    |
|---------------|--------------------|---------|---------|---------|---------|---------|
| 0x1d          | STEPSEL (step mode)| 0       | 0       | 1       | 1       | 2       |
| 0x2a:0x2b     | low byte of MAXWD (0x2a); 0x2b not re-checked | 12:06   | ed:02   | 7b:1f   | bc:17†  | bf:3e   |
| 0x2c:0x2d     | DPISET             | 00:c8   | 01:90   | 04:b0   | 04:b0†  | 04:b0   |
| 0x29          | high byte of MAXWD | 0x2b    | 0x2b    | 0x34    | 0x31†   | 0x3e    |
| 0x86:0x87     | (unknown)          | 14:ab   | 14:ab   | 14:ab   | 12:2f†  | 29:33   |
| 0xa5:0xab     | STEPNO             | varies  | varies  | varies  | varies  | varies  |

\* 3600 DPI values from the IR-mode capture; † may differ in non-IR.

### Sensor timing: two modes

Registers 0x52–0x57 (sensor clock phases), 0x5a–0x5b (sensor
defaults), and 0x70–0x73 only change at 7200 DPI. Below 7200, the
sensor clocking is constant.

| Register | 600–2400 DPI | 7200 DPI | Note |
|----------|-------------|----------|------|
| 0x52–0x57 | 0f 02 05 08 0a 0d | 0a 0d 0f 02 05 08 | rotated +3 |
| 0x5a, 0x5b | 0x62, 0x22 | 0x2a, 0x6a | nibble-swapped |
| 0x70–0x73 | 00 01 01 02 | 0a 0b 0b 0c | offset +0x0a |
| 0x18 (EXPDMY) | 0x00 | 0x10 | extra dummy lines |

The 7200 DPI sensor clock sequence is the 600–2400 sequence rotated
by 3 positions (0f,02,05,08,0a,0d → 0a,0d,0f,02,05,08). The 0x5a/0x5b
pair has its nibbles swapped (0x62→0x2a, 0x22→0x6a). The 0x70–0x73
group is the 600–2400 values plus a constant offset of 0x0a. These
three changes together suggest a different CCD read-out phase at
7200 DPI, consistent with a true hardware 2× oversampling of the
native 3600 DPI sensor (as opposed to interpolation).

### Pixel width per DPI (from buffer reads)

The vendor reads image data in chunks of LINCNT = 256 lines from
address 0x10000000. The large calibration-area reads (×2 each) give
the per-DPI buffer line width:

| DPI  | Buf read (bytes) | Buf read / 256 / 6 = px/line | Ratio to 600 |
|------|------------------|------------------------------|---------------|
|  600 |    1,345,536     |    876                       | 1×            |
| 1200 |    2,691,072     |  1,752                       | 2×            |
| 2400 |    8,073,216     |  5,256                       | 6×            |
| 7200 |   16,146,432     | 10,512                       | 12×           |

At 3600 DPI (existing driver) the unwindowed sensor width is 5184 px;
windowed image is 3762 px. The 2400 DPI pixel count (5256) is close
to 5184 — both read the full CCD array. The 600 and 1200 DPI counts
(876, 1752) are not simple 1/6 and 1/3 reductions of 5184 but are
exact multiples of 876, suggesting hardware pixel binning at lower
DPIs rather than full-array readout with software decimation.

### Line-buffer ranges, reg 0x101 and MAXWD

Three names in earlier versions of these notes were wrong: registers
0xe0–0xf7 were called exposure times, 0x29 lamp PWM, and several reg
0x101 bits had GL124 names that do not fit (table above). The corrections
were pointed out by the protocol notes of sasha-nordiclab/optiscan135
(MIT) and checked against this project's own captures; facts only, no
code.

**0xe0–0xf7 are six [start, end] line-buffer address ranges.** Each
range ends one below the next start, and together they fill the space up
to the top of 0x4000:

    dual-light program:  00a8 0b35 0b36 15c3 15c4 2051 2052 2adf 2ae0 356d 356e 3ffb
    plain program:       0068 0b00 0b01 1599 159a 2032 2033 2acb 2acc 3564 3565 3ffd

With S = 32 (dual) or 16 (plain), the first start is 40 + 4 S and each
range is (16384 - first) // 6 long; this holds in all 34 scan starts
checked. They change with the program, not with exposure: the one
captured pass with a four times longer line period (0x7d–0x7f = 56000
instead of 14000) has the same values.

**0x29:0x2a is MAXWD** (the public GL124 register name), a 16-bit maximum
width: 4 x segment - 1, where segment is the range length above, plus a
width term. The term is half the number of pixels read per line in the
3600, 2400 and 7200 dpi profiles and a quarter in the 600 and 1200 dpi
profiles, the pixel count being the STRPIXEL/ENDPIXEL window times
DPISET / 1200. This is exact for all twelve distinct values in this
project's tables. What selects half or quarter is not established: the
600 and 1200 dpi profiles take a quarter also where they read at DPISET
1200. It is not a lamp duty, and nothing here says that a
higher resolution gets more light.

### Total image data per DPI (4-frame strip)

| DPI  | Total bulk-in  | Repeating read size | ×count |
|------|----------------|---------------------|--------|
|  600 |     67 MB      | 515,088             |    125 |
| 1200 |    261 MB      | 504,576             |    507 |
| 2400 |  1,539 MB      | 504,576             |  3,019 |
| 7200 |  9,130 MB      | 504,576             | 18,030 |

### Trace file inventory

    20260902-vendor-600dpi.trace.json.gz    — 8,190 ops
    20260902-vendor-1200dpi.trace.json.gz   — 22,281 ops
    20260902-vendor-2400dpi.trace.json.gz   — 111,715 ops
    20260902-vendor-7200dpi.trace.json.gz   — 675,895 ops

## Pass 18 — Resolution profiles (2026-09-02, evening)

Deeper analysis of the four DPI captures, using the bulk-IN payloads
(image and calibration data) as well as the command stream. Result:
`of135i/tables_dpi{600,1200,2400,7200}.py`, compiled by
`tools/gen_tables.py`'s `compile_dual()`, and `Scanner._scan_dual()`.
Hardware-verified 2026-09-03 (docs/test-log.md, Test 5).

### The captures are dual-light (IR) captures

Every calibration buffer and the image consist of alternating lines:
even = IR pass (on film: R≈G≈B, ~52500 after correction), odd =
visible pass (a colour negative). Exactly the trace-04 structure
(ir-analysis.md): 6144 B dark reads, a 2-line white read at the full
sensor width (62208 B = 2 × 5184 px below 7200 dpi, 124416 B at 7200),
256-line shading measurements, TWO shading uploads (0x10014000 and
0x10034000), 2-line-per-position images. Whole-strip line counts:
`374 + 12004·dpi/600` alternating lines = 20 in of nominal travel ×2,
i.e. the ~254 mm magazine travel (FEEDL 71490 ≈ 252 mm) at the nominal
dpi, twice.

Measured on the image data (frame pitch by autocorrelation of the
along-strip profile): 1790 / 3578 / 7158 lines per 38.0 mm at 600 /
1200 / 2400 dpi → 2 × nominal, i.e. one IR + one visible line per
1/dpi in. Frame-window width 572 px at 600 dpi = 24.1 mm → horizontal
is nominal. So a single frame (trace 04: 10622 lines at 3600) scales
as `2·round(5311·dpi/3600)` lines.

### Widths and chunking (vendor)

| dpi  | width px | chunk B  | lines/chunk | shading upload B |
|------|----------|----------|-------------|------------------|
|  600 |    876   |  515088  |     98      |     10672        |
| 1200 |   1752   |  504576  |     48      |     21352        |
| 2400 |   5256   |  504576  |     16      |     64072        |
| 3600 |   5184   |  497664  |     16      |     63192        |
| 7200 |  10512   |  504576  |      8      |    128144        |

DPISET (0x2c:0x2d) is 200 / 400 / 1200 / 1200 / 1200: the sensor is
read at 3600 dpi for both 2400 (the app resamples) and 7200 (2× — the
sensor clock phases 0x52–0x57 rotate and 0x70–0x73 shift by 0x0a, see
pass 17). The shading upload length is `calibrate._shading_upload_len
(width)` in every case (126 payload + 2 filler pairs per 512 B block).
In these captures the filler pairs hold stale offset-like values with
gain 0 rather than zeros; no rule fits them, the 3600 flows write
zeros and work, so we keep zeros.

### Shading: which table is which, and the vendor's gain formula

Comparing the vendor's uploads with its own measurements on all five
dual-light captures (3600 included):

- upload #1 offsets at 0x10014000 = per-pixel mean of the EVEN lines
  of the shading measurement (mean |Δ| 1.4 counts); at 0x10034000 =
  mean of the ODD lines (1.2 counts). Gain 0x4000 everywhere.
- upload #2 (after the verify measurement, taken with #1 active):
  `gain = T · 0x4000 / white_mean` with NO offset subtraction,
  `T = 61440 (0xf000)` for 0x10014000 / even lines and `T = 90112
  (0x16000)` for 0x10034000 / odd lines, identical for R, G, B and for
  every dpi. Within the illuminated window this reproduces the vendor
  tables with cv 0.0003 (residual 0.07 % at p99 = the 128-line mean's
  noise); unlit pixels saturate at 0xffff.
- consistent with the image data: the IR (even) lines in the open
  area read ~60500 ≈ 61440 after correction, the visible (odd) lines
  saturate (90112 > 65535).

The driver's IR path had paired the tables the other way round
(table at 0x10014000 built from the odd lines, and vice versa) with
per-channel targets fitted under that pairing (cv 0.034–0.043). Fixed
in `_scan_dual()`/`calibrate.shading_table2_dual()` for 3600 as well —
mean levels are unchanged (the old targets encoded the even/odd white
ratio), the per-pixel correction now uses the right line subset.
Needs a hardware re-check of the 3600 dpi IR output.

### Colour-line stagger in dual-light mode

Cross-correlating the R/B vs G edge profiles of the de-interleaved
visible lines: shift = 2 / 4 / 8 lines at 600 / 1200 / 2400 dpi, i.e.
the full `24·dpi/7200` of a plain scan — the visible array has the
nominal line density (one visible line per physical line). The CLI
had halved the shift in IR mode (6 instead of 12 at 3600); fixed.

### Pixel-row stagger at 7200 dpi (2026-12-23)

A 7200 dpi line is 10512 px wide because it holds two rows of 3600 dpi
pixels, half a pixel apart across the film. The rows are also 4 lines
apart along the film: what an even column shows on line y, its odd
neighbours show on line y + 4. Measured by shifting the even columns
against the mean of their odd neighbours and taking the best match:

- the vendor's own 7200 dpi capture, IR lines and visible lines alike,
  R, G and B: 4 lines wherever film or an edge is in view (15 windows;
  the mismatch falls by up to 18 times). Six windows on the dark holder
  carry no signal and give no answer.
- the driver's 7200 dpi scan and the SANE backend's: 4 lines in nine of
  nine windows each. A 3600 dpi scan of the driver: 0.

The vendor's ini names the offset (StaggeredLine); pass 10 noted that it
applies at 7200 dpi, but until 2026-12-23 the driver did not correct it,
so edges across the strip came out as a fine comb.
`image.align_pixel_rows()` now moves each row 2 lines, in opposite
directions, in both the visible and the IR image. Line counts and
geometry are unchanged. The SANE backend does the same with the core's
own pixel-stagger node (`stagger_y`, 0 and 4 lines) and so delivers 4
lines fewer at 7200 dpi; on one frame's worth of raw lines from the
vendor's capture its output equals the Python driver's byte for byte.

The external OpticFilm 135 project found the same two rows, 4 lines
apart, in that model's sensor (issue #93).

### No positioning move in the strip captures

QuickScan calibrates and then runs the scan pass (mode 0x30) straight
from the loaded position over the whole strip. The single-frame flow
therefore takes the positioning move from trace 04: the DPI position
phase = the capture's own exposure block (0a=48, d0/d1, e0–f7) +
trace 04's FEEDL batch (mode 0x18) + the capture's two position
slope-table uploads (byte-identical to tables.SLOPE_TABLE_POSITION in
every capture) + trace 04's execute/ack/poll. The DPI scan batch that
follows rewrites every motor/exposure register the FEEDL batch set.
The scan slope table is per-dpi.

### Trace alignment (compile_dual)

The DPI traces align landmark-for-landmark (control writes, bulk-OUT
runs collapsed) with trace 04 from the first AFE base write through
the end of cal_shading_verify, and again for park; the 1200 and 7200
captures start without the idle-loop lead-in (app start / mid-loop),
so their prep phase is just the two end-of-access pairs and the 0x03
writes. The base register table is dpi-dependent (0x3b/0x3c; the
sensor timing at 7200), so every profile carries its own prep/afe_base.

### Single-frame geometry per profile

`DEFAULT_LINES` = `round(2·5311·dpi/3600 / lines_per_chunk)` chunks:
600: 18 × 98 = 1764 lines (882 physical); 1200: 74 × 48 = 3552; 2400:
443 × 16 = 7088; 7200: 2656 × 8 = 21248 (1.34 GB raw). FEEDL for the
positioning move is dpi-independent (1/7200 in units; frame 1 = 6746,
pitch 10760). Lines are programmed as whole chunks and all chunks are
read, so the engine completes (the vendor's strip scans abort with
lines pending via the 0x8d end-of-access; the 3600 flows complete).

### App open with a LATCHED magazine (2026-09-07, `20260907-vendor-open-with-latched-magazine.pcap`)

Same as with a loose one: OPEN table (loader profile, 3b/3c=00, 4f=63),
jog feed 6690 / feed 6690 / eject 3090 (which ejects the latched
cassette), then on reinsert the load (32=1d, feed 6690, traverse 71490
with 02=1c), then the idle loop. The vendor never writes the base
register table at app open, and never ejects a latched magazine "in
place": the jog is the eject. Timeline in docs/test-log.md, Test 46.

### Pass 14 addendum 3 (2026-09-17): frame-4 skip-calibration rewrite — exact ops

Offline, no hardware touched. Re-examined `20260829-silverfast-ramval.pcap`
(compiled trace `~/Dokument/plustek-135i-analys/traces/20260829-silverfast-
ramval.trace.json.gz`, ops 21217-21270) to get the EXACT op list of frame
4's calibration skip mentioned in pass 14, item 4 ("just rewrites the AFE
gain/offset codes from frame 3 (2e/22/29) before positioning"). That
sentence turns out to be imprecise about "offset" — see below.
(*2026-12-24:* "gain/offset" holds: the offsets the calibration had left
in force are rewritten too, item 3; it is the dark-line offset codes
that are not.)

Between the re-init's exposure setup and the frame's POSITION batch
(mode 0x18), frame 4 issues exactly 27 control writes, in order:

1. `03=20`, `03=30` (lamp toggle).
2. `read reg 0x32` (got 0x8f) then `32=8d` — NOT a read-modify-write:
   the written byte differs from the one just read, so this is a plain
   captured constant (meaning unknown), kept verbatim — not the session-variable-value bug class
   PARK's reg-0x32 handling was fixed for (Test 23/park-completion-
   analysis.md), because nothing here *waits* for reg 0x32 to equal
   this value; it is only set.
3. Three writes to the `0x51`(register)/`0x5d`(high byte)/`0x5e`(low
   byte) triplet on AFE registers 5, 6, 7 (the offsets), values
   0x0001/0x0005/0x0000.
   *Corrected 2026-12-24* (the text here said this was a fixed
   precondition of the exposure block and not frame 3's offset): these
   are the offsets the calibration being reused had left in force. The
   last 5/6/7 writes of that calibration in the same trace (op 14568)
   are 0x0001/0x0005/0x0000, and other calibrations in the trace end on
   other values (op 2721: 0x0102/0x0005/0x0101; op 24475:
   0x0102/0x0003/0x0000). `CAL_SHADING_VERIFY` writes its own captured
   values (0x0101/0x0005/0x0001 in the plain table) unparameterised, so
   the driver's `CAL_REWRITE` now replaces these three with what that
   phase sent.
4. Three writes to the SAME triplet on channels 2, 3, 4, bank
   0x5d=0x00, values `0x2e`/`0x22`/`0x29` — byte-for-byte
   `tables.CAL_GAIN_CHECK_A`'s gain_r/g/b injection pattern. THESE are
   frame 3's real AFE gain codes.
   (*Corrected 2026-12-24:* this item called them the only per-frame data
   in the sequence; the offsets of item 3 differ between calibrations
   too.)
5. `0a=48`, then the exposure block regs `0xd0`-`0xf8`, byte-for-byte
   identical to this table's own copy of the same block in
   `CAL_SHADING_MEASURE`/`CAL_SHADING_VERIFY`.
6. One status-word read (wValue 0x018e), then POSITION.

**The dark-line offset codes are not rewritten** (heading corrected
2026-12-24; the offsets in force for the scan are, item 3). The values
the full calibration uses for its dark measurement
(`CAL_SHADING_MEASURE`'s offset_r/g/b_hi/lo injections, e.g.
0x0109/0x0109/0x010c in this capture) are never written between re-init
and POSITION on the skipped frame. Neither the gain nor the offset
register triplet is ever written by POSITION or SCAN (checked against
both tables' full op lists) — so the rewrite above is what actually
restores the AFE gain state that the re-init's own exposure defaults
(0x1c on channels 2/3/4, 0x80 on channels 5/6/7) just clobbered; it is
not cosmetic. The shading table itself survives PARK in scanner RAM
(pass 14, item 4). (*Corrected 2026-12-24:* this paragraph supposed the
table carried the calibrated offset forward instead of a register; the
offsets in force for the scan are rewritten in registers, item 3.)

Implemented as `tables.CAL_REWRITE` (of135i/tables.py, hand-added,
deliberately kept out of the `PHASES` list so `tools/gen_sane_tables.py`
never sees it — this is a Python-driver-only optimisation with no SANE
counterpart) and `Scanner._calibration_rewrite()` (of135i/device.py),
used by the new per-session calibration cache on the plain 3600 path
only. The dual/IR path is NOT covered: its own `CAL_SHADING_VERIFY`
preamble (tables_ir.py) has TWO extra ops (a `19=08` write and a live
`32` read-modify-write) not present in this plain capture, and no
SilverFast dual-light skip-calibration capture exists to confirm what a
dual rewrite should look like — reported rather than guessed, per
driver-design.md's calibration-cache section.

### Pass 14 addendum 4 (2026-09-25): next-strip load — the vendor does not repeat the jog between strips

A fresh vendor USB capture (`20260925-vendor-next-strip.pcap`, private
analysis area, not in this repo — captures never are) settles a question
the driver's own flow had left open by construction: does the vendor
repeat its app-start jog (feed 6690, feed 6690, eject 3090 — the JOG
table, addendum above) before every strip, or only once when QuickScan
opens? Setup: QuickScan opened once, one strip loaded, one 600 dpi scan,
the eject button pressed, the strip swapped by hand, the new strip
inserted to the stop, eject button pressed again — usbmon running on the
host throughout, one continuous app session.

| host time | event | motor moves on the wire |
|---|---|---|
| 09:53:45 | QuickScan opened: OPEN register table + app-start jog | feed 6690, feed 6690, eject 3090 (loader profile 7e/7f = 0x75/0x30, loader slope table) |
| 09:54:10 | first insert to the stop → LOAD | reg 0x32 ack 0x1f→0x1d, feed 6690, traverse 71490 (loader profile) |
| 09:54:46–09:55:38 | one 600 dpi scan, then PARK (0x02=0x30) | — |
| 09:56:28 | eject button | eject 3090 (short batch, scan-flow speed regs 7e/7f = 0x36/0xb0 left in place) |
| 09:57:22 | strip swapped, insert to the stop → LOAD | reg 0x32 ack 0x9f→0x9d, feed 6690, traverse 71490 — **no jog, no OPEN table, no base register table** |
| 09:57:56 | eject button | eject 3090 |

Three things this settles:

1. **The app-open jog runs once per app session, not once per strip.**
   The second LOAD (09:57:22) is preceded by nothing but the eject at
   09:56:28 — no jog, no OPEN replay. It is the LOAD table again, full
   stop.
2. **The second LOAD ran with the wrong-for-a-fresh-load speed
   registers, and still worked.** The vendor never rewrote 0x7e/0x7f
   (the loader motor profile) or the slope table back from the scan
   pass's values before this LOAD; it ran with the SCAN flow's speed
   regs (0x36/0xb0) and whatever slope table the scan/eject left in
   scanner RAM, not the loader profile the jog would have set up. It
   latched normally regardless — the owner heard the same motor sound
   as on the first load, and no stall.
3. **Reg 0x32's ack write is read-modify-write, not a constant.** Both
   LOADs write `0x32 = (read & ~0x02)` — the same clear-bit-0x02 ack the
   jog and the eject use (`Scanner.jog_magazine()`/`eject()` already do
   it as a read-modify-write): 0x1f→0x1d fresh (matches
   `tables_load.LOAD`'s captured literal, since that capture's reg 0x32
   read 0x1f), 0x9f→0x9d after a scan+eject (bits 0x80 and 0x10, set by
   the scan flow, are preserved). A literal 0x1d, as `tables_load.LOAD`
   carries today, is only byte-correct when the pre-write read is 0x1f;
   after a scan it would also clear 0x80 — effect unknown, never
   captured.

**Driver consequence:** `of135i load --next-strip` (of135i/loadflow.py,
`_run_next_strip`) runs `Scanner.initialize(prep=False)` (replays
`tables_load.OPEN` — our own loader-profile register context, the same
one the jog path already uses and the one hardware-verified 7/7 from the
post-jog position) followed directly by `Scanner.load_magazine()` — no
jog, no reinsert prompt. This is a deliberate choice, not a literal
replay of the vendor's post-scan variant: the vendor's own
"whatever-the-scan-left-behind" speed-register state is exactly what
stalled the driver's OTHER eject variant twice in the past
(`Scanner.eject()`'s docstring, 2026-09-02) when issued against
leftover scan-flow state, so `--next-strip` uses the table our own
hardware testing has already covered rather than the vendor's
undocumented-until-now fallback. Test 89 (2026-09-25) engaged on the
first poll with this table (reg 0x32 read 0xbf beforehand); should a
later `--next-strip` fail to engage, the vendor's own post-scan variant
— OPEN skipped, loader profile NOT rewritten, LOAD run on top of
whatever the prior scan left — is the documented fallback to try next.

The reg 0x32 read-modify-write is NOT implemented: `tables_load.LOAD` is
auto-generated (`tools/gen_load_table.py`) as a flat, byte-literal op
list with no support for emitting a computed injection point, and the
generator would silently discard a hand-added one on the next
regeneration. `of135i/device.py`'s `Scanner.load_magazine()` carries a
TODO at the call site; `tables_load.LOAD` stays byte-identical (the
constant `0x1d`) until the generator is extended to support it.
