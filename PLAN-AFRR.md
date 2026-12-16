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
