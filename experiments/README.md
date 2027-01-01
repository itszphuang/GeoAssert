# Public evaluation evidence

GeoAssert publishes two separate, controlled CAD repair evaluations. Both use constructed starting programs, with independent terminal measurements after selection.

| Batch | Scope | Evidence |
|---|---|---|
| paired-nine-1 | Nine models, 72 tasks, five policies, 3,240 first-run positions and 216 additional C runs | [Method and limits](../docs/nine-model-benchmark.md) · [Public v2 ledger](../web/public/benchmark/v2/index.json) · [Measurements](../eval/nine/evidence.json) |
| paired-2.1 | Two models, 24 tasks and 240 historical records | [Historical report](../docs/evaluation.md) · [Sol](../eval/records/sol.json) · [Flash](../eval/records/flash.json) |

Use the [installation guide](../docs/reproduction.md). From the checkout or extracted source distribution, reconcile the public observations locally.

```sh
python eval/run_mini_eval.py --verify
python eval/run_nine.py --verify
```

The nine-model result has four unresolved terminal outcomes and five unconfirmed charges. There is no ranking. Public verification checks the saved geometry evidence, counts, usage and tariff categories. The original per-request timeline, provider envelopes and executable model patch journals stay outside the distribution. Replaying every generated program requires the operator's original records.

The separate [mutation utilities](../benchmark/README.md) are for exploratory code experiments. Their samples are outside these evaluation denominators.
