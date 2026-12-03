"""Shared test setup.

The synthetic fixtures are generated rather than committed, so they must be
built before any module that reads them. This lives here, not in a single test
module: an autouse fixture only applies to the module that defines it, which
made the suite depend on pytest collecting test_extract.py before test_app.py.
A fresh clone failed for exactly that reason.
"""
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
NAMES = ("lab_a_cbc", "lab_b_lipid", "lab_c_rft_lft")


@pytest.fixture(scope="session", autouse=True)
def fixtures_exist():
    """Build the synthetic lab-report PDFs if they are not already there."""
    if not all((FIXTURES / f"{name}.pdf").exists() for name in NAMES):
        subprocess.run([sys.executable, "tools/make_fixtures.py"],
                       cwd=Path(__file__).parent.parent, check=True)
