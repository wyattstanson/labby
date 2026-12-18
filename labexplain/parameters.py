"""The parameter dictionary: what we know about each lab value.

The table covers the panels an Indian health check usually contains. A test
that is not in it is still compared with the range the lab printed beside it,
and shown without an explanation, rather than silently dropped.

Three things live here and nowhere else:

1. **Aliases.** "Hb", "HGB" and "Haemoglobin" are one parameter.
2. **Units.** A canonical unit per parameter plus the conversion factors for
   the alternates that actually appear on Indian reports.
3. **Thresholds.** Critical limits, and guideline bands where a published one
   exists.

============================  CLINICAL REVIEW  =============================
The CRITICAL limits below follow published adult critical ("panic") values:
Kost 1990, a survey of US medical centres (PMID 2296127); the Croatian Chamber
of Medical Biochemists list (PMID 31624464); and a Spanish tertiary hospital's
list (PMID 30591814). Where sources differ, the limit that fires sooner is
used. They are NOT yet reviewed by a clinician. They decide whether a user is
told to seek care today, so they must be signed off by a medical professional
before this is shown to any real patient. Until then the app must carry a
visible pre-release notice.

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
    #: Other units this test is printed in. A number is a factor; a pair is
    #: (factor, offset), needed for HbA1c because IFCC to NGSP is not a ratio.
    alt_units: dict[str, float | tuple[float, float]] = field(default_factory=dict)
    loinc: str | None = None
    critical_low: float | None = None           # in canonical units
    critical_high: float | None = None
    bands: tuple[Band, ...] = ()
    band_source: str | None = None
    #: True where the guideline scale runs the other way (eGFR).
    lower_is_worse: bool = False
    #: Used ONLY when the report prints no range of its own.
    fallback_low: float | None = None
    fallback_high: float | None = None
    note: str | None = None                     # shown with the explanation


CBC, LIPID, THYROID, GLYCAEMIC, LFT, KFT, VITAMINS, INFLAMMATION, CLOTTING = (
    "CBC", "Lipid profile", "Thyroid", "Glycaemic", "Liver (LFT)",
    "Kidney (KFT)", "Vitamins and iron", "Inflammation", "Clotting")

#: Tests outside the table, judged only against the lab's own printed range.
OTHER = "Other tests on your report"

# NCEP ATP III (lipids), ADA Standards of Care (glycaemic) and the KDIGO GFR
# categories (eGFR) are the only guideline scales used. Every other parameter
# is judged against the range printed on the patient's own report.
_NCEP = "NCEP ATP III"
_ADA = "ADA Standards of Care"
_KDIGO = "KDIGO"

#: One cell per microlitre, and lakhs, expressed in thousands per microlitre.
_COUNT = {"/ul": 0.001, "10^5/ul": 100.0}

SPECS: tuple[ParamSpec, ...] = (
    # ---------------------------------------------------------------- CBC
    ParamSpec("hemoglobin", "Haemoglobin", CBC, "g/dl", loinc="718-7",
              aliases=("hb", "hgb", "haemoglobin", "hemoglobin", "hb%"),
              alt_units={"g/l": 0.1},
              critical_low=7.0, critical_high=20.0),
    ParamSpec("rbc", "Red blood cell count", CBC, "10^6/ul", loinc="789-8",
              aliases=("rbc", "rbc count", "total rbc count", "red blood cell count",
"erythrocyte count", "total rbc", "r.b.c. count",
                       "rbc total"),
              alt_units={"/ul": 1e-6, "10^5/ul": 0.1}),
    ParamSpec("wbc", "White blood cell count", CBC, "10^3/ul", loinc="6690-2",
              aliases=("wbc", "wbc count", "tlc", "total leucocyte count",
                       "total leukocyte count", "total wbc count", "leucocyte count",
                       "leukocyte count", "white blood cell count", "w.b.c. count",
                       "total count", "wbc total", "total leucocytes count",
                       "total leucocyte count tlc"),
              alt_units=_COUNT,
              critical_low=2.0, critical_high=30.0),
    ParamSpec("platelets", "Platelet count", CBC, "10^3/ul", loinc="777-3",
              aliases=("platelet count", "plt", "platelets", "thrombocyte count",
                       "platelet", "total platelet count", "platelets count"),
              alt_units=_COUNT,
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
                       "mean corpuscular haemoglobin", "mean corpuscular hb",
                       "mean cell haemoglobin", "mean cell hemoglobin")),
    ParamSpec("mchc", "MCHC", CBC, "g/dl", loinc="786-4",
              aliases=("mchc", "mean corpuscular hemoglobin concentration",
                       "mean corpuscular haemoglobin concentration",
                       "mean corpuscular hb concentration", "mean corpuscular hb conc",
                       "mean cell haemoglobin concentration",
                       "mean cell hemoglobin concentration")),
    ParamSpec("rdw", "RDW", CBC, "%", loinc="788-0",
              aliases=("rdw", "rdw-cv", "rdw cv", "red cell distribution width",
                       "red cell distribution width cv", "rdw cv %")),
    ParamSpec("neutrophils", "Neutrophils", CBC, "%", loinc="770-8",
              aliases=("neutrophils", "neutrophil", "polymorphs", "segmented neutrophils",
                       "polymorphonuclear leukocytes", "granulocytes")),
    ParamSpec("lymphocytes", "Lymphocytes", CBC, "%", loinc="736-9",
              aliases=("lymphocytes", "lymphocyte")),
    ParamSpec("monocytes", "Monocytes", CBC, "%", loinc="5905-5",
              aliases=("monocytes", "monocyte")),
    ParamSpec("eosinophils", "Eosinophils", CBC, "%", loinc="713-8",
              aliases=("eosinophils", "eosinophil")),
    ParamSpec("basophils", "Basophils", CBC, "%", loinc="706-2",
              aliases=("basophils", "basophil")),
    ParamSpec("abs_neutrophils", "Neutrophil count", CBC, "10^3/ul", loinc="751-8",
              aliases=("absolute neutrophil count", "anc", "neutrophils absolute",
                       "absolute neutrophils", "neutrophil count"),
              alt_units=_COUNT),
    ParamSpec("abs_lymphocytes", "Lymphocyte count", CBC, "10^3/ul", loinc="731-0",
              aliases=("absolute lymphocyte count", "alc", "lymphocytes absolute",
                       "absolute lymphocytes", "lymphocyte count"),
              alt_units=_COUNT),
    ParamSpec("abs_monocytes", "Monocyte count", CBC, "10^3/ul", loinc="742-7",
              aliases=("absolute monocyte count", "amc", "monocytes absolute",
                       "absolute monocytes", "monocyte count"),
              alt_units=_COUNT),
    ParamSpec("abs_eosinophils", "Eosinophil count", CBC, "10^3/ul", loinc="711-2",
              aliases=("absolute eosinophil count", "aec", "eosinophils absolute",
                       "absolute eosinophils", "eosinophil count"),
              alt_units=_COUNT),
    ParamSpec("abs_basophils", "Basophil count", CBC, "10^3/ul", loinc="704-7",
              aliases=("absolute basophil count", "abc", "basophils absolute",
                       "absolute basophils", "basophil count"),
              alt_units=_COUNT),
    ParamSpec("mpv", "Mean platelet volume", CBC, "fl", loinc="32623-1",
              aliases=("mpv", "mean platelet volume")),

    # -------------------------------------------------------------- Lipid
    ParamSpec("total_cholesterol", "Total cholesterol", LIPID, "mg/dl",
              loinc="2093-3",
              aliases=("total cholesterol", "cholesterol total", "cholesterol",
                       "serum cholesterol", "t.cholesterol",
                       "total cholesterol tc"),
              alt_units={"mmol/l": 38.67},
              bands=(Band(200, Tier.IN_RANGE, "desirable"),
                     Band(240, Tier.BORDERLINE, "borderline high"),
                     Band(None, Tier.OUT_OF_RANGE, "high")),
              band_source=_NCEP, fallback_high=200.0),
    ParamSpec("ldl", "LDL cholesterol", LIPID, "mg/dl", loinc="13457-7",
              aliases=("ldl", "ldl cholesterol", "ldl-c", "l.d.l cholesterol",
                       "ldl cholesterol calculated", "cholesterol ldl",
                       "ldl cholesterol direct", "ldl direct",
                       "low density lipoprotein", "cholesterol ldl direct"),
              alt_units={"mmol/l": 38.67},
              bands=(Band(100, Tier.IN_RANGE, "optimal"),
                     Band(130, Tier.IN_RANGE, "near optimal"),
                     Band(160, Tier.BORDERLINE, "borderline high"),
                     Band(190, Tier.OUT_OF_RANGE, "high"),
                     Band(None, Tier.OUT_OF_RANGE, "very high")),
              band_source=_NCEP, fallback_high=130.0),
    ParamSpec("hdl", "HDL cholesterol", LIPID, "mg/dl", loinc="2085-9",
              aliases=("hdl", "hdl cholesterol", "hdl-c", "h.d.l cholesterol",
                       "cholesterol hdl", "hdl cholesterol direct", "hdl direct",
                       "high density lipoprotein", "cholesterol hdl direct"),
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
              aliases=("vldl", "vldl cholesterol", "v.l.d.l cholesterol",
                       "cholesterol vldl"),
              alt_units={"mmol/l": 38.67}),
    ParamSpec("non_hdl", "Non-HDL cholesterol", LIPID, "mg/dl", loinc="43396-1",
              aliases=("non-hdl cholesterol", "non hdl", "cholesterol non hdl",
                       "non hdl c"),
              alt_units={"mmol/l": 38.67}),
    ParamSpec("chol_hdl_ratio", "Total cholesterol to HDL ratio", LIPID, "",
              loinc="9830-1",
              aliases=("tc/hdl ratio", "cholesterol/hdl ratio", "chol/hdl ratio",
                       "total cholesterol/hdl ratio", "tc/hdl cholesterol ratio",
                       "cholesterol hdl ratio", "total cholesterol/hdl",
                       "tc/hdl", "chol/hdl")),

    # ------------------------------------------------------------ Thyroid
    ParamSpec("tsh", "TSH", THYROID, "uiu/ml", loinc="3016-3",
              aliases=("tsh", "thyroid stimulating hormone",
                       "tsh - ultrasensitive", "s.tsh", "tsh ultrasensitive",
                       "ultrasensitive tsh", "tsh 3rd generation",
                       "thyroid stimulating hormone ultrasensitive"),
              alt_units={"uiu/l": 0.001}),
    ParamSpec("t3", "Total T3", THYROID, "ng/dl", loinc="3053-6",
              aliases=("t3", "total t3", "tri-iodothyronine", "triiodothyronine",
                       "t3 total", "total triiodothyronine",
                       "triiodothyronine total"),
              alt_units={"ng/ml": 100.0, "nmol/l": 65.1}),
    ParamSpec("t4", "Total T4", THYROID, "ug/dl", loinc="3026-2",
              aliases=("t4", "total t4", "thyroxine", "t4 total", "total thyroxine",
                       "thyroxine total"),
              alt_units={"nmol/l": 0.0777, "ng/ml": 0.1}),
    ParamSpec("ft3", "Free T3", THYROID, "pg/ml", loinc="3051-0",
              aliases=("ft3", "free t3", "free tri-iodothyronine",
                       "free triiodothyronine", "t3 free"),
              alt_units={"pmol/l": 0.651, "ng/dl": 10.0}),
    ParamSpec("ft4", "Free T4", THYROID, "ng/dl", loinc="3024-7",
              aliases=("ft4", "free t4", "free thyroxine", "t4 free"),
              alt_units={"pmol/l": 0.0777, "pg/ml": 0.1}),

    # ---------------------------------------------------------- Glycaemic
    ParamSpec("hba1c", "HbA1c", GLYCAEMIC, "%", loinc="4548-4",
              aliases=("hba1c", "hb a1c", "glycated hemoglobin",
                       "glycated haemoglobin", "glycosylated hemoglobin",
                       "glycosylated haemoglobin", "a1c", "hemoglobin a1c",
                       "haemoglobin a1c", "hba1c glycosylated haemoglobin",
                       "hba1c glycated hemoglobin"),
              alt_units={"mmol/mol": (0.09148, 2.152)},   # NGSP from IFCC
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
                       "blood sugar fasting", "s.glucose fasting",
                       "fasting blood glucose", "glucose fasting blood",
                       "blood glucose fasting", "glucose fasting plasma",
                       "sugar fasting", "glucose f", "glucose fasting fbs"),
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
                       "post prandial glucose", "2 hour post prandial",
                       "postprandial glucose", "blood glucose post prandial",
                       "glucose pp", "blood sugar post prandial",
                       "post prandial plasma glucose", "glucose pp 2 hours",
                       "post prandial blood glucose"),
              alt_units={"mmol/l": 18.016},
              critical_low=50.0, critical_high=400.0),
    ParamSpec("random_glucose", "Random blood glucose", GLYCAEMIC, "mg/dl",
              loinc="2345-7",
              # A bare "Glucose" lands here: we cannot know it was fasting, so
              # the fasting scale must not be applied to it.
              aliases=("random blood sugar", "rbs", "glucose random",
                       "random glucose", "random blood glucose", "glucose",
                       "blood sugar", "blood glucose", "blood sugar random",
                       "random plasma glucose", "plasma glucose"),
              alt_units={"mmol/l": 18.016},
              critical_low=50.0, critical_high=400.0),
    ParamSpec("avg_glucose", "Estimated average glucose", GLYCAEMIC, "mg/dl",
              loinc="27353-2",
              aliases=("estimated average glucose", "eag", "mean plasma glucose",
                       "average blood glucose", "mean blood glucose",
                       "estimated average glucose eag", "abg"),
              alt_units={"mmol/l": 18.016}),

    # ---------------------------------------------------------------- LFT
    ParamSpec("total_bilirubin", "Total bilirubin", LFT, "mg/dl", loinc="1975-2",
              aliases=("total bilirubin", "bilirubin total", "s.bilirubin total",
                       "bilirubin (total)", "serum bilirubin", "bilirubin"),
              alt_units={"umol/l": 1 / 17.1},
              critical_high=15.0),
    ParamSpec("direct_bilirubin", "Direct bilirubin", LFT, "mg/dl", loinc="1968-7",
              aliases=("direct bilirubin", "bilirubin direct", "conjugated bilirubin",
                       "bilirubin (direct)", "bilirubin conjugated"),
              alt_units={"umol/l": 1 / 17.1}),
    ParamSpec("indirect_bilirubin", "Indirect bilirubin", LFT, "mg/dl",
              loinc="1971-1",
              aliases=("indirect bilirubin", "bilirubin indirect",
                       "unconjugated bilirubin", "bilirubin unconjugated"),
              alt_units={"umol/l": 1 / 17.1}),
    ParamSpec("ast", "AST (SGOT)", LFT, "u/l", loinc="1920-8",
              aliases=("ast", "sgot", "ast (sgot)", "sgot (ast)",
                       "aspartate aminotransferase", "ast/sgot", "sgot/ast",
                       "aspartate transaminase", "ast sgot", "sgot ast",
                       "serum glutamic oxaloacetic transaminase",
                       "aspartate aminotransferase ast",
                       "aspartate aminotransferase ast sgot")),
    ParamSpec("alt", "ALT (SGPT)", LFT, "u/l", loinc="1742-6",
              aliases=("alt", "sgpt", "alt (sgpt)", "sgpt (alt)",
                       "alanine aminotransferase", "alt/sgpt", "sgpt/alt",
                       "alanine transaminase", "alt sgpt", "sgpt alt",
                       "serum glutamic pyruvic transaminase",
                       "alanine aminotransferase alt",
                       "alanine aminotransferase alt sgpt")),
    ParamSpec("alp", "Alkaline phosphatase", LFT, "u/l", loinc="6768-6",
              aliases=("alp", "alkaline phosphatase", "s.alkaline phosphatase",
                       "sap")),
    ParamSpec("ggt", "GGT", LFT, "u/l", loinc="2324-2",
              aliases=("ggt", "gamma gt", "gamma glutamyl transferase",
                       "gamma-glutamyl transferase", "ggtp",
                       "gamma glutamyl transpeptidase", "gamma gt ggt")),
    ParamSpec("total_protein", "Total protein", LFT, "g/dl", loinc="2885-2",
              aliases=("total protein", "s.total protein", "protein total",
                       "total proteins", "proteins total"),
              alt_units={"g/l": 0.1}),
    ParamSpec("albumin", "Albumin", LFT, "g/dl", loinc="1751-7",
              aliases=("albumin", "s.albumin", "serum albumin"),
              alt_units={"g/l": 0.1}),
    ParamSpec("globulin", "Globulin", LFT, "g/dl", loinc="2336-6",
              aliases=("globulin", "s.globulin", "globulins"),
              alt_units={"g/l": 0.1}),
    ParamSpec("ag_ratio", "Albumin to globulin ratio", LFT, "", loinc="1759-0",
              aliases=("a/g ratio", "ag ratio", "albumin/globulin ratio",
                       "albumin globulin ratio", "a:g ratio", "a : g ratio")),
    ParamSpec("ldh", "LDH", LFT, "u/l", loinc="2532-0",
              aliases=("ldh", "lactate dehydrogenase", "lactic dehydrogenase",
                       "lactate dehydrogenase ldh")),

    # ---------------------------------------------------------------- KFT
    ParamSpec("urea", "Urea", KFT, "mg/dl", loinc="3094-0",
              aliases=("urea", "blood urea", "s.urea", "serum urea"),
              alt_units={"mmol/l": 6.006}),
    ParamSpec("bun", "Blood urea nitrogen", KFT, "mg/dl", loinc="6299-2",
              aliases=("bun", "blood urea nitrogen", "urea nitrogen",
                       "urea nitrogen blood", "blood urea nitrogen bun"),
              alt_units={"mmol/l": 2.801}),
    ParamSpec("creatinine", "Creatinine", KFT, "mg/dl", loinc="2160-0",
              aliases=("creatinine", "s.creatinine", "serum creatinine",
                       "creatinine serum", "creatinine blood"),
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
    ParamSpec("bicarbonate", "Bicarbonate", KFT, "mmol/l", loinc="1963-8",
              aliases=("bicarbonate", "hco3", "hco3-", "total co2", "tco2",
                       "serum bicarbonate"),
              alt_units={"meq/l": 1.0}),
    ParamSpec("calcium", "Calcium", KFT, "mg/dl", loinc="17861-6",
              aliases=("calcium", "total calcium", "s.calcium", "serum calcium"),
              alt_units={"mmol/l": 4.008},
              critical_low=6.0, critical_high=13.0),
    ParamSpec("magnesium", "Magnesium", KFT, "mg/dl", loinc="19123-9",
              aliases=("magnesium", "mg", "mg++", "serum magnesium"),
              alt_units={"mmol/l": 2.431, "meq/l": 1.2155},
              critical_low=1.0),
    ParamSpec("phosphorus", "Phosphorus", KFT, "mg/dl", loinc="2777-1",
              aliases=("phosphorus", "phosphate", "inorganic phosphorus",
                       "serum phosphorus", "phosphorus inorganic",
                       "inorganic phosphate"),
              alt_units={"mmol/l": 3.097},
              critical_low=1.2),
    ParamSpec("egfr", "eGFR", KFT, "ml/min", loinc="98979-8",
              aliases=("egfr", "estimated gfr", "gfr estimated",
                       "estimated glomerular filtration rate",
                       "glomerular filtration rate", "gfr", "egfr ckd epi",
                       "estimated glomerular filtration rate egfr"),
              bands=(Band(15, Tier.OUT_OF_RANGE, "lowest"),
                     Band(30, Tier.OUT_OF_RANGE, "severely decreased"),
                     Band(45, Tier.OUT_OF_RANGE, "moderately to severely decreased"),
                     Band(60, Tier.BORDERLINE, "mildly to moderately decreased"),
                     Band(90, Tier.IN_RANGE, "mildly decreased"),
                     Band(None, Tier.IN_RANGE, "normal or high")),
              band_source=_KDIGO, lower_is_worse=True, fallback_low=60.0),

    # -------------------------------------------------- Vitamins and iron
    ParamSpec("vitamin_d", "Vitamin D", VITAMINS, "ng/ml", loinc="62292-8",
              aliases=("vitamin d", "25-oh vitamin d", "vitamin d 25-oh",
                       "vitamin d total", "25 hydroxy vitamin d",
                       "vitamin d 25 hydroxy", "25-hydroxyvitamin d",
                       "25-oh vitamin d total", "vitamin d3", "vit d",
                       "25 hydroxy vitamin d total", "vitamin d 25 oh total",
                       "25 oh cholecalciferol", "vitamin d 25 - hydroxy"),
              alt_units={"nmol/l": 1 / 2.496}),
    ParamSpec("vitamin_b12", "Vitamin B12", VITAMINS, "pg/ml", loinc="2132-9",
              aliases=("vitamin b12", "vitamin b-12", "b12", "vit b12",
                       "cyanocobalamin", "cobalamin", "vitamin b12 level",
                       "vitamin b12 cyanocobalamin"),
              alt_units={"pmol/l": 1.355}),
    ParamSpec("folate", "Folate", VITAMINS, "ng/ml", loinc="2284-8",
              aliases=("folate", "folic acid", "serum folate", "vitamin b9",
                       "folic acid serum", "folate folic acid"),
              alt_units={"nmol/l": 1 / 2.266}),
    ParamSpec("ferritin", "Ferritin", VITAMINS, "ng/ml", loinc="2276-4",
              aliases=("ferritin", "serum ferritin")),
    ParamSpec("iron", "Iron", VITAMINS, "ug/dl", loinc="2498-4",
              aliases=("iron", "serum iron", "iron total"),
              alt_units={"umol/l": 5.587}),
    ParamSpec("tibc", "Iron-binding capacity (TIBC)", VITAMINS, "ug/dl",
              loinc="2500-7",
              aliases=("tibc", "total iron binding capacity",
                       "total iron-binding capacity",
                       "iron binding capacity total",
                       "total iron binding capacity tibc"),
              alt_units={"umol/l": 5.587}),
    ParamSpec("transferrin_sat", "Transferrin saturation", VITAMINS, "%",
              loinc="2502-3",
              aliases=("transferrin saturation", "iron saturation",
                       "% saturation", "% transferrin saturation", "tsat",
                       "saturation of transferrin", "percent saturation",
                       "transferrin saturation %")),

    # ------------------------------------------------------- Inflammation
    ParamSpec("esr", "ESR", INFLAMMATION, "mm/hr", loinc="30341-2",
              aliases=("esr", "erythrocyte sedimentation rate",
                       "erythrocyte sedimentation rate esr", "esr westergren",
                       "sedimentation rate", "e.s.r.")),
    ParamSpec("crp", "C-reactive protein", INFLAMMATION, "mg/l", loinc="1988-5",
              aliases=("crp", "c-reactive protein", "c reactive protein crp",
                       "crp quantitative", "c reactive protein quantitative"),
              alt_units={"mg/dl": 10.0, "ug/ml": 1.0}),
    ParamSpec("hs_crp", "High-sensitivity CRP", INFLAMMATION, "mg/l",
              loinc="30522-7",
              aliases=("hs-crp", "hscrp", "high sensitivity crp",
                       "high sensitivity c-reactive protein", "crp hs",
                       "cardio crp", "high sensitivity c reactive protein hs crp",
                       "hs c reactive protein"),
              alt_units={"mg/dl": 10.0, "ug/ml": 1.0}),

    # ----------------------------------------------------------- Clotting
    ParamSpec("pt", "Prothrombin time", CLOTTING, "s", loinc="5902-2",
              aliases=("prothrombin time", "pt", "prothrombin time pt",
                       "pt patient", "prothrombin time patient",
                       "prothrombin time test")),
    ParamSpec("inr", "INR", CLOTTING, "", loinc="6301-6",
              aliases=("inr", "pt inr", "international normalized ratio",
                       "international normalised ratio", "pt/inr",
                       "international normalized ratio inr"),
              critical_high=5.0),
    ParamSpec("aptt", "Activated partial thromboplastin time", CLOTTING, "s",
              loinc="14979-9",
              aliases=("aptt", "activated partial thromboplastin time", "ptt",
                       "activated partial thromboplastin time aptt",
                       "partial thromboplastin time", "aptt patient")),
)

#: The same cells are reported as a share and as a count, often under one name.
#: The unit says which it is, so the unit picks the parameter.
SIBLING: dict[str, str] = {
    "neutrophils": "abs_neutrophils", "lymphocytes": "abs_lymphocytes",
    "monocytes": "abs_monocytes", "eosinophils": "abs_eosinophils",
    "basophils": "abs_basophils",
}
SIBLING.update({count: share for share, count in tuple(SIBLING.items())})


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


#: Words describing how a test was run. They follow a name, or sit in brackets
#: after it, and never change which test it is.
METHODS = frozenset("""
    photometry photometric spectrophotometry colorimetric colorimetry
    cyanmethemoglobin cyanmeth sls impedance electrical flowcytometry flow
    cytometry automated analyzer analyser calculated calculation computed
    derived measured hplc ise indirect-ise direct-ise clia eclia cmia elisa
    ifcc uv kinetic enzymatic enzymatic-colorimetric god-pod god pod chod-pap
    chod-pod gpo-pod gpo-pap jaffe jaffes jaffe's urease uricase biuret bcg
    diazo diazonium arsenazo hexokinase immunoturbidimetry immunoturbidimetric
    turbidimetry nephelometry westergren microscopy edta fluoride heparin
    whole-blood method end-point endpoint chemiluminescence
    electrochemiluminescence immunoassay ion-selective electrode vcs laser
    optical
""".split())

#: Sample names that do not change the meaning of a blood test.
_SAMPLES = frozenset(("serum", "plasma", "blood", "whole blood", "edta",
                      "edta blood", "edta whole blood", "s", "p", "b",
                      "serum/plasma", "fluoride plasma", "citrated plasma",
                      "quantitative", "level", "test"))
_SUFFIX = re.compile(
    r"(?:[\s,]+|\s*-\s*)(?:whole blood|serum|plasma|blood|edta|levels?|"
    r"estimation|quantitative)$")
_BRACKETS = re.compile(
    r"^(?P<outside>.+?)\s*[\(\[](?P<inside>[^()\[\]]+)[\)\]]$")


def is_method(text: str) -> bool:
    """True when every word describes a laboratory method."""
    words = [w for w in re.split(r"[\s,/&+().\[\]]+", text.strip().lower()) if w]
    return bool(words) and all(w in METHODS for w in words)


def _loose(key: str) -> str:
    """Drop punctuation, so "Cholesterol - HDL" and "Cholesterol, HDL" agree."""
    return " ".join(re.findall(r"[a-z0-9]+", key))


_BY_ALIAS: dict[str, ParamSpec] = {}
_BY_LOOSE: dict[str, ParamSpec] = {}
for _spec in SPECS:
    for _alias in (_spec.code, _spec.display, *_spec.aliases):
        _BY_ALIAS.setdefault(_key(_alias), _spec)
        _BY_LOOSE.setdefault(_loose(_key(_alias)), _spec)

BY_CODE: dict[str, ParamSpec] = {s.code: s for s in SPECS}


def _exact(key: str) -> ParamSpec | None:
    return _BY_ALIAS.get(key) or _BY_LOOSE.get(_loose(key))


def lookup(label: str) -> ParamSpec | None:
    """Find the parameter a printed label refers to, or None if unknown.

    Unknown is a normal outcome, and the safe one. Anything in the label that
    is not understood blocks the match: "Albumin (Urine)" must never be judged
    as blood albumin, so a bracketed word is only ignored when it is a method,
    a blood sample type, or another name for the same test.
    """
    key = _key(label)
    if not key:
        return None
    spec = _exact(key)
    if spec is not None:
        return spec

    shorter = _SUFFIX.sub("", key).strip(" ,.-")
    if shorter and shorter != key:
        return lookup(shorter)

    # "Haemoglobin Photometry": some labs print the method beside the name.
    words = key.split()
    if len(words) > 1 and is_method(words[-1]):
        return lookup(" ".join(words[:-1]))

    m = _BRACKETS.match(key)
    if m is None:
        return None
    outside, inside = m["outside"].strip(" ,.-"), m["inside"].strip()
    spec = _exact(_key(outside))
    if spec is None:
        return None
    harmless = (_exact(_key(inside)) is spec or inside in _SAMPLES
                or is_method(inside))
    return spec if harmless else None


def to_canonical(spec: ParamSpec, value: float, unit_token: str | None
                 ) -> float | None:
    """Convert a value into the parameter's canonical unit.

    Returns None when the unit is missing or not one this parameter accepts,
    which the classifier turns into Tier.UNKNOWN rather than a guess.
    """
    if unit_token is None:
        # A ratio has no unit to print, so a missing one is not a gap.
        return value if spec.unit == "" else None
    if unit_token == spec.unit:
        return value
    factor = spec.alt_units.get(unit_token)
    if factor is None:
        return None
    if isinstance(factor, tuple):
        scale, offset = factor
        return value * scale + offset
    return value * factor
