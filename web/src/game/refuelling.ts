// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The tanker as the engine draws it (claude/plans/air-kc30a.md): its airframe
// and boom on the joints its points file gives, two live hoses with their
// drogues, and its lights, all from what the flight core says of it each frame
// (world wasm/tanker.go tanker_state).
import * as THREE from 'three'
import type { GLTF } from 'three/addons/loaders/GLTFLoader.js'
import { blended, type Seen, shows } from './drones'
import { bays, type Joint, pose, type Posed, rig, stow } from './joints'
import { light as star } from './sky'
import { MASS, type Units } from './units'

// NODES places at most to a hose, REEL words to a hose, WORDS to a tanker, and
// MOST tankers at once: a match's two, and room for their reliefs. The first
// three and HEAD must match world wasm/tanker.go's nodes, reel, fueler and head.
export const NODES = 32
export const REEL = 8 + 3 * NODES
const HEAD = 32 // a tanker's before its hoses'
export const WORDS = HEAD + 2 * REEL
export const MOST = 4

// LAMP is a pod's lights (world tanker.Lamp).
export const LAMP = { out: 0, red: 1, amber: 2, green: 3, flashing: 4 } as const

type Vector = [number, number, number]

export interface Hose {
  joined: boolean
  broken: boolean
  stowed: boolean
  lamp: number
  out: number // m
  slot: number // the receiver on it, -1 for none
  axis: THREE.Vector3 // the way its drogue lies, from the basket toward the pod
  line: THREE.Vector3[] // from its pod to its drogue; the first `places` hold
  places: number
}

export interface State {
  slot: number
  position: THREE.Vector3
  attitude: THREE.Quaternion
  velocity: THREE.Vector3
  load: number
  boom: { pitch: number; roll: number; extend: number; nod: number; turn: number; left: number; right: number; joined: boolean; broken: boolean; passing: boolean; order: number }
  director: { high: number; forward: number; state: number } // -1 to 1 from the middle; 0 out, 1 lit, 2 flashing
  fuel: number
  flown: boolean
  falling: boolean // shot down, with nobody to fly it
  lost: number // what has come away of it, a bit to each of PIECES, and from STILL its engines that have stopped
  fires: [number, number] // in its engines, 0 to 1, and beside them whether its fuel burns, what it leaks, kg/s, and how much of its thrust is gone: single player's, as a match has them of its server
  burning: boolean
  leak: number
  thrust: number
  hoses: [Hose, Hose]
}

// PIECES are what can come away of a tanker, in the order of the core's bits
// (world tanker.Pieces) and under their names in the model's points (sheds).
export const PIECES = ['left', 'right', 'fin', 'tailplane_left', 'tailplane_right', 'engine_left', 'engine_right', 'boom'] as const
const ENGINE = 5
const MAST = 7
const STILL = 8 // the left engine stopped on its pylon, and next to it the right one

// quit is whether one of its engines runs no more, or has gone.
export const quit = (lost: number, side: number) => !!(lost & ((1 << (ENGINE + side)) | (1 << (STILL + side))))

const hose = (): Hose => ({ joined: false, broken: false, stowed: true, lamp: 0, out: 0, slot: -1, axis: new THREE.Vector3(1, 0, 0), line: Array.from({ length: NODES }, () => new THREE.Vector3()), places: 0 })

export function blank(): State {
  return {
    slot: -1,
    position: new THREE.Vector3(),
    attitude: new THREE.Quaternion(),
    velocity: new THREE.Vector3(),
    load: 1,
    boom: { pitch: 0, roll: 0, extend: 0, nod: 0, turn: 0, left: 0, right: 0, joined: false, broken: false, passing: false, order: 0 },
    director: { high: 0, forward: 0, state: 0 },
    fuel: 0,
    flown: false,
    falling: false,
    lost: 0,
    fires: [0, 0],
    burning: false,
    leak: 0,
    thrust: 0,
    hoses: [hose(), hose()],
  }
}

// read takes one tanker out of the core's words, from its first, into a state.
export function read(w: ArrayLike<number>, at: number, s: State): State {
  s.slot = w[at]
  s.position.set(w[at + 1], w[at + 2], w[at + 3])
  s.attitude.set(w[at + 5], w[at + 6], w[at + 7], w[at + 4])
  s.velocity.set(w[at + 8], w[at + 9], w[at + 10])
  s.load = w[at + 11]
  const flags = w[at + 19]
  Object.assign(s.boom, {
    pitch: w[at + 12],
    roll: w[at + 13],
    extend: w[at + 14],
    nod: w[at + 15],
    turn: w[at + 16],
    left: w[at + 17],
    right: w[at + 18],
    joined: !!(flags & 1),
    broken: !!(flags & 2),
    passing: !!(flags & 4),
    order: w[at + 20],
  })
  s.director.high = w[at + 21]
  s.director.forward = w[at + 22]
  s.director.state = w[at + 23]
  s.fuel = w[at + 24]
  s.flown = !!(w[at + 25] & 1)
  s.falling = !!(w[at + 25] & 2)
  s.lost = w[at + 26]
  s.fires = [w[at + 27], w[at + 28]]
  s.burning = w[at + 29] !== 0
  s.leak = w[at + 30]
  s.thrust = w[at + 31]
  for (let side = 0; side < 2; side++) {
    const h = s.hoses[side]
    const first = at + HEAD + side * REEL
    h.joined = !!(w[first] & 1)
    h.broken = !!(w[first] & 2)
    h.stowed = !!(w[first] & 4)
    h.lamp = w[first + 1]
    h.out = w[first + 2]
    h.places = w[first + 3]
    h.axis.set(w[first + 4], w[first + 5], w[first + 6])
    h.slot = w[first + 7]
    for (let k = 0; k < h.places; k++) h.line[k].set(w[first + 8 + 3 * k], w[first + 9 + 3 * k], w[first + 10 + 3 * k])
  }
  return s
}

// carry moves a tanker, its hoses and all, to another place and attitude, where
// the core has not flown it on.
const _turn = new THREE.Quaternion()
export function carry(s: State, position: THREE.Vector3, attitude: THREE.Quaternion): State {
  _turn.copy(s.attitude).invert().premultiply(attitude)
  for (const h of s.hoses) {
    h.axis.applyQuaternion(_turn)
    for (let k = 0; k < h.places; k++) h.line[k].sub(s.position).applyQuaternion(_turn).add(position)
  }
  s.velocity.applyQuaternion(_turn)
  s.position.copy(position)
  s.attitude.copy(attitude)
  return s
}

// copied is a tanker as it is now, kept apart from what the core says next: a
// shot-down one's wreck.
export function copied(s: State): State {
  const out = blank()
  out.slot = s.slot
  out.position.copy(s.position)
  out.attitude.copy(s.attitude)
  out.velocity.copy(s.velocity)
  out.load = s.load
  Object.assign(out.boom, s.boom)
  out.fuel = s.fuel
  out.lost = s.lost
  s.hoses.forEach((from, side) => {
    const to = out.hoses[side]
    Object.assign(to, { joined: false, broken: from.broken, stowed: from.stowed, out: from.out, places: from.places })
    to.axis.copy(from.axis)
    for (let k = 0; k < from.places; k++) to.line[k].copy(from.line[k])
  })
  return out
}

// noted is what a recording keeps of a tanker beside its place and attitude
// (acmi.ts), and replayed puts it back: what has become of it, and each hose's
// length and its drogue's place, between which and its pod the hose is laid again
// as one curve.
const _end = new THREE.Vector3()
export function noted(s: State) {
  const { boom: b } = s
  _turn.copy(s.attitude).invert()
  const hoses = s.hoses.flatMap((h) => {
    if (h.stowed || !h.places) return [0, 0, 0, 0]
    _end.copy(h.line[h.places - 1]).sub(s.position).applyQuaternion(_turn)
    return [h.out, _end.x, _end.y, _end.z]
  })
  const { lost, fires, leak, thrust } = s
  return { hoses, boom: [b.pitch, b.roll, b.extend, b.nod, b.turn, b.left, b.right], lamps: s.hoses.map((h) => h.lamp), lost, fires: [...fires], burning: s.burning || Math.max(...fires) > 0, leak, thrust }
}

const _exit = new THREE.Vector3()
const _lead = new THREE.Vector3()
const _trail = new THREE.Vector3()
export function replayed(s: State, properties: Record<string, string>, points: Points | null): State {
  const read = (name: string, count: number) => {
    const list = (properties[name] ?? '').split('|').map(Number)
    return list.length === count && list.every(Number.isFinite) ? list : null
  }
  const [pitch, roll, extend, nod, turn, left, right] = read('Boom', 7) ?? [0, 0, 0, 0, 0, 0, 0]
  Object.assign(s.boom, { pitch, roll, extend, nod, turn, left, right })
  const [one, two] = read('Fires', 2) ?? [0, 0]
  Object.assign(s, { lost: Number(properties.Lost) || 0, fires: [one, two], burning: properties.Burning === '1' && !one && !two, leak: Number(properties.Leak) || 0, thrust: Number(properties.Thrust) || 0 })
  const hoses = read('Hoses', 8)
  const lamps = read('Lamps', 2)
  s.hoses.forEach((h, side) => {
    h.lamp = lamps ? lamps[side] : 0
    const [out, x, y, z] = hoses ? hoses.slice(side * 4, side * 4 + 4) : [0, 0, 0, 0]
    h.stowed = out <= 0 || !points
    h.out = h.stowed ? 0 : out
    h.places = 0
    if (h.stowed || !points) return
    const pod = points.points.hoses[side === 0 ? 'left' : 'right'] as { exit: Vector; direction?: Vector }
    _exit.set(...pod.exit)
    _end.set(x, y, z)
    const reach = _exit.distanceTo(_end) / 3
    _lead.set(...(pod.direction ?? [-1, 0, 0])).multiplyScalar(reach).add(_exit)
    _trail.copy(_end).sub(_lead).normalize().multiplyScalar(-reach).add(_end) // it comes to the drogue along the line it hangs on
    h.places = NODES
    for (let k = 0; k < NODES; k++) {
      const t = k / (NODES - 1)
      const u = 1 - t
      h.line[k]
        .copy(_exit)
        .multiplyScalar(u * u * u)
        .addScaledVector(_lead, 3 * u * u * t)
        .addScaledVector(_trail, 3 * u * t * t)
        .addScaledVector(_end, t * t * t)
        .applyQuaternion(s.attitude)
        .add(s.position)
    }
    h.axis.subVectors(h.line[NODES - 2], h.line[NODES - 1]).normalize()
  })
  return s
}

// phrase is what one of the crew's calls (world tanker.Call) says, as the engine
// asks for its text (GameCanvas.tsx HUD_TEXT): the boom's directions in feet,
// as its operators give them, to the nearest they would call, and what was
// passed in the receiver's own unit (units.ts), to the hundred.
const FEET = 1 / 0.3048
const PASSED = { lb: 'pounds-passed', kg: 'kilograms-passed' }
const STEPS = [2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100]
const nearest = (feet: number) => STEPS.reduce((a, b) => (Math.abs(b - feet) < Math.abs(a - feet) ? b : a))
const CALLS: Record<string, string | string[]> = {
  join: 'CLEARED TO JOIN',
  hold: 'HOLD ON THE LEFT WING',
  behind: ['CLEARED ASTERN, LEFT HOSE', 'CLEARED ASTERN, RIGHT HOSE', 'CLEARED ASTERN, BOOM'],
  turning: 'HOLD ASTERN, TANKER TURNING',
  clear: 'CLEARED CONTACT',
  made: 'CONTACT',
  disconnect: 'DISCONNECT',
  echelon: 'MOVE TO THE RIGHT WING, {fuel} PASSED',
  leave: 'CLEARED TO LEAVE',
  breakaway: 'BREAKAWAY, BREAKAWAY, BREAKAWAY',
  going: 'WE ARE HIT, LEAVING STATION',
  forward: 'FORWARD {feet}',
  back: 'BACK {feet}',
  up: 'UP {feet}',
  down: 'DOWN {feet}',
  left: 'LEFT {feet}',
  right: 'RIGHT {feet}',
  steady: 'STEADY',
  slower: 'SLOW YOUR CLOSURE',
  return: 'RETURN ASTERN',
  unable: ['UNABLE, LEFT HOSE', 'UNABLE, RIGHT HOSE', 'UNABLE, BOOM'],
}
export function phrase(call: string, fitting = 0, amount = 0, unit: Units['weight'] = 'lb'): { key: string; values?: Record<string, number> } | null {
  const said = CALLS[call]
  if (!said) return null
  const key = typeof said === 'string' ? said : said[fitting]
  if (!key) return null
  if (key.includes('{feet}')) return { key, values: { feet: nearest(amount * FEET) } }
  if (key.includes('{fuel}')) return { key, values: { fuel: Math.round(amount / MASS[unit] / 100) * 100 } }
  return { key }
}

// spoken is the same call as its recordings (tools/voices) in turn: a direction
// whole with its feet, and what was passed in two that run on as one, its
// thousands and its hundreds. pressing is how it takes its turn on the radio
// (audio.ts audio_radio): a direction is worth nothing late, and a breakaway
// waits for nothing.
function passed(fuel: number, unit: string): string[] {
  const thousands = Math.floor(fuel / 1000)
  const hundreds = fuel % 1000
  return [...(thousands ? [`${thousands}-thousand`] : []), hundreds ? `${hundreds}-${unit}` : unit]
}
export function spoken(call: string, fitting = 0, amount = 0, unit: Units['weight'] = 'lb'): string[] {
  const said = phrase(call, fitting, amount, unit)
  if (!said) return []
  const { key, values = {} } = said
  if (values.feet) return [`${call}-${values.feet}`]
  const [head] = key.split(', {')
  return [head.toLowerCase().replace(/[^a-z]+/g, '-'), ...(values.fuel ? passed(values.fuel, PASSED[unit]) : [])]
}
export function pressing(call: string): 0 | 1 | 2 {
  if (call === 'breakaway') return 2
  return call === 'steady' || CALLS[call]?.includes('{feet}') ? 0 : 1
}

// CUES is each director row's lamps from its fore end to its aft (Boeing's
// patent EP1026075 of its own tankers' rows, A39's own being unpublished): a
// letter, red, two amber, green in the middle, and the same again. The left row
// carries U at its fore end and D at its aft, the right A and F: the lamp that
// is lit says which way to move.
export const CUES = 9

// cue is which lamp of a row is lit for a miss of -1 to 1 toward its aft end.
export function cue(miss: number): number {
  const middle = (CUES - 1) / 2
  return Math.round(middle + Math.max(-1, Math.min(1, miss)) * middle)
}

const COLOUR: Record<string, number> = { red: 0xff2a1a, amber: 0xff9a1e, green: 0x2cff62, white: 0xffffff }
const CUE = ['white', 'red', 'amber', 'amber', 'green', 'amber', 'amber', 'red', 'white']

interface Light {
  position: Vector
  direction: Vector
  colour: string
  kind: string
  node: string
}

export interface Points {
  joints: Record<string, Joint>
  stages?: Stages
  points: {
    hoses: Record<'left' | 'right', { exit: Vector; node: string }>
    boom: { cable: { anchor: Vector; fitting: Vector; node: string; radius: number } }
    engines: Record<'left' | 'right', { exit: Vector }>
    lights: Record<string, Light>
    sheds: Record<(typeof PIECES)[number], string> // the node that holds all that goes with each piece
  }
}

// Stages is the size a far model stands in unseen below (claude/scripts/air/stagemeasure.py),
// in the engine's reference pixels of the whole one's length. None measured: always in full.
export interface Stages {
  far?: number
}
export const LENGTHS = { tanker: 58.8, drogue: 2.3 } // m
const MARGIN = 1.15 // how far past it the whole one comes back, as the engine's STAGE_MARGIN

export interface Drogue {
  stages?: Stages
  points: { swivel: Vector }
  boot: { length: number; radius: number }
  hose: { radius: number; bands: { first: number; length: number; pitch: number }; stripe: { width: number; roll: number } }
}

const RINGS = 96 // along a hose, closer together toward its drogue
const SIDES = 10
const LENGTH = 32 // m of hose its paint covers: more than any drum holds

// painted is a hose's paint, laid out along it from its drogue and round it from
// its top: black, white bands at even lengths, and a white line its whole run.
function painted(spec: Drogue['hose']): THREE.DataTexture {
  const along = 4096
  const round = 64
  const data = new Uint8Array(along * round * 4)
  const around = 2 * Math.PI * spec.radius
  for (let y = 0; y < round; y++) {
    const off = Math.abs((((y + 0.5) / round - spec.stripe.roll / 360 + 1.5) % 1) - 0.5) * around
    for (let x = 0; x < along; x++) {
      const from = ((x + 0.5) / along) * LENGTH - spec.bands.first
      const band = from >= 0 && from % spec.bands.pitch < spec.bands.length
      const level = band ? 205 : off < spec.stripe.width / 2 + 0.002 ? 190 : 26
      data.set([level, level, level, 255], (y * along + x) * 4)
    }
  }
  const texture = new THREE.DataTexture(data, along, round)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.wrapT = THREE.RepeatWrapping
  texture.minFilter = THREE.LinearMipmapLinearFilter
  texture.magFilter = THREE.LinearFilter
  texture.generateMipmaps = true
  texture.anisotropy = 8
  texture.needsUpdate = true
  return texture
}

const _tangent = new THREE.Vector3()
const _side = new THREE.Vector3()
const _up = new THREE.Vector3()
const _point = new THREE.Vector3()
const _basis = new THREE.Matrix4()
const UP = new THREE.Vector3(0, 1, 0)

// Run is a hose's curve through the core's places, by the metres from its drogue.
export class Run {
  private readonly places: THREE.Vector3[] = Array.from({ length: NODES }, () => new THREE.Vector3())
  private readonly at = new Float64Array(NODES)
  count = 0
  length = 0

  // lay takes the places from the pod to the drogue.
  lay(line: THREE.Vector3[], count: number) {
    this.count = count
    for (let k = 0; k < count; k++) this.places[k].copy(line[count - 1 - k])
    this.at[0] = 0
    for (let k = 1; k < count; k++) this.at[k] = this.at[k - 1] + this.places[k].distanceTo(this.places[k - 1])
    this.length = count > 0 ? this.at[count - 1] : 0
  }

  // point is the place so far from the drogue, on a smooth curve through them
  // all (Catmull-Rom by length), and the way the hose runs there, toward its pod.
  point(from: number, out: THREE.Vector3, tangent: THREE.Vector3) {
    const last = this.count - 1
    let k = 0
    while (k < last - 1 && this.at[k + 1] < from) k++
    const span = this.at[k + 1] - this.at[k] || 1
    const t = Math.max(0, Math.min(1, (from - this.at[k]) / span))
    const slope = (n: number, v: THREE.Vector3) => {
      const before = Math.max(0, n - 1)
      const after = Math.min(last, n + 1)
      return v.subVectors(this.places[after], this.places[before]).multiplyScalar(span / (this.at[after] - this.at[before] || 1))
    }
    const a = this.places[k]
    const b = this.places[k + 1]
    const u = slope(k, _side)
    const v = slope(k + 1, _up)
    const t2 = t * t
    const t3 = t2 * t
    out
      .copy(a)
      .multiplyScalar(2 * t3 - 3 * t2 + 1)
      .addScaledVector(u, t3 - 2 * t2 + t)
      .addScaledVector(b, 3 * t2 - 2 * t3)
      .addScaledVector(v, t3 - t2)
    tangent
      .copy(a)
      .multiplyScalar(6 * t2 - 6 * t)
      .addScaledVector(u, 3 * t2 - 4 * t + 1)
      .addScaledVector(b, 6 * t - 6 * t2)
      .addScaledVector(v, 3 * t2 - 2 * t)
      .normalize()
  }
}

// across gives the two directions square to a hose at a place: up as near as it
// lies, and to its right as it runs forward.
function across(tangent: THREE.Vector3, up: THREE.Vector3, right: THREE.Vector3) {
  up.copy(UP).addScaledVector(tangent, -tangent.y)
  if (up.lengthSq() < 1e-6) up.set(1, 0, 0).addScaledVector(tangent, -tangent.x)
  up.normalize()
  right.crossVectors(tangent, up)
}

// Line is one hose with its drogue, drawn in the tanker's own axes.
class Line {
  readonly group = new THREE.Group()
  private readonly run = new Run()
  private readonly tube: THREE.Mesh<THREE.BufferGeometry, THREE.Material>
  private readonly end: THREE.Object3D
  private readonly basket: THREE.Object3D | null
  private readonly bent: { mesh: THREE.Mesh; rest: Float32Array; normals: Float32Array | null }[] = []
  private readonly locals: THREE.Vector3[] = Array.from({ length: NODES }, () => new THREE.Vector3())
  private far = false

  constructor(
    drogue: THREE.Object3D,
    private readonly spec: Drogue,
    paint: THREE.Material,
    private readonly distant: THREE.Object3D | null = null
  ) {
    const geometry = new THREE.BufferGeometry()
    const count = (RINGS + 1) * (SIDES + 1)
    for (const [name, size] of [['position', 3], ['normal', 3], ['uv', 2]] as const) {
      const attribute = new THREE.BufferAttribute(new Float32Array(count * size), size)
      attribute.setUsage(THREE.DynamicDrawUsage)
      geometry.setAttribute(name, attribute)
    }
    const index: number[] = []
    for (let k = 0; k < RINGS; k++) {
      for (let j = 0; j < SIDES; j++) {
        const a = k * (SIDES + 1) + j
        const b = a + SIDES + 1
        index.push(a, a + 1, b, b, a + 1, b + 1)
      }
    }
    geometry.setIndex(index)
    this.tube = new THREE.Mesh(geometry, paint)
    this.tube.frustumCulled = false
    this.end = drogue
    this.basket = drogue.getObjectByName('drogue') ?? null
    // The guard bends along the hose, so each hose has its own copy of its shape.
    drogue.getObjectByName('boot')?.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.geometry = mesh.geometry.clone()
      mesh.frustumCulled = false
      const spread = (name: string) => {
        const from = mesh.geometry.getAttribute(name)
        if (!from) return null
        const flat = new Float32Array(from.count * 3)
        for (let n = 0; n < from.count; n++) flat.set([from.getX(n), from.getY(n), from.getZ(n)], n * 3)
        mesh.geometry.setAttribute(name, new THREE.BufferAttribute(flat.slice(), 3).setUsage(THREE.DynamicDrawUsage))
        return flat
      }
      const rest = spread('position')
      if (rest) this.bent.push({ mesh, rest, normals: spread('normal') })
    })
    this.group.add(this.tube, drogue)
    if (distant) this.group.add(distant)
    this.afar(false)
  }

  // afar has its drogue drawn by the far model of it, or in full.
  afar(far: boolean) {
    this.far = far && !!this.distant
    this.end.visible = !this.far
    if (this.distant) this.distant.visible = this.far
  }

  // small says whether its drogue is small enough for that, from an eye in the
  // tanker's own axes, where a reference pixel covers so much of a metre at a
  // metre's range.
  small(eye: THREE.Vector3, reference: number): boolean {
    const size = LENGTHS.drogue / Math.max(1e-6, this.end.position.distanceTo(eye) * reference)
    return size < (this.spec.stages?.far ?? 0) * (this.far ? MARGIN : 1)
  }

  // drogue is what is drawn in full of it, for its size to be measured.
  get drogue(): THREE.Object3D {
    return this.end
  }

  // draw lays the hose along its places, whose tanker stands at a pose, and hangs
  // the drogue on its end. close is whether anybody could see the guard bend.
  draw(h: Hose, position: THREE.Vector3, inverse: THREE.Quaternion, close: boolean) {
    this.group.visible = h.places > 1 && !(h.stowed && h.out < 0.5)
    if (!this.group.visible) return
    for (let k = 0; k < h.places; k++) this.locals[k].copy(h.line[k]).sub(position).applyQuaternion(inverse)
    this.run.lay(this.locals, h.places)
    const { length } = this.run
    const { radius } = this.spec.hose
    const g = this.tube.geometry
    const places = g.getAttribute('position') as THREE.BufferAttribute
    const normals = g.getAttribute('normal') as THREE.BufferAttribute
    const uvs = g.getAttribute('uv') as THREE.BufferAttribute
    const up = new THREE.Vector3()
    const right = new THREE.Vector3()
    let n = 0
    for (let k = 0; k <= RINGS; k++) {
      const from = length * (k / RINGS) ** 1.5
      this.run.point(from, _point, _tangent)
      across(_tangent, up, right)
      for (let j = 0; j <= SIDES; j++, n++) {
        const angle = (j / SIDES) * 2 * Math.PI
        const c = Math.cos(angle)
        const s = Math.sin(angle)
        const x = up.x * c + right.x * s
        const y = up.y * c + right.y * s
        const z = up.z * c + right.z * s
        places.setXYZ(n, _point.x + x * radius, _point.y + y * radius, _point.z + z * radius)
        normals.setXYZ(n, x, y, z)
        uvs.setXY(n, from / LENGTH, j / SIDES)
      }
    }
    places.needsUpdate = normals.needsUpdate = uvs.needsUpdate = true

    // The stem lies along the hose's end, and the basket along its own axis.
    this.run.point(0, _point, _tangent)
    across(_tangent, up, right)
    this.end.position.copy(_point)
    this.end.quaternion.setFromRotationMatrix(_basis.makeBasis(_tangent, up, right))
    const back = this.end.quaternion.clone().invert()
    if (this.basket) {
      _side.copy(h.axis).applyQuaternion(inverse).applyQuaternion(back)
      this.basket.quaternion.setFromUnitVectors(_up.set(1, 0, 0), _side.normalize())
      this.basket.visible = true
    }
    if (this.distant) {
      // One shape from afar, which lies as most of it does: along the basket's axis.
      this.distant.position.copy(this.end.position)
      this.distant.quaternion.copy(this.end.quaternion)
      if (this.basket) this.distant.quaternion.multiply(this.basket.quaternion)
    }
    if (!close || this.far) return
    const origin = _point.clone()
    for (const { mesh, rest, normals: flat } of this.bent) {
      const to = mesh.geometry.getAttribute('position') as THREE.BufferAttribute
      const facing = flat ? (mesh.geometry.getAttribute('normal') as THREE.BufferAttribute) : null
      const place = new THREE.Vector3()
      const tangent = new THREE.Vector3()
      let held = NaN
      for (let v = 0; v < to.count; v++) {
        const x = rest[v * 3]
        if (x !== held) {
          held = x
          this.run.point(Math.max(0, x), place, tangent)
          across(tangent, up, right)
          place.sub(origin).addScaledVector(tangent, Math.min(0, x)).applyQuaternion(back)
          tangent.applyQuaternion(back)
          up.applyQuaternion(back)
          right.applyQuaternion(back)
        }
        const y = rest[v * 3 + 1]
        const z = rest[v * 3 + 2]
        to.setXYZ(v, place.x + up.x * y + right.x * z, place.y + up.y * y + right.y * z, place.z + up.z * y + right.z * z)
        if (facing && flat) {
          const [a, b, c] = [flat[v * 3], flat[v * 3 + 1], flat[v * 3 + 2]]
          facing.setXYZ(v, tangent.x * a + up.x * b + right.x * c, tangent.y * a + up.y * b + right.y * c, tangent.z * a + up.z * b + right.z * c)
        }
      }
      to.needsUpdate = true
      if (facing) facing.needsUpdate = true
    }
  }

  dispose() {
    this.tube.geometry.dispose()
    for (const { mesh } of this.bent) mesh.geometry.dispose()
  }
}

// glow is a lamp's soft round light, one image for all of them.
let glowing: THREE.Texture | null = null
function glow(): THREE.Texture {
  if (glowing) return glowing
  const size = 64
  const data = new Uint8Array(size * size * 4)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const r = Math.hypot(x + 0.5 - size / 2, y + 0.5 - size / 2) / (size / 2)
      const level = r < 0.22 ? 1 : Math.max(0, 1 - (r - 0.22) / 0.78) ** 3 * 0.55
      data.set([255, 255, 255, Math.round(level * 255)], (y * size + x) * 4)
    }
  }
  glowing = new THREE.DataTexture(data, size, size)
  glowing.minFilter = glowing.magFilter = THREE.LinearFilter
  glowing.needsUpdate = true
  return glowing
}

const REACH: Record<string, number> = { position: 0.35, strobe: 0.8, beacon: 0.5, pod: 0.16, director: 0.3 } // m across: guesses, by how each looks in photos

// CANDELA is how strongly each kind shines: the least a position light and an
// anti-collision light must (14 CFR 25.1391, 25.1401). A pod's and a director's
// are guesses: no figure for either was found.
const CANDELA: Record<string, number> = { position: 40, strobe: 400, beacon: 400, pod: 200, director: 200 }
// DAY is the magnitude of the faintest light the eye finds against a day sky of
// 5,000 cd/m2 (a guess), by the rule runway lights are judged by, log E = -5.7 +
// 0.64 log B in lux; one ten times as strong looks its brightest.
const DAY = -5.7

// carried is how a light of so many candela looks from a range, m: how brightly,
// 1 being white, and how wide, in pixels of a screen 1080 high. By night it is
// as a star of its magnitude, as the drones' lights are.
export function carried(candela: number, range: number, dark: number): { level: number; wide: number } {
  const { share, magnitude } = shows({ place: UP, colour: 'white', glow: 0, candela, flash: false }, UP, range) // with no arc it shines alike every way
  if (!dark) return { level: Math.min(1, Math.max(0, (DAY - magnitude) / 2.5)), wide: 3 }
  const { brightness, size } = star(magnitude)
  return { level: share * brightness, wide: size }
}

// Lamp is one light: bright from the way it faces, and drawn a few pixels wide
// however far off it is, as a point of light is seen, but fainter with range
// until the eye loses it.
class Lamp {
  readonly sprite: THREE.Sprite
  private readonly facing: THREE.Vector3
  private readonly size: number
  private readonly candela: number
  constructor(light: Light) {
    this.size = REACH[light.kind] ?? 0.3
    this.candela = CANDELA[light.kind] ?? 40
    this.sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: glow(), color: COLOUR[light.colour] ?? 0xffffff, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }))
    this.sprite.position.set(...light.position)
    this.facing = new THREE.Vector3(...light.direction).normalize()
    this.sprite.visible = false
  }

  // draw lights it at a level, seen from an eye in its own axes, where a pixel of
  // a screen 1080 high is so much of a metre at a metre's range. One the eye sees
  // joins those seen with it, for blend.
  draw(level: number, eye: THREE.Vector3, pixel: number, dark: number, all: Shone[]) {
    this.sprite.visible = false
    if (level <= 0) return
    const toward = new THREE.Vector3().copy(eye).sub(this.sprite.position)
    const range = toward.length() || 1
    const square = toward.dot(this.facing) / range
    const look = carried(this.candela, range, dark)
    const seen = level * look.level * Math.max(0, Math.min(1, (square + 0.1) / 0.35))
    if (seen <= 0.01) return
    const width = Math.max(this.size, look.wide * pixel * range)
    this.sprite.visible = true
    this.sprite.scale.setScalar(width)
    all.push({ sprite: this.sprite, lamp: { place: this.sprite.position }, toward, level: seen, width })
  }

  dispose() {
    this.sprite.material.dispose()
  }
}

// Shone is a lamp the eye sees, and blend sets how brightly each is drawn: far
// off they run into one, which is to look as one light giving all of theirs.
type Shone = Seen & { sprite: THREE.Sprite }
function blend(all: Shone[]) {
  for (const one of all) one.sprite.material.opacity = Math.min(1, one.level * blended(one, all))
}

const FLASH = 2.5 // Hz, a flashing row or pod: a guess
const lit = (seconds: number, rate: number, share: number, phase = 0) => (seconds * rate + phase) % 1 < share

// Tanker is one tanker drawn: in full, or where it is small by its far model
// (tools/kc30a/far.py), one shape for each paint, with its boom in two parts
// that go with the nodes they stand for.
export class Tanker {
  readonly group = new THREE.Group()
  private readonly airframe: THREE.Object3D
  private readonly distant: { all: THREE.Object3D[]; rides: { holder: THREE.Object3D; node: THREE.Object3D }[] } | null = null
  private stage = 0
  private readonly posed: Posed[]
  private readonly lines: Line[]
  private readonly cable: THREE.Mesh
  private readonly fitting: THREE.Object3D | null
  private readonly anchor: THREE.Vector3
  private readonly tie: THREE.Vector3
  private readonly pieces: (THREE.Object3D | null)[]
  private readonly fans: (THREE.Object3D | null)[]
  private readonly fixed: { lamp: Lamp; kind: string; piece: number }[] = []
  private readonly pods: { lamp: Lamp; side: number; colour: string; holder: THREE.Object3D; rest: THREE.Matrix4 }[] = []
  private readonly rows: Lamp[][] = []
  private readonly flood: { value: number }
  private turned = 0
  private readonly inverse = new THREE.Quaternion()
  private readonly eye = new THREE.Vector3()
  private readonly drives: Record<string, number> = {}

  constructor(kit: Kit) {
    this.flood = kit.flood
    const airframe = kit.airframe.clone(true)
    this.airframe = airframe
    airframe.updateMatrixWorld(true)
    this.group.add(airframe)
    const far = (name: string) => kit.far?.getObjectByName(name)?.clone(true) ?? null
    const body = far('airframe')
    if (body) {
      const rides = Object.entries(RIDES).flatMap(([name, rider]) => {
        const part = far(name)
        const node = airframe.getObjectByName(rider)
        if (!part || !node) return []
        const holder = new THREE.Group().add(part)
        holder.matrixAutoUpdate = false
        return [{ holder, node }]
      })
      this.distant = { all: [body, ...rides.map((r) => r.holder)], rides }
      this.group.add(...this.distant.all)
    }
    this.posed = rig(airframe, kit.points.joints)
    stow(bays(airframe, this.posed), () => 0) // it is never seen to land, and nothing outside sees its gear behind the doors
    this.lines = [0, 1].map(() => new Line(kit.drogue.clone(true), kit.spec, kit.paint, far('drogue')))
    for (const line of this.lines) this.group.add(line.group)
    this.show(0)
    this.pieces = PIECES.map((name) => airframe.getObjectByName(kit.points.points.sheds[name]) ?? null)
    this.fans = ['fan_left', 'fan_right'].map((name) => airframe.getObjectByName(name) ?? null)

    const { cable } = kit.points.points.boom
    this.cable = new THREE.Mesh(new THREE.CylinderGeometry(cable.radius, cable.radius, 1, 6), kit.wire)
    this.anchor = new THREE.Vector3(...cable.anchor)
    this.fitting = airframe.getObjectByName(cable.node) ?? null
    this.tie = this.fitting ? this.fitting.worldToLocal(new THREE.Vector3(...cable.fitting)) : new THREE.Vector3()
    this.group.add(this.cable)

    for (const [name, light] of Object.entries(kit.points.points.lights)) {
      if (light.kind === 'director') {
        this.rows[name === 'director_left' ? 0 : 1] = this.row(light)
        continue
      }
      const lamp = new Lamp(light)
      this.group.add(lamp.sprite)
      if (light.kind !== 'pod') {
        this.fixed.push({ lamp, kind: light.kind, piece: this.piece(airframe.getObjectByName(light.node)) })
        continue
      }
      // A pod rides the wing's bending, and its lamps with it.
      const holder = airframe.getObjectByName(light.node) ?? airframe
      this.pods.push({ lamp, side: name.startsWith('pod_left') ? 0 : 1, colour: light.colour, holder, rest: new THREE.Matrix4().copy(holder.matrixWorld).invert() })
    }
  }

  // piece is which of its pieces a node goes with, or -1.
  private piece(node: THREE.Object3D | null | undefined): number {
    for (let o = node ?? null; o; o = o.parent) if (this.pieces.includes(o)) return this.pieces.indexOf(o)
    return -1
  }

  // stages is whether there is a far model to draw it by.
  get stages(): boolean {
    return !!this.distant
  }

  // show has it drawn in full (0), by its far model (1 or 2), or by nothing but
  // its lights (3), as the engine's stages have it.
  show(stage: number) {
    this.stage = this.distant ? stage : 0
    this.airframe.visible = this.stage === 0
    for (const o of this.distant?.all ?? []) o.visible = this.stage === 1 || this.stage === 2
    for (const line of this.lines) line.afar(this.stage > 0)
  }

  // pair is the whole tanker, or a drogue of its, and how to show it in full (0)
  // or from afar (1), for what the change shows to be measured.
  pair(model: 'tanker' | 'drogue') {
    const { stage } = this
    const drogue = model === 'drogue'
    const show = (i: number) => (drogue ? this.lines.forEach((line) => line.afar(i === 1)) : this.show(i))
    return { object: drogue ? this.lines[0].drogue : this.airframe, length: LENGTHS[model], show, done: () => this.show(stage) }
  }

  // fall is what is drawn of the pieces of `lost` as it stands, for each to fall
  // as a copy of itself: a wing's half, and the hose that was out of its pod.
  fall(lost: number): THREE.Object3D[] {
    return this.pieces.flatMap((node, k) => {
      if (!node || !(lost & (1 << k))) return []
      const hose = this.lines[k]?.group
      return hose?.visible ? [node, hose] : [node]
    })
  }

  // row is one director row's lamps, from its fore end.
  private row(light: Light): Lamp[] {
    const spread = 6.2 // m from the first to the last, in housings 6.985 m long
    return CUE.map((colour, k) => {
      const [x, y, z] = light.position
      const lamp = new Lamp({ ...light, colour, position: [x + spread * (0.5 - k / (CUES - 1)), y, z] })
      this.group.add(lamp.sprite)
      return lamp
    })
  }

  // draw poses it as the core has it. eye is where it is seen from, pixel how
  // much of a metre a pixel of a screen 1080 high covers at a metre's range, which
  // sizes are judged on, and dark how far from day it is, 0 to 1, which its lamps
  // stand out by.
  draw(s: State, seconds: number, dt: number, eye: THREE.Vector3, pixel: number, dark: number) {
    if (s.lost && this.stage) this.show(0) // its far model has every piece on
    this.group.position.copy(s.position)
    this.group.quaternion.copy(s.attitude)
    this.inverse.copy(s.attitude).invert()
    this.turned = (this.turned + dt * 37) % (2 * Math.PI) // too fast to follow, so any rate that never stands still
    const turn = this.turned > Math.PI ? this.turned - 2 * Math.PI : this.turned
    const { boom } = s
    Object.assign(this.drives, {
      'boom.pitch': boom.pitch,
      'boom.roll': boom.roll,
      'boom.extend': boom.extend,
      'boom.nozzle.pitch': boom.nod,
      'boom.nozzle.yaw': boom.turn,
      'boom.rudder.left': boom.left,
      'boom.rudder.right': boom.right,
      load: s.load,
      fan: turn,
      turbine: turn,
      'stowed.left': s.hoses[0].out < 0.5 ? 1 : 0,
      'stowed.right': s.hoses[1].out < 0.5 ? 1 : 0,
    })
    pose(this.posed, (drive) => this.drives[drive])
    const gone = (piece: number) => piece >= 0 && !!(s.lost & (1 << piece))
    this.pieces.forEach((node, k) => {
      if (node) node.visible = !gone(k)
    })
    this.fans.forEach((fan, side) => {
      if (quit(s.lost, side)) fan?.quaternion.identity()
    })
    this.group.updateMatrixWorld(true)
    for (const { holder, node } of this.distant?.rides ?? []) {
      // in full too: it may be shown from afar before it is next posed
      holder.matrix.copy(this.group.matrixWorld).invert().multiply(node.matrixWorld)
      holder.matrixWorldNeedsUpdate = true
    }

    this.eye.copy(eye).sub(s.position).applyQuaternion(this.inverse)
    const range = this.eye.length()
    this.lines.forEach((line, side) => {
      if (gone(side) || this.stage === 3) line.group.visible = false
      else {
        line.afar(this.stage > 0 || line.small(this.eye, pixel))
        line.draw(s.hoses[side], s.position, this.inverse, range < 80)
      }
    })

    if (this.fitting) {
      _side.copy(this.tie).applyMatrix4(this.fitting.matrixWorld).sub(s.position).applyQuaternion(this.inverse).sub(this.anchor)
      const length = _side.length()
      this.cable.visible = length > 0.12 && !gone(MAST) && this.stage === 0
      this.cable.position.copy(this.anchor).addScaledVector(_side, 0.5)
      this.cable.quaternion.setFromUnitVectors(UP, _side.normalize())
      this.cable.scale.set(1, length, 1)
    }

    this.flood.value = dark
    const level = 0.55 + 0.45 * dark
    const shone: Shone[] = []
    for (const { lamp, kind, piece } of this.fixed) {
      const on = gone(piece) ? 0 : kind === 'position' ? dark : kind === 'beacon' ? (lit(seconds, 0.75, 0.12) ? level : 0) : 0 // its strobes are put out for the receivers
      lamp.draw(on, this.eye, pixel, dark, shone)
    }
    const flashing = lit(seconds, FLASH, 0.5)
    for (const p of this.pods) {
      const state = gone(p.side) || s.falling ? LAMP.out : s.hoses[p.side].lamp
      const on = state === LAMP.flashing ? p.colour === 'red' && flashing : (state === LAMP.red && p.colour === 'red') || (state === LAMP.amber && p.colour === 'amber') || (state === LAMP.green && p.colour === 'green')
      p.lamp.draw(on ? 1 : 0, this.eye, pixel, dark, shone)
    }
    this.rows.forEach((row, side) => {
      const { high, forward } = s.director
      const state = s.falling ? 0 : s.director.state
      const at = cue(side === 0 ? high : -forward)
      row.forEach((lamp, k) => lamp.draw(state === 2 ? (flashing ? 1 : 0) : state === 1 && k === at ? 1 : 0, this.eye, pixel, dark, shone))
    })
    blend(shone)
  }

  dispose() {
    for (const line of this.lines) line.dispose()
    this.cable.geometry.dispose()
    for (const { lamp } of [...this.fixed, ...this.pods]) lamp.dispose()
    for (const row of this.rows) for (const lamp of row) lamp.dispose()
  }
}

// The floodlights: at night a tanker lights the parts of itself that a receiver
// forms up on, and its drogues are lit from inside by lamps at the coupling
// (ATP-3.3.4.2 1.14, 1.19). Its own surfaces take the light in their shaders,
// as a lamp in the scene would have every material in it compiled again. FLOOD
// is how bright each stands against what it reflects: guesses.
export const FLOOD = { airframe: 0.05, drogue: 0.12 }

// flooded has a material take light by `level`: an airframe's on what faces the
// ground, a drogue's all over. A model's paints outlast a flight (library.ts), and
// the next flight's kit finds them flooded already: they take its level in place
// of the last one's.
const levels = new WeakMap<THREE.Material, { value: { value: number } }>()
export function flooded(material: THREE.Material, level: { value: number }, part: keyof typeof FLOOD): THREE.Material {
  const held = levels.get(material)
  if (held) {
    held.value = level
    return material
  }
  const from = { value: level }
  levels.set(material, from)
  const before = material.onBeforeCompile
  const key = material.customProgramCacheKey() + part
  material.onBeforeCompile = function (this: THREE.Material, shader, renderer) {
    before.call(this, shader, renderer)
    shader.uniforms.flood = from.value
    const share = part === 'drogue' ? '1.0' : 'smoothstep( -0.3, 0.8, - inverseTransformDirection( normal, viewMatrix ).y )'
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float flood;')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\n\ttotalEmissiveRadiance += diffuseColor.rgb * flood * ${FLOOD[part].toFixed(3)} * ${share};`) // i18n-format-ok: shader source, never shown to a user
  }
  material.customProgramCacheKey = () => key
  return material
}

// Kit is what every tanker drawn shares.
export interface Kit {
  airframe: THREE.Object3D
  drogue: THREE.Object3D
  far?: THREE.Object3D | null // the far models of both, where there is one
  points: Points
  spec: Drogue
  paint: THREE.Material
  wire: THREE.Material
  flood: { value: number } // how far the floodlights are up, 0 to 1
}

// RIDES are the parts of the far model that go with the boom, each by the node
// of the whole one that it goes with (tools/kc30a/far.py).
const RIDES = { boom: 'boom_mast', tube: 'boom_tube' }

// painted_as gives a far model the paints of the whole ones, which it is laid out
// for: it has none of its own.
function painted_as(far: THREE.Object3D, whole: THREE.Object3D[]): THREE.Object3D {
  const paints = new Map<string, THREE.Material>()
  const each = (root: THREE.Object3D, tell: (mesh: THREE.Mesh, material: THREE.Material) => void) =>
    root.traverse((o) => {
      const { material } = o as THREE.Mesh
      if (material && !Array.isArray(material)) tell(o as THREE.Mesh, material)
    })
  for (const root of whole) each(root, (_, material) => paints.set(material.name, material))
  each(far, (mesh, material) => {
    const paint = paints.get(material.name)
    if (!paint) throw new Error(`no paint ${material.name}`)
    mesh.material = paint
  })
  return far
}

// sketch is what stands for a tanker until its models are in: the far model's
// airframe, which has no paint of its own, all in one paint.
export function sketch(far: THREE.Object3D, paint: THREE.Material): THREE.Object3D | null {
  const body = far.getObjectByName('airframe')?.clone(true) ?? null
  body?.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) (o as THREE.Mesh).material = paint
  })
  return body
}

// kit fetches the models and their points. load reads one model from its url and
// dresses its materials as the engine's others are.
export async function kit(files: { airframe: string; drogue: string; far?: string; points: Points; spec: Drogue }, load: (url: string) => Promise<GLTF>, dress: (material: THREE.Material) => void = () => {}): Promise<Kit> {
  const [airframe, drogue] = await Promise.all([load(files.airframe), load(files.drogue)])
  let far: THREE.Object3D | null = null
  try {
    if (files.far) far = painted_as((await load(files.far)).scene, [airframe.scene, drogue.scene])
  } catch (e) {
    console.warn('[kc30a] no far model, so drawn in full at every range', e)
  }
  const paint = new THREE.MeshStandardMaterial({ map: painted(files.spec.hose), roughness: 0.75, metalness: 0 })
  const wire = new THREE.MeshStandardMaterial({ color: 0x55585c, roughness: 0.5, metalness: 0.6 })
  dress(paint)
  dress(wire)
  const flood = { value: 0 }
  const light = (root: THREE.Object3D, part: keyof typeof FLOOD) => {
    const paints = new Set<THREE.Material>()
    root.traverse((o) => {
      const { material } = o as THREE.Mesh
      for (const m of [material ?? []].flat()) if (!m.name.includes('glass')) paints.add(m)
    })
    for (const m of paints) flooded(m, flood, part)
  }
  light(airframe.scene, 'airframe')
  light(drogue.scene, 'drogue')
  flooded(paint, flood, 'airframe')
  return { airframe: airframe.scene, drogue: drogue.scene, far, points: files.points, spec: files.spec, paint, wire, flood }
}
