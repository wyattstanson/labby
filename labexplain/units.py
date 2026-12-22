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
    "g%": "g/dl", "gm%": "g/dl", "gms%": "g/dl", "grams/dl": "g/dl",
    "g/l": "g/l", "gm/l": "g/l",
    "mg/dl": "mg/dl", "mgs/dl": "mg/dl", "mg%": "mg/dl", "mgdl": "mg/dl",
    "mg/l": "mg/l",
    # red cell indices
    "fl": "fl", "femtolitre": "fl", "femtoliter": "fl", "cubicmicron": "fl",
    "pg": "pg", "picogram": "pg", "pg/cell": "pg",
    # enzymes
    "u/l": "u/l", "iu/l": "u/l", "units/l": "u/l", "ul": "u/l", "u/lt": "u/l",
    "iu/ml": "iu/ml", "u/ml": "u/ml",
    # hormones. "uiu/l" is a thousand times smaller than "uiu/ml" and is its
    # own token: folding the two together turns a normal TSH into a wild one.
    "uiu/ml": "uiu/ml", "miu/l": "uiu/ml", "mu/l": "uiu/ml", "uu/ml": "uiu/ml",
    "uiu/l": "uiu/l",
    "ng/ml": "ng/ml", "ug/l": "ng/ml", "mcg/l": "ng/ml",
    "ng/dl": "ng/dl", "pg/ml": "pg/ml", "ng/l": "pg/ml", "pg/dl": "pg/dl",
    "ug/dl": "ug/dl", "mcg/dl": "ug/dl", "ug%": "ug/dl",
    "ug/ml": "ug/ml", "mcg/ml": "ug/ml", "mg/g": "mg/g",
    # molar
    "mmol/l": "mmol/l", "umol/l": "umol/l", "nmol/l": "nmol/l",
    "pmol/l": "pmol/l", "mmol/mol": "mmol/mol",
    "meq/l": "meq/l", "mequiv/l": "meq/l",
    # sedimentation rate
    "mm/hr": "mm/hr", "mm/h": "mm/hr", "mm/hour": "mm/hr", "mmhr": "mm/hr",
    "mm/1hr": "mm/hr", "mm/1sthr": "mm/hr", "mm/1sthour": "mm/hr",
    "mm1sthr": "mm/hr", "mm1sthour": "mm/hr", "mm/1hour": "mm/hr",
    "mminhr": "mm/hr", "mmin1sthour": "mm/hr", "mmin1sthr": "mm/hr",
    "mmaftr1sthour": "mm/hr", "mm/firsthour": "mm/hr",
    # clotting times
    "sec": "s", "secs": "s", "seconds": "s", "second": "s", "sec.": "s",
    # filtration rate
    "ml/min/1.73m2": "ml/min", "ml/min/1.73m^2": "ml/min",
    "ml/min/1.73sqm": "ml/min", "ml/min/1.73sq.m": "ml/min",
    "ml/min/1.73": "ml/min", "ml/min": "ml/min", "ml/mt/1.73m2": "ml/min",
    # dimensionless
    "%": "%", "percent": "%", "percentage": "%",
    "ratio": "", "index": "", "": "",
}

#: Cell counts are spelled as a multiplier over a volume, and labs mix the two
#: freely, so the table is built from the parts instead of typed out by hand.
#: The bare volume means ONE cell per microlitre. The first version of this
#: file read "/cumm" as thousands, which turned a normal white cell count of
#: 7200 /cumm into a critical one and told a healthy person to go to hospital.
_VOLUMES = ("/cumm", "/cu.mm", "/cmm", "/c.mm", "/mm3", "/mm^3", "/ul", "/mcl",
            "/cubicmm")
_MULTIPLIERS: dict[str, tuple[str, ...]] = {
    "/ul": ("", "cells", "cell", "nos", "count"),
    "10^3/ul": ("10^3", "103", "10x3", "x103", "thou", "thousand", "thousands",
                "k", "1000"),
    "10^5/ul": ("10^5", "105", "10x5", "lakh", "lakhs", "lac", "lacs"),
    "10^6/ul": ("10^6", "106", "10x6", "mill", "million", "millions", "mil", "m"),
}
for _token, _words in _MULTIPLIERS.items():
    for _word in _words:
        for _volume in _VOLUMES:
            _SYNONYMS[_word + _volume] = _token
for _word in ("lakh", "lakhs", "lac", "lacs"):
    _SYNONYMS[_word] = "10^5/ul"
for _word in ("10^9", "109", "10x9", "giga"):
    _SYNONYMS[_word + "/l"] = "10^3/ul"     # numerically the same thing
for _word in ("10^12", "1012", "10x12", "tera"):
    _SYNONYMS[_word + "/l"] = "10^6/ul"

_SUPERSCRIPT = str.maketrans({
    "²": "2", "³": "3", "⁶": "6", "⁹": "9",
    "¹": "1", "⁰": "0", "⁴": "4", "⁵": "5",
    "⁷": "7", "⁸": "8",
})


#: Canonical token -> how it should be printed for a human. Internal tokens
#: are lowercase so that comparison is trivial; nobody should ever see "u/l".
_DISPLAY: dict[str, str] = {
    "g/dl": "g/dL", "g/l": "g/L", "mg/dl": "mg/dL", "mg/l": "mg/L",
    "10^3/ul": "×10³/µL", "10^6/ul": "×10⁶/µL",
    "10^5/ul": "lakh/µL", "/ul": "cells/µL",
    "fl": "fL", "pg": "pg", "u/l": "U/L",
    "uiu/ml": "µIU/mL", "ng/ml": "ng/mL", "ng/dl": "ng/dL",
    "pg/ml": "pg/mL", "ug/dl": "µg/dL",
    "mmol/l": "mmol/L", "umol/l": "µmol/L", "nmol/l": "nmol/L",
    "pmol/l": "pmol/L", "mmol/mol": "mmol/mol", "uiu/l": "µIU/L",
    "meq/l": "mEq/L", "mm/hr": "mm/hr", "s": "seconds",
    "ml/min": "mL/min/1.73 m²", "iu/ml": "IU/mL", "u/ml": "U/mL",
    "ug/ml": "µg/mL", "mg/g": "mg/g", "pg/dl": "pg/dL",
    "%": "%", "": "",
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
    s = re.sub(r"10e(\d)", r"10^\1", s)
    if s in _SYNONYMS:
        return _SYNONYMS[s]
    # tolerate a leading "x" on power-of-ten counts: x10^3/ul
    if s.startswith("x") and s[1:] in _SYNONYMS:
        return _SYNONYMS[s[1:]]
    # OCR of a scan reads the capital I in "uIU/mL" as a small l
    if "lu/" in s and s.replace("lu/", "iu/") in _SYNONYMS:
        return _SYNONYMS[s.replace("lu/", "iu/")]
    return None
