import { readFileSync, existsSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export function notices(bundle) {
  const roots = new Set(['@fontsource-variable/inter', '@fontsource-variable/jetbrains-mono', 'ajv'])
  for (const chunk of Object.values(bundle)) {
    if (chunk.type !== 'chunk') continue
    for (const file of Object.keys(chunk.modules)) {
      const path = file.replaceAll('\\', '/').split('/node_modules/').at(1)
      if (path) roots.add(path.match(/^(?:@[^/]+\/)?[^/]+/)[0])
    }
  }
  let output =
    'GeoAssert Studio · third-party notices\n\nThese components retain their own licenses. GeoAssert includes six scripted v2.1 repairs, six original GPT-6.3 Astra recordings, six earlier scripted replays and separate controlled-evaluation records. The machined parts, film and lighting are produced locally.\n'
  for (const name of [...roots].sort()) {
    const dir = join('node_modules', name)
    if (!existsSync(dir)) throw Error('Unknown bundled module ' + name)
    const metadata = JSON.parse(readFileSync(join(dir, 'package.json')))
    let paths = readdirSync(dir).filter((x) => /^(?:license|licence|notice|ofl|copying)(?:[.-].*)?$/i.test(x))
    if (name === '@react-three/fiber') paths = ['../../../licenses/react-three-fiber.txt']
    if (!paths.length && name.startsWith('@shikijs/')) paths = ['../../shiki/LICENSE']
    output += '\n\n' + name + ' ' + metadata.version + ' · ' + metadata.license + '\n'
    if (!paths.length) throw Error('Missing notice file ' + name)
    for (const file of paths) output += '\n' + readFileSync(join(dir, file), 'utf8') + '\n'
  }
  const file = 'THIRD_PARTY_NOTICES.txt'
  if (!existsSync(file) || readFileSync(file, 'utf8') !== output) writeFileSync(file, output)
  return output
}
