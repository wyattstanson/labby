"""Reading parameters, values, units and ranges out of a lab report PDF.

This is the part that is actually hard, and it is deliberately boring: no
model, no heuristics that cannot be explained to a user, and a bias towards
refusing a line rather than guessing at it. A row we skip is visible to the
user as "not read"; a row we misread is a wrong number on a medical page.

Each line is parsed from the right, because that end is the most regular:

    Haemoglobin  11.4  L  g/dL  13.0 - 17.0
    |            |     |  |     \\___ reference range, stripped first
    |            |     |  \\_________ unit, stripped next
    |            |     \\___________ H/L flag, if present
    |            \\_________________ the value: last number remaining
    \\______________________________ whatever is left is the label

A line is only accepted when a value was found and either the label is one we
know or the unit is one we recognise. That is what keeps "Reported: 02/12/2026"
and "Page 1 of 2" out of the results.

Scanned reports are out of scope here. `extract_raw_results` returns an empty
list for a PDF with no text layer, and the caller is expected to tell the user
that rather than pretend the report was empty.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO

import pdfplumber

from .models import Observation, RangeSource, RawResult, RefRange
from .parameters import ParamSpec, lookup, to_canonical
from .units import normalise as normalise_unit

_NUM = r"\d+(?:[.,]\d+)?"

#: A reference range sitting at the end of a line.
_RANGE_END = re.compile(
    rf"""(?:
        (?P<low>{_NUM})\s*(?:-|–|—|to)\s*(?P<high>{_NUM})
      | (?:<|<=|less\s+than|up\s*to)\s*(?P<hi_only>{_NUM})
      | (?:>|>=|greater\s+than|at\s*least)\s*(?P<lo_only>{_NUM})
    )\s*$""",
    re.VERBOSE | re.IGNORECASE,
)

_TRAILING_NUM = re.compile(rf"(?P<value>[<>]?\s*{_NUM})\s*$")
_FLAG = re.compile(r"^(?:h|l|high|low|hi|lo|\*|\+)$", re.IGNORECASE)
_LEADERS = re.compile(r"[\s.…:\-]+$")


def parse_range(text: str) -> tuple[float | None, float | None] | None:
    """Parse a printed reference range. Returns None if it is not one.

    >>> parse_range("13.0 - 17.0")
    (13.0, 17.0)
    >>> parse_range("Up to 130")
    (None, 130.0)
    >>> parse_range("> 40")
    (40.0, None)
    >>> parse_range("see note") is None
    True
    """
    m = _RANGE_END.search(text.strip())
    if m is None:
        return None
    return _bounds(m)


def _bounds(m: re.Match[str]) -> tuple[float | None, float | None]:
    g = m.groupdict()
    if g.get("low") is not None:
        return _f(g["low"]), _f(g["high"])
    if g.get("hi_only") is not None:
        return None, _f(g["hi_only"])
    return _f(g["lo_only"]), None


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_line(text: str, page: int = 1,
               bbox: tuple[float, float, float, float] | None = None
               ) -> RawResult | None:
    """Parse one line of a report into a RawResult, or None if it is not a row."""
    line = text.strip()
    if not line:
        return None

    rest = line
    range_text = ""
    m = _RANGE_END.search(rest)
    if m is not None:
        range_text = rest[m.start():].strip()
        rest = rest[:m.start()].rstrip()

    # Unit: the last whitespace-delimited token, if we recognise it as one.
    unit_text = ""
    parts = rest.split()
    if parts and normalise_unit(parts[-1]) not in (None, ""):
        unit_text = parts[-1]
        rest = rest[: rest.rfind(unit_text)].rstrip()
        parts = rest.split()

    # An H/L flag column sits between the value and the unit on many reports.
    if parts and _FLAG.match(parts[-1]):
        rest = rest[: rest.rfind(parts[-1])].rstrip()

    vm = _TRAILING_NUM.search(rest)
    if vm is None:
        return None
    value_text = vm.group("value").strip()
    label = _LEADERS.sub("", rest[: vm.start()]).strip()
    if not label:
        return None

    known_label = lookup(label) is not None
    known_unit = unit_text != "" and normalise_unit(unit_text) is not None
    if not (known_label or (known_unit and range_text)):
        return None

    return RawResult(label=label, value_text=value_text, unit_text=unit_text,
                     range_text=range_text, page=page, bbox=bbox)


def _open(source: str | Path | BinaryIO):
    """Open a PDF from a path or an in-memory stream.

    Uploads are held in memory and never written to disk, so the web layer
    hands us a stream. There is nothing to delete afterwards because there is
    nothing on disk to begin with.
    """
    if isinstance(source, (str, Path)):
        return pdfplumber.open(str(source))
    source.seek(0)
    return pdfplumber.open(source)


def extract_raw_results(pdf_path: str | Path | BinaryIO) -> list[RawResult]:
    """Pull every result row out of a text-layer PDF.

    Returns an empty list for a scanned report. The caller must treat that as
    "could not read this file", never as "this report had no results".
    """
    rows: list[RawResult] = []
    with _open(pdf_path) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            for line in page.extract_text_lines():
                bbox = (line["x0"], line["top"], line["x1"], line["bottom"])
                row = parse_line(line["text"], page_no, bbox)
                if row is not None:
                    rows.append(row)
    return rows


def has_text_layer(pdf_path: str | Path | BinaryIO) -> bool:
    """True when the PDF carries real text, False when it is page images."""
    with _open(pdf_path) as pdf:
        for page in pdf.pages[:3]:
            if (page.extract_text() or "").strip():
                return True
    return False


def to_observation(raw: RawResult) -> tuple[Observation | None, str | None]:
    """Map a RawResult onto a known parameter in canonical units.

    Returns (observation, None) on success, or (None, reason) when the row
    cannot be judged. The reason is shown to the user beside the raw row, so
    nothing silently disappears from their report.
    """
    spec: ParamSpec | None = lookup(raw.label)
    if spec is None:
        return None, "not in our parameter list yet"

    try:
        value = _f(raw.value_text.lstrip("<> "))
    except ValueError:
        return None, f"could not read the value {raw.value_text!r}"

    unit_token = normalise_unit(raw.unit_text) if raw.unit_text else None
    canonical = to_canonical(spec, value, unit_token)
    if canonical is None:
        if raw.unit_text:
            return None, f"unit {raw.unit_text!r} is not one we recognise for this test"
        return None, "no unit was printed, so the value cannot be judged safely"

    ref = _reference(raw, spec)
    return Observation(code=spec.code, display=spec.display, panel=spec.panel,
                       value=canonical, unit=spec.unit, ref=ref, raw=raw), None


def _reference(raw: RawResult, spec: ParamSpec) -> RefRange | None:
    """The range printed on the report wins; ours is only a fallback."""
    if raw.range_text:
        bounds = parse_range(raw.range_text)
        if bounds is not None:
            low, high = bounds
            unit_token = normalise_unit(raw.unit_text) if raw.unit_text else None
            low = to_canonical(spec, low, unit_token) if low is not None else None
            high = to_canonical(spec, high, unit_token) if high is not None else None
            if (low, high) != (None, None):
                return RefRange(low, high, RangeSource.REPORT)
    if (spec.fallback_low, spec.fallback_high) != (None, None):
        return RefRange(spec.fallback_low, spec.fallback_high, RangeSource.BUILTIN)
    return None
