"""The web prototype: upload a report, read what it means.

    D:/venvs/labrep/Scripts/python.exe -m uvicorn app.main:app --reload

Privacy is a design constraint, not a feature. The uploaded PDF is read from
memory and discarded when the request ends. Nothing is written to disk, there
is no database, and no identifying detail from the report is logged. That is
cheap to do now and very hard to retrofit, which is why it is done now.

Fonts and media are served from this app, never a CDN: a page about someone's
blood results should not tell a third party that the request happened.
"""
from __future__ import annotations

import io
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.formparsers import MultiPartParser

from labexplain.display import gauge
from labexplain.models import COLOUR, RangeSource, Tier
from labexplain.parameters import SPECS
from labexplain.pipeline import UnreadableReport, analyse
from labexplain.sample import sample_report
from labexplain.units import display as display_unit

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
MAX_BYTES = 10 * 1024 * 1024
# Starlette spools any upload part over 1 MB to a temporary file on disk.
# Raise the spool limit past our own cap so a report is only ever held in
# memory; anything larger is refused by _reject before it is parsed.
MultiPartParser.spool_max_size = MAX_BYTES + 1024 * 1024
PDF_MAGIC = b"%PDF-"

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
    "Glycaemic": "Fasting and post-meal glucose and HbA1c, with the ADA diabetes bands.",
    "Liver (LFT)": "Liver enzymes, bilirubin and the proteins the liver makes.",
    "Kidney (KFT)": "Creatinine, urea and the electrolytes your kidneys keep in balance.",
}

app = FastAPI(title="Labby", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals.update(
    COLOUR=COLOUR, Tier=Tier, RangeSource=RangeSource,
    unit=display_unit, gauge=gauge,
    has_font=FONT_FILE.exists(), has_video=HERO_VIDEO.exists(),
)


def _panels() -> list[dict]:
    grouped: OrderedDict[str, list[str]] = OrderedDict()
    for spec in SPECS:
        grouped.setdefault(spec.panel, []).append(spec.display)
    return [{"name": name, "params": params, "blurb": PANEL_BLURBS.get(name, "")}
            for name, params in grouped.items()]


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    sample = sample_report()
    items = {i.finding.code: i for i in sample.explanation.items}
    return templates.TemplateResponse(request, "index.html", {
        "preview": [items[c] for c in ("ldl", "hemoglobin", "platelets")],
        "step": items["hemoglobin"],
        "panels": _panels(),
        "params": [s.display for s in SPECS],
    })


@app.get("/sample", response_class=HTMLResponse)
def sample(request: Request):
    return templates.TemplateResponse(
        request, "report.html", {"report": sample_report(), "is_sample": True})


@app.post("/analyse", response_class=HTMLResponse)
async def analyse_upload(request: Request, report: UploadFile = File(...)):
    data = await report.read(MAX_BYTES + 1)  # never hold more than the cap in memory

    problem = _reject(data, report.filename)
    if problem:
        return _error(request, problem, status=400)

    try:
        # BytesIO, not a temp file: the report never touches the disk.
        result = analyse(io.BytesIO(data), name=report.filename or "your report")
    except UnreadableReport as exc:
        return _error(request, str(exc), status=415)

    return templates.TemplateResponse(request, "report.html", {"report": result})


def _reject(data: bytes, filename: str | None) -> str | None:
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


def _error(request: Request, message: str, status: int) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "error.html", {"message": message}, status_code=status)
