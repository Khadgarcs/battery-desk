"""Report gaps, resolutions and odd values in the downloaded history."""
import pandas as pd
from download import DATASETS, RAW
for ds, name in DATASETS.items():
    d = pd.read_csv(RAW / f"{ds}.csv", parse_dates=["start", "end"])
    step = (d.end - d.start).dt.total_seconds() / 60
    gap = d.start.shift(-1) - d.end
    g = gap[gap > pd.Timedelta(0)]
    print(f"\n{ds} {name}: {len(d)} rows, steps {step.value_counts().to_dict()}, gaps {len(g)} totalling {g.sum()}, overlaps {(gap < pd.Timedelta(0)).sum()}")
    for i in g.sort_values(ascending=False).index[:4]:
        print("   gap", d.end[i], g[i])
    print(d.groupby(d.start.dt.year).value.describe(percentiles=[.5, .95]).round(1).to_string())
