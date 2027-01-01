# Verification and selection

## Execution

`split_steps` follows assignment-based fluent chains and identifies 28 terminal operation names. Selectors, point arrays and sketch setup stay attached to the following modeling operation. Helper definitions and unrelated setup remain executable prefix context. A control-flow block that writes the target is atomic. The legacy terminal-loop form keeps its original numbering, including a non-geometric setup slot.

Python AST lines are one-based. Columns are zero-based UTF-8 byte offsets with an exclusive end. The UI decodes the prefix of each line before highlighting the call. A step records both the executable prefix and its original operation slice. Static inspection cannot infer all Python aliases or model intent.

A separate worker runs the complete original program, including trailing statements. The default declared output is `result`. Only current solid geometry is acceptable. An empty stack, a selected face, a parent body outside the stack, or a missing output fails the terminal test.

| Verdict | Rule |
|---|---|
| `EXEC_ERROR` | Unhandled exception, deadline, cancellation during execution or abnormal worker exit |
| `FAIL` | Normal completion with unusable output or at least one measured required failure |
| `UNVERIFIED` | No explicit failure, but insufficient required evidence or a verifier fault |
| `PASS` | Valid complete output and a nonempty mandatory contract whose checks all passed |

Execution faults, invalid outputs and unavailable measurements remain distinguishable. Earlier solids are diagnostic. Optional observations do not establish required coverage.

## Visible assertion language

One declaration per line. The scope defaults to final. For example, the following checks describe a stock-removing cut, a nominal envelope and a bore that must be clear over its full length.

```text
@assert step=2 delta_volume=decrease
@assert final bbox=(40,30,10) tol=0.01
@assert final clear=(0,0,-5,0,0,10,3.95) tol=0.0001
@assert final volume < 0.95 * bbox_vol
@assert final symmetry=XZ,YZ tol=1%
```

- Lengths are in millimetres. Area is in mm² and volume in mm³. `bbox` gives XYZ lengths, `bbox_sorted` sorted lengths, `center` the center of mass and `bbox_min` / `bbox_max` absolute corners. `aspect_ratio` is the longest divided by the shortest extent, unavailable for a degenerate extent.
- `volume` and `area` use the B-Rep. `face_count`, `edge_count`, `vertex_count` and `solid_count` count distinct topology. Degenerate edges are excluded. `cylindrical_faces` and `planar_faces` count OCCT surface types. `connected_components` groups solids transitively at OCCT distances ≤ 10⁻⁷ mm, including touching faces, edges or points.
- `through_holes` is the Euler genus proxy. It cannot establish port position or channel continuity. `is_valid` checks solid validity. `is_watertight` checks the tessellated triangle mesh after vertex processing. A failed probe remains unavailable.
- `clear` and `material` take `(x,y,z,dx,dy,dz,radius)`. The first point and directed length vector define a cylinder. The measured residual is material present in a required clearance, or missing from required stock. Both expect zero. `pitch_x` reports the most discrepant spacing between adjacent top planar face centers along X.
- `delta_volume` and `delta_faces` compare a step with its predecessor. Both accept a numeric target, `increase`, `decrease` or `zero`. The volume sign threshold is the larger of 10⁻⁶ times preceding volume and 10⁻¹² mm³.
- `symmetry` reflects 1,500 seeded surface samples about bounding-center planes. The 98th-percentile deviation is divided by the diagonal. Linux uses closest triangles. Windows uses a dense, independently sampled point cloud. The default deviation threshold is 0.01.
- Counts default to exact comparison. Scalar and length checks default to 5% relative tolerance, numeric volume deltas to 10%. Position and clearance probes default to an absolute 0.0001 in their declared units. A positive relative tolerance at zero has a numerical floor of 10⁻⁷. Prefer explicit absolute tolerances near zero.
- Comparisons accept named measurements, `bbox.x`, `bbox.y`, `bbox.z`, `bbox.volume`, `bbox.diagonal`, arithmetic, Boolean combinations and `abs`, `sqrt`, `min`, `max`. The evaluator walks a limited AST. It does not execute expression strings as Python. Malformed, unreachable and ambiguous checks remain `SKIP` in the denominator.

## Agent decisions

The active contract stores IDs, scope, expected values, tolerances, flags, entity and operation anchors outside editable Python. Candidate step requirements match a unique operation family and target context. A change from a blind to a through cut can preserve the anchor. Multiple matches, renamed entities or a lost operation can leave a target unresolved. This conservative procedure can reject equivalent rewrites.

A replacement loses eligibility if a previously measured mandatory ID is skipped or a valid terminal output is lost. A verified candidate ranks first. Other eligible candidates minimize the lexicographic tuple of execution failure, failed required checks, skipped required checks and the sum of normalized errors on failed measurements. Normalization uses the declared tolerance or, for zero tolerance, the larger of one and target magnitude. Vectors use the largest normalized component. Non-numeric failures are recorded separately. A tie retains the earlier program.

Each rejection spends one attempt. The next diff uses the retained parent. Repeated normalized Python syntax can stop the run, while a smaller error can improve a candidate with the same failing IDs. A selection can remain unresolved. In the editable-contract ablation surviving IDs determine lost coverage. The audit separately records revisions against R0.

## Geometry transport

Meshes, independently sampled feature edges and focus hints use one millimetre, Z-up part frame. The viewer applies a single rotation to map (x, y, z) to (x, z, −y). Mesh deflection starts at max(diagonal / 800, 0.05) mm with angular tolerance 0.15 rad. Edge coordinates use three decimal places. The wire overlay compares aligned terminal programs. A tool envelope is an intended operation, distinct from the measured solid.
