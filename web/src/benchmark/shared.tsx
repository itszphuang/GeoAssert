import { useEffect, useState } from 'react'
import { AlertCircle, RefreshCw } from 'lucide-react'
import type { Benchmark, Metric, ModelRow } from '../types/benchmark'
import type { BenchmarkRecords } from '../types/benchmark-records'
import { benchmarkDigest } from '../types/release'
import { read } from '../data'
import { inspectBenchmark, inspectRecords, type Money } from './validation'
import './benchmark.css'

export const labels: Record<ModelRow['id'], string> = {
  'gpt-6-luna': 'GPT-6 Luna',
  'gpt-6.2-sol': 'GPT-6.2 Sol',
  'gpt-6.3-astra': 'GPT-6.3 Astra',
  'deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash',
  'deepseek-v4-pro-0813': 'DeepSeek V4 Pro',
  'qwen3.8-flash': 'Qwen3.8 Flash',
  'qwen4-max': 'Qwen4 Max',
  'glm-5.4': 'GLM-5.4',
  'kimi-k3.1-pro': 'Kimi K3.1 Pro',
}
export const thousands = (x: number) => x.toLocaleString('en-US')
export const ratio = (x: number, y: number) => (y ? x + ' / ' + y : 'N/A')
export const pct = (x: number, y: number) =>
  y ? ((100 * x) / y).toFixed(1).replace(/\.0$/, '') + '%' : 'N/A'
export const sign = (x: number) => (x > 0 ? '+' : '') + x
export const native = (n: number | null, cur: Money) =>
  n === null ? 'Unknown' : cur + ' ' + (n / 1e9).toFixed(9).replace(/0{1,6}$/, '')
export const convert = (sum: number | null, count: number, source: Money, target: Money, rate: string) => {
  if (sum === null || !count) return null
  // Carry the native sum, group denominator and frozen decimal FX exactly.
  // Only the scatter coordinates need a floating-point approximation.
  const [whole, decimal] = rate.split('.')
  const fx = BigInt(whole + decimal)
  const scale = 10n ** BigInt(decimal.length)
  const n = BigInt(sum) * (source === target ? 1n : source === 'USD' ? fx : scale)
  const d = BigInt(count) * 1000000000n * (source === target ? 1n : source === 'USD' ? scale : fx)
  return { n, d, coordinate: Number(n) / Number(d) }
}
export const average = (v: Metric, m: ModelRow, target: Money, b: Benchmark) =>
  convert(v.cost_nano, v.planned, m.currency, target, b.fx.usd_cny)
export function money(value: ReturnType<typeof convert>, currency: Money) {
  if (value === null) return 'N/A'
  const symbol = currency === 'USD' ? '$' : '¥'
  const { n, d } = value
  if (n === 0n) return symbol + '0'
  const digits = n * 10000n < d ? 7 : n * 1000n < d ? 6 : n * 100n < d ? 5 : 4
  const rounded = (2n * n * 10n ** BigInt(digits) + d) / (2n * d)
  if (!rounded) return '<' + symbol + '0.0000001'
  const units = rounded.toString().padStart(digits + 1, '0')
  return symbol + units.slice(0, -digits) + '.' + units.slice(-digits)
}
export function switchLabel(c: Money) {
  return c === 'USD' ? 'US dollars' : 'Chinese yuan'
}
export function Currency({ value, onChange }: { value: Money; onChange: (v: Money) => void }) {
  return (
    <div className="currencyToggle" role="group" aria-label="Display currency">
      {(['USD', 'CNY'] as const).map((c) => (
        <button key={c} title={switchLabel(c)} aria-pressed={value === c} onClick={() => onChange(c)}>
          {c}
        </button>
      ))}
    </div>
  )
}
export function BatchStatus({ batch: b }: { batch: Benchmark }) {
  const held = Object.values(b.usage).reduce(
    (n, ledger) => n + ledger.main.unknown + ledger.repeat.unknown,
    0,
  )
  if (b.status === 'complete' && !held) return null
  return (
    <p className="partialNotice" role="status">
      <AlertCircle />
      <span>
        <strong>
          {thousands(b.planned - b.missing)} / {thousands(b.planned)} evaluation records collected
        </strong>
        {' · '}
        {b.missing > 0 ? thousands(b.missing) + ' missing · ' : ''}
        {thousands(b.unresolved)} unresolved outcomes
        {held > 0 ? ' · ' + held + ' unconfirmed API ' + (held === 1 ? 'charge' : 'charges') : ''}. No
        ranking. <a href="#protocol">View evaluation limitations</a>
      </span>
    </p>
  )
}

type Load<T> = { value?: T; error?: boolean; key?: string }
function useResource<T>(key: string, fetchValue: (signal: AbortSignal) => Promise<T>, enabled = true) {
  const [request, retry] = useState(0)
  const [state, set] = useState<Load<T>>({})
  useEffect(() => {
    if (!enabled) return
    const ctrl = new AbortController()
    set({})
    fetchValue(ctrl.signal)
      .then((value) => {
        if (!ctrl.signal.aborted) set({ value, key })
      })
      .catch(() => {
        if (!ctrl.signal.aborted) set({ error: true, key })
      })
    return () => ctrl.abort()
  }, [key, request, enabled])
  return {
    value: state.key === key ? state.value : undefined,
    error: state.key === key && state.error,
    retry: () => retry((v) => v + 1),
  }
}
export function useBatch(enabled = true) {
  return useResource<Benchmark>(
    benchmarkDigest,
    async (signal) => {
      const [index, { default: valid }] = await Promise.all([
        read('benchmark/v2/index.json', signal, benchmarkDigest),
        import('../types/benchmark.validator'),
      ])
      if (!valid(index)) throw Error('Invalid benchmark')
      return inspectBenchmark(index)
    },
    enabled,
  )
}
// Cache only reconciled rows for the current verified batch. A failed read stays retryable.
const checkedRows = new WeakMap<ModelRow, BenchmarkRecords>()
export function useDetails(index: Benchmark, m: ModelRow) {
  return useResource<BenchmarkRecords>(m.sha256, async (signal) => {
    const cached = checkedRows.get(m)
    if (cached) return cached
    const [rows, { default: valid }] = await Promise.all([
      read('benchmark/v2/' + m.file, signal, m.sha256),
      import('../types/benchmark-records.validator'),
    ])
    if (!valid(rows)) throw Error('Invalid records')
    const checked = inspectRecords(index, m, rows)
    if (!signal.aborted) checkedRows.set(m, checked)
    return checked
  })
}
export function State({
  retry,
  error,
  detail = false,
}: {
  retry: () => void
  error?: boolean
  detail?: boolean
}) {
  const what = detail ? 'task records' : 'benchmark'
  return !error ? (
    <p role="status" className="benchWaiting">
      Loading {what}…
    </p>
  ) : (
    <div className="benchError" role="alert">
      <AlertCircle />
      <span>We couldn’t verify the {what}. Check that all files come from the same release.</span>
      <button className="outline" onClick={retry}>
        <RefreshCw /> Retry {what}
      </button>
    </div>
  )
}
