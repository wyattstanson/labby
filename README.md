# Labby

An AI lab report explainer. Upload a blood test PDF, get back what each
value means in plain language.

The rule the whole design hangs on: **the model never decides whether a value
is abnormal.** Extraction and classification are arithmetic. The explanation
layer receives already-decided facts and writes prose about them. It never
sees the PDF, so it cannot invent a result.

## Status

Week 2 of 4 complete: a working prototype. Upload a PDF at `/`, get the
explained report back, or open `/sample` to see a full report without
uploading anything.

| Piece | State |
| --- | --- |
| Parameter dictionary (44 parameters, 6 panels) | done |
| Unit recognition and conversion | done |
| Classifier (tiers, critical values, guideline bands) | done |
| PDF extraction, text-layer reports | done |
| Synthetic fixtures with ground truth | done |
| Explanation layer (offline, LLM-pluggable) | done |
| Generated-number validator | done |
| Web upload-to-results app | done |
| Range-position bars, drag-and-drop | done |
| Labby brand, scroll reveals, sample report at `/sample` | done |
| OCR for scanned reports | not started |
| Trend view across reports | not started |

192 tests pass.

```
D:/venvs/labrep/Scripts/python.exe -m uvicorn app.main:app --reload
D:/venvs/labrep/Scripts/python.exe tools/demo.py tests/fixtures/lab_b_lipid.pdf
```

## Deploy

`render.yaml` is a Render Blueprint for one free web service in Singapore;
`.python-version` pins Python 3.13. Pushing to `master` redeploys. The free
plan sleeps when idle, so the first visit after a while takes a moment.

## Setup

The venv lives at a short path on purpose: long Windows paths break DLL loading
inside venvs on this machine.

```
python -m venv D:/venvs/labrep
D:/venvs/labrep/Scripts/python.exe -m pip install -r requirements.txt
```

```
D:/venvs/labrep/Scripts/python.exe -m pytest
D:/venvs/labrep/Scripts/python.exe tools/make_fixtures.py
D:/venvs/labrep/Scripts/python.exe tools/demo.py tests/fixtures/lab_b_lipid.pdf
```

## How a value gets its colour

1. **Critical limits** are checked first and are never overridden. A potassium
   of 6.0 mmol/L short-circuits the explanation layer entirely and renders a
   fixed "seek care today" banner. No lifestyle tips on an emergency.
2. **Published guideline bands** apply to the five parameters that have one:
   total cholesterol, LDL and triglycerides (NCEP ATP III), HbA1c and fasting
   glucose (ADA). These are the only source of the amber tier, because a
   printed range is one interval and cannot express "borderline".
3. **The range printed on the patient's own report** judges everything else.
   Labs calibrate assays differently, so their range beats a textbook one.

Where the guideline and the printed range disagree, the **more cautious** view
sets the tier, and the guideline's wording is kept as context. Neither source
can talk the other down into looking healthier.

Anything we cannot judge is marked, not dropped: an unknown parameter, an
unrecognised unit or a missing range all surface to the user as "not
explained" with the reason.

## The explanation layer

`TemplateExplainer` composes sentences from `copy.py` and costs nothing to
run. An LLM-backed explainer can replace it behind the same `Explainer`
protocol; it would receive the same decided facts and face the same check.

Every generated sentence passes `verify.check` first, which rejects any number
that is not the measured value, a bound of the reference range, a critical
limit or a guideline band edge. The copy table is deliberately free of digits
so that this check means something. Two things it must *not* count as
measurements, both of which it wrongly did at first: digits inside names
(`HbA1c`, `Total T3`) and digits inside units (`×10⁶/µL`).

Critical findings get a fixed, non-generated banner and no lifestyle advice.

## The results page

A reference range printed as two numbers makes the reader do arithmetic. Each
value is drawn instead as a marker on a track, with the reference range as a
green band, so "just outside" and "a long way outside" look different at a
glance. The geometry lives in `display.py`, deliberately apart from
`classify.py`: a drawing bug must never be able to change a tier. A test
asserts the marker can never land on the wrong side of the band for the tier
shown beside it.

The whole interface is one inline stylesheet and one inline script. No build
step, no framework, nothing loaded from another site. That is a privacy
constraint before it is a performance one, and a test enforces it.

Motion uses `IntersectionObserver` rather than scroll listeners: sections wipe
in as they enter the viewport, the nav docks once the page moves, and all of
it switches off under `prefers-reduced-motion`. Glass panels fall back to
solid fills under `prefers-reduced-transparency`, and the page prints cleanly.

The logo is drawn in markup from the brand artwork (`_brand.html`) rather
than embedded as a picture, so it stays sharp at any size. On the near-black page
its wordmark is white and its bracket yellow, and that one flat yellow is the
whole accent: no gradients on it, no glows anywhere. Status colours are the
only other hues, and "borderline" is orange so it never reads as the brand.

The display font and a hero video are optional files in `app/static/`. Pages
reference them only when the file exists, so a fresh clone works without
either. See `app/static/README.md`.

`/sample` runs eleven hand-written rows through the same pipeline as an upload
(`sample.py`), so the demo can never drift from what the classifier actually
does. One row, Vitamin B12, is outside the dictionary on purpose, to show what
"not explained" looks like.

## Privacy

The uploaded PDF is read from memory and discarded when the request ends.
Nothing is written to disk (Starlette's temp-file spooling is raised above
the upload cap so even large reports stay in memory), there is no database, and the pages load no
external stylesheets, fonts or scripts, so no third party learns that someone
uploaded a blood test. The chosen filename is written to the page with
`textContent`, so a crafted name cannot inject markup.

## What is deliberately not done

No diagnosis, no drug or dosage suggestions, no "you probably have X", no
imaging or biopsy narratives. Numeric panels only, adult reports only.

## Known gaps

- **Critical limits are not clinician-reviewed.** They decide whether someone
  is told to seek care today. `CLINICAL_REVIEW_PENDING` in `parameters.py`
  gates this and the app must carry a visible notice until it is signed off.
- **Fixtures are synthetic.** They prove the parser handles column order,
  dotted leaders, open-ended ranges, flag columns and page breaks. They prove
  nothing about any real lab. The Week 1 validation step, 8 to 10 real reports
  across different labs, still decides whether the next build step is OCR.
- **Scanned reports return nothing.** `has_text_layer` detects this so the user
  is told, rather than shown an empty report.
- **The amber tier may be nearly dead in practice.** Indian labs often print
  targets stricter than the population guideline, so a value NCEP calls
  "borderline high" is already outside the lab's own range and comes out red.
  Across all three fixtures, not one finding landed on amber. If that holds on
  real reports, the three-colour scheme is effectively two colours, and the
  rule in "How a value gets its colour" is the thing to revisit.

## Layout

```
labexplain/
  models.py      RawResult -> Observation -> Finding, and the tier enum
  units.py       unit spellings -> canonical tokens; unknown means refuse
  parameters.py  the dictionary: aliases, units, thresholds, guideline bands
  classify.py    the arithmetic; no model anywhere in this file
  extract.py     pdfplumber line parsing, right to left
  copy.py        plain-language content; no digits, no diagnoses
  verify.py      rejects generated numbers nobody measured
  explain.py     composes prose from decided facts; the only place an LLM fits
  pipeline.py    analyse() : PDF in, explained report out
  sample.py      the /sample report, built by the real pipeline
  display.py     where a value sits in its range, as percentages
app/
  main.py        FastAPI upload endpoint; in-memory only
  templates/     server-rendered HTML, no build step, no external requests
  static/        self-hosted font, favicon, optional hero video
tools/
  make_fixtures.py  synthetic lab PDFs plus ground-truth JSON
  demo.py           run the pipeline over one report
tests/            192 tests
```
