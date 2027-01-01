// Check the exact validators used in the browser before generating first-paint data.
import { readFile, writeFile, readdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { build } from 'esbuild'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
const require = createRequire(import.meta.url)
const sha = (b) => createHash('sha256').update(b).digest('hex')
// A clean build must leave already matching tracked files untouched.
export async function writeGenerated(file, value) {
  try {
    if ((await readFile(file, 'utf8')) === value) return
  } catch (error) {
    if (error.code !== 'ENOENT') throw error
  }
  await writeFile(file, value)
}
export async function shared(entry = 'src/presentation.ts') {
  const result = await build({
    entryPoints: [entry],
    platform: 'node',
    format: 'cjs',
    bundle: true,
    write: false,
  })
  const mod = { exports: {} }
  // Only the repository TypeScript module is compiled. JSON is always read as data.
  new Function('module', 'exports', 'require', result.outputFiles[0].text)(mod, mod.exports, require)
  return mod.exports
}
export async function checkRegistry(write = false) {
  const { inspectIndex, inspectManifest, inspectTrace, bindTrace, requireData } = await shared()
  const referenced = new Set()
  const validators = {}
  for (const kind of ['presentation', 'manifest', 'trace', 'benchmark', 'benchmark-records'])
    validators[kind] = (await import('../src/types/' + kind + '.validator.js')).default
  async function json(path, kind, hash) {
    const bytes = await readFile('public/' + path)
    requireData(!hash || sha(bytes) === hash, 'Digest mismatch for ' + path)
    const data = JSON.parse(bytes)
    requireData(validators[kind](data), 'Invalid ' + kind + ' in ' + path)
    const walk = (obj) => {
      for (const [key, value] of Object.entries(obj)) {
        if (key.endsWith('_url')) referenced.add(value)
        else if (value && typeof value === 'object') walk(value)
      }
    }
    walk(data)
    return data
  }
  const index = inspectIndex(await json('presentation.json', 'presentation'))
  for (const group of index.collections) {
    const manifest = inspectManifest(group, await json(group.manifest_url, 'manifest', group.manifest_sha256))
    for (const card of manifest.cases) {
      const entry = group.cases.find((c) => c.case_id === card.id)
      const trace = inspectTrace(await json(card.trace_url, 'trace', entry.trace_sha256))
      bindTrace(group, entry, card, trace, index.film)
    }
  }
  for (const name of referenced) {
    const content = await readFile('public/' + name)
    if (name.startsWith('models/v21/'))
      requireData(
        sha(content).startsWith(name.split('/').at(-1).split('.')[0]),
        'Unregistered geometry ' + name,
      )
  }
  for (const folder of ['models', 'inspection', 'posters']) {
    const files = await readdir('public/' + folder, { recursive: true, withFileTypes: true })
    for (const f of files.filter((e) => e.isFile())) {
      const name = resolve(f.parentPath, f.name)
        .slice(resolve('public').length + 1)
        .replaceAll('\\', '/')
      requireData(referenced.has(name), 'Orphan geometry or still ' + name)
    }
  }
  const media = JSON.parse(await readFile('approved-media.json', 'utf8'))
  requireData(
    media.presentation_sha256 === sha(await readFile('public/presentation.json')),
    'Stale film binding',
  )
  const expected = ['showreel', 'showreel-mobile'].flatMap((stem) =>
    ['webp', 'webm', 'mp4'].map((ext) => 'media/' + stem + '.' + ext),
  )
  requireData(
    Object.keys(media.files).length === 6 && (await readdir('public/media')).length === 6,
    'Invalid media inventory',
  )
  for (const name of expected) {
    const data = await readFile('public/' + name)
    requireData(
      media.files[name]?.sha256 === sha(data) && data.length === media.files[name].bytes,
      'Invalid media ' + name,
    )
  }
  const { inspectBenchmark, inspectRecords } = await shared('src/benchmark/validation.ts')
  const benchmark = inspectBenchmark(await json('benchmark/v2/index.json', 'benchmark'))
  const registered = ['index.json', 'protocol.json', ...benchmark.models.map((m) => m.file)]
  requireData(
    (await readdir('public/benchmark/v2')).sort().join() === registered.sort().join(),
    'Unregistered benchmark record',
  )
  const protocol = await readFile('public/benchmark/v2/protocol.json')
  requireData(
    sha(protocol) === benchmark.protocol_sha256 && JSON.parse(protocol).batch === benchmark.batch,
    'Benchmark protocol drift',
  )
  const ledger = new Map()
  for (const m of benchmark.models)
    ledger.set(
      m.id,
      inspectRecords(benchmark, m, await json('benchmark/v2/' + m.file, 'benchmark-records', m.sha256)),
    )
  const { facts } = await import('./benchmark-facts.mjs')
  const outcomes = await facts(benchmark, ledger)
  if (write) {
    const digest = sha(await readFile('public/presentation.json'))
    const film = index.film
    const url =
      '#studio?' +
      new URLSearchParams({
        collection: film.collection_id,
        case: film.case_id,
        r: '0',
        s: '-1',
        check: film.check_id,
        tab: 'Source',
      })
    await writeGenerated(
      'src/types/release.ts',
      [
        '// Generated from the checked presentation index.',
        "import type { Film } from './presentation'",
        'export const registryDigest = ' + JSON.stringify(digest),
        'export const benchmarkDigest = ' +
          JSON.stringify(sha(await readFile('public/benchmark/v2/index.json'))),
        'export const benchmarkFacts = ' + JSON.stringify(outcomes),
        'export const primaryLink = ' + JSON.stringify(url),
        'export const film: Film = ' + JSON.stringify(film, null, 2),
        '',
      ].join('\n'),
    )
  }
  return index
}
