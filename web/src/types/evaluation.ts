// Generated from schemas/evaluation.schema.json

export type MiniEval =
  | {
      schema_version: "2.0";
      protocol_version: string;
      provenance: string;
      status: "EVAL_PENDING";
    }
  | {
      schema_version: "2.0";
      protocol_version: string;
      provenance: string;
      status: "EVAL_PARTIAL" | "EVAL_COMPLETE";
      model_version: string;
      overall: Stats;
      families: {
        [k: string]: Stats;
      };
      missing: string[];
      unresolved: string[];
    };

export interface Stats {
  conditions: {
    A: Condition;
    B: Condition;
    C: Condition;
    D: Condition;
    E: Condition;
  };
  pairs: {
    C_A: {
      wins: number;
      losses: number;
      ties: number;
      unresolved: number;
    };
    C_B: {
      wins: number;
      losses: number;
      ties: number;
      unresolved: number;
    };
    C_D: {
      wins: number;
      losses: number;
      ties: number;
      unresolved: number;
    };
    C_E: {
      wins: number;
      losses: number;
      ties: number;
      unresolved: number;
    };
  };
}
export interface Condition {
  initial: {
    n: number;
    total: number;
  };
  modified: {
    n: number;
    total: number;
  };
  weakened: {
    n: number;
    total: number;
  };
  planned: number;
  attempted: number;
  missing: number;
  unresolved: number;
  incorrect: number;
  correct: number;
  detection: {
    n: number;
    total: number;
  } | null;
  false_alarm: {
    n: number;
    total: number;
  } | null;
  repairs: {
    n: number;
    total: number;
  };
  regressions: {
    n: number;
    total: number;
  };
  unresolved_from_correct: number;
  unresolved_from_incorrect: number;
  /**
   * @minItems 4
   * @maxItems 4
   */
  visible_pass_by: [number, number, number, number];
  /**
   * @minItems 4
   * @maxItems 4
   */
  attempted_by: [number, number, number, number];
  never_passed: number;
  unverified: number;
  skipped: number;
  cost: {
    calls: number;
    repairs: number;
    input_tokens: number | null;
    output_tokens: number | null;
    latency_ms: number | null;
    currency: string;
    estimated: number | null;
    unknown: number;
    reasoning_tokens: number | null;
  };
}
