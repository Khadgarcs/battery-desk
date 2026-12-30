"""One battery on the power exchange and the reserve markets at once. Rules, assumptions and results: PLAN-EXCHANGE.md.

The auctions close one after another, so each choice uses only what is known by then (Finnish time, the day before):
  08:30  aFRR capacity      13:00  day-ahead energy      18:30  FCR, with the day-ahead result already known
"""
from dataclasses import dataclass
import numpy as np
from numba import njit
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from battery import Battery

@dataclass(frozen=True)
class Rules:
    drift: float = .3          # ASSUMED spare energy per MW of FCR-N, MWh, on top of what Fingrid asks for
    trade: float = 2.          # EUR per MWh sold, for the choice only: grid fees both ways and exchange fees
    refill: float = .25        # ASSUMED power kept free beside each MW of aFRR, to refill after a call
    ahead: int = 12            # hours of the next day in the plan, so the evening does not empty the battery for nothing

def bids(b, soc, day_ahead, fcr, cost, afrr=None, sold=None, markets=("da", "fcr", "afrr"), r=Rules()):
    """Best schedule for forecasts: day_ahead per quarter, fcr (hours x 3), afrr (hours x 2).

    Returns net sales to the exchange in MW per quarter, aFRR MW per hour and the planned charge. sold fixes the aFRR part."""
    H = len(fcr); Q = 4 * H; eta = b.efficiency ** .5; h = np.arange(Q) // 4; q = np.arange(Q)
    S, B, C, N, U, D, X, Y = (k for k in np.cumsum([0, Q, Q, Q, H, H, H, H])); n = Y + H
    c = np.zeros(n); c[S:B] = -(day_ahead - b.wear - r.trade) / 4; c[B:C] = day_ahead / 4
    c[N:U] = -(fcr[:, 0] - cost); c[U:D] = -fcr[:, 1]; c[D:X] = -fcr[:, 2]
    if afrr is not None: c[X:Y] = -afrr[:, 0]; c[Y:n] = -afrr[:, 1]
    hi = np.full(n, float(b.power)); hi[C:N] = b.energy; lo = np.zeros(n); whole = np.zeros(n)
    if "da" not in markets: hi[S:C] = 0
    if "fcr" not in markets: hi[N:X] = 0
    if sold is not None: lo[X:n] = hi[X:n] = np.asarray(sold, float).T.ravel()
    elif "afrr" not in markets or afrr is None: hi[X:n] = 0
    else: whole[X:n] = 1
    lo[C + Q - 1] = hi[C + Q - 1] = b.energy / 2
    R, K, V, L, T = [], [], [], [], []; m = 0
    def rows(parts, low, top):
        nonlocal m
        for col, v in parts:
            v = np.broadcast_to(v, (len(col),)); ok = col >= 0; R.append(m + np.flatnonzero(ok)); K.append(col[ok]); V.append(v[ok])
        k = len(parts[0][0]); L.append(np.broadcast_to(low, (k,))); T.append(np.broadcast_to(top, (k,))); m += k
    before = np.r_[-1, C + q[:-1]]; first = np.r_[soc, np.zeros(Q - 1)]
    rows([(C + q, 1), (before, -1), (S + q, 1 / eta / 4), (B + q, -eta / 4)], first, first)
    rows([(S + q, 1), (B + q, -1), (N + h, 1.34), (U + h, 1), (D + h, .2), (X + h, 1), (Y + h, r.refill)], -np.inf, b.power)
    rows([(S + q, -1), (B + q, 1), (N + h, 1.34), (D + h, 1), (U + h, .2), (Y + h, 1), (X + h, r.refill)], -np.inf, b.power)
    for col in (C + q, np.r_[C + q[:-1]]):                # reserves need their energy at both ends of every quarter
        hh = h if len(col) == Q else h[1:]
        rows([(col, 1), (N + hh, -1 - r.drift), (U + hh, -1 / 3), (X + hh, -1 / eta)], 0, np.inf)
        rows([(col, 1), (N + hh, 1 + r.drift), (D + hh, 1 / 3), (Y + hh, eta)], -np.inf, b.energy)
    A = coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(K))), (m, n)).tocsr()
    z = milp(c, integrality=whole, bounds=Bounds(lo, hi), constraints=LinearConstraint(A, np.concatenate(L), np.concatenate(T)),
             options=dict(mip_rel_gap=.01, time_limit=1.5))
    if z.x is None: raise RuntimeError(z.message)
    x = np.round(z.x[S:B] - z.x[B:C], 1) + 0.
    return x, np.round(z.x[X:n]).reshape(2, H).T, path(b, soc, x)

def path(b, soc, x):
    """Charge after every quarter if the battery only follows its exchange sales."""
    eta = b.efficiency ** .5; e = soc + np.cumsum(np.where(x > 0, -x / eta, -x * eta)) / 4
    return np.clip(e, 0, b.energy)

def mixes(b, step=None):
    """FCR mixes to choose from: FCR-N in 0.1 MW steps, FCR-D at least 1 MW."""
    k = step or max(.1, b.power / 50); t = np.round(np.arange(0, round(b.power / k) + 1) * k, 3)
    n, u, d = (x.ravel() for x in np.meshgrid(t, t, t, indexing="ij"))
    ok = ((u == 0) | (u >= 1)) & ((d == 0) | (d >= 1)) & (1.34 * n + u + .2 * d <= b.power + 1e-9) & (1.34 * n + d + .2 * u <= b.power + 1e-9)
    return np.column_stack([n, u, d])[ok]

def evening(b, soc, x, plan, afrr, fcr, cost, grid, r=Rules()):
    """FCR for each hour beside the exchange sales and aFRR that are already fixed."""
    eta = b.efficiency ** .5; H = len(fcr); e = np.r_[soc, plan]; out = np.zeros((H, 3)); n, u, d = grid.T
    up, dn = 1.34 * n + u + .2 * d, 1.34 * n + d + .2 * u; need, room = (1 + r.drift) * n + u / 3, (1 + r.drift) * n + d / 3
    for h in range(H):
        s = x[4 * h:4 * h + 4]; c = e[4 * h:4 * h + 5]; a, z = afrr[h]
        ok = (up + a + r.refill * z + s.max() <= b.power + 1e-6) & (dn + z + r.refill * a - s.min() <= b.power + 1e-6)
        ok &= (need + a / eta <= c.min() + 1e-6) & (room + z * eta <= b.energy - c.max() + 1e-6)
        v = n * (fcr[h, 0] - cost[h]) + u * fcr[h, 1] + d * fcr[h, 2]
        out[h] = grid[np.where(ok, v, -1e9).argmax()] if ok.any() else 0
    return out

NAMES = ["day-ahead", "fcr", "afrr", "sanction", "balancing", "wear", "mwh", "charge", "missed", "in_mwh"]

@njit(cache=True)
def run(P, E, eta, wear, soc, x, plan, mix, afrr, price, da, imb, nu, nd, uu, dd, guard=100., seen=5):
    """What happened, per quarter. mix, afrr, price per quarter; da and imb in EUR per MWh.

    Energy sold on the exchange is paid at its price. Whatever the battery then does differently is settled at the imbalance
    price: FCR calls, refilling towards the plan, and energy it could not deliver. aFRR is offered at the price cap, so it earns
    the capacity fee and is counted as never called."""
    N = len(x); out = np.zeros((N, 10)); band = .1 * E
    for j in range(N):
        n, u, d = mix[j]; s = max(x[j], 0.) / 4; b = max(-x[j], 0.) / 4; last = imb[j - seen] if j >= seen else 0.
        fu = n * nu[j] + u * uu[j]; fd = n * nd[j] + d * dd[j]
        p = min((.34 * n + .2 * (u + d) / 2) or .2 * P, max(0., P - abs(x[j]) - (n + max(u, d) if n + u + d > 0 else 0.))) / 4
        fill = p if soc < plan[j] - band and last < guard else 0.; drop = p if soc > plan[j] + band and last > -guard else 0.
        o, i = s + fu + drop, b + fd + fill
        a = min(1., (soc + i * eta) * eta / o) if o > 0 else 1.
        z = soc - o * a / eta; c = min(1., (E - z) / (i * eta)) if i > 0 else 1.
        soc = min(E, max(0., z + i * c * eta)); fee = (n * price[j, 0] + u * price[j, 1] + d * price[j, 2]) / 4
        cap = (afrr[j, 0] * price[j, 3] + afrr[j, 1] * price[j, 4]) / 4
        short = afrr[j, 0] > 0 and soc * eta < afrr[j, 0] * .5 or afrr[j, 1] > 0 and (E - soc) / eta < afrr[j, 1] * .5
        miss = min(a, c) < 1 - 1e-9 and n + u + d > 0
        gap = o * a - i * c - x[j] / 4                     # delivered beyond the sales: positive is paid at the imbalance price
        late = ((1 - a) * s + (1 - c) * b) * 5.            # ASSUMED extra cost of missing the exchange plan, EUR per MWh
        out[j] = da[j] * x[j] / 4, fee, cap, -4 * (fee * miss + cap * short), imb[j] * gap - late, -wear * o * a, o * a, soc, 1. if miss or short else 0., i * c
    return out
