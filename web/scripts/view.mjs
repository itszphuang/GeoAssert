// Browser sign-off of the staged site, including computed (composited) colors.
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { environment, ready, views, link } from './testing.mjs'

function contrast() {
  const rgb = (s) => s.match(/[\d.]+/g)?.map(Number) ?? [0, 0, 0, 0]
  const mix = (front, back) =>
    front.slice(0, 3).map((c, i) => c * (front[3] ?? 1) + back[i] * (1 - (front[3] ?? 1)))
  const light = (c) =>
    c
      .map((v) => v / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
      .reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0)
  const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
  const bg = (e) => {
    const fill = rgb(getComputedStyle(e).backgroundColor)
    return e.parentElement && (fill[3] ?? 1) < 1 ? mix(fill, bg(e.parentElement)) : fill
  }
  const tested = new Map()
  for (const el of document.querySelectorAll('body *')) {
    if (
      !el.getClientRects().length ||
      el.closest(':disabled,option,svg,[hidden]') ||
      ![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
    )
      continue
    const s = getComputedStyle(el)
    if (s.visibility === 'hidden') continue
    const behind = bg(el),
      front = mix(rgb(s.color), behind),
      size = parseFloat(s.fontSize)
    const target = size >= 24 || (size >= 18.67 && Number(s.fontWeight) >= 700) ? 3 : 4.5
    const actual = ratio(light(front), light(behind))
    const key = front.join(',') + ' / ' + behind.join(',') + ' / ' + target
    if (!tested.has(key))
      tested.set(key, {
        foreground: front,
        background: behind,
        actual,
        target,
        example: el.textContent.trim().slice(0, 50),
        pass: actual >= target,
      })
  }
  const css = getComputedStyle(document.documentElement)
  const outlines = ['--control', '--muted', '--ink', '--pass', '--faultInk', '--caution'].map((key) => {
    const hex = css.getPropertyValue(key).trim()
    const color = hex
      .slice(1)
      .match(/.{2}/g)
      .map((s) => parseInt(s, 16))
    const actual = Math.min(ratio(light(color), 1), ratio(light(color), light([245, 247, 249])))
    return { role: key, target: 3, actual, pass: actual >= 3 }
  })
  return [...tested.values(), ...outlines]
}

await environment('accessibility', async ({ base, browser, folder, pass, report }) => {
  report.contrast = []
  for (const viewport of [...views, { width: 720, height: 450 }]) {
    const zoom = viewport.width === 720
    const p = await browser.newPage({ viewport, reducedMotion: 'reduce', deviceScaleFactor: zoom ? 2 : 1 })
    p.setDefaultTimeout(12000)
    p.on('pageerror', (e) => report.errors.push(e.message))
    await p.goto(base)
    await p.locator('.screen img').waitFor()
    await p.evaluate(() => document.fonts.ready)
    await p.keyboard.press('Tab')
    assert.equal(await p.evaluate(() => document.activeElement.textContent), 'Skip to Studio')
    assert.ok(await p.evaluate(() => parseFloat(getComputedStyle(document.activeElement).outlineWidth) >= 2))
    await p.keyboard.press('Enter')
    await p.locator(ready).waitFor()
    await p.locator('.player').focus()
    await p.keyboard.press('ArrowLeft')
    await p.getByLabel('Jump to terminal').focus()
    await p.keyboard.press('Enter')
    await p.getByLabel('Inspect a check').selectOption('C01')
    await p.locator(ready).waitFor()
    await p.locator('.auditTrigger').focus()
    await p.keyboard.press('Enter')
    await p.locator('.audit[open]').waitFor()
    assert.ok(await p.evaluate(() => !!document.activeElement.closest('dialog')))
    await p.keyboard.press('Escape')
    assert.ok(await p.locator('.auditTrigger').evaluate((e) => e === document.activeElement))
    await p.goto(base + link)
    await p.locator(ready).waitFor()
    await p.getByText(/Inspect drill · Step/).click()
    await p.locator('.code mark').first().waitFor()
    await p.waitForTimeout(380)
    const rows = await p.evaluate(contrast)
    await p.getByRole('button', { name: 'Technical audit' }).click()
    rows.push(...(await p.evaluate(contrast)))
    await p.keyboard.press('Escape')
    for (const id of [
      'home',
      'overview',
      'pipeline',
      'studio',
      'gallery',
      'benchmark',
      'eval',
      'quickstart',
    ]) {
      const section = p.locator('#' + id)
      await section.evaluate((e) => e.scrollIntoView({ behavior: 'instant' }))
      if (id === 'benchmark') await p.locator('.nineGrid').waitFor()
      if (id === 'eval') {
        await p.locator('.bar').first().waitFor()
        const choices = p.locator('.modelChoices button')
        assert.equal(await choices.count(), 9)
        await choices.first().focus()
        await p.keyboard.press('ArrowLeft')
        assert.ok(
          await choices.last().evaluate((b) => b === document.activeElement && b.ariaPressed === 'true'),
        )
        await p.keyboard.press('ArrowRight')
        assert.ok(
          await choices.first().evaluate((b) => b === document.activeElement && b.ariaPressed === 'true'),
        )
        await p.keyboard.press('ArrowRight')
      }
      await p.waitForTimeout(150)
      assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), viewport.width)
      const small = await section.evaluate((root) =>
        [...root.querySelectorAll('button,select,a')]
          .filter(
            (el) =>
              el.getClientRects().length &&
              !el.matches(':disabled') &&
              !el.closest('[hidden]') &&
              el.getBoundingClientRect().height < 38,
          )
          .map((el) => el.textContent),
      )
      assert.deepEqual(small, [])
      if (id === 'eval') rows.push(...(await p.evaluate(contrast)))
      if (zoom) await p.screenshot({ path: join(folder, '200pct-' + id + '.png') })
    }
    await p.goto(base + '#eval?batch=paired-2.1')
    await p.getByRole('button', { name: 'Review protocol and records' }).click()
    await p.locator('.tableScroll').waitFor()
    rows.push(...(await p.evaluate(contrast)))
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), viewport.width)
    assert.deepEqual(
      await p
        .locator('#eval button, #eval select, #eval a')
        .evaluateAll((els) =>
          els
            .filter(
              (el) =>
                el.getClientRects().length &&
                !el.matches(':disabled') &&
                !el.closest('[hidden]') &&
                el.getBoundingClientRect().height < 38,
            )
            .map((el) => el.textContent),
        ),
      [],
    )
    await p.goto(base + 'benchmark.html')
    await p.locator('.taskRows button').first().waitFor()
    await p.keyboard.press('Tab')
    assert.equal(await p.evaluate(() => document.activeElement.textContent), 'Skip to benchmark')
    await p.keyboard.press('Enter')
    await p.getByRole('combobox', { name: 'Strategy', exact: true }).focus()
    await p.keyboard.press('Home')
    await p.keyboard.press('Enter')
    await p.waitForFunction(
      () =>
        document.querySelector('.filterRow select:nth-of-type(1)') &&
        new URL(location.href).searchParams.get('arm') === 'A',
    )
    rows.push(...(await p.evaluate(contrast)))
    const record = p.locator('.taskRows button').first()
    await record.focus()
    await p.keyboard.press('Enter')
    await p.locator('.benchDialog[open]').waitFor()
    assert.ok(await p.evaluate(() => !!document.activeElement.closest('dialog')))
    rows.push(...(await p.evaluate(contrast)))
    await p.keyboard.press('Escape')
    await p.locator('.benchDialog[open]').waitFor({ state: 'detached' })
    await p.waitForFunction(() => document.activeElement === document.querySelector('.taskRows button'))
    assert.ok(await record.evaluate((e) => e === document.activeElement))
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), viewport.width)
    if (zoom) await p.screenshot({ path: join(folder, '200pct-benchmark-tasks.png') })
    const unique = [...new Map(rows.map((r) => [JSON.stringify(r), r])).values()]
    report.contrast.push({ viewport, deviceScaleFactor: zoom ? 2 : 1, results: unique })
    if (zoom) {
      const cdp = await p.context().newCDPSession(p)
      await cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: 2 })
      assert.equal(await p.evaluate(() => visualViewport.scale), 2)
      await p.screenshot({ path: join(folder, 'viewport-zoom-2x.png') })
      await cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 })
      await cdp.detach()
    }
    await p.goto(base + link)
    await p.locator(ready).waitFor()
    await p.locator('#studio').evaluate((e) => e.scrollIntoView())
    await p.evaluate(() => {
      document.documentElement.style.filter = 'grayscale(1)'
    })
    await p.screenshot({ path: join(folder, 'gray-' + viewport.width + '.png') })
    await pass(viewport.width + ' keyboard navigation, control dimensions, focus return and reflow', {
      colors: unique.length,
    })
    await p.close()
  }
  const bad = report.contrast.flatMap((s) => s.results.filter((r) => !r.pass))
  assert.deepEqual(report.errors, [])
  assert.deepEqual(bad, [])
  await pass('composited text and primary outline contrast')
})
