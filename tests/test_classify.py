import pytest

from labexplain.classify import classify, summarise
from labexplain.models import (Observation, RangeSource, RawResult, RefRange,
                               Tier)
from labexplain.parameters import lookup


def obs(label, value, low=None, high=None, source=RangeSource.REPORT):
    """Build an Observation for `label` with an optional printed range."""
    spec = lookup(label)
    assert spec is not None, f"test refers to unknown parameter {label!r}"
    ref = RefRange(low, high, source) if (low, high) != (None, None) else None
    return Observation(
        code=spec.code, display=spec.display, panel=spec.panel,
        value=value, unit=spec.unit, ref=ref,
        raw=RawResult(label, str(value), spec.unit, f"{low} - {high}"),
    )


class TestPrintedRange:
    def test_inside_range_is_green(self):
        f = classify(obs("Haemoglobin", 14.2, 13.0, 17.0))
        assert f.tier is Tier.IN_RANGE
        assert f.colour == "green"
        assert f.direction is None

    def test_below_range(self):
        f = classify(obs("Haemoglobin", 11.4, 13.0, 17.0))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.direction == "low"
        assert "below" in f.reason

    def test_above_range(self):
        f = classify(obs("MCV", 103.0, 83.0, 101.0))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.direction == "high"

    def test_bounds_are_inclusive(self):
        assert classify(obs("Haemoglobin", 13.0, 13.0, 17.0)).tier is Tier.IN_RANGE
        assert classify(obs("Haemoglobin", 17.0, 13.0, 17.0)).tier is Tier.IN_RANGE

    def test_open_upper_bound(self):
        f = classify(obs("HDL Cholesterol", 38.0, 40.0, None))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.direction == "low"

    def test_reason_names_the_report_as_the_source(self):
        f = classify(obs("Haemoglobin", 11.4, 13.0, 17.0))
        assert "your report" in f.reason

    def test_builtin_range_says_so(self):
        f = classify(obs("Haemoglobin", 11.4, 13.0, 17.0,
                         source=RangeSource.BUILTIN))
        assert "our reference table" in f.reason


class TestNoRange:
    def test_no_range_and_no_bands_is_unknown_not_a_guess(self):
        f = classify(obs("MCV", 90.0))
        assert f.tier is Tier.UNKNOWN
        assert f.colour == "grey"

    def test_unknown_parameter_with_a_range_still_classifies(self):
        # A parameter outside our dictionary can still be judged against the
        # range the lab printed next to it.
        spec_free = Observation(
            code="not_in_dictionary", display="Vitamin B12", panel="Other",
            value=180.0, unit="pg/ml",
            ref=RefRange(211.0, 911.0, RangeSource.REPORT),
            raw=RawResult("Vitamin B12", "180", "pg/mL", "211 - 911"),
        )
        f = classify(spec_free)
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.direction == "low"


class TestCriticalValues:
    def test_critical_low_haemoglobin(self):
        f = classify(obs("Haemoglobin", 6.2, 13.0, 17.0))
        assert f.tier is Tier.CRITICAL
        assert f.direction == "low"

    def test_critical_high_potassium(self):
        f = classify(obs("Potassium", 6.8, 3.5, 5.1))
        assert f.tier is Tier.CRITICAL
        assert f.direction == "high"

    def test_critical_bounds_are_inclusive(self):
        # Exactly at the limit must trigger: the safety path errs towards firing
        assert classify(obs("Potassium", 6.0, 3.5, 5.1)).tier is Tier.CRITICAL
        assert classify(obs("Haemoglobin", 7.0, 13.0, 17.0)).tier is Tier.CRITICAL

    def test_just_inside_the_critical_limit_is_merely_out_of_range(self):
        f = classify(obs("Potassium", 5.9, 3.5, 5.1))
        assert f.tier is Tier.OUT_OF_RANGE

    def test_critical_wins_even_when_the_printed_range_would_allow_it(self):
        # A mis-parsed or unusually wide printed range must not mask a panic value
        f = classify(obs("Potassium", 7.5, 2.0, 9.0))
        assert f.tier is Tier.CRITICAL

    def test_critical_wins_over_a_guideline_band(self):
        f = classify(obs("Fasting Blood Sugar", 450.0, 70.0, 100.0))
        assert f.tier is Tier.CRITICAL
        assert f.is_critical is True


class TestGuidelineBands:
    def test_hba1c_normal(self):
        f = classify(obs("HbA1c", 5.2))
        assert f.tier is Tier.IN_RANGE
        assert f.band_label == "normal"

    def test_hba1c_prediabetes_is_amber(self):
        f = classify(obs("HbA1c", 6.0))
        assert f.tier is Tier.BORDERLINE
        assert f.colour == "amber"
        assert f.band_label == "prediabetes range"
        assert "ADA" in f.reason

    def test_hba1c_diabetes_range(self):
        f = classify(obs("HbA1c", 7.8))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.band_label == "diabetes range"

    def test_band_boundary_is_exclusive_upward(self):
        # 5.7 is the start of the prediabetes band, not the end of normal
        assert classify(obs("HbA1c", 5.69)).band_label == "normal"
        assert classify(obs("HbA1c", 5.7)).band_label == "prediabetes range"

    def test_ldl_borderline_high(self):
        f = classify(obs("LDL Cholesterol", 145.0))
        assert f.tier is Tier.BORDERLINE
        assert f.band_label == "borderline high"
        assert "NCEP" in f.reason

    def test_ldl_very_high(self):
        f = classify(obs("LDL Cholesterol", 210.0))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.band_label == "very high"

    def test_triglycerides_scale(self):
        assert classify(obs("Triglycerides", 120.0)).tier is Tier.IN_RANGE
        assert classify(obs("Triglycerides", 175.0)).tier is Tier.BORDERLINE
        assert classify(obs("Triglycerides", 300.0)).tier is Tier.OUT_OF_RANGE

    def test_hdl_has_no_bands_because_higher_is_better(self):
        # HDL must fall through to the printed range, not a "higher is worse" scale
        f = classify(obs("HDL Cholesterol", 72.0, 40.0, 60.0))
        assert f.band_label is None


class TestMoreCautiousWins:
    """Where the guideline and the printed range disagree, take the worse view."""

    def test_guideline_escalates_a_value_the_printed_range_calls_normal(self):
        # Some labs print 4.0-6.5 for HbA1c, which would call 6.0 normal.
        # ADA calls 6.0 prediabetes, and that is the more cautious reading.
        f = classify(obs("HbA1c", 6.0, 4.0, 6.5))
        assert f.tier is Tier.BORDERLINE

    def test_printed_range_escalates_a_value_the_guideline_calls_normal(self):
        # A lab whose assay flags LDL above 100 must be able to escalate
        f = classify(obs("LDL Cholesterol", 120.0, 0.0, 100.0))
        assert f.tier is Tier.OUT_OF_RANGE

    def test_the_guideline_label_survives_a_stricter_printed_range(self):
        # Tier comes from the stricter source; the guideline's wording is
        # context the user should still see, not something to discard.
        f = classify(obs("LDL Cholesterol", 146.0, None, 130.0))
        assert f.tier is Tier.OUT_OF_RANGE
        assert f.band_label == "borderline high"
        assert "printed on your report" in f.reason
        assert "NCEP ATP III" in f.reason

    def test_neither_source_can_talk_the_other_down(self):
        # Guideline says normal, printed range says normal -> normal
        f = classify(obs("HbA1c", 5.1, 4.0, 6.5))
        assert f.tier is Tier.IN_RANGE


class TestRefRangeValidation:
    def test_inverted_range_is_rejected(self):
        with pytest.raises(ValueError, match="inverted"):
            RefRange(17.0, 13.0, RangeSource.REPORT)

    def test_range_with_no_bounds_is_rejected(self):
        with pytest.raises(ValueError, match="at least one bound"):
            RefRange(None, None, RangeSource.REPORT)

    def test_describe_renders_cleanly(self):
        assert RefRange(13.0, 17.0, RangeSource.REPORT).describe("g/dl") == \
            "13 to 17 g/dl"
        assert RefRange(None, 200.0, RangeSource.REPORT).describe("mg/dl") == \
            "up to 200 mg/dl"
        assert RefRange(40.0, None, RangeSource.REPORT).describe("mg/dl") == \
            "40 mg/dl and above"


class TestSummarise:
    def test_counts_by_tier(self):
        findings = [
            classify(obs("Haemoglobin", 14.2, 13.0, 17.0)),
            classify(obs("HbA1c", 6.0)),
            classify(obs("Potassium", 6.8, 3.5, 5.1)),
            classify(obs("MCV", 90.0)),
        ]
        counts = summarise(findings)
        assert counts["in_range"] == 1
        assert counts["borderline"] == 1
        assert counts["critical"] == 1
        assert counts["unknown"] == 1
        assert counts["out_of_range"] == 0
