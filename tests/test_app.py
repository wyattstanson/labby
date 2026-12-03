from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.main import MAX_BYTES, app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def upload(client, data: bytes, filename="report.pdf"):
    return client.post("/analyse",
                       files={"report": (filename, data, "application/pdf")})


def pdf_bytes(name):
    return (FIXTURES / f"{name}.pdf").read_bytes()


class TestIndex:
    def test_form_is_served(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert 'enctype="multipart/form-data"' in r.text

    def test_page_makes_no_third_party_requests(self, client):
        """A page about someone's blood results should call nobody else."""
        body = client.get("/").text
        for marker in ("http://", "https://", "cdn.", "googleapis"):
            assert marker not in body, marker


class TestAnalyseUpload:
    def test_lipid_report_renders(self, client):
        r = upload(client, pdf_bytes("lab_b_lipid"))
        assert r.status_code == 200
        assert "LDL cholesterol" in r.text
        assert "Triglycerides" in r.text

    def test_result_shows_the_printed_range_as_the_source(self, client):
        r = upload(client, pdf_bytes("lab_a_cbc"))
        assert "range on your report" in r.text

    def test_units_are_rendered_for_humans_not_as_internal_tokens(self, client):
        r = upload(client, pdf_bytes("lab_a_cbc"))
        assert "g/dL" in r.text
        assert "g/dl<" not in r.text          # the lowercase internal token
        assert "10^3/ul" not in r.text

    def test_in_range_values_are_shown_too_not_just_problems(self, client):
        r = upload(client, pdf_bytes("lab_c_rft_lft"))
        assert "in range" in r.text
        assert "Albumin" in r.text

    def test_disclaimer_and_pre_release_notice_are_on_the_page(self, client):
        r = upload(client, pdf_bytes("lab_a_cbc"))
        assert "not a diagnosis" in r.text
        assert "clinician" in r.text


class TestRejections:
    def test_non_pdf_is_refused_on_its_bytes_not_its_name(self, client):
        # Named .pdf, declared application/pdf, but it is not a PDF
        r = upload(client, b"GIF89a this is not a pdf at all")
        assert r.status_code == 400
        assert "does not look like a PDF" in r.text

    def test_empty_file_is_refused(self, client):
        r = upload(client, b"")
        assert r.status_code == 400
        assert "empty" in r.text

    def test_oversized_file_is_refused(self, client):
        blob = b"%PDF-" + b"0" * (MAX_BYTES + 1)
        r = upload(client, blob)
        assert r.status_code == 400
        assert "larger than" in r.text

    def test_scanned_pdf_is_refused_with_an_explanation(self, client, tmp_path):
        path = tmp_path / "scan.pdf"
        c = canvas.Canvas(str(path), pagesize=A4)
        c.rect(40, 400, 500, 300, fill=1, stroke=0)
        c.save()
        r = upload(client, path.read_bytes())
        assert r.status_code == 415
        assert "scanned image" in r.text

    def test_missing_field_is_a_validation_error(self, client):
        assert client.post("/analyse").status_code == 422


class TestCriticalPath:
    @pytest.fixture
    def critical_pdf(self, tmp_path):
        path = tmp_path / "critical.pdf"
        c = canvas.Canvas(str(path), pagesize=A4)
        c.setFont("Helvetica", 10)
        c.drawString(40, 700, "Serum Potassium 6.9 mEq/L 3.5 - 5.1")
        c.drawString(40, 680, "Triglycerides 180 mg/dL Up to 150")
        c.save()
        return path.read_bytes()

    def test_banner_is_shown(self, client, critical_pdf):
        r = upload(client, critical_pdf)
        assert "This needs attention today" in r.text
        assert 'role="alert"' in r.text

    def test_no_lifestyle_advice_next_to_the_critical_value(self, client,
                                                            critical_pdf):
        r = upload(client, critical_pdf)
        # Pick the card for Potassium by its name element. Slicing on the bare
        # word lands in the headline, which lists flagged parameters too.
        card = next(a for a in r.text.split("<article")
                    if ">Potassium</span>" in a)
        assert "What tends to move it" not in card
        assert "critical" in card

    def test_other_findings_keep_their_advice(self, client, critical_pdf):
        r = upload(client, critical_pdf)
        assert "What tends to move it" in r.text


class TestNothingIsWrittenToDisk:
    def test_upload_leaves_no_file_behind(self, client, tmp_path, monkeypatch):
        """The report is held in memory; there is nothing to clean up."""
        monkeypatch.chdir(tmp_path)
        before = set(Path(tmp_path).rglob("*"))
        upload(client, pdf_bytes("lab_a_cbc"))
        assert set(Path(tmp_path).rglob("*")) == before
