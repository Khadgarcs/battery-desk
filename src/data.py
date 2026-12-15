"""Hourly table with only what was public before the 18:30 deadline the day before."""
import numpy as np, pandas as pd
from download import DATASETS, RAW
PRODUCTS = ["fcr_n", "fcr_d_up", "fcr_d_down"]
# auctions settled the morning before delivery, so known for the delivery day itself
MORNING = ["afrr_up", "afrr_down", "mfrr_up", "mfrr_down", "afrr_up_vol", "afrr_down_vol", "mfrr_up_vol",
           "mfrr_down_vol", "mfrr_up_bids", "mfrr_down_bids", "mfrr_up_need", "mfrr_down_need"]
# published together with the FCR prices, so known only for earlier days
EVENING = [f"{p}_{k}" for p in PRODUCTS for k in ("bids", "vol", "yearly")]
ID = {v: k for k, v in DATASETS.items()}

def hourly(name):
    d = pd.read_csv(RAW / f"{ID[name]}.csv", parse_dates=["start", "end"])
    d["len"] = (d.end - d.start).dt.total_seconds()
    d["hour"] = d.start.dt.floor("h")
    fine = d.groupby("hour").len.transform("min")      # where resolutions overlap, keep the finest...
    full = d.len == d.groupby("hour").len.transform("max")
    g = d[d.len == fine].groupby("hour").value.agg(["mean", "count"])
    g["need"] = 3600 / d.groupby("hour").len.min()
    coarse = d[full].groupby("hour").value.mean()
    return g["mean"].where(g["count"] >= g["need"] - 1e-6, coarse)  # ...unless it is incomplete

def table():
    t = pd.DataFrame({k: hourly(k) for k in PRODUCTS + ["imbalance", "wind_fc", "demand_fc", "solar_fc"]
                      + MORNING + EVENING + ["inertia"]})
    t = t.asfreq("h")
    loc = t.index.tz_convert("Europe/Paris")           # delivery days follow CET/CEST
    t["day"] = loc.tz_localize(None).normalize()
    t["hod"], t["dow"], t["month"] = loc.hour, loc.day_of_week, loc.month
    return t

def lag(t, col, days):
    """Same hour `days` earlier, never reaching into the delivery day itself."""
    s = t[col].shift(24 * days)
    src_day = t["day"].shift(24 * days)
    return s.where(src_day < t["day"], t[col].shift(24 * (days + 1)))

def features(t):
    X = pd.DataFrame(index=t.index)
    daily = t.groupby("day")[PRODUCTS].mean()
    for p in PRODUCTS:
        for k in (1, 2, 7):
            X[f"{p}_lag{k}"] = lag(t, p, k)
        X[f"{p}_avg7h"] = pd.concat([lag(t, p, k) for k in range(1, 8)], axis=1).mean(axis=1)
        X[f"{p}_day1"] = t["day"].map(daily[p].shift(1))
        X[f"{p}_avg7"] = t["day"].map(daily[p].shift(1).rolling(7).mean())
    for c in ("wind_fc", "demand_fc", "solar_fc"):      # published 12:00 the day before
        # they follow the Finnish day, so the last CET hour is not out yet: repeat the hour before
        first_unknown = t["hod"] == 23
        X[c] = t[c].where(~first_unknown, t[c].shift(1))
    X["residual"] = X.demand_fc - X.wind_fc - X.solar_fc
    for c in ("wind_fc", "residual"):
        X[c + "_daymean"] = X[c].groupby(t["day"]).transform("mean")
    for c in ("afrr_up", "afrr_down", "mfrr_up", "mfrr_down"):  # auctions settled the morning before
        X[c] = t[c]
    # imbalance prices up to noon the day before
    known = t["imbalance"].rolling(24).mean()
    noon = known[t["hod"] == 11]; noon.index = t["day"][t["hod"] == 11]
    X["imbalance24"] = t["day"].map(noon.shift(1))
    X["hod"], X["dow"], X["month"] = t["hod"], t["dow"], t["month"]
    return X

def more_features(t):
    """The first set plus supply and demand for reserves, spikes, shape and day-on-day changes."""
    X = features(t)
    by_day = t.groupby("day")
    day = lambda s: t["day"].map(s)
    for p in PRODUCTS:
        L = pd.concat([lag(t, p, k) for k in range(1, 15)], axis=1)
        X[f"{p}_med7h"] = L.iloc[:, :7].median(axis=1)
        X[f"{p}_avg14h"] = L.mean(axis=1)
        X[f"{p}_max7h"] = L.iloc[:, :7].max(axis=1)
        X[f"{p}_lag14"] = L.iloc[:, 13]
        g = by_day[p]
        X[f"{p}_max1"] = day(g.max().shift(1)); X[f"{p}_min1"] = day(g.min().shift(1))
        X[f"{p}_last6"] = day(t[p].where(t["hod"] >= 18).groupby(t["day"]).mean().shift(1))
        m = g.mean().shift(1)
        X[f"{p}_fast"] = day(m.ewm(halflife=2).mean()); X[f"{p}_slow"] = day(m.ewm(halflife=20).mean())
        X[f"{p}_trend"] = X[f"{p}_fast"] / (X[f"{p}_slow"] + 1)
        bids, vol = lag(t, f"{p}_bids", 1), lag(t, f"{p}_vol", 1)
        X[f"{p}_bids1"], X[f"{p}_vol1"], X[f"{p}_tight"] = bids, vol, vol / (bids + 1)
        X[f"{p}_bids7"] = day(by_day[f"{p}_bids"].mean().shift(1).rolling(7).mean())
        X[f"{p}_yearly1"] = lag(t, f"{p}_yearly", 1)
    for c in MORNING:
        X[c] = t[c]
        X[c + "_change"] = t[c] - lag(t, c, 1)
        if not c.endswith(("_vol", "_bids", "_need")):
            X[c + "_day"] = by_day[c].transform("mean")
    X["mfrr_up_tight"] = t.mfrr_up_vol / (t.mfrr_up_bids + 1)
    X["mfrr_down_tight"] = t.mfrr_down_vol / (t.mfrr_down_bids + 1)
    for c in ("wind_fc", "demand_fc", "solar_fc", "residual"):
        X[c + "_change"] = X[c] - lag(X.assign(day=t["day"]), c, 1)
        X[c + "_ramp"] = X[c] - X[c].groupby(t["day"]).shift(1)
        X[c + "_min"] = X[c].groupby(t["day"]).transform("min")
        X[c + "_max"] = X[c].groupby(t["day"]).transform("max")
    for c in ("inertia", "imbalance"):                  # real-time series, used up to noon the day before
        past = t[c].where(t["hod"] < 12).groupby(t["day"])
        X[c + "_morning"] = day(past.mean().shift(1)); X[c + "_morning_max"] = day(past.max().shift(1))
    X["weekend"] = (t["dow"] >= 5).astype(int)
    return X

def frequency(t):
    """Samples as (hour number, duration in h, Hz); gaps over 10 min are left out."""
    d = pd.read_csv(RAW / f"{ID['frequency']}.csv", parse_dates=["start"])
    d = d[d.value.between(48, 52)]
    dt = (d.start.shift(-1) - d.start).dt.total_seconds() / 3600
    h = ((d.start - t.index[0]).dt.total_seconds() // 3600).astype(int)
    ok = (dt > 0) & (dt <= 1 / 6) & (h >= 0) & (h < len(t))
    return h[ok].to_numpy(), dt[ok].to_numpy(), d.value[ok].to_numpy()
