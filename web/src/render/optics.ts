/** A local, neutral studio shared by the live viewer and the offline camera. */
import * as T from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'

export type Triplet = [number, number, number]
export const finish = { color: 0xc2cbd3, metalness: 0.69, roughness: 0.315 }
export function dispose(group: T.Object3D) {
  group.traverse((node) => {
    if (!(node instanceof T.Mesh || node instanceof T.Line)) return
    node.geometry.dispose()
    const materials = Array.isArray(node.material) ? node.material : [node.material]
    for (const material of materials) {
      if (material.map) material.map.dispose()
      material.dispose()
    }
  })
}

export async function decode(bytes: ArrayBuffer) {
  // Only embedded GLBs. Never resolve a URI supplied by a model.
  const manager = new T.LoadingManager()
  manager.setURLModifier(() => {
    throw Error('External GLB resources are disabled')
  })
  const gltf = await new GLTFLoader(manager).parseAsync(bytes, '')
  const mesh = gltf.scene.getObjectByProperty('isMesh', true) as T.Mesh | undefined
  if (!mesh?.geometry?.attributes.position) throw Error('Missing geometry')
  if (!Array.isArray(mesh.material)) mesh.material.dispose()
  return mesh.geometry
}

export function lineGeometry(lines: Triplet[][]) {
  const positions = lines.flatMap((poly) => poly.slice(1).flatMap((v, i) => [...poly[i], ...v]))
  if (!positions.length || !positions.every(Number.isFinite)) throw Error('Invalid B-Rep edges')
  const geom = new T.BufferGeometry()
  geom.setAttribute('position', new T.Float32BufferAttribute(positions, 3))
  return geom
}

export function metal(mesh: T.BufferGeometry, edges: T.BufferGeometry, frame: number[]) {
  const cad = new T.Group()
  cad.matrixAutoUpdate = false
  cad.matrix.fromArray(frame)
  const surface = new T.Mesh(
    mesh,
    new T.MeshStandardMaterial({
      ...finish,
      polygonOffset: true,
      polygonOffsetFactor: 1,
      polygonOffsetUnits: 1,
    }),
  )
  surface.castShadow = surface.receiveShadow = true
  const outline = new T.LineSegments(
    edges,
    new T.LineBasicMaterial({
      color: 0x233344,
      transparent: true,
      opacity: 0.24,
      depthWrite: false,
    }),
  )
  outline.renderOrder = 2
  cad.add(surface, outline)
  return { cad, surface, outline }
}

export function overlay(geometry: T.BufferGeometry, kind: 'stock' | 'tool' | 'ghost') {
  const mat =
    kind === 'stock'
      ? new T.MeshStandardMaterial({
          color: 0xed521f,
          metalness: 0.14,
          roughness: 0.44,
          emissive: 0x621600,
          emissiveIntensity: 0.54,
        })
      : new T.MeshStandardMaterial({
          color: kind === 'tool' ? 0xf69a15 : 0x485a78,
          transparent: true,
          opacity: kind === 'tool' ? 0.81 : 0.25,
          wireframe: kind === 'ghost',
          depthWrite: false,
          metalness: 0.14,
          roughness: 0.36,
        })
  // The hatching belongs only to the exposed CAD cut face of measured
  // stock. It stays legible when orange and aluminum have similar luminance.
  if (kind === 'stock') {
    mat.customProgramCacheKey = () => 'residual-hatching'
    mat.onBeforeCompile = (shader) => {
      const varying = 'varying vec3 stockPoint; varying vec3 stockNormal;\n'
      shader.vertexShader =
        varying +
        shader.vertexShader.replace(
          '#include <begin_vertex>',
          '#include <begin_vertex>\nstockPoint=position; stockNormal=normal;',
        )
      shader.fragmentShader =
        varying +
        shader.fragmentShader.replace(
          '#include <opaque_fragment>',
          `
        float axis=(stockPoint.x-stockPoint.z)*0.70710678/3.8;
        float aa=max(0.01,0.58*fwidth(axis));
        float ruled=1.-smoothstep(0.067-aa,0.067+aa,abs(fract(axis)-0.5));
        float face=step(0.9999,-normalize(stockNormal).y);
        outgoingLight=mix(outgoingLight,vec3(0.009,0.004,0.002),ruled*face);
        #include <opaque_fragment>
      `,
        )
    }
  }
  const object = new T.Mesh(geometry, mat)
  object.renderOrder = 4
  return object
}

export function sectionLine(lines: T.BufferGeometry) {
  const edge = new T.LineSegments(
    lines,
    new T.LineBasicMaterial({
      color: 0xad431f,
      depthWrite: false,
      transparent: true,
      opacity: 0.94,
    }),
  )
  edge.renderOrder = 3
  return edge
}

function softboxes(renderer: T.WebGLRenderer, low: boolean) {
  const room = new T.Scene()
  room.background = new T.Color(0x29303b)
  function panel(x: number, y: number, z: number, w: number, h: number, intensity: number, color = 0xffffff) {
    const mat = new T.MeshBasicMaterial({ color, side: T.DoubleSide })
    mat.color.multiplyScalar(intensity)
    const box = new T.Mesh(new T.PlaneGeometry(w, h), mat)
    box.position.set(x, y, z)
    box.lookAt(0, 0, 0)
    room.add(box)
  }
  panel(-4, 8, 2, 13, 7, 3.35)
  panel(4, 6, -6, 8, 3.5, 5.3, 0xf4f8ff)
  panel(-7, 2, -4, 4, 11, 2.55)
  panel(7, 1, 1, 5, 12, 1.8, 0xe6efff)
  panel(-5, 2, 6, 8, 8, 1.15)
  panel(3, 2, 8, 2, 10, 3.35)
  panel(0, -5, 0, 19, 18, 0.45, 0xeef2f8)
  // Intervening flags give the curved and chamfered faces dark reflected lines.
  panel(2, 0, -5, 11, 1.1, 0.013)
  panel(-1, 0, 5, 8, 0.68, 0.024)
  const pmrem = new T.PMREMGenerator(renderer)
  const env = pmrem.fromScene(room, 0.012, 0.1, 50, { size: low ? 64 : 192 })
  pmrem.dispose()
  dispose(room)
  return env
}

export function illuminate(renderer: T.WebGLRenderer, scene: T.Scene, span: number, low = false) {
  scene.background = new T.Color(0xffffff)
  const env = softboxes(renderer, low)
  scene.environment = env.texture
  scene.environmentIntensity = 0.8
  const key = new T.DirectionalLight(0xffffff, 2.15)
  key.position.set(-0.48, 1, 0.42).multiplyScalar(span)
  const rim = new T.DirectionalLight(0xe1edff, 0.95)
  rim.position.set(0.5, 0.36, -0.9)
  const fill = new T.HemisphereLight(0xf7faff, 0xa4afbe, 0.39)
  if (!low) {
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = T.PCFSoftShadowMap
    key.castShadow = true
    const r = span * 0.58
    Object.assign(key.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 0.01, far: span * 2.6 })
    key.shadow.camera.updateProjectionMatrix()
    key.shadow.mapSize.set(2048, 2048)
    key.shadow.bias = -0.00018
    key.shadow.normalBias = span * 0.00045
    key.shadow.intensity = 0.7
  }
  scene.add(key, rim, fill)
  return () => {
    scene.environment = null
    scene.remove(key, rim, fill)
    env.dispose()
    key.shadow.dispose()
    key.dispose()
    rim.dispose()
    fill.dispose()
  }
}

/** One projection per solid, softened on a local canvas. It stays fixed on orbit. */
export function contact(renderer: T.WebGLRenderer, surface: T.Mesh, low = false) {
  surface.updateWorldMatrix(true, false)
  const box = new T.Box3().setFromObject(surface, true)
  const center = box.getCenter(new T.Vector3())
  const dims = box.getSize(new T.Vector3())
  const spread = Math.max(dims.x, dims.z) * 1.6
  const s = low ? 128 : 512
  const camera = new T.OrthographicCamera(-spread / 2, spread / 2, spread / 2, -spread / 2, 0.01, dims.y + 2)
  camera.position.set(center.x, box.max.y + 1, center.z)
  camera.up.set(0, 0, -1)
  camera.lookAt(center)
  const scene = new T.Scene()
  const mat = new T.MeshBasicMaterial({ color: 0x000000, side: T.DoubleSide })
  const cast = new T.Mesh(surface.geometry, mat)
  cast.matrixAutoUpdate = false
  cast.matrix.copy(surface.matrixWorld)
  scene.add(cast)
  const dest = new T.WebGLRenderTarget(s, s)
  const old = renderer.getRenderTarget()
  const clear = renderer.getClearColor(new T.Color()),
    alpha = renderer.getClearAlpha()
  renderer.setRenderTarget(dest)
  renderer.setClearColor(0, 0)
  renderer.render(scene, camera)
  const pixels = new Uint8Array(s * s * 4)
  renderer.readRenderTargetPixels(dest, 0, 0, s, s, pixels)
  renderer.setRenderTarget(old)
  renderer.setClearColor(clear, alpha)
  dest.dispose()
  mat.dispose()
  const make = () => {
    const c = document.createElement('canvas')
    c.width = c.height = s
    return c.getContext('2d')!
  }
  const src = make(),
    blur = make()
  src.putImageData(new ImageData(new Uint8ClampedArray(pixels.buffer), s, s), 0, 0)
  for (const [radius, x, y, strength] of [
    [0.04, 0.027, 0.012, 0.22],
    [0.011, 0.006, 0.001, 0.32],
  ]) {
    blur.filter = 'blur(' + s * radius + 'px)'
    blur.globalAlpha = strength
    blur.drawImage(src.canvas, x * s, y * s)
  }
  const tex = new T.CanvasTexture(blur.canvas)
  tex.flipY = false
  const plane = new T.Mesh(
    new T.PlaneGeometry(spread, spread),
    new T.MeshBasicMaterial({
      map: tex,
      transparent: true,
      depthWrite: false,
      side: T.DoubleSide,
    }),
  )
  plane.position.set(center.x, box.min.y - 0.07, center.z)
  plane.rotation.x = -Math.PI / 2
  plane.renderOrder = -1
  return plane
}

export function projectFit(
  camera: T.OrthographicCamera,
  object: T.Object3D,
  direction: T.Vector3,
  ratio: number,
  fill = 0.88,
) {
  object.updateWorldMatrix(true, true)
  const center = new T.Box3().setFromObject(object, true).getCenter(new T.Vector3())
  camera.position.copy(center).addScaledVector(direction.clone().normalize(), 600)
  camera.lookAt(center)
  camera.updateMatrixWorld()
  const box = new T.Box3(),
    pos = new T.Vector3()
  object.traverse((child) => {
    if (!(child instanceof T.Mesh)) return
    const attr = child.geometry.attributes.position
    for (let i = 0; i < attr.count; i++) {
      pos.fromBufferAttribute(attr, i).applyMatrix4(child.matrixWorld).applyMatrix4(camera.matrixWorldInverse)
      box.expandByPoint(pos)
    }
  })
  const offset = box.getCenter(new T.Vector3())
  offset.z = 0
  offset.applyQuaternion(camera.quaternion)
  camera.position.add(offset)
  const dims = box.getSize(new T.Vector3())
  const height = Math.max(dims.x / ratio, dims.y) / fill
  Object.assign(camera, {
    top: height / 2,
    bottom: -height / 2,
    left: (-height * ratio) / 2,
    right: (height * ratio) / 2,
  })
  camera.updateProjectionMatrix()
  camera.updateMatrixWorld()
  return center.add(offset)
}
