/** Place short direct labels without moving a measured point.
 * Coordinates and label dimensions are in final CSS pixels. */
type Point = { x: number; y: number }
type Anchor = Point & { label: string; width: number }
type Box = Point & { w: number; h: number }
type Line = { start: Point; end: Point }

function distance(a: Point, b: Point) {
  return Math.hypot(a.x - b.x, a.y - b.y)
}
function clamp(x: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, x))
}
function nearest(p: Point, b: Box) {
  return { x: clamp(p.x, b.x - b.w / 2, b.x + b.w / 2), y: clamp(p.y, b.y - b.h / 2, b.y + b.h / 2) }
}
function crosses(a: Line, b: Line) {
  const side = ({ start: s, end: e }: Line, p: Point) => (p.x - s.x) * (e.y - s.y) - (p.y - s.y) * (e.x - s.x)
  return side(a, b.start) * side(a, b.end) < 0 && side(b, a.start) * side(b, a.end) < 0
}
function intersects(line: Line, b: Box) {
  const x0 = b.x - b.w / 2,
    x1 = b.x + b.w / 2,
    y0 = b.y - b.h / 2,
    y1 = b.y + b.h / 2
  return (
    [y0, y1].some((y) => crosses(line, { start: { x: x0, y }, end: { x: x1, y } })) ||
    [x0, x1].some((x) => crosses(line, { start: { x, y: y0 }, end: { x, y: y1 } }))
  )
}
function toLine(p: Point, line: Line) {
  const q = line.start
  const dx = line.end.x - line.start.x,
    dy = line.end.y - line.start.y
  const t = clamp(((p.x - q.x) * dx + (p.y - q.y) * dy) / (dx * dx + dy * dy || 1), 0, 1)
  return distance(p, { x: q.x + dx * t, y: q.y + dy * t })
}

export function placeLabels(anchors: Anchor[], width: number, height: number, headroom = 0) {
  const placed: { box: Box; line: Line }[] = []
  const results = new Map<string, Box>()
  const crowd = (p: Anchor) => anchors.filter((q) => distance(p, q) < 76).length
  const order = [...anchors].sort((a, b) => crowd(b) - crowd(a) || a.x - b.x)
  for (const p of order) {
    const w = p.width,
      h = 19
    let best: { box: Box; line: Line; loss: number } | undefined
    // Prefer a short horizontal or vertical leader. Move the label before
    // allowing a crossing. A marker and a label must never occupy the same space.
    function tryLabel(x: number, y: number, penalty: number) {
      const box = {
        x: clamp(x, w / 2 + 2, width - w / 2 - 2),
        y: clamp(y, h / 2 + 2 - headroom, height - h / 2 - 2),
        w,
        h,
      }
      if (
        placed.some(
          ({ box: b }) =>
            Math.abs(b.x - box.x) < (b.w + w) / 2 + 4 && Math.abs(b.y - box.y) < (b.h + h) / 2 + 3,
        )
      )
        return
      if (anchors.some((q) => distance(q, nearest(q, box)) < 11)) return
      const line = { start: p, end: box }
      let loss = distance(p, nearest(p, box)) + penalty
      if (best && loss >= best.loss) return
      for (const prev of placed) {
        if (crosses(prev.line, line)) loss += 120
        if (intersects(line, prev.box) || intersects(prev.line, box)) loss += 200
      }
      if (anchors.some((q) => q !== p && toLine(q, line) < Math.min(7, distance(q, p) * 0.7))) loss += 90
      if (!best || loss < best.loss) best = { box, line, loss }
    }
    for (const gap of [14, 26, 42, 62, 90]) {
      for (const side of [1, -1]) {
        tryLabel(p.x + side * (gap + w / 2), p.y, side > 0 ? 0 : 1)
        tryLabel(p.x, p.y + side * (gap + h / 2), 3)
        for (const dy of [1, -1]) tryLabel(p.x + side * (gap + w / 2 - 5), p.y + dy * (gap + 2), 5)
      }
    }
    if (!best || best.loss > 100) {
      for (let y = h / 2 + 2 - headroom; y <= height - h / 2; y += 10)
        for (let x = w / 2 + 2; x <= width - w / 2; x += 12) tryLabel(x, y, 8)
    }
    if (best) {
      placed.push(best)
      results.set(p.label, best.box)
    }
  }
  return results
}
