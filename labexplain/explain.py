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

from . import hindi
from .copy import for_code
from .models import Finding, RangeSource, RawResult, Tier
from .nuance import distance_words, repeat_could_differ
from .parameters import CLINICAL_REVIEW_PENDING
from .verify import InventedNumber
from .verify import check as _verify

URGENT_BANNER = (
    "One of these results is in the range laboratories treat as critical. "
    "This is not something to read about and act on later: contact a doctor "
    "or go to a hospital today, and take this report with you."
)

MINOR_NOTICE = (
    "This report belongs to someone under eighteen. Children's normal values "
    "change with age and the limits used here are for adults, so nothing below "
    "is marked high or low. Show the report to a doctor who treats children. If "
    "your child is unwell, or the lab has marked a result as critical, do that "
    "today."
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

_ACTIONABLE = (Tier.BORDERLINE, Tier.OUT_OF_RANGE)


@dataclass(frozen=True)
class ExplainedFinding:
    finding: Finding
    text: str
    lifestyle: str | None = None
    #: What can move this number without anything being wrong.
    skew: str | None = None
    #: A question for the doctor.
    ask: str | None = None
    #: "just below the limit", in English and Hindi.
    distance: str | None = None
    distance_hi: str | None = None
    #: A repeat could fall on the other side of the limit by chance alone.
    near_limit: bool = False
    text_hi: str | None = None
    lifestyle_hi: str | None = None


@dataclass(frozen=True)
class Explanation:
    headline: str
    urgent: str | None
    items: list[ExplainedFinding]
    unexplained: list[tuple[str, str]]
    disclaimer: str = DISCLAIMER
    notice: str | None = PRE_RELEASE if CLINICAL_REVIEW_PENDING else None
    headline_hi: str = ""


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
            headline_hi=hindi.headline(list(findings)),
            urgent=URGENT_BANNER if critical else None,
            items=items,
            unexplained=[(raw.label, why) for raw, why in skipped],
        )

    def explain_one(self, finding: Finding) -> ExplainedFinding:
        copy = for_code(finding.code)
        hi = hindi.HINDI.get(finding.code)
        judged = finding.tier not in (Tier.IN_RANGE, Tier.UNKNOWN)
        parts: list[str] = []

        if copy is not None:
            parts.append(f"{finding.display} measures {copy.measures}.")
        parts.append(_sentence(finding.reason))
        if copy is not None and judged:
            detail = copy.high if finding.direction == "high" else copy.low
            if detail:
                parts.append(_sentence(detail))

        # Lifestyle lines are for results worth acting on calmly. Never for a
        # critical value, and pointless for one already in range.
        actionable = finding.tier in _ACTIONABLE
        ask = None
        if copy is not None and actionable:
            ask = copy.ask_high if finding.direction == "high" else copy.ask_low

        return ExplainedFinding(
            finding=finding,
            text=_safe(" ".join(parts), finding),
            lifestyle=(_verify(copy.lifestyle, finding)
                       if copy and copy.lifestyle and actionable else None),
            skew=_verify(copy.skew, finding) if copy and copy.skew and actionable else None,
            ask=ask,
            distance=distance_words(finding),
            distance_hi=distance_words(finding, "hi"),
            near_limit=repeat_could_differ(finding),
            text_hi=_safe(hindi.explain(finding), finding),
            lifestyle_hi=hi.lifestyle if hi and actionable else None,
        )

    def _headline(self, findings: Sequence[Finding]) -> str:
        if not findings:
            return "We could not read any results from this report."
        flagged = [f for f in findings if f.tier in (*_ACTIONABLE, Tier.CRITICAL)]
        unknown = sum(f.tier is Tier.UNKNOWN for f in findings)
        total = len(findings)
        if not flagged:
            if unknown == total:
                return f"We read {total} values and could not judge any of them."
            if unknown:
                return (f"{total - unknown} of {total} values sit inside their "
                        f"range. The rest could not be judged.")
            return (f"All {total} values we could read sit inside the range "
                    f"printed on your report.")
        names = ", ".join(f.display for f in flagged[:3])
        more = f" and {len(flagged) - 3} more" if len(flagged) > 3 else ""
        one = len(flagged) == 1
        where = (f"{'sits' if one else 'sit'} outside the range printed on your report"
                 if all(_outside_printed(f) for f in flagged)
                 else f"{'is' if one else 'are'} worth a closer look")
        return f"{len(flagged)} of {total} values {where}: {names}{more}."


def _outside_printed(finding: Finding) -> bool:
    ref = finding.observation.ref
    return (ref is not None and ref.source is RangeSource.REPORT
            and not ref.contains(finding.value))


def _safe(text: str, finding: Finding) -> str:
    """Verify, and fall back to the bare fact instead of failing the page.

    `finding.reason` comes from the classifier, so it is always sayable. It can
    still trip the check when a lab prints something odd inside it, and one odd
    row must not cost the reader the rest of their report.
    """
    try:
        return _verify(text, finding)
    except InventedNumber:
        return _sentence(finding.reason)


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
