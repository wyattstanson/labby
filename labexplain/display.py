"""Presentation geometry. Nothing here decides anything clinical.

The results page shows each value's position inside its reference range rather
than printing two numbers and leaving the reader to do the arithmetic in their
head. "1.42 against 0.70 to 1.30" is data; a marker sitting just past the end
of a green band is understanding.

This module turns a Finding into percentages the template can place. It is
kept out of `classify.py` on purpose: a drawing bug must never be able to
change a tier.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Finding


@dataclass(frozen=True)
class Gauge:
    """Positions along a track, as percentages from its left edge."""

    band_start: float   # where the reference range begins
    band_end: float     # where it ends
    marker: float       # where the measured value sits
    open_low: bool      # range has no lower bound, band runs off the left
    open_high: bool     # range has no upper bound, band runs off the right

    @property
    def band_width(self) -> float:
        return self.band_end - self.band_start


def gauge(finding: Finding) -> Gauge | None:
    """Lay out one value against its reference range, or None if there is none.

    The domain is chosen so the band fills most of the track and the marker is
    always visible, including when the value sits well outside the range.
    """
    ref = finding.observation.ref
    if ref is None:
        return None

    value = finding.value
    low, high = ref.low, ref.high

    if low is not None and high is not None:
        span = high - low
        pad = max(span * 0.75, abs(high) * 0.05)
        dom_low, dom_high = low - pad, high + pad
    elif high is not None:
        # "up to 200": the band starts at the left edge
        span = max(high, abs(value)) or 1.0
        dom_low, dom_high = 0.0, high + span * 0.5
    elif low is not None:
        # "40 and above": the band runs off the right edge
        span = max(low, abs(value)) or 1.0
        dom_low, dom_high = 0.0, low + span * 1.2
    else:  # pragma: no cover - RefRange rejects this at construction
        return None

    # Always keep the marker on the track, with a little air around it.
    margin = max(span * 0.25, 1e-9)
    dom_low = min(dom_low, value - margin)
    dom_high = max(dom_high, value + margin)

    # Lab quantities are never negative, and a track starting below zero reads
    # as though it means something.
    if value >= 0:
        dom_low = max(dom_low, 0.0)

    if dom_high <= dom_low:  # degenerate: a zero-width range at a single point
        dom_low, dom_high = dom_low - 1.0, dom_high + 1.0

    def pct(x: float) -> float:
        return round(min(100.0, max(0.0, (x - dom_low) / (dom_high - dom_low) * 100)), 2)

    return Gauge(
        band_start=pct(low) if low is not None else 0.0,
        band_end=pct(high) if high is not None else 100.0,
        marker=pct(value),
        open_low=low is None,
        open_high=high is None,
    )
