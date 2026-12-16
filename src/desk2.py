"""Day by day: the morning capacity bid, the evening FCR bid and the energy prices, with only what was known."""
import numpy as np, pandas as pd
from backtest import running_cost
from battery import Battery
from data import PRODUCTS, features, frequency, lag
from energy import DN, UP, arrays, quarters, simulate
from planner import G, OPT, beside, hindsight, plan_day
from planner2 import G2, KEEP, plan_day2
AF = ["afrr_up", "afrr_down"]
MID = np.exp(-.5 * ((G - 5) / 1.5) ** 2); MID /= MID.sum()
NAMES = ["fcr", "afrr", "sanction", "energy", "wear", "mwh", "charge", "up", "dn"]

def setup(t, **kw):
    """Hourly forecasts and prices, quarter-hour outcomes."""
    d = quarters(t=t, **kw); T = d["t"]
    cost = pd.Series(running_cost(t, Battery(), frequency(t)), t.index).reindex(T.index).to_numpy()
    fc = features(t)[[f"{p}_avg7h" for p in PRODUCTS]].reindex(T.index).to_numpy()
    cap = np.column_stack([pd.concat([lag(t, c, k) for k in range(1, 8)], axis=1).mean(axis=1).reindex(T.index) for c in AF])
    act = T[PRODUCTS + AF].ffill().to_numpy()
    d.update(cost=cost, fc=fc, capfc=cap, act=act, price=np.repeat(act, 4, 0), F=arrays(d))
    return d

def samples(d, day, days, half):
    """Rows of the same quarter on recent days. Day D's bids use days up to D-2, because D-1 is not over."""
    last = day - np.timedelta64(2, "D"); tab = d.setdefault("slots", {})
    if not tab:
        u = np.unique(d["day"])
        for x in u:
            r = np.flatnonzero(d["day"] == x); s = np.full(100, -1); s[d["slot"][r]] = r
            s[s < 0] = r[-1]; tab[x] = s[:96]
    back = [last - np.timedelta64(k, "D") for k in range(days)]; back = [b for b in back if b in tab]
    w = .5 ** (np.arange(len(back)) / half)
    return np.array([tab[b] for b in back]).T, w / w.sum()

def plan(d, first, last, days=28, half=14, evening=None, markets="both"):
    """Returns the plan per quarter and the price tables for the days first..last."""
    T = d["t"]; hours = T.day.to_numpy(); F = d["F"][:7]; O = len(OPT)
    fcr, mix, res = beside(d["fc"], d["cost"])
    f2, m2, r2 = (fcr, mix, res) if evening is None else beside(evening, d["cost"])
    N = len(hours); P = np.zeros((4 * N, 6)); KU = np.full((4 * N, len(G)), len(UP) - 1); KD = np.full((4 * N, len(G)), len(DN) - 1)
    base = np.ones(O, bool)
    if markets == "no capacity": base = (OPT[:, 1] == 0) & (OPT[:, 2] == 0)
    V = None
    for day in pd.date_range(first, last).to_numpy().astype(hours.dtype):
        r = np.flatnonzero(hours == day); H = len(r); idx, w = samples(d, day, days, half)
        slots = np.minimum(T.hod.to_numpy()[r].repeat(4) * 4 + np.tile(np.arange(4), H), 95)
        ix = idx[slots]; ok = np.tile(base, (H, 1))
        for _ in range(4 if V is None else 1):            # charge left at midnight is worth what it was worth yesterday
            V = np.zeros(len(G)) if V is None else V - V.mean()
            end = V; V, pick, ku, kd = plan_day(V, fcr[r], res[r], d["capfc"][r], ok, F, ix, w, H, MID)
        ok &= (OPT[None, :, 1] == OPT[pick, 1][:, None]) & (OPT[None, :, 2] == OPT[pick, 2][:, None])
        # the morning result is known by the evening
        _, o, ku, kd = plan_day(end, f2[r], r2[r], d["act"][r, 3:], ok, F, ix, w, H, MID)
        hp = np.column_stack([OPT[o, 0], m2[r, o], OPT[o, 1], OPT[o, 2]])
        q = (r[:, None] * 4 + np.arange(4)).ravel(); P[q] = hp.repeat(4, 0); KU[q], KD[q] = ku, kd
    return P, KU, KD

def rows(d, first, last):
    k = np.flatnonzero((d["day"] >= np.datetime64(first)) & (d["day"] <= np.datetime64(last))); return slice(k[0], k[-1] + 1)

def result(d, first, last, P, KU, KD, lag=2):
    r = rows(d, first, last); o = simulate(P[r], KU[r], KD[r], G, d["price"][r], tuple(x[r] for x in d["F"]), 5., lag)
    x = pd.DataFrame(o, d["index"][r], columns=NAMES); x["net"] = x[NAMES[:5]].sum(axis=1); x["day"] = d["day"][r]
    return x

def fixed(d, S=50, B=20, m=4, c=0):
    n = len(d["day"]); t = (n, len(G))
    return np.tile([m, 0., 0, 0, c, c], (n, 1)), np.full(t, np.flatnonzero(UP == S)[0]), np.full(t, np.flatnonzero(DN == B)[0])

def best_possible(d, first, last):
    """Everything known in advance, bids placed at the last moment: a limit, not a strategy."""
    r = rows(d, first, last); h = slice(r.start // 4, r.stop // 4); n = h.stop - h.start
    fcr, mix, res = beside(d["act"][h, :3], d["cost"][h])
    V, pick, KU, KD = hindsight(fcr, res, d["act"][h, 3:], tuple(x[r] for x in d["F"][:7]), n)
    return float(V[len(G) // 2])

def show(name, x):
    y = x.groupby(pd.PeriodIndex(x.index.tz_localize(None), freq="Q")); s = 96 * 365 / 5
    print(f"{name:24s}", (x.net.mean() * s).round(-2), {str(k): int(v) for k, v in (y.net.mean() * s).round(-3).items()},
          (x[NAMES[:5]].mean() * s).round(-3).astype(int).to_dict(), "cycles", round(x.mwh.mean() * 9.6, 2), flush=True)

def lean(d, hours=6, gap=2):
    """Mean imbalance price over some hours that ended `gap` hours before each quarter's hour began: public when bids close."""
    h = pd.Series(d["F"][6]).groupby(np.arange(len(d["day"])) // 4).mean()
    return h.rolling(hours).mean().shift(gap + 1).bfill().to_numpy().repeat(4)

def plan2(d, first, last, days=28, half=14, evening=None, pool=1, hair=0., edge=0., lock=.5, levels=3, memory=6, trace=None, capacity=None, keep=None):
    """Planner 2, same output as plan(). pool: also learn from this many hours on either side.

    For a single day: capacity (hours x 2) fixes what the morning auction sold, keep receives the price tables for every lean."""
    T = d["t"]; hours = T.day.to_numpy(); F = d["F"]; evening = d["fc"] if evening is None else evening
    m1 = beside(d["fc"], d["cost"])[1]; m2 = beside(evening, d["cost"])[1]; pay = lambda m, p: (m * p[:, None, :]).sum(2)
    p1, p2 = pay(m1, d["fc"]), pay(m2, evening); L = lean(d, memory); last_row = len(L) - 1
    mid = np.exp(-.5 * ((G2 - 5) / 2) ** 2); mid /= mid.sum(); near = np.rint(G / G2[1] - 1e-6).astype(int)
    N = len(hours); P = np.zeros((4 * N, 6)); KU = np.full((4 * N, len(G)), len(UP) - 1); KD = np.full((4 * N, len(G)), len(DN) - 1); V = None
    for day in pd.date_range(first, last).to_numpy().astype(hours.dtype):
        r = np.flatnonzero(hours == day); H = len(r); idx, w = samples(d, day, days, half)
        s = np.minimum(T.hod.to_numpy()[r].repeat(4) * 4 + np.tile(np.arange(4), H), 95)
        ix = np.hstack([idx[(s + 4 * k) % 96] for k in range(-pool, pool + 1)]); w = np.tile(w, 2 * pool + 1) / (2 * pool + 1)
        cut = np.quantile(L[idx[::4]], np.arange(1, levels) / levels); z = lambda j: np.searchsorted(cut, L[np.minimum(j, last_row)])
        ok = np.tile(KEEP, (H, 1)); rest = (ok, F, ix, w, z(ix[::4]), z(ix[::4] + 4), H, mid, hair, edge, lock)
        for _ in range(3 if V is None else 1):
            V = np.zeros((levels, len(G2))) if V is None else V - V.mean()
            end = V; V, pick, _, _ = plan_day2(V, p1[r], m1[r], d["capfc"][r], *rest)
        sold = OPT[pick, 1:] if capacity is None else np.asarray(capacity, float)
        ok &= (OPT[None, :, 1:] == sold[:, None]).all(2)
        v, o, ku, kd = plan_day2(end, p2[r], m2[r], d["act"][r, 3:], *rest)
        if trace is not None: trace.append(((v - end) * mid).sum() / levels)
        if keep is not None: keep.update(cut=cut, ku=ku, kd=kd, mix=np.column_stack([OPT[o, 0], m2[r, o], OPT[o, 1:]]))
        now = z(r * 4); ku, kd = ku[np.arange(H), now][:, near], kd[np.arange(H), now][:, near]      # the table that fits today's lean
        q = (r[:, None] * 4 + np.arange(4)).ravel(); KU[q], KD[q] = ku.repeat(4, 0), kd.repeat(4, 0)
        P[q] = np.column_stack([OPT[o, 0], m2[r, o], OPT[o, 1], OPT[o, 2]]).repeat(4, 0)
    return P, KU, KD
