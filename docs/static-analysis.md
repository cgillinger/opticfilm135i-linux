# Static analysis of the vendor software (interoperability)

## Purpose

The standalone Python driver is built from our own USB captures. Where a
capture cannot answer a question (why a register is written, what condition
a wait is really for, what order a step depends on), the vendor's Windows
software may be analysed statically, for interoperability only, to find the
answer. This document is the policy for how such knowledge is recorded and
kept apart from the SANE backend.

## Rules

- Findings are facts only: register values, conditions, orderings. No
  vendor code excerpts, ever, and no code structure is copied.
- Each finding gets an ID (SA-001, SA-002, ...) and a row in the table below.
- Findings that become driver values live in `of135i/vendor_derived.py`,
  each with a comment pointing to its ID here.
- Every finding is a hypothesis until confirmed on hardware.
- `of135i/vendor_derived.py` must never be imported, directly or
  transitively, by `tools/gen_sane_tables.py`, and nothing under `sane/`
  may reference it. `tests/test_vendor_isolation.py` enforces this.

## Promotion

1. Static finding: recorded in the table below, status `hypothesis`.
2. Hypothesis in `of135i/vendor_derived.py`, used by the standalone driver
   only.
3. Own USB capture plus a hardware test, logged in `docs/test-log.md`.
4. Confirmed: the value moves into the normal capture-derived module, with
   the capture as its source; the SANE tables are regenerated; the table
   row is marked `confirmed` and names the test. A refuted finding is marked
   `refuted` and removed from `vendor_derived.py`.

## Findings

| ID | Question | Finding | Source (binary + function/address) | Status | Test |
|---|---|---|---|---|---|
| SA-001 | What does the vendor wait for after the cold-start homing round (our settle check wants reg 0x32 = 0x1f, always reads 0x1d; Test 79)? | Nothing: reg 0x32 bit 0x02 is a host-driven control output. The static finding pointed back to our own captures, which show the vendor SETTING the bit (0x1d -> 0x1f) between move 2 and move 3 of every round; our hand-written cold round omits that write. | Scanapi_x64.dll 1.4.12 (vendor driver DLL), 0x180086250; confirmed in our captures `01-init` (2026-08-29) and the 2026-09-07 latched-magazine start | confirmed in captures; fix implemented 2026-10-12; confirmed on hardware (Test 98), driver and SANE | 98 |
| SA-002 | What distinguishes a button press from a magazine insert after the bare 0x48 interrupt on EP 0x83 (Test 81)? | Static part: the DLL polls reg 0x32 bit 0x40 (PID 0x1436) and reg 0x31/0x100/0x101 for the loader. Measured (Test 97): the interrupt byte is a button code (the bits a press clears in reg 0x31); a magazine insert gives no interrupt and is seen by polling reg 0x32 bit 0x40 and the presence bits; reg 0x101 bit 0x20 = latched is refuted. | Scanapi_x64.dll 1.4.12 (vendor driver DLL), 0x180137760 (event thread) + our Test 81 captures | confirmed by our own measurement (Test 97) for button codes and insert detection; 0x101 bit 0x20 refuted | 97 |
| SA-003 | What are the vendor's rules for the AFE offset and gain codes and the dark shading table (our offset and gain were fitted to one unit, the white-line and scan offsets are replayed from it)? | Black = integer mean of 17 covered pixels from index 4; zero offset = 255 - b(0xff) x 127 / (b(0xff) - b(0x80)), rounding towards zero, sign-magnitude register; dark-line offset = zero offset at the applied gain + 0x300 x 127 / diff; scan offset = that + 0x200 x 127 / diff; white = largest mean of 4 neighbouring pixels; gain code = int(75.6 - 75.6 / (target / white)); dark table = trimmed mean (16 dropped at each end of 128). | Third party: sasha-nordiclab/optiscan135 `docs/protocol.md` (MIT), from the vendor's macOS `ScanApi.framework` 1.0.0.18 for the OpticFilm 135 (`CScan::ZeroOffset`, `MaximizeGain`, `DarkShading`, `CAfe::AdjustOffset`). Not our own analysis. | reproduces our own 3600 dpi capture exactly (`tests/test_vendor_rule.py`); computed beside the driver's values, not sent; not run on hardware | none |
| SA-004 | What does the loader-sensor bit show once the scanner is initialised, and can a register table written to an initialised scanner start the motor? | Reg 0x32 bit 0x02 selects what reg 0x101 bit 0x08 shows: loader sensor when set, the transport's home sensor when clear (set with no holder in). The start-up table written to an initialised scanner after the holder was removed started the motor with no execute pulse, from the vendor's own application too. | Third party: sasha-nordiclab/optiscan135 `docs/protocol.md`, measurements and vendor captures on one OpticFilm 135 (`07b3:1422`), plus `CAsic::HolderHomeSensorSel` / `IsLoaderOnHomeSensor`. Not our own analysis, not a 135i. | hypothesis; the bit-set half agrees with our Test 97 part C; the bit-clear half and the motor run are unmeasured on a 135i | none |
| SA-005 | What are the two `wValue 0x8b` writes at the end of PARK? | The vendor's scan counter in the scanner's serial flash: an address (wIndex 0x0b) and two data bytes (wIndex 0x0f) that clear one more bit per scan pass; the value survives a power cycle. Replaying a captured payload writes a stale count. | Third party: sasha-nordiclab/optiscan135 `docs/protocol.md` (MIT). Not our own analysis. | confirmed in our own captures; the writes are no longer sent (protocol-notes.md), and the park without them ran on hardware | 128 |
| SA-006 | What are regs 0xe0-0xf7, 0x29:0x2a and the bits of reg 0x101? | 0xe0-0xf7: six [start, end] line-buffer address ranges, not exposure times. 0x29:0x2a: MAXWD (4 x segment - 1 plus a width term), not lamp PWM. Reg 0x101: bit 0 motor moving, bit 2 lamp, bit 4 pass ran to its line count, bit 5 feed finished, bit 6 buffer empty, bit 1 never seen set; bit 3 the position sensor of SA-004. | Third party: sasha-nordiclab/optiscan135 `docs/protocol.md` (MIT). Not our own analysis. | confirmed in our own captures and tables (protocol-notes.md), except bit 3's selection, not re-tested; documentation only | none |

## SA-001 -- state after the cold-start homing round

Question: what does the vendor wait for after the cold-start homing round?
Our settle check wants reg 0x32 = 0x1f but always reads 0x1d (Test 79).

Static finding: the driver's per-model configuration names reg 0x32 bit
0x02 as the loader "home" line with polarity 0. The DLL's routine for it
(0x180086250) reads reg 0x32, sets or clears bit 0x02 according to a
parameter and the polarity, and writes the value back. The bit is a
host-driven control output, not a status the hardware sets. No comparison
against 0x1f (reg 0x32) or 0xbb (reg 0x35) as a wait condition exists
anywhere in the DLL.

What the static finding led to in our own captures (the evidence): in both
vendor starts we have on record -- `01-init` (2026-08-29) and the
2026-09-07 start with a latched magazine -- every homing round does, between
move 2 and move 3, a read of reg 0x32 (0x1d) followed by a write of 0x1f:
the vendor sets bit 0x02 again before the eject move. The capture-replayed
JOG table (`of135i/tables_load.py`) contains this write; the hand-written
`_cold_homing_round()` does not. Test 79's "transcription slip" is therefore
a write that was dropped, not a wrong condition. The reg 0x35/0x32/0x32
reads ~200 ms apart after the round are the vendor's idle event polling,
which continues indefinitely; the vendor does not wait there.

Update 2026-10-12: the read-modify-write is now in `_cold_homing_round()` and in the generated SANE program (three rounds, +3 ops, +6 transfers: cold_init 218 -> 224 transfers, 201 -> 204 ops). Confirmed on hardware the same day (Test 98): in both the Python driver and the SANE backend the first settle read gives 0x1f and no settle warning is logged.

Status: the fact is capture-evidenced, so it does not live in
`vendor_derived.py` and may go to both implementations. The driver fix (add
the read-modify-write before move 3; the SANE program follows through the
generator) changes a motor sequence and needs a cold-start hardware run
before it counts as done. Status: confirmed on hardware (Test 98), driver
and SANE.

## SA-002 -- button press versus magazine insert

Question: what distinguishes a button press from a magazine insert after
the bare 0x48 interrupt on EP 0x83 (Test 81)?

Static findings (vendor DLL):

- The DLL picks per-chip register helpers by the USB bcdDevice (0x0702 on
  this unit).
- Its event thread (0x180137760) reads EP 0x83 with a 50 ms timeout and,
  for PID 0x1436 only, additionally polls reg 0x35 bit 0x40 and reg 0x32
  bit 0x40. Its loader block reads reg 0x31 (bit 0x08), reg 0x100 (bit 0x02)
  and reg 0x101 (bit 0x08 = magazine present, the bit we already use).

Cross-check against our own Test 81 captures (capture evidence):

- Idle polling reads 0x31/0x32/0x100/0x101 about every 270 ms.
- Reg 0x101 = 0xf8 with the magazine latched (after LOAD), 0xd8 present but
  loose (after eject); bit 0x01 is set while the motor runs (d9/f9/d1/f1).
- Press events happened with 0x101 = 0xf8 (latched) and were followed by an
  eject; insert events happened with 0x101 = 0xd8 and were followed by LOAD
  (reg 0x0f = 0x01).
- At both inserts reg 0x31 went 0xfe -> 0xb6 (bits 0x48 cleared, the same
  bits as the interrupt byte), n = 2.
- One of five events (37.9 s in the three-cycle capture) is unexplained
  (loose magazine, 0x31 stayed 0xfe).

Original hypothesis (superseded): the interrupt only says "look"; latched
(0x101 & 0x20) means a press, loose and present means an insert, and reg
0x31 bits 0x48 are an insert marker.

Measured result (Test 97, 2026-10-12, read-only `tools/watch_events.py`,
status: confirmed by our own measurement for the points below):

- The interrupt byte is a button code: the bits a press clears in reg 0x31
  (idle 0xfe on the reference unit). Eject 0x48 (0xb6), Positive 0x20 (0xde), Negative 0x40
  (0xbe), Custom 0x28 (0xd6). Interrupts only flow once the scanner is
  initialised; cold, reg 0x31 still shows the press but no interrupt comes.
- A magazine insert or removal gave no interrupt (cold or warm). It is
  visible by polling: reg 0x32 bit 0x40 (set = removed, falls on insert)
  and the presence bits (reg 0x101 bit 0x08, reg 0x100 bit 0x80, reg 0x32
  bit 0x04 when cold). This matches the static finding of the DLL's reg
  0x32 bit 0x40 poll.
- REFUTED: reg 0x101 bit 0x20 as "latched". It is clear after load (0xdc)
  and set after eject (0xfc); its meaning is unknown.
- Test 81's "insert gives 0x48" is explained as Eject presses
  accompanying the press, pull, push cycles (reg 0x31 = 0xb6 at those
  events).
- Open: the Power button; inserts under the vendor's own initialisation
  (n = 1).

The button codes are our own measurements and live in
`tools/watch_events.py` (`BUTTON_CODES`), not in `vendor_derived.py`.
`REG101_LATCHED_BIT` and `REG31_INSERT_MARK_MASK` were removed.

## SA-003 -- the vendor's calibration rules

Question: the driver's offset codes for the dark lines come from a margin
fitted to the reference unit, its gain codes from a fitted target with a
2 to 4 % residual, and the offsets for the white line (0x18f/0x171/0x183)
and for the white lines and the scan (0x101/0x005/0x001) are replayed
from the reference unit's capture on every unit. What does the vendor
compute?

Source. Not our own analysis: the protocol notes of
[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135)
(MIT), a driver for the OpticFilm 135 (`07b3:1422`), which give the rules
as read from the vendor's macOS driver and check them against that
project's own captures. Facts only were taken; no code.

Check against our own capture (`cal-data/capture`, the Windows driver on
the 135i, 3600 dpi; `tests/test_vendor_rule.py`):

- zero offsets from the gain-0 bracket: 0x18f/0x171/0x183, as captured;
- dark-line offsets from the bracket at the applied gain: 0x10b/0x10a/
  0x10b, as captured; scan offsets 0x101/0x005/0x001, as captured;
- the dark shading upload: equal to the trimmed mean entry for entry
  (the rounded plain mean the driver uploads matches 23 % of the entries
  and is within 7 counts elsewhere);
- gain codes 0x2e/0x21/0x29 with one target for all three channels,
  anywhere from 54315 to 54826. The 81920 reported for the 135 does not
  fit. The target is therefore ours, from one capture.

One consequence for reading our own data: the offset register is
sign-magnitude. 0x10b is -11, not 267 ("12 steps above 0xff", as
`calibrate.offset_codes` describes it). The fitted rule gives the right
register value on the reference unit all the same.

Not checked: the white shading rule (the capture's white lines are not
in `cal-data`), any dual-light (infrared) calibration, any other
resolution, any other unit.

Where it lives: constants in `of135i/vendor_derived.py`, the arithmetic
in `of135i/vendor_rule.py`. After each fresh plain calibration the driver
computes what the rules give from the same measurements and writes the
comparison to the frame's diag.json (`vendor_rule`); the gain bracket is
added to the cal.npz export. Nothing sent to the scanner changes.

Promotion needs what the policy asks for: a hardware run with the rules
applied, on the reference unit and on at least one other, logged in
`docs/test-log.md`. The diag.json comparisons from other units are the
evidence to collect first: on the reference unit every code difference
should read zero.

## SA-004 -- the loader-sensor bit on an initialised scanner

Recorded in [`hardware-safety.md`](hardware-safety.md), "The sensor bit
and reg 0x32 bit 0x02", with what is measured on a 135i and what is not.
No driver value depends on it.
