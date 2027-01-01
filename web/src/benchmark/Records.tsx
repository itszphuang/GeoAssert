import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowDownToLine, ChevronRight, X, Check, Minus } from 'lucide-react'
import type { Benchmark, ModelRow, Task } from '../types/benchmark'
import type { BenchmarkRecords, Delivery, Round } from '../types/benchmark-records'
import { arms, groups, letters, type Arm, type Group, type Money } from './validation'
import { native, money, convert, labels, State, useDetails } from './shared'
import { asset } from '../data'

export type Route = {
  model: ModelRow['id']
  group: Group
  arm: Arm
  currency: Money
  task: string
  run: number
  filter: string
}
export type Go = (update: Partial<Route>, anchor?: string, replace?: boolean) => void
export const filters: Record<string, string> = {
  all: 'All outcomes',
  failed: 'Failures',
  changed: 'Rewritten',
  regressed: 'Regressions',
  open: 'Unresolved or missing',
  lostB: 'C lost to B',
  lostA: 'C lost to A',
  lostD: 'C lost to D',
  lostE: 'C lost to E',
}
export const seconds = (x: number | null) => (x === null ? 'N/A' : (x / 1000).toFixed(2) + ' s')
export function Badge({ value }: { value: Delivery['outcome'] }) {
  return <span className={'batchBadge ' + value}>{value[0].toUpperCase() + value.slice(1)}</span>
}
function status(row: Round) {
  if (row.verdict === 'INITIAL') return 'As constructed'
  if (row.verdict === 'EXECUTED') return 'Executed'
  if (row.verdict === 'EXEC_ERROR') return 'Execution error'
  if (row.infrastructure) return 'Verifier unavailable'
  return row.verdict
}
function decision(row: Round) {
  const why = {
    accepted: 'Accepted',
    rejected_rollback: 'Rolled back',
    initial: 'Initial',
    ineligible: 'Ineligible',
  }
  return why[row.decision] + ' · R' + row.retained + ' retained'
}
const clean = (s: string) => s.replaceAll('_', ' ').replaceAll(',', ', ')
const sum = (r: Delivery) =>
  r.outcome === 'missing' || r.calls.some((c) => c.estimate === null)
    ? null
    : r.calls.reduce((total, c) => total + c.estimate!, 0)
function isMatch(row: Delivery, filter: string) {
  if (filter === 'failed') return row.outcome === 'incorrect' || !!row.failure
  if (filter === 'changed') return row.rewritten
  if (filter === 'regressed') return row.initial === 'correct' && row.outcome === 'incorrect'
  if (filter === 'open') return ['missing', 'unresolved'].includes(row.outcome)
  return true
}
type Props = { batch: Benchmark; model: ModelRow; route: Route; go: Go }
function Inspection({
  batch,
  model,
  route,
  go,
  row,
  task,
  listing,
}: { row: Delivery; task: Task; listing: BenchmarkRecords } & Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const close = () => go({ task: '', run: 0 }, undefined, true)
  useLayoutEffect(() => {
    const dialog = ref.current!
    const opener = document.activeElement
    dialog.showModal()
    return () => {
      dialog.close()
      if (opener instanceof HTMLElement && opener.isConnected && opener !== document.body) {
        opener.focus({ preventScroll: true })
        // Fragment history restoration may clear native dialog focus after popstate.
        requestAnimationFrame(() => {
          if (opener.isConnected && document.activeElement === document.body)
            opener.focus({ preventScroll: true })
        })
      }
    }
  }, [])
  const fee = sum(row)
  const cost = convert(fee, 1, model.currency, route.currency, batch.fx.usd_cny)
  return (
    <dialog
      className="benchDialog"
      ref={ref}
      aria-labelledby="taskTitle"
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <article>
        <header>
          <div>
            <span className="benchMeta">
              {row.task} · {row.arm} · {labels[model.id]}
            </span>
            <h2 id="taskTitle">{task.title}</h2>
          </div>
          <button autoFocus aria-label="Close task record" onClick={close}>
            <X />
          </button>
        </header>
        <p>{task.brief}</p>
        <div className="compareArms" role="group" aria-label="Compare first runs on this task">
          {arms.map((k) => {
            const paired = listing.rows.find((r) => r.task === row.task && r.arm === k && !r.repeat)!
            const text = k + ' · ' + batch.arms[k] + ' · ' + paired.outcome
            return (
              <button
                key={k}
                aria-label={text}
                title={text}
                aria-pressed={row.arm === k && !row.repeat}
                className={paired.outcome}
                onClick={() => go({ arm: k, run: 0 }, undefined, true)}
              >
                {k}{' '}
                {paired.outcome === 'correct' ? (
                  <Check />
                ) : paired.outcome === 'incorrect' ? (
                  <X />
                ) : (
                  <Minus />
                )}
              </button>
            )
          })}
        </div>
        <p className="compareCaption">First runs · {batch.arms[row.arm]}</p>
        {row.arm === 'C' && batch.repeat_tasks.includes(row.task) && (
          <div className="trialSwitch" role="group" aria-label="Run number">
            {[0, 1, 2].map((n) => (
              <button key={n} aria-pressed={n === row.repeat} onClick={() => go({ run: n }, undefined, true)}>
                {n ? 'Repeat ' + n : 'First run'}
              </button>
            ))}
          </div>
        )}
        <div className="rowOutcome">
          <Badge value={row.initial} />
          <span>→</span>
          <Badge value={row.outcome} />
          <strong>{row.selected === null ? 'No delivery' : 'R' + row.selected + ' selected'}</strong>
        </div>
        <p className="recordReason">
          Independent test · {row.reason_scored ? clean(row.reason_scored) : 'No score'}
          <br />
          Stop · {clean(row.reason)}
        </p>
        <ol className="stepLedger">
          {row.rounds.map((r) => (
            <li key={r.index}>
              <b>{r.parent === null ? 'R0' : 'R' + r.parent + ' → R' + r.index}</b>
              <div>
                <strong>{status(r)}</strong>
                {r.active
                  ? ' · ' +
                    r.active.passed +
                    '/' +
                    r.active.required +
                    ' checks · ' +
                    r.active.skipped +
                    ' skipped'
                  : ''}
                {r.postseal && (
                  <span>
                    {' '}
                    · {r.postseal.passed}/{r.postseal.required} checks after sealing · {r.postseal.skipped}{' '}
                    skipped
                  </span>
                )}
                {r.volume_mm3 !== null && (
                  <p>Volume · {r.volume_mm3.toLocaleString('en-US', { maximumFractionDigits: 3 })} mm³</p>
                )}
                <p>{decision(r)}</p>
                {r.index > 0 && row.arm !== 'B' && <p>{r.why}</p>}
                {r.changes.length > 0 && (
                  <p>
                    Contract · {r.changes.map(clean).join(', ')}. Original checks passed ·{' '}
                    {r.baseline?.passed}/{r.baseline?.required}
                  </p>
                )}
                {r.invalid_revision && <p>Invalid contract revision</p>}
              </div>
            </li>
          ))}
        </ol>
        <div className="chargeLine">
          <strong>
            {row.calls.length} {row.calls.length === 1 ? 'request' : 'requests'}
          </strong>
          <span>{money(cost, route.currency)}</span>
          <span>Native · {native(fee, model.currency)}</span>
        </div>
        {row.calls.map((c, i) => (
          <p className="callLine" key={i}>
            R{i + 1} · {c.outcome} · {c.actual || 'Version unconfirmed'} · {seconds(c.latency)} ·{' '}
            {native(c.estimate, model.currency)}
          </p>
        ))}
        <details className="rawRecord">
          <summary>Sanitized record</summary>
          <pre tabIndex={0}>
            {JSON.stringify({ batch: listing.batch, model: listing.model, ...row }, null, 2)}
          </pre>
        </details>
      </article>
    </dialog>
  )
}

export default function Records({ batch, model, route, go }: Props) {
  const { value: listing, ...state } = useDetails(batch, model)
  const [limit, more] = useState(12)
  useEffect(() => more(12), [route.model, route.group, route.arm, route.filter])
  const list =
    listing?.rows.filter(
      (r) =>
        r.arm === route.arm &&
        r.repeat === 0 &&
        letters[route.group].includes(r.task[0]) &&
        (route.filter.startsWith('lost')
          ? r.outcome === 'incorrect' &&
            listing.rows.some(
              (other) =>
                other.task === r.task &&
                other.arm === route.filter.slice(-1) &&
                other.repeat === 0 &&
                other.outcome === 'correct',
            )
          : isMatch(r, route.filter)),
    ) || []
  const selected = listing?.rows.find(
    (r) => r.task === route.task && r.arm === route.arm && r.repeat === route.run,
  )
  return (
    <section className="benchPanel" id="records">
      <div className="benchHead">
        <h2>Task records</h2>
        <a className="downloadRecords" href={asset('benchmark/' + model.file)} download>
          <ArrowDownToLine /> Model JSON
        </a>
      </div>
      <div className="benchTools">
        <p>
          {labels[model.id]} · {route.arm} · {groups[route.group]}
          {listing ? ' · ' + list.length + (list.length === 1 ? ' task' : ' tasks') : ''}
        </p>
        <label className="filterInput">
          <span className="benchSr">Outcome filter</span>
          <select value={route.filter} onChange={(e) => go({ filter: e.currentTarget.value })}>
            {Object.entries(filters)
              .filter(([v]) => route.arm === 'C' || !v.startsWith('lost'))
              .map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
          </select>
        </label>
      </div>
      {!listing ? (
        <State {...state} detail />
      ) : (
        <>
          {list.length === 0 ? (
            <p className="benchWaiting">No matching records.</p>
          ) : (
            <div className="taskRows">
              {list.slice(0, limit).map((row) => {
                const t = batch.tasks.find((d) => d.id === row.task)!
                return (
                  <button
                    key={row.task}
                    onClick={() => go({ task: row.task, run: 0 })}
                    aria-haspopup="dialog"
                  >
                    <span className="taskNum">{row.task}</span>
                    <span className="taskName">
                      {t.title}
                      <small>
                        {row.reason_scored && row.outcome !== 'correct'
                          ? clean(row.reason_scored)
                          : row.failure
                            ? clean(row.failure)
                            : t.family}
                      </small>
                    </span>
                    <span className="callCount">
                      {row.calls.length} {row.calls.length === 1 ? 'call' : 'calls'}
                    </span>
                    <span className="selectedRound">{row.selected === null ? '—' : 'R' + row.selected}</span>
                    <Badge value={row.outcome} />
                    <ChevronRight />
                  </button>
                )
              })}
              {limit < list.length && (
                <button className="showNext" onClick={() => more((n) => n + 12)}>
                  Show {Math.min(12, list.length - limit)} more records
                </button>
              )}
            </div>
          )}
          {selected && (
            <Inspection
              {...{ batch, route, go, model, listing }}
              row={selected}
              task={batch.tasks.find((t) => t.id === selected.task)!}
            />
          )}
        </>
      )}
    </section>
  )
}
