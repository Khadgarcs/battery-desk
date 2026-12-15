"""Model experiments. Choices are made on 2023-2024 only; later years are cut off here on purpose."""
import os, numpy as np, pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from backtest import running_cost
from battery import Battery, choose, portfolios
from data import PRODUCTS, RAW, features, frequency, more_features, table
DEV = ("2023-01-01", "2024-12-31")
JOBS = int(os.environ.get("JOBS", 8))
OUT = RAW.parent / "lab"; OUT.mkdir(parents=True, exist_ok=True)

def fit(kind, X, y, w, Z, seed=0):
    if kind == "trees":
        m = ExtraTreesRegressor(300, min_samples_leaf=8, max_features=.4, n_jobs=1, random_state=seed)
        fill = X.median()
        return m.fit(X.fillna(fill).fillna(0), y, sample_weight=w).predict(Z.fillna(fill).fillna(0))
    kw = dict(learning_rate=.05, max_iter=200, min_samples_leaf=100, l2_regularization=1, random_state=seed)
    if kind == "small":
        kw.update(max_iter=400, learning_rate=.03, max_leaf_nodes=12, max_features=.3)
    loss = "squared_error" if kind == "log" else "poisson"
    m = HistGradientBoostingRegressor(loss=loss, **kw)
    if kind == "log":
        m.fit(X, np.log(y + .05), sample_weight=w); r = np.exp(m.predict(X))
        return np.exp(m.predict(Z)) * np.average(y, weights=w) / np.average(r, weights=w)
    return m.fit(X, y, sample_weight=w).predict(Z)

def block(t, X, p, first, days, kind, half, scale_col, weight):
    rows = ((t.day >= first) & (t.day < first + pd.Timedelta(days=days))).to_numpy()
    sc = X[f"{p}_{scale_col}"] + 1
    y = t[p] / sc
    tr = ((t.day < first - pd.Timedelta(days=1)) & y.notna() & sc.notna()).to_numpy()
    w = .5 ** ((first - t.day[tr]).dt.days.to_numpy() / half)
    if weight:
        w = w * np.minimum(sc[tr], 50)
    return pd.Series(fit(kind, X[tr], y[tr], w, X[rows]) * sc[rows].to_numpy(), t.index[rows])

def forecast(t, X, span, every=7, kind="base", half=365, scale_col="avg7", weight=True):
    starts = pd.date_range(*span, freq=f"{every}D")
    r = Parallel(JOBS)(delayed(block)(t, X, p, f, every, kind, half, scale_col, weight) for p in PRODUCTS for f in starts)
    k = len(starts)
    d = pd.concat({p: pd.concat(r[i * k:(i + 1) * k]) for i, p in enumerate(PRODUCTS)}, axis=1)
    return d[(t.day.reindex(d.index) <= span[1]).to_numpy()]

class Judge:
    """Money per day for the 5 MW battery from capacity fees net of FCR-N running cost."""
    def __init__(self, t, span, cost):
        self.b = Battery(); self.grid = portfolios(self.b)
        k = t.day.between(*span).to_numpy()
        self.act = t.loc[k, PRODUCTS]; self.day = t.day[k]
        self.cost = pd.Series(cost, t.index)[k]
        self.best = self.daily(self.act)
    def daily(self, f):
        plan = choose(f.loc[self.act.index].to_numpy(), self.cost.to_numpy(), self.grid)
        v = (plan * self.act.to_numpy()).sum(1) - plan[:, 0] * self.cost.to_numpy()
        return pd.Series(v, self.act.index).groupby(self.day).sum()
    def show(self, name, f):
        d = self.daily(f); y = d.index.year
        s = (d.groupby(y).sum() / self.best.groupby(y).sum()).round(4).to_dict()
        print(f"{name:34s} {d.mean():8.0f} EUR/day  {d.sum() / self.best.sum():.2%} of hindsight  {s}", flush=True)
        return d

def pack(path, last_day):
    """Everything the experiments need up to last_day, in one small file (no raw data, no key)."""
    t = table(); t = t[t.day <= last_day]
    cost = running_cost(t, Battery(), frequency(t)); old, new = features(t), more_features(t)
    np.savez_compressed(path, index=t.index.as_unit("s").asi8, day=t.day.to_numpy("datetime64[s]").astype("int64"),
                        y=t[PRODUCTS].to_numpy(), cost=cost, old=old.to_numpy("float64"), new=new.to_numpy("float32"),
                        old_names=np.array(old.columns, str), new_names=np.array(new.columns, str))

def unpack(path):
    z = np.load(path); ix = pd.to_datetime(z["index"], unit="s", utc=True)
    t = pd.DataFrame(z["y"], ix, columns=PRODUCTS); t["day"] = pd.to_datetime(z["day"], unit="s")
    return t, pd.DataFrame(z["old"], ix, columns=z["old_names"]), pd.DataFrame(z["new"], ix, columns=z["new_names"]), z["cost"]

if __name__ == "__main__":
    t, old, new, cost = unpack(RAW.parent / "dev.npz")
    j = Judge(t, DEV, cost)
    sm = dict(kind="small")
    runs = {"old, small trees": (old, sm), "new, small trees": (new, sm), "new, small, 1000 d": (new, dict(sm, half=1000)),
            "new, small, fast scale": (new, dict(sm, scale_col="fast")), "new, small, unweighted": (new, dict(sm, weight=False)),
            "new, extra trees": (new, dict(kind="trees")), "old, extra trees": (old, dict(kind="trees")),
            "new, small, every 2 days": (new, dict(sm, every=2))}
    for name, (X, kw) in runs.items():
        f = forecast(t, X, DEV, **kw); f.to_pickle(OUT / (name.replace(",", "").replace(" ", "_") + ".pkl"))
        j.show(name, f)
