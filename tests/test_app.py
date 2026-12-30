from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from markupsafe import escape

from app.main import MAX_BYTES, app, templates
from labexplain.explain import DISCLAIMER, PRE_RELEASE
from labexplain.parameters import SPECS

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
        # The exact strings, not just the words: the footer also mentions
        # diagnosis and clinicians, which would let a missing disclaimer pass.
        r = upload(client, pdf_bytes("lab_a_cbc"))
        assert str(escape(DISCLAIMER)) in r.text
        assert str(escape(PRE_RELEASE)) in r.text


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

    def test_scanned_pdf_is_sent_back_to_be_read_on_the_device(self, client, tmp_path):
        path = tmp_path / "scan.pdf"
        c = canvas.Canvas(str(path), pagesize=A4)
        c.rect(40, 400, 500, 300, fill=1, stroke=0)
        c.save()
        r = upload(client, path.read_bytes())
        assert r.status_code == 200
        assert "read here, on your device" in r.text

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

    def test_uploads_up_to_the_cap_are_never_spooled_to_disk(self):
        # Starlette writes parts over spool_max_size to a temp file.
        from starlette.formparsers import MultiPartParser
        from app.main import MAX_BYTES
        assert MultiPartParser.spool_max_size > MAX_BYTES


THIRD_PARTY = ("http://", "https://", "cdn.", "googleapis", "gstatic")
DASHES = ("—", "–", "&mdash;", "&ndash;")


def pages(client):
    """Every page a visitor can reach, rendered."""
    return {
        "index": client.get("/").text,
        "sample": client.get("/sample").text,
        "report": upload(client, pdf_bytes("lab_b_lipid")).text,
        "error": upload(client, b"GIF89a not a pdf").text,
    }


class TestEveryPage:
    def test_no_page_makes_a_third_party_request(self, client):
        for name, body in pages(client).items():
            for marker in THIRD_PARTY:
                assert marker not in body, f"{name}: {marker}"

    def test_no_page_uses_an_em_or_en_dash(self, client):
        # Visible copy uses commas, colons and full stops. Ranges render as
        # "13 to 17", so a dash here would be a stray, not a range.
        for name, body in pages(client).items():
            for d in DASHES:
                assert d not in body, f"{name} contains {d!r}"


class TestSample:
    def test_sample_page_renders_the_real_pipeline_output(self, client):
        r = client.get("/sample")
        assert r.status_code == 200
        assert "Sample report" in r.text
        assert "range on your report" in r.text

    def test_sample_shows_what_it_could_not_explain(self, client):
        r = client.get("/sample")
        assert "Rows we did not explain" in r.text
        assert "Reticulocyte Hb Equivalent" in r.text

    def test_sample_has_no_urgent_banner(self, client):
        assert 'role="alert"' not in client.get("/sample").text


class TestLandingPage:
    def test_marquee_and_panels_list_every_parameter_we_read(self, client):
        body = client.get("/").text
        for spec in SPECS:
            assert str(escape(spec.display)) in body, spec.display

    def test_hero_preview_is_real_classifier_output(self, client):
        body = client.get("/").text
        assert "LDL cholesterol" in body and "range on your report" in body

    def test_upload_form_posts_to_the_analyser(self, client):
        body = client.get("/").text
        assert 'action="/analyse"' in body and 'name="report"' in body


class TestOptionalAssets:
    """A font or video that is not on disk must never be requested."""

    def test_font_is_only_referenced_when_present(self, client, monkeypatch):
        monkeypatch.setitem(templates.env.globals, "has_font", False)
        assert "Outfit-Variable.woff2" not in client.get("/").text
        monkeypatch.setitem(templates.env.globals, "has_font", True)
        assert 'href="/static/fonts/Outfit-Variable.woff2"' in client.get("/").text

    def test_video_is_only_referenced_when_present(self, client, monkeypatch):
        monkeypatch.setitem(templates.env.globals, "has_video", False)
        assert "hero.mp4" not in client.get("/").text
        monkeypatch.setitem(templates.env.globals, "has_video", True)
        assert 'src="/static/media/hero.mp4"' in client.get("/").text

    def test_static_files_are_served_from_this_origin(self, client):
        assert client.get("/static/README.md").status_code == 200


class TestBrand:
    def test_every_page_carries_the_logo_and_favicon(self, client):
        for name, body in pages(client).items():
            assert 'aria-label="Labby"' in body, name
            assert 'href="/static/brand/favicon.svg"' in body, name

    def test_favicon_is_served_from_this_origin(self, client):
        r = client.get("/static/brand/favicon.svg")
        assert r.status_code == 200 and "svg" in r.headers["content-type"]


def text_pdf(tmp_path, name, lines):
    path = tmp_path / name
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 10)
    for i, line in enumerate(lines):
        c.drawString(40, 760 - 18 * i, line)
    c.save()
    return path.read_bytes()


class TestNothingToExplain:
    """A PDF with text but no result Labby reads says why, instead of showing
    an empty report with save buttons."""

    MICRO = ["Institute of Microbiology", "GRAM STAIN (Sputum)", "Specimen Sputum",
             "Result Negative", "Culture: No growth after 48 hours of incubation.",
             "AFB smear: No acid fast bacilli seen."]
    LETTER = ["Dear patient,", "Your appointment is on Monday at 10 am.",
              "Please bring your previous reports."]

    def test_microbiology_report_is_named(self, client, tmp_path):
        r = upload(client, text_pdf(tmp_path, "m.pdf", self.MICRO), "stains.pdf")
        assert r.status_code == 422
        assert "Nothing here Labby can explain" in r.text
        assert "stains.pdf looks like a microbiology report" in r.text
        assert "Save in this browser" not in r.text

    def test_other_text_gets_the_general_reason(self, client, tmp_path):
        r = upload(client, text_pdf(tmp_path, "l.pdf", self.LETTER), "letter.pdf")
        assert r.status_code == 422
        assert "letter.pdf has text in it, but no results Labby can read" in r.text
        assert "microbiology" not in r.text

    def test_a_known_test_it_could_not_read_still_shows_the_report(self, client, tmp_path):
        r = upload(client, text_pdf(tmp_path, "u.pdf", ["Haemoglobin 13..5 g/dL"]))
        assert r.status_code == 200
        assert "Haemoglobin 13..5 g/dL" in r.text

    def test_one_empty_file_among_several_is_named(self, client, tmp_path):
        files = [("report", ("lipids.pdf", pdf_bytes("lab_b_lipid"), "application/pdf")),
                 ("report", ("letter.pdf", text_pdf(tmp_path, "l.pdf", self.LETTER),
                             "application/pdf"))]
        r = client.post("/analyse", files=files)
        assert r.status_code == 422
        assert "letter.pdf has text in it" in r.text

    def test_api_says_nothing_to_explain(self, client, tmp_path):
        r = client.post("/api/analyse", files={"report": (
            "stains.pdf", text_pdf(tmp_path, "m.pdf", self.MICRO), "application/pdf")})
        assert r.status_code == 422
        assert r.json()["error"] == "nothing"
        assert "microbiology report" in r.json()["message"]

