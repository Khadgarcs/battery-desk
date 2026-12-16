"""aFRR experiments on the development period only (to 31.12.2025)."""
import os; os.environ.setdefault("OMP_NUM_THREADS", "1")
import pickle, sys, time, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from battery import choose, portfolios
from desk2 import *
import pathlib, data
HERE = data.RAW.parent if data.RAW.exists() else pathlib.Path(".")
A, Z = "2024-08-01", "2025-12-31"

def load(cut=Z):
    d = pickle.load(open(HERE / "d.pkl", "rb"))
    f = pd.read_csv(HERE / "lab" / "test.csv", header=[0, 1], index_col=0) if (HERE / "lab" / "test.csv").exists() else pd.read_csv("test.csv", header=[0, 1], index_col=0)
    f.index = pd.to_datetime(f.index, utc=True); f = f["version 2"][PRODUCTS].reindex(d["t"].index).to_numpy()
    ev = np.where(np.isnan(f), d["fc"], f)                # version 2 exists from 2025 on, the weekly average before
    if cut:                                               # later days are removed, so no experiment can touch them
        k = d["day"] <= np.datetime64(cut); h = k[::4]
        for x in ("index", "day", "slot", "price"): d[x] = d[x][k]
        for x in ("cost", "fc", "capfc", "act"): d[x] = d[x][h]
        d["t"] = d["t"][h]; d["F"] = tuple(np.ascontiguousarray(x[k]) for x in d["F"]); ev = ev[h]
    return d, ev

def plan_all(d, first, last, jobs=-1, **kw):
    days = pd.date_range(first, last); parts = np.array_split(days, max(1, len(days) // 12))
    d.pop("slots", None); R = Parallel(jobs)(delayed(one)(d, p[0], p[-1], kw) for p in parts)
    n = len(d["day"]); out = [np.zeros((n, 6)), np.zeros((n, 41), np.int64), np.zeros((n, 41), np.int64)]
    for r, res in R:
        for o, x in zip(out, res): o[r] = x
    return out

def one(d, a, b, kw):
    r = rows(d, a, b); return r, tuple(x[r] for x in plan(d, a, b, **kw))

def fcr_only(d, forecast):
    P = fixed(d, m=0); P[0][:, 1:4] = choose(forecast, d["cost"], portfolios(Battery())).repeat(4, 0); return P

if __name__ == "__main__":
    d, ev = load(); t0 = time.time(); S = 96 * 365 / 5
    for c, (s, b) in [(c, x) for c in (0, 1, 2) for x in ((50, 20), (30, 30), (70, 10))]:
        show(f"fixed {s}/{b} cap {c}", result(d, A, Z, *fixed(d, s, b, 4, c)))
    show("FCR only, week average", result(d, A, Z, *fcr_only(d, d["fc"]))); show("FCR only, version 2", result(d, A, Z, *fcr_only(d, ev)))
    for name, kw in {"planner 28/14 v2": dict(evening=ev), "planner 28/14": {}, "planner 56/28 v2": dict(days=56, half=28, evening=ev),
                     "planner 14/7 v2": dict(days=14, half=7, evening=ev), "planner nocap v2": dict(markets="no capacity", evening=ev)}.items():
        P = plan_all(d, A, Z, **kw); pickle.dump(P, open("plan_" + name.split()[1].replace("/", "_") + ("_v2" if "v2" in name else "") + ".pkl", "wb"))
        show(name, result(d, A, Z, *P)); print("  ", round(time.time() - t0), "s", P[0][rows(d, A, Z)].mean(0).round(2), flush=True)
    r = rows(d, A, Z); print("hindsight", round(best_possible(d, A, Z) / (r.stop - r.start) * S))
    for a, b in (("2024-08-01", "2024-12-31"), ("2025-01-01", "2025-06-30"), ("2025-07-01", "2025-12-31")):
        q = rows(d, a, b); print("hindsight", a, round(best_possible(d, a, b) / (q.stop - q.start) * S), flush=True)
    print("PLANNERS DONE", flush=True)
