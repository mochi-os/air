// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The aircraft parked on a map's airfield and on the decks of the carriers. The
// flight core lists them (world games/air parked): what each is, where it stands
// and where its wreck lies, in the chart, or for a ship's in the frame of her deck.
// What becomes of them comes as reports, from single player's core or a match's
// server. Each type is drawn from a light model of its own (tools/parked), all of
// its aircraft in one place in the one call.
import * as THREE from 'three'
import { type Blaze } from './condition'
import { crowd, flames, type Puff, smoke } from './damage'

export const WHOLE = 0
export const BURNING = 1 // its fuel is alight
export const DESTROYED = 2 // blown up, and burnt out on its belly

type Place = [number, number, number]

export interface Berth {
  position: Place
  attitude: [number, number, number, number]
}
export interface Stand {
  name: string
  folded: boolean // its wings, and on some its tailplanes
  ship: string // the key of the ship whose deck it is on, '' on the airfield
  whole: Berth
  wreck: Berth
}
export interface Report {
  number: number // which of them, in the list's order
  status: number
  by: number // the slot whose weapon brought it to that, -1 for nobody's
  since: number // by the session's clock, s
}

// report reads one, null if it is none of theirs
export function report(value: unknown, count: number): Report | null {
  const r = value as Report | null
  if (!r || typeof r !== 'object' || !Number.isInteger(r.number) || r.number < 0 || r.number >= count) return null
  if (r.status !== WHOLE && r.status !== BURNING && r.status !== DESTROYED) return null
  if (!Number.isFinite(r.since)) return null
  return { number: r.number, status: r.status, by: Number.isInteger(r.by) ? r.by : -1, since: r.since }
}

// What a recording keeps of one is an object of this type at the places it stands
// and lies, written as the recording begins and again whenever it comes to worse,
// with a Condition: its report, timed from the sample it is on.
export const PARKED_KIND = 'Ground+Static'

export function written(r: Report, now: number): string {
  return JSON.stringify({ status: r.status, by: r.by, since: Math.round((r.since - now) * 10) / 10 })
}

// recorded reads its samples back as reports on the recording's clock
export function recorded(number: number, frames: readonly { time: number; properties: Record<string, string> }[], count: number): Report[] {
  return frames.flatMap(({ time, properties }) => {
    try {
      const said = properties.Condition ? (JSON.parse(properties.Condition) as Report) : null
      const r = said && report({ ...said, number, since: time + said.since }, count)
      return r ? [r] : []
    } catch {
      return []
    }
  })
}

const files = import.meta.glob<string>('../assets/*-parked{,-new}.glb', { query: '?url', import: 'default', eager: true })

// light is where a light model is, none in a build that lacks it
export function light(name: string): string | undefined {
  return files[`../assets/${name}-parked.glb`] ?? files[`../assets/${name}-parked-new.glb`]
}

// built is every light model, by its file's name
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// near is a light model as it stands close by, for the model viewer: a clone
// without its far shapes, its glass blended as the engine blends it (lot_paint)
export function near(scene: THREE.Object3D): THREE.Object3D {
  const jet = scene.clone(true)
  jet.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh) return
    if (FAR.some((f) => mesh.name.startsWith(f))) mesh.visible = false
    const material = mesh.material as THREE.Material
    if (material.name !== 'parked_glass') return
    const pane = material.clone()
    pane.setValues({ transparent: true, depthWrite: false, vertexColors: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor })
    pane.userData.glass = true // it reflects the viewer's sky (model.ts glazed)
    mesh.material = pane
  })
  return jet
}

const BURN = 900 // s a wreck burns, a guess: nobody comes to put it out
const FIERCE = 240 // s of them at its height
const SEEN = 40_000 // m: past this from the eye their smoke is not drawn
const SHOWN = 1.2 // reference pixels: an aircraft shorter than this is not drawn
const MOVED = 0.6 // reference pixels: a far shape serves where its faces are out by no more
const FAR = ['far_', 'dim_'] // what its parts are named, the nearer shape first
const CHAR = new THREE.Color(0.055, 0.05, 0.047) // what is left of the paint
const PLAIN = new THREE.Color(1, 1, 1)

// blazing is how fiercely one burns at a time, 0 to 1, and since when
export function blazing(told: readonly Report[], time: number): { fire: number; blaze: Blaze } | null {
  const lit = told.find((r) => r.status !== WHOLE && r.since <= time)
  if (!lit) return null
  const gone = told.find((r) => r.status === DESTROYED)
  const dark = (gone?.since ?? Infinity) + BURN
  const age = gone ? time - gone.since : -1
  const fire = age < 0 ? 0.35 : age > BURN ? 0 : Math.min(1, 1 - (0.85 * (age - FIERCE)) / (BURN - FIERCE))
  return { fire, blaze: { lit: lit.since, dark } }
}

// model is the light model one is drawn from: folded, its type has another
const model = (s: Stand) => (s.folded ? `${s.name}-folded` : s.name)

interface Type {
  name: string // its model's
  numbers: number[] // which of them are of it
  long: number // m
  high: number // m from its datum to the top of its body
  shown: boolean // its parts can be drawn: until then none are
  shapes: { moved: number; parts: THREE.InstancedMesh[] }[] // the nearest first, and how far each one's faces are out, m
  cast: THREE.InstancedMesh[]
}

const parts = (type: Type) => type.shapes.flatMap((s) => s.parts)

const _matrix = new THREE.Matrix4()
const _place = new THREE.Vector3()
const _turn = new THREE.Quaternion()
const _one = new THREE.Vector3(1, 1, 1)

function berthed(b: Berth): THREE.Matrix4 {
  return _matrix.compose(_place.fromArray(b.position), _turn.fromArray(b.attitude), _one)
}

// lost is whether a wreck is without a part: it lies on its belly, its legs
// under it, its glass gone and its lettering burnt off
const lost = (part: string) => !part.endsWith('body')

// note adds a report to those held of the same aircraft, and answers whether it was worse than them all
function note(told: Map<number, Report[]>, r: Report): boolean {
  const list = told.get(r.number) ?? []
  if (list.some((held) => held.status >= r.status)) return false
  told.set(r.number, [...list, r])
  return true
}

// Parked is those that stand in one place, a ship's deck or the airfield, by their
// numbers among them all
export class Parked {
  readonly group = new THREE.Group() // laid in the chart, or on the ship at her deck
  readonly middle = new THREE.Vector3() // where the first of them stands, near enough to all
  private readonly numbers: number[]
  private readonly types = new Map<string, Type>()
  private readonly live = new Map<number, Report[]>() // what each has come to, in order
  private told = this.live // that, or while a recording is replayed what it says
  private drawn = '' // what the parts are laid out for

  constructor(readonly stands: readonly Stand[], readonly ship = '') {
    this.group.name = 'parked'
    this.numbers = stands.flatMap((s, n) => (s.ship === ship ? [n] : []))
    if (this.numbers.length) this.middle.fromArray(stands[this.numbers[0]].whole.position)
  }

  // names is the light models they are drawn from
  get names(): string[] {
    return [...new Set(this.numbers.map((n) => model(this.stands[n])))]
  }

  // each calls something with every one here
  each(f: (number: number, stand: Stand) => void) {
    for (const n of this.numbers) f(n, this.stands[n])
  }

  has(number: number): boolean {
    return this.numbers.includes(number)
  }

  // take notes a report, and answers whether it told anything new
  take(r: Report): boolean {
    return note(this.live, r)
  }

  // forget has them all whole again
  forget() {
    this.live.clear()
  }

  // replay has them as a recording's reports leave them, until it is given none
  replay(reports: readonly Report[] | null) {
    this.told = reports ? new Map() : this.live
    for (const r of reports ?? []) note(this.told, r)
  }

  status(number: number, time = Infinity): number {
    return (this.told.get(number) ?? []).reduce((most, r) => (r.since <= time ? Math.max(most, r.status) : most), WHOLE)
  }

  // reports is what this flight has been told, whatever is being replayed
  reports(): Report[] {
    return [...this.live.values()].flat()
  }

  // destroyed is how many of them a slot's weapons have, in this flight
  destroyed(slot: number): number {
    return this.reports().filter((r) => r.status === DESTROYED && r.by === slot).length
  }

  // berth is where one stands or lies at a time, and place its middle there, in the group's frame
  berth(number: number, time = Infinity): Berth {
    const s = this.stands[number]
    return this.status(number, time) === DESTROYED ? s.wreck : s.whole
  }

  place(number: number, time = Infinity): THREE.Vector3 {
    return new THREE.Vector3().fromArray(this.berth(number, time).position)
  }

  // long is how long its type is, m
  long(number: number): number {
    return this.types.get(model(this.stands[number]))?.long || 16
  }

  // dress hangs a light model on where its aircraft stand, unseen until it is
  // shown. finish makes each of its paints the engine's, and caster is what the
  // shape that throws their shadows is named by, the near one's unless it is
  // given. It answers its parts, what casts and the corners of the boxes round them.
  dress(name: string, scene: THREE.Object3D, finish: (material: THREE.Material) => THREE.Material, caster = ''): { parts: THREE.InstancedMesh[]; cast: THREE.InstancedMesh[]; tops: number[][] } {
    const numbers = this.numbers.filter((n) => model(this.stands[n]) === name)
    const box = new THREE.Box3()
    const type: Type = { name, numbers, long: 0, high: 0, shown: false, shapes: [{ moved: 0, parts: [] }, ...FAR.map(() => ({ moved: Infinity, parts: [] }))], cast: [] }
    scene.updateMatrixWorld(true)
    scene.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      const laid = (material: THREE.Material) => {
        const made = new THREE.InstancedMesh(mesh.geometry, material, numbers.length)
        made.name = mesh.name
        made.count = 0
        made.castShadow = made.receiveShadow = false
        return made
      }
      const part = laid(finish(mesh.material as THREE.Material))
      part.visible = false
      for (let k = 0; k < numbers.length; k++) {
        part.setMatrixAt(k, berthed(this.stands[numbers[k]].whole))
        part.setColorAt(k, PLAIN) // there from the first, for paint is compiled with it or without
      }
      this.group.add(part)
      const shape = type.shapes[FAR.findIndex((f) => mesh.name.startsWith(f)) + 1]
      shape.parts.push(part)
      if (mesh.name === `${caster}body` || mesh.name === `${caster}legs`) {
        const shadow = laid(mesh.material as THREE.Material)
        shadow.frustumCulled = false
        type.cast.push(shadow)
      }
      if (shape !== type.shapes[0]) {
        shape.moved = mesh.userData.moved ?? Infinity
        return
      }
      if (mesh.name !== 'body' && mesh.name !== 'legs') return
      mesh.geometry.computeBoundingBox()
      box.union(mesh.geometry.boundingBox!)
      if (mesh.name === 'body') type.high = mesh.geometry.boundingBox!.max.y
    })
    type.long = box.max.x - box.min.x
    this.types.set(name, type)
    const tops: number[][] = []
    for (const n of numbers) {
      berthed(this.stands[n].whole)
      for (let k = 0; k < 8; k++) tops.push(new THREE.Vector3(k & 1 ? box.max.x : box.min.x, k & 2 ? box.max.y : box.min.y, k & 4 ? box.max.z : box.min.z).applyMatrix4(_matrix).toArray())
    }
    return { parts: parts(type), cast: type.cast, tops }
  }

  // show has a type drawn from here on
  show(name: string) {
    const type = this.types.get(name)
    if (!type) return
    type.shown = true
    for (const part of parts(type)) part.visible = true
    this.drawn = ''
  }

  // clear takes every part away again
  clear() {
    for (const type of this.types.values())
      for (const part of [...parts(type), ...type.cast]) {
        part.removeFromParent()
        part.dispose()
      }
    this.types.clear()
    this.drawn = ''
  }

  // look lays the parts out for an eye in the group's frame, seeing size reference
  // pixels to a radian, at a time, and answers whether what casts has changed.
  look(eye: THREE.Vector3, size: number, time = Infinity): boolean {
    let key = ''
    const states = new Map<number, { wreck: boolean; stage: number }>()
    this.each((n, s) => {
      const type = this.types.get(model(s))
      if (!type?.shown) return
      const wreck = this.status(n, time) === DESTROYED
      const away = Math.max(1, eye.distanceTo(_place.fromArray(s.whole.position)))
      const serve = type.shapes.filter((s) => (s.moved / Math.max(1, away - type.long / 2)) * size < MOVED) // the near one always does
      const stage = (type.long / away) * size < SHOWN ? type.shapes.length : serve.length - 1
      key += `${n}${wreck ? 'w' : 's'}${stage},`
      states.set(n, { wreck, stage })
    })
    if (key === this.drawn) return false
    const cast = key.replace(/\d,/g, '') !== this.drawn.replace(/\d,/g, '')
    this.drawn = key
    for (const type of this.types.values()) {
      if (!type.shown) continue
      for (const [stage, shape] of type.shapes.entries())
        for (const part of shape.parts) this.lay(part, type, (n) => (states.get(n)!.stage === stage ? states.get(n)!.wreck : null))
      if (cast) for (const part of type.cast) this.lay(part, type, (n) => states.get(n)!.wreck)
    }
    return cast
  }

  private lay(part: THREE.InstancedMesh, type: Type, wreck: (number: number) => boolean | null) {
    part.count = 0
    for (const n of type.numbers) {
      const burnt = wreck(n)
      if (burnt === null || (burnt && lost(part.name))) continue
      part.setMatrixAt(part.count, berthed(burnt ? this.stands[n].wreck : this.stands[n].whole))
      if (part.instanceColor) part.setColorAt(part.count, burnt ? CHAR : PLAIN)
      part.count++
    }
    part.instanceMatrix.needsUpdate = true
    if (part.instanceColor) part.instanceColor.needsUpdate = true
    part.computeBoundingSphere() // of those laid: an empty one is not drawn
  }

  // burn adds the smoke and the flames of those alight at a time to smokes and
  // tongues, and calls lit with each fire's place and size. eye is in the group's
  // frame, and path has where a place in it was at a time, in the frame drawn in,
  // null once the sea was over it; blows is the wind there, and detail the effects
  // setting's.
  burn(time: number, eye: THREE.Vector3, path: (time: number, at: Place) => Place | null, blows: (at: { x: number; y: number; z: number }) => { x: number; z: number }, detail: number, smokes: Puff[], tongues: Puff[], lit: (at: readonly number[], wide: number, fire: number) => void) {
    const fires = [...this.told].flatMap(([n, told]) => {
      const burning = blazing(told, time)
      return burning ? [{ n, ...burning }] : []
    })
    if (!fires.length) return
    const crowded = crowd(fires.map((f) => f.blaze), time)
    for (const { n, fire, blaze } of fires) {
      const wide = Math.max(2.5, 0.27 * this.long(n) * (this.status(n, time) === DESTROYED ? 1 : 0.6))
      _place.copy(this.place(n, time))
      const away = eye.distanceTo(_place)
      if (away > SEEN) continue
      _place.y += (this.types.get(model(this.stands[n]))?.high ?? 1) * 0.5
      const here = _place.toArray(), at = path(time, here), before = path(time - 1, here)
      if (!at) continue
      const wind = blows({ x: at[0], y: at[1], z: at[2] })
      const number = 900 + n, source = { region: 0, at: here, wide } // numbers the ships' fires do not reach
      const some = detail * (away > 8000 ? 0.5 : 1)
      smoke(source, number, Math.max(0.05, fire), blaze, time, path, wind, some, smokes, crowded)
      if (fire <= 0) continue
      flames(source, number, fire, time, at, before ? { x: wind.x + before[0] - at[0], z: wind.z + before[2] - at[2] } : wind, some, tongues) // over a deck under way they lean by the wind across it
      lit(at, wide, fire)
    }
  }
}
