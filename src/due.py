"""What is there to do right now? Quick check before each hourly try, with the standard library only.

GitHub starts timed jobs up to 9 hours late, so the jobs try every hour and this stops the ones with nothing to do."""
import datetime as dt, os, pathlib, sys
from zoneinfo import ZoneInfo
REC = pathlib.Path(__file__).resolve().parents[1] / "record"

def due(now, rec=REC):
    """now: Finnish time. The decisions check their own deadlines again."""
    t, today, tomorrow = now.time(), now.date(), now.date() + dt.timedelta(days=1)
    fcr, afrr = rec / f"{tomorrow}.json", rec / "afrr" / f"{tomorrow}.json"; first = afrr.with_name(f"{tomorrow}.capacity.json")
    old = [today - dt.timedelta(days=k) for k in range(1, 15)]
    return {"morning": dt.time(2) <= t < dt.time(8, 20) and not first.exists(),
            "decide": dt.time(12, 15) <= t < dt.time(18, 20) and (not fcr.exists() or first.exists() and not afrr.exists()),
            "score": any((d / f"{x}.json").exists() and not (d / f"{x}.score.json").exists() for d in (rec, rec / "afrr") for x in old)}

if __name__ == "__main__":
    todo = dict.fromkeys(("morning", "decide", "score"), True) if sys.argv[1:] == ["all"] else due(dt.datetime.now(ZoneInfo("Europe/Helsinki")))
    text = "".join(f"{k}={str(v).lower()}\n" for k, v in todo.items()); print(text, end="")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(text)
