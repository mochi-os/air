// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as countermeasures from './countermeasures'
import * as communication from './communication'
import { KEY_DEFAULTS } from './keys'
import { RWR_WARBLE, rwr_pitch } from './audio'
import { Rwr, threats } from './rwr'

// The cockpit's side of the dispenser/EMC panel and the RWR control indicator
// (G5: #10, #9): the DISPENSER switch, the ECM knob and the indicator's
// pushbuttons as clicks and keys reach them, what the jammer tells the rest of
// the game, and the RWR's tones at its volume control's level. engine.ts cannot
// be imported (WebGL at module scope), so its functions are lifted as text and
// run around the real modules.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const press = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
interface Jet { airborne?: boolean; ac?: boolean; painted?: boolean; warned?: boolean }
function cockpit<T>(body: string, o: Jet = {}): T {
  if (!press) throw new Error('pit_press not found in engine.ts')
  return new Function('o', 'countermeasures', 'communication', `let sim_time=50; const playback=null, buses={ ac:o.ac??true }, fed=()=>true, jammer_aboard=()=>true, RWR={ locked:()=>!!o.painted, warned:()=>!!o.warned, engaging:()=>false }, playback_alarm=null, playback_radiating=null;
    const suite=countermeasures.fresh(o.airborne??true), ran=[], dispense=(way)=>ran.push(way);
    ${lift('rwr_alarm')}
    ${lift('jammer_armed')}
    ${lift('jammer_loud')}
    ${press}
    ${body}`)(o, countermeasures, communication) as T
}

describe('the DISPENSER switch', () => {
  it('goes up a position on a right click and down on a left, OFF, ON and BYPASS, stopping at its ends', () => {
    expect(cockpit('const r=[suite.dispenser]; for(const d of [1,1,-1,-1,-1]){ pit_press("dispenser",d); r.push(suite.dispenser); } return r;')).toEqual(['on', 'bypass', 'bypass', 'on', 'off', 'off'])
  })
  it('turns on and off on its key, off from BYPASS too', () => {
    expect(cockpit('const r=[]; for(let k=0;k<3;k++){ pit_press("dispenser",0); r.push(suite.dispenser); } suite.dispenser="bypass"; pit_press("dispenser",0); r.push(suite.dispenser); return r;')).toEqual(['off', 'on', 'off', 'off'])
  })
  it('has a key, shift U, for the views without the panel', () => {
    expect(KEY_DEFAULTS.dispenser).toBe('Shift+KeyU')
    expect(source).toMatch(/if\(ch===key_of\("dispenser"\)\) pit_press\("dispenser",0\);/)
  })
})

describe('the sill\'s dispense button', () => {
  it('runs the programme, as neither way on the throttle\'s switch', () => {
    expect(cockpit('pit_press("dispense",0); pit_press("dispense",1); return ran;')).toEqual([0, 0])
    expect(source).toMatch(/\n\tw\.dispenser_remote=action\("dispense"\);/) // the sill's button, wired to the programme (pit_wiring)
  })
})

describe('the ECM knob', () => {
  it('turns a position a click, clockwise on a right click or a plain one', () => {
    expect(cockpit('const r=[suite.jammer]; for(const d of [1,0,-1,-1,-1,-1,-1]){ pit_press("jammer",d); r.push(suite.jammer); } return r;', { airborne: true }))
      .toEqual(['receive', 'transmit', 'transmit', 'receive', 'test', 'standby', 'off', 'off'])
  })
  it('starts the jammer\'s test as it comes to BIT, timed from then', () => {
    expect(cockpit('suite.jammer="standby"; pit_press("jammer",1); return [suite.jammer,suite.tested];')).toEqual(['test', 50])
  })
  it('goes to XMIT and back to REC on the jammer key, without the panel', () => {
    expect(source).toMatch(/if\(ch===key_of\("jammer"\)\) countermeasures\.toggle\(suite\);/)
  })
})

describe('the jammer', () => {
  const state = (jammer: string, o: Jet = {}) => cockpit<[boolean, boolean]>(`suite.jammer=${JSON.stringify(jammer)}; return [jammer_armed(),jammer_loud()];`, o)
  it('is armed with the knob at XMIT, and radiates only while a radar or a missile has the jet', () => {
    expect(state('transmit')).toEqual([true, false])
    expect(state('transmit', { painted: true })).toEqual([true, true])
    expect(state('transmit', { warned: true })).toEqual([true, true])
    expect(state('receive', { painted: true })).toEqual([false, false])
  })
  it('is neither without ac power', () => {
    expect(state('transmit', { painted: true, ac: false })).toEqual([false, false])
  })
  it('tells a match the knob is at XMIT, on power, as the sample\'s jammer flag', () => {
    expect(source).toMatch(/radar:fox3_flag, visual:fox3_flag&&fox3_visual, track:fox3_flag\?fox3_track:-1, jammer:jammer_armed\(\), eject:eject_flag,/)
  })
})

describe('ECM JETT', () => {
  it('does nothing: there is no pod aboard to jettison', () => {
    expect(cockpit('const before=JSON.stringify(suite); pit_press("jammer.jettison",0); return JSON.stringify(suite)===before;')).toBe(true)
  })
})

describe('the RWR control indicator\'s pushbuttons', () => {
  it('reach the set by name: POWER, DISPLAY, SPECIAL, OFFSET and BIT', () => {
    expect(cockpit('for(const b of ["display","special","offset","test"]) pit_press("receiver."+b,0); return suite.receiver;')).toEqual({ power: true, limit: true, offset: true, special: true, tested: 50 })
    expect(cockpit('pit_press("receiver.power",0); return suite.receiver.power;')).toBe(false)
  })
  it('do nothing but POWER with the set off', () => {
    expect(cockpit('pit_press("receiver.power",0); pit_press("receiver.display",0); pit_press("receiver.test",0); return suite.receiver;')).toEqual({ power: false, limit: false, offset: false, special: false, tested: -Infinity })
  })
})

describe('the RWR\'s tones', () => {
  it('sound at the RWR volume control\'s level, and not at all with the set off or without ac power', () => {
    // One level for the live set and a replay's, which sounds the recorded contacts.
    expect(source).toMatch(/\nfunction rwr_level\(\)\{ return suite\.receiver\.power&&buses\.ac&&fed\(3,"a"\)&&fed\(4,"a"\)\?uhf\.panel\.volume\.receiver:0; \}/)
    expect(source).toMatch(/\n\tconst level=rwr_level\(\);\n\tif\(rwr_fresh>0\) audio_rwr_paint\(level\);[^\n]*\n\trwr_fresh=0;\n\taudio_rwr\(RWR\.alarm\(\),level\); \}/)
  })
  // A destroyed jet's set hears nothing (#306): the world runs on through the
  // fireball and the joust's wait on the pilot's own rounds, and a bandit
  // locked on where the jet died, guiding a round at it, warned the dead pilot
  // for as long as the round flew.
  it('go silent once the jet is destroyed, with the bandit still locked on and guiding a round at where it died', () => {
    // receiver runs rwr_step on the real set: the bandit's STT on us guiding a
    // round it fired, and that round's seeker not yet awake.
    const receiver = () => {
      const heard = { tones: [] as number[][], paints: 0, steps: 0 }
      const RWR = new Rwr()
      const jet = new Function('RWR', 'threats', 'heard', `const MULTIPLAYER=false, running=true, has_enemy=true, net=null, remotes=new Map();
        const bandit={ group:{ visible:true }, pos:{ x:20000, y:6000, z:0 }, fwd:{ x:-1, y:0, z:0 }, launched:1 }, missiles=[{ active:true, enemy:true, kind:'120c', phase:0, slot:0, px:15000, py:6000, pz:0, vx:-900, vy:0, vz:0 }];
        const ownship={ pos:{ x:0, y:6000, z:0 }, velx:250, vely:0, velz:0 }, theatre={ inward:null, frame:{ altitude:(p)=>p.y } }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v, ships_heard=()=>[], ship_radars=()=>[], ship_sent=[];
        const rwr_level=()=>0.7, audio_rwr=(alarm,level)=>heard.tones.push([alarm,level]), audio_rwr_paint=()=>heard.paints++;
        let crash_t=0, mission_done=false, rwr_fresh=0, presenting=true, bandit_emitter=2;
        const lost=()=>crash_t>0||mission_done, step=RWR.step.bind(RWR); RWR.step=(...a)=>{ heard.steps++; return step(...a); };
        ${lift('bandit_guiding')}
        ${lift('rwr_step')}
        return { fly:(n,shown=true)=>{ presenting=shown; for(let k=0;k<n;k++) rwr_step(1/60); }, crash:()=>{ crash_t=3; }, respawn:()=>{ crash_t=0; bandit_emitter=0; missiles.length=0; },
          clear:()=>{ heard.tones=[]; heard.paints=0; heard.steps=0; } };`)(RWR, threats, heard) as { fly: (n: number, shown?: boolean) => void; crash: () => void; respawn: () => void; clear: () => void }
      return { jet, heard, RWR }
    }
    const { jet, heard, RWR } = receiver()
    jet.fly(60)
    expect(RWR.alarm()).toBe(2) // the bandit's STT guiding a round at us: the fast warble
    expect(heard.tones[heard.tones.length - 1]).toEqual([2, 0.7])
    expect(heard.paints).toBe(1) // the lock's arrival, once
    jet.crash()
    jet.clear()
    jet.fly(60)
    expect(heard.steps).toBe(0) // the set no longer listens
    expect(RWR.contacts).toHaveLength(0) // no symbols on the scope, and no AI light
    expect(RWR.alarm()).toBe(0)
    expect(heard.paints).toBe(0)
    expect(heard.tones.length).toBeGreaterThan(0)
    expect(heard.tones.every(([alarm]) => alarm === 0)).toBe(true) // the warble already sounding is cut, not left at its last pitch
    // A symbol heard in a compressed frame's early chunk, the jet lost in a later
    // one: its tone goes with the jet, not into the next life's first frame.
    const late = receiver()
    late.jet.fly(1, false)
    late.jet.crash()
    late.jet.fly(1)
    late.jet.respawn()
    late.jet.clear()
    late.jet.fly(1)
    expect(late.heard.paints).toBe(0)
  })
  // The set's own warnings replace the MISSILE banner (#241): no notice rises from the receiver.
  it('raise no banner: the warble, the flashing symbols and the AI light give the warning', () => {
    expect(lift('rwr_step')).not.toMatch(/notice\(/)
  })
  it('scale the warble and the new-threat tone by that level', () => {
    const audio = readFileSync(fileURLToPath(new URL('./audio.ts', import.meta.url)), 'utf8')
    expect(audio).toMatch(/alr\.gain\.gain\.setTargetAtTime\(alarm > 0 \? 0\.08 \* level : 0, t, 0\.02\)/)
    expect(audio).toMatch(/export function audio_rwr_paint\(level: number\): void \{\n {2}if \(!context \|\| context\.state !== 'running' \|\| level <= 0\) return/)
    expect(audio).toMatch(/gain\.gain\.exponentialRampToValueAtTime\(0\.001 \+ 0\.109 \* level, t \+ 0\.02\)/)
  })
  // The ALR-67's slow warbling, alternating tone for a lock and its fast one
  // for a threat engaging us (#241); the single short tone for a new symbol.
  it('alternate two pitches, slowly for a lock and quickly for a threat engaging us', () => {
    const changes = (alarm: number) => { let n = 0; for (let t = 0.001; t < 1; t += 0.001) if (rwr_pitch(alarm, t) !== rwr_pitch(alarm, t - 0.001)) n++; return n }
    expect(new Set(Array.from({ length: 100 }, (_, k) => rwr_pitch(1, k / 100)))).toEqual(new Set([RWR_WARBLE.low, RWR_WARBLE.high]))
    expect(changes(1)).toBe(RWR_WARBLE.slow - 1) // within one second: the changes inside it, not its edges
    expect(changes(2)).toBe(RWR_WARBLE.fast - 1)
    expect(RWR_WARBLE.fast).toBeGreaterThanOrEqual(2 * RWR_WARBLE.slow)
  })
  it('sound the new-threat tone once, not the two beeps it used to be', () => {
    const audio = readFileSync(fileURLToPath(new URL('./audio.ts', import.meta.url)), 'utf8')
    const paint = /export function audio_rwr_paint\(level: number\): void \{[\s\S]*?\n\}\n/.exec(audio)?.[0] ?? ''
    expect(paint).not.toBe('')
    expect(paint).not.toMatch(/for \(const s of/)
    expect(paint.match(/exponentialRampToValueAtTime/g)).toHaveLength(2) // up and down, once
  })
})

// The AI light (#241): steady for an air intercept radar locked on, flashing
// for a threat engaging us, dark with the set off or unpowered; a replay of a
// recording without contacts reads its bare warnings.
describe('the AI light', () => {
  function ai(feed: (rwr: Rwr) => void, o: { power?: boolean; ac?: boolean; alarm?: { lock: boolean; missile: boolean; engaged: boolean } | null } = {}): number {
    const rwr = new Rwr(); feed(rwr)
    return new Function('RWR', 'o', `const suite={ receiver:{ power:o.power??true } }, buses={ ac:o.ac??true }, fed=()=>true, playback=!!o.alarm, playback_alarm=o.alarm??null;
      ${lift('rwr_alarm')}
      ${lift('rwr_ai')}
      return rwr_ai();`)(rwr, o) as number
  }
  const north = { id: 1, x: 0, z: -20000, nosex: 0, nosez: 1, mode: 2 as const, locked: true }
  const own = { x: 0, z: 0 }
  it('is steady for a lock and flashes while he guides a round at us', () => {
    expect(ai((r) => r.step(0.1, own, [north]))).toBe(1)
    expect(ai((r) => r.step(0.1, own, [{ ...north, guiding: true }]))).toBe(2)
  })
  it('flashes for a round\'s own seeker, his lock gone', () => {
    expect(ai((r) => r.step(0.1, own, [], () => 0, [{ id: 'm', x: 0, z: -9000 }]))).toBe(2)
  })
  it('is out for a search radar, with the set off, and without ac power', () => {
    expect(ai((r) => r.step(0.1, own, [{ ...north, mode: 1, locked: false }], () => 0))).toBe(0)
    expect(ai((r) => r.step(0.1, own, [{ ...north, guiding: true }]), { power: false })).toBe(0)
    expect(ai((r) => r.step(0.1, own, [{ ...north, guiding: true }]), { ac: false })).toBe(0)
  })
  it('reads an older recording\'s bare warnings in a replay', () => {
    expect(ai(() => {}, { alarm: { lock: true, missile: false, engaged: false } })).toBe(1)
    expect(ai(() => {}, { alarm: { lock: true, missile: true, engaged: true } })).toBe(2)
    expect(ai(() => {}, { alarm: { lock: false, missile: false, engaged: false } })).toBe(0)
  })
})


// In single player the bandit and its rounds live in the wasm core, and the
// jammer's radiation is only the client's to know: it goes across in the
// mirror's flags (bit 3) and in each bandit round's step (word 16), where the
// server applies the same truth itself.
describe('the jammer in single player', () => {
  const flight = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
  it('tells the bandit when it radiates, so its radar starves on it, when our STT holds it (#246), and when our radar searches (#338)', () => {
    expect(source).toMatch(/bandit_mirror\(flight_get\(\), input\.guns, crash_t<=0, jammer_loud\(\), RADAR\.stt==="bandit"&&!RADAR\.silent\(\), RADAR\.emitter\(\)>=1, stores_laden\(ownship\)\)/)
    expect(flight).toMatch(/\(firing \? 1 : 0\) \|\s+\(alive \? 2 : 0\) \|\s+\(radiating \? 4 : 0\) \|\s+\(locked \? 8 : 0\) \|\s+\(searching \? 16 : 0\)/)
  })
  it('lets a round home on its target\'s jammer: the bandit\'s on ours, ours on the bandit\'s or a remote\'s (#246)', () => {
    expect(source).toMatch(/round_step\(m\.slot,dt,support,truth,!!truth&&\(m\.enemy\?jammer_loud\(\):!!t\?\.jamming\)\)/)
    expect(flight).toMatch(/r\[16\] = beacon \? 1 : 0/)
  })
  it('reads the bandit\'s jammer back as a remote\'s pose flag, which the radar strobes and starves on (#246)', () => {
    expect(flight).toMatch(/loud: \(flags & 1024\) !== 0,/)
    expect(flight).toMatch(/armed: \(flags & 2048\) !== 0,/)
    expect(source).toMatch(/bandit\.jamming=step\.loud; bandit\.armed=step\.armed;/)
    expect(source).toMatch(/contact_put\(bandit,"bandit","",""\)/)
    expect(source).toMatch(/c\.jamming=!!st\.jamming;/)
    expect(source).toMatch(/jammer:bandit\.armed\?"transmit":"receive", radiating:!!bandit\.jamming/) // and the recording's Jammer and Radiating, as the ownship's
  })
})

// Who is guiding a round at us (#241): in single player the bandit, while its
// STT holds us and a radar round of its own still takes the datalink - in
// midcourse or its seeker hunting, not once the seeker holds us; in a match the
// server's flag, beside the lock on us it rides with.
describe('the RWR\'s guiding feed', () => {
  const guiding = (rounds: { active: boolean; enemy: boolean; kind: string; phase?: number }[]) =>
    new Function('missiles', `${lift('bandit_guiding')} return bandit_guiding();`)(rounds) as boolean
  it('finds the bandit guiding a radar round of its own before the round\'s seeker holds us', () => {
    const amraam = { active: true, enemy: true, kind: '120c' }
    expect(guiding([{ ...amraam, phase: 0 }])).toBe(true) // midcourse
    expect(guiding([{ ...amraam, phase: 1 }])).toBe(true) // the seeker hunting, the datalink still correcting
    expect(guiding([{ ...amraam }])).toBe(true) // fired this frame, its phase not yet stepped
    expect(guiding([{ ...amraam, phase: 2 }])).toBe(false) // pitbull: the shooter is free
    expect(guiding([{ ...amraam, phase: 3 }])).toBe(false) // loose
    expect(guiding([{ ...amraam, kind: '9m', phase: 0 }])).toBe(false) // a heater guides itself
    expect(guiding([{ ...amraam, enemy: false, phase: 0 }])).toBe(false) // the pilot's own
    expect(guiding([{ ...amraam, active: false, phase: 0 }])).toBe(false)
  })
  it('feeds the receiver his guiding with his lock on us, the bandit\'s and a match\'s', () => {
    const step = lift('rwr_step')
    expect(step).toContain('mode:bandit_emitter, locked:bandit_emitter===2, guiding:bandit_emitter===2&&bandit_guiding(), launched:bandit.launched??0 }')
    expect(step).toContain('mode:e.mode, locked:e.mode===2&&e.target===net.slot, guiding:!!e.guiding, launched:st.launched??0 }')
  })
})
