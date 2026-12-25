"""What is there to do right now? Quick check before each hourly try, with the standard library only.

GitHub starts timed jobs up to 9 hours late, so the jobs try every hour and this stops the ones with nothing to do.
wait MINUTES: a timed job that starts too early waits until MINUTES into the next bidding hours, instead of being wasted."""
import datetime as dt, os, pathlib, sys, time
from zoneinfo import ZoneInfo
REC = pathlib.Path(__file__).resolve().parents[1] / "record"
OPENS, LONGEST = {"morning": dt.time(2), "decide": dt.time(12, 15)}, dt.timedelta(hours=4)   # a GitHub job may last 6 hours

def due(now, rec=REC):
    """now: Finnish time. The decisions check their own deadlines again."""
    t, today, tomorrow = now.time(), now.date(), now.date() + dt.timedelta(days=1)
    fcr, afrr = rec / f"{tomorrow}.json", rec / "afrr" / f"{tomorrow}.json"; first = afrr.with_name(f"{tomorrow}.capacity.json")
    old = [today - dt.timedelta(days=k) for k in range(1, 15)]
    return {"morning": OPENS["morning"] <= t < dt.time(8, 20) and not first.exists(),
            "decide": OPENS["decide"] <= t < dt.time(18, 20) and (not fcr.exists() or first.exists() and not afrr.exists()),
            "score": any((d / f"{x}.json").exists() and not (d / f"{x}.score.json").exists() for d in (rec, rec / "afrr") for x in old)}

def wait(now, minutes, rec=REC):
    """Seconds to wait. 0 if a decision can be made now, if none is missing, or if the hours are more than LONGEST away."""
    if any(due(now, rec)[k] for k in OPENS): return 0
    for k, t in OPENS.items():
        start = dt.datetime.combine(now.date(), t, now.tzinfo) + dt.timedelta(minutes=minutes)
        if start <= now: start += dt.timedelta(days=1)
        if start - now <= LONGEST and due(start, rec)[k]: return int((start - now).total_seconds())
    return 0

if __name__ == "__main__":
    if sys.argv[1:2] == ["wait"]:
        s = wait(dt.datetime.now(ZoneInfo("Europe/Helsinki")), int(sys.argv[2])); print(f"waiting {s // 60} minutes", flush=True); time.sleep(s); sys.exit()
    todo = dict.fromkeys(("morning", "decide", "score"), True) if sys.argv[1:] == ["all"] else due(dt.datetime.now(ZoneInfo("Europe/Helsinki")))
    text = "".join(f"{k}={str(v).lower()}\n" for k, v in todo.items()); print(text, end="")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(text)
