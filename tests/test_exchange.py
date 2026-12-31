import datetime as dt, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np, pandas as pd, pytest
import dayahead, exchange_daily as ex, power_forecast
from battery import Battery
from data import PRODUCTS
from exchange_due import HOURS, due, wait
from stack import NAMES, Rules, bids, evening, mixes, run
B, ETA = Battery(), .88 ** .5

def go(x, mix=(0, 0, 0), afrr=(0, 0), soc=5., da=100., imb=60., plan=None, **flow):
    n = len(x); x = np.array(x, float); z = lambda v: np.full(n, float(v))
    plan = soc + np.cumsum(np.where(x > 0, -x / ETA, -x * ETA)) / 4 if plan is None else plan
    o = run(5., 10., ETA, 20., soc, x, plan, np.tile(np.array(mix, float), (n, 1)), np.tile(np.array(afrr, float), (n, 1)), np.tile([10., 5, 5, 8, 8], (n, 1)), z(da), z(imb), *(z(flow.get(k, 0)) for k in ("nu", "nd", "uu", "dd")))
    return pd.DataFrame(o, columns=NAMES)

def test_a_sale_is_paid_at_the_exchange_price_and_empties_the_battery():
    o = go([4, 4]); assert o["day-ahead"].tolist() == [100, 100] and o.balancing.abs().max() < 1e-9 and o.wear.sum() == pytest.approx(-40)
    assert o.charge.iloc[-1] == pytest.approx(5 - 2 / ETA)

def test_buying_costs_the_exchange_price_and_loses_energy_on_the_way_in():
    o = go([-4]); assert o["day-ahead"][0] == -100 and o.charge[0] == pytest.approx(5 + ETA) and o.wear[0] == 0

def test_what_an_empty_battery_cannot_deliver_is_bought_back():
    o = go([4], soc=0.); assert o["day-ahead"][0] == 100 and o.balancing[0] == pytest.approx(-60 - 5) and o.mwh[0] == 0

def test_the_charge_is_steered_back_to_the_plan_and_only_then():
    o = go([5, 5, 0, 0], plan=None); assert o.balancing.abs().max() < 1e-9                  # big trades that follow the plan are not a gap
    o = go([0], soc=3., plan=np.full(1, 5.)); assert o.balancing[0] == 0                    # the plan starts where the battery is
    o = run(5., 10., ETA, 20., 3., np.zeros(1), np.full(1, 5.), np.zeros((1, 3)), np.zeros((1, 2)), np.zeros((1, 5)), *(np.full(1, v) for v in (100., 60., 0., 0., 0., 0.)), begin=5.); assert o[0, 4] < 0 and o[0, 7] > 3

def test_reserve_calls_are_settled_at_the_imbalance_price():
    o = go([0], mix=(2, 0, 0), nu=.1); assert o.balancing[0] == pytest.approx(60 * 2 * .1)
    assert o.fcr[0] == pytest.approx(5)

def test_missing_reserves_cost_the_fee_and_three_times_more():
    o = go([0], mix=(0, 2, 0), soc=0., plan=np.zeros(1), uu=.02); assert o.missed[0] == 1 and o.sanction[0] == pytest.approx(-4 * 2.5)

def test_afrr_needs_a_full_hour_of_energy_for_every_megawatt():
    o = go([0], afrr=(4, 0), soc=5.); assert o.afrr[0] == pytest.approx(8) and o.sanction[0] == 0
    o = go([0], afrr=(4, 0), soc=3.5); assert o.sanction[0] == pytest.approx(-4 * 2)          # 3.28 MW are covered, so 3 count and 1 is missing
    o = go([0], afrr=(0, 4), mix=(0, 0, 3), soc=5.5); assert o.sanction[0] == pytest.approx(-4 * 2)

def fits(b, x, plan, mix, sold, soc, tol=.12):
    m = np.repeat(mix, 4, 0); a = np.repeat(sold, 4, 0); n, u, d = m.T; e = np.r_[soc, plan]
    assert (x + 1.34 * n + u + .2 * d + a[:, 0] <= b.power + tol).all() and (-x + 1.34 * n + d + .2 * u + a[:, 1] <= b.power + tol).all()
    for c in (e[1:], e[:-1]):
        assert (c >= n + u / 3 + a[:, 0] / ETA - tol).all() and (b.energy - c >= n + d / 3 + a[:, 1] * ETA - tol).all()

@pytest.mark.parametrize("b, soc", [(B, 5.), (B, 1.5), (Battery(power=20., energy=80.), 40.)])
def test_every_plan_can_be_kept(b, soc):
    r = np.random.default_rng(1)
    for _ in range(4):
        H = 36; power = 60 + 60 * r.normal(size=4 * H); fcr, af, cost = r.uniform(0, 20, (H, 3)), r.uniform(0, 20, (H, 2)), np.full(H, 2.)
        sold = bids(b, soc, power, fcr, cost, af)[1]; assert (sold == np.round(sold)).all()
        x, again, plan = bids(b, soc, power, fcr, cost, sold=sold); assert (again == sold).all()
        fits(b, x, plan, evening(b, soc, x, plan, sold, fcr, cost, mixes(b)), sold, soc)

def test_a_share_of_the_market_is_never_exceeded():
    H = 36; cap = np.tile([1., 2, 2, 1, 0], (H, 1)); hot = np.full((H, 3), 50.); r = Rules(); flat = np.full(4 * H, 50.)
    sold = bids(B, 5., flat, hot, np.zeros(H), np.full((H, 2), 50.), cap=cap)[1]; assert (sold <= cap[:, 3:]).all() and sold[:, 0].max() == 1
    m = evening(B, 5., np.zeros(4 * H), np.full(4 * H, 5.), sold, hot, np.zeros(H), mixes(B), r, cap); assert (m <= cap[:, :3] + 1e-6).all() and m.sum() > 0

def test_it_buys_in_the_cheap_hours_and_sells_in_the_dear_ones():
    power = np.r_[np.full(48, 10.), np.full(48, 200.), np.full(48, 100.)]; x, _, plan = bids(B, 5., power, np.zeros((36, 3)), np.zeros(36), markets=("da",))
    assert x[:48].sum() < 0 < x[48:96].sum() and plan.min() >= 0 and plan.max() <= 10

DAY = pd.Timestamp("2026-06-10")

def test_no_decision_uses_the_future(monkeypatch):
    """Scramble everything that was not public at each deadline. The decisions must not move."""
    t = ex.world(DAY + ex.D1); a = ex.decide(t, DAY); k = t.day >= DAY; u = t.copy(); u.loc[k, PRODUCTS + ex.AF] = 999.
    u.loc[k | (t.day == DAY - ex.D1) & (t.hod >= 7), "imbalance"] = 999.; real = dayahead.quarters
    monkeypatch.setattr(dayahead, "quarters", lambda: real().where(lambda s: s.index < t.index[k][0], 999.)); b = ex.decide(u, DAY)
    for x, y in zip(a[1:], b[1:]): assert np.allclose(x, y)
    u.loc[k, ["wind_fc", "demand_fc", "solar_fc"]] *= .3; c = ex.decide(u, DAY)
    assert np.allclose(a[1], c[1]) and np.allclose(a[3], c[3]) and not np.allclose(a[2], c[2])     # wind comes at 12:00: too late for aFRR, in time for the exchange

def test_tomorrow_gets_the_usual_shape_inside_the_hour(monkeypatch):
    s = pd.Series(np.tile([0., 10, 20, 30], 24 * 10), pd.date_range("2026-06-01", periods=960, freq="15min", tz="UTC")); monkeypatch.setattr(power_forecast, "quarters", lambda: s)
    q = power_forecast.to_quarters(pd.Series(100., pd.date_range("2026-06-11", periods=24, freq="h", tz="UTC"))); assert q.to_numpy()[:4].tolist() == [85, 95, 105, 115]

at = lambda h, m=0: dt.datetime(2027, 1, 5, h, m)
def put(rec, *names):
    (rec / "exchange").mkdir(exist_ok=True)
    for n in names: (rec / n).write_text("{}")

def test_each_decision_only_in_its_own_hours(tmp_path):
    assert due(at(5), tmp_path) == {"capacity": True, "power": False, "fcr": False, "score": False} and due(at(12, 10), tmp_path)["power"]
    assert not due(at(11, 59), tmp_path)["power"] and not due(at(12, 55), tmp_path)["power"] and not due(at(8, 25), tmp_path)["capacity"]
    put(tmp_path, "exchange/2027-01-06.power.json"); assert not due(at(13), tmp_path)["fcr"]        # the FCR forecast is still missing
    put(tmp_path, "2027-01-06.json"); assert due(at(13), tmp_path)["fcr"] and not due(at(18, 25), tmp_path)["fcr"] and not due(at(12, 10), tmp_path)["power"]
    put(tmp_path, "exchange/2027-01-06.json", "exchange/2027-01-04.json"); d = due(at(13), tmp_path); assert not d["fcr"] and d["score"]

def test_a_job_that_starts_early_waits_for_noon(tmp_path):
    assert wait(at(8, 30), tmp_path) == 215 * 60 and wait(at(7), tmp_path) == 0 and wait(at(12, 5), tmp_path) == 0 and wait(at(22), tmp_path) == 242 * 60 and wait(at(14), tmp_path) == 0
    put(tmp_path, "exchange/2027-01-06.capacity.json", "exchange/2027-01-06.power.json"); assert wait(at(8, 30), tmp_path) == 0

def test_every_window_closes_before_its_market():
    for k, (h, m) in ex.CLOSES.items(): assert HOURS[k][1] < dt.time(h, m)
