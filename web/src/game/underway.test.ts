// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { beforeAll, describe, expect, it } from 'vitest'
import { place } from './place'
import { still as works_still } from './works'

// The carrier under way: the flight core flies the ship's track and the
// engine poses the ship at the jet's own clock. What hangs on the ship is
// built where the map charts it and hung on carrier_rig, which carries it to
// wherever the ship is. engine.ts cannot be imported (WebGL at module scope),
// so its functions are lifted from its text and run with stand-ins.
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)

function lift(name: string): string {
  const start = source.search(new RegExp(`(async )?function\\*? ${name}\\(`))
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  let depth = 0
  for (let i = source.indexOf('{', start); i < source.length; i++) {
    if (source[i] === '{') depth++
    else if (source[i] === '}' && --depth === 0)
      return source.slice(start, i + 1) + '\n'
  }
  throw new Error(`${name} never closes`)
}
function line(pattern: RegExp): string {
  const found = pattern.exec(source)?.[0]
  if (!found) throw new Error(`${pattern} not found in engine.ts`)
  return found + '\n'
}

interface Pose {
  x: number
  z: number
  heading: number
  closed: boolean
  y?: number // her deck reference's height in the frame: on the curved sea away from where she was built, not the charted one
  lean?: number // her bow up off the frame's level, rad: the curved sea under her, seen from a frame anchored elsewhere
  steady?: { position: { x: number; y: number; z: number }; quaternion: { x: number; y: number; z: number; w: number } } // where a calm would have her
}
interface Grid {
  data: Float32Array
  W: number
  H: number
  cell: number
  minFa: number
  minLat: number
}
interface Station {
  channel: number
  band: string
  x: number
  z: number
}
interface Ownship {
  pos: THREE.Vector3
  fwd: THREE.Vector3
  vel_dir: THREE.Vector3
  q: THREE.Quaternion
}
interface Remote {
  pos: THREE.Vector3
  group: THREE.Object3D
}
interface Lens {
  x: number
  z: number
  tdx: number
  tdz: number
  apx: number
  apz: number
  dy?: number
  chart: { x: number; z: number; tdx: number; tdz: number; apx: number; apz: number; dy?: number; deck?: number }
}
interface Harness {
  scene: THREE.Scene
  rig: THREE.Group
  chart: { x: number; z: number; yaw: number }
  carrier: { x: number; z: number; deckY: number }
  frame(): { yaw: number; closed: boolean; time: number }
  poses: Map<number, Pose>
  second(): { poses: Map<number, Pose>; x(): number; z(): number; rig: THREE.Group; aboard<T>(f: () => T): T } // another ship at sea, a destroyer, numbered 1
  stations: Station[]
  ownship: Ownship
  lens(value: Lens): void
  placed(value: unknown): void
  ships_pose(time: number): void
  with_charted<T>(build: () => T): T
  rig_adopt<T>(build: () => T): T
  rig_local(v: THREE.Vector3): THREE.Vector3
  carrier_world(fa: number, lat: number): { x: number; z: number }
  carrier_fore_aft(x: number, z: number): number
  carrier_lateral(x: number, z: number): number
  deck_carry(st: Remote, then: number): void
  carry_start(): void
  deck_y_at(grp: unknown, x: number, z: number, fallback: number): number
  ground_height(x: number, z: number): number
  model(value: unknown): void
  grid(value: Grid): void
  turn(): THREE.Quaternion
}

const NOW = 100
function harness(): Harness {
  return new Function(
    'THREE',
    'works_still',
    `const D2R=Math.PI/180;
    let SHIP={ key:"ford", carrier:"", deck:19.9, tacan:{ channel:74, band:"X" } }, CARRIER={ x:-18500, z:7500, deckY:19.9, height:19.9 };
    const scene=new THREE.Scene(), world_up=new THREE.Vector3(0,1,0), poses=new Map(), others=new Map(), posed=(t,n)=>(n?others:poses).get(t);
    let carrier_model={}, _ground_kind="";
    const land_height=()=>-1e9, theatre={}, earth_placed=(turn,x,y,z,out)=>Object.assign(out,{ x, y, z }), _ground_home={}, _ground_chart={};   // no map under the ship
    const flight_carrier=(t,n)=>posed(t,n)??null;
    const flight_deck=(t,n)=>{ const p=posed(t,n); if(!p) return null;   // the ship on her heading, level on a flat sea unless the pose sets her lower and leaning, as the curved sea does
      const q=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),p.heading).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,0,1),p.lean??0));
      return { position:{ x:p.x, y:p.y??19.9, z:p.z }, quaternion:{ x:q.x, y:q.y, z:q.z, w:q.w }, steady:p.steady??null }; };
    const nav={ stations:[{ channel:74, band:"X", x:0, z:0 }, { channel:12, band:"X", x:5, z:5 }] };
    const ownship={ pos:new THREE.Vector3(), fwd:new THREE.Vector3(1,0,0), vel_dir:new THREE.Vector3(1,0,0), q:new THREE.Quaternion() };
    let carrier_ols=null, deck_grid=null, carrier_far, carrier_shuttles, carrier_jbds, ship_lights, ship_floods, ship_sun, ship_casters, ship_uniforms, ship_drawn, ship_bound, wake, wake_shape, STRIP_UFA, STRIP_ULAT;
    ${line(/^const CHART=[^\n]*/m)}
    ${line(/^let CARRIER_YD=[^\n]*/m)}
    ${line(/^function rig_fresh\([^\n]*/m)}
    ${line(/^let carrier_rig=[^\n]*/m)}
    ${line(/^const _deck_turn=[^\n]*/m)}
    ${line(/^const _hang_turn=[^\n]*/m)}
    ${line(/^const _charted_up=[^\n]*/m)}
    ${line(/^const _carry_offset=[^\n]*/m)}
    ${line(/^const _deck_rise=[^\n]*/m)}
    ${line(/^let carrier_time=[^\n]*/m)}
    ${line(/^let placed=[^\n]*/m)}
    ${lift('ship_stow')}${line(/^let hand=[^\n]*/m)}${lift('ship_take')}${line(/^let sailing=[^\n]*/m)}${lift('with_ship')}${lift('ships_each')}${lift('ship_under')}
    ${lift('carrier_fore_aft')}${lift('carrier_world')}${lift('carrier_lateral')}
    ${lift('carrier_set')}${lift('ships_pose')}${lift('carrier_pose')}${lift('carrier_hang')}${lift('carrier_place')}${lift('with_charted')}${lift('rig_adopt')}${lift('rig_local')}
    ${lift('charted')}${lift('ols_follow')}${lift('deck_carry')}${lift('ship_carries')}${lift('carry_start')}${lift('deck_y_at')}${lift('deck_plane')}${lift('ramp_rise')}${lift('ground_height')}${lift('deck_height')}
    return { scene, rig:carrier_rig, chart:CHART, carrier:CARRIER, poses, stations:nav.stations, ownship,
      frame:()=>({ yaw:CARRIER_YD, closed:deck_closed, time:carrier_time }),
      lens:(v)=>{ carrier_ols=v; }, placed:(v)=>{ placed=v; },
      grid:(v)=>{ deck_grid=v; }, model:(v)=>{ carrier_model=v; }, turn:()=>carrier_turn.clone(),
      second:()=>{ const rig=rig_fresh(), b={ ...hand, number:1, SHIP:{ key:"lucas", carrier:"ford", deck:8 }, CARRIER:{ x:CHART.x, z:CHART.z, deckY:8, height:8 }, CARRIER_YD:CHART.yaw, CARRIER_C:Math.cos(CHART.yaw), CARRIER_S:Math.sin(CHART.yaw), carrier_rig:rig, carrier_turn:carrier_turn.clone(), carrier_model:null, carrier_ols:null, deck_grid:null };
        sailing.push(b); return { poses:others, x:()=>b.CARRIER.x, z:()=>b.CARRIER.z, rig, aboard:(f)=>with_ship(b,f) }; },
      ships_pose, with_charted, rig_adopt, rig_local, carrier_world, carrier_fore_aft, carrier_lateral, deck_carry, carry_start, deck_y_at, ground_height };`
  )(THREE, works_still) as Harness
}

// The ship 3 km east and a kilometre north of where the map charts it,
// turned half a radian to port, mid-turn.
function underway(h: Harness): Pose {
  const pose = { x: h.chart.x + 3000, z: h.chart.z - 1000, heading: h.chart.yaw + 0.5, closed: true }
  h.poses.set(NOW, pose)
  h.ships_pose(NOW)
  return pose
}

describe('the carrier under way', () => {
  it('carries what is built where the map charts the ship to where it is, turned with it', () => {
    const h = harness()
    const spots = [
      [0, 0],
      [120, -25],
      [-150, 30],
    ]
    const marks = h.with_charted(() =>
      h.rig_adopt(() =>
        spots.map(([fa, lat]) => {
          const w = h.carrier_world(fa, lat)
          const m = new THREE.Object3D()
          m.position.set(w.x, 20, w.z)
          m.rotation.y = h.chart.yaw
          h.scene.add(m)
          return m
        })
      )
    )
    for (const m of marks) expect(m.parent).toBe(h.rig)
    const pose = underway(h)
    expect(h.carrier).toMatchObject({ x: pose.x, z: pose.z })
    expect(h.frame()).toEqual({ yaw: pose.heading, closed: true, time: NOW })
    spots.forEach(([fa, lat], i) => {
      const live = h.carrier_world(fa, lat)
      const at = marks[i].getWorldPosition(new THREE.Vector3())
      expect(at.x).toBeCloseTo(live.x, 6)
      expect(at.z).toBeCloseTo(live.z, 6)
      expect(at.y).toBeCloseTo(20, 9)
      const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(marks[i].getWorldQuaternion(new THREE.Quaternion()))
      expect(Math.atan2(-nose.z, nose.x)).toBeCloseTo(pose.heading, 9)
    })
    // and a world point found on the live deck lands on the rig at the charted spot
    const found = h.carrier_world(120, -25)
    const local = h.rig_local(new THREE.Vector3(found.x, 0, found.z))
    h.with_charted(() => {
      expect(h.carrier_fore_aft(local.x, local.z)).toBeCloseTo(120, 6)
      expect(h.carrier_lateral(local.x, local.z)).toBeCloseTo(-25, 6)
    })
  })

  it('builds in the charted frame and gives back the live pose, even when the build fails', () => {
    const h = harness()
    const pose = underway(h)
    expect(h.with_charted(() => ({ ...h.carrier }))).toMatchObject({ x: h.chart.x, z: h.chart.z })
    expect(() =>
      h.with_charted(() => {
        throw new Error('no deck')
      })
    ).toThrow('no deck')
    expect(h.carrier).toMatchObject({ x: pose.x, z: pose.z })
    expect(h.frame().yaw).toBe(pose.heading)
    // her attitude too: level on the chart's heading inside, her own after
    const charted = h.with_charted(() => h.turn())
    expect(charted.angleTo(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), h.chart.yaw))).toBeLessThan(1e-7)
    expect(h.turn().angleTo(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), pose.heading))).toBeLessThan(1e-7)
  })

  it('keeps the lens on the ship: its touchdown and approach axis where the ship has taken them', () => {
    const h = harness()
    const lens = h.with_charted(() => {
      const td = h.carrier_world(-60, -12)
      const o = h.carrier_world(-80, -30)
      const a = { x: -Math.cos(h.chart.yaw), z: Math.sin(h.chart.yaw) }
      const chart = { x: o.x, z: o.z, tdx: td.x, tdz: td.z, apx: a.x, apz: a.z }
      return { ...chart, chart }
    })
    h.lens(lens)
    const pose = underway(h)
    expect(h.carrier_fore_aft(lens.tdx, lens.tdz)).toBeCloseTo(-60, 6)
    expect(h.carrier_lateral(lens.tdx, lens.tdz)).toBeCloseTo(-12, 6)
    expect(h.carrier_fore_aft(lens.x, lens.z)).toBeCloseTo(-80, 6)
    expect(Math.atan2(-lens.apz, lens.apx)).toBeCloseTo(pose.heading + Math.PI - 2 * Math.PI, 6)
  })

  it('moves the stored TACAN station with the beacon on the ship, and no other', () => {
    const h = harness()
    const pose = underway(h)
    expect(h.stations[0]).toMatchObject({ x: pose.x, z: pose.z })
    expect(h.stations[1]).toMatchObject({ x: 5, z: 5 })
  })

  it('draws a remote jet on the deck where the ship is now, and one on the approach where it flies', () => {
    const h = harness()
    const pose = underway(h)
    const then = { x: pose.x - 1.5 * Math.cos(pose.heading), z: pose.z + 1.5 * Math.sin(pose.heading), heading: pose.heading - 0.003, closed: true }
    h.poses.set(NOW - 0.1, then)
    const spot = (fa: number, lat: number, y: number): Remote => {
      const c = Math.cos(then.heading),
        s = Math.sin(then.heading)
      return { pos: new THREE.Vector3(then.x + fa * c + lat * s, y, then.z - fa * s + lat * c), group: new THREE.Object3D() }
    }
    const parked = spot(-30, 10, h.carrier.deckY + 2.5)
    h.deck_carry(parked, NOW - 0.1)
    expect(h.carrier_fore_aft(parked.pos.x, parked.pos.z)).toBeCloseTo(-30, 6)
    expect(h.carrier_lateral(parked.pos.x, parked.pos.z)).toBeCloseTo(10, 6)
    expect(new THREE.Euler().setFromQuaternion(parked.group.quaternion, 'YXZ').y).toBeCloseTo(0.003, 9)
    const flying = spot(-600, 0, h.carrier.deckY + 60)
    const was = flying.pos.clone()
    h.deck_carry(flying, NOW - 0.1)
    expect(flying.pos.equals(was)).toBe(true)
    const low = spot(-30, 10, h.carrier.deckY + 10) // half way through the fade
    h.deck_carry(low, NOW - 0.1)
    expect(h.carrier_fore_aft(low.pos.x, low.pos.z)).toBeCloseTo(-30 - 0.75, 1) // the spot it held 1.5 m aft of the live one, carried half way
  })

  it('carries a jet parked on her with a deck the waves move, square to it', () => {
    const h = harness()
    h.poses.set(NOW, { x: -18000, z: 7000, heading: 0.4, closed: false, y: 21.4, lean: 0.02 })
    h.poses.set(NOW - 0.1, { x: -18001, z: 7000.5, heading: 0.4, closed: false, y: 21.1, lean: 0.015 })
    h.ships_pose(NOW - 0.1)
    const local = new THREE.Vector3(60, 2.5, 20)
    const jet: Remote = { pos: local.clone().applyQuaternion(h.turn()).add(new THREE.Vector3(h.carrier.x, h.carrier.deckY, h.carrier.z)), group: new THREE.Object3D() }
    jet.group.quaternion.copy(h.turn())
    h.ships_pose(NOW)
    h.deck_carry(jet, NOW - 0.1)
    const back = h.turn().clone().invert()
    expect(jet.pos.clone().sub(new THREE.Vector3(h.carrier.x, h.carrier.deckY, h.carrier.z)).applyQuaternion(back).distanceTo(local)).toBeLessThan(1e-6)
    expect(jet.group.quaternion.angleTo(h.turn())).toBeLessThan(1e-6)
  })

  it('holds the lens and the path a pilot flies still while the waves move her deck', () => {
    const h = harness()
    const lens = h.with_charted(() => {
      const td = h.carrier_world(-60, -12), at = h.carrier_world(-80, -30)
      return { x: at.x, z: at.z, tdx: td.x, tdz: td.z, apx: 1, apz: 0, dy: 19.9, chart: { x: at.x, z: at.z, tdx: td.x, tdz: td.z, apx: 1, apz: 0, dy: 19.9, deck: 19.9 } }
    })
    h.lens(lens)
    const steady = { position: { x: -18000, y: 19.7, z: 7000 }, quaternion: { x: 0, y: 0, z: 0, w: 1 } }
    h.poses.set(NOW, { x: -18000, z: 7000, heading: 0.4, closed: false, steady })
    h.ships_pose(NOW)
    const calm = { ...lens }
    h.poses.set(NOW + 1, { x: -17999.6, z: 7000.3, heading: 0.4, closed: false, y: 22.3, lean: 0.03, steady })
    h.ships_pose(NOW + 1)
    expect(h.carrier.deckY).toBe(22.3)
    for (const k of ['x', 'z', 'tdx', 'tdz', 'dy'] as const) expect(lens[k]).toBeCloseTo(calm[k], 6)
    expect(lens.dy).toBeCloseTo(19.7, 6)
  })

  it('carries a start laid against the ship before the core came up, once only', () => {
    const h = harness()
    const spot = h.carrier_world(45, -0.6)
    h.ownship.pos.set(spot.x, 22, spot.z)
    h.ownship.fwd.set(Math.cos(h.chart.yaw), 0, -Math.sin(h.chart.yaw))
    h.ownship.q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), h.chart.yaw)
    h.placed({ x: h.chart.x, y: h.carrier.deckY, z: h.chart.z, turn: h.turn() })
    const pose = underway(h)
    h.carry_start()
    expect(h.carrier_fore_aft(h.ownship.pos.x, h.ownship.pos.z)).toBeCloseTo(45, 6)
    expect(h.carrier_lateral(h.ownship.pos.x, h.ownship.pos.z)).toBeCloseTo(-0.6, 6)
    expect(h.ownship.pos.y).toBeCloseTo(22, 9)
    expect(Math.atan2(-h.ownship.fwd.z, h.ownship.fwd.x)).toBeCloseTo(pose.heading, 9)
    const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(h.ownship.q)
    expect(Math.atan2(-nose.z, nose.x)).toBeCloseTo(pose.heading, 9)
    h.carry_start() // once only
    expect(h.carrier_fore_aft(h.ownship.pos.x, h.ownship.pos.z)).toBeCloseTo(45, 6)
  })

  it('carries a start onto a ship that floats lower and leans, as she does on the curved sea away from her chart', () => {
    const h = harness()
    const spot = h.carrier_world(45, -0.6)
    h.ownship.pos.set(spot.x, 22, spot.z)
    h.ownship.q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), h.chart.yaw)
    h.placed({ x: h.chart.x, y: h.carrier.deckY, z: h.chart.z, turn: h.turn() })
    h.poses.set(NOW, { x: h.chart.x + 20000, z: h.chart.z - 4000, heading: h.chart.yaw + 0.3, closed: false, y: 12.1, lean: 0.004 })
    h.ships_pose(NOW)
    h.carry_start()
    // in her own axes the jet is where it was spotted on her: 45 m forward, 2.1 m up, 0.6 m to port
    const turn = h.turn()
    const aboard = h.ownship.pos.clone().sub(new THREE.Vector3(h.carrier.x, h.carrier.deckY, h.carrier.z)).applyQuaternion(turn.clone().invert())
    expect(aboard.x).toBeCloseTo(45, 9)
    expect(aboard.y).toBeCloseTo(2.1, 9)
    expect(aboard.z).toBeCloseTo(-0.6, 9)
    expect(h.ownship.pos.y).toBeCloseTo(12.1 + 2.1 + 45 * Math.sin(0.004), 3) // lower with her, and up her rising bow
    expect(h.ownship.q.angleTo(turn)).toBeLessThan(1e-7) // and sat as level on her deck as it was spotted
  })

  it('reads the deck where the ship floats now: risen through her lean from where she sits, and as built inside with_charted', () => {
    const h = harness()
    const cell = 1.5
    const W = Math.ceil(300 / cell)
    const H = Math.ceil(80 / cell)
    h.grid({ data: new Float32Array(W * H).fill(19.9 + 1.5), W, H, cell, minFa: -150, minLat: -40 }) // a deck 1.5 m over her reference, built at 19.9 m
    h.poses.set(NOW, { x: h.chart.x + 20000, z: h.chart.z - 4000, heading: h.chart.yaw + 0.3, closed: false, y: 12.1, lean: 0.004 })
    h.ships_pose(NOW)
    const at = h.carrier_world(45, -0.6)
    const rise = new THREE.Vector3(45, Math.fround(19.9 + 1.5) - 19.9, -0.6).applyQuaternion(h.turn()) // over her reference as built at 19.9 m; the grid holds single precision
    expect(h.deck_y_at(null, at.x, at.z, -1e9)).toBeCloseTo(12.1 + rise.y, 9)
    expect(h.deck_y_at(null, h.carrier.x + 1000, h.carrier.z, -1e9)).toBe(-1e9) // off the deck
    // inside with_charted, the height the deck was built at
    expect(h.with_charted(() => { const c = h.carrier_world(45, -0.6); return h.deck_y_at(null, c.x, c.z, -1e9) })).toBeCloseTo(19.9 + 1.5, 6)
  })

  it('rests what stands on her deck on the plane she floats in now, leaning with the curved sea, not on her reference level', () => {
    // A ship 20 km from where the map charts her leans 0.004 rad bow up in the map's frame, where a spawn is laid: her
    // deck reference sits at 12.1 m, her deck 130 m aft of it about half a metre lower, 50 m forward higher.
    const h = harness()
    const cell = 1.5
    const W = Math.ceil(400 / cell)
    const H = Math.ceil(80 / cell)
    const data = new Float32Array(W * H).fill(19.9) // the flight deck, built at her reference height
    const at = (fa: number, lat: number) => Math.floor((lat + 40) / cell) * W + Math.floor((fa + 200) / cell)
    data[at(-110, 5)] = 19.9 - 1.72 // the lower of the deck's two layers, through a gap in the top one
    data[at(-120, 38)] = 19.9 - 3 // a sponson off the deck edge
    data[at(-150, -10)] = 19.9 - 2.3 // a ledge 2.3 m down at her stern, where her deck lies 0.6 m under her reference's level
    h.grid({ data, W, H, cell, minFa: -200, minLat: -40 })
    h.poses.set(NOW, { x: h.chart.x + 20000, z: h.chart.z - 4000, heading: h.chart.yaw + 0.3, closed: false, y: 12.1, lean: 0.004 })
    h.ships_pose(NOW)
    const plane = (fa: number, lat: number) => 12.1 + new THREE.Vector3(fa, 0, lat).applyQuaternion(h.turn()).y
    for (const [fa, lat] of [[-130, 14.5], [50, -6], [-110, 5], [-150, -10]]) {
      const w = h.carrier_world(fa, lat)
      expect(h.ground_height(w.x, w.z), `${fa} ${lat}`).toBeCloseTo(plane(fa, lat), 6)
    }
    expect(plane(-130, 14.5)).toBeLessThan(12.1 - 0.5)
    const top = h.carrier_world(-130, 14.5)
    expect(h.ground_height(top.x, top.z)).toBeCloseTo(h.deck_y_at(null, top.x, top.z, -1e9), 6) // the deck the jet is laid on, and drawn on
    const sponson = h.carrier_world(-120, 38)
    expect(h.ground_height(sponson.x, sponson.z)).toBeCloseTo(h.deck_y_at(null, sponson.x, sponson.z, -1e9), 6) // lower than the deck, it stays real
    expect(h.ground_height(sponson.x, sponson.z)).toBeLessThan(plane(-120, 38) - 2.5)
    h.model(null) // and while her model is still loading
    expect(h.ground_height(top.x, top.z)).toBeCloseTo(plane(-130, 14.5), 6)
  })
})

describe('several ships at sea', () => {
  // The Ford in hand and a destroyer 3 km off her, each on her own track.
  const pair = () => {
    const h = harness(), other = h.second()
    const ford = { x: h.chart.x + 3000, z: h.chart.z - 1000, heading: h.chart.yaw + 0.5, closed: true }, escort = { x: ford.x + 2900, z: ford.z + 800, heading: h.chart.yaw - 0.7, closed: false, y: 8 }
    h.poses.set(NOW, ford)
    other.poses.set(NOW, escort)
    h.ships_pose(NOW)
    return { h, other, ford, escort }
  }

  it('poses each on her own track and gives back the ship in hand', () => {
    const { h, other, ford, escort } = pair()
    expect(h.carrier).toMatchObject({ x: ford.x, z: ford.z })
    expect(h.frame()).toEqual({ yaw: ford.heading, closed: true, time: NOW })
    expect([other.x(), other.z()]).toEqual([escort.x, escort.z])
    expect(other.aboard(() => h.frame())).toEqual({ yaw: expect.closeTo(escort.heading, 12), closed: false, time: NOW })
    expect(h.frame().yaw).toBe(ford.heading)
    // each rig carries what was built on the chart to where its own ship is
    for (const [rig, at] of [[h.rig, ford], [other.rig, escort]] as const) {
      const bow = new THREE.Vector3(h.chart.x + 100 * Math.cos(h.chart.yaw), 8, h.chart.z - 100 * Math.sin(h.chart.yaw)).applyMatrix4(rig.matrixWorld)
      expect(bow.x).toBeCloseTo(at.x + 100 * Math.cos(at.heading), 6)
      expect(bow.z).toBeCloseTo(at.z - 100 * Math.sin(at.heading), 6)
    }
    // the beacon is the Ford's, and the destroyer has none
    expect(h.stations[0]).toMatchObject({ x: ford.x, z: ford.z })
    // a failure aboard one leaves the other in hand
    expect(() => other.aboard(() => { throw new Error('lost') })).toThrow('lost')
    expect(h.frame().yaw).toBe(ford.heading)
  })

  it('stands a jet on the deck of whichever ship is under it, and on none between them', () => {
    const { h, other, ford, escort } = pair()
    const cell = 1.5, W = Math.ceil(300 / cell), H = Math.ceil(80 / cell)
    const deck = (height: number) => ({ data: new Float32Array(W * H).fill(height), W, H, cell, minFa: -150, minLat: -40 })
    h.grid(deck(19.9))
    expect(h.ground_height(ford.x, ford.z)).toBeCloseTo(19.9, 5)
    expect(h.ground_height(escort.x, escort.z)).toBe(-1e9) // her model not there yet: only the pilot's own ship is solid before hers is
    other.aboard(() => { h.model({}); h.grid(deck(8)) })
    expect(h.ground_height(escort.x, escort.z)).toBeCloseTo(8, 5)
    expect(h.ground_height(ford.x, ford.z)).toBeCloseTo(19.9, 5)
    expect(h.ground_height((ford.x + escort.x) / 2, (ford.z + escort.z) / 2)).toBe(-1e9)
  })

  it('carries a remote jet with the ship whose deck it is on', () => {
    const { h, other, escort } = pair()
    other.aboard(() => h.model({}))
    const then = { ...escort, x: escort.x - 1.5 * Math.cos(escort.heading), z: escort.z + 1.5 * Math.sin(escort.heading) }
    other.poses.set(NOW - 0.1, then)
    const parked = { pos: new THREE.Vector3(then.x, 10, then.z), group: new THREE.Object3D() }
    h.deck_carry(parked, NOW - 0.1)
    expect(parked.pos.x).toBeCloseTo(escort.x, 6)
    expect(parked.pos.z).toBeCloseTo(escort.z, 6)
  })
})

describe('spotting on the catapult under way', () => {
  const spotted = (pitch: number, roll: number) =>
    new Function(
      'THREE',
      `const D2R=Math.PI/180, SHIP={ catapults:[{ x:48, z:-0.6, heading:1.6 }] }, CARRIER={ x:-8500, z:-2500, deckY:19.9 };
      const AIRCRAFT_MODELS={ fa18c:{ nose:5.3 } }, own_aircraft=()=>"fa18c", carrier_model=null, cat_idx=0, stance_of=()=>2.46, _deck_rise=new THREE.Vector3();
      const ownship={ pos:new THREE.Vector3(), fwd:new THREE.Vector3(), vel_dir:new THREE.Vector3(), q:new THREE.Quaternion() };
      let CARRIER_YD=20*D2R+0.9, CARRIER_C=Math.cos(CARRIER_YD), CARRIER_S=Math.sin(CARRIER_YD);   // the ship has turned 0.9 rad from its charted heading
      const carrier_turn=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),CARRIER_YD).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(${roll},0,${pitch})));   // as the waves have her lie
      const deck_starts=()=>SHIP.catapults;
      ${lift('carrier_fore_aft')}${lift('carrier_lateral')}${lift('ramp_rise')}${lift('deck_plane')}${lift('deck_up')}${lift('stood_on')}${lift('place_on_cat')}
      place_on_cat(0);
      const aboard=ownship.pos.clone().sub(new THREE.Vector3(CARRIER.x,CARRIER.deckY,CARRIER.z)).applyQuaternion(carrier_turn.clone().invert()), facing=v=>v.applyQuaternion(ownship.q).applyQuaternion(carrier_turn.clone().invert());
      const nose={ x:ownship.pos.x+ownship.fwd.x*5.3, z:ownship.pos.z+ownship.fwd.z*5.3 };
      return { fa:carrier_fore_aft(nose.x,nose.z), lat:carrier_lateral(nose.x,nose.z), heading:Math.atan2(-ownship.fwd.z,ownship.fwd.x)-CARRIER_YD, height:aboard.y, nose:facing(new THREE.Vector3(1,0,0)).y, wing:facing(new THREE.Vector3(0,0,1)).y };`
    )(THREE) as { fa: number; lat: number; heading: number; height: number; nose: number; wing: number }
  it('puts the nose gear on the shuttle and the jet down the track as the ship heads now, not as the map charts it', () => {
    const spot = spotted(0, 0)
    expect(spot.fa).toBeCloseTo(48, 6)
    expect(spot.lat).toBeCloseTo(-0.6, 6)
    expect(spot.heading).toBeCloseTo((1.6 * Math.PI) / 180, 6) // the catapult's own heading on the deck
  })

  it('stands the jet square to a deck the waves lean, its stance over it', () => {
    const spot = spotted(0.02, 0.04)
    expect(spot.height).toBeCloseTo(2.46, 2)
    expect(spot.nose).toBeCloseTo(0, 9)
    expect(spot.wing).toBeCloseTo(0, 9)
  })

  // Handed to the core at rest over the sea, a jet on the deck of a ship under way had the deck run 0.2 m out from
  // under it before the catapult snatched it up to her speed, and the nose rocked +4.1 then -1.7 degrees for a second
  // and a half (measured in the built app, single player's 2.6 m/s).
  const pushed = (speed: number) => new Function(`const STATE={ position:0, velocity:3, attitude:6, omega:10, fuel:13, engine:14, stabilator:22, demand:33, normal:34, extension:35, catapult:36, stroke:37, wire:38, wow:39, contact:40, touch:41, engine_harm:45, stress:54, time:55, element:57, gear_harm:106 };
    let flight_active=true, prev_wire=0, test_active=false, sent=null, asked=null, cold_start=false; const b=new Float64Array(117);
    const ownship={ flown:true, grounded:true, speed:${speed}, throttle:0, pos:{ x:-18457, y:22.4, z:7484 }, vel_dir:{ x:1, y:0, z:0 }, q:{ w:1, x:0, y:0, z:0 }, gearTarget:0 };
    const airframe=()=>({ engines:2 }), mission_start=()=>"carrier", tanker_meets=()=>false, flight_get=()=>{ if(sent) b.set(sent); return b; }, flight_set=(state)=>{ sent=Array.from(state); }, sync_core=()=>{}, ground_height=()=>19.94, rotorcraft=()=>false, rotor_running=()=>false, flight_poise=()=>{}, piston_running=()=>false, stance_of=()=>2.46, FUEL=()=>4000, stores_catalog=()=>null;
    const flight_footing=(x,y,z)=>{ asked=[x,y,z]; return { x:2.44, y:0, z:-0.89 }; };   // the deck's own velocity where the jet sits
    const flight_stores=()=>{}, own_mask=()=>0, own_fitting=()=>undefined, own_spent=()=>'', rested=()=>{ flight_get(); ownship.q={ w:0.8, x:0, y:0, z:0.6 }; }, seated=()=>{ flight_get(); };   // the loadout and the stance (#188), which read the core's state back into the words being laid
    ${/\nconst IDLE=[^\n]*\n/.exec(source)?.[0] ?? ''} ${lift('handle_down')} ${lift('flight_push')}
    flight_push(); return { velocity:sent.slice(3,6), attitude:sent.slice(6,10), asked };`)() as { velocity: number[]; attitude: number[]; asked: number[] }
  it("hands the core a jet spotted on the deck moving with her deck, not at rest over the sea", () => {
    const parked = pushed(0)
    expect(parked.velocity).toEqual([2.44, 0, -0.89])
    expect(parked.asked).toEqual([-18457, expect.closeTo(22.4, 9), 7484]) // the deck's velocity where the jet is, its wheels rested on the deck
    expect(pushed(10).velocity).toEqual([12.44, 0, -0.89]) // a composed roll on the deck rolls over it
  })

  // The attitude the jet rests at was written before the core's state was read back over it, and never reached the core:
  // each start on a catapult dropped its nose 1.8 degrees onto its gear in the first half second.
  it('hands the core the attitude the jet rests at', () => {
    expect(pushed(0).attitude).toEqual([0.8, 0, 0, 0.6])
    expect(pushed(10).attitude).toEqual([1, 0, 0, 0]) // a composed state keeps its own
  })
})

describe('the carrier under way in recordings', () => {
  it('records the ship by its compass heading, and a replay turns that back into the heading it steamed on', () => {
    const recorded = /ships_each\(\(\)=>list\.push\(\{ id:ship_object\(\), [^\n]*yaw:(\(degrees\(Math\.atan2\(CARRIER_C,CARRIER_S\)\)\+360\)%360),/.exec(source)?.[1]
    const replayed = /carrier_place\(playback_local\(\[s\]\)\[0\],([^;]*)\); \}\); \}/.exec(lift('ships_replay'))?.[1]
    expect(recorded).toBeTruthy()
    expect(replayed).toBe('s.yaw*D2R') // the compass heading, which carrier_place turns back into the engine's
    expect(lift('carrier_place')).toMatch(/heading=Math\.PI\/2-yaw;/)
    const compass = new Function('CARRIER_C', 'CARRIER_S', `const degrees=(v)=>v*180/Math.PI; return ${recorded};`) as (c: number, s: number) => number
    const back = new Function('s', `const D2R=Math.PI/180, yaw=${replayed}; return Math.PI/2-yaw;`) as (pose: { yaw: number }) => number
    expect(compass(Math.cos(0.349), Math.sin(0.349))).toBeCloseTo(70, 1) // into the trade wind from 070
    for (let heading = -3; heading <= 3; heading += 0.25) {
      const yaw = compass(Math.cos(heading), Math.sin(heading))
      expect(yaw).toBeGreaterThanOrEqual(0)
      expect(yaw).toBeLessThan(360)
      const again = back({ yaw })
      expect(Math.cos(again)).toBeCloseTo(Math.cos(heading), 9)
      expect(Math.sin(again)).toBeCloseTo(Math.sin(heading), 9)
    }
  })

  it('replays a recording without the ship against the ship where the map charts it', () => {
    expect(lift('playback_arm')).toMatch(/\n\tships_recorded\(\); \}\n$/)
    expect(lift('ships_recorded')).toMatch(/ships_each\(b=>\{ carrier_place\(chart_point\(HOME\.sea\(CHART\.x,CHART\.z\)\.point\),Math\.PI\/2-CHART\.yaw\);/)
    expect(lift('carrier_pose')).toMatch(/carrier_hang\(d\.position,d\.quaternion,d\.steady\);/)
  })
})

describe('the carrier under way in the engine', () => {
  it('steers single player and poses the ship at the jet clock every frame, after the core steps', () => {
    expect(source).toMatch(/\tsync_core\(out\); last_out=out;\n\tif\(!MULTIPLAYER\) flight_steer\(\); ships_pose\(out\[STATE\.time\]\); ship_near\(\);/)
  })

  it('sets the ship under way as the core comes up, before the jet is handed to it', () => {
    expect(source).toMatch(
      /ships_underway\(\);[^\n]*\n\t+ships_pose\(flight_get\(\)\[STATE\.time\]\|\|0\); if\(MULTIPLAYER\) placed=null; else carry_start\(\);\n\t+joust_drawn\(\); flight_active=true; flight_push\(\);/
    )
    expect(lift('reset_ownship')).toMatch(/placed=\(st==="carrier"\|\|st==="deck"\|\|st==="groove"\|\|st==="case1"\|\|st==="case2"\|\|st==="case3"\)\?\{ x:CARRIER\.x, y:CARRIER\.deckY, z:CARRIER\.z, turn:carrier_turn\.clone\(\) \}/) // the parked deck and the groove starts too (#133)
    // the frame onto the spawn as the core comes up, before anything is flown or judged there
    expect(source).toMatch(/joust_drawn\(\); flight_active=true; flight_push\(\);\n\t+theatre_follow\(\);/)
  })

  it("takes a match's track from its ship events", () => {
    expect(source).toMatch(/case "ship": ship_tracks\.set\(e\.ship\.group,e\.ship\); if\(flight_active\) flight_voyage\(e\.ship\); break;/)
    // a match's groups from the welcome, then whatever turn came before the core was up; single player's from the core's own plan
    const started = (multiplayer: boolean, hash: string, key = 'matchtrue') =>
      new Function('MULTIPLAYER', 'hash', 'key', `const log=[], ships_layout=()=>["match",true], ships_sailing=(layout,developer)=>[{ key:layout+developer }], ship_tracks=new Map([[1,{ group:1, into:2 }]]), net={ welcome:{ spawn:{ ships:{ hash:"the server's", groups:["first","second"] } } } }, console={ warn:()=>log.push("differ") };
        const flight_plan=()=>log.push("plan"), flight_voyages=(g)=>log.push(g), flight_voyage=(v)=>log.push(v), flight_vessels=()=>({ hash, ships:[{ key }] });
        ${lift('ships_underway')} ships_underway(); return log;`)(multiplayer, hash, key) as unknown[]
    expect(started(false, 'own')).toEqual(['plan'])
    expect(started(true, "the server's")).toEqual([['first', 'second'], { group: 1, into: 2 }])
    expect(started(true, 'own')).toContain('differ')
    expect(started(false, 'own', 'another')).toEqual(['differ', 'plan']) // the core's ships and the drawn ones, which are read from two copies of one file
  })

  it('builds the model, its far model and the deck aids where the map charts the ship, on the rig', () => {
    expect(lift('ship_group')).toMatch(/grp\.position\.set\(CHART\.x,0,CHART\.z\);/)
    expect(lift('ship_dress')).toMatch(/aboard=f=>with_ship\(b,f\)/) // loaded with another ship in hand, it hangs on its own
    expect(lift('init_carrier_far')).toMatch(/with_ship\(b,\(\)=>ship_far\(scene\)\)/)
    const model = lift('ship_dress')
    expect(model).toMatch(/const grid=aboard\(\(\)=>build_deck_grid\(grp,SHIP\.deck\)\); while\(!aboard\(\(\)=>with_charted\(\(\)=>grid\.next\(\)\)\)\.done\) yield;/)
    expect(model).toMatch(/carrier_model=grp; carrier_rig\.add\(grp\);/)
    expect(model).toMatch(/with_charted\(\(\)=>rig_adopt\(\(\)=>\{ if\(!SHIP\.carrier\) CARRIER\.deckY=CARRIER\.height=deck_y_at\([^\n]*\n\t+build_carrier_deck_aids\(\); \}\)\);[^\n]*\n\t+ols_follow\(\);/)
    expect(model).not.toMatch(/scene\.add\(grp\)/)
    expect(lift('ship_far')).toMatch(/carrier_rig\.add\(far\);/)
  })

  it("carries the sun's shadow map with her while the jet is aboard or near, and in whole texels elsewhere", () => {
    const make = new Function(
      'THREE', 'carrier_model', 'CARRIER', 'ownship', 'sun_dir', 'sun', 'SUN_TEXEL', '_sun_focus', '_sun_right', '_sun_up',
      lift('sun_follow') + 'return sun_follow'
    )
    const texel = 1600 / 1024
    const ship = { x: -18500, z: 7500, deckY: 20 }
    const jet = { pos: new THREE.Vector3(-18450, 25, 7480) }
    const dir = new THREE.Vector3(0.4, 0.8, -0.3).normalize()
    const sun = { position: new THREE.Vector3(), target: new THREE.Object3D() }
    const follow = make(THREE, {}, ship, jet, dir, sun, texel, new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3())
    // aboard: the map's centre is her own, so as she steams on her shadows keep their texels
    follow()
    expect(sun.target.position.toArray()).toEqual([ship.x, ship.deckY, ship.z])
    expect(sun.position.clone().sub(sun.target.position).normalize().dot(dir)).toBeCloseTo(1, 9)
    ship.x += 0.37; jet.pos.x += 0.37
    follow()
    expect(sun.target.position.x).toBeCloseTo(ship.x, 9)
    // away from her: about the jet, on whole texels across the sun's beam, so it does not creep as the jet flies
    jet.pos.set(-15000, 900, 9000)
    follow()
    const right = new THREE.Vector3(0, 1, 0).cross(dir).normalize(), up = new THREE.Vector3().crossVectors(dir, right)
    for (const axis of [right, up]) {
      const steps = sun.target.position.dot(axis) / texel
      expect(Math.abs(steps - Math.round(steps))).toBeLessThan(1e-6)
    }
    expect(sun.target.position.distanceTo(jet.pos)).toBeLessThan(2 * texel + 1e-6)
    const before = sun.target.position.clone()
    jet.pos.addScaledVector(right, 0.2 * texel)
    follow()
    expect(sun.target.position.distanceTo(before) === 0 || sun.target.position.distanceTo(before) > 0.99 * texel).toBe(true)
    // before anything is drawn each frame
    const frame = lift('render_frame'), placed = frame.indexOf('\n\tsun_follow();')
    expect(placed).toBeGreaterThan(frame.indexOf('if(cfg.view==="ddi") return;'))
    expect(frame.slice(0, placed)).not.toMatch(/\.render\(|_pass\(/)
  })

  // engine.ts is unchecked, and the build drops an import that a name declared at the top of the module or of
  // startGame's body (where the engine lives) shadows: every call to the import then reaches the other, as a camera
  // named for the ship once took the lens's place and stopped the first frame of every mission
  it('declares nothing at the top of the module or of startGame under a name an import binds', () => {
    const file = ts.createSourceFile('engine.ts', source, ts.ScriptTarget.Latest)
    const imported = new Set<string>(), declared: string[] = []
    const declare = (statements: ts.NodeArray<ts.Statement>) => {
      for (const statement of statements) {
        if (ts.isVariableStatement(statement)) {
          for (const d of statement.declarationList.declarations) if (ts.isIdentifier(d.name)) declared.push(d.name.text)
        } else if ((ts.isFunctionDeclaration(statement) || ts.isClassDeclaration(statement)) && statement.name) declared.push(statement.name.text)
      }
    }
    for (const statement of file.statements) {
      if (!ts.isImportDeclaration(statement)) continue
      const clause = statement.importClause
      if (clause?.name) imported.add(clause.name.text)
      const bindings = clause?.namedBindings
      if (bindings && ts.isNamedImports(bindings)) for (const e of bindings.elements) imported.add(e.name.text)
      else if (bindings) imported.add(bindings.name.text)
    }
    const engine = file.statements.find((s): s is ts.FunctionDeclaration => ts.isFunctionDeclaration(s) && s.name?.text === 'startGame')
    declare(file.statements)
    declare(engine!.body!.statements)
    expect(imported.size).toBeGreaterThan(50)
    expect(declared).toContain('ship_sun')
    expect(declared.filter((name) => imported.has(name))).toEqual([])
  })

  it('draws her own shadow map round her while she is in view, on a layer only its own pass gathers, and her into that map alone', () => {
    const constant = (name: string, kind = 'const') => new RegExp(`^${kind} ${name}=[^\\n]*`, 'm').exec(source)![0]
    const layer = Number(/^const LAYER_SHIP=(\d+);/m.exec(source)![1])
    const renders: { layers: number; update: boolean; auto: boolean; cast: boolean[] }[] = []
    const scene = { matrixWorldAutoUpdate: true, add() {} }
    let sun: THREE.DirectionalLight | null = null
    const hull = new THREE.Mesh(), wire = new THREE.Mesh()
    hull.castShadow = wire.castShadow = true
    let fail = false
    const renderer = {
      shadowMap: { enabled: true, needsUpdate: false },
      target: 'frame' as unknown,
      getRenderTarget() { return this.target },
      setRenderTarget(t: unknown) { this.target = t },
      render(_scene: unknown, view: THREE.Camera) {
        renders.push({ layers: view.layers.mask, update: this.shadowMap.needsUpdate, auto: scene.matrixWorldAutoUpdate, cast: [hull.castShadow, wire.castShadow] })
        if (fail) throw new Error('lost context')
        sun!.shadow.updateMatrices(sun!)   // as three's shadow pass does for each light it gathers
        ;(sun!.shadow as unknown as { map: unknown }).map = { texture: 'her map' }
      },
    }
    // her rig carries her model, and her model her meshes: the full model's under a group of its own, as at the swap
    const rig = new THREE.Object3D(), ship = new THREE.Object3D(), full = new THREE.Object3D()
    rig.add(ship)
    ship.add(full, wire)
    full.add(hull)
    ship.position.set(-18500, 0, 7500)
    ship.rotation.y = 1.1
    hull.position.set(40, 12, -15)
    wire.position.set(-60, 1, 8)
    rig.updateMatrixWorld()
    const dir = new THREE.Vector3(0.4, 0.8, -0.3).normalize()
    const cfg = { shadows: true }
    const h = new Function('THREE', 'renderer', 'scene', 'carrier_model', 'carrier_rig', 'sun_dir', 'cfg', 'place', `
      const D2R=Math.PI/180, SHIP={ length:330 }, carrier_far=null;
      ${['LAYER_SHIP', 'ship_camera', 'ship_scratch', '_ship_her', '_ship_eye', 'SHADE_LEAST'].map((name) => constant(name)).join('\n')}
      ${lift('ship_light')}${lift('ship_shaded')}${lift('ship_undrawn')}${lift('ship_body')}
      ${['ship_sun', 'ship_casters', 'ship_uniforms', 'ship_drawn'].map((name) => constant(name, 'let')).join('\n')}
      let ship_bound=new THREE.Sphere(new THREE.Vector3(10,20,0),175);
      ${lift('ship_cast')}
      ${lift('ship_shade')}
      ${lift('ship_still')}
      ${lift('ship_draw')}
      ${lift('ship_carry')}
      return { ship_cast, ship_shade, ship_sun, ship_uniforms };`)(THREE, renderer, scene, ship, rig, dir, cfg, place)
    sun = h.ship_sun
    // a mesh of hers lies on her layer as well as the eye's, and casts into no map until her pass: three draws a
    // caster into every directional light's map a pass gathers, and the eye's pass gathers the sun
    h.ship_cast(hull)
    h.ship_cast(wire)
    for (const o of [hull, wire]) {
      expect(o.layers.isEnabled(layer)).toBe(true)
      expect(o.layers.isEnabled(0)).toBe(true)
      expect(o.castShadow).toBe(false)
    }
    const centre = new THREE.Vector3(10, 20, 0).applyMatrix4(ship.matrixWorld)
    const view = new THREE.PerspectiveCamera(60, 1, 3, 130000)
    view.position.copy(centre).add(new THREE.Vector3(0, 300, -5000))
    view.lookAt(centre)
    // in view: one pass through a camera that sees her layer alone, with the shadow maps due, the scene's
    // matrices left as they are, and her meshes casting for it alone; her map fitted round her along the sun,
    // and her materials told to read it
    expect(h.ship_shade(view)).toBe(true)
    expect(renders).toEqual([{ layers: 1 << layer, update: true, auto: false, cast: [true, true] }])
    expect([hull.castShadow, wire.castShadow]).toEqual([false, false])
    expect(scene.matrixWorldAutoUpdate).toBe(true)
    expect(renderer.target).toBe('frame')
    const shadow = h.ship_sun.shadow.camera
    expect([shadow.left, shadow.right, shadow.top, shadow.bottom]).toEqual([-175, 175, 175, -175])
    expect(shadow.near).toBeLessThan(shadow.far - 350)
    expect(h.ship_sun.target.position.distanceTo(centre)).toBeLessThan(1e-6)
    expect(h.ship_sun.position.distanceTo(centre.clone().addScaledVector(dir, 176))).toBeLessThan(1e-6)
    expect(h.ship_uniforms.ship_on.value).toBe(1)
    expect(h.ship_uniforms.ship_map.value).toBe('her map')
    expect(h.ship_uniforms.ship_matrix.value).toBe(h.ship_sun.shadow.matrix)
    // her map is kept while its picture holds: steaming on (and heaving) draws nothing, and the map's matrix rides
    // with her, so a point on her reads the texel it was drawn into
    const spot = new THREE.Vector3(30, 15, -20)
    const read = () => spot.clone().applyMatrix4(ship.matrixWorld).applyMatrix4(h.ship_sun.shadow.matrix)
    const drawn = read()
    // her pose is laid on her rig before the pass, as carrier_hang lays it; what moves on her, the pass updates
    const steam = () => rig.updateMatrixWorld()
    const shade = (draws: number) => {
      expect(h.ship_shade(view)).toBe(true)
      expect(renders).toHaveLength(draws)
      expect(h.ship_uniforms.ship_on.value).toBe(1)
      expect([hull.castShadow, wire.castShadow]).toEqual([false, false])
    }
    shade(1)
    ship.position.add(new THREE.Vector3(Math.cos(1.1), 0.3, -Math.sin(1.1)).multiplyScalar(20))
    steam()
    shade(1)
    expect(read().distanceTo(drawn)).toBeLessThan(1e-9)
    expect(h.ship_uniforms.ship_matrix.value).toBe(h.ship_sun.shadow.matrix)
    // she turns, or the sun moves, past half a texel at her edge: drawn afresh; within it, kept
    ship.rotation.y += 0.0002
    steam()
    shade(1)
    ship.rotation.y += 0.002
    steam()
    shade(2)
    dir.applyAxisAngle(new THREE.Vector3(1, 0, 0), 0.0002)
    shade(2)
    dir.applyAxisAngle(new THREE.Vector3(1, 0, 0), 0.001)
    shade(3)
    // a caster moving on her (a wire's legs, a deflector) or showing or hiding (the swap, under its model's group)
    wire.position.x += 0.00001
    shade(3)
    wire.position.x += 0.01
    shade(4)
    hull.rotation.x += 0.001   // a texel at her edge
    shade(5)
    full.visible = false
    shade(6)
    full.visible = true
    shade(7)
    // a map that is no longer the one drawn: drawn afresh
    ;(h.ship_sun.shadow as unknown as { map: unknown }).map = { texture: 'another' }
    shade(8)
    // so far off that nobody could see her shadows: no pass
    const near = view.position.clone()
    view.position.copy(centre).add(new THREE.Vector3(0, 300, -60000))
    expect(h.ship_shade(view)).toBe(false)
    expect(renders).toHaveLength(8)
    expect(h.ship_uniforms.ship_on.value).toBe(0)
    view.position.copy(near)
    // looking away from her: no pass, and her materials take the sun's map alone
    view.lookAt(view.position.clone().multiplyScalar(2).sub(centre))
    expect(h.ship_shade(view)).toBe(false)
    expect(renders).toHaveLength(8)
    expect(h.ship_uniforms.ship_on.value).toBe(0)
    // back in view with nothing changed: the map kept through it
    view.lookAt(centre)
    shade(8)
    // nor with the Shadows setting off, in view or not: the renderer's map stays on for the cockpit's sun; turned on
    // again, drawn afresh
    cfg.shadows = false
    expect(h.ship_shade(view)).toBe(false)
    expect(renders).toHaveLength(8)
    expect(h.ship_uniforms.ship_on.value).toBe(0)
    cfg.shadows = true
    shade(9)
    expect(lift('apply_effects')).toMatch(/^function apply_effects\(\)\{ renderer\.shadowMap\.enabled=true; sun\.castShadow=cfg\.shadows;/)
    // her light lies on her layer alone, so no other pass's camera gathers it, nor lights anything by it
    expect(h.ship_sun.layers.mask).toBe(1 << layer)
    expect(source).toMatch(/camera\.layers\.set\(0\); if\(!pit\) camera\.layers\.enable\(LAYER_OWN\);/)
    expect([1, 2, 3]).not.toContain(layer)
    // a pass that fails leaves her casting into no map, and the frame's target and matrices as they were; the next
    // frame draws afresh, keeping nothing from it
    full.visible = false
    fail = true
    expect(() => h.ship_shade(view)).toThrow('lost context')
    full.visible = true
    expect(renders).toHaveLength(10)
    expect(renders[renders.length - 1].cast).toEqual([true, true])
    expect([hull.castShadow, wire.castShadow]).toEqual([false, false])
    expect(renderer.target).toBe('frame')
    expect(scene.matrixWorldAutoUpdate).toBe(true)
    fail = false
    shade(11)
    // both her models and the wires on her deck cast through it and no other way, her models read it, and each
    // frame draws it before the sun's map
    for (const name of ['ship_dress', 'ship_far']) {
      expect(lift(name), name).toContain('ship_shade_receive(cloud_shadow_receive(mm));')
      expect(lift(name), name).toContain('ship_cast(o);')
      expect(lift(name), name).not.toContain('castShadow')
    }
    expect(lift('ship_dress')).toMatch(/yield\* model_ready\(grp,false\); \}\n[\s\S]*ship_cast\(o\); \}\);\n\t+carrier_model=grp;/) // the full one only as she is shown, however many frames that took to ready
    const aids = lift('build_carrier_deck_aids')
    expect(aids).toContain('scene.add(w); ship_cast(w);')
    expect(aids).toContain('scene.add(m); ship_cast(m);')
    expect(aids).not.toMatch(/castShadow=true/)
    expect(lift('render_frame')).toContain('sun_follow(); ships_shade(camera); renderer.shadowMap.needsUpdate=true;')
  })

  it("has her materials take the sun's light through her own map, beside the cloud's beam", () => {
    const h = new Function('THREE', `
      const SURFACE=false, cloud_shadow_receivers=new WeakSet(), cloud_shadow_uniforms={}, cloud_shadow_compiles={ injected:0, missed:0 }, light_uniforms={}, jet_uniforms={}, CLOUD_SHADOW_RESOLVE="", LIGHT_RESOLVE="", JET_RESOLVE="", LIGHT_ROUND="", bounce_uniforms={}, BOUNCE_BENEATH="", BOUNCE_SENT="", BOUNCE_ROUND="";
      const ship_uniforms={ ship_map:{value:null}, ship_matrix:{value:new THREE.Matrix4()}, ship_size:{value:new THREE.Vector2()}, ship_on:{value:0} };
      ${lift('cloud_shadow_receive')}
      ${lift('lit_compile')}
      ${/^const ship_receivers=[^\n]*/m.exec(source)![0]}
      ${lift('ship_shade_receive')}
      return { cloud_shadow_receive, ship_shade_receive, ship_uniforms, compiles:cloud_shadow_compiles };`)(THREE)
    const material = new THREE.MeshStandardMaterial()
    h.ship_shade_receive(h.ship_shade_receive(h.cloud_shadow_receive(material)))   // a material shared by two meshes is patched once
    const shader = { uniforms: {} as Record<string, unknown>, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader }
    const warnings: unknown[] = [], warn = console.warn
    console.warn = (...a: unknown[]) => warnings.push(a)
    try { material.onBeforeCompile(shader as never, {} as never) } finally { console.warn = warn }
    expect(warnings).toEqual([])
    expect(h.compiles.injected).toBe(1)
    for (const key of Object.keys(h.ship_uniforms)) expect(shader.uniforms[key]).toBe(h.ship_uniforms[key])
    // the vertex's place in her map, where three's own shadow coordinates are made
    expect(shader.vertexShader).toContain('#include <shadowmap_vertex>\n#if defined( USE_SHADOWMAP ) && NUM_DIR_LIGHT_SHADOWS > 0\n\tv_ship=ship_matrix*worldPosition;\n#endif')
    // read once a pixel through three's own filter, and laid on every directional light's colour in the loop
    const fragment = shader.fragmentShader
    // read only in a frame ship_shade drew her map: in one where she is out of the eye's view, a pass that still sees her (the mirror's) would read an old map, or none
    const read = fragment.indexOf('if(ship_on>0.5) ship_lit=getShadow(ship_map,ship_size,0.0,1.0,v_ship);'), loop = fragment.indexOf('getDirectionalLightInfo( directionalLight, directLight );')
    expect(read).toBeGreaterThan(0)
    expect(loop).toBeGreaterThan(read)
    expect(fragment.slice(loop)).toMatch(/^getDirectionalLightInfo\( directionalLight, directLight \);\n\t\tif\(u_light_sun>0\.0\) directLight\.color=light_row\(0\.0,v_shadow_world\.y\);\n\t\tdirectLight\.color\*=shadow_beam\*ship_lit;/)
    expect(fragment.match(/ship_lit/g)).toHaveLength(3)
    expect(fragment).not.toContain('#include <lights_fragment_begin>')
    // its lamps counted as it is drawn, so that the driver writes their light out once: known ahead, it wrote it out for each
    const lamps = fragment.slice(fragment.indexOf('PointLight pointLight;'), fragment.indexOf('SpotLight spotLight;'))
    expect(lamps).toMatch(/for \( int i = 0; i < lamp_count; i \+\+ \) \{\s+pointLight = pointLights\[ i \];[^#]*if\(directLight\.visible\) RE_Direct\([^#]*\}\s+#endif/)
    expect(lamps).not.toMatch(/unroll|UNROLLED|NUM_POINT_LIGHTS; /)
    expect(fragment).toContain('uniform int lamp_count;')
    const count = shader.uniforms.lamp_count as { value: number }
    expect(count.value).toBe(0)
    shader.uniforms.pointLights = { value: [{}, {}] } // three's, of the scene being drawn
    expect(count.value).toBe(2)
    shader.uniforms.pointLights = { value: [{}, {}, {}] }
    expect(count.value).toBe(3)
    expect(/const JET_RESOLVE=`[^`]*`/.exec(source)![0]).toContain('for(int i=0;i<jet_count;i++){')
  })

  it("draws the ship into her own shadow map pushed back by each face's slant, so her deck never shadows itself", () => {
    // three's depth material packs a depth of its own making, so the push is added to it, three texels of its
    // slope at most 5e-4 of the map's depth; polygon offset would move only the depth buffer's, which the shadow map never reads
    expect(source).toContain(
      'const carrier_depth=new THREE.MeshDepthMaterial({ depthPacking:THREE.RGBADepthPacking });'
    )
    expect(source).toContain(
      'const at="float fragCoordZ = 0.5 * vHighPrecisionZW[0] / vHighPrecisionZW[1] + 0.5;";'
    )
    expect(source).toContain(
      'sh.fragmentShader=sh.fragmentShader.replace(at,at+"\\n\\tfragCoordZ+=min(3.0*max(abs(dFdx(fragCoordZ)),abs(dFdy(fragCoordZ))),5.0e-4);");'
    )
    const depth = readFileSync(
      fileURLToPath(new URL('../../node_modules/three/src/renderers/shaders/ShaderLib/depth.glsl.js', import.meta.url)),
      'utf8'
    )
    expect(depth).toContain('float fragCoordZ = 0.5 * vHighPrecisionZW[0] / vHighPrecisionZW[1] + 0.5;') // the line it patches is three's
    // the full model through carrier_shadow: carrier_depth, or for a cut-out (the nets) a copy that cuts the same holes (carrier.test.ts)
    expect(lift('ship_dress')).toMatch(/o\.receiveShadow=true; o\.customDepthMaterial=carrier_shadow\(mm\); \} \}\); \}\);/)
    expect(lift('ship_far')).toMatch(/o\.receiveShadow=true; o\.customDepthMaterial=carrier_depth; \} \}\);/)
  })

  it('draws remote jets on the deck where the ship is', () => {
    expect(source).toMatch(/deck_carry\(st,net\.render\(\)\+1\/60\);[^\n]*\n\t\tst\.group\.position\.copy\(st\.pos\);/)
  })

  it('waves off a jet in close while the deck is closed, as a foul deck', () => {
    expect(source).toMatch(/\|\| \(deck_closed && s\.along<1200\);/)
    expect(source).toMatch(/pass_end\(deck_closed\?"foul":"waveoff"\)/)
  })
})

// The carrier speed developer code sets, run in the flight core itself: the
// built wasm under node, as autopilot-core.test.ts runs it, skipped without
// one. Single player's ship is planned into the trades at steerage way; a
// speed set is taken at once and held on her straight runs, and a fresh
// mission's plan starts her at steerage way again. The client keeps the
// speed from mission to mission and takes it only in developer mode, where
// it steers the ship.
const assets = fileURLToPath(new URL('../assets/', import.meta.url))
const built = existsSync(assets + 'flight.wasm') && existsSync(assets + 'wasm_exec.js')
interface Core {
  init(world: string): string
  level(x: number, y: number, z: number, dx: number, dz: number, speed: number, fuel: number): string
  frame(input: Uint8Array, output: Uint8Array): string
  plan(): string
  steer(): boolean | string
  speed(held: number): number | string
  carrier(time: number): number[]
}

describe.skipIf(!built)('the carrier speed developer code sets', () => {
  let core: Core
  beforeAll(async () => {
    createRequire(import.meta.url)(assets + 'wasm_exec.js')
    const g = globalThis as unknown as { Go: new () => { importObject: WebAssembly.Imports; run(instance: WebAssembly.Instance): Promise<void> }; air_flight?: Core }
    const go = new g.Go()
    const { instance } = await WebAssembly.instantiate(readFileSync(assets + 'flight.wasm'), go.importObject)
    void go.run(instance)
    for (let k = 0; k < 500 && !g.air_flight; k++) await new Promise((resolve) => setTimeout(resolve, 10))
    core = g.air_flight as Core
  }, 30000)

  const input = new Float64Array(16), out = new Float64Array(134)
  const sent = new Uint8Array(input.buffer), read = new Uint8Array(out.buffer)
  const knots = 0.514444, steerage = 2.6
  let sequence = 0
  // start: a single-player mission in the trades, 25 kt from 070, the jet aloft.
  const start = () => {
    const trade = { X: -12.9 * Math.sin((70 * Math.PI) / 180), Z: 12.9 * Math.cos((70 * Math.PI) / 180) }
    expect(core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1, wind: trade }, world: { sea: 3 }, ships: { layout: 'free' } }))).toBe('')
    core.level(0, 3000, 5000, 0, -1, 200, 3000)
    expect(core.plan()).toBe('')
  }
  // fly: seconds of frames, the ship steered after each as the engine does.
  const fly = (seconds: number) => {
    for (let k = 0; k < seconds * 60; k++) {
      input.fill(0); input[3] = 0.8; input[6] = ++sequence; input[7] = 4
      core.frame(sent, read)
      core.steer()
    }
  }
  const way = () => core.carrier(out[55])[4]

  it('takes the speed chosen at once and holds it, and a fresh plan starts at steerage way', () => {
    start()
    expect(core.speed(0)).toBeCloseTo(steerage, 9)
    expect(core.speed(20 * knots)).toBeCloseTo(20 * knots, 9)
    fly(1)
    expect(way()).toBeCloseTo(20 * knots, 6) // at once, as a held speed is resumed from
    start()
    expect(core.speed(0)).toBeCloseTo(steerage, 9)
    fly(10)
    expect(way()).toBeCloseTo(steerage, 6)
  })

  it('is kept from mission to mission, and offered only in developer mode where single player steers the ship', () => {
    const client = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    expect(client).toMatch(/export function flight_plan\(\): void \{\n {2}core\?\.plan\?\.\(held\)\n\}/)
    expect(client).toMatch(/if \(speed && speed > 0\) held = speed\n/)
    expect(source).toMatch(/speed: \(knots\) => \{ if \(!DEV_MODE \|\| MULTIPLAYER \|\| playback\) return null; const now = flight_speed\(knots \? knots \* 0\.514444 : undefined\); return now === null \? null : now \/ 0\.514444 \},/)
  })
})

// The deck crew service a jet chocked after a trap, in single player: stopped
// in the wire, its rounds, flares and tanks are filled, and REARMED is shown
// once it taxies clear. A ship under way never stops (5 to 30 kt), so stopped
// and taxiing are over her deck: judged over the sea, no trap was serviced.
describe('the deck service after a trap on a ship under way', () => {
  const block = /\n\tconst wire=out\[STATE\.wire\];\n[\s\S]*?\n\tprev_wire=wire;\n/.exec(source)?.[0] ?? ''
  const footing = /\nfunction footing_speed\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  // Each frame: the wire held (-1 none) and the jet's speed over her deck along her bow; she steams at `way`.
  const fly = (way: number, frames: [number, number][], grade = 'CUT') => new Function('way', 'frames', 'graded', `
    const STATE={ wire:0, fuel:1 }, MULTIPLAYER=false, belt=()=>578, notices=[], log=[];
    const ownship={ pos:{ x:5, y:22, z:-7 }, rounds:0, msl:0, loadout:{} };
    const flight_footing=(x,y,z)=>x===5&&y===22&&z===-7?{ x:way*0.8, y:0, z:-way*0.6 }:{ x:0, y:0, z:0 };   // her deck's velocity where the jet stands
    const abandoned=()=>false, pass_end=(how)=>{ log.push(how); return graded; }, grade_text=(t)=>t, translate=(t)=>t, notice=(t)=>notices.push(t);
    const magazine=()=>2, stores_amraams=()=>[1,2], loadout=()=>({}), dispenser_fill=()=>log.push("flares"), rearm_order=()=>{}, update_rails=()=>{};
    const tanks=new Float64Array(2); tanks[1]=4750; const flight_get=()=>tanks, FUEL=()=>4900, external_fill=()=>log.push("externals"), flight_set=(b)=>log.push("fuel "+b[1]);
    let prev_wire=-1; const states=[];
    ${footing}
    for(const [held,over] of frames){ const out=[held,0];
      ownship.velx=(way+over)*0.8; ownship.vely=0; ownship.velz=-(way+over)*0.6; ownship.speed=Math.abs(way+over);   // the core's velocity is over the sea
      ${block}
      states.push([ownship.trapped?1:0, ownship.turned?1:0, ownship.taxied?1:0, ownship.rounds]); }
    return { states, notices, log };`)(way, frames, grade) as { states: number[][]; notices: string[]; log: string[] }

  it('services a jet stopped in the wire and shows REARMED once it taxies clear, at steerage way and on a calm day', () => {
    expect(block).not.toBe('')
    for (const way of [2.6, 14.4]) {
      const flown = fly(way, [[1, 30], [1, 5], [1, 0], [1, 0], [-1, 0], [-1, 2], [-1, 5]])
      expect(flown.states, `${way} m/s`).toEqual([
        [1, 0, 0, 0], // caught at 30 m/s over her deck
        [1, 0, 0, 0], // still rolling out
        [1, 1, 0, 578], // stopped in the wire: chocked and serviced
        [1, 1, 0, 578],
        [0, 1, 0, 578], // the hook raised and the wire dropped
        [0, 1, 0, 578], // creeping
        [0, 1, 1, 578], // taxiing clear
      ])
      expect(flown.log, `${way} m/s`).toEqual(['trap', 'flares', 'externals', 'fuel 4900'])
      expect(flown.notices, `${way} m/s`).toEqual(['CUT, 2 WIRE', 'REARMED'])
      expect(fly(way, [[1, 30]], '').notices, `ungraded, ${way} m/s`).toEqual(['2 WIRE']) // a ship whose landings are not graded
    }
  })

  it("reads a jet not yet stepped by the core at its spawn's speed, which is already over her deck", () => {
    expect(footing).not.toBe('')
    const read = (speed: number) => new Function(`const ownship={ speed:${speed}, pos:{ x:0, y:0, z:0 } }, flight_footing=()=>({ x:14.4, y:0, z:0 });
      ${footing} return footing_speed();`)() as number
    expect([read(0), read(3)]).toEqual([0, 3])
  })
})
