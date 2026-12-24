# opticfilm135i-linux — Linux driver for the Plustek OpticFilm 135i film scanner

![License: GPL-2.0-or-later or MIT (driver), CC BY 4.0 (docs)](https://img.shields.io/badge/License-GPL--2.0--or--later%20%7C%20MIT%20%7C%20CC--BY--4.0-blue.svg)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![Release: v0.2.12](https://img.shields.io/badge/Release-v0.2.12-blue.svg)
![Status: CLI driver complete, SANE backend working locally](https://img.shields.io/badge/Status-CLI%20driver%20complete%2C%20SANE%20backend%20working%20locally-green.svg)

**Unofficial, community-built Linux driver for the Plustek OpticFilm 135i**
(USB `07b3:1436`, Genesys Logic GL126) — a 35 mm film scanner with motorized
batch feeding that officially supports only Windows and macOS.

### Does the Plustek OpticFilm 135i work on Linux?

Yes, on the developer's test scanner. This is an experimental native Linux
driver for the OpticFilm 135i (USB `07b3:1436`, GL126), **under active
development**. On that unit it scans without Windows, a virtual machine, or the
manufacturer's driver. It was developed and is hardware-tested by one
person on a **single scanner unit** in a limited Linux environment.

**How many units have run it.** Three 135i units (USB `07b3:1436`) have
run this driver: the developer's and two users', who reported back:

| unit | Python driver | SANE backend |
|---|---|---|
| developer's | everything marked hardware-verified here | yes, the only unit it was developed on |
| [bearyjd](https://github.com/bearyjd)'s (a fork) | yes: the calibration stop gate and the cross-unit check, the slide holder at 600, 3600 and 7200 dpi | yes: load, 600 dpi, plain and infrared 3600 dpi, eject; the slide path at 600 dpi |
| [Krustenviech](https://github.com/Krustenviech)'s (a Steam Deck) | yes: the calibration stop gate at 600 dpi, strips of six frames at 3600 dpi with infrared | no |

On both users' units calibration failed at a step the developer's unit
has never failed
([issue #35](https://github.com/cgillinger/opticfilm135i-linux/issues/35));
a fix contributed by bearyjd, the calibration stop gate
(`--cal-wait-scanstop`), is now the default and both units completed every
gated scan (docs/cal-scanstop-gate.md). That is two other units on parts
of the driver, so compatibility with other OpticFilm 135i units and other
Linux setups is **not established** — additional hardware testing is
welcome (see [Acknowledgements](#acknowledgements)).

Separately from units that have run it: recordings of the vendor's
software made on three further units, published by
[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135),
have informed this driver. Those units have not run it and do not count
as tested.

The project has two parts, at different stages:

- **Python / pyusb command-line driver — released (v0.2.11), working on the
  test unit.** Scans to raw 16-bit TIFF/PNM at all five resolutions
  (600 / 1200 / 2400 / 3600 / 7200 dpi), with an infrared dust/scratch channel,
  whole-strip batch scanning, and a resumable bulk-digitisation workflow.
- **SANE backend — working locally (separate status).** Lets standard SANE
  frontends drive the scanner directly. It installs as an ordinary genesys
  build (**[docs/sane-install.md](docs/sane-install.md)**), and as of
  2026-09-13 a frame has been scanned both through the installed `scanimage`
  and from inside **digiKam**, with every resolution profile and the infrared
  pass run on the unit and accepted by eye. It loads, frees and ejects the
  magazine itself through one `Load film` button (release, wait for the
  reseat, load — all in one press, up to 120 s, no progress shown; a
  `Check status` button reads the hardware and updates the status line):
  the whole load → scan → eject cycle has run from `scanimage` and from
  digiKam with no command-line step, including a power-cycled unit with a
  latched magazine (Tests 75–77, 2026-09-13). The one-button flow itself
  is hardware-verified from digiKam and from `scanimage` (Test 92,
  2026-09-28: five loads, two traps read-only, cross-process):
  **[docs/sane-wp5-load-button.md](docs/sane-wp5-load-button.md)**.
  Upstream: the backend was submitted to the SANE project on 2026-09-29
  as [merge request !1032](https://gitlab.com/sane-project/backends/-/merge_requests/1032)
  (submitted as revision v5; rebased revisions have been pushed to it as
  upstream moved: v8 on 2026-10-16 dropped the process lock at the
  maintainer's question, and v9 on 2026-11-08 added the calibration stop
  gate after it had run on a second unit; the merge request shows no
  conflicts and a passing pipeline — see
  [docs/sane-wp3-submission.md](docs/sane-wp3-submission.md)). It is
  under review and **not merged**, so it is still installed from this
  repository's build, not from a distribution package. Its
  verification is tracked independently of the CLI driver's — see the
  roadmap.

## Read this before you connect a scanner

**Use at your own risk.** This driver moves a motorised film transport
that has no position feedback the software can read. It replays motor
sequences recorded from the manufacturer's software on one scanner and
trusts that the mechanism started where those sequences expect. If that
assumption is wrong, the driver can push the film holder against the end
of its travel and stall the motor. That has happened once on the
development unit; the holder survived, but nothing in the software could
have prevented it. The authors take no responsibility for damage to your
scanner, your film or your computer.

**Supported hardware: the Plustek OpticFilm 135i only (USB `07b3:1436`).**
It has run on three 135i units (the table above). **No
other model is supported**, including the OpticFilm 135 (`07b3:1422`),
the 8100/8200 series or anything else from Plustek. The driver opens
only `07b3:1436`, on purpose. Do not edit the product id in the code to
make it open another scanner: the mechanics may well run (on an
OpticFilm 135 they did, [issue #72](https://github.com/cgillinger/opticfilm135i-linux/issues/72)),
but the sensor, lamp and calibration tables were recorded for the 135i,
and every motor pass on an untested model is a pass nobody has verified
is safe. If you own another model and want to help, start from
[`docs/capture-guide.md`](docs/capture-guide.md), not from a patched id.
For the OpticFilm 135 there is a separate project,
[sasha-nordiclab/optiscan135](https://github.com/sasha-nordiclab/optiscan135)
(macOS, experimental, not affiliated with this one).

Rules that apply to every unit, even a 135i:

- **One program at a time.** Nothing else may talk to the scanner while
  the driver runs: no manufacturer software in a virtual machine, no
  SANE frontend, no second terminal.
- **Stay at the scanner the first times and listen.** Grinding or
  scraping means a stalled motor: switch the scanner off at the wall at
  once. Do not wait for the program and do not press Ctrl-C first.
- **Never run `home` or `eject` from an unknown state**, and never
  interrupt a scan. The safe way back from any confused state is a power
  cycle followed by `load`, as described under Usage.
- **After a power cycle, run the load flow before anything else.** The
  driver refuses to scan from a cold start on purpose.

The driver's own protections (a fail-closed safety layer, refusal to
start from unrecognised states, read-only `status` and `doctor`) are
described in [`docs/hardware-safety.md`](docs/hardware-safety.md). They
cover the mistakes known from one unit; they cannot cover a model nobody
has run.

**Jump to:** [Safety](#read-this-before-you-connect-a-scanner) · [Install](#install) · [Usage](#usage--the-normal-workflow) ·
[What works today](#what-works-today) ·
[Known limitations](#development-status) · [SANE status &amp; roadmap](#roadmap)

## Project status

The driver scans on Linux today via its CLI (details below). The end goal
is a **SANE backend** so the scanner also works in standard SANE frontends
(`scanimage`, digiKam, …). How "done" is measured — by criteria with
functional thresholds, not test count — and the full plan: **[docs/ROADMAP.md](docs/ROADMAP.md)**.

- **M1 — Protocol reverse-engineered** ✅
- **M2 — Driver drives the hardware** ✅ (load, whole-strip batch up to six frames, all DPI, IR + dust removal, eject)
- **M3 — Robustness and honest limits** ✅ (every acceptance-matrix row met;
  the residual-dark_b fix is hardware-verified — A10/Test 36 — positioning
  verified, cross-unit a documented limitation)
- **M4 — SANE backend** — **working locally; submitted upstream, under review, not merged.**
  Verified separately from the CLI driver. It installs as an ordinary
  genesys build, enumerates, and runs calibration, positioning, the scan
  pass and park on the unit through `scanimage` and from inside digiKam
  (Test 74). On hardware, the **plain 3600 dpi** profile scans frames 1–6
  (transport and aperture coverage), and **2400, 600, 1200, 7200 dpi and
  the infrared pass** each scan frame 1 with the delivered geometry
  accepted by eye (geometry and integrity only, not colour — Tests 62–71).
  The backend loads and ejects the magazine itself, including freeing a
  latched magazine after a power cycle (Tests 75–77), and since
  2026-09-25 an eject also leaves a *next-strip* load pending — swap the
  strip, push it to the stop, and the next scan loads it with no jog and
  no reinsert step (hardware-verified from scanimage, Test 90, n = 1).
  Ordinary scanning needs no
  `--force-calibration`. Install:
  **[docs/sane-install.md](docs/sane-install.md)**. It was submitted to
  the SANE project on 2026-09-29 (merge request !1032, package
  **[docs/sane-wp3-submission.md](docs/sane-wp3-submission.md)**); it is
  under review and not merged, so this repository's build remains the way
  to install it. Per-profile detail:
  **[docs/ROADMAP.md](docs/ROADMAP.md)**

**digiKam cheat sheet, the one rule** (SANE has no dialogs, so this and
the "Magazine — next step" status line on the Film tab are the whole
interface — **[docs/sane-wp5-load-button.md](docs/sane-wp5-load-button.md)**,
hardware-verified in Test 92):

1. **Press Load film first**, then take the magazine fully out and push
   it back in to the mechanical stop — it loads by itself, no further
   button needed (up to 120 s, no progress shown; from cold, add ~25 s
   before the wait even starts).
2. Set **Frame**, press **Scan** (Basic tab). Scan never loads the
   magazine by itself — if nothing is loaded, it refuses.
3. Repeat step 2 for each frame; **Eject film** when the strip is done.
4. Next strip: press **Load film** again, swap the strip, push it in to
   the stop — no jog this time (Test 90).
5. If anything looks wrong, read the status line before pressing
   anything else, or press **Check status** to refresh it from the
   hardware — a SANE frontend cannot prompt you, so those and this sheet
   are all there is.
6. **The whole dialog is unresponsive while Load film waits** (up to
   120 s) — that is expected, not a freeze; do not force-quit digiKam on
   the assumption it has hung. From the command line, `scanimage -n
   --load-film` blocks the same way and prints nothing meanwhile;
   Ctrl-C during that wait kills it outright, but the magazine state this
   leaves is covered (a mark refuses the next scan rather than letting it
   proceed on an unfinished load) — recover with Load film again. Read
   `--check-status`'s result with a separate `scanimage -A`, it prints
   nothing itself. Details: **[docs/sane-install.md](docs/sane-install.md)** §7.

See **[docs/ROADMAP.md](docs/ROADMAP.md)** for the acceptance matrix,
frozen scope, and exactly what remains before the driver is "complete".

Today you scan either from the command line to raw 16-bit TIFF — including
a resumable **bulk-digitisation** workflow (`of135i digitize`) for working
through boxes of film strip by strip — or from inside a SANE frontend
through the locally installed backend. The backend does not depend on the
SANE project accepting it upstream. It was submitted on 2026-09-29 (merge
request !1032) and is under review; until and unless it is merged, it is
installed from this repository's build.

## What works today

- Full scan flow over raw USB (pyusb): initialization, magazine handling,
  homing, per-frame positioning, **self-computed calibration** (AFE gain from
  live white measurements, AFE offset from a two-point dark bracket,
  two-stage per-pixel shading correction) and 3600 dpi 48-bit RGB
  scanning. The dark-bracket offset reproduces the vendor's codes on the
  reference unit, hardware-verified. On later frames of a batch the device
  can return a *residual* dark_b (a stale buffer, not a fresh measurement);
  the driver detects this and substitutes the session's healthy dark_b, or
  fails closed if none is available (docs/test-log.md Test 32–33).
- Color-line (staggered CCD) channel alignment — no RGB fringing.
- Output as 16-bit TIFF or PNM: the raw linear negative (the driver's
  actual product: calibrated, channel-aligned, unclipped, and tagged with
  the resolution it was scanned at), or a preview
  positive (`--positive`, sRGB-tagged) by per-frame density inversion
  with automatic black/white points per channel. The preview is a
  convenience; colour interpretation (inversion, mask, white balance,
  tone) belongs in the application — darktable's negadoctor, VueScan, a
  SANE frontend — working from the raw negative.
- IR scanning (`--ir`): dual-light alternating capture — visible image plus an
  IR channel where only dust and scratches are visible, with per-light
  two-stage shading calibration.
- Verified against hardware: calibration values reproduce the vendor
  driver's within ±1 gain code / 0.03 % shading gain on the same unit;
  rendered output judged on par with the vendor app.
- IR-based automatic dust/scratch removal (multi-scale inpainting, footprints
  scaled to the scan's resolution), on by
  default with `--ir`.
- A udev rule for running without root (`udev/60-of135i.rules`).
- A fail-closed hardware-safety layer (`of135i/safety.py`) that refuses
  every writing operation unless the scanner is in a known start state
  — verified before the USB open sequence, so a refusal sends nothing
  at all, not even `SET_CONFIGURATION` — treats a short OUT transfer as
  an unknown hardware state, prevents two processes from driving the
  scanner at once (a Linux process lock), and keeps `doctor`/`status`
  strictly read-only. The guard has held on hardware through five
  failed magazine loads (it stopped each one before the next motor
  move) and every motor completion is verified against the vendor
  capture's state class. See
  [`docs/hardware-safety.md`](docs/hardware-safety.md).

## Development status

**Status: v0.2.11 released (2026-11-06; [release notes](docs/release-notes-v0.2.11.md)).** The standalone Python/pyusb
command-line driver reached its defined milestone — magazine loading,
single-frame and whole-strip batch scanning, all five resolutions, IR and dust
removal, and eject — with scan, calibration, IR and dust removal
hardware-verified per frame and across a 4-frame strip in one invocation,
frame for frame against the vendor application's output of the same strip
(2026-09-05), and six-frame strips since 2026-09-10 (Tests 59–60). v0.1.2
(2026-09-12) fixed the infrared channel's colour-line alignment; v0.2.0
(2026-09-28) adds next-strip loading, 110 film, and is the first release
whose scope includes the SANE backend with one-button magazine handling;
v0.2.1 (2026-09-29) is the state submitted to the SANE project, with dead
code removed from the backend and no functional change; v0.2.2 (2026-10-13)
restores one register write in the cold start, adds the readable front-panel
buttons, and puts submission revision v7 on the merge request; v0.2.3
(2026-10-16) puts revision v8 there, which drops the backend's process lock
at the maintainer's question and changes nothing sent to the scanner;
v0.2.4 (2026-10-20) is the first release shaped by production use — 711
frames of telemetry and a ten-strip series run on the release candidate —
with IR-first coverage, empty-aperture detection, calibration export and
a guard against dust in the calibration light path; v0.2.5 (the same
evening) stops the driver waiting a full second for calibration status
words the scanner never gives, about 9 s per strip, verified on ten
production strips (Test 100); v0.2.6 (2026-10-26) completes the 110
workflow — free passes until the roll is done, recognition by picture
content, a pass report in the holder's language with one next placement,
rebuilding a roll from its stored frames, and whole photographs never
discarded — and fills a calibration white measurement blocked by film;
v0.2.7 (2026-10-28) scans 110 over all six apertures by default and adds
black-and-white 110 (dense pictures, no IR), proven on five black-and-white
strips the same evening, with three numbering gaps closed that had left
photographs unnumbered or undelivered; v0.2.8 (2026-10-30) adds the
whole-strip sweep (`digitize --sweep`: one calibration, one pass and one
park for a colour strip, Test 111); v0.2.9 (the same evening) adds
progress lines during the sweep and exit code 3 when another of135i
process holds the scanner; v0.2.10 (2026-11-05) makes the calibration
stop gate the default, the fix for a calibration failure found on two
other users' units (issue #35), adds a transfer recorder and a
cross-unit protocol, removes the two-strip 110 mode, and gives the SANE
backend the same wait (submission revision v9, on the merge request
since 2026-11-08); v0.2.11 (2026-11-06) adds a per-unit position offset
for units whose frames sit off the model (issue #61), `recrop` to make
the products from a frame's preserved overscan, and an album numbering
a film's photographs through its strips (issue #65). Changes on master
after v0.2.11 are in
[CHANGELOG.md](CHANGELOG.md) under "Unreleased".
"Complete" here means that functional milestone is met **within
its frozen scope on the developer's unit** — it is **not** broad field testing or
proof of compatibility with other scanners or Linux systems. The **SANE
backend is a separate effort with its own status** — working locally, submitted
upstream 2026-09-29 and not merged (see Project status above and
[docs/ROADMAP.md](docs/ROADMAP.md)); do not read the CLI driver's hardware
verification as the backend's. This is early software,
verified on the developer's unit and run on two others where an
ungated scan failed in calibration (issue #35; the stop gate, now the
default, fixed it on both), and these are the rough edges you should
know about:

- **Eject depends on how the magazine was loaded.** Load with
  `tools/load_magazine.py` (the vendor's insert flow) and `eject` /
  `--eject` works, before or after scanning. Ejecting from other
  transport states (e.g. after the older `--full` load flow) stalled
  the mechanism with the magazine stuck part-way; recovery was a power
  cycle plus an initialization with the vendor software. If the
  magazine is stuck after a power cycle (jog fails with the loader bit
  clear), `of135i load` now re-seats the cassette with the vendor's
  traverse first -- offline from a vendor capture, **not yet
  hardware-verified** (docs/hardware-safety.md).
- **Film strip holder: all six frames hardware-verified for transport,
  scan and PARK; the full six-frame colour production workflow is
  accepted (Test 58/N3).** The holder's six apertures have been
  measured — length, crossbars and pitch, from the vendor's own
  whole-holder pass ([`docs/holder-geometry.md`](docs/holder-geometry.md))
  — and the driver reaches and scans all six positions on hardware,
  across three separate loads plus real film (`docs/test-log.md`
  Test 55–58). That testing found the old fixed scan window sat
  slightly late on the aperture and the transport varies somewhat
  between loads, so plain 3600 dpi now scans with the **measured
  corrected positioning plus a 0.75 mm overscan margin, detects both
  aperture edges in every scan, and crops the product to them** —
  refusing to write a finished-looking image when coverage cannot be
  verified. A real six-frame colour negative ran the whole path with
  coverage verified 6/6 and passed the human-eye acceptance (Test 58),
  and the default's own regression — one empty-holder load across
  frames 1–6 — passed with coverage 6/6 and no change in calibration
  or timing (Test 59). A six-frame black-and-white strip confirmed the
  path on a second film stock (Test 60). The dual-light profiles carry
  the same contract in visible-line units, hardware-verified one run
  per profile (Test 61; see
  [`docs/ROADMAP.md`](docs/ROADMAP.md) milestone C). **Mounted slides — experimental.** The
  scanner ships with a four-slide holder. Its load flow is the strip
  holder's, a mounted slide scans whole through the strip-holder windows
  and the four openings form a measured grid (Test 84). The driver has
  an experimental option that positions on that grid, opening by
  opening: `scan --holder slide --frame N --ir` (N = 1-4, dual-light
  profiles only, `--positive` refused). It positions the four openings
  and keeps the full overscan frame(s), and crops to the mount's
  aperture found in the IR channel when coverage verifies (exit 4
  otherwise, as for strips; verified on opening 1 of one unit's
  cardboard mounts, the other openings not re-run).
  `--slide-positive` turns the output to the vendor orientation
  (orientation only: slides are never inverted; linear values, no sRGB
  tag); checked on two slides on two units. Put the slide in the holder
  with the mount's branded or shiny side (the front, the side the film
  base faces) up toward the holder's open face, the matt emulsion side
  down; the picture then reads the right way round (Test 124, confirmed
  by the photographer of the owner's slide; the contributor's mounts sat
  the same way). The positioning has been run on two units with
  cardboard mounts of several brands and is still experimental.
  The SANE backend has no slide path. It is a separate milestone (C2 in
  the roadmap).
  **110 (Pocket Instamatic) film in the strip holder — supported, two
  strips from two cameras (n = 2).** A 16 mm 110 strip lies in the
  35 mm holder against one rail; its 13 x 17 mm images fit inside the
  24 x 36 mm apertures but their 25.5 mm pitch means every third image
  falls under a crossbar, so a strip is scanned in two placements
  (`docs/film-110.md`). `scan --film 110 --placement A|B` detects the
  images inside each verified aperture from the film's own perforations
  and writes one cropped product per whole image, numbered by position
  on the strip so the same photograph has the same number in both
  placements; `--placement` is optional, since the data says which
  placement the strip is in (it is inferred from the first image; a strip
  seated midway between the two is numbered from its first whole image,
  provisionally until its front end is seen). Black-and-white 110 is
  scanned without IR (`--no-ir`) and was proven on five strips
  (Tests 109–110); `digitize --film 110` scans apertures 1–6 by default.
  `digitize --film 110` runs the two placements as two runs into one roll
  directory and writes one `image<N>.tiff` per photograph
  (hardware-verified in Test 104); the 600 dpi survey prints which images are whole and which
  need the other placement. Built and checked offline against one
  strip's saved scans (Test 86, 22 apertures, all verdicts right; a
  review then found and fixed a crop that cut up to 0.4 mm of picture,
  `docs/film-110.md` §9.1). The acceptance run on a second strip from
  another camera (Test 87, 2026-09-20) passed: protocol, numbering and
  the sag rule held exactly, and the one thing that did not — the
  lateral edge model, which met a *lighter* side border on this film —
  was caught by the edge check and fixed the same evening
  (`docs/film-110.md` §9.2). Every new film still goes through
  `tools/film110_check.py --edge-check` before its products are trusted.
  **Panorama:** Plustek's optional panoramic holder (frames up to
  226 mm) carries the same identification tab encoding as the strip
  holder (35mmc's review), so "panorama" is a software mode — one
  continuous scan along the holder that the application cuts up — not
  a holder the scanner treats differently. The driver has no such mode:
  it scans fixed frame positions only. **Not supported** until a vendor
  capture of a panorama scan exists.
- **Speed: not tuned yet.** The driver replays the vendor's complete
  captured command stream, including every status read and the
  captured pacing between commands, because slimmed-down variants
  produced wrong calibration (see docs/protocol-notes.md). A 3600 dpi
  frame therefore takes noticeably longer than in the vendor software.
  Slow and correct first. The stream is now classified op by op in
  [`docs/replay-analysis.md`](docs/replay-analysis.md) and the first
  phase (PARK) has a semantic implementation (real read-modify-write
  and condition waits instead of captured pacing), the default since
  2026-09-17: 3.7–3.8 s against the captured 13.6–16.9 s.
  `--park verbatim` replays the captured stream.
- **After a power-on, load first.** The driver detects a freshly
  power-cycled scanner (reg 0x01 = 0x00) and runs the vendor's cold-start
  homing sequence automatically inside the magazine load flow — no VM or
  vendor software needed. What it does not do is scan straight after
  that: the load's traverse is what puts the transport at the scan
  reference position, and a scan attempted right after the cold homing
  reads a dark white line (51 measurements over five minutes on
  2026-09-05, not a warming lamp — no light at the sensor). Earlier
  "flat images after a cold start" had the same cause. `scan` therefore
  refuses in a cold-started session until `tools/load_magazine.py` has
  run, exactly as the vendor application always loads after a power-on.
  The white-line check that caught this stays as a guard: a scan whose
  lamp never reaches a stable usable level fails instead of producing a
  flat image (`--warmup-budget`, 60 s by default).
- **After an interrupted scan, power-cycle before anything else.** (One
  exception, verified offline; not run on hardware: Ctrl-C while a scan
  pass is delivering image data returns the holder, and the command says
  that no power cycle is needed. See docs/hardware-safety.md.) A
  session that is aborted inside a phase (Ctrl-C, a crash, a USB
  timeout) can leave the scan engine running (reg 0x01 reads 0x23
  rather than the idle 0x22). Starting a new session on top of that
  state produced a motor event and a firmware hang on 2026-09-04; the
  scanner stayed on the bus but answered nothing until power was cut.
  Every command — not just `hwblock.py` — now refuses to write to a
  scanner that is not in a known start state (idle-homed `0x22`, or
  `0x00` for the cold-init path only): the state is read before the
  device is even configured, so a refusal means zero USB writes and
  zero state-changing requests, and no automatic recovery is ever
  attempted. A USB transfer that completes short is treated the same
  way as a failed one. The only fix is a physical power cycle;
  restarting the program is not sufficient. See
  [`docs/hardware-safety.md`](docs/hardware-safety.md).
- **The magazine must be loaded through the driver**
  (`tools/load_magazine.py`; the tool verifies each motor completion
  against the vendor capture's state class and loader-sensor bit and
  fails, requiring a power cycle, if the scanner answers anything else.
  The flow replays the vendor's own session from device open — its
  register table, app-start jog, a fresh insert to the stop by the
  operator, then the feed and traverse — and latched the magazine on
  hardware three times out of three on 2026-09-05, see the test log.
  The tool is interactive: run it in a terminal, it asks you to take
  the magazine out and reinsert it half-way through) — the
  autoloader is driver-managed and the
  hardware buttons are dead without a driver process. The loader sensor
  reports magazine *presence*, not that it is mechanically locked — see
  [`docs/hardware-safety.md`](docs/hardware-safety.md).
- `of135i status` reports the loader sensor (magazine present/absent)
  and button state.
- **Multiple resolutions:** `--dpi 600|1200|2400|3600|7200` — all five
  hardware-verified. All non-3600 resolutions are dual-light (IR +
  visible) passes, so `--ir` decides whether the IR channel is written
  out and used for dust removal. 7200 dpi produces a 10512 px wide,
  ~1.3 GB raw frame — expect a long scan and a lot of RAM.

## Requirements

- A Plustek OpticFilm 135i (USB `07b3:1436`). No other model; see
  [Read this before you connect a scanner](#read-this-before-you-connect-a-scanner).
- Linux, Python 3.10+
- `pyusb`, `numpy`, `pillow`
- The scanner connected via USB

## Install

```bash
git clone https://github.com/cgillinger/opticfilm135i-linux.git
cd opticfilm135i-linux
python3 -m venv .venv
.venv/bin/pip install pyusb numpy pillow
# USB access without root: install the udev rule, then re-plug or power-cycle the scanner
sudo cp udev/60-of135i.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger
```

Nothing below needs `sudo` once the udev rule is in place. Check the
install without touching the scanner's state:

```bash
.venv/bin/python -m of135i version          # driver version + git revision, no USB
.venv/bin/python -m of135i doctor           # read-only hardware report (scanner on)
```

## Usage — the normal workflow

The scanner is driver-managed: after every power-on the magazine must
be loaded through the driver before anything can be scanned, exactly as
the vendor application does it.

```bash
# 1. Load. Interactive: run it in a terminal window. It runs the
#    vendor's app-start jog, then asks you to take the magazine fully
#    OUT and reinsert it to the stop, then feeds and positions it.
.venv/bin/python -m of135i load

#    If the last session ended with the magazine still LATCHED (e.g.
#    after `of135i eject` was never run) and you then power-cycled the
#    scanner with it still in, the first plain `load` will stop at the
#    feed instead of engaging (docs/test-log.md Test 49). Run
#    `of135i load --release` first (releases the magazine, then stops),
#    power-cycle again, and run `of135i load` from the now-loose magazine.

# 2. Check by hand: the magazine is latched (does not pull out) and the
#    button LED is blue. The driver cannot sense the latch.

# 3. Scan. Raw 16-bit linear negative (the driver's product) ...
.venv/bin/python -m of135i scan --frame 1 --ir -o frame1.tiff
#    ... or a preview positive, correctly oriented
.venv/bin/python -m of135i scan --frame 1 --ir --positive --rotate 90 -o frame1-positive.tiff
#    ... or the whole strip in one go (rulle-f1.tiff ... rulle-f4.tiff), ejecting at the end
.venv/bin/python -m of135i scan --frames 1-4 --ir --positive --rotate 90 --eject -o rulle.tiff
#    other resolutions
.venv/bin/python -m of135i scan --frame 1 --dpi 2400 --positive -o frame1-2400.tiff

# 4. Eject (if not done by --eject). The magazine then sits loose in the slot.
.venv/bin/python -m of135i eject
```

**Next strip, same power-on:** after an eject, swap the strip and push
it in to the stop, then `of135i load --next-strip` skips the jog and the
reinsert prompt entirely — a vendor USB capture (2026-09-25,
docs/protocol-notes.md Pass 14 addendum 4) shows QuickScan's own
between-strip load doing the same. It refuses on a cold (power-cycled)
scanner, where the full `of135i load` is required instead. Hardware-
verified once (docs/test-log.md Test 89): feed and traverse completed on
the first poll and the next frame positioned exactly like the strip
before it. Saves three motor moves and one remove-and-reseat per strip.

Every scan runs the aperture-registered production contract: the
scanner reads a window covering the whole aperture plus a 0.75 mm
margin per side (`--overscan MM` tunes it), both plastic edges are
detected in the delivered image, and the product written to `-o` is
cropped to them. The full uncropped window is always preserved beside
it as `<o>.overscan.<ext>`, and the `.diag.json` sidecar records the
coverage verdict and margins. If coverage cannot be verified, **no
product is written** for that frame — only the overscan raw and the
sidecar — and the command exits non-zero. On dual-light scans (`--ir`,
other resolutions) coverage is measured on the visible frame and the
IR channel is cropped to the same lines, so the two stay exactly
registered; `<stem>-ir.overscan.tiff` preserves the full IR frame.
The IR channel is colour-line aligned like the visible image (the three
CCD rows are staggered under IR light too; since v0.1.2 — before that
every dust speck appeared three times in the IR image).
(Hardware-verified on every profile: plain 3600 in Tests 57–60, the
five dual profiles in Test 61, including measured sub-line IR-to-
visible registration.)

With dust removal (`--ir` without `--no-clean`) the overscan frame is
already cleaned too; the pixels it replaced are kept in
`<stem>.undust.npz` (see "Undoing dust removal" below).

**A scanner whose frames sit early or late.** The positioning model was
fitted on one scanner. On another unit the holder can sit a fraction of
a millimetre away from it: every frame then has a small margin on one
side and a large one on the other, and the tightest frames (4 and 5 on
the unit that reported it, issue #61) fail with `leading margin below
min_margin_mm`. The failure message then suggests the correction, and
`--position-offset MM` (on `scan` and `digitize`) applies it: every scan
window is moved along the strip by that much, negative for earlier
(`--position-offset -0.5` on that unit). A unit's value can be set once
in the environment instead of on every command, `export
OF135I_POSITION_OFFSET=-0.5`; the flag overrides it. Read the value off a frame's
`.diag.json`: with `coverage.leading_margin_mm` and
`coverage.trailing_margin_mm` the offset that centres the opening is
`(leading − trailing) / 2`; aim for the two margins to come out about
equal (0.6–0.8 mm each at the default overscan). The margins, window
length and transport checks are otherwise unchanged, and the value is
recorded in the sidecar. Frames already scanned and refused do not need
scanning again: see `recrop` under "Other commands".

`--park {semantic,verbatim}` selects the park phase: `semantic` (the
default) sends the same motor sequence with real condition waits,
`verbatim` replays the captured stream byte for byte (see
docs/replay-analysis.md).
`--warmup-budget SECONDS` bounds how long a scan waits for the lamp.
`--cal-wait-scanstop {enforce,off}` (default `enforce`) makes calibration
wait, by reading two status registers, until the scanner has stopped
between acquisitions; `off` sends exactly the transfers of a driver
without it (docs/cal-scanstop-gate.md).

### Bulk digitisation (a box of film, strip by strip)

`of135i digitize` runs one strip end to end — load, scan the strip's
frames, eject — into a resumable staging tree, and records each strip in
an append-only manifest. `--frames` says how long the strip is; it
defaults to `1-4` for 135 (so a four-frame strip is never scanned as six;
use `--frames 1-6` for a full-length strip) and to `1-6` for `--film 110`,
where the stop-at-empty rule ends a short strip early. Run it once per strip; the roll number advances
from the manifest **and** the roll directories already on disk (per
`--prefix`), so you can stop and pick up where you left off.

```bash
# Insert a strip, then:
.venv/bin/python -m of135i digitize --out ~/scans/boxA --prefix boxA-
# -> loads, scans, ejects, writes ~/scans/boxA/boxA-roll-001/f{1..4}.tiff
#    (+ -ir.tiff + .diag.json) and appends ~/scans/boxA/manifest.jsonl.
# Insert the next strip and run the same command again (roll-002, ...).
```

**Whole-strip sweep (`--sweep`).** For the dual-light profiles (the
default 3600 dpi with IR, and 600/1200/2400/7200) `digitize --sweep` scans
the whole strip in a single pass — one calibration, one positioning move,
one park — into `sweep.raw` in the roll directory, and cuts the frames from
it in software; every frame goes through the same writer and the same
aperture coverage check as the per-frame cycle. `--frames` must be a
contiguous range of **at most four apertures** (no longer sweep has run on
hardware; longer ranges are refused until a dedicated test, owner's decision
after Test 112). `sweep.raw` (1.3–2 GB) is deleted after a fully
successful roll unless `--keep-sweep`, and is always kept (with a note on
stderr) when anything fails or does not verify; `--sweep --from-sweep
--roll N` rebuilds a roll offline from it. **Hardware-run once** (Test 111,
2026-10-30: dual 3600 with IR, one four-frame strip, 4 of 4 apertures
verified, eye-accepted, about 31 % faster than the per-frame cycle); the other profiles
are not yet run. Plain 3600 (`--no-ir`, black-and-white film) is **not**
available as a sweep: its first hardware run (Test 112, 2026-10-31) ended
with the magazine displaced and the park stalled, and the path is
withdrawn — `digitize --sweep --no-ir` is refused and black-and-white film
keeps the per-frame cycle. See `docs/whole-strip-sweep-design.md` and
`docs/test-log.md`.

The main `fN.tiff` is always the **raw negative** (calibrated,
channel-aligned, and — with IR, unless `--no-clean` — dust-cleaned; not an
untouched sensor dump; `fN.undust.npz` keeps what the cleaning replaced,
see "Undoing dust removal" below). Do colour (inversion, white balance, tone) later
in your editor. On the plain 3600 path each frame carries the same
aperture-registered contract as `scan`: `fN.overscan.tiff` preserves the
full window, `fN.tiff` is the verified crop, and a frame whose coverage
does not verify gets **no** `fN.tiff` — the roll is recorded failed with
the reason in the manifest, and is re-run whole (or, when the opening was
located and only the margin was short, cropped from the overscan file
with `recrop`; and `--position-offset` corrects the next strips on a unit
whose frames sit early or late). `--positive` writes a **separate** `fN-preview.tiff` and
leaves the negative untouched; `--roll N` targets a specific roll,
`--no-ir` drops the IR output (non-3600 profiles still capture dual-light).
**One folder per film, numbered 01–36 (`--album NAME`).** A film comes as
several strips, and each strip gets its own `roll-NNN/` with the holder's
`f1`–`f6` names. Give every strip of one film the same `--album Rolle01`
and the photographs are also collected in `<out>/Rolle01/` as `01.tiff`,
`02.tiff`, …, `36.tiff` (with `NN.diag.json` beside each), numbered
through the strips in the order they were scanned. The numbering is
gap-free: a strip's images follow the previous strip's, and an empty
opening (a short strip) takes no number. A frame that was scanned but not
delivered (coverage not verified, only its overscan file exists) keeps its
number reserved and is listed as missing in `Rolle01/index.json`, so the
gap is visible; `recrop` delivers it under that number. The numbered
files are hard links to the roll products (no extra disk), and the album
is rebuilt from the manifest after every strip and at any time with
`of135i album -o DIR Rolle01`, so a `--force` re-run of a strip renumbers
the strips after it. 135 only (110 numbers its photographs itself).
`--film 110` digitises a 110 strip as a roll of passes: run the roll again
(`--roll N`) with the strip re-seated — slid or turned end for end — until
nothing is missing; frame files are `p1-f1.tiff`, `p2-f1.tiff`, …, each
photograph is written once as `image<N>.tiff` by the best copy seen, and
from the second pass the numbering recognises the earlier images instead
of trusting the seating (`docs/film-110.md` §11, §13; hardware-verified in
Test 104, 2026-10-22, slides and a turned strip included).
`digitize --film 110 --roll N --from-frames` rebuilds a roll offline from
its stored `p<k>-f<N>.tiff` frames (renumbered, photographs rewritten, the
old `image*.tiff` moved to `superseded-<UTC>/`, no scanner touched) after a
driver correction (`docs/film-110.md` §14). The printed border between
pictures now locates 110 images when the holes cannot be read
(`docs/film-110.md` §8 step 9). Each pass now ends with a report in the
holder's own words (apertures 1-6, bars between them, "towards aperture 1/6"),
ONE joint suggestion for where to slide the strip next, and numbers that count
frame positions from the strip's front end (`docs/film-110.md` §15).
Resume is **between strips**: the roll number advances past the highest
recorded or on-disk roll, an existing roll is not overwritten without
`--force` (which first clears that roll's previous `fN.tiff`, `-ir`,
`-preview`, `.diag.json` and `.undust.npz` files by exact name, so the dir
is not a mix of two runs; `-uncleaned` copies and your own files stay), and an interrupted strip is recorded
failed (`interrupted` when a Ctrl-C stopped a scan pass and the holder was returned) and re-run whole
(there is no mid-strip resume). The manifest records per-frame calibration
and whether a residual dark_b was auto-corrected (docs/test-log.md
Test 32–33).

On the dual (IR) paths the aperture is located on the IR channel first —
it is blind to the picture, so film content cannot hide the edge — and on
the visible frame only if IR does not verify. Each per-frame manifest
entry records `coverage_source` (`"ir"` or `"visible"`; the diag sidecar's
`coverage` block carries the same `source`), and a `coverage_warning`
when a margin exceeds 2.0 mm (production maximum 1.10 mm): the opening
found is shorter than the holder's, as on a film end that is opaque to
the measuring channel; the frame is still written. A verified frame is then
checked for **film**: an empty holder slot passes coverage, because
coverage checks the opening, not what is in it. An empty opening (at
least 95 % of the sampled pixels saturated in all three channels;
`aperture_crop.EMPTY_APERTURE_SHARE`) gets only its `fN.overscan.tiff`
(and `-ir.overscan.tiff`) — no `fN.tiff`, `-ir` or preview — and its entry
records `film_present: false`, `saturated_share`, `coverage_verified: true`
and `coverage_reason: "empty aperture"`; frames with film record
`film_present: true` and `saturated_share`, and the sidecar gets a `film`
block. A strip end inside the opening — part open light, part film — is
film: the frame is written and `saturated_share` says how much of the
opening was open (an empty slot measures 0.99999; a leader frame on the
first production series measured 0.54 over unexposed base). An empty frame is not a coverage failure: it
never makes the roll fail and the exit code stays 0. After an empty frame
that follows at least one frame with film in the same strip, the strip is
taken to have ended: the remaining requested frames are skipped (no
hardware work), the roll record gets `skipped_frames` and
`stop_reason: "empty aperture at frame N"`, and the eject still runs
(`frames` keeps the requested list; a skipped frame has no per-frame
entry). An empty slot before any film frame never stops the strip.
`--no-stop-at-empty` scans every requested frame regardless.

For a flat-field experiment without the hardware, each frame that measured
a fresh calibration also gets `fN.cal.npz` (numpy `savez_compressed`, about 13
MB per frame on the dual path, 3 % of the raw data) next to its `.diag.json`: `white_line`, `dark_a`, `dark_b`,
`shading_meas`, `verify_meas`, the uploaded shading tables
(`shading_table`/`shading_table2`, or `shading_table_a/_b` and
`shading_table2_a/_b` on the dual path), `gain_codes`, `offset_codes`,
`dpi`, `dual` (`shading_meas` is the dark measurement, `verify_meas` the
white one; on the dual path its odd lines are the visible pass and its
even lines the IR pass). Frames that reuse the cached calibration have
none (the sidecar's `cal_data` field is `null`). `--no-cal-data` (on
`scan` and `digitize`) skips the file. The white measurement is guarded
before the per-pixel gain is computed (`calibrate.guard_white_dips`): a
dust speck in the calibration light path dims a few columns of it, the
gain then over-corrects them and the frame carries a bright line through
its whole height — on the first production series one speck, 0.1 mm
wide, 2–4 % bright lines in 36 of 40 frames. A narrow dip (at most 40
columns, deeper than 1.5 %) that shows in all three colour channels is
replaced by its neighbourhood's running median; the sensor's own dim
pixels are single-channel and are left to the gain table. The guarded
dips are listed in the sidecar's `white_dips`; `tools/cal_dips.py
<stem>.cal.npz` lists them for exported data together with the
per-column factor that corrects a frame scanned before the guard
existed. A **blocked** white measurement is filled before that
(`calibrate.guard_white_blockage`): the white reference is measured in
front of aperture 1, and a 110 strip whose front end lies a little into
the holder's end blocks it over the film band's columns (Test 107: 2–3 %
of the clear level over ~16 mm), so visible R and IR clipped in every
frame of the pass. A wide region bounded by steep steps is filled from the
newest clean profile of the same kind, scaled by the measurement itself on
the clear columns either side (within 1 % of the true level on real data;
without a reference, linear interpolation, within ~4–8 %). Every
calibration without a blockage keeps that profile current in the state
directory (`$OF135I_STATE_DIR`, else `$XDG_STATE_HOME/of135i`, else
`~/.local/state/of135i`); `tools/white_reference_seed.py <stem>.cal.npz`
seeds it from exported data. The filled ranges are listed in the sidecar's
`white_blocked`. Where the strip lies is never the operator's problem.
(Python driver only; the SANE backend computes its tables in C++ without
these guards.) Console output is also protected: a closed
stdout/stderr pipe can no longer abort a scan.

### What the driver knows about the magazine

| term | meaning | how it is known |
|---|---|---|
| **present** | something is in the slot | loader sensor (reg 0x101 bit 0x08), trusted before the first write of a session only |
| **load completed** | the feed pulled the cassette past the sensor and the traverse finished | the load flow's verified completions (f455, dc55) |
| **latched** | mechanically locked, blue LED | **only you can tell** — check by hand before scanning |
| **start state** | what the transport was doing when the session opened | reg 0x01: `0x22` idle-homed (normal), `0x00` cold (a load must follow), anything else refused |

### Other commands

```bash
.venv/bin/python -m of135i status                  # registers, loader sensor, button (read-only)
.venv/bin/python -m of135i doctor --json report.json   # full read-only health report
.venv/bin/python -m of135i watch                   # ejects on the Eject button only; prints other buttons
.venv/bin/python -m of135i buttons [--duration S]  # read-only: print button presses
.venv/bin/python -m of135i recrop --min-margin 0.05 roll-006/f4.overscan.tiff   # no scanner: crop a refused frame
.venv/bin/python -m of135i album -o Scans Rolle01   # no scanner: rebuild a film's numbered folder
.venv/bin/python -m of135i undust roll-006/f4.tiff # no scanner: uncleaned copies of a dust-cleaned frame
```

Both `watch` and `buttons` decode presses from reg 0x31 only after they
have read it at rest as measured on one unit (the three button bits set,
(value & 0x68) == 0x68); otherwise they print one note with the value
read. A unit whose register is laid out differently therefore gets no
presses, and no eject, from the register; presses arriving on the
interrupt endpoint are handled as before. Verified offline only.

`recrop` makes `fN.tiff` (and `fN-ir.tiff`) from a frame's preserved
`fN.overscan.tiff` (and `fN-ir.overscan.tiff`) without scanning again.
Use it for a frame that was refused with a margin below the 0.15 mm
floor but whose opening was located (the usual case on a unit whose
frames sit early or late, issue #61): `--min-margin 0.05` accepts such a
frame, `--force` accepts any located edge. It does exactly the delivery
step of `scan`/`digitize` on the stored files (IR first on a dual frame,
an empty opening refused as `digitize` refuses it, both channels cropped
to the same lines, rotated as the files are), reads the resolution and
rotation from `fN.diag.json` (or both `--dpi` and `--rotate`), never
alters the overscan files, refuses to overwrite a product without
`--overwrite`, writes a `fN.recrop.json` record, and leaves the digitize
manifest as it was. A `scan --positive` frame cannot be recropped (its
overscan file is the positive rendering; `digitize --positive` frames
are fine, their overscan is the negative). Exit 0 when every frame was
written (or, with `--dry-run`, would be), 4 when a frame did not verify
at the chosen floor or its opening was empty, 2 when any frame could not
be processed at all (a missing file, unknown settings, a product in the
way; this outranks 4).

The exit codes of `watch` are also printed by `of135i watch --help`; the
text below is the same and a test keeps the two identical.

```text
Exit codes: 0 = Ctrl+C while idle (including during the button poll); 1 =
error, refusal (an eject refused before any write also exits 1) or absent
device; 3 = scanner busy (another process holds the lock); 75 = eject
raised, or Ctrl+C arrived during the eject itself: power-cycle the scanner
before restarting. 75 is EX_TEMPFAIL ('retry later') but here it means the
opposite, do NOT restart automatically: set RestartPreventExitStatus=75 for
systemd. A failed eject previously exited 1, so supervisors and wrappers
need updating; 130 = Ctrl+C anywhere else (startup, the read-only
magazine-presence check): nothing was in progress. Eject completion timeouts
only warn and still return success; exit 75 does not detect them.
writes_attempted counts for the whole watch session, so after one successful
eject a later refusal that sends nothing also exits 75.
```

`doctor` is strictly read-only on the wire (USB control reads and
descriptor queries only — no register writes, no motor commands, no
`initialize()`/`cold_init()`): it prints USB descriptor info, the
GL chip id, the derived engine state, a dump of every register the
vendor driver itself is observed reading, magazine/button status, and
host info. Every `scan` additionally writes a `<output>.diag.json`
sidecar per frame with the computed calibration values, phase timings,
lamp-warmup measurements and poll/mismatch counters — disable with
`--no-diag`.

#### Undoing dust removal

Every frame written with dust removal gets `<stem>.undust.npz` beside it:
the positions and original values of the pixels the cleaning changed, with
a SHA-256 of the uncleaned frame (typically about 1-2 MB for a 3600 dpi
strip frame, more for slides). `of135i undust FILE` (any of the frame's
names) writes `<stem>-uncleaned.overscan.tiff` and, when `<stem>.tiff` is
still a crop of the overscan frame, `<stem>-uncleaned.tiff`. No existing
file is altered; `--overwrite` replaces earlier `-uncleaned` files. It
writes nothing if the record and the overscan file do not give back the
recorded frame. Exit 0 when everything was restored, 2 when anything was
not (an edited product: only the overscan frame is restored).

- The overscan copy is identical to what `--no-clean` would have written.
  The cropped copy holds the uncleaned pixels of the delivered crop; if
  coverage was measured on the visible image rather than IR, the crop
  edges may differ from what `--no-clean` would have chosen.
- `scan --positive`: the original negative values are in the record, but
  the positive file cannot be rebuilt, and `undust` refuses.
- 110 `image<N>.tiff` photographs are not restored directly: restore the
  frame file (`p<k>-f<N>`) and cut again.
- A record that cannot be written is only a warning; the frame is
  delivered as usual. A whole-strip sweep then keeps `sweep.raw`.
- Frames scanned before this existed have no record.

Verified offline; not run on hardware. The idea of keeping dust removal
reversible comes from the sasha-nordiclab/optiscan135 project
(https://github.com/sasha-nordiclab/optiscan135, MIT); the idea only was
taken, no code.

### When something goes wrong

Every error message ends with the next safe action. The rules behind them:

- A refusal before the first write ("No commands were sent") means the
  scanner was not in a known start state, another process holds it, or
  an operation was asked for out of order (a scan before the load in a
  cold session). Nothing happened; fix the cause and run again.
- A failure after writes ("Power the scanner OFF …") means an operation
  stopped part-way: a motor completion that did not arrive, a USB error,
  Ctrl-C. The driver never sends recovery commands. Power-cycle, then
  start again with `load`.
- The scanner leaves the USB bus about five minutes after a session
  ends and does not come back by itself; a power cycle wakes it.
- `dark_b is residual and no healthy dark_b has been measured this
  session` (issue #35) means calibration started the next acquisition
  before the scanner had stopped. The default `--cal-wait-scanstop
  enforce` waits for that; the message only appears with `off`. If
  `enforce` itself reports that the previous acquisition is still running
  after 0.3 s, power-cycle and report it on the issue with the
  `.diag.json`; `--cal-wait-scanstop off` is the way back
  (docs/cal-scanstop-gate.md).

Exit codes: `0` success, `1` refused or failed (details on stderr),
`2` usage error, `3` scanner busy (another of135i process holds the lock;
nothing was sent, no power cycle needed), `4` the scan ran to the end but
aperture coverage was not verified for at least one frame (no product for
that frame; the overscan raw and the sidecar are kept), `5` 110 film only:
a product was refused or photographs were written unnumbered, `75` watch eject raised or was
interrupted (power-cycle before restarting; do not auto-restart, see `watch`
above; a failed watch eject used to exit 1), `130` interrupted (Ctrl-C
anywhere except idle `watch` (0) and a `watch` eject (75)). The exit code
is 130 also when Ctrl-C stopped a scan pass and the holder was returned
(verified offline; not run on hardware): the message then says no power
cycle is needed, and nothing was written for that frame.

### Release check

```bash
.venv/bin/python tools/release_check.py     # runs every offline test file, requires a clean checkout
```

### Autonomous hardware test block

```bash
# magazine loaded through `of135i load` and checked latched, scanner idle/homed
.venv/bin/python tools/hwblock.py warm --repeat 10 --skip-dpi-change --eject --out results/warm-01
```

(The former `cold` block is retired: a cold-started session loads
before it scans, so cold-start verification is `of135i load` followed
by the warm block.)

`tools/hwblock.py` runs a long, unattended block of already-verified
`scan`/`eject` operations (reproducibility, batch, DPI-change, and
cold-start checks) behind a single human confirmation, recording every
image, `.diag.json` sidecar, and a `summary.json`/`report.md` report —
and stops immediately on the first anomaly.

For a report from another unit, run the cross-unit protocol: `python3 tools/cross_unit_check.py --out results/xu-01` (docs/cross-unit-protocol.md).

Troubleshooting: if the device is not found, check that nothing else
holds it (a virtual machine's USB passthrough, another scanning
application) and that it has not entered standby — the scanner drops
off the USB bus after ~5 minutes of inactivity and needs a physical
power cycle to reappear. Run the offline test suite
(no hardware needed):

```bash
.venv/bin/python tests/test_offline.py
.venv/bin/python tests/test_calibrate.py
```

## How it works

The GL126 speaks the Genesys vendor protocol over USB control transfers.
The protocol was reverse-engineered from USB captures of the Windows
driver and is documented in [`docs/protocol-notes.md`](docs/protocol-notes.md)
— transport layer, register semantics, motor/positioning model (relative
FEEDL stepping from the carriage's current position, 38.0 mm frame pitch), calibration data flow, image format
(pixel-interleaved RGB16, 3762 px/line @ 3600 dpi) and the two-stage
shading correction. [`docs/driver-design.md`](docs/driver-design.md)
describes the architecture; [`docs/cal-analysis.md`](docs/cal-analysis.md)
the calibration formula reverse-engineering; [`docs/replay-analysis.md`](docs/replay-analysis.md)
classifies the replayed command stream and sets the order for turning
it into semantic register sets and explicit waits.
[`docs/capture-guide.md`](docs/capture-guide.md) describes how such a
capture is made, for a unit or model that behaves differently (at your
own risk; the manufacturer's software drives the scanner during it).

The driver executes the captured command stream as data tables
(`of135i/tables.py`, regenerable via `tools/gen_tables.py`) with live
calibration values injected at well-defined points. This repository
contains **no vendor code or vendor configuration files** — only derived
interoperability constants and our own code.

## Roadmap

- [x] IR channel capture (`--ir`): separate visible + IR output, dual-light calibration
- [x] IR-based automatic dust/scratch removal (multi-scale inpainting, on by default with `--ir`)
- [x] Resolution profiles: all five DPIs (600/1200/2400/3600/7200) hardware-verified
- [x] Whole-strip batch scanning (`--frames 1-4`, `--frames 1-6` for a full-length strip)
- [x] Eject from a loaded magazine, before or after scanning
- [x] Magazine loading through the driver (the vendor's insert flow replayed whole; latched 3/3, 2026-09-05)
- [x] Per-frame positioning wait scaled with the move length (frame 4 of a batch was scanned mid-move before; fixed and verified against the vendor's output, 2026-09-05)
- [x] Residual dark_b handled: on later batch frames the device can return a stale buffer instead of measuring; detected and the session's healthy dark_b substituted, else fail-closed (Test 32–33)
- [x] Bulk-digitisation workflow (`of135i digitize`): one strip per run into a resumable staging tree with an append-only manifest
- [ ] Speed tuning (trim the replayed command stream)
- [x] Cold-start initialization from a bare power-on
- [x] udev rule for rootless operation
- [x] Loader sensor and button event reading
- [x] ICC-tagged output (`--positive` TIFFs carry an sRGB profile; raw negatives are untagged linear data)
- [x] Baseline-conformant TIFF resolution tags (the file states its own dpi, so physical size survives; the 2400 dpi profile is anisotropic — 3600 across, 2400 along — and the TIFF carries per-axis X/Y resolution that follows the image's orientation)
- [ ] SANE genesys backend support for GL126 (upstream goal) — the backend works locally: installed as a normal genesys build ([docs/sane-install.md](docs/sane-install.md)), all five resolutions and the infrared pass hardware-run and eye-accepted for geometry (Tests 62–71), scanning from `scanimage` and digiKam (Test 74), and the magazine loaded and ejected by the backend itself (Tests 75–77); design and hook history in [`docs/sane-port.md`](docs/sane-port.md). Open: the upstream submission — submitted 2026-09-29 as merge request !1032 ([docs/sane-wp3-submission.md](docs/sane-wp3-submission.md)), under review, not merged

## Status & disclaimer

Working prototype, developed and tested against a single OpticFilm 135i
unit, with reports from two more 135i units (issue #35) and from one
OpticFilm 135, which is not supported (issue #72). **Use at your own
risk.** The software drives a motorised mechanism without position
feedback; a software error, an unexpected scanner state or an
unsupported unit can jam the film holder or stall the motor, and the
authors accept no liability for any damage. There is no warranty of any
kind. This project is not affiliated with, endorsed by, or supported by
Plustek Inc. Plustek and OpticFilm are trademarks of their respective
owner; they are used here only to identify the hardware this software
interoperates with.

## Acknowledgements

Everything up to October 2026 was built and verified on one scanner. Two
users have since run the driver on their own units and reported back
(issue #35):

- **[Krustenviech](https://github.com/Krustenviech)** ran it on a Steam
  Deck and reported the calibration
  failure with the logs and register dumps needed to work on it. Their
  later A/B on the Deck (two ungated runs failed in calibration, six gated
  runs completed) showed that the stop gate removes the failure there, and
  is the evidence the gate being the default rests on, together with
  bearyjd's.
- **[bearyjd](https://github.com/bearyjd)** saw the same failure on a
  their own unit, proposed a cause (the host re-arms the next calibration
  acquisition before the scanner's engine has stopped), wrote the
  calibration stop gate (`--cal-wait-scanstop`) with its offline tests in
  a fork, and ran an A/B on their unit (gate off 0 of 3, gate on 3 of 3).
  The code on master is a port of that work, with bearyjd as co-author.

If you got the driver working, or failing, on another unit, an issue
saying so is genuinely useful.

## License

Multi-licensed by area — see **[LICENSING.md](LICENSING.md)**. Every part
requires attribution to Christian Gillinger.

- **Driver** (`of135i/`, `tools/`): GPL-2.0-or-later **or** MIT, your choice —
  so it can be used in GPL software or in a proprietary product.
- **SANE backend** (`sane/`): GPL-2.0-or-later (it builds on sane-backends).
- **Documentation** (`docs/`): CC BY 4.0 — and the protocol facts are free to
  use regardless, with credit requested.
