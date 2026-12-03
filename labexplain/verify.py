"""Checking that generated text never contains a number nobody measured.

This is the automated guard the project promised: *zero numbers in the
generated text that do not match the extracted table*. Today the only
explainer is template-based and cannot invent anything, so this check is
trivially satisfied. That is the point. It exists now, with tests, so that the
day a language model is plugged in behind the same interface the check is
already standing rather than being retrofitted after the first bad output.

A number is allowed if it appears in the finding it describes: the measured
value, either bound of the reference range, a critical limit, or a guideline
band edge. Anything else is an invention and the text is rejected.
"""
from __future__ import annotations

import re

from .models import Finding
from .parameters import BY_CODE
from .units import display

#: A standalone quantity. Digits welded to letters are part of a name, not a
#: measurement: the "1" in HbA1c, the "3" in Total T3, the "12" in B12.
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9.⁰-⁹])\d+(?:\.\d+)?(?![A-Za-z0-9⁰-⁹])")

#: Power-of-ten unit spellings, stripped before scanning. The "10" in
#: "×10⁶/µL" is part of the unit, not a value anyone measured.
_UNIT_LIKE = re.compile(
    r"[×x]?\s*10\s*[\^⁰-⁹]\s*[\d⁰-⁹]*\s*/\s*[\wµ]+")

_TOLERANCE = 0.051  # generous enough for one-decimal rounding in prose


class InventedNumber(ValueError):
    """Raised when generated text quotes a number that was never measured."""


def allowed_numbers(finding: Finding) -> set[float]:
    """Every number the text about this finding may legitimately contain."""
    allowed: set[float] = {finding.value}
    ref = finding.observation.ref
    if ref is not None:
        allowed.update(b for b in (ref.low, ref.high) if b is not None)

    spec = BY_CODE.get(finding.code)
    if spec is not None:
        allowed.update(b for b in (spec.critical_low, spec.critical_high)
                       if b is not None)
        allowed.update(b.upper for b in spec.bands if b.upper is not None)
        allowed.update(b for b in (spec.fallback_low, spec.fallback_high)
                       if b is not None)
    return allowed


def find_invented_numbers(text: str, finding: Finding) -> list[str]:
    """Return every number in `text` that the finding does not account for."""
    allowed = allowed_numbers(finding)
    invented = []
    for token in _NUMBER.findall(_strip_units(text, finding)):
        value = float(token)
        if not any(abs(value - ok) <= _TOLERANCE for ok in allowed):
            invented.append(token)
    return invented


def _strip_units(text: str, finding: Finding) -> str:
    """Remove unit spellings so their digits are not read as measurements."""
    cleaned = text.replace(",", "")
    unit = display(finding.unit)
    if unit:
        cleaned = cleaned.replace(unit, " ")
    return _UNIT_LIKE.sub(" ", cleaned)


def check(text: str, finding: Finding) -> str:
    """Return `text` unchanged, or raise if it quotes an unmeasured number."""
    invented = find_invented_numbers(text, finding)
    if invented:
        raise InventedNumber(
            f"{finding.code}: text quotes {', '.join(invented)}, which "
            f"is not in the measured value or its reference range"
        )
    return text
