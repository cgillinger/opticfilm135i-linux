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
import signal
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_safety import FakeUsbDevice, fast_time, make_scanner, patched, _cal_buffers
from test_safety import _usb_error, _usb_timeout

from of135i import cli, device, digitize, safety, tables, tables_ir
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


def run(rig, fn):
    """``fn()`` under the CLI's SIGINT handler; (result, exception)."""
    with fast_time(), cli._sigint_requests_stop(lambda: rig.scanner):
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
    for t, lpc, mode, want in cases:
        n = want + 3
        ops = t.scan_phase(n).ops
        assert sum(1 for o in ops if o.kind == "cw" and o.wv == 0x0082
                   and o.data == t.IMAGE_DESC_DATA) == n, (lpc, mode)
        rig = Rig(t)
        rig.at[2] = sigint
        s = rig.scanner

        def go():
            s.check_start_state()
            with s._operation("scan"):
                return s._run_phase(t.scan_phase(n), stop_desc=t.IMAGE_DESC_DATA,
                                    stop_check=s._stop_gate(lpc, n, mode))

        buffers, exc = run(rig, go)
        assert exc is None, (t, exc)
        assert len(buffers) == want and rig.descs == want, (lpc, len(buffers), want)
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
    def short_in(rig):
        real = rig.fake.read

        def read(endpoint, size, timeout=None):
            data = real(endpoint, size, timeout)
            if rig.short:
                rig.short = False
                return data[:-512]
            return data

        rig.short = False
        rig.fake.read = read

        def arm():
            rig.short = True
        return arm

    # short read after the request, before the threshold
    rig = Rig()
    arm = short_in(rig)

    def first():
        sigint()
        rig.at[5] = arm

    rig.at[3] = first
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError) and exc.complete, repr(exc)
    assert rig.descs == N and rig.fake.wire_log == normal_wire()

    # short read before any request: the request is held, not honoured
    rig = Rig()
    rig.at[5] = short_in(rig)
    rig.at[10] = sigint
    _, exc = run(rig, rig.scan)
    assert isinstance(exc, safety.PassStoppedError) and exc.complete, repr(exc)
    assert rig.descs == N

    # short first chunk: the scope never opens
    rig = Rig()
    rig.at[1] = short_in(rig)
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
        assert "Power the scanner OFF" not in e and "interrupted." not in e, e
        assert not list(Path(d).iterdir()), list(Path(d).iterdir())
        assert rig.scanner.session.state is SessionState.ARMED
    print("test_cli_scan_exits_130_with_the_stopped_text OK")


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
            assert "per_frame" in rec and rec["finished_utc"], rec
            assert "No power cycle needed" in e and "Power-cycle" not in e, e
            assert "FAILED" not in e, e
            raw = digitize.roll_dir(d, "", 1) / digitize.SWEEP_RAW_NAME
            if extra:
                assert raw.stat().st_size == 10 * T600.IMAGE_CHUNK_LEN
                assert "PARTIAL" in e and "--from-sweep cannot use it" in e, e
                assert not (raw.parent / digitize.SWEEP_JSON_NAME).exists()
            else:
                assert rec["per_frame"][-1]["main"] is None
    print("test_cli_digitize_records_interrupted OK")


def test_handler_is_restored_and_only_installed_where_it_should_be():
    default = signal.default_int_handler
    with cli._sigint_requests_stop(lambda: None):
        assert signal.getsignal(signal.SIGINT) is not default
        try:
            sigint()
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("no scanner: Ctrl-C must interrupt")
    assert signal.getsignal(signal.SIGINT) is default
    # restored when opening the scanner fails, and after an interrupt
    def boom():
        raise safety.Of135iError("no device")

    with patched(cli.Scanner, "open", boom), contextlib.redirect_stderr(io.StringIO()):
        assert cli._run_writing_session(lambda s: 0) == 1
    assert signal.getsignal(signal.SIGINT) is default
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with cli._sigint_requests_stop(lambda: None):
            assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, default)
    seen = []

    def worker():
        with cli._sigint_requests_stop(lambda: None):
            seen.append(signal.getsignal(signal.SIGINT))

    th = threading.Thread(target=worker)
    th.start()
    th.join()
    assert seen == [default]
    print("test_handler_is_restored_and_only_installed_where_it_should_be OK")


def main():
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)
             and v.__module__ == __name__]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed.")


if __name__ == "__main__":
    main()
