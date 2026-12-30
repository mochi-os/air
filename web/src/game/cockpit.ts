// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The detailed cockpit's controls (claude/plans/air-fa18c.md, decision 6:
// Working the controls and The ring; the Contract's Joints, Bones not parts).
// fa18c-cockpit.glb draws the cockpit as a few skinned meshes, every control a
// bone posed by its joint's schedule (joints.ts), and its points file gives
// each control's grip, the part the hand works: a sphere in its joint's frame,
// with the ring size the build put it in. The grip is both the ring round the
// control under the pointer and the click target, so the ring shows exactly
// what a click works.
import * as THREE from 'three'
import { pose, rig, schedule, type Joint, type Posed } from './joints'
import { legends } from './legends'

// A control's joint, with how a hand works it: positions (its detents, the
// drive stepping 0, 1, ...), smooth (turned anywhere over its drive's 0 to 1),
// momentary (pressed while held, back to 0 when let go) or flown (moved by the
// flight's own controls, the throttles: no grip, its drive set by fly).
// Where it opens: rest, its drive when the cockpit opens (a position, a smooth
// knob's 0 to 1; 0 where not given), springs the positions it springs back to
// rest from when let go, and for a guard, holds the drive and position its
// closing (0) puts the switch under it at.
export interface Control extends Joint {
  parent?: string
  positions?: number
  smooth?: boolean
  endless?: boolean // a knob without stops: its drive's 0 to 1 is one turn, and goes round
  momentary?: boolean
  flown?: boolean
  rest?: number
  springs?: number[]
  holds?: { drive: string; value: number }
}

// A warning light's lens (the points file's cockpit.lamps): its top's middle
// in its joint's frame, facing normal, its size across right and up, metres,
// the colour it lights in; lit, where its own panel's switch alone lights it,
// that switch's drive and position.
export interface Lamp {
  at: number[]
  normal: number[]
  right: number[]
  up: number[]
  size: number[]
  colour: string
  joint: string
  round?: boolean // a round lens, size its diameter
  outline?: number[][] // its corners across and up from its middle, metres, for one that is neither round nor a rectangle
  lit?: { drive: string; value: number }
}

interface Grip {
  centre: number[] // in the joint's frame (on's where given), metres
  on?: string // the joint whose frame it rides instead of its own: an outer knob's grip, off its shaft on the ring the knob standing in its middle leaves, rides the knob's mount, so turning the knob does not carry it round behind that knob
  radius: number
  size: string // its ring's size: small, medium or large
}

interface Size {
  radius: number // the ring's radius, metres: it holds the largest grip of its size
  bound: number | null // the largest grip radius of this size; null for the largest
}

export interface Legend {
  text: string
  at: number[] // its middle, in its joint's frame
  right: number[]
  up: number[]
  height: number // its capitals' height, metres
  group: string // its lighting group
  joint: string
  lamp?: string // a push light's legend: the lamp it lights with, drawn in its group's ink and, lit, in colour
  colour?: string
  strokes?: number[][][] // a mark painted in place of text (a ring round a control, a pointer's outline): its polylines' points [across, up] in capitals' heights from its middle, drawn in their stroke
}

export interface Points {
  joints: Record<string, Control>
  cockpit: {
    eye?: number[] // the design eye the build faced its mirrors and surfaces to, metres
    leaned?: string[] // the controls hidden from the design eye that a pilot leans to see or finds by touch: only a guard closed over one hides it from the pointer
    around?: string[] // every joint riding the parts a hand reaches round (the stick, the throttles, the seat): what these draw never hides a control from the pointer
    grips: Record<string, Grip>
    sizes: Record<string, Size>
    legends: Legend[]
    lamps?: Record<string, Lamp>
  }
}

// A control's ring on the screen: css px from the canvas's top left, its
// depth along the camera's view in metres, and its grip's centre in the world
// with the ring's radius there, metres.
export interface Ring {
  name: string
  x: number
  y: number
  radius: number
  depth: number
  world: THREE.Vector3
  reach: number
}

const _centre = new THREE.Vector3()
const _view = new THREE.Vector3()

// mount is the node a grip riding another frame names (Grip on): a joint's, or one they all hang from, as the
// cockpit's fixed bone, which is no joint of its own and so not among nodes; found once a node map.
const mounts = new WeakMap<Map<string, THREE.Object3D>, Map<string, THREE.Object3D | undefined>>()
function mount(nodes: Map<string, THREE.Object3D>, name: string): THREE.Object3D | undefined {
  const own = nodes.get(name)
  if (own) return own
  let found = mounts.get(nodes)
  if (!found) mounts.set(nodes, (found = new Map()))
  if (!found.has(name)) {
    let hit: THREE.Object3D | undefined
    for (const node of nodes.values()) {
      for (let o = node.parent; o && !hit; o = o.parent) if (o.name === name) hit = o
      if (hit) break
    }
    found.set(name, hit)
  }
  return found.get(name)
}

// rings finds where every control's ring lands: its grip's centre carried to
// the world by its joint's node as it stands, and its size's ring as a sphere
// of that radius there, so it lands as a circle on the grip at any head angle
// and zoom. A grip behind the camera has none.
export function rings(
  nodes: Map<string, THREE.Object3D>,
  points: Points,
  camera: THREE.PerspectiveCamera,
  width: number,
  height: number
): Ring[] {
  const out: Ring[] = []
  const focal = (camera.projectionMatrix.elements[5] * height) / 2 // px per unit of size over depth
  for (const [name, grip] of Object.entries(points.cockpit.grips)) {
    const node = grip.on ? mount(nodes, grip.on) : nodes.get(name)
    const size = points.cockpit.sizes[grip.size]
    if (!node || !size) continue
    const world = node.localToWorld(_centre.fromArray(grip.centre)).clone()
    const depth = -_view.copy(world).applyMatrix4(camera.matrixWorldInverse).z
    if (depth <= camera.near) continue
    const ndc = _view.copy(world).project(camera)
    out.push({
      name,
      x: ((ndc.x + 1) / 2) * width,
      y: ((1 - ndc.y) / 2) * height,
      radius: (size.radius * focal) / depth,
      depth,
      world,
      reach: size.radius,
    })
  }
  return out
}

// pick is the control a click at (x, y) works: of the rings holding the
// pointer, the one whose centre lies nearest it, passing over a grip the
// pilot cannot see (seen(ring) false: one sight line to its centre, met by
// something else first). A button in the middle of a knob answers everywhere in
// its own ring, however near the two centres are: one whose centre stands within
// half its ring of a larger control's, there and not only on the screen, where a
// switch on the stick may hide a knob on the panel. Null when no ring holds the
// pointer.
export function pick(
  list: Ring[],
  x: number,
  y: number,
  seen: (ring: Ring) => boolean = () => true
): Ring | null {
  const holding = list
    .map((r) => ({ r, d: Math.hypot(r.x - x, r.y - y) }))
    .filter(({ r, d }) => d <= r.radius)
    .sort((a, b) => a.d - b.d || a.r.depth - b.r.depth)
    .map(({ r }) => r)
  let chosen = holding.find(seen) ?? null
  for (let within = chosen; within; ) {
    chosen = within
    const round = chosen
    within = holding.find((r) => r.reach < round.reach && r.world.distanceTo(round.world) < r.reach / 2 && seen(r)) ?? null
  }
  return chosen
}

// The share of a smooth knob's travel a click turns it, as today's knobs step
// (five clicks from full to its stop), and a notch of the wheel: fine enough
// that the wheel turns it smoothly.
export const CLICK = 0.2
export const NOTCH = 0.025
// what a detent of a knob without stops turns it, as a share of a turn
export const DETENT = 1 / 24
const round = (value: number, detents: number): number => (((value + detents * DETENT) % 1) + 1) % 1

// step is a control's drive after a click: direction +1 to its next position
// or -1 to the one before (press turns the buttons' up, forward, right or
// clockwise into these by the control's sense). A control of two positions
// flips on either; one of more steps a detent, held at its ends; a smooth knob
// turns a fifth of its travel. A momentary control is pressed (1) and its
// caller lets it go; one whose keys run below 0 (a hat's axis, sprung to 0
// between its two ways) is pressed to -1 by direction -1.
export function step(control: Control, value: number, direction: number): number {
  if (control.momentary) return direction < 0 && (control.keys?.[0]?.[0] ?? 0) < 0 ? -1 : 1
  if (control.endless) return round(value, Math.sign(direction))
  if (control.smooth) return Math.min(1, Math.max(0, value + direction * CLICK))
  const n = control.positions || 2
  if (n === 2) return value >= 0.5 ? 0 : 1
  return Math.min(n - 1, Math.max(0, Math.round(value) + Math.sign(direction)))
}

// turn is a knob's drive after the wheel: notches up (positive, away from the
// pilot) turn it clockwise. A detented knob moves a detent a notch, a smooth
// one a little; anything else ignores the wheel.
export function turn(control: Control, value: number, notches: number): number {
  if (control.motion !== 'rotate' || control.momentary) return value
  if (control.endless) return round(value, notches)
  if (control.smooth) return Math.min(1, Math.max(0, value + notches * NOTCH))
  const n = control.positions || 2
  if (n <= 2) return value
  return Math.min(n - 1, Math.max(0, Math.round(value) + Math.round(notches)))
}

// shaft is the knob the wheel turns with the pointer on a push: the one it is
// the middle of, where that turns without stops, else the push itself.
export function shaft(points: Points, name: string): string {
  const joints = points.joints
  const near = [joints[name]?.parent ?? '', name.replace(/_push$/, ''), ...Object.keys(joints).filter((other) => joints[other].parent === name)]
  return near.find((other) => joints[other]?.endless) ?? name
}

// sight says whether the pilot at eye sees a ring's grip: one sight line to
// its centre, met first by nothing but the control's own parts (a grip's
// centre lies inside its own knob or cap) and the parts around names, which a
// hand reaches round (the stick, the throttles and the seat: the eye is fixed,
// and from it they hide controls a pilot leans round to see). A closed guard
// over its switch hides the switch, so a click there lifts the guard. meshes
// are the cockpit's; a skinned mesh's part is known by the bone its vertices
// follow.
// They are tested whatever layer they draw on: in the game the ownship's
// meshes draw on its own layer, which a raycaster's default misses.
const NONE: ReadonlySet<string> = new Set()
const _way = new THREE.Vector3()
const _sight = new THREE.Raycaster()
_sight.layers.enableAll()
export function sight(ring: Ring, eye: THREE.Vector3, meshes: THREE.Object3D[], slack = 0.003, around: ReadonlySet<string> = NONE): boolean {
  const distance = _way.subVectors(ring.world, eye).length()
  if (distance <= slack) return true
  _sight.set(eye, _way.divideScalar(distance))
  _sight.near = 0
  _sight.far = distance - slack
  for (const hit of _sight.intersectObjects(meshes, false)) {
    const mesh = hit.object as THREE.SkinnedMesh
    const index = mesh.geometry?.attributes.skinIndex
    const bone = mesh.isSkinnedMesh && index && hit.face ? mesh.skeleton.bones[index.getX(hit.face.a)]?.name : undefined
    if (bone !== undefined && (bone === ring.name || around.has(bone))) continue
    return false
  }
  return true
}

// ---- a cockpit fitted for working: the viewer's and the engine's ----

// A loaded cockpit ready to work: its joints rigged (joints.ts), its legends
// laid, and its drives' values.
export interface Fitted {
  root: THREE.Object3D
  points: Points
  posed: Posed[]
  nodes: Map<string, THREE.Object3D>
  meshes: THREE.Object3D[] // what a sight line may meet
  leaned?: ReadonlySet<string> // every bone but the guards': what a sight line to a control a pilot leans to passes through (Points cockpit.leaned)
  around: ReadonlySet<string> // the bones a sight line passes through: the parts a hand reaches round (Points cockpit.around)
  legends: Map<string, THREE.SkinnedMesh>
  lamps: Map<string, THREE.Mesh> // each warning light's glow, shown while it is lit
  lit: Map<string, THREE.SkinnedMesh> // each push light's lit legends, by its lamp, shown while it is lit
  values: Record<string, number> // each drive's value
  rests: Record<string, number> // each drive's rest
  held: string | null // a sprung control's drive while it is held
  sense: Record<string, number> // each control's way to its next position: +1 up, forward, right or clockwise, -1 the other way
}

// SENSE_MOVE: how far a control's grip must move between its first two
// positions, metres, to read which way its positions run; a knob's grip
// stands on its axis and barely moves, and a knob's positions run clockwise.
const SENSE_MOVE = 0.001

const _from = new THREE.Vector3()
const _to = new THREE.Vector3()
const _quarter = new THREE.Quaternion()
const _parent = new THREE.Quaternion()
const _root = new THREE.Quaternion()

// senses reads each positioned control's sense off its grip (#308): the way
// its grip moves from its first position to its second, in the cockpit's own
// frame (x forward, y up, z right), along whichever of the three it moves
// most. A toggle's positions run from its top or its left, a knob's
// clockwise, so the right button, which moves a control up, forward, right
// or clockwise, steps a toggle whose positions run down back toward its first.
function senses(root: THREE.Object3D, posed: Posed[], points: Points): Record<string, number> {
  const out: Record<string, number> = {}
  root.getWorldQuaternion(_root).invert()
  for (const p of posed) {
    const c = p.joint as Control
    const grip = points.cockpit.grips[p.name]
    if (!grip || grip.on || !c.keys || (c.positions ?? 0) < 3 || !p.axis || !p.object.parent) continue   // a grip riding another joint does not move with this one's turn: a knob's positions run clockwise
    const a = schedule(c.keys, 0)
    const b = schedule(c.keys, 1)
    if (c.motion === 'rotate') {
      _from.fromArray(grip.centre).applyQuaternion(_quarter.setFromAxisAngle(p.axis, a))
      _to.fromArray(grip.centre).applyQuaternion(_quarter.setFromAxisAngle(p.axis, b))
      _to.sub(_from).applyQuaternion(p.quaternion)
    } else if (c.motion === 'slide') _to.copy(p.axis).multiplyScalar(b - a)
    else continue
    _to.applyQuaternion(p.object.parent.getWorldQuaternion(_parent)).applyQuaternion(_root)
    if (_to.length() < SENSE_MOVE) continue
    const along = [_to.x, _to.y, _to.z]
    const most = along.reduce((m, v, k) => (Math.abs(v) > Math.abs(along[m]) ? k : m), 0)
    out[p.name] = Math.sign(along[most])
  }
  return out
}

// LAMP_LIFT: how far a lit lamp's glow stands off its lens, metres, so the
// depth buffer keeps it in front.
export const LAMP_LIFT = 0.0002

// SPARSE: points of a large skinned shape for each that its sphere is taken from.
const SPARSE = 16

// local makes the skinned meshes under root skin in their own frame, not the
// world's. three skins in the world: each bone's matrix (its world matrix by
// its inverse bind matrix) carries the jet's height to the graphics card in
// single precision, and a vertex comes back to its mesh only after that
// matrix has placed it, so kilometres up every vertex is rounded to a
// millimetre or so, each part its own way, frame to frame, and the cockpit
// shimmers (#1). Here each bone's matrix is taken relative to its mesh first,
// in double precision (the bind matrix, the mesh's inverse world matrix, the
// bone's world matrix, its inverse bind matrix), and the meshes are detached,
// so the card sees only the cockpit's own sizes and the model-view matrix
// carries the height. Three's own reading of a skinned vertex (picking,
// bounds) keeps taking the bones' world matrices back by the mesh's inverse
// world matrix, as for an attached mesh. The meshes sharing a skeleton must
// hang alike, with one bind matrix; a skeleton whose meshes do not is left
// skinning in the world, and local answers false.
export function local(root: THREE.Object3D): boolean {
  root.updateMatrixWorld(true)
  const shared = new Map<THREE.Skeleton, THREE.SkinnedMesh[]>()
  root.traverse((o) => {
    const mesh = o as THREE.SkinnedMesh
    if (!mesh.isSkinnedMesh) return
    shared.set(mesh.skeleton, [...(shared.get(mesh.skeleton) ?? []), mesh])
  })
  let alike = true
  for (const [skeleton, meshes] of shared) {
    const first = meshes[0]
    if (meshes.some((m) => !m.matrixWorld.equals(first.matrixWorld) || !m.bindMatrix.equals(first.bindMatrix))) {
      alike = false
      continue
    }
    const relative = new THREE.Matrix4(),
      offset = new THREE.Matrix4(),
      none = new THREE.Matrix4()
    skeleton.update = function (this: THREE.Skeleton) {
      relative.copy(first.matrixWorld).invert().premultiply(first.bindMatrix)
      for (let i = 0; i < this.bones.length; i++)
        offset
          .multiplyMatrices(relative, this.bones[i] ? this.bones[i].matrixWorld : none)
          .multiply(this.boneInverses[i])
          .toArray(this.boneMatrices!, i * 16)
      if (this.boneTexture) this.boneTexture.needsUpdate = true
    }
    for (const mesh of meshes) {
      mesh.bindMode = THREE.DetachedBindMode
      mesh.bindMatrixInverse.copy(mesh.bindMatrix).invert()
      const seen = new THREE.Matrix4().set(NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN, NaN),
        back = new THREE.Matrix4(),
        skinned = THREE.SkinnedMesh.prototype
      // the inverse world matrix stands in for the inverse bind matrix once a
      // reading (a cast, its bounds), not once a vertex: checked and swapped
      // for each vertex, the swap cost a cast at the cockpit as much as its
      // triangles (#22)
      let held = false
      const hold = <T>(self: THREE.SkinnedMesh, read: () => T): T => {
        if (held) return read()
        if (!seen.equals(self.matrixWorld)) back.copy(seen.copy(self.matrixWorld)).invert()
        const own = self.bindMatrixInverse
        self.bindMatrixInverse = back
        held = true
        try {
          return read()
        } finally {
          self.bindMatrixInverse = own
          held = false
        }
      }
      mesh.applyBoneTransform = function (this: THREE.SkinnedMesh, index: number, vector: THREE.Vector3) {
        return held ? skinned.applyBoneTransform.call(this, index, vector) : hold(this, () => skinned.applyBoneTransform.call(this, index, vector))
      }
      mesh.raycast = function (this: THREE.SkinnedMesh, raycaster: THREE.Raycaster, intersects: THREE.Intersection[]) {
        hold(this, () => near(this, raycaster, () => skinned.raycast.call(this, raycaster, intersects)))
      }
      mesh.computeBoundingBox = function (this: THREE.SkinnedMesh) {
        hold(this, () => skinned.computeBoundingBox.call(this))
      }
      mesh.computeBoundingSphere = function (this: THREE.SkinnedMesh) {
        const at = this.geometry.attributes.position
        if (at.count < SPARSE * 256) return hold(this, () => skinned.computeBoundingSphere.call(this))
        // a pilot's every point by its bones held the game a seventh of a second: every few, and the sphere a little larger
        const sphere = (this.boundingSphere ??= new THREE.Sphere()).makeEmpty(), point = new THREE.Vector3()
        hold(this, () => {
          for (let i = 0; i < at.count; i += SPARSE) sphere.expandByPoint(this.getVertexPosition(i, point))
        })
        sphere.radius *= 1.1
      }
    }
  }
  return alike
}

// A run of RUN triangles or fewer that follow one another in a skinned mesh's
// index and all ride one bone: the sphere round them where they were bound, and
// the bone, or neither where a corner of theirs rides several.
interface Run {
  start: number
  count: number
  bone: number
  sphere: THREE.Sphere | null
}
const RUN = 64
const cut = new WeakMap<THREE.BufferGeometry, Run[]>()
function runs(geometry: THREE.BufferGeometry): Run[] {
  const known = cut.get(geometry)
  if (known) return known
  const { position, skinIndex, skinWeight } = geometry.attributes
  const index = geometry.index!
  // the one bone each corner rides, -1 for none or several
  const rides = new Int32Array(position.count).fill(-1)
  for (let i = 0; i < position.count; i++) {
    if (skinWeight.getX(i) > 0.999) rides[i] = skinIndex.getX(i)
    else if (skinWeight.getY(i) > 0.999) rides[i] = skinIndex.getY(i)
    else if (skinWeight.getZ(i) > 0.999) rides[i] = skinIndex.getZ(i)
    else if (skinWeight.getW(i) > 0.999) rides[i] = skinIndex.getW(i)
  }
  const found: Run[] = []
  for (let i = 0; i + 2 < index.count; i += 3) {
    const ride = rides[index.getX(i)]
    const bone = ride === rides[index.getX(i + 1)] && ride === rides[index.getX(i + 2)] ? ride : -1
    const last = found[found.length - 1]
    if (last && last.bone === bone && last.count < RUN * 3) last.count += 3
    else found.push({ start: i, count: 3, bone, sphere: null })
  }
  const corner = new THREE.Vector3()
  for (const run of found) {
    if (run.bone < 0) continue
    const box = new THREE.Box3()
    for (let i = run.start; i < run.start + run.count; i++) box.expandByPoint(corner.fromBufferAttribute(position, index.getX(i)))
    run.sphere = box.getBoundingSphere(new THREE.Sphere())
    run.sphere.radius += 1e-4 // m: past what the arithmetic rounds
  }
  cut.set(geometry, found)
  return found
}

// near casts at only those runs of a skinned mesh whose spheres the ray meets,
// cast() being three's own reading of the triangles the geometry's draw range
// names. That skins every corner it reads: whole, a cockpit of 200,000
// triangles took a cast a tenth of a second, and a pointer moved over the
// panels makes several a frame.
const _carried = new THREE.Matrix4()
const _round = new THREE.Sphere()
function near(mesh: THREE.SkinnedMesh, raycaster: THREE.Raycaster, cast: () => void): void {
  const { geometry, skeleton } = mesh
  const range = geometry.drawRange
  const { start, count } = range
  if (!geometry.index || Array.isArray(mesh.material) || start !== 0 || count !== Infinity) return cast()
  const carried: (THREE.Matrix4 | undefined)[] = []
  const met = (run: Run): boolean => {
    if (!run.sphere) return true
    const place = (carried[run.bone] ??= _carried.multiplyMatrices(skeleton.bones[run.bone].matrixWorld, skeleton.boneInverses[run.bone]).multiply(mesh.bindMatrix).clone())
    _round.copy(run.sphere).applyMatrix4(place)
    return raycaster.ray.intersectsSphere(_round) && raycaster.ray.origin.distanceTo(_round.center) - _round.radius <= raycaster.far
  }
  try {
    let open = -1 // where the runs met in a row began
    let end = 0
    for (const run of runs(geometry)) {
      if (met(run)) {
        if (open < 0) open = run.start
        end = run.start + run.count
      } else if (open >= 0) {
        geometry.setDrawRange(open, end - open)
        cast()
        open = -1
      }
    }
    if (open >= 0) {
      geometry.setDrawRange(open, end - open)
      cast()
    }
  } finally {
    geometry.setDrawRange(start, count)
  }
}

// fit rigs a loaded cockpit's joints, lays its legends beside its skinned
// panels in ink(group) and its lamps' glows on their lenses in glow(colour),
// and a push light's legends again in glow(colour), drawn over its ink copy
// (the glow's material is drawn in front by a polygon offset), unlit, every
// drive at its rest, its meshes skinning in their own frame (local).
export function fit(root: THREE.Object3D, points: Points, ink: (group: string) => THREE.Material, glow?: (colour: string, lamp: string) => THREE.Material): Fitted {
  root.updateMatrixWorld(true)
  const posed = rig(root, points.joints)
  const meshes: THREE.Object3D[] = []
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) meshes.push(o)
  })
  const panels = root.getObjectByName('panels') as THREE.SkinnedMesh | undefined
  const laid = panels?.isSkinnedMesh ? legends(panels, points.cockpit.legends, ink) : new Map<string, THREE.SkinnedMesh>()
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  const nodes = new Map(posed.map((p) => [p.name, p.object]))
  const bones = meshes.flatMap((m) => ((m as THREE.SkinnedMesh).isSkinnedMesh ? (m as THREE.SkinnedMesh).skeleton.bones.map((b) => b.name) : []))
  const leaned = new Set(bones.filter((name) => !points.joints[name]?.holds))
  const f: Fitted = { root, points, posed, nodes, meshes, leaned, around: new Set(points.cockpit.around ?? []), legends: laid, lamps: new Map(), lit: new Map(), values: { ...rests }, rests, held: null, sense: {} }
  if (glow) for (const [name, lamp] of Object.entries(points.cockpit.lamps ?? {})) f.lamps.set(name, lens(root, nodes, name, lamp, glow(lamp.colour, name)))
  if (glow && panels?.isSkinnedMesh) {
    const lighting = points.cockpit.legends.filter((l) => l.lamp)
    const colours = new Map(lighting.map((l) => [l.lamp!, l.colour ?? 'white']))
    for (const [lamp, mesh] of legends(panels, lighting.map((l) => ({ ...l, group: l.lamp! })), (lamp) => glow(colours.get(lamp)!, lamp))) {
      mesh.name = `lit_${lamp}`
      mesh.visible = false
      f.lit.set(lamp, mesh)
      const lens = f.lamps.get(lamp)
      if (lens) lens.userData.worded = points.cockpit.lamps![lamp].colour === colours.get(lamp) // its words would vanish in it
    }
  }
  local(root)
  for (const m of meshes) if ((m as THREE.SkinnedMesh).isSkinnedMesh && (m as THREE.Mesh).geometry.index) runs((m as THREE.Mesh).geometry) // cut now, or the first cast waits for it
  settle(f)
  f.sense = senses(root, posed, points)
  return f
}

// lens is a lamp's glow: a quad of its size on its lens, lifted LAMP_LIFT
// toward the pilot, riding its joint's node (the cockpit's fixed bone for one
// on the panel), hidden until lit.
function lens(root: THREE.Object3D, nodes: Map<string, THREE.Object3D>, name: string, lamp: Lamp, material: THREE.Material): THREE.Mesh {
  const node = nodes.get(lamp.joint) ?? root.getObjectByName(lamp.joint)
  if (!node) throw new Error(`lamp ${name} on ${lamp.joint}, which the cockpit has no node for`)
  const right = new THREE.Vector3().fromArray(lamp.right).normalize()
  const up = new THREE.Vector3().fromArray(lamp.up).normalize()
  const normal = new THREE.Vector3().crossVectors(right, up).normalize()
  if (normal.dot(new THREE.Vector3().fromArray(lamp.normal)) < 0) normal.negate()
  const mesh = new THREE.Mesh(lamp.outline ? new THREE.ShapeGeometry(new THREE.Shape(lamp.outline.map(([x, y]) => new THREE.Vector2(x, y)))) : lamp.round ? new THREE.CircleGeometry(lamp.size[0] / 2, 24) : new THREE.PlaneGeometry(lamp.size[0], lamp.size[1]), material)
  const [wide, tall = wide] = lamp.size
  mesh.userData.size = [wide, tall] // and the share of that its lens fills, for the glow round it (halo.ts)
  mesh.userData.cover = lamp.outline ? Math.abs(THREE.ShapeUtils.area(lamp.outline.map(([x, y]) => new THREE.Vector2(x, y)))) / (wide * tall) : lamp.round ? Math.PI / 4 : 1
  mesh.name = `lamp_${name}`
  mesh.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(right, new THREE.Vector3().crossVectors(normal, right), normal))
  mesh.position.fromArray(lamp.at).addScaledVector(normal, LAMP_LIFT)
  mesh.visible = false
  node.add(mesh)
  return mesh
}

// wired says whether a lamp its own panel's switch alone lights is lit by
// that switch where the cockpit stands now: false for one the engine lights.
export function wired(f: Fitted, lamp: Lamp): boolean {
  return !!lamp.lit && Math.round(f.values[lamp.lit.drive] ?? 0) === lamp.lit.value
}

// shine shows each lamp's glow, and each push light's lit legends, where
// on(name, lamp) says it is lit (lamp undefined for a legend's that has no
// lens). A lamp whose words light in its own colour shows them alone, on a
// dark lens. Whether any changed.
export function shine(f: Fitted, on: (name: string, lamp?: Lamp) => boolean): boolean {
  let changed = false
  for (const [name, mesh] of f.lamps) {
    const lit = !mesh.userData.worded && on(name, f.points.cockpit.lamps![name])
    if (mesh.visible !== lit) {
      mesh.visible = lit
      changed = true
    }
  }
  for (const [name, mesh] of f.lit) {
    const lit = on(name, f.points.cockpit.lamps?.[name])
    if (mesh.visible !== lit) {
      mesh.visible = lit
      changed = true
    }
  }
  return changed
}

// point is the control a pointer at (x, y) on a width x height view through
// camera would work: its ring, or null.
export function point(f: Fitted, camera: THREE.PerspectiveCamera, width: number, height: number, x: number, y: number): Ring | null {
  const eye = camera.getWorldPosition(new THREE.Vector3())
  return pick(rings(f.nodes, f.points, camera, width, height), x, y, (r) => sight(r, eye, f.meshes, undefined, f.points.cockpit.leaned?.includes(r.name) ? (f.leaned ?? f.around) : f.around))
}

// follow is a grip's ring found again where the cockpit's pose has carried it,
// under a pointer that has not moved: the ring alone, without the sight line
// point casts at the skinned cockpit, which cast on every pose the flight moves
// took the frame (#23). Null when the grip has gone behind the camera.
export function follow(f: Fitted, camera: THREE.PerspectiveCamera, width: number, height: number, grip: string): Ring | null {
  const one = f.points.cockpit.grips[grip]
  if (!one) return null
  return rings(f.nodes, { ...f.points, cockpit: { ...f.points.cockpit, grips: { [grip]: one } } }, camera, width, height)[0] ?? null
}

function settle(f: Fitted): void {
  pose(f.posed, (drive) => f.values[drive] ?? 0)
  f.root.updateMatrixWorld(true)
}

// press works the control under a ring as a click does: direction +1 (right
// button: up, forward, right or clockwise) or -1 (left: the other way), turned
// by the control's sense into a step to its next position or the one before;
// a momentary control, or one moved into a position it
// springs back from, is held until release; another still held is let go
// first, so no control is left without the release its press owes it. A guard
// closed puts the switch it holds at its position. Whether anything moved.
export function press(f: Fitted, ring: Ring | null, direction: number): boolean {
  const c = ring ? f.points.joints[ring.name] : undefined
  if (!c?.drive || c.flown || !direction) return false
  if (f.held && f.held !== c.drive) release(f)
  const value = step(c, f.values[c.drive] ?? 0, direction * (f.sense[ring!.name] ?? 1))
  f.values[c.drive] = value
  if (c.momentary || c.springs?.includes(value)) f.held = c.drive
  if (c.holds && value === 0) f.values[c.holds.drive] = c.holds.value
  settle(f)
  return true
}

// release lets a held control spring back to its rest.
export function release(f: Fitted): boolean {
  if (!f.held) return false
  f.values[f.held] = f.rests[f.held] ?? 0
  f.held = null
  settle(f)
  return true
}

// wheel turns the knob under a ring a number of notches (positive away from
// the pilot: clockwise, or up or forward, by its sense as a click's). Whether it is a knob the wheel turns, so the caller
// can keep the wheel's other use (a zoom) from it.
export function wheel(f: Fitted, ring: Ring | null, notches: number): boolean {
  const c = ring ? f.points.joints[ring.name] : undefined
  if (!c?.drive || c.flown || c.motion !== 'rotate' || c.momentary || (!c.smooth && !c.endless && (c.positions ?? 2) <= 2)) return false
  f.values[c.drive] = turn(c, f.values[c.drive] ?? 0, notches * (f.sense[ring!.name] ?? 1))
  settle(f)
  return true
}

// fly sets the flown controls' drives (the throttles') to the flight's
// values, by drive name, as each frame begins; a drive given undefined is left
// where it is. Whether anything moved; the cockpit is posed only then.
export function fly(f: Fitted, values: Record<string, number | undefined>): boolean {
  let moved = false
  for (const drive in values) {   // no entries array: the engine flies it every frame
    const value = values[drive]
    if (value === undefined || Object.is(f.values[drive], value)) continue   // undefined: left where it is; a NaN read once is not a move every frame
    f.values[drive] = value
    moved = true
  }
  if (moved) settle(f)
  return moved
}

// The cockpit's own sun (decision: Sun and shadow): a shadow map fitted to a
// box round the cockpit, so the canopy frame, the HUD and the cockpit's parts
// shadow its panels sharply, where the world's sun spreads one map over
// kilometres. What lies outside a shadow map is drawn lit, so the box holds the
// whole cockpit, down the footwells and behind the seat. STANDOFF is how far up
// the sun's rays its camera stands, metres, so that the airframe round the
// cockpit casts on it too.
export const STANDOFF = 4.8

// bounds is the box a cockpit's parts fill at rest, in its parent's frame. A
// skinned mesh's own box is grown by what its bones may do (skins.ts), so it is
// read off the geometry.
export function bounds(root: THREE.Object3D): THREE.Box3 {
  root.updateWorldMatrix(true, true)
  const home = new THREE.Matrix4(), own = new THREE.Matrix4()
  if (root.parent) home.copy(root.parent.matrixWorld).invert()
  const all = new THREE.Box3()
  root.traverse((o) => {
    const { geometry } = o as THREE.Mesh
    if (!(o as THREE.Mesh).isMesh || !geometry.attributes.position || o.name.startsWith('lamp_')) return // a lamp's glow neither casts nor takes a shadow, and that of a button the jet lacks stands far off with it
    if (!geometry.boundingBox) geometry.computeBoundingBox()
    all.union(geometry.boundingBox!.clone().applyMatrix4(own.multiplyMatrices(home, o.matrixWorld))) // in one step: a box turned into the world and back grows
  })
  return all
}

// shade places a directional light's shadow camera over the middle of the
// cockpit's bounds, in the frame of jet (its matrix in the world), looking along
// the sun's rays (toward: from the cockpit to the sun). The map is drawn just
// wide enough to hold the bounds, turned to lie along the jet, whose cockpit is
// longer than it is wide.
export function shade(light: THREE.DirectionalLight, jet: THREE.Matrix4, box: THREE.Box3, toward: THREE.Vector3): void {
  const centre = box.getCenter(light.target.position).applyMatrix4(jet)
  light.position.copy(centre).addScaledVector(toward.clone().normalize(), STANDOFF)
  light.target.updateMatrixWorld()
  light.updateMatrixWorld()
  const c = light.shadow.camera
  c.position.copy(light.position)
  c.up.setFromMatrixColumn(jet, 0)
  c.lookAt(centre) // as three will aim it when it draws the map
  c.updateMatrixWorld()
  const corner = new THREE.Vector3()
  let wide = 0, tall = 0
  for (const x of [box.min.x, box.max.x])
    for (const y of [box.min.y, box.max.y])
      for (const z of [box.min.z, box.max.z]) {
        corner.set(x, y, z).applyMatrix4(jet).applyMatrix4(c.matrixWorldInverse)
        wide = Math.max(wide, Math.abs(corner.x))
        tall = Math.max(tall, Math.abs(corner.y))
      }
  c.right = 1.01 * wide // the map's edge texels clear of the outermost faces
  c.top = 1.01 * tall
  c.left = -c.right
  c.bottom = -c.top
  c.near = 0.6
  c.far = 2 * STANDOFF
  c.updateProjectionMatrix()
}

// GLASS_LIFT: how far a display's picture stands off its glass toward the
// pilot, metres, so the depth buffer keeps it in front.
export const GLASS_LIFT = 0.0005

// glass is a display's picture as a quad on its glass (the points file's
// cockpit.screens: its corners top left round to bottom left as the pilot
// sees it), lifted GLASS_LIFT toward the pilot (aft, -x), its texture upright
// on it: u across to the right, v up.
export function glass(corners: number[][]): THREE.BufferGeometry {
  const [tl, tr, br, bl] = corners.map((p) => new THREE.Vector3(p[0], p[1], p[2]))
  const normal = new THREE.Vector3().subVectors(tr, tl).cross(new THREE.Vector3().subVectors(bl, tl)).normalize()
  if (normal.x > 0) normal.negate()
  const lift = normal.multiplyScalar(GLASS_LIFT)
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([tl, tr, br, bl].flatMap((p) => p.clone().add(lift).toArray()), 3))
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 1, 0, 0, 0], 2))
  geometry.setIndex([0, 3, 2, 0, 2, 1])
  geometry.computeVertexNormals()
  return geometry
}

// WINDOWS: the points file's cockpit.screens drawn by a readout of their own
// rather than a display's pages, each its unit and which of its windows: the
// IFEI's engine, fuel and time windows, and the UFC's scratchpad, its five
// option windows (0-4) and its two channel windows (5, 6)
export const WINDOWS: Record<string, [string, string | number]> = {
  indicator_engine: ['ifei', 'engine'], indicator_fuel: ['ifei', 'fuel'], indicator_time: ['ifei', 'time'],
  upfront_scratchpad: ['ufc', 'scratch'], upfront_window_1: ['ufc', 0], upfront_window_2: ['ufc', 1], upfront_window_3: ['ufc', 2],
  upfront_window_4: ['ufc', 3], upfront_window_5: ['ufc', 4], upfront_comm_1: ['ufc', 5], upfront_comm_2: ['ufc', 6],
}

// disc is a dial (the points file's centre, normal toward the pilot, up and
// radius, metres) as the pose of a disc (THREE.CircleGeometry: facing +z, its
// picture's top along +y) laid on it: lifted GLASS_LIFT toward the pilot, its
// top along the dial's up squared to the normal
export function disc(dial: { centre: number[]; normal: number[]; up: number[]; radius: number }): { position: THREE.Vector3; quaternion: THREE.Quaternion; radius: number } {
  const normal = new THREE.Vector3(dial.normal[0], dial.normal[1], dial.normal[2]).normalize()
  const up = new THREE.Vector3(dial.up[0], dial.up[1], dial.up[2])
  up.addScaledVector(normal, -up.dot(normal)).normalize()
  const x = new THREE.Vector3().crossVectors(up, normal)
  const position = new THREE.Vector3(dial.centre[0], dial.centre[1], dial.centre[2]).addScaledVector(normal, GLASS_LIFT)
  const quaternion = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, up, normal))
  return { position, quaternion, radius: dial.radius }
}

// pane is a window's glass (corners as glass() takes them) as the pose of a
// plane (THREE.PlaneGeometry: across x, up y, facing +z) laid on it for a
// face drawn on a canvas of its own: its middle lifted GLASS_LIFT toward the
// pilot, its size along its mean edges, the plane's x along its top and
// bottom edges to the right and its face toward the pilot.
export function pane(corners: number[][]): { position: THREE.Vector3; quaternion: THREE.Quaternion; width: number; height: number } {
  const [tl, tr, br, bl] = corners.map((p) => new THREE.Vector3(p[0], p[1], p[2]))
  const across = new THREE.Vector3().subVectors(tr, tl).add(new THREE.Vector3().subVectors(br, bl)).multiplyScalar(0.5)
  const up = new THREE.Vector3().subVectors(tl, bl).add(new THREE.Vector3().subVectors(tr, br)).multiplyScalar(0.5)
  const width = across.length(), height = up.length()
  const x = across.normalize()
  const normal = new THREE.Vector3().crossVectors(x, up).normalize()
  const y = new THREE.Vector3().crossVectors(normal, x)
  const position = tl.clone().add(tr).add(br).add(bl).multiplyScalar(0.25).addScaledVector(normal, GLASS_LIFT)
  const quaternion = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, normal))
  return { position, quaternion, width, height }
}
