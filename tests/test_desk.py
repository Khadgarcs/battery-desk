import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np, pandas as pd, pytest
from battery import Battery, activation, choose, portfolios, simulate
from data import EVENING, PRODUCTS, features, more_features, table
B = Battery(); G = portfolios(B)

def sim(plan, f, hours=1, b=B, price=10., imb=50.):
    n = hours * 20
    return simulate(b, np.tile(np.array(plan, float), (hours, 1)), np.full((hours, 3), price), np.full(hours, imb),
                    np.repeat(np.arange(hours), 20), np.full(n, .05), np.full(n, float(f)))

def test_activation_follows_the_rules():
    assert activation(50, 3, 2, 2) == 0
    assert activation(49.9, 3, 0, 0) == pytest.approx(3)
    assert activation(49.5, 0, 2, 0) == pytest.approx(2)
    assert activation(50.5, 0, 0, 2) == pytest.approx(-2)
    assert activation(49.95, 0, 2, 2) == 0

def test_portfolios_respect_power():
    assert G[:, 0].max() == pytest.approx(3.7)
    assert (1.34 * G[:, 0] + G[:, 1] + .2 * G[:, 2] <= 5 + 1e-6).all()
    assert not ((G[:, 1] > 0) & (G[:, 1] < 1 - 1e-9)).any()

def test_choose_is_the_true_best():
    r = np.random.default_rng(0).random((50, 3)) * 100
    assert np.allclose((choose(r, 0., G) * r).sum(1), (r @ G.T).max(1))

def test_energy_balance_and_money():
    o = sim([1, 0, 0], 49.95)[0]                        # 0.5 MW for one hour, too little to trigger recharging
    assert o[4] == pytest.approx(.5); assert o[2] == pytest.approx(25); assert o[3] == pytest.approx(-10)
    assert o[5] == pytest.approx(5 - .5 / .88 ** .5, abs=1e-6)

def test_running_empty_is_punished():
    o = sim([0, 5, 0], 49.0, hours=4)
    assert o[-1, 1] == pytest.approx(-4 * 50) and o[:, 5].min() >= -1e-9

def test_quiet_grid_costs_nothing():
    o = sim([3.7, 0, 0], 50.0)[0]
    assert o[0] == pytest.approx(37) and o[1:5] == pytest.approx([0, 0, 0, 0])

@pytest.mark.parametrize("make", [features, more_features])
@pytest.mark.parametrize("day", ["2026-06-10", "2025-10-26", "2026-03-29"])
def test_no_future_data_in_features(make, day):
    """Scramble everything not yet public for one day: its features must not move."""
    t = table(); day = pd.Timestamp(day); a = make(t)[t.day == day]
    u = t.copy()
    u.loc[u.day >= day, PRODUCTS + EVENING] = 9999
    u.loc[(u.day >= day) | ((u.day == day - pd.Timedelta(days=1)) & (u.hod >= 12)), ["imbalance", "inertia"]] = 9999
    last = (u.day == day) & (u.hod == 23) | (u.day > day)
    u.loc[last, ["wind_fc", "demand_fc", "solar_fc"]] = 9999
    pd.testing.assert_frame_equal(a, make(u)[u.day == day])
