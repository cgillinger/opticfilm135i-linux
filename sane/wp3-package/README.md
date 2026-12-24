# WP-3 package — the exact SANE submission series, exported

**Status: revision v13 prepared and pushed 2026-12-24.** The merge
request (!1032,
<https://gitlab.com/sane-project/backends/-/merge_requests/1032>) holds
v13 since 2026-12-24 (fork source branch `wp3-gl126-submission-v5`, tip
`0506bf624`; before that v10, tip `4a6b1b4da`, pushed 2026-12-08). v13 is v12 with one commit added on top, v12 is v11
with one and v11 is v10 with one: the ten v10 commits keep their ids and
the base is unchanged, so nothing is rebased and v13 is a fast-forward of
v10. The owner pushed it with:

```
git -C ~/Dokument/Github/sane-wp3-v13 push fork wp3-gl126-submission-v13:wp3-gl126-submission-v5
```

The series is exactly this repository's `sane/` (the nine `gl126_*` files
and `gl126-integration.patch`) with the two exposure-time edits described
under v7, as thirteen commits in
two forms that recreate it without manual reconstruction.

## Why v13 exists

- **Commit 13, "say that the backend has run on a second unit":** the
  `.desc` comment now reads "Experimental: developed on a single unit;
  also run on one other user's unit.", and a comment in `gl126.cpp` no
  longer says that only one unit exists. Comments and description text
  only; no code changes. v12 was run on hardware (Test 128) and was not
  pushed on its own.

## History: why v12 existed (contained in v13)

- **Commit 12, "do not write the scan counter when parking":** the end of
  every scan pass sent two control writes with value `0x008b` (an address
  and two data bytes) copied from captures of the vendor's software. They
  are the vendor's scan counter in the scanner's serial flash, so v10 and
  earlier (and v11) wrote a fixed old count to the scanner at every park.
  The two writes are removed from the park program of all six profiles
  (`gl126_tables.cpp`); every other write, read and wait, and their order,
  are unchanged.

## History: why v11 existed (contained in v12)

- **Commit 11, "bring the two pixel rows together at 7200 dpi":** at
  7200 dpi the sensor delivers two rows of 3600 dpi pixels in each line,
  4 lines apart along the film, and the backend delivered them as read, so
  edges across the film had a fine comb. The 7200 dpi sensor entries get
  `stagger_y` {0, 4} (`tables_sensor.cpp`) and the core's existing
  pixel-shift step corrects it (`gl126.cpp`, `gl126_ops.{h,cpp}`). The
  frontend receives 4 lines fewer at 7200 dpi (10660 instead of 10664).
  The lines read from the scanner and the registers written are unchanged,
  and so are the other resolutions.

## History: why v10 existed (the series before this one)

- **Commit 8, from bearyjd (PR #84, author kept):** "log what the
  magazine load saw when a program op fails". On one unit "Load film"
  fails after the magazine edge and the settle, and the log could not say
  why. The patch logs, at DBG_info, values the code already reads: the
  reg 0x101 poll the edge was seen on, the registers checked after the
  settle, the reg 0x32 value LOAD's op 0 reads, and, when a magazine
  program op fails, the polls of that program before it and the poll that
  timed out (`RunResult` gains `timed_out`). Log text and in-memory
  bookkeeping only.
- **Commit 9, from bearyjd (PR #84, author kept):** "tell the operator
  when to take the magazine out and push it back in; give a next step
  when the load fails". One more `DBG` line when the edge wait starts, a
  "Next step" sentence in the load failure message, and a `FILM MAGAZINE
  (GL126)` section in `doc/sane-genesys.man`. Text only.
- **Commit 10, the slide holder (issue #70):** a string option `holder`
  (`strip`, the default, or `slide`) in the Film group, right before
  `frame`. With `slide`, `frame` counts the four openings (the range
  swaps between 1-6 and 1-4, RELOAD_OPTIONS | RELOAD_PARAMS); the pass is
  positioned and sized from a generated slide ledger
  (`<KEY>_SLIDES[4]` per dual-light profile, `Profile::slides`, null for
  plain 3600 dpi) with the same POSITION program and move as the strip;
  for the slide holder FEEDL plus the wire travel must also stay inside
  the existing ceiling. An opening outside 1-4 and the slide holder at
  plain 3600 dpi are refused before anything is written. The man page
  gets a paragraph on `holder` in the section commit 9 adds, saying that
  for a slide the backend delivers the whole overscan window and leaves
  cropping to the frontend. The commit carries a `Co-authored-by` line for
  bearyjd, whose PR #86 made the ledger and its generator.

bearyjd's two messages are verbatim; neither contained a line referring
to an assistant session, so nothing was removed. Commits 8 and 9 add,
remove or reorder no `sanei_usb` call, register read or write, sleep,
wait, poll budget or timing constant (checked by reading the added and
removed lines of both patches: the only removed lines are one `DBG`
format and one error text; no added line touches `dev->interface`).

Every GL126 file in the v10 tree was byte-identical to this repository's
`sane/` of that day except `gl126.cpp`, which keeps the v7 divergence (the
`exposure_lperiod` assignment, and the comment above it, exist only in
`sane/`). This still holds for v13. `sane/gl126-integration.patch` carries the slide holder's
non-GL126 parts (`genesys.cpp`, `genesys.h`, `settings.h`) and, since
v10, the man page changes (base `1d47d7c`).

## History: why v9 existed (the series before v10)

On a fast host the backend, like the companion driver before it, armed
the next calibration acquisition while the previous one was still
running, and the second dark measurement came back as residual data,
which the backend detects and refuses. Two other units showed this in the
companion driver on every scan (this repository's issue #35); the
backend had never been run there. Commit 6 (commit 7 follows below):

- **The two reads after each calibration SCAN-clear are masked polls.**
  Bit 0 of reg 0x100 clear, then bit 0 of reg 0x101 clear, 300 ms each,
  4 ms apart, in the seven acquisition programs of every profile (42
  sites). The one site the vendor polls (plain 3600 dpi, after the
  shading measurement) keeps its class-F match and its 5 s and also
  requires bit 0 clear. 84 ops in `gl126_tables.cpp` differ, in kind,
  mask, want and timeout only; with a scanner that has already stopped
  the transfers are v8's.
- **A timeout has its own text**, "the previous acquisition did not
  stop", and ends the scan with nothing further written (`gl126.cpp`).
- **A masked poll's reply buffer starts at a value that cannot match**
  (`gl126_ops.cpp`), so a control read that returns no data is never
  taken for the awaited state.

In the v9 tree every GL126 file was byte-identical to this repository's
`sane/` of that day except `gl126.cpp` (the v7 divergence, see below).

Commit 7 changes comments only. `gl126.cpp`, `gl126.h` and
`gl126_registers.h` started as copies of the gl124 files and named only
the new author; they now say which files they derive from and keep the
original copyright lines (Stéphane Voltz, Povilas Kanapickas). The banner
of the generated tables no longer says that reads and polls are not
reproduced.

## History: why v8 existed (v8 is the series before this one)

Status then: prepared offline 2026-10-15, pushed to the merge request
2026-10-16 by the owner, replacing v7's `cf21d4327`; v8 is v7 on then
current upstream plus the changes below.


The SANE maintainer asked why the backend takes a process lock shared with
an external (out-of-tree) driver. Decision (the owner's): drop the lock from
the submission entirely, and remove the other bench-specific names that had
leaked into upstream code. Changes against v7:

- **Process lock removed.** `gl126_lock.{h,cpp}` became `gl126_mark.{h,cpp}`
  and contains only the magazine mark (all its file hardening is unchanged:
  `O_NOFOLLOW`, `O_NONBLOCK`, regular-file and single-link check, atomic
  write by rename, a read failure means "no mark"). `sane_open_impl` and
  `sane_close_impl` no longer take or release anything; the lamp-off,
  `clear_halt` and no-`reset` handling at close is unchanged.
- **Mark path renamed:** `/tmp/sane-gl126-07b3-1436.magazine`, override
  `SANE_GL126_MAGAZINE_MARK` (a test facility). It was
  `$OF135I_LOCK_FILE` + `.magazine`.
- **Test env var renamed:** `OF135I_SANE_POLL_CAP_MS` ->
  `SANE_GL126_TEST_POLL_CAP_MS`; behaviour unchanged (only read when the
  interface is a mock and testing mode is on).
- **`.desc` status** `:basic` (v1 to v7: `:good`), and the comment ends
  "Experimental: developed and tested on a single unit." (commit 4).
- Base moved from `a8676a6f7` to `59d255866`; none of the new upstream
  commits touch `backend/genesys` or `backend/Makefile.am`.

Every GL126 file in the v8 tree is byte-identical to this repository's
`sane/` except `gl126.cpp`, which keeps the v7 divergence (the
`exposure_lperiod` assignment exists only in `sane/`, whose development
clone is based on the older upstream).

## What is in here

| file | what |
|---|---|
| `wp3-gl126-submission.bundle` | `git bundle` of the series, `59d255866..wp3-gl126-submission-v13`. Preserves the exact commit ids. |
| `0001-genesys-add-support-for-the-GL126-ASIC.patch` | commit 1 |
| `0002-genesys-add-the-Plustek-OpticFilm-135i-07b3-1436.patch` | commit 2 |
| `0003-genesys-frame-selection-and-magazine-handling-for-th.patch` | commit 3 |
| `0004-genesys-document-the-GL126-and-the-OpticFilm-135i.patch` | commit 4 |
| `0005-genesys-GL126-cold-start-restore-the-reg-0x32-write-.patch` | commit 5 |
| `0006-genesys-GL126-wait-for-the-scanner-to-stop-after-eac.patch` | commit 6 |
| `0007-genesys-GL126-name-the-gl124-files-the-GL126-files-d.patch` | commit 7 (comments only) |
| `0008-genesys-GL126-log-what-the-magazine-load-saw-when-a-.patch` | commit 8 (bearyjd, log text) |
| `0009-genesys-GL126-tell-the-operator-when-to-take-the-mag.patch` | commit 9 (bearyjd, text) |
| `0010-genesys-GL126-the-slide-holder.patch` | commit 10 |
| `0011-genesys-GL126-bring-the-two-pixel-rows-together-at-7.patch` | commit 11 |
| `0012-genesys-GL126-do-not-write-the-scan-counter-when-par.patch` | commit 12 |
| `0013-genesys-GL126-say-that-the-backend-has-run-on-a-seco.patch` | commit 13 (new in v13, wording only) |

Patches 1 to 12 differ from the v12 export only in their numbering
(`n/13`).

## Revisions

Base: sane-backends `59d255866046e5909208b3da3a6911dd2896a7ec` — "Merge
branch 'various_fix_warnings' into 'master'", `origin/master` as fetched
2026-10-15 from `https://gitlab.com/sane-project/backends.git`.

| # | commit | tree | subject |
|---|---|---|---|
| 1 | `ac80e0a8263284c2ce97620b2bd1bd53ef420ef6` | `68b644b3f11daf7710dda8900f566d7cd9909923` | genesys: add support for the GL126 ASIC |
| 2 | `787f0371851deee74449750466a172bae2dade76` | `86e1f25b776afc6ff7fb9ea95658b79188d91f76` | genesys: add the Plustek OpticFilm 135i (07b3:1436) |
| 3 | `506f5898ee03ecc8dd254c28a1a15f6830c06303` | `fbf1a80ae26fd519d6d92175894cae75be7676b7` | genesys: frame selection and magazine handling for the OpticFilm 135i |
| 4 | `cfb390a6d9922d0b39fa7eb498b2ceef01497264` | `caef408a84ad66d95005275b83aac4aa5afd1795` | genesys: document the GL126 and the OpticFilm 135i |
| 5 | `94628f3f2f538b7bc215d90d65ef1f92ff5dae6a` | `ab97f45fcb35d812262216f815423f3716a0159a` | genesys: GL126 cold start, restore the reg 0x32 write between moves 2 and 3 |
| 6 | `8f409b42c0da6c07e735d778497cd02cb97528d3` | `43df73bdcf2e1449699fa07b13badf43ad7514ae` | genesys: GL126, wait for the scanner to stop after each calibration acquisition |
| 7 | `18bea9b3242d0f099155a6be761273dca55132bb` | `60c3bff8768a39b201a2dd0282e733a45273a7de` | genesys: GL126, name the gl124 files the GL126 files derive from |
| 8 | `4aee8dff60c07b9079a6ab4de8d6d770615f492f` | `af3dc553602f493f902274fd49f1141153a96ee4` | genesys: GL126, log what the magazine load saw when a program op fails |
| 9 | `e671f07f1bfa857be5c4b9bc5bc7c4ef4af748d0` | `ce2b9a62e7df014fed86a0855409352f12a3ae50` | genesys: GL126, tell the operator when to take the magazine out and push it back in; give a next step when the load fails |
| 10 | `4a6b1b4da01af06e34d333d953f405c8492ef5da` | `2d7efbcf97f7cca62b83fad7c19be92e1e62efaa` | genesys: GL126, the slide holder |
| 11 | `06c90d3ac0d0a8b48c0b1a1d85fa51a918d0ef0c` | `393d549f1d76de1090d6ffd812e9eb8100be4348` | genesys: GL126, bring the two pixel rows together at 7200 dpi |
| 12 | `a31a4585be7c3fef5675a8db0c354be2a2c2fee7` | `812964d74dab911a0d8f2f3ebcd4aba220f2737f` | genesys: GL126, do not write the scan counter when parking |
| 13 | `0506bf62422d4b75aada2b87a7578597d5956a8c` | `59e7f9da6ee9dd55ab9f289dd76d3fc0b1cb858d` | genesys: GL126, say that the backend has run on a second unit |

The tip tree `59e7f9da…` is the identity of the package: any route below
that ends on that tree has recreated it exactly. v12 was tip
`a31a4585b…`, tree `812964d7…`; v11 was tip
`06c90d3ac…`, tree `393d549f…`; v10 was tip
`4a6b1b4da…`, tree `2d7efbcf…`; v9 tip `18bea9b32…`, tree `60c3bff8…`; v8
tip `94628f3f2f53…`, tree `ab97f45fcb35…`; v7 tip `cf21d4327b86…`, tree
`f2a530c170b9…`; v6 tip `ec21b712f1c1…`, tree `83568e8e8eaf…`.

### Hardware evidence for v13

Commit 13 changes no code, so nothing new was run on hardware; the runs
remain those of v11 and v12 (Tests 127 and 128).

### Hardware evidence for v12

- **Commit 12 (no scan counter writes):** run on the developer's unit with
  a build of the v12 worktree, not installed (`docs/test-log.md`, Test 128,
  2026-12-24): load, frame 1 at 3600 dpi Color, frame 2 at 600 dpi Color,
  eject, through `scanimage`; every park completed, no poll timeouts. The
  build's version banner still reads v11's `06c90d` (the string dates from
  the configure step); the park program in the log is v12's. **Not run
  with it:** 1200, 2400 and 7200 dpi and the infrared source.

### Hardware evidence for v11

- **Commit 11 (7200 dpi pixel rows):** run on the developer's unit with the
  v11 tree's own build, not installed (`docs/test-log.md`, Test 127,
  2026-12-24): load, frame 1 at 7200 dpi Color through `scanimage`, eject;
  10512 x 10660 px, 1 351 254 528 raw bytes, no poll timeouts, even and odd
  columns in register in R, G and B. **Not run on hardware:** the infrared
  source at 7200 dpi, frames 2 to 6, the slide holder at 7200 dpi with v11.
- Commits 1 to 10: see the evidence below, recorded for v10 and v9.

### Hardware evidence for v10, and whether it applies

- **Commit 10 (slide holder): run on hardware on two units, at 600 dpi
  only, with the GL126 sources built in the development tree (older
  upstream base, integration patch applied), not with this series' own
  build.** The developer's unit (`docs/test-log.md`, Test 125,
  2026-11-09): cold start, load, opening 1 (a mounted slide) and opening
  4 (empty), eject; FEEDL 6236 and 59471 as tabled, 1960 lines and
  10 301 760 raw bytes per pass, no poll timeouts. The second unit
  (bearyjd, issue #70, test-log external report of 2026-11-15): the same
  steps, the same FEEDL values, line and byte counts, no poll timeouts.
  **Not run on hardware:** openings 2 and 3, the other dual-light
  profiles (1200, 2400, 7200 dpi, 3600 dpi with infrared), the refusals
  (opening 0 or 5, plain 3600 dpi) through `scanimage`, and this series'
  own build with the holder option. The refusals and the geometry are
  covered by the offline suites.
- **Commits 8 and 9: offline only, not run on hardware.** The log lines
  and the failure text have never been seen from a real load; bearyjd
  offered one `scanimage` run on his unit when told which build to use.
- Commits 1 to 7: see the v9 evidence below (unchanged by v10).

### Hardware evidence of v9 (history)

**The v9 sources have run on hardware on two units.** On the
developer's unit (`docs/test-log.md`, Test 118, 2026-11-05): a cold load, frame 1 at
600 dpi and at plain 3600 dpi, and an eject, through the backend built
from this repository's `sane/` in the development clone and installed.
Both scans completed. All fourteen gate polls of the 600 dpi scan
settled at the first read; at plain 3600 dpi three of the fourteen found
bit 0 of reg 0x100 still set and waited 11 to 18 ms. That build is the
development clone's (older upstream base, the `exposure_lperiod` line
present), not the v9 tree itself; the GL126 files are otherwise
byte-identical. On a second unit that had shown the failure with the
ungated Python driver (bearyjd, issue #50, `docs/test-log.md` external
report of 2026-11-07): the v9 tree's own build, plus a logging-only
patch, run uninstalled; a cold load, frame 4 at 600 dpi and at plain
3600 dpi with the slide holder, and an eject, all completed. There all
fourteen reg 0x100 gate polls per scan found bit 0 still set at the
first read and waited 9 to 26 ms; no timeout. An earlier load attempt on
that unit missed with the known "transport ran, cassette not taken"
signature (entry of 2026-11-06), not a v9 matter. **Not run:** 1200,
2400, 7200 dpi and the infrared source with the gate; a timeout on
hardware. The earlier hardware tests
(Tests 62 to 92, 98) and the `tstbackend -l 1` runs (Tests 93, 94) were
made on earlier builds of the same GL126 sources.

## History: why v7 existed (v7 is the series before this one)

Upstream moved to `a8676a6f7`, 34 commits past `7103e09b0`. Among them is
a revert (`675c285e0`, `be064801b`) of the "scan exposure time" feature:
`Genesys_Settings::exposure_lperiod`, `SetupParams::exposure_lperiod` and
the frontend option `scan-exposure-time` (`OPT_EXPOSURE_TIME`) no longer
exist. The series touched all three, so the rebase has two parts.

- **One conflict**, `backend/genesys/settings.h` (commit 1): both sides
  added a field after `expiration_time`. Resolved by keeping our
  `unsigned frame = 1;` with its comment and not re-adding
  `exposure_lperiod`, following upstream's revert. Every other file
  merged without conflict (the OpticFilm 7600i changes `90a16470f`,
  `908b0cb7b` touched other model entries).
- **Two edits that the revert forced, not conflicts**, made inside the
  commits that introduced the lines:
  - commit 1, `backend/genesys/gl126.cpp`: the assignment
    `session.params.exposure_lperiod = dev->settings.exposure_lperiod;`
    is removed (the field is gone; the value was always 0 for GL126) and
    the comment above it no longer mentions the exposure field. Nothing
    else in `gl126.cpp` differs from v6.
  - commit 3, `backend/genesys/genesys.cpp`: the line
    `DISABLE(OPT_EXPOSURE_TIME);` in the GL126 block that deactivates
    options doing nothing on this chip is removed (the option is gone;
    nothing is left to deactivate), and the comment's mention of
    "scan-exposure-time" with it. This was found by the first v7 build,
    which failed to compile on the missing enumerator.
- **A fifth commit** carries the cold-start fix: the hand-written cold
  homing round had dropped a read-modify-write of reg 0x32 (set bit 0x02)
  that the vendor driver performs between motor moves 2 and 3. The change
  is in the generated `gl126_tables.cpp` only (three steps, one per
  homing round; `cold_init` 218 -> 224 transfers). Hardware evidence:
  `docs/test-log.md` Test 98 (both the companion driver and the backend).

v6 (2026-10-02): base `7103e09b0`, four commits, tip
`ec21b712f1c120c6cc6d041f98385dcdb1876dde`, tip tree
`83568e8e8eaf8d77add24174b2b473e819198c0a`. Earlier revisions are
described in `docs/sane-wp3-submission.md`.

## Recreate it

Either route needs a clone of sane-backends containing the base commit.

**Route A — the bundle (exact commit ids):**

```
git clone https://gitlab.com/sane-project/backends.git sane-backends
cd sane-backends
git fetch /path/to/wp3-gl126-submission.bundle wp3-gl126-submission-v13
git checkout -b wp3-gl126-submission FETCH_HEAD
git rev-parse HEAD            # 0506bf62422d4b75aada2b87a7578597d5956a8c
git rev-parse HEAD^{tree}     # 59e7f9da6ee9dd55ab9f289dd76d3fc0b1cb858d
```

**Route B — the patches (same trees, new commit ids):**

```
git clone https://gitlab.com/sane-project/backends.git sane-backends
cd sane-backends
git checkout -b wp3-gl126-submission 59d255866
git am /path/to/00[01][0-9]-*.patch
git rev-parse HEAD^{tree}     # 59e7f9da6ee9dd55ab9f289dd76d3fc0b1cb858d
```

The bundle's one prerequisite is `59d255866…` (`git bundle verify`, run
inside a clone that has it).

## Build

From the recreated branch, nothing from this repository is needed:

```
./autogen.sh
./configure --sysconfdir=/etc
make -j8 -C lib
make -j8 -C sanei
make -j8 -C backend libsane-genesys.la
nm -D backend/.libs/libsane-genesys.so | grep -c gl126     # 106
```

Note on the SONAME: sane-backends' `autogen.sh` patches libtool
(`patches/ltmain.sh.patch`) so that every backend plugin carries the
SONAME `libsane.so.1`; the v7 to v13 builds have it. The v6 and development
builds carry `libsane-genesys.so.1` (the patch had not taken there), as
does Fedora's packaged plugin. The installed backend is loaded by absolute
path, so the SONAME does not matter to the dll; it did matter to this
repository's probe-based tests, which link `-lsane-genesys` and would
resolve `libsane.so.1` to the system library. Since 2026-10-13 the tests
put a shim directory (`libsane.so.1` -> the built plugin) first on the
probe's rpath, so they test the build they were pointed at under either
SONAME.

## Verification of this export (v13, 2026-12-24)

With no scanner contact. The build rows were run in the worktree
`sane-wp3-v13`.

| check | result |
|---|---|
| Build of `59d255866` + the thirteen commits (`autogen`, `configure --sysconfdir=/etc`, `lib`, `sanei`, `backend/libsane-genesys.la`, `-j8`), gcc | exit 0, **0 compiler warnings** (the only warnings are autotools notices from `autogen.sh`) |
| exported symbols (`nm -D backend/.libs/libsane-genesys.so \| grep -c gl126`) | **106** (v12: 106) |
| `tools/release_check.py` with `SANE_BACKENDS_DIR` pointing at that build | FULL VERIFICATION PASSED, 829 tests passed, 0 skipped, on the committed export |
| `git bundle verify` in a clone holding the base commit | okay; one prerequisite, `59d255866…` |
| Route A: fetch from the bundle in a clone without the new commits | tip `0506bf62…`, tree `59e7f9da…`, identical |
| Route B: `git am` of the thirteen patches onto `59d255866` in such a clone | tree `59e7f9da…`, identical |
| symlinks in the recreated tree | 0 |
| patches 1 to 12 against the v12 export | identical except the `n/13` numbering |
| the GL126 files against this repository's `sane/` | byte-identical except `gl126.cpp` (the v7 divergence only: the `exposure_lperiod` assignment and the comment above it) |

Not run for v13: the upstream `genesys_unit_tests`, `tools/style-check.sh`,
the clang build, `make distcheck`, `tstbackend` (any level), `scanimage`
and any fork pipeline. v12's export ran the unit tests, the style check and
the clang build.

## What was pushed, and from where

v13 was pushed by the owner on 2026-12-24 from the local branch
`wp3-gl126-submission-v13` (the `sane-wp3-v13` worktree of the
sane-backends clone) to the fork branch `wp3-gl126-submission-v5`, as a
fast-forward of v10. v11 and v12 were never pushed on their own.

v10 was pushed to the merge request on 2026-12-08; its source branch
`wp3-gl126-submission-v5` holds `4a6b1b4da`.

v9 was pushed on 2026-11-08 by the owner, by hand, from the `sane-wp3-v9`
worktree to his fork's branch `wp3-gl126-submission-v5`
(`--force-with-lease`, `94628f3f2..18bea9b32`, a fast-forward since v9
descends from v8). The merge request picked the new head up by itself and
the fork pipeline passed (8/8). The v9 package was the same seven
commits; v10 to v13 keep them as their first seven.

v8 was pushed on 2026-10-16 by the owner, by hand, from the
`sane-wp3-v8` worktree to his fork's branch `wp3-gl126-submission-v5`
(`--force-with-lease`, `cf21d4327` → `94628f3f2`), which is the merge
request's source branch. This package is built and exported locally and
committed to `cgillinger/opticfilm135i-linux`. Nothing is pushed to the
SANE project's repository from the development clone, which tracks the
real upstream, and no automated session pushed anything to GitLab.
