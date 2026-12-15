"""The battery, the reserve rules it must follow, and what it earns.

Rules: Nordic technical requirements for FCR v1.1 (limited-energy units) and
Fingrid's FCR terms valid from 30.9.2026. Assumptions of ours are marked ASSUMED.
"""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Battery:
    power: float = 5.0        # MW
    energy: float = 10.0      # MWh
    efficiency: float = 0.88  # ASSUMED round trip
    wear: float = 20.0        # ASSUMED EUR per MWh discharged
    low: float = 0.40         # ASSUMED: start recharging below this share of full
    high: float = 0.60        # ASSUMED: start discharging above this share

def portfolios(b: Battery):
    """Every allowed mix of (FCR-N, FCR-D up, FCR-D down) in 0.1 MW steps."""
    t = np.arange(0, round(b.power * 10) + 1) / 10
    n, u, d = (x.ravel() for x in np.meshgrid(t, t, t, indexing="ij"))
    eps = 1e-9
    ok = ((u == 0) | (u >= 1 - eps)) & ((d == 0) | (d >= 1 - eps))   # FCR-D minimum bid 1 MW
    ok &= 1.34 * n + u + 0.2 * d <= b.power + eps                    # upward power
    ok &= 1.34 * n + d + 0.2 * u <= b.power + eps                    # downward power
    ok &= n + u / 3 <= b.low * b.energy + eps                        # stored energy needed
    ok &= n + d / 3 <= (1 - b.high) * b.energy + eps                 # empty room needed
    return np.column_stack([n, u, d])[ok]

def choose(prices, cost_n, grid):
    """Best mix per hour for the given (hours x 3) prices, net of FCR-N running cost."""
    value = np.asarray(prices, float) - np.array([cost_n, 0.0, 0.0]) if np.isscalar(cost_n) else \
        np.asarray(prices, float) - np.column_stack([cost_n, np.zeros(len(cost_n)), np.zeros(len(cost_n))])
    return grid[(value @ grid.T).argmax(axis=1)]

def activation(f, n, u, d):
    """Power asked for at frequency f, positive when the battery discharges."""
    return (n * min(1, max(-1, (50 - f) / .1)) + u * min(1, max(0, (49.9 - f) / .4))
            - d * min(1, max(0, (f - 50.1) / .4)))

def simulate(b, plan, prices, imbalance, hour, hours_len, freq):
    """Run the plan against measured frequency.

    plan, prices: (H x 3); imbalance: (H,); hour[i] is the hour of sample i,
    hours_len[i] how long it lasts (h). Returns one row per hour:
    capacity income, sanctions, energy income, wear, MWh discharged, end charge.
    """
    H = len(plan)
    out = np.zeros((H, 6))
    soc, eta = b.energy / 2, b.efficiency ** .5
    lo, hi = b.low * b.energy, b.high * b.energy
    P, PR, IM = plan.tolist(), prices.tolist(), imbalance.tolist()
    energy, dis, miss = [0.0] * H, [0.0] * H, [0.0] * H
    end = [0.0] * H
    for h, dt, f in zip(hour.tolist(), hours_len.tolist(), freq.tolist()):
        n, u, d = P[h]
        want = activation(f, n, u, d)
        if soc < lo:
            fix = -(.34 * n + .2 * u) or -.2 * b.power
        elif soc > hi:
            fix = (.34 * n + .2 * d) or .2 * b.power
        else:
            fix = 0.0
        p = max(-b.power, min(b.power, want + fix))
        if p >= 0:
            e = min(p * dt, soc * eta); soc -= e / eta; dis[h] += e
        else:
            e = -min(-p * dt, (b.energy - soc) / eta); soc -= e * eta
        if abs(p * dt) - abs(e) > 1e-9:
            miss[h] += dt            # ran empty or full
        energy[h] += e; end[h] = soc
    cap = (plan * prices).sum(axis=1)
    out[:, 0] = cap
    out[:, 1] = -(1 + 3) * cap * np.minimum(1, miss)  # lost fee plus sanction of 3x the price
    out[:, 2] = np.array(energy) * imbalance
    out[:, 3] = -b.wear * np.array(dis)
    out[:, 4] = dis
    out[:, 5] = end
    return out
