import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import decimal

import pytest


@pytest.fixture(autouse=True)
def _wide_decimal_context():
    """Test-side arithmetic must be at least as precise as the engine (prec=40)."""
    with decimal.localcontext() as c:
        c.prec = 60
        yield
