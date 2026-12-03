"""Run the pipeline over a report and print what it found.

    python tools/demo.py tests/fixtures/lab_b_lipid.pdf

No model is involved anywhere in this path. Every tier below was decided by
arithmetic against the range printed on the report, or a published guideline
band, whichever is more cautious.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labexplain.classify import classify, summarise          # noqa: E402
from labexplain.extract import (extract_raw_results,          # noqa: E402
                                has_text_layer, to_observation)
from labexplain.models import Tier                            # noqa: E402
from labexplain.parameters import CLINICAL_REVIEW_PENDING     # noqa: E402

MARK = {Tier.IN_RANGE: "[ ok ]", Tier.BORDERLINE: "[ ~~ ]",
        Tier.OUT_OF_RANGE: "[ !! ]", Tier.CRITICAL: "[ XX ]",
        Tier.UNKNOWN: "[ ?? ]"}


def main(path: str) -> int:
    if not has_text_layer(path):
        print(f"{path}: no text layer. This is a scanned report and v1 cannot "
              f"read it yet.")
        return 1

    rows = extract_raw_results(path)
    findings, skipped = [], []
    for raw in rows:
        obs, why = to_observation(raw)
        if obs is None:
            skipped.append((raw, why))
        else:
            findings.append(classify(obs))

    print(f"\n{path}")
    print(f"{len(rows)} rows read, {len(findings)} explained, "
          f"{len(skipped)} not explained\n")

    panel = None
    for f in findings:
        if f.observation.panel != panel:
            panel = f.observation.panel
            print(f"  {panel}")
        print(f"    {MARK[f.tier]} {f.display:<26} "
              f"{f.value:>8g} {f.unit:<9} {f.reason}")

    for raw, why in skipped:
        print(f"    [ -- ] {raw.label:<26} {raw.value_text:>8} "
              f"{raw.unit_text:<9} not explained: {why}")

    counts = summarise(findings)
    print(f"\n  {counts['in_range']} in range, {counts['borderline']} borderline, "
          f"{counts['out_of_range']} out of range, {counts['critical']} critical")

    if any(f.is_critical for f in findings):
        print("\n  *** A value here is in the critical range. This needs same-day "
              "medical attention. ***")
    if CLINICAL_REVIEW_PENDING:
        print("\n  Pre-release: critical limits are not yet clinician-reviewed.")
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/lab_b_lipid.pdf"
    raise SystemExit(main(target))
