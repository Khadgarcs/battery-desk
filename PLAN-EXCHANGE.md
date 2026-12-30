# Adding the power exchange (work in progress, 31.12.2026)

Not live, not checked by tests, and not published. Prompted by an energy engineer's comments: the desk ignored the day-ahead and
intraday markets, so "a new battery does not pay back" was judged on part of the income.

- Day-ahead prices: Elering, free, quarter-hourly since October 2025 (`dayahead.py`). Reuse terms not confirmed, so prices are not committed.
- Forecast before the 13:00 auction, with and without wind, solar and demand forecasts (`power_forecast.py`).
- Desk: aFRR capacity 08:30, day-ahead 13:00, FCR 18:30 with day-ahead results known (`stack.py`, `lab_stack.py`).
- 2025-2026 has been looked at before, so none of this is a clean test. Intraday is missing.
- aFRR is offered at the price cap and counted as never called. That is an assumption to check.
- To do: tests, a check of the simulator against `energy.py`, all three markets together, battery size and hours, payback, live desk.
- Outside check: Clean Horizon, 2-hour battery in Finland, January to August 2026: about EUR 96,000 per MW a year
  (45,000 day-ahead, 40,000 reserves, 10,000 intraday), against a threshold of about 110,000.
  https://www.cleanhorizon.com/news/where-are-battery-storage-revenues-heading-in-europe/

## First run, 1.1.2025 to 14.12.2026, EUR per MW a year

```
FCR                               2025 net  166,637  before wear  169,115  {'day-ahead': 0, 'fcr': 169900, 'afrr': 0, 'sanction': 0, 'balancing': -700, 'wear': -2500} cycles 0.17 missed 0.00% grid fee 2,513
FCR                               2026 net   50,294  before wear   52,906  {'day-ahead': 0, 'fcr': 54900, 'afrr': 0, 'sanction': 0, 'balancing': -2000, 'wear': -2600} cycles 0.18 missed 0.00% grid fee 2,525
FCR + aFRR capacity               2025 net  212,984  before wear  213,443  {'day-ahead': 0, 'fcr': 87400, 'afrr': 126000, 'sanction': 0, 'balancing': 0, 'wear': -500} cycles 0.03 missed 0.00% grid fee 2,318
FCR + aFRR capacity               2026 net   62,186  before wear   63,347  {'day-ahead': 0, 'fcr': 28300, 'afrr': 36200, 'sanction': -100, 'balancing': -1000, 'wear': -1200} cycles 0.08 missed 0.09% grid fee 2,385
day-ahead, week average           2025 net   19,949  before wear   36,555  {'day-ahead': 36600, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': 0, 'wear': -16600} cycles 1.14 missed 0.00% grid fee 3,873
day-ahead, week average           2026 net   16,573  before wear   31,864  {'day-ahead': 31900, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': -100, 'wear': -15300} cycles 1.05 missed 0.00% grid fee 3,745
day-ahead, no weather             2025 net   18,376  before wear   29,957  {'day-ahead': 29900, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': 0, 'wear': -11600} cycles 0.79 missed 0.00% grid fee 3,388
day-ahead, no weather             2026 net   15,651  before wear   30,113  {'day-ahead': 30100, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': 0, 'wear': -14500} cycles 0.99 missed 0.00% grid fee 3,667
day-ahead, wind                   2025 net   29,027  before wear   41,515  {'day-ahead': 41500, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': 0, 'wear': -12500} cycles 0.86 missed 0.00% grid fee 3,475
day-ahead, wind                   2026 net   21,104  before wear   35,736  {'day-ahead': 35800, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': -100, 'wear': -14600} cycles 1.00 missed 0.00% grid fee 3,683
day-ahead, prices known           2025 net   45,504  before wear   58,099  {'day-ahead': 58100, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': 0, 'wear': -12600} cycles 0.86 missed 0.00% grid fee 3,486
day-ahead, prices known           2026 net   42,410  before wear   56,398  {'day-ahead': 56600, 'fcr': 0, 'afrr': 0, 'sanction': 0, 'balancing': -200, 'wear': -14000} cycles 0.96 missed 0.00% grid fee 3,620
FCR + day-ahead, wind             2025 net  171,954  before wear  179,695  {'day-ahead': 19300, 'fcr': 160900, 'afrr': 0, 'sanction': -100, 'balancing': -300, 'wear': -7700} cycles 0.53 missed 0.06% grid fee 3,018
FCR + day-ahead, wind             2026 net   60,097  before wear   69,900  {'day-ahead': 26500, 'fcr': 45100, 'afrr': 0, 'sanction': -300, 'balancing': -1400, 'wear': -9800} cycles 0.67 missed 0.28% grid fee 3,218
FCR + day-ahead, prices known     2025 net  209,490  before wear  220,202  {'day-ahead': 37200, 'fcr': 186200, 'afrr': 0, 'sanction': -500, 'balancing': -2600, 'wear': -10700} cycles 0.73 missed 0.25% grid fee 3,305
FCR + day-ahead, prices known     2026 net   84,006  before wear   95,559  {'day-ahead': 43200, 'fcr': 54700, 'afrr': 0, 'sanction': -500, 'balancing': -1800, 'wear': -11600} cycles 0.79 missed 0.53% grid fee 3,386
29 s
```
