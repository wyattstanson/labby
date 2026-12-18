"""Numbers about the tests themselves, not about any patient.

Nothing in this file decides whether a result is normal. It answers three
other questions:

* `TYPICAL`: roughly what range does a lab print for this test? Used only to
  notice that a unit and a range on the same line do not belong together.
* `PLAUSIBLE`: what can a living person's result be? Used only to notice a
  lost decimal point before it becomes an emergency banner.
* `CVI`: how much does this test move in a healthy person from one day to the
  next? Used to tell a real change between two reports from ordinary wobble.

CVI figures are within-subject biological variation from the Bio-Rad Q-1680
table, which is based on the EFLM Biological Variation Database. They are for
healthy adults. The share (%) forms of the white-cell differential have no
figure there, so they have none here, and no claim is made about them.
"""
from __future__ import annotations

import math
from typing import NamedTuple

#: Usual printed range, in canonical units. Order of magnitude only.
TYPICAL: dict[str, tuple[float | None, float | None]] = {
    "hemoglobin": (12, 17), "rbc": (3.8, 5.9), "wbc": (4, 11),
    "platelets": (150, 410), "hematocrit": (36, 50), "mcv": (80, 100),
    "mch": (27, 33), "mchc": (31.5, 36), "rdw": (11.5, 14.5),
    "neutrophils": (40, 75), "lymphocytes": (20, 45), "monocytes": (2, 10),
    "eosinophils": (1, 6), "basophils": (0, 2),
    "abs_neutrophils": (2, 7), "abs_lymphocytes": (1, 3.5),
    "abs_monocytes": (0.2, 1), "abs_eosinophils": (0.02, 0.5),
    "abs_basophils": (0, 0.1), "mpv": (7, 12),
    "total_cholesterol": (None, 200), "ldl": (None, 130), "hdl": (40, 60),
    "triglycerides": (None, 150), "vldl": (5, 40), "non_hdl": (None, 150),
    "chol_hdl_ratio": (None, 5),
    "tsh": (0.4, 4.5), "t3": (70, 200), "t4": (5, 12), "ft3": (2, 4.4),
    "ft4": (0.8, 1.8),
    "hba1c": (4, 5.7), "fasting_glucose": (70, 100), "pp_glucose": (70, 140),
    "random_glucose": (70, 140), "avg_glucose": (70, 120),
    "total_bilirubin": (0.2, 1.2), "direct_bilirubin": (0, 0.3),
    "indirect_bilirubin": (0.1, 1.0), "ast": (None, 40), "alt": (None, 45),
    "alp": (40, 130), "ggt": (None, 55), "total_protein": (6, 8.3),
    "albumin": (3.5, 5.2), "globulin": (2, 3.5), "ag_ratio": (1, 2.2),
    "ldh": (125, 250),
    "urea": (15, 45), "bun": (7, 20), "creatinine": (0.6, 1.3),
    "uric_acid": (3.5, 7.2), "sodium": (136, 145), "potassium": (3.5, 5.1),
    "chloride": (98, 107), "bicarbonate": (22, 29), "calcium": (8.5, 10.5),
    "magnesium": (1.6, 2.6), "phosphorus": (2.5, 4.5), "egfr": (90, 120),
    "vitamin_d": (30, 100), "vitamin_b12": (200, 900), "folate": (3, 20),
    "ferritin": (15, 300), "iron": (50, 170), "tibc": (250, 450),
    "transferrin_sat": (15, 50),
    "esr": (0, 20), "crp": (0, 6), "hs_crp": (0, 3),
    "pt": (11, 14), "inr": (0.8, 1.2), "aptt": (25, 37),
}

#: Outside these a reading is a misprint or a misread, not a patient.
PLAUSIBLE: dict[str, tuple[float, float]] = {
    "hemoglobin": (1.5, 30), "hematocrit": (4, 80), "wbc": (0.01, 900),
    "platelets": (0.5, 5000), "mcv": (40, 160), "rbc": (0.5, 12),
    "fasting_glucose": (5, 2500), "pp_glucose": (5, 2500),
    "random_glucose": (5, 2500), "hba1c": (2.5, 25),
    "total_bilirubin": (0, 80), "creatinine": (0.05, 60),
    "sodium": (80, 220), "potassium": (1, 15), "calcium": (2, 25),
    "magnesium": (0.2, 20), "phosphorus": (0.2, 30), "inr": (0.4, 30),
    "albumin": (0.5, 8), "total_protein": (1.5, 16),
}

#: Within-subject biological variation, percent.
CVI: dict[str, float] = {
    "hemoglobin": 2.7, "rbc": 2.8, "wbc": 11.1, "platelets": 7.2,
    "hematocrit": 2.8, "mcv": 0.8, "mch": 0.7, "mchc": 1.0, "rdw": 3.5,
    "abs_neutrophils": 14.6, "abs_lymphocytes": 10.9, "abs_monocytes": 13.3,
    "abs_eosinophils": 15.2, "abs_basophils": 12.6,
    "total_cholesterol": 5.4, "ldl": 7.6, "hdl": 5.7, "triglycerides": 19.8,
    "vldl": 27.6,
    "tsh": 17.9, "t3": 6.2, "t4": 6.4, "ft3": 5.1, "ft4": 4.8,
    "hba1c": 1.2, "fasting_glucose": 4.9,
    "total_bilirubin": 20.2, "direct_bilirubin": 19.5, "ast": 8.4,
    "alt": 12.4, "alp": 6.5, "ggt": 8.2, "total_protein": 2.6,
    "albumin": 2.5, "globulin": 5.5, "ldh": 4.4,
    "urea": 12.9, "creatinine": 4.4, "uric_acid": 8.1, "sodium": 0.5,
    "potassium": 4.0, "chloride": 1.0, "calcium": 1.8, "magnesium": 2.9,
    "phosphorus": 7.7,
    "ferritin": 12.9, "iron": 27.6, "vitamin_d": 6.8, "vitamin_b12": 7.2,
    "folate": 11.2, "crp": 34.7, "hs_crp": 34.7, "pt": 2.6,
}

#: Two-sided 95 percent.
Z = 1.96
#: A printed range this many times off the usual one means the unit is wrong.
#: Unit mix-ups are tenfold or more; labs differ from each other by far less.
_SCALE_LIMIT = 5.0


class ChangeLimits(NamedTuple):
    """How far a repeat can move, in percent, before it means something."""

    up: float
    down: float     # negative


def _sigma(code: str) -> float | None:
    """Total within-person and analytical spread, on the log scale.

    The analytical part is taken as half the biological part, which is the
    usual quality target for a laboratory ("desirable imprecision").
    """
    cvi = CVI.get(code)
    if cvi is None:
        return None
    biological, analytical = cvi / 100, cvi / 200
    return math.sqrt(math.log(1 + biological ** 2) + math.log(1 + analytical ** 2))


def change_limits(code: str) -> ChangeLimits | None:
    """Reference change value, log-normal form, or None where CVI is unknown.

    The log-normal form gives different limits for a rise and a fall, which is
    right for skewed tests such as TSH and triglycerides. Formula as described
    by Fokkema and colleagues and restated in Paal et al. 2021 (PMID 34393596).
    """
    sigma = _sigma(code)
    if sigma is None:
        return None
    spread = Z * math.sqrt(2) * sigma
    return ChangeLimits(up=(math.exp(spread) - 1) * 100,
                        down=(math.exp(-spread) - 1) * 100)


def could_cross(code: str, value: float, limit: float) -> bool:
    """Could a repeat of this test land on the other side of `limit` by chance?

    One measurement against a fixed limit, so the square root of two that
    appears when comparing two measurements is not needed here.
    """
    sigma = _sigma(code)
    if sigma is None or value <= 0 or limit <= 0:
        return False
    return abs(math.log(value / limit)) <= Z * sigma


def range_fits_unit(code: str, low: float | None, high: float | None) -> bool:
    """Is the printed range, once converted, the right order of magnitude?

    `WBC 7.2 /cumm  4.0 - 11.0` converts to a range of 0.004 to 0.011. The
    number is fine and the unit is a misprint, and only the range shows it.
    """
    typical_low, typical_high = TYPICAL.get(code, (None, None))
    if high and typical_high:
        ratio = high / typical_high
    elif low and (typical_low or typical_high):
        ratio = low / (typical_low or typical_high)     # type: ignore[operator]
    else:
        return True
    return 1 / _SCALE_LIMIT <= ratio <= _SCALE_LIMIT


def is_plausible(code: str, value: float) -> bool:
    low, high = PLAUSIBLE.get(code, (0.0, math.inf))
    return low <= value <= high
