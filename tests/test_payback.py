import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import pytest
from payback import Case, irr, needed, npv, payback

def test_simple_case_by_hand():
    c = Case(capex=1000., opex=0., fee=0., fade=0., years=2, rate=.10)
    assert npv(c, 1100.) == pytest.approx(1000 + 1100 / 1.21 - 1000)
    assert payback(c, 500.) == pytest.approx(2.) and payback(c, 400.) is None

def test_needed_earnings_give_exactly_the_required_return():
    c = Case(); assert npv(c, needed(c)) == pytest.approx(0, abs=1e-3) and irr(c, needed(c)) == pytest.approx(c.rate, abs=1e-6)
