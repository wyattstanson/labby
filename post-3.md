# Public Post #3, Week 3: Integration & UI

## LinkedIn (primary)

Week 3. The plan said "connect a database". I added saved history without putting a single result on the server.

A lab report is about as private as data gets. Store it and I'm one mistake away from leaking it. Don't store it and nobody can compare this year's blood test with last year's, which is the most useful thing the tool can do.

So saved reports live in the visitor's own browser. The server reads the PDF in memory, sends back the page and forgets it. To compare two reports, the browser sends the saved rows back and they get judged again from scratch.

That had a second benefit I didn't plan. Only the printed rows are saved, never the verdicts. When I fix a mistake in how a value is judged, old reports pick up the fix.

The cost: clear your browser data and your history goes with it. There's a backup file for that.

Comparing also took more than drawing a line. Every blood test drifts on its own. Haemoglobin has to fall about 8 percent before it means much. Triglycerides, about 46. Anything less is labelled ordinary variation.

Free, no login, made-up sample included: https://labby-yi9b.onrender.com/sample

#buildinpublic #healthtech

---

## X / Twitter (three-tweet thread)

**1/3**

Week 3 of building a lab report explainer. The plan said "connect a database". I added saved history without storing a single result on the server.

**2/3**

Saved reports live in your own browser. Only the printed rows are kept, never the verdicts, so when I fix a mistake in how a value is judged, old reports pick up the fix. Clear your browser and they're gone, so there's a backup file.

**3/3**

Every blood test drifts on its own. Haemoglobin has to fall about 8 percent before it means much, triglycerides about 46. Less than that is labelled ordinary variation.

https://labby-yi9b.onrender.com/sample
