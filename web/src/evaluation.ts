import type { MiniEval, Stats } from './types/evaluation'
import { requireData } from './presentation'

export const models = {
  sol: {
    name: 'GPT-6.2 Sol',
    version: 'gpt-6.2-sol',
    summary: 'traces/mini_eval.json',
    records: 'traces/records_sol.json',
    unit: 'USD',
  },
  flash: {
    name: 'DeepSeek V4.1 Flash',
    version: 'deepseek-v4.1-flash-1214',
    summary: 'traces/mini_eval_flash.json',
    records: 'traces/records_flash.json',
    unit: 'CNY',
  },
}
export type Model = keyof typeof models
export const policies = [
  'Initial program',
  'Execution-only repair',
  'GeoAssert full',
  'Without contract lock',
  'Without rollback',
]
type Row = {
  condition: string
  task_id: string
  model_version: string
  initial: string
  selected: string
  executable: boolean
  signal: boolean
  skipped: number
  selected_round: number
  modified: boolean
  visible: string[]
  cost: { calls: number; currency: string }
}

export function reconcile(data: MiniEval, key: Model, ledger?: unknown) {
  if (data.status === 'EVAL_PENDING') return data
  const target = models[key]
  requireData(data.model_version === target.version, 'The summary uses a different model.')
  requireData(Object.keys(data.families).length > 0, 'Missing family totals.')
  for (const stats of [data.overall, ...Object.values(data.families)]) {
    for (const [code, c] of Object.entries(stats.conditions)) {
      requireData(
        c.attempted + c.missing === c.planned &&
          c.correct + c.incorrect + c.unresolved === c.attempted &&
          c.unresolved_from_correct + c.unresolved_from_incorrect === c.unresolved &&
          c.planned === stats.conditions.A.planned &&
          c.attempted_by[0] === c.attempted &&
          (code === 'A' || code === 'B' ? c.detection === null && c.false_alarm === null : true),
        'Inconsistent evaluation totals.',
      )
      for (const stat of [
        c.initial,
        c.repairs,
        c.regressions,
        c.detection,
        c.false_alarm,
        c.modified,
        c.weakened,
      ])
        if (stat)
          requireData(stat.n <= stat.total && stat.total <= c.planned, 'Invalid evaluation denominator.')
    }
    for (const p of Object.values(stats.pairs))
      requireData(
        p.wins + p.losses + p.ties + p.unresolved === stats.conditions.C.planned,
        'Incomplete pairs.',
      )
  }
  const conditions = data.overall.conditions
  const sum = (k: 'missing' | 'unresolved') => Object.values(conditions).reduce((a, c) => a + c[k], 0)
  requireData(
    sum('missing') === data.missing.length && sum('unresolved') === data.unresolved.length,
    'Missing outcomes disagree.',
  )
  if (data.status === 'EVAL_PARTIAL') return data
  requireData(
    !data.missing.length && !data.unresolved.length && Array.isArray(ledger) && ledger.length === 120,
    'The frozen delivery ledger is incomplete.',
  )
  const rows = ledger as Row[]
  requireData(
    new Set(rows.map((r) => r.task_id + '-' + r.condition)).size === 120 &&
      rows.every(
        (r) =>
          r.model_version === target.version &&
          r.cost.currency === target.unit &&
          r.visible.length > 0 &&
          /^T(0[1-9]|1\d|2[0-4])$/.test(r.task_id),
      ),
    'Wrong ledger or duplicate delivery.',
  )
  const full = rows.filter((r) => r.condition === 'C')
  for (const [key, condition] of Object.entries(conditions)) {
    const selected = rows.filter((r) => r.condition === key)
    const good = selected.filter((r) => r.initial === 'correct')
    const bad = selected.filter((r) => r.initial === 'incorrect')
    const silent = bad.filter((r) => r.executable)
    const successes = (rs: Row[]) => rs.filter((r) => r.selected === 'correct').length
    requireData(
      selected.length === condition.planned &&
        condition.planned === 24 &&
        good.length === 6 &&
        silent.length === 12 &&
        bad.length === 18 &&
        condition.correct === successes(selected) &&
        condition.repairs.n === successes(bad) &&
        condition.repairs.total === bad.length &&
        condition.regressions.n === good.length - successes(good) &&
        condition.regressions.total === good.length &&
        condition.cost.calls === selected.reduce((n, r) => n + r.cost.calls, 0) &&
        condition.cost.currency === target.unit &&
        condition.skipped === selected.filter((r) => r.skipped).length &&
        (!condition.detection ||
          (condition.detection.total === silent.length &&
            condition.detection.n === silent.filter((r) => r.signal).length)),
      'Summary does not match the delivery records.',
    )
    if (key !== 'C') {
      const cmp = data.overall.pairs[('C_' + key) as keyof Stats['pairs']]
      const wins = full.filter(
        (c) =>
          c.selected === 'correct' && selected.find((r) => r.task_id === c.task_id)?.selected === 'incorrect',
      ).length
      const losses = full.filter(
        (c) =>
          c.selected === 'incorrect' && selected.find((r) => r.task_id === c.task_id)?.selected === 'correct',
      ).length
      requireData(
        wins === cmp.wins && losses === cmp.losses && cmp.ties === 24 - wins - losses,
        'Pairwise results disagree.',
      )
    }
  }
  requireData(
    full.every((r) => r.initial !== 'correct' || !r.cost.calls) &&
      rows.reduce((n, r) => n + r.cost.calls, 0) === (key === 'sol' ? 60 : 65),
    'Unexpected request count.',
  )
  if (key === 'flash') {
    const failure = full.find((r) => r.task_id === 'T09')
    requireData(
      failure?.selected === 'incorrect' &&
        failure.selected_round === 0 &&
        rows.filter(
          (r) => r.task_id === 'T09' && ['D', 'E'].includes(r.condition) && r.selected === 'correct',
        ).length === 2 &&
        rows.some((r) => r.task_id === 'T12' && r.condition === 'D' && r.modified && r.selected_round === 2),
      'Case history differs from the frozen batch.',
    )
  }
  return data
}
