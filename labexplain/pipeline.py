"""One call from a PDF to a finished, explained report.

    report = analyse("report.pdf")

Everything upstream of the explainer is deterministic, so the same file always
produces the same findings. Nothing read from the page is silently discarded:
a row we cannot map, cannot convert or cannot judge appears in `skipped` with
the reason, and the UI shows it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from .classify import classify, summarise
from .explain import Explainer, Explanation, TemplateExplainer
from .extract import extract_raw_results, has_text_layer, to_observation
from .models import Finding, RawResult
from .parameters import SPECS

#: Panels in the order a report should present them.
_PANEL_ORDER = {spec.panel: i for i, spec in enumerate(SPECS)}


class UnreadableReport(Exception):
    """The file carries no text layer, so nothing can be read from it."""


@dataclass
class Report:
    source: str
    findings: list[Finding] = field(default_factory=list)
    skipped: list[tuple[RawResult, str]] = field(default_factory=list)
    explanation: Explanation | None = None
    rows_read: int = 0

    @property
    def counts(self) -> dict[str, int]:
        return summarise(self.findings)

    @property
    def has_critical(self) -> bool:
        return any(f.is_critical for f in self.findings)

    @property
    def grouped_items(self) -> list[tuple[str, list]]:
        """Explained findings grouped by panel, in report order."""
        groups: list[tuple[str, list]] = []
        if self.explanation is None:
            return groups
        for item in self.explanation.items:
            panel = item.finding.observation.panel
            if groups and groups[-1][0] == panel:
                groups[-1][1].append(item)
            else:
                groups.append((panel, [item]))
        return groups


def analyse(source: str | Path | BinaryIO, explainer: Explainer | None = None,
            name: str | None = None) -> Report:
    """Read, classify and explain one lab report.

    `source` is a path or an in-memory stream; uploads use the latter so the
    file is never written to disk.

    Raises `UnreadableReport` for a scanned file. That distinction matters:
    "we cannot read this" and "this report had no results" look identical to
    the user otherwise, and only one of them is their problem to fix.
    """
    label = name or (Path(source).name if isinstance(source, (str, Path))
                     else "your report")
    if not has_text_layer(source):
        raise UnreadableReport(
            f"{label} looks like a scanned image rather than a digital "
            f"report. Reading scans is not supported yet."
        )

    return build_report(label, extract_raw_results(source), explainer)


def build_report(label: str, rows: list[RawResult],
                 explainer: Explainer | None = None) -> Report:
    """Map, classify and explain rows that have already been read.

    Split out of `analyse` so the built-in sample report goes through exactly
    the same steps as an upload. A sample assembled any other way could show
    something the real path never would.
    """
    findings: list[Finding] = []
    skipped: list[tuple[RawResult, str]] = []
    seen: set[str] = set()

    for raw in rows:
        observation, why = to_observation(raw)
        if observation is None:
            skipped.append((raw, why or "could not be read"))
            continue
        if observation.code in seen:
            skipped.append((raw, "this parameter already appeared above"))
            continue
        seen.add(observation.code)
        findings.append(classify(observation))

    findings.sort(key=lambda f: _PANEL_ORDER.get(f.observation.panel, 999))

    explainer = explainer or TemplateExplainer()
    return Report(
        source=label,
        findings=findings,
        skipped=skipped,
        explanation=explainer.explain(findings, skipped),
        rows_read=len(rows),
    )
