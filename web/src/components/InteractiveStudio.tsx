import { useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleX,
  FileSearch,
  Pause,
  Play,
  SkipForward,
  TriangleAlert,
  RotateCcw,
} from 'lucide-react'
import { currentBody, fmt, measurementText, results } from '../data'
import { useStudioPlayer, type Player } from '../hooks/useStudioPlayer'
import type { TraceCase, RoundTrace, AssertionResultTrace, ContractCheck } from '../types/trace'
import type { PresentationIndex } from '../types/presentation'
import { CadViewport } from './viewer3d/CadViewport'
import { TechnicalAudit } from './TechnicalAudit'
import { Code } from './AstCodePanel'

export function Status({ value }: { value: string }) {
  const ok = value === 'PASS' || value === 'pass'
  const fail = ['fail', 'FAIL', 'EXEC_ERROR'].includes(value)
  const Icon = ok ? CheckCircle2 : fail ? CircleX : TriangleAlert
  return (
    <strong className={'status ' + (ok ? 'pass' : fail ? 'fault' : 'caution')}>
      <Icon />
      {value === 'skip' ? 'Skipped' : value.toUpperCase().replace('_', ' ')}
    </strong>
  )
}
function label(r: RoundTrace, selected: number | null) {
  if (r.decision === 'rejected_rollback') return 'rejected'
  if (r.decision === 'ineligible') return 'ineligible'
  if (!r.round_index) return selected === 0 ? 'initial · selected' : 'initial'
  return selected === r.round_index ? 'selected' : 'retained'
}
function RoundBar({ p }: { p: Player }) {
  const t = p.current!
  return (
    <div className="roundTabs" role="group" aria-label="Repair rounds">
      {t.rounds.map((r, i) => {
        const state = label(r, t.summary.selected_round)
        return (
          <button
            key={i}
            onClick={() => p.jumpRound(i)}
            aria-pressed={p.ri === i}
            className={['rejected', 'ineligible'].includes(state) ? 'rejectedRound' : ''}
          >
            <b>R{i}</b>
            {r.parent_round !== null && r.parent_round !== i - 1 && (
              <b className="parentRound">↩ R{r.parent_round}</b>
            )}
            <span>{state}</span>
          </button>
        )
      })}
    </div>
  )
}
function Playback({ p }: { p: Player }) {
  const r = p.round!
  return (
    <div className="playback">
      <div className="playerControls">
        <button aria-label="Previous step" disabled={!p.ri && !p.si} onClick={() => p.advance(-1)}>
          <ChevronLeft />
        </button>
        <button className="play" aria-label={p.playing ? 'Pause steps' : 'Play steps'} onClick={p.toggle}>
          {p.playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
        </button>
        <button
          aria-label="Next step"
          disabled={p.terminal && p.ri === p.current!.rounds.length - 1}
          onClick={() => p.advance(1)}
        >
          <ChevronRight />
        </button>
        <input
          type="range"
          aria-label="Modeling step"
          min={0}
          max={r.steps.length}
          value={p.si}
          aria-valuetext={p.terminal ? 'Complete program' : 'Step ' + r.steps[p.si].index}
          onChange={(e) => p.scrub(+e.target.value)}
        />
        <select aria-label="Playback speed" value={p.speed} onChange={(e) => p.rate(+e.target.value)}>
          {[0.5, 1, 1.5, 2].map((v) => (
            <option key={v} value={v}>
              {v}×
            </option>
          ))}
        </select>
        <button
          aria-label="Replay from start"
          title="Replay from start"
          onClick={() => {
            p.update({ round: 0, step: 0, check: '', tab: 'Source' })
            p.play(true)
          }}
        >
          <RotateCcw />
        </button>
        <button
          aria-label="Jump to terminal"
          title="Complete program"
          onClick={() => p.scrub(r.steps.length)}
        >
          <SkipForward />
        </button>
      </div>
      {!p.terminal && (
        <p>
          Step {r.steps[p.si].index} · {r.steps[p.si].label}
        </p>
      )}
    </div>
  )
}
const display = (value: AssertionResultTrace['measured'], c: ContractCheck, actual: boolean) => {
  if (value == null) return 'Unavailable'
  if (c.raw.startsWith('symmetry=')) {
    if (actual && Array.isArray(value)) return value.map((n) => fmt(n * 100, 4) + '%').join(', ')
    return String(value) + ' ≤ ' + fmt((c.tolerance ?? 0) * 100, 4) + '%'
  }
  function numeric(n: number) {
    const rounded = +n.toFixed(2)
    const target = typeof c.expected === 'number' ? c.expected : undefined
    const tol = c.tolerance === null ? 0 : (c.relative ? Math.abs(target ?? n) : 1) * c.tolerance
    const hides =
      target !== undefined &&
      (Math.abs(n - target) > tol !== Math.abs(rounded - target) > tol ||
        (rounded === target && n !== target))
    if (n !== rounded && (!rounded || hides || (Array.isArray(c.expected) && Math.abs(n - rounded) > tol)))
      return fmt(n, 4)
    return fmt(n)
  }
  const formatted = Array.isArray(value)
    ? value.map((n, i) => 'XYZ'[i] + ' ' + numeric(n)).join(' · ')
    : typeof value === 'boolean'
      ? value
        ? 'True'
        : 'False'
      : typeof value === 'number'
        ? numeric(value)
        : value
  const suffix = c.unit && typeof value !== 'string' ? ' ' + c.unit : ''
  if (actual || !c.tolerance) return formatted + suffix
  const tolerance = fmt(c.tolerance * (c.relative ? 100 : 1), 4)
  if (c.relative)
    return formatted + suffix + (typeof value === 'string' ? ' · tolerance ' : ' ± ') + tolerance + '%'
  return formatted + ' ± ' + tolerance + suffix
}

function passedFinding(r: RoundTrace) {
  // Keep the complete explanation in Rationale and the audit.
  const summary = r.repair_rationale.trim().split(/(?<=[.!?])\s+| while preserving |, allowing /, 1)[0]
  if (!summary) return `All ${r.coverage.required} required checks passed.`
  return /[.!?]$/.test(summary) ? summary : summary + '.'
}

function Evidence({ p }: { p: Player }) {
  const t = p.current!,
    r = p.round!,
    step = r.steps[p.si]
  const contract = r.revised_contract ?? t.contract_assertions
  const current = step ? step.assertions : r.final_assertions
  const a =
    p.active ??
    current.find((c) => c.status === 'fail') ??
    current.find((c) => c.status === 'skip') ??
    current[0]
  const check = contract.find((c) => c.id === a?.check_id)
  const operation = p.entry?.station.operation_check
  const drill = operation ? results(r).find((c) => c.check_id === operation) : undefined
  const home = results(r).find((c) => c.check_id === p.entry?.station.check_id)
  const chosen = t.summary.selected_round
  const patch =
    p.pos.tab === 'Diff'
      ? r.unified_diff_from_parent.split('\n').filter((l) => /^[+-]/.test(l) && !/^(---|\+\+\+)/.test(l))
      : []
  const error = r.terminal.failure_kind && r.terminal.error
  const failedStep = r.steps.find((s) => !s.ok)
  const unmapped = !!a && r.unmapped_assertions.includes(a)
  const title = step
    ? 'Step ' + step.index + ' · ' + step.label
    : unmapped
      ? 'Unresolved operation'
      : 'Complete program'
  const finding =
    p.terminal && r.verdict === 'UNVERIFIED'
      ? (r.infrastructure_error ??
        error ??
        a?.detail ??
        'The verifier lacks the required evidence for a terminal verdict.')
      : step && !a
        ? step.ok
          ? 'No checks were assigned to this operation.'
          : step.error
        : a?.status === 'skip'
          ? a.detail
          : r.verdict === 'PASS' && p.terminal
            ? passedFinding(r)
            : p.ri === 0 && a === home
              ? p.card?.finding
              : r.decision === 'rejected_rollback'
                ? r.decision_reason
                : a?.detail
  return (
    <div className="evidence">
      <div className="scopeLine">
        <span>{title}</span>
        {a && <Status value={a.status} />}
      </div>
      {error && p.terminal && (
        <p className="fault">
          <strong>
            {failedStep
              ? 'Step ' + failedStep.index + ' · ' + failedStep.label + ' failed'
              : 'Terminal error'}
          </strong>{' '}
          · {error}
        </p>
      )}
      {check && a ? (
        <div aria-live="polite" className="reading">
          <h3>{check.requirement}</h3>
          <dl className="values">
            <div>
              <dt>Expected</dt>
              <dd>{display(a.expected, check, false)}</dd>
            </div>
            <div>
              <dt>Measured</dt>
              <dd className={a.status === 'fail' ? 'fault' : a.status === 'pass' ? 'pass' : 'caution'}>
                {display(a.measured, check, true)}
              </dd>
            </div>
          </dl>
        </div>
      ) : (
        <h3>{step ? step.label : 'Terminal evidence'}</h3>
      )}
      <p className="finding">
        {measurementText(finding || error || 'No reading is available at this scope.', 2)}
      </p>
      {patch.length > 0 && patch.length <= 4 && (
        <pre className="changeSummary" aria-label="Changed lines">
          {patch.map((line, i) => (
            <span key={i} className={line[0] === '-' ? 'fault' : 'pass'}>
              {line + '\n'}
            </span>
          ))}
        </pre>
      )}
      <div className="checkActions">
        {p.terminal && chosen !== null && chosen !== p.ri && (
          <button className="primary" onClick={() => p.jumpRound(chosen, 'Diff')}>
            View selected edit · R{chosen} <ArrowRight />
          </button>
        )}
        {p.terminal && drill?.implicated_step && (
          <button
            className="textLink"
            onClick={(e) => {
              const pane = e.currentTarget.closest('.workspace')?.querySelector('.sourcePane')
              p.inspect(drill)
              // A phone stacks the code below the evidence. Reveal the pane only on an explicit drill jump.
              requestAnimationFrame(() => pane?.scrollIntoView({ block: 'nearest', behavior: 'instant' }))
            }}
          >
            Inspect drill · Step {drill.implicated_step}
          </button>
        )}
        {home && a !== home && (
          <button className="textLink" onClick={() => p.inspect(home)}>
            Back to {home.check_id}
          </button>
        )}
        {p.ri > 0 && (
          <button className="textLink" onClick={() => p.jumpRound(0, 'Source')}>
            Return to R0
          </button>
        )}
      </div>
      <select
        aria-label="Inspect a check"
        value={a?.check_id ?? ''}
        onChange={(e) => {
          const hit = results(r).find((c) => c.check_id === e.target.value)
          if (hit) p.inspect(hit)
        }}
      >
        <option value="" disabled>
          All checks · choose a reading
        </option>
        {contract.map((c) => {
          const q = results(r).find((x) => x.check_id === c.id)!
          return (
            <option key={c.id} value={c.id}>
              {c.id} · {q.status} · {c.requirement}
            </option>
          )
        })}
      </select>
    </div>
  )
}

function Measures({ p }: { p: Player }) {
  const r = p.round!,
    v = r.coverage
  const { body, diagnostic } = currentBody(r, p.si)
  const g = body?.props
  const scope = diagnostic ? 'Diagnostic prefix' : p.terminal ? 'Terminal' : 'Step ' + r.steps[p.si].index
  return (
    <div className="measures">
      <dl aria-label={scope + ' geometry and round coverage'}>
        <div>
          <dt>Volume</dt>
          <dd>{g ? fmt(g.volume) + ' mm³' : 'Unavailable'}</dd>
        </div>
        <div>
          <dt>Dimensions</dt>
          <dd>{g ? g.bbox.map((v) => fmt(v)).join(' × ') + ' mm' : 'Unavailable'}</dd>
        </div>
        <div>
          <dt>Checks</dt>
          <dd aria-label={`R${p.ri} · ${v.passed} of ${v.required} required checks passed`}>
            {v.passed}/{v.required}
          </dd>
        </div>
      </dl>
      <div className="decision">
        <Status value={r.verdict} />
        <span>R{r.retained_round} retained</span>
      </div>
    </div>
  )
}

export function InteractiveStudio({
  index,
  live,
  clearLive,
  visible,
}: {
  index: PresentationIndex
  live?: TraceCase
  clearLive: () => void
  visible: boolean
}) {
  const p = useStudioPlayer(index, live, clearLive, visible)
  const { current: t, round: r, group, manifest } = p
  const [audit, show] = useState(false)
  if (p.problem)
    return (
      <div className="unavailable" role="alert">
        <h3>Replay unavailable</h3>
        <p>{p.problem}</p>
        <button className="outline" onClick={p.recover}>
          Recover Studio
        </button>
      </div>
    )
  if (!t || !r || !group)
    return (
      <p className="waiting" role="status">
        Opening verified replay files…
      </p>
    )
  const step = r.steps[p.si]
  const recorded = t.provenance.mode === 'recorded'
  const source = p.live
    ? 'Local mock'
    : recorded
      ? `Recorded Model Repair · ${t.provenance.model_version}`
      : 'Scripted repair'
  return (
    <div
      className="player"
      tabIndex={0}
      onKeyDown={p.keyboard}
      role="region"
      aria-label="Studio player"
      aria-keyshortcuts="ArrowLeft ArrowRight Space"
      data-source={group.collection_id}
      data-case={t.id}
      data-round={p.ri}
      data-scope={p.terminal ? 'terminal' : 'step'}
      data-check={p.active?.check_id}
    >
      <div className="studioSelect">
        <select
          aria-label="Replay case"
          value={p.live ? 'local' : t.id}
          onChange={(e) => p.open(group.collection_id, e.target.value)}
        >
          {p.live && <option value="local">Local plate</option>}
          {manifest?.cases.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </select>
        <RoundBar p={p} />
        <button
          className="outline auditTrigger"
          onClick={() => {
            p.play(false)
            show(true)
          }}
        >
          <FileSearch />
          Technical audit
        </button>
      </div>
      <div className="origin">
        <span>{source} · OCCT measured</span>
        {(p.live || group.collection_id !== index.default_collection) && (
          <button className="textLink" onClick={() => p.open(index.default_collection)}>
            Back to current examples <ArrowRight />
          </button>
        )}
        {p.live && <span className="brief">{t.prompt}</span>}
      </div>
      <div className="workspace">
        <CadViewport p={p} />
        <Evidence p={p} />
        <div className="controls">
          <Playback p={p} />
          <Measures p={p} />
        </div>
        <div className="sourcePane">
          <div className="tabBar" role="group" aria-label="Program evidence">
            {(['Source', 'Diff', 'Rationale'] as const).map((tab) => (
              <button key={tab} aria-pressed={p.pos.tab === tab} onClick={() => p.update({ tab })}>
                {tab}
              </button>
            ))}
          </div>
          {p.pos.tab === 'Diff' && r.parent_round !== null && (
            <p className="context">
              R{r.parent_round} → R{r.round_index}
            </p>
          )}
          <Code r={r} step={step} tab={p.pos.tab} />
        </div>
      </div>
      {audit && <TechnicalAudit p={p} close={() => show(false)} />}
    </div>
  )
}
export default InteractiveStudio
