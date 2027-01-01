"""(IDEA) Initial Decoding and Encoding Algorithm.

Used by default in ManualDEA.decode() and ManualDEA.encode() if no other
algorithm is specified.
"""

from __future__ import annotations

from ..documents.simple import SimpleManual


class CONFIG:
    _INFO = {
        "name": "IDEA",
        "version": "0.1.0",
        "author": "MintXeido",
    }
    _DAT = {
        "mode": "default",
        "optimization": {},
        "literalization": {},
    }


def DECODE(manual: SimpleManual, *args) -> dict | list | None:
    raise NotImplementedError("IDEA DECODE is not yet implemented.")


def ENCODE(manual: SimpleManual, *args) -> dict | list | None:
    raise NotImplementedError("IDEA ENCODE is not yet implemented.")
