// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The trees of a map, each where a survey found it and as tall: ironwoods, as
// Midway's are, open and feathery on a bare trunk, and low shrubs. One tree is
// built here of cards of drooping needles, a coarser one from the same
// pictures, and one for afar painted from the first; each is drawn over its
// own range of distance, and they pass from one to the next grain by grain.
import * as THREE from 'three'

export interface Tree {
  x: number // its foot in the chart, m
  z: number
  height: number
  radius: number // its crown's
}

const RECORD = 6 // bytes: x and z in eighths of a metre from the corner, the height in eighths, the crown in twenty-fourths
export const SHRUB = 3 // m: what stands lower is a shrub

// trees_read reads a map's trees, laid from a corner of the chart.
export function trees_read(data: ArrayBuffer, x: number, z: number): Tree[] {
  const view = new DataView(data)
  const list: Tree[] = []
  for (let at = 0; at + RECORD <= data.byteLength; at += RECORD)
    list.push({
      x: x + view.getUint16(at, true) / 8,
      z: z + view.getUint16(at + 2, true) / 8,
      height: view.getUint8(at + 4) / 8,
      radius: view.getUint8(at + 5) / 24,
    })
  return list
}

// The bands of distance, m, each kind of tree is drawn over: it comes in over
// the first two, and goes over the last two.
const BANDS = { near: [-2, -1, 120, 160], middle: [120, 160, 520, 640], far: [520, 640, 15000, 16500], shrub: [-2, -1, 900, 1200], every: [-2, -1, 15000, 16500] }
export const SEEN = BANDS.far[3]

function chance(seed: number) {
  let draw = seed
  return () => (draw = (draw * 16807) % 2147483647) / 2147483647
}

class Cards {
  position: number[] = []
  normal: number[] = []
  uv: number[] = []
  colour: number[] = []

  // card adds a picture standing on a point: its middle, the ways it runs
  // across and up, and how bright it is at its foot and its head
  card(foot: THREE.Vector3, across: THREE.Vector3, up: THREE.Vector3, [u0, v0, u1, v1]: number[], low: number, high: number, middle: THREE.Vector3) {
    const at = (s: number, t: number) => foot.clone().addScaledVector(across, s).addScaledVector(up, t)
    const corners = [at(-0.5, 0), at(0.5, 0), at(0.5, 1), at(-0.5, 1)]
    const uv = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]]
    for (const k of [0, 1, 2, 0, 2, 3]) {
      const p = corners[k]
      this.position.push(p.x, p.y, p.z)
      const n = p.clone().sub(middle)
      n.y = n.y * 1.4 + 0.35
      n.normalize()
      this.normal.push(n.x, n.y, n.z)
      this.uv.push(...uv[k])
      const shade = k === 0 || k === 1 ? low : high
      this.colour.push(shade, shade, shade)
    }
  }

  // limb adds a tapering stem of wood
  limb(from: THREE.Vector3, to: THREE.Vector3, thick: number, thin: number, sides: number) {
    const way = to.clone().sub(from).normalize()
    const a = new THREE.Vector3(Math.abs(way.y) > 0.9 ? 1 : 0, Math.abs(way.y) > 0.9 ? 0 : 1, 0).cross(way).normalize()
    const b = way.clone().cross(a)
    const ring = (at: THREE.Vector3, r: number, k: number) => {
      const w = (2 * Math.PI * k) / sides
      return { p: at.clone().addScaledVector(a, Math.cos(w) * r).addScaledVector(b, Math.sin(w) * r), n: a.clone().multiplyScalar(Math.cos(w)).addScaledVector(b, Math.sin(w)) }
    }
    for (let k = 0; k < sides; k++) {
      const quad = [ring(from, thick, k), ring(from, thick, k + 1), ring(to, thin, k + 1), ring(to, thin, k)]
      for (const m of [0, 1, 2, 0, 2, 3]) {
        const { p, n } = quad[m]
        this.position.push(p.x, p.y, p.z)
        this.normal.push(n.x, n.y, n.z)
        this.uv.push(0.985, 0.985 - (m === 2 || m === 3 ? 0.02 : 0)) // the picture's corner of bark
        this.colour.push(1, 1, 1)
      }
    }
  }

  geometry(): THREE.BufferGeometry {
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.position), 3))
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(this.normal), 3))
    g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(this.uv), 2))
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(this.colour), 3))
    return g
  }
}

// The picture's quarters: two sprays of needles, a whole bough, and the bark.
const SPRAYS = [
  [0.01, 0.51, 0.49, 0.99],
  [0.51, 0.51, 0.95, 0.95],
  [0.01, 0.01, 0.49, 0.49],
  [0.51, 0.01, 0.99, 0.49],
]

// ironwood builds one tree a metre tall whose crown is a metre in radius, to
// be drawn out to each one's own size.
export function ironwood(boughs: number, cards: number, size: number, sides: number, seed: number): THREE.BufferGeometry {
  const random = chance(seed)
  const made = new Cards()
  const middle = new THREE.Vector3(0, 0.5, 0)
  const spine = (t: number) => new THREE.Vector3(Math.sin(t * 4 + 1) * 0.05 * t, t, Math.cos(t * 3.1) * 0.05 * t)
  for (const [t0, t1] of [[-0.03, 0.35], [0.35, 0.7], [0.7, 0.96]]) made.limb(spine(t0), spine(t1), 0.05 * (1 - t0 * 0.8), 0.05 * (1 - t1 * 0.85), sides)
  for (let k = 0; k < boughs; k++) {
    const t = 0.24 + 0.72 * ((k + random() * 0.6) / boughs)
    // widest a little below its middle, drawn in to a ragged head
    const reach = (t < 0.42 ? 0.62 + (t - 0.24) * 2 : 1 - ((t - 0.42) / 0.58) ** 1.5 * 0.86) * (0.58 + random() * 0.66)
    const way = k * 2.399963 + random() * 0.7
    const root = spine(t - 0.05)
    const tip = new THREE.Vector3(Math.cos(way) * reach * 0.8, t + 0.05 + random() * 0.05, Math.sin(way) * reach * 0.8).add(new THREE.Vector3(root.x, 0, root.z))
    if (sides > 3) made.limb(root, tip, 0.014, 0.004, 3)
    for (let n = 0; n < cards; n++) {
      const s = cards === 1 ? 0.72 : 0.38 + (0.7 * (n + random() * 0.5)) / cards
      const at = root.clone().lerp(tip, s)
      const turn = way + (random() - 0.5) * 2.4
      const wide = size * (0.8 + random() * 0.45)
      const tall = size * 0.34 * (0.85 + random() * 0.4) // the crown's metres are not the trunk's: a tree is about three times as tall as its crown is wide
      const lean = 0.35 + random() * 0.5
      const up = new THREE.Vector3(Math.cos(turn) * lean * wide, tall, Math.sin(turn) * lean * wide)
      const across = new THREE.Vector3(-Math.sin(turn) * wide, 0, Math.cos(turn) * wide)
      const out = Math.hypot(at.x, at.z)
      const light = 0.42 + 0.38 * t + 0.3 * out
      made.card(at.clone().addScaledVector(up, -0.42), across, up, SPRAYS[Math.floor(random() * 4)], light * 0.72, light, middle)
    }
  }
  return made.geometry()
}

export function shrub(seed: number): THREE.BufferGeometry {
  const random = chance(seed)
  const made = new Cards()
  const middle = new THREE.Vector3(0, 0, 0)
  for (let k = 0; k < 9; k++) {
    const way = k * 2.4
    const out = k === 0 ? 0 : 0.3 + random() * 0.45
    const at = new THREE.Vector3(Math.cos(way) * out, -0.08, Math.sin(way) * out)
    const wide = 0.95 + random() * 0.4
    const turn = way + random()
    const up = new THREE.Vector3(Math.cos(way) * 0.35, 1.05 - out * 0.4, Math.sin(way) * 0.35)
    made.card(at, new THREE.Vector3(-Math.sin(turn) * wide, 0, Math.cos(turn) * wide), up, SPRAYS[2 + (k % 2)], 0.45, 1, middle)
  }
  return made.geometry()
}

// needles paints the sprays: the colour over the whole picture, so that none
// of a ground shows at an edge, and the shape apart in its alpha.
export function needles(anisotropy: number): { map: THREE.Texture; alpha: THREE.Texture } {
  const size = 1024
  const make = (ground: string) => {
    const c = document.createElement('canvas')
    c.width = c.height = size
    const x = c.getContext('2d')!
    x.fillStyle = ground
    x.fillRect(0, 0, size, size)
    x.lineCap = 'round'
    return x
  }
  const map = make('#66724a')
  const alpha = make('#000')
  const random = chance(23)
  const line = (x0: number, y0: number, x1: number, y1: number, bend: number, wide: number, colour: string) => {
    for (const [x, shade] of [[map, colour], [alpha, '#fff']] as [CanvasRenderingContext2D, string][]) {
      x.strokeStyle = shade
      x.lineWidth = wide
      x.beginPath()
      x.moveTo(x0, y0)
      x.quadraticCurveTo((x0 + x1) / 2, (y0 + y1) / 2 - bend, x1, y1)
      x.stroke()
    }
  }
  const half = size / 2
  for (let q = 0; q < 4; q++) {
    const left = (q % 2) * half
    const top = q < 2 ? 0 : half
    for (const x of [map, alpha]) {
      x.save()
      x.beginPath()
      x.rect(left + 4, top + 4, half - 8, half - 8)
      x.clip()
    }
    const foot = [left + half / 2, top + half - 10]
    const twigs = q < 2 ? 11 : 17
    for (let k = 0; k < twigs; k++) {
      const way = -Math.PI / 2 + (((k + 0.5) / twigs - 0.5) * 2.5 + (random() - 0.5) * 0.3)
      const long = half * (0.46 + random() * 0.4) * (1 - 0.28 * Math.abs(Math.cos(way)))
      const tip = [foot[0] + Math.cos(way) * long, foot[1] + Math.sin(way) * long]
      line(foot[0], foot[1], tip[0], tip[1], long * 0.12, 3, '#4c4433')
      const many = q < 2 ? 78 : 104
      for (let n = 0; n < many; n++) {
        const s = 0.18 + (0.86 * n) / many
        const px = foot[0] + (tip[0] - foot[0]) * s
        const py = foot[1] + (tip[1] - foot[1]) * s - 4 * s * (1 - s) * long * 0.06
        const fan = way + (random() - 0.5) * 2.1
        const reach = half * (0.05 + random() * 0.075)
        const light = 0.62 + random() * 0.6
        const dry = random() < 0.08
        const colour = dry ? `rgb(${128 * light},${106 * light},${66 * light})` : `rgb(${88 * light},${106 * light},${(58 + random() * 16) * light})`
        line(px, py, px + Math.cos(fan) * reach, py + Math.sin(fan) * reach + reach * 0.42, reach * 0.18, 1.2 + random() * 1.1, colour)
      }
    }
    for (const x of [map, alpha]) x.restore()
  }
  // the bark, in the corner no spray reaches
  for (const [x, shade] of [[map, '#6d6253'], [alpha, '#fff']] as [CanvasRenderingContext2D, string][]) {
    x.fillStyle = shade
    x.fillRect(size * 0.965, 0, size * 0.035, size * 0.045)
  }
  const texture = (x: CanvasRenderingContext2D, colour: boolean) => {
    const t = new THREE.CanvasTexture(x.canvas)
    t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace
    t.anisotropy = anisotropy
    return t
  }
  return { map: texture(map, true), alpha: texture(alpha, false) }
}

// far_tree stands in for a tree from afar: two pictures of it across one
// another, and its crown from above.
function far_tree(): THREE.BufferGeometry {
  const made = new Cards()
  const middle = new THREE.Vector3(0, 0.45, 0)
  const flat = 1 / 3
  for (let k = 0; k < 2; k++) {
    const across = new THREE.Vector3(k ? 0 : 2 * HALF, 0, k ? 2 * HALF : 0)
    made.card(new THREE.Vector3(), across, new THREE.Vector3(0, HEAD, 0), [k * flat, 0, (k + 1) * flat, 1], 1, 1, middle)
  }
  // the crown's picture, laid through its widest part
  made.card(new THREE.Vector3(0, 0.62, HALF), new THREE.Vector3(2 * HALF, 0, 0), new THREE.Vector3(0, 0, -2 * HALF), [2 * flat, 0, 1, 1], 1, 1, middle)
  return made.geometry()
}
const HALF = 1.3 // how much of the ground beside a tree its picture takes in, crown radii
const HEAD = 1.12 // and over it, its heights

// far_picture paints the near tree from two sides and from above.
function far_picture(renderer: THREE.WebGLRenderer, geometry: THREE.BufferGeometry, picture: { map: THREE.Texture; alpha: THREE.Texture }): THREE.WebGLRenderTarget {
  const target = new THREE.WebGLRenderTarget(1536, 512, { generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, colorSpace: THREE.NoColorSpace })
  const scene = new THREE.Scene()
  const material = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: { map: { value: picture.map }, alpha: { value: picture.alpha } },
    vertexShader: 'attribute vec3 color; varying vec2 v; varying vec3 c; void main(){ v=uv; c=color; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: 'uniform sampler2D map,alpha; varying vec2 v; varying vec3 c; void main(){ if(texture2D(alpha,v,-1.0).g<0.4) discard; gl_FragColor=vec4(sqrt(texture2D(map,v).rgb*c),1.0); }', // the root keeps the darks in eight bits
  })
  const mesh = new THREE.Mesh(geometry, material)
  mesh.frustumCulled = false
  scene.add(mesh)
  const was = renderer.getRenderTarget()
  const colour = renderer.getClearColor(new THREE.Color())
  const opacity = renderer.getClearAlpha()
  const clears = renderer.autoClear
  renderer.autoClear = false
  renderer.setRenderTarget(target)
  renderer.setClearColor(0x000000, 0) // a colour averaged with none is put right by its share (LEAF_CUT)
  renderer.clear()
  const side = new THREE.OrthographicCamera(-HALF, HALF, HEAD, 0, 0, 10)
  const top = new THREE.OrthographicCamera(-HALF, HALF, HALF, -HALF, 0, 10)
  for (let k = 0; k < 3; k++) {
    const camera = k < 2 ? side : top
    if (k === 0) camera.position.set(0, 0, 5)
    else if (k === 1) camera.position.set(-5, 0, 0)
    else camera.position.set(0, 5, 0)
    camera.up.set(0, k < 2 ? 1 : 0, k < 2 ? 0 : -1)
    camera.lookAt(0, 0, 0)
    camera.updateMatrixWorld()
    target.viewport.set(k * 512, 0, 512, 512)
    renderer.setRenderTarget(target)
    renderer.render(scene, camera)
  }
  target.viewport.set(0, 0, 1536, 512)
  renderer.setRenderTarget(was)
  renderer.setClearColor(colour, opacity)
  renderer.autoClear = clears
  material.dispose()
  return target
}

const LEAF_VERTEX = `uniform float u_sway; uniform vec4 u_band; varying float v_away;`
const LEAF_SWAY = `
#ifdef USE_INSTANCING
	vec3 leaf_root = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz; v_away = distance(cameraPosition, leaf_root);
	float leaf_phase = dot(instanceMatrix[3].xz, vec2(0.071, 0.113));
	transformed.xz += (vec2(sin(u_sway * 1.1 + leaf_phase), cos(u_sway * 0.83 + leaf_phase * 1.7)) * 0.045 + vec2(sin(u_sway * 3.7 + leaf_phase + position.x * 5.0), 0.0) * 0.014) * position.y * position.y;
#endif`
const LEAF_FRAGMENT = `uniform sampler2D u_leaf; uniform vec4 u_band; uniform float u_rooted; varying float v_away;`
const LEAF_CUT = `
{ float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
	if (grain >= smoothstep(u_band.x, u_band.y, v_away) || grain < smoothstep(u_band.z, u_band.w, v_away)) discard; }
vec4 leaf = texture2D(u_leaf, vMapUv); float leaf_shape = u_rooted > 0.5 ? leaf.a : leaf.g;
float leaf_cover = clamp((leaf_shape - 0.36) / max(fwidth(leaf_shape), 0.02) + 0.5, 0.0, 1.0); if (leaf_cover < 0.25) discard;
`
const LEAF_COLOUR = `if (u_rooted > 0.5) diffuseColor.rgb = leaf.rgb * leaf.rgb / max(leaf.a * leaf.a, 0.05) * vInstanced;`

interface Place {
  x: number
  y: number
  z: number
}

export interface Woods {
  meshes: THREE.InstancedMesh[]
  shade: THREE.InstancedMesh // every tree, for the shadow it throws
  cover: THREE.Scene // the trees shown, their leaves' own shapes alone, for what is drawn by the depth of the scene
  covering: (on: boolean) => void // on while the rest of the scene's depth is drawn, in one paint that would make a tree's every card whole
  frame: (eye: Place, look: Place, spread: number, time: number) => void // once a frame: the eye's place in the chart, the way it looks, a metre long, and the half angle it sees across, rad
  mirrored: (on: boolean) => void // on while a mirror's view is drawn, which looks another way: every tree, as it is from afar
  dispose: () => void
}

// woods_build plants the trees. ready is given each material to light it as
// the scene's others are, before its own shading is laid on.
export function woods_build(renderer: THREE.WebGLRenderer, trees: Tree[], floor: (x: number, z: number) => number, ready: (shader: THREE.WebGLProgramParametersWithUniforms) => void): Woods {
  const picture = needles(2)
  const near = ironwood(30, 4, 0.72, 5, 3)
  const middle = ironwood(16, 1, 1.25, 3, 3)
  const bush = shrub(9)
  const far = far_tree()
  const painted = far_picture(renderer, near, picture)
  const sway = { value: 0 }
  const tall = trees.filter((t) => t.height >= SHRUB)
  const low = trees.filter((t) => t.height < SHRUB)
  const random = chance(41)
  const lay = (list: Tree[]) => {
    const matrix = new Float32Array(list.length * 16)
    const tint = new Float32Array(list.length * 3)
    const m = new THREE.Matrix4()
    const turn = new THREE.Quaternion()
    const lean = new THREE.Vector3()
    const place = new THREE.Vector3()
    const size = new THREE.Vector3()
    list.forEach((t, k) => {
      // a survey from the air sees the top of a crown, not how far it reaches among its neighbours
      const wide = t.height < SHRUB ? t.radius : Math.max(t.radius, t.height * 0.2) * (1.05 + random() * 0.3)
      const uneven = 0.88 + random() * 0.26
      m.compose(place.set(t.x, floor(t.x, t.z), t.z), turn.setFromAxisAngle(lean.set((random() - 0.5) * 0.13, 1, (random() - 0.5) * 0.13).normalize(), random() * 2 * Math.PI), size.set(wide * uneven, t.height, wide / uneven))
      m.toArray(matrix, k * 16)
      const light = 0.66 + random() * 0.38
      const warm = random()
      tint.set(t.height < SHRUB ? [0.86 * light, 1.25 * light, 0.8 * light] : [(0.84 + 0.22 * warm) * light, 0.98 * light, (1.06 - 0.24 * warm) * light], k * 3)
    })
    return { list, matrix, tint }
  }
  const stands = { tall: lay(tall), low: lay(low) }
  const smooth = !!renderer.getContextAttributes()?.antialias
  const kinds: { mesh: THREE.InstancedMesh; stand: ReturnType<typeof lay>; band: number[] }[] = []
  const cover = new THREE.Scene()
  cover.matrixWorldAutoUpdate = false
  const plant = (geometry: THREE.BufferGeometry, stand: ReturnType<typeof lay>, band: number[], rooted: boolean) => {
    const material = new THREE.MeshStandardMaterial({ map: rooted ? painted.texture : picture.map, vertexColors: true, roughness: 0.95, metalness: 0, side: THREE.DoubleSide, alphaToCoverage: smooth })
    material.onBeforeCompile = (shader) => {
      ready(shader)
      shader.uniforms.u_leaf = { value: rooted ? painted.texture : picture.alpha }
      shader.uniforms.u_band = { value: new THREE.Vector4(...band) }
      shader.uniforms.u_rooted = { value: rooted ? 1 : 0 }
      shader.uniforms.u_sway = sway
      shader.vertexShader = LEAF_VERTEX + '\nvarying vec3 vInstanced;\n' + shader.vertexShader
        .replace('#include <begin_vertex>', '#include <begin_vertex>\n' + LEAF_SWAY + '\nvInstanced = vec3(1.0);\n#ifdef USE_INSTANCING_COLOR\nvInstanced = instanceColor.rgb;\n#endif\n')
        .replace('#include <project_vertex>', '#include <project_vertex>\nif (v_away < u_band.x || v_away > u_band.w) gl_Position = vec4(0.0, 0.0, -2.0, 1.0); // none of it shows')
      shader.fragmentShader =
        LEAF_FRAGMENT +
        '\nvarying vec3 vInstanced;\n' +
        shader.fragmentShader
          .replace('#include <alphatest_fragment>', LEAF_CUT + LEAF_COLOUR)
          .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize(normalize(vNormal) + (viewMatrix * vec4(u_shadow_sun, 0.0)).xyz * 0.45); // needles let the sun through')
          .replace('#include <opaque_fragment>', smooth ? 'gl_FragColor = vec4(outgoingLight, leaf_cover);' : 'if (leaf_cover < 0.5) discard;\n#include <opaque_fragment>')
    }
    material.customProgramCacheKey = () => 'leaf'
    const mesh = new THREE.InstancedMesh(geometry, material, Math.max(1, stand.list.length))
    mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(Math.max(1, stand.list.length) * 3), 3)
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
    mesh.instanceColor.setUsage(THREE.DynamicDrawUsage)
    mesh.count = 0
    mesh.frustumCulled = false
    kinds.push({ mesh, stand, band })
    return mesh
  }
  plant(near, stands.tall, BANDS.near, false)
  plant(middle, stands.tall, BANDS.middle, false)
  plant(far, stands.tall, BANDS.far, true)
  plant(bush, stands.low, BANDS.shrub, false)
  plant(far, stands.tall, BANDS.every, true)
  const shade = new THREE.InstancedMesh(
    far,
    new THREE.ShaderMaterial({
      side: THREE.DoubleSide,
      uniforms: { map: { value: painted.texture } },
      vertexShader: 'varying vec2 v; void main(){ v=uv; gl_Position=projectionMatrix*viewMatrix*modelMatrix*instanceMatrix*vec4(position,1.0); }',
      fragmentShader: 'uniform sampler2D map; varying vec2 v; void main(){ if(texture2D(map,v).a<0.45) discard; gl_FragColor=vec4(1.0); }',
    }),
    Math.max(1, tall.length)
  )
  shade.instanceMatrix.array.set(stands.tall.matrix)
  shade.count = tall.length
  shade.frustumCulled = false
  // the mirrors' own trees, all of them
  const rear = kinds.pop()!.mesh
  rear.instanceMatrix.array.set(stands.tall.matrix)
  rear.instanceColor!.array.set(stands.tall.tint)
  rear.count = tall.length
  rear.visible = false
  // Each kind holds the trees in its band about the eye that it can see, the
  // nearest first so that they hide the rest, with room to move and to turn
  // before they are chosen again.
  const ROOM = 40 // m
  const TURN = 0.21 // rad
  const CLOSE = 60 // m: a tree this near is held whichever way it lies
  const chosen = { x: Infinity, y: 0, z: 0, look: { x: 0, y: 0, z: 0 }, spread: 0 }
  const frame = (eye: Place, look: Place, spread: number, time: number) => {
    sway.value = time
    const kept = look.x * chosen.look.x + look.y * chosen.look.y + look.z * chosen.look.z
    if (Math.hypot(eye.x - chosen.x, eye.y - chosen.y, eye.z - chosen.z) < ROOM * 0.9 && kept > Math.cos(TURN * 0.8) && Math.abs(spread - chosen.spread) < TURN * 0.1) return
    Object.assign(chosen, { x: eye.x, y: eye.y, z: eye.z, look: { ...look }, spread })
    const edge = Math.cos(Math.min(Math.PI, spread + TURN))
    for (const { mesh, stand, band } of kinds) {
      const least = Math.max(0, band[0] - ROOM)
      const most = band[3] + ROOM
      const colours = mesh.instanceColor!
      const held = new Float64Array(stand.list.length) // each tree's distance, m, and its number under it
      let n = 0
      for (let k = 0; k < stand.list.length; k++) {
        const at = k * 16 + 12
        const x = stand.matrix[at] - eye.x
        const y = stand.matrix[at + 1] - eye.y
        const z = stand.matrix[at + 2] - eye.z
        const away = Math.sqrt(x * x + y * y + z * z)
        if (away < least || away > most) continue
        if (away > CLOSE && x * look.x + y * look.y + z * look.z < away * edge - CLOSE / 2) continue
        held[n++] = Math.floor(away) * 1048576 + k
      }
      const order = held.subarray(0, n).sort()
      for (let m = 0; m < n; m++) {
        const k = order[m] % 1048576
        mesh.instanceMatrix.array.set(stand.matrix.subarray(k * 16, k * 16 + 16), m * 16)
        colours.array.set(stand.tint.subarray(k * 3, k * 3 + 3), m * 3)
      }
      mesh.count = n
      mesh.visible = n > 0
      for (const part of [mesh.instanceMatrix, colours]) {
        part.clearUpdateRanges()
        part.addUpdateRange(0, n * part.itemSize)
        part.needsUpdate = true
      }
    }
  }
  for (const { mesh, band } of kinds) {
    const rooted = mesh.geometry === far
    const cut = new THREE.InstancedMesh(
      mesh.geometry,
      new THREE.ShaderMaterial({
        side: THREE.DoubleSide,
        colorWrite: false,
        uniforms: { u_leaf: { value: rooted ? painted.texture : picture.alpha }, u_band: { value: new THREE.Vector4(...band) }, u_rooted: { value: rooted ? 1 : 0 }, u_sway: sway },
        vertexShader: LEAF_VERTEX + '\nvarying vec2 vMapUv;\nvoid main() { vMapUv = uv; vec3 transformed = position;' + LEAF_SWAY + '\n\tgl_Position = projectionMatrix * viewMatrix * modelMatrix * instanceMatrix * vec4(transformed, 1.0);\n\tif (v_away < u_band.x || v_away > u_band.w) gl_Position = vec4(0.0, 0.0, -2.0, 1.0); }',
        fragmentShader: LEAF_FRAGMENT + '\nvarying vec2 vMapUv;\nvoid main() {' + LEAF_CUT + '\n\tif (leaf_cover < 0.5) discard; gl_FragColor = vec4(1.0); }',
      }),
      0
    )
    cut.instanceMatrix = mesh.instanceMatrix
    cut.frustumCulled = false
    cut.matrixWorld = mesh.matrixWorld // the tree's own, wherever its island is carried
    cover.add(cut)
  }
  const covering = (on: boolean) => {
    kinds.forEach(({ mesh }, k) => {
      ;(cover.children[k] as THREE.InstancedMesh).count = mesh.count
      mesh.visible = !on && mesh.count > 0
    })
  }
  const mirrored = (on: boolean) => {
    rear.visible = on
    for (const { mesh } of kinds) mesh.visible = !on && mesh.count > 0
  }
  const dispose = () => {
    painted.dispose()
    picture.map.dispose()
    picture.alpha.dispose()
  }
  return { meshes: [...kinds.map((k) => k.mesh), rear], shade, cover, covering, frame, mirrored, dispose }
}
