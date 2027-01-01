// Negative fixtures stay in memory. No checked-in replay is modified.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { checkRegistry, shared } from './registry.mjs'
import valid from '../src/types/presentation.validator.js'

const json = async (name) => JSON.parse(await readFile('public/' + name, 'utf8'))
const index = await checkRegistry()
const { inspectIndex, inspectTrace, inspectManifest, bindTrace, collection, byRole } = await shared()
const { parseLink, destination } = await shared('src/routes.ts')
const v21 = collection(index, 'v21'),
  port = byRole(v21, 'port'),
  cutters = byRole(v21, 'cutters')
const listing = await json(v21.manifest_url)
const card = listing.cases.find((c) => c.id === port.case_id)
const trace = await json(card.trace_url)
const lookup = (s) => parseLink(new URL('http://localhost/' + s), index)
for (const [link, source] of [
  ['', 'v21'],
  ['?scripted=1', 'scripted'],
  ['?scripted=0', 'recorded'],
  ['#studio?case=stepped_manifold', 'recorded'],
  ['#studio?case=hydraulic_manifold', 'v21'],
]) {
  assert.equal(lookup(link).group.collection_id, source)
}
for (const link of [
  '?scripted=2',
  '?scripted=0#studio?case=hydraulic_manifold',
  '#studio?case=nothing',
  '#studio?collection=missing',
  '#studio?case=stepped_manifold&case=gear_housing',
  '#studio?x=1',
]) {
  assert.throws(() => lookup(link))
}
for (const s of ['r=-2', 's=990', 's=2.5', 's=0&check=C01', 'r=0&check=C99', 'tab=No', 'r=20', 's=0x2']) {
  assert.throws(() => destination(trace, port, new URLSearchParams(s)))
}
assert.equal(destination(trace, port, new URLSearchParams('tab=Repair')).tab, 'Rationale')
assert.equal(destination(trace, port, new URLSearchParams('s=' + trace.rounds[0].steps.length)).step, -1)
assert.equal(destination(trace, port, new URLSearchParams('check=' + port.station.operation_check)).step, 8)
const impeller = await json(listing.cases.find((c) => c.id === cutters.case_id).trace_url)
assert.equal(destination(impeller, cutters, new URLSearchParams()).step, 7)
for (const mutate of [
  (i) => i.collections.splice(1, 1),
  (i) => i.collections[0].cases.splice(0, 3),
  (i) => (i.film.fps = 30),
  (i) => (i.film.unit = 'mm'),
  (i) => (i.collections[0].manifest_url = 'https://other.example/manifest.json'),
]) {
  const fixture = structuredClone(index)
  mutate(fixture)
  assert.equal(valid(fixture), false)
}
for (const mutate of [
  (i) => (i.collections[2] = i.collections[1]),
  (i) => (i.collections[0].cases[1] = i.collections[0].cases[0]),
  (i) => (i.film.cues[1].end = 200),
  (i) => (i.film.case_id = 'wrong'),
  (i) => (i.collections[0].mode = 'recorded'),
]) {
  const fixture = structuredClone(index)
  mutate(fixture)
  assert.throws(() => inspectIndex(fixture))
}
for (const mutate of [
  (e) => (e.station.check_id = 'C86'),
  (e) => (e.station.operation_check = 'C99'),
  (e) => (e.station.scope = 'step'),
  (e) => (e.stills[0].diagnostic_step = 4),
  (e) => (e.sections[0].normal = [1, 0, 0]),
  (e) => (e.sections[0].residual_mm3 = 0),
  (e) => (e.sections[0].probe[0] += 5),
  (e) => delete e.sections[0].visible_url,
]) {
  const e = structuredClone(port)
  mutate(e)
  assert.throws(() => bindTrace(v21, e, card, trace, index.film))
}
for (const mutate of [
  (t) => (t.rounds[2].parent_round = 1),
  (t) => (t.rounds[0].verdict = 'PASS'),
  (t) => (t.rounds[0].steps[0].col_offset = 99),
  (t) => (t.rounds[1].retained_round = 1),
  (t) => (t.rounds[0].steps[8].assertions[0].implicated_step = 10),
  (t) => (t.rounds[0].terminal.completed = false),
  (t) => (t.rounds[2].coverage.required = 0),
]) {
  const t = structuredClone(trace)
  mutate(t)
  assert.throws(() => inspectTrace(t))
}
const bad = structuredClone(listing)
bad.cases[1] = bad.cases[0]
assert.throws(() => inspectManifest(v21, bad))
const { models, reconcile } = await shared('src/evaluation.ts')
for (const [k, m] of Object.entries(models)) {
  const summary = await json(m.summary),
    rows = await json(m.records)
  assert.equal(reconcile(summary, k, rows).status, 'EVAL_COMPLETE')
  const invalid = structuredClone(summary)
  invalid.overall.conditions.C.correct--
  assert.throws(() => reconcile(invalid, k, rows))
  assert.throws(() => reconcile(summary, k, rows.slice(1)))
  assert.throws(() =>
    reconcile(
      summary,
      k,
      rows.map((r) => ({ ...r, model_version: 'unexpected' })),
    ),
  )
}
console.log('All 18 replay bindings, legacy routes, negative fixtures and 240 ledger rows verified.')
