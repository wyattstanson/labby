# Public Post #1

## LinkedIn (primary)

_1139 characters of 3000. First ~140 characters show before "see more"._

Week 1 of an 8-week build. Picking the idea was the easy part. Scoping it honestly wasn't.

The project: a lab report explainer. Upload a blood test PDF, get back what each value actually means in plain language.

The obvious objection is that you can already paste a report into ChatGPT. So most of this week went into deciding what makes a separate tool worth building, and I landed on one rule:

The model never decides whether a value is abnormal.

That part is arithmetic. Value, unit, and the reference range printed on your own report, because every lab calibrates its assays slightly differently and a generic textbook range quietly gets it wrong. The LLM only receives the already-classified numbers and writes the explanation. It can't invent a result, because it never sees the raw PDF.

The genuinely hard part isn't the AI at all. It's that every lab formats its PDF differently, and half the small ones are scanned images.

Which is my ask: if you have a lab report PDF you'd be willing to share, anonymised, any lab, I want 8 to 10 across different labs to test extraction against. Comment or DM.

#buildinpublic #healthtech

---

## X / Twitter (three-tweet thread)

_The single-post version was 582 characters, past the 280 free-tier limit, so it is split._

**1/3** (142 characters)

Week 1 of an 8-week build: a lab report explainer. Upload a blood test PDF, get plain-language explanations of what each value actually means.

**2/3** (234 characters)

One rule the whole design hangs on: the model never decides whether a value is abnormal. That's arithmetic, against the reference range printed on your own report. The LLM only gets the already-classified numbers and writes the prose.

**3/3** (220 characters)

It can't hallucinate a result because it never sees the PDF. The hard part was never the AI anyway. Every lab formats its PDF differently. If you'd share a lab report, anonymised, any lab, I need 8 to 10 to test against.

