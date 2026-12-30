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

Labs shuffle those columns, so the same steps also accept the unit after the
range, the unit before the value, a method name in any gap, and a range with
a word in front of it. That last one is a trap: in "Deficient: < 20" the range
is not the normal range, and treating it as one would call a deficiency fine.
A labelled range is only believed when the label means "normal".

A line is only accepted when a value was found and either the label is one we
know or the unit is one we recognise. That is what keeps "Reported: 02/12/2026"
and "Page 1 of 2" out of the results. A line that names a known test but still
cannot be read is handed back separately, so the user hears about it.

A scanned report has no text layer. `read_pdf` says so, and the caller must not
pretend the report was empty. The website reads scans with OCR in the visitor's
browser and sends the lines back to `read_lines`, the same rules as here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from .models import Observation, RangeSource, RawResult, RefRange
from .parameters import (BY_CODE, OTHER, SIBLING, ParamSpec, is_method, lookup,
                         to_canonical)
from .patient import Patient, read_patient
from .reference import is_plausible, range_fits_unit
from .units import normalise as normalise_unit

#: A report longer than this is not a lab report, and parsing is not free.
MAX_PAGES = 40

# Grouped digits first: "1,50,000" and "7,200" before "1,1".
_NUM = r"(?:\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)"
_UPTO = r"(?:<=|≤|<|less\s+than|below|under|up\s*to)"
_FROM = r"(?:>=|≥|>|greater\s+than|more\s+than|above|over|at\s*least)"

#: A reference range sitting at the end of a line.
_RANGE_END = re.compile(
    rf"""[\[(]?\s*(?:
        (?<![\d.,/\-])(?P<low>{_NUM})\s*(?:-|–|—|to)\s*(?P<high>{_NUM})
      | {_UPTO}\s*(?P<hi_only>{_NUM})
      | {_FROM}\s*(?P<lo_only>{_NUM})
    )\s*[\])]?\s*[,;|]?\s*$""",
    re.VERBOSE | re.IGNORECASE,
)

# The number must start a word. Without that, an empty value column in
# "Vitamin B12 pg/mL 211 - 911" reads as a result of 12.
_TRAILING_NUM = re.compile(
    rf"(?:^|(?<=[\s:=(…])|(?<=\.\.))(?P<value>[<>≤≥]?\s*{_NUM})"
    rf"\s*(?:[HL*]|[(\[][HL][)\]])?$")
_FLAG = re.compile(
    r"^[(\[]?(?:h{1,2}|l{1,2}|high|low|hi|lo|abnormal|normal|\*+|\+|↑|↓|▲|▼)[)\]]?\*?$",
    re.IGNORECASE)
_LEADERS = re.compile(r"[\s.…:\-=|]+$")
_WORD = re.compile(r"^[(\[]?[A-Za-z][A-Za-z\-/'.&]*[)\]]?[:=,]?$|^[:=\-–|]$")

#: Words in front of a range that mean "this is the normal one".
_NORMAL = frozenset("""
    normal range reference ref interval biological bio non-diabetic nondiabetic
    desirable optimal sufficient sufficiency adequate acceptable adult adults
    healthy expected value values non diabetic limits standard level
""".split())
_MALE = re.compile(r"^(?:m|males?|men|man)$")
_FEMALE = re.compile(r"^(?:f|females?|women|woman)$")

#: A line that starts like this is a header or an interpretation table, even
#: when it carries a number, a unit and a range.
_NOT_A_TEST = re.compile(
    r"""^(?:normal|desirable|optimal|near|borderline|high|low|very|deficien|
    insufficien|sufficien|toxic|pre-?\s?diabet|diabet|non-?\s?diabet|impaired|
    good|fair|poor|target|goal|risk|male|female|men|women|adult|child|infant|
    newborn|pregnan|trimester|first|second|third|reference|ref\b|note|method|
    page|age|date|time|sample|specimen|collect|regist|report|receiv|print|
    patient|doctor|dr\b|bill|invoice|amount|mrp|price|phone|tel|mobile|
    interpretation|comment|remark|stage|category|grade|g[1-5]\b)""",
    re.VERBOSE | re.IGNORECASE)


class PasswordNeeded(Exception):
    """The PDF is locked. `wrong` is True when a password was tried."""

    def __init__(self, wrong: bool = False) -> None:
        super().__init__("wrong password" if wrong else "password needed")
        self.wrong = wrong


class DamagedPdf(Exception):
    """The file starts like a PDF but cannot be opened as one."""


@dataclass
class Extracted:
    """Everything one pass over the PDF produced."""

    rows: list[RawResult] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    patient: Patient = field(default_factory=Patient)
    has_text: bool = False
    pages: int = 0
    #: Which input line each row, and each unread line, came from.
    row_lines: list[int] = field(default_factory=list)
    unread_lines: list[int] = field(default_factory=list)
    #: With no rows read, what kind of report it seems to be, if that is clear.
    looks_like: str | None = None


#: (page, text, (x0, top, x1, bottom)) for one line of a page.
Line = tuple[int, str, tuple[float, float, float, float]]


# ------------------------------------------------------------------ numbers


def parse_number(text: str, decimal_comma: bool = False) -> float | None:
    """Read a printed number, or None when its commas cannot be explained.

    Commas are accepted as Indian ("1,50,000") or Western ("150,000") digit
    grouping. "1,1" is neither. It is only read as one point one when the rest
    of the row proves this lab writes decimals with a comma.

    >>> parse_number("1,50,000")
    150000.0
    >>> parse_number("1,1") is None
    True
    >>> parse_number("1,1", decimal_comma=True)
    1.1
    """
    t = text.strip().lstrip("<>=≤≥ ").replace(" ", "")
    if re.fullmatch(r"\d+(?:\.\d+)?", t):
        return float(t)
    if decimal_comma and re.fullmatch(r"\d+,\d+", t):
        return float(t.replace(",", "."))
    grouped = re.fullmatch(
        r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?|[1-9]\d?(?:,\d{2})+,\d{3}(?:\.\d+)?", t)
    return float(t.replace(",", "")) if grouped else None


def _uses_decimal_comma(*texts: str) -> bool:
    """Does this row write decimals with commas, beyond reasonable doubt?

    Every number in the row has to agree, and at least one range bound has to
    be impossible as digit grouping. One odd value on its own proves nothing.
    """
    if any("." in t for t in texts):
        return False
    tokens = [n for t in texts[1:] for n in re.findall(r"\d+(?:,\d+)*", t)]
    return any(re.fullmatch(r"\d+,\d{1,2}|0,\d+", t) for t in tokens)


def parse_range(text: str, decimal_comma: bool = False
                ) -> tuple[float | None, float | None] | None:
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
    printed = {k: v for k, v in m.groupdict().items() if v is not None}
    bounds = {k: parse_number(v, decimal_comma) for k, v in printed.items()}
    if any(v is None for v in bounds.values()):
        return None
    if "low" in bounds:
        low, high = bounds["low"], bounds["high"]
        return None if low > high else (low, high)      # type: ignore[operator]
    return bounds.get("lo_only"), bounds.get("hi_only")


# -------------------------------------------------------------------- lines


def _peel_unit(text: str) -> tuple[str, str]:
    """Take a unit off the end. "mL/min/1.73 m²" and "mm 1st hr" are several
    words, so the longest run that is a unit wins."""
    parts = text.split()
    for size in range(min(4, len(parts)), 0, -1):
        candidate = " ".join(parts[-size:])
        bare = candidate.strip("()[],;")
        if bare.lower() in ("ratio", "index"):
            return " ".join(parts[:-size]), bare
        if normalise_unit(bare) not in (None, ""):
            return " ".join(parts[:-size]), bare
    return text, ""


def _peel_flag(text: str) -> str:
    parts = text.split()
    while parts and _FLAG.match(parts[-1]):
        parts.pop()
    return " ".join(parts)


def _peel_methods(text: str) -> str:
    parts = text.split()
    while len(parts) > 1 and is_method(parts[-1]):
        parts.pop()
    return " ".join(parts)


def _peel_words(text: str) -> tuple[str, str]:
    """Take up to four plain words off the end, stopping at a unit or flag."""
    parts, taken = text.split(), []
    while parts and len(taken) < 4:
        word = parts[-1]
        bare = word.strip("()[]:=,")
        if not _WORD.match(word) or (len(bare) == 1 and _FLAG.match(bare)):
            break
        if _peel_unit(" ".join(parts))[1]:
            break
        taken.insert(0, parts.pop())
    return " ".join(parts), " ".join(taken)


def _words(label: str) -> list[str]:
    return [w for w in re.split(r"[\s:=,()\[\]|]+", label.lower()) if w not in ("", "-", "–")]


def _split_ranges(text: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Strip every range from the end of a line, with the word before each.

    Returns what is left, any unit that followed the range, and the pairs in
    printed order.
    """
    rest = _peel_flag(_peel_methods(text))
    unit_after = ""
    if not _RANGE_END.search(rest):
        shorter, unit = _peel_unit(rest)
        if unit and _RANGE_END.search(shorter):
            rest, unit_after = shorter, unit
        else:
            shorter, _ = _peel_words(rest)      # an unknown analyser's name
            if shorter != rest and _RANGE_END.search(shorter):
                rest = shorter

    pairs: list[tuple[str, str]] = []
    while (m := _RANGE_END.search(rest)) is not None:
        printed = rest[m.start():].strip(" ,;|")
        before = rest[: m.start()].rstrip()
        before, label = _peel_words(before)
        if not before:      # the words were the test's name, not the range's
            before, label = label, ""
        pairs.insert(0, (label, printed))
        rest = before
        inner, unit = _peel_unit(rest)      # "30 - 100 ng/mL Deficient: < 20 ng/mL"
        if unit and pairs and _RANGE_END.search(inner):
            rest = inner
    return rest, unit_after, pairs


def _choose_range(pairs: list[tuple[str, str]], sex: str | None
                  ) -> tuple[str, str]:
    """Pick the normal range out of what was printed, or say why not."""
    if not pairs:
        return "", ""

    by_sex: dict[str, str] = {}
    normal: list[str] = []
    other: list[str] = []
    for label, printed in pairs:
        words = _words(label)
        if any(_MALE.match(w) for w in words):
            by_sex["male"] = printed
        elif any(_FEMALE.match(w) for w in words):
            by_sex["female"] = printed
        elif not words or is_method(" ".join(words)) or all(w in _NORMAL for w in words):
            normal.append(printed)
        else:
            other.append(label.strip(" :=-"))

    if by_sex:
        if sex in by_sex:
            return by_sex[sex], ""
        return "", ("your report prints different ranges for men and women, and "
                    "we could not tell which one applies")
    if len(set(normal)) == 1:
        return normal[0], ""
    if normal:
        return "", "more than one range is printed on this line"
    return "", (f"the only range on this line is labelled \"{other[0]}\", so it "
                f"is not the normal range")


def parse_line(text: str, page: int = 1,
               bbox: tuple[float, float, float, float] | None = None,
               sex: str | None = None) -> RawResult | None:
    """Parse one line of a report into a RawResult, or None if it is not a row."""
    line = " ".join(text.split())
    if not line:
        return None

    rest, unit_text, pairs = _split_ranges(line)
    range_text, range_note = _choose_range(pairs, sex)

    def take(s: str) -> tuple[str, str, str] | None:
        """(label, value, unit) from what is left of the range."""
        unit = unit_text
        s = _peel_methods(s)
        if not unit:
            s, unit = _peel_unit(s)
        s = _peel_flag(s)
        if not unit:
            s, unit = _peel_unit(s)
        s = _peel_methods(s)
        m = _TRAILING_NUM.search(s)
        if m is None:
            return None
        before = s[: m.start()].strip()
        if not unit:                    # "Haemoglobin g/dL 11.4"
            before, unit = _peel_unit(before)
        return before, m["value"].strip(), unit

    got = take(rest)
    if got is None and len(pairs) == 1 and not pairs[0][0]:
        # "CRP < 5.0 mg/L": the only number is the result, not a range.
        before, unit = _peel_unit(rest)
        if lookup(_LEADERS.sub("", before)) and range_text.startswith(("<", ">")):
            got, range_text = (before, range_text, unit or unit_text), ""
    if got is None:
        return None
    label, value_text, unit = got

    label = _LEADERS.sub("", label).strip(" |*")
    if lookup(label) is None and lookup(_peel_flag(label)) is not None:
        label = _peel_flag(label)
    if not label:
        return None

    if not unit and pairs and pairs[0][0]:
        # The word between the value and the range was probably the unit. Keep
        # it, so the user is told which unit we did not recognise.
        unit, range_text, range_note = pairs[0][0], pairs[0][1], ""

    known_unit = unit != "" and normalise_unit(unit) is not None
    if lookup(label) is None:
        looks_like_a_test = (len(re.findall(r"[A-Za-z]", label)) >= 2
                             and len(label.split()) <= 8
                             and not _NOT_A_TEST.match(label))
        if not (known_unit and range_text and looks_like_a_test):
            return None

    return RawResult(label=label, value_text=value_text, unit_text=unit,
                     range_text=range_text, page=page, bbox=bbox,
                     range_note=range_note)


def near_miss(text: str) -> str | None:
    """Name the known test on a line `parse_line` could not read, if any.

    Only a line that looks like a row counts: a test name, then a number close
    behind it. Sentences that merely mention haemoglobin do not.
    """
    words = " ".join(text.split()).split(" ")
    if not 2 <= len(words) <= 16 or text.rstrip().endswith("."):
        return None
    for size in range(min(6, len(words) - 1), 0, -1):
        name = " ".join(words[:size]).rstrip(" .:-")
        if len(name) < 3 or lookup(name) is None:
            continue
        following = words[size: size + 2]
        if any(re.match(r"[<>]?\d", w) for w in following):
            return name
        return None
    return None


# -------------------------------------------------------------------- files


def _open(source: str | Path | BinaryIO, password: str | None = None):
    """Open a PDF from a path or an in-memory stream.

    Uploads are held in memory and never written to disk, so the web layer
    hands us a stream. There is nothing to delete afterwards because there is
    nothing on disk to begin with.
    """
    target: str | BinaryIO
    if isinstance(source, (str, Path)):
        target = str(source)
    else:
        source.seek(0)
        target = source
    try:
        return pdfplumber.open(target, password=password or "")
    except Exception as exc:        # pdfminer raises a dozen unrelated types
        if _is_password_error(exc):
            raise PasswordNeeded(wrong=bool(password)) from exc
        raise DamagedPdf(str(exc)) from exc


def _is_password_error(exc: BaseException) -> bool:
    chain = [exc, exc.__cause__, exc.__context__, *exc.args]
    return any(isinstance(e, PDFPasswordIncorrect) for e in chain)


def read_pdf(source: str | Path | BinaryIO, password: str | None = None,
             sex: str | None = None) -> Extracted:
    """Read one report in a single pass.

    Raises `PasswordNeeded` or `DamagedPdf`. A scanned report comes back with
    `has_text` False and no rows, which the caller must treat as "could not
    read this file", never as "this report had no results".
    """
    lines: list[Line] = []
    with _open(source, password) as pdf:
        try:
            pages = len(pdf.pages)
            for page_no, page in enumerate(pdf.pages[:MAX_PAGES], start=1):
                for line in page.extract_text_lines():
                    box = (line["x0"], line["top"], line["x1"], line["bottom"])
                    lines.append((page_no, line["text"], box))
                page.close()        # drop the parsed page, long files add up
        except Exception as exc:
            if _is_password_error(exc):
                raise PasswordNeeded(wrong=bool(password)) from exc
            raise DamagedPdf(str(exc)) from exc
    out = read_lines(lines, sex=sex)
    out.pages = pages
    return out


def read_lines(lines: list[Line], sex: str | None = None) -> Extracted:
    """Rows, unread lines and the patient from lines already taken off a page.

    The PDF's own text layer and OCR of a scan both end up here, so a scanned
    row is held to exactly the same rules as a printed one.
    """
    out = Extracted()
    out.has_text = any(text.strip() for _, text, _ in lines)
    out.patient = read_patient([text for _, text, _ in lines])
    for index, (page_no, text, box) in enumerate(lines):
        row = parse_line(text, page_no, box, sex=sex or out.patient.sex)
        if row is not None:
            out.rows.append(row)
            out.row_lines.append(index)
        elif near_miss(text):
            out.unread.append(" ".join(text.split()))
            out.unread_lines.append(index)
    if not out.rows:
        out.looks_like = looks_like([text for _, text, _ in lines])
    return out


# Stain, culture and TB-test words. Their results are written in words
# ("Negative", "No growth"), which no range can judge.
_MICROBIOLOGY = re.compile(
    r"\b(?:microbiology|cultures?|gram stain|afb|acid[- ]fast|koh|fung(?:al|us|i)|"
    r"sensitivity|susceptibility|isolated|no growth|organisms?|bacilli|mtb|xpert|"
    r"smears?)\b", re.IGNORECASE)


def looks_like(lines: list[str]) -> str | None:
    """Name the kind of report when no row could be read, so the reader is
    told why instead of being shown an empty page.

    Only "microbiology" so far, and only on two different stain or culture
    words: one stray "culture" in a letter is not enough.
    """
    words = {m.group(0).lower().rstrip("s") for text in lines
             for m in _MICROBIOLOGY.finditer(text)}
    return "microbiology" if len(words) >= 2 else None


def extract_raw_results(pdf_path: str | Path | BinaryIO) -> list[RawResult]:
    """Pull every result row out of a text-layer PDF."""
    return read_pdf(pdf_path).rows


def has_text_layer(pdf_path: str | Path | BinaryIO) -> bool:
    """True when the PDF carries real text, False when it is page images."""
    return read_pdf(pdf_path).has_text


# ------------------------------------------------------------------ mapping


def to_observation(raw: RawResult) -> tuple[Observation | None, str | None]:
    """Map a RawResult onto a known parameter in canonical units.

    Returns (observation, None) on success, or (None, reason) when the row
    cannot be judged. The reason is shown to the user beside the raw row, so
    nothing silently disappears from their report.
    """
    comma = _uses_decimal_comma(raw.value_text, raw.range_text)
    value = parse_number(raw.value_text, comma)
    if value is None:
        if "," in raw.value_text:
            return None, (f"the comma in \"{raw.value_text}\" could be a decimal "
                          f"point or a typing error, so we will not guess")
        return None, f"could not read the value \"{raw.value_text}\""

    spec: ParamSpec | None = lookup(raw.label)
    unit_token = normalise_unit(raw.unit_text) if raw.unit_text else None
    if spec is None:
        return _unlisted(raw, value, unit_token, comma)

    if to_canonical(spec, value, unit_token) is None and spec.code in SIBLING:
        # "Neutrophils 5.2 10^3/uL" is the count, not the percentage.
        sibling = BY_CODE[SIBLING[spec.code]]
        if to_canonical(sibling, value, unit_token) is not None:
            spec = sibling

    canonical = to_canonical(spec, value, unit_token)
    if canonical is None:
        if raw.unit_text:
            return None, f"unit \"{raw.unit_text}\" is not one we recognise for this test"
        return None, "no unit was printed, so the value cannot be judged safely"

    printed = parse_range(raw.range_text, comma) if raw.range_text else None
    if printed is not None:
        low, high = (to_canonical(spec, b, unit_token) if b is not None else None
                     for b in printed)
        if not range_fits_unit(spec.code, low, high):
            return None, (f"the unit \"{raw.unit_text}\" and the range "
                          f"\"{raw.range_text}\" do not fit together, so one of them "
                          f"is probably a misprint. Please check this one with your lab")
    if not is_plausible(spec.code, canonical):
        return None, (f"\"{raw.value_text} {raw.unit_text}\" is not a possible result for "
                      f"this test, so a digit or a decimal point was probably lost. "
                      f"Please check it against the report itself")

    ref = _reference(spec, printed, unit_token, raw.range_note)
    return Observation(code=spec.code, display=spec.display, panel=spec.panel,
                       value=canonical, unit=spec.unit, ref=ref, raw=raw), None


def _unlisted(raw: RawResult, value: float, unit_token: str | None, comma: bool
              ) -> tuple[Observation | None, str | None]:
    """A test outside our table, judged only against the lab's own range.

    No unit conversion, no critical limit and no explanation, because we know
    nothing about it. Whether it sits inside the range printed beside it is
    still plain arithmetic, and more use to someone than a blank.
    """
    printed = parse_range(raw.range_text, comma) if raw.range_text else None
    if printed is None or unit_token is None:
        return None, "not in our parameter list yet"
    code = "other:" + "-".join(re.findall(r"[a-z0-9]+", raw.label.lower()))
    return Observation(code=code, display=raw.label, panel=OTHER, value=value,
                       unit=unit_token, raw=raw,
                       ref=RefRange(*printed, RangeSource.REPORT)), None


def _reference(spec: ParamSpec, printed: tuple[float | None, float | None] | None,
               unit_token: str | None, note: str) -> RefRange | None:
    """The range printed on the report wins; ours is only a fallback.

    When a range was printed but could not be used, ours does not step in: the
    lab said something about this value that we failed to understand, and
    covering that up with a generic number would hide it.
    """
    if printed is not None:
        low, high = (to_canonical(spec, b, unit_token) if b is not None else None
                     for b in printed)
        return RefRange(low, high, RangeSource.REPORT)
    if note:
        return None
    if (spec.fallback_low, spec.fallback_high) != (None, None):
        return RefRange(spec.fallback_low, spec.fallback_high, RangeSource.BUILTIN)
    return None
