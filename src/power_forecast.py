"""Tomorrow's day-ahead price, forecast before the auction closes at 13:00 Finnish time.

Trees learn how far each hour lands from last week's level. Fingrid's wind, solar and demand forecasts for the delivery day
come out at 12:00, so they are known. Refitted every 28 days on earlier days only. Usage: python src/power_forecast.py"""
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from data import RAW, features, lag, table
from dayahead import quarters
WEATHER = ("wind", "solar", "demand", "residual")

def inputs(t):
    q = quarters(); p = q.groupby(q.index.floor("h")).mean().reindex(t.index); t = t.assign(power=p); W = features(t); X = pd.DataFrame(index=t.index)
    for k in (1, 2, 7): X[f"lag{k}"] = lag(t, "power", k)
    X["avg7h"] = pd.concat([lag(t, "power", k) for k in range(1, 8)], axis=1).mean(axis=1)
    g = t.groupby("day").power; day = lambda s: t["day"].map(s)
    X["level"] = day(g.mean().shift(1).rolling(7).mean()); X["yesterday"] = day(g.mean().shift(1)); X["high1"] = day(g.max().shift(1)); X["low1"] = day(g.min().shift(1))
    for c in ("wind_fc", "solar_fc", "demand_fc", "residual", "wind_fc_daymean", "residual_daymean"): X[c] = W[c]
    for c in ("wind_fc", "residual"): X[c + "_change"] = X[c] - lag(X.assign(day=t["day"]), c, 1)
    X["residual_rank"] = X.residual.groupby(t["day"]).rank(pct=True)
    X["hod"], X["dow"], X["month"] = t["hod"], t["dow"], t["month"]
    return t, X

def forecast(t, X, first, last, every=28, weather=True):
    X = X if weather else X[[c for c in X if not c.startswith(WEATHER)]]; out = pd.Series(np.nan, t.index); y = t.power - X.level
    for m in pd.date_range(first, last, freq=f"{every}D"):
        tr = ((t.day < m - pd.Timedelta(days=1)) & y.notna()).to_numpy(); te = ((t.day >= m) & (t.day < m + pd.Timedelta(days=every)) & (t.day <= last)).to_numpy()
        w = .5 ** ((m - t.day[tr]).dt.days / 365)
        fits = [HistGradientBoostingRegressor(loss=l, learning_rate=.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=60, l2_regularization=1, random_state=0).fit(X[tr], y[tr], sample_weight=w) for l in ("squared_error", "absolute_error")]
        out[te] = sum(f.predict(X[te]) for f in fits) / 2 + X.level[te]
    return out

def to_quarters(hourly):
    """Adds the usual shape inside the hour, the mean of the last seven days (flat before October 2025)."""
    s = quarters(); i = hourly.index.repeat(4) + pd.to_timedelta(np.tile([0, 15, 30, 45], len(hourly)), "min")
    s = s.reindex(s.index.union(i))                      # room for a day whose prices are not out yet
    dev = s - s.groupby(s.index.floor("h")).transform("mean"); dev = pd.concat([dev.shift(96 * k) for k in range(1, 8)], axis=1).mean(axis=1)
    return pd.Series(hourly.to_numpy().repeat(4), i) + dev.reindex(i).fillna(0)

if __name__ == "__main__":
    t, X = inputs(table()); A, Z = "2025-01-01", "2026-12-14"
    F = {"yesterday": X.lag1, "week average": X.avg7h, "trees, no weather": forecast(t, X, A, Z, weather=False), "trees with wind": forecast(t, X, A, Z)}
    k = ((t.day >= A) & (t.day <= Z)).to_numpy(); a = t.power[k]
    for n, f in F.items():
        e = (f[k] - a).abs(); r = pd.DataFrame(dict(f=f[k], a=a, d=t.day[k])).groupby("d").apply(lambda g: g.f.rank().corr(g.a.rank()))
        print(f"{n:20s} mean miss {e.groupby(t.day[k].dt.year).mean().round(2).to_dict()} EUR/MWh, order of the hours within a day {r.groupby(r.index.year).mean().round(3).to_dict()}")
    pd.DataFrame({n: to_quarters(f[k]) for n, f in F.items()}).to_pickle(RAW.parent / "lab" / "power.pkl")
