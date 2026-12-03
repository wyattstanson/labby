"""The parameter dictionary: what we know about each lab value.

Scope for v1 is roughly 40 parameters across five panels (CBC, lipid, thyroid,
glycaemic, LFT, KFT). Anything extracted that is not in this table is still
shown to the user, marked "not explained", rather than silently dropped.

Three things live here and nowhere else:

1. **Aliases.** "Hb", "HGB" and "Haemoglobin" are one parameter.
2. **Units.** A canonical unit per parameter plus the conversion factors for
   the alternates that actually appear on Indian reports.
3. **Thresholds.** Critical limits, and guideline bands where a published one
   exists.

============================  CLINICAL REVIEW  =============================
The CRITICAL limits below are drawn from commonly published adult critical
("panic") values and are NOT yet reviewed by a clinician. They decide whether
a user is told to seek care today, so they must be signed off by a medical
professional before this is shown to any real patient. Until then the app
must carry a visible pre-release notice.

The limits are adult values only. They are wrong for children and neonates,
and several (haemoglobin, creatinine) shift in pregnancy. v1 therefore states
that it is for adult reports.
============================================================================
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Tier

#: Set False once a clinician has signed off CRITICAL limits and fallbacks.
CLINICAL_REVIEW_PENDING = True


@dataclass(frozen=True)
class Band:
    """One step of a published guideline scale.

    `upper` is exclusive; None means "no upper bound". Bands are evaluated in
    order and the first match wins.
    """

    upper: float | None
    tier: Tier
    label: str


@dataclass(frozen=True)
class ParamSpec:
    code: str
    display: str
    panel: str
    unit: str                                   # canonical unit token
    aliases: tuple[str, ...] = ()
    alt_units: dict[str, float] = field(default_factory=dict)
    loinc: str | None = None
    critical_low: float | None = None           # in canonical units
    critical_high: float | None = None
    bands: tuple[Band, ...] = ()
    band_source: str | None = None
    #: Used ONLY when the report prints no range of its own.
    fallback_low: float | None = None
    fallback_high: float | None = None
    note: str | None = None                     # shown with the explanation


CBC, LIPID, THYROID, GLYCAEMIC, LFT, KFT = (
    "CBC", "Lipid profile", "Thyroid", "Glycaemic", "Liver (LFT)", "Kidney (KFT)")

# NCEP ATP III (lipids) and ADA Standards of Care (glycaemic) are the only
# guideline scales used. Every other parameter is judged against the range
# printed on the patient's own report.
_NCEP = "NCEP ATP III"
_ADA = "ADA Standards of Care"

SPECS: tuple[ParamSpec, ...] = (
    # ---------------------------------------------------------------- CBC
    ParamSpec("hemoglobin", "Haemoglobin", CBC, "g/dl", loinc="718-7",
              aliases=("hb", "hgb", "haemoglobin", "hemoglobin", "hb%"),
              alt_units={"g/l": 0.1},
              critical_low=7.0, critical_high=20.0),
    ParamSpec("rbc", "Red blood cell count", CBC, "10^6/ul", loinc="789-8",
              aliases=("rbc", "rbc count", "total rbc count", "red blood cell count",
                       "erythrocyte count", "total rbc")),
    ParamSpec("wbc", "White blood cell count", CBC, "10^3/ul", loinc="6690-2",
              aliases=("wbc", "wbc count", "tlc", "total leucocyte count",
                       "total leukocyte count", "total wbc count", "leucocyte count"),
              critical_low=2.0, critical_high=30.0),
    ParamSpec("platelets", "Platelet count", CBC, "10^3/ul", loinc="777-3",
              aliases=("platelet count", "plt", "platelets", "thrombocyte count",
                       "platelet"),
              critical_low=20.0, critical_high=1000.0),
    ParamSpec("hematocrit", "Haematocrit (PCV)", CBC, "%", loinc="4544-3",
              aliases=("hct", "pcv", "haematocrit", "hematocrit",
                       "packed cell volume")),
    ParamSpec("mcv", "MCV", CBC, "fl", loinc="787-2",
              aliases=("mcv", "mean corpuscular volume"),
              note="Average red cell size. Small cells often point to iron "
                   "deficiency; large cells to B12 or folate."),
    ParamSpec("mch", "MCH", CBC, "pg", loinc="785-6",
              aliases=("mch", "mean corpuscular hemoglobin",
                       "mean corpuscular haemoglobin")),
    ParamSpec("mchc", "MCHC", CBC, "g/dl", loinc="786-4",
              aliases=("mchc", "mean corpuscular hemoglobin concentration",
                       "mean corpuscular haemoglobin concentration")),
    ParamSpec("rdw", "RDW", CBC, "%", loinc="788-0",
              aliases=("rdw", "rdw-cv", "rdw cv", "red cell distribution width")),
    ParamSpec("neutrophils", "Neutrophils", CBC, "%", loinc="770-8",
              aliases=("neutrophils", "neutrophil", "polymorphs", "segmented neutrophils")),
    ParamSpec("lymphocytes", "Lymphocytes", CBC, "%", loinc="736-9",
              aliases=("lymphocytes", "lymphocyte")),
    ParamSpec("monocytes", "Monocytes", CBC, "%", loinc="5905-5",
              aliases=("monocytes", "monocyte")),
    ParamSpec("eosinophils", "Eosinophils", CBC, "%", loinc="713-8",
              aliases=("eosinophils", "eosinophil")),

    # -------------------------------------------------------------- Lipid
    ParamSpec("total_cholesterol", "Total cholesterol", LIPID, "mg/dl",
              loinc="2093-3",
              aliases=("total cholesterol", "cholesterol total", "cholesterol",
                       "serum cholesterol", "t.cholesterol"),
              alt_units={"mmol/l": 38.67},
              bands=(Band(200, Tier.IN_RANGE, "desirable"),
                     Band(240, Tier.BORDERLINE, "borderline high"),
                     Band(None, Tier.OUT_OF_RANGE, "high")),
              band_source=_NCEP, fallback_high=200.0),
    ParamSpec("ldl", "LDL cholesterol", LIPID, "mg/dl", loinc="13457-7",
              aliases=("ldl", "ldl cholesterol", "ldl-c", "l.d.l cholesterol",
                       "ldl cholesterol calculated"),
              alt_units={"mmol/l": 38.67},
              bands=(Band(100, Tier.IN_RANGE, "optimal"),
                     Band(130, Tier.IN_RANGE, "near optimal"),
                     Band(160, Tier.BORDERLINE, "borderline high"),
                     Band(190, Tier.OUT_OF_RANGE, "high"),
                     Band(None, Tier.OUT_OF_RANGE, "very high")),
              band_source=_NCEP, fallback_high=130.0),
    ParamSpec("hdl", "HDL cholesterol", LIPID, "mg/dl", loinc="2085-9",
              aliases=("hdl", "hdl cholesterol", "hdl-c", "h.d.l cholesterol"),
              alt_units={"mmol/l": 38.67},
              note="The one lipid where higher is better, so it is judged "
                   "against the range printed on your report."),
    ParamSpec("triglycerides", "Triglycerides", LIPID, "mg/dl", loinc="2571-8",
              aliases=("triglycerides", "triglyceride", "tg", "s.triglycerides"),
              alt_units={"mmol/l": 88.57},
              bands=(Band(150, Tier.IN_RANGE, "normal"),
                     Band(200, Tier.BORDERLINE, "borderline high"),
                     Band(500, Tier.OUT_OF_RANGE, "high"),
                     Band(None, Tier.OUT_OF_RANGE, "very high")),
              band_source=_NCEP, fallback_high=150.0),
    ParamSpec("vldl", "VLDL cholesterol", LIPID, "mg/dl", loinc="13458-5",
              aliases=("vldl", "vldl cholesterol", "v.l.d.l cholesterol")),

    # ------------------------------------------------------------ Thyroid
    ParamSpec("tsh", "TSH", THYROID, "uiu/ml", loinc="3016-3",
              aliases=("tsh", "thyroid stimulating hormone",
                       "tsh - ultrasensitive", "s.tsh", "tsh ultrasensitive")),
    ParamSpec("t3", "Total T3", THYROID, "ng/dl", loinc="3053-6",
              aliases=("t3", "total t3", "tri-iodothyronine", "triiodothyronine")),
    ParamSpec("t4", "Total T4", THYROID, "ug/dl", loinc="3026-2",
              aliases=("t4", "total t4", "thyroxine")),
    ParamSpec("ft3", "Free T3", THYROID, "pg/ml", loinc="3051-0",
              aliases=("ft3", "free t3", "free tri-iodothyronine")),
    ParamSpec("ft4", "Free T4", THYROID, "ng/dl", loinc="3024-7",
              aliases=("ft4", "free t4", "free thyroxine")),

    # ---------------------------------------------------------- Glycaemic
    ParamSpec("hba1c", "HbA1c", GLYCAEMIC, "%", loinc="4548-4",
              aliases=("hba1c", "hb a1c", "glycated hemoglobin",
                       "glycated haemoglobin", "glycosylated hemoglobin",
                       "glycosylated haemoglobin", "a1c"),
              bands=(Band(5.7, Tier.IN_RANGE, "normal"),
                     Band(6.5, Tier.BORDERLINE, "prediabetes range"),
                     Band(None, Tier.OUT_OF_RANGE, "diabetes range")),
              band_source=_ADA, fallback_high=5.7,
              note="Reflects average blood sugar over roughly the last three "
                   "months, so a single day's diet does not move it."),
    ParamSpec("fasting_glucose", "Fasting blood glucose", GLYCAEMIC, "mg/dl",
              loinc="1558-6",
              aliases=("fasting blood sugar", "fbs", "fasting glucose",
                       "glucose fasting", "fasting plasma glucose",
                       "blood sugar fasting", "s.glucose fasting"),
              alt_units={"mmol/l": 18.016},
              critical_low=50.0, critical_high=400.0,
              bands=(Band(100, Tier.IN_RANGE, "normal"),
                     Band(126, Tier.BORDERLINE, "impaired fasting glucose"),
                     Band(None, Tier.OUT_OF_RANGE, "diabetes range")),
              band_source=_ADA, fallback_high=100.0),
    ParamSpec("pp_glucose", "Post-prandial glucose", GLYCAEMIC, "mg/dl",
              loinc="1521-4",
              aliases=("post prandial blood sugar", "ppbs", "pp glucose",
                       "glucose post prandial", "blood sugar pp",
                       "post prandial glucose", "2 hour post prandial"),
              alt_units={"mmol/l": 18.016},
              critical_low=50.0, critical_high=400.0),

    # ---------------------------------------------------------------- LFT
    ParamSpec("total_bilirubin", "Total bilirubin", LFT, "mg/dl", loinc="1975-2",
              aliases=("total bilirubin", "bilirubin total", "s.bilirubin total",
                       "bilirubin (total)"),
              alt_units={"umol/l": 1 / 17.1},
              critical_high=15.0),
    ParamSpec("direct_bilirubin", "Direct bilirubin", LFT, "mg/dl", loinc="1968-7",
              aliases=("direct bilirubin", "bilirubin direct", "conjugated bilirubin",
                       "bilirubin (direct)"),
              alt_units={"umol/l": 1 / 17.1}),
    ParamSpec("indirect_bilirubin", "Indirect bilirubin", LFT, "mg/dl",
              loinc="1971-1",
              aliases=("indirect bilirubin", "bilirubin indirect",
                       "unconjugated bilirubin"),
              alt_units={"umol/l": 1 / 17.1}),
    ParamSpec("ast", "AST (SGOT)", LFT, "u/l", loinc="1920-8",
              aliases=("ast", "sgot", "ast (sgot)", "sgot (ast)",
                       "aspartate aminotransferase", "ast/sgot")),
    ParamSpec("alt", "ALT (SGPT)", LFT, "u/l", loinc="1742-6",
              aliases=("alt", "sgpt", "alt (sgpt)", "sgpt (alt)",
                       "alanine aminotransferase", "alt/sgpt")),
    ParamSpec("alp", "Alkaline phosphatase", LFT, "u/l", loinc="6768-6",
              aliases=("alp", "alkaline phosphatase", "s.alkaline phosphatase")),
    ParamSpec("ggt", "GGT", LFT, "u/l", loinc="2324-2",
              aliases=("ggt", "gamma gt", "gamma glutamyl transferase",
                       "gamma-glutamyl transferase")),
    ParamSpec("total_protein", "Total protein", LFT, "g/dl", loinc="2885-2",
              aliases=("total protein", "s.total protein", "protein total"),
              alt_units={"g/l": 0.1}),
    ParamSpec("albumin", "Albumin", LFT, "g/dl", loinc="1751-7",
              aliases=("albumin", "s.albumin", "serum albumin"),
              alt_units={"g/l": 0.1}),
    ParamSpec("globulin", "Globulin", LFT, "g/dl", loinc="2336-6",
              aliases=("globulin", "s.globulin"),
              alt_units={"g/l": 0.1}),

    # ---------------------------------------------------------------- KFT
    ParamSpec("urea", "Urea", KFT, "mg/dl", loinc="3094-0",
              aliases=("urea", "blood urea", "s.urea", "serum urea"),
              alt_units={"mmol/l": 6.006}),
    ParamSpec("bun", "Blood urea nitrogen", KFT, "mg/dl", loinc="6299-2",
              aliases=("bun", "blood urea nitrogen", "urea nitrogen")),
    ParamSpec("creatinine", "Creatinine", KFT, "mg/dl", loinc="2160-0",
              aliases=("creatinine", "s.creatinine", "serum creatinine",
                       "creatinine serum"),
              alt_units={"umol/l": 1 / 88.4},
              critical_high=5.0,
              note="Rises when the kidneys are clearing less. Muscle mass and "
                   "hydration move it too, so one reading is not a diagnosis."),
    ParamSpec("uric_acid", "Uric acid", KFT, "mg/dl", loinc="3084-1",
              aliases=("uric acid", "s.uric acid", "serum uric acid"),
              alt_units={"umol/l": 1 / 59.48}),
    ParamSpec("sodium", "Sodium", KFT, "mmol/l", loinc="2951-2",
              aliases=("sodium", "na", "na+", "s.sodium", "serum sodium"),
              alt_units={"meq/l": 1.0},
              critical_low=120.0, critical_high=160.0),
    ParamSpec("potassium", "Potassium", KFT, "mmol/l", loinc="2823-3",
              aliases=("potassium", "k", "k+", "s.potassium", "serum potassium"),
              alt_units={"meq/l": 1.0},
              critical_low=2.8, critical_high=6.0),
    ParamSpec("chloride", "Chloride", KFT, "mmol/l", loinc="2075-0",
              aliases=("chloride", "cl", "cl-", "s.chloride", "serum chloride"),
              alt_units={"meq/l": 1.0}),
    ParamSpec("calcium", "Calcium", KFT, "mg/dl", loinc="17861-6",
              aliases=("calcium", "total calcium", "s.calcium", "serum calcium"),
              alt_units={"mmol/l": 4.008},
              critical_low=6.0, critical_high=13.0),
)


def _key(label: str) -> str:
    """Normalise a printed label for alias lookup.

    Strips the decorations labs add: leading "S." or "Serum", trailing
    "(Calculated)", colons, asterisks and runs of dots used as leaders.
    """
    s = label.strip().lower()
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"[*:†‡]", " ", s)
    s = re.sub(r"\.{2,}", " ", s)
    s = re.sub(r"\((?:calculated|calc|measured|serum|plasma)\)", " ", s)
    s = re.sub(r"^(?:s|p|b)\.\s*", "", s)
    s = re.sub(r"^(?:serum|plasma|blood)\s+", "", s)
    s = re.sub(r"[\s]+", " ", s)
    return s.strip(" .-")


_BY_ALIAS: dict[str, ParamSpec] = {}
for _spec in SPECS:
    for _alias in (_spec.code, _spec.display, *_spec.aliases):
        _BY_ALIAS.setdefault(_key(_alias), _spec)

BY_CODE: dict[str, ParamSpec] = {s.code: s for s in SPECS}


def lookup(label: str) -> ParamSpec | None:
    """Find the parameter a printed label refers to, or None if unknown.

    Unknown is a normal outcome: a report may carry parameters outside v1's
    scope, and those are shown to the user marked "not explained".
    """
    return _BY_ALIAS.get(_key(label))


def to_canonical(spec: ParamSpec, value: float, unit_token: str | None
                 ) -> float | None:
    """Convert a value into the parameter's canonical unit.

    Returns None when the unit is missing or not one this parameter accepts,
    which the classifier turns into Tier.UNKNOWN rather than a guess.
    """
    if unit_token is None:
        return None
    if unit_token == spec.unit:
        return value
    factor = spec.alt_units.get(unit_token)
    if factor is None:
        return None
    return value * factor
