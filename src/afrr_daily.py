"""The live aFRR desk (planner 2). Recipe, rules and assumptions: PLAN-AFRR.md. Paper trading only.

morning: aFRR capacity for tomorrow, before 08:30 Finnish time.
evening: the FCR mix and the energy price tables, before 18:30, with the FCR forecast that daily.py has just saved.
score:   simulate finished days.  rehearse: both decisions at any hour, nothing saved."""
import datetime as dt, hashlib, json, os, sys
import numpy as np, pandas as pd
from battery import Battery, choose, portfolios
from daily import REC, clock
from data import PRODUCTS, RAW, table
from desk2 import AF, best_possible, fixed, lean, plan2, rows, setup
from download import DATASETS, update
from energy import DN, E, SEEN, UP, simulate
from planner import G
from planner2 import G2
AFRR = REC / "afrr"
MARKET = (345, 346, 349, 350)                            # marginal prices by the minute, activated volumes
RECIPE = dict(days=28, half=14, pool=1, levels=3, memory=6, hair=8.)
NEAR = np.rint(G / G2[1] - 1e-6).astype(int)
NAMES = ["planner 2", "fixed rule", "FCR only", "perfect hindsight"]
D1 = pd.Timedelta(days=1)

def end_of(day):
    return (day + D1).tz_localize("Europe/Paris").tz_convert("UTC")

def fetch(which):
    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=45)
    for ds in which: update(ds)
    for ds in MARKET: update(ds, start)

def public_until(*ids):
    """The end of the last published value."""
    return max(pd.Timestamp(pd.read_csv(RAW / f"{i}.csv", usecols=["end"]).end.iloc[-1]) for i in ids)

def complete(day):
    """Is everything the simulator needs for this delivery day public?"""
    return min(public_until(319), public_until(349), public_until(350), public_until(345, 346)) >= end_of(day)

def world(day):
    """The tables up to and including this delivery day, also when nothing is published for it yet."""
    t = table(); hours = pd.date_range(t.index[0], end_of(day), freq="h", inclusive="left")
    t = t.reindex(hours); loc = hours.tz_convert("Europe/Paris")
    t["day"] = loc.tz_localize(None).normalize(); t["hod"], t["dow"], t["month"] = loc.hour, loc.day_of_week, loc.month
    return setup(t, start=day - 40 * D1)

def tomorrow():
    return pd.Timestamp(clock().date()) + D1

def check_clock(day, hour):
    now = clock()
    if now.date() != (day - D1).date() or (now.hour, now.minute) >= (hour, 30):
        raise SystemExit(f"too late: the deadline was {hour:02d}:30")
    return now

def save(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True); text = json.dumps(doc)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(path.name, "sha256", hashlib.sha256((text + "\n").encode()).hexdigest())

def stamp(day, now):
    return {"delivery_day": str(day.date()), "decided_at": now.isoformat(timespec="seconds"), "code": os.environ.get("GITHUB_SHA"),
            "run": os.environ.get("RUN_URL"), "recipe": RECIPE}

def plan_capacity(d, day):
    P = plan2(d, day, day, **RECIPE)[0]
    return P[rows(d, day, day)][::4, 4:]

def plan_rest(d, day, capacity, forecast):
    ev = d["fc"].copy(); ev[(d["t"].day == day).to_numpy()] = forecast; keep = {}
    plan2(d, day, day, evening=ev, capacity=capacity, keep=keep, **RECIPE)
    return dict(columns=["afrr_mw", "fcr_n", "fcr_d_up", "fcr_d_down", "afrr_up_sold", "afrr_down_sold"], plan=keep["mix"].round(1).tolist(),
                lean_limits=keep["cut"].round(2).tolist(), charge_mwh=G2.tolist(), sell_above=UP[keep["ku"]].tolist(), buy_below=DN[keep["kd"]].tolist())

def morning():
    day = tomorrow(); path = AFRR / f"{day.date()}.capacity.json"
    if path.exists(): print(path.name, "already exists; decisions are never changed"); return
    check_clock(day, 8); fetch(DATASETS)
    if not complete(day - 2 * D1): raise SystemExit("the data of two days ago is not complete yet")
    d = world(day); k = (d["t"].day == day).to_numpy()
    if d["t"].loc[k, AF].notna().any().any(): raise SystemExit("capacity prices for that day are already known")
    c = plan_capacity(d, day)
    save(path, stamp(day, check_clock(day, 8)) | {"hours_utc": [h.isoformat() for h in d["t"].index[k]], "columns": ["afrr_up_mw", "afrr_down_mw"],
         "capacity": c.tolist(), "expected_price": d["capfc"][k].round(2).tolist()})

def evening():
    day = tomorrow(); path = AFRR / f"{day.date()}.json"; first = AFRR / f"{day.date()}.capacity.json"; fcr = REC / f"{day.date()}.json"
    if path.exists(): print(path.name, "already exists; decisions are never changed"); return
    if not first.exists(): print("no morning decision, so no aFRR desk for", day.date()); return
    if not fcr.exists(): raise SystemExit("the FCR forecast is not saved yet")
    check_clock(day, 18); fetch([319, 51, 52])
    d = world(day); k = (d["t"].day == day).to_numpy()
    if d["t"].loc[k, AF].isna().any().any(): raise SystemExit("the result of the aFRR capacity auction is not public yet")
    f = np.array(json.loads(fcr.read_text(encoding="utf-8"))["strategies"]["version 2"]["forecast"])
    doc = plan_rest(d, day, json.loads(first.read_text(encoding="utf-8"))["capacity"], f)
    save(path, stamp(day, check_clock(day, 18)) | doc)

def tables(doc, L):
    """Plan and price steps per quarter; L: the lean at the start of each hour."""
    step = lambda grid, x: np.abs(np.asarray(x)[..., None] - grid).argmin(-1)
    z = np.searchsorted(doc["lean_limits"], L); h = np.arange(len(L))
    return [np.array(doc["plan"]).repeat(4, 0), step(UP, doc["sell_above"])[h, z][:, NEAR].repeat(4, 0), step(DN, doc["buy_below"])[h, z][:, NEAR].repeat(4, 0)]

def grade(d, day, doc, fcr_bids, charge):
    """Net EUR of each strategy on one day, each with its own charge carried over from the day before."""
    r = rows(d, day, day); n = r.stop - r.start; F = tuple(x[r] for x in d["F"]); past = d["F"][6][r.start - SEEN:r.start]; out = {}
    alone = fixed(dict(day=np.zeros(n)), m=0); alone[0][:, 1:4] = np.repeat(fcr_bids, 4, 0)
    for name, p in {"planner 2": tables(doc, lean(d)[r][::4]), "fixed rule": fixed(dict(day=np.zeros(n)), 30, 30, 4, 2), "FCR only": alone}.items():
        o = simulate(*p, G, d["price"][r], F, charge.get(name, E / 2), 2, past); s = o.sum(0)
        out[name] = dict(zip(("fcr", "afrr", "sanction", "energy", "wear", "mwh_out"), s[:6].round(2).tolist()), net=round(float(s[:5].sum()), 2), end_charge=round(float(o[-1, 6]), 4))
    out["perfect hindsight"] = dict(net=round(best_possible(d, day, day), 2))
    return out

def score():
    todo = [p for p in sorted(AFRR.glob("????-??-??.json")) if not p.with_name(p.stem + ".score.json").exists()]
    if todo: fetch([317, 318, 283, 319, 177, 51, 52])
    for p in todo:
        day = pd.Timestamp(p.stem)
        if not complete(day): print(p.stem, "not finished yet"); continue
        d = world(day); k = (d["t"].day == day).to_numpy()
        seen = public_until(177) >= end_of(day) and np.isfinite(d["cost"][k]).all()
        if d["t"].loc[k, PRODUCTS + AF].isna().any().any() or not seen: print(p.stem, "not finished yet"); continue
        before = AFRR / f"{(day - D1).date()}.score.json"
        charge = {a: b["end_charge"] for a, b in json.loads(before.read_text(encoding="utf-8"))["result_eur"].items() if "end_charge" in b} if before.exists() else {}
        bids = json.loads((REC / p.name).read_text(encoding="utf-8"))["strategies"]["version 2"]["bids_mw"]
        res = grade(d, day, json.loads(p.read_text(encoding="utf-8")), bids, charge)
        save(p.with_name(p.stem + ".score.json"), {"delivery_day": p.stem, "start_charge": charge or "half full", "result_eur": res})
        print(p.stem, {a: b["net"] for a, b in res.items()})
    overview()

def overview():
    net = {p.name[:10]: {a: b["net"] for a, b in json.loads(p.read_text(encoding="utf-8"))["result_eur"].items()} for p in sorted(AFRR.glob("*.score.json"))}
    if not net: return
    made = {p.stem for p in AFRR.glob("????-??-??.json")}
    out = ["# Results with aFRR", "", "Net EUR per day for the whole 5 MW battery, after sanctions, energy and wear. Simulated, no real money.",
           "\"FCR only\" uses the same simulator here, so it can differ a little from `record/README.md`.", "", "| Day | " + " | ".join(NAMES) + " |", "|---" * (len(NAMES) + 1) + "|"]
    for x in pd.date_range(min(made), max(net)).strftime("%Y-%m-%d")[::-1]:
        out.append(f"| {x} | " + (" | ".join(f"{net[x][k]:,.0f}" for k in NAMES) if x in net
                   else ("not scored yet" if x in made else "no decision was made") + " |" * (len(NAMES) - 1)) + " |")
    if len(net) > 1: out.append("| Mean | " + " | ".join(f"{np.mean([v[k] for v in net.values()]):,.0f}" for k in NAMES) + " |")
    (AFRR / "README.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")

def rehearse():
    """Plans tomorrow with what is public now, then plans and grades a finished day."""
    fetch(DATASETS); day = tomorrow(); d = world(day); c = plan_capacity(d, day)
    print(day.date(), "capacity up and down, MW by hour", c.sum(1).astype(int).tolist())
    doc = plan_rest(d, day, c, d["fc"][(d["t"].day == day).to_numpy()]); print("mean plan MW", np.mean(doc["plan"], 0).round(2))
    day = pd.Timestamp(clock().date()) - 2 * D1
    if not complete(day): raise SystemExit(f"{day.date()} is not complete")
    d = world(day); k = (d["t"].day == day).to_numpy(); f = d["fc"][k]
    doc = json.loads(json.dumps(plan_rest(d, day, plan_capacity(d, day), f)))
    res = grade(d, day, doc, choose(f, d["cost"][k], portfolios(Battery())), {}); print(day.date(), {a: b["net"] for a, b in res.items()}); print("rehearsal only, nothing saved")

if __name__ == "__main__":
    {"morning": morning, "evening": evening, "score": score, "rehearse": rehearse}[sys.argv[1]]()
