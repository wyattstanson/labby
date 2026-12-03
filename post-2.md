# Public Post #2 — Week 2, Core Build

## LinkedIn (primary)

_1,274 characters of 3,000. First ~140 characters show before "see more"._

Week 2. The prototype now reads a lab report PDF and explains it. One bug was worth more than the rest of the build.

The rule I set in week 1 was that the model never decides whether a value is abnormal. To keep myself honest I wrote a guard: scan every generated sentence, and reject any number that isn't in the patient's own report. Their measured value, their printed reference range, nothing else.

Then it started rejecting my own output.

"HbA1c measures your average blood sugar over roughly the last three months." Rejected. The checker had found the 1 in HbA1c and wanted to know which measurement that was. Same story with ×10⁶/µL, where the 10 belongs to the unit.

Both are names, not claims about anyone's blood. The fix took ten minutes.

What it told me was worth more than that. A safety check that has never fired is a safety check nobody has tested. Mine fired on first contact with real data, which is the only reason I now believe it works. It's also the piece that has to be standing before any language model goes near this, not bolted on after the first bad output.

The PDF is read in memory and discarded. Nothing is stored.

155 tests. Still after real lab report PDFs, anonymised, any lab, to test extraction against.

#buildinpublic #healthtech

---

## X / Twitter (three-tweet thread)

**1/3** (244 characters)

Week 2 of building a lab report explainer. The prototype reads a PDF and explains each value.

Rule from week 1: the model never decides whether a value is abnormal. So I wrote a guard that rejects any number in the output that nobody measured.

**2/3** (242 characters)

Then it rejected my own sentence.

"HbA1c measures your average blood sugar." The checker found the 1 in HbA1c and asked which measurement that was. Same with ×10⁶/µL, where the 10 is part of the unit.

Names, not claims about anyone's blood.

**3/3** (213 characters)

Ten minute fix. The lesson was bigger.

A safety check that has never fired is one nobody has tested. Mine fired on first contact with real data, which is why I now believe it works.

155 tests. Nothing is stored.
