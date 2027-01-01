import { ArrowUp } from 'lucide-react'
import { labels, sign } from './shared'
import { groups, known } from './validation'
import { defaultHomeModel, areaLink, change, follow, GroupPicker, type HomeResults } from './home'
import TaskMatrix from './TaskMatrix'

function Metric({
  label,
  count,
  total,
  delta = false,
}: {
  label: string
  count: number
  total?: number
  delta?: boolean
}) {
  return (
    <div>
      <dt>{label}</dt>
      <dd className={delta ? (count > 0 ? 'positive' : count < 0 ? 'negative' : '') : undefined}>
        {delta ? sign(count) : count}
        {total !== undefined && <span>/{total}</span>}
      </dd>
    </div>
  )
}

export default function ModelResults({ batch, choice, visible }: HomeResults & { visible: boolean }) {
  const model = batch.models.find((m) => m.id === (choice.model ?? defaultHomeModel))!
  const { group } = choice
  const cohort = model.groups[group]
  const { B: b, C: c } = cohort.arms
  const mixed = c.initial_bad > 0 && c.initial_good > 0
  const showDelta = !mixed && known(b) && known(c)
  const pair = cohort.pairs.B
  const select = (id: typeof model.id) => change('eval', { ...choice, model: id })
  return (
    <div className="resultView modelResults" data-batch={batch.batch} data-model={model.id}>
      <div className="resultHead">
        <div className="modelTitle">
          <h2>{labels[model.id]}</h2>
          <span className="modelId">
            {model.id}
            <span> · {batch.arms.C} (C)</span>
          </span>
        </div>
        <GroupPicker batch={batch} choice={choice} area="eval" />
      </div>
      <div className="modelChoices" role="group" aria-label="Evaluation model">
        {batch.models.map(({ id }, i) => (
          <button
            key={id}
            aria-pressed={id === model.id}
            title={id}
            onClick={() => select(id)}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
              event.preventDefault()
              const n = batch.models.length
              const next = (i + (event.key === 'ArrowLeft' ? -1 : 1) + n) % n
              event.currentTarget.parentElement?.querySelectorAll('button')[next]?.focus()
              select(batch.models[next].id)
            }}
          >
            {labels[id]}
          </button>
        ))}
      </div>
      <div aria-live="polite" aria-atomic="true">
        <span className="benchSr">
          {labels[model.id]} · {groups[group]} · First runs · {batch.arms.C} (C)
        </span>
        <dl className="metrics">
          {c.missing < c.planned && <Metric label="Correct (C)" count={c.correct} total={c.planned} />}
          {mixed && <Metric label="Defects repaired" count={c.repaired} total={c.initial_bad} />}
          {c.initial_good > 0 && <Metric label="Regressions" count={c.regressed} total={c.initial_good} />}
          {showDelta && (
            <Metric
              label={c.initial_bad === 0 ? 'Δ vs. B' : 'Gain over B'}
              count={c.correct - b.correct}
              delta
            />
          )}
        </dl>
      </div>
      {visible ? <TaskMatrix batch={batch} model={model} group={group} /> : <div className="matrixPending" />}
      <div className="pairSummary">
        <div>
          <h3>C vs. B</h3>
          <p className="pairedCounts">
            {pair.wins} {pair.wins === 1 ? 'win' : 'wins'} · {pair.losses}{' '}
            {pair.losses === 1 ? 'loss' : 'losses'} · {pair.ties} {pair.ties === 1 ? 'tie' : 'ties'}
            {pair.unresolved > 0 && ' · ' + pair.unresolved + ' unresolved'}
          </p>
        </div>
        <a
          className="textLink"
          href={areaLink('benchmark', choice)}
          onClick={(e) => follow(e, 'benchmark', choice)}
        >
          Back to comparison <ArrowUp />
        </a>
      </div>
    </div>
  )
}
