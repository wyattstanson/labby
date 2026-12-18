"""Deciding whether a value is abnormal. No model is involved, by design.

Everything here is arithmetic over numbers the extractor read off the page.
That is what makes the output reproducible: the same report always produces
the same flags, and no generated sentence can introduce a number that was
not measured.

Three inputs can bear on a value:

1. **Critical limits** (`ParamSpec.critical_*`). Checked first and never
   overridden. A critical value short-circuits the whole explanation layer.
2. **Published guideline bands** (`ParamSpec.bands`), for the six parameters
   where a widely used scale exists: total cholesterol, LDL, triglycerides
   (NCEP ATP III), HbA1c and fasting glucose (ADA), and eGFR (KDIGO).
3. **The reference range printed on the patient's own report.**

Where a guideline band and the printed range disagree, we take **whichever is
more cautious**. The lab's own assay calibration can therefore always escalate
a value, and the guideline can escalate an in-range value to borderline, which
is the only way the amber tier can exist at all: a printed range is a single
interval and cannot express "borderline". Neither source can ever talk the
other down into looking healthier.
"""
from __future__ import annotations

from dataclasses import replace

from .models import Finding, Observation, RangeSource, RefRange, Tier, _num
from .parameters import BY_CODE, Band, ParamSpec
from .units import display as display_unit

#: Ordering used to take the more cautious of two opinions.
_SEVERITY: dict[Tier, int] = {
    Tier.UNKNOWN: -1,
    Tier.IN_RANGE: 0,
    Tier.BORDERLINE: 1,
    Tier.OUT_OF_RANGE: 2,
    Tier.CRITICAL: 3,
}


def classify(obs: Observation, spec: ParamSpec | None = None) -> Finding:
    """Decide the tier for one observation.

    `obs.value` must already be in `spec.unit`; see `parameters.to_canonical`.
    """
    spec = spec if spec is not None else BY_CODE.get(obs.code)

    critical = _critical(obs, spec)
    if critical is not None:
        return critical

    band_verdict = _from_bands(obs, spec) if spec and spec.bands else None
    range_verdict = _from_range(obs, obs.ref) if obs.ref is not None else None

    verdicts = [v for v in (band_verdict, range_verdict) if v is not None]
    if not verdicts:
        if obs.raw.range_note:
            return Finding(observation=obs, tier=Tier.UNKNOWN,
                           reason=f"{obs.raw.range_note}, so it is shown unjudged")
        return Finding(
            observation=obs,
            tier=Tier.UNKNOWN,
            reason=("no reference range was printed for this parameter and we "
                    "have no published range for it, so it is shown unjudged"),
        )

    winner = max(verdicts, key=lambda f: _SEVERITY[f.tier])
    if band_verdict is not None and winner is not band_verdict:
        # The printed range was stricter, so it sets the tier. The guideline's
        # own wording is still useful context and must not be thrown away: a
        # lab targeting LDL below 130 will call 146 high, while the NCEP scale
        # calls it borderline high, and the user is better off seeing both.
        assert spec is not None
        winner = replace(
            winner,
            band_label=band_verdict.band_label,
            reason=(f"{winner.reason}; on the {spec.band_source} scale this is "
                    f"the {band_verdict.band_label} band"),
        )
    return winner


def _critical(obs: Observation, spec: ParamSpec | None) -> Finding | None:
    """Critical values bypass everything else, including the printed range.

    Bounds are inclusive: a potassium of exactly 6.0 mmol/L triggers. When in
    doubt the safety-critical path errs towards triggering.
    """
    if spec is None:
        return None
    v = obs.value
    u = display_unit(obs.unit)
    if spec.critical_low is not None and v <= spec.critical_low:
        return Finding(
            observation=obs, tier=Tier.CRITICAL, direction="low",
            reason=(f"{_num(v)} {u} is at or below the critical low "
                    f"limit of {_num(spec.critical_low)} {u}"),
        )
    if spec.critical_high is not None and v >= spec.critical_high:
        return Finding(
            observation=obs, tier=Tier.CRITICAL, direction="high",
            reason=(f"{_num(v)} {u} is at or above the critical high "
                    f"limit of {_num(spec.critical_high)} {u}"),
        )
    return None


def _from_bands(obs: Observation, spec: ParamSpec) -> Finding:
    band = _band_for(obs.value, spec.bands)
    direction = None
    if band.tier is not Tier.IN_RANGE:
        direction = "low" if spec.lower_is_worse else "high"
    return Finding(
        observation=obs, tier=band.tier, direction=direction,
        band_label=band.label,
        reason=(f"{_num(obs.value)} {display_unit(obs.unit)} falls in the "
                f"{band.label} band ({spec.band_source})"),
    )


def _band_for(value: float, bands: tuple[Band, ...]) -> Band:
    for band in bands:
        if band.upper is None or value < band.upper:
            return band
    return bands[-1]


def _from_range(obs: Observation, ref: RefRange) -> Finding:
    where = ("printed on your report" if ref.source is RangeSource.REPORT
             else "in our reference table")
    u = display_unit(obs.unit)
    if ref.low is not None and obs.value < ref.low:
        return Finding(
            observation=obs, tier=Tier.OUT_OF_RANGE, direction="low",
            reason=(f"{_num(obs.value)} {u} is below the range of "
                    f"{ref.describe(u)} {where}"),
        )
    if ref.high is not None and obs.value > ref.high:
        return Finding(
            observation=obs, tier=Tier.OUT_OF_RANGE, direction="high",
            reason=(f"{_num(obs.value)} {u} is above the range of "
                    f"{ref.describe(u)} {where}"),
        )
    return Finding(
        observation=obs, tier=Tier.IN_RANGE,
        reason=(f"{_num(obs.value)} {u} is within the range of "
                f"{ref.describe(u)} {where}"),
    )


def summarise(findings: list[Finding]) -> dict[str, int]:
    """Count findings by tier, for the header of the results page."""
    counts = {tier.value: 0 for tier in Tier}
    for f in findings:
        counts[f.tier.value] += 1
    return counts
