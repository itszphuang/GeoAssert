// Usage from web/: node scripts/posters.mjs ../.cache/v21/showcase [--prototype]
import { join, resolve } from 'node:path'
import { capture, json, reader, save } from './capture.mjs'

const proto = process.argv.includes('--prototype')
if (!process.argv[2]) throw Error('Pass a staging directory')
const stage = resolve(process.argv[2])
const root = join(stage, proto ? 'prototype' : 'public')
const groups = proto
  ? [await json(join(stage, 'preview.json'))]
  : (await json(join(stage, 'draft.json'))).collections
await capture('scripts/thumbnail.js', async (page) => {
  for (const group of groups) {
    const part = reader(root)
    const cards = group.cards ?? (await json(join(root, group.manifest_url))).cases
    for (const entry of group.cases) {
      const card = cards.find((c) => c.id === entry.case_id)
      const trace = await json(join(root, card.trace_url))
      const shot = async (path, data, reference, label) => {
        if (!path.startsWith('inspection/')) throw Error('Refusing to replace archived poster')
        const url = await page.evaluate((input) => window.thumbnail(input), { data, reference, label })
        console.log(path, await save(join(root, path), url))
      }
      const reference = await part(trace, entry, card.selected_round)
      for (const s of entry.stills) {
        // The v2.1 gallery and Studio label the diagnostic prefix in accessible HTML.
        const label =
          group.collection_id === 'v21' || s.diagnostic_step == null
            ? ''
            : 'Last successful step · diagnostic only'
        await shot(s.image_url, await part(trace, entry, s.round), reference, label)
      }
      for (const s of entry.sections) {
        const data = await part(trace, entry, s.round, { section: s })
        await shot(s.image_url, data)
      }
      if (entry.gap) {
        const { round, step_index: step, before_url, after_url } = entry.gap
        const section = entry.sections.find((s) => s.round === round)
        const before = await part(trace, entry, round, { step })
        const after = await part(trace, entry, round, { step, section, tool: entry.station.layer === 'tool' })
        if (section) before.camera = section.camera
        // Both images deliberately use the same outer bounds, target and projection.
        const fit = section ? before : after
        await shot(before_url, before, fit)
        await shot(after_url, after, fit)
      }
    }
  }
})
