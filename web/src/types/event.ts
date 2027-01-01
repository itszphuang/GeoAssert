// Generated from schemas/event.schema.json

export type RunEvent =
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "plan_ready";
      data: {
        contract: ContractCheck[];
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "round_started";
      data: {
        round_index: number;
        parent_round: number | null;
        code: string;
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "steps_split";
      data: {
        steps: {
          index: number;
          label: string;
          target: string;
          anchor: string;
          step_source: string;
          start_line: number;
          end_line: number;
          col_offset: number;
          end_col_offset: number;
        }[];
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "step_executed";
      data: {
        round_index: number;
        step: StepTrace;
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "round_verified";
      data: {
        round: RoundTrace;
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "run_complete";
      data: {
        trace: {
          schema_version: "2.0";
          id: string;
          run_id: string;
          title: string;
          category:
            | "direction_error"
            | "topology_hole"
            | "dimension_drift"
            | "fillet_crash"
            | "symmetry_violation"
            | "compound_multi_round"
            | "custom";
          difficulty: "standard" | "challenging" | "multi-round" | "custom";
          prompt: string;
          provenance: {
            mode: "recorded" | "scripted" | "live";
            initial_source: "model" | "scripted" | "user" | "mock";
            defect_origin: "seeded" | "observed" | "unknown";
            model_name: string | null;
            model_version: string | null;
            prompt_version: string;
            engine_version: string;
            cadquery_version: string;
            occt_version: string;
          };
          geometry: {
            unit: "mm";
            up: "Z";
            /**
             * @minItems 16
             * @maxItems 16
             */
            cad_to_viewer: [
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number
            ];
          };
          contract_assertions: ContractCheck[];
          rounds: RoundTrace[];
          summary: {
            selected_round: number | null;
            stop_reason: "verified" | "budget" | "stagnated" | "error" | "cancelled" | "policy_stop";
            verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
            converged: boolean;
            total_rounds: number;
            initial_passed: number;
            final_passed: number | null;
            total_assertions: number;
            total_latency_ms: number | null;
          };
        };
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "cancelled";
      data: {
        reason: string;
        trace?: {
          schema_version: "2.0";
          id: string;
          run_id: string;
          title: string;
          category:
            | "direction_error"
            | "topology_hole"
            | "dimension_drift"
            | "fillet_crash"
            | "symmetry_violation"
            | "compound_multi_round"
            | "custom";
          difficulty: "standard" | "challenging" | "multi-round" | "custom";
          prompt: string;
          provenance: {
            mode: "recorded" | "scripted" | "live";
            initial_source: "model" | "scripted" | "user" | "mock";
            defect_origin: "seeded" | "observed" | "unknown";
            model_name: string | null;
            model_version: string | null;
            prompt_version: string;
            engine_version: string;
            cadquery_version: string;
            occt_version: string;
          };
          geometry: {
            unit: "mm";
            up: "Z";
            /**
             * @minItems 16
             * @maxItems 16
             */
            cad_to_viewer: [
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number
            ];
          };
          contract_assertions: ContractCheck[];
          rounds: RoundTrace[];
          summary: {
            selected_round: number | null;
            stop_reason: "verified" | "budget" | "stagnated" | "error" | "cancelled" | "policy_stop";
            verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
            converged: boolean;
            total_rounds: number;
            initial_passed: number;
            final_passed: number | null;
            total_assertions: number;
            total_latency_ms: number | null;
          };
        };
      };
    }
  | {
      schema_version: "2.0";
      run_id: string;
      seq: number;
      type: "error";
      data: {
        reason: string;
        trace?: {
          schema_version: "2.0";
          id: string;
          run_id: string;
          title: string;
          category:
            | "direction_error"
            | "topology_hole"
            | "dimension_drift"
            | "fillet_crash"
            | "symmetry_violation"
            | "compound_multi_round"
            | "custom";
          difficulty: "standard" | "challenging" | "multi-round" | "custom";
          prompt: string;
          provenance: {
            mode: "recorded" | "scripted" | "live";
            initial_source: "model" | "scripted" | "user" | "mock";
            defect_origin: "seeded" | "observed" | "unknown";
            model_name: string | null;
            model_version: string | null;
            prompt_version: string;
            engine_version: string;
            cadquery_version: string;
            occt_version: string;
          };
          geometry: {
            unit: "mm";
            up: "Z";
            /**
             * @minItems 16
             * @maxItems 16
             */
            cad_to_viewer: [
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number,
              number
            ];
          };
          contract_assertions: ContractCheck[];
          rounds: RoundTrace[];
          summary: {
            selected_round: number | null;
            stop_reason: "verified" | "budget" | "stagnated" | "error" | "cancelled" | "policy_stop";
            verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
            converged: boolean;
            total_rounds: number;
            initial_passed: number;
            final_passed: number | null;
            total_assertions: number;
            total_latency_ms: number | null;
          };
        };
      };
    };

export interface ContractCheck {
  id: string;
  raw: string;
  requirement: string;
  required: boolean;
  scope: string;
  anchor: string;
  expected: string | number | boolean | number[];
  tolerance: number | null;
  relative: boolean;
  unit: string | null;
}
export interface StepTrace {
  index: number;
  label: string;
  target: string;
  anchor: string;
  step_source: string;
  start_line: number;
  end_line: number;
  col_offset: number;
  end_col_offset: number;
  ok: boolean;
  exec_time_ms: number;
  props?: GeometryProps;
  mesh_url?: string;
  edges_url?: string;
  error?: string;
  tool_url?: string;
  camera_focus_hint?: Focus;
  assertions: AssertionResultTrace[];
}
export interface GeometryProps {
  volume: number;
  area: number;
  /**
   * @minItems 3
   * @maxItems 3
   */
  bbox: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  bbox_min: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  bbox_max: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  center: [number, number, number];
  vertex_count: number;
  edge_count: number;
  face_count: number;
  solid_count: number;
  cylindrical_faces: number | null;
  planar_faces: number | null;
  connected_components: number | null;
  aspect_ratio: number | null;
  through_holes: number | null;
  is_valid: boolean;
  is_watertight: boolean | null;
}
export interface Focus {
  /**
   * @minItems 3
   * @maxItems 3
   */
  target: [number, number, number];
  radius: number;
  basis: "whole_part" | "changed_volume" | "tool" | "workplane";
}
export interface AssertionResultTrace {
  check_id: string;
  scope: string;
  status: "pass" | "fail" | "skip";
  expected: string | number | boolean | number[];
  measured: (string | number | boolean | number[]) | null;
  expected_display: string;
  measured_display: string;
  detail: string;
  implicated_step?: number;
  normalized_error: number | null;
  mapping: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  focus?: [number, number, number];
}
export interface RoundTrace {
  round_index: number;
  parent_round: number | null;
  source: "model" | "scripted" | "user" | "mock";
  code: string;
  contract_revision: string;
  revised_contract?: ContractCheck[];
  contract_changes?: string[];
  diagnosis_summary: string;
  repair_rationale: string;
  prompt_status: "not_sent" | "withheld" | "approved";
  repair_prompt_sent?: string;
  unified_diff_from_parent: string;
  code_fingerprint: string;
  report_signature: string;
  /**
   * @minItems 4
   * @maxItems 4
   */
  score: [0 | 1, number, number, number];
  coverage: {
    required: number;
    passed: number;
    failed: number;
    skipped: number;
  };
  baseline_coverage: {
    required: number;
    passed: number;
    failed: number;
    skipped: number;
  };
  decision: "initial" | "accepted" | "rejected_rollback" | "ineligible";
  decision_reason: string;
  retained_round: number | null;
  verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
  steps: StepTrace[];
  terminal: Terminal;
  final_assertions: AssertionResultTrace[];
  unmapped_assertions: AssertionResultTrace[];
  usage: Usage;
  unavailable_error_terms: string[];
  infrastructure_error?: string;
}
export interface Terminal {
  output: string;
  completed: boolean;
  valid_output: boolean | null;
  props?: GeometryProps;
  mesh_url?: string;
  edges_url?: string;
  error?: string;
  step_url?: string;
  failure_kind?: "invalid_output" | "timeout" | "native_crash" | "exception" | "infrastructure" | "cancelled";
}
export interface Usage {
  input_tokens: number | null;
  output_tokens: number | null;
  latency_ms: number | null;
}
