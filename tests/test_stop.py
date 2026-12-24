#!/usr/bin/env python3
"""Offline tests for the operator stop mid-pass (Ctrl-C while image lines
are arriving: finish the chunk, PARK, stay ARMED). No hardware; the fake
device and helpers are tests/test_safety.py's. Verified offline only.

Plain asserts, no pytest. Run with:
    .venv/bin/python tests/test_stop.py

The interrupt is a real SIGINT (signal.raise_signal) raised from inside a
fake USB transfer, so the CLI's handler is what decides.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import signal
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_safety import FakeUsbDevice, fast_time, make_scanner, patched, _cal_buffers
from test_safety import _usb_error, _usb_timeout

from of135i import cli, device, digitize, holder, image, safety, tables, tables_ir
from of135i.device import Scanner, dual_tables
from of135i.safety import SessionState

DPI = 600
T600 = dual_tables(DPI)
LPC = T600.LINES_PER_CHUNK                    # 98: threshold at chunk 8
THRESHOLD_K = -(-device._STOP_MIN_WIRE_LINES // LPC)
N = 14                                        # chunks in the small dual pass
LINES = N * LPC


# ----------------------------------------------------------------- harness


class Rig:
    """A scanner on the fake, with hooks keyed on the scan pass's image
    descriptors. ``at[k]`` runs during the first bulk read after the k-th
    descriptor (that is, while chunk k is in flight)."""

    def __init__(self, t=T600, hook=None):
        self.t = t
        self.fake = FakeUsbDevice(cal_buffers=_cal_buffers())
        self.scanner = make_scanner(self.fake)
        self.descs = 0
        self.at: dict = {}
        self.hook = hook
        self.fake.fault = self._fault

    def _fault(self, ev):
        if (ev["kind"] == "ctrl_out" and ev["wv"] == 0x0082
                and ev["data"] == self.t.IMAGE_DESC_DATA
                and self.scanner.session.phase == "scan"):
            self.descs += 1
        if self.hook is not None:
            got = self.hook(self, ev)
            if got is not None:
                return got
        if ev["kind"] == "bulk_in" and self.scanner.session.phase == "scan":
            fn = self.at.pop(self.descs, None)
            if fn is not None:
                return fn()
        return None

    def scan(self, lines=LINES, **kw):
        self.scanner.initialize(ir=True, dpi=DPI)
        return self.scanner.scan(frame=1, ir=True, dpi=DPI, lines=lines, **kw)


def sigint():
    signal.raise_signal(signal.SIGINT)


@contextmanager
def handled(rig):
    """The CLI's SIGINT handler installed for ``rig``'s scanner."""
    with cli._sigint_requests_stop() as guard:
        guard.scanner = rig.scanner
        rig.scanner.session.stop_handler_installed = True
        try:
            yield
        finally:
            rig.scanner.session.stop_handler_installed = False


def run(rig, fn):
    """``fn()`` under the CLI's SIGINT handler; (result, exception)."""
    with fast_time(), handled(rig):
        try:
            return fn(), None
        except BaseException as e:            # noqa: BLE001 -- KeyboardInterrupt
            return None, e


def is_desc(ev, t) -> bool:
    return ev["t"] == "cw" and ev["wv"] == 0x0082 and ev["data"] == t.IMAGE_DESC_DATA


def park_start(wire) -> int:
    """Index of the last end-of-access write: PARK's first transfer."""
    return max(i for i, ev in enumerate(wire) if ev["t"] == "cw" and ev["wv"] == 0x8D)


def desc_index(wire, t, k) -> int:
    """Index of the k-th (0-based) image descriptor of the scan pass."""
    return [i for i, ev in enumerate(wire) if is_desc(ev, t)][k]


def park_writes(fake) -> int:
    return sum(1 for ev in fake.wire_log if ev["t"] == "cw" and ev["wv"] == 0x8D)


_NORMAL: dict = {}


def normal_wire():
    if not _NORMAL:
        rig = Rig()
        result, exc = run(rig, rig.scan)
        assert exc is None and result is not None, exc
        _NORMAL["wire"] = rig.fake.wire_log
    return _NORMAL["wire"]


def assert_stopped_wire(rig, k):
    """The wire equals the normal pass up to (not including) descriptor
    k+1, then the normal pass's PARK: nothing in between."""
    normal = normal_wire()
    expected = normal[:desc_index(normal, T600, k)] + normal[park_start(normal):]
    got = rig.fake.wire_log
    assert len(got) == len(expected), (len(got), len(expected))
    for i, (a, b) in enumerate(zip(got, expected)):
        assert a == b, (i, a, b)
    assert not any(ev["t"] == "cw" and ev["wv"] == 0x8B for ev in got)


def assert_failed_no_park(rig, exc, kind):
    assert isinstance(exc, kind), repr(exc)
    assert rig.scanner.session.state is SessionState.FAILED
    assert rig.scanner.session.stop is None


def _short_reads(rig):
    """Returns a hook action that makes the next bulk read 512 bytes short."""
    real = rig.fake.read
    pending = []

    def read(endpoint, size, timeout=None):
        data = real(endpoint, size, timeout)
        if pending:
            pending.clear()
            return data[:-512]
        return data

    rig.fake.read = read
    return lambda: pending.append(1)


# ------------------------------------------------------------- the envelope


def test_no_request_wire_is_unchanged_by_the_gate():
    normal = normal_wire()
    rig = Rig()
    with patched(device, "_STOP_LIGHT_MODES", ()):
        result, exc = run(rig, rig.scan)
    assert exc is None and result is not None
    assert rig.fake.wire_log == normal
    rig = Rig()
    with patched(Scanner, "_stop_gate", lambda self, *a: (lambda k: False)):
        _, exc = run(rig, rig.scan)
    assert exc is None and rig.fake.wire_log == normal
    print("test_no_request_wire_is_unchanged_by_the_gate OK")


def test_stop_at_chunk_k_is_chunks_then_park():
    k = 10
    rig = Rig()
    rig.at[k] = sigint
    result, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert not isinstance(exc, safety.SafetyError)
    assert (exc.operation, exc.frame, exc.chunks_read, exc.chunks_total, exc.lines,
            exc.complete) == ("scan", 1, k, N, k * LPC, False)
    assert_stopped_wire(rig, k)
    s = rig.scanner.session
    assert s.state is SessionState.ARMED and s.failure is None and not s.stop_scope
    snap = s.snapshot()
    assert snap["stop_requested"] is True
    stop = snap["stop"]
    assert (stop["operation"], stop["phase"], stop["chunks_read"], stop["chunks_total"],
            stop["lines"], stop["end_status"]) == ("scan", "scan", k, N, k * LPC, "f855")
    assert stop["park_seconds"] is not None and stop["seconds_since_execute"] is not None
    assert rig.scanner.last_diag is None and rig.scanner._cal_cache is None
    print("test_stop_at_chunk_k_is_chunks_then_park OK")


def test_request_below_threshold_is_held_to_the_threshold_chunk():
    rig = Rig()
    rig.at[2] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert exc.chunks_read == THRESHOLD_K == 8
    assert_stopped_wire(rig, THRESHOLD_K)
    print("test_request_below_threshold_is_held_to_the_threshold_chunk OK")


def test_threshold_chunk_for_each_of_the_six_tables():
    cases = [(tables, tables.IMAGE_CHUNK_LINES, "plain", 32)]
    for dpi, want in ((3600, 46), (2400, 46), (7200, 91), (1200, 16), (600, 8)):
        t = dual_tables(dpi)
        cases.append((t, t.LINES_PER_CHUNK, "dual", want))
    assert cases[1][0] is tables_ir
    failed = []
    for t, lpc, mode, want in cases:
        n = want + 3
        rig = Rig(t)
        rig.at[2] = sigint
        s = rig.scanner

        def go():
            s.check_start_state()
            with s._operation("scan"):
                return s._run_phase(t.scan_phase(n), stop_desc=t.IMAGE_DESC_DATA,
                                    stop_check=s._stop_gate(lpc, n, mode))

        buffers, exc = run(rig, go)
        if exc is not None or len(buffers) != want or rig.descs != want:
            failed.append((t.__name__, exc, rig.descs, want))
    assert not failed, failed
    print("test_threshold_chunk_for_each_of_the_six_tables OK")


def test_plain_scan_stops_and_stays_usable():
    rig = Rig(tables)
    rig.at[40] = sigint

    def go():
        rig.scanner.initialize()
        return rig.scanner.scan(frame=1)

    _, exc = run(rig, go)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert exc.chunks_read == 40 and rig.descs == 40
    assert rig.scanner.session.state is SessionState.ARMED
    assert rig.scanner._cal_cache is None
    print("test_plain_scan_stops_and_stays_usable OK")


def test_scope_is_closed_before_the_first_complete_chunk():
    """Calibration, POSITION and the scan head up to and including chunk 1:
    today's KeyboardInterrupt and FAILED, nothing parked."""
    def when(cond):
        fired = []

        def hook(rig, ev):
            phase = rig.scanner.session.phase or ""
            if not fired and cond(rig, ev, phase):
                fired.append(1)
                assert rig.scanner.session.request_stop() is False
                sigint()
        return hook

    cases = {
        "initialize": lambda r, ev, p: ev["kind"] == "ctrl_out" and r.scanner.session.operations[-1:] == ["initialize"],
        "calibration": lambda r, ev, p: ev["kind"] == "bulk_in" and p.startswith("cal_"),
        "position": lambda r, ev, p: ev["kind"] == "ctrl_out" and p == "position",
        "scan head": lambda r, ev, p: ev["kind"] == "ctrl_out" and p == "scan" and r.descs == 0,
        "chunk 1": lambda r, ev, p: ev["kind"] == "bulk_in" and p == "scan" and r.descs == 1,
    }
    for name, cond in cases.items():
        rig = Rig(hook=when(cond))
        _, exc = run(rig, rig.scan)
        assert_failed_no_park(rig, exc, KeyboardInterrupt)
        assert rig.scanner.session.stop_requested is False, name
        # initialize's base table has no 0x8d; no PARK ran
        assert park_writes(rig.fake) == 0, name
    print("test_scope_is_closed_before_the_first_complete_chunk OK")


def test_calibration_never_asks_the_stop_check():
    seen = []
    real = Scanner._run_phase

    def spy(self, phase, *a, **kw):
        if "stop_check" in kw:
            seen.append(phase.name)
        return real(self, phase, *a, **kw)

    rig = Rig()
    with patched(Scanner, "_run_phase", spy):
        _, exc = run(rig, rig.scan)
    assert exc is None and seen == ["scan"], (exc, seen)
    print("test_calibration_never_asks_the_stop_check OK")


def test_verbatim_and_unlisted_light_mode_never_open_the_scope():
    rig = Rig()
    rig.scanner.park_mode = "verbatim"
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert_failed_no_park(rig, exc, KeyboardInterrupt)
    assert park_writes(rig.fake) == 0

    rig = Rig()
    rig.at[10] = sigint
    with patched(device, "_STOP_LIGHT_MODES", ("plain",)):
        _, exc = run(rig, rig.scan)
    assert_failed_no_park(rig, exc, KeyboardInterrupt)
    assert park_writes(rig.fake) == 0
    print("test_verbatim_and_unlisted_light_mode_never_open_the_scope OK")


# ------------------------------------------------------- held, then raised


def test_request_in_the_last_chunk_completes_the_pass():
    rig = Rig()
    rig.at[N] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert exc.complete and exc.chunks_read == exc.chunks_total == N
    assert rig.fake.wire_log == normal_wire()      # tail and PARK as ever
    assert rig.scanner.session.state is SessionState.ARMED
    print("test_request_in_the_last_chunk_completes_the_pass OK")


def test_park_after_a_complete_pass_is_interrupted_as_before():
    def hook(rig, ev):
        if ev["kind"] == "ctrl_out" and rig.scanner.session.phase == "park":
            sigint()

    rig = Rig(hook=hook)
    _, exc = run(rig, rig.scan)
    assert_failed_no_park(rig, exc, KeyboardInterrupt)
    assert rig.scanner.session.failure["phase"] == "park"
    print("test_park_after_a_complete_pass_is_interrupted_as_before OK")


def test_second_request_during_the_early_park_is_ignored():
    hits = []

    def hook(rig, ev):
        if ev["kind"] == "ctrl_out" and rig.scanner.session.phase == "park":
            hits.append(1)
            sigint()

    rig = Rig(hook=hook)

    def twice():
        sigint()
        assert rig.scanner.session.request_stop() is True
        sigint()

    rig.at[10] = twice
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert hits and exc.chunks_read == 10
    assert_stopped_wire(rig, 10)
    assert rig.scanner.session.state is SessionState.ARMED
    print("test_second_request_during_the_early_park_is_ignored OK")


def test_dual_3600_last_chunk_request_keeps_the_tail_per_frame_and_sweep():
    """tables_ir's tail issues a descriptor with the image descriptor's
    data: a request in the last chunk must not stop the pass there."""
    n = 50
    lines = n * tables_ir.LINES_PER_CHUNK
    geom = Scanner._sweep_geometry(tables_ir, 1, 1, holder.OVERSCAN_MM, 0.0)[0]

    def per_frame(rig):
        return rig.scanner.scan(frame=1, ir=True, dpi=3600, lines=lines)

    def sweep(rig):
        return rig.scanner.sweep(1, 1, dpi=3600, sink=lambda b: None)

    for operation, chunks, call in (("scan", n, per_frame), ("sweep", geom.chunks, sweep)):
        wires = []
        for request in (False, True):
            rig = Rig(tables_ir)
            if request:
                rig.at[chunks] = sigint

            def go(rig=rig):
                rig.scanner.initialize(ir=True, dpi=3600)
                return call(rig)

            _, exc = run(rig, go)
            wires.append(rig.fake.wire_log)
            if request:
                assert isinstance(exc, safety.PassStoppedError), (operation, exc)
                assert exc.operation == operation and exc.complete, (operation, exc)
                assert exc.chunks_read == exc.chunks_total == chunks
                assert rig.scanner.session.state is SessionState.ARMED
            else:
                assert exc is None, (operation, exc)
        assert wires[0] == wires[1], operation      # tail and ordinary PARK
        assert sum(1 for ev in wires[1] if is_desc(ev, tables_ir)) == chunks + 1
    print("test_dual_3600_last_chunk_request_keeps_the_tail_per_frame_and_sweep OK")


def test_an_accepted_request_makes_later_ones_ignored_until_park_ends():
    """Held below the threshold, too late in the last chunk, and after a
    short read: the pass ends normally or at the threshold, and further
    Ctrl-C (in the pass and throughout PARK) changes nothing."""
    for name, first_at, second_at, short_at, complete in (
            ("held below threshold", 2, 5, None, False),
            ("last chunk", N, None, None, True),
            ("short read", 3, 7, 5, True)):
        hits = []

        def hook(rig, ev, hits=hits):
            if ev["kind"] == "ctrl_out" and rig.scanner.session.phase == "park":
                hits.append(1)
                sigint()

        rig = Rig(hook=hook)
        arm = _short_reads(rig)

        def first(rig=rig, second_at=second_at, short_at=short_at, arm=arm):
            sigint()
            sigint()
            if short_at:
                rig.at[short_at] = arm
            if second_at:
                rig.at[second_at + 1] = sigint

        rig.at[first_at] = first
        _, exc = run(rig, rig.scan)
        assert isinstance(exc, safety.PassStoppedError), (name, repr(exc))
        assert exc.complete is complete and len(hits) > 5, (name, exc.complete, len(hits))
        assert rig.scanner.session.state is SessionState.ARMED, name
        assert park_writes(rig.fake) == 1, name            # this table has no 0x8d in its tail
        assert not rig.scanner.session.stop_scope, name
    print("test_an_accepted_request_makes_later_ones_ignored_until_park_ends OK")


def test_load_and_eject_are_interrupted_as_before():
    def when(operation):
        def hook(rig, ev):
            if ev["kind"] == "ctrl_out" and rig.scanner.session.operations[-1:] == [operation]:
                assert rig.scanner.session.request_stop() is False
                sigint()
        return hook

    def load(rig):
        rig.scanner.initialize(prep=False)
        rig.scanner.load_magazine()

    def eject(rig):
        rig.scanner.eject()

    for operation, call in (("load_magazine", load), ("eject", eject)):
        rig = Rig(hook=when(operation))
        _, exc = run(rig, lambda: call(rig))
        assert_failed_no_park(rig, exc, KeyboardInterrupt)
        assert rig.scanner.session.failure["operation"] == operation
    print("test_load_and_eject_are_interrupted_as_before OK")


# ----------------------------------------------------- errors after a request


def test_usb_error_or_timeout_after_a_request_sends_no_park():
    for make, kind in ((_usb_error, "USBError"), (_usb_timeout, "USBTimeoutError")):
        rig = Rig()

        def fault(make=make):
            raise make()

        def first(rig=rig, fault=fault):
            sigint()
            rig.at[5] = fault

        rig.at[3] = first
        _, exc = run(rig, rig.scan)
        assert type(exc).__name__ == kind, repr(exc)
        assert_failed_no_park(rig, exc, Exception)
        assert park_writes(rig.fake) == 0
        assert rig.fake.wire_log[-1]["t"] != "cw" or rig.fake.wire_log[-1]["wv"] == 0x82
    print("test_usb_error_or_timeout_after_a_request_sends_no_park OK")


def test_short_read_never_leads_to_an_early_park():
    """A short bulk read raises nothing in this driver: the chunk is not
    complete, so the stop is not taken and the pass runs as it would have."""
    # short read after the request, before the threshold
    rig = Rig()
    arm = _short_reads(rig)

    def first():
        sigint()
        rig.at[5] = arm

    rig.at[3] = first
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError) and exc.complete, repr(exc)
    assert rig.descs == N and rig.fake.wire_log == normal_wire()

    # short read before any request: the request is held, not honoured
    rig = Rig()
    rig.at[5] = _short_reads(rig)
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError) and exc.complete, repr(exc)
    assert rig.descs == N

    # short first chunk: the scope never opens
    rig = Rig()
    rig.at[1] = _short_reads(rig)
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert_failed_no_park(rig, exc, KeyboardInterrupt)
    print("test_short_read_never_leads_to_an_early_park OK")


def test_park_timeout_after_a_stop_fails_the_session():
    rig = Rig()
    rig.fake.status_high = lambda f: 0xD9 if rig.scanner.session.phase == "park" else 0xF8
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert_failed_no_park(rig, exc, safety.StrictPollTimeoutError)
    assert rig.scanner.session.failure["phase"] == "park"
    assert park_writes(rig.fake) == 1
    print("test_park_timeout_after_a_stop_fails_the_session OK")


# --------------------------------------------------------------- afterwards


def test_next_scan_after_a_stop_is_allowed_and_not_stale():
    rig = Rig()
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError)
    rig.descs = 0
    result, exc = run(rig, rig.scan)
    assert exc is None and result is not None, repr(exc)
    assert rig.descs == N
    # a later pass that never opens a scope must not see the old request
    rig.descs = 0
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError)
    rig.scanner.park_mode = "verbatim"
    rig.descs = 0
    result, exc = run(rig, rig.scan)
    assert exc is None and result is not None, repr(exc)
    assert rig.scanner.session.stop_requested is False
    print("test_next_scan_after_a_stop_is_allowed_and_not_stale OK")


def test_library_caller_without_the_handler_gets_todays_behaviour():
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    rig = Rig()
    rig.at[10] = sigint
    with fast_time():
        try:
            rig.scan()
        except KeyboardInterrupt as e:
            assert_failed_no_park(rig, e, KeyboardInterrupt)
        else:
            raise AssertionError("expected KeyboardInterrupt")
    assert park_writes(rig.fake) == 0
    print("test_library_caller_without_the_handler_gets_todays_behaviour OK")


def test_sweep_stops_and_sink_gets_the_complete_chunks():
    rig = Rig()
    rig.at[10] = sigint
    got = []

    def go():
        rig.scanner.initialize(ir=True, dpi=DPI)
        return rig.scanner.sweep(1, 2, dpi=DPI, sink=got.append)

    _, exc = run(rig, go)
    assert isinstance(exc, safety.PassStoppedError), repr(exc)
    assert exc.operation == "sweep" and exc.frame is None and not exc.complete
    assert len(got) == exc.chunks_read == 10
    assert all(len(b) == T600.IMAGE_CHUNK_LEN for b in got)
    wire = rig.fake.wire_log
    assert sum(1 for ev in wire if is_desc(ev, T600)) == 10
    assert park_writes(rig.fake) == 1
    assert wire[park_start(wire) - 1]["t"] == "bi"
    assert rig.scanner.session.state is SessionState.ARMED
    print("test_sweep_stops_and_sink_gets_the_complete_chunks OK")


# ---------------------------------------------------------------------- CLI


@contextmanager
def cli_rig(at_k, t=T600):
    """A Rig behind cli's Scanner.open()."""
    rig = Rig(t)
    rig.at[at_k] = sigint
    err = io.StringIO()
    before = signal.getsignal(signal.SIGINT)
    with fast_time(), patched(cli.Scanner, "open", lambda: rig.scanner), \
            contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        yield rig, err
    assert signal.getsignal(signal.SIGINT) is before


def parse(argv):
    """The argparse namespace cli.main() would hand the command."""
    got = {}
    names = ("_cmd_scan", "_cmd_digitize")
    saved = {n: getattr(cli, n) for n in names}
    try:
        for n in names:
            setattr(cli, n, lambda a: got.update(args=a) or 0)
        cli.main(argv)
    finally:
        for n, f in saved.items():
            setattr(cli, n, f)
    return got["args"]


def test_cli_scan_exits_130_with_the_stopped_text():
    with tempfile.TemporaryDirectory() as d:
        args = parse(["scan", "--frames", "1-3", "--dpi", str(DPI), "--eject",
                      "-o", str(Path(d) / "x.tiff"),
                      "--cal-wait-scanstop", "off"])
        with cli_rig(10) as (rig, err):
            rc = cli._cmd_scan(args)
        e = err.getvalue()
        assert rc == 130, (rc, e)
        assert "stopped by the operator: frame 1, chunk 10 of " in e, e
        assert "No power cycle needed" in e and "Nothing was written for this frame" in e, e
        assert "already finished" not in e, e
        assert "Power the scanner OFF" not in e and "interrupted." not in e, e
        assert not list(Path(d).iterdir()), list(Path(d).iterdir())
        assert rig.scanner.session.state is SessionState.ARMED
    print("test_cli_scan_exits_130_with_the_stopped_text OK")


def test_cli_says_the_pass_had_finished():
    with tempfile.TemporaryDirectory() as d:
        args = parse(["scan", "--frames", "1", "--dpi", str(DPI), "--cal-wait-scanstop", "off",
                      "-o", str(Path(d) / "x.tiff")])
        t = dual_tables(DPI)
        geom = holder.dual_overscan_geometry(
            1, dpi=DPI, lines_per_chunk=t.LINES_PER_CHUNK,
            colour_crop_lines=image.align_shift(DPI), default_wire_lines=t.DEFAULT_LINES)[0]
        with cli_rig(geom.chunks) as (rig, err):
            rc = cli._cmd_scan(args)
        e = err.getvalue()
        assert rc == 130, (rc, e)
        assert "the pass had already finished; nothing was written for this frame" in e, e
        assert not list(Path(d).iterdir())
    print("test_cli_says_the_pass_had_finished OK")


def test_cli_digitize_records_interrupted():
    for extra in ([], ["--sweep"]):
        with tempfile.TemporaryDirectory() as d:
            args = parse(["digitize", "--out", d, "--dpi", str(DPI), "--assume-loaded",
                          "--cal-wait-scanstop", "off", *extra])
            with cli_rig(10) as (rig, err):
                rc = cli._cmd_digitize(args)
            e = err.getvalue()
            assert rc == 130, (extra, rc, e)
            rec = digitize.read_manifest(d)[-1]
            assert (rec["status"], rec["stage"], rec["holder_returned"]) == (
                "interrupted", "scan", True), rec
            assert rec["per_frame"] == [] and rec["finished_utc"], rec
            assert "No power cycle needed" in e and "Power-cycle" not in e, e
            assert "FAILED" not in e, e
            raw = digitize.roll_dir(d, "", 1) / digitize.SWEEP_RAW_NAME
            if extra:
                assert raw.stat().st_size == 10 * T600.IMAGE_CHUNK_LEN
                assert "PARTIAL" in e and "--from-sweep cannot use it" in e, e
                assert not (raw.parent / digitize.SWEEP_JSON_NAME).exists()
            else:
                assert rec["interrupted_frame"] == 1, rec
                assert not digitize.roll_dir_has_output(d, "", 1)    # re-run allowed
    print("test_cli_digitize_records_interrupted OK")


def _frame1_chunks() -> int:
    return holder.dual_overscan_geometry(
        1, dpi=DPI, lines_per_chunk=LPC, colour_crop_lines=image.align_shift(DPI),
        default_wire_lines=T600.DEFAULT_LINES)[0].chunks


def test_stopped_frame_is_like_a_frame_never_scanned():
    """135: frame 2 of the run is stopped. Its earlier frame stands, the
    album reserves nothing for it."""
    with tempfile.TemporaryDirectory() as d:
        args = parse(["digitize", "--out", d, "--dpi", str(DPI), "--assume-loaded",
                      "--album", "film-a", "--cal-wait-scanstop", "off"])
        with cli_rig(_frame1_chunks() + 10) as (rig, err):
            rc = cli._cmd_digitize(args)
        assert rc == 130, (rc, err.getvalue())
        rec = digitize.read_manifest(d)[-1]
        assert rec["status"] == "interrupted" and rec["interrupted_frame"] == 2, rec
        assert [e["frame"] for e in rec["per_frame"]] == [1], rec
        plan = digitize.album_plan(d, "film-a")
        assert [i["frame"] for i in plan] in ([1], []), plan
        assert not any(i["frame"] == 2 for i in plan)
    print("test_stopped_frame_is_like_a_frame_never_scanned OK")


def test_stopped_110_pass_numbering_and_finalize():
    """110: stopped later, the earlier apertures are finalised as usual;
    the stopped run counts as a pass either way."""
    for at, stored in ((10, []), (_frame1_chunks() + 10, [1])):
        finalized = []
        real = cli._film110_finalize

        def spy(*a, **k):
            finalized.append(1)
            return real(*a, **k)

        with tempfile.TemporaryDirectory() as d:
            args = parse(["digitize", "--film", "110", "--roll", "1", "--out", d,
                          "--dpi", str(DPI), "--assume-loaded",
                          "--cal-wait-scanstop", "off"])
            with patched(cli, "_film110_finalize", spy), cli_rig(at) as (rig, err):
                rc = cli._cmd_digitize(args)
            assert rc == 130, (rc, err.getvalue())
            rec = digitize.read_manifest(d)[-1]
            assert rec["status"] == "interrupted", rec
            assert [e["frame"] for e in rec["per_frame"]] == stored, rec
            assert bool(finalized) == bool(stored), (at, finalized)
            assert digitize.film110_next_pass(d, "", 1) == 2
    print("test_stopped_110_pass_numbering_and_finalize OK")


def test_handler_is_restored_and_only_installed_where_it_should_be():
    default = signal.default_int_handler
    with cli._sigint_requests_stop() as outer:
        installed = signal.getsignal(signal.SIGINT)
        assert installed is not default and outer is not None
        with cli._sigint_requests_stop() as inner:          # nested: shared
            assert inner is outer and signal.getsignal(signal.SIGINT) is installed
        assert signal.getsignal(signal.SIGINT) is installed
        try:
            sigint()
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("no scanner: Ctrl-C must interrupt")
    assert signal.getsignal(signal.SIGINT) is default
    # restored when opening the scanner fails
    def boom():
        raise safety.Of135iError("no device")

    with patched(cli.Scanner, "open", boom), contextlib.redirect_stderr(io.StringIO()):
        assert cli._run_writing_session(lambda s: 0) == 1
    assert signal.getsignal(signal.SIGINT) is default
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with cli._sigint_requests_stop() as guard:
            assert guard is None and signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, default)
    seen = []

    def worker():
        with cli._sigint_requests_stop() as guard:
            seen.append((guard, signal.getsignal(signal.SIGINT)))

    th = threading.Thread(target=worker)
    th.start()
    th.join()
    assert seen == [(None, default)]
    print("test_handler_is_restored_and_only_installed_where_it_should_be OK")


# ----------------------------------------------------------- later additions


@contextmanager
def sigint_at_line(code, n, when=lambda: True):
    """SIGINT as the n-th line (from 0) of ``code`` run while ``when()`` is
    about to execute. ``["fired"]`` tells whether there was such a line."""
    seen = {"lines": 0, "fired": False}

    def local(frame, event, arg):
        if event == "line" and when():
            seen["lines"] += 1
            if seen["lines"] == n + 1:
                seen["fired"] = True
                sigint()
        return local

    old = sys.gettrace()
    sys.settrace(lambda frame, event, arg: local if frame.f_code is code else None)
    try:
        yield seen
    finally:
        sys.settrace(old)


def test_sigint_at_each_line_of_seal_stop_scope():
    lines = 0
    while True:
        rig = Rig()
        rig.at[10] = sigint
        with sigint_at_line(safety.HardwareSession.seal_stop_scope.__code__, lines) as seen:
            _, exc = run(rig, rig.scan)
        if not seen["fired"]:
            break
        assert isinstance(exc, safety.PassStoppedError), (lines, repr(exc))
        assert park_writes(rig.fake) == 1 and rig.scanner.session.state is SessionState.ARMED
        lines += 1
    assert lines >= 2, lines
    print("test_sigint_at_each_line_of_seal_stop_scope OK")


def test_sigint_after_park_and_during_the_report_is_ignored():
    """Every line run after the accepted request in _raise_if_stopped,
    scan(), the CLI's report and its wrapper; and the record writing."""
    codes = (Scanner._raise_if_stopped.__code__, Scanner.scan.__code__,
             cli._stopped_message.__code__, cli._run_writing_session.__code__)
    for code in codes:
        lines = 0
        while True:
            with tempfile.TemporaryDirectory() as d:
                args = parse(["digitize", "--out", d, "--dpi", str(DPI), "--assume-loaded",
                              "--cal-wait-scanstop", "off"])
                with cli_rig(10) as (rig, err):
                    with sigint_at_line(code, lines,
                                        lambda: rig.scanner.session.stop_requested) as seen:
                        rc = cli._cmd_digitize(args)
                if not seen["fired"]:
                    break
                e = err.getvalue()
                assert rc == 130 and "stopped by the operator" in e, (code.co_name, lines, rc, e)
                assert "Traceback" not in e and "Power the scanner" not in e, e
                assert digitize.read_manifest(d)[-1]["status"] == "interrupted"
            lines += 1
        assert lines >= 1, code.co_name
    for extra, target, name in ((["--album", "a"], cli, "_album_sync_after"),
                                ([], digitize, "append_manifest"),
                                (["--sweep"], digitize, "append_manifest"),
                                (["--film", "110"], cli, "_film110_fill_record"),
                                (["--film", "110"], cli, "_film110_finalize")):
        fired, current = [], []
        real = getattr(target, name)

        def noisy(*a, real=real, current=current, **k):
            # only after an accepted request (some of these also run before)
            if current[0].scanner.session.stop_requested:
                fired.append(1)
                sigint()
            return real(*a, **k)

        with tempfile.TemporaryDirectory() as d:
            args = parse(["digitize", "--out", d, "--dpi", str(DPI), "--assume-loaded",
                          "--cal-wait-scanstop", "off", *extra])
            # the 110 finalize needs an earlier aperture: stop in the second
            at = _frame1_chunks() + 10 if name == "_film110_finalize" else 10
            with patched(target, name, noisy), cli_rig(at) as (rig, err):
                current.append(rig)
                rc = cli._cmd_digitize(args)
            assert fired and rc == 130, (name, rc, err.getvalue())
            assert digitize.read_manifest(d)[-1]["status"] == "interrupted", name
    print("test_sigint_after_park_and_during_the_report_is_ignored OK")


@contextmanager
def logged():
    records: list = []

    class H(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    logger, h = logging.getLogger("of135i"), H()
    level = logger.level
    logger.addHandler(h)
    logger.setLevel(logging.INFO)
    try:
        yield records
    finally:
        logger.removeHandler(h)
        logger.setLevel(level)


def test_scope_and_its_log_line_need_an_installed_handler():
    line = "Ctrl-C from here stops the pass"
    rig = Rig()
    with logged() as records:
        _, exc = run(rig, rig.scan)
    assert exc is None and sum(line in r for r in records) == 1, records
    opened = []
    rig = Rig()
    rig.at[5] = lambda: opened.append(rig.scanner.session.stop_scope)
    with fast_time(), logged() as records:
        rig.scan()
    assert opened == [False] and not any(line in r for r in records)
    print("test_scope_and_its_log_line_need_an_installed_handler OK")


def test_a_held_request_is_announced_once():
    line = "waiting for the current data to finish"
    for name, first_at, short_at, t in (("below threshold", 2, None, T600),
                                        ("last chunk", N, None, T600),
                                        ("short read", 3, 4, T600),
                                        ("last chunk, tail descriptor", 50, None, tables_ir)):
        rig = Rig(t)
        arm = _short_reads(rig)

        def first(rig=rig, short_at=short_at, arm=arm):
            sigint()
            if short_at:
                rig.at[short_at] = arm

        rig.at[first_at] = first

        def go(rig=rig):
            if t is T600:
                return rig.scan()
            rig.scanner.initialize(ir=True, dpi=3600)
            return rig.scanner.scan(frame=1, ir=True, dpi=3600, lines=50 * t.LINES_PER_CHUNK)

        with logged() as records:
            _, exc = run(rig, go)
        assert isinstance(exc, safety.PassStoppedError), (name, repr(exc))
        assert sum(line in r for r in records) == 1, (name, records)
    rig = Rig()
    rig.at[10] = sigint                      # honoured at once: nothing to wait for
    with logged() as records:
        run(rig, rig.scan)
    assert not any(line in r for r in records)
    print("test_a_held_request_is_announced_once OK")


def _sweep(rig, dpi):
    rig.scanner.initialize(ir=True, dpi=dpi)
    return rig.scanner.sweep(1, 1, dpi=dpi, sink=lambda b: None)


def _scan_table(rig, t, want):
    if t is tables:
        rig.scanner.initialize()
        return rig.scanner.scan(frame=1)
    rig.scanner.initialize(ir=True, dpi=t.DPI)
    return rig.scanner.scan(frame=1, ir=True, dpi=t.DPI, lines=(want + 3) * t.LINES_PER_CHUNK)


def test_stopped_wire_for_every_table_scan_and_sweep():
    """Normal pass up to descriptor k, then the normal PARK. (The plain
    sweep is withdrawn.)"""
    cases = [("scan", tables, 32)]
    for dpi, want in ((600, 8), (1200, 16), (2400, 46), (3600, 46), (7200, 91)):
        cases += [("scan", dual_tables(dpi), want), ("sweep", dual_tables(dpi), want)]
    failed = []
    for operation, t, want in cases:
        wires = []
        for request in (False, True):
            rig = Rig(t)
            if request:
                rig.at[2] = sigint

            def go(rig=rig):
                return (_sweep(rig, t.DPI) if operation == "sweep"
                        else _scan_table(rig, t, want))

            _, exc = run(rig, go)
            ok = isinstance(exc, safety.PassStoppedError) if request else exc is None
            assert ok, (operation, t.__name__, repr(exc))
            wires.append(rig.fake.wire_log)
        normal, stopped = wires
        expected = normal[:desc_index(normal, t, want)] + normal[park_start(normal):]
        if stopped != expected:
            failed.append((operation, t.__name__, len(stopped), len(expected)))
    assert not failed, failed
    print("test_stopped_wire_for_every_table_scan_and_sweep OK")


def test_from_frames_ignores_a_record_without_frames():
    with tempfile.TemporaryDirectory() as d:
        base = ["digitize", "--film", "110", "--roll", "1", "--out", d]
        rdir = digitize.roll_dir(d, "", 1)
        rdir.mkdir(parents=True)
        frame = np.full((600, 400, 3), 20000, dtype=np.uint16)
        for suffix in (".tiff", "-ir.tiff"):
            tifffile.imwrite(str(rdir / f"p1-f1{suffix}"), frame, photometric="rgb")
        first = {"roll": 1, "prefix": "", "film": "110", "pass": 1, "status": "ok",
                 "per_frame": [{"frame": 1, "main": str(rdir / "p1-f1.tiff")}],
                 "dpi": DPI, "ir": True}
        digitize.append_manifest(d, first)
        digitize.append_manifest(d, {"roll": 1, "prefix": "", "film": "110", "pass": 2,
                                     "status": "interrupted", "per_frame": [],
                                     "dpi": 1200, "ir": not first["ir"]})
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = cli._cmd_digitize(parse([*base, "--from-frames"]))
        assert "disagree" not in err.getvalue() and rc in (0, 5), (rc, err.getvalue())
        rebuilt = digitize.read_manifest(d)[-1]
        assert rebuilt["source"] == "frames" and rebuilt["dpi"] == DPI, rebuilt
    print("test_from_frames_ignores_a_record_without_frames OK")


def test_a_stopped_110_run_still_renumbers():
    real = cli._film110_fill_record
    called = []

    def fill(record, *a, **k):
        real(record, *a, **k)
        record["anchor_shift"] = 2

    def rebuild(args):
        called.append((args.roll, args.from_frames, args._anchor_shift))
        return 0

    with tempfile.TemporaryDirectory() as d:
        args = parse(["digitize", "--film", "110", "--roll", "1", "--out", d, "--dpi", str(DPI),
                      "--assume-loaded", "--cal-wait-scanstop", "off"])
        with patched(cli, "_film110_fill_record", fill), \
                patched(cli, "_digitize_from_frames", rebuild), \
                cli_rig(_frame1_chunks() + 10) as (rig, err):
            rc = cli._cmd_digitize(args)
        assert rc == 130 and called == [(1, True, 2)], (rc, called, err.getvalue())
    print("test_a_stopped_110_run_still_renumbers OK")


#: Keys of a normal run's manifest record and frame sidecar before this
#: feature (recorded from the preceding revision on the same fake device).
_RECORD_KEYS = """dir dpi finished_utc frames ir no_clean per_frame positive prefix roll rotate
stage started_utc status""".split()
_FRAME_KEYS = """calibration coverage_reason coverage_source coverage_verified dark_b_substituted
dust dust_cleaned frame gain_codes ir ir_overscan main offset_codes overscan preview stage""".split()
_DIAG_KEYS = """cal_data cal_scanstop_waits calibration chunk_count cli coverage
cr_mismatch_details cr_mismatches dark_a_mean dark_b_mean dark_b_substituted dpi dual dust feedl
finished_utc frame gain_codes lines offset_codes output overscan_mm park_mode park_waits
phase_seconds poll_settle poll_settle_max_s poll_timeout_details poll_timeouts position_offset_mm
raw_bytes session shading shading2 started_utc total_seconds warmup_attempts warmup_exhausted
warmup_gain_history warmup_measurement_times_s warmup_peak_history white_blocked white_dips
white_max white_mean width""".split()
_COVERAGE_KEYS = """leading_line leading_margin_mm reason source trailing_line trailing_margin_mm
verified""".split()
_SESSION_KEYS = """cold_init_done execute_pulses execute_pulses_attempted failure last_write_utc
operations phase readonly refusal start_reg01 start_state state verified_utc writes
writes_attempted""".split()


def test_existing_record_and_sidecar_keys_are_all_still_there():
    with tempfile.TemporaryDirectory() as d:
        args = parse(["digitize", "--out", d, "--dpi", str(DPI), "--assume-loaded",
                      "--frames", "1", "--cal-wait-scanstop", "off"])
        with cli_rig(None) as (rig, err):
            cli._cmd_digitize(args)
        rec = digitize.read_manifest(d)[-1]
        side = json.loads((digitize.roll_dir(d, "", 1) / "f1.diag.json").read_text())
    for have, want in ((rec, _RECORD_KEYS), (rec["per_frame"][0], _FRAME_KEYS),
                       (side, _DIAG_KEYS), (side["coverage"], _COVERAGE_KEYS),
                       (side["session"], _SESSION_KEYS)):
        assert not set(want) - set(have), set(want) - set(have)
    print("test_existing_record_and_sidecar_keys_are_all_still_there OK")


def main():
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)
             and v.__module__ == __name__]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed.")


if __name__ == "__main__":
    main()
