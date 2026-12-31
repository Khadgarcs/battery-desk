# Does a new battery pay back?

Written on 16.12.2026, power exchange added on 31.12.2026. Model: `src/payback.py`. Not investment advice.

**Close, but not at typical costs and 2026 prices. A cheaply built one does.** With middle-of-the-range costs, a new 2-hour battery must earn about EUR 107,000 per MW
in its first year to return 10%. A cheaply built battery with a patient owner needs about 56,000. What one could earn in 2026:

| 2026, EUR per MW a year before wear | Earnings | Return, middle costs | Return, low costs |
|---|---|---|---|
| FCR alone | 52,900 | loses money | 6.0% |
| FCR, aFRR capacity and day-ahead (`PLAN-EXCHANGE.md`) | 74,800 | 2.4% | 12.3% |
| FCR, aFRR capacity and aFRR energy (planner 2) | 83,000 | 4.5% | 14.5% |
| Clean Horizon's index, with intraday, January to August | 96,000 | 7.6% | 17.9% |
| **Needed for the required return** | | **107,000** | **56,000** |

No row has every market in it, so a good trader could earn more than any of them. The first version of this page looked at reserves only and answered
"no" too firmly. That new projects are still announced fits the right-hand column.

Earlier years, for scale (planner 2, reserves only): 336,000 in August to December 2024 and 265,500 in 2025. Those prices are gone.

## Costs used

| | Low | Middle | High | Source |
|---|---|---|---|---|
| Investment, EUR per MW (2 hours, installed) | 400,000 | 550,000 | 700,000 | [1]: 500,000 to 600,000 typical, 400,000 to 700,000 full range, about 10 MW |
| Running costs, share of investment a year | 2% | 3% | 4% | [1]: 2 to 4%; [2]: about 2% |
| Trader's fee, share of net revenue | 6% | 8% | 10% | [1]: 6 to 10% |
| Earnings lost to ageing, a year | 2% | 2% | 2% | [2]: capacity fades at most 2% a year. That earnings fade equally is our assumption |
| Life, years | 20 | 15 | 10 | [1]: new cells after 10 to 15 years; [2]: 20-year design life |
| Required return | 7% | 10% | 12% | [2]: 5 to 7% with contracted income, 10 to 15% without |

[1] WU Vienna, *Charging Ahead*, 16.4.2026 (interviews in Austria). [2] Ember, *How cheap is battery storage?*, 11.12.2025 (large projects outside China and the US).
We found no Finnish cost breakdown, so Austrian costs stand in for Finnish ones.

## What moves the answer (middle costs)

| Change | Earnings needed | Return at 2026 earnings |
|---|---|---|
| Investment 400,000 / 700,000 | 78,000 / 136,000 | 11.5% / about 0% |
| Life 20 / 10 years | 100,000 / 124,000 | 6.4% / about -1% |
| Running costs 2% / 4% | 100,000 / 114,000 | 6.1% / 2.7% |
| Market earnings rise 3% / fall 5% a year | 92,000 / 135,000 | 7.9% / -2.2% |

The build price and the direction of the market matter most. The trader's fee hardly matters.

## Why earnings may keep falling, or not

- Fingrid reported in February 2026 that more than 1,000 MW of storage was connected in Finland.
- Renewables Finland's list of June 2026 has another 995 MW under construction and about 1,700 MW with permits.
- Against that, the power exchange has no such limit. Its gap between dear and cheap hours was as wide in 2026 as in 2025 (about EUR 78 and 80 per MWh
  between the two dearest and two cheapest hours of a day). Batteries will narrow it too, but the market is far larger than the reserves.
- Clean Horizon also finds Finland below its threshold of about 110,000: https://www.cleanhorizon.com/news/where-are-battery-storage-revenues-heading-in-europe/

## Size and hours

- A bigger battery does not earn more per MW: 75,000 at 5 to 20 MW, 66,000 at 100 MW, 59,000 at 1 MW. Bigger projects are cheaper to build per MW, which is not counted here.
- Four hours of storage earn 93,600, two hours 74,800 and one hour 60,800. At middle costs the third and fourth hour must cost less than about EUR 48 per kWh to pay off.

## Limits

- The 2026 earnings come from planners designed after seeing 2026, so they are probably flattering.
- Earnings are before our EUR 20 per MWh wear charge, because the purchase price already pays for the battery. At 1.1 to 1.6 full cycles a day (planner 2),
  15 years means about 6,000 to 9,000 cycles; the three-market desk uses about 0.5 a day. Typical guarantees are 10,000 to 12,000 [2].
- The planner still limits cycling as if wear cost EUR 20, so it is a little more careful than an owner might be.
- Grid fees (about EUR 3,000 per MW a year), tax, loans, land, inflation, the building time and the battery's value at the end are left out. One extra battery is assumed not to move prices.
