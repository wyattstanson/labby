"""Scanned reports: pictures out, lines back, every row checked by a person.

The OCR itself runs in the visitor's browser and is measured by the scan
benchmark, not here. These tests hold the server's half: the pictures it
draws, the rules it applies to the lines that come back, the warnings it
attaches, and the policy that lets the reader run and nothing else.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.main import _doubt, app
from labexplain.extract import read_lines
from labexplain.models import RawResult
from labexplain.scan import LONG_SIDE, MAX_SCAN_PAGES, clean, pictures
from labexplain.units import normalise

STATIC = Path(__file__).parent.parent / "app" / "static"


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def scan(pages: int = 1) -> bytes:
    """A PDF that is only pictures of pages, as an office copier makes it."""
    images = []
    for n in range(pages):
        image = Image.new("L", (1240, 1754), 255)
        ImageDraw.Draw(image).rectangle((100, 200 + 10 * n, 900, 230 + 10 * n), fill=0)
        images.append(image)
    buf = io.BytesIO()
    images[0].save(buf, "PDF", resolution=150, save_all=True, append_images=images[1:])
    return buf.getvalue()


def printed(*lines: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for i, line in enumerate(lines):
        c.drawString(40, 780 - 18 * i, line)
    c.save()
    return buf.getvalue()


def send(client, *files: bytes, url="/analyse", **data):
    return client.post(url, data=data, files=[
        ("report", (f"r{i}.pdf", f, "application/pdf")) for i, f in enumerate(files)])


def lines(client, *texts: str, page=1, **extra):
    return client.post("/api/lines", json={
        "lines": [{"page": page, "text": t} for t in texts], **extra})


class TestPictures:
    def test_each_page_becomes_a_greyscale_jpeg_at_scanning_size(self):
        got, total = pictures(scan(2))
        assert total == 2 and len(got) == 2
        for p in got:
            assert abs(max(p.width, p.height) - LONG_SIDE) <= 1   # pdfium rounds
            with Image.open(io.BytesIO(p.jpeg)) as image:
                assert image.format == "JPEG" and image.mode == "L"
                assert image.size == (p.width, p.height)

    def test_only_the_first_pages_are_drawn_but_all_are_counted(self):
        got, total = pictures(scan(MAX_SCAN_PAGES + 2))
        assert len(got) == MAX_SCAN_PAGES and total == MAX_SCAN_PAGES + 2

    def test_a_printed_page_draws_too(self):
        # Never reached for a printed PDF, but it must not fail if it is
        got, total = pictures(printed("Haemoglobin 11.4 g/dL 13.0 - 17.0"))
        assert total == 1 and got[0].jpeg[:2] == b"\xff\xd8"


class TestUpload:
    def test_a_scan_comes_back_as_pictures_and_the_reader(self, client):
        r = send(client, scan(2), age="41", sex="female")
        assert r.status_code == 200
        assert r.text.count('src="data:image/jpeg;base64,') == 2
        assert '<script nonce="' in r.text and 'src="/static/ocr/tesseract.min.js"' in r.text
        # What was typed at upload goes to the page, to fill the check form
        assert 'given = {age: "41", sex: "female"}' in r.text

    def test_the_page_calls_nobody_else(self, client):
        r = send(client, scan())
        page = re.sub(r'src="data:image/jpeg;base64,[^"]+"', "", r.text)
        for marker in ("http://", "https://", "cdn.", "jsdelivr", "unpkg"):
            assert marker not in page

    def test_pages_past_the_limit_are_mentioned(self, client):
        r = send(client, scan(MAX_SCAN_PAGES + 1))
        assert r.text.count('src="data:image/jpeg;base64,') == MAX_SCAN_PAGES
        assert str(MAX_SCAN_PAGES + 1) in r.text

    def test_a_scan_among_several_files_is_refused_with_a_way_on(self, client):
        r = send(client, printed("Haemoglobin 11.4 g/dL 13.0 - 17.0"), scan())
        assert r.status_code == 415
        assert "one at a time" in r.text and 'href="/enter"' in r.text

    def test_the_api_still_reads_digital_pdfs_only(self, client):
        r = client.post("/api/analyse",
                        files={"report": ("s.pdf", scan(), "application/pdf")})
        assert r.status_code == 415
        assert r.json()["error"] == "scan" and "website can read scans" in r.json()["message"]

    def test_every_file_the_reader_asks_for_is_here(self, client):
        page = send(client, scan()).text
        for name in ("worker.min.js", "tesseract-core-simd-lstm.wasm.js",
                     "tesseract-core-lstm.wasm.js"):
            assert f"/{name}'" in page, name
        # The language is asked for as BASE + "/eng.traineddata.gz"
        assert "createWorker('eng'" in page and "gzip: true" in page
        for name in ("tesseract.min.js", "worker.min.js", "tesseract-core-simd-lstm.wasm.js",
                     "tesseract-core-lstm.wasm.js", "eng.traineddata.gz"):
            assert (STATIC / "ocr" / name).is_file(), name
            assert client.get(f"/static/ocr/{name}").status_code == 200


class TestPolicy:
    def test_pages_may_start_a_worker_from_here_only(self, client):
        csp = client.get("/").headers["content-security-policy"]
        assert "worker-src 'self'" in csp and "wasm" not in csp

    def test_the_reader_alone_may_compile_webassembly(self, client):
        csp = client.get("/static/ocr/worker.min.js").headers["content-security-policy"]
        assert "'wasm-unsafe-eval'" in csp and "connect-src 'self'" in csp
        assert "default-src 'none'" in csp and "unsafe-eval'" not in csp.replace("wasm-unsafe-eval'", "")

    def test_other_static_files_keep_the_page_policy(self, client):
        csp = client.get("/static/style.css").headers["content-security-policy"]
        assert "wasm-unsafe-eval" not in csp


class TestLines:
    def test_rows_come_back_by_the_rules_for_print(self, client):
        r = lines(client, "Patient: A Person   Age/Sex: 41 Y / M",
                  "Haemoglobin 11.4 g/dL 13.0 - 17.0",
                  "Platelet Count 2.4 lakhs/cumm 1.5 - 4.1", page=2)
        body = r.json()
        assert r.status_code == 200 and body["age"] == "41" and body["sex"] == "male"
        hb, plt = body["rows"]
        assert (hb["label"], hb["value"], hb["unit"], hb["range"]) == (
            "Haemoglobin", "11.4", "g/dL", "13.0 - 17.0")
        assert hb["page"] == 2 and hb["line"] == 1 and plt["line"] == 2
        assert hb["doubt"] == "" and plt["doubt"] == ""

    def test_dotted_leaders_do_not_hide_the_name(self, client):
        row = lines(client, "Total Bilirubin ............cccce 0.4 mg/dL 0.3 - 1.2").json()["rows"][0]
        assert row["label"] == "Total Bilirubin" and row["value"] == "0.4"

    def test_a_lost_decimal_point_is_pointed_out(self, client):
        row = lines(client, "Uric Acid 41 mg/dL 3.5 - 7.2").json()["rows"][0]
        assert "decimal point" in row["doubt"]

    def test_nothing_is_judged_here(self, client):
        body = lines(client, "Haemoglobin 6.1 g/dL 13.0 - 17.0").json()
        assert set(body["rows"][0]) == {"label", "value", "unit", "range", "page", "line", "doubt"}

    def test_a_line_that_is_not_a_result_is_returned_as_unread(self, client):
        body = lines(client, "Haemoglobin 11.4 g/dL 13.0 - 17.0", "ESR 22 ?? mm garbled 0").json()
        assert [r["label"] for r in body["rows"]] == ["Haemoglobin"]
        assert body["unread"] == [{"text": "ESR 22 ?? mm garbled 0", "line": 1}]

    def test_handwriting_gives_no_rows(self, client):
        body = lines(client, "Pt c/o headache since 2 wks", "Adv: rest, review after 1 month").json()
        assert body["rows"] == []

    @pytest.mark.parametrize("payload", [
        {"lines": [{"page": 0, "text": "x"}]},
        {"lines": [{"page": MAX_SCAN_PAGES + 1, "text": "x"}]},
        {"lines": [{"page": 1, "text": "x" * 401}]},
        {"lines": [{"page": 1, "text": "x"}] * 3001},
        {"lines": [], "sex": "other"},
        {"nothing": True},
    ])
    def test_odd_input_is_refused_in_plain_words(self, client, payload):
        r = client.post("/api/lines", json=payload)
        assert r.status_code == 422 and "error" in r.json()

    def test_an_empty_list_is_fine(self, client):
        assert lines(client).json()["rows"] == []


class TestDoubt:
    @pytest.mark.parametrize("raw, words", [
        (RawResult("Uric Acid", "86", "mg/dL", "3.5 - 7.2"), "decimal point"),
        (RawResult("Uric Acid", "41", "mg/dL", "35-72"), "decimal point"),
        (RawResult("Vitamin B12", "648", "pg/mL", "211-91"), "range could not be read"),
        (RawResult("Total Leucocyte Count", "7200", "Jcumm", "4000 - 11000"), "unit"),
        (RawResult("Potassium", "6.9", "mEq/L", "3.5 - 5.1"), "urgent"),
    ])
    def test_a_likely_misread_says_what_to_check(self, raw, words):
        assert words in _doubt(raw)

    @pytest.mark.parametrize("raw", [
        RawResult("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0"),
        RawResult("TSH", "3.43", "ulU/mL", "0.40 - 4.00"),
        RawResult("SGPT (ALT)", "32", "U/L", "Up to 50"),
    ])
    def test_an_ordinary_row_is_left_alone(self, raw):
        assert _doubt(raw) == ""


class TestCleaning:
    @pytest.mark.parametrize("seen, meant", [
        ("Total Bilirubin ............cccce 0.4 mg/dL", "Total Bilirubin 0.4 mg/dL"),
        ("ESR......cocucsasminnne 20 mm/hr 0-15", "ESR 20 mm/hr 0-15"),
        ("SGOT (AST) susvssnssnsrssamssssns 25 U/L", "SGOT (AST) 25 U/L"),
        ("Haemoglobin..........11.4 g/dL", "Haemoglobin 11.4 g/dL"),
    ])
    def test_leaders_go(self, seen, meant):
        assert clean(seen) == meant

    @pytest.mark.parametrize("text", [
        "Blood ammonia 40 umol/L", "Thyroid screen 3.5", "Creatinine Urine 80 mg/dL",
        "Haemoglobin 11.4 g/dL 13.0 - 17.0", "Uric Acid 3.9 mg/dL 3.5 - 7.2",
    ])
    def test_real_words_and_numbers_stay(self, text):
        assert clean(text) == text

    @pytest.mark.parametrize("seen", ["ulU/mL", "mlU/L", "uIU/mL"])
    def test_a_misread_international_unit_is_still_known(self, seen):
        assert "iu/" in (normalise(seen) or "")


class TestReadLines:
    def test_lines_are_judged_by_the_printed_rules(self):
        got = read_lines([(1, "Haemoglobin 11.4 g/dL 13.0 - 17.0", (0, 0, 0, 0)),
                          (1, "Signed by the pathologist", (0, 0, 0, 0))])
        assert got.has_text and [r.label for r in got.rows] == ["Haemoglobin"]
        assert got.row_lines == [0]

    def test_no_lines_means_no_text(self):
        assert read_lines([]).has_text is False
