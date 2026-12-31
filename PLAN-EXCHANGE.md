# All three markets: aFRR capacity, day-ahead and FCR

Written on 31.12.2026, before the first live decision. A friend in the energy industry looked at the project and pointed out that real owners also trade on
the power exchange, that megawatt-hours matter as much as megawatts, and that wind moves the prices. This is the answer to all three.

## What the desk does

| Finnish time, the day before | Market | What it knows |
|---|---|---|
| before 08:30 | aFRR capacity, whole MW up and down | last week's reserve prices, a power price forecast without weather |
| 12:00 to 13:00 | day-ahead energy, MW bought or sold every quarter hour | what it sold in aFRR, Fingrid's wind, solar and demand forecasts of 12:00 |
| before 18:30 | FCR-N, FCR-D up, FCR-D down | everything above and the same FCR forecast as the main desk |

One plan covers power and energy together: exchange trades, reserve power, and the stored energy each reserve must have behind it. It is an
optimisation problem (`scipy.optimize.milp`) solved for the forecasts, for the day and the 12 hours after it.

## Rules and assumptions

- Battery 5 MW / 10 MWh, 88% round trip, EUR 20 of wear per MWh discharged, as before.
- Exchange bids are sent without a price limit, so they are always accepted. Our trades do not move the price.
- FCR needs 20 minutes of energy for FCR-D and an hour for FCR-N. aFRR needs a full hour for every whole megawatt; what lacks it costs the fee and a sanction of three times the fee.
- aFRR energy is offered at the price cap and counted as never called. The Finnish price did not pass EUR 12,000 in any minute of 2025-2026, and the cap is 15,000.
- Reserve calls, refilling and energy not delivered are settled at the imbalance price, with EUR 5 per MWh on top for missing the exchange plan (ASSUMED).
- ASSUMED spare energy: 0.3 MWh per MW of FCR-N and 0.15 MWh per MW of aFRR. 0.25 MW stays free per MW of aFRR for refilling.
- The choice counts EUR 2 per MWh for grid and exchange fees. The results do not deduct them: about EUR 2,300 to 3,900 per MW a year.
- Not included: intraday, selling energy in aFRR, mFRR.

## Data

Finnish day-ahead prices as published by Elering, quarter-hourly since October 2025 (`dayahead.py`). They are Nord Pool results, so they are
not republished here: the record holds our own forecasts, trades and simulated earnings only. Everything else is Fingrid open data.

## Forecasting the power price

Mean miss in EUR per MWh, 1.1.2025 to 14.12.2026, refitted every 28 days on earlier days only (`power_forecast.py`):

| | 2025 | 2026 |
|---|---|---|
| Yesterday's price | 35.9 | 36.6 |
| Last week's average | 37.1 | 36.9 |
| Trees without weather | 29.6 | 32.4 |
| **Trees with wind, solar and demand** | **17.3** | **23.1** |

Copying yesterday is hard to beat for reserves. For power it is not, because the wind changes from day to day.

Wind and reserve pay, windiest third of the days of each month against the calmest third:

| Mean price, calm / windy | 2024 | 2025 | 2026 to 14.12. |
|---|---|---|---|
| FCR-D up | 21.0 / 13.6 | 15.5 / 8.4 | 5.3 / 3.3 |
| FCR-D down | 8.3 / 24.8 | 7.6 / 15.1 | 2.8 / 3.0 |
| Day-ahead, EUR per MWh | 80 / 18 | 77 / 10 | 97 / 26 |

## Backtest, 1.1.2025 to 14.12.2026

EUR per MW a year. Before wear is the number to compare with a battery's price; after wear is what the desk maximises.

| | 2025 after wear | 2026 after wear | 2026 before wear | Full cycles a day, 2026 |
|---|---|---|---|---|
| Day-ahead alone | 29,200 | 21,300 | 35,900 | 1.0 |
| FCR alone (the main live desk) | 166,700 | 50,300 | 52,900 | 0.2 |
| FCR and day-ahead | 172,100 | 60,200 | 70,000 | 0.7 |
| FCR and aFRR capacity | 212,200 | 61,600 | 62,700 | 0.1 |
| **All three** | **209,000** | **68,200** | **74,800** | **0.5** |
| All three, every price known | 276,800 | 100,100 | 110,100 | 0.7 |

- All three minus FCR alone in 2026: EUR 245 a day for the whole battery (95% range 197 to 300, 14-day blocks).
- All three minus FCR and aFRR capacity: EUR 90 a day in 2026 (40 to 148), but EUR -44 in 2025 (-92 to 0). The exchange started to pay only once reserve pay had fallen.
- The wind forecast is worth EUR 68 a day in 2026 for the desk with FCR and day-ahead (31 to 114).
- **This is not a clean test.** 2025-2026 had been looked at many times, and an error in the simulator and a rule that was too lenient were
  corrected after the first run (both changed the 2026 result by about 1%). The live record is the test.

## Size and hours

A big battery would fill these small markets, so here it may sell at most 20% of what Fingrid bought in the same hour the day before.
EUR per MW a year before wear, 2026 (`lab_size.py`):

| | 1 MW | 2 MW | 5 MW | 10 MW | 20 MW | 50 MW | 100 MW |
|---|---|---|---|---|---|---|---|
| 2 hours | 58,700 | 69,600 | 74,800 | 75,400 | 74,600 | 73,000 | 66,000 |
| with at most 10% | | | | 74,500 | 73,800 | 65,700 | 51,700 |

| 5 MW battery | 1 hour | 2 hours | 4 hours |
|---|---|---|---|
| Before wear | 60,800 | 74,800 | 93,600 |

- Bigger is not better per MW, but small is worse: minimum bids of 1 MW do not fit in a 1 or 2 MW battery beside anything else.
- From about 50 MW the reserve markets are full and more of the money has to come from the exchange (24,000 of 66,000 at 100 MW, 19,000 of 75,000 at 5 MW).
- Prices are assumed not to react, which flatters the big ones.
- Four hours earn 25% more than two in 2026. At middle costs the extra two hours pay for themselves only if they cost less than about EUR 48 per kWh.

## Checks

- FCR alone gives the same as the older simulators within 0.2%.
- With aFRR capacity the older simulator (`energy.py`) gives less, 44,300 against 61,600 in 2026. More than half of the gap is its recharging rule, which with much
  capacity sold buys and sells at the same time, and the rest is that it plans with less spare energy. That simulator and the live aFRR desk are left as they are.
- The live code makes the same decisions as the backtest on a past day, and scrambled future data does not move them (`tests/test_exchange.py`).
- Tried and left out: selling the spare energy in aFRR at 25 minutes' notice. It added 1.6% in 2025 and 1.1% in 2026.

## Live record

`record/exchange/`, from January 2027, beside the two older desks, which do not change. Three decisions a day, each published before its deadline and never changed.
Without the noon decision there is no desk that day. Without the morning one it trades the other two markets. Compared every day with FCR alone in the same
simulator, and with the same planner knowing every price. The job is `exchange.yml`. To be judged after 60 scored days, whatever it shows.

## Outside check

Clean Horizon, 2-hour battery in Finland, January to August 2026: about EUR 96,000 per MW a year (45,000 day-ahead, 40,000 reserves, 10,000 intraday), against a
threshold of about 110,000. https://www.cleanhorizon.com/news/where-are-battery-storage-revenues-heading-in-europe/
