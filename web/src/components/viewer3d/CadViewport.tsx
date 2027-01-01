import { useState, useLayoutEffect } from 'react'
import { Box, RotateCcw, ScanLine, Axis3D, Layers, Scissors, SlidersHorizontal } from 'lucide-react'
import { asset, base, currentBody, fmt } from '../../data'
import { defaults, type Layers as Views, type Player } from '../../hooks/useStudioPlayer'
export const loadScene = () => import('./Scene')
type CanvasComponent = typeof import('./Scene').default
export function CadViewport({ p }: { p: Player }) {
  const { current: t, round: r, entry, ri, si, layers, registered, terminal } = p
  const [ready, mark] = useState(''),
    [bad, unavailable] = useState(''),
    [missing, lose] = useState('')
  const [expanded, expand] = useState(false)
  const [Scene, setScene] = useState<CanvasComponent>()
  const [loadError, setError] = useState(false)
  useLayoutEffect(() => {
    let active = true
    if (!Scene && !loadError)
      loadScene()
        .then((mod) => {
          if (active) setScene(() => mod.default)
        })
        .catch(() => {
          if (active) setError(true)
        })
    return () => {
      active = false
    }
  }, [Scene, loadError])
  useLayoutEffect(() => {
    expand(false)
  }, [t?.run_id, entry?.trace_sha256])
  if (!r || !t) return null
  const { body, diagnostic } = currentBody(r, si)
  const root = p.live ? '/api/artifacts/' + t.run_id + '/' : base
  const hasTool = !!(body && 'tool_url' in body && body.tool_url && r.steps[si]?.ok)
  const section = layers.section ? registered : undefined
  const scope = entry?.stills.find((s) => s.round === ri)
  const gap = ri === 0 && entry?.gap
  const compareId = layers.ghost === 'Parent' ? r.parent_round : 0
  const compare = compareId === null ? undefined : t.rounds[compareId]?.terminal
  const allowGhost =
    terminal && ri > 0 && r.terminal.valid_output && compare?.valid_output && !!compare.mesh_url
  const priorSection = section && entry?.sections.find((s) => s.round === compareId)
  const ghost =
    allowGhost && layers.ghost !== 'off' ? (priorSection?.mesh_url ?? compare?.mesh_url) : undefined
  const overlay = section && (!p.active || p.active.check_id === section.check_id)
  const stock = overlay ? section.visible_url : undefined
  const mesh = section?.mesh_url ?? body?.mesh_url
  const edges = section?.edges_url ?? body?.edges_url
  const tool = layers.tool && hasTool && body && 'tool_url' in body ? body.tool_url : undefined
  const id = [p.group?.collection_id, t.run_id, ri, si, mesh].join('/')
  const key = [id, stock, ghost, tool].join('|')
  const failed = bad === key || loadError
  const interactive = !!(mesh && edges && body?.props && !failed)
  const rendered = interactive && ready === key
  const original = !!(body && 'index' in body && scope?.diagnostic_step === body.index && diagnostic)
  const poster = overlay
    ? section?.image_url
    : gap && hasTool && r.steps[si]?.index === gap.step_index
      ? tool
        ? gap.after_url
        : gap.before_url
      : (terminal && !section) || original
        ? scope?.image_url
        : undefined
  const stillMatches = poster && missing !== poster
  const set = (change: Partial<Views>) => {
    p.play(false)
    p.layer({ ...layers, ...change })
  }
  const unready = failed || !mesh
  const tools = [
    ['box', 'Bounding box', Box],
    ['plane', 'Symmetry plane', Axis3D],
    ['section', 'Section', Scissors],
    ['tool', 'Cutting tool', ScanLine],
  ] as const
  const priorIsSame = r.parent_round === 0
  const clip = layers.section && !section
  const dims = body?.props?.bbox
  return (
    <div className="canvasPanel">
      <div
        className="viewport"
        data-ready={rendered ? 'yes' : 'no'}
        data-mesh={mesh}
        data-layer={section ? 'OCCT' : clip ? 'clip' : 'full'}
        aria-label="CAD viewer"
      >
        {!rendered && stillMatches && (
          <img
            className="fallback"
            src={asset(poster)}
            onError={() => lose(poster)}
            alt={
              t.title +
              ' · R' +
              ri +
              (original
                ? ' · diagnostic only'
                : overlay
                  ? ' · XZ section'
                  : hasTool
                    ? ' · machining step'
                    : ' · complete body')
            }
          />
        )}
        {!rendered && !stillMatches && (
          <div className="emptyView">
            {unready || (missing === poster && !!poster)
              ? 'No matching image is available for this view.'
              : 'Loading registered geometry…'}
          </div>
        )}
        {interactive && body?.props && mesh && edges && Scene && (
          <Scene
            id={id}
            frame={t.geometry.cad_to_viewer}
            props={body.props}
            layers={layers}
            mesh={root + mesh}
            edges={root + edges}
            clip={clip}
            focus={p.active?.focus}
            direction={section?.camera ?? entry?.camera ?? [0.72, -1.2, 0.95]}
            outline={section ? root + section.outline_url : undefined}
            stock={stock ? root + stock : undefined}
            tool={tool ? root + tool : undefined}
            ghost={ghost ? root + ghost : undefined}
            pause={() => p.play(false)}
            sweepKey={terminal && r.verdict === 'PASS' ? t.run_id + '/' + ri : undefined}
            ready={() => mark(key)}
            fail={() => {
              mark('')
              unavailable(key)
            }}
          />
        )}
        {layers.box && dims && rendered && (
          <div className="dim">{dims.map((v, i) => 'XYZ'[i] + ' ' + fmt(v)).join(' · ')} mm</div>
        )}
      </div>
      {diagnostic && <strong className="warning">Last successful step · diagnostic only</strong>}
      {failed && (
        <div className="warning" role="status">
          3D unavailable
          {stillMatches
            ? ' · Static ' +
              (section ? 'XZ section' : original ? 'diagnostic' : hasTool ? 'step' : 'terminal') +
              ' view'
            : ''}
          <button
            onClick={() => {
              unavailable('')
              lose('')
              setError(false)
            }}
          >
            Retry 3D
          </button>
        </div>
      )}
      <div className="viewLegend">
        {section && <span>XZ cut · Y = {fmt(section.point[1])} mm</span>}
        {stock && <span className="fault">Hatching · residual stock</span>}
        {overlay && !stock && <span>Open bore · no residual</span>}
        {clip && rendered && <span>XZ clip · uncapped</span>}
        {tool && <span className="caution">Amber · intended tool</span>}
        {layers.plane && rendered && <span>XZ · bounding center</span>}
        {p.active?.focus && !section && rendered && <span>Dot · probe center</span>}
        {ghost && rendered && <span>Wire overlay · R{compareId}</span>}
        {!section && !clip && !tool && !layers.plane && !p.active?.focus && !ghost && rendered && (
          <span>Drag to orbit · Scroll to zoom</span>
        )}
      </div>
      <div className="viewerTools">
        <div className="segmented" role="group" aria-label="Rendering style">
          {(['Solid', 'Wire', 'X-ray'] as const).map((mode) => (
            <button
              key={mode}
              aria-pressed={layers.mode === mode}
              disabled={unready}
              onClick={() => set({ mode })}
            >
              {mode}
            </button>
          ))}
        </div>
        <button
          className="overflowTools"
          aria-label="Viewer tools"
          aria-expanded={expanded}
          aria-controls="layers"
          onClick={() => expand(!expanded)}
        >
          <SlidersHorizontal /> Tools
        </button>
        <div id="layers" className={'layerBar' + (expanded ? ' expanded' : '')}>
          {tools.map(([key, label, Icon]) => (
            <button
              key={key}
              title={label}
              aria-label={label}
              disabled={unready || (key === 'tool' && !hasTool)}
              aria-pressed={key === 'tool' ? !!tool : layers[key]}
              onClick={() => set({ [key]: !layers[key] })}
            >
              <Icon />
              <span>{label}</span>
            </button>
          ))}
          <label className="ghost">
            <Layers /> Ghost
            <select
              aria-label="Ghost comparison"
              disabled={unready || !allowGhost}
              value={allowGhost ? layers.ghost : 'off'}
              onChange={(e) => set({ ghost: e.target.value as Views['ghost'] })}
            >
              <option value="off">Off</option>
              <option>R0</option>
              <option value="Parent">
                Parent{priorIsSame ? ' · R0' : r.parent_round !== null ? ' · R' + r.parent_round : ''}
              </option>
            </select>
          </label>
        </div>
        <button
          title="Reset view"
          aria-label="Reset view"
          disabled={unready}
          onClick={() => set({ ...defaults, reset: layers.reset + 1 })}
        >
          <RotateCcw />
        </button>
      </div>
    </div>
  )
}
