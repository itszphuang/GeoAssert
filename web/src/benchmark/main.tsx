import { createRoot } from 'react-dom/client'
import { useEffect, useSyncExternalStore } from 'react'
import { ArrowLeft, ArrowUpRight } from 'lucide-react'
import type { Benchmark } from '../types/benchmark'
import { asset } from '../data'
import '../styles/tokens.css'
import { arms, groups, groupIds, letters, known, available } from './validation'
import { BatchStatus, Currency, labels, State, useBatch, thousands } from './shared'
import Plot from './Plot'
import Records, { filters, type Go, type Route } from './Records'
import { Protocol, StrategyPanel, StabilityPanel } from './Panels'
import { useEntrance } from '../hooks/useEntrance'
import { areaLink } from './home'

function readRoute(b: Benchmark): Route {
  const query = new URL(location.href).searchParams
  const group = groupIds.find((k) => k === query.get('group')) ?? 'complex'
  const arm = arms.find((k) => k === query.get('arm')) ?? 'C',
    filter = query.get('filter') || 'all'
  // Respect explicit selections, including off-chart models. For an unpinned
  // visit, use the first plottable model in protocol order, never a ranking.
  const model =
    b.models.find((m) => m.id === query.get('model')) ??
    b.models.find((m) => {
      const metric = m.groups[group].arms[arm]
      return known(metric) && available(metric)
    }) ??
    b.models[0]
  const task = b.tasks.find((t) => t.id === query.get('task') && letters[group].includes(t.id[0]))?.id ?? ''
  const run = Number(query.get('run'))
  return {
    model: model.id,
    group,
    arm,
    currency: query.get('currency') === 'CNY' ? 'CNY' : 'USD',
    filter: Object.hasOwn(filters, filter) && (arm === 'C' || !filter.startsWith('lost')) ? filter : 'all',
    task,
    run: arm === 'C' && b.repeat_tasks.includes(task) && [1, 2].includes(run) ? run : 0,
  }
}
const notify = 'benchmark:change'
function subscribe(cb: () => void) {
  const events = ['popstate', 'hashchange', notify]
  events.forEach((k) => window.addEventListener(k, cb))
  return () => events.forEach((k) => window.removeEventListener(k, cb))
}
function Dashboard({ batch: b, route }: { batch: Benchmark; route: Route }) {
  useEntrance()
  const model = b.models.find((m) => m.id === route.model)!
  const go: Go = (update, anchor, replace = false) => {
    const next = { ...route, ...update }
    if (route.task && update.task === '' && history.state?.inspection) {
      history.back()
      return
    }
    // Filters alone must not pin an implicit model when the available
    // coordinates change. Task and comparison links retain their owner.
    const requested = new URLSearchParams(location.search).get('model')
    const pinned = update.model || next.task || anchor || requested === route.model
    const q = new URLSearchParams({
      ...(pinned ? { model: next.model } : {}),
      group: next.group,
      arm: next.arm,
      currency: next.currency,
    })
    if (next.filter !== 'all') q.set('filter', next.filter)
    if (next.task) q.set('task', next.task)
    if (next.task && next.run) q.set('run', String(next.run))
    const dest = '?' + q.toString() + (anchor ? '#' + anchor : location.hash)
    if (dest === location.search + location.hash) return
    const state = { inspection: !!next.task && (!replace || !!history.state?.inspection) }
    if (replace) history.replaceState(state, '', dest)
    else history.pushState(state, '', dest)
    window.dispatchEvent(new Event(notify))
    if (anchor) requestAnimationFrame(() => document.getElementById(anchor)?.scrollIntoView())
  }
  useEffect(() => {
    const id = location.hash.slice(1)
    if (id && ['protocol', 'stability', 'strategies', 'records', 'comparison'].includes(id))
      requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView())
  }, [])
  useEffect(() => {
    document.title = labels[model.id] + ' · Repair benchmark · GeoAssert'
  }, [model.id])
  const shared = { batch: b, model, route, go }
  return (
    <>
      <div className="benchIntro">
        <div>
          <h1>Repair benchmark</h1>
          <p>
            {b.models.length} models · {b.tasks.length} constructed tasks · {arms.length} strategies
          </p>
        </div>
        <a href="#protocol" className="dataLink">
          {b.batch} <ArrowUpRight />
        </a>
      </div>
      <BatchStatus batch={b} />
      <section className="compareCard" id="comparison" aria-label="Compare models">
        <div className="filterRow">
          <label className="filterInput">
            Task group
            <select
              value={route.group}
              onChange={(e) => go({ group: groupIds.find((k) => k === e.target.value)!, filter: 'all' })}
            >
              {groupIds.map((g) => (
                <option key={g} value={g}>
                  {groups[g]} · {model.groups[g].arms.A.planned}
                </option>
              ))}
            </select>
          </label>
          <label className="filterInput">
            Strategy
            <select
              value={route.arm}
              onChange={(e) => go({ arm: arms.find((k) => k === e.target.value)!, filter: 'all' })}
            >
              {arms.map((k) => (
                <option key={k} value={k}>
                  {k} · {b.arms[k]}
                </option>
              ))}
            </select>
          </label>
          <Currency value={route.currency} onChange={(currency) => go({ currency })} />
        </div>
        <Plot
          data={b}
          model={model}
          group={route.group}
          arm={route.arm}
          currency={route.currency}
          pick={(id) => go({ model: id, filter: 'all' })}
        />
      </section>
      <div className="reportNav">
        <strong>{labels[model.id]}</strong>
        <nav aria-label="In this benchmark">
          <a href="#strategies">Strategies</a>
          <a href="#records">Records</a>
          <a href="#stability">Stability</a>
          <a href="#protocol">Protocol</a>
        </nav>
      </div>
      <StrategyPanel {...shared} />
      <Records {...shared} />
      <StabilityPanel {...shared} />
      <Protocol data={b} />
      <footer className="benchFooter">
        <span>
          {thousands(b.first)} planned first runs · {thousands(b.repeats)} repeats
        </span>
        <a href={asset('LICENSE')}>MIT + NO CLAUDE</a>
        <a href="#comparison">Back to comparison ↑</a>
      </footer>
    </>
  )
}
function App() {
  const { value: b, ...state } = useBatch()
  const search = useSyncExternalStore(subscribe, () => location.search)
  const route = b && readRoute(b)
  const results = route && search ? areaLink('eval', route) : '#eval'
  return (
    <div className="benchPage">
      <a className="skip" href="#report">
        Skip to benchmark
      </a>
      <header className="mast">
        <div className="wrap nav">
          <a className="logo" href={asset('')}>
            <img src={asset('cube.svg')} alt="" />
            GeoAssert
          </a>
          <div className="benchBack">
            <a href={asset('#studio')}>Studio</a>
            <a href={asset(results)}>Model results</a>
            <a href={asset(route && search ? areaLink('benchmark', route) : '#benchmark')}>
              <ArrowLeft />
              Overview
            </a>
          </div>
        </div>
      </header>
      <main className="wrap" id="report">
        {b && route ? (
          <Dashboard batch={b} route={route} />
        ) : (
          <>
            <h1>Repair benchmark</h1>
            <State {...state} />
          </>
        )}
      </main>
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
