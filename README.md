# Labby

Upload the PDF your lab sent you. Labby checks every value against the range
printed on that report, explains it in plain English or Hindi, and tells you
what really changed since last time.

**Live:** https://labby-yi9b.onrender.com (free hosting that keeps itself awake;
if it has slept anyway, the first visit takes a minute). No PDF to hand? Open
[`/sample`](https://labby-yi9b.onrender.com/sample).

![A sample report](docs/report.jpg)

**The rule everything hangs on: no model decides whether a value is abnormal.**
Reading and judging are arithmetic. The explanation layer receives facts that
are already decided, never sees the PDF, and has every number it writes checked
before anyone sees it.

## Why it looks like this

Before the current version, 427 public reviews of 23 lab-explainer apps, Indian
lab apps and patient portals were collected and sorted by subject, alongside
studies of how lab results get explained and misunderstood. The counts, method
and limits of that are on the [`/evidence`](https://labby-yi9b.onrender.com/evidence)
page. What it changed:

| People complained about | What Labby does |
| --- | --- |
| Numbers with no explanation | 74 tests described in plain words, in two languages |
| Paywalls, logins, phone numbers, sales calls | No price, no account, nothing to fill in |
| "Something went wrong" | Scans are read on your device; locked, damaged and oversized files each get their own message and a way forward |
| No way to compare with last time | Up to six PDFs at once, or reports saved in your own browser |
| Wrong values on screen | Every card shows the printed line it came from, related values are cross-checked, and any can be corrected |
| Panic over tiny deviations | Says how far outside a value is, and when a repeat could land on the other side |

## What it does

- **Reads** text PDFs from many layouts, including Indian units such as
  `/cumm` and `lakhs/cumm`, SI units, separate ranges for men and women, and
  password-protected files.
- **Reads scans** in the visitor's own browser, with Tesseract compiled to
  WebAssembly and served from this site. The server only turns the pages into
  pictures. The lines that come back go through the same rules as printed text,
  and the person checks every number against a strip of the picture before
  anything is judged. Rows that look misread, such as a range that runs
  backwards or a value far outside its range, are marked for a closer look.
  Tesseract often folds a decimal point into the digit beside it ("4.5 - 5.5"
  becomes "45-55"); the page puts it back only where the picture shows a dot.
- **Judges** against the lab's own range first, then published guideline bands.
  Values past a critical limit get a fixed "seek care today" notice, with no
  lifestyle tips beside it.
- **Compares over time** using reference change values: how far a test has to
  move before the change is more than ordinary day-to-day variation.
  Haemoglobin has to fall
  by about 8 percent, triglycerides by about 46.
- **Connects** results that belong together, such as low haemoglobin with small
  cells and low ferritin, and turns them into questions for a doctor.
- **Cross-checks** arithmetic that must hold (MCV from haematocrit and red
  cells, cholesterol from its parts) to catch a misread digit.
- **Works out** eGFR (CKD-EPI 2021), non-HDL cholesterol and average glucose,
  with the formula shown.
- **Exports** CSV, a FHIR R4 bundle with LOINC and UCUM codes, plain text, and a
  printed sheet made for a doctor. There is a JSON endpoint at
  `POST /api/analyse`.

![Results over time](docs/trends.jpg)

## How well it reads

`tools/benchmark.py` draws 132 synthetic reports in 11 layouts, 2,016 results,
each with a known answer. The first version of the reader took the same test.

| | First version | Now |
| --- | ---: | ---: |
| Read and judged correctly | 809 | 2,016 |
| Shown as not read, with a reason | 293 | 0 |
| Missed without a word | 909 | 0 |
| Judged wrongly | 5 | 0 |
| False emergency warnings | 5 | 0 |

Read that with care. The layouts were drawn by the person who wrote the reader,
and the reader was corrected until it passed, so this is a regression test and
not an accuracy claim. How it does on real labs' PDFs has not been measured yet.

Scans have their own test: 22 of the same reports printed to pictures at 300
dpi, tilted, blurred, speckled and saved as JPEG, then read by the real page in
headless Chrome. Of 336 results, 319 (95%) came out exactly right. 15 came
back with a name too garbled to recognise, and 2 had a digit wrong. Both were
marked for a closer look. Before lost decimal points were put back from the
picture, 281 (84%) were right and 40 were wrong. Reading took 3 to 9 seconds a
page on a laptop. That is why nothing read off a scan is judged until a person
has checked it.

## How a value gets its colour

1. **Critical limits** come first and are never overridden. The explanation
   layer is bypassed.
2. **Guideline bands** apply where one exists (NCEP ATP III for lipids, ADA for
   HbA1c and fasting glucose). They are the only source of "borderline", because
   a printed range is a single interval and cannot express it.
3. **The range printed on the report** judges everything else. Our own table is
   used only when none was printed, and the page says so.

Where a guideline and the printed range disagree, the more cautious one sets the
colour. Anything that cannot be judged is listed with the reason, never dropped.
Reports for under-18s are shown without verdicts, since adult ranges do not
apply.

## Privacy and security

- The PDF is read in memory and discarded when the request ends. There is no
  server-side database.
- Saved reports live in the visitor's own browser (IndexedDB) as the printed
  rows only. The page posts them back to be judged afresh, so old reports pick
  up corrections, and a verdict can never be sent in.
- `default-src 'none'` with a new script nonce on every response. The page
  cannot contact another site, and text out of a PDF cannot run as code.
- Request size is capped before the body is read, CSV cells are guarded against
  formula injection, and passwords are used once and never echoed.

## Known limits

- **No clinician has reviewed the critical limits or the Hindi text.** Both
  pages say so until someone has. `CLINICAL_REVIEW_PENDING` gates the notice.
- **Not yet tested on real lab PDFs**, only on synthetic ones.
- **Scans need checking.** About one row in twenty is missed or misread,
  mostly a name too garbled to recognise. Handwriting is not read, and
  neither are photos; both can be typed in. Scan reading has not been tried
  in Safari or on phones.
- **Results written in words are not explained**, such as microbiology stains
  and cultures ("Negative", "No growth"). The page says so instead of showing
  an empty report.
- It describes results. It does not diagnose, and never suggests a drug or dose.

## Run it

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # .venv/bin on Linux and macOS
.venv/Scripts/python -m uvicorn app.main:app --reload
.venv/Scripts/python -m pytest
.venv/Scripts/python tools/benchmark.py
```

On Windows keep the virtual environment at a short path: long paths break DLL
loading inside it.

`render.yaml` is a Render Blueprint. Pushing to `master` runs the tests on
GitHub and redeploys the site. Render's free plan sleeps after 15 idle minutes,
so on Render the app visits its own front page every ten minutes
(`app/awake.py`); `.github/workflows/keep-awake.yml` wakes it if it sleeps
anyway. Awake all month, it uses 744 of the 750 free hours Render gives a
workspace, so it must be the only free service there.

## Layout

```
labexplain/        the engine: no web code, no network
  extract.py       pdfplumber lines -> rows, read from the right
  scan.py          pages of a scan -> pictures, for OCR in the browser
  units.py         unit spellings -> canonical; unknown means refuse
  parameters.py    74 tests: aliases, units, LOINC, critical limits, bands
  classify.py      the arithmetic that sets every colour
  reference.py     day-to-day variation and change limits
  trends.py        what changed between reports, chart.py draws it
  checks.py        values that must agree with each other
  patterns.py      results that belong together
  derived.py       eGFR, non-HDL, average glucose
  nuance.py        how far outside, and whether a repeat could differ
  copy.py hindi.py the words; no digits, no diagnoses
  verify.py        rejects a number nobody measured
  explain.py       facts -> sentences; the only place a model could fit
  export.py        CSV, FHIR, text, JSON
  evidence.py      the research behind it
app/               FastAPI, server-rendered pages, no build step
  awake.py         on Render, visits itself so the free plan doesn't sleep
  static/ocr/      Tesseract.js 7 files, served from here; README has sources
  static/dots.js   puts back decimal points Tesseract folds into a digit
tools/             benchmark.py, make_fixtures.py, demo.py
tests/
```
