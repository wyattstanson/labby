"""Line formats that real Indian reports use.

Every case here was either misread or silently dropped by the first version of
the parser. The two at the top are the ones that matter most: both turned an
ordinary result into "go to a hospital today".
"""
import pytest

from labexplain.classify import classify
from labexplain.extract import (near_miss, parse_line, parse_number,
                                to_observation)
from labexplain.models import RangeSource, RawResult, Tier
from labexplain.parameters import lookup


def judge(line, sex=None):
    raw = parse_line(line, sex=sex)
    assert raw is not None, f"not read: {line}"
    obs, why = to_observation(raw)
    assert obs is not None, f"{line}: {why}"
    return classify(obs)


class TestFalseAlarms:
    """A healthy person must never be told to go to hospital by a unit."""

    @pytest.mark.parametrize("line", [
        "Total Leucocyte Count 7200 /cumm 4000 - 11000",
        "Total Leucocyte Count 7,200 cells/cumm 4,000 - 11,000",
        "TLC 7200 cells/cu.mm 4000-11000",
        "WBC Count 7200 /uL 4000 - 11000",
        "WBC 7200 /mm3 4000 - 11000",
    ])
    def test_white_cells_printed_per_cubic_millimetre(self, line):
        f = judge(line)
        assert f.tier is Tier.IN_RANGE
        assert f.value == pytest.approx(7.2)

    def test_a_decimal_comma_is_not_read_as_a_thousands_comma(self):
        f = judge("Creatinine 1,1 mg/dL 0,7 - 1,3")
        assert f.value == pytest.approx(1.1) and f.tier is Tier.IN_RANGE

    def test_a_lone_decimal_comma_is_refused_rather_than_guessed(self):
        # The range uses points, so "1,1" could be a typo for 1.1 or 11.
        raw = parse_line("Creatinine 1,1 mg/dL 0.7 - 1.3")
        obs, why = to_observation(raw)
        assert obs is None and "comma" in why

    def test_a_unit_that_does_not_fit_the_printed_range_is_refused(self):
        # 7.2 with a range of 4 to 11 is thousands, whatever the unit says.
        obs, why = to_observation(parse_line("WBC 7.2 /cumm 4.0 - 11.0"))
        assert obs is None and "do not fit" in why

    def test_a_lost_decimal_point_is_refused_not_called_critical(self):
        obs, why = to_observation(parse_line("Haemoglobin 114 g/dL 13.0 - 17.0"))
        assert obs is None and "possible" in why

    def test_tsh_per_litre_is_not_read_as_per_millilitre(self):
        obs, _ = to_observation(RawResult("TSH", "2100", "uIU/L", "400 - 4000"))
        assert obs is not None and obs.value == pytest.approx(2.1)


class TestIndianFormats:
    @pytest.mark.parametrize("line,code,value", [
        ("Platelet Count 2.44 lakhs/cumm 1.5 - 4.1", "platelets", 244),
        ("Platelet Count 2.44 Lakh/cmm 1.5 - 4.1", "platelets", 244),
        ("Platelet Count 1,50,000 /cumm 1,50,000 - 4,10,000", "platelets", 150),
        ("Platelet Count 244000 cells/cumm 150000 - 410000", "platelets", 244),
        ("Total RBC Count 4.21 million/cumm 4.5 - 5.5", "rbc", 4.21),
        ("ESR 22 mm/hr 0 - 15", "esr", 22),
        ("ESR 22 mm 1st hr 0 - 15", "esr", 22),
        ("ESR (Westergren) 22 mm/1st hour 0 - 15", "esr", 22),
        ("Absolute Eosinophil Count 350 /cumm 40 - 440", "abs_eosinophils", 0.35),
    ])
    def test_value_is_read_in_the_right_unit(self, line, code, value):
        f = judge(line)
        assert f.code == code and f.value == pytest.approx(value)


class TestColumnOrder:
    @pytest.mark.parametrize("line", [
        "Haemoglobin 11.4 g/dL 13.0 - 17.0",
        "Haemoglobin 11.4 13.0 - 17.0 g/dL",
        "Haemoglobin g/dL 11.4 13.0 - 17.0",
        "Haemoglobin 11.4 g/dL 13.0 - 17.0 Photometry",
        "Haemoglobin 11.4 g/dL 13.0 - 17.0 L",
        "Haemoglobin 11.4 g/dL Photometry 13.0 - 17.0",
        "Haemoglobin (Photometry) 11.4 g/dL 13.0 - 17.0",
        "Haemoglobin (Hb) 11.4 g/dL 13.0 - 17.0",
        "Haemoglobin, Blood 11.4 g/dL 13.0 - 17.0",
        "Haemoglobin L 11.4 g/dL 13.0 - 17.0",
        "Haemoglobin 11.4L g/dL 13.0 - 17.0",
        "Haemoglobin 11.4 (L) g/dL (13.0 - 17.0)",
        "Haemoglobin : 11.4 gm % 13.0-17.0",
        "Haemoglobin 11.4 g/dL [13.0 - 17.0]",
        "Haemoglobin 11.4 g/dL Normal: 13.0 - 17.0",
    ])
    def test_every_layout_gives_the_same_answer(self, line):
        f = judge(line)
        assert (f.code, f.value) == ("hemoglobin", 11.4)
        assert f.tier is Tier.OUT_OF_RANGE and f.direction == "low"
        assert (f.observation.ref.low, f.observation.ref.high) == (13.0, 17.0)
        assert f.observation.ref.source is RangeSource.REPORT


class TestLabelledRanges:
    def test_a_normal_label_is_accepted(self):
        f = judge("HbA1c 6.1 % Non-diabetic: 4.0 - 5.6")
        assert f.observation.ref.high == 5.6

    def test_a_deficient_range_is_never_used_as_the_normal_range(self):
        # Read naively, 18 sits inside "< 20" and a deficiency looks fine.
        raw = parse_line("Vitamin D 18 ng/mL Deficient: < 20")
        obs, why = to_observation(raw)
        assert obs is not None and obs.ref is None
        assert classify(obs).tier is Tier.UNKNOWN
        assert "Deficient" in raw.range_note

    def test_the_normal_band_is_picked_out_of_several(self):
        f = judge("Vitamin D 18 ng/mL Deficient: < 20 Insufficient: 20 - 29 "
                  "Sufficient: 30 - 100")
        assert (f.observation.ref.low, f.observation.ref.high) == (30.0, 100.0)
        assert f.direction == "low"

    LINE = "Haemoglobin 12.4 g/dL Male: 13.0 - 17.0 Female: 12.0 - 15.0"

    def test_sex_specific_ranges_use_the_sex_on_the_report(self):
        assert judge(self.LINE, sex="male").direction == "low"
        assert judge(self.LINE, sex="female").tier is Tier.IN_RANGE

    def test_sex_specific_ranges_are_not_guessed_when_sex_is_unknown(self):
        f = judge(self.LINE)
        assert f.tier is Tier.UNKNOWN
        assert "men and women" in f.observation.raw.range_note


class TestLabels:
    @pytest.mark.parametrize("label,code", [
        ("Cholesterol, HDL", "hdl"), ("Cholesterol - LDL", "ldl"),
        ("Bilirubin, Total", "total_bilirubin"),
        ("Thyroid Stimulating Hormone (TSH)", "tsh"),
        ("Alkaline Phosphatase (ALP)", "alp"),
        ("Potassium, Serum", "potassium"), ("Creatinine Serum", "creatinine"),
        ("25-OH Vitamin D", "vitamin_d"), ("Vitamin B-12", "vitamin_b12"),
        ("Serum Glutamic Pyruvic Transaminase (SGPT)", "alt"),
        ("Neutrophils %", "neutrophils"),
        ("Glucose, Fasting", "fasting_glucose"),
        ("C-Reactive Protein (CRP)", "crp"),
    ])
    def test_common_ways_of_writing_a_test(self, label, code):
        spec = lookup(label)
        assert spec is not None and spec.code == code

    @pytest.mark.parametrize("label", [
        "Albumin (Urine)", "Urine Creatinine", "Creatinine, Urine",
        "Albumin Creatinine Ratio", "CSF Glucose", "Protein (Urine)",
    ])
    def test_a_different_sample_is_a_different_test(self, label):
        """Urine albumin judged as blood albumin would be a wrong answer."""
        assert lookup(label) is None

    def test_a_percentage_and_a_count_are_told_apart_by_unit(self):
        assert judge("Neutrophils 62 % 40 - 75").code == "neutrophils"
        assert judge("Neutrophils 5.2 10^3/uL 2.0 - 7.0").code == "abs_neutrophils"

    def test_digits_in_a_name_are_not_the_result(self):
        # The value column is empty. "12" belongs to the vitamin.
        assert parse_line("Vitamin B12 pg/mL 211 - 911") is None


class TestNumbers:
    @pytest.mark.parametrize("text,want", [
        ("11.4", 11.4), ("7,200", 7200), ("1,50,000", 150000),
        ("4,10,000", 410000), ("1,234,567", 1234567), ("<0.01", 0.01),
        ("> 1000", 1000), ("1,1", None), ("0,75", None), ("12,34", None),
        ("1,50,00", None), ("", None), ("abc", None),
    ])
    def test_grouping_is_only_accepted_when_it_is_real_grouping(self, text, want):
        assert parse_number(text) == want


class TestTestsWeDoNotKnow:
    """"My test is missing" was a common complaint about similar tools."""

    def test_it_is_compared_with_the_labs_own_range(self):
        f = judge("Homocysteine 18.2 umol/L 5.0 - 15.0")
        assert f.display == "Homocysteine"
        assert f.tier is Tier.OUT_OF_RANGE and f.direction == "high"

    def test_the_unit_is_shown_as_printed(self):
        assert judge("Anti TPO 60 IU/mL < 35").unit.lower() == "iu/ml"

    @pytest.mark.parametrize("line", [
        "Prediabetes 5.7 % 5.7 - 6.4",
        "Deficiency 10 ng/mL < 20",
        "Borderline High 220 mg/dL 200 - 239",
        "Reported: 02-12-2026",
        "Sample collected 02/12/2026 09:30 - 10:30",
    ])
    def test_interpretation_tables_and_headers_are_not_results(self, line):
        assert parse_line(line) is None


class TestNearMisses:
    """A line we recognise but cannot read is shown, not swallowed."""

    def test_a_known_test_with_an_unreadable_value_is_reported(self):
        line = "Haemoglobin 11.4/12.1 repeated g/dL see note 13"
        assert parse_line(line) is None
        assert near_miss(line) == "Haemoglobin"

    @pytest.mark.parametrize("line", [
        "Haemoglobin carries oxygen around the body and low levels mean "
        "fewer than 13 grams.",
        "Patient: A. Sharma", "Page 1 of 2", "", "LIPID PROFILE",
    ])
    def test_prose_and_headers_are_not_reported(self, line):
        assert near_miss(line) is None


class TestMethodBesideTheName:
    """Found by tools/benchmark.py: these rows were read, then lost, because
    "Haemoglobin Photometry" is not a test anyone knows."""

    @pytest.mark.parametrize("method", ["Photometry", "CLIA", "Calculated", "HPLC", "GPO-PAP"])
    def test_the_method_is_not_part_of_the_name(self, method):
        raw = parse_line(f"Haemoglobin {method} 11.4 g/dL 13.0 - 17.0")
        assert lookup(raw.label).code == "hemoglobin"

    def test_a_word_that_is_not_a_method_still_blocks_the_match(self):
        assert lookup("Albumin Urine") is None
        assert lookup("Haemoglobin Electrophoresis") is None
