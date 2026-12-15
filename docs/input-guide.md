# From public documents to a private study

[Project home](../README.md) / [Worked financial review](walkthrough.md) / [Historical checks](experiments.md)

## 1. See a complete input directory

Use the [installation instructions](../README.md) first. From the repository root, choose unused output names and run

```sh
python -B scripts/study.py demo ../example-run
python -B scripts/study.py run ../repeat-run --source ../example-run/synthetic
python -B scripts/robustness.py ../repeat-run
```

Compare the two `summary.json` files. The second run reads only the synthetic source directory. Copy its structure to another directory for your own research. The synthetic labels and prices serve only as software fixtures. No historical text, prices or model credentials are required.

## 2. Identify filings and verify dates

The [reference file](../examples/filing_links.json) lists SEC primary-document URLs by sample. It contains no downloaded filings or decisions. Start with one issuer.

```sh
python -B scripts/filings.py ../private/filings --sample dow --prefix AMZN-
```

Open the resulting inspection CSV. Place each primary document in the same directory under its document key with a `.htm` extension and repeat the command. Alternatively, set `SEC_USER_AGENT` locally to your application name and valid contact email and supply `--fetch` to request missing files from the SEC. Respect [SEC access guidance](https://www.sec.gov/about/developer-resources) and stop on denial. The helper checks the host, avoids redirects and delays requests. It works offline by default. Other lists are `external` and `subsequent`.

Check the CIK, accession, filing date and period on [EDGAR](https://www.sec.gov/edgar/search/). A year key alone cannot establish annual continuity. Inspect the opening and ending of Item 1A and any continuation across pages. Resolve truncations, duplicates and table-of-contents matches before reading. The helper leaves existing text intact. Extract a revised source in a fresh directory.

Build UTF-8 CSV files in `../private`. Keep the first row of each file as its header. Use ISO dates (YYYY-MM-DD) and paths relative to this directory.

| File | Required columns | Notes |
|---|---|---|
| `filings.csv` | `document,ticker,year,period_end,filed,section,html` | Document key `TICKER-YYYY`. Point to the complete Item 1A text and original HTML. Use the filing date as the information date. |
| `decisions.csv` | `case,decision,candidates` | Case key `TICKER-YYYY-YYYY`. One decision per adjacent pair that passes the period check. Give the relative path to a separate evidence CSV. |
| Each evidence CSV | `risk,decision,earlier_anchor,later_anchor,reason_en` | At least one candidate. Both quotations must be verbatim. Quote CSV fields containing punctuation correctly. |
| `prices/TICKER.csv` and `prices/SPY.csv` | `date,adjusted_close` | Unique ascending trading dates, positive finite values, consistent adjustment method. |

## 3. Record a reading before seeing outcomes

For panel labels use only the two full Item 1A sections and their metadata. A model or a human reader can follow the instructions below. Preserve the raw response privately with the prompt, source hashes, model version, timestamp and any corrections. Do not supply later filings, price histories or previous votes.

> Compare the two complete risk sections. Identify a specific operating or financial consequence that was possible in the first filing. Search the entire first filing section for prior occurrence, including synonyms. Check whether the second section newly confirms the same consequence for this company. Record yes when it does, no when no qualifying conversion is found, or review when the evidence is unresolved. Distinguish a new warning, a repeated loss and a confirmed effect. Give an exact passage from each section and a short reason for every candidate. Save one filing decision separately. Record one financial measure that could resolve remaining uncertainty.

Only use `yes`, `no` or `review` in the CSV. A positive filing needs a supported positive candidate. For a separate financial investigation, preserve the first pass before using [the watchlist](../skills/annual-risk-watchlist/SKILL.md) to reconcile Items 7 and 8. The text checker verifies quotations. It cannot decide materiality or causation.

## 4. Add prices and run the panel

The research used adjusted closes for equities and SPY from [Yahoo Finance](https://finance.yahoo.com/). Obtain histories through a service you are authorized to use. Keep the download date and adjustment convention. Use the same session calendar and inspect splits, dividends, ticker changes and missing sessions. Some extended analyses also use [Cboe VIX history](https://www.cboe.com/tradable_products/vix/vix_historical_data/). The core panel uses prices directly. No purchased volatility series is necessary for this workflow.

The study calendar uses trading dates from SPY. Supply at least 253 closes strictly before each filing for the longest baseline, the last close on or before the filing, and 63 following sessions. Allow additional history for the training grid, which begins in 2021. The first 21 returns and the next 42 returns are separate targets. Use a complete panel without pending outcomes for this entry point.

```sh
python -B scripts/study.py run ../research-run --source ../private
python -B scripts/robustness.py ../research-run
```

This implementation preserves the study's dates. Include multiple issuers, positive and negative decisions, at least four comparable headings for forecast eligibility, and enough completed training cases to score windows before 2025 and in both 2025 and 2026. A single pair is suitable for the [watchlist](walkthrough.md). It cannot fit these comparisons. Period gaps outside 300–430 days are excluded. Missing prices halt a run. An unresolved label remains available to the reading queue and is excluded from the definite-label forecasts. Check `inputs/panel.csv` for eligibility, `inputs/excluded.csv` if present, then inspect `policies.csv` and `forecasts.csv`. In every scored row, the last training outcome must precede the forecast date.

## 5. Test the consensus rule separately

Create `votes.csv` with columns `case,ticker,filed,partition,lead,alpha,beta,stage,amount,driver`. An optional `price_file` points inside `prices/` for a specific vintage. Use disjoint issuers in `train` and `test`. Training uses the original lead reading. For each test pair, obtain two further independent readings in separate contexts using the same source-only instructions. Keep all three votes hidden from each other until saved. Enter one of the three labels for each vote.

The lead's stage is 0 for negative or unresolved readings, 1 for an event, 2 for an operating effect and 3 for a financial effect. The amount field is a 0/1 monetary-evidence indicator. For positive cases use `policy`, `legal`, `operations`, `commercial`, `macro` or `technology`. The historical training set permits multiple drivers separated by `|`. Use a single primary driver for each positive test case. Otherwise leave the driver empty and use zeros for the stage and amount.

```sh
python -B scripts/consensus.py ../private ../private/votes.csv
```

The forecast is made after trading day 21, using at least 15 earlier training outcomes completed strictly before that date. Compare rolling prices, always adjusting, adjusting on unanimity and the inverse rule. The script reports mean absolute errors in annualized percentage points. It reads saved decisions and never calls a model. Keep the two test readers' votes and every case-level output private.
