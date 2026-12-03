"""Turning decided findings into prose.

This layer runs **last** and is the only place a language model could ever
live. It receives `Finding` objects whose tiers are already settled and whose
numbers are already measured. It cannot change a tier, cannot see the PDF, and
every sentence it emits passes `verify.check` before anyone reads it.

Two explainers share one interface:

* `TemplateExplainer` composes sentences from `copy.py`. It costs nothing to
  run, works with no network, and is the default. For a product whose output
  is "here is what this parameter is and which way yours is pointing", a
  template is not a placeholder for a model, it is the honest implementation.
* An LLM-backed explainer can be dropped in behind the same `Explainer`
  protocol when there is budget for it. It gets the same decided facts and
  faces the same verification, so the worst it can do is write badly.

Safety rails that are not negotiable:

* A critical finding gets a fixed, non-generated banner and **no lifestyle
  advice**. Nobody needs dietary tips during an emergency.
* Nothing is ever dropped. A row we could not read is listed with the reason.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from .copy import for_code
from .verify import check as _verify
from .models import Finding, RawResult, Tier
from .parameters import CLINICAL_REVIEW_PENDING

URGENT_BANNER = (
    "One of these results is in the range laboratories treat as critical. "
    "This is not something to read about and act on later: contact a doctor "
    "or go to a hospital today, and take this report with you."
)

DISCLAIMER = (
    "This explains what each measurement is and which way your result points. "
    "It is not a diagnosis and it cannot replace your doctor, who can see your "
    "history, your symptoms and your medicines. Reference ranges differ "
    "between laboratories, so compare results from the same lab where you can."
)

PRE_RELEASE = (
    "Pre-release build: the critical-value limits used here have not yet been "
    "reviewed by a clinician."
)


@dataclass(frozen=True)
class ExplainedFinding:
    finding: Finding
    text: str
    lifestyle: str | None = None


@dataclass(frozen=True)
class Explanation:
    headline: str
    urgent: str | None
    items: list[ExplainedFinding]
    unexplained: list[tuple[str, str]]
    disclaimer: str = DISCLAIMER
    notice: str | None = PRE_RELEASE if CLINICAL_REVIEW_PENDING else None


class Explainer(Protocol):
    def explain(self, findings: Sequence[Finding],
                skipped: Sequence[tuple[RawResult, str]] = ()) -> Explanation:
        ...


class TemplateExplainer:
    """Deterministic explanations composed from the copy table. No network."""

    def explain(self, findings: Sequence[Finding],
                skipped: Sequence[tuple[RawResult, str]] = ()) -> Explanation:
        items = [self.explain_one(f) for f in findings]
        critical = [f for f in findings if f.is_critical]
        return Explanation(
            headline=self._headline(findings),
            urgent=URGENT_BANNER if critical else None,
            items=items,
            unexplained=[(raw.label, why) for raw, why in skipped],
        )

    def explain_one(self, finding: Finding) -> ExplainedFinding:
        copy = for_code(finding.code)
        parts: list[str] = []

        if copy is not None:
            parts.append(f"{finding.display} measures {copy.measures}.")
        parts.append(_sentence(finding.reason))

        if copy is not None and finding.tier is not Tier.IN_RANGE:
            detail = copy.high if finding.direction == "high" else copy.low
            if detail:
                parts.append(_sentence(detail))

        text = _verify(" ".join(parts), finding)

        # Lifestyle lines are for results worth acting on calmly. Never for a
        # critical value, and pointless for one already in range.
        lifestyle = None
        if (copy is not None and copy.lifestyle
                and finding.tier in (Tier.BORDERLINE, Tier.OUT_OF_RANGE)):
            lifestyle = _verify(copy.lifestyle, finding)

        return ExplainedFinding(finding=finding, text=text, lifestyle=lifestyle)

    def _headline(self, findings: Sequence[Finding]) -> str:
        if not findings:
            return "We could not read any results from this report."
        flagged = [f for f in findings
                   if f.tier in (Tier.BORDERLINE, Tier.OUT_OF_RANGE,
                                 Tier.CRITICAL)]
        total = len(findings)
        if not flagged:
            return (f"All {total} values we could read sit inside the range "
                    f"printed on your report.")
        names = ", ".join(f.display for f in flagged[:3])
        more = f" and {len(flagged) - 3} more" if len(flagged) > 3 else ""
        return (f"{len(flagged)} of {total} values sit outside the range "
                f"printed on your report: {names}{more}.")


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
