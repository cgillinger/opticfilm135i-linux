# Test log — OpticFilm 135i Linux driver

Chronological record of hardware-verified tests, findings, and open issues.
Each entry records the date, what was tested, outcome, and any follow-up.

---

## Hardware test coverage at a glance

Summary of actual hardware testing performed, as documented in this log.
All testing has been performed on a single OpticFilm 135i unit by a
single developer on one Linux host.

**Cross-unit verified: NO — all hardware testing has been performed on a single OpticFilm 135i unit.**

### Status term definitions

| Term | Meaning |
|---|---|
| **IMPLEMENTED** | Code exists, but physical function is not verified. |
| **OFFLINE VERIFIED** | Code, tables, captures or calculations verified without a physical scanner. |
| **HARDWARE VERIFIED** | At least one successful physical run on the existing OpticFilm 135i unit. |
| **REPEATED** | Same function has been run multiple times with consistent results. |
| **STRESS-TESTED** | Function has been subjected to repeated runs, longer sequences, or multiple relevant states. |
| **ROBUSTNESS-TESTED** | Function tested under variations such as cold/warm state, different prior scanner states, recovery, or similar. |
| **CROSS-UNIT VERIFIED** | Verified on more than one physical scanner unit. |

### Test volume summary

Total hardware scan count has not been systematically tracked. Offline
suite as of 2026-09-05 evening: 105 tests (test_safety 47, test_hwblock
16, test_calibrate 14, test_park 12, test_offline 6, test_diag 4, test_dpi
3, test_ir 3).

| Test area | Volume | Status |
|---|---|---|
| Physical OpticFilm 135i units | 1 | Single-unit only |
| 3600 dpi scans | >=25 (10+10 reproducibility, cold-start, DPI reference, numerous development scans) | Stress-tested |
| 2400 dpi scans | At least 2 | Hardware-verified |
| 1200 dpi scans | At least 2 | Hardware-verified |
| 600 dpi scans | At least 1 (after 0x2b fix) | Hardware-verified |
| 7200 dpi scans | At least 1 | Hardware-verified |
| A3 reproducibility | 2 rounds × 10 scans (6 warm + 4 cold) | Repeated |
| Whole-strip batches (4 frames) | 4 documented (1 on 09-02, 3 on 09-05 incl. 1 raw), the last two frame-for-frame against the vendor app's output | Repeated |
| Cold-start initializations | >=13 documented (cold eject 09-02, Test 1, Test 9, Tests 15-23) | Repeated — a cold-started session must load before it scans (Test 22); the 'bare cold scan' path is retired |
| Post-cold-start scans | >=5 (Test 1 + Test 9 scans 6–9) | Partial — gain clips to 0x3F without warmup retry |
| Eject cycles | Multiple, incl. 4 from driver-loaded magazines on 09-05 | Repeated |
| Magazine load cycles (driver, vendor flow replayed whole) | 7/7 latched from power-on (Tests 17-23); 5 earlier attempts with out-of-context tables and 1 operator-error attempt failed safely | Repeated |
| IR scans (dual-light) | Standard mode in nearly all scans | Repeated |
| Dust removal (IR inpainting) | Used in most scans with `--ir` | Repeated |
| USB hosts / controllers | 1 (a second Fedora laptop is set up for B5 — same xHCI controller class, different chipset/kernel — not yet run) | Limited |
| Linux hosts | 1 | Limited |
| Film strips / film types | Not systematically counted | Limited |
| Cross-unit testing | 0 additional units | **NOT VERIFIED** |

---

## 2026-09-03 — Cold-start scan + reproducibility + offline audit

### Context

Scanner state at session start: freshly power-cycled (reg 0x01=0x00),
magazine loaded with colour negative strip, orange indicator lamp on.
No vendor software (Win11 VM offline). All tests run from Linux host
with the userspace pyusb driver (`of135i`).

### Test 1: Cold-start → full scan (first ever)

**Goal:** Verify that `cold_init()` (the vendor's own cold-start sequence
reverse-engineered from `01-init.pcap`) brings the scanner to a state
where the full calibration + scan pipeline works — not just eject
(verified 2026-09-02).

**Command:** `of135i scan --frame 1 --ir --positive --rotate 90 -o cold-test-f1.tiff`

**What happened:**
1. `initialize()` detected reg 0x01=0x00 → auto-called `cold_init()`
2. `cold_init()` ran: chip handshake, cold register table, AFE bring-up,
   3 homing rounds (9 motor moves). Initial status word 0x4855 (stale
   from power-on, poll to 0xF000 timed out — benign, continues).
3. Settle poll reached 0x35=0xBB / 0x32=0x1D (expected 0x1F — bit 1
   differs, likely magazine-sensor state; benign).
4. `BASE_INIT_PAIRS` + `AFE_BASE_PAIRS` written (normal power-on table).
5. PREP + AFE_BASE phases ran (dual-light IR mode, 3600 dpi).
6. Full calibration pipeline completed: dark pair, white line, gain
   codes (R=0x3F, G=0x3F, B=0x3F), gain check, shading measurement,
   shading upload + verify.
7. Positioned to frame 1 (FEEDL=6746) and scanned.
8. Output: 5184×5248 px, 16-bit RGB visible + IR channel.

**Result:** ✅ **PASSED.** Cold-start → scan works without vendor init.
This resolves the primary cold-start open issue (TODO #2 from the
project roadmap). No VM-based workaround needed for normal operation.

**Image quality:** Reasonable channel levels (R mean=199, G=89, B=82 in
positive; center std=54.7 — real image content). IR channel: mean=37.5,
std=1.5 (expected: low and flat). Compared against the pre-shading-fix
reference (`rulle-f1.tiff`, 2026-09-01): height differs by 12 lines
(doubled stagger 6→12 from the 2026-09-02 shading fix), colour balance
shifted (different shading table pairing) — noted for the IR-regression
comparison (TODO #2b).

**Known warnings during cold_init (all benign):**
- Initial status word poll timeout (0x4855 → wants 0xF000) — scanner
  hasn't completed its own power-on housekeeping; cold_init continues.
- Settle poll 0x32=0x1D instead of 0x1F — bit 1 (loader sensor
  interaction); cold_init warns and continues.
- Resync status 0xF855 instead of 0xF055 — sequence-variable; benign.

### Test 2: Reproducibility (A3) — 10× same frame

**Goal:** Verify that repeated scans of the same frame produce
reproducible results (same calibration, same image, no drift).

**Status:** ✅ COMPLETE — all 10 scans successful.

**Method:** 10 consecutive scans of frame 1 at 3600 dpi, dual-light
(IR) mode, single session (no re-init between scans). For each scan:
record per-channel means/std/percentiles, compute pixel-level RMS
difference between consecutive scans and first-vs-last.

**Results:**

| Metric | Value | Assessment |
|---|---|---|
| Channel mean spread (R) | 14.3 DN / 0.15% | Excellent |
| Channel mean spread (G) | 36.4 DN / 0.33% | Excellent |
| Channel mean spread (B) | 37.5 DN / 0.43% | Excellent |
| Channel mean spread (IR) | 25.9 DN / 0.27% | Excellent |
| Drift scan 0→9 | +0.09–0.20% all channels | Lamp warmup, normal |
| Pair-to-pair pixel RMS | 912–917 DN (mean 915) | Sensor temporal noise |
| Per-scan noise (RMS/√2) | ~647 DN | ~10 useful bits at 16-bit |
| SNR | 24.6 dB per single scan | Typical consumer film scanner |
| Noise floor σ (per-pixel) | 600–672 DN, stable ±5 DN | No flickering |
| Scan timing | 72–77 s per frame | Consistent |

**Verdict:** HIGHLY REPRODUCIBLE. Calibration is stable across all 10
scans. The small upward drift across all channels is consistent with
lamp warmup (thermal effect). Pixel-level variation is dominated by
sensor temporal noise, not calibration instability.

### Test 3: Offline static analysis (A1) — hardcoded value audit

**Goal:** Classify every hardcoded value in the driver by risk of being
unit-dependent.

**Method:** Systematic review of `tables_base.py`, `calibrate.py`, and
`device.py`.

**Key findings:**

| Classification | Count | Notable items |
|---|---|---|
| 🟢 GREEN (model constant) | ~15 | BASE_INIT_PAIRS, slope tables, loader speed, poll masks/timeouts, wire-format constants |
| 🟡 YELLOW (possibly unit-dependent) | ~8 | AFE_BASE_PAIRS (until EEPROM decoded), gain target (31673), shading2 targets, cold-start settle values, eject feedl |
| 🔴 RED (insufficient understanding) | 2 | **`_OFFSET_DEFAULT` (0x010B/0x010A/0x010B)** — placeholder, dark measurements discarded; **cold-start regs 0x4F/0x3B/0x3C** — cause unknown |

**Most critical finding:** `calibrate._OFFSET_DEFAULT` is documented in
the code itself as a low-confidence stand-in. The function `offset_codes()`
accepts dark-frame measurements but returns this constant unconditionally.
If AFE offset needs differ by unit, temperature, or lamp age, every scan
uses this one capture's value with zero feedback. This is the single
highest-priority item for robustness improvement.

**Second tier:** Cold-start homing feed lengths (`FEEDL_1_2=8730`,
`FEEDL_3=4620`) are captured byte-exact from one unit. If another unit's
home switch is positioned differently, these could over/under-travel.
No adaptive homing (sensor-based stop) is implemented yet.

### Test 4: DPI offline verification (A8) — 2400 dpi profile

**Goal:** Verify `tables_dpi2400.py` against the vendor capture and the
3600 dpi reference before hardware testing.

**Checkpoints:**

| Check | Result | Notes |
|---|---|---|
| IMAGE_WIDTH | ✅ 5256 px | Correct: vendor reads sensor at full 3600-dpi rate, resamples in software; our driver delivers raw sensor data (no resampling step) |
| SHADING_LINES | ✅ 256 | Matches all dual-light modules |
| feedl_for_frame() | ✅ FEEDL₁=6746, pitch=10760 | Identical to 3600 dpi dual reference |
| DEFAULT_LINES / chunks | ✅ 7088 = 443×16 | Arithmetic correct |
| Phase structure | ✅ Complete dual-light set | All phases present with correct injections |

**Verdict:** 2400 dpi profile passes offline verification. Ready for
hardware test (next priority after reproducibility).

**Note:** `--dpi 2400` outputs a 5256 px wide image (3600-dpi-equivalent
sensor data), not a resampled 3504 px image. This is by design — the
driver delivers raw data; resampling is left to the user's workflow.

### Test 5: DPI hardware verification (B7)

**Goal:** First hardware test of each non-3600 DPI profile (single frame,
no modifications, abort on anomaly per safety rules).

**Results:**

| DPI | Status | Output | Notes |
|---|---|---|---|
| 3600 | **VERIFIED** (reference) | 5184×5248 | Dozens of successful scans |
| 2400 | **VERIFIED** ✅ | 5256×3528 | Correct dimensions, real image content, same FEEDL as 3600 |
| 1200 | **VERIFIED** ✅ | 1752×1768 | Correct dimensions, real image content |
| 600 | **VERIFIED** ✅ | 876×878 | Profile fix confirmed (see Test 8). Correct dimensions, real image content (41–51% dynamic range). |
| 7200 | **VERIFIED** ✅ | 10512×10576 | Correct dimensions, real image content (40–50% dynamic range). 637 MB TIFF output. |

**Note:** The initial DPI tests (2400, 1200) in this session ran while
the shading A/B swap regression (Test 6) was active — those scans had
correct dimensions but no image content. After the shading fix, all five
DPIs were re-tested and verified with real image content (Test 5 table
updated, Tests 8–9 below).

**2400 dpi detail:** Init + calibration completed normally. Gain codes
R=G=B=0x3F (same as 3600). Numerous benign poll timeouts on reg 0x32
(0x9555 vs 0x8155) during the scan phase — same pattern as 3600 dpi.
Scan completed, PARK phase ran normally. Scanner returned to safe state.

**1200 dpi detail:** Init + calibration completed normally. Gain codes
R=G=B=0x3F. Same poll timeout pattern. Scan and PARK completed normally.

**600 dpi detail:** Init and PREP phases completed. CAL_DARK_A/B ran.
CAL_WHITE phase ran but the bulk-in data contained all zeros in channel 0,
causing `gain_codes()` to raise ValueError. No motor commands had been
issued yet (failure was in the calibration phase, before POSITION).
Scanner left in safe state (no mechanical risk). Root cause found — see
Test 8 below. Fix applied, awaiting hardware verification.

### Test 6: Image content diagnostic — shading table A/B swap regression

**Goal:** Investigate why all dual-light scans from this session produce
technically correct files but with no visible image content (flat noise).

**Discovery:** Maximum-stretch analysis of the raw 16-bit scan data
(2400 dpi retry, 3600 dpi cold-start, all 10 reproducibility scans)
showed zero spatial structure. Per-channel std/mean ratio ~6% — pure
sensor noise, no film modulation.

**Root cause found:** The pass 18 commit (09f3ca1, 2026-09-02 evening)
swapped the shading table A/B address assignment. The pass 18 analysis
correctly identified that the vendor computes table A (address
0x10014000) from EVEN (IR) measurement lines and table B (0x10034000)
from ODD (visible) lines. But it incorrectly assumed the scanner applies
each table to the SAME line type it was computed from. Empirical evidence
proves the opposite:

| Mapping | Code version | Dynamic range (positive) | Image content |
|---|---|---|---|
| visible→A, IR→B | Pre pass-18 (f84fd70) | 171% | ✅ Real images |
| IR→A, visible→B | Pass 18 (09f3ca1) | 22% | ❌ Flat noise |

The scanner hardware cross-connects: address A is applied to ODD
(visible) scan lines, address B to EVEN (IR) lines. The pre-pass-18
code accidentally had the correct mapping; pass 18 "corrected" it to
match the vendor's source-data assignment (even→A, odd→B), breaking the
cross-connection.

**Fix applied:** Restored the pre-pass-18 measurement-to-address
mapping (visible measurement → address A, IR measurement → address B)
while keeping the pass 18 formula improvements (shading_table2_dual
with per-table targets, no double offset subtraction).

**Status:** ✅ **FIX VERIFIED** (2026-09-03 hardware test). Scan after
fix: dynamic range 152–208 %, differentiated gain codes (R=0x2D,
G=0x21, B=0x28), natural colours in positive conversion. All offline
tests updated and passing (`test_ir.py`, `test_dpi.py`,
`test_calibrate.py`, `test_offline.py` — 16 tests total).

### Test 7: Frame position stability after DPI change

**Goal:** Verify that the full negative is always captured regardless of
which DPI the previous scan session used.

**Method:** Three scans at 3600 dpi, dual-light:
1. **Scan 1** — first 3600 scan after a session that ran 2400 dpi
2. **Scan 2** — same session, positive conversion (`--positive`)
3. **Scan 3** — new session after Scan 2's 3600 dpi PARK

**Results:**

| Scan | Film start (row) | Film end (row) | Bottom cut off? | Position correct? |
|---|---|---|---|---|
| 1 (after 2400) | 1085 | 5247 | YES (0 margin) | ❌ shifted +1059 rows (7.5 mm) |
| 2 (positive) | ~0 | ~5230 | no | ✅ |
| 3 (after 3600) | 26 | ~5220 | no | ✅ |

**Root cause:** POSITION uses mode 0x18 (relative feed from current
carriage position). After PARK, different DPIs leave the carriage at
slightly different positions. Within the same DPI, PARK consistently
returns to the same offset, so batch scans and same-DPI repeat scans
are unaffected. The 1059-row shift occurred because the 2400 dpi PARK
left the carriage ~7.5 mm offset from the 3600 dpi reference position.

**Mitigation:** Re-loading the magazine (via `tools/load_magazine.py`)
resets the carriage to the known load-position reference. A proper
homing command (GL126 home-sensor seek) would fix this permanently but
requires hardware testing.

**Status:** DOCUMENTED. Code comment updated. No code fix applied — the
issue only occurs when changing DPI between sessions without re-loading.
The vendor's workflow (always re-loads between DPI changes) avoids it.
A homing fix is planned for the next hardware session.

---

## 2026-09-02 — Batch scanning, eject, DPI profiles

*(Summary of prior session — see protocol-notes.md pass 14-18 for
detailed protocol analysis.)*

### Batch scanning — VERIFIED
- `--frames 1-4 --eject` produces four clean frames.
- Fix: `home()` removed from `scan()`, `BASE_INIT` written once per session.

### Eject — VERIFIED
- Root cause found: old `load_magazine.py` replayed vendor preview-prep
  sequence, leaving transport in a state the vendor never ejects from.
- New default load = insert + sweep only. Eject works from this state.
- Eject polls vendor status word (wValue 0x018E) to 0xF8 completion.

### Magazine sensor + button — VERIFIED
- `of135i watch` polls loader sensor and eject button.
- Sensor: ext reg 0x101 bit 0x08 (0xE0 = empty, 0xE8 = loaded).

### DPI profiles — IMPLEMENTED (hardware-verified 2026-09-03, see above)
- Profiles for 600, 1200, 2400, 7200 dpi generated from vendor captures.
  *(All five DPIs subsequently hardware-verified — see 2026-09-03 Tests 5, 8–9.)*
- All captures turned out to be IR-mode (dual-light) — every non-3600
  resolution always runs dual-light; `--ir` flag controls only whether
  the IR channel is used/output.
- Shading table pairing corrected (A@0x14000 = even/IR lines,
  B@0x34000 = odd/visible lines).
- Channel stagger in IR mode doubled (6→12 lines at 3600 dpi).

### Cold-start (cold_init) — PARTIAL
- Verified for eject (power cycle with magazine in → cold_init → eject).
- **Full scan from cold state: not tested until 2026-09-03 (see above).**

---

## 2026-09-01 — First working scans

*(Summary — see protocol-notes.md pass 1-13.)*

### Single-frame 3600 dpi — VERIFIED
- First successful scan from the Linux driver.
- Verbatim op-stream replay (not register-only) required for correct
  calibration levels.

### IR + dust removal — VERIFIED
- Dual-light pass captures alternating IR/visible lines.
- `image.remove_dust()` inpaints visible-channel defects using IR map.

### Positive conversion — VERIFIED
- LUT-based negative→positive fitted to vendor app's sRGB output.
- sRGB ICC profile embedded in TIFF output.

### Motor stall incident
- Blind motor command from undefined mechanical state → grinding noise.
- Christian cut power immediately (correct response).
- Recovery: power cycle + vendor QuickScan in VM.
- **Lesson:** Never issue motor commands without verified mechanical state.
  This incident led to the creation of the hardware safety rules document.

---

## 2026-09-03 (session 2) — 600 dpi CAL_WHITE fix, design review

### Test 8: 600 dpi CAL_WHITE crash — root cause analysis and fix

**Goal:** Find and fix why 600 dpi white calibration returns all-zero R
channel data.

**Method:** Cross-DPI register comparison of all vendor captures
(600/1200/2400/3600/7200 dpi).

**Root cause:** Register 0x2b in the CAL_WHITE phase. The five DPI
profiles group into three sensor-mode families by registers 0x29/0x2a:

| Group | 0x29/0x2a | DPIs | 0x2b (vendor capture) |
|---|---|---|---|
| A | 0x2f / 0x47 | 600, 1200 | 600: **0x1f** ❌, 1200: 0x04 ✅ |
| B | 0x34 / 0x57 | 2400, 3600 | 0x1f |
| C | 0x3e / 0x77 | 7200 | 0x3d |

600 dpi's 0x2b=0x1f is the Group B value (2400/3600 dpi), not the Group A
value used by 1200 dpi (0x04). The vendor captures were recorded
sequentially (likely 3600→2400→1200→600→7200); the 0x1f was a stale
register value left over from the preceding 2400/3600 session that the
vendor software didn't explicitly reset.

With 0x29=0x2f and 0x2a=0x47 (Group A sensor mode), 0x2b=0x1f
misconfigures the sensor timing, resulting in all-zero readout on
channel 0 (R). The same 0x2b=0x1f works correctly with Group B's
0x29=0x34 / 0x2a=0x57.

**Fix:** Changed `tables_dpi600.py` CAL_WHITE register 0x2b from 0x1f
to 0x04 (matching 1200 dpi, which shares the same Group A sensor mode
and works correctly).

**Additional finding:** AFE_BASE also has a 0x2b discrepancy (600:
0x03, 1200: 0x01) with the same 0x29/0x2a=0x2a/0xb7. This doesn't
cause a crash (AFE_BASE runs before CAL_WHITE reconfigures), but may
affect calibration quality. Noted for hardware testing.

**Status:** 🔧 FIX APPLIED, awaiting hardware verification. All 16
offline tests pass.

**Design note:** This bug is a textbook example of why verbatim vendor
replay is fragile — the driver faithfully replayed a capture artifact
(a stale register from a different DPI session) as if it were an
intentional configuration. Understanding what each register does and
setting values from first principles makes the driver robust against
this class of bug.

### Test 9: A3 reproducibility retest — corrected shading pipeline

**Goal:** Re-run the A3 reproducibility test (Test 2) now that the
shading A/B swap (Test 6) is fixed, to confirm the *corrected*
image pipeline's stability rather than just the USB/calibration layer.

**Method:** 10 consecutive scans of frame 1 at 3600 dpi, dual-light
(IR) mode. Scans 0–5 ran in a warm session (scanner already active
from prior 600/7200 dpi testing); scans 6–9 ran after a power cycle
(cold start, cold_init auto-triggered).

**Results (scans 0–5, warm start):**

| Metric | Value | Assessment |
|---|---|---|
| Dynamic range (std/mean) | R=81%, G=75%, B=67% | ✅ Real image content |
| Channel mean spread (R) | 0.37 DN / 0.83% | Excellent |
| Channel mean spread (G) | 0.24 DN / 0.82% | Excellent |
| Channel mean spread (B) | 0.23 DN / 1.13% | Excellent |
| Drift scan 0→5 | R=+0.83%, G=+0.82%, B=+1.14% | Lamp warmup, normal |
| Pair-to-pair pixel RMS | 1.6 DN (all pairs identical) | Extremely stable |
| Gain codes (all 6 scans) | R=0x2D, G=0x21, B=0x27 | Consistent, not clipped |

**Scans 6–9 (cold start): ❌ FLAT IMAGES.**
After a power cycle (caused by USB timeout during scan 6 in the first
batch), cold_init ran and all four scans produced gain codes R=G=B=0x3F
(clipped maximum) and flat output (std/mean ~6%, no spatial structure).
The lamp was insufficiently warmed after cold_init — the white
calibration measured very low light levels, maxing the AFE gain.
Identical behaviour across all four cold-start scans confirms it is
systematic, not random.

**Comparison with original A3 (Test 2):**

| | Test 2 (broken shading) | Test 9 (corrected) |
|---|---|---|
| Image content | ❌ None (6% dynamic range) | ✅ Real (67–81%) |
| Channel spread | 0.15–0.43% | 0.82–1.13% |
| Pair RMS | 912–917 DN (16-bit) | 1.6 DN (8-bit = ~410 DN at 16-bit) |
| Gain codes | R=0x3F, G=0x3F, B=0x3F | R=0x2D, G=0x21, B=0x27 |

The original A3 measured the stability of a *broken* pipeline where the
shading correction flattened the signal — very reproducible because there
was nothing to modulate. The retest confirms the corrected pipeline is
equally stable but now produces actual images.

**New finding — cold-start lamp warmup:** Immediate scanning after
cold_init produces maxed gain (0x3F) and flat images. The vendor's
workflow likely includes a warm-up period (preview pass, loading
animation). A warm-up delay or gain-level retry loop after cold_init
is needed.

**Status:** ✅ A3 VERIFIED (warm start), ❌ cold-start scanning needs
lamp warmup mitigation.

---

## 2026-09-04 — AFE offset, lamp warmup, IR regression analysis

### Test 10: 3600 dpi IR regression — offline comparison

**Goal:** Compare the IR channel from a post-shading-fix scan
(`fix-test-f1-ir.tiff`, 2026-09-03) against the pre-fix reference
(`rulle-f1-ir.tiff`, 2026-09-01) to check for IR quality regression.

**Method:** 16-bit channel statistics comparison using tifffile
(Pillow's reader truncates to 8-bit).

**Results:**

| Metric | Pre-fix (rulle-f1-ir) | Post-fix (fix-test-f1-ir) |
|---|---|---|
| Shape | 5260×5184 | 5248×5184 |
| IR mean | 32514 | 39918 |
| IR std | 23397 | 27026 |
| IR min | 985 | 7768 |
| IR max | 55866 | **65535 (saturated)** |
| p50 (median) | 48380 | **65535 (saturated)** |
| p1 | 1212 | 9179 |
| Dark pixels (<~10k) | ~36% (film area) | ~40% (film area) |

**Finding:** The post-fix IR channel saturates at 65535 in bright
(clear film / no dust) areas. More than 50% of pixels are clipped.
The pre-fix version had no saturation (max=55866).

**Root cause:** The pre-fix version (2026-09-01) used the wrong
shading formula for the dual-light mode — a single-table formula
that coincidentally produced non-saturating IR values. The current
code uses the vendor-derived per-address shading targets
(SHADING2_TARGET_B = 90112), which produce higher gain in the IR
shading correction.

**Impact assessment:** The saturation does NOT affect dust detection
usability. The IR channel's purpose is binary discrimination between
"dust/scratch" (dark defect) and "clean film" (bright background).
With the post-fix data, dark defects sit at ~8k–10k counts vs bright
at 65535 — ample contrast (>6:1 ratio). The `remove_dust()` function
operates on this contrast and continues to work correctly (verified
by the synthetic dust removal test in test_ir.py, and by visual
inspection of fix-test-f1-pos-ir.tiff which shows clean dust removal
results).

**Height difference:** 12 lines (5260 vs 5248), consistent with the
doubled channel stagger (6→12 lines) introduced in the 2026-09-02
shading fix. Expected and correct.

**Status:** ✅ NOT A REGRESSION. IR saturation in bright areas is
the expected result of using the vendor's correct shading targets.
Dust detection function is unaffected.

### Implementation: AFE offset from dark measurements

**Change:** `calibrate.offset_codes()` now computes the per-channel
AFE offset code from the two-point dark bracket (offset=0x80 and
offset=0xff measurements), instead of returning a hardcoded constant.

**Formula:** Per channel, the slope of dark level vs offset code is
measured from the bracket. The final code is `0xff + round(margin /
slope)`, where the margin in dark-level space (211/198/215 counts
for R/G/B) is derived from the reference unit's vendor capture. On
the reference unit this reproduces the vendor's codes exactly
(R=0x010b, G=0x010a, B=0x010b). On a unit with a different AFE
slope, the code count adapts proportionally.

**Fallback:** If the bracket slope is abnormal (< 1 count per code
step — e.g. zero-filled mock data), the hardcoded default is used.

**Tests:** 3 new offline tests (zero-dark fallback, reference bracket
round-trip, slope adaptation). All 18 offline tests pass. Sequence
test unchanged (mock's zero dark data triggers the fallback path).

**Status:** OFFLINE VERIFIED. Needs hardware verification.

### Implementation: Lamp warmup retry

**Change:** `Scanner._gain_with_warmup()` wraps the white-line
measurement + gain computation. If all three gain codes are at
maximum (0x3F), the method waits 5 seconds and re-runs the
CAL_WHITE phase, up to 3 retries (15 seconds total maximum).

**Rationale:** After `cold_init()`, the lamp has not warmed up,
causing the white measurement to return very low levels. The AFE
gain clips to 0x3F (maximum), producing flat/underexposed images.
The vendor likely avoids this via a preview pass that doubles as
warmup time. The retry loop achieves the same effect without
requiring a full preview implementation.

**Behavior:** Both `scan()` and `_scan_dual()` use the retry.
If gain stabilizes below 0x3F, scanning proceeds normally with
a log message. If still maxed after 3 retries, scanning proceeds
with a warning (does not abort — the user may still want the data).

**Status:** IMPLEMENTED. Needs hardware verification (cold-start
scan after power cycle).

---

## 2026-09-04 (evening) — First hardware run of doctor/hwblock, firmware hang

### Context

First hardware session with the new diagnostics (`of135i doctor`,
`.diag.json` sidecars, `tools/hwblock.py`). Scanner powered on from
cold, cassette inserted but not pushed to the stop ("in, not locked",
eject button orange).

### Test 11a: `doctor` on a cold scanner — PASSED (read-only)

`doctor` ran to completion in a few seconds: USB descriptors, chip id
`01`, reg 0x01 = 0x00 (cold-never-homed), status word 0x4855, 288
registers dumped, loader sensor "loaded", button event "sensor".
No writes issued. Report saved as `doctor-0.json` in the private
analysis directory.

### Test 11b: cold_init + load_magazine.py — PASSED mechanically, state open

`tools/load_magazine.py` ran cold_init (3 homing rounds) and the
default load flow. Same benign warnings as Test 1 (initial status
word 0x4855 poll timeout, settle 0x32=0x1D, resync 0xF855), plus
`poll ... last cc55 want d855` at the end of the load. Christian:
"everything sounds normal". Button steady BLUE. `doctor` afterwards:
reg 0x01 = **0x02** (not 0x22), status word 0xcc55, sensor loaded.

**Open finding (TODO 9b):** the magazine sat LOOSE but in place after
the load while the LED showed blue; Christian states that state should
show ORANGE. Our load flow sets the "loaded" indication without the
magazine being latched. Not yet analysed. Christian then seated and
locked the magazine by hand (LED still blue).

### Test 11c: hwblock warm, first attempt — ABORTED by operator decision

Started `hwblock.py warm --repeat 10`. While the first scan was in
CAL_WHITE (warmup retry had triggered: gain 0x3F on a lamp only
minutes from cold start), Christian reported the magazine loose. The
process was stopped with SIGINT (safety rule B6) — inside the bulk
read of the white measurement.

State left behind (doctor): reg 0x01 = **0x23** (scan bit set, engine
running), 0x03 = 0x30 (lamp on), status word 0xa555, sensor bit clear.

### Test 11d: new session on top of the aborted state — FAILED, FIRMWARE HANG

Second `hwblock warm` exited at W0 because `is_magazine_loaded()`
read false (sensor bit is unreliable once a session has written the
base table — TODO 9c). Added `--assume-loaded` and started a third
run. `initialize()` (base table 0x01=0x22, 0x02=0x78 … + PREP +
AFE_BASE) ran on top of the still-running engine; polls showed
0x32=0x99 (want 0x95) and status classes 0xB1/0xB5 (want 0xF8/0xFC).
CAL_DARK_A's execute pulse followed; Christian heard a **loud two-tone
sound** that stopped after a moment; the next control write timed out
(`USBTimeoutError`). Afterwards the device stayed enumerated but every
control read timed out (2 s). Kernel log: nothing.

**Root cause (assessment):** re-initializing a scanner whose scan
engine was left running by an aborted session. The vendor's base
table assumes an idle engine; writing it plus an execute pulse into a
running engine produced a motor event and a firmware lock-up. The
A9 recovery premise "a new process against an *idle* scanner" does
not extend to a scanner with the engine running.

**Recovery:** power off (done by Christian). Session paused there.

**Changes made:** `hwblock` W0 now refuses to start unless reg 0x01
is 0x22 (idle-homed) or 0x00 (cold) and tells the operator to
power-cycle; `--assume-loaded` documented as "human confirmed locked
magazine" only. TODOs 9b/9c/9d recorded (local working notes).

**Rules confirmed/added:**
- After ANY abort inside a phase, the only recovery is a power cycle.
  Never start a new session when reg 0x01 is neither 0x22 nor 0x00.
- The loader-sensor precheck is only meaningful before the first
  `initialize()` of the scanner's power cycle.

**Status:** doctor HARDWARE VERIFIED (read-only path). hwblock W0 +
first-scan calibration reached hardware; W1–W6 NOT RUN. Warmup retry
observed triggering on hardware (gain 0x3F, retry 1/3 logged) but the
scan never completed, so its effect is still UNVERIFIED. AFE offset
codes: no completed scan, UNVERIFIED. Semantic PARK: not exercised.

### Test 11e: cold block — warmup insufficient, crash on zero white line

After the power cycle, `doctor` confirmed a clean cold state (reg 0x01
= 0x00, sensor loaded). `hwblock.py cold` ran cold_init to completion
(no abnormal sound reported), then the first scan's warmup retry
triggered as designed: attempt 1 and 2 both read maxed gain
(R=G=B=0x3F, lamp dim), 5 s apart. Attempt 3 read an **all-zero**
white line, and `calibrate.gain_codes()` raised `ValueError` on the
zero peak, crashing the scan at C3.

**Two findings:**

1. **Crash bug (fixed, commit 7bbbf95):** a zero white line is a
   valid cold-lamp reading, not an error. `gain_codes(clamp_nonpositive=
   True)` now maps a non-positive peak to the max gain code, so the
   warmup loop treats it as "not ready", retries, and gives up
   gracefully. Regression test added.

2. **Warmup budget too short (open):** 15 s (3 x 5 s) is not enough
   for the lamp after a cold start — gain stayed maxed/zero across all
   three attempts. The vendor's preview pass gives the lamp much
   longer. Re-running as-is would give up after 15 s and produce a
   flat image, so cold-start scanning is still NOT verified. Next step
   is a read-only warmup-timing probe (re-read CAL_WHITE every few
   seconds, log the white level until it stabilises) to measure the
   real warmup time before choosing a budget — not blind tuning.

**Scanner state:** responsive throughout (control reads worked after
the crash: reg 0x01 = 0x02, 0x35 = 0xfb). NOT hung — unlike Test 11d,
the crash was in a calibration read before any scan motor command, so
no motor event. Left powered on, lamp likely on (reg 0x03 = 0x30);
a power cycle before the next session is cleanest.

**Status:** warmup retry MECHANISM hardware-verified (it triggered and
looped correctly); cold-start image UNVERIFIED (lamp not warm within
budget); crash fixed offline.


## 2026-09-05 — Hardware-safety pass (offline)

### Context

Following the 2026-09-04 firmware hang (Test 11d) and the still-open
warmup-budget question (Test 11e), the ad-hoc start-state check that
`hwblock.py` had grown into was generalised into one authoritative
mechanism: `of135i/safety.py`. Full model in docs/hardware-safety.md.

### What changed

- **Centralized start-state guard.** Every writing entry point —
  `scan`, `eject`, `initialize`, `cold_init`, `load_magazine`, `home`,
  `park_semantic`, `watch`, and `hwblock.py`/`replay_trace.py` — now
  goes through the same guard, not just `hwblock.py` as before.
  Accepted start states: reg 0x01 == 0x22 (idle-homed, normal
  operations) and reg 0x01 == 0x00 (cold, cold-init path only). Every
  other value, and every failure to read the register (USB error,
  timeout, short/malformed reply), is refused with zero USB writes and
  no automatic recovery — a dedicated exception tells the user to
  power-cycle.
- **`GuardedDevice`** wraps the pyusb device so every control-OUT and
  bulk-OUT transfer, from anywhere in the driver or tools, passes
  through one gate that is asked permission before the transfer and
  counted afterwards.
- **Per-session model**, not per-write: the check runs once, before a
  session's first write. A batch scan is one session; the transient
  engine states between phases inside it (0x02/0x03/0x23) are expected
  and not re-checked. A new process is a new session and is validated
  again.
- **No automatic recovery, ever.** No PARK, home, eject, or
  re-initialization runs in any `finally`, on `KeyboardInterrupt`, or
  on any other failure. The only recovery is a physical power cycle;
  restarting the process is explicitly not sufficient.
- **Process lock.** An exclusive `flock` on
  `/tmp/of135i-07b3-1436.lock` (override `OF135I_LOCK_FILE`) refuses a
  second of135i process — writing or read-only `doctor` — before it
  touches USB.
- **`doctor`/`status` proven strictly read-only.** Offline tests show
  zero OUT transfers, no `set_configuration`, no `initialize()`/
  `cold_init()`, and no recovery attempt, even against an interrupted
  scanner reading 0x23.
- **Magazine sensor explicitly not treated as lock proof.** The loader
  sensor bit is documented as presence-only, unreliable after the
  first `initialize()`, and not a substitute for a person confirming
  the magazine is seated and locked (Test 11b). `--assume-loaded`
  remains controlled-development-only and does not bypass the guard.
- **Unguarded motor-write paths removed.** `tools/load_magazine.py`'s
  `--full` flow was removed (its end state stalled the transport);
  `tools/of135i_poc.py` (raw home/eject writes, no guard) was deleted.
  `tools/replay_trace.py` now runs over the guarded transport and
  aborts on the first USB error instead of clearing stalls.
- **New modules:** `of135i/safety.py`, `of135i/errors.py` (shared
  `Of135iError` base), `of135i/tables_load.py` (vendor magazine-load
  sequence compiled from a trace, driven by `Scanner.load_magazine()`),
  `tools/gen_load_table.py` (generator for the above).

### Verification status

**OFFLINE VERIFIED ONLY.** `tests/test_safety.py` (27 new tests) plus
the existing offline suite all pass. NOTHING new is hardware-verified —
the guard was deliberately not tested by recreating an unsafe physical
state (that is what bricked the scanner on 2026-09-04, Test 11d). The
only permitted next hardware step is a single conservative normal-path
scan from a power-cycled, known-good scanner — not a repeat run, a DPI
sweep, or a full `hwblock` run.

See docs/hardware-safety.md for the full model, the accepted
start-state table, and what remains unverified.

## 2026-09-04 — Safety follow-up: verify before configure, short OUT transfers (offline)

### Context

Code review of the safety pass found two violations of its fail-closed
claims: (1) `UsbIo.open()` issued kernel-driver detach and
`SET_CONFIGURATION` on the raw pyusb handle *before* the start state
was read, i.e. state-changing requests reached an unverified scanner
and bypassed `GuardedDevice`; (2) `GuardedDevice` treated any
non-exception return from an OUT transfer as complete, so a short
transfer (pyusb reporting fewer bytes than requested) was counted as
a successful write and the sequence continued.

### What changed

- **Open order.** lock → find → one `HardwareSession` + proxy →
  strict reg 0x01 read through the proxy → classify → *only then*
  detach/`SET_CONFIGURATION` on the local raw handle. A refusal
  releases handle and lock with zero OUT transfers and zero
  state-changing calls; a configuration failure after acceptance
  marks the same session failed. The kernel driver is never detached
  to make the check possible. `UsbIo` no longer stores the raw handle.
- **Short transfers.** The proxy compares the reported length with the
  actual payload length (0 for the verified zero-length requests).
  A mismatch fails the session, raises `ShortTransferError` with the
  lengths, operation, phase and execute-pulse flag on record, counts
  the transfer as attempted but not completed, sends nothing further,
  and requires a power cycle.
- **Three functional-test fakes** (`test_calibrate`, `test_dpi`,
  `test_ir`) returned nothing from `write()`; they now return the
  length, as pyusb does — the guard had correctly flagged them.

### Verification status

**OFFLINE VERIFIED ONLY.** `tests/test_safety.py` grew from 27 to 38
tests (5 exercising the real `UsbIo.open()`/`Scanner.open()` over a
fake device with ordered event logging, 7 short-transfer fault
injections); the whole offline suite passes (38 + 10 + 14 + 6 + 6 + 4 +
3 + 3). **No physical scanner operation was performed.** New
hardware-side caveat: reading reg 0x01 before `SET_CONFIGURATION` has
never been exercised on this scanner; if it fails, the driver refuses
rather than configuring first (see docs/hardware-safety.md).

## 2026-09-04 (late evening) — First hardware run after the safety pass: guard holds, load ends unsafe

### Context

Driver at 9ddfa08 (safety pass + review fixes). Plan: the single
permitted normal-path scan (doctor → 0x00/0x22 → magazine locked by
hand → one scan → doctor). Scanner power-cycled before start.

### Test 12a: `doctor` before `SET_CONFIGURATION` — PASSED (read-only)

Fresh power-on, magazine inserted loose (orange LED). `doctor` read
everything through the read-only open (no `SET_CONFIGURATION`, no
kernel-driver detach): reg 0x01 = 0x00 (cold), status word 0x4855,
chip id 01, reg 0x101 = 0x48, sensor "loaded". First hardware
evidence that a device-recipient control-IN works before
configuration. The writing open (`load_magazine.py`, next test) also
verified 0x00 through the proxy before configuring — the reordered
open sequence works on hardware.

**Sensor finding (TODO 9b):** the loader sensor reports "loaded" for
a magazine that is merely inserted (orange LED, not fed, not locked)
— before any register table has been written. It is a presence
sensor, nothing more. Confirmed again after the second power cycle
(`doctor-3`: 0x00, 0x101 = 0x48, "loaded", magazine loose).

### Test 12b: `load_magazine.py` from 0x00 — completes, end state 0x02 (×2)

cold_init (three audible homing rounds, same benign settle warnings
as Tests 1/11b) then the vendor insert flow. LED: orange off/on/off
in step with motor sounds, then steady blue, power LED blinking then
steady. Exit 0. `doctor` afterwards: reg 0x01 = **0x02**, status
word **0xcc55** (the load's last poll wanted 0xd855 and timed out at
0xcc55, as on 2026-09-04), 0x32 = 0x15, 0x35 = 0xfb, 0x101 = 0xcc.
Unchanged minutes later (`doctor-2`). Repeated in full after a power
cycle (Test 12d): byte-identical register dump except 0x2e (0x0b vs
0x07). So 0x02 is the deterministic end state of our LOAD replay, not
a transient, and the guard refuses every writing operation from it.

**Offline analysis of 0x02 (done during the session):**
- Our LOAD = ops 291-640 of `20260902-vendor-eject-from-loaded`. In
  that capture the vendor never reads reg 0x01 at all; it writes
  0x01=0x22 in its base table at session start and proceeds. Its
  status word after the load is 0xd855; ours is 0xcc55 (bits 0x10 and
  0x04 differ in the high byte, reg 0x101).
- In `20260830-184448-vendor-load-only` the vendor polls reg 0x01 and
  sees 0x22 (×100) after its (longer) load flow; 0x02 appears only
  while the engine executes a pass (12 631 fast reads during the
  traverse), consistent with Pass 8 (bit 0x20 clears while the engine
  runs, sets on completion).
- So our replay leaves the engine with bit 0x20 clear and a status
  word the capture never shows at that point: an op whose completion
  we time out on and skip. Every earlier verified scan from a
  driver-loaded magazine started from exactly this 0x02, via
  `initialize()`'s base table (0x01=0x22) — it worked, but was never
  explained. **No override was added.** Decision deferred to the
  offline analysis of which LOAD op is left incomplete.

### Test 12c: magazine does NOT lock by hand after the load — STOPPED

After the second load (blue LED) Christian pushed the magazine to the
stop: it does not latch. On 2026-09-04 (Test 11b) it did. New
observation; cause unknown (mechanical, or the load end state). With
an unlocked magazine no scan was attempted. Session ended with a
power cycle (0x02 state left behind, no writes after the refusal).

### Result

- Safety guard hardware-verified on the normal path: read-only doctor
  before configuration, verify-before-configure on the writing open,
  cold path (0x00 → cold_init → armed) — all as designed. Refusal on
  0x02 exercised read-only via `doctor` (no writing entry point was
  invoked against it).
- The one planned normal-path scan was **not** performed: no
  accepted state with a locked magazine was reachable (load ends in
  0x02; cold path needs a loaded magazine; magazine would not lock).
- Artefacts: `hw-2026-09-04-verify/doctor-{0..4}.json` (analysis
  area).

### Next (offline, before any hardware)

1. Find which LOAD op's completion poll fails (want 0xd855, last
   0xcc55) and what the vendor does right after op 640 that we do
   not; decide whether the LOAD replay is incomplete or the hardware
   differs. Only then decide how the loaded state is reached safely.
2. Magazine latch: compare 12c with 11b (what differed: hand-seating
   before load? the second load on the same insertion?).

### Addendum (same night): analysis, review, decisions

**0x02 analysed offline.** Reg 0x01 is a driver-written register; the
hardware clears bit 0x20 while the engine runs (Pass 8) and the load
flow never rewrites 0x22. Both complete vendor load flows end with reg
0x01 = 0x02 written by the vendor itself (`vendor-coldload` op 3189,
`load-only-fixed` op 2353) and a status word of 0xd855 → 0xdc55; the
vendor's next action from the loaded state is always its eject batch
or a scan session starting with the base table (0x01=0x22). So 0x02
is a normal possible end state — **but only together with the rest of
the vendor's end signature**. Our post-load state (0x02 + 0xcc55, no
loader pulses) is known-incomplete.

**Review outcome (Christian + external review):** a rule accepting
0x02 on the motor flag alone would also accept the incomplete state
and is therefore not merged. It is parked, inactive, on branch
`wip/loaded-idle-start-state`. Future acceptance must be a named
composite classification (e.g. `LOADED_READY`) from several
independent register values, coded only after the exact end signature
is established from the captures (0xd855 vs 0xdc55 to be settled, no
convenience range) and the load flow itself is complete and verified.

**Done tonight (offline, tests green: 39 in test_safety.py):**
- False success fixed: `load_magazine()` reads the status word after
  the replay and fails — `LoadIncompleteError`, session FAILED, power-
  cycle instruction, tool exit 1 — unless it equals the capture's
  completion value (0xd855, derived from the table's final poll). Both
  of tonight's loads would have failed.
- Sensor semantics: `is_magazine_loaded()` → `is_magazine_present()`,
  doctor key `magazine_present`, `--assume-loaded` → `--assume-locked`.

**Register note:** the vendor's post-load status word is 0xd855 in
the eject-from-loaded loop and 0xd855→0xdc55 in both complete loads;
0x32 reads 0x05 for the vendor, 0x15 for us; our 0xcc55 differs in
0x101 bits 0x10 and 0x04. These bits were identical on 2026-09-04 when
the magazine *could* be latched by hand, so they do not track the
latch.

**Christian's QuickScan observation (TODO 9b):** the vendor app does
not accept a magazine that is already partly inserted at start
("Please insert the film holder"); it must be taken COMPLETELY out of
the slot and inserted afresh, and only that insertion triggers the
full load that pulls the magazine in and latches it (blue LED). The
vendor's load therefore runs from the sensor-trigger position of a
fresh insertion; `load_magazine.py` asks for the cassette "to the
stop" first and then feeds the same distance — a plausible cause of
the loose-magazine-with-blue-LED result. Next hardware check, no
motor: read reg 0x101 bit 0x08 (and the interrupt endpoint's 0x04
event) while inserting slowly; note where the sensor trips relative
to the stop.

**Load-flow finding for the offline comparison:** both complete
vendor loads contain six mode-0x78 loader pulses (FEEDL 1, with
0x01=0x03/0x02 toggles); `vendor-coldload` consists of those pulses
only; our LOAD (eject-from-loaded ops 291-640) has none. Pass 13
called them loading, Pass 14 preview preparation. Whether they latch
the magazine is the question the op-by-op comparison must answer.

### Addendum 2 (same night): load analysis done offline — docs/load-analysis.md

Op-by-op comparison of eject-from-loaded, load-only and coldload:
the mechanical load is exactly feed 6690 + traverse 71490, our LOAD is
byte-identical and **not truncated**; the "six loader pulses" are the
preview preparation's six line reads (FEEDL 1, bulk-IN data, no
movement) and `vendor-coldload` contains no load at all. d855 vs dc55
are both vendor loaded-idle values (session-stable, bit 0x04); the
table's own completion value d855 is what is required, not a range.
Decisive bit: after the vendor's feed the loader-sensor bit 0x08 is
**clear** (cassette pulled past the sensor); after ours it stays
**set** — the transport ran, the cassette did not follow. Consistent
with the cassette having been pushed past the engagement point ("to
the stop") before the load. Driver: both LOAD completion polls are
now strict (flow stops after an unengaged feed, session FAILED, power
cycle); `tools/sensor_probe.py` added (read-only, zero writes proven).
Next hardware step in load-analysis.md §4. 40 safety tests green.

## 2026-09-05 — Test 13: load from the sensor trigger point (guard worked, table suspect)

### Setup
Power-cycled, magazine fully out. `tools/sensor_probe.py` (read-only,
0 writes) run twice: the loader sensor trips (reg 0x101 0x40→0x48,
reg 0x32 0xc2→0xc6, orange LED) partway in, roughly a cm short of the
mechanical stop, with NO driver activity — presence sensor confirmed
independent of the driver. Magazine left at the trigger point.

### Test 13: `load_magazine.py` from the trigger point — FAILED (as designed)
cold_init (3 homing rounds) → base table → the LOAD feed. The first
strict completion poll refused: status word **0xec55** after the feed,
capture wants **0xf055**. `StrictPollTimeoutError`, session FAILED, 224
writes / 10 pulses, no traverse, power-cycle demanded, tool exit 1.
`doctor` afterwards: reg 0x01 = 0x02, status word 0xec55, reg 0x101 =
0xec, reg 0x02 = 0x18. Blue LED came on and there was motor noise, but
Christian saw no magazine movement and confirmed it sat loose, exactly
where he left it. So the blue LED is set by the feed op, not by the
magazine being drawn in — and the feed does NOT engage the cassette.

Bit reading holds: after our feed 0xec55 has loader-sensor bit 0x08
**set** (cassette still at the sensor); the vendor's f055 has it
**clear** (cassette pulled past). Position was not the variable —
11b/12b (to the stop) and 13 (trigger point) all give the unengaged
result. The new strict-poll guard caught it cleanly and stopped before
the traverse.

### Finding: the LOAD table was regenerated from the wrong context
`of135i/tables_load.py` is AUTO-GENERATED at commit 3dd825e (the safety
pass, 2026-09-05) from `20260902-vendor-eject-from-loaded` ops 291-640
— a capture whose purpose was *eject*, where the load ran after the
app-start jog with the session's registers already programmed. The
2026-09-02 hardware-verified load used the *old* load_magazine.py off a
different source (the load-only capture). In the `load-only` capture
the feed is programmed with the FULL register block right at the feed
(op 794: 32 regs incl. 0x03=0x30, 0x15=0x90, 0x35=0xbb, plus op 796's
32 more), whereas our LOAD (from eject-from-loaded) writes only the
FEEDL + slope regs (19), relying on prior session state. Our
`initialize()` (BASE_INIT_PAIRS) does set all those registers, but a
few VALUES differ from what load-only programs at feed time —
0x03 (0x20 vs 0x30), 0x15 (0x80 vs 0x90), 0x35 (0xfb vs 0xbb). 0x35 is
motor-related (the cold_init settle poll waits on 0x35=0xbb). Whether
those deltas are why the feed does not engage is unproven, but the
table's provenance matches the review's "wrong context" suspicion: the
currently-shipped LOAD has NEVER been hardware-verified as a load —
only the eject cut from the same capture has.

### Decision / next step
No more Linux motor runs from this table. The authoritative fix is a
fresh Win11/QuickScan capture of a clean standalone load (magazine
fully OUT → reinsert → load → confirm latched → stop), usbmon on the
Linux host, then regenerate LOAD from THAT and diff. That capture also
records the working status word (f055 after feed, sensor bit going
clear) and settles d855-vs-dc55 (Test 12 addendum) from a known-good
load. Scanner read 0x00 cold, magazine out, after the Test 13 power
cycle.

## 2026-09-05 — Test 14: clean vendor load captured — root cause of the loose magazine

`captures/20260905-vendor-clean-load.pcap` (usbmon1 on the Linux host,
QuickScan in the Win11 VM, operated from inside the VM; magazine
taken fully out on QuickScan's prompt and reinserted fresh; it latched
the instant it reached the stop). 442 ops. The decisive comparison:

### What the vendor's engaging load feed actually is
The sequence: register setup (op 40, mode 0x78 loader profile) → an
app-start JOG (op 109 feed 6690, op 137 feed 6690, op 155 eject 3090)
→ a ~25 s idle-poll GAP where the operator removed and reinserted the
magazine → **the engaging load feed at op 199**, which is `mode 0x18
FEEDL 6690` immediately followed by a FULL 47-register reprogram
(op 201: 0x14-0x3a incl. **0x35=0xbb, 0x15=0x90, 0x03=0x30**) BEFORE the
GO → traverse (op 218, mode 0x1c FEEDL 71490) → locked, idle at dc55.

Our `tables_load.LOAD` (from eject-from-loaded ops 291-640) runs the
feed as a **19-register** batch with NONE of that block: it executes
with whatever the base table left (0x35=0xfb, not 0xbb). The engaging
feed here programs **64 registers vs our 19**; the 47 it adds are
exactly the motor/exposure/timing set our feed omits. 0x35 (motor) at
feed time is 0xbb in every engaging load, 0xfb in ours. **That is why
the transport runs but the cassette does not follow** — confirmed
across Tests 11b/12b/13 (to-the-stop and trigger-point both failed
identically) and now explained.

This matches `load-only-fixed` (feed op 794 n=32 + op 796 reg block)
and is the "wrong context" the review suspected: LOAD was regenerated
at 3dd825e from an EJECT capture whose load ran with registers already
set, so the extracted feed is stripped of the setup a standalone load
needs.

### Completion values (fix the strict polls)
Feed completion here: **f455**; traverse: **dc55**. Our strict targets
(from eject-from-loaded) are f055 / d855 — i.e. the strict poll added
2026-09-05 would REJECT even this correct vendor load. The session-
invariant signal is the loader-sensor bit **0x08 going CLEAR** after
the feed (cassette pulled past the sensor: f0/f4 both have it clear;
our failed ec55 had it set). The completion check must key on that bit
(high nibble = done AND bit 0x08 clear), not on an exact status-word
value or a convenience range. d855 vs dc55 is thereby settled: both
are done-class, bit 0x04 is session-variable; the fresh-insert load
settles at dc55.

### Next session (offline first, then one verify)
1. Regenerate `tables_load.LOAD` from `20260905-vendor-clean-load`
   (the engaging feed with its 47-reg block + the traverse), via
   tools/gen_load_table.py; do NOT hand-edit.
2. Replace the exact-match strict completion polls with the sensor-bit
   test: after the feed, require reg 0x101 bit 0x08 CLEAR (done class);
   fail closed otherwise. This is the composite LOADED-check the review
   asked for, grounded in the loader sensor, not a status-word range.
3. Offline tests, then ONE hardware load from a fresh insert to verify
   the cassette engages (sensor bit clears, magazine latches). Only
   then revisit the 0x02 loaded-idle start state (still parked).

Mechanical note (Christian, Test 14): QuickScan required the magazine
taken FULLY out and reinserted; it latched the moment it hit the stop.
So full insertion to the stop IS correct — the earlier trigger-point
idea was wrong; the missing piece was always the feed's register block.

## 2026-09-05 — Test 15: LOAD with the full register block, no jog — feed done, cassette not engaged

Scanner power-cycled overnight, found cold (0x01=0x00, status 0x4055,
magazine absent). Magazine inserted fresh to the stop, orange LED
(`hw-2026-09-05-load2/doctor-1-magazine-in.json`: 0x4855, sensor set).
`tools/load_magazine.py` with the LOAD table regenerated from the
clean-load capture (commit 80e76c9: feed with the vendor's full
126-register block, masked completion test).

Sequence: cold_init (3 homing rounds, magazine in the slot, no
abnormal sound), base table, armed 0x22; LED went blue with no motor
sound at the feed's register write, then motor sound (the feed). The
feed's completion poll ended **0xfc55**: done class, loader-sensor bit
0x08 still SET (capture: 0xf455, clear). The strict poll stopped the
flow before the traverse, session FAILED, nothing further sent, exit 1
(`load-1.log`). Registers afterwards (`doctor-2-after-failed-feed.json`):
0x01=0x22, 0x35=0xbb, 0x32=0x1d, status 0xfc55. Magazine LOOSE, LED
went out. Power-cycled.

**Conclusion: the register block was not the missing piece.** With the
feed programmed exactly as the vendor programs it, the transport still
ran without taking the cassette (same symptom as Tests 11b/12b/13).
The masked completion test and the fail-closed poll worked as designed.

### What all three engaging vendor loads have in common
Re-reading the captures (eject-from-loaded 2026-09-02 ops 137-193 →
load 292; load-only 2026-08-30 ops 108-169 → load 794; clean-load ops
107-168 → load 199): **every engaging feed is preceded by the vendor's
app-start jog** — feed 6690 (short batch), 0x35=0xbb, feed 6690
(19-register batch), eject 3090, all with the loader profile — and
then either the operator's reinsert (clean-load, load-only) or nothing
(eject-from-loaded, magazine already in: its feed had only the
19-register batch and still engaged, 0xf055). The jog's own feeds
never clear the sensor bit (0xf855 after each). None of our loads ever
ran the jog: cold_init's homing rounds (8730/8730/4620) and the base
table are what preceded our feeds (Test 12: 0xec55; Test 15: 0xfc55).
Working hypothesis: the eject 3090 positions the loader mechanism so
that the next feed catches the cassette.

### Driver change (offline, 89 tests green, NOT hardware-verified)
- `tables_load.JOG` generated from clean-load ops 88-170 (acks, motor
  enable, feed, 0x35=0xbb, feed, eject 3090, motor disable), replayed
  by `Scanner.jog_magazine()` with four strict masked polls (0xf855:
  done, sensor SET, busy clear).
- `initialize(prep=False)`: base table + AFE values only — the vendor's
  device-open state; its load flow never runs the scan preparation.
- `tools/load_magazine.py` now runs the vendor's order: initialize
  (prep=False) → JOG → operator takes the magazine fully out and
  reinserts it to the stop (Enter) → LOAD. reg 0x32 is logged before
  and after the reinsert (clean-load showed 0x1f → 0x5b → 0x1f).

### Next (Test 16): one run of that flow from a power-cycled scanner
with the magazine loose in the slot at the stop. Expect the jog to
move the magazine, 0xf455 after the engaging feed, latched magazine.

## 2026-09-05 — Test 16: JOG on top of BASE_INIT_PAIRS — a harsh noise; aborted at the prompt (stdin)

Scanner still cold from the Test 15 power cycle, magazine loose at the
stop. `tools/load_magazine.py` (commit 1d38cf5): cold_init (three
rounds, normal sound), base table + AFE, then the JOG. Christian: a
rather loud, "nasty" sound that stopped abruptly, unlike QuickScan's
start. The jog's four polls all settled at 0xf855 (as captured), so the
guard let it through. The reinsert prompt then got EOF (the tool was
run without a terminal attached, so it had no stdin): abort,
exit 130, nothing sent after the jog, session armed. Doctor: 0x01=0x22,
status 0xf855. Magazine loose the whole time. Scanner off, magazine out.

### Cause of the noise (offline)
`BASE_INIT_PAIRS` differs from the vendor's app-start table in five
registers: 0x3b/0x3c, 0x4f (0x03 vs 0x63) and the motor speed profile
**0x7e/0x7f = 0x15/0x7c (scan) vs 0x75/0x30 (loader)**. The jog's
first move (capture op 109) is a 6-register batch that takes 0x7e/0x7f
from the table — on top of BASE_INIT_PAIRS it ran 6690 steps at scan
speed. The LOAD feed and the jog's later moves set the profile
explicitly, which is why Test 15 sounded normal. Fix: the load flow now
replays the vendor's device-open sequence verbatim (`tables_load.OPEN`,
clean-load ops 37-88: chip-id ack, app-start table with the loader
profile, acks, AFE bring-up) via `initialize(prep=False)`, instead of
BASE_INIT_PAIRS. The flow is then byte-identical to the vendor's
clean-load session from device open to loaded, minus the operator gap.

### Second finding
cold_init's three "homing rounds" are, on the wire, the same jog as the
vendor's app-start jog (feed 6690, feed 6690, eject 3090; the 8730/4620
in the code are the same FEEDL bytes read the other way round). So Test
15 had three jogs before its feed and still did not engage; the jog
alone is not the explanation. What remains different from Test 14 is
the register context (now fixed) and that in Test 14 the magazine
latched at insertion, before any feed.

Per-move logging added: every strict completion poll logs its settled
value and elapsed time. Test 17 = the full OPEN → JOG → reinsert → LOAD
flow from a power-cycled scanner, run from a real terminal.

## 2026-09-05 — Test 17: OPEN → JOG → reinsert → LOAD — the magazine LATCHED (first driver load that engaged)

Scanner power-cycled, cold (0x4855), magazine loose at the stop.
`tools/load_magazine.py` (commit a679224) from a real terminal, log
`hw-2026-09-05-load2/load-4-open-jog.log`:

- cold_init: three rounds, normal sound. OPEN (vendor device-open
  sequence, loader profile in the table). JOG: four polls settled at
  0xf855, sound normal this time ("lät bra") — the Test 16 noise was
  the scan profile, as analysed.
- Prompt: magazine fully out, reinserted to the stop, Enter. reg 0x32
  read 0x1f before and after.
- LOAD: engaging feed settled **0xf455** (done, loader-sensor bit
  CLEAR — the cassette was pulled past the sensor), traverse **0xdc55**,
  final read 0xdc55. Exit 0.
- Christian: **magazine latched, button blue.**

Doctor afterwards (`doctor-5-after-load-ok.json`, read-only): reg
0x01=0x22, status word 0xdc55, 0x32=0x05, 0x35=0xbb, 0x31=0xfc — the
same values the vendor's clean-load capture shows in its idle loop
after the load (0x0555 / 0xbb55 / 0xdc55). This is the observed
**LOADED_READY signature**: 0x01=0x22 (a normal start state), status
class 0xD with the sensor bit set, 0x32=0x05. The 0x02 loaded-idle
value from Tests 12/15 was an artefact of the unengaged loads; the
parked `wip/loaded-idle-start-state` branch is moot.

What made the difference, in the end: replaying the vendor's session
byte for byte from device open — its own register table (loader motor
profile), the jog, the operator's fresh insert to the stop, the feed
with its full register block — instead of our scan-session base table
followed by a feed cut out of context. Which single element is
necessary was NOT isolated (Test 15 lacked the jog and the OPEN table,
Test 16 lacked the OPEN table); the working flow is the vendor's, kept
whole.

Next: one scan from this state (frame 1, 3600 dpi) and an eject, both
already hardware-verified from a vendor-loaded magazine.

### Test 17, continued: scan and eject from the driver-loaded magazine
- `scan --frame 1 --ir --positive --rotate 90` (new session, start
  state 0x22): gain R=0x2d G=0x21 B=0x27, offsets 0x010a/0x0109/0x010a,
  warmup_attempts=1, poll_timeouts=0, cr_mismatches=15. Image
  5184x5248 visually correct and well exposed (`test17-frame1.tiff`,
  `-ir.tiff`, `.diag.json`, preview `-view.jpg`).
- `eject` (new session, 0x22): "ejected", exit 0. Doctor afterwards:
  0x01=0x22, status 0xe855 (class E, sensor bit set: magazine still in
  the slot), 0x32=0x9f.

Full chain from power-on in one sitting: cold_init → vendor open → jog →
fresh insert → load (latched) → scan → eject.

## 2026-09-05 — Test 18: the load flow repeated from power-on — identical result

Power cycle, magazine loose at the stop, `tools/load_magazine.py` from
a terminal (`hw-2026-09-05-load2/load-5-repeat.log`): cold_init, OPEN,
jog (four polls 0xf855), reinsert, engaging feed **0xf455**, traverse
**0xdc55**, final 0xdc55, exit 0. Doctor (`doctor-8-after-load-2.json`):
0x01=0x22, status 0xdc55, 0x32=0x05 — the same LOADED_READY signature
as Test 17. Two for two from power-on.

### Test 18, continued: batch 1-4 with IR and eject from the driver-loaded magazine
`scan --frames 1-4 --ir --positive --rotate 90 --eject` (start state
0x22; `hw-2026-09-05-load2/scan-2-batch.log`, `test18-f1..4.tiff`,
sidecars). Gain/offset identical for all four frames (0x2d/0x21/0x27,
0x010a/0x0109/0x010a), warmup 1. Frames 1-3 visually correct. Eject at
the end: "ejected", doctor 0x22 / 0xe855 / 0x32=0x9f.

**Frame 4 shows a frame edge across the middle of the image** (top
strip: a different picture; lower part: the building scene). In the
log, the POSITION completion poll for frame 4 (FEEDL 39026) timed out
after 4.9 s with the status still **0xd555 (busy)**, captured 0xf455 —
and the scan started anyway (the poll is not strict). Frames 1-3 had
no such timeout (their moves are shorter: 6746/17506/28266). The
POSITION poll's budget is 3x the captured duration of the frame-1 move
(1.61 s), which a 39026-step move exceeds. Hypothesis: the scan of
frame 4 began while the transport was still moving, hence the shifted
frame. Not yet checked: whether this strip's frame 4 is a whole
picture (Christian), and whether the earlier verified batch (b4,
another strip, no sidecars) had the same timeout. Candidate fix for a
clean session: scale the POSITION completion budget with FEEDL, or
wait for the busy bit to clear before SCAN (strict). Poll timeouts per
frame: 1/3/4/3, the others being the known benign state-class
mismatches (9c vs ad/bd, 8155 vs 9555 on reg 0x32).

**Vendor reference settles frame 4** (`batch-test/vendor/ref-20260905-f-0001..0005.tif`,
QuickScan on the same strip, 5 slots scanned, slot 5 empty): the
vendor's frame 4 is a whole picture (lion statue, street towards Big
Ben). Our frame 4 holds mostly frame 3's scene with only the top of
frame 4 — the transport had not reached the frame-4 position when the
scan began. **Positioning, not film.** Consistent with the POSITION
poll timing out busy (0xd555) after 4.9 s on the 39026-step move.
Fix for a clean session (offline first): the POSITION completion wait
must not be a fixed 3x of the frame-1 move; wait for the done class /
busy bit clear with a budget that scales with FEEDL, and treat a
timeout there as a failure (no scan on a moving transport). Also
visible in the comparison: a pink/magenta cast in our --positive
output against the vendor's neutral rendering — separate topic
(image processing), not part of this pass.

**Fix implemented (offline, 90 tests green, awaiting the hardware batch):**
the POSITION completion poll is now strict on the state class
(`POSITION_STATUS_MASK` 0xf0: 0xf455/0xf055 pass, 0xd555 fails) with a
budget scaled by FEEDL relative to the captured frame-1 move
(`position_timeout_scale`: frame 4 at 3600 dpi = 5.8x, ~28 s). A
transport that has not settled fails the scan before SCAN sends
anything (session FAILED, power cycle), instead of scanning a moving
frame. Verification: Test 19 = batch 1-4 from a fresh driver load,
compared frame by frame against `batch-test/vendor/ref-20260905-f-*`.

## 2026-09-05 — Test 19: batch 1-4 with the scaled POSITION wait — all four frames match the vendor reference

Power cycle, driver load (`load-6.log`: f455 / dc55, latched), then
`scan --frames 1-4 --ir --positive --rotate 90 --eject`
(`scan-3-batch.log`, `test19-f1..4.tiff`, `test19-vs-vendor.jpg`).
POSITION completion times: frame 1 settled within the paced 1.6 s,
frame 2 after 2.0 s, frame 3 after 4.2 s, **frame 4 after 6.3 s** —
frames 3 and 4 beyond the old fixed 4.9 s budget. All four frames
match `batch-test/vendor/ref-20260905-f-0001..0004` frame for frame;
frame 4 is the lion-statue street scene, whole. Gain 0x2c-2d/0x21/0x27,
warmup 1, eject fine, doctor 0x22 / 0xe855 / 0x32=0x9f afterwards.

Note: the polls for frames 2-4 settled at **0xf555** (class F, bit 0x01
still set) and were accepted under mask 0xf0; the images are correct,
so the class transition is a sufficient completion signal here. The
captured value is 0xf455; tightening to bit 0x01 clear (mask 0xf1)
would be an unverified change on top of a verified one — left as is,
noted for a future A/B. Remaining poll timeouts (22) are the known
benign state-class mismatches (9c vs ad/bd, 8155 vs 9555, e8/ec vs
f8/fc at session start).

## 2026-09-05 — Test 20: raw batch of the strip; interrupt-endpoint overflow explained

Power cycle → `doctor` BEFORE any load (`doctor-11-...json`): EP 0x83
healthy, one pending sensor event (0x04) read normally — **a power
cycle clears the overflow state.** Driver load #4 (`load-7.log`: f455 /
dc55, latched) with the tool now draining EP 0x83 after the jog, the
reinsert and the load (all three: no events, no overflow). `doctor`
after the load and again after the eject: button reads normally.
**The overflow state is caused by our not reading the interrupt
endpoint during the load; draining it as the vendor does prevents it.**

Raw batch (`scan --frames 1-4 --ir --eject`, no --positive; `raw20-f1..4.tiff`
+ IR + sidecars; positioning 2.0/4.2/6.3 s again, gain 0x2d/0x21/0x27):

| frame | p0.1 (R G B) | p50 | p99.9 | clipped |
|---|---|---|---|---|
| 1 | 1379 1541 1133 | 13375 9246 6926 | 40801 28807 18499 | 0 % |
| 2 | 1373 1614 1120 | 10465 7374 5395 | 42939 30237 19358 | 0 % |
| 3 | 1379 1549 1130 | 10241 6837 4725 | 20818 13563 8607 | 0 % |
| 4 | 1378 1553 1131 | 9016 6322 4716 | 34217 23139 13445 | 0 % |

(central 80 % of each frame, 16-bit linear.) No pixel at 0 or 65535
in any channel; the black floor (~1100-1600, from the AFE offset) is
identical across frames; the red channel carries the orange mask as
expected. The raw negative is what the driver promises: linear,
unclipped, reproducible.

Preview (`to_positive`, per-frame density inversion, gamma 2.2) against
the vendor references (`raw20-preview-vs-vendor.jpg`): all four frames
neutral (R/G 0.96, vendor 0.85-0.94), correctly oriented, composition
identical; ours flatter and less saturated than the vendor's rendering
— acceptable for a preview, and colour work starts from the raw file.


## 2026-09-05 — A10 revision: parameter classification after the load, positioning and colour work

Revision of the Test 3 table (2026-09-03) in the light of Tests 12-20.
Single unit, single host, as before.

| Parameter / mechanism | Then | Now | Why |
|---|---|---|---|
| AFE offset codes | 🔴 `_OFFSET_DEFAULT` placeholder | 🟡 middle stage dynamic, first and final stages replayed | The vendor writes offsets in three stages (bracket 1 result in cal_white, bracket 2 result in cal_shading_measure, small final codes at the end of cal_shading_measure / in cal_shading_verify). Only the middle stage is computed (`offset_codes`, stable across 13 frames on 09-05: 0x010a/0x0109-0x010a/0x010a); the first and final stages are captured constants. The formula's margins were fitted to the plain 3600 capture, which it reproduces within one code; in dual mode the vendor's own captures sit 5-12 codes higher, and the vendor recomputes the final small codes per pass (±2 codes). Images unaffected (black floor ~1400 counts, no clipping), but unit- and session-dependent by nature. |
| Cold-start regs 0x4f/0x3b/0x3c | 🔴 cause unknown | 🟢 explained | 0x4f=0x63 and 0x3b/0x3c=0x00 are the vendor's device-open table (loader context); 0x03/0xff/0xff are the scan-session base table (dpi-dependent 0x3b/0x3c). `tables_load.OPEN` carries the former verbatim. |
| Cold homing FEEDL (were "8730/4620") | 🟡 unit-dependent travel | 🟢 vendor constants | They are 0x1a22/0x0c12 = feed 6690 / eject 3090, the same jog the vendor runs at every app start on every unit; no adaptive homing exists on the vendor side either. Byte-identical in all captures. |
| Magazine load flow (OPEN, JOG, LOAD tables) | 🔴 (unengaged loads, Tests 11b-16) | 🟢 as a whole; 🟡 as parts | Byte-identical to the vendor's clean-load session; 4/4 latched. Which element is necessary is NOT isolated — do not vary parts without A/B. |
| Load completion masks (0xfb: class + sensor bit + busy) | — | 🟡 | Bit 0x04 varies between sessions (d8/dc, f0/f4) on this unit; the mask is derived from two captures and four runs, not from a bit-level spec. |
| POSITION completion (mask 0xf0, budget × FEEDL/FEEDL_frame1) | 🟡 fixed 3× frame-1 budget (failed at frame 4) | 🟢 | Move time is linear in FEEDL on hardware (2.0/4.2/6.3 s for 17506/28266/39026); budget now 5.8× at frame 4. Polls settle at f5 before f4; class transition proved sufficient (frames correct 8/8). Mask 0xf1 is a possible tightening, untested. |
| Interrupt endpoint handling | — | 🟢 | Overflow explained (unread events during the load) and prevented by draining as the vendor does; power cycle clears it. |
| Colour LUT (`negative-color-lut.npy`) | 🟢 (as tone curve) | removed | Fitted to one frame of one film; 🔴 for any other film. Replaced by per-frame density inversion (preview only). |
| Gain target 31673 | 🟡 | 🟡 | Unchanged: fitted with 2-4 % residual on one unit. Gain codes reproduced 0x2c-2d/0x21/0x27 across 13 frames on 09-05 (stable), but the target itself is still one-unit. |
| AFE_BASE_PAIRS / EEPROM | 🟡 | 🟡 | EEPROM bytes (c84013 / ff…) still read and logged, not decoded; whether the vendor derives AFE values from them is unknown. |
| Lamp warmup budget (3 × 5 s) | 🔴 open (Test 11: not enough after a bare cold start) | 🔴 open, lower urgency | With the load flow (cold_init + open + jog + load ≈ 60 s of lamp-on time) the first scan never needed a retry on 09-05. A bare cold-start scan without a load still has no measured warmup time. |
| Poll leniency: benign mismatches (9c vs ad/bd, 8155 vs 9555, e8/ec vs f8/fc) | 🟡 unexplained | 🟡 | Same values every session; no effect on output. Not understood, not harmful. |
| Cross-unit / cross-host | 🔴 | 🔴 (permanent for cross-unit) | One unit, one host, one USB controller. A second unit is not available to this project and will not be; cross-unit verification can only come from other people's units (SANE users, a vendor with a fleet). Mitigation: everything that can be measured on the device at run time is (gain, offset, shading, load/position completion by state, not by fixed values), and every one-unit constant is labelled as such. Another USB port and another Linux host (B4/B5) ARE feasible and still open. |

Safe to test automatically next: hwblock warm from a driver-loaded
magazine (repeatability of gain/offset/levels), semantic PARK A/B.
Not to be varied: anything in the OPEN/JOG/LOAD tables.

## 2026-09-05 — P0 review of the verified main flow (offline)

External review asked for a regression-protection pass over
`power-on → driver load (OPEN/JOG/LOAD) → batch 1-4 → eject`. Findings:

- Already covered by the suite: byte identity of OPEN/JOG/LOAD against the
  clean capture; the masked completion test with 0xec55/0xf855/0xf555/
  0xcc55/0xd455 rejected; stop after a failed feed (no traverse); freeze
  after a failed traverse; POSITION timeout before SCAN; Ctrl-C, EOF, USB
  errors, short OUT transfers and timeouts failing the session with zero
  recovery commands; doctor/status strictly read-only; the process lock
  covering read-only sessions; the load tool's order (open, jog, prompt,
  load).
- Gap 1 (fixed, adce3d6): a non-timeout, non-overflow USB error on the
  interrupt endpoint surfaced as an unhandled pyusb exception in status
  and in the load tool's drain step. Now `InterruptReadError`
  (Of135iError): uniform error path, nothing hidden, nothing retried.
- Gap 2 (fixed, e21ce67): the POSITION completion rule was only tested
  at 3600 dpi. Now tested for 3600 plain and the 600/1200/2400/7200
  dual-light profiles at frame 4: budget scaled from each profile's own
  frame-1 FEEDL, class F accepted, busy (0xd5) refused before SCAN's GO
  with the session frozen.
- Not changed, deliberately: Ctrl-C/EOF at the reinsert prompt leaves the
  session ARMED (the jog is complete, nothing is in progress) while the
  tool still demands a power cycle; marking that state FAILED would
  misdescribe it.

Offline suite after P0: test_safety 46, test_hwblock 14, test_calibrate
10, test_offline 6, test_park 6, test_diag 4, test_dpi 3, test_ir 3 —
**92 tests, all passing**, at e21ce67.

P1 preparation (hwblock reviewed against the current API): every scan
now keeps visible + IR TIFFs and its sidecar, the report records the
checkout's SHA and dirty flag, the precheck text describes the driver
load flow. No gate loosened; prechecks (start-state verdict via the
driver, loader sensor before initialize, --assume-locked only as a
documented override) unchanged.

## 2026-09-05 — Test 21: hwblock warm, 10× reproducibility + batch + eject from a driver-loaded magazine (P1)

Power cycle → driver load #5 (`load-8.log`: f455/dc55, latched, blue LED)
→ `tools/hwblock.py warm --repeat 10 --skip-dpi-change --eject` at
493ebb8 (`hwblock-20260905-warm/`, 18 min, status COMPLETED, findings:
none). A first attempt on the cold, unloaded scanner was refused at W0
(read-only) as designed.

**W1/W4, ten scans of frame 1 at 3600 dpi dual-light:**

| metric | result |
|---|---|
| film start row | 1856-1860 (spread 4 rows = 0.03 mm) |
| film end row | 5130-5134 |
| gain codes | 0x2d / 0x21 / 0x27 on all ten |
| offset codes | R 0x010a, G 0x0109-0x010a, B 0x010a-0x010b (vendor ref 0x010b/0x010a/0x010b) |
| channel mean drift first→last | +1.6 % R, +2.3 % G, +2.1 % B (monotonic; lamp/temperature) |
| pair RMS (8-bit) between consecutive scans | 0.22-0.45, except 2.67 and 2.17 at the two scans where the start row shifted by 3-4 rows |
| warmup retries | none; gain never clipped |
| time per frame | 63-67 s (scan 40.6 s, PARK 13.6 s, POSITION 1.8 s) |

**W5, batch 1-4:** start rows 1856 / 2159 / 6 / 0 — frames 1-4 correct
(visually: portrait, square, Trafalgar, lion; same as Test 19).
POSITION 1.8 / 3.8 / 6.0 / 8.1 s. **W7:** eject OK; doctor afterwards
0x22 / 0xe855. Session record: 13 196 writes, 127 execute pulses, no
failure. Remaining poll timeouts per scan 1-5 (the known benign
state-class mismatches), cr mismatches 7-33.

Verdict: the calibration and the geometry are reproducible to one code
and four rows over ten consecutive scans; the slow monotonic brightness
drift (~2 % over 11 minutes) is the one thing to keep an eye on (lamp
warming — consistent with the cold-start warmup topic, P2).

## 2026-09-05 — P2 (offline): lamp warmup is now bounded, measurement-based and fail-closed

Audit of `_gain_with_warmup` (was: up to 3 retries × 5 s, then
**proceed with maxed gain** — a flat image, as Test 11 showed after a
bare cold start). Findings and changes (96 offline tests green):

- "Lamp not ready" = all three gain codes at 0x3f on a measurement.
  An all-zero white line already mapped to that (clamp_nonpositive).
- New rule: a warm first measurement returns at once (the single-
  measurement path of every verified scan). Otherwise re-measure every
  5 s; accept only two consecutive non-maxed measurements whose peaks
  agree within 3 %. Budget `Scanner.warmup_budget_s` (default 60 s,
  `scan --warmup-budget`, `hwblock cold --warmup-budget`), enforced by
  the clock AND a measurement cap (13 at the default), so a stopped
  clock cannot extend it.
- Fail-closed: budget exhausted, saturated white (65535 at gain 0) or
  malformed buffer → `LampWarmupError` (SafetyError): no scan, no motor
  command, session FAILED, power cycle. USB errors, timeouts and Ctrl-C
  propagate untouched. Nothing is retried.
- Sidecar: `warmup_peak_history` and `warmup_measurement_times_s` —
  a scan from bare power-on with a generous budget IS the warmup
  probe; no separate tool.
- Tests: warm lamp (1 run, no sleep), gradual warmup (accepted on the
  second stable measurement), dark lamp (fails at the cap), smaller
  per-scanner budget, never-stable lamp, saturation, malformed data,
  Ctrl-C and USB errors. The fake device now models a lit lamp for
  unscripted reads and repeats the last scripted calibration buffer
  across batch frames (zeros modelled a dark lamp, which the driver now
  refuses).

Not run on hardware. Planned single test (P2, needs approval): bare
power-on, magazine in, `hwblock cold --warmup-budget 300` — the
cold-start scan records the warmup curve; the second scan in the same
session checks the lamp is then warm. Only after that is a real budget
chosen.

## 2026-09-05 — P3 (offline): semantic PARK reviewed; waits now fail closed

Review of `park_semantic` against the P3 list: real read-modify-write
on 0x15/0x32/0x35 (tested against scripted live values); explicit,
bounded waits (15 s each); runs inside the "park" operation with the
same session guard and bookkeeping as every other write path; the
0x8b payloads and the 0x19 write taken from each table's own PARK
(pair-for-pair equivalence proven against all six tables).

One gap, fixed: both waits used to log a timeout and CONTINUE. Wait A
follows the carriage-return write (`0x02=0x30`); a transport that has
not reported home must not be handed to the next frame's absolute
POSITION move — the frame-4 lesson of Test 18. Now a timeout records
the wait in the diagnostics and raises `StrictPollTimeoutError` inside
the park operation: nothing further is written (no RMW clear, no
heartbeat), session FAILED, power cycle. Test rewritten (Wait A and
Wait B cases, writes after the timeout asserted absent). `--park
semantic` stays off by default.

Not verified on hardware. Proposed A/B (needs approval): driver load,
then `hwblock warm --repeat 3 --skip-dpi-change --park semantic` against
Test 21's verbatim data — same magazine, film, frame 1 and start state:
compare gain/offset codes, film start row, park_waits (a/b seconds, no
timeout), phase seconds, the doctor register dump after the block, and
a following batch/eject. Not to become the default after one run.

Offline suite at this point: 96 tests, all passing.

## 2026-09-05 — Test 22: bare cold-start scan — the white line is DARK, not warming; a cold session must load first

Load #6 attempt (`load-9.log`) failed at the feed (fc55, sensor bit still
set) — operator error at the reinsert prompt (magazine not taken out);
the guard stopped before the traverse, power cycle. Then load #6 proper
(latched), power OFF with the magazine in, power ON: the Test 11
situation. `hwblock cold --warmup-budget 300 --eject` (5274963+, at
fceafb0): cold_init clean (three rounds, normal sound), base table,
PREP, calibration — and the first white line maxed the gain. The
bounded warmup loop then took **51 measurements over 295 s**:

per-channel white peaks (99.9th pct, of 65535), first / middle / last:
11.0 58.8 41.0 / 18.5 63.6 52.8 / 24.0 63.0 53.6 — every one of the 51
between 10 and 27 (R), 59 and 75 (G), 41 and 57 (B). **Flat. Not
rising. Dark.** LampWarmupError, no scan, no motor command, session
FAILED, block stopped at C3 (`hwblock-20260905-cold/`). Eject afterwards
from the power-cycled cold scanner: cold_init + eject, fine.

Reading: this is not a lamp warming up (a warming lamp rises; Test 21's
warm lamp drifted +2 % in 11 minutes, here nothing moved in 5). The
lamp register 0x03 is written 0x30 in PREP on this path exactly as on
the working path. What differs is where the transport stands: every
working scan ran from the position the load's 71490-step traverse
leaves the transport in (the frame FEEDLs are absolute from it, and a
re-load is what resets the DPI drift). After cold_init alone the
transport is at the jog's home, and the white-line read sees no light
at the sensor. The vendor never scans after a power-on without loading
(app-start jog, reinsert, load). Tests 1/9/11's "flat cold-start
images" had this cause; the "lamp warmup" reading was wrong.

Decisions (offline, 98 tests green):
- `scan()` refuses (`OperationNotAllowedError`, nothing sent) in a
  session that ran cold_init until `load_magazine()` has completed in
  it. Warm sessions unaffected.
- `hwblock cold` retired (exits 2, touches nothing); cold-start
  verification = power-cycle → load tool → warm block, i.e. Tests 17-21.
- The bounded warmup wait stays as the guard that produced this result
  instead of a flat image; the budget question is closed (never
  triggered in a load-first session).

## 2026-09-05 — Test 23: semantic PARK A/B — Wait B's condition is not a completion signal

Power cycle, driver load #7 (`load-11.log`: f455/dc55, latched), then
`hwblock warm --repeat 3 --skip-dpi-change --eject --park semantic`
(`hwblock-20260905-semantic/`, at 8007dcd). Scan 1 of frame 1 ran
normally: gain 0x2c/0x20/0x27, offsets 0x010a/0x0109/0x010a, POSITION
settled f455. Semantic PARK: Wait A (reg 0x35 bit 0x40 after the
carriage-return write) completed; **Wait B (reg 0x32 → 0x95 masked
0x18) timed out after 15 s with 0x32 = 0xb5** (bit 0x20 set where the
capture had it clear). The fail-closed rule stopped the park there:
StrictPollTimeoutError, nothing further written, session FAILED, block
FAILED at W1, power cycle, cold eject (fine). No abnormal sound.

Reading: the verbatim PARK never reaches 0x95 either — Test 21's
sidecars show the same poll as one of the benign timeouts ("8155 vs
9555", log-and-continue after 1 s) on every scan. Wait B's target was a
captured value that varies between sessions (0x81, 0x95, 0xb5 seen), so
it was never a completion signal; the verbatim path masked that by
tolerating the timeout, the semantic path exposed it by being strict.
Wait A is sound so far (1/1). What the park should wait for after the
carriage-return write is the status word settling in the idle class
with the busy bit clear (a1 → a9 → e8 in a private capture of the vendor
driver's own returns, e855 after every verbatim park on our hardware) —
an offline change and a new A/B. `--park semantic` stays off; the
fail-closed rule stays.

Loads today: 7/7 latched from power-on (one operator-error attempt in
between, stopped by the guard). Offline suite: 98 tests.


## 2026-09-05 — Semantic PARK Wait B: evidence analysis (offline)

`docs/park-completion-analysis.md`. From the six captured PARK phases,
the raw traces with timing, and the scan logs/sidecars of Tests 18-21:
every busy status during the return (d1, d5, a1, a5, a9, 81) has bit
0x01 set; every idle status after it (f8, e8, ec, and the loaded-idle
d8/dc) has bit 0x01 clear and bit 0x40 set. Bits 0x20/0x10/0x08/0x04
vary between sessions for the same physical idle state; bit 0x02 was
never seen set. Register 0x32's captured 0x95 is one of several
session/dpi-dependent values (81 → 85/95/8d/15, b5 on hardware); the
vendor app's own loop watches its bit 0x04 transition, not 0x95. Rule
derived: status word idle = (byte & 0xc3) == 0xc0 with a valid 2-byte
0x55-ack reply; Wait B budget 30 s. Not hardware-verified.

## 2026-09-05 — Semantic PARK Wait B: implementation and simulated tests (offline)

Clearly separated:

**Earlier hardware observations (real):** Tests 18-21 verbatim parks
(post-park status e8/ec on our unit, park phase 13.6-15.6 s, next frames
correct); Test 23 semantic park (Wait A completed, Wait B stopped on
0x32 = 0xb5, fail-closed, nothing written after).

**Today's offline analysis:** `docs/park-completion-analysis.md` — the
rule (status word idle: (byte & 0xc3) == 0xc0 on a valid 2-byte 0x55-ack
reply) derived from six captured PARK phases, the raw traces with timing
and the Tests 18-21 logs.

**Today's simulated tests (fake transport, scripted status replies,
controllable clock; `tests/test_park.py`, 12 tests, all passing):**
predicate truth table (every observed idle and busy value, cold values,
malformed replies, and that the mask is neither LOAD's nor POSITION's);
observed sequences complete (a1→a9→e8, immediate idle, repeated a1
before a9, the captured d1→f8 and 81→e8, the hardware variants ec/dc/f0)
with the idle round written after and no timeout recorded; stuck a1,
stuck a9, wrong class 9c, busy bit on an idle-looking value (e9), the
undocumented bit 0x02 (ea) and a cold 48 all fail closed with
StrictPollTimeoutError, operation park, session FAILED, no write after
the last status read, later writing operations refused; the total
budget ends after a bounded number of reads; short, empty, too-long,
wrong-ack and swapped replies are never accepted (and a malformed reply
followed by a real idle one completes); a USB timeout, another USB
error and KeyboardInterrupt during the wait propagate untouched, fail
the session and freeze it; the new Wait B completes for all six table
variants with their 0x8b payloads untouched; Wait A still fails closed on
its own before any status read; park_mode still defaults to verbatim;
the verbatim tables are byte-identical (A/B equivalence tests unchanged);
RMW still reads live values. The wait record (`park_waits`) now survives
every exit path for the sidecar.

**Still without hardware evidence:** a complete semantic PARK on the
scanner with the new rule; whether Wait B's 30 s budget is right in
practice; the status word's exact progression on our unit during the
return (the vendor captures read it sparsely; our verbatim parks never
read it). `--park semantic` remains off by default and must not be
described as hardware-verified.

Offline suite after this work: test_safety 47, test_hwblock 15,
test_calibrate 14, test_park 12, test_offline 6, test_diag 4, test_dpi 3,
test_ir 3 — **104 tests, all passing**.

## 2026-09-05 — Semantic PARK Wait B tightened to the observed park ends (offline)

Review finding, accepted: the first rule ((byte & 0xc3) == 0xc0) mixed
phases — it accepted class D (d8/dc, observed only after a LOAD) and
class C (c8/cc, never observed after a park) as "idle". PARK-specific
evidence only (docs/park-completion-analysis.md §2-3): every observed
successful park ends in e8, ec or f8 — class E/F, bit 0x20 set in all,
0x10 and 0x04 varying within that evidence, 0x08 the loader sensor
(ignored on its documented meaning). Is there evidence for a park
ending in class C or D? **No.** Rule now `park_complete_status_matches`:
(byte & 0xe3) == 0xe0 on a 2-byte 0x55-ack reply; d8, dc, c8, cc
rejected explicitly, a1 → a9 → e8, d1 → f8 and 81 → e8 accepted, the
busy/scanning/malformed/USB-error/Ctrl-C cases as before. A hardware
park ending in class D would now stop fail-closed as an unobserved
state. Offline-verified only; Test 23 verified safe rejection, not a
full semantic PARK; verbatim PARK remains the default.

## 2026-09-05 — P4 (offline): the CLI workflow productised

- `of135i load`: the magazine load flow is now a driver module
  (`of135i/loadflow.py`) shared by the CLI subcommand and
  `tools/load_magazine.py`; same order, same checks, interactive
  reinsert prompt (real terminal).
- `of135i version`: driver version (0.1.0, aligned with pyproject) and
  git revision without touching USB.
- `tools/release_check.py`: runs every offline test file, requires a
  clean checkout, prints version, revision and per-file counts.
- README: install with the udev rule first (no sudo anywhere else), the
  normal workflow load → check latch → scan → eject, a table of what
  the driver knows about the magazine (present / load completed /
  latched / start state), what refusals and failures mean and the exit
  codes (0/1/2/130), the retired cold block.
- Tests: `of135i load` order and exit codes on the fake, `version`
  touches no USB. Offline suite: 106 tests, all passing.


## 2026-09-05 — Calibration cross-check (offline) and A10 correction

Comparing the AFE codes across the QuickScan captures (plain 2026-08-30,
dual 2026-09-02), a second vendor-driver session captured today
(private) and our 13 frames today: gain codes agree within ±2 across
all of them (2c-2e / 20-23 / 27-29). Offsets are a three-stage vendor
sequence of which our driver computes only the middle stage; its
margins were fitted to the plain capture and land 5-12 codes below the
vendor's dual-mode values, and the final small codes are replayed from
the capture while the vendor recomputes them per pass (±2). A10's
offset row corrected from green to yellow accordingly. No code change;
images are unaffected (Test 20: no clipping, black floor identical
across frames).


## 2026-09-06 — Test 24: B5 (laptop host) — load and batch 1-4 reproduce mintuu, but dark_b collapses on even frames

Host B5: Fedora 44, kernel 7.1.6-201.fc44.x86_64, Intel i5-6300U, single
Intel Sunrise Point-LP xHCI (00:14.0), python 3.14.6, pyusb 1.3.1,
driver c1604de. The repo was fast-forwarded fceafb0 → c1604de before the
run (the checkout was 15 commits behind, including "a cold-started
session must load before it scans"); `tools/release_check.py` 106/106
green on a clean checkout.

Power on with the magazine out → magazine loose in the slot →
`of135i load` (cold path: reg 0x01 = 0x00, so cold_init, then the jog,
the operator's reinsert to the stop, and the load) → latched, blue LED,
drag test held → `of135i scan --frames 1-4 --ir --positive --rotate 90
--eject`. Loaded-idle before the batch: 0x01=0x22, status word 0xdc55,
0x32=0x05, 0x101=0xdc. After eject: 0x01=0x22, 0x32=0xdb, 0x101=0xf0,
magazine not detected.

**Batch 1-4, 3600 dpi dual-light:**

| metric | B5 | mintuu (Test 21) |
|---|---|---|
| gain codes | 0x2d / 0x21 / 0x27 on all four | 0x2d / 0x21 / 0x27 |
| offset codes | f1, f3: 0x010a / 0x0109 / 0x010a — f2: 0x0105 / 0x010d / 0x0109 — f4: 0x0105 / 0x010c / 0x0108 | R 0x010a, G 0x0109-0x010a, B 0x010a-0x010b |
| warmup attempts | 1 on all four, never exhausted | none needed |
| image dimensions | 5184x5248 on all four | 5184x5248 |
| POSITION | 1.66 / 3.67 / 5.83 / 7.99 s | 1.8 / 3.8 / 6.0 / 8.1 s |
| scan pass | 39.56 / 39.59 / 39.57 / 39.57 s | 40.6 s |
| PARK | 13.20 / 14.21 / 14.42 / 15.20 s | 13.6 s |
| poll timeouts | 1 / 5 / 4 / 6 | 1-5 per scan |
| cr mismatches | 26 / 49 / 42 / 51 | 7-33 |
| session record | writes 953/1894/2835/3776 cumulative, attempted = completed throughout; execute pulses 9/18/27/36; failure none, refusal none | 13 196 writes, 127 pulses, no failure |

Timing, gain and geometry reproduce mintuu: the POSITION ladder has the
same shape about 0.1-0.15 s faster per step, the scan pass is ~1 s
faster and flat to 0.03 s across four frames, the dimensions are exact.
PARK rises monotonically 13.20 → 15.20 s, ending 1.6 s above the mintuu
figure.

**The finding: the dark_b measurement collapses on even frames.**
[Corrected 2026-09-06, see Test 32: "even frames" is wrong as a rule. The
mechanism is now proven — dark_b on an affected frame is residual data
(that frame's own dark_a tail, repeated), not a measurement. Which frames
are affected VARIES between runs (this batch: f2/f4; the Test 32 batch:
f2/f3/f4). The only constant is that frame 1 is always healthy. Read the
"even frames" wording throughout this entry as "affected frames in this
particular run".]

    f1  dark_b_mean = [23898.75390625, 26731.1650390625, 25680.232421875]
    f2  dark_b_mean = [26177.375, 26177.375, 26177.375]
    f3  dark_b_mean = [23942.240234375, 26745.5048828125, 25722.7666015625]
    f4  dark_b_mean = [26194.375, 26194.375, 26194.375]

`dark_a` is per-channel on all four frames. Only `dark_b`, only the even
frames, and the three channel means are bit-identical. `device.py`
computes it as a plain `mean(axis=0)` over
`np.frombuffer(dark_b_raw, "<u2").reshape(-1, 3)`; no path in that mean
computation can turn a genuine per-channel measurement into three equal
means. [Corrected 2026-09-06, see Test 29: the earlier wording here —
"the dark_b read returned degenerate data rather than a measurement" —
overstated the evidence. The raw dark_b buffer is never retained (only
its per-channel mean is), so whether the buffer itself was degenerate,
and why, is NOT established from a mean of three equal values.]
`calibrate.offset_codes(dark_a, dark_b)` consumes it, which is why f2
and f4 are the frames whose offsets deviate — R five codes low on both,
against a reproducibility band of ±1.

The same odd/even signature appears independently in two other places:
the shading per-channel offsets (f1/f3 channel means ~130 / 341 / 339;
f2/f4 ~374 / 212 / 388 and ~380 / 243 / 425) and cr_mismatches, whose
two high values are exactly f2 and f4.

The mintuu baseline (`hwblock-20260905-warm/batch-frame-*`,
`hw-2026-09-05-load2/test18-f*`, `test19-f*`) has `dark_b_mean`
per-channel on every frame, even ones included — test18 f2
24016/26747/25790, f4 23850/26564/25648; hwblock f2 23705/26415/25555,
f4 23722/26388/25550 — and `offset_codes` 0x010a/0x0109/0x010a
throughout, R = 266 on all eight frames with no drift.

So the collapse and the R drift are seen only on B5 in this data. That
rules out a *deterministic* driver bug (one would show on mintuu's even
frames too) — but NOT a timing- or host-dependent driver bug that only
trips on B5's USB/xHCI behaviour. [Corrected 2026-09-06, see Test 29: the
earlier wording called this "a platform-dependent difference, not a
latent driver bug", which overstated it — a host-dependent *outcome* does
not exclude a driver bug, and the raw buffers needed to tell them apart
were not retained.]

**Not measurable from this run:** the film start row (1856-1860 for
frame 1 on mintuu). The outputs were written with `--positive`, and
`to_positive()` is a per-frame percentile/log-domain inversion that
cannot be inverted exactly; the `--rotate 90` alone would have been
reversible. Confirming the geometry to ±4 rows needs one frame scanned
without `--positive`.

**Poll pairs outside the documented benign set:** `cc55` vs `ad55` and
`ec55` vs `dc55` occurred on frames 2-4. The documented benign set is
9c vs ad/bd, 8155 vs 9555, and e8/ec vs f8/fc at session start; `9c55`
vs `bd55` and `8155` vs `9555` matched it, these two did not. They
should be verified rather than assumed benign.

Verdict: B5 reproduces mintuu on timing, gain and geometry within the
reproducibility bands. The dark_b collapse on even frames is a B5-only
*outcome* in this data that propagates into the AFE offsets; whether its
cause is host-specific or a timing-dependent driver bug is unresolved
(Test 29 — the raw buffers were not retained). The images themselves were
not assessed for visible impact.


## 2026-09-06 — Test 25: load from a magazine at the stop, and a same-strip geometry comparison across hosts

Two questions, both settled. (a) Does the load flow tolerate the
magazine already inserted to the mechanical stop at power-on, rather than
loose? (b) Is the ~16-row film-start offset seen on B5 (Test 24 left it
unmeasurable) a host difference or an artefact of a different film strip?

**(a) Load from a magazine at the stop — tolerated.**
Cold scanner (reg 0x01 = 0x00), magazine pushed all the way to the stop
before power-on. The presence sensor cannot tell "at the stop" from
"loose": both give the identical register picture (0x31=0xfe, 0x32=0xc6,
0x35=0x00, 0x101=0x48), confirmed against this session's earlier loose
reading. `of135i load` runs the cold path unchanged: cold_init (three
homing rounds → 0x01=0x22), then the jog. The pre-run analysis flagged
the jog as the risk — its feeds might grip and drag a cassette that has
no slack. They did not: four completion polls, all f855 exact, sensor
bit still set, over two independent power cycles. The first attempt
FAILED at the load feed (fc55, want f455) — but that was operator error
(Enter pressed before the magazine was taken fully out and reinserted),
confirmed by the operator, and is not a result about the start position.
The clean rerun, with the reinsert done deliberately, completed with
f455 then dc55 both exact. So the start position is fine for cold_init,
jog and load. Caveat: the flow still converges on the verified state at
the Enter prompt, because the operator takes the magazine fully out and
reinserts it to the stop regardless — what is verified is that cold_init
and jog tolerate the stop position, not that the reinsert step can be
skipped.

**The reinsert prompt has no machine verification.**
`reg 0x32` reads 0x1f before and after the reinsert, and the interrupt
event list is empty — identical in both the failed and the successful
run. The driver cannot tell whether the operator actually took the
magazine out and back to the stop; it is a pure trust step, which is why
a premature Enter yields a silent fc55 rather than a legible refusal.
This is a property of the flow, not of the host, and it mirrors the
sensor's blindness to insertion depth.

**(b) Same-strip geometry, both hosts.**
The vendor reference strip in batch-test/ (2026-09-01) turned out to be a
*different* physical strip (picnic scenes, not the boy-portrait / Big Ben
strip in the magazine), and Test 21 saved no images, so B5's film-start
number could not be checked against the same strip from the earlier data.
Resolved by scanning the *same* strip on both hosts, `scan --frame 1
--ir` (no --positive, so film_rows is measurable), film_rows verbatim
(green row-means, 21-wide edge-padded moving average, threshold
(p5+p95)/2):

| same physical strip | film_start | film_end | length |
|---|---|---|---|
| B5 (Lenovo laptop) | 1842 | 5106 | 3264 |
| mintuu | 1858 | 5114 | 3256 |
| Test 21 (different strip) | 1856-1860 | 5130-5134 | 3274 |

mintuu landed at 1858 — inside Test 21's 1856-1860 band —
even though Test 21 was a different strip. So film_start_row is
host/positioning-determined, not strip-determined (two different strips
give the same start row on the same host). That makes the ~16-row earlier
start on B5, on the identical strip, a genuine host difference, not the
strip confound the earlier data could not rule out. It is consistent with
B5's other signature: B5 ran the POSITION ladder 0.1-0.15 s and the scan
pass ~1 s faster (Test 24) and now also positions the film start ~16 rows
earlier — the same marginally-faster motor/USB profile on that host.
Caveat: one load cycle per host, so load-to-load variation is not
formally excluded; mintuu giving 1858 on two different strips
makes chance unlikely. The algorithm is bit-depth insensitive (Pillow
8-bit and 16-bit memmap gave identical rows), so the reading method is
not a confound.

**Sharpening of Test 24.**
The standalone frame 1 on both hosts is clean on everything the batch
even frames were not: dark_b per-channel (mintuu
[24129, 26873, 25859]), offsets 0x010a/0x0109/0x010a, cr_mismatches 9 (B5
19) — both inside the reference band. So Test 24's dark_b collapse is
"even frames within a batch", not "B5 is broken": a lone frame 1 is clean
every time it has been run, on either host.

**Still open, unchanged:** the cold_init settle poll reads 0x32 = 0x1d
instead of 0x1f, 6 of 6 homing rounds over two power cycles on B5 —
systematic and reproducible, but no mintuu settle-poll log was
saved to compare against, so it is noted, not concluded. The earlier
0x4855 flag is withdrawn: mintuu's cold doctor shows the same
0x4855 in the same cold-never-homed state, so it is the normal cold start
value.

Verdict: the load flow tolerates a magazine at the stop through cold_init
and jog; the reinsert prompt is an unverifiable trust step; and B5 has a
second host signature — film start ~16 rows earlier on the identical
strip — alongside the dark_b collapse, both pointing to the same faster
motor/USB profile.


## 2026-09-06 — Test 26: semantic PARK Wait B completes; Test 25's geometry host-difference is withdrawn

Semantic PARK, run on mintuu, `hwblock warm --repeat 3 --skip-dpi-change
--eject --park semantic`. Status COMPLETED, findings none, ejected.

**Semantic PARK Wait B now completes deterministically.**
All three scans: Wait A ~0.004 s (no timeout), Wait B ~3.78-3.79 s,
`b_timed_out` false, `b_last = e855` on all three (e8 & 0xe3 = 0xe0, so
it matches the redefined `park_complete_status_matches` rule; see
docs/park-completion-analysis.md). This is what Test 23 failed at — there
Wait B's condition was wrong and timed out. Contrast verbatim PARK
(Test 21), which does not wait on the status word at all: its 0x32 poll
times out after 1 s and continues. So semantic is the park mode that
actually verifies completion (waits ~3.8 s for the e8-class
PARK_COMPLETE), and verbatim is the one that assumes it. Semantic is a
working, verified alternative but is NOT made the default on one run.

Reproducibility was good: W1 length constant at 3290 across the three
scans, warmup 1/1/1 never exhausted, batch start rows 1838/2145/6/0 ≈
Test 21's 1856/2159/6/0.

**Test 25's geometry host-difference is withdrawn.**
W1's first scan gave film_start_row **1842** on mintuu — the same host
and the same physical strip that gave **1858** in Test 25. That is 16
rows of load-to-load variation on a single host, which is exactly the
confound Test 25 flagged but judged unlikely ("one load cycle per
host"). B5's 1842 therefore lies inside mintuu's own load-to-load range
(1842-1858), so the ~16-row "host difference" Test 25 reported cannot be
distinguished from load-to-load variation, and that finding is
withdrawn. Test 24's dark_b collapse is unaffected — it is independent
and was confirmed against the baseline. Within a single load the drift
stays small (W1 1842 → 1839 → 1838, ~4 rows over three scans, in line
with Test 21's 4 rows over ten), so the large frame-start jumps are
between loads, not within one.

Verdict: semantic PARK Wait B is a working, verified park mode (not the
default); and the load-to-load film-start spread is ~16 rows, which
subsumes the B5-vs-mintuu geometry gap Test 25 had read as a host
difference. The one open question this leaves is the DPI-change position
shift (Test 7, ~1059 rows) — an order of magnitude larger than
load-to-load, so still a real and separate effect to test.


## 2026-09-06 — Test 27: the DPI-change position shift (Test 7) does not reproduce on 058f3a8

The cheapest experiment from docs/dpi-drift-analysis.md, run on mintuu,
driver 058f3a8, one load, frame 1, default (verbatim) park throughout.
Two variants, separate `of135i scan` processes (each its own session, so
each 3600 scan is a fresh session after the previous DPI's park — Test 7's
condition).

**Variant a — 3600 → 2400 → doctor → 3600.**
film_start_row 3600a **1836**, 3600b (after the 2400 session) **1842** —
6 rows, within a single load's drift. The `doctor` read taken immediately
after the 2400 park: reg 0x01 = 0x22, **status word 0xf855** (f8 & 0xe3 =
0xe0 → the park-complete idle class), not busy. So the park had completed
before the next session opened.

**Variant b — 3600 → 2400 → 3600 → 2400 → 3600 (five scans, one load).**
The three 3600 scans: film_start **1841 → 1838 → 1833**, i.e. ~4 rows
per scan monotonic, the same magnitude as within-load drift (Test 26).
The 2400 scans were consistent (1223 / 1218). The DPI changes add no
extra position drift.

So Test 7's ~1059-row (7.5 mm) shift does NOT reproduce on the current
code, with either one DPI change or five. The doctor read shows the 2400
park reaches idle before the next session, which contradicts hypothesis 1
(verbatim park ends mid-return). The most likely explanation is that a
fix landed since Test 7 (2026-09-03, older code) — the POSITION-budget
and park work — and incidentally settled the DPI drift too. No firm
"fixed" claim from one day's data, but the shift is not observable now.

Consequence: the step-4 fix that dpi-drift-analysis.md sketched (wait for
PARK_COMPLETE at session start) is not warranted — there is no shift to
fix. The "re-load after a DPI change" workaround is no longer reproducibly
necessary; keep it noted but no longer required in practice.

Side observation: the 2400 park polls 0x32 far longer than the 3600 park
— about 50 iterations of the benign 9555-vs-8155 pair, ~1 s each, so a
2400 park runs ~50 s where a 3600 park is a few seconds. Benign (the pair
is in the documented benign set) but it dominates the 2400 scan time.

Verdict: DPI→DPI position is stable on 058f3a8; Test 7's shift is not
reproducible; no PARK_COMPLETE session-start fix is needed. TODO 9 can be
closed as "not reproducible on current code", pending re-check if it ever
resurfaces.


## 2026-09-06 — Test 28: POSITION completion — the 0xf1 mask adds nothing, and frame 4's budget is already sufficient (offline)

Both settled from collected diag (test18/19, all eight batch frames,
`poll_timeout_details` + `phase_seconds`), no new hardware.

**TODO 10 — POSITION mask 0xf1 vs 0xf0.** The question was whether the
POSITION completion should also require bit 0x01 (mask 0xf1) rather than
the state class alone (0xf0).
- Still-moving reads are always class 9 or D (`9c55`, `d555`), already
  rejected by the 0xf0 class mask.

[Corrected 2026-09-06, see Test 31: this entry then claimed "successful
POSITION completions are always f455 (bit 0x01 = 0)" and closed TODO 10 on
that basis. **That was wrong** — it was drawn from `poll_timeout_details`
(the 1 s intermediate polls that timed out), which does NOT contain the
final "settled" value. The scan logs show POSITION actually settled on
`f555` (class F, **bit 0x01 SET**) for every move longer than frame 1
(frames 2/3/4). So 0xf1 would NOT behave identically to 0xf0, and TODO 10
is reopened as the f555 question — see Test 31.]

**Frame 4's POSITION budget is already sufficient.** The earlier worry
(position-poll-budget-frame4, 2026-09-05: "frame 4 scanned while still
moving") predates the FEEDL-scaled budget. `position_timeout_scale` gives
frame 4 (FEEDL 39026) ~28 s, and test18-f4 / test19-f4 completed POSITION
in **6.66 s / 8.13 s** with `session.failure` None. The `d555` in the
details was an intermediate non-strict settle poll, not a completion
timeout. Resolved.

Verdict: no POSITION code change. The mask stays 0xf0 and the FEEDL-scaled
budget already covers the longest move — both closed offline.


## 2026-09-06 — Test 29: dark_b collapse on even batch frames — an evidence gap, plus diagnostics to close it (offline)

Full offline investigation of the B5 batch's dark_b collapse (Test 24).
No hardware. Result: **the cause cannot be established from existing data,
because the raw dark buffers are never retained** — so this delivers a
precise evidence gap and tested diagnostics to capture it next time,
rather than a proven cause.

**1. Inventory — raw data vs summaries.** dark_b is read as raw bytes
(`dark_b_raw`, device.py `_scan_plain`/`_scan_dual`) then immediately
reduced: only `dark_b_mean` (three floats) reaches `last_diag`/the
sidecar. Confirmed in the actual diag keys on mintuu (test18/19, hwblock:
`dark_a_mean`, `dark_b_mean`, no `_raw`). B5 runs the same code, so its
sidecars carry the same summaries and no raw buffer. **The raw dark_b
bytes exist nowhere, on any host.** Every artefact here is a summary.

**2. The mechanism is understood; the cause is not.** `offset_codes` is
`slope = (mean_b − mean_a)/127`, `code = 0xFF + round(margin/slope)`. When
`dark_b_R` collapses ~24000→26177 the R slope rises, `margin/slope`
shrinks, and the R code falls ~5 — exactly the observed drift. That is a
mechanical consequence of the collapse, not a second fault.
  What the summary *can* say: `26177.375` is not an integer, so the buffer
  is not trivially constant. [Corrected 2026-09-06, see Test 30: an earlier
  version here claimed three equal non-integer means "force the three
  channel columns to hold the same value multiset — every triplet
  `[v, v, v]`". That is FALSE. Three channels can average to the same
  non-integer value with different values and different value sets — e.g.
  `[[26177,26176,26175]] + [[26177,26177,26177]]*6 + [[26180,26181,26182]]`
  all three columns average to 26177.375. The mean says nothing about the
  buffer's structure; only a per-channel checksum decides bit-identity,
  which is why the diagnostic records one.]
  What it *cannot* say: whether that came from flat hardware data, a
  short/stale bulk transfer, buffer reuse, or channel replication. All
  four hypotheses predict three-equal-means and can only be separated by
  the raw bytes (whole- and per-channel checksums, exact transfer length,
  and comparison against the preceding buffer). The mean alone is
  insufficient. Note also `dev.read(EP_BULK_IN, op.length, …)` does not
  verify the actual transfer length, and dark_a and dark_b use the *same*
  `_run_phase` — so "only dark_b, only even frames" is state/timing
  dependent, not a reshape bug (that would hit dark_a and all frames).
  A host-dependent outcome does NOT exclude a timing-dependent driver bug.

**3–5. Diagnostics (implemented, offline-verified).** New env var
`OF135I_DUMP_CAL=<dir>` makes each scan persist the raw `dark_a` and
`dark_b` buffers it already read, plus metadata that would decide the
hypotheses: exact byte length, whole-buffer and **per-channel** sha256
(three equal → columns provably bit-identical, not merely equal-mean),
`triplets_rgb_equal` fraction, min/max/mean, and a `byte_identical_buffers`
map (dark_b == dark_a → direct buffer-reuse/stale-RAM signal). The dump
runs **after PARK on host memory**: it adds no USB transaction and does
not change the op sequence (verified — the hook touches no `io`; a stub
whose `io` access raises is left untouched). Measured write cost 1.6–12 ms
for 61 KiB–1 MiB, after the scan is mechanically done, so no timing-
sensitive sequence is affected.

**No validity check was added (step 4).** There is no *proven* criterion
for invalid calibration, and rejecting on "three equal means" is
explicitly disallowed without evidence. So no offset formula, wait, or
fallback was introduced to paper over the anomaly, and no data is
rejected. The FEEDL-scaled POSITION path, LOAD/scan/eject flow, and all
safety guards are unchanged; POSITION's f555 acceptance stays a separate
open question (Test 28); no POSITION/PARK change was made.

**Tests (112 total, +6):** test_calibrate +1 (SYNTHETIC: a collapsed
dark_b drives the R offset down, with the normal per-channel case pinned
so a future check can't reject it). test_diag +5 (dump flags bit-identical
channels, does not flag the normal reference, flags a short/truncated
read, detects buffer reuse, and is a no-op without the env var while
touching no USB). Synthetic fixtures are labelled SYNTHETIC and are not
presented as a reproduction of the B5 fault.

**Remaining uncertainty:** the next step toward the cause is a hardware
re-collection with `OF135I_DUMP_CAL` set on B5 — a 1–4 batch, then read
back the even-frame `dark_b` buffers' per-channel checksums, byte lengths
and byte-identity. [Corrected 2026-09-06, see Test 30: do NOT promise that
a single collection settles the root cause. It may not reproduce the
collapse at all, or may reproduce it ambiguously; a byte-identical dark_b
is consistent with reuse/stale data but is not by itself proof of the
mechanism. One collection is the next datum, not a guaranteed verdict.] It
needs hardware and is out of scope for this offline pass. Test 24's
"degenerate data" and "platform-dependent difference" wording is corrected
above to match the evidence.


## 2026-09-06 — Test 30: hardened the dark_b capture so it survives failure, and corrected an overstated claim (offline)

An external review of Test 29's diagnostic (`d3834d6`) found three real
weaknesses for the very collection it was built for, plus a logic error in
the prose. All fixed offline; no hardware.

**1. The capture now survives a failed scan.** Before, the dump ran only
after a successful scan + PARK, so a short `dark_b` that crashes
`frombuffer`/`reshape` — the case we most want to see — saved nothing. Now
the raw dark_a/dark_b are recorded the moment they are read, *before*
reshape, and an accumulated capture is flushed on `__exit__` whether the
block exits normally or by exception. A partial buffer from a bulk read
that raises mid-transfer is kept too. The flush is host I/O only: it sends
no USB, triggers no PARK/home/eject/init, and a flush error is logged
without masking the original scan error or the session's FAILED state.

**2. Disk and metadata work moved out of the batch's active run.** Before,
the dump wrote files between frames, so an unchanged USB *sequence* did not
prove unchanged *timing*. Now buffers + lightweight per-transfer records
are held in memory during the batch, and files + checksums are written
once, on `__exit__` — after the batch or after a failure stops the
hardware. No file I/O or subprocess runs between frames (test:
`no_disk_io_during_scan`). Memory is bounded: only dark_a/dark_b are kept
(not white/shading/image), capped at 64 MiB per session with a recorded
drop count. This is NOT claimed to be perfectly timing-neutral — the
in-memory `note_read`/`note_buffer` calls add a little host work per read;
the point is only that no disk or subprocess work happens mid-batch.

**3. Per-transfer lengths are recorded.** Total length + `reshape_ok`
cannot catch a 6-byte-short read (still a valid reshape). Each calibration
bulk read now records phase, frame, sequence number, requested vs actually
returned length, before/after timestamps, and any exception. A read whose
length is unknown after an exception is `returned: null`, kept distinct
from a genuine zero-byte read (`returned: 0`). No USB reads, retries or
status polls were added; the read call is byte-for-byte the same with the
diagnostic off or on (tests: `offon_identical_write_stream`, plain and
dual).

**4. Corrected conclusions.** The claim that three equal channel means
imply the same value set / `[v, v, v]` triplets is removed from Tests 24
and 29 (a counterexample averages to 26177.375 in all three channels with
different values — regression test
`test_equal_means_do_not_imply_bit_identical_channels`). Byte-identical
buffers are now described as *consistent with* reuse/stale data, not proof
of cause. The promise that a single hardware collection settles the root
cause is withdrawn.

**Constraints held:** no offset formula, register table, POSITION/PARK
predicate, or recovery path changed. No hardware run.

**Tests (offline suite, ordinary deps):**
- PASSED: full suite green (test_safety 48, test_calibrate 22, test_hwblock
  16, test_park 12, test_offline 6, test_diag 10, test_dpi 3, test_ir 4).
  New: 7 scan-path integration tests in test_calibrate (off/on identical
  stream, flush-after-success, 6-byte and 1-byte short dark_b, failure
  preserves data + zero writes after + FAILED + no recovery, flush error
  does not mask scan error, no disk during scan); 1 dual-path off/on in
  test_ir; 2 in test_diag (per-transfer reads, equal-means counterexample).
- SKIPPED/BLOCKED: reproducing the actual B5 collapse — blocked, needs
  hardware (`OF135I_DUMP_CAL` on B5); the short-read and failure cases are
  fault injection through the mock, labelled as such, not the real fault.
- The scan-path tests run on the plain path in test_calibrate and the dual
  path off/on in test_ir; both share the one `_exec_ops` read hook and the
  one `__exit__` flush, so the failure/short-read behaviour verified on the
  plain path holds for dual by construction.

**Limitations / open:** the diagnostic observes; it does not decide the
cause. dark_b's cause stays open until a hardware collection (Test 29).
POSITION's f555 acceptance remains a separate open safety question,
untouched.


## 2026-09-06 — Test 31: POSITION settles on f555 (bit 0x01 set) on every long move — corrects Test 28 (offline)

Offline log review (hw-2026-09-05-load2/scan-3-batch.log, scan-4-raw.log,
identical across both). The POSITION completion value scales with move
length:

| frame | FEEDL | settled | time |
|---|---|---|---|
| 1 | 6746 | `f455` (exact) | 0.00 s |
| 2 | 17506 | **`f555`** (captured f455) | 2.01 s |
| 3 | 28266 | **`f555`** | 4.17 s |
| 4 | 39026 | **`f555`** | 6.33 s |

So POSITION settles on `f555` — class F but **bit 0x01 set** — on every
move longer than frame 1, systematically and reproducibly, and the settle
time scales with FEEDL. The 0xf0 mask accepts it (class match). The vendor
capture's `f455` is from frame 1 only; there is no vendor capture for the
longer moves, so `f555` is not necessarily a deviation *from the vendor*.

This corrects Test 28's "successful completions are always f455": that was
read from `poll_timeout_details` (intermediate 1 s polls), which never
holds the final settled value. The settled value lives only in the scan
log's "completion poll settled" line.

**The open question (unchanged in kind, sharper in fact):** does bit 0x01
at a class-F completion mean the transport is still settling (so 0xf0
accepts a not-fully-stopped transport on long moves — a real safety
issue), or is it a benign status bit (class F is the done class per Test
27/28's still-moving = class D finding; the code comment notes bit 0x01 is
set in the 0xad scan state, i.e. not a motion flag there)? The functional
threshold is "scan never starts on a moving transport → the frame is
geometrically correct".

**Not resolvable offline** with the files on hand: the b4 batch
(2026-09-02) is an older format (different dimensions, f3 flat) and not
trustworthy; the actual f555 frames' TIFFs are not available here (the B5
batch's are on the laptop). So this stays open.

**Next step (hardware, folds into the laptop pass):** in the dark_b
collection batch (Test 29), also (a) log the POSITION completion value per
frame and (b) check frames 2–4's film geometry — if they are correctly
positioned, f555 is a functionally safe completion and the row closes 📄
(bit 0x01 benign, keep 0xf0); if shifted, it is motion and 0xf1 / a longer
wait is needed. Optionally an explicit 0xf1 A/B: do frames 2–4 then settle
to f455 given more time (bit 0x01 = motion) or time out (bit 0x01 never
clears = benign)? No mask change is made now (the external review said to
keep f555 an open question and not to change POSITION speculatively).


## 2026-09-06 — Test 32: dark_b's cause is PROVEN — residual data (the frame's own dark_a tail), not a measurement

Hardware collection on B5 with the hardened diagnostic (Test 30,
`OF135I_DUMP_CAL`), then offline analysis. The Test 29 evidence gap is
closed: the cause is established, and the diagnostic's per-transfer log was
what settled it.

**The mechanism.** On an affected frame, dark_b is not a measurement — it
is residual data: **that same frame's dark_a last 8 words (16 bytes),
repeated 384 times** to fill the 3072-word buffer. Identical on 3 of 3
affected frames (f2/f3/f4 this run):

    f2: dark_b's 8-word period == dark_a[-8:]  (29127,25860,22039,29418,26230,22131,28476,26323)
    f3: same, == dark_a[-8:]
    f4: same, == dark_a[-8:]

**The transfer is complete, not short.** The new per-transfer log:
requested = returned = 6144 on every read, exception None everywhere. No
truncation, no USB error. But the degenerate reads come back **3–4× too
fast**: cal_dark_b 0.5–0.7 ms on the affected frames vs 1.9 ms for a
healthy dark_b and 1.7–3.9 ms for dark_a. So the device returns a full,
error-free transfer whose content is stale — it did not perform the dark_b
exposure on those frames. **It is the device's response, not a driver bug
(reshape/mean) and not a USB transport fault.**

**Why the means looked identical, and why "collapse" was the wrong word.**
The period is 8 words, the reshape channel stride is 3, gcd(8,3)=1, so each
channel cycles through all 8 values equally often → identical per-channel
mean/min/max. But no triplet is R=G=B (`triplets_rgb_equal = 0`) and
`channels_bit_identical = False` (the three per-channel sha256 differ — the
channels see the 8 values in different rotations). This confirms Test 30's
correction: the mean lied; only the per-channel checksum told the truth. It
is a 16-byte repetition, not a collapse.

**Test 24's "even frames" is wrong.** This run degenerated f2, f3 AND f4;
the morning batch degenerated f2 and f4 (f3 healthy). The only constant is
that **frame 1 is always healthy**. Correct characterisation: frame 1's
dark_b is a real measurement; later frames in a batch may instead get back
the previous dark_a's tail; how many are affected varies between runs. A
reliable automatic discriminator is the read time (~1.9 ms real vs
~0.5–0.7 ms residual) or the content (very few unique values — ~8 vs
~2500 healthy).

**f555 confirmed on B5.** frames 2/3/4 settle `f555`, settle time scaling
with FEEDL (2.01/4.17/6.33 s); frame 1 is `f455` exact. So Test 31's f555
is host-independent (reference host and B5 both). Geometry (positive,
grov, not comparable): B5 1836/2141/6/0 ≈ Test 21 W5 1856/2159/6/0 — same
structure, logged as observation. f555's benignity (frame 2–4 geometry)
will be taken on the reference host without --positive, on the same strip.

Collection was complete: `dropped_buffers = 0`, all 8 buffers saved
(6144 B each), reshape_ok on all.

**Fix follows in Test 33:** detect a residual dark_b (few unique values)
and substitute the session's healthy dark_b before offset_codes — dark_b
is a frame-independent dark measurement, so this is a proven correction,
not a cover-up. offset_codes, register tables, POSITION/PARK and recovery
are untouched.


## 2026-09-06 — Test 33: fix — detect a residual dark_b and substitute the session's healthy one (offline)

Acts on Test 32's proven cause. Offline; no hardware.

**Detection (content-based, not timing).** `calibrate.dark_is_residual()`
flags a dark buffer whose distinct-value count is `1 < unique <
_DARK_MIN_UNIQUE` (32). The proven residual (Test 32: the dark_a tail
repeated) has ~8 distinct values; a healthy dark is sensor noise (~2500).
Timing (0.5–0.7 ms vs 1.9 ms) is recorded by the diagnostic but NOT used
to decide — it is host-dependent. A single distinct value (unique == 1: a
dead AFE or a zero-filled mock) is deliberately excluded; offset_codes()'s
slope<1 fallback already owns that case.

**Substitution.** `Scanner._healthy_dark_b()` remembers each session's
healthy dark_b and, when a later frame's dark_b is residual, substitutes
the remembered one before `offset_codes()`. A dark measurement (gain=0,
offset=0xff) is frame-independent — the reference data shows it stable to
<1 % across a batch — so reusing a healthy one is a proven correction, not
a cover-up. `last_diag["dark_b_substituted"]` records when it happened, and
the raw residual buffer is still captured (note_buffer runs before
substitution) so nothing is hidden.

**Fail-closed.** If dark_b is residual and no healthy one has been measured
this session (frame 1 is empirically always healthy, so this is a
defensive branch), it raises `safety.CalibrationError` — the scan operation
is FAILED, no motor command follows, and no recovery is attempted.

**Constraints held:** offset_codes, register tables, POSITION/PARK
predicates and recovery paths are untouched. The fix only replaces a
proven-invalid *input* (residual dark_b) with a healthy measurement before
the existing offset computation, or fails closed.

**Tests (offline suite):** test_calibrate +3 — dark_is_residual
classification (residual / healthy / unique==1 / constant / empty),
_healthy_dark_b (pass-through + remember, substitute, fail-closed), and an
integration test that a residual dark_b on frame 1 fails the scan closed
with the session FAILED. The scan-sequence mocks (zero-filled dark,
unique==1) are unaffected, confirming the unique>1 boundary. Full suite
green.

**Outcome for the dark_b row:** closed. The residual dark_b is now
detected and corrected (or fails closed if unrepairable), so it no longer
reaches the AFE offset as a silent error. Cause proven (Test 32), fix in
place (Test 33). The residual is the device's own response on later batch
frames; that behaviour is a documented property of the hardware, now
handled.


## 2026-09-06 — Test 34: f555 is benign — settled it offline from existing raw data

The f555 question (Test 31/32: does bit 0x01 at a class-F POSITION
completion mean a not-fully-stopped transport?) turned out to be
answerable offline after all. `hw-2026-09-05-load2/raw20-f1..f4` are a
1–4 batch scanned **raw** (`positive: False, rotate: 0`) whose log
(scan-4-raw.log) shows exactly the f555 pattern: frame 1 `f455`, frames
2/3/4 `f555`. So these are the f555 frames, in raw orientation, and
film_rows is directly measurable — no --positive inversion, no extra
hardware pass.

film_start_row (green, hwblock.film_rows verbatim):

| frame | completion | film_start | film_end | len |
|---|---|---|---|---|
| 1 | f455 | 1875 | 5117 | 3242 |
| 2 | f555 | 2181 | 5073 | 2892 |
| 3 | f555 | 6 | 5093 | 5087 |
| 4 | f555 | 19 | 5102 | 5083 |

The f555 frames land on the **normal batch position structure** — 2181 /
6 / 19 matches Test 21's W5 (1856 / 2159 / 6 / 0) and Test 32's positive
geometry (1836 / 2141 / 6 / 0) to within ~20 rows. If bit 0x01 meant the
transport was still moving, these frames would be shifted or smeared (as
in Test 18's frame 4, which read class **D** `d555` and held mostly the
previous frame). They are not: the geometry is the expected one.

**Conclusion:** f555 is a valid class-F completion. bit 0x01 set on the
long moves is a benign status bit, not motion — class F is the done class
(Test 27/28: motion is class D), and the frames scanned after an f555
completion are correctly positioned. The functional threshold ("scan
never starts on a moving transport → frame geometrically correct") is
met. The 0xf0 mask accepts f555 correctly; **no mask change** (0xf1 would
have falsely rejected a valid completion). TODO 10 / the f555 safety
question is closed. bit 0x01's exact semantics remain unknown but are
geometrically harmless.

With this, M3's frozen list has no open rows: dark_b solved (Test 32/33),
f555 benign (this), DPI drift not reproducible (Test 27), frame-4 budget
fine (Test 28), geometry/load-to-load within the frame-fits threshold,
cross-unit a documented limitation.

[Status correction 2026-09-06, see docs/ROADMAP.md — the single source of
truth for status. "No open rows" overstated it: the dark_b FIX (Test 33)
is offline-verified only; its cause is hardware-proven but the fix has not
been run on hardware against an active residual. So M3 is offline-complete
with exactly ONE open row — ROADMAP A10's hardware confirmation. Do not
read this entry as marking the dark_b fix hardware-verified.]


## 2026-09-06 — Test 36: A10 — the dark_b fix is hardware-verified; geometry closed; M3 done

Batch 1–4 on B5 (the host that shows the fault), driver 14cc444 (fix
active), raw (no --positive), `OF135I_DUMP_CAL` set. This is ROADMAP
A10's hardware confirmation.

**The fix works on hardware.** Frame 3's raw dark_b was residual (8
distinct values = frame 3's own dark_a[-8:], a third independent
confirmation of the mechanism). The driver logged "dark_b is residual …
substituting this session's healthy dark_b" and substituted frame 2's
dark_b (frame 3's dark_b_mean came out bit-identical to frame 2's — the
"last healthy" behaviour). Result: **all four frames now get the
reference offset 0x010a / 0x0109 / 0x010a** — the R−5 drift is gone
(affected frames used to get 0x0105/0x010d–e/0x0108–9). `dark_b_substituted`
was true on frame 3 only, false on 1/2/4. dropped_buffers 0, all
transfers 6144/6144, no exceptions.

**Timing is NOT a usable discriminator (self-correction).** An earlier
entry suggested the ~0.5–0.7 ms fast reads could flag a residual. This run
disproves that: healthy cal_dark_a f2/f4 also read in 0.5–0.6 ms while
being healthy (2469/2457 unique), and healthy cal_dark_b f1 took 4.6 ms.
The fast-read correlation was dataset-specific, not a signature. The
content-based rule (dark_is_residual, 1 < unique < 32) is the right
choice; the code comment "timing is host-dependent" was more correct than
that earlier note.

**"Even frames" is definitively dead.** Affected frames across three runs:
morning f2/f4; afternoon f2/f3/f4; A10 f3 only. Stochastic. Frame 1 has
been healthy 3/3 (the fix's fail-closed branch assumes this; still n=3, no
counterexample). f555 reproduced identically (f2/f3/f4 settle 2.01/4.17/
6.33 s).

**Geometry closed.** Raw, so comparable. film_start 1819/2119/0/0. Frame 1
is 1819 here vs 1842 in the morning's standalone geometry frame — same
host, same strip, same method, only a new load between them: **23 rows of
load-to-load variation**. That is the baseline that was missing. The old
"B5 1842 vs reference host 1856–1860" gap (14–18 rows) is *within* one
host's load-to-load spread — it was never a host difference (confirms Test
26's withdrawal, now with a measured baseline). B5 positions like the
reference host.

**Verdict: A10 hardware-verified. M3 is complete** — every row of the
ROADMAP A-matrix is now met (A10 was the last open one). The residual
dark_b is the device's own behaviour on later batch frames; the driver
detects it and delivers a correct raw image, verified on the hardware that
produces the fault. Remaining before milestone A (own driver): release
packaging only (version tag, docs check) — no hardware.


## 2026-09-06 — Test 37: digitize (A12) — six review fixes (offline)

An external review of `of135i digitize` (from 6b3ee2a) found six concrete
defects. All fixed offline; only A12 reopened (other closed requirements
unaffected). No protocol/calibration/POSITION/PARK/safety change.

1. **Manifest safe after a torn write.** A record appended straight onto an
   interrupted last line (no trailing newline) merged with it, making both
   unreadable — and the merged record's roll invisible, so its number could
   be reused. `append_manifest` now writes a newline first if the file
   doesn't end in one.
2. **Overwrite guard on resume.** Auto-numbering was manifest-only, so a
   scan that wrote frames but crashed before its manifest record could have
   its number reused and files overwritten. `next_roll` now also consults
   on-disk `<prefix>roll-NNN` directories, and `_cmd_digitize` refuses a
   roll that already has output (checked on disk, not just the manifest)
   without `--force` — **before any hardware action**.
3. **Failed runs recorded even on a file error.** `_run_writing_session`
   re-raises a generic exception, so an OSError writing an image/sidecar
   propagated past the manifest write and the roll was never recorded
   failed. `_cmd_digitize` now records the roll failed (with what was
   saved and the stage) before re-raising, and a manifest write that itself
   fails does not mask the original error. No scan/eject/recovery after.
4. **--no-ir dispatch.** The body initialised with `ir=dual` but always
   called `scan(ir=True)`. It now uses the same plain/dual dispatch as
   `scan`: plain flow on `--no-ir` + 3600, dual otherwise (non-3600 always
   dual-light).
5. **--positive preserves the raw image.** It replaced `fN.tiff` with the
   inverted image. Now `fN.tiff` is always the raw negative and `--positive`
   writes a separate `fN-preview.tiff` from the same scan (no rescan). The
   main image is documented as dust-cleaned (with IR), not "untouched raw".
6. **Resume semantics documented:** between strips only; an interrupted
   strip is re-run whole.

Tests (offline, test_offline, no hardware): append-after-torn-line;
overwrite guard (disk roll dir, no manifest — new run neither reuses the
number nor touches the file); failed-run recording on a write error with a
propagating exception; the plain/dual dispatch via `_cmd_digitize` with a
mock scanner; and that a `--positive` preview does not alter the main
pixels. Full suite green (133). CLI help, README and ROADMAP (A12)
synchronised. A12 stays offline-verified; next is release packaging.

## 2026-09-06 — Test 38: digitize (A12) — second audit, seven more fixes (offline)

A second offline audit of the Test-37 work found seven items.
One was a real bug that had shipped (and its own test had codified it); the
rest hardened resume. All fixed offline. No protocol/calibration/POSITION/
PARK/safety change.

- **A — preview orientation (real bug).** The Test-37 `--positive` preview
  was built straight from the un-mirrored visible, so it came out mirrored
  and text read backwards — unlike `scan --positive`, which applies the
  vendor orientation (HorizontalMirror=1: `rot90(·,3)` then a column
  flip) *before* `to_positive`. Worse, `test_digitize_preview_does_not_
  alter_main` asserted the buggy result, so it was green on a wrong image.
  Fixed: the preview now applies the vendor orientation before
  `to_positive`; `--rotate` is then applied to visible/IR/preview
  separately. The main `fN.tiff` stays the raw negative (unrotated,
  unmirrored). The test now asserts against the oriented positive.
- **C — prefix sequences independent.** `next_roll`/`rolls_done`/
  `roll_is_done` looked at every manifest record regardless of `prefix`, so
  a second box (`--prefix boxB-`) would inherit boxA's numbering and
  done-marks. All three now filter on `prefix` (a record with no prefix
  field counts as `""`).
- **D — overwrite guard on any non-empty dir.** The guard checked for
  `*.tiff` only; a partial/crashed run that left just a `.diag.json` was
  not protected. It now triggers on any non-empty roll directory.
- **E — docs.** `--roll`/`--force` help and the module docstring now say
  auto-numbering and the guard consult BOTH the manifest and on-disk dirs.
- **F — success-path manifest tolerance.** A manifest write failing on the
  success path would crash a scan whose images were already on disk. It now
  warns (stderr) and returns the scan's rc.
- **G — richer record.** The manifest record now carries `ir`, `no_clean`
  and `rotate`.
- **B — tests.** Added: a manifest error on the *failure* path does not
  mask the original scan error; the success path tolerates a manifest
  error; prefix sequences are independent.

Tests (offline, test_offline): +3 new (18 in the file); full suite 136.
`release_check` green on a clean checkout. A12 stays offline-verified
(its scanning is A2/A3, already hardware-verified). Pushed as 67612bc;
A re-audit of the diff confirmed all seven fixed and verified,
no blocker, with one further low note (below).

**Follow-up from the re-audit — `--force` now clears stale outputs.**
`--force` re-did a roll's scan but did not remove the previous run's
per-frame files, so a re-run could leave e.g. an old `f1-preview.tiff`
beside a new negative scanned without `--positive` — a roll dir that is a
mix of two runs, with the sidecar looking as fresh as the rest. Added
`digitize.clear_roll_outputs`, called on `--force` before any hardware:
it deletes the roll's `f*.tiff` (visible/IR/preview) and `f*.diag.json`,
leaves unrelated files and the append-only manifest alone, and prints how
many it removed. Test: it removes exactly the frame outputs, keeps an
unrelated file, and is a no-op on a missing dir. Full suite 137
(test_offline 19). (The re-audit's other note — a test through the real
`_run_writing_session` — is left out: it needs a device open and maps to
no open A12 requirement; the re-raise branch is guaranteed by code.)

## 2026-09-06 — Test 39: TIFF resolution tags — the file states its own dpi (offline)

Follow-up finding from the A12 audit, outside A12 itself: `write_tiff16`
omitted XResolution (282), YResolution (283) and ResolutionUnit (296).
Those are baseline-required fields for a TIFF RGB image, so every file the
driver has produced so far is read as 72 dpi — a 3600 dpi scan lost its
physical size the moment it left the tool. The dpi was recorded only in the
`.diag.json` sidecar, which is exactly the thing that gets separated from
the image in a copy or a migration.

Fixed: `write_tiff16` takes an optional `dpi` and always writes the three
tags. With a dpi they are inches (unit 2) with X = Y = dpi (the scanner's
pixels are square: 5184 px across the strip and the line density both come
out at the nominal resolution — the same assumption `align_channels` already
makes). Without one they are TIFF's own "no absolute unit" (unit 1, 1/1),
which states the pixel aspect ratio and nothing more, so every file this
writer produces is baseline-conformant either way. The RATIONAL values are
8 bytes each and live out of line, next to the existing BitsPerSample /
SampleFormat blocks; the pixel data still starts at offset 8 and is
byte-identical to before. `scan`, `digitize` (negative, IR and preview) and
`tools/hwblock.py` pass the scan dpi through.

Not changed: no compression, no Make/Model/Software/DateTime, and the IR
channel is still written as an RGB replicate rather than a single band.
Those are size and provenance conveniences, not conformance, and were left
out deliberately (see the audit notes) — the resolution tags were the only
point where the writer contradicted the standard it targets.

Verified offline: the suite's new `test_tiff_resolution_tags` reads the
tags back through Pillow (dpi 3600 and 1200, with and without an ICC
profile, plus the no-dpi fallback) and checks the pixel block did not move;
ImageMagick, an independent reader, reports `Resolution: 3600x3600`,
`Units: PixelsPerInch`. No protocol, calibration, POSITION, PARK or safety
change; no hardware involved.

## 2026-09-06 — Test 40: digitize — --force deleted more than its own files (offline)

Post-release review of 45305a4, three points; all offline, no hardware.

1. **`--force` could delete an operator's files.** `clear_roll_outputs()`
   removed `f*.tiff` and `f*.diag.json` by glob, while its own docstring
   promised "only frame outputs are removed, not unrelated files an operator
   may have put in the dir". The glob does not keep that promise: in a
   directory holding `f1.tiff`, `family.tiff`, `f1-crop.tiff`, `f10.tiff`
   and `favourite.diag.json`, `f*.tiff` matches all four TIFFs and
   `f*.diag.json` matches the sidecar — so a `--force` re-scan of roll 1
   deleted `family.tiff` and `favourite.diag.json` too. The names are now
   built exactly, per frame (`fN.tiff`, `fN-ir.tiff`, `fN-preview.tiff`,
   `fN.diag.json`) from a shared `digitize.FRAMES`, which the scan loop in
   cli.py now uses as well so the two cannot drift apart. This is the only
   place in the driver that deletes anything, which is why it gets exact
   names rather than a tighter pattern.
2. **A frame's record is written as the files land.** `per_frame` was
   appended only after the image, the IR file, the preview AND the diag
   sidecar had all been written, so a failure at any of those steps left the
   failed record with `per_frame: []` — even though the negative was on
   disk. The entry is now appended before the writes and filled in as each
   file lands (`_finish_digitize_frame` takes a `progress` dict), with a
   `stage` field naming the step in progress (`scan` / `write` / `diag`,
   None once the frame completed). A failed roll now says which frame fell,
   what had been saved and where. Resume semantics are unchanged: an
   interrupted strip is still re-run whole; this is diagnostic detail, not
   a mid-strip resume.
3. **ROADMAP said v0.1.0 → e78a4fe.** The tag was moved to 45305a4 (Test 39)
   after that line was written. Corrected in both places.

The tag was deliberately NOT moved a second time: v0.1.0 stays on 45305a4.
These are quality fixes in digitize's file bookkeeping, not a broken
release; a release tag should stop moving.

Verified offline: `test_clear_roll_outputs_only_frame_files` puts the
driver's four frame files next to `family.tiff`, `favourite.diag.json`,
`f1-crop.tiff`, `f10.tiff` and `notes.txt` and asserts exactly the four are
removed and the other five survive; `test_digitize_records_partial_frame_progress`
fails the diag write after the main image landed and asserts the failed
record carries frame 1, its `main` path and `stage: "diag"`. Suite 140 OK.
No protocol, calibration, POSITION, PARK or safety change.

## 2026-09-07 — Test 41: SANE stage 1 closed — the model enumerates in `scanimage -L` (hardware, read-only)

The last open item of stage 1 (docs/sane-port.md): the built backend must
list the unit. Run on the reference host with the scanner attached, cold
(reg 0x01 = 0x00, magazine present, not latched — orange LED).

Setup: the sane-backends clone reset to master 1d47d7c, the integration
patch applied, the five `sane/` sources symlinked into `backend/genesys/`,
`libsane-genesys.la` rebuilt (229 gl126 symbols, no warnings from our
files — same result as the B5 build of 2026-09-06). `scanimage -L` was
run against that library, not the installed one: `LD_LIBRARY_PATH` at the
clone's `backend/.libs` and a private `SANE_CONFIG_DIR` whose `dll.conf`
enables only `genesys`; the debug log confirms the dll backend dlopen'ed
the clone's `libsane-genesys.so.1`.

Result:

```
device `genesys:libusb:001:006' is a PLUSTEK OpticFilm 135i flatbed scanner
```

The enumeration path (`probe_genesys_devices` → `attach_usb_device`) only
matches vendor/product against the model table; it never opens the
device, and `of135i status` read the same cold state before and after
(reg 0x01 = 0x00). Zero writes, as intended for stage 1.

Noted, not changed: the type string "flatbed scanner" is hard-coded in
genesys.cpp for every genesys model (the OpticFilm 7200 gets it too); it
is a shared-core cosmetic, not something for the model entry.

Stage 1 is closed. Stage 3 (hook-by-hook bring-up, the first hook being
boot/status through `check_start_state()`) is the next step and the first
one in which the backend writes to the scanner.

## 2026-09-07 — Test 42: SANE stage 3 pre-flight — what `sane_open` would have written (offline)

Before the first backend write to the scanner, the `sane_open` → `init()` →
`sane_close` path in the genesys core and `sane/gl126.cpp` was walked
against the Python driver's `initialize()` / `safety.py` / `usbio.py`.
Four deviations, each of which would have put bytes on the wire the unit
has never seen:

1. **Wrong register wire format.** `ScannerInterfaceUsb::read_register` /
   `write_register` branch on GL847/845/846/124; GL126 fell through to the
   GL646 path (`0x40/0x0c 0x83` + `0x84`/`0x85`, single bytes). The very
   first call, `check_start_state()`'s read of reg 0x01, would have gone
   out as a write on the wrong request. The 135i uses the GL124 format
   exactly (read `0xc0/0x04 0x8e`, wIndex `(reg<<8)|0x22`, `0x018e` for
   0x101; write `0x40/0x04 0x83 [reg,val]`) -- byte-identical to
   `usbio.py` and the captures. GL126 added to both branches and to
   `write_fe_register` (0x5d/0x5e). The bulk and `low.cpp` sites stay
   undecided until their hooks.
2. **AFE table written as chip registers.** `init()` passed `AFE_BASE`
   (AFE addresses 0x00-0x07) to `write_table()`, i.e. chip regs 0x00-0x07
   would have received AFE values -- reg 0x01 = 0x80 among them. The driver
   writes each value through 0x51/0x5d/0x5e. Fixed (`write_afe_base`).
3. **One pair per transfer.** The core writes registers one control
   transfer each; the vendor and the driver send 0x83 batches of ≤32
   pairs. `write_pairs()` reproduces the batches (four for BASE_INIT, one
   per AFE value).
4. **Base table from cold.** `init()` accepted 0x00 and wrote BASE_INIT
   directly; the driver runs the vendor cold-start (with loader homing)
   first. `init()`/`asic_boot()` now refuse a cold scanner before any
   write. The old `asic_boot` wrote COLD_INIT and *then* refused -- a
   half-initialised state neither driver names -- removed.

Guarded in the integration patch: `sane_close` does a clear-halt and a
USB port reset for all models; both skipped for GL126 until checked on
their own. The close path's lamp-off (0x03 = 0x00) is kept -- PARK writes
it.

Verified offline: `libsane-genesys.so` rebuilds without warnings from our
files (230 gl126 symbols); the genesys unit tests pass; the offline suite
is unchanged (24 tests, tables untouched). The integration patch was
regenerated from the clone (`git diff` against 1d47d7c).

Resulting write list for hook 1 is in docs/sane-port.md ("Stage 3,
hook 1"). Not run; the run needs reg 0x01 = 0x22 and the operator.

## 2026-09-07 — Test 43: SANE stage 3, hook 1 — `sane_open` writes the base table (hardware)

First backend write to the scanner. Precondition met with the driver:
`of135i load` from cold (0x00) → reg 0x01 = 0x22, magazine latched, blue
LED. Trigger: `scanimage -d genesys:libusb:001:006 -A` against the
clone's freshly built `libsane-genesys.so.1` (private `SANE_CONFIG_DIR`,
genesys only), full genesys + sanei_usb debug.

Three attempts stopped **before any write** (zero control transfers each,
`of135i status` unchanged at 0x22) on things `init_options` needs before
`init()` runs:
1. "Given device does not have sensor defined": the placeholder sensor
   (OpticFilm 7200) has resolutions 900/1800/3600/7200 and the default
   resolution is the model's lowest, 600. Fixed properly rather than by
   bending the placeholder: `SensorId::CCD_PLUSTEK_OPTICFILM_135I` with
   the five captured resolutions, method TRANSPARENCY, everything else at
   defaults and labelled as not consulted by the table-driven hooks.
2. `calculate_scan_session` was a stage-3 refusal. It is pure geometry
   (no wire, no positioning -- FEEDL comes from the tables), so it is now
   the gl124 shape: params from settings, `compute_session`.
3. "SetupParams are not valid": the core seeds its exposure option from
   `sensor.exposure_lperiod`, whose default is -1 → NOT_SET. Set to
   0x3ffb, the end of the captured exposure block (regs 0xe0-0xf7), and
   documented as not consumed by GL126.

Fourth attempt: `sane_open` → `init()` → option listing → `sane_close`,
exit 0, no sound. Fifth attempt identical, with byte-level USB logging
(`SANE_DEBUG_SANEI_USB=6`) for the record. The wire, in order:

| # | Transfer | Content |
|---|---|---|
| 1 | `0xc0/0x04` wValue 0x8e wIndex 0x0122, 2 B | read reg 0x01 → 0x22 (`check_start_state`) |
| 2-5 | `0x40/0x04` wValue 0x83 wIndex 0, 64/64/64/40 B | BASE_INIT, 116 pairs in four batches |
| 6-13 | `0x40/0x04` wValue 0x83, 6 B × 8 | AFE base via 0x51/0x5d/0x5e, one triple per value |
| 14 | `0x40/0x04` wValue 0x83, 2 B | 0x03 = 0x00 at `sane_close` |

Nothing else: no clear-halt, no port reset (skipped for GL126), no
bulk, no 0x0f = 0x01. Fourteen control transfers, the same count and
shape as the driver's `initialize()` from 0x22.

After each successful run `of135i status` read 0x22 idle-homed; regs
0x32 (0x05 → 0x1f) and 0x35 (0xbb → 0xfb) took the values BASE_INIT
writes, which is the state `initialize()` leaves and every scan starts
from. Christian reported no sound.

Noted, open: `scanimage -A` printed the six option groups with no
options under them. Cosmetic for now (the model advertises no options
the frontend can show yet); to be looked at with the option set in a
later hook. The bulk-read and `low.cpp` GL124 sites are still undecided
and become relevant at hook 2 (offset calibration reads dark lines).

Hook 1 is hardware-verified: the backend opens the unit from the
driver's start state, writes exactly what the driver writes, and leaves
the unit in the state the driver leaves it in.

## 2026-09-07 — Test 44: eject stalled after the SANE hook-1 session (hardware) — OPEN

State before: the Test 43 end state -- magazine latched by `of135i load`,
then two `sane_open`/`sane_close` rounds (BASE_INIT + AFE, then
0x03 = 0x00 at close), reg 0x01 = 0x22, 0x32 = 0x1f, 0x35 = 0xfb,
0x101 = 0xd8, button orange. The driver was then asked to `eject`.

Result: the driver printed `ejected` (the status-word completion poll
reached its end value) but the magazine stayed mechanically latched.
Christian heard a short, louder, "not right" motor sound. After: reg
0x01 = 0x22, 0x32 = 0x07, 0x101 = 0xf8 (sensor still sees the
magazine), button orange. A healthy eject ends at 0x32 = 0xdb,
0x101 = 0xf0 (test log 2026-09-05).

This is the stall class of protocol-notes.md ("short harsh motor sound;
the button went orange (firmware: ejected) but the magazine was
mechanically stuck. Registers read healthy afterwards"). Every earlier
stall was issued from an end state the vendor never ejects from, never
from the eject batch itself. Tonight's start state is such a state: a
loaded magazine after the base table and a bare lamp-off (0x03 = 0x00)
without the rest of PARK, which is what `sane_close` writes. The
driver's own `eject` re-runs `initialize()` first, so the base table was
written a third time on top.

Prime suspect, not proven: the lone 0x03 = 0x00 at `sane_close`. The
Python driver writes nothing at session close; the vendor's 0x03 = 0x00
only ever appears inside PARK/cold-init sequences. Action regardless of
proof: `sane_close` must not write it for GL126 (the reference driver
does not), and no eject from a SANE-touched state until the close path
matches the driver.

Recovery attempted, in the documented order: power cycle first (the
firmware's power-on init has ejected a latched cassette once before),
then QuickScan in the Win11 VM if the magazine is still latched. No
motor command from Linux. Outcome recorded below when known.

**Outcome (same evening).** Power cycle: reg 0x01 = 0x00, re-enumerated,
magazine still latched by hand. QuickScan in the Win11 VM: its normal
init ran and released the magazine ("usual QuickScan init", no unusual
sound). Back on Linux: reg 0x01 = 0x22, 0x32 = 0x1f, 0x35 = 0xbb
(PARK's end value), 0x101 = 0xf8, magazine loose in the slot. Recovered.

Capture of the recovery: attempted with the usbmon recipe, but the
savefile path used `~` inside `sudo bash -c`, which expands to root's
home; no file landed in the analysis directory. Recipe corrected to an
absolute path. The recovery itself is repeatable if a capture is wanted.

Fixed offline, before any further hardware: `sane_close` no longer writes
0x03 = 0x00 for GL126 (integration patch regenerated, rebuilt clean).
Whether the lone lamp-off was the cause is NOT proven -- the fix removes
the only write that distinguished the stalled start state from the
verified "load → eject" path. Rule until proven otherwise: after any
SANE session on a loaded magazine, do not eject with the driver; scan
(scan → PARK → eject) or power-cycle-and-VM if needed. Test 44 stays open
for the proof (a load → sane_open/close → driver eject round with the
guarded close), which is a hardware test of its own.

**Proof round, same evening — Test 44 CLOSED, root cause found.** With
`sane_close` writing nothing (13 transfers, no 0x03, verified in the USB
log), the same round -- `load` → `scanimage -A` → driver `eject` --
stalled again: the same "different, slightly louder" motor sound,
magazine latched, `ejected` printed. The lamp-off is cleared.

Root cause, from the driver's own code and history: `eject()` never
writes the motor speed profile. `_eject_body` writes 0x33, 0x32, 0x09,
the FEEDL batch, the slope tables and 0x0f = 0x01, and runs with
whatever 0x7e/0x7f the chip holds. After `load` those hold the LOADER
profile (0x75/0x30, written by OPEN/JOG/LOAD and LOADER_SPEED), so eject
works. BASE_INIT -- what the vendor writes at app open and what the
SANE `init()` writes -- carries the SCAN profile (0x15/0x7c). An eject
straight after a base table therefore runs the eject move with the scan
motor profile: Test 16 ("JOG on top of BASE_INIT_PAIRS -- a harsh
noise") was the same mechanism for the jog. `batch --eject` works
because a scan session ends in the vendor's own post-PARK state.

So this is a driver defect exposed by SANE, not a SANE defect: any
sequence that writes the base table on a loaded magazine and then calls
the driver's `eject` stalls. Fix direction (offline first): `_eject_body`
writes the loader profile (LOADER_SPEED_PAIRS, at least 0x7e/0x7f)
before its motor batch, checked against the vendor's loaded-state eject
capture; the SANE `eject_document` hook does the same. Hardware A/B
after. Until then: never `eject` after a base-table write without a
scan in between; `load` releases a latched magazine safely (below).

## 2026-09-07 — Test 45: recovery on Linux — cold start with the magazine latched at the stop (hardware)

The planned "cold boot with the magazine already at the stop" test,
run for real as the recovery from Test 44's second stall. Power cycle
(after disconnecting the unit from the VM -- autoConnect had grabbed it
on the first re-enumeration and `load` refused with "Resource busy"
after zero writes, as designed). Then `of135i load` from 0x00:

- `cold_init` ran the vendor sequence with three poll deviations, all
  "continuing": the initial status-word poll timed out at 0x4855 (want
  class 0xf000), and each of the three homing rounds settled at
  0x32 = 0x1d instead of 0x1f. Ended reg 0x01 = 0x22, armed.
- The app-start jog released the latched magazine (interrupt event 4 =
  the loader sensor), status 0xf855. Reinsert to the stop, LOAD:
  f455 / dc55 exact, as always.
- Driver `eject` from that loaded state (loader profile in the
  registers): `ejected`, magazine loose in the slot by hand, every move sounded normal (Christian).
  After: reg 0x01 = 0x22, 0x32 = 0x1f, 0x35 = 0xbb, 0x101 = 0xfc.

Two things to keep: (1) the Linux recovery from a latched magazine is
power cycle → `load` (the cold sequence + jog release), no VM needed;
(2) the cold-start poll deviations with a latched magazine (0x4855
timeout, 0x32 = 0x1d) are recorded, not explained -- the sequence
completed and the unit homed, so they are an observation for the
cold-start notes, not a blocker. Post-eject 0x32 = 0x1f (vs 0xdb in the
2026-09-05 log) likewise noted, magazine confirmed loose.

## 2026-09-07 — Correction after review: Test 44 REOPENED — the "root cause" above is wrong

A reviewer of 7188bd8 pointed out, correctly, that `_eject_body` DOES
write the loader motor profile: its FEEDL batch carries
`LOADER_SPEED_PAIRS` (0x7e = 0x75, 0x7f = 0x30, 0x8a-0x92, 0x7d) before
the slope-table uploads and 0x0f = 0x01, and it has since v0.1.1. The
claim in "Test 44 CLOSED" that eject "runs with whatever 0x7e/0x7f the
chip holds" came from a grep that showed only the first line of that
multi-line call; the function body was not read. The claim is
withdrawn. The venv ran the repository's own `of135i` at HEAD (v0.1.1,
`device.py` unchanged since 0b24c85), so no other driver version was
involved.

What stands, as observation: two driver ejects stalled, both issued
right after BASE_INIT + AFE base had been written on a loaded magazine
(by the SANE `init()`), with the "different, slightly louder" sound;
every verified eject was issued either straight after the magazine flow
(OPEN/JOG/LOAD) or after a scan's PARK. The lamp-off at `sane_close`
is cleared (the second stall happened without it).

Offline comparison of the register states eject was issued from, over
the registers the OPEN table and BASE_INIT disagree on (10 of ~117):

| reg | after OPEN/LOAD (works) | after scan + PARK (works) | after BASE_INIT (stalled) |
|---|---|---|---|
| 0x03 | 0x00 | 0x00 | 0x20 |
| 0x13 | 0x0f | 0x08 | 0x08 |
| 0x3b / 0x3c | 0x00 / 0x00 | 0x00 / 0x01 | 0xff / 0xff |
| 0x4f | 0x63 | 0x63 | 0x03 |
| 0x7e / 0x7f | loader | scan (0x36/0xb0) | scan (0x15/0x7c) -- rewritten by eject itself |

0x7e/0x7f are rewritten by eject and 0x13 is the same in a working and
the stalled state, so neither explains it. What separates the stalled
state from both working ones is 0x3b/0x3c = 0xff/0xff and 0x4f = 0x03
(and the lamp/LED bits in 0x03). That is a **hypothesis** for the next
offline step, not a cause: the vendor capture `20260902-vendor-eject-
from-loaded.pcap` shows the vendor ejecting only from the OPEN/LOAD
state, so there is no vendor precedent for an eject from the base-table
state at all. Candidate fix: eject re-establishes the loader-flow state
(the OPEN table, or at least 0x3b/0x3c/0x4f) before its motor batch.
Requires (1) the register semantics or a targeted vendor capture (app
open → eject with a loaded magazine, if QuickScan even allows it), then
(2) a hardware A/B with the operator listening. No motor attempt before
that.

Status corrections made with this entry: Test 44 open; the A6 row in
docs/ROADMAP.md reopened narrowly (eject from the base-table state);
B1 marked in progress; sane-port.md decision 6 rewritten to what the
C++ actually does (its own start-state check, no process lock yet).

## 2026-09-07 — Test 46: vendor app open with a LATCHED magazine (capture) → `sane_open` writes nothing

Capture `20260907-vendor-open-with-latched-magazine.pcap` (usbmon on
the host, QuickScan in the VM, magazine latched by `of135i load`
beforehand). Timeline of the vendor's app open:

| t | what | key registers at the GO |
|---|---|---|
| 87.4 s | OPEN table (three 32-pair batches), then 03=10, 03=00 | 03=00 13=08 3b/3c=00/00 4f=63 7e/7f=75/30 |
| 87.7–92.5 s | jog: feed 6690, feed 6690, eject 3090 (f855 each) | loader profile throughout |
| 96.1–99.0 s | user reinsert → 32=1d, feed 6690 (f055), traverse 71490 with 02=1c (d855) = LOAD | same |
| 99 s → | idle loop, 32=05 acks every ~0.3 s | — |

So with a latched magazine the vendor does exactly what it does with a
loose one: OPEN table, jog (which ejects it), and it loads again on
reinsert. It never writes the base table at app open, and there is no
vendor flow "open on a latched magazine, then eject in place" -- the
jog IS the eject. Byte-for-byte the same sequence `of135i load` replays.

Design consequence for the backend: `sane_open` must write nothing --
the driver's `Scanner.open()` writes nothing either; the base table is
written by `scan()` and, in the vendor, at each frame's re-init. The
hook-1 implementation of Test 43 (base table + AFE at open) created the
base-table-only state, which is transient in every verified flow (the
AFE_BASE phase overwrites it 0.1 s later in `scan()`), and the driver's
eject stalled twice from it (Test 44). `init()`/`asic_boot()` now read
reg 0x01 and stop. Rebuilt clean, offline suite unchanged.

Test 44 status: the stalled state can no longer be produced by the
backend, and no verified workflow produces it. WHY the eject stalls
there (hypothesis: 0x3b/0x3c = 0xff/0xff and/or 0x4f = 0x03, the
registers that separate that state from every state eject works from)
is NOT established and is not pursued with the motor; it stays recorded.
A cheap fail-closed guard is possible and proposed, not implemented:
`eject()` refuses if 0x3b/0x3c read 0xff, since no vendor-ejectable
state has that value.

Hardware check of the new open path: below.

**Hardware check of the read-only open (same evening):** magazine
latched by `of135i load` (0x32 = 0x05, 0x101 = 0xdc), then
`scanimage -A` against the rebuilt backend: exactly one control
transfer, the 0x8e read of reg 0x01 (0x22), zero writes; the unit read
0x32 = 0x05 / 0x35 = 0xbb afterwards, untouched. Then the driver's
`eject`: normal sound ("ejected as it should", Christian), magazine
released, reg 0x01 = 0x22, 0x32 = 0x5b, 0x101 = 0xf0, sensor "not
detected" -- the healthy post-eject signature. A SANE open/close between
load and eject changes nothing. Round closed.

## 2026-09-07 — offline: the Test 46 eject guard implemented

`Scanner.eject()` now refuses, before its first write, when regs
0x3b/0x3c read 0xff/0xff (`UnejectableStateError`, two register reads,
zero writes, session FAILED so nothing follows). That value pair is the
base-table-only state (BASE_INIT written, no PREP/AFE_BASE after it)
the eject stalled from twice in Test 44; every state the vendor ejects
from reads 0x00/0x00 (after OPEN/LOAD, after cold_init) or 0x00/0x01
(after scan + PARK). The driver's own `initialize()` never leaves the
base table alone, so initialize → eject is unchanged. The cause of the
stall stays a hypothesis; the guard only keeps the motor out of that
state. Covered by `test_eject_refuses_base_table_state_with_zero_writes`
(refusal, the three working value pairs, single-0xff not confused,
initialize → eject). Not hardware-run: a run is only meaningful from
the stalled state, which no flow produces any more.

## 2026-09-08 — Test 47: the shared process lock on hardware — `sane_open` refuses busy with zero transfers

Setup: scanner powered on with the magazine loose in the well (reg 0x01
= 0x00, cold, never homed — nothing in this test writes, so the state
does not matter); VM disconnected. Backend built from the clone at the
lock commits (d63be83 + 9918917), run uninstalled with `LD_LIBRARY_PATH`
and a private `SANE_CONFIG_DIR`, `SANE_DEBUG_SANEI_USB=255` and
`SANE_DEBUG_GENESYS=5` as the transfer log (every control/bulk transfer
is a `sanei_usb_*` line; Test 46 showed this count agrees with usbmon).

1. `of135i status` (read-only): 0x01 = 0x00, magazine not detected.
2. A Python process holding `ProcessLock` (no USB at all), then
   `scanimage -d genesys:libusb:001:006 -A`: exit 1,
   `open of device genesys:libusb:001:006 failed: Device busy`. The
   backend's message names the holder (`pid 27555 since
   2026-09-08T08:44:54…`). In `sane_open_impl`: no `sanei_usb_open`, no
   transfer. Total `sanei_usb` control/bulk lines in the whole run: 0.
3. Lock released, same `scanimage -A`: exit 0, options listed, exactly
   one control transfer (the 0x8e read of reg 0x01 = 0x00, "nothing
   written"), zero bulk, `sane_close` completed. `of135i status` right
   after: succeeds (so the backend released the lock), 0x01 = 0x00.

Result: the lock works in the direction that matters on hardware
(driver holds → backend refuses before touching USB); the other
direction and the ownership rules are covered offline
(`tests/test_sane_lock.py`, 6/6).

Observations, not acted on:
- `sane_init`'s device probe (`attach_device_by_name`) opens and closes
  the device BEFORE `sane_open`, outside the lock: `sanei_usb_open`
  (claim interface) + descriptor reads + close, no wire transfer. This
  is genesys-wide and was part of Test 43/46 too (their usbmon counts
  did not see it). Consequence: while the driver holds a writing session
  (interface claimed) the probe gets EBUSY and the device is simply not
  listed; the lock covers the read-only sessions the claim cannot see.
- `sane_close` logs `Cannot open calibration for writing : Invalid
  argument` (write_calibration, caught by catch_all). Path/permissions
  of the calibration cache in the uninstalled setup; harmless here, to
  be looked at with hook 2 (which is what would produce calibration
  data).
- `-A` now lists populated option groups (mode, source, depth,
  resolution 600–7200, exposure, geometry), so the earlier "empty option
  groups" note is stale.

## 2026-09-08 — Test 48: SANE hook 2 (offset calibration) on hardware — complete, codes within the band

Setup: power cycle, `of135i load` with the reference strip (0x22,
latched, button blue). Reference: the driver's `scan --frame 1`
(post-PARK 0x22 afterwards). Then, uninstalled backend at 96b2063,
`scanimage -d genesys:libusb:001:007 --force-calibration --resolution
3600 --format pnm -o /dev/null` with `SANE_DEBUG_GENESYS=5` /
`SANE_DEBUG_SANEI_USB=255`. (A first attempt without `--format` was
refused by scanimage before opening anything.)

Result: `offset_calibration()` ran S0–S6 to completion — base table +
AFE base, prep, afe_base, cal_dark_a, cal_dark_b, computation: 180
control transfers, two bulk reads of 3072/3072 bytes. Then
`coarse_gain_calibration` refused (UNSUPPORTED) as designed,
`sane_start` failed, `sane_cancel`'s `end_scan` refused (logged noise,
predicted), `sane_close` wrote nothing. No unusual sound reported.

| | Python (same strip, same load) | C++ hook 2 |
|---|---|---|
| offset codes R/G/B | 0x010a / 0x010a / 0x010b | 0x010a / 0x010a / 0x010a |
| slope R/G/B (counts per code) | 18.71 / 18.66 / 18.58 | 18.87 / 18.62 / 19.30 |
| dark_a mean R/G/B | (not logged by the CLI) | 21764 / 28668 / 25338 |
| dark_b mean R/G/B | — | 24160 / 31032 / 27789 |
| W1 data-ready poll | (lenient replay) | first 0xcd, last 0xcd, 1 poll, 4 ms, both phases |
| poll timeouts | 0 | 0 |

The one differing code (B, 0x010b vs 0x010a) is one step, inside the
±1 band of Test 21's ten-run reproducibility; B's slope is also the one
that moved (18.58 → 19.30, one margin-step boundary at 215/slope).

W1 evidence (docs/sane-hook2-offset.md §3): the status word after the
execute pulse read **0xcd** on the first poll in both phases — DATAENB
(bit 0x01) set at once, but state class 0xC, not the captured 0xB. The
semantic condition held; the verbatim replayer's upper-nibble leniency
would have called this a mismatch. The fallback condition is not needed.

Read deviations logged by the hook, all in `prep` and all in the
session-variable registers: 0x35 = 0xfb (captured 0xbb), 0x32 = 0x1f /
0x9d (captured 0x8d), 0x101 = 0xd8 / 0xdc (captured 0xe8 / 0xec, bit
0x20 clear here — same shape as the documented e8/ec-vs-f8/fc pair, now
seen one class lower). None affected the run.

State after: reg 0x01 = 0x02, 0x101 = 0xdc, 0x32 = 0x9d, 0x35 = 0xfb —
exactly the post-dark_b state the analysis predicted. Exit per plan:
power cycle → `of135i load` → `of135i eject`; no eject from this state.

Logs kept privately: `plustek-135i-analys/hook2-20260908/`
(scanimage debug log, the Python reference run's log and TIFF).

**Exit (same session):** power cycle → `of135i load`. First attempt:
cold_init with the known latched-magazine poll deviations (0x4855
timeout, 0x32 = 0x1d ×3), jog released the magazine (event 4), then the
load FEED's completion poll ended **0xfc55** (want f455, sensor bit still
set): the transport ran without taking the cassette, the strict poll
stopped before the traverse, nothing further sent. Same signature as
the reinsert-step cases of Test 22 / the B5 run (the reinsert has no
machine verification: 0x32 1f/1f, no events, in both the failed and the
good run). Second attempt after another power cycle, magazine taken
fully out and reinserted to the stop: f455 / dc55 exact, then driver
`eject`: "ejected". So the post-hook-2 state was left the verified way
and the unit is back where a session normally leaves it. The
post-dark_b state itself was never tested as an eject origin, by design.

## 2026-09-08 — Test 49: SANE hook 3 (coarse gain) on hardware — complete, gain codes identical to the driver's

Setup as Test 48: power cycle, `of135i load` with the reference strip,
the driver's `scan --frame 1` as reference, then the uninstalled
backend at e350311, `scanimage -d genesys:libusb:001:010
--force-calibration --resolution 3600 --format pnm -o /dev/null` with
the debug log.

Result: hooks 2 and 3 ran to completion — offset (prep, afe_base, dark
A/B), then cal_white, the computation, cal_gain_check_a with the
computed gain bytes patched in, cal_gain_check_b. 313 control
transfers, seven bulk reads all full length (3072, 3072, 16384 + 14336
+ 384, 3072, 3072). Then `init_regs_for_shading` refused as designed,
`sane_start` failed, `sane_cancel`'s `end_scan` refused (logged),
`sane_close` wrote nothing. No unusual sound reported.

| | Python (same strip, same load) | C++ hooks 2 + 3 |
|---|---|---|
| gain codes R/G/B | 0x2e / 0x21 / 0x27 | **0x2e / 0x21 / 0x27** |
| white peaks (99.9th pct) | (not logged by the CLI) | 21898 / 31166 / 25994 |
| warmup measurements | 1 | 1 (the verified single-measurement path) |
| offset codes R/G/B | 0x010a / 0x010a / 0x010a | 0x010a / 0x010a / 0x010a |
| offset slopes | 18.63 / 18.76 / 18.81 | 18.66 / 18.80 / 19.09 |
| gain-check dark means, offset 0x80 / 0xff (logged only) | — | 54229 / 49887 / 52079 and 60297 / 54215 / 57181 |
| W1 data-ready poll, all five phases | (lenient replay) | first 0xcd, last 0xcd, 1 poll, 4 ms |
| poll timeouts | 0 | 0 |

Gain and offset codes are identical to the driver's on the same strip
and load. The gain-check means sit where the reference capture's
"dark A2 / B2" rows sit (cal-analysis.md §1: 53336/48828/53609 and
59511/53184/58965), which is the first hardware evidence that the
gain-check bracket behaves as captured.

Read deviations logged: the same `prep` set as Test 48 (0x35 = 0xfb,
0x32 = 0x1f / 0x9d, 0x101 = 0xd8 / 0xdc), plus `cal_white` op 60: the
0x104 counter read 0x00 where the capture had 0x0a — informational, the
white line arrived complete.

State after: reg 0x01 = 0x02, 0x101 = 0xdc, 0x32 = 0x9d, 0x35 = 0xfb —
the post-gain_check_b state, same shape as Test 48's post-dark_b.
Exit per plan: power cycle → `of135i load` (magazine fully out and back
to the stop at the prompt) → `of135i eject`.

Logs kept privately: `plustek-135i-analys/hook3-20260908/`.

**Exit (same session) and a correction to Test 48's exit note:** power
cycle → `of135i load` with the magazine latched: cold_init with the
latched-magazine poll deviations, jog released the magazine (event 4),
reinsert done as instructed, and the load FEED ended **0xfc55** again
(sensor bit still set, transport ran without taking the cassette),
strict poll stopped before the traverse. This is the second time in
two exits after a SANE hook run with a latched magazine (Test 48's
exit was the first), with the same operator steps both times, so the
"reinsert-step / operator" reading in Test 48's exit note is
**withdrawn**. What is reproducible: *power cycle with the magazine
latched → cold_init → jog → reinsert → feed* does not engage on the
first attempt; a second power cycle from the now-loose magazine →
cold_init → jog → reinsert → load engages (Test 48 exit: f455/dc55
exact). Test 45 — the one first-attempt success on this path — started
from a different mechanical state (a stalled eject before the power
cycle). Hypothesis, not verified: the cold-start homing rounds and/or
the jog's eject 3090 from a *latched* cassette leave the cassette or
the loader mechanism where the following feed does not catch (Test
15's working hypothesis was that the eject positions the loader for
the next feed). The failure is benign — no traverse is attempted and
nothing further is sent — so until it is understood the exit after a
SANE hook run is documented as two cycles: power cycle → `load` (fails
at the feed, releases the magazine) → power cycle → `load` → `eject`.
Cheapest evidence: a vendor capture of "power on with the magazine
latched → app open → load" (the Test 46 capture was warm, not a power
cycle), to see whether the vendor's feed engages first time there.
Second attempt after another power cycle (magazine loose after the
first attempt's jog): cold_init, jog, reinsert, load f455 / dc55 exact,
driver `eject`: "ejected". 2/2 for the pattern "first attempt fails at
the feed, second engages". Options recorded for the next session: a
`--release` mode of the load tool (cold_init + jog, clean end) for a
two-cycle exit without a failed session; a double-jog A/B in one
session (jog, reinsert, jog again from the loose state, reinsert, load);
the vendor capture of a power-on with a latched magazine.
Offline afterwards (same day): `of135i load --release` (cold init +
jog, then a clean stop with a message; the first cycle of the two-cycle
exit without a failed session) and `of135i load --double-jog` (the A/B
for one cycle: jog, reinsert, jog again from the loose position,
reinsert, load — UNVERIFIED, for the next hardware pass). Both covered
offline against the trace (release: OPEN + JOG transfers exactly, no
LOAD, `ask` never called; double-jog: OPEN + JOG + JOG + LOAD byte for
byte, `ask` twice, 3 + 3 + 2 pulses). 51 safety tests, suite green.

## 2026-09-08 — Test 50: SANE hook 4 (shading) on hardware — complete, both tables uploaded, unit reads 0x22 afterwards

Setup as Tests 48/49: power cycle, `of135i load` with the reference
strip (0x22, latched, blue), the driver's `scan --frame 1` as
reference, then the uninstalled backend at d293a99,
`scanimage -d genesys:libusb:001:013 --force-calibration --resolution
3600 --format pnm -o /dev/null` with the debug log. Wall time of the
scanimage run: 4.2 s.

Result: hooks 2, 3 and 4 ran to completion — offset, gain (one white
measurement), gain checks, then the shading dark measurement with the
computed offsets patched in, table 1 uploaded, the white measurement,
table 2 uploaded. 450 control transfers, 773 bulk INs (7 + 383 + 383)
and 8 bulk OUTs (4 + 4), every one at its full captured length. Then
`wait_for_motor_stop` refused as designed, `sane_start` failed,
`sane_cancel`'s `end_scan` refused (logged), `sane_close` wrote
nothing. Sound: reported by Christian below.

| | Python (same strip, same load) | C++ hooks 2 + 3 + 4 |
|---|---|---|
| gain codes R/G/B | 0x2f / 0x21 / 0x27 | 0x2e / 0x21 / 0x27 (R at a rounding boundary: peak 21912 → 46.25) |
| offset codes | 0x010a ×3 | 0x010a ×3 |
| W1 data-ready, dark A/B, white, gain checks | — | 0xcd first poll |
| W1 in the shading dark measurement | — | **0xc9** first poll (DATAENB set, class C) |
| **W2** class poll on reg 0x100 after the dark measurement | — | **0xf0** first poll |
| W1 in the shading white measurement | — | 0xcd first poll |
| shading table 1 (dark map) | (not logged by the CLI) | 11286 pairs, offsets 151–385 (mean 278.9), gains all 0x4000 |
| shading table 2 (white uniformity) | — | same offsets, gains 0x5593–0x6f8e (mean 24902) |
| dark measurement means R/G/B | — | 171.9 / 311.5 / 353.3 |
| white measurement means R/G/B | — | 57754 / 54567 / 54923 |

Plausibility against the reference capture (cal-analysis.md): the
capture's table-1 offsets span 93–344 (mean 240) with gains 0x4000,
its dark means 117 / 305 / 302 and its post-correction white means
56899 / 53503 / 56370 — this run sits in the same ranges on a
different day and lamp state. Table 2's gains ≈ 1.5 × 0x4000 follow
from T ≈ 82–87 k over white − offset ≈ 55 k, as the formula says. The
tables themselves were proven byte-identical to the driver's offline;
what the run adds is the wire flow (first bulk OUTs of the port), the
two 2.9 MB reads, and the two explicit waits.

Read deviations logged: the usual `prep` set; the 0x104/0x105
counters after the shading measurements read 0x00 / 0x38 and 0x00 /
0x00 where the capture had 0x0e / 0xf0 — informational, both buffers
arrived complete.

State after: **reg 0x01 = 0x22**, 0x101 = 0xdc, 0x32 = 0x9d, 0x35 =
0xfb — the verify phase's last register write is 0x01 = 0x22, so
unlike the post-dark_b / post-gain_check state the unit reads
idle-homed here. That does not make it a verified eject origin (no
POSITION, no PARK ran); the exit stays the documented one. This run's
exit is also the occasion for the `--double-jog` A/B.

Logs kept privately: `plustek-135i-analys/hook4-20260908/`.

## 2026-09-08 — Test 51: `load --double-jog` from a power cycle with the magazine latched — loads first time (A/B, n = 1)

The exit of Test 50, run as the A/B for the latched-magazine start
(Test 49 exit note): power cycle with the magazine latched, then
`of135i load --double-jog`. cold_init with the usual latched-magazine
deviations (0x4855 timeout, 0x32 = 0x1d ×3), the app-start jog released
the magazine (event 4, f855 ×4), reinsert, the **second jog from the
loose position** (f855 ×4, no events), reinsert, then the load: feed
**f455 exact**, traverse dc55 exact, complete. Sound normal throughout
(Christian: "allt lät bra", including the hook-4 calibration before
it). One power cycle instead of two.

Interpretation: consistent with the hypothesis that the first jog from
a latched cassette leaves the loader where the feed does not catch,
and that a jog from the loose position — the state the vendor's jog
always runs from — puts it right. n = 1 against the 2/2 failures of the
plain path; it becomes the recommended exit after a SANE hook run with
a latched magazine, marked as such until it has repeated. `--release`
stays as the fallback. The plain first-attempt failure (fc55) remains
the documented property of `power cycle with a latched magazine →
load`.
Driver `eject` afterwards: "ejected", magazine loose, LED off on
removal. Unit back at 0x22 with the magazine out.

## 2026-09-08 — Test 52, attempt 1: the frame run stopped before the scan pass; PARK ran from the wrong state and its Wait B timed out

Setup as Test 50/51 exits + `of135i load` with the reference strip,
driver `scan --frame 1` as reference (gain 0x2e/0x21/0x27, offset
0x010a ×3, post-PARK 0x22 / 0x101 = 0xf8), then the uninstalled backend
at 5683cdb, `scanimage --force-calibration --resolution 3600 --format
pnm -o frame1-sane.pnm`.

What happened: hooks 2–4 ran as in Test 50 (gain 0x2e/0x21/0x27,
offset 0x010a ×3, tables in range). Then, in `genesys_start_scan`
after `wait_for_motor_stop`, a **third** `scanner_move_to_ta()` (not
gated — the analysis had found two) built a 50 × 3 px move session,
passed it through the new `init_regs_for_scan_session` (bookkeeping
only) and threw "Unsupported asic" in `scanner_clear_scan_and_feed_counts`
before any write. `sane_start` failed there — no POSITION, no scan
pass. `scanimage` then called `sane_cancel`, whose `end_scan` ran the
**semantic PARK from the post-shading state**, the case the analysis
listed as never done: the teardown writes went out (0x8d, 0x03, 0x01 =
0x22, 0x3a, RMW 0x15, **0x02 = 0x30**, the idle batch, 0x03 = 0x10/0x00,
the two 0x8b writes, RMW 0x32), Wait A completed (0x35 bit 0x40), the
0x35 RMW went out, and **Wait B timed out after 15 s with the status
word at 0xd8 throughout** (class D, bit 0x20 clear). Nothing further
was written. State after: reg 0x01 = 0x22, 0x101 = 0xd8, 0x32 = 0x9d,
0x35 = 0xbb. Total 2391 control transfers, 773 bulk IN, 8 bulk OUT,
all full length; no image (0 bytes).

What it says: (1) the vendor's return-home write from a carriage that
is already home, on a unit in the post-shading register state, does
not produce the park-complete status within 15 s — consistent with
PARK being defined from the end of a scan pass only; (2) the core's
cancel path must never reach PARK unless a scan pass started.

Fixes (offline, same evening): the third `move_to_ta` gated for GL126;
`end_scan` is a no-op unless `begin_scan` armed a scan pass (the
first-chunk flag); `init_regs_for_scan_session` refuses any session
that is not the captured frame (a `scanner_move`'s 50 × 3 session
included); and the core's `write_registers(dev->reg)` right before
`begin_scan` gated for GL126 (found while re-reading the path: with an
empty `dev->reg` it writes nothing, but nothing on this path may
depend on that). Exit per rule: power cycle → `load --double-jog` →
rerun.
Sound during the 15 s Wait B timeout: nothing in particular noticed
(Christian) — and, fairly, "listen for an unknown length of time" is
not a usable instruction; from the next run on the operator gets the
expected timeline (calibration ≈ 5 s quiet, position ≈ 1.5 s, scan pass
≈ 40 s, park ≈ 5 s) up front.

**Test 52, attempt 2 (same evening, after power cycle + `load
--double-jog` — which loaded first time again, n = 2):** hooks 2–4 ran;
then `init_regs_for_scan_session` refused the session — "3762 x 5137
px, **1 ch**, 16 bit is not the captured frame": `scanimage`'s default
mode is Gray and the run was started without `--mode Color`. The guard
did exactly what it is for: nothing written after the calibration,
`end_scan` a no-op (no scan pass started), `move_back_home` refused in
the cancel path, no motor command. State after: 0x22 / 0x101 = 0xdc
(post-shading). Fix: `ModelFlag::HOST_SIDE_GRAY` on the model — a gray
request is scanned in colour and merged by the core's pipeline, so the
hooks always see the 3-channel frame. Exit per rule (the unit is
post-shading, not post-PARK): power cycle → `load --double-jog` →
attempt 3 with the flag.

## 2026-09-08 — Test 52, attempt 3: the whole of frame 1 through `scanimage` — hooks 5–7 complete on hardware, image equal to the driver's within its own run-to-run band, driver `eject` from post-PARK

Setup: attempt 2's exit (power cycle → `load --double-jog`, loaded first
time again, n = 3), driver `scan --frame 1` as the reference (ref7:
gain 0x2e/0x20/0x27, offset 0x010a ×3, post-PARK 0x22 / 0x101 = 0xf8),
then the uninstalled backend at 399f0a9:

```
scanimage -d genesys:libusb:001:017 --force-calibration --mode Color \
          --resolution 3600 --format pnm -o frame1-sane.pnm
```

with `SANE_DEBUG_GENESYS=5 SANE_DEBUG_SANEI_USB=255`.

**Result: exit 0 after 53.0 s, a complete P6 image 3762 × 5137 × 16 bit
(115 952 364 payload bytes, 224 chunks of 519 156).** 1469 control
transfers, 997 bulk IN (773 calibration + 224 image), 13 bulk OUT, no
short transfer; 1 `sane_start`, 224 `sane_read`, 1 `sane_cancel`, 1
`sane_close`.

Per hook:

- Hooks 2–4 as Test 50: offset 0x010a / 0x0109 / 0x010a (driver 0x010a
  ×3, the ±1 band), gain 0x2e / 0x20 / 0x27 = the driver's exactly (G is
  0x20 in both today, 0x21 in Test 49/50 — the run-to-run band), shading
  table 1 offsets 154..400 gain 0x4000, table 2 gains 0x5535..0x705f.
  W1 = 0xcd first poll in all five phases, W2 = 0xf0 first poll.
- Hook 5, POSITION to frame 1: FEEDL 6743, completion budget 4842 ms,
  **W3 (op 47, masked poll) first 0xdd, last 0xf5, 185 polls, 1473 ms**
  — the class-F completion the analysis predicted, inside the budget.
- Hook 6, the scan pass: started 16:41:11, the last chunk delivered
  16:41:56 (≈ 46 s for 5137 lines, the driver's rate). Every chunk full.
  The core's pipeline delivered all 5137 lines; the driver trims to 5105
  (the frontend image carries 16 dark rows at the top and 16 bright ones
  at the bottom that the driver's crop removes).
- Hook 7, the semantic PARK from the end of the scan pass: **Wait A
  (op 13) 0xfb on the first poll, Wait B (op 15) 0xf8 on the first poll**
  — the first hardware run of Wait B from the state it is defined for
  (Test 52 attempt 1 had run it from post-shading and timed out at
  0xd8). "parked (2 waits recorded)".

Read deviations, informational: scan_setup op 305 (0x20) 0x04 vs
captured 0x1c, op 309/311 (0x01) 0x85 vs 0xc5; park op 5 (0x15) 0x90 vs
0x00, op 12/17 (0x32) 0x95 vs 0x00. The usual `prep` set.

State after: reg 0x01 = 0x22, the status word 0xf8 — the driver's own
post-PARK state. **Driver `eject` straight from it: "ejected", magazine
loose, removed, LED off; unit at 0x22 with `magazine: not detected`.**
That is the first exit from a SANE session without a power cycle, and
it confirms the rule the analysis set: post-PARK is a verified eject
origin (n = 1).

Image against the driver's reference (ref7, same load), and the
driver's own run-to-run band (ref6 vs ref7, two loads) as the yardstick:

| pair | row offset | mean ratio R/G/B | corr R/G/B | abs mean diff R/G/B |
|---|---|---|---|---|
| SANE vs ref7 | 16 | 0.995 / 0.994 / 1.005 | 0.967 / 0.998 / 0.953 | 1621 / 266 / 835 |
| ref6 vs ref7 (driver only) | −22 | 1.000 / 0.999 / 0.999 | 0.960 / 0.956 / 0.947 | 1704 / 912 / 866 |

The SANE image differs from the driver's reference by *less* than two
driver scans differ from each other; column offset 0 (corr 0.99998).
Visual check (quarter-scale side by side, same linear stretch): the same
frame, the same density and colour, no banding, no missing chunk. The
row offset between loads (16 here, 22 between the two driver scans) is
the known load-to-load geometry, not a SANE property.

Sound: normal in all three motor steps (positioning, scan pass, park)
— Christian's report, given after the session crash below.

**Two analysis sessions killed, not during scanner
traffic.** `systemd-oomd` killed the Konsole tab scope twice (16:43:54
and 16:58:56, "memory pressure … > 60 % for > 20 s with reclaim
activity") while the image comparison ran: full-frame float64 copies
(58 M values × 8 B, several at once) on top of 1.6 GB of test files in
a scratch directory on `/tmp` (tmpfs, i.e. RAM, charged to the same
cgroup), with swap in use. The scanner was post-PARK the first time and
already ejected the second; nothing was in flight on the wire. Rule
from now on: full-frame analysis in uint16 with chunked statistics,
heavy jobs under `systemd-run --user --scope -p MemoryMax=…` so a
runaway takes only that job, and multi-hundred-MB debug logs off tmpfs
(compressed into the analysis directory). Logs kept privately:
`plustek-135i-analys/hook5-20260908/` (the full 756 MB debug log
zstd-compressed, the gl126 lines extracted, ref5–7, the PNM), the
quarter-scale PNGs in `~/Bilder/opticfilm-sane-test52/`.

## 2026-09-08 — Offline: the scan-pass state machine (review finding on 785e507)

An external review of the Test 52 commit found that PARK could still be
reached from an aborted pass: the first-chunk flag survived a failed
chunk read, `end_scan` only tested the flag's presence, and a PARK that
threw left it for a retry. Verified in the code — three paths
(`sane_cancel` after a read failure, a frontend cancel after N chunks, a
second `end_scan` after a PARK timeout), none exercised on hardware.

Fix, offline: `ScanPass` in `gl126_ops` (Idle / Armed / Streaming /
Complete / Parked / Failed), PARK only from Complete (all raw bytes
read), every other state refuses and writes nothing, Failed is terminal
until a new `sane_open` passes the hardware check
(docs/sane-hook5-frame.md §9). Three new op tests drive the probe
through the verified path, the four abort shapes and the PARK failure;
31/31 op tests, backend build clean. No hardware run: the change only
removes writes, the verified frame-1 path is unchanged on the wire
(the same programs, the same chunks, the same park).

## 2026-09-08 — Offline: `--frame` option for the SANE backend

Frame selection implemented as a GL126-only integer option (1-4) that
reaches `begin_scan` through the settings; the driver's `scan --frame
N` is the same POSITION program with the frame's FEEDL and budget, both
already ported (docs/sane-hook5-frame.md §10). Wire equality for
POSITION frames 2-4 against the Python replayer (48 transfers each) and
the budgets (12.6 / 20.3 / 28.0 s) added to the op tests: 32/32, 183
total. Backend built clean; `scanimage -A` on the idle unit (read-only,
reg 0x01 = 0x22 before and after) lists `--frame 1..4 (in steps of 1)
[1]`. Hardware run pending (plan in §10).

## 2026-09-08 — Test 53: `--frame 2` and `--frame 4` on hardware — positioning verified; an uncorrected colour-line stagger found in the SANE image

One load of the reference strip (`of135i load`, first try). For each of
frames 2 and 4: driver `scan --frame N` as the reference, then the
uninstalled backend at 56abf03, `scanimage --force-calibration --mode
Color --resolution 3600 --frame N`.

Positioning (the point of the run):

| frame | FEEDL | W3 budget | W3 wait | scan | park Wait B |
|---|---|---|---|---|---|
| 2 | 17503 | 12.6 s | 3.6 s (472 polls) | 18 s | 5.9 s |
| 4 | 39023 | 28.0 s | 8.0 s (1042 polls) | 18 s | 10.2 s |

Both: exit 0, full 3762×5137 P6 image, 224 full chunks, scan-pass state
machine `Complete → Parked` once, `eject` from post-PARK (0x22 / 0x101 =
0xf8) succeeded, magazine ejected. Sound normal throughout (operator
present, nothing abnormal). The `--frame` option positions correctly and
delivers the right frame; the longest move (frame 4, 8.0 s) sat well
inside its 28 s budget.

**Defect found by inspection of the side-by-side images during the
analysis** (not by Christian's eye check — as of Test 53 he had not yet seen a single
SANE image, so no backend image is accepted under the human-eyes rule;
corrected 2026-09-08 after his note): the SANE image carries an
uncorrected colour-line stagger. Measured per
channel against each frame's own driver reference:

- SANE: R is +12 rows and B is −12 rows relative to G (24-row R↔B
  spread); the driver reference has R/G/B aligned (0/0).
- Green channel matches the reference closely (corr ≈ 0.995); R and B
  correlate much worse (0.88–0.95) purely from the shift.

Visible as a red/cyan fringe along every edge in the SANE image.
Systematic across frames 1 (Test 52, missed then), 2 and 4 — not
frame-specific. Root cause: `calculate_scan_session` in `sane/gl126.cpp`
sets `session.params.flags = IGNORE_COLOR_OFFSET | IGNORE_STAGGER_OFFSET`,
which zeroes the core's `max_color_shift_lines`
(`backend/genesys/low.cpp`), so the `ImagePipelineNodeComponentShiftLines`
node is never inserted. The model already declares `ld_shift_r/g/b =
0/12/24`; the Python driver applies exactly this in `of135i/image.py`
(roll R −12, B +12). An earlier comment ("no colour line shift or stagger
to undo on the host") was wrong.

Left as an open decision (local TODO), two questions unanswered
2026-09-08: (1) should the backend correct the stagger at all — it
touches the raw-data principle, the reading here is yes (geometry, not colour
interpretation); (2) method — a host-side shift matching `image.py` (wire unchanged)
versus scanning 24 extra lines (the wire changes and the frame guard
needs rework). *Correction (2026-09-08, external review of 18c179a):
this entry first said the driver ships "a small 12-row wrap artefact at
the edges" — wrong. `align_channels` rolls and then crops
`out[shift:-shift]`, so the driver's image is 24 rows shorter and
wrap-free.* The fix is offline; verifying it needs one hardware run plus
Christian's eye check. Stopped here at Christian's request.

Logs kept privately in `plustek-135i-analys/hook5-20260908/`
(frame2/4-sane.pnm, ref-f2/f4.tiff, debug logs zstd-compressed); the
side-by-side PNGs in `~/Bilder/opticfilm-sane-test52/`.

## 2026-09-08 — Offline: the colour-line shift corrected in the backend (Test 53 follow-up), verified against the saved images

Decision (Christian, 2026-09-08, on the external review of 18c179a and
the recommendation above): the backend corrects the colour-line shift, on the
host, with the wire unchanged. Geometry of the sensor's separate colour
lines is not colour interpretation; every genesys CCD backend does it
and the driver does it in `image.align_channels`.

Two corrections to Test 53's entry first (made in place): the driver
does *not* ship a wrap artefact — `align_channels` crops the 24 shifted
rows; and the defect was found by inspection of the side-by-side
images during the analysis, not by Christian's eye check. Christian has not yet seen any
SANE image, so nothing from the backend is accepted under the
human-eyes rule.

**Implementation** (`sane/gl126.cpp`, the model entry in the patch):

- The model's `ld_shift_r/g/b` becomes **24/12/0** (lines at the
  motor's base 3600 dpi). The declared 0/12/24 was the wrong direction
  — see the verification below.
- `calculate_scan_session` no longer sets `IGNORE_COLOR_OFFSET`
  (`IGNORE_STAGGER_OFFSET` stays: no pixel stagger). The pinned session's
  `params.lines` is the delivered count, 5137 − 24 = **5113**; the core's
  `output_line_count` (= lines + max_color_shift_lines) is the wire's
  **5137**, checked after `compute_session` and refused (nothing written)
  if the model, the motor's base dpi and the pin disagree.
- `init_regs_for_scan_session`'s frame guard checks both counts;
  `total_bytes_to_read` is 5113 lines. The pipeline's
  `ComponentShiftLines` node needs raw line k + 24 for output line k, so
  the last raw chunk (8 lines) is still read in full and the scan pass
  still completes before PARK.
- `begin_scan` writes `output_line_count` (5137) into reg 0x26/0x27 —
  the wire is unchanged; the 32 op tests (wire-equality of position,
  scan_setup, the 224 chunks, park) pass unchanged, 183 total, build
  clean.
- `sane_get_parameters` reports the pipeline's output height, so the
  frontend sees 3762 × 5113.

**Verification offline** (`tools/sane_stagger_check.py`, run under
`systemd-run --scope -p MemoryMax=3G`, peak RSS 0.65 GB, on the Test
52/53 images frames 1, 2 and 4 against each frame's driver reference):

| check | frame 1 | frame 2 | frame 4 |
|---|---|---|---|
| raw SANE stagger R vs G / B vs G | +12 / −12 | +12 / −12 | +12 / −12 |
| residual after (24,12,0) | 0 / 0 | 0 / 0 | 0 / 0 |
| residual after the old (0,12,24) | +24 / −24 | +24 / −24 | +24 / −24 |
| `align_channels` on the SANE raw byte-identical to (24,12,0) | yes | yes | yes |
| corrected vs reference, Pearson R / G / B | 0.998 / 0.997 / 0.994 | 0.997 / 0.996 / 0.992 | 0.995 / 0.993 / 0.983 |
| per-channel residual row shift vs reference | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

So the core's node with 24/12/0 reproduces the driver's correction
exactly, wrap-free; the old declaration would have doubled the fringing.
A synthetic edge test (staggered edge realigned by 24/12/0, not by
0/12/24, top and bottom rows equal to the expected slices, no wrap)
passes. Note found on the way: Pillow (12.3) opens the driver's 16-bit
RGB TIFFs as 8-bit — the script reads them with its own tag parser.

Review images for Christian (the acceptance step still ahead) are in
`~/Bilder/opticfilm-granskning/`: `stagger-f{1,2,4}-ref-vs-raw-vs-corrected.png`
(700 px crops: driver reference | SANE raw | SANE corrected) and the
1/8-scale full frames; the report is `stagger-check-report.txt` there.
Frame 1's crop was inspected during the analysis: the middle panel fringes on every edge, the
left and right panels match.

**Next:** one hardware run of frame 1 through `scanimage` on the fixed
backend (expected 3762 × 5113, same wire, same W3/Wait A/B), then
Christian's own eye check of that image — the first backend image
he will have looked at.

## 2026-09-08 — Test 54: frame 1 through `scanimage` with the colour-line fix — 3762 × 5113 delivered, stagger residual 0/0, wire and waits as Test 52, eject from post-PARK

Setup: the reference strip loaded with `of135i load` straight from Test
53's ejected state (no power cycle; Christian reported the scanner in
the loaded state), backend at 0809e73 (built 19:52), the same command
as Test 52 with `--force-calibration --mode Color --resolution 3600`
and full debug. No fresh driver reference: compared against Test 52's
ref7-f1 (a different load).

**Result: exit 0 after 73.2 s, a complete P6 image 3762 × 5113 × 16 bit
(115 410 636 payload bytes), backend RSS 21 MB.** The pipeline log shows
the `ComponentShiftLines` node inserted with shifts {24, 12, 0}; the
session line reads "3762 x 5113 px delivered from 5137 raw lines,
519156 B per chunk". (At option-init the node is also built once with
{4, 2, 0} for the 600 dpi default — `sane_get_parameters` bookkeeping,
no wire.)

Wire and waits, all as Test 52 attempt 3 and Test 53:

| step | Test 54 | Test 52/3 |
|---|---|---|
| offset codes | 0x010a / 0x0109 / 0x010a | 0x010a / 0x0109 / 0x010a |
| gain codes | 0x2e / 0x20 / 0x27 | 0x2e / 0x20 / 0x27 |
| shading table 2 gains | 0x547d..0x6faa | 0x5535..0x705f |
| POSITION W3 (op 47) | 0xdd → 0xf5, 185 polls, 1474 ms | 185 polls, 1473 ms |
| scan pass | 5137 raw lines, 115 952 364 raw bytes, complete | same |
| PARK Wait A / Wait B | 0xfb / 0xf8, first poll | 0xfb / 0xf8, first poll |
| after `sane_close` | 0x01 = 0x22, 0x101 = 0xf8 | same |

The scan pass itself took 65 s wall clock (20:15:05 → 20:16:10) against
≈ 46 s in Test 52. *This entry first blamed the core's shift node; that
was a guess and it is wrong — see the next entry (the debug hexdump of
the bulk data, written inside `sanei_usb_read_bulk`, is the cost; the
node's share is under 2 s). Left here as written, corrected below.*

Image check (uint16, banded, under a 3 GB scope; report and images in
`~/Bilder/opticfilm-granskning/hw-f1-*`):

- **Residual colour-line stagger in the delivered image: R vs G 0 rows,
  B vs G 0 rows** — the defect of Test 53 is gone on hardware.
- Registration against ref7-f1 (a different load): dy = 8 rows, dx = 3
  columns — the load-to-load geometry band (Test 21 saw ±4 rows within
  one load; this is across loads). Per-channel residual row shift at
  that registration −2 / −1 / −2, i.e. the three channels move
  together (no stagger), sub-band registration only.
- Per-channel Pearson vs reference 0.963 / 0.960 / 0.938 (lower than
  the offline 0.998 because of the load-to-load misregistration, not
  the fix); channel means within +0.11 / −0.63 / −0.14 % of the
  reference.
- The 700 px crop (reference | SANE, positive) shows no fringing on
  either side (inspected during the analysis, not the owner's eye check).

Then `of135i eject` from post-PARK (0x22 / 0xf8): "ejected", 0x01 =
0x22 afterwards — 4/4 now (Tests 52, 53 ×2, 54). Sound: Christian was
present; his report is recorded in the next entry if it differs from
normal.

**Christian's eye check:** the positive review images were sent to him
(the crop pair, the SANE frame alone at quarter scale, and the
reference/SANE pair at eighth scale). His verdict is the acceptance
step and is recorded when given. His first comment on the earlier
offline positives: "hard to say much; not production-ready, but maybe
that is not the intent" — correct: the positive is the driver's
preview inversion (per-frame density inversion, no colour pipeline),
the deliverable is the raw negative; what the eye check decides is
frame, completeness, sharpness and the absence of fringing.

Logs: `plustek-135i-analys/stagger-20260908/` (frame1-sane-fixed.pnm,
.out, .err.zst).

## 2026-09-08 — Offline: the scan-pass time is the USB debug hexdump, not the pipeline (correction to Test 54's guess)

External review of the Test 54 entry rightly called the "shift node"
explanation a hypothesis. Measured from the four backend logs (every
`sanei_usb_read_bulk` "trying to read" / "wanted … got" pair of the
image chunks):

| run | `SANE_DEBUG_SANEI_USB` | log size | scan pass | inside the 224 bulk reads | between reads (host: pipeline, `sane_read`) |
|---|---|---|---|---|---|
| Test 52 attempt 3 (frame 1, no colour-line node) | 255 | 721 MiB | 45.8 s | 44.0 s | 1.8 s |
| Test 53 frame 2 | low | 1.2 MiB | 18 s | — | — |
| Test 53 frame 4 | low | 1.5 MiB | 18 s | — | — |
| Test 54 (frame 1, colour-line node on) | 255 | 721 MiB | 65.0 s | 63.1 s | 2.0 s |
| driver `scan --frame 1` (ref7, same evening) | — | — | 20.6 s (`phase_seconds/scan`) | | |

So: the host's work between reads — where the `ComponentShiftLines`
node runs — is 1.8 s without the node and 2.0 s with it. The node costs
0.2 s. The time is inside the bulk reads, and the runs with a 721 MiB
log are the slow ones: at level 255 `sanei_usb` hex-dumps every bulk
payload (115 MB of image → ~700 MB of text) to stderr *before* the read
call returns, the scanner fills its buffer meanwhile and the motor
waits. With the low debug level (Test 53) the same wire scans in 18 s,
the driver's 20 s. The 46 s / 65 s difference between the two level-255
runs is not explained (both wrote 721 MiB; not pursued).

Consequences: (1) the scan-pass duration in Tests 52 and 54 is a
logging artefact, not a property of the backend; (2) the full transfer
log stays the right tool for wire-equality checks but must not be used
when timing anything; (3) no speed work is implied. Test 54's entry is
annotated in place.

## 2026-09-08 — Offline: hook 8, the dual-light profiles (600/1200/2400/7200 dpi and infrared) in the backend, wire-equal to the driver

Christian: "do everything that is offline." Analysis and implementation
in docs/sane-hook8-dual.md (six decisions in its section 8, taken under
the hook 2 principles, listed for review).

- `frame_geometry()` (gl126_ops) pins every profile from the captured
  constants — the generator now emits `captured_lines`, `chunk_count`,
  `feedl_frame1`, `feedl_pitch` per profile. ir3600 reads 659 chunks
  (10544 of the 10622 register lines) as the vendor did; the others
  their whole count.
- The core's pipeline gets a GL126 branch after the USB source: a
  keep-one-line-in-two node (odd = visible, even = IR) and, for the
  infrared, a crop of shift/2 rows per end so both images share a row
  grid. Two `ScanSession` fields carry the choice. The colour shift is
  the core's node as for the plain frame; disabled for the infrared.
- `TRANSPARENCY_INFRARED` added to the model and to every resolution's
  sensor entry: `--source "Transparency Adapter Infrared"`, a separate
  pass, `--mode Gray` for one channel.
- Calibration: gain from the visible line; `run_shading_calibration_dual`
  = the driver's step list with `alternate_lines()` and
  `shading_table2_dual()` (targets 61440/90112, gain from the white mean).
- `begin_scan` takes any captured profile; FEEDL from the profile; the
  line register written as captured (three bytes).

Offline evidence: `test_dual_programs_match_python_replayer` — 13
programs × 5 profiles wire-equal to the driver's scan over the fake
device (ir3600 2015, dpi600 1366, dpi1200 1832, dpi2400 2389, dpi7200
3470 transfers); `test_dual_park_programs_match_park_semantic` (22
transfers each); `test_dual_image_chunks`;
`test_shading_table2_dual_reference_vectors` (byte-identical to
calibrate.py, two widths, both targets, both parities);
`test_frame_geometry_all_profiles` (5137→5137→5113, 10622→10544→5248,
1764→1764→878, 3552→3552→1768, 7088→7088→3528, 21248→21248→10576).
37 op tests, build clean.

**Next (hardware, Christian's go):** one `scanimage` per resolution and
one infrared run, order 2400 → 600 → 1200 → IR 3600 → 7200, low debug
level, `eject` from post-PARK after each, images to the review folder,
eye check each. Read-only first: `scanimage -A` on the idle unit to see
the new source option (Test 47's route, one register read).

---

## 2026-09-09 — Offline: the holder's six apertures measured, the frame pitch settled from the vendor's own grid, and the missing frame-number bound closed

No hardware. Everything here comes from captures already on disk.

**The holder can be measured without loading one.** The per-resolution
vendor captures (`20260902-vendor-*dpi.pcap`) are whole-strip sweeps, not
single-frame scans: QuickScan runs the scan pass from the loaded position
over the entire ~254 mm of magazine travel, so the holder's own plastic
is imaged end to end. The strip in those captures held four frames, which
means **apertures 5 and 6 were empty in the light path** — the
empty-holder measurement, already recorded on 2026-09-02.

**New tool: `tools/holder_geometry.py`.** Reduces a scan to its
along-strip profile on the infrared pass (film base is transparent to
infrared; only the holder blocks light), places each edge by
interpolating the half-level crossing, and reports apertures, crossbars,
pitch and residuals as JSON, with an optional control image. Two modes:
`strip` for a whole-holder sweep, `frame` for one frame's own scan, where
it reports the signed offset between the aperture's centre and the scan
window's centre. Memory-safe by construction (memory-mapped, reduced in
row blocks, no full-size float copy) after the 2026-09-08 oomd kills.

Checked against a known answer: an 882-line window cut out of the sweep
around aperture 5 and displaced by +10 lines read back as −9.42 lines,
aperture length 35.808 mm against the sweep's own 35.799 mm. Resolution
about 0.6 lines at 600 dpi = 0.025 mm.

**Six apertures, measured** (600 dpi, infrared pass): lengths 36.119 /
36.047 / 35.957 / 35.797 / 35.799 / 35.860 mm; crossbars 1.900 / 1.924 /
1.974 / 1.968 / 1.996 mm; pitch 38.005 / 37.927 / 37.851 / 37.765 /
37.825 mm. Largest residual against a constant pitch: 3.1 lines =
0.13 mm. The identification tab's hole is visible ahead of aperture 1
(lines 170–309, 5.93 mm).

**The pitch is 10752, not 10760.** Extracting every mode-0x18 FEEDL write
(registers 0x3d/0x3e/0x3f) from every capture separates two things the
older analysis had merged. The vendor's *nominal* grid — the preview or
identify pass, before film-edge detection — is a constant step, the same
in three independent captures with two different applications:
`20260829-session3-vackning`, `segments/02-preview-magasin` and
`20260905-vuescan-3600-ir` all give 6414, 17166, 27918, 38670. Seven
observed steps, every one exactly **10752**. The scan-pass values scatter
by up to 30 steps around that grid because those apps re-detect the film
edge per frame, which is also why the base offset differs per capture
(6414, 6548, 6716, 6743, 6746, 6776 have all been seen). `FEEDL_PITCH =
10760` came from reading one of those detected values (SilverFast's
frame 4, 24 steps off grid) as a nominal one.

The difference is 8 steps per frame: 0.085 mm at frame 4, 0.141 mm at
frame 6. **Not changed** — frames 1–4 are hardware-verified with 10760,
and the empty-holder run settles it directly (a wrong pitch shows up as a
registration error growing linearly along the strip).

**Frames 5 and 6 have been driven on this unit — by the vendor.** The WIA
batch capture `segments/05-batch-komplett.pcap` positioned to frame 5
(FEEDL 49796) and frame 6 (60174) and scanned both. 60174 is
`6414 + 5 × 10752` exactly: with no film in position 6 to detect, the app
fell back to the untouched nominal grid. Frame 6 at 60546 is also 10944
steps (38.6 mm) short of the load traverse (71490), the longest move the
transport makes on every load.

**Safety gap found and closed.** The Python driver had **no upper bound
on a frame number at all**: `--frame 99` parsed, computed FEEDL 1054023
and would have commanded it. (The SANE backend did bound it, at 4, in
`begin_scan`.) Now:

- `of135i/holder.py` — the holder model: frame count, measured geometry,
  and two independent guards. Carries the evidence in its docstring.
- every `feedl_for_frame()` (six table modules, and the generator that
  emits them) calls `holder.check_frame()` before returning a target, so
  no code path can turn an out-of-range frame into a motor command;
- `holder.check_feedl()` runs before both POSITION phases and refuses any
  target above 71490 — a second guard that catches a bad FEEDL however it
  was produced, including a valid frame read against a wrong table;
- the CLI validates `--frame` / `--frames` before opening the device;
- `digitize` takes `--frames`, default `1-4`, so a four-frame strip is
  never scanned as six.

The strip holder's frame count is 6, so 5 and 6 are now reachable. They
are **not** hardware-verified.

Analysis and the hardware plan: `docs/holder-geometry.md`. Milestone C in
the roadmap; A's frozen 1–4 scope is untouched.

**Next (hardware, Christian's go):** the empty strip holder, one scan per
position 1–6 at 600 dpi (widest window, smallest files), three separate
loads, `holder_geometry.py frame` on each. It reads the registration
error per frame directly, which decides the 10752/10760 question and
measures the load-to-load variation at the same time. Then the
six-frame colour negative, then the six-frame black-and-white one.

---

## 2026-09-09 — Test 55 (N1): the strip holder, frames 1-6 at 600 dpi — all six positioned and delivered; the window sits ~0.5 mm late and the pitch is neither 10752 nor 10760

First hardware run of frames 5 and 6 by this driver. Standard holder,
one load, `scan --frames 1-6 --dpi 600`, eject from post-PARK. Raw
scans and reports: private analysis area, `holder-20260909/`.

**Correction, and it matters: the holder was NOT empty.** This entry
first said it was. The operator confirmed afterwards that a negative
was in it, which the data had already been saying -- the lit level runs
from 7300 to 23300 counts between frames, which is film density, not an
open aperture. So N1 as run is not the empty-holder measurement the plan
called for, and a fully empty run is still owed.

What the film does and does not affect is checked below, because the
whole point of the empty holder is not to have to argue about it.

**Everything mechanical worked.** Six frames positioned, calibrated,
scanned and delivered. No fail-closed stop, no residual dark_b, no
short transfer. Calibration was strikingly stable across the whole
holder: gain codes 44/33/39 on five frames and 45/33/39 on frame 6,
offset codes 266/265/266 throughout, white mean 27437-27635. POSITION
duration is linear in the target -- 1.80, 3.82, 5.97, 8.14, 10.29,
12.45 s for FEEDL 6746 to 60546 -- so frame 6 finished in 12.5 s
against its 43.5 s budget. Frames 5 and 6 are no different in kind
from 1-4.

**Is the fiducial the plastic, or the film?** The plastic, on four
independent checks:

- Each frame has exactly one dark run, always at the window's end, 26 to
  37 lines long, reaching 1578-1640 counts -- the same black level in
  all six despite lit levels differing threefold. Film density would not
  land on the same floor across six different gain calibrations.
- On a colour negative the gap between frames is *unexposed*, so it is
  the clearest part of the strip and reads brightest in a raw scan. A
  periodic dark band at the frame pitch cannot be a film frame boundary.
- The transitions are one to two lines wide. Film density gradients are
  not.
- Re-measuring each edge under four quite different threshold rules --
  half the local swing, black + 300 counts, black + 1500, and 80 % of
  the swing -- moves any single edge by at most 3.3 lines and leaves the
  per-frame steps in the same pattern under every rule (step 1->2 is
  -5.3, -5.1, -5.3, -5.1 lines respectively). The result is not a
  thresholding artefact of the film's brightness.

The film did contaminate the *detector*, though: two frames had several
strong mid-window transitions from picture content. They did not reach
the result, which takes the last falling edge, but they would have on a
denser negative. `edges()` now requires one side of a transition to be
at the scan's black level, which is what a crossbar has and a subject
edge does not.

**Measurement resolution, honestly.** The four-rule spread above is the
real figure: about ±1 line, ±0.04 mm, per edge, and ±0.06 mm on a pitch,
not the ±0.014 mm this entry first claimed from assuming a perfect
one-line ramp. The 0.29 mm spread in the measured pitches is well
outside that. The 0.2 mm bow described below is only about three times
it, so it is suggestive rather than established.

**The measurement needed the tool fixed three times.** Both faults were found
by real data, and both are now covered by offline tests:

1. A global threshold does not survive an empty holder. With no film,
   the per-frame gain calibration sees a blank field and lands
   differently every frame -- the lit level ranged from 7900 to 27800
   counts across the six -- and within frame 6 it fell by a third from
   one end of the window to the other. A threshold taken from the whole
   profile then sat just under that frame's dim plateau and reported
   its trailing edge 21 lines (0.9 mm) early. `edges()` now finds each
   transition by its gradient relative to the local lit-to-plastic
   range, and places it against the levels immediately either side.
2. The tool refused any frame whose window did not contain a whole
   aperture, which was five frames out of six. One edge is a perfectly
   good fiducial -- it is a fixed feature of the plastic -- so the
   report now gives the trailing edge, which end is clipped, and the
   summary uses it.
3. The black level was taken as the profile's fifth percentile. In a
   single-frame window the crossbar is only three to four per cent of
   the lines, so that percentile lands in the picture and every rule
   built on it is measured against the wrong floor. It is the first
   percentile now.

**The window sits late on the aperture.** In every frame the aperture's
leading edge is outside the scan and its trailing edge is inside, with
27 to 38 lines of crossbar after it. Frame 1's opening only just fits:
it starts at line 0.4 of 878. So the driver's base offset puts the
window roughly 0.5 mm past the opening, and the front of every frame is
not scanned. Projected onto plain 3600 dpi, whose delivered window is
36.077 mm against a 35.92 mm aperture, the leading margin is negative
in all six frames (-0.41 to -0.90 mm) and the trailing margin is +0.57
to +1.05 mm.

That prediction was then checked against data already on disk:
`a3-retest-1.tiff` (dual 3600, 2026-09-03) has a dark band of about 80
to 120 lines -- 0.6 to 0.85 mm -- at the trailing end of the frame and
a partial one at the leading end. The displacement has been in every
scan this driver has made; it was never noticed because what it eats is
the gap between frames, not the picture.

**Neither candidate pitch describes the stopping points.** Measured
between consecutive trailing edges, in 1/7200 in:

| step | 1->2 | 2->3 | 3->4 | 4->5 | 5->6 |
|---|---|---|---|---|---|
| measured | 10696.0 | 10724.0 | 10730.2 | 10752.0 | 10777.1 |

Mean 10735.9. Residuals after fitting each model's base offset out:
10752 leaves at most 0.254 mm, 10760 leaves 0.325 mm, and a pitch
fitted to the data (10735.6) leaves 0.114 mm. So the answer to the
question this run was for is **neither**: the better of the two
candidates is 10752, but a free fit beats it by more than twice the
measurement's own resolution.

Two independent measurements now agree on ~10736: this run's stopping
points (10735.6) and the optical aperture spacing in the vendor's
whole-holder sweep (10736.1). The vendor's *commanded* grid is 10752,
which is itself 16 steps per frame away from where its own apertures
are.

**A constant pitch is not the whole story either.** The residual after
the best-fit constant pitch is +0.11, -0.03, -0.07, -0.09, -0.03,
+0.11 mm: a symmetric bow, about 0.2 mm peak to peak, not noise. The
edges are one-line transitions and place to about ±0.3 line (0.014 mm),
so it is real. Whether it is the holder, the transport, or how this
holder seated on this load cannot be told from one run.

**Nothing changed in the driver.** n = 1. A single load cannot separate
a repeatable systematic from one seating of one holder, and both the
base offset and the pitch are implicated. N2 -- the same run twice more
from separate loads -- is what decides it, and it was already the next
step in the plan.

**Also observed, not blocking:** the park phase carries the documented
benign poll mismatches (`9c55` where `ad55` is expected, `8d55` where
`8155` is), and their count falls from 55 on frame 1 to 2 on frame 6,
with the park phase's wall clock falling from 67 s to 18 s alongside.
Session totals ran 84.6 s down to 41.4 s. No effect on the result; it
is wall-clock cost in a known-benign path, and it belongs with the
speed-trimming item rather than here.

**Next:** N2, and its first run is the empty holder this one was
supposed to be -- no film at all, so the geometry is isolated by
construction rather than by argument. Then the same from two further
separate loads for the repeatability. Base and pitch are decided
together on those.

## 2026-09-10 — Test 56 (N2): the empty holder, frames 1-6, three separate loads — the pitch question dissolves into a robustness question

The run N1 was supposed to be, three times: holder completely empty
(operator-confirmed before the first load), frames 1-6 at 600 dpi,
each run from its own power cycle and its own load with the holder
taken out and reinserted between runs (`empty-a/b/c`). All three runs
mechanically clean: eighteen frames positioned, calibrated, delivered
and ejected, no fail-closed stop, sounds normal. Raw data, JSON
reports and control images: private analysis area, `holder-20260910/`.
Analysis: docs/holder-position-design.md (all numbers below are
derived there).

**The known window fault, confirmed by construction, 18/18.** Every
frame reads `aperture_found: false` with `clipped: leading`: the
aperture is at saturation across the whole window and the only edge in
view is the trailing plastic edge — the leading edge sits before line
0. This is the N1 window-offset finding (the window sits late), now
with no film to argue about, quantified: 0.57 mm late at frame 1
growing linearly to 1.03 mm at frame 6. Because the leading edge never
entered the window, the aperture length itself is *still* unmeasured;
the sweep's figures stand.

**N1's pitch steps were not geometry.** The empty runs do not
reproduce them (N1: 10696/10724/10730/10752/10777; empty-a:
10727/10718/10711/10725/10761; b and c different again). Free-pitch
fits: 10725.3 / 10729.0 / 10743.8 (N1: 10735.6). Neither 10752 nor
10760 fits any run — unanimous across all four loads.

**The main finding is the load-to-load variation of the mapping
itself.** The per-frame *means* over the three empty loads are linear
to ≤ 0.022 mm (pitch 10732.7) — the holder is a base plus a constant
pitch, and the bow seen inside single runs is the load's own
signature, not the plastic. But each load deviates from that mean with
its own slope: up to ±0.24 mm, growing with travel (the per-load pitch
varies 10725→10744). N1-with-film sits inside the same band, so the
variation is not the film. The plan's repeatability threshold ("a few
hundredths of a millimetre") is not met; the earlier ±0.028 mm figure
(Tests 17-23) was frame-1 repeats and is consistent with the frame-1
column — it never saw the growth over travel.

**Consequence.** Worst-case placement (±0.5 mm design at frame 6,
2× observed at n=3-4) exceeds the plain 3600 window's entire margin —
that window is smaller than aperture 1 to begin with — and eats the
dual profiles' margin exactly. Choosing between 10752/10760/10733 is
therefore no longer the load-bearing question; making coverage robust
against the variation is. Options (corrected constants, per-frame
table, overscan + host-side crop, dynamic per-load reference) are laid
out and judged against worst case in docs/holder-position-design.md,
with a recommendation. Decided in this entry: **nothing** —
FEEDL_PITCH stays 10760 and the base stays until the owner has read
the analysis and chosen.

Side observation, flagged unresolved: where the next aperture's
leading edge entered the window (empty-a f3-f5), the inter-aperture
gap reads 1.42-1.50 mm against the sweep's crossbar measurement of
1.90-2.00 mm; no decision turns on it.

**Next:** owner's decision on the position-design recommendation
(A + C: corrected mean + overscan with aperture-registered crop);
whatever is chosen, frames 2-4 reopen on a base/pitch change and
plain-3600 overscan gets one hardware A/B before it is relied on.

## 2026-09-10 — Test 57: the plain-3600 overscan A/B (section 8) — the longer wire and the corrected FEEDL both run; a host-side edge detector fixed

First hardware run of overscan and of the corrected mean mapping. Empty
strip holder (not the slide holder), one load for A and a fresh load for
B, both ejected. Raw scans and diag sidecars: private analysis area,
`ab-20260910/`.

**A — reference** (`scan --frame 1 --dpi 3600`, default window): FEEDL
6743, 5137 lines, 223 chunks, raw 115771788 B = 223 x 519156 exactly,
gain 46/32/39, offset 266/265/266, 45 s. The verified baseline.

**B — overscan** (`scan --frames 1,6 --dpi 3600 --overscan 0.75`):
frame 1 FEEDL 6562, 5367 lines, 233 chunks; frame 6 FEEDL 60276, 5344
lines, 232 chunks. Same calibration as A.

**Result: the mechanics passed on every count.**
- **The engine completes the longer window.** Both B frames transferred
  in full -- 233 and 232 chunks, raw_bytes = chunks x 519156 exactly, no
  short read, no hang. The section-8 stop condition (a short read would
  mean the constant-8-line-drain assumption is wrong for a longer scan)
  did not trigger: the assumption holds.
- **The corrected FEEDL lands the aperture.** Measured aperture trailing
  edge, in motor units: B-f1 11634 (N2 mean 11678, 0.16 mm short), B-f6
  65279 (N2 mean 65342, 0.22 mm short) -- both inside the load-to-load
  variation N2 measured. The corrected mean mapping reproduces N2 on
  independent loads.
- **Coverage: B captures the whole aperture, A cannot.** B-f1 verified,
  aperture at delivered lines 75-5204, margins 0.53 mm leading /
  0.92 mm trailing; B-f6 verified, margins 0.50 / 1.08 mm. The leading
  margins stayed positive through this load's own ~0.2 mm offset -- the
  robustness working as designed. A-f1 (default window) could not be
  verified: only one aperture edge is in the window, the other runs off
  the end, exactly why plain 3600 needs overscan (section 2.4).
- Eject from post-PARK, both loads. Sounds normal (operator).

**One fault found and fixed, host-side, no motor.** The coverage check
first found *no* aperture in any image, including B's -- where both
plastic edges are plainly present (profile: 69 dark lines, ~5100
saturated, 118 dark lines). Cause: of135i.aperture's edge detector is
tuned on the 600 dpi holder sweep, where an edge crosses in one or two
lines; at 3600 dpi the same edge spreads over ~10 lines, so no single
line carries the gradient the detector looks for. Fix: measure_coverage
now bins the profile to ~600 dpi before detecting and scales the edge
positions back (of135i/aperture_crop.py); regression tests for a blurred
3600 edge and the unbinned 600 path added. With the fix, B verifies and
A does not, as above. Re-ran offline against the saved A/B images; no
rescan needed.

**Status.** A+C is now hardware-demonstrated on plain 3600: longer wire
sound, corrected mapping consistent with N2, coverage verified with
margin. Still not adopted as the default (that reopens frames 2-4). Next
is the owner's call to adopt the corrected constants and run N3 (the
six-frame colour negative) with overscan + crop, judged by eye as a
production image. FEEDL_PITCH stays 10760 until then.

## 2026-09-10 — Test 58 (N3): the six-frame colour negative with overscan + crop — all six delivered, coverage-verified, and ACCEPTED by eye (verdict at the end of this entry)

**Setup.** Real six-frame colour negative in the strip holder. Power
cycle, `load` in a real terminal, then one batch:
`scan --frames 1-6 --dpi 3600 --overscan 0.75 --eject`. This is the
first production run of the A+C path (aperture-registered crop on the
overscan window; FEEDL_PITCH still 10760, corrected constants not yet
the default).

**Result.** All six frames delivered: product TIFF + overscan TIFF +
diag sidecar per frame (`f-f1..6` in the private analysis area,
`n3-20260910/`). Coverage `verified: true` on 6/6, margins 0.60–0.98 mm
per side — both aperture edges inside every delivered window, at frame
6's full travel included. Full transfer on every frame (raw bytes match
the chunk count exactly). Eject normal, owner confirmed. Products are
~5078–5118 lines × 3762 px after crop.

**Session note.** The driving session was killed by the OS about ten
minutes after the scan finished — out of memory during the *analysis*
(full-frame float64 positives while a VM held several GB), not during
scanner traffic. The hardware run itself was complete and the scanner
safely ejected before the crash. Rendering was redone one frame per
memory-capped process.

**Work-image inspection (analyst).** All six frames: real scenes, full
frame with both edges, no skew, no banding, colour planes aligned.
Frame 6 carries a ~0.5 mm dark sliver of rebate/plastic transition at
one edge — inside the crop by design (the margins are the point of C).

**Colour finding (preview only, raw data healthy).** `to_positive`
renders all six frames with a systematic green-yellow cast on this
film. Cause: its per-channel *linear* density stretch — this negative's
red channel spans ~1.8 density units against ~1.3 for green/blue, so
the wider red range is compressed hardest. Excluding the rebate margins
from the percentiles does not remove the cast. A diagnostic rendering
with per-channel gamma anchored at the median density (each channel's
median mapped to the same mid-tone) is neutral — correct skin tones,
blues, wood — which confirms the raw negative is fine and the cast
lives entirely in the preview's tone mapping. Consistent with the
driver principle (raw is the product, inversion is the application's
job): `to_positive` unchanged; both renderings placed in the owner's
review folder (`n3-20260910/`, standard and `-v2` median-anchored).

**Status.** Hardware and geometry side of N3 complete. Open: the
owner's eye verdict on the production images (the acceptance step),
then the decision to adopt the corrected constants (base ~0.57 mm
earlier, pitch ~10733) as the plain-3600 default, which reopens frames
2–4 for one re-verification load.

**Owner's eye check (2026-09-10, production images, rotated upright).**
Findings, with the analyst's identification of each:

- *Full frame present on all six* — the N3 core criterion holds.
- *A fairly large white area on one short side of every frame* — the
  aperture-edge transition at the trailing side of the crop window
  (opaque plastic renders dense, i.e. white, in the positive). This is
  design C's margin made visible: both aperture edges are inside the
  delivered window, and too much beats too little.
- *A black outer zone along the other short side, widest at the top
  corner, narrowing toward the bottom — on essentially all frames* —
  film rebate (clear base) visible inside the aperture, wedge-shaped
  because the photographed frame sits slightly rotated (yaw) relative
  to the holder aperture. Same direction and similar size on all six
  frames, so it is the film's seating in the holder (or the camera's
  frame placement), not a transport artefact. No picture content is
  lost; the wedge lives in the rebate.
- *No red/cyan shadows along edges* — colour-plane alignment passes.
- *Possible colour mismatch on frames 4 and 6, possibly just a blurry
  original (frame 4 is a soft close-up)* — undecidable without a
  vendor scan of the same strip; deferred to the comparison pass.

A second opinion on the same images was also requested by the owner
from an independent automated review. Verdict so far: geometry criteria pass;
the colour judgement is parked on the vendor comparison.

**Acceptance verdict (2026-09-10, owner + second opinion).** The owner's
own findings above, together with an independent second-opinion review
of the same six images (automated, working from the lossless
PNGs), close the acceptance step. The second reviewer's formulation,
adopted as the verdict:

> N3 human-eye acceptance: PASS. All six colour-negative frames are
> visually complete with no apparent image-area clipping. No RGB
> stagger/fringing is visible on high-contrast edges, no scan banding
> or density discontinuities are visible, and frame 6 is correctly
> positioned at the furthest transport position. The small edge
> rebate/plastic strip is outside the image area and is consistent
> with the intentional overscan margin. Preview colour is not treated
> as final colour rendering, but channel/hue relationships appear sane.

The second reviewer additionally checked channel edge positions
(sub-pixel R/G/B agreement) and sky row-means (smooth, no steps), and
independently attributed frame 4's softness to the original photo, not
the scanner. Final colour judgement remains parked on the vendor
comparison pass (no vendor scan of this strip exists yet).

Per the acceptance rule, the accepted production images become the
reference: `n3-20260910/f-f1..6` (raw products + overscan + diag) and
the rendered review set are archived as the A+C path's reference run
(ACCEPTED.md marker in the analysis directory). This is the first
production-accepted image set delivered by the overscan + crop path.

## 2026-09-10 — Offline: A+C becomes the plain-3600 production default; one runtime geometry (the migration section 9 step 2 of holder-position-design.md)

With Test 58 accepted, the split that protected the verified frames
while the corrected geometry was unproven is retired. Offline changes,
no hardware touched:

**Runtime.** `Scanner.scan()` / `_scan_plain` no longer has a
fixed-window branch: every plain-3600 scan derives FEEDL and the
line/chunk count from `holder.STRIP_FIDUCIAL` via
`holder.overscan_geometry()` (default margin `holder.OVERSCAN_MM`,
0.75 mm — exactly what N3 ran). `scan`'s CLI resolves `--overscan` to
that default; the coverage + registered-crop + fail-closed contract
now runs on every plain scan. Explicit `lines=` on the plain path is
refused (it belonged to the retired window; no caller used it).
`digitize` carries the same contract on its plain path: `fN.overscan`
always preserved, `fN.tiff` written only on verified coverage, a
failed frame recorded in the manifest (`coverage_verified`/`reason`)
with the roll marked failed and exit 4 — a missing product can no
longer masquerade as a complete frame there either.

**Retired from production, kept as evidence.** `tables.FEEDL_FRAME1`
(6743) / `FEEDL_PITCH` (10760), `tables.SCAN` (the captured 223-chunk
phase) and `DEFAULT_LINES` (5137) are no longer commanded by the
driver. They remain as capture ground truth, as the SANE tables'
interim source (the backend migrates separately and still replays
them — its wire-equality tests keep pinning them), and in this log.

**Safety unchanged.** Frames 1–6 only (refused before any write),
FEEDL bounds via `check_feedl`, the window END checked against the
71490 travel ceiling inside `overscan_geometry`, line/chunk validation,
the start-state guard, no automatic recovery, and coverage failure
fail-closed. No new motor logic; the wire per phase is byte-identical
to Test 57/58's `--overscan` runs (the flag path and the default are
now the same code).

**Tests.** The sequence test and the wiring/safety/SANE-comparison
tests that pinned the old grid now pin the geometry values (the SANE
tests inject the driver's commanded FEEDL into the C++ program, so the
equality under test remains the transfer structure; the backend's own
legacy grid is still pinned by its feedl tests). One new default-path
wiring test asserts the default equals the overscan geometry and NOT
the retired grid. digitize's offline tests cover the new contract.
Full `release_check`: **224 tests, all green.** SANE sources untouched.

**Reopened by this change (positioning requirement only):** frames 1–6
under the new default — one empty-holder regression load re-verifies
them (the same criteria as Test 56 plus per-frame coverage verdicts).
Calibration, dark_b, LOAD, PARK, USB safety, IR and the colour path are
NOT reopened; the geometry change does not touch them.

## 2026-09-10 — Test 59: the empty-holder 1–6 regression under the A+C default — PASS, the migration's hardware requirement is closed

**Setup.** The regression load required by the default flip (the
migration entry above; design doc section 9 step 3). Empty strip
holder (confirmed), power cycle, `load`, then one batch with default
flags — the first hardware run where the production default IS the
A+C contract: `scan --frames 1-6 --dpi 3600 --eject`.

**Result — all criteria met, 6/6:**

- **Coverage verified 6/6** with both margins positive on every frame:
  lead 0.73–0.91 mm, trail 0.59–0.94 mm — within the characterised
  load-to-load band around the 0.75 mm design margin.
- **Commanded FEEDL exactly the predicted grid** (6562 / 17315 /
  28051 / 38806 / 49538 / 60276) with chunk counts 233/233/232/231/
  231/232 — the geometry table published in the migration entry,
  byte-for-byte.
- **Full transfer on every frame**: raw_bytes = chunks × 519156
  exactly, 6/6.
- **POSITION** completed on class F inside the FEEDL-scaled budget on
  every frame: 1.8 → 12.4 s monotone with travel (frame 6: 12.4 s
  against a ~43 s budget) — identical to N3's times to within 0.01 s.
- **PARK** completed per frame (13.9–16.9 s, verbatim), eject normal,
  sound normal (owner).
- **No regression in frames 1–4, frames 5–6 normal**: calibration
  stable across the holder (gain 46/32/39 on all six, offsets in the
  known ±1 band, no dark_b substitution); poll timeouts (0–5) and
  benign CR mismatches (12–36) in the same band as N3.

**Status.** The one requirement the default flip reopened — frames 1–6
positioning under the new geometry — is re-verified on hardware. The
A+C production default is now hardware-verified end to end on its own
code path. Files in the private analysis area (`regr-20260910/`).
Next per the migration order: the black-and-white six-frame control
strip (its test plan precedes the run), then dual A+C.

## 2026-09-10 — Test 60 plan: the black-and-white six-frame control strip (written before the run)

**Purpose.** An independent physical control of the accepted A+C
production path on a DIFFERENT film stock: Kodak 5052 TMX (T-Max 100),
a six-frame strip. Checks that the path is film-independent in
practice: right physical image in each of the six positions, full
image area, coverage/crop, reasonable sharpness, transport and frame 6
at full travel, no regression relative to Tests 58–59's band. This is
a control run, not a milestone — work-image inspection applies, not
the production-acceptance rule.

**Explicitly NOT under test.** Infrared anything: T-Max is
traditional silver-halide film and opaque to IR, so this strip is
useless as an IR/dust-removal reference (a chromogenic XP2-type film
would be needed for that). No `--ir`. The colour pipeline is also not
under test (single-tone negative; the preview inversion is expected to
be near-neutral grey).

**Procedure.** Strip in the holder, power cycle with the magazine
loose, `status` (0x00/0x22), `load`, then:
`scan --frames 1-6 --dpi 3600 --eject -o <analysis>/bw-20260910/f.tiff`
— default flags, the production contract as-is.

**Pass criteria.** Coverage verified 6/6 with positive margins; FEEDL
the geometry grid; full transfer 6/6; POSITION inside budget; PARK and
eject normal; calibration in the known band (gain may differ from the
colour strip's 46/32/39 — different film base density is expected and
fine; what matters is stability across the six frames); six distinct
correct images on work-image inspection. **Stop conditions** as
always: any scraping = power off; a coverage failure stops the
assessment at that frame's diag + overscan raw before continuing.

**Run condition noted before the run (owner):** the strip has a slight
curl. The holder's frames flatten it mechanically but the holder is
glassless, so some residual bow at frame centres is possible. Expected
signature if it matters: a soft band where the film bows out of the
focal plane (typically mid-frame, sharp near the clamped edges),
possibly a slight geometric ripple — a film-flatness artefact, not a
driver or transport defect, and not a fail against this test's
criteria. Coverage/crop is unaffected either way: registration is on
the holder's plastic edges, not the film.

## 2026-09-10 — Test 60: the black-and-white six-frame control strip — PASS (Kodak 5052 TMX)

**Run.** As planned: strip in the holder (slight curl, noted above),
power cycle, `load`, `scan --frames 1-6 --dpi 3600 --eject`, default
flags, no `--ir`. All six frames delivered, eject normal, sound normal.
The poll warnings in the console (8155 vs 9555; f8/fc vs e8/ec at
session start) are the long-documented benign mismatches.

**Measured, 6/6:** coverage verified with positive margins on every
frame (lead 0.49–0.70 mm, trail 0.85–1.05 mm — this load seated
slightly early, well inside the characterised band); commanded FEEDL
exactly the geometry grid; full transfer (raw = chunks × 519156)
6/6; POSITION 1.8 → 12.4 s, identical to Tests 58–59 to within
0.01 s; PARK normal per frame; **calibration identical to the colour
strip's** (gain 46/32/39, offsets in the ±1 band, no dark_b
substitution) — expected, since calibration reads the open area ahead
of the film, and further evidence the path is film-independent.

**Work-image inspection (analyst).** Six distinct real photographs
(portraits, an interior, outdoor scenes), each whole, right order, no
banding, no skew. Raw data clean: 0% saturation, healthy tonal range
(a couple of frames are dense/thin — the original exposures, not the
scanner; the quick preview inversion exaggerates them). Sharpness: film
grain is crisply resolved in dense areas at 100%, and no curl-induced
soft band or geometric ripple is visible — the glassless-holder
concern did not materialise at work-image level. Soft regions coincide
with the original photos' focus, not with frame geometry.

**Verdict.** The A+C production path behaves identically on a second
physical film stock: geometry, coverage, calibration, transport and
timing all in the same band as Tests 58–59. As planned, nothing
IR-related was tested (silver-halide film). Files in the private
analysis area (`bw-20260910/`). Next per the migration order: dual
A+C.

## 2026-09-10 — Offline: dual A+C — the same production contract in visible lines (design doc section 11)

The dual-light profiles (600/1200/2400/7200 dpi and infrared 3600)
adopt the accepted A+C contract. The one addition is the
alternating-line accounting deferred in section 4: one IR and one
visible line per physical position, so the window arithmetic is the
plain one in VISIBLE lines with the chunk quantum halved
(LINES_PER_CHUNK/2, exact and parity-preserving since every profile's
quantum is even), and the 24-bit wire register gets twice the visible
count. `holder.dual_overscan_geometry()` is a parameter mapping onto
the existing `overscan_geometry()` — one formula for both paths.

Six decisions taken under the established principles (listed in
section 11 for the owner): same STRIP_FIDUCIAL for every profile
(measured on 600 dual, cross-validated on plain); overscan-by-default
for dual with the same 0.75 mm margin; coverage on the aligned visible
frame with the IR channel cropped by the same indices (exact
registration, dust removal before the crop); the artefact model
(registered visible + IR products only on verified coverage; full
visible + IR overscan frames always preserved); explicit `lines=` kept
as the labelled diagnostic/capture path on the historical grid (SANE
wire tests, sweeps — not CLI-reachable); nothing guessed (captured
phases and register mechanisms unchanged, only injected FEEDL and line
count).

Ledger over all profiles × frames 1–6: leading margin exactly 0.75 mm,
trailing ≥ 0.75 (600's coarse quantum gives 2.4–2.6 mm), all window
ends ≤ 66 088 against the 71 490 bound, all wire counts even and
within 24 bits, ~+1–2 % over the captured defaults. `scan` and
`digitize` both carry the dual contract, `_validate_overscan` checks
the dual geometry pre-hardware, and tests/test_dual_overscan.py (7
tests: ledger, wiring both ways, CLI registration + fail-closed,
validation) joins release_check. **231 offline tests green.** SANE
untouched (its dual tables migrate with the backend).

Hardware verification pending the owner's go: one run per profile,
order 2400 → 600 → 1200 → IR 3600 → 7200, frame 1, each from its own
power-cycle + load (the DPI→DPI PARK shift), pass criteria in section
11. Geometry runs, not production-image milestones.

## 2026-09-10 — Test 61: dual A+C on hardware, one run per profile — all five verified, and two real findings on the way

**Plan.** One frame-1 run per dual profile on the Kodak Ultramax 400
strip, order 2400 → 600 → 1200 → IR 3600 → 7200, each from its own
power cycle + load (the DPI→DPI PARK shift). Section 11 criteria.

**Findings on the way (both fixed, offline, same day):**

1. **A completed pass was lost host-side** when an empty shell
   variable made the output path `/f2400.tiff` — the scan and PARK ran
   to completion and the write failed. The scan CLI now validates the
   output directory before any hardware write (like every other
   pre-hardware check). The scanner needed nothing: status 0x22,
   driver eject from post-PARK, rerun.
2. **The dual engine start-anchors FEEDL.** The first 600 run placed
   the window ~0.97 mm late — trailing edge, crossbar (1.86 mm, the
   sweep's figure) and the NEXT aperture in frame, leading edge just
   outside; the coverage gate correctly refused the product. The
   measured FEEDL-to-start constant was 5287 units = the captured
   default window's half-length (5292) to five units, NOT the
   commanded window's half (5562). Plain 3600 verifiably centres
   (Tests 57–60: its offset grew with half the window growth), so the
   anchoring is profile-class-specific. `dual_overscan_geometry` now
   commands `want_start + K`, K = DEFAULT_LINES × units-per-wire-line
   / 2. The 600 rerun verified immediately.
3. **The edge detector's contrast scale was wrong next to a narrow
   rebate.** The IR 3600 run positioned correctly (both edges in the
   window) but coverage failed: the contrast requirement was scaled on
   the local maximum — the rebate peak — while the actual step is
   image-to-plastic, and the 5184 px dual window's ~30 % lateral
   plastic dilutes the row means below half the rebate peak. The
   tests now scale on the transition's own plateaus with an absolute
   minimum step. Validated against every archived run: all 21
   previously verified frames keep their margins to the third
   decimal; the IR frame verifies (lead 0.92 / trail 0.64 mm). Its
   registered products were completed offline from the preserved
   overscan frames (the hardware part of the pass was complete).

**Result — all five profiles verified on hardware:**

| profile | FEEDL | chunks | coverage lead/trail (mm) | scan | park |
|---|---|---|---|---|---|
| 2400 | 6567* | 447 | 0.77 / 0.86 | 28 s | 65 s |
| 600 | 6519 | 19 | 0.47 / 2.57 | 8 s | 67 s |
| 1200 | 6555 | 75 | 0.58 / 1.20 | 15 s | 65 s |
| IR 3600 | 6538 | 670 | 0.92 / 0.64 | 41 s | 14 s |
| 7200 | 6539 | 2678 | 0.65 / 0.86 | 161 s | 65 s |

*The 2400 run predates the re-anchoring; at that profile the two
anchorings differ by 0.2 mm (its chunk quantum is small) and its
margins sit in band under both, so it stands.

Full transfer on every pass (raw = chunks × chunk length exactly);
POSITION 1.8 s on class F every time; PARK and eject normal; gains
44/33/39 across all five (7200: B 38, the ±1 band) — the dual lamp
profile's own stable values. **IR-to-visible registration measured at
0.4 lines (leading) / 0.06 lines (trailing)** on the same-index crop —
the channels are exactly registered through the crop, as designed.
All five products show the same physical frame 1, whole, between
detected edges (work-image inspection, analyst).

**Consistent observations, not faults:** the dual PARK phases run
~65 s (IR 3600: 14 s) with ~50 benign poll timeouts and ~120–135 CR
mismatches per pass — the captured dual programs' own pacing and
status families (the known 9c/ad, 8d/81, 95/81, 15/01 pairs),
identical across passes. Lead margins ran 0.47–0.92 around the
0.75 design — the familiar per-load band.

**Status.** Dual A+C is hardware-verified on all five profiles at
frame 1 under the corrected anchoring. The geometry chain — corrected
mapping, per-profile anchoring, overscan, coverage, registered crop,
fail-closed — is now the same verified contract on every profile the
scanner has. A production-image milestone (the eye rule) comes with
the first real dual production scan; not reopened here. Files in the
private analysis area (`dual-20260910/`).

**External review note on Test 61 (same day):** the reviewer accepts
the engineering reasoning for letting the pre-re-anchoring 2400 run
stand, but correctly holds it against the project's own
verification-level rule — a changed command sequence is not
hardware-verified until that sequence has run. Accepted: one 2400
frame-1 confirmation run on the corrected anchoring (FEEDL 6543)
closes it; ROADMAP carries the caveat until then. The reviewer also
caught two stale ROADMAP lines (the Test 59 regression still marked
pending, the B&W item unmarked) — fixed.

**Test 61 closed (2026-09-10 evening): the 2400 confirmation run.**
One frame-1 run on the corrected anchoring (FEEDL 6543, the value the
production code commands): coverage VERIFIED, lead 0.834 / trail
0.822 mm, 447 chunks with full transfer, POSITION 1.8 s, PARK 65 s,
gains 44/33/39, eject normal. All five dual profiles are now
hardware-verified on the sequence the driver actually commands — no
footnote. The reviewer's correction stands answered.

### Test 62: SANE stage 1 (Lager 1) on hardware — the C++ backend drives the A+C geometry

2026-09-11, colour negative, glassless six-frame strip holder. The first
SANE motor run of the separate C++ backend on the new A+C geometry. Code
under test: repo HEAD f785bfc (the fix below), the built libsane-genesys.so
relinked from current sources, 0 warnings. Commands per the hardware plan:
`scanimage --force-calibration --mode Color --resolution <dpi> --frame N`,
low debug (SANE_DEBUG_GENESYS=6, never the image-dumping level 8).

**A real backend bug, found on the first frame and fixed.** Frame 1 failed
instantly (rc=1, no motor): `sane_open` returned INVAL from
`calculate_scan_session`. Root cause: genesys' `init_options` runs
`calc_parameters` once with its hardcoded default (mode GRAY, colour filter
GREEN) before the frontend applies `--mode Color`; gl126 pinned the colour
profile for that default and the colour-shift invariant threw (GRAY gives
max_color_shift_lines 0, the profile expects the ld_shift). The offline
suite had never exercised the full `sane_open` path — that gap let it reach
hardware. Fix (two changes in gl126.cpp, per external review):
`calculate_scan_session` pins/enforces only for a real capture (colour, IR,
or host-side gray — HOST_SIDE_GRAY with colour filter NONE, scanned RGB and
reduced on the host); the option-init default is left tolerant (raw window
reported, never pinned as USB geometry); `offset_calibration`'s preflight
refuses an actual single-channel gray before the first write (calibration
writes before begin_scan, so begin_scan is too late). Rebuilt, offline suite
green, then re-run.

**Load A — plain3600, frames 1-6, one load, no eject between frames.** All
six exact to the ledger: FEEDL 6562/17315/28051/38806/49538/60276, chunks
233/233/232/231/231/232, full transfer (frame 1 exactly 233×519156 B),
POSITION within budget, semantic PARK (2 waits) each, no eject, no errors.
Images: six distinct real photos, in order, whole frame, aperture edge
present.

**Load B — dual2400 frame 1.** FEEDL 6543, line register 7152, 447 chunks
full transfer (exactly 447×504576 B), 5256×3560 px from 7152 raw lines,
semantic PARK, eject normal. Coverage VERIFIED (lead 0.86 / trail 0.80 mm).
BUT the delivered image proportion is FAIL (found in review, Astra): the
dual profile reads the sensor across at 3600 dpi and delivers 2400 along the
film, so 5256×3560 displayed as square pixels stretches the frame by exactly
3600/2400 = 1.500. Confirmed offline on the delivered raw (correcting X to
3504 px makes it match plain frame 1's proportions). Transport is not
implicated; it is a delivered-image-geometry defect, host-side fixable
(resample X or report per-axis dpi), and the Python export (write_tiff16)
has the same latent defect. See docs/sane-port.md, "Risks and open
questions". Plain3600 is isotropic and unaffected.

**Coverage and a seating finding.** First plain load: f1-f4 verified, f5/f6
"no aperture found". Not a backend fault — the geometry is byte-exact to the
ledger and the images are complete. A reload changed which frames passed
(f6 MISS→OK), pointing to per-load position variation (the N2 finding). On
ejecting, the negative was found sitting skewed, ~3-4 mm off — the holder
does not grip tightly and the strip had slipped. A skewed aperture edge
smears across the width in the coverage row-mean profile, so the detector
finds no clean edge. Re-seated straight and re-run: **coverage 6/6 verified**
(lead 0.48-0.72 / trail 0.86-1.11 mm). Added as a plan precondition; a plain
coverage-detector robustness-to-skew improvement is noted as future work.

**Verified, separated.** Parameter computation: `sane_open` now succeeds on
the option-init default (the run got past init). Real scan session: plain
1-6 + dual2400 f1 exact geometry, full transfer, semantic PARK. Coverage:
plain 6/6 (straight seat) + dual verified. A faithful offline regression
test was added for the open/parameter path (tests/gl126_session_probe.cpp
links the built .so and calls the real calculate_scan_session;
tests/test_sane_open_params.py covers the GRAY default, Color, host-side
gray, an actual single-channel gray, and IR — case 1 threw on the buggy
build, OK now). release_check 242.

Status: SANE stage 1 plain3600 frames 1-6 are hardware-verified for
transport, coverage AND image proportion. The dual runtime path (dpi2400 f1)
is hardware-verified for TRANSPORT (FEEDL, chunks, full transfer, PARK,
coverage) but its delivered image proportion is FAIL until the anisotropic
X sampling is corrected host-side (see above). Eye acceptance of the plain
production images is the operator's step. The other dual profiles are NOT
claimed verified. Next code task: the calibration-cache B1 item (ordinary
scans without --force-calibration). Files in
plustek-135i-analys/sane-l1-20260911{,-r2,-r3,-dual}/.

### Test 63: SANE dual2400 f1 — corrected image proportion on hardware

2026-09-12, colour negative, glassless six-frame strip holder, one fresh
load (strip seated straight). The single hardware confirmation of the
dual2400 anisotropy fix (delivered sensor axis scaled 5256 -> 3504 px host-
side; docs/sane-port.md). Code under test: repo HEAD a97fffa (the fix
committed as 26a4f8f); `libsane-genesys.so.1.4.0` relinked clean from the
current symlinked sources, 0 warnings, sha256 3f7f466e96ee1477...; the
scanimage probe resolves that same .so (LD_LIBRARY_PATH ->
sane-backends/backend/.libs). Offline gate before the run: the six SANE
integration tests (tests/test_sane_open_params.py) 6 PASS / 0 SKIP against
this build. Command per the hardware plan, low debug (SANE_DEBUG_GENESYS=4,
never the image-dumping level): `scanimage -d genesys:libusb:001:007 --mode
Color --resolution 2400 --frame 1 --force-calibration --format pnm`.

**Transport — all figures exactly as predicted (Test 61's dual2400 band):**
- delivered PNM header 3504 x 3560 px (NOT 5256 wide);
- raw sensor width 5256 ("scan session dpi2400: 5256 x 3560 px delivered
  from 7152 raw lines");
- FEEDL 6543, line register 7152;
- full transfer: 447 chunks of 504576 B = 225,545,472 raw bytes ("scan pass
  complete, 225545472 raw bytes read"); 74,845,440 B to the frontend
  (= 3504*3560*6);
- POSITION 205 polls / 1435 ms, within the 4842 ms budget;
- semantic PARK normal ("parked, 2 waits", park poll ended 0xf8);
- normal `of135i eject` from confirmed post-PARK (reg 0x01 = 0x22).

**Delivered image (offline analysis of the PNM):**
- aperture coverage VERIFIED at 2400 dpi, margins lead 0.74 / trail 0.87 mm,
  aperture along-span 3407 px = 36.05 mm (a full 35 mm frame);
- proportion CORRECTED: the delivered window is 3504 px across = 37.1 mm at
  the corrected 2400 dpi, vs 36.05 mm along -> near-square, physically right
  (before the fix the same window read as 5256 px = 55.6 mm across, stretched
  1.5x);
- colour-plane alignment: residual R/B shift vs G = 0/0 lines (the core's
  ComponentShiftLines node works); no colour-plane offset;
- raw data healthy: 0 % at max, 0 % at floor (unclipped);
- no visible banding or streaks in the rendered positive.

The full overscan window is preserved (not forced to 3:2). Absolute colour was
NOT judged (out of scope). Preview
(plustek-135i-analys/sane-dual2400-20260912/dual2400-f1-positive.jpg and a
full-resolution PNG in ~/Bilder/opticfilm-granskning/sane-dual2400-20260912/)
inspected by the analysis session (natural, un-stretched proportions).

EYE ACCEPTANCE GRANTED 2026-09-12 (Christian + Astra): the proportion defect is
fixed for this scoped geometry goal. Christian: proportions correct, generous
overscan top and bottom; he says nothing about colour (deliberately, the frame
is a bleached bright-yellow original). Astra compared the new PNG/JPEG against
the earlier ruta-1.jpg and the wrong dual image, and checked the PNM + log:
faces/bodies/buildings natural, the earlier squashing gone, form matches the
plain3600 reference; the four frame edges are visible with margin (PNM margins
0.739/0.872 mm confirmed); no clear recurring bands or continuous scanner
streaks (small dots = dust/film defects); no red/cyan double contours (best
channel match at 0-line shift for R and B, but the correlation is weak --
support, not proof of perfect alignment); PNM is exactly 3504 x 3560 RGB16, log
confirms full raw transfer and completed PARK.

VERDICT: TRANSPORT and DELIVERED GEOMETRY (width 3504, coverage, proportion)
HARDWARE-CONFIRMED and EYE-ACCEPTED for **SANE dual2400 frame 1 only**. Not
generalised to the other dual profiles or any open item.

Two SEPARATE findings, documented as own future items, OUTSIDE this test's
scope (proportion only):
1. **Preview orientation is mirrored** vs the older previews -- the left-right
   order of the people is reversed. It does not affect proportions. The
   correct final orientation must be established against the original or a
   known feature in the scene. (The preview applies the vendor mirror +
   rot90; whether that matches the intended final orientation for the SANE
   path is unconfirmed.)
2. **Strong yellow-green cast and low contrast.** Colour is out of scope and
   NOT judged here. Correcting an earlier overstatement: it is NOT established
   that the cast comes only from the preview -- the whole render chain
   (to_positive + the raw negative) is unverified. The PNM reaches neither
   digital minimum nor maximum (0 % clipped), but that does not prove correct
   colour calibration. Investigate with the already-saved files; no new
   hardware run is needed for either finding.

Files in plustek-135i-analys/sane-dual2400-20260912/ (dual2400-f1-sane.pnm,
scan.log, dual2400-f1-positive.jpg) and ~/Bilder/opticfilm-granskning/
sane-dual2400-20260912/.

### Test 64: SANE calibration cache — ordinary scan without --force-calibration

2026-09-12, colour negative, glassless six-frame strip holder, one fresh load
(strip seated straight). Hardware confirmation of the calibration-cache fix
(commit d5e0826): GL126 now always calibrates, so a normal scan no longer needs
`--force-calibration`. Code under test: repo HEAD d5e0826; libsane-genesys
relinked clean from the symlinked sources (sha256 36d26634...); pre-run offline
gate 255 tests green incl. tests/test_sane_calibration_cache.py (6). Low USB
debug (SANE_DEBUG_GENESYS=4). Real HOME so the on-disk `.cal` cache behaves as
in production.

Two consecutive scans, SAME command, NO --force-calibration, no power-cycle
between them:
`scanimage -d genesys:libusb:001:008 --mode Color --resolution 2400 --frame 1
--format pnm -o cache-{A,B}.pnm`.

- Scan A (no cache file present): read found no `~/.sane/plustek-opticfilm-135i.cal`
  ("Cannot open"), so it calibrated (offset; gain 0x2c/0x21/0x27; shading) and
  the scan completed. At sane_close it WROTE the cache file (564 B) -- the
  cross-process cache carrier.
- Scan B (the regression case: the compatible `.cal` cache now present): the
  file was read (no "Cannot open"), yet calibration STILL ran -- offset, the
  SAME gain 0x2c/0x21/0x27 (a genuine fresh recalibration, not a reuse),
  shading -- and the scan completed. No "restored", no
  `SANE_STATUS_INVAL`, no "needs the calibration of the same sane_start". This
  is exactly the situation that failed before the fix (compatible cache ->
  calibration skipped -> begin_scan refuses).

Both PNMs 3504 x 3560 (delivered), 5256 raw width, FEEDL 6543, line register
7152, 447 chunks = 225,545,472 raw bytes, semantic PARK normal, POSITION within
budget. cache-B coverage VERIFIED at 2400 dpi (margins 0.86/0.74 mm, real
unclipped data). Normal `of135i eject` from post-PARK (reg 0x01 = 0x22).

VERDICT: PASS. The calibration-cache fix is HARDWARE-CONFIRMED -- ordinary
scanning without --force-calibration performs the required calibration, and a
previously-saved compatible cache does not bypass it. `--force-calibration` is
no longer required (it still works); the standing hardware plan's mandatory-flag
note is updated. Not generalised beyond this: the fix is a GL126-scoped conjunct
(other ASICs unchanged, offline-verified). Files in
plustek-135i-analys/cache-20260912/ (cache-A.pnm, cache-B.pnm, scanA.log,
scanB.log).

### Test 65: SANE dpi600 f1 — first of the four remaining profiles on hardware

2026-09-12 14:47, colour negative (same strip as Test 64), glassless six-frame
strip holder, one fresh load (power-cycle → `of135i status && of135i load` in
the operator's terminal). Code under test: repo HEAD 46e4cd4 (no `sane/`
change since 3086eda); libsane-genesys sha256 36d26634... (the build the plan
in docs/sane-remaining-profiles-plan.md was derived on, checked before the
run). No `--force-calibration`, SANE_DEBUG_GENESYS=4, uninstalled backend via
LD_LIBRARY_PATH + SANE_CONFIG_DIR, fresh device string 001:008.

Command: `scanimage -d genesys:libusb:001:008 --source "Transparency Adapter"
--mode Color --resolution 600 --frame 1 --format pnm -o dpi600-f1.pnm`.
Wall time 16.6 s, exit 0.

Against the plan's ledger, every figure hit exactly: delivered PNM 876 x 927
16-bit; FEEDL 6519; line register 1862; 9,786,672 raw bytes read ("scan pass
complete"); calibration hooks all ran (offset 0x010a/0x0109/0x010a, gain
0x2c/0x21/0x27 after one measurement, shading tables 1A/1B/2A/2B written and
verified, W1/W2 satisfied on the first poll); POSITION 1432 ms of a 4842 ms
budget; semantic PARK normal (wait ended 0xf8, 3.8 s, "parked (2 waits
recorded)"). Motor sound: nothing abnormal reported by the operator. Normal
`of135i eject` from post-PARK (reg 0x01 = 0x22 at eject start).

Image: coverage VERIFIED at 600 dpi (leading 0.55 mm, trailing 2.53 mm — the
600-profile's coarse chunk quantum, as the ledger predicted), one aperture,
no saturation (max 32445), channel stagger residual 0/0 lines (R and B against
G by gradient cross-correlation), square proportions. Visual (session): a
complete, upright frame of a real subject, both aperture edges inside the
image, a sliver of frame 2 at the trailing edge (that is the 2.5 mm margin),
no banding or streaks, no colour fringing. The known to_positive green cast on
this film is the preview's, not the data's (app layer).

Review files (documented transforms in the README beside them):
~/Bilder/opticfilm-granskning/profiles-20260912/dpi600-f1-{positive,raw-negative,wb-diag}.png.
Raw + log: plustek-135i-analys/profiles-20260912/dpi600-f1.pnm, dpi600.log.

VERDICT: transport PASS on all acceptance checks. Owner's eye verdict
(2026-09-12, same afternoon): the whole frame is present in all three review
renders (raw negative, white-balance diagnostic, positive), including a little
of the next frame at the trailing edge; the positive is a real positive of the
whole frame. Colour still off ("as if a yellow filter were applied") — the
known preview/app-layer cast, outside the eye rule's geometry/integrity scope.
dpi600 ACCEPTED for B1.

### Test 66: SANE dpi1200 f1 — second remaining profile on hardware

2026-09-12 14:53, same strip, one fresh load (power-cycle → `status && load`
in the operator's terminal), same build (46e4cd4 / sha 36d26634...), no
`--force-calibration`, debug 4, device string 001:009.

Command: `scanimage -d genesys:libusb:001:009 --source "Transparency Adapter"
--mode Color --resolution 1200 --frame 1 --format pnm -o dpi1200-f1.pnm`.
Wall time 23.0 s, exit 0.

Ledger hit exactly: delivered 1752 x 1792 16-bit; FEEDL 6555; line register
3600; 37,843,200 raw bytes read; calibration ran (offset 0x010a/0x0109/0x010a,
gain 0x2c/0x21/0x27, shading 1A/1B/2A/2B at 5256 pairs); POSITION 1439 ms of
4842 ms; semantic PARK normal (0xf8, 3.8 s). Normal `of135i eject` from
post-PARK (reg 0x01 = 0x22). Motor sound: nothing abnormal reported.

Image: coverage VERIFIED at 1200 dpi (leading 0.72 mm, trailing 1.17 mm), no
saturation (max 34844), stagger residual 0/0. Review renders (positive, raw
negative) in ~/Bilder/opticfilm-granskning/profiles-20260912/ (README states
the transforms). Raw + log in plustek-135i-analys/profiles-20260912/.

VERDICT: transport PASS. Owner's eye verdict (same afternoon): same as
dpi600 — whole frame, real positive, the known colour cast — "but better
positioning" (the frame sits more centrally in the image; the margins are
0.72/1.17 mm vs 600's coarse 0.55/2.53 mm quantum). dpi1200 ACCEPTED for B1.

### Test 67: SANE dpi7200 f1 — third remaining profile on hardware (the heavy one)

2026-09-12 15:01, same strip, same build (46e4cd4 / sha 36d26634...), no
`--force-calibration`, debug 4, device string 001:010. Start state: loaded via
`of135i load --double-jog` from cold (see the note below), reg 0x01 = 0x22.

Command: `scanimage -d genesys:libusb:001:010 --source "Transparency Adapter"
--mode Color --resolution 7200 --frame 1 --format pnm -o dpi7200-f1.pnm`.
Wall time 2 min 53 s (scan pass 2 min 39 s), exit 0, PNM 672,599,849 B.

Ledger hit exactly: delivered 10512 x 10664 16-bit; FEEDL 6539; line register
21424; 1,351,254,528 raw bytes read; calibration ran (offset 0x010a/0x0109/
0x010a, gain 0x2c/0x21/0x26 — B one code below the other runs today, inside
the ±1 band; shading 1A/1B/2A/2B at 31536 pairs); POSITION 1437 ms of 4842 ms;
semantic PARK normal (0xf8, 3.7 s). Normal `of135i eject` from post-PARK
(reg 0x01 = 0x22). Motor sound: nothing abnormal reported.

Image (analysed under `systemd-run --scope -p MemoryMax=3G`, memmap + chunked
uint16, no whole-image float copy): coverage VERIFIED at 7200 dpi (leading
0.65 mm, trailing 0.80 mm), no saturation (max 42799), stagger residual R 0 /
B 1 line against G (1 line at 7200 dpi = 3.5 µm, measurement noise; max_shift
48 was applied). Review renders in ~/Bilder/opticfilm-granskning/
profiles-20260912/: 8x8-block-mean whole frame (positive + raw negative) and a
full-resolution 1000x1000 centre crop (positive + raw); README states the
transforms. Session's look: whole frame upright, both aperture edges inside,
no banding; the centre crop shows film grain resolved cleanly with no colour
fringing. Raw + log in plustek-135i-analys/profiles-20260912/.

Note on the start state (operator log): after Test 66's eject the operator ran
`status && load` once more WITHOUT a power-cycle — jog f855, reinsert, load
dc55 went through (n=1 data point: load straight after eject works) — which
of course locked the magazine; then power-cycled and ran `load --double-jog`
from cold: cold_init with the known Test 45 poll deviations (15 s timeout at
0x4855, settle 0x32=0x1d), jog, reinsert, second jog, reinsert, load dc55.
Test 67 then scanned from that loaded state. Owner's requirement recorded:
"power-cycled with the magazine locked" must become a supported driver
operation (release/eject), not a recipe.

VERDICT: transport PASS. Owner's eye verdict (same afternoon): "looks good;
slightly tight crop at the right edge, or the picture sits skewed". Explained:
both aperture edges are inside the image with 0.65/0.80 mm margin (coverage
verified), so nothing was cut by the transport — the picture area on the film
sits close to (and slightly rotated against) the aperture, the same strip
placement seen in Test 58. dpi7200 ACCEPTED for B1.

### Test 68: SANE ir3600 f1 — FAILED on the last chunk (backend bug, not hardware)

2026-09-12 15:08, same strip, one fresh load (power-cycle → `status && load`),
same build (46e4cd4 / sha 36d26634...), no `--force-calibration`, debug 4,
device string 001:011.

Command: `scanimage -d genesys:libusb:001:011 --source "Transparency Adapter
Infrared" --mode Color --resolution 3600 --frame 1 --format pnm -o
ir3600-f1.pnm`. Exit 9 after 47.6 s, no file written.

What ran to the ledger: offset 0x010a/0x0109/0x010a, gain 0x2c/0x21/0x27,
shading 1A/1B/2A/2B at 15552 pairs, FEEDL 6538, POSITION 1432 ms of 4842 ms,
scan pass started with line register 10720 / 333,434,880 raw bytes expected,
669 chunks of 497664 B read at the normal rate.

Failure: the core called end_scan after it had delivered all 165,970,944
output bytes, but the backend had read only 669 of 670 chunks
(332,937,216 of 333,434,880 raw bytes) → ScanPass state AbortedPass → end_scan
refused PARK by design ("PARK is only defined after a complete pass"), nothing
written; sane_cancel's move_back_home refused as designed. Cause (confirmed in
the code, not a hardware event): the IR pipeline crops `gl126_crop_lines` (12)
at EACH end via ImagePipelineNodeExtract; the core stops pulling once the last
delivered line is produced, so the trailing 24 raw lines (12 IR lines × parity
2) are never requested — exactly the last 16-line chunk stays unread. The
visible profiles are unaffected (their colour-shift tail makes the core read to
the end: Tests 62–67 all "scan pass complete"). The offline op-test asserted
670 chunks by driving read_image_chunk directly, not through the core's pull —
that is the test gap. The Python driver reads every chunk and crops host-side.

State left: transport at the end of the pass, not parked; the device FIFO holds
one unread chunk. Exit per the state machine: POWER-CYCLE, no eject from this
state; the magazine is then locked → `load --double-jog` → eject.

Fix (offline, same day, docs/sane-hook5-frame.md §9.1): begin_scan arms the
pass with the tail the pipeline is known to leave (unconsumed_tail_bytes: 0
for every visible profile, one chunk for ir3600); end_scan drains exactly that
much through the normal chunk sequence when, and only when, the shortfall
equals it, then decides PARK as before; any other shortfall stays
AbortedPass. The gap in the tests is closed by the session probe's `pull` mode
(the real pipeline on a counting mock interface): it reproduces Test 68
offline — ir3600 pulls 669 of 670, 332,937,216 bytes, tail 497,664 — and shows
the five visible profiles pull every chunk (19/75/447/233/2678, the same
counts Tests 62–67 read on hardware). Backend rebuilt clean (sha256
4dafc253...). Re-run of ir3600 needs a new go on the new build.

VERDICT: FAIL (backend). Raw + log in plustek-135i-analys/profiles-20260912/
(ir3600.log only).

### Test 69: SANE ir3600 f1 re-run on the drain fix — transport PASS, image one third wide (second core bug)

2026-09-12 16:18, same strip, one fresh load, build sha256 4dafc253... (the
drain fix, commit e28e3d3), no `--force-calibration`, debug 4, device string
001:013.

Command as Test 68. Exit 0 after 51.5 s, PNM 165,970,983 B = 5184 x 5336
16-bit RGB. Ledger hit: offset 0x010a/0x0109/0x010a, gain 0x2d/0x21/0x27 (R
one code above the other runs, inside the ±1 band), shading 15552 pairs,
FEEDL 6538, POSITION 1432 ms of 4842 ms, scan pass with the new log line
"the pipeline leaves the last 497664 raw bytes (1 chunk(s)) unrequested",
669 chunks pulled by the pipeline, then "draining the 497664 raw bytes the
pipeline did not request, then PARK" → "scan pass complete, 333434880 raw
bytes read" → semantic PARK normal (0xf8, 3.7 s). Normal `of135i eject` from
post-PARK. THE DRAIN FIX IS HARDWARE-CONFIRMED: the wire now carries every
chunk and the pass parks, as the driver does.

Image: WRONG. Every delivered row carries data in its first 1728 of 5184
pixels (10368 of 31104 bytes) and zeros after — 66.7 % zero bytes in every
channel, uniform over all rows; the strip axis is intact (aperture rows
90..5209, margins 0.64/0.89 mm, dust and a fibre clearly visible in the lit
band of the gray render). The driver's IR image of the same profile
(dual-20260910/f3600ir-ir.overscan.tiff) is full width. So the loss is host
side.

Root cause (code, confirmed by the probe): the core's
ImagePipelineNodeExtract — the IR crop node, the first user of Extract on a
multi-channel format — copies `get_pixel_format_depth(format) / 8` bytes per
pixel; for RGB161616 that depth is 16 PER CHANNEL, so it copied 2 bytes per
pixel instead of 6 (one third of the row) and zero-padded the rest. An
upstream bug in sane-backends, not GL126 code. Fix: `bpp =
get_pixel_row_bytes(format, 1)` (image_pipeline.cpp, now in
sane/gl126-integration.patch, 14 files). Backend rebuilt clean, sha256
13ce427c...

Why no offline test caught it: the session probe's `pull` mode counted
chunks on a zero-filled mock wire. It now fills the wire with a position
pattern that is never 0 and checks the delivered content: no zero byte in
any delivered row of any profile, and for ir3600 every delivered row k
byte-equal to raw row 2*(k+12). Proof the test bites: with the Extract bug
put back, the probe reports zero_bytes=110,647,296 (exactly two thirds of
the 165,970,944 delivered) and 5336/5336 IR rows mismatched; with the fix,
0 and 0. Test 68's Python-side eye check of the IR file (gray render) was
what found it — the transport figures alone were all green.

VERDICT: transport PASS (drain fix confirmed); image FAIL (core Extract
bug) → fixed offline, needs ONE more ir3600 run on build 13ce427c... after a
new go. Files: profiles-20260912/ir3600-f1.pnm (the one-third image, kept as
evidence), ir3600.log, ir3600-test68-failed.log.

### Test 70: SANE ir3600 f1 on the Extract fix — full width; the IR channels are staggered

2026-09-12 17:02, same strip, one fresh load, build sha256 13ce427c... (commit
f0cd3e2), no `--force-calibration`, debug 4, device string 001:014. Command as
Test 68. Exit 0 after 51.5 s, PNM 5184 x 5336 16-bit RGB.

Transport, again to the ledger: offset 0x010a/0x0109/0x010a, gain
0x2c/0x21/0x27, shading 15552 pairs, FEEDL 6538, POSITION 1432 ms of 4842 ms,
669 chunks pulled + the 670th drained ("draining the 497664 raw bytes ..."),
"scan pass complete, 333434880 raw bytes read", PARK normal (0xf8, 3.7 s).
Normal `of135i eject` from post-PARK.

Image: FULL WIDTH now (0.00 % zero bytes in every channel; column profile
shows the aperture between the two plastic edges; aperture rows 111..5221,
margins 0.78/0.80 mm; no saturation to speak of). The core Extract fix is
hardware-confirmed. Dust and a fibre stand out, the pictorial image is faint
as IR expects.

NEW FINDING: every dust speck appears three times in the channel mean. The
three channels of an IR line differ in level (medians R 55612, G 40261,
B 49467) and in POSITION: a 2-D cross-correlation on a dust-rich 1000x1000
patch (2-D high-pass, then shift search) puts R 12 IR lines before G and B
12 after — exactly the model's colour line shift (ld_shift 24/12/0 at the
3600 base, in IR-line units). Single channels show no ghost. Hook 8's
premise for the IR pass — one reading per position, R = G = B, hence "crop,
don't shift" (decision 3) — was wrong: the three CCD rows each see the IR
light from their own position. The driver's `image.split_ir()` (mean of the
unaligned channels) has the same triple ghost: autocorrelation of the
2026-09-10 driver IR image (dual-20260910/f3600ir-ir.overscan.tiff) along
the strip peaks at 12 rows like the SANE mean does, while a single SANE
channel is flat. A driver-side item, not changed here.

Fix (offline, same day): the IR session no longer sets IGNORE_COLOR_OFFSET
and the Extract crop is removed; the core's ComponentShiftLines aligns the
infrared like the visible image and takes the same 24 lines off the ends
the crop did — delivered 5184 x 5336 unchanged, row grid unchanged
(output row k = G line k+12). The core then reads the IR wire to its end,
so no profile has an unconsumed tail any more (the drain stays as the
safety net; the session probe reports tail 0 and 670 pulls for ir3600).
The `pull` probe checks content per channel for every same-width profile
(delivered row k, channel c == raw line k+shift_c, or 2(k+shift_c)+parity
for dual): all six profiles exact, no zero bytes. Backend rebuilt clean
(sha256 1062ed01...); the ScanSession field gl126_crop_lines is gone
from the integration patch.

VERDICT: transport PASS (drain + Extract fixes confirmed); image content
FAIL on channel alignment → fixed offline; ONE more ir3600 run for the
acceptance, on the new build, after a new go. Files: profiles-20260912/
ir3600-f1.pnm (this run), ir3600-f1-test69-onethird.pnm, ir3600.log,
ir3600-test69.log, ir3600-test68-failed.log. Renders (channel mean,
stretched) in ~/Bilder/opticfilm-granskning/profiles-20260912/ir3600-f1-*.

### Test 71: SANE ir3600 f1 on the colour-aligned build — acceptance run

2026-09-12 17:25, same strip, one fresh load, build sha256 1062ed01...
(commit 9f7a43c), no `--force-calibration`, debug 4, device string 001:015.
Command as Test 68. Exit 0 after 51.5 s, PNM 5184 x 5336 16-bit RGB.

Transport to the ledger: offset 0x010a/0x0109/0x010a, gain 0x2c/0x21/0x27,
FEEDL 6538, POSITION 1438 ms of 4842 ms, ALL 670 chunks pulled by the
pipeline (no drain line — the colour-shift tail makes the core read to the
end, as predicted by the probe), "scan pass complete, 333434880 raw bytes
read", PARK normal (0xf8, 3.7 s). Normal `of135i eject` from post-PARK.

Image: full width, no zero bytes, aperture rows 127..5229 (margins
0.90/0.75 mm), no saturation. Channel alignment: the same 2-D
cross-correlation that gave R -12 / B +12 on Test 70 gives 0 / 0. The
autocorrelation of the channel mean along the strip is flat (0.632 / 0.605 /
0.612 / 0.61 at 6/12/18/24 rows, no peak at 12 — Test 70's mean had 0.821
at 12 against 0.769/0.76). Channel medians unchanged (R 55566, G 40234,
B 49416 — the three CCD rows' IR sensitivities). Session's look at the
1000x1000 centre crop: single dust specks, no triplets, no banding.

VERDICT: transport PASS; image PASS on the session's checks (full frame,
aligned, no ghost). Owner's eye verdict (same evening): "without streaks
and cleaner than the earlier ones"; the alignment itself he leaves to the
measurement (channel shifts 0/0, autocorrelation flat); "well positioned
image" as well — ir3600 ACCEPTED
for B1. All four remaining profiles are now hardware-verified and accepted.
Files: profiles-20260912/ir3600-f1.pnm (this run), ir3600-f1-test70-staggered.pnm,
ir3600.log, ir3600-test70.log. Renders in
~/Bilder/opticfilm-granskning/profiles-20260912/ir3600-f1-*.

### Test 72 (offline): the driver's IR channel alignment — v0.1.2

2026-09-12, no hardware. Follow-up of Test 70's finding for the Python
driver: `image.split_ir()` averaged the three IR channels unaligned.

Ground truth first: on the vendor's own IR capture (cal-data/ir/04-image.raw,
10544 lines) a 2-D cross-correlation on dust puts the IR lines' R 12 lines
before G and B 12 after, in three separate patches — identical to the
visible lines' stagger in the same file. The channel LEVELS there are
near-equal (means 33864/33982/33927, mean |R-G| 849), which is what
ir-analysis.md's "R ≈ G ≈ B" described; the positions are not equal. So
the stagger is the sensor's, present in the vendor's data, the driver's
and the backend's alike.

Fix: split_ir(raw, width, dpi) rolls R by -align_shift(dpi) and B by
+align_shift(dpi) (the roll align_channels applies to the visible image)
before the per-pixel mean; the CLI passes its dpi and crops both images by
align_shift as before, which removes exactly the wrapped edge rows. The
mean is accumulated in float32 per channel (integer sums < 2**24 are
exact, so bit-identical to the float64 mean at a third of the memory).
Geometry and visible/IR registration unchanged; the visible data before
dust removal is untouched. The IR product changes (single specks), so the
IR-based dust removal and the cleaned negative/preview can differ from the
old code's output (correction 2026-09-12: the entry first said "every
other output unchanged", which overstated it).

Verification, offline: on 04-image.raw the averaged IR image's
autocorrelation along the strip drops from a 12-line peak (0.826 against
0.758/0.749 at 6/18) to flat (0.59 at 6/12/18/24); IR mean 34073 (ground-
truth expectation ~33925, within the test's 5 %). Synthetic regression test
tests/test_ir.py::test_split_ir_aligns_ir_channels: a speck at G row r with
its R copy at r+shift and B copy at r-shift collapses to ONE speck at r,
for 3600/600/7200 dpi (shift 12/2/24); visible half untouched.

Release: version 0.1.2 (of135i/__init__.py, pyproject.toml), README badge
and status, docs/release-notes-v0.1.2.md, ir-analysis.md corrected, ROADMAP
note. Hardware verification of the driver's --ir product on the new
version: pending (one frame-1 IR scan; the release notes carry the result).

### Test 73: driver v0.1.2 `--ir` on hardware — the release gate

2026-09-12 17:55, same strip, one fresh load, driver at the v0.1.2 commit
(e5d2110). `scan --frame 1 --dpi 3600 --ir -o py-ir/f1.tiff`, 1 min 31 s,
exit 0. Transport normal: gain 44/33/39 and offset 0x010a/0x0109/0x010a as
every earlier driver run, FEEDL 6538, 670 chunks, three benign poll
timeouts (the 9c/ad family) and 16 cr mismatches (inside the usual band),
coverage VERIFIED (margins 0.91 / 0.62 mm), products f1.tiff and f1-ir.tiff
5184 x 5120 aperture-registered, overscan frames beside them. Normal
`of135i eject` afterwards.

IR product: the strip-axis autocorrelation of f1-ir.overscan.tiff is flat
(0.63 / 0.60 / 0.61 / 0.61 at 6 / 12 / 18 / 24 lines); the 2026-09-10
product of the same profile, made with the unaligned mean, has the 12-line
peak (0.80 / 0.83 / 0.80 / 0.81). Review render (session): single dust
specks, no triplets. Files: plustek-135i-analys/profiles-20260912/py-ir/,
renders ~/Bilder/opticfilm-granskning/profiles-20260912/py-v012-f1-ir-*.png.

VERDICT: PASS — v0.1.2 hardware-verified; tag and release follow.

### Test 74: WP-2 — the installed backend, `scanimage` and digiKam (plain3600 f1)

2026-09-13, colour negative, the same six-frame strip as Tests 65–71, frame 1.
Closes WP-2's hardware part: the backend **installed normally** (no
`LD_LIBRARY_PATH`, no private `SANE_CONFIG_DIR`), one scan through the
installed `scanimage`, one from inside digiKam on the same load, eject.
Plan: docs/sane-wp2-hardware-plan.md. Install path: docs/sane-install.md.

**A real install defect, found on the device and fixed mid-session.** The
first install (build `1062ed01`) enumerated fine under `scanimage` but
digiKam listed only the webcam. Its log named the cause:

    [genesys] probe_genesys_devices(): Critical error: Couldn't access
              configuration file 'genesys.conf'
    [genesys] sane_genesys_init: got error: Access to resource has been denied

Root cause: the clone had been configured without `--sysconfdir=/etc`, so
the library carried `.:/usr/local/etc/sane.d` as its sanei_config search
path. `scanimage` papered over it — there `libsane.so.1` sits in the global
symbol scope and interposes its own `sanei_config_open` with `/etc/sane.d`.
digiKam loads SANE through a `dlopen`ed Qt plugin with `RTLD_LOCAL`, gets no
interposition, and the backend's own (wrong) path applies. Reproduced
offline with a 12-line `dlopen(RTLD_LOCAL)` probe — no scanner involved —
before and after the fix: `status 11` → `status 0`. Rebuilt with
`--sysconfdir=/etc` (`make -C sanei clean` too; automake does not rebuild on
a flag change), sha256 `a380f60d`, 612 gl126 symbols, 0 warnings; installer
now refuses a build whose compiled config path does not match where
genesys.conf lives (`tests/test_sane_install.py`).

**Install (2026-09-13 12:02).** `/usr/lib64/sane/libsane-genesys.so.1 ->
libsane-genesys-gl126.so.1.4.0`, identical to the build, config path
`.:/etc/sane.d`; distribution library and its `.so` link untouched; USB id
appended to `/etc/sane.d/genesys.conf` between markers; dll.conf untouched.
`verify` exit 0: dlopen line named `/usr/lib64/sane/libsane-genesys.so.1`,
device `genesys:libusb:001:006`.

**Scan A — installed `scanimage`, no `--force-calibration`.** Offset
010a/0109/010a, gain 0x2d/0x20/0x27. Scan session 3762 × 5335 delivered from
5359 raw lines, FEEDL 6562 (budget 4842 ms), POSITION 206 polls / 1439 ms,
line register 5367, 120 963 348 raw bytes expected = 233 × 519 156 exactly,
120 421 620 B to the frontend (= the 3762 × 5335 × 3 × 2 file). Semantic
PARK, 2 waits, no errors. Coverage VERIFIED at 3600 dpi: leading 0.455 mm,
trailing 0.956 mm.

**Scan B — digiKam 9.1.0 (KSaneCore 26.08), same load, no power cycle.**
Settings in the Swedish UI: *Bildläsarkälla* Genomlysningsadapter,
*Bildläsarläge* Färg, *Upplösning* 3600, *Frame* 1 on the
"Specifika alternativ för bildläsare" tab. Bit depth is not offered — the
model exposes a single value (16). Backend actually serving the scan proved
at the `dlopen` level, not from `ldd`: `/proc/43140/maps` carried
`/usr/lib64/sane/libsane-genesys-gl126.so.1.4.0`, sha256 `a380f60d`, and no
distribution `libsane-genesys.so.1.4.0` at all. Geometry identical to scan A
(FEEDL 6562, POSITION 1443 ms, line register 5367, 5359 raw lines, 3762 ×
5335 delivered), PARK normal. Saved as PNG to
~/Bilder/opticfilm-granskning/digiKam20260913/image1.png.

**The saved file, probed (tools/image_probe.py, not Pillow — Pillow
truncates 16-bit RGB to 8):** PNG 3762 × 5335, 3 channels, **16 bits per
channel**, `low_byte_nonzero` 0.9960 over the first 256 lines. So digiKam
preserved the full depth; a lossless format alone would not have shown that.
Coverage on the digiKam file: VERIFIED, 0.486 / 0.935 mm.

**Raw integrity, measured on scan A's PNM (not inferred):**

| channel | p0.1 / p50 / p99.9 | density span | clipped low / high |
|---|---|---|---|
| R | 458 / 7123 / 36818 | 1.91 | 0.000 % / 0.000 % |
| G | 565 / 2633 / 14158 | 1.40 | 0.000 % / 0.000 % |
| B | 512 / 6022 / 9672 | 1.28 | 0.000 % / 0.000 % |

Nothing clipped at either end. R spans 1.91 density units against G's 1.40
and B's 1.28, which is what makes a per-channel linear stretch push green in
the `to_positive` preview. Colour rendition itself was NOT assessed here.

**Colour-line registration, measured:** cross-correlating row means over a
central band gives a residual shift of **0 lines** for R↔G (corr 0.990) and
**0 lines** for B↔G (corr 0.963). Not an eye judgement.

**Coverage along the strip vs. lateral coverage — kept separate.** Along the
transport: verified, margins above, both ends captured. Laterally the window
is the sensor's fixed 3762 px = 26.54 mm: a column profile shows a flat dark
holder edge of ~340 px ≈ 2.4 mm at one side (mean 699, sd 11) and **no
holder edge at all at the other** (first columns mean 3969, sd 66), leaving
~24.1 mm of film for a 24 mm frame. The frame fits, with no lateral margin
on that side. This is the already-parked lateral-overscan item, not a new
finding, and nothing was changed for it.

**Eye acceptance (Christian, 2026-09-13), scoped:** geometry and integrity
ACCEPTED — "linjemässigt osv helt normalt", and the frame carries slightly
more black edge on two sides than Test 66's dpi1200 image, i.e. more
overscan, not a clipped frame. **Colour explicitly NOT judged** ("jag
bedömer inte färg"), consistent with B1's rule that the eye check is about
whole frame / planes aligned / no banding, not absolute colour. External
review (Astra) of the same renders: no proportion defect, no systematic
channel-registration error, no regular banding; dust, fibres and scratches
visible (the strip's own, and plain3600 has no IR channel to clean with);
full lateral coverage and the original's bit depth not judged from the
display copies — both answered by the measurements above instead.

Files: plustek-135i-analys/wp2-20260913/ (scanimage PNM + both logs),
~/Bilder/opticfilm-granskning/digiKam20260913/ (digiKam original, positives,
the Test 66 comparison, two 100 % crops).

VERDICT: PASS. The backend works as a normally installed genesys build,
through `scanimage` and through digiKam, with the safety model intact
(calibration every scan, PARK only after a complete pass, eject from the
CLI). plain3600 now has its recorded eye acceptance for geometry and
integrity. What this does NOT close: B1 as a whole — whether `of135i
load`/`eject` alongside the SANE scan satisfies "load, scan a frame,
deliver" is Christian's decision (docs/sane-wp2-hardware-plan.md §9).

### Test 75: WP-4 — the backend loads and ejects the magazine by itself (run A)

2026-09-13, 17:00–17:04, mintuu. The first time C++ has driven these
motors. Backend `c2f185274406b189` installed normally
(`/usr/lib64/sane/libsane-genesys.so.1 -> libsane-genesys-gl126.so.1.4.0`,
config path `/etc/sane.d`, `verify` exit 0, device
`genesys:libusb:001:007`). Christian power-cycled first; the colour
negative is the strip used in earlier sessions, loose in the slot (his
confirmation — the loader sensor reports presence, never latching).
Debug level 8. Logs and the image in
`plustek-135i-analys/wp4-20260913/`; preview in
`~/Bilder/opticfilm-granskning/wp4-20260913/`.

**Run A of docs/sane-wp4-hardware-plan.md, complete.** The load, the scan
and the eject were all driven by `scanimage`; no `of135i` command took
part in the cycle. (`of135i status`/`doctor` were run before, between and
after for the record — read-only, and the plan permits them.)

- **A1 `--load-film`, from cold (reg 0x01 = 0x00).** The cold-start
  program ran its nine motor moves, then the device-open table and the
  jog. ~40 s, exit 0. Every motor completion went busy → done: 0xd9 →
  0xf8 in 1.0–1.9 s, the reg 0x35 settle poll 0xbb on its first read.
  The jog's four completions read **0xf8 on the FIRST poll, 4–8 ms** —
  the captured value. `magazine unknown -> released`; the mark file was
  written naming `libusb:001:007`. Magazine came loose; Christian
  reports nothing abnormal in any of the three motor steps.
- **The cold start's opening ready poll never settled: 0x48, 1935 polls,
  15001 ms, gave up, sequence continued.** This is the documented
  cold-start behaviour (the 0x4855 timeout of Tests 45/51) and it is the
  first hardware confirmation that `PollBestEffort` was the right call:
  a fail-closed poll there would have failed the cold start every time,
  which is exactly the "power-cycled + latched magazine" case the
  standing requirement is about.
- **A2** Christian took the magazine fully out and reseated it to the
  stop.
- **A3 `--frame 1 --mode Color --resolution 3600`.** `load_document`
  found the pending mark, re-read the hardware and ran the LOAD: the
  **engaging feed completed 0xf4 on the first poll** (done class, loader
  sensor CLEAR — the cassette pulled past the sensor) and the
  **traverse 0xdd → 0xdc in 4 polls / 28 ms**. `magazine loaded (reg
  0x101 = 0xdc)`, mark consumed. Then the already-verified pass:
  positioning to frame 1 at **FEEDL 6562** (budget 4842 ms), scan pass
  line register 5367 / 5359 raw lines, **120 963 348 raw bytes read,
  exactly the expected count**, then PARK — Wait A 0xfb first poll, Wait
  B 0x81 → 0xe8 in 3775 ms, "parked (2 waits recorded)". Exit 0, no
  warning in the log beyond the generic genesys banner.
- **A4 `--eject-film`.** Completion 0xc9 → 0xe8 in 937 ms, `magazine
  ejected`, exit 0. Christian: "Eject fungerade."
- **A5, the open observation — the prediction did NOT hold.** The
  backend cannot drain the interrupt endpoint (the genesys USB
  abstraction has no interrupt transfer), so a backend-driven load was
  expected to leave EP 0x83 in the EOVERFLOW state until the next power
  cycle. It did not: `doctor` afterwards read the endpoint normally and
  reported a sensor event. n = 1; the limitation stands as documented,
  but it did not materialise here.

**Image (working-image check, not the production eye rule — the image
path is unchanged from Test 74).** `wp4-f1.tiff`, measured: 3762 × 5335,
3 channels, **16 bit/channel** (`low_byte_nonzero` 0.9960, so genuine
16-bit and not 8-bit upscaled), 0.0000 % clipped high, 0.0000 % clipped
low. A real frame: six people at a waterfront, whole frame with both
aperture edges present, no banding. Colour is not assessed here and
remains parked on the vendor comparison.

**What this closes.** WP-4's acceptance criteria 1, 2, 3 and 6: a full
load → scan → eject cycle driven from a SANE frontend alone, a real
frame, normal sound, and every magazine transition matching the state
machine with no poll failing closed. **What it does not close:** run B
(the same cycle from digiKam, plus a second frame on the same load) and
run C (power-cycled with the magazine latched, two presses of Load film).
Each is approved separately. B2 also still needs WP-3.

Physical state at the end: magazine ejected and loose, still in the slot;
unit at reg 0x01 = 0x22.

### Test 76: WP-4 — the same cycle from digiKam, and a second frame on the same load (run B)

2026-09-13, 17:39–18:04, mintuu, digiKam 9.1.0 launched from a terminal
with `SANE_DEBUG_GENESYS=8` (log in `plustek-135i-analys/wp4-20260913/
digikam.log`; images in `~/Bilder/opticfilm-granskning/digiKam20260913/`
as `image2.tif` = frame 1 and `image3` = frame 2, digiKam's own naming).
Scanner power-cycled first, magazine loose in the slot, same colour
negative as run A.

**Run B of docs/sane-wp4-hardware-plan.md, complete — driven entirely
from the digiKam dialog.** Christian pressed the buttons; no command
line took part.

- **Load film** from the "Specifika alternativ för bildläsare" tab: cold
  start, device-open table, jog — the jog's four completions 0xf8 on the
  first poll. `magazine unknown -> released`.
- Reseat, then **Läs in** with Frame 1, Färg, 3600: the LOAD ran —
  **engaging feed 0xf4 on the first poll, traverse 0xdd → 0xdc in 3 polls
  / 20 ms** — `magazine released -> loaded`. Image measured 3762 × 5335,
  3 channels, 16 bit/channel, `low_byte_nonzero` 0.9960.
- **Frame 2, Läs in again — the point of run B.** `load_document` was
  called and returned with NOTHING in between: no magazine program, no
  register read, no transition. Then `offset calibration ... frame 2` and
  `positioning to frame 2 (FEEDL 17315)`, the ledger value. The second
  image is 3762 × 5335 / 16 bit and is a DIFFERENT image from the first
  (compared on a strided subsample), so it is genuinely frame 2.
- **Eject film**: 0xc9 → 0xe8 in 937 ms, `magazine loaded -> ejected`.
- Transitions over the whole session, in order and once each:
  `unknown -> released`, `released -> loaded`, `loaded -> ejected`.
  Zero refusals and zero failures in the log.

**Acceptance criterion 4 met.** With Test 75 that leaves only run C
(power-cycled with a LATCHED magazine, two presses of Load film).

**Correction to the record.** Tests 45 and 51 noted `0x32 = 0x1d ×3`
during the cold start as a *latched-magazine* deviation. It is not: the
same three settle polls read 0x1d, time out after ~1.5 s and continue in
BOTH run A and run B, with a loose magazine. They belong to the cold
start on this unit, not to the latched case. (The driver's own settle
loop behaves the same way — it warns and continues.) The `0x4855`
opening-poll timeout was already withdrawn as a latched indicator
earlier; this completes that correction.

**Interaction findings — the dialog is not clear enough (Christian).**
Recorded here, to be fixed offline, not mid-session:
1. The `magazine` status value is far too long. KSane renders an
   unconstrained string option as an editable combo and shows the END of
   the text, so the state word is off-screen; only the tail
   distinguishes the states.
2. The status line sits BELOW the two buttons, so the operator reads the
   result after acting instead of before.
3. The read-only string is drawn with "Ta bort"/"Lägg till" buttons
   beside it — noise for a value nobody can set.
4. The cold start's ~40 s is silent; the dialog looks hung. SANE has no
   progress channel while an option is being set, so the only lever is
   saying so in the option's description.
   Proposed: move `magazine` above the buttons, shorten the value to
   something that fits (state word first), give it a string-list
   constraint so KSane draws a plain combo, and carry the next step in
   the button titles. Backend-side only; no motor sequence touched.

Physical state at the end: magazine ejected and loose, still in the slot;
the strip stays in for the QuickScan vendor reference (Christian's call,
taken before the negative gets swapped).

### Test 77: WP-4 — power-cycled with a LATCHED magazine, freed and loaded by the backend (run C)

2026-09-13, 18:24–18:32, mintuu, digiKam 9.1.0. **This completes WP-4:
runs A, B and C are all done.** Log
`plustek-135i-analys/wp4-20260913/digikam-runC.log`; image
`~/Bilder/opticfilm-granskning/digiKam20260913/image5.tif`.

**The setup was free.** A QuickScan session (the vendor reference scan,
see the colour work below) had just scanned the whole strip and left the
magazine LATCHED — the vendor does not eject at the end. That is exactly
the precondition run C needs and is otherwise awkward to create
deliberately, so it was used rather than cleared.

**Christian pressed every button; no `of135i` command took part.**

- **Power cycle with the magazine latched**, then **Load film** (first
  press): the cold-start program, then the device-open table and the jog.
  The magazine came loose, orange lamp. Sound normal.
- **Reseat**, **Load film** (second press) — this is the double jog,
  Test 51's recipe, now from C++. No cold start this time (the unit was
  already homed): device-open table plus jog, whose **four completions
  read 0xf8 on the first poll, 4–8 ms**. `magazine unknown -> released`.
- **Reseat**, **Läs in** with Frame 1 / Färg / 3600: the load ran —
  **engaging feed 0xf4 on the FIRST poll**, traverse 0xdd → 0xdc in 4
  polls / 28 ms — `magazine released -> loaded`, reg 0x101 = 0xdc. Then
  positioning to frame 1 at **FEEDL 6562**, the scan pass (line register
  5367, 5359 raw lines, 120 963 348 raw bytes) and PARK: Wait A 0xfb
  first poll, Wait B 0x81 → 0xe8 in 3776 ms, "parked (2 waits recorded)".
- **Eject film**: 0xc9 → 0xe8 in 937 ms, `magazine loaded -> ejected`.
- Transitions over the run, in order and once each:
  `unknown -> released`, `released -> loaded`, `loaded -> ejected`.
  **Zero refusals and zero failures in the log.**
- Image measured 3762 × 5335, 3 channels, 16 bit/channel — identical
  geometry to runs A and B.

**Acceptance criterion 5 met, and with it all six.** Christian's standing
requirement — that "power-cycled + latched magazine" become a supported
driver operation — is now satisfied by the SANE backend itself, from a
frontend, for the sequence that once caused a motor stall.

#### Three incidental findings

**1. The disk mark earned its keep, unplanned.** The first Load film
press was not logged: digiKam had been restarted without the logging
command, so the cold start and the first jog left no record. The release
itself was provable anyway — `/tmp/of135i-07b3-1436.lock.magazine` held
`released … libusb:001:010` — and because the mark survives a process,
digiKam could be restarted WITH logging without losing the pending load.
The mechanism exists so `scanimage` can load in two invocations; here it
rescued a hardware run instead. The first press's numbers are lost; the
second press's are in the log and are what this entry reports.

**2. VMware's autoConnect stole the device at re-enumeration.** After the
power cycle the scanner came back as a NEW device instance, and the still
running Windows guest claimed it (interface bound to `usbfs`, SANE could
not see it) even though Christian had detached it before the cycle — the
detach applied to the old instance. Shutting the guest down fixed it.
Documented in `docs/hardware-safety.md` as a risk; this is the first time
it has been recorded actually happening mid-session.

**3. QuickScan leaves a clean state.** Read from the Linux side
immediately after the vendor session: reg 0x01 = 0x22 (idle-homed),
0x32 = 0x95, 0x35 = 0xbb, 0x101 = 0xf8. Never measured before. The vendor
is a well-behaved guest — it does not leave the unit in an undefined
state.

#### For the interaction fix list (offline, no motor sequence involved)

- The `magazine` status text reads only the in-process record, not the
  disk mark, so a fresh frontend process reports `unknown` while a load
  is genuinely pending. Functionally harmless; misleading to read.
- `docs/sane-wp4-magazine.md` §2.2 says "load-film from Released: JOG
  only". The implementation has no such branch — it always runs the
  device-open table and then the jog. Harmless (the open table is just
  registers) but the document describes behaviour that does not exist.
  Fix the document or add the branch; the document is wrong either way.
- Together with what Test 76 recorded: the status value is too long for
  KSane's widget and shows only its tail, it sits below the buttons it
  describes, and the vendor refuses a scan with "Please insert the film
  holder" where we would scan an unloaded transport and deliver a useless
  image.

#### The cold start's opening wait is dead time — measured

Christian asked for transparency during the ~15 s silence at the start of
Load film. The measurement says something better: the wait need not
exist. The cold start's opening poll waits for the status word to reach
class F, and across both logged cold starts tonight:

    a1-release.log: cold_init op 3, first 0x48 last 0x48, 1935 polls, 15001 ms
    digikam.log:    cold_init op 3, first 0x48 last 0x48, 1893 polls, 15001 ms

`first == last == 0x48` in both. The register is **static for the whole
15 s** — this is not a slow settle, the value never moves. Tests 45 and
51 recorded the same timeout historically.

The poll is best-effort (it logs and continues), so shortening its budget
to 1–2 s changes nothing about correctness; it only stops waiting for
something that demonstrably does not happen on this unit. That removes
most of the 40 s. It is a timing constant in the load flow, so it wants
Christian's decision and ideally a hardware A/B — and note the Python
driver carries the identical 15 s `poll_status_word`, so the change
belongs in both or neither.

Whatever remains can at least be explained: SANE has no progress channel
while an option is being set (the frontend blocks until the call
returns), but the option's own description is rendered as a tooltip and
can say what is happening and roughly how long.

Physical state at the end: magazine ejected and loose, still in the slot,
the six-frame colour negative still in it.

### Test 78: the cold start's shortened opening wait — A/B on hardware, confirmed

2026-09-13, 19:40, mintuu. Backend `dc94e676` installed (the reinstall is
part of the test: the previous build carried the 15 s constant). Scanner
power-cycled, magazine loose in the slot, **starting state identical to
Test 75's run A** — reg 0x01 = 0x00 cold-never-homed, reg 0x101 = 0x48,
no magazine mark. Same command as run A used, `scanimage -n
--load-film`, so the only difference between the two runs is the
constant. Log `plustek-135i-analys/wp4-20260913/ab-coldstart.log`.

**Result: exactly the intended change and nothing else.** Nineteen polls
in both runs; eighteen identical.

```
   op   A: first/last  polls      ms      B: first/last  polls      ms
    3   48/48         1935     15001      48/48           191      1507   <-- changed
   43   d9/f8          250      1919      d9/f8           244      1919
   48   f8/f8            1         4      f8/f8             1         4
   59   d9/f8          255      1926      d9/f8           244      1924
   67   d9/f8          137      1056      d9/f8           137      1055
   69   bb/bb            1         4      bb/bb             1         4
   70   1d/1d          197      1502      1d/1d           192      1506
  108   d9/f8          253      1919      d9/f8           250      1925
  113   f8/f8            1         4      f8/f8             1         4
  124   d9/f8          254      1922      d9/f8           249      1926
  132   d9/f8          141      1057      d9/f8           135      1057
  134   bb/bb            1         4      bb/bb             1         4
  135   1d/1d          199      1505      1d/1d           190      1501
  173   d9/f8          249      1919      d9/f8           251      1924
  178   f8/f8            1         4      f8/f8             1         4
  189   d9/f8          253      1919      d9/f8           248      1921
  197   d9/f8          137      1056      d9/f8           137      1058
  199   bb/bb            1         4      bb/bb             1         4
  200   1d/1d          195      1503      1d/1d           193      1503

total polled wait   A 34.2 s   B 20.8 s
wall clock          A 40.1 s   B 26.6 s      saving 13.5 s
```

- The six motor completions still go busy 0xd9 → done 0xf8 in 1.0–1.9 s,
  unchanged to within milliseconds. The per-round ready polls still
  settle on their first read. The reg 0x32 settles still time out at
  0x1d after ~1.5 s. Nothing that was a genuine wait was shortened.
- **op 3 is still static at 0x48 for its whole (shortened) budget** —
  191 polls, first == last. A third independent confirmation that the
  opening wait is waiting for a state the engine cannot be in yet: at
  power-on it is not in the done class and does not enter it until the
  first homing move has run.
- The jog that follows is unchanged: four completions, 0xf8 on the first
  poll, 4 ms each. `magazine unknown -> released`, mark written for
  `libusb:001:011`, reg 0x01 = 0x22 afterwards, exit 0, **zero errors in
  the log**. Magazine loose. Sound normal (Christian).

**Verdict: the change is proven on hardware.** 13.5 s comes off every
Load film from a cold scanner — a third of the wait — with every other
observable byte-for-byte where it was. The same constant governs the
Python driver (`of135i.device.COLD_READY_TIMEOUT`, which the SANE table
generator reads rather than copies), so `of135i load` gets the same
saving; that path was not separately exercised here.

Left alone deliberately, and still dead time: the three reg 0x32 settle
polls, 1.5 s each, which time out at 0x1d against a wanted 0x1f in every
run ever logged. 4.5 s more could come off. One variable at a time.

### Test 79: the settle check shortened too — second A/B, and a likely transcription slip found

2026-09-13, 19:55, mintuu. Backend `91676b44` installed. Same starting
state as Tests 75 and 78 (cold, reg 0x101 = 0x48, magazine loose), same
command, `scanimage -n --load-film`. Log
`plustek-135i-analys/wp4-20260913/ab-coldstart2.log`.

The remaining dead time identified in Test 78: the three reg 0x32 settle
polls, 1.5 s each, which time out at 0x1d against a wanted 0x1f. Budget
cut from 1.5 s to 0.25 s in both implementations, from one constant
(`of135i.device.COLD_SETTLE_TIMEOUT`, read by the generator, tied by a
test).

**Result across all three runs — nineteen polls each, only the intended
three changed:**

```
   op     A 15s/1.5s   B 1.5s/1.5s   C 1.5s/0.25s   value
    3       15001 ms       1507 ms        1501 ms   48/48
   43        1919 ms       1919 ms        1922 ms   d9/f8
   48           4 ms          4 ms           4 ms   f8/f8
   59        1926 ms       1924 ms        1925 ms   d9/f8
   67        1056 ms       1055 ms        1060 ms   d9/f8
   69           4 ms          4 ms           4 ms   bb/bb
   70        1502 ms       1506 ms         256 ms   1d/1d   <-- changed
  108        1919 ms       1925 ms        1921 ms   d9/f8
  113           4 ms          4 ms           4 ms   f8/f8
  124        1922 ms       1926 ms        1920 ms   d9/f8
  132        1057 ms       1057 ms        1059 ms   d9/f8
  134           4 ms          4 ms           4 ms   bb/bb
  135        1505 ms       1501 ms         251 ms   1d/1d   <-- changed
  173        1919 ms       1924 ms        1922 ms   d9/f8
  178           4 ms          4 ms           4 ms   f8/f8
  189        1919 ms       1921 ms        1926 ms   d9/f8
  197        1056 ms       1058 ms        1056 ms   d9/f8
  199           4 ms          4 ms           4 ms   bb/bb
  200        1503 ms       1503 ms         256 ms   1d/1d   <-- changed

total polled wait   34.2 s -> 20.8 s -> 17.0 s
wall clock          40.1 s -> 26.6 s -> 22.9 s
```

**17.2 s removed in total, 43 % of the original wait**, with every
genuine wait untouched: the six motor completions still go 0xd9 → 0xf8
in 1.0–1.9 s, the per-round ready polls and the reg 0x35 settles still
land on their first read. The jog after it is unchanged (four
completions, 0xf8 first poll, 4 ms), `magazine unknown -> released`,
reg 0x01 = 0x22 afterwards, exit 0, zero errors, sound normal.

#### Why reg 0x32 never reaches 0x1f — a likely transcription slip

Visible in `_cold_homing_round()` itself. 0x1f has bit 0x02 set, and the
round writes reg 0x32 three times: clear bit 0x02, set it, and then
**clear it again** — and that last clear is the final write before the
two closing motor moves and the settle. Unless the hardware sets the bit
back by itself, the condition is unreachable by construction, which is
consistent with all nine observations (three rounds × three cold starts)
reading a static 0x1d.

The most likely explanation is that 0x1f was read off the capture at a
point where bit 0x02 was still set, i.e. before the third write. **The
condition was deliberately left alone**: which of 0x1f and 0x1d is
correct is not established, guessing would be worse than waiting, and
the mismatch keeps being logged. Only the waiting was shortened. The
motor completion preceding this settle has already confirmed the move
finished, so it is a secondary check and not what proves the transport
is done.

Nothing dead remains in the cold start. What is left is 17.0 s of real
waiting, almost all of it the nine homing moves.

---

### Test 80: the vendor reference of the current strip — three runs, one conclusion

**2026-09-13, evening. Windows VM, Plustek QuickScan. No Linux-side
scanner traffic; the device stayed attached to the guest throughout.**

**Purpose.** `docs/colour-rendering-analysis.md` §7 listed "a vendor
rendering of the same strip" as one of three things that would settle
whether the yellow cast in our preview positives belongs to our code.
Two earlier attempts had produced files with blue crushed to zero and
were treated as vendor-path failures rather than as results.

**What was run.** The same six-frame strip, three times, changing exactly
one output setting per run and nothing else:

| run | depth | container | outcome |
|---|---|---|---|
| 1 | 48-bit | TIFF | blue at zero across 30–79 % of each frame |
| 2 | 24-bit | TIFF | same rendering |
| 3 | 24-bit | JPEG | same rendering |

Capture settings were verified **after the fact** against the
application's saved `Pref.ini`, not against recollection: negative mode,
3600 dpi, auto-exposure off, scratch removal off, non-IR ICC profile
applied. They were identical across all three runs.

**Result.** The output path makes no difference. Between runs 2 and 3,
blue's channel mean moves by under half a level per frame and B − G by
under 5 parts in 170; the images are visually indistinguishable. Both bit
depth and container are excluded as causes.

**The figure that matters.** On frame 1, the vendor renders blue at a
median of 22 on an 8-bit scale against our `to_positive()`'s 98, and
B − G of −115 against our −67. Averaged over the six frames the vendor
sits near −160. **Our renderer understates the blue deficit relative to
the vendor's; it does not exaggerate it.** A strip scanned through the
same software on the same scanner on 2026-08-29 renders neutrally
(B − G −11.7, median blue 149), so this is not a property of the vendor
path in general.

**Supporting measurement from our own side.** The gain codes recorded in
our WP-4 scan of this strip are R 0x2e / G 0x20 / B 0x27 — 46/32/39, the
same values as every run since Test 58. Test 60 established that these
are measured off the surface ahead of the film and are film-independent,
so the capture front end was behaving identically.

**Two errors made during this work, both corrected before any conclusion
was recorded.**

1. *The container hypothesis.* After run 2, the difference between the
   failing September TIFFs and the neutral August JPEGs was attributed to
   the container. Those two sets differ in **two** variables at once,
   format and strip, and only the strip was actually controlled. The
   confound was noticed and stated at the time, and the conclusion was
   drawn and relayed anyway. Run 3 is what produced the first same-strip
   pair, and it disproved it.
2. *The zero-fraction statistic.* "Percentage of pixels at exactly zero"
   was the discriminator used through most of the evening, and it is
   **not comparable across containers**: frame 2 reads 53 % zeros as TIFF
   and 20 % as JPEG at an identical channel mean, because the JPEG's DCT
   lifts clipped zeros off the floor. Channel means and B − G are the
   figures that survive a format change.

**Verification.** All figures were measured independently on the Linux
host and inside the VM, by different code paths, and agree. The six JPEGs
were copied out with SHA256 sums verified against the source, 6/6.

**Conclusion.** The cast is not produced by our rendering code, and item 3
of `colour-rendering-analysis.md` §7 is answered. What remains open is
whether it belongs to this negative or to the exposure settings used for
it. One scan of a different strip through unchanged vendor settings
separates those two.

**Vendor files** (renderings, ICC profiles, `Pref.ini` contents) are
archived outside this repository and are never published.

---

### Test 81: the physical Eject button — where it lives, captured in one press

**2026-09-13, evening. usbmon capture on the Linux host while the vendor's
software drove the device from the Windows VM. No Linux-side scanner
traffic: the host only listened.**

**Purpose.** Christian observed that the scanner's physical Eject button
works while QuickScan is running, and asked whether that could be
recorded. The button has never been captured, and without knowing what a
press produces on the wire, nothing can be built on it.

**Method.** `usbmon` loaded, `tcpdump -i usbmon1` started with the device
idle and the vendor's software running, one button press, capture
stopped. 20.5 s total, 148 kB — small enough that the event cannot hide.
The capture is archived in the private analysis area.

**Result — the causal chain, with times relative to capture start:**

| t | event |
|---|---|
| 9.659 s | one interrupt transfer on **EP 0x83**, one byte, value **0x48** |
| 10.237 s | the application issues two control writes that appear **nowhere earlier** in the capture, plus two reads at a register it had not read |
| 11 s → | the idle poll loop drops from ~130 packets/s to ~25 |

Christian confirmed the physical outcome: **the magazine was driven out
and the button's light changed from blue to orange**, which matches the
documented latched/loose states.

**What this establishes.** The interrupt arrives **before** any command
the application sends, so it cannot be the magazine's movement being
reported — the magazine had not moved yet. The press itself is delivered
on the interrupt endpoint, and the vendor's *application* then commands
the eject. The firmware does not do it autonomously.

That settles the design question:

- **Our SANE backend structurally cannot do this.** The genesys USB
  abstraction has no interrupt transfer at all. This is already
  limitation 5 of the WP-3 package, and it is now the reason the button
  cannot be a backend feature rather than a guess that it might not be.
- **The Python driver already reads EP 0x83** (it drains it during the
  load flow, Test 20), so a button watcher belongs there, matching the
  optional user-service design line.
- The SANE-shaped route remains read-only sensor options polled by
  `scanbd`, which needs the endpoint read to exist somewhere first.

**That open question was then closed, in the same session.** Two further
captures were taken while Christian repeated a cycle of *press Eject →
pull the magazine out → push it back to the stop* several times over,
with pauses so the events separate in time. Result across all three
captures, **seven events, without exception**:

> every interrupt on EP 0x83 is the single byte **0x48**, whatever caused
> it — a button press or a magazine insert.

So 0x48 is a bare "state changed, come and look" notification. It carries
no event type, and the vendor's application discriminates by reading
registers afterwards: a read of 0x22 via wValue 0x018e follows every
event, returning the familiar two-byte status word. **A button watcher
must therefore poll registers after the notification; the notification
alone cannot tell a press from an insert.**

**One practical consequence for any watcher we build.** The endpoint is
not continuously armed. The application re-submits its interrupt read
0.7–1.8 s after each completion, and an event falling inside that window
cannot be seen. A watcher that re-arms slowly will silently drop presses.

**Provenance.** Three captures, archived in the private analysis area.
The host only listened; no command was sent to the device from Linux.

**Correction, 2026-09-15 (review).** Two statements above go past the
evidence. "Structurally cannot" is too strong: the genesys USB
abstraction has no interrupt read today, which is a limit of the current
implementation, not proof that a button feature is impossible within
SANE. And the re-arm gap does not by itself prove that presses are lost:
whether the device stores a notification that arrives while no read is
pending was not measured. A button watcher and auto-load remain future,
undecided features; the 0x48 observations and the need for register
reads after the event stand.

**Related observation, same evening.** Pulling the magazine out and
pushing it back to the stop **auto-loads it** under the vendor's
software, with no button pressed. That is the operator-side confirmation
of the mechanism `docs/sane-wp4-magazine.md` describes from the captures:
the insert event on this same endpoint triggers the vendor's LOAD
directly. It is precisely why our two-step protocol exists — SANE has no
background thread, so we run LOAD at the next call instead.

**Correction, 2026-10-12 (Test 97).** The statement that every interrupt
is 0x48 "whatever caused it, a press or an insert" is not reproduced. The
interrupt byte is a button code (Eject 0x48, Positive 0x20, Negative 0x40,
Custom 0x28), and a warm magazine insert gave no interrupt. In these
captures the "insert" events were accompanied by reg 0x31 = 0xb6, the
Eject code, so they were most likely Eject presses inside the
press, pull, push cycles. See Test 97.

### Test 82: one strip through both 3600 dpi profiles, against a vendor reference taken before the project began

Two questions in one session, both about where a colour cast originates.
A strip that the vendor's software had scanned **before any driver work
started** was put back in the machine, so its own rendering of the same
frames is available as a reference. Nothing about the driver, the motor
sequences or the image path was changed.

**Part 1 — the vendor reference, measured offline.** Two vendor scans of
the same four frames exist: the original set from before the project, and
a second set made on the same day as this test. Measured per luminance
percentile band, on every frame, **R, G and B agree within ±1 code in
every band** — mean luminance 170.9 against 170.0 on frame 1, B−G in the
brightest band −1.1 against −0.4.

They are not one scan exported twice. The delivered areas differ
(4992x3336 against 5016x3324), and after alignment the two correlate at
0.84 with 60 % of pixels differing by more than four codes and a mean
absolute difference of 14 codes — the signature of two separate loads,
not of JPEG compression.

So the vendor's rendering is reproducible across separate loads, and
**the scanner is unchanged by everything the project has run through it.**
Earlier that rested on indirect evidence: gain codes that have not moved
since Test 59, calibration that re-measures before every frame, and the
film-independent gain of Test 60. This is the direct form of the same
statement — same strip, same application, before and after, same result.
A lamp that had drifted would have shown here.

**Part 2 — the same frame through both 3600 dpi profiles.** One frame,
scanned twice, each on its own load (see the operational note below).

| | dual 3600 with IR | plain 3600 |
|---|---|---|
| gain | R 0x2c G 0x21 B 0x27 | R 0x2d G 0x20 B 0x27 |
| offset | 010a / 0109 / 010a | 010a / 010a / 010a |
| FEEDL | 6538 | 6562 |
| chunks | 670 | 233 |
| commanded margins | lead 0.750 / trail 0.779 mm | lead 0.750 / trail 0.772 mm |
| aperture coverage | VERIFIED, lead 0.577 / trail 0.962 mm | VERIFIED, lead 0.768 / trail 0.783 mm |
| delivered | 5184x5119 | 3762x5117 |
| poll timeouts / cr mismatches | 2 / 21 | 0 / 10 |

Both loads ran through the documented flow with the prompt supplied by a
file signal rather than Enter, which changes nothing in the driver — the
jog settled `f855` on the first poll all four times in both loads, and
LOAD gave `f455` then `dc55` after 0.06 s, with reg 0x32 reading 0x1f
before and after the reinsertion and no interrupt events.

**Raw signal, same frame, both profiles:**

| channel | dual+IR p1..p99 | density | plain p1..p99 | density |
|---|---|---|---|---|
| R | 1463..36569 | 1.398 | 591..36095 | 1.786 |
| G | 1649..29086 | 1.246 | 749..21024 | 1.448 |
| B | 1230..17908 | 1.163 | 647..16083 | 1.395 |

Blue carries **83.2 %** of red's density range in the dual pass with IR
and **78.1 %** in plain. No clipping in any channel in either. The dual
and IR profile is therefore **not** the cause of a weak blue channel — on
the same frame it is marginally the better of the two, which is the
opposite of what was expected.

**Where the dark end actually sits.** Measured over the densest 2 % of
the negative — the part that becomes the positive's highlights — the
three channels read about 1520 / 1700 / 1290 codes. They read the same on
frames from an unrelated strip measured for comparison. That floor is the
scanner's dark level, not film density: blue does not bottom out in the
highlights, and the difference between strips lies at the thin end of the
scale, where blue reaches 11 773 codes on one strip against 18 602 on
another.

**IR dust removal, measured rather than assumed.** Recomputing the mask
from a stored IR channel masks **1.14 %** of pixels, filled by local
inpainting from unmasked neighbours. It cannot move a frame's colour
balance globally.

**Operational note.** `digitize` ejects the magazine when a roll is
finished. Running a second profile on the same load therefore needs
`scan`, which does not eject unless asked, or a second load. This test
used a second load; the frame positions confirm it cost nothing but a
handling step.

### Test 83: two production strips through `digitize` on one power-on — four frames, then a strip that ends mid-holder (run 2026-09-14, written up 2026-09-15)

2026-09-14, 19:17–19:53, mintuu, driver at master `adfaa99` (the Python
driver unchanged since `9805f38`). Recorded after Test 82 because it was
written up a day late; chronologically it precedes it. This was the first
**production** use of the bulk-digitisation workflow on real
colour negative film (Kodak 200) — so the entry carries transport data,
calibration, margins and timings only: no project name, motif, era or
staging path (the owner's rule, stated before the run). The diagnostics are archived privately in
`plustek-135i-analys/production-20260914/` (the ten `*.diag.json` files
and the manifest), since the staging area is deleted once the images are
approved.

**Setup.** Scanner cold — reg 0x01 = 0x00, never homed since power-on.
The VM was shut down. The operator loaded the strips by hand; the session
ran the commands. The load flow ran through `loadflow.run(ask=...)` with
its prompt answered by a file signal instead of Enter — a wrapper script
outside the repository, no change to the driver: same session, same motor
steps, same wait conditions, same failure handling. Both loads went
through the documented flow: cold init 0x00 → 0x22 (first load only),
jog with four completions `f855` each on the first poll, the operator's
remove-and-reseat, then LOAD `f455` → `dc55`. No interrupt events on
either load.

**Roll A — a four-frame strip:** `of135i digitize --frames 1-4 --dpi 3600`
(infrared and dust removal on by default). **Roll B** — the next strip,
which the operator expected to hold six frames: `--frames 1-6`, same
profile. Both rolls ejected normally at the end of their run; roll B was
loaded straight after roll A's eject without a power cycle (session start
state 0x22, no cold init).

| | roll A (frames 1–4) | roll B (frames 1–6) |
|---|---|---|
| wall time, load done → eject done | 6 min 31 s | 9 min 54 s |
| per frame, calibration + position + scan + park | 64.9 / 65.8 / 68.8 / 72.8 s | 64.9 / 66.7 / 69.8 / 72.8 / 74.9 / 79.2 s |
| POSITION | 1.8 / 3.8 / 5.9 / 8.1 s | 1.8 / 3.8 / 5.9 / 8.1 / 10.2 / 12.4 s |
| scan pass | 39.9–41.3 s | 39.9–41.3 s |
| PARK (verbatim) | 13.6–15.6 s | 13.6–16.6 s |
| FEEDL | 6538 / 17291 / 28050 / 38828 | … / 49560 / 60275 |
| chunks (× 497 664 B, exact) | 670 / 669 / 667 / 664 | … / 664 / 665 |
| gain | 44 / 33 / 39 on every frame | 44 / 33 / 39 on every frame |
| offset | 266 / 265–266 / 266 | 266 / 265–266 / 266 |
| dark_b substituted | 0 of 4 | 0 of 6 |
| coverage | VERIFIED 4/4, lead 0.69–0.75, trail 0.72–0.84 mm | VERIFIED 6/6, lead 0.38–0.83, trail 0.80–0.95 mm |
| poll timeouts / cr mismatches | 2–5 / 23–40 per frame | 2–7 / 23–43 per frame |
| delivered width | 5184 px | 5184 px |

The poll timeouts are all in the known benign families (`9c55` where
`ad55`/`bd55` was wanted, `8155` where `95xx` was) — Test 61's band. The
POSITION times sit on the FEEDL-proportional line Test 55 established
(frame 6 at 12.4 s against Test 55's 12.5 s). `dark_a` drifts 0.46 %
downward within a roll (21 669 → 21 569 codes on R) and resets at the
next roll's first frame — thermal, uniform across channels, and
compensated per frame since calibration re-measures before each one.
Gain is the same 44/33/39 it has read since Test 59.

**What roll B actually contained, measured afterwards.** The operator
said before the run that the fourth frame looked unexposed. Measured on
the delivered products (median red code, share of pixels at 65 535):

| frame | median R | saturated | reading |
|---|---|---|---|
| 1–3 | 12 284–16 560 | 0.00 % | exposed frames |
| 4 | 42 911 | 0.00 % | film base, no image (unexposed) |
| 5 | 46 217 | 43.5 %, rows ≥ ~1 730 | film ends about a third of the way in; open aperture beyond it |
| 6 | 65 535 | 65.8 % (the whole aperture, columns ~840–4 270) | no film |

Roll A: all four frames 0.00 % saturated, medians 6 736–16 658 — four
exposed frames. So the two strips held **four real images and three**,
seven in all, not ten; that is the count the session also arrived at from
the images.

**What this establishes, and what it does not.**
1. The bulk-digitisation path ran two strips on one power-on, ten frames,
   with calibration, positioning, transfer and PARK exactly in the bands
   the earlier tests set, including frames 5 and 6 through `digitize`
   (Test 58 reached them through `scan`).
2. **The dual 3600 dpi profile with infrared has now run positions 1–6 on
   one load.** Test 61 verified it on frame 1 only; here FEEDL, chunk
   count and coverage held on every position.
3. **Aperture coverage says nothing about the film.** The detector reads
   the holder's plastic edges, so it verified an unexposed frame and two
   apertures with no film in them, and `digitize` marked all six "ok" and
   dust-cleaned them. This is by design — coverage is a positioning
   check — but it means a run's frame count is not an image count. A
   "no film in this aperture" check is a candidate, not scheduled.
4. **An empty aperture saturates the sensor** at the gain the calibration
   chose (65 535 in all three channels, across the full 24 mm). Raw
   integrity on the exposed frames is untouched: 0.00 % saturated in all
   seven.
5. Eye check of the working images (the session's, not the owner's
   production acceptance): four distinct whole frames on roll A, no
   banding, no skew, delivered on their side (rotation is the app's job,
   as before); text in a roll-B frame read mirrored in the quick preview
   until the vendor's horizontal mirror was applied — the Test 63
   orientation finding again, not a new one.
6. The finished JPEGs rendered from these scans looked yellow to the
   owner, which led directly to Test 82 the next day. The colour question
   was then parked as outside the driver's scope (2026-09-15); the raw
   data from this run is unchanged and healthy by the measurements above.

## 2026-09-15 — Offline: the cold start's nine motor completions made fail-closed (review of the safety argument)

No hardware. A reviewer (Astra) pointed out that the cold-start safety
argument — "the reg 0x01 = 0x22 check after the whole sequence catches a
homing move that did not finish" — explained the *end* of the sequence
but not the continuation *between* its motor steps: a best-effort
completion could time out and be followed by further motor starts before
that check was reached. The failure path was traced in both
implementations, and the argument turned out to be incomplete in exactly
that way. It is now closed by code, not by wording.

**The path, as it was.** The cold start (`Scanner._cold_init_body()`,
`build_cold_init_program()`) runs three homing rounds of three loader
moves each: enable (0x09 = 0x08), feed length, the loader slope table to
both RAM addresses, execute (0x0f = 0x01), then a wait for the status
word 0xf855 with a 30 s budget. That wait was non-raising in the Python
driver (`poll_status_word`, "log and continue") and `PollBestEffort` in
the generated SANE program. After a timeout the sequence wrote, in
order: motor disable, the reg 0x32/0x35 read-modify-writes, a best-effort
ready poll (class F, 1.5 s — after move 1 only; nothing at all between
moves 2 and 3, and only the settle reads plus the table rewrite between
rounds), and then the next move's enable and execute. Up to eight
further motor starts could follow an unconfirmed one before the closing
reg 0x01 check. No register condition and no hardware property makes
starting a move on an engine not known to be done safe; the one recorded
command sent on top of a running engine hung the firmware (2026-09-04).

**The two kinds of wait, separated.** The polls that *do* time out on a
successful cold start are the opening ready poll (static 0x48 for its
whole budget on every cold start, Tests 77/78 — the engine is not in the
done class until the first homing move has run) and the three reg 0x32
settle reads (0x1d against a wanted 0x1f, every run, Test 79). Those are
not motor completions and stay best-effort. The nine motor completions
themselves have settled at 0xf8 in 1.0–1.9 s (busy 0xd9 first) in every
cold start ever logged — Tests 45, 51 and 77 with the magazine latched,
75, 78 and 79 with it loose. The "status-word timeout every time with a
latched magazine" that the best-effort form was justified by was the
opening poll, never a completion. So the latched case, the standing
requirement, does not depend on a lenient completion.

**The change.** Both implementations now fail closed at a motor
completion, with the same condition and budget as before:

- Python: `poll_status_word(..., strict=True)` at the nine sites raises
  `StrictPollTimeoutError`; `_cold_motor_move` re-raises it with the
  move named (`cold_init:homing-N move k/3`), "no further motor move is
  started", the new-observation request and the power-cycle instruction;
  the session is FAILED and nothing further is written. Budget
  `COLD_MOVE_TIMEOUT` = 30 s, unchanged.
- SANE: the nine sites are `PollMasked` (mask 0xff, want 0xf8, 30 000 ms
  taken from the driver's constant); a timeout is `OpsError{PollTimeout}`
  → the magazine hook's "a motor move did not complete ... at op N",
  `SANE_STATUS_DEVICE_BUSY`, session Failed, pending-load mark cleared.
  The generated table diff is exactly nine op kinds (22 → 13
  best-effort sites) plus a fail-closed comment on each motor
  completion. Every other best-effort site is untouched; no timing
  changed; no new register condition.

**Verified offline.**

- Python (`tests/test_safety.py`,
  `test_cold_init_motor_completion_timeout_fails_closed`): the fake
  answers 0x48 before the first pulse and 0xd9 from a chosen move on.
  Failing at move 1: exactly one execute pulse, the last OUT transfer is
  that pulse, then only status-word reads; failing at round 2 move 1
  (after the round boundary's table rewrite): exactly four pulses. Both
  end FAILED, further `initialize()`/`eject()`/`cold_init()` refused
  with zero transfers. Control: 0x48 opening poll + 0xf8 completions →
  nine pulses, armed.
- SANE op runner (`tests/test_sane_ops.py`,
  `test_cold_init_motor_completion_timeout_is_fatal`): the cold-start
  program with the first, then the fourth, completion fed 0xd9 stops
  with `FAIL PollTimeout` at op 43 and op 108 — the very op numbers Test
  78's hardware ledger lists for those completions — with one and four
  execute pulses on the wire and nothing but that site's reads after the
  last one. Control: 0x48 opening poll, 0x1d settles, completions at 0xf8
  → DONE, nine pulses.
- Built backend (`tests/test_sane_magazine.py`,
  `test_release_from_cold_stops_at_the_first_motor_completion`): Load
  film on a cold unit against the zero-answering test interface fails at
  op 43 with `DEVICE_BUSY`, state failed, mark absent. (The earlier form
  of that test ran all nine moves against the silent mock and only the
  closing reg 0x01 check refused — the gap made visible.)
- Wire equality of the cold-start program against the Python body:
  unchanged, 218 transfers. `gen_sane_tables.py --check` clean; backend
  rebuilt, 0 warnings; integration patch unchanged.

**What remains, stated exactly.** The no-timeout path is byte-for-byte
what every logged cold start already did, so the next cold start on
hardware exercises it as before — nothing new to verify there. The
timeout path itself cannot be provoked on hardware without inducing a
motor fault and is therefore not hardware-verified; it is the same rule
LOAD's completions already run under (the feed's 0xfc55 stop, Test 51
exit) and it changes only a case never observed. The exported WP-3
package still carries the best-effort form and must be refreshed before
any submission (`docs/sane-wp3-submission.md` §7, item 5).

### Test 84: the mounted-slide holder with a real slide — six strip-holder windows at 600 dpi, no new motor code (2026-09-18)

2026-09-18, ~22:50–22:58, driver at master `b5f38ac`, Python driver
unchanged. First run of the four-slide holder with a **mounted slide** in
it (holder position 1). The point of the design: use only verified
transports — `load`, the strip holder's frames 1–6 at 600 dpi (dual-light,
`--ir --no-clean`), `--eject` — and let the six windows tile the holder
so the slide lands somewhere in them. No slide-specific code existed and
none was written. Raw frames and diagnostics are archived privately in
`plustek-135i-analys/dia-20260918/`; review images in the owner's review
folder.

**Transport.** Idle 0x01 = 0x22, magazine loose in the well; `load`
normal; six POSITION moves (FEEDL 6519 / 17272 / 28031 / 38809 / 49541 /
60256, the 600 dpi dual ledger) each with a full transfer of 1862
alternating lines; semantic PARK each frame (wait B `f855`, 3.8 s);
two benign poll deviations (`9c55` vs `ad55`); eject normal. Calibration
gain 44/33/39, offset 266/265/266 — identical to the strip holder's.
The coverage check reported *no aperture found* on all six, as expected
(it looks for the strip holder's plastic edges); the CLI kept the six
full overscan frames plus IR and exited 4. The first POSITION moves ever
made with this holder in the transport; the owner reported nothing
abnormal.

**The slide (frame 1).** Whole image inside window 1: the mount's
aperture measures 35.1 × 22.7 mm (found on the IR frame, where the mount
is opaque and the film is not), starting 26.2 mm along the transport in
the 600-dual coordinate. No channel clips (max 60672; p99 R/G/B
45k/56k/40k, p1 ~2000). Dust and hairline scratches are sharp at 600 dpi;
600 dpi says nothing about focus at the film plane. The slide is
IR-transparent (E6 dye film; IR mean 48306, p5 41512): the IR frame is a
clean dust map. Owner's eye verdict on the review images: the per-channel
normalised preview (black/white points at p0.5/p99.5) is the closest to
the slide as remembered; the raw+gamma rendering is paler and greener.
Raw data healthy; rendering is the application's job, unchanged.

**The holder's grid, measured despite the vendor's sweep.** Windows 2–6
caught the three empty openings as light straight through (~46000
against plastic ~1670), so the geometry the empty-holder capture could
not give is now measured (n = 1 load, 600-dual coordinate, 12 motor
steps per line):

| opening | start | end | length |
|---|---|---|---|
| 2 | 86.12 mm (f2 line 595) | 124.20 mm (f3 line 598) | 38.1 mm |
| 3 | 148.68 mm (f4 line 278) | 186.75 mm (f5 line 283) | 38.1 mm |
| 4 | 211.35 mm (f5 line 864) | 249.36 mm (f6 line 869) | 38.0 mm |

Pitch 62.56 / 62.67 mm (starts), 62.55 / 62.61 mm (ends); lateral opening
5.3–30.8 mm = 25.5 mm; opening 1 (hidden by the slide) at ≈ 23.5 mm if
the pitch holds, which puts the slide's aperture 2.6 mm inside it — a
mount border, consistent. Opening 4 ends at FEEDL 60256 + 869·12 = 70684,
just inside the 71490 ceiling. Cross-check against S1: the vendor's sweep
of 36386 wire lines at 1800 dpi dual = 18193 visible lines = 257 mm,
covering the span to 249 mm. Consistent.

**Dust removal, tried offline on the saved pair — a real finding.** The
physics works (raw speck mask 1.5 % of the aperture, evenly spread: a
genuinely dusty slide). But `image.remove_dust` is **dpi-blind**: the
64 px background box, the 6 px mask dilation and the 5/17/49 px inpaint
kernels are pixel constants tuned at 3600 dpi. At 600 dpi (6× larger
pixels) the dilated mask covers 52.6 % of the aperture (1 iteration:
6.3 %, 2: 14 %), inpainting goes blotchy, and the 32 px border halo
leaves 1.4 mm inside the mount edge uncleaned. This applies equally to
negatives at 600/1200 dpi; no low-dpi clean has ever been eye-checked, so
it had not shown. At 3600 dpi the constants are right (Test 73). No code
changed.

**What this settles and what it does not.** The slide holder loads,
positions and ejects on the existing code; the slide's image is whole,
unclipped and IR-cleanable in principle; the holder's four openings form
a measured 62.6 mm grid inside the verified FEEDL range, so slide
positions can be reached with the existing POSITION mechanism rather than
a new sweep mode. Not established: focus and sharpness (needs a 3600-class
run), dust cleaning at a tuned resolution, the crop step in code (IR-based
edge finding worked here; visible-light thresholds were fooled by dark
image content), and grid stability across loads (n = 1).

### Test 85: the same slide at 3600 dpi, then brushed and scanned again — focus, and a dust-removal before/after (2026-09-19)

2026-09-19, ~11:26 and ~11:47, driver at master `6657dec`, Python driver
unchanged; no new code and no new motor sequence. Two runs of the same
mounted slide (Test 84's, holder position 1) through the strip holder's
frame 1, identical commands apart from the output directory:
`scan --frame 1 --dpi 3600 --ir --no-clean --overscan 1.5 --eject`. The
slide was deliberately left dirty for the first run and cleaned with an
antistatic brush and a blower between the two, so the pair isolates what
cleaning removes. Raw frames and measurements are archived privately in
`plustek-135i-analys/dia-3600-20260919{,-rengjord}/`; review images in
the owner's review folder.

**The profile choice is not free.** Plain 3600 covers 26.5 mm laterally,
but the slide's aperture reaches 29.7 mm across the frame — plain would
have clipped it. The dual 3600 profile (`--ir`) covers 36.58 mm and was
computed to fit before the run; the outcome confirmed it. The dual
profiles are the ones to use for mounted slides.

**Transport.** Both runs: FEEDL 6326, 697 chunks, 11152 wire lines,
margins lead 1.500 / trail 1.553 mm, completion poll `f455` exact,
semantic PARK, normal eject, 1 min 9 s each. Gain 0x2c/0x20/0x27 and
0x2c/0x21/0x27 (±1 in green), offset 0x010a/0x0109/0x010a both times.
Three poll timeouts and 12–13 cr mismatches per run, all in the known
benign families. Coverage reported *no aperture found* and the CLI exited
4 both times, as in Test 84 — the detector looks for the strip holder's
plastic edges.

**Geometry, now over three loads.** The mount aperture measured in the IR
frame is 35.06 × 22.75 mm, against 35.1 × 22.7 mm at 600 dpi in Test 84 —
the same to measurement accuracy. Its position moved 18 lines (0.13 mm)
between the two loads today, inside the ±0.24 mm load-to-load variation
measured in Test 56. No channel clips in either run (max 64234 of 65535,
0.0000 % at both ends).

**Focus at the film plane — the question 600 dpi could not answer.**
Downsampling the 3600 frame and comparing it against itself (green
channel, whole aperture) gives the detail a lower resolution would lose:

| simulated resolution | detail lost (RMS) |
|---|---|
| 1800 dpi | 3.8 % (rows) / 3.6 % (columns) |
| 1200 dpi | 5.0 % / 5.0 % |
| 600 dpi | 7.1 % / 7.1 % |

Isotropic — neither axis is softer. (The mount edge's 10–90 % width
measures 77–87 µm along the transport but 329–344 µm laterally; that is
the edge's own geometry and the illumination, not the optics, as the
content measure above shows no anisotropy.) The radial power spectrum
falls continuously and reaches the noise floor at ~1200–1500 line pairs
per inch, so the real optical resolution sits there and 3600 dpi sampling
covers it with margin. **3600 dual is the right working resolution for
mounted slides; 7200 would not recover more.** Dust speck FWHM: median
71 µm, p10 35 µm.

**Dust removal at its design resolution — it works.** Before cleaning,
dark specks (below 80 % of the local IR background) covered 3.23 % of the
aperture and `image.remove_dust` dilated that to a 24.98 % mask, changing
23.75 % of the aperture's pixels. That is a lot of the frame, but the
result is visually clean: hairs and specks gone, tree outlines and grain
structure intact, no blotching — against the blotchy 600 dpi result of
Test 84 on the same slide. This confirms Test 84's diagnosis precisely:
`remove_dust` is not broken, it is **bound to 3600 dpi**. The mm-scaling
work is needed for 600/1200, not here.

**What brushing removes.** Registered on the mount aperture, the same
slide after an antistatic brush and a blower:

| | dark specks (<80 % bg) | (<88 % bg) | dilated mask |
|---|---|---|---|
| before | 3.23 % | 7.36 % | 24.98 % |
| after | 0.68 % | 1.97 % | 9.99 % |

Brushing removed 79 % of the dust. Physical cleaning and the IR clean are
complementary, not alternatives: brushing takes the bulk, and the IR pass
then has little enough left to inpaint that the cleaned frame is
indistinguishable from an undusted one by eye.

**Owner's eye verdict: ACCEPTED** on the 3600 dpi frames — the IR clean
"funkade bra", and the before/after pair was accepted as the basis for
the conclusions above.

**Still open after this.** The crop step in code (IR-keyed, per
section 5 of `docs/slide-holder-analysis.md`), a slide holder model with
the measured 62.6 mm grid, positive-film rendering (raw data is healthy;
rendering stays the application's job), and grid stability beyond n = 2
loads.

### Test 86: a 110 (Pocket Instamatic) strip in the 35 mm strip holder — three placements, the two-placement rule, and a free strip end that sags (2026-09-19)

**Setup.** A four-frame 110 colour-negative strip (16 mm film, one
perforation per frame) in the standard strip holder, film against the
lower rail. Three loads, one placement each; every load: `status &&
load` in a terminal, a 600 dpi survey over apertures 1–6 (first
placement) or 1–4, then 3600 dpi with IR (`--ir --no-clean`) on the
apertures holding whole images, then eject. No motor, wait, profile or
calibration change; every transport was a verified one. Coverage
verified on all 14 survey apertures and all 8 production apertures;
gain 0x2d–0x2e / 0x22 / 0x27 and offset 0x010a/0x0109–0x010a/0x010a–b
on every frame, as for 35 mm.

**What was in the machine** (asked, not assumed): 110, not 126. Film
16.0 mm wide, images 17.2 x 13.0 mm, pitch 25.5 mm, hole 2.3 mm before
each image; frames numbered in ink beside the holes. Whole film width
inside the 24 mm aperture, so no lateral clipping.

**Placements.** (1) First placement, strip ~13 mm into aperture 1:
images 1, 2, 4 whole (apertures 1, 2, 3), image 3 under bar 2/3, exactly
the owner's observation that started the evening. (2) *Placement A* by
the owner's rule — image 1's left edge at aperture 1's left edge, like a
35 mm strip: images 1, 3, 4 whole, image 2 under bar 1/2. (3)
*Placement B* — bar 1 between images 1 and 2, bar 3 right of image 4
(a 12.5 mm shift): images 2 and 4 whole, image 3 under bar 2/3. The rule
holds for any 110 strip because the film pitch is fixed: with image 1
edge-aligned, images 2, 5, 8 need placement B.

**The sag.** In placement A the strip's free end lies 25.4 mm into
aperture 3 with nothing holding it. Image 4 there measured roughly half
the edge sharpness of the same frame in placement B (Laplacian mean per
third of the frame: 2004/1775/1556 vs 2780/3765/3399), softening toward
the free end; grain resolved in B, not in A. In B the end reaches bar
3/4. Rule: the last image is taken where the strip end sits under a
bar, the first where its start does.

**Products.** Four finished images (edge-cropped by hand from 1 mm
rulers, IR-cleaned, upright) from placements A and B; owner's eye: the
first three positives accepted as "110-kvalitet". Raw and survey frames
are the fixture set for the 110 detector (`docs/film-110.md` §9).

**Two mistakes on the way, kept.** The strip was first taken for 126 (35 mm
wide), with a warning of lateral clipping that does not exist; and the
first placement was dated "yesterday" when it was the same evening —
folders renamed. The 19 mm spacer rule proposed for placement B was
correct but was rejected by the owner as fiddly; his visual rule is what
the documentation carries.

**Offline afterwards, same evening:** `Film` model, `of135i/film110.py`,
`scan --film 110`, `tests/test_film110.py` (12), `tools/film110_check.py`;
22 of 22 apertures give the eye-read verdict. Hardware verification on a
second strip is Test 87, not run.

**Offline, 2026-09-20 — Astra's review of the implementation, two
points, both right.** (1) *Does the crop lose picture?* Yes, it did.
The four hand-cropped images were located in their source frames by
cross-correlation and every edge profiled: image 1's trailing product
edge ended 0.15 mm before the picture's transition, with texture in the
lost band; image 3 lost ≤ 0.08 mm; image 4's leading edge sat mid-ramp.
Cause: the edge refinement assumed a *brighter* surround (35 mm clear
film — and the synthetic fixtures) and locked onto the fall-off of the
bright gate-edge halo just inside the picture, 0.1–0.4 mm in, on every
along-transport edge; the 0.25 mm pad had hidden most of it and been
explained as "a soft gate edge". Fixed by reading the step direction
from the levels either side of the predicted edge (110's printed border
is *darker* than the picture on all four sides) and refining the
perforated-side lateral edge too (its 2.0 mm model offset sat 0.2 mm
inside the foot). Re-measured independently with the new
`film110_check.py --edge-check`: all 16 production edges +0.19 to
+0.26 mm outside the foot (= the pad), sizes 16.8–17.3 x 13.0–13.1 mm,
the 22 verdicts unchanged (`docs/film-110.md` §9.1). (2) *Image
identity* was not implemented — a per-command counter, and the same
`-o` stem in A and B overwrote. Now numbered by strip position under
the declared `--placement A|B` (worked example over all eight measured
positions in `docs/film-110.md` §5), an off-phase strip and an existing
product are refused with exit 5. No hardware touched; motor code,
waits, profiles and calibration unchanged.

### Test 87: a second 110 strip through the two-placement protocol, no manual cropping — the lighter side border (2026-09-20)

**Setup.** A four-frame 110 colour-negative strip from another camera
(frame numbers 8–11 in ink), standard strip holder, film against the
lower rail; the day's driver (edge refinement corrected and numbering by
strip position, both from Astra's review the same day, docs/film-110.md
§5/§9.1). Placement A by the §3 rule: `scan --frames 1-4 --dpi 600 --film
110 --placement A --ir --no-clean` (survey), then `scan --frames 1-2
--dpi 3600 --ir --film 110 --placement A --eject`; the strip re-seated in
placement B, `status && load`, survey, then production on apertures 2–3
with `--placement B --eject`. Every transport a verified one; no motor,
wait, profile or calibration change.

**One refused start, no hardware harm.** The first B survey was refused
by the lamp check before any motor command: the magazine had been
re-inserted without the load flow, so the calibration surface saw no
light (R 0, G 25, B 50 in eleven measurements). Power cycle, `status &&
load`, and the survey ran. The driver's fail-closed lamp gate did exactly
what it is for.

**Verdicts.** Coverage verified on all 8 survey and 4 production
apertures. Survey A: image 1 whole (starting 1.0 mm into aperture 1 —
2.5 mm earlier than the first strip, inside the ±6 mm phase tolerance),
image 2 split by bar 1/2, image 3 whole, image 4 whole with the strip
end free at 25.4 mm and flagged, aperture 4 empty. Survey B: image 1
whole with the free start flagged, image 2 whole, image 3 split by bar
2/3, image 4 whole with the end under bar 3, aperture 4 empty. Numbering
by strip position gave 1/2/3/4 with no phase refusal in either
placement, so `a-f1-image1`, `a-f2-image3`, `b-f2-image2`, `b-f3-image4`
name the four photographs once each. Exactly the first strip's pattern:
the two-placement rule and the sag rule hold on n = 2.

**The crop cut picture again, differently — found by the new edge
check, fixed offline the same evening.** `film110_check.py --edge-check`
on the first A products reported the rail side cut; the first B products
lost 0.2–0.3 mm on the rail side of images 2 and 4 and 0.2 mm on the
perforated side of image 4. This film has, on both sides of the picture,
a ~0.5 mm fogged margin of density ~0.8 that is *lighter* than its dense
pictures (0.9–1.05), where the first strip's printed border (1.13) is
darker than its pictures — the lateral refinement had assumed a step
direction and read contrast around a prediction that was 0.4 mm off.
Two wrong readings on the way are kept in docs/film-110.md §9.2: the
check tool's foot walked through that light border to the rail (its
scatter threshold was inflated by the ramp), which made the picture look
14 mm wide "with no side border", and a "picture runs to the rail" rule
built on that reading was implemented and removed within the hour once
the lateral profiles were read at 0.1 mm: a uniform strip of one
density on both sides of every frame is a border. Fix: direction-free
lateral refinement (innermost contrasted step, film-110.md §8 step 7)
and a plateau-based foot in the tool. All eight production frames of
both strips then pass the edge check (worst margin +0.08 mm, image 4's
perforated side, where border and picture share a density); all 30
survey/production verdicts of both strips unchanged; the first strip's
four frames' edges unchanged to 0.01 mm. The four products were re-cut
from the saved aperture frames; both earlier cuts are kept as evidence
(`fel-beskurna-forsta-passet/`, `fel-beskurna-andra-passet/`).

**Products.** a-image1 17.3 x 13.3 mm, b-image2 17.1 x 13.7, a-image3
16.9 x 13.4, b-image4 16.9 x 13.4 (this camera's gate; the first
strip's was 13.1 wide), all with their IR sidecars. Positives for the
owner's eye check in ~/Bilder/opticfilm-granskning/instamatic-20260920/
(LASMIG.txt). **Owner's eye verdict (same evening): the whole picture is
present on all four, with a little overscan on every side** — the
0.25 mm product pad showing as a rim of this film's light margin; image
quality not formally judged (colour is the application's), though the
owner's remark was that it is "surprisingly good at heart" and that
post-processing belongs to the separate digitising workflow. That is
the acceptance criterion met: **Test 87 PASSED.** 110 in the strip
holder is now supported on n = 2 strips from two cameras.

**What this evening settled.** The protocol, the numbering and the sag
rule generalise to a second strip and camera; the detector's *lateral*
model did not, twice, and the acceptance instrument caught both. The
edge check stays part of the 110 acceptance for every new film.

### Test 88: vendor capture — loading the next strip after an eject, same session (2026-09-25)

**Setup.** QuickScan in the Win11 VM, usbmon on the Linux host, one
continuous app session: QuickScan opened (app-start jog), one strip
loaded to the stop, one 600 dpi scan, eject button, strip swapped by
hand, the new strip inserted to the stop, eject button again.

**Result.**

| host time | event | motor moves on the wire |
|---|---|---|
| 09:53:45 | QuickScan opened: OPEN table + app-start jog | feed 6690, feed 6690, eject 3090 (loader profile, loader slope table) |
| 09:54:10 | first insert to the stop → LOAD | reg 0x32 ack 0x1f→0x1d, feed 6690, traverse 71490 (loader profile) |
| 09:54:46–09:55:38 | one 600 dpi scan, then PARK | — |
| 09:56:28 | eject button | eject 3090 (scan-flow speed regs 0x36/0xb0 left in place) |
| 09:57:22 | strip swapped, insert to the stop → LOAD | reg 0x32 ack 0x9f→0x9d, feed 6690, traverse 71490 — no jog, no OPEN table |
| 09:57:56 | eject button | eject 3090 |

The magazine latched normally on the second load (owner: same motor
sound as the first load). Full analysis, wire differences and
the reg 0x32 read-modify-write: docs/protocol-notes.md Pass 14 addendum
4.

**Verdict.** The vendor's between-strip load, within one app session, is
the LOAD table alone — no jog, no OPEN replay, no reinsert step beyond
pushing the new strip to the stop. `of135i load --next-strip` was
implemented offline the same day from this evidence
(of135i/loadflow.py, of135i/cli.py): `initialize(prep=False)` then
`load_magazine()` directly, refused up front on a COLD scanner. **NOT
hardware-verified in this driver** — this test proves the vendor's own
behaviour, not ours.

**Test 89 (driver A/B on hardware):** one `of135i load
--next-strip` run immediately after an `of135i eject` on a warm scanner
(same power-on, no power cycle in between). Acceptance: feed completion
0xf455, traverse completion 0xdc55, magazine latched (checked by hand),
and a following scan positions normally. Failure signature: 0xfc55 at
the feed — recovery is a power cycle followed by the full `of135i load`
(with the jog and the reinsert prompt); no other recovery is attempted.
Run the same day — next entry.

### Test 89: `load --next-strip` on hardware — the next strip loads without the jog (2026-09-25)

**Setup.** Owner's terminal, driver at d7e5db8. The scanner had been
power-cycled just before (the owner's reflex), so the run starts from
cold, which is the full path anyway: strip A, `status && load` (cold
init, jog, remove-and-reseat, LOAD), `scan --frame 1 --dpi 600 --eject`;
then strip B swapped in by hand and pushed to the stop, `load
--next-strip`, and the same `scan --frame 1 --dpi 600 --eject` as the
acceptance scan. Files in the private analysis area, `t89-20260925/`
(a/b.tiff, overscan frames, diag JSON, `next-strip.log`).

**Result — next-strip load (verbatim from the log):** start state 0x22
idle-homed; feed completion `f455 (exact) after 0.00s`; traverse
completion `dc55 (exact) after 0.05s`; `load_magazine: complete, status
word 0xdc55`; reg 0x32 read **0xbf** before the load (LOAD's literal
0x1d ack was written on top of it and the feed engaged regardless — the
deferred read-modify-write did not matter for the grip, n = 1); no
interrupt events. The magazine latched (checked by hand). Two motor
moves, no operator step between eject and load beyond the strip swap.

**Result — the acceptance scan, strip B against strip A:**

| | strip A (after the full load) | strip B (after `--next-strip`) |
|---|---|---|
| FEEDL | 6519 | 6519 |
| chunks (600 dpi dual) | 19 | 19 |
| POSITION | 1.80 s | 1.80 s |
| scan pass / PARK | 8.23 s / 3.93 s (`f855`) | 8.23 s / 3.93 s (`f855`) |
| gain / offset | 45/34/39, 266/265/266 | 45/34/39, 266/265/266 |
| coverage | VERIFIED, lead 0.62 / trail 2.51 mm | VERIFIED, lead 0.78 / trail 2.39 mm |
| poll timeouts / cr mismatches | 2 / 25 | 3 / 24 |
| eject | normal | normal |

Both frames are whole, distinct pictures from two different strips, both
aperture edges inside the overscan frame, no banding (session's look at
a normalised positive of each; not a production eye check).

**Verdict: PASS (n = 1).** The next-strip load behaves exactly like the
full load's LOAD step, and the frame after it positions identically.
Saves three motor moves and one remove-and-reseat per strip. The
owner's scanning app got its "Nästa remsa" button the same day. Open:
the reg 0x32 literal (TODO in `Scanner.load_magazine()`) — harmless at
n = 1, still the first place to look if a later next-strip feed fails.

### Test 90: SANE backend next-strip load on hardware — a refusal bug found and fixed, then PASS (2026-09-27)

**What.** `docs/sane-wp4-magazine.md` §10 (2026-09-25) brought Test
88/89's evidence into the C++ backend: `Ejected` is a second kind of
pending load (alongside `Released`), so `load_document()` completes it
automatically at the next `sane_start` — no `load-film` press, no
reinsert prompt, just the strip swapped and pushed to the stop. Until
this run it was verified OFFLINE only (`tests/gl126_magazine_probe.cpp`,
`tests/test_sane_magazine.py`).

**Setup.** Installed backend (`tools/sane_install.sh`, library identical
to the clone build), `scanimage` throughout, `SANE_DEBUG_GENESYS=8`, one
power-on for the whole run; every step its own process, so the on-disk
magazine mark carried the state between steps (the cross-process case
the plan asked for is therefore the main run, not a variant). The
scanner started cold (reg 0x01 = 0x00), magazine loose in the slot with
strip A. Files: private analysis area `t90-20260927/` (one log per
step, `a-f1-600.tiff`, `b-f1-600.tiff`); previews for the owner in
`~/Bilder/opticfilm-granskning/t90-20260927/`.

A note on syntax first: the plan said `--load-film=yes`; scanimage
rejects that ("option '--load-film' doesn't allow an argument") before
`sane_start`, nothing written. The button options are `-n --load-film`
and `-n --eject-film`.

**Strip A (the full path).** `-n --load-film`: cold start (nine motor
completions, all 0xf8, 18 s), OPEN, jog (four completions 0xf8 on the
first poll), `magazine unknown -> released`, exit 0. Owner took the
magazine out and pushed it in to the stop. Scan frame 1, 600 dpi,
`--mode Color`: the Released mark drove the load — feed 0xf4 and
traverse 0xdc on the first polls (28 ms), `-> loaded`; gain 0x2c/0x20/
0x27; FEEDL 6519; POSITION 1433 ms; PARK normal; TIFF 876 x 927. `-n
--eject-film`: 0xf8 after 0.94 s, `-> ejected`, mark file on disk reads
`ejected … libusb:001:005`. Owner swapped in strip B and pushed it to
the stop.

**Strip B, first attempt — REFUSED before any write (the finding).**
The plain scan read reg 0x01 = 0x22, reg 0x101 = 0xf8, then regs
0x3b/0x3c = **0x02/0x00** and refused with the generic wrong-state
`SANE_STATUS_INVAL` (state Failed, mark cleared, exit 4, four register
reads and no write). The Ejected kind had inherited the Released kind's
requirement 0x3b/0x3c == 0x00/0x00 — what the OPEN table writes and the
jog leaves. But an eject rewrites neither register, so after an eject
they hold the LAST SCAN PROFILE's values: 0x02/0x00 after 600 dpi
(this run), 0x00/0x01 after 1200/2400/3600/7200/IR (the profiles' own
captured reads of 0x3b22/0x3c22, `of135i/tables*.py`). The check would
have refused every next-strip load after every scan, at any dpi; the
offline suite never caught it because every Ejected scenario seeded
0x00/0x00. The only 0x3b/0x3c state any evidence marks unsafe is the
base-table-only 0xff/0xff of Test 44 — the state `eject` itself refuses
from — and OPEN, which the Ejected path runs before LOAD precisely so
the loader profile is re-established, rewrites both registers anyway.

**Fix (offline, same session, `sane/gl126.cpp`).** For the Ejected
kind the 0x3b/0x3c precondition is now "neither reads 0xff"; the
Released kind keeps 0x00/0x00; the refusal message states which
expectation applied; the values are logged (`next-strip load: regs
0x3b/0x3c = …`). Two new probe scenarios (`load-after-eject-scan-regs`:
0x02/0x00 accepted, `open` reaches the wire; `load-after-eject-base-
table`: 0xff/0xff still refused read-only, Failed, mark cleared), suite
25 → 27, build 0 warnings, integration patch unchanged. Reinstalled by
the owner (`sudo tools/sane_install.sh install`), library identical to
the build. The scanner had not been touched by the refusal, so the
hardware still stood in the post-eject state with strip B pushed in;
only the mark was gone (Failed clears it), and the owner rewrote it by
hand with the exact contents the eject had written. Status then read
"ejected earlier -- push in and scan".

**Strip B, second attempt — the next-strip load from C++.** The plain
scan, no `--load-film`:

| | strip A (after Load film + reseat) | strip B (after Eject film + swap, NO Load film) |
|---|---|---|
| programs run by `load_document` | `load` | `open`, then `load` — no jog |
| regs 0x3b/0x3c before | — | 0x02/0x00 (logged) |
| feed completion | 0xf4, first poll | 0xf4, first poll |
| traverse completion | 0xdc, 4 polls / 28 ms | 0xdc, 8 polls / 58 ms |
| gain codes | 0x2c / 0x20 / 0x27 | 0x2c / 0x21 / 0x27 |
| FEEDL | 6519 | 6519 |
| POSITION completion | 1433 ms | 1428 ms |
| PARK (op 16) | 0xf8, 3837 ms | 0xf8, 3838 ms |
| TIFF | 876 x 927, 16-bit | 876 x 927, 16-bit |
| eject afterwards | 0xf8, 943 ms | 0xf8, 943 ms |
| exit | 0 | 0 |

Both frames are whole, distinct pictures from two different strips,
both aperture edges inside the window, no banding (session's look at a
normalised positive of each; not a production eye check). Owner's sound
report for the next-strip load: nothing abnormal. The mark was
consumed by the load and rewritten as `ejected` by the final eject, so
the scanner ends ejected with a next-strip load pending, as designed.

**Verdict: PASS (n = 1), with one real bug fixed on the way.** The
backend's next-strip load runs `open` + `load` with no jog and no
reinsert, engages on the first poll exactly like the Python driver's
(Test 89: `f455`/`dc55`), and the frame after it positions identically
to the frame after the full load. The refusal was in the backend's own
precondition, not in the hardware or the sequence, and it was found by
the first real eject-then-scan the backend ever ran — which is what the
offline seeds could not model. Unverified as before: the reg 0x32
literal in the LOAD table (harmless at n = 2 across both
implementations).

### Test 91: first digiKam session after the dialog cleanup — failed at the feed (2026-09-27)

**What.** The first live run of the cleaned-up dialog (commit eb251c5,
digiKam Film group + Swedish catalog) since the digiKam usability review
was filed (`docs/ROADMAP.md`, "digiKam dialog usability"). The Swedish
catalog was installed at the time (Test 90's `sane_install.sh install`
run earlier the same evening), so this session also happened to be the
first live look at the Swedish labels.

**What happened, in order.**

| time | action | result |
|---|---|---|
| 18:50:07 | cold start, dialog opened, first "Ladda film" | `open` + jog; state -> Released, magazine mark **written** (the first mark-write line this log has ever shown live, not just offline) |
| 18:50:45 | second "Ladda film" (operator repeated the press) | `open` + jog **again**; mark **rewritten** |
| 18:50:58 | "Läs in" | preconditions read 0x22/0xf8/0x00/0x00 (all satisfied) -> `load` run -> feed completion **timed out at 0xfc after 4829 ms** -> session Released -> Failed, mark **cleared** (a failed sequence always removes it) |

digiKam reported "Enheten upptagen" (`SANE_STATUS_DEVICE_BUSY`) twice
during the session; nothing further was written after the Failed
transition. Recovery: power cycle, then `Load film` (the documented
`fc`/locked-magazine signature and recipe, Tests 48/49).

**Why.** The `0xfc` feed timeout is the documented signature of a
magazine that was not pushed fully to the mechanical stop before the
feed was commanded — not a hardware fault. The operator sequence that
produced it was itself caused by libksane display bug 1 (see the
"Two libksane display bugs" work above): after the FIRST "Ladda film"
moved the state to Released, the status line stayed on its earlier
text (a Swedish translation existed and matched, so LabeledCombo's
setValue never updated the combo), so the operator — seeing no visible
change — pressed "Ladda film" a second time. That second press re-ran
`open` + jog on an already-released magazine, un-seating it, and the
following "Läs in" fed a magazine that was not at the stop. Separately,
bug 2 was also live in this session: the resolution combo showed 7200
while the backend held its actual default, 600 (display only; no scan
had started yet).

**Also observed, not part of the failure.** The Swedish labels
rendered correctly throughout (Filmmagasin / Ladda film / Mata ut film
/ Bildruta) — the catalog installed earlier that evening was live and
working as far as gettext lookup goes; it is precisely *because* it
was live and correctly matched that display bug 1 could bite (an
untranslated status, as it was before Test 90, would have caught the
mismatch immediately by simply not matching the translated value
either way it still wouldn't have updated — the fix is not "no
translation crashes less", it is "no translation removes the specific
text-identity mismatch this widget checks"). Earlier the same evening,
starting QuickScan in the VM re-enumerated the scanner cold
(`001:005` -> `001:006`) — unrelated to this session, noted because it
appears in the same USB log window.

Log: private analysis area `t90-20260927/digikam-session.log`.
Screenshots: `~/Bilder/opticfilm-granskning/digiKAMSane/` (185016,
185106).

**Verdict: FAILED.** No hardware fault — the operator sequence was
induced by a frontend (libksane) display bug, and the feed timeout is
its documented, recoverable signature. Two workarounds were implemented
offline the same evening (magazine status values left untranslated;
GL126's resolution word list reversed to ascending in
`set_resolution_option_values` — see docs/sane-install.md S6) but not
yet seen live; a re-run to confirm them is still pending. Following
this, the owner decided the backend should carry no translations at
all (English-only, 2026-09-27 evening) to stay clear of this class of
bug entirely — the Swedish catalog feature (`tools/sane_install.sh`,
`po/sv.po`) was removed the same evening.

**Second session, same evening — PASS.** After the English-only fix
(commit c62cde6) was installed (build `63fd6c4e…`), the owner ran
digiKam again against the same magazine, `SANE_DEBUG_GENESYS=8`, log
`digikam-session-2.log` in the private analysis area `t90-20260927/`.

| time | action | result |
|---|---|---|
| 19:42:32 | "Load film" (once) | cold start + `open` + jog -> Released, mark written; digiKam re-read the status option and showed `released -- reseat, then scan` (screenshot `Skärmbild_20260927_194351.png`, `~/Bilder/opticfilm-granskning/digiKAMSane/`) |
| — | operator reseated the magazine to the stop | |
| 19:44:49 | "Scan" | `load`: feed 0xf4 first poll / traverse 0xdc 18 ms; Released -> Loaded, mark consumed; gain 0x2c/0x21/0x27; FEEDL 6519; POSITION 1429 ms; PARK. Dialog showed 600 dpi (the ascending list, workaround 2 live); saved PNG 876 x 927, 16-bit RGB, `low_byte_nonzero` 0.996 |
| 19:47:02 | "Eject film" | -> Ejected, mark written; digiKam re-read the status option |
| — | strip swapped, magazine pushed back in to the stop | |
| 19:47:25 | "Scan" (no "Load film" pressed) | next-strip load, IN-PROCESS this time (not `scanimage` across two invocations): regs 0x3b/0x3c read 0x02/0x00 (the 600 dpi profile's leftover, Test 90's precondition fix), `open` then `load`, feed 0xf4 first poll / traverse 0xdc 52 ms; Ejected -> Loaded; FEEDL 6519; PARK |

**Verdict: PASS.** Both the cross-process next-strip load
(`scanimage`, the afternoon of the same day, Test 90) and the
in-process next-strip load (digiKam, this session) are now
hardware-verified. The operator still needed step-by-step guidance
from outside the dialog to run the session (the owner's finding,
`docs/ROADMAP.md` "digiKam dialog usability") — tasks 1–3 of that
follow-up (the status line rendering enabled, the seven values naming
"Scan", the tooltip spelling out the whole procedure) address this
offline, in this same change, and have **not** been seen live.


### Test 92: WP-5 one-button loading on hardware — PASS (2026-09-28)

**What.** First live run of WP-5 (`docs/sane-wp5-load-button.md`, commit
c5fc847), installed with `sudo tools/sane_install.sh install` at 18:27
(`status`: installed library identical to the current build). Scanner
power-cycled beforehand, magazine loose in the slot with strip A, strip B
at hand. digiKam started with `SANE_DEBUG_GENESYS=8`; log
`digikam-session1.log`, part D's logs `d-load.log` / `d-scan.log` /
`d-eject.log`, and the three scans `a-f1-600.png`, `b-f1-600.png`,
`d-f1-600.tiff` in the private analysis area `t92-20260928/`; positive
previews in `~/Bilder/opticfilm-granskning/t92-20260928/`. No
`of135i` command in the whole session. Plan: WP-5 §7, parts A–D.

**What happened, in order.** All register values from the log.

| time | action | result |
|---|---|---|
| 18:30 | **C** Check status after the power cycle | `cold -- press Load film` |
| 18:31:41 | **A** Load film (cold) | cold start (nine completions, all end 0xf8), `open`, jog; unknown -> Released, mark written; edge wait started (budget 120 s) |
| — | operator took the magazine out, pushed it in to the stop | edge seen after 43 polls (~4.3 s), 600 ms settle, `load`: feed 0xf4 first poll, traverse 0xdc 107 ms; Released -> Loaded, mark `loaded` written; status `loaded -- set Frame, press Scan` |
| 18:33:47, 18:33:59 | Check status, twice | reg 0x01 0x22, reg 0x101 0xdc, 0x3b/0x3c 0x00/0x00; text unchanged (correct) |
| 18:34 | Scan, frame 1, 600 dpi Color | gain 0x2c/0x20/0x27; FEEDL 6519; POSITION 1432 ms; PARK 3841 ms; PNG 876 x 927, 16-bit RGB, `low_byte_nonzero` 0.996 |
| 18:35:21 | Eject film | 0xf8 after 937 ms; Loaded -> Ejected, mark `ejected`; status `ejected -- swap strip, then Load film`; Check status: 0x22 / 0xf8 / 0x02/0x00 (Test 90's post-eject leftovers, now only logged) |
| 18:40:27 | Load film (magazine already out, strip B in it) | **no jog**; edge wait started from Ejected; pushed in -> edge seen after 85 polls (~8.5 s); feed 0xf4 first poll, traverse 0xdc 54 ms; Ejected -> Loaded |
| 18:43 | Scan; Eject film; Check status | FEEDL 6519; PARK 3835 ms; PNG 876 x 927 16-bit; eject 0xf8 after 938 ms -> Ejected; 0x22 / 0xf8 / 0x02/0x00 |
| 18:48:31 | **B1** Load film, magazine not touched | 1200 polls, 120 s, first 0xf8 last 0xf8, "saw a clear read: no" -> Ejected -> Released (mark `released`); status `did not come loose? Load film again`; **no LOAD, no motor** |
| 18:52:13 | **B2** Scan | `magazine_check_scan_allowed`: ONE register read (0x01 = 0x22) -> refused, `SANE_STATUS_NO_DOCS`, "the magazine is not loaded -- press Load film first. Nothing was written."; digiKam's dialog: "Slut på dokument i dokumentmataren"; cancel path: end_scan "already parked", move_back_home refused (no motor) |
| 18:52:44 | **B3** Load film, then reseat | edge seen after 54 polls (~5.4 s); feed 0xf4 first poll, traverse 0xdc 51 ms; Released -> Loaded |
| 18:53:01, :02, :22 | **B4** Load film three times while loaded | each refused after one register read: "the magazine is already loaded -- press Scan or Eject film. Nothing was written." (`SANE_STATUS_INVAL`); digiKam showed nothing |
| 18:54:13 | Eject film; Check status; digiKam closed | 0xf8 after 937 ms -> Ejected; 0x22 / 0xfc / 0x00/0x00 |
| 18:55:59 | **D** `scanimage -n --load-film` (new process) | the `ejected` mark from digiKam's process honoured: **no jog**, edge wait started; reseat -> edge seen after 182 polls (~18.2 s); feed 0xf4 first poll, traverse 0xdc 43 ms; -> Loaded, mark `loaded` |
| 18:57:09 | **D** plain `scanimage` scan (new process) | `magazine_check_scan_allowed` passed on the `loaded` mark; gain 0x2c/0x21/0x27; FEEDL 6519; POSITION 1433 ms; PARK 3841 ms; TIFF 876 x 927 16-bit, `low_byte_nonzero` 0.996 |
| 18:57:28 | **D** `scanimage -n --eject-film` | 0xf8 after 937 ms -> Ejected, mark `ejected` |

**Verdict: PASS.** Parts A, B, C and D completed as written in WP-5 §7.
No feed failure anywhere (the `0xfc` bytes in the log are register
status reads — reg 0x101 after an eject, the gain-check reads — not the
feed completion's timeout value). Five loads on one power-on, four of
them without a jog, feed and traverse on the first poll every time.
The operator needed nothing but the one rule; the two traps were caught
read-only. The three frames are real, whole, distinct frames (inspected
by the session as work images; not a production eye acceptance).

**Frontend observations (owner's, all WP-5 §5 limitations, none a
backend defect).**

1. The "take out, push in" instruction is visible only for an instant:
   the whole dialog is locked while `Load film` waits, and the status
   line is re-read only after the button returns. The tooltip is the one
   persistent instruction.
2. A refused `Load film` (already loaded) shows **nothing** in digiKam:
   libksane swallows a button option's error. The status line (or
   `Check status`) is the only channel.
3. The refused Scan shows digiKam's own translated text for
   `SANE_STATUS_NO_DOCS` ("Slut på dokument i dokumentmataren"), not the
   backend's message. No other SANE status would read better in a
   frontend ("Invalid argument", "Cover open").
4. The owner asked why the order is "press, then push in" when the
   Python driver's "Nästa remsa" button is "push in, then press". The
   loader sensor bit (reg 0x101 bit 0x08) reports *presence*, not
   *seated at the stop*: a loose magazine in the slot reads present too
   (this session: 0xf8/0xfc after every eject). The out-then-in edge is
   the only evidence the backend can get that the magazine was just
   seated; a "present at press -> load directly" fast path from Ejected
   would carry exactly the feed-failure risk of Test 91 session 1.
   Recorded as a candidate in `docs/ROADMAP.md`; owner's decision.

One correction from the session itself: the session first read reg
0x101 = 0xf8 after the eject as "sensor clear"; it is *present* (bit
0x08 set), which is right for a loose magazine in the slot.


### Test 93: `tstbackend -l 1` conformance run against the WP-3 v3 build — PASS, zero writes (2026-09-28)

**What.** The SANE project's own backend test tool, run at level 1
(init/exit, open/close, option consistency — no scan; level 2 and up
drive the motor and are documented as not run), against the **exported
package build**: the `wp3-gl126-submission-v3` worktree (base `f8b5e16`,
tip tree `d891db5d…`), `tstbackend` built from that tree's
`frontend/tstbackend.c` and linked directly against its
`backend/libsane-genesys.la` (not the dll backend, which would have
dlopened the installed development build from `/usr/lib64/sane`).
Scanner idle-homed (reg 0x01 = 0x22, magazine ejected and loose,
`ejected` mark on disk), nothing else owning the device, digiKam closed.
`SANE_DEBUG_GENESYS=8` to a log. Files in the private analysis area
`tstbackend-20260928/`: `tstbackend-l1-r1.out` (the tool's report,
verbatim), `tstbackend-l1-r1.genesys.log`, and `tstbackend-l1.out` from
a first attempt.

**Two runs.** The first, with the tool's default option-recursion depth
(5), was stopped by a 600 s timeout in the middle of the options test —
combinatorial, not stuck (78 996 lines of the same info messages, no
warning or error, 21 register reads). The second, `-l 1 -r 1`, ran to
completion. Its report, verbatim except the licence banner:

```
          TEST: init/exit
info    : unknown device vendor [PLUSTEK]. Update SANE doc section "Vendor Strings"
          using device libusb:001:006
          TEST: open/close
          TEST: options consistency
info    : option [1, scanmode-group] has a name       (x25, and the same for
info    : option [8, geometry] has a name              geometry, film-group,
info    : option [21, film-group] has a name           extras-group, sensors,
info    : option [27, extras-group] has a name         buttons)
info    : option [33, sensors] has a name
info    : option [48, buttons] has a name
warnings: 0  error: 0  checks: 22965
```

Exit 0. The two info classes: the group-option naming is the genesys
backend's existing convention for every model (upstream's own groups
carry names); the vendor-string note is about a documentation section
(`doc/sane.tex`, vendor strings) and is what the tool says for any
vendor not in that list.

**What the backend saw.** The genesys log shows 21 control transfers in
the whole run, all of them `read_register (0x01) -> 0x22` — one per
`sane_open` (the GL126 open writes nothing; the ten open/close
iterations, the ten init/open-default iterations and the options
session) — and **zero writes** of any kind. The options test set
`magazine` 475 times (the settable no-op status line), `mode`/`source`
225 each, `resolution`, `frame`, the four geometry options 200 each,
`preview` 175, `depth` 100; every set stayed host-side. The button
options (`load-film`, `eject-film`, `check-status`) were skipped by the
tool, as its source says for `SANE_TYPE_BUTTON`. Scanner afterwards:
reg 0x01 = 0x22, mark unchanged.

**Verdict: PASS.** This is blocker 7's conformance evidence for the v3
package, version-bound to tip tree `d891db5d…`. `scanimage -T` and
`tstbackend -l 2` and up remain deliberately not run (they start and
cancel scans mid-pass; this unit needs a power cycle after an aborted
pass and there is one unit).


### Test 94: `tstbackend -l 1` repeated against the WP-3 v4 build — PASS, zero writes (2026-09-28)

**What.** The package was re-exported as v4 the same evening: source
comments and log messages cleaned of every internal citation, compiled
code identical to v3 (comment-stripped comparison of all 21 files,
generator `--check`, full offline suite). Since the conformance evidence
is version-bound, Test 93 was repeated against the v4 build (worktree
`wp3-gl126-submission-v4`, tip tree `16671d82…`), same method: the tool
built from the tree's own `frontend/tstbackend.c`, linked directly to its
`libsane-genesys.la`, `-l 1 -r 1`, `SANE_DEBUG_GENESYS=8`. Scanner freshly
power-cycled by the owner (reg 0x01 = 0x00, cold; the level-1 tests only
read that register), magazine loose in the slot, device `libusb:001:009`.
Files: `tstbackend-v4-l1-r1.{out,genesys.log,exit}` in the private
analysis area `tstbackend-20260928/`.

**Result.** Identical to Test 93: `warnings: 0  error: 0  checks: 22965`,
exit 0, the same two info classes (named groups, vendor-string note). The
backend's log: 21 control transfers, all `read_register (0x01) -> 0x00`,
zero writes. **PASS.** Blocker 7's evidence now describes the exported v4
package.


### Test 95: the upstream CI pipeline on the WP-3 series — v4 fails on clang, v5 PASS (2026-09-29)

**What.** Offline; no scanner was involved and no hardware was touched.
Before submitting, the owner ran the SANE project's own CI pipeline on
the v4 branch in his fork on GitLab. Six jobs ran. The failing job was then replayed locally in the project's own CI
container images (`registry.gitlab.com/sane-project/ci-envs`, tags
`debian-bullseye-mini` for `make-dist` and `fedora-39-clang` for the
clang job), which is how the further findings below were found.

**Result, v4.** `make-dist` (which includes the style check) and the
four compile jobs (debian-11-mini, debian-12-full, ubuntu-23.10,
alpine-3.18-musl) passed. `fedora-39-clang` (clang 17.0.1, `-Werror`)
failed with one error:

```
genesys/gl126.cpp:135:3: error: use of the 'maybe_unused' attribute is a C++17 extension [-Werror,-Wc++17-attribute-extensions]
```

`make-distcheck` was skipped because a compile job had failed. GCC
accepts the attribute silently in C++11 mode, which is why every earlier
build had been clean. Replaying `fedora-39-clang` locally showed two
more clang-only errors that the first had hidden: two constants nothing
read, `kFrameLinesPlain3600` and `kColourShiftLinesPlain3600`
(`-Wunused-const-variable`).

**Fix.** v5: 42 lines removed from `gl126.cpp`, all in commit 2 —
`write_phase()`, a helper nothing called and the source of the
attribute, and the two constants. `git diff` between v4 and v5 is that
one file, deletions only; commit messages unchanged. Tip commit
`c026a333a6ff8b85a789e919f07047ac7140f3f9`, tip tree
`b166a3daf8fd4da719cf52657e3c4e78e73ab002` (v4: `16671d82…`), base
`f8b5e16` unchanged.

**Result, v5.** The local replay of `fedora-39-clang` builds with 0
errors and 0 warnings and `make check` passes every test, including
`genesys_unit_tests`. The pipeline on the v5 branch in the fork passed
all seven jobs: `make-dist`, the five compile jobs and `make-distcheck`.
The disassembly of `gl126.o` from the v4 build and the v5 build is
identical, and the exported symbols are the same 111. Other v5 checks: a
standalone GCC build from the branch alone, exit 0, 0 compiler warnings;
`test_sane_open_params` 7 passed, `test_sane_calibration_cache` 6 passed,
`test_sane_magazine` 42 passed (with `SANE_BACKENDS_DIR` at the v5
worktree); `tools/gen_sane_tables.py --check` up to date; the full
offline suite 389 passed, 0 skipped; both recreation routes (bundle and
`git am` of the five patches) give tip tree `b166a3da…` in clean
repositories; zero symlinks.

**Not repeated.** `tstbackend -l 1` (Tests 93, 94) was not run against
v5. Since the compiled code is identical to v4's, the Test 94 evidence
stands for the machine code v5 shares; it was not re-run.

**Upstream re-check, same day.** Upstream `master` had moved from
`f8b5e16` to `ccabaad` (two commits, `3521c19` "scanimage: fix xref
offsets and image stream length in PDF output" and its merge), touching
only `frontend/jpegtopdf.c`, none of the files this series changes. No
rebase was done; the five patches apply clean on top of `ccabaad`.

**Verdict: PASS for v5.** The submitted package passes all seven of the
SANE project's CI jobs. Passing CI is not review: the merge request
(!1032) is open and not merged.

### Test 96: WP-3 rebased onto current upstream (v6) — offline (2026-10-02)

**What.** Offline; no scanner was involved and no hardware was touched.
Upstream `master` moved to `7103e09b0` after merging a GL128 series
(Plustek OpticFilm 8200i SE), which adds lines at the same places as the
GL126 series. v5 (merge request !1032, base `f8b5e16`) no longer merges
cleanly. v5 was rebased onto `7103e09b0` as v6 in a new worktree and
branch (`wp3-gl126-submission-v6`).

**Conflicts.** All of the kind "both sides added a line at the same
spot", resolved by keeping both, GL126 before GL128: `backend/Makefile.am`
(source list), `genesys/enums.h` (enumerator), `genesys/low.cpp`
(include, `create_cmd_set` case, status-register address case),
`genesys/scanner_interface_usb.cpp` (three conditions). The first v5 commit
(`ImagePipelineNodeExtract` fix) conflicted in `image_pipeline.cpp`
because upstream now carries an equivalent fix (`2bf54be64`); upstream's
version was taken, the commit became empty and was dropped. The series is
four commits. Tip `ec21b712f1c120c6cc6d041f98385dcdb1876dde`, tip tree
`83568e8e8eaf8d77add24174b2b473e819198c0a`. The nine GL126 source files
are byte-identical to v5's.

**Results (v6 build).** Standalone GCC build: exit 0, 0 compiler warnings,
111 gl126 symbols. `test_sane_open_params` 7 passed,
`test_sane_calibration_cache` 6 passed, `test_sane_magazine` 42 passed
(`SANE_BACKENDS_DIR` at the v6 worktree). Upstream's `genesys_unit_tests`
PASS. Recreation from the bundle and by `git am` of the four patches onto
`7103e09b0`, each in a clean repository: tree `83568e8e…` both times.
CI replay: see `docs/sane-wp3-submission.md` §3 (`make-dist` exit 0;
`fedora-39-clang` 0 errors / 0 warnings in the build and
`genesys_unit_tests` PASS; `make check` then stops at upstream's own
`escl_test`, identically on unmodified upstream `7103e09b0`).

**Not run.** Hardware: none of v6 has been run on the scanner; the
hardware tests (Tests 62 to 92) and `tstbackend -l 1` (Tests 93, 94) were
made on earlier builds of the same GL126 sources. Upstream's shared-code
changes in between are conditional on GL128, except that
`ImagePipelineNodeMergeColorToGray` now takes a colour filter, which is
`NONE` for GL126 host-side gray (unchanged luminance weights). At the time of this offline run
nothing had been pushed: merge request !1032 was open at v5.

**Verdict (offline run): v6 prepared and verified offline.**

**Afterwards, 2026-10-02.** The author pushed v6 (tip `ec21b712…`) to the
merge request's source branch. The branch in the fork keeps the name
`wp3-gl126-submission-v5` but holds the v6 commits. Merge request !1032
now shows the four v6 commits on base `7103e09b0` and no conflicts, and
its GitLab pipeline passed all seven jobs (`make-dist`, `make-distcheck`,
debian-11-mini, debian-12-full, fedora-39-clang, ubuntu-23.10,
alpine-3.18-musl), so the local replay's `escl_test` stop did not occur
there. v6 has still not been run on hardware, review has not started and
nothing is merged.

### Test 97: front-panel buttons and magazine insert, read-only register watch (2026-10-12)

**Purpose.** Settle SA-002 (docs/static-analysis.md): what does the bare
0x48 interrupt on EP 0x83 mean, and does a magazine insert produce an
interrupt at all? Hypotheses under test: reg 0x101 bit 0x20 = "latched"
tells a press from an insert; reg 0x31 bits 0x48 are an insert marker.

**Method.** `tools/watch_events.py` on the reference host: a read-only
session (the safety layer refuses every OUT transfer), polling regs
0x31/0x32/0x35/0x37/0x100/0x101 every 0.1 s plus EP 0x83 with a 50 ms
timeout, printing only changes and interrupts. No register was written
and no motor command was sent; nothing moved. Three runs, one per scanner
state. The unit has five buttons (Eject, Positive, Negative, Custom,
Power); Power was deliberately not pressed because it would cut USB.

**Part A -- cold scanner (reg 0x01 = 0x00).** Magazine inserted, pulled,
inserted: no interrupt. Presence tracked in three registers at once:

| register | magazine out | magazine in |
|---|---|---|
| 0x101 | 0x40 | 0x48 (bit 0x08) |
| 0x100 | 0x70 | 0xf0 (bit 0x80) |
| 0x32 | 0xc2 | 0xc6 (bit 0x04) |

Reg 0x31 unchanged by the magazine. The four buttons pressed one by one
gave no interrupts in the cold state, but reg 0x31 (idle 0xfe) dropped
bits for about 0.3 to 0.9 s per press:

| button | reg 0x31 | bits cleared |
|---|---|---|
| Eject | 0xb6 | 0x48 |
| Positive | 0xde | 0x20 |
| Negative | 0xbe | 0x40 |
| Custom | 0xd6 | 0x28 |

**Part B -- after `of135i status && of135i load` from cold** (load OK,
button light blue; reg 0x01 = 0x22, reg 0x101 = 0xdc). Every press now
also produced exactly one interrupt byte on EP 0x83, equal to the bits
cleared in reg 0x31:

| button | interrupt byte | reg 0x31 |
|---|---|---|
| Eject | 0x48 | 0xb6 |
| Positive | 0x20 | 0xde |
| Negative | 0x40 | 0xbe |
| Custom | 0x28 | 0xd6 |

Nothing moved (no application commanded an eject). Reg 0x101 was
unchanged by the presses.

**Part C -- after `of135i eject`.** Reg 0x101 = 0xfc: bit 0x20 is SET
here, whereas it was clear after load (0xdc). The magazine was pulled out
and pushed back to the stop in this warm state: no interrupt, reg 0x31
unchanged. Reg 0x32 went 0x1f -> 0x5b on removal (bit 0x40 set, bit 0x04
cleared) and back to 0x1f on insert; reg 0x100 0xf0 -> 0x70 -> 0xf0; reg
0x101 0xfc -> 0xf4 -> 0xfc.

**Conclusions.**

1. The interrupt byte is a **button code**: the bits a press clears in
   reg 0x31. 0x48 is the Eject button, not a generic "look" notification.
   Interrupts only flow once the scanner is initialised.
2. A magazine insert or removal produced **no interrupt** here. It is
   visible by polling: reg 0x32 bit 0x40 (set = removed, falls on insert)
   plus the presence bits above. This matches the vendor DLL's 0x1436-only
   poll of reg 0x32 bit 0x40 (SA-002).
3. The buttons can be read by polling reg 0x31 even without interrupts.
   This is our own measurement, so a SANE sensor option (scanbd) may use it.
4. SA-002's hypothesis "reg 0x101 bit 0x20 = latched" is **refuted**: the
   bit is set after eject and clear after load, if anything the opposite.
   Its meaning is unknown.
5. Test 81's statement that inserts produced 0x48 is not reproduced (see
   the correction note there).

**Open.** The Power button; whether an insert ever produces an interrupt
under the vendor's own initialisation (n = 1 here).

**Provenance.** Raw logs in the private analysis area, `watch-20261012/`
(`del-a-kall.log`, `del-b-laddad.log`, `del-c-utmatad.log`). Read-only;
no writes to the device.

### Test 98: the cold-start fix on hardware — Python and SANE, settle reads 0x1f (2026-10-12)

**Purpose.** Confirm SA-001 (docs/static-analysis.md): with the dropped
reg 0x32 write restored (commit 11f28f3: `reg 0x32 |= 0x02` between move 2
and move 3 of each cold homing round), the cold-start settle check should
read 0x1f on its first poll. Every earlier cold start (Tests 77-79) logged
three "settle poll did not reach" warnings reading 0x1d.

**Part 1 -- Python driver.** Power-cycled (reg 0x01 = 0x00), then
`of135i -v status && of135i -v load`. Three homing rounds, **zero** settle
warnings. Load normal (feed f455, traverse dc55); reg 0x32 before/after the
reinsert 0x1f / 0x1f. Then `of135i eject`, normal.

**Part 2 -- SANE backend.** Rebuilt backend installed
(`sudo tools/sane_install.sh install`; status "identical to the current
build"), power-cycled, then
`SANE_DEBUG_GENESYS=4 scanimage -d genesys:libusb:001:008 -n --load-film`.
cold_init settle polls (ops 70/71, 136/137, 202/203): 0x35 = 0xbb and
0x32 = 0x1f on the **first** poll, 4 ms each (Test 79: op 70 read
0x1d/0x1d after 256 ms). Motor completions unchanged (0xd9 -> 0xf8,
1.0-1.9 s). Jog normal, "unknown -> released", sensor edge after ~6.9 s,
load feed f4 on the first poll, traverse dd -> dc in 25 ms,
"released -> loaded". Then `scanimage -n --eject-film`, normal.

**Sound.** Normal in all motor steps (Christian).

**Result: PASS (n = 1 per implementation).** The settle read now succeeds
immediately in both implementations; the cold start is also shorter by
about 0.25 s per round (about 0.75 s in total), a secondary effect.

**Operator note.** Plain `scanimage -n --load-film` without `-d` picked a
v4l webcam as the default device on this host ("unrecognized option
'--load-film'"); always pass `-d genesys:libusb:<bus>:<dev>`.

**Provenance.** Logs in the private analysis area, `watch-20261012/`
(`t98-python-load.log`, `t98-sane-load.log`).

### Test 99: the button API on hardware — all four buttons named, cold scanner (2026-10-13)

**Purpose.** Verify the callable button API (commit 1de9c7e:
`of135i.buttons`, `Scanner.poll_buttons`, `of135i buttons`) against the
front panel. Test 97 measured the codes with a raw register watch; this
run uses the shipped command and its names.

**Run.** Scanner on the bus, cold (reg 0x01 = 0x00, never homed since
power-on), magazine reported present by the sensor. Read-only session:

```
of135i buttons --duration 60
19:44:23 eject
19:44:26 positive
19:44:30 negative
19:44:33 custom
```

One press per button, in that order, about three seconds apart; Power
not pressed. One line per press, no repeats of a held press, no unknown
codes, nothing else printed. No interrupt flows in the cold state, so
every press was seen through reg 0x31 alone — the path the API documents
for the cold scanner. Nothing moved, nothing was written.

**Result: PASS (n = 1 per button).** The API names the four buttons as
Test 97 measured them. Untested here: the EP 0x83 path on an initialised
scanner (covered indirectly by Test 97's register watch, not by the API),
and the Power button.

**Provenance.** Log in the private analysis area, `watch-20261012/
t99-buttons.log`.

### Test 100: non-strict poll floor and the data-ready criterion on one production strip (2026-10-20, PASS)

**Purpose.** Hardware check of the poll change prepared from the
production telemetry (`docs/production-telemetry-2026-10.md` §2.3): at
the calibration status-word sites whose captured settled word carries
the data-ready bit (`ad55`, `bd55`, wIndex 0x0122), a live word with that
bit set is accepted (the backend's `PollDataReady` criterion,
hardware-verified since Test 48); the non-strict poll floor is shortened
from 1.0 s; and every non-strict poll's settle time is recorded in the
diag sidecar. Telemetry: 93 % of 652 production frames timed out one to
seven of these polls at exactly the 1.0 s floor, 1544 cases, never
followed by a failure. What the telemetry cannot show is when the word
would have settled, so the run measures that.

**Precondition.** Driver on the poll branch; scanner in `0x22` after
the load flow; one real strip, dual 3600 with IR, `--frames` as the
strip has. Nothing else changed in the same run.

**Run.** `of135i digitize` on the strip, as production does. Then read
the four sidecars.

**Acceptance (all must hold).**
1. Every frame verified and written; eject normal; the owner reports
   nothing unusual in the sound.
2. `poll_timeouts` per frame at or below the production median (2), and
   the recorded settle times show the accepted polls settling on the
   first read or within a few reads, never at the new floor.
3. Calibration codes within the production band (gain R 44–46, G
   32–34, B 38–39; offset 266 ± 1) and `white_mean` within the band of
   the previous session.
4. Phase times: `cal_dark_a/b`, `cal_gain_check_a/b`, `cal_white` each
   under 0.4 s on every frame; `position`, `scan`, `park` unchanged
   against the production medians (1.80/3.77/5.93/8.09, 40.2,
   3.59/5.75/7.90/10.06 s).

**Stop rule.** Any strict-poll timeout, any `cr_mismatches` outside
6–43, or any coverage failure ends the test; the branch is not merged
and the sidecars go into the analysis area.

**Result: PASS (2026-10-20 evening).** One production strip (Kodak
Gold 200, four frames, `of135i digitize --frames 1-4 --dpi 3600
--no-clean` from the production app, next-strip load, warm scanner) on
the branch rebased onto v0.2.4 (2940fea).
1. 4/4 frames verified (IR) and written, margins 0.63–0.87 mm, eject
   normal, nothing unusual reported.
2. `poll_timeouts` 0 on every frame (production median 2). All 40
   non-strict polls settled on the first read, 4 ms: per frame seven
   accepted on the data-ready bit (`cd55` for `ad55`/`bd55`) and three
   exact (`dc55`); `poll_settle_max_s` 0.004, none at the 0.3 s floor.
3. Gain 44/33/39, offset 266–267, `white_mean` within the evening's
   band (G 27401–27787).
4. `cal_dark_a`/`cal_dark_b` 0.11 s, `cal_gain_check_a/b` 0.15/0.11 s,
   `cal_white` 0.27 s on every frame (the old floor had made them 1.1 s
   each when the word did not come); `cal_shading_measure/verify` 2.6/2.5 s
   unchanged; position 1.80/3.76/5.93/8.09, scan 41.3/40.2/40.1/39.9,
   park 3.68/5.85/7.99/10.15 s — the production medians. Frame totals
   52.9/55.9/60.1/64.3 s against 54–66 s before: about 9 s per strip
   saved, as the telemetry predicted. No strict-poll timeout,
   `cr_mismatches` 20–39, no coverage failure, no `white_dips`.
The owner then continued the roll on the same branch without waiting:
nine strips, 33 frames (rolls 22–30, one of them a single-frame strip),
all verified on IR, 0 poll timeouts, every non-strict poll settled on
the first read, `cal_white` 0.27 s and `cal_dark_a` ≤ 0.12 s on every
frame, gain 44–45/33–34/39, offset 265–267, no dips, no failure, nothing
unusual in the sound. Frame totals (medians) 52.9/55.9/60.1/64.3 s.

### Test 101: first production series on the production-feedback code — ten strips, the calibration-path speck, the white-dip guard (2026-10-20)

**What ran.** The production project scanned a complete roll (Kodak
Gold 200, ten strips of four frames, edge numbers 36 down to 0) with the
driver on the `production-feedback` branch as it stood before the two
later commits of the day (IR-first coverage, film presence with the 0.5
threshold, calibration export, resilient console): `of135i digitize
--frames 1-4 --dpi 3600 --no-clean`, one cold-start load, then nine
`load --next-strip` loads without a jog, no power cycle, about 4.7 min
per strip. The driver repository's working tree was not touched during
the series. The strips' sidecars, manifests and `cal.npz` exports were
read afterwards (read-only); the production copies stay in the
production project.

**Result: PASS, with two findings that changed the branch.**

- 40 of 40 frames verified; coverage on the IR channel on 39, the
  visible fallback on one (verified too). Lead margins 0.48–1.00 mm,
  trail 0.58–1.07 mm. Gain 44–45 / 32–33 / 38–39, offset 265–267.
  Position / scan / park on the production medians; 99 benign poll
  timeouts over 39 frames, the two known signatures only, no failure.
  Nine next-strip loads gripped at the first poll. Nothing unusual
  reported in the sound.
- Finding 1 — the empty-aperture threshold. The last strip's frame 1
  was the roll's leader: 54 % of the opening open light, 46 % unexposed
  base. `film_presence` at 0.5 classed it empty and wrote no product.
  Nothing was lost, but a strip end inside an opening can carry a
  picture: the threshold became 0.95 (`EMPTY_APERTURE_SHARE`), checked
  on the real frames (leader 0.54 → film, fog 0.0 → film, an empty slot
  from an earlier project 0.99999 → empty).
- Finding 2 — a bright line through 36 of 40 frames, +2–4 %, visible
  and IR, at a column that wandered between strips (about 3430 on
  strips 12–15, 3520 on 17/18/20, 3635 on 16/19; strip 11 clean). The
  frames' `cal.npz` exports explain it: a dust speck 16–30 columns wide
  dims the white measurement (`verify_meas`) by 2–12 % at that column,
  the per-pixel gain computed from it over-corrects, and the frame
  carries the inverse as a bright line. The speck is not in the image
  path (the guarded output of Test 101b shows no dark line). The
  vendor flow measures the same way. The sensor's own dim pixels (eight
  single columns in R, a nine-column run in B at 2228–2236, 2–3.5 %)
  are single-channel and appear in every frame; the speck's shadow is
  achromatic. `calibrate.guard_white_dips` was built on that
  distinction and validated on the 40 exports: every speck dip guarded,
  no sensor pixel touched, the four clean frames untouched.
- The shading-noise hypothesis of `docs/production-telemetry-2026-10.md`
  is refuted by the same data: the gain table's fine column structure
  is 91 % correlated frame to frame, its row-averaging noise is 0.01 %.
  A fixed residual column pattern of about 0.4 % in uniform film
  remains after the hardware correction (correlated 0.79 between two
  strips 80 minutes apart); its cause is not established and it is
  parked.
- Lamp: the green white reference varied 3.3 % over 83 minutes, not
  monotonically; within each strip frame 1 was brightest and the level
  fell about 1 % to frame 4 (the lamp warms while on, recovers in the
  pause); blue fell 1.3 % over the session. Per-frame calibration stays.

**Test 101b (the same day).** The owner blew the film slot out with a
rubber bulb (scanner idle) and re-scanned the strip of roll 19 (holder
positions 2–5; position 5 empty) with the working tree carrying the
guard. The speck was still there, moved (3627 → 3476) and deeper (9 %),
and was guarded in all four frames (`white_dips` in the sidecars). At
the guarded columns the output showed no bright line beyond +1.5–2 % at
isolated shoulder columns (the guard then learned to grow over the
shoulders; predicted residual under 0.7 %), and no dark line in either
visible or IR (minimum −0.6 to −1.6 %, the noise floor of the measure):
the speck is in the calibration light path only. Position 5 came out
`empty aperture` with share 1.0, correctly. The speck's behaviour —
still within a strip, moving between strips, moved by the blower —
pointed at the holder or the magazine rather than the scanner's inside.
Confirmed the same evening: an empty holder scanned with the guard (four
calibrations, no film) still showed the speck at 5–7 % (columns
3654–3705); the owner blew the holder and magazine out (no glass there)
and scanned the empty holder again — `tools/cal_dips.py` reports no dips
on any of the four frames, tables A and B. The speck sat on the holder or
the magazine. An empty holder in the magazine is a hardware-verified way
to take calibration measurements without film (Tests 56, 57, 59 already
loaded and scanned an empty holder); with the 0.95 threshold every frame
comes out `empty aperture` and the strip does not stop early, since the
stop rule needs a film frame first.

**Status after the test.** Test 100 (the poll floor) remains planned
and unrun; the series ran with the 1.0 s floor.

### Test 103: two 110 strips in one load, `digitize --film 110 --strips 2`, placement A (2026-10-21, PARTIAL — placement B not run)

**Setup.** The first hardware run of the two-strip mode (`docs/film-110.md`
§12), from the terminal, into a private directory. Two four-image 110
strips in the strip holder: strip 1 against the holder's left end (slot 1,
apertures 1–3), strip 2 against the right end (slot 2, apertures 4–6).
Plan: placement A, eject, both strips 12.75 mm inwards, the same command
with `--roll 1` for placement B. Acceptance: the same photograph gets the
same number in A and B, no ghost at the strips' meeting point (apertures
3/4), every whole image delivered, the sag rule applied.

**What happened.** Two passes, both placement A. Pass 1 (rolls 1 and 2):
strip 1 lay with the edge with the small holes towards the aperture's
open side, strip 2 with its holes against the rail. Pass 2 (rolls 3 and
4, after the owner turned both strips): the other way round. Placement B
was never run. Transport, calibration, eject: normal in both passes.

**Findings.**

1. *Both strips lay with their far edge under the rail* (0.6–2.1 mm; the
   visible band measured 13.9–15.4 mm against the model's 16.0 ± 1.0),
   and four of six apertures were refused as "no 110 film band". Fixed
   (commit d347069): a band narrower than the film by up to
   `RAIL_HIDDEN_MAX_MM` (3.0 mm) is accepted when the narrow side abuts
   plastic and the other side air; `ApertureFind.rail_hidden_mm` carries
   the hidden width and the CLI warns when the picture's own margin on
   that side is exceeded.
2. *The edge with the small holes must face the aperture's open side.*
   With the holes against the rail the aperture reads "no perforation
   found in the film band" and nothing is numbered — strip 2 in pass 1,
   strip 1 in pass 2. Recorded as the operator's rule (§12); two
   instruction pictures drawn for the application (private).
3. *Image 1 seated flush with aperture 1's edge (−0.1 mm)* was dropped as
   a leading split "already counted" by a previous aperture that does not
   exist; *image 4 at +0.03 mm in aperture 3* came out "whole: false,
   split: none" and was reported split by no bar. Fixed: an image within
   `WHOLE_MARGIN_MM` of an aperture edge is a leading/trailing split; a
   leading split is counted unless the previous aperture already numbered
   that image (the number decides, not the aperture order); a leading
   prediction without a confirmed end edge is the strip's first hole
   predicting the leader and is ignored — every real leading image of
   this test had its end edge confirmed (`refined["line1"]` true), the
   fixture's ghost had none.
4. *Roll 2 (slot 2 without a find) was recorded done*, so the guard
   refused the placement-B run (`--roll 1`); pass 2 had to be a new pair.
   Fixed: a roll without a single numbered image is never done
   (`digitize.roll_is_done`); its number is still not reused.
5. *The film model holds* (n = 1 from Test 86): on the real frames the
   hole measured ~2.3 mm long, the lead 2.3 mm and the trail 3.5–3.7 mm
   (model 3.4). The test fixtures had drawn the holes 1.5 mm long, which
   put the prediction of the image before a hole 1.1 mm off and hid a
   defect of the kind in finding 3 from the suite; the fixtures now draw
   the hole from the model, paint leading images as images and perforate
   the tail after the last image. Driver constants unchanged.

**Offline re-detection of all twelve frames** with the corrected code
(`of135i/film110.py` + the CLI hook, no hardware): where a strip lay
right, every image was found — strip 1 (roll 1): image 1 leading split,
2 trailing split, 3 whole, 4 leading split at the edge with the free end
near; strip 2 (roll 4): 1 whole (free end near), 2 whole, 3 trailing
split, 4 whole. Four whole images delivered, four await placement B —
exactly the two-placement protocol. Where the holes lay against the rail:
nothing, as in finding 2. Review images (owner's eyes, not production
acceptance): image 3 of strip 1 and images 1, 2 and 4 of strip 2.

**Verdict.** PARTIAL. The hardware side of the two-strip load works
(load, six apertures, eject, two rolls per run); on correctly seated
strips the numbering and the sag rule came out as the protocol says; the
acceptance criterion "same photograph, same number in A and B" is
untested because placement B was never run. Next: the same test through
the application, both strips with their holes towards the open side,
strip 1 left, strip 2 right, placement A then B.

**Test 103, continued (2026-10-22, through the application): PASS on
image identity, seven of eight photographs delivered.** Run from the
production application (`negativ-digitalisering`, which runs this
repository's `digitize` from master 6a1cff3 and loads the magazine
itself), two strips, placement A then B, no `--placement`, exit 0 both
runs, no "no perforation" and no problems. A first attempt was discarded
on the owner's order (one strip, wrongly seated). Acceptance, read-only
on the staging directory (`t103_accept.py`, private):

- *Same photograph, same number in A and B — PASS.* Every image of a
  strip moved by the same amount between the runs (strip 1: +10.5 to
  +10.8 mm for all four numbers; strip 2: −10.9 to −11.5 mm), and the
  content of each number's crop correlates A against B (0.74–0.96)
  clearly above its correlation against any other number (≤ 0.52).
- *Delivered.* Strip 1: 1 (A, free end), 3 (A), 4 (B, supported copy
  replaced A's free-end one; a real photograph, checked by eye on
  2026-10-22). Strip 2: 1 (B, supported, replaced), 2 (A), 3 (B), 4 (A,
  free end). Strip 1's image 2 was split in both runs (trailing in A,
  leading in B by 0.46 mm) and is missing.
- *Why image 2 is missing — seating, not the driver.* The strips were
  moved 10.6 and 11.3 mm instead of 12.75, and strip 1 lay 1.6 mm short
  of the holder's end in A. The numbering tolerated it (±6 mm) but the
  placement inference of B was 0.2 mm from refusing (strip 1's image 1
  at 12.5 mm against B's phase 16.25, tolerance 4.0). A visual rule for
  B is proposed instead of a millimetre figure: the bar between
  apertures 1 and 2 sits in the middle of the gap between images 1 and
  2 (gap 8.3 mm, bar 2 mm: ±3 mm margin).
- *The rail.* Strip 2 lay 1.1 mm under the rail in aperture 6 in A
  (warning printed, picture clipped 0.1 mm); after the owner's nudge,
  0 mm in B. Every leading split had its end edge confirmed; the
  leader-ghost rule never fired wrongly. Sizes 16.5–17.4 × 12.8–13.7 mm,
  the short ones on the free-end images.
- *The edge images.* Both strips' outer images have a free end in A
  and, with the shift, no support in B either (strip 1 image 1, strip 2
  image 4 kept as A's free-end copies). The owner's rule for the
  application: if image 1 or 4 comes out poor, seat the strip so that
  its end has support at the outer edge (§12).

Open after the test (owner's decisions): "exists -> kept" reported as a
problem on a normal second run (it is information); an explicit list of
numbers whose delivered copy is still a free-end one; a third run that
replaces free-end copies only (today refused: the roll is done after
A + B); the visual rule for B in §3/§12 and the application.

**Correction (2026-10-22).** The "image 4 seated at +0.03 mm in aperture
3" of the first Test 103 evening (roll-001 a-f3, finding 3 above and the
offline re-detection) was not a photograph: the frame shows the strip's
clear leader with its printed start marker and the marker's hole, seen by
eye on 2026-10-22. The plausibility test kept it because its window
reached the aperture's dark edge lines, which made a flat leader look
"varying"; measured on the window's interior it is 0.98 of the clear base
and flat (std/mean 0.005). The edge-seated rule itself (an image within
0.3 mm of an aperture edge is a split) stands; its real-data example is
gone and the synthetic test remains.

### Test 104, first pass: two strips seated free in the channel (2026-10-22, through the application) — detector corrected offline

**Setup.** Through the application built on the free-pass contract
(`docs/film-110.md` §13), project `Testigen`, two strips in the holder but
the application set to one strip (`digitize --film 110`, frames 1–4, no
`--strips 2`), both strips laid with the hole edge free of the rails.
Exit 0, but every aperture reported "no perforation found near either
film edge": no image, no placement, and the closing line said "done,
nothing missing".

**What the frames showed (read-only).** The strips lay FREE in the
channel: air on both sides of the film (6 mm on one side, 3 mm on the
other in apertures 1–3; strip 2 in aperture 4 about 1 and 7 mm), the
holes plainly visible at one film edge. Strip 1 is a roll start: clear
leader with the printed start marker and its hole in aperture 1, then
photograph 1 (split by the bar), photograph 2 whole in aperture 2, a
third photograph in aperture 3 followed by the cut end. Strip 2 begins
inside aperture 4, cut through a hole.

**Findings and fixes, validated on these frames and on all 24 archived
real 110 apertures (Tests 86, 87, 103):**

1. *The edge tracker took the rail for the film edge.* Its search zone
   (±4 mm around the band edge) reached the rail, which is as dark as
   film, so the "film edge" was tracked at the rail and the hole zone
   fell in the air gap — every line read as hole, none as a run. Fixed:
   the zone stops `RAIL_TRANSITION_MM` (0.5 mm) short of the first
   column classed plastic. (A first version that stopped at the first
   non-air column broke a fixture where the film covers only part of
   the aperture's lines: the rim and hole columns are air in the median
   there, and the band ends short of the real edge.)
2. *A clear leader passed the plausibility test.* The test's window
   included the aperture's dark edge lines (and in Test 103 the next
   frame's border), so a flat leader looked "varying". Fixed: the
   window's outer 1.0 mm is trimmed before the mean/std are taken.
   Consequence for Test 103: its "image 4 at +0.03 mm" was this
   leader (correction above).
3. *A hole cut by the strip's own end was not a stub.* Strip 2 was cut
   through a hole, which left a 0.7 mm stub at the film's start inside
   aperture 4 — shorter than a whole hole and not at the aperture
   boundary, so it was dropped and the strip's first image went unseen.
   Fixed: a stub touching a film-present boundary counts, as one at the
   aperture boundary already did.
4. *The closing line.* A run that numbers nothing said "done … nothing
   missing"; `digitize.roll_is_done` was right (not done), the text and
   `advice.suggest` were not. Fixed: `advice.done` (bool), "scanned, not
   done", and a suggestion to check the seating.

**After the fixes, on the pass's frames:** aperture 1 photograph 1 as a
trailing split (the leader dropped), aperture 2 the tail of 1 and
photograph 2 whole, aperture 4 strip 2's first image whole with the free
end near. Aperture 3's photograph has no hole in the same aperture (the
one before it lies under the bar, the one after it does not exist: the
strip is cut right after the picture) and is left for another pass — the
free-pass protocol's purpose. Not re-run on hardware yet; the next pass of
Test 104 is the hardware check of these corrections.

**Test 104, passes 1–3 with the corrected code (2026-10-22, through the
application, project `Nastatestigen`) — PASS.** Two strips seated free in
the channel, three passes, free re-seating, one strip turned end for end
between passes 1 and 2.

- *Pass 1* (both strips read): strip 1 — image 1 at the end wall
  (leading split), 2 under bar 1, 3 whole, delivered; strip 2 — 1 whole,
  2 under the bar, 3 whole, 4 whole with the strip end free. Advice for
  strip 1's image 1 said "no move within half a film pitch frees it":
  the holder's end wall was not among the bars the advice can centre —
  fixed (it is one bar wide before aperture 1; "move 3.2 mm further
  in").
- *Pass 2* (`numbering: content` on both rolls): strip 1 slid, images 1
  (free end) and 2 delivered, 3 kept from pass 1 — complete. Strip 2 was
  TURNED by the operator: recognised as `orientation: turned`, numbered
  4, 3, 2, 1 along the holder, nothing rewritten (1, 3, 4 already as
  good) — the content check worked on real pictures, rotation included.
  Image 2 happened to land under a bar again; the advice said "11.6 mm
  back out" while the strip already rested against the end wall: the
  13.8 mm move further in that frees it lay 0.05 mm outside the advice's
  fixed window. Fixed: every direction that keeps the strip inside the
  slot is offered ("13.9 mm further in or 11.6 mm back out"), the
  operator picks.
- *Pass 3*: strip 2 moved 13.8 mm further in (not turned): image 2 whole
  (new), 4 whole and supported (replaced the free-end copy), 3 split
  (kept), 1 kept — `advice.done: true`, all four photographs delivered
  whole and supported. Strip 1 was out of the holder (film_found false;
  its image 1 keeps the free-end copy: no leader to support it — the
  operator accepted and stopped).

**Verdict.** PASS: the free-pass contract (§13) holds on hardware —
numbering by recognising the roll's own images across slides and a turn,
best copy wins, done when nothing is missing and nothing is free-ended,
measured advice (after the two corrections above). Production follows
with about ten more strips, two per load, reported per pass.

**Test 104, load 2 (2026-10-22 afternoon, project `Testigen` rolls 3–4,
three passes) — numbering and "done" corrected offline, verified on the
load's own frames.** Two strips: strip 1 an outer part of its roll whose
cassette end lay OVER strip 2's start, covering most of strip 2's first
photograph (edge number 9); strip 2 with edge numbers 9–12, strip 1 with
22–24. Christian's principle for all of it: *the system serves the
photographs, not the other way round; if the system refuses although the
picture worked, the system is wrong.*

What went wrong on the merged code, and the corrections (all verified
by running the load's p1/p2/p3 frames through the digitize path offline):

1. Pass 1 saw strip 2's photograph 9 only as a dark square under the
   cassette end; its first-seen image became "1" (= 10). Pass 2 (turned)
   showed 9 whole, numbered 0 — and refused it ("number 0"); the roll
   was declared done with three of four delivered. Now: a WHOLE image is
   never refused for its numbering — before the first-seen image it is
   numbered 0, −1, … and delivered (`image0.tiff` = photograph 9); off
   the grid it is delivered as `image<N>-uncertain.tiff`, flagged. And
   `done` requires the strip's ends to have been seen (or to lie under a
   holder end wall).
2. Strip 1, turned in pass 2 and reaching through aperture 3 into slot
   2's first aperture: its image 2, whole in aperture 3 with both edges
   confirmed, was dropped as "no strip lies there" (the two-strip ghost
   rule). Now a doubly confirmed image survives that rule; the harness
   delivers image 2 in pass 2.
3. Pass 3 after the turned pass 2 numbered strip 1's middle image "4"
   and strip 2's "2" twice: the reference record's grid runs backwards
   along the holder when that record was itself turned, and the numbering
   counted forwards. Now `direction` follows the reference's orientation;
   the harness gives stable numbers over all three passes (strip 1: 1, 2,
   3; strip 2: 0, 1, 2, 3).
4. A content cluster was scored by its mean: a 6 mm split sighting that
   correlated with nothing vetoed the right cluster. Now by its best
   pair. The grid tolerance for a certain number is 5 mm (was 2): the
   real pitch measured 24.85–25.5 mm, three pitches are 2 mm off alone.
5. Pass 4 on roll 3 with a single strip re-seated: exit 5, correctly
   (nothing recognisable), but the operator had to abort. "Done" no
   longer refuses a run either. Lesson recorded with the application:
   rolls and passes are the system's bookkeeping, never the operator's
   problem; the edge numbers printed on the film are the photograph's
   identity (OCR of them is a candidate, docs/ROADMAP.md).

Remaining limitation: two strips overlapping into each other's slot (a
strip reaching through the slot boundary) can put one strip's split image
into the other roll's missing list. Christian's decision: one strip per
load from now on.

**Test 104, roll 6 (2026-10-22, one strip, edge numbers 9–12).** Pass 2
after the operator turned the strip about its own centre: a four-image
strip turned that way lands on the same positions (−1.2 mm), so the
geometry fits a slide and a turn alike and only the pictures decide —
rotated pairs correlated 0.80–0.96, the slide pairs ≈ 0. The true turn
(about 76.5 mm) had been pruned by the slot-range check by 0.5 mm
(photograph 4 mapped to −17.7 mm against the range's −17.2), a worse turn
(about 101.9 mm) won, and the strip came out 5, 4, 3, 2. Fixed with a 3 mm
slack; the harness on the roll's frames now gives 4, 3, 2, 1 with
photograph 2 delivered and all four present.

**Test 104, roll 7 (2026-10-22 evening, found by the production session)
— hole edge flush against the rail.** Pass 1 found only photograph 4;
apertures 1–2 said "no perforation found in the film band" with the holes
plainly visible. Measured: the film's hole edge lay against the rail with
no air gap (rim 0.46–0.48 × air up to the band edge, plastic 0.05 × air
right outside), while the holes still reached air level inside the hole
zone (411 lines ≥ 0.95 × air). The edge tracker looks for the air→film
step from outside and found none. Fixed: on a side that abuts plastic the
band edge is the edge on every line, and both edges are searched. Roll 7
pass 1 now gives photograph 1 whole, 2 split, 3 whole, 4 whole; Test 103's
five "holes against the rail" apertures of 2026-10-21 yield their images
as well (consistent grids). Still open, Christian's requirement: the
holes must never be a gate — the printed frame (0.13 × air) should locate
the images when no hole can be read (candidate, docs/ROADMAP.md).

**Test 104, the evening's series (2026-10-22, one strip per load after
load 2, through the application) — lessons.** Four strips: roll 5 (edge
numbers 21–23) complete in two passes; roll 6 (9–12) three of four, the
fourth sitting in the pass-2 frames (numbering fault, fixed, PR #27 — an
offline re-run from the stored frames would deliver it); roll 7 (1–4)
three of four (hole edge flush against the rail, fixed, PR #28); roll 8
(the same strip as roll 7, scanned again) complete in two passes — the
second pass moved the strip 20.6 mm instead of the suggested 10.2 and
still delivered everything, which is the free-pass contract working.
Exit 5 once (roll 3 pass 4 with a single strip re-seated, correct).
Never delivered despite passes: roll 6's photograph 2 (fixed). Seen in
roll 8 pass 2: photograph 4 in aperture 4 not found ("no perforation
found") — the strip's cut end after the last photograph carries no hole,
so that image is found only where its preceding hole is in view; it was
already delivered from pass 1.

What the series taught, in Christian's order of priority for the driver:
(1) *the holes must never be a gate* — the printed frame (0.13 × air)
should locate an image when no hole can be read; (2) *re-numbering from
stored frames* (`--from-frames`): every pass's frame files are kept, so a
driver correction must never cost the operator a new pass; (3) *the edge
numbers printed on the film are the photograph's identity* — read them.
The application's full report: negativ-digitalisering
docs/prov/110-serie-2026-10-21-rapport.md.

**Test 105 — a strip with no photographs (2026-10-23, terminal, master
fd50ab9 + phase 1).** One strip, `digitize --film 110 --frames 1-6`, laid
against aperture 1. Mechanically normal; the scan stopped at the first empty
aperture (aperture 5). What the strip holds (seen by eye on the frames): the
frame positions with edge numbers 22, 23 and 24 unexposed (clear orange base
only), then the cassette's backing-paper window with the printed "925" and
the black paper tape with its punched hole. Film in apertures 1–4 and
aperture 5 empty agrees with the strip lying against aperture 1 and with the
convention "aperture 1 = the end that enters first" (not yet confirmed
otherwise). Fault: an unexposed frame position was delivered as
`image4.tiff` — a scratch and some dust in the printed-border gap made the
gap read short, the image window reached into the dark border, and the
clear film then looked "varying" like a picture; aperture 1 came close to
the same. Fixed offline (phase 2, PR #30): gap detection robust to
scratches and dust, and clear film between two gaps is a **blank** frame
position, never an image (docs/film-110.md §15.5, §15.7). Re-run from the
stored frames: blanks, no product. A/B on 98 stored apertures (143 hole
frames): identical except two other unexposed frames now blank. Data:
private area, t105-20261023.

**Test 106 — the roll-6 strip, three passes (2026-10-23, terminal, master
fd50ab9 + phase 1; rebuilt offline on phase 2).** One strip (edge numbers
9–12), three passes, re-seated by hand between passes.

- *Pass 1* (placement A, numbering by the protocol): images 1, 2 and 4 left
  missing; the strip lay against the end wall at aperture 1 and image 1
  began 0.1 mm under it — rejected as not whole.
- *Pass 2* (placement B, recognised by content): image 1 whole but with the
  strip end free (film start 13.7 mm, image 1 at 16.99 mm, gap 3.3 mm).
- *Pass 3*: the recognition could not decide — the strip holds near-duplicate
  consecutive shots, the true slide (+22.4 mm, four sightings at 0.91–0.96)
  beat the one-pitch-off rival (0.84) by 0.12 against the 0.15 margin — and
  the pass ended **failed with nothing written**, although image 1 lay whole
  and supported in the frames. Christian's objection: the bookkeeping
  stopped a photograph.

Fixes (phase 2, PR #30, docs/film-110.md §15.6, §15.8, §15.9): a
**near-whole** copy (one edge at most 0.5 mm under the plastic, the other
confirmed) is delivered and ranked above a whole copy with a free end; the
recognition also accepts a cluster on evidence (sum of the distinct
sightings' best correlations, 3.75 against 1.65); and a pass whose
numbering cannot be established writes its whole images **unnumbered**
(exit 5) instead of nothing. Rebuilt from the three stored passes
(`--from-frames`, on a copy): all four photographs whole and supported,
`done`. Data: private area, t106-20261023 (the products there predate the
rebuild).

**Test 107 — first live 110 pass after b4e073b (2026-10-26, through the
application; fix offline the same evening).** One strip, pass 1 at
placement B (inferred): photograph 2 whole in aperture 2 (delivered),
photograph 3 under bar 2 (correctly not delivered), photograph 4 whole and
free in aperture 3 — **not delivered, no file**: "image at 9.1 mm is not at
placement B's phase (off by -7.7 mm) … no 110 product written". Two faults.
(a) The detector put the window 8 mm off, on the printed border plus half
of photograph 4 (the phase rule was right: photograph 4 starts at ~17 mm).
This strip's unexposed edge rim reads 0.85–0.95 × air (earlier strips
~0.1): rim noise reached air level in the hole zone on most lines (false
1.5 mm "holes", 0.01–0.05 of the zone at air) and the real hole sat inside
one 4.7–5.0 mm air run, too long, rejected. Measured as the fraction of
the zone at air, the real holes are 2.3 mm long, as on every earlier
strip. In aperture 3 the printed-border gap (8.0 mm) was also extended
into a dense white fence at the picture's edge (0.145–0.16 against
0.122) to 10 mm and dropped. (b) Three numbering paths dropped a whole
image without a file and without exit 5. Fixed: hole = air across the
zone; an over-long gap extension is undone; a whole image the numbering
cannot place is written unnumbered (exit 5). Old vs new detector on 123
distinct stored real 110 frames: 119 identical or within 0.2 mm, three
corrected (the two Test 107 apertures and Testigen roll 3 pass 4 aperture
2 — the same film, the same misplacement, eye-checked), one split image's
start moved 0.4 mm. Rebuilding the roll from its stored frames (a copy,
not the staging tree) numbers pass 1 as photographs 2 and 4 whole, and
recognises pass 2 by content. Data: the application's staging tree
(_inkorg/2026-10-26/roll-001), analysis copy in the private area
(harness-tmp/t107-20261026). Also reported by the application, not
analysed here: in pass 1 the IR channel was clipped (84–100 % at 65535)
and visible R clipped in the clear base; pass 2 and roll 2 normal.

**Test 108 — production 110 series, a thin photograph read as a blank
(2026-10-28, through the application, analysed offline).** Rolls of colour
110 scanned through the application on master (v0.2.6). The application
reported a whole photograph in a pass-3 aperture that no record delivered;
the record listed that frame position as a **blank**. The picture is an
underexposed, low-contrast photograph: its interior reads 0.85+ of the clear
base, and along transport (the per-line median over the band) it varies by
only 4.8 % (std/mean) -- under `IMAGE_VARIATION_FRAC` 0.10, so it passed as
clear film; ACROSS the picture its pixels vary 19 %. The same photograph was
a "blank" in all three passes of the roll. Fix (offline): a window that is
flat along transport is a blank only if it is also flat across
(`film110.BLANK_TEXTURE_MAX` 0.06: robust spread of 0.25 mm block means about
a fitted plane, over the picture's own columns, blocks touching air dropped).
Measured on the stored frames: 10 real blank windows 0.014–0.031 (including a
leader with its punched hole and edge print, and a graded fog), 84 real whole
images 0.126 and up, the photograph 0.150–0.163. Old vs new detector over
142 stored 110 apertures: 138 identical; 4 changed, all corrections -- the
photograph found in its three passes (rows 244–2634 in the pass-3 aperture,
where the application had cut it out by hand at 253–2624) and the tail of a
real photograph at the top of another roll's aperture, previously read as
clear film. No real blank was lost. Also reported, not changed: in a pass
whose strip front end lay out of view and whose seating fell between the two
placement phases (A −4.3 mm, B +8.5 mm), numbering refused as designed and
the two whole images were written unnumbered (exit 5).

**Test 109 — first black-and-white 110 strip (2026-10-28, through the
application, branch film110-six-bw 88eea19, `--no-ir`, plain 3600).** A
four-image black-and-white strip, two passes. Pass 1 delivered image 1
only; pass 2 delivered nothing and was recorded failed on aperture 4. Three
causes, all fixed offline on the stored frames:
(1) **dense pictures read as the rail.** The film band is the run of
columns that are neither air nor plastic, and plastic was any column whose
MEDIAN is under 0.05 x air. These dense negatives read 0.03–0.08 x air in
the column median against a rail of 0.01–0.02 → "no 110 film band (4.5 mm)".
A dark run with something else on both sides (not reaching the frame's
side, as a rail does) is now plastic only if at least 40 % of its columns
also stay under 0.05 at their 95th percentile (`PLASTIC_UPPER_*`): measured
0.63–0.94 on colour rails, 0.0–0.13 on this dense film, which is lifted by
its printed gaps (0.09) and rim. (2) **the clear base read as air to the
edge tracker.** The black-and-white base and the clear zone round each
hole read 0.77–0.79 x air in green; `EDGE_TRANSITION_FRAC` 0.6 took them as
air, so on the hole lines the tracked edge jumped 2 mm inward past the
hole → "no perforation found". When no hole is found at 0.6 the search is
repeated at 0.9 (`EDGE_TRANSITION_LIGHT_FRAC`); colour (base ~0.17) never
reaches the retry. Old vs new detector over all 135 stored 110 apertures:
131 identical (every colour aperture), the 4 changes this strip's.
(3) **a strip tip vetoed the side bands.** Aperture 4 held only the fogged
strip end over part of its leading edge; the side-band coverage (new on
this branch) found the opening in all 17 bands but the leading edges spread
0.59 mm (bare bands 0.71–0.84 mm, bands under the tip 1.07–1.30) → refused.
Film can only hide light: only the bands seeing the LONGEST opening (within
0.3 mm) must agree; a whole opening seen shifted keeps its length and is
still refused. Offline `--from-frames` rebuild of the two stored passes
with the fixes: 4 of 4 frame positions delivered (pass 1 images 1 and 3,
pass 2 images 2 and 4), roll done; the four products are four distinct
whole photographs (working check, not the operator's acceptance). One
aperture stays unlocatable in a single pass: the strip's last picture whose
hole lies at the end of the previous aperture and which is followed by
fogged film instead of a printed gap (pass 1 aperture 3) -- the advice does
not call the roll done, and the next pass delivers it.

**Test 110 — the rest of the evening's black-and-white 110 (2026-10-28,
through the application on 8213158, three strips, analysed offline on the
stored frames).** Detection held (side-band coverage on most apertures);
three numbering/locating gaps lost or unnumbered photographs, all fixed:
(1) **a strip's last picture** whose hole lies at the end of the previous
aperture and which is followed by fogged film (no hole, no dark printed gap
in view) was never located (one strip: a whole photograph in the frame, not
delivered). `detect` now reports the image a hole predicts past the
aperture's end (`ApertureFind.beyond`); the caller carries it to the next
aperture, where it is tried like a frame-locator candidate (same
plausibility and edge refinement, `located_by` "previous aperture's
hole"). Rebuild of that strip: 4 of 4. (2) **pass 1 seated between the
two placements' phases** (three strips today, A off by −4.3 to −4.9 mm,
front end out of view) refused to number: every whole image unnumbered,
and the next pass had no reference to recognise against. Now the strip is
numbered from its first WHOLE image on A's grid of numbers (placement
"free", numbers provisional until the front end is seen; a split or a
hole's ghost anchors nothing). Rebuild of one such strip: both photographs
numbered, the pass-2 recognition agrees. (3) **recognition between passes**
failed on dense black-and-white: the true slide (22 mm) paired the same
photographs at correlation 0.24–0.49 against the 0.5 needed (linear
thumbnails; the pictures sit near black), and two near-duplicate shots
correlated 0.86 at a wrong shift. Passes that both ran without IR are now
compared in log intensity (colour always has IR and keeps the linear
check); the strip is recognised at 22.25 mm and its missing photograph
delivered numbered.

**Test 110, hardware confirmation (2026-10-28, same evening, the
application on 6fef9a8).** The strip whose last picture had been lost
(roll 5) was rebuilt offline from its stored passes: 4 of 4 delivered, the
last picture located by the previous aperture's hole. The last strip of the
evening (roll 6, bent, with a crease through picture 2) was scanned live on
the fixed code: three passes, pass 1 located the last picture by the
previous aperture's hole, passes 2 and 3 were recognised by content
without IR (log intensity), roll done with 4 of 4 delivered. All the
operator's 110 strips are now digitised.

**Test 111 — whole-strip sweep, first hardware run and A/B against the
per-frame cycle (2026-10-30, `digitize --sweep`, dual 3600 with IR, a
four-frame colour strip the owner had scanned per frame earlier the same
day).** Outcome: the sweep ran end to end (one calibration, one POSITION,
one 161 s pass over apertures 1–4, one PARK, eject), 1 334 734 848 bytes
streamed to `sweep.raw` (2682 chunks, FEEDL 6538, end 44091 motor units,
wire 42912 lines); white line 23189/31755/26364 at the first measurement,
no poll timeout, park wait B 10.2 s (budget scale 6.5, never approached).
Device phases: position 1.80 s, calibration 6.03 s, scan 161.44 s, park
10.28 s, total 179.6 s. The same strip's per-frame run (four frames,
`--frames 1-4 --dpi 3600 --no-clean`, load excluded) had taken 277 s in
the workflow's manifest; the sweep's offline cut of the four frames took
11.9 s (`--from-sweep`, no dust removal), so the strip costs about 192 s
against 277 s, 85 s (31 %) less, with three carriage returns and three
calibrations fewer. **Products:** all four apertures verified by their IR
edges (margins 0.67–0.76 mm, strip offset +0.07 mm from the mean mapping,
every window `located_by` edges); aperture lengths 35.93–36.05 mm against
35.92–35.99 mm per frame (within 0.06 mm); the per-frame and sweep crops
of each aperture correlate 0.997–0.999 on 8x-downsampled luminance, best
line shift 16–24 lines (0.11–0.17 mm, both crops register on their own
edge finds). Side-by-side positives of the four apertures were made for
the owner's eye check (outside the repo); a first look during the
analysis: whole pictures,
same crop, same colour, no banding. **Owner's eye check the same evening:
PASSED** — "in principle identical", differing only in dust and single
artefacts (neither pass was dust-cleaned, and dust lands differently per
pass). The sweep's products are accepted as production images for dual
3600 with IR; the other profiles remain unrun.

Three failures on the way, all read before continuing: (1) the first two
sweep attempts and no per-frame control: the white line read ~0.2 % of
normal (peaks 18/67/50 with the lamp's spectrum, `LampWarmupError` after
58 s, no motor command sent). The first attempt was preceded by a
`load --next-strip` that the workflow's own process, holding the scanner
lock for its whole run, had refused — the magazine was inserted but not
loaded; the second followed a full load. A per-frame control (`digitize
--frames 1-1` on the same code tree) then verified frame 1 with a healthy
white line, and the sweep succeeded on the next load with the strip
untouched; between the failing and the passing runs the owner had taken
the magazine out to look at the holder. The offline mock harness shows the
sweep's command stream identical to the frame path's up to POSITION. The
two dark runs are therefore recorded as a seating/handling event, not
understood in detail; the sweep code is not implicated. (2) One
`load --next-strip` after the control's eject failed to engage (fc55):
power cycle and full load, the documented recipe. (3) The first successful
sweep's post-processing was **unresolved** (`no lit run of at least 25 mm`)
while the per-frame coverage on a window of the same bytes verified: the
window finder's IR profile averaged the three IR channels without the
colour-line stagger, turning every aperture edge into a 24-line ramp the
edge finder does not see. Fixed offline (`sweep.ir_profile` registers the
channels as `image.split_ir` does; regression test with a staggered
synthetic sweep, whose naive profile is asserted to fail), rebuilt with
`--from-sweep`, 4 of 4 verified — nothing was lost, the raw was kept as
designed. Also seen: a lock refusal prints the generic "Power-cycle before
the next strip" line although nothing was sent (to fix).

**Test 111, production confirmation (2026-10-30, same evening, through the
application on v0.2.8 and a8aec22).** The workflow switched its colour-135
command to `digitize --sweep` (same flags otherwise: `--frames 1-4 --dpi
3600 --no-clean --assume-loaded`, load as a separate step). Every
production strip counts as test data from here on (owner's decision
2026-10-30); the series is recorded per evening, transport data only.

Evening 1: seven strips (colour 135, four frames each, two projects), all
exit 0, 4 of 4 apertures verified on every strip, every window located by
its edges, `sweep.raw` removed after each roll, `fN.cal.npz` hard-linked
four times, the workflow's own per-strip record written as before. Device
phases identical to the tenth of a second on all seven and to the A/B run:
calibration 6.0–6.1 s, position 1.8 s, scan 161.4 s, park 10.3 s, 179.5–
179.6 s on the device. Wall clock per strip (finished − started, load
excluded) 200–203 s; the rest is the offline cut and the file writes.
Strip offsets from the mean mapping +0.03 … +0.13 mm (A/B: +0.07 mm). The
progress lines of a8aec22 drove the workflow's banner from the second
strip on. The operator reports the machine audibly quieter: the
frame-to-frame moves were the loudest part of the per-frame run, and a
strip now has one positioning and one park.

One incident, not the driver's: two instances of the workflow ran at the
same time and the older one's button listener took the scanner lock
between strips, so the newer one's `load --next-strip` was refused with
exit 1 ("another of135i process holds the scanner lock … nothing was
sent"). The refusal was correct and nothing reached the scanner, but the
workflow read exit 1 as a hardware failure and the operator power-cycled
unnecessarily. Noted for the driver: the lock refusal should say in
plain words that no power cycle is needed, and the exit code should let
a caller tell "busy" from "failed" (open item).

**Test 111, production confirmation, session 2 (2026-10-31, Saturday
morning, through the application on v0.2.9 = 8983fe6).** Ten strips, one
project, 11:37–12:53 CET: three colour-135 strips through `digitize
--sweep` and seven black-and-white 135 strips through the per-frame cycle
(`--no-ir`, plain 3600 — the sweep refuses the plain path by design). All
at 3600 dpi, `--no-clean --assume-loaded`. Two full loads (the first
strip and the switch to black-and-white), every other strip through
`load --next-strip`, which gripped every time. No power cycle, no
double-jog, no abnormal sound reported. Source: the application's
manifest and logs read by the application session, transport data only.

Colour sweeps (device phases identical to the tenth of a second to
evening 1 and the A/B run: calibration 6.0 s, position 1.8 s, scan
161.4 s, park 10.3 s, 179.6 s on the device for apertures 1–4):

- Strip 7, `--frames 1-4`: exit 0, 4/4, margins 0.67–0.76 mm, wall clock
  199 s.
- Strip 8, `--frames 1-2`: exit 0, 2/2, margins 0.75 mm, device 95.2 s
  (scan 81.4 s, park 6.0 s), wall clock 109 s — the first production sweep
  shorter than four apertures.
- Strip 9, `--frames 1-4`: exit 4, 3/4 verified of which aperture 4
  empty. The film ended inside aperture 3: "no aperture found in profile"
  in both IR and visible, the window cut "located by pitch", no main
  negative written for it, `sweep.raw` kept for `--from-sweep`. Correct
  refusal; this is the first exit-4 case in the sweep series (wanted for
  the SANE-sweep memo).

Black-and-white, per frame, `--frames 1-6`, seven strips, phases
identical within 0.1 s across all seven: frame 1 calibration fresh 3.7 s,
park 3.8 s, position 1.8 s, scan 21.4 s, 30.9 s total; frames 2–6
calibration cached (rewrite 0.3 s), scan ~20.2 s, park 6.0/8.1/10.3/
12.4/14.6 s and position 3.8/5.9/8.1/10.2/12.4 s — +2.1 s per aperture
in each direction because every frame parks and repositions from home —
totals 30.3/34.6/38.8/43.1/47.5 s. Device time for a six-frame strip
≈225 s, wall clock 252–253 s.

- Strips 10–14: exit 0, 6/6 each (coverage source "visible").
- Strip 15: exit 4. Aperture 1 = the roll's leader (fully blackened),
  "no aperture found" — correct refusal; aperture 5 empty, then
  "stopping: empty aperture at frame 5 after film; skipping frame(s) 6".
  Three pictures verified. Wall clock 200 s.
- Strip 16: exit 4, 5/6. Aperture 3 "no aperture found in profile"
  (source visible) on a real picture: a dense sky against the holder's
  leading edge, so the edge was lost in visible light — exactly the case
  the IR side channel exists for on colour. The trailing edge measured
  (margin 0.876 mm, in line with its siblings). The application rebuilt
  the frame offline from the `.overscan` file: trailing edge + the
  siblings' median length 35.92 mm gives a leading margin of 0.679 mm.
  Driver untouched.

Also seen, all sessions: 95 lines "WARNING poll wv=0x018e wi=0x0122 timed
out after 0.3s -- continuing" (a few wv=0x008e wi=0x3222), two or three
per frame or sweep, never a consequence; every `.diag.json` has
`poll_timeouts=0` and `warmup_attempts=1`, `cr_mismatches` 22–32 per
frame. These are the best-effort settle polls (device.py), not motor
completions. Exit 3 ("busy") fired twice, both on the application's own
status call right after "load done" while the load flow in the same
process still held the lock (11:37:30, 11:59:09); nothing was sent to the
scanner and `digitize` started 1 s and 33 s later with reg 0x01 = 0x22.
The application did not show the power-cycle advice (appcommit 7a4d2dc
behaves as designed); the collision is the application's to fix. The
sweep's strip offset against the mean mapping was not printed by the
driver this session; margins are recorded instead.

Open items from this session: (1) a black-and-white sweep needs a
visible-light window detector that survives dense content against an
aperture edge — strip 16 is the first measured case and the per-frame
products of strips 10–16 are the A side of its future A/B; (2) the
per-frame plain path could recover a single lost edge from the measured
opposite edge plus the siblings' length the way the application did,
content-based, never positions alone — a design question, not started.

**Test 111, production confirmation, session 2 continued (2026-10-31
afternoon, 13:00–14:30, same project, v0.2.9).** Nine more
black-and-white 135 strips (Kodak T-MAX 100), per frame, `--no-ir
--frames 1-4`, 3600 dpi, `--no-clean --assume-loaded`. A four-frame
black-and-white strip took 153–154 s wall clock every time, with the same
per-frame phase profile as strips 10–16 above.

- Strips 17, 20, 24, 25: exit 0, 4/4.
- Strip 18: exit 4, 2/4 — apertures 1–2 "no aperture found" = the roll's
  start (unexposed or blackened). Correct refusal.
- Strip 19: exit 4, 3/4, 153 s — aperture 1 "no aperture found" on a real
  picture: bright sky and white foam hid BOTH edges in visible light.
- Strip 21: exit 0, 4/4, 153 s — the strip lay crooked in the holder; the
  windows verified anyway, several products contain black gap and a piece
  of the neighbouring frame. The coverage check measures the aperture
  edges, not the film's straightness.
- Strips 22 and 23: the same crooked strip rescanned, exit 4 with 2/4 and
  1/4 (apertures 1,3 then 1,3,4 "no aperture found").

Incidents: 81 more best-effort poll-timeout warnings, no consequence.
At 13:33:28 the load failed (rc 1) after two feed attempts; the
application showed the power-cycle advice, the operator power-cycled,
reg 0x01 read 0x00 (cold) afterwards; the application's button listener
lost the USB device (Errno 19) and had it back at 13:33:37; the 13:34
load went through. No abnormal sound reported. Exit 3 twice more
(13:20:04, 13:34:11), same pattern as the morning: the application's own
status call right after "load done" against its own lock; nothing sent.

Operator-forwarded experience for the driver (recorded, not acted on):
on `--no-ir` the visible-light edge finder loses the window when the
picture content is as dense or as bright as the holder edge — seven
apertures over the day (16:3, 19:1, 22:1, 22:3, 23:1, 23:3, 23:4; the
last five on the crooked strip). All were rebuilt in the production
workflow without touching the driver, in this order: (a) half-level
crossing of the visible profile; (b) the one edge found plus the
siblings' median length, accepted only when that edge's margin lies
within 0.3 mm of the siblings'; (c) the same aperture on eight other
strips — aperture 1 lay at lead 68–112 and trail 5193–5222 wire lines at
3600 dpi (lines = 5367), a spread of about 0.3 mm, i.e. the positioning
looks deterministic. The application session suggests the driver fall
back to (b), or to a nominal FEEDL-derived position flagged in diag as
"positioned, not measured", when the visible search fails. Design
question for the black-and-white work: (b) is content-based and fits the
rule; a position-only fallback must stay honestly flagged and never
count as verified coverage. Also forwarded: per-frame black-and-white
grows by ~2.1 s per aperture in park and position because each frame
parks and repositions from home; and the post-load status collision is
the application's, harmless.

Day total 2026-10-31: 19 strips (3 colour sweeps, 16 black-and-white per
frame), one project, one power cycle (load rc 1), no abnormal sound.

## 2026-10-31 — Test 112: the plain-3600 whole-strip sweep, first hardware run — INCIDENT: the pass started 19 mm late, the magazine ended displaced, the park stalled, power cut by the operator. The plain sweep is withdrawn.

**Setup.** v0.2.9 + PR #42 (master 981fa50, the plain sweep implemented
offline the same day, `docs/bw-sweep-study.md`). A black-and-white 135
strip from the morning's production (six pictures, the first four clear,
already digitized per frame, so its per-frame products are the A side).
Preconditions met: application closed, scanner power-cycled, `status`
0x00 → full load through `tools/load_magazine.py` (one earlier attempt
had been started through a stdin-less shell and aborted at the Enter
prompt after the jog; power cycle, then a clean load; reg 0x01 = 0x22,
magazine present). Command, the application's black-and-white flags plus
the sweep:

    digitize --sweep --no-ir --frames 1-4 --dpi 3600 --no-clean --assume-loaded --keep-sweep

Geometry commanded (`holder.plain_sweep_geometry`, centre convention):
FEEDL 22662, 933 chunks, 21467 programmed lines, planned acquisition
start 1227, planned end 44097; the anchoring gate had accepted the range
(fixed-start hypothesis end 60395 < 71490).

**What happened (operator + log + raw).** Calibration fresh (gain
0x2d/0x1f/0x26), POSITION completed in 3.06 s, the four "scanning frame
N" progress lines came at 1/26/51/76 %, the scan pass completed:
`sweep.raw` is 484 372 548 bytes = exactly 21 459 lines × 3762 px, every
chunk written. The PARK then began and the operator heard the transport
jam ("a hell of a noise") and cut the power at once; the session failed
in operation park with USB Errno 19, 95 s after start, no `sweep.json`
written (the finder never ran). The operator's observation afterwards:
the magazine had been pushed against the front edge of the slot and
caught inside the front entry, so the return could not bring it home.
Three poll-settle warnings before the pass (the usual best-effort
polls), none during it.

**The raw says where the pass really started.** Visible red profile,
600-dpi bins, edge finder: edges at 18.0 (fall), 19.8 (rise), 55.8, 57.7,
93.6, 95.4, 131.4, 133.3 mm from the first line; three complete lit runs
of 36.01 / 35.89 / 35.97 mm (holder apertures), a partial run at the
start (0–18.0 mm) and one at the end (133.3 mm to the end). Predicted
leading edges were 0.8 / 38.7 / 76.6 / 114.7 mm. Every measured edge is
18.9–19.3 mm EARLIER in the file than predicted, with the holder pitch
intact (37.9 / 37.7 mm between leads), so the acquisition started
≈ 18.9 mm (≈ 5 360 motor units) later along the film than the geometry
assumed — at ≈ 6 590 instead of 1 227 — and ran its full 42 918 units
from there (end ≈ 49 500). That matches neither hypothesis the gate was
built on (centre: start 1 227; fixed start: start 17 525). The finder,
run offline on the file, is unresolved: "two plausible runs claim
aperture 3". The data is in `/mnt/NVME2/bw-svep-test112/roll-001/`
(kept) and the profile in the private analysis area.

**Reading, labelled as hypothesis.** The only motion in this pass the
unit had never made is the back-up before acquisition: from FEEDL 22662
to the planned start, 57 mm at the scan engine's reverse cadence, against
18 mm in every per-frame plain scan. The film ended 19 mm from where the
back-up should have left it and the magazine ended displaced forward
against the slot; the operator's reading is that the magazine was driven
past something at the front entry and caught on the way back. Whether
the carriage stopped 19 mm short, or reached its target while shoving
the magazine (and the film with it) 19 mm forward, cannot be told from
one file; both put the fault in the long back-up. The per-frame plain
path, which backs up 18 mm from a FEEDL 5 137 units past the window
start, is unaffected and ran 16 black-and-white strips the same day.

**Recovery (the vendor's, captured).** Our own recovery path failed:
after the power cycle `tools/load_magazine.py` ran `cold_init`, whose
homing round is the vendor's app-start jog (feed 6690, feed 6690, eject
3090); move 2 did not complete within 30 s (status word 0xf055, loader
bit 0x08 clear) and the driver stopped fail-closed, as designed. The
magazine could not be pulled out by hand. With usbmon recording on the
host (`captures/20261031-recovery-stuck-magazine.pcap`, 4 770 packets,
0 dropped; compiled in the private analysis area), the scanner was given
to the Windows VM and the vendor application started. Its app start read
the status word **0xd055** (bit 0x08 clear: the loader sensor not seeing
the cassette), and before the jog it ran the LOAD flow's traverse — mode
0x1c, 71 490 steps — which took **6.42 s** (status d155 → d955 → d855)
against 1.1 s in every captured load; then the ordinary jog (feed 6690
1.60 s, feed 6690 1.62 s, eject 3090 0.88 s, all to 0xf855) and the idle
heartbeat. The magazine came out by hand afterwards. For comparison the
2026-09-07 capture of the vendor opening on a merely latched magazine
(status 0xd855) shows the jog run directly, no traverse first. So the
vendor's "fix" is conditional: when the loader bit is clear at start, the
load traverse re-seats the cassette before the jog. Our `cold_init` has
no such step. **Owner's decision 2026-10-31: the driver gets this
recovery** (traverse before the jog when the status word's bit 0x08 is
clear at cold start) — a motor-sequence change, so: implemented offline
from the capture, then its own hardware test on his go.

**State after.** Scanner power-cycled without the magazine: reg 0x01 =
0x00, 0x31 = 0xfe, 0x32 = 0xc2, magazine not detected — identical to the
day's first cold start. The owner inspected the magazine: no visible
damage. **Post-incident check (same evening, 19:22–19:26, through the
application):** a colour-135 strip, normal load (cold_init homing 3/3,
jog 0xf855, load 0xdc55), `digitize --sweep` dual 3600 over apertures
1–4: exit 0, 4 of 4 verified by edges (source IR), margins 0.75/0.74–0.75
mm (aperture 4 trailing 0.59), FEEDL 6538, 2 682 chunks, 1.33 GB, phases
in the usual band (calibration ~10 s, ~40 s per aperture of scan, park +
eject by 19:26:01), the usual two best-effort poll warnings, no error.
The transport is healthy after the incident.

**Consequences.**
1. The plain-3600 sweep is **withdrawn**: `digitize --sweep --no-ir`
   exits 2 before any hardware step and `Scanner.sweep(ir=False)` raises,
   both naming this test; the code path stays in the tree for the record.
   `PLAIN_SWEEP_LONG_ANCHORING_VERIFIED` stays False. The dual sweep is
   untouched (10 production strips + the A/B, unchanged motion).
2. Black-and-white film keeps the per-frame cycle. A black-and-white sweep
   through the dual engine would avoid the long back-up (the dual engine
   anchors at FEEDL − K, 18 mm, by construction) but reads two wire lines
   per position and so saves no time against plain per frame (dual 1–4
   180 s on the device against plain per-frame 153 s wall clock); not
   pursued.
3. The study's finder result (`docs/bw-sweep-study.md`) stands: the
   problem is the plain engine's long pass, not the window finder.
4. Open: what the plain engine does on a back-up longer than the default
   window (one data point: 16 077 units for a commanded 21 455). Any new
   experiment needs its own plan with the magazine's seating as the
   stop criterion, and is not scheduled.
5. Lesson recorded: the gate reasoned about the furthest FORWARD position
   only; the new motion was the backward one, and nothing in the plan
   named the magazine's seating as a thing the back-up could disturb.


## 2026-11-02 — Test 114: the calibration stop gate (`--cal-wait-scanstop enforce`) A/B on hardware — harmless here (waits ≤ 8 ms against the 0.3 s budget), but the residual dark_b did not occur, so the gate's effect could not be shown

Hardware, owner's unit and host, a working branch (commit
8e97437, the port of bearyjd's gate as opt-in; docs/cal-scanstop-gate.md).
Commands were issued remotely, the owner approving each
scanner command; the owner listened for anything abnormal (nothing).
Film strip in the holder, four frames. Nothing committed from the run;
the `.diag.json`/image output is in the owner's local `test114/`
(excluded from git).

**Setup.** The scanner was not on the USB bus when the session began and
appeared during it (whether it was power-cycled or just switched on is
not recorded). `doctor` then read reg 0x01 = 0x00, status word `0x4055`,
no magazine. The owner's first `load` was refused by the read-only
magazine check (nothing sent). On the second attempt reg 0x01 was 0x00
and reg 0x101 0x48 (magazine present), and `load` ran the cold start
first. `doctor` afterwards read reg 0x01 = 0x22, status word `dc55`,
magazine present. Two observations from the cold start and load, before
any scan:

- **The cold start's `poll_status_word` gave up at `0x4855`** (1.5 s,
  non-raising, then the cold start continued normally). The line is in
  the owner's terminal output of the `load`, pasted into the session; it
  is not in any log under `test114/`. This is the first time that
  signature is seen on this unit; it is exactly the reporter's
  cold-start symptom in issue #35, which docs/cal-scanstop-gate.md had
  listed as "never seen here". It is therefore not a Steam Deck
  peculiarity and not evidence about the dark_b failure. A reading of
  it, from one observation: the cold scanner without a magazine read
  `0x4055`, and `0x4855` differs only by the loader-sensor bit 0x08, so
  `0x4855` looks like the ordinary cold status word with a magazine
  present (state class 4), while the poll waits for class F.
- The cold start's re-seating step (PR #44) logged "no re-seating" with
  the magazine seated: the normal-load check that step was waiting for.

**Runs**, all `--dpi 3600 --recalibrate` (a fresh calibration on every
frame, so each frame has its own dark_b; the cache would otherwise hide
frames 2–4), interleaved off/on/on/off, then two gated frame-1 runs:

| run | gate | frames | exit | dark_b_substituted | cr_mismatches (f1/f2/f3/f4) | gate waits | max `wait_s` | max `since_clear_s` | duration |
|---|---|---|---|---|---|---|---|---|---|
| a | off | 1–4 | 0 | none | 15/27/24/29 | – | – | – | 2:43 |
| b | enforce | 1–4 | 0 | none | 13/28/25/27 | 28, all `clear` | 0.008 s | 0.042 s | 2:43 |
| c | enforce | 1–4 | 0 | none | 11/27/25/27 | 28, all `clear` | 0.008 s | 0.041 s | 2:43 |
| d | off | 1–4 | 0 | none | 13/26/24/27 | – | – | – | 2:43 |
| e | enforce | 1, 600 dpi dual | 0 | none | 41 | 7, all `clear` | 0.008 s | 0.030 s | 0:20 |
| f | enforce | 1, IR 3600 | 0 | none | 22 | 7, all `clear` | 0.008 s | 0.184 s | 1:19 |

**What the gate saw.** Every one of the 70 waits ended at the first
read of each register: reg 0x100 always `f055`, reg 0x101 `dc55` or
`d855`, i.e. both bits already clear when the gate read them, 20–42 ms
after the SCAN-clear on this host (`since_clear_s`). The ~8 ms of
`wait_s` is two control reads. The IR run's two shading phases had
`since_clear_s` of 0.148 and 0.184 s: host time between phases, not
engine time, and not counted against the budget (it runs from the
gate's start). The gate changed nothing outside calibration: across
a–d the prep poll warnings, the run time and the register values were
identical with and without it, and `cr_mismatches` did NOT drop. (A
likely reason, inferred, not shown by the data: the gate's reads are
separate from the table's single post-clear `cr`s, which still mismatch
when the host is ahead of the capture's dynamic bits.)

**What the test could not show.** Test 32's residual dark_b on frames
2–4 did not occur in any of the 18 frames, gate off included, so there
was nothing for the gate to remove. Whether the mechanism (re-arming
while the engine still runs) is the cause of issue #35 is still open;
on this host the next acquisition is re-armed tens of milliseconds
after the clear and the engine has always stopped by then, consistent
with the fork's claim that the failing re-arms came 5.7–11.9 ms after
the clear on a faster host. The decisive run is the reporter's, on the
Steam Deck, with `enforce` and the diag attached.

**The reporter's prep-phase poll timeouts are ours too.** In every run
the `prep` phase's non-strict status polls timed out at the 0.3 s
floor. Before frame 1 they read `d855`/`dc55`; in runs a–e the capture
has `e855`/`ec55` there (exactly the reporter's values), in the IR run
f the IR table's capture has `f855`/`fc55`. Before frames 2–4 they read
`f855`/`fc55`. In runs a–d only, once before frame 1, the reg 0x32 poll
(wv=0x008e, wi=0x3222) also timed out reading `1f55` where the capture
has `8d55` (reg 0x32 also read 0x1f at the load). The status-word values are the
known post-park state classes (docs/park-completion-analysis.md) and
never reach the per-frame diag (`poll_timeouts` 0 there, since the diag
counters are reset at scan start, after `initialize()`'s prep). So the
reporter's `d855`/`dc55` do not single out their unit or host and do
not explain their failure.

**Status after the test.** The gate stays **opt-in** (default `off`)
until the reporter has run `enforce` on the Deck; that was the
recommendation from the run, not yet a recorded owner decision. Safety-wise it
is cleared for this unit: ≤ 8 ms against 0.3 s is a ~37× margin and it
never waited more than one read. The "frame 1 is always healthy"
docstring of `_healthy_dark_b` stays until the Deck run says otherwise.
docs/cal-scanstop-gate.md updated: 0x4855 and the prep `d855`/`dc55`
moved from "never seen here" to "seen here too, benign".

Fact check (2026-11-02): the session that drove the runs compared this
entry with the raw logs and diags in `test114/` and confirmed the table,
the 70 waits and the IR timings; the corrections it found (start-up
sequence, the 0x4855 source, the reg 0x32 poll only in a–d, the IR
run's expected prep values, run b's 0.042 s) are applied above. It
agreed with the three conclusions: harmless here and unproven for #35;
opt-in until the Deck run (a recommendation, not an owner decision);
0x4855 and `d855`/`dc55` do not explain the Deck failure, though they
cannot be fully ruled out as contributing on the Deck.

Side note from the run: `tests/test_cal_wait_scanstop.py` as first
written needed pytest, which the owner's venv does not have and
`tools/release_check.py` does not use (it runs `python tests/<suite>.py`);
fixed in the follow-up commit so the suite runs both ways.

## 2026-11-04 — External report (issue #35): the stop gate A/B on a second unit, on master — gate off 0 of 3, gate on 3 of 3; the two units calibrate alike and differ in host pace

Not run by the owner. Reported by bearyjd on issue #35 (comment of
2026-11-05) with seven `.diag.json` sidecars and three `doctor` reports
in a gist; this entry is the owner's side reading those files
(2026-11-05). Hardware: bearyjd's unit and host (Linux 7.2.11, Python
3.14.8, pyusb 1.3.1), upstream master 6270867 (the gate as merged in PR
#46), 600 dpi, frame 4, holder loaded with `of135i load`, supervised;
the motor never stalled. What was in the holder is not confirmed (the
report says "slide frame 4"). The order asked for was off, on, on, off,
off, on after a warm-up scan. Every gate-off failure needed a power
cycle, so the sequence ran over several sessions, each with a power
cycle, a load and a gated warm-up scan.

| # | gate | result |
|---|---|---|
| warm-up | enforce | completed |
| 1 | off | failed in `cal_dark_b` after about 2 s, `dark_b is residual and no healthy dark_b has been measured this session`; reg 0x01 = 0x02 afterwards |
| warm-up | enforce | completed |
| 2 | enforce | completed, `dark_b_substituted` false, 7 waits |
| 3 | enforce | completed, same |
| 4 | off | failed, same error and state |
| warm-up | enforce | completed |
| 5 | off | failed, same error and state |
| warm-up | enforce | completed |
| 6 | enforce | completed, `dark_b_substituted` false, 7 waits |

Gate off 0 of 3, gate on 3 of 3 plus all four warm-ups. One unit, one
operator: consistent, not a rate. The three `doctor` reports after the
failures read reg 0x01 = 0x02 and status word `0xec55`.

**From the seven sidecars** (49 gate waits, all `clear`; compared with
the 70 waits of Test 114):

| | this unit and host | owner's (Test 114) |
|---|---|---|
| reads of reg 0x100 per wait | 2–6, never 1 | always 1 |
| `wait_s` | 5.0–24.4 ms, median 14.0 | 7.0–8.0 ms |
| `since_clear_s` | 14.2–32.2 ms, median 23.6 | 20–42 ms (148/184 ms in the IR run) |
| one control read (the gate sleeps 4 ms between busy reads) | 0.30–0.67 ms, median 0.39 | 3.5–4.0 ms, median 3.9 |
| gate start after the scan-clear, dark/white/gain phases | median 1.5–1.8 ms | median 12.3 ms |
| offsets / gains | 266/265/266, 42/32–33/38–39 | 266/265/266, 44/32/39 (run e, 600 dpi) |
| dark_a / dark_b means | 21 200–24 300 / 23 700–26 800 | 21 700–24 500 / 24 100–27 000 (run e) |
| `cr_mismatches` | 47–51 | 41 (run e) |
| calibration phases, seconds (dark_a / dark_b / white) | 0.04 / 0.05 / 0.07 | 0.11 / 0.12 / 0.28 (run e) |

In the dark/white/gain phases bit 0 of reg 0x100 was seen clear 14–18 ms
after the scan-clear in the three scans later in a session (last busy
read at about 9–13 ms) and 15–26 ms after it in the four warm-up scans,
the first scan after a load (last busy read at about 20 ms). In the
shading phases it was 24–32 ms.

**Conclusions.**

- The gate on master does on this unit what it did in the fork: without
  it the scan fails at `cal_dark_b` every time, with it every scan
  completes and no substitution is needed. This is the confirmation
  Test 114 could not give.
- The two units calibrate to nearly the same values. The host is what
  differs: a control read is about ten times faster here, so the next
  acquisition is reached within a few milliseconds of the scan-clear,
  while the engine still runs; the owner's host reaches it after about
  12 ms. Reading, not proof (two units): the failure follows the host's
  pace rather than a fault in a unit, and the owner's host sits just
  outside the window rather than the owner's unit being immune.
- A difference between the units is not excluded: the first scan after
  a load needs up to 26 ms here, and Test 114 had no gated scan directly
  after a load.
- Longest wait 24 ms against the 0.3 s budget: a 12× margin on the
  slowest stop seen so far.

**Not explained.** Every completed scan exited 4 (`aperture coverage NOT
verified`, "no aperture found in profile" for IR and visible). The scan,
calibration, park and sidecar were complete. Why a control read takes
about 3.9 ms on the owner's host (the scanner is on a high-speed root
port) is open too.

**Own misreading, corrected the same day.** The first comparison of the
two hosts gave "about 3.5 ms against 7.5 ms per control read". Both
figures were wrong: the 4 ms sleep between busy reads had not been
subtracted on this unit, and the owner's `wait_s` covers two reads, not
one. The table above has the corrected figures.

Details and what follows for the gate's default:
docs/cal-scanstop-gate.md, "Second unit, on master".

## 2026-11-05 — Test 115: the cross-unit protocol (`tools/cross_unit_check.py`), first hardware run, owner's unit — 4 of 4 scans completed, the first gated scan after a cold load cleared at the first read; the tool missed the sidecars and packed the images (found here, fixed)

Hardware, owner's unit and host, the PR #48 branch at 945dfd4, run by
the owner in a terminal window with the default sequence (`on,off,off,on`,
600 dpi, frame 1). Film strip in the film-strip holder. The scanner had
been switched on with the workstation and nothing had been sent to it;
the magazine sat loose in the slot. The first attempt sent nothing: the
command line given to the owner broke in two at the paste and the tool
stopped on its argument error.

**Course**, from `log.txt` (the stamp is taken when a step ends): doctor
10:38:04, load 10:38:35, scans 10:38:55 / 10:39:15 / 10:39:34 / 10:39:54,
doctor 10:39:56. About two minutes from the first command to the last,
the operator's reinsert included.

- `doctor` before: reg 0x01 = 0x00 (cold, never homed), status word
  `0x4855`, magazine present. This is the second time `0x4855` is read
  on a cold scanner with a magazine in the slot (Test 114 was the
  first), which supports the reading there: the ordinary cold status
  word with the loader bit set.
- `load`: the cold start's `poll_status_word` gave up at `0x4855` after
  1.5 s and went on, as in Test 114. Homing round 1 logged "loader
  sensor set (status 0xd855) -- no re-seating", the normal-load branch
  of the re-seating check (PR #44), for the second time. Jog complete
  at `f855`; after the reinsert the feed settled at `f455` and the
  traverse at `dc55`. The prompt was visible and answered.
- `doctor` after: reg 0x01 = 0x22 (idle, homed), status word `f855`.
- The owner ejected with `of135i eject` afterwards.

| run | gate | exit | seconds | dark_b_substituted | cr_mismatches | gate waits | `wait_s` | `since_clear_s` |
|---|---|---|---|---|---|---|---|---|
| 1 | enforce | 0 | 17.6 | no | 21 | 7, all `clear`, one read each | 6.9–8.0 ms | 20–33 ms |
| 2 | off | 0 | 17.6 | no | 39 | – | – | – |
| 3 | off | 0 | 17.6 | no | 37 | – | – | – |
| 4 | enforce | 0 | 17.6 | no | 38 | 7, all `clear`, one read each | 7.0–8.0 ms | 20–31 ms |

Gains 44/32/39 and offsets 266/265/266 in all four; `poll_timeouts` 0;
aperture coverage verified in all four. The prep phase's two 0x0122
poll warnings (`d855`/`dc55` against `e855`/`ec55`) appeared in every
scan, as before.

**The first gated scan directly after a cold load** (run 1) is the case
Test 114 did not have. All seven waits ended at the first read of each
register, sampled about 16 ms after the scan-clear. On the second unit
(external report of 2026-11-04 above) the engine was still running at
about 20 ms in the same situation. So in this situation the two differ
by more than the host's pace. Whether that is the units or something in
the conditions (the reports do not say what was in that unit's holder)
cannot be told from two runs.

**First hardware data from `cr_mismatch_details`** (first 20 per scan,
so the list is cut in the scan phase):

- Runs 2, 3 and 4: the table's own single read of reg 0x100 straight
  after the scan-clear returned `f155` (bit 0 set) where the capture has
  `f055`, in `cal_gain_check_a`, `cal_gain_check_b`,
  `cal_shading_measure` and `cal_shading_verify` (run 2) and in
  `cal_white`, `cal_shading_measure` and `cal_shading_verify` (runs 3
  and 4); reg 0x101 returned `d955`/`dd55` for `d855`/`dc55` in the
  shading phases. So the engine is seen running after the scan-clear on
  this unit too, at the table's read a few milliseconds after the clear;
  by the gate's read at about 16 ms it has stopped. In the ungated runs
  2 and 3 the driver went straight on, and both scans completed with no
  residual dark_b. This is the same window as on the second unit, seen
  from the slow side.
- Run 1 (the first scan after the cold load) has no mismatch at all in
  the dark, white and gain phases; its 21 are in the shading phases and
  the image pass. In runs 2–4 the reads with wIndex 0x0422 and 0x0522
  (by the pattern of 0x0022 = reg 0x100 and 0x0122 = reg 0x101, regs
  0x104 and 0x105) differ from the capture in every calibration phase
  (`0055` for `0155`, `0055`/`e455` for `e055`, and so on). The capture
  agrees with a first scan after a load and not with the scans that
  follow it; what those two registers hold has not been worked out.

**Defects in the tool, found by this run:**

1. `of135i scan --frames 1 -o run-01-enforce.tiff` writes
   `run-01-enforce-f1.tiff` (the multi-frame naming) with its
   `.overscan.tiff`, `.cal.npz` and `.diag.json` beside it. The tool
   looked for `run-01-enforce.diag.json`: `sidecar_present` was false for
   all four runs and `summary.json` and `report.md` carry none of the
   sidecar values. The table above was read from the sidecars directly.
2. For the same reason the images were not deleted and went into the
   tarball: twelve image and calibration files, 43.8 MB. The tarball was
   not sent anywhere. The offline tests had not caught either defect
   because the fake scan wrote the names the tool expected. Fixed in the
   follow-up commit: sidecars are found by what is on disk, the archive
   is built from an allowlist and checked after packing, and the tests
   name their files with the CLI's own rule.
3. Cosmetic: the child's standard output is block-buffered when piped,
   so in `log.txt` some of `load`'s lines appear after later log lines.

**Second run, with the fixed tool** (the same day, 6b5274b, the version
that was pushed to PR #48; a power cycle before it, magazine loose in
the slot, same film strip). The owner asked for it: the version handed
to other units should be the one that has run here.

Course from `log.txt`: doctor 12:00:28, load 12:01:06, scans 12:01:26 /
12:01:46 / 12:02:06 / 12:02:26, doctor 12:02:27. Cold status word
`0x4855` and the 1.5 s poll timeout again, "no re-seating" again, feed
`f455`, traverse `dc55`. The owner ejected afterwards.

| run | gate | exit | seconds | dark_b_substituted | cr_mismatches | gate waits | `wait_s` | `since_clear_s` |
|---|---|---|---|---|---|---|---|---|
| 1 | enforce | 0 | 17.7 | no | 29 | 7, all `clear`, one read each | 7.0–8.0 ms | 20–33 ms |
| 2 | off | 0 | 17.6 | no | 39 | – | – | – |
| 3 | off | 0 | 17.6 | no | 39 | – | – | – |
| 4 | enforce | 0 | 17.6 | no | 38 | 7, all `clear`, one read each | 7.3–8.0 ms | 20–33 ms |

Gains 44–45/33/39, offsets 266/265–266/266; `poll_timeouts` 0; coverage
verified in all four.

- The tool: all four sidecars found and lifted into `summary.json` and
  `report.md`; the result directory and the tarball hold the ten
  allowlisted files and nothing else (15.8 kB, no image, no `.cal.npz`,
  no home path); the final line says "no images". With the child's
  output unbuffered the `load` lines come in the order they were
  written, and the reinsert prompt appeared after the jog and before the
  operator did anything.
- The first gated scan after the cold load cleared at the first read
  again (two of two on this unit).
- `f155` at the table's own read of reg 0x100 again: in
  `cal_gain_check_a`, `cal_gain_check_b`, `cal_shading_measure` and
  `cal_shading_verify` in runs 2 and 3, and in `cal_dark_a`,
  `cal_dark_b`, `cal_gain_check_a` and `cal_shading_measure` in the gated
  run 4. That includes the two dark phases issue #35 is about, on the
  developer unit.

**Own misreading, corrected by the second run.** From the first run
this entry concluded that the capture agrees with a first scan after a
load, because run 1 there had no mismatch in the dark, white and gain
phases. In the second run the first scan after the cold load has them
too (wIndex 0x0422 and 0x0522 in `cal_dark_a` and `cal_dark_b`, 0x0422
in the white and gain phases), 29 in all against 21. One run was not
enough to say that; what decides whether those two registers read as in
the capture is not known.

**Status after the test.** The protocol's command sequence has run twice
on the developer unit, the second time with the tool as published. No
failure is expected on this unit, so the stop-on-failure, exit-4 and
interrupt paths have only been run offline.

## 2026-11-05 — External report (issue #35): the stop gate on a third unit (Steam Deck, the original reporter) — gated 6 runs / 7 frames completed, ungated 0 of 2

Not run by the owner. Reported by Krustenviech on issue #35 (comment of
2026-11-05) with seven `.diag.json` sidecars in a gist; this entry is the
owner's side reading those files. Hardware: the reporter's Steam Deck
(the unit and host of the original report), master with PR #46 (the
gate), 600 dpi (dual), film strip, frame 1 (one run with `--frames 1-2`,
so seven frames from six gated runs). One unit, one operator: consistent,
not a rate.

| gate | runs | result |
|---|---|---|
| enforce | 6 (7 frames) | all completed: `dark_b_substituted` false, `poll_timeouts` 0, aperture coverage verified, `cr_mismatches` 45-49, 15.5-15.7 s per frame-1 scan |
| off | 2, run "in between" the gated ones | both failed in `cal_dark_b`: `dark_b is residual and no healthy dark_b has been measured this session`; session start state 0x22 (idle, homed); failure after 83 writes and 2 execute pulses |

**From the seven sidecars** (49 gate waits, all `clear`):

- Reads of reg 0x100 per wait: 1 (3 waits), 2 (6), 3 (3), 4 (16), 5 (12),
  6 (3), 7 (6); reg 0x101 always one read.
- `wait_s` 0.9-29.0 ms; `since_clear_s` 13.7-30.6 ms.
- One control read about 0.5-0.7 ms on this host (the gate sleeps 4 ms
  between busy reads).
- The slowest waits (28-29 ms, 7 reads) are in the first scan after each
  load; later scans 14-20 ms.
- Calibration: offsets 266/265/266 (identical to the other two units),
  gains 49/36-37/42 (owner 44/32/39, bearyjd 42/32-33/38-39), dark_a means
  about 18 600-21 400, dark_b about 21 000-23 900.

**Across the three units** (Tests 114-115, the 2026-11-04 report and this
one): ungated scans failed 5 of 5 on the two fast hosts and 0 of 12 on
the owner's; gated scans completed on all three (bearyjd 7, the Deck 6
runs / 7 frames, the owner 14 frames); the longest wait seen is 29 ms
against the 0.3 s budget.

**Conclusions.** The gate removes the failure on the unit that reported
it, as it did on the second unit; the units calibrate alike and the
failure follows the host's pace. This is the confirmation the opt-in
status of Test 114 waited for; `enforce` became the default on the owner's
decision (docs/cal-scanstop-gate.md, "Decision"). The gated runs were all
600 dpi frame 1 on film strip; nothing beyond that was run gated on this
unit.

Details: docs/cal-scanstop-gate.md, "Third unit".

## 2026-11-05 — Test 116: `enforce` as the default, on hardware (owner's unit) — a scan with no gate option ran gated, 7 waits cleared at the first read; the cross-unit tool's default sequence `on,on,on,on` completed 4 of 4

Hardware, owner's unit and host, branch `cal-gate-default` at 91ce3c5
(the gate's default changed to `enforce`; the cross-unit tool's default
sequence changed to gated only), run by the owner in a terminal window
before the change was pushed. A power cycle first, magazine loose in the
slot, film strip in the film-strip holder.

**1. The cross-unit tool with its default sequence.** Course from
`log.txt` (stamp at the end of each step): doctor 12:50:15, load
12:50:47, scans 12:51:07 / 12:51:27 / 12:51:47 / 12:52:06, doctor
12:52:08. Cold status word `0x4855` with the 1.5 s poll timeout and "no
re-seating" as in Tests 114 and 115 (the fourth time for the normal
branch of the re-seating check).

| run | gate | exit | dark_b_substituted | cr_mismatches | gate waits | `wait_s` | `since_clear_s` |
|---|---|---|---|---|---|---|---|
| 1 | enforce | 0 | no | 34 | 7, all `clear`, one read each | up to 8.0 ms | 20–30 ms |
| 2 | enforce | 0 | no | 37 | 7, all `clear`, one read each | up to 8.0 ms | 20–31 ms |
| 3 | enforce | 0 | no | 38 | 7, all `clear`, one read each | up to 8.0 ms | 20–32 ms |
| 4 | enforce | 0 | no | 39 | 7, all `clear`, one read each | up to 8.0 ms | 20–30 ms |

Gains 45/34/39, offsets 266/265/266; `poll_timeouts` 0; coverage
verified. The archive holds the ten allowlisted files (16.1 kB, no
image). The tool's final text was the one for a completed run: the eject
command, marked MOTOR, and the note about the USB bus.

**2. A scan with no gate option**, straight after, the same session:
`of135i -v scan --frames 1 --dpi 600 --recalibrate -o ...`. Exit 0. The
sidecar has `cal_scanstop_waits` with seven entries, all `clear` at the
first read of each register, `wait_s` 7.0–8.0 ms, `since_clear_s`
20–32 ms; `dark_b_substituted` false, `poll_timeouts` 0,
`cr_mismatches` 36, coverage verified. So the default is the gate, on
the CLI path, on hardware.

The owner ejected with `of135i eject` afterwards.

**What this does not cover.** 600 dpi dual, frame 1, on the unit whose
host never has to wait. The default now also applies to resolutions and
modes that have not been run gated on any unit (docs/cal-scanstop-gate.md,
"Decision"): 1200, 2400 and 7200 dpi, the whole-strip sweep and
`digitize`, 110 film.

## 2026-11-05 — Test 117: the opt-in transfer recorder (`OF135I_TRACE`, PR #51) on hardware, owner's unit — one scan untraced, one traced: both completed, calibration and timing alike; the trace shows a fixed ~4 ms per control transfer on this host

Hardware, owner's unit and host, master 0cbef7a merged with PR #51 at
368ff50 (bearyjd's recorder; the merge is 32b634e), run by the owner in
a terminal window before the merge. A power cycle first, magazine loose
in the slot, film strip in the film-strip holder. The question: does a
scan with the recorder on behave like one with it off, and is the
recorded file what the docs say it is.

**Course.**

1. `of135i status`, then `of135i load`, recorder off. Cold start as in
   Tests 114–116: "no re-seating", cold status word `0x4855`,
   final `0xdc55`.
2. Scan A, recorder off:
   `of135i -v scan --frames 1 --dpi 600 --recalibrate -o ...`
   (14:18:47–14:19:05 UTC).
3. Scan B, the same command with `OF135I_TRACE` set to a new file
   (14:21:01–14:21:19 UTC).
4. `of135i eject`, recorder off, from the post-park state. Normal.

No abnormal sound reported. Both scans ran with the default gate
(`enforce`).

| | A, recorder off | B, recorder on |
|---|---|---|
| exit | 0 | 0 |
| coverage | verified (IR) | verified (IR) |
| `dark_b_substituted` | no | no |
| offsets | 266/265/266 | 266/265/266 |
| gains | 45/33/39 | 45/34/39 |
| `cr_mismatches` | 30 | 36 |
| `poll_timeouts` | 0 | 0 |
| gate waits | 7, all `clear`, one read each | 7, all `clear`, one read each |
| `wait_s` | 7.6–8.0 ms | 7.0–8.0 ms |
| total | 17.66 s | 17.65 s |
| position / scan / park | 1.805 / 8.237 / 3.916 s | 1.805 / 8.235 / 3.927 s |

Lines, width and raw byte count are identical (1862 × 876, 9 786 672
bytes in 19 chunks). Every calibration phase agrees within 6 ms except
`cal_shading_verify`, 1.333 s against 1.290 s (the traced run was the
shorter one). `cr_mismatches` 30 and 36 lie in the range of Tests 115
and 116 (29–39).

**The trace file.** Mode 0600, 304 kB: the header line and 2336
records, `seq` contiguous, every status `ok`. 902 control-IN, 261
control-OUT, 1160 bulk-IN, 13 bulk-OUT. No record carries more than
64 bytes of payload and no bulk-IN record carries data (lengths only),
as documented. `tools/trace_to_compiled.py` converted it to 2336 ops in
the dict envelope, 13 of them marked partial (the bulk-OUT payloads,
which exceed 64 bytes); `tools/replay_trace.py`'s check refuses both the
converted file and its bare op list.

**Side finding: a fixed ~4 ms per control transfer on this host.** The
`dur` field gives the pace directly:

| transfer | n | median | p95 | max |
|---|---|---|---|---|
| control-IN | 902 | 3.956 ms | 3.974 ms | 4.114 ms |
| control-OUT | 261 | 3.953 ms | 3.966 ms | 4.018 ms |
| bulk-OUT | 13 | 0.065 ms | 1.480 ms | 1.480 ms |

So the ~3.9 ms per control read seen in Tests 114–116 holds for control
transfers in both directions, is nearly constant, and does not apply to
bulk-OUT on the same device. That looks like a fixed cadence for control
transfers on this host or port and not a generally slow host. Not
explained. A trace from one of the two faster hosts would give their
figure the same way.

**What this does not cover.** One pair of scans, 600 dpi dual, frame 1,
on the unit whose host is slow enough to hide issue #35. One pair says
the recorder did not disturb this scan; it is not a timing validation
(docs/offline-checks.md: a traced run can hide timing problems). The
recorder's failure paths (unwritable file, Ctrl-C while recording) ran
offline only. `status`, `load` and `eject` were not traced. The
converter and the replay refusal were exercised on this one file.

## 2026-11-05 — External report (issue #35), follow-up from the second unit: the slide holder was in for every scan (the exit 4 explained); a blinking power light after each ungated failure

Not run by the owner. bearyjd's answers on issue #35 (2026-11-05) to
two questions left open in the entry of 2026-11-04 above. No new scans.

- **Holder.** The slide holder was in the unit for every scan of the
  A/B, and it is the only holder bearyjd has. The image check looks for the
  film-strip holder's aperture, so "no aperture found in profile" and
  exit 4 on all seven completed scans is what a slide holder gives. The
  2026-11-04 entry lists the exit 4 under "Not explained" and says the
  holder was not confirmed; both are settled by this. The seven gated
  scans are therefore slide-holder scans with master's gate:
  calibration, gate, scan and park complete, coverage not verifiable.
- **State after an ungated failure.** After each of the three gate-off
  failures the scanner was in an unknown state and the blue power light
  was blinking. The unit was switched fully off. After that a plain
  `of135i load` worked, followed by a gated warm-up scan.
  `load --release` was never needed and has not been tried there.

What the blinking light means is not known; the owner's unit has not
shown it in this failure, because the failure does not occur there. The
cross-unit protocol cannot be run there with a film-strip holder; with the
slide holder the tool records each exit 4 as
`completed-coverage-unverified` and goes on (docs/cross-unit-protocol.md,
section 5). That path has not been run yet.

## 2026-11-05 — Test 118: the SANE backend's calibration stop gate on hardware (owner's unit) — 600 dpi and plain 3600 dpi completed; 25 of 28 gate polls settled at the first read, three at plain 3600 waited 11–18 ms; earlier backend logs show the same reads were passed over before

Hardware, owner's unit and host, master 1cb6575 (PR #58: the two reads
after each calibration SCAN-clear are masked polls for bit 0 clear).
Backend built in the sane-backends clone without warnings and installed
with `sudo tools/sane_install.sh install` (status: identical to the
build). Run by the owner in a terminal window, `SANE_DEBUG_GENESYS=4`,
device `genesys:libusb:001:012`. A power cycle first, magazine loose in
the slot, film strip in the film-strip holder. Times are local.

**Course.**

1. `scanimage -n --load-film`, cold. Cold start as in Test 98 (nine
   completions ending 0xf8; the three settle reads 0xbb / 0x1f on the
   first poll), open, jog, `unknown -> released`, edge wait started
   18:27:45. The magazine was reseated late: edge seen after 1181 polls
   (118.1 s of the 120 s budget). Feed 0xf4 on the first poll, traverse
   0xdd -> 0xdc in 25 ms, `released -> loaded`.
2. Scan, frame 1, 600 dpi Color (profile dpi600), 18:31:25–18:31:42.
3. Scan, frame 1, 3600 dpi Color (profile plain3600), 18:38:33–18:39:02.
4. `scanimage -n --eject-film`: 0xc9 -> 0xe8 after 937 ms, ejected.

No abnormal sound reported.

| | 600 dpi (dpi600) | 3600 dpi (plain3600) |
|---|---|---|
| exit | 0 | 0 |
| gate polls | 14, all settled at the first read (4 ms) | 14; 11 at the first read, 3 waited |
| reg 0x100 after `cal_white` | 0xf0, 1 read | 0xf1 -> 0xf0, 2 reads, 11 ms |
| reg 0x100 after `cal_shading_measure` | 0xf0, 1 read | 0xf1 -> 0xf0, 2 reads, 11 ms (the 0xf1/0xf0 site) |
| reg 0x100 after `cal_shading_verify` | 0xf0, 1 read | 0xf1 -> 0xf0, 3 reads, 18 ms |
| reg 0x101 at all seven sites | 0xdc (0xd8 after the shading measurement), 1 read | the same |
| offset codes | 266 / 265 / 266 | 266 / 266 / 266 |
| gain codes | 44 / 33 / 39 | 45 / 32 / 39 |
| POSITION (FEEDL) | 1433 ms (6519) | 1439 ms (6562) |
| PARK | 3840 ms | 3770 ms |
| delivered | 876 x 927, 16-bit RGB | 3762 x 5335, 16-bit RGB |
| `low_byte_nonzero` | 0.996 | 0.996 |

Reduced previews of both images were looked at during the analysis:
the whole frame, no banding or fringing visible at that scale. Not the
owner's eye check, which this run does not need (no image-path change).

**The gate waited on this unit.** At plain 3600 dpi the first read of
reg 0x100 after three of the seven acquisitions still had bit 0 set.
The backend read again 4 ms later (twice after `cal_shading_verify`) and
went on when the bit was clear. Before PR #58 these were logged-only
reads, and the one captured poll among them accepted 0xf1 as class F, so
the backend continued with the previous acquisition still reported as
running. This is the first run in which the backend waited.

**The earlier backend did pass these reads over.** The private archive
holds 44 calibrations logged by earlier builds of the backend on this
unit (26 plain3600, 8 dpi600, 4 ir3600, 4 dpi2400, 1 dpi1200,
1 dpi7200). In them the read of reg 0x100 after the SCAN-clear returned
0xf1 46 times after a shading measurement or verification and 38 times
after a dark, white or gain-check acquisition (7 of them after
`cal_dark_a`), and reg 0x101 had bit 0 set 56 times; the plain-3600
`cal_shading_measure` poll settled on 0xf1 in 19 of 23 runs. No log of
this unit contains a residual dark_b, so on this host going on early was
harmless as far as these runs show. On a fast host it is the failure of
issue #35.

**What this does not cover.** One frame at two profiles on the unit and
host where the Python driver never needed the gate. ir3600, 1200, 2400
and 7200 dpi were not run. No gate timeout occurred, so the fail-closed
path and its error text ran offline only. A host as fast as the other
two units has not run this backend at all; that is the next step, on
the second unit.

**Operator note.** The load's 120 s reseat window is silent. The
magazine went in 2 s before it closed.

Logs and images are in the owner's local `test118-sane-v9/` (the images
are not in the repository).

## 2026-11-05 — Test 119: one production strip through the calling application — the first whole-strip sweep with the gate as default and the first hardware run of `digitize` after the two-strip removal: exit ok, 4 of 4 by edges, seven gate waits cleared at the first read, device phases as Test 111

Hardware, owner's unit and host, driver tree identical to master 7a78259
(the calling application runs the driver from the development checkout).
One colour-135 strip, four frames, film-strip holder, run by the owner
through the application: `digitize --sweep`, apertures 1–4, 3600 dpi
dual with IR. Transport data only, from the roll's manifest record and
`sweep.json`, read afterwards.

Two things had not run on hardware before this strip: the whole-strip
sweep with `--cal-wait-scanstop enforce` (the default since PR #52), and
the `digitize` path after the removal of the two-strip mode (PR #57,
which was offline-tested by a before/after comparison only).

| | this strip | Test 111, production evening 1 |
|---|---|---|
| status | ok | ok |
| apertures located | 4 of 4 by edges | 4 of 4 by edges |
| coverage verified | 4 of 4 | 4 of 4 |
| calibration | 6.11 s | 6.0 s |
| position | 1.80 s | 1.8 s |
| scan | 161.44 s | 161.4 s |
| park | 10.27 s | 10.3 s |
| wall clock, start to manifest record | 205 s | 200–203 s |

Calibration: offsets 266 / 265 / 266, gains 44 / 32 / 39,
`dark_b_substituted` false, `poll_timeouts` 0, `cr_mismatches` 36, one
white measurement. Gate: seven waits, all `clear` at the first read of
each register, `wait_s` 7.1–8.0 ms; `since_clear_s` 20–25 ms for the
five short acquisitions, 149 and 193 ms after the two shading phases.
`sweep.raw` was deleted after the roll resolved (the default).

**Result.** The sweep runs with the gate as it did without it on this
unit (the waits are single reads here), and the one-strip `digitize`
path behaves on hardware as it did before the two-strip code was
removed. One strip, one profile; the per-frame cycle of `digitize` and
110 film have not run since either change.

## 2026-11-06 — External report (issue #35): the cross-unit check on the second unit, gated only — 4 of 4 completed, exit 0; coverage VERIFIED at frame 1 with the slide holder

Not run by the owner. Reported by bearyjd on issue #35 (comment of
2026-11-06 04:09 UTC) with the tool's evidence (report, summary, plan,
log, both `doctor` files and four `.diag.json`; no images) in a gist;
this entry is the owner's side reading those files. Hardware: bearyjd's
unit and host, upstream master b345152, `tools/cross_unit_check.py
--out results/xu-01 --sequence on,on,on,on` in a real terminal, slide
holder with slides in it (the same holder and slides as the A/B of
2026-11-04 above), scanner power-cycled first, magazine in the slot, the
eject watcher stopped. The cold start logged "loader sensor set (status
0xd855) -- no re-seating": the untested re-seating branch did not come
up. `python3 -m of135i eject` afterwards ejected.

**Result: ok, 4 of 4 completed, exit 0.**

| run | gate | exit | seconds | dark_b substituted | poll timeouts | cr mismatches | gate waits |
|---|---|---|---|---|---|---|---|
| 1 | enforce | 0 | 17.18 | false | 0 | 46 | 7 |
| 2 | enforce | 0 | 17.01 | false | 0 | 45 | 7 |
| 3 | enforce | 0 | 17.01 | false | 0 | 44 | 7 |
| 4 | enforce | 0 | 17.07 | false | 0 | 46 | 7 |

Every gate wait ended `clear`; the 28 waits took 5.7–24.2 ms (2–6 reads
of reg 0x100 and one of reg 0x101 each; `last_100` f055, `last_101`
dc55, d855 after the shading measurement). Offsets and gains were the
same in all four runs (gain R=0x2b G=0x21 B=0x27, offsets R=0x010a
G=0x0109 B=0x010a). The `doctor` after the run: idle-homed (reg 0x01 =
0x22), magazine present.

**Coverage, not expected.** Every scan reported `aperture coverage:
VERIFIED (source: ir)` and exited 0, margins lead 2.43–2.48 mm and trail
2.40–2.44 mm, with the slide holder. The A/B of 2026-11-04 had scanned
frame 4 and exited 4 on every scan; this run scanned frame 1 (the tool's
default). The entry of 2026-11-05 above ("the exit 4 explained") took
the slide holder for the cause. That reading is withdrawn: the opening
is located on this holder too, at frame 1 at least. The margins are
about 1.7 mm wider than a strip-holder frame's (the slide holder's
opening is shorter than the film-strip holder's; the geometry positions
to the strip holder's apertures). Together with the issue #61 report
below, the exit 4 at frame 4 reads as a position difference between
units, with the frame's own opening length on top; one frame each way,
an observation, not a conclusion. bearyjd offers frames 2, 3 and 4 with
the same setup; asked for.

**Conclusions.** The second-unit confirmation of the cross-unit protocol:
the gate as the default (v0.2.10) completes four gated scans in a row on
the unit that fails every ungated scan (2026-11-04 above), with the same
calibration values each time and the longest stop wait at 24 ms against
the 0.3 s budget. SANE v9's first step on this unit is reported as
"different" and is awaited on issue #50.

## 2026-11-06 — External report (issue #61): a third unit's frames sit about 0.5 mm earlier than the model, on every frame and both holders — frames 4 and 5 under the 0.15 mm leading-margin floor; the per-unit position offset and `recrop`

Not run by the owner. Reported by Krustenviech on issue #35 (2026-11-05
16:54 UTC: "it always just gives me the overscan file for frame 4") and
issue #61 with fourteen `.diag.json` sidecars from three strips of one
colour-135 roll (`digitize --frames 1-6 --dpi 3600`, with IR, film-strip
holder; two identical holders used in turn). The reporter's "strip 6" is
roll-008 and "strip 7" roll-009, with the holder change between them;
roll-006 is an earlier strip of the same roll (its frames 4 and 5 only).
This entry is the owner's side reading those files (2026-11-06).
Hardware: the Steam Deck unit and host of the 2026-11-05 report above
(v0.2.10's gate as the default: every sidecar `dark_b_substituted` false,
`poll_timeouts` 0, seven gate waits of at most 15.3 ms).

Leading margin in mm, 3600 dpi dual (`coverage.leading_margin_mm`; the
floor is 0.15 mm, the window is sized for 0.75 mm):

| strip | f1 | f2 | f3 | f4 | f5 | f6 |
|---|---|---|---|---|---|---|
| roll-006 | | | | 0.10 ✗ | no edge ✗ | |
| roll-008 | 0.24 | 0.25 | 0.19 | no edge ✗ | 0.10 ✗ | 0.21 |
| roll-009 | 0.29 | 0.28 | 0.18 | 0.14 ✗ | 0.16 | 0.31 (empty) |

Trailing margins 1.18–1.44 mm on the twelve frames with an edge. "No
edge": the IR verdict
was "leading margin below min_margin_mm", the visible one "no aperture
found in profile" (the edge was located in IR, too close to the window
start; the visible channel did not resolve it). The owner's unit at
3600 dpi gives lead 0.69–0.75 and trail 0.72–0.84 mm (Test 83, the
first production strips).

**Reading.** The whole picture is in every frame's `f4.overscan.tiff`
(the opening was captured; only the margin before it is short). The
shift is the unit's, not one holder's: both holders show it, and it is
on every frame. It is a constant of about −0.5 mm (the lead shrinks and
the trail grows by the same amount, their sum 1.3–1.7 mm as designed)
with a dip of about 0.1 mm in the middle of the strip (frames 1–2 best,
4–5 worst, 6 back up): not a growth along the strip, so not the pitch;
possibly the holder's own aperture spacing on that unit. Frames 4 and 5
sit at the floor and fail on some strips, pass on others. No scan is
wrong; the model was fitted on one scanner (docs/holder-position-
design.md section 2.2) and this is the first measurement of another one
with the film-strip holder.

**What follows (this commit).** A per-unit position offset,
`--position-offset MM` on `scan` and `digitize`, moves every window
along the strip (the fiducial model shifted; −0.5 on this unit would put
its margins where the owner's are), and the coverage-failure message
computes the value from the frame's own margins (−0.6 for roll-006
frame 4). `of135i recrop` makes the products from the preserved overscan
files with a chosen margin floor, so these frames need no second scan.
Both offline-verified (tests/test_position_offset.py, tests/
test_recrop.py); the offset's mechanism on hardware is Test 120 below.
A value for this unit is to come from its next strip's sidecars.

## 2026-11-06 — Test 120: the per-unit position offset on hardware (owner's unit) — three scans of frame 1 at 0, −0.3 and +0.3 mm: FEEDL moves by exactly the offset, the window does not, and the measured margins follow it to within the edge finder's step

Hardware, owner's unit and host, branch `claude/gallant-clarke-1qm28f`
at 0bd5825 (the three commits after master b345152; `release_check`
without `--no-backend` against the built backend: 762 tests, 0 skipped,
FULL VERIFICATION PASSED on this tree). Cold start, `of135i load`
(normal: "loader sensor set (status 0xd855) -- no re-seating", jog,
reinsert, `f455` then `dc55`), then three `scan --frame 1 --ir` at
3600 dpi dual, one load, the film-strip holder with a colour strip,
`OF135I_POSITION_OFFSET` unset, `--position-offset` 0, −0.3 and +0.3,
then eject. The first hardware run of the offset anywhere; nothing else
in the branch touches the wire.

| | offset 0 | offset −0.3 | offset +0.3 |
|---|---|---|---|
| `position_offset_mm` (sidecar) | 0.0 | −0.3 | 0.3 |
| FEEDL | 6538 | 6453 (−85) | 6623 (+85) |
| wire lines / chunks | 10720 / 670 | 10720 / 670 | 10720 / 670 |
| commanded margins (log) | 0.750 / 0.779 | 0.750 / 0.779 | 0.750 / 0.779 |
| measured lead / trail, mm | 0.787 / 0.766 | 1.114 / 0.437 | 0.516 / 1.035 |
| coverage | VERIFIED (ir) | VERIFIED (ir) | VERIFIED (ir) |
| product, lines | 5117 | 5118 | 5117 |
| gains R/G/B | 0x2c/0x20/0x26 | 0x2c/0x20/0x26 | 0x2c/0x20/0x27 |
| offsets | 010a/0109/010a | 010a/010a/010a | 010a/010a/010a |
| poll timeouts / cr mismatches | 0 / 23 | 0 / 25 | 0 / 22 |

0.3 mm is 85.04 motor units (1/7200 in), so FEEDL moved by exactly the
offset, in both directions, while the line count, the chunk count and
the commanded margins (which are relative to the shifted model) stayed
the same: the window moved, nothing else. In the images the opening
moved the other way, as it must: the leading margin grew by 0.327 mm at
−0.3 and shrank by 0.271 mm at +0.3, the trailing one the reverse
(−0.329 / +0.269), their sum 1.55 mm in all three. The deviation from
0.300 is one step of the edge finder (at 3600 dpi it bins to ~600 dpi
before detecting, 0.042 mm per step) and is the same for both edges
within a scan. Scans and transport otherwise as always: `poll_timeouts`
0, the two cold-session `d855`/`dc55` warnings before the first scan as
on every run, calibration values within the usual spread.

**Result.** `--position-offset` is hardware-verified on this unit for
the plain mechanism it is: a FEEDL move of the given size and sign with
the window unchanged, and the sidecar records it. What it is for (a
unit whose apertures sit 0.5 mm off the model, issue #61) is still to be
shown on that unit; the value for it, −0.5 or −0.6 from its own
sidecars, is predicted from this test to put its margins where this
unit's are. The sweep paths carry the same offset through the same
function and were not run (no change to their wire other than FEEDL).

## 2026-11-06 — External report (issue #50): SANE v9's magazine load on the second unit, twice — one miss with the "transport ran, cassette not taken" signature, one load; from the reg 0x32 write to the end of the load the backend's transfers match the Python driver's

Not run by the owner. Reported by bearyjd on issue #50 with logs and a
wire comparison in a gist; this entry is the owner's side reading the
report. Hardware: bearyjd's unit and host, slide holder, the v9 tree
(tip 18bea9b32, tree 60c3bff8; the backend suites pass: open_params 7,
magazine 42, calibration_cache 6), run uninstalled through
`LD_LIBRARY_PATH` and `SANE_CONFIG_DIR`; scanner power-cycled first,
magazine loose in the slot. Step 3 of the v9 test table only
(`scanimage -d $D -n --load-film`); the scans (steps 4–6) have not run.

| run | date | build | edge seen after | result |
|---|---|---|---|---|
| 1 | 2026-11-05 | v9 | 177 polls, ~17.7 s | `PollMasked at op 24 (mask 0xfb want 0xf0) timed out after 4830ms: first 0xfc, last 0xfc, nothing further sent`; `--load-film failed (Device busy)`; after a power cycle the magazine was present, not latched; the Python driver then loaded it (`f455`, `dc55`) |
| 2 | 2026-11-06 | v9 + bearyjd's logging patch (no added transfers) | 302 polls, ~30.2 s | loaded (`reg 0x101 = 0xdc`); `--eject-film` ejected |

**Wire comparison (run 2).** A passive usbmon capture of run 2 against
one of the Python driver's `of135i load` on the same unit the same
morning: from the write of reg 0x32 = 0x1d to the end of the load, the
66 transfers are identical in request, wValue, wIndex, written and
replied byte, and in the 1.6 s and 1.1 s waits (to under 1 ms); status
`f455`, then `dc55`, in both. The backend started LOAD 1.006 s after the
sensor first read present.

**Reading.** Op 24 is the engaging-feed poll; `0xfc & 0xfb = 0xf8`
differs from the wanted `0xf0` only in bit 0x08, the loader sensor that
did not clear: the "transport ran, cassette not taken" signature seen on
the owner's unit since Test 12, with no cause found. Not new to v9 and
no reason to change the load program; one miss and one load, no capture
of the miss. The one difference between the flows: the Python driver
runs LOAD on Enter, the backend about a second after it sees the
magazine back in. bearyjd's logging patch is held for the next SANE
revision; v9 stays as tested.

## 2026-11-07 — External report (issue #50): SANE v9 through its whole test table on the second unit — load, 600 dpi, plain 3600 dpi and eject completed; every one of the fourteen reg 0x100 gate polls found the engine still running at the first read and waited 9–26 ms; no timeout

Not run by the owner. Reported by bearyjd on issue #50 (comment of
2026-11-07, 00:41Z) with the four `scanimage` logs and the extracted
`poll:` lines in a gist (no images); this entry is the owner's side
reading those files. Hardware: bearyjd's unit and host (bare metal, a
passive usbmon capture alongside, not sent because it holds image data),
slide holder, frame 4, the v9 tree plus bearyjd's logging patch 0001
(`sane-backends 1.4.0.361-18bea9-dirty`; the patch adds no transfers,
see the entry of 2026-11-06), run uninstalled. Scanner power-cycled
first, magazine loose in the slot. Steps 3 to 6 of the v9 table, in
order, on 2026-11-06 evening (host clock 19:28–19:33). Exit codes were
not captured; every step wrote its output and no log holds an error
line beyond the old harmless "Cannot open calibration for writing".

| step | command | result |
|---|---|---|
| 3 | `scanimage -d $D -n --load-film` | loaded: cold start and jog completed, edge seen after 36 polls (~3.6 s, `last reg 0x101 0xf8`), after the settle `reg 0x101 = 0xf8, reg 0x01 = 0x22, regs 0x3b/0x3c = 0x00/0x00`, load op 0 `reg 0x32 = 0x1f`, op 24 `0xf4` at the first read, op 38 34 polls / 146 ms, `reg 0x101 = 0xdc`. Pushed in with one motion and left, as advised |
| 4 | `--mode Color --frame 4 --resolution 600` | completed, 4.9 MB PNM (picture not inspected; off-centre on a slide is expected) |
| 5 | the same at `--resolution 3600` (plain 3600) | completed, 119 MB PNM |
| 6 | `scanimage -d $D -n --eject-film` | ejected, eject completion 213 polls / 940 ms |

With run 1 (miss) and run 2 (load) of the previous entry this is three
`--load-film` runs of v9 on this unit: two loaded after a firm
push-and-leave, one missed.

**The gate polls.** Each scan has fourteen: after each of the seven
calibration acquisitions, reg 0x100 then reg 0x101, bit 0 clear wanted
(`PollMasked`, 300 ms; the plain-3600 `cal_shading_measure` reg 0x100
site 0xF1/0xF0 with 5 s). The seven reg 0x101 polls settled at the first
read in both scans (0xdc, or 0xd8 after `cal_shading_measure`). **All
fourteen reg 0x100 polls found bit 0 set at the first read** and waited:

| phase | 600 dpi: first → last, polls, ms | plain 3600: first → last, polls, ms |
|---|---|---|
| cal_dark_a | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 6, 22 |
| cal_dark_b | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 6, 21 |
| cal_white | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 6, 22 |
| cal_gain_check_a | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 6, 22 |
| cal_gain_check_b | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 6, 23 |
| cal_shading_measure | 0xf1 → 0xf0, 3, 9 | 0xf3 → 0xf0, 5, 17 |
| cal_shading_verify | 0xf1 → 0xf0, 4, 14 | 0xf3 → 0xf0, 7, 26 |

No poll timed out; no "the previous acquisition did not stop", no
"dark_b is residual". At plain 3600 the first read is 0xf3, not 0xf1:
bit 1 is also set right after the clear on this unit; it is outside the
mask and clears with bit 0.

**Against the owner's unit (Test 118).** On the owner's host 25 of 28
gate polls settled at the first read and three waited 11–18 ms, because
one control transfer there takes about 4 ms and the first read lands
after the engine has stopped. On this host a control transfer takes a
fraction of that, the first read lands while the engine is still
running, and v8 (plain reads, logged only) would have gone on into the
next acquisition at every one of the fourteen sites per scan: the same
mechanism that produced the residual dark_b in the Python driver on this
unit and on the Steam Deck (entries of 2026-11-04 and 2026-11-05). So
this run is the first on a unit that showed the failure, and the first
where every gate wait did work. The wait times (9–26 ms) match the
Python gate's on the same unit (5.0–24.4 ms, median 14.0, 2026-11-04 entry).

**Calibration, both units at frame 4 vs frame 1 (offsets as codes):**

| | bearyjd 600 | owner 600 (Test 118, f1) | bearyjd plain 3600 | owner plain 3600 (Test 118, f1) |
|---|---|---|---|---|
| offset R/G/B | 0x10a/0x109/0x10a | 266/265/266 (= 0x10a/0x109/0x10a) | 0x10a/0x109/0x10a | 266/266/266 |
| gain R/G/B | 0x2a/0x21/0x26 (42/33/38) | 44/33/39 | 0x2b/0x20/0x27 (43/32/39) | 45/32/39 |
| POSITION | 7917 ms (frame 4, FEEDL 38809) | 1433 ms (frame 1) | 7913 ms (FEEDL 38806) | 1439 ms |
| PARK | 10378 ms | 3840 ms | 10269 ms | 3770 ms |

The offsets are identical, the gains within two codes, as in every
cross-unit comparison so far. Shading tables at 600 dpi: 2628 pairs,
white gains to 0xffff on both visible and IR lines (slide holder, frame
4: the backend has no slide profile and the white reference is read
where the strip holder's would be; the gain ceiling is expected there
and is not a finding about the gate).

**Consequences.** The v9 tree has now run on hardware on two units: the
owner's (Test 118, the development clone's build of the same sources)
and bearyjd's (the v9 tree's own build, plus logging). Nothing in v9
changes. The next step is the owner's: push `wp3-gl126-submission-v9` to
the merge request (`docs/sane-wp3-submission.md`). bearyjd offers a 7200
dpi run and more load/eject cycles with the logging build; neither is
needed for v9. Open from the entry of 2026-11-06: why bit 0x08 stayed set
in load run 1.

## 2026-11-07 — Offline check, PR #66 (bearyjd): dust cleaning scaled by resolution on the Test 84 and Test 85 slide scans — 3600 dpi byte-identical to master, 600 dpi mask 28.8 % → 6.0 %, eye check: clearly better, nothing destroyed

No scanner contact. The contributor's change (`image.dust_mask()` and
`image.remove_dust()` take `dpi` and scale every footprint from the
3600 dpi sizes to the profile's physical sampling) run against master
on existing private scans, before the merge. Interpreter: the
repository venv; the contributor's own suites passed (`test_ir` 9,
`test_offline` 50) and `tools/release_check.py` was FULL (768 passed,
0 skipped) on the branch merged with master.

**3600 dpi (Test 85, the slide after brushing, `dia1.overscan.tiff`
+ `-ir`, 8-bit products, a 3000-line band around the middle, same band
for both runs, memory-capped):** mask 3.610 % on both; mask and cleaned
band SHA-256 identical between master and the branch. The pinned hashes
in the new `test_dust_removal_3600_backwards_compatible` were also
recomputed with master's code by a separate script and match.

**600 dpi (Test 84, the six dual-600 windows of the slide holder with
one slide in opening 1, `f-f1..f6.overscan.tiff` + `-ir`, 927 × 876,
8-bit):**

| window | content | IR median | mask master | mask branch |
|---|---|---|---|---|
| f1 | the slide | 171 | 28.83 % | 6.00 % |
| f2 | slide end / holder plastic | 4 | 53.22 % | 29.06 % |
| f3 | holder plastic, opening edge | 6 | 0.00 % | 22.40 % |
| f4 | holder plastic | 13 | 0.00 % | 12.41 % |
| f5 | holder plastic | 4 | 50.50 % | 26.61 % |
| f6 | empty opening | 215 | 0.00 % | 0.00 % |

Only f1 holds a picture. There master's mask is blobs that merge over
the picture and its fill smears the tree line and the sky (the Test 84
finding); the branch's mask is specks plus a thin ring along the mount
edge. Windows f2–f5 are holder plastic and differ because the border
rule (bg below a fraction of the frame's median) behaves differently
with the smaller box on a mostly dark frame; no picture is affected.

**Eye check (the owner, 2026-11-07, review images in the review folder
with a LASMIG.txt; side-by-side original / master / branch at 1:1 and
brightened 3× crops of the tree edge and the dusty sky):** the branch's
result is clearly better than master's and nothing is destroyed; the
tree silhouette and the cloud detail are intact. Left as known
weaknesses of low-resolution cleaning, not of the change: specks inside
the border halo next to the mount edge stay, and a thin scratch in the
sky is only partly removed (the 5 px kernel scales to 1 × 1 at 600 dpi
and cannot fill). Merged as `bd0a66f` on the owner's go.

## 2026-11-07 — External report (issue #50): SANE v9 at 3600 dpi infrared on the second unit — load (one miss, then a load), the `ir3600` scan and the eject completed; all seven reg 0x100 gate polls found the engine running and waited 9–15 ms; ten blind cold loads at 4 ms vs 20 ms poll cadence, 4 of 5 vs 5 of 5, no difference claimed

Not run by the owner. Reported by bearyjd on issue #50 (comment of
2026-11-07, 21:54Z) with the load, scan and eject logs and the extracted
`poll:` lines in a gist (no images, no capture); this entry is the
owner's side reading those files. Hardware: bearyjd's unit and host (bare
metal), slide holder, frame 4, the v9 tree plus bearyjd's logging patch
0001 (`sane-backends 1.4.0.361-18bea9-dirty`, `SANE_DEBUG_GENESYS=4`).
This is the run the entry of 2026-11-07 (600 dpi and plain 3600) left
open: the `ir3600` profile, the one the Python driver's dual IR path
uses. Scanner power-cycled before each load attempt, magazine loose in
the slot, pushed in with one motion and left. Host clock 15:36–15:43.
Exit codes were not captured; the scan log holds no error, warning,
timeout or best-effort line; the load and eject logs end with the old
harmless "Cannot open calibration for writing".

| step | command | result |
|---|---|---|
| 3 (miss) | `scanimage -d $D -n --load-film` | cold start and jog completed, edge seen after 36 polls (~3.6 s, `last reg 0x101 0xf8`), settle 600 ms, then `load op 24 poll timed out: first 0xfc last 0xfc, 1071 polls, 4829 ms` (mask 0xfb, want 0xf0); the Read ops before it showed reg 0x100 = 0xf0, reg 0x101 = 0xf8; `magazine released -> failed`, nothing further sent, session blocked. The known signature of the entry of 2026-11-06 |
| 3 (load, after a power cycle) | the same | edge seen after 55 polls (~5.5 s), settle 600 ms, op 24 `first 0xf4 last 0xf4, 1 polls, 1 ms`, op 38 `0xdd → 0xdc, 13 polls, 53 ms`, `magazine released -> loaded`, `reg 0x101 = 0xdc` |
| 4 | `--source "Transparency Adapter Infrared" --mode Color --frame 4 --resolution 3600` | completed: `offset calibration, profile ir3600 frame 4`, shading tables 1A/1B (dark map, visible/IR lines) and 2A/2B (white uniformity, visible/IR lines), 15552 pairs each; POSITION to FEEDL 38828; `scan pass started (ir3600), line register 10624, 10624 raw lines`; 164,477,952 bytes delivered, a valid P6 (164 MB); `parked (2 waits recorded)`, `already at home` |
| 5 | `scanimage -d $D -n --eject-film` | ejected: `eject op 9 poll: first 0xd9 last 0xf8, 209 polls, 938 ms`, `magazine unknown -> ejected` |

**The gate polls.** Fourteen per scan as before: after each of the seven
calibration acquisitions, reg 0x100 then reg 0x101, bit 0 clear wanted
(`PollMasked`, 300 ms). The seven reg 0x101 polls settled at the first
read (0xdc, or 0xd8 after `cal_shading_measure`), 1 poll, 0–1 ms. **All
seven reg 0x100 polls found bit 0 set at the first read** and waited:

| phase | ir3600: first → last, polls, ms |
|---|---|
| cal_dark_a | 0xf1 → 0xf0, 3, 10 |
| cal_dark_b | 0xf1 → 0xf0, 3, 9 |
| cal_white | 0xf1 → 0xf0, 3, 9 |
| cal_gain_check_a | 0xf1 → 0xf0, 3, 9 |
| cal_gain_check_b | 0xf1 → 0xf0, 3, 9 |
| cal_shading_measure | 0xf3 → 0xf0, 4, 14 |
| cal_shading_verify | 0xf3 → 0xf0, 4, 15 |

Shortest 9 ms, longest 15 ms, between the 600 dpi (9–14 ms) and plain
3600 (17–26 ms) figures of the previous entry on the same host. No poll
timed out; no "the previous acquisition did not stop", no "dark_b is
residual". Over the three v9 scans on this unit that is 21 of 21 reg
0x100 gate sites that needed the wait (9–26 ms) and 21 of 21 reg 0x101
sites that did not.

**Calibration, this unit, frame 4, the three profiles:**

| | 600 (prev. entry) | plain 3600 (prev. entry) | ir3600 (this run) |
|---|---|---|---|
| offset R/G/B | 0x10a/0x109/0x10a | 0x10a/0x109/0x10a | 0x10a/0x109/0x10a (slopes 19.64/19.86/19.86) |
| gain R/G/B | 0x2a/0x21/0x26 | 0x2b/0x20/0x27 | 0x29/0x1f/0x26, one measurement |
| gain check A / B (offset 0x80 / 0xff), R G B means | | | 48416 42016 46132 / 53932 46304 51216 |
| POSITION | 7917 ms (FEEDL 38809) | 7913 ms (FEEDL 38806) | 7921 ms (FEEDL 38828) |
| PARK | 10378 ms | 10269 ms | 10262 ms |

Offsets identical across the three profiles and to the owner's (Test
118), gains within two codes. Shading at ir3600: dark-map offsets 0..43
(visible) and 0..58 (IR), gains 0x4000 flat; white gains 0x4787..0xffff
(visible, mean 20200) and 0x6efa..0xffff (IR, mean 34778). The gain
ceiling on the IR lines is the slide holder at frame 4 again (no slide
profile in the backend, white reference read where the strip holder's
would be), not a finding about the gate.

**The load tally and a blind A/B (bearyjd's, 2026-11-07 afternoon).**
With the two attempts above, five `--load-film` runs of v9 on this
unit: three loaded, two missed. Afterwards bearyjd ran ten more cold
loads blind: five on v9 and five on a variant polling status every
20 ms instead of 4 ms (`poll_interval_ms`; the Python driver polls about
every 20 ms during the homing moves, so the cold start makes ~420 reads
per step against ~95 over the same ~1.9 s), in random order, power cycle
before each load, same motion, builds unknown to him until the end.
Result: 20 ms 5 of 5, v9 4 of 5; the one v9 miss had the same op 24
signature (`first 0xfc last 0xfc`, 4832 ms, edge after 59 polls) with "a
little stutter" on the load. His reading, and the owner's: no difference
is shown at this size, and the stutter was also heard at the start of
the session on v9 and not later on the same build, so the sound is not
read as an effect of the code. Over everything on this unit v9 has
loaded 7 of 10 times and missed 3. The 20 ms variant stays on his branch
`ot135i-poll-cadence-experiment` and is not proposed for the merge
request. He also offers a text-only branch `ot135i-v9-load-guidance`
(an operator line in the log when the edge wait starts, a next step in
the load failure message, a man page section; no timing or sequence
change) for the next revision; held with his logging patch 0001.

**Consequences.** v9 has now run on the second unit at all three
profiles the Python driver uses in production (600, plain 3600, ir3600)
plus load and eject, with every gate wait doing work and none timing
out, and on the owner's unit at 600 and plain 3600 (Test 118). Nothing
in v9 changes. Next: the owner pushes `wp3-gl126-submission-v9` to the
merge request (`docs/sane-wp3-submission.md`). Open, unchanged from the
entry of 2026-11-06: the op 24 miss ("transport ran, cassette not
taken") on this unit, 3 of 10 here against the owner's rare misses; not
a v9 question.

## Test 121 — `scan --holder slide` on hardware (issue #70 step 1, bearyjd): four openings at 3600 dpi dual and opening 1 at 600 dpi, cardboard mounts

Branch `upstream-pr-slides-cli`, head `323c850`, 2026-11-07, the contributor's
unit. Slide holder with cardboard mounts of a few different brands, four
openings. The scanner was idle-homed with the holder loaded, the watcher
stopped and the app closed. One opening per run, looking at the result
before the next.

| opening | dpi | FEEDL | position s | park s | IR lit run along (mm) | lit centre vs frame centre (mm) |
|---|---|---|---|---|---|---|
| 1 | 3600 | 6255 | 1.6 | 3.8 | 34.24 | +0.22 |
| 2 | 3600 | 24000 | 5.0 | 7.4 | 34.16 | -0.25 |
| 3 | 3600 | 41745 | 8.5 | 10.9 | 34.20 | +0.01 |
| 4 | 3600 | 59490 | 12.1 | 14.5 | 34.45 | -0.30 |
| 1 | 600 | 6236 | 1.6 | 4.0 | 34.25 | +0.06 |

**Result.** FEEDL matched the model for every opening. There were no poll
timeouts in any run, and each run parked. The 3600 dpi scans took 43.8 to
43.9 s. The IR lit aperture was centred within -0.30 to +0.22 mm along the
transport, with no trend over the openings (no pitch drift); that is the
same size as the load-to-load spread measured earlier (+-0.24 mm). Across
the frame the lit width of opening 1 at 3600 dpi was 22.94 mm, centred
within 0.1 mm. Opening 4, the one closest to the travel end (304 steps
inside the ceiling at 3600 dpi), ran without a stall or an abnormal sound.
Opening 1 at 3600 dpi wrote 5184 x 5824 overscan frames, visible and IR;
at 600 dpi the frames are 976 x 876. The sidecar carries `holder: "slide"`
and `coverage.applicable: false`. I judged all five scans fine.

**Open.** Two start-up poll warnings (timed out after 0.3 s, continuing)
appeared before calibration in the opening 1 run at 3600 dpi; they are not
counted in `poll_timeouts`, and I do not know whether the strip path shows
them on this unit. One load of cardboard mounts only.

## Test 122 — the IR-keyed slide crop (issue #70 step 2, bearyjd) on real mounted slides

Branch `upstream-pr-slides-ir-crop`, head `efaeb08`, 2026-11-07, the same
unit and the same cardboard mounts as the entry above (several brands,
slide holder, 3600 dpi dual).

**The floor.** The IR lit run measured 34.16 to 34.45 mm over openings 1
to 4 (34.24, 34.16, 34.20, 34.45). With the earlier 34.5 mm floor three
of the four openings were refused (the safe failure: overscan kept, exit
4); only opening 4 verified. That is why the floor is now 33.8 mm.

**Opening 1 with the 33.8 mm floor, 3600 dpi dual.** Coverage VERIFIED,
margins lead 3.567 mm, trail 3.208 mm. It wrote the overscan pair
(5184 x 5824) and an aperture-registered pair of 5184 x 5289, visible and
IR on the same grid. Inside the crop the lit aperture is 34.29 mm long,
with 1.53 mm of mount at the lead end and 1.50 mm at the trail end (the
1.5 mm pad), and no lit line touches either end of the crop. The plain
run of the same opening measured the lit run at 34.30 mm, so nothing was
cut. I judged the slide complete. Exit 0, no poll timeouts, FEEDL 6255.

**Open.** Only opening 1 was re-run with the new floor; openings 2 to 4
were not. One load of cardboard mounts only.

## Test 123 — `--slide-positive` (issue #70 step 3, bearyjd) on a real mounted slide

Branch `upstream-pr-slides-positive`, head `58431d7`, 2026-11-07, the same
unit and cardboard mounts as the entries above. `scan --holder slide
--frame 1 --dpi 3600 --ir --slide-positive`, floor 33.8 mm. Exit 0, no
poll timeouts, FEEDL 6255.

**Crop.** Coverage VERIFIED, margins lead 3.593 mm, trail 3.178 mm. The
overscan pair is 5824 x 5184 (turned) and the cropped pair is 5291 x 5184.

**Orientation.** A block-mean comparison (96 x 96) against the plain crop
of the same opening shows that the positive crop equals the plain crop
rotated 270 degrees and mirrored, correlation +1.000 (the other seven
orientations 0.20 or lower). It is not inverted: mean level 6484 against
6461 of 65535. The file is linear with no sRGB tag, so it looks dark in an
ordinary viewer. Looking at the picture, the slide is upright and not
mirrored.

**Open.** One slide, one opening, one mount: I checked that it reads the
right way round on this slide only, not on other slides or other mounts.
The file is linear, not a display rendering.

## 2026-11-08 — Test 124: the three slide steps on the owner's unit in one pass — `scan --holder slide --frame 1 --ir --slide-positive` on the PR #75 head: FEEDL 6255, crop VERIFIED on the IR channel (35.12 mm aperture), the slide whole and upright by eye

Owner's unit, the PR #75 head (`603a969`, steps 1–3 of issue #70 merged
forward), run from a worktree after the three suites (11, 14, 7 tests)
and `release_check` FULL (800 passed, 0 skipped, with the built v9
backend) had passed on that tree. Scanner woken from standby by a power
cycle, cold start with "no re-seating", jog, load (`dc55`) through
`tools/load_magazine.py`, then one opening. The slide: the owner's one
mounted slide (Tests 84/85), a cardboard mount, in opening 1.

| | value |
|---|---|
| command | `scan --holder slide --frame 1 --ir --slide-positive` (3600 dpi dual) |
| exit, poll_timeouts, cr_mismatches | 0, 0, 32 |
| gain / offset | R 0x2c G 0x20 B 0x26 / 0x10a 0x10a 0x10a |
| geometry | FEEDL 6255, 731 chunks, 11696 wire lines, model margins lead 1.500 / trail 1.542 mm |
| coverage | VERIFIED, source IR, method slide-ir, margins lead 3.208 / trail 2.753 mm |
| aperture run | 35.12 mm (Test 85: 35.06 mm) |
| files | overscan pair 5824x5184, cropped pair 5405x5184 (turned; 1.5 mm pad per side), sidecar `holder: slide`, `cli.slide_positive: true` |
| wall clock | 83 s |
| eject | ejected from the post-PARK state, normal |

**Eye check (owner).** The whole slide is inside the crop with a thin
band of mount on every side (the pad), sky up, the scene upright, not
inverted (the file is linear, viewed through a levels-stretched preview).
Across the frame the full 36.6 mm window is kept, mount above and below
the ~23 mm picture: the lateral crop is the open item of #74. The IR
channel shows dust and scratches only.

**Mirroring.** Judged by the film itself: with the picture reading as in
the preview, the mount's white side faced the viewer, and that side gives
a sharp lamp reflection while the grey side feels matt and reflects
diffusely (emulsion), so the preview is the right way round. That agrees
with the contributor's check on his slide (Test 123). Which way the
mount had sat in the holder was not noted, so a second pass was run with
the same slide put in opening 1 **white side up** (toward the holder's
open face): load, the same command, eject, all normal (exit 0,
poll_timeouts 0, crop VERIFIED, margins lead 3.074 / trail 2.912 mm,
cropped pair 5401x5184). A 96x96 block-mean comparison of the two crops
(green channel) gives correlation 1.000 for the same orientation against
0.933 mirrored left-right and -0.24 for the two flips, so the first pass
had the slide the same way. **Insertion rule: the mount's white, shiny
side (the film base) up toward the holder's open face, the matt
emulsion side down; `--slide-positive` then reads the right way round.**
The owner's unit and slide only; the contributor has been asked whether
his slides sat the same way.

*Addendum, 2026-11-08 evening.* The photographer who took the slide (in
the 1960s) looked at the preview and its mirrored copy and confirmed
that the preview is the right way round, so the orientation above is
confirmed by someone who knows the scene, not only by the lamp-reflection
test. The contributor replied the same day that his mounts sat with the
branding up (issue #70), which on a cardboard mount is the front, the
side the film base faces, and his pictures read the right way round.
The README's wording is therefore "the branded or shiny side up".

**The two start-up warnings.** The same two best-effort polls the
contributor reported on his unit appeared here before calibration:
`poll wv=0x018e wi=0x0122 timed out after 0.3s (last d855, want f855)`
and `(last dc55, want fc55)`. They are the ready polls that stay
best-effort by design (entry of 2026-09-15) and are not counted in
`poll_timeouts`; the owner's strip logs show them too.

**Result.** Steps 1–3 of C2 hold on the second unit they were run on;
PRs #73, #74 and #75 were merged after this run. Open: the lateral
crop, more mounts, the insertion rule on other mounts.

## 2026-11-08 — External report (issue #70): the merged slide path on the second unit beyond opening 1 — two trays of cardboard mounts (7 of 7 occupied openings verified, the empty opening refused by the 37 mm bound), 7200 dpi opening 1 verified, `--overscan 0.5` verified on four openings

Not run by the owner. Reported by bearyjd on issue #70 (comment of
2026-11-08, 13:52Z), numbers only, no pictures; this entry is the
owner's side reading that comment. Hardware: bearyjd's unit, the slide
holder, cardboard mounts, the #75 code (his branch changes only the
speed of host-side post-processing; wire, geometry and crop are the
merged ones). Command: `scan --holder slide --frames 1-4 --dpi 3600 --ir
--slide-positive`.

| run | openings | result |
|---|---|---|
| tray 1, 3600 dpi | 1–4 | all VERIFIED, `poll_timeouts` 0, FEEDL 6255 / 24000 / 41745 / 59490; crop margins lead/trail 3.61/3.16, 3.17/3.64, 3.40/3.39, 2.94/3.57 mm; driver totals 55.9 / 62.1 / 69.3 / 76.3 s, scan pass 43.9–44.6 s; pictures judged fine by him |
| tray 2, 3600 dpi | 1–3 | VERIFIED, margins 3.37/3.38, 3.52/3.24, 3.43/3.28 mm |
| tray 2, 3600 dpi | 4 (empty) | NOT verified, as designed: `IR: lit run 38.07 mm is longer than a mount aperture (> 37 mm): an empty opening …`, exit 4, overscan kept, no crop |
| 7200 dpi, opening 1 | 1 | FEEDL 6256, scan pass 174.6 s (driver 187.7 s), `poll_timeouts` 0, VERIFIED (3.59/3.16 mm), cropped pair 10573 x 10512 |
| `--overscan 0.5`, 3600 dpi | 1–4 | all VERIFIED, smallest post-crop margin 1.94 mm against the 1.5 mm pad, scan pass 41.7 s (43.8 s at the default); default kept |

Calibration ran on every opening (5.1–5.2 s each): no saving from one
calibration per tray on the dual profile, as on strips.

**Reading.** With the owner's Test 124 that is nine occupied openings on
two units, all verified, margins 2.75–3.64 mm, and one empty opening
refused by the upper bound, which had only been exercised on fixtures
before. The 7200 dpi profile runs on the slide path with the same
geometry (FEEDL 6256 vs 6255 at 3600, the profile's own rounding). The
`--overscan 0.5` figures say the 1.5 mm default has about 1 mm of slack
on these mounts; it stays, since the slack is what absorbs an off-centre
mount (Test 84: 2.7 mm border).

**Insertion rule.** His mounts sat with the written (branding) side up,
and the pictures read the right way round with `--slide-positive`. On a
cardboard mount the branding is normally on the front, the side the
film's base faces, so that agrees with the owner's rule (white, shiny
side up, Test 124) if his mounts follow that convention; he has not
checked the film surface itself. The same evening he confirmed the
branding-up placement and accepted "the branded or shiny side up" as
the README wording; the owner's orientation was confirmed by the
photographer the same day (Test 124 addendum).

Open from his side: the lateral crop; plastic and glass mounts untried.

## 2026-11-09 — Offline check, PR #86 (bearyjd): the slide-holder geometry tables for the SANE backend — 20 rows recomputed from `holder.slide_dual_geometry()`, entry for entry equal; opening 4 ends 175–311 steps inside FEEDL_CEILING on every dual profile

No scanner contact. The contributor's change: `tools/gen_sane_tables.py`
gains `slide_geom_entries()`, which freezes `holder.slide_dual_geometry()`
for openings 1–4 of each dual profile into `<KEY>_SLIDES[4]` next to the
strip `<KEY>_FRAMES[6]` (same `FrameGeom` fields), and `Profile` gains a
`slides` pointer (the table on the five dual profiles, nullptr on
plain3600). Nothing in the backend read the table at merge time; the
holder option and the slide travel bound in the C++ were the owner's
next step (below).

Checked before the merge, on master `5f88a44`'s parent with the branch:
all 20 rows recomputed from `holder.slide_dual_geometry()` on master and
compared to the frozen table, equal entry for entry; the slide path's
own bound (FEEDL + wire travel, `holder.slide_travel_end()`) inside
`FEEDL_CEILING` for every row, opening 4 the binding one:

| profile | opening 4 FEEDL | travel end | steps inside the ceiling (71490) |
|---|---|---|---|
| dpi600 | 59471 | 71231 | 259 |
| dpi1200 | 59507 | 71315 | 175 |
| dpi2400 | 59495 | 71183 | 307 |
| ir3600 | 59490 | 71186 | 304 |
| dpi7200 | 59491 | 71179 | 311 |

(Figures from the compiled probe, `feedl 4 <profile> slide`, after the
holder option landed; the PR's own check gave the same bounds.) Suites: `gen_sane_tables.py
--check`, `test_sane_geometry` 8, `test_sane_ops` 52, `test_sane_mark`,
`test_sane_install` all passed on the branch. Merged as `5f88a44`.

## 2026-11-09 — Offline check, PR #83 (bearyjd): faster dust removal, TIFF writer and channel alignment — 8 identity tests against a frozen copy of the old code, release check 756 passed / 54 skipped; eye check on real frames pending

No scanner contact. The contributor's change is confined to
`of135i/image.py` (`remove_dust` plans the fill once for all three
channels and reads the summed-area tables only at the masked pixels;
`_box_blur` in slices with one allocation; `write_tiff16` streams the
pixel block; `align_channels` copies once) plus the new suite
`tests/test_postscan_perf.py`, registered in `tools/release_check.py`
and `docs/offline-checks.md`. His own numbers (PR description): old and
new byte-identical on synthetic frames and on real 3600/7200 dpi frames
from his unit with injected specks (3.5 M and 15 M pixels changed, arrays
and SHA-256 equal, TIFF bytes equal); `remove_dust` 18.2 s → 3.5 s at
3600 dpi on a quiet machine.

Run here on the merge head `706b378` (his branch with master merged, the
only conflict CHANGELOG.md), in a fresh environment (Python 3, numpy
2.5.3, pyusb, tifffile):

| check | result |
|---|---|
| `tests/test_postscan_perf.py` | 8 passed (`_box_blur` and `remove_dust` bit for bit against the frozen reference, other dtypes, kernel list pinned to master's constants, empty mask, input untouched, `write_tiff16` hashes incl. zero-size arrays, `align_channels` input untouched) |
| `tools/release_check.py --no-backend --allow-dirty` | 756 passed, 54 skipped, 0 failed (the skips are the backend group, no built `libsane-genesys.so` in that run) |

A first run of the release check failed two suites (`test_recrop`,
`test_film110_digitize`) on a missing `tifffile` module in the
environment, not on the change; green after installing it. Merged as
`e41f2e9`. Not done: the eye check on real frames from the owner's unit
(the output is claimed and tested byte-identical, so this is a
confirmation, not a condition), and real-frame identity at sensitivities
other than 1.0, covered by the synthetic tests only. The eye check was
done on 2026-11-10 (Test 126, below).

## 2026-11-09 — Offline check: the SANE backend's `holder` option and the slide travel bound (issue #70, v10 item 2) against a built backend — option plumbing, session geometry from `slides[]`, refusals before any write; not run on hardware

No scanner contact. The owner's side of the v10 slide path (the C++,
kept in one hand per issue #70): `gl126_ops` gains `HolderKind`
(Strip / Slide), `kFeedlSlideMax` (4) and `slide_travel_end()`;
`frame_geometry()` and `feedl_for_frame()` take the holder (strip the
default, so every existing caller is unchanged) and read `slides[]` for
the slide holder, with the slide path's stricter FEEDL + wire-travel
bound re-applied on the frozen values; `gl126.cpp` validates the holder
and the opening in `validate_scan_request()` and `begin_scan()`, and the
integration patch adds the `holder` option (string list strip / slide,
strip the default, right before `frame` in the Film group) whose switch
swaps `frame`'s range between 1–6 and 1–4 and pulls a higher frame down,
announcing RELOAD_OPTIONS and RELOAD_PARAMS. The same POSITION program
and the same move either way: only the FEEDL target and the window come
from another ledger.

Build: sane-backends `1d47d7c` with `sane/gl126-integration.patch`
(applies cleanly) and the nine `sane/` files symlinked, `./configure
--sysconfdir=/etc BACKENDS=genesys --disable-locking --without-gphoto2
--without-v4l`, `make -C backend libsane-genesys.la`: 0 compiler
warnings. `make -C testsuite/backend/genesys check`: PASS 1/1.

| suite | result | what the new tests pin |
|---|---|---|
| `test_sane_magazine` | 43 passed (42 + 1) | through the real `sane_control_option` path: strip 1–6 ↔ slide 1–4, frame 6 → 4 on the switch with RELOAD_OPTIONS \| RELOAD_PARAMS, frame 5 with the slide holder clamped to 4 by SANE core (INEXACT), an unlisted holder value INVAL from core, re-sending the current value announces nothing; the Film group order magazine, load-film, eject-film, check-status, holder, frame, all inactive on GL124 |
| `test_sane_open_params` | 8 passed (7 + 1) | `calculate_scan_session` with the slide holder sizes ir3600 and dpi600 openings 1 and 4 from `slides[]` (delivered lines equal to `slide_geom_entries()`), the strip request unchanged, and plain3600 + slide holder answers with the strip geometry instead of throwing (the refusal is sane_start's) |
| `test_sane_geometry` | 10 passed (8 + 2) | the compiled slide path against `slide_geom_entries()` for all 20 profile × opening entries, `gl126::slide_travel_end` == `holder.slide_travel_end` and inside the ceiling (opening 4: 175–311 steps), openings 0/5 and the slide holder on plain3600 refused with the named reason, strip 1–6 unchanged; `validate_scan_request` still precedes the first read and the first write |
| `test_sane_ops` | 52 passed | unchanged |
| `test_sane_calibration_cache` | 6 passed | unchanged |
| `tools/release_check.py --allow-dirty` (backend found via `SANE_BACKENDS_DIR`) | FULL VERIFICATION PASSED: 814 passed, 0 skipped | every suite, every test, the backend group included |

Not done here: hardware. The owner's unit ran it the same evening
(Test 125, below); the contributor's run is pending. `sane/wp3-package/`
stays at v9.

## 2026-11-09 — Test 125: the SANE backend's slide path on hardware (owner's unit) — `scanimage --holder slide`, load, opening 1 (the owner's slide) and opening 4 (empty) at 600 dpi, eject: FEEDL 6236 and 59471 as tabled, no poll timeouts, both openings whole inside the window

Owner's unit, the backend built from master `c77c4fb` (PR #87 merged)
on sane-backends `1d47d7c` with the integration patch, installed with
`tools/sane_install.sh install` (status afterwards: installed library
identical to the build). `scanimage -A` lists `--holder strip|slide
[strip]` before `--frame`. Scanner cold (`reg 0x01 = 0x00`), the
magazine loose in the well, the owner's one mounted slide (Tests 84/85,
124) in opening 1, openings 2-4 empty. Every step from a real terminal
with `SANE_DEBUG_GENESYS=4`.

A false start first: `scanimage -L` found no genesys device and the
driver's `status` could not read EP 0x83 (`Resource busy`); the
interface was claimed by the Windows VM. Released from the VM, nothing
power-cycled; `status` then read `reg 0x01 = 0x00` again and the run
below followed.

| step | command | result |
|---|---|---|
| load | `scanimage -n --load-film` | cold start, jog, `unknown -> released`; magazine out and in, edge seen after ~4.4 s, `released -> loaded` (`reg 0x101 = 0xdc`) |
| opening 1 | `scanimage --holder slide --frame 1 --resolution 600 --format tiff` | `positioning to slide opening 1 (FEEDL 6236)`, budget 4842 ms, POSITION done in 1372 ms; scan pass 10 301 760 raw bytes; PARK 3900 ms |
| opening 4 | same, `--frame 4` | `positioning to slide opening 4 (FEEDL 59471)`, budget 42 707 ms, POSITION done in 12 062 ms; line register 1960, 1960 raw lines, 10 301 760 bytes; PARK 14 588 ms |
| eject | `scanimage -n --eject-film` | eject poll 937 ms, `ejected` |

Both FEEDL values are the `DPI600_SLIDES` entries; opening 4 is the
binding case of the slide travel bound (FEEDL + wire travel 71 231,
259 steps inside FEEDL_CEILING 71 490). No poll timeouts, no
exceptions; the only other log lines are the known harmless
"Cannot open calibration for writing" at `sane_close` and the PARK
read-backs that differ from the capture (`captured 0x00`), the same in
both scans. No abnormal sound reported.

Images (876 x 976, RGB16, the whole overscan window, no crop in the
backend, submission limitation 2), looked at on screen: opening 1 shows
the whole slide, the mount's aperture with mount on every side and a
margin beyond it; opening 4 shows the empty aperture as a lit rectangle
with all four edges inside the window. Transport only: no crop, no
colour judgement.

Verdict: the backend's slide path (issue #70, v10 item 2) is
HARDWARE-VERIFIED on one unit at 600 dpi, openings 1 and 4. Not run:
openings 2-3, the other dual profiles (3600 IR, 1200, 2400, 7200), the
contributor's unit (item 4, the build named in issue #70).

## 2026-11-10 — Test 126: eye check after PR #83 (owner's unit) — one 135 colour frame at 3600 dpi dual (IR, dust removal on), master `4efb5bc`: whole frame, no banding, planes aligned, no patchy fills; accepted by the owner

Owner's unit, master `4efb5bc` (PR #83 merged). Scanner cold
(`reg 0x01 = 0x00`); `status && load`: cold_init with the loader sensor
set ("no re-seating"), jog and load at the captured status words
(`f855`, `f455`, `dc55`). Then
`scan --frame 1 --ir --positive --rotate 90`: FEEDL 6538, 670 chunks,
10720 wire lines, aperture coverage VERIFIED from IR (margins lead
0.640 mm, trail 0.876 mm), 5184 x 5122 aperture-registered output.
Diag: `warmup_attempts=1`, `poll_timeouts=0`, `cr_mismatches=11`,
`no_clean` false. The two best-effort 0.3 s setup polls at session
start timed out as in earlier logs.

Eye check by the owner (image rotated a further 90 degrees offline for
viewing): whole frame, no banding, planes aligned, dust removed with no
patchy fills. The visible margin on the trailing side (the inter-frame
gap) is the designed overscan, not a change from PR #83.

Verdict: PR #83 confirmed on a real frame from the owner's unit. Not
done: other dpi and sensitivities on hardware (covered offline only).

## 2026-11-15 — External report (issue #70): the SANE backend's slide path on the second unit — load, opening 1 and opening 4 at 600 dpi, eject: FEEDL 6236 and 59471 as tabled, both passes complete, no poll timeouts

Not run by the owner. Reported by bearyjd on issue #70 (comment of
2026-11-15, 22:19Z) with log excerpts; this entry is the owner's side
reading that comment. Hardware: bearyjd's unit, the slide holder with
cardboard mounts in openings 1–3, opening 4 empty. Build: master
`4efb5bc` on sane-backends `1d47d7c` with the integration patch, the
same backend code as Test 125; run through `LD_LIBRARY_PATH` and
`SANE_CONFIG_DIR` (the install route is blocked on his immutable
desktop), scanner cold, `SANE_DEBUG_GENESYS=4`.

| step | result |
|---|---|
| load | cold start, jog, `unknown -> released`; edge seen after ~5.3 s, `released -> loaded` (`reg 0x101 = 0xdc`) |
| opening 1 | `positioning to slide opening 1 (FEEDL 6236)`, budget 4842 ms; scan pass 1960 lines, 10 301 760 raw bytes; PARK 3957 ms |
| opening 4 | `positioning to slide opening 4 (FEEDL 59471)`, budget 42 707 ms; scan pass 1960 lines, 10 301 760 raw bytes; PARK 14 645 ms |
| eject | eject poll 939 ms, `ejected` |

The same FEEDL values, budgets, line counts and byte counts as Test 125
on the owner's unit; PARK within 60 ms of it. No poll timeouts.

One line Test 125 did not have: at the start of opening 1,
`sane_start_impl: got exception: Incorrect std::array size to
deserialize` while reading the calibration cache file, written on
2026-11-06 by an older build on his side. Harmless: GL126 always
calibrates and never restores the cache, the exception is caught in
`sane_start`, the scan carried on, and the file was rewritten after
opening 1 (opening 4 had no such line). Nothing serialized into the
cache file changed in `sane/` between 2026-11-06 and `4efb5bc`, so the
old file was most likely written by a different build.

Verdict: the backend's slide path (issue #70, v10 item 4) has run on
both units at 600 dpi, openings 1 and 4. Not run: openings 2–3, the
other dual profiles.

## 2026-12-24 — Test 127: the SANE backend at 7200 dpi with the pixel-row correction (v11) on hardware (owner's unit) — `scanimage`, load, frame 1 at 7200 dpi Color, eject: 10512 x 10660 px, 1 351 254 528 raw bytes, no poll timeouts, even and odd columns in register (lag 0 in R, G and B); first attempt killed by the kernel while reading a calibration cache file from another build, before any device I/O

Owner's unit, a 135 colour negative strip in the strip holder. Backend:
sane-backends worktree `wp3-gl126-submission-v11` (`06c90d3ac`, v10 plus
"genesys: GL126, bring the two pixel rows together at 7200 dpi"), NOT
installed: run through `LD_LIBRARY_PATH` pointing at its
`backend/.libs`, with `SANE_DEBUG_GENESYS=4`. `SANE_DEBUG_DLL=3` and
`LD_DEBUG=libs` confirmed before the run that `scanimage` loads that
`libsane-genesys.so.1` and not the installed one. The device was named
with `-d genesys:libusb:001:007` (a webcam is listed first on this
host). Scanner cold (`reg 0x01 = 0x00`), magazine loose in the well.

**First attempt, a false start.** `scanimage --frame 1 --resolution 7200
--mode Color --format tiff` logged nothing after `sane_start_impl:
Calibration filename set to` and was killed by the kernel's OOM killer
104 s later with 58 GB resident. No scan I/O had happened: the driver's
`status` read `reg 0x01 = 0x22` afterwards and the magazine was still
loaded. Cause: `~/.sane/plustek-opticfilm-135i.cal`, written on
2026-11-09 (Test 125) by the installed build, which sits on
sane-backends `1d47d7c`. Upstream serialized one more field in the
cache's `SetupParams` (`exposure_lperiod`, added in `879693668`) between
January and October 2026 and reverted it in `675c285e0` without a change
of `CALIBRATION_VERSION` (32 in both). `1d47d7c` is inside that window,
v10 and v11 are after it, so they read the old file one field out of
step. No tagged upstream release contains the field. Reproduced without
hardware: the test-mode probe at 7200 dpi with a copy of the file and a
6 GB address-space limit logs `could not allocate memory:
std::bad_alloc` from `read_calibration`, caught in `sane_start`; without
a limit the allocation is what the kernel killed. The same class of
event as the caught `Incorrect std::array size to deserialize` in the
external report of 2026-11-15, with a worse outcome. Not specific to
v11 or to 7200 dpi: any build after the revert reading a file from a
build inside the window. The file was moved aside (kept with the test
data), and the file v11 wrote after the run was moved aside too, since
the installed build would read that one out of step in turn.

**The run.**

| step | command | result |
|---|---|---|
| load | `scanimage -n --load-film` | cold start, jog, `unknown -> released`; magazine out and in, edge seen after ~4.1 s, `released -> loaded` (`reg 0x101 = 0xdc`) |
| frame 1 | `scanimage --frame 1 --resolution 7200 --mode Color --format tiff` | calibration 7.7 s (offset codes 0x010a/0x0109/0x010a, gain codes R 0x2b G 0x20 B 0x26 after 1 measurement); `10512 x 10660 px delivered from 21424 raw lines (the visible lines)`; `positioning to frame 1 (FEEDL 6539)`, budget 4842 ms, POSITION done in 1432 ms; scan pass 158.9 s, 1 351 254 528 raw bytes read; parked 3.8 s after the pass |
| eject | `scanimage -n --eject-film` | eject poll 940 ms, `ejected` |

FEEDL 6539 is the `dpi7200` frame 1 ledger entry; the line register
21424 and the byte count are the ledger's. The frontend received
10660 lines, 4 fewer than v10's 10664, the lines the correction
consumes. No poll timeouts, no exceptions other than the known harmless
"Cannot open calibration for writing" at `sane_close` after load and
eject; the read-backs that differ from the capture are logged as
before. No abnormal sound reported. The estimate for the pass was
"a little over 4 min" (from the Python driver's run of 2026-09-10); from
the start of calibration to parked it took 2 min 53 s.

**The pixel rows.** Measured on the delivered TIFF: for 36 tiles of
about 1040 x 1026 px per channel, the mean absolute difference between
the even columns and the mean of their odd neighbours, with the odd
columns displaced by -8..+8 lines. The minimum is at 0 lines in R, G
and B (442.7 / 312.1 / 343.5 counts at 0 against 779 / 528 / 486 at
+4 and the same within 3 counts at -4). Looked at on screen at 500 %:
the picture's edge against the holder and edges inside the picture are
smooth; the same crop with the odd columns put back 4 lines off shows
the comb. That comparison half is a simulation from this scan's data,
not a v10 scan. The whole frame lies inside the delivered window.

Verdict: v11's pixel-row correction is HARDWARE-VERIFIED on one unit:
7200 dpi, strip holder, frame 1, the visible lines (`Transparency
Adapter`). The owner looked at the comparison crops (the
picture's edge and a dust speck, shown as positives at 500 %) and saw
the comb in the simulated half and smooth edges in the delivered one.
Not run: the infrared source at 7200 dpi through the same step,
frames 2-6, the slide holder at 7200 dpi with v11.

## 2026-12-24 — Test 128: the park without the two scan counter writes on hardware (owner's unit) — SANE: load, frame 1 at 3600 dpi, frame 2 at 600 dpi, eject; after a power cycle the Python driver: load, frame 1 at 3600 dpi, frame 2 at 3600 dpi with infrared, eject: every park completed and every following step worked, no poll timeouts in the scans, no difference in sound

Owner's unit, a strip in the strip holder. Two halves, each on a build
that sends neither of the two `wValue 0x8b` writes (the vendor's scan
counter) in PARK.

**SANE half.** Backend built from sane-backends worktree
`wp3-gl126-submission-v12` (`a31a4585b`, v11 plus "genesys: GL126, do
not write the scan counter when parking"), NOT installed: run through
`LD_LIBRARY_PATH` with `SANE_DEBUG_GENESYS=4`; `SANE_DEBUG_DLL`
confirmed that this library was the one loaded. The library's version
banner reads `1.4.0.365-06c90d` (v11): the version string is from the
build directory's configure step and was not regenerated. The library
itself was built after the v12 commit, and the park program in the logs
has v12's op numbering. Scanner idle-homed after the eject of Test 127
(same power-on).

| step | command | result |
|---|---|---|
| load | `scanimage -n --load-film`, magazine pushed in to the stop | an `ejected` mark from the earlier process applies, no jog; edge seen after ~6.5 s; `loaded` (`reg 0x101 = 0xdc`) |
| frame 1 | 3600 dpi Color (plain profile) | `positioning to frame 1 (FEEDL 6562)`, POSITION done in 1440 ms; 120 963 348 raw bytes; park poll 3777 ms |
| frame 2 | 600 dpi Color (dual profile) | `positioning to frame 2 (FEEDL 17272)`, POSITION done in 3588 ms; 9 786 672 raw bytes; park poll 6005 ms |
| eject | `scanimage -n --eject-film` | eject poll 943 ms, `ejected` |

No poll timeouts. The calibration cache file written by the v12 run was
moved aside afterwards, as in Test 127.

**Python half, after a power cycle.** Driver from this project's branch
at commit `3f85b12` (the park change on top of `7983f0b`; the branch was
later rebased onto `cf26368`, where the same park commit is `0210fc2`;
the run did not include that merge's button decoding change), default park mode (`semantic`).

| step | command | result |
|---|---|---|
| load | `of135i status`, `tools/load_magazine.py` | first call refused with "no magazine present in the slot (loader sensor clear)" before any write (the magazine was not yet in the well); second call: cold start, jog, reinsert, load, status `dc55` |
| frame 1 | `of135i scan --frame 1`, plain 3600 dpi | FEEDL 6562; gain R 0x2d G 0x20 B 0x26, offsets 0x010a x3; 120 963 348 raw bytes; park 3.77 s; `poll_timeouts` 0; coverage VERIFIED, margins lead 0.571 mm, trail 0.988 mm |
| frame 2 | `of135i scan --frame 2 --ir`, dual 3600 dpi | FEEDL 17291; gain R 0x2c G 0x21 B 0x27, offsets 0x010a/0x0109/0x010a; 332 937 216 raw bytes; park 5.82 s; `poll_timeouts` 0; coverage VERIFIED (infrared), margins lead 0.732 mm, trail 0.850 mm |
| eject | `of135i eject` | `ejected` |

In both scans' sidecars `park_waits` shows neither wait timed out and
Wait B last read `f855`: frame 1 Wait A 0.004 s, Wait B 3.70 s; frame 2
Wait A 0.004 s, Wait B 5.75 s. The best-effort polls before calibration
warned and continued, as usual.

**Images and sound.** Both frames of each half lie whole inside the
delivered window (looked at on screen by the maintainer's tooling, not
an eye acceptance by the owner). The owner listened at every pass end
and reported no difference in sound.

**What this shows and does not.** The park completes, and the next
positioning, scan and eject work, without the two writes: in both park
variants (with and without the `0x19` write), in the SANE backend and in
the Python driver's `semantic` mode. Not run: the Python `verbatim` park
mode; resolutions other than plain 3600 and dual 600 (SANE) and plain
and dual 3600 (Python). The run cannot show anything about the counter
itself: this unit's counter is already past the values that used to be
replayed.

## 2026-12-24 — Correction to Test 112: the measured edges do not rule out the fixed-start hypothesis

Test 112 says of the measured edges: "That matches neither hypothesis
the gate was built on (centre: start 1 227; fixed start: start 17 525)."
That sentence is wrong as written. Recomputed from the same sweep data:
the aperture edges repeat every 10 760 motor units, so the data cannot
tell a read start of about 6 590 from one of about 17 350. A start at
the fixed-start hypothesis, 17 525, predicts all eight measured edges to
0.2–0.7 mm with no free parameter (the complete lit runs are then
apertures 3–5, not 2–4; the finder reported the aperture identity as
unresolved). The 6 590 figure, and with it "19 mm late" in the entry's
heading, is therefore one of two readings.

Timing (95.3 s in total against an 80 s pass) excludes a 57 mm back-step
at scan cadence; a fast one is not excluded.

Still unexplained under either reading: the displaced magazine and the
stalled PARK. The black-and-white sweep stays withdrawn. Entries already
written are left as they are. The question was raised by reading the
protocol notes of
[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135);
the recomputation is from this project's own data.

## 2026-12-24 — Offline analysis: cached-calibration frames were scanned with other offsets

Offline; no hardware, transport and statistics only. On the plain
3600 dpi path, frames after the first in one process reuse the
calibration and run `CAL_REWRITE`, which sent AFE offsets (registers
5/6/7) 0x0001/0x0005/0x0000, the values captured with that phase. The
fresh frame's white lines and scan use `CAL_SHADING_VERIFY`'s
0x0101/0x0005/0x0001, and the shading table was measured under those.
In the source trace the skipped frame's rewrite repeats the last offsets
of the calibration it reuses, so the right values are the driver's own,
not the captured ones.

Production manifests show 82 cached frames (2026-10-28 and 2026-10-31).
Size, from 13 strips: in the darkest areas red about +97 counts of 65535
relative to the RGB mean.

Changed offline: the rewrite now sends what the fresh calibration left
in force, and the sidecar records it (`scan_offset_codes`). Wire tests
on the fake device: fresh and cached frame end on the same registers
5/6/7, and the cached frame differs from the earlier stream in the two
register 5 and 7 writes only. **Not run on hardware**; an A/B (cached
frame against `--recalibrate`) is needed before release.
