<h1 align="center">Filing Risk Review</h1>
<p align="center">Compare two annual reports, find evidence of a financial consequence and test whether it changes a forecast.</p>
<p align="center">
  <a href="https://raymond-xu-1.github.io/annual-risk-watchlist/"><strong>Explore the results ↗</strong></a> &nbsp; | &nbsp;
  <a href="docs/walkthrough.md">Run a filing review</a> &nbsp; | &nbsp;
  <a href="docs/input-guide.md">Bring your own inputs</a> &nbsp; | &nbsp;
  <a href="docs/experiments.md">Experiment index</a> &nbsp; | &nbsp;
  <a href="NOTICE.md">Rights and contact</a>
</p>

[![Aggregate study with interactive reading budgets and forecast comparisons](docs/assets/explorer.png)](https://raymond-xu-1.github.io/annual-risk-watchlist/)

**Would you still ask about tariff costs if overall gross margin rose?** An analyst who checks the product line separately may find a different trend. The [Annual Risk Watchlist](skills/annual-risk-watchlist/SKILL.md) connects a warning in Item 1A of a 10-K to management's explanation in Item 7 and financial evidence in Item 8. The experiments ask whether those clues also help allocate reading time or improve volatility estimates.

| Research question | Historical finding | Test it |
|---|---|---|
| **1. Financial risk assessment** — Has a previously possible risk affected the company? | 150 filings, 119 consecutive pairs. Of these, 55 were marked Yes, 51 No and 13 Review. | [Check a filing pair](docs/walkthrough.md) |
| **2A. Filing prioritization** — What would an analyst read first? | With 20 slots and a word limit, the disclosure ranking found 12 positive cases. Two simple alternatives each found nine. Removing the word limit erased the lead over changed sentences. | [Change the budget](https://raymond-xu-1.github.io/annual-risk-watchlist/#queue) |
| **2B. Volatility forecasting** — How much did the evidence add? | The full first-month model revision reduced mean absolute error by 10.56%. Event indicators alone contributed 0.24% against the revised price model. The original consensus policy underperformed the benchmark on 55 external firms. | [Compare the models](https://raymond-xu-1.github.io/annual-risk-watchlist/#forecast) |

## Run it locally

Clone this repository or extract the source ZIP. From its root, run the evidence checks and build the aggregate website. These commands need only Python 3.11+.

```sh
python3 -B scripts/self_test.py
python3 -B scripts/verify_explorer.py --build ../study.html
```

Open `../study.html` in a browser. The verifier tests six forecast panels, 63 policy comparisons and seven changes in forecast error. Use a new output path for each build.

### Run all three phases on a small example

The example generates fictitious filings, prices and decisions locally. After installing dependencies, the analysis runs offline without an API key. On macOS or Linux use

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -B scripts/study.py demo ../example-run
python -B scripts/robustness.py ../example-run
python -B scripts/test_release.py
```

The demo creates 60 synthetic filings, 48 comparisons, 63 reading-policy results and 66 scored case windows. Inspect `summary.json`, `policies.csv`, `forecasts.csv` and `paired_checks.csv` in the output directory. The example checks the mechanics. The historical findings above come from separate research runs.

### Reproduce the analysis

| Goal | Starting point | What you need |
|---|---|---|
| Verify quotations and financial calculations | [WorkSwarm instructions](skills/annual-risk-watchlist/SKILL.md), [worked case](docs/walkthrough.md) | Two public filings and a configured agent for new readings |
| Run a new historical study | [Input guide](docs/input-guide.md) and [filing references](examples/filing_links.json) | Authorized local filings, decisions and adjusted closes |
| Inspect experiments and rerun a frozen study | [Experiment index](docs/experiments.md) and [analysis source](research/) | Corresponding archived inputs for each historical test |
| Understand the headline numbers | [Method and sample guide](docs/methods.md) and [aggregate verifier](scripts/verify_explorer.py) | This repository for arithmetic checks |

The release includes code, public document references and aggregate results. It excludes raw market data, underlying filings, case-level judgments, model transcripts and personal records. Exact historical re-estimation depends on the original price vintage and saved readings. A new model run can select different evidence. The aggregate website cannot reconstruct the underlying observations.

## Project and contact

The filing workflow uses [openJiuwen / JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm). AI tools assisted with programming, document review and writing. Keep credentials, private inputs and generated results outside the repository.

**For educational purposes only.** This research provides no investment advice. For questions, corrections or permission requests, contact [zxucz@connect.ust.hk](mailto:zxucz@connect.ust.hk).

© 2026 Filing Risk Review. All rights reserved for original materials. [Rights and third-party attribution](NOTICE.md).
