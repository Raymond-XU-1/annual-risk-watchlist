# Annual risk watchlist

An analyst preparing for an earnings call can compare consecutive 10-Ks, check what management says about a risk and trace reported figures to the accounts. This component produces an English watchlist with supporting quotations, financial metrics and follow-up questions. The separate forecasting study uses Item 1A across companies. No price feed or broker account is needed here.

## Try the checker offline

Start in this directory. Use Python 3.10 or later. The checker and its synthetic self-test use the standard library.

```sh
python3 -B scripts/self_test.py
```

The test creates fictional inputs in a temporary directory. It accepts two valid workflows and rejects 11 invalid cases, including a missing baseline, fabricated evidence and altered amounts. It checks the software. A separate WorkSwarm run demonstrates the agent.

## Prepare the Home Depot example

Download the original annual filing documents from SEC EDGAR. Create `raw/` and save the linked HTML files there using the filenames below. Use the filing HTML with inline XBRL, since viewer wrappers and PDFs lack the expected data structure.

| Fiscal year | Period end | Filing date | File |
|---|---|---|---|
| 2022 | 2023-01-29 | 2023-03-15 | [hd-20230129.htm](https://www.sec.gov/Archives/edgar/data/354950/000035495023000059/hd-20230129.htm) |
| 2023 | 2024-01-28 | 2024-03-13 | [hd-20240128.htm](https://www.sec.gov/Archives/edgar/data/354950/000035495024000062/hd-20240128.htm) |

Use a Python environment with `lxml` for the preparation step. On macOS or Linux, run the following from this directory after saving the filings.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install lxml
python3 scripts/prepare.py examples/home-depot.json raw/hd-20230129.htm raw/hd-20240128.htm
```

The script checks issuer identity, fiscal years, consolidated annual USD facts and section boundaries. It creates six text files, two rows of financial inputs and `inputs/HD-2022-2023/case.json`. It stops if that directory already exists. For a repeated agent run, reuse the prepared sources with a fresh output directory. For new source preparation, use a clean copy.

## Run in WorkSwarm

Open this directory as the workspace. Load `skills/annual-risk-watchlist/SKILL.md` in the Skills interface or ask the agent to read it directly. WorkSwarm needs a configured model and access to local files and Python. Keep private documents and credentials outside this directory. Paste the following into a fresh conversation.

> Read skills/annual-risk-watchlist/SKILL.md and execute it in English for inputs/HD-2022-2023/case.json as of the later filing date. Use only the supplied sources. Create runs/HD-2022-2023 or choose a new suffix if it exists. Read both full Item 1A texts first and save up to three priorities, exact quotes and uncertainties in item1a_only.md before opening Items 7 and 8 or kpis.csv. Preserve this first pass. Compare both years of MD&A and financial statements. Find the consolidated amounts independently in Item 8 before checking the KPI reference. Save watchlist.csv, metrics.csv and review.md in the same new folder. Run python3 scripts/check.py inputs/HD-2022-2023/case.json runs/HD-2022-2023 --require-baseline using your actual run folder. Return the checker output and one example of how the extra evidence changed or confirmed an initial judgment. Note any unresolved issue and any corrections.

For the first run, repeat the check locally with the following command.

```sh
python3 scripts/check.py inputs/HD-2022-2023/case.json runs/HD-2022-2023 --require-baseline
```

Expect two fiscal years and four verified annual metric values. Quote and watchlist counts depend on the evidence. Divide consolidated gross profit and operating income by net sales, multiply by 100 and round once to two decimals. Compute year-over-year percentage-point changes using the unrounded rates.

The checker verifies literal quotes, section IDs, fiscal-year references and arithmetic against the supplied KPI data. It verifies file hashes for manifests produced by this version of the preparer. Older manifests without hashes still work. The flag requires a nonempty first-pass file. Omit it only for a workflow without a requested baseline. Preserve the conversation or recording to show reading order, tool calls, corrections and the model and WorkSwarm versions displayed. A reader must judge financial relevance, timing, causal attribution and coverage of the source material. Matching hashes establish consistency with the prepared files, not independent validation of the filing.

## Verify the Home Depot margins independently

In the Home Depot example, run this additional check after the main checker. If you used a different output folder, replace the last argument.

```sh
python3 -B verify_filings.py inputs/HD-2022-2023 runs/HD-2022-2023
```

This check reads the two Item 8 earnings statements directly. It compares the 2022 figures with the comparative column for 2023, reconciles operating income to gross profit less expenses and checks both annual margins against the run. It also locates each saved quotation in its source. The statement layout and fiscal years in this check are specific to this Home Depot example. Adapt the statement parser before applying it elsewhere.

Keep local data and outputs in a private working copy. Share only the supplied source files, example descriptor and documentation.

## Adapt to another issuer

Copy `examples/home-depot.json`, update issuer identifiers and both filing records, and supply consecutive annual filings. The extractor supports the heading and financial-tag conventions of the example. Other formats may require manually prepared inputs. A compatible manifest uses `prior`, `current`, `filings`, `kpis` and `sources`. Use package-relative paths and six source IDs of the form `YEAR-1A`, `YEAR-7` and `YEAR-8`. Use exactly one row per year and the same consolidated scope and units. The default KPI fields are `fy,net_sales,gross_profit,operating_income`. The prepared example includes period and unit metadata.

## Attribution and reuse

Prepared for HKUST IEDA4000H with AI assistance for software and documentation. The agent workflow uses [openJiuwen / JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm). The synthetic example is fictional. The acquisition links point to public issuer filings on SEC EDGAR. Third-party content and software retain their respective rights. The original code and writing are reserved to their authors pending the owner's choice of license. This directory excludes downloaded filings, prepared source data, private runs and answer files.
