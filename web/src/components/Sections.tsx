import { useEffect, useRef, useState, type ReactNode, type CSSProperties, type PointerEvent } from 'react'
import { ArrowRight, ArrowUpRight, Check, Copy, MoveHorizontal, CornerUpLeft } from 'lucide-react'
import { asset, categories, fmt, repo, type Card } from '../data'
import { byRole, results } from '../presentation'
import { studioLink, navigate, type Position } from '../routes'
import { useVisible } from '../hooks/useStudioPlayer'
import type { Manifest } from '../types/manifest'
import type { ReplayCollection, StationCase } from '../types/presentation'
import type { TraceCase } from '../types/trace'
import { film } from '../types/release'

type Catalog = { group: ReplayCollection; manifest: Manifest }
function Inspect({
  group,
  entry,
  pos,
  children,
}: {
  group: ReplayCollection
  entry: StationCase
  pos?: Position
  children?: ReactNode
}) {
  const href = studioLink(group, entry, pos)
  return (
    <a
      className="textLink"
      href={location.pathname + href}
      onClick={(e) => {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return
        e.preventDefault()
        navigate(href)
      }}
    >
      {children ?? 'Inspect'} <ArrowRight />
    </a>
  )
}
function useDefectReveal(broken: boolean) {
  const box = useRef<HTMLDivElement>(null)
  const [split, adjust] = useState(() => (matchMedia('(prefers-reduced-motion: reduce)').matches ? 73 : 0))
  const stop = useRef<() => void>(() => {})
  const touched = useRef(false)
  function takeControl() {
    touched.current = true
    stop.current()
  }
  useEffect(() => {
    const element = box.current
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    if (!element || broken || touched.current || reduced.matches) return
    let ready = false,
      visible = false,
      finished = false
    let frame = 0,
      elapsed = 0,
      previous = 0
    function pause() {
      cancelAnimationFrame(frame)
      frame = 0
      previous = 0
    }
    // Count only time spent with this comparison on screen. Waiting for
    // both layers avoids sweeping across a partially decoded image.
    function tick(time: number) {
      frame = 0
      if (finished || !visible || document.hidden) return
      if (previous) elapsed += Math.min(time - previous, 80)
      previous = time
      const t = Math.min(1, Math.max(0, (elapsed - 430) / 2550))
      adjust(100 * t * t * (3 - 2 * t))
      if (t === 1) finish()
      else frame = requestAnimationFrame(tick)
    }
    function sync() {
      if (finished || !ready || !visible || document.hidden) pause()
      else if (!frame) frame = requestAnimationFrame(tick)
    }
    function preferStill() {
      finish()
      if (!touched.current) adjust(73)
    }
    // On phones, a sliver of the next card can already be on screen.
    // Wait until its inspection area is substantially in view.
    const threshold = 0.75
    const observer = new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting && entry.intersectionRatio >= threshold
        sync()
      },
      { threshold: [0, threshold] },
    )
    function finish() {
      if (finished) return
      finished = true
      pause()
      observer.disconnect()
      document.removeEventListener('visibilitychange', sync)
      reduced.removeEventListener('change', preferStill)
    }
    stop.current = finish
    observer.observe(element)
    document.addEventListener('visibilitychange', sync)
    reduced.addEventListener('change', preferStill)
    Promise.all([...element.querySelectorAll('img')].map((image) => image.decode()))
      .then(() => {
        ready = true
        sync()
      })
      .catch(() => {
        if (!finished) preferStill()
      })
    return finish
  }, [broken])
  return {
    box,
    split,
    takeControl,
    setSplit: (value: number) => {
      takeControl()
      adjust(value)
    },
  }
}
function Comparison({ entry, group, card }: { entry: StationCase; group: ReplayCollection; card: Card }) {
  const [broken, fail] = useState(false)
  const { box, split, takeControl, setSplit } = useDefectReveal(broken)
  // A vertical swipe may start anywhere on the image. Defer touch takeover
  // until the user either taps or moves horizontally.
  const touch = useRef<{ x: number; y: number; id: number; axis?: 'x' | 'y' } | undefined>(undefined)
  function startDrag(e: PointerEvent<HTMLInputElement>) {
    if (e.pointerType !== 'touch') {
      takeControl()
      return
    }
    if (!e.isPrimary) return
    e.preventDefault()
    touch.current = { x: e.clientX, y: e.clientY, id: e.pointerId }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function drag(e: PointerEvent<HTMLInputElement>, end = false) {
    const gesture = touch.current
    if (!gesture || gesture.id !== e.pointerId) return
    if (end) touch.current = undefined
    const dx = Math.abs(e.clientX - gesture.x),
      dy = Math.abs(e.clientY - gesture.y)
    if (!gesture.axis) {
      if (!end && Math.max(dx, dy) < 6) return
      gesture.axis = dy > dx && dy >= 6 ? 'y' : 'x'
    }
    if (gesture.axis === 'x') {
      const rect = e.currentTarget.getBoundingClientRect()
      setSplit(Math.min(100, Math.max(0, ((e.clientX - rect.left) * 100) / rect.width)))
    }
  }
  const gap = entry.gap!
  const tool = entry.role === 'cutters'
  const label = tool ? 'Intended cutters' : 'XZ section'
  return (
    <article>
      <div className="compareLabels">
        <span>R0 · {label}</span>
        <span>Solid</span>
      </div>
      <div className="compare" ref={box} style={{ '--reveal': split + '%' } as CSSProperties}>
        {broken ? (
          <p className="emptyView">Comparison unavailable. Inspect the measured record below.</p>
        ) : (
          <>
            <img
              src={asset(gap.before_url)}
              alt={card.title + ' before inspection'}
              loading="eager"
              width="960"
              height="600"
              onError={() => fail(true)}
            />
            <img
              src={asset(gap.after_url)}
              className="inspectionLayer"
              alt={
                tool ? 'Six amber tools stand above the ring.' : 'Stock in both lug exits is shown in orange.'
              }
              loading="eager"
              width="960"
              height="600"
              onError={() => fail(true)}
            />
            <span hidden={split === 0 || split === 100} className="splitLine" aria-hidden="true" />
            <MoveHorizontal className="splitHandle" aria-hidden="true" />
            <input
              type="range"
              min={0}
              max={100}
              step="any"
              value={split}
              aria-label={card.title + ' inspection reveal'}
              aria-valuetext={Math.round(split) + ' percent ' + label}
              onPointerDown={startDrag}
              onPointerMove={(e) => drag(e)}
              onPointerUp={(e) => drag(e, true)}
              onPointerCancel={() => {
                touch.current = undefined
              }}
              onFocus={() => {
                if (!touch.current) takeControl()
              }}
              onKeyDown={takeControl}
              onChange={(e) => {
                // A cancelled touch pan can still end with a native change
                // event for the animation's current value. Only accept input.
                if (!touch.current && e.nativeEvent.type === 'input') setSplit(+e.target.value)
              }}
            />
          </>
        )}
      </div>
      <div className="compareOptions">
        <button
          className="outline"
          disabled={broken}
          onPointerDown={takeControl}
          onFocus={takeControl}
          onClick={() => setSplit(split === 100 ? 0 : 100)}
        >
          {split === 100 ? 'Show solid' : 'Reveal ' + (tool ? 'cutters' : 'section')}
        </button>
        <Inspect group={group} entry={entry}>
          Inspect {tool ? 'impeller' : 'bracket'}
        </Inspect>
      </div>
      <h3>{tool ? 'The cut missed the ring.' : 'The pin cannot pass.'}</h3>
      <p>{card.finding}</p>
    </article>
  )
}
export function Gap({ group, manifest }: Catalog) {
  return (
    <div className="gapGrid">
      {(['cutters', 'pin'] as const).map((role) => {
        const entry = byRole(group, role)
        return (
          <Comparison
            key={role}
            entry={entry}
            group={group}
            card={manifest.cases.find((c) => c.id === entry.case_id)!}
          />
        )
      })}
    </div>
  )
}
export function Pipeline({ t, group }: { t: TraceCase; group: ReplayCollection }) {
  const [active, set] = useState(0),
    [manual, freeze] = useState(false)
  const [ref, visible] = useVisible<HTMLDivElement>('-12% 0px')
  useEffect(() => {
    if (!visible || manual || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const id = setInterval(() => {
      if (!document.hidden) set((i) => (i + 1) % 4)
    }, 5500)
    return () => clearInterval(id)
  }, [visible, manual])
  const entry = byRole(group, 'port')
  const r = t.rounds[film.initial],
    accepted = t.rounds[film.selected]
  const c = t.contract_assertions.find((c) => c.id === entry.station.check_id)!
  const mapped = results(r).find((a) => a.check_id === entry.station.operation_check)!
  const step = r.steps.findIndex((s) => s.index === mapped.implicated_step)
  const stages = [
    {
      title: 'Lock requirements',
      text: 'Freeze geometric assertions before editing so every patch faces the same test.',
      excerpt: '@assert ' + c.scope + ' ' + c.raw,
    },
    {
      title: 'Map operations',
      text: 'Split fluent CadQuery chains into AST-anchored prefixes to locate the offending call.',
      excerpt:
        'Step ' +
        mapped.implicated_step +
        '   ' +
        r.steps[step].step_source +
        '\n' +
        fmt(mapped.measured as number) +
        ' ' +
        c.unit +
        ' before cross-drilling',
    },
    {
      title: 'Measure geometry',
      text: 'Execute the full program in OCCT and intersect probes against the actual B-Rep solid.',
      excerpt:
        'R' +
        film.initial +
        '   ' +
        c.id +
        '   ' +
        c.requirement +
        '\n' +
        fmt(film.before) +
        ' ' +
        film.unit +
        ' remaining',
    },
    {
      title: 'Select or retry',
      text: 'Reject regressions, branch the next edit from the retained round, and verify convergence.',
      excerpt:
        film.patch.join('\n') +
        '\nR' +
        film.selected +
        '   ' +
        accepted.verdict +
        '   ' +
        film.passed +
        '/' +
        film.required +
        ' required',
    },
  ]
  const position: Position = {
    round: active === 3 ? film.selected : film.initial,
    step: active === 1 ? step : -1,
    check: active === 1 ? mapped.check_id : c.id,
    tab: active === 3 ? 'Diff' : 'Source',
  }
  return (
    <div className="pipeline" ref={ref} onFocus={() => freeze(true)}>
      <div className="stages" role="group" aria-label="Verification stages">
        {stages.map((v, i) => (
          <button
            key={v.title}
            aria-pressed={active === i}
            onClick={() => {
              freeze(true)
              set(i)
            }}
          >
            <span>{i + 1}</span>
            {v.title}
            {i < 3 && <ArrowRight />}
          </button>
        ))}
      </div>
      <div className="stageBody">
        <div>
          <h3>{stages[active].title}</h3>
          <p>{stages[active].text}</p>
          <Inspect group={group} entry={entry} pos={position}>
            {['Inspect contract', 'Inspect operation', 'Inspect reading', 'Inspect diff'][active]}
          </Inspect>
        </div>
        <div className="excerpt">
          <pre>{stages[active].excerpt}</pre>
          <div className="lineage" aria-label="Retry from retained parent">
            <span>R{film.initial} retained</span>
            <ArrowRight />
            <span className="fault">R{film.rejected} rejected</span>
            <span className="branch">
              <CornerUpLeft /> R{film.selected} from R{film.parent}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
function Still({ src, alt }: { src: string; alt: string }) {
  const [ok, set] = useState(true)
  return ok ? (
    <img src={asset(src)} loading="lazy" width="960" height="600" onError={() => set(false)} alt={alt} />
  ) : (
    <div className="noStill">Image unavailable</div>
  )
}
export function Gallery({ group, manifest }: Catalog) {
  const [filter, choose] = useState('all')
  return (
    <>
      <div className="galleryTools">
        <label>
          Failure type{' '}
          <select onChange={(e) => choose(e.target.value)} value={filter}>
            <option value="all">All six parts</option>
            {manifest.cases.map((c) => (
              <option key={c.category} value={c.category}>
                {categories[c.category]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="galleryGrid">
        {manifest.cases
          .filter((c) => filter === 'all' || filter === c.category)
          .map((card) => {
            const e = group.cases.find((t) => t.case_id === card.id)!
            const diag = e.stills[0].diagnostic_step !== null
            const before = e.sections.find((s) => s.round === 0)?.image_url ?? card.poster_url
            const after = e.sections.find((s) => s.round === card.selected_round)?.image_url ?? card.after_url
            return (
              <article key={card.id}>
                <div className="pair">
                  <figure>
                    <Still
                      src={before}
                      alt={card.title + ' · ' + (diag ? 'diagnostic prefix' : 'initial body')}
                    />
                    <figcaption>
                      R0 · {card.before.passed} / {card.before.required} passed
                    </figcaption>
                  </figure>
                  <ArrowRight />
                  <figure>
                    <Still src={after} alt={card.title + ' · selected body'} />
                    <figcaption>
                      R{card.selected_round} · {card.after.passed} / {card.after.required} passed
                    </figcaption>
                  </figure>
                </div>
                <h3>{card.title}</h3>
                {diag && <strong className="caution">OCCT error · R0 prefix shown</strong>}
                <p>{card.finding}</p>
                <Inspect group={group} entry={e}>
                  Inspect {card.title.toLowerCase()}
                </Inspect>
              </article>
            )
          })}
      </div>
    </>
  )
}

const commands = [
  ['Install', 'python -m pip install "geoassert-0.3.0-py3-none-any.whl[studio]"'],
  ['Python', 'from geoassert.agent import mock_run\n\ntrace = mock_run()\nprint(trace["summary"])'],
  [
    'CLI replay',
    'geoassert run --provider mock --out results/plate\ngeoassert trace results/plate/trace.json',
  ],
  ['Local Studio', 'geoassert studio --enable-mock'],
]
export function Quickstart() {
  const [tab, select] = useState(0),
    [status, set] = useState('Copy')
  return (
    <section className="wrap quickstart" id="quickstart">
      <h2>Run GeoAssert locally.</h2>
      <div className="safeguards">
        {[
          ['Locked checks', 'Required checks stay fixed.'],
          ['Worker limits', 'Workers cap time and memory.'],
          ['Retry ancestry', 'Trace each edit to its parent.'],
          ['Replay files', 'Inspect code and solids offline.'],
        ].map(([title, copy]) => (
          <div key={title}>
            <h3>{title}</h3>
            <p>{copy}</p>
          </div>
        ))}
      </div>
      <div className="quick">
        <div>
          <p>Requires Python 3.11. Offline replays and local mock run with zero API keys.</p>
          <a className="textLink" href={asset('protocol.html#install')}>
            Reproduction guide <ArrowUpRight />
          </a>
        </div>
        <div className="commands">
          <div className="tabBar" role="group" aria-label="Quickstart examples">
            {commands.map(([label], i) => (
              <button
                key={label}
                aria-pressed={i === tab}
                onClick={() => {
                  select(i)
                  set('Copy')
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <pre>{commands[tab][1]}</pre>
          <button
            className="outline"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(commands[tab][1])
                set('Copied')
              } catch {
                set('Select text to copy')
              }
            }}
          >
            {status === 'Copied' ? <Check /> : <Copy />}
            <span aria-live="polite">{status}</span>
          </button>
        </div>
      </div>
      <footer>
        <a href="#home" className="logo">
          <img src={asset('cube.svg')} alt="" />
          GeoAssert
        </a>
        <a href={repo}>
          Source <ArrowUpRight />
        </a>
        <a href={repo + '/blob/main/docs/reproduction.md'}>Reproduction</a>
        <a href={asset('LICENSE')}>License · MITNC-1.0</a>
        <a href={asset('THIRD_PARTY_NOTICES.txt')}>Third-party notices</a>
      </footer>
    </section>
  )
}
