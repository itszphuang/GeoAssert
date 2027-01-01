// Generated from schemas/benchmark-records.schema.json

export interface BenchmarkRecords {
  batch: "paired-nine-1";
  seal: string;
  model:
    | "gpt-6-luna"
    | "gpt-6.2-sol"
    | "gpt-6.3-astra"
    | "deepseek-v4.1-flash-1214"
    | "deepseek-v4-pro-0813"
    | "qwen3.8-flash"
    | "qwen4-max"
    | "glm-5.4"
    | "kimi-k3.1-pro";
  /**
   * @minItems 1
   * @maxItems 3
   */
  pilots: [Call] | [Call, Call] | [Call, Call, Call];
  /**
   * @minItems 384
   * @maxItems 384
   */
  rows: [
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery,
    Delivery
  ];
  version: 2;
}
export interface Call {
  uid: string;
  request_hash: string;
  response_hash: string | null;
  actual: string | null;
  usage: {
    input: number;
    output: number;
    cached: number;
    cache_write: number;
    reasoning: number;
  } | null;
  latency: number | null;
  status: "settled" | "unknown";
  outcome: string;
  hold: number | null;
  charge: number | null;
  estimate: number | null;
  tariff_band: "flat" | "peak" | "off_peak";
}
export interface Delivery {
  task: string;
  arm: "A" | "B" | "C" | "D" | "E";
  repeat: number;
  initial: "correct" | "incorrect" | "unresolved" | "missing";
  outcome: "correct" | "incorrect" | "unresolved" | "missing";
  reason: string;
  failure: string | null;
  selected: number | null;
  reason_scored: string | null;
  elapsed_ms: number | null;
  signal: boolean;
  rewritten: boolean;
  modified: boolean;
  revised: boolean;
  weakened: boolean;
  retargeted: boolean;
  skipped: number;
  /**
   * @minItems 0
   * @maxItems 4
   */
  rounds: [] | [Round] | [Round, Round] | [Round, Round, Round] | [Round, Round, Round, Round];
  /**
   * @minItems 0
   * @maxItems 3
   */
  calls: [] | [Call] | [Call, Call] | [Call, Call, Call];
  selection_digest: string | null;
}
export interface Round {
  index: number;
  parent: number | null;
  retained: number;
  hash: string;
  patch: string | null;
  decision: "initial" | "accepted" | "ineligible" | "rejected_rollback";
  verdict: "INITIAL" | "EXECUTED" | "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
  postseal: Coverage | null;
  volume_mm3: number | null;
  why: string;
  active: Coverage | null;
  baseline: Coverage | null;
  revision: string;
  /**
   * @minItems 0
   * @maxItems 12
   */
  changes:
    | []
    | [string]
    | [string, string]
    | [string, string, string]
    | [string, string, string, string]
    | [string, string, string, string, string]
    | [string, string, string, string, string, string]
    | [string, string, string, string, string, string, string]
    | [string, string, string, string, string, string, string, string]
    | [string, string, string, string, string, string, string, string, string]
    | [string, string, string, string, string, string, string, string, string, string]
    | [string, string, string, string, string, string, string, string, string, string, string]
    | [string, string, string, string, string, string, string, string, string, string, string, string];
  terminal: string | null;
  infrastructure: boolean;
  invalid_revision: boolean;
}
export interface Coverage {
  required: number;
  passed: number;
  failed: number;
  skipped: number;
}
