// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import * as communication from './communication'

// The cockpit's panel systems against NATOPS: the electrical power panel and
// what the cockpit loses without generator power (2.5, 15.17), the display and
// lights knobs (2.6.2, 2.13.4), the ECS's BLEED AIR knob, the cockpit's pressure
// and the fire and bleed air test (2.14.5, 2.16), RUD TRIM and T/O TRIM (2.8.2.2),
// EXT TANKS and INTR WING (2.2), the emergency gear extension (2.10.1.6), the
// clock's elapsed time, the travel-only controls and the spin recovery display
// (2.8.2.6.2). engine.ts cannot be imported (WebGL at module scope), so the
// panel systems block and pit_press are lifted as text and run against
// stand-ins for the engine's state.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
// The core's idle spool, which the client's push hands a running engine: the
// flight core's own figure, so a change there that the client misses fails here.
const IDLE = Number(/\n\tidle\s*=\s*([\d.]+)/.exec(readFileSync(fileURLToPath(new URL('../../../../../world/games/air/flight/propulsion.go', import.meta.url)), 'utf8'))?.[1])
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const block = /\n\/\/ =+ panel systems \(G1\)\n[\s\S]*?\nfunction travel_press\([^\n]*\n/.exec(source)?.[0] ?? ''
const tables = [/\nconst TRAVEL=\{[^\n]*\n[^\n]*\n/, /\nconst TRAVEL_REST=[^\n]*\n/, /\nconst FUEL_TANKS=[^\n]*\n/, /\nconst FLOOD=[^\n]*\n/, /\nconst lighting=\{[^\n]*\n/]
  .map((re) => re.exec(source)?.[0] ?? '').join('')
const press = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
const rig = /rig:\[[\s\S]*?\{ name:"flaplever"[^\n]*\n/.exec(source)?.[0] ?? ''

// out: the core's words the harness lays out - both engines' spool and harm,
// the altitude, the spin display's direction and the recovery latch, the
// calibrated airspeed and the alpha.
const STATE = { engine: 0, engine_harm: 4, position: 6, spin: 9, recovery: 10, cas: 11, alpha: 12, rundown: 13 }
function words(o: { spoolL?: number; spoolR?: number; metres?: number; spin?: number; recovery?: number; cas?: number; alpha?: number; rundownL?: number; rundownR?: number } = {}): number[] {
  const out = new Array(16).fill(0)
  out[0] = o.spoolL ?? 0.8; out[2] = o.spoolR ?? 0.8; out[STATE.position + 1] = o.metres ?? 0
  out[STATE.rundown] = o.rundownL ?? 0; out[STATE.rundown + 1] = o.rundownR ?? 0
  out[STATE.spin] = o.spin ?? 0; out[STATE.recovery] = o.recovery ?? 0; out[STATE.cas] = o.cas ?? 0; out[STATE.alpha] = o.alpha ?? 0
  return out
}
const running = words(), stopped = words({ spoolL: 0, spoolR: 0 })

// deno-lint-ignore no-explicit-any
type System = any
function system(o: { tod?: string; grounded?: boolean; parking?: boolean; multiplayer?: boolean } = {}): System {
  for (const [name, text] of [['panel systems block', block], ['tables', tables], ['pit_press', press]]) if (!text) throw new Error(name + ' not found in engine.ts')
  return new Function('THREE', 'STATE', 'o', 'communication', `let sim_time=0, glance=0, reset_flag=false, reset_owed=false, MULTIPLAYER=!!o.multiplayer, brake_accumulator=3000, unpowered=false, lamps_testing=false, sari_clicked=-Infinity, radalt_on=true, radalt_test=-Infinity;
    const cfg={ tod:o.tod||"day" }, ownship={ grounded:o.grounded??false, gearTarget:1, pos:{ x:0, y:0, z:0 }, gauges:{} }, RADAR={ unpowered:false }, ACCUMULATOR={ full:3000, empty:1750, gas:80000 };
    let apu_accumulator=1, flight_active=true; const accumulator_low=()=>apu_accumulator<0.5, secured=[false,false], carrier_fore_aft=(x,z)=>x+1000, carrier_lateral=(x,z)=>z-500;   // the deck's frame a plain offset
    const SHIP={ parking:{ x:1005.3, z:-500, heading:0 } }, AIRCRAFT_MODELS={ fa18c:{ nose:5.3 } }, own_aircraft=()=>"fa18c", D2R=Math.PI/180;   // the deck's spot: its nose wheel 5.3 m ahead of the frame's origin, where the jet stands
    const on_ground=()=>ownship.grounded, parking=o.parking??true, set_master=()=>{}, notice=()=>{}, translate=(t)=>t, buttons={ trim:-Infinity, reset:-Infinity, standing:false, jams:0 }, fcs_jams=(w)=>w.jams||0; let last_out=null;
    ${tables} ${block} ${lift('_generators')}
${lift('generators')} ${lift('lighting_set')} ${lift('trim_reset')} ${lift('handle_down')} ${press}
    return { press:pit_press, step(t,out){ sim_time=t; glance=t; power_step(out); }, start(t,out,dt){ sim_time=t; glance=t; power_step(out); start_step(out,dt); }, at(t){ sim_time=t; glance=t; }, generators,
      starter, start_fresh, apu_ready, ground_power, cranking, sub_idle, secured, fed, GROUND, get apu(){ return apu_accumulator; }, set apu(v){ apu_accumulator=v; }, knob_level, knob_turn, display_level, display_contrast, display_press, symbology,
      battery_switch, battery_volts, volt_angle, bleed_open, bleed_turn, pressurized, cabin_altitude, cabin_step, fire_testing, wing_step, wing_kept, clock_elapsed, travel_at, lighting_set,
      ownship, knobs, displays, hud_panel, electrics, ecs, transfer, thrown, fire_test, lighting, RADAR, TRAVEL, get finder(){ return finder; },
      get buses(){ return buses; }, set buses(v){ buses=v; }, get reset(){ return reset_flag; }, get owed(){ return reset_owed; }, get accumulator(){ return brake_accumulator; }, get rudder(){ return rudder_trim; },
      get reference(){ return reference; }, get emergency(){ return gear_emergency; }, get inhibit(){ return wing_inhibit; }, get held(){ return wing_held; }, set inhibit(v){ wing_inhibit=v; },
      get cabin(){ return cabin_feet; }, set unpowered(v){ unpowered=v; }, get sari(){ return sari_clicked; }, get radalt(){ return radalt_test; },
      buttons, set out(v){ last_out=v; } };`)(THREE, STATE, o, communication)
}

describe('the electrical power panel (#21, #116)', () => {
  it('powers every bus from either generator, each GEN switch taking its own off the line', () => {
    const s = system()
    s.step(0, running)
    expect(s.buses).toEqual({ ac: true, essential: true, left: true, right: true })
    s.press('generator.left', 1); s.step(1, running)
    expect(s.generators(running)).toEqual([false, true])
    expect(s.buses.ac).toBe(true)
    s.press('generator.right', -1); s.step(2, running)
    expect(s.buses).toEqual({ ac: false, essential: true, left: false, right: false }) // on the batteries
    expect(s.RADAR.unpowered).toBe(true)
    s.press('generator.left', 0); s.step(3, running)
    expect(s.buses).toEqual({ ac: true, essential: true, left: true, right: true })
    expect(s.RADAR.unpowered).toBe(false)
    s.press('generator.right', 0)
    expect(s.generators(words({ spoolL: 0 }))).toEqual([false, true]) // a stopped engine takes its generator with it
  })

  // The bus tie (2.5.1.1, 2.5.1.3, FO-8): tied, either generator feeds both 115 volt ac buses; a ground start with the
  // parking brake released opens it, each bus is then its own generator's, and the GEN TIE CONTROL switch closes it.
  it('feeds both ac buses from one generator through the bus tie', () => {
    const s = system()
    s.step(0, words({ spoolL: 0 }))
    expect(s.electrics.tie).toBe(true)
    expect(s.buses).toMatchObject({ ac: true, left: true, right: true })
  })
  it('opens the bus tie on a ground start with the parking brake released, and leaves a dead generator\'s bus dead', () => {
    const s = system({ grounded: true, parking: false })
    s.step(0, running); s.step(1, stopped); s.step(2, words({ spoolL: 0 }))
    expect(s.electrics.tie).toBe(false)
    expect(s.buses).toMatchObject({ ac: true, left: false, right: true })
    s.step(3, running)
    expect(s.buses).toMatchObject({ left: true, right: true }) // each on its own generator
    expect(s.electrics.tie).toBe(false) // and the tie stays open until it is reset
  })
  it('keeps the bus tie closed for a start with the parking brake set, or in the air', () => {
    const set = system({ grounded: true, parking: true })
    set.step(0, running); set.step(1, stopped); set.step(2, words({ spoolL: 0 }))
    expect(set.electrics.tie).toBe(true)
    const air = system({ grounded: false, parking: false })
    air.step(0, running); air.step(1, stopped); air.step(2, words({ spoolL: 0 }))
    expect(air.electrics.tie).toBe(true)
  })
  it('does not take a spawn\'s engines, which need a moment to read as turning, for an engine start', () => {
    const s = system({ grounded: true, parking: false })
    s.step(0, stopped); s.step(5, running)
    expect(s.electrics.tie).toBe(true)
    expect(s.buses).toMatchObject({ ac: true, left: true, right: true })
  })
  it('closes the bus tie again with the GEN TIE CONTROL switch cycled', () => {
    const s = system({ grounded: true, parking: false })
    s.step(0, running); s.step(1, stopped); s.step(2, words({ spoolL: 0 })); const open = s.electrics.tie; s.press('generator.tie', 0); s.step(3, words({ spoolL: 0 }))
    expect([open, s.electrics.tie]).toEqual([false, true])
    expect(s.buses).toMatchObject({ left: true, right: true })
  })

  // A jet handed over on the ground has its engines running (flight_push): at the lever's power, which at IDLE is
  // the core's idle spool and not zero. Handed the lever itself, a runway start began with both generators off the
  // line for the 1.3 seconds its engines took to spool up.
  const pushed = (throttle: number, cold = false, rundown = 0) => new Function(`const STATE={ position:0, velocity:3, attitude:6, omega:10, fuel:13, engine:14, stabilator:22, demand:33, normal:34, extension:35, catapult:36, stroke:37, wire:38, wow:39, contact:40, touch:41, engine_harm:45, stress:54, time:55, element:57, gear_harm:106, rundown:110 };
    let flight_active=true, prev_wire=0, test_active=false, sent=null, cold_start=${cold}; const b=new Float64Array(117); b.fill(${rundown},110,114);
    const ownship={ flown:true, grounded:true, speed:0, throttle:${throttle}, pos:{ x:0, y:10, z:0 }, vel_dir:{ x:1, y:0, z:0 }, q:{ w:1, x:0, y:0, z:0 }, gearTarget:0 };
    const mission_start=()=>"runway", flight_get=()=>b, flight_set=(state)=>{ sent=Array.from(state); }, sync_core=()=>{}, ground_height=()=>0, stance_of=()=>2, FUEL=()=>4000, stores_book=null, flight_footing=()=>({ x:0, y:0, z:0 });
    const flight_stores=()=>{}, own_mask=()=>0, rested=()=>false, seated=()=>{};   // the loadout and the stance (#188): no centre or rest in this stand-in core
    ${/\nconst IDLE=[^\n]*\n/.exec(source)?.[0] ?? ''} ${lift('handle_down')} ${lift('flight_push')}
} flight_push(); return [...sent.slice(14,18),...sent.slice(110,114)];`)() as number[] // the lift stops at the function's own closing brace, which stands alone
  it('hands a ground start its engines turning: both generators on the line from the first frame', () => {
    expect(IDLE).toBeGreaterThan(0)
    const idle = pushed(0, false, 1)
    expect(idle).toEqual([IDLE, 0, IDLE, 0, 0, 0, 0, 0]) // at the core's idle, and lit: a jet stopped before it is handed over turning
    expect(system().generators(words({ spoolL: idle[0], spoolR: idle[2] }))).toEqual([true, true])
  })
  it('trims an air start with its loadout on, as a Case II start (#138)', () => {
    expect(source).toMatch(/if\(!test_active && ownship\.speed>50 && !ownship\.grounded\)\{\n\t\tflight_stores\(own_mask\(\)\);[^\n]*\n\t\tflight_level\(/)
  })
  it('trims a Case II start with its loadout on (#132)', () => {
    expect(source).toMatch(/\(mission_start\(\)==="case2"\|\|mission_start\(\)==="groove"\|\|mission_start\(\)==="final"\)\)\{\n(?:\t\t\/\/[^\n]*\n)*\t\tflight_stores\(own_mask\(\)\); seated\(\);\n\t\tconst slope=\{ groove:GROOVE\.slope, final:FINAL\.slope \}\[mission_start\(\)\];[^\n]*\n\t\township\.throttle=slope===undefined\?flight_approach\(ownship\.pos\.x,ownship\.pos\.y,ownship\.pos\.z, ownship\.fwd\.x,ownship\.fwd\.z, 0, FUEL\(\)\):approach_over\(slope\);/) // Case II level; the groove and final on their paths over the surface, through the wind (#133)
  })
  it('hands a cold and dark start both engines stopped (#133)', () => {
    expect(pushed(0.5, true)).toEqual([0, 0, 0, 0, 1, 1, 1, 1])
  })
  it('hands it the lever\'s power above idle', () => {
    expect(pushed(0.5)[0]).toBeCloseTo(IDLE + 0.5 * (1 - IDLE), 9); expect(pushed(1)[0]).toBeCloseTo(1, 9)
  })

  it('carries the essential bus on the U battery, then the E, for about 20 minutes, and recharges them', () => {
    const s = system()
    for (let t = 0; t <= 300; t++) s.step(t, stopped)
    expect(s.electrics.charge.u).toBeCloseTo(0.5, 2)
    expect(s.electrics.charge.e).toBe(1)
    for (let t = 301; t <= 900; t++) s.step(t, stopped)
    expect(s.electrics.charge.u).toBe(0)
    expect(s.electrics.charge.e).toBeCloseTo(0.5, 2)
    for (let t = 901; t <= 1190; t++) s.step(t, stopped)
    expect(s.buses.essential).toBe(true)
    for (let t = 1191; t <= 1210; t++) s.step(t, stopped)
    expect(s.buses.essential).toBe(false)
    for (let t = 1211; t <= 1310; t++) s.step(t, running)
    expect(s.electrics.charge.u).toBeCloseTo(100 / 600, 2)
  })

  it('takes the E battery alone at ORIDE', () => {
    const s = system()
    s.press('battery', -1); s.press('battery', -1)
    expect(s.electrics.battery).toBe('oride')
    for (let t = 0; t <= 300; t++) s.step(t, stopped)
    expect([s.electrics.charge.u, s.electrics.charge.e]).toEqual([1, expect.closeTo(0.5, 2)])
  })

  it('cuts the batteries off at ON five minutes after a loss of ac power that began on the wheels, but not at ORIDE or from a loss in the air', () => {
    const ground = system({ grounded: true })
    for (let t = 0; t <= 299; t++) ground.step(t, stopped)
    expect(ground.buses.essential).toBe(true)
    ground.ownship.grounded = false // a catapult shot after it changes nothing
    for (let t = 300; t <= 302; t++) ground.step(t, stopped)
    expect(ground.buses.essential).toBe(false)
    ground.press('battery', -1); ground.press('battery', 1) // OFF and back to ON: five more minutes
    for (let t = 303; t <= 600; t++) ground.step(t, stopped)
    expect(ground.buses.essential).toBe(true)
    for (let t = 601; t <= 605; t++) ground.step(t, stopped)
    expect(ground.buses.essential).toBe(false)
    const oride = system({ grounded: true })
    oride.press('battery', -1); oride.press('battery', -1)
    for (let t = 0; t <= 400; t++) oride.step(t, stopped)
    expect(oride.buses.essential).toBe(true)
    const air = system()
    for (let t = 0; t <= 400; t++) air.step(t, stopped)
    expect(air.buses.essential).toBe(true)
  })

  it('reverts to MECH ON 8 s after the essential bus dies, and holds it with the power back until FCS RESET', () => {
    const s = system()
    s.press('battery', -1) // OFF
    for (let t = 0; t <= 7; t++) s.step(t, stopped)
    expect(s.electrics.mech).toBe(false)
    s.step(8, stopped)
    expect(s.electrics.mech).toBe(true)
    s.press('fcs.reset', 1) // no power, no reset
    expect(s.electrics.mech).toBe(true)
    s.step(9, running)
    expect(s.electrics.mech).toBe(true)
    s.press('fcs.reset', 1)
    expect(s.electrics.mech).toBe(false)
  })

  it('raises BATT SW on the ground with the batteries draining, and in the air with the switch out of ON or the batteries on the bus (2.5.3.3)', () => {
    const at = (grounded: boolean, ac: boolean, battery: string) => {
      const s = system({ grounded }); s.electrics.battery = battery; s.buses = { ac, essential: ac || battery !== 'off' }; return s.battery_switch()
    }
    expect([at(true, true, 'on'), at(true, false, 'on'), at(true, false, 'oride'), at(true, false, 'off')]).toEqual([false, true, true, false])
    expect([at(false, true, 'on'), at(false, true, 'oride'), at(false, true, 'off'), at(false, false, 'on')]).toEqual([false, true, true, true])
  })

  it('reads the E/U BATT voltmeter: 16 V at OFF, E alone at ORIDE, 24 V charged, 20.5 V spent and 28 V on a generator (2.5.3.2)', () => {
    const s = system()
    s.buses = { ac: false, essential: true }
    expect([s.battery_volts('e'), s.battery_volts('u')]).toEqual([24, 24])
    s.electrics.charge.u = 0
    expect(s.battery_volts('u')).toBe(20.5)
    s.electrics.battery = 'oride'
    expect([s.battery_volts('e'), s.battery_volts('u')]).toEqual([24, 16])
    s.electrics.battery = 'off'
    expect([s.battery_volts('e'), s.battery_volts('u')]).toEqual([16, 16])
    s.electrics.battery = 'on'; s.buses = { ac: true, essential: true }
    expect(s.battery_volts('e')).toBe(28)
    // the needle: equal divisions of 1 V to 20 V and 2 V above, 24 and 28 V where the gauge had them
    expect(s.volt_angle(28)).toBeCloseTo(1.86, 6)
    expect(s.volt_angle(24)).toBeCloseTo(1.55, 6)
    expect(s.volt_angle(18) - s.volt_angle(16)).toBeCloseTo(s.volt_angle(24) - s.volt_angle(20), 6)
    expect(source).toMatch(/voltsE:volt_angle\(battery_volts\("e"\)\), voltsU:volt_angle\(battery_volts\("u"\)\),/)
    expect(rig).toMatch(/name:"voltE",[^\n]*gauge:"voltsE" \}/)
    expect(rig).toMatch(/name:"voltU",[^\n]*gauge:"voltsU" \}/)
  })

  it('darks the displays and the HUD, silences the radar and keeps the lights on the battery; the essential bus takes the rest', () => {
    expect(source).toMatch(/function lamp_set\(m,on\)\{ if\(!m\) return; on=\(!!on\|\|lamps_testing\)&&buses\.essential;/)
    expect(source).toMatch(/l\.transit\.material\.opacity=!buses\.essential\?0:wheels_warning\(\)/)
    expect(source).toMatch(/if\(e\) e\.intensity=\(unpowered&&buses\.essential&&cfg\.view==="cockpit"\)\?EMERGENCY_LIGHT:0;/)
    expect(source).toMatch(/const sym=symbology\(\);[^\n]*\n\tconst flight_symbols=sym>0&&\(/)
    expect(source).toMatch(/adi_face\(faces\.adi,[^\n]*sari_testing\(\),!buses\.essential\|\|!fed\(2,"b"\)\|\|caged,sari_trim\);/)
    expect(source).toMatch(/power_step\(out\); start_step\(out,step\); displays_light\(\); bezel_turn\(\); centre_turn\(\); plates_turn\(\); wing_step\(lbs,step\); cabin_step\(out,step\); spin_step\(out\);/)
    const radar = readFileSync(fileURLToPath(new URL('./radar.ts', import.meta.url)), 'utf8')
    expect(radar).toMatch(/return this\.sil \|\| this\.emcon \|\| this\.unpowered/)
  })
})

// The start systems (#133, NATOPS 2.4.2, 2.1.1.6, 2.5.4, 7.2): the APU on its
// accumulator's hydraulic starter, ENG CRANK on its air, the ground power cart
// on EXT PWR, and the IFEI below ground idle.
describe('the start systems (#133)', () => {
  const quiet = words({ spoolL: 0, spoolR: 0, rundownL: 1, rundownR: 1 }) // both engines stopped
  const cold = () => {
    const s = system({ grounded: true })
    s.electrics.battery = 'on'
    return s
  }
  it('spins the APU up on a charged accumulator with the essential bus up, READY 15 s on, spending the charge', () => {
    const s = cold()
    s.thrown.apu = 1
    s.start(0, quiet, 0)
    expect(s.starter.running).toBe(true)
    expect(s.apu).toBe(0) // the start spends the accumulator
    s.start(14, quiet, 14)
    expect(s.apu_ready()).toBe(false)
    s.start(15.1, quiet, 1.1)
    expect(s.apu_ready()).toBe(true)
  })
  it('will not start with the essential bus dead or the accumulator spent: the switch drops back to OFF', () => {
    const dead = cold()
    dead.electrics.battery = 'off'
    dead.step(0, quiet)
    expect(dead.buses.essential).toBe(false)
    dead.thrown.apu = 1
    dead.start(0.1, quiet, 0.1)
    expect(dead.starter.running).toBe(false)
    expect(dead.travel_at('apu')).toBe(0)
    const spent = cold()
    spent.apu = 0.2
    spent.thrown.apu = 1
    spent.start(0, quiet, 0)
    expect(spent.starter.running).toBe(false)
    expect(spent.travel_at('apu')).toBe(0)
  })
  it('stops the APU, its switch back to OFF, a minute after the second generator comes on the line', () => {
    const s = cold()
    s.thrown.apu = 1
    s.start(0, quiet, 0)
    s.start(20, words({ spoolL: 0, rundownL: 1 }), 20) // the right engine alone: the APU runs on
    s.start(100, words({ spoolL: 0, rundownL: 1 }), 80)
    expect(s.starter.running).toBe(true)
    s.start(101, running, 1)
    s.start(160, running, 59)
    expect(s.starter.running).toBe(true)
    s.start(161.1, running, 1.1)
    expect(s.starter.running).toBe(false)
    expect(s.travel_at('apu')).toBe(0)
    s.start(175, running, 13.9)
    expect(s.starter.speed).toBe(0) // run down
  })
  it('holds ENG CRANK at L or R only while there is air to turn that engine, and lets it go at 50% N2', () => {
    const s = cold()
    s.thrown.crank = 2 // R, with no APU
    s.start(0, quiet, 0)
    expect(s.travel_at('crank')).toBe(1)
    expect(s.cranking()).toBeUndefined()
    s.thrown.apu = 1
    s.start(1, quiet, 0)
    s.start(17, quiet, 16)
    s.thrown.crank = 2
    s.ownship.gauges = { rpmL: 0, rpmR: 20 }
    s.start(18, quiet, 1)
    expect(s.cranking()).toBe('starboard')
    s.ownship.gauges = { rpmL: 0, rpmR: 50.5 }
    s.start(19, quiet, 1)
    expect(s.travel_at('crank')).toBe(1) // the engine past 50%: released
    s.thrown.crank = 0
    s.ownship.gauges = { rpmL: 10, rpmR: 65 }
    s.start(20, quiet, 1)
    expect(s.cranking()).toBe('port')
  })
  it("crossbleeds: the other engine's air above 80% N2 holds ENG CRANK with the APU off", () => {
    const s = cold()
    s.thrown.crank = 0
    s.ownship.gauges = { rpmL: 0, rpmR: 79 }
    s.start(0, quiet, 0)
    expect(s.travel_at('crank')).toBe(1)
    s.thrown.crank = 0
    s.ownship.gauges = { rpmL: 0, rpmR: 81 }
    s.start(1, quiet, 1)
    expect(s.cranking()).toBe('port')
  })
  it('puts the cart on the ac buses at EXT PWR NORM while no generator is on the line, takes it off at OFF, and springs RESET back to NORM', () => {
    const s = cold()
    s.step(0, quiet)
    expect(s.buses.ac).toBe(false)
    s.start_fresh('field')
    s.step(1, quiet)
    expect(s.buses).toEqual({ ac: true, essential: true, left: true, right: true })
    expect(s.battery_volts('u')).toBe(28) // and charges the batteries
    s.thrown.extpwr = 0
    s.step(2, quiet)
    expect(s.buses.ac).toBe(false)
    s.thrown.extpwr = 2
    s.start(3, quiet, 0)
    s.start(3.3, quiet, 0.3)
    expect(s.travel_at('extpwr')).toBe(2)
    s.start(3.5, quiet, 0.2)
    expect(s.travel_at('extpwr')).toBe(1)
    expect(s.ground_power()).toBe(true)
  })
  it('keeps the GND PWR groups off on the cart at AUTO: the displays, the HUD and the radar dark with the ac buses up (2.5.4.2)', () => {
    const s = cold()
    s.start_fresh('field'); s.step(1, quiet)
    expect([s.buses.ac, s.electrics.cart]).toEqual([true, true])
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([0, 0, 0])
    expect([s.symbology(), s.RADAR.unpowered]).toEqual([0, true])
    expect([1, 2, 3, 4].map((n) => [s.fed(n, 'a'), s.fed(n, 'b')])).toEqual([[false, false], [false, false], [false, false], [false, false]])
  })
  it('powers group A at A ON and groups A and B at B ON, switch by switch, from the placard (figure 2-10)', () => {
    const s = cold()
    s.start_fresh('field'); s.step(1, quiet)
    expect(s.GROUND).toEqual({ bon: 0, auto: 1, aon: 2 })
    s.press('travel.groundone', 1); s.step(2, quiet) // forward, to A ON: MC 1 and the left DDI
    expect([s.travel_at('groundone'), s.fed(1, 'a'), s.fed(1, 'b'), s.display_level('left'), s.display_level('right')]).toEqual([2, true, false, 1, 0])
    s.press('travel.groundtwo', -1); s.step(3, quiet) // aft, to B ON: the right DDI, the HUD, the radar, the INS and the AMPCD, and group B with them
    expect([s.travel_at('groundtwo'), s.fed(2, 'a'), s.fed(2, 'b'), s.display_level('right'), s.display_level('center'), s.RADAR.unpowered]).toEqual([0, true, true, 1, 1, false])
    expect(s.symbology()).toBeGreaterThan(0)
    expect([s.fed(3, 'a'), s.fed(4, 'a')]).toEqual([false, false]) // the others still at AUTO
  })
  it('holds a switch at ON only on external power: off the cart it returns to AUTO, and so do all of them when a generator comes on the line', () => {
    const s = cold()
    s.press('travel.groundthree', 1); s.step(1, quiet) // no cart: the solenoid has nothing to hold it with
    expect(s.travel_at('groundthree')).toBe(1)
    s.start_fresh('field'); s.step(2, quiet)
    s.press('travel.groundthree', 1); s.press('travel.groundfour', -1); s.step(3, quiet)
    expect([s.travel_at('groundthree'), s.travel_at('groundfour')]).toEqual([2, 0])
    s.step(4, running) // the engines turning: both generators on the line
    expect([s.travel_at('groundthree'), s.travel_at('groundfour'), s.electrics.cart]).toEqual([1, 1, false])
    expect([1, 2, 3, 4].every((n) => s.fed(n, 'a') && s.fed(n, 'b'))).toBe(true) // on the generators every group runs
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([1, 1, 1])
  })
  it('takes each system its power from its own placard group (figure 2-10)', () => {
    const wired: [string, RegExp][] = [
      ['1A MC1, 1B MC2', /function mc\(\)\{ const c=avionics\.computers\(mc_switch,buses\.ac,_mc\); c\.one=c\.one&&buses\.left&&fed\(1,"a"\); c\.two=c\.two&&buses\.right&&fed\(1,"b"\); return c; \}/],
      ['1A left DDI, 2A right DDI and AMPCD', /function display_level\(d\)\{[^\n]*\|\|!fed\(d==="left"\?1:2,"a"\)\|\|/],
      ['2A HUD', /function symbology\(\)\{ return buses\.ac&&fed\(2,"a"\)\?/],
      ['2A radar', /\tRADAR\.unpowered=!ac\|\|!fed\(2,"a"\); \}/],
      ['2A INS', /brake:parking, power:buses\.ac&&fed\(2,"a"\), computer:mc\(\)\.one,/],
      ['2B TACAN', /if\(!t\.on\|\|t\.air\|\|!fed\(2,"b"\)\|\|t\.channel!==SHIP\.tacan\.channel/],
      ['2B UHF', /return uhf\.one\.on&&buses\.essential&&fed\(2,"b"\)&&/],
      ['2B radar altimeter', /function radalt_inhibited\(\)\{ return emcon\|\|!radalt_on\|\|!buses\.ac\|\|!fed\(2,"b"\); \}/],
      ['2B data link and beacon', /link:!!o&&radios\.link\.on&&buses\.ac&&fed\(2,"b"\)&&!emcon, beacon:radios\.beacon\.on&&buses\.ac&&fed\(2,"b"\)&&!emcon,/],
      ['2B IFF', /identification\.step\(squawk,buses\.essential&&fed\(2,"b"\),/],
      ['2B IFF challenge', /identification\.challenging\(squawk,\{ power:buses\.ac&&fed\(2,"b"\), emission:emcon \}\)/],
      ['2B IFF reply', /identification\.replying\(squawk,\{ power:buses\.ac&&fed\(2,"b"\),/],
      ['2B Link 16', /function link_sense\(\)\{ return \{ power:buses\.ac&&fed\(2,"b"\),/],
      ['3A jammer', /function jammer_armed\(\)\{ return buses\.ac&&fed\(3,"a"\)&&suite\.jammer==="transmit"; \}/],
      ['3A jammer radiating', /const alarm=rwr_alarm\(\); return countermeasures\.radiating\(suite,alarm\.lock\|\|alarm\.missile,buses\.ac&&fed\(3,"a"\),sim_time\)/],
      ['3A jammer lights', /const alarm=rwr_alarm\(\), j=countermeasures\.lamps\(suite,alarm\.lock\|\|alarm\.missile,buses\.ac&&fed\(3,"a"\),/],
      ['3A RWR AI light', /function rwr_ai\(\)\{ if\(!\(suite\.receiver\.power&&buses\.ac&&fed\(3,"a"\)\)\) return 0;/], // the light, and the HUD view's row that repeats it
      ['3A anti-skid', /function guarded\(\)\{ return antiskid&&fed\(3,"a"\)&&!pulled&&!parking; \}/],
      ['4A intercom: voice alerts', /if\(!audio_voiced\(message\)\|\|!buses\.essential\|\|!fed\(4,"a"\)\|\|/],
      ['4A intercom: caution tone', /if\(toned&&!battery&&fed\(4,"a"\)&&/],
    ]
    for (const [name, re] of wired) expect(source, name).toMatch(re)
  })
  it('plugs the deck\'s cart in at the parking spot itself, wherever the jet stood when it was plugged in', () => {
    const s = cold()
    s.ownship.pos.x = 40 // a re-spot moves the jet after the cart is plugged in; the cart stands by the spot
    s.start_fresh('ship')
    expect(s.starter.cart).toEqual({ ship: true, a: 1000, b: -500 })
  })
  it('pulls the cable once the jet rolls more than 3 m on its wheels, on the field or the moving deck, and not before the core flies it', () => {
    const early = system({ grounded: false })
    early.start_fresh('field')
    early.ownship.pos.x = 10
    early.start(0, quiet, 0)
    expect(early.starter.cart).not.toBeNull() // a spawn still to be handed to the core
    for (const where of ['field', 'ship'] as const) {
      const s = cold()
      s.start_fresh(where)
      s.ownship.pos.x = 2.9
      s.start(0, quiet, 0)
      expect(s.starter.cart).not.toBeNull()
      s.ownship.pos.x = 3.1
      s.start(1, quiet, 1)
      expect(s.starter.cart).toBeNull()
      expect(s.ground_power()).toBe(false)
    }
  })
  it('opens the bus tie on a ground start with the parking brake off after the cart has powered the jet, and not with it set', () => {
    for (const parking of [false, true]) {
      const s = system({ grounded: true, parking })
      s.electrics.powered = false
      s.start_fresh('field')
      s.step(0, quiet)
      s.step(1, words({ spoolL: 0, rundownL: 1 }))
      expect(s.electrics.tie).toBe(parking)
    }
  })
  it('never reverts a cold jet, whose controls were never powered, to MECH ON', () => {
    const s = cold()
    s.electrics.battery = 'off'
    s.electrics.energised = false
    s.step(0, quiet)
    s.step(30, quiet)
    expect(s.electrics.mech).toBe(false)
    s.electrics.battery = 'on'
    s.step(31, quiet)
    s.electrics.battery = 'off'
    s.step(32, quiet)
    s.step(41, quiet)
    expect(s.electrics.mech).toBe(true) // once powered, a loss of the bus reverts it as ever
  })
  it('reads N2, oil, EGT and fuel flow below ground idle from the rundown', () => {
    const s = cold()
    expect(s.sub_idle(running, 0, 5000)).toBeNull()
    s.secured[0] = true
    const stopped = s.sub_idle(quiet, 0, 5000)
    expect(stopped).toMatchObject({ n2: 0, oil: 0, flow: 0 })
    expect(stopped.egt).toBeCloseTo(15, 6) // the air's
    const cranked = s.sub_idle(words({ rundownL: 0.6 }), 0, 5000)
    expect(cranked.n2).toBeCloseTo(26, 6)
    expect(cranked.flow).toBe(0)
    expect(cranked.egt).toBeLessThan(30) // a cranked engine's air, a few degrees over the day's
    s.secured[0] = false
    const lighting = s.sub_idle(words({ rundownL: 0.4 }), 0, 5000)
    expect(lighting.flow).toBe(400)
    expect(lighting.egt).toBeGreaterThan(450) // the light-off's rise, over idle half way
    expect(lighting.egt).toBeLessThan(560)
    const idle = s.sub_idle(words({ rundownL: 1e-6 }), 0, 5000)
    expect(idle.n2).toBeCloseTo(65, 3)
    expect(idle.egt).toBeCloseTo(450, 0)
    expect(idle.oil).toBeCloseTo(55, 3)
    expect(s.sub_idle(words({ rundownL: 0.4 }), 0, 0).flow).toBe(0) // dry tanks: no light
  })
})

describe('the display and lights knobs (#11, #23, #115)', () => {
  it('leave the pre-flight\'s levels until turned, a fifth of the throw a click, clockwise brighter', () => {
    const day = system(), night = system({ tod: 'night' })
    expect(['instrument', 'consoles', 'flood', 'warn', 'symbology'].map((k) => day.knob_level(k))).toEqual([0.22, 0, 0, 1, 1])
    expect(['instrument', 'consoles', 'flood', 'warn'].map((k) => night.knob_level(k))).toEqual([0.62, 1, 1, 0.7])
    day.press('knob.instrument', 1)
    expect(day.knob_level('instrument')).toBeCloseTo(0.42, 6)
    day.press('knob.instrument', -1); day.press('knob.instrument', -1); day.press('knob.instrument', -1)
    expect(day.knob_level('instrument')).toBe(0)
    for (let i = 0; i < 8; i++) day.press('knob.consoles', 1)
    expect(day.knob_level('consoles')).toBe(1)
  })

  it('set the interior lights from INST PNL, CONSOLES, FLOOD and WARN/CAUT, the lenses in NITE\'s low range only', () => {
    const s = system({ tod: 'night' })
    s.press('knob.flood', -1); s.press('knob.warn', -1); s.lighting_set()
    expect([s.lighting.flood, s.lighting.warn]).toEqual([0.8, expect.closeTo(0.45, 6)]) // WARN/CAUT from 0.7 to 0.5 of the low range
    s.unpowered = true; s.lighting_set()
    expect([s.lighting.instrument, s.lighting.consoles, s.lighting.flood]).toEqual([0, 0, 0])
    const day = system(); day.press('knob.warn', -1); day.lighting_set()
    expect(day.lighting.warn).toBe(1)
  })

  it('light the floods and the chart light from FLOOD at COCKPIT, and the chart light alone at CHART (2.6.2.5)', () => {
    const s = system({ tod: 'night' })
    s.press('knob.flood', -1); s.lighting_set()
    expect([s.travel_at('floodswitch'), s.lighting.flood, s.lighting.chart]).toEqual([1, 0.8, 0.8]) // the pre-flight leaves it at COCKPIT
    s.press('travel.floodswitch', 0); s.lighting_set()
    expect([s.travel_at('floodswitch'), s.lighting.flood, s.lighting.chart]).toEqual([0, 0, 0.8])
    s.unpowered = true; s.lighting_set()
    expect([s.lighting.flood, s.lighting.chart]).toEqual([0, 0]) // both generators gone takes the chart light too
  })

  it('take each DDI off with its own side\'s ac bus, the AMPCD staying on either (FO-8)', () => {
    const s = system({ grounded: true, parking: false })
    s.step(0, running); s.step(1, stopped); s.step(2, words({ spoolL: 0 })) // a ground start that opened the bus tie, the left generator not turning
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([0, 1, 1])
    s.step(3, words({ spoolR: 0 }))
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([1, 0, 1])
  })

  it('light each DDI from its selector and BRT knob, the AMPCD from its OFF/BRT knob and NGT/DAY rocker, none without ac power', () => {
    const s = system()
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([1, 1, 1])
    s.press('display.left.mode', -1)
    expect(s.displays.left.mode).toBe('night')
    expect(s.display_level('left')).toBeCloseTo(0.45, 6)
    s.press('display.left.mode', -1)
    expect(s.display_level('left')).toBe(0) // OFF
    s.press('display.left.mode', 1); s.press('display.left.mode', 1); s.press('display.left.mode', 1); s.press('display.left.mode', 1)
    expect(s.displays.left.mode).toBe('day')
    for (let i = 0; i < 6; i++) s.press('display.right.brt', -1)
    expect(s.display_level('right')).toBeCloseTo(0.3, 6) // a DDI's BRT is no off switch
    for (let i = 0; i < 6; i++) s.press('display.center.brt', -1)
    expect(s.display_level('center')).toBe(0) // the AMPCD's is
    s.press('display.center.brt', 1); s.press('display.center.mode', -1)
    expect(s.displays.center.mode).toBe('night')
    expect(s.display_level('center')).toBeCloseTo(0.45 * (0.3 + 0.7 * 0.2), 6)
    s.buses = { ac: false, essential: true }
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([0, 0, 0])
  })

  it('set each display\'s contrast from its own control, a DDI\'s lower right knob and the AMPCD\'s lower right rocker, a fifth a click (#132)', () => {
    const s = system()
    expect(['left', 'right', 'center'].map((d) => s.display_contrast(d))).toEqual([1, 1, 1])
    s.press('display.left.contrast', -1)
    expect(s.displays.left.contrast).toBe(0.8)
    expect(s.display_contrast('left')).toBeCloseTo(0.25 + 0.75 * 0.8, 9)
    for (let i = 0; i < 6; i++) s.press('display.right.contrast', -1)
    expect(s.display_contrast('right')).toBe(0.25) // the bottom stop: faint, never blank
    s.press('display.center.contrast', -1); s.press('display.center.contrast', -1); s.press('display.center.contrast', 1)
    expect(s.displays.center.contrast).toBe(0.8)
    expect([s.displays.left.brt, s.displays.right.brt, s.displays.center.brt, s.displays.center.mode]).toEqual([1, 1, 1, 'day']) // the brightness and the mode untouched
    expect(['left', 'right', 'center'].map((d) => s.display_level(d))).toEqual([1, 1, 1])
    s.press('display.left.contrast', 1); s.press('display.left.contrast', 1)
    expect(s.displays.left.contrast).toBe(1) // the top stop
    expect(source).toMatch(/for\(const d of Object\.values\(displays\)\)\{ d\.brt=1; d\.contrast=1; \}/) // and a new flight's at the top
  })

  it('set the HUD\'s brightness selector, NIGHT the lower range; step the video and ADF switches; and turn BLK LVL and BAL from 12 o\'clock (#139)', () => {
    const s = system()
    expect(s.hud_panel).toEqual({ range: 'day', video: 'off' })
    s.press('hud.range', 1)
    expect(s.hud_panel.range).toBe('night') // two positions: either button throws it
    expect(s.symbology()).toBeCloseTo(0.45, 9)
    s.press('knob.symbology', -1)
    expect(s.symbology()).toBeCloseTo(0.45 * 0.8, 9) // the knob within the NIGHT range
    s.press('hud.range', -1)
    expect([s.hud_panel.range, s.symbology()]).toEqual(['day', 0.8])
    const video: string[] = []
    for (const d of [1, 1, 1, -1, -1, -1]) { s.press('hud.video', d); video.push(s.hud_panel.video) }
    expect(video).toEqual(['video', 'polarity', 'polarity', 'video', 'off', 'off']) // up toward W/B, held at its ends
    const finder: string[] = []
    for (const d of [1, 1, -1, -1, -1]) { s.press('finder', d); finder.push(s.finder) }
    expect(finder).toEqual(['one', 'one', 'off', 'two', 'two']) // up toward 1
    expect([s.knob_level('black'), s.knob_level('balance')]).toEqual([0.5, 0.5])
    s.press('knob.black', 1); s.press('knob.balance', -1); s.press('knob.balance', -1); s.press('knob.balance', -1)
    expect([s.knob_level('black'), s.knob_level('balance')]).toEqual([0.7, 0])
    expect(source).toMatch(/Object\.assign\(hud_panel,\{ range:"day", video:"off" \}\); finder="off";/) // and a new flight's: DAY, video OFF, ADF OFF
  })

  it('dim the HUD from SYM BRT, off at its stop and without ac power', () => {
    const s = system()
    expect(s.symbology()).toBe(1)
    for (let i = 0; i < 5; i++) s.press('knob.symbology', -1)
    expect(s.symbology()).toBe(0)
    s.press('knob.symbology', 1); s.buses = { ac: false, essential: true }
    expect(s.symbology()).toBe(0)
    expect(source.match(/hctx\.globalAlpha=sym;/g)?.length).toBe(4) // the velocity vector's block, the A/A symbology, the cluster and the helmet's crosses on the HUD
  })

  it('dim the AoA indexer from its knob, dark without ac power (2.13.4.8.7)', () => {
    expect(source).toMatch(/const glow=buses\.ac\?knob_level\("indexer"\):0;/)
    expect(source).toMatch(/ind\.bands=\{ slow:lit&&alpha>=8\.8,/)
    expect(source).toMatch(/ind\.slow\.opacity = ind\.bands\.slow\?glow:0;/)
  })

  it('dark the azimuth indicator without ac power', () => {
    expect(source).toMatch(/if\(u\.rwr\) u\.rwr\.mesh\.material\.color\.setScalar\(buses\.ac&&fed\(3,"a"\)&&suite\.receiver\.power\?1:0\);/) // and with the control indicator's POWER off (#9)
  })

  it('light the UFC and the IFEI from their BRT knobs, the IFEI\'s under NITE only', () => {
    expect(source).toMatch(/if\(u\.ufc\) u\.ufc\.mesh\.material\.color\.setScalar\(buses\.ac&&fed\(2,"b"\)\?0\.3\+0\.7\*knob_level\("ufc"\):0\);/)
    expect(source).toMatch(/if\(u\.ifei\) u\.ifei\.mesh\.material\.color\.setScalar\(buses\.ac\?\(lighting\.mode==="nite"\?0\.3\+0\.7\*knob_level\("ifei"\):1\):0\);/)
  })
})

describe('the ECS and the fire and bleed air test (#14, #17, #22)', () => {
  it('opens each primary bleed valve with the BLEED AIR knob, L OFF, NORM, R OFF and OFF clockwise, and neither without ac power', () => {
    const s = system()
    const open = () => [s.bleed_open(0), s.bleed_open(1)]
    expect(open()).toEqual([true, true])
    s.press('bleed', -1); expect(open()).toEqual([false, true]) // L OFF
    s.press('bleed', 1); s.press('bleed', 1); expect(open()).toEqual([true, false]) // R OFF
    s.press('bleed', 1); expect(open()).toEqual([false, false]) // OFF
    s.press('bleed', 1); expect(s.ecs.bleed).toBe(3) // its stop
    s.ecs.bleed = 1; s.buses = { ac: false, essential: true }
    expect(open()).toEqual([false, false])
  })

  it('tests the loops four seconds, closing both valves, which reopen only through OFF to NORM with ac power (2.14.5)', () => {
    const s = system()
    s.at(10); s.press('fire.test', 1)
    expect([s.fire_testing(), s.fire_test.loop, s.ecs.valves]).toEqual([true, 1, [false, false]])
    s.at(13.9); expect(s.fire_testing()).toBe(true)
    s.at(14); expect(s.fire_testing()).toBe(false)
    s.press('bleed', 1); s.press('bleed', -1) // R OFF and back: not through OFF
    expect(s.ecs.valves).toEqual([false, false])
    s.buses = { ac: false, essential: true }
    s.press('bleed', 1); s.press('bleed', 1); s.press('bleed', -1); s.press('bleed', -1) // through OFF without ac power
    expect(s.ecs.valves).toEqual([false, false])
    s.buses = { ac: true, essential: true }
    s.press('bleed', 1); s.press('bleed', 1); s.press('bleed', -1); s.press('bleed', -1)
    expect(s.ecs.valves).toEqual([true, true])
    const dead = system(); dead.buses = { ac: false, essential: false }
    dead.press('fire.test', -1)
    expect(dead.ecs.valves).toEqual([true, true]) // no power, no test
  })

  it('pressurises the cockpit on figure 2-37\'s schedule with bleed air from a turning engine, and holds it at the aircraft\'s altitude without', () => {
    const s = system()
    expect([0, 11000, 20000, 24000, 32000, 40000].map((f) => s.cabin_altitude(f, true))).toEqual([-2300, 8000, 8000, 8000, 11900, 15800])
    expect(s.cabin_altitude(5000, true)).toBeCloseTo(-2300 + 5000 * 10300 / 11000, 6)
    expect(s.cabin_altitude(30000, false)).toBe(30000)
    expect(s.pressurized(running)).toBe(true)
    expect(s.pressurized(stopped)).toBe(false)
    s.press('bleed', -1) // L OFF
    expect(s.pressurized(words({ spoolR: 0 }))).toBe(false) // the left valve shut, the right engine stopped
    expect(s.pressurized(words({ spoolL: 0 }))).toBe(true)
  })

  it('moves the cockpit\'s altitude toward the schedule at 5,000 ft a minute', () => {
    const s = system()
    const high = words({ metres: 30000 / 3.281 })
    s.cabin_step(high, 0)
    expect(s.cabin).toBeCloseTo(s.cabin_altitude(30000, true), 6)
    s.press('bleed', -1); s.press('bleed', 1); s.press('bleed', 1); s.press('bleed', 1) // OFF: no bleed air
    s.cabin_step(high, 60)
    expect(s.cabin).toBeCloseTo(s.cabin_altitude(30000, true) + 5000, 6)
  })

  it('draws the cockpit altimeter 0 at the bottom, 30 at the top, 6° a thousand clockwise to 50 (FO-5 item 39)', () => {
    const needle = (feet: number) => {
      const lines: number[][] = []; let at = [0, 0]
      const x = new Proxy({}, { get: (_t, k) => k === 'moveTo' ? (a: number, b: number) => { at = [a, b] } : k === 'lineTo' ? (a: number, b: number) => lines.push([...at, a, b]) : () => {}, set: () => true })
      new Function('THREE', 'x', 'feet', `const D2R=Math.PI/180; ${lift('face_context')} ${lift('cabin_draw')} cabin_draw({ canvas:{ getContext:()=>x }, tex:{}, scale:1 },feet);`)(THREE, x, feet)
      const l = lines[lines.length - 1]; return [Math.round(l[2]), Math.round(l[3])]
    }
    expect(needle(0)).toEqual([80, 150])
    expect(needle(30000)).toEqual([80, 10])
    expect(needle(15000)).toEqual([10, 80])
    expect(needle(90000)).toEqual(needle(50000))
  })

  it('shows the fire test on the FIRE and BLEED lights, the BLD OFF cautions and the fire voices', () => {
    expect(source).toMatch(/lamp_set\(l\.fireL,own_burn\[0\]>0\|\|own_burning\|\|loop\); lamp_set\(l\.fireR,own_burn\[1\]>0\|\|own_burning\|\|loop\); lamp_set\(l\.apufire,loop\); lamp_set\(l\.bleedL,loop\); lamp_set\(l\.bleedR,loop\);/)
    expect(source).toMatch(/if\(fire_testing\(\)\)\{ active\.add\("ENGINE FIRE LEFT"\); active\.add\("ENGINE FIRE RIGHT"\); \}/)
  })
})

// The caption lines cautions_update adds for the panel systems, run against stand-ins.
function captions(c: { batt?: boolean; left?: boolean; right?: boolean; mech?: boolean; seat?: boolean }): string[] {
  const lines = /\n\tif\(battery_switch\(\)\) captions\.push\("BATT SW"\);[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!lines) throw new Error('panel captions not found in engine.ts')
  return new Function('c', `const captions=[], battery_switch=()=>!!c.batt, check_seat=()=>!!c.seat, bleed_open=(side)=>side===0?!c.left:!c.right, electrics={ mech:!!c.mech }; ${lines} return captions;`)(c) as string[]
}
// check_seat: CK SEAT's condition (2.15.3.5.1, #112) - the right throttle at MIL or above,
// weight on the wheels and the seat not armed.
function seat(c: { armed?: boolean; grounded?: boolean; throttle?: number; secured?: boolean }): boolean {
  return new Function('c', `let seat_armed=c.armed??true; const ownship={ grounded:c.grounded??true, throttle:c.throttle??1 }, secured=[false,!!c.secured];
    ${lift('check_seat')}
    return check_seat();`)(c) as boolean
}
describe('the panel systems\' cautions', () => {
  it('raise BATT SW, L BLD OFF, R BLD OFF and MECH ON on their conditions (2.5.3.3, 2.16.1.3, 2.8.2.10)', () => {
    expect(captions({})).toEqual([])
    expect(captions({ batt: true, left: true, right: true, mech: true })).toEqual(['BATT SW', 'L BLD OFF', 'R BLD OFF', 'MECH ON'])
    expect(captions({ right: true })).toEqual(['R BLD OFF'])
    expect(captions({ seat: true })).toEqual(['CHECK SEAT'])
  })

  it('raises CHECK SEAT with the seat safe on the wheels at MIL, and not armed, airborne, below MIL or with the right engine secured', () => {
    expect(seat({ armed: false })).toBe(true)
    expect(seat({ armed: true })).toBe(false)
    expect(seat({ armed: false, grounded: false })).toBe(false)
    expect(seat({ armed: false, throttle: 0.9 })).toBe(false)
    expect(seat({ armed: false, secured: true })).toBe(false)
  })
})

// The trim reset in a match (#139): the wire sample is built after the core's step has cleared the reset flag, so
// the reset is owed to the server from its own latch until a datagram has carried it.
describe('the trim reset in a match', () => {
  it('owes the reset to the server in a match, and to nobody in single player', () => {
    const match = system({ grounded: true, multiplayer: true })
    match.press('trim.takeoff', 0)
    expect([match.reset, match.owed]).toEqual([true, true])
    const alone = system({ grounded: true })
    alone.press('trim.takeoff', 0)
    expect([alone.reset, alone.owed]).toEqual([true, false])
  })
  it('is raised the one way from the key, the T/O TRIM button and a stick button', () => {
    expect(source).toMatch(/if\(ch===key_of\("trim\.reset"\)\)\{ trim_reset\(\); \}/)
    expect(source).toMatch(/case "trim\.takeoff": if\(ownship\.grounded\)\{ trim_reset\(\); rudder_trim=0;/)
    expect(source).toMatch(/else if\(action==="gear\.emergency"\) pit_press\("gear\.emergency",0\); else trim_reset\(\); \}/)
    expect(source.match(/reset_flag=true/g)).toHaveLength(1) // trim_reset's own, and nowhere around it
    expect(source).toMatch(/\nfunction trim_reset\(\)\{ reset_flag=true; reset_owed=MULTIPLAYER; \}/)
  })
  it('sends the latch, and pays it with the datagram that carries it', () => {
    expect(source).toMatch(/lean:input\.lean\|\|0, reset:reset_owed, onspeed:onspeed_owed,/)
    expect(source).toMatch(/if\(sequence>0\)\{ [^}]*reset_owed=false; \}/)
    expect(source).toMatch(/if\(flight_steps\.value>0\)\{ launch_flag=false; reset_flag=false;/) // the core's own edge, cleared once it has stepped
  })
})

describe('the FCS panel (#19)', () => {
  it('trims the rudder a quarter of the way to a stop a click, and T/O TRIM centres it and re-datums the trim on the wheels only', () => {
    const s = system()
    s.press('rudder.trim', 1); s.press('rudder.trim', 1)
    expect(s.rudder).toBe(0.5)
    for (let i = 0; i < 6; i++) s.press('rudder.trim', 1)
    expect(s.rudder).toBe(1)
    s.press('trim.takeoff', 0)
    expect([s.rudder, s.reset]).toEqual([1, false]) // airborne: nothing
    s.ownship.grounded = true; s.press('trim.takeoff', 0)
    expect([s.rudder, s.reset, s.owed]).toEqual([0, true, false]) // single player: no server to tell
    expect(source).toMatch(/hotas\.pedals=Math\.abs\(py\)>Math\.abs\(key_axes\.yaw\)\?py:key_axes\.yaw;\n\tinput\.yaw=THREE\.MathUtils\.clamp\(hotas\.pedals\+rudder_trim\*RUDDER_TRIM,-1,1\);/)
  })

  it('times the T/O TRIM and FCS RESET presses for their advisories, and notes the failures a reset leaves standing', () => {
    const s = system()
    s.at(40); s.press('trim.takeoff', 0)
    expect(s.buttons.trim).toBe(-Infinity) // airborne: the button trims nothing, and advises nothing
    s.ownship.grounded = true; s.at(41); s.press('trim.takeoff', 0)
    expect(s.buttons.trim).toBe(41)
    s.step(42, running); s.at(50); s.press('fcs.reset', 1)
    expect([s.buttons.reset, s.buttons.jams, s.buttons.standing]).toEqual([50, 0, false]) // nothing failed: a clean reset
    s.out = { jams: 2 }; s.at(60); s.press('fcs.reset', 1)
    expect([s.buttons.reset, s.buttons.jams, s.buttons.standing]).toEqual([60, 2, true]) // two channels still failed: the caution comes off for those two
    s.buses = { ac: false, essential: false }; s.at(70); s.press('fcs.reset', 1)
    expect(s.buttons.reset).toBe(60) // no power, no reset
  })

  it('crosses PROC 1 and 3 with the ATT switch at STBY, up toward INS', () => {
    const s = system()
    expect(s.reference).toBe('auto')
    s.press('attitude', 1); expect(s.reference).toBe('ins')
    s.press('attitude', -1); s.press('attitude', -1); s.press('attitude', -1); expect(s.reference).toBe('stby')
  })
})

describe('the fuel panel (#18)', () => {
  it('steps each EXT TANKS switch STOP, NORM, ORIDE, up toward ORIDE, and sends both to the core', () => {
    const s = system()
    s.press('transfer.wing', 1); s.press('transfer.wing', 1)
    s.press('transfer.centre', -1); s.press('transfer.centre', -1)
    expect(s.transfer).toEqual({ wing: 1, centre: -1 })
    expect(source).toMatch(/emergency:gear_emergency, mechanical:!MULTIPLAYER&&mechanical\(\), spin:spin_switch==="rcvy", transfer:\[transfer\.wing,transfer\.centre\],/)
    expect(source).toMatch(/emergency:gear_emergency, mechanical:c\?c\.mechanical:false, spin:spin_switch==="rcvy", uncooled:uncooled\(\), wing:transfer\.wing, centre:transfer\.centre,/)
  })

  it('holds the wings\' fuel under INTR WING\'s INHIBIT and gives it back at NORM at the transfer rate', () => {
    const s = system()
    s.press('wing.inhibit', 0)
    expect(s.inhibit).toBe(true)
    s.wing_step(10810, 1)
    expect(s.held).toBe(1160)
    s.wing_step(9000, 1)
    expect(s.held).toBe(1160) // the fuselage tanks gave the 1,810 lb
    s.press('wing.inhibit', 0)
    s.wing_step(9000, 10)
    expect(s.held).toBe(1160 - 150)
    s.wing_step(9000, 100)
    expect(s.held).toBeNull() // back to NORM's order: at 9,000 lb the wings are empty
  })
  it('tells the core what the wings hold, in whole kilograms, and nothing at NORM (#130)', () => {
    const s = system()
    expect(s.wing_kept()).toBe(0)
    s.press('wing.inhibit', 0)
    s.wing_step(10810, 1)
    expect(s.wing_kept()).toBe(526) // 1,160 lb, both wings full
    s.wing_step(400, 1)
    expect(s.wing_kept()).toBe(181) // all that is aboard is in the wings: 400 lb
    s.press('wing.inhibit', 0)
    s.wing_step(9000, 10); s.wing_step(9000, 100)
    expect(s.wing_kept()).toBe(0)
  })
})

describe('the emergency gear extension (#128)', () => {
  it('turns and pulls the handle once, drawing one application from the brake accumulator, and locks it where it is', () => {
    const s = system()
    s.press('gear.emergency', 0)
    expect(s.emergency).toBe(true)
    expect(s.accumulator).toBeCloseTo(3000 / (1 + 3000 / 80000), 6)
    s.press('gear.emergency', 0)
    expect(s.accumulator).toBeCloseTo(3000 / (1 + 3000 / 80000), 6)
    s.press('gear', -1)
    expect(s.ownship.gearTarget).toBe(1) // the handle is locked out, UP where it was
  })

  it('reaches it by a middle click on the handle or an unbound key, both in the key settings', () => {
    expect(source).toMatch(/const s=pit_target\(e\); if\(s&&s\.name==="ruddertrim"\) pit_press\("trim\.takeoff",0\); else if\(s&&s\.name==="gearlever"\) pit_press\("gear\.emergency",0\);/)
    expect(source).toMatch(/if\(ch===key_of\("gear\.emergency"\)&&!playback\) pit_press\("gear\.emergency",0\);/)
    expect(source).toMatch(/if\(action==="view"\|\|action==="trim\.reset"\|\|action==="gear\.emergency"\)/)
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'gear\.emergency': 'None',/)
    const dialog = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(dialog.match(/id: 'gear\.emergency',\s*label: msg`Emergency gear extension`,\s*group: 'landing'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'gear\.emergency',/.test(dialog)).toBe(true)
  })

  it('draws the handle turned 90° clockwise about its shaft and then pulled 1.5 in', () => {
    const lines = /\n\tif\(st===ownship&&g\.userData\.handle&&g\.userData\.handle\.length\)\{[\s\S]*?HANDLE\.pull\); \} \}\n/.exec(source)?.[0] ?? ''
    const consts = /\nconst HANDLE=\{[^\n]*\nconst HANDLE_TURN=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(lines).not.toBe('')
    const pose = (pulled: boolean, seconds: number) => new Function('THREE', 'pulled', 'seconds', `${consts} let emergency_travel=0; const gear_emergency=pulled, ownship={}, st=ownship;
      const lever=new THREE.Object3D(), g={ userData:{ handle:[lever] } };
      for(let t=0;t<seconds;t+=0.05){ const dt=0.05; ${lines} }
      return { travel:emergency_travel, q:lever.quaternion.toArray(), p:lever.position.toArray(), axis:HANDLE.axis.toArray(), centre:HANDLE.centre.toArray() };`)(THREE, pulled, seconds)
    const out = pose(true, 1)
    expect(out.travel).toBe(1)
    const q = new THREE.Quaternion().fromArray(out.q), axis = new THREE.Vector3().fromArray(out.axis)
    expect(q.angleTo(new THREE.Quaternion())).toBeCloseTo(Math.PI / 2, 6)
    expect(new THREE.Vector3(q.x, q.y, q.z).normalize().dot(axis)).toBeCloseTo(-1, 6) // clockwise seen from the grip end
    const along = (o: { q: number[]; p: number[]; centre: number[] }) => {   // how far the grip has come out along its shaft
      const turn = new THREE.Quaternion().fromArray(o.q), centre = new THREE.Vector3().fromArray(o.centre)
      return new THREE.Vector3().fromArray(o.p).add(centre.clone().applyQuaternion(turn)).sub(centre).dot(axis)
    }
    expect(along(out)).toBeCloseTo(0.038, 6) // the shaft stays put and the grip comes out along it
    expect(along(pose(true, 0.2))).toBeCloseTo(0, 6) // the turn comes first
    expect(pose(false, 1).travel).toBe(0)
  })
})

describe('the prefixed clicks', () => {
  it('turn their knob, display or travel-only control and nothing else', () => {
    const s = system()
    s.at(5)
    for (const action of ['knob.instrument', 'display.left.mode', 'display.center.brt', 'travel.crank']) s.press(action, 1)
    expect([s.sari, s.radalt]).toEqual([-Infinity, -Infinity]) // no fall through into the test switches' cases
  })
})

describe('the clock and the travel-only controls (#16, #17, #22, #25, #129)', () => {
  it('starts, stops and resets the elapsed time hand from its knob', () => {
    const s = system()
    s.at(10); s.press('clock', 0)
    s.at(70); expect(s.clock_elapsed()).toBe(60)
    s.press('clock', 0); s.at(100); expect(s.clock_elapsed()).toBe(60)
    s.press('clock', 0); expect(s.clock_elapsed()).toBe(0)
    expect(source).toMatch(/ck\.mesh\.quaternion\.copy\(ck\.base\)\.multiply\(CLOCK_TURN\.setFromAxisAngle\(CLOCK_AXIS,-clock_elapsed\(\)\/3600\*Math\.PI\*2\)\);/)
  })

  it('throw a switch a position a click from where the pre-flight leaves it, without passing its stops', () => {
    const s = system()
    expect([s.travel_at('crank'), s.travel_at('apu'), s.travel_at('groundone')]).toEqual([1, 0, 1])
    s.press('travel.crank', 1); s.press('travel.crank', 1)
    expect(s.thrown.crank).toBe(2)
    for (let i = 0; i < 4; i++) s.press('travel.crank', -1)
    expect(s.thrown.crank).toBe(0)
  })

  it('give every travel-only control a rig entry on the travel drive', () => {
    const s = system()
    for (const name of Object.keys(s.TRAVEL)) expect(rig, name).toMatch(new RegExp(`name:"${name}",\\s+track:/[^\\n]*drive:"travel"`))
  })

  it('come back to the pre-flight\'s positions on a fresh jet', () => {
    expect(source).toMatch(/for\(const k of Object\.keys\(knobs\)\) knobs\[k\]=null; for\(const k of Object\.keys\(thrown\)\) delete thrown\[k\];/)
    expect(source).toMatch(/gear_emergency=false; emergency_travel=0; transfer\.wing=transfer\.centre=0; wing_inhibit=false; wing_held=null; systems_at=null; cabin_feet=null; spin_up=false;/)
    expect(source).toMatch(/ecs\.bleed=1; ecs\.valves=\[true,true\]; ecs\.through=false; fire_test\.at=-Infinity; rudder_trim=0; reference="auto";/)
  })
})

// The rig's drives for the panel's switches: each state to its clip fraction,
// the clips measured on the model (the toggles run aft to forward and down to up).
function drive(name: string, setup: string, entry = name): number {
  const cases = /\n\t\tcase "warncaut": f=knob_level\("warn"\); break;[\s\S]*?\n\t\tcase "travel": [^\n]*\n/.exec(source)?.[0] ?? ''
  if (!cases) throw new Error('panel drives not found in engine.ts')
  const detents = /\nconst BLEED_DETENTS=[^\n]*\n/.exec(source)?.[0] ?? ''
  return new Function(`const knob_level=()=>0.5, sim_time=10, glance=10, r={ name:${JSON.stringify(entry)} }; let reference="auto", rudder_trim=0;
    const electrics={ battery:"on", switches:[true,true] }, ecs={ bleed:1 }, fire_test={ at:-Infinity, loop:0 }, transfer={ wing:0, centre:0 }, thrown={}, TRAVEL={ crank:3, apu:2 }, TRAVEL_REST={ crank:1 };
    const travel_at=(n)=>thrown[n]??TRAVEL_REST[n]??0; ${detents} ${setup} let f; switch(${JSON.stringify(name)}){ ${cases} } return f;`)() as number
}
describe('the panel\'s switches on the model', () => {
  it('put BATT, the GEN switches, ATT and EXT TANKS where FO-5 has their positions', () => {
    expect(['on', 'off', 'oride'].map((b) => drive('battery', `electrics.battery="${b}";`))).toEqual([1, 0.5, 0])
    expect([drive('genleft', ''), drive('genleft', 'electrics.switches[0]=false;')]).toEqual([1, 0])
    expect(['ins', 'auto', 'stby'].map((a) => drive('attswitch', `reference="${a}";`))).toEqual([1, 0.5, 0])
    expect([1, 0, -1].map((t) => drive('wingtanks', `transfer.wing=${t};`))).toEqual([1, 0.5, 0])
    expect(drive('centretank', 'transfer.centre=1;')).toBe(1)
  })

  it('turn BLEED AIR to its detents, RUD TRIM about its neutral, FIRE TEST out of NORM while it runs, and travel from the rests', () => {
    expect([0, 1, 2, 3].map((k) => drive('bleed', `ecs.bleed=${k};`))).toEqual([0, 0.3075, 0.653, 0.92])
    expect([drive('ruddertrim', ''), drive('ruddertrim', 'rudder_trim=1;'), drive('ruddertrim', 'rudder_trim=-1;')]).toEqual([0.5, 0.646, expect.closeTo(0.354, 6)])
    expect([drive('firetest', ''), drive('firetest', 'fire_test.at=8; fire_test.loop=1;'), drive('firetest', 'fire_test.at=8; fire_test.loop=-1;')]).toEqual([0.5, 1, 0])
    expect([drive('travel', '', 'crank'), drive('travel', '', 'apu'), drive('travel', 'thrown.crank=2;', 'crank')]).toEqual([0.5, 0, 1])
  })
})

describe('the spin recovery display (#12, figure 2-14)', () => {
  const run = (frames: number[][], switches: string[] = []) => new Function('STATE', 'frames', 'switches', `let spin_up=false, ddi_dirty=false, spin_switch="norm"; const ddi_state={ left:{ menu:"" }, right:{ menu:"" }, center:{ menu:"" } };
    ${lift('spin_step')} const seen=[]; frames.forEach((out,k)=>{ spin_switch=switches[k]||"norm"; spin_step(out); seen.push([spin_up,ddi_state.left.menu,ddi_state.right.menu,ddi_state.center.menu]); }); return seen;`)(STATE, frames, switches) as [boolean, string, string, string][]
  it('comes up on both DDIs with the core\'s direction or its latch, and hands them the MENU display when the spin ends', () => {
    const seen = run([words(), words({ spin: -1 }), words({ spin: -1, recovery: 1 }), words({ recovery: 1 }), words()])
    expect(seen.map((s) => s[0])).toEqual([false, true, true, true, false])
    expect(seen[4].slice(1)).toEqual(['tac', 'tac', ''])
    expect(source).toMatch(/if\(spin_up&&display!=="center"\)\{ spin_draw\(x,last_out\|\|\[\]\); return; \}/)
  })
  it('comes up too with the SPIN switch at RCVY, the core not spinning, and goes when it is put back to NORM (#141, 2.8.5.6)', () => {
    expect(run([words(), words(), words()], ['norm', 'rcvy', 'norm']).map((s) => s[0])).toEqual([false, true, false])
  })

  it('draws SPIN MODE, the arrow with STICK over LEFT or RIGHT, ENGAGED once latched, the boxed airspeed and altitude and the AOA', () => {
    const draw = (out: number[]) => {
      const text: [string, number, number][] = [], rects: number[][] = []
      const x = new Proxy({}, { get: (_t, k) => k === 'fillText' ? (s: string, a: number, b: number) => text.push([String(s), a, b]) : k === 'strokeRect' ? (...r: number[]) => rects.push(r) : k === 'measureText' ? (s: string) => ({ width: 10 * String(s).length }) : () => {}, set: () => true })
      new Function('STATE', 'x', 'out', `const D2R=Math.PI/180, ownship={}; ${lift('spin_draw')}\n spin_draw(x,out);`)(STATE, x, out) // no height over the sea yet: the core's own
      return { text, rects }
    }
    const left = draw(words({ spin: -1, cas: 120 / 1.944, metres: 21500 / 3.281, alpha: 23.5 * Math.PI / 180 }))
    const said = left.text.map((t) => t[0])
    expect(said).toEqual(expect.arrayContaining(['SPIN MODE', 'STICK', 'LEFT', '120', '21500', 'α 23.5']))
    expect(said).not.toContain('ENGAGED')
    expect(left.text.find((t) => t[0] === 'LEFT')![1]).toBeLessThan(256)
    expect(left.rects).toHaveLength(2) // the airspeed and the altitude boxed
    const right = draw(words({ spin: 1, recovery: 1 }))
    expect(right.text.map((t) => t[0])).toEqual(expect.arrayContaining(['SPIN MODE', 'ENGAGED', 'RIGHT']))
    expect(right.text.find((t) => t[0] === 'RIGHT')![1]).toBeGreaterThan(256)
  })
})

// The pilot figure is a separate static mesh posed for another cockpit: its right hand holds a stick of its
// own 15 cm behind the jet's (#114). In the cockpit view the figure is not drawn - head, arms and body - and
// the jet's own stick is, wherever the head looks; it stands 15 cm further aft than the model places it, and
// throws 3 inches at the grip each way (NATOPS 11.1.7), so full forward stick stays clear of the panel.
describe('the pilot and the stick in the cockpit view', () => {
  const hidden = /\n\t\tcockpitHide:(\/[^,]*\/),/.exec(source)?.[1] ?? ''
  it('hides the figure\'s head, arms and body in the cockpit view, and only those', () => {
    expect(hidden).not.toBe('')
    const re = new Function(`return ${hidden};`)() as RegExp
    for (const name of ['Pilot_Head_769', 'Object_1357', 'Object_1369']) expect(re.test(name), name).toBe(true)
    for (const name of ['Control_Column_380', 'Stick_ForeAft_Action_AN_Base_382', 'lever_throttle0_580', 'lever_throttle1_586', 'F14_Pilot_Body_770']) expect(re.test(name), name).toBe(false)
  })
  it('draws the figure in every other view, and hides it again in the cockpit', () => {
    const run = new Function(`const cfg={ view:"cockpit" }, nodes=[{ visible:true },{ visible:true },{ visible:true }], ownship={ group:{ userData:{ cockpitHide:nodes } } };
      ${lift('cockpit_hidden')}
      return (view)=>{ cfg.view=view; cockpit_hidden(); return nodes.map((o)=>o.visible); };`)() as (view: string) => boolean[]
    expect(run('cockpit')).toEqual([false, false, false])
    for (const view of ['hud', 'chase', 'flypast', 'padlock']) expect(run(view), view).toEqual([true, true, true])
    expect(run('cockpit')).toEqual([false, false, false])
  })
  it('never hides the stick or the figure by where the head looks', () => {
    expect(source).not.toMatch(/pedestalHide|pedestal_step|PEDESTAL_DOWN|PEDESTAL_UP/)
    expect(source).toMatch(/else if\(cfg\.view==="cockpit"\)\{ const at=ownship\.group\.userData\.eye[^\n]*\n\t\tconst eye=[^\n]*camera\.position\.copy\(eye\);\n/)
  })
  it('throws the stick 3 inches at the grip in pitch and in roll', () => {
    const gain = (name: string) => Number(new RegExp(`\\{ name:"${name}",\\s*node:"[^"]+",\\s*axis:"[xyz]", gain:(-?[0-9.]+),`).exec(source)?.[1])
    const inch = 0.0254
    expect(Math.abs(gain('stickPitch')) * 0.466 / inch).toBeCloseTo(3, 1) // the grip 0.466 m above the fore-aft pivot
    expect(Math.abs(gain('stickRoll')) * 0.405 / inch).toBeCloseTo(3, 1) // and 0.405 m above the lateral one
  })
  it('stands the stick 15 cm further aft than the model places it', () => {
    expect(source).toMatch(/\n\t\tshift:\[\{ node:"Column_Base_383", by:\[-0\.15,0,0\] \}\],/)
    expect(source).toMatch(/\n\tg\.add\(m\);\n\tfor\(const s of spec\.shift\|\|\[\]\)\{ const o=m\.getObjectByName\(s\.node\); if\(o\) shift_node\(g,o,s\.by\); \}\n/)
  })
  it('moves a node by an offset in the jet\'s frame, whatever frames the model\'s own nodes are in', () => {
    const shift_node = new Function('THREE', `${lift('shift_node')} return shift_node;`)(THREE) as (g: THREE.Object3D, o: THREE.Object3D, by: number[]) => void
    const g = new THREE.Group(), parent = new THREE.Group(), node = new THREE.Object3D()
    g.position.set(100, 20, -50); g.rotation.set(0.3, 1.1, -0.4) // the jet somewhere in the world, banked and climbing
    parent.rotation.set(0, Math.PI / 2, 0); parent.scale.setScalar(0.5); parent.position.set(4, 1, 0) // the model's frame: yawed and scaled
    node.position.set(0.3, 0.2, 0.1)
    g.add(parent); parent.add(node); g.updateMatrixWorld(true)
    const before = g.worldToLocal(node.getWorldPosition(new THREE.Vector3()))
    shift_node(g, node, [-0.15, 0, 0])
    const after = g.worldToLocal(node.getWorldPosition(new THREE.Vector3()))
    expect(after.x - before.x).toBeCloseTo(-0.15, 9)
    expect(after.y - before.y).toBeCloseTo(0, 9)
    expect(after.z - before.z).toBeCloseTo(0, 9)
  })
})
