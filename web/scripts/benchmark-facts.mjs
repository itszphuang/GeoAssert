// Build-time summaries use the same per-position records as the detail page.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createHash } from 'node:crypto'
export async function facts(index, records) {
  const bytes = await readFile('../eval/nine/evidence.json')
  const release = JSON.parse(await readFile('../eval/nine/release.json', 'utf8'))
  assert.equal(createHash('sha256').update(bytes).digest('hex'), release.score_sha256)
  assert.equal(index.seal, release.seal)
  const proof = JSON.parse(bytes)
  const complex = index.tasks.filter((t) => ['dependencies', 'topology', 'multiple'].includes(t.group))
  const count = {
    complex: 0,
    complexCorrect: 0,
    silent: 0,
    silentCorrect: 0,
    baselineSilentCalls: 0,
    pressure: 0,
    regressions: 0,
  }
  for (const model of index.models) {
    const main = records.get(model.id).rows.filter((row) => row.repeat === 0)
    for (const task of complex) {
      const first = proof['independent/r0/' + task.id + '.json']
      const [b, c] = ['B', 'C'].map((k) => main.find((r) => r.arm === k && r.task === task.id))
      assert.ok(first && b && c)
      assert.equal(first.seal, index.seal)
      assert.equal(first.outcome, c.initial)
      assert.equal(first.outcome, b.initial)
      count.complex++
      count.complexCorrect += Number(c.outcome === 'correct')
      if (first.executable && first.outcome === 'incorrect') {
        count.silent++
        count.silentCorrect += Number(c.outcome === 'correct')
        count.baselineSilentCalls += b.calls.length
      }
    }
    const pressure = model.groups.pressure.arms.C
    count.pressure += pressure.initial_good
    count.regressions += pressure.regressed
  }
  return count
}
