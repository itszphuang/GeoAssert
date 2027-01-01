import { useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import { ChevronLeft, ChevronRight, ChevronDown } from 'lucide-react'
import type { Benchmark, ModelRow } from '../types/benchmark'
import type { BenchmarkRecords, Delivery } from '../types/benchmark-records'
import { State, useDetails } from './shared'
import { arms, letters, groups, type Group } from './validation'

type MatrixProps = { batch: Benchmark; model: ModelRow; group: Group }
const short = ['Initial', 'Exec only', 'Full', 'No lock', 'No rollback']
const statusNames = {
  correct: 'Correct',
  incorrect: 'Incorrect',
  unresolved: 'Unresolved',
  missing: 'Missing',
}
const side = 12
function useCapacity() {
  const ref = useRef<HTMLDivElement>(null)
  const [capacity, set] = useState(side)
  useLayoutEffect(() => {
    const element = ref.current!
    function resize() {
      const width = element.clientWidth
      set(width >= 1060 ? 72 : width >= 762 ? 36 : width >= 520 ? 24 : 12)
    }
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return { ref, capacity }
}
function OutcomeGrid({ batch, model, group, records }: MatrixProps & { records: BenchmarkRecords }) {
  const first = records.rows.filter((r) => r.repeat === 0)
  const byKey = new Map(first.map((r) => [r.task + r.arm, r]))
  const tasks = batch.tasks
    .filter((t) => letters[group].includes(t.id[0]))
    .map((t) => ({
      ...t,
      rows: arms.map((arm) => byKey.get(t.id + arm)!),
    }))
  const { ref, capacity } = useCapacity()
  const [index, choose] = useState(() => {
    // Start with a loss or an unresolved case when present, without filtering
    // the matrix, reordering tasks, or changing any reported counts.
    const loss = tasks.findIndex((t) => t.rows[1].outcome === 'correct' && t.rows[2].outcome === 'incorrect')
    if (loss >= 0) return loss
    const pending = tasks.findIndex((t) =>
      t.rows.some((r) => r.outcome === 'unresolved' || r.outcome === 'missing'),
    )
    return pending >= 0
      ? pending
      : Math.max(
          0,
          tasks.findIndex((t) => t.rows[2].outcome === 'incorrect'),
        )
  })
  const offset = Math.floor(index / capacity) * capacity
  const page = tasks.slice(offset, offset + capacity)
  const [hover, preview] = useState<number>()
  const active = hover !== undefined && hover >= offset && hover < offset + page.length ? hover : index
  const current = tasks[active]
  const cohort = model.groups[group]
  const grid = useRef<HTMLDivElement>(null)
  const select = (at: number, moveFocus = false) => {
    preview(undefined)
    choose(at)
    if (moveFocus)
      requestAnimationFrame(() =>
        grid.current?.querySelector<HTMLButtonElement>('[aria-pressed=true]')?.focus({ preventScroll: true }),
      )
  }
  function key(event: KeyboardEvent) {
    const next: Record<string, number> = {
      ArrowLeft: index - 1,
      ArrowRight: index + 1,
      Home: 0,
      End: tasks.length - 1,
      PageUp: index - capacity,
      PageDown: index + capacity,
    }
    if (!Object.hasOwn(next, event.key)) return
    event.preventDefault()
    select(Math.max(0, Math.min(tasks.length - 1, next[event.key])), true)
  }
  return (
    <div className="matrixWrap" ref={ref} data-count={tasks.length}>
      <div className="matrixTitle">
        <h3>First-run outcomes</h3>
        <div className="outcomeLegend">
          {Object.entries(statusNames).map(([key, name]) => {
            const detail = key === 'missing' || key === 'unresolved'
            const notes = detail
              ? arms
                  .filter((k) => cohort.arms[k][key] > 0)
                  .map((k) => k + ' · ' + cohort.arms[k][key] + ' ' + key)
              : []
            if (detail && !notes.length) return null
            return (
              <span key={key}>
                <i className={'tile ' + key} />
                {detail ? notes.join(', ') : name}
              </span>
            )
          })}
        </div>
        {tasks.length > capacity && (
          <div className="taskPages">
            <button
              aria-label="Previous tasks"
              disabled={offset === 0}
              onClick={() => select(offset - capacity)}
            >
              <ChevronLeft />
            </button>
            <span>
              {offset + 1}–{offset + page.length} of {tasks.length}
            </span>
            <button
              aria-label="Next tasks"
              disabled={offset + page.length === tasks.length}
              onClick={() => select(offset + capacity)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      <div className="matrixGrid" data-density={page.length}>
        <div className="armNames">
          <div>Strategy</div>
          {arms.map((arm, i) => (
            <div key={arm} title={batch.arms[arm]}>
              <b>{arm}</b>
              <span>{batch.arms[arm]}</span>
              <span className="compactArm">{short[i]}</span>
            </div>
          ))}
        </div>
        <div
          ref={grid}
          role="group"
          aria-label="First-run tasks by strategy. Each column is one task. Select it or use the arrow keys."
          className="matrixColumns"
          onKeyDown={key}
          onPointerLeave={() => preview(undefined)}
        >
          {page
            .filter((_, i) => i % side === 0)
            .map((firstTask, block) => (
              <div className="taskBlock" key={firstTask.id}>
                <div className="blockName" title={groups[firstTask.group as Group]}>
                  <span>
                    {firstTask.id}–{page[block * side + side - 1].id}
                  </span>
                  <span>{groups[firstTask.group as Group]}</span>
                </div>
                <div className="taskCells">
                  {page.slice(block * side, (block + 1) * side).map((task, i) => {
                    const at = offset + block * side + i
                    return (
                      <button
                        type="button"
                        key={task.id}
                        tabIndex={at === index ? 0 : -1}
                        data-task={task.id}
                        data-tick={task.id.slice(1)}
                        data-active={at === active}
                        aria-pressed={at === index}
                        aria-label={
                          task.id +
                          ' ' +
                          task.title +
                          ', ' +
                          task.rows.map((r) => r.arm + ' ' + r.outcome).join(', ')
                        }
                        onPointerEnter={(event) => {
                          if (event.pointerType === 'mouse') preview(at)
                        }}
                        onClick={() => select(at)}
                      >
                        {task.rows.map((r) => (
                          <i aria-hidden key={r.arm} className={'tile ' + r.outcome} data-arm={r.arm} />
                        ))}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
        </div>
        <div className="matrixScores">
          <div>Correct</div>
          {arms.map((arm) => {
            const v = cohort.arms[arm]
            return (
              <div
                className={'bar ' + (arm === 'C' ? 'fullPolicy' : '')}
                key={arm}
                aria-label={batch.arms[arm]}
              >
                <div className="track">
                  <div style={{ width: (v.correct / v.planned) * 100 + '%' }} />
                </div>
                <strong>{v.missing === v.planned ? 'N/A' : v.correct + '/' + v.planned}</strong>
              </div>
            )
          })}
        </div>
      </div>
      <TaskDetails current={current} batch={batch} tasks={tasks} select={select} />
    </div>
  )
}
function TaskDetails({
  current,
  batch,
  tasks,
  select,
}: {
  tasks: { id: string; title: string }[]
  select: (at: number) => void
  current: { id: string; title: string; brief: string; rows: Delivery[] }
  batch: Benchmark
}) {
  const [expanded, expand] = useState(false)
  const result = (row: Delivery) =>
    row.reason_scored?.replaceAll('_', ' ').replaceAll(',', ', ') ||
    row.failure?.replaceAll('_', ' ') ||
    'No score'
  return (
    <div className="taskDetails">
      <div className="matrixInspector">
        <select
          aria-label="Inspect task"
          value={current.id}
          onChange={(e) => select(e.currentTarget.selectedIndex)}
        >
          {tasks.map((t) => (
            <option key={t.id} value={t.id}>
              {t.id} · {t.title}
            </option>
          ))}
        </select>
        <span className="taskComparison">
          {[current.rows[1], current.rows[2]].map((r) => (
            <span key={r.arm}>
              <i className={'tile ' + r.outcome} />
              {r.arm} {statusNames[r.outcome].toLowerCase()}
            </span>
          ))}
        </span>
        <button
          className="taskMore"
          aria-expanded={expanded}
          aria-controls="selected-deliveries"
          onClick={() => expand(!expanded)}
        >
          {expanded ? 'Hide task records' : 'View task records'} <ChevronDown />
        </button>
      </div>
      <div id="selected-deliveries" hidden={!expanded}>
        <p>{current.brief}</p>
        <dl>
          {current.rows.map((r) => (
            <div key={r.arm}>
              <dt>
                {r.arm} · {batch.arms[r.arm]}
              </dt>
              <dd>
                <span>{statusNames[r.outcome]}</span>
                <span>{r.selected === null ? 'No delivery' : 'R' + r.selected + ' selected'}</span>
                <span>{result(r)}</span>
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  )
}
export default function TaskMatrix(props: MatrixProps) {
  const { value, ...state } = useDetails(props.batch, props.model)
  return value ? (
    <OutcomeGrid key={props.model.id + props.group} {...props} records={value} />
  ) : (
    <div className="matrixPending">
      <State {...state} detail />
    </div>
  )
}
