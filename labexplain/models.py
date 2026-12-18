"""Core data types for the lab report pipeline.

The pipeline is staged so that no language model ever decides whether a value
is abnormal:

    RawResult    what was printed on the page, untouched
    Observation  normalised to a canonical code and unit
    Finding      an Observation plus a tier decided by arithmetic

Only Finding objects are handed to the explanation layer. The model receives
decided facts and writes prose about them; it never sees the PDF and never
computes a flag.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Tier(str, Enum):
    """How a value sits against its reference range.

    UNKNOWN is a real outcome, not an error: if there is no usable range, or
    the unit could not be recognised, we say so rather than guess.
    """

    IN_RANGE = "in_range"
    BORDERLINE = "borderline"
    OUT_OF_RANGE = "out_of_range"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


#: Tier to UI colour. BORDERLINE is only ever produced for parameters that
#: carry published guideline bands, so amber always means something specific.
COLOUR: dict[Tier, str] = {
    Tier.IN_RANGE: "green",
    Tier.BORDERLINE: "amber",
    Tier.OUT_OF_RANGE: "red",
    Tier.CRITICAL: "critical",
    Tier.UNKNOWN: "grey",
}


class RangeSource(str, Enum):
    REPORT = "report"    # printed on the patient's own report; always preferred
    BUILTIN = "builtin"  # our table, used only when the report prints none


@dataclass(frozen=True)
class RefRange:
    """A reference interval. Either bound may be open."""

    low: float | None
    high: float | None
    source: RangeSource

    def __post_init__(self) -> None:
        if self.low is None and self.high is None:
            raise ValueError("a reference range needs at least one bound")
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError(f"inverted reference range: {self.low} > {self.high}")

    def contains(self, value: float) -> bool:
        if self.low is not None and value < self.low:
            return False
        if self.high is not None and value > self.high:
            return False
        return True

    def describe(self, unit: str) -> str:
        if self.low is not None and self.high is not None:
            return f"{_num(self.low)} to {_num(self.high)} {unit}"
        if self.high is not None:
            return f"up to {_num(self.high)} {unit}"
        assert self.low is not None  # guaranteed by __post_init__
        return f"{_num(self.low)} {unit} and above"


@dataclass(frozen=True)
class RawResult:
    """Exactly what the extractor read off the page, before any interpretation.

    Kept on every downstream object so the UI can show the user the source line
    their number came from. That is the mitigation for OCR corrupting a digit:
    the user can check it themselves.
    """

    label: str        # parameter name as printed, e.g. "Haemoglobin"
    value_text: str   # value as printed, e.g. "11.4"
    unit_text: str    # unit as printed, e.g. "g/dL"
    range_text: str   # range as printed, e.g. "13.0 - 17.0"
    page: int = 1
    bbox: tuple[float, float, float, float] | None = None
    #: Why a printed range was not used, e.g. it was labelled "Deficient".
    range_note: str = ""


@dataclass(frozen=True)
class Observation:
    """A result mapped onto a known parameter and converted to canonical units."""

    code: str
    display: str
    panel: str
    value: float
    unit: str
    ref: RefRange | None
    raw: RawResult


@dataclass(frozen=True)
class Finding:
    """An Observation with its tier decided. This is the unit of explanation."""

    observation: Observation
    tier: Tier
    #: Short factual statement of why this tier was chosen. Written by the
    #: classifier, not a model, and safe to show verbatim or to paraphrase.
    reason: str
    #: "low", "high", or None when the value is not outside a bound.
    direction: str | None = None
    #: Guideline label where one applies, e.g. "prediabetes (ADA)".
    band_label: str | None = None

    @property
    def code(self) -> str:
        return self.observation.code

    @property
    def display(self) -> str:
        return self.observation.display

    @property
    def value(self) -> float:
        return self.observation.value

    @property
    def unit(self) -> str:
        return self.observation.unit

    @property
    def colour(self) -> str:
        return COLOUR[self.tier]

    @property
    def is_critical(self) -> bool:
        return self.tier is Tier.CRITICAL


def _num(x: float) -> str:
    """Render a number without trailing noise: 13.0 -> '13', 0.45 -> '0.45'.

    Never in exponent form. "1.5e+06" means nothing to a patient, and its "06"
    looks to `verify.check` like a number nobody measured.
    """
    if x == int(x):
        return str(int(x))
    if abs(x) >= 100_000:
        return f"{x:.0f}"
    if abs(x) < 0.001:
        return f"{x:.6f}".rstrip("0").rstrip(".") or "0"
    return f"{x:g}"
