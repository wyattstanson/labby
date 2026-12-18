"""Age, sex and dates from a report's header. Never the name.

Three things depend on these, and nothing else does:

* Adult limits must not be applied to a child.
* Many Indian reports print one range for men and another for women.
* Comparing two reports needs to know which came first.

The patient's name, phone number and address are on the same lines and are
deliberately not read into anything. What is never held cannot leak.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

ADULT_AGE = 18


@dataclass(frozen=True)
class Patient:
    age: float | None = None        # years
    sex: str | None = None          # "male" or "female", as printed
    date: date | None = None        # when the sample was taken, or reported

    @property
    def is_minor(self) -> bool:
        return self.age is not None and self.age < ADULT_AGE


_UNIT = r"(?P<unit>years?|yrs?|y|months?|mths?|mon|days?|d|m)?"
_SEX = r"(?P<sex>female|male|f|m)\b"
_AGE_THEN_SEX = re.compile(
    rf"\b(?:age\s*/?\s*(?:sex|gender)?\s*[:\-]?\s*)?(?P<age>\d{{1,3}})\s*"
    rf"(?P<unit>years?|yrs?|y|months?|mths?|days?)\.?\s*(?:\(s\))?\s*[/,|\-]?\s*{_SEX}",
    re.IGNORECASE)
_LABELLED_BOTH = re.compile(
    rf"\bage\s*/\s*(?:sex|gender)\s*[:\-]?\s*(?P<age>\d{{1,3}})\s*{_UNIT}\.?\s*[/,|\-]?\s*{_SEX}",
    re.IGNORECASE)
_SEX_THEN_AGE = re.compile(
    rf"\b(?:sex|gender)\s*/\s*age\s*[:\-]?\s*{_SEX}\s*[/,|\-]?\s*(?P<age>\d{{1,3}})\s*{_UNIT}",
    re.IGNORECASE)
_AGE = re.compile(rf"\bage\s*[:\-]?\s*(?P<age>\d{{1,3}})\s*{_UNIT}\b", re.IGNORECASE)
_SEX_ONLY = re.compile(rf"\b(?:sex|gender)\s*[:\-]?\s*{_SEX}", re.IGNORECASE)

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun",
     "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}
_DATE = re.compile(
    r"""(?<!\d)(?:
        (?P<y1>\d{4})-(?P<m1>\d{1,2})-(?P<d1>\d{1,2})
      | (?P<d2>\d{1,2})[/\-.](?P<m2>\d{1,2})[/\-.](?P<y2>\d{4}|\d{2})
      | (?P<d3>\d{1,2})[\s\-/]*(?P<mon3>[A-Za-z]{3,9})[\s\-/,]*(?P<y3>\d{4}|\d{2})
      | (?P<mon4>[A-Za-z]{3,9})\s+(?P<d4>\d{1,2}),?\s+(?P<y4>\d{4})
    )(?!\d)""", re.VERBOSE)

#: When the blood was drawn matters most; when the page was printed least.
_WHICH_DATE = (
    (0, re.compile(r"\b(?:collect|collection|drawn|sample\s+date|sampling)", re.I)),
    (1, re.compile(r"\b(?:receiv|accession|regist|booked)", re.I)),
    (2, re.compile(r"\b(?:report|approved|authenticat|released)", re.I)),
    (3, re.compile(r"\bdate\b", re.I)),
)
#: Only the first lines of a page are header. Past that, "Male: 13 - 17" in a
#: reference table would start to look like the patient.
_HEADER_LINES = 30


def _years(age: str, unit: str | None) -> float | None:
    n = float(age)
    u = (unit or "y").lower()
    if u.startswith("d"):
        n /= 365.25
    elif u.startswith("m"):
        n /= 12
    return n if 0 <= n <= 120 else None


def _sex(text: str) -> str:
    return "female" if text.lower().startswith("f") else "male"


def parse_date(text: str, today: date | None = None) -> date | None:
    """First believable date in `text`. Day comes first, as India writes it.

    "03/14/2026" can only be a month-first date, so it is read as one. Dates in
    the future or before 1990 are typing errors, not test dates.
    """
    limit = (today or date.today()) + timedelta(days=1)
    for m in _DATE.finditer(text):
        g = m.groupdict()
        if g["y1"]:
            y, mo, d = int(g["y1"]), int(g["m1"]), int(g["d1"])
        elif g["y2"]:
            y, mo, d = int(g["y2"]), int(g["m2"]), int(g["d2"])
            if mo > 12 >= d:
                mo, d = d, mo
        else:
            name = g["mon3"] or g["mon4"]
            found = _MONTHS.get(name[:3].lower())
            if found is None:
                continue
            mo, d, y = found, int(g["d3"] or g["d4"]), int(g["y3"] or g["y4"])
        if y < 100:
            y += 2000
        try:
            when = date(y, mo, d)
        except ValueError:
            continue
        if date(1990, 1, 1) <= when <= limit:
            return when
    return None


def read_patient(lines: Iterable[str], today: date | None = None) -> Patient:
    """Pick age, sex and the sample date out of a report's header lines."""
    age: float | None = None
    sex: str | None = None
    best: tuple[int, date] | None = None

    for line in list(lines)[:_HEADER_LINES]:
        if age is None or sex is None:
            for pattern in (_LABELLED_BOTH, _SEX_THEN_AGE, _AGE_THEN_SEX):
                m = pattern.search(line)
                if m:
                    age = age if age is not None else _years(m["age"], m["unit"])
                    sex = sex or _sex(m["sex"])
                    break
            else:
                if age is None and (m := _AGE.search(line)):
                    age = _years(m["age"], m["unit"])
                if sex is None and (m := _SEX_ONLY.search(line)):
                    sex = _sex(m["sex"])

        for rank, pattern in _WHICH_DATE:
            if best is not None and best[0] <= rank:
                break
            m = pattern.search(line)
            if m and (when := parse_date(line[m.end():], today)):
                best = (rank, when)
                break

    return Patient(age=age, sex=sex, date=best[1] if best else None)
