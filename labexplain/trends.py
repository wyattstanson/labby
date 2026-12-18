"""The same test on different dates: is the change real?

Plotting results over time is the most asked-for feature in the reviews and
threads this project read, and the easiest one to get wrong. Every test moves
by itself. A cholesterol of 190 and then 205 looks like a rise, and is well
within what one healthy person does from week to week.

So a change is compared with the reference change value before it is called a
change. Where the day-to-day variation of a test is not published, the page
says that instead of guessing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Sequence

from .models import Finding, RefRange, Tier, _num
from .pipeline import Report
from .reference import change_limits
from .units import display as display_unit


@dataclass(frozen=True)
class Point:
    finding: Finding
    when: date | None
    source: str

    @property
    def value(self) -> float:
        return self.finding.value


@dataclass(frozen=True)
class Series:
    code: str
    name: str
    unit: str
    panel: str
    points: tuple[Point, ...]
    #: Percent change behind the verdict, None if it starts at zero. Between the
    #: last two results, or first to last when only the whole run adds up.
    change: float | None
    #: "more", "normal" or "unknown": is it beyond usual variation?
    verdict: str
    text: str
    #: The latest printed range, and whether every report printed the same one.
    ref: RefRange | None
    same_ref: bool

    @property
    def latest(self) -> Point:
        return self.points[-1]


@dataclass
class Comparison:
    reports: list[Report]
    series: list[Series] = field(default_factory=list)
    once: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dated: bool = True

    @property
    def moved(self) -> list[Series]:
        return [s for s in self.series if s.verdict == "more"]

    @property
    def critical(self) -> list[str]:
        """Tests whose most recent result is critical, on whichever report."""
        latest = {f.code: f for r in self.reports for f in r.findings}
        return [f.display for f in latest.values() if f.is_critical]


def _born(report: Report) -> float | None:
    p = report.patient
    if p.age is None or p.date is None:
        return None
    return p.date.year + p.date.timetuple().tm_yday / 366 - p.age


def _warnings(reports: Sequence[Report], dated: bool) -> list[str]:
    out = []
    sexes = {r.patient.sex for r in reports if r.patient.sex}
    births = [b for b in map(_born, reports) if b is not None]
    # A printed age is whole years and may be a birthday out of date.
    if len(sexes) > 1 or (births and max(births) - min(births) > 2.1):
        out.append("The age or sex printed on these reports does not match, so they "
                   "may belong to different people. Check before comparing them.")
    if not dated:
        out.append("At least one report has no date we could read, so they are shown "
                   "in the order you chose them.")
    dates = [r.patient.date for r in reports if r.patient.date]
    if len(set(dates)) < len(dates):
        out.append("Two of these reports carry the same date. If one is a copy of the "
                   "other, the change between them means nothing.")
    if any(r.patient.is_minor for r in reports):
        out.append("At least one report is for someone under 18. Children's values "
                   "change as they grow, so the variation limits here do not apply.")
    return out


def _side(point: Point) -> str:
    tier, direction = point.finding.tier, point.finding.direction
    if tier is Tier.UNKNOWN:
        return "unknown"
    return "in" if tier is Tier.IN_RANGE else (direction or "unknown")


def _versus_range(before: Point, after: Point) -> str:
    a, b = _side(before), _side(after)
    if "unknown" in (a, b):
        return ""
    if b == "in":
        return "It is still in range." if a == "in" else "It is now back in range."
    place = "below" if b == "low" else "above"
    if a == "in":
        return f"It has moved {place} the range or target."
    if a != b:
        return f"It has gone from one side of the range to the other, and is now {place} it."
    return f"It is still {place} the range or target."


def _describe(code: str, points: Sequence[Point], unit: str, minor: bool
              ) -> tuple[float | None, str, str]:
    before, after = points[-2], points[-1]
    u = f" {unit}" if unit else ""
    moved = (f"From {_num(round(before.value, 2))} to {_num(round(after.value, 2))}{u}")
    if before.value == 0:
        return None, "unknown", f"{moved}. {_versus_range(before, after)}".strip()

    change = (after.value - before.value) / before.value * 100
    limits = None if minor else change_limits(code)
    amount = f"{abs(change):.0f}%" if abs(change) >= 1 else "less than 1%"
    heading = "no change" if change == 0 else f"{'up' if change > 0 else 'down'} {amount}"

    if limits is None:
        verdict, sense = "unknown", (
            "We have no published figure for how much this test varies on its own, so "
            "we cannot say whether that is a real change.")
    else:
        edge = limits.up if change >= 0 else limits.down
        usual = f"{abs(edge):.0f}%"
        if (change > limits.up) or (change < limits.down):
            verdict, sense = "more", (
                f"That is more than this test usually moves on its own, which is up to "
                f"about {usual} in that direction.")
        else:
            verdict, sense = "normal", (
                f"That is within ordinary variation. This test can move by about "
                f"{usual} in that direction with nothing changed.")
    if change == 0 and verdict == "normal":
        text = f"{_num(round(after.value, 2))}{u} both times, no change."
    else:
        text = f"{moved}, {heading}. {sense}"

    # Small steps in one direction add up. Three results that each moved "within
    # ordinary variation" can still be a real drift from first to last.
    first = points[0]
    if len(points) > 2 and limits is not None and verdict == "normal" and first.value > 0:
        overall = (after.value - first.value) / first.value * 100
        if overall > limits.up or overall < limits.down:
            verdict = "more"
            text = (f"{moved} since the last report, which on its own is within ordinary "
                    f"variation. Across all {len(points)} reports it went from "
                    f"{_num(round(first.value, 2))} to {_num(round(after.value, 2))}{u}, "
                    f"{'up' if overall > 0 else 'down'} {abs(overall):.0f}%, and that is "
                    f"more than this test usually moves on its own.")
            change = overall
    return change, verdict, f"{text} {_versus_range(before, after)}".strip()


def compare(reports: Sequence[Report]) -> Comparison:
    """Line up two or more reports, oldest first."""
    dated = all(r.patient.date is not None for r in reports)
    ordered = (sorted(reports, key=lambda r: r.patient.date)    # type: ignore[arg-type,return-value]
               if dated else list(reports))
    out = Comparison(reports=ordered, dated=dated,
                     warnings=_warnings(ordered, dated))
    minor = any(r.patient.is_minor for r in ordered)

    codes: dict[str, list[Point]] = {}
    for report in ordered:
        for f in report.findings:
            codes.setdefault(f.code, []).append(
                Point(f, report.patient.date, report.source))

    for code, points in codes.items():
        # An unlisted test has no canonical unit, so different printed units
        # cannot be lined up.
        if len(points) < 2 or len({p.finding.unit for p in points}) > 1:
            out.once.append(points[-1].finding.display)
            continue
        last = points[-1].finding
        unit = display_unit(last.unit)
        change, verdict, text = _describe(code, points, unit, minor)
        refs = [p.finding.observation.ref for p in points]
        out.series.append(Series(
            code=code, name=last.display, unit=unit, panel=last.observation.panel,
            points=tuple(points), change=change, verdict=verdict, text=text,
            ref=refs[-1],
            same_ref=len({(r.low, r.high) if r else None for r in refs}) == 1))

    rank = {"more": 0, "unknown": 1, "normal": 2}
    out.series.sort(key=lambda s: rank[s.verdict])      # stable: keeps report order
    return out


#: A change between two different laboratories includes their disagreement too.
DIFFERENT_LABS = (
    "These limits assume the same laboratory did both tests. If they came from "
    "different labs, a change has to be larger than shown here before it means "
    "anything.")
