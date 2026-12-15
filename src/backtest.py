"""Walk-forward comparison. Nothing here sees a price before it was public."""
import sys, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from battery import Battery, portfolios, choose, simulate
from data import PRODUCTS, RAW, features, frequency, table

def fit_predict(t, X, first_day, rows):
    """Train on days that ended before the eve of first_day, then forecast the given rows."""
    out = pd.DataFrame(index=t.index[rows], columns=PRODUCTS, dtype=float)
    for p in PRODUCTS:
        scale = X[f"{p}_avg7"] + 1                      # learn the change from last week's level
        y = t[p] / scale
        tr = ((t["day"] < first_day - pd.Timedelta(days=1)) & y.notna() & scale.notna()).to_numpy()
        age = (first_day - t["day"][tr]).dt.days.to_numpy()
        model = HistGradientBoostingRegressor(loss="poisson", learning_rate=.05, max_iter=200,
                                              min_samples_leaf=100, l2_regularization=1, random_state=0)
        model.fit(X[tr], y[tr], sample_weight=np.minimum(scale[tr], 50) * .5 ** (age / 365))
        out[p] = model.predict(X[rows]) * scale[rows].to_numpy()
    return out

def forecast_ml(t, X, start):
    """Refitted on the 1st of each month on all earlier days."""
    parts = []
    for m in pd.date_range(start, t["day"].max(), freq="MS"):
        rows = ((t["day"] >= m) & (t["day"] < m + pd.offsets.MonthBegin(1))).to_numpy()
        parts.append(fit_predict(t, X, m, rows))
    return pd.concat(parts).reindex(t.index)

def running_cost(t, b, fr):
    """Wear and losses of 1 MW of FCR-N per hour, from the 30 days ending two days earlier."""
    h, dt, f = fr
    up = np.bincount(h, np.clip((50 - f) / .1, 0, 1) * dt, len(t))
    s = pd.Series(up, t.index) * b.wear + pd.Series(up, t.index) * (1 / b.efficiency - 1) * t["imbalance"].clip(lower=0)
    daily = s.groupby(t["day"]).mean().rolling(30, min_periods=10).mean().shift(2)
    return t["day"].map(daily).bfill().to_numpy()

def run(b=Battery(), start="2022-07-01", end="2026-12-14"):
    t = table(); X = features(t); fr = frequency(t); grid = portfolios(b)
    cost = running_cost(t, b, fr)
    actual = t[PRODUCTS]
    fc = {"yesterday": X[[f"{p}_lag1" for p in PRODUCTS]], "week average": X[[f"{p}_avg7h" for p in PRODUCTS]],
          "machine learning": forecast_ml(t, X, start), "perfect hindsight": actual}
    keep = t["day"].between(start, end).to_numpy()
    a = np.flatnonzero(keep); lo, hi = a[0], a[-1] + 1
    h, dt, f = fr; s = (h >= lo) & (h < hi)
    imb = t["imbalance"].ffill().to_numpy()[lo:hi]
    plans = {"always FCR-N": np.tile(grid[grid[:, 0].argmax()] * [1, 0, 0], (hi - lo, 1))}
    for k, v in fc.items():
        v = v.to_numpy()[lo:hi]
        if np.isnan(v).any():
            raise RuntimeError(f"{k}: {np.isnan(v).any(axis=1).sum()} hours without a forecast")
        plans[k] = choose(v, cost[lo:hi], grid)
    res, act = {}, actual.to_numpy()[lo:hi]
    for k, plan in plans.items():
        o = simulate(b, plan, act, imb, h[s] - lo, dt[s], f[s])
        r = pd.DataFrame(o, t.index[lo:hi], columns=["capacity", "sanction", "energy", "wear", "mwh", "charge"])
        r["net"] = r[["capacity", "sanction", "energy", "wear"]].sum(axis=1)
        r[["n", "u", "d"]] = plan; r["day"] = t["day"].to_numpy()[lo:hi]
        res[k] = r
    errors = {k: (v.to_numpy()[lo:hi] - act) for k, v in fc.items()}
    return t, res, errors, fc

if __name__ == "__main__":
    t, res, err, fc = run()
    yr = lambda r: r.day.dt.year
    print("Net EUR per MW of battery per year-equivalent")
    print(pd.DataFrame({k: r.groupby(yr(r)).net.mean() * 8760 / 5 for k, r in res.items()}).round(0).to_string())
    print("\nShare of hindsight net")
    hs = res["perfect hindsight"]
    print(pd.DataFrame({k: r.groupby(yr(r)).net.sum() / hs.groupby(yr(hs)).net.sum() for k, r in res.items()}).round(3).to_string())
    for k, r in res.items():
        print(f"\n{k}: ", r[["capacity", "sanction", "energy", "wear"]].groupby(yr(r)).sum().round(0).to_dict("index"))
        print("   mix", r[["n", "u", "d"]].groupby(yr(r)).mean().round(2).to_dict("index"), "cycles/day", round(r.mwh.sum() / 10 / (len(r) / 24), 2))
    print("\nMean absolute price error by year")
    d = res["always FCR-N"].day.dt.year.to_numpy()
    for k, e in err.items():
        print(k, {int(y): np.abs(e[d == y]).mean(axis=0).round(2).tolist() for y in np.unique(d)})
    pd.concat({k: r for k, r in res.items()}, names=["strategy"]).to_pickle(RAW.parent / "backtest.pkl")
