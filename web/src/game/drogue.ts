// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A jet's braking parachute as it is drawn: streamed from the tail on landing,
// filling, and, once let go, falling to the runway. The flight core flies it
// (world/games/air/flight/rollout.go) and keeps its two values in the third
// engine's slot; an aircraft's own parachute, which lets the whole of it down,
// is deployment.ts's.
import * as THREE from 'three'

import { STATE } from './flight'

// Layout is the model's own data, written beside it (tools/typhoon parachute.py).
export interface Layout {
  stages: [number, string][] // s from the call at which it stands in each shape, "full" the last
  ground: string // the shape it lies in once it has been let go
  strap: number // m, from the jet to where the lines meet
  lines: number // m, from there to the hem
  radius: number // m, of the hem, filled
  crown: number // m, from the jet to the crown, filled
  drawn: number // m, from the jet to the crown, drawn out and not yet filling
}

// Streamed is what the core, a pose or a recording says of one: the seconds
// since it was called out, 0 for one still packed, and whether it is let go.
export interface Streamed {
  seconds: number
  gone: boolean
}

export const streamed = (state: ArrayLike<number>): Streamed => ({ seconds: state[STATE.engine + 4], gone: state[STATE.engine + 5] > 0 })

// told and heard write one to a recording and read it back.
export const told = (one: Streamed): string => `${Math.round(one.seconds * 100) / 100}|${one.gone ? 1 : 0}`
export function heard(text: string | undefined): Streamed | null {
  const [seconds, gone] = (text ?? '').split('|').map(Number)
  return seconds > 0 ? { seconds, gone: gone > 0 } : null
}

// follow carries one on from a recording's samples, which come a few times a
// second, so that it fills smoothly between them.
export function follow(was: Streamed | null, sample: Streamed | null, dt: number): Streamed | null {
  if (!sample || !was || sample.gone || was.gone) return sample
  const on = was.seconds + dt
  return on >= sample.seconds && on < sample.seconds + SAMPLE ? { seconds: on, gone: false } : sample
}
const SAMPLE = 0.5 // s, the most two samples stand apart

// shares is how much of each shape it stands in a time after the call: between
// two stages, some of both.
export function shares(layout: Pick<Layout, 'stages'>, seconds: number): Record<string, number> {
  const { stages } = layout
  const next = stages.findIndex(([at]) => at > seconds)
  if (next === 0) return { [stages[0][1]]: 1 }
  if (next < 0) return { [stages[stages.length - 1][1]]: 1 }
  const [[from, before], [to, after]] = [stages[next - 1], stages[next]]
  const share = (seconds - from) / (to - from)
  return { [before]: 1 - share, [after]: share }
}

// stand puts every part of it in a mix of its shapes. The filled one is the
// model as it lies, so what the others leave is its.
export function stand(root: THREE.Object3D, mix: Record<string, number>): void {
  root.traverse((part) => {
    const { morphTargetDictionary: shapes, morphTargetInfluences: weights } = part as THREE.Mesh
    if (shapes && weights) for (const [name, index] of Object.entries(shapes)) weights[index] = mix[name] ?? 0
  })
}

// LIMP is the speed through the air, m/s, at which the filled canopy pulls no
// harder than it weighs, guessed from some 30 kg: slower than a few times this
// it hangs below its line, and let go it falls at about this.
const LIMP = 6
const CLEAR = 0.1 // m over the ground its hem is held by the air spilling under it, guessed
const LAG = 0.3 // s its line takes to follow the air as the jet turns, guessed
const UP = new THREE.Vector3(0, 1, 0)
const hemmed = (layout: Layout) => layout.strap + Math.sqrt(layout.lines ** 2 - layout.radius ** 2) // m from the jet to the hem's plane, filled

// lie turns way, the unit vector in the world its line runs along, after the
// air it is drawn through, m/s: astern, a little down as it slows, and never so
// low that the canopy is drawn through the ground, the jet's fixing standing
// height metres over it.
export function lie(way: THREE.Vector3, layout: Layout, air: THREE.Vector3, height: number, seconds: number, dt: number): THREE.Vector3 {
  const speed = air.length()
  if (speed > 0.5) {
    _to.copy(air).divideScalar(speed)
    _to.y -= Math.min((LIMP / speed) ** 2, 1)
    _to.normalize()
    if (way.lengthSq() < 0.5) way.copy(_to)
    else way.lerp(_to, 1 - Math.exp(-dt / LAG)).normalize()
  }
  const [[drawn]] = layout.stages, [full] = layout.stages[layout.stages.length - 1]
  const radius = layout.radius * THREE.MathUtils.smoothstep(seconds, drawn, full) + CLEAR
  const hem = hemmed(layout), reach = Math.hypot(hem, radius)
  const least = Math.atan2(radius, hem) + Math.asin(THREE.MathUtils.clamp(-height / reach, -1, 0))
  const level = Math.hypot(way.x, way.z)
  if (Math.atan2(way.y, level) < least && level > 1e-6) {
    const across = Math.cos(least) / level
    way.set(way.x * across, Math.sin(least), way.z * across)
  }
  return way
}

// hang lays it along a way, a unit vector on the axes of what holds it, from
// the place its line is made fast: paid out, filling, full. up is the way its
// top faces there.
export function hang(root: THREE.Object3D, layout: Layout, fixing: readonly number[], seconds: number, way: THREE.Vector3, up: THREE.Vector3 = UP): void {
  root.visible = seconds > 0
  if (!root.visible) return
  _across.crossVectors(up, way).normalize()
  _top.crossVectors(way, _across)
  root.quaternion.setFromRotationMatrix(_basis.makeBasis(_top, way, _across))
  root.position.set(fixing[0], fixing[1], fixing[2])
  const paid = THREE.MathUtils.clamp(seconds / layout.stages[0][0], 0, 1)
  root.scale.set(1, Math.max(paid * (2 - paid), 1e-3), 1) // drawn out quickly at first
  stand(root, shares(layout, seconds))
}

// Dropped is one let go: it stands in the scene by itself, slows in the air as
// its canopy does, collapses, and lies where it comes down.
export interface Dropped {
  root: THREE.Object3D
  layout: Layout
  velocity: THREE.Vector3 // m/s in the world
  way: THREE.Vector3 // its line, in the world
  mix: Record<string, number> // the shapes it stood in as it was let go
  since: number // s
}

export const LIES = 120 // s one lies on the ground before it is cleared away
const FALLS = 1.4 // s a canopy takes to collapse, guessed
const GRAVITY = 9.81

// drop takes a jet's parachute as it hangs and leaves it in the scene: a copy,
// so that the jet keeps its own for its next life.
export function drop(root: THREE.Object3D, layout: Layout, seconds: number, velocity: THREE.Vector3): Dropped {
  root.updateWorldMatrix(true, false)
  const left = root.clone(true)
  left.visible = true
  root.matrixWorld.decompose(left.position, left.quaternion, left.scale)
  return { root: left, layout, velocity: velocity.clone(), way: new THREE.Vector3(0, 1, 0).applyQuaternion(left.quaternion), mix: shares(layout, seconds), since: 0 }
}

// fall carries one on by dt through air moving at wind, over ground whose height
// is asked at a place, and says whether it is still to be drawn.
export function fall(one: Dropped, wind: { x: number; y: number; z: number }, ground: (x: number, z: number) => number, dt: number): boolean {
  one.since += dt
  const { root, velocity: v, way } = one, share = THREE.MathUtils.smoothstep(one.since, 0, FALLS)
  // its canopy leads as the air stops it: the same drag that held the jet, on its own weight
  _to.set(v.x - wind.x, v.y - wind.y, v.z - wind.z)
  const drag = (GRAVITY * _to.length()) / LIMP ** 2
  v.addScaledVector(_to, -drag * dt / (1 + drag * dt))
  v.y -= GRAVITY * dt
  root.position.addScaledVector(v, dt)
  const under = ground(root.position.x, root.position.z)
  if (root.position.y <= under) {
    root.position.y = under
    v.set(0, 0, 0)
  }
  // and its line comes down level, its canopy no lower than what still stands of it
  const hem = hemmed(one.layout)
  const rise = Math.max(way.y * (1 - share), (one.layout.radius * (1 - share) - (root.position.y - under)) / hem)
  _way.set(way.x, 0, way.z)
  if (_way.lengthSq() < 1e-6) _way.set(1, 0, 0)
  _way.normalize()
  _way.y = Math.min(rise, 1)
  _way.normalize()
  _across.crossVectors(UP, _way).normalize()
  _top.crossVectors(_way, _across)
  root.quaternion.setFromRotationMatrix(_basis.makeBasis(_top, _way, _across))
  const mix: Record<string, number> = { [one.layout.ground]: share }
  for (const [name, part] of Object.entries(one.mix)) mix[name] = part * (1 - share)
  stand(root, mix)
  return one.since < LIES
}

const _to = new THREE.Vector3()
const _way = new THREE.Vector3()
const _across = new THREE.Vector3()
const _top = new THREE.Vector3()
const _basis = new THREE.Matrix4()
