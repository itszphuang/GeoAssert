// Run through tools/render_showreel.py to validate all inputs before capture.
import { join, resolve } from 'node:path'
import { readFile, writeFile, mkdir, stat } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { capture, reader, json, save } from './capture.mjs'

const root = resolve(process.argv[2]),
  output = resolve(process.argv[3]),
  preview = process.argv.includes('--preview')
const { film, collections } = await json(join(root, 'presentation.json'))
const group = collections.find((c) => c.collection_id === film.collection_id)
const manifest = await json(join(root, group.manifest_url))
const parts = {}
const part = reader(root)
let body, fail, selected
for (const e of group.cases) {
  const c = manifest.cases.find((c) => c.id === e.case_id)
  const raw = await readFile(join(root, c.trace_url))
  if (createHash('sha256').update(raw).digest('hex') !== e.trace_sha256) throw Error('Stale film input')
  const trace = JSON.parse(raw)
  if (trace.summary.verdict !== 'PASS' || trace.provenance.mode !== 'scripted')
    throw Error('Unverified group solid')
  parts[e.role] = await part(trace, e, trace.summary.selected_round)
  if (e.role === 'port') {
    if (film.trace_sha256 !== e.trace_sha256 || c.id !== film.case_id) throw Error('Stale film selection')
    const view = (r) => part(trace, e, r, { section: e.sections.find((s) => s.round === r) })
    body = await part(trace, e, film.initial)
    fail = await view(film.initial)
    selected = await view(film.selected)
  }
}
const font = async (name) =>
  (
    await readFile(
      'node_modules/@fontsource-variable/' +
        name +
        '/files/' +
        name +
        (name === 'inter' ? '-latin-standard-normal.woff2' : '-latin-wght-normal.woff2'),
    )
  ).toString('base64')
const inter = await font('inter'),
  mono = await font('jetbrains-mono')
const samples = preview
  ? [
      0, 50, 80, 105, 130, 150, 172, 179, 180, 195, 198, 213, 222, 240, 254, 310, 355, 365, 394, 430, 443,
      457, 466, 479, 485, 510, 520, 527, 540, 551, 576, 614, 660, 690, 705, 720, 746, 765, 782, 814, 839, 840,
    ]
  : Array.from({ length: film.frames }, (_, i) => i)
await mkdir(output, { recursive: true })
await capture('scripts/film.js', async (page, browser) => {
  const renderer = await page.evaluate((opts) => window.setup(opts), {
    parts,
    body,
    fail,
    selected,
    film,
    inter,
    mono,
    scale: preview ? 1 : 1.5,
  })
  if (renderer.three !== '180') throw Error('Unpinned renderer')
  console.log(renderer)
  const metadata = { renderer, browser: browser.version(), film }
  const camera = join(output, 'camera.json')
  const previous = await readFile(camera, 'utf8').catch(() => null)
  if (previous && previous !== JSON.stringify(metadata, null, 2)) throw Error('Camera or renderer changed')
  if (!previous) await writeFile(camera, JSON.stringify(metadata, null, 2))
  for (const n of samples) {
    const path = join(output, String(n).padStart(4, '0') + '.png')
    if (
      await stat(path)
        .then((s) => s.size > 0)
        .catch(() => false)
    )
      continue
    const url = await page.evaluate(([i, test]) => window.sample(i, test), [n, preview])
    await save(path, url)
    if (n % 60 === 0) console.log('frame', n)
  }
})
