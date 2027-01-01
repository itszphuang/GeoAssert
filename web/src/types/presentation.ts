// Generated from schemas/presentation.schema.json

export interface PresentationIndex {
  presentation_version: "2.1";
  default_collection: "v21";
  /**
   * @minItems 3
   * @maxItems 3
   */
  collections: [ReplayCollection, ReplayCollection, ReplayCollection];
  film: Film;
}
export interface ReplayCollection {
  collection_id: "v21" | "recorded" | "scripted";
  label: string;
  mode: "scripted" | "recorded";
  manifest_url: string;
  manifest_sha256: string;
  /**
   * @minItems 6
   * @maxItems 6
   */
  cases: [StationCase, StationCase, StationCase, StationCase, StationCase, StationCase];
}
export interface StationCase {
  case_id: string;
  role: "port" | "cutters" | "blend" | "pin" | "pitch" | "mirror";
  trace_sha256: string;
  station: Station;
  /**
   * @minItems 3
   * @maxItems 3
   */
  camera: [number, number, number];
  stills: {
    round: number;
    diagnostic_step: number | null;
    image_url: string;
  }[];
  sections: Section[];
  gap?: {
    round: number;
    step_index: number | null;
    before_url: string;
    after_url: string;
  };
}
export interface Station {
  round: number;
  step_index: number | null;
  check_id: string;
  scope: "step" | "final" | "unmapped";
  layer: "solid" | "section" | "tool" | "plane";
  operation_check?: string;
}
export interface Section {
  round: number;
  scope: "final";
  check_id: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  point: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  normal: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  camera: [number, number, number];
  /**
   * @minItems 7
   * @maxItems 7
   */
  probe: [number, number, number, number, number, number, number];
  brep_sha256: string;
  residual_mm3: number;
  mesh_url: string;
  edges_url: string;
  outline_url: string;
  image_url: string;
  residual_url?: string;
  visible_url?: string;
}
export interface Film {
  collection_id: "v21";
  case_id: string;
  check_id: string;
  scope: "final";
  unit: "mm³";
  /**
   * @minItems 7
   * @maxItems 7
   */
  probe: [number, number, number, number, number, number, number];
  initial: number;
  rejected: number;
  parent: number;
  selected: number;
  before: number;
  after: number;
  required: number;
  passed: number;
  verdict: "PASS";
  /**
   * @minItems 2
   * @maxItems 2
   */
  patch: [string, string];
  trace_sha256: string;
  fps: 60;
  frames: 840;
  /**
   * @minItems 5
   * @maxItems 5
   */
  cues: [
    {
      start: number;
      end: number;
      caption: string;
    },
    {
      start: number;
      end: number;
      caption: string;
    },
    {
      start: number;
      end: number;
      caption: string;
    },
    {
      start: number;
      end: number;
      caption: string;
    },
    {
      start: number;
      end: number;
      caption: string;
    }
  ];
}
