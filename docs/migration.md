# Public migration

The public main baseline was [f802f3035285b1ad530386b8eb7a632aefb540fa](https://github.com/itszphuang/GeoAssert/commit/f802f3035285b1ad530386b8eb7a632aefb540fa). The [0.3.0 candidate](releases/0.3.0.md) packages the nine-model benchmark and three replay collections. Trace schema 2.0 and presentation 2.1 keep their own version numbers.

- The 0.1 import surface, two original test modules, basic example, metrics and benchmark utilities remain. The checker now delegates to typed records, AST splitting, geometry probes and worker supervision.
- `Report.ok` requires a verified terminal contract. Empty contracts, missing mandatory evidence, trailing exceptions and selected parent-only shapes no longer pass. Benchmarks use the explicitly completed terminal, including a declared `result` in the reordering fixture.
- The legacy repair prompt helper remains for callers that depend on the old targeted wording. The agent uses full-program proposals with an external contract.
- The sample corpus tools are independent of the 24-task evaluation. No training corpus is required to run the site or packages.
- The license is [MITNC-1.0](../LICENSE), with the project owner's notice and terms pinned to [v1.0](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE). The web build inventories its bundled software and typefaces locally. The React Three Fiber license comes from its [v9.8.2 tag](https://github.com/pmndrs/react-three-fiber/blob/v9.8.2/LICENSE). Third-party terms continue to apply.
- All three replay collections use measured CAD geometry. Only the approved code and concise rationale are included in model replays. Raw provider envelopes, service credentials, private paths and full provider conversations are excluded. Review applicable output terms and notices before any redistribution.

The Pages workflow defaults to artifact review. Deployment requires a separate explicit dispatch. The installed Studio serves its own root and API on loopback.

## v2.1 presentation

The original presentation shipped in the 0.2.0 candidate. The current package version is 0.3.0. The trace and manifest schemas remain 2.0. The independently versioned [presentation index](../web/public/presentation.json) binds three six-case manifests to their digests. The Studio picker, film, walkthrough and gallery show only the six current v2.1 examples. Existing links can still open either archived collection. Use **Back to current examples** to return.

| Entry | Resolution |
|---|---|
| No parameters | Six new scripted repairs |
| `#studio?collection=v21&case=hydraulic_manifold&r=0&s=-1&check=C01&tab=Source` | Initial full-length right-port test and XZ section |
| `#studio?collection=recorded&case=stepped_manifold&r=1&s=-1&tab=Diff` | Earlier Astra recording, selected at R1 |
| `#studio?collection=scripted&case=stepped_manifold&r=2&s=-1&tab=Diff` | Earlier scripted R2 retry from R0 |
| `?scripted=0` or an old case ID alone | Original model recordings |
| `?scripted=1` | Earlier scripted repairs |

The player serializes a zero-based position in `s`. The terminal sentinel is `-1`. An old position equal to the number of steps also resolves to the terminal. The AST operation index stored in the trace can differ. The old `Repair` tab opens Rationale. Conflicting collection flags and mismatched checks are rejected.

The earlier recorded and scripted cases share 83 geometry paths. Their manifests and old poster URLs stay unchanged. New neutral previews, labeled diagnostic prefixes and OCCT sections have separate URLs. The package contains local fonts, the silent film and two posters. Capture scripts and the lossless master stay out of the runtime UI.

## 0.3.0 benchmark and packaging

Results opens the nine-model overview at `#benchmark`. Choosing a model in the overview now scrolls to `#eval`. Both sections start on the 36 complex faults and share one filter. Use **Explore benchmark** to open the full report. The model and task group can be shared, for example `#eval?model=gpt-6.2-sol&group=all`. The earlier two-model audit remains available through `protocol.html#historical` and `#eval?batch=paired-2.1`. The standalone `benchmark.html` page supports model, strategy, group, currency, task and repeat deep links. The original 240 records stay in paired-2.1. The 3,456 paired-nine-1 positions include 216 repeats.

The version 2 public data projection replaces request times with their tariff bands and omits project ceilings and opening balances from the browser. Source distributions retain both historical protocols and the old billing inputs. The [reproduction guide](reproduction.md) separates Git, wheel and source-archive installation. A clean checkout now explicitly requires an editable install and a local web build. Neither packaged installation needs Node.
