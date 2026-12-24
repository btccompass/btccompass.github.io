# Backtest: would these rules have worked?

Data from **2011-07-02** to **2026-12-23**, run 2026-12-24 23:57 UTC | 2026-12-24 06:57 PM EST.  
15 of 19 indicators can be tested. Left out: RHODL proxy* (no free data), Reserve Risk proxy* (no free data), BTC Dominance (no free history), Altcoin Season Index (free data only allows a survivor-biased rebuild).

[Back to the dashboard](README.md)

## Read this first

- The thresholds were chosen by people who had **already seen this price history**. Results like these flatter any such rule; the future will probably be worse.
- CBBI history is recalculated with hindsight, and so is the Ahr999 price model. A test without CBBI is in the stress table.
- Bitcoin has had very few full cycles. A handful of BUY periods is not statistical proof.
- Money supply is delayed 8 weeks to mimic publication; later revisions are not removed.

## Self-checks

| Check | Result |
|---|---|
| No future data used (26 dates rebuilt with later data deleted) | PASS |
| Backtest equals live bot calculations (312 comparisons) | PASS |
| Two independent BTC price sources agree (4481 days) | PASS: typical gap 0.15%, days over 5% apart: 1 |

## How often each signal appeared

| Signal | Days | Share of days |
|---|---|---|
| BUY | 279 | 5% |
| HOLD | 5306 | 94% |
| SELL | 69 | 1% |

Indicators available per day ranged from 10 to 15. With fewer available, 10 votes is harder to reach.

## What happened after each signal

Returns are measured from the day after the signal. "All days" is what you got by picking any day.

| Days | 90d median | 90d up | 180d median | 180d up | 1y median | 1y up |
|---|---|---|---|---|---|---|
| BUY days | +6% | 60% | +52% | 83% | +76% | 100% |
| HOLD days | +11% | 60% | +32% | 64% | +88% | 70% |
| SELL days | -27% | 29% | -32% | 9% | -56% | 20% |
| All days | +10% | 59% | +32% | 64% | +85% | 71% |

**Luck test:** the BUY pattern was slid to 5,000 random dates. This is the share of slides that did at least as well on average (under 5% is hard to put down to luck).

| Horizon | Luck does as well |
|---|---|
| 90 days | 62% |
| 180 days | 45% |
| 365 days | 57% |

## Every BUY period

BUY days less than 30 days apart count as one period. "Worst further fall" is the largest drop below the entry price in the following year.

| From | To | Signal days | Entry | After 90d | After 180d | After 1y | Worst further fall |
|---|---|---|---|---|---|---|---|
| 2011-10-21 | 2011-11-23 | 17 | $3 | +106% | +63% | +269% | -33% |
| 2014-10-07 | 2014-10-07 | 1 | $353 | -19% | -28% | -31% | -50% |
| 2014-12-17 | 2015-02-26 | 40 | $311 | -18% | -19% | +49% | -43% |
| 2015-04-24 | 2015-04-29 | 3 | $226 | +27% | +21% | +103% | -7% |
| 2015-08-24 | 2015-08-24 | 1 | $222 | +46% | +98% | +162% | +0% |
| 2018-11-20 | 2019-02-07 | 64 | $4,602 | -14% | +73% | +66% | -30% |
| 2020-03-12 | 2020-03-18 | 6 | $5,564 | +68% | +84% | +1001% | -10% |
| 2022-06-13 | 2022-12-31 | 126 | $22,207 | +1% | -23% | +13% | -29% |
| 2026-12-03 | 2026-12-23 | 21 | $45,358 | n/a | n/a | n/a | -5% |

## Every SELL period

| From | To | Signal days | Entry | After 90d | After 180d | After 1y | Worst further fall |
|---|---|---|---|---|---|---|---|
| 2013-04-06 | 2013-04-09 | 4 | $163 | -59% | -25% | +175% | -59% |
| 2013-11-21 | 2013-12-13 | 16 | $803 | -30% | -38% | -56% | -60% |
| 2017-11-04 | 2017-12-20 | 24 | $7,407 | +24% | +31% | -13% | -20% |
| 2021-01-02 | 2021-02-22 | 25 | $32,782 | +76% | +3% | +42% | -9% |

## Following the signals with money

Start in cash, buy everything on BUY, sell everything on SELL, 0.25% cost per trade. Taxes and interest on cash are ignored.

| Approach | Money multiplied by | Per year | Worst drop |
|---|---|---|---|
| Follow the signals | 16,045.6x | +87% | -66% |
| Buy and hold from the start | 3,055.3x | +68% | -86% |
| Buy and hold from the first BUY (2011-10-21) | 14,894.3x | +88% | -84% |

Trades: 7. Share of time holding BTC: 72%.

**Saving $1 a day** (value at the end per $1 put aside):

| Plan | Value per $1 |
|---|---|
| Buy bitcoin every day | $834.23 |
| Hold savings as cash, buy only on BUY days | $435.16 |

## Stress tests

A sound rule should give similar answers when its settings are nudged.

| Version | BUY days | SELL days | BUY periods | 1y median after BUY | 1y up | Money x | Worst drop |
|---|---|---|---|---|---|---|---|
| **Your rules** | 279 | 69 | 9 | +76% | 100% | 16,045.6x | -66% |
| 8 votes needed | 627 | 190 | 12 | +103% | 99% | 2,053.6x | -58% |
| 9 votes needed | 438 | 140 | 13 | +98% | 99% | 9,598.8x | -66% |
| 11 votes needed | 191 | 30 | 5 | +71% | 100% | 603.9x | -66% |
| 12 votes needed | 113 | 2 | 7 | +59% | 100% | 1,250.2x | -77% |
| 10/19 share of available votes | 663 | 257 | 13 | +119% | 99% | 1,017.7x | -66% |
| Thresholds 20% looser | 802 | 383 | 12 | +84% | 93% | 2,270.3x | -58% |
| Thresholds 10% looser | 564 | 231 | 9 | +86% | 98% | 5,401.0x | -66% |
| Thresholds 10% stricter | 107 | 7 | 7 | +66% | 100% | 943.0x | -77% |
| Thresholds 20% stricter | 47 | 0 | 5 | +59% | 100% | 223.4x | -83% |
| Without CBBI | 192 | 34 | 5 | +71% | 100% | 619.2x | -66% |
| Without money and market comparisons | 164 | 30 | 6 | +56% | 100% | 603.9x | -66% |

## By market era

| Era (starts in cash) | BUY days | SELL days | 1y median after BUY | Follow signals | Buy and hold |
|---|---|---|---|---|---|
| Before 2018 | 62 | 44 | +76% | 1,072.4x | 920.3x |
| 2018 to 2021 | 70 | 25 | +121% | 7.1x | 3.4x |
| 2022 onwards | 147 | 0 | +44% | 2.1x | 1.0x |

## Each indicator on its own

Median 1-year return after the days it voted VALUE or RISK.

| Indicator | History from | VALUE days | 1y after VALUE | RISK days | 1y after RISK | 1y after any day |
|---|---|---|---|---|---|---|
| MVRV Ratio | 2011-07-02 | 14% | +122% | 12% | +11% | +85% |
| NUPL | 2011-07-02 | 14% | +122% | 3% | -22% | +85% |
| Puell Multiple | 2011-07-17 | 5% | +97% | 11% | +13% | +86% |
| Mayer Multiple | 2011-07-02 | 17% | +56% | 5% | -23% | +85% |
| 200-Week MA Heatmap | 2014-05-17 | 9% | +121% | 17% | -34% | +64% |
| 2-Year MA Multiplier | 2012-07-16 | 28% | +115% | 5% | -52% | +75% |
| Ahr999 Index | 2011-07-02 | 14% | +129% | 10% | -29% | +85% |
| RSI (14-Day) | 2011-07-02 | 4% | +54% | 9% | +164% | +85% |
| RSI (14-Week) | 2011-11-14 | 8% | +63% | 7% | +124% | +85% |
| Pi Cycle (111d / 2x350d) | 2011-07-02 | 80% | +98% | 8% | -36% | +85% |
| CBBI | 2011-07-02 | 20% | +120% | 10% | -29% | +85% |
| BTC vs S&P 500 (90d) | 2011-07-02 | 22% | +36% | 22% | +72% | +85% |
| Fear & Greed | 2018-02-01 | 22% | +30% | 9% | +16% | +39% |
| US M2 YoY | 2011-07-02 | 64% | +147% | 8% | +122% | +85% |
| DXY / 50d SMA | 2011-07-02 | 44% | +127% | 5% | +57% | +85% |

## Indicators that mostly repeat each other

1.00 means two indicators always vote the same way.

| Pair | Overlap |
|---|---|
| MVRV Ratio + NUPL | 0.82 |
| 2-Year MA Multiplier + Ahr999 Index | 0.69 |
| MVRV Ratio + CBBI | 0.68 |
| NUPL + CBBI | 0.67 |
| MVRV Ratio + Puell Multiple | 0.63 |
| MVRV Ratio + 2-Year MA Multiplier | 0.62 |
| Mayer Multiple + BTC vs S&P 500 (90d) | 0.61 |
| Puell Multiple + Ahr999 Index | 0.61 |

Daily detail: [backtest_signals.csv](backtest_signals.csv) · On-chain data: Coin Metrics Community (CC BY-NC 4.0) · Not financial advice.
