// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

// The bombs a jet releases (#36): the release, a bomb's flight and its end as
// the engine draws and records them. engine.ts cannot be imported (WebGL at
// module scope), so the functions are lifted from its source and run against
// stand-ins, as ground.test.ts does.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const NAMES = ['bomb_release', 'bomb_piece', 'bomb_add', 'bombs_update', 'bomb_end', 'bomb_copied', 'bomb_burst', 'bomb_wet', 'bombs_clear', 'bombs_record', 'playback_bomb']

interface Point {
  x: number
  y: number
  z: number
}
interface Falling {
  store: string
  owner: unknown
  piece: unknown
  position: THREE.Vector3
  velocity: THREE.Vector3
  landed: number | null
}
interface Recorded {
  id: number
  kind: string
  name: string
  colour: string
  x: number
  y: number
  round: { shooter: number; fate?: string }
}
interface World {
  bomb_release(stations: number[]): number[]
  bombs_update(dt: number): void
  bomb_copied(e: Record<string, unknown>, slot: number): void
  bomb_burst(e: Record<string, unknown>, slot: number): void
  bombs_record(list: Recorded[], recorded: (st: unknown) => number | undefined): void
  playback_bomb(pose: { id: number; final: boolean; x: number; y: number; z: number; properties: Record<string, string> }): void
  bombs: Map<number, Falling>
  bomb_ends: { number: number; fate: string }[]
  ownship: { loadout: Record<string, { fixture: string; stores: string[] }>; pos: Point }
  drops: unknown[][]
  copies: unknown[][]
  explosions: unknown[][]
  pieces: unknown[]
  owed(): { stations: number[]; mechanical: string; electronic: string } | null
  set(name: string, value: unknown): void
  tell(list: { number: number; position: Point; velocity: Point; fate: number }[]): void
}
interface Setting {
  multiplayer?: boolean
  rule?: boolean
  master?: string
  armed?: boolean
  grounded?: boolean
  refuse?: boolean
  selected?: string
  model?: boolean
  crashed?: boolean
  flying?: boolean
  hold?: boolean
}
const strike = () => ({
  '1': { fixture: 'rail', stores: ['9m'] },
  '2': { fixture: 'pylon', stores: ['blu111'] },
  '3': { fixture: 'pylon', stores: ['blu111'] },
  '5': { fixture: 'pylon', stores: ['fpu8'] },
  '7': { fixture: 'pylon', stores: ['blu111'] },
  '8': { fixture: 'pylon', stores: ['blu111'] },
})
function world(setting: Setting = {}): World {
  return new Function(
    'THREE',
    'setting',
    'loadout_given',
    `let running=true, flight_active=setting.flying??true, crash_t=setting.crashed?1:0, weapons_hold=!!setting.hold, sim_time=0, bomb_numbers=0, bomb_owed=null;
     const playback_gone=new Set();
     let MULTIPLAYER=!!setting.multiplayer, ground_rule=setting.rule??true, master=setting.master??'ag';
     const bombs=new Map(), bomb_ends=[], BOMB_LANDED=10, ENDS=16, BOMB_FALLING=0, BOMB_BURST=1, BOMB_OBJECT=2097152, BOMB_NAMES={ blu111:'BLU-111' }, BOMB_KIND='Weapon+Bomb';
     const _bomb_was=new THREE.Vector3(), _bomb_now=new THREE.Vector3(), _bomb_turn=new THREE.Quaternion(), _sunk={ x:0, y:0, z:0 };
     const cfg={ record:true }, net={ slot:3 }, remotes=new Map([[5,{ name:'r5' }]]);
     const ownship={ pos:{ x:10, y:3000, z:20 }, velx:250, vely:0, velz:0, grounded:!!setting.grounded, loadout:loadout_given };
     const node={ parent:{ matrixWorld:new THREE.Matrix4(), updateWorldMatrix(){} }, clone(){ return { applyMatrix4(){}, traverse(){}, layers:{ enable(){} }, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() }; } };
     if(setting.model) ownship.racks={ nodes:{ blu1112:node, blu1113:node } };
     const arms={}, armament={ armed:()=>setting.armed??true }, arm_sense=()=>0;
     const sms_delivery={ selected:setting.selected??'blu111' }, delivery={ current:(s)=>s.selected?{ mechanical:'off', electronic:'delay1' }:null };
     const stores_ordnance={ blu111:{ mnemonic:'82LD' } }, stores_normalize=(lo)=>JSON.parse(JSON.stringify(lo)), loadout=()=>({});
     const drops=[], copies=[], explosions=[], pieces=[];
     const flight_bomb_drop=(...a)=>{ drops.push(a); return !setting.refuse; }, flight_bomb_copy=(...a)=>{ copies.push(a); return a[5]==='blu111'; };
     let told=[]; const flight_bomb_fall=()=>told;
     const assign_loadout=(st,lo)=>{ st.loadout=lo; };
     const scene={ add(p){ pieces.push(p); }, remove(p){ const k=pieces.indexOf(p); if(k>=0) pieces.splice(k,1); } };
     const theatre={ frame:{ altitude:(p)=>p.y }, inward:'inward' };
     const theatre_point=(p)=>({ x:p.x+1000, y:p.y, z:p.z }), earth_vector=(r,v)=>({ x:v.x, y:v.y, z:-v.z });
     const explosion_at=(...a)=>explosions.push(a);
     ${NAMES.map(lift).join('\n')}
     return { bomb_release, bombs_update, bomb_copied, bomb_burst, bombs_record, playback_bomb, bombs, bomb_ends, ownship, drops, copies, explosions, pieces,
       owed:()=>bomb_owed, set:(name,value)=>{ if(name==='sim_time') sim_time=value; }, tell:(list)=>{ told=list; } };`
  )(THREE, setting, strike()) as World
}
const at = (x: number, y: number, z: number) => ({ x, y, z })

describe('a bomb release', () => {
  it('lets each named station holding the selected bomb go in single player, with the program\'s fuzing, and takes it off the loadout', () => {
    const w = world({ model: true })
    expect(w.bomb_release([2, 8])).toEqual([2, 8])
    expect(w.drops).toEqual([['blu111', 2, 1, 'off', 'delay1'], ['blu111', 8, 2, 'off', 'delay1']])
    expect(w.ownship.loadout['2'].stores).toEqual([''])
    expect(w.ownship.loadout['8'].stores).toEqual([''])
    expect(w.ownship.loadout['3'].stores).toEqual(['blu111'])
    expect([...w.bombs.keys()]).toEqual([1, 2])
    expect(w.bombs.get(1)!.position.toArray()).toEqual([10, 3000, 20])
    expect(w.pieces.length).toBe(1) // station 2's store copied off the jet; the model has no node for station 8's
    expect(w.owed()).toBeNull()
  })

  it('releases nothing from a station the core does not find carrying the bomb', () => {
    const w = world({ refuse: true })
    expect(w.bomb_release([2])).toEqual([])
    expect(w.ownship.loadout['2'].stores).toEqual(['blu111'])
    expect(w.bombs.size).toBe(0)
  })

  it('leaves out a station that is not one, one named twice, and one holding another store', () => {
    const w = world()
    expect(w.bomb_release([1, 9, 5, 2.5, 3, 3])).toEqual([3])
    expect(w.drops.map((d) => d[1])).toEqual([3])
  })

  it('releases nothing outside a mission open to air-to-ground, outside A/G, unarmed, on the ground, before a joust\'s merge or with no bomb selected', () => {
    for (const setting of [{ rule: false }, { master: 'nav' }, { armed: false }, { grounded: true }, { crashed: true }, { flying: false }, { hold: true }, { selected: '' }, { selected: '9m' }]) {
      const w = world(setting)
      expect(w.bomb_release([1, 2, 3]), JSON.stringify(setting)).toEqual([]) // station 1 holds a 9M, which a 9M selected must not let go
      expect(w.ownship.loadout['1'].stores).toEqual(['9m'])
      expect(w.drops).toEqual([])
      expect(w.ownship.loadout['2'].stores).toEqual(['blu111'])
    }
  })

  it('in a match asks the server on the next sample, two releases before it goes riding together, and takes the bombs off at once', () => {
    const w = world({ multiplayer: true })
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.bomb_release([8, 2])).toEqual([8])
    expect(w.owed()).toEqual({ stations: [2, 8], mechanical: 'off', electronic: 'delay1' })
    expect(w.drops).toEqual([])
    expect(w.bombs.size).toBe(0) // the server's word brings its copy
    expect(w.ownship.loadout['8'].stores).toEqual([''])
  })
})

describe('a bomb in its fall', () => {
  it('in single player follows the core, bursts where its fuze functions, at sea as spray, and is recorded once with its end', () => {
    const w = world({ model: true })
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(500, 1500, 20), velocity: at(240, -100, 0), fate: 0 },
      { number: 2, position: at(5000, 0.2, 20), velocity: at(200, -200, 0), fate: 1 },
    ])
    w.bombs_update(1 / 60)
    expect(w.bombs.get(1)!.position.toArray()).toEqual([500, 1500, 20])
    expect(w.explosions).toEqual([[5000, 0.2, 20, 'water']])
    expect([...w.bombs.keys()]).toEqual([1])
    expect(w.bomb_ends).toMatchObject([{ number: 2, fate: 'burst' }])
    w.tell([{ number: 1, position: at(6000, 40, 20), velocity: at(200, -200, 0), fate: 1 }])
    w.bombs_update(1 / 60)
    expect(w.explosions[1]).toEqual([6000, 40, 20, undefined]) // on the land, fire
    expect(w.pieces).toEqual([]) // both copies of the stores put away
  })

  it('falls dead with no burst when its fuze does not function', () => {
    const w = world()
    w.bomb_release([2])
    w.tell([{ number: 1, position: at(900, 0, 0), velocity: at(0, -100, 0), fate: 2 }])
    w.bombs_update(1 / 60)
    expect(w.explosions).toEqual([])
    expect(w.bomb_ends).toMatchObject([{ number: 1, fate: 'dud' }])
    expect(w.bombs.size).toBe(0)
  })

  it('goes when the core no longer flies it', () => {
    const w = world()
    w.bomb_release([2, 3])
    w.tell([{ number: 2, position: at(0, 2000, 0), velocity: at(0, -100, 0), fate: 0 }])
    w.bombs_update(1 / 60)
    expect([...w.bombs.keys()]).toEqual([2])
  })
})

describe("a match's bomb", () => {
  it('is copied from the state the server says it left at, in the server\'s frame, under its number and the shooter\'s slot', () => {
    const w = world({ multiplayer: true })
    w.bomb_copied({ number: 40, station: 3, store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    expect(w.copies).toEqual([[40, { x: 1001, y: 2000, z: 3 }, { x: 250, y: -2, z: -5 }, 12.5, 5, 'blu111']])
    expect(w.bombs.get(40)!.owner).toEqual({ name: 'r5' })
    w.bomb_copied({ number: 40, station: 3, store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    w.bomb_copied({ number: 41, store: 'blu111', position: [1, 'x', 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    w.bomb_copied({ number: 42, store: '9m', position: [1, 2, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    expect(w.copies.length).toBe(2) // the repeat and the garbled one never reach the core; the heater is refused there
    expect([...w.bombs.keys()]).toEqual([40])
  })

  it('lands and waits for the server\'s burst, which draws it where the server says, or goes after a while without it', () => {
    const w = world({ multiplayer: true, model: true })
    w.bomb_copied({ number: 7, station: 2, store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    expect(w.pieces.length).toBe(1) // its store's copy, off the pilot's own jet
    w.tell([{ number: 7, position: at(900, 0.1, 0), velocity: at(0, -100, 0), fate: 2 }])
    w.bombs_update(1 / 60)
    expect(w.explosions).toEqual([]) // its copy's fuze is safe: the server's word says what it did
    expect(w.bombs.get(7)!.landed).toBe(0) // the time it landed, the clock at nought
    expect(w.pieces).toEqual([])
    w.set('sim_time', 9)
    w.tell([]) // the core flies it no more
    w.bombs_update(1 / 60)
    expect(w.bombs.has(7)).toBe(true)
    w.bomb_burst({ number: 7, position: [900, 30, 0], dud: false }, 3)
    expect(w.explosions).toEqual([[1900, 30, 0, undefined]])
    expect(w.bomb_ends).toMatchObject([{ number: 7, fate: 'burst' }])
    expect(w.bombs.size).toBe(0)
    w.bomb_copied({ number: 8, station: 2, store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    w.bombs.get(8)!.landed = 5
    w.set('sim_time', 15)
    w.bombs_update(1 / 60)
    expect(w.bombs.has(8)).toBe(true)
    w.set('sim_time', 15.1)
    w.bombs_update(1 / 60)
    expect(w.bombs.has(8)).toBe(false)
  })

  it('draws no burst for a dud the server reports, and draws one it never saw fall', () => {
    const w = world({ multiplayer: true })
    w.bomb_burst({ number: 9, position: [0, 0.5, 0], dud: true }, 5)
    w.bomb_burst({ number: 10, position: [0, 0.5, 0], dud: false }, 5)
    expect(w.explosions).toEqual([[1000, 0.5, 0, 'water']])
    expect(w.bomb_ends).toMatchObject([{ number: 9, fate: 'dud' }, { number: 10, fate: 'burst' }])
  })
})

describe('the recording', () => {
  it('writes each bomb falling under its number, its shooter\'s colour, and each done once more with its fate', () => {
    const w = world()
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(500, 1500, 20), velocity: at(0, -100, 0), fate: 0 },
      { number: 2, position: at(5000, 0, 20), velocity: at(200, -200, 0), fate: 1 },
    ])
    w.bombs_update(1 / 60)
    const list: Recorded[] = [{ id: 1, kind: 'Air+FixedWing', name: 'FA-18C', colour: 'Blue', x: 0, y: 0, round: { shooter: 0 } }]
    w.bombs_record(list, (st) => (st === w.ownship ? 1 : undefined))
    expect(list.slice(1)).toMatchObject([
      { id: 2097153, kind: 'Weapon+Bomb', name: 'BLU-111', colour: 'Blue', x: 500, y: 1500, round: { shooter: 1 } },
      { id: 2097154, kind: 'Weapon+Bomb', x: 5000, y: 0, round: { shooter: 1, fate: 'burst' } },
    ])
    expect(list[1].round.fate).toBeUndefined()
    const next: Recorded[] = []
    w.bombs_record(next, (st) => (st === w.ownship ? 1 : undefined))
    expect(next.map((o) => o.id)).toEqual([2097153]) // the end is written once
  })
})

describe('a replay', () => {
  it("draws a recorded bomb's burst once, where it went off, at sea as spray; a dud's end and its fall draw nothing", () => {
    const w = world()
    const pose = (id: number, final: boolean, fate: string, y: number) => ({ id, final, x: 1, y, z: 2, properties: fate ? { Fate: fate } : ({} as Record<string, string>) })
    w.playback_bomb(pose(1, false, 'burst', 900))
    w.playback_bomb(pose(1, true, 'burst', 0.3))
    w.playback_bomb(pose(1, true, 'burst', 0.3))
    w.playback_bomb(pose(2, true, 'dud', 30))
    w.playback_bomb(pose(3, true, 'burst', 30))
    expect(w.explosions).toEqual([[1, 0.3, 2, 'water'], [1, 30, 2, undefined]])
  })
})
