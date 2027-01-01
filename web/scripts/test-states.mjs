// Isolated UI fixtures. Do not substitute synthetic records into a public collection.
import { build } from 'esbuild'
import assert from 'node:assert/strict'

export async function exceptionalStates(browser, original, index) {
  const source = await build({
    stdin: {
      resolveDir: process.cwd(),
      loader: 'tsx',
      contents: `
      import {createRoot} from 'react-dom/client'
      import Studio from './src/components/InteractiveStudio'
      import {inspectTrace} from './src/presentation'
      import valid from './src/types/trace.validator'
      window.fixture=(record,index)=>{
        if(!valid(record)) throw Error('Bad test fixture')
        const root=createRoot(document.querySelector('main'))
        root.render(<Studio live={inspectTrace(record)} index={index} clearLive={()=>{}} visible={true}/>)
      }`,
    },
    write: false,
    bundle: true,
    format: 'iife',
    jsx: 'automatic',
    define: {
      'import.meta.env.BASE_URL': JSON.stringify('/'),
      'process.env.NODE_ENV': JSON.stringify('production'),
    },
  })
  const templates = ['failed', 'missing', 'unverified', 'invalid_output', 'pass_no_note']
  for (const state of templates) {
    const t = structuredClone(original)
    const passed = state === 'pass_no_note'
    const r = t.rounds[passed ? t.summary.selected_round : 0]
    if (passed)
      Object.assign(r, {
        round_index: 0,
        parent_round: null,
        retained_round: 0,
        decision: 'initial',
        unified_diff_from_parent: '',
        repair_rationale: ' ',
      })
    t.id = 'test_' + state
    t.run_id = 'fixture_' + state
    t.rounds = [r]
    t.provenance.mode = 'live'
    t.provenance.initial_source = 'mock'
    r.source = 'mock'
    if (state === 'missing') {
      const step = r.steps.find(
        (s) =>
          s.assertions.some((a) => a.check_id === index.film.check_id) ||
          s.assertions.some((a) => a.status === 'fail'),
      )
      const a = step.assertions.splice(
        step.assertions.findIndex((a) => a.status === 'fail'),
        1,
      )[0]
      delete a.implicated_step
      a.measured = null
      a.measured_display = 'Unavailable'
      a.status = 'skip'
      a.mapping = a.detail = 'missing or ambiguous operation anchor'
      r.unmapped_assertions.push(a)
      r.coverage.failed--
      r.coverage.skipped++
    }
    if (state === 'unverified' || state === 'invalid_output') {
      for (const s of r.steps) s.assertions = []
      r.final_assertions = []
      r.unmapped_assertions = []
      t.contract_assertions = []
      Object.assign(r.coverage, { required: 0, passed: 0, failed: 0, skipped: 0 })
      if (state === 'unverified') {
        r.verdict = 'UNVERIFIED'
        r.infrastructure_error = 'Fixture verifier unavailable'
      } else {
        r.terminal = {
          output: 'result',
          completed: true,
          valid_output: false,
          failure_kind: 'invalid_output',
          error: 'The designated output is empty.',
        }
      }
    }
    r.baseline_coverage = r.coverage
    r.score = [0, r.coverage.failed, r.coverage.skipped, 0]
    Object.assign(t.summary, {
      selected_round: 0,
      total_rounds: 1,
      converged: passed,
      stop_reason: passed ? 'verified' : 'budget',
      initial_passed: r.coverage.passed,
      final_passed: r.coverage.passed,
      total_assertions: r.coverage.required,
      verdict: r.verdict,
    })
    const p = await browser.newPage({ reducedMotion: 'reduce' })
    try {
      await p.route('**/*', (route) => route.abort())
      await p.setContent('<main></main>')
      await p.evaluate(() => {
        location.hash = 'studio'
        HTMLCanvasElement.prototype.getContext = () => null
      })
      await p.addScriptTag({ content: source.outputFiles[0].text })
      await p.evaluate((input) => window.fixture(input.t, input.index), { t, index })
      await p.locator('.decision').waitFor({ timeout: 8000 })
      assert.equal(await p.locator('.decision .status').innerText(), r.verdict)
      assert.equal(await p.locator('.fallback').count(), 0)
      assert.equal(await p.locator('canvas[data-sweep=active]').count(), 0)
      if (passed)
        assert.equal(
          await p.locator('.finding').innerText(),
          `All ${r.coverage.required} required checks passed.`,
        )
      if (state === 'missing') {
        await p.getByLabel('Inspect a check').selectOption(r.unmapped_assertions[0].check_id)
        assert.match(await p.locator('.reading').innerText(), /Unavailable/)
        assert.match(await p.locator('.finding').innerText(), /ambiguous operation/)
        assert.equal(await p.locator('mark').count(), 0)
      }
      if (state === 'invalid_output') {
        assert.match(await p.locator('.measures').innerText(), /Unavailable/)
        assert.equal(await p.locator('.warning').count(), 0)
      }
      if (state === 'unverified')
        assert.match(await p.locator('.finding').innerText(), /verifier unavailable/)
    } finally {
      await p.close()
    }
  }
}
