"""The rule layers that sit beside the classifier: nuance, checks, derived
values and patterns. None of them may change a tier, and none may speak near a
critical value."""
import re

import pytest

from labexplain.copy import COPY
from labexplain.derived import egfr_2021
from labexplain.explain import MINOR_NOTICE
from labexplain.hindi import HINDI
from labexplain.models import RawResult, Tier, _num
from labexplain.nuance import chance_note, distance
from labexplain.parameters import SPECS
from labexplain.patient import Patient
from labexplain.pipeline import build_report
from labexplain.reference import change_limits
from labexplain.sample import sample_report

MAN = Patient(age=34, sex="male")


def report(*rows, patient=MAN):
    return build_report("t", [RawResult(*r) for r in rows], patient=patient)


def item(rep, code):
    return next(i for i in rep.explanation.items if i.finding.code == code)


class TestCopyIsComplete:
    def test_every_test_is_explained_in_both_languages(self):
        codes = {s.code for s in SPECS}
        assert set(COPY) == codes
        assert set(HINDI) == codes

    def test_no_text_in_either_language_contains_a_digit_of_its_own(self):
        # Digits inside a name (HbA1c, T3, B12) are not quantities.
        loose = re.compile(r"(?<![A-Za-z0-9])[0-9०-९]+(?![A-Za-z0-9])")
        bad = [c for c, e in COPY.items() for t in e.texts if loose.search(t)]
        bad += [c for c, h in HINDI.items()
                for t in (h.what, h.high, h.low, h.lifestyle) if t and loose.search(t)]
        assert bad == []

    def test_no_text_names_a_dose_or_tells_anyone_to_stop_a_medicine(self):
        banned = re.compile(r"\b(stop taking|start taking|increase your dose|mg|tablet a day)\b", re.I)
        assert [c for c, e in COPY.items() for t in e.texts if banned.search(t)] == []

    def test_hindi_never_says_you_have_a_disease(self):
        banned = ("आपको डायबिटीज़ है", "आपको एनीमिया है", "आप बीमार हैं")
        text = " ".join(t for h in HINDI.values() for t in h if t)
        assert not any(b in text for b in banned)


class TestProportion:
    @pytest.mark.parametrize("value,want", [
        ("12.9", "just"), ("12.4", "clearly"), ("8.2", "far")])
    def test_how_far_outside(self, value, want):
        rep = report(("Haemoglobin", value, "g/dL", "13.0 - 17.0"))
        assert distance(rep.findings[0]) == want

    def test_a_wide_range_does_not_make_half_the_limit_a_near_miss(self):
        low = report(("Ferritin", "11", "ng/mL", "22 - 322"))
        near = report(("Ferritin", "21", "ng/mL", "22 - 322"))
        assert (distance(low.findings[0]), distance(near.findings[0])) == ("clearly", "just")

    def test_the_headline_agrees_with_one_flag(self):
        rep = report(("Haemoglobin", "11", "g/dL", "13 - 17"), ("MCV", "85", "fL", "83 - 101"))
        assert "1 of 2 values sits outside" in rep.explanation.headline

    def test_flagged_results_come_first_inside_a_panel(self):
        rep = report(("Haemoglobin", "14", "g/dL", "13 - 17"), ("MCV", "85", "fL", "83 - 101"),
                     ("Serum Sodium", "140", "mEq/L", "136 - 145"),
                     ("Platelet Count", "110000", "/cumm", "150000 - 410000"))
        order = {panel: [i.finding.code for i in items] for panel, items in rep.grouped_items}
        assert order["CBC"] == ["platelets", "hemoglobin", "mcv"]
        assert len(order) == len(rep.grouped_items) == 2

    def test_a_result_at_the_edge_says_a_repeat_could_differ(self):
        near = item(report(("Haemoglobin", "12.8", "g/dL", "13.0 - 17.0")), "hemoglobin")
        away = item(report(("Haemoglobin", "10.1", "g/dL", "13.0 - 17.0")), "hemoglobin")
        assert near.near_limit and not away.near_limit
        assert near.finding.tier is away.finding.tier is Tier.OUT_OF_RANGE

    def test_a_critical_value_is_never_softened(self):
        rep = report(("Serum Potassium", "6.3", "mEq/L", "3.5 - 6.2"))
        it = item(rep, "potassium")
        assert it.finding.tier is Tier.CRITICAL
        assert not it.near_limit and it.distance is None
        assert it.skew is None and it.ask is None and it.lifestyle is None

    def test_the_chance_note_needs_a_long_report_and_no_emergency(self):
        rows = [(s.display, "100", "", "") for s in SPECS[:3]]
        assert chance_note(report(*rows).findings) is None
        assert "19 tests" not in (sample_report().chance or "")
        assert "14 tests" in sample_report().chance

    def test_guideline_band_supplies_the_limit_when_the_lab_range_does_not(self):
        rep = report(("HbA1c", "5.8", "%", "4.0 - 6.0"))
        assert rep.findings[0].tier is Tier.BORDERLINE
        assert distance(rep.findings[0]) == "just"


class TestChecks:
    ROWS = (("Haemoglobin", "14.1", "g/dL", "13.0 - 17.0"),
            ("Total RBC Count", "4.9", "mill/cumm", "4.5 - 5.5"),
            ("PCV", "42.0", "%", "40 - 50"), ("MCV", "85.7", "fL", "83 - 101"),
            ("MCH", "28.8", "pg", "27 - 32"), ("MCHC", "33.6", "g/dL", "31.5 - 34.5"))

    def test_a_consistent_report_passes(self):
        rep = report(*self.ROWS)
        assert len(rep.checks) == 3 and rep.failed_checks == []

    def test_one_swapped_digit_is_caught(self):
        # 14.1 read as 11.4 is plausible, has a unit and a range. Only the
        # arithmetic with its neighbours gives it away.
        rows = (("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0"), *self.ROWS[1:])
        failed = report(*rows).failed_checks
        assert {c.name for c in failed} == {"Haemoglobin per cell", "Haemoglobin packing"}
        assert all("hemoglobin" in c.codes for c in failed)

    def test_friedewald_is_not_checked_when_triglycerides_are_high(self):
        rep = report(("Total Cholesterol", "260", "mg/dL", "< 200"),
                     ("HDL Cholesterol", "35", "mg/dL", "> 40"),
                     ("LDL Cholesterol", "90", "mg/dL", "< 130"),
                     ("Triglycerides", "650", "mg/dL", "< 150"))
        assert rep.checks == []

    def test_white_cell_shares(self):
        good = report(("Neutrophils", "60", "%", "40 - 75"), ("Lymphocytes", "30", "%", "20 - 45"),
                      ("Monocytes", "6", "%", "2 - 10"), ("Eosinophils", "4", "%", "1 - 6"))
        bad = report(("Neutrophils", "80", "%", "40 - 75"), ("Lymphocytes", "30", "%", "20 - 45"),
                     ("Monocytes", "6", "%", "2 - 10"), ("Eosinophils", "4", "%", "1 - 6"))
        assert not good.failed_checks and len(bad.failed_checks) == 1


class TestDerived:
    @pytest.mark.parametrize("scr,age,sex,want", [
        (1.0, 50, "male", 92), (1.0, 50, "female", 69), (2.0, 70, "male", 35)])
    def test_egfr_matches_the_published_equation(self, scr, age, sex, want):
        # Worked by hand from the CKD-EPI 2021 formula on the NIDDK page.
        assert round(egfr_2021(scr, age, sex)) == want

    def test_egfr_needs_an_adult_with_a_known_age_and_sex(self):
        row = ("Serum Creatinine", "1.1", "mg/dL", "0.7 - 1.3")
        assert "egfr" in {d.code for d in report(row).derived}
        unknown = report(row, patient=Patient())
        assert unknown.derived == [] and unknown.wants_age_and_sex

    def test_the_labs_own_number_is_never_replaced(self):
        rep = report(("Serum Creatinine", "1.1", "mg/dL", "0.7 - 1.3"),
                     ("eGFR", "61", "mL/min/1.73 m2", "> 60"))
        assert "egfr" not in {d.code for d in rep.derived}

    def test_ldl_is_not_estimated_above_the_formulas_limit(self):
        def ldl(tg):
            rep = report(("Total Cholesterol", "220", "mg/dL", ""),
                         ("HDL Cholesterol", "40", "mg/dL", ""), ("Triglycerides", tg, "mg/dL", ""))
            return [d.value for d in rep.derived if d.code == "ldl"]
        assert ldl("150") == ["150"] and ldl("400") == []


class TestPatterns:
    def titles(self, *rows):
        return [p.title for p in report(*rows).patterns]

    def test_flags_that_are_one_story_are_told_as_one(self):
        rep = sample_report()
        first = rep.patterns[0]
        assert set(first.codes) >= {"hemoglobin", "mcv", "mch", "ferritin"}
        assert "ferritin is low as well" in first.text
        # and their separate questions collapse into one
        assert [q.about for q in rep.questions].count("MCV") == 0

    def test_direction_matters(self):
        assert self.titles(("Haemoglobin", "10", "g/dL", "13 - 17"),
                           ("MCV", "108", "fL", "83 - 101")) == ["Low haemoglobin with large red cells"]

    def test_in_range_results_make_no_pattern(self):
        assert self.titles(("Haemoglobin", "14", "g/dL", "13 - 17"), ("MCV", "90", "fL", "83 - 101")) == []

    def test_a_critical_value_joins_no_pattern(self):
        assert self.titles(("Haemoglobin", "5.0", "g/dL", "13 - 17"), ("MCV", "60", "fL", "83 - 101")) == []

    def test_no_pattern_diagnoses(self):
        import inspect
        from labexplain import patterns
        source = inspect.getsource(patterns.find_patterns)
        assert not re.search(r"you (?:have|are suffering)", source, re.I)


class TestChildren:
    def test_nothing_is_judged_for_a_minor(self):
        rep = report(("Haemoglobin", "6.5", "g/dL", "13 - 17"),
                     ("Serum Creatinine", "0.3", "mg/dL", "0.7 - 1.3"), patient=Patient(age=6, sex="female"))
        assert {f.tier for f in rep.findings} == {Tier.UNKNOWN}
        assert rep.patterns == rep.derived == rep.questions == []
        assert "doctor who treats children" in MINOR_NOTICE


class TestRepeatedRows:
    def test_two_different_results_for_one_test_are_called_out(self):
        rep = report(("Haemoglobin", "11.4", "g/dL", "13 - 17"), ("Haemoglobin", "14.1", "g/dL", "13 - 17"))
        assert "different result, 11.4" in rep.skipped[0][1]


class TestNumbers:
    @pytest.mark.parametrize("x,text", [
        (13.0, "13"), (0.45, "0.45"), (1500000.5, "1500000"), (0.00012, "0.00012"), (0, "0")])
    def test_never_in_exponent_form(self, x, text):
        assert _num(x) == text

    def test_an_odd_row_cannot_take_the_page_down(self):
        rep = report(("Tumour marker CA 125", "1500000.5", "U/mL", "0 - 35"),
                     ("Haemoglobin", "14", "g/dL", "13 - 17"))
        assert len(rep.explanation.items) == 2

    def test_change_limits_are_asymmetric_for_skewed_tests(self):
        up, down = change_limits("tsh")
        assert up > 60 and -50 < down < -35
