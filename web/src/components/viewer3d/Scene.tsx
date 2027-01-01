import { useLayoutEffect, useRef } from 'react'
import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import {
  contact,
  decode,
  dispose,
  illuminate,
  lineGeometry,
  metal,
  overlay,
  projectFit,
  sectionLine,
} from '../../render/optics'
import { occlusion } from '../../render/occlusion'
import type { GeometryProps } from '../../types/trace'
import type { Layers } from '../../hooks/useStudioPlayer'
import type { Triplet } from '../../render/optics'

export type SceneProps = {
  id: string
  mesh: string
  edges: string
  ghost?: string
  stock?: string
  outline?: string
  tool?: string
  frame: number[]
  props: GeometryProps
  direction: Triplet
  layers: Layers
  clip: boolean
  focus?: number[]
  sweepKey?: string
  pause: () => void
  fail: () => void
  ready: () => void
}

async function read(url: string, signal: AbortSignal) {
  const response = await fetch(url, { signal, redirect: 'error' })
  if (!response.ok) throw Error('Geometry unavailable')
  return response
}
async function load(p: SceneProps, signal: AbortSignal) {
  const mesh = async (url: string) => decode(await (await read(url, signal)).arrayBuffer())
  const lines = async (url: string) => lineGeometry(await (await read(url, signal)).json())
  const [solid, edges, stock, outline, ghost, tool] = await Promise.all([
    mesh(p.mesh),
    lines(p.edges),
    p.stock && mesh(p.stock),
    p.outline && lines(p.outline),
    p.ghost && mesh(p.ghost),
    p.tool && mesh(p.tool),
  ])
  const part = metal(solid, edges, p.frame)
  if (stock) part.cad.add(overlay(stock, 'stock'))
  if (outline) part.cad.add(sectionLine(outline))
  if (ghost) part.cad.add(overlay(ghost, 'ghost'))
  if (tool) part.cad.add(overlay(tool, 'tool'))
  return part
}

function studio(canvas: HTMLCanvasElement, failed: () => void, manual: () => void) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const low = matchMedia('(max-width: 700px)').matches || navigator.hardwareConcurrency <= 4
  const gl = new T.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    powerPreference: 'high-performance',
  })
  gl.localClippingEnabled = true
  gl.setPixelRatio(Math.min(devicePixelRatio, low ? 1.25 : 1.65))
  const scene = new T.Scene()
  const camera = new T.OrthographicCamera(-100, 100, 100, -100, 0.1, 1500)
  const controls = new OrbitControls(camera, canvas)
  controls.enableDamping = false
  controls.minZoom = 0.55
  controls.maxZoom = 6
  controls.zoomToCursor = true
  controls.addEventListener('start', manual)
  const clean = illuminate(gl, scene, 170, low)
  const root = new T.Group()
  scene.add(root)
  const size = () => [Math.max(1, canvas.clientWidth), Math.max(1, canvas.clientHeight)]
  let request = 0,
    alive = true,
    started = -1,
    manualCamera = false,
    prior = ''
  const sweep = { value: -1e6 }
  let current: SceneProps | undefined, part: Awaited<ReturnType<typeof load>> | undefined
  const draw = () => {
    if (!alive || !part || !current) return
    if (started >= 0) {
      // rAF timestamps can precede a just-mounted mesh. Start on its first
      // visible draw and keep both endpoints on the same monotonic clock.
      const now = performance.now()
      if (started === 0) started = now
      const { props } = current
      const time = (now - started) / 950
      const visible = time < 1 && !reduced.matches && !!current.sweepKey
      sweep.value = visible ? props.bbox_min[2] + (time * 1.2 - 0.1) * props.bbox[2] : -1e6
      canvas.dataset.sweep = visible ? 'active' : 'done'
      if (visible) request = requestAnimationFrame(draw)
      else started = -1
    }
    gl.render(scene, camera)
  }
  function render() {
    cancelAnimationFrame(request)
    request = requestAnimationFrame(draw)
  }
  function fit() {
    if (!current || !part) return
    const [w, h] = size()
    const direction = new T.Vector3(...current.direction).transformDirection(part.cad.matrix)
    camera.zoom = 1
    const center = projectFit(camera, part.cad, direction, w / h, low ? 0.89 : 0.865)
    controls.target.copy(center)
    controls.update()
    manualCamera = false
  }
  function resize() {
    const [w, h] = size()
    gl.setSize(w, h, false)
    if (!manualCamera) fit()
    else {
      camera.left = (-camera.top * w) / h
      camera.right = -camera.left
      camera.updateProjectionMatrix()
    }
    render()
  }
  function orient() {
    manualCamera = true
  }
  controls.addEventListener('start', orient)
  controls.addEventListener('change', render)
  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  const lost = (e: Event) => {
    e.preventDefault()
    if (alive) failed()
  }
  canvas.addEventListener('webglcontextlost', lost)
  resize()

  function apply(p: SceneProps, first = false) {
    if (!part) return
    const { props, layers } = p
    const { cad, surface, outline } = part
    const center = new T.Vector3(...props.bbox_min).add(new T.Vector3(...props.bbox_max)).multiplyScalar(0.5)
    const bounds = new T.Box3(new T.Vector3(...props.bbox_min), new T.Vector3(...props.bbox_max))
    const planes = p.clip ? [new T.Plane(new T.Vector3(0, 1, 0), -center.y).applyMatrix4(cad.matrix)] : []
    for (const obj of cad.children) {
      if (obj instanceof T.Mesh || obj instanceof T.Line) {
        obj.material.clippingPlanes = planes
        obj.material.clipShadows = true
      }
    }
    const mat = surface.material
    mat.wireframe = layers.mode === 'Wire'
    mat.transparent = layers.mode !== 'Solid'
    mat.opacity = mat.wireframe ? 0.33 : mat.transparent ? 0.25 : 1
    mat.side = layers.mode === 'Solid' && !p.clip ? T.FrontSide : T.DoubleSide
    mat.needsUpdate = true
    outline.material.opacity = layers.mode === 'Solid' ? 0.29 : 0.82
    const old = cad.getObjectByName('annotations')
    if (old) {
      cad.remove(old)
      dispose(old)
    }
    const annotations = new T.Group()
    annotations.name = 'annotations'
    cad.add(annotations)
    if (layers.box) annotations.add(new T.Box3Helper(bounds, new T.Color(0x244763)))
    if (layers.plane) {
      const plane = new T.Mesh(
        new T.PlaneGeometry(props.bbox[0] * 1.08, Math.max(props.bbox[2] * 1.55, props.bbox[1] * 0.44)),
        new T.MeshBasicMaterial({
          side: T.DoubleSide,
          color: 0x08745b,
          transparent: true,
          opacity: 0.36,
          depthWrite: false,
        }),
      )
      plane.rotation.x = Math.PI / 2
      plane.position.copy(center)
      annotations.add(plane)
    }
    if (p.focus && !p.stock && !p.outline) {
      const dot = new T.Mesh(
        new T.SphereGeometry(Math.hypot(...props.bbox) * 0.022, 20, 12),
        new T.MeshBasicMaterial({ color: 0x895008, transparent: true, depthTest: false, opacity: 0.8 }),
      )
      dot.position.fromArray(p.focus)
      dot.renderOrder = 6
      annotations.add(dot)
    }
    if (first || current?.layers.reset !== layers.reset) {
      if (!manualCamera || prior !== p.id || current?.layers.reset !== layers.reset) fit()
      prior = p.id
    }
    current = p
    render()
  }

  function install(p: SceneProps, loaded: Awaited<ReturnType<typeof load>>, animate: boolean) {
    if (!alive) {
      dispose(loaded.cad)
      return
    }
    dispose(root)
    root.clear()
    part = loaded
    current = p
    root.add(part.cad)
    occlusion(gl, part.surface, low ? 'preview' : 'studio')
    root.add(contact(gl, part.surface, low))
    const mat = part.surface.material
    const bake = mat.onBeforeCompile
    mat.customProgramCacheKey = () => 'studio-sweep'
    mat.onBeforeCompile = (shader, renderer) => {
      bake(shader, renderer)
      shader.uniforms.sweepHeight = sweep
      shader.fragmentShader =
        'uniform float sweepHeight;\n' +
        shader.fragmentShader.replace(
          '#include <opaque_fragment>',
          'float glint=1.-smoothstep(0.,4.5,abs(sweepHeight-rawPoint.z)); outgoingLight=mix(outgoingLight,vec3(0.015,0.51,0.30),0.68*glint);\n#include <opaque_fragment>',
        )
    }
    started = -1
    sweep.value = -1e6
    canvas.dataset.sweep = 'none'
    apply(p, true)
    cancelAnimationFrame(request)
    draw()
    p.ready()
    if (animate && !reduced.matches) {
      started = 0
      render()
    }
  }
  return {
    apply,
    install,
    close() {
      alive = false
      observer.disconnect()
      cancelAnimationFrame(request)
      canvas.removeEventListener('webglcontextlost', lost)
      controls.dispose()
      dispose(root)
      clean()
      gl.dispose()
      gl.forceContextLoss()
    },
  }
}

export default function Scene(p: SceneProps) {
  const canvas = useRef<HTMLCanvasElement>(null),
    api = useRef<ReturnType<typeof studio> | null>(null)
  const latest = useRef(p),
    swept = useRef<string | undefined>(undefined)
  latest.current = p
  useLayoutEffect(() => {
    const ref = canvas.current!
    try {
      if (!ref.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'high-performance' })) {
        p.fail()
        return
      }
      api.current = studio(
        ref,
        () => latest.current.fail(),
        () => latest.current.pause(),
      )
    } catch {
      p.fail()
    }
    return () => {
      api.current?.close()
      api.current = null
    }
  }, [])
  useLayoutEffect(() => {
    if (!api.current) return
    const ctrl = new AbortController()
    if (!p.sweepKey) swept.current = undefined
    load(p, ctrl.signal)
      .then((part) => {
        if (ctrl.signal.aborted) {
          dispose(part.cad)
          return
        }
        const animate = !!p.sweepKey && swept.current !== p.sweepKey
        swept.current = p.sweepKey
        api.current?.install(latest.current, part, animate)
      })
      .catch(() => {
        if (!ctrl.signal.aborted) p.fail()
      })
    return () => ctrl.abort()
  }, [p.id, p.mesh, p.edges, p.stock, p.outline, p.tool, p.ghost, p.sweepKey])
  useLayoutEffect(() => {
    api.current?.apply(p)
  }, [p.layers, p.focus, p.clip])
  return <canvas ref={canvas} aria-label="Orbit the displayed CAD solid" tabIndex={0} />
}
