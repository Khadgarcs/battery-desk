"""The version 2 forecast, fixed on 15.12.2026 from 2023-2024 results, before any 2025-2026 run.

75%: average of five tree models with many small trees, refitted every 7 days.
25%: a small transformer trained on price errors, 2 seeds, refitted every 28 days.
"""
from data import PRODUCTS, RAW
from lab import JOBS, OUT, Judge, forecast, unpack
from net import forecast_net

def version2(t, old, new, cost, span):
    s = dict(kind="small")
    trees = [forecast(t, X, span, **s, **kw) for X, kw in
             ((old, {}), (new, {}), (new, dict(half=1000)), (new, dict(scale_col="fast")), (new, dict(weight=False)))]
    trees = sum(trees) / len(trees)
    net = forecast_net(t, new, cost, span, profit=0., seeds=2, jobs=min(JOBS, 3))
    return .75 * trees + .25 * net, trees, net

if __name__ == "__main__":
    import pandas as pd
    TEST = ("2025-01-01", "2026-12-14")
    t, old, new, cost = unpack(RAW.parent / "test.npz"); j = Judge(t, TEST, cost)
    F = {"week average": old[[f"{p}_avg7h" for p in PRODUCTS]].set_axis(PRODUCTS, axis=1),
         "yesterday": old[[f"{p}_lag1" for p in PRODUCTS]].set_axis(PRODUCTS, axis=1),
         "version 1": forecast(t, old, TEST, every=28)}
    F["version 2"], F["v2 trees only"], F["v2 net only"] = version2(t, old, new, cost, TEST)
    for k, f in F.items():
        j.show(k, f)
    pd.concat({k: f.loc[j.act.index] for k, f in F.items()}, axis=1).to_csv(OUT / "test.csv"); print("DONE", flush=True)
