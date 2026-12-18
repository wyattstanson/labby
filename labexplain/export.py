"""Getting your own results out: CSV, FHIR, JSON and plain text.

Reviews of lab apps complain about results that can be seen but not taken
anywhere. Every format here is built from the same decided findings the page
shows, and none of them carries a name, because none was ever read.
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone

from .explain import DISCLAIMER
from .models import Finding, RangeSource, Tier, _num
from .parameters import BY_CODE
from .pipeline import Report
from .units import display as display_unit

#: Canonical units as UCUM codes, which FHIR requires. Verified by a test to
#: cover every unit the parameter table uses.
UCUM: dict[str, str] = {
    "g/dl": "g/dL", "10^6/ul": "10*6/uL", "10^3/ul": "10*3/uL", "%": "%",
    "fl": "fL", "pg": "pg", "mg/dl": "mg/dL", "": "1", "uiu/ml": "u[IU]/mL",
    "ng/dl": "ng/dL", "ug/dl": "ug/dL", "pg/ml": "pg/mL", "u/l": "U/L",
    "mmol/l": "mmol/L", "ml/min": "mL/min/{1.73_m2}", "ng/ml": "ng/mL",
    "mm/hr": "mm/h", "mg/l": "mg/L", "s": "s",
}

_V3 = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"


def _status(f: Finding) -> str:
    if f.tier is Tier.IN_RANGE:
        return "in range"
    if f.tier is Tier.UNKNOWN:
        return "not judged"
    if f.tier is Tier.CRITICAL:
        return f"critical ({f.direction})"
    return f.band_label if f.tier is Tier.BORDERLINE and f.band_label else (f.direction or "")


def _cell(text: str) -> str:
    """Stop a spreadsheet from running a cell as a formula.

    The label comes out of somebody's PDF. A cell that starts with one of these
    is executed by Excel and Google Sheets, so it gets a leading quote.
    """
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(report: Report) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["Date", "Panel", "Test", "Result", "Unit", "Low limit", "High limit",
                "Limits from", "Status", "As printed", "LOINC"])
    when = report.patient.date.isoformat() if report.patient.date else ""
    for f in report.findings:
        ref, raw = f.observation.ref, f.observation.raw
        spec = BY_CODE.get(f.code)
        w.writerow([
            when, f.observation.panel, _cell(f.display), _num(round(f.value, 3)),
            display_unit(f.unit),
            _num(round(ref.low, 3)) if ref and ref.low is not None else "",
            _num(round(ref.high, 3)) if ref and ref.high is not None else "",
            "" if ref is None else
            "your report" if ref.source is RangeSource.REPORT else "reference table",
            _status(f),
            _cell(f"{raw.label} {raw.value_text} {raw.unit_text} {raw.range_text}".strip()),
            spec.loinc if spec and spec.loinc else ""])
    for raw, why in report.skipped:
        w.writerow([when, "", _cell(raw.label), _cell(raw.value_text), _cell(raw.unit_text),
                    "", "", "", f"not explained: {why}",
                    _cell(f"{raw.label} {raw.value_text} {raw.unit_text} "
                          f"{raw.range_text}".strip()), ""])
    return "\ufeff" + out.getvalue()        # the mark makes Excel read UTF-8


def to_fhir(report: Report) -> dict:
    """A FHIR R4 collection Bundle: one Observation per result.

    `status` is "unknown" on purpose. FHIR's "final" is a statement by the lab
    that issued the result, and this file is a copy read off a PDF.
    """
    entries: list[dict] = []
    refs: list[dict] = []
    for f in report.findings:
        spec = BY_CODE.get(f.code)
        unit = UCUM.get(f.unit)
        quantity: dict = {"value": round(f.value, 4), "unit": display_unit(f.unit) or "ratio"}
        if unit is not None:
            quantity |= {"system": "http://unitsofmeasure.org", "code": unit}
        code: dict = {"text": f.display}
        if spec and spec.loinc:
            code["coding"] = [{"system": "http://loinc.org", "code": spec.loinc,
                               "display": f.display}]
        resource: dict = {
            "resourceType": "Observation", "status": "unknown",
            "category": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "laboratory", "display": "Laboratory"}]}],
            "code": code, "valueQuantity": quantity,
        }
        if report.patient.date:
            resource["effectiveDateTime"] = report.patient.date.isoformat()
        ref = f.observation.ref
        if ref is not None:
            limits: dict = {}
            for key, bound in (("low", ref.low), ("high", ref.high)):
                if bound is not None:
                    limits[key] = {**quantity, "value": round(bound, 4)}
            limits["text"] = ("Printed on the report" if ref.source is RangeSource.REPORT
                              else "Reference table, none was printed")
            resource["referenceRange"] = [limits]
            if f.tier is not Tier.UNKNOWN:
                inside = ref.contains(f.value)
                low = ref.low is not None and f.value < ref.low
                flag, text = (("N", "Normal") if inside else
                              ("L", "Low") if low else ("H", "High"))
                if f.is_critical:
                    flag, text = (("LL", "Critical low") if f.direction == "low"
                                  else ("HH", "Critical high"))
                resource["interpretation"] = [{"coding": [
                    {"system": _V3, "code": flag, "display": text}]}]
        full = f"urn:uuid:{uuid.uuid4()}"
        entries.append({"fullUrl": full, "resource": resource})
        refs.append({"reference": full})

    summary: dict = {
        "resourceType": "DiagnosticReport", "status": "unknown",
        "code": {"text": "Laboratory report"}, "result": refs,
        "conclusion": DISCLAIMER,
    }
    if report.patient.date:
        summary["effectiveDateTime"] = report.patient.date.isoformat()
    entries.insert(0, {"fullUrl": f"urn:uuid:{uuid.uuid4()}", "resource": summary})
    return {"resourceType": "Bundle", "type": "collection",
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "entry": entries}


def to_text(report: Report) -> str:
    """A short summary to paste into a message, or hand to a doctor."""
    ex = report.explanation
    assert ex is not None
    lines = ["Blood test summary"]
    if report.patient.date:
        lines[0] += ", " + report.patient.date.strftime("%d %B %Y").lstrip("0")
    if ex.urgent:
        lines += ["", "URGENT: " + ex.urgent]
    lines += ["", ex.headline]

    def row(f: Finding) -> str:
        ref = f.observation.ref
        unit = display_unit(f.unit)
        text = f"- {f.display}: {_num(round(f.value, 2))} {unit}".rstrip()
        text += f" ({_status(f)}"
        return text + (f", range {ref.describe(unit).strip()})" if ref else ")")

    flagged = report.flagged
    if flagged:
        lines += ["", "To look at:"] + [row(f) for f in flagged]
    rest = [f for f in report.findings if f not in flagged]
    if rest:
        lines += ["", "Everything else:"] + [row(f) for f in rest]
    if report.questions:
        lines += ["", "Questions for the doctor:"] + [
            f"- {q.about}: {q.text}" for q in report.questions]
    lines += ["", "Made with Labby from the numbers printed on the report. Not a diagnosis."]
    return "\n".join(lines) + "\n"


def to_dict(report: Report) -> dict:
    """The JSON shape the API returns."""
    ex = report.explanation
    assert ex is not None
    return {
        "source": report.source,
        "date": report.patient.date.isoformat() if report.patient.date else None,
        "headline": ex.headline,
        "urgent": ex.urgent,
        "counts": report.counts,
        "results": [{
            "code": i.finding.code, "name": i.finding.display,
            "panel": i.finding.observation.panel,
            "value": round(i.finding.value, 4), "unit": display_unit(i.finding.unit),
            "low": i.finding.observation.ref.low if i.finding.observation.ref else None,
            "high": i.finding.observation.ref.high if i.finding.observation.ref else None,
            "range_from": (i.finding.observation.ref.source.value
                           if i.finding.observation.ref else None),
            "tier": i.finding.tier.value, "direction": i.finding.direction,
            "band": i.finding.band_label,
            "a_repeat_could_cross_the_limit": i.near_limit,
            "text": i.text, "text_hi": i.text_hi,
            "printed": {"label": i.finding.observation.raw.label,
                        "value": i.finding.observation.raw.value_text,
                        "unit": i.finding.observation.raw.unit_text,
                        "range": i.finding.observation.raw.range_text,
                        "page": i.finding.observation.raw.page},
        } for i in ex.items],
        "worked_out": [{"code": d.code, "name": d.name, "value": d.value, "unit": d.unit,
                        "formula": d.formula} for d in report.derived],
        "patterns": [{"title": p.title, "text": p.text, "codes": list(p.codes)}
                     for p in report.patterns],
        "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in report.checks],
        "questions": [{"about": q.about, "text": q.text} for q in report.questions],
        "not_explained": [{"label": raw.label, "why": why} for raw, why in report.skipped],
        "not_read": report.unread,
        "disclaimer": ex.disclaimer,
        "notice": ex.notice,
    }
