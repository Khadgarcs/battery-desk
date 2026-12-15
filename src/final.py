"""Version 2 against the rest on 2025-2026, with uncertainty and the full battery simulation."""
import numpy as np, pandas as pd
from battery import Battery, choose, portfolios, simulate
from data import PRODUCTS, RAW, frequency, table
from lab import Judge, OUT, unpack
SPAN = ("2025-01-01", "2026-12-14")
t, _, _, cost = unpack(RAW.parent / "test.npz"); j = Judge(t, SPAN, cost)
d = pd.read_csv(OUT / "test.csv", header=[0, 1], index_col=0); d.index = pd.to_datetime(d.index, utc=True).as_unit("s")
F = {k: d[k][PRODUCTS] for k in d.columns.levels[0]}; F["perfect hindsight"] = j.act
T = table(); k = np.flatnonzero(T.day.between(*SPAN).to_numpy()); lo, hi = k[0], k[-1] + 1
h, dt, f = frequency(T); s = (h >= lo) & (h < hi); imb = T.imbalance.ffill().to_numpy()[lo:hi]
b = Battery(); g = portfolios(b); net = {}
for name, v in F.items():
    o = simulate(b, choose(v.to_numpy(), j.cost.to_numpy(), g), j.act.to_numpy(), imb, h[s] - lo, dt[s], f[s])
    net[name] = pd.Series(o[:, :4].sum(1), T.day.to_numpy()[lo:hi]).groupby(level=0).sum()
N = pd.DataFrame(net); y = N.index.year
print("EUR per MW, annualised\n", (N.groupby(y).mean() * 365 / 5).round(0).to_string())
print("share of hindsight\n", N.groupby(y).sum().div(N.groupby(y)["perfect hindsight"].sum(), axis=0).round(4).to_string())
print("whole test", (N.sum() / N["perfect hindsight"].sum()).round(4).to_dict())
rng = np.random.default_rng(0)
for a, c in (("version 2", "version 1"), ("version 2", "week average"), ("version 2", "yesterday"), ("version 2", "v2 trees only")):
    for lab, q in (("2025-26", N), ("2026", N[y == 2026])):
        x = (q[a] - q[c]).to_numpy(); n = len(x); i = rng.integers(0, n - 13, (10000, n // 14 + 1))
        m = x[(i[..., None] + np.arange(14)).reshape(10000, -1)].mean(1)
        print(f"{a} minus {c} {lab}: {x.mean():.1f} EUR/day, 95% {np.percentile(m, 2.5):.1f} to {np.percentile(m, 97.5):.1f}")
