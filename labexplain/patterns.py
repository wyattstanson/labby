"""Results that doctors read together.

A list of flags hides the fact that four of them may be one story. Low
haemoglobin, small cells and a wide spread of cell sizes are not three
problems. Pointing that out cuts the number of things to worry about, and
gives the reader one good question in place of three poor ones.

These are rules, written out, and the wording stops at "read together". None
names a disease the reader has. A pattern never involves a critical value:
that result has its own banner and needs no company.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .models import Finding, Tier


@dataclass(frozen=True)
class Pattern:
    title: str
    text: str
    codes: tuple[str, ...]
    question: str


class _Facts:
    def __init__(self, findings: Sequence[Finding]) -> None:
        self._by_code = {f.code: f for f in findings
                         if f.tier not in (Tier.UNKNOWN, Tier.CRITICAL)}

    def low(self, *codes: str) -> bool:
        return all(self._side(c) == "low" for c in codes)

    def high(self, *codes: str) -> bool:
        return all(self._side(c) == "high" for c in codes)

    def fine(self, *codes: str) -> bool:
        return all(c in self._by_code and self._by_code[c].tier is Tier.IN_RANGE
                   for c in codes)

    def _side(self, code: str) -> str | None:
        f = self._by_code.get(code)
        return None if f is None or f.tier is Tier.IN_RANGE else f.direction


def find_patterns(findings: Sequence[Finding]) -> list[Pattern]:
    f = _Facts(findings)
    out: list[Pattern] = []

    def add(title: str, codes: tuple[str, ...], text: str, question: str) -> None:
        out.append(Pattern(title, text, codes, question))

    # ------------------------------------------------------------ red cells
    if f.low("hemoglobin", "mcv"):
        text = ("Haemoglobin is low and the cells are small. Doctors read these as "
                "one finding, and the usual next question is whether iron is low or "
                "whether small cells run in the family.")
        if f.low("ferritin"):
            text += " Your ferritin is low as well, which points towards iron."
        elif f.fine("ferritin"):
            text += (" Your ferritin is in range, so ask what else could explain "
                     "small cells.")
        also = tuple(c for c in ("hematocrit", "rbc", "mch", "ferritin") if f.low(c))
        add("Low haemoglobin with small red cells", ("hemoglobin", "mcv", *also), text,
            "My haemoglobin and cell size are both low. Is this iron, or something "
            "inherited?")
    elif f.low("hemoglobin") and f.high("mcv"):
        also = tuple(c for c in ("hematocrit", "rbc", "vitamin_b12", "folate") if f.low(c))
        add("Low haemoglobin with large red cells", ("hemoglobin", "mcv", *also),
            "Haemoglobin is low and the cells are large. Doctors read these as one "
            "finding, and vitamin B12 and folate are the usual things to check "
            "first.",
            "My haemoglobin is low and my red cells are large. Should B12 and "
            "folate be checked?")
    elif f.low("ferritin") and f.fine("hemoglobin"):
        add("Low iron stores, haemoglobin still in range", ("ferritin", "hemoglobin"),
            "Iron stores run down before haemoglobin falls. Your haemoglobin is still "
            "in range, so this is the early end of that process.",
            "My iron stores are low but my haemoglobin is fine. Should I act now or "
            "wait?")

    if f.high("ferritin") and (f.high("crp") or f.high("esr")):
        add("High ferritin alongside inflammation", ("ferritin", "crp", "esr"),
            "Inflammation raises ferritin whether or not there is extra iron. With "
            "both up together, ferritin says little about your iron until the "
            "inflammation settles.",
            "Is my ferritin high because of inflammation rather than iron?")

    # ---------------------------------------------------------------- liver
    if f.high("alt", "ast"):
        add("Both liver enzymes are up", ("alt", "ast"),
            "AST also comes from muscle, but ALT comes mostly from the liver. Both "
            "being up makes the liver the more likely source than a hard workout.",
            "Both my liver enzymes are raised. What should be checked next?")
    elif f.high("ast") and f.fine("alt"):
        add("AST is up, ALT is not", ("ast", "alt"),
            "ALT comes mostly from the liver and yours is in range. AST also comes "
            "from muscle, so exercise or an injury is worth mentioning.",
            "Only my AST is raised. Could it be from muscle?")
    if f.high("alp", "ggt"):
        add("ALP and GGT are up together", ("alp", "ggt"),
            "ALP comes from bone as well as from bile ducts. GGT does not come from "
            "bone, so both being up points towards the liver side.",
            "ALP and GGT are both raised. Should my bile ducts be looked at?")
    elif f.high("alp") and f.fine("ggt"):
        add("ALP is up, GGT is not", ("alp", "ggt"),
            "GGT usually rises too when bile flow is the reason. Yours is in range, "
            "so bone is worth asking about, including vitamin D.",
            "My ALP is raised but GGT is not. Could it be from bone?")
    if f.high("total_bilirubin") and f.fine("direct_bilirubin", "alt"):
        add("Bilirubin is up, the rest of the liver looks quiet",
            ("total_bilirubin", "direct_bilirubin", "alt"),
            "The processed part of bilirubin and the main liver enzyme are both in "
            "range. This combination is often the harmless inherited variation "
            "called Gilbert syndrome.",
            "Could my raised bilirubin be Gilbert syndrome?")

    # --------------------------------------------------- sugar and fats
    if f.high("triglycerides") and f.low("hdl"):
        add("High triglycerides with low HDL", ("triglycerides", "hdl"),
            "These two tend to move together, and the same things move both: "
            "sugar and refined flour, weight around the middle, and exercise.",
            "My triglycerides are high and HDL is low. Should my sugar and waist "
            "size be part of this conversation?")
    if f.high("hba1c", "fasting_glucose"):
        add("Two sugar tests agree", ("hba1c", "fasting_glucose"),
            "One is a snapshot of a single morning and the other an average of "
            "roughly three months. When they point the same way, a one-off bad "
            "day is a less likely explanation.",
            "Both my sugar tests are above target. What is the next step?")
    elif f.high("fasting_glucose") and f.fine("hba1c"):
        add("Two sugar tests disagree", ("fasting_glucose", "hba1c"),
            "That morning's sugar was up but the average of roughly three months "
            "is in range. A poor night, stress, illness or an incomplete fast can "
            "do that.",
            "My fasting sugar is up but HbA1c is fine. Should the fasting test be "
            "repeated?")

    # --------------------------------------------------------------- kidney
    if f.high("creatinine") and (f.high("urea") or f.high("bun")):
        add("Creatinine and urea are up together", ("creatinine", "urea", "bun"),
            "Both are waste the kidneys clear. Dehydration raises both as well, so "
            "a repeat after drinking normally is a common next step.",
            "My creatinine and urea are both raised. Could it be dehydration, and "
            "when should I repeat them?")
    elif (f.high("urea") or f.high("bun")) and f.fine("creatinine"):
        add("Urea is up, creatinine is not", ("urea", "bun", "creatinine"),
            "Creatinine follows the kidneys more closely. With it in range, too "
            "little water or a lot of protein is a common explanation.",
            "Only my urea is raised. Am I drinking enough?")

    # -------------------------------------------------------------- thyroid
    if f.high("tsh") and (f.low("ft4") or f.low("t4")):
        add("TSH is up and thyroid hormone is down", ("tsh", "ft4", "t4"),
            "The brain is pushing harder and the gland is still producing less. The "
            "two results support each other.",
            "My TSH is high and T4 is low. What happens next?")
    elif f.high("tsh") and (f.fine("ft4") or f.fine("t4")):
        add("TSH is up, thyroid hormone is in range", ("tsh", "ft4", "t4"),
            "The brain is pushing harder and, for now, the gland is keeping up. "
            "Doctors often repeat the test before deciding anything.",
            "My TSH is high but T4 is fine. Should we repeat it or treat it?")
    elif f.low("tsh") and (f.high("ft4") or f.high("t4") or f.high("ft3") or f.high("t3")):
        add("TSH is down and thyroid hormone is up", ("tsh", "ft4", "t4", "ft3", "t3"),
            "The brain has eased off because there is already more hormone than "
            "usual. The two results support each other.",
            "My TSH is low and my thyroid hormone is high. What happens next?")

    # ------------------------------------------------------------- minerals
    if f.low("calcium", "albumin"):
        add("Calcium and albumin are both low", ("calcium", "albumin"),
            "Part of the calcium in blood rides on albumin. When albumin is low, "
            "calcium looks low even if the part your body uses is fine.",
            "Is my calcium still low once my albumin is taken into account?")

    present = {x.code for x in findings}
    return [Pattern(p.title, p.text, tuple(c for c in p.codes if c in present),
                    p.question) for p in out]
