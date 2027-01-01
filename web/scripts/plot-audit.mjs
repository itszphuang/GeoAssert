// Measure the final browser coordinates against first-run rows, including
// zero calls, missing costs, coincident points and the fitted/full domains.
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { writeFile } from 'node:fs/promises'
import { environment, json } from './testing.mjs'

const index = await json('benchmark/v2/index.json')
const source = new Map()
for (const m of index.models) {
  const data = await json('benchmark/v2/' + m.file)
  source.set(
    m.id,
    data.rows.filter((r) => r.repeat === 0),
  )
}
function expected(group, arm, currency) {
  const tasks = new Set(
    index.tasks
      .filter(
        (t) =>
          group === 'all' ||
          t.group === group ||
          (group === 'complex' && ['dependencies', 'topology', 'multiple'].includes(t.group)),
      )
      .map((t) => t.id),
  )
  return index.models.map((m) => {
    const rows = source.get(m.id).filter((r) => r.arm === arm && tasks.has(r.task))
    assert.equal(rows.length, tasks.size)
    const calls = rows.flatMap((r) => r.calls)
    const unavailable = rows.some((r) => r.outcome === 'missing') || calls.some((c) => c.estimate === null)
    const factor =
      m.currency === currency ? 1 : m.currency === 'USD' ? +index.fx.usd_cny : 1 / +index.fx.usd_cny
    const cost = unavailable ? null : (calls.reduce((n, c) => n + c.estimate, 0) * factor) / 1e9 / rows.length
    const accuracy = rows.some((r) => r.outcome === 'missing' || r.outcome === 'unresolved')
      ? null
      : (100 * rows.filter((r) => r.outcome === 'correct').length) / rows.length
    return { id: m.id, cost, accuracy }
  })
}

function measure() {
  const graph = document.querySelector('.graph')
  const rect = graph.getBoundingClientRect()
  const { xmin, xmax, ymin, ymax, scale } = graph.dataset
  const marks = [...graph.querySelectorAll('button.point')].map((el) => {
    const box = el.getBoundingClientRect()
    const text = el.querySelector('.pointName')
    const label = text?.getBoundingClientRect()
    return {
      ids: el.dataset.key.split(','),
      x: box.x + box.width / 2 - rect.x,
      y: box.y + box.height / 2 - rect.y,
      caption: text?.innerText,
      label: label
        ? [label.left - rect.left, label.top - rect.top, label.right - rect.left, label.bottom - rect.top]
        : null,
      marker: el.querySelector('i').getBoundingClientRect().width,
    }
  })
  const absent = [...document.querySelectorAll('.unplotted button')].map((el) => el.dataset.key)
  return {
    marks,
    absent,
    width: graph.clientWidth,
    height: graph.clientHeight,
    domain: [+xmin, +xmax, +ymin, +ymax],
    scale,
  }
}
function verify(plot, table) {
  const [left, right, bottom, top] = plot.domain
  const pos = plot.scale === 'log' ? Math.log10 : (n) => n
  const inPlot = table.filter((p) => p.cost !== null && p.accuracy !== null)
  const notPlotted = table.filter((p) => !inPlot.includes(p)).map((p) => p.id)
  assert.deepEqual(plot.absent, notPlotted)
  assert.deepEqual(plot.marks.flatMap((p) => p.ids).sort(), inPlot.map((p) => p.id).sort())
  let maxError = 0
  for (const m of plot.marks) {
    for (const id of m.ids) {
      const { cost, accuracy } = inPlot.find((p) => p.id === id)
      const x = right === left ? 0.5 : (pos(cost) - pos(left)) / (pos(right) - pos(left))
      const y = (top - accuracy) / (top - bottom)
      assert.ok(
        cost >= left - 1e-12 && cost <= right + 1e-12 && y >= -1e-9 && y <= 1 + 1e-9,
        id + ' outside axes',
      )
      const diff = Math.max(Math.abs(x * plot.width - m.x), Math.abs(y * plot.height - m.y))
      assert.ok(diff < 1, id + ' differs by ' + diff + ' px')
      maxError = Math.max(diff, maxError)
    }
    assert.ok(m.caption && m.label, 'Missing point label ' + m.ids.join(','))
    const [x0, y0, x1, y1] = m.label
    assert.ok(x0 >= -1 && y0 >= -38 && x1 <= plot.width + 1 && y1 <= plot.height + 1, 'Clipped ' + m.caption)
    for (const q of plot.marks) {
      const d = Math.hypot(Math.max(0, x0 - q.x, q.x - x1), Math.max(0, y0 - q.y, q.y - y1))
      assert.ok(d > q.marker / 2, 'Label covers marker ' + m.caption + ' / ' + q.caption)
      if (m === q) continue
      const [a, b, c, d2] = q.label
      assert.ok(x0 >= c || a >= x1 || y0 >= d2 || b >= y1, 'Label overlap ' + m.caption + ' / ' + q.caption)
    }
  }
  return maxError
}

await environment('plot-audit', async ({ browser, base, pass, report, folder }) => {
  const p = await browser.newPage({ reducedMotion: 'reduce' })
  p.on('pageerror', (err) => report.errors.push(err.message))
  await p.route('**/*', (route) => {
    const r = route.request()
    if (r.method() !== 'GET' || !r.url().startsWith(base) || r.url().includes('/api/')) {
      report.errors.push('Unexpected request outside static assets')
      return route.abort()
    }
    return route.continue()
  })
  await p.goto(base + 'benchmark.html')
  await p.locator('.graphList button').first().waitFor()
  await p.evaluate(() => document.fonts.ready)
  const panels = []
  try {
    for (const width of [1440, 390, 320, 820, 1080]) {
      await p.setViewportSize({ width, height: 900 })
      const start = panels.length
      for (const currency of ['USD', 'CNY']) {
        await p.getByRole('button', { name: currency, exact: true }).click()
        for (const group of Object.keys(index.models[0].groups)) {
          await p.getByLabel('Task group').selectOption(group)
          for (const arm of Object.keys(index.arms)) {
            await p.getByRole('combobox', { name: 'Strategy', exact: true }).selectOption(arm)
            const table = expected(group, arm, currency)
            const take = async () => {
              await p.evaluate(
                () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))),
              )
              const plot = await p.evaluate(measure)
              const maxError = verify(plot, table)
              panels.push({ width, currency, group, arm, table, plot, maxError })
            }
            await take()
            if (await p.locator('.domain').count()) {
              await p.locator('.domain').click()
              await take()
              await p.locator('.domain').click()
            }
          }
        }
      }
      await pass(width + ' px · both currencies, all groups and policies, all available scales', {
        panels: panels.length - start,
      })
    }
    report.maxError = Math.max(...panels.map((p) => p.maxError))
    assert.deepEqual(report.errors, [])
    await pass('All model keys accounted for, label bounds clear of markers and other labels')
  } catch (error) {
    console.error(p.url(), p.viewportSize(), error.message)
    await p.locator('#comparison').screenshot({ path: join(folder, 'audit-failure.png') })
    throw error
  } finally {
    await writeFile(join(folder, 'point-coordinates.json'), JSON.stringify(panels))
    await p.close()
  }
})
