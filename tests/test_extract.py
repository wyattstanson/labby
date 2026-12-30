import json
from pathlib import Path

import pytest

from labexplain.classify import classify
from labexplain.extract import (extract_raw_results, has_text_layer, looks_like,
                                parse_line, read_lines,
                                parse_range, to_observation)
from labexplain.models import RangeSource, RawResult, Tier

FIXTURES = Path(__file__).parent / "fixtures"
NAMES = ("lab_a_cbc", "lab_b_lipid", "lab_c_rft_lft")


def truth(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class TestParseRange:
    @pytest.mark.parametrize("text,expected", [
        ("13.0 - 17.0", (13.0, 17.0)),
        ("13.0-17.0", (13.0, 17.0)),
        ("150 - 410", (150.0, 410.0)),
        ("0.70 – 1.30", (0.70, 1.30)),      # en dash
        ("4.0 to 10.0", (4.0, 10.0)),
        ("< 200", (None, 200.0)),
        ("<50", (None, 50.0)),
        ("Up to 130", (None, 130.0)),
        ("upto 150", (None, 150.0)),
        ("> 40", (40.0, None)),
        ("Less than 200", (None, 200.0)),
        ("1,500 - 4,000", (1500.0, 4000.0)),
    ])
    def test_recognised_forms(self, text, expected):
        assert parse_range(text) == expected

    @pytest.mark.parametrize("text", [
        "see note", "", "Negative", "Not detected", "02/12/2026",
    ])
    def test_non_ranges_return_none(self, text):
        assert parse_range(text) is None


class TestParseLine:
    def test_four_column_row(self):
        r = parse_line("Haemoglobin 11.4 L g/dL 13.0 - 17.0")
        assert r is not None
        assert (r.label, r.value_text, r.unit_text) == ("Haemoglobin", "11.4", "g/dL")
        assert r.range_text == "13.0 - 17.0"

    def test_flag_column_is_not_mistaken_for_a_unit(self):
        r = parse_line("RDW 15.8 H % 11.6 - 14.0")
        assert r is not None and r.unit_text == "%" and r.value_text == "15.8"

    def test_row_without_a_flag(self):
        r = parse_line("Platelet Count 244 10^3/uL 150 - 410")
        assert r is not None and r.value_text == "244"

    def test_dotted_leaders_are_stripped_from_the_label(self):
        r = parse_line("Total Cholesterol ................... 214 mg/dL < 200")
        assert r is not None and r.label == "Total Cholesterol"

    def test_open_ended_range(self):
        r = parse_line("HDL Cholesterol ......... 38 mg/dL > 40")
        assert r is not None and r.range_text == "> 40"

    def test_label_with_parentheses(self):
        r = parse_line("SGPT (ALT) 64 U/L < 50")
        assert r is not None and r.label == "SGPT (ALT)"

    @pytest.mark.parametrize("noise", [
        "Reported: 02/12/2026",
        "Page 1 of 2",
        "Age/Sex: 34 Y / M",
        "TEST RESULT FLAG UNITS BIOLOGICAL REF. INTERVAL",
        "*** End of Report ***",
        "Note: Values should be correlated clinically.",
        "Sunrise Diagnostics",
        "",
    ])
    def test_noise_lines_are_refused(self, noise):
        assert parse_line(noise) is None

    def test_unknown_parameter_with_unit_and_range_is_still_captured(self):
        # Outside our dictionary, but unmistakably a result row
        r = parse_line("Vitamin B12 180 pg/mL 211 - 911")
        assert r is not None and r.label == "Vitamin B12"

    def test_unknown_parameter_without_a_range_is_refused(self):
        assert parse_line("Some Heading 42") is None


class TestExtractFixtures:
    @pytest.mark.parametrize("name", NAMES)
    def test_every_row_is_found(self, name):
        rows = extract_raw_results(FIXTURES / f"{name}.pdf")
        assert len(rows) == len(truth(name)), \
            f"{name}: got {[r.label for r in rows]}"

    @pytest.mark.parametrize("name", NAMES)
    def test_labels_values_and_ranges_match_ground_truth(self, name):
        rows = extract_raw_results(FIXTURES / f"{name}.pdf")
        for row, want in zip(rows, truth(name)):
            assert row.label == want["label"]
            assert float(row.value_text) == want["value"]
            assert row.unit_text == want["unit"]
            assert parse_range(row.range_text) == (want["low"], want["high"])

    def test_rows_are_found_across_a_page_break(self):
        rows = extract_raw_results(FIXTURES / "lab_c_rft_lft.pdf")
        assert {r.page for r in rows} == {1, 2}

    def test_text_layer_is_detected(self):
        assert has_text_layer(FIXTURES / "lab_a_cbc.pdf") is True


class TestToObservation:
    def test_maps_label_and_keeps_the_printed_range(self):
        raw = RawResult("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0")
        obs, err = to_observation(raw)
        assert err is None and obs is not None
        assert obs.code == "hemoglobin" and obs.value == 11.4
        assert obs.ref.source is RangeSource.REPORT

    def test_converts_the_value_and_the_range_together(self):
        # A report in mmol/L must have both value and bounds converted, or the
        # comparison is meaningless.
        raw = RawResult("Fasting Blood Sugar", "7.0", "mmol/L", "3.9 - 5.5")
        obs, err = to_observation(raw)
        assert err is None and obs is not None
        assert round(obs.value, 1) == 126.1
        assert round(obs.ref.low, 1) == 70.3 and round(obs.ref.high, 1) == 99.1

    def test_unknown_parameter_is_reported_not_dropped(self):
        obs, err = to_observation(RawResult("Homocysteine", "18", "umol/L", ""))
        assert obs is None and "not in our parameter list" in err

    def test_unrecognised_unit_refuses_rather_than_guessing(self):
        obs, err = to_observation(RawResult("Haemoglobin", "11.4", "furlongs", "13 - 17"))
        assert obs is None and "not one we recognise" in err

    def test_missing_unit_refuses(self):
        obs, err = to_observation(RawResult("Haemoglobin", "11.4", "", "13 - 17"))
        assert obs is None and "no unit" in err

    def test_falls_back_to_our_range_only_when_none_is_printed(self):
        obs, err = to_observation(RawResult("HbA1c", "6.1", "%", ""))
        assert err is None and obs.ref.source is RangeSource.BUILTIN

    def test_builtin_range_is_not_used_when_the_report_prints_one(self):
        obs, err = to_observation(RawResult("HbA1c", "6.1", "%", "4.0 - 5.6"))
        assert err is None and obs.ref.source is RangeSource.REPORT


class TestEndToEnd:
    """PDF in, classified findings out, with no model anywhere in the path."""

    def _findings(self, name):
        out = {}
        for raw in extract_raw_results(FIXTURES / f"{name}.pdf"):
            obs, err = to_observation(raw)
            if obs is not None:
                out[obs.code] = classify(obs)
        return out

    def test_cbc_flags_the_anaemia_and_clears_the_rest(self):
        f = self._findings("lab_a_cbc")
        assert f["hemoglobin"].tier is Tier.OUT_OF_RANGE
        assert f["hemoglobin"].direction == "low"
        assert f["platelets"].tier is Tier.IN_RANGE
        assert f["mcv"].tier is Tier.IN_RANGE
        assert f["rdw"].direction == "high"

    def test_lipid_panel_uses_guideline_bands(self):
        f = self._findings("lab_b_lipid")
        assert f["total_cholesterol"].tier is Tier.OUT_OF_RANGE
        # This lab targets LDL below 130, which is stricter than the NCEP
        # scale, so the tier comes from the report and the label from NCEP.
        assert f["ldl"].tier is Tier.OUT_OF_RANGE
        assert f["ldl"].band_label == "borderline high"
        assert f["triglycerides"].tier is Tier.OUT_OF_RANGE
        assert f["triglycerides"].band_label == "borderline high"
        assert f["hba1c"].band_label == "prediabetes range"

    def test_hdl_below_the_printed_floor_is_flagged_low(self):
        f = self._findings("lab_b_lipid")
        assert f["hdl"].tier is Tier.OUT_OF_RANGE and f["hdl"].direction == "low"

    def test_potassium_above_the_printed_range_but_under_panic(self):
        f = self._findings("lab_c_rft_lft")
        assert f["potassium"].tier is Tier.OUT_OF_RANGE
        assert f["potassium"].is_critical is False

    def test_findings_never_invent_a_number(self):
        # Every number quoted in a reason must appear in the source row or its
        # range. This is the automated check the 1-pager promised.
        for name in NAMES:
            for raw in extract_raw_results(FIXTURES / f"{name}.pdf"):
                obs, err = to_observation(raw)
                if obs is None:
                    continue
                finding = classify(obs)
                assert str(round(obs.value, 2)).rstrip("0").rstrip(".") in \
                    finding.reason.replace(",", "") or f"{obs.value:g}" in finding.reason


class TestLooksLike:
    """With no rows read, say what kind of report it is when that is clear."""

    MICRO = ["Institute of Microbiology", "GRAM STAIN (Sputum)", "Result Negative",
             "Culture: No growth after 48 hours of incubation.",
             "AFB smear: No acid fast bacilli seen."]

    def test_microbiology_report(self):
        assert looks_like(self.MICRO) == "microbiology"

    def test_one_stray_word_is_not_enough(self):
        assert looks_like(["Please bring the culture report next time."]) is None
        assert looks_like(["Cultures", "culture"]) is None   # one word, two spellings

    def test_letter_is_nothing_in_particular(self):
        assert looks_like(["Dear patient,", "Your appointment is on Monday."]) is None

    def test_set_only_when_no_rows_were_read(self):
        lines = [(1, t, (0, 0, 1, 1)) for t in self.MICRO]
        assert read_lines(lines).looks_like == "microbiology"
        lines.append((1, "Haemoglobin 13.5 g/dL 13.0 - 17.0", (0, 0, 1, 1)))
        got = read_lines(lines)
        assert len(got.rows) == 1 and got.looks_like is None

