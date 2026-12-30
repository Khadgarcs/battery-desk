"""Finnish day-ahead prices, free from Elering (the Estonian grid operator). Hourly until 30.9.2025, then every quarter hour.

Elering publishes the Nord Pool result for all Baltic states and Finland: https://dashboard.elering.ee/assets/api-doc.html"""
import datetime as dt, json, time, urllib.request
import pandas as pd
from download import RAW
URL, FILE = "https://dashboard.elering.ee/api/nps/price", RAW / "day_ahead.csv"
UTC = dt.timezone.utc

def fetch(a, b):
    f = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for k in range(4):
        try:
            with urllib.request.urlopen(f"{URL}?start={f(a)}&end={f(b)}", timeout=60) as r:
                return [(x["timestamp"], x["price"]) for x in json.load(r)["data"].get("fi", [])]
        except OSError:
            if k == 3: raise
            time.sleep(5 * 2 ** k)

def update(start="2022-12-20"):
    """Download or top up. The last three days are fetched again."""
    old = pd.read_csv(FILE, index_col=0).price.to_dict() if FILE.exists() else {}
    t = dt.datetime.fromtimestamp(max(old), UTC) - dt.timedelta(days=3) if old else dt.datetime.fromisoformat(start).replace(tzinfo=UTC)
    stop = dt.datetime.now(UTC) + dt.timedelta(days=2)
    while t < stop:
        e = min(t + dt.timedelta(days=60), stop); old.update(fetch(t, e)); t = e
    s = pd.Series(old, name="price").sort_index(); s.index.name = "timestamp"; s.to_csv(FILE); return s

def quarters():
    """EUR per MWh for every quarter hour; an hourly price is repeated four times."""
    s = pd.read_csv(FILE, index_col=0).price; s.index = pd.to_datetime(s.index, unit="s", utc=True)
    q = s.reindex(pd.date_range(s.index[0], s.index[-1] + pd.Timedelta(minutes=45 if s.index[-1].minute == 0 else 0), freq="15min"))
    return q.ffill(limit=3)

if __name__ == "__main__":
    s = update(); q = quarters(); print(len(s), "prices,", q.index[0], "to", q.index[-1], "missing quarters:", int(q.isna().sum()))
