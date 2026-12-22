"""The pages and endpoints around the analyser.

Two promises are checked on every page: it asks nobody else for anything, and
no text out of a PDF or a saved record can run as code.
"""
import io
import json
import re

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen import canvas

from app.main import MAX_BODY, MAX_FILES, app
from app.records import to_record
from labexplain.extract import MAX_PAGES
from labexplain.models import RawResult
from labexplain.parameters import SPECS
from labexplain.pipeline import build_report
from labexplain.sample import sample_history, sample_report

THIRD_PARTY = ("http://", "https://", "cdn.", "googleapis", "gstatic")
DASHES = ("\u2014", "\u2013", "&mdash;", "&ndash;")


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def pdf(*lines, password=None, pages=1) -> bytes:
    buf = io.BytesIO()
    lock = StandardEncryption(password, canPrint=1) if password else None
    c = canvas.Canvas(buf, pagesize=A4, encrypt=lock)
    for n in range(pages):
        c.setFont("Helvetica", 10)
        for i, line in enumerate(lines if n == 0 else ("Continued",)):
            c.drawString(40, 780 - 18 * i, line)
        c.showPage()
    c.save()
    return buf.getvalue()


def scan_pdf(pages=1) -> bytes:
    """A PDF that is only pictures of pages, like an office copier makes."""
    from PIL import Image, ImageDraw
    images = []
    for n in range(pages):
        image = Image.new("L", (1240, 1754), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((100, 200 + n * 10, 900, 230 + n * 10), fill=0)
        draw.text((100, 300), "Haemoglobin 11.4 g/dL 13.0 - 17.0", fill=0)
        images.append(image)
    buf = io.BytesIO()
    images[0].save(buf, "PDF", resolution=150, save_all=True, append_images=images[1:])
    return buf.getvalue()


def send(client, *files, url="/analyse", **data):
    return client.post(url, data=data, files=[
        ("report", (f"r{i}.pdf", f, "application/pdf")) for i, f in enumerate(files)])


def record(report=None) -> str:
    return to_record(report or sample_report()).model_dump_json()


HB = "Haemoglobin 11.4 g/dL 13.0 - 17.0"


class TestEveryNewPage:
    @pytest.fixture(scope="class")
    def bodies(self, client):
        many = json.dumps([json.loads(record(r)) for r in sample_history()])
        return {
            **{u: client.get(u) for u in (
                "/", "/sample", "/sample/trends", "/history", "/enter", "/tests", "/evidence")},
            **{f"/tests/{s.code}": client.get(f"/tests/{s.code}") for s in SPECS},
            "edit": client.post("/edit", data={"record": record()}),
            "report": client.post("/report", data={"record": record()}),
            "trends": client.post("/trends", data={"records": many}),
            "locked": send(client, pdf(HB, password="x1")),
            "child": send(client, pdf("Age/Sex: 7 Y / F", HB)),
            "scan": send(client, scan_pdf()),
        }

    def test_they_all_render(self, bodies):
        codes = {k: r.status_code for k, r in bodies.items()}
        assert codes.pop("locked") == 423
        assert set(codes.values()) == {200}

    def test_none_of_them_calls_anyone_else_or_uses_a_dash(self, bodies):
        for name, r in bodies.items():
            for marker in (*THIRD_PARTY, *DASHES):
                assert marker not in r.text, f"{name}: {marker!r}"

    def test_every_script_carries_the_nonce_in_the_header(self, bodies):
        for name, r in bodies.items():
            nonce = re.search(r"script-src 'nonce-([^']+)'", r.headers["content-security-policy"])[1]
            scripts = re.findall(r"<script[^>]*>", r.text)
            assert scripts and all(f'nonce="{nonce}"' in s for s in scripts), name
            assert not re.search(r"\son(click|load|error|submit)=", r.text), name

    def test_internal_links_lead_somewhere(self, client, bodies):
        links = {m for r in bodies.values() for m in re.findall(r'href="(/[^"#]*)', r.text)}
        dead = [u for u in links if client.get(u).status_code != 200]
        assert dead == []


class TestHeaders:
    def test_the_policy_blocks_everything_not_from_here(self, client):
        csp = client.get("/").headers["content-security-policy"]
        assert "default-src 'none'" in csp and "connect-src 'self'" in csp
        assert "unsafe-inline" not in csp.split("style-src")[0]
        assert "frame-ancestors 'none'" in csp

    def test_the_nonce_is_new_every_time(self, client):
        a, b = (client.get("/").headers["content-security-policy"] for _ in range(2))
        assert a != b

    def test_results_are_not_left_in_the_browser_cache(self, client):
        assert send(client, pdf(HB)).headers["cache-control"] == "no-store"
        assert "max-age" in client.get("/static/brand/favicon.svg").headers["cache-control"]

    def test_an_enormous_body_is_refused_before_it_is_read(self, client):
        r = client.post("/analyse", content=b"x", headers={"content-length": str(MAX_BODY + 1)})
        assert r.status_code == 413

    def test_a_body_of_unknown_length_is_refused(self, client):
        assert client.post("/analyse", content=iter([b"x"])).status_code == 411

    def test_a_head_request_gets_headers_and_no_body(self, client):
        for url in ("/", "/static/brand/favicon.svg"):
            r = client.head(url)
            assert r.status_code == 200 and r.content == b""

    def test_the_api_schema_is_not_published(self, client):
        assert client.get("/openapi.json").status_code == 404


class TestAwkwardFiles:
    def test_a_locked_pdf_asks_for_its_password(self, client):
        r = send(client, pdf(HB, password="15081992"))
        assert r.status_code == 423 and 'type="password"' in r.text

    def test_the_right_password_opens_it(self, client):
        r = send(client, pdf(HB, password="15081992"), password="15081992")
        assert r.status_code == 200 and "Haemoglobin" in r.text

    def test_a_wrong_password_says_so_and_never_repeats_it(self, client):
        r = send(client, pdf(HB, password="15081992"), password="guess-77")
        assert r.status_code == 401
        assert "did not open" in r.text and "guess-77" not in r.text

    def test_a_truncated_file_is_not_called_a_scan(self, client):
        r = send(client, pdf(HB)[:400])
        assert r.status_code == 422 and "incomplete" in r.text

    def test_a_very_long_file_is_cut_and_says_so(self, client):
        r = send(client, pdf(HB, pages=MAX_PAGES + 2))
        assert r.status_code == 200 and "only its first pages were read" in r.text

    def test_a_scan_is_sent_back_as_pictures_to_read(self, client):
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        c.rect(10, 10, 300, 300, fill=1)
        c.save()
        r = send(client, buf.getvalue())
        assert r.status_code == 200 and "Reading your scan" in r.text
        assert r.text.count('src="data:image/jpeg;base64,') == 1
        # If nothing can be read, typing the values in is the way forward
        assert 'href="/enter"' in r.text

    def test_a_row_that_cannot_be_read_is_shown(self, client):
        r = send(client, pdf(HB, "ESR 22 ?? mm garbled 0"))
        assert "Lines we could not read" in r.text or "Rows we did not explain" in r.text

    def test_too_many_files(self, client):
        assert send(client, *[pdf(HB)] * (MAX_FILES + 1)).status_code == 400

    def test_one_bad_file_names_itself(self, client):
        r = send(client, pdf(HB), b"not a pdf")
        assert r.status_code == 400


class TestComparing:
    def test_two_files_become_a_comparison(self, client):
        r = send(client, pdf("Collected On: 02/06/2026", "Haemoglobin 14.6 g/dL 13.0 - 17.0"),
                 pdf("Collected On: 02/12/2026", HB))
        assert r.status_code == 200
        assert "1 of 1 tests really changed" in r.text and "<svg" in r.text

    def test_a_critical_latest_value_still_raises_the_alarm(self, client):
        r = send(client, pdf("Collected On: 02/06/2026", "Serum Potassium 4.4 mEq/L 3.5 - 5.1"),
                 pdf("Collected On: 02/12/2026", "Serum Potassium 6.9 mEq/L 3.5 - 5.1"))
        assert 'role="alert"' in r.text and "go to a hospital today" in r.text

    def test_a_critical_value_that_has_since_settled_does_not(self, client):
        r = send(client, pdf("Collected On: 02/12/2026", "Serum Potassium 4.4 mEq/L 3.5 - 5.1"),
                 pdf("Collected On: 02/06/2026", "Serum Potassium 6.9 mEq/L 3.5 - 5.1"))
        assert 'role="alert"' not in r.text


class TestRecords:
    def test_a_report_survives_the_round_trip(self, client):
        a = client.get("/sample").text
        b = client.post("/report", data={"record": record()}).text
        cards = lambda t: re.findall(r'<article class="f (\w+)', t)
        assert cards(a) == cards(b) and len(cards(a)) == 19

    def test_a_verdict_cannot_be_sent_in(self, client):
        rec = json.loads(record())
        rec["rows"] = [{"label": "Serum Potassium", "value": "6.9", "unit": "mEq/L",
                        "range": "3.5 - 5.1", "tier": "in_range", "critical": False}]
        assert 'role="alert"' in client.post("/report", data={"record": json.dumps(rec)}).text

    @pytest.mark.parametrize("bad", [
        "", "{", "[]", "null", "5", '{"rows": 7}', '{"rows": [{"label": "x"}]}',
        '{"age": 900, "rows": []}', "[" * 5000,
        json.dumps({"rows": [{"label": "x" * 5000, "value": "1"}]})])
    def test_rubbish_is_refused_politely(self, client, bad):
        for url in ("/report", "/edit", "/export/csv"):
            assert client.post(url, data={"record": bad}).status_code in (400, 422)

    def test_text_from_a_record_cannot_become_markup(self, client):
        nasty = "<script>alert(1)</script>"
        rep = build_report(nasty, [RawResult(nasty, "5", "mg/dL", "1 - 9"),
                                   RawResult("Haemoglobin", '"><img src=x>', "g/dL", nasty)],
                           unread=[nasty])
        for url in ("/report", "/edit"):
            body = client.post(url, data={"record": record(rep)}).text
            assert "<script>alert" not in body and "<img src=x" not in body

    def test_no_name_or_password_is_in_the_record(self, client):
        r = send(client, pdf("Patient: A. Sharma  Phone 9800000000", HB, password="pw-55"),
                 password="pw-55")
        assert "Sharma" not in r.text and "9800000000" not in r.text and "pw-55" not in r.text


class TestTypedValues:
    def post(self, client, *rows, **extra):
        label, value, unit, limits = zip(*rows)
        return client.post("/values", data={"label": label, "value": value, "unit": unit,
                                            "limits": limits, **extra})

    def test_typed_values_take_the_same_path(self, client):
        r = self.post(client, ("Haemoglobin", "11.4", "g/dL", "13 - 17"), ("", "", "", ""))
        assert r.status_code == 200 and "just below" not in r.text and "values you typed in" in r.text

    def test_age_and_sex_unlock_kidney_filtration(self, client):
        row = ("Creatinine", "1.1", "mg/dL", "0.7 - 1.3")
        assert "CKD-EPI" not in self.post(client, row).text
        assert "CKD-EPI" in self.post(client, row, age="50", sex="female").text

    def test_an_empty_sheet_says_what_is_missing(self, client):
        r = self.post(client, ("", "", "", ""))
        assert r.status_code == 400 and "No values were filled in" in r.text

    def test_correcting_shows_what_was_read(self, client):
        body = client.post("/edit", data={"record": record()}).text
        assert 'value="7,200"' in body and 'value="4,000 - 10,000"' in body


class TestExports:
    @pytest.mark.parametrize("kind,media,name", [
        ("csv", "text/csv", "labby-results.csv"),
        ("fhir", "application/fhir+json", "labby-results.fhir.json"),
        ("text", "text/plain", "labby-summary.txt")])
    def test_downloads(self, client, kind, media, name):
        r = client.post(f"/export/{kind}", data={"record": record()})
        assert r.status_code == 200 and r.headers["content-type"].startswith(media)
        assert name in r.headers["content-disposition"]

    def test_unknown_kind(self, client):
        assert client.post("/export/exe", data={"record": record()}).status_code == 404


class TestApi:
    def test_it_returns_the_same_verdicts_as_the_page(self, client):
        r = send(client, pdf(HB), url="/api/analyse")
        got = r.json()["results"][0]
        assert (got["code"], got["tier"], got["direction"]) == ("hemoglobin", "out_of_range", "low")

    def test_errors_are_json_with_a_reason(self, client):
        r = send(client, pdf(HB, password="x"), url="/api/analyse")
        assert r.status_code == 423 and r.json()["error"] == "locked"
        assert client.post("/api/analyse", data={}).json()["error"] == "invalid"


class TestReadingPage:
    def test_both_languages_are_on_the_page(self, client):
        body = client.get("/sample").text
        assert 'lang="hi"' in body and "हीमोग्लोबिन" in body
        assert "अभी किसी डॉक्टर" in body           # the "not reviewed" note

    def test_a_childs_report_is_not_judged(self, client):
        body = send(client, pdf("Age/Sex: 7 Y / F", HB)).text
        assert "child or teenager" in body and "Questions for your doctor" not in body

    def test_a_wrong_digit_is_pointed_out(self, client):
        body = send(client, pdf("Haemoglobin 11.4 g/dL 13.0 - 17.0",
                                "Total RBC Count 4.9 mill/cumm 4.5 - 5.5",
                                "MCH 28.8 pg 27 - 32")).text
        assert "do not agree with each other" in body

    def test_the_printed_sheet_lists_every_result(self, client):
        paper = client.get("/sample").text.split('<section class="paper">')[1].split("</section>")[0]
        for f in sample_report().findings:
            assert f.display in paper
        assert "Questions to ask" in paper and "not a diagnosis" in paper

    def test_the_printed_sheet_leads_with_an_emergency(self, client):
        body = send(client, pdf("Serum Potassium 6.9 mEq/L 3.5 - 5.1")).text
        paper = body.split('<section class="paper">')[1]
        assert 'class="now"' in paper.split("<table>")[0]

    def test_a_missing_page_is_a_page(self, client):
        r = client.get("/nope")
        assert r.status_code == 404 and "Nothing here" in r.text
        assert client.get("/tests/nope").status_code == 404

    def test_reopening_a_result_address_is_a_page(self, client):
        """A result only exists as the answer to a form. Reloading it, or the
        browser reopening the tab, sends a GET, which showed raw JSON."""
        for path in ("/analyse", "/values", "/report", "/trends", "/edit", "/export/csv"):
            r = client.get(path)
            assert r.status_code == 405 and "This page is not kept" in r.text, path
            assert 'href="/history"' in r.text and r.headers["allow"] == "POST"
        r = client.get("/api/analyse")
        assert r.status_code == 405 and r.json() == {"error": "Method Not Allowed"}
        assert r.headers["allow"] == "POST"


def test_save_all_has_a_count_for_every_report(client):
    """The counts sit in another template block, where a variable set in the
    page body is not visible. They came out empty and every save failed."""
    page = send(client, pdf(HB), pdf(HB)).text
    counts = page.split("var counts = [", 1)[1].split("];", 1)[0]
    assert counts.count("flagged:") == page.count('name="record"') == 2
