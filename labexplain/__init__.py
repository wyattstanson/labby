"""labexplain: turn a lab report PDF into plain-language explanations.

The model never decides whether a value is abnormal. Extraction and
classification are deterministic; the explanation layer only ever sees
already-decided facts.
"""
from .models import (COLOUR, Finding, Observation, RangeSource, RawResult,
                     RefRange, Tier)

__all__ = [
    "COLOUR", "Finding", "Observation", "RangeSource", "RawResult",
    "RefRange", "Tier",
]
__version__ = "0.1.0"
