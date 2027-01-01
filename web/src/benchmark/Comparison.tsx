import { useLayoutEffect } from 'react'
import { ArrowDown, ArrowUpRight } from 'lucide-react'
import { labels, sign, thousands } from './shared'
import { groups, known } from './validation'
import { benchmarkFacts as facts } from '../types/release'
import { asset } from '../data'
import { defaultHomeModel, areaLink, follow, GroupPicker, reportLink, type HomeResults } from './home'

function Summary({ batch, choice: { group } }: HomeResults) {
  if (group === 'complex')
    return (
      <p className="benchSummary">
        GeoAssert Full repaired{' '}
        <strong>
          {facts.complexCorrect}/{facts.complex}
        </strong>{' '}
        complex faults, including{' '}
        <strong>
          {facts.silentCorrect}/{facts.silent}
        </strong>{' '}
        that ran with wrong geometry. Conflicting checks in the separate pressure test caused{' '}
        <strong>
          {facts.regressions}/{facts.pressure}
        </strong>{' '}
        regressions.
      </p>
    )
  const selected = batch.models.map((m) => m.groups[group])
  const total = selected.reduce((n, g) => n + g.arms.C.planned, 0)
  const correct = (key: 'B' | 'C') => selected.reduce((n, g) => n + g.arms[key].correct, 0)
  return (
    <p className="benchSummary">
      Across {batch.models.length} models, independent tests found{' '}
      <strong>
        {correct('B')}/{total}
      </strong>{' '}
      correct with execution alone and{' '}
      <strong>
        {correct('C')}/{total}
      </strong>{' '}
      with GeoAssert Full.{' '}
      {group === 'pressure' || group === 'all'
        ? 'Pressure tasks deliberately challenge correct programs with conflicting checks.'
        : 'Each strategy starts with the same constructed programs.'}
    </p>
  )
}

export default function Comparison({ batch: b, choice }: HomeResults) {
  const { group, model = defaultHomeModel } = choice
  const total = b.models[0].groups[group].arms.C.planned
  useLayoutEffect(() => {
    // A deep link can arrive before the overview above it has its final height.
    if (location.hash.split('?')[0] === '#eval')
      document.getElementById('eval')?.scrollIntoView({ behavior: 'instant' })
  }, [])
  return (
    <div className="quickCompare" data-group={group}>
      <div className="benchHead">
        <h2>Repair benchmark</h2>
        <a className="benchCta" href={reportLink(choice)}>
          Explore benchmark <ArrowUpRight />
        </a>
      </div>
      <Summary batch={b} choice={choice} />
      <div className="comparisonFilters">
        <GroupPicker batch={b} choice={choice} area="benchmark" />
        <div className="slopeLegend">
          <span>
            <i className="bMark" />B <span>Execution only</span>
          </span>
          <span>
            <i className="cMark" />C <span>GeoAssert Full</span>
          </span>
          <span>Δ = C − B</span>
        </div>
      </div>
      <table className="nineGrid">
        <caption className="benchSr">
          {groups[group]}, first-run correct programs out of {total}. Select a model to view the five
          strategies below.
        </caption>
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col" className="slopeAxis">
              <span className="benchSr">Correct programs</span>
              <div aria-hidden="true">
                <span>0</span>
                <span>{total / 2}</span>
                <span>{total}</span>
              </div>
            </th>
            <th scope="col">
              B<span className="benchSr"> Execution Only</span>
            </th>
            <th scope="col">
              C<span className="benchSr"> GeoAssert Full</span>
            </th>
            <th scope="col">Δ</th>
          </tr>
        </thead>
        <tbody>
          {b.models.map((m) => {
            const { B, C } = m.groups[group].arms
            const delta = known(B) && known(C) ? C.correct - B.correct : null
            const next = { ...choice, model: m.id }
            const current = model === m.id
            const direction = delta === null ? 'unknown' : delta > 0 ? 'gain' : delta < 0 ? 'loss' : 'tie'
            return (
              <tr key={m.id} data-model={m.id} className={current ? 'activeRow' : ''}>
                <th scope="row">
                  <a
                    title={m.id}
                    href={areaLink('eval', next)}
                    aria-controls="eval"
                    aria-current={current ? 'true' : undefined}
                    onClick={(e) => follow(e, 'eval', next)}
                  >
                    {labels[m.id]} <ArrowDown />
                  </a>
                </th>
                <td className="slopeCell" aria-hidden="true">
                  <div className={'slope ' + direction}>
                    {delta !== null && (
                      <span
                        className="slopeRange"
                        style={{
                          left: (100 * Math.min(B.correct, C.correct)) / total + '%',
                          width: (100 * Math.abs(delta)) / total + '%',
                        }}
                      />
                    )}
                    {known(B) && <i className="bMark" style={{ left: (100 * B.correct) / total + '%' }} />}
                    {known(C) && <i className="cMark" style={{ left: (100 * C.correct) / total + '%' }} />}
                  </div>
                </td>
                {[B, C].map((v, i) => (
                  <td key={i} className={i ? 'scoreC' : 'scoreB'}>
                    {known(v) ? (
                      <>
                        {v.correct}
                        <span className="outOf"> / {v.planned}</span>
                      </>
                    ) : (
                      <span title={v.missing + ' missing · ' + v.unresolved + ' unresolved'}>N/A</span>
                    )}
                  </td>
                ))}
                <td className={direction === 'gain' ? 'positive' : direction === 'loss' ? 'negative' : ''}>
                  {delta === null ? 'N/A' : sign(delta)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div className="comparisonFooter">
        <div className="recordFootnote">
          <span>{thousands(b.planned - b.missing)} paired records</span>
          {b.missing > 0 && <span>{thousands(b.missing)} missing</span>}
          {b.unresolved > 0 && <span>{thousands(b.unresolved)} unresolved</span>}
          <a href={asset('protocol.html#limitations')}>
            Limitations <ArrowUpRight />
          </a>
        </div>
        <a className="textLink" href={areaLink('eval', choice)} onClick={(e) => follow(e, 'eval', choice)}>
          Compare all five strategies <ArrowDown />
        </a>
      </div>
    </div>
  )
}
