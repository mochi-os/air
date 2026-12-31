// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import { airframe } from './airframes'
import { built, flown, type Kind, outfit } from './hang'
import { carriage, CONTACTS, type Jet, type Nozzle, type Points, row, swing, value, vector } from './su57'

const degrees = (n: number) => (n * Math.PI) / 180
const jet = (stabL: number, stabR: number, pressure = 0, rudder = 0, toe = 0): Jet => ({
  surfaces: { stabL: degrees(stabL), stabR: degrees(stabR), rudder: degrees(rudder) },
  toe: degrees(toe),
  pressure,
})
const both = (j: Jet) => [vector(j, 'left'), vector(j, 'right')].map((v) => +((v * 180) / Math.PI).toFixed(3))

// The flight core's own sharing (su57.go Nozzle), so that what is drawn is what flies.
describe('vector', () => {
  it('turns both together with the tailplanes, whole when slow and a third as far fast', () => {
    expect(both(jet(-10, -10))).toEqual([-11, -11])
    expect(both(jet(-10, -10, 1e5))).toEqual([-3.63, -3.63])
    expect(both(jet(30, 30))).toEqual([16, 16])
  })
  it('turns them apart to roll and with the fins', () => {
    expect(both(jet(5, -5))).toEqual([5, -5])
    expect(both(jet(0, 0, 0, 20))).toEqual([-6, 6])
  })
  it('stands straight where a jet sends no surfaces', () => {
    expect(both({ toe: 0, pressure: 0 })).toEqual([0, 0])
  })
})

describe('value', () => {
  it('sets each nozzle as a share of its travel', () => {
    expect(value('vector.left', jet(30, 30))).toBe(1)
    expect(value('vector.right', jet(-8, 0))).toBeCloseTo((1.1 * -4 + 4) / 16, 9) // the pitch its tailplanes' mean asks, less their difference
  })
  it('turns the fins whole, together for yaw and apart to brake', () => {
    expect(value('rudder.left', jet(0, 0, 0, 10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.right', jet(0, 0, 0, 10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.left', jet(0, 0, 0, 0, -25))).toBeCloseTo(degrees(25), 9)
    expect(value('rudder.right', jet(0, 0, 0, 10, -25))).toBeCloseTo(degrees(-15), 9)
    expect(value('rudder.left', jet(0, 0, 0, 10, -25))).toBeCloseTo(degrees(25), 9)
  })
  it('droops the root extensions with the leading edge flaps, never up', () => {
    const slats = (slat: number): Jet => ({ ...jet(0, 0), surfaces: { stabL: 0, stabR: 0, rudder: 0, slat: degrees(slat) } })
    expect(value('extension', slats(12))).toBeCloseTo(degrees(12), 9)
    expect(value('extension', slats(-3))).toBe(0)
    expect(value('extension', jet(0, 0))).toBe(0)
  })
  it('opens each bay and swings out each rail by its name', () => {
    const open: Jet = { ...jet(0, 0), bays: { 'main.aft': 0.5, 'left.rail': 1 }, launchers: { 'main.forward.left': 2 } }
    expect(value('bay.main.aft', open)).toBe(0.5)
    expect(value('bay.left.rail', open)).toBe(1)
    expect(value('bay.left.door', open)).toBe(0)
    expect(value('launcher.main.forward.left', open)).toBe(1)
  })
  it('leaves the drives the engine knows to it', () => {
    for (const drive of ['stabilator.left', 'slat', 'rudder', 'gear.main', 'nozzle', 'load']) expect(value(drive, jet(5, 5)), drive).toBeUndefined()
  })
})

describe('swing', () => {
  const nozzles: Record<string, Nozzle> = {
    left: { exit: [-6, 0, -1.4], hinge: [-5, 0, -1.4], axis: [0, 0.5, 0.866] },
    right: { exit: [-6, 0, 1.4], hinge: [-5, 0, 1.4], axis: [0, -0.5, 0.866] },
  }
  const rig = () => ({ flames: [new THREE.Object3D(), new THREE.Object3D()], exits: [new THREE.Vector3(), new THREE.Vector3()] })
  const aft = (o: THREE.Object3D) => new THREE.Vector3(1, 0, 0).applyQuaternion(o.quaternion)
  it('leaves a straight nozzle\'s flame at its exit, pointing aft', () => {
    const r = rig()
    swing(r, nozzles, [0, 0])
    expect(r.exits[0].distanceTo(new THREE.Vector3(-6, 0, -1.4))).toBeLessThan(1e-9)
    expect(aft(r.flames[0]).x).toBeCloseTo(-1, 9)
  })
  it('carries both down and together, mirrored, with exhaust down positive', () => {
    const r = rig()
    swing(r, nozzles, [degrees(16), degrees(16)])
    expect(r.exits[0].y).toBeLessThan(-0.2)
    expect(r.exits[0].z).toBeGreaterThan(-1.4)
    expect(r.exits[1].y).toBeCloseTo(r.exits[0].y, 9)
    expect(r.exits[1].z).toBeCloseTo(-r.exits[0].z, 9)
    expect(aft(r.flames[1]).y).toBeLessThan(-0.2)
    expect(r.flames[1].position.distanceTo(r.exits[1])).toBe(0)
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const parts = carriage({
    nozzles: {},
    hardpoints: {
      1: { parts: ['bay_left_rail'], rounds: { bay_left_rail: seat('r74m2') } },
      2: { parts: ['launcher_main_forward_left'], rounds: { launcher_main_forward_left: seat('r77m') } },
    },
  } as unknown as Points)
  it('puts each station\'s missile on its own rail or launcher', () => {
    expect(parts).toEqual({
      r74m21: { parts: ['bay_left_rail'], round: { part: 'bay_left_rail', kind: 'r74m2' } },
      r77m2: { parts: ['launcher_main_forward_left'], round: { part: 'launcher_main_forward_left', kind: 'r77m' } },
    })
  })
  it('hangs either heavy missile from the forward launcher\'s own hooks, without the adapter an R-77M needs', () => {
    const own = carriage({
      nozzles: {},
      hardpoints: { 5: { parts: ['launcher'], rounds: { launcher: { ...seat('r77m'), parts: ['adapter'] }, hooks: { ...seat('kh58'), kinds: ['kh58', 'kh69'] } } } },
    } as unknown as Points)
    expect(own).toEqual({
      r77m5: { parts: ['launcher', 'adapter'], round: { part: 'launcher', kind: 'r77m' } },
      kh585: { parts: ['launcher'], round: { part: 'hooks', kind: 'kh58' } },
      kh695: { parts: ['launcher'], round: { part: 'hooks', kind: 'kh69' } },
    })
  })
  it('flies them as themselves, whichever class the round is', () => {
    expect(flown('9m', parts)).toBe('r74m2')
    expect(flown('120c', parts)).toBe('r77m')
    expect(flown('120c')).toBe('aim120c')
  })
})

// Each heavy missile's own model, where this tree has one.
describe.skipIf(!built.kh58 || !built.kh69)('the heavy missiles', () => {
  const seat = (kind: string) => ({ kind, mount: [2, 0.1, 0.2], forward: [1, 0, 0], up: [0, 1, 0] })
  it('are carried folded', () => {
    for (const kind of ['kh58', 'kh69'] as Kind[]) {
      const own = built[kind]!.points
      const folds = Object.entries(own.joints ?? {}).filter(([, joint]) => joint.drive === 'fold')
      expect(folds.length, kind).toBeGreaterThan(1)
      const model = new THREE.Group()
      for (const [name] of folds) model.add(Object.assign(new THREE.Object3D(), { name }))
      const jet = new THREE.Group()
      const hooks = Object.assign(new THREE.Object3D(), { name: 'hooks' })
      jet.add(hooks)
      const hardpoints = { 5: { parts: [], rounds: { hooks: seat(kind) } } }
      const parts = carriage({ nozzles: {}, hardpoints } as unknown as Points)
      outfit(jet, { 5: { fixture: 'ejector', stores: [kind] } }, { [kind]: model }, { stores: [], hardpoints, mounts: { [kind]: own.points.mount }, carriage: { aircraft: 'su57', parts } }, true)
      expect(hooks.children, kind).toHaveLength(1)
      for (const [name, joint] of folds) expect(2 * Math.acos(Math.min(Math.abs(hooks.getObjectByName(name)!.quaternion.w), 1)), `${kind} ${name}`).toBeCloseTo(Math.abs(joint.keys[joint.keys.length - 1][1]), 6)
    }
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as {
    gear: Record<'nose' | 'left' | 'right', { standing: number[]; radius: number }>
    lights: Record<string, unknown>
    nozzles: Record<string, Nozzle>
  }
  it('stands its legs over the physics\' own contacts', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].standing[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].standing[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
    }
  })
  it("gives its distant models its paint's own gloss, or they go dull as they take over", () => {
    expect(row!.shine).toEqual({ roughness: 0.56, metalness: 0 }) // the means of its surface map
  })
  it('has every light and nozzle the engine hangs something on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
    for (const side of ['left', 'right']) for (const key of ['exit', 'hinge', 'axis'] as const) expect(points.nozzles[side][key], `${side} ${key}`).toHaveLength(3)
  })
  it('has a drive for the doors and the rail of every bay the server opens, and no other bay', () => {
    const joints = Object.values(row!.exterior.points.joints as Record<string, { drive?: string }>), drives = joints.flatMap((j) => (j.drive?.startsWith('bay.') ? [j.drive] : []))
    const opened = (airframe('su57').bays ?? []).flatMap(({ name, extend }) => (extend ? [`bay.${name}.door`, `bay.${name}.rail`] : [`bay.${name}`]))
    expect(opened).toHaveLength(6)
    expect(new Set(drives)).toEqual(new Set(opened))
  })
  it('opens the parachutes’ door as they are called out', () => {
    expect(value('parachute', jet(1, 1))).toBe(0)
    expect(value('parachute', { ...jet(1, 1), parachute: 3 })).toBe(1)
    expect(row!.exterior.points.points.parachute).toHaveLength(3)
    expect(row!.drogue?.layout.stages.slice(-1)[0]?.[1]).toBe('full')
  })
  it('answers every drive of its own', () => {
    const own = Object.values(row!.exterior.points.joints as Record<string, { drive?: string }>).flatMap((j) => (j.drive && /^(vector|rudder|extension|bay|launcher|parachute)/.test(j.drive) ? [j.drive] : []))
    expect(new Set(own).size).toBeGreaterThan(12)
    for (const drive of own) expect(value(drive, jet(1, 1)), drive).toBeTypeOf('number')
  })
})
