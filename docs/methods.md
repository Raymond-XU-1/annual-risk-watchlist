# Reproducing the filing study

[Project home](../README.md) / [Explore results](https://raymond-xu-1.github.io/annual-risk-watchlist/) / [Run the watchlist](walkthrough.md)

## Verify the aggregate page

Run `python3 -B scripts/verify_explorer.py --build ../study.html` from the repository root. You can check an existing local copy with `python3 -B scripts/verify_explorer.py ../study.html`. Both work in an extracted source ZIP. The script checks the field list, fixed summaries, seven changes in MAE and the standalone page. A holder of the original offline extracts can add `--paper /path/to/archive/Paper` to recompute the aggregates from individual observations.

For a full calculation with new data, see [input preparation](input-guide.md). For historical checks, see the [experiment index](experiments.md).

## 1. Read the filing

The fixed Dow roster contributes 150 annual 10-K records across five fiscal-year keys. One proposed comparison spans 728 days. Excluding that gap leaves 119 consecutive pairs. Use the [filing references](../examples/filing_links.json) to confirm fiscal period ends against SEC filings. The fixed roster can introduce selection bias.

| Judgment | Interpretation | Pairs |
|---|---|---:|
| Yes | The later risk section confirms a company consequence previously described as possible. | 55 |
| No | The review found no qualifying transition. | 51 |
| Review | The evidence was unresolved. | 13 |

In-depth cases use Item 7 and Item 8 to assess timing, magnitude and interpretation after the first pass. The full-panel event labels rely on Item 1A. A matching quotation can still support the wrong inference. An author check agreed with the two-of-three majority on 10 of 12 selected split votes. This measures agreement on disputed cases. It cannot establish population accuracy.

## 2. Compare reading policies

The later evaluation contains 49 arrivals with 20 Yes, 23 No and six Review judgments. The actual sequence restricts when a filing becomes eligible. The 40% policy allows 20 selections across the evaluation window. The additional word constraint allows 439,490 words.

| Policy | Positive cases with both limits | Words read | Positive cases with slots alone |
|---|---:|---:|---:|
| Disclosure score | 12 | 427,066 | 15 |
| Count changed sentences | 9 | 426,712 | 15 |
| Rank prior volatility | 9 | 428,214 | 11 |

Choose [Reading queue](https://raymond-xu-1.github.io/annual-risk-watchlist/#queue) and change the constraints. The lead over changed sentences disappears when the word limit is removed. Word counts approximate workload. Actual analyst time and investment returns were not measured.

## 3. Keep the forecast target fixed

Underlying historical inputs include adjusted closes from [Yahoo Finance](https://finance.yahoo.com/) for individual stocks and SPY. The shared explorer reports aggregate errors. One observation represents one company and one filing. Day zero is the filing date.

| Panel | Quantity forecast | Coverage |
|---|---|---|
| First month | Change in annualized stock volatility versus the pre-filing measure, less the analogous change for SPY, over trading days 1–21 | 98 pairs across 30 firms |
| Months two and three | Annualized stock volatility over days 22–63 | 95 pairs across 30 firms |
| Price update | Same later target at two forecast dates, the filing date and day 21 | 219 matched pairs from 91 firms, 224 with prices alone |
| Balanced external | Same later target across four filing years with fixed company membership | 120 observations across 30 external firms |
| Transfer | Annualized downside volatility over days 22–63, predicted on day 21 | 55 external firms |

The 119 historical pairs include 13 uncertain readings. Among the 106 definite cases, eight lack sufficient completed training outcomes for the short window and eleven for the longer window. The listed panels overlap. Adding their counts would overstate the evidence.

### Recreate an error comparison

For each case, take the absolute difference between realized and forecast volatility. Average these differences in annualized percentage points. For a common set of cases, percentage saving equals `100 × (1 − new MAE / reference MAE)`. Compute from full precision before rounding. A reduction in error says nothing by itself about the direction of realized volatility.

1. [Full revision](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) compares the earlier evidence model with revised price handling plus event indicators. First-month error moves from 5.820 to 5.205, a 10.56% saving.
2. [Event flags only](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) holds revised price handling fixed. MAE moves from 5.218 to 5.205, a 0.24% saving. The pooled error gives equal weight to cases. Omitting 2025 reverses the incremental gain.
3. [Months two and three](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) compares a 63-day price baseline with the same model plus filing text. MAE moves from 8.136 to 8.056, a 0.97% saving.
4. [Day-21 update](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) adds one month of prices to the information set. The matched gain is 10.07%. The balanced panel also shows 10.56% after rounding, a separate timing comparison.
5. [External transfer](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) tests agreement among three AI readings. A split vote retains the price forecast. Unanimity permits the correction. With the rolling benchmark, error rises from 10.419 to 10.598. The [bounded variant](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) caps the size of the change at 10% of a price regression estimate. It reduces MAE from 8.967 to 8.828.

Downside volatility is the square root of 252 times the mean of squared negative daily returns, treating all nonnegative days as zero and retaining them in the denominator. The transfer outcomes occupy only two connected periods of overlapping dates. Searching many specifications raises selection risk. An independent test needs new market periods and decisions saved before returns are known.

[Educational use and contact](../NOTICE.md)
