// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import type { Puff } from './damage'
import { blazing, built, BURNING, DESTROYED, near, Parked, recorded, report, type Report, type Stand, WHOLE, written } from './parked'

const berth = (x: number, y: number) => ({ position: [x, y, 0] as [number, number, number], attitude: [0, 0, 0, 1] as [number, number, number, number] })
const ashore = { folded: false, ship: '' }
const stands: Stand[] = [
  { name: 'fa18c', ...ashore, whole: berth(0, 7), wreck: berth(0, 6) },
  { name: 'kc30a', ...ashore, whole: berth(100, 10), wreck: berth(100, 8) },
  { name: 'fa18c', ...ashore, whole: berth(20, 7), wreck: berth(20, 6) },
]
// and on two ships' decks
const everywhere: Stand[] = [
  ...stands,
  { name: 'fa18c', folded: true, ship: 'ford', whole: berth(-123, 2), wreck: berth(-123, 1) },
  { name: 'f35b', folded: false, ship: 'wales', whole: berth(-121, 2), wreck: berth(-121, 1) },
  { name: 'fa18c', folded: true, ship: 'ford', whole: berth(-42, 2), wreck: berth(-42, 1) },
]

// A light model as tools/parked builds one: a 17 m long body, its legs and glass, and two far shapes of the first two
function model(long = 17, high = 2): THREE.Group {
  const group = new THREE.Group()
  for (const name of ['body', 'legs', 'glass', 'far_body', 'far_legs', 'dim_body', 'dim_legs']) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(long, high, 10), new THREE.MeshStandardMaterial({ name: name === 'glass' ? 'parked_glass' : 'paint' }))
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

describe('a parked aircraft in the model viewer', () => {
  it('is listed by its file, and drawn as it stands close by with its glass blended', () => {
    expect(Object.keys(built)).toContain('fa18c-parked.glb')
    const scene = new THREE.Group()
    for (const name of ['body', 'legs', 'far_body', 'far_legs', 'dim_body', 'dim_legs', 'glass']) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ name: name === 'glass' ? 'parked_glass' : 'paint' }))
      mesh.name = name
      scene.add(mesh)
    }
    const jet = near(scene)
    expect(jet.children.filter((o) => o.visible).map((o) => o.name)).toEqual(['body', 'legs', 'glass'])
    const pane = (jet.getObjectByName('glass') as THREE.Mesh).material as THREE.Material
    expect(pane).toMatchObject({ transparent: true, depthWrite: false, vertexColors: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, userData: { glass: true } })
    // the library's own is left as it was
    expect(scene.children.every((o) => o.visible)).toBe(true)
    expect(((scene.getObjectByName('glass') as THREE.Mesh).material as THREE.Material).transparent).toBe(false)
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
      lot.burn(time, new THREE.Vector3(100, 10, away), (_, [x, y, z]) => [x + 1000, y, z], () => ({ x: 5, z: 0 }), 1, smokes, tongues, (place, wide, fire) => lit.push([place[0], wide, fire]))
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

describe('the aircraft parked on a ship', () => {
  const deck = () => {
    const lot = new Parked(everywhere, 'ford')
    const dressed = lot.dress('fa18c-folded', model(17, 8), (m) => m, 'far_')
    lot.show('fa18c-folded')
    return { lot, ...dressed }
  }

  it('are hers alone, by their numbers among them all, and drawn from their folded model', () => {
    const { lot } = deck()
    expect(lot.names).toEqual(['fa18c-folded'])
    expect(new Parked(everywhere).names).toEqual(['fa18c', 'kc30a'])
    expect([0, 3, 4, 5].map((n) => lot.has(n))).toEqual([false, true, false, true])
    const told: number[] = []
    lot.each((n, s) => told.push(n, s.whole.position[0]))
    expect(told).toEqual([3, -123, 5, -42])
    expect(lot.middle.toArray()).toEqual([-123, 2, 0])
    lot.look(new THREE.Vector3(-80, 10, 30), 1300)
    expect(drawn(lot).slice(0, 4)).toEqual([['body', 2], ['legs', 2], ['glass', 2], ['far_body', 0]])
    expect([at(lot, 0, 0), at(lot, 0, 1)]).toEqual([[-123, 2, 0], [-42, 2, 0]])
    expect(lot.long(5)).toBe(17)
  })

  it('throw the shadow of the shape asked for, and of the wreck once one is gone', () => {
    const { lot, cast } = deck()
    expect(cast.map((c) => c.name)).toEqual(['far_body', 'far_legs'])
    const eye = new THREE.Vector3(-80, 10, 30)
    expect(lot.look(eye, 1300)).toBe(true)
    expect(cast.map((c) => c.count)).toEqual([2, 2])
    lot.take(gone(5))
    expect(lot.look(eye, 1300)).toBe(true)
    expect(cast.map((c) => c.count)).toEqual([2, 1])
    expect(drawn(lot).slice(0, 2)).toEqual([['body', 2], ['legs', 1]])
    expect(lot.look(eye, 1300)).toBe(false)
  })

  it('burn where the ship carries them: their smoke lies back along her track, and none once the sea is over it', () => {
    const { lot } = deck()
    lot.take(gone(5))
    const burn = (path: Parameters<Parked['burn']>[2]) => {
      const smokes: Puff[] = [], tongues: Puff[] = [], lit: number[][] = []
      lot.burn(60, new THREE.Vector3(-42, 10, 200), path, () => ({ x: 0, z: 4 }), 1, smokes, tongues, (place) => lit.push(place.slice(0, 2)))
      return { smokes, tongues, lit }
    }
    const { smokes, tongues, lit } = burn((time, [x, y, z]) => [x + 15 * time, y, z])
    expect(lit).toEqual([[-42 + 15 * 60, 1 + 2]]) // from half way up its body
    expect(tongues.every((p) => Math.abs(p.x - 858) < 20 && p.wind!.x === -15 && p.wind!.z === 4)).toBe(true)
    const along = smokes.map((p) => p.x)
    expect(Math.min(...along)).toBeLessThan(200) // let go 50 s ago, 750 m back
    expect(Math.max(...along)).toBeGreaterThan(840)
    expect(burn(() => null)).toEqual({ smokes: [], tongues: [], lit: [] })
  })
})

// The engine's own lines that hang them on a ship, run against one posed as the core has her
describe('the engine with aircraft parked on a ship', () => {
  const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lift = (name: string) => {
    const start = source.indexOf(`\nfunction ${name}(`)
    if (start < 0) throw new Error(`${name} not found in engine.ts`)
    let depth = 0
    for (let i = source.indexOf('{', source.indexOf(')', start)); i < source.length; i++) {
      if (source[i] === '{') depth++
      else if (source[i] === '}' && --depth === 0) return source.slice(start, i + 1)
    }
    throw new Error(`${name} never closes`)
  }
  const line = (pattern: RegExp) => pattern.exec(source)?.[0] ?? expect.fail(`${pattern} not found in engine.ts`)
  type Laid = { id: number; x: number; y: number; z: number; pitch: number; yaw: number; name: string; condition?: string }
  const harness = () =>
    new Function('THREE', 'Parked', 'stands', 'PARKED_KIND', 'parked_written', `const D2R=Math.PI/180, scene=new THREE.Scene(), world_up=new THREE.Vector3(0,1,0), camera=new THREE.PerspectiveCamera();
      ${line(/\nconst CHART=[^\n]*/)}${line(/\nlet CARRIER_YD=[^\n]*/)}
      let CARRIER={ x:0, z:0, deckY:19.9, height:19.9 }, SHIP={ key:"ford" }, nav={ stations:[] }, body=null, sim_time=0, record_started=1, carrier_time=50;
      ${line(/\nfunction rig_fresh\([^\n]*/)}${line(/\nlet carrier_rig=[^\n]*/)}${line(/\nconst _hang_turn=[^\n]*/)}${line(/\nconst _charted_up=[^\n]*/)}
      const pod_eye=(eye)=>eye, ols_follow=()=>{}, ship_body=()=>body, with_ship=(b,f)=>f(b), aircraft_recorded=name=>name, chart_point=p=>({ x:p.x+7, y:p.y, z:p.z }), homeward=p=>({ x:p.x-7, y:p.y, z:p.z });
      const ford={ SHIP, CARRIER, carrier_rig, number:2, under:false }, sailing=[ford];
      ${line(/\nconst lot_sent=[^\n]*/)}
      const lots=["","ford","wales"].map(ship=>({ lot:new Parked(stands,ship) }));
      ${line(/\nconst LOT_OBJECT=[^\n]*/)}${line(/\nlet lot_noted=[^\n]*/)}
      ${['carrier_set', 'carrier_hang', 'lot_of', 'lot_ship', 'lot_moor', 'lot_point', 'lot_eye', 'lot_place', 'lot_record'].map(lift).join('\n')}
      return { lots, ford, moor:lot_moor, point:lot_point, of:lot_of, hang:carrier_hang, rig:carrier_rig, model(m){ body=m; },
        eye(l,at){ camera.position.copy(at); camera.updateMatrixWorld(); return lot_eye(l); }, record(at){ sim_time=at; const list=[]; lot_record(list); return list; } };`)(THREE, Parked, everywhere, 'Ground+Static', written)

  // steaming north-east, bow up and heeling, well away from where the chart has her
  const at = new THREE.Vector3(3000, 21, -800)
  const turn = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.02, 0.7, 0.01, 'YXZ'))
  const aboard = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z).applyQuaternion(turn).add(at)

  it('stands them where the core does: at her deck, turned and heeling as she is', () => {
    const e = harness(), hers = e.lots[1]
    e.hang(at, turn)
    expect(e.moor(hers)).toBe(false) // nothing of her is drawn yet
    e.model({})
    expect(e.moor(hers)).toBe(true)
    for (const p of [new THREE.Vector3(-123, 2, 31), new THREE.Vector3(80, 0, -25)]) expect(e.point(hers, p).distanceTo(aboard(p.x, p.y, p.z))).toBeLessThan(1e-6)
    expect(e.eye(hers, aboard(-123, 5, 40)).distanceTo(new THREE.Vector3(-123, 5, 40))).toBeLessThan(1e-6)
    expect(e.eye(e.lots[0], new THREE.Vector3(27, 5, 40)).toArray()).toEqual([20, 5, 40])
    expect([0, 5, 4].map((n) => e.lots.indexOf(e.of(n)))).toEqual([0, 1, 2])
    e.ford.under = true
    expect(e.moor(hers)).toBe(false)
    expect(e.moor(e.lots[2])).toBe(false) // a ship not at sea
    expect(e.moor(e.lots[0])).toBe(true)
  })

  it('records each as it begins and at its news, and those aboard again as she carries them on', () => {
    const e = harness()
    e.hang(at, turn)
    e.model({})
    const first: Laid[] = e.record(0)
    expect(first.map((o) => [o.id, o.name])).toEqual([[220, 'fa18c'], [221, 'kc30a'], [222, 'fa18c'], [223, 'fa18c'], [225, 'fa18c']])
    const there = aboard(-123, 2, 0)
    expect([first[3].x, first[3].y, first[3].z]).toEqual([expect.closeTo(there.x, 6), expect.closeTo(there.y, 6), expect.closeTo(there.z, 6)])
    expect(first[3].yaw).toBeCloseTo(90 - (0.7 * 180) / Math.PI, 1) // by the compass
    expect(first[0].x).toBe(7)
    expect(e.record(4)).toEqual([])
    e.hang(at.clone().add(new THREE.Vector3(60, 0, 0)), turn)
    const second: Laid[] = e.record(5)
    expect(second.map((o) => o.id)).toEqual([223, 225])
    expect(second[0].x - first[3].x).toBeCloseTo(60, 6)
    e.lots[1].lot.take({ number: 5, status: DESTROYED, by: 0, since: 48 })
    const third: Laid[] = e.record(6)
    expect(third.map((o) => [o.id, o.condition])).toEqual([[225, written({ number: 5, status: DESTROYED, by: 0, since: 48 }, 50)]])
    expect(e.record(7)).toEqual([])
  })
})
