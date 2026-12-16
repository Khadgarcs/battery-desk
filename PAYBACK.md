# Does a new battery pay back?

Written on 16.12.2026. Model: `src/payback.py`. Not investment advice.

**On the two reserve markets modelled here, not at 2026 prices.** With middle-of-the-range costs, a new 2-hour battery must earn about EUR 107,000 per MW
in its first year to return 10%. On past data the desk's best planner earned 83,000 in 2026, which gives a 4.5% return. From July it earned at a rate of 65,800, which loses money.
A cheaply built battery with a patient owner still works: it needs about 56,000.

| EUR per MW a year, before wear | Earnings | Return, middle costs | Return, low costs | Return, high costs |
|---|---|---|---|---|
| Aug to Dec 2024 | 336,000 | 51% | 75% | 36% |
| 2025 | 265,500 | 39% | 58% | 25% |
| 2026 to 14.12. | 83,000 | 4.5% | 14.5% | negative |
| Jul to Dec 2026 | 65,800 | about 0% | 9.8% | negative |
| **Needed for the required return** | | **107,000** | **56,000** | **181,000** |

Each row assumes that its earnings level lasts for the battery's whole life. That is why the first rows are not forecasts: those prices are gone.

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
- Against that, the day-ahead and intraday markets and mFRR are not in these numbers. A real owner would use them, so the true earnings are probably higher.
- Trade press quotes Clean Horizon's index at about EUR 78,000 per MW a year for a 2-hour battery in Finland in August 2026. That is near our 83,000,
  but it covers a different set of markets, and we have seen only quotations of it.

## Limits

- The 2026 earnings come from a planner designed after seeing 2026, so they are probably flattering. FCR only earns about 50,000.
- Earnings are before our EUR 20 per MWh wear charge, because the purchase price already pays for the battery. At 1.1 to 1.6 full cycles a day,
  15 years means about 6,000 to 9,000 cycles. Typical guarantees are 10,000 to 12,000 [2].
- The planner still limits cycling as if wear cost EUR 20, so it is a little more careful than an owner might be.
- Grid fees, tax, loans, land, inflation, the building time and the battery's value at the end are left out. One extra battery is assumed not to move prices.
