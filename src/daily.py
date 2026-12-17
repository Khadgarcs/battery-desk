"""Run by .github/workflows/daily.yml. It trains models, so it needs a few processor cores.

decide: fix tomorrow's bids before the 18:30 deadline.  score: grade finished days.
rehearse: the same work as decide at any hour, but nothing is saved."""
import datetime as dt, hashlib, json, os, pathlib, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from backtest import fit_predict, running_cost
from battery import Battery, choose, portfolios, simulate
from data import MORNING, PRODUCTS, features, frequency, more_features, table
from download import DATASETS, update
from model import version2
REC = pathlib.Path(__file__).resolve().parents[1] / "record"
INPUTS = ["wind_fc", "demand_fc", "solar_fc"] + MORNING

def clock():
    return dt.datetime.now(ZoneInfo("Europe/Helsinki"))

def in_time(day):
    now = clock()
    if now.date() != (day - pd.Timedelta(days=1)).date() or (now.hour, now.minute) >= (18, 30):
        raise SystemExit("too late: the market closed at 18:30")
    return now

def not_yet(why, hour):
    """Data still missing. The next hourly try may find it, so this is an error only in the last 90 minutes."""
    now = clock(); left = hour * 60 + 30 - now.hour * 60 - now.minute
    print("not yet:", why)
    raise SystemExit(0 if os.environ.get("HOURLY") and left > 90 else 1)

def decide(save=True):
    day = pd.Timestamp(clock().date()) + pd.Timedelta(days=1)
    path = REC / f"{day.date()}.json"
    if save and path.exists():
        print(f"{path.name} already exists; decisions are never changed"); return
    if save:
        in_time(day)
    for ds in DATASETS:
        update(ds)
    t = table(); rows = (t.day == day).to_numpy()
    if save and t.loc[rows, PRODUCTS].notna().any().any():
        raise SystemExit("prices for that day are already known")
    hours = len(pd.date_range(day, day + pd.Timedelta(days=1), freq="h", tz="Europe/Paris", inclusive="left"))
    if rows.sum() != hours or t.loc[rows & (t.hod < 23).to_numpy(), INPUTS].isna().any().any():
        not_yet("tomorrow's inputs are not complete", 18)
    X = features(t); b = Battery(); grid = portfolios(b)
    cost_all = running_cost(t, b, frequency(t)); cost = cost_all[rows]
    fc = {"version 2": version2(t, X, more_features(t), cost_all, (day, day))[0],
          "machine learning": fit_predict(t, X, day, rows),
          "yesterday": X.loc[rows, [f"{p}_lag1" for p in PRODUCTS]],
          "week average": X.loc[rows, [f"{p}_avg7h" for p in PRODUCTS]]}
    if any(v.isna().any().any() for v in fc.values()):
        raise SystemExit("a forecast is incomplete")
    now = in_time(day) if save else clock()   # training takes a while, so check the deadline again
    doc = {"delivery_day": str(day.date()), "decided_at": now.isoformat(timespec="seconds"),
           "code": os.environ.get("GITHUB_SHA"), "run": os.environ.get("RUN_URL"),
           "battery": b.__dict__, "hours_utc": [h.isoformat() for h in t.index[rows]],
           "products": PRODUCTS, "fcr_n_running_cost": round(float(cost[0]), 3),
           "inputs": t.loc[rows, INPUTS].round(2).astype(object).where(lambda d: d.notna(), None).to_dict("list"),
           "strategies": {k: {"forecast": v.to_numpy().round(2).tolist(),
                              "bids_mw": choose(v.to_numpy(), cost, grid).tolist()} for k, v in fc.items()}}
    doc["strategies"]["always FCR-N"] = {"bids_mw": [[float(grid[:, 0].max()), 0.0, 0.0]] * hours}
    if not save:
        for k, v in doc["strategies"].items():
            print(k, "mean forecast", np.mean(v["forecast"], 0).round(2) if "forecast" in v else "-",
                  "mean bid MW", np.mean(v["bids_mw"], 0).round(2))
        print("rehearsal only, nothing saved"); return
    REC.mkdir(exist_ok=True)
    text = json.dumps(doc, indent=1)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(path, "sha256", hashlib.sha256(text.encode()).hexdigest())

def score():
    for ds in (317, 318, 283, 319, 177):
        update(ds)
    t = table(); h, dth, f = frequency(t); b = Battery(); grid = portfolios(b)
    for path in sorted(REC.glob("????-??-??.json")):
        out = path.with_name(path.stem + ".score.json")
        if out.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        rows = np.flatnonzero((t.day == pd.Timestamp(doc["delivery_day"])).to_numpy())
        if not len(rows):
            print(path.stem, "not finished yet"); continue
        act, imb = t[PRODUCTS].to_numpy()[rows], t.imbalance.to_numpy()[rows]
        s = (h >= rows[0]) & (h <= rows[-1])
        if np.isnan(act).any() or np.isnan(imb).any() or dth[s].sum() < .95 * len(rows):
            print(path.stem, "not finished yet"); continue
        plans = {k: np.array(v["bids_mw"]) for k, v in doc["strategies"].items()}
        plans["perfect hindsight"] = choose(act, doc["fcr_n_running_cost"], grid)
        res = {}
        for k, p in plans.items():
            o = simulate(b, p, act, imb, h[s] - rows[0], dth[s], f[s]).sum(0)
            res[k] = dict(zip(("capacity", "sanction", "energy", "wear"), o[:4].round(2).tolist()), net=round(float(o[:4].sum()), 2))
        out.write_text(json.dumps({"delivery_day": doc["delivery_day"], "prices": act.tolist(), "result_eur": res}, indent=1), encoding="utf-8", newline="\n")
        print(path.stem, {k: v["net"] for k, v in res.items()})
    overview()

def overview():
    """record/README.md: every scored day, good or bad, and the days with no decision."""
    net = {p.name[:10]: {k: v["net"] for k, v in json.loads(p.read_text(encoding="utf-8"))["result_eur"].items()}
           for p in sorted(REC.glob("*.score.json"))}
    if not net:
        return
    names = ["version 2", "machine learning", "week average", "yesterday", "always FCR-N", "perfect hindsight"]
    made = {p.stem for p in REC.glob("????-??-??.json")}
    out = ["# Results", "", "Net EUR per day for the whole 5 MW battery, after sanctions, energy and wear. Simulated, no real money.",
           "\"Machine learning\" is version 1.", "", "| Day | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for d in pd.date_range(min(made), max(net)).strftime("%Y-%m-%d")[::-1]:
        out.append(f"| {d} | " + (" | ".join(f"{net[d][k]:,.0f}" if k in net[d] else "-" for k in names) if d in net
                   else ("not scored yet" if d in made else "no decision was made") + " |" * (len(names) - 1)) + " |")
    (REC / "README.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")

if __name__ == "__main__":
    {"decide": decide, "score": score, "rehearse": lambda: decide(save=False)}[sys.argv[1]]()
