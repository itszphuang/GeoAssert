import type { Film, PresentationIndex, ReplayCollection, StationCase } from './types/presentation'
import type { Manifest } from './types/manifest'
import type { RoundTrace, TraceCase } from './types/trace'

export type CollectionId = ReplayCollection['collection_id']
export type Card = Manifest['cases'][number]
export const sources = {
  v21: ['traces/v21.json', 'scripted', 'v2.1 · Scripted repairs'],
  recorded: ['traces/recorded.json', 'recorded', 'Original model recordings'],
  scripted: ['traces/manifest.json', 'scripted', 'v2 · Earlier scripted repairs'],
} as const
export const sourceLabel = 'Seeded defect · Scripted repair · OCCT measured'
export const roles: Record<string, StationCase['role']> = {
  compound_multi_round: 'port',
  direction_error: 'cutters',
  topology_hole: 'pin',
  dimension_drift: 'pitch',
  fillet_crash: 'blend',
  symmetry_violation: 'mirror',
}
export function requireData(condition: unknown, message: string): asserts condition {
  if (!condition) throw Error(message)
}
export const results = (r: RoundTrace) => [
  ...r.steps.flatMap((s) => s.assertions),
  ...r.final_assertions,
  ...r.unmapped_assertions,
]
export function selected(t: TraceCase) {
  const id = t.summary.selected_round
  requireData(id !== null && t.rounds[id], 'No selected program')
  return t.rounds[id]
}
export function collection(i: PresentationIndex, id: CollectionId) {
  const c = i.collections.find((c) => c.collection_id === id)
  requireData(c, 'Collection unavailable')
  return c
}
export function byRole(group: ReplayCollection, role: StationCase['role']) {
  const c = group.cases.find((c) => c.role === role)
  requireData(c, 'Missing ' + role + ' presentation')
  return c
}
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
export function inspectIndex(i: PresentationIndex) {
  requireData(new Set(i.collections.map((c) => c.collection_id)).size === 3, 'Duplicate replay collection')
  for (const c of i.collections) {
    requireData(
      same(sources[c.collection_id], [c.manifest_url, c.mode, c.label]),
      'Invalid collection origin',
    )
    requireData(
      new Set(c.cases.map((e) => e.case_id)).size === 6 && new Set(c.cases.map((e) => e.role)).size === 6,
      'Duplicate case or missing presentation role',
    )
    for (const e of c.cases) {
      const prefix = 'inspection/' + c.collection_id + '/' + e.case_id + '_'
      const urls = [...e.stills, ...e.sections].map((s) => s.image_url)
      if (e.gap) urls.push(e.gap.before_url, e.gap.after_url)
      requireData(
        urls.every((p) => p.startsWith(prefix) && p.endsWith('.webp')) && new Set(urls).size === urls.length,
        'Mismatched preview',
      )
      requireData(e.station.round === 0 && Math.hypot(...e.camera) > 0, 'Unknown camera or round')
      if (c.collection_id === 'v21') {
        requireData(Boolean(e.gap) === ['pin', 'cutters'].includes(e.role), 'Missing comparison')
        requireData(
          e.station.layer ===
            (
              {
                port: 'section',
                pin: 'section',
                mirror: 'plane',
                cutters: 'tool',
                pitch: 'solid',
                blend: 'solid',
              } as const
            )[e.role],
          'Wrong inspection mode',
        )
        if (e.gap)
          requireData(
            e.gap.step_index === e.station.step_index && e.gap.round === 0,
            'Comparison scope mismatch',
          )
      }
      for (const s of e.sections) {
        requireData(
          [s.mesh_url, s.edges_url, s.outline_url, s.residual_url, s.visible_url].every(
            (p) => !p || p.startsWith('models/v21/' + e.case_id + '/'),
          ),
          'Unregistered section geometry',
        )
      }
    }
  }
  const port = byRole(collection(i, i.default_collection), 'port'),
    f = i.film
  requireData(
    f.case_id === port.case_id &&
      f.check_id === port.station.check_id &&
      f.trace_sha256 === port.trace_sha256 &&
      f.before > 0 &&
      f.after === 0 &&
      f.passed === f.required &&
      f.required > 0 &&
      f.parent === 0 &&
      f.initial === 0 &&
      f.rejected === 1 &&
      f.selected === 2 &&
      f.cues.every(
        (c, k) =>
          c.start === k * 180 && c.end === Math.min((k + 1) * 180, 840) && c.caption.trim().length > 0,
      ),
    'Invalid film reference',
  )
  return i
}
export function inspectManifest(group: ReplayCollection, m: Manifest) {
  const prefix = { v21: 'v21_', scripted: '', recorded: 'recorded_' }[group.collection_id]
  requireData(new Set(m.cases.map((x) => x.id)).size === 6, 'Duplicate replay ID')
  for (const c of m.cases) {
    const e = group.cases.find((v) => v.case_id === c.id)
    requireData(
      e && e.role === roles[c.category] && c.trace_url === 'traces/' + prefix + c.id + '.json',
      'Unregistered case',
    )
    if (group.collection_id === 'v21')
      requireData(
        c.source === sourceLabel &&
          c.poster_url === e.stills[0]?.image_url &&
          c.after_url === e.stills[c.selected_round]?.image_url,
        'Wrong case poster',
      )
  }
  return m
}
export function validSpan(r: RoundTrace, step: RoundTrace['steps'][number]) {
  const { start_line: a, end_line: b, col_offset: c, end_col_offset: d } = step
  const lines = r.code.split(/(?<=\n)/)
  if (a < 1 || b < a || b > lines.length) return false
  const encoder = new TextEncoder()
  const data = encoder.encode(lines.slice(a - 1, b).join(''))
  const end = data.length - encoder.encode(lines[b - 1]).length + d
  if (c >= encoder.encode(lines[a - 1]).length || end > data.length || end <= c) return false
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(data.subarray(c, end)) === step.step_source
  } catch {
    return false
  }
}

export function inspectTrace(t: TraceCase) {
  let retained: number | null = null
  requireData(
    same(t.geometry.cad_to_viewer, [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]),
    'Unknown coordinate frame',
  )
  t.rounds.forEach((r, i) => {
    const all = results(r),
      contract = r.revised_contract ?? t.contract_assertions
    const required = all.filter((a) => contract.find((c) => c.id === a.check_id)?.required)
    const cov = r.coverage,
      terminal = r.terminal
    const kind = terminal.failure_kind
    const verdict =
      kind && ['exception', 'native_crash', 'cancelled', 'timeout'].includes(kind)
        ? 'EXEC_ERROR'
        : kind === 'invalid_output' || cov.failed
          ? 'FAIL'
          : r.infrastructure_error ||
              !terminal.valid_output ||
              !terminal.completed ||
              cov.skipped ||
              !required.length
            ? 'UNVERIFIED'
            : 'PASS'
    requireData(
      i === r.round_index &&
        r.parent_round === retained &&
        all.length === contract.length &&
        new Set(contract.map((c) => c.id)).size === contract.length &&
        contract.every(
          (c) =>
            all.filter((a) => a.check_id === c.id && c.scope === a.scope && same(c.expected, a.expected))
              .length === 1,
        ) &&
        cov.required === required.length &&
        ['pass', 'fail', 'skip'].every(
          (v, j) =>
            required.filter((a) => a.status === v).length === [cov.passed, cov.failed, cov.skipped][j],
        ) &&
        r.score[0] === +!terminal.completed &&
        r.score[1] === cov.failed &&
        r.score[2] === cov.skipped &&
        r.verdict === verdict &&
        terminal.completed === (!kind || kind === 'invalid_output') &&
        terminal.valid_output === (terminal.completed ? !kind : null) &&
        (terminal.valid_output || !(terminal.mesh_url || terminal.edges_url || terminal.step_url)) &&
        r.final_assertions.every((a) => a.scope === 'final' && a.implicated_step === undefined) &&
        r.unmapped_assertions.every((a) => a.status === 'skip' && a.implicated_step === undefined) &&
        r.steps.every(
          (s, k) =>
            s.index > 0 &&
            (!k || s.index > r.steps[k - 1].index) &&
            s.assertions.every((a) => a.implicated_step === s.index) &&
            validSpan(r, s),
        ),
      'Inconsistent measurement or source span',
    )
    if (r.decision === 'initial' || r.decision === 'accepted') retained = i
    requireData(
      retained === r.retained_round &&
        (!i
          ? r.decision === 'initial'
          : r.unified_diff_from_parent === '' ||
            r.unified_diff_from_parent.startsWith('--- R' + r.parent_round + '.py\n+++ R' + i + '.py\n')),
      'Inconsistent decision or patch ancestry',
    )
  })
  const last = selected(t)
  requireData(
    t.summary.selected_round === retained &&
      t.summary.total_rounds === t.rounds.length &&
      t.summary.verdict === last.verdict &&
      t.summary.converged === (last.verdict === 'PASS') &&
      t.summary.converged === (t.summary.stop_reason === 'verified') &&
      t.summary.final_passed === last.coverage.passed &&
      t.summary.initial_passed === t.rounds[0].coverage.passed,
    'Inconsistent selection',
  )
  return t
}

export function bindTrace(group: ReplayCollection, e: StationCase, c: Card, t: TraceCase, film: Film) {
  const initial = t.rounds[0],
    last = selected(t),
    p = t.provenance
  requireData(
    t.id === e.case_id &&
      c.id === t.id &&
      t.category === c.category &&
      t.title === c.title &&
      last.round_index === c.selected_round &&
      c.verdict === last.verdict &&
      same(c.before, initial.coverage) &&
      same(c.after, last.coverage) &&
      p.mode === group.mode &&
      p.defect_origin === 'seeded' &&
      p.initial_source === 'scripted' &&
      initial.source === 'scripted' &&
      (group.mode === 'scripted'
        ? !p.model_name &&
          !p.model_version &&
          t.rounds.every((r) => r.source === 'scripted' && r.prompt_status === 'not_sent')
        : p.model_version === 'gpt-6.3-astra' &&
          t.rounds
            .slice(1)
            .every(
              (r) =>
                r.source === 'model' && r.prompt_status === 'withheld' && (r.usage.input_tokens ?? 0) > 0,
            )),
    'Mismatched replay or origin',
  )
  const a = e.station,
    hit = results(initial).find((r) => r.check_id === a.check_id)
  requireData(
    hit &&
      hit.status !== 'pass' &&
      a.step_index === (hit.implicated_step ?? null) &&
      a.scope ===
        (initial.unmapped_assertions.includes(hit)
          ? 'unmapped'
          : initial.final_assertions.includes(hit)
            ? 'final'
            : 'step') &&
      (a.layer !== 'tool' || initial.steps.some((s) => s.index === a.step_index && s.tool_url)),
    'Invalid inspection scope',
  )
  requireData(
    e.stills.length === t.rounds.length &&
      e.stills.every((s, i) => {
        const r = t.rounds[i]
        return (
          i === s.round &&
          (r.terminal.mesh_url
            ? s.diagnostic_step === null
            : s.diagnostic_step === r.steps.findLast((step) => !!step.mesh_url)?.index)
        )
      }),
    'Diagnostic still mismatch',
  )
  requireData(e.sections.length === (a.layer === 'section' ? t.rounds.length : 0), 'Missing section')
  for (const [i, s] of e.sections.entries()) {
    const contract = t.contract_assertions.find((c) => c.id === s.check_id)
    const probe = contract?.raw
      .match(/^clear=\(([^)]+)\)/)?.[1]
      .split(',')
      .map(Number)
    const value = t.rounds[i].final_assertions.find((r) => r.check_id === s.check_id)
    requireData(
      s.round === i &&
        s.check_id === a.check_id &&
        contract?.unit === 'mm³' &&
        contract.scope === 'final' &&
        contract.required &&
        !contract.relative &&
        same(s.probe, probe) &&
        same(s.normal, [0, 1, 0]) &&
        same(s.point, [0, s.probe[1], 0]) &&
        s.probe[4] === 0 &&
        s.camera[1] < 0 &&
        typeof value?.measured === 'number' &&
        Math.abs(s.residual_mm3 - value.measured) <= (contract.tolerance ?? 0) &&
        Boolean(s.visible_url) === (value.status === 'fail') &&
        Boolean(s.residual_url) === Boolean(s.visible_url),
      'Section and probe disagree',
    )
  }
  if (group.collection_id === 'v21' && e.role === 'port') {
    const patch = last.unified_diff_from_parent
      .split('\n')
      .filter((l) => /^[+-]/.test(l) && !/^(---|\+\+\+)/.test(l))
    requireData(
      initial.steps.some(
        (s) => s.label === 'cboreHole' && s.assertions.some((c) => c.check_id === a.operation_check),
      ) &&
        last.parent_round === film.parent &&
        t.rounds[film.rejected].decision === 'rejected_rollback' &&
        last.round_index === film.selected &&
        last.verdict === film.verdict &&
        last.coverage.passed === film.passed &&
        last.coverage.required === film.required &&
        film.before === hit.measured &&
        film.after === last.final_assertions.find((r) => r.check_id === a.check_id)?.measured &&
        same(film.probe, e.sections[0].probe) &&
        same(film.patch, patch),
      'Film evidence mismatch',
    )
  }
  return t
}
