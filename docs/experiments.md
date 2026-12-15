# Experiment index

[Project home](../README.md) / [Private inputs](input-guide.md) / [Results and definitions](methods.md)

## What can be repeated?

| Starting point | Procedure | Interpretation |
|---|---|---|
| Source ZIP only, with Python | `scripts/self_test.py` and `scripts/verify_explorer.py` | Evidence checks and arithmetic on fixed aggregates |
| Installed analysis environment | `scripts/study.py demo` followed by `scripts/robustness.py` | Complete example using generated inputs and decisions |
| Independently sourced panel | `scripts/study.py run` and `scripts/consensus.py` | New estimates using the same calculations, subject to date and coverage requirements |
| Original local research archive | `scripts/study.py dow` and `scripts/replay_archive.py --full` | Verification of the recorded study and model recalculation conditional on saved source and decision inputs |

The first two routes work without an account. Neither recovers individual historical decisions. Repeated model calls can disagree and data suppliers may revise historical prices. The dates, eligibility rules and sample definitions matter as much as the model parameters.

## Source map

The [research tree](../research/) preserves relative import paths from the individual experiments. The entry points under [scripts](../scripts/) keep generated files outside the checkout. Some research modules run on import or assume a private directory layout. Use the entry points for normal runs.

| Area | Code and role |
|---|---|
| 1. Filing selection and evidence | [Pilot](../research/pilot/), [analyst checks](../research/analyst/), [agent workflow](../research/workswarm/), [batch preparation and quality checks](../research/batch/), [reused case](../research/post_presentation/fresh_run/scripts/) |
| 2A. Reading priority | [Text comparisons, priorities and screening](../research/post_presentation/djia30_review/IEDA4000H_Experiments/src/), [capacity and arrival checks](../research/Paper/analysis/queue_check.py), [decision policies](../research/post_presentation/decision_study/src/) |
| 2B. Volatility | [Return calculations](../research/finance/), [earlier controls](../research/research/), [price and text benchmarks](../research/post_presentation/djia30_review/IEDA4000H_Experiments/replication/), [sensitivity checks](../research/post_presentation/volatility_review/src/) |
| Extended comparisons | [936 model search and uncertainty](../research/post_presentation/djia30_review/IEDA4000H_Experiments/src/uncertainty.py), [3,206 exploratory specifications and controls](../research/post_presentation/evidence_lab/src/), [later filings](../research/post_presentation/fy2026_validation/src/) |
| Generalization | [Multi-year and external samples](../research/post_presentation/forecast_transfer/src/), [downside, spikes and event types](../research/post_presentation/risk_extensions/src/), [three-reader rule](../research/post_presentation/programme/consensus/), [external checks](../research/post_presentation/programme/replication/) |
| Verification | [Programme](../research/batch/run_programme.py), [manuscript calculations](../research/Paper/analysis/), [website aggregation](../scripts/aggregate.py), [offline tests](../scripts/test_release.py) |

## Recheck a frozen archive

The following commands are for a holder of a matching private study archive. For a new panel use [the input guide](input-guide.md). The archive argument cannot be replaced with the public checkout.

```sh
python -B scripts/study.py dow ../dow-run --source /path/to/archive
python -B scripts/robustness.py ../dow-run --family
python -B scripts/replay_archive.py /path/to/archive --full
python -B scripts/verify_explorer.py --paper /path/to/archive/Paper
```

The Dow command rebuilds the forecast inputs using the locked filing register, verified text, accepted decisions, heading controls and price vintages. The paired analysis uses issuer and quarter resampling and omitted-year checks. The search correction is specific to the 193 scored windows. Inspect the distinction between an entire model revision and the marginal event indicator in [the results guide](methods.md).

The archive replay reconstructs a temporary working directory. It uses the distributed Python sources, carries over the supplied evidence and reference outputs, and checks recognized source changes in [the migration list](../scripts/migrations.json). It normalizes an identifying footer in the private viewer after verifying the old file digest. It runs the programme and 16 manuscript checks. Omit `--full` for verification against retained outputs. Neither mode retrieves prices or collects new votes. Individual development scripts may require private annotations via `WATCHLIST_ANNOTATIONS`, an isolated reader input via `WATCHLIST_READER_INPUT`, or an independently prepared local SEC directory via `WATCHLIST_SEC`. These files are intentionally absent. Use only trusted local archives. Never load serialized objects from unknown sources.

### Reference environment

The recorded rerun used CPython 3.14.3 on Apple Silicon, NumPy 2.4.4 with OpenBLAS and lxml 6.0.2. Optional historical figure and download utilities use Matplotlib and yfinance respectively. The core test requires only [the pinned dependencies](../requirements.txt). Differences in linear algebra libraries can change ties and output hashes. On that specific platform the reference NumPy wheel can be selected with

```sh
python -m pip download --only-binary=:all: --no-deps --platform macosx_11_0_arm64 numpy==2.4.4 -d ../wheels
python -m pip install --force-reinstall --no-deps ../wheels/numpy-2.4.4-cp314-cp314-macosx_11_0_arm64.whl
```

Its SHA-256 is `2483e4584a1cb3092da4470b38866634bafb223cbcd551ee047633fd2584599a`. This installation step only applies to the specified interpreter and platform. Do not suppress discrepancies by editing result files. Check source identity, dates, historical inputs and the numerical backend first.

## Interpretation

Count only outcomes complete at the forecast date when fitting. Compare losses on the same rows and target. A day-21 update has access to more price information than a filing-date forecast. Positive results from overlapping dates or a large specification search warrant a test on genuinely new observations. See [scope and limitations](../NOTICE.md).
