import type { TraceCase, RoundTrace, StepTrace, Terminal, GeometryProps } from './types/trace'
import type { PresentationIndex, ReplayCollection, StationCase } from './types/presentation'
import { inspectTrace, inspectIndex, inspectManifest, bindTrace, type Card } from './presentation'
import { registryDigest } from './types/release'

export { results, selected } from './presentation'
export type { Card } from './presentation'
export const base = import.meta.env.BASE_URL
export const repo = 'https://github.com/itszphuang/GeoAssert'
export type Body = StepTrace | Terminal
export type Props = GeometryProps
export const asset = (s: string) => base + s
export const categories: Record<string, string> = {
  compound_multi_round: 'Multi-round',
  direction_error: 'Cut direction',
  topology_hole: 'Through bore',
  dimension_drift: 'Dimensions',
  fillet_crash: 'Execution error',
  symmetry_violation: 'Symmetry',
}
export const fmt = (v: number | null | undefined, digits = 2, useGrouping = true) => {
  if (v == null || !Number.isFinite(v)) return 'Unavailable'
  // Keep a tiny nonzero residual distinct from a measured zero.
  if (v !== 0 && Math.abs(v) < 0.0001) return Number(v.toPrecision(4)).toExponential()
  const precision = Math.abs(v) < 0.01 ? 4 : Math.min(digits, 4)
  return v.toLocaleString('en-US', { maximumFractionDigits: precision, useGrouping })
}

// Raw measurement messages and nested audit records can contain decimal literals.
// Omit thousands separators inside expressions so vector commas stay unambiguous.
export const measurementText = (text: string, digits = 4) =>
  text.replace(/\b\d+\.\d{5,}(?:[eE][+-]?\d+)?\b/g, (n) => fmt(Number(n), digits, false))

export async function read(path: string, signal?: AbortSignal, hash?: string): Promise<unknown> {
  const response = await fetch(asset(path), { signal, redirect: 'error' })
  if (!response.ok) throw Error('Could not load ' + path)
  const bytes = await response.arrayBuffer()
  if (hash) {
    const result = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    if ([...result].map((n) => n.toString(16).padStart(2, '0')).join('') !== hash)
      throw Error('File does not match this release · ' + path)
  }
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
}

export async function getIndex(signal: AbortSignal) {
  const [data, { default: valid }] = await Promise.all([
    read('presentation.json', signal, registryDigest),
    import('./types/presentation.validator'),
  ])
  if (!valid(data)) throw Error('Invalid presentation index')
  return inspectIndex(data)
}

// Immutable, digest-bound resources are reusable across app sections.
const manifests = new WeakMap<ReplayCollection, Promise<import('./types/manifest').Manifest>>()
export async function getManifest(group: ReplayCollection, signal: AbortSignal) {
  if (!manifests.has(group)) {
    const pending = Promise.all([
      read(group.manifest_url, undefined, group.manifest_sha256),
      import('./types/manifest.validator'),
    ])
      .then(([data, { default: valid }]) => {
        if (!valid(data)) throw Error('Invalid replay manifest')
        return inspectManifest(group, data)
      })
      .catch((err) => {
        manifests.delete(group)
        throw err
      })
    manifests.set(group, pending)
  }
  const value = await manifests.get(group)!
  signal.throwIfAborted()
  return value
}
const traces = new WeakMap<StationCase, TraceCase>()

export async function getTrace(
  index: PresentationIndex,
  group: ReplayCollection,
  entry: StationCase,
  card: Card,
  signal: AbortSignal,
) {
  const cached = traces.get(entry)
  if (cached) return cached
  const [data, { default: valid }] = await Promise.all([
    read(card.trace_url, signal, entry.trace_sha256),
    import('./types/trace.validator'),
  ])
  if (!valid(data)) throw Error('Invalid replay trace')
  const value = bindTrace(group, entry, card, inspectTrace(data), index.film)
  if (!signal.aborted) traces.set(entry, value)
  return value
}

export function verify(t: TraceCase) {
  return inspectTrace(t)
}

export function currentBody(r: RoundTrace, step: number) {
  const shown = step === r.steps.length ? r.terminal : r.steps[step]
  const diagnostic = !shown.mesh_url && r.verdict === 'EXEC_ERROR'
  const body: Body | undefined = shown.mesh_url
    ? shown
    : diagnostic
      ? r.steps.slice(0, step).findLast((s) => !!s.mesh_url)
      : undefined
  return { body, shown, diagnostic: diagnostic && !!body }
}
