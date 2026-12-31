"""Does a bigger or longer battery earn more per MW? All three markets, wind forecast. Usage: python src/lab_size.py

A big battery would fill these small reserve markets, so it may sell at most a fixed share of what Fingrid bought in the same hour
the day before. Prices do not react, which flatters the big ones."""
import os; os.environ.setdefault("OMP_NUM_THREADS", "1")
import pickle, time
import pandas as pd
from battery import Battery
from data import RAW
from lab_stack import load, many
from stack import NAMES
SIZES = [(1, 2), (2, 2), (5, 2), (10, 2), (20, 2), (50, 2), (100, 2), (5, 1), (5, 4), (50, 1), (50, 4)]

def table(R):
    out = []
    for (p, h, s), y in R.items():
        for yr, z in y.groupby(y.day.dt.year):
            k = 96 * 365 / p; out.append(dict(mw=p, hours=h, share=s, year=yr, net=round(z.net.mean() * k), gross=round((z.net - z.wear).mean() * k), cycles=round(z.mwh.mean() * 96 / p / h, 2),
                missed=round(100 * z.missed.mean(), 2), **{c: round(z[c].mean() * k) for c in NAMES[:4]}))
    return pd.DataFrame(out)

if __name__ == "__main__":
    D = load(); t = time.time()
    R = many(D, {(p, h, s): dict(b=Battery(power=float(p), energy=float(p * h)), share=s) for p, h in SIZES for s in (.2, .1) if s == .2 or p >= 10 and h == 2})
    T = table(R); T.to_csv(RAW.parent / "lab" / "size.csv", index=False); print(T.to_string(index=False)); print(round(time.time() - t), "s")
