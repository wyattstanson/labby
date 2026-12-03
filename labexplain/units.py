"""Unit recognition and conversion.

One rule governs this module: **if a unit cannot be recognised, the value is
not classified.** Guessing is how you turn a perfectly normal glucose of
5.4 mmol/L into a critical low of 5.4 mg/dL. An unrecognised unit produces
Tier.UNKNOWN and the user is told we could not read it.

Indian lab reports spell the same unit many ways, so `normalise` maps a
printed unit onto a canonical token. Per-parameter conversion factors then
live in `parameters.py`, because the factor depends on molar mass and so
cannot be a property of the unit alone.
"""
from __future__ import annotations

import re

#: Printed spelling (after cleanup) -> canonical token.
#: Keys must already be lowercase with whitespace removed.
_SYNONYMS: dict[str, str] = {
    # mass concentration
    "g/dl": "g/dl", "gm/dl": "g/dl", "gms/dl": "g/dl", "gmdl": "g/dl",
    "g%": "g/dl", "gm%": "g/dl", "gms%": "g/dl",
    "g/l": "g/l", "gm/l": "g/l",
    "mg/dl": "mg/dl", "mgs/dl": "mg/dl", "mg%": "mg/dl", "mgdl": "mg/dl",
    "mg/l": "mg/l",
    # cell counts
    "/cumm": "10^3/ul", "cells/cumm": "10^3/ul",
    "/cu.mm": "10^3/ul", "/cmm": "10^3/ul", "cells/cmm": "10^3/ul",
    "10^3/ul": "10^3/ul", "103/ul": "10^3/ul", "x10^3/ul": "10^3/ul",
    "thou/ul": "10^3/ul", "thousand/cumm": "10^3/ul", "k/ul": "10^3/ul",
    "10^9/l": "10^3/ul", "109/l": "10^3/ul",
    "10^6/ul": "10^6/ul", "106/ul": "10^6/ul", "x10^6/ul": "10^6/ul",
    "mill/cumm": "10^6/ul", "million/cumm": "10^6/ul", "mil/ul": "10^6/ul",
    "10^12/l": "10^6/ul", "1012/l": "10^6/ul",
    # red cell indices
    "fl": "fl", "femtolitre": "fl", "femtoliter": "fl",
    "pg": "pg", "picogram": "pg",
    # enzymes
    "u/l": "u/l", "iu/l": "u/l", "units/l": "u/l", "ul": "u/l",
    # hormones
    "uiu/ml": "uiu/ml", "miu/l": "uiu/ml", "uiu/l": "uiu/ml",
    "ng/ml": "ng/ml", "ng/dl": "ng/dl", "pg/ml": "pg/ml",
    "ug/dl": "ug/dl", "mcg/dl": "ug/dl",
    # molar
    "mmol/l": "mmol/l", "umol/l": "umol/l", "nmol/l": "nmol/l",
    "meq/l": "meq/l", "mequiv/l": "meq/l",
    # dimensionless
    "%": "%", "percent": "%", "percentage": "%",
    "ratio": "", "": "",
}

_SUPERSCRIPT = str.maketrans({
    "²": "2", "³": "3", "⁶": "6", "⁹": "9",
    "¹": "1", "⁰": "0", "⁴": "4", "⁵": "5",
})


#: Canonical token -> how it should be printed for a human. Internal tokens
#: are lowercase so that comparison is trivial; nobody should ever see "u/l".
_DISPLAY: dict[str, str] = {
    "g/dl": "g/dL", "g/l": "g/L", "mg/dl": "mg/dL", "mg/l": "mg/L",
    "10^3/ul": "×10³/µL", "10^6/ul": "×10⁶/µL",
    "fl": "fL", "pg": "pg", "u/l": "U/L",
    "uiu/ml": "µIU/mL", "ng/ml": "ng/mL", "ng/dl": "ng/dL",
    "pg/ml": "pg/mL", "ug/dl": "µg/dL",
    "mmol/l": "mmol/L", "umol/l": "µmol/L", "nmol/l": "nmol/L",
    "meq/l": "mEq/L", "%": "%", "": "",
}


def display(token: str | None) -> str:
    """Render a canonical unit token the way a person expects to read it.

    >>> display("mg/dl")
    'mg/dL'
    >>> display("u/l")
    'U/L'
    """
    if token is None:
        return ""
    return _DISPLAY.get(token, token)


def normalise(text: str | None) -> str | None:
    """Map a printed unit onto a canonical token.

    Returns None when the unit is not recognised, which callers must treat as
    "do not classify this value".

    >>> normalise("gm/dL")
    'g/dl'
    >>> normalise("x10³/µL")
    '10^3/ul'
    >>> normalise("furlongs per fortnight") is None
    True
    """
    if text is None:
        return None
    s = text.strip().lower()
    s = s.replace("µ", "u").replace("μ", "u")  # micro sign, Greek mu
    s = s.translate(_SUPERSCRIPT)
    s = re.sub(r"[\s,]", "", s)
    s = s.replace("*", "x")
    # "10e3/ul" and "10e6/ul" show up in a few exported reports
    s = s.replace("10e3", "10^3").replace("10e6", "10^6")
    if s in _SYNONYMS:
        return _SYNONYMS[s]
    # tolerate a leading "x" on power-of-ten counts: x10^3/ul
    if s.startswith("x") and s[1:] in _SYNONYMS:
        return _SYNONYMS[s[1:]]
    return None
