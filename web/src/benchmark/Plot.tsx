import { useState, useRef, useLayoutEffect, useMemo } from 'react'
import { placeLabels } from './pointLabels'
import './plot.css'
import type { Benchmark, ModelRow } from '../types/benchmark'
import { known, type Arm, type Group, type Money } from './validation'
import { average, labels, money, pct, ratio } from './shared'

type Props = {
  data: Benchmark
  group: Group
  arm: Arm
  currency: Money
  model: ModelRow
  pick: (id: ModelRow['id']) => void
}

export function axis(costs: number[]) {
  const max = Math.max(0, ...costs),
    min = Math.min(...costs)
  if (max === 0) return { position: (_value: number) => 50, ticks: [0], flat: true, log: false }
  // A log axis keeps small but distinct positive costs readable. Zero always uses a linear axis.
  if (min > 0 && max / min >= 12) {
    const lo = Math.floor(Math.log10(min)),
      hi = Math.ceil(Math.log10(max))
    const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => 10 ** (lo + i))
    return {
      position: (x: number) => (100 * (Math.log10(x) - lo)) / (hi - lo),
      ticks,
      flat: false,
      log: true,
    }
  }
  const power = 10 ** Math.floor(Math.log10(max / 4)),
    step = ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((n) => n * power >= max / 4) ?? 10) * power
  return {
    position: (x: number) => (100 * x) / (step * 4),
    ticks: [0, 1, 2, 3, 4].map((i) => step * i),
    flat: false,
    log: false,
  }
}
const shortNames: Record<ModelRow['id'], string> = {
  'gpt-6-luna': 'Luna',
  'gpt-6.2-sol': 'Sol',
  'gpt-6.3-astra': 'Astra',
  'deepseek-v4.1-flash-1214': 'DS Flash',
  'deepseek-v4-pro-0813': 'DS Pro',
  'qwen3.8-flash': 'Qwen Flash',
  'qwen4-max': 'Qwen Max',
  'glm-5.4': 'GLM-5.4',
  'kimi-k3.1-pro': 'Kimi',
}
const channel = (model: ModelRow) => (model.currency === 'USD' ? 'openai' : 'bailian')
type Observation = ReturnType<typeof observations>[number]
function observations(data: Benchmark, group: Group, arm: Arm, currency: Money) {
  return data.models.map((m) => {
    const metric = m.groups[group].arms[arm]
    const amount = average(metric, m, currency, data)
    return {
      m,
      metric,
      amount,
      x: amount?.coordinate ?? null,
      y: known(metric) ? metric.correct / metric.planned : null,
    }
  })
}
function yScale(points: Observation[], full: boolean) {
  const values = points.map((p) => 100 * p.y!)
  const floor = Math.min(...values),
    ceil = Math.max(...values)
  const fit = ceil > floor && ceil - floor <= 50
  if (!fit || full) return { bottom: 0, top: 100, ticks: [0, 25, 50, 75, 100], fit }
  const span = ceil - floor
  const step = span <= 6 ? 2 : span <= 18 ? 5 : span <= 38 ? 10 : 15
  const bottom = Math.max(0, Math.floor((floor - 1) / step) * step)
  const top = Math.min(100, Math.ceil((ceil + 1) / step) * step)
  const ticks = [bottom]
  for (let i = bottom + step; i < top; i += step) if (top - i > step * 0.45) ticks.push(i)
  ticks.push(top)
  return { bottom, top, ticks, fit }
}
function geometry(points: Observation[], full: boolean, width: number, height: number) {
  const shown = points.filter((t) => t.x !== null && t.y !== null)
  const unavailable = points.filter((t) => t.x === null || t.y === null)
  const xScale = axis(shown.map((t) => t.x!))
  const { bottom, top, ticks, fit } = yScale(shown, full)
  const yPos = (v: number) => (height * (top - v)) / (top - bottom)
  const xPos = (v: number) => (width * xScale.position(v)) / 100
  const byPosition = new Map<string, Observation[]>()
  for (const t of shown) {
    const key = t.x + '/' + t.y
    const prev = byPosition.get(key)
    if (prev) prev.push(t)
    else byPosition.set(key, [t])
  }
  const ctx = document.createElement('canvas').getContext('2d')
  if (ctx) ctx.font = width < 380 ? '580 11px Inter, Arial' : '580 12px Inter, Arial'
  const marks = [...byPosition.values()].map((items) => {
    const first = items[0]
    const label = items.length > 1 ? items.length + ' models' : shortNames[first.m.id]
    return {
      label,
      items,
      x: xPos(first.x!),
      y: yPos(100 * first.y!),
      width: Math.ceil(ctx?.measureText(label).width ?? label.length * 7) + 9,
    }
  })
  const topLabels = marks.filter((p) => p.y < 12).length > 1
  const positioned = placeLabels(marks, width, height, topLabels ? 38 : 0)
  const spacing = marks.map((p) =>
    Math.min(...marks.filter((q) => q !== p).map((q) => Math.hypot(p.x - q.x, p.y - q.y))),
  )
  const xTicks = xScale.ticks
  const minor = xScale.log ? xTicks.slice(0, -1).flatMap((x) => [2 * x, 5 * x]) : []
  return {
    marks,
    positioned,
    topLabels,
    spacing,
    unavailable,
    fit,
    bottom,
    top,
    xTicks,
    minor,
    flat: xScale.flat,
    log: xScale.log,
    xPos,
    yPos,
    ticks,
  }
}

export default function Plot({ data, group, arm, currency, model, pick }: Props) {
  const [hover, peek] = useState<string>()
  const [full, setFull] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const [size, resize] = useState({ width: 540, height: 266 })
  useLayoutEffect(() => {
    const box = ref.current
    if (!box) return
    let live = true
    const measure = () => {
      if (live && box.clientWidth > 0) resize({ width: box.clientWidth, height: box.clientHeight })
    }
    const observer = new ResizeObserver(measure)
    observer.observe(box)
    measure()
    void document.fonts.ready.then(measure)
    return () => {
      live = false
      observer.disconnect()
    }
  }, [])
  const points = useMemo(() => observations(data, group, arm, currency), [data, group, arm, currency])
  const { width, height } = size
  const g = useMemo(() => geometry(points, full, width, height), [points, full, size])
  const focus = points.find((t) => t.m.id === hover) ?? points.find((t) => t.m.id === model.id)!
  const focusPoint = g.marks.find((d) => d.items.includes(focus))
  const selected = g.marks.find((d) => d.items.some((t) => t.m.id === model.id)) ?? g.marks[0]
  const number = (n: number) => (n === 0 ? '0' : String(+n.toPrecision(3)))
  return (
    <div className="plotGrid">
      <figure className="scatter">
        <figcaption>
          <div>
            Correctness <span>vs.</span> cost
          </div>
          {g.fit && (
            <button
              className="domain"
              aria-label="Full 0–100% scale"
              aria-pressed={full}
              onClick={() => setFull(!full)}
            >
              {full ? 'Fit range' : 'Show 0–100%'}
            </button>
          )}
        </figcaption>
        <div className="plotReadout" aria-live="polite">
          <b>{labels[focus.m.id]}</b>
          <span>
            {focus.y === null
              ? 'Score pending'
              : pct(focus.metric.correct, focus.metric.planned) + ' correct'}
          </span>
          <span>
            {focus.amount === null ? 'Mean cost unavailable' : money(focus.amount, currency) + ' / task'}
          </span>
        </div>
        <div
          className="graph"
          ref={ref}
          role="group"
          data-top-labels={g.topLabels}
          data-ymin={g.bottom}
          data-ymax={g.top}
          data-xmin={g.xTicks[0]}
          data-xmax={g.xTicks.at(-1)}
          data-scale={g.log ? 'log' : g.flat ? 'zero' : 'linear'}
          aria-label="Correctness versus mean cost per task. Use the arrow keys to move between points."
        >
          {!g.marks.length && <div className="emptyGraph">No complete observations for this selection.</div>}
          {g.ticks.map((y) => (
            <div aria-hidden className="graphH" style={{ top: g.yPos(y) }} key={y}>
              <span>{y}%</span>
            </div>
          ))}
          {g.minor.map((x) => (
            <div aria-hidden className="graphV minor" style={{ left: g.xPos(x) }} key={x} />
          ))}
          {g.xTicks.map((x, i) => (
            <div aria-hidden className="graphV" key={i + '-' + x} style={{ left: g.xPos(x) }}>
              <span hidden={width < 270 && g.xTicks.length > 4 && i % 2 === 1 && i !== g.xTicks.length - 1}>
                {number(x)}
              </span>
            </div>
          ))}
          <svg className="plotLines" aria-hidden width={width} height={height}>
            {focusPoint && (
              <path className="sight" d={'M0 ' + focusPoint.y + ' H' + focusPoint.x + ' V' + height} />
            )}
            {g.marks.map((p) => {
              const box = g.positioned.get(p.label)
              return (
                box && (
                  <line
                    key={p.label}
                    x1={p.x}
                    x2={box.x}
                    y1={p.y}
                    y2={box.y}
                    className={focusPoint === p ? 'lit' : ''}
                  />
                )
              )
            })}
          </svg>
          {g.marks.map((p, i) => {
            const t = p.items.find((d) => d.m.id === model.id) ?? p.items[0]
            const box = g.positioned.get(p.label)
            const same = p.items.length > 1
            const choose = p.items[(p.items.indexOf(t) + 1) % p.items.length]
            const description =
              p.items.map((item) => labels[item.m.id]).join(', ') +
              ', ' +
              ratio(t.metric.correct, t.metric.planned) +
              ' correct, ' +
              money(t.amount, currency) +
              ' per task'
            return (
              <button
                key={p.label}
                type="button"
                data-key={p.items.map((t) => t.m.id).join(',')}
                aria-label={description}
                title={description}
                data-crowded={g.spacing[i] < 20}
                data-x={t.x}
                data-y={t.y! * 100}
                className={
                  'point ' + (same ? 'coincident' : channel(t.m)) + (p === focusPoint ? ' selected' : '')
                }
                tabIndex={p === selected ? 0 : -1}
                aria-pressed={t.m.id === model.id}
                onFocus={() => peek(t.m.id)}
                onBlur={() => peek(undefined)}
                onKeyDown={(e) => {
                  const delta: Record<string, number> = {
                    ArrowRight: 1,
                    ArrowDown: 1,
                    ArrowLeft: -1,
                    ArrowUp: -1,
                  }
                  if (!delta[e.key]) return
                  e.preventDefault()
                  const nodes = ref.current!.querySelectorAll<HTMLButtonElement>('.point')
                  nodes[(i + delta[e.key] + nodes.length) % nodes.length].focus({ preventScroll: true })
                }}
                onMouseEnter={() => peek(t.m.id)}
                onMouseLeave={() => peek(undefined)}
                onClick={() => {
                  peek(undefined)
                  pick(t.m.id === model.id ? choose.m.id : t.m.id)
                }}
                style={{ left: p.x, top: p.y }}
              >
                <i
                  aria-hidden
                  style={
                    g.spacing[i] < 20
                      ? {
                          width: Math.min(9, Math.max(2.5, g.spacing[i] * 0.57)),
                          height: Math.min(9, Math.max(2.5, g.spacing[i] * 0.57)),
                        }
                      : undefined
                  }
                >
                  {same ? p.items.length : ''}
                </i>
                {box && (
                  <span
                    className="pointName"
                    style={{
                      width: box.w,
                      left: 'calc(50% + ' + (box.x - p.x) + 'px)',
                      top: 'calc(50% + ' + (box.y - p.y) + 'px)',
                    }}
                  >
                    {p.label}
                  </span>
                )}
              </button>
            )
          })}
          <div className="axisTitle">
            {g.flat ? 'No metered cost' : 'Mean cost per task · ' + currency + (g.log ? ' · log scale' : '')}
          </div>
        </div>
        <div className="plotLegend">
          <span>
            <i className="keyDot openai" />
            OpenAI
          </span>
          <span>
            <i className="keyDot bailian" />
            Bailian
          </span>
        </div>
        {g.unavailable.length > 0 && (
          <div className="unplotted">
            <span>Off chart</span>
            {g.unavailable.map((t) => (
              <button
                key={t.m.id}
                aria-pressed={t.m.id === model.id}
                data-key={t.m.id}
                onClick={() => pick(t.m.id)}
                onFocus={() => peek(t.m.id)}
                onBlur={() => peek(undefined)}
                onPointerEnter={() => peek(t.m.id)}
                onPointerLeave={() => peek(undefined)}
              >
                <b>{shortNames[t.m.id]}</b>
                {t.y === null
                  ? t.metric.unresolved
                    ? t.metric.unresolved + ' unresolved'
                    : t.metric.missing + ' missing'
                  : ratio(t.metric.correct, t.metric.planned)}
                {t.x === null ? ' · Cost N/A' : ' · ' + money(t.amount, currency)}
              </button>
            ))}
          </div>
        )}
      </figure>
      <div className="graphList" role="group" aria-label="Comparison models">
        <div className="legendHead">
          <span>Model</span>
          <span>Correct</span>
          <span>{currency} / task</span>
        </div>
        {points.map(({ m, amount, y, metric }) => (
          <button
            key={m.id}
            type="button"
            aria-pressed={m.id === model.id}
            data-focused={focus.m.id === m.id}
            onClick={() => pick(m.id)}
            onFocus={() => peek(m.id)}
            onBlur={() => peek(undefined)}
            onPointerEnter={() => peek(m.id)}
            onPointerLeave={() => peek(undefined)}
          >
            <span>
              <i className={'keyDot ' + channel(m)} />
              {labels[m.id]}
            </span>
            <span>{y === null ? 'N/A' : ratio(metric.correct, metric.planned)}</span>
            <span>{money(amount, currency)}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
