"""Do combinations beat the best single model? 2023-2024 only."""
import numpy as np, pandas as pd
from data import PRODUCTS, RAW
from lab import DEV, OUT, Judge, unpack
t, old, new, cost = unpack(RAW.parent / "dev.npz"); j = Judge(t, DEV, cost)
F = {}
for f in ("nets", "trees"):
    d = pd.read_csv(OUT / f"{f}.csv", header=[0, 1], index_col=0); d.index = pd.to_datetime(d.index, utc=True).as_unit("s")
    F |= {k: d[k][PRODUCTS] for k in d.columns.levels[0]}
F["week"] = old[[f"{p}_avg7h" for p in PRODUCTS]].set_axis(PRODUCTS, axis=1)
F["yesterday"] = old[[f"{p}_lag1" for p in PRODUCTS]].set_axis(PRODUCTS, axis=1)
def mix(**w):
    return sum(F[k] * v for k, v in w.items()) / sum(w.values())
if __name__ == "__main__":
    trees = [k for k in F if k.startswith(("new_small", "old_small"))]; print(trees)
    allt = mix(**{k: 1 for k in trees}); F["trees"] = allt
    j.show("average of small trees", allt)
    ex = [k for k in F if "extra" in k]
    for k in ex: j.show(k, F[k])
    if ex: F["extra"] = mix(**{k: 1 for k in ex}); j.show("small + extra trees", mix(trees=1, extra=1))
    for k in ("net_price_only", "net_profit_0.95", "week", "yesterday"):
        for w in (.25, .5): j.show(f"trees + {w} {k}", mix(**{"trees": 1 - w, k: w}))
    if ex: j.show("trees+extra+net", mix(trees=1, extra=1, net_price_only=1))
