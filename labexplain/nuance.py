"""How far outside, and how sure.

A red flag says which side of a line a value fell on and nothing else. A
haemoglobin of 12.9 against a range starting at 13 gets the same flag as one
of 8. An evaluation of chatbot explanations by European laboratory specialists
(PMID 37083166) found the size of a deviation was seldom considered, and app
store reviews complain about panic over tiny differences.

Both questions are answered here with arithmetic, and neither can change a
tier: the flag stands, this only puts it in proportion. Critical results get
none of it. Softening an emergency would be the worst thing this file could do.
"""
from __future__ import annotations

from typing import Sequence

from .models import Finding, RangeSource, Tier
from .parameters import BY_CODE
from .reference import could_cross

_FLAGGED = (Tier.BORDERLINE, Tier.OUT_OF_RANGE)

#: Distance past the limit, as a share of the range's width or of the limit
#: itself, whichever is larger. Width alone calls a ferritin of 11 "just below"
#: 22 when the range runs to 322, though the value is half of what it should be.
_JUST, _FAR = 0.10, 1.0


def limit_crossed(finding: Finding) -> float | None:
    """The bound this value is on the wrong side of."""
    if finding.tier not in _FLAGGED:
        return None
    ref = finding.observation.ref
    if ref is not None and not ref.contains(finding.value):
        return ref.low if finding.direction == "low" else ref.high
    # Inside the printed range, flagged by a guideline: use the edge where the
    # guideline stops calling it fine.
    spec = BY_CODE.get(finding.code)
    if spec is None or not spec.bands:
        return None
    edges = [(a.upper, a.tier, b.tier) for a, b in zip(spec.bands, spec.bands[1:])]
    for upper, below, above in edges:
        if (below is Tier.IN_RANGE) != (above is Tier.IN_RANGE):
            return upper
    return None


def distance(finding: Finding) -> str | None:
    """"just", "clearly" or "far" outside, or None when that has no meaning."""
    limit = limit_crossed(finding)
    if not limit:
        return None
    ref = finding.observation.ref
    yardstick = abs(limit)
    if ref is not None and ref.low is not None and ref.high is not None:
        yardstick = min(yardstick, ref.high - ref.low)
    if yardstick <= 0:
        return None
    share = abs(finding.value - limit) / yardstick
    if share <= _JUST:
        return "just"
    return "far" if share > _FAR else "clearly"


_WORDS = {
    ("just", "low"): "just below the limit", ("just", "high"): "just above the limit",
    ("clearly", "low"): "below the limit", ("clearly", "high"): "above the limit",
    ("far", "low"): "far below the limit", ("far", "high"): "far above the limit",
}
_WORDS_HI = {
    ("just", "low"): "सीमा से ज़रा नीचे", ("just", "high"): "सीमा से ज़रा ऊपर",
    ("clearly", "low"): "सीमा से नीचे", ("clearly", "high"): "सीमा से ऊपर",
    ("far", "low"): "सीमा से काफ़ी नीचे", ("far", "high"): "सीमा से काफ़ी ऊपर",
}


def distance_words(finding: Finding, lang: str = "en") -> str | None:
    how_far = distance(finding)
    if how_far is None or finding.direction is None:
        return None
    table = _WORDS_HI if lang == "hi" else _WORDS
    return table[(how_far, finding.direction)]


def repeat_could_differ(finding: Finding) -> bool:
    """Could the same healthy body give a result on the other side tomorrow?"""
    limit = limit_crossed(finding)
    return limit is not None and could_cross(finding.code, finding.value, limit)


REPEAT_NOTE = (
    "This is close enough to the limit that a repeat could land on either side "
    "of it, just from normal day-to-day variation. Worth mentioning to your "
    "doctor, not worth losing sleep over.")
REPEAT_NOTE_HI = (
    "यह सीमा के इतना पास है कि शरीर के रोज़ के सामान्य उतार-चढ़ाव से ही दोबारा जाँच में नतीजा सीमा के "
    "दूसरी तरफ़ आ सकता है। डॉक्टर को बताएँ, पर घबराने की बात नहीं है।")


def chance_note(findings: Sequence[Finding]) -> str | None:
    """Put a handful of flags in a long report in proportion.

    A lab's range is built to hold the middle 95 percent of healthy people, so
    each test leaves about one healthy person in twenty outside it. Only
    ranges with two ends are counted: an "up to 200" is a target, not that
    kind of range. Never shown beside a critical value.
    """
    if any(f.is_critical for f in findings):
        return None
    flagged = [f for f in findings if f.tier in _FLAGGED]
    two_sided = [f for f in findings
                 if f.observation.ref is not None
                 and f.observation.ref.source is RangeSource.REPORT
                 and f.observation.ref.low and f.observation.ref.high]
    n = len(two_sided)
    if n < 10 or not flagged:
        return None
    healthy_with_a_flag = round((1 - 0.95 ** n) * 100, -1)
    return (f"A lab's range is drawn to hold about 95 in 100 healthy people, so "
            f"every test leaves a few healthy people outside it. This report has "
            f"{n} tests with that kind of range. If they were unrelated, roughly "
            f"{healthy_with_a_flag:.0f} in 100 perfectly healthy people would still "
            f"have at least one flag. That is a reason to ask before worrying, "
            f"not a reason to ignore a result.")
