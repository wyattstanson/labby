"""The web prototype: upload a report, read what it means.

    D:/venvs/labrep/Scripts/python.exe -m uvicorn app.main:app --reload

Privacy is a design constraint, not a feature. The uploaded PDF is read from
memory and discarded when the request ends. Nothing is written to disk, there
is no database, and no identifying detail from the report is logged. That is
cheap to do now and very hard to retrofit, which is why it is done now.
"""
from __future__ import annotations

import io
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from labexplain.display import gauge
from labexplain.models import COLOUR, RangeSource, Tier
from labexplain.pipeline import UnreadableReport, analyse
from labexplain.units import display as display_unit

BASE = Path(__file__).resolve().parent
MAX_BYTES = 10 * 1024 * 1024
PDF_MAGIC = b"%PDF-"

app = FastAPI(title="Lab Report Explainer", docs_url=None, redoc_url=None)
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals.update(COLOUR=COLOUR, Tier=Tier, RangeSource=RangeSource,
                             unit=display_unit, gauge=gauge)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {})


@app.post("/analyse", response_class=HTMLResponse)
async def analyse_upload(request: Request, report: UploadFile = File(...)):
    data = await report.read()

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
