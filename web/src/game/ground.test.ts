// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CREDIT, credit, recent } from './fate'
import { develop } from '../lib/developer'
import { hold } from '../lib/held'
import { available } from './ground'
import { MISSILES } from './missiles'
import { ranging, geometry, pick, Picture, Radar, COLUMNS, ROWS, LEVELS, NM, EXPANDS } from './radar'

describe('available', () => {
  afterEach(() => {
    develop(false)
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
    hold(false)
  })

  it('stays shut in a copy without the weapons, whatever the setting', () => {
    vi.stubEnv('DEV', false)
    develop(true)
    hold(false)
    expect(available()).toBe(false)
    hold(true)
    expect(available()).toBe(true)
  })

  it('opens air-to-ground with Development features on alone', () => {
    expect(available()).toBe(false)
    develop(true)
    expect(available()).toBe(true)
    develop(false)
    expect(available()).toBe(false)
  })

  it('takes nothing but true for the setting, and nothing from the address', () => {
    vi.stubGlobal('window', { location: { search: '?developer=1' } })
    for (const setting of [undefined, null, 0, 1, '1', 'true', {}]) {
      develop(setting)
      expect(available(), String(setting)).toBe(false)
    }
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
// (-1 the pilot's jet, 0 the bandit). Free flight's drones, the other jets a
// burst can reach, are drones-engine.test.ts's.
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
     const cheat=()=>false, audio_hit=()=>{}, hit_sparks=()=>{ sparks++; }, battle_aim=(jet)=>jet, MULTIPLAYER=false, playback=null, TANKER_HULK=29, jets_other=()=>[bandit];
     const battle_blast=(target,burst,aim,identity,tick,klass,closing)=>{ blasts.push({ target, identity, klass, closing }); return verdicts[target]; };
     const crash_ownship=(why,killer)=>crashes.push([why,killer]), bandit_destroy=(why)=>destroyed.push(why), flight_parked_burst=()=>{};
     ${['hulk_of', 'foes', 'jet_sparks', 'jet_destroy', 'splash'].map(lift).join('\n')}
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
    expect(own.destroyed).toEqual(['verdict']) // the pilot's kill, as bandit_destroy's rule decides it
    const theirs = splashing(true, { [-1]: killed, 0: spared })('neither', 1)
    expect(theirs.crashes).toEqual([['missile', 'BANDIT']])
  })
})

describe("the bandit's own weapon", () => {
  const harm = new Function(
    'CREDIT',
    'credit',
    'recent',
    `let own_kills=0, crash_t=0, traded=false;
     const ship_called=()=>'HMS', BATTLE={ explode:1 }, cfg={ callsign:'CHRIS' }, destroyed=[], BANDIT='BANDIT', sim_time=30, feed=()=>{}, opponent=()=>'', notice=()=>{}, translate=(t)=>t;
     const bandit={ harm:{} };
     const bandit_destroy=(why)=>destroyed.push(why);
     ${lift('bandit_decide')}
     ${lift('bandit_harm')}
     return (set) => { const battle=new Array(65).fill(0); battle[60]=-1; battle[64]=-1; for(const [k,v] of Object.entries(set)) battle[k]=v;
       bandit.fate=undefined; bandit.decided=undefined; destroyed.length=0; own_kills=0; bandit_harm(battle); return { fate:bandit.fate, killer:bandit.killer, destroyed:[...destroyed], own_kills }; };`
  )(CREDIT, credit, recent) as (set: Record<number, number>) => { fate?: string; killer?: string; destroyed: string[]; own_kills: number }

  it('is no kill of the pilot when its fire ends it', () => {
    expect(harm({ 10: 1, 64: 3 })).toMatchObject({ destroyed: ['self'] })
    expect(harm({ 10: 1, 60: 3 })).toMatchObject({ destroyed: ['fire'] })
    expect(harm({ 10: 1, 64: CREDIT })).toMatchObject({ destroyed: ['fire'] }) // the minute is up, as the server's credit reads it
  })

  it('names nobody when it kills its own pilot, and the pilot when his weapon did, his kill counted at once (#575)', () => {
    expect(harm({ 9: 1, 64: 3 })).toMatchObject({ fate: 'self', killer: '', own_kills: 0 })
    expect(harm({ 9: 1, 60: 3 })).toMatchObject({ fate: 'pilot', killer: 'CHRIS', own_kills: 1, destroyed: [] }) // the airframe coasts on
  })
})

// The bandit's end is the pilot's kill by one rule (#577), the server's die()
// and credit(): its own weapon's doing when that hurt it last inside the
// minute, whatever ended it; his when he hurt it inside the minute; nobody's
// when nobody did, the surface included.
describe("the bandit's end", () => {
  const end = (why: string, harm: { damaged?: number; self?: number }, fate?: string) =>
    new Function(
      'CREDIT',
      'credit',
      'recent',
      `let own_kills=0, crash_t=0, traded=false, has_enemy=true;
       const ship_called=()=>'HMS', cfg={ callsign:'CHRIS' }, BANDIT='BANDIT', sim_time=30, lines=[], notices=[];
       const feed=(f,killer,victim)=>lines.push([f,killer,victim]), opponent=(f)=>f, notice=(n)=>notices.push(n), translate=(t)=>t;
       const explosion_at=()=>{}, flight_debris_lay=()=>{}, audio_remote_drop=()=>{};
       const bandit={ harm:${JSON.stringify({ damaged: -1, self: -1, ...harm })}, pos:{ x:0, y:0, z:0 }, group:{ visible:true }, fate:${JSON.stringify(fate)} };
       ${lift('bandit_decide')}
       ${lift('bandit_destroy')}
       bandit_destroy(${JSON.stringify(why)});
       return { fate:bandit.fate, killer:bandit.killer, own_kills, notices };`
    )(CREDIT, credit, recent) as { fate: string; killer: string; own_kills: number; notices: string[] }

  it('is his kill when he hurt it inside the minute, the surface included', () => {
    expect(end('sea', { damaged: 12 })).toEqual({ fate: 'sea', killer: 'CHRIS', own_kills: 1, notices: ['KILL'] })
    expect(end('verdict', {})).toMatchObject({ fate: 'verdict', own_kills: 1 })
  })

  it('is nobody\'s when he never hurt it, or not for a minute: an undamaged bandit meeting the sea', () => {
    expect(end('sea', {})).toEqual({ fate: 'sea', killer: '', own_kills: 0, notices: [] })
    expect(end('ground', { damaged: CREDIT })).toMatchObject({ own_kills: 0 })
  })

  it('is its own weapon\'s when that hurt it last, its pilot killed or the surface meeting it', () => {
    expect(end('sea', { self: 5 })).toEqual({ fate: 'self', killer: '', own_kills: 0, notices: [] })
    expect(end('sea', { self: 5 }, 'self')).toMatchObject({ fate: 'self', own_kills: 0 })
    expect(end('verdict', { self: 5 })).toMatchObject({ fate: 'verdict', own_kills: 1 }) // the pilot's weapon judged killing it
    expect(end('midair', { self: 5 })).toMatchObject({ fate: 'midair', own_kills: 0 })
  })
})

describe("the pilot's own weapon", () => {
  const dies = new Function(
    'CREDIT',
    'recent',
    `const crashes=[], ownship={}, BANDIT='BANDIT', crash_t=0, notice=()=>{}, translate=(t)=>t, ship_called=(n)=>n===131?'HMS':'';
     let own_shot=-1, own_shooter=131;
     ${lift('own_hunter')}
     let has_enemy=true, pending=false; const bandit_pending=()=>pending;
     const crash_ownship=(why,killer)=>{ crashes.push([why,killer]); };
     return (own_self, exploded, downed, flying=true, left=false, shot=-1) => { crashes.length=0; own_shot=shot; has_enemy=flying; pending=left; (()=>{ ${lines('const mine=own_self', 'if(downed&&crash_t<=0)')} })(); return crashes[0]; };`
  )(CREDIT, recent) as (own_self: number, exploded: boolean, downed: boolean, flying?: boolean, left?: boolean, shot?: number) => string[]

  it('names the ship whose guns hurt him last inside the minute, and the bandit after it', () => {
    expect(dies(-1, false, true, true, false, 5)).toEqual(['pilot', 'HMS'])
    expect(dies(-1, true, false, false, false, 5)).toEqual(['fire', 'HMS'])
    expect(dies(-1, false, true, true, false, 61)).toEqual(['pilot', 'BANDIT'])
  })

  it("names the bandit his killer when it fell first and what it left downed him, the mutual kill's death (#576)", () => {
    expect(dies(-1, true, false, false, true)).toEqual(['fire', 'BANDIT'])
    expect(dies(-1, false, true, false, true)).toEqual(['pilot', 'BANDIT'])
    expect(dies(-1, false, true, false, false)).toEqual(['pilot', '']) // nothing of the bandit's left to reach him
  })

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
    for (const line of calls) expect(line, line.trim().slice(0, 80)).toMatch(/,\s?STRIKE[,)]/)
  })

  it('travels in the words the core reads it from', () => {
    const core = readFileSync(fileURLToPath(new URL('../../../../../world/wasm/battle.go', import.meta.url)), 'utf8')
    const flight = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    const body = (text: string, start: string) => text.slice(text.indexOf(start), text.indexOf('\n}\n', text.indexOf(start)))
    const wrote = (name: string) => Number(/b\[(\d+)\] = ground \? 1 : 0/.exec(body(flight, `export function ${name}(`))?.[1])
    expect(wrote('battle_volley')).toBe(Number(/arsenal\[(\d+)\] > 0\.5 \{/.exec(body(core, 'func volley('))?.[1]))
    expect(wrote('battle_fly')).toBe(Number(/ground := arsenal\[(\d+)\] > 0\.5/.exec(body(core, 'func fly('))?.[1]))
    expect(Number(/const progress_output = new Float64Array\((\d+)\)/.exec(flight)?.[1])).toBe(Number(/const progress_words = (\d+)/.exec(core)?.[1]))
  })
})

describe("single player's warheads", () => {
  it('carry the classes the server gives them', () => {
    const blast = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/battle/blast.go', import.meta.url)), 'utf8')
    const server = (name: string) => Number(new RegExp(`\\n\\t${name}\\s*=\\s*([0-9.]+)`).exec(blast)?.[1])
    expect(MISSILES['9m'].warhead).toBe(server('Heater'))
    expect(MISSILES['120c'].warhead).toBe(server('Radar'))
    for (const [name, each] of Object.entries(MISSILES)) expect(each.warhead, name).toBeGreaterThan(0)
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
  const obstacles={ buildings:[{ pts:[[4900,-5100],[5100,-5100],[5100,-4900],[4900,-4900]], minx:4900, maxx:5100, minz:-5100, maxz:-4900, topY:25 }], posts:[{ x:5500, z:-5500, y1:40 }] };
  const CARRIER={ x:-9000, z:-9000, deckY:20 }, SHIP={ key:"ford", length:332.6, beam:78 }, hand={ was:null, way:{ x:0, z:0 } }, ships_each=(f)=>f(hand), ship_batteries=new Map(), MULTIPLAYER=false, map_cursor={ across:0, along:10*NM };
  let CARRIER_YD=Math.PI/2, sim_time=0, jets=[];   // the ship's bow to the north
  const contacts=()=>jets, ground_height=(x,z)=>land_height(x-1000,z);
  const radar_geometry=geometry, radar_pick=pick, MAP_EXPANDS=${JSON.stringify(EXPANDS)};
  ${['let _reflectors=', 'const map_terrain=', 'const DECKED='].map((line) => new RegExp(`\\n${line}[^\\n]*\\n`).exec(source)![0]).join('')}`
const MAP_FUNCTIONS = ['surfaced', 'agr_commanded', 'map_own', 'map_area', 'map_height', 'map_reflectors', 'ship_hides', 'ship_signal', 'ship_quarry', 'map_hull', 'map_way', 'map_fix', 'map_cue', 'map_target', 'map_scale', 'map_step', 'map_state', 'map_expanded', 'map_view', 'map_screen', 'map_ground', 'map_aim', 'map_designate', 'map_acquire', 'map_undesignate', 'map_press', 'map_centre', 'map_slew', 'rdr_point']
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
    ${[...MAP_FUNCTIONS, 'ddi_surface', 'map_cells', 'map_patch', 'map_frame'].map(lift).join('\n')}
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
       const SURFACE=o.surface??true; let master="ag";
       ${lift('surfaced')}
       ${lift('agr_commanded')}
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

  it("ranges nothing for a target the radar designated on its own picture, which it goes on mapping", () => {
    expect(commanded({ designation: { x: 0, z: -5196, elevation: 0, stage: 'tgt', sensor: 'radar' } }), 'MAP or SEA: AGR is not commanded, so the HUD takes the computed range').toBeNull()
    expect(commanded({ designation: { x: 0, z: -5196, elevation: 0, stage: 'tgt', sensor: 'hud' } })!.range, 'CONTROL: the HUD\'s designation is ranged').toBeCloseTo(6000, 0)
  })

  it('leaves the sensor control switch to the ground: forward is no ACM condition', () => {
    const forward = (gate: boolean) =>
      new Function(`let master="ag", castle=null, glance=0, ddi_dirty=false, designator="left", hud_priority=false;
        const SURFACE=${gate}, RADAR={ auto:false, acm:"wacq" }, hmd={ priority:false };
        const helmet={ slaving:()=>false, ready:()=>true, exit:()=>{} }, mc=()=>({}), aacq=()=>{}, ddi_state={ left:{ page:"rdr" } };
        ${lift('surfaced')}
${lift('tdc_flir')}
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
    expect([commanded('{ stage:"tgt", sensor:"radar" }'), commanded('{ stage:"tgt", sensor:"pod" }'), commanded('{ stage:"oap" }'), commanded('null')]).toEqual([false, false, false, false]) // the targeting pod ranges its own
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

  it('records the ground modes in the flight recording: a track\'s, an EXP\'s, an interleave, or the mode', () => {
    expect(source).toContain('radar:RADAR.silent()?"sil":RADAR.surface?(agr_commanded()?"agr":map_state()):(RADAR.stt!=null?"stt":RADAR.mode),')
    expect(mapped(`const p=RADAR.picture, seen=[map_state()];
      p.mode="gmt"; seen.push(map_state()); p.interleaved=true; seen.push(map_state()); p.track={ id:1, kind:"gmtt" }; seen.push(map_state());
      p.mode="sea"; p.track={ id:"ship", kind:"sea" }; seen.push(map_state()); p.track=null; p.interleaved=false; seen.push(map_state());
      p.mode="ta"; seen.push(map_state()); p.mode="map"; p.expanded=3; seen.push(map_state()); p.track={ id:null, kind:"ftt" }; seen.push(map_state()); return seen;`))
      .toEqual(['map', 'gmt', 'gmt/map', 'gmtt', 'sea/map', 'sea', 'ta', 'exp3', 'ftt'])
  })
})

// The ground picture in the engine (#24): MAP and SEA on the A/G format, designating on them, and the ship tracked.
describe('the ground picture in A/G', () => {
  it('works in the chart, where the map lies: the jet in it, its height over the sea, and its heading off its nose', () => {
    expect(mapped('return map_own();')).toEqual({ x: -1000, y: 3000, z: 0, heading: 0 })
    expect((mapped('ownship.fwd={ x:1, y:0.2, z:0 }; return map_own();') as { heading: number }).heading).toBeCloseTo(Math.PI / 2, 9)
    expect(mapped('return [map_area(5000,-5000), map_area(4200,-5000), map_area(0,0)];')).toEqual(['land', 'smooth', 'sea'])
  })

  it('sees the map\'s buildings, with their footprints, and masts where they stand, gathered again as the airfield lays more, and the ship where she is, her deck\'s outline and her way', () => {
    const r = mapped(`const a=map_reflectors(), b=map_reflectors(); obstacles.posts.push({ x:0, z:0, y1:9 }); const c=map_reflectors(); CARRIER.x=-8990; sim_time=0.5;
      return [a, a[0]===b[0], c.length, map_reflectors().at(-1)];`) as [{ outline?: number[][] }[], boolean, number, { outline: number[][] }]
    expect(r[0].map(({ outline: _, ...rest }) => rest)).toEqual([
      { id: 'building0', x: 5000, y: 25, z: -5000, kind: 'building' },
      { id: 'post0', x: 5500, y: 40, z: -5500, kind: 'post' },
      { id: 'ship:ford', x: -10000, y: 20, z: -9000, kind: 'ship', vx: 0, vz: 0, hides: 0 },
    ])
    expect(r[0][0].outline).toEqual([[4900, -5100], [5100, -5100], [5100, -4900], [4900, -4900]])
    expect(r[0][1].outline).toBeUndefined()
    expect(r[0][2].outline!.map(([x, z]) => [Math.round(x), Math.round(z)]), 'her deck, the bow north').toEqual([[-10000, -9166], [-9961, -9106], [-9961, -8834], [-10039, -8834], [-10039, -9106]])
    expect(r.slice(1, 3)).toEqual([true, 4])
    expect(r[3]).toMatchObject({ id: 'ship:ford', x: -9990, z: -9000, vx: 20, vz: 0 }) // 10 m east in half a second
  })

  it('sees a ship as high as her deck stands over the sea, however far that lies under the chart\'s plane', () => {
    const far = 'theatre.frame.altitude=(p)=>p.y+749; ownship.pos.y=2251; CARRIER.deckY=-729;' // the sea as it lies 98 km out
    expect(mapped(`${far} return map_reflectors().at(-1).y;`)).toBe(20)
    expect(mapped(`${far} RADAR.picture.mode="sea"; for(let i=0;i<200;i++) map_step(0.1); return RADAR.picture.bricks.map((b)=>b.id);`)).toEqual(['ship:ford'])
  })

  it('sees a ship past her jamming of the pilot\'s jet only from as near as she is told to hide, and one that jams another as ever', () => {
    const hides = (jammed: string) => mapped(`hand.number=1; ship_batteries.set(1,{ radar:{ time:0, searching:true, followed:[], jammed:${jammed}, hides:12700 } }); return map_reflectors().at(-1).hides;`)
    expect([hides('[0]'), hides('[1]'), hides('[]'), mapped('return map_reflectors().at(-1).hides;')]).toEqual([12700, 0, 0, 0])
  })

  it('sees a jet on the ground or a deck, with its way over the ground, and none in the air or over the sea', () => {
    const jets = mapped(`jets=[{ id:7, x:6000, y:6, z:-5000, vx:3, vy:0, vz:-4 }, { id:8, x:6000, y:500, z:-5000, vx:0, vy:0, vz:0 }, { id:9, x:-5000, y:1, z:0, vx:0, vy:0, vz:0 },
      { id:10, x:5800, y:12, z:-5800, vx:0, vy:0, vz:0 }]; return [map_reflectors().filter((r)=>r.kind==="jet"), DECKED];`)
    expect(jets, 'the one 1 m over the island; not 495 m over it, over the sea, or 7 m over it').toEqual([[{ id: 7, x: 5000, y: 8, z: -5000, kind: 'jet', vx: 3, vz: -4 }], 6])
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
    expect(sea(15000, 'p.track={ id:"ship", kind:"sea", x:-1000, z:-6000, vx:0, vz:0, at:0 };'), 'a point designated frees a ship tracked').toEqual([{ x: 300, z: -15000, elevation: 0, stage: 'tgt', sensor: 'radar' }, null])
    expect(sea(6100, 'RADAR.sil=true;')).toEqual([null, null])
    expect(sea(6100, 'nav.designation={ x:1, z:2, elevation:0, stage:"tgt" };')).toEqual([{ x: 1, z: 2, elevation: 0, stage: 'tgt' }, null])
  })

  it('sweeps the picture while it maps, carries a tracked ship\'s target with her, and frees her from a target it did not make', () => {
    const stepped = (extra: string) => mapped(`const p=RADAR.picture; p.mode="sea"; p.track={ id:"ship:ford", kind:"sea", x:-10000, z:-9000, vx:0, vz:0, at:0 };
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

  it('steps MAP, GMT, SEA and TA, the sector and the range scale on its pushbuttons, the arrows gone with a target designated', () => {
    expect(mapped(`const p=RADAR.picture, seen=[];
      for(let i=0;i<4;i++) seen.push(map_press(6), p.mode);
      seen.push(map_press(7), p.width); seen.push(map_press(4), p.scale); seen.push(map_press(3), p.scale);
      seen.push(map_press(10)); seen.push(map_press(9)); seen.push(map_press(2)); return seen;`), 'back in MAP at TA\'s 10 nm').toEqual([true, 'gmt', true, 'sea', true, 'ta', true, 'map', true, 1, true, 20, true, 10, false, false, false])
    expect(mapped(`const p=RADAR.picture; nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt", sensor:"radar" }; p.track={ id:null, kind:"ftt", x:0, z:0, vx:0, vz:0, at:0 };
      return [map_press(4), map_press(3), p.scale, map_press(6), p.mode, p.track, map_press(10), nav.designation];`)).toEqual([false, false, 20, true, 'gmt', null, true, null])
    expect(lift('rdr_press')).toMatch(/^function rdr_press\(pb\)\{\n\tif\(surfaced\(\)\) return map_press\(pb\);/)
  })

  it('interleaves GMT and SEA with MAP on INTL, and in TA transmits, its SIL gone', () => {
    expect(mapped(`const p=RADAR.picture, seen=[map_press(9)]; map_press(6); seen.push(map_press(9), p.interleaved); map_press(6); seen.push(p.interleaved, map_press(9), p.interleaved);
      map_press(8); seen.push(RADAR.sil); map_press(6); seen.push(p.mode, RADAR.sil, map_press(8), RADAR.sil, map_press(9)); return seen;`))
      .toEqual([false, true, true, false, true, true, true, 'ta', false, false, false, false])
  })

  it('selects an EXP from MAP, on the target designated or waiting to be placed with the TDC, FAST in one, and no sector or range arrows; the cursor to the middle of each new picture', () => {
    const expanded = (body: string) => mapped(`const p=RADAR.picture; ${body}`)
    expect(expanded('map_cursor.across=500; const seen=[map_press(11), p.expanded, p.patch, map_expanded(), { ...map_cursor }]; return seen;'), 'waiting to be placed over MAP')
      .toEqual([true, 1, null, false, { across: 500, along: 10 * NM }])
    expect(expanded('map_press(13); map_cursor.across=1000; map_cursor.along=12000; map_designate(); return [p.patch, nav.designation, { ...map_cursor }, map_expanded()];'), 'placed where the TDC is pressed')
      .toEqual([{ x: 0, z: -12000 }, null, { across: 0, along: 0 }, true])
    const target = expanded('nav.designation={ x:6300, z:-5000, elevation:5, stage:"tgt", sensor:"radar" }; map_cursor.across=700; return [map_press(12), p.expanded, p.patch, map_cursor];') as [boolean, number, { x: number; z: number }, object]
    expect(target.slice(0, 2)).toEqual([true, 2])
    expect([target[2].x, target[2].z].map(Math.round), 'on the target').toEqual([5000, -5000])
    expect(target[3], 'the cursor in its middle').toEqual({ across: 0, along: 0 })
    expect(expanded(`p.expand(2,{ x:-1000, z:-9000 }); const seen=[map_press(7), p.width, map_press(4), map_press(3), p.scale, map_press(2), p.fast, map_press(2), p.fast];
      seen.push(map_press(12), p.expanded, { ...map_cursor }); return seen;`), 'out of EXP2 with its own button again, the cursor halfway up the PPI')
      .toEqual([false, 0, false, false, 20, true, true, true, false, true, 0, { across: 0, along: 10 * NM }])
    expect(expanded('p.mode="gmt"; return [map_press(11), map_press(2), p.expanded];'), 'not in GMT').toEqual([false, false, 0])
  })

  it('lays an EXP\'s frame on the format up its line from the jet, held for as long as it is shown, and puts the cursor on the ground there', () => {
    const viewed = mapped(`const p=RADAR.picture; p.expanded=2; p.window={ x:-1000, z:0, bearing:Math.PI/2, half:0.1, near:9000, far:11000 };
      const v=map_view(map_own()); ownship.fwd={ x:0.6, y:0, z:-0.8 }; const turned=map_view(map_own());
      return [v, turned, map_screen(v,-1000+10000,0), map_screen(v,-1000+10000,-500), map_ground(v,90,-50)];`) as [{ x: number; z: number; up: number; extent: number; foot: boolean }, unknown, number[], number[], { x: number; z: number }]
    const [v, turned, middle, north, ground] = viewed
    const along = (11000 + 9000 * Math.cos(0.1)) / 2
    expect(v.x).toBeCloseTo(-1000 + along, 6)
    expect(v.z).toBeCloseTo(0, 6)
    expect([v.up, v.foot]).toEqual([Math.PI / 2, false])
    expect(v.extent, 'the frame\'s furthest corners across').toBeCloseTo(2 * 11000 * Math.sin(0.1), 6)
    expect(turned, 'whichever way the jet turns').toEqual(v)
    expect(middle[1], 'the point 10 km east, just past the frame\'s middle: up from it').toBeCloseTo(250 - (10000 - along) * (360 / v.extent), 6)
    expect(middle[0]).toBeCloseTo(256, 9)
    expect(north[0], 'north of the line east: left on the format').toBeCloseTo(256 - 500 * (360 / v.extent), 6)
    expect(ground.x).toBeCloseTo(-1000 + along - 50, 6)
    expect(ground.z).toBeCloseTo(90, 6)
    const placed = mapped(`const p=RADAR.picture; p.expanded=3; p.patch={ x:-1000+8000, z:-6000 }; return map_view(map_own());`) as { x: number; z: number; up: number; extent: number }
    const h = EXPANDS[3].half
    expect(placed.up, 'before its first frame, the patch as it would be mapped from here').toBeCloseTo(Math.atan2(8000, 6000), 9)
    expect(placed.extent).toBeCloseTo(Math.max(2 * 10000 * (1 + Math.tan(h)) * Math.sin(h), 10000 * (1 + Math.tan(h)) - 10000 * (1 - Math.tan(h)) * Math.cos(h)), 6)
    expect(mapped('const v=map_view(map_own()); return [v, map_screen(v,-1000,-10*NM).map(Math.round), map_screen(v,-1000+5*NM,0).map(Math.round), map_ground(v,100,200)];'), 'the PPI: the jet at its foot, heading up')
      .toEqual([{ x: -1000, z: 0, up: 0, extent: 20 * NM, foot: true }, [256, 250], [346, 430], { x: -900, z: -200 }])
  })

  it('puts the cursor where an EXP\'s frame is clicked, about its middle, and slews it across the whole frame', () => {
    expect(mapped(`const p=RADAR.picture; p.expanded=2; p.window={ x:-1000, z:0, bearing:0, half:0.1, near:9000, far:11000 }; const e=map_view(map_own()).extent;
      rdr_point(256+36,250-72); const a={ ...map_cursor }; map_cursor.across=0; map_cursor.along=0; map_slew(0,-1,5);
      return [a.across/e, a.along/e, map_cursor.along/e].map((v)=>Math.round(v*1e6)/1e6);`)).toEqual([0.1, 0.2, -0.5])
  })

  it('keeps an EXP on a target centred on it while the radar maps', () => {
    expect(mapped(`const p=RADAR.picture; p.expand(1,{ x:0, z:-9000 }); nav.designation={ x:300, z:-10000, elevation:0, stage:"tgt", sensor:"radar" }; map_step(0.1); return p.patch;`))
      .toEqual({ x: -1000, z: -10000 })
  })

  it('tracks with the sensor control switch toward the radar\'s format what the cursor stands on: a mover\'s brick in GMT, a point in MAP; again it breaks the track, the target kept', () => {
    const acquired = (body: string) => mapped(`const p=RADAR.picture; ${body}`)
    expect(acquired('map_cursor.along=6000; return [map_acquire(), p.track, nav.designation];')).toEqual([
      true,
      { id: null, kind: 'ftt', x: -1000, z: -6000, vx: 0, vz: 0, at: 0 },
      { x: 300, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' },
    ])
    expect(acquired(`p.mode="gmt"; p.bricks=[{ id:7, azimuth:0, range:6000, at:0, x:-1000, z:-6000, vx:0, vz:5 }]; map_cursor.along=6100;
      return [map_acquire(), p.track, nav.designation, map_acquire(), p.track, nav.designation];`)).toEqual([
      true,
      { id: 7, kind: 'gmtt', x: -1000, z: -6000, vx: 0, vz: 5, at: 0 },
      { x: 300, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' },
      true,
      null,
      { x: 300, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' },
    ])
    expect(acquired('p.mode="gmt"; map_cursor.along=6000; return [map_acquire(), p.track, nav.designation];'), 'GMT off a brick').toEqual([false, null, null])
    expect(acquired('p.mode="ta"; map_cursor.along=6000; return [map_acquire(), p.track];')).toEqual([false, null])
    expect(acquired('p.expand(1); return [map_acquire(), p.track];'), 'an EXP waiting to be placed').toEqual([false, null])
    expect(acquired('RADAR.sil=true; return [map_acquire(), p.track];')).toEqual([false, null])
  })

  it('acquires with the sensor control switch toward the radar\'s format holding the TDC in A/G, and otherwise moves the TDC', () => {
    const pressed = (way: string, designator: string, extra = '') =>
      new Function(`let master="ag", castle=null, glance=0, ddi_dirty=false, designator="${designator}", hud_priority=false, acquired=0;
        const SURFACE=true, RADAR={ auto:false, acm:"wacq" }, hmd={ priority:false };
        const helmet={ slaving:()=>false, ready:()=>true, exit:()=>{} }, mc=()=>({}), aacq=()=>{}, map_acquire=()=>{ acquired++; return true; };
        const ddi_state={ left:{ page:"rdr", menu:false }, right:{ page:"sms", menu:false }, center:{ page:"rdr", menu:false } };
        ${extra}
        ${lift('surfaced')}
${lift('tdc_flir')}
${lift('sensor')}
sensor("${way}"); return [acquired, designator];`)() as [number, string]
    expect(pressed('left', 'left')).toEqual([1, 'left'])
    expect(pressed('right', 'left'), 'toward another display: the TDC to it').toEqual([0, 'right'])
    const flir = 'ddi_state.left.page="flir"; const flir_track=()=>{ acquired+=10; };'
    expect([pressed('left', 'left', flir), pressed('left', 'right', flir)], 'toward the FLIR page: what the targeting pod holds, once the TDC is there').toEqual([[10, 'left'], [0, 'left']])
    expect(pressed('right', 'right'), 'the TDC on a format that is not the radar\'s').toEqual([0, 'right'])
    expect(pressed('aft', 'center')).toEqual([1, 'center'])
    expect(pressed('left', 'left', 'ddi_state.left.menu=true;')).toEqual([0, 'left'])
    expect(pressed('left', 'left', 'hud_priority=true;'), 'the TDC at the HUD: back to the display').toEqual([0, 'left'])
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
      master="${master}"; let calls=0; const radar_undesignate=()=>{ calls++; return false; }, radar_events=[];
      ${lift('undesignate_press')}
      nav.designation={ x:0, z:-6000, elevation:0, stage:"tgt", sensor:"radar" }; RADAR.picture.track={ id:7, kind:"gmtt", x:0, z:0, vx:0, vz:5, at:0 };
      undesignate_press(); return [nav.designation, RADAR.picture.track, calls];`)(Radar, geometry, pick, NM)
    expect(undesignated('ag')).toEqual([null, null, 0])
    expect(undesignated('gun'), 'outside A/G and NAV the switch is the radar\'s').toEqual([{ x: 0, z: -6000, elevation: 0, stage: 'tgt', sensor: 'radar' }, { id: 7, kind: 'gmtt', x: 0, z: 0, vx: 0, vz: 5, at: 0 }, 1])
  })

  it('draws MAP\'s picture in a PPI sector with its legends, the arrows gone with a target designated, and the radar\'s target as its cue', () => {
    const map = format({})
    const expands = [[11, 'EXP1', true], [12, 'EXP2', true], [13, 'EXP3', true]]
    expect(map.legends).toEqual([[8, 'SIL', true], [10, 'UNDES'], [6, 'MAP', true], ...expands, [7, '120°', true], [4, '↑', true], [3, '↓', true]])
    expect(map.texts).toEqual(['20'])
    expect(map.fills).toEqual([])
    const designated = format({ body: 'nav.designation={ x:300, z:-10*NM, elevation:0, stage:"tgt", sensor:"radar" }; RADAR.picture.cells[32*MAP_ROWS+40]=5;' })
    expect(designated.legends).toEqual([[8, 'SIL', true], [10, 'UNDES', true], [6, 'MAP', true], ...expands, [7, '120°', true]])
    expect(designated.arcs).toContainEqual([256, 250, 7]) // the cue: 10 nm dead ahead on the 20 nm scale, halfway up
    expect(designated.fills).toEqual(['rgba(57,224,122,' + 5 / 7 + ')'])
    expect(format({ body: 'nav.designation={ x:300, z:-10*NM, elevation:0, stage:"oap" };' }).arcs.filter((a) => a[2] === 7), 'an offset aimpoint waiting for its offset is no target').toEqual([])
  })

  it('draws SEA\'s ships as bricks, the tracked one ringed, and SIL over a silent picture', () => {
    const sea = format({ body: 'const p=RADAR.picture; p.mode="sea"; p.bricks=[{ id:"ship", azimuth:0, range:10*NM, at:0, x:-1000, z:-10*NM }]; p.track={ id:"ship", kind:"sea", x:-1000, z:-10*NM, vx:0, vz:0, at:0 }; RADAR.sil=true;' })
    expect(sea.legends.slice(2, 5)).toEqual([[6, 'SEA', true], [9, 'INTL', true], [7, '120°', true]])
    expect(sea.arcs).toContainEqual([256, 250, 12])
    expect(sea.texts, 'her speed, and no course while she lies still').toEqual(['20', '0 KTS', 'SIL'])
  })

  it('names the mode and the track on the mode button, with a mover\'s speed and course, and in TA no SIL', () => {
    const gmt = format({ body: 'const p=RADAR.picture; p.mode="gmt"; p.interleaved=true; p.track={ id:7, kind:"gmtt", x:-1000, z:-10*NM, vx:-10, vz:0, at:0 };' })
    expect(gmt.legends.slice(0, 4)).toEqual([[8, 'SIL', true], [10, 'UNDES'], [6, 'GMTT', true], [9, 'INTL', true]])
    expect(gmt.texts).toEqual(['20', '19 KTS', '270°'])
    expect(gmt.arcs).toContainEqual([256, 250, 12])
    expect(format({ body: 'RADAR.picture.track={ id:null, kind:"ftt", x:-1000, z:-10*NM, vx:0, vz:0, at:0 };' }).legends[2]).toEqual([6, 'FTT', true])
    const ta = format({ body: 'RADAR.picture.mode="ta"; RADAR.picture.scale=10;' })
    expect(ta.legends).toEqual([[10, 'UNDES'], [6, 'TA', true], [7, '120°', true], [4, '↑', true], [3, '↓', true]])
    expect(ta.texts).toEqual(['10'])
  })

  it('draws an EXP\'s frame filling the format, its ranges at the right, FAST and no sector or arrows; and one waiting to be placed as its frame on the cursor', () => {
    const exp = format({ body: `const p=RADAR.picture; p.expanded=2; p.patch={ x:-1000, z:-10*NM }; p.window={ x:-1000, z:0, bearing:0, half:MAP_EXPANDS[2].half, near:9*NM, far:11*NM };
      p.cells.fill(3); nav.designation={ x:300, z:-10*NM, elevation:0, stage:"tgt", sensor:"radar" };` })
    expect(exp.legends).toEqual([[8, 'SIL', true], [10, 'UNDES', true], [6, 'MAP', true], [11, 'EXP1', true], [12, 'EXP2', true], [13, 'EXP3', true], [2, 'FAST', true]])
    expect(exp.texts).toEqual(['11', '9'])
    expect(exp.fills).toEqual(['rgba(57,224,122,' + 3 / 7 + ')'])
    const h2 = EXPANDS[2].half
    const middle = (11 * NM + 9 * NM * Math.cos(h2)) / 2
    const extent = Math.max(2 * 11 * NM * Math.sin(h2), 11 * NM - 9 * NM * Math.cos(h2)) // the frame's corners across, 4.5 km
    expect(exp.arcs.filter((a) => a[2] === 7), 'the target, 10 nm out, just past the frame\'s middle').toEqual([[256, Math.round(250 - (10 * NM - middle) * (360 / extent)), 7]])
    const waiting = mapped(`const p=RADAR.picture; p.expand(3); const lines=[]; const x={ moveTo:(a,b)=>lines.push([a,b]), lineTo:(a,b)=>lines.push([a,b]), beginPath:()=>{}, closePath:()=>{}, stroke:()=>{} };
      ${lift('map_frame')}
      map_frame(x,map_view(map_own()),map_own(),3,{ x:-1000, z:-10*NM }); return lines;`) as number[][]
    const h = EXPANDS[3].half
    const ys = waiting.map(([, y]) => y)
    expect(waiting).toHaveLength(18)
    expect(Math.max(...ys) - Math.min(...ys), 'as deep as EXP3 maps 10 nm out').toBeCloseTo((2 * 10 * NM * Math.tan(h) * 360) / (20 * NM), 0)
  })

  it('starts each new flight at MAP, its widest sector and 20 nm, the cursor halfway up', () => {
    const fresh = new Function('RadarPicture', 'NM', `const RADAR={ picture:{ mode:"sea" } }, map_cursor={ across:500, along:1 }; let master="nav";
      const merge_joust=()=>false, bvr_start=()=>false, rdr_reset=()=>{};
      ${lift('default_radar')}
      default_radar(); return [RADAR.picture.mode, RADAR.picture.width, RADAR.picture.scale, map_cursor];`)(Picture, NM)
    expect(fresh).toEqual(['map', 0, 20, { across: 0, along: 10 * NM }])
  })
})
