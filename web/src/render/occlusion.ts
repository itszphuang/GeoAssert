import * as T from 'three'

/**
 * Part-local visibility. Sample the first visible depth of the actual B-Rep mesh
 * from a Fibonacci sphere of directions. Bake the ambient term into a compact
 * 3D texture so orbit and animation need only a few trilinear reads per pixel.
 * The volume affects shading only, never measurement or section geometry.
 */
export function occlusion(
  renderer: T.WebGLRenderer,
  part: T.Mesh<T.BufferGeometry, T.MeshStandardMaterial>,
  quality: 'preview' | 'studio' | 'film',
) {
  const [columns, side, res] =
    quality === 'film' ? [12, 256, 160] : quality === 'studio' ? [7, 192, 96] : [5, 128, 64]
  const count = columns * columns
  const { geometry, material } = part
  geometry.computeBoundingBox()
  const bounds = geometry.boundingBox!
  const center = bounds.getCenter(new T.Vector3())
  const span = bounds.getSize(new T.Vector3()).length() * 1.03
  const camera = new T.OrthographicCamera(-span / 2, span / 2, span / 2, -span / 2, 0.01, span * 2)
  const depth = new T.MeshDepthMaterial({ depthPacking: T.RGBADepthPacking, side: T.DoubleSide })
  const scene = new T.Scene()
  scene.add(new T.Mesh(geometry, depth))
  const projections: T.Matrix4[] = []
  const target = new T.WebGLRenderTarget(columns * side, columns * side, {
    minFilter: T.NearestFilter,
    magFilter: T.NearestFilter,
    generateMipmaps: false,
  })
  const previous = renderer.getRenderTarget()
  const clear = renderer.getClearColor(new T.Color()),
    alpha = renderer.getClearAlpha()
  const auto = renderer.autoClear
  renderer.setRenderTarget(target)
  renderer.autoClear = false
  renderer.setClearColor(0xffffff, 1)
  renderer.clear()
  for (let i = 0; i < count; i++) {
    const angle = i * 2.39996322973 + 0.19,
      z = 1 - (2 * (i + 0.5)) / count,
      r = Math.sqrt(1 - z * z)
    const dir = new T.Vector3(Math.cos(angle) * r, Math.sin(angle) * r, z)
    camera.position.copy(center).addScaledVector(dir, span)
    camera.lookAt(center)
    camera.updateMatrixWorld()
    projections.push(new T.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse))
    target.viewport.set((i % columns) * side, Math.floor(i / columns) * side, side, side)
    renderer.setRenderTarget(target)
    renderer.render(scene, camera)
  }
  const extent = bounds.getSize(new T.Vector3())
  const unit = Math.max(extent.x, extent.y, extent.z) / res
  const grid = extent.clone().divideScalar(unit).ceil().addScalar(10)
  const origin = center.clone().addScaledVector(grid, -unit / 2)
  const tiles = Math.ceil(Math.sqrt(grid.z))
  const w = tiles * grid.x,
    h = Math.ceil(grid.z / tiles) * grid.y
  const bake = new T.WebGLRenderTarget(w, h, { depthBuffer: false })
  const quad = new T.PlaneGeometry(2, 2)
  const shader = new T.ShaderMaterial({
    uniforms: {
      projectionDepth: { value: target.texture },
      boxViews: { value: projections },
      grid: { value: grid },
      unit: { value: unit },
      origin: { value: origin },
    },
    vertexShader: 'void main(){gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader: `
      #include <packing>
      uniform sampler2D projectionDepth;
      uniform mat4 boxViews[${count}];
      uniform float unit;
      uniform vec3 origin, grid;
      void main() {
        vec2 tile=floor(gl_FragCoord.xy/grid.xy);
        vec3 cell=vec3(mod(gl_FragCoord.xy,grid.xy),tile.x+tile.y*${tiles}.+0.5);
        vec4 pt=vec4(origin+unit*cell,1.);
        vec3 bent=vec3(0.);
        float sum=0.;
        for(int i=0; i<${count}; ++i){
          mat4 M=boxViews[i];
          vec3 loc=(M*pt).xyz*0.5+0.5;
          vec2 tile=vec2(i % ${columns},i / ${columns});
          float nearest=unpackRGBAToDepth(texture2D(projectionDepth,(tile+loc.xy)/${columns}.));
          float freeRay=step(loc.z-0.0002,nearest);
          vec3 dir=-normalize(vec3(M[0].z,M[1].z,M[2].z));
          sum+=freeRay;
          bent+=dir*freeRay;
        }
        gl_FragColor=vec4(0.5+1.85*bent/${count}.,sum/${count}.);
      }`,
    depthTest: false,
    depthWrite: false,
  })
  const plane = new T.Mesh(quad, shader)
  plane.frustumCulled = false
  renderer.setRenderTarget(bake)
  renderer.render(plane, camera)
  const pixels = new Uint8Array(w * h * 4)
  renderer.readRenderTargetPixels(bake, 0, 0, w, h, pixels)
  renderer.autoClear = auto
  renderer.setRenderTarget(previous)
  renderer.setClearColor(clear, alpha)
  depth.dispose()
  quad.dispose()
  shader.dispose()
  bake.dispose()
  target.dispose()
  const data = new Uint8Array(grid.x * grid.y * grid.z * 4)
  for (let z = 0; z < grid.z; z++) {
    for (let y = 0; y < grid.y; y++) {
      const from = ((Math.floor(z / tiles) * grid.y + y) * w + (z % tiles) * grid.x) * 4
      data.set(pixels.subarray(from, from + grid.x * 4), (z * grid.y + y) * grid.x * 4)
    }
  }
  const volume = new T.Data3DTexture(data, grid.x, grid.y, grid.z)
  volume.minFilter = volume.magFilter = T.LinearFilter
  volume.needsUpdate = true
  material.addEventListener('dispose', () => volume.dispose())
  material.customProgramCacheKey = () => 'machined-aluminum'
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, {
      visibilityMap: { value: volume },
      volumeOrigin: { value: origin },
      voxel: { value: unit },
      grid: { value: grid },
      partCenter: { value: center },
      modelSize: { value: span },
    })
    const coords = 'varying vec3 rawPoint; varying vec3 rawNormal;\n'
    s.vertexShader =
      coords +
      s.vertexShader.replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\nrawPoint=position; rawNormal=normal;',
      )
    s.fragmentShader =
      coords +
      `
      uniform highp sampler3D visibilityMap;
      uniform vec3 volumeOrigin, grid, partCenter;
      uniform float voxel, modelSize;
      float accessAt(vec3 p,vec3 n) {
        vec4 v=texture(visibilityMap,p/grid);
        return clamp(dot(v.rgb-0.5,n)*1.45+v.a*0.65,0.,1.);
      }
    ` +
      s.fragmentShader.replace(
        '#include <opaque_fragment>',
        `
      vec3 N=normalize(rawNormal);
      vec3 P=(rawPoint-volumeOrigin)/voxel;
      float access=0.46*accessAt(P+N*1.25,N)+0.32*accessAt(P+N*1.95,N)+0.22*accessAt(P+N*2.8,N);
      float occlusion=0.04+0.96*pow(access,1.36);
      vec3 local=(rawPoint-partCenter)/modelSize;
      float softbox=clamp(1.08-0.59*local.x+0.63*local.z-0.22*local.y,0.65,1.5);
      outgoingLight *= occlusion*softbox*(0.83+0.59*max(0.,N.z));
      float high=max(outgoingLight.r,max(outgoingLight.g,outgoingLight.b));
      if (high>0.53) outgoingLight *= (0.53+0.39*(1.-exp(-(high-0.53)/0.39)))/high;
      #include <opaque_fragment>
    `,
      )
  }
  material.needsUpdate = true
}
