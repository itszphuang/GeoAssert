import { Fragment, useEffect, useLayoutEffect, useState, useRef } from 'react'
import type { RoundTrace, StepTrace } from '../types/trace'
import { validSpan } from '../presentation'
import { measurementText } from '../data'

type Token = { content: string; color?: string }
// Two syntax defaults are too light on white or the selected line.
const accessibleColor = (color?: string) => {
  switch (color?.toLowerCase()) {
    case '#e36209':
      return 'var(--caution)'
    case '#d73a49':
      return 'var(--faultInk)'
    default:
      return color
  }
}
const highlight = async () => {
  const [{ createHighlighterCore }, { createJavaScriptRegexEngine }, lang, theme] = await Promise.all([
    import('shiki/core'),
    import('shiki/engine/javascript'),
    import('shiki/langs/python.mjs'),
    import('shiki/themes/github-light.mjs'),
  ])
  return createHighlighterCore({
    themes: [theme.default],
    langs: [lang.default],
    engine: createJavaScriptRegexEngine(),
  })
}
let highlighter: ReturnType<typeof highlight>
function chars(line: string, byte: number) {
  return new TextDecoder().decode(new TextEncoder().encode(line).slice(0, byte)).length
}

// Offer breakpoints before fluent calls without changing source or AST offsets.
function chainText(text: string) {
  if (!text.includes('.')) return text
  return text.split(/(\.(?=[A-Za-z_]|$))/).map((part, i) =>
    i % 2 ? (
      <Fragment key={i}>
        <wbr />
        {part}
      </Fragment>
    ) : (
      part
    ),
  )
}

export function Code({ r, step: candidate, tab }: { r: RoundTrace; step?: StepTrace; tab: string }) {
  const [data, set] = useState<{ code: string; tokens: Token[][] }>()
  const ref = useRef<HTMLDivElement>(null)
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  const step = candidate && validSpan(r, candidate) ? candidate : undefined
  useEffect(() => {
    if (tab !== 'Source') return
    let stale = false
    ;(highlighter ??= highlight())
      .then((h) => {
        if (!stale)
          set({
            code: r.code,
            tokens: h.codeToTokens(r.code, { lang: 'python', theme: 'github-light' }).tokens,
          })
      })
      .catch(() => {})
    return () => {
      stale = true
    }
  }, [r.code, tab])
  useLayoutEffect(() => {
    const box = ref.current
    if (!box) return
    const pre = box.querySelector('pre')
    const marks = pre?.querySelectorAll('mark')
    const first = marks?.[0]
    const last = marks?.[marks.length - 1]
    if (!pre || !first || !last) {
      box.scrollTo({ top: 0, left: 0, behavior: 'instant' })
      return
    }
    const align = () => {
      const boxRect = box.getBoundingClientRect()
      const markRect = first.getBoundingClientRect()
      const origin = box.scrollTop - boxRect.top
      // Preserve the import line for operations already fully visible on the first page.
      const fits = origin + last.getBoundingClientRect().bottom <= box.clientHeight - 4
      const top = fits ? 0 : Math.max(0, origin + markRect.top - box.clientHeight * 0.32)
      // Near EOF the browser clamps scrollTop unless there is enough space after the code.
      const trailing = top + box.clientHeight - (origin + pre.getBoundingClientRect().bottom)
      box.style.paddingBottom = Math.max(10, Math.ceil(trailing)) + 'px'
      box.scrollTo({ top, left: 0, behavior: reduced ? 'instant' : 'smooth' })
    }
    align()
    const resize = new ResizeObserver(align)
    resize.observe(pre)
    return () => {
      resize.disconnect()
      box.style.removeProperty('padding-bottom')
    }
  }, [step, tab, r, data, reduced])
  if (tab === 'Rationale')
    return (
      <div className="rationale">
        <b>{r.source === 'model' ? 'Recorded response' : 'Authored action'}</b>
        <p>{r.repair_rationale || 'Initial program. No patch yet.'}</p>
        <b>Measured discrepancy</b>
        <p>{measurementText(r.diagnosis_summary)}</p>
        <b>Repair prompt</b>
        <p>
          {r.prompt_status === 'approved'
            ? r.repair_prompt_sent
            : r.prompt_status === 'withheld'
              ? 'Withheld from this replay.'
              : 'No model request was sent.'}
        </p>
      </div>
    )
  const diff = tab === 'Diff'
  if (diff && !r.unified_diff_from_parent)
    return (
      <div className="rationale">
        {r.parent_round === null
          ? 'Initial program. There is no parent edit.'
          : 'No source changes from R' + r.parent_round + '.'}
      </div>
    )
  return (
    <div ref={ref} className="code" tabIndex={0} aria-label={diff ? 'Parent diff' : 'CadQuery source'}>
      <pre className={diff ? 'diffCode' : 'sourceCode'}>
        {(diff ? r.unified_diff_from_parent : r.code)
          .trimEnd()
          .split('\n')
          .map((line, i) => {
            const hit = !diff && step && step.start_line <= i + 1 && step.end_line >= i + 1
            const start = hit && step.start_line === i + 1 ? chars(line, step.col_offset) : 0
            const end = hit && step.end_line === i + 1 ? chars(line, step.end_col_offset) : line.length
            let offset = 0
            const tokens = (!diff && data?.code === r.code ? data.tokens[i] : undefined) ?? [
              { content: line, color: undefined },
            ]
            return (
              <div
                key={i}
                className={
                  hit
                    ? 'focusLine'
                    : diff && line.startsWith('+')
                      ? 'plus'
                      : diff && line.startsWith('-')
                        ? 'minus'
                        : ''
                }
              >
                <i>{i + 1}</i>
                <span>
                  {tokens.map(({ content, color }, j) => {
                    const a = Math.max(0, start - offset),
                      b = Math.min(end - offset, content.length)
                    offset += content.length
                    return (
                      <span key={j} style={{ color: accessibleColor(color) }}>
                        {!hit || b <= a ? (
                          diff ? (
                            content
                          ) : (
                            chainText(content)
                          )
                        ) : (
                          <>
                            {chainText(content.slice(0, a))}
                            <mark>{content.slice(a, b)}</mark>
                            {chainText(content.slice(b))}
                          </>
                        )}
                      </span>
                    )
                  })}
                </span>
              </div>
            )
          })}
      </pre>
    </div>
  )
}
