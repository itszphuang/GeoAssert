// Run on the built Pages tree or a clean wheel's actual loopback URL.
import './test-data.mjs'
import { exceptionalStates } from './test-states.mjs'
import { benchmark } from './benchmark.mjs'
import { environment, views, json, group, link, index, ready, flagship } from './testing.mjs'
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { readFile } from 'node:fs/promises'

const clip = (s, n = 220) => s.slice(0, n)
const reduced = 'reduce',
  normal = 'no-preference'
const controls = [
  'Solid',
  'Wire',
  'X-ray',
  'Section',
  'Bounding box',
  'Symmetry plane',
  'Cutting tool',
  'Reset view',
]
const origin = group('v21')
const archive = '#eval?batch=paired-2.1'
const cards = (await json(origin.manifest_url)).cases
const t = await json(cards.find((c) => c.id === flagship.case_id).trace_url)
const frame = index.film
const measured = frame.before.toLocaleString('en-US', { maximumFractionDigits: 2 })
const section = flagship.sections.find((s) => s.round === 0)
const inspect = 'Inspect the blocked port'
const player = '.player'
const wait = async (p, id, source = 'v21', r) => {
  const match =
    player +
    '[data-source="' +
    source +
    '"]' +
    (id ? '[data-case="' + id + '"]' : '') +
    (r === undefined ? '' : '[data-round="' + r + '"]')
  await p.locator(match + ' .viewport[data-ready="yes"]').waitFor({ timeout: 20000 })
  await p.evaluate(() => document.fonts.ready)
}
const press = (p, label) => p.getByRole('button', { name: label, exact: true }).click()
const text = (p, s) => p.locator(s).innerText()
const scroll = async (p, s) => {
  await p.locator(s).evaluate((e) => e.scrollIntoView({ behavior: 'instant' }))
  await p.waitForTimeout(160)
}
async function evidence(p) {
  await wait(p, flagship.case_id, 'v21', 0)
  assert.equal(await p.getByLabel('Replay collection').count(), 0)
  assert.equal(await p.locator('.studioSelect select').count(), 1)
  assert.deepEqual(
    await p
      .getByLabel('Replay case')
      .locator('option')
      .evaluateAll((choices) => choices.map((c) => c.value)),
    cards.map((c) => c.id),
  )
  assert.equal(await p.locator(ready).getAttribute('data-layer'), 'OCCT')
  assert.equal(await p.locator(ready).getAttribute('data-mesh'), section.mesh_url)
  assert.equal(await p.locator(player).getAttribute('data-check'), frame.check_id)
  assert.equal(await p.locator(player).getAttribute('data-scope'), 'terminal')
  assert.match(await text(p, '.evidence .status'), /FAIL/)
  assert.ok((await text(p, '.reading')).includes(measured))
  assert.match(await text(p, '.viewLegend'), /residual stock/)
  assert.equal(await p.locator('.code mark').count(), 0)
  assert.equal(await text(p, '.origin > span:first-child'), 'Scripted repair · OCCT measured')
  assert.equal(await text(p, '.values > div:first-child dd'), '0 ± 0.0001 mm³')
  assert.equal(await p.locator('.tol,.keyboardHint').count(), 0)
  assert.equal(await p.locator('.player').getAttribute('aria-keyshortcuts'), 'ArrowLeft ArrowRight Space')
  assert.deepEqual(await p.locator('.measures dt').allTextContents(), ['Volume', 'Dimensions', 'Checks'])
  assert.equal(await text(p, '.measures dl > div:last-child dd'), '8/11')
  assert.equal(await text(p, '.decision span'), 'R0 retained')
  assert.equal(await p.locator('.decision .score,.sourcePane .context,.playback p').count(), 0)
  assert.match(await text(p, '.rejectedRound'), /R1\s*rejected/)
  assert.equal(await text(p, '.parentRound'), '↩ R0')
}
async function noOverflow(p) {
  const v = await p.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    width: innerWidth,
    over: [...document.querySelectorAll('button,a,select,summary')]
      .filter((e) => {
        const r = e.getBoundingClientRect()
        return r.width > 0 && r.right > innerWidth + 1 && !e.closest('.tableScroll')
      })
      .map((e) => e.textContent.slice(0, 30)),
  }))
  assert.deepEqual(v.over, [])
  assert.equal(v.scroll, v.width)
}
async function orbit(p) {
  const canvas = p.locator('#studio canvas')
  const rect = await canvas.boundingBox()
  const before = await canvas.screenshot()
  await p.mouse.move(rect.x + rect.width * 0.45, rect.y + rect.height * 0.44)
  await p.mouse.down()
  await p.mouse.move(rect.x + rect.width * 0.69, rect.y + rect.height * 0.36, { steps: 10 })
  await p.mouse.up()
  await p.waitForTimeout(150)
  const after = await canvas.screenshot()
  assert.notDeepEqual(after, before)
  return after
}
async function sourceTest(p, legacy = false) {
  if (!legacy) await p.getByText(/Inspect drill · Step/).click()
  await p.locator('.code mark').first().waitFor()
  await p.waitForTimeout(260)
  const code = p.locator('.code')
  const span = legacy ? 'cboreHole(14, 20, 3, depth=10)' : 'cboreHole(18, 26, 4, depth=12)'
  assert.ok((await code.locator('mark').allTextContents()).join('').includes(span))
  assert.equal(await code.evaluate((e) => e.scrollLeft), 0)
  assert.match(await text(p, '.sourceCode > div:first-child'), /import cadquery as cq/)
  if (legacy && p.viewportSize().width === 1440) {
    assert.ok(
      await p
        .locator('.sourceCode > div')
        .first()
        .evaluate(
          (line) => line.getBoundingClientRect().top >= line.closest('.code').getBoundingClientRect().top - 1,
        ),
    )
  }
  assert.ok(
    await code.evaluate((box) => {
      const rect = box.getBoundingClientRect(),
        num = box.querySelector('.focusLine i').getBoundingClientRect()
      return (
        num.left >= rect.left &&
        num.right < rect.right &&
        [...box.querySelectorAll('mark')].every((m) => {
          const pos = m.getBoundingClientRect()
          return pos.right <= rect.right + 1 && pos.top >= rect.top - 1 && pos.bottom <= rect.bottom + 1
        })
      )
    }),
  )
  if (!legacy) {
    assert.match(await text(p, '.scopeLine'), /Step 9/)
    assert.equal(await text(p, '.playback p'), 'Step 9 · cboreHole')
    const markPosition = await code.evaluate((box) => {
      const mark = box.querySelector('mark').getBoundingClientRect()
      return (mark.top - box.getBoundingClientRect().top) / box.clientHeight
    })
    assert.ok(Math.abs(markPosition - 0.32) < 0.02, 'Drill operation should be near the upper third')
    assert.doesNotMatch(await text(p, '.finding'), /\d+\.\d{5,}/)
    const prefix = t.rounds[0].steps.find((s) => s.index === 9).assertions[0]
    assert.ok(
      (await text(p, '.reading')).includes(
        prefix.measured.toLocaleString('en-US', { maximumFractionDigits: 2 }),
      ),
    )
    await press(p, 'Rationale')
    await press(p, 'Source')
    await p.locator('mark').first().waitFor()
    assert.equal(await code.evaluate((e) => e.scrollLeft), 0)
    await p.getByText('Back to ' + frame.check_id, { exact: true }).click()
    await evidence(p)
  }
}
async function historicalTest(p, full) {
  await scroll(p, '#eval')
  await p.locator('.resultView').waitFor()
  for (const [name, bars] of [
    ['GPT-6.2 Sol', [6, 12, 24, 24, 24]],
    ['DeepSeek V4.1 Flash', [6, 12, 23, 24, 24]],
  ]) {
    await press(p, name)
    await p.locator('.resultView').waitFor()
    assert.deepEqual(
      await p.locator('.bar strong').allTextContents(),
      bars.map((n) => n + '/24'),
    )
    assert.deepEqual(await p.locator('.metrics dd').allTextContents(), [bars[2] + '/24', '12/12', '0/6'])
    assert.ok((await text(p, '#eval h2')).includes(name))
    assert.equal(
      await text(p, '.modelId'),
      name === 'GPT-6.2 Sol' ? 'gpt-6.2-sol' : 'deepseek-v4.1-flash-1214',
    )
    assert.equal(await p.locator('.interpret p').count(), 2)
    assert.match(
      await text(p, '.interpret'),
      /12\/24.*24\/24.*23\/24.*6\/18.*18\/18.*17\/18.*Ablations D and E.*does not isolate/s,
    )
    if (full && name === 'GPT-6.2 Sol') {
      assert.equal(await p.locator('.scopeNote').count(), 0)
      assert.match(await text(p, '#eval .historyBatch'), /Historical · paired-2.1/)
      assert.doesNotMatch(await text(p, '#eval'), /EVAL COMPLETE|natural defect prevalence/)
      await press(p, 'Review protocol and records')
      await p.getByLabel('Engineering family').waitFor()
      assert.match(
        await text(p, '#audit-records > .scopeNote:first-child'),
        /after selection.*share OCCT.*natural defect prevalence/s,
      )
      assert.match(
        await text(p, '#audit-records'),
        /EVAL COMPLETE · paired-2.1.*six gallery parts were excluded.*six correct controls.*full-policy rewrite.*18 initially incorrect programs/s,
      )
      assert.equal(await p.locator('#audit-records thead th').count(), 18)
      assert.equal(await p.locator('.recordLinks a[href*="records_"]').count(), 2)
      assert.match(await text(p, '.caseNotes'), /T09.*T12/s)
      const table = p.locator('.tableScroll')
      assert.ok(
        await table.evaluate((box) => {
          const { left: x, top } = box.getBoundingClientRect()
          const headerGap = box.querySelector('thead').getBoundingClientRect().top - top
          box.scrollLeft = box.scrollWidth
          const fixed = [...box.querySelectorAll('th:first-child')].every(
            (cell) => Math.abs(cell.getBoundingClientRect().left - x) < 2,
          )
          const moved = box.scrollLeft > 0
          box.scrollLeft = 0
          return fixed && moved && headerGap <= 2
        }),
      )
      const amount = p.locator('.plot .amount').first()
      assert.match(await amount.getAttribute('title'), /^USD \d+\.\d{8}$/)
      assert.match(await amount.innerText(), /^USD \d+\.\d{2,6}$/)
      await amount.focus()
      assert.equal(await amount.innerText(), await amount.getAttribute('title'))
      await p.getByRole('columnheader', { name: 'Unknown reservation' }).waitFor()
    }
  }
  if (full) {
    await p.getByLabel('Engineering family').selectOption('washers')
    await p.getByLabel('Condition', { exact: true }).selectOption('C')
    assert.equal(await p.locator('#audit-records tbody tr').count(), 1)
    assert.match(await text(p, '.filterCount'), /4 programs per policy/)
    const cost = p.locator('.plot .amount').first()
    await cost.click()
    assert.match(await cost.innerText(), /^CNY \d+\.\d{8}$/)
    await noOverflow(p)
    await press(p, 'Review protocol and records')
    assert.equal(await p.locator('#audit-records').count(), 0)
  }
}

await environment('smoke', async ({ base, browser, label, local, folder, report, pass }) => {
  const opened = new Set()
  async function page(viewport = views[0], reducedMotion = reduced, fault = false) {
    const p = await browser.newPage({ viewport, reducedMotion })
    opened.add(p)
    p.setDefaultTimeout(10000)
    p.on('pageerror', (e) => report.errors.push(clip(e.message)))
    if (!fault) {
      p.on('console', (m) => {
        if (['error', 'warning'].includes(m.type()) && !m.text().includes('GPU stall due to ReadPixels'))
          report.errors.push(clip(m.text()))
      })
      p.on('response', (r) => {
        if (r.status() >= 400) report.errors.push(r.status() + ' ' + r.url())
      })
    }
    p.on('request', (r) => {
      const u = new URL(r.url())
      if (
        !['blob:', 'data:'].includes(u.protocol) &&
        (!r.url().startsWith(base) || (!local && u.pathname.includes('/api/')))
      )
        report.errors.push('external request ' + u.pathname)
    })
    return p
  }
  const snap = async (p, name) => p.screenshot({ path: join(folder, name + '.png') })
  async function layout(view, motion) {
    const p = await page(view, motion)
    const stem = view.width + '-' + motion
    const video = p.locator('video')
    const fetched = []
    p.on('request', (r) => {
      if (/\.(webm|mp4)$/.test(r.url())) fetched.push(r.url())
    })
    // Observe the real poster before the real video replaces it. On fast loopback
    // the playing event can otherwise hide the image before goto resolves.
    const filmRequest = /\/media\/showreel(?:-mobile)?\.(?:mp4|webm)(?:\?.*)?$/
    let startVideo
    const posterObserved = new Promise((resolve) => {
      startVideo = resolve
    })
    await p.route(filmRequest, async (route) => {
      await posterObserved
      await route.continue()
    })
    try {
      await p.goto(base, { waitUntil: 'domcontentloaded' })
      const poster = p.locator('.screen img')
      await poster.waitFor({ state: 'visible' })
      const displayed = await poster.evaluate(async (img) => {
        await img.decode()
        const bounds = img.getBoundingClientRect()
        return (
          img.complete &&
          img.naturalWidth > 0 &&
          bounds.width > 0 &&
          bounds.height > 0 &&
          !img.closest('[hidden]')
        )
      })
      assert.ok(displayed, 'the approved poster must be decoded and visible before playback')
    } finally {
      startVideo()
    }
    await p.waitForLoadState('load')
    await p.evaluate(() => document.fonts.ready)
    assert.equal(await p.locator('.sourceLine,.filmText,.hero details,.filmError').count(), 0)
    assert.match(await text(p, '.hero > p'), /AI agent.*LLM-generated CAD/)
    assert.equal(await p.locator('.filmMode,.demoKind,.benchmarkLink').count(), 0)
    assert.deepEqual(await p.locator('#navLinks a:not(.menuRepo)').allTextContents(), [
      'Gap',
      'Pipeline',
      'Studio',
      'Gallery',
      'Results',
    ])
    assert.equal(
      await p.locator('.hero a.textLink').getAttribute('href'),
      new URL('benchmark.html', base).pathname + '?group=complex&arm=C&currency=USD',
    )
    assert.equal(await text(p, '#navLinks a[href="#benchmark"]'), 'Results')
    assert.equal(await p.locator('#navLinks a[href="#eval"]').count(), 0)
    assert.doesNotMatch(await text(p, '#navLinks'), /Historical/)
    assert.equal(await p.locator('#film-summary.sr-only li').count(), 3)
    assert.equal(await p.locator('.filmSegments > span').count(), index.film.cues.length)
    assert.equal(await p.locator('.filmTime').last().innerText(), '0:14')
    assert.match(await video.getAttribute('aria-describedby'), /film-summary/)
    if (motion === reduced) {
      assert.equal(await video.getAttribute('src'), null)
      await snap(p, stem + '-home')
      if (view.width === 1440 || view.width === 1366) {
        const hero = await p.evaluate(() => ({
          titles: new Set([...document.querySelectorAll('h1 span')].map((e) => e.offsetTop)).size,
          screen: document.querySelector('.screen').getBoundingClientRect().top,
          controls: document.querySelector('.transport').getBoundingClientRect().bottom,
        }))
        assert.ok(hero.titles === 1 && hero.screen <= 300 && hero.controls <= view.height)
      } else
        assert.equal(
          await p.evaluate(
            () => new Set([...document.querySelectorAll('h1 span')].map((e) => e.offsetTop)).size,
          ),
          2,
        )
      await press(p, 'Play film')
    }
    await p.locator('video[data-visible=true]').waitFor()
    assert.equal(await p.locator('.screen img').isVisible(), false)
    const src = await video.evaluate((el) => el.currentSrc)
    assert.equal(src.includes('-mobile.'), view.width < 700)
    assert.ok(await video.evaluate((v) => v.muted && v.playsInline && v.loop && v.duration === 14))
    await press(p, 'Pause film')
    for (const [time, cue] of [
      [4.1, 1],
      [7.55, 2],
      [10.2, 3],
      [13, 4],
      [0.1, 0],
    ]) {
      await video.evaluate((v, x) => {
        v.currentTime = x
      }, time)
      await p.waitForFunction(
        (c) => document.querySelector('#caption').textContent === c,
        index.film.cues[cue].caption,
      )
      await p.waitForFunction(() => !document.querySelector('video').seeking)
      assert.equal(
        await p.locator('.filmTime').first().innerText(),
        '0:' + String(Math.floor(time)).padStart(2, '0'),
      )
      assert.ok(
        (await p.getByLabel('Film position').getAttribute('aria-valuetext')).includes(
          index.film.cues[cue].caption,
        ),
      )
      if (motion === normal && cue !== 4) await snap(p, stem + '-shot-' + cue)
    }
    assert.deepEqual([...new Set(fetched)], [src])
    await noOverflow(p)
    if (motion === normal) {
      await press(p, 'Play film')
      await p.getByRole('button', { name: 'Pause film' }).waitFor()
      await scroll(p, '#overview')
      await p.waitForFunction(() => document.querySelector('video').paused)
      await scroll(p, '#home')
      await p.waitForFunction(() => !document.querySelector('video').paused)
      await press(p, 'Pause film')
    }
    await p.getByRole('link', { name: inspect, exact: true }).click()
    await evidence(p)
    await snap(p, stem + '-studio')
    await noOverflow(p)
    if (motion === reduced) {
      assert.ok(
        await p.locator('.roundTabs button').evaluateAll((buttons) =>
          buttons.every((button) => {
            const midpoints = [...button.children].map((child) => {
              const box = child.getBoundingClientRect()
              return box.top + box.height / 2
            })
            return (
              button.scrollWidth <= button.clientWidth && Math.max(...midpoints) - Math.min(...midpoints) < 2
            )
          }),
        ),
        'Round labels must fit on one line',
      )
      const after = await orbit(p)
      await p.locator('.auditTrigger').focus()
      await p.keyboard.press('Enter')
      await p.locator('.audit[open]').waitFor()
      assert.ok(
        await p.locator('.audit').evaluate((el) => {
          const box = el.getBoundingClientRect()
          return (
            Math.abs(box.left + box.width / 2 - innerWidth / 2) < 1 &&
            Math.abs(box.top + box.height / 2 - innerHeight / 2) < 1
          )
        }),
        'Audit must be centered',
      )
      assert.doesNotMatch((await p.locator('.audit .facts').allTextContents()).join(' '), /\d+\.\d{5,}/)
      await snap(p, stem + '-audit')
      assert.match(await text(p, '.audit .score'), /Exec OK.*8\/11.*3 failed.*0 skipped/s)
      assert.match(await text(p, '.auditOrigin'), /Seeded defect.*Scripted repair.*OCCT measured/)
      assert.match(await text(p, '.audit'), /Complete program · executed independently/)
      assert.equal(await p.locator('.checkRecord').count(), frame.required)
      assert.equal(
        await p.locator('.audit .textLink').getAttribute('href'),
        new URL(cards.find((c) => c.id === flagship.case_id).trace_url, base).href.replace(
          new URL(base).origin,
          '',
        ),
      )
      await p.keyboard.press('Escape')
      assert.ok(await p.locator('.auditTrigger').evaluate((e) => e === document.activeElement))
      assert.deepEqual(await p.locator('#studio canvas').screenshot(), after)
      await press(p, 'Reset view')
      await sourceTest(p)
      await p.getByText(/View selected edit/).click()
      await wait(p, flagship.case_id, 'v21', 2)
      await p.locator('.diffCode').waitFor()
      assert.equal(await text(p, '.context'), 'R0 → R2')
      assert.equal(await text(p, '.finding'), t.rounds[2].repair_rationale.split('. ')[0] + '.')
      assert.ok(
        await p
          .locator('.diffCode > div')
          .nth(7)
          .evaluate((row) => {
            const box = row.closest('.code')
            return (
              row.getBoundingClientRect().bottom <= box.getBoundingClientRect().top + box.clientHeight - 12
            )
          }),
        'The accepted edit must clear the lower edge of the diff',
      )
      for (const line of ['--- R0.py', '+++ R2.py', ...frame.patch])
        assert.ok((await p.locator('.code').textContent()).includes(line))
      assert.doesNotMatch(await text(p, '.viewLegend'), /residual stock/)
      assert.equal(await p.locator('#studio canvas').getAttribute('data-sweep'), 'none')
      await p.locator('.code').evaluate((e) => {
        e.scrollLeft = e.scrollWidth
      })
      assert.ok(
        await p
          .locator('.code')
          .evaluate(
            (box) =>
              Math.abs(
                box.querySelector('i').getBoundingClientRect().left - box.getBoundingClientRect().left,
              ) < 2,
          ),
      )
      await snap(p, stem + '-diff-scroll')
      await p.locator('.code').evaluate((e) => {
        e.scrollLeft = 0
      })
      await scroll(p, '#studio')
      await snap(p, stem + '-edit')
      await p.locator('.sourcePane').screenshot({ path: join(folder, stem + '-diff.png') })
      if (view.width < 1120) await press(p, 'Viewer tools')
      for (const root of ['.layerBar', '.playerControls']) {
        assert.ok(
          await p.locator(root).evaluate((bar) => {
            const button = bar.querySelector('button'),
              select = bar.querySelector('select')
            return (
              button.offsetHeight === select.offsetHeight &&
              getComputedStyle(button).lineHeight === getComputedStyle(select).lineHeight
            )
          }),
          'Toolbar select and button must align',
        )
      }
      await p.getByLabel('Ghost comparison').selectOption('Parent')
      await press(p, 'X-ray')
      await press(p, 'Bounding box')
      await p.locator('.dim').first().waitFor()
      await press(p, 'Wire')
      await press(p, 'Solid')
      await press(p, 'Section')
      await press(p, 'Symmetry plane')
      await press(p, 'Reset view')
      await p.getByLabel('Playback speed').selectOption('1.5')
      await p.locator(player).focus()
      const old = Number(await p.getByLabel('Modeling step').inputValue())
      await p.keyboard.press('ArrowLeft')
      assert.equal(await p.getByLabel('Modeling step').inputValue(), String(old - 1))
      await p.keyboard.press('Space')
      await p.getByLabel('Pause steps').waitFor()
      await p.keyboard.press('Space')
      await press(p, 'Jump to terminal')
      await scroll(p, '#overview')
      assert.equal(await p.locator('.compare img[loading="eager"]').count(), 4)
      const slider = p.getByRole('slider', { name: /impeller inspection/i })
      await slider.focus()
      await p.keyboard.press('End')
      assert.equal(await slider.inputValue(), '100')
      await press(p, 'Show solid')
      assert.equal(await slider.inputValue(), '0')
      await press(p, 'Reveal cutters')
      await p.getByRole('link', { name: 'Inspect impeller', exact: true }).click()
      await wait(p, 'centrifugal_impeller')
      assert.match(await text(p, '.viewLegend'), /intended tool/)
      await scroll(p, '#gallery')
      await p.locator('.galleryGrid article').first().waitFor()
      const cardHeights = await p
        .locator('.galleryGrid article')
        .evaluateAll((cards) => cards.map((card) => card.getBoundingClientRect().height))
      assert.equal(cardHeights.length, 6)
      assert.ok(Math.max(...cardHeights) - Math.min(...cardHeights) < 1, 'Gallery cards must align')
      await p.getByLabel('Failure type').selectOption('fillet_crash')
      assert.equal(await p.locator('.galleryGrid article').count(), 1)
      assert.equal(await text(p, '.galleryGrid figure:first-child figcaption'), 'R0 · 0 / 7 passed')
      assert.equal(await text(p, '.galleryGrid .caution'), 'OCCT error · R0 prefix shown')
      assert.equal(await p.locator('.galleryTools > span').count(), 0)
      await p.getByLabel('Failure type').selectOption('all')
      await scroll(p, '#eval')
      await p.locator('#eval .modelResults').waitFor()
      assert.equal(await p.locator('.modelChoices button').count(), 9)
      assert.equal(await p.getByLabel('Task group').inputValue(), 'complex')
      assert.equal(await p.locator('.historyBatch').count(), 0)
      await p.goto(base + archive)
      await p.locator('.historyBatch').waitFor()
      await historicalTest(p, true)
      await p.getByRole('link', { name: 'View current results' }).click()
      await p.locator('#eval .modelResults').waitFor()
      assert.equal(await p.locator('#eval .historyBatch,#audit-records').count(), 0)
      const intro = p.locator('.quick > div:first-child p')
      const description = await intro.innerText()
      assert.equal(
        description,
        'Requires Python 3.11. Offline replays and local mock run with zero API keys.',
      )
      const items = await p.locator('.safeguards p').allTextContents()
      assert.equal(items.length, 4)
      assert.ok(items.every((item) => item.trim().split(/\s+/).length <= 8))
      assert.equal(
        await p.locator('.quick .textLink').getAttribute('href'),
        new URL('protocol.html', base).pathname + '#install',
      )
      // Use an in-page clipboard so the smoke suite never changes the user's clipboard.
      await p.evaluate(() =>
        Object.defineProperty(navigator, 'clipboard', {
          configurable: true,
          value: {
            writeText: async (s) => {
              window.copiedSnippet = s
            },
          },
        }),
      )
      const snippets = [
        'python -m pip install "geoassert-0.3.0-py3-none-any.whl[studio]"',
        'from geoassert.agent import mock_run',
        'geoassert trace results/plate/trace.json',
        'geoassert studio --enable-mock',
      ]
      const tabs = p.locator('.commands .tabBar button')
      assert.equal(await tabs.count(), snippets.length)
      for (const [i, signature] of snippets.entries()) {
        await tabs.nth(i).click()
        assert.equal(await intro.innerText(), description)
        const command = await text(p, '.commands pre')
        assert.ok(command.includes(signature))
        await p.locator('.commands .outline').click()
        assert.equal(await p.evaluate(() => window.copiedSnippet), command)
      }
      await tabs.first().click()
      for (const section of ['overview', 'pipeline', 'gallery', 'eval', 'quickstart']) {
        await scroll(p, '#' + section)
        await noOverflow(p)
        await snap(p, stem + '-' + section)
      }
      await scroll(p, '#home')
      assert.equal(await video.evaluate((v) => v.paused), true)
    }
    if (motion === normal && view.width === 1440) {
      await p.waitForTimeout(1300)
      for (const turn of [1, 2]) {
        await p.locator('.roundTabs button').last().click()
        await p.locator('canvas[data-sweep=active]').waitFor()
        await p.waitForTimeout(420)
        await snap(p, 'sweep-' + turn)
        await p.locator('canvas[data-sweep=done]').waitFor()
        await p.locator('.roundTabs button').first().click()
        await evidence(p)
      }
    }
    await pass(
      stem + ' film, CTA, layout and ' + (motion === reduced ? 'controls, audit, results' : 'motion'),
      { source: src.split('/').at(-1) },
    )
    await p.close()
  }

  async function history() {
    const p = await page()
    const media = []
    p.on('request', (r) => {
      if (r.url().includes('/media/')) media.push(r.url())
    })
    const old = group('recorded').cases.find((e) => e.role === 'port')
    const legacy =
      '#studio?case=' +
      old.case_id +
      '&r=0&s=' +
      (old.station.step_index - 1) +
      '&check=' +
      old.station.check_id
    await p.goto(base + legacy)
    await wait(p, old.case_id, 'recorded')
    assert.deepEqual(media, [], 'technical link fetched hero media')
    await sourceTest(p, true)
    assert.equal(
      await text(p, '.origin > span:first-child'),
      'Recorded Model Repair · gpt-6.3-astra · OCCT measured',
    )
    assert.equal(await text(p, '.origin button'), 'Back to current examples')
    await p.goto(base + '?scripted=1#studio?case=' + old.case_id + '&r=2&s=-1&tab=Repair')
    await wait(p, old.case_id, 'scripted', 2)
    assert.match(await text(p, '.rationale'), /Authored action/)
    await press(p, 'Diff')
    assert.ok((await text(p, '.code')).includes('--- R0.py'))
    const gutter = await p
      .locator('.diffCode i')
      .first()
      .evaluate((el) => {
        const box = el.closest('.code')
        box.style.maxWidth = '310px'
        box.scrollLeft = box.scrollWidth
        return {
          scroll: box.scrollLeft,
          offset: Math.abs(el.getBoundingClientRect().left - box.getBoundingClientRect().left),
        }
      })
    assert.ok(gutter.scroll > 0 && gutter.offset < 2, 'Diff line numbers must remain fixed')
    for (const flag of ['0', '1']) {
      await p.goto(base + '?scripted=' + flag)
      await p.getByRole('link', { name: inspect, exact: true }).focus()
      await p.keyboard.press('Enter')
      await evidence(p)
      assert.equal(new URL(p.url()).search, '')
      await p.reload()
      await evidence(p)
      await p.goBack()
      await p.waitForFunction((v) => location.search === '?scripted=' + v, flag)
      await p.goForward()
      await evidence(p)
    }
    await pass('legacy CTA, history, direct-entry media isolation, Repair alias, source offsets')
    for (const source of ['v21', 'recorded', 'scripted']) {
      const g = group(source)
      if (source !== 'v21') await p.goto(base + '#studio?collection=' + source)
      await wait(p, g.cases.find((e) => e.role === 'port').case_id, source)
      assert.equal(await p.getByLabel('Replay collection').count(), 0)
      if (source === 'recorded') assert.match(await text(p, '.origin'), /Recorded Model Repair/)
      const manifest = await json(g.manifest_url)
      for (const c of manifest.cases) {
        await p.getByLabel('Replay case').selectOption(c.id)
        await wait(p, c.id, source, 0)
        const m = await p.locator(ready).getAttribute('data-mesh')
        assert.ok(m.includes(c.id))
        if (c.category === 'fillet_crash') {
          assert.match(await text(p, '.warning'), /diagnostic only/)
          assert.match(await text(p, '.scopeLine'), /Unresolved/)
          await press(p, 'Technical audit')
          assert.match(
            await text(p, '.audit .score'),
            new RegExp('Not completed.*' + c.before.skipped + ' skipped', 's'),
          )
          assert.match(await text(p, '.audit'), /diagnostic prefix only.*Terminal geometry is unavailable/s)
          await press(p, 'Close technical audit')
        }
        if (c.category === 'direction_error') {
          assert.match(await text(p, '.viewLegend'), /Amber/)
          await press(p, 'Cutting tool')
          await press(p, 'Cutting tool')
        }
        if (c.category === 'symmetry_violation') assert.match(await text(p, '.viewLegend'), /bounding center/)
        if (source === 'v21') await snap(p, c.id + '-start')
        await p.locator('.roundTabs button').last().click()
        await wait(p, c.id, source, c.selected_round)
        assert.equal(await p.locator(player).getAttribute('data-scope'), 'terminal')
        assert.match(await text(p, '.decision .status'), /PASS/)
        assert.equal(await p.locator('.warning').count(), 0)
        await noOverflow(p)
      }
      await pass(source + ' · six diagnostic and selected replays')
    }
    await press(p, 'Back to current examples')
    await evidence(p)
    await p.evaluate(
      (ids) => {
        for (const id of ids) {
          location.hash = '#studio?collection=v21&case=' + id
        }
      },
      cards.map((c) => c.id),
    )
    await wait(p, cards.at(-1).id)
    await p.reload()
    await wait(p, cards.at(-1).id)
    await pass('rapid switch and restored registered case')
    await p.close()
  }

  async function failures() {
    const p = await page(views[0], reduced, true)
    for (const suffix of [
      '&invalid=1',
      '&r=88',
      '&tab=Missing',
      '&check=unknown',
      '&s=85',
      '&s=4&check=C01',
    ]) {
      await p.goto(base + '#studio?collection=v21&case=' + flagship.case_id + suffix)
      await p.getByText('Replay unavailable', { exact: true }).waitFor()
      assert.equal(await p.locator(ready).count(), 0)
      await press(p, 'Recover Studio')
      await evidence(p)
    }
    for (const path of [
      'presentation.json',
      origin.manifest_url,
      cards.find((c) => c.id === flagship.case_id).trace_url,
    ]) {
      await p.route('**/' + path, (route) => route.fulfill({ json: { invalid: true } }))
      await p.goto(base + link)
      await p.reload()
      const retry = p.locator('#studio .unavailable button')
      await retry.waitFor()
      assert.equal(await p.locator(ready).count(), 0)
      await p.unroute('**/' + path)
      await retry.click()
      await evidence(p)
    }
    await p.route('**/' + section.mesh_url, (r) => r.abort())
    await p.reload()
    await p.locator('.warning:has-text("3D unavailable")').waitFor()
    assert.ok((await p.locator('.fallback').getAttribute('src')).endsWith(section.image_url))
    await p.unroute('**/' + section.mesh_url)
    await press(p, 'Retry 3D')
    await evidence(p)
    await p
      .locator('#studio canvas')
      .evaluate((e) => e.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext())
    await p.locator('.warning:has-text("3D unavailable")').waitFor()
    await press(p, 'Retry 3D')
    await evidence(p)
    await pass(
      'invalid destinations, broken registry, manifest, trace, missing geometry and context loss recovery',
    )
    await p.close()
    const q = await page(views[2], reduced, true)
    await q.addInitScript(() => {
      const get = HTMLCanvasElement.prototype.getContext
      HTMLCanvasElement.prototype.getContext = function (type, ...rest) {
        return type.includes('webgl') ? null : get.call(this, type, ...rest)
      }
    })
    await q.goto(base + link)
    await q.locator('.warning').waitFor()
    assert.ok((await q.locator('.fallback').getAttribute('src')).endsWith(section.image_url))
    for (const name of controls) {
      const b = q.getByRole('button', { name, exact: true, includeHidden: true })
      assert.ok(await b.isDisabled())
    }
    await press(q, 'Technical audit')
    await q.locator('.audit[open]').waitFor()
    await press(q, 'Close technical audit')
    await q.getByText(/Inspect drill · Step/).click()
    await q.locator('.code mark').first().waitFor()
    assert.equal(await q.locator('.fallback').count(), 0)
    await q.getByLabel('Replay case').selectOption('planetary_housing')
    await q.getByText(/Last successful step/).waitFor()
    assert.ok((await text(q, '.reading')).includes('Unavailable'))
    await q.locator('.roundTabs button').last().click()
    await q.locator('.decision .pass').waitFor()
    await pass('WebGL-free evidence, diagnostic-only prefix, missing reading and audit')
    await q.close()
  }

  async function mediaFaults() {
    for (const mode of ['blocked', 'saveData', 'reduced', 'decode', 'failure']) {
      const p = await page(views[2], mode === 'reduced' ? reduced : normal, true)
      if (mode === 'blocked')
        await p.addInitScript(() => {
          let n = 0
          const play = HTMLMediaElement.prototype.play
          HTMLMediaElement.prototype.play = function () {
            return n++ ? play.call(this) : Promise.reject(new DOMException('Denied', 'NotAllowedError'))
          }
        })
      if (mode === 'saveData')
        await p.addInitScript(() =>
          Object.defineProperty(navigator, 'connection', { value: { saveData: true } }),
        )
      if (mode === 'decode' || mode === 'failure') await p.route('**/*.webm', (r) => r.abort())
      if (mode === 'failure') await p.route('**/*.mp4', (r) => r.abort())
      await p.goto(base)
      const video = p.locator('video')
      if (mode === 'blocked') await p.getByText('Press Play to start the film.').waitFor()
      if (['saveData', 'reduced', 'blocked'].includes(mode)) {
        await p.locator('.screen img').waitFor()
        assert.ok(await video.evaluate((v) => v.paused))
        if (mode !== 'blocked') assert.equal(await video.getAttribute('src'), null)
        await press(p, 'Play film')
      }
      const supportsFallback = await video.evaluate((v) => !!v.canPlayType('video/mp4; codecs="avc1.64002A"'))
      if (mode === 'failure' || (mode === 'decode' && !supportsFallback)) {
        await p.locator('.filmError').waitFor()
        assert.equal(await p.locator('.filmError li').count(), 3)
        await p.getByRole('link', { name: 'Inspect in Studio' }).click()
        await evidence(p)
      } else {
        await p.locator('video[data-visible=true]').waitFor()
        if (mode === 'decode') assert.ok((await video.getAttribute('src')).endsWith('.mp4'))
      }
      await pass('media · ' + mode)
      await p.close()
    }
  }

  async function evalFaults() {
    const p = await page(views[0], reduced, true)
    const path = '**/traces/mini_eval_flash.json'
    for (const mode of ['pending', 'partial', 'invalid', 'missing']) {
      await p.route(path, async (route) => {
        const d = await json('traces/mini_eval_flash.json')
        if (mode === 'missing') return route.abort()
        if (mode === 'invalid') d.overall.conditions.C.correct = 99
        if (mode === 'partial') {
          d.status = 'EVAL_PARTIAL'
          d.missing = ['T01:A']
          d.overall.conditions.A.missing++
          d.overall.conditions.A.attempted--
          d.overall.conditions.A.attempted_by[0]--
          d.overall.conditions.A.correct--
        }
        return route.fulfill({
          json:
            mode === 'pending'
              ? {
                  schema_version: d.schema_version,
                  status: 'EVAL_PENDING',
                  protocol_version: d.protocol_version,
                  provenance: 'fixture',
                }
              : d,
        })
      })
      await p.goto(base + archive)
      await p.reload()
      await p.locator('.resultView').waitFor()
      await press(p, 'DeepSeek V4.1 Flash')
      await p.locator('#eval .unavailable').waitFor()
      assert.equal(await p.locator('.bar,.metrics').count(), 0)
      if (mode === 'partial') assert.match(await text(p, '#eval'), /T01:A/)
      if (mode === 'pending') assert.match(await text(p, '#eval'), /EVAL PENDING/)
      await p.unroute(path)
      if (mode === 'missing') {
        await press(p, 'Retry results')
        await p.locator('.resultView').waitFor()
      }
    }
    await pass('pending, partial, invalid and missing score files · no stale bars')
    await p.close()
  }
  async function provider() {
    const p = await page(views[0], reduced)
    let reconnect = false,
      posts = 0
    await p.route('**/api/run', async (route) => {
      const response = await route.fetch()
      posts++
      const body = (await response.text()).split('\n\n').slice(0, 3).join('\n\n') + '\n\n'
      await route.fulfill({ status: 200, contentType: 'text/event-stream', body })
    })
    p.on('request', (r) => {
      if (r.url().endsWith('/events?after=3')) reconnect = true
    })
    await p.goto(base)
    await p.locator('header').getByRole('button', { name: 'Local Studio' }).click()
    const field = p.locator('.providerField')
    await field.waitFor()
    for (const view of [views[0], views[2], views[0]]) {
      await p.setViewportSize(view)
      const rect = await field.locator('select').boundingBox(),
        icon = await field.locator('svg').boundingBox()
      assert.ok(Math.abs(rect.y + rect.height / 2 - icon.y - icon.height / 2) < 1)
      await snap(p, 'provider-' + view.width)
    }
    await press(p, 'Run example')
    await p.getByRole('button', { name: 'Inspect local result' }).click({ timeout: 90000 })
    await p.locator(ready).waitFor()
    assert.ok((await p.locator(ready).getAttribute('data-mesh')).includes('terminal'))
    assert.ok(p.url().endsWith('#studio'))
    assert.match(await text(p, '.brief'), /12 mm/)
    assert.equal(await text(p, '.origin > span:first-child'), 'Local mock · OCCT measured')
    await press(p, 'Back to current examples')
    await evidence(p)
    assert.ok(reconnect && posts === 1)
    await pass('loopback mock · provider alignment, stream recovery and no resubmission')
    await p.unroute('**/api/run')
    await p.locator('header').getByRole('button', { name: 'Local Studio' }).click()
    await press(p, 'Run example')
    await p.getByRole('button', { name: 'Cancel', exact: true }).click({ timeout: 15000 })
    await p.locator('dialog[open] pre').filter({ hasText: 'cancelled' }).waitFor({ timeout: 30000 })
    await press(p, 'Close')
    await pass('loopback mock cancellation')
    await p.close()
  }
  async function narrow() {
    for (const viewport of [
      { width: 720, height: 450 },
      { width: 320, height: 670 },
    ]) {
      const p = await page(viewport, reduced)
      await p.goto(base)
      await p.locator('h1').waitFor()
      await noOverflow(p)
      await press(p, 'Menu')
      assert.ok(await p.evaluate(() => !!document.activeElement.closest('#navLinks')))
      await p.keyboard.press('Escape')
      await p.getByRole('link', { name: inspect, exact: true }).click()
      await evidence(p)
      await noOverflow(p)
      await snap(p, 'narrow-' + viewport.width)
      await p.close()
    }
    await pass('320 px reflow and 200% desktop CSS viewport')
  }
  async function transport() {
    const p = await page()
    const media = JSON.parse(await readFile('approved-media.json', 'utf8'))
    for (const [name, record] of Object.entries(media.files)) {
      const resp = await p.request.get(base + name, { headers: { Range: 'bytes=64-127' } })
      assert.equal(resp.status(), 206)
      const ext = name.split('.').at(-1)
      assert.equal(resp.headers()['content-type'].split(';')[0], (ext === 'webp' ? 'image/' : 'video/') + ext)
      assert.equal(resp.headers()['content-range'], 'bytes 64-127/' + record.bytes)
      assert.equal((await resp.body()).length, 64)
    }
    await pass('registered media MIME types, byte ranges and exact lengths')
    await p.close()
  }
  async function visibility() {
    const p = await page(views[0], normal)
    await p.goto(base)
    await p.locator('video[data-visible=true]').waitFor()
    const setHidden = (hidden) =>
      p.evaluate((hidden) => {
        Object.defineProperty(document, 'hidden', { value: hidden, configurable: true })
        document.dispatchEvent(new Event('visibilitychange'))
      }, hidden)
    await setHidden(true)
    await p.waitForFunction(() => document.querySelector('video').paused)
    await setHidden(false)
    await p.waitForFunction(() => !document.querySelector('video').paused)
    await press(p, 'Pause film')
    await setHidden(true)
    await setHidden(false)
    await p.waitForTimeout(200)
    assert.ok(await p.locator('video').evaluate((v) => v.paused))
    await p.getByRole('link', { name: inspect, exact: true }).click()
    await evidence(p)
    await press(p, 'Section')
    await scroll(p, '#home')
    await p.getByRole('link', { name: inspect, exact: true }).click()
    await evidence(p)
    await p.close()
    await pass('hidden-tab pause fixture, manual pause and repeated CTA restore')
  }
  async function sectionMotion() {
    const tall = await page({ width: 1440, height: 972 }, normal)
    await tall.goto(base)
    await tall.locator('#overview[data-enter=pending]').waitFor({ state: 'attached' })
    await tall.evaluate(async () => {
      await document.fonts.ready
      window.gapEntries = 0
      document.querySelector('#overview').addEventListener('animationstart', (e) => {
        if (e.animationName === 'rise') window.gapEntries++
      })
      window.scrollBy(0, 320)
    })
    await tall.waitForFunction(() => window.gapEntries === 1)
    await tall.close()
    for (const motion of [normal, reduced]) {
      const p = await page(views[0], motion)
      await p.goto(base)
      await p.locator('.hero h1').waitFor()
      const target = p.locator('#pipeline')
      await target.evaluate((el) => {
        window.entrances = 0
        el.addEventListener('animationstart', (e) => {
          if (e.animationName === 'rise' && e.target === el) window.entrances++
        })
      })
      const enter = () =>
        target.evaluate((el) =>
          window.scrollTo({
            top: scrollY + el.getBoundingClientRect().top - innerHeight * 0.5,
            behavior: 'instant',
          }),
        )
      if (motion === normal) await p.locator('#pipeline[data-enter=pending]').waitFor({ state: 'attached' })
      await enter()
      if (motion === normal) {
        await p.waitForFunction(() => window.entrances === 1)
        await p.waitForFunction(() => !document.querySelector('#pipeline').dataset.enter)
      }
      assert.equal(await target.evaluate((el) => getComputedStyle(el).opacity), '1')
      await scroll(p, '#home')
      await enter()
      await p.waitForTimeout(160)
      assert.equal(await p.evaluate(() => window.entrances), motion === normal ? 1 : 0)
      await p.goto(base + '#eval?model=qwen4-max&group=pressure')
      await p.locator('.matrixGrid').waitFor()
      assert.equal(await p.locator('#eval').evaluate((el) => getComputedStyle(el).opacity), '1')
      await p.close()
    }
    await pass('One entrance on scroll, immediate deep links and reduced-motion fallback')
  }
  async function defectReveal() {
    const p = await page(views[0], normal)
    const entry = origin.cases.find((e) => e.role === 'cutters')
    let release
    const pending = new Promise((done) => {
      release = done
    })
    await p.route('**/' + entry.gap.after_url, async (r) => {
      await pending
      await r.continue()
    })
    const boxes = p.locator('.compare input')
    const first = boxes.first(),
      second = boxes.last()
    await p.goto(base + '#overview', { waitUntil: 'domcontentloaded' })
    await first.waitFor()
    await p.waitForFunction(() => +document.querySelectorAll('.compare input')[1].value > 4)
    assert.equal(await first.inputValue(), '0', 'Wait for both image layers')
    release()
    await p.waitForFunction(() => +document.querySelector('.compare input').value > 12)
    const before = +(await first.inputValue())
    await p.waitForTimeout(140)
    assert.ok(+(await first.inputValue()) > before)
    await snap(p, 'gap-auto')
    const box = await first.boundingBox()
    const y = box.y + box.height / 2
    await p.mouse.move(box.x + 0.52 * box.width, y)
    await p.mouse.down()
    await p.mouse.move(box.x + 0.27 * box.width, y, { steps: 8 })
    await p.mouse.up()
    const held = +(await first.inputValue())
    assert.ok(Math.abs(held - 27) < 1.5)
    await p.waitForFunction(() => +document.querySelectorAll('.compare input')[1].value === 100)
    assert.equal(+(await first.inputValue()), held, 'Manual drag must not be overwritten')
    await snap(p, 'gap-drag')
    await second.focus()
    await p.keyboard.press('Home')
    assert.equal(await second.inputValue(), '0')
    await p.keyboard.press('ArrowRight')
    assert.ok(+(await second.inputValue()) > 0)
    await p.keyboard.press('End')
    assert.equal(await second.inputValue(), '100')
    await scroll(p, '#home')
    await scroll(p, '#overview')
    assert.equal(+(await first.inputValue()), held)
    assert.equal(await second.inputValue(), '100')
    await p.close()

    const phone = await page(views[2], normal)
    const cdp = await phone.context().newCDPSession(phone)
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 2 })
    await phone.goto(base + '#overview')
    const handles = phone.locator('.compare input')
    await phone.waitForFunction(() => +document.querySelector('.compare input')?.value > 6)
    assert.equal(
      await handles.last().inputValue(),
      '0',
      'Below-fold bracket should wait for its own viewport',
    )
    const touchBox = await handles.first().boundingBox()
    const touch = (type, x) =>
      cdp.send('Input.dispatchTouchEvent', {
        type,
        touchPoints:
          x === null ? [] : [{ x: touchBox.x + x * touchBox.width, y: touchBox.y + touchBox.height / 2 }],
      })
    await touch('touchStart', 0.38)
    for (const x of [0.42, 0.54, 0.66, 0.74, 0.81]) await touch('touchMove', x)
    await touch('touchEnd', null)
    const taken = +(await handles.first().inputValue())
    assert.ok(Math.abs(taken - 81) < 2, 'Touch drag takes control')
    await handles.last().evaluate((el) => el.scrollIntoView({ block: 'center', behavior: 'instant' }))
    await phone.waitForFunction(() => +document.querySelectorAll('.compare input')[1].value > 4)
    await snap(phone, 'gap-mobile')
    await phone.waitForFunction(() => +document.querySelectorAll('.compare input')[1].value === 100)
    assert.equal(+(await handles.first().inputValue()), taken)
    await phone.reload()
    await handles.first().waitFor()
    const rect = await handles.first().boundingBox()
    const startY = await phone.evaluate(() => scrollY)
    for (let i = 0; i <= 8; i++) {
      await cdp.send('Input.dispatchTouchEvent', {
        type: i ? 'touchMove' : 'touchStart',
        touchPoints: [{ x: rect.x + rect.width * 0.6, y: rect.y + rect.height * 0.75 - i * 9 }],
      })
      await phone.waitForTimeout(30)
    }
    await touch('touchEnd', null)
    await phone.waitForFunction((y) => scrollY > y, startY)
    await phone.waitForFunction(() => +document.querySelector('.compare input').value === 100)
    await phone.close()
    await pass(
      'Two independent defect reveals, delayed images, mouse and touch takeover, keyboard and no replay',
    )
  }
  const tasks = {
    states: async () => {
      await exceptionalStates(browser, t, index)
      await pass(
        'isolated failed terminal, ambiguous operation, UNVERIFIED, invalid output and PASS fallback fixtures',
      )
    },
    transport,
    benchmark: () => benchmark({ base, browser, folder, report, pass }),
    visibility,
    sectionMotion,
    defectReveal,
    layout: async () => {
      for (const view of views) for (const mode of [reduced, normal]) await layout(view, mode)
    },
    history,
    failures,
    mediaFaults,
    evalFaults,
    narrow,
    ...(local ? { provider } : {}),
  }
  try {
    const filter = process.env.STUDIO_TEST
    for (const [name, task] of Object.entries(tasks))
      if (!filter || filter.split(',').includes(name)) await task()
    assert.ok(report.checks.length > 0)
    assert.deepEqual(report.errors, [])
    await pass('no unexpected console errors, external requests or static API access')
  } catch (err) {
    for (const p of opened)
      if (!p.isClosed()) {
        console.log('Failure at', p.url(), report.errors)
        await snap(p, 'failure').catch(() => {})
      }
    throw err
  }
})
