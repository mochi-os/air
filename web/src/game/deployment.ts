// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An aircraft's own parachute as it is drawn (tools/sr22 parachute.py): how far
// its canopy has filled at a time since the pull, and where each of its parts
// lies on the aircraft it holds. The model holds the filled canopy and a morph
// shape for each stage before it, so that a stage's share of the full width is
// the flight core's (world/games/air/flight/parachute.go).
import * as THREE from 'three'

import type { Parachute } from './airframes'

// Layout is the model's own data, written beside it.
export interface Layout {
  stages: [number, string][] // s from the pull at which the canopy stands in each shape, "full" the last
  ground: string // the shape it lies in once it has come down
  riser: number // m, from where the straps meet to where the lines do
  lines: number // m, from there to the hem, filled
  radius: number // m, of the hem, filled
  height: number // m, from where the lines meet to the crown, filled
  lanyard: number // m, from the bag to the rocket
  bag: number // m, its length
  drawn: number // m, from where the lines meet to the crown, drawn out and not yet filling
}

// stage is how much of each shape the canopy stands in a time after the pull:
// between two stages, some of both.
export function stage(layout: Layout, seconds: number): Record<string, number> {
  const { stages } = layout
  const next = stages.findIndex(([at]) => at > seconds)
  if (next === 0) return { [stages[0][1]]: 1 }
  if (next < 0) return { [stages[stages.length - 1][1]]: 1 }
  const [[from, before], [to, after]] = [stages[next - 1], stages[next]]
  const share = (seconds - from) / (to - from)
  return { [before]: 1 - share, [after]: share }
}

// stand puts every part of a parachute in a mix of its shapes. The filled one
// is the model as it lies, so what the others leave is its.
export function stand(root: THREE.Object3D, shares: Record<string, number>): void {
  root.traverse((part) => {
    const { morphTargetDictionary: shapes, morphTargetInfluences: weights } = part as THREE.Mesh
    if (shapes && weights) for (const [name, index] of Object.entries(shapes)) weights[index] = shares[name] ?? 0
  })
}

// row stands a parachute out in all its stages side by side, for the model
// viewer: drawn out behind its rocket and bag, filling, full, and on the ground.
export function row(model: THREE.Object3D, layout: Layout): THREE.Group {
  const group = new THREE.Group(), apart = 2.6 * layout.radius
  const shapes = [...layout.stages.map(([, name]) => name), layout.ground]
  shapes.forEach((name, i) => {
    const one = model.clone(true)
    stand(one, { [name]: 1 })
    const drawn = i === 0
    for (const part of ['parachute_rocket', 'parachute_bag']) {
      const loose = one.getObjectByName(part)
      if (!loose) continue
      loose.visible = drawn
      loose.position.y = layout.riser + layout.drawn + (part === 'parachute_bag' ? 0 : layout.bag + layout.lanyard)
    }
    one.position.x = i * apart
    if (name === layout.ground) {
      one.rotation.x = -Math.PI / 2 // its own y level and its z up, as it lies
      one.traverse((part) => {
        if (part.name.startsWith('parachute_strap_')) part.visible = false
      })
    }
    group.add(one)
  })
  return group
}

type Place = readonly [number, number, number]

// Fixing is where a parachute is stowed and held, from the aircraft's points
// file: m on the aircraft's own axes, forward, up and to starboard.
export interface Fixing {
  rocket: Place // where its rocket leaves
  straps: { left: Place; right: Place; aft: Place } // where each is fixed
  lip: Place // the fore edge of the opening it leaves by, which the rear strap bends over
  channel: { at: Place; out: Place }[] // the line the starboard strap lies along under the skin, from its fixing to the parachute, and the way out of the skin there; the port one is its mirror
}

// Rest is how it lies once the aircraft is down.
export interface Rest {
  seconds: number // since it came down
  up: THREE.Vector3 // the sky, on the aircraft's axes
  height: number // m, of the aircraft's datum over the ground
}

const UP = new THREE.Vector3(0, 1, 0)
const LAUNCH = new THREE.Vector3(-0.5, 0.866, 0) // the way its rocket leaves, guessed: up, and 30 degrees aft
const AWAY = 20 // m/s, how fast the spent rocket draws its bag on, and
const GONE = 2 // s, how long it is still drawn, both guessed
const CLEAR = 1.2 // m the straps meet beyond where the flight core has their pull while the rear one is short, along that pull, so that they clear the fuselage
const OVER = 0.4 // the least it rises for each metre it trails: over the fin
const SETTLE = 3.5 // s, how long the canopy takes to fall once nothing holds it full, guessed
const SIDE = 0.35 // how far aft it may fall for each metre away: to the side, or its riser would cross the tail
const SUNK = 0.01 // m under the skin a strap lies in its channel
const BOW = 0.3 // m a forward strap bows out from the cabin as it straightens
const ease = (x: number) => {
  const share = THREE.MathUtils.clamp(x, 0, 1)
  return share * share * (3 - 2 * share)
}

const _apex = new THREE.Vector3()
const _way = new THREE.Vector3()
const _lie = new THREE.Vector3()
const _from = new THREE.Vector3()
const _to = new THREE.Vector3()
const _out = new THREE.Vector3()
const _across = new THREE.Vector3()
const _turn = new THREE.Quaternion()
const _flat = new THREE.Quaternion()
const _basis = new THREE.Matrix4()

// apex is where the straps meet at a time from the pull, the lines leaving along
// way: at the rocket until they are drawn out, then on the line of the flight
// core's pull (Parachute.strapped).
export function apex(held: Parachute, fixing: Fixing, seconds: number, drawn: number, way: THREE.Vector3, out = new THREE.Vector3()): THREE.Vector3 {
  const loose = ease((seconds - held.cut) / held.drop)
  out.fromArray(held.short).lerp(_to.fromArray(held.long), loose).addScaledVector(way, CLEAR * (1 - loose))
  return seconds < drawn ? out.lerp(_to.fromArray(fixing.rocket), 1 - ease(seconds / drawn)) : out
}

// rigged is a parachute ready to hang on an aircraft: a copy of its model whose
// straps are pieces enough to bend where they must.
export function rigged(model: THREE.Object3D, fixing: Fixing): THREE.Object3D {
  const root = model.clone(true), along = fixing.channel.length
  for (const [side, count] of Object.entries({ left: along, right: along, aft: 2 })) {
    const name = `parachute_strap_${side}`, whole = root.getObjectByName(name) as THREE.Mesh | undefined
    if (!whole?.isMesh) continue
    const pieces = new THREE.InstancedMesh(whole.geometry, whole.material, count)
    pieces.name = name
    pieces.frustumCulled = false // its pieces lie far from its own place
    whole.parent!.add(pieces)
    whole.removeFromParent()
  }
  root.visible = false
  return root
}

// lay runs one piece of a strap from _from to _to, its flat side the way _out
// points.
function lay(pieces: THREE.InstancedMesh, i: number): void {
  _to.sub(_from)
  _across.crossVectors(_to, _out).normalize()
  _out.crossVectors(_across, _to).normalize()
  pieces.setMatrixAt(i, _basis.makeBasis(_across, _to, _out).setPosition(_from))
  pieces.instanceMatrix.needsUpdate = true
}

// laid stands a part of the model at a place, its y along the way, stretched by
// a share of its length.
function laid(part: THREE.Object3D | undefined, from: THREE.Vector3, turn: THREE.Quaternion, stretch = 1): void {
  if (!part) return
  part.position.copy(from)
  part.quaternion.copy(turn)
  part.scale.set(1, Math.max(stretch, 1e-3), 1)
}

// hang lays a parachute on its aircraft, whose axes its root shares: drawn out
// behind the rocket, filling, letting the aircraft down, and, given a rest,
// falling to the ground. trail is the way the air carries it, a unit vector on
// the aircraft's axes; torn, the share of it torn away, streams like cloth not
// yet filled.
export function hang(root: THREE.Object3D, layout: Layout, held: Parachute, fixing: Fixing, seconds: number, torn: number, trail: THREE.Vector3, rest: Rest | null = null): void {
  root.visible = seconds > 0
  if (!root.visible) return
  const part = (name: string) => root.getObjectByName(name)
  const drawn = layout.stages[0][0], reach = layout.riser + layout.drawn, pack = layout.bag + layout.lanyard
  const settled = rest ? ease(rest.seconds / SETTLE) : 0

  // the rocket goes out along its launch, and the air turns it aft as it goes
  _way.copy(LAUNCH).lerp(trail, ease(seconds / drawn))
  _way.y = Math.max(_way.y, OVER)
  _way.normalize()
  apex(held, fixing, seconds, drawn, _way, _apex)
  const rocket = seconds < drawn ? ((reach + pack) * seconds) / drawn : reach + pack + (seconds - drawn) * AWAY
  const bag = rocket - pack
  const paid = THREE.MathUtils.clamp(bag, 0, reach) // how far the riser and then the canopy are drawn out

  _turn.setFromUnitVectors(UP, _way)
  if (rest && settled > 0) {
    // it falls the way the air carries it, but to one side, clear of the cabin
    // and the tail, its riser from the parachute's bay to the ground
    const aft = THREE.MathUtils.clamp(trail.x, -SIDE, 0)
    _lie.set(aft, 0, (trail.z < 0 ? -1 : 1) * Math.sqrt(1 - aft * aft))
    _lie.addScaledVector(rest.up, -_lie.dot(rest.up)).normalize()
    _apex.lerp(_to.fromArray(fixing.rocket), settled)
    const above = THREE.MathUtils.clamp(rest.height + _apex.dot(rest.up), 0, layout.riser)
    _to.copy(_lie).multiplyScalar(Math.sqrt(layout.riser ** 2 - above ** 2)).addScaledVector(rest.up, -above).divideScalar(layout.riser)
    _way.lerp(_to, settled).normalize()
    _flat.setFromRotationMatrix(_basis.makeBasis(_across.crossVectors(_lie, rest.up), _lie, rest.up)) // as it lies: its y level and its z up
    _turn.slerp(_flat, settled)
  }

  // the canopy, with its lines, from the riser's end
  const canopy = part('parachute_canopy')
  if (canopy) {
    canopy.visible = paid > layout.riser
    laid(canopy, _from.copy(_apex).addScaledVector(_way, layout.riser), _turn)
    canopy.scale.setScalar(Math.max((paid - layout.riser) / layout.drawn, 1e-3))
    const shares = stage(layout, seconds), streaming = layout.stages[0][1]
    for (const name in shares) shares[name] *= (1 - torn) * (1 - settled)
    shares[streaming] = (shares[streaming] ?? 0) + torn * (1 - settled)
    if (settled > 0) shares[layout.ground] = settled
    stand(canopy, shares)
  }
  _turn.setFromUnitVectors(UP, _way)
  laid(part('parachute_riser'), _apex, _turn, Math.min(paid / layout.riser, 1))

  // the rocket and the bag it draws off, and the lanyard between them
  const spent = part('parachute_rocket'), load = part('parachute_bag'), flying = !rest && seconds < drawn + GONE
  if (spent) {
    spent.visible = flying
    laid(spent, _from.copy(_apex).addScaledVector(_way, rocket), _turn)
    spent.traverse((piece) => {
      if (((piece as THREE.Mesh).material as THREE.Material | undefined)?.name === 'line') piece.scale.y = THREE.MathUtils.clamp(rocket / layout.lanyard, 1e-3, 1)
    })
  }
  if (load) {
    load.visible = flying && bag > 0
    laid(load, _from.copy(_apex).addScaledVector(_way, bag), _turn)
  }

  // the rear strap runs from its fixing up through the opening, over its edge
  // where they meet ahead of it; the forward pair, once the lines pull them out
  // of the skin, lie along the fuselage to its top until the rear one lets out,
  // and then straight; slack, they lie along it again
  const aft = part('parachute_strap_aft') as THREE.InstancedMesh | undefined
  if (aft?.isInstancedMesh) {
    const [foot, lip] = [fixing.straps.aft, fixing.lip], out = _apex.y > lip[1]
    _lie.fromArray(foot).lerp(_apex, out ? (lip[1] - foot[1]) / (_apex.y - foot[1]) : 0.5)
    if (out) _lie.x = Math.min(_lie.x, lip[0] - 2 * SUNK)
    for (const piece of [0, 1]) {
      if (piece === 0) _from.fromArray(foot)
      else _from.copy(_lie)
      _to.copy(piece === 0 ? _lie : _apex)
      _out.set(1, 0, 0)
      lay(aft, piece)
    }
  }
  const taut = ease((seconds - held.cut) / held.drop) * (1 - settled), last = fixing.channel.length
  for (const side of ['left', 'right']) {
    const pieces = part(`parachute_strap_${side}`) as THREE.InstancedMesh | undefined
    if (!pieces?.isInstancedMesh) continue
    pieces.visible = seconds >= drawn
    if (!pieces.visible) continue
    const mirror = side === 'left' ? -1 : 1
    const point = (i: number, to: THREE.Vector3) => {
      if (i === last) return to.copy(_apex)
      const { at, out } = fixing.channel[i], [first] = fixing.channel
      _across.set(first.at[0], first.at[1], first.at[2] * mirror).lerp(_apex, i / last)
      return to.set(at[0] - out[0] * SUNK, at[1] - out[1] * SUNK, (at[2] - out[2] * SUNK) * mirror).lerp(_across, taut).addScaledVector(_out.set(out[0], out[1], out[2] * mirror), BOW * Math.sin(Math.PI * taut) * Math.sin((Math.PI * i) / last))
    }
    for (let i = 0; i < last; i++) {
      point(i, _from)
      point(i + 1, _to)
      const { out } = fixing.channel[i]
      _out.set(out[0], out[1], out[2] * mirror)
      lay(pieces, i)
    }
  }
}

// Slung is what the flight core, a pose or a recording says of one: seconds
// since its pull, and the share of it torn away.
export interface Slung {
  seconds: number
  torn: number
}

const LAG = 0.4 // s its lines take to follow the air as the aircraft turns, guessed
const STILL = 0.5 // m/s of air that holds nothing out
const _air = new THREE.Vector3()
const _back = new THREE.Quaternion()

// drift turns trail, the way the air carries a parachute on its aircraft's
// axes, after the aircraft's motion through the air, m/s in the world's, turn
// being its attitude there. One in still air stands over it.
export function drift(trail: THREE.Vector3, x: number, y: number, z: number, turn: THREE.Quaternion, dt: number): THREE.Vector3 {
  _air.set(-x, -y, -z)
  if (_air.lengthSq() < STILL * STILL) _air.copy(UP)
  _air.normalize().applyQuaternion(_back.copy(turn).invert())
  if (trail.lengthSq() === 0) return trail.copy(_air)
  trail.lerp(_air, 1 - Math.exp(-dt / LAG))
  return trail.lengthSq() < 1e-6 ? trail.copy(_air) : trail.normalize()
}

// ripped is the share of another aircraft's parachute that must be gone for it
// to go so fast through the air, m/s, once the parachute should have been full a
// while: no pose says it.
export function ripped(held: Parachute, seconds: number, speed: number): number {
  return seconds < held.full + 4 ? 0 : THREE.MathUtils.clamp(1 - (held.sink / Math.max(speed, held.sink)) ** 2, 0, 1)
}

// aside is how far the chase camera stands round from astern while a parachute
// streams there, radians: it would stand inside the canopy.
export function aside(held: Parachute, seconds: number): number {
  return seconds > 0 ? 1.2 * ease(seconds) * (1 - ease((seconds - held.cut - held.drop) / 3)) : 0
}

// slung reads a recording's Parachute, seconds and share, or none.
export function slung(text: string | undefined): Slung | null {
  const [seconds, torn] = (text ?? '').split('|').map(Number)
  return seconds > 0 ? { seconds, torn: torn || 0 } : null
}

// struck takes a parachute off its aircraft, and frees what it made of its own.
export function struck(root: THREE.Object3D | null | undefined): void {
  root?.removeFromParent()
  root?.traverse((piece) => {
    if ((piece as THREE.InstancedMesh).isInstancedMesh) (piece as THREE.InstancedMesh).dispose()
  })
}
