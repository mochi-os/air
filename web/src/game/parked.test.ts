// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import type { Puff } from './damage'
import { blazing, BURNING, DESTROYED, Parked, recorded, report, type Report, type Stand, WHOLE, written } from './parked'

const berth = (x: number, y: number) => ({ position: [x, y, 0] as [number, number, number], attitude: [0, 0, 0, 1] as [number, number, number, number] })
const stands: Stand[] = [
  { name: 'fa18c', whole: berth(0, 7), wreck: berth(0, 6) },
  { name: 'kc30a', whole: berth(100, 10), wreck: berth(100, 8) },
  { name: 'fa18c', whole: berth(20, 7), wreck: berth(20, 6) },
]

// A light model as tools/parked builds one: a 17 m long body, its legs and glass, and two far shapes of the first two
function model(long = 17): THREE.Group {
  const group = new THREE.Group()
  for (const name of ['body', 'legs', 'glass', 'far_body', 'far_legs', 'dim_body', 'dim_legs']) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(long, 2, 10), new THREE.MeshStandardMaterial({ name: name === 'glass' ? 'parked_glass' : 'paint' }))
    mesh.name = name
    if (/^(far|dim)_/.test(name)) mesh.userData.moved = name.startsWith('far') ? 0.03 : 0.15
    group.add(mesh)
  }
  return group
}
const dressed = () => {
  const lot = new Parked(stands)
  const casts = [...['fa18c', 'kc30a'].map((name) => lot.dress(name, model(name === 'kc30a' ? 59 : 17), (m) => m))]
  lot.show('fa18c')
  lot.show('kc30a')
  return { lot, casts }
}
const drawn = (lot: Parked) => lot.group.children.map((o) => [o.name, (o as THREE.InstancedMesh).count])
const at = (lot: Parked, part: number, slot: number) => {
  const m = new THREE.Matrix4()
  ;(lot.group.children[part] as THREE.InstancedMesh).getMatrixAt(slot, m)
  return new THREE.Vector3().setFromMatrixPosition(m).toArray()
}
const gone = (number: number, since = 10): Report => ({ number, status: DESTROYED, by: 0, since })

describe('the reports of the parked aircraft', () => {
  it('are read only when they name one there and what may become of it', () => {
    expect(report({ number: 2, status: 1, by: 3, since: 4.5 }, 3)).toEqual({ number: 2, status: BURNING, by: 3, since: 4.5 })
    expect(report({ number: 2, status: 2, since: 4 }, 3)?.by).toBe(-1)
    for (const bad of [null, 'x', {}, { number: 3, status: 1, since: 0 }, { number: -1, status: 1, since: 0 }, { number: 0.5, status: 1, since: 0 }, { number: 0, status: 3, since: 0 }, { number: 0, status: 1 }]) expect(report(bad, 3)).toBeNull()
  })

  it('are news once, and only of worse', () => {
    const { lot } = dressed()
    expect(lot.take({ number: 0, status: BURNING, by: 1, since: 5 })).toBe(true)
    expect(lot.take({ number: 0, status: BURNING, by: 1, since: 6 })).toBe(false)
    expect(lot.take(gone(0))).toBe(true)
    expect(lot.take({ number: 0, status: BURNING, by: 1, since: 12 })).toBe(false)
    expect([4, 5, 9.9, 10].map((time) => lot.status(0, time))).toEqual([WHOLE, BURNING, BURNING, DESTROYED])
    expect(lot.reports()).toHaveLength(2)
    lot.forget()
    expect(lot.status(0)).toBe(WHOLE)
  })

  it('of a recording stand in for the flight\'s own while it is replayed', () => {
    const { lot } = dressed()
    lot.take(gone(1))
    lot.replay([gone(2, 30)])
    expect([lot.status(1), lot.status(2, 29), lot.status(2, 31)]).toEqual([WHOLE, WHOLE, DESTROYED])
    expect(lot.reports()).toEqual([gone(1)])
    lot.replay(null)
    expect([lot.status(1), lot.status(2)]).toEqual([DESTROYED, WHOLE])
  })

  it('are written in a recording by its clock, and read back from it', () => {
    const lit: Report = { number: 1, status: BURNING, by: 2, since: 100 } // 40 s before the recording began, by the flight's clock
    const frames = [
      { time: 0, properties: { Condition: written(lit, 140) } },
      { time: 60, properties: { Condition: written({ ...lit, status: DESTROYED, since: 199.5 }, 200) } },
    ]
    expect(recorded(1, frames, 3)).toEqual([{ ...lit, since: -40 }, { ...lit, status: DESTROYED, since: 59.5 }])
    expect(recorded(1, [{ time: 0, properties: {} }, { time: 1, properties: { Condition: 'not JSON' } }, { time: 2, properties: { Condition: 'null' } }], 3)).toEqual([])
    expect(recorded(7, frames, 3)).toEqual([])
  })

  it('count the ones a slot destroyed', () => {
    const { lot } = dressed()
    lot.take(gone(0))
    lot.take({ ...gone(1), by: 4 })
    lot.take({ number: 2, status: BURNING, by: 0, since: 3 })
    expect([lot.destroyed(0), lot.destroyed(4), lot.destroyed(1)]).toEqual([1, 1, 0])
  })
})

describe('the parked aircraft drawn', () => {
  it('stand unseen until their type is shown', () => {
    const lot = new Parked(stands)
    const { parts, cast, tops } = lot.dress('fa18c', model(), (m) => m)
    lot.look(new THREE.Vector3(0, 10, 30), 1300)
    expect(parts.every((p) => !p.visible && p.count === 0)).toBe(true)
    expect(cast.map((c) => c.name)).toEqual(['body', 'legs'])
    expect(tops).toHaveLength(16) // the corners round both
    lot.show('fa18c')
    expect(lot.look(new THREE.Vector3(0, 10, 30), 1300)).toBe(true)
    expect(drawn(lot)).toEqual([['body', 2], ['legs', 2], ['glass', 2], ['far_body', 0], ['far_legs', 0], ['dim_body', 0], ['dim_legs', 0]])
    expect([at(lot, 0, 0), at(lot, 0, 1)]).toEqual([[0, 7, 0], [20, 7, 0]])
  })

  it('take their far shapes where those are out by less than shows, and nothing where they are a speck', () => {
    const { lot } = dressed()
    const counts = (away: number) => {
      lot.look(new THREE.Vector3(0, 10, away), 1300)
      return drawn(lot).map(([, count]) => count)
    }
    expect(counts(30)).toEqual([2, 2, 2, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0]) // the tanker's near end is 75 m off, where 30 mm is half a pixel
    expect(counts(250)).toEqual([0, 0, 0, 2, 2, 0, 0, 0, 0, 0, 1, 1, 0, 0]) // 30 mm is 0.16 of a pixel, 150 mm 0.8
    expect(counts(1000)).toEqual([0, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 0, 1, 1])
    expect(counts(30000)).toEqual([...Array(12).fill(0), 1, 1]) // the tanker alone is over a pixel long
    expect(counts(90000)).toEqual(Array(14).fill(0))
  })

  it('lie on their bellies charred once destroyed, without their legs or their glass, and cast so', () => {
    const { lot, casts } = dressed()
    const eye = new THREE.Vector3(0, 10, 30)
    expect(lot.look(eye, 1300)).toBe(true)
    expect(lot.look(eye, 1300)).toBe(false)
    expect(lot.look(new THREE.Vector3(0, 10, 300), 1300)).toBe(false) // another shape, the same shadow
    lot.look(eye, 1300)
    lot.take(gone(2))
    expect(lot.look(eye, 1300)).toBe(true)
    expect(drawn(lot).slice(0, 5)).toEqual([['body', 2], ['legs', 1], ['glass', 1], ['far_body', 0], ['far_legs', 0]])
    expect(at(lot, 0, 1)).toEqual([20, 6, 0])
    lot.look(new THREE.Vector3(0, 10, 1000), 1300)
    expect(drawn(lot).slice(5, 7)).toEqual([['dim_body', 2], ['dim_legs', 1]])
    lot.look(eye, 1300)
    const colour = (slot: number) => {
      const c = new THREE.Color()
      ;(lot.group.children[0] as THREE.InstancedMesh).getColorAt(slot, c)
      return c.r
    }
    expect(colour(0)).toBe(1)
    expect(colour(1)).toBeLessThan(0.1)
    expect(casts[0].cast.map((c) => c.count)).toEqual([2, 1])
  })
})

describe('the fires of the parked aircraft', () => {
  it('burn small while it stands, full once it has gone up, and out within a quarter of an hour', () => {
    const told: Report[] = [{ number: 0, status: BURNING, by: 0, since: 100 }, gone(0, 160)]
    expect(blazing(told, 99)).toBeNull()
    expect(blazing([told[0]], 130)?.fire).toBeCloseTo(0.35)
    expect(blazing(told, 161)?.fire).toBe(1)
    expect(blazing(told, 161)?.blaze).toEqual({ lit: 100, dark: 1060 })
    const later = [500, 800, 1050].map((time) => blazing(told, time)!.fire)
    expect(later[0]).toBeGreaterThan(later[1])
    expect(later[1]).toBeGreaterThan(later[2])
    expect(later[2]).toBeGreaterThan(0)
    expect(blazing(told, 1061)?.fire).toBe(0)
  })

  it('are laid from the clock alone, over the one that burns, and not seen from afar', () => {
    const { lot } = dressed()
    const burn = (time: number, away = 200) => {
      const smokes: Puff[] = [], tongues: Puff[] = [], lit: unknown[] = []
      lot.burn(time, new THREE.Vector3(100, 10, away), (p) => ({ x: p.x + 1000, y: p.y, z: p.z }), () => ({ x: 5, z: 0 }), 1, smokes, tongues, (place, wide, fire) => lit.push([place[0], wide, fire]))
      return { smokes, tongues, lit }
    }
    expect(burn(20)).toEqual({ smokes: [], tongues: [], lit: [] })
    lot.take(gone(1))
    const { smokes, tongues, lit } = burn(60)
    expect(smokes.length).toBeGreaterThan(10)
    expect(tongues.length).toBeGreaterThan(5)
    expect(lit).toEqual([[1100, expect.closeTo(0.27 * 59, 5), 1]])
    expect(tongues.every((p) => Math.abs(p.x - 1100) < 20)).toBe(true)
    expect(burn(60)).toEqual({ smokes, tongues, lit })
    expect(burn(60, 50000).smokes).toEqual([])
    const after = burn(10 + 900 + 1)
    expect([after.tongues, after.lit]).toEqual([[], []])
    expect(after.smokes.length).toBeGreaterThan(0) // the last of it still going up
  })
})
