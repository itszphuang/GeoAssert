import type { Benchmark, Metric, ModelRow } from '../types/benchmark'
import { ArrowUpRight, Check, Minus, X } from 'lucide-react'
import { arms, groups, known, type Arm, type Money } from './validation'
import { average, convert, labels, money, native, ratio, sign } from './shared'
import { seconds, type Route, type Go } from './Records'
import { asset } from '../data'

type Props = { batch: Benchmark; model: ModelRow; route: Route; go: Go }
const report = (m: Metric) => (m.missing === m.planned ? 'N/A' : ratio(m.correct, m.planned))
const count = (m: Metric, n: number, d: number) => (m.missing === m.planned ? 'N/A' : ratio(n, d))
export function StrategyPanel({ batch: b, model: m, route, go }: Props) {
  const group = m.groups[route.group],
    target = group.arms[route.arm]
  return (
    <section id="strategies" className="benchPanel">
      <div className="benchHead">
        <h2>{labels[m.id]}</h2>
        <span className="benchMeta">{m.id}</span>
      </div>
      <p className="panelIntro">
        {groups[route.group]} · {target.planned} planned tasks per strategy · first runs
      </p>
      <div className="strategyTable tableScroll" tabIndex={0} role="region" aria-label="Strategies and costs">
        <table>
          <caption className="benchSr">Independent first-run outcomes by strategy</caption>
          <thead>
            <tr>
              {[
                'Strategy',
                'Correct',
                'Repaired',
                'Regressed',
                'Called',
                'Rewritten',
                route.currency + ' / task',
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {arms.map((k) => {
              const v = group.arms[k],
                fee = average(v, m, route.currency, b)
              return (
                <tr key={k} className={route.arm === k ? 'marked' : ''}>
                  <th scope="row">
                    <button onClick={() => go({ arm: k })} aria-pressed={route.arm === k}>
                      <b>{k}</b> {b.arms[k]}
                    </button>
                  </th>
                  <td>{report(v)}</td>
                  <td>{count(v, v.repaired, v.initial_bad)}</td>
                  <td>{count(v, v.regressed, v.initial_good)}</td>
                  <td>{count(v, v.triggered, v.planned)}</td>
                  <td>{count(v, v.rewritten, v.planned)}</td>
                  <td>{money(fee, route.currency)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="metricNotes" aria-live="polite">
        <span>
          {route.arm} · Native total {native(target.cost_nano, m.currency)}
        </span>
        {target.unresolved > 0 && <span>{target.unresolved} unresolved</span>}
        {target.missing > 0 && <span>{target.missing} missing</span>}
        {target.bill.unknown > 0 && (
          <span>
            {native(target.bill.held_nano, m.currency)} held · {target.bill.unknown} unconfirmed
          </span>
        )}
      </div>
      <h3>Paired outcomes</h3>
      <div className="pairedBlocks">
        <div className="pairLine pairHeader" aria-hidden="true">
          <span>Comparison</span>
          <div className="pairLabels">
            <span>← C losses</span>
            <span>C wins →</span>
          </div>
          <span>Ties</span>
          <span>Unresolved</span>
          <span>Net</span>
        </div>
        {(['B', 'A', 'D', 'E'] as const).map((k) => {
          const p = group.pairs[k],
            total = target.planned
          const net = known(group.arms.C) && known(group.arms[k]) ? sign(p.wins - p.losses) : 'N/A'
          return (
            <article key={k} className="pairLine" data-against={k}>
              <b title={b.arms[k]}>C vs {k}</b>
              <div className="pairAxis">
                <span className="negative">
                  {p.losses}
                  <span className="benchSr"> losses</span>
                </span>
                <div className="pairTrack" aria-hidden="true">
                  <i className="losses" style={{ width: (50 * p.losses) / total + '%' }} />
                  <i className="wins" style={{ width: (50 * p.wins) / total + '%' }} />
                </div>
                <span className="positive">
                  {p.wins}
                  <span className="benchSr"> wins</span>
                </span>
              </div>
              <span className="pairTies">
                {p.ties}
                <span className="benchSr"> ties</span>
              </span>
              <span className="pairUnresolved">
                {p.unresolved}
                <span className="benchSr"> unresolved</span>
              </span>
              <strong>
                <span className="benchSr">Net </span>
                {net}
              </strong>
              {p.losses > 0 && (
                <button
                  className="inspectLoss"
                  aria-label={'Inspect losses to ' + k}
                  onClick={() => go({ arm: 'C', filter: 'lost' + k }, 'records')}
                >
                  Inspect {p.losses === 1 ? 'loss' : 'losses'} ↓
                </button>
              )}
            </article>
          )
        })}
      </div>
      <details className="extraAudit">
        <summary>Coverage, edits and unresolved outcomes</summary>
        <div className="tableScroll" role="region" tabIndex={0} aria-label="Detailed signals and revisions">
          <table>
            <thead>
              <tr>
                {[
                  'Arm',
                  'Detected',
                  'False alarm',
                  'Edited checks',
                  'Retargeted',
                  'Weakened',
                  'Skipped',
                  'Zero-call tasks',
                  'Run failures',
                  'Missing',
                  'Unresolved',
                  'Call failures',
                ].map((n) => (
                  <th key={n}>{n}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {arms.map((k) => {
                const v = group.arms[k],
                  geo = k !== 'A' && k !== 'B'
                return (
                  <tr key={k}>
                    <th scope="row">{k}</th>
                    <td>{geo ? count(v, v.detected, v.initial_bad) : 'N/A'}</td>
                    <td>{geo ? count(v, v.false_alarms, v.initial_good) : 'N/A'}</td>
                    <td>{v.revised}</td>
                    <td>{v.retargeted}</td>
                    <td>{v.weakened}</td>
                    <td>{v.skipped}</td>
                    <td>{v.no_call}</td>
                    <td>{v.failed}</td>
                    <td>{v.missing}</td>
                    <td>{v.unresolved}</td>
                    <td>{v.bill.failures}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}

export function StabilityPanel({ batch: b, model: m, route, go }: Props) {
  const s = m.stability
  const timeMax = Math.max(...s.details.flatMap((d) => d.elapsed_ms).map((x) => x ?? 0))
  const incomplete = s.details.length - s.complete
  function latency(values: (number | null)[]) {
    if (values.some((x) => x === null)) return 'N/A'
    const times = (values as number[]).map((x) => x / 1000)
    const low = Math.min(...times).toFixed(2),
      high = Math.max(...times).toFixed(2)
    return (low === high ? low : low + ' – ' + high) + ' s'
  }
  const costMax = Math.max(...s.details.flatMap((d) => d.cost_nano).map((x) => x ?? 0))
  function range(values: (number | null)[], format: (n: number) => string, maximum = timeMax) {
    if (values.some((x) => x === null)) return 'N/A'
    const low = Math.min(...(values as number[])),
      high = Math.max(...(values as number[]))
    const x = (v: number) => (maximum ? (100 * v) / maximum : 0) + '%'
    return (
      <div className="rangeValue">
        <span>{low === high ? format(low) : format(low) + ' – ' + format(high)}</span>
        <span className="rangeAxis" aria-hidden="true">
          <i style={{ left: x(low), width: x(high - low) }} />
          {values.map((v, i) => (
            <b key={i} style={{ left: x(v!) }} />
          ))}
        </span>
      </div>
    )
  }
  return (
    <section className="benchPanel" id="stability">
      <div className="benchHead">
        <h2>Repeat stability</h2>
        <span className="benchMeta">{labels[m.id]} · C only</span>
      </div>
      <p className="panelIntro">Three runs per task from the same starting program.</p>
      <div className="trialSummary">
        <strong>{ratio(s.consistent, s.complete)} consistent</strong>
        <span>{s.always_correct} always correct</span>
        <span>{s.always_wrong} always wrong</span>
        <span>{s.complete - s.consistent} mixed</span>
        {incomplete > 0 && <span>{incomplete} incomplete</span>}
      </div>
      <div className="tableScroll trialTable" role="region" aria-label="Three run comparison" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Task</th>
              <th>First</th>
              <th>+1</th>
              <th>+2</th>
              <th>Elapsed range</th>
              <th>API latency</th>
              <th>Cost range · {route.currency}</th>
            </tr>
          </thead>
          <tbody>
            {s.details.map((d) => (
              <tr key={d.task}>
                <th scope="row">{d.task}</th>
                {d.outcomes.map((o, i) => (
                  <td key={i}>
                    <button
                      className={'trialPoint ' + o}
                      aria-label={d.task + ' run ' + (i + 1) + ' · ' + o}
                      title={'Open ' + o + ' run'}
                      onClick={() =>
                        go({
                          arm: 'C',
                          task: d.task,
                          run: i,
                          filter: 'all',
                          group: d.task[0] === 'P' ? 'pressure' : 'complex',
                        })
                      }
                    >
                      {o === 'correct' ? <Check /> : o === 'incorrect' ? <X /> : <Minus />}
                    </button>
                  </td>
                ))}
                <td>{range(d.elapsed_ms, seconds)}</td>
                <td>{latency(d.latency_ms)}</td>
                <td>
                  {range(
                    d.cost_nano,
                    (n) => money(convert(n, 1, m.currency, route.currency, b.fx.usd_cny), route.currency),
                    costMax,
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export function Protocol({ data: b }: { data: Benchmark }) {
  return (
    <section className="benchPanel" id="protocol">
      <div className="benchHead">
        <h2>Protocol &amp; costs</h2>
        <span className="benchMeta">
          {b.batch} · {b.frozen.slice(0, 10)}
        </span>
      </div>
      <p className="panelIntro">
        Four E attempts ended without a final program. Five API requests lack confirmed costs, including one
        R08-C request each for Sol and Astra. Their complex-group means are N/A. The two counts overlap.
      </p>
      <div className="protocolCopy">
        <div>
          <h3>What was tested</h3>
          <p>
            Each model starts with the same 24 standard programs, 36 complex faults and 12 correct programs
            with conflicting visible checks. The stress set does not estimate a natural false-alarm rate.
          </p>
          <p>
            A delivers R0 without a model call. B reacts only to execution errors. C locks checks and retains
            improvements. D allows check edits. E keeps the last attempt. B through E allow up to three repair
            calls.
          </p>
        </div>
        <div>
          <h3>How to read the scores</h3>
          <p>
            Deliveries are sealed before scoring. Independent tests inspect the complete terminal solid, its
            bounds, volume and material at selected points. The visible and independent checks both use OCCT.
          </p>
          <p>
            Finite tests can miss defects. Task families repeat. Model IDs identify the versions returned by
            providers when available. A returned alias does not establish an immutable snapshot.
          </p>
        </div>
      </div>
      <div className="protocolLinks">
        <a href={asset('benchmark/v2/protocol.json')}>
          Public protocol <ArrowUpRight />
        </a>
        <a href={asset('benchmark/v2/index.json')}>
          Summary JSON <ArrowUpRight />
        </a>
        <a href={asset('protocol.html')}>
          Measurement guide <ArrowUpRight />
        </a>
      </div>
      <details className="extraAudit definitions">
        <summary>Scoring and chart definitions</summary>
        <div className="protocolCopy">
          <div>
            <h3>First runs</h3>
            <p>
              Correct counts use all planned tasks. Repairs count initially incorrect programs, and
              regressions count initially correct programs. Rewritten counts any code change. Empty
              denominators are N/A. Programs with unresolved outcomes stay separate.
            </p>
            <p>
              For the same task, C wins when only C is correct and loses when only the other strategy is
              correct. Ties include both correct and both incorrect. Missing or unresolved scores leave the
              pair unresolved. Independent samples cannot isolate the effects of contract locking or rollback.
            </p>
            <p>
              Signals are failed R0 checks. A and B receive no geometry feedback. Their coverage is audited
              after selection. Skips count required checks across rounds. Edits include rejected attempts. A
              changed target differs from a deletion, optional check or relaxed tolerance.
            </p>
          </div>
          <div>
            <h3>Cost and correctness</h3>
            <p>
              The scatter plot compares independent correctness and mean task cost on first runs. Its axes
              show the displayed range. A shared point counts coincident models. Missing scores or costs
              appear off chart. Zero-cost tasks remain in the denominator.
            </p>
            <h3>Repeat stability</h3>
            <p>
              The 12 fixed tasks each include the first run and two new runs. Consistency includes three
              incorrect outcomes. A check indicates correct, a cross incorrect, and a dash missing or
              unresolved. Select a run for its record.
            </p>
            <p>
              Each dot marks one run. Elapsed time includes local verification and queueing. Elapsed time and
              cost each use a separate zero-based scale within the selected model. API latency shows the
              minimum and maximum in seconds.
            </p>
          </div>
        </div>
      </details>
      <details className="extraAudit billingLedger">
        <summary>Native-currency billing ledger</summary>
        <p className="panelIntro">
          Usage estimates include failed requests with reported usage. Conservative charges use peak rates and
          exclude cache-read discounts.
        </p>
        <div className="tableScroll" tabIndex={0} role="region" aria-label="Native currency costs">
          <table>
            <thead>
              <tr>
                {['Channel', 'Phase', 'Requests', 'Usage estimate', 'Budget charge', 'Unconfirmed hold'].map(
                  (h) => (
                    <th key={h}>{h}</th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {(['USD', 'CNY'] as const).map((cur) => {
                const v = b.usage[cur],
                  channel = cur === 'USD' ? 'OpenAI' : 'Bailian · Beijing'
                return [
                  ...(['pilot', 'main', 'repeat'] as const).map((k) => (
                    <tr key={cur + k}>
                      <th scope="row">{channel}</th>
                      <td>{{ pilot: 'Development', main: 'First runs', repeat: 'Repeats' }[k]}</td>
                      <td>{v[k].calls}</td>
                      <td>
                        {native(v[k].known_nano, cur)}
                        {v[k].unknown ? ' + unknown' : ''}
                      </td>
                      <td>{native(v[k].charge_nano, cur)}</td>
                      <td>{native(v[k].held_nano, cur)}</td>
                    </tr>
                  )),
                ]
              })}
            </tbody>
          </table>
        </div>
      </details>
      <p className="benchNote">
        Mean cost sums known first-run charges in the original currency, divides by all planned tasks in that
        group, then converts. An unknown charge makes the mean unavailable. Development and repeat costs stay
        separate.
      </p>
      <p className="benchNote">
        1 USD = {b.fx.usd_cny} CNY · <a href={b.fx.source}>CFETS midpoint, {b.fx.date}</a>. Conversion affects
        display only. No exchange-rate requests are made.
      </p>
      <p className="benchMeta sealLine">Selection seal · {b.seal}</p>
    </section>
  )
}
