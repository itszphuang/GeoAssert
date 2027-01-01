// Chromium / loopback measurements. No hosted Pages or physical-phone claim.
import { environment, views, ready, link, flagship } from './testing.mjs'
import { writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import assert from 'node:assert/strict'

function stats(values) {
  const a = values.filter(Number.isFinite).sort((x, y) => x - y)
  const mid = Math.floor(a.length / 2)
  return {
    n: a.length,
    median: a.length ? (a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2) : null,
    p95: a[Math.ceil(a.length * 0.95) - 1] ?? null,
    max: a.at(-1) ?? null,
  }
}
function instrument() {
  performance.setResourceTimingBufferSize(1000)
  const timing = (window.times = {})
  document.addEventListener(
    'click',
    (e) => {
      if (e.target.closest('.hero .primary')) timing.click = performance.now()
    },
    true,
  )
  function tick() {
    const img = document.querySelector('.screen img')
    const cta = document.querySelector('.hero a.primary')
    const action = cta?.getBoundingClientRect()
    if (
      !timing.firstUseful &&
      img?.complete &&
      img.naturalWidth &&
      document.querySelector('h1') &&
      action &&
      action.width &&
      document.elementFromPoint(action.x + 10, action.y + 12)?.closest('a') === cta
    ) {
      timing.firstUseful = performance.now()
      timing.poster = img.currentSrc
    }
    const canvas = document.querySelector('[data-ready=yes][data-layer=OCCT] canvas')
    const evidence = document.querySelector(
      '.player[data-source=v21][data-round="0"][data-scope=terminal] .reading',
    )
    if (
      !timing.orbitable &&
      canvas &&
      canvas.clientWidth > 0 &&
      getComputedStyle(canvas).visibility === 'visible' &&
      evidence?.textContent.includes('mm³') &&
      document.querySelector('.viewLegend')?.textContent.includes('residual stock')
    ) {
      timing.orbitable = performance.now()
      timing.mesh = canvas.parentElement.dataset.mesh
      timing.check = document.querySelector('.player').dataset.check
      return
    }
    requestAnimationFrame(tick)
  }
  tick()
  function video() {
    const v = document.querySelector('video')
    if (!v) return requestAnimationFrame(video)
    v.requestVideoFrameCallback?.((now, meta) => {
      timing.firstVideoFrame = now
      timing.firstVideoTime = meta.mediaTime
    })
  }
  video()
}
function resources() {
  return [...performance.getEntriesByType('navigation'), ...performance.getEntriesByType('resource')].map(
    (r) => ({
      path: new URL(r.name).pathname,
      start: r.startTime,
      end: r.responseEnd,
      body: r.encodedBodySize,
      transfer: r.transferSize,
      initiator: r.initiatorType,
      delivery: r.deliveryType,
    }),
  )
}
function totals(rows) {
  const group = {}
  let bytes = 0,
    body = 0
  for (const r of rows) {
    const ext = r.path.split('.').at(-1)
    const type = ['webm', 'mp4'].includes(ext)
      ? 'video'
      : ext === 'glb'
        ? 'mesh'
        : ext === 'woff2'
          ? 'fonts'
          : ext === 'json'
            ? 'data'
            : ['webp', 'svg'].includes(ext)
              ? 'images'
              : ['js', 'css'].includes(ext)
                ? 'code'
                : 'document'
    const item = (group[type] ??= { requests: 0, transfer: 0, encoded: 0 })
    item.requests++
    item.transfer += r.transfer
    item.encoded += r.body
    bytes += r.transfer
    body += r.body
  }
  return { requests: rows.length, transfer: bytes, encoded: body, group }
}
await environment('performance', async ({ base, browser, folder, report, pass, persist }) => {
  report.network = 'Loopback, no throttling, isolated Chromium contexts with HTTP cache disabled.'
  report.scope =
    'Desktop headless Chromium. Smaller viewports are emulated. Physical mobile devices, hosted Pages, other browsers and human task timing untested.'
  ;((report.cold = []), (report.first = []), (report.video = []))
  async function fresh(viewport, reduce = true) {
    const p = await browser.newPage({
      viewport,
      deviceScaleFactor: 1,
      reducedMotion: reduce ? 'reduce' : 'no-preference',
    })
    const dev = await p.context().newCDPSession(p)
    await dev.send('Network.enable')
    await dev.send('Network.setCacheDisabled', { cacheDisabled: true })
    p.on('pageerror', (e) => report.errors.push(e.message))
    await p.addInitScript(instrument)
    return p
  }
  report.benchmark = []
  for (const viewport of [views[0], views[2]]) {
    const runs = []
    for (let i = 0; i < 5; i++) {
      const p = await fresh(viewport)
      await p.goto(base + 'benchmark.html', { waitUntil: 'commit' })
      await p.waitForFunction(() => document.querySelectorAll('.graphList button').length === 9)
      const comparison = await p.evaluate(() => performance.now())
      await p.locator('.taskRows button').first().waitFor()
      const records = await p.evaluate(() => performance.now())
      const resourcesLoaded = await p.evaluate(resources)
      assert.equal(resourcesLoaded.filter((r) => r.path.endsWith('.json')).length, 2)
      assert.ok(!resourcesLoaded.some((r) => /\.(glb|mp4|webm)$|\/api\//.test(r.path)))
      const delay = await p.evaluate(async () => {
        const before = performance.now()
        document.querySelector('.currencyToggle button:last-child').click()
        await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
        if (document.querySelector('.currencyToggle button[aria-pressed=true]').textContent !== 'CNY')
          throw Error('Currency not updated')
        return performance.now() - before
      })
      runs.push({ comparison, records, delay, transfer: totals(resourcesLoaded) })
      await p.close()
    }
    const summary = {
      viewport,
      comparison: stats(runs.map((r) => r.comparison)),
      records: stats(runs.map((r) => r.records)),
      currency: stats(runs.map((r) => r.delay)),
    }
    report.benchmark.push({ ...summary, runs })
    await pass('Benchmark cold navigation and currency conversion', summary)
  }
  const desktop = views[0]
  for (let i = 0; i < 5; i++) {
    const p = await fresh(desktop)
    const result = { viewport: desktop, ok: false }
    try {
      await p.goto(base + link, { waitUntil: 'commit' })
      await p.waitForFunction(() => !!window.times.orbitable, null, { timeout: 16000 })
      const timing = await p.evaluate(() => window.times)
      Object.assign(result, timing)
      assert.equal(timing.mesh, flagship.sections[0].mesh_url)
      assert.equal(timing.check, flagship.station.check_id)
      const panel = p.locator(ready + ' canvas')
      const b = await panel.boundingBox()
      const first = await panel.screenshot()
      await p.mouse.move(b.x + b.width * 0.38, b.y + b.height * 0.55)
      await p.mouse.down()
      await p.mouse.move(b.x + b.width * 0.6, b.y + b.height * 0.43, { steps: 6 })
      await p.mouse.up()
      await p.waitForTimeout(100)
      assert.notDeepEqual(first, await panel.screenshot())
      const paths = await p.evaluate(resources)
      result.downloads = totals(paths)
      result.inspection = totals(
        paths.filter(
          (r) =>
            r.path.includes('/models/') || r.path.includes('/inspection/') || r.path.includes('/traces/'),
        ),
      )
      result.resources = paths
      assert.equal(paths.filter((x) => x.path.includes('/media/')).length, 0)
      result.ok = true
    } catch (e) {
      result.error = e.message
    }
    report.cold.push(result)
    await p.close()
    await persist()
  }
  report.direct = stats(report.cold.filter((r) => r.ok).map((r) => r.orbitable))
  await pass('five cold technical entries', {
    ...report.direct,
    met: report.direct.n === 5 && report.direct.median < 900,
  })
  for (const viewport of views) {
    const p = await fresh(viewport)
    const result = { viewport, ok: false }
    try {
      await p.goto(base, { waitUntil: 'commit' })
      await p.waitForFunction(() => !!window.times.firstUseful)
      await p.waitForTimeout(450)
      const initial = await p.evaluate(resources)
      const start = await p.evaluate(() => window.times.firstUseful)
      const early = initial.filter((r) => r.start <= start)
      result.firstUseful = start
      result.early = totals(early)
      result.initial = totals(initial)
      result.requests = initial
      await p.locator('.hero .primary').click()
      await p.waitForFunction(() => !!window.times.orbitable)
      const timing = await p.evaluate(() => window.times)
      result.clickToInspection = timing.orbitable - timing.click
      await p.waitForTimeout(220)
      result.afterClick = totals((await p.evaluate(resources)).filter((r) => r.start >= timing.click))
      await p.getByRole('button', { name: /View selected edit/ }).click()
      await p.locator('.player[data-round="2"] .viewport[data-ready=yes][data-layer=OCCT]').waitFor()
      await p.locator('.diffCode').waitFor()
      assert.match(await p.locator('.decision .status').innerText(), /PASS/)
      assert.match(await p.locator('.reading dd').last().innerText(), /^0 mm³$/)
      assert.match(await p.locator('.changeSummary').innerText(), /depth=12/)
      result.automatedWalkthrough = {
        start: 'Navigation',
        end: 'Selected terminal, parent diff and zero residual visible',
        ms: await p.evaluate(() => performance.now()),
        humanTiming: 'untested',
      }
      result.ok = true
    } catch (e) {
      result.error = e.message
    }
    report.first.push(result)
    await p.close()
    await pass(viewport.width + ' first paint and CTA', {
      ms: result.firstUseful,
      bytes: result.initial?.transfer,
      click: result.clickToInspection,
      met: result.ok && result.firstUseful < 1000 && result.initial.transfer <= 1000000,
    })
  }
  const p = await fresh(desktop)
  await p.goto(base + link)
  await p.waitForFunction(() => !!window.times.orbitable)
  const canvas = p.locator(ready + ' canvas')
  const b = await canvas.boundingBox()
  await canvas.evaluate((el) =>
    el.addEventListener(
      'pointerdown',
      (ev) => {
        window.pointer = ev.pointerId
      },
      { once: true },
    ),
  )
  await p.mouse.move(b.x + b.width * 0.6, b.y + b.height / 2)
  await p.mouse.down()
  const orbit = await p.evaluate(async () => {
    const canvas = document.querySelector('.viewport canvas'),
      rect = canvas.getBoundingClientRect()
    const gl = canvas.getContext('webgl2')
    const gpu = gl.getParameter(
      gl.getExtension('WEBGL_debug_renderer_info')?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER,
    )
    const samples = [],
      id = window.pointer
    // Trigger real OrbitControls via the active pointer. Log only callbacks in
    // which the application actually drew indexed geometry to this canvas.
    let painted = false
    const draw = gl.drawElements.bind(gl)
    gl.drawElements = (...args) => {
      painted = true
      return draw(...args)
    }
    const begin = performance.now()
    await new Promise((resolve) => {
      function rotate() {
        const now = performance.now(),
          elapsed = now - begin,
          t = (elapsed / 10000) * Math.PI * 2
        if (painted) {
          samples.push(now)
          painted = false
        }
        if (elapsed >= 10000) return resolve()
        canvas.dispatchEvent(
          new PointerEvent('pointermove', {
            pointerId: id,
            pointerType: 'mouse',
            buttons: 1,
            clientX: rect.x + rect.width * (0.5 + 0.1 * Math.cos(t)),
            clientY: rect.y + rect.height * (0.5 + 0.05 * Math.sin(t)),
            bubbles: true,
          }),
        )
        requestAnimationFrame(rotate)
      }
      requestAnimationFrame(rotate)
    })
    return {
      gpu,
      dpr: devicePixelRatio,
      drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight],
      antialias: gl.getContextAttributes().antialias,
      elapsed: performance.now() - begin,
      frames: samples.length,
      intervals: samples.slice(1).map((x, i) => x - samples[i]),
    }
  })
  await p.mouse.up()
  await p.close()
  report.orbit = {
    ...orbit,
    viewport: desktop,
    mode: 'Solid, OCCT XZ section, visible stock, pointer orbit',
    ms: stats(orbit.intervals),
    fps: (1000 * orbit.frames) / orbit.elapsed,
    over33ms: orbit.intervals.filter((v) => v > 33.34).length,
    over50ms: orbit.intervals.filter((v) => v > 50).length,
  }
  await pass('10-second section orbit', { fps: report.orbit.fps, ms: report.orbit.ms, gpu: orbit.gpu })
  for (const viewport of [desktop, views[2]]) {
    const p = await fresh(viewport, false)
    const result = { viewport, ok: false, failedStarts: 0 },
      urls = new Set()
    p.on('request', (r) => {
      if (/\.(mp4|webm)$/.test(r.url())) urls.add(r.url())
    })
    try {
      await p.goto(base, { waitUntil: 'commit' })
      await p.waitForFunction(() => !!window.times.firstVideoFrame, null, { timeout: 10000 })
      await p.waitForTimeout(14100)
      Object.assign(
        result,
        await p.evaluate(() => {
          const video = document.querySelector('video'),
            q = video.getVideoPlaybackQuality()
          return {
            src: video.currentSrc,
            videoWidth: video.videoWidth,
            mediaTime: video.currentTime,
            totalFrames: q.totalVideoFrames,
            dropped: q.droppedVideoFrames,
            corrupt: q.corruptedVideoFrames,
            ...window.times,
          }
        }),
      )
      const fetched = await p.evaluate(resources)
      result.sources = [...urls]
      result.transfer = totals(fetched.filter((r) => r.path.match(/\.(mp4|webm)$/)))
      result.throughFirstUseful = totals(fetched.filter((r) => r.start <= result.firstUseful))
      result.preVideo = totals(
        fetched.filter((r) => r.start <= result.firstUseful && !r.path.match(/\.(mp4|webm)$/)),
      )
      result.resourceLog = fetched
      result.ok = urls.size === 1 && result.totalFrames > 0
    } catch (e) {
      result.error = e.message
      result.failedStarts = 1
    }
    report.video.push(result)
    await p.close()
    await pass(viewport.width + ' video decode', {
      first: result.firstVideoFrame,
      frames: result.totalFrames,
      dropped: result.dropped,
      sources: urls.size,
    })
  }
  await writeFile(join(folder, 'performance-raw.json'), JSON.stringify(report, null, 2))
  assert.equal(report.direct.n, 5)
  assert.ok(report.first.every((r) => r.ok) && report.video.every((r) => r.ok) && report.orbit.frames > 0)
  assert.deepEqual(report.errors, [])
})
