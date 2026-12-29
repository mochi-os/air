// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What is left of an aircraft or a missile that has come apart. Its own medium
// model, in its own paint, is cut into its nose, middle, wings and tail along
// ragged breaks scorched by the fire, and its engines come out of it whole. The
// heavy pieces fly on and drop fast; wings and fins tumble, flutter and slow;
// small torn skin glints as it falls. Some burn, and the smoke of those that go
// out thins to grey. It is only drawn: what strikes a jet that flies through a
// kill's wreckage is the core's own. Lengths are metres, times seconds.
import * as THREE from 'three'
import type { Fires, Way } from './fire'
import { EARTH } from './fire'

// Shape is a model's triangles in its aircraft's own frame: x ahead, y up, z right.
export interface Shape {
  geometry: THREE.BufferGeometry
  place: Float32Array
  index: ArrayLike<number>
  low: THREE.Vector3
  high: THREE.Vector3
}

// Cut is a plane a piece broke along: what lies where x·p + w > 0 is kept.
export type Cut = [number, number, number, number]
export type Role = 'nose' | 'middle' | 'tail' | 'wing' | 'tip' | 'fin' | 'engine' | 'motor' | 'seeker' | 'whole'
export interface Part {
  role: Role
  cuts: Cut[]
}

// Fall is how a piece comes down: the speed it settles to in sea level air with
// its broad side to it, how much less it is held back edge on, how fast it
// turns, how likely it is to burn and how large that fire is. Guesses.
interface Fall {
  speed: number
  edge: number
  turn: number
  burns: number
  fire: number
}
const FALLS: Record<Role, Fall> = {
  nose: { speed: 115, edge: 0.7, turn: 1.6, burns: 0.25, fire: 0.9 },
  middle: { speed: 130, edge: 0.8, turn: 1.1, burns: 0.85, fire: 1.7 },
  tail: { speed: 90, edge: 0.6, turn: 2.2, burns: 0.5, fire: 1.1 },
  wing: { speed: 52, edge: 0.12, turn: 3.6, burns: 0.6, fire: 1.2 },
  tip: { speed: 34, edge: 0.1, turn: 6, burns: 0.2, fire: 0.6 },
  fin: { speed: 32, edge: 0.1, turn: 6.5, burns: 0.12, fire: 0.5 },
  engine: { speed: 170, edge: 0.8, turn: 2.6, burns: 0.7, fire: 0.8 },
  motor: { speed: 105, edge: 0.35, turn: 9, burns: 0.5, fire: 0.3 },
  seeker: { speed: 85, edge: 0.6, turn: 11, burns: 0.15, fire: 0.2 },
  whole: { speed: 140, edge: 0.6, turn: 0.7, burns: 1, fire: 3 },
}
const FLAT: Partial<Record<Role, THREE.Vector3>> = { wing: new THREE.Vector3(0, 1, 0), tip: new THREE.Vector3(0, 1, 0), fin: new THREE.Vector3(0, 0, 1) }
const LONG = new THREE.Vector3(1, 0, 0), UP = new THREE.Vector3(0, 1, 0)
const GRAVITY = 9.81
const THIN = 8800 // m over which the air thins by e
const CUTS = 6 // planes a piece may break along
export const PIECES = 56 // how many may be about at once, the oldest going first
const LIES = 240 // seconds a piece lies where it fell
const STANDING = 6 // how many of those burn at once
const HAZE = [0.15, 0.143, 0.135] as const // the smoke of what has gone out
export const SHARDS = 420
const SCRAP = 1.1 // m, the largest torn sheet, however large the aircraft

// Surface is what lies under a place: its level, and whether it is water, or a
// ship's deck, which leaves a piece behind as it sails on.
export interface Surface {
  level: number
  water: boolean
  deck?: boolean
}

// Thrown is what the engine is told of a piece.
export interface Thrown {
  size: number
  vx: number
  vy: number
  vz: number
  left?: object // what keeps its trail
}

interface Piece extends Thrown {
  root: THREE.Object3D
  role: Role
  fall: Fall
  axis: THREE.Vector3 // it turns about, in its own frame
  rate: number
  age: number
  burn: number // seconds of flame left
  smoke: number // and of smoke after it
  owing: number
  lies: boolean
  sits: number // how high its middle rides where it lies
  hot: { value: number } | null
  paint: THREE.Material | null
}

interface Shard {
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  size: number
  speed: number
  turn: THREE.Quaternion
  axis: THREE.Vector3
  rate: number
  life: number
  seed: number
}

// shaped gathers what is drawn of some meshes into one shape, each where it
// stands in the frame of `inverse`. Their paint is in their corners' colours.
export function shaped(meshes: THREE.Mesh[], inverse: THREE.Matrix4): Shape | null {
  let corners = 0, sides = 0
  for (const m of meshes) { corners += m.geometry.attributes.position.count; sides += m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count }
  if (!sides) return null
  const place = new Float32Array(corners * 3), facing = new Float32Array(corners * 3), colour = new Float32Array(corners * 3)
  const index = corners > 65535 ? new Uint32Array(sides) : new Uint16Array(sides), low = new THREE.Vector3(Infinity, Infinity, Infinity), high = low.clone().negate()
  const within = new THREE.Matrix4(), turn = new THREE.Matrix3(), v = new THREE.Vector3()
  let at = 0, side = 0
  for (const m of meshes) {
    const { position, normal, color } = m.geometry.attributes, own = (m.material as THREE.MeshStandardMaterial).color
    within.multiplyMatrices(inverse, m.matrixWorld)
    turn.getNormalMatrix(within)
    for (let i = 0; i < position.count; i++) {
      const k = 3 * (at + i)
      v.fromBufferAttribute(position, i).applyMatrix4(within).toArray(place, k)
      low.min(v); high.max(v)
      if (normal) v.fromBufferAttribute(normal, i).applyMatrix3(turn).normalize().toArray(facing, k)
      colour[k] = color ? color.getX(i) : (own?.r ?? 0.3); colour[k + 1] = color ? color.getY(i) : (own?.g ?? 0.3); colour[k + 2] = color ? color.getZ(i) : (own?.b ?? 0.3)
    }
    const list = m.geometry.index
    for (let i = 0, n = list ? list.count : position.count; i < n; i++) index[side++] = at + (list ? list.getX(i) : i)
    at += position.count
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(place, 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(facing, 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colour, 3))
  return { geometry, place, index, low, high }
}

// broken says how an aircraft comes apart: each piece with the planes it broke
// along, none of them quite square. gone is a wing whose outer half it had lost
// already. What is much longer than it is wide, as a helicopter is, has no
// wings to lose.
export function broken(low: THREE.Vector3, high: THREE.Vector3, random: () => number, gone: { left?: boolean; right?: boolean } = {}): Part[] {
  const long = high.x - low.x, half = Math.max(-low.z, high.z), tall = high.y - low.y, any = (a: number, b: number) => a + (b - a) * random()
  const winged = 2 * half > 0.45 * long, root = any(0.27, 0.36) * half, outer = any(0.58, 0.72) * half
  const lean = () => any(-0.28, 0.28)
  const across = (x: number, slant = 1): [Cut, Cut] => { const y = slant * lean(), z = slant * lean(); return [[1, y, z, -x], [-1, -y, -z, x]] } // what lies ahead of a break there, and what lies behind it
  const [ahead, behind] = across(high.x - any(0.22, 0.31) * long), [before, astern] = across(low.x + any(0.17, 0.25) * long, 0.5) // behind the wings, where the tailplanes start
  const above = low.y + any(0.52, 0.64) * tall, sheds = random() < 0.7, under: Cut[] = sheds ? [[0.15, -1, 0, above]] : []
  const parts: Part[] = [{ role: 'nose', cuts: [ahead] }], sides: Cut[] = []
  // a wing breaks near enough along the body, or the plane it broke along would take the nose off with it
  if (winged) for (const [side, lost] of [[-1, gone.left], [1, gone.right]] as const) {
    const y = lean(), x = 0.3 * lean(), off: Cut = [x, y, side, -root], reach: Cut = [x, y, -side, lost ? 0.6 * half : outer]
    sides.push([-x, -y, -side, root])
    if (!lost && random() < 0.3) { parts.push({ role: 'wing', cuts: [off, before] }); continue }
    parts.push({ role: 'wing', cuts: [off, before, reach] })
    if (!lost) parts.push({ role: 'tip', cuts: [[-x, -y, side, -outer], before] })
  }
  if (random() < 0.55) { const [fore, aft] = across(low.x + any(0.42, 0.5) * long); parts.push({ role: 'middle', cuts: [behind, fore, ...sides] }, { role: 'middle', cuts: [aft, before, ...sides, ...under] }) }
  else parts.push({ role: 'middle', cuts: [behind, before, ...sides, ...under] })
  const split = winged && random() < 0.5, y = lean(), x = lean()
  for (const side of split ? [-1, 1] : [0]) parts.push({ role: 'tail', cuts: side ? [astern, [side * x, side * y, side, 0], ...under] : [astern, ...under] })
  if (sheds) for (const side of [-1, 1]) parts.push({ role: 'fin', cuts: [[-0.15, 1, 0, -above], [0, 0, side, 0.02], [-1, 0, 0, low.x + 0.5 * long]] })
  return parts
}

// taken picks the triangles any of which may lie in a piece, leaving out those
// wholly beyond one of its planes, and says where its middle is, how far it
// reaches from there and how much skin it has.
export function taken(shape: Shape, cuts: Cut[]): { index: Uint32Array; middle: THREE.Vector3; reach: number; area: number } {
  const { place, index } = shape, list: number[] = [], beyond = new Uint8Array(place.length / 3)
  for (let i = 0; i < beyond.length; i++) {
    const x = place[3 * i], y = place[3 * i + 1], z = place[3 * i + 2]
    let mask = 0
    for (let c = 0; c < cuts.length; c++) if (cuts[c][0] * x + cuts[c][1] * y + cuts[c][2] * z + cuts[c][3] <= 0) mask |= 1 << c
    beyond[i] = mask
  }
  const middle = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), whole = new THREE.Vector3()
  let area = 0
  for (let i = 0; i + 2 < index.length; i += 3) {
    const p = index[i], q = index[i + 1], r = index[i + 2]
    if (beyond[p] & beyond[q] & beyond[r]) continue
    list.push(p, q, r)
    a.fromArray(place, 3 * p); b.fromArray(place, 3 * q); c.fromArray(place, 3 * r)
    whole.copy(a).add(b).add(c).multiplyScalar(1 / 3)
    if (cuts.some((k) => k[0] * whole.x + k[1] * whole.y + k[2] * whole.z + k[3] <= 0)) continue
    const here = b.sub(a).cross(c.sub(a)).length() / 2
    area += here
    middle.addScaledVector(whole, here)
  }
  if (area > 0) middle.multiplyScalar(1 / area)
  let reach = 0
  for (let i = 0; i < beyond.length; i++) if (!beyond[i]) reach = Math.max(reach, a.fromArray(place, 3 * i).distanceTo(middle))
  return { index: Uint32Array.from(list), middle, reach, area }
}

const NOISE = /* glsl */ `
varying vec3 vTorn;
uniform vec4 uCut[${CUTS}]; uniform vec4 uTorn; uniform vec3 uSeed; uniform float uHot;
float torn_hash(vec3 p){ p=fract(p*0.1031); p+=dot(p,p.zyx+31.32); return fract((p.x+p.y)*p.z); }
float torn_noise(vec3 p){ vec3 i=floor(p), f=p-i; f=f*f*(3.0-2.0*f); vec2 o=vec2(0.0,1.0);
  return mix(mix(mix(torn_hash(i),torn_hash(i+o.yxx),f.x),mix(torn_hash(i+o.xyx),torn_hash(i+o.yyx),f.x),f.y),mix(mix(torn_hash(i+o.xxy),torn_hash(i+o.yxy),f.x),mix(torn_hash(i+o.xyy),torn_hash(i+1.0),f.x),f.y),f.z); }`
// uTorn is how deep the break's teeth are, how fine its grain, how much of the
// skin holds, and how sooted it is.
const TORN = /* glsl */ `
  vec3 torn_at=vTorn*uTorn.y+uSeed; float torn_edge=1.0e3; for(int i=0;i<${CUTS};i++) torn_edge=min(torn_edge,dot(uCut[i].xyz,vTorn)+uCut[i].w);
  float torn_broad=torn_noise(torn_at*1.7), torn_fine=torn_noise(torn_at*6.1);
  torn_edge-=uTorn.x*(1.15*torn_broad+0.55*torn_fine); if(torn_edge<0.0) discard;
  float torn_skin=0.72*torn_noise(torn_at*1.05+17.0)+0.28*torn_fine; if(torn_skin>uTorn.z) discard;
  float torn_burnt=max(1.0-smoothstep(0.0,uTorn.x*3.2,torn_edge),smoothstep(uTorn.z-0.13,uTorn.z-0.01,torn_skin));
  float torn_soot=smoothstep(0.34,0.72,0.8*torn_noise(torn_at*0.5+5.0)+0.2*torn_broad)*uTorn.w;
  if(gl_FrontFacing) diffuseColor.rgb*=mix(1.0,0.22,torn_soot)*mix(1.0,0.06,torn_burnt);
  else { vec2 torn_rib=abs(fract(vec2(vTorn.x*1.9,(vTorn.y+vTorn.z)*2.7)*uTorn.y)-0.5);
    diffuseColor.rgb=mix(vec3(0.105,0.11,0.055),vec3(0.02,0.019,0.018),0.35+0.65*max(torn_burnt,torn_soot))*(1.0+1.3*max(step(0.44,torn_rib.x),step(0.455,torn_rib.y))); }`

const FAR: Cut = [0, 0, 0, 1e3]

// torn is a piece's paint: the corners' own colours, broken off raggedly along
// its cuts, scorched there, sooted, and showing its ribs where it is open.
function torn(cuts: Cut[], grain: { teeth: number; fine: number; holds: number; soot: number }, seed: THREE.Vector3, hot: { value: number }): THREE.MeshStandardMaterial {
  const paint = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.62, metalness: 0.15, side: THREE.DoubleSide })
  const planes = Array.from({ length: CUTS }, (_, i) => {
    const [x, y, z, w] = cuts[i] ?? FAR, size = Math.hypot(x, y, z) || 1
    return new THREE.Vector4(x / size, y / size, z / size, w / size)
  })
  const uniforms = { uCut: { value: planes }, uTorn: { value: new THREE.Vector4(grain.teeth, grain.fine, grain.holds, grain.soot) }, uSeed: { value: seed }, uHot: hot }
  paint.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms)
    shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vTorn;').replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvTorn=position;')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\n' + NOISE)
      .replace('#include <color_fragment>', '#include <color_fragment>\n' + TORN)
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n\ttotalEmissiveRadiance+=uHot*vec3(1.5,0.3,0.035)*exp(-torn_edge*4.5/uTorn.x)*smoothstep(0.45,0.8,torn_noise(torn_at*2.3+31.0));')
  }
  paint.customProgramCacheKey = () => 'torn'
  return paint
}

// machine is an engine out of its aircraft: its casing, its flanges, and the
// pipework round it.
function machine(): THREE.BufferGeometry {
  const profile: [number, number, number][] = [[-0.5, 0.3, 0.05], [-0.34, 0.4, 0.09], [-0.33, 0.45, 0.2], [-0.3, 0.45, 0.2], [-0.29, 0.4, 0.13], [-0.05, 0.36, 0.16], [-0.04, 0.43, 0.24], [0, 0.43, 0.24], [0.01, 0.35, 0.18], [0.2, 0.42, 0.2], [0.21, 0.5, 0.26], [0.25, 0.5, 0.26], [0.26, 0.46, 0.2], [0.48, 0.47, 0.22], [0.5, 0.42, 0.05], [0.44, 0.1, 0.03], [0.47, 0.01, 0.12]]
  const round = 18, place: number[] = [], colour: number[] = [], index: number[] = []
  profile.forEach(([x, r, shade], i) => {
    for (let k = 0; k < round; k++) {
      const a = (k / round) * 2 * Math.PI, lump = r > 0.3 ? 1 + 0.07 * Math.sin(3 * a + i) + (k % 5 === i % 5 ? 0.09 : 0) : 1
      place.push(x, r * lump * Math.cos(a), r * lump * Math.sin(a))
      const tone = shade * (0.7 + 0.5 * (((k * 7 + i * 13) % 11) / 11))
      colour.push(tone, tone * 0.93, tone * 0.85)
      if (i) { const n = (k + 1) % round, at = i * round; index.push(at + k, at - round + k, at + n, at + n, at - round + k, at - round + n) }
    }
  })
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(place), 3))
  g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(colour), 3))
  g.setIndex(index)
  g.computeVertexNormals()
  return g
}

// scrap is a torn bit of skin, bent across.
function scrap(): THREE.BufferGeometry {
  const rim: [number, number][] = [[-0.5, -0.12], [-0.33, -0.2], [-0.36, -0.33], [-0.08, -0.24], [0.02, -0.36], [0.16, -0.2], [0.5, -0.26], [0.34, -0.08], [0.43, 0.08], [0.2, 0.1], [0.24, 0.31], [0.05, 0.2], [-0.1, 0.36], [-0.18, 0.15], [-0.4, 0.22], [-0.3, 0.02]]
  const bent = ([x, z]: [number, number], k = 0): number[] => [x, 0.55 * x * x - 0.3 * z * z + 0.12 * x * z + 0.05 * Math.sin(5 * k), z] // curled, and buckled along its torn edge
  const corners = rim.flatMap((p, k) => [bent([0, 0]), bent(rim[(k + 1) % rim.length], (k + 1) % rim.length), bent(p, k)].flat())
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(corners), 3))
  g.computeVertexNormals()
  return g
}

const _q = new THREE.Quaternion(), _n = new THREE.Vector3(), _v = new THREE.Vector3(), _m = new THREE.Matrix4(), _s = new THREE.Vector3(), _tint = new THREE.Color()

export interface Pose {
  position: THREE.Vector3
  quaternion: THREE.Quaternion
  velocity: Way
}

// measured is the room a thing takes up as it is drawn now, its shapes that move,
// such as a hose, measured afresh.
export function measured(thing: THREE.Object3D): THREE.Box3 {
  thing.traverse((o) => {
    const { geometry } = o as THREE.Mesh
    if ((geometry?.attributes.position as THREE.BufferAttribute | undefined)?.usage === THREE.DynamicDrawUsage) geometry.boundingBox = null
  })
  return new THREE.Box3().setFromObject(thing)
}

export class Wreckage {
  readonly pieces: Piece[] = []
  readonly shards: Shard[] = []
  readonly cloud: THREE.InstancedMesh
  share = 1 // of the shards thrown, by the graphics settings
  splashed?: (x: number, y: number, z: number, size: number) => void // told of each piece that meets the sea, size 1 for a missile's
  thread?: (piece: Thrown, at: Way) => void // lays the thin smoke of what no longer burns, or it is left in puffs
  private turn = 0 // a sixth of the shards are asked about the ground each step
  private readonly engine = machine()
  private readonly metal = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.4, side: THREE.DoubleSide })
  private readonly shape: THREE.BufferGeometry

  constructor(private readonly scene: THREE.Object3D, private readonly fires: Fires, private readonly random: () => number = Math.random) {
    this.cloud = new THREE.InstancedMesh(scrap(), new THREE.MeshStandardMaterial({ roughness: 0.32, metalness: 0.35, side: THREE.DoubleSide }), SHARDS)
    this.cloud.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
    this.cloud.setColorAt(0, new THREE.Color(1, 1, 1))
    this.cloud.count = 0
    this.cloud.visible = false
    this.cloud.frustumCulled = false
    this.cloud.userData.framed = true // it is laid about the eye afresh each picture
    scene.add(this.cloud)
    this.shape = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3)).setAttribute('normal', new THREE.BufferAttribute(new Float32Array(9), 3)).setAttribute('color', new THREE.BufferAttribute(new Float32Array(9), 3))
  }

  private any(a: number, b: number): number {
    return a + (b - a) * this.random()
  }

  // samples is one of everything it draws with, for its programs to be made
  // before the flight's first picture.
  samples(): THREE.Object3D {
    const all = new THREE.Group()
    all.add(new THREE.Mesh(this.shape, torn([], { teeth: 0.1, fine: 1, holds: 2, soot: 0 }, new THREE.Vector3(), { value: 0 })), new THREE.Mesh(this.engine, this.metal), new THREE.InstancedMesh(this.cloud.geometry, this.cloud.material, 1))
    ;(all.children[2] as THREE.InstancedMesh).setColorAt(0, new THREE.Color(1, 1, 1))
    return all
  }

  // aircraft breaks one up where it is. force is how fast what blew it apart
  // throws its pieces, m/s, and engines where they sit in it.
  aircraft(shape: Shape, pose: Pose, options: { gone?: { left?: boolean; right?: boolean }; engines?: { at: THREE.Vector3; long: number; wide: number }[]; force?: number; down?: boolean } = {}): void {
    const { low, high } = shape, long = high.x - low.x, force = options.force ?? 24, heavy = Math.sqrt(long / 17)
    const grain = { teeth: 0.02 * long, fine: 17 / long, holds: this.any(0.66, 0.74), soot: 0.9 }
    const middle = new THREE.Vector3(this.any(-0.12, 0.12) * long, 0, this.any(-0.05, 0.05) * long) // where in it the blast was
    for (const part of broken(low, high, this.random, options.gone)) {
      const { index, middle: at, reach, area } = taken(shape, part.cuts)
      if (area < 0.0006 * long * long || !index.length) continue
      const g = new THREE.BufferGeometry()
      for (const name of ['position', 'normal', 'color']) g.setAttribute(name, shape.geometry.attributes[name])
      g.setIndex(new THREE.BufferAttribute(index, 1))
      g.boundingSphere = new THREE.Sphere(at.clone(), reach * 1.3)
      const hot = { value: 0 }, paint = torn(part.cuts, grain, new THREE.Vector3(this.any(0, 40), this.any(0, 40), this.any(0, 40)), hot), mesh = new THREE.Mesh(g, paint)
      mesh.position.copy(at).negate()
      this.throw(part.role, mesh, at, reach, pose, middle, force, heavy, options.down, hot, paint)
    }
    for (const e of options.engines ?? []) {
      const mesh = new THREE.Mesh(this.engine, this.metal)
      mesh.scale.set(e.long, e.wide, e.wide)
      this.throw('engine', mesh, e.at, e.long / 2, pose, middle, force * 0.6, heavy, options.down, null, null)
    }
    this.scatter(pose.position, pose.velocity, Math.round(70 * Math.min(1.6, heavy)), 0.045 * long, force * 1.6, shape, options.down)
  }

  // parts lets go of pieces that are drawn already, each where it stands: those
  // an aircraft's own full model comes apart into. Each goes without the others
  // that hang on it, and turns over about its own middle.
  parts(list: { role: Role; node: THREE.Object3D }[], pose: Pose, force = 20): void {
    const apart = new Set(list.map(({ node }) => node))
    const strip = (from: THREE.Object3D, to: THREE.Object3D): void => {
      const own = [...to.children]
      from.children.forEach((child, k) => { if (!child.visible || apart.has(child)) to.remove(own[k]); else strip(child, own[k]) })
    }
    for (const { role, node } of list) {
      node.updateWorldMatrix(true, false)
      const copy = node.clone(true)
      strip(node, copy)
      copy.visible = copy.matrixAutoUpdate = true
      copy.traverse((o) => o.layers.enable(0))
      node.matrixWorld.decompose(copy.position, copy.quaternion, copy.scale)
      copy.position.sub(pose.position).applyQuaternion(_q.copy(pose.quaternion).invert())
      copy.quaternion.premultiply(_q)
      const box = measured(copy)
      if (box.isEmpty()) continue
      const at = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3())
      copy.position.sub(at)
      const piece = this.throw(role, copy, at, size.length() / 2, pose, new THREE.Vector3(), force, 1.6, false, null, null)
      if (piece && !FLAT[role]) piece.sits = Math.min(size.x, size.y, size.z) / 2
    }
    this.scatter(pose.position, pose.velocity, 110, 1, 40, null, false)
  }

  // round breaks a missile up: the forward end behind its seeker is the warhead
  // and is gone, and what is left is its nose and its motor, its fins loose.
  round(shape: Shape, pose: Pose, burning: boolean): void {
    const { low, high } = shape, long = high.x - low.x, lean = () => this.any(-0.5, 0.5), a = low.x + this.any(0.46, 0.62) * long, b = high.x - this.any(0.12, 0.2) * long, c = low.x + this.any(0.2, 0.32) * long
    const grain = { teeth: 0.02 * long, fine: 17 / long, holds: 0.74, soot: 0.8 }, parts: Part[] = [{ role: 'seeker', cuts: [[1, lean(), lean(), -b]] }]
    if (this.random() < 0.5) parts.push({ role: 'motor', cuts: [[-1, lean(), lean(), a]] })
    else { const y = lean(), z = lean(); parts.push({ role: 'motor', cuts: [[-1, lean(), lean(), a], [1, y, z, -c]] }, { role: 'motor', cuts: [[-1, -y, -z, c]] }) }
    for (const part of parts) {
      const { index, middle: at, reach, area } = taken(shape, part.cuts)
      if (!(area > 0)) continue
      const g = new THREE.BufferGeometry()
      for (const name of ['position', 'normal', 'color']) g.setAttribute(name, shape.geometry.attributes[name])
      g.setIndex(new THREE.BufferAttribute(index, 1))
      g.boundingSphere = new THREE.Sphere(at.clone(), reach * 1.3)
      const hot = { value: 0 }, paint = torn(part.cuts, grain, new THREE.Vector3(this.any(0, 40), this.any(0, 40), this.any(0, 40)), hot), mesh = new THREE.Mesh(g, paint)
      mesh.position.copy(at).negate()
      const piece = this.throw(part.role, mesh, at, reach, pose, new THREE.Vector3(0.2 * long, 0, 0), 26, Math.sqrt(long / 3), false, hot, paint)
      if (piece && burning && part.role === 'motor') piece.burn = this.any(1, 3.5)
    }
    this.scatter(pose.position, pose.velocity, 9, 0.1 * long, 45, shape, false)
  }

  private throw(role: Role, body: THREE.Object3D, at: THREE.Vector3, reach: number, pose: Pose, from: THREE.Vector3, force: number, heavy: number, down: boolean | undefined, hot: { value: number } | null, paint: THREE.Material | null): Piece | null {
    if (this.pieces.length >= PIECES) this.drop(0)
    const root = new THREE.Group(), fall = FALLS[role], out = _v.subVectors(at, from)
    root.add(body)
    out.normalize().multiplyScalar(force * this.any(0.5, 1.1))
    out.x += this.any(-0.35, 0.35) * force; out.y += this.any(-0.35, 0.35) * force; out.z += this.any(-0.35, 0.35) * force
    out.applyQuaternion(pose.quaternion)
    if (down) out.y = Math.abs(out.y) * 0.8 + this.any(4, 0.55 * force)
    root.position.copy(at).applyQuaternion(pose.quaternion).add(pose.position)
    root.quaternion.copy(pose.quaternion)
    this.scene.add(root)
    const flat = FLAT[role], axis = flat ? new THREE.Vector3(this.any(-0.5, 0.5), role === 'fin' ? this.any(-1, 1) : this.any(-0.25, 0.25), role === 'fin' ? 0.2 : this.random() < 0.5 ? -1 : 1) : new THREE.Vector3(this.any(-0.35, 0.35), this.any(-1, 1), this.any(-1, 1))
    const alight = this.random() < fall.burns
    const piece: Piece = { root, role, fall: { ...fall, speed: fall.speed * heavy }, size: reach, vx: pose.velocity.x * this.any(0.86, 1.02) + out.x, vy: pose.velocity.y * this.any(0.86, 1.02) + out.y, vz: pose.velocity.z * this.any(0.86, 1.02) + out.z, axis: axis.normalize(), rate: fall.turn * this.any(0.4, 1.5), age: 0, burn: alight ? this.any(4, 26) : 0, smoke: this.any(1.5, 8), owing: -1, lies: false, sits: flat ? 0.12 : 0.22 * reach, hot, paint }
    if (hot) hot.value = alight ? 0.7 : 0.4
    this.pieces.push(piece)
    return piece
  }

  // scatter throws torn skin out in a cloud.
  scatter(at: Way, moving: Way, many: number, size: number, force: number, shape: Shape | null, down = false): void {
    const colour = shape?.geometry.attributes.color, tint = new THREE.Color()
    for (let i = Math.round(many * this.share); i > 0; i--) {
      if (this.shards.length >= SHARDS) this.shards.shift()
      const up = this.any(-1, 1), turn = this.any(0, 2 * Math.PI), flat = Math.sqrt(1 - up * up), speed = force * this.any(0.15, 1.2), bare = this.random()
      const tone = bare < 0.3 ? 0.5 : bare < 0.55 ? 0.03 : 0.2, k = colour && bare >= 0.55 ? Math.floor(this.random() * colour.count) : -1
      if (k >= 0) tint.setRGB(colour!.getX(k), colour!.getY(k), colour!.getZ(k)); else tint.setRGB(tone, tone, tone * 1.03)
      const seed = this.random()
      this.shards.push({ x: at.x + this.any(-2, 2) * size, y: at.y + this.any(-1, 1) * size, z: at.z + this.any(-2, 2) * size, vx: moving.x * this.any(0.8, 1) + flat * Math.cos(turn) * speed, vy: (down ? Math.abs(up) * speed + 5 : up * speed) + moving.y * 0.9, vz: moving.z * this.any(0.8, 1) + flat * Math.sin(turn) * speed, size: Math.min(size, SCRAP) * (0.2 + 0.9 * seed * seed), speed: this.any(9, 26), turn: new THREE.Quaternion(this.any(-1, 1), this.any(-1, 1), this.any(-1, 1), this.any(-1, 1)).normalize(), axis: new THREE.Vector3(this.any(-1, 1), this.any(-1, 1), this.any(-1, 1)).normalize(), rate: this.any(4, 17), life: this.any(14, 45), seed: tint.getHex() })
    }
  }

  // step moves everything on, and what comes down lies, burns or is lost.
  step(dt: number, air: Way, under: (x: number, z: number) => Surface): void {
    if (!(dt > 0)) return
    const parts = Math.min(8, Math.ceil(dt / 0.05)), each = dt / parts
    this.turn++
    let standing = 0
    for (let i = this.pieces.length - 1; i >= 0; i--) {
      const p = this.pieces[i], at = p.root.position
      p.age += dt
      if (p.hot) p.hot.value = Math.max(0, p.hot.value - dt * (p.burn > 0 ? 0.12 : 0.5))
      if (p.lies) {
        if (p.burn > 0 && standing < STANDING) { standing++; p.burn -= dt; this.fires.stand(at.x, at.y, at.z, p.fall.fire * 1.05 * Math.min(1, 0.4 + p.burn / 40), dt, air, Math.min(1, p.burn / 12)) }
        if (p.age > LIES) this.drop(i)
        continue
      }
      for (let n = 0; n < parts; n++) this.fly(p, each, air)
      if (p.burn > 0 || p.smoke > 0) {
        const lit = p.burn > 0, thin = !!this.thread && (!lit || p.fall.fire < 0.7)
        if (lit) p.burn -= dt; else p.smoke -= dt
        if (thin) this.thread!(p, at)
        if (lit || !thin) p.owing = this.fires.trail(at.x, at.y, at.z, { x: p.vx, y: p.vy, z: p.vz }, p.fall.fire * (lit ? 0.6 + 0.4 * Math.min(1, p.burn / 6) : 0.55), dt, air, p.owing, lit ? Math.min(1, p.burn / 2) : 0, lit ? undefined : HAZE, GRAVITY * Math.hypot(p.vx - air.x, p.vy - air.y, p.vz - air.z) / (p.fall.speed * p.fall.speed), !thin)
      }
      const below = under(at.x, at.z)
      if (at.y - p.sits > below.level) continue
      if (below.water) { this.fires.splash(at.x, below.level, at.z, Math.min(22, 2.2 * p.size + 0.05 * Math.abs(p.vy))); this.splashed?.(at.x, below.level, at.z, Math.min(3, p.size / 2)); this.drop(i); continue }
      if (below.deck) { this.drop(i); continue }
      this.fires.skirt(at.x, below.level, at.z, 0.22 * Math.min(4, Math.max(p.size, 0.6)), 1, EARTH, 6, 9)
      this.lay(p, below.level)
    }
    for (let i = this.shards.length - 1; i >= 0; i--) {
      const s = this.shards[i]
      s.life -= dt
      const thick = Math.exp(-Math.max(s.y, 0) / THIN), k = (GRAVITY * thick) / (s.speed * s.speed), x = s.vx - air.x, y = s.vy - air.y, z = s.vz - air.z, keep = 1 / (1 + k * Math.hypot(x, y, z) * dt), sway = 3.2 * Math.sin(s.life * 2.3 + s.rate * 7)
      s.vx = air.x + x * keep + sway * dt; s.vy = air.y + y * keep - GRAVITY * dt; s.vz = air.z + z * keep + sway * 0.6 * dt
      s.x += s.vx * dt; s.y += s.vy * dt; s.z += s.vz * dt
      s.turn.multiply(_q.setFromAxisAngle(s.axis, s.rate * dt))
      if (s.life <= 0 || ((i + this.turn) % 6 === 0 && s.y < under(s.x, s.z).level)) { this.shards[i] = this.shards[this.shards.length - 1]; this.shards.pop() }
    }
  }

  // fly carries one piece through the air: a flat one is held back most with its
  // side to it, so as it turns over it slides off to one side and another.
  private fly(p: Piece, dt: number, air: Way): void {
    const at = p.root.position, thick = Math.exp(-Math.max(at.y, 0) / THIN), k = (GRAVITY * thick) / (p.fall.speed * p.fall.speed)
    let x = p.vx - air.x, y = p.vy - air.y, z = p.vz - air.z
    const speed = Math.hypot(x, y, z), flat = FLAT[p.role]
    const along = 1 / (1 + k * (flat ? p.fall.edge : 1) * speed * dt)
    if (flat) {
      _n.copy(flat).applyQuaternion(p.root.quaternion)
      const into = x * _n.x + y * _n.y + z * _n.z, off = into * (1 - 1 / (1 + k * speed * dt))
      x -= _n.x * off; y -= _n.y * off; z -= _n.z * off
    }
    p.vx = air.x + x * along; p.vy = air.y + y * along - GRAVITY * dt; p.vz = air.z + z * along
    at.x += p.vx * dt; at.y += p.vy * dt; at.z += p.vz * dt
    p.root.quaternion.multiply(_q.setFromAxisAngle(p.axis, p.rate * dt)).normalize()
    if (flat) p.rate += (Math.min(1.8 * p.fall.turn, 0.05 * p.fall.turn * Math.sqrt(speed * 8)) - p.rate) * Math.min(1, 0.4 * dt)
  }

  // lay leaves a piece where it came down, a flat one on its side.
  private lay(p: Piece, level: number): void {
    const flat = FLAT[p.role] ?? (p.role === 'whole' ? UP : undefined), up = _n.copy(flat ?? LONG).applyQuaternion(p.root.quaternion) // a whole body has its wings to lie on
    if (flat) { if (up.y < 0) up.negate(); p.root.quaternion.premultiply(_q.setFromUnitVectors(up, _v.set(up.x * 0.12, 1, up.z * 0.12).normalize())) }
    else p.root.quaternion.premultiply(_q.setFromUnitVectors(up, _v.set(up.x, up.y * 0.12, up.z).normalize()))
    p.root.position.y = level + p.sits * 0.6
    p.lies = true
    p.age = 0
    p.vx = p.vy = p.vz = 0
    if (p.burn > 0) p.burn = this.any(50, 190)
  }

  // draw lays the shards out about the eye.
  draw(eye: THREE.Vector3): void {
    const all = this.cloud
    all.visible = this.shards.length > 0
    all.count = this.shards.length
    if (!all.visible) return
    all.position.copy(eye)
    this.shards.forEach((s, i) => {
      _m.compose(_v.set(s.x - eye.x, s.y - eye.y, s.z - eye.z), s.turn, _s.setScalar(s.size * Math.min(1, s.life)))
      all.setMatrixAt(i, _m)
      all.setColorAt(i, _tint.setHex(s.seed))
    })
    all.instanceMatrix.needsUpdate = true
    if (all.instanceColor) all.instanceColor.needsUpdate = true
  }

  // carry hands every way, and every place the scene does not hold, to be moved
  // as the engine's frame is.
  carry(moved: (p: Way) => void, turned: (p: Way) => void): void {
    for (const o of [...this.pieces, ...this.shards]) { const v = { x: o.vx, y: o.vy, z: o.vz }; turned(v); o.vx = v.x; o.vy = v.y; o.vz = v.z }
    for (const s of this.shards) moved(s)
  }

  private drop(i: number): void {
    const [p] = this.pieces.splice(i, 1)
    this.scene.remove(p.root)
    if (!p.paint) return
    p.paint.dispose()
    p.root.traverse((o) => { if (o instanceof THREE.Mesh) { for (const name of ['position', 'normal', 'color']) o.geometry.deleteAttribute(name); o.geometry.dispose() } }) // its corners are the whole model's, and stay
  }

  clear(): void {
    while (this.pieces.length) this.drop(this.pieces.length - 1)
    this.shards.length = 0
    this.cloud.visible = false
  }
}
