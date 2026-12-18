"""Does the report agree with itself?

Many numbers on a lab report are tied together by arithmetic. MCV is the
haematocrit divided by the red cell count. Total bilirubin is the direct part
plus the indirect part. If the three numbers do not fit, then one of them was
misprinted by the lab or misread by us, and either way the reader should look
at the paper before believing it.

This is the only check in the project that can catch a wrong digit. A value of
14.1 misread as 11.4 is a perfectly ordinary haemoglobin, inside every
plausibility limit, and only its relationship with the other numbers gives it
away. It never changes a value or a tier. It says "look at these again".
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from .models import Finding, _num
from .parameters import BY_CODE
from .units import display as display_unit


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    codes: tuple[str, ...]
    rule: str           # the relationship in words
    detail: str         # with this report's numbers in it


@dataclass(frozen=True)
class _Rule:
    name: str
    target: str
    needs: tuple[str, ...]
    rule: str
    compute: Callable[..., float]
    relative: float = 0.0           # allowed difference, as a share
    absolute: float = 0.0           # allowed difference, in the target's unit
    when: Callable[..., bool] = lambda *a: True


# Tolerances allow for each printed number being rounded, and for labs that
# measure a fraction directly instead of calculating it. They are meant to
# catch a wrong digit, not to mark the lab's homework.
_RULES: tuple[_Rule, ...] = (
    _Rule("Red cell size", "mcv", ("hematocrit", "rbc"),
          "MCV is the haematocrit divided by the red cell count",
          lambda hct, rbc: hct / rbc * 10, relative=0.06),
    _Rule("Haemoglobin per cell", "mch", ("hemoglobin", "rbc"),
          "MCH is haemoglobin divided by the red cell count",
          lambda hb, rbc: hb / rbc * 10, relative=0.06),
    _Rule("Haemoglobin packing", "mchc", ("hemoglobin", "hematocrit"),
          "MCHC is haemoglobin divided by the haematocrit",
          lambda hb, hct: hb / hct * 100, relative=0.06),
    _Rule("Bilirubin parts", "total_bilirubin",
          ("direct_bilirubin", "indirect_bilirubin"),
          "Total bilirubin is the direct part plus the indirect part",
          lambda d, i: d + i, absolute=0.15),
    _Rule("Protein parts", "total_protein", ("albumin", "globulin"),
          "Total protein is albumin plus globulin",
          lambda a, g: a + g, absolute=0.25),
    _Rule("Albumin to globulin", "ag_ratio", ("albumin", "globulin"),
          "The A/G ratio is albumin divided by globulin",
          lambda a, g: a / g, relative=0.08),
    _Rule("Cholesterol parts", "total_cholesterol", ("ldl", "hdl", "triglycerides"),
          "Total cholesterol is close to LDL plus HDL plus a fifth of the "
          "triglycerides",
          lambda ldl, hdl, tg: ldl + hdl + tg / 5, relative=0.15,
          when=lambda ldl, hdl, tg: tg < 400),
    _Rule("VLDL", "vldl", ("triglycerides",),
          "VLDL is usually printed as a fifth of the triglycerides",
          lambda tg: tg / 5, relative=0.15, when=lambda tg: tg < 400),
    _Rule("Non-HDL cholesterol", "non_hdl", ("total_cholesterol", "hdl"),
          "Non-HDL cholesterol is the total minus HDL",
          lambda tc, hdl: tc - hdl, absolute=3),
    _Rule("Cholesterol ratio", "chol_hdl_ratio", ("total_cholesterol", "hdl"),
          "The ratio is total cholesterol divided by HDL",
          lambda tc, hdl: tc / hdl, relative=0.06),
    _Rule("Transferrin saturation", "transferrin_sat", ("iron", "tibc"),
          "Saturation is iron divided by the iron-binding capacity",
          lambda iron, tibc: iron / tibc * 100, relative=0.08),
    _Rule("Average glucose", "avg_glucose", ("hba1c",),
          "Estimated average glucose is calculated from HbA1c",
          lambda a1c: 28.7 * a1c - 46.7, relative=0.06),
    _Rule("Urea and BUN", "bun", ("urea",),
          "BUN is the nitrogen part of urea, a little under half of it",
          lambda urea: urea / 2.14, relative=0.08),
)

_SHARES = ("neutrophils", "lymphocytes", "monocytes", "eosinophils", "basophils")


def _name(code: str) -> str:
    return BY_CODE[code].display


def _shown(code: str, value: float) -> str:
    return f"{_num(round(value, 2))} {display_unit(BY_CODE[code].unit)}".strip()


def run_checks(findings: Sequence[Finding]) -> list[Check]:
    """Every relationship this report has enough numbers for."""
    values = {f.code: f.value for f in findings}
    out: list[Check] = []

    for r in _RULES:
        if r.target not in values or any(c not in values for c in r.needs):
            continue
        inputs = [values[c] for c in r.needs]
        if any(v <= 0 for v in inputs) or not r.when(*inputs):
            continue
        printed, expected = values[r.target], r.compute(*inputs)
        allowed = max(r.absolute, r.relative * abs(expected))
        out.append(Check(
            name=r.name, ok=abs(printed - expected) <= allowed,
            codes=(r.target, *r.needs), rule=r.rule,
            detail=(f"{_name(r.target)} is printed as {_shown(r.target, printed)}. "
                    f"Worked out from {' and '.join(_name(c) for c in r.needs)}, "
                    f"it should be near {_shown(r.target, expected)}.")))

    if all(c in values for c in _SHARES[:4]):
        total = sum(values.get(c, 0.0) for c in _SHARES)
        # Without a basophil row a percent or two is simply not printed.
        ok = 95 <= total <= 102
        out.append(Check(
            name="White cell shares", ok=ok,
            codes=tuple(c for c in _SHARES if c in values),
            rule="The white cell percentages add up to about a hundred",
            detail=f"They add up to {_num(round(total, 1))}%."))
    return out
