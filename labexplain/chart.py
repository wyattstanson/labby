"""Geometry for the trend charts. Nothing here decides anything.

The server works out every position and the template writes plain SVG, so a
chart appears without any script, prints, and can be checked by a test. The
script on the page only adds the hover read-out.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .models import _num
from .reference import change_limits
from .trends import Series

WIDTH, HEIGHT = 560, 220
#: A phone gets its own drawing. Shrinking the wide one makes 6-pixel labels.
NARROW = 320
TOP, BOTTOM = 18, 30


@dataclass(frozen=True)
class Tick:
    at: float
    label: str


@dataclass(frozen=True)
class Dot:
    x: float
    y: float
    value: str
    when: str
    tier: str
    colour: str


@dataclass(frozen=True)
class Limit:
    y: float
    label: str
    label_x: float
    label_y: float
    anchor: str


@dataclass(frozen=True)
class Chart:
    dots: tuple[Dot, ...]
    path: str
    y_ticks: tuple[Tick, ...]
    x_ticks: tuple[Tick, ...]
    limits: tuple[Limit, ...]
    band_top: float | None
    band_height: float
    width: int
    left: int
    right: int
    height: int = HEIGHT
    top: int = TOP
    bottom: int = HEIGHT - BOTTOM


def nice_ticks(low: float, high: float, count: int = 4) -> list[float]:
    """Round numbers covering low to high: 1, 2, 2.5 or 5 times a power of ten."""
    if high <= low:
        high = low + (abs(low) or 1.0) * 0.1
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw * 0.999)
    first = math.floor(low / step) * step
    ticks, t = [], first
    while True:
        ticks.append(round(t, 10))
        if t >= high - 1e-9:
            return ticks
        t += step


def _words(point) -> str:
    f = point.finding
    if f.colour == "green":
        return "in range"
    if f.colour == "grey":
        return "not judged"
    if f.colour == "critical":
        return "critical"
    return f.band_label or f.direction or "out of range"


_LABEL_WIDTH = 104


def _place(y: float, below_first: bool, dots, left: float, right: float,
           bottom: float) -> tuple[float, float, str]:
    """Where a limit's label fits without sitting on the line.

    Tries the natural side of the limit at either end, then the other side,
    and takes the first spot the line stays clear of.
    """
    def line_at(x: float) -> float:
        for a, b in zip(dots, dots[1:]):
            if a.x <= x <= b.x and b.x > a.x:
                return a.y + (b.y - a.y) * (x - a.x) / (b.x - a.x)
        return dots[0].y if x < dots[0].x else dots[-1].y

    spots = []
    for below in (below_first, not below_first):
        base = y + 15 if below else y - 6
        if below and base + 4 > bottom:
            continue
        for x, anchor in ((left + 8, "start"), (right - 8, "end")):
            start = x if anchor == "start" else x - _LABEL_WIDTH
            gap = min(abs(line_at(start + _LABEL_WIDTH * i / 8) - (base - 4)) for i in range(9))
            spots.append((gap, (x, round(base, 1), anchor)))
    clear = [spot for gap, spot in spots if gap >= 15]
    return clear[0] if clear else max(spots, key=lambda s: s[0])[1]


def chart(series: Series, width: int = WIDTH) -> Chart:
    left, right = (48, width - 64) if width > 400 else (40, width - 46)
    values = [p.value for p in series.points]
    ref = series.ref
    low, high = min(values), max(values)
    # The axis always has room for the test's ordinary variation. Zoomed in
    # further, an HDL going from 39 to 38 looks like a cliff while the words
    # beside it say nothing happened.
    usual = change_limits(series.code)
    if usual:
        middle = (low + high) / 2
        up, down = usual
        low, high = min(low, middle * (1 + down / 100)), max(high, middle * (1 + up / 100))
    reach = (high - low) or abs(high) * 0.1 or 1.0
    bounds = [b for b in ((ref.low, ref.high) if ref else ()) if b is not None]
    # Show a limit only when it is close enough not to flatten the line.
    near = [b for b in bounds if low - 1.5 * reach <= b <= high + 1.5 * reach]
    ticks = nice_ticks(min([low, *near]), max([high, *near]))
    y0, y1 = ticks[0], ticks[-1]

    top, bottom = TOP, HEIGHT - BOTTOM
    x_left, x_right = left + 14, right - 6

    def ypos(v: float) -> float:
        return round(bottom - (v - y0) / (y1 - y0) * (bottom - top), 1)

    days = [p.when.toordinal() if p.when else None for p in series.points]
    if any(d is None for d in days) or len(set(days)) < len(days):
        days = list(range(len(days)))       # no usable dates: evenly spaced
    span = (days[-1] - days[0]) or 1        # type: ignore[operator]

    def xpos(d: float) -> float:
        return round(x_left + (d - days[0]) / span * (x_right - x_left), 1)  # type: ignore[operator]

    dots = tuple(Dot(
        x=xpos(d), y=ypos(p.value), value=_num(round(p.value, 2)),    # type: ignore[arg-type]
        when=p.when.strftime("%d %b %Y").lstrip("0") if p.when else p.source,
        tier=_words(p), colour=p.finding.colour)
        for d, p in zip(days, series.points))

    # First and last date always; the ones between only where there is room.
    x_ticks: list[Tick] = []
    for i, (dot, p) in enumerate(zip(dots, series.points)):
        label = p.when.strftime("%b %Y") if p.when else f"Report {i + 1}"
        last = i == len(dots) - 1
        if not last and dots[-1].x - dot.x < 74:
            continue
        if x_ticks and dot.x - x_ticks[-1].at < 74:
            continue
        x_ticks.append(Tick(dot.x, label))

    limits = []
    for b in near:
        is_low = ref is not None and b == ref.low
        y = ypos(b)
        x, label_y, anchor = _place(y, is_low, dots, left, right, bottom)
        limits.append(Limit(y, f"{_num(b)} {'lower' if is_low else 'upper'} limit",
                            x, label_y, anchor))

    band_top, band_height = None, 0.0
    if ref is not None and near:
        hi = ypos(min(ref.high, y1)) if ref.high is not None else float(top)
        lo = ypos(max(ref.low, y0)) if ref.low is not None else float(bottom)
        hi, lo = max(hi, float(top)), min(lo, float(bottom))
        if lo > hi:
            band_top, band_height = hi, round(lo - hi, 1)

    return Chart(
        dots=dots, path="M" + " L".join(f"{d.x} {d.y}" for d in dots),
        y_ticks=tuple(Tick(ypos(t), _num(t)) for t in ticks),
        x_ticks=tuple(x_ticks), limits=tuple(limits),
        band_top=band_top, band_height=band_height,
        width=width, left=left, right=right)
