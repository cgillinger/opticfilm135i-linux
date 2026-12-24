# WP-3 — the SANE submission package

**Status: SUBMITTED 2026-09-29 as merge request !1032; open, under
review, not merged.** The owner (Christian) submitted the series to the
SANE project himself:
<https://gitlab.com/sane-project/backends/-/merge_requests/1032>,
"genesys: support for the GL126 and the Plustek OpticFilm 135i", from
his own fork (`gitlab.com/cgillinger/backends`, branch
`wp3-gl126-submission-v5`) into `sane-project/backends` `master`. Its
description is §5 of this document followed by the known limitations
of §6. The merge request's pipeline is green. There has been no
maintainer response yet, and no mail has been sent to the sane-devel
list. Submitted is not accepted: whether and when anything is merged is
the maintainers' decision. The completion of B2 is recorded in
`docs/ROADMAP.md`.

**Revision v13 (prepared 2026-12-24) was pushed on 2026-12-24** (fast-forward of v10; the merge request now carries `0506bf624`). It is v12 with one
commit on top, "genesys: GL126, say that the backend has run on a second
unit": wording only, the `.desc` comment and one source comment in
`gl126.cpp`. No code changes, so the hardware runs remain those made with
v11 and v12 (Tests 127 and 128). v12's commits keep their ids, so v13 is a
fast-forward of v10; the owner pushed it with
`git -C ~/Dokument/Github/sane-wp3-v13 push fork
wp3-gl126-submission-v13:wp3-gl126-submission-v5`. The package in
`sane/wp3-package/` holds v13: thirteen commits on base
`59d255866046e5909208b3da3a6911dd2896a7ec`, tip
`0506bf62422d4b75aada2b87a7578597d5956a8c`, tree
`59e7f9da6ee9dd55ab9f289dd76d3fc0b1cb858d`. Proposed description text:
section 7b.

**Revision v12 (prepared 2026-12-24) was not pushed on its own**; v13
contains it. It is v11 with one
commit on top, "genesys: GL126, do not write the scan counter when
parking": v10 and earlier sent two control writes at the end of every scan
pass with fixed values copied from captures, and those writes are the
vendor's scan counter in the scanner's serial flash
(`docs/protocol-notes.md`, "The scan counter in the serial flash"). The
commit takes the two writes out of the park program of all six profiles.
v11's commits keep their ids. Run on hardware on 2026-12-24
(Test 128: load, plain 3600 dpi, 600 dpi, eject). Tip
`a31a4585be7c3fef5675a8db0c354be2a2c2fee7`, tree
`812964d74dab911a0d8f2f3ebcd4aba220f2737f`.

**Revision v11 (prepared offline 2026-12-23) was not pushed on its own**;
v12 contains it. It is v10
with one commit on top, "genesys: GL126, bring the two pixel rows
together at 7200 dpi": edges at 7200 dpi had a comb because the sensor's
two pixel rows, 4 lines apart, were delivered as read
(`docs/protocol-notes.md`, "Pixel-row stagger at 7200 dpi"). Run on
hardware on 2026-12-24 (Test 127: frame 1 at 7200 dpi, the visible lines,
even and odd columns in register; the infrared source at 7200 dpi not
run). Tip `06c90d3ac0d0a8b48c0b1a1d85fa51a918d0ef0c`, tree
`393d549f1d76de1090d6ffd812e9eb8100be4348`.

**Revision v10 (prepared offline 2026-12-06) was pushed to the merge
request on 2026-12-08** at the maintainer's request. It is v9
with three commits on top, so nothing is rebased and the base and the
seven v9 commits keep their ids: two patches from bearyjd (PR #84, author
kept: log what the magazine load saw when a program op fails; tell the
operator when to take the magazine out and push it back in, with a next
step in the load failure message and a `FILM MAGAZINE (GL126)` section in
the man page), and "genesys: GL126, the slide holder" (a `holder` option,
`strip` by default or `slide`, with the slide ledger and the slide travel
bound; issue #70). The slide path has run on two units at 600 dpi
(`docs/test-log.md`, Test 125 and the external report of 2026-11-15); the
two bearyjd patches have only been built and checked offline. Export and
its verification: `sane/wp3-package/README.md`.

**Revision v9 (prepared 2026-11-05) was pushed to the merge request on
2026-11-08** by the owner from the `sane-wp3-v9` worktree (`git push fork
wp3-gl126-submission-v9:wp3-gl126-submission-v5 --force-with-lease`,
`94628f3f2..18bea9b32`, a fast-forward: v9 descends from v8). The fork
pipeline on `18bea9b32` passed all eight jobs (3041799540), the merge
request shows no conflicts, its description was edited the same day (the
testing paragraph, a paragraph on v9, limitations 1 "Two units" and 9) and
a comment announcing v9 was posted. It is v8 with two
commits on top. The first is "genesys: GL126, wait for the scanner to stop
after each calibration acquisition", with a `Co-authored-by` line for
bearyjd, who designed the wait: the two status reads after each calibration
SCAN-clear become masked polls for bit 0 clear (300 ms each), a timeout
gets its own text, and a masked poll no longer takes an empty reply for a
match (`docs/cal-scanstop-gate.md`, "The SANE backend"). The second
changes comments only: the three files that started as copies of the gl124
files say so and carry the original copyright lines, and the banner of the
generated tables is corrected. The base and the
five v8 commits are unchanged, so nothing is rebased; the merge request
was open and without conflicts on 2026-11-05. Hardware: Test 118 on the
developer's unit, with the development clone's build of the same GL126
sources, and the v9 tree's own build on bearyjd's unit through the whole
test table (`docs/test-log.md`, external reports of 2026-11-07: 600 dpi,
plain 3600 and 3600 dpi infrared on the unit that needed the wait; every
reg 0x100 gate poll waited 9–26 ms, none timed out). Export and
its verification: `sane/wp3-package/README.md`. The
sections below describe the series as submitted (v8) unless they say
otherwise.

**Revision v8 (prepared offline 2026-10-15) was pushed to the merge request
on 2026-10-16** by the owner from the `sane-wp3-v8` worktree
(`git push fork wp3-gl126-submission-v8:wp3-gl126-submission-v5
--force-with-lease`, `cf21d4327` → `94628f3f2`, forced update). The fork
pipeline on `94628f3f2` passed, the merge request shows no conflicts, its
"Known limitations" list was edited the same day (lock and state-file items
replaced by one state-file item, nine items in all), and a reply was posted
in the maintainer's process-lock thread (not resolved by us). The
SANE maintainer asked why the backend takes a process lock shared with an
external (out-of-tree) driver. Decision (the owner's): drop the lock from
the submission entirely. v8 is v7 rebased onto upstream `59d255866` (none of
the new upstream commits touch `backend/genesys` or `backend/Makefile.am`)
with these changes: (1) `gl126_lock.{h,cpp}` becomes `gl126_mark.{h,cpp}`
and loses everything about the lock (acquire/release, holder line,
reference count); the magazine mark and all its file hardening are
unchanged; (2) the mark path is now `/tmp/sane-gl126-07b3-1436.magazine`,
override `SANE_GL126_MAGAZINE_MARK` (was `$OF135I_LOCK_FILE` + `.magazine`);
(3) the test-mode poll cap variable `OF135I_SANE_POLL_CAP_MS` is now
`SANE_GL126_TEST_POLL_CAP_MS` (behaviour unchanged, still read only when
the interface is a mock and testing mode is on); (4) `sane_open_impl`/
`sane_close_impl` no longer take or release anything (the lamp-off,
`clear_halt` and no-`reset` handling stays); (5) the `.desc` status is
`:basic`, not `:good`, and the comment says "Experimental: developed and
tested on a single unit." (the owner's decision, to match how the
maintainer described the submission). (2026-12-24: the owner changed the
comment to "Experimental: developed on a single unit; also run on one
other user's unit.", since the backend has now run on a second unit; in
v13.) Limitation 6 (process lock) was
removed and the state-file item rewritten on its own. **Not
hardware-run.** No hardware run is needed for the lock removal: no byte
sent to the scanner changes, and the lock itself never caused any USB
traffic. The Python driver keeps its own `ProcessLock`; since the backend
no longer takes it, on a host that runs both, do not run `of135i`
read-only commands while a SANE session is open. Ids, test results and
recreation routes: `sane/wp3-package/README.md`.

**Revision v7 (2026-10-13) was pushed by the author to the merge request the same evening.** Upstream moved to
`a8676a6f7` (34 commits past `7103e09b0`), which shows a conflict on the
merge request, and its revert of the "scan exposure time" feature removed
`Genesys_Settings::exposure_lperiod`, `SetupParams::exposure_lperiod` and
the `scan-exposure-time` option that the series used. v7 is v6 rebased
onto `a8676a6f7` (one conflict, `settings.h`, resolved by keeping our
`frame` field and not re-adding `exposure_lperiod`; two one-line edits
forced by the revert, in `gl126.cpp` and `genesys.cpp`) plus a fifth
commit with the cold-start fix (Test 98). Branch and worktree
`wp3-gl126-submission-v7` / `~/Dokument/Github/sane-wp3-v7`; five commits,
tip `cf21d4327b86ec768c1dbfda25451052c994ee47`, tree
`f2a530c170b91065c7b5f8b60b71e4aa73af4257`. Built with 0 warnings and 111
gl126 symbols; suites 7 / 6 / 42 (two test-side changes were needed, an rpath shim
for the `libsane.so.1` SONAME upstream's libtool patch gives the plugin and
a conditional check of the removed `scan-exposure-time` option; the same
tests pass against the development build); upstream `genesys_unit_tests`
pass; the CI replay gave `make-dist` exit 0, clang `BUILD_EXIT=0`, and the
same local `escl_test` stop as v6; both recreation routes give the same
tree. The v7 build has not been run on hardware. Details and ids:
`sane/wp3-package/README.md`. The development clone (`sane/`) is based on
the older upstream and still has the exposure field, so `sane/gl126.cpp`
and `sane/gl126-integration.patch` differ from v7 in those two lines by
design. The merge request holds v7 since 2026-10-13 (fork branch still
named `wp3-gl126-submission-v5`); the conflict is gone. The merge request's GitLab pipeline on v7 passed all eight jobs (2943836952) and the merge request is mergeable; still under review, not merged.

**Revision v6 (2026-10-02) was pushed by the author to the merge
request's source branch on 2026-10-02.** Upstream had merged a GL128
series (Plustek OpticFilm 8200i SE) that touches the same lines, so the
merge request as submitted (v5) no longer merged cleanly. v6 is v5
rebased onto upstream
`7103e09b0`: four commits, the `ImagePipelineNodeExtract` fix dropped
because upstream now carries an equivalent one (`2bf54be64`), the nine
GL126 source files byte-identical to v5's. The merge request now shows
the four v6 commits on base `7103e09b0` and no conflicts, and its
GitLab pipeline passed all seven jobs (`make-dist`, `make-distcheck`,
debian-11-mini, debian-12-full, fedora-39-clang, ubuntu-23.10,
alpine-3.18-musl). The branch in the fork keeps the name
`wp3-gl126-submission-v5` (GitLab cannot change a merge request's source
branch) but holds the v6 commits; the local branch and worktree are
named `wp3-gl126-submission-v6`. v6 has not been run on hardware, review
has not started and nothing is merged. §1 has the details.

> **Safety note, read before touching the branch.** The package lives on a
> branch inside a clone of *sane-backends*, whose `origin` is
> `https://gitlab.com/sane-project/backends.git` — the real upstream. The
> branch deliberately has **no upstream tracking set**, so a bare `git
> push` from it fails rather than reaching SANE. Do not set tracking, and
> do not push from that clone. The owner pushed the v5 branch to his own
> fork himself, from the v5 worktree, for the merge request; nothing was
> pushed to the SANE project's own repository, and no automated session
> pushed anything to GitLab.

## 1. Where it is

| | |
|---|---|
| v7 (pushed 2026-10-13) | branch `wp3-gl126-submission-v7`, worktree `~/Dokument/Github/sane-wp3-v7`, base `a8676a6f7d21adf5137936a3b406fbde70795220`, 5 commits, tip `cf21d4327b86ec768c1dbfda25451052c994ee47`, tree `f2a530c170b91065c7b5f8b60b71e4aa73af4257` |
| v13 (prepared and pushed 2026-12-24) | branch `wp3-gl126-submission-v13`, worktree `~/Dokument/Github/sane-wp3-v13`, base `59d255866046e5909208b3da3a6911dd2896a7ec` (unchanged), 13 commits (the twelve of v12 with their ids, plus the wording about the second unit), tip `0506bf62422d4b75aada2b87a7578597d5956a8c`, tree `59e7f9da6ee9dd55ab9f289dd76d3fc0b1cb858d` |
| v12 (prepared 2026-12-24, not pushed on its own) | branch `wp3-gl126-submission-v12`, worktree `~/Dokument/Github/sane-wp3-v12`, base `59d255866046e5909208b3da3a6911dd2896a7ec` (unchanged), 12 commits (the eleven of v11 with their ids, plus the park without the scan counter writes), tip `a31a4585be7c3fef5675a8db0c354be2a2c2fee7`, tree `812964d74dab911a0d8f2f3ebcd4aba220f2737f` |
| v11 (prepared 2026-12-23, not pushed on its own) | branch `wp3-gl126-submission-v11`, worktree `~/Dokument/Github/sane-wp3-v11`, base `59d255866046e5909208b3da3a6911dd2896a7ec` (unchanged), 11 commits (the ten of v10 with their ids, plus the 7200 dpi pixel rows), tip `06c90d3ac0d0a8b48c0b1a1d85fa51a918d0ef0c`, tree `393d549f1d76de1090d6ffd812e9eb8100be4348` |
| v10 (pushed 2026-12-08) | branch `wp3-gl126-submission-v10`, worktree `~/Dokument/Github/sane-wp3-v10`, base `59d255866046e5909208b3da3a6911dd2896a7ec` (unchanged), 10 commits (the seven of v9 with their ids, plus the two of bearyjd and the slide holder), tip `4a6b1b4da01af06e34d333d953f405c8492ef5da`, tree `2d7efbcf97f7cca62b83fad7c19be92e1e62efaa` |
| v9 (pushed 2026-11-08) | branch `wp3-gl126-submission-v9`, worktree `~/Dokument/Github/sane-wp3-v9`, base `59d255866046e5909208b3da3a6911dd2896a7ec` (unchanged), 7 commits (the five of v8 with their ids, plus `8f409b42c` and `18bea9b32`), tip `18bea9b3242d0f099155a6be761273dca55132bb`, tree `60c3bff8768a39b201a2dd0282e733a45273a7de` |
| v8 (pushed 2026-10-16) | branch `wp3-gl126-submission-v8`, worktree `~/Dokument/Github/sane-wp3-v8`, base `59d255866046e5909208b3da3a6911dd2896a7ec`, 5 commits (`ac80e0a82`, `787f03718`, `506f5898e`, `cfb390a6d`, `94628f3f2`), tip `94628f3f2f538b7bc215d90d65ef1f92ff5dae6a`, tree `ab97f45fcb35d812262216f815423f3716a0159a` |
| Branch | `wp3-gl126-submission-v6` (local name; pushed 2026-10-02 to the merge request, whose source branch in the fork is still named `wp3-gl126-submission-v5` but holds these v6 commits) |
| Worktree | `~/Dokument/Github/sane-wp3-v6` (a `git worktree` of the sane-backends clone) |
| Base | `7103e09b03aa8c7041c75e12f4d51fdf511be151`, "Merge branch 'genesys-gl128-opticfilm-8200i-se' into 'master'", fetched 2026-10-02 |
| Commits | 4 |
| Tip | `ec21b712f1c120c6cc6d041f98385dcdb1876dde` |
| Tip tree | `83568e8e8eaf8d77add24174b2b473e819198c0a` |

Sixth revision, 2026-10-02: v5 rebased onto current upstream, because
upstream merged a GL128 series (Plustek OpticFilm 8200i SE) that added
lines at the same places in `backend/Makefile.am`, `genesys/enums.h`,
`genesys/low.cpp` and `genesys/scanner_interface_usb.cpp`. Every conflict
was "both sides added a line at the same spot"; both lines were kept,
GL126 before GL128, in the style upstream used for GL128, and no GL126
code changed. The first v5 commit, the `ImagePipelineNodeExtract` fix, was
dropped: upstream now carries an equivalent fix (`2bf54be64`), the
rebase took upstream's version and the commit became empty, so the
series is four commits. The nine GL126 source files are byte-identical
to v5's; the patches of the other commits are identical apart from
context lines. Commit 1's message and the later ones are unchanged
(none of them refers to the dropped commit). Verified offline on the v6
build: 0 compiler warnings, 111 gl126 symbols, the three backend suites
7 / 6 / 42 passed, upstream's `genesys_unit_tests` pass, the CI replay of
§3, and both recreation routes (bundle, `git am` of the four patches)
give tip tree `83568e8e…`. **Not run on hardware:** the hardware tests
and the `tstbackend` run were made on earlier builds of the same GL126
sources. Upstream's shared-code changes in between are conditional on
GL128, except that `ImagePipelineNodeExtract`'s sibling
`ImagePipelineNodeMergeColorToGray` now takes a colour filter, which is
`NONE` for GL126's host-side gray (the luminance weights are unchanged).
Commits: `7c2f94b9…` (GL126 ASIC), `38b59041…` (model), `89352b4a…`
(options), `ec21b712…` (documentation).

Fifth revision, 2026-09-29 (base `f8b5e16`, five commits, the revision
submitted as merge request !1032): 42 lines of dead code removed from
`gl126.cpp`, all in commit 2; the difference between v4 and v5 is that
one file, deletions only, and the commit messages are unchanged. Removed:
`write_phase()`, a helper nothing called, marked `[[maybe_unused]]`
(a C++17 attribute, while the backend builds as C++11), and two constants
nothing read, `kFrameLinesPlain3600` and `kColourShiftLinesPlain3600`.
The reason is the SANE project's own CI pipeline, run on the v4 branch in
the owner's fork before anything was submitted; see §3. The compiled
code is unchanged: the disassembly of `gl126.o` from the v4 and v5
builds is identical, and the exported symbols are the same 111. Tip
commit `c026a333a6ff8b85a789e919f07047ac7140f3f9`, tip tree
`b166a3da…` (v4: tip `f46b829…`, tip tree `16671d82…`).

Fourth revision, 2026-09-28 evening: the comment cleanup. Every source
comment and log message that cited the project's private documents,
test-log numbers, work packages, review rounds, reviewers or dates was
rewritten to state the fact without the citation, so the series reads
as ordinary upstream code; one pointer to the public protocol
documentation was added to `gl126.h`'s header and the generated tables'
header. Compiled code identical to v3 (comment-stripped comparison of
all 21 files, generator `--check`, full offline suite). Same base and
commit messages as v3.

Third revision, 2026-09-28: refreshed from the repository's current
`sane/` (everything since the 2026-09-15 export — the strict cold-start
completions, the post-eject precondition fix of Test 90, the digiKam
dialog cleanup, English-only strings, the settable status line, and
WP-5's one-button loading, hardware-verified in Test 92 the same day)
and rebased onto current upstream (from `7fb102b`). Between the two
bases upstream made 14 commits, **one** of them in the files this
series changes: `f561b04`, "genesys: count NUL byte in max_string_size
for `std::vector`", a one-line change in `genesys.cpp` to a helper this
series does not call (the `magazine` option's size is a fixed GL126
constant, not `max_string_size`). The integration patch applied clean on
top of it and nothing in this series interacts with it. Should upstream
move again before a submission, only the then-relevant difference needs
assessing; the package is not invalidated wholesale (§7).

Previous revisions: v5 (2026-09-29, base `f8b5e16`, tip `c026a333…`, tip
tree `b166a3da…`), v4 (2026-09-28, same base, tip tree `16671d82…`),
v3 (2026-09-28, same base, tip tree `d891db5d…`),
v2 (2026-09-15, base `7fb102b`, tip tree `65a7b8bd…`), v1 (2026-09-13,
base `1d47d7c`, four commits). All branches still exist in the
sane-backends clone; the exported package is v6.

The worktree is separate from `~/Dokument/Github/sane-backends`, which
keeps the development arrangement (symlinks into this repo's `sane/`)
untouched. The package contains **no symlinks**: `git ls-files -s` reports
zero mode-120000 entries, and the nine GL126 files are real files
committed to the branch. That was the point of building it this way —
a reviewer clones, builds, and needs nothing from this repository.

**Exported to `sane/wp3-package/`** (v6 on 2026-10-02; earlier revisions on 2026-09-15, 2026-09-28 and 2026-09-29) — a bundle and the four
patches, with the base and every commit and tree id, recreation and build
instructions, and the verification (standalone build, symbols, backend
suites, both recreation routes). That is the reviewable form; the worktree
is the working copy. The four commit and tree ids are in
`sane/wp3-package/README.md`.

To recreate it from scratch by hand instead:

```
cd ~/Dokument/Github/sane-backends
git worktree add -b wp3-gl126-submission-v6 ~/Dokument/Github/sane-wp3-v6 7103e09b0
cd ~/Dokument/Github/sane-wp3-v6
cp -L ~/Dokument/Github/opticfilm135i-linux/sane/gl126*.{h,cpp} backend/genesys/
git apply ~/Dokument/Github/opticfilm135i-linux/sane/gl126-integration.patch
# the man page, AUTHORS and .desc-status hunks of commit 5 are not in the
# integration patch (the development clone carries no doc changes):
git apply --include=AUTHORS --include=doc/sane-genesys.man \
    ~/Dokument/Github/opticfilm135i-linux/sane/wp3-package/0004-*.patch
# (v6 itself is the rebase of v5 onto 7103e09b0 and is not rebuilt this way;
# the bundle and the patches in the package are the exact series)
# then commit in the four groups described below;
# the .desc status flip is applied from the same 0004 patch before commit 4
```

## 2. The commit series

*(v5 had a first commit, `genesys: fix ImagePipelineNodeExtract
bytes-per-pixel for multi-channel rows`: `get_next_row_data()` used the
per-channel depth as the pixel stride, copying a third of each
multi-channel row. Upstream now carries an equivalent fix, `2bf54be64`,
so v6 does not repeat it. The GL126 infrared crop was the first user of
that code path.)*

1. **`genesys: add support for the GL126 ASIC`** — the command set and
   everything it needs: the nine `gl126_*` files (including
   `gl126_mark.{h,cpp}`), the `AsicType` entry and its string mapping,
   two `ScanSession` fields for the dual-light profiles, the pipeline
   hook in `low.cpp`, the GL126 branch in the USB interface's bulk read,
   the test-interface addition and `Makefile.am`.
2. **`genesys: add the Plustek OpticFilm 135i (07b3:1436)`** — the model
   and sensor entries, the USB id in `genesys.conf.in`, the `.desc`
   entry.
3. **`genesys: frame selection and magazine handling for the OpticFilm
   135i`** — the five options (`frame`, `load-film`, `eject-film`,
   `check-status`, `magazine`) in `genesys.{h,cpp}`, the options the
   GL126 hooks do not implement made inactive for it, and the GL126-only
   handling in `sane_close` (lamp off, `clear_halt`, no `reset`); all
   inactive on every other ASIC. (v1 to v7 also took a process lock in
   `sane_open`/`sane_close`; v8 does not, see the v8 note.)
4. **`genesys: document the GL126 and the OpticFilm 135i`** — the man
   page's chip list, an `AUTHORS` entry, and the `.desc` status moving
   from `:untested` to `:basic`, with a comment marking the support as
   experimental (v1 to v7 said `:good`).

## 3. What was verified, and how

**Build.** Configured and built from the branch alone (v6, 2026-10-02, on `7103e09b0`;
v5, 2026-09-29, gave the same result on `f8b5e16`,
`./autogen.sh && ./configure --sysconfdir=/etc`, then `lib`, `sanei` and
`backend/libsane-genesys.la`). Exit 0, **zero compiler errors or
warnings** (GCC). This is the check that matters most: it proves the package
stands without this repository.

**Exported symbols.** `nm -D` on the resulting library: **111 mentioning
gl126 — identical to the development build and to v5**,
and both the plain `sane_*` and the prefixed `sane_genesys_*` entry
points present as genesys expects.

**The upstream CI pipeline.** The SANE project's own CI pipeline was
run on the v4 branch in the owner's fork before anything was submitted.
Six jobs ran: `make-dist` (which includes the style check) and four
compile jobs (debian-11-mini, debian-12-full, ubuntu-23.10,
alpine-3.18-musl) passed; `fedora-39-clang` (clang 17.0.1, `-Werror`)
failed with one error, `gl126.cpp:135: use of the 'maybe_unused'
attribute is a C++17 extension [-Werror,-Wc++17-attribute-extensions]`,
and `make-distcheck` was skipped because a compile job had failed. GCC
accepts the attribute silently, which is why every earlier build was
clean. Replaying the `make-dist` and `fedora-39-clang` jobs locally in
the project's own CI container images
(`registry.gitlab.com/sane-project/ci-envs`, tags `debian-bullseye-mini`
and `fedora-39-clang`) then showed two more clang-only errors that the
first had hidden: the two unused constants (`-Wunused-const-variable`).
All three were removed in v5. The local replay of `fedora-39-clang` then
builds with 0 errors and 0 warnings and `make check` passes every test,
including `genesys_unit_tests`; the pipeline on the v5 branch in the
fork passed all seven jobs (`make-dist`, the five compile jobs and
`make-distcheck`).

**CI replay on v6 (2026-10-02, local, offline).** `.gitlab-ci.yml` is
unchanged between `f8b5e16` and `7103e09b0`. Replaying `make-dist` and
`fedora-39-clang` in the project's images against v6: `make-dist` exit 0;
`fedora-39-clang` builds with 0 errors and 0 warnings (clang 17.0.1,
`-Werror`) and `genesys_unit_tests` PASS, but `make check` then stops at
`testsuite/backend/escl_test` with `escl.h: "The escl backend requires
libcurl, libavahi and libxml2"`. The identical stop and error occur on
unmodified upstream `7103e09b0` replayed through the same dist-tarball
path, so it is not caused by this series; the same unmodified upstream
tree built and checked directly (not through the tarball) passes. The
other compile jobs and `make-distcheck` were not replayed locally. The
real GitLab pipeline on v6 passed all seven jobs, so this `escl_test` stop
did not occur there; the paragraph above remains the record of the local
run.

**Offline tests against the package build.** The three suites that need a
built backend were re-run against v6 (2026-10-02; v5 gave the same counts on 2026-09-29) with `SANE_BACKENDS_DIR` pointed at the
worktree rather than the development tree:

| suite | result |
|---|---|
| `test_sane_open_params` | 7 passed |
| `test_sane_calibration_cache` | 6 passed |
| `test_sane_magazine` | 42 passed |

Upstream's own `genesys_unit_tests` (`make -C testsuite/backend/genesys check`)
also pass on the v6 build.

The full offline suite passes in this repository against the development
build: `tools/release_check.py` FULL VERIFICATION, 389 tests, 0 skipped,
at the commit that records this revision. `tools/gen_sane_tables.py
--check` reports the tables up to date, and both recreation routes
(bundle and `git am` of the four patches) give tip tree `83568e8e…` (v6) in
clean repositories.

**Checklist items from `doc/backend-writing.txt`.** That checklist is
written for a *new backend*; this is a new ASIC and model inside the
existing genesys backend, so `dll.conf`, a new man page file and a new
`.desc` file do not apply — genesys already has all three. What did
apply, and was done: the SANE licence in every source file (two generated
files were missing it — fixed in the generator so it stays fixed), the
`AUTHORS` entry, the source files in `Makefile.am`, the `.conf` USB id,
the man page chip list, and the `.desc` status and comment.
`po/POTFILES` needed no change: the new translatable strings are in
`genesys.cpp`, already listed, and the GL126 files use no `SANE_I18N`.
`indent -gnu` was not run — genesys is C++ and does not follow it; the
new code follows the surrounding style.

**`tstbackend -l 1` — run 2026-09-28 against the v3 build (Test 93) and
again against the v4 build (Test 94) (not repeated for v5 or v6, and v6 has not been run on hardware): `warnings: 0  error: 0  checks: 22965`, exit 0, both times. It was not repeated for v5.** v5 removes only
code nothing called or read, and the disassembly of `gl126.o` is
identical between the v4 and v5 builds, so the evidence is for v4 and
v5 shares its machine code. The tool was built
from the package tree's own `frontend/tstbackend.c` and linked directly
against its `libsane-genesys.la`; level 1 covers init/exit, ten
open/close cycles and the option-consistency walk (recursion depth 1;
the default depth 5 is combinatorial and was stopped by a timeout with
the same clean partial report). The backend's log shows 21 control
transfers in the whole run, every one a read of reg 0x01, and zero
writes. Its two info classes are the genesys-wide named groups and the
vendor-string documentation note.

**Not run, deliberately: `scanimage -T` and `tstbackend -l 2` and up.**
Neither is an offline test. Both start a scan and cancel it mid-pass,
and neither can be isolated to a mock. The nearest isolated equivalent already exists
and passes: `tests/gl126_calibration_cache_probe.cpp` and
`tests/gl126_magazine_probe.cpp` drive the real public flow
(`sane_open` → `sane_control_option` → `sane_start`) through genesys's own
testing mode, which cannot reach USB. Running the two real tools remains
a gap; see §7.

## 4. Hardware evidence, and its limits

The tests in this table are all from **one scanner**, the only one this
project has. The backend has also run on one other user's unit (v9 and
the slide path, sections 1 and 6; the README says which units have run the
driver). Cross-unit behaviour beyond that is unverified and is declared as
a limitation rather than assumed.

| test | what it establishes |
|---|---|
| 74 | The installed backend scans a frame through `scanimage` and inside digiKam; a real install defect found and fixed (`--sysconfdir`) |
| 75 | Full load → scan → eject from `scanimage` alone, no external command |
| 76 | The same from digiKam, plus a second frame on the same load |
| 77 | Power-cycled with a latched magazine, freed and loaded by the backend |
| 78 | The cold start's opening wait shortened; 18 of 19 polls byte-identical to the reference run |
| 79 | The settle check shortened; total cold start 40.1 s → 22.9 s |

Earlier work covering the profiles, geometry and image path is in
`docs/test-log.md` (Tests 62–73) and `docs/ROADMAP.md`.

## 5. Draft contribution description

*This text, with §6, is the description of merge request !1032 as
submitted on 2026-09-29. Written to stand on its own as a merge request
description: no dates, no internal document names, no test numbers.
Rewritten 2026-09-28 to that standard. The testing paragraph, the last one,
was revised here on 2026-12-24 (second unit); the replacement is offered in
section 7b.*

> **genesys: support for the GL126 and the Plustek OpticFilm 135i**
>
> This series adds the Genesys GL126 to the genesys backend, and with it
> the Plustek OpticFilm 135i (07b3:1436), a 35 mm film scanner.
>
> The GL126 is close enough to the GL124 for the framework to fit, but
> its scan flow is the vendor's rather than GL124's, so it is implemented
> as its own command set rather than a GL124 model variant. The register
> sequences are generated from USB captures of the vendor driver and
> verified byte-exact against them. The generator is not part of this
> series; the tables it emits are, with the provenance recorded in their
> header. The protocol notes and the reverse-engineering record are
> public: https://github.com/cgillinger/opticfilm135i-linux
>
> The scanner works differently enough from a flatbed to be worth
> describing. It scans one frame of a loaded film strip per pass,
> addressed by number through a `frame` option rather than by a scan
> area, because the geometry is fixed by the holder and positioning is a
> single absolute feed from the load reference. The film magazine is
> handled through three further options. The vendor's own insert flow
> requires the operator to remove the magazine and re-seat it to a
> mechanical stop in the middle of the sequence, and SANE offers no way
> to ask for that during `sane_start`, so `load-film` does the whole
> thing in one call: it releases the magazine, polls the loader sensor
> read-only (up to 120 s) until it has seen the magazine taken out and
> pushed back in, and then loads it. A scan never loads the magazine
> itself; with nothing loaded, `sane_start` refuses after one register
> read. `eject-film` ejects, and `check-status` re-reads the hardware.
> A `magazine` option tells the operator the next step. It accepts a SET
> so that a frontend which greys out strictly read-only options still
> renders it legibly, but its value is fixed by the state machine, not
> by the caller. All five options are inactive on every other ASIC, and
> the genesys options the GL126 does not implement are inactive for it.
>
> The motor waits fall into two kinds, and which kind each one is, is
> marked at the site in the generated tables.
>
> The waits that gate a film-bearing move or a scan fail closed: the feed
> and traverse completions of the load and of the release jog, the
> per-frame positioning move, and the park. A timeout on any of these,
> like an unacknowledged write or a short transfer, ends the sequence
> with nothing further written and no recovery attempted, because this
> hardware has a documented history of stalling when driven from an
> undefined state. The nine motor completions inside the vendor's
> power-on sequence fail closed as well. Each is the only wait between
> one motor start and the next, and a timeout that continued would start
> the following move, up to eight of them before the closing check, on
> an engine not known to have finished. Every logged cold start, with
> the magazine latched or loose, has completed each of the nine moves in
> 1.0 to 1.9 s, so this rule changes no observed run, only the
> never-observed one.
>
> The remaining waits inside the power-on sequence (its opening ready
> poll, the per-round ready polls and the settle reads) and the eject
> completion are best-effort: a timeout is recorded and the sequence
> continues. This is not a relaxation of the rule above but a
> consequence of it. The opening ready poll times out on every cold
> start, because at power-on the engine is not yet in the class it waits
> for; a latched magazine adds nothing to that, and the sequence must
> still complete, since freeing a latched magazine after a power cycle
> is a required, supported operation. The eject completion is checked
> against the eject-done state rather than full idle, which a successful
> eject never re-enters. What makes these safe is that none of them
> separates one motor start from the next, and that the gates are
> downstream and hard: after the power-on sequence the backend reads
> reg 0x01 and fails the session unless it is the idle-homed 0x22;
> before the load it re-reads reg 0x01, the loader sensor and the
> base-table registers and refuses unless the unit is idle-homed with
> the magazine present; and every session opens with the same
> start-state check. So a best-effort timeout never reaches a
> film-bearing move. It leaves the transport in a state the next check
> evaluates, and the recovery is a power cycle, never an automatic
> retry.
>
> Testing: developed and tested on one unit, over an extended bring-up;
> later revisions have also run their load, scan and eject cycle on a
> second user's unit (see Known limitations, 1). Every resolution the
> vendor's captures cover (600, 1200, 2400, 3600, 7200 dpi) plus the
> infrared pass has been scanned through the backend from `scanimage`.
> The backend-driven magazine flow, a full load, scan and eject cycle
> with no external command, has been run from `scanimage` and from
> digiKam, including a power-cycled unit with a latched magazine, the
> 120 s timeout and both refusals. `tstbackend -l 1` passes against this
> series (22 965 checks, 0 warnings, 0 errors, no writes to the device);
> `tstbackend -l 2` and `scanimage -T` were not run, because they cancel
> a scan mid-pass, which on this unit needs a power cycle. Interrupting a
> scan mid-pass leaves the transport unparked and needs a power cycle; no
> automatic recovery exists, by design. Known limitations are listed
> below; the most important is that cross-unit verification is limited to
> that one further unit.

## 6. Known limitations, to accompany any submission

1. **Two units.** Everything was developed and verified on a single
   scanner; revision v9 has also run its load, scan and eject cycle on a
   second unit (600 dpi, plain 3600 dpi and 3600 dpi infrared).
   Calibration offsets came out identical and gains within two codes on
   the two, and on a third unit with the companion driver. Any wider
   unit-to-unit variation is unverified. (Synced 2026-12-06 with the
   merge request description as edited on 2026-11-08.)
2. **The backend delivers the whole overscan window.** The driver this
   grew from crops to the aperture on the host; that is not ported, so
   the image carries margins beyond the frame.
3. **No batch scanning.** One frame per `sane_start`. The vendor's
   software scans a whole strip in one operation; ours does not, and the
   protocol work for it is described in the roadmap but not done.
4. **GL126 always calibrates.** The calibration cache is deliberately not
   reused (a restored cache made `begin_scan` refuse), so every scan
   pays roughly four seconds of calibration.
5. **The interrupt endpoint is not drained.** The genesys USB abstraction
   has no interrupt transfer. Nothing in the SANE flow reads that
   endpoint, so nothing here is harmed. Whether a backend-driven load
   leaves it in an overflow state for other software was predicted but
   not observed: the one direct check afterwards on hardware read the
   endpoint normally.
6. **State on disk.** The magazine state (released, loaded, ejected or
   failed) is recorded in a small file, `/tmp/sane-gl126-07b3-1436.magazine`
   (overridable with `SANE_GL126_MAGAZINE_MARK`, a test facility), so
   `scanimage`, which reaches the backend in a fresh process each
   invocation, knows whether a scan may start and whether the next
   `load-film` needs a release. It is a hint only: the hardware is
   re-read before any motor move, so a stale or missing file can never
   authorise anything. The file is written atomically and opened with
   `O_NOFOLLOW`/`O_NONBLOCK` and a regular-file, single-link check, because
   its path is predictable and in a shared directory. The backend takes
   no lock of any kind.
7. **2400 dpi is anisotropic** (3600 across, 2400 along) and is resampled
   on the host so delivered pixels are square.
8. **Colour rendering is not addressed.** The backend delivers linear raw
   data; rendering a negative is the frontend's job. The companion
   driver's preview shows a cast on some strips that also appears in the
   vendor's own rendering and has not been traced to any code
   (the analysis is in the companion repository). Nothing in this series depends
   on it.
9. **Two holders: the film strip holder and the mounted-slide holder.**
   The `holder` option (`strip`, the default, or `slide`) selects which
   one is in the magazine; with `slide`, `frame` counts its four openings.
   The strip holder (frames 1 to 6) is the original path. The slide path
   has run on hardware on two units, at 600 dpi only: load, opening 1,
   opening 4 and eject, with FEEDL 6236 and 59471 as tabled and no poll
   timeouts (`docs/test-log.md`, Test 125 and the external report of
   2026-11-15); those runs used the same GL126 sources built in a
   development tree on an older upstream base, not the series' own
   build. Not run on hardware: openings 2 and 3, the other dual-light
   profiles (1200, 2400, 7200 dpi, 3600 dpi with infrared), and the
   refusals through `scanimage`. The slide holder needs a dual-light
   profile; plain 3600 dpi is refused before anything is written. The
   backend delivers the whole overscan window of the opening and does
   not crop (limitation 2). Plustek's optional panoramic holder is not
   supported: the backend has no long-scan mode and that holder has not
   been scanned through it.

## 7a. Merge request description edits for v10 (ready to paste, owner posts)

Prepared 2026-12-06 against the description as it reads on GitLab that
day. Two edits; everything else stays.

**Add after the v9 paragraph:**

> Revision v10 adds three commits on top of v9; the base and the seven v9
> commits are unchanged. The first two are from the owner of the second
> unit: more debug logging when a magazine load fails (what the edge
> wait, the post-settle check and the load program read), and load
> guidance text (when to take the magazine out and push it back in, a
> next step in the load failure message, and a `FILM MAGAZINE (GL126)`
> section in `sane-genesys.5`). Both change log and message text only; no
> transfer, wait or timing differs. The third adds the mounted-slide
> holder: a `holder` option (`strip`, the default, or `slide`); with
> `slide`, `frame` counts the holder's four openings. Positioning uses the
> same program as the strip holder, with its own FEEDL targets and a
> travel bound, and plain 3600 dpi is refused for slides because its
> window clips a mounted slide. The slide path has run on both units at
> 600 dpi (load, openings 1 and 4, eject), with no timeouts.

**Replace limitation 9 with:**

> 9. **Two holders.** The backend supports the 35 mm film-strip holder
> (frames 1 to 6) and the four-slide holder that ships with the scanner
> (`holder=slide`, openings 1 to 4, dual-light profiles only). The slide
> path has run on two units at 600 dpi, openings 1 and 4; openings 2 and
> 3 and the other resolutions have not been run on hardware. For a slide
> the backend delivers the whole overscan window of the opening and does
> not crop (see limitation 2). Plustek's optional panoramic holder is not
> supported: the backend has no long-scan mode, and that holder has not
> been tried.

## 7b. Merge request description edits for v13 (ready to paste, owner posts)

**Note, 2026-12-24:** the owner updated the merge request description with
the v13 paragraph. The testing paragraph posted is not the replacement
drafted below: it keeps the description's existing first sentence ("the
backend was brought up on one unit over an extended period; since revision v9
it has also run on a second unit") with two changes: ", and there is one
unit" is removed, and the last sentence now ends "…the most important is
that cross-unit verification is limited to that one further unit." The GitLab
pipeline for v13 passed.

Prepared 2026-12-24, to go with the push of v13, which carries the three
commits made since v10. One addition and one replaced paragraph;
everything else stays. The description on GitLab was last edited by the
owner after §5 was written, so compare the testing paragraph there before
replacing it.

**Add after the v10 paragraph (section 7a):**

> Revision v13 adds three commits on top of v10; the base and the ten v10
> commits are unchanged. The first: at 7200 dpi the sensor delivers two rows of
> 3600 dpi pixels in each line, 4 lines apart along the film, and the
> backend delivered them as read, so edges across the film had a fine
> comb. The commit gives the GL126 7200 dpi sensor entries `stagger_y`
> {0, 4} and lets the core's existing pixel-shift step correct it. The
> frontend receives 4 lines fewer at 7200 dpi (10660 instead of 10664);
> the lines read from the scanner and the registers written are unchanged,
> and so are the other resolutions. Run on the developer's unit: frame 1
> at 7200 dpi Color through `scanimage`, 10512 x 10660 px, 1 351 254 528
> raw bytes, no poll timeouts, even and odd columns in register in R, G
> and B. Not run with it: the infrared source at 7200 dpi, frames 2 to 6,
> and the slide holder at 7200 dpi.
>
> The second commit fixes a fault: v10 and earlier wrote fixed counter
> values to the scanner at every park. The park program ended each scan
> pass with two control writes (value 0x008b) copied from captures of the
> vendor's software. They are the vendor's scan counter, kept in the
> scanner's serial flash. The two writes are removed from all six
> profiles; every other write, read and wait in the park is unchanged. Run
> on the developer's unit: load, plain 3600 dpi, 600 dpi and eject through
> `scanimage`, every park completed, no poll timeouts. Not run with it:
> the other resolutions and the infrared source. What the writes are was
> pointed out by the optiscan135 project
> (github.com/sasha-nordiclab/optiscan135) and checked against captures of
> the vendor's software.
>
> The third commit changes wording only: the `.desc` comment now reads
> "Experimental: developed on a single unit; also run on one other user's
> unit.", and a comment in `gl126.cpp` no longer says that only one unit
> exists. No code changes.

**Replace the testing paragraph (the one starting "Testing:") with:**

> Testing: developed and tested on one unit, over an extended bring-up;
> later revisions have also run their load, scan and eject cycle on a
> second user's unit (see Known limitations, 1). Every resolution the
> vendor's captures cover (600, 1200, 2400, 3600, 7200 dpi) plus the
> infrared pass has been scanned through the backend from `scanimage`.
> The backend-driven magazine flow, a full load, scan and eject cycle
> with no external command, has been run from `scanimage` and from
> digiKam, including a power-cycled unit with a latched magazine, the
> 120 s timeout and both refusals. `tstbackend -l 1` passes against this
> series (22 965 checks, 0 warnings, 0 errors, no writes to the device);
> `tstbackend -l 2` and `scanimage -T` were not run, because they cancel
> a scan mid-pass, which on this unit needs a power cycle. Interrupting a
> scan mid-pass leaves the transport unparked and needs a power cycle; no
> automatic recovery exists, by design. Known limitations are listed
> below; the most important is that cross-unit verification is limited to
> that one further unit.

## 8. Changes to shared genesys code, hunk by hunk

Classified 2026-09-15 for the reviewer's question "what does this series
do to scanners that are not a GL126?". Everything outside the nine
`gl126_*` files is listed; "gated" means the new behaviour is behind
`asic_type == AsicType::GL126` and other ASICs execute exactly the code
they did before.

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `enums.{h,cpp}` | `AsicType::GL126`, `ModelId::PLUSTEK_OPTICFILM_135I`, `SensorId::CCD_PLUSTEK_OPTICFILM_135I`, their name strings | additive | none |
| `low.cpp` | `create_cmd_set` and `scanner_read_status` dispatch for GL126; the dual-light pipeline nodes pushed only for GL126 | gated | none |
| `scanner_interface_usb.cpp` | GL126 added to the GL124-style 16-bit register read/write and `write_fe_register` branches; `bulk_read_data` takes the GL126 path first | gated | none |
| `settings.h` | `Genesys_Settings::frame` (default 1), `ScanSession::gl126_keep_parity` (default 2 = keep every line) | additive fields with defaults | none — no shared code reads them |
| `genesys.h` | four new `Genesys_Option` values, `Genesys_Scanner::frame` | additive | option **indices** after `OPT_EXPIRATION_TIME` shift by four for every model; SANE frontends address options by name, and the four are `SANE_CAP_INACTIVE` on every other ASIC |
| `genesys.cpp`, option setup / get / set | the `frame`, `magazine`, `load-film`, `eject-film` options | gated (inactive elsewhere) | none |
| `genesys.cpp`, `sane_open_impl` / `sane_close_impl` | lamp-off, `clear_halt` and `reset` skipped at close (v1 to v7 also carried a process lock here; removed in v8) | gated | none — gated on GL126 |
| `genesys.cpp`, `genesys_flatbed_calibration` | `init_shading_data` and `move_to_ta` skipped | gated | none |
| `genesys.cpp`, `genesys_start_scan` | home / TA moves, calibration-cache restore, `write_registers`, the post-`begin_scan` waits skipped; `load_document` also called for GL126 | gated | one line is not: `dev->parking = false` after the `if (dev->parking)` block now runs for every ASIC. Upstream's `sanei_genesys_wait_for_home` already clears `parking` on entry, so this is a redundant assignment, not a behaviour change |
| `genesys.cpp`, `calculate_scan_settings` | `settings.frame = s->frame` | additive | none — the field is unused outside GL126 |
| `image_pipeline.cpp`, `ImagePipelineNodeExtract::get_next_row_data` | bytes per pixel computed from the row format instead of `depth / 8` | **shared bug fix, its own commit (commit 1)** | any user of `ImagePipelineNodeExtract` on a multi-channel format copied one third of each row and zero-padded the rest. No in-tree model reaches that node with a multi-channel format (GL126's IR crop was the first), so no existing model's output changes. It is the first commit of the series, standalone and separately reviewable |
| `test_scanner_interface.cpp` | seeds regs 0x01 and 0x101 for GL126 in testing mode | gated | none |
| `tables_model.cpp`, `tables_sensor.cpp` | the model and sensor entries | additive | none. **Found in this review:** the model comment still called the entry a "stage 1 skeleton, untested" with placeholder ids "replaced during bring-up", and `ModelFlag::UNTESTED` was still set although the `.desc` says `:good`. Corrected in the integration patch 2026-09-15: the adc/gpio/motor ids stay the 7200's because the model must register valid ids and no GL126 hook consults those tables; the flag is gone. The `settings.h` comment said frames 1–4; it is 1–6 |
| `Makefile.am`, `genesys.conf.in`, `.desc`, man page, `AUTHORS` | build list, USB id, model entry, chip list, author | additive | none |

**Addendum, 2026-09-27 (offline — digiKam dialog usability review,
`docs/ROADMAP.md`).** Six more hunks in the shared files (two added in a
follow-up review round the same day); folded into the exported package
in `sane/wp3-package/` with the 2026-09-28 re-export (v3).

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `genesys.h` | `OPT_FILM_GROUP` inserted between the enhancement and extras groups; the four film options (from the row above) moved under it and reordered to `magazine`, `load-film`, `eject-film`, `frame` | additive + reorder | option **indices** shift again for every model past `OPT_CONTRAST` — the same class of change as the original four-option addition above; still addressed by name, still `SANE_CAP_INACTIVE` on every other ASIC |
| `genesys.cpp`, `init_options` (the film options' text) | `magazine`'s title changed from "Magazine" to "Film magazine" and its desc shortened ("believed to be" dropped); `Load film`'s desc shortened and reworded (drops the "freshly powered-on" phrasing in favour of "cold scanner", states the ~25 s figure plainly); `Eject film`'s desc rewritten to describe the next-strip flow instead of just naming the action; `Frame`'s desc gained a trailing period. Titles/values a translator sees, not behaviour | additive (text only) | none — gated the same as the options themselves |
| `genesys.cpp`, `init_options` | eleven existing options (`scan-exposure-time`, `brightness`, `contrast`, `lamp-off-time`, `lamp-off-scan`, `color-filter`, `calibration-file`, `expiration-time`, `clear-calibration`, `force-calibration`, `ignore-internal-offsets`) get `SANE_CAP_INACTIVE` added when `asic_type == AsicType::GL126`. Ten of the eleven were already inert on GL126 (no consumer reads them for this chip) and are only hidden. `color-filter` is different: its GL126-specific branch changes the **default value**, not just visibility — from the generic branch's `"Green"` (a single-channel capture `calculate_scan_session` refuses before any device I/O, Test 62) to `"None"` (host-side gray, a capture this backend performs) — so a Gray-mode scan on GL126 that previously failed at `sane_start` now succeeds. This is a behaviour change for GL126, not merely hiding a dead control | gated | none for every other ASIC — the pre-existing branches are unchanged; the behaviour change is GL126-only |
| `genesys.cpp`, `init_options`, `OPT_MODE` | `s->mode` set to `SANE_VALUE_SCAN_MODE_COLOR` for GL126, after the generic `SANE_VALUE_SCAN_MODE_GRAY` default line | gated | none — the generic default line is unchanged; GL126 overrides it immediately after with its own default |
| `genesys.cpp`, `set_option_value`, `OPT_MODE` (Gray branch) | the pre-existing `ENABLE(OPT_COLOR_FILTER)` on switching to Gray is now also gated off for GL126 (found in a follow-up review the same day: without this, picking Gray from a live dialog reopened the hidden option with its stock default, undoing the `init_options` default above and putting an option in front of the operator that `sane_start` would then refuse) | gated | none — the existing condition (`GL646 && is_cis`) is unchanged for every other ASIC; only the added `&& asic_type != GL126` term is new |
| `genesys.cpp`, `set_option_value`, `OPT_BIT_DEPTH` | the pre-existing `ENABLE(OPT_CONTRAST)`/`ENABLE(OPT_BRIGHTNESS)` at depth ≤ 8 is likewise gated off for GL126. Latent today — this model's `bpp_gray_values`/`bpp_color_values` are both `{16}`, so the ≤ 8 branch is never reached — gated anyway so the same contradiction cannot appear if that ever changes | gated (currently unreachable for GL126) | none |

**Addendum, 2026-09-27 evening (Test 91 — the first live digiKam session,
and two libksane display bugs found by reading `LabeledCombo`'s source;
`docs/sane-install.md` §6 "Two libksane display bugs").** One more hunk,
folded into `sane/wp3-package/` with the 2026-09-28 re-export (v3). Earlier the same evening a
Swedish `po/sv.po` catalog for this port's strings was added and briefly
installed; the live session it enabled found the bugs above, and the
owner decided afterwards that the backend should carry no translations at
all, so that catalog and its `po/sv.po` / `po/POTFILES.in` entries were
removed the same evening. There is no translation row here for that
reason — there is no translation. The seven magazine status strings
(`sane/gl126.cpp`, one of this port's own files, not shared code) are
correspondingly no longer wrapped in `SANE_I18N`; that change needs no row
here either, for the same reason the strings never did — it is entirely
inside the nine `gl126_*` files this table does not cover.

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `genesys.cpp`, `set_resolution_option_values` | for GL126 only, the resolution word list handed to the frontend is reversed to ascending (600 first) before being copied into `opt_resolution_values`; the value SELECTION below it (nearest-value pick, min-element default) is unchanged and remains order-independent | gated | none — every other ASIC's list is built from the same `get_resolutions()` call, still returned descending as `device.cpp`'s `MethodResolutions::get_resolutions()` always sorts it; only the GL126 branch reverses its own copy afterward |

**Addendum, 2026-09-27, later the same evening (this task -- the
digiKam dialog's second live session, `docs/test-log.md` Test 91's
second paragraph, and the owner's verdict "no one can do this process
without a written manual").** One more hunk in shared code, folded into
`sane/wp3-package/` with the 2026-09-28 re-export (v3).

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `genesys.cpp`, `init_options` (`OPT_MAGAZINE`) | `cap` changed from `SANE_CAP_SOFT_DETECT` (read-only) to `SANE_CAP_SOFT_SELECT \| SANE_CAP_SOFT_DETECT` (settable); title changed from "Film magazine" to "Magazine -- next step"; desc rewritten from one sentence to the whole four-step procedure | gated (inactive elsewhere) | none |
| `genesys.cpp`, `set_option_value` (new `case OPT_MAGAZINE`) | a SET handler that changes nothing: it sets only `SANE_INFO_RELOAD_OPTIONS`, so the frontend re-reads and re-displays the true value regardless of what was sent | additive (a new case in a switch shared by every ASIC, reached only when `option == OPT_MAGAZINE`; `SANE_CAP_INACTIVE` on every other ASIC, so the case is never dispatched there) | none |

**Rationale.** KSaneWidgets renders a `SANE_CAP_SOFT_DETECT`-only option
(this port's own prior choice -- "read-only, so the widget can't be
misused") DISABLED: grey label, grey value. That made the status line
-- the operator's only channel for "what do I do next", since SANE has
no dialogs -- effectively unreadable in the second live session, even
though its values were already short and correctly ordered (Tests
76/91). Adding `SANE_CAP_SOFT_SELECT` makes the option render enabled
without giving it anything real to control: `sanei_constrain_value`
(SANE core, unmodified) still rejects any value outside the seven
listed ones before the handler ever runs, and a value that IS listed
is accepted (`SANE_STATUS_GOOD`) and then immediately overridden by the
`RELOAD_OPTIONS`-driven re-read -- the state machine and the on-disk
mark are untouched either way. Tested through the real
`sane_control_option` path (not the handler in isolation) in
`tests/test_sane_magazine.py`'s `test_setting_the_status_line_is_a_no_op`
(probe scenarios `magazine-set-accepts-a-listed-value-as-a-no-op` and
`magazine-set-rejects-an-unlisted-value`, `tests/gl126_magazine_probe.cpp`).

The seven value texts (each now names the frontend's own button,
"Scan", instead of a generic "scan") and the tooltip's procedure text
changed too, but both live entirely inside `sane/gl126.cpp` -- one of
this port's own nine files, not shared code -- so, like the
English-only change in the addendum above, they need no row here.

**Addendum, 2026-09-27, WP-5 (one-button loading,
`docs/sane-wp5-load-button.md`).** Supersedes the two-step protocol the
addendum above still describes: `OPT_LOAD_FILM` now runs release, wait
and load in one call, and `OPT_MAGAZINE`'s twelve values (was seven)
include four `Check status`-only diagnostic texts. Four hunks in shared
code, folded into `sane/wp3-package/` with the 2026-09-28 re-export (v3),
after Test 92 verified the flow on hardware.

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `genesys.h` | one new `Genesys_Option` value, `OPT_CHECK_STATUS`, inserted between `OPT_EJECT_FILM` and `OPT_FRAME` | additive | option **indices** from `OPT_FRAME` onward shift by one more, for every model -- same class of change as the two option-enum additions above; addressed by name, `SANE_CAP_INACTIVE` on every other ASIC |
| `genesys.cpp`, `init_options` | the `OPT_CHECK_STATUS` button declared (type, title, desc, unit, constraint); added to the GL126-only active set and to the non-GL126 `SANE_CAP_INACTIVE` block alongside the other three film options; `OPT_LOAD_FILM`'s desc rewritten for the one-button procedure | gated (inactive elsewhere) | none |
| `genesys.cpp`, `set_option_value` (new `case OPT_LOAD_FILM` body, new `case OPT_CHECK_STATUS`) | `OPT_LOAD_FILM`'s case now calls `gl126::magazine_load_film()` (was `magazine_release()`, a plain rename of the C++ function it forwards to -- the case's own three lines are otherwise the same shape); `OPT_CHECK_STATUS`'s case calls `gl126::magazine_check_status()` and sets `SANE_INFO_RELOAD_OPTIONS`, the same pattern the other two film buttons already use | additive (a new case in a switch shared by every ASIC, reached only when `option == OPT_CHECK_STATUS`; unreachable elsewhere since the option is `SANE_CAP_INACTIVE` there) | none |
| `test_scanner_interface.{h,cpp}` | GL126's test-mode constructor now also seeds regs `0x3b`/`0x3c` to `0x00`, alongside the pre-existing `0x01`/`0x101` seeds; **review round two (finding F)**: every `write_*` method (`write_register`, `write_registers`, `write_0x8c`, `bulk_write_data`, `write_buffer`, `write_gamma`, `write_ahb`, `write_fe_register`) now increments a counter, exposed as `write_count()` alongside the pre-existing `out_transfer_count()`; a new `seed_register()` writes the cache directly, uncounted, for test setup | gated (the register seeds, `AsicType::GL126` branch only) / additive, test-mode only (the counter and `seed_register()`) | none -- test-mode-only, no other ASIC's branch touched, no production caller |
| `test_usb_device.{h,cpp}` (in commit 2 of the series since v3) | a small `out_transfer_count()` counter on the test-mode USB mock, incremented on every OUT control transfer and `bulk_write` | additive, test-mode only | none -- these are test-harness classes with no production caller |

v10 adds the slide holder (issue #70), with these changes in shared code:

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `genesys.h` | one new `Genesys_Option` value, `OPT_HOLDER`, inserted between `OPT_CHECK_STATUS` and `OPT_FRAME`; `Genesys_Scanner::holder` (string, `"strip"`) | additive | option **indices** from `OPT_FRAME` onward shift by one more, for every model, the same class of change as the additions above; addressed by name, `SANE_CAP_INACTIVE` on every other ASIC |
| `genesys.cpp` | the `holder` string option (declared, listed as inactive on every other ASIC), its get and set cases (switching swaps the `frame` range between 1-6 and 1-4 and announces `SANE_INFO_RELOAD_OPTIONS \| SANE_INFO_RELOAD_PARAMS`), and `settings.slide_holder` set in `calculate_scan_settings` | gated (inactive elsewhere) | none |
| `settings.h` | `Genesys_Settings::slide_holder` (default false) | additive field with a default | none, no shared code reads it |
| `doc/sane-genesys.man` | a `FILM MAGAZINE (GL126)` section (from bearyjd's text patch) and a paragraph on the `holder` option | documentation | none |

v11 brings the two pixel rows together at 7200 dpi, with one change in
shared code (v12 changes only the GL126 tables, v13 only comment and description text):

| file | change | class | effect on other ASICs |
|---|---|---|---|
| `tables_sensor.cpp` | the GL126 sensor entries get a `stagger_y` per resolution: {0, 4} at 7200 dpi, empty elsewhere; the core's existing pixel-shift step then applies | gated (the GL126 sensor entries only) | none |

**Rationale for the register-seed and counter additions.** Both are
test-harness fixes needed by the new offline suite
(`tests/test_sane_magazine.py`'s edge-wait tests), not production
behaviour changes: `magazine_check_status_impl()` reads regs 0x3b/0x3c
unconditionally, and `RegisterCache::get()` (test-mode only) throws for
an address never written, unlike real hardware, which always answers a
register read with something; the counter lets a test assert "the edge
wait's own polls put nothing on the wire" without a new mechanism in
genesys core. Neither has a code path reachable by any other ASIC in any
mode other than the backend's own unit tests.

The renamed C++ functions themselves (`magazine_release` ->
`magazine_load_film`, `magazine_load_if_pending` ->
`magazine_check_scan_allowed`, both `gl126.h`/`gl126.cpp`), the new
`wait_for_magazine_edge()`, `magazine_check_status_impl()`, the third
mark kind `MagazineMarkKind::Loaded` (`gl126_mark.{h,cpp}`, named `gl126_lock.{h,cpp}` before v8) and the
twelve status-value constants all live entirely inside the nine
`gl126_*` files, not shared code, so -- like every other GL126-only
change in this document -- they need no row here.

**Review round two (2026-09-27, later the same day, docs/sane-wp5-load-
button.md §9.5): nine more findings (A-I), all fixed inside `gl126.cpp`/
`gl126_mark.{h,cpp}` (then `gl126_lock.{h,cpp}`) -- a fourth mark kind (`Failed`), the post-edge
presence+class check, the pre-wait mark write, the Ejected-origin retry
fix, the `saw_clear` debounce, and the `load_document()` cold read (item
J) -- add NO new shared-code rows beyond the `test_scanner_interface.{h,
cpp}` row already updated above (finding F's write-counting).** Every
other fix is entirely inside this port's own nine files.

**Offline coverage of the shared changes.** The op and geometry suites
(`tests/test_sane_ops.py`, `test_sane_geometry.py`) prove the GL126 path
byte-exact against the Python driver; `tests/gl126_session_probe.cpp` runs
the real `calculate_scan_session` and the pipeline in `pull` mode against
a counting pattern mock, which is what caught the `Extract` bug (Test 69).
Nothing in this repository exercises another ASIC through the modified
functions, and nothing can without that hardware: for the gated hunks the
argument is the gate itself, for the `Extract` fix it is the analysis
above. That is the honest extent of the regression evidence. The 2026-09-27
addendum's hunks are covered the same way: `tests/test_sane_magazine.py`'s
`test_dead_options_are_inactive_and_film_group_is_placed_and_ordered` walks
every option descriptor of the built backend in test mode for the GL126
device id, asserting the eleven options are inactive, the `Film` group
sits between `Enhancement` and `Extras` with its four options in order
right after it, and the default mode/colour filter are `Color`/`None`; the
same walk against a GL124 device id checks only two things by name —
`brightness`/`contrast` stay active (proving the new `DISABLE` block did
not leak past its `asic_type` gate) and the `Film` group/its four options
stay inactive (the pre-existing per-option gate, unchanged) — it does not
walk or assert anything about GL124's other options. The same test also
covers the 2026-09-27 evening addendum's resolution-order hunk: it reads
the built backend's `resolution` word-list constraint (in option/display
order, via `tests/gl126_magazine_probe.cpp`'s `layout` command) and
asserts it is ascending with 600 first for the GL126 device id — nothing
here exercises GL124's list, so the claim that other ASICs are unaffected
rests on the gate (`asic_type == AsicType::GL126`) alone, the same as
every other row in that addendum. `test_switching_to_
gray_does_not_reopen_hidden_options_on_gl126` covers the two `ENABLE` gate
fixes: on GL126, setting mode to Gray through the real option path leaves
`color-filter`/`brightness`/`contrast` inactive; on GL124 the same set
still re-enables `color-filter` (the pre-existing behaviour, checked by
name, unchanged).

**Best-effort waits, at the site.** The generated tables carry a
trailing comment on every `PollBestEffort` op saying why that wait may
time out and continue (13 sites: the cold start's opening ready poll,
its per-round ready polls and settle reads, the device-open status
read, one lenient reg 0x32 read in LOAD, and the eject completion loop).
Every motor completion — the cold start's nine, JOG's four, LOAD's two —
is `PollMasked` and fails closed, and each of those sites is marked so
too. `gl126_ops.h` documents the kinds; `tools/gen_sane_tables.py`
refuses to emit a best-effort site it has no reason for. (Until
2026-09-15 the cold start's nine completions were best-effort as well,
22 sites in all; the exported package carried that form until the
2026-09-28 re-export.)

## 7. What was done before the submission, and what remains

The items below are the record of what was prepared and decided before
the submission of 2026-09-29. The rebase and the package preparation were
done for each revision, the last being v5 (2026-09-29): the series is
current with the repository's `sane/`, builds standalone and is exported
to `sane/wp3-package/`. The mission that closed them is frozen in
**[docs/sane-submission-runbook.md](sane-submission-runbook.md)**.

What remains now: answering the maintainers' review comments; any
changes a maintainer asks for, pushed by the owner to the same branch in
his fork; and keeping this repository's `sane/` in step with whatever is
merged. Nothing is merged yet.

1. **Re-fetch and rebase — done for this revision.** Rebased onto
   `f8b5e16` (2026-09-28); upstream had touched one affected file with
   one line this series does not use (§1), and the patch applied clean.
   If upstream moves again before a submission, re-assess only the
   then-relevant difference. Re-checked 2026-09-29: upstream `master`
   had moved to `ccabaad` (two commits: `3521c19`, "scanimage: fix xref
   offsets and image stream length in PDF output", and its merge). They
   touch only `frontend/jpegtopdf.c`, none of the files this series
   changes, so no rebase was done; the five patches also apply clean on
   top of `ccabaad`. Re-checked 2026-10-02: upstream had
   merged a GL128 series that adds lines at the same spots in four of the
   files this series changes, so v5 no longer merged cleanly; v5 was
   rebased as v6 (§1), which the author pushed to the merge request the same
   day (no conflicts; pipeline passed).
2. **Run the SANE test tools, or state they were not run — done for
   this revision.** `tstbackend -l 1` ran 2026-09-28 against the v3
   build (Test 93) and again against v4 (Test 94): 22 965 checks, 0
   warnings, 0 errors, zero writes to the device, both times. `tstbackend -l 2+` and `scanimage -T` drive the motor and
   cancel a scan mid-pass and are documented as not run (§3). A later
   revision of the package needs the run repeated, since the evidence
   is version-bound. For v5 (2026-09-29) the run was not repeated:
   the evidence is for v4, and v5 shares its machine code (identical
   `gl126.o` disassembly).
3. **The generated-table question, answered rather than avoided.**
   `gl126_tables.cpp` is 1.9 MB of generated data whose generator lives
   in this repository. The prepared answer: the tables are the vendor's
   register sequences, verified byte-exact against USB captures and on
   hardware, and every calibration value that varies is injected at run
   time rather than baked in; the file header records the generator, its
   inputs and the revision. Reducing the representation would mean
   re-deriving semantics that were reverse-engineered as sequences, which
   is a rewrite of hardware-verified code for appearance. If a maintainer
   asks for the generator, it can be offered as a follow-up; the captures
   themselves are not published. What is *not* prepared is a smaller
   file, on purpose.
4. **Refresh the series — done, twice.** v2 (2026-09-15) folded in the
   best-effort poll reasons, the model-table `UNTESTED` removal, the
   `settings.h` comment and the lock-file hardening, and split the
   `ImagePipelineNodeExtract` fix into its own first commit. v3
   (2026-09-28) folds in everything since: the strict cold-start
   completions and the `gl126_magazine_armed` checkpoint, Test 90's
   post-eject precondition fix, the digiKam dialog cleanup (dead options
   inactive on GL126, Color default), English-only strings, the settable
   status line, and WP-5's one-button loading with its `check-status`
   option and the test-mode counters (§8's addenda, all now in the
   package). Rebuilt standalone (0 warnings, 111 gl126 symbols), the
   three backend suites pass against it, and it is re-exported to
   `sane/wp3-package/`. v4 (2026-09-28 evening) is v3 with the source
   comments and log messages cleaned of every internal citation; code
   identical. v5 (2026-09-29) is v4 with 42 lines of dead code removed
   from `gl126.cpp` after the upstream clang CI job rejected them (§1,
   §3); compiled code identical. The package is exactly the repository's
   `sane/` at the commit that records v5. v6 (2026-10-02) is v5 rebased
   onto upstream `7103e09b0` (§1); the nine GL126 files are unchanged.
5. **Decide how much of the magazine machinery to offer.** The state file
   (item 6 of §6) is the most likely to be challenged; the file handling
   behind it is hardened and documented in `gl126_mark.h`. (The process
   lock, which was the other item, was dropped in v8.)
6. **Christian's own decision on contact.** Nothing in this package
   initiates it, and nothing should without him doing it himself.
   Done 2026-09-29: the owner pushed the v5 branch to his own fork and
   opened merge request !1032 himself. No mail has been sent to the
   sane-devel list.
