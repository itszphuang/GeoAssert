// Generated from the checked presentation index.
import type { Film } from './presentation'
export const registryDigest = "afdeb78ce4ae7bfc43d52814ac4b32edf0eed7a30ac4b634eb6883c9b053878c"
export const benchmarkDigest = "2f038367705dc30d63832bac82300623f5e8eebfd5808a7983e92b471f7b51e7"
export const benchmarkFacts = {"complex":324,"complexCorrect":297,"silent":297,"silentCorrect":271,"baselineSilentCalls":0,"pressure":108,"regressions":31}
export const primaryLink = "#studio?collection=v21&case=hydraulic_manifold&r=0&s=-1&check=C01&tab=Source"
export const film: Film = {
  "collection_id": "v21",
  "case_id": "hydraulic_manifold",
  "check_id": "C01",
  "scope": "final",
  "unit": "mm³",
  "probe": [
    24,
    0,
    0,
    0,
    0,
    40,
    8.95
  ],
  "initial": 0,
  "rejected": 1,
  "parent": 0,
  "selected": 2,
  "before": 5944.555228418814,
  "after": 0,
  "required": 11,
  "passed": 11,
  "verdict": "PASS",
  "patch": [
    "-result = right.cboreHole(18, 26, 4, depth=12)",
    "+result = right.cboreHole(18, 26, 4)"
  ],
  "trace_sha256": "df66ee812f14be84c00ff77b40065287d9b3035e5dfe4b3db50991783430da84",
  "fps": 60,
  "frames": 840,
  "cues": [
    {
      "start": 0,
      "end": 180,
      "caption": "Six precision parts"
    },
    {
      "start": 180,
      "end": 360,
      "caption": "The right port stops inside the block."
    },
    {
      "start": 360,
      "end": 540,
      "caption": "R1 rejected. Retry from R0 without the depth limit."
    },
    {
      "start": 540,
      "end": 720,
      "caption": "The port is clear. Required checks pass."
    },
    {
      "start": 720,
      "end": 840,
      "caption": "Inspect the blocked port"
    }
  ]
}
