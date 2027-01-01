import { useEffect, useRef, useState } from 'react'
import { Download, X } from 'lucide-react'
import { asset, fmt, measurementText, results } from '../data'
import type { Player } from '../hooks/useStudioPlayer'
import type { RoundTrace, TraceCase, ContractCheck, AssertionResultTrace } from '../types/trace'

function auditValue(value: unknown) {
  if (value == null) return 'Unavailable'
  if (typeof value === 'number') return fmt(value, 4)
  if (typeof value === 'string') return value
  return measurementText(JSON.stringify(value))
}
function Facts({ values }: { values: Record<string, unknown> }) {
  return (
    <dl className="facts">
      {Object.entries(values).map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{auditValue(value)}</dd>
        </div>
      ))}
    </dl>
  )
}
function RecordCheck({
  r,
  contract: c,
  check: a,
}: {
  r: RoundTrace
  contract: ContractCheck
  check: AssertionResultTrace
}) {
  const s = r.steps.find((s) => s.index === a.implicated_step)
  return (
    <article className="checkRecord" data-check={c.id}>
      <h4>
        {c.id} · {c.requirement}
      </h4>
      <p>
        {c.required ? 'Required' : 'Optional'} · {c.scope} ·{' '}
        {a.status === 'skip' ? 'Skipped' : a.status === 'pass' ? 'Passed' : 'Failed'}
      </p>
      <code>
        @assert {c.scope} {measurementText(c.raw)}
      </code>
      <Facts
        values={{
          Expected: c.expected,
          Measured: a.measured,
          Units: c.unit ?? 'No unit',
          Tolerance:
            c.tolerance === null
              ? 'Not specified'
              : fmt(c.tolerance, 4) + (c.relative ? ' relative' : ' absolute'),
          Mapping: a.mapping,
          Anchor: c.anchor,
          'Mapped operation': s
            ? 'Step ' + s.index + ' · ' + s.label
            : c.scope === 'final'
              ? 'Terminal only'
              : 'Unresolved',
          ...(s
            ? {
                'Source span':
                  'L' +
                  s.start_line +
                  ' byte ' +
                  s.col_offset +
                  ' to L' +
                  s.end_line +
                  ' byte ' +
                  s.end_col_offset,
                Expression: s.step_source,
              }
            : {}),
          [a.status === 'skip' ? 'Skipped because' : 'Measurement detail']: measurementText(a.detail),
          'Normalized error': a.normalized_error,
          ...(a.focus ? { 'Probe center (mm)': a.focus } : {}),
        }}
      />
    </article>
  )
}

function History({ trace }: { trace: TraceCase }) {
  return (
    <>
      <h3>Decision history</h3>
      {trace.rounds.map((r) => (
        <article key={r.round_index}>
          <h4>
            R{r.round_index} · {r.decision.replaceAll('_', ' ')} · {r.verdict}
          </h4>
          <p>{r.decision_reason}</p>
          <Facts
            values={{
              Parent: r.parent_round === null ? 'Initial' : 'R' + r.parent_round,
              Retained: 'R' + r.retained_round,
              Source: r.source,
              'Locked contract': r.contract_revision,
              'Score · incomplete, failed, skipped, error': r.score,
              'Unavailable terms': r.unavailable_error_terms,
              'Program hash': r.code_fingerprint,
              Proposal: r.repair_rationale || 'Initial program',
              Prompt:
                r.prompt_status === 'approved'
                  ? r.repair_prompt_sent
                  : r.prompt_status === 'withheld'
                    ? 'Withheld'
                    : 'No request sent',
              Usage: r.usage,
            }}
          />
        </article>
      ))}
    </>
  )
}

export function TechnicalAudit({ p, close }: { p: Player; close: () => void }) {
  const el = useRef<HTMLDialogElement>(null)
  const [local, setLocal] = useState('')
  useEffect(() => {
    if (!p.live) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(p.live, null, 2)], { type: 'application/json' }))
    setLocal(url)
    return () => URL.revokeObjectURL(url)
  }, [p.live])
  useEffect(() => {
    const dialog = el.current!,
      trigger = document.activeElement
    dialog.showModal()
    dialog.querySelector('button')?.focus({ preventScroll: true })
    return () => {
      dialog.close()
      if (trigger instanceof HTMLElement) trigger.focus({ preventScroll: true })
    }
  }, [])
  const t = p.current!,
    r = p.round!,
    end = r.terminal,
    g = end.props,
    source = p.card?.trace_url
  const provenance = t.provenance
  const contract = r.revised_contract ?? t.contract_assertions
  const checks = results(r)
  const url = p.live ? local : source ? asset(source) : undefined
  return (
    <dialog
      className="audit"
      ref={el}
      aria-labelledby="auditTitle"
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === el.current) close()
      }}
    >
      <div>
        <div className="strip">
          <h2 id="auditTitle">Technical audit</h2>
          <button aria-label="Close technical audit" onClick={close}>
            <X />
          </button>
        </div>
        <section>
          <h3>
            {t.title} · R{r.round_index}
          </h3>
          <p className="auditOrigin">
            {provenance.defect_origin === 'seeded'
              ? 'Seeded defect'
              : 'Defect origin · ' + provenance.defect_origin}
            {' · '}
            {p.live
              ? 'Local mock'
              : provenance.mode === 'recorded'
                ? provenance.model_version
                : 'Scripted repair'}
            {' · '}OCCT measured
          </p>
          <p>{t.prompt}</p>
          <p>
            {p.terminal
              ? 'Complete program · executed independently'
              : 'Step ' + r.steps[p.si].index + ' · cumulative prefix'}
            {p.active ? ' · ' + p.active.check_id : ''} · {p.pos.tab}
          </p>
          <p className="score">
            {end.completed ? 'Exec OK' : 'Not completed'} · {r.coverage.passed}/{r.coverage.required} required
            checks passed
            {' · '}
            {r.coverage.failed} failed · {r.coverage.skipped} skipped
          </p>
          {r.verdict === 'EXEC_ERROR' && (
            <p>Any earlier solid is a diagnostic prefix only. Terminal geometry is unavailable.</p>
          )}
          {url && (
            <a href={url} download={p.live ? 'trace.json' : true} className="textLink">
              <Download /> Sanitized trace
            </a>
          )}
          <p>Measurements are rounded for display. The sanitized trace retains the original precision.</p>
          {p.live && (
            <>
              <p>In the folder containing the downloaded local record</p>
              <pre>python -m json.tool trace.json</pre>
            </>
          )}
          {!p.live && source && (
            <>
              <p>From a checkout with GeoAssert installed</p>
              <pre>geoassert trace web/public/{source}</pre>
            </>
          )}
          <h3>Complete program · separate execution</h3>
          <Facts
            values={{
              Verdict: r.verdict,
              Completed: end.completed,
              Output: end.output,
              'Valid output': end.valid_output,
              'Failure kind': end.failure_kind ?? 'None',
              Error: end.error ?? r.infrastructure_error ?? 'None',
              'Solid count': g?.solid_count,
              'Connected components': g?.connected_components,
              'Mesh closure': g?.is_watertight,
              'Through holes · genus proxy': g?.through_holes,
              'Volume (mm³)': g?.volume,
              'Area (mm²)': g?.area,
              'XYZ minimum (mm)': g?.bbox_min,
              'XYZ maximum (mm)': g?.bbox_max,
              'Envelope (mm)': g?.bbox,
              'Center (mm)': g?.center,
              'Face count': g?.face_count,
              'Edge count': g?.edge_count,
              'Vertex count': g?.vertex_count,
              'Required coverage': r.coverage,
              'Baseline coverage': r.baseline_coverage,
              'Incomplete, failed, skipped, error': r.score,
              'Unavailable error terms': r.unavailable_error_terms,
            }}
          />
          <p>
            A missing reading is unavailable. The genus proxy cannot identify a particular bore. Sampled
            symmetry uses the 98th percentile of 1,500 reflected points relative to the bounding diagonal.
          </p>
          <h3>Contract and stored readings</h3>
          <p>
            {contract.filter((c) => c.required).length} required ·{' '}
            {contract.filter((c) => !c.required).length} optional
          </p>
          {contract.map((c) => (
            <RecordCheck key={c.id} r={r} contract={c} check={checks.find((a) => a.check_id === c.id)!} />
          ))}
          <h3>Machining sequence</h3>
          {r.steps.map((s) => (
            <details key={s.index}>
              <summary>
                Step {s.index} · {s.label} · {s.ok ? 'Executed' : 'Failed'}
              </summary>
              <Facts
                values={{
                  Target: s.target,
                  Anchor: s.anchor,
                  Source: s.step_source,
                  'Lines and byte offsets': [s.start_line, s.col_offset, s.end_line, s.end_col_offset],
                  Error: s.error ?? 'None',
                  'Prefix properties': s.props,
                  'Duration (ms)': s.exec_time_ms,
                }}
              />
            </details>
          ))}
          <History trace={t} />
          <h3>Origin and versions</h3>
          <Facts
            values={{
              Collection: p.live ? 'Local mock' : p.group?.label,
              Case: t.id,
              Run: t.run_id,
              Schema: t.schema_version,
              'Selected round': t.summary.selected_round,
              'Stop reason': t.summary.stop_reason,
              'Total duration (ms)': t.summary.total_latency_ms,
              Mode: provenance.mode,
              'Defect origin': provenance.defect_origin,
              'Initial source': provenance.initial_source,
              ...(provenance.mode === 'recorded'
                ? {
                    Model: provenance.model_name,
                    'Model version': provenance.model_version,
                    'Prompt version': provenance.prompt_version,
                  }
                : {}),
              GeoAssert: provenance.engine_version,
              CadQuery: provenance.cadquery_version,
              OCCT: provenance.occt_version,
              'CAD frame': t.geometry,
              'Trace SHA-256': p.entry?.trace_sha256,
              ...(p.registered
                ? {
                    'Section plane point (mm)': p.registered.point,
                    'Plane normal': p.registered.normal,
                    'Cylinder (mm)': p.registered.probe,
                    'Measured stock (mm³)': p.registered.residual_mm3,
                    'Worker solid SHA-256': p.registered.brep_sha256,
                  }
                : {}),
            }}
          />
          <button className="outline" onClick={close}>
            Return to Studio
          </button>
        </section>
      </div>
    </dialog>
  )
}
