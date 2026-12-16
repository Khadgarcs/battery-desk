"""Train PPO to 30.6.2025 and judge it on the second half of 2025."""
import pickle, sys, time
from lab_afrr import A, Z, load, result, rows, show
import numpy as np, torch
from rl import Market, trade, train
name, seeds = sys.argv[1], int(sys.argv[2]); kw = eval("dict(" + ",".join(sys.argv[3:]) + ")")
d, ev = load(); P = pickle.load(open(name, "rb")); mk = Market(d, *P); S = 96 * 365 / 5
tr, va = rows(d, A, "2025-06-30"), rows(d, "2025-07-01", Z)
base = {k: trade(mk, [], r.start, r.stop - 4).mean() * S for k, r in (("train", tr), ("check", va))}; print("planner", base, flush=True)
nets = []; t0 = time.time()
for s in range(seeds):
    log = lambda u, n, r: print(kw, "seed", s, "update", u, "gain per quarter", round(r, 3), "check EUR/MW/yr vs planner", round(trade(mk, [n], va.start, va.stop - 4).mean() * S - base["check"]), round(time.time() - t0), "s", flush=True)
    nets.append(train(mk, tr.start, tr.stop, seed=s, log=(50, log), **kw))
print("ALL SEEDS check", round(trade(mk, nets, va.start, va.stop - 4).mean() * S - base["check"]), "train", round(trade(mk, nets, tr.start, tr.stop - 4).mean() * S - base["train"])); print("RL DONE", flush=True)
