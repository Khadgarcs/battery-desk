"""The single 2026 run. The recipe is in PLAN-AFRR.md and was fixed first."""
import pickle, sys
from lab_afrr import A, Z, best_possible, fcr_only, fixed, load, plan_all, result, rows, show
import numpy as np, pandas as pd
from energy import WEAR
TEST = ("2026-01-01", "2026-12-14")

if __name__ == "__main__":
    d, ev = load(TEST[1]); r = rows(d, *TEST); S = 96 * 365 / 5; kw = dict(days=28, half=14, evening=ev)
    if WEAR != 20:
        show(f"planner, wear {WEAR:.0f}", result(d, *TEST, *plan_all(d, *TEST, **kw))); show(f"FCR only, wear {WEAR:.0f}", result(d, *TEST, *fcr_only(d, ev))); sys.exit()
    P = plan_all(d, A, TEST[1], **kw); X = {"FCR only": result(d, *TEST, *fcr_only(d, ev)), "fixed rule": result(d, *TEST, *fixed(d, 30, 30, 4, 2)), "planner": result(d, *TEST, *P)}
    for k, x in X.items(): show(k, x)
    H = best_possible(d, *TEST) / (r.stop - r.start) * S; print("hindsight", round(H), flush=True)
    D = pd.DataFrame({k: x.groupby("day").net.sum() for k, x in X.items()}); D.to_csv("test_2026_daily.csv"); pickle.dump((X, P), open("test_2026.pkl", "wb"))
    for share in (.1, 1.):
        e = dict(d); e["F"] = tuple(x * (share / .25) if i in (4, 5) else x for i, x in enumerate(d["F"])); e.pop("slots", None)
        show(f"planner, {share:.0%} of volume", result(e, *TEST, *plan_all(e, *TEST, **kw)))
    from rl import Market, trade, train
    mk = Market(d, *P); tr = rows(d, A, Z); nets = [train(mk, tr.start, tr.stop, seed=s, updates=50, drop=.3) for s in range(4)]
    end = len(d["day"]) - 4; n = end - r.start; a = trade(mk, nets, r.start, end); b = trade(mk, [], r.start, end)
    D["learning"] = D.planner + pd.Series(a - b).groupby(d["day"][r.start:end]).sum().reindex(D.index).fillna(0)
    print("learning minus planner, EUR/MW/yr", round(float((a - b).mean() * S)), "one seed at a time", [round(float((trade(mk, [x], r.start, end) - b).mean() * S)) for x in nets], flush=True)
    D.to_csv("test_2026_daily.csv"); print((D.mean() * 365 / 5).round(0).to_dict())
    rng = np.random.default_rng(0)
    for x, y in (("planner", "FCR only"), ("planner", "fixed rule"), ("fixed rule", "FCR only"), ("learning", "planner")):
        v = (D[x] - D[y]).to_numpy(); i = rng.integers(0, len(v) - 13, (10000, len(v) // 14 + 1))
        m = v[(i[..., None] + np.arange(14)).reshape(10000, -1)].mean(1)
        print(f"{x} minus {y}: {v.mean():.0f} EUR a day, 95% {np.percentile(m, 2.5):.0f} to {np.percentile(m, 97.5):.0f}, better on {(v > 0).mean():.0%} of days")
    print("TEST DONE", flush=True)
