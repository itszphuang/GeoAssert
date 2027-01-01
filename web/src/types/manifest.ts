// Generated from schemas/manifest.schema.json

export interface Manifest {
  schema_version: "2.0";
  /**
   * @minItems 6
   * @maxItems 6
   */
  cases: [
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    },
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    },
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    },
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    },
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    },
    {
      id: string;
      title: string;
      category:
        | "direction_error"
        | "topology_hole"
        | "dimension_drift"
        | "fillet_crash"
        | "symmetry_violation"
        | "compound_multi_round"
        | "custom";
      trace_url: string;
      poster_url: string;
      after_url: string;
      finding: string;
      source: string;
      verdict: "PASS" | "FAIL" | "EXEC_ERROR" | "UNVERIFIED";
      selected_round: number;
      before: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
      after: {
        required: number;
        passed: number;
        failed: number;
        skipped: number;
      };
    }
  ];
}
