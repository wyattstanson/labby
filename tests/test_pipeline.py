from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from labexplain.models import Tier
from labexplain.pipeline import UnreadableReport, analyse

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def scanned_pdf(tmp_path_factory):
    """A PDF with no text layer, standing in for a photographed report."""
    path = tmp_path_factory.mktemp("scan") / "scanned.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFillColorRGB(0.9, 0.9, 0.88)
    c.rect(40, 400, 500, 300, fill=1, stroke=0)
    c.save()
    return path


class TestAnalyse:
    def test_lipid_report_end_to_end(self):
        r = analyse(FIXTURES / "lab_b_lipid.pdf")
        assert r.rows_read == 7
        assert len(r.findings) == 7
        assert r.skipped == []
        assert r.explanation is not None
        assert "outside the range" in r.explanation.headline

    def test_every_finding_gets_an_explanation_item(self):
        r = analyse(FIXTURES / "lab_c_rft_lft.pdf")
        assert len(r.explanation.items) == len(r.findings)

    def test_findings_are_grouped_by_panel_in_order(self):
        r = analyse(FIXTURES / "lab_c_rft_lft.pdf")
        panels = [f.observation.panel for f in r.findings]
        assert panels == sorted(panels, key=panels.index)  # no interleaving
        assert set(panels) == {"Liver (LFT)", "Kidney (KFT)"}

    def test_counts_add_up_to_the_findings(self):
        r = analyse(FIXTURES / "lab_a_cbc.pdf")
        assert sum(r.counts.values()) == len(r.findings)

    def test_no_critical_values_in_the_fixtures(self):
        for name in ("lab_a_cbc", "lab_b_lipid", "lab_c_rft_lft"):
            assert analyse(FIXTURES / f"{name}.pdf").has_critical is False

    def test_scanned_report_is_refused_clearly(self, scanned_pdf):
        with pytest.raises(UnreadableReport, match="scanned picture"):
            analyse(scanned_pdf)

    def test_a_scan_is_not_reported_as_an_empty_report(self, scanned_pdf):
        # The distinction matters: one of these is the user's problem to fix
        with pytest.raises(UnreadableReport):
            analyse(scanned_pdf)

    def test_pre_release_notice_is_present_while_review_is_pending(self):
        r = analyse(FIXTURES / "lab_a_cbc.pdf")
        assert r.explanation.notice is not None
        assert "clinician" in r.explanation.notice

    def test_disclaimer_refuses_to_claim_diagnosis(self):
        r = analyse(FIXTURES / "lab_a_cbc.pdf")
        assert "not a diagnosis" in r.explanation.disclaimer


class TestNothingIsSilentlyDropped:
    def test_rows_read_equals_findings_plus_skipped(self):
        for name in ("lab_a_cbc", "lab_b_lipid", "lab_c_rft_lft"):
            r = analyse(FIXTURES / f"{name}.pdf")
            assert r.rows_read == len(r.findings) + len(r.skipped), name

    def test_duplicate_parameter_is_recorded_not_dropped(self, tmp_path):
        path = tmp_path / "dupe.pdf"
        c = canvas.Canvas(str(path), pagesize=A4)
        c.setFont("Helvetica", 10)
        c.drawString(40, 700, "Haemoglobin 11.4 g/dL 13.0 - 17.0")
        c.drawString(40, 680, "Haemoglobin 11.4 g/dL 13.0 - 17.0")
        c.save()
        r = analyse(path)
        assert len(r.findings) == 1
        assert len(r.skipped) == 1
        assert "already appeared" in r.skipped[0][1]


class TestCriticalPath:
    def test_critical_value_sets_the_banner_and_suppresses_advice(self, tmp_path):
        path = tmp_path / "critical.pdf"
        c = canvas.Canvas(str(path), pagesize=A4)
        c.setFont("Helvetica", 10)
        c.drawString(40, 700, "Serum Potassium 6.9 mEq/L 3.5 - 5.1")
        c.drawString(40, 680, "Triglycerides 180 mg/dL Up to 150")
        c.save()

        r = analyse(path)
        assert r.has_critical is True
        assert r.explanation.urgent is not None

        by_code = {i.finding.code: i for i in r.explanation.items}
        assert by_code["potassium"].finding.tier is Tier.CRITICAL
        assert by_code["potassium"].lifestyle is None
        # a non-critical finding in the same report keeps its advice
        assert by_code["triglycerides"].lifestyle is not None
