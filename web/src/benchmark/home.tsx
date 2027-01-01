import { useEffect, useMemo, useRef, useSyncExternalStore, type MouseEvent } from 'react'
import type { Benchmark, ModelRow } from '../types/benchmark'
import { asset } from '../data'
import { navigate, onLocationChange } from '../routes'
import { groupIds, groups, type Group, type Money } from './validation'
import { labels } from './shared'
import './home.css'

type Area = 'benchmark' | 'eval'
type Choice = { model?: ModelRow['id']; group: Group; currency: Money }
export type HomeResults = { batch: Benchmark; choice: Choice }
// The initial homepage panel is a preview, not a model selection for the report.
export const defaultHomeModel = 'gpt-6.2-sol'
const initial: Choice = { group: 'complex', currency: 'USD' }
const modelIds = Object.keys(labels) as ModelRow['id'][]
const snapshot = () => location.hash

// The overview, detail panel and outbound report all use the same URL state.
export function useHomeSelection() {
  const hash = useSyncExternalStore(onLocationChange, snapshot)
  const last = useRef(initial)
  const choice = useMemo<Choice>(() => {
    const [key, query] = hash.split('?')
    if (key !== '#eval' && key !== '#benchmark') return last.current
    const q = new URLSearchParams(query)
    return {
      model: modelIds.find((id) => id === q.get('model')),
      group: groupIds.find((id) => id === q.get('group')) ?? initial.group,
      currency: q.get('currency') === 'CNY' ? 'CNY' : 'USD',
    }
  }, [hash])
  useEffect(() => {
    last.current = choice
  }, [choice])
  return choice
}
export function areaLink(area: Area, { model, group, currency }: Choice) {
  const q = new URLSearchParams()
  if (model) q.set('model', model)
  q.set('group', group)
  if (currency !== 'USD') q.set('currency', currency)
  return '#' + area + '?' + q
}
export function resultsLink(choice: Choice) {
  return !choice.model && choice.group === initial.group && choice.currency === initial.currency
    ? '#benchmark'
    : areaLink('benchmark', choice)
}
export function reportLink({ model, group, currency }: Choice) {
  const q = new URLSearchParams({ group, arm: 'C', currency })
  if (model) q.set('model', model)
  return asset('benchmark.html') + '?' + q
}
export function change(area: Area, choice: Choice) {
  navigate(areaLink(area, choice), false, false)
}
// Retain native modifier-click / copy-link behavior. Focus the destination
// before the route change, so the general deep-link handler won't jump twice.
export function follow(event: MouseEvent<HTMLAnchorElement>, area: Area, choice: Choice) {
  if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  const target = document.getElementById(area)
  target?.focus({ preventScroll: true })
  change(area, choice)
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  target?.scrollIntoView({ behavior: reduced ? 'instant' : 'smooth', block: 'start' })
}
export function GroupPicker({ batch, choice, area }: HomeResults & { area: Area }) {
  return (
    <select
      aria-label={area === 'benchmark' ? 'Comparison group' : 'Task group'}
      value={choice.group}
      title={groups[choice.group]}
      onChange={(e) => change(area, { ...choice, group: e.target.value as Group })}
    >
      {groupIds.map((g) => (
        <option key={g} value={g}>
          {g === 'dependencies' ? 'Dependencies' : groups[g]} · {batch.models[0].groups[g].arms.C.planned}
        </option>
      ))}
    </select>
  )
}
