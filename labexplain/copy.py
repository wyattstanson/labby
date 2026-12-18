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
* **No medicine is recommended, and none is to be stopped.** `skew` may say
  that a supplement distorts a test, because that is a fact about the test.
* **Questions are questions.** `ask_*` gives the reader something to say to a
  doctor. It never answers on the doctor's behalf.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Copy:
    measures: str
    high: str | None = None
    low: str | None = None
    lifestyle: str | None = None
    #: What can move the number without anything being wrong.
    skew: str | None = None
    ask_high: str | None = None
    ask_low: str | None = None

    @property
    def texts(self) -> tuple[str, ...]:
        """Every string in the entry, for tests that scan all of it."""
        return tuple(t for t in (self.measures, self.high, self.low,
                                 self.lifestyle, self.skew, self.ask_high,
                                 self.ask_low) if t)


_FASTING = ("Eating or drinking anything but water in the hours before the "
            "sample changes it, so check whether you had fasted.")
_BIOTIN = ("Biotin supplements, often sold for hair and nails, can distort many "
           "thyroid tests. Tell your doctor if you take them.")
_SAMPLE_BREAKDOWN = ("A sample that was squeezed, shaken or left standing can read "
                     "falsely high, because cells break open in the tube.")

COPY: dict[str, Copy] = {
    # ---------------------------------------------------------------- CBC
    "hemoglobin": Copy(
        measures="the protein in red blood cells that carries oxygen around "
                 "your body",
        low="fewer red cells are carrying oxygen than expected, which is what "
            "doctors are describing when they say anaemia. Iron deficiency is "
            "the most common reason in India, but blood loss, vitamin B12 "
            "or folate deficiency and long-term illness can all do it",
        high="blood is more concentrated than expected. Dehydration is a common "
             "and harmless reason; living at altitude, smoking and some lung "
             "and bone-marrow conditions also raise it",
        lifestyle="Iron-rich foods such as dal, green leafy vegetables, jaggery "
                  "and meat help, and vitamin C alongside them improves "
                  "absorption. Tea and coffee with meals reduce it.",
        skew="Dehydration pushes it up. Pregnancy, a drip or a heavy period "
             "pull it down.",
        ask_low="Should my iron stores, vitamin B12 and folate be checked "
                "to find out why this is low?",
        ask_high="Could this be dehydration, and should the test be repeated?",
    ),
    "rbc": Copy(
        measures="how many red blood cells there are in a given amount of blood",
        low="it usually falls together with haemoglobin and points the same way",
        high="often dehydration, or the body making more cells to carry enough "
             "oxygen. Many small cells can also be an inherited trait",
        skew="Dehydration makes the count look higher than it is.",
        ask_low="Does this fit with my haemoglobin, and what would explain both?",
        ask_high="Is this count explained by dehydration or by the size of my "
                 "red cells?",
    ),
    "wbc": Copy(
        measures="the number of white blood cells, which are your immune "
                 "system's responders",
        high="the count rises during infections, after injury or stress, and "
             "with some medicines such as steroids",
        low="a low count can follow a viral illness, some medicines, or a "
            "problem with how the marrow is producing cells",
        skew="Hard exercise, stress, smoking and pregnancy all raise it for a "
             "while.",
        ask_high="Is there an infection or inflammation to look for, and when "
                 "should this be repeated?",
        ask_low="Could a recent viral illness or one of my medicines explain "
                "this, and when should it be repeated?",
    ),
    "platelets": Copy(
        measures="the cell fragments that let blood clot",
        low="clotting may be slower than usual. Viral infections, including "
            "dengue, are a common temporary cause",
        high="counts rise temporarily after infection or inflammation, with "
             "low iron, and less often because the marrow is producing too many",
        skew="Platelets sometimes clump in the tube, which makes a machine "
             "count read falsely low. A look under the microscope settles it.",
        ask_low="Was clumping ruled out, and how soon should the count be "
                "repeated?",
        ask_high="Could an infection or low iron be behind this count?",
    ),
    "hematocrit": Copy(
        measures="the share of your blood made up of red cells",
        low="it usually moves together with haemoglobin and points the same way",
        high="often simple dehydration, since less fluid makes the cell share "
             "look larger",
        skew="How much you had to drink that day moves it.",
        ask_low="Does this fit with my haemoglobin, and what would explain both?",
        ask_high="Could this be dehydration?",
    ),
    "mcv": Copy(
        measures="the average size of your red blood cells",
        low="smaller than usual cells, which commonly points towards iron "
            "deficiency, or an inherited trait such as thalassaemia",
        high="larger than usual cells, which commonly points towards vitamin "
             "B12 or folate deficiency, regular alcohol use, or a slow "
             "thyroid",
        ask_low="Is this more likely low iron or an inherited trait, and which "
                "test would tell them apart?",
        ask_high="Should my vitamin B12, folate and thyroid be checked?",
    ),
    "mch": Copy(
        measures="the average amount of haemoglobin inside one red blood cell",
        low="each cell is carrying less haemoglobin than usual, which often "
            "goes with small cells and low iron",
        high="each cell is carrying more than usual, mostly because the cells "
             "are larger",
        ask_low="Does this go with low iron?",
        ask_high="Does this go with larger red cells, and why would they be "
                 "larger?",
    ),
    "mchc": Copy(
        measures="how tightly haemoglobin is packed inside your red blood cells",
        low="the cells are paler than usual, which often goes with low iron",
        high="often a problem with the sample rather than with you, and "
             "occasionally a change in the shape of the cells",
        skew=_SAMPLE_BREAKDOWN,
        ask_low="Does this go with low iron?",
        ask_high="Could this be a sample problem, and is a repeat worthwhile?",
    ),
    "rdw": Copy(
        measures="how much your red blood cells vary in size from each other",
        high="a mix of sizes often appears early in iron, B12 or folate "
             "deficiency, sometimes before other values move",
        low="cells that are very even in size, which is not a concern",
        ask_high="Should iron, vitamin B12 or folate be checked?",
    ),
    "neutrophils": Copy(
        measures="the share of white cells that deal mainly with bacteria",
        high="the share rises with bacterial infection, stress, injury and "
             "steroid medicines",
        low="the share can fall after a viral illness or with some medicines. "
            "The actual count matters more than the percentage",
        skew="Hard exercise and stress push it up for a few hours.",
        ask_high="Is there an infection to look for?",
        ask_low="What is my neutrophil count, rather than the percentage?",
    ),
    "lymphocytes": Copy(
        measures="the share of white cells that deal mainly with viruses and "
                 "remember past infections",
        high="the share often rises during and after a viral illness",
        low="the share can fall with stress, steroid medicines or a severe "
            "infection, or simply because another white cell has gone up",
        ask_high="Could a recent viral illness explain this?",
        ask_low="Is this a real fall, or only a smaller share because other "
                "cells rose?",
    ),
    "monocytes": Copy(
        measures="the share of white cells that clear up debris after infection",
        high="the share often rises while the body recovers from an infection, "
             "and with long-running inflammation",
        low="rarely means anything on its own",
        ask_high="Is this part of recovering from an infection?",
    ),
    "eosinophils": Copy(
        measures="the share of white cells involved in allergy and in fighting "
                 "parasites",
        high="common with allergies, asthma, eczema and worm infections, and "
             "with some medicines",
        low="rarely means anything on its own",
        ask_high="Could an allergy, a worm infection or a medicine explain this?",
    ),
    "basophils": Copy(
        measures="the share of the rarest white cell, which takes part in "
                 "allergic reactions",
        high="a small rise is usually from allergy or inflammation",
        low="normal for many people, because there are so few of them",
        ask_high="Is this worth repeating?",
    ),
    "abs_neutrophils": Copy(
        measures="the actual number of white cells that deal mainly with "
                 "bacteria",
        high="the number rises with bacterial infection, stress, injury and "
             "steroid medicines",
        low="fewer of these cells means less protection against bacteria. Some "
            "medicines and viral illnesses lower it, and some people are "
            "naturally a little low",
        skew="Hard exercise and stress push it up for a few hours.",
        ask_high="Is there an infection to look for?",
        ask_low="How low is this for me, and what should I do if I get a fever?",
    ),
    "abs_lymphocytes": Copy(
        measures="the actual number of white cells that deal mainly with viruses",
        high="the number often rises during and after a viral illness",
        low="the number can fall with stress, steroid medicines or a severe "
            "infection",
        ask_high="Could a recent viral illness explain this, and when should it "
                 "be repeated?",
        ask_low="Could a recent illness or a medicine explain this?",
    ),
    "abs_monocytes": Copy(
        measures="the actual number of white cells that clear up debris after "
                 "infection",
        high="it often rises while the body recovers from an infection",
        low="rarely means anything on its own",
        ask_high="Is this part of recovering from an infection?",
    ),
    "abs_eosinophils": Copy(
        measures="the actual number of white cells involved in allergy and in "
                 "fighting parasites",
        high="common with allergies, asthma, eczema and worm infections, and "
             "with some medicines",
        low="rarely means anything on its own",
        ask_high="Could an allergy, a worm infection or a medicine explain this?",
    ),
    "abs_basophils": Copy(
        measures="the actual number of the rarest white cell, which takes part "
                 "in allergic reactions",
        high="a small rise is usually from allergy or inflammation",
        low="normal for many people, because there are so few of them",
        ask_high="Is this worth repeating?",
    ),
    "mpv": Copy(
        measures="the average size of your platelets. Younger platelets are "
                 "larger",
        high="more young platelets are in circulation, often because the body "
             "is replacing them",
        low="more of the platelets are older and smaller",
        skew="Platelets swell as the tube stands, so a delayed sample reads "
             "high.",
        ask_high="Does this matter if my platelet count is in range?",
        ask_low="Does this matter if my platelet count is in range?",
    ),

    # -------------------------------------------------------------- Lipid
    "total_cholesterol": Copy(
        measures="all the cholesterol in your blood added together, the good "
                 "and the bad",
        high="more cholesterol is circulating than is ideal over the long run. "
             "On its own this number matters less than the split between LDL "
             "and HDL",
        low="lower than usual, which is rarely a concern on its own. An "
            "overactive thyroid or poor absorption of food can do it",
        lifestyle="Less fried and packaged food, more fibre from oats, pulses "
                  "and vegetables, and regular brisk walking all move this.",
        skew="Pregnancy, a recent illness and an underactive thyroid all move "
             "it.",
        ask_high="What is my overall heart risk, taking age, blood pressure and "
                 "family history together?",
    ),
    "ldl": Copy(
        measures="the cholesterol that deposits in artery walls, which is why "
                 "it is called the bad one",
        high="more is circulating than is ideal. This is the lipid number most "
             "strongly tied to long-term heart risk, and it is also the one "
             "that responds best to change",
        low="lower than the printed range, which is usually good news",
        lifestyle="Cutting back on fried food, vanaspati and palm oil helps "
                  "most. Regular exercise and soluble fibre help steadily.",
        skew="Many labs calculate this from the other lipids instead of "
             "measuring it, and high triglycerides make the calculation "
             "unreliable.",
        ask_high="What LDL should I be aiming for, given my own heart risk?",
    ),
    "hdl": Copy(
        measures="the cholesterol that carries other cholesterol away from "
                 "your arteries, which is why higher is better here",
        low="less of the protective kind is circulating than is ideal",
        high="this is the one lipid where a higher number is usually good news",
        lifestyle="Aerobic exercise is the single most reliable way to raise "
                  "it. Stopping smoking raises it too.",
        ask_low="How much does this add to my overall heart risk?",
    ),
    "triglycerides": Copy(
        measures="a fat your body stores for energy and releases between meals",
        high="more is circulating than is ideal. This number reacts quickly to "
             "sugar, refined carbohydrates and alcohol, and it is also strongly "
             "affected by whether you fasted properly before the test",
        low="lower than the printed range, which is rarely a concern",
        lifestyle="Sugar, white rice, maida and alcohol move this one fastest. "
                  "Cutting them often shows a difference within weeks.",
        skew=_FASTING + " It also swings a lot from day to day on its own.",
        ask_high="Should this be repeated after a proper fast?",
    ),
    "vldl": Copy(
        measures="a cholesterol fraction usually calculated from your "
                 "triglycerides rather than measured directly",
        high="it generally rises and falls with triglycerides",
        low="it generally rises and falls with triglycerides",
        skew=_FASTING,
        ask_high="Is this telling me anything my triglycerides have not?",
    ),
    "non_hdl": Copy(
        measures="all the cholesterol that can settle in artery walls, which is "
                 "the total with the protective HDL taken away",
        high="more of the harmful kinds are circulating than is ideal",
        low="lower than the printed range, which is usually good news",
        lifestyle="The same changes that lower LDL lower this: less fried and "
                  "packaged food, more fibre, regular exercise.",
        skew="Unlike triglycerides, it holds up well even without fasting.",
        ask_high="What is my overall heart risk, and what should this be for me?",
    ),
    "chol_hdl_ratio": Copy(
        measures="how your total cholesterol compares with the protective kind. "
                 "Lower is better",
        high="there is a lot of cholesterol for the amount of the protective "
             "kind",
        low="lower than the printed range, which is usually good news",
        lifestyle="Raising HDL through exercise and lowering LDL through diet "
                  "both improve it.",
        ask_high="What is my overall heart risk?",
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
        skew="It is highest in the early morning, changes in pregnancy and "
             "moves during any illness. " + _BIOTIN,
        ask_high="Should my free T4 and thyroid antibodies be checked, and "
                 "when should this be repeated?",
        ask_low="Should my free T4 and free T3 be checked?",
    ),
    "t3": Copy(
        measures="one of the two main thyroid hormones",
        high="more thyroid hormone than usual, which speeds the body up. "
             "Pregnancy and oestrogen also raise the total without the thyroid "
             "being overactive",
        low="less than usual. Any illness can lower it for a while without the "
            "thyroid being at fault",
        skew=_BIOTIN,
        ask_high="How does this fit with my TSH?",
        ask_low="How does this fit with my TSH?",
    ),
    "t4": Copy(
        measures="the main hormone the thyroid gland releases",
        high="more thyroid hormone than usual. Pregnancy and oestrogen also "
             "raise the total without the thyroid being overactive",
        low="less thyroid hormone than usual, which slows the body down",
        skew=_BIOTIN,
        ask_high="How does this fit with my TSH?",
        ask_low="How does this fit with my TSH?",
    ),
    "ft3": Copy(
        measures="the freely available share of one thyroid hormone",
        high="more active hormone than usual, which speeds the body up",
        low="less than usual. Any illness can lower it for a while",
        skew=_BIOTIN,
        ask_high="How does this fit with my TSH?",
        ask_low="How does this fit with my TSH?",
    ),
    "ft4": Copy(
        measures="the freely available share of the main thyroid hormone",
        high="more active hormone than usual, which speeds the body up",
        low="less active hormone than usual, which slows the body down",
        skew=_BIOTIN,
        ask_high="How does this fit with my TSH?",
        ask_low="How does this fit with my TSH?",
    ),

    # ---------------------------------------------------------- Glycaemic
    "hba1c": Copy(
        measures="your average blood sugar over roughly the last three months, "
                 "which is why a single day of careful eating does not move it",
        high="average sugar has been running higher than ideal over that whole "
             "period",
        low="average sugar has been lower than usual, or red cells are being "
            "replaced faster than normal",
        lifestyle="Walking after meals, smaller portions of rice and roti, and "
                  "steady weight loss all move this over a few months.",
        skew="It depends on how long red cells live. Iron deficiency, recent "
             "blood loss or transfusion, and inherited haemoglobin traits can "
             "all make it misleading.",
        ask_high="Does this need a second test to confirm it, and what should "
                 "my target be?",
        ask_low="Could something be affecting my red cells and making this "
                "number misleading?",
    ),
    "fasting_glucose": Copy(
        measures="your blood sugar after an overnight fast",
        high="sugar was higher than ideal on the morning of the test. A single "
             "reading is a snapshot, so this is usually repeated or read "
             "alongside glycated haemoglobin before anything is concluded",
        low="sugar was lower than expected, which can follow a long fast or "
            "some diabetes medicines",
        lifestyle="Regular meal timing and a walk after dinner both help.",
        skew=_FASTING + " Illness, poor sleep and steroid medicines raise it.",
        ask_high="Should this be repeated, or checked against HbA1c?",
        ask_low="Could a medicine or a long fast explain this?",
    ),
    "pp_glucose": Copy(
        measures="your blood sugar measured after a meal",
        high="sugar rose higher after eating than is ideal",
        low="sugar fell lower after eating than expected, which can happen a "
            "few hours after a sweet meal",
        lifestyle="Eating vegetables and dal before rice or roti, and walking "
                  "after the meal, both flatten the rise.",
        skew="What you ate and exactly when the sample was taken both change "
             "it.",
        ask_high="Should my HbA1c be checked as well?",
        ask_low="Should I be checked for low sugar after meals?",
    ),
    "random_glucose": Copy(
        measures="your blood sugar at the moment the sample was taken",
        high="sugar was higher than the printed range. It may only mean that "
             "you had eaten recently",
        low="sugar was lower than expected. A sample left standing before "
            "testing also reads low",
        skew="When you last ate matters more than anything else here.",
        ask_high="Should I have a fasting test or HbA1c?",
        ask_low="Could a delayed sample explain this?",
    ),
    "avg_glucose": Copy(
        measures="your HbA1c translated into an average daily sugar reading",
        high="it says the same thing as your HbA1c in another unit",
        low="it says the same thing as your HbA1c in another unit",
        ask_high="Is this telling me anything my HbA1c has not?",
    ),

    # ---------------------------------------------------------------- LFT
    "alt": Copy(
        measures="an enzyme that sits inside liver cells and leaks into blood "
                 "when they are irritated",
        high="the liver is under some strain. Fatty liver is by far the most "
             "common reason in India; alcohol, some medicines and viral "
             "hepatitis also raise it",
        low="lower than the printed range, which is not a concern",
        lifestyle="Alcohol, sugary drinks and weight around the middle are the "
                  "usual drivers. Even modest weight loss moves this one.",
        skew="Hard exercise in the days before the test raises it.",
        ask_high="Should I have a liver ultrasound or a hepatitis test?",
    ),
    "ast": Copy(
        measures="an enzyme found in the liver and also in muscle",
        high="it rises with liver strain, and also after heavy exercise or a "
             "muscle injury, which is why it is read next to ALT rather than "
             "on its own",
        low="lower than the printed range, which is not a concern",
        skew="A hard workout, a muscle injury or an injection into muscle "
             "raises it. " + _SAMPLE_BREAKDOWN,
        ask_high="Is this from my liver or from muscle?",
    ),
    "alp": Copy(
        measures="an enzyme from the liver's bile ducts and from bone",
        high="it can reflect bile flow, bone turnover, low vitamin D, or "
             "simply growth in younger people",
        low="uncommon, and occasionally linked to low zinc or an underactive "
            "thyroid",
        skew="Pregnancy and a healing fracture both raise it.",
        ask_high="Is this from my liver or my bones, and would GGT tell them "
                 "apart?",
        ask_low="Is this worth looking into?",
    ),
    "ggt": Copy(
        measures="an enzyme that is sensitive to alcohol and to bile flow",
        high="commonly raised by regular alcohol, fatty liver and some "
             "medicines, and useful for telling a liver source from a bone "
             "source when ALP is also raised",
        low="lower than the printed range, which is not a concern",
        lifestyle="Cutting down alcohol lowers this one within weeks.",
        ask_high="Could alcohol, fatty liver or a medicine explain this?",
    ),
    "total_bilirubin": Copy(
        measures="a yellow pigment made when old red blood cells are broken "
                 "down",
        high="more is circulating than usual. A mild rise is often Gilbert "
             "syndrome, a harmless inherited variation; larger rises point to "
             "the liver, the bile ducts or red cells breaking down faster",
        low="lower than the printed range, which is not a concern",
        skew="Skipping meals, fasting and illness raise it in some healthy "
             "people.",
        ask_high="Is the rise in the direct or the indirect part, and does "
                 "that suggest a cause?",
    ),
    "direct_bilirubin": Copy(
        measures="the part of bilirubin the liver has already processed",
        high="processed pigment is not draining away as it should, which points "
             "to the liver or the bile ducts",
        low="normal, because healthy people have almost none",
        ask_high="Should my bile ducts be looked at with an ultrasound?",
    ),
    "indirect_bilirubin": Copy(
        measures="the part of bilirubin the liver has not processed yet",
        high="often the harmless inherited variation called Gilbert syndrome, "
             "and sometimes red cells breaking down faster than usual",
        low="not a concern",
        skew="Skipping meals, fasting and illness raise it in some healthy "
             "people.",
        ask_high="Could this be Gilbert syndrome?",
    ),
    "albumin": Copy(
        measures="the main protein the liver makes, which holds fluid inside "
                 "blood vessels",
        low="the liver may be making less, or protein may be lost through the "
            "kidneys or gut, or intake may simply be low. Any illness lowers "
            "it for a while",
        high="nearly always dehydration",
        ask_low="Should my urine be checked for protein?",
        ask_high="Could this be dehydration?",
    ),
    "total_protein": Copy(
        measures="all the protein in your blood added together",
        high="dehydration, or more antibodies than usual from long-running "
             "inflammation or infection",
        low="less protein is being made, eaten or kept than usual",
        ask_high="Which part is high, albumin or globulin?",
        ask_low="Which part is low, albumin or globulin?",
    ),
    "globulin": Copy(
        measures="the protein fraction that includes your antibodies",
        high="the immune system has been busy, usually from long-running "
             "infection or inflammation",
        low="fewer antibodies are being made or more are being lost",
        ask_high="Is further testing needed to see which proteins are raised?",
        ask_low="Should my antibody levels be checked?",
    ),
    "ag_ratio": Copy(
        measures="how the liver's main protein compares with the antibody "
                 "fraction",
        high="rarely matters on its own",
        low="either albumin is low or globulin is high, so look at those two",
        ask_low="Which of the two is moving this ratio?",
    ),
    "ldh": Copy(
        measures="an enzyme found in almost every cell, released when cells are "
                 "damaged",
        high="cells somewhere are breaking down faster than usual. It cannot "
             "say where, so it is always read with other tests",
        low="not a concern",
        skew=_SAMPLE_BREAKDOWN + " Hard exercise raises it too.",
        ask_high="Could this be the sample, and is a repeat worthwhile?",
    ),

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
        skew="A large meat meal, creatine supplements or a hard workout the "
             "day before raises it.",
        ask_high="What is my eGFR, and should my urine be checked for protein?",
    ),
    "urea": Copy(
        measures="a waste product from protein breakdown that the kidneys clear",
        high="it rises with reduced kidney clearance, but also with "
             "dehydration and a high protein intake",
        low="often a low protein intake or plenty of fluids",
        skew="Dehydration and a high protein diet both raise it.",
        ask_high="Does this fit with my creatinine, or is it dehydration?",
    ),
    "bun": Copy(
        measures="the nitrogen part of urea, reported instead of urea by some "
                 "labs",
        high="it rises with reduced kidney clearance, but also with "
             "dehydration and a high protein intake",
        low="often a low protein intake or plenty of fluids",
        skew="Dehydration and a high protein diet both raise it.",
        ask_high="Does this fit with my creatinine, or is it dehydration?",
    ),
    "uric_acid": Copy(
        measures="a waste product from breaking down purines, which come from "
                 "certain foods and from your own cells",
        high="more is circulating than usual. It can crystallise in joints, "
             "which is what gout is, though many people with a high level never "
             "get symptoms",
        low="rarely a concern",
        lifestyle="Red meat, organ meat, shellfish, beer and sugary drinks "
                  "raise it. Water and weight loss lower it.",
        ask_high="Does this need anything if I have no joint pain?",
    ),
    "sodium": Copy(
        measures="the main salt in your blood, which governs fluid balance",
        low="usually reflects too much water relative to salt rather than too "
            "little salt. Some blood pressure medicines do this",
        high="usually reflects too little water rather than too much salt",
        ask_low="Could one of my medicines be lowering this?",
        ask_high="Am I dehydrated?",
    ),
    "potassium": Copy(
        measures="a salt that your heart and muscles depend on to work "
                 "properly",
        high="levels above the usual range matter because the heart is "
             "sensitive to this one. A squeezed or delayed blood sample can "
             "also raise it falsely, so it is often repeated",
        low="low levels can follow vomiting, diarrhoea or some blood pressure "
            "medicines",
        skew=_SAMPLE_BREAKDOWN,
        ask_high="Should this be repeated soon with a fresh sample?",
        ask_low="Could a medicine or a stomach illness explain this?",
    ),
    "chloride": Copy(
        measures="a salt that moves with sodium to balance fluids",
        high="usually follows sodium, or a loss of bicarbonate from the gut or "
             "kidneys",
        low="usually follows sodium, or repeated vomiting",
        ask_high="Does this fit with my sodium and bicarbonate?",
        ask_low="Does this fit with my sodium and bicarbonate?",
    ),
    "bicarbonate": Copy(
        measures="the buffer that keeps your blood from becoming too acidic",
        high="can follow repeated vomiting, some water tablets, or slow "
             "breathing from lung disease",
        low="can follow diarrhoea, reduced kidney function, or acid building up "
            "in the blood",
        skew="A tube left open before testing reads low.",
        ask_high="What would explain this in my case?",
        ask_low="Does this fit with my kidney function?",
    ),
    "calcium": Copy(
        measures="the mineral your bones, nerves and muscles depend on",
        high="can reflect the parathyroid glands, vitamin D, or dehydration",
        low="can reflect low vitamin D, low albumin, or the parathyroid glands",
        skew="Part of it travels attached to albumin, so a low albumin makes "
             "calcium look low.",
        ask_high="Should my parathyroid hormone be checked?",
        ask_low="Is this still low once my albumin is taken into account?",
    ),
    "magnesium": Copy(
        measures="a mineral that muscles, nerves and the heartbeat depend on",
        high="usually the kidneys clearing less, or antacids and laxatives that "
             "contain magnesium",
        low="can follow diarrhoea, alcohol, some acidity medicines and water "
            "tablets. Low potassium often comes with it",
        ask_high="Does this fit with my kidney function?",
        ask_low="Could a medicine explain this, and should potassium be checked "
                "too?",
    ),
    "phosphorus": Copy(
        measures="a mineral that works with calcium in bones and carries energy "
                 "inside cells",
        high="usually the kidneys clearing less",
        low="can reflect low vitamin D, poor intake, or the parathyroid glands",
        skew="It follows meals and the time of day. " + _SAMPLE_BREAKDOWN,
        ask_high="Does this fit with my kidney function?",
        ask_low="Should my vitamin D be checked?",
    ),
    "egfr": Copy(
        measures="an estimate of how much blood your kidneys filter, worked out "
                 "from creatinine, age and sex. Higher is better",
        low="the kidneys look to be filtering less than expected. One reading "
            "does not settle it: doctors look for a result that stays low for "
            "roughly three months, or protein in the urine",
        high="not a concern",
        skew="It inherits everything that moves creatinine: muscle, meat, "
             "creatine supplements and dehydration.",
        ask_low="Should this be repeated in three months, and should my urine "
                "be checked for protein?",
    ),

    # -------------------------------------------------- Vitamins and iron
    "vitamin_d": Copy(
        measures="your store of vitamin D, which lets your body use calcium",
        low="stores are lower than the lab's target. It is very common in "
            "India, even with all the sun, because skin is covered or indoors",
        high="more than the lab's target, nearly always from supplements. Too "
             "much can raise calcium",
        lifestyle="Short spells of sun on bare arms and legs, egg yolk, fish and "
                  "fortified milk all add to it.",
        skew="It falls in winter and during the monsoon.",
        ask_low="Do I need a supplement, and for how long?",
        ask_high="Should I change what I am taking, and is my calcium fine?",
    ),
    "vitamin_b12": Copy(
        measures="a vitamin your nerves and red blood cells need, found almost "
                 "only in animal foods and milk",
        low="stores are running down. It is common in vegetarians, in older "
            "people, and with long use of some diabetes and acidity medicines",
        high="usually from a recent supplement or injection",
        lifestyle="Milk, curd, paneer, eggs, fish and fortified foods supply it. "
                  "Plant foods on their own do not.",
        ask_low="Why is this low in my case, and do I need tablets or "
                "injections?",
        ask_high="Could this be a supplement I am taking?",
    ),
    "folate": Copy(
        measures="a B vitamin your body needs to make new cells, especially red "
                 "blood cells",
        low="intake has probably been low. Alcohol and some medicines also "
            "lower it",
        high="usually a supplement or fortified food",
        lifestyle="Green leafy vegetables, dal, chana and oranges are good "
                  "sources. Long boiling destroys it.",
        skew="It follows what you ate in the last few days.",
        ask_low="Should vitamin B12 be checked before I take folate?",
        ask_high="Could this be a supplement I am taking?",
    ),
    "ferritin": Copy(
        measures="your iron stores",
        low="iron stores are running down. This is usually the first iron test "
            "to change, often before haemoglobin falls",
        high="either more iron is stored than usual, or there is inflammation, "
             "fatty liver or infection, which raise it without extra iron",
        lifestyle="Dal, green leafy vegetables, jaggery and meat add iron, and "
                  "lemon or amla alongside helps you absorb it.",
        skew="Any infection or inflammation raises it, which can hide low iron.",
        ask_low="Why are my iron stores low, and could I be losing blood "
                "somewhere?",
        ask_high="Is this from iron or from inflammation, and would transferrin "
                 "saturation tell them apart?",
    ),
    "iron": Copy(
        measures="the iron travelling in your blood at the moment of the test",
        low="less iron is on the move than usual, from low stores or from "
            "inflammation holding it back",
        high="often a recent iron tablet",
        skew="It swings widely through the day and after iron tablets, so it is "
             "never read alone.",
        ask_low="What do my ferritin and transferrin saturation show?",
        ask_high="Did I take an iron tablet before this test, and does it need "
                 "repeating?",
    ),
    "tibc": Copy(
        measures="how much iron your blood could carry if every seat were taken",
        high="more empty seats than usual, which is what happens when iron is "
             "low",
        low="fewer seats than usual, often from inflammation, low protein or "
            "plenty of iron already",
        skew="Pregnancy and oestrogen raise it.",
        ask_high="Does this confirm low iron?",
        ask_low="Does this fit with my ferritin?",
    ),
    "transferrin_sat": Copy(
        measures="what share of the seats that carry iron are filled",
        low="few seats are filled, which is typical of low iron",
        high="many seats are filled, from recent iron tablets or from iron "
             "building up",
        skew="It swings through the day, and a recent iron tablet raises it.",
        ask_low="Does this confirm low iron?",
        ask_high="Should this be repeated fasting, without iron tablets?",
    ),

    # ------------------------------------------------------- Inflammation
    "esr": Copy(
        measures="how quickly red cells settle in a tube, which is a slow and "
                 "general sign of inflammation",
        high="something may be causing inflammation, but this test cannot say "
             "what. Age, pregnancy and anaemia raise it on their own",
        low="not a concern",
        skew="It stays raised for weeks after an illness has gone.",
        ask_high="Is there a reason to look further, and would CRP help?",
    ),
    "crp": Copy(
        measures="a protein the liver releases within hours of inflammation or "
                 "infection",
        high="there is inflammation somewhere. A small rise can come from a "
             "cold, a tooth problem, smoking or extra weight; a large one "
             "usually means infection",
        low="not a concern",
        skew="A minor cold or a hard workout is enough to raise it, and it "
             "swings widely from day to day.",
        ask_high="Is there an infection to look for, and when should this be "
                 "repeated?",
    ),
    "hs_crp": Copy(
        measures="the same inflammation protein as CRP, measured finely enough "
                 "to be used when estimating heart risk",
        high="low-level inflammation is present. It only says something about "
             "heart risk when you are otherwise well",
        low="not a concern",
        skew="A cold, an injury or a dental problem in the last few weeks makes "
             "it meaningless for heart risk.",
        ask_high="Should this be repeated when I am fully well?",
    ),

    # ----------------------------------------------------------- Clotting
    "pt": Copy(
        measures="how many seconds your blood takes to start clotting",
        high="blood is taking longer to clot. Blood thinners, low vitamin K and "
             "liver problems all do this",
        low="clotting a little faster than the lab's range, which is rarely "
            "important",
        skew="A tube that was not filled to its line reads long.",
        ask_high="Does this fit with the medicines I take?",
    ),
    "inr": Copy(
        measures="your clotting time, adjusted so that every lab gives the same "
                 "answer",
        high="blood is taking longer to clot. If you take a blood thinner your "
             "target is meant to be above the printed range, and only the "
             "doctor who prescribed it can say where",
        low="clotting a little faster than the lab's range. If you take a blood "
            "thinner, this may mean the effect is too weak",
        skew="Antibiotics, alcohol and sudden changes in green vegetables move "
             "it for people on blood thinners.",
        ask_high="What is my target, and do I need to do anything today?",
        ask_low="What is my target, and is my treatment working as planned?",
    ),
    "aptt": Copy(
        measures="how long a second clotting pathway takes to work",
        high="this pathway is slower than usual. Heparin, liver problems and "
             "inherited clotting conditions can do it",
        low="clotting a little faster than the lab's range, which often follows "
            "an illness",
        skew="A tube that was not filled to its line reads long.",
        ask_high="Should this be repeated, and have I ever bled more than "
                 "expected?",
    ),
}


def for_code(code: str) -> Copy | None:
    return COPY.get(code)
