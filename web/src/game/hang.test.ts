// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { closeSync, existsSync, openSync, readdirSync, readFileSync, readSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import points from '../assets/fa18c.json'
import { airframe } from './airframes'
import { pose as swing, rig, type Joint } from './joints'
import { braced, built as models, closed, falls, grip, KINDS, needed, outfit, owned, parts, place, pose, RACKS, rounds, seat, within, type Fittings, type Hardpoint, type Points } from './hang'
import { departed, entries, fitting, hardware, jammed, jettison, joined, left, mask, masked, normalize, ORDNANCE, order, place_of, PRESETS, resolve, seized, sequence, SHOWCASE, standard, throws, type Fitment } from './stores'
import { measured } from './wreckage'

const close = (a: number, b: number) => expect(a).toBeCloseTo(b, 6)

describe('rounds', () => {
  it('hangs each round on the rail that suits it (claude/plans/air-fa18c.md #9)', () => {
    expect(rounds(9, { fixture: 'rail', stores: ['9m'] })).toEqual([{ name: '9m9', part: 'rail_9', kind: 'aim9m' }])
    expect(rounds(2, { fixture: 'twin', stores: ['9m', '120c'] })).toEqual([
      { name: '9m2a', part: 'rail_2a', kind: 'aim9m' },
      { name: '120c2b', part: 'launcher_2b', kind: 'aim120c' },
    ])
    expect(rounds(8, { fixture: 'rail', stores: ['9m'] })).toEqual([{ name: '9m8a', part: 'rail_8a', kind: 'aim9m' }])
    expect(rounds(8, { fixture: 'rail', stores: ['120c'] })).toEqual([{ name: '120c8', part: 'rack_8', kind: 'aim120c' }])
    expect(rounds(3, { fixture: 'pylon', stores: ['120c'] })).toEqual([{ name: '120c3', part: 'rack_3', kind: 'aim120c' }])
    expect(rounds(6, { fixture: 'rail', stores: ['120c'] })).toEqual([{ name: '120c6', part: 'ejector_6', kind: 'aim120c' }])
    expect(rounds(7, { fixture: 'pylon', stores: ['tank'] })).toEqual([])
  })
  it('hangs a bomb on its pylon\'s BRU-32, and nowhere else', () => {
    expect(rounds(2, { fixture: 'pylon', stores: ['blu111'] })).toEqual([{ name: 'blu1112', part: 'ejector_2', kind: 'blu111' }])
    expect(rounds(8, { fixture: 'pylon', stores: ['blu111'] })).toEqual([{ name: 'blu1118', part: 'ejector_8', kind: 'blu111' }])
    expect(rounds(5, { fixture: 'pylon', stores: ['blu117'] })).toEqual([{ name: 'blu1175', part: 'ejector_5', kind: 'blu117' }])
    // a loadout not normalized: a twin rail carries no BRU-32 bomb
    expect(rounds(3, { fixture: 'twin', stores: ['blu111', ''] })).toEqual([])
  })
})

// A BRU-33 hangs from its pylon's BRU-32 as a bomb does and holds a store on each side, the outboard one named c.
const RACK: Points = {
  points: { length: 1.78, mount: [0.0127, 0.078, 0], seats: { left: { top: [0, -0.09, -0.3], forward: [1, 0, 0], up: [0, 0.99619, 0.08716] }, right: { top: [0.025, -0.09, 0.3], forward: [1, 0, 0], up: [0, 0.99619, -0.08716] } } },
  joints: { brace_left: { axis: [0, -1, 0], motion: 'slide', drive: 'braces.left', keys: [[0, 0], [0.6, 0.06]] }, brace_right: { axis: [0, -1, 0], motion: 'slide', drive: 'braces.right', keys: [[0, 0], [0.6, 0.06]] } },
} as unknown as Points
const given = (run: () => void) => {
  const was = models.bru33
  models.bru33 = { url: '', points: RACK }
  try { run() } finally { if (was) models.bru33 = was; else delete models.bru33 }
}

// The targeting pod hangs by its top, which the points file of the pylon that holds it off the left cheek puts on each
// station that takes it.
const PYLON: Points = {
  points: { length: 2.04, mount: [0, 0.2032, 0], stations: { 4: { top: [-0.3556, -0.43135, -1.3021], forward: [1, 0, 0], up: [0, 0.93969, 0.34202] }, 5: { top: [1.50622, -0.70358, 0], forward: [1, 0, 0], up: [0, 1, 0] } } },
  joints: {},
} as unknown as Points
const podded = (run: () => void) => {
  const was = models['litening-pylon']
  models['litening-pylon'] = { url: '', points: PYLON }
  try { run() } finally { if (was) models['litening-pylon'] = was; else delete models['litening-pylon'] }
}
const LITENING = { fixture: 'litening', stores: [] }

describe('the targeting pod', () => {
  it('hangs under the centreline pylon, and off the left cheek on a pylon of its own', () => {
    expect(rounds(5, LITENING)).toEqual([{ name: 'litening5', part: 'pylon_5', kind: 'litening-left' }])
    expect(rounds(4, LITENING)).toEqual([{ name: 'litening-pylon4', part: 'ejector_4', kind: 'litening-pylon' }, { name: 'litening4', part: 'ejector_4', kind: 'litening-left' }])
  })
  it('shows the centreline pylon and its BRU-32 with it, and not the cheek ejector its own pylon stands in for', () => {
    expect(parts(5, LITENING)).toEqual(['pylon_5', 'ejector_5'])
    expect(parts(4, LITENING)).toEqual([])
    expect(parts(4, { fixture: 'rail', stores: [''] })).toEqual(['ejector_4'])
  })
  it('sits where its pylon\'s points file puts its top, the pylon in the pod\'s own frame', () => podded(() => {
    const [pylon, pod] = rounds(4, LITENING)
    expect(seat(undefined, pod)).toEqual({ kind: 'litening-left', mount: [-0.3556, -0.43135, -1.3021], forward: [1, 0, 0], up: [0, 0.93969, 0.34202] })
    expect(seat(undefined, pylon)).toEqual({ ...seat(undefined, pod), kind: 'litening-pylon' })
    expect(seat(undefined, rounds(5, LITENING)[0])).toEqual({ kind: 'litening-left', mount: [1.50622, -0.70358, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  }))
  it('waits for its model: with no points file it has no seat', () => {
    const was = models['litening-pylon']
    delete models['litening-pylon']
    try { expect(seat(undefined, rounds(5, LITENING)[0])).toBeUndefined() } finally { if (was) models['litening-pylon'] = was }
  })
})

// A Maverick's launcher and a HARM's hang from their pylon's BRU-32 as a bomb does, one missile under the middle.
describe.each([['lau117', 'agm65e', 'e', 0.368], ['lau118', 'agm88', 'f', 0.662]] as const)('the missile launcher %s', (kind, missile, point, across) => {
  const loaded = { fixture: kind, stores: [missile] }, empty = { fixture: kind, stores: [''] }
  const store = { top: [0.04, -0.56, -3.44], forward: [1, 0, 0], up: [0, 1, 0] }
  it('is listed before the missile under it, on either wing, and alone without one', () => {
    for (const station of [2, 3, 7, 8]) {
      const rack = { name: `${kind}${station}`, part: `ejector_${station}`, kind }
      expect(rounds(station, loaded)).toEqual([rack, { name: `${missile}${station}${point}`, part: `ejector_${station}`, kind: missile, rack: { name: rack.name, kind, side: 'centre' } }])
      expect(rounds(station, empty)).toEqual([rack])
      expect(parts(station, loaded).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
    }
  })
  it('seats the missile under it, by its own place under the pylon', () => {
    const was = models[kind], points = { points: { length: 2.39, mount: [0.14, 0.07, 0], seats: { centre: { top: [0.1, -0.08, 0], forward: [1, 0, 0], up: [0, 1, 0] } } } } as unknown as Points
    models[kind] = { url: '', points }
    try {
      const where = seat({ rounds: {}, store }, rounds(2, loaded)[1])!
      expect(where.kind).toBe(missile)
      where.mount.forEach((v, k) => close(v, [0.04 - 0.14 + 0.1, -0.56 - 0.07 - 0.08, -3.44][k]))
    } finally { if (was) models[kind] = was; else delete models[kind] }
  })
  it('takes the pads on its arched top, loaded or empty', () => {
    for (const station of [2, 3, 7, 8]) for (const slot of [loaded, empty]) expect(braced(station, slot)).toBe(across)
    expect(braced(4, loaded)).toBe(0)
  })
  // The pads slide until one meets the launcher: its lower edge, from 1.70 to 3.51 in out and 7.08 to 7.51 in down, on a
  // top that hangs from the rack's foot, 8.33 in down (tools/fa18c/build.py pressed), as the keys have them for that width.
  it.skipIf(!models[kind])('closes them on the arch the model has', () => {
    const joints = (points as unknown as { joints: Record<string, { keys: [number, number][] }> }).joints
    const arch = (models[kind]!.points as unknown as { points: { arch: [number, number][] } }).points.arch, inch = 0.0254
    const read = (rows: [number, number][], x: number) => { const k = rows.findIndex((row) => row[0] >= x), [a, b] = [rows[k - 1], rows[k]]; return a[1] + ((x - a[0]) / (b[0] - a[0])) * (b[1] - a[1]) }
    const reaches = Array.from({ length: 182 }, (_, k) => 1.7 + k * 0.01).map((x) => (8.33 - (7.08 + ((x - 1.7) / 1.81) * 0.43)) * inch - read(arch, x * inch))
    for (const pad of ['2a', '3b', '7c', '8d']) expect(Math.abs(read(joints[`brace_${pad}`].keys, braced(2, loaded)) - Math.min(...reaches)), pad).toBeLessThan(0.0001)
  })
})

// A Harpoon has no launcher: its two lugs hang it from the pylon's BRU-32, as a bomb's do.
describe('the Harpoon', () => {
  const slot = { fixture: 'pylon', stores: ['agm84d'] }, store = { top: [0.04, -0.56, -3.44], forward: [1, 0, 0], up: [0, 1, 0] }
  it('hangs straight on each wing pylon\'s BRU-32, by the lugs on its own top, and nowhere else', () => {
    for (const station of [2, 3, 7, 8]) {
      expect(rounds(station, slot)).toEqual([{ name: `agm84d${station}`, part: `ejector_${station}`, kind: 'agm84d' }])
      expect(parts(station, slot).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
      expect(braced(station, slot)).toBe(0.343)
    }
    expect(rounds(5, slot)).toEqual([])
    expect(seat({ rounds: {}, store }, rounds(2, slot)[0])).toEqual({ kind: 'agm84d', mount: store.top, forward: store.forward, up: store.up })
  })
  it('has its model and its distant one listed, wherever their files are', () => {
    const there = (name: string) => [name, `${name}-new`].some((file) => existsSync(fileURLToPath(new URL(`../assets/${file}.glb`, import.meta.url))))
    expect([Boolean(models.agm84d), Boolean(models.agm84d?.far)]).toEqual([there('agm84d'), there('agm84d-far')])
  })
  it.skipIf(!models.agm84d)('is as wide as its model, whose mount lies on the top of its body', () => {
    const at = models.agm84d!.points.points as unknown as { diameter: number; mount: number[] }
    expect(Math.abs(at.diameter - braced(2, slot))).toBeLessThan(0.001)
    expect(Math.abs(at.mount[1] - at.diameter / 2)).toBeLessThan(0.002)
  })
})

describe('a twin rack', () => {
  const store = { top: [0.04, -0.56, -3.44], forward: [0.999, -0.044, 0.014], up: [0.044, 0.999, 0.001] }
  const pair = { fixture: 'bru33', stores: ['blu111', 'gbu12'] }
  it('is listed before the stores it holds, the outboard to port on the port wing and to starboard on the other', () => {
    expect(rounds(2, pair)).toEqual([
      { name: 'bru332', part: 'ejector_2', kind: 'bru33' },
      { name: 'blu1112c', part: 'ejector_2', kind: 'blu111', rack: { name: 'bru332', kind: 'bru33', side: 'left' } },
      { name: 'gbu122d', part: 'ejector_2', kind: 'gbu12', rack: { name: 'bru332', kind: 'bru33', side: 'right' } },
    ])
    expect(rounds(8, pair).map((r) => r.rack?.side)).toEqual([undefined, 'right', 'left'])
    expect(rounds(3, { fixture: 'bru33', stores: ['', 'lau61'] })).toEqual([{ name: 'bru333', part: 'ejector_3', kind: 'bru33' }, { name: 'lau613d', part: 'ejector_3', kind: 'lau61', rack: { name: 'bru333', kind: 'bru33', side: 'right' } }])
    expect(rounds(7, { fixture: 'bru33', stores: ['lau10', ''] })[1]).toEqual({ name: 'lau107c', part: 'ejector_7', kind: 'lau10', rack: { name: 'bru337', kind: 'bru33', side: 'right' } })
    expect(rounds(8, { fixture: 'bru33', stores: ['', 'lau68'] })[1]).toEqual({ name: 'lau688d', part: 'ejector_8', kind: 'lau68', rack: { name: 'bru338', kind: 'bru33', side: 'left' } })
  })
  it('is the smart BRU-55 for a pair of GBU-38s, hung, seated and gripping in the same way', () => {
    const smart = { fixture: 'bru55', stores: ['gbu38', 'gbu38'] }, was = models.bru55
    expect(rounds(2, smart)).toEqual([
      { name: 'bru552', part: 'ejector_2', kind: 'bru55' },
      { name: 'gbu382c', part: 'ejector_2', kind: 'gbu38', rack: { name: 'bru552', kind: 'bru55', side: 'left' } },
      { name: 'gbu382d', part: 'ejector_2', kind: 'gbu38', rack: { name: 'bru552', kind: 'bru55', side: 'right' } },
    ])
    expect(rounds(7, smart).map((r) => r.rack?.side)).toEqual([undefined, 'right', 'left'])
    for (const station of [2, 3, 7, 8]) {
      expect(parts(station, smart).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
      expect(braced(station, smart)).toBe(0.762)
    }
    models.bru55 = { url: '', points: RACK }
    try {
      const at = place(seat({ rounds: {}, store }, rounds(2, smart)[0])!, RACK.points.mount)
      const top = new THREE.Vector3(...RACK.points.seats!.left!.top).applyQuaternion(at.quaternion).add(at.position)
      expect(top.distanceTo(new THREE.Vector3(...seat({ rounds: {}, store }, rounds(2, smart)[1])!.mount))).toBeLessThan(1e-9)
      const piece = new THREE.Group()
      for (const name of ['brace_left', 'brace_right']) piece.add(Object.assign(new THREE.Mesh(), { name }))
      grip(piece, 2, { fixture: 'bru55', stores: ['', 'gbu38'] })
      expect(piece.children.map((o) => Number(o.position.y.toFixed(6)))).toEqual([0, -Number((0.1 * ORDNANCE.gbu38.diameter).toFixed(6))])
    } finally { if (was) models.bru55 = was; else delete models.bru55 }
  })
  it('shows its pylon and the BRU-32 it hangs from, whose pads close on its top', () => {
    for (const station of [2, 3, 7, 8]) {
      expect(parts(station, pair).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
      expect(braced(station, { fixture: 'bru33', stores: ['', ''] })).toBe(0.762)
    }
    for (const station of [1, 4, 6, 9]) expect(braced(station, pair)).toBe(0)
  })
  // The server releases the first of the two from its port place (fa18c.go 5c), so it is drawn there.
  it('hangs from the centreline too, its first store to port', () => {
    const slot = { fixture: 'bru33', stores: ['blu111', 'bsu86'] }
    expect(parts(5, slot).sort()).toEqual(['ejector_5', 'pylon_5'])
    expect(braced(5, slot)).toBe(0.762)
    expect(rounds(5, slot)).toEqual([
      { name: 'bru335', part: 'ejector_5', kind: 'bru33' },
      { name: 'blu1115c', part: 'ejector_5', kind: 'blu111', rack: { name: 'bru335', kind: 'bru33', side: 'left' } },
      { name: 'bsu865d', part: 'ejector_5', kind: 'bsu86', rack: { name: 'bru335', kind: 'bru33', side: 'right' } },
    ])
  })
  it('seats each store on its side, by the rack\'s own place under the pylon', () => given(() => {
    const [rack, left, right] = rounds(2, pair)
    const at = place(seat({ rounds: {}, store }, rack)!, RACK.points.mount)
    for (const [round, side] of [[left, 'left'], [right, 'right']] as const) {
      const where = seat({ rounds: {}, store }, round)!
      expect(where.kind).toBe(round.kind)
      const held = RACK.points.seats![side]!
      const top = new THREE.Vector3(...held.top).applyQuaternion(at.quaternion).add(at.position)
      expect(top.distanceTo(new THREE.Vector3(...where.mount)), side).toBeLessThan(1e-9)
      expect(new THREE.Vector3(...held.up).applyQuaternion(at.quaternion).distanceTo(new THREE.Vector3(...where.up)), side).toBeLessThan(1e-9)
    }
    expect(seat({ rounds: {} }, left)).toBeUndefined()
  }))
  it('places a store in the rack\'s own frame, so that it goes with the rack', () => given(() => {
    const [rack, left] = rounds(2, pair), mount = [0.1, 0.137, 0]
    const under = place(seat({ rounds: {}, store }, rack)!, RACK.points.mount), at = place(seat({ rounds: {}, store }, left)!, mount)
    const local = within(at, under)
    const back = local.position.clone().applyQuaternion(under.quaternion).add(under.position)
    expect(back.distanceTo(at.position)).toBeLessThan(1e-9)
    // by the rack's own points: the store's mount at the top of its left side
    expect(new THREE.Vector3(...mount).applyQuaternion(local.quaternion).add(local.position).distanceTo(new THREE.Vector3(...RACK.points.seats!.left!.top))).toBeLessThan(1e-6)
  }))
  it('closes each side\'s braces on its own store, and stands an empty side\'s open', () => given(() => {
    const piece = new THREE.Group()
    for (const name of ['brace_left', 'brace_right']) piece.add(Object.assign(new THREE.Mesh(), { name }))
    grip(piece, 2, { fixture: 'bru33', stores: ['blu111', ''] })
    expect(piece.getObjectByName('brace_left')!.position.y).toBeCloseTo(-0.1 * ORDNANCE.blu111.diameter, 9)
    expect(piece.getObjectByName('brace_right')!.position.y).toBeCloseTo(0, 9)
    grip(piece, 8, { fixture: 'bru33', stores: ['blu111', ''] })
    expect(piece.getObjectByName('brace_left')!.position.y).toBeCloseTo(0, 9)
  }))
  it('hangs with its stores on it, in the setup and the viewer', () => given(() => {
    const root = new THREE.Group(), pylon = new THREE.Group()
    pylon.position.set(0.5, 0, -3.4)
    for (const name of ['pylon_2', 'ejector_2']) pylon.add(Object.assign(new THREE.Mesh(), { name }))
    root.add(pylon)
    const model = (name: string) => Object.assign(new THREE.Group(), { name })
    const fittings = { stores: ['pylon_2', 'ejector_2'], hardpoints: { 2: { rounds: {}, store } }, mounts: { bru33: RACK.points.mount, blu111: [0.1, 0.137, 0], gbu12: [0.2, 0.137, 0] } } as unknown as Fittings
    const missiles = { aim9m: model('aim9m'), aim120c: model('aim120c'), bru33: model('bru33'), blu111: model('blu111'), gbu12: model('gbu12') }
    outfit(root, { 2: pair }, missiles, fittings)
    root.updateMatrixWorld(true)
    const rack = pylon.children.find((o) => o.name === 'bru33')!
    expect(rack.children.map((o) => o.name)).toEqual(['blu111', 'gbu12'])
    for (const [name, round] of [['blu111', rounds(2, pair)[1]], ['gbu12', rounds(2, pair)[2]]] as const) {
      const mount = new THREE.Vector3(...(fittings.mounts as Record<string, number[]>)[name]).applyMatrix4(rack.getObjectByName(name)!.matrixWorld)
      expect(mount.distanceTo(new THREE.Vector3(...seat({ rounds: {}, store }, round)!.mount)), name).toBeLessThan(1e-9)
    }
    outfit(root, {}, missiles, fittings)
    expect(pylon.children.map((o) => o.name)).toEqual(['pylon_2', 'ejector_2'])
  }))
})

// A rack may hold three, as another aircraft's carriage names them: one beneath it and one on each side.
describe('a rack of three', () => {
  const face = (z: number, y: number) => ({ top: [-0.8 * Math.abs(z) * 2.4, y, z], forward: [1, 0, 0], up: [0, 1, 0] })
  const three = { points: { length: 2.8, mount: [0.6, 0.475, 0], seats: { centre: { top: [0.7, 0.015, 0], forward: [1, 0, 0], up: [0, 1, 0] }, left: face(-0.41, 0.26), right: face(0.41, 0.26) } } } as unknown as Points
  const store = { top: [0.1, -0.37, -3.15], forward: [1, 0, 0], up: [0, 1, 0] }
  const held = (side: 'left' | 'right' | 'centre', name: string) => ({ name, part: 'pylon_middle_left', kind: 'hammer' as const, rack: { name: 'at7303', kind: 'at730' as const, side } })
  const run = (body: () => void) => { const was = models.at730; models.at730 = { url: '', points: three }; try { body() } finally { if (was) models.at730 = was; else delete models.at730 } }
  it('seats each store at its own place, the middle one beneath the rack', () => run(() => {
    const at = place(seat({ rounds: {}, store }, { name: 'at7303', part: 'pylon_middle_left', kind: 'at730' })!, three.points.mount)
    for (const side of ['left', 'right', 'centre'] as const) {
      const where = seat({ rounds: {}, store }, held(side, `hammer3${side}`))!
      expect(where.kind).toBe('hammer')
      const top = new THREE.Vector3(...three.points.seats![side]!.top).applyQuaternion(at.quaternion).add(at.position)
      expect(top.distanceTo(new THREE.Vector3(...where.mount)), side).toBeLessThan(1e-9)
    }
    expect(seat({ rounds: {}, store }, held('centre', 'hammer3'))!.mount[2]).toBeCloseTo(-3.15, 9)
  }))
  it('has no seat where the rack holds none on that side', () => run(() => {
    models.at730 = { url: '', points: { points: { ...three.points, seats: { centre: three.points.seats!.centre } } } as unknown as Points }
    expect(seat({ rounds: {}, store }, held('left', 'hammer3c'))).toBeUndefined()
  }))
  it('leaves a rack without braces of its own as it is built', () => run(() => {
    const piece = new THREE.Group(), part = Object.assign(new THREE.Mesh(), { name: 'brace_left' })
    piece.add(part)
    grip(piece, 3, { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] })
    expect(part.position.toArray()).toEqual([0, 0, 0])
    expect(braced(3, { fixture: 'at730', stores: ['hammer', '', ''] })).toBe(0) // nor do an F/A-18C's pads close on it
  }))
})

describe('seat', () => {
  const nine = { kind: 'aim9m', mount: [0.2, -0.6, 3.4], forward: [1, 0, 0], up: [0, 1, 0] }
  const store = { top: [0.04, -0.56, -3.44], forward: [0.999, -0.044, 0.014], up: [0.044, 0.999, 0.001] }
  it('seats a missile on its part, and a bomb at the top of the store its BRU-32 hangs', () => {
    expect(seat({ rounds: { rail_2a: nine }, store }, { name: '9m2a', part: 'rail_2a', kind: 'aim9m' })).toBe(nine)
    expect(seat({ rounds: { rail_2a: nine }, store }, { name: 'blu1112', part: 'ejector_2', kind: 'blu111' })).toEqual({ kind: 'blu111', mount: store.top, forward: store.forward, up: store.up })
    expect(seat({ rounds: {} }, { name: 'blu1112', part: 'ejector_2', kind: 'blu111' })).toBeUndefined()
    expect(seat(undefined, { name: '9m2a', part: 'rail_2a', kind: 'aim9m' })).toBeUndefined()
  })
})

describe('parts', () => {
  it('shows what each fixture and store needs', () => {
    expect(parts(1, { fixture: 'rail', stores: ['9m'] })).toEqual([])
    expect(parts(2, { fixture: '', stores: [] })).toEqual([])
    expect(parts(2, { fixture: 'twin', stores: ['9m', '120c'] }).sort()).toEqual(['launcher_2b', 'pylon_2', 'rack_2', 'rail_2a'])
    expect(parts(2, { fixture: 'twin', stores: ['', '120c'] }).sort()).toEqual(['launcher_2a', 'launcher_2b', 'pylon_2', 'rack_2'])
    expect(parts(2, { fixture: 'twin', stores: ['', ''] }).sort()).toEqual(['pylon_2', 'rack_2', 'rail_2a', 'rail_2b'])
    // a single AIM-9 rides the outboard LAU-7 with the inboard one fitted and
    // empty, on the outboard pylon's rail and the inboard pylon alike
    expect(parts(8, { fixture: 'rail', stores: ['9m'] }).sort()).toEqual(['pylon_8', 'rack_8', 'rail_8a', 'rail_8b'])
    expect(parts(3, { fixture: 'pylon', stores: ['9m'] }).sort()).toEqual(['pylon_3', 'rack_3', 'rail_3a', 'rail_3b'])
    expect(parts(8, { fixture: 'rail', stores: [''] }).sort()).toEqual(['pylon_8', 'rack_8'])
    expect(parts(7, { fixture: 'pylon', stores: ['tank'] }).sort()).toEqual(['pylon_7', 'tank_7'])
    expect(parts(7, { fixture: 'pylon', stores: [''] })).toEqual(['pylon_7'])
    expect(parts(5, { fixture: 'pylon', stores: ['tank'] }).sort()).toEqual(['pylon_5', 'tank_5'])
    expect(parts(4, { fixture: 'rail', stores: ['120c'] })).toEqual(['ejector_4'])
  })
  // A pylon's BRU-32 shows under a bomb, and bare only where air-to-ground
  // is open; a LAU-115 or a tank covers it.
  it('shows a pylon BRU-32 under a bomb, and bare where air-to-ground is open', () => {
    for (const station of [2, 3, 5, 7, 8]) {
      expect(parts(station, { fixture: 'pylon', stores: ['blu111'] }).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
      expect(parts(station, { fixture: 'pylon', stores: [''] })).toEqual([`pylon_${station}`])
      expect(parts(station, { fixture: 'pylon', stores: [''] }, true).sort()).toEqual([`ejector_${station}`, `pylon_${station}`])
    }
    expect(parts(5, { fixture: 'pylon', stores: ['tank'] }, true).sort()).toEqual(['pylon_5', 'tank_5'])
    expect(parts(7, { fixture: 'pylon', stores: ['tank'] }, true).sort()).toEqual(['pylon_7', 'tank_7'])
    expect(parts(3, { fixture: 'pylon', stores: ['9m'] }, true).sort()).toEqual(['pylon_3', 'rack_3', 'rail_3a', 'rail_3b'])
    expect(parts(8, { fixture: 'rail', stores: [''] }, true).sort()).toEqual(['pylon_8', 'rack_8'])
    expect(parts(2, { fixture: 'twin', stores: ['', ''] }, true)).not.toContain('ejector_2')
  })
  it('closes a jet’s own pylon on the rack it holds, or on the store with none, in the setup preview too', () => {
    const braces = { ter9a: { fore: [0.02, 0.3], after: [0.03, 0.2] }, mk82: { fore: [0.06, 0], after: [0.05, 0] } }
    const hardpoint: Hardpoint = { rounds: {}, braces }
    expect(closed(4, { fixture: 'ter9a', stores: ['mk82', '', ''] }, hardpoint)).toEqual({ '4.fore': 0.02, '4.fore.tilt': 0.3, '4.after': 0.03, '4.after.tilt': 0.2 })
    expect(closed(4, { fixture: 'pylon', stores: ['mk82'] }, hardpoint)['4.fore']).toBe(0.06)
    expect(closed(4, { fixture: 'pylon', stores: [''] }, hardpoint)).toEqual({})
    expect(closed(4, { fixture: 'pylon', stores: ['mk82'] })).toEqual({})
    // the preview sets the pylon's shape keys by them, and opens them again
    const jet = new THREE.Group()
    const pylon = new THREE.Mesh()
    pylon.name = 'pylon_8'
    pylon.morphTargetDictionary = { fore_reach: 0, after_tilt: 1 }
    pylon.morphTargetInfluences = [0, 0]
    jet.add(pylon)
    const joints: Record<string, Joint> = { pylon_8: { motion: 'morph', morphs: { fore_reach: { drive: 'braces.8.fore', keys: [[0, 0], [0.1, 1]] }, after_tilt: { drive: 'braces.8.after.tilt', keys: [[-0.5, -1], [0.5, 1]] } } } }
    const fittings: Fittings = { stores: [], hardpoints: { 8: { rounds: {}, braces: { blu111: { fore: [0.05, 0.1], after: [0.04, -0.25] } } } }, mounts: {}, joints }
    outfit(jet, { 8: { fixture: 'pylon', stores: ['blu111'] } }, null, fittings, true)
    expect(pylon.morphTargetInfluences).toEqual([0.5, -0.5])
    outfit(jet, { 8: { fixture: 'pylon', stores: [''] } }, null, fittings, true)
    expect(pylon.morphTargetInfluences).toEqual([0, 0])
  })
  it('closes the braces on a bomb, by its diameter', () => {
    expect(braced(8, { fixture: 'pylon', stores: ['blu111'] })).toBe(ORDNANCE.blu111.diameter)
    expect(braced(3, { fixture: 'pylon', stores: ['blu111'] })).toBe(ORDNANCE.blu111.diameter)
    expect(braced(8, { fixture: 'pylon', stores: [''] })).toBe(0)
    expect(braced(7, { fixture: 'pylon', stores: ['tank'] })).toBe(0)
    expect(braced(5, { fixture: 'pylon', stores: ['blu117'] })).toBe(ORDNANCE.blu117.diameter)
    expect(braced(5, { fixture: 'pylon', stores: ['tank'] })).toBe(0)
    expect(braced(5, { fixture: 'litening', stores: [] })).toBe(0.4064)
    expect(braced(4, { fixture: 'litening', stores: [] })).toBe(0) // the cheek's pylon has no BRU-32
    expect(braced(8, { fixture: 'rail', stores: ['9m'] })).toBe(0)
    expect(braced(2, { fixture: 'twin', stores: ['blu111', ''] })).toBe(0) // a loadout not normalized: only a pylon's BRU-32 hangs a bomb
  })
  // The points file's braces: each wing pylon's four pads slide on its own
  // drive, keyed over every diameter a bomb it may carry has, and each such
  // pylon says where its rack hangs a store; the centreline's as soon as the
  // model has its rack.
  it('keys each BRU-32 pad over the diameters of the bombs it hangs', () => {
    const doc = points as unknown as {
      points: { stores: string[]; hardpoints: Record<string, { store?: { top: number[]; forward: number[]; up: number[] } }> }
      joints: Record<string, { drive: string; motion?: string; keys: number[][] }>
    }
    const loose = Object.values(ORDNANCE).map((o) => o.holds?.store) // what a dispenser lets go hangs on no rack
    const diameters = Object.entries(ORDNANCE).filter(([id]) => !loose.includes(id)).map(([, o]) => o.diameter)
    for (const station of [2, 3, 7, 8, ...(doc.points.stores.includes('ejector_5') ? [5] : [])]) {
      expect(doc.points.stores).toContain(`ejector_${station}`)
      expect(doc.points.hardpoints[String(station)].store?.top).toHaveLength(3)
      for (const pad of 'abcd') {
        const joint = doc.joints[`brace_${station}${pad}`]
        expect(joint?.drive, `brace_${station}${pad}`).toBe(`braces.${station}`)
        expect(joint.motion).toBe('slide')
        expect(joint.keys[0]).toEqual([0, 0])
        const inputs = joint.keys.slice(1).map((k) => k[0])
        for (const d of diameters) {
          expect(Math.min(...inputs)).toBeLessThanOrEqual(d)
          expect(Math.max(...inputs)).toBeGreaterThanOrEqual(d)
        }
        // a wider store closes the pads less far
        for (let k = 2; k < joint.keys.length; k++) expect(joint.keys[k][1]).toBeLessThanOrEqual(joint.keys[k - 1][1])
      }
    }
  })
  // Every part and round a loadout can name is one the model holds and the
  // points file seats: a preset or a hand-built loadout never asks for a part
  // fa18c.glb lacks, whose missile would not be drawn.
  it('names only parts the model holds, and seats every round', () => {
    const doc = points as unknown as { points: { stores: string[]; hardpoints: Record<string, Hardpoint> } }
    const glb = readFileSync(fileURLToPath(new URL('../assets/fa18c.glb', import.meta.url)))
    const { nodes } = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString('utf8')) as { nodes: { name?: string }[] }
    const built = new Set(nodes.map((node) => node.name))
    expect(doc.points.stores.filter((name) => !built.has(name))).toEqual([])
    const loadouts = [...Object.values(PRESETS), normalize({
      2: { fixture: 'twin', stores: ['9m', '120c'] }, 3: { fixture: 'twin', stores: ['120c', '120c'] }, 4: { fixture: 'rail', stores: ['120c'] },
      5: { fixture: 'pylon', stores: ['tank'] }, 6: { fixture: 'rail', stores: ['120c'] }, 7: { fixture: 'pylon', stores: ['120c'] }, 8: { fixture: 'rail', stores: ['9m'] },
    }), normalize({
      2: { fixture: 'pylon', stores: ['blu111'] }, 3: { fixture: 'pylon', stores: [''] }, 5: { fixture: 'pylon', stores: [''] },
      7: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'pylon', stores: [''] },
    }), ...(models.bru33 ? [normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'gbu12'] }, 7: { fixture: 'bru33', stores: ['lau61', ''] } })] : []), ...(models.bru55 ? [normalize({ 2: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] }, 7: { fixture: 'bru55', stores: ['', 'gbu38'] } })] : []), ...(models.lau117 ? [normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'lau117', stores: ['agm65e'] }])))] : [])]
    loadouts.push(normalize({ 5: { fixture: 'pylon', stores: ['blu117'] } }), normalize({ 5: { fixture: 'litening', stores: [] } }))
    const awaited = built.has('ejector_5') ? '' : 'ejector_5' // the centreline's rack, until the model has it
    for (const loadout of loadouts) {
      for (const [station, slot] of Object.entries(normalize(loadout))) {
        for (const part of parts(Number(station), slot, true)) expect(built.has(part) || part === awaited, part).toBe(true)
        for (const r of rounds(Number(station), slot).filter((r) => r.part !== awaited)) {
          const where = seat(doc.points.hardpoints[station], r)
          expect(where, `${station} ${r.part}`).toBeTruthy()
          expect(built.has(r.part), r.part).toBe(true)
          expect(where!.kind).toBe(r.kind)
        }
      }
    }
  })
  // So too for each other aircraft whose model this tree has: a round whose part
  // its model lacks is left out without a word.
  it('seats each aircraft’s rounds on parts its model holds', () => {
    const at = fileURLToPath(new URL('../assets/', import.meta.url))
    const named = (file: string) => {
      const glb = openSync(file, 'r')
      const read = (from: number, length: number) => { const bytes = Buffer.alloc(length); readSync(glb, bytes, 0, length, from); return bytes }
      try {
        const { nodes } = JSON.parse(read(20, read(12, 4).readUInt32LE(0)).toString('utf8')) as { nodes: { name?: string }[] }
        return new Set(nodes.map((node) => node.name))
      } finally { closeSync(glb) }
    }
    const seated: string[] = [], lacking: string[] = []
    for (const file of readdirSync(at).filter((name) => name.endsWith('.json'))) {
      const model = at + file.replace(/json$/, 'glb')
      const doc = (JSON.parse(readFileSync(at + file, 'utf8')) as { points?: { stores?: string[]; hardpoints?: Record<string, Partial<Hardpoint>> } }).points
      if (!doc?.hardpoints || !existsSync(model)) continue
      const built = named(model)
      seated.push(file)
      for (const part of [...(doc.stores ?? []), ...Object.values(doc.hardpoints).flatMap((hardpoint) => Object.keys(hardpoint.rounds ?? {}))]) if (!built.has(part)) lacking.push(`${file} ${part}`)
    }
    expect(seated).toContain('fa18c.json')
    expect(lacking).toEqual([])
  })
})

// The setup preview and the model viewer hang the loadout through outfit.
describe('outfit', () => {
  const nine = { kind: 'aim9m', mount: [0.2, -0.6, 3.4], forward: [1, 0, 0], up: [0, 1, 0] }
  const tip = { kind: 'aim9m', mount: [1, 0.1, 5.4], forward: [1, 0, 0], up: [0, 0, -1] }
  const fittings: Fittings = {
    stores: ['pylon_8', 'rack_8', 'rail_8a', 'rail_8b', 'pylon_5', 'tank_5'],
    hardpoints: { 8: { rounds: { rail_8a: nine } }, 9: { rounds: { rail_9: tip } } },
    mounts: { aim9m: [-0.2, 0.0635, 0], aim120c: [-0.8, 0.0889, 0] },
  }
  const missiles = { aim9m: new THREE.Group(), aim120c: new THREE.Group() }
  missiles.aim9m.name = 'aim9m'
  missiles.aim120c.name = 'aim120c'
  function jet() {
    const root = new THREE.Group()
    const flex = new THREE.Group()
    flex.name = 'flex_rail_right'
    flex.position.set(0, 0, 5)
    const rail = new THREE.Mesh()
    rail.name = 'rail_9'
    rail.position.set(0, 0, 0.3)
    flex.add(rail)
    const pylon = new THREE.Group()
    pylon.name = 'flex_pylon_8'
    pylon.position.set(0.5, 0, 3.4)
    for (const name of ['pylon_8', 'rack_8', 'rail_8a', 'rail_8b']) pylon.add(Object.assign(new THREE.Mesh(), { name }))
    for (const name of ['pylon_5', 'tank_5']) root.add(Object.assign(new THREE.Mesh(), { name }))
    root.add(flex, pylon)
    return root
  }
  const hung = (root: THREE.Object3D) => root.children.flatMap((c) => c.children).filter((o) => o.name === 'aim9m' || o.name === 'aim120c')
  const visible = (root: THREE.Object3D) => fittings.stores.filter((name) => root.getObjectByName(name)!.visible).sort()
  const loadout = { 5: { fixture: 'pylon', stores: ['tank'] }, 8: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } }

  it('shows a bare wing pylon BRU-32 only where air-to-ground is open', () => {
    const root = new THREE.Group()
    for (const name of ['pylon_8', 'ejector_8']) root.add(Object.assign(new THREE.Mesh(), { name }))
    const bare = { ...fittings, stores: ['pylon_8', 'ejector_8'] }
    const shown = () => bare.stores.filter((name) => root.getObjectByName(name)!.visible)
    outfit(root, { 8: { fixture: 'pylon', stores: [''] } }, missiles, bare)
    expect(shown()).toEqual(['pylon_8'])
    outfit(root, { 8: { fixture: 'pylon', stores: [''] } }, missiles, bare, true)
    expect(shown()).toEqual(['pylon_8', 'ejector_8'])
  })
  it('shows the parts the loadout needs and lays each round on its seat beside its part', () => {
    const root = jet()
    outfit(root, loadout, missiles, fittings)
    expect(visible(root)).toEqual(['pylon_5', 'pylon_8', 'rack_8', 'rail_8a', 'rail_8b', 'tank_5'])
    const rounds = hung(root)
    expect(rounds.map((r) => r.parent!.name).sort()).toEqual(['flex_pylon_8', 'flex_rail_right'])
    expect(rounds).not.toContain(missiles.aim9m) // clones: the model stays shared
    root.updateMatrixWorld(true)
    for (const [parent, seat] of [['flex_pylon_8', nine], ['flex_rail_right', tip]] as const) {
      const round = rounds.find((r) => r.parent!.name === parent)!
      const mount = new THREE.Vector3(...fittings.mounts.aim9m!).applyMatrix4(round.matrixWorld)
      expect(mount.distanceTo(new THREE.Vector3(...seat.mount)), parent).toBeLessThan(1e-9)
    }
  })
  it('takes the old rounds away and hides the old parts when the loadout changes', () => {
    const root = jet()
    outfit(root, loadout, missiles, fittings)
    outfit(root, {}, missiles, fittings)
    expect(hung(root)).toEqual([])
    expect(visible(root)).toEqual([])
  })
  it('shows the parts alone until the missiles have loaded', () => {
    const root = jet()
    outfit(root, loadout, null, fittings)
    expect(visible(root)).toEqual(['pylon_5', 'pylon_8', 'rack_8', 'rail_8a', 'rail_8b', 'tank_5'])
    expect(hung(root)).toEqual([])
  })
  it("hangs a round on another aircraft's launcher itself, so that it runs out and turns with it", () => {
    const joints = {
      launcher_main: { motion: 'slide', drive: 'launcher.main', axis: [0, -1, 0], keys: [[0, 0], [1, 0.2286]] },
      launcher_side: { motion: 'rotate', drive: 'launcher.side', axis: [0, 1, 0], keys: [[0, 0], [1, Math.PI / 2]] },
    } as unknown as Record<string, Joint>
    const seats = { launcher_main: { ...nine, mount: [0.2, -0.6, 0.4] }, launcher_side: { ...nine, kind: 'aim9x', mount: [0.5, -0.4, 1.2] } }
    const bays: Fittings = {
      stores: [], hardpoints: { 2: { rounds: { launcher_main: seats.launcher_main } }, 1: { rounds: { launcher_side: seats.launcher_side } } }, mounts: { ...fittings.mounts, aim9x: [-0.3, 0.0635, 0] },
      carriage: { aircraft: 'f22', parts: { '120c2': { round: { part: 'launcher_main', kind: 'aim120c' } }, '9x1': { round: { part: 'launcher_side', kind: 'aim9x' } } } },
    }
    const rounds = { aim9x: Object.assign(new THREE.Group(), { name: 'aim9x' }), aim120c: missiles.aim120c }
    const root = new THREE.Group()
    const bay = Object.assign(new THREE.Group(), { name: 'bay' })
    bay.position.set(0.1, 0.2, 0.3)
    const main = Object.assign(new THREE.Group(), { name: 'launcher_main' }), side = Object.assign(new THREE.Group(), { name: 'launcher_side' })
    main.position.set(0.1, -0.7, 0.1)
    side.position.set(0.4, -0.5, 0.7)
    root.add(bay.add(main, side))
    const posed = rig(root, joints)
    for (const { object, position } of posed) object.userData.rest = position.toArray()
    const mounts = (value: number) => {
      swing(posed, () => value)
      outfit(root, { 1: { fixture: 'rail', stores: ['9x'] }, 2: { fixture: 'ejector', stores: ['120c'] } }, rounds, bays)
      root.updateMatrixWorld(true)
      const at = (part: THREE.Object3D, kind: 'aim9x' | 'aim120c') => new THREE.Vector3(...bays.mounts[kind]!).applyMatrix4(part.children.find((o) => o.name === kind)!.matrixWorld)
      return [at(main, 'aim120c'), at(side, 'aim9x')]
    }
    const rest = mounts(0), out = mounts(1)
    const hinge = new THREE.Vector3(0.5, -0.3, 1) // the side launcher's own, in the jet's frame
    const turned = new THREE.Vector3(...seats.launcher_side.mount).sub(hinge).applyAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 2).add(hinge)
    expect(rest[0].distanceTo(new THREE.Vector3(...seats.launcher_main.mount))).toBeLessThan(1e-9)
    expect(rest[1].distanceTo(new THREE.Vector3(...seats.launcher_side.mount))).toBeLessThan(1e-9)
    expect(out[0].distanceTo(rest[0].clone().add(new THREE.Vector3(0, -0.2286, 0)))).toBeLessThan(1e-9)
    expect(out[1].distanceTo(turned)).toBeLessThan(1e-9)
  })
  it('hangs a bomb on its BRU-32, its mount on the top of the store the rack hangs, once its model has loaded', () => {
    const root = jet()
    const ejector = Object.assign(new THREE.Mesh(), { name: 'ejector_8' })
    root.getObjectByName('flex_pylon_8')!.add(ejector)
    const store = { top: [0.45, -0.56, 3.44], forward: [1, 0, 0], up: [0, 1, 0] }
    const bombs = { ...fittings, stores: [...fittings.stores, 'ejector_8'], hardpoints: { 8: { rounds: {}, store } }, mounts: { ...fittings.mounts, blu111: [0.1, 0.1365, 0] } }
    const bomb = Object.assign(new THREE.Group(), { name: 'blu111' })
    const struck = { 8: { fixture: 'pylon', stores: ['blu111'] } }
    outfit(root, struck, missiles, bombs)
    expect(root.getObjectByName('flex_pylon_8')!.children.filter((o) => o.name === 'blu111')).toEqual([]) // not loaded yet
    expect(ejector.visible).toBe(true)
    outfit(root, struck, { ...missiles, blu111: bomb }, { ...bombs, mounts: fittings.mounts })
    expect(root.getObjectByName('flex_pylon_8')!.children.filter((o) => o.name === 'blu111')).toEqual([]) // its points file not loaded yet
    outfit(root, struck, { ...missiles, blu111: bomb }, bombs)
    const round = root.getObjectByName('flex_pylon_8')!.children.find((o) => o.name === 'blu111')!
    expect(round).toBeTruthy()
    root.updateMatrixWorld(true)
    const mount = new THREE.Vector3(...bombs.mounts.blu111).applyMatrix4(round.matrixWorld)
    expect(mount.distanceTo(new THREE.Vector3(...store.top))).toBeLessThan(1e-9)
  })
})

// The model viewer's showcase hangs every kind of store part the jet builds,
// the centreline's pylon and tank beside the wings', its rack the same as theirs.
describe('the showcase', () => {
  it('shows every kind of store part, each with its rounds seated', () => {
    const doc = points as unknown as { points: { stores: string[] } }
    const kind = (part: string) => part.replace(/_(\d)[ab]?$/, (_, station) => (station === '5' && !part.startsWith('ejector') ? '_centreline' : ''))
    const shown = new Set<string>()
    const carried = new Set<string>()
    for (const [station, slot] of Object.entries(SHOWCASE)) {
      for (const part of parts(Number(station), slot)) shown.add(kind(part))
      for (const r of rounds(Number(station), slot)) carried.add(`${r.kind} ${kind(r.part)}`)
    }
    expect([...shown].sort()).toEqual([...new Set(doc.points.stores.map(kind))].sort())
    expect([...carried].sort()).toEqual(['aim120c ejector', 'aim120c launcher', 'aim120c rack', 'aim9m rail'])
  })
})

describe('place', () => {
  it('lays the missile\'s mount on its seat', () => {
    const { position, quaternion } = place({ kind: 'aim9m', mount: [1, 1, 1], forward: [1, 0, 0], up: [0, 1, 0] }, [-0.2, 0.06, 0])
    close(position.x, 1.2)
    close(position.y, 0.94)
    close(position.z, 1)
    close(quaternion.angleTo(new THREE.Quaternion()), 0)
  })
  it('turns the missile so its lugs face its rail', () => {
    // a tip round on the right wing: nose forward, lugs inboard (-z)
    const { position, quaternion } = place({ kind: 'aim9m', mount: [0, 0, 5], forward: [1, 0, 0], up: [0, 0, -1] }, [0.5, 0.0635, 0])
    const lugs = new THREE.Vector3(0, 1, 0).applyQuaternion(quaternion)
    close(lugs.z, -1)
    const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(quaternion)
    close(nose.x, 1)
    // the mount, carried by the same turn, lands on the seat
    const mount = new THREE.Vector3(0.5, 0.0635, 0).applyQuaternion(quaternion).add(position)
    close(mount.x, 0)
    close(mount.y, 0)
    close(mount.z, 5)
  })
})

// The engine's side (engine.ts apply_stores, update_rails, store_position): the
// loadout hung on our own model, run on a small scene with the engine's own
// functions.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8') // AIR_ENGINE_SOURCE: a negative control's scratch copy
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : engine.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(engine.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

describe('the engine hangs the loadout on our model', () => {
  const tip = { kind: 'aim9m', mount: [1, 0.1, 5.4], forward: [1, 0, 0], up: [0, 0, -1] }
  const rack = { kind: 'aim120c', mount: [0.4, -0.7, 3.4], forward: [1, 0, 0], up: [0, 1, 0] }
  function jet() {
    const object = new THREE.Group()
    const flex = new THREE.Group()
    flex.name = 'flex_rail_right'
    flex.position.set(0, 0, 5)
    const rail = new THREE.Mesh()
    rail.name = 'rail_9'
    rail.position.set(0, 0, 0.3)
    flex.add(rail)
    const pylon = new THREE.Group()
    pylon.name = 'flex_pylon_8'
    pylon.position.set(0.5, 0, 3.4)
    for (const name of ['pylon_8', 'rack_8', 'rail_8a', 'launcher_8a']) {
      const part = new THREE.Mesh()
      part.name = name
      pylon.add(part)
    }
    object.add(flex, pylon)
    const x = { object, joints: [], points: { hardpoints: { 9: { rounds: { rail_9: tip } }, 8: { rounds: { rack_8: rack }, store: { top: [0.45, -0.56, 3.44], forward: [1, 0, 0], up: [0, 1, 0] } } } } }
    const group = new THREE.Group()
    group.add(object)
    group.userData = { exterior: x, player: false }
    return { group, x, msl: 1, amraam: 1, loadout: null as unknown, order: undefined as unknown }
  }
  const stocked: unknown[][] = []
  const run = new Function('THREE', 'hang_parts', 'hang_owned', 'hang_falls', 'hang_braced', 'hang_closed', 'hang_rounds', 'hang_place', 'hang_seat', 'hang_racks', 'hang_within', 'hang_grip', 'hang_pose', 'stores_entries', 'stores_joined', 'stores_standard', 'stores_order', 'sequence', 'departed', 'stores_hardware', 'stores_ordnance', 'round_kinds', 'stores_left', 'hang_pose', 'stores_place', 'hang_stock', 'hang_needed', `
    const cfg={ shadows:false }, layer_own_group=()=>{}, init_missile_model=()=>{}, _v=new THREE.Vector3();
    let SURFACE=false, ground_rule=false, _pose={};
    const missile_protos={ aim9m:new THREE.Group(), aim120c:new THREE.Group(), blu111:new THREE.Group(), bru33:new THREE.Group(), lau61:new THREE.Group(), hydra70:new THREE.Group(), 'litening-left':new THREE.Group() };
    const MISSILE_POINTS={ lau61:{ points:{ mount:[0.08,0.2,0], tubes:[] } }, 'litening-left':{ points:{ mount:[0,0.2032,0] } }, aim9m:{ points:{ mount:[-0.2,0.0635,0] } }, aim120c:{ points:{ mount:[-0.8,0.0889,0] } }, blu111:{ points:{ mount:[0.1,0.1365,0] } }, bru33:{ points:{ mount:[0.0127,0.078,0] } } };
    const LAYER_MIRROR=3, held=(name)=>{ const g=new THREE.Group(); g.name=name; g.add(new THREE.Mesh()); return g; };
    const rounds_far={ aim9m:held("aim9m"), aim120c:held("aim120c") };
    ${lift('exterior_origin')}
    ${lift('store_position')}
    ${lift('store_held')}
    ${lift('stages_stores')}
    ${lift('stages_loadout')}
    ${lift('rails_stages')}
    ${lift('rounds_standard')}
    ${lift('update_rails')}
    ${lift('apply_stores')}
    ${lift('exterior_value')}
    const ground=(on)=>{ ground_rule=on; }, value=(x,drive,name)=>{ _pose={ x }; return exterior_value(drive,name); };
    return { apply_stores, store_position, stages_stores, update_rails, rounds_far, ground, value, points:MISSILE_POINTS, rocket:missile_protos.hydra70 };`)(THREE, parts, owned, falls, braced, closed, rounds, place, seat, RACKS, within, grip, pose, entries, joined, standard, order, sequence, departed, hardware, ORDNANCE, KINDS, left, pose, place_of, (...given: unknown[]) => stocked.push(given), needed) as {
    rocket: THREE.Object3D
    points: Record<string, { joints?: object }>
    ground: (on: boolean) => void
    value: (x: unknown, drive: string, name: string) => number | undefined
    apply_stores: (st: ReturnType<typeof jet>) => void
    store_position: (st: ReturnType<typeof jet>, name: string) => { x: number; y: number; z: number } | null
    stages_stores: (root: THREE.Object3D, x: unknown) => { loadout: THREE.Group; pieces: Record<string, THREE.Object3D>; rounds: Record<string, THREE.Object3D> }
    update_rails: (st: ReturnType<typeof jet>, count: number) => void
    rounds_far: Record<string, THREE.Group>
  }

  it('lays each round on its seat beside its part, and shows the parts the loadout needs', () => {
    const st = jet()
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] }, 8: { fixture: 'rail', stores: ['120c'] } })
    run.apply_stores(st)
    const racks = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D> } }).racks
    // the tip round beside its rail, under the bend joint carrying both
    expect(racks.nodes['9m9'].parent?.name).toBe('flex_rail_right')
    // its mount, turned with it (forward x, lugs inboard), lands on the seat
    const mount = new THREE.Vector3(-0.2, 0.0635, 0).applyQuaternion(racks.nodes['9m9'].quaternion).add(racks.nodes['9m9'].getWorldPosition(new THREE.Vector3()))
    close(mount.x, 1)
    close(mount.y, 0.1)
    close(mount.z, 5.4)
    expect(racks.nodes['120c8'].parent?.name).toBe('flex_pylon_8')
    const shown = (st.x as unknown as { shown: Set<string> }).shown
    expect([...shown].sort()).toEqual(['pylon_8', 'rack_8'])
    // the round's place in the world is its own origin, on its axis: its lugs
    // face inboard, so the axis lies outboard of the mount by its radius
    const at = run.store_position(st, '9m9')!
    close(at.z, 5.4 + 0.0635)
  })
  it('stands in each pod the rockets it has left, from the rocket\'s own model, and in no other store', () => given(() => {
    const st = jet()
    st.x.object.add(Object.assign(new THREE.Mesh(), { name: 'ejector_8' }))
    st.loadout = normalize({ 8: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [18, 4] } })
    stocked.length = 0
    run.apply_stores(st)
    const { nodes } = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D> } }).racks
    expect(stocked.map(([, ...rest]) => rest.slice(0, 4))).toEqual(['lau618c', 'lau618d'].map((name) => ['lau61', name, 8, { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [18, 4] }]))
    expect(stocked.map(([piece]) => piece)).toEqual([nodes.lau618c.children[0], nodes.lau618d.children[0]]) // in its model, so its distant stage takes their place too
    expect(stocked.every(([, , , , , model]) => model === run.rocket)).toBe(true)
    expect([nodes.lau618c, nodes.lau618d].map((pod) => pod.userData.open * 19)).toEqual([18, 4].map((gone) => expect.closeTo(gone, 6))) // what its distant stage is chosen by
    st.loadout = normalize({ 8: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
    stocked.length = 0
    run.apply_stores(st)
    expect(stocked).toEqual([])
  }))
  it('hangs the targeting pod under the centreline pylon, a model of its own and none of the jet\'s parts', () => podded(() => {
    const st = jet()
    st.x.object.add(Object.assign(new THREE.Mesh(), { name: 'pylon_5' }))
    st.loadout = normalize({ 5: LITENING })
    run.apply_stores(st)
    const { nodes, parts } = (st as unknown as { racks: { parts: Record<string, THREE.Object3D[]>; nodes: Record<string, THREE.Object3D> } }).racks
    const at = nodes.litening5.getWorldPosition(new THREE.Vector3())
    close(at.x, 1.50622)
    close(at.y, -0.70358 - 0.2032) // its axis its own mount's height below the pylon's foot
    expect(parts.litening5).toBeUndefined()
    expect(parts.centreline5.map((part) => part.name)).toEqual(['pylon_5'])
  }))
  it('hangs a pair on their rack, which a jettison drops with them and leaves the pylon', () => given(() => {
    const st = jet()
    st.x.object.add(Object.assign(new THREE.Mesh(), { name: 'ejector_8' }))
    st.loadout = normalize({ 8: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
    run.apply_stores(st)
    const { nodes, parts } = (st as unknown as { racks: { parts: Record<string, THREE.Object3D[]>; nodes: Record<string, THREE.Object3D> } }).racks
    expect(nodes.blu1118c.parent).toBe(nodes.bru338)
    expect(nodes.blu1118d.parent).toBe(nodes.bru338)
    expect(parts.pylon8.map((o) => o.name).sort()).toEqual(['ejector_8', 'pylon_8'])
    expect(parts.bru338).toBeUndefined() // a model of its own, none of the jet's parts
    // each bomb's mount at the top of its side of the rack, the outboard one to starboard on the starboard wing
    const hardpoint = (st.x.points.hardpoints as unknown as Record<string, Hardpoint>)[8]
    for (const round of rounds(8, normalize(st.loadout as never)[8]).slice(1)) {
      const node = nodes[round.name]
      const mount = new THREE.Vector3(0.1, 0.1365, 0).applyQuaternion(node.getWorldQuaternion(new THREE.Quaternion())).add(node.getWorldPosition(new THREE.Vector3()))
      expect(mount.distanceTo(new THREE.Vector3(...seat(hardpoint, round)!.mount)), round.name).toBeLessThan(1e-6)
    }
    expect(nodes.blu1118c.getWorldPosition(new THREE.Vector3()).z).toBeGreaterThan(nodes.blu1118d.getWorldPosition(new THREE.Vector3()).z + 0.5)
  }))
  it('closes another aircraft’s pylon on what hangs right under it, by its points file, and leaves a bare one’s braces at rest', () => {
    const st = jet()
    const points = st.x.points as unknown as { carriage: object; hardpoints: Record<string, Hardpoint> }
    points.carriage = {}
    points.hardpoints[8].braces = { blu111: { fore: [0.05, 0.1], after: [0.04, -0.2] } }
    st.loadout = normalize({ 8: { fixture: 'pylon', stores: ['blu111'] } })
    run.apply_stores(st)
    expect(['braces.8.fore', 'braces.8.fore.tilt', 'braces.8.after', 'braces.8.after.tilt', 'braces.9.fore'].map((drive) => run.value(st.x, drive, 'pylon_8'))).toEqual([0.05, 0.1, 0.04, -0.2, 0])
    st.loadout = normalize({ 8: { fixture: 'pylon', stores: [''] } })
    run.apply_stores(st)
    expect(run.value(st.x, 'braces.8.fore', 'pylon_8')).toBe(0)
  })
  it('hangs a wing pylon BRU-32, closes its braces on its bomb, and shows it bare in a match open to air-to-ground', () => {
    const st = jet()
    for (const name of ['pylon_3', 'ejector_3', 'ejector_8']) st.x.object.add(Object.assign(new THREE.Mesh(), { name }))
    st.loadout = normalize({ 8: { fixture: 'pylon', stores: ['blu111'] }, 3: { fixture: 'pylon', stores: [''] } })
    run.apply_stores(st)
    const x = st.x as unknown as { shown: Set<string>; braces: Record<string, number> }
    expect([...x.shown].sort()).toEqual(['ejector_8', 'pylon_3', 'pylon_8'])
    expect(run.value(x, 'braces.8', 'brace_8a')).toBe(ORDNANCE.blu111.diameter)
    expect(run.value(x, 'braces.3', 'brace_3a')).toBe(0)
    expect(run.value(x, 'nothing', 'pylon_3')).toBeUndefined()
    // the rack is the pylon's, which the jet keeps
    const racks = (st as unknown as { racks: { parts: Record<string, THREE.Object3D[]>; nodes: Record<string, THREE.Object3D> } }).racks
    expect(racks.parts.pylon8?.map((o) => o.name).sort()).toEqual(['ejector_8', 'pylon_8'])
    // the bomb hangs beside its rack, its own mount at the top of the store
    // the rack hangs: the node a release copies to fall
    const bomb = racks.nodes.blu1118
    expect(bomb.parent?.name).toBe(st.x.object.getObjectByName('ejector_8')!.parent?.name)
    const mount = new THREE.Vector3(0.1, 0.1365, 0).applyQuaternion(bomb.quaternion).add(bomb.getWorldPosition(new THREE.Vector3()))
    close(mount.x, 0.45)
    close(mount.y, -0.56)
    close(mount.z, 3.44)
    run.ground(true)
    try {
      run.apply_stores(st)
      expect([...x.shown].sort()).toEqual(['ejector_3', 'ejector_8', 'pylon_3', 'pylon_8'])
    } finally {
      run.ground(false)
    }
  })
  it('gives a launcher the parts that fall with it, and the pylon its own', () => {
    const st = jet()
    for (const name of ['pylon_3', 'rack_3']) st.x.object.add(Object.assign(new THREE.Mesh(), { name }))
    Object.assign(st.x.points.hardpoints, { 3: { rounds: { rack_3: rack } } })
    st.loadout = normalize({ 8: { fixture: 'rail', stores: ['9m'] }, 3: { fixture: 'pylon', stores: ['120c'] } })
    run.apply_stores(st)
    const { nodes, parts } = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D>; parts: Record<string, THREE.Object3D[]> } }).racks
    expect(Object.fromEntries(Object.entries(parts).map(([name, own]) => [name, own.map((o) => o.name).sort()]))).toEqual({ rail8: ['rack_8', 'rail_8a'], pylon3: ['pylon_3'], '120c3': ['rack_3'] })
    expect(nodes['120c3']).toBeDefined() // the missile itself, beside what it hung on
  })
  it('lets another aircraft’s round fall without the launcher it lists', () => {
    const st = jet()
    ;(st.x.points as unknown as { carriage: object }).carriage = { '120c8': { parts: ['pylon_8', 'rack_8'], round: { part: 'rack_8', kind: 'aim120c' } } }
    st.loadout = normalize({ 8: { fixture: 'rail', stores: ['120c'] } })
    run.apply_stores(st)
    const { nodes, parts } = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D>; parts: Record<string, THREE.Object3D[]> } }).racks
    expect(nodes['120c8']).toBeDefined()
    expect(parts['120c8']).toBeUndefined()
  })
  it('keeps the parts of the centreline pylon, its tank and the cheek ejector apart', () => {
    const st = jet()
    for (const name of ['pylon_5', 'tank_5', 'ejector_4']) {
      const part = new THREE.Mesh()
      part.name = name
      st.x.object.add(part)
    }
    st.loadout = normalize({ 5: { fixture: 'pylon', stores: ['tank'] }, 4: { fixture: 'rail', stores: [''] } })
    run.apply_stores(st)
    const parts = (st as unknown as { racks: { parts: Record<string, THREE.Object3D[]> } }).racks.parts
    expect(parts.centreline5?.map((o) => o.name)).toEqual(['pylon_5'])
    expect(parts.tank5?.map((o) => o.name)).toEqual(['tank_5'])
    expect(parts.ejector4?.map((o) => o.name)).toEqual(['ejector_4'])
  })
  it('tells which parts fall as one with a tank: its pylon where that goes with it, and nothing where that stays', () => {
    for (const [aircraft, station, expected] of [['typhoon', 5, { tank5: 5, pylon5: 5 }], ['f16c52', 4, { pylon4: 4, tank4: 4 }], ['fa18c', 5, {}]] as const) {
      const st = { ...jet(), aircraft }
      st.loadout = normalize({ [station]: { fixture: 'pylon', stores: ['tank'] } }, aircraft)
      run.apply_stores(st)
      expect((st as unknown as { racks: { joined: object } }).racks.joined, aircraft).toEqual(expected)
    }
  })
  it('takes the old rounds away when the loadout changes', () => {
    const st = jet()
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] }, 8: { fixture: 'rail', stores: ['120c'] } })
    run.apply_stores(st)
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] } })
    run.apply_stores(st)
    let rounds = 0
    st.group.traverse((o) => { if (o.name.startsWith('round_')) rounds++ })
    expect(rounds).toBe(1)
    expect([...(st.x as unknown as { shown: Set<string> }).shown]).toEqual([])
  })
  it('carries the loadout on the distant stages: the parts it shows, and each round where the full model lays it', () => {
    const st = jet()
    const stores = ['pylon_8', 'rack_8', 'rail_8a', 'launcher_8a']
    ;(st.x.points as Record<string, unknown>).stores = stores
    const root = new THREE.Group()
    for (const name of [...stores, 'airframe']) {
      const part = new THREE.Mesh()
      part.name = name
      root.add(part)
    }
    const stage = run.stages_stores(root, st.x)
    st.group.userData.stages = stage
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] }, 8: { fixture: 'rail', stores: ['120c'] } })
    run.apply_stores(st)
    const x = st.x as unknown as { shown: Set<string> }
    for (const name of stores) expect(stage.pieces[name].visible, name).toBe(x.shown.has(name))
    expect(stores.some((name) => !x.shown.has(name))).toBe(true) // a part the loadout leaves off is hidden on the stage too
    const racks = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D> } }).racks
    expect(Object.keys(stage.rounds).sort()).toEqual(Object.keys(racks.nodes).sort())
    st.group.updateMatrixWorld(true)
    for (const [name, full] of Object.entries(racks.nodes)) {
      const far = stage.rounds[name]
      expect(far.parent).toBe(stage.loadout)
      // the stage hangs in the model's own frame, as the exterior's object does here: each round where the full one is
      const at = full.getWorldPosition(new THREE.Vector3())
      expect(far.position.distanceTo(at), name).toBeLessThan(1e-9)
      expect(far.quaternion.angleTo(full.getWorldQuaternion(new THREE.Quaternion())), name).toBeLessThan(1e-9)
      const kind = name.startsWith('9m') ? 'aim9m' : 'aim120c'
      expect((far.children[0] as THREE.Mesh).geometry, name).toBe((run.rounds_far[kind].children[0] as THREE.Mesh).geometry) // its own kind's stage
    }
    // a round fired from the full model leaves the stage too
    run.update_rails(st, 0)
    for (const [name, full] of Object.entries(racks.nodes)) expect(stage.rounds[name].visible, name).toBe(full.visible)
    expect(Object.values(stage.rounds).some((round) => !round.visible)).toBe(true)
    // a fresh loadout takes the old rounds off the stage
    const old = Object.values(stage.rounds)
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] } })
    run.apply_stores(st)
    for (const round of old) expect(round.parent).toBeNull()
  })
  it('holds each store so that its distant stage can stand in for it, but one with folded wings, whose stage has them spread', () => {
    const st = jet()
    st.loadout = normalize({ 9: { fixture: 'rail', stores: ['9m'] }, 8: { fixture: 'rail', stores: ['120c'] } })
    run.points.aim120c.joints = { fin: { motion: 'rotate', drive: 'fold' } }
    try {
      run.apply_stores(st)
    } finally {
      delete run.points.aim120c.joints
    }
    const { nodes } = (st as unknown as { racks: { nodes: Record<string, THREE.Object3D> } }).racks
    expect(Object.values(nodes).map((node) => [node.userData.round, node.children.map((o) => o.name)])).toEqual([['aim120c', ['full']], ['aim9m', ['full']]])
    const hung = (st.x as unknown as { rounds: { name: string; folded: boolean }[] }).rounds
    expect(hung.map((r) => [r.name, r.folded])).toEqual([['120c8', true], ['9m9', false]])
  })
  it('hangs the wingtip pair on a jet whose loadout is not known', () => {
    const st = jet()
    run.apply_stores(st)
    expect(Object.keys((st as unknown as { racks: { nodes: object } }).racks.nodes)).toEqual(['9m9'])
  })
})

describe('the jettison drops our parts', () => {
  it('lets a dropped tank and its pylon fall as copies of the parts the loadout shows', () => {
    const scene = new THREE.Scene()
    const holder = new THREE.Group()
    const tank = new THREE.Mesh()
    tank.name = 'tank_7'
    const pylon = new THREE.Mesh()
    pylon.name = 'pylon_7'
    holder.add(tank, pylon)
    scene.add(holder)
    const falling: { piece: THREE.Object3D }[] = []
    const separate = new Function('THREE', 'scene', 'falling', `${lift('separate_debris')} return separate_debris;`)(THREE, scene, falling) as (
      st: object, names: string[]) => void
    const st = { racks: { nodes: {}, parts: { tank7: [tank], pylon7: [pylon] } }, speed: 0, velx: 0, vely: 0, velz: 0 }
    separate(st, ['tank7'])
    expect(falling.map((f) => f.piece.name)).toEqual(['tank_7'])
    separate(st, ['pylon7'])
    expect(falling.map((f) => f.piece.name)).toEqual(['tank_7', 'pylon_7'])
  })
  it('lets a missile and the launcher it hung on under a pylon fall together', () => {
    const scene = new THREE.Scene()
    const [round, launcher, spare] = ['round_120c3', 'rack_3', 'rack_7'].map((name) => Object.assign(new THREE.Mesh(), { name }))
    scene.add(round, launcher, spare)
    const falling: { piece: THREE.Object3D }[] = []
    const separate = new Function('THREE', 'scene', 'falling', `${lift('separate_debris')} return separate_debris;`)(THREE, scene, falling) as (st: object, names: string[]) => void
    const st = { racks: { nodes: { '120c3': round }, parts: { '120c3': [launcher], '120c7': [spare] } }, speed: 0, velx: 0, vely: 0, velz: 0 }
    separate(st, ['120c3'])
    expect(falling.map((f) => f.piece.name)).toEqual(['round_120c3', 'rack_3'])
  })
  it('lets a tank and the pylon that goes with it fall as one body, each where it hung, and another station\'s as its own', () => {
    const scene = new THREE.Scene(), jet = new THREE.Group()
    jet.position.set(4000, 900, -2500)
    jet.quaternion.setFromEuler(new THREE.Euler(0.4, 2, -0.7))
    scene.add(jet)
    const part = (name: string, x: number, y: number, z: number) => Object.assign(new THREE.Mesh(new THREE.BoxGeometry(x, 0.5, 0.5)), { name }).translateX(x).translateY(y).translateZ(z)
    const tanks = [part('tank_5', 5, -1, -3), part('tank_6', 5, -1, 3)], pylons = [part('pylon_5', 2, -0.4, -3), part('pylon_6', 2, -0.4, 3)]
    jet.add(...tanks, ...pylons)
    scene.updateMatrixWorld(true)
    const falling: { piece: THREE.Object3D; vel: THREE.Vector3; spin: THREE.Vector3; age: number }[] = []
    const { separate, fall } = new Function('THREE', 'scene', 'falling', 'measured', 'sunk', 'ground_height', 'audio_splash', `const _fall_middle=new THREE.Vector3(); ${lift('separate_debris')} ${lift('falling_update')} return { separate:separate_debris, fall:falling_update };`)(
      THREE, scene, falling, measured, () => false, () => 0, () => {}) as { separate: (st: object, names: string[]) => void; fall: (dt: number) => void }
    const st = { racks: { nodes: {}, parts: { tank5: [tanks[0]], tank6: [tanks[1]], pylon5: [pylons[0]], pylon6: [pylons[1]] }, joined: { tank5: 5, pylon5: 5, tank6: 6, pylon6: 6 } }, speed: 0, velx: 200, vely: 0, velz: 0 }
    separate(st, ['tank5', 'pylon5', 'tank6', 'pylon6'])
    expect(falling.map((f) => [f.piece.name, ...f.piece.children.map((child) => child.name)])).toEqual([['tank_5', 'pylon_5'], ['tank_6', 'pylon_6']])
    const places = () => falling.map(({ piece }) => [piece, piece.children[0]].map((one) => (one.updateWorldMatrix(true, false), one.matrixWorld.clone())))
    for (const [side, pair] of places().entries())
      for (const [at, hung] of [tanks[side], pylons[side]].entries()) pair[at].elements.forEach((value, k) => expect(value).toBeCloseTo(hung.matrixWorld.elements[k], 6))
    const apart = () => places().map(([tank, pylon]) => tank.invert().multiply(pylon).elements), before = apart(), turned = falling.map(({ piece }) => piece.quaternion.clone())
    for (const f of falling) f.spin.set(1, -0.7, 2)
    for (let k = 0; k < 120; k++) fall(1 / 60)
    falling.forEach(({ piece }, k) => expect(piece.quaternion.angleTo(turned[k])).toBeGreaterThan(0.5))
    apart().forEach((now, side) => now.forEach((value, k) => expect(value).toBeCloseTo(before[side][k], 6)))
  })
  it('takes every part a station shows but its pylon, whatever hung there', () => {
    let seen = 0
    for (const [index, station] of airframe('fa18c').stores.stations.entries()) {
      const number = index + 1
      if (station.fixed) continue
      for (const fixture of station.fixtures) for (const store of new Set((fixture.places ?? [{}]).flatMap((place) => Object.keys(place)).concat(''))) {
        const slot = normalize({ [number]: { fixture: fixture.name, stores: (fixture.places ?? []).map(() => store) } })[number]
        const left = jettison({ [number]: slot }, number, 'rack')[number], keeps = entries(number, left)
        const shown = parts(number, slot, true), stays = parts(number, left, true)
        const fallen = entries(number, slot).filter((name) => !keeps.includes(name)).flatMap((name) => owned(number, slot, name, shown))
        expect(fallen.sort(), `${number} ${fixture.name} ${store}`).toEqual(shown.filter((part) => !stays.includes(part)).sort())
        const pylon = [2, 3, 5, 7, 8].includes(number) && fixture.name
        expect(stays.includes(`pylon_${number}`), `${number} ${fixture.name} ${store}`).toBe(!!pylon)
        seen += fallen.length
      }
    }
    expect(seen).toBeGreaterThan(40) // parts fell at all
  })
})

describe('the engine hands the cores what each jet carries', () => {
  const row = (name: string, bit: number, kind: number, station: number, fixture = false): Fitment =>
    ({ name, bit, kind, station, mass: 1, area: 0, fuel: 0, lateral: 0, fixture })
  const book = resolve({
    stores: [row('9m1', 0, 0, 1), row('9m9', 1, 0, 9), row('rail2', 2, 4, 2, true), row('9m2a', 4, 0, 2), row('shoulder2b', 5, 3, 2),
      row('ejector4', 6, 8, 4, true), row('120c4', 7, 1, 4), row('centreline5', 8, 7, 5, true), row('tank5', 9, 2, 5)],
    points: 10, default: ['9m1', '9m9'], internal: 4900, empty: 10700,
  })
  const tips = normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } })
  const wing = normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 2: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } })

  it('drops a station\'s stores, or its rack with them, never its pylon and never a wingtip', () => {
    const names = new Function('stores_entries', 'stores_hardware', 'stores_throws', 'stores_jettison', `const ownship={}; ${lift('departure_names')} return departure_names;`)(entries, hardware, throws, jettison) as
      (station: number, slot: unknown, what: string) => string[]
    expect(names(4, { fixture: 'rail', stores: ['120c'] }, 'stores')).toEqual(['120c4'])
    expect(names(4, { fixture: 'rail', stores: ['120c'] }, 'rack')).toEqual(['ejector4', '120c4'])
    expect(names(5, { fixture: 'pylon', stores: ['tank'] }, 'stores')).toEqual(['tank5'])
    expect(names(5, { fixture: 'pylon', stores: ['tank'] }, 'rack')).toEqual(['tank5'])
    expect(names(1, { fixture: 'rail', stores: ['9m'] }, 'rack')).toEqual([])
  })

  it("fits the ownship's core with its loadout, again only when the loadout changes", () => {
    const world = { book: null as unknown, rev: 0, built: 0 }
    const run = new Function('stores_fitting', 'world', `
      const ownship={ loadout:null }, loadout=()=>world.flown;
      const stores_catalog=()=>world.book;
      let loadout_rev=0;
      ${lift('own_fitting_memo')}
      ${lift('own_fitting')}
      return { own_fitting, ownship, bump:()=>loadout_rev++ };`)((...given: Parameters<typeof fitting>) => { world.built++; return fitting(...given) }, world) as
      { own_fitting: () => string | undefined; ownship: { loadout: unknown }; bump: () => void }
    ;(world as { flown?: unknown }).flown = tips
    expect(run.own_fitting(), 'before the catalogue').toBeUndefined()
    world.book = book
    // the text the core reads (world wasm fitting_parse), built once a loadout: a frame builds none
    for (let frame = 0; frame < 3; frame++) expect(run.own_fitting()).toBe(fitting(tips, book).join(','))
    expect(world.built).toBe(1)
    run.ownship.loadout = wing
    run.bump()
    for (let frame = 0; frame < 3; frame++) expect(run.own_fitting()).toBe(fitting(wing, book).join(','))
    expect(world.built).toBe(2)
    expect(run.own_fitting()!.split(',')[4]).toBe('0') // the AIM-9 on station 2's outboard point
  })

  it("tells the ownship's core what its dispensers have let go, as text by point, '' while none has", () => {
    const world = { book: null as unknown, counts: [0, 0, 0], built: 0 }
    const run = new Function('world', `
      const ownship={ loadout:{} }, loadout=()=>null, stores_catalog=()=>world.book, stores_spent=()=>{ world.built++; return world.counts; };
      let loadout_rev=0;
      ${lift('own_spent_memo')}
      ${lift('own_spent')}
      return { own_spent, bump:()=>loadout_rev++ };`)(world) as { own_spent: () => string; bump: () => void }
    expect(run.own_spent(), 'before the catalogue').toBe('')
    world.book = book
    for (let frame = 0; frame < 3; frame++) expect(run.own_spent()).toBe('')
    expect(world.built).toBe(1)
    world.counts = [0, 3, 0]
    run.bump()
    for (let frame = 0; frame < 3; frame++) expect(run.own_spent()).toBe('0,3,0')
    expect(world.built).toBe(2)
  })

  it("hands the bandit's hulk its fitting beside its rack", () => {
    const calls: unknown[][] = []
    const run = new Function('stores_mask', 'stores_fitting', 'sequence', 'book', 'calls', `
      const stores_catalog=()=>book, battle_rigged=true, stores_revised=()=>0, battle_racks=(...a)=>calls.push(a);
      const bandit={ loadout:null, msl:undefined, amraam:undefined };
      let loadout_rev=0;
      ${lift('bandit_rack_memo')}
      ${lift('bandit_racks')}
      return { bandit_racks, bandit, bump:()=>loadout_rev++ };`)(mask, fitting, (st: { loadout: never }) => order(st.loadout), book, calls) as
      { bandit_racks: () => void; bandit: { loadout: unknown }; bump: () => void }
    run.bandit.loadout = tips
    run.bandit_racks()
    expect(calls[calls.length - 1]).toEqual([0, mask(tips, 0, book), fitting(tips, book).join(',')])
    const railed = normalize({ ...tips, 2: { fixture: 'rail', stores: [''] } }) // as many rounds, an empty rail more
    run.bandit.loadout = railed
    run.bump()
    run.bandit_racks()
    expect(calls[calls.length - 1]).toEqual([0, mask(railed, 0, book), fitting(railed, book).join(',')])
    expect(fitting(railed, book)).not.toEqual(fitting(tips, book))
  })

  it('names the rounds the battle core says burn on a jet, by what its loadout hangs there', () => {
    const adopted: string[][] = []
    const cooked = new Function('stores_masked', 'book', 'stores_standard', 'adopt', `const stores_catalog=()=>book; ${lift('cooked')} return cooked;`)(
      masked, book, standard, (_st: unknown, names: string[]) => adopted.push(names)) as (st: object, mask: number) => void
    cooked({ loadout: wing }, 2 ** 4 + 2 ** 1)
    expect(adopted[adopted.length - 1].sort()).toEqual(['9m2a', '9m9'])
    cooked({}, 2 ** 0)
    expect(adopted[adopted.length - 1]).toEqual(['9m1']) // a jet with no known loadout carries the wingtip pair
  })

  it('jams the rack the battle core or the server names on the pilot\'s jet, once', () => {
    const book = resolve({ stores: [row('bru332', 3, 0, 2, true), row('bru338', 6, 0, 8, true), row('blu1112c', 7, 1, 2), row('blu1112d', 8, 1, 2), row('blu1118c', 9, 1, 8), row('blu1118d', 10, 1, 8)], points: 11, default: [], internal: 4900, empty: 10700 })
    const run = new Function('stores_seized', 'stores_jammed', 'book', 'loadout', `let ddi_dirty=false, aiming_at=5; const ownship={ aircraft:'fa18c', loadout }, stores_catalog=()=>book;
      ${lift('rack_jam')} ${lift('seized')} return { ownship, seized, rack_jam, dirty:()=>{ const was=[ddi_dirty, aiming_at]; ddi_dirty=false; aiming_at=5; return was; } };`)(
      seized, jammed, book, normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] }, 8: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })) as {
      ownship: { loadout: ReturnType<typeof normalize> }; seized(mask: number): void; rack_jam(stations: number[]): void; dirty(): unknown[] }
    const racks = () => ['2', '8'].map((station) => !!run.ownship.loadout[station].jammed)
    run.seized(0)
    expect([racks(), run.dirty()]).toEqual([[false, false], [false, 5]])
    run.seized(2 ** book.stores[book.index.get('bru338')!].bit)
    expect([racks(), run.dirty()]).toEqual([[false, true], [true, -1e9]]) // the page is drawn again and the aim worked out again
    run.seized(2 ** book.stores[book.index.get('bru338')!].bit) // every step says so again
    expect(run.dirty()).toEqual([false, 5])
    run.rack_jam([2])
    expect(racks()).toEqual([true, true])
  })
})

// What a dispenser lets go is drawn as its own model (engine.ts held_piece), so
// one whose file is here but not in built falls unseen.
describe('what a dispenser lets go', () => {
  it('has its model among the built, wherever its file is', () => {
    const let_go = Object.values(ORDNANCE).flatMap((store) => (store.holds ? [store.holds.store] : []))
    expect([...new Set(let_go)].sort()).toEqual(['apkws', 'hydra70', 'luu2', 'zuni'])
    for (const store of let_go) {
      const files = [KINDS[store], `${KINDS[store]}-new`].map((name) => fileURLToPath(new URL(`../assets/${name}.glb`, import.meta.url)))
      expect(Boolean(models[KINDS[store]]), store).toBe(files.some((file) => existsSync(file)))
    }
  })
})

describe('the model viewer', () => {
  const viewer = readFileSync(process.env.AIR_VIEWER_SOURCE ?? fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8') // AIR_VIEWER_SOURCE: a negative control's scratch copy

  it('lists the bombs built, and hangs them on the jet, for everyone who opens it', () => {
    const listed = viewer.split('\n').filter((line) => line.includes('`${kind}-new.glb`'))
    expect(listed).toHaveLength(1)
    expect(listed[0]).toMatch(/^\s*\.\.\.Object\.entries\(built\)\.map\(.*\),$/)
    const fetched = viewer.split('\n').filter((line) => /\bconst bombs\b/.test(line))
    // those this copy has, as its list of models is of (lib/held.ts)
    expect(fetched).toEqual(['    const bombs = (Object.keys(built) as Kind[]).filter((kind) => present(built[kind]!.url))'])
    expect(viewer).toContain('const models = MODELS.filter((m) => present(m.url))')
    expect(viewer).toContain('{models.map((m) => (')
    expect(viewer).toContain('outfit(jet, LOADOUTS[worn].stores, missiles, FITTINGS, true)')
    expect(viewer).not.toMatch(/\bavailable\(|developer=1/) // no model in progress waits on developer mode
  })

  // a round that has shipped, its files in git under its own name
  it('lists a shipped round by its own file, with its distant stage and its moving parts', () => {
    expect(models.hq10?.file).toBe('hq10.glb')
    expect(viewer).toContain('model.file ?? `${kind}-new.glb`')
    const moving = viewer.match(/^const POINTS = .*\.\.\/assets\/\{(.*?)\}\.json/m)![1].split(',')
    for (const [kind, model] of Object.entries(models).filter(([, one]) => one.file)) {
      const name = kind === 'lau131-apkws' ? 'lau131' : kind // the same launcher, loaded with other rockets
      expect(model.file).toBe(`${name}.glb`)
      expect(model.url).toContain(`/${name}.glb`)
      // the folding PL-15 rides only in the J-35's shut bay, and flies as the PL-15; the targeting pod's pylon never leaves the jet, and is drawn whole, as the LUU-2 flare is; the AIM-9X's is in rounds-far.glb with the AIM-9M's and AIM-120C's
      if (!['pl15e', 'litening-pylon', 'luu2', 'aim9x'].includes(kind)) expect(model.far).toContain(`/${kind}-far.glb`)
      expect(moving).toContain(name)
    }
  })

  // a store that hangs comes from hang.ts and again from its aircraft's own list
  it('lists each model once', () => {
    const kept = viewer.match(/^\s+\.filter\((\(entry, k, all\) => .*)\) \/\/.*$/m)
    expect(kept).not.toBeNull()
    const once = new Function(`return ${kept![1]}`)() as (entry: { name: string }, k: number, all: { name: string }[]) => boolean
    const named = ['mk82', 'cbu87', 'luu2', 'cbu87', 'tank600', 'luu2'].map((name) => ({ name }))
    expect(named.filter(once).map((entry) => entry.name)).toEqual(['mk82', 'cbu87', 'luu2', 'tank600'])
  })
})

// A round's moving parts turn or slide on their own drive by their schedule,
// held at its ends; other motions and other drives leave their nodes alone.
describe('pose', () => {
  it("turns or slides each joint's node by its schedule on its drive", () => {
    const root = new THREE.Group()
    const blade = new THREE.Object3D()
    blade.name = 'blade_1'
    const wire = new THREE.Object3D()
    wire.name = 'hung'
    const rod = new THREE.Object3D()
    rod.name = 'rod'
    rod.position.set(0, 0.25, 0)
    root.add(blade, wire, rod)
    const points: Points = {
      points: { length: 2, mount: [0, 0.14, 0] },
      joints: {
        blade_1: { motion: 'rotate', drive: 'open', axis: [0, 0, 2], keys: [[0, 0], [1, 1.2]] },
        hung: { motion: 'show', drive: 'hung', keys: [[0, 0], [1, 1]] },
        rod: { motion: 'slide', drive: 'open', axis: [1, 0, 0], keys: [[0, 0], [1, 0.1]] },
      },
    }
    const turned = () => 2 * Math.atan2(blade.quaternion.z, blade.quaternion.w)
    pose(root, points, 'open', 0.5)
    expect(turned()).toBeCloseTo(0.6, 9)
    pose(root, points, 'open', 3)
    expect(turned()).toBeCloseTo(1.2, 9)
    pose(root, points, 'stores', 0)
    expect(turned()).toBeCloseTo(1.2, 9)
    expect(wire.quaternion.equals(new THREE.Quaternion())).toBe(true)
    // the slide moves its node from where it rests, without turning it, and
    // posing again starts from its rest, not from where the last pose left it
    expect(rod.quaternion.equals(new THREE.Quaternion())).toBe(true)
    expect(rod.position.toArray()).toEqual([0.1, 0.25, 0])
    pose(root, points, 'open', 0.5)
    pose(root, points, 'open', 0.5)
    expect(rod.position.x).toBeCloseTo(0.05, 9)
    expect(rod.position.y).toBe(0.25)
  })
})
