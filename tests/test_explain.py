import re

import pytest

from labexplain.classify import classify
from labexplain.copy import COPY
from labexplain.explain import URGENT_BANNER, TemplateExplainer
from labexplain.models import (Observation, RangeSource, RawResult, RefRange,
                               Tier)
from labexplain.parameters import lookup
from labexplain.verify import (InventedNumber, allowed_numbers, check,
                               find_invented_numbers)


def obs(label, value, low=None, high=None):
    spec = lookup(label)
    ref = RefRange(low, high, RangeSource.REPORT) if (low, high) != (None, None) else None
    return Observation(spec.code, spec.display, spec.panel, value, spec.unit, ref,
                       RawResult(label, str(value), spec.unit, f"{low} - {high}"))


def finding(label, value, low=None, high=None):
    return classify(obs(label, value, low, high))


class TestCopyTable:
    def test_no_copy_contains_a_digit(self):
        """The number-validator only means something if the copy is digit-free.

        Any number the reader sees must have come off their own report.
        """
        offenders = []
        for code, c in COPY.items():
            for field in (c.measures, c.high, c.low, c.lifestyle):
                if field and re.search(r"\d", field):
                    offenders.append((code, field))
        assert offenders == []

    def test_no_copy_makes_a_diagnosis(self):
        banned = re.compile(r"\byou (?:have|are suffering|are diabetic)\b", re.I)
        offenders = [code for code, c in COPY.items()
                     for f in (c.measures, c.high, c.low, c.lifestyle)
                     if f and banned.search(f)]
        assert offenders == []


class TestVerify:
    def test_allowed_numbers_include_value_and_range_bounds(self):
        f = finding("Haemoglobin", 11.4, 13.0, 17.0)
        allowed = allowed_numbers(f)
        assert 11.4 in allowed and 13.0 in allowed and 17.0 in allowed

    def test_allowed_numbers_include_critical_limits(self):
        assert 7.0 in allowed_numbers(finding("Haemoglobin", 11.4, 13.0, 17.0))

    def test_invented_number_is_caught(self):
        f = finding("Haemoglobin", 11.4, 13.0, 17.0)
        assert find_invented_numbers("Your result of 9.2 is low.", f) == ["9.2"]

    def test_measured_numbers_pass(self):
        f = finding("Haemoglobin", 11.4, 13.0, 17.0)
        assert find_invented_numbers("11.4 against 13.0 to 17.0", f) == []

    def test_digits_welded_to_letters_are_names_not_measurements(self):
        # "HbA1c", "Total T3" and "B12" are names. Reading the digit in them as
        # a quantity made the validator reject perfectly honest sentences.
        f = finding("HbA1c", 6.1)
        assert find_invented_numbers("HbA1c measures average sugar.", f) == []
        assert find_invented_numbers("Read alongside T3 and B12.", f) == []

    def test_digits_inside_a_unit_are_not_measurements(self):
        f = finding("Platelet Count", 244.0, 150.0, 410.0)
        text = "244 ×10³/µL is within the range of 150 to 410 ×10³/µL."
        assert find_invented_numbers(text, f) == []

    def test_an_invented_number_beside_a_unit_is_still_caught(self):
        f = finding("Platelet Count", 244.0, 150.0, 410.0)
        text = "A count of 95 ×10³/µL would be low."
        assert find_invented_numbers(text, f) == ["95"]

    def test_check_raises_with_a_useful_message(self):
        f = finding("Haemoglobin", 11.4, 13.0, 17.0)
        with pytest.raises(InventedNumber, match="hemoglobin"):
            check("Levels below 8.5 are concerning.", f)

    def test_check_returns_text_unchanged_when_clean(self):
        f = finding("Haemoglobin", 11.4, 13.0, 17.0)
        assert check("No numbers here.", f) == "No numbers here."


class TestTemplateExplainer:
    def setup_method(self):
        self.ex = TemplateExplainer()

    def test_in_range_says_what_it_measures_and_stops(self):
        item = self.ex.explain_one(finding("Haemoglobin", 14.2, 13.0, 17.0))
        assert "carries oxygen" in item.text
        assert "within the range" in item.text
        assert item.lifestyle is None

    def test_low_result_adds_the_direction_specific_explanation(self):
        item = self.ex.explain_one(finding("Haemoglobin", 11.4, 13.0, 17.0))
        assert "anaemia" in item.text
        assert "Iron deficiency" in item.text

    def test_high_result_uses_the_high_copy_not_the_low_copy(self):
        item = self.ex.explain_one(finding("Creatinine", 1.42, 0.7, 1.3))
        assert "clearing less than expected" in item.text
        assert "low muscle mass" not in item.text

    def test_lifestyle_shown_for_an_actionable_result(self):
        item = self.ex.explain_one(finding("Triglycerides", 180.0))
        assert item.lifestyle is not None and "Sugar" in item.lifestyle

    def test_no_lifestyle_advice_on_a_critical_value(self):
        item = self.ex.explain_one(finding("Fasting Blood Sugar", 450.0, 70.0, 100.0))
        assert item.finding.tier is Tier.CRITICAL
        assert item.lifestyle is None

    def test_critical_report_carries_the_fixed_banner(self):
        out = self.ex.explain([finding("Potassium", 6.8, 3.5, 5.1)])
        assert out.urgent == URGENT_BANNER
        assert "today" in out.urgent

    def test_non_critical_report_has_no_banner(self):
        out = self.ex.explain([finding("Haemoglobin", 14.2, 13.0, 17.0)])
        assert out.urgent is None

    def test_every_sentence_ends_cleanly(self):
        item = self.ex.explain_one(finding("Haemoglobin", 11.4, 13.0, 17.0))
        assert item.text.endswith(".")
        assert ".." not in item.text

    def test_unknown_parameter_still_gets_the_factual_sentence(self):
        o = Observation("vitamin_b12", "Vitamin B12", "Other", 180.0, "pg/ml",
                        RefRange(211.0, 911.0, RangeSource.REPORT),
                        RawResult("Vitamin B12", "180", "pg/mL", "211 - 911"))
        item = self.ex.explain_one(classify(o))
        assert "below the range" in item.text


class TestHeadline:
    def setup_method(self):
        self.ex = TemplateExplainer()

    def test_all_clear(self):
        out = self.ex.explain([finding("Haemoglobin", 14.2, 13.0, 17.0)])
        assert "All 1 values" in out.headline

    def test_names_the_flagged_parameters(self):
        out = self.ex.explain([
            finding("Haemoglobin", 11.4, 13.0, 17.0),
            finding("Platelet Count", 244.0, 150.0, 410.0),
        ])
        assert "1 of 2" in out.headline and "Haemoglobin" in out.headline

    def test_truncates_a_long_list(self):
        out = self.ex.explain([
            finding("Haemoglobin", 11.4, 13.0, 17.0),
            finding("Creatinine", 1.42, 0.7, 1.3),
            finding("Uric Acid", 7.8, 3.5, 7.2),
            finding("Triglycerides", 180.0, None, 150.0),
        ])
        assert "and 1 more" in out.headline

    def test_empty_report(self):
        out = self.ex.explain([])
        assert "could not read any results" in out.headline


class TestUnexplainedRowsSurvive:
    def test_skipped_rows_are_passed_through_with_reasons(self):
        out = TemplateExplainer().explain(
            [finding("Haemoglobin", 14.2, 13.0, 17.0)],
            [(RawResult("Vitamin B12", "180", "pg/mL", "211 - 911"),
              "not in our parameter list yet")],
        )
        assert out.unexplained == [("Vitamin B12", "not in our parameter list yet")]
