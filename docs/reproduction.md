# Reproduction

Use **Python 3.11**. Start each installation in its own empty virtual environment. Use the **v0.3.0** tag or the wheel and source distribution under [GitHub Releases](https://github.com/itszphuang/GeoAssert/releases). Installation needs a package index or a prepared dependency cache. The application and offline checks need no provider account, API key or exchange-rate lookup.

On Linux install the system libraries needed by OCCT, VTK and libseccomp. The [Windows and Linux workflow](../.github/workflows/ci.yml) lists the runner dependencies. Do not run generated Python through the trusted local CLI. See the [execution boundary](execution.md).

## A. Fresh Git checkout

Check out the `v0.3.0` tag for this version. Its tracked sources include the schemas and checked UI data. A clone does not include `web/local-dist` or bundled Python resources. Installing the editable package alone is insufficient.

Activate a fresh environment and run the following at the repository root with Node **22.12+** and npm.

```sh
python -m pip install -e ".[studio]"
cd web
npm ci
npm run local
cd ..
geoassert studio
```

Editable mode lets Studio resolve the checkout's schemas and newly built UI. Run `npm run local` again after UI changes. For a non-editable installation, use the wheel or a bundled source distribution below.

## B. Prebuilt wheel

From the directory containing the downloaded or locally built wheel, check its SHA-256 against the accompanying sums. No Node installation is required.

```sh
python -m pip install "geoassert-0.3.0-py3-none-any.whl[studio]"
python -m pip check
geoassert eval --batch paired-nine-1
geoassert studio
```

## C. Built source distribution

Use the `geoassert-0.3.0.tar.gz` asset with the published checksum. It includes the generated local UI, schemas, manifests and public evaluation evidence. GitHub’s automatic source snapshots follow the fresh checkout instructions instead. Extract it before installing so the offline tools have access to the source tree.

```sh
tar -xzf geoassert-0.3.0.tar.gz
cd geoassert-0.3.0
python -m pip install ".[studio]"
python eval/run_mini_eval.py --verify
python eval/run_nine.py --verify
geoassert studio
```

All three paths serve [local Studio](http://127.0.0.1:8765/) and the [local benchmark](http://127.0.0.1:8765/benchmark.html). The loopback server defaults to replay only. To enable just the reviewed local plate, stop that server and run `geoassert studio --enable-mock`.

## Verify the public evidence

Use an editable checkout or extracted source archive. The verification commands are offline. The original mini-evaluation script must have `--verify` for read-only use.

```sh
python tools/check_frozen.py
python eval/run_mini_eval.py --verify
python eval/run_nine.py --verify
geoassert eval --batch paired-nine-1 --model gpt-6.2-sol
geoassert run --provider mock
geoassert trace results/mock/trace.json
```

The [new evaluator](nine-model-benchmark.md) checks saved observations, reprices the de-identified usage by tariff band, reconstructs first-run and repeat counts, and verifies the original summary commitments. It cannot independently recover private request times or rerun all model-written patches from the public package. The optional `--host` check requires the original sealed operator journals and v1 archive. Do not use that flag in a public checkout or CI.

### Keep the two locks separate

The root `uv.lock` is **archival evidence** for both experiments, including the original 0.2.0 environment. Do not regenerate it. The active [0.3.0 environment lock](../tools/rc-env/uv.lock) resolves the current project as a local editable dependency. Use pip as above or run `uv lock --project tools/rc-env --check` and `uv sync --project tools/rc-env --locked` for the developer environment. Bare `uv sync` at the repository root would target the archival lock.

## Build a local candidate

Start from a clean Git checkout on an unmodified index. In addition to Python and Node, install local Chrome or Playwright Chromium and FFmpeg with ffprobe. Keep build and review outputs outside the candidate source list.

```sh
python -m pip install -e ".[dev,studio,eval]"
python tools/check_frozen.py --index
python -m pytest -q
python eval/run_mini_eval.py --verify
python eval/run_nine.py --verify
cd web
npm ci
npm run types
npm run typecheck
npm run build
npm run local
npm test
node scripts/view.mjs
node scripts/plot-audit.mjs
node scripts/performance.mjs
cd ..
python tools/release_candidate.py --out results/v0.3.0-rc4/upload --receipt results/v0.3.0-rc4/site.json
python tools/validate_release.py --dist results/v0.3.0-rc4/upload
python tools/audit_release.py --history --strict-media --dist results/v0.3.0-rc4/upload
```

The plot audit independently reconstructs first-run coordinates, checks labeled points and off-chart exceptions across widths, currencies and scales, and records measured positions in `point-coordinates.json`. The packaging step refuses an existing output directory. To repeat a build use a new candidate workspace. Keep previous packages intact. The static build uses `/GeoAssert/` and the wheel uses `/`. Both include `benchmark.html`. For the [manual release checklist and rollback procedure](releases/0.3.0.md), keep the Git SHA, the validated Pages file inventory and the three checksums together.

## Inspect an existing delivery

From a source checkout or extracted source distribution with GeoAssert installed, run these commands from the project root.

```powershell
python tools/validate_release.py --source-only
geoassert trace web/public/traces/v21_hydraulic_manifold.json
```

The source audit includes untracked candidates in a Git checkout. It reconciles both evaluation ledgers in read-only mode and checks all three manifests. The historical budgets remain strictly below 300,000 bytes per GLB and 10,000,000 bytes per historical budget scope. New replay assets must stay strictly below 350,000 bytes per GLB and 14,000,000 bytes for the entire collection, including the presentation index and stills.

To check a separately installed wheel, run `geoassert studio --enable-mock` in its own environment. From the staged `web/` directory, pass its actual loopback URL to the browser scripts.

```powershell
node scripts/smoke.mjs http://127.0.0.1:8765/
node scripts/view.mjs http://127.0.0.1:8765/
node scripts/performance.mjs http://127.0.0.1:8765/
```

Reports identify the build digest, browser, renderer, viewport, device pixel ratio, network, navigation type and transferred bytes. The 720 × 450 CSS viewport at DPR 2 checks reflow for a 1440 × 900 display at 200%. Emulation cannot measure phone hardware or hosted Pages performance.

## Regenerate authored demonstrations

Install the development dependencies, run `npm ci` inside `web/` and use local Chrome with WebGL 2. Motion capture also requires FFmpeg with FFV1, libwebp, libvpx-vp9 and libx264. Start in the project root with new output directories.

```powershell
python examples/showcase_specs/generate.py --stage results/authoring --prototype
python examples/showcase_specs/generate.py --stage results/authoring --output results/candidate
python examples/showcase_specs/prepare.py results/candidate
cd web
node scripts/posters.mjs ../results/candidate
cd ..
python examples/showcase_specs/prepare.py results/candidate --finish
python tools/render_showreel.py --public results/candidate/public --work results/capture --preview
python tools/render_showreel.py --public results/candidate/public --work results/capture
```

The three-part prototype stays outside release manifests. For a separate visual review, run `node scripts/posters.mjs ../results/authoring --prototype` from `web/` after the first command. Repeated generation reuses a qualified attempt only when its locked inputs match. Keep failed runs. If a case or renderer changes, use a fresh export and capture directory.

Run paths in `results/candidate/inventory.json` resolve under the authoring directory. Each qualified run retains its locked contract, measured trajectory, selected STEP, reimport check and worker solids. STEP reimport must yield one valid solid within 0.01 mm³ of the selected complete body. Large binary frames pass through the OCCT file reader after an exact byte check. Worker execution and measurement logic stay unchanged. Native timing, tessellation, STEP metadata and surface sampling can vary by platform.

The capture lock identifies the renderer, inputs and FFmpeg. The preview compares the loop endpoint with frame zero. The lossless master uses samples 0 through 839 and stays outside the site. Inspect the frames, four encodes and two posters before promotion. In a fresh build tree, replace only the new v2.1 assets from the staged public directory. Keep the archived manifests, evaluation files and site shell. Copy `results/capture/approved-media.json` to `web/approved-media.json`. Regenerate the types and run all checks above. The registry rejects orphaned or mismatched geometry.

## Optional recordings

`python tools/record_showcase.py preflight` inspects the six inputs offline. It reads no key and sends no request. A named plan requires a new campaign ID, supported model and endpoint, local runner digest, attempt limit and hard USD ceiling. The per-token costs in the adapter are planning assumptions. Confirm them before authorizing that plan.

The separate execution subcommand requires explicit authorization for the exact plan, its digest, a paid-dispatch flag and a dedicated process-scoped credential. Each campaign has its own request namespace, SQLite ledger and atomic reservations. Missing usage, unsettled attempts, rate changes and insufficient budget stop dispatch. Reconcile before resuming. Preserve incomplete trajectories. The tool has no publication path. A later collection needs independent provenance review, sanitization and complete release checks.

## Earlier benchmark smoke checks

```powershell
python benchmark/generation/localization.py --smoke
python benchmark/generation/inject_errors.py --smoke
python benchmark/generation/synthesize_assertions.py --smoke --no-symmetry
python benchmark/generation/gate_samples.py --smoke --no-symmetry
python benchmark/generation/build_benchmark.py --smoke --no-symmetry
```

The optional benchmark extra enables corpus download tools. A full rebuild may download external data. Review upstream terms first. No downloaded corpus is needed for the tests above.
