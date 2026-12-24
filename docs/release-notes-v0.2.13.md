# v0.2.13 — Counter Left Alone: the park no longer writes the vendor's scan counter

Release notes for the `v0.2.13` tag (2026-12-24) of the
Plustek OpticFilm 135i Linux driver. The software is **unofficial**, not
affiliated with, endorsed by or supported by Plustek, and is used at
your own risk. It is developed by one person on a single OpticFilm 135i
unit; three 135i units have run it (README, "How many units have run
it"). Previous release notes:
[v0.2.12](https://github.com/cgillinger/opticfilm135i-linux/blob/v0.2.13/docs/release-notes-v0.2.12.md).

## If you run an earlier version on your own scanner: update

**Every earlier version wrote old scan counter values to the scanner.**
At the end of every scan pass it sent two control writes with fixed
values copied from a capture of the manufacturer's software. They are
the vendor's scan counter, kept in the scanner's serial flash, so each
park wrote an old count to your scanner. This version no longer sends
them, in either `--park` mode or in the SANE backend; everything else in
the park is unchanged.

What is known and what is not:

- The park without the writes was run on the developer's unit (Test 128),
  in both park variants (with and without the `0x19` write), in the SANE
  backend and in the Python driver's `semantic` mode: every park
  completed and the next step worked. Not run: the `verbatim` park mode,
  and resolutions other than plain 3600 and 600 dpi (SANE) and plain and
  3600 dpi with infrared (Python).
- Nothing has been observed to malfunction because of the old writes, on
  any unit.
- What the manufacturer's software uses the count for is not established.
  The hardware run shows nothing about the counter itself.
- On the developer's unit the counter read back unchanged after hundreds
  of parks: the writes landed on positions the counter had already used.
  The counters seen in recordings from two other units stand further on
  still. A unit whose counter stood before the replayed positions (a
  nearly new one) could have had bits cleared ahead of its count; that
  has not been seen. The counter has therefore not counted the scans
  made with this driver, and it does not count them now.

A SANE backend built and installed from an earlier revision goes on
sending the writes until it is built again from this release
([docs/sane-install.md](https://github.com/cgillinger/opticfilm135i-linux/blob/v0.2.13/docs/sane-install.md)).

**`watch` could eject on a unit whose buttons read differently.** The
button codes in register 0x31 were measured on one unit. On a unit
idling at another value (0xf7, seen in another project's recordings of
other owners' units), `watch` and `buttons` reported a stray event at
rest, and a press of a button other than Eject could be decoded as
Eject, so `watch` would have ejected the magazine. The register is now
decoded only after it has been seen at rest; otherwise one note gives
the value read. The change has not been run on hardware, and the
interrupt path (EP 0x83) is unchanged.

## Changes that can break a caller

- On a unit where register 0x31 never reads at rest, `watch` and
  `buttons` no longer report presses from the register. On any unit, a
  button already held when the command starts is ignored until it is
  pressed again.
- A 7200 dpi scan has different pixel values than before (the two pixel
  rows are now in register). From the Python driver the image size is
  unchanged; from the SANE backend it is 4 lines shorter (10660 instead
  of 10664).

## Also new

- **7200 dpi: the sensor's two pixel rows are brought into register.**
  Every other pixel across the film comes from a second sensor row 4
  lines away along the film, so edges had a fine comb. Both the visible
  and the infrared image are corrected, before dust removal. Nothing
  sent to the scanner changes. A 7200 dpi scan already on disk holds all
  the data but is not corrected automatically.
- **Faster dust removal and TIFF writing** (bearyjd, #83): the same
  pixels and the same written bytes as before.
- **Calibration diagnostics:** after each fresh plain calibration,
  diag.json records what the vendor's calibration rules give for the
  same measurements (`vendor_rule`), and the cal.npz export gains the
  gain bracket. The rules come from an external report on the OpticFilm
  135; they are not applied to the scan.
- **`of135i status`** prints a note when the magazine sensor reading is
  not backed by a measurement (magazine taken out by hand after a load
  or scan); `docs/hardware-safety.md` says in which state it is.
- **Cross-unit reports:** the report archive no longer carries the
  tester's user name or home path. Terminal output is not redacted.
- **Issue template** for hardware reports.
- **Documentation corrections:** what several registers mean
  (0xe0-0xf7, 0x29:0x2a, bits of reg 0x101), the number of units that
  have run the driver, a correction to Test 112 (its edge data do not
  rule out the fixed-start reading), and the slide insertion rule,
  confirmed on both units that have run slides.

## SANE backend

**Revision v13 is on merge request !1032** (pushed 2026-12-24, pipeline
passed). It is under review, not merged. Since v9, the revision named in
the v0.2.12 notes:

- **The `holder` option** (`strip`, the default, or `slide`): with
  `slide`, `frame` means the slide holder's opening 1–4. The backend
  delivers the whole overscan window and leaves cropping to the
  frontend. Slide geometry tables by bearyjd (#86).
- **Magazine load messages** (bearyjd): the log says what the load saw
  when it fails, the operator is told when to take the magazine out, and
  the man page has a `FILM MAGAZINE (GL126)` section.
- **The 7200 dpi pixel-row correction.** v10 and earlier delivered the
  two rows out of register.
- **The park without the scan counter writes**, in all six profiles.
- Wording: the backend was developed on one unit and has also run on one
  other user's unit.

## Limits: what has and has not run on hardware

Run:

- The park without the counter writes: the developer's unit, Test 128,
  with the limits listed above.
- The SANE backend's 7200 dpi correction: Test 127, frame 1, visible
  light.
- The SANE slide holder at 600 dpi: the developer's unit (Test 125,
  openings 1 and 4) and bearyjd's (external report in the test log).
- Dust removal after the speed change: one 3600 dpi frame with infrared,
  accepted by eye (Test 126).

Not run, or not checked on hardware:

- The `verbatim` park mode and the other resolutions without the counter
  writes.
- The 7200 dpi correction in the Python driver (measured on the vendor's
  capture and on existing scans), and in the SANE backend with infrared,
  on frames 2–6 or with the slide holder.
- The new button decoding.
- The `vendor_rule` output, the new `status` note and the report
  redaction.
- The two magazine load patches in the SANE backend.
- What other units send on the button interrupt endpoint is not known.

The limits in the v0.2.12 notes on slides and on the OpticFilm 135 (not
supported) still hold.

## Thanks

- **bearyjd**: the faster dust removal and TIFF writing, the slide
  geometry tables, the two magazine load patches, and the slide runs and
  reports from his unit.
- **[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135)**
  (MIT): its protocol notes pointed out what the two park writes are and
  corrected several register meanings, and its recordings showed the
  other button idle value. Facts only were taken, no code.

## Gate

`tools/release_check.py`: FULL (830 tests), with the backend built; the
release commit re-runs it.
