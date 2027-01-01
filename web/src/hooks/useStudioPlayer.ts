import {
  useState,
  useEffect,
  useRef,
  useMemo,
  useLayoutEffect,
  useSyncExternalStore,
  type KeyboardEvent,
} from 'react'
import { getManifest, getTrace, type Card } from '../data'
import { collection, byRole, results, type CollectionId } from '../presentation'
import {
  parseLink,
  destination,
  studioLink,
  navigate,
  onLocationChange,
  type Position,
  type Intent,
} from '../routes'
import type { TraceCase, AssertionResultTrace } from '../types/trace'
import type { PresentationIndex } from '../types/presentation'
import type { Manifest } from '../types/manifest'

export type Layers = {
  mode: 'Solid' | 'Wire' | 'X-ray'
  box: boolean
  plane: boolean
  ghost: 'off' | 'R0' | 'Parent'
  tool: boolean
  section: boolean
  reset: number
}
export const defaults: Layers = {
  mode: 'Solid',
  box: false,
  plane: false,
  ghost: 'off',
  tool: false,
  section: false,
  reset: 0,
}

export function useVisible<T extends HTMLElement>(margin = '120px') {
  const ref = useRef<T>(null)
  const [visible, set] = useState(false)
  useEffect(() => {
    const observer = new IntersectionObserver(([e]) => set(e.isIntersecting), { rootMargin: margin })
    if (ref.current) observer.observe(ref.current)
    return () => observer.disconnect()
  }, [margin])
  return [ref, visible] as const
}

const empty: Position = { round: 0, step: -1, check: '', tab: 'Source' }
type State = { key: string; trace: TraceCase; manifest: Manifest; card: Card }
const href = () => location.href
export function useStudioPlayer(
  index: PresentationIndex,
  live: TraceCase | undefined,
  clearLive: () => void,
  visible: boolean,
) {
  const url = useSyncExternalStore(onLocationChange, href)
  const [state, loaded] = useState<State>()
  const [retry, refresh] = useState(0)
  const [fault, failed] = useState<{ key: string; message: string }>()
  const [livePos, moveLive] = useState(empty)
  const [playing, play] = useState(false),
    [speed, rate] = useState(1)
  const [inspection, recenter] = useState(0)
  const [view, pick] = useState({ subject: '', scope: '', inspection: 0, layers: defaults })
  const [linkIssue, route] = useMemo<[string, Intent?]>(() => {
    try {
      return ['', parseLink(new URL(url), index)]
    } catch (e) {
      return [(e as Error).message]
    }
  }, [url, index])
  const key = route ? route.group.collection_id + '/' + route.entry.case_id : ''
  const activeLive = live && new URL(url).hash === '#studio' ? live : undefined
  useEffect(() => {
    if (live && !activeLive) clearLive()
  }, [live, activeLive])
  useEffect(() => {
    if (!activeLive) return
    moveLive({ ...empty, round: activeLive.summary.selected_round ?? 0 })
  }, [activeLive])
  useEffect(() => {
    if (!route || activeLive) return
    const ctrl = new AbortController()
    const { group, entry } = route
    failed(undefined)
    getManifest(group, ctrl.signal)
      .then(async (manifest) => {
        const card = manifest.cases.find((c) => c.id === entry.case_id)
        if (!card) throw Error('Case unavailable in manifest')
        const trace = await getTrace(index, group, entry, card, ctrl.signal)
        if (!ctrl.signal.aborted) loaded({ key, trace, manifest, card })
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) failed({ key, message: err.message })
      })
    return () => ctrl.abort()
  }, [key, retry, index, activeLive])
  const valid = state?.key === key ? state : undefined
  const current = activeLive ?? valid?.trace
  const entry = activeLive ? undefined : route?.entry
  let pos = empty,
    problem = activeLive ? '' : linkIssue || (fault?.key === key ? fault.message : '')
  if (activeLive) pos = livePos
  else if (current && route) {
    try {
      pos = destination(current, route.entry, route.query)
    } catch (err) {
      problem = (err as Error).message
    }
  }
  const ri = pos.round,
    round = problem ? undefined : current?.rounds[ri]
  const si = pos.step === -1 ? (round?.steps.length ?? 0) : pos.step
  const active = round ? results(round).find((a) => a.check_id === pos.check) : undefined
  const terminal = !!round && si === round.steps.length
  const station = entry?.station
  const registered = terminal ? entry?.sections.find((s) => s.round === ri) : undefined
  const fingerprint = key + '@' + (current?.run_id ?? '')
  const scope = [fingerprint, ri, si, pos.check, inspection].join('/')
  const changed = view.subject !== fingerprint || view.inspection !== inspection
  const match = station?.check_id === pos.check
  // Derive the correct view before rendering even the first fallback still.
  const layers: Layers =
    view.scope === scope
      ? view.layers
      : {
          ...(changed ? defaults : view.layers),
          reset: changed ? view.layers.reset + 1 : view.layers.reset,
          ghost: terminal && ri > 0 && !changed ? view.layers.ghost : 'off',
          section: !!(registered && match),
          plane: !!(match && station?.layer === 'plane'),
          tool: !!(match && station?.layer === 'tool' && round?.steps[si]?.tool_url),
        }
  function layer(next: Layers) {
    pick({ subject: fingerprint, scope, inspection, layers: next })
  }
  useLayoutEffect(() => {
    if (view.scope !== scope) layer(layers)
  }, [scope])
  useEffect(() => {
    const reset = () => {
      recenter((g) => g + 1)
      play(false)
    }
    window.addEventListener('studio-inspect', reset)
    return () => window.removeEventListener('studio-inspect', reset)
  }, [])
  useEffect(() => {
    play(false)
  }, [key, activeLive])
  useEffect(() => {
    const cancel = () => play(false)
    window.addEventListener('popstate', cancel)
    return () => window.removeEventListener('popstate', cancel)
  }, [])

  function change(next: Position, replace = false) {
    if (activeLive) moveLive(next)
    else if (route) navigate(studioLink(route.group, route.entry, next), replace, false)
  }
  function update(next: Partial<Position>, replace = false) {
    play(false)
    change({ ...pos, ...next }, replace)
  }
  function open(id: CollectionId, caseId?: string) {
    play(false)
    clearLive()
    const group = collection(index, id)
    const same = entry && group.cases.find((c) => c.case_id === entry.case_id)
    const next = caseId ? group.cases.find((c) => c.case_id === caseId) : (same ?? byRole(group, 'port'))
    if (next) navigate(studioLink(group, next), false, false)
  }
  function inspect(c: AssertionResultTrace) {
    if (!round) return
    const step = round.steps.findIndex((s) => s.index === c.implicated_step)
    update({ step, check: c.check_id, tab: 'Source' })
  }
  function jumpRound(i: number, tab = pos.tab) {
    const next = current?.rounds[i]
    if (!next) return
    const check = station && results(next).find((c) => c.check_id === station.check_id)
    const step =
      check?.implicated_step && i === 0 ? next.steps.findIndex((s) => s.index === check.implicated_step) : -1
    update({
      round: i,
      step,
      check: check && (!check.implicated_step || step >= 0) ? check.check_id : '',
      tab,
    })
  }
  function scrub(step: number) {
    if (round) update({ step: step === round.steps.length ? -1 : step, check: '', tab: 'Source' }, true)
  }
  function advance(direction: number, auto = false) {
    if (!round || !current) return
    if (!auto) play(false)
    const step = si + direction
    if (step > round.steps.length) {
      if (ri === current.rounds.length - 1) {
        play(false)
        return
      }
      change({ ...empty, round: ri + 1, step: 0 }, true)
    } else if (step < 0) {
      if (ri > 0) change({ ...empty, round: ri - 1 }, true)
    } else change({ ...empty, round: ri, step: step === round.steps.length ? -1 : step }, true)
  }
  function toggle() {
    if (!round || !current) return
    if (!playing && terminal && ri === current.rounds.length - 1) change({ ...empty, step: 0 }, true)
    play(!playing)
  }
  function keyboard(e: KeyboardEvent) {
    if (
      e.altKey ||
      e.ctrlKey ||
      e.metaKey ||
      document.querySelector('dialog[open]') ||
      (e.target as HTMLElement).closest('input,textarea,select,button,a,summary,[contenteditable],.code')
    )
      return
    if (e.code === 'Space') {
      e.preventDefault()
      toggle()
    }
    if (['ArrowLeft', 'ArrowRight'].includes(e.code)) {
      e.preventDefault()
      advance(e.code === 'ArrowLeft' ? -1 : 1)
    }
  }
  useEffect(() => {
    if (!playing || !visible || !round) return
    const clock = window.setTimeout(() => advance(1, true), 1750 / speed)
    return () => window.clearTimeout(clock)
  }, [playing, speed, visible, ri, si, round])
  function recover() {
    loaded(undefined)
    failed(undefined)
    refresh((n) => n + 1)
    if (linkIssue || (problem && current)) open(index.default_collection)
  }
  return {
    current,
    ri,
    si,
    round,
    pos,
    active,
    entry,
    group: route?.group,
    manifest: valid?.manifest,
    card: valid?.card,
    registered,
    terminal,
    live: activeLive,
    playing,
    speed,
    layers,
    layer,
    rate,
    play,
    open,
    update,
    inspect,
    jumpRound,
    advance,
    scrub,
    toggle,
    keyboard,
    problem,
    recover,
    visible,
    index,
  }
}
export type Player = ReturnType<typeof useStudioPlayer>
