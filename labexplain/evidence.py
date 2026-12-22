"""What the research found, as data. Shown on /evidence and the landing page.

The counts are keyword matches over 427 de-duplicated public reviews of 23
apps. They are not a survey: the lab-app and portal reviews were collected from
the critical end on purpose, so a share of this sample is not a share of users.
No reviewer is named and no review is quoted.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple


class Complaint(NamedTuple):
    theme: str
    reviews: int        # matching reviews, any rating
    low: int            # of those, three stars or fewer
    apps: int
    problem: str
    answer: str


REVIEWS, APPS, LOW_REVIEWS = 427, 23, 265

COMPLAINTS: tuple[Complaint, ...] = (
    Complaint("Plain words", 50, 15, 14,
              "Results arrive as numbers and abbreviations with nothing to explain them.",
              "Every test is described in plain English and in Hindi, with what high and low can mean."),
    Complaint("Paywalls and fees", 32, 29, 10,
              "The answer is behind a subscription, often after the upload.",
              "No price and no account."),
    Complaint("Crashes and errors", 26, 25, 8,
              "The app fails and gives no reason.",
              "Scans are read on your device; locked, damaged and oversized files each get their own message and a way forward."),
    Complaint("Trends over time", 25, 14, 10,
              "Old reports cannot be lined up with new ones.",
              "Compare up to six PDFs at once, or keep reports in your own browser and chart every test."),
    Complaint("Privacy and spam", 21, 21, 5,
              "A phone number is the price of entry, and the sales calls follow.",
              "Nothing to sign up for. The PDF is read in memory and dropped when the page loads."),
    Complaint("Family members", 18, 9, 7,
              "One login, one person.",
              "Saved reports are grouped under any name you choose, on your device only."),
    Complaint("Login and OTP", 18, 18, 6,
              "The code never arrives.",
              "There is no login."),
    Complaint("Export and sharing", 16, 12, 9,
              "Results can be looked at but not taken anywhere.",
              "Print it, copy it, or download a spreadsheet or a FHIR file that hospital software can read."),
    Complaint("Missing tests", 15, 13, 8,
              "Half of the report is not supported.",
              "Tests outside our list are still checked against the range your lab printed."),
    Complaint("Wrong results", 13, 13, 6,
              "A value on the screen does not match the paper.",
              "Each result shows the line it came from, related numbers are cross-checked, and any of them can be corrected."),
    Complaint("Advertisements", 12, 11, 7,
              "Adverts beside medical results.",
              "None. The page's own security policy blocks every outside address."),
    Complaint("Language", 10, 2, 3,
              "English only, for parents who read Hindi.",
              "One button switches the explanations to Hindi, and your device can read them aloud."),
    Complaint("Report will not open", 10, 10, 6,
              "The lab's PDF is locked or will not load.",
              "Type the PDF's password with the upload. It opens the file and is then forgotten."),
)


class Study(NamedTuple):
    finding: str
    design: str
    source: str
    change: str


STUDIES: tuple[Study, ...] = (
    Study("Chatbot explanations of lab reports were superficial, and the size of a deviation was "
          "seldom considered.",
          "Ten simulated reports, judged by specialists from the European federation of "
          "laboratory medicine, 2023.",
          "PMID 37083166",
          "Every flagged result says whether it is just outside, outside or far outside the limit."),
    Study("Between 22 and 33 percent of chatbot answers about blood counts overestimated the "
          "condition.",
          "One hundred blood-count questions put to several chatbots, 2024.",
          "PMID 38804035",
          "No model judges anything. The colour comes from arithmetic, and a result near a limit "
          "says that a repeat could land on the other side."),
    Study("A reference range labels about 5 in 100 healthy people abnormal, on every test.",
          "Review of how reference intervals are built and read, 2025.",
          "PMID 40268322",
          "Long reports explain how many flags chance alone would produce."),
    Study("Laboratories print different limits for the same test. They varied by about 16 percent "
          "at the top of the range and 27 percent at the bottom.",
          "246,842 printed intervals for 47 tests, from 726,000 requests, 2025.",
          "PMID 41459577",
          "The range printed on your own report always wins. Ours is used only when none was printed."),
    Study("Horizontal bars with coloured blocks worked best for showing patients where a result "
          "falls.",
          "Systematic review of 18 studies, 2024.",
          "PMID 39133906",
          "Every result is drawn that way, with a marker where yours falls."),
)


class Source(NamedTuple):
    used_for: str
    source: str


SOURCES: tuple[Source, ...] = (
    Source("Critical limits", "Kost 1990, a survey of US medical centres (PMID 2296127); the Croatian "
           "Chamber of Medical Biochemists (PMID 31624464); a Spanish tertiary hospital (PMID "
           "30591814). Where they differ, the limit that fires sooner is used."),
    Source("Day-to-day variation", "Within-person biological variation from the Bio-Rad Q-1680 "
           "table, based on the EFLM Biological Variation Database."),
    Source("Is a change real?", "Reference change value in its log-normal form, as restated in Paal "
           "and colleagues 2021 (PMID 34393596), at 95 percent."),
    Source("eGFR", "CKD-EPI 2021 creatinine equation, as published by the US National Institute of "
           "Diabetes and Digestive and Kidney Diseases. Bands from KDIGO."),
    Source("LDL estimate", "Friedewald equation, not used once triglycerides reach 400 mg/dL."),
    Source("Guideline bands", "NCEP ATP III for cholesterol and triglycerides, ADA Standards of "
           "Care for glucose and HbA1c."),
    Source("Test codes", "LOINC, from the US National Library of Medicine tables."),
)


def _benchmark() -> dict | None:
    path = Path(__file__).with_name("benchmark.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


#: Written by tools/benchmark.py. None until it has been run.
BENCHMARK: dict | None = _benchmark()
