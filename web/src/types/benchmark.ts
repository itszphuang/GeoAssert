// Generated from schemas/benchmark.schema.json

export interface Benchmark {
  batch: "paired-nine-1";
  seal: string;
  version: 2;
  protocol_sha256: string;
  frozen: string;
  planned: 3456;
  first: 3240;
  repeats: 216;
  missing: number;
  unresolved: number;
  status: "complete" | "partial";
  fx: {
    date: string;
    usd_cny: string;
    source: string;
  };
  /**
   * @minItems 72
   * @maxItems 72
   */
  tasks: [
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task,
    Task
  ];
  /**
   * @minItems 12
   * @maxItems 12
   */
  repeat_tasks: [string, string, string, string, string, string, string, string, string, string, string, string];
  arms: {
    A: string;
    B: string;
    C: string;
    D: string;
    E: string;
  };
  /**
   * @minItems 9
   * @maxItems 9
   */
  models: [ModelRow, ModelRow, ModelRow, ModelRow, ModelRow, ModelRow, ModelRow, ModelRow, ModelRow];
  usage: {
    USD: Ledger;
    CNY: Ledger;
  };
}
export interface Task {
  id: string;
  family: string;
  group: string;
  title: string;
  brief: string;
}
export interface ModelRow {
  id:
    | "gpt-6-luna"
    | "gpt-6.2-sol"
    | "gpt-6.3-astra"
    | "deepseek-v4.1-flash-1214"
    | "deepseek-v4-pro-0813"
    | "qwen3.8-flash"
    | "qwen4-max"
    | "glm-5.4"
    | "kimi-k3.1-pro";
  currency: "USD" | "CNY";
  /**
   * @minItems 0
   * @maxItems 400
   */
  versions: string[];
  unconfirmed: number;
  groups: {
    standard: Cohort;
    complex: Cohort;
    pressure: Cohort;
    dependencies: Cohort;
    topology: Cohort;
    multiple: Cohort;
    all: Cohort;
  };
  stability: Stability;
  main: Bill;
  extra: Bill;
  pilot: Bill;
  missing: number;
  unresolved: number;
  file: string;
  sha256: string;
}
export interface Cohort {
  arms: {
    A: Metric;
    B: Metric;
    C: Metric;
    D: Metric;
    E: Metric;
  };
  pairs: {
    A: Pair;
    B: Pair;
    D: Pair;
    E: Pair;
  };
}
export interface Metric {
  planned: number;
  correct: number;
  incorrect: number;
  unresolved: number;
  missing: number;
  initial_good: number;
  initial_bad: number;
  repaired: number;
  regressed: number;
  false_alarms: number;
  detected: number;
  triggered: number;
  rewritten: number;
  modified: number;
  revised: number;
  weakened: number;
  retargeted: number;
  skipped: number;
  skipped_tasks: number;
  failed: number;
  no_call: number;
  unresolved_good: number;
  unresolved_bad: number;
  cost_nano: number | null;
  bill: Bill;
}
export interface Bill {
  calls: number;
  known_nano: number;
  charge_nano: number;
  held_nano: number;
  unknown: number;
  failures: number;
  milliseconds: number;
}
export interface Pair {
  wins: number;
  losses: number;
  ties: number;
  unresolved: number;
}
export interface Stability {
  consistent: number;
  complete: number;
  always_correct: number;
  always_wrong: number;
  /**
   * @minItems 12
   * @maxItems 12
   */
  details: [Trial, Trial, Trial, Trial, Trial, Trial, Trial, Trial, Trial, Trial, Trial, Trial];
}
export interface Trial {
  task: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  outcomes: [
    "correct" | "incorrect" | "unresolved" | "missing",
    "correct" | "incorrect" | "unresolved" | "missing",
    "correct" | "incorrect" | "unresolved" | "missing"
  ];
  consistent: boolean | null;
  /**
   * @minItems 3
   * @maxItems 3
   */
  elapsed_ms: [number | null, number | null, number | null];
  /**
   * @minItems 3
   * @maxItems 3
   */
  cost_nano: [number | null, number | null, number | null];
  /**
   * @minItems 3
   * @maxItems 3
   */
  latency_ms: [number | null, number | null, number | null];
}
export interface Ledger {
  pilot: Bill;
  main: Bill;
  repeat: Bill;
}
