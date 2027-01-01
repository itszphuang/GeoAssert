import assert from 'node:assert/strict'
import { join } from 'node:path'
import { environment, views, json } from './testing.mjs'

const index = await json('benchmark/v2/index.json')
const firstRuns = new Map()
for (const model of index.models) {
  const records = await json('benchmark/v2/' + model.file)
  firstRuns.set(
    model.id,
    new Map(records.rows.filter((r) => !r.repeat).map((r) => [r.task + r.arm, r.outcome])),
  )
}
const press = (p, name) => p.getByRole('button', { name, exact: true }).click()
const wait = async (p) => {
  await p.locator('.graphList button').first().waitFor()
  await p.locator('.taskRows').waitFor()
  await p.evaluate(() => document.fonts.ready)
}
async function checkResults(p, model, group) {
  const panel = p.locator('#eval .modelResults')
  await panel.locator('.matrixGrid').waitFor()
  const data = model.groups[group]
  const c = data.arms.C
  const score = (n, d) => (d ? n + '/' + d : 'N/A')
  assert.equal(await panel.getAttribute('data-batch'), index.batch)
  assert.equal(await panel.getAttribute('data-model'), model.id)
  assert.equal(await panel.locator('.modelChoices button[aria-pressed=true]').getAttribute('title'), model.id)
  assert.equal(await panel.getByLabel('Task group').inputValue(), group)
  const delta = c.correct - data.arms.B.correct
  const signed = (delta > 0 ? '+' : '') + delta
  const kpis = [score(c.correct, c.planned)]
  if (group === 'all' || group === 'standard')
    kpis.push(score(c.repaired, c.initial_bad), score(c.regressed, c.initial_good))
  else if (group === 'pressure') kpis.push(score(c.regressed, c.initial_good), signed)
  else kpis.push(signed)
  assert.deepEqual(await panel.locator('.metrics dd').allTextContents(), kpis)
  assert.equal(
    await panel.locator('h2').innerText(),
    await panel.locator('.modelChoices [aria-pressed=true]').innerText(),
  )
  assert.equal(await panel.locator('.modelId').innerText(), model.id + ' · GeoAssert Full (C)')
  assert.match(await panel.locator('.matrixColumns').getAttribute('aria-label'), /arrow keys/)
  assert.doesNotMatch(
    await panel.innerText(),
    /Results for |Only C was correct on a win|Each column is one task|N\/A/,
  )
  assert.deepEqual(
    await panel.locator('.bar strong').allTextContents(),
    Object.values(data.arms).map((v) => score(v.correct, v.planned)),
  )
  assert.deepEqual((await panel.locator('.pairedCounts').innerText()).match(/\d+/g).map(Number), [
    data.pairs.B.wins,
    data.pairs.B.losses,
    data.pairs.B.ties,
  ])
  for (const [k, v] of Object.entries(data.arms)) {
    if (v.unresolved) assert.ok((await panel.innerText()).includes(k + ' · ' + v.unresolved + ' unresolved'))
  }
  assert.equal(await p.getByLabel('Comparison group').inputValue(), group)
  assert.equal(await p.locator('.nineGrid a[aria-current=true]').getAttribute('title'), model.id)
  const active = p.locator('.nineGrid tr.activeRow')
  assert.deepEqual(
    await active.locator('.scoreB,.scoreC').allTextContents(),
    ['B', 'C'].map((k) => data.arms[k].correct + ' / ' + c.planned),
  )
  assert.equal(await active.locator('td:last-child').innerText(), signed)
  const report = new URL(await p.locator('.benchCta').getAttribute('href'), p.url())
  const home = new URLSearchParams(new URL(p.url()).hash.split('?')[1])
  assert.equal(report.searchParams.get('model'), home.has('model') ? model.id : null)
  assert.equal(report.searchParams.get('group'), group)
  assert.equal(report.searchParams.get('arm'), 'C')
  assert.equal(report.searchParams.get('currency'), home.get('currency') ?? 'USD')
  assert.equal(
    await p.locator('#benchmark a[href*="benchmark.html"],#eval a[href*="benchmark.html"]').count(),
    1,
  )
  const keys = await panel
    .locator('.taskCells button')
    .evaluateAll((nodes) =>
      nodes.map((node) => [
        node.dataset.task,
        [...node.children].map((cell) => [cell.dataset.arm, cell.classList[1]]),
      ]),
    )
  assert.ok(keys.length > 0 && keys.length <= c.planned)
  if (p.viewportSize().width >= 1200) assert.equal(keys.length, c.planned)
  for (const [task, values] of keys) {
    assert.equal(values.length, 5)
    for (const [k, outcome] of values)
      assert.equal(outcome, firstRuns.get(model.id).get(task + k), model.id + ' ' + task + ' ' + k)
  }
}
async function layout(p) {
  const dims = await p.evaluate(() => ({
    width: innerWidth,
    scroll: document.documentElement.scrollWidth,
    over: [...document.querySelectorAll('button,select,a')]
      .filter((c) => {
        const b = c.getBoundingClientRect()
        return b.width > 0 && (b.left < -1 || b.right > innerWidth + 1) && !c.closest('.tableScroll')
      })
      .map((c) => c.textContent.slice(0, 40)),
  }))
  assert.equal(dims.width, dims.scroll)
  assert.deepEqual(dims.over, [])
}
function fee(v, m, cur) {
  if (v.cost_nano === null) return 'N/A'
  const x =
    (v.cost_nano / 1e9 / v.planned) *
    (cur === m.currency ? 1 : cur === 'USD' ? 1 / +index.fx.usd_cny : +index.fx.usd_cny)
  // Independently round the decimal value. Avoid binary half-tie artifacts.
  const value = Number(x.toPrecision(14))
  const digits = value === 0 ? 0 : value < 0.0001 ? 7 : value < 0.001 ? 6 : value < 0.01 ? 5 : 4
  return (
    (cur === 'USD' ? '$' : '¥') +
    value.toLocaleString('en-US', {
      useGrouping: false,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })
  )
}

export async function benchmark({ base, browser, folder, report, pass }) {
  const external = []
  const p = await browser.newPage({ reducedMotion: 'reduce' })
  p.setDefaultTimeout(15000)
  p.on('pageerror', (error) => report.errors.push(error.message))
  const requests = []
  await p.route('**/*', async (r) => {
    const request = r.request(),
      url = request.url()
    if (!url.startsWith(base) || new URL(url).pathname.includes('/api/') || request.method() !== 'GET') {
      external.push(request.method() + ' ' + url)
      await r.abort()
    } else {
      requests.push(url)
      await r.continue()
    }
  })
  const snap = async (name) =>
    p.screenshot({ path: join(folder, 'benchmark-' + name + '.png'), animations: 'disabled' })
  const open = async (href) => {
    await p.goto(base + href, { waitUntil: 'domcontentloaded' })
    await wait(p)
  }
  try {
    for (const view of [views[0], views[2], views[1], views[3], { width: 320, height: 720 }]) {
      const w = view.width
      await p.setViewportSize(view)
      await p.goto(base + '#benchmark')
      await p.locator('.nineGrid tbody a').first().waitFor()
      await p.evaluate(() => document.fonts.ready)
      await p.locator('#benchmark').evaluate((e) => e.scrollIntoView({ behavior: 'instant' }))
      assert.equal(await p.locator('.nineGrid tbody tr').count(), 9)
      await layout(p)
      assert.match(await p.locator('.benchSummary').innerText(), /297\/324.*271\/297.*31\/108/)
      assert.equal(
        await p.locator('#benchmark .currencyToggle,#benchmark .partialNotice,.compareKey').count(),
        0,
      )
      assert.equal(await p.locator('.nineGrid thead th').count(), 5)
      assert.ok(await p.locator('.slopeLegend').isVisible())
      assert.ok(await p.locator('.nineGrid .slopeCell').first().isVisible())
      assert.doesNotMatch(await p.locator('#benchmark').innerText(), /N\/A|cost \/ task|unconfirmed charges/i)
      assert.match(
        await p.locator('.recordFootnote').innerText(),
        /3,456 paired records.*4 unresolved.*Limitations/s,
      )
      assert.equal(
        await p.locator('.recordFootnote a').getAttribute('href'),
        new URL('protocol.html', base).pathname + '#limitations',
      )
      assert.equal(
        new URL(await p.locator('.benchCta').getAttribute('href'), base).searchParams.has('model'),
        false,
      )
      await snap(w + '-overview')
      await p.getByRole('link', { name: 'Compare all five strategies' }).click()
      await p.locator('.modelResults').waitFor()
      assert.equal(new URL(p.url()).hash, '#eval?group=complex')
      await checkResults(p, index.models[1], 'complex')
      assert.equal(await p.locator('.modelChoices button').count(), 9)
      await layout(p)
      const top = await p.locator('.modelChoices').evaluate((el) => el.offsetTop)
      await p.locator('.modelChoices button').nth(3).click()
      await checkResults(p, index.models[3], 'complex')
      assert.equal(await p.locator('.modelChoices').evaluate((el) => el.offsetTop), top)
      await layout(p)
      await snap(w + '-model')
      await p.getByRole('link', { name: 'Back to comparison' }).click()
      await p.getByLabel('Comparison group').selectOption('topology')
      const href = p.url()
      const link = p.locator('.nineGrid tbody a').nth(1)
      await link.focus()
      await p.keyboard.press('Enter')
      await checkResults(p, index.models[1], 'topology')
      assert.equal(new URL(p.url()).pathname, new URL(base).pathname)
      assert.equal(new URL(p.url()).hash, '#eval?model=gpt-6.2-sol&group=topology')
      assert.ok(await p.locator('#eval').evaluate((e) => e === document.activeElement))
      await p.goBack()
      await p.waitForURL(href)
      await checkResults(p, index.models[3], 'topology')
      await p.goForward()
      await checkResults(p, index.models[1], 'topology')
      await p.getByLabel('Task group').selectOption('complex')
      await p.locator('.benchCta').click()
      await wait(p)
      assert.ok(p.url().startsWith(base + 'benchmark.html?'))
      assert.equal(new URL(p.url()).searchParams.get('model'), index.models[1].id)
      assert.equal(await p.locator('.graphList button[aria-pressed=true]').count(), 1)
      assert.equal(await p.locator('.trialTable tbody tr').count(), 12)
      await layout(p)
      assert.match(await p.locator('#protocol').innerText(), /R08-C.*Sol and Astra.*N\/A/s)
      assert.match(
        await p.locator('.partialNotice').innerText(),
        /3,456 \/ 3,456.*4 unresolved outcomes.*5 unconfirmed API charges.*No ranking/s,
      )
      assert.equal(await p.locator('.scatter figcaption div').innerText(), 'Correctness vs. cost')
      assert.doesNotMatch(await p.locator('.plotLegend').innerText(), /First runs/)
      assert.match(await p.locator('.plotReadout').innerText(), /Mean cost unavailable/)
      assert.equal(await p.locator('.billingLedger[open],.definitions[open]').count(), 0)
      assert.equal(await p.locator('.trialTable td:nth-child(6) .rangeAxis').count(), 0)
      assert.equal(await p.locator('.trialTable td:nth-child(5) .rangeAxis').count(), 12)
      assert.doesNotMatch(await p.locator('.trialSummary').innerText(), /0 incomplete/)
      assert.doesNotMatch(
        await p.locator('.metricNotes').innerText(),
        /\b0 (missing|unresolved|run failures|skipped|zero-call)/,
      )
      assert.match(await p.locator('.metricNotes').innerText(), /Native total.*held/s)
      await snap(w + '-explicit-off-chart')
      const plotted = index.models.filter((m) => {
        const v = m.groups.complex.arms.C
        return v.cost_nano !== null && !v.missing && !v.unresolved
      })
      assert.equal(await p.locator('.point').count(), plotted.length)
      assert.deepEqual(
        await p.locator('.unplotted button').evaluateAll((nodes) => nodes.map((n) => n.dataset.key)),
        index.models.filter((m) => !plotted.includes(m)).map((m) => m.id),
      )
      await p.locator('.unplotted button').last().click()
      await wait(p)
      assert.equal(new URL(p.url()).searchParams.get('model'), 'gpt-6.3-astra')
      assert.match(await p.locator('.plotReadout').innerText(), /Mean cost unavailable/)
      if (plotted.length > 1) {
        await p.locator('.point').first().focus()
        await p.keyboard.press('ArrowRight')
        await p.keyboard.press('Enter')
        await wait(p)
        assert.equal(new URL(p.url()).searchParams.get('model'), plotted[1].id)
        const bad = await p.locator('.point').evaluateAll(
          (els) =>
            els.filter((el) => {
              const box = el.parentElement.getBoundingClientRect(),
                r = el.getBoundingClientRect()
              const x = r.x + r.width / 2,
                y = r.y + r.height / 2
              return x < box.left - 1 || x > box.right + 1 || y < box.top - 1 || y > box.bottom + 1
            }).length,
        )
        assert.equal(bad, 0)
      }
      if (w === 390) {
        await p
          .locator('.graphList')
          .evaluate((e) => e.scrollIntoView({ behavior: 'instant', block: 'center' }))
        await snap(w + '-legend')
      }
      await press(p, 'CNY')
      for (const [i, m] of index.models.entries()) {
        assert.equal(
          await p.locator('.graphList button').nth(i).locator('span').last().innerText(),
          fee(m.groups.complex.arms.C, m, 'CNY'),
        )
      }
      await p.getByLabel('Task group').selectOption('pressure')
      await p.getByRole('combobox', { name: 'Strategy', exact: true }).selectOption('D')
      await p.locator('.graphList button').nth(3).focus()
      await p.keyboard.press('Space')
      await wait(p)
      const deep = p.url()
      await p.reload()
      await wait(p)
      assert.equal(await p.getByLabel('Task group').inputValue(), 'pressure')
      assert.equal(await p.getByRole('combobox', { name: 'Strategy', exact: true }).inputValue(), 'D')
      assert.equal(await p.locator('.currencyToggle [aria-pressed=true]').innerText(), 'CNY')
      assert.equal(await p.locator('.taskRows button').count(), 12)
      await p.locator('.taskRows button').first().click()
      await p.locator('.benchDialog[open]').waitFor()
      assert.match(p.url(), /task=P01/)
      assert.equal(await p.locator('.compareArms button').count(), 5)
      await p.locator('.compareArms button').nth(1).click()
      assert.equal(new URL(p.url()).searchParams.get('arm'), 'B')
      assert.equal(new URL(p.url()).searchParams.get('task'), 'P01')
      await p.keyboard.press('Escape')
      await p.waitForURL(deep)
      await p.locator('.trialPoint').nth(1).click()
      await p.locator('.benchDialog[open]').waitFor()
      assert.ok(p.url().includes('run=1'))
      await layout(p)
      await snap(w + '-record')
      await p.reload()
      await p.locator('.benchDialog[open]').waitFor()
      await press(p, 'Repeat 2')
      assert.ok(p.url().includes('run=2'))
      await press(p, 'Close task record')
      await p.locator('.benchDialog[open]').waitFor({ state: 'detached' })
      await p.getByLabel('Outcome filter').selectOption('failed')
      await p.getByLabel('Outcome filter').selectOption('all')
      await p.locator('#strategies').evaluate((e) => e.scrollIntoView())
      await snap(w + '-strategies')
      await p.locator('#stability').evaluate((e) => e.scrollIntoView())
      await snap(w + '-stability')
      await p.locator('#protocol').evaluate((e) => e.scrollIntoView())
      await snap(w + '-protocol')
      await p.locator('.billingLedger summary').click()
      assert.equal(await p.locator('.billingLedger[open] tbody tr').count(), 6)
      await p.locator('.definitions summary').click()
      assert.match(
        await p.locator('.definitions').innerText(),
        /initially incorrect.*regressions.*Independent samples.*API latency/s,
      )
      await p.locator('.billingLedger summary').click()
      await p.locator('.definitions summary').click()
      await layout(p)
      await open('benchmark.html')
      assert.equal(await p.locator('.point.selected').count(), 1)
      assert.equal(await p.locator('.plotLines .sight').count(), 1)
      assert.doesNotMatch(await p.locator('.plotReadout').innerText(), /unavailable|pending/)
      const chosen = await p.locator('#strategies .benchMeta').innerText()
      const current = index.models.find((m) => m.id === chosen)
      assert.ok(current)
      const intervals = current.stability.details.map((d) => {
        if (d.latency_ms.includes(null)) return 'N/A'
        const endpoints = [Math.min(...d.latency_ms), Math.max(...d.latency_ms)].map((ms) =>
          (ms / 1000).toFixed(2),
        )
        return [...new Set(endpoints)].join(' – ') + ' s'
      })
      assert.deepEqual(await p.locator('.trialTable tbody td:nth-child(6)').allTextContents(), intervals)
      assert.equal(await p.locator('.metricNotes span').count(), 1)
      await layout(p)
      await snap(w + '-comparison')
      await pass(
        'Benchmark ' +
          w +
          'px · overview, conversion, links, refresh, back, dialog, keyboard and no page overflow',
      )
    }
    requests.length = 0
    await p.setViewportSize(views[0])
    await open('benchmark.html?arm=invalid&group=other&model=invalid&currency=ZZZ')
    assert.equal(await p.getByLabel('Task group').inputValue(), 'complex')
    assert.equal(await p.getByRole('combobox', { name: 'Strategy', exact: true }).inputValue(), 'C')
    assert.equal(await p.locator('.currencyToggle [aria-pressed=true]').innerText(), 'USD')
    assert.equal(requests.filter((u) => u.includes('/benchmark/') && u.endsWith('.json')).length, 2)
    assert.equal(requests.filter((u) => /\.(glb|mp4|webm)$/.test(u)).length, 0)
    await pass('No geometry or media fetched by Benchmark. Exactly one summary and one model loaded.')
    await p.getByRole('combobox', { name: 'Strategy', exact: true }).selectOption('E')
    await p.getByLabel('Task group').selectOption('all')
    await wait(p)
    assert.equal(await p.locator('.point.selected').count(), 1)
    assert.notEqual(
      await p.locator('.graphList button[aria-pressed=true] span:last-child').innerText(),
      'N/A',
    )
    await p.getByRole('combobox', { name: 'Strategy', exact: true }).selectOption('C')
    await p.getByLabel('Task group').selectOption('standard')
    for (const size of [views[0], views[2]]) {
      await p.setViewportSize(size)
      await p.evaluate(() => window.scrollTo(0, 0))
      await snap(size.width + '-standard')
      if (await p.locator('.domain').count()) {
        await p.locator('.domain').click()
        assert.deepEqual(await p.locator('.graphH span').allTextContents(), [
          '0%',
          '25%',
          '50%',
          '75%',
          '100%',
        ])
        await p.locator('.domain').click()
      }
    }
    await p.setViewportSize(views[0])
    // Check all 35 views against the local frozen index without substituting results.
    for (const g of Object.keys(index.models[0].groups)) {
      await p.getByLabel('Task group').selectOption(g)
      for (const k of Object.keys(index.arms)) {
        await p.getByRole('combobox', { name: 'Strategy', exact: true }).selectOption(k)
        const rows = await p
          .locator('.graphList button')
          .evaluateAll((nodes) => nodes.map((n) => [n.children[1].innerText, n.children[2].innerText]))
        for (const [i, m] of index.models.entries()) {
          const v = m.groups[g].arms[k]
          assert.deepEqual(rows[i], [
            v.missing || v.unresolved ? 'N/A' : v.correct + ' / ' + v.planned,
            fee(v, m, 'USD'),
          ])
        }
      }
    }
    await pass(
      'All group and strategy views agree with the ledger, including missing values and zero-call arms',
    )
    const example = index.models.find((m) => m.groups.complex.pairs.B.losses > 0)
    if (example) {
      await open('benchmark.html?model=' + encodeURIComponent(example.id) + '&group=complex&arm=C')
      await press(p, 'Inspect losses to B')
      assert.equal(await p.getByLabel('Outcome filter').inputValue(), 'lostB')
      await p.locator('.taskRows button').first().click()
      await p.locator('.benchDialog[open]').waitFor()
      assert.equal(await p.locator('.rowOutcome .batchBadge').last().innerText(), 'Incorrect')
      const task = new URL(p.url()).searchParams.get('task')
      await snap('paired-loss')
      await p.locator('.compareArms button').nth(1).click()
      assert.equal(await p.locator('.rowOutcome .batchBadge').last().innerText(), 'Correct')
      assert.equal(new URL(p.url()).searchParams.get('task'), task)
      await snap('paired-win')
      await p.keyboard.press('Escape')
      await p.locator('.benchDialog[open]').waitFor({ state: 'detached' })
      await pass('From a C loss to the paired B success, including keyboard return')
    }
    for (const partial of ['index.json', index.models[0].file]) {
      const mask = '**/benchmark/v2/' + partial
      await p.route(mask, (r) => r.fulfill({ json: { broken: true } }))
      await p.goto(base + 'benchmark.html')
      await p.locator('.benchError').waitFor()
      if (partial === 'index.json') assert.equal(await p.locator('.graphList').count(), 0)
      assert.equal(await p.locator('.taskRows').count(), 0)
      await p.unroute(mask)
      await p.locator('.benchError button').click()
      await wait(p)
      await pass('Benchmark rejects corrupt ' + partial + ' and recovers')
    }
    requests.length = 0
    await p.getByRole('link', { name: 'Model results', exact: true }).click()
    await p.locator('#eval .modelResults').waitFor()
    assert.equal(await p.locator('.historyBatch').count(), 0)
    await checkResults(
      p,
      index.models.find((m) => m.id === 'gpt-6.2-sol'),
      'complex',
    )
    assert.deepEqual(
      await p.locator('.modelChoices button').evaluateAll((el) => el.map((b) => b.title)),
      index.models.map((m) => m.id),
    )
    for (const group of Object.keys(index.models[0].groups)) {
      await p.getByLabel('Task group').selectOption(group)
      for (const [i, m] of index.models.entries()) {
        await p.locator('.modelChoices button').nth(i).click()
        await checkResults(p, m, group)
      }
    }
    assert.equal(requests.filter((u) => u.endsWith('/benchmark/v2/index.json')).length, 1)
    assert.equal(requests.filter((u) => /traces\/(mini_eval|records_)/.test(u)).length, 0)
    await p.getByLabel('Task group').selectOption('pressure')
    await p.locator('.modelChoices button').nth(3).click()
    const selection = p.url()
    await p.reload()
    await p.locator('.modelResults').waitFor()
    await checkResults(p, index.models[3], 'pressure')
    await p.getByRole('button', { name: 'View task records' }).click()
    assert.equal(await p.locator('#selected-deliveries:not([hidden]) dt').count(), 5)
    await p.getByLabel('Inspect task', { exact: true }).selectOption('P06')
    const selectedTask = p.locator('.taskCells button[aria-pressed=true]')
    assert.equal(await selectedTask.getAttribute('data-task'), 'P06')
    await selectedTask.focus()
    await p.keyboard.press('End')
    assert.equal(await selectedTask.getAttribute('data-task'), 'P12')
    await p.keyboard.press('Home')
    assert.equal(await selectedTask.getAttribute('data-task'), 'P01')
    assert.equal(p.url(), selection)
    await p.locator('.benchCta').click()
    await wait(p)
    assert.equal(await p.locator('.taskRows button').count(), 12)
    assert.equal(await p.getByLabel('Task group').inputValue(), 'pressure')
    assert.equal(new URL(p.url()).searchParams.get('model'), index.models[3].id)
    const backLink = await p.getByRole('link', { name: 'Model results', exact: true }).getAttribute('href')
    assert.equal(new URL(backLink, p.url()).href, selection)
    await p.goBack()
    await p.waitForURL(selection)
    await p.locator('.modelResults').waitFor()
    await checkResults(p, index.models[3], 'pressure')
    await pass(
      'Current model results · 9 models × 7 task groups, five policies, one checked summary, no historical requests',
    )
    await p.goto(base + '#eval?model=glm-5.4&group=standard&currency=CNY')
    await checkResults(
      p,
      index.models.find((m) => m.id === 'glm-5.4'),
      'standard',
    )
    await p.locator('.benchCta').click()
    await wait(p)
    assert.equal(await p.locator('.currencyToggle [aria-pressed=true]').innerText(), 'CNY')
    await p.goto(selection)
    await p.locator('.modelResults').waitFor()
    const summaryMask = '**/benchmark/v2/index.json'
    await p.route(summaryMask, (r) => r.fulfill({ json: { broken: true } }))
    await p.reload()
    await p.locator('#eval .benchError').waitFor()
    assert.equal(await p.locator('#eval .metrics,#eval .bar,.nineGrid').count(), 0)
    await p.unroute(summaryMask)
    await p.locator('#eval .benchError button').click()
    await p.locator('.modelResults').waitFor()
    await p.locator('.nineGrid').waitFor()
    await checkResults(p, index.models[3], 'pressure')
    await pass('Model details and comparison recover together after a corrupt summary')
    const badModel = '**/benchmark/v2/' + index.models[5].file
    await p.route(badModel, (r) => r.fulfill({ json: { broken: true } }))
    await p.locator('.modelChoices button').nth(5).click()
    await p.locator('#eval .benchError').waitFor()
    assert.equal(await p.locator('.taskCells button, .matrixScores').count(), 0)
    await p.unroute(badModel)
    await p.locator('#eval .benchError button').click()
    await checkResults(p, index.models[5], 'pressure')
    await pass('A corrupt delivery file never reuses the previous model matrix')
    for (const [name, route] of [
      ['index.html', ''],
      ['benchmark.html', 'benchmark.html'],
    ]) {
      await p.goto(base + name)
      const meta = await p.evaluate(() =>
        Object.fromEntries(
          [...document.querySelectorAll('meta[property],meta[name]')].map((e) => [
            e.getAttribute('property') || e.name,
            e.content,
          ]),
        ),
      )
      assert.equal(meta['og:url'], 'https://itszphuang.github.io/GeoAssert/' + route)
      assert.equal(meta['og:image'], 'https://itszphuang.github.io/GeoAssert/media/showreel.webp')
      assert.equal(meta['twitter:image'], meta['og:image'])
      assert.equal(meta['twitter:card'], 'summary_large_image')
      assert.ok(meta['og:title'].includes('GeoAssert') && meta['og:description'].length > 60)
      assert.equal(
        await p.locator('link[rel="icon"]').getAttribute('href'),
        new URL('cube.svg', base).pathname,
      )
    }
    await p.goto(base + 'protocol.html#install')
    assert.match(
      await p.locator('main').innerText(),
      /npm run local.*geoassert-0\.3\.0\.tar\.gz.*run_nine\.py --verify.*Historical · paired-2\.1/s,
    )
    const refs = await p.locator('a').evaluateAll((links) => links.map((a) => a.getAttribute('href')))
    for (const url of refs) {
      if (url.startsWith('#')) assert.equal(await p.locator(url).count(), 1)
      else if (!url.startsWith('./#')) {
        const target = new URL(url, base)
        assert.ok(target.href.startsWith(base))
        const response = await p.request.get(target.href, { maxRedirects: 0 })
        assert.equal(response.status(), 200, 'Missing public reference ' + url)
        await response.dispose()
      }
    }
    await p.getByRole('link', { name: 'Historical evaluation' }).click()
    assert.equal(new URL(p.url()).hash, '#historical')
    assert.equal(await p.locator('h2#historical').innerText(), 'Historical · paired-2.1')
    await p.getByRole('link', { name: 'Review the two-model archive' }).click()
    await p.locator('#eval .resultView').waitFor()
    assert.match(await p.locator('.historyBatch').innerText(), /Historical · paired-2.1/)
    assert.equal(await p.locator('#eval .segmented button').count(), 2)
    await p.getByRole('link', { name: 'View current results' }).click()
    await p.locator('#eval .modelResults').waitFor()
    assert.equal(await p.locator('.modelChoices button').count(), 9)
    await pass('Local protocol links, historical anchor and both social metadata sets')
    assert.deepEqual(external, [])
    assert.deepEqual(report.errors, [])
    await pass('Historical return, no outside requests, no model endpoint or localhost discovery')
  } catch (e) {
    console.log('Failed at', p.url(), external, report.errors)
    await snap('failure')
    throw e
  } finally {
    await p.close()
  }
}
if (process.argv[1]?.replaceAll('\\', '/').endsWith('/benchmark.mjs'))
  await environment('benchmark', benchmark)
