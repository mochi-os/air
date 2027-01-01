// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { decoy_aspect, decoy_chance, decoy_lure } from './decoy'
import * as helmet from './helmet'
import { MISSILES, angle, missile, numbered, reach } from './missiles'
import * as stores from './stores'

const D = Math.PI / 180

describe("the missiles' records", () => {
  // Let go as the bombs are, never as an air-to-air round, whatever they home on
  const GROUND = ['agm88', 'kh58']
  // No homing at all: the Kh-58 alone, since the HARM was given its own (world
  // round/kind.go, Radar.Passive - it hears what its target radiates)
  const UNGUIDED = ['kh58']
  it('are each a heat-seeker or a radar missile, as the store of their name is, but the Kh-58, which has no homing yet', () => {
    expect(Object.keys(MISSILES)).toEqual(expect.arrayContaining(['9m', '120c', 'pl10', 'pl15']))
    for (const [name, each] of Object.entries(MISSILES)) {
      expect(each.name, name).toBe(name)
      expect([!!each.infrared, !!each.radar].filter(Boolean), name).toHaveLength(UNGUIDED.includes(name) ? 0 : 1)
      expect([!!each.simple, !!each.body].filter(Boolean), `${name} flies one way`).toHaveLength(1)
      if (GROUND.includes(name)) {
        for (const wanted of ['heater', 'radar'] as const) expect(stores.designation({ 3: { fixture: 'launcher', stores: [name] } }, wanted, undefined, 'f16c52')).toBeUndefined()
        continue
      }
      expect(stores.guidance(stores.missile({ 1: { fixture: 'rail', stores: [name] } } as never, each.radar ? 'radar' : 'heater', '1').name), name).toBe(each.radar ? 'radar' : 'heater')
    }
  })
  // The HARM's seeker has no transmitter: it is given a bearing to what its
  // target radiates and never a range, so it holds no track of its own and
  // nothing it could burn through to. Every other radar round lights its target
  // and reads the return, and a round marked passive by mistake would quietly
  // lose its terminal track.
  it('mark only the HARM\'s radar seeker as one that just listens, with no track of its own', () => {
    for (const [name, each] of Object.entries(MISSILES)) {
      if (!each.radar) continue
      expect(!!each.radar.passive, name).toBe(name === 'agm88')
      if (each.radar.passive) expect(each.radar.terminal, name).toBe(0)
      else expect(each.radar.terminal, name).toBeGreaterThan(0)
    }
  })
  it('each have a number of their own on the wire, found again from it', () => {
    const numbers = Object.values(MISSILES).map((each) => each.number)
    expect(new Set(numbers).size).toBe(numbers.length)
    for (const each of Object.values(MISSILES)) {
      expect(each.number).toBeGreaterThan(0)
      expect(each.number).toBeLessThan(256)
      expect(numbered(each.number)).toBe(each)
    }
    expect(numbered(0)).toBeUndefined()
  })
  it('are found by store id, a round nothing names being the first of its class', () => {
    expect(missile('pl10', 'heater').name).toBe('pl10')
    expect(missile('pl15', 'radar').name).toBe('pl15')
    for (const unknown of [undefined, 'gbu12', 'toString', 'pl15']) expect(missile(unknown, 'heater').name, String(unknown)).toBe('9m')
    for (const unknown of [undefined, 'gbu12', 'pl10']) expect(missile(unknown, 'radar').name, String(unknown)).toBe('120c')
  })
  it("keep the AIM-9M's seeker as the helmet and the HUD draw it", () => {
    const seeker = MISSILES['9m'].infrared!
    expect(angle(seeker.gimbal)).toBe(helmet.GIMBAL)
    expect(angle(seeker.field)).toBe(helmet.SEEKER)
    expect(angle(MISSILES['120c'].radar!.field)).toBe(7.5 * D)
    expect(angle(MISSILES.pl10.infrared!.gimbal)).toBe(90 * D)
  })
  it('reach a tailpipe at full range, a cold nose at their share of it, and a lit one from further', () => {
    const nine = MISSILES['9m'].infrared!, ten = MISSILES.pl10.infrared!
    expect(reach(nine, 1, 0)).toBe(5000)
    expect(reach(nine, -1, 0)).toBeCloseTo(750, 9)
    expect(reach(nine, 0, 1)).toBeCloseTo(2500, 9)
    expect(reach(nine, 0, 7)).toBe(reach(nine, 0, 1))
    for (const [tail, lit] of [[1, 0], [-1, 0], [0, 1]]) expect(reach(ten, tail, lit)).toBeGreaterThan(2 * reach(nine, tail, lit))
  })
})

// The engine's side: which record a round of a jet is, and what the core is
// told of it. engine.ts cannot be imported (WebGL at module scope), so its
// functions are lifted from its source.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`\nfunction ${name}(`) + 1
  if (start < 1) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  return rest.slice(0, /\n(?=[^\s}])/.exec(rest.slice(1))!.index + 1).replace(/ as any/g, '')
}

type State = Record<string, unknown>
interface World {
  missiles: State[]
  calls: { launch: unknown[][]; step: { support: unknown; truth: State | null }[]; dazzle: unknown[][]; distract: number; blasts: unknown[][]; felt: string[]; smoke: unknown[][] }
  ownship: State & { pos: THREE.Vector3; flared_at?: number }
  bandit: State & { pos: THREE.Vector3; flared_at?: number }
  fire(store: string, shooter: 'own' | 'bandit', target: boolean, apart: number): State
  fly(m: State, state: State, now?: number): State
  luck(value: number): void
}

function world(): World {
  return new Function(
    'THREE', 'missile_record', 'missile_reach', 'stores_designation', 'decoy_aspect', 'decoy_chance', 'decoy_lure',
    `let sim_time=10, crash_t=0, bandit_fed=true, has_enemy=true, battle_tick=0, hit_flash=0, luck=0.5, next=null;
     const MULTIPLAYER=false, DEV_MODE=false, BANDIT='bandit', RADAR={ silent:()=>false }, _v=new THREE.Vector3(), Math=Object.assign(Object.create(globalThis.Math),{ random:()=>luck });
     const calls={ launch:[], step:[], dazzle:[], distract:0, blasts:[], felt:[], smoke:[] }, MOTORS={ missile:'missile', sustain:'sustain' };
     const jet=(x,east)=>({ pos:new THREE.Vector3(x,3000,0), fwd:new THREE.Vector3(east,0,0), up:new THREE.Vector3(0,1,0), right:new THREE.Vector3(0,0,east), speed:250, velx:250*east, vely:0, velz:0, reheat:0, aircraft:'j15t', loadout:{}, msl:1,
       group:{ visible:true, position:new THREE.Vector3(x,3000,0), quaternion:new THREE.Quaternion() } });
     const ownship=jet(0,1), bandit=jet(4000,-1), missiles=[0,1].map(()=>({ active:false, mesh:{ visible:false, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() } }));
     const local_offset=(st)=>({ x:st.pos.x, y:st.pos.y-1, z:st.pos.z }), airflow=(st)=>({ wind:{ x:0, y:0, z:0 }, speed:st.speed }), dress_round=(mesh,name)=>{ mesh.dressed=name; }, round_words=()=>undefined;
     const sequence=()=>({ heaters:['1'], amraams:['1'] }), departed=()=>0, store_position=()=>null, fired_on=()=>7;
     const round_launch=(...a)=>calls.launch.push(a), round_step=(_slot,_dt,support,truth)=>{ calls.step.push({ support, truth }); return next; };
     const round_dazzle=(...a)=>{ calls.dazzle.push(a); return true; }, round_distract=()=>{ calls.distract++; return false; }, round_drop=()=>{};
     const stood=(st)=>({ x:st.pos.x, y:st.pos.y, z:st.pos.z }), ahead=()=>0, drifted=()=>({ x:0, y:0, z:0 }), stores_laden=()=>0, radar_target=()=>({}), filed=()=>({ position:{ x:1, y:2, z:3 }, velocity:{ x:0, y:0, z:0 } });
     const jammer_loud=()=>false, round_steer=()=>{}, flight_wind=()=>({ x:0, y:0, z:0 }), round_smoke=(_m,burning,_x,_y,_z,_vx,_vy,_vz,motor=MOTORS.missile)=>calls.smoke.push([burning,motor]), sunk=()=>false, cheat=()=>false, splash=()=>{}, explosion_at=()=>{}, wreck_round=()=>{}, battle_aim=(st)=>st, crash_ownship=()=>{}, bandit_destroy=()=>{};
     const battle_blast=(...a)=>{ calls.blasts.push(a); return { judged:3, spot:null, mask:0, kill:false, impacts:[{ x:0, y:0, z:0 }] }; };
     const audio_hit=()=>calls.felt.push('thud'), hit_sparks=()=>calls.felt.push('sparks'), audio_flyby=()=>calls.felt.push('pass'), hulk_of=(st)=>st===bandit?0:null, jet_destroy=()=>{}, jet_sparks=()=>calls.felt.push('sparks');
     ${['round_record', 'launch_missile', 'step_guided', 'post_round', 'flare_takes', 'burner', 'burst_felt', 'near_pass'].map(lift).join('\n')}
     return { missiles, calls, ownship, bandit, luck:(value)=>{ luck=value; },
       fire:(store,shooter,target,apart)=>{ const st=shooter==='own'?ownship:bandit, to=shooter==='own'?bandit:ownship; bandit.pos.x=ownship.pos.x+apart; st.loadout={ 1:{ fixture:'rail', stores:[store] } };
         const m=missiles.find((x)=>!x.active); launch_missile(st,target?to:null); m.enemy=shooter==='bandit'; return m; },
       fly:(m,state,now)=>{ if(now!==undefined) sim_time=now; next=state; step_guided(m,1/60); return m; } };`
  )(THREE, missile, reach, stores.designation, decoy_aspect, decoy_chance, decoy_lure) as World
}
const flying = { alive: true, phase: 2, x: 500, y: 3000, z: 0, vx: 900, vy: 0, vz: 0, range: 3000, stale: 0, time: 2, life: 40, fused: false, mach: 2.9, least: 3000, struck: { x: 0, y: 0, z: 0 }, burning: true, searching: false, reason: '', held: false, estimate: { x: 4000, y: 3000, z: 0 } }

describe("a J-15T's PL-10 in single player", () => {
  it('is flown by the core by its own record, its seeker on the jet it was fired at', () => {
    const w = world(), m = w.fire('pl10', 'own', true, 4000)
    expect(m.record).toBe(MISSILES.pl10)
    expect((m.mesh as State).dressed).toBe('pl10')
    expect([m.kind, m.loose, m.phase, m.life]).toEqual(['9m', false, 2, MISSILES.pl10.battery])
    expect(w.calls.launch).toHaveLength(1)
    const [slot, , velocity, estimate, loft, boresight, store, locked] = w.calls.launch[0]
    expect([slot, loft, boresight, store, locked]).toEqual([0, false, false, 'pl10', true])
    expect(velocity).toEqual({ x: 280, y: 0, z: 0 })
    expect(estimate).toEqual({ position: { x: 4000, y: 3000, z: 0 }, velocity: { x: -250, y: 0, z: 0 } })
  })
  it("reaches a jet its own seeker sees that an AIM-9M's would not", () => {
    // head-on and cold at 4 km: the AIM-9M sees a nose from 750 m
    const nine = world().fire('9m', 'own', true, 4000), ten = world().fire('pl10', 'own', true, 4000)
    expect([nine.loose, nine.why]).toEqual([true, 'cold'])
    expect([ten.loose, ten.why]).toEqual([false, ''])
    const w = world(), far = w.fire('pl10', 'own', true, 9000)
    expect([far.loose, far.why, far.phase]).toEqual([true, 'cold', 3])
    expect(w.calls.launch[0][7], 'its seeker holds nothing').toBe(false)
    expect(w.fly(far, { ...flying, phase: 3 }).why).toBe('cold')
  })
  it('leaves the AIM-9M to its own law: the core launches nothing', () => {
    const w = world(), m = w.fire('9m', 'own', true, 700)
    expect(w.calls.launch).toEqual([])
    expect([m.life, m.burn]).toEqual([MISSILES['9m'].battery, MISSILES['9m'].simple!.boost])
  })
  it('is shown where his tailpipe points and how it burns, given no datalink, and draws no chaff', () => {
    const w = world(), m = w.fire('pl10', 'own', true, 4000)
    Object.assign(w.bandit, { reheat: 0.7, chaffed: 9.9 })
    w.fly(m, flying)
    const { support, truth } = w.calls.step[0]
    expect(support).toBeNull()
    expect(truth!.plume).toBe(0.7)
    expect((truth!.axis as THREE.Vector3).x).toBe(-1)
    expect(w.calls.distract).toBe(0)
    expect(m.supported).toBeUndefined()
  })
  it("smokes as any missile through its boost, and a ducted rocket past its own as one that sustains", () => {
    const w = world(), m = w.fire('pl10', 'own', true, 4000)
    for (const state of [{}, { sustaining: false }, { sustaining: true }, { burning: false, sustaining: false }]) w.fly(m, { ...flying, ...state })
    expect(w.calls.smoke).toEqual([[true, 'missile'], [true, 'missile'], [true, 'sustain'], [false, 'missile']])
    expect(m.plume).toBeUndefined()
  })
  it('judges a flare once, and stares at the one that takes it', () => {
    const w = world(), m = w.fire('pl10', 'own', true, 4000)
    w.luck(0) // this flare takes it
    w.bandit.flared_at = 10
    w.fly(m, flying, 10.1)
    expect(w.calls.dazzle).toEqual([[0, { x: 4000, y: 2970, z: 0 }]])
    w.fly(m, { ...flying, held: true, estimate: { x: 4000, y: 2970, z: 0 } }, 10.2)
    expect([m.blind, m.ly, m.loose]).toEqual([MISSILES.pl10.infrared!.blind, 2970, false])
    w.fly(m, flying, 10.5) // back on him while the same flare still burns
    expect(w.calls.dazzle).toHaveLength(1)
    expect(m.blind).toBe(0)
    w.luck(0.999) // the next one does not
    w.fly(m, flying, 11)
    w.bandit.flared_at = 11.1
    w.fly(m, flying, 11.2)
    w.fly(m, flying, 11.3)
    expect(w.calls.dazzle).toHaveLength(1)
    expect(m.rejected).toBe(1)
  })
  it("bursts with its own record's warhead, felt on either jet, as a radar-guided round does", () => {
    for (const store of ['pl10', 'pl15', '120c']) for (const shooter of ['own', 'bandit'] as const) {
      const w = world(), m = w.fire('pl10', shooter, true, 900)
      m.record = MISSILES[store]
      w.fly(m, { ...flying, fused: true })
      expect(m.active).toBe(false)
      expect(w.calls.blasts).toHaveLength(1)
      expect(w.calls.blasts[0][0]).toBe(shooter === 'own' ? 0 : -1)
      expect(w.calls.blasts[0][5]).toBe(MISSILES[store].warhead)
      expect(w.calls.felt, `${store} from ${shooter}`).toEqual([shooter === 'own' ? 'sparks' : 'thud'])
    }
  })
  it("is heard passing him close, fired by the bandit", () => {
    const w = world(), m = w.fire('pl10', 'bandit', true, 900)
    w.fly(m, { ...flying, x: 40, y: 3010 })
    w.fly(m, { ...flying, x: -60, y: 3010 })
    w.fly(m, { ...flying, x: -200, y: 3010 })
    expect(w.calls.felt).toEqual(['pass'])
  })
})

describe('what the fire control asks of the next round', () => {
  it('names a round by the entry it leaves from', () => {
    const load = { 1: { fixture: 'rail', stores: ['pl10'] }, 5: { fixture: 'ejector', stores: ['pl15'] } } as never
    expect(stores.designation(load, 'heater', undefined, 'j15t')).toBe('pl10')
    expect(stores.designation(load, 'radar', undefined, 'j15t')).toBe('pl15')
    expect(stores.designation({} as never, 'radar', undefined, 'j15t')).toBeUndefined()
  })
  it("flies the zones, the forecast and the seeker's cone by that round's record", () => {
    expect(lift('launch_zone')).toContain('radar_record().name')
    expect(lift('heat_zone')).toContain('heater_record().name')
    expect(lift('forecast')).toMatch(/round_predict\(\{ position, velocity, time:age, launch:from\.position \},track,store\)/)
    expect(lift('seeker_look')).not.toMatch(/helmet\.(GIMBAL|SEEKER)/)
    expect(lift('bvr_separation')).toContain('"120c",true)') // every match is set up for the one round, whatever the jet carries
  })
})
