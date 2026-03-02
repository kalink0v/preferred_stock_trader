# Financial Calculation Formulas

> **Purpose of this file**: Complete specification of every financial calculation in the system.
> Any agent implementing the calculation engine (backend/calculations/) should use this as
> the single source of truth. All formulas have been verified with the project owner.
>
> Related docs: ARCHITECTURE.md (system overview), DATA_DICTIONARY.md (column definitions)

---

## Table of Contents

1. [Accumulated Dividend](#1-accumulated-dividend)
2. [Stripped Price](#2-stripped-price)
3. [Par Stripped Percent](#3-par-stripped-percent)
4. [Current Yield (CY)](#4-current-yield-cy)
5. [CY Stripped](#5-cy-stripped)
6. [Floating Rate Effective Coupon](#6-floating-rate-effective-coupon)
7. [Current Annual Amount](#7-current-annual-amount)
8. [Future Dividend Projection](#8-future-dividend-projection)
9. [Yield to Call (YTC)](#9-yield-to-call-ytc)
10. [Yield to Maturity (YTM)](#10-yield-to-maturity-ytm)
11. [YTC30 and YT30](#11-ytc30-and-yt30)
12. [Yield to Worst (YTW)](#12-yield-to-worst-ytw)
13. [Technical Indicators](#13-technical-indicators)
14. [ETF Derived Metrics](#14-etf-derived-metrics)

---

## 1. Accumulated Dividend

The dollar amount of dividend that has accrued since the last payment date.

### Formula

```
Accumulated Dividend = (Days_Elapsed / Days_In_Period) × Per_Period_Dividend
```

### Variables

| Variable | Definition |
|----------|-----------|
| `Days_Elapsed` | Calendar days from the last **payment date** to today |
| `Days_In_Period` | Calendar days between the previous payment date and the next scheduled payment date |
| `Per_Period_Dividend` | Dividend amount per period (Annual Amount / Frequency for fixed; see Section 7 for floaters) |

### Edge Cases

- **Between ex-date and payment date**: No accrual. If today is between an ex-dividend date and
  the payment date of that ex-dividend, accumulated dividend = 0. Dividend is not accrued during
  this window because the seller (not the buyer) owns the dividend.
- **Days_In_Period is variable**: Do NOT use a fixed 90 days for quarterly. Calculate the actual
  calendar days between the two payment dates. This varies (90-92 days depending on month lengths
  and leap years).
- **Suspended dividends**: If `is_suspended = true`, accumulated dividend = 0.

### Example

ABRpD: Quarterly, $0.3984 per quarter, last payment date Jan 30 2026, next payment date Apr 30 2026.
- Days_In_Period = 90 (Jan 30 to Apr 30)
- If today is Feb 24 2026: Days_Elapsed = 25
- Accumulated Dividend = (25 / 90) × 0.3984 = $0.1107

---

## 2. Stripped Price

The price adjusted for accrued (but not yet paid) dividends. Represents the "clean" price.

### Formula

```
Last Stripped = Last Price - Accumulated Dividend
```

### Notes

- Always non-negative. If Accumulated Dividend somehow exceeds Last Price (should not happen
  in practice), clamp to 0.

---

## 3. Par Stripped Percent

How the stripped price compares to par value, as a percentage.

### Formula

```
Par Stripped % = (Last Stripped / Par) × 100
```

### Notes

- A value of 100% means the stock trades at par (stripped).
- Below 100% = discount to par, above 100% = premium to par.

---

## 4. Current Yield (CY)

The annualized yield based on the current price. The formula varies based on the security type.

### Selection Logic

```python
if regime is FIXED:
    CY = CY_FIXED
elif regime is FLOATING or RESET_5Y and has a declared future dividend:
    CY = CY_DIV
elif regime is FLOATING or RESET_5Y and no declared future dividend:
    CY = CY_FLOAT
```

Rate regime is phase-aware and date-aware:
- `Fix` -> always `FIXED`
- `Float` -> `FLOATING` (when benchmark exists)
- `Fix-Float` -> `FIXED` before `call_date`, then `FLOATING`
- `Fix-Reset` -> `FIXED` before `call_date`, then `RESET_5Y`
- fallback to `fi_type` when `rate_type` is missing

### CY FIXED

```
CY_FIXED = Annual Amount / Last Price
```

Where `Annual Amount` is the annual amount stated in the prospectus (coupon × par for most).

### CY DIV

```
CY_DIV = (Dividend × Frequency) / Last Price
```

Where `Dividend` is the next declared dividend amount (if available), otherwise the last
distributed dividend amount. `Frequency` is dividends per year (4 for quarterly, 12 for monthly).

### CY FLOAT

```
CY_FLOAT = (Current Benchmark Rate + Fixed Spread) × Par / Last Price
```

Note: This uses the raw benchmark + spread (not clamped, not including ARRC) divided by price.
For the actual coupon paid, see Section 6 (Floating Rate Effective Coupon).

### Output

CY is expressed as a percentage (e.g., 9.13 means 9.13%).

---

## 5. CY Stripped

Current yield based on the stripped (clean) price, adjusted for accrued dividend.

### Formula

```
CY Stripped = (Annual Distribution - Accumulated Dividend) / Last Stripped
```

### Notes

- For fixed-rate securities: `Annual Distribution = Annual Amount`
- For floating-rate securities: `Annual Distribution` is based on the last declared dividend
  annualized (`Dividend × Frequency`), since the floating rate changes.

---

## 6. Floating Rate Effective Coupon

For securities tied to a floating benchmark (SOFR, Treasury, etc.), this computes the
current effective annual rate.

### Formula

```
Raw Rate = Current Benchmark Rate + Fixed Spread + ARRC (if applicable)
Effective Rate = clamp(Raw Rate, Min Rate, Max Rate)
```

### Variables

| Variable | Definition | Source |
|----------|-----------|--------|
| `Current Benchmark Rate` | Today's value of the benchmark | `benchmark_rates` table (from FRED API) |
| `Fixed Spread` | The spread (%) added to the benchmark after conversion to floating. Distinct from `fixed_rate` (the coupon during the initial fixed phase). | `floating_rate_params.fixed_spread` |
| `ARRC` | ARRC transition spread of 0.26161% | `floating_rate_params.arrc_value` (0 if not applicable) |
| `Min Rate` | Floor rate from prospectus | `floating_rate_params.min_rate` (null if none) |
| `Max Rate` | Cap rate from prospectus | `floating_rate_params.max_rate` (null if none) |

### Clamp Logic

```python
def clamp(rate, min_rate, max_rate):
    if min_rate is not None and rate < min_rate:
        return min_rate
    if max_rate is not None and rate > max_rate:
        return max_rate
    return rate
```

### ARRC Spread

The Alternative Reference Rates Committee (ARRC) recommended a spread adjustment of 0.26161%
when transitioning from LIBOR to SOFR. Only applies to securities that were originally
LIBOR-based. Stored as `floating_rate_params.arrc_value`.

### Per-Issue Storage

Each floating-rate security stores (in `floating_rate_params` table):
- `benchmark_type`: e.g., SOFR3M, SOFR1M, Treasury10Y
- `fixed_rate`: the coupon rate during the initial fixed period (before conversion to floating). For ABRpF: `5.442`. Equals `coupon` for pure floaters.
- `fixed_spread`: the spread (%) added to the benchmark after conversion to floating. For ABRpF: `3.6668`. This is the key input for floating yield calculations. Equals the stated coupon for pure floaters.
- `arrc_value`: 0 if not applicable, 0.26161 if LIBOR transition
- `min_rate`: floor (null if none)
- `max_rate`: cap (null if none)
- `day_count_convention`: "actual/360" for most SOFR-linked pro rata floaters, null otherwise
- `is_pro_rata`: boolean

### Example

ABRpF: SOFR3M benchmark, fixed spread = 3.6668%, ARRC = true (0.26161%), no floor, no cap.
If current SOFR3M = 4.31%:
```
Raw Rate = 4.31 + 3.6668 + 0.26161 = 8.23841%
Effective Rate = 8.23841% (no floor/cap)
```

---

## 7. Current Annual Amount

The annualized dividend amount currently being distributed.

### For Fixed-Rate Securities

```
Current Annual Amount = Annual Amount (from prospectus)
```

This is simply `Coupon × Par`. For example, a 6.375% coupon on $25 par = $1.5938/year.

### For Floating-Rate Securities

```
Current Annual Amount = Effective Rate × Par
```

Where `Effective Rate` is computed per Section 6.

### For Fix-Reset Securities (post-call)

After `call_date`, reset-rate issues use:

```
Reset Rate = T5Y + fixed_rate
Current Annual Amount = Reset Rate × Par
```

Reset anchor is `call_date`; schedule convention is every 5 years thereafter.

### For Special Tiered Reset Securities

Some symbols use multiple post-call spread eras (for example: `SOFR3M + 4.01%` until one
date, then `SOFR3M + 4.26%`, then `SOFR3M + 5.01%`).

In those cases, use `rate_reset_schedule` rows and select the active tier by valuation date:

```
Active Tier = row where effective_from <= as_of_date <= effective_to (or effective_to is NULL)
Effective Rate = Benchmark(as_of_date) + Active Tier Spread (+ ARRC / floor / cap when applicable)
```

If no schedule row exists for the symbol/date, fall back to `floating_rate_params`.

### Pro Rata Dividends (actual/360 day count)

Some SOFR-linked floaters calculate dividends on a per-day basis using actual/360:

```
Per_Period_Dividend = Effective Rate × Par × (Actual Days in Period / 360)
```

For non-pro-rata floaters, use:

```
Per_Period_Dividend = Effective Rate × Par / Frequency
```

(e.g., divided by 4 for quarterly)

---

## 8. Future Dividend Projection

Used by YTC and YTM calculations to build the cash flow series.

### For Fixed-Rate Securities

Project the known fixed dividend amount on each future payment date:

```
Future dividends = Per_Period_Dividend on each scheduled payment date until the target date
```

Payment dates are derived from `distribution_dates` and `frequency`.

### For Floating-Rate Securities (CRITICAL)

**Use the current indicated annual dividend for ALL future projections.**

```
Indicated Annual Dividend = Effective Rate × Par  (per Section 6)
Per_Period_Amount = Indicated Annual Dividend / Frequency
```

This "constant current rate" assumption is the **standard market convention** for yield
calculations on floaters. Do NOT use the last declared or historically paid dividend, because
it may be based on an outdated benchmark rate.

### For Fixed-to-Float Securities (before first float reset date)

Treat as fixed-rate until the floating leg starts. In practice, this is tracked using
`securities.rate_type = "Fix-Float"` and the security's call/reset timing:

```
Before float start: Per_Period_Amount = fixed annual amount / Frequency
After float start:  Per_Period_Amount = (Effective Rate × Par) / Frequency
```

### For Fix-Reset Securities

```
Before call_date: Per_Period_Amount = fixed annual amount / Frequency
After call_date:  Per_Period_Amount = ((T5Y + fixed_rate) × Par) / Frequency
```

For horizons that cross `call_date` (e.g., maturity beyond call), projection is split:
- fixed-period amounts before/on call boundary
- reset-period amounts after the boundary

For tiered special schedules, projection can have more than two segments:
- each payment date uses the per-period amount derived from the tier active on that date.

### Generating Payment Dates

Given `distribution_dates` (e.g., "1/30, 4/30, 7/30 & 10/30") and a start date and end date:

1. Parse the month/day pairs from distribution_dates
2. Generate all dates from start_date to end_date that match those month/day patterns
3. Handle year boundaries
4. For each date, assign the per-period dividend amount

### Partial Periods

If the security is purchased between payment dates, the first dividend received may be a
partial amount. For pro rata floaters, use actual/360 day count for the partial period.

---

## 9. Yield to Call (YTC)

The annualized return assuming the issuer redeems (calls) the security on the call date.

### Liquidation Price

For all calculations: **Liquidation Price = Par Value**. (Very rare exceptions exist for
private companies, but we always use par.)

### YTC Simple

A simplified annualized return, not accounting for time value of money.

```
YTC Simple = ((Par - Last Price + Dividends Until Call) / Years Until Call) / Last Price
```

Where:
- `Dividends Until Call` = sum of all projected dividends from today to the call date (Section 8)
- `Years Until Call` = (Call Date - Today) / 365.25

### YTC XIRR

The precise yield using the Internal Rate of Return methodology with exact dates.

**Cash flow construction:**

| Date | Cash Flow | Description |
|------|-----------|-------------|
| Today (settlement) | `-Last Price` | Purchase cost (negative) |
| Each payment date | `+Per_Period_Dividend` | Dividend received (positive) |
| Call Date | `+Par + Final Dividend` | Redemption at par + last dividend (positive) |

**XIRR solver:**

Find the rate `r` such that the Net Present Value of all cash flows equals zero:

```
NPV = sum( CF_i / (1 + r) ^ ((date_i - date_0) / 365) ) = 0
```

Implementation uses `scipy.optimize.brentq` (or Newton's method) to solve for `r`.

### Notes

- YTC is only calculated if `call_date` exists and is in the future.
- If `call_date` is in the past, YTC is null (use YTC30 30-day raw return for short-horizon context -- see Section 11).
- Express as percentage (e.g., 30.0171 means 30.0171%).

---

## 10. Yield to Maturity (YTM)

Same concept as YTC but assumes the security is held until maturity instead of being called.

### YTM Simple

```
YTM Simple = ((Par - Last Price + Dividends Until Maturity) / Years Until Maturity) / Last Price
```

### YTM XIRR

Same XIRR methodology as YTC, but:
- End date = Maturity Date (instead of Call Date)
- Cash flows run to maturity
- Final payment = Par + Final Dividend at maturity

### Notes

- YTM is only calculated if `maturity_date` exists (baby bonds and term preferreds have
  maturity dates; perpetual preferreds do not).
- Many traditional preferred stocks are perpetual -- they have no maturity date, so YTM = null.

---

## 11. YTC30 and YT30

### YTC30

YTC30 is a **non-annualized 30-day raw return**. It answers:
"What is my percentage gain/loss if this is redeemed at par in 30 days?"

```
Assumed redemption date = Today + 30 days (always)
Build cash flows to that date (purchase, interim dividends, redemption + final accrual)
YTC30 = ((Total Inflows - Last Price) / Last Price) × 100
```

### YT30

Annualized 30-day yield variant (used in later YTW calculations):

```
YT30 = ((Par - Last Price + Dividend Until 30 Days) / (30 / 365.25)) / Last Price
```

### Dividend Until 30 Days

The total dividend amount the shareholder would receive if redeemed in 30 days.

---

## 12. Yield to Worst (YTW)

The most conservative yield -- the lowest yield the investor can expect under any scenario.

### Formula

```
YTW = min(YTC, YTM, YT30, CY)  -- ignoring null values
```

### Notes

- This is the **industry standard** approach: compute all available yields, take the minimum.
- Only non-null values participate. If a security has no call date, YTC is null and excluded.
- If a security has no maturity date, YTM is null and excluded.
- CY is always available (as long as the security is paying dividends), so YTW always has at
  least one candidate.
- **Previous (incorrect) approach was**: pick the first non-null in a fixed priority order depending
  on whether price is above/below par. The correct approach is simply the minimum.

---

## 13. Technical Indicators

### RSI (Relative Strength Index) -- 14-day

Standard RSI calculation:

```
1. For each of the last 14 trading days, compute daily price change
2. Average Gain = mean of positive changes over 14 days
3. Average Loss = mean of absolute negative changes over 14 days
4. RS = Average Gain / Average Loss
5. RSI = 100 - (100 / (1 + RS))
```

RSI ranges from 0 to 100. Above 70 = overbought, below 30 = oversold.

### 52-Week High/Low Percentage

Where the current price sits within its 52-week range:

```
52W HL% = (Last Price - 52W Low) / (52W High - 52W Low)
```

Result is 0 to 1 (or 0% to 100%). 1.0 means at the 52-week high, 0.0 means at the low.

### VWAP 30 (Volume-Weighted Average Price, 30 days)

```
VWAP 30 = sum(Price_i × Volume_i for last 30 trading days) / sum(Volume_i for last 30 trading days)
```

### Spread

```
Spread = Best Ask Price - Best Bid Price
```

Sourced from real-time quote data.

---

## 14. ETF Derived Metrics

Calculated from the `etf_holdings` daily snapshots.

### ETF Shares Held

Raw share count from each ETF's daily holdings report. Stored directly in `etf_holdings.shares`.

### ETF % of Issue

What percentage of the total outstanding shares are held by a given ETF:

```
ETF % of Issue = (ETF Shares Held / Total Issue Count) × 100
```

`Total Issue Count` comes from the `securities.issue` field (total shares outstanding for the
preferred issue).

### ETF Market Value

Market value of the ETF's position in this security:

```
ETF MV = ETF Shares Held × Last Price
```

### ETF 10-Day Deltas

An array of the daily share count changes over the last 10 trading days. Displayed as a
mini column chart in the screener.

```
Delta_day = Shares_today - Shares_yesterday
```

Store as a JSONB array of 10 values, e.g., `[500, -200, 0, 0, 100, -50, 0, 300, 0, -100]`.

### ETF % Volume

How much of the day's trading volume was attributable to ETF rebalancing:

```
ETF % Volume = (sum(abs(Delta) for each of 14 ETFs) / Daily Volume) × 100
```

This sums the absolute value of share deltas across all 14 tracked ETFs for a given symbol
on a given day, divided by that day's total trading volume.

---

## Summary of Calculation Dependencies

```mermaid
graph TD
  Price[Last Price] --> AccumDiv[Accumulated Dividend]
  Dividends[Dividend Data] --> AccumDiv
  AccumDiv --> StrippedPrice[Last Stripped]
  Price --> StrippedPrice
  StrippedPrice --> ParStripped[Par Stripped %]

  Price --> CY_FIXED[CY FIXED]
  AnnualAmt[Annual Amount] --> CY_FIXED
  Dividends --> CY_DIV[CY DIV]
  Price --> CY_DIV
  Benchmark[Benchmark Rate] --> CY_FLOAT[CY FLOAT]
  FloatParams[Float Params] --> CY_FLOAT
  Price --> CY_FLOAT

  CY_FIXED --> CY[CY Selection Logic]
  CY_DIV --> CY
  CY_FLOAT --> CY

  AccumDiv --> CY_Stripped[CY Stripped]
  StrippedPrice --> CY_Stripped

  Benchmark --> EffRate[Effective Rate]
  FloatParams --> EffRate
  EffRate --> CurrentAnnual[Current Annual Amount]

  Price --> YTC[YTC Simple + XIRR]
  FutureDivs[Future Dividend Projection] --> YTC
  CurrentAnnual --> FutureDivs
  AnnualAmt --> FutureDivs

  Price --> YTM[YTM Simple + XIRR]
  FutureDivs --> YTM

  Price --> YT30[YT30 / YTC30]
  FutureDivs --> YT30

  YTC --> YTW[YTW = min of all]
  YTM --> YTW
  YT30 --> YTW
  CY --> YTW

  Price --> RSI[RSI 14]
  PriceHistory[Price History] --> RSI
  PriceHistory --> VWAP[VWAP 30]
  PriceHistory --> HL52[52W HL%]
  Quote[Bid/Ask Quote] --> Spread[Spread]

  ETFHoldings[ETF Daily Shares] --> PctIssue[ETF % of Issue]
  Issue[Issue Count] --> PctIssue
  ETFHoldings --> MV[ETF Market Value]
  Price --> MV
  ETFHoldings --> Deltas[ETF 10-Day Deltas]
  Deltas --> PctVol[ETF % Volume]
  Volume[Daily Volume] --> PctVol
```

---

## Recalculation Triggers

| Event | What to Recalculate |
|-------|-------------------|
| Price update (every 1-5 min) | CY, CY Stripped, Stripped Price, YTC, YTM, YT30, YTW, RSI, VWAP, 52W HL%, Spread, ETF MV |
| Benchmark rate update (daily) | Effective Rate, Current Annual Amount, CY FLOAT, all yield calcs for floating-rate securities |
| New dividend declared | Accumulated Dividend, CY DIV, all future dividend projections, YTC, YTM, YT30, YTW |
| ETF holdings update (daily) | ETF % of Issue, ETF MV, ETF Deltas, ETF % Volume |
| New trading day | Accumulated Dividend (days elapsed changes), Days to Ex-Dividend |
