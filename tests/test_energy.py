import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np, pandas as pd, pytest
from data import PRODUCTS, table
from desk2 import fixed, lean, plan, plan2, result, rows, setup
from energy import E, ETA, K, UP, offer, simulate
from planner import G, MIX, OPT

def world(n=8, **kw):
    """n quarters with nothing happening, unless told otherwise. One price step grid, flat tables."""
    F = [np.zeros((n, K)) for _ in range(4)] + [np.full(n, 99.), np.full(n, 99.)] + [np.zeros(n) for _ in range(5)]
    names = ["fu", "pu", "fd", "pd", "cu", "cd", "imb", "nu", "nd", "uu", "dd"]
    for k, v in kw.items(): F[names.index(k)] = v
    return tuple(F)

def go(plan, F, ku=0, kd=0, price=(0, 0, 0, 0, 0), lag=0):
    n = len(F[0]); t = np.full((n, 41), 0)
    return simulate(np.tile(np.array(plan, float), (n, 1)), t + ku, t + kd, G, np.tile(np.array(price, float), (n, 1)), F, 5., lag)

def test_selling_energy_adds_up():
    F = world(1, fu=np.ones((1, K)), pu=np.full((1, K), 100.))
    o = go((2, 0, 0, 0, 0, 0), F)[0]
    assert o[7] == 2 and o[5] == pytest.approx(.5) and o[3] == pytest.approx(50) and o[4] == pytest.approx(-10)
    assert o[6] == pytest.approx(5 - .5 / ETA)

def test_negative_price_pays_for_charging():
    F = world(1, fd=np.ones((1, K)), pd=np.full((1, K), -40.))
    o = go((2, 0, 0, 0, 0, 0), F)[0]
    assert o[3] == pytest.approx(20) and o[6] == pytest.approx(5 + .5 * ETA)

def test_never_more_than_our_share_of_the_volume():
    F = world(1, fu=np.ones((1, K)), pu=np.full((1, K), 100.), cu=np.array([.8]))
    assert go((4, 0, 0, 0, 0, 0), F)[0, 5] == pytest.approx(.2)

def test_bids_are_locked_for_two_quarters():
    F = world(6, fu=np.ones((6, K)), pu=np.full((6, K), 100.))
    o = go((4, 0, 0, 0, 0, 0), F, lag=2)
    assert (o[:, 6] >= -1e-9).all() and o[:3, 7].tolist() == [4, 3, 2]   # 4.69, 3.69 and 2.94 MW would still be safe

def test_offer_survives_the_worst_case():
    r = np.random.default_rng(0)
    for _ in range(2000):
        s = r.uniform(0, E); u0, u1, d0, d1 = r.integers(0, 5, 4); a, b = offer(s, u0, u1, d0, d1, 4., 0., 0.)
        assert a == 0 or s - (u0 + u1) / 4 / ETA - a / ETA >= -1e-6
        assert b == 0 or s + (d0 + d1) / 4 * ETA + b * ETA <= E + 1e-6

def test_unoffered_capacity_costs_four_times_the_fee():
    o = go((4, 0, 0, 0, 4, 4), world(1), price=(0, 0, 0, 10, 10))[0]     # 5 MWh cannot back 4 MW down both ways
    assert o[1] == pytest.approx(20) and o[2] == pytest.approx(-10 * (4 - o[7] + 4 - o[8]))

def test_fcr_beside_afrr_fits_the_battery():
    for (m, cu, cd), g in zip(OPT, MIX):
        if m: assert (1.34 * g[:, 0] + g[:, 1] + .2 * g[:, 2] + m + 1 <= 5 + 1e-6).all()

def test_plan_uses_no_future_data():
    """Scramble everything that was not public when the plan for one day was made: the plan must not move."""
    t = table(); t = t[t.day <= "2025-06-12"]; day = pd.Timestamp("2025-06-10"); d = setup(t); a = plan(d, day, day)
    u = t.copy(); u.loc[u.day >= day, PRODUCTS] = 999
    u.loc[(u.day >= day) | ((u.day == day - pd.Timedelta(days=1)) & (u.hod >= 12)), "imbalance"] = 999
    e = setup(u); k = e["day"] >= np.datetime64("2025-06-09")
    e["F"] = tuple(x.copy() for x in e["F"])
    for x in e["F"]: x[k] = 7
    b = plan(e, day, day); r = rows(d, day, day)
    for x, y in zip(a, b): np.testing.assert_allclose(x[r], y[r])

def test_no_recharging_at_extreme_prices():
    """The battery is too full and the surplus is sold, unless the last public price was extreme."""
    for price, sold in ((50., True), (-9000., False)):
        t = np.full((8, 41), K - 1)
        o = simulate(np.zeros((8, 6)), t, t, G, np.zeros((8, 5)), world(8, imb=np.full(8, price)), 8., 2, np.full(5, price))
        assert (o[0, 5] > 0) == sold

def test_planner2_uses_no_future_data():
    """Scrambling the eve and the day of delivery must not move the capacity, the FCR mix or the price tables."""
    t = table(); t = t[t.day <= "2025-06-12"]; day = pd.Timestamp("2025-06-10"); d = setup(t); a, b = {}, {}
    plan2(d, day, day, keep=a, hair=8.)
    u = t.copy(); u.loc[u.day >= day, PRODUCTS] = 999
    u.loc[(u.day >= day) | ((u.day == day - pd.Timedelta(days=1)) & (u.hod >= 12)), "imbalance"] = 999
    e = setup(u); k = e["day"] >= np.datetime64("2025-06-09")
    e["F"] = tuple(x.copy() for x in e["F"])
    for x in e["F"]: x[k] = 7
    plan2(e, day, day, keep=b, hair=8.)
    for x in a: np.testing.assert_allclose(a[x], b[x])

def test_live_desk_equals_backtest():
    """Two separate decisions, saved as text and read back, give the same plan as the backtest."""
    import json
    from afrr_daily import RECIPE, plan_capacity, plan_rest, tables
    t = table(); t = t[t.day <= "2025-06-12"]; day = pd.Timestamp("2025-06-10"); d = setup(t); k = (d["t"].day == day).to_numpy()
    doc = json.loads(json.dumps(plan_rest(d, day, plan_capacity(d, day), d["fc"][k] + 1)))
    ev = d["fc"].copy(); ev[k] += 1; P = plan2(d, day, day, evening=ev, **RECIPE); r = rows(d, day, day)
    for x, y in zip(P, tables(doc, lean(d)[r][::4])): np.testing.assert_allclose(x[r], y, atol=1e-9)

def test_fast_simulator_agrees():
    torch = pytest.importorskip("torch"); from rl import Market
    t = table(); t = t[t.day <= "2025-06-12"]; d = setup(t); P = plan(d, "2025-06-05", "2025-06-11"); r = rows(d, "2025-06-05", "2025-06-10")
    x = result(d, "2025-06-05", "2025-06-10", *P); mk = Market(d, *P); j = torch.arange(r.start + 3, r.stop - 2); k = j.numpy() - r.start
    f = lambda c, i: torch.tensor(x[c].to_numpy()[i], dtype=torch.float32)
    near = [np.rint(x.charge.to_numpy()[k - b] / E * 40).astype(int) for b in (3, 2)]     # the charge each locked bid was priced at
    B = [(torch.tensor(P[1][j.numpy() + b, near[b]]), torch.tensor(P[2][j.numpy() + b, near[b]])) for b in (0, 1)]
    st, net = mk.step(dict(j=j, soc=f("charge", k - 1), A=[(f("up", k), f("dn", k)), (f("up", k + 1), f("dn", k + 1))], B=B), *B[0])
    np.testing.assert_allclose(st["soc"], x.charge.to_numpy()[k], atol=1e-4); np.testing.assert_allclose(net, x.net.to_numpy()[k], atol=.02)
    same = (st["A"][1][0].numpy() == x.up.to_numpy()[k + 2]) & (st["A"][1][1].numpy() == x.dn.to_numpy()[k + 2])
    assert same.mean() > .99          # rounding can tip a bid that sits exactly on a whole megawatt
