"""A report as plain data, so the server can forget it and still be useful.

Nothing about a visitor is kept on the server. Exporting, correcting a value,
comparing two reports or reopening a saved one therefore all work the same way:
the page holds the rows that were read, and sends them back with the request.
The server rebuilds the report from those rows with the same code that built it
the first time, so a tampered or outdated verdict cannot be sent in. Only what
was printed travels.

Everything here comes from a browser and is treated as hostile: lengths are
capped, types are checked, and the templates escape every string.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from labexplain.models import RawResult
from labexplain.patient import Patient
from labexplain.pipeline import Report, build_report

MAX_ROWS = 300
MAX_RECORDS = 12
MAX_JSON = 2_000_000

Short = Annotated[str, StringConstraints(max_length=60, strip_whitespace=True)]
Label = Annotated[str, StringConstraints(max_length=160, strip_whitespace=True)]
Long = Annotated[str, StringConstraints(max_length=300, strip_whitespace=True)]


class BadRecord(ValueError):
    """The data sent back by the browser is not one of our records."""


class Row(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: Label
    value: Short
    unit: Short = ""
    range: Label = ""
    page: int = Field(1, ge=1, le=1000)
    note: Long = ""


class Record(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source: Label = "your report"
    date: dt.date | None = None
    age: float | None = Field(None, ge=0, le=120)
    sex: Literal["male", "female"] | None = None
    rows: list[Row] = Field(default_factory=list, max_length=MAX_ROWS)
    unread: list[Long] = Field(default_factory=list, max_length=60)

    def build(self) -> Report:
        rows = [RawResult(label=r.label, value_text=r.value, unit_text=r.unit,
                          range_text=r.range, page=r.page, range_note=r.note)
                for r in self.rows]
        return build_report(self.source or "your report", rows, unread=self.unread,
                            patient=Patient(self.age, self.sex, self.date))


def to_record(report: Report) -> Record:
    """Everything needed to rebuild `report`, and nothing that was decided."""
    return Record(
        source=report.source[:160], date=report.patient.date,
        age=report.patient.age, sex=report.patient.sex,     # type: ignore[arg-type]
        unread=[u[:300] for u in report.unread[:60]],
        rows=[Row(label=r.label[:160], value=r.value_text[:60], unit=r.unit_text[:60],
                  range=r.range_text[:160], page=r.page, note=r.range_note[:300])
              for r in report.rows[:MAX_ROWS]])


def parse_record(text: str) -> Record:
    return _parse(text, many=False)[0]


def parse_records(text: str) -> list[Record]:
    return _parse(text, many=True)


def _parse(text: str, many: bool) -> list[Record]:
    if len(text) > MAX_JSON:
        raise BadRecord("too much data")
    try:
        data = json.loads(text)
        items = data if many else [data]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_RECORDS:
            raise BadRecord("expected between one and twelve reports")
        return [Record.model_validate(i) for i in items]
    except (json.JSONDecodeError, ValidationError, RecursionError) as exc:
        raise BadRecord("not a saved report") from exc
