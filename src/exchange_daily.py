"""The live desk on all three markets: aFRR capacity, day-ahead and FCR. Rules and results so far: PLAN-EXCHANGE.md. Paper trading only.

capacity: aFRR capacity for tomorrow, before 08:30 Finnish time.
power:    what to buy and sell on the exchange every quarter hour, before 13:00, with the wind forecast of 12:00.
fcr:      the FCR mix, before 18:30, with the forecast that daily.py has saved.
score:    simulate finished days.  rehearse: a finished day from start to end, nothing saved."""
import datetime as dt, hashlib, json, os, pathlib, sys, time
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
import dayahead, power_forecast
from backtest import running_cost
from battery import Battery
from data import PRODUCTS, RAW, features, frequency, lag, table
from download import update
from stack import NAMES, Rules, bids, evening, mixes, run
REC = pathlib.Path(__file__).resolve().parents[1] / "record"; OUT = REC / "exchange"
AF, D1, B, R = ["afrr_up", "afrr_down"], pd.Timedelta(days=1), Battery(), Rules()
CLOSES = {"capacity": (8, 30), "power": (13, 0), "fcr": (18, 30)}
SHOWN = ["all three markets", "FCR only", "prices known"]
read = lambda p: json.loads(p.read_text(encoding="utf-8"))

def clock():
    return dt.datetime.now(ZoneInfo("Europe/Helsinki"))

def check_clock(day, what):
    now = clock()
    if now.date() != (day - D1).date() or (now.hour, now.minute) >= CLOSES[what]:
        raise SystemExit("too late: the deadline was {:02d}:{:02d}".format(*CLOSES[what]))
    return now

def save(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True); text = json.dumps(doc) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n"); print(path.name, "sha256", hashlib.sha256(text.encode()).hexdigest())

def stamp(day, what):
    return {"delivery_day": str(day.date()), "decided_at": check_clock(day, what).isoformat(timespec="seconds"), "code": os.environ.get("GITHUB_SHA"), "run": os.environ.get("RUN_URL")}

def world(day):
    """Hourly table up to and including this delivery day, also when nothing is published for it yet."""
    t = table(); stop = (day + D1).tz_localize("Europe/Paris").tz_convert("UTC"); hours = pd.date_range(t.index[0], stop, freq="h", inclusive="left")
    t = t.reindex(hours); loc = hours.tz_convert("Europe/Paris"); t["day"] = loc.tz_localize(None).normalize(); t["hod"], t["dow"], t["month"] = loc.hour, loc.day_of_week, loc.month
    return t

def cut(day, t):
    """Everything one day needs, hour by hour."""
    k = (t.day == day).to_numpy(); recent = t[t.day >= day - 40 * D1]
    cost = pd.Series(running_cost(t, B, frequency(t)), t.index)[k].to_numpy()
    return dict(k=k, H=int(k.sum()), cost=np.maximum(cost, 0), fcr_week=features(recent).loc[t.index[k], [f"{p}_avg7h" for p in PRODUCTS]].to_numpy(),
                afrr_week=np.column_stack([pd.concat([lag(recent, c, i) for i in range(1, 8)], axis=1).mean(axis=1)[t.index[k]] for c in AF]))

def power_price(t, day, weather):
    """Our forecast per quarter hour, EUR per MWh."""
    k = (t.day == day).to_numpy(); t, X = power_forecast.inputs(t)
    return power_forecast.to_quarters(power_forecast.forecast(t, X, day, day, weather=weather)[k]).to_numpy()

def ahead(H):
    """The hours of the plan: the day itself, then its first hours again as a stand-in for the day after."""
    h = np.r_[np.arange(H), np.arange(R.ahead)]; return h, (h[:, None] * 4 + np.arange(4)).ravel()

def plan_capacity(c, soc, power):
    h, q = ahead(c["H"]); return bids(B, soc, power[q], c["fcr_week"][h], c["cost"][h], c["afrr_week"][h], r=R)[1][:c["H"]]

def plan_power(c, soc, power, sold, fcr=None):
    h, q = ahead(c["H"]); H = c["H"]; f = c["fcr_week"] if fcr is None else fcr
    x, _, plan = bids(B, soc, power[q], f[h], c["cost"][h], sold=np.vstack([sold, np.zeros((R.ahead, 2))]), r=R); return x[:4 * H], plan[:4 * H]

def plan_fcr(c, soc, x, plan, sold, forecast):
    return evening(B, soc, x, plan, sold, forecast, c["cost"], mixes(B), r=R)

def start_charge(day):
    """The charge at midnight if the plan of the day before is followed."""
    p = OUT / f"{(day - D1).date()}.power.json"; return read(p)["charge"][-1] if p.exists() else B.energy / 2

def tomorrow():
    return pd.Timestamp(clock().date()) + D1

def paths(day):
    return [OUT / f"{day.date()}{x}.json" for x in (".capacity", ".power", "")]

def fresh(path, day, what):
    if path.exists(): print(path.name, "already exists; decisions are never changed"); return False
    check_clock(day, what); return True

def capacity():
    day = tomorrow(); path = paths(day)[0]
    if not fresh(path, day, "capacity"): return
    for i in (317, 318, 283, 319, 177, 51, 52): update(i)
    dayahead.update(); t = world(day); c = cut(day, t)
    if t.loc[c["k"], AF].notna().any().any(): raise SystemExit("capacity prices for that day are already known")
    power = power_price(t, day, False); soc = start_charge(day); a = plan_capacity(c, soc, power)
    save(path, stamp(day, "capacity") | {"start_charge": soc, "columns": ["afrr_up_mw", "afrr_down_mw"], "capacity": a.tolist(), "expected_price": c["afrr_week"].round(2).tolist(), "power_forecast": power.round(2).tolist()})

def power():
    day = tomorrow(); first, path, _ = paths(day)
    if not fresh(path, day, "power"): return
    for i in (317, 318, 283, 319, 177): update(i)
    dayahead.update()
    while True:                                           # Fingrid publishes at about 12:00, sometimes a little later
        for i in (246, 165, 247): update(i)
        t = world(day); k = (t.day == day).to_numpy()
        if t.loc[k & (t.hod < 23).to_numpy(), ["wind_fc", "demand_fc", "solar_fc"]].notna().all().all(): break
        check_clock(day, "power"); print("the wind forecast is not out yet", clock().strftime("%H:%M"), flush=True)
        if clock().time() > dt.time(12, 50): raise SystemExit("the forecasts did not come in time")
        time.sleep(90)
    if (dayahead.quarters().index >= t.index[k][0]).any(): raise SystemExit("power prices for that day are already known")
    c = cut(day, t); price = power_price(t, day, True); soc = start_charge(day)
    sold = np.array(read(first)["capacity"]) if first.exists() else np.zeros((c["H"], 2)); x, plan = plan_power(c, soc, price, sold)
    save(path, stamp(day, "power") | {"start_charge": soc, "had_capacity_decision": first.exists(), "afrr_sold": sold.tolist(), "sales_mw": x.tolist(), "charge": plan.round(4).tolist(), "power_forecast": price.round(2).tolist(),
         "inputs": t.loc[k, ["wind_fc", "demand_fc", "solar_fc"]].round(1).astype(object).where(lambda d: d.notna(), None).to_dict("list")})

def fcr():
    day = tomorrow(); _, second, path = paths(day); main = REC / f"{day.date()}.json"
    if not fresh(path, day, "fcr"): return
    if not second.exists(): print("no exchange decision, so no desk for", day.date()); return
    if not main.exists(): print("not yet: the FCR forecast is not saved"); return
    for i in (317, 318, 283, 319, 177): update(i)
    p, doc = read(second), read(main); c = cut(day, world(day)); f = np.array(doc["strategies"]["version 2"]["forecast"])
    m = plan_fcr(c, p["start_charge"], np.array(p["sales_mw"]), np.array(p["charge"]), np.array(p["afrr_sold"]), f)
    save(path, stamp(day, "fcr") | {"columns": PRODUCTS, "bids_mw": m.round(1).tolist()})

def facts(t, day):
    """What really happened, per quarter hour. None if something is not public yet."""
    k = (t.day == day).to_numpy(); q = t.index[k].repeat(4) + pd.to_timedelta(np.tile([0, 15, 30, 45], k.sum()), "min"); s = pd.read_csv(RAW / "319.csv", parse_dates=["start"])
    imb = s.assign(start=s.start.dt.floor("min")).drop_duplicates("start", keep="last").set_index("start").value.reindex(q); da = dayahead.quarters().reindex(q)
    h, dth, f = frequency(t); r = np.flatnonzero(k); use = (h >= r[0]) & (h <= r[-1])
    if t.loc[k, PRODUCTS + AF].isna().any().any() or imb.isna().any() or da.isna().any() or dth[use].sum() < .95 * len(r): return None
    flow = lambda x: np.repeat(np.bincount(h[use] - r[0], x[use] * dth[use], len(r)), 4) / 4
    return dict(price=t.loc[k, PRODUCTS + AF].to_numpy().repeat(4, 0), act=t.loc[k, PRODUCTS + AF].to_numpy(), da=da.to_numpy(), imb=imb.to_numpy(), nu=flow(np.clip((50 - f) / .1, 0, 1)), nd=flow(np.clip((f - 50) / .1, 0, 1)),
                uu=flow(np.clip((49.9 - f) / .4, 0, 1)), dd=flow(np.clip((f - 50.1) / .4, 0, 1)))

def simulate(w, soc, x, plan, mix, sold, begin):
    a = lambda v: np.ascontiguousarray(v, dtype=float)
    return run(B.power, B.energy, B.efficiency ** .5, B.wear, float(soc), a(x), a(plan), a(np.repeat(mix, 4, 0)), a(np.repeat(sold, 4, 0)), a(w["price"]), *(a(w[c]) for c in ("da", "imb", "nu", "nd", "uu", "dd")), begin=float(begin))

def money(o):
    s = o.sum(0); return dict(zip([n.replace("-", "_") for n in NAMES[:7]], s[:7].round(2).tolist()), net=round(float(s[:6].sum()), 2), end_charge=round(float(o[-1, 7]), 4))

def best(c, w, soc):
    """The same planner with every price of the day known in advance."""
    h, q = ahead(c["H"]); f = w["act"][:, :3]; sold = bids(B, soc, w["da"][q], f[h], c["cost"][h], w["act"][h, 3:], r=R)[1][:c["H"]]
    x, plan = plan_power(c, soc, w["da"], sold, f); return x, plan, plan_fcr(c, soc, x, plan, sold, f), sold

def grade(c, w, power_doc, mix, fcr_bids, charge):
    H = c["H"]; none = np.zeros((H, 2)); mid = np.full(4 * H, B.energy / 2); at = lambda n: charge.get(n, B.energy / 2)
    out = {"all three markets": money(simulate(w, at("all three markets"), power_doc["sales_mw"], power_doc["charge"], mix, power_doc["afrr_sold"], power_doc["start_charge"])),
           "FCR only": money(simulate(w, at("FCR only"), np.zeros(4 * H), mid, fcr_bids, none, B.energy / 2))}
    s = at("all three markets"); x, plan, m, sold = best(c, w, s); out["prices known"] = money(simulate(w, s, x, plan, m, sold, s)); return out

def score():
    todo = [p for p in sorted(OUT.glob("????-??-??.json")) if not p.with_name(p.stem + ".score.json").exists()]
    if todo:
        for i in (317, 318, 283, 319, 177, 51, 52): update(i)
        dayahead.update()
    for p in todo:
        day = pd.Timestamp(p.stem); t = world(day); w = facts(t, day)
        if w is None: print(p.stem, "not finished yet"); continue
        before = OUT / f"{(day - D1).date()}.score.json"; charge = {k: v["end_charge"] for k, v in read(before)["result_eur"].items()} if before.exists() else {}
        res = grade(cut(day, t), w, read(paths(day)[1]), np.array(read(p)["bids_mw"]), np.array(read(REC / p.name)["strategies"]["version 2"]["bids_mw"]), charge)
        save(p.with_name(p.stem + ".score.json"), {"delivery_day": p.stem, "start_charge": charge or "half full", "result_eur": res}); print({k: v["net"] for k, v in res.items()})
    overview()

def overview():
    net = {p.name[:10]: {k: v["net"] for k, v in read(p)["result_eur"].items()} for p in sorted(OUT.glob("*.score.json"))}
    if not net: return
    made = {p.stem for p in OUT.glob("????-??-??.json")}
    out = ["# Results on three markets", "", "Net EUR per day for the whole 5 MW / 10 MWh battery, after sanctions, balancing and wear. Simulated, no real money.",
           "Power prices: Nord Pool results as published by Elering.", "", "| Day | " + " | ".join(SHOWN) + " |", "|---" * (len(SHOWN) + 1) + "|"]
    for x in pd.date_range(min(made), max(net)).strftime("%Y-%m-%d")[::-1]:
        out.append(f"| {x} | " + (" | ".join(f"{net[x][k]:,.0f}" for k in SHOWN) if x in net else ("not scored yet" if x in made else "no decision was made") + " |" * (len(SHOWN) - 1)) + " |")
    if len(net) > 1: out.append("| Mean | " + " | ".join(f"{np.mean([v[k] for v in net.values()]):,.0f}" for k in SHOWN) + " |")
    (OUT / "README.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")

def decide(t, day):
    """All decisions of a day that is already over, from what was public at each deadline. Starts half full."""
    k = (t.day == day).to_numpy(); t = t.copy(); t.loc[k, PRODUCTS + AF] = np.nan; c = cut(day, t); full = dayahead.quarters
    power_forecast.quarters = lambda: full()[lambda s: s.index < t.index[k][0]]
    try: early, late = power_price(t, day, False), power_price(t, day, True)
    finally: power_forecast.quarters = full
    sold = plan_capacity(c, B.energy / 2, early); x, plan = plan_power(c, B.energy / 2, late, sold)
    return c, early, late, sold, x, plan, plan_fcr(c, B.energy / 2, x, plan, sold, c["fcr_week"])

def rehearse():
    for i in (317, 318, 283, 319, 177, 51, 52, 246, 165, 247): update(i)
    dayahead.update(); day = pd.Timestamp(clock().date()) - 3 * D1; t = world(day); w = facts(t, day)
    if w is None: raise SystemExit(f"{day.date()} is not complete")
    c, _, _, sold, x, plan, m = decide(t, day); alone = plan_fcr(c, 5., x * 0, plan * 0 + 5, sold * 0, c["fcr_week"])
    res = grade(c, w, dict(sales_mw=x, charge=plan, afrr_sold=sold, start_charge=5.), m, alone, {})
    print(day.date(), "sales MW by hour", x.reshape(-1, 4).mean(1).round(1).tolist()); print({k: v["net"] for k, v in res.items()}); print("rehearsal only, nothing saved")

if __name__ == "__main__":
    {"capacity": capacity, "power": power, "fcr": fcr, "score": score, "rehearse": rehearse}[sys.argv[1]]()
