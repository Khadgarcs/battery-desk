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
