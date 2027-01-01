import { chromium } from 'playwright'
import { preview } from 'vite'
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import { resolve, join, relative } from 'node:path'
import { createHash } from 'node:crypto'
import { cpus, release } from 'node:os'

export const views = [
  { width: 1440, height: 900 },
  { width: 820, height: 1050 },
  { width: 390, height: 844 },
  { width: 1366, height: 768 },
]
export async function json(name) {
  return JSON.parse(await readFile('public/' + name, 'utf8'))
}
export const index = await json('presentation.json')
export const group = (id) => index.collections.find((g) => g.collection_id === id)
export const flagship = group('v21').cases.find((e) => e.role === 'port')
export const link =
  '#studio?' +
  new URLSearchParams({
    collection: 'v21',
    case: flagship.case_id,
    r: '0',
    s: '-1',
    check: flagship.station.check_id,
    tab: 'Source',
  })
export const ready = '#studio .viewport[data-ready="yes"]'
export const digest = (data) => createHash('sha256').update(data).digest('hex')
export async function buildStamp(root) {
  const paths = (await readdir(root, { recursive: true, withFileTypes: true }))
    .filter((p) => p.isFile())
    .map((p) => relative(root, join(p.parentPath, p.name)).replaceAll('\\', '/'))
    .sort()
  const rows = []
  for (const file of paths) rows.push([file, digest(await readFile(join(root, file)))])
  return digest(JSON.stringify(rows))
}
export async function environment(name, task) {
  const local = process.argv[2]
  if (local && !/^http:\/\/127\.0\.0\.1:\d+\/$/.test(local)) throw Error('Loopback URL with port required')
  const server = local
    ? null
    : await preview({ preview: { host: '127.0.0.1', port: name === 'smoke' ? 4195 : 4197, open: false } })
  const base = local || server.resolvedUrls.local[0]
  const label = local ? 'installed' : 'pages',
    stamp = await buildStamp(local ? 'local-dist' : 'dist')
  const folder = resolve(
    process.env.GEOASSERT_EVIDENCE || '../results/v0.3.0-rc4/browser',
    label + '-' + stamp.slice(0, 12),
  )
  await mkdir(folder, { recursive: true })
  const browser = await chromium.launch({
    channel: process.env.CI ? undefined : 'chrome',
    args: ['--enable-unsafe-swiftshader', '--disable-background-timer-throttling'],
  })
  const report = {
    started: new Date().toISOString(),
    label,
    stamp,
    browser: browser.version(),
    platform: process.platform + ' ' + release(),
    cpu: cpus()[0].model,
    base,
    checks: [],
    errors: [],
  }
  const persist = () => writeFile(join(folder, name + '.json'), JSON.stringify(report, null, 2))
  const pass = async (check, more = {}) => {
    report.checks.push({ check, ...more })
    await persist()
    console.log('OK', check)
  }
  try {
    await task({ base, browser, label, local, folder, report, pass, persist })
    report.success = true
  } catch (e) {
    report.failure = e.message
    report.success = false
    throw e
  } finally {
    await persist()
    await browser.close()
    await server?.close()
  }
}
