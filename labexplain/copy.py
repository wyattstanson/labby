"""Plain-language content for each parameter.

Rules this file follows, and they are not stylistic:

* **Describe, never diagnose.** "Fewer red cells are carrying oxygen around
  your body" is a description. "You have anaemia" is a diagnosis, and this
  product does not make them.
* **No digits anywhere.** Every number the user sees must come from their own
  report. `verify.py` enforces that by checking generated text against the
  measured values, and that check only works if the copy itself is digit-free.
  Write "about three months" as "roughly three months".
* **Causes are plural and hedged.** A single value rarely has one cause, and
  listing one invites the reader to conclude it is theirs.
* **Lifestyle lines are generic and optional.** They are suppressed entirely
  for critical findings. Nobody needs dietary advice during an emergency.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Copy:
    measures: str
    high: str | None = None
    low: str | None = None
    lifestyle: str | None = None


COPY: dict[str, Copy] = {
    # ---------------------------------------------------------------- CBC
    "hemoglobin": Copy(
        measures="the protein in red blood cells that carries oxygen around "
                 "your body",
        low="fewer red cells are carrying oxygen than expected, which is what "
            "doctors are describing when they say anaemia. Iron deficiency is "
            "the most common reason in India, but blood loss, vitamin B-twelve "
            "or folate deficiency and long-term illness can all do it",
        high="blood is more concentrated than expected. Dehydration is a common "
             "and harmless reason; living at altitude, smoking and some lung "
             "and bone-marrow conditions also raise it",
        lifestyle="Iron-rich foods such as dal, green leafy vegetables, jaggery "
                  "and meat help, and vitamin C alongside them improves "
                  "absorption. Tea and coffee with meals reduce it.",
    ),
    "wbc": Copy(
        measures="the number of white blood cells, which are your immune "
                 "system's responders",
        high="the count rises during infections, after injury or stress, and "
             "with some medicines such as steroids",
        low="a low count can follow a viral illness, some medicines, or a "
            "problem with how the marrow is producing cells",
    ),
    "platelets": Copy(
        measures="the cell fragments that let blood clot",
        low="clotting may be slower than usual. Viral infections, including "
            "dengue, are a common temporary cause",
        high="counts rise temporarily after infection or inflammation, and "
             "less often because the marrow is producing too many",
    ),
    "hematocrit": Copy(
        measures="the share of your blood made up of red cells",
        low="it usually moves together with haemoglobin and points the same way",
        high="often simple dehydration, since less fluid makes the cell share "
             "look larger",
    ),
    "mcv": Copy(
        measures="the average size of your red blood cells",
        low="smaller than usual cells, which commonly points towards iron "
            "deficiency",
        high="larger than usual cells, which commonly points towards vitamin "
             "B-twelve or folate deficiency, or regular alcohol use",
    ),
    "rdw": Copy(
        measures="how much your red blood cells vary in size from each other",
        high="a mix of sizes often appears early in iron, B-twelve or folate "
             "deficiency, sometimes before other values move",
    ),

    # -------------------------------------------------------------- Lipid
    "total_cholesterol": Copy(
        measures="all the cholesterol in your blood added together, the good "
                 "and the bad",
        high="more cholesterol is circulating than is ideal over the long run. "
             "On its own this number matters less than the split between LDL "
             "and HDL below it",
        lifestyle="Less fried and packaged food, more fibre from oats, pulses "
                  "and vegetables, and regular brisk walking all move this.",
    ),
    "ldl": Copy(
        measures="the cholesterol that deposits in artery walls, which is why "
                 "it is called the bad one",
        high="more is circulating than is ideal. This is the lipid number most "
             "strongly tied to long-term heart risk, and it is also the one "
             "that responds best to change",
        lifestyle="Cutting back on fried food, vanaspati and palm oil helps "
                  "most. Regular exercise and soluble fibre help steadily.",
    ),
    "hdl": Copy(
        measures="the cholesterol that carries other cholesterol away from "
                 "your arteries, which is why higher is better here",
        low="less of the protective kind is circulating than is ideal",
        high="this is the one lipid where a high number is good news",
        lifestyle="Aerobic exercise is the single most reliable way to raise "
                  "it. Stopping smoking raises it too.",
    ),
    "triglycerides": Copy(
        measures="a fat your body stores for energy and releases between meals",
        high="more is circulating than is ideal. This number reacts quickly to "
             "sugar, refined carbohydrates and alcohol, and it is also strongly "
             "affected by whether you fasted properly before the test",
        lifestyle="Sugar, white rice, maida and alcohol move this one fastest. "
                  "Cutting them often shows a difference within weeks.",
    ),
    "vldl": Copy(
        measures="a cholesterol fraction usually calculated from your "
                 "triglycerides rather than measured directly",
        high="it generally rises and falls with triglycerides",
    ),

    # ------------------------------------------------------------ Thyroid
    "tsh": Copy(
        measures="the signal your brain sends telling the thyroid gland to "
                 "work harder",
        high="a louder signal usually means the thyroid is underactive, since "
             "the body is having to push it. This is the commonest thyroid "
             "pattern and it is very treatable",
        low="a quieter signal usually means the thyroid is overactive and the "
            "body is easing off",
    ),
    "t3": Copy(measures="one of the two main thyroid hormones"),
    "t4": Copy(measures="the main hormone the thyroid gland releases"),
    "ft3": Copy(measures="the freely available share of one thyroid hormone"),
    "ft4": Copy(measures="the freely available share of the main thyroid hormone"),

    # ---------------------------------------------------------- Glycaemic
    "hba1c": Copy(
        measures="your average blood sugar over roughly the last three months, "
                 "which is why a single day of careful eating does not move it",
        high="average sugar has been running higher than ideal over that whole "
             "period",
        lifestyle="Walking after meals, smaller portions of rice and roti, and "
                  "steady weight loss all move this over a few months.",
    ),
    "fasting_glucose": Copy(
        measures="your blood sugar after an overnight fast",
        high="sugar was higher than ideal on the morning of the test. A single "
             "reading is a snapshot, so this is usually repeated or read "
             "alongside glycated haemoglobin before anything is concluded",
        low="sugar was lower than expected, which can follow a long fast or "
            "some diabetes medicines",
        lifestyle="Regular meal timing and a walk after dinner both help.",
    ),
    "pp_glucose": Copy(
        measures="your blood sugar measured after a meal",
        high="sugar rose higher after eating than is ideal",
    ),

    # ---------------------------------------------------------------- LFT
    "alt": Copy(
        measures="an enzyme that sits inside liver cells and leaks into blood "
                 "when they are irritated",
        high="the liver is under some strain. Fatty liver is by far the most "
             "common reason in India; alcohol, some medicines and viral "
             "hepatitis also raise it",
        lifestyle="Alcohol, sugary drinks and weight around the middle are the "
                  "usual drivers. Even modest weight loss moves this one.",
    ),
    "ast": Copy(
        measures="an enzyme found in the liver and also in muscle",
        high="it rises with liver strain, and also after heavy exercise or a "
             "muscle injury, which is why it is read next to ALT rather than "
             "on its own",
    ),
    "alp": Copy(
        measures="an enzyme from the liver's bile ducts and from bone",
        high="it can reflect bile flow, bone turnover, or simply growth in "
             "younger people",
    ),
    "ggt": Copy(
        measures="an enzyme that is sensitive to alcohol and to bile flow",
        high="commonly raised by regular alcohol, and useful for telling a "
             "liver source from a bone source when ALP is also raised",
    ),
    "total_bilirubin": Copy(
        measures="a yellow pigment made when old red blood cells are broken "
                 "down",
        high="more is circulating than usual. A mild rise is often Gilbert "
             "syndrome, a harmless inherited variation; larger rises point to "
             "the liver or bile ducts",
    ),
    "albumin": Copy(
        measures="the main protein the liver makes, which holds fluid inside "
                 "blood vessels",
        low="the liver may be making less, or protein may be lost through the "
            "kidneys or gut, or intake may simply be low",
    ),
    "total_protein": Copy(
        measures="all the protein in your blood added together"),
    "globulin": Copy(
        measures="the protein fraction that includes your antibodies"),

    # ---------------------------------------------------------------- KFT
    "creatinine": Copy(
        measures="a waste product from normal muscle activity that healthy "
                 "kidneys clear steadily",
        high="the kidneys are clearing less than expected. Dehydration, a very "
             "muscular build, heavy protein supplements and some medicines all "
             "raise it without kidney disease, so it is read alongside urea",
        low="often simply low muscle mass, and rarely a concern on its own",
        lifestyle="Staying properly hydrated matters, and so does caution with "
                  "painkillers taken regularly without advice.",
    ),
    "urea": Copy(
        measures="a waste product from protein breakdown that the kidneys clear",
        high="it rises with reduced kidney clearance, but also with "
             "dehydration and a high protein intake",
    ),
    "bun": Copy(
        measures="the nitrogen part of urea, reported instead of urea by some "
                 "labs"),
    "uric_acid": Copy(
        measures="a waste product from breaking down purines, which come from "
                 "certain foods and from your own cells",
        high="more is circulating than usual. It can crystallise in joints, "
             "which is what gout is, though many people with a high level never "
             "get symptoms",
        lifestyle="Red meat, organ meat, shellfish, beer and sugary drinks "
                  "raise it. Water and weight loss lower it.",
    ),
    "sodium": Copy(
        measures="the main salt in your blood, which governs fluid balance",
        low="usually reflects too much water relative to salt rather than too "
            "little salt",
        high="usually reflects too little water rather than too much salt",
    ),
    "potassium": Copy(
        measures="a salt that your heart and muscles depend on to work "
                 "properly",
        high="levels above the usual range matter because the heart is "
             "sensitive to this one. A squeezed or delayed blood sample can "
             "also raise it falsely, so it is often repeated",
        low="low levels can follow vomiting, diarrhoea or some blood pressure "
            "medicines",
    ),
    "chloride": Copy(measures="a salt that moves with sodium to balance fluids"),
    "calcium": Copy(
        measures="the mineral your bones, nerves and muscles depend on",
        high="can reflect the parathyroid glands, vitamin D, or dehydration",
        low="can reflect low vitamin D, low albumin, or the parathyroid glands",
    ),
}


def for_code(code: str) -> Copy | None:
    return COPY.get(code)
