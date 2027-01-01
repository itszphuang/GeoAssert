import type { Benchmark, ModelRow, Metric } from '../types/benchmark'
import type { BenchmarkRecords } from '../types/benchmark-records'

export const groups = {
  complex: 'Complex faults',
  standard: 'Standard',
  pressure: 'False-alarm pressure',
  dependencies: 'Multi-step dependencies',
  topology: 'Geometric topology',
  multiple: 'Multiple faults',
  all: 'All tasks',
} as const
export type Group = keyof typeof groups
export const groupIds = Object.keys(groups) as Group[]
export const letters: Record<Group, string> = {
  standard: 'T',
  complex: 'MGR',
  pressure: 'P',
  dependencies: 'M',
  topology: 'G',
  multiple: 'R',
  all: 'TMGRP',
}
export const arms = ['A', 'B', 'C', 'D', 'E'] as const
export type Arm = (typeof arms)[number]
export type Money = 'USD' | 'CNY'
export const numberOf = (value: Metric) => value.correct + value.incorrect + value.missing + value.unresolved
export const known = (v: Metric) => !v.missing && !v.unresolved
export const available = (v: Metric) => !v.missing && v.cost_nano !== null
export function requireBatch(ok: unknown): asserts ok {
  if (!ok) throw new Error('This benchmark does not match the verified release.')
}
export function inspectBenchmark(data: Benchmark) {
  requireBatch(
    new Set(data.models.map((m) => m.id)).size === 9 && new Set(data.models.map((m) => m.file)).size === 9,
  )
  const ids = new Set(data.tasks.map((t) => t.id))
  requireBatch(
    ids.size === 72 && data.repeat_tasks.every((t) => ids.has(t)) && new Set(data.repeat_tasks).size === 12,
  )
  requireBatch(
    data.models.reduce((n, m) => n + m.missing, 0) === data.missing &&
      data.models.reduce((n, m) => n + m.unresolved, 0) === data.unresolved,
  )
  requireBatch((data.status === 'complete') === (data.unresolved + data.missing === 0))
  requireBatch(+data.fx.usd_cny > 0 && data.fx.source.endsWith(data.fx.date))
  for (const m of data.models) {
    requireBatch(m.file.match(/^[a-z-]+\.json$/))
    for (const group of groupIds) {
      const cohort = m.groups[group],
        size = data.tasks.filter((t) => letters[group].includes(t.id[0])).length
      for (const k of arms) {
        const v = cohort.arms[k]
        requireBatch(
          v.planned === size && numberOf(v) === size && v.triggered + v.no_call + v.missing === size,
        )
        requireBatch(v.repaired <= v.initial_bad && v.regressed <= v.initial_good)
        requireBatch(v.cost_nano === (v.bill.unknown || v.missing ? null : v.bill.known_nano))
        requireBatch(k !== 'A' || v.bill.calls === 0)
      }
      for (const p of Object.values(cohort.pairs))
        requireBatch(p.wins + p.losses + p.ties + p.unresolved === size)
    }
    requireBatch(m.stability.details.every((r, i) => r.task === data.repeat_tasks[i]))
  }
  return data
}
export function inspectRecords(data: Benchmark, model: ModelRow, details: BenchmarkRecords) {
  requireBatch(data.batch === details.batch && model.id === details.model && details.seal === data.seal)
  const positions = new Set(data.tasks.flatMap((t) => arms.map((k) => t.id + '-' + k + '-0')))
  for (const t of data.repeat_tasks) for (const r of [1, 2]) positions.add(t + '-C-' + r)
  const seen = new Set<string>()
  for (const row of details.rows) {
    requireBatch(positions.delete(row.task + '-' + row.arm + '-' + row.repeat))
    requireBatch((row.outcome === 'missing') === (row.rounds.length === 0))
    requireBatch(row.arm !== 'A' || row.calls.length === 0)
    for (const [i, c] of row.calls.entries()) {
      requireBatch(
        c.uid === [data.batch, model.id, row.task, row.arm, row.repeat, i + 1].join('/') && !seen.has(c.uid),
      )
      seen.add(c.uid)
      requireBatch(
        c.status === 'settled'
          ? c.estimate !== null && c.charge !== null
          : c.estimate === null && c.charge === null,
      )
    }
    let retained: number | null = null
    for (const [i, r] of row.rounds.entries()) {
      requireBatch(r.index === i && r.parent === retained)
      if (r.decision === 'accepted' || r.decision === 'initial') retained = i
      requireBatch(r.retained === retained)
      if (r.verdict === 'PASS')
        requireBatch(r.active && r.active.passed === r.active.required && r.active.required > 0)
      if (row.arm === 'E') requireBatch(r.retained === i)
    }
    if (row.selected !== null) requireBatch(row.selected === retained)
  }
  requireBatch(!positions.size)
  for (const g of groupIds)
    for (const k of arms) {
      const rows = details.rows.filter((r) => !r.repeat && letters[g].includes(r.task[0]) && r.arm === k)
      const calls = rows.flatMap((r) => r.calls),
        metric = model.groups[g].arms[k]
      for (const o of ['correct', 'incorrect', 'missing', 'unresolved'] as const)
        requireBatch(rows.filter((r) => r.outcome === o).length === metric[o])
      requireBatch(
        calls.length === metric.bill.calls &&
          calls.reduce((n, c) => n + (c.estimate ?? 0), 0) === metric.bill.known_nano,
      )
    }
  return details
}
