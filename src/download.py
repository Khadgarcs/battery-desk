"""Download or top up the Fingrid history into data/raw/<id>.csv."""
import csv, datetime as dt, pathlib
from fingrid import get
RAW = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw"
DATASETS = {317: "fcr_n", 318: "fcr_d_up", 283: "fcr_d_down", 319: "imbalance",
            246: "wind_fc", 165: "demand_fc", 247: "solar_fc",
            177: "frequency", 420: "fcr_n_energy_down", 421: "fcr_n_energy_up",
            52: "afrr_up", 51: "afrr_down", 329: "mfrr_up", 330: "mfrr_down",
            285: "fcr_n_bids", 286: "fcr_d_up_bids", 282: "fcr_d_down_bids",
            316: "fcr_n_vol", 315: "fcr_d_up_vol", 281: "fcr_d_down_vol",
            288: "fcr_n_yearly", 290: "fcr_d_up_yearly", 321: "fcr_d_down_yearly",
            1: "afrr_up_vol", 2: "afrr_down_vol", 327: "mfrr_up_vol", 328: "mfrr_down_vol",
            332: "mfrr_up_bids", 331: "mfrr_down_bids", 334: "mfrr_up_need", 335: "mfrr_down_need",
            260: "inertia"}
START = dt.datetime(2021, 4, 21, 22, tzinfo=dt.timezone.utc)

def update(ds, start=START):
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / f"{ds}.csv"
    rows = {}
    if p.exists():
        with p.open(newline="") as f:
            rows = {(r[0], r[1]): r for r in list(csv.reader(f))[1:]}
    # refetch the last week, because recent values can be corrected
    t = dt.datetime.fromisoformat(max(rows)[0]) - dt.timedelta(days=7) if rows else start
    stop = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)
    while t < stop:
        e = min(t + dt.timedelta(days=200), stop)  # 200 days of 15 min fits in one page
        page = last = 1
        got = 0
        while page <= last:
            r = get(f"datasets/{ds}/data", startTime=t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    endTime=e.strftime("%Y-%m-%dT%H:%M:%SZ"), pageSize=20000, page=page, sortOrder="asc")
            if page == 1:  # only the first page says how many there are
                last, total = r["pagination"].get("lastPage") or 1, r["pagination"].get("total", 0)
            for d in r["data"]:
                k = (d["startTime"].replace(".000Z", "+00:00"), d["endTime"].replace(".000Z", "+00:00"))
                rows[k] = [*k, d["value"]]  # both ends: old hourly and new 15 min rows can share a start
            got += len(r["data"])
            page += 1
        if got != total:
            raise RuntimeError(f"{ds}: expected {total} rows from {t}, got {got}")
        t = e
    tmp = p.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["start", "end", "value"]); w.writerows(rows[k] for k in sorted(rows))
    tmp.replace(p)
    return len(rows), min(rows)[0], max(rows)[0]

if __name__ == "__main__":
    import sys
    only = {int(a) for a in sys.argv[1:]}
    for ds, name in DATASETS.items():
        if only and ds not in only:
            continue
        print(ds, name, *update(ds), flush=True)
