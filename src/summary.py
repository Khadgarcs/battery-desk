"""record/live.json: the last 60 days of decisions and scores in one small file, for the page on alecaila.com."""
import json, pathlib
REC = pathlib.Path(__file__).resolve().parents[1] / "record"
read = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
money = lambda s: s and {k: v["net"] for k, v in s["result_eur"].items()}
OWN = {"fcr": ("version 2", "machine learning"), "afrr": ("planner 2",), "exchange": ("all three markets",)}   # each desk's own strategy, newest first

def build(rec=REC, last=60):
    names = sorted({p.name[:10] for d in (rec, rec / "afrr", rec / "exchange") for p in d.glob("????-??-??*.json")})
    days, total = [], {k: {} for k in OWN}
    for x in names:
        fcr, cap, rest = read(rec / f"{x}.json"), read(rec / "afrr" / f"{x}.capacity.json"), read(rec / "afrr" / f"{x}.json")
        d = {"day": x, "score": {"fcr": money(read(rec / f"{x}.score.json")), "afrr": money(read(rec / "afrr" / f"{x}.score.json")), "exchange": money(read(rec / "exchange" / f"{x}.score.json"))}}
        if fcr:
            s = fcr["strategies"]; k = "version 2" if "version 2" in s else "machine learning"
            d["fcr"] = {"at": fcr["decided_at"], "by": k, "bids": s[k]["bids_mw"]}
        if cap: d["capacity"] = {"at": cap["decided_at"], "mw": cap["capacity"]}
        if rest: d["plan"] = {"at": rest["decided_at"], "mw": rest["plan"]}
        sales, mix = read(rec / "exchange" / f"{x}.power.json"), read(rec / "exchange" / f"{x}.json")
        if sales: d["exchange"] = {"at": sales["decided_at"], "sales": sales["sales_mw"], "afrr": sales["afrr_sold"], "charge": [round(c, 2) for c in sales["charge"][3::4]], "fcr": mix and mix["bids_mw"]}
        for desk, s in d["score"].items():
            own = next((k for k in OWN[desk] if k in (s or {})), None)
            for k, v in ({**s, "desk": s[own]} if own else s or {}).items(): a = total[desk].setdefault(k, [0, 0.]); a[0] += 1; a[1] = round(a[1] + v, 2)
        days.append(d)
    return {"days": days[-last:], "first": names[0] if names else None, "total": total}

if __name__ == "__main__":
    text = json.dumps(build(), separators=(",", ":")) + "\n"; p = REC / "live.json"
    if not p.exists() or p.read_text(encoding="utf-8") != text: p.write_text(text, encoding="utf-8", newline="\n"); print("live.json", len(text))
