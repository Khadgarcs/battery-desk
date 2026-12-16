"""Planner 2. The first planner treated quarters as independent and expected far more than it earned.

This one walks through whole hours that really happened, with the same battery physics as the simulator. Its bid prices
are fixed for the hour from the charge at the start, so a plan is judged with the delay that real bids have.
It also remembers which way the market leans (low, normal or high recent prices), because cheap charging and expensive
selling often fall on different days."""
import numpy as np
from numba import njit
from energy import E, ETA, K, SEEN, step
from planner import OPT, value
G2 = np.linspace(0, E, 21)
KEEP = OPT[:, 0] % 2 == 0                                # 0, 2 or 4 MW for aFRR

@njit(cache=True)
def hour(V, nxt, s, m, x, cu, cd, ku, kd, capp, pay, idx, w, F, edge, lock):
    """Expected money over one hour plus the value of the charge left, from charge s. idx: (4, samples) rows."""
    fu, pu, fd, pd_, capu, capd, imb, nu, nd, uu, dd = F; n, u, d = x; low, high = n + u / 3, n + d / 3; tot = 0.
    for i in range(len(w)):
        c, z = 0., s
        for q in range(4):
            j = idx[q, i]
            au = max(0., np.floor(min(m, (z - low) * ETA / (1 + lock)) + 1e-9)); ad = max(0., np.floor(min(m, (E - high - z) / ETA / (1 + lock)) + 1e-9))
            z, cash, wear, _, miss = step(z, au, ad, ku, kd, m, n, u, d, cu, cd, low, high, fu[j], pu[j], fd[j], pd_[j], capu[j], capd[j], imb[j], nu[j], nd[j], uu[j], dd[j], imb[j - SEEN] if j >= SEEN else 0.)
            c += cash + wear - miss * pay - max(0., cu - au) * capp[0] - max(0., cd - ad) * capp[1]
            c -= edge * (min(au * fu[j, ku], capu[j]) + min(ad * fd[j, kd], capd[j])) / 4
        tot += w[i] * (c + value(V[nxt[i]], z))
    return tot

@njit(cache=True)
def best_prices(V, nxt, m, x, cu, cd, capp, pay, ix, w, F, edge, lock, W, ku, kd):
    """Fills the value W and the price steps for every charge level."""
    a, b = K // 2, K // 2
    for k in range(len(G2) - 1, -1, -1):
        f = hour(V, nxt, G2[k], m, x, cu, cd, a, b, capp, pay, ix, w, F, edge, lock)
        if m > 0:
            if k == len(G2) - 1:                          # a coarse look at every price first, then small moves
                for i in range(1, K, 4):
                    for j in range(1, K, 4):
                        y = hour(V, nxt, G2[k], m, x, cu, cd, i, j, capp, pay, ix, w, F, edge, lock)
                        if y > f: f, a, b = y, i, j
            for _ in range(8):
                a0, b0 = a, b
                for t in (-3, -1, 1, 3):
                    i = min(K - 1, max(0, a0 + t))
                    y = hour(V, nxt, G2[k], m, x, cu, cd, i, b, capp, pay, ix, w, F, edge, lock)
                    if y > f: f, a = y, i
                for t in (-3, -1, 1, 3):
                    j = min(K - 1, max(0, b0 + t))
                    y = hour(V, nxt, G2[k], m, x, cu, cd, a, j, capp, pay, ix, w, F, edge, lock)
                    if y > f: f, b = y, j
                if a == a0 and b == b0: break
        W[k] = f; ku[k], kd[k] = a, b

@njit(cache=True)
def plan_day2(V, pay, mix, capp, allowed, F, idx, w, now, nxt, H, mid, hair, edge, lock):
    """Backward over H hours, V[lean, charge]. pay, mix [h, o]: FCR income and MW beside option o.

    idx[h * 4 + q, i]: sample rows; now, nxt [h, i]: which way the market leaned in that hour and the next.
    hair: EUR an hour that each aFRR MW must beat. The market choice is made the day before, so it cannot depend on the lean."""
    Z, g = V.shape; O = len(OPT); pick = np.zeros(H, np.int64)
    KU = np.zeros((H, Z, g), np.int64); KD = np.zeros((H, Z, g), np.int64); ku = np.zeros((Z, g), np.int64); kd = np.zeros((Z, g), np.int64)
    for h in range(H - 1, -1, -1):
        best = -1e18; bestV = V
        for o in range(O):
            if not allowed[h, o]: continue
            m, cu, cd = OPT[o]; W = np.zeros((Z, g)); x = 0.
            for z in range(Z):
                r = np.flatnonzero(now[h] == z)
                if len(r) == 0: r = np.arange(len(w))
                p = w[r].sum(); ix = idx[h * 4:h * 4 + 4][:, r]
                best_prices(V, nxt[h][r], m, mix[h, o], cu, cd, capp[h], pay[h, o], ix, w[r] / p, F, edge, lock, W[z], ku[z], kd[z])
                x += p * (W[z] * mid).sum()
            fee = pay[h, o] + cu * capp[h, 0] + cd * capp[h, 1]; W += fee; x += fee - hair * m
            if x > best: best = x; bestV = W; pick[h] = o; KU[h] = ku; KD[h] = kd
        V = bestV
    return V, pick, KU, KD
