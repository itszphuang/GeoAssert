# GeoAssert

**Execution-grounded geometric verification and repair for LLM-generated CAD programs.**

GeoAssert is a Python agent that checks what a CadQuery program actually built. It maps geometric failures back to Python operations, gives the model measured feedback, and decides whether to keep or roll back each edit.

[Interactive demo](https://itszphuang.github.io/GeoAssert/) · [Nine-model benchmark](https://itszphuang.github.io/GeoAssert/benchmark.html) · [Quickstart](#quickstart) · [Architecture](#agent-architecture) · [Downloads](https://github.com/itszphuang/GeoAssert/releases) · [Source](https://github.com/itszphuang/GeoAssert)

![Python 3.11](https://img.shields.io/badge/Python-3.11-306998)
[![CadQuery 2.7](https://img.shields.io/badge/CadQuery-2.7-08745b)](https://cadquery.readthedocs.io/en/latest/)
[![Offline verification](https://github.com/itszphuang/GeoAssert/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/itszphuang/GeoAssert/actions/workflows/ci.yml)
[![MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-364152)](LICENSE)

**The code runs. The port is blocked.**

[![Six machined parts from the scripted repair film, with an impeller in front of the manifold](web/public/media/showreel.webp)](https://itszphuang.github.io/GeoAssert/)

[Watch the 14-second scripted repair](web/public/media/showreel.mp4) · [Inspect its measured trace](web/public/traces/v21_hydraulic_manifold.json)

## Key results

On the **36 complex faults × 9 models**, independent tests found **297/324** final programs correct with GeoAssert Full, compared with **25/324** under execution-only repair. The policies made 370 and 27 repair requests respectively. Their stopping rules differ.

| Question | First-run observation |
|---|---|
| What did execution miss? | 33 faulty programs ran without raising an exception. Across 297 model–task pairs, execution-only repair made zero calls. GeoAssert Full repaired **271/297**. |
| Did geometric feedback always help? | **273 wins, 1 loss, 50 ties** for Full against execution-only on the complex group. On Luna G12, Full rejected two edits after losing measurable evidence and retained a failing program. |
| What if a check is wrong? | Full regressed on **31/108** initially correct programs under deliberately conflicting checks. |

[Checked summary](web/public/benchmark/v2/index.json) · [Measurements](eval/nine/evidence.json) · [Evaluation design](docs/nine-model-benchmark.md)

## Why execution alone is insufficient

A shallow bore can produce a valid solid while leaving a port sealed. GeoAssert intersects the intended passage with the solid. In the [manifold walkthrough](web/public/traces/v21_hydraulic_manifold.json), **5,944.56 mm³** of stock blocks the right port at R0. The first edit narrows the gallery and is rejected. R2 starts again from R0, removes the depth limit and leaves **0 mm³** in the passage.

## Agent architecture

```mermaid
flowchart LR
    A[Requirements + R0] --> B[Freeze visible checks]
    B --> C[Map Python AST operations]
    C --> D[Execute steps and complete program]
    D --> E[Measure the OCCT solid]
    E --> F{Select a round}
    F -->|Retry| G[Model edits retained code]
    G --> C
    F -->|Stop| H[Seal delivery]
    H -. Offline only .-> I[Independent terminal tests]
```

- **Code intelligence.** [AST splitting](src/geoassert/splitter.py) attaches source spans and operation anchors to modeling steps. If an edit makes an anchor ambiguous, the verifier records missing evidence.
- **Agent decisions.** The [repair policy](src/geoassert/repair.py) checks coverage, records the actual parent round, rejects regressions and detects repeated attempts. [Round records](eval/nine/policy.py) retain patch and decision evidence.
- **Execution boundary.** [Isolated workers](src/geoassert/isolated.py) run generated programs without network access, host mounts or credentials. A diagnostic prefix cannot substitute for the selected terminal body.
- **Evaluation infrastructure.** [Request accounting](eval/nine/meter.py) uses atomic reservations and stable request IDs. [Independent scoring](eval/nine/independent.py) starts after selection is sealed.

## Interactive Verification Studio

Open the [interactive demo](https://itszphuang.github.io/GeoAssert/) or [start Studio locally](#quickstart). In [the two fault comparisons](https://itszphuang.github.io/GeoAssert/#overview), drag across either part to compare its exterior and inspection view. For the manifold, choose **Inspect the blocked port**, then **Inspect drill · Step 9**. Compare the highlighted source with the orange cross-section. Switch to R2 and **Diff** to see why the edit branches from R0.

Studio offers the six **Scripted Repair** examples shown in the film and gallery. The benchmark excludes all six. [Archived links](docs/migration.md) still open the earlier scripted examples and the GPT-6.3 Astra replays labeled **Recorded Model Repair**.

## Quickstart

Use Python 3.11 in a fresh virtual environment. Running the bundled replays and the fixed mock requires no API key. Installation needs access to dependencies or a local package cache.

**From this Git checkout**, install the Python package in editable mode and build the local UI with Node 22.12 or later.

```sh
python -m pip install -e ".[studio]"
cd web
npm ci
npm run local
cd ..
geoassert studio
```

**From a prebuilt wheel**, download the wheel and `SHA256SUMS.txt` from [GitHub Releases](https://github.com/itszphuang/GeoAssert/releases). Verify the checksum, then run these commands in the download directory. The wheel includes the UI and all replays, so Node is unnecessary.

```sh
python -m pip install "geoassert-0.3.0-py3-none-any.whl[studio]"
geoassert studio
```

**From the built source archive**, use the `geoassert-0.3.0.tar.gz` attachment under Assets. GitHub’s automatic source archives require the checkout instructions above.

```sh
tar -xzf geoassert-0.3.0.tar.gz
cd geoassert-0.3.0
python -m pip install ".[studio]"
geoassert studio
```

Open [local Studio](http://127.0.0.1:8765/) after starting the server. For a local mock, use `geoassert studio --enable-mock`. The server accepts a fixed plate example only. See [installation and reproduction](docs/reproduction.md) for development tests and [the execution boundary](docs/execution.md) before running any Python program.

## Nine-model benchmark

Select a model in the [comparison table](https://itszphuang.github.io/GeoAssert/#benchmark) to see all five strategies on the same tasks. The overview and details share one filter, starting with the 36 complex faults. Try [GPT-6 Luna → G12](https://itszphuang.github.io/GeoAssert/benchmark.html?model=gpt-6-luna&group=complex&arm=C&task=G12) to inspect a case where execution-only repair succeeded and GeoAssert Full failed. **Explore benchmark** opens the [full report](https://itszphuang.github.io/GeoAssert/benchmark.html) for the selected task group. Select a model to carry it into the report, where you can switch between USD and CNY.

| Scope | Count |
|---|---:|
| Models × constructed tasks × evaluation policies | 9 × 72 × 5 |
| First-run positions | 3,240 |
| Additional C runs on 12 prespecified tasks per model | 216 |
| Total evaluation records | 3,456 |

The 72 inputs comprise 24 standard programs, 36 complex faults and 12 correct starts with conflicting checks. Every policy receives the same constructed R0 for a task. Model samples, policies and repeats share designs.

| Independently correct | A · Initial | B · Execution only | C · Full | D · Editable checks | E · Latest attempt |
|---|---:|---:|---:|---:|---:|
| Standard | 54/216 | 107/216 | 214/216 | 214/216 | 214/216 |
| Complex | 0/324 | 25/324 | 297/324 | 286/324 | 294/324 |
| False-alarm pressure | 108/108 | 108/108 | 77/108 | 98/108 | 84/108 |

On the standard tasks, C, D and E tied. D finished lower than C on complex faults and higher under conflicting checks. These separate samples do not isolate the effects of contract locking or rollback.

Across the 108 three-run C triplets, **88/108** had consistent outcomes. **83** were always correct and **5** always incorrect. Repeats stay out of the first-run table.

<details>
<summary>Historical evaluation · paired-2.1</summary>

The [original two-model study](docs/evaluation.md) has 240 records. Execution-only repair delivered 12/24 correct programs on both models. Full delivered 24/24 on Sol and 23/24 on Flash. Of the 18 initially wrong programs, B repaired 6/18 on both and C repaired 18/18 and 17/18 respectively. The new batch reran all 24 inputs, including Sol and Flash.

</details>

## Limitations & reproducibility

This benchmark measures repair of supplied programs. It cannot estimate unconstrained CAD generation accuracy or natural false-alarm prevalence. Finite tests can miss defects, and the verifier and independent scorer both use OCCT.

All 3,456 positions have records. The batch remains **partial** with four unresolved E outcomes and five unconfirmed API charges. These overlap. There is no ranking. Sol and Astra have unknown complex-group C costs because each has an unconfirmed R08 request.

Run both checks from the checkout or extracted source distribution.

```sh
python eval/run_nine.py --verify
python eval/run_mini_eval.py --verify
```

The [public ledger](web/public/benchmark/v2/) supports reclassifying saved measurements, repricing metered calls and recomputing counts. It omits exact request times, raw model patches and private journals. Re-executing every generated program requires those original materials. [Release notes](docs/releases/0.3.0.md) list the distribution files and verification steps.

## License & acknowledgements

GeoAssert is source-available under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE), SPDX `LicenseRef-MITNC-1.0`. Section 2 specifies the exclusions. The CAD runtime uses CadQuery and Open CASCADE. The Studio uses React and Three.js. Dependencies and typefaces retain their own terms in the [third-party notices](web/THIRD_PARTY_NOTICES.txt).
