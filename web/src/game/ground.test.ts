// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { CREDIT, credit } from './fate'
import { available } from './ground'
import { ranging, geometry, pick, Picture, Radar, COLUMNS, ROWS, LEVELS, NM } from './radar'

describe('available', () => {
  it('opens air-to-ground in developer mode', () => {
    expect(available('?developer=1')).toBe(true)
    expect(available('?task=free&developer=1')).toBe(true)
  })

  it('reads the flag the router writes as JSON', () => {
    expect(available('?developer=%221%22')).toBe(true)
  })

  it('keeps air-to-ground closed to everyone else', () => {
    expect(available('')).toBe(false)
    expect(available('?developer=0')).toBe(false)
    expect(available('?developer=true')).toBe(false)
    expect(available('?task=free')).toBe(false)
  })
})

// The rules that come with air-to-ground, in single player. engine.ts cannot
// be imported (WebGL at module scope), so the functions are lifted from its
// source and run against stand-ins, as posthumous.test.ts does.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
// a run of lines from the engine, from the one starting with first to the one
// starting with last
function lines(first: string, last: string): string {
  const start = source.indexOf(first)
  expect(start, first).toBeGreaterThan(0)
  const end = source.indexOf('\n', source.indexOf(last, start))
  expect(end, last).toBeGreaterThan(start)
  return source.slice(start, end)
}

interface Verdict {
  kill: boolean
  impacts: { x: number; y: number; z: number }[]
}
interface Splashed {
  blasts: { target: number; identity: number; klass: number; closing: number }[]
  crashes: string[][]
  destroyed: string[]
  own_kills: number
  hit_flash: number
  sparks: number
}
// A missile's burst 5 m from the pilot's jet and 5 m from the bandit's, which
// flies head on to it 10 m away; verdicts says what the warhead does to each
// (-1 the pilot's jet, 0 the bandit).
function splashing(ground: boolean, verdicts: Record<number, Verdict>) {
  return new Function(
    'THREE',
    'verdicts',
    `let crash_t=0, has_enemy=true, own_kills=0, hit_flash=0, sparks=0;
     const _v=new THREE.Vector3();
     const STRIKE=${ground}, BANDIT='BANDIT', battle_tick=7;
     const ownship={ pos:{ x:0, y:3000, z:0 }, velx:250, vely:0, velz:0 };
     const bandit={ pos:{ x:10, y:3000, z:0 }, velx:-250, vely:0, velz:0, group:{ visible:true, quaternion:new THREE.Quaternion(), position:new THREE.Vector3(10, 3000, 0) } };
     const blasts=[], crashes=[], destroyed=[];
     const cheat=()=>false, audio_hit=()=>{}, hit_sparks=()=>{ sparks++; }, battle_aim=(jet)=>jet;
     const battle_blast=(target,burst,aim,identity,tick,klass,closing)=>{ blasts.push({ target, identity, klass, closing }); return verdicts[target]; };
     const crash_ownship=(why,killer)=>crashes.push([why,killer]), bandit_destroy=(why)=>destroyed.push(why);
     ${lift('splash')}
     return (prey, identity) => { splash({ x:5, y:3000, z:0 }, 1.4, { vx:600, vy:0, vz:0 }, identity, prey==='pilot'?ownship:prey==='bandit'?bandit:{});
       return { blasts, crashes, destroyed, own_kills, hit_flash, sparks }; };`
  )(THREE, verdicts) as (prey: string, identity: number) => Splashed
}
const spared: Verdict = { kill: false, impacts: [] }
const killed: Verdict = { kill: true, impacts: [{ x: 0, y: 0, z: 1 }] }

describe('a missile burst in a mission open to air-to-ground', () => {
  it('reaches nobody beside its target in any other mission', () => {
    const s = splashing(false, { [-1]: killed, 0: killed })('bandit', 0)
    expect(s.blasts).toEqual([])
    expect(s.crashes).toEqual([])
  })

  it("downs the pilot with his own missile's burst, as nobody's kill", () => {
    const s = splashing(true, { [-1]: killed, 0: killed })('bandit', 0)
    expect(s.blasts).toEqual([{ target: -1, identity: 0, klass: 1.4, closing: 350 }]) // the bandit it fused on is judged by the missile's own branch, never twice
    expect(s.crashes).toEqual([['self', '']])
    expect(s.hit_flash).toBeGreaterThan(0)
  })

  it("downs the bandit with its own missile's burst, and the pilot is not credited", () => {
    const s = splashing(true, { [-1]: spared, 0: killed })('pilot', 1)
    expect(s.blasts).toEqual([{ target: 0, identity: 1, klass: 1.4, closing: 850 }])
    expect(s.destroyed).toEqual(['self'])
    expect(s.own_kills).toBe(0)
    expect(s.sparks).toBe(1) // where its fragments struck
  })

  it('reaches both jets when it fused on neither, crediting each wound to its shooter', () => {
    const own = splashing(true, { [-1]: spared, 0: killed })('neither', 0)
    expect(own.blasts.map((b) => [b.target, b.identity])).toEqual([[-1, 0], [0, 0]])
    expect(own.destroyed).toEqual(['verdict'])
    expect(own.own_kills).toBe(1)
    const theirs = splashing(true, { [-1]: killed, 0: spared })('neither', 1)
    expect(theirs.crashes).toEqual([['missile', 'BANDIT']])
  })
})

describe("the bandit's own weapon", () => {
  const harm = new Function(
    'CREDIT',
    'credit',
    `let own_kills=0;
     const BATTLE={ explode:1 }, cfg={ callsign:'CHRIS' }, destroyed=[];
     const bandit={ harm:{} };
     const bandit_destroy=(why)=>destroyed.push(why);
     ${lift('bandit_harm')}
     return (set) => { const battle=new Array(65).fill(0); battle[60]=-1; battle[64]=-1; for(const [k,v] of Object.entries(set)) battle[k]=v;
       bandit.fate=undefined; destroyed.length=0; own_kills=0; bandit_harm(battle); return { fate:bandit.fate, killer:bandit.killer, destroyed:[...destroyed], own_kills }; };`
  )(CREDIT, credit) as (set: Record<number, number>) => { fate?: string; killer?: string; destroyed: string[]; own_kills: number }

  it('is no kill of the pilot when its fire ends it', () => {
    expect(harm({ 10: 1, 64: 3 })).toMatchObject({ destroyed: ['self'], own_kills: 0 })
    expect(harm({ 10: 1, 60: 3 })).toMatchObject({ destroyed: ['fire'], own_kills: 1 })
    expect(harm({ 10: 1, 64: CREDIT })).toMatchObject({ destroyed: ['fire'], own_kills: 1 }) // the minute is up, as the server's credit reads it
  })

  it('names nobody when it kills its own pilot', () => {
    expect(harm({ 9: 1, 64: 3 })).toMatchObject({ fate: 'self', killer: '' })
    expect(harm({ 9: 1, 60: 3 })).toMatchObject({ fate: 'pilot', killer: 'CHRIS' })
  })
})

describe("the pilot's own weapon", () => {
  const dies = new Function(
    'CREDIT',
    `const crashes=[], ownship={}, has_enemy=true, BANDIT='BANDIT', crash_t=0, notice=()=>{}, translate=(t)=>t;
     const crash_ownship=(why,killer)=>{ crashes.push([why,killer]); };
     return (own_self, exploded, downed) => { crashes.length=0; (()=>{ ${lines('const mine=own_self', 'if(downed&&crash_t<=0)')} })(); return crashes[0]; };`
  )(CREDIT) as (own_self: number, exploded: boolean, downed: boolean) => string[]

  it('ends his life as his own doing when it hurt him last, inside the minute', () => {
    expect(dies(3, true, false)).toEqual(['self', ''])
    expect(dies(3, false, true)).toEqual(['self', ''])
    expect(dies(-1, true, false)).toEqual(['fire', 'BANDIT'])
    expect(dies(-1, false, true)).toEqual(['pilot', 'BANDIT'])
    expect(dies(CREDIT, true, false)).toEqual(['fire', 'BANDIT'])
  })

  it('reads how long since he hurt himself from every battle step', () => {
    expect(source).toMatch(/own_leak=battle\[5\]; own_self=battle\[61\];/)
  })
})

describe('a match open to air-to-ground', () => {
  // The server names a jet downed by its own weapon with the cause "self" and
  // credits nobody (world/games/air air.go die).
  const kill = new Function(
    `const net={ slot:0, names:new Map([[1,'CHRIS'],[2,'NUMAN']]) }, fed=[];
     const feed=(fate,killer,victim)=>fed.push([fate,killer,victim]);
     return (e, slot, intact, gone) => { fed.length=0; ${lines('const by=Number(e.by)', 'const fate=')}
       ${lines('if(net) feed(wreck?', 'if(net) feed(wreck?')}
       return { fate, named, fed:fed[0] }; };`
  )() as (e: object, slot: number, intact: boolean, gone?: { why: string }) => { fate: string; named: string; fed: string[] }

  it("reads a jet's death by its own weapon as that", () => {
    expect(kill({ by: -1, cause: 'self' }, 2, false)).toEqual({ fate: 'self', named: '', fed: ['self', '', 'NUMAN'] })
    expect(kill({ by: -1, cause: 'self' }, 2, true, { why: 'pilot' })).toMatchObject({ fate: 'self' })
    expect(kill({ by: -1, cause: 'self' }, 2, true, { why: 'eject' })).toMatchObject({ fate: 'eject' })
    expect(kill({ by: 1 }, 2, false)).toEqual({ fate: 'battle', named: 'CHRIS', fed: ['battle', 'CHRIS', 'NUMAN'] })
  })
})

describe('the gate in single player', () => {
  it('reaches every volley and round step', () => {
    const calls = source.split('\n').filter((line) => /battle_(volley|fly)\(/.test(line))
    expect(calls.length).toBeGreaterThanOrEqual(8)
    for (const line of calls) expect(line, line.trim().slice(0, 80)).toMatch(/,\s?STRIKE\)/)
  })

  it('travels in the words the core reads it from', () => {
    const core = readFileSync(fileURLToPath(new URL('../../../../../world/wasm/battle.go', import.meta.url)), 'utf8')
    const flight = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    const body = (text: string, start: string) => text.slice(text.indexOf(start), text.indexOf('\n}\n', text.indexOf(start)))
    const wrote = (name: string) => Number(/b\[(\d+)\] = ground \? 1 : 0/.exec(body(flight, `export function ${name}(`))?.[1])
    expect(wrote('battle_volley')).toBe(Number(/arsenal\[(\d+)\] > 0\.5 \{/.exec(body(core, 'func volley('))?.[1]))
    expect(wrote('battle_fly')).toBe(Number(/ground := arsenal\[(\d+)\] > 0\.5/.exec(body(core, 'func fly('))?.[1]))
    expect(Number(/const battle_output = new Float64Array\((\d+)\)/.exec(flight)?.[1])).toBe(Number(/const progress_words = (\d+)/.exec(core)?.[1]))
  })
})

describe("single player's warheads", () => {
  it('carry the classes the server gives them', () => {
    const blast = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/battle/blast.go', import.meta.url)), 'utf8')
    const flight = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    const server = (name: string) => Number(new RegExp(`\\n\\t${name}\\s*=\\s*([0-9.]+)`).exec(blast)?.[1])
    const client = /export const WARHEAD = \{ heater: ([0-9.]+), radar: ([0-9.]+) \}/.exec(flight)
    expect(Number(client?.[1])).toBe(server('Heater'))
    expect(Number(client?.[2])).toBe(server('Radar'))
    expect(server('Radar')).toBeGreaterThan(1)
  })

  it("credit the bandit with its missiles' bursts on the pilot, and keep their verdict", () => {
    const code = (line: string) => line.split('//')[0]
    const all = source.split('\n')
    const at = all.flatMap((line, i) => (/const own=battle_blast\(-1,.*battle_aim\(ownship\),1,/.test(code(line)) ? [i] : []))
    expect(at, 'the AIM-120 and the AIM-9M').toHaveLength(2)
    for (const i of at) expect(all.slice(i, i + 2).map(code).join('\n'), all[i].trim().slice(0, 80)).toMatch(/m\.judged=own\.judged; m\.spot=own\.spot;/)
  })
})

// The radar in the A/G master mode, for developers: it leaves the air, and with
// a target designated the mission computer commands air-to-ground ranging.
// The map world: the chart a kilometre west of the engine's frame, an island 5 km out in it whose western strip is a
// runway, a building and a mast on it, the ship to the north-west, the jet 3,000 m up heading north, and the INS 300 m
// off to the east.
const MAP_WORLD = `const D2R=Math.PI/180, THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(Math.max(v,a),b) } };
  let master="ag", ddi_dirty=false, agr=null; const SURFACE=true, aim_ranging=()=>false;
  const RADAR=new Radar(), ownship={ pos:{ x:0, y:3000, z:0 }, fwd:{ x:0, y:0, z:-1 } }, error={ x:300, z:0 };
  const nav={ designation:null, auto:true };
  const navigate={ place:(n,t)=>({ x:t.x+error.x, z:t.z+error.z }), undesignate:(n)=>{ if(!n.designation) return false; n.designation=null; return true; } };
  const nav_sense=()=>({ x:ownship.pos.x, z:ownship.pos.z });
  const theatre={ frame:{ altitude:(p)=>p.y }, charting:"home", charted:"frame" };
  const earth_placed=(r,x,y,z,out)=>{ out.x=x+(r==="frame"?1000:-1000); out.y=y; out.z=z; return out; };
  const homeward=(p)=>({ x:p.x-1000, y:p.y??0, z:p.z }), earth_vector=(r,v)=>({ x:v.x, y:v.y, z:v.z });
  let _ground_kind="";
  const land_height=(x,z)=>{ if(x>4000&&x<6000&&z>-6000&&z<-4000){ _ground_kind=x<4500?"runway":"ground"; return 5; } return -1e9; };
  const obstacles={ buildings:[{ minx:4900, maxx:5100, minz:-5100, maxz:-4900, topY:25 }], posts:[{ x:5500, z:-5500, y1:40 }] };
  const CARRIER={ x:-9000, z:-9000, deckY:20 }, map_cursor={ across:0, along:10*NM };
  const radar_geometry=geometry, radar_pick=pick;
  ${/\nlet _reflectors=[^\n]*\n/.exec(source)![0]}`
const MAP_FUNCTIONS = ['surfaced', 'agr_commanded', 'map_own', 'map_area', 'map_reflectors', 'map_fix', 'map_cue', 'map_scale', 'map_step', 'map_designate', 'map_undesignate', 'map_press', 'map_slew', 'rdr_point']
function mapped(body: string): unknown {
  return new Function('Radar', 'geometry', 'pick', 'NM', `${MAP_WORLD}
    ${MAP_FUNCTIONS.map(lift).join('\n')}
    ${body}`)(Radar, geometry, pick, NM)
}
// format draws the A/G format into a context that keeps its legends, its text and the circles it strokes
function format(o: { agr?: { range: number | null; error: number } | null; body?: string; master?: string }) {
  return new Function('Radar', 'geometry', 'pick', 'NM', 'COLUMNS', 'ROWS', 'LEVELS', 'o', `${MAP_WORLD}
    const MAP_COLUMNS=COLUMNS, MAP_ROWS=ROWS, MAP_LEVELS=LEVELS; agr=o.agr===undefined?null:o.agr;
    const legends=[], texts=[], arcs=[], fills=[], ddi_legend=(x,pb,text,on,boxed)=>legends.push(on?[pb,text,true]:[pb,text]);
    const x=new Proxy({}, { get:(t,k)=>k==="fillText"?(s)=>texts.push(s):k==="arc"?(cx,cy,r)=>arcs.push([Math.round(cx),Math.round(cy),r]):k==="fill"?()=>fills.push(x.fillStyle):k in t?t[k]:()=>{}, set:(t,k,v)=>{ t[k]=v; return true; } });
    ${[...MAP_FUNCTIONS, 'ddi_surface', 'map_cells'].map(lift).join('\n')}
    ${o.agr !== undefined ? 'nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt" };' : ''}
    ${o.body ?? ''}
    ddi_surface(x); return { legends, texts, arcs, fills };`)(Radar, geometry, pick, NM, COLUMNS, ROWS, LEVELS, o) as { legends: unknown[][]; texts: string[]; arcs: number[][]; fills: string[] }
}

describe('the radar in A/G', () => {
  const surfaced = (gate: boolean, master: string) =>
    new Function(`const SURFACE=${gate}; let master="${master}"; ${lift('surfaced')}
return surfaced();`)() as boolean

  it('works the ground in A/G alone, and only behind the gate', () => {
    expect(source).toMatch(/\nconst SURFACE=available\(\);/)
    expect(surfaced(true, 'ag')).toBe(true)
    expect([surfaced(false, 'ag'), surfaced(true, 'nav'), surfaced(true, 'gun'), surfaced(true, '120c')]).toEqual([false, false, false, false])
    expect(lift('radar_step')).toContain('\n\tRADAR.surface=surfaced();\n\tRADAR.step(dt,radar_own(),contacts()); radar_stamp=sim_time;\n\tagr=radar_agr();\n\tif(RADAR.surface) map_step(dt);')
  })

  interface Agr { range: number | null; error: number }
  const thirty = { x: 0, y: -0.5, z: -Math.sqrt(3) / 2 } // ahead, 30° below the horizon
  const commanded = (o: { surface?: boolean; silent?: boolean; designation?: object | null; hill?: number; drift?: object; impact?: object }) =>
    new Function(
      'o', 'radar_range', 'Three',
      `const RADAR={ surface:o.surface??true, silent:()=>!!o.silent };
       const nav={ designation:o.designation===undefined?{ x:0, z:-5196, elevation:0, stage:"tgt" }:o.designation, ins:{ drift:o.drift??{ x:0, z:0 } } };
       const ownship={ fwd:{ x:0, y:0, z:-1 }, pos:{ x:0, y:3000, z:0 } }, designation_line=()=>(${JSON.stringify(thirty)});
       const radar_own=()=>({ x:0, y:3000, z:0, heading:0 }), sunk=(x,y,z)=>y<=0, ground_height=()=>o.hill??-Infinity;
       const aim_ranging=()=>!!o.impact, aiming=o.impact?{ fall:{ impact:o.impact } }:null, THREE=Three;
       ${/\nconst _agr_line=[^\n]*\n/.exec(source)![0]}
       ${lift('agr_line')}
       ${lift('radar_agr')}
return radar_agr();`
    )(o, ranging, THREE) as Agr | null

  it('ranges to a designated target along the line the suite computes to it', () => {
    expect(commanded({})!.range).toBeCloseTo(6000, 0) // 3,000 m up, 30° down to the sea
    expect(commanded({ hill: 1000 })!.range, 'the ground under the line, not the sea').toBeCloseTo(4000, 0)
    expect(commanded({ drift: { x: 0, z: 2 } })!.error, 'VEL: the INS drifting 2 m/s south, the line ahead to the north').toBeCloseTo(2 * Math.sqrt(3) / 2 * 1.944, 2)
  })

  it('ranges for CCIP along the line to the bomb\'s impact, ahead of any designation (#21)', () => {
    expect(commanded({ impact: { x: 0, y: 0, z: -4000 } })!.range, '3,000 m up, the impact 4,000 m ahead: 5,000 m down its line').toBeCloseTo(5000, 0)
    expect(commanded({ impact: { x: 0, y: 0, z: -4000 }, designation: null })!.range, 'with no target designated').toBeCloseTo(5000, 0)
  })

  it('is commanded only in the ground modes with a target designated, and measures nothing silent', () => {
    expect(commanded({ designation: null })).toBeNull()
    expect(commanded({ designation: { x: 0, z: -5196, elevation: 0, stage: 'oap' } }), 'an offset aimpoint waiting for its offset').toBeNull()
    expect(commanded({ surface: false })).toBeNull()
    expect(commanded({ silent: true })).toEqual({ range: null, error: -0 })
  })

  it('leaves the sensor control switch to the ground: forward is no ACM condition', () => {
    const forward = (gate: boolean) =>
      new Function(`let master="ag", castle=null, glance=0, ddi_dirty=false, designator="left", hud_priority=false;
        const SURFACE=${gate}, RADAR={ auto:false, acm:"wacq" }, hmd={ priority:false };
        const helmet={ slaving:()=>false, ready:()=>true, exit:()=>{} }, mc=()=>({}), aacq=()=>{}, ddi_state={};
        ${lift('surfaced')}
${lift('sensor')}
sensor("forward"); const forward=[RADAR.auto, hmd.priority, hud_priority]; sensor("left"); return [...forward, hud_priority, designator];`)() as [boolean, boolean, boolean, boolean, string]
    expect(forward(true), 'the TDC to the HUD (#21, the DCS guide), and back to a display toward it').toEqual([false, false, true, false, 'left'])
    expect(forward(false), 'without the gate A/G keeps today\'s boresight').toEqual([true, false, false, false, 'left'])
  })

  it('commands AGR for a target designated in A/G by anything but the radar, which goes on mapping with its own', () => {
    const commanded = (designation: string, gate = true, master = 'ag', ccip = false) =>
      new Function(`const SURFACE=${gate}; let master="${master}"; const nav={ designation:${designation} }, aim_ranging=()=>${ccip};
        ${lift('surfaced')}
${lift('agr_commanded')}
return agr_commanded();`)() as boolean
    expect(commanded('{ stage:"tgt" }')).toBe(true)
    expect([commanded('null', true, 'ag', true), commanded('null', false, 'ag', true)], 'for CCIP with the TDC at the HUD (#21): the radar slaved to the impact').toEqual([true, false])
    expect([commanded('{ stage:"tgt", sensor:"radar" }'), commanded('{ stage:"oap" }'), commanded('null')]).toEqual([false, false, false])
    expect([commanded('{ stage:"tgt" }', false), commanded('{ stage:"tgt" }', true, 'nav')]).toEqual([false, false])
  })

  it('gives the attack format AGR beside its mode button, with the range in feet and VEL, and nothing but SIL and UNDES', () => {
    expect(format({ agr: { range: 6000, error: 3.4 } })).toMatchObject({ legends: [[8, 'SIL', true], [10, 'UNDES', true], [6, 'AGR', true]], texts: ['19686 FT', 'VEL +3'] })
    expect(format({ agr: { range: null, error: -2.6 } }).texts).toEqual(['----- FT', 'VEL -3'])
    expect(format({ agr: null })).toMatchObject({ legends: [[8, 'SIL', true], [10, 'UNDES', true], [6, 'AGR', true]], texts: [] })
    expect(lift('ddi_rdr')).toMatch(/^function ddi_rdr\(x\)\{\n\tif\(surfaced\(\)\) return ddi_surface\(x\);\n/)
    const pressed = mapped(`nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt" };
      const p=RADAR.picture; return [map_press(6), p.mode, map_press(7), p.width, map_press(4), p.scale, map_press(3), map_press(8), RADAR.sil, map_press(10), nav.designation];`)
    expect(pressed).toEqual([false, 'map', false, 0, false, 20, false, true, true, true, null]) // the mode button does nothing; SIL and UNDES still work
  })

  it("puts AGR's range in the HUD's data block for the designated target, and the computed range otherwise", () => {
    const steered = (agr: Agr | null, kind = 'tgt') =>
      (new Function('agr', `const mc=()=>({ one:true }), nav={ designation:{}, steer:"", current:0 }, nav_sense=()=>0;
        const navigate={ goal:()=>({ kind:"${kind}" }), leg:()=>({ bearing:1, range:9000 }), place:()=>({}), label:()=>"W1" };
        ${lift('hud_steer')}
return hud_steer();`)(agr) as { range: number }).range
    expect(steered({ range: 6000, error: 0 })).toBe(6000)
    expect([steered(null), steered({ range: null, error: 0 }), steered({ range: 6000, error: 0 }, 'wypt')]).toEqual([9000, 9000, 9000])
    expect(source).toContain('if((master==="nav"||surfaced())&&rej<2&&!limited){ const steer=hud_steer();')
    expect(source).toContain('if(steer&&steer.range!=null&&(master==="nav"||steer.target)) hctx.fillText(') // in A/G the target's alone
  })

  it('records the ground modes in the flight recording', () => {
    expect(source).toContain('radar:RADAR.silent()?"sil":RADAR.surface?(agr_commanded()?"agr":RADAR.picture.mode):(RADAR.stt!=null?"stt":RADAR.mode),')
  })
})

// The ground picture in the engine (#24): MAP and SEA on the A/G format, designating on them, and the ship tracked.
describe('the ground picture in A/G', () => {
  it('works in the chart, where the map lies: the jet in it, its height over the sea, and its heading off its nose', () => {
    expect(mapped('return map_own();')).toEqual({ x: -1000, y: 3000, z: 0, heading: 0 })
    expect((mapped('ownship.fwd={ x:1, y:0.2, z:0 }; return map_own();') as { heading: number }).heading).toBeCloseTo(Math.PI / 2, 9)
    expect(mapped('return [map_area(5000,-5000), map_area(4200,-5000), map_area(0,0)];')).toEqual(['land', 'smooth', 'sea'])
  })

  it('sees the map\'s buildings and masts where they stand, gathered again as the airfield lays more, and the ship where she is', () => {
    const r = mapped(`const a=map_reflectors(), b=map_reflectors(); obstacles.posts.push({ x:0, z:0, y1:9 }); const c=map_reflectors(); CARRIER.x=-8000;
      return [a, a[0]===b[0], c.length, map_reflectors().at(-1)];`) as [unknown[], boolean, number, unknown]
    expect(r[0]).toEqual([
      { id: 'building0', x: 5000, y: 25, z: -5000, kind: 'building' },
      { id: 'post0', x: 5500, y: 40, z: -5500, kind: 'post' },
      { id: 'ship', x: -10000, y: 20, z: -9000, kind: 'ship' },
    ])
    expect(r.slice(1)).toEqual([true, 4, { id: 'ship', x: -9000, y: 20, z: -9000, kind: 'ship' }])
  })

  it('designates the point under the cursor in MAP, laid on the position the suite keeps, at the land\'s height or the sea\'s', () => {
    expect(mapped('map_cursor.along=6000; map_designate(); return [nav.designation, nav.auto, ddi_dirty];'))
      .toEqual([{ x: 300, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' }, false, true])
    expect(mapped('map_cursor.across=6000; map_cursor.along=5000; map_designate(); const d=nav.designation; return { ...d, x:Math.round(d.x*1e6)/1e6, z:Math.round(d.z*1e6)/1e6 };'), 'on the island, 5 m up')
      .toEqual({ x: 6300, z: -5000, elevation: 5, stage: 'tgt', sensor: 'radar' })
    const cue = mapped('map_cursor.across=6000; map_cursor.along=5000; map_designate(); return map_cue(map_own());') as { azimuth: number; range: number }
    expect(cue.azimuth).toBeCloseTo(Math.atan2(6000, 5000), 9)
    expect(cue.range).toBeCloseTo(Math.hypot(6000, 5000), 6)
    expect(mapped('return map_cue(map_own());')).toBeNull()
  })

  it('tracks a ship whose SEA brick is under the cursor, the target on her; elsewhere a point; and nothing silent or under AGR', () => {
    const sea = (cursor: number, extra = '') => mapped(`const p=RADAR.picture; p.mode="sea"; p.bricks=[{ id:"ship", azimuth:0, range:6000, at:0, x:-1000, z:-6000 }];
      map_cursor.along=${cursor}; ${extra} map_designate(); return [nav.designation, p.track&&p.track.id];`)
    expect(sea(6100)).toEqual([{ x: 300, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' }, 'ship'])
    expect(sea(15000)).toEqual([{ x: 300, z: -15000, elevation: 0, stage: 'tgt', sensor: 'radar' }, null])
    expect(sea(15000, 'p.track={ id:"ship", x:-1000, z:-6000, at:0 };'), 'a point designated frees a ship tracked').toEqual([{ x: 300, z: -15000, elevation: 0, stage: 'tgt', sensor: 'radar' }, null])
    expect(sea(6100, 'RADAR.sil=true;')).toEqual([null, null])
    expect(sea(6100, 'nav.designation={ x:1, z:2, elevation:0, stage:"tgt" };')).toEqual([{ x: 1, z: 2, elevation: 0, stage: 'tgt' }, null])
  })

  it('sweeps the picture while it maps, carries a tracked ship\'s target with her, and frees her from a target it did not make', () => {
    const stepped = (extra: string) => mapped(`const p=RADAR.picture; p.mode="sea"; p.track={ id:"ship", x:-10000, z:-9000, at:0 };
      nav.designation={ x:-8700, z:-9000, elevation:0, stage:"tgt", sensor:"radar" }; ${extra}
      CARRIER.x=-8000; map_step(0.1); return [p.time, p.track&&p.track.x, nav.designation, p.scale];`) as [number, number | null, unknown, number]
    expect(stepped(''), 'the scale stepped in to the ship, 6.5 nm off').toEqual([0.1, -9000, { x: -7700, z: -9000, elevation: 0, stage: 'tgt', sensor: 'radar' }, 10])
    expect(stepped('nav.designation.sensor=undefined;'), 'a target it did not make: AGR, no sweep').toEqual([0, null, { x: -8700, z: -9000, elevation: 0, stage: 'tgt', sensor: undefined }, 20])
    expect(stepped('nav.designation=null;')).toEqual([0.1, null, null, 20])
    expect(stepped('RADAR.sil=true;'), 'silent, it maps nothing').toEqual([0, -10000, { x: -8700, z: -9000, elevation: 0, stage: 'tgt', sensor: 'radar' }, 20])
  })

  it('keeps a designated target between 45% and 93% of the range scale (the DCS guide)', () => {
    const scaled = (range: number, scale: number) => mapped(`RADAR.picture.scale=${scale}; nav.designation={ x:300, z:-${range}*NM, elevation:0, stage:"tgt", sensor:"radar" };
      map_scale(map_own()); return RADAR.picture.scale;`)
    expect([scaled(19, 20), scaled(18, 20), scaled(3, 20), scaled(3, 10), scaled(4.7, 10)]).toEqual([40, 20, 10, 5, 10])
  })

  it('steps MAP and SEA, the sector and the range scale on its pushbuttons, the arrows gone with a target designated', () => {
    expect(mapped(`const p=RADAR.picture, seen=[];
      seen.push(map_press(6), p.mode); seen.push(map_press(6), p.mode); seen.push(map_press(7), p.width); seen.push(map_press(4), p.scale); seen.push(map_press(3), p.scale);
      seen.push(map_press(10)); seen.push(map_press(9)); return seen;`)).toEqual([true, 'sea', true, 'map', true, 1, true, 40, true, 20, false, false])
    expect(mapped(`const p=RADAR.picture; nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt", sensor:"radar" }; p.track={ id:"ship", x:0, z:0, at:0 };
      return [map_press(4), map_press(3), p.scale, map_press(6), p.mode, map_press(10), nav.designation, p.track];`)).toEqual([false, false, 20, true, 'sea', true, null, null])
    expect(lift('rdr_press')).toMatch(/^function rdr_press\(pb\)\{\n\tif\(surfaced\(\)\) return map_press\(pb\);/)
  })

  it('puts the cursor where the PPI is clicked, slews it with the TDC, and designates with the TDC pressed', () => {
    expect(mapped('rdr_point(256+90,430-180); return map_cursor;')).toEqual({ across: 9260, along: 18520 })
    expect(mapped('map_cursor.across=0; map_cursor.along=5000; map_slew(1,-1,0.1); const a={ ...map_cursor }; map_slew(1,-1,5); return [a,map_cursor];'))
      .toEqual([{ across: 1852, along: 3148 }, { across: 18520, along: 0 }])
    expect(mapped('master="nav"; const radar_cursor={ azimuth:9, range:9 }, rdr_azimuth=()=>0.1; rdr_point(256,250); return [map_cursor, radar_cursor.azimuth];'), 'A/A keeps its own')
      .toEqual([{ across: 0, along: 10 * NM }, 0.1])
    expect(lift('tdc_designate')).toMatch(/^function tdc_designate\(\)\{\n\tif\(surfaced\(\)\)\{ map_designate\(\); return; \}/)
    expect(lift('tdc_slew')).toContain('\n\tif(!(x||y)||!tdc_radar()) return;\n\tif(surfaced()){ map_slew(x,y,dt); return; }\n')
    expect(lift('rdr_face')).toContain('rdr_point(lx,ly); tdc_designate(); return true; }')
    expect(source).toContain('\tif(lx<60||lx>452||ly<54||ly>446) return;\n\trdr_point(lx,ly); },{ signal });') // the pointer over the full-screen format
  })

  it('drops the target and any ship tracked with the undesignate switch in A/G', () => {
    const undesignated = (master: string) => new Function('Radar', 'geometry', 'pick', 'NM', `${MAP_WORLD}
      ${MAP_FUNCTIONS.map(lift).join('\n')}
      master="${master}"; let calls=0; const radar_undesignate=()=>{ calls++; return false; }, radar_events=[], sim_time=0;
      ${lift('undesignate_press')}
      nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt", sensor:"radar" }; RADAR.picture.track={ id:"ship", x:0, z:0, at:0 };
      undesignate_press(); return [nav.designation, RADAR.picture.track, calls];`)(Radar, geometry, pick, NM)
    expect(undesignated('ag')).toEqual([null, null, 0])
    expect(undesignated('gun'), 'outside A/G and NAV the switch is the radar\'s').toEqual([{ x: 0, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' }, { id: 'ship', x: 0, z: 0, at: 0 }, 1])
  })

  it('draws MAP\'s picture in a PPI sector with its legends, the arrows gone with a target designated, and the radar\'s target as its cue', () => {
    const map = format({})
    expect(map.legends).toEqual([[8, 'SIL', true], [10, 'UNDES'], [6, 'MAP', true], [7, '120°', true], [4, '↑', true], [3, '↓', true]])
    expect(map.texts).toEqual(['20'])
    expect(map.fills).toEqual([])
    const designated = format({ body: 'nav.designation={ x:300, z:-10*NM, elevation:0, stage:"tgt", sensor:"radar" }; RADAR.picture.cells[32*MAP_ROWS+40]=5;' })
    expect(designated.legends).toEqual([[8, 'SIL', true], [10, 'UNDES', true], [6, 'MAP', true], [7, '120°', true]])
    expect(designated.arcs).toContainEqual([256, 250, 7]) // the cue: 10 nm dead ahead on the 20 nm scale, halfway up
    expect(designated.fills).toEqual(['rgba(57,224,122,' + 5 / 7 + ')'])
    expect(format({ body: 'nav.designation={ x:300, z:-10*NM, elevation:0, stage:"oap" };' }).arcs.filter((a) => a[2] === 7), 'an offset aimpoint waiting for its offset is no target').toEqual([])
  })

  it('draws SEA\'s ships as bricks, the tracked one ringed, and SIL over a silent picture', () => {
    const sea = format({ body: 'const p=RADAR.picture; p.mode="sea"; p.bricks=[{ id:"ship", azimuth:0, range:10*NM, at:0, x:-1000, z:-10*NM }]; p.track={ id:"ship", x:-1000, z:-10*NM, at:0 }; RADAR.sil=true;' })
    expect(sea.legends.slice(2, 4)).toEqual([[6, 'SEA', true], [7, '120°', true]])
    expect(sea.arcs).toContainEqual([256, 250, 12])
    expect(sea.texts).toEqual(['20', 'SIL'])
  })

  it('starts each new flight at MAP, its widest sector and 20 nm, the cursor halfway up', () => {
    const fresh = new Function('RadarPicture', 'NM', `const RADAR={ picture:{ mode:"sea" } }, map_cursor={ across:500, along:1 }; let master="nav";
      const merge_joust=()=>false, bvr_start=()=>false, rdr_reset=()=>{};
      ${lift('default_radar')}
      default_radar(); return [RADAR.picture.mode, RADAR.picture.width, RADAR.picture.scale, map_cursor];`)(Picture, NM)
    expect(fresh).toEqual(['map', 0, 20, { across: 0, along: 10 * NM }])
  })
})
