"""Plans a day: which market gets the battery each hour, and what stored energy is worth at every charge level.

The value of stored energy comes from backward induction over the outcomes of recent days,
so the bid prices are simply the point where using the energy now beats keeping it."""
import numpy as np
from numba import njit
from energy import DN, E, ETA, FREE, UP, WEAR
G = np.linspace(0, E, 41)
OPT = np.array([(m, cu, cd) for m in range(5) for cu in range(m + 1) for cd in range(m + 1) if abs(cu - cd) <= 1 and cu + cd < 7], float)

@njit(cache=True)
def value(V, s):
    x = min(max(s / E * (len(V) - 1), 0.), len(V) - 1 - 1e-9); i = int(x)
    return V[i] + (x - i) * (V[i + 1] - V[i])

@njit(cache=True)
def quarter(V, m, cu, cd, low, high, capp, w, fu, pu, fd, pd_, capu, capd, imb, Q, ku, kd, lock=.5):
    """One backward step for one market choice. Samples in rows, weights w.

    lock: hours of delivery already promised in the quarters whose bids are closed. Fills value Q and price steps ku, kd."""
    S = len(w)
    for g in range(len(G)):
        s = G[g]; au = max(0., np.floor(min(m, (s - low) * ETA / (1 + lock)) + 1e-9)); ad = max(0., np.floor(min(m, (E - high - s) / ETA / (1 + lock)) + 1e-9))
        lo, hi = low + 1.5 * cu / ETA + .25, E - high - 1.5 * cd * ETA - .25
        base, s2 = 0., s
        if m > 0 and s < lo:
            s2 = s + FREE / 4 * ETA
            for i in range(S): base -= w[i] * imb[i] * FREE / 4
        elif m > 0 and s > hi:
            s2 = s - FREE / 4 / ETA
            for i in range(S): base += w[i] * imb[i] * FREE / 4
            base -= WEAR * FREE / 4
        v0 = value(V, s2)
        base -= max(0., cu - au) * capp[0] + max(0., cd - ad) * capp[1]   # fee lost plus sanction, already x4 / 4
        bu = bd = 0.; iu = len(UP) - 1; id_ = len(DN) - 1
        for k in range(len(UP)):
            if au > 0:
                x = 0.
                for i in range(S):
                    e = min(au * fu[i, k], capu[i]) / 4
                    if e > 0: x += w[i] * (e * (pu[i, k] - WEAR) + value(V, s2 - e / ETA) - v0)
                if x > bu: bu, iu = x, k
            if ad > 0:
                x = 0.
                for i in range(S):
                    e = min(ad * fd[i, k], capd[i]) / 4
                    if e > 0: x += w[i] * (-e * pd_[i, k] + value(V, s2 + e * ETA) - v0)
                if x > bd: bd, id_ = x, k
        Q[g] = base + v0 + bu + bd; ku[g] = iu; kd[g] = id_

@njit(cache=True)
def plan_day(V, fcr, res, capp, allowed, F, idx, w, H, mid):
    """Backward over H hours. fcr[h, o]: FCR income beside option o; res[h, o]: energy it ties up (low, high).

    idx[h * 4 + i]: rows of the samples for that quarter. Returns value at the start, chosen options, price steps."""
    fu, pu, fd, pd_, capu, capd, imb = F; O = len(OPT); g = len(G)
    pick = np.zeros(H, np.int64); KU = np.zeros((H * 4, g), np.int64); KD = np.zeros((H * 4, g), np.int64)
    ku = np.zeros((O, 4, g), np.int64); kd = np.zeros((O, 4, g), np.int64); Q = np.zeros(g)
    for h in range(H - 1, -1, -1):
        best, bo = -1e18, 0; bestV = V
        for o in range(O):
            if not allowed[h, o]: continue
            m, cu, cd = OPT[o]; W = V.copy()
            for i in range(3, -1, -1):
                r = idx[h * 4 + i]
                quarter(W, m, cu, cd, res[h, o, 0], res[h, o, 1], capp[h], w, fu[r], pu[r], fd[r], pd_[r], capu[r], capd[r], imb[r], Q, ku[o, i], kd[o, i])
                W = Q.copy()
            W += fcr[h, o] + cu * capp[h, 0] + cd * capp[h, 1]
            x = (W * mid).sum()
            if x > best: best, bo, bestV = x, o, W
        V = bestV; pick[h] = bo
        for i in range(4): KU[h * 4 + i] = ku[bo, i]; KD[h * 4 + i] = kd[bo, i]
    return V, pick, KU, KD

@njit(cache=True)
def hindsight(fcr, res, capp, F, H):
    """The same with every outcome and price known, and the market choice free to follow the charge."""
    fu, pu, fd, pd_, capu, capd, imb = F; O = len(OPT); g = len(G); V = np.zeros(g); one = np.ones(1)
    pick = np.zeros((H, g), np.int8); KU = np.zeros((H, O, 4, g), np.int8); KD = np.zeros((H, O, 4, g), np.int8)
    Q = np.zeros(g); ku = np.zeros(g, np.int64); kd = np.zeros(g, np.int64)
    for h in range(H - 1, -1, -1):
        B = np.full(g, -1e18)
        for o in range(O):
            m, cu, cd = OPT[o]; W = V.copy()
            for i in range(3, -1, -1):
                r = h * 4 + i
                quarter(W, m, cu, cd, res[h, o, 0], res[h, o, 1], capp[h], one, fu[r:r+1], pu[r:r+1], fd[r:r+1], pd_[r:r+1], capu[r:r+1], capd[r:r+1], imb[r:r+1], Q, ku, kd, 0.)
                W = Q.copy(); KU[h, o, i] = ku; KD[h, o, i] = kd
            W += fcr[h, o] + cu * capp[h, 0] + cd * capp[h, 1]
            for x in range(g):
                if W[x] > B[x]: B[x] = W[x]; pick[h, x] = o
        V = B
    return V, pick, KU, KD

def fcr_options():
    """FCR mixes that fit beside each aFRR option: the rest of the power, and an hour of energy kept for aFRR."""
    from battery import Battery, portfolios
    g = portfolios(Battery()); n, u, d = g.T; out = []
    for m, cu, cd in OPT:
        if m == 0: out.append(g); continue
        r = 5 - m - FREE
        ok = (1.34 * n + u + .2 * d <= r + 1e-9) & (1.34 * n + d + .2 * u <= r + 1e-9)
        ok &= (n + u / 3 + cu / ETA <= 4) & (n + d / 3 + cd * ETA <= 4)
        out.append(g[ok | (g.sum(1) == 0)])
    return out
MIX = fcr_options()

def beside(prices, cost):
    """Best FCR income and mix for every hour and option at the given prices (n, u, d), net of FCR-N running cost."""
    p = np.asarray(prices, float) - np.column_stack([cost, 0 * cost, 0 * cost])
    fcr = np.zeros((len(p), len(OPT))); mix = np.zeros((len(p), len(OPT), 3))
    for o, g in enumerate(MIX):
        v = p @ g.T; a = v.argmax(1); fcr[:, o] = v[np.arange(len(p)), a]; mix[:, o] = g[a]
    res = np.stack([mix[..., 0] + mix[..., 1] / 3, mix[..., 0] + mix[..., 2] / 3], -1)
    res[:, OPT[:, 0] == 0] *= 0                           # with no aFRR the old desk's own rule looks after the charge
    return fcr, mix, res
