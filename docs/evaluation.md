# Historical paired repair evaluation

This page documents the original `paired-2.1` batch. The [nine-model extension](nine-model-benchmark.md) has a separate sample frame, ledger, scoring seal and offline verification command. The historical [sandbox archive](../eval/nine/history/sandbox.py.txt) preserves the version pinned by the old protocol.

The question is whether geometric measurements change which repairs an agent delivers when the initial program is fixed. The [24 inputs](../eval/tasks.jsonl) are constructed programs, including six correct controls, twelve silent defects and six programs that raise exceptions. Each of six families has four distinct designs. The six public demonstration parts are excluded.

## Results

Every row has 24 planned and 24 attempted designs. There are zero missing or unresolved independent scores. A and B use visible checks only in offline reporting. Detection and false alarms are inapplicable to these two policies.

| Model | Condition | Independently correct | Incorrect | Repaired | Regressed | Silent defects detected | False alarms |
|---|---|---:|---:|---:|---:|---:|---:|
| GPT-6.2 Sol | A · Initial program / no repair | 6/24 | 18 | 0/18 | 0/6 | N/A | N/A |
| | B · Execution-only | 12/24 | 12 | 6/18 | 0/6 | N/A | N/A |
| | C · Full | 24/24 | 0 | 18/18 | 0/6 | 12/12 | 0/6 |
| | D · Editable checks | 24/24 | 0 | 18/18 | 0/6 | 12/12 | 0/6 |
| | E · Latest attempt | 24/24 | 0 | 18/18 | 0/6 | 12/12 | 0/6 |
| DeepSeek V4.1 Flash | A · Initial program / no repair | 6/24 | 18 | 0/18 | 0/6 | N/A | N/A |
| | B · Execution-only | 12/24 | 12 | 6/18 | 0/6 | N/A | N/A |
| | C · Full | 23/24 | 1 | 17/18 | 0/6 | 12/12 | 0/6 |
| | D · Editable checks | 24/24 | 0 | 18/18 | 0/6 | 12/12 | 0/6 |
| | E · Latest attempt | 24/24 | 0 | 18/18 | 0/6 | 12/12 | 0/6 |

The correct controls did not trigger the full policy. The observed 0/6 regressions therefore provide little evidence about protection during an actual rewrite. The high scores reflect short parametric programs with explicit requirements. The model responses are separate samples, and the differences between C, D and E cannot establish the effect of a single mechanism.

### Paired independent outcomes

Each cell lists wins, losses, ties and unresolved pairs for C, in that order.

| Model | C vs A | C vs B | C vs D | C vs E |
|---|---:|---:|---:|---:|
| GPT-6.2 Sol | 18 / 0 / 6 / 0 | 12 / 0 / 12 / 0 | 0 / 0 / 24 / 0 | 0 / 0 / 24 / 0 |
| DeepSeek V4.1 Flash | 17 / 0 / 7 / 0 | 11 / 0 / 13 / 0 | 0 / 1 / 23 / 0 | 0 / 1 / 23 / 0 |

**T09, DeepSeek C.** The initial block was meant to have a recessed pocket. The model reformatted the program and kept the positive blind depth. The normalized syntax repeated, the stock discrepancy persisted, and the agent delivered the failed R0. D and E delivered corrected cuts on this task. The available evidence does not show that either ablation caused the improvement.

**T12, DeepSeek D.** The first edit changed the volume target from 31,232 to 33,184 mm³. The candidate met the original four checks, but passed only three revised checks. It was rejected. The second edit was taken from R0 and kept the original target. The task finished correct. Across D tasks with a repair request, 1/18 DeepSeek and 0/18 Sol trajectories changed a contract. Both had 0/18 deletions, optionalizations or widened tolerances. A different target is counted as a revision. Its effect is not assumed to be a relaxation.

### Convergence

The first column group counts programs with a first visible pass by each round, over all 24 tasks. The second group gives actual attempts. A dash means the round was never attempted. R0 contains six programs with skipped checks following execution failure in every condition.

| Model | Policy | By R0 / R1 / R2 / R3 | Attempts at R0 / R1 / R2 / R3 | Never passed |
|---|---|---|---|---:|
| Both | A | 6 / – / – / – | 24 / 0 / 0 / 0 | 18 |
| Sol | B | 6 / 12 / – / – | 24 / 6 / 0 / 0 | 12 |
| Sol | C, D, E each | 6 / 24 / – / – | 24 / 18 / 0 / 0 | 0 |
| Flash | B | 6 / 11 / 12 / – | 24 / 6 / 1 / 0 | 12 |
| Flash | C | 6 / 23 / – / – | 24 / 18 / 0 / 0 | 1 |
| Flash | D | 6 / 21 / 24 / – | 24 / 18 / 3 / 0 | 0 |
| Flash | E | 6 / 23 / 24 / – | 24 / 18 / 1 / 0 | 0 |

## Protocol and isolation

[Input freeze](../eval/freeze.json) records the original offline preparation. [Protocol 2.1](../eval/protocol.json) pins the exact prompts, schema, selection files, input hashes, runner image ID and service settings for both formal runs. The initial preparation placeholders for model and generation parameters were superseded before formal sampling. Each task retained its byte-identical initial program.

- `gpt-6.2-sol` used OpenAI Responses, Standard tier, medium reasoning. `deepseek-v4.1-flash-1214` used the Beijing Model Studio compatible endpoint with thinking disabled. Sampling used service defaults. Each request had a 16,384-token input ceiling and an 8,192-token total output ceiling including reasoning. At most three repairs per policy were possible. There was no shared model generation charge for constructed R0.
- B received only the task, program and execution error. C applied the [selection policy](methodology.md). D allowed a full revised contract and tracked changes against R0. E delivered the last attempted program. No independent score or fault label was in a prompt.
- Both sets of 120 delivery records were sealed before the formal scorer ran. The [selection code](../eval/paired.py) is separate from the [scorer](../eval/scoring/isolated_score.py). The scorer re-executed 92 unique task and code-hash pairs across the initial and selected programs. Geometric scoring checked a single valid terminal solid, dimensions and minimum coordinates within 0.01 mm, volume within 0.05 mm³ and applicable inside/outside points. The verifier and scorer share OCCT. Finite measurements can miss other defects.
- The 24 original inputs were also checked for fixture quality during offline development. No such labels were passed to the agent or used to replace inputs. This is an engineered controlled set, with no claim of blind human review or natural defect prevalence.

## Calls and prices

Latency is summed response time in milliseconds. The two currencies are separate. Costs are estimates from provider usage before account credits. Output includes reasoning. No call timed out, was truncated, returned invalid JSON or lacked usage in this run.

| Model | Arm | Calls | Input | Output | Reasoning | Latency | Estimated cost |
|---|---|---:|---:|---:|---:|---:|---:|
| Sol | A | 0 | 0 | 0 | 0 | 0 | USD 0 |
| | B | 6 | 2,012 | 648 | 0 | 16,874 | USD 0.010504 |
| | C | 18 | 15,028 | 1,965 | 39 | 56,234 | USD 0.049706 |
| | D | 18 | 16,072 | 1,986 | 75 | 50,624 | USD 0.052525 |
| | E | 18 | 15,028 | 1,903 | 64 | 51,434 | USD 0.049086 |
| Flash | A | 0 | 0 | 0 | 0 | 0 | CNY 0 |
| | B | 7 | 1,646 | 598 | 0 | 5,846 | CNY 0.00322264 |
| | C | 18 | 13,510 | 1,852 | 0 | 15,858 | CNY 0.01646488 |
| | D | 21 | 16,938 | 2,281 | 0 | 18,425 | CNY 0.02010360 |
| | E | 19 | 14,361 | 1,986 | 0 | 18,856 | CNY 0.00932196 |

The [OpenAI Standard rates](https://developers.openai.com/api/docs/pricing) include 30-minute cache writes. The Beijing requests finished during [off-peak pricing](https://help.aliyun.com/zh/model-studio/model-pricing). The reconciled estimates apply [the model-specific discount](https://help.aliyun.com/zh/model-studio/context-cache) to cached input. Conservative reservations and original charges remain distinct in the [usage table](../eval/usage.json).

## Verify without a provider

```powershell
python eval/run_mini_eval.py --verify
python tools/validate_release.py
```

[Sol task records](../eval/records/sol.json) · [Sol summary](../eval/summary.json) · [Flash task records](../eval/records/flash.json) · [Flash summary](../eval/summary_flash.json). The records include outcome causes, response counts, cost, visible verdicts, selected rounds, code hashes and per-call usage. They support offline recomputation of counts. Raw provider envelopes and general-purpose execution of model programs are outside this release.
