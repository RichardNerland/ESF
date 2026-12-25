# Forecaster: train an Inkling model on export and cost questions

Builds forecasting questions from our data, scores any forecast the same way, and trains an Inkling model on [Tinker](https://tinker-docs.thinkingmachines.ai/tinker/).
**Two practice runs on the free Mini are scored below. Inkling 2 Small has not been trained.** Training needs a Tinker login.
**Claude Opus 5.6, untrained, beats every one of them on all three tests, so it is the forecaster to use for now.**

The idea follows Mantic and Thinking Machines, [Training a scalable forecasting agent](https://thinkingmachines.ai/news/training-a-scalable-forecasting-agent/): reward a model with the log score of its forecast.
Our version is simpler. The model gets one page of facts and has no search tools. It is also shown two simple forecasts, past rates and boosted trees, and is scored only on what happened.
In training, both come from models that never saw that country or report. `--no-hints` (or `hints=False` in training) leaves them out.

## What we decided, 25 December 2026

- **Use Claude Opus 5.6 for estimates in the larger price work.** One reply a question, high effort, one question a call.
- **Do not pay to train Inkling 2 Small.** Trained Mini would need to cut its error by 25% on costs, 33% on farm prices and 5% on EU imports to match untrained Opus. Think again only if we need more estimates than a subscription can carry, or a newer Inkling closes the gap.

What carries over to price work:

- **Give the model comparable figures.** Every question lists the same kind of number from other countries or reports. We have not tested Opus without them.
- **Ask for chances at several levels, not one number.** That shows how unsure an estimate is, and it can be scored.
- **An estimate is not a source.** Label it as a model estimate, and never store it beside observed prices as if it were one.
- **Opus partly works from prices it remembers.** Its lead may be smaller for goods and places nobody has published on. Test it on newly collected prices before relying on it there.
- **It says nothing yet about export booms.** Opus was not tested on `exports`.
- **Keep questions about the same thing in separate calls.** One question can show the answer to another.

The models' forecasts on the two public test sets are in `results/`. The `costs` forecasts and all model replies stay on the computer that ran them, because those questions are private. The question files are rebuilt with `build`, and may shift if the sources revise their figures.

## Questions

Each one asks for the chance that a number reaches each of three to five levels.

| Set | Question | Training / test | Can the model have memorised the answer? |
| --- | --- | --- | --- |
| `exports` | A small export line in a poor country: how big in 5, 10 or 20 years? | 12,000 / 4,000 | **Yes.** Country and year are hidden, but untrained Mini still named the country in 147 of 300 questions |
| `costs` | A price, yield or cost hidden from one report, given the same figure in others | 1,515 / 502 | Possibly, from the report itself. General knowledge is fair here |
| `farm_prices` | What farmers were paid for a crop in one country, given its price in others (official UN figures) | 12,709 / 2,845 | Possibly. Countries in the test are never in training, and prices our `costs` test may quote are left out |
| `eu_imports` | What the EU buys from a poor country in the next two months | 28,654 / 2,960 | **No.** The test is September and October 2026, after Inkling 2 Small's stated cutoff of 15 September 2026. We found no cutoff for Mini |

`eu_imports_live` holds 2,928 questions for November and December 2026, which nobody can answer yet. The rivals' forecasts, saved on 24 December 2026, are in `live/`. So are Opus 5.6's forecasts for 300 of them, saved on 25 December 2026.

Export training lines all resolve by 2004, and the tests start from 2003 (20 years) and 2013 (10 years). Lines are sampled by starting size, never by outcome, and `weight` corrects for it.

## What the model has to beat

Average log score, closer to 0 is better. Ranges resample whole countries or reports.

| Test | Base rate | Boosted trees | Trees better by (95% range) |
| --- | --- | --- | --- |
| `exports`, 2003 to 2023 | -0.222 | -0.228 | -0.006 (-0.033 to +0.015) |
| `exports`, 2013 to 2023 | -0.125 | -0.151 | -0.026 (-0.043 to -0.011) |
| `costs` | -0.470 | -0.450 | +0.020 (-0.024 to +0.066) |
| `farm_prices` | -0.403 | -0.389 | +0.014 (+0.006 to +0.023) |
| `eu_imports` | -0.454 | -0.349 | +0.106 (+0.093 to +0.119) |

- **On long-run exports, trees do not beat a table of base rates by starting size.** Both say booms are two to three times as common as they turned out to be, because growth before 2003 was faster. Only 40 of the 2,000 lines in the 2003 test reached $50M, so that level is a weak test.
- **On fresh EU imports, trees are good and well calibrated.** A trained model that cannot beat them there has learned nothing useful about trade.

## How untrained Inkling 2 Mini does

300 questions a set, one reply each, 24 December 2026, without the two simple forecasts. The gap is Mini minus the rival, so above 0 means Mini was better.

| Test | Mini | Against base rate (95% range) | Against trees (95% range) |
| --- | --- | --- | --- |
| `eu_imports` | -0.391 | +0.050 (+0.027 to +0.075) | -0.042 (-0.058 to -0.022) |
| `costs` | -0.394 | +0.086 (+0.033 to +0.149) | +0.042 (-0.007 to +0.092) |
| `farm_prices` | -0.427 | -0.010 (-0.032 to +0.010) | -0.026 (-0.052 to -0.002) |
| `exports`, 2003 to 2023 | -0.245 | -0.016 (-0.031 to +0.001) | -0.012 (-0.036 to +0.020) |
| `exports`, 2013 to 2023 | -0.178 | -0.050 (-0.063 to -0.036) | -0.027 (-0.044 to -0.008) |

- It is already useful for missing costs, and trails the trees on EU imports.
- On long-run exports it is too hopeful. It gave a 41% chance of reaching $1M after 2013, and 14.5% did.
- Shown the two simple forecasts, it improves on `farm_prices` (-0.399) and does not change on `costs` (-0.394).
- `exports` should not be trained on or used as proof until the country is better hidden.

## How trained Mini does

Two practice runs, scored on the same 300 test questions a set, 25 December 2026. Average log score, closer to 0 is better.

| Test | Trees | Untrained | Untrained, shown forecasts | Run 1 | Run 2, shown forecasts |
| --- | --- | --- | --- | --- | --- |
| `costs` | -0.436 | -0.394 | -0.394 | -0.354 | -0.363 |
| `eu_imports` | -0.349 | -0.391 | -0.368 | -0.367 | -0.352 |
| `farm_prices` | -0.401 | -0.427 | -0.399 | not trained on it | -0.373 |

Run 1 trained on `costs` and `eu_imports` for 88 steps with no forecasts shown, and its reward was partly the trees' forecast. Run 2 is the current default: 132 steps, all three sets, forecasts shown, scored only on outcomes.

| Gap (95% range), above 0 is better | `costs` | `eu_imports` | `farm_prices` |
| --- | --- | --- | --- |
| Run 1 against the same untrained model | +0.035 (+0.016 to +0.054) | +0.024 (+0.004 to +0.042) | |
| Run 2 against the same untrained model | +0.032 (-0.002 to +0.061) | +0.015 (+0.000 to +0.029) | +0.026 (+0.009 to +0.043) |
| Run 1 against trees | +0.082 (+0.040 to +0.129) | -0.018 (-0.034 to -0.002) | |
| Run 2 against trees | +0.074 (+0.027 to +0.116) | -0.003 (-0.008 to +0.004) | +0.028 (+0.003 to +0.056) |

- **`costs` and `farm_prices`:** trained Mini beats the trees. The two runs are too close to separate on `costs`.
- **`eu_imports`:** run 2 only ties the trees, mostly by repeating them: 73% of its chances are within 2 points of theirs, up from 41% before training. Averaging the two adds nothing.
- Run 2 changed the forecasts, the reward and the question sets at once, so these runs cannot say which mattered.
- Each is one run and 300 questions. The full test sets have not been used.

## How untrained Inkling 2 Small does

The same 300 questions a set, forecasts shown, one reply each, 25 December 2026. About $1 in all.

| Test | Small, untrained | Against untrained Mini (95% range) | Against Mini run 2 (95% range) | Against trees (95% range) |
| --- | --- | --- | --- | --- |
| `costs` | -0.373 | +0.021 (-0.000 to +0.045) | -0.010 (-0.046 to +0.023) | +0.063 (+0.025 to +0.101) |
| `eu_imports` | -0.359 | +0.009 (-0.004 to +0.021) | -0.007 (-0.017 to +0.005) | -0.009 (-0.021 to +0.004) |
| `farm_prices` | -0.370 | +0.028 (+0.008 to +0.064) | +0.002 (-0.018 to +0.028) | +0.030 (+0.001 to +0.075) |

Untrained Small does about as well as trained Mini. Neither adds anything to the trees on `eu_imports`, even averaged with them.

## How Claude Opus 5.6 does

The same 300 questions a set, forecasts shown, high effort, one question a call with no tools, files or memory, 25 December 2026.

| Test | Opus 5.6 | Against trees (95% range) | Against Mini run 2 (95% range) | Against untrained Small (95% range) |
| --- | --- | --- | --- | --- |
| `costs` | -0.272 | +0.164 (+0.128 to +0.202) | +0.090 (+0.051 to +0.137) | +0.101 (+0.077 to +0.129) |
| `eu_imports` | -0.335 | +0.015 (+0.006 to +0.024) | +0.018 (+0.008 to +0.027) | +0.024 (+0.014 to +0.034) |
| `farm_prices` | -0.251 | +0.149 (+0.094 to +0.229) | +0.122 (+0.079 to +0.177) | +0.119 (+0.089 to +0.154) |

- It is the first to beat the trees on `eu_imports`.
- Averaging three replies changes nothing, and averaging it with either Inkling makes it worse. One reply is enough.
- On `costs` and `farm_prices` it reasons from market prices it remembers, and may have seen some of the published answers. It is close to certain on every level in under 1% of questions, so exact recall looks rare. `eu_imports` is the fairest test of forecasting, and its lead there is much smaller.

## Run it

```bash
cd forecaster
env -u VIRTUAL_ENV uv sync --extra train
uv run pytest -q                                                                  # no key, no network
uv run python -m esf_forecaster.build --parquet ../data/parquet                   # about 5 minutes the first time, mostly Eurostat

uv run tinker auth login                                                          # once; or set TINKER_API_KEY
uv run python -m esf_forecaster.sample --set eu_imports_test --limit 300          # the untrained model, on the free Mini
uv run python -m esf_forecaster.sample --set exports_test_2003_20y --limit 300 --recognise
uv run python -m esf_forecaster.train                                             # free Mini, 132 steps
uv run python -m esf_forecaster.train model_name=thinkingmachines/Inkling-2-Small  # the real run
uv run python -m esf_forecaster.sample --set eu_imports_test --model thinkingmachines/Inkling-2-Small --checkpoint tinker://... --name trained
```

With Claude, on your Claude Code subscription (no Tinker login). Replies are saved, so a stopped run carries on:

```bash
uv run python -m esf_forecaster.sample --set eu_imports_test --limit 300 --model claude-opus-5-6 --effort high --at-once 8 --name opus
```

`build` needs an ESF checkout with its data tables. `costs` also needs the extracted report figures, which are private.

**Cost of the real run:** roughly $115 for 132 steps by our estimate, if Small writes about 1,000 tokens a reply as Mini does at this effort. Longer replies cost more. Prices read on 24 December 2026: $0.30 prompt, $1.00 reply, $1.50 training per million tokens. Check [the price page](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) first.

**What leaves your computer:** training and sampling send the questions to Thinking Machines, or to Anthropic with a Claude model. `exports` and `eu_imports` are public data. `costs` holds figures from our private report extractions. To leave it out, pass `families=eu_imports,farm_prices`.

## Rules

1. Tune on the check set that `train` holds out (whole countries and reports). Score on a test set once per fixed model.
2. `eu_imports` is the headline test. Report `exports` with the recognition result beside it.
3. Compare trained with untrained on the same questions, and both with the rivals.
4. Save forecasts on `live` questions before Eurostat publishes the months.

## Not built yet

Scoring the saved November and December forecasts once Eurostat publishes, putting recent world prices in the EU questions, search tools that only see what was known at the time, questions made from news, and the step that turns an uncertain cost into "is it worth $1,000 to find out?".
