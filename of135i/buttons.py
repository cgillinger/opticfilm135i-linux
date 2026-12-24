"""Front-panel button codes (measured, Test 97 in docs/test-log.md).

Our own measurement, not vendor-derived (so not in vendor_derived.py).
The register layout below is as measured on one unit. There, register
0x31 idles with the three button bits of mask 0x68 set (read as 0xfe);
a press clears bits of that mask for about 0.3-0.9 s. The cleared bits
are the button code: Eject 0x48, Positive 0x20, Negative 0x40, Custom
0x28. Once the scanner is initialised (reg 0x01 = 0x22) each press also
delivers one byte on EP 0x83 equal to the same code. A fifth button
(Power) is untested.

A register press is a change from rest, and rest means all three button
bits are set ((value & 0x68) == 0x68). Scanner.poll_buttons decodes the
register only after it has seen rest once, so a button already held at
the start is not reported until it is released and pressed again.

Other units have been reported idling at 0xf7 (bit 0x08 clear); rest is
never seen there and their register presses are not decoded; that idle value comes from
recordings of other owners' units published by the
sasha-nordiclab/optiscan135 project
(https://github.com/sasha-nordiclab/optiscan135, MIT); facts only were
taken, no code.
"""

from __future__ import annotations

BUTTON_MASK = 0x68

BUTTON_CODES = {
    0x48: "eject",
    0x20: "positive",
    0x40: "negative",
    0x28: "custom",
}


def decode_interrupt(byte: int) -> str:
    """Name of the button for an EP 0x83 interrupt byte."""
    return BUTTON_CODES.get(byte, f"unknown-0x{byte:02x}")


def is_reg31_rest(value: int) -> bool:
    """True when reg 0x31 reads at rest: all bits of BUTTON_MASK set."""
    return value & BUTTON_MASK == BUTTON_MASK


def decode_reg31(value: int) -> str | None:
    """Name of the button currently held according to reg 0x31, or None
    when idle (no bit of 0x68 cleared)."""
    code = ~value & BUTTON_MASK
    if code == 0:
        return None
    return decode_interrupt(code)
