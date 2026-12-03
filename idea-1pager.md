# AI Lab Report Explainer

**Aryansh Sinha | Week 1 idea doc | 29 Nov 2026**

## Problem

A routine blood panel is a table of 30 to 60 numbers. The lab marks values H or L and stops
there. The patient gets no sense of *how far* off a value is, whether it matters, or what to do
in the two to four weeks before a doctor explains it. So they either ignore it or search the
parameter name and land on the worst-case result.

## Who it's for

Adults in India who get an annual or doctor-ordered panel (CBC, lipid, thyroid, HbA1c, LFT/KFT)
and have a gap before anyone walks them through it.

## What it does

Upload the report PDF. Get back every parameter with a plain-language explanation of what it
measures, a colour tier showing how far outside range it sits, and the option to ask follow-up
questions scoped to that report only.

## How it works

1. **Extract.** pdfplumber for text-layer PDFs, OCR fallback for scanned reports from small labs.
   Layout templates for the big chains, positional column clustering as the generic path.
2. **Normalise.** Alias map (Hb / HGB / Haemoglobin to one code), unit conversion, LOINC where available.
3. **Classify.** Plain arithmetic against the reference range printed on that report. The lab's own
   range wins; a built-in table is only used when the PDF prints none. Four tiers: in range,
   borderline, out of range, critical.
4. **Explain.** The LLM runs last and never sees the raw PDF or decides a flag. It receives the
   already-classified numbers and writes prose. That is what stops it inventing a result.
5. **Critical values** (K+ > 6.0, Hb < 7, glucose > 400 and similar) skip the LLM entirely and render
   a fixed "get seen today" banner. No lifestyle tips bolted onto an emergency.

## Not doing

No diagnosis, no drug or dosage suggestions, no "you probably have X", no imaging or biopsy
narratives. Numeric panels only.

## Why not just paste it into ChatGPT

The honest answer has to be specific, or the project doesn't justify itself:
flags come from arithmetic so the same report always classifies the same way;
it uses the lab's printed range for that assay, not a generic textbook range;
the PDF is processed in memory and never stored;
and it can trend a parameter across reports over time, which a chat session can't.

## v1 scope

About 40 parameters across five panels: CBC, lipid, thyroid, HbA1c + fasting glucose, LFT/KFT.
That covers most routine reports. Anything else is extracted but labelled "not explained".

## Stack

Python + FastAPI, pdfplumber + PaddleOCR, Postgres (Supabase free tier) for the parameter dictionary
and opt-in trend history, server-rendered HTML + Tailwind so there is no Node build step.
LLM on a free tier (Gemini AI Studio or Groq) with local Ollama for development. The design assumes
zero API spend: one short call per report, nothing streaming, nothing per-keystroke.

## Risks

1. PDF layout variance is the real work, not the AI. Most of the build time goes here.
2. OCR can corrupt a digit. Mitigation: confidence threshold, and show the cropped source line next
   to every extracted value so the user can check it themselves.
3. Tone. "Borderline high" must read as neither alarming nor dismissive.

## This week's validation

Collect 8 to 10 anonymised reports across different labs (Lal PathLabs, Thyrocare, Metropolis, a
hospital lab, a small local one) and measure what fraction parse cleanly with pdfplumber alone.
That number decides whether week 2 is OCR work or UI work.

## Success criteria for the 8 weeks

- 90%+ of parameters extracted correctly on a held-out set of 20 reports.
- Zero numbers in the generated text that don't match the extracted table, checked automatically.
- Five non-technical testers can restate what each flagged value means in their own words.
