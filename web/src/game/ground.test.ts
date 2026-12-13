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
import { ranging } from './radar'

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
describe('the radar in A/G', () => {
  const surfaced = (gate: boolean, master: string) =>
    new Function(`const SURFACE=${gate}; let master="${master}"; ${lift('surfaced')}
return surfaced();`)() as boolean

  it('works the ground in A/G alone, and only behind the gate', () => {
    expect(source).toMatch(/\nconst SURFACE=available\(\);/)
    expect(surfaced(true, 'ag')).toBe(true)
    expect([surfaced(false, 'ag'), surfaced(true, 'nav'), surfaced(true, 'gun'), surfaced(true, '120c')]).toEqual([false, false, false, false])
    expect(lift('radar_step')).toContain('\n\tRADAR.surface=surfaced();\n\tRADAR.step(dt,radar_own(),contacts()); radar_stamp=sim_time;\n\tagr=radar_agr();')
  })

  interface Agr { range: number | null; error: number }
  const thirty = { x: 0, y: -0.5, z: -Math.sqrt(3) / 2 } // ahead, 30° below the horizon
  const commanded = (o: { surface?: boolean; silent?: boolean; designation?: object | null; hill?: number; drift?: object }) =>
    new Function(
      'o', 'radar_range',
      `const RADAR={ surface:o.surface??true, silent:()=>!!o.silent };
       const nav={ designation:o.designation===undefined?{ x:0, z:-5196, elevation:0, stage:"tgt" }:o.designation, ins:{ drift:o.drift??{ x:0, z:0 } } };
       const ownship={ fwd:{ x:0, y:0, z:-1 } }, designation_line=()=>(${JSON.stringify(thirty)});
       const radar_own=()=>({ x:0, y:3000, z:0, heading:0 }), sunk=(x,y,z)=>y<=0, ground_height=()=>o.hill??-Infinity;
       ${lift('radar_agr')}
return radar_agr();`
    )(o, ranging) as Agr | null

  it('ranges to a designated target along the line the suite computes to it', () => {
    expect(commanded({})!.range).toBeCloseTo(6000, 0) // 3,000 m up, 30° down to the sea
    expect(commanded({ hill: 1000 })!.range, 'the ground under the line, not the sea').toBeCloseTo(4000, 0)
    expect(commanded({ drift: { x: 0, z: 2 } })!.error, 'VEL: the INS drifting 2 m/s south, the line ahead to the north').toBeCloseTo(2 * Math.sqrt(3) / 2 * 1.944, 2)
  })

  it('is commanded only in the ground modes with a target designated, and measures nothing silent', () => {
    expect(commanded({ designation: null })).toBeNull()
    expect(commanded({ designation: { x: 0, z: -5196, elevation: 0, stage: 'oap' } }), 'an offset aimpoint waiting for its offset').toBeNull()
    expect(commanded({ surface: false })).toBeNull()
    expect(commanded({ silent: true })).toEqual({ range: null, error: -0 })
  })

  it('leaves the sensor control switch to the ground: forward is no ACM condition', () => {
    const forward = (gate: boolean) =>
      new Function(`let master="ag", castle=null, glance=0, ddi_dirty=false, designator="left";
        const SURFACE=${gate}, RADAR={ auto:false, acm:"wacq" }, hmd={ priority:false };
        const helmet={ slaving:()=>false, ready:()=>true, exit:()=>{} }, mc=()=>({}), aacq=()=>{}, ddi_state={};
        ${lift('surfaced')}
${lift('sensor')}
sensor("forward"); return [RADAR.auto, hmd.priority];`)() as [boolean, boolean]
    expect(forward(true)).toEqual([false, true]) // as in NAV
    expect(forward(false), 'without the gate A/G keeps today\'s boresight').toEqual([true, false])
  })

  it('gives the attack format AGR beside its mode button, with the range in feet and VEL, and no A/A option', () => {
    const format = (agr: Agr | null) => {
      const legends: unknown[][] = [], texts: string[] = []
      new Function('agr', 'legends', 'texts',
        `const RADAR={ sil:false }, ddi_legend=(x,pb,text,on,boxed)=>legends.push([pb,text]);
         const x={ strokeRect:()=>{}, fillText:(t)=>texts.push(t) };
         ${lift('ddi_agr')}
ddi_agr(x);`)(agr, legends, texts)
      return { legends, texts }
    }
    expect(format({ range: 6000, error: 3.4 })).toEqual({ legends: [[6, 'AGR'], [8, 'SIL']], texts: ['19686 FT', 'VEL +3'] })
    expect(format({ range: null, error: -2.6 }).texts).toEqual(['----- FT', 'VEL -3'])
    expect(format(null)).toEqual({ legends: [[8, 'SIL']], texts: [] })
    expect(lift('ddi_rdr')).toMatch(/^function ddi_rdr\(x\)\{\n\tif\(surfaced\(\)\) return ddi_agr\(x\);\n/)
    const press = (gate: boolean) =>
      new Function(`let master="ag"; const SURFACE=${gate}, RADAR={ mode:"rws", sil:false };
        ${lift('surfaced')}
${lift('rdr_press')}
return [rdr_press(6), RADAR.mode, rdr_press(8), RADAR.sil];`)() as unknown[]
    expect(press(true)).toEqual([false, 'rws', true, true]) // the mode button does nothing; SIL still silences it
    expect(press(false)).toEqual([true, 'tws', true, true])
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
    expect(source).toContain('radar:RADAR.silent()?"sil":RADAR.surface?(agr?"agr":"surface"):(RADAR.stt!=null?"stt":RADAR.mode),')
  })
})
