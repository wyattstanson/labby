import csv
import io
import json

from labexplain.export import UCUM, to_csv, to_dict, to_fhir, to_text
from labexplain.models import RawResult
from labexplain.parameters import SPECS
from labexplain.patient import Patient
from labexplain.pipeline import build_report
from labexplain.sample import sample_report


def rows_of(text):
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


def test_every_unit_has_a_ucum_code():
    assert {s.unit for s in SPECS} <= set(UCUM)


def test_csv_has_every_row_including_the_ones_we_could_not_explain():
    r = sample_report()
    assert len(rows_of(to_csv(r))) == 1 + len(r.findings) + len(r.skipped)


def test_csv_cells_cannot_run_as_formulas():
    r = build_report("x", [RawResult('=HYPERLINK("a")', "5", "mg/dL", "1 - 9"),
                           RawResult("@SUM", "x", "", "")])
    cells = [c for row in rows_of(to_csv(r)) for c in row]
    assert cells and not any(c[:1] in ("=", "+", "@") for c in cells)


def test_fhir_bundle_is_shaped_like_r4():
    b = to_fhir(sample_report())
    assert b["resourceType"] == "Bundle" and b["type"] == "collection"
    obs = [e["resource"] for e in b["entry"] if e["resource"]["resourceType"] == "Observation"]
    hb = next(o for o in obs if o["code"]["text"] == "Haemoglobin")
    assert hb["code"]["coding"][0]["system"] == "http://loinc.org"
    assert hb["valueQuantity"] == {"value": 11.4, "unit": "g/dL",
                                   "system": "http://unitsofmeasure.org", "code": "g/dL"}
    assert hb["interpretation"][0]["coding"][0]["code"] == "L"
    assert hb["referenceRange"][0]["low"]["value"] == 13
    report = b["entry"][0]["resource"]
    assert len(report["result"]) == len(obs)
    json.dumps(b)


def test_fhir_does_not_claim_the_lab_issued_it():
    assert {e["resource"]["status"] for e in to_fhir(sample_report())["entry"]} == {"unknown"}


def test_fhir_marks_a_critical_value_as_critical():
    r = build_report("x", [RawResult("Serum Potassium", "6.9", "mEq/L", "3.5 - 5.1")])
    obs = to_fhir(r)["entry"][1]["resource"]
    assert obs["interpretation"][0]["coding"][0]["code"] == "HH"


def test_text_summary_leads_with_the_emergency():
    r = build_report("x", [RawResult("Serum Potassium", "6.9", "mEq/L", "3.5 - 5.1")])
    assert to_text(r).splitlines()[2].startswith("URGENT")


def test_dict_survives_json_and_keeps_what_was_printed():
    d = json.loads(json.dumps(to_dict(sample_report())))
    wbc = next(x for x in d["results"] if x["code"] == "wbc")
    assert wbc["value"] == 7.2 and wbc["printed"]["value"] == "7,200"


def test_nothing_exported_mentions_a_name_because_none_was_read():
    r = build_report("x", [RawResult("Haemoglobin", "14", "g/dL", "13 - 17")],
                     patient=Patient(34, "male"))
    blob = json.dumps(to_fhir(r)) + to_csv(r) + to_text(r)
    assert "Patient" not in blob
