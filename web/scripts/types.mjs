import { compile } from 'json-schema-to-typescript'
import { readFile, mkdir } from 'node:fs/promises'
import { checkRegistry, writeGenerated } from './registry.mjs'
import Ajv from 'ajv'
import standalone from 'ajv/dist/standalone/index.js'

await mkdir('src/types', { recursive: true })
for (const name of [
  'trace',
  'event',
  'manifest',
  'evaluation',
  'presentation',
  'benchmark',
  'benchmark-records',
]) {
  const schema = JSON.parse(await readFile('../schemas/' + name + '.schema.json', 'utf8'))
  const types = await compile(structuredClone(schema), schema.title, {
    bannerComment: '// Generated from schemas/' + name + '.schema.json',
    additionalProperties: false,
  })
  await writeGenerated('src/types/' + name + '.ts', types)
  const ajv = new Ajv({ code: { source: true, esm: true }, strict: true, inlineRefs: false })
  const fn = ajv.compile(schema)
  // Ajv can emit a CommonJS length helper inside standalone ESM validators.
  // String iteration counts Unicode code points, as required by JSON Schema.
  const source = standalone(ajv, fn).replaceAll(
    'require("ajv/dist/runtime/ucs2length").default',
    '(s) => Array.from(s).length',
  )
  if (source.includes('require(')) throw new Error('Unsupported standalone helper in ' + name)
  await writeGenerated('src/types/' + name + '.validator.js', source)
  await writeGenerated(
    'src/types/' + name + '.validator.d.ts',
    'import type {' +
      schema.title +
      "} from './" +
      name +
      "'\ndeclare const valid:(input:unknown)=>input is " +
      schema.title +
      '\nexport default valid\n',
  )
}

await checkRegistry(true)
