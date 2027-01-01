import { useEffect, useState, lazy, Suspense } from 'react'
import { ArrowUpRight, ChevronDown } from 'lucide-react'
import { read, asset } from '../data'
import type { MiniEval } from '../types/evaluation'
import valid from '../types/evaluation.validator'
import { models, policies, reconcile, type Model } from '../evaluation'
const Charts = lazy(() => import('./Charts'))

function LedgerLinks({ model }: { model: Model }) {
  return (
    <div className="recordLinks">
      <a href={asset('protocol.html')}>
        Measurement protocol <ArrowUpRight />
      </a>
      <a href={asset(models[model].summary)}>
        {models[model].name} summary <ArrowUpRight />
      </a>
      {Object.values(models).map((v) => (
        <a key={v.version} href={asset(v.records)}>
          {v.name} · 120 records <ArrowUpRight />
        </a>
      ))}
    </div>
  )
}
function ModelPanel({ model, opened, toggle }: { model: Model; opened: boolean; toggle: () => void }) {
  const [data, set] = useState<MiniEval>(),
    [error, fail] = useState('')
  const [attempt, retry] = useState(0)
  const target = models[model]
  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      const summary = await read(target.summary, controller.signal)
      if (!valid(summary)) throw Error('Invalid evaluation summary.')
      const ledger =
        summary.status === 'EVAL_COMPLETE' ? await read(target.records, controller.signal) : undefined
      const checked = reconcile(summary, model, ledger)
      if (!controller.signal.aborted) set(checked)
    }
    load().catch((e) => {
      if (!controller.signal.aborted) fail(e.message)
    })
    return () => controller.abort()
  }, [model, attempt])
  if (error)
    return (
      <div className="unavailable" role="alert">
        Evaluation unavailable · {error}
        <button
          className="outline"
          onClick={() => {
            fail('')
            retry((n) => n + 1)
          }}
        >
          Retry results
        </button>
      </div>
    )
  if (!data)
    return (
      <div className="resultsLoading" role="status">
        Checking {target.name} delivery records…
        <div aria-hidden="true" />
      </div>
    )
  if (data.status !== 'EVAL_COMPLETE')
    return (
      <div className="unavailable">
        <strong>{data.status.replaceAll('_', ' ')}</strong>
        {data.status === 'EVAL_PARTIAL' ? (
          <>
            <p>
              {data.model_version} · {data.missing.length} missing · {data.unresolved.length} unresolved. No
              ranking.
            </p>
            <p>Missing · {data.missing.join(', ') || 'None'}</p>
            <p>Unresolved · {data.unresolved.join(', ') || 'None'}</p>
          </>
        ) : (
          <p>Independent scores are pending. No ranking is available.</p>
        )}
        <a href={asset('protocol.html')}>Read the protocol</a>
      </div>
    )
  const stats = data.overall.conditions,
    c = stats.C
  const metric = (title: string, n: number, total: number) => (
    <div>
      <dt>{title}</dt>
      <dd>
        {n}
        <span>/{total}</span>
      </dd>
    </div>
  )
  return (
    <div className="resultView" data-model={data.model_version}>
      <p className="modelId">{data.model_version}</p>
      <dl className="metrics">
        {metric('Independently correct', c.correct, c.planned)}
        {c.detection && metric('Silent defects detected', c.detection.n, c.detection.total)}
        {metric('Regressions', c.regressions.n, c.regressions.total)}
      </dl>
      <div className="outcomes">
        <figure className="bars">
          <figcaption>Independently correct selected programs</figcaption>
          {Object.entries(stats).map(([key, q]) => (
            <div className={'bar ' + (key === 'C' ? 'fullPolicy' : '')} key={key}>
              <span>
                {key} · {policies[key.charCodeAt(0) - 65]}
              </span>
              <div className="track">
                <div style={{ width: (q.correct / q.planned) * 100 + '%' }} />
              </div>
              <strong>
                {q.correct}/{q.planned}
              </strong>
            </div>
          ))}
        </figure>
        <div className="interpret">
          <h3>
            {c.repairs.n}/{c.repairs.total} defects repaired
          </h3>
          <p>
            Independent tests found 12/24 final programs correct with execution-only repair, compared with
            24/24 (Sol) and 23/24 (Flash) with GeoAssert. Of the 18 faulty starts, B repaired 6/18. C repaired
            18/18 and 17/18, respectively.
          </p>
          <p>
            Ablations D and E matched or exceeded C, so this set does not isolate contract-locking or rollback
            gains.
          </p>
        </div>
      </div>
      <button
        className="outline recordsTrigger"
        aria-expanded={opened}
        aria-controls="audit-records"
        onClick={toggle}
      >
        Review protocol and records <ChevronDown />
      </button>
      {opened && (
        <div id="audit-records">
          <p className="scopeNote">
            Independent tests score the selected terminal program after selection. The visible verifier and
            scorer share OCCT. Finite tests cannot establish universal correctness or natural defect
            prevalence.
          </p>
          <p>
            {data.status.replaceAll('_', ' ')} · {data.protocol_version}
          </p>
          <h3>240 delivery records</h3>
          <p>
            24 programs × 5 policies × 2 models. Each 120-row ledger covers six correct controls, twelve
            silent defects and six execution errors under each policy. There were 125 model requests, 60 for
            GPT-6.2 Sol and 65 for DeepSeek V4.1 Flash.
          </p>
          <p>
            Both models started from the same 24 constructed programs. The six gallery parts were excluded.
            The 24-program totals include six correct controls. None triggered a full-policy rewrite. Repair
            rates use the 18 initially incorrect programs. D and E tied C on Sol and finished one case ahead
            on Flash.
          </p>
          <p>
            {target.name} · {c.repairs.n}/{c.repairs.total} initially incorrect programs repaired by C ·{' '}
            {data.missing.length} missing · {data.unresolved.length} unresolved. Detection and false alarms do
            not apply to A or B. Their visible checks were computed offline.
          </p>
          <LedgerLinks model={model} />
          <div className="caseNotes">
            <article>
              <h4>T09 · Flash C retained R0</h4>
              <p>
                The model reformatted the program but left the positive blind depth. The pocket remained
                uncut. D and E delivered correct programs on separate samples, so the cause of this difference
                is unknown.
              </p>
            </article>
            <article>
              <h4>T12 · Flash D rejected a revision</h4>
              <p>
                R1 changed the volume target from 31,232 to 33,184 mm³. It met all four original checks and
                only three revised checks. The retry from R0 retained the original target and passed.
              </p>
            </article>
          </div>
          <Suspense fallback={<p>Opening aggregate table…</p>}>
            <Charts data={data} names={policies} />
          </Suspense>
        </div>
      )}
    </div>
  )
}
export default function Results() {
  const [model, choose] = useState<Model>('sol'),
    [opened, open] = useState(false)
  return (
    <>
      <p className="historyBatch">
        Historical · paired-2.1 · <a href="#eval">View current results</a>
      </p>
      <div className="resultHead">
        <h2>Results for {models[model].name}</h2>
        <div className="segmented" role="group" aria-label="Evaluation model">
          {(Object.keys(models) as Model[]).map((key) => (
            <button key={key} aria-pressed={model === key} onClick={() => choose(key)}>
              {models[key].name}
            </button>
          ))}
        </div>
      </div>
      <ModelPanel key={model} model={model} opened={opened} toggle={() => open(!opened)} />
    </>
  )
}
