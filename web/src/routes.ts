import type { PresentationIndex, ReplayCollection, StationCase } from './types/presentation'
import type { TraceCase } from './types/trace'
import { byRole, collection, requireData, results, sources, type CollectionId } from './presentation'

export type Tab = 'Source' | 'Diff' | 'Rationale'
export type Position = { round: number; step: number; check: string; tab: Tab }
export type Intent = { group: ReplayCollection; entry: StationCase; query: URLSearchParams }
const number = (v: string | null, fallback: number) => {
  if (v === null) return fallback
  requireData(/^(0|[1-9]\d*)$/.test(v) && Number.isSafeInteger(+v), 'Invalid round or step number')
  return +v
}

export function parseLink(url: URL, index: PresentationIndex): Intent {
  const search = url.searchParams
  const [anchor, raw, ...extra] = url.hash.split('?')
  const q = new URLSearchParams(anchor === '#studio' ? raw : '')
  requireData(
    !extra.length &&
      [...q.keys()].every(
        (k) => ['case', 'collection', 's', 'r', 'check', 'tab'].includes(k) && q.getAll(k).length === 1,
      ),
    'Invalid Studio parameters',
  )
  const known = q.get('collection') ?? search.get('collection')
  const legacy = search.get('scripted'),
    id = q.get('case')
  requireData(
    search.getAll('scripted').length <= 1 &&
      search.getAll('collection').length <= 1 &&
      !(q.has('collection') && search.has('collection')) &&
      (legacy === null || legacy === '0' || legacy === '1') &&
      !(legacy !== null && known !== null),
    'Conflicting replay sources',
  )
  const old = id && collection(index, 'recorded').cases.some((c) => c.case_id === id)
  const key =
    known ?? (legacy === '1' ? 'scripted' : legacy === '0' || old ? 'recorded' : index.default_collection)
  requireData(Object.hasOwn(sources, key), 'Unknown replay collection')
  const group = collection(index, key as CollectionId)
  const entry = id === null ? byRole(group, 'port') : group.cases.find((e) => e.case_id === id)
  requireData(entry, 'Case not found in this collection')
  return { group, entry, query: q }
}
export function destination(t: TraceCase, e: StationCase, q: URLSearchParams): Position {
  const ri = number(q.get('r'), 0),
    round = t.rounds[ri]
  requireData(round, 'This round is unavailable')
  const tab = q.get('tab') ?? 'Source'
  requireData(['Source', 'Repair', 'Diff', 'Rationale'].includes(tab), 'Unknown evidence tab')
  const diagnostic = !['r', 's', 'check', 'tab'].some((k) => q.has(k))
  const check = diagnostic ? e.station.check_id : (q.get('check') ?? '')
  const hit = results(round).find((c) => c.check_id === check)
  requireData(!check || hit, 'Unknown check in this round')
  // Public links use a zero-based position, not the AST index. Both the old
  // length sentinel and -1 denote the complete, independently executed program.
  const mapped =
    hit?.implicated_step === undefined ? -1 : round.steps.findIndex((s) => s.index === hit.implicated_step)
  requireData(hit?.implicated_step === undefined || mapped >= 0, 'Missing mapped operation')
  const raw = q.get('s')
  const position = raw === '-1' ? -1 : number(raw, mapped)
  requireData(position <= round.steps.length, 'Unknown modeling step')
  const step = position === round.steps.length ? -1 : position
  requireData(!hit || mapped === step, 'The check is outside this step')
  return { round: ri, step, check, tab: tab === 'Repair' ? 'Rationale' : (tab as Tab) }
}

export function studioLink(group: ReplayCollection, e: StationCase, pos?: Position) {
  const q = new URLSearchParams({ collection: group.collection_id, case: e.case_id })
  if (pos) {
    q.set('r', String(pos.round))
    q.set('s', String(pos.step))
    q.set('check', pos.check)
    q.set('tab', pos.tab)
  }
  return '#studio?' + q.toString()
}

export function onLocationChange(fn: () => void) {
  for (const event of ['hashchange', 'popstate', 'studio-route']) window.addEventListener(event, fn)
  return () => {
    for (const event of ['hashchange', 'popstate', 'studio-route']) window.removeEventListener(event, fn)
  }
}
export function navigate(link: string, replace = false, scroll = true) {
  const url = new URL(location.href)
  url.searchParams.delete('scripted')
  url.searchParams.delete('collection')
  url.hash = link
  if (replace) history.replaceState(null, '', url)
  else if (url.href !== location.href) history.pushState(null, '', url)
  window.dispatchEvent(new Event('studio-route'))
  if (scroll) {
    if (link.startsWith('#studio')) window.dispatchEvent(new Event('studio-inspect'))
    const target = document.getElementById(link.slice(1).split('?')[0])
    target?.scrollIntoView({ behavior: 'instant' })
    target?.focus({ preventScroll: true })
  }
}
