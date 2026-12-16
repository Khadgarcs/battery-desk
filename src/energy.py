"""The battery in 15-minute steps: FCR plus aFRR capacity and energy. Rules and assumptions: PLAN-AFRR.md."""
import os, numpy as np, pandas as pd
from numba import njit
from data import RAW, frequency, table
E, ETA, WEAR, FREE = 10., .88 ** .5, float(os.environ.get("WEAR", 20)), 1.            # MWh, one way, EUR/MWh, MW kept for recharging
GUARD, SEEN = float(os.environ.get("GUARD", 100)), 5     # no recharging while the price 5 quarters ago (public by now) was this extreme, EUR/MWh
UP = np.array([-1e5, 0, 10, 20, 30, 40, 50, 60, 70, 80, 100, 120, 150, 200, 300, 500, 1000, 15000.])
DN = np.array([1e5, 120, 100, 80, 60, 50, 40, 30, 20, 10, 0, -10, -20, -35, -50, -80, -200, -15000.])
K = len(UP)

def series(i):
    d = pd.read_csv(RAW / f"{i}.csv", parse_dates=["start"])
    d["start"] = d.start.dt.floor("min")
    return d.drop_duplicates("start", keep="last").set_index("start").value.sort_index()

def quarters(start="2024-06-20", share=.25, t=None):
    """What one megawatt offered at each price step would have met in every quarter hour."""
    t = table() if t is None else t
    t = t[t.day >= start]; q = t.index.repeat(4) + pd.to_timedelta(np.tile([0, 15, 30, 45], len(t)), "min"); n = len(q)
    m = pd.date_range(q[0], periods=15 * n, freq="min")
    d = dict(index=q, t=t)
    for side, price, vol, steps, sign in (("up", 346, 349, UP, 1), ("dn", 345, 350, DN, -1)):
        p = series(price).reindex(m).to_numpy().reshape(n, 15)
        won = sign * np.nan_to_num(p, nan=-sign * 1e9)[:, None, :] > sign * steps[None, :, None]
        c = won.sum(2)
        d["f_" + side] = c / 15                          # share of the quarter activated
        d["p_" + side] = np.divide((won * np.nan_to_num(p)[:, None, :]).sum(2), c, out=np.zeros(c.shape), where=c > 0)
        d["cap_" + side] = share * series(vol).reindex(q).abs().fillna(0).to_numpy()
    d["imb"] = series(319).reindex(q).ffill().bfill().to_numpy()
    h, dt, f = frequency(t)                               # FCR energy per MW, hourly mean spread on the quarters
    flow = lambda x: np.repeat(np.bincount(h, x * dt, len(t)), 4) / 4
    d["n_up"], d["n_dn"] = flow(np.clip((50 - f) / .1, 0, 1)), flow(np.clip((f - 50) / .1, 0, 1))
    d["u_up"], d["d_dn"] = flow(np.clip((49.9 - f) / .4, 0, 1)), flow(np.clip((f - 50.1) / .4, 0, 1))
    d["day"] = np.repeat(t.day.to_numpy(), 4)
    d["slot"] = np.repeat(t.hod.to_numpy(), 4) * 4 + np.tile(np.arange(4), len(t))
    return d

@njit(cache=True)
def offer(soc, u0, u1, d0, d1, m, low, high):
    """Whole megawatts we can safely offer, whatever the locked quarters u0, u1, d0, d1 (MW) bring."""
    a = np.floor(min(m, (soc - (u0 + u1) / 4 / ETA - low) * ETA) + 1e-9)
    b = np.floor(min(m, (E - high - soc - (d0 + d1) / 4 * ETA) / ETA) + 1e-9)
    return max(0., a), max(0., b)

@njit(cache=True)
def step(soc, au, ad, ku, kd, m, n, u, d, cu, cd, low, high, fu, pu, fd, pd_, capu, capd, imb, nu, nd, uu, dd, seen=0.):
    """One quarter. Returns the new charge and energy money, wear, MWh out, share of FCR missed. seen: last public price."""
    eu = min(au * fu[ku], capu) / 4; ed = min(ad * fd[kd], capd) / 4
    fcu = n * nu + u * uu; fcd = n * nd + d * dd
    if m > 0:                                             # recharging from the market with the power kept free
        lo, hi, p = low + 1.5 * cu / ETA + .25, E - high - 1.5 * cd * ETA - .25, FREE
    else:
        lo, hi, p = 4., 6., (.34 * n + .2 * (u + d) / 2) or 1.
    buy = p / 4 if soc < lo and seen < GUARD else 0.; sell = p / 4 if soc > hi and seen > -GUARD else 0.
    out = eu + fcu + sell; inn = ed + fcd + buy
    a = min(1., (soc + inn * ETA) * ETA / out) if out > 0 else 1.
    s = soc - out * a / ETA
    b = min(1., (E - s) / (inn * ETA)) if inn > 0 else 1.
    s = min(E, max(0., s + inn * b * ETA))
    cash = a * eu * pu[ku] - b * ed * pd_[kd] + imb * (a * (fcu + sell) - b * (fcd + buy))
    cash -= ((1 - a) * eu + (1 - b) * ed) * max(abs(imb), 100.)   # energy sold but not delivered
    return s, cash, -WEAR * out * a, out * a, 1. if min(a, b) < 1 - 1e-9 else 0.

def simulate(plan, KU, KD, grid, price, F, soc=E / 2, lag=2, past=None):
    """past: imbalance prices of the quarters just before the first one."""
    return _simulate(plan, KU, KD, grid, price, F, float(soc), lag, np.zeros(SEEN) if past is None else np.asarray(past, float)[-SEEN:])

@njit(cache=True)
def _simulate(plan, KU, KD, grid, price, F, soc, lag, past):
    """plan per quarter: aFRR MW allowed, FCR n, u, d, capacity sold up, down. price: fcr n, u, d, afrr up, down.

    KU, KD: price step per quarter and charge level (grid). Bids for quarter j are fixed from the charge at j - lag.
    Returns per quarter: FCR fee, aFRR fee, sanctions, energy, wear, MWh out, charge, MW offered up, down.
    """
    fu, pu, fd, pd_, capu, capd, imb, nu, nd, uu, dd = F
    N = len(plan); out = np.zeros((N, 9)); A = np.zeros((N + lag + 2, 2)); B = np.zeros((N + lag + 2, 2), np.int64)
    for j in range(N):
        for i in (range(j, min(N, j + lag + 1)) if j == 0 else range(j + lag, min(N, j + lag + 1))):
            m, n, u, d, cu, cd = plan[i]
            x = [0., 0., 0., 0.]                          # a bid at the price cap counts as not called
            for b in range(1, min(lag, i) + 1):
                if B[i - b, 0] < K - 1: x[b - 1] = A[i - b, 0]
                if B[i - b, 1] < K - 1: x[b + 1] = A[i - b, 1]
            A[i, 0], A[i, 1] = offer(soc, x[0], x[1], x[2], x[3], m, n + u / 3, n + d / 3)
            g = min(len(grid) - 1, max(0, int(round(soc / E * (len(grid) - 1)))))
            B[i, 0], B[i, 1] = KU[i, g], KD[i, g]
        m, n, u, d, cu, cd = plan[j]
        soc, cash, wear, mwh, miss = step(soc, A[j, 0], A[j, 1], B[j, 0], B[j, 1], m, n, u, d, cu, cd, n + u / 3, n + d / 3,
                                          fu[j], pu[j], fd[j], pd_[j], capu[j], capd[j], imb[j], nu[j], nd[j], uu[j], dd[j], imb[j - SEEN] if j >= SEEN else past[j])
        fcr = (n * price[j, 0] + u * price[j, 1] + d * price[j, 2]) / 4
        afrr = (cu * price[j, 3] + cd * price[j, 4]) / 4
        short = (max(0., cu - A[j, 0]) * price[j, 3] + max(0., cd - A[j, 1]) * price[j, 4]) / 4
        out[j] = fcr, afrr, -4 * (short + miss * fcr), cash, wear, mwh, soc, A[j, 0], A[j, 1]
    return out

def arrays(d, rows=slice(None)):
    return tuple(np.ascontiguousarray(d[k][rows], dtype=float) for k in
                 ("f_up", "p_up", "f_dn", "p_dn", "cap_up", "cap_dn", "imb", "n_up", "n_dn", "u_up", "d_dn"))
