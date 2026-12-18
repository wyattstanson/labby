from labexplain.parameters import lookup, to_canonical
from labexplain.units import normalise


class TestNormalise:
    def test_common_spellings_collapse(self):
        for printed in ("g/dL", "gm/dl", "GMS/DL", " g % ", "gm%"):
            assert normalise(printed) == "g/dl", printed

    def test_micro_sign_and_greek_mu_both_work(self):
        assert normalise("µIU/mL") == "uiu/ml"   # MICRO SIGN
        assert normalise("μIU/mL") == "uiu/ml"   # GREEK SMALL LETTER MU

    def test_superscript_counts(self):
        assert normalise("x10³/µL") == "10^3/ul"
        assert normalise("10⁶/uL") == "10^6/ul"

    def test_indian_cell_count_spellings(self):
        # This test used to assert that "/cumm" meant thousands. It does not,
        # and that assertion is why the mistake survived a green suite.
        assert normalise("/cumm") == normalise("cells/cu.mm") == "/ul"
        assert normalise("thousand/cumm") == "10^3/ul"
        assert normalise("lakhs/cumm") == "10^5/ul"
        assert normalise("mill/cumm") == "10^6/ul"

    def test_si_count_units_are_numerically_equal(self):
        # 10^9/L is the same number as 10^3/uL, so it maps to the same token
        assert normalise("10^9/L") == normalise("10^3/uL")

    def test_unknown_unit_returns_none_rather_than_guessing(self):
        assert normalise("furlongs per fortnight") is None
        assert normalise("mg/kg/day") is None

    def test_none_and_blank(self):
        assert normalise(None) is None
        assert normalise("") == ""


class TestToCanonical:
    def test_same_unit_passes_through(self):
        spec = lookup("Haemoglobin")
        assert to_canonical(spec, 13.5, "g/dl") == 13.5

    def test_hemoglobin_g_per_litre(self):
        spec = lookup("Hb")
        assert to_canonical(spec, 135.0, "g/l") == 13.5

    def test_glucose_mmol_to_mg_dl(self):
        spec = lookup("Fasting Blood Sugar")
        got = to_canonical(spec, 7.0, "mmol/l")
        assert got is not None and round(got, 1) == 126.1

    def test_creatinine_umol_to_mg_dl(self):
        spec = lookup("S. Creatinine")
        got = to_canonical(spec, 88.4, "umol/l")
        assert got is not None and round(got, 2) == 1.00

    def test_unaccepted_unit_returns_none(self):
        # mmol/L is meaningless for a percentage; refuse rather than convert
        spec = lookup("HbA1c")
        assert to_canonical(spec, 6.0, "mmol/l") is None

    def test_missing_unit_returns_none(self):
        spec = lookup("Hb")
        assert to_canonical(spec, 13.5, None) is None


class TestLookup:
    def test_abbreviations(self):
        assert lookup("Hb").code == "hemoglobin"
        assert lookup("TLC").code == "wbc"
        assert lookup("SGPT").code == "alt"

    def test_serum_prefix_is_stripped(self):
        assert lookup("S. Creatinine").code == "creatinine"
        assert lookup("Serum Sodium").code == "sodium"

    def test_british_and_american_spellings(self):
        assert lookup("Haemoglobin").code == lookup("Hemoglobin").code

    def test_decorations_are_ignored(self):
        assert lookup("SGPT (ALT)").code == "alt"
        assert lookup("LDL Cholesterol (Calculated)").code == "ldl"
        assert lookup("  Platelet Count : ").code == "platelets"

    def test_unknown_label_is_none_not_a_wrong_guess(self):
        assert lookup("Homocysteine") is None
        assert lookup("") is None
