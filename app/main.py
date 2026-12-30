"""The web app: upload a report, read what it means.

    D:/venvs/labrep/Scripts/python.exe -m uvicorn app.main:app --reload

Privacy is a design constraint, not a feature. The uploaded PDF is read from
memory and discarded when the request ends. Nothing is written to disk, there
is no database on this side, and no identifying detail from the report is
logged. Keeping reports over time happens in the visitor's own browser, and the
server sees a saved report again only while it compares it.

Fonts and media are served from this app, never a CDN: a page about someone's
blood results should not tell a third party that the request happened.
"""
from __future__ import annotations

import base64
import io
import json
from collections import OrderedDict
from datetime import date
from functools import lru_cache, partial
from pathlib import Path
from typing import Annotated, Literal

import anyio
import anyio.to_thread
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.formparsers import MultiPartParser

from app.awake import lifespan
from app.records import (MAX_ROWS, BadRecord, Record, Row, parse_record,
                         parse_records, to_record)
from app.security import Guard
from labexplain import evidence as research
from labexplain import hindi
from labexplain.chart import chart
from labexplain.copy import COPY
from labexplain.display import gauge
from labexplain.explain import MINOR_NOTICE, PRE_RELEASE
from labexplain.export import to_csv, to_dict, to_fhir, to_text
from labexplain.classify import classify
from labexplain.extract import parse_number, parse_range, read_lines, to_observation
from labexplain.models import COLOUR, Finding, RangeSource, RawResult, Tier, _num
from labexplain.nuance import REPEAT_NOTE, REPEAT_NOTE_HI
from labexplain.parameters import BY_CODE, SPECS
from labexplain.pipeline import (DamagedPdf, PasswordNeeded, Report,
                                 UnreadableReport, analyse)
from labexplain.reference import CVI, change_limits
from labexplain.sample import sample_history, sample_report
from labexplain.scan import MAX_SCAN_PAGES, Picture, clean, pictures
from labexplain.trends import DIFFERENT_LABS, compare
from labexplain.units import display as display_unit
from labexplain.units import normalise as normalise_unit

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
MAX_BYTES = 10 * 1024 * 1024
MAX_FILES = 6
#: Several reports at once, plus room for the form around them.
MAX_BODY = 30 * 1024 * 1024
# Starlette spools any upload part over 1 MB to a temporary file on disk.
# Raise the spool limit past our own cap so a report is only ever held in
# memory; anything larger is refused by the Guard before it is parsed.
MultiPartParser.spool_max_size = MAX_BODY + 1024 * 1024
PDF_MAGIC = b"%PDF-"

#: Parsing is CPU work. Two at a time, off the event loop, so one long PDF does
#: not stop everyone else's page from loading.
_PARSING = anyio.CapacityLimiter(2)

#: Optional assets. The page only references them if they are present, so a
#: missing file never becomes a 404 in the console.
FONT_FILE = STATIC / "fonts" / "Outfit-Variable.woff2"
HERO_VIDEO = STATIC / "media" / "hero.mp4"

#: One line per panel for the landing page. Kept beside the route rather than
#: in parameters.py because it is marketing copy, not clinical data.
PANEL_BLURBS = {
    "CBC": "Red cells, white cells and platelets: the counts behind most anaemia and infection checks.",
    "Lipid profile": "Cholesterol fractions and triglycerides, read against your lab's targets and the NCEP scale.",
    "Thyroid": "TSH and the thyroid hormones it controls, total and free.",
    "Glycaemic": "Fasting, random and post-meal glucose and HbA1c, with the ADA diabetes bands.",
    "Liver (LFT)": "Liver enzymes, bilirubin and the proteins the liver makes.",
    "Kidney (KFT)": "Creatinine, eGFR, urea and the minerals your kidneys keep in balance.",
    "Vitamins and iron": "Vitamin D, B12 and folate, and the four tests that together describe your iron.",
    "Inflammation": "ESR and CRP: signs that something is going on, without saying what.",
    "Clotting": "How long blood takes to clot, including INR for people on blood thinners.",
}


#: The subjects worth the landing page. The rest are on /evidence.
_FEATURED = ("Plain words", "Paywalls and fees", "Crashes and errors", "Trends over time",
             "Privacy and spam", "Family members", "Export and sharing", "Wrong results")


def shown(value: float) -> str:
    """A value as a person would write it. Conversions can leave long tails."""
    return _num(round(value, 2) if abs(value) >= 0.1 else value)


def printed_differently(f: Finding) -> bool:
    raw = f.observation.raw
    return bool(raw.unit_text) and normalise_unit(raw.unit_text) != f.unit


app = FastAPI(title="Labby", docs_url=None, redoc_url=None, openapi_url=None,
              lifespan=lifespan)
app.add_middleware(Guard, max_body=MAX_BODY)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals.update(
    COLOUR=COLOUR, Tier=Tier, RangeSource=RangeSource,
    unit=display_unit, gauge=gauge, num=_num, shown=shown, chart=chart, hi=hindi,
    printed_differently=printed_differently, known=BY_CODE.__contains__,
    REPEAT_NOTE=REPEAT_NOTE, REPEAT_NOTE_HI=REPEAT_NOTE_HI,
    MINOR_NOTICE=MINOR_NOTICE, MAX_FILES=MAX_FILES, research=research,
    has_font=FONT_FILE.exists(), has_video=HERO_VIDEO.exists(),
)


def _panels() -> list[dict]:
    grouped: OrderedDict[str, list] = OrderedDict()
    for spec in SPECS:
        grouped.setdefault(spec.panel, []).append(spec)
    return [{"name": name, "params": [s.display for s in specs], "specs": specs,
             "blurb": PANEL_BLURBS.get(name, "")}
            for name, specs in grouped.items()]


@lru_cache(maxsize=1)
def _sample() -> Report:
    return sample_report()


# -------------------------------------------------------------------- pages


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    items = {i.finding.code: i for i in _sample().explanation.items}
    trends = {s.code: s for s in compare(sample_history()).series}
    return templates.TemplateResponse(request, "index.html", {
        "preview": [items[c] for c in ("ldl", "hemoglobin", "platelets")],
        "step": items["hemoglobin"],
        "trend": trends["hemoglobin"],
        "pattern": _sample().patterns[0], "preview_all": list(items.values()),
        "complaints": [c for c in research.COMPLAINTS if c.theme in _FEATURED],
        "panels": _panels(),
        "params": [s.display for s in SPECS],
    })


@app.get("/sample", response_class=HTMLResponse)
def sample(request: Request):
    return _report_page(request, _sample(), is_sample=True)


@app.get("/sample/trends", response_class=HTMLResponse)
def sample_trends(request: Request):
    return _trends_page(request, sample_history(), is_sample=True)


@app.get("/history", response_class=HTMLResponse)
def history(request: Request):
    return templates.TemplateResponse(request, "history.html", {})


@app.get("/tests", response_class=HTMLResponse)
def tests_index(request: Request):
    return templates.TemplateResponse(request, "tests.html", {
        "panels": _panels(), "count": len(SPECS), "copy": COPY})


@app.get("/tests/{code}", response_class=HTMLResponse)
def tests_one(request: Request, code: str):
    spec = BY_CODE.get(code)
    if spec is None:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "test.html", {
        "spec": spec, "copy": COPY[code], "hin": hindi.HINDI[code],
        "cvi": CVI.get(code), "limits": change_limits(code),
        "siblings": [s for s in SPECS if s.panel == spec.panel and s is not spec],
        "notice": PRE_RELEASE,
    })


@app.get("/evidence", response_class=HTMLResponse)
def evidence(request: Request):
    return templates.TemplateResponse(request, "evidence.html", {"count": len(SPECS)})


# ------------------------------------------------------------------ reading


class _Problem:
    """Why a file could not be read, in words the user can act on."""

    def __init__(self, message: str, status: int, kind: str = "refused") -> None:
        self.message, self.status, self.kind = message, status, kind


class _Scan:
    """A picture of a report. The browser reads it; the server only drew it."""

    def __init__(self, name: str, pages: list[Picture], total: int) -> None:
        self.name, self.pages, self.total = name, pages, total


@app.post("/analyse", response_class=HTMLResponse)
async def analyse_upload(
    request: Request,
    report: Annotated[list[UploadFile], File()],
    password: Annotated[str, Form(max_length=200)] = "",
    age: Annotated[str, Form(max_length=5)] = "",
    sex: Annotated[str, Form(max_length=6)] = "",
):
    if len(report) > MAX_FILES:
        return _error(request, f"Please choose at most {MAX_FILES} reports at a time.", 400)
    # An age typed today is wrong for last year's report, so it is only used
    # when there is one file.
    years = _age(age) if len(report) == 1 else None
    done: list[Report] = []
    for upload in report:
        result = await _read(upload, password, years, _sex(sex), scans=len(report) == 1)
        if isinstance(result, _Problem):
            return _error(request, result.message, result.status, kind=result.kind)
        if isinstance(result, _Scan):
            return _scan_page(request, result, years, _sex(sex))
        done.append(result)
    return _report_page(request, done[0]) if len(done) == 1 else _trends_page(request, done)


@app.post("/api/analyse")
async def analyse_api(
    report: Annotated[UploadFile, File()],
    password: Annotated[str, Form(max_length=200)] = "",
    age: Annotated[str, Form(max_length=5)] = "",
    sex: Annotated[str, Form(max_length=6)] = "",
):
    """The same reading as the page, as JSON. Nothing is kept here either."""
    result = await _read(report, password, _age(age), _sex(sex))
    if isinstance(result, _Problem):
        message = result.message
        if result.kind == "scan":
            message += " This API reads digital PDFs only. The website can read scans."
        return JSONResponse({"error": result.kind, "message": message},
                            status_code=result.status)
    assert isinstance(result, Report)
    return to_dict(result)


async def _read(upload: UploadFile, password: str, age: float | None,
                sex: str | None, scans: bool = False) -> Report | _Problem | _Scan:
    data = await upload.read(MAX_BYTES + 1)  # never hold more than the cap
    name = (upload.filename or "your report")[:160]
    problem = _reject(data)
    if problem:
        return _Problem(problem, 400)
    # BytesIO, not a temp file: the report never touches the disk.
    work = partial(analyse, io.BytesIO(data), name=name, password=password or None,
                   age=age, sex=sex)
    try:
        read = await anyio.to_thread.run_sync(work, limiter=_PARSING)
    except PasswordNeeded as exc:
        if exc.wrong:
            return _Problem(f"That password did not open {name}.", 401, "locked")
        return _Problem(f"{name} is locked with a password.", 423, "locked")
    except UnreadableReport as exc:
        if not scans:
            return _Problem(str(exc), 415, "scan")
        try:
            pages, total = await anyio.to_thread.run_sync(
                partial(pictures, data, password or None), limiter=_PARSING)
        except Exception:               # pdfium raises its own error types
            pages, total = [], 0
        if not pages:
            return _Problem(f"{name} has no text in it, and its pages could not be turned "
                            f"into pictures to read either.", 415)
        return _Scan(name, pages, total)
    except DamagedPdf:
        return _Problem(f"{name} starts like a PDF but could not be opened. It may have "
                        f"been cut short while downloading, so try downloading it again.",
                        422, "damaged")
    if not read.rows_read and not read.unread:
        # An empty report page would look like Labby failed. Say why instead.
        return _Problem(_nothing_to_explain(name, read.looks_like), 422, "nothing")
    return read


def _nothing_to_explain(name: str, looks_like: str | None) -> str:
    if looks_like == "microbiology":
        return (f"{name} looks like a microbiology report, with stains and cultures. "
                f"Their results are written in words, such as \u201cNegative\u201d or "
                f"\u201cnot detected\u201d, and Labby only explains results printed as a "
                f"number with a range, like most blood tests. The doctor who asked for "
                f"these tests can say what they mean for you.")
    return (f"{name} has text in it, but no results Labby can read. Labby explains "
            f"results printed as a number with a range, like most blood tests, and "
            f"found none here.")


def _reject(data: bytes) -> str | None:
    """Validate the upload before handing it to a parser."""
    if not data:
        return "That file was empty. Please choose your report PDF and try again."
    if len(data) > MAX_BYTES:
        mb = MAX_BYTES // (1024 * 1024)
        return (f"That file is larger than {mb} MB. Lab report PDFs are "
                f"normally well under that, so please check you picked the "
                f"right file.")
    if not data.startswith(PDF_MAGIC):
        # Trust the bytes, not the extension or the browser's content type
        return ("That does not look like a PDF. Please upload the PDF your "
                "lab sent you, not a screenshot or a photo.")
    return None


def _age(text: str) -> float | None:
    try:
        n = float(text)
    except ValueError:
        return None
    return n if 0 <= n <= 120 else None


def _sex(text: str) -> str | None:
    return text if text in ("male", "female") else None


def _scan_page(request: Request, scan: _Scan, age: float | None, sex: str | None
               ) -> HTMLResponse:
    return templates.TemplateResponse(request, "scan.html", {
        "name": scan.name, "pages": scan.total, "age": _num(age) if age is not None else None,
        "sex": sex, "specs": SPECS,
        "units": {s.display: display_unit(s.unit) for s in SPECS},
        "pictures": [{"width": p.width, "height": p.height,
                      "src": "data:image/jpeg;base64," + base64.b64encode(p.jpeg).decode()}
                     for p in scan.pages]})


class ScanLine(BaseModel):
    model_config = ConfigDict(extra="ignore")

    page: int = Field(ge=1, le=MAX_SCAN_PAGES)
    text: Annotated[str, StringConstraints(max_length=400)]


class ScanLines(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lines: list[ScanLine] = Field(max_length=3000)
    sex: Literal["male", "female"] | None = None


@app.post("/api/lines")
def scan_lines(sent: ScanLines):
    """Rows from lines the browser read off a scan, by the same rules as print.

    Nothing is judged here. The rows go back to the page, the person checks
    them against the picture, and only then are they sent to /values.
    """
    got = read_lines([(line.page, clean(line.text), (0.0, 0.0, 0.0, 0.0)) for line in sent.lines],
                     sex=sent.sex)
    return {
        "rows": [{"label": r.label, "value": r.value_text, "unit": r.unit_text,
                  "range": r.range_text, "page": r.page, "line": at, "doubt": _doubt(r)}
                 for r, at in zip(got.rows[:MAX_ROWS], got.row_lines)],
        "unread": [{"text": t, "line": at} for t, at in zip(got.unread[:60], got.unread_lines)],
        "age": _num(got.patient.age) if got.patient.age is not None else None,
        "sex": got.patient.sex,
        "date": got.patient.date.isoformat() if got.patient.date else None,
    }


def _doubt(raw: RawResult) -> str:
    """Why a row read off a scan needs a second look, or "" when nothing stands out.

    OCR most often loses a decimal point: 8.6 becomes 86. That usually leaves a
    value no person could have, or a range that no longer fits its unit, and
    both are caught here. Anything that would set off the urgent message is
    pointed out too, because that is the costliest misread.
    """
    observation, why = to_observation(raw)
    if observation is None:
        if "unit" in (why or "") and "range" not in (why or ""):
            return "The unit, as read, is missing or not one Labby knows. Check it against the picture."
        return ("As read, this does not fit this test, so a digit or the decimal point is "
                "probably wrong. Check it against the picture.")
    printed = parse_range(raw.range_text) if raw.range_text else None
    if raw.range_text and printed is None:   # "211 - 911" read as "211-91"
        return "The range could not be read as printed, so a digit was probably missed. Check it."
    value = parse_number(raw.value_text)
    if printed and value is not None:
        low, high = printed
        if (high and value > 4 * high) or (low and value < low / 4):
            return "This is far outside its range. Make sure the decimal point is right."
    if classify(observation).tier is Tier.CRITICAL:
        return "As read, this would be an urgent result. Check it closely."
    return ""


# ------------------------------------------- values typed, corrected, reopened


@app.get("/enter", response_class=HTMLResponse)
def enter(request: Request):
    return _entry_page(request, Record())


@app.post("/edit", response_class=HTMLResponse)
def edit(request: Request, record: Annotated[str, Form()]):
    return _entry_page(request, parse_record(record), editing=True)


@app.post("/values", response_class=HTMLResponse)
def values(
    request: Request,
    label: Annotated[list[str], Form()],
    value: Annotated[list[str], Form()],
    unit: Annotated[list[str], Form()],
    limits: Annotated[list[str], Form()],
    age: Annotated[str, Form(max_length=5)] = "",
    sex: Annotated[str, Form(max_length=6)] = "",
    when: Annotated[str, Form(max_length=10)] = "",
    source: Annotated[str, Form(max_length=160)] = "",
):
    rows = [Row(label=a[:160], value=b[:60], unit=c[:60], range=d[:160])
            for a, b, c, d in list(zip(label, value, unit, limits))[:MAX_ROWS]
            if a.strip() and b.strip()]
    if not rows:
        return _error(request, "No values were filled in. Each row needs at least a test "
                               "name and a result.", 400, kind="empty")
    try:
        on = date.fromisoformat(when) if when else None
    except ValueError:
        on = None
    record = Record(source=source or "values you typed in", rows=rows, age=_age(age),
                    sex=_sex(sex), date=on)      # type: ignore[arg-type]
    return _report_page(request, record.build())


@app.post("/report", response_class=HTMLResponse)
def reopen(request: Request, record: Annotated[str, Form()]):
    return _report_page(request, parse_record(record).build())


@app.post("/trends", response_class=HTMLResponse)
def trends(request: Request, records: Annotated[str, Form()]):
    built = [r.build() for r in parse_records(records)]
    return _report_page(request, built[0]) if len(built) == 1 else _trends_page(request, built)


_EXPORTS = {
    "csv": (to_csv, "text/csv; charset=utf-8", "labby-results.csv"),
    "fhir": (lambda r: json.dumps(to_fhir(r), indent=2, ensure_ascii=False),
             "application/fhir+json; charset=utf-8", "labby-results.fhir.json"),
    "text": (to_text, "text/plain; charset=utf-8", "labby-summary.txt"),
}


@app.post("/export/{kind}")
def export(kind: str, record: Annotated[str, Form()]):
    if kind not in _EXPORTS:
        raise HTTPException(404)
    make, media, name = _EXPORTS[kind]
    return Response(make(parse_record(record).build()), media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------- rendering


def _report_page(request: Request, report: Report, **extra) -> HTMLResponse:
    return templates.TemplateResponse(request, "report.html", {
        "report": report, "record": to_record(report).model_dump_json(),
        "summary": to_text(report), **extra})


def _trends_page(request: Request, reports: list[Report], **extra) -> HTMLResponse:
    result = compare(reports)
    return templates.TemplateResponse(request, "trends.html", {
        "trends": result, "different_labs": DIFFERENT_LABS,
        "records": [to_record(r).model_dump_json() for r in result.reports], **extra})


def _entry_page(request: Request, record: Record, editing: bool = False) -> HTMLResponse:
    return templates.TemplateResponse(request, "enter.html", {
        "record": record, "editing": editing, "specs": SPECS,
        "units": {s.display: display_unit(s.unit) for s in SPECS},
        "blank": 3 if editing else 8})


def _error(request: Request, message: str, status: int, kind: str = "refused"
           ) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "error.html", {"message": message, "kind": kind}, status_code=status)


@app.exception_handler(BadRecord)
async def bad_record(request: Request, exc: BadRecord):
    return _error(request, "That saved report could not be opened. It may come from an "
                           "older version, or the file may have been changed.", 400,
                  kind="record")


@app.exception_handler(RequestValidationError)
async def bad_form(request: Request, exc: RequestValidationError):
    if request.url.path == "/api/lines":
        return JSONResponse({"error": "invalid", "message": "Send the lines read from the "
                             "scan, at most 3000, each with its page."}, status_code=422)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": "invalid", "message": "Send one PDF in the form "
                             "field named report."}, status_code=422)
    return _error(request, "Something was missing from that form. Please go back and try "
                           "again.", 422)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    page = not request.url.path.startswith(("/api/", "/static/"))
    if exc.status_code == 404 and page:
        return _error(request, "There is no page at that address.", 404, kind="missing")
    if exc.status_code == 405 and page:
        # A result only exists as the answer to a form. Reloading it, or the
        # browser reopening the tab, asks for the address again, and nothing
        # was kept to show.
        gone = _error(request, "Results are worked out when you upload a report and are not "
                               "stored, so this address cannot be opened again.", 405,
                      kind="gone")
        gone.headers.update(exc.headers or {})
        return gone
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code,
                        headers=exc.headers)
