# aFRR: rules, assumptions and test plan

Written on 16.12.2026, before any planner or learning result existed.

## Rules used (Fingrid terms valid from 30.9.2026, technical requirements from 13.2.2026)

- Capacity: whole megawatts, bids close at 07:30 CET the day before. FCR bids close at 18:30 Finnish time, so the aFRR result is known by then.
- Sold capacity must be offered in the energy market, at a price we choose. Not offering it costs the fee and a sanction of 3 times the price.
- Energy bids close 25 minutes before each quarter hour. Minimum 1 MW.
- A storage needs one hour of full activation in each direction for what it offers, and reserved power may not be used for recharging.
- Energy is paid at the marginal price. When we buy, we pay the downward price, and a negative price means we are paid.

## Assumptions

- We are activated in every minute where the published Finnish marginal price beats our bid, but never for more than 25% of the energy
  Fingrid reports as activated in that quarter (10% and 100% as checks).
- Offered power never exceeds what the battery could deliver for an hour after the worst case in the quarters already locked.
- 1 MW is kept free for recharging at the imbalance price. At most 4 MW is offered.
- Prices are used in decisions only an hour after they happen.
- Round trip 88%, wear EUR 20 per MWh (EUR 40 as a check), no grid fees or taxes, as before. Cycling is higher here, so this matters more.
- Our bids do not change the price.

## Test plan

- Development: 21.6.2024 to 31.12.2025. Final test: 1.1.2026 to 14.12.2026, run once with everything fixed.
- Already seen in 2026 before this was written: yearly means and medians of the prices and volumes, and all FCR results.
- Compared: FCR only (the old desk), a fixed price rule, a planner, reinforcement learning, perfect hindsight.
- Reinforcement learning is reported whether or not it beats the planner. Uncertainty: 14-day block bootstrap of daily differences.
- mFRR was sized up with a fixed rule on 2025: about half of aFRR's income or less for the same battery. It is left for later.

## Development results and the fixed recipe (16.12.2026, written before the 2026 run)

EUR per MW a year, 1.8.2024 to 31.12.2025, after wear, energy and sanctions:

| Strategy | Result |
|---|---|
| FCR only, weekly average / version 2 forecast | 177,000 / 184,000 |
| Fixed aFRR prices, best of nine (sell above 30, buy below 30, 2 MW of capacity) | 220,000 |
| Planner without aFRR capacity | 203,000 |
| Planner | 261,000 (258,000 to 262,000 for five settings) |
| Perfect hindsight | 481,000 |

Reinforcement learning trained to 30.6.2025 gained EUR 1,200 over the planner's 183,000 in the second half of 2025, and less with longer
training. Reason: the public data is about an hour old when bids close, and by then it says little about the next quarter
(correlation 0.1 to 0.3, against about 0.6 for data from the quarter before).

Fixed for the 2026 run, whatever it shows:

- FCR only with version 2 forecasts. Fixed rule 30/30 with 2 MW of capacity.
- Planner: last 28 days, half-life 14 days, version 2 FCR forecasts in the evening, weekly averages in the morning.
- Reinforcement learning: four seeds, 50 updates, 30% input dropout, trained on 1.8.2024 to 31.12.2025, votes averaged.
- Checks with the planner: 10% and 100% of the activated volume, and wear of EUR 40.

## Result of the single 2026 run (16.12.2026)

EUR per MW a year, 1.1. to 14.12.2026:

| Strategy | Result | With wear at EUR 40 |
|---|---|---|
| FCR only | 49,200 | 46,600 |
| Fixed aFRR rule | 33,100 | |
| Planner | 42,600 | 22,500 |
| Planner with reinforcement learning | 45,600 | |
| Perfect hindsight | 155,000 | |

- **The planner lost to the old desk.** Planner minus FCR only: EUR -90 a day for the whole battery (95% range -217 to 50).
  It led until March, was about level until September and fell far behind from October.
- Reinforcement learning did improve the planner: EUR +41 a day (3 to 78), with all four seeds positive. That is still less than FCR only.
- Limiting us to 10% of the activated volume, or allowing 100%, changes the planner's result by less than 2%.

### Why it failed

In five development periods checked afterwards, the planner expected EUR 97,000 to 152,000 per MW a year more than it earned. It picks the bid prices
that worked best on 28 past days and assumes they will work as well again, and its value calculation is simpler than
the simulator. In 2024-2025 aFRR paid so much that choosing it was right anyway. In 2026 it was not, and the planner
still gave FCR almost nothing. The development numbers showed no sign of this, because the planner won in every quarter.

### A fix that is not proven

Each day, use the desk that earned more over the last 28 finished days. Development: 258,000 (planner alone 261,000, FCR only
184,000). 2026: 51,500, but this rule was designed after the 2026 result was known, and its lead over FCR only
(EUR 31 a day, -39 to 103) is within luck. Only new days can test it.
