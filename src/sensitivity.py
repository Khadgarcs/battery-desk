"""How much do the assumed wear cost and battery size change the answer?"""
import sys
from battery import Battery
from backtest import run
CASES = {"wear 0": Battery(wear=0), "wear 40": Battery(wear=40), "1 hour battery": Battery(energy=5.0)}
_, res, _, _ = run(CASES[sys.argv[1]], start="2025-01-01")
for k, r in res.items():
    g = r.groupby(r.day.dt.year).net.mean() * 8760 / 5
    print(sys.argv[1], "|", k, "|", g.round(0).to_dict(), flush=True)
