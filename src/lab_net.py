"""Neural network experiments, 2023-2024 only."""
from data import RAW
import sys, time
from lab import DEV, JOBS, OUT, Judge, unpack
from net import forecast_net

if __name__ == "__main__":
    t, old, new, cost = unpack(RAW.parent / "dev.npz"); j = Judge(t, DEV, cost)
    runs = {"net price only": (new, dict(profit=0.)), "net profit 0.7": (new, {}),
                          "net profit 0.95": (new, dict(profit=.95)), "net long memory": (new, dict(half=1000)),
                          "net old features": (old, {})}
    for name in sys.argv[1:] or runs:
        (X, kw), t0 = runs[name], time.time()
        f = forecast_net(t, X, cost, DEV, jobs=JOBS, seeds=2, **kw)
        f.to_pickle(OUT / (name.replace(" ", "_") + ".pkl")); j.show(name, f); print(round(time.time() - t0), 's', flush=True)
