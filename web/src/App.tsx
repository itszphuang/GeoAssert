import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { ArrowUpRight, Menu, X, TerminalSquare } from 'lucide-react'
import type { TraceCase } from './types/trace'
import type { Manifest } from './types/manifest'
import type { PresentationIndex } from './types/presentation'
import { asset, repo, getIndex, getManifest, getTrace } from './data'
import { byRole, collection } from './presentation'
import { onLocationChange, navigate } from './routes'
import { Hero } from './components/Hero'
import { State, useBatch } from './benchmark/shared'
import { reportLink, resultsLink, useHomeSelection } from './benchmark/home'
import { useEntrance } from './hooks/useEntrance'
import { Gap, Pipeline, Gallery, Quickstart } from './components/Sections'
import { useVisible } from './hooks/useStudioPlayer'

import Studio from './components/InteractiveStudio'
import { loadScene } from './components/viewer3d/CadViewport'
const Comparison = lazy(() => import('./benchmark/Comparison'))
const ModelResults = lazy(() => import('./benchmark/ModelResults'))
const Historical = lazy(() => import('./components/Results'))
const Local = __LOCAL__ ? lazy(() => import('./components/LiveRunDrawer')) : null
const nav = [
  ['overview', 'Gap'],
  ['pipeline', 'Pipeline'],
  ['studio', 'Studio'],
  ['gallery', 'Gallery'],
  ['benchmark', 'Results'],
]
const anchor = () => location.hash.split('?')[0]
const studioHash = () => location.hash.startsWith('#studio')
const historicalHash = () => location.hash === '#eval?batch=paired-2.1'

function Header({
  launch,
  prepareResults,
  results,
}: {
  launch: () => void
  prepareResults: () => void
  results: string
}) {
  const [menu, expand] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (menu) document.querySelector<HTMLAnchorElement>('#navLinks a')?.focus({ preventScroll: true })
  }, [menu])
  return (
    <header
      className="mast"
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          expand(false)
          trigger.current?.focus()
        }
      }}
    >
      <div className="wrap nav">
        <a className="logo" href="#home" onClick={() => expand(false)}>
          <img src={asset('cube.svg')} alt="" />
          GeoAssert
        </a>
        <nav id="navLinks" aria-label="Main" className={menu ? 'expanded' : ''}>
          {nav.map(([id, label]) => (
            <a
              key={id}
              href={id === 'benchmark' ? results : '#' + id}
              onPointerEnter={id === 'benchmark' ? prepareResults : undefined}
              onFocus={id === 'benchmark' ? prepareResults : undefined}
              onClick={() => expand(false)}
            >
              {label}
            </a>
          ))}
          {Local && (
            <a href={repo} className="menuRepo">
              GitHub <ArrowUpRight />
            </a>
          )}
        </nav>
        <div className="navActions">
          {Local && (
            <button
              className="localTrigger"
              onClick={() => {
                expand(false)
                launch()
              }}
            >
              <TerminalSquare />
              Local Studio
            </button>
          )}
          <a href={repo} className="github">
            GitHub <ArrowUpRight />
          </a>
          <button
            ref={trigger}
            className="menu"
            aria-expanded={menu}
            aria-controls="navLinks"
            onClick={() => expand(!menu)}
          >
            {menu ? <X /> : <Menu />} Menu
          </button>
        </div>
      </div>
    </header>
  )
}

function useReveal(id: string) {
  // A technical entry can place the next section just inside a tall viewport.
  // Wait for the reader to reach it before requesting all twelve previews.
  const margin =
    id === 'overview' || id === 'eval' || id === 'benchmark'
      ? '360px 0px'
      : id === 'studio'
        ? '110px 0px'
        : id === 'gallery'
          ? '-12px 0px -' + Math.floor(innerHeight * 0.27) + 'px'
          : '-32px 0px'
  const [ref, visible] = useVisible<HTMLElement>(margin)
  const hash = useSyncExternalStore(onLocationChange, anchor)
  const [entered, enter] = useState(false)
  const active = visible || hash === '#' + id
  useEffect(() => {
    if (active) enter(true)
  }, [active])
  return { ref, visible, show: active || entered }
}
function goTo(id: string) {
  if (id && /^#[a-z]+$/.test(id))
    document.getElementById(id.slice(1))?.scrollIntoView({ behavior: 'instant' })
}
function Unavailable({ reason, retry }: { reason: string; retry: () => void }) {
  return (
    <div className="unavailable" role="alert">
      <strong>Evidence unavailable</strong>
      <p>{reason}</p>
      <button className="outline" onClick={retry}>
        Retry loading evidence
      </button>
    </div>
  )
}

export default function App() {
  useEntrance()
  const choice = useHomeSelection()
  const [index, set] = useState<PresentationIndex>(),
    [manifest, cards] = useState<Manifest>(),
    [t, feature] = useState<TraceCase>()
  const [problem, issue] = useState(''),
    [pipelineProblem, problemAt] = useState('')
  const [attempt, reload] = useState(0)
  const [prepareResults, setPrepareResults] = useState(false)
  const [drawer, launch] = useState<boolean | null>(null),
    [live, local] = useState<TraceCase>()
  const pipeline = useReveal('pipeline'),
    gap = useReveal('overview'),
    studio = useReveal('studio'),
    gallery = useReveal('gallery'),
    comparison = useReveal('benchmark'),
    evaluation = useReveal('eval')
  const direct = useSyncExternalStore(onLocationChange, studioHash)
  const historical = useSyncExternalStore(onLocationChange, historicalHash)
  const showResults = prepareResults || comparison.show || evaluation.show
  const { value: batch, ...batchState } = useBatch(showResults)
  useEffect(() => {
    if (direct || studio.show) void loadScene().catch(() => {})
  }, [direct, studio.show])
  const hash = useSyncExternalStore(onLocationChange, anchor)
  const group = index && collection(index, index.default_collection)
  const retry = () => {
    issue('')
    problemAt('')
    set(undefined)
    cards(undefined)
    feature(undefined)
    reload((n) => n + 1)
  }
  useLayoutEffect(() => {
    if ((hash === '#eval' || hash === '#benchmark') && document.activeElement?.closest(hash)) return
    goTo(hash)
  }, [hash])
  useEffect(() => {
    const ctrl = new AbortController()
    getIndex(ctrl.signal)
      .then((i) => {
        if (ctrl.signal.aborted) return
        set(i)
        return getManifest(collection(i, i.default_collection), ctrl.signal).then((m) => {
          if (!ctrl.signal.aborted) cards(m)
        })
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) issue(err.message)
      })
    return () => ctrl.abort()
  }, [attempt])
  useEffect(() => {
    if (!index || !manifest || !group || !pipeline.show) return
    const ctrl = new AbortController()
    const entry = byRole(group, 'port'),
      card = manifest.cases.find((c) => c.id === entry.case_id)!
    getTrace(index, group, entry, card, ctrl.signal)
      .then((x) => {
        if (!ctrl.signal.aborted) feature(x)
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) problemAt(err.message)
      })
    return () => ctrl.abort()
  }, [manifest, index, pipeline.show])
  useLayoutEffect(() => {
    if (hash && hash !== '#home') goTo(hash)
  }, [manifest, t, index])
  const fallback = problem ? (
    <Unavailable reason={problem} retry={retry} />
  ) : (
    <p className="waiting">Loading replay records…</p>
  )
  return (
    <div id="home">
      <a className="skip" href="#studio">
        Skip to Studio
      </a>
      <Header
        launch={() => launch(true)}
        prepareResults={() => setPrepareResults(true)}
        results={resultsLink(choice)}
      />
      <main>
        <Hero report={reportLink(choice)} />
        <section id="overview" className="wrap section" ref={gap.ref}>
          <h2>Two mistakes that still run.</h2>
          <p className="lede">Drag at any time to compare the solid with its hidden defect.</p>
          {manifest && group && gap.show ? <Gap group={group} manifest={manifest} /> : fallback}
        </section>
        <section id="pipeline" className="band section" ref={pipeline.ref}>
          <div className="wrap">
            <h2>How GeoAssert checks a repair.</h2>
            {t && group ? (
              <Pipeline group={group} t={t} />
            ) : pipelineProblem ? (
              <Unavailable reason={pipelineProblem} retry={retry} />
            ) : (
              fallback
            )}
          </div>
        </section>
        <section id="studio" tabIndex={-1} className="studio section" ref={studio.ref}>
          <div className="wide">
            <h2>Verification Studio</h2>
            {index && (studio.show || direct || live) ? (
              <Studio index={index} live={live} visible={studio.visible} clearLive={() => local(undefined)} />
            ) : (
              fallback
            )}
          </div>
        </section>
        <section id="gallery" className="wrap section" ref={gallery.ref}>
          <h2>Six parts, six repairs.</h2>
          {manifest && group && gallery.show ? <Gallery group={group} manifest={manifest} /> : fallback}
        </section>
        <section
          id="benchmark"
          className="wrap section"
          ref={comparison.ref}
          tabIndex={-1}
          aria-label="Model comparison"
        >
          <Suspense fallback={<h2>Repair benchmark</h2>}>
            {batch ? (
              <Comparison batch={batch} choice={choice} />
            ) : (
              <>
                <h2>Repair benchmark</h2>
                {showResults && <State {...batchState} />}
              </>
            )}
          </Suspense>
        </section>
        <section
          id="eval"
          className="section band"
          ref={evaluation.ref}
          tabIndex={-1}
          aria-label="Model details"
        >
          <div className="wrap">
            <Suspense fallback={<h2>Model results</h2>}>
              {historical ? (
                <Historical />
              ) : batch ? (
                <ModelResults batch={batch} choice={choice} visible={evaluation.show} />
              ) : (
                <>
                  <h2>Model results</h2>
                  {evaluation.show && <State {...batchState} />}
                </>
              )}
            </Suspense>
          </div>
        </section>
        <Quickstart />
      </main>
      {Local && drawer !== null && (
        <Suspense>
          <Local
            show={drawer}
            close={() => launch(false)}
            load={(trace) => {
              local(trace)
              navigate('#studio')
            }}
          />
        </Suspense>
      )}
    </div>
  )
}
