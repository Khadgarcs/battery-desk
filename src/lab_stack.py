"""Backtest of the desk that also trades day-ahead, 1.1.2025 to 14.12.2026. Usage: python src/lab_stack.py"""
import os; os.environ.setdefault("OMP_NUM_THREADS", "1")
import pickle, sys, time, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from battery import Battery
from data import PRODUCTS, RAW, lag
from dayahead import quarters
from stack import NAMES, Rules, bids, evening, mixes, run
VOLUME = ["fcr_n_vol", "fcr_d_up_vol", "fcr_d_down_vol", "afrr_up_vol", "afrr_down_vol"]
A, Z = "2025-01-01", "2026-12-14"

def load():
    d = pickle.load(open(RAW.parent / "d.pkl", "rb")); T = d["t"]
    f = pd.read_csv(RAW.parent / "lab" / "test.csv", header=[0, 1], index_col=0); f.index = pd.to_datetime(f.index, utc=True)
    v2 = f["version 2"][PRODUCTS].reindex(T.index).to_numpy(); v2 = np.where(np.isnan(v2), d["fc"], v2)
    F = d["F"]; da = quarters().reindex(d["index"]); s = da.to_numpy()
    week = np.nanmean([np.r_[np.full(96 * k, np.nan), s[:-96 * k]] for k in range(1, 8)], 0)
    M = pd.read_pickle(RAW.parent / "lab" / "power.pkl").reindex(d["index"])   # from power_forecast.py
    return dict(da_wind=M["trees with wind"].to_numpy(), da_plain=M["trees, no weather"].to_numpy(), T=T, F=d["F"], index=d["index"], day=d["day"], hour_day=T.day.to_numpy(), cost=np.maximum(d["cost"], 0), fcr_week=d["fc"], fcr=v2, afrr_week=d["capfc"], act=d["act"], price=d["price"],
                vol=np.column_stack([lag(T, c, 1).fillna(0) for c in VOLUME]), imb=F[6], nu=F[7], nd=F[8], uu=F[9], dd=F[10], da=s, da_week=week, da_yesterday=np.r_[np.full(96, np.nan), s[:-96]])

def desk(D, first=A, last=Z, b=Battery(), markets=("da", "fcr", "afrr"), power="da_wind", early="da_plain", perfect=False, share=None, r=Rules()):
    """Walks through the days in order. Each day's plan starts from the charge the plan before it ended with.

    early: the power price forecast at 08:30, before the weather forecasts of 12:00. share: most of yesterday's market volume we may sell."""
    days = pd.date_range(first, last).to_numpy().astype(D["hour_day"].dtype); grid = mixes(b); soc = b.energy / 2; rec = []
    fm = D["act"][:, :3] if perfect else D["fcr_week"]; fe = D["act"][:, :3] if perfect else D["fcr"]; fa = D["act"][:, 3:] if perfect else D["afrr_week"]; fp, fp0 = (D["da"],) * 2 if perfect else (D[power], D[early])
    if share: grid = grid[(grid <= share * D["vol"].max(0)[:3] + 1e-6).all(1)]
    for day in days:
        k = np.flatnonzero(D["hour_day"] == day); H = len(k); q = (k[:, None] * 4 + np.arange(4)).ravel()
        kk = np.r_[k, k[:r.ahead] if not perfect else np.minimum(k[-1] + 1 + np.arange(r.ahead), len(D["hour_day"]) - 1)]; qq = (kk[:, None] * 4 + np.arange(4)).ravel()
        cap = share * D["vol"][kk] if share else None; sold = np.zeros((H, 2)); x = np.zeros(4 * H); plan = np.full(4 * H, soc)
        if "afrr" in markets:
            sold = bids(b, soc, fp0[qq], fm[kk], D["cost"][kk], fa[kk], markets=markets, r=r, cap=cap)[1][:H]
        if "da" in markets:
            x, _, plan = bids(b, soc, fp[qq], fe[kk], D["cost"][kk], sold=np.vstack([sold, np.zeros((len(kk) - H, 2))]), markets=markets, r=r, cap=cap)
            x, plan = x[:4 * H], plan[:4 * H]
        m = evening(b, soc, x, plan, sold, fe[k], D["cost"][k], grid, r, cap) if "fcr" in markets else np.zeros((H, 3))
        rec.append((q, x, plan, m.repeat(4, 0), sold.repeat(4, 0))); soc = plan[-1]
    q, x, plan, m, s = (np.concatenate([a[i] for a in rec]) for i in range(5))
    o = run(b.power, b.energy, b.efficiency ** .5, b.wear, b.energy / 2, x, plan, m, s, D["price"][q], D["da"][q], *(np.ascontiguousarray(D[c][q]) for c in ("imb", "nu", "nd", "uu", "dd")))
    y = pd.DataFrame(o, D["index"][q], columns=NAMES); y["net"] = y[NAMES[:6]].sum(axis=1); y["day"] = D["day"][q]; y["x"] = x
    y[["n", "u", "d"]] = m; y[["cu", "cd"]] = s; y["plan"] = plan
    return y

def blocks(D, n=12, **kw):
    """The same desk, cut into n parts that run at the same time. Each part starts half full."""
    e = pd.date_range(A, Z); cut = np.array_split(np.arange(len(e)), n)
    return [delayed(desk)(D, e[c[0]], e[c[-1]], **kw) for c in cut]

def many(D, runs, n=12, jobs=14):
    work = {k: blocks(D, n, **kw) for k, kw in runs.items()}; out = iter(Parallel(jobs)(w for v in work.values() for w in v))
    return {k: pd.concat([next(out) for _ in v]) for k, v in work.items()}

def show(name, y, b=Battery()):
    g = y.groupby(y.day.dt.year); s = 96 * 365 / b.power
    for yr, z in g:
        print(f"{name:34s}{yr} net {z.net.mean() * s:8,.0f}  before wear {(z.net - z.wear).mean() * s:8,.0f} ", {k: int(round(z[k].mean() * s, -2)) for k in NAMES[:6]},
              f"cycles {z.mwh.mean() * 96 / b.energy:.2f} missed {z.missed.mean():.2%} grid fee {(.71 * z.mwh + 1.07 * z.in_mwh).mean() * s + 2274:,.0f}", flush=True)

DF = ("da", "fcr")
RUNS = {"FCR": dict(markets=("fcr",)), "FCR + aFRR capacity": dict(markets=("fcr", "afrr")),
        "day-ahead, week average": dict(markets=("da",), power="da_week"), "day-ahead, no weather": dict(markets=("da",), power="da_plain"), "day-ahead, wind": dict(markets=("da",)),
        "day-ahead, prices known": dict(markets=("da",), perfect=True), "FCR + day-ahead, week average": dict(markets=DF, power="da_week"), "FCR + day-ahead, no weather": dict(markets=DF, power="da_plain"),
        "FCR + day-ahead, wind": dict(markets=DF), "FCR + day-ahead, prices known": dict(markets=DF, perfect=True), "all three, wind": dict(), "all three, prices known": dict(perfect=True)}

if __name__ == "__main__":
    D = load(); t = time.time(); R = many(D, {k: v for k, v in RUNS.items() if len(sys.argv) < 2 or k in sys.argv[1:]})
    for k, y in R.items(): show(k, y)
    pickle.dump(R, open(RAW.parent / "lab" / "stack.pkl", "wb")); print(round(time.time() - t), "s")
