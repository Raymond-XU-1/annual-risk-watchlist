# Home Depot from warning to follow-up

[Project home](../README.md) / [Study checks](methods.md) / [Skill definition](../skills/annual-risk-watchlist/SKILL.md)

Home Depot described high inventory shrink in both annual filings. Management reported little additional impact on gross margin in FY2023 relative to FY2022. The company estimated how a hypothetical 10% increase in shrink would affect cost of sales. This sensitivity leaves actual losses unknown. The useful follow-up is how a change in shrink would flow through cost of sales.

## Before you begin

Run all commands from the repository root. The offline checks ran on CPython 3.14.3. The filing preparer also needs `lxml`. WorkSwarm must have a configured model and access to a fresh working folder. The original interface did not expose a precise model build. Keep financial inputs separate from credentials and use only materials appropriate for your model provider.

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

The checker verifies literal quotes, section IDs, fiscal-year references and arithmetic against the supplied KPI data. It verifies file hashes for manifests produced by this version of the preparer. Older manifests without hashes still work. The flag requires a nonempty first-pass file. Omit it only for a workflow without a requested baseline. Preserve the conversation or recording to show reading order, tool calls, corrections and the model and WorkSwarm versions displayed. A reader must judge financial relevance, timing, causal attribution and coverage of the source material. Matching hashes establish consistency with the prepared files. Verify filing identities independently.

## Verify the Home Depot margins independently

In the Home Depot example, run this additional check after the main checker. If you used a different output folder, replace the last argument.

```sh
python3 -B verify_filings.py inputs/HD-2022-2023 runs/HD-2022-2023
```

This check reads the two Item 8 earnings statements directly. It compares the 2022 figures with the comparative column for 2023, reconciles operating income to gross profit less expenses and checks both annual margins against the run. It also locates each saved quotation in its source. The statement layout and fiscal years in this check are specific to this Home Depot example. Adapt the statement parser before applying it elsewhere.

Keep local data and outputs in a private working copy. Do not publish downloaded inputs, cached answers or credentials.

## Adapt to another issuer

Copy `examples/home-depot.json`, update issuer identifiers and both filing records, and supply consecutive annual filings. The extractor supports the heading and financial-tag conventions of the example. Other formats may require manually prepared inputs. A compatible manifest uses `prior`, `current`, `filings`, `kpis` and `sources`. Use package-relative paths and six source IDs of the form `YEAR-1A`, `YEAR-7` and `YEAR-8`. Use exactly one row per year and the same consolidated scope and units. The default KPI fields are `fy,net_sales,gross_profit,operating_income`. The prepared example includes period and unit metadata.


## Compare a fresh run

The author ran the FY2022–FY2023 pair in a new WorkSwarm conversation after a different FY2021–FY2022 trial. The run saved a first pass, a watchlist, two annual metric rows and a review. The checker reported

```text
9 watchlist entries, 22 exact anchors, 4 annual metric values verified.
```

| Consolidated rate | FY2022 | FY2023 |
|---|---:|---:|
| Gross margin | 33.53% | 33.38% |
| Operating margin | 15.27% | 14.21% |

Read the two earnings statements independently. Verify gross profit minus operating expenses against operating income. Confirm the FY2022 column in both documents and calculate the rates before rounding. The reference figures above are for post-run checking. Supply the Skill and source manifest to the agent without the reference table or prior outputs.

## If a check fails

| Symptom | First action |
|---|---|
| Input folder already exists | Keep the prior run intact and start source preparation in a clean working copy. |
| No matching financial facts | Check issuer, period end, annual duration, units, consolidated context and inline XBRL. |
| Quote mismatch | Compare punctuation and text boundaries with the specified source. Keep literal evidence intact. |
| The numbers agree but the reason is weak | Distinguish management attribution, inference and what the filing leaves unresolved. |

These readings illustrate author reuse. Another agent can choose different priorities. The separate accounting checks address the numerical claims.
