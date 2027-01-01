"""Author the portable Draft 7 contracts. No runtime Python type generator."""

import json
from pathlib import Path

ROOT = Path(__file__).parent
S = {"type": "string"}
N = {"type": "number"}
I = {"type": "integer", "minimum": 0}
B = {"type": "boolean"}
Z = {"type": "null"}
ID = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,96}$"}
URL = {
    "type": "string",
    "pattern": r"^(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.(?:glb|json|webp|step)$",
}


def arr(item, n=None):
    return {
        "type": "array",
        "items": item,
        **({"minItems": n, "maxItems": n} if n else {}),
    }


def enum(values):
    return {"type": "string", "enum": values.split()}


def obj(**fields):
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {k.strip("_"): v for k, v in fields.items()},
        "required": [k for k in fields if not k.startswith("_")],
    }


def ref(name):
    return {"$ref": "#/definitions/" + name}


def nullable(v):
    return {"anyOf": [v, Z]}


def write(name, title, body, defs=None):
    schema = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": title,
        **body,
    }
    if defs:
        schema["definitions"] = defs
    (ROOT / f"{name}.schema.json").write_text(
        json.dumps(schema, indent=2) + "\n", encoding="utf8"
    )


V = arr(N, 3)
VALUE = {"anyOf": [S, N, B, arr(N)]}
VERDICT = enum("PASS FAIL EXEC_ERROR UNVERIFIED")
SOURCE = enum("model scripted user mock")
CATEGORY = enum(
    "direction_error topology_hole dimension_drift fillet_crash symmetry_violation compound_multi_round custom"
)
VERSION = {"const": "2.0"}
COVER = obj(required=I, passed=I, failed=I, skipped=I)
defs = {
    "ContractCheck": obj(
        id=ID,
        raw=S,
        requirement=S,
        required=B,
        scope=S,
        anchor=S,
        expected=VALUE,
        tolerance=nullable(N),
        relative=B,
        unit=nullable(S),
    ),
    "GeometryProps": obj(
        volume=N,
        area=N,
        bbox=V,
        bbox_min=V,
        bbox_max=V,
        center=V,
        vertex_count=I,
        edge_count=I,
        face_count=I,
        solid_count=I,
        cylindrical_faces=nullable(I),
        planar_faces=nullable(I),
        connected_components=nullable(I),
        aspect_ratio=nullable(N),
        through_holes=nullable(I),
        is_valid=B,
        is_watertight=nullable(B),
    ),
    "AssertionResultTrace": obj(
        check_id=ID,
        scope=S,
        status=enum("pass fail skip"),
        expected=VALUE,
        measured=nullable(VALUE),
        expected_display=S,
        measured_display=S,
        detail=S,
        _implicated_step=I,
        normalized_error=nullable(N),
        mapping=S,
        _focus=V,
    ),
    "Focus": obj(
        target=V, radius=N, basis=enum("whole_part changed_volume tool workplane")
    ),
    "Usage": obj(
        input_tokens=nullable(I), output_tokens=nullable(I), latency_ms=nullable(N)
    ),
}
span = dict(
    index=I,
    label=S,
    target=S,
    anchor=S,
    step_source=S,
    start_line=I,
    end_line=I,
    col_offset=I,
    end_col_offset=I,
)
art = dict(_props=ref("GeometryProps"), _mesh_url=URL, _edges_url=URL, _error=S)
checks = arr(ref("AssertionResultTrace"))
defs["StepTrace"] = obj(
    **span,
    ok=B,
    exec_time_ms=N,
    **art,
    _tool_url=URL,
    _camera_focus_hint=ref("Focus"),
    assertions=checks,
)
defs["Terminal"] = obj(
    output=S,
    completed=B,
    valid_output=nullable(B),
    **art,
    _step_url=URL,
    _failure_kind=enum(
        "invalid_output timeout native_crash exception infrastructure cancelled"
    ),
)
contract = arr(ref("ContractCheck"))
score = {
    "type": "array",
    "items": [{"enum": [0, 1]}, I, I, N],
    "minItems": 4,
    "maxItems": 4,
}
defs["RoundTrace"] = obj(
    round_index=I,
    parent_round=nullable(I),
    source=SOURCE,
    code=S,
    contract_revision=S,
    _revised_contract=contract,
    _contract_changes=arr(S),
    diagnosis_summary=S,
    repair_rationale=S,
    prompt_status=enum("not_sent withheld approved"),
    _repair_prompt_sent=S,
    unified_diff_from_parent=S,
    code_fingerprint=S,
    report_signature=S,
    score=score,
    coverage=COVER,
    baseline_coverage=COVER,
    decision=enum("initial accepted rejected_rollback ineligible"),
    decision_reason=S,
    retained_round=nullable(I),
    verdict=VERDICT,
    steps=arr(ref("StepTrace")),
    terminal=ref("Terminal"),
    final_assertions=checks,
    unmapped_assertions=checks,
    usage=ref("Usage"),
    unavailable_error_terms=arr(ID),
    _infrastructure_error=S,
)
trace = obj(
    schema_version=VERSION,
    id=ID,
    run_id=ID,
    title=S,
    category=CATEGORY,
    difficulty=enum("standard challenging multi-round custom"),
    prompt=S,
    provenance=obj(
        mode=enum("recorded scripted live"),
        initial_source=SOURCE,
        defect_origin=enum("seeded observed unknown"),
        model_name=nullable(S),
        model_version=nullable(S),
        prompt_version=S,
        engine_version=S,
        cadquery_version=S,
        occt_version=S,
    ),
    geometry=obj(unit={"const": "mm"}, up={"const": "Z"}, cad_to_viewer=arr(N, 16)),
    contract_assertions=contract,
    rounds=arr(ref("RoundTrace")),
    summary=obj(
        selected_round=nullable(I),
        stop_reason=enum("verified budget stagnated error cancelled policy_stop"),
        verdict=VERDICT,
        converged=B,
        total_rounds=I,
        initial_passed=I,
        final_passed=nullable(I),
        total_assertions=I,
        total_latency_ms=nullable(N),
    ),
)
write("trace", "TraceCase", trace, defs)
payloads = {
    "plan_ready": obj(contract=contract),
    "round_started": obj(round_index=I, parent_round=nullable(I), code=S),
    "steps_split": obj(steps=arr(obj(**span))),
    "step_executed": obj(round_index=I, step=ref("StepTrace")),
    "round_verified": obj(round=ref("RoundTrace")),
    "run_complete": obj(trace=trace),
    "cancelled": obj(reason=S, _trace=trace),
    "error": obj(reason=S, _trace=trace),
}
events = {
    "oneOf": [
        obj(
            schema_version=VERSION,
            run_id=ID,
            seq={"type": "integer", "minimum": 1},
            type={"const": key},
            data=value,
        )
        for key, value in payloads.items()
    ]
}
write("event", "RunEvent", events, defs)
write(
    "manifest",
    "Manifest",
    obj(
        schema_version=VERSION,
        cases=arr(
            obj(
                id=ID,
                title=S,
                category=CATEGORY,
                trace_url=URL,
                poster_url=URL,
                after_url=URL,
                finding=S,
                source=S,
                verdict=VERDICT,
                selected_round=I,
                before=COVER,
                after=COVER,
            ),
            6,
        ),
    ),
)
stat = obj(n=I, total=I)
cost = obj(
    calls=I,
    repairs=I,
    input_tokens=nullable(I),
    output_tokens=nullable(I),
    latency_ms=nullable(N),
    currency=S,
    estimated=nullable(N),
    unknown=N,
    reasoning_tokens=nullable(I),
)
condition = obj(
    initial=stat,
    modified=stat,
    weakened=stat,
    planned=I,
    attempted=I,
    missing=I,
    unresolved=I,
    incorrect=I,
    correct=I,
    detection=nullable(stat),
    false_alarm=nullable(stat),
    repairs=stat,
    regressions=stat,
    unresolved_from_correct=I,
    unresolved_from_incorrect=I,
    visible_pass_by=arr(I, 4),
    attempted_by=arr(I, 4),
    never_passed=I,
    unverified=I,
    skipped=I,
    cost=cost,
)
pair = obj(wins=I, losses=I, ties=I, unresolved=I)
stats = obj(
    conditions=obj(**{k: ref("Condition") for k in "ABCDE"}),
    pairs=obj(C_A=pair, C_B=pair, C_D=pair, C_E=pair),
)
base = dict(schema_version=VERSION, protocol_version=S, provenance=S)
write(
    "evaluation",
    "MiniEval",
    {
        "oneOf": [
            obj(**base, status={"const": "EVAL_PENDING"}),
            obj(
                **base,
                status=enum("EVAL_PARTIAL EVAL_COMPLETE"),
                model_version=S,
                overall=ref("Stats"),
                families={"type": "object", "additionalProperties": ref("Stats")},
                missing=arr(S),
                unresolved=arr(S),
            ),
        ]
    },
    {"Condition": condition, "Stats": stats},
)

# Presentation annotations have an independent version. The v2.0 execution,
# manifest and evaluation schemas are deliberately untouched.
SHA = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
STEP_INDEX = {"type": "integer", "minimum": 1}
COLLECTION = enum("v21 recorded scripted")
presentation_defs = {
    "Station": obj(
        round=I, step_index=nullable(STEP_INDEX), check_id=ID,
        scope=enum("step final unmapped"), layer=enum("solid section tool plane"),
        _operation_check=ID,
    ),
    "Section": obj(
        round=I, scope={"const":"final"}, check_id=ID,
        point=V, normal=V, camera=V, probe=arr(N,7), brep_sha256=SHA,
        residual_mm3={"type":"number","minimum":0},
        mesh_url=URL, edges_url=URL, outline_url=URL, image_url=URL,
        _residual_url=URL, _visible_url=URL,
    ),
    "StationCase": obj(
        case_id=ID, role=enum("port cutters blend pin pitch mirror"),
        trace_sha256=SHA, station=ref("Station"), camera=V,
        stills=arr(obj(round=I, diagnostic_step=nullable(STEP_INDEX), image_url=URL)),
        sections=arr(ref("Section")),
        _gap=obj(round=I,step_index=nullable(STEP_INDEX),before_url=URL,after_url=URL),
    ),
    "ReplayCollection": obj(
        collection_id=COLLECTION, label=S, mode=enum("scripted recorded"),
        manifest_url=URL, manifest_sha256=SHA, cases=arr(ref("StationCase"),6),
    ),
    "Film": obj(
        collection_id={"const":"v21"}, case_id=ID, check_id=ID, scope={"const":"final"},
        unit={"const":"mm³"}, probe=arr(N,7), initial=I, rejected=I, parent=I, selected=I,
        before=N, after=N, required=I, passed=I, verdict={"const":"PASS"},
        patch=arr(S,2), trace_sha256=SHA, fps={"const":60}, frames={"const":840},
        cues=arr(obj(start=I, end=I, caption=S),5),
    ),
}
write("presentation","PresentationIndex",obj(
    presentation_version={"const":"2.1"}, default_collection={"const":"v21"},
    collections=arr(ref("ReplayCollection"),3), film=ref("Film")
),presentation_defs)
