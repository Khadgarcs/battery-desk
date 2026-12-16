"""Planner 2 at several margins over 8/2024 to 12/2026. 2026 is development data here: its one clean test is already used."""
import pathlib, pickle, time
from lab_afrr import *
from desk2 import plan2
A, Z = "2024-08-01", "2026-12-14"

def part(d, a, b, kw):
    r = rows(d, a, b); return r, tuple(x[r].astype(np.float32 if i == 0 else np.int8) for i, x in enumerate(plan2(d, a, b, **kw)))

if __name__ == "__main__":
    d, ev = load(Z); d.pop("slots", None); t0 = time.time(); days = pd.date_range(A, Z); parts = np.array_split(days, len(days) // 12)
    pickle.dump(result(d, A, Z, *fcr_only(d, ev)), open("m_fcr.pkl", "wb"))
    runs = {f"h{h}": dict(hair=float(h)) for h in (0, 8, 4, 14)} | {"simple": dict(levels=1, pool=0), "simple8": dict(levels=1, pool=0, hair=8.)}
    for name, kw in runs.items():
        if pathlib.Path(f"m_{name}.pkl").exists(): continue
        R = Parallel(-1)(delayed(part)(d, p[0], p[-1], dict(evening=ev, **kw)) for p in parts); n = len(d["day"])
        P = [np.zeros((n, 6)), np.zeros((n, 41), np.int64), np.zeros((n, 41), np.int64)]
        for r, res in R:
            for o, x in zip(P, res): o[r] = x
        x = result(d, A, Z, *P); pickle.dump((x, [P[0].astype(np.float32), P[1].astype(np.int8), P[2].astype(np.int8)]), open(f"m_{name}.pkl", "wb"))
        show(name, x); print("  2024-25", round(x[x.day < "2026"].net.mean() * 7008), "2026", round(x[x.day >= "2026"].net.mean() * 7008), round(time.time() - t0), "s", flush=True)
    print("ALL DONE", flush=True)
