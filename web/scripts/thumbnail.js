// Build only. Receives checked, embedded worker geometry from posters.mjs.
import * as T from 'three'
import { occlusion } from '../src/render/occlusion'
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
} from '../src/render/optics'

export const geometry = (b64) => decode(Uint8Array.from(atob(b64), (x) => x.charCodeAt(0)).buffer)
export async function loadPart(data) {
  const part = metal(await geometry(data.mesh), lineGeometry(data.edges), data.frame)
  if (data.outline) part.cad.add(sectionLine(lineGeometry(data.outline)))
  if (data.stock) part.cad.add(overlay(await geometry(data.stock), 'stock'))
  if (data.tool) part.cad.add(overlay(await geometry(data.tool), 'tool'))
  part.cad.updateMatrixWorld(true)
  return part
}
export const direction = ({ camera, frame }) =>
  new T.Vector3(...camera).transformDirection(new T.Matrix4().fromArray(frame))

let renderer
window.thumbnail = async (input) => {
  const { data, reference, width = 960, height = 600, label = '' } = input
  renderer ??= new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true })
  renderer.setSize(width * 2, height * 2)
  const scene = new T.Scene()
  const clean = illuminate(renderer, scene, 155)
  const part = await loadPart(data)
  occlusion(renderer, part.surface, 'film')
  scene.add(part.cad)
  const shadow = contact(renderer, part.surface)
  scene.add(shadow)
  const camera = new T.OrthographicCamera(-100, 100, 100, -100, 1, 1500)
  const fit = reference ? await loadPart(reference) : part
  projectFit(camera, fit.cad, direction(data), width / height, 0.855)
  if (reference) dispose(fit.cad)
  renderer.render(scene, camera)
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(renderer.domElement, 0, 0, width, height)
  if (label) {
    ctx.fillStyle = '#784105'
    ctx.font = '600 ' + Math.round(width / 39) + 'px sans-serif'
    ctx.textAlign = 'center'
    ctx.fillText(label, width / 2, height - 12)
  }
  const url = canvas.toDataURL('image/webp', 0.94)
  clean()
  dispose(scene)
  return url
}
