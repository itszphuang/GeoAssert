import { chromium } from 'playwright'
import { build } from 'esbuild'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'

export const json = async (file) => JSON.parse(await readFile(file, 'utf8'))
export async function capture(entryPoint, callback) {
  const source = await build({ entryPoints: [entryPoint], bundle: true, write: false, format: 'iife' })
  const browser = await chromium.launch({
    channel: process.env.CI ? undefined : 'chrome',
    args: ['--enable-unsafe-swiftshader', '--disable-background-timer-throttling'],
  })
  try {
    const page = await browser.newPage()
    const faults = []
    page.on('console', (m) => {
      if (m.type() === 'error') faults.push(m.text())
    })
    page.on('pageerror', (e) => faults.push(e.message))
    await page.route('**/*', (route) => route.abort())
    await page.addScriptTag({ content: source.outputFiles[0].text })
    const result = await callback(page, browser)
    if (faults.length) throw Error(faults.join('\n'))
    return result
  } finally {
    await browser.close()
  }
}

export function reader(root) {
  const b64 = async (path) => (await readFile(join(root, path))).toString('base64')
  return async function part(trace, entry, ri, { section, tool, step } = {}) {
    const round = trace.rounds[ri]
    const still = entry.stills.find((s) => s.round === ri)
    const index = step ?? still.diagnostic_step
    const body = section ?? (index == null ? round.terminal : round.steps.find((s) => s.index === index))
    if (!body?.mesh_url || !body.edges_url) throw Error('No matching solid for ' + trace.id)
    return {
      frame: trace.geometry.cad_to_viewer,
      camera: section?.camera ?? entry.camera,
      mesh: await b64(body.mesh_url),
      edges: await json(join(root, body.edges_url)),
      outline: section ? await json(join(root, section.outline_url)) : null,
      stock: section?.visible_url ? await b64(section.visible_url) : null,
      tool: tool ? await b64(body.tool_url) : null,
    }
  }
}
export async function save(filename, url) {
  await mkdir(dirname(filename), { recursive: true })
  const bytes = Buffer.from(url.split(',')[1], 'base64')
  await writeFile(filename, bytes)
  return bytes.length
}
