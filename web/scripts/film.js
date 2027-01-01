// A silent, frame-indexed CAD film. All geometry, section planes and readings
// come from the registered meshes and the frozen presentation.
import * as T from 'three'
import { loadPart } from './thumbnail'
import { contact, illuminate } from '../src/render/optics'
import { occlusion } from '../src/render/occlusion'

const layout = {
  pitch: [-139, -18, -0.23],
  port: [0, 0, 0.18],
  pin: [135, 1, -0.36],
  blend: [-131, 131, 0.24],
  cutters: [-3, 122, -0.38],
  mirror: [132, 138, -0.17],
}
const ink = '#18232f',
  muted = '#526171',
  fault = '#b84118',
  pass = '#02745b'
const ease = (n) => {
  const u = T.MathUtils.clamp(n, 0, 1)
  return u ** 3 * (10 - 15 * u + 6 * u * u)
}
const ramp = (t, a, b) => ease((t - a) / (b - a))
const value = (v) => v.toLocaleString('en-US', { maximumFractionDigits: 2 })
async function font(data, name) {
  const face = new FontFace(name, Uint8Array.from(atob(data), (c) => c.charCodeAt(0)).buffer, {
    weight: '100 900',
    ...(name === 'Inter' ? { variationSettings: "'opsz' 32" } : {}),
  })
  document.fonts.add(await face.load())
}

// Light travels over the solid in object space. No overlay is used to
// fabricate the measured residual or to deform the metal during a cut.
function finish(renderer, part, lights, section, role) {
  occlusion(renderer, part.surface, 'film')
  const mat = part.surface.material
  mat.color.set(role === 'cutters' ? 0xc4d2e2 : role === 'port' ? 0xd6e0ec : 0xb3c1d0)
  mat.roughness = role === 'cutters' ? 0.214 : 0.255
  mat.metalness = 0.79
  part.outline.material.opacity = 0.18
  const bake = mat.onBeforeCompile
  mat.customProgramCacheKey = () => 'precision-' + section
  mat.onBeforeCompile = (s, gl) => {
    bake(s, gl)
    Object.assign(s.uniforms, lights)
    s.fragmentShader =
      'uniform float softKey, scanZ;\n' +
      s.fragmentShader.replace(
        '#include <opaque_fragment>',
        `
        float laid = dot(rawPoint, vec3(1., -.38, .27)) / modelSize;
        float lane = (laid-softKey) + N.x * .24 - N.y * .15;
        float spec = exp(-32.*lane*lane);
        float flag = exp(-19.*(lane+.25)*(lane+.25));
        // Micro-grooves stay antialiased when moving from macro to wide.
        float u = dot(rawPoint, vec3(.06,1.,1.7));
        float grain = sin(u*22.) * (1.-smoothstep(.03,.22,fwidth(u)));
        vec3 steel = max(vec3(.003),outgoingLight*1.11-vec3(.063,.063,.062));
        steel *= (1.-flag*.17+.018*grain);
        steel += vec3(.26,.29,.31)*spec*occlusion*(.84+.16*N.z);
        steel += vec3(.012,.022,.036) * (.5+.5*N.z);
        float rim = pow(1.0-abs(dot(normal, normalize(vViewPosition))),4.);
        steel += rim*.10*occlusion;
        outgoingLight=steel;
        ${
          section
            ? `
        float cutFace = step(.9999,-N.y) * (1.-step(.015,abs(rawPoint.y)));
        vec3 cutTint=vec3(.51,.57,.63)*(.97+.11*local.z-.19*local.x+.15*spec);
        outgoingLight = mix(outgoingLight,cutTint*(.24+.76*occlusion),cutFace);
        float dist=abs(scanZ-rawPoint.z);
        float stripe=exp(-.075*dist*dist);
        outgoingLight=mix(outgoingLight,vec3(.007,.60,.38),.67*stripe);
        outgoingLight+= vec3(.32,.69,.51)*exp(-4.*dist*dist);
        `
            : ''
        }
        #include <opaque_fragment>
      `,
      )
  }
}

window.setup = async ({ parts, body, fail, selected, film, inter, mono, scale = 1.5 }) => {
  await Promise.all([font(mono, 'Mono'), font(inter, 'Inter')])
  const renderer = new T.WebGLRenderer({
    alpha: true,
    antialias: true,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  })
  const W = 1920,
    H = 1080
  renderer.setSize(W * scale, H * scale)
  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d', { alpha: false })
  ctx.imageSmoothingQuality = 'high'
  const scene = new T.Scene()
  illuminate(renderer, scene, 290)
  scene.background = null
  scene.environmentIntensity = 0.93
  const camera = new T.OrthographicCamera(-210, 210, 118, -118, 1, 1500)
  const lights = { softKey: { value: 0 }, scanZ: { value: -30 } }
  const make = async (data, role, cut = false) => {
    const part = await loadPart(data)
    finish(renderer, part, lights, cut, role)
    const group = new T.Group()
    group.add(part.cad)
    const base = contact(renderer, part.surface)
    group.add(base)
    const shade = base.clone()
    shade.material = base.material.clone()
    shade.material.opacity = 0.36
    shade.scale.set(1.08, 1.09, 1)
    shade.position.x += 1.5
    shade.position.z -= 1.3
    group.add(shade)
    scene.add(group)
    return { ...part, group, role }
  }
  const members = []
  for (const role of Object.keys(layout)) members.push(await make(parts[role], role))
  const blocked = await make(body, 'port')
  const initial = await make(fail, 'port', true)
  const verified = await make(selected, 'port', true)
  const outer = members.find((p) => p.role === 'port')
  const interval = film.frames / film.fps
  const { before, after, initial: r0, rejected, parent, selected: r2, passed, required, unit, patch } = film
  const [probeX, probeY] = film.probe
  const background = ctx.createRadialGradient(W * 0.5, H * 0.42, 40, W * 0.5, H * 0.42, 620)
  background.addColorStop(0, '#e9eff5')
  background.addColorStop(0.54, '#f6f8fb')
  background.addColorStop(1, '#ffffff')
  const surface = (part) => {
    for (const p of [outer, blocked, initial, verified]) p.group.visible = p === part
    renderer.render(scene, camera)
    ctx.fillStyle = background
    ctx.fillRect(0, 0, W, H)
    ctx.drawImage(renderer.domElement, 0, 0, W, H)
  }
  function line(x, y, x2, y2, color, weight = 2) {
    ctx.strokeStyle = color
    ctx.lineWidth = weight
    ctx.beginPath()
    ctx.moveTo(x, y)
    ctx.lineTo(x2, y2)
    ctx.stroke()
  }
  function project(part, x, y, z) {
    const v = new T.Vector3(x, y, z).applyMatrix4(part.cad.matrixWorld).project(camera)
    return [((v.x + 1) * W) / 2, ((1 - v.y) * H) / 2]
  }
  // Registered 3D scenes share one camera at every wipe. The divider
  // reveals the next measured state, never an interpolated geometry.
  function wipe(a, b, x, horizontal = false, accent = '#6e8291') {
    const extent = horizontal ? H : W
    if (x <= 0 || x >= 1) {
      surface(x <= 0 ? a : b)
      return
    }
    surface(a)
    const cut = extent * x
    ctx.save()
    ctx.beginPath()
    if (horizontal) ctx.rect(0, 0, W, cut)
    else ctx.rect(0, 0, cut, H)
    ctx.clip()
    surface(b)
    ctx.restore()
    ctx.save()
    if (horizontal) {
      ctx.translate(0, cut)
      ctx.rotate(-Math.PI / 2)
    } else ctx.translate(cut, 0)
    const long = horizontal ? W : H
    const light = ctx.createLinearGradient(-44, 0, 32, 0)
    light.addColorStop(0, '#ffffff00')
    light.addColorStop(0.56, '#ffffffa0')
    light.addColorStop(1, '#ffffff00')
    ctx.globalAlpha = Math.min(1, 7 * x, 7 * (1 - x))
    ctx.fillStyle = light
    ctx.fillRect(-44, 0, 76, long)
    const band = ctx.createLinearGradient(0, 0, 0, long)
    band.addColorStop(0, accent + '00')
    band.addColorStop(0.22, accent + 'aa')
    band.addColorStop(0.72, accent + 'aa')
    band.addColorStop(1, accent + '00')
    line(0, 0, 0, long, band, 3)
    ctx.restore()
  }
  // Project the registered right-port axis onto the top plane. The orbit
  // highlights the feature and is not included in any geometric reading.
  function locate(part, color, alpha, phase) {
    if (alpha <= 0) return
    ctx.save()
    ctx.globalAlpha = alpha
    ctx.lineJoin = 'round'
    ctx.lineCap = 'round'
    const z = film.probe[5]
    function arc(radius, a, b, weight, paint) {
      const steps = 100
      ctx.beginPath()
      for (let i = 0; i <= steps; i++) {
        const turn = a + ((b - a) * i) / steps
        const [x, y] = project(part, probeX + radius * Math.cos(turn), probeY + radius * Math.sin(turn), z)
        if (!i) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }
      ctx.lineWidth = weight
      ctx.strokeStyle = paint
      ctx.stroke()
    }
    arc(13.4, 0, 2 * Math.PI, 11, '#ffffff85')
    arc(13.4, 0, 2 * Math.PI, 6, color)
    for (let k = 0; k < 4; k++) {
      const a = phase + (Math.PI * k) / 2
      arc(16, a, a + 0.58, 4, color)
    }
    ctx.restore()
  }
  // Render the two baselines on a supersampled transparent plate. The
  // label and the reading have independent timings and optical tracking.
  const plate = document.createElement('canvas')
  const topLine = 770
  const aa = 2
  plate.width = W * aa
  plate.height = (H - topLine) * aa
  const type = plate.getContext('2d')
  type.scale(aa, aa)
  type.translate(0, -topLine)
  type.fontKerning = 'normal'
  type.textRendering = 'geometricPrecision'
  const run = (copy, size, weight, paint, tracking = 0, face = 'Inter') => ({
    copy,
    size,
    weight,
    paint,
    tracking,
    face,
  })
  function measure(r) {
    type.font = r.weight + ' ' + r.size + 'px ' + r.face
    type.letterSpacing = r.tracking + 'px'
    return type.measureText(r.copy).width
  }
  function print(r, x, y) {
    const w = measure(r)
    if (x < 36 || x + w > W - 36) throw Error('Title exceeds its safe area')
    type.fillStyle = r.paint
    type.fillText(r.copy, x, y)
    return w
  }
  function rule(x, y, u, v, color, width = 2.5) {
    type.beginPath()
    type.moveTo(x, y)
    type.lineTo(u, v)
    type.strokeStyle = color
    type.lineWidth = width
    type.stroke()
  }
  function cap(left, right, color, y) {
    const a = run(left, 40, 620, color, 3.0),
      b = run(right, 40, 505, muted, 3.2)
    const x = (W - measure(a) - measure(b) - 100) / 2
    const center = x + print(a, x, y) + 50
    rule(center - 24, y - 15, center + 24, y - 15, '#9da9b4', 2.5)
    print(b, center + 50, y)
  }
  function reading(clear, y) {
    const amount = run(value(before), clear ? 80 : 98, clear ? 400 : 475, clear ? '#667381' : ink, -0.55)
    const end = run(value(after), 98, 505, pass, -0.8)
    const units = run(unit, 61, 440, clear ? pass : muted, -0.6)
    const gap = clear ? 166 + measure(end) : 0
    let x = (W - measure(amount) - gap - 19 - measure(units)) / 2
    x += print(amount, x, y)
    if (clear) {
      const y0 = y - 31
      type.lineCap = 'round'
      rule(x + 42, y0, x + 124, y0, '#7c8b99', 4)
      rule(x + 101, y0 - 22, x + 124, y0, '#7c8b99', 4)
      rule(x + 101, y0 + 22, x + 124, y0, '#7c8b99', 4)
      x += 166
      x += print(end, x, y)
    }
    print(units, x + 19, y)
  }
  const [from, to] = patch.map((s) => s.replace(/^[+-]result = /, ''))
  const old = from.match(/, (depth=\d+)\)$/)
  if (!old || from.replace(old[0], ')') !== to) throw Error('Unexpected drill edit')
  function edit(t, y) {
    // Delete exactly the measured edit, letting the closing parenthesis
    // follow it. All numbers come from the bound patch.
    const part = to.slice(0, -1)
    const open = run(part, 61, 435, ink, -0.75, 'Mono')
    const param = run(', ' + old[1], 61, 435, fault, -0.75, 'Mono')
    const paren = run(')', 61, 435, ink, -0.75, 'Mono')
    const width = measure(param)
    const remove = ramp(t, 7.48, 7.93)
    const left = (W - measure(open) - measure(paren) - width * (1 - remove)) / 2
    const prefix = from.slice(0, from.indexOf('.') + 1)
    const base = { ...open, copy: prefix, paint: muted }
    const x =
      left +
      print(base, left, y) +
      print({ ...open, copy: part.slice(prefix.length) }, left + measure(base), y)
    type.save()
    type.globalAlpha *= 1 - ramp(t, 7.23, 7.47)
    print(param, x, y)
    const length = ramp(t, 6.77, 7.1)
    if (length > 0) rule(x + 66, y - 22, x + 66 + (width - 62) * length, y - 22, fault, 4)
    type.restore()
    print(paren, x + width * (1 - remove), y)
  }
  function title(t, a, b) {
    if (t <= a || t >= b) return
    type.clearRect(0, topLine, W, H - topLine)
    for (const level of [0, 1]) {
      const start = a + level * 0.095
      const show = ramp(t, start, start + 0.34)
      const hide = ramp(t, b - 0.23, b)
      if (show === 0 || hide === 1) continue
      type.save()
      type.globalAlpha = show * (1 - hide)
      type.translate(0, (1 - show) * 19 - hide * 10)
      if (level === 0) {
        if (t < 6) cap('R' + r0, 'RESIDUAL STOCK', fault, 869)
        else if (t < 9) cap('R' + rejected + ' REJECTED', 'R' + r2 + ' FROM R' + parent, fault, 869)
        else cap('R' + r2, passed + '/' + required + ' CHECKS PASSED', pass, 869)
      } else if (t >= 6 && t < 9) edit(t, 986)
      else reading(t >= 9, 997)
      type.restore()
    }
    ctx.drawImage(plate, 0, topLine, W, H - topLine)
  }
  window.sample = (n, preview = false) => {
    if (!Number.isInteger(n) || n < 0 || n > film.frames) throw Error('Invalid frame')
    const t = n / film.fps
    const angle = (2 * Math.PI * (t % interval)) / interval
    const fly = ramp(t, 1.02, 3.3) * (1 - ramp(t, 11.72, 13.81))
    const leave = ramp(t, 1.03, 2.73) * (1 - ramp(t, 12.15, 13.66))
    const inspect = ramp(t, 2.94, 5.77) * (1 - ramp(t, 10.22, 12.15))
    const yaw =
      0.062 +
      0.121 * Math.sin(2 * angle) +
      0.175 * fly -
      0.285 * inspect +
      0.056 * Math.sin(3 * angle) * inspect
    const elevation = 0.88 + 0.064 * Math.sin(2 * angle) - 0.27 * fly - 0.32 * inspect
    const width = 471 - 295 * fly - 32 * inspect - 4 * Math.sin(angle * 2)
    const h = (width * 9) / 16
    const bias = 0.121 * ramp(t, 3.04, 4.45) * (1 - ramp(t, 11.18, 12.28))
    const look = new T.Vector3(1.1 * inspect, 15 + 4 * fly, 66 * (1 - fly) - 10 * inspect)
    Object.assign(camera, {
      left: -width / 2,
      right: width / 2,
      top: h * (0.5 - bias),
      bottom: -h * (0.5 + bias),
    })
    camera.position
      .copy(look)
      .addScaledVector(new T.Vector3(Math.sin(yaw), elevation, Math.cos(yaw)).normalize(), 720)
    camera.lookAt(look)
    camera.updateProjectionMatrix()
    for (const part of [...members, blocked, initial, verified]) {
      const [x, z, rotation] = layout[part.role]
      const port = part.role === 'port'
      const spread = 1 + leave * (Math.abs(x) > 100 ? 1.06 : 1.5)
      part.group.visible = port || leave < 1
      part.group.position.set(x * spread, 0, z * spread)
      part.group.rotation.y = rotation + (port ? -0.37 * fly + 0.115 * inspect : 0.12 * leave)
    }
    scene.environmentRotation.y = -0.22 + 0.48 * Math.sin(angle * 2)
    scene.environmentRotation.x = -0.14 + 0.07 * Math.sin(angle * 3)
    lights.softKey.value = 0.59 * Math.sin(4 * angle - 0.43)
    lights.scanZ.value = 55 - 72 * ramp(t, 9.04, 10.33)
    if (t < 3.7) wipe(blocked, initial, ramp(t, 2.86, 3.7))
    else if (t < 9.11) wipe(initial, verified, ramp(t, 8.36, 9.11), true, '#008961')
    else if (t < 12.23) wipe(verified, outer, ramp(t, 11.53, 12.23))
    else surface(t < 13.62 ? outer : blocked)
    const markerTime = t > 13.6 ? t - interval : t
    if (markerTime < 3.31)
      locate(
        blocked,
        '#ed521f',
        ramp(markerTime, -0.29, 0.17) * (1 - ramp(markerTime, 2.88, 3.31)),
        angle * 4,
      )
    if (t > 12 && t < 13.52)
      locate(outer, '#008463', ramp(t, 12, 12.27) * (1 - ramp(t, 13.13, 13.52)), angle * 4)
    title(t, 3.59, 6)
    title(t, 6, 8.78)
    title(t, 9, 11.68)
    if (preview) {
      const small = document.createElement('canvas')
      small.width = 960
      small.height = 540
      small.getContext('2d').drawImage(canvas, 0, 0, 960, 540)
      return small.toDataURL('image/png')
    }
    return canvas.toDataURL('image/png')
  }
  const gl = renderer.getContext()
  return {
    three: T.REVISION,
    gpu: gl.getParameter(
      gl.getExtension('WEBGL_debug_renderer_info')?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER,
    ),
    camera: 'orthographic',
    layout,
    scale,
    exposure: renderer.toneMappingExposure,
  }
}
