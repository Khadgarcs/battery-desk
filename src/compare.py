"""Is the lead of one strategy over another bigger than luck? Two-week block bootstrap."""
import numpy as np, pandas as pd
from data import RAW
r = pd.read_pickle(RAW.parent / "backtest.pkl")
daily = r.groupby(["strategy", "day"]).net.sum().unstack(0)
rng = np.random.default_rng(0)
for lo in ("2023-01-01", "2025-01-01", "2026-01-01"):
    d = daily[lo:]
    for base in ("yesterday", "week average", "always FCR-N"):
        x = (d["machine learning"] - d[base]).to_numpy(); n, L = len(x), 14
        s = rng.integers(0, n - L, (5000, n // L + 1))
        m = x[(s[..., None] + np.arange(L)).reshape(5000, -1)].mean(1)
        print(f"since {lo}: ML minus {base}: {x.mean():.1f} EUR/day, 95% {np.percentile(m, 2.5):.1f} to {np.percentile(m, 97.5):.1f}, better on {np.mean(x > 0):.0%}, equal {np.mean(x == 0):.0%}")
