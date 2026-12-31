"""Does a new 2-hour battery in Finland pay back? Costs per MW; sources and limits: PAYBACK.md.

Earnings are before our wear charge. The purchase price already pays for the battery, so charging wear too would count it twice."""
from dataclasses import dataclass, replace

@dataclass(frozen=True)
class Case:
    capex: float = 550_000     # EUR per MW, everything installed, 2 hours
    opex: float = .03          # of capex a year
    fee: float = .08           # the trader's share of net revenue
    fade: float = .02          # lost earnings a year as the battery ages (ASSUMED equal to lost capacity)
    years: int = 15
    rate: float = .10          # required return, before tax
    trend: float = 0.          # yearly change in market earnings

EARNED = {"2024 (Aug-Dec)": 336_000, "2025": 265_500, "2026 (to 14 Dec)": 83_000, "Jul-Dec 2026": 65_800}   # planner 2 on past data, EUR per MW a year, before wear
WITH_EXCHANGE = {"2025": 213_000, "2026 (to 14 Dec)": 74_800, "Jul-Dec 2026": 71_000, "2026, 1 hour": 60_800, "2026, 4 hours": 93_600}   # lab_stack.py, lab_size.py

def flows(c, earned):
    return [earned * (1 - c.fee) * ((1 - c.fade) * (1 + c.trend)) ** y - c.capex * c.opex for y in range(c.years)]

def npv(c, earned, rate=None):
    r = c.rate if rate is None else rate
    return -c.capex + sum(f / (1 + r) ** (y + 1) for y, f in enumerate(flows(c, earned)))

def needed(c):
    """First-year earnings at which the project just meets the required return. NPV is linear in earnings."""
    a, b = npv(c, 0.), npv(c, 1e5)
    return -a / (b - a) * 1e5

def irr(c, earned):
    if npv(c, earned, -.5) < 0: return None
    lo, hi = -.5, 5.
    for _ in range(80):
        mid = (lo + hi) / 2; lo, hi = (mid, hi) if npv(c, earned, mid) > 0 else (lo, mid)
    return lo

def payback(c, earned):
    left = c.capex
    for y, f in enumerate(flows(c, earned)):
        if f >= left > 0: return y + left / f
        left -= f
    return None

CASES = {"base": Case(), "cheap": Case(capex=400_000, opex=.02, fee=.06, years=20, rate=.07), "expensive": Case(capex=700_000, opex=.04, fee=.10, years=10, rate=.12)}

if __name__ == "__main__":
    pct = lambda x: "none" if x is None else f"{x:.1%}"; yr = lambda x: "never" if x is None else f"{x:.1f} y"
    for k, c in CASES.items():
        print(f"{k:10s} needs {needed(c):8,.0f}", {n: (round(npv(c, e) / 1000), pct(irr(c, e)), yr(payback(c, e))) for n, e in (EARNED | {k + " with day-ahead": v for k, v in WITH_EXCHANGE.items()}).items()})
    b = CASES["base"]
    print("\none change at a time: first-year earnings needed, return at 2026 earnings")
    for name, kw in {"capex 400,000": dict(capex=4e5), "capex 700,000": dict(capex=7e5), "opex 2%": dict(opex=.02), "opex 4%": dict(opex=.04), "fee 6%": dict(fee=.06), "fee 10%": dict(fee=.1),
                     "10 years": dict(years=10), "20 years": dict(years=20), "7% return": dict(rate=.07), "15% return": dict(rate=.15), "earnings fall 5% a year": dict(trend=-.05), "earnings rise 3% a year": dict(trend=.03)}.items():
        c = replace(b, **kw); print(f"{name:26s}{needed(c):9,.0f}  {pct(irr(c, EARNED['2026 (to 14 Dec)']))}")
