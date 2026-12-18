"""Numbers the lab could have printed but did not.

Each one is a published formula applied to values that are on the report, and
each is shown with the formula, so it can be checked by hand. They are kept
apart from the measured results on purpose: nothing here is a measurement, none
of it can be critical, and the page says "worked out" beside every one.

A value is only worked out when the lab did not print it. If it did, the
lab's own number stands.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .models import Finding, Tier
from .parameters import BY_CODE
from .patient import ADULT_AGE, Patient


@dataclass(frozen=True)
class Derived:
    code: str
    name: str
    value: str
    unit: str
    formula: str
    note: str
    source: str
    #: True when this deserves a mention to a doctor even if nothing else does.
    flagged: bool = False


def egfr_2021(creatinine: float, age: float, sex: str) -> float:
    """CKD-EPI 2021 creatinine equation, without a race term.

    As published by the US National Institute of Diabetes and Digestive and
    Kidney Diseases. Adults only.
    """
    female = sex == "female"
    kappa, alpha = (0.7, -0.241) if female else (0.9, -0.302)
    ratio = creatinine / kappa
    return (142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.200
            * 0.9938 ** age * (1.012 if female else 1))


def derive(findings: Sequence[Finding], patient: Patient) -> list[Derived]:
    values = {f.code: f.value for f in findings}
    out: list[Derived] = []

    def have(*codes: str) -> bool:
        return all(c in values for c in codes)

    if (have("creatinine") and not have("egfr") and patient.sex
            and patient.age is not None and patient.age >= ADULT_AGE):
        value = egfr_2021(values["creatinine"], patient.age, patient.sex)
        band = next(b for b in BY_CODE["egfr"].bands
                    if b.upper is None or value < b.upper)
        low = band.tier is not Tier.IN_RANGE
        out.append(Derived(
            "egfr", "Kidney filtration (eGFR)", f"{value:.0f}", "mL/min/1.73 m²",
            f"CKD-EPI 2021, from creatinine, {patient.age:.0f} years, {patient.sex}",
            (f"KDIGO calls this band \"{band.label}\". "
             + ("A single estimate does not settle anything: doctors look for one "
                "that stays low for three months, or protein in the urine. Worth "
                "asking about, even though your lab did not print it."
                if low else
                "It is an estimate, and it inherits whatever moves creatinine: "
                "muscle, a meat meal, dehydration.")),
            "NIDDK, CKD-EPI 2021", flagged=low))

    if have("total_cholesterol", "hdl") and not have("non_hdl"):
        out.append(Derived(
            "non_hdl", "Non-HDL cholesterol",
            f"{values['total_cholesterol'] - values['hdl']:.0f}", "mg/dL",
            "Total cholesterol minus HDL",
            "Everything that can settle in artery walls, in one number. It holds "
            "up even if you had eaten before the test.",
            "Subtraction"))

    if (have("total_cholesterol", "hdl", "triglycerides") and not have("ldl")
            and values["triglycerides"] < 400):
        ldl = (values["total_cholesterol"] - values["hdl"]
               - values["triglycerides"] / 5)
        if ldl > 0:
            out.append(Derived(
                "ldl", "LDL cholesterol", f"{ldl:.0f}", "mg/dL",
                "Total cholesterol, minus HDL, minus a fifth of the triglycerides",
                "An estimate. It reads too low when triglycerides are high, and "
                "cannot be used at all once they pass 400 mg/dL.",
                "Friedewald equation, as used by the US CDC"))

    if have("hba1c") and not have("avg_glucose"):
        out.append(Derived(
            "avg_glucose", "Average blood sugar",
            f"{28.7 * values['hba1c'] - 46.7:.0f}", "mg/dL",
            "28.7 times HbA1c, minus 46.7",
            "Your HbA1c in the same units as a glucose meter, so the two can be "
            "compared.",
            "ADA / NGSP"))

    if have("iron", "tibc") and not have("transferrin_sat") and values["tibc"] > 0:
        out.append(Derived(
            "transferrin_sat", "Transferrin saturation",
            f"{values['iron'] / values['tibc'] * 100:.0f}", "%",
            "Iron divided by the iron-binding capacity",
            "How many of the seats that carry iron are filled.",
            "Division"))

    return out


def egfr_needs(findings: Sequence[Finding], patient: Patient) -> bool:
    """True when eGFR is missing only because age or sex is not known."""
    codes = {f.code for f in findings}
    return ("creatinine" in codes and "egfr" not in codes
            and (patient.sex is None or patient.age is None))
