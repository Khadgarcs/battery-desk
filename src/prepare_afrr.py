"""Download the aFRR energy data and build data/d.pkl for the aFRR runs."""
import pickle
from data import RAW, table
from desk2 import setup
from download import update

if __name__ == "__main__":
    for ds in (345, 346, 349, 350):                       # marginal prices by the minute, activated volumes
        print(ds, *update(ds), flush=True)
    d = setup(table())
    pickle.dump({k: d[k] for k in ("index", "day", "slot", "t", "cost", "fc", "capfc", "act", "price", "F")}, open(RAW.parent / "d.pkl", "wb"), 5)
