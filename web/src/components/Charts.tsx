import { useState } from 'react'
import type { MiniEval } from '../types/evaluation'

const fraction = (n: number, d: number) =>
  n + ' / ' + d + ' · ' + (d ? ((n / d) * 100).toFixed(1) + '%' : 'N/A')

function Amount({ currency, value }: { currency: string; value: number | null }) {
  const [detail, toggle] = useState(false)
  if (value === null) return <>N/A</>
  const display = value === 0 ? '0.00' : value < 0.000001 ? '<0.000001' : value.toFixed(value < 0.01 ? 6 : 4)
  return (
    <button
      className="amount"
      title={currency + ' ' + value.toFixed(8)}
      aria-label={currency + ' ' + value.toFixed(8)}
      onFocus={() => toggle(true)}
      onBlur={() => toggle(false)}
      onClick={() => toggle(true)}
    >
      {currency} {detail ? value.toFixed(8) : display}
    </button>
  )
}

type Props = { data: Extract<MiniEval, { overall: unknown }>; names: string[] }
export default function Charts({ data, names }: Props) {
  const [family, set] = useState('All'),
    [condition, pick] = useState('All')
  const stats = family === 'All' ? data.overall : data.families[family]
  if (
    Object.values(stats.conditions).some(
      (c) => c.planned !== c.attempted + c.missing || c.attempted !== c.correct + c.incorrect + c.unresolved,
    )
  )
    return <p>Inconsistent totals. Results withheld.</p>
  return (
    <div>
      <p>
        {data.model_version} · {data.provenance}
      </p>
      <p className="lede">
        Initial geometric pass rate {fraction(stats.conditions.A.initial.n, stats.conditions.A.initial.total)}
        . The six gallery parts are outside this evaluation.
      </p>
      {data.status === 'EVAL_PARTIAL' && (
        <p>Partial records. No overall ranking. Missing attempts {data.missing.join(', ')}</p>
      )}
      <p>Unresolved scores · {data.unresolved.join(', ') || 'None'}</p>
      <select value={family} aria-label="Engineering family" onChange={(e) => set(e.target.value)}>
        {['All', ...Object.keys(data.families)].map((f) => (
          <option value={f} key={f}>
            {f === 'All' ? 'All families' : f[0].toUpperCase() + f.slice(1)}
          </option>
        ))}
      </select>
      <select value={condition} aria-label="Condition" onChange={(e) => pick(e.target.value)}>
        {['All', ...'ABCDE'].map((k) => (
          <option value={k} key={k}>
            {k === 'All' ? 'All conditions' : 'Condition ' + k}
          </option>
        ))}
      </select>
      <p className="filterCount">
        {family === 'All' ? 'All families' : family} · {stats.conditions.C.planned} programs per policy ·{' '}
        {condition === 'All' ? 5 : 1} {condition === 'All' ? 'policies' : 'policy'} shown
      </p>
      <div className="chartGrid">
        <div className="plot">
          <h3>Independent correctness</h3>
          {Object.entries(stats.conditions)
            .filter(([k]) => condition === 'All' || condition === k)
            .map(([k, c]) => (
              <div key={k}>
                <span>
                  <b>{k}</b> {names[k.charCodeAt(0) - 65]}
                </span>
                <strong>{fraction(c.correct, c.planned)}</strong>
                <svg width="100%" height="9">
                  <rect width="100%" height="9" rx="4" fill="var(--rule)" />
                  <rect
                    width={(100 * c.correct) / c.planned + '%'}
                    height="9"
                    fill={k === 'C' ? 'var(--pass)' : 'var(--muted)'}
                    rx="4"
                  />
                </svg>
              </div>
            ))}
        </div>
        <div className="plot">
          <h3>Repair cost</h3>
          {Object.entries(stats.conditions)
            .filter(([k]) => condition === 'All' || condition === k)
            .map(([k, c]) => (
              <div key={k}>
                <span>
                  <b>{k}</b> {c.cost.calls} calls
                </span>
                <strong>
                  <Amount currency={c.cost.currency} value={c.cost.estimated} />
                </strong>
                <svg width="100%" height="9">
                  <rect width="100%" height="9" rx="4" fill="var(--rule)" />
                  <rect
                    width={
                      (100 * (c.cost.estimated ?? 0)) /
                        Math.max(
                          0.000001,
                          ...Object.values(stats.conditions).map((v) => v.cost.estimated ?? 0),
                        ) +
                      '%'
                    }
                    height="9"
                    fill={k === 'C' ? 'var(--pass)' : 'var(--muted)'}
                    rx="4"
                  />
                </svg>
              </div>
            ))}
        </div>
      </div>
      <h3>Visible convergence and outcomes</h3>
      <div className="tableScroll" tabIndex={0} role="region" aria-label="Aggregate outcomes by policy">
        <table>
          <caption>18 aggregate columns · Independent terminal scores and visible convergence</caption>
          <thead>
            <tr>
              {[
                'Condition',
                'Correct / planned',
                'Incorrect · unresolved · missing',
                'Repair',
                'Regression',
                'Detection',
                'False alarm',
                'Visible PASS by R0 → R3',
                'Attempted by round',
                'Never passed',
                'Unverified · skipped',
                'Calls · repairs',
                'Input · output tokens',
                'Reasoning tokens',
                'Latency (ms)',
                'Contract edited',
                'Weakened',
                'Unknown reservation',
              ].map((c) => (
                <th key={c} scope="col">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(stats.conditions)
              .filter(([k]) => condition === 'All' || condition === k)
              .map(([k, c]) => (
                <tr key={k}>
                  <th scope="row">
                    {k} · {names[k.charCodeAt(0) - 65]}
                  </th>
                  <td>
                    <svg width="120" height="8" aria-hidden="true">
                      <rect width="120" height="8" fill="var(--rule)" />
                      <rect width={(120 * c.correct) / c.planned} height="8" fill="var(--muted)" />
                    </svg>
                    {fraction(c.correct, c.planned)}
                  </td>
                  <td>
                    {c.incorrect} · {c.unresolved} · {c.missing}
                  </td>
                  {[c.repairs, c.regressions, c.detection, c.false_alarm].map((x, j) => (
                    <td key={j}>{x ? fraction(x.n, x.total) : 'Not applicable'}</td>
                  ))}
                  <td>
                    <svg viewBox="0 0 160 30" width="160" aria-hidden="true">
                      <polyline
                        points={c.visible_pass_by
                          .map((n, i) => i * 50 + ',' + (29 - (27 * n) / c.planned))
                          .join(' ')}
                        stroke="var(--pass)"
                        fill="none"
                        strokeWidth="2"
                      />
                    </svg>
                    {c.visible_pass_by.map((n, i) => (c.attempted_by[i] ? n : 'N/A')).join(' · ')} /{' '}
                    {c.planned} {k === 'A' || k === 'B' ? 'offline' : 'agent'}
                  </td>
                  <td>{c.attempted_by.join(' · ')}</td>
                  <td>{c.never_passed}</td>
                  <td>
                    {c.unverified} · {c.skipped}
                  </td>
                  <td>
                    {c.cost.calls} · {c.cost.repairs}
                  </td>
                  <td>
                    {c.cost.input_tokens ?? 'N/A'} · {c.cost.output_tokens ?? 'N/A'}
                  </td>
                  <td>{c.cost.reasoning_tokens ?? 'N/A'}</td>
                  <td>{c.cost.latency_ms ?? 'N/A'}</td>
                  <td>{fraction(c.modified.n, c.modified.total)}</td>
                  <td>{fraction(c.weakened.n, c.weakened.total)}</td>
                  <td>
                    <Amount currency={c.cost.currency} value={c.cost.unknown} />
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <h3>Paired outcomes for the full policy</h3>
      <p>All four comparisons · {stats.conditions.C.planned} paired programs each</p>
      {Object.entries(stats.pairs).map(([key, p]) => (
        <div className="pairRow" key={key}>
          <b>{key.replace('_', ' vs ')}</b> · {p.wins} wins · {p.losses} losses · {p.ties} ties ·{' '}
          {p.unresolved} unresolved
          <svg viewBox="0 0 400 12" width="100%" height="12" aria-hidden="true">
            {[p.wins, p.losses, p.ties, p.unresolved].map((v, i, vals) => (
              <rect
                key={i}
                x={(400 * vals.slice(0, i).reduce((a, b) => a + b, 0)) / stats.conditions.C.planned}
                y="0"
                height="12"
                width={(400 * v) / stats.conditions.C.planned}
                fill={['var(--pass)', 'var(--faultInk)', 'var(--control)', 'var(--caution)'][i]}
              />
            ))}
          </svg>
        </div>
      ))}
      <p className="lede">
        Costs use published token prices before credits. Repair and regression rates use independently
        incorrect and correct initial programs respectively. Recompute offline with{' '}
        <code>python eval/run_mini_eval.py --verify</code>.
      </p>
    </div>
  )
}
