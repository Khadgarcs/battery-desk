"""What can the three-market desk do right now? Same idea as due.py: standard library only, asked before every timed try.

The exchange closes at 13:00 and the wind forecast comes at 12:00, so a job that starts up to 5 hours early waits for noon."""
import datetime as dt, os, pathlib, sys, time
from zoneinfo import ZoneInfo
REC = pathlib.Path(__file__).resolve().parents[1] / "record"
HOURS = {"capacity": (dt.time(2), dt.time(8, 20)), "power": (dt.time(12, 3), dt.time(12, 50)), "fcr": (dt.time(12, 15), dt.time(18, 20))}
LONGEST = dt.timedelta(hours=5)

def due(now, rec=REC):
    """now: Finnish time. The decisions check their own deadlines again."""
    t, today = now.time(), now.date(); day = today + dt.timedelta(days=1); d = rec / "exchange"
    a, b, c = d / f"{day}.capacity.json", d / f"{day}.power.json", d / f"{day}.json"; opened = {k: x <= t < y for k, (x, y) in HOURS.items()}
    return {"capacity": opened["capacity"] and not a.exists(), "power": opened["power"] and not b.exists(),
            "fcr": opened["fcr"] and b.exists() and (rec / f"{day}.json").exists() and not c.exists(),
            "score": any((d / f"{x}.json").exists() and not (d / f"{x}.score.json").exists() for x in (today - dt.timedelta(days=k) for k in range(1, 15)))}

def wait(now, rec=REC):
    """Seconds until the next capacity or exchange decision opens. 0 if one is open, already made or too far away."""
    if any(due(now, rec)[k] for k in ("capacity", "power")): return 0
    for k in ("capacity", "power"):
        start = dt.datetime.combine(now.date(), HOURS[k][0], now.tzinfo) + dt.timedelta(minutes=2)
        if start <= now: start += dt.timedelta(days=1)
        if start - now <= LONGEST and due(start, rec)[k]: return int((start - now).total_seconds())
    return 0

if __name__ == "__main__":
    now = dt.datetime.now(ZoneInfo("Europe/Helsinki"))
    if sys.argv[1:] == ["wait"]: s = wait(now); print(f"waiting {s // 60} minutes", flush=True); time.sleep(s); sys.exit()
    text = "".join(f"{k}={str(v).lower()}\n" for k, v in due(now).items()); print(text, end="")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(text)
