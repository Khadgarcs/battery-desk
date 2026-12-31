# battery-desk

Question: is it too late to build a battery in Finland?

A simulated 5 MW / 10 MWh battery (full power for two hours) bids in Fingrid's reserve markets and, from January 2027, on the power exchange.
Each day's bids are fixed before the deadlines and scored after the delivery day. Paper trading only, no real money.

Data: Fingrid open data, https://data.fingrid.fi, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).

**Short answer, December 2026:** at typical costs, not quite worth it at 2026 prices. If it is cheap to build, yes. A typical new battery needs about EUR 107,000 per MW a year.
On past data, reserves alone earned 53,000 to 83,000 in 2026 depending on the strategy, and 74,800 with the power exchange added to the simpler ones. Nothing here has every market in it. Costs, sources and limits: `PAYBACK.md`.

Three desks run side by side, each with its own public record:

| Desk | Markets | Record |
|---|---|---|
| Main | FCR | `record/README.md` |
| Second planner | FCR, aFRR capacity and energy | `record/afrr/README.md` |
| Three markets, new | FCR, aFRR capacity, day-ahead power | `record/exchange/`, see `PLAN-EXCHANGE.md` |

## The daily record

Every day a GitHub job downloads the latest data, trains the models and commits the next day's bids to `record/`
before the market closes at 18:30 Finnish time. GitHub can start timed jobs hours late, so they try every hour.
One that starts up to 4 hours too early waits, and one with nothing to do stops at once. The job's log on GitHub shows when it ran. After the delivery day
the same job adds the result, good or bad, to `record/README.md`. Saved decisions are never changed,
and a missed day stays missed. The steps are in `.github/workflows/daily.yml`.

The first decision (16.12.2026) was made by hand at 15:20 the day before, and this repository was published that
evening: after the deadline, but before the prices came out. It has no version 2.

## Run

Python 3.14 and a free Fingrid key in the environment variable `FINGRID_API_KEY`.

    pip install -r requirements.txt
    python src/download.py        # first time about half an hour, then tops up data/raw
    python src/check_data.py      # gaps and odd values
    python -m pytest -q tests
    python src/backtest.py        # version 1 and the simple rules
    python src/compare.py         # is the lead bigger than luck?
    python src/daily.py rehearse  # tomorrow's decision without saving it
    python src/daily.py decide    # after about 12:15 and before 18:30 Finnish time
    python src/daily.py score

## Backtest, 15.12.2026 (EUR per MW of battery, annualised, after wear and energy)

| Strategy | 2023 | 2024 | 2025 | 2026 to 14.12. |
|---|---|---|---|---|
| Always FCR-N | 272,000 | 264,000 | 94,000 | 38,000 |
| Yesterday's prices | 341,000 | 287,000 | 142,000 | 49,000 |
| Last week's average | 336,000 | 298,000 | 157,000 | 49,000 |
| Machine learning | 344,000 | 302,000 | 158,000 | 50,000 |
| Perfect hindsight | 440,000 | 386,000 | 192,000 | 61,000 |

- Machine learning beats "always FCR-N" clearly. Its lead over the weekly average since 2025 is EUR 15 a day
  for the whole battery (95% range -16 to 48), so it is not proven.
- In the second half of 2022 machine learning did worse than both simple rules: FCR-D down prices had only just left zero.
- A one-hour battery (5 MWh) earns about the same in these three markets.
- Wear at 0 or 40 EUR/MWh instead of 20 moves the 2026 machine learning result to 55,000 or 50,000.

## Version 2 of the forecast, 15.12.2026

All choices were made on 2023-2024. The recipe in `src/model.py` was then fixed and run once on 2025-2026.
Version 2 is 75% tree models (average of five, many small trees, refitted weekly) and 25% a small transformer.

| Share of the perfect-hindsight result | 2025 | 2026 to 14.12. | Both |
|---|---|---|---|
| Yesterday's prices | 74.1% | 80.5% | 75.6% |
| Last week's average | 81.5% | 80.1% | 81.2% |
| Version 1 | 83.0% | 83.2% | 83.0% |
| Version 2 | 86.7% | 82.2% | 85.6% |

- Version 2 minus version 1: EUR 46 a day for the whole battery (95% range 5 to 89).
- In 2026 alone it is not better: EUR -8 a day (95% range -21 to 4).
- Version 2 minus last week's average: EUR 79 a day (38 to 120), and EUR 18 in 2026 (2 to 38).
- The transformer's share adds EUR 10 a day over the trees alone (-12 to 30), so its value is not proven.
- Training the network directly on profit did worse than training it on price errors.
- 2025-2026 was not fully unseen: version 1 and the simple rules had been looked at there before. Version 2 had not.
- Version 1 is refitted every 28 days here and on the 1st of each month in the first table.
- `daily.py` refits version 2 on the day, the test refitted it weekly (trees) and every 28 days (network).

Files: `lab.py` and `lab_net.py` (experiments), `blend.py` (combinations), `model.py` (the recipe and the test),
`final.py` (results). `lab.pack` makes one small file for training on another machine.

## aFRR: a second market, and a failed test

aFRR pays for capacity and for energy, with bids every 15 minutes. The rules, assumptions and recipe were written down and
published before the 2026 run. Details and the reason for the failure: `PLAN-AFRR.md`.

| EUR per MW a year | 8/2024 to 12/2025 (development) | 2026 to 14.12. (test) |
|---|---|---|
| FCR only | 184,000 | 49,200 |
| Planner using both markets | 261,000 | 42,600 |
| Planner with reinforcement learning | | 45,600 |
| Perfect hindsight | 481,000 | 155,000 |

The planner won every quarter of the development period and then lost to the simpler desk in 2026, because it expects more from energy
trading than it earns. The main daily record therefore bids in FCR only.

### Second planner, on trial from December 2026

A new planner learns from whole hours that really happened and must expect a clear gain before it leaves FCR. On past data it earns 66,600 in 2026
against 50,400 for FCR only. It was designed after seeing 2026, so that is not a test. A second daily record in `record/afrr/` is: capacity is fixed before
08:30 and the rest before 18:30 Finnish time the day before, and every result is published. The jobs are `afrr-morning.yml` and `daily.yml`; either can make the morning decision, because GitHub starts them late.

Files: `energy.py` (simulator), `planner.py`, `planner2.py` and `desk2.py` (planners), `afrr_daily.py` (live), `lab_margin.py`, `rl.py` (PPO), `lab_afrr.py`, `lab_rl.py`, `final_afrr.py` (runs).
They need the data file from `python src/prepare_afrr.py` and the FCR forecasts that `model.py` writes to `data/lab/test.csv`.

## The power exchange: a third desk

Real owners also buy cheap power and sell it when it is dear. `PLAN-EXCHANGE.md` has the rules, the backtest and its limits. In short, EUR per MW after wear:

| | 2025 | 2026 to 14.12. |
|---|---|---|
| FCR alone | 166,700 | 50,300 |
| FCR, aFRR capacity and day-ahead | 209,000 | 68,200 |

- The power price forecast misses by EUR 23 per MWh in 2026 with Fingrid's wind, solar and demand forecasts, 32 without them and 37 when it copies yesterday.
- A bigger battery earns no more per MW, because the reserve markets are small. Four hours of storage earn a quarter more than two.

Files: `dayahead.py` (prices from Elering), `power_forecast.py`, `stack.py` (plan and simulator), `lab_stack.py` and `lab_size.py` (backtests), `exchange_daily.py` and `exchange_due.py` (live).

## Limits

- Assumed, not measured: 88% round trip, 20 EUR wear per MWh discharged, recharging below 40% and above 60%.
- mFRR and intraday are missing everywhere.
- The battery is assumed not to move the price. Income excludes investment, grid fees, tax, staff and an aggregator's cut.
- Energy is valued at the imbalance price. The FCR-N energy fee has a day-ahead price floor and cap that we leave out.
- Frequency is sampled about every 3 minutes, so short disturbances are missed.
- Today's battery rules and deadlines are applied to all years.
- It is not known whether Fingrid revises archived forecasts. `record/` keeps the inputs as they were on the day.
- All past years have now been looked at, by both versions. Only `record/` is a clean test.

Two single days (2.-3.6.2022 and 8.-9.3.2023) have no archived forecasts. The API gives the page count only on page 1.
