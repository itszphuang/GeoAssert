# Nine-model repair benchmark

Software 0.3.0 keeps the original evaluation design. The [frozen design](../eval/nine/protocol.json) and [checked site data](../web/public/benchmark/v2/index.json) belong to `paired-nine-1`. The earlier [paired-2.1 evaluation](evaluation.md) has its own 240 records, costs and input hashes. No historical model output fills a position in the new batch.

## Read the comparisons

The home comparison (`#benchmark`) and five-strategy detail (`#eval`) start on the 36 complex faults. Both use the same group and model. A circle marks the B count and a diamond marks C. A model row scrolls to its results on the same page. Change either group selector to update both views. Choose **All tasks** for all 72 first runs. The comparison shows correct counts and their signed difference, C minus B. The detail panel hides metrics with no eligible starts. **Explore benchmark** opens the standalone report for this group. When no model is specified, the report selects the first model in protocol order with both a score and a cost. An explicit selection is preserved even if one coordinate is unavailable.

Each matrix column represents one constructed input. Read down the column to compare A through E. Solid blocks are correct, slashed blocks are incorrect, and hatching marks unresolved outcomes. The initial highlight favors a paired loss or unresolved case to make exceptions visible. This changes neither the fixed task order nor the totals. On a narrow display, page through the columns or select any task by ID. **View task records** expands that task in place. The rightmost counts always cover the entire chosen group.

On `benchmark.html`, point labels identify models directly. Circles indicate OpenAI and diamonds indicate Bailian. Select a label, a point or the corresponding row. A shared marker counts models with identical coordinates. When a score or cost is unavailable, the row stays visible and the missing coordinate is explained separately. The default comparison uses the 36 complex faults and strategy C. Choose a task group, strategy and display currency. A model selection opens its paired comparisons and task records. Select a loss to inspect the specific tasks. Inside a task, switch among A–E to compare the same input and its independently scored deliveries. Each filter, model, task and repeat has a shareable URL. The measurement guide keeps a separate [historical section](../web/public/protocol.html#historical) for the original two-model results and their audit table.

The first-run matrix has 9 models × 72 tasks × 5 strategies, or 3,240 positions. Only strategy C adds two runs on each of 12 prespecified tasks per model. That yields 216 additional positions, 384 per model across both phases, and 3,456 in the full plan. A position can have zero to three repair requests. Development requests are separate.

| Group | Inputs | Design |
|---|---:|---|
| Standard | 24 | The exact requirements, R0 programs and visible assertions in [tasks.jsonl](../eval/tasks.jsonl). Six families, each with four parameter settings. |
| Multi-step dependencies | 12 | Shared datums, dependent levels, pin axes, mounting positions and machining depths. |
| Geometric topology | 12 | Intersecting bores, undercuts, through windows, split rings, webs and connected cavities. |
| Multiple faults | 12 | Two or more changes, including compensating volume errors and features that a partial fix can damage. |
| False-alarm pressure | 12 | A correct initial body with one conflicting visible requirement. |

The [48 additional fixtures](../eval/nine/tasks.jsonl) are authored for the public benchmark. Their [construction file](../eval/nine/designs.py) specifies dimensions, analytic material increments and independent inside/outside samples. The 72 distinct program inputs span 24 named families, including 18 in the additional set. A distinct input does not imply a distinct topology. Development spheres, gallery examples and private research cases are excluded. In the pre-collection audit all 36 faulty starts failed the terminal tests and all 36 targeted corrections passed. All 12 pressure starts passed independently while failing one visible check. The controls include equal-volume displacement, obstructed passages, local depth errors, an equivalent construction and a misaligned step check.

## Decisions and separation

All arms start at the same constructed R0. The benchmark measures repair of supplied programs. It does not estimate a model’s ability to generate R0 from scratch.

| Arm | Information and delivery rule |
|---|---|
| A · Initial Program | Deliver R0 with no model call. |
| B · Execution Only | On an execution error, provide the requirements, current code and sanitized execution error. No visible geometry feedback. An invalid output without an exception can stop B and still fail independently. |
| C · GeoAssert Full | Freeze the visible contract. Evaluate the complete terminal solid and anchored checks, retain improvements, reject lost evidence and roll back before retrying. |
| D · Without Contract Lock | Allow an edited contract. Keep the original contract and compare required IDs, scopes, targets and tolerances. Measure the original checks separately for audit. |
| E · Without Rollback | Keep the latest attempt, including a regression. An absent final reply gives no replacement body. |

Rejected edits consume a repair round. C–E can stop on verification or stagnation. Execution and provider failures are recorded. Empty contracts, skipped requirements and lost required IDs cannot establish a verified pass. A changed target is tracked separately from explicit weakening, defined here as a deleted or optional requirement or a wider tolerance. Counts include rejected attempts. Changed scope and tolerance mode are reported separately in each record. An edit may have several flags.

Each request key binds the batch, model, task, arm, repetition and repair round. A separate digest binds the entire request. One-way hashes of returned response IDs permit a uniqueness check without disclosing the IDs. Separate runs may legitimately produce identical code. A completed exchange can resume only that same key. A changed digest stops dispatch. An unconfirmed send keeps its worst-case hold. The host ledger serializes reservations across workers, and a process lock prevents a second scheduler. No automatic retry, alternative route or model substitution is used.

The three OpenAI models use the Responses API with Standard service and storage disabled. Reasoning effort is low for Luna and Astra and medium for Sol. The Beijing chat endpoint uses low effort for GLM-5.4 and disables thinking on the other five models. Qwen4 Max uses a strict schema after two development-format failures. All pilot costs are retained. See the protocol for exact model IDs, response settings, prompt text and hashes. An API alias alone does not prove a particular underlying snapshot.

All generated Python runs in the pinned, unprivileged, network-disabled image, with no host mounts or credentials and with process, CPU, memory and time limits. The scorer reads the selection seal before accessing independent specifications. A fresh container executes the full selected program, then a separate process in another clean container inspects the opaque B-Rep at unlabeled coordinates. The host checks one valid solid, minima and extents within 0.01 mm, volume within 0.05 mm³ and point membership. The shared construction is measured once per task for baseline scoring. A failed terminal run cannot substitute a previous step or parent. A hidden-label permutation checks the acceptance path.

## Denominators and limits

The main plot and tables exclude repeats. **Protocol & costs** includes expandable definitions and the native-currency billing ledger. Correctness uses the planned task count. Repairs use initially incorrect inputs and regressions use initially correct inputs. Empty denominators show N/A. Detection and false alarms describe failed visible checks at R0 for geometry-aware arms. Actual calls, any rewrite, final changes, edits, skipped checks, missing positions, unresolved scores and failures are separate observations. A task can trigger a call and still retain R0. For A and B, round-level coverage and skipped checks come only from the additional post-seal audit. The policy never receives these measurements.

A win means C alone was independently correct. A loss means only its comparator was correct. Ties include both-correct and both-incorrect cases. A missing or unresolved outcome on either side makes the pair unresolved. Partial groups have no ranking. Independent sampling, repeated design families and shared OCCT code limit mechanistic conclusions. The pressure set is deliberately contradictory and cannot measure a natural false-alarm rate. Finite geometry probes can miss defects.

The repeat IDs are M02, M06, M10, G02, G06, G10, R02, R06, R10, P02, P06 and P10. Each triplet includes its first run. Consistency means all three independent outcomes agree, including three incorrect outcomes. The detail table shows every run and the ranges for elapsed time, API latency and native or converted cost. The elapsed-time and cost plots each use one zero-based scale across this model’s tasks. API latency is shown as a numeric range in seconds. A missing charge leaves the cost range unavailable. Elapsed time includes local queueing.

## Costs

All monetary observations use integer billionths of their original currency. The budget starts with the earlier project ledger exactly once. A reservation covers the largest applicable input and write charges, 16,384 input tokens and up to 8,192 output tokens including metered reasoning. Beijing requests set 8,182 to allow the documented 10-token margin. The ledger reserves busy-hour rates. The estimate applies the reported cache categories and the relevant Beijing time band. No account credit or free quota is assumed. These are usage estimates, not invoices.

Mean cost first sums the first-run usage estimates of one model, strategy and task group in native currency. It includes billed failures and divides by all planned tasks, including zero-call tasks. Missing charges or incomplete groups have no mean. The display uses exact integer fractions through conversion, with half-up rounding applied only to the final value. A labeled log axis separates small positive costs. You can expand a fitted vertical range to 0–100%. Development, additional runs and historical fees are kept separate. The frozen [CFETS midpoint for 31 December 2026](https://www.chinamoney.com.cn/chinese/ccprnoticecontent/index.html?searchDate=2026-12-31) is 1 USD = 6.6988 CNY. The site reads it locally and cannot change native budget limits. The [rate snapshot](../eval/nine/rates.json) lists the primary tariff sources, including [OpenAI pricing](https://developers.openai.com/api/docs/pricing) and [Bailian pricing](https://help.aliyun.com/zh/model-studio/model-pricing).

## Offline review

Run these commands at the root of the source distribution.

```powershell
python eval/run_nine.py --verify
python eval/run_mini_eval.py --verify
geoassert eval --batch paired-nine-1 --model gpt-6.2-sol
```

The first command checks the frozen hashes and selection commitments, reclassifies independent observations, reconciles first runs, repeats and paired counts, and reprices each metered exchange. It uses [independent measurements](../eval/nine/evidence.json), the [release manifest](../eval/nine/release.json) and the per-model JSON files in the [public ledger](../web/public/benchmark/v2/). The packaged wheel supports the read-only CLI summary. The legacy verifier uses its own records. The byte-exact [historical sandbox archive](../eval/nine/history/sandbox.py.txt) satisfies the earlier protocol hash.

Public records omit executable replies, credentials, account identifiers, prompt payloads and raw provider envelopes. Re-executing private patch journals or reviewing every textual diff requires the original sealed host work directory. None of these offline commands dispatches a paid request.

## Public ledger v2

The [derived inventory](../eval/nine/public-v2.json) binds the v2 files to the [original source commitments](../eval/nine/release.json). The experimental protocol and selection seal have not changed. Each exported exchange carries an explicit tariff band and de-identified usage. Exact request start/end times, project caps and opening balances are absent from this site view. Unknown charges keep their reservations. Settled rows have no outstanding hold.

Public verification recomputes both charge measures from the band and token categories. It reconstructs the original summary digest with the frozen file commitments and checks each selection against its saved independent measurements. Only the original operator can also validate the assignment of each time band against the private timestamps. The host check compares every derived file with a fresh projection of the original archive and reads the sealed host ledger in read-only mode.

The site protocol is a display projection. The source distribution retains the original frozen protocol, the archival environment lock, the evaluator source and the earlier cost ledger for audit. It contains no raw request timeline. These records document a bounded public engineering study with shared task families.
