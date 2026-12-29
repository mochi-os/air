// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Recorder } from './acmi'
import { type Battery, lids as arms_lids, quiet as arms_quiet, read as arms_read, told as arms_told } from './arms'
import { blown, changed, changes, type Condition, dark, DISABLED, kindle, lean, lies, merge, read, shut, SUNK, toll, turned, UNDER, written, ridden, rode } from './condition'
import { wrecked } from './fate'
import { parse } from './playback'

const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// sent is a condition as burke's core writes one
const sent = (more: object = {}) => ({
  ship: 5,
  status: 1,
  since: 40,
  by: 3,
  hits: 4,
  way: 0.4,
  holes: [[30, -4, 3.5]],
  out: ['machinery', 'radar_roof'],
  closed: ['catapult_1', 'landing'],
  heeled: false,
  regions: [
    [0.2, 0, 0],
    [0.6, 0.4, 0.1],
  ],
  lie: [
    [50, 1, 0.01, 0.02],
    [60, 2, 0.02, 0.06],
  ],
  counts: [[3, 4, 1, 0]],
  ...more,
})
const heard = (more: object = {}): Condition => read(sent(more))!

describe("a ship's condition is read from what was sent", () => {
  it('keeps what is sound', () => {
    const c = heard()
    expect(c.regions[1]).toEqual({ wreck: 0.6, fire: 0.4, flooding: 0.1 })
    expect(c.holes).toEqual([[30, -4, 3.5]])
    expect(c.lie).toHaveLength(2)
    expect(c.counts).toEqual([[3, 4, 1, 0]])
  })

  it('is nothing without a ship, and brings every number within what it can be', () => {
    for (const bad of [null, 'x', {}, { ship: -1 }, { ship: 1.5 }, []]) expect(read(bad)).toBeNull()
    const c = heard({ status: 9, way: NaN, hits: Infinity, holes: [[1, 2, 1e9], ['a', 1, 2], [1]], regions: [[5, -1, NaN], [2, -1, 3]], out: [7, 'aids'], closed: 'all', lie: [[60, 1e9, 99, -99], [50, 0, 0, 0], [Infinity, 1, 1, 1]] })
    expect(c.status).toBe(3)
    expect(c.way).toBe(1)
    expect(c.hits).toBe(0)
    expect(c.holes).toEqual([[1, 2, 30]])
    expect(c.regions).toEqual([{ wreck: 1, fire: 0, flooding: 1 }])
    expect(c.out).toEqual(['aids'])
    expect(c.closed).toEqual([])
    expect(c.lie).toEqual([
      [50, 0, 0, 0],
      [60, 500, 20, -20],
    ])
  })

  it('holds no more of a list than a ship can have', () => {
    const c = heard({ holes: Array(9999).fill([0, 0, 1]), out: Array(9999).fill('x'), lie: Array(99999).fill([1, 1, 1, 1]) })
    expect(c.holes).toHaveLength(64)
    expect(c.out).toHaveLength(64)
    expect(c.lie.length).toBeLessThan(5000)
  })
})

describe('how she lies', () => {
  it('goes from key to key, level before the first and still after the last', () => {
    const { lie } = heard()
    expect(lies(lie, 49)).toEqual({ sink: 0, trim: 0, list: 0 })
    expect(lies(lie, 55)).toEqual({ sink: 1.5, trim: expect.closeTo(0.015), list: expect.closeTo(0.04) })
    expect(lies(lie, 900)).toEqual({ sink: 2, trim: 0.02, list: 0.06 })
    expect(lies([], 5).sink).toBe(0)
  })

  it('gains the keys a change brings, and keeps those it had', () => {
    const next = merge(heard(), heard({ lie: [[61, 3, 0, 0]] }))
    expect(next.lie.map((k) => k[0])).toEqual([50, 60, 61])
    expect(merge(next, heard({ lie: [] })).lie).toHaveLength(3)
    expect(merge(null, heard()).lie).toHaveLength(2)
  })

  it('puts the sea where the lie says it stands in her frame', () => {
    for (const lie of [
      { sink: 2, trim: 0, list: 0 },
      { sink: 0, trim: 0.1, list: 0 },
      { sink: 1, trim: 0, list: 0.4 },
      { sink: 3, trim: -0.3, list: 1.1 },
    ]) {
      const l = lean(lie)
      for (const [x, z] of [[0, 0], [100, 0], [-80, 20], [30, -35]]) expect(turned(l, [x, lie.sink + lie.trim * x + lie.list * z, z])[1]).toBeCloseTo(0, 6)
      const [x, y, z] = turned({ ...l, rise: 0 }, [1, 0, 0])
      expect(z).toBeCloseTo(0, 9) // her bow keeps its heading
      expect(x).toBeGreaterThan(0)
      expect(y).toBeCloseTo(-lie.trim / Math.hypot(1, lie.trim, lie.list), 9)
    }
  })

  it('has a positive trim put her bow down and a positive list her starboard side', () => {
    const l = lean({ sink: 0, trim: 0.05, list: 0.1 })
    expect(turned(l, [100, 0, 0])[1]).toBeLessThan(-4)
    expect(turned(l, [0, 0, 30])[1]).toBeLessThan(-2.5)
  })
})

describe('what follows from it', () => {
  it('has her dark without power and once lost, and shut to jets out of action or heeled', () => {
    expect(dark(null)).toBe(false)
    expect(dark(heard())).toBe(true)
    expect(dark(heard({ out: [] }))).toBe(false)
    expect(dark(heard({ out: [], status: 2 }))).toBe(true)
    expect(shut(heard({ status: 0 }))).toBe(false)
    expect(shut(heard({ status: 0, heeled: true }))).toBe(true)
    expect(shut(heard())).toBe(true)
  })

  it('times each fire from when it took hold to when it was out', () => {
    const calm = heard({ regions: [[0.1, 0, 0]] })
    const burning = heard({ regions: [[0.3, 0.5, 0]] })
    let fires = kindle([], calm, 10, true)
    expect(fires[0].lit).toBe(Infinity)
    fires = kindle(fires, burning, 20, true)
    expect(fires[0]).toEqual({ lit: 20, dark: Infinity })
    expect(kindle(fires, burning, 30, true)[0].lit).toBe(20)
    fires = kindle(fires, calm, 40, true)
    expect(fires[0]).toEqual({ lit: 20, dark: 40 })
    expect(kindle(fires, burning, 50, true)[0]).toEqual({ lit: 50, dark: Infinity })
    expect(kindle([], burning, 20, false)[0].lit).toBe(-Infinity) // as she was found
  })

  it('knows a region that went up from one that burnt out', () => {
    expect(blown(heard(), heard({ regions: [[0.2, 0, 0], [1, 1, 0]] }))).toEqual([])
    expect(blown(heard(), heard({ regions: [[0.9, 0, 0], [0.7, 0, 0]] }))).toEqual([0])
    expect(blown(null, heard({ regions: [[1, 1, 0]] }))).toEqual([0])
  })
})

describe('what a pilot did to the ships', () => {
  const carrier = (ship: number) => ship === 0 || ship === 5
  const of = (slot: number, ...ships: [number, number[][]][]) => toll(ships.map(([ship, counts]) => heard({ ship, counts })), slot, carrier)

  it('is counted by kind, over every ship, and as his alone', () => {
    const ships: [number, number[][]][] = [
      [5, [[3, 9, 1, 0], [4, 2, 0, 1]]], // one put her out of action, the other sank her
      [0, [[3, 5, 1, 1]]],
      [1, [[3, 2, 0, 1], [4, 6, 0, 0]]],
      [6, [[4, 3, 0, 0]]],
    ]
    expect(of(3, ...ships)).toEqual({ disabled: 2, carriers: 1, destroyers: 1, hits: 0 })
    expect(of(4, ...ships)).toEqual({ disabled: 0, carriers: 1, destroyers: 0, hits: 9 })
    expect(of(7, ...ships)).toEqual({ disabled: 0, carriers: 0, destroyers: 0, hits: 0 })
  })
})

describe('a recording carries it', () => {
  // sail records a ship once a second for ten, with a condition where one is given
  const sail = (at: Record<number, string>) => {
    const recorder = new Recorder()
    for (let t = 0; t < 10; t++)
      recorder.add(100 + t, [{ id: 9, x: 6378137, y: 0, z: 0, roll: 0, pitch: 0, yaw: 0, name: 'Fujian', label: '', colour: 'Red', kind: 'Sea+Watercraft+AircraftCarrier', ...(at[t] ? { condition: at[t] } : {}) }])
    return parse(recorder.render(new Date(0), 'a flight'))
  }

  it('back whole, each time on the clock of the recording', () => {
    const first = heard({ out: ['aids, and more'] })
    const second = merge(first, heard({ status: 2, since: 66, lie: [[66, 5, 0.1, 0.2]] }))
    // the session's clock stood at 62 at the recording's second sample, and at 66 at its sixth
    const played = sail({ 2: written(first, -Infinity, 62), 6: written(second, 60, 66) })
    const list = changes(played.tracks.get(9)!.frames)
    expect(list.map((c) => c.time)).toEqual([2, 6])
    expect(list[0].condition.out).toEqual(['aids, and more'])
    expect(list[0].condition.lie.map((k) => k[0])).toEqual([-10, 0])
    expect(list[1].condition.lie.map((k) => k[0])).toEqual([-10, 0, 6])
    expect(list[1].condition).toMatchObject({ status: 2, since: 6 })
    expect(changed(list, 1)).toBeNull()
    expect(changed(list, 5.9)!.condition.status).toBe(1)
    expect(changed(list, 6)!.condition.status).toBe(2)
    expect(list[0].blazes[1].lit).toBe(2)
  })

  it('and a recording without one, or with a broken one, has none', () => {
    expect(changes(sail({}).tracks.get(9)!.frames)).toEqual([])
    expect(changes(sail({ 3: '{"ship":5,' }).tracks.get(9)!.frames)).toEqual([])
  })
})

// lift cuts one top-level function out of the engine
function lift(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = engine.slice(start + 1)
  const end = /\n(?=\S)/.exec(rest)
  return end ? rest.slice(0, end.index + 1) : rest
}

describe('the engine', () => {
  const judge = new Function('condition_dark', 'condition_shut', 'SUNK', 'DISABLED', 'UNDER', `${lift('ship_judged')} return ship_judged;`)(dark, shut, SUNK, DISABLED, UNDER) as (b: object, state: object | null | undefined) => void
  const judged = (more: object) => {
    const b: Record<string, unknown> = {}
    judge(b, { condition: heard({ out: [], closed: [], ...more }) })
    return ['lost', 'out', 'under', 'dark', 'mute', 'shut'].filter((k) => b[k])
  }

  it('works out once what follows from a condition', () => {
    expect(judged({ status: 0 })).toEqual([])
    expect(judged({ status: 0, out: ['aids'] })).toEqual(['mute'])
    expect(judged({ status: 0, out: ['machinery'] })).toEqual(['dark', 'mute'])
    expect(judged({ status: 0, closed: ['catapult_2'] })).toEqual([])
    expect(judged({ status: 0, closed: ['landing'] })).toEqual(['shut'])
    expect(judged({ status: 1 })).toEqual(['out', 'shut'])
    expect(judged({ status: 2 })).toEqual(['lost', 'dark', 'mute', 'shut'])
    expect(judged({ status: 3 })).toEqual(['lost', 'under', 'dark', 'mute', 'shut'])
  })

  it('makes a ship whole again when her condition is taken from her', () => {
    const b: Record<string, unknown> = {}
    judge(b, { condition: heard({ status: 3 }) })
    judge(b, undefined)
    expect(['lost', 'out', 'under', 'dark', 'mute', 'shut'].filter((k) => b[k])).toEqual([])
    expect(b.state).toBeNull()
  })

  it('begins each flight of single player with every ship whole again, whatever became of her in the last', () => {
    const begin = new Function('ship_judged', 'sailing', 'ship_conditions', `const MULTIPLAYER=false, ship_batteries=new Map(), ship_heard=new Map(), ship_lids_shut=()=>{}; ${lift('ships_stand')} ships_stand();`)
    const sunk = { condition: heard({ status: 3 }) }
    const ships = [{ number: 0 }, { number: 1 }] as Record<string, unknown>[]
    const known = new Map([[1, sunk]])
    judge(ships[1], sunk)
    expect(ships[1].lost).toBe(true)
    begin(judge, ships, known)
    expect([known.size, ships[1].lost, ships[1].under, ships[1].shut]).toEqual([0, false, false, false])
  })

  // the engine's own hearing of a change, its words and its log row, with the fleet's numbers for free flight
  const told = (match: boolean, changes: object[], known = false) =>
    new Function(
      'condition_read', 'condition_merge', 'kindle', 'blown', 'wrecked', 'toll', 'changes', 'known',
      `const MULTIPLAYER=${match}, BANDIT='Bandit', cfg={ callsign:'Viper' }, net={ slot:3, names:new Map([[3,'Ann'],[4,'Bo']]) }, carrier_time=0, running=true, sailing=[], ship_conditions=new Map(), said=[];
      const fleet=[{ short:'Ford' },{ short:'Ted Stevens', carrier:'ford' }], ships_layout=()=>['free',false], ships_sailing=()=>fleet;
      const comm=(text)=>said.push(text), translate=(text,values)=>text.replace(/{(\\w+)}/g,(_,k)=>values[k]);
      ${lift('ship_struck')} ${lift('ship_called')} ${lift('ship_told')} ${lift('toll_row')}
      for(const c of changes) ship_struck(c,known); return { said, row:toll_row() };`
    )(read, merge, kindle, blown, wrecked, toll, changes, known) as { said: string[]; row: object }
  const fight = [
    sent({ ship: 0, status: 0, by: -1, counts: [[3, 1, 0, 0]] }),
    sent({ ship: 0, status: 1, by: 3, counts: [[3, 2, 1, 0]] }),
    sent({ ship: 0, status: 1, by: 3, counts: [[3, 2, 1, 0]] }),
    sent({ ship: 1, status: 2, by: 4, counts: [[4, 3, 0, 1], [3, 1, 0, 0]] }),
    sent({ ship: 0, status: 2, by: -1, counts: [[3, 2, 1, 0]] }),
    sent({ ship: 0, status: 3, by: -1, counts: [[3, 2, 1, 0]] }),
  ]

  it('tells everyone once of each ship put out of action or sunk, and by whom, and logs what this pilot did', () => {
    const heard = told(true, fight)
    expect(heard.said).toEqual(['Ann put Ford out of action', 'Bo sank Ted Stevens', 'Ford sank'])
    expect(heard.row).toEqual({ disabled: 1, carriers: 0, destroyers: 0, hits: 1 })
  })

  it('tells one who joins nothing of what was done before he came', () => {
    expect(told(true, fight, true).said).toEqual([])
  })

  it('names the pilot of single player by his callsign, and counts his from the first slot', () => {
    const heard = told(false, [sent({ ship: 1, status: 2, by: 0, counts: [[0, 4, 0, 1]] }), sent({ ship: 0, status: 1, by: 1, counts: [[1, 4, 1, 0]] })])
    expect(heard.said).toEqual(['Viper sank Ted Stevens', 'Bandit put Ford out of action'])
    expect(heard.row).toEqual({ disabled: 0, carriers: 0, destroyers: 1, hits: 0 })
  })

  it('shows a replay what the recording has of her condition, before it finds the ship the pilot is by', () => {
    expect(lift('playback_step')).toMatch(/ships_replay\(playback_clock\); ships_suffered\(playback_clock\); ship_near\(\);/)
    expect(lift('ships_suffered')).toContain('ship_judged(b,condition_changed(b.changes,t));')
  })

  it('records her bow up as pitch and her starboard side down as roll, in degrees, whatever her heading', () => {
    const { turn } = lean({ sink: 0, trim: -Math.tan(Math.PI / 36), list: 0 }) // bow up five degrees
    const over = lean({ sink: 0, trim: 0, list: Math.tan(Math.PI / 18) }) // ten to starboard
    const attitude = (q: { x: number; y: number; z: number; w: number }) =>
      new Function('THREE', 'q', `const D2R=Math.PI/180, _lean_up=new THREE.Vector3(), carrier_turn=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),2).multiply(new THREE.Quaternion().copy(q)); ${lift('ship_attitude')} return ship_attitude();`)(THREE, q)
    expect(attitude(turn)).toEqual({ pitch: expect.closeTo(5, 6), roll: expect.closeTo(0, 6) })
    expect(attitude(over.turn)).toEqual({ pitch: expect.closeTo(0, 6), roll: expect.closeTo(10, 6) })
  })

  it('has a recorded ship ride the waves smoothly between her samples', () => {
    const swell = (t: number) => ({ sink: 1.5 * Math.sin(0.6 * t), trim: 0.01 * Math.cos(0.6 * t), list: 0.04 * Math.sin(0.4 * t + 1) })
    const written = (t: number) => { const l = swell(t); return `${l.sink.toFixed(3)}|${l.trim.toFixed(5)}|${l.list.toFixed(5)}` }
    const keys = rode([{ time: -1, properties: {} }, ...Array.from({ length: 40 }, (_, t) => ({ time: t, properties: { Lie: written(t) } }))])
    expect(keys).toHaveLength(40)
    for (let t = 2; t < 37; t += 0.13) {
      expect(Math.abs(ridden(keys, t).sink - swell(t).sink)).toBeLessThan(0.02)
      expect(Math.abs(ridden(keys, t).trim - swell(t).trim)).toBeLessThan(0.0002)
      expect(Math.abs(ridden(keys, t).list - swell(t).list)).toBeLessThan(0.0005)
    }
    expect(ridden(keys, 99)).toEqual({ sink: keys[39][1], trim: keys[39][2], list: keys[39][3] })
    expect(rode([{ time: 0, properties: { Condition: '{}' } }])).toEqual([])
  })

  it('lays her down in the sea on the heading she had, and hides her once under', () => {
    const lay = new Function(
      'THREE',
      'condition_lean',
      'condition_lies',
      'lie',
      'under',
      'rode',
      `const playback={}, condition_ridden=(k,t)=>k[0][0]===t?{ sink:k[0][1], trim:k[0][2], list:k[0][3] }:null, heading=0.7, CARRIER={ x:100, z:-50, deckY:23, height:18 }, carrier_turn=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),heading), carrier_rig={ visible:true }, hand={ under, rode, state:{ condition:{ lie } } };
      let still=null; const carrier_hang=(at,turn,steady)=>{ still=steady; CARRIER.x=at.x; CARRIER.deckY=at.y; CARRIER.z=at.z; carrier_turn.copy(turn); };
      ${/\nconst _lean_turn=[^\n]*/.exec(engine)![0]}
      ${lift('ship_leaned')} ${lift('ship_lies')} ${lift('ship_origin')} ${lift('ship_point_at')} ${lift('ship_laid')}
      ship_laid(60,true); return { at:ship_point_at, origin:ship_origin(), shown:carrier_rig.visible, still, deck:{ x:CARRIER.x, y:CARRIER.deckY, z:CARRIER.z } };`
    )
    const sound = lay(THREE, lean, lies, [], false)
    expect(sound.origin).toEqual({ x: expect.closeTo(100, 9), y: expect.closeTo(5, 9), z: expect.closeTo(-50, 9) }) // the sea stands at 5 there
    const lie = { sink: 2, trim: 0.02, list: 0.06 }
    const made = lay(THREE, lean, lies, heard().lie, false)
    expect(made.origin.x).toBeCloseTo(100, 9)
    expect(made.origin.z).toBeCloseTo(-50, 9)
    for (const [x, z] of [[0, 0], [140, 10], [-120, -25]]) expect(made.at([x, lie.sink + lie.trim * x + lie.list * z, z]).y).toBeCloseTo(5, 6)
    const bow = made.at([100, 0, 0])
    expect(Math.atan2(-(bow.z - made.origin.z), bow.x - made.origin.x)).toBeCloseTo(0.7, 9)
    expect([made.shown, lay(THREE, lean, lies, [], true).shown]).toEqual([true, false])
    // a recording that has how the waves moved her too lays her so, her landing lights where her wounds alone have her
    const moved = lay(THREE, lean, lies, heard().lie, false, [[60, -1.5, -0.01, 0.03]])
    for (const [x, z] of [[0, 0], [140, 10], [-120, -25]]) expect(moved.at([x, -1.5 - 0.01 * x + 0.03 * z, z]).y).toBeCloseTo(5, 6)
    expect(moved.still.position.distanceTo(made.deck)).toBeLessThan(1e-9)
  })

  it("takes a match's from the event and the welcome, and single player's from the core each step", () => {
    expect(engine).toContain('else if(e.condition){ ship_struck(e.condition,false); flight_condition(e.condition); } break;')
    expect(lift('ships_stand')).toContain('for(const c of net.welcome.spawn.ships?.conditions??[]) ship_struck(c,true);')
    expect(engine).toMatch(/\n\t\tships_underway\(\); ships_stand\(\);/)
    expect(lift('harm_frame')).toContain('if(!MULTIPLAYER) for(const c of flight_conditions()) ship_struck(c,false);')
  })

  // a client that joins a match: what its welcome says of the ships, what it hears while it loads, and what once it flies
  const joined = (welcome: object, loading: object[], flying: object[] = []) => {
    const cases = ['condition', 'arms'].map((kind) => engine.match(new RegExp(`\\tcase "${kind}": .*`))![0]).join('\n')
    return new Function(
      'condition_read', 'condition_merge', 'kindle', 'arms_read', 'arms_told', 'arms_quiet', 'welcome', 'loading', 'flying',
      `const MULTIPLAYER=true, net={ welcome:{ spawn:{ ships:welcome } } }, carrier_time=0, running=false, sailing=[], ship_conditions=new Map(), ship_batteries=new Map(), ship_heard=new Map(), cfg={}, record_started=false, ships_waiting=[], core=[];
      const flight_condition=(c)=>core.push(c), ship_judged=()=>{}, ship_lids_shut=()=>{}; let flight_active=false;
      ${lift('ship_struck')} ${lift('ship_armed')} ${lift('ships_stand')}
      const hear=(e)=>{ switch(e.kind){ ${cases}
      } };
      for(const e of loading) hear(e); ships_stand(); flight_active=true; const started=core.length; for(const e of flying) hear(e);
      return { harm:ship_conditions.get(6)?.condition, battery:ship_batteries.get(6), core, started };`
    )(read, merge, kindle, arms_read, arms_told, arms_quiet, welcome, loading, flying) as { harm: Condition; battery: Battery; core: Condition[]; started: number }
  }
  const mounts = [{ name: 'bow', covers: 'bow_covers', muzzles: [0, 1, 2, 3] }] as never
  const bare = (battery: Battery) => [...arms_lids(battery, { cells: [], vents: [], mounts }, 100).keys()].map((name) => +name.split(' ')[2]).sort()
  const shot = (number: number, time: number) => ({ kind: 'arms', arms: { ship: 6, launch: [['bow', number, time, 32768 + number]] } })
  const fired = { arms: [{ ship: 6, gone: [['bow', 1], ['bow', 2]] }] }

  it('takes what it hears of a ship while it loads after what she had fired when it joined', () => {
    expect(bare(joined(fired, []).battery)).toEqual([1, 2])
    expect(bare(joined(fired, [shot(3, 14)]).battery)).toEqual([1, 2, 3])
    expect(bare(joined(fired, [shot(3, 14)], [shot(4, 30)]).battery)).toEqual([1, 2, 3, 4])
    expect(bare(joined(fired, [shot(3, 14), { kind: 'arms', arms: { ship: 6, filled: [['bow', 20]] } }], [shot(1, 30)]).battery)).toEqual([1])
  })

  it('and after how she lay, which a change does not say again', () => {
    const lying = { conditions: [sent({ ship: 6, status: 1, lie: [[10, 0.5, 0.01, 0]] })] }
    const worse = { kind: 'condition', condition: sent({ ship: 6, status: 2, lie: [] }) }
    const { harm, core, started } = joined(lying, [worse])
    expect([harm.status, harm.lie.map((k) => k[1])]).toEqual([2, [0.5]])
    expect([started, core.map((c) => c.status)]).toEqual([1, [2]]) // the core is told once, as she stands
    expect(joined(lying, [], [worse]).core.map((c) => c.status)).toEqual([1, 2])
  })
})
