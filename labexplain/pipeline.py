"""One call from a PDF to a finished, explained report.

    report = analyse("report.pdf")

Everything upstream of the explainer is deterministic, so the same file always
produces the same findings. Nothing read from the page is silently discarded:
a row we cannot map, cannot convert or cannot judge appears in `skipped` with
the reason, a line that names a known test but could not be read appears in
`unread`, and the UI shows both.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import BinaryIO, Sequence

from .checks import Check, run_checks
from .classify import classify, summarise
from .derived import Derived, derive, egfr_needs
from .explain import Explainer, Explanation, TemplateExplainer
from .extract import (MAX_PAGES, DamagedPdf, PasswordNeeded, read_pdf,
                      to_observation)
from .models import Finding, RawResult, Tier
from .nuance import chance_note
from .parameters import OTHER, SPECS
from .patient import Patient
from .patterns import Pattern, find_patterns

__all__ = ["DamagedPdf", "PasswordNeeded", "Question", "Report",
           "UnreadableReport",
           "analyse", "build_report"]

#: Panels in the order a report should present them. Tests outside the table
#: come last, because nothing can be explained about them.
_PANEL_ORDER = {name: i for i, name in enumerate(
    [*dict.fromkeys(spec.panel for spec in SPECS), OTHER])}

_MINOR_REASON = ("adult limits do not apply to a child or teenager, so this is "
                 "shown unjudged")


class UnreadableReport(Exception):
    """The file carries no text layer. The website reads it with OCR in the
    browser; everything else has to refuse it."""


_READING_ORDER = {Tier.CRITICAL: 0, Tier.OUT_OF_RANGE: 1, Tier.BORDERLINE: 2,
                  Tier.UNKNOWN: 3, Tier.IN_RANGE: 4}


@dataclass(frozen=True)
class Question:
    about: str
    text: str


@dataclass
class Report:
    source: str
    findings: list[Finding] = field(default_factory=list)
    skipped: list[tuple[RawResult, str]] = field(default_factory=list)
    explanation: Explanation | None = None
    rows_read: int = 0
    rows: list[RawResult] = field(default_factory=list)
    #: Lines that name a test we know but could not be parsed.
    unread: list[str] = field(default_factory=list)
    patient: Patient = field(default_factory=Patient)
    pages: int = 0
    checks: list[Check] = field(default_factory=list)
    derived: list[Derived] = field(default_factory=list)
    patterns: list[Pattern] = field(default_factory=list)
    chance: str | None = None
    #: eGFR could be worked out if the reader told us their age and sex.
    wants_age_and_sex: bool = False
    #: With no rows read, what kind of report it seems to be ("microbiology").
    looks_like: str | None = None

    @property
    def counts(self) -> dict[str, int]:
        return summarise(self.findings)

    @property
    def has_critical(self) -> bool:
        return any(f.is_critical for f in self.findings)

    @property
    def flagged(self) -> list[Finding]:
        return [f for f in self.findings if f.tier in
                (Tier.BORDERLINE, Tier.OUT_OF_RANGE, Tier.CRITICAL)]

    @property
    def failed_checks(self) -> list[Check]:
        return [c for c in self.checks if not c.ok]

    @property
    def truncated(self) -> bool:
        return self.pages > MAX_PAGES

    @property
    def questions(self) -> list[Question]:
        """What to ask a doctor: the patterns first, then what they leave out."""
        if self.explanation is None or self.patient.is_minor:
            return []
        covered = {code for p in self.patterns for code in p.codes}
        out = [Question(p.title, p.question) for p in self.patterns]
        out += [Question(i.finding.display, i.ask) for i in self.explanation.items
                if i.ask and i.finding.code not in covered]
        return out

    @property
    def grouped_items(self) -> list[tuple[str, list]]:
        """Explained findings by panel, what needs reading first at the top.

        Panels keep the report's order. Inside one, flagged results come first
        and otherwise stay in the order the lab printed them.
        """
        groups: dict[str, list] = {}
        for item in self.explanation.items if self.explanation else ():
            groups.setdefault(item.finding.observation.panel, []).append(item)
        return [(panel, sorted(items, key=lambda i: _READING_ORDER[i.finding.tier]))
                for panel, items in groups.items()]


def analyse(source: str | Path | BinaryIO, explainer: Explainer | None = None,
            name: str | None = None, password: str | None = None,
            age: float | None = None, sex: str | None = None) -> Report:
    """Read, classify and explain one lab report.

    `source` is a path or an in-memory stream; uploads use the latter so the
    file is never written to disk. `age` and `sex`, when given, win over what
    the report's header says.

    Raises `UnreadableReport` for a scanned file, `PasswordNeeded` for a locked
    one and `DamagedPdf` for a broken one. The distinctions matter: "we cannot
    read this" and "this report had no results" look identical to the user
    otherwise, and each has a different fix.
    """
    label = name or (Path(source).name if isinstance(source, (str, Path))
                     else "your report")
    got = read_pdf(source, password=password, sex=sex)
    if not got.has_text:
        raise UnreadableReport(
            f"{label} is a scanned picture of a report, with no text in it."
        )
    patient = replace(got.patient, age=age if age is not None else got.patient.age,
                      sex=sex or got.patient.sex)
    report = build_report(label, got.rows, explainer, patient=patient,
                          unread=got.unread, pages=got.pages)
    report.looks_like = got.looks_like
    return report


def build_report(label: str, rows: Sequence[RawResult],
                 explainer: Explainer | None = None,
                 patient: Patient | None = None,
                 unread: Sequence[str] = (), pages: int = 0) -> Report:
    """Map, classify and explain rows that have already been read.

    Split out of `analyse` so the built-in sample, values typed by hand, and
    reports reopened from the browser's history all go through exactly the
    same steps as an upload.
    """
    patient = patient or Patient()
    findings: list[Finding] = []
    skipped: list[tuple[RawResult, str]] = []
    seen: dict[str, Finding] = {}

    for raw in rows:
        observation, why = to_observation(raw)
        if observation is None:
            skipped.append((raw, why or "could not be read"))
            continue
        first = seen.get(observation.code)
        if first is not None:
            if abs(first.value - observation.value) <= 0.005 * abs(first.value):
                why = "this parameter already appeared above"
            else:
                why = (f"this test already appeared above with a different result, "
                       f"{first.observation.raw.value_text}. Ask your lab which one "
                       f"is right")
            skipped.append((raw, why))
            continue
        finding = (Finding(observation, Tier.UNKNOWN, _MINOR_REASON)
                   if patient.is_minor else classify(observation))
        seen[observation.code] = finding
        findings.append(finding)

    findings.sort(key=lambda f: _PANEL_ORDER.get(f.observation.panel, 999))

    explainer = explainer or TemplateExplainer()
    report = Report(
        source=label, findings=findings, skipped=skipped, rows_read=len(rows),
        rows=list(rows), unread=list(unread), patient=patient, pages=pages,
        explanation=explainer.explain(findings, skipped),
        checks=run_checks(findings),
    )
    if not patient.is_minor:
        report.derived = derive(findings, patient)
        report.patterns = find_patterns(findings)
        report.chance = chance_note(findings)
        report.wants_age_and_sex = egfr_needs(findings, patient)
    return report
