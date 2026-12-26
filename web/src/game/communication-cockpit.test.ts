// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import * as communication from './communication'
import * as identification from './identification'
import * as mids from './mids'

// The cockpit's side of the radios and the left console's panels (G5: #20,
// #81, #15): the communication and antenna select panels' switches, the volume
// controls, the radio a ship's call is heard on, the DDI's backup frequency
// control, the mission's IFF and COMM files, and the console's HYD ISOL and
// video record switches with what they drive. engine.ts cannot be imported
// (WebGL at module scope), so its functions are lifted as text and run around
// the real modules.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
function line(name: string): string {
  const m = new RegExp(`\\n(?:const|let) ${name}=[^\\n]*\\n`).exec(source)
  if (!m) throw new Error(`${name} not found in engine.ts`)
  return m[0]
}
const press = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
const accumulator = /\nconst ACCUMULATOR_CHARGE=[^\n]*\nlet apu_accumulator=[^\n]*\nfunction isolate_held[^\n]*\nfunction accumulator_step[^\n]*\nfunction accumulator_low[^\n]*\n/.exec(source)?.[0] ?? ''
const recorder = /\nlet taping=[^\n]*\nfunction recording\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
const backup = /\nconst BACKUP_KEYS=[^\n]*\nconst BACKUP_LEGENDS=[^\n]*\n/.exec(source)?.[0] ?? ''
const CHANNELS = [305000, 262500, 275800, 318500]
interface Jet { grounded?: boolean; pump?: boolean; ac?: boolean; essential?: boolean; master?: string; up?: number; files?: string[] }
function cockpit<T>(body: string, o: Jet = {}): T {
  for (const [name, text] of [['pit_press', press], ['the APU accumulator', accumulator], ['the recorder', recorder], ['the backup keys', backup]]) if (!text) throw new Error(name + ' not found in engine.ts')
  return new Function('o', 'THREE', 'communication', 'identification', 'mids', `let sim_time=100, ufc_dirty=false, updates=0, gear_emergency=false, brake_accumulator=3000, master=o.master||"nav";
    const SHIP={ channels:${JSON.stringify(CHANNELS)}, icls:11 }, home={ SHIP }, CODES={ one:"11", two:"0000", three:"1200" }, ACCUMULATOR={ full:3000, empty:1750, gas:80000 };
    const uhf={ one:communication.fresh(SHIP.channels), two:communication.fresh(SHIP.channels), panel:communication.panel(SHIP.icls), keypad:communication.backup(), pulled:"" }, squawk=identification.fresh(CODES), terminal=mids.fresh();
    const ufc={ func:"", entry:"", letter:"", error:false, option:-1, back:"" }, ufc_update=()=>{ updates++; }, buses={ ac:o.ac??true, essential:o.essential??true }, fed=()=>true;
    const ownship={ grounded:!!o.grounded, up:{ y:o.up??1 } }, hydraulic=()=>o.pump??true, heard=[], comm=(text,colour)=>heard.push([text,colour]);
    const nav={ memory:{ files:o.files||["WYPT","TCN","IFF","COMM","GPS WYPT","GPS ALM"] } }, loads=[], navigate={ load:(n,m,file)=>loads.push(file) }, mission=()=>({}), mumi={ file:"", at:-Infinity };
    ${line('MUMI_FILES')} ${accumulator} ${recorder} ${backup}
    ${lift('volume_turn')}
    ${lift('comm_knob')}
    ${lift('radio')}
    ${lift('radio_beside')}
    ${lift('backup_press')}
    ${lift('ddi_backup')}
    ${lift('mumi_press')}
    ${press}
    ${body}`)(o, THREE, communication, identification, mids) as T
}
const presses = (action: string, ways: number[], read: string) => cockpit<unknown[]>(`const r=[${read}]; for(const d of ${JSON.stringify(ways)}){ pit_press(${JSON.stringify(action)},d); r.push(${read}); } return r;`)

describe('the communication panel\'s switches', () => {
  it('throw RLY up to CIPHER and down to PLAIN from OFF', () => {
    expect(presses('comm.relay', [1, 1, -1, -1, -1], 'uhf.panel.relay')).toEqual(['off', 'cipher', 'cipher', 'off', 'plain', 'plain'])
  })
  it('throw G XMT up to COMM 1 and down to COMM 2 from OFF', () => {
    expect(presses('comm.guard', [1, -1, -1, -1], 'uhf.panel.guard')).toEqual(['off', 'one', 'off', 'two', 'two'])
  })
  it('throw the ILS switch up to UFC and down to MAN, and over on a plain click', () => {
    expect(presses('comm.landing', [-1, -1, 1, 0, 0], 'uhf.panel.landing')).toEqual(['ufc', 'manual', 'manual', 'ufc', 'manual', 'ufc'])
  })
  it('turn the ILS channel selector a channel a click, 1 to 20', () => {
    expect(presses('comm.channel', [1, 0, -1], 'uhf.panel.channel')).toEqual([11, 12, 13, 12])
    expect(cockpit('uhf.panel.channel=20; pit_press("comm.channel",1); const top=uhf.panel.channel; uhf.panel.channel=1; pit_press("comm.channel",-1); return [top,uhf.panel.channel];')).toEqual([20, 1])
  })
  it('throw the IFF MASTER switch up to EMER', () => {
    expect(presses('identification.master', [1, 1, -1, 0, 0], 'squawk.master')).toEqual(['normal', 'emergency', 'emergency', 'normal', 'emergency', 'normal'])
  })
  it('throw the MODE 4 switch through OFF, DIS and DIS/AUD', () => {
    expect(presses('identification.alert', [1, 1, -1, -1, -1], 'squawk.alert')).toEqual(['display', 'audible', 'audible', 'display', 'off', 'off'])
  })
  it('throw the CRYPTO switch up to HOLD and down to ZERO from NORM', () => {
    expect(presses('identification.crypto', [1, 1, -1, -1, -1], 'squawk.crypto')).toEqual(['normal', 'hold', 'hold', 'normal', 'zero', 'zero'])
  })
})

describe('the antenna select panel', () => {
  it('throws COMM 1 up to UPPER and down to LOWER from AUTO', () => {
    expect(presses('antenna.comm', [1, -1, -1, -1], 'uhf.panel.antenna')).toEqual(['auto', 'upper', 'auto', 'lower', 'lower'])
  })
  it('throws IFF up to UPPER and down to LOWER from BOTH', () => {
    expect(presses('antenna.identification', [1, -1, -1, -1], 'squawk.antenna')).toEqual(['both', 'upper', 'both', 'lower', 'lower'])
  })
})

describe('the volume controls', () => {
  it('turn a fifth of their throw a click, between off and full', () => {
    expect(presses('volume.receiver', [-1, -1, -1, -1, -1, -1, 1], 'uhf.panel.volume.receiver')).toEqual([1, 0.8, 0.6, 0.4, 0.2, 0, 0, 0.2])
    expect(presses('volume.weapon', [1, -1], 'uhf.panel.volume.weapon')).toEqual([1, 1, 0.8])
    expect(presses('volume.tacan', [-1, 1, 1], 'uhf.panel.volume.tacan')).toEqual([0, 0, 0.2, 0.4]) // from OFF, where a flight starts it
  })
  it('turn a radio off at the bottom of its volume control, and on again off it', () => {
    expect(cockpit('const r=[]; for(const d of [-1,-1,-1,-1,-1,1]){ pit_press("comm.one.volume",d); r.push([uhf.one.volume,uhf.one.on]); } return [r,uhf.two.on,ufc_dirty];'))
      .toEqual([[[0.8, true], [0.6, true], [0.4, true], [0.2, true], [0, false], [0.2, true]], true, true])
    expect(cockpit('pit_press("comm.two.volume",-1); return [uhf.one.volume,uhf.two.volume];')).toEqual([1, 0.8])
  })
  it('set the Sidewinder tone\'s level from the WPN knob (its wiring: controls.test.ts)', () => {
    expect(source).toMatch(/\telse audio_seeker\(dead\|\|!fed\(4,"a"\)\|\|!arms\.arm\|\|!seeker_now\.line\?0:\(seeker_now\.lockon\?2:1\),seeker_now\.drinking,uhf\.panel\.volume\.weapon\);/)
    const audio = readFileSync(fileURLToPath(new URL('./audio.ts', import.meta.url)), 'utf8')
    expect(audio).toMatch(/state === 0 \? 0 : \(lock \? 0\.09 : 0\.13\) \* \(0\.7 \+ 0\.5 \* heat\) \* level,/)
  })
  it('sound the ship\'s TACAN identity at the TCN control\'s level, keyed in Morse, while the set receives her on ac power', () => {
    expect(source).toMatch(/\n\taudio_tacan\(!dead&&buses\.ac&&fed\(4,"a"\)&&!!tacan\(\)&&communication\.sounding\(tacan\(\)\.ident,glance\),uhf\.panel\.volume\.tacan\);/)
    const audio = readFileSync(fileURLToPath(new URL('./audio.ts', import.meta.url)), 'utf8')
    expect(audio).toMatch(/osc\.frequency\.value = 1350\n[\s\S]{0,200}ident = \{ osc, gain \}/)
    expect(audio).toMatch(/ident\.gain\.gain\.setTargetAtTime\(keyed \? 0\.05 \* level : 0, now\(\), 0\.004\)/)
  })
})

describe('the comm channel selector knobs', () => {
  it('step the channel a click each way, all the way round', () => {
    expect(presses('comm.one.channel', [1, -1, -1, -1, -1], 'uhf.one.channel')).toEqual([1, 2, 1, 'M', 'G', 20])
    expect(cockpit('pit_press("comm.two.channel",1); return [uhf.one.channel,uhf.two.channel];')).toEqual([1, 2])
  })
  it('put the UFC on the radio\'s comm display when pulled, and take it off when pulled again', () => {
    expect(cockpit('const r=[]; pit_press("comm.one.channel",0); r.push([ufc.func,uhf.pulled]); pit_press("comm.two.channel",0); r.push([ufc.func,uhf.pulled]); pit_press("comm.two.channel",0); r.push([ufc.func,uhf.pulled]); return [r,updates];'))
      .toEqual([[['comm', 'one'], ['comm', 'two'], ['', '']], 3])
  })
  it('clear a half-keyed entry and its error whichever way they move', () => {
    expect(cockpit('ufc.entry="3051"; ufc.error=true; pit_press("comm.one.channel",1); return [ufc.entry,ufc.error];')).toEqual(['', false])
  })

})

// A ship's or a field's call is a line in the radio log, heard on comm 1.
describe('a call on the ship\'s frequencies', () => {
  const heard = (setup: string, o: Jet = {}) => cockpit<unknown[]>(`${setup} radio("Paddles: WAVE OFF"); return heard;`, o)
  it('is heard on comm 1, in the radio\'s colour', () => {
    expect(heard('')).toEqual([['Paddles: WAVE OFF', '#9fd0ff']])
  })
  it('is not heard with comm 1 off, its volume control at the bottom, whatever comm 2 is doing', () => {
    expect(heard('uhf.one.on=false;')).toEqual([])
    expect(heard('for(let k=0;k<5;k++) pit_press("comm.one.volume",-1);')).toEqual([])
    expect(heard('for(let k=0;k<4;k++) pit_press("comm.one.volume",-1);')).toHaveLength(1)
    expect(heard('uhf.two.on=false; uhf.two.volume=0;')).toHaveLength(1)
  })
  it('is not heard without the essential bus', () => {
    expect(heard('', { essential: false })).toEqual([])
    expect(heard('', { ac: false })).toHaveLength(1) // the radios are on the battery
  })
  it('needs the antenna selected to face the surface: LOWER upright, UPPER on its back, AUTO either way', () => {
    expect(heard('uhf.panel.antenna="lower";')).toHaveLength(1); expect(heard('uhf.panel.antenna="upper";')).toEqual([])
    expect(heard('uhf.panel.antenna="upper";', { up: -1 })).toHaveLength(1); expect(heard('uhf.panel.antenna="lower";', { up: -1 })).toEqual([])
    expect(heard('', { up: -1 })).toHaveLength(1); expect(heard('uhf.panel.antenna="auto";')).toHaveLength(1)
  })
  it('is how every call from the ship and the field goes out, and chat is not', () => {
    expect(source.match(/\bradio\((?!text,secs\))/g)?.length).toBe(22) // tower, approach, marshal and paddles (his calls, not his write-up, which is the log's), the pilot's own calls to them, the controller's picture at a BVR start, and the radio menu's calls dope and its answer (#323)
    expect(source.match(/"#9fd0ff"/g)?.length).toBe(1) // the radio's colour, used nowhere but inside radio: no call is left on the ungated path
    expect(source).toMatch(/function feed\(fate,killer,victim\)\{ const line=report\(fate,killer,victim\); if\(line\) comm\(translate\(line\.text,line\.values\),"#ffd27f"\); \}/)
  })
})

// The carrier recovery's calls (CV NATOPS 5.1.2, 5.2.5, 5.4.2; CNATRA P-816 204): the
// pilot's check-in from the radio menu and Marshal's answer for the case the conditions
// give, or the answer a recovery start gives a few seconds in; Case III's exchange
// from the stack to the ball, with COMMENCING the pilot's own call; and the ball on
// every pass. The engine's functions fly against a stub ship on BRC 005, whose angled
// deck's final bearing, 9 degrees left, wraps through north to 356, with the jet due
// south of it, on the 180, near the marshal radial's 176.
describe("the carrier recovery's calls", () => {
  interface Step { nm: number; feet?: number; dt?: number; cold?: boolean; needles?: { az: number; gs: number } | null; groove?: number; lens?: { lat: number; along: number; dev: number }; trapped?: boolean; grounded?: boolean }
  interface Recovery {
    step: (o: Step) => string[]
    calls: () => string[]
    call: (start: string) => string[]
    timer: { cd: { seconds: number }; shown: string; running: string }
    state: () => { marshal: { push: number; case: number; holding: boolean } | null }
    needles: (n: { az: number; gs: number }) => string
  }
  const spawn = (start: string) => new RegExp(`st==="${start}"\\)\\{[\\s\\S]*?\\n\\t\\t(marshal=marshal_fresh\\([^\\n]*?\\));`).exec(source)?.[1] ?? ''
  // ball: the LSO watch's line that has the ball called in the groove, run on its own against the pass's along
  const ball = /\n\t\t\t(if\(ownship\.groove[^\n]*?ball_time\(\); \})/.exec(source)?.[1] ?? ''
  const clouds = /\n(const CLOUDS=\{[\s\S]*?\n\};)/.exec(source)?.[1] ?? ''
  const recovery = (start: 'case1' | 'case2' | 'case3' | 'free', o: { clock?: number; tod?: string; clouds?: string; started?: number } = {}): Recovery => {
    if (start !== 'free' && !spawn(start)) throw new Error(`the ${start} spawn's recovery state not found in engine.ts`)
    if (!ball || !clouds) throw new Error('the ball call or the cloud presets not found in engine.ts')
    // the clock reads clock at sim time 100, one second before the first step; a recovery start is flown from
    // MARSHAL_START before that step ends, so the step hears Marshal's answer, unless started gives its sim time
    return new Function('clock', 'conditions', `let marshal=null, sim_time=100, frame={}, nav_cold=false;
    const running=true, DEV_MODE=false, cfg={ callsign:"405", ...conditions }, heard=[], radio=(text)=>heard.push(text);
    const translate=(text,values)=>values?text.replace(/\\{(\\w+)\\}/g,(m,k)=>String(values[k])):text;
    const yaw=85*Math.PI/180, CARRIER={ x:0, z:0 }, CARRIER_C=Math.cos(yaw), CARRIER_S=Math.sin(yaw);
    const SHIP={ landing:{ line:[[-100,0],[0,-15.838]] } }, nav={}, navigate={ shown:(n,a)=>a };
    const ownship={ pos:{ x:0, y:0, z:0 }, fuel:2722, external:0, groove:false, balled:false, trapped:false, grounded:false }, atc_on=false, atc_speed=null;
    const on_ground=()=>ownship.grounded, aircraft_spoken=()=>"Hornet", own_aircraft=()=>"fa18c";
    const timer={ cd:{ seconds:0 }, shown:"", running:"" }, timer_run=(k,on)=>{ if(on) timer.running=k; };
    const mission_clock=()=>new Date(clock+(sim_time-100)*1000);
    const approach_deviation=()=>frame.needles??null;
    const carrier_ols={}, ols_dev=()=>frame.lens??{ lat:0, along:1200, dev:0 };
    ${clouds}
    ${line('MARSHAL_PUSH')} ${line('MARSHAL_START')} ${line('MARSHAL_FIX')} ${line('PRESETS')} ${line('ALTIMETER')} ${line('CHECKIN')} ${line('RADIO_DELAY')}
    ${['compass', 'ship_course', 'carrier_world', 'own_call', 'own_height', 'fuel_call', 'said_bearing', 'landing_line', 'final_bearing', 'marshal_radial', 'recovery_case', 'marshal_fresh', 'recovery_calls', 'marshal_answer', 'marshal_watch', 'needles_read', 'ball_time', 'ball_call'].map(lift).join('\n')}
    ${start === 'free' ? '' : `sim_time=${o.started ?? '101-MARSHAL_START'}; ${spawn(start)}; sim_time=100;`}
    const fly=(o)=>{ frame=o; nav_cold=!!o.cold; ownship.trapped=!!o.trapped; ownship.grounded=!!o.grounded; ownship.altitude=(o.feet??1200)*0.3048; ownship.pos={ x:0, y:ownship.altitude-600, z:o.nm*1852 }; };   // the frame's y off the height over the sea, as away from the frame's anchor
    return { timer, needles:needles_read, state:()=>({ marshal }),
      calls:()=>recovery_calls().map(c=>c.said),
      call:(start)=>{ const c=recovery_calls().find(c=>c.said.startsWith(start)); if(!c) throw new Error('no call '+start); radio(own_call()+": "+c.said); c.heard(); return heard.splice(0); },
      step:(o)=>{ fly(o); sim_time+=o.dt??1; marshal_watch();
        if(o.groove!=null){ ownship.groove=true; const s={ along:o.groove }; ${ball} } else { ownship.groove=false; ownship.balled=false; }
        return heard.splice(0); } };`)(o.clock ?? Date.UTC(2026, 11, 15, 12, 1, 29), { tod: o.tod ?? 'day', clouds: o.clouds ?? 'none' }) as Recovery
  }
  // holding: a Case III start answered, the push reached in the racetrack, and COMMENCING called
  const commenced = () => {
    const r = recovery('case3')
    r.step({ nm: 21, feet: 6000 })
    r.step({ nm: 21, feet: 6000, dt: 389 })
    r.call('COMMENCING')
    r.step({ nm: 20.4, feet: 5900 })
    return r
  }

  it('flies Case III from the stack to the ball as Marshal, Approach and the pilot call it', () => {
    const r = recovery('case3')
    const flight = [
      r.step({ nm: 21, feet: 6000 }),
      r.step({ nm: 21, feet: 6000, dt: 389 }), // the racetrack, to the push
      r.call('COMMENCING'),
      r.step({ nm: 20.4, feet: 5900 }),
      r.step({ nm: 18, feet: 5400 }),
      r.step({ nm: 16, feet: 4900 }),
      r.step({ nm: 9, feet: 1200, needles: { az: -0.5, gs: -0.4 } }), // needles alive outside 8 DME: Approach waits for the ACLS
      r.step({ nm: 6, feet: 1200, needles: { az: -0.5, gs: -0.4 } }),
      r.step({ nm: 5, feet: 1100, needles: { az: 0, gs: 0 } }),
      r.step({ nm: 0.8, feet: 350, groove: 1500 }),
      r.step({ nm: 0.7, feet: 330, groove: 1300 }),
      r.step({ nm: 0.5, feet: 250, groove: 900 }),
    ]
    expect(flight).toEqual([
      [
        'Marshal: 405, CASE III RECOVERY, CV-1 APPROACH',
        'Marshal: MARSHAL ON THE 176, 21, ANGELS 6',
        'Marshal: EXPECTED FINAL BEARING 356, EXPECTED APPROACH TIME 08',
        'Marshal: APPROACH BUTTON 2, ALTIMETER 29.92',
      ],
      [],
      ['405: COMMENCING, 29.92, STATE 6.0'],
      ['Marshal: 405, roger'],
      ['Marshal: 405, SWITCH APPROACH, BUTTON 2', '405: CHECKING IN, STATE 6.0', 'Approach: 405, FINAL BEARING 356'],
      ['405: PLATFORM'],
      [],
      ['Approach: 405, SAY NEEDLES', '405: FLY UP, FLY LEFT', 'Approach: 405, FLY YOUR NEEDLES'],
      [],
      [],
      ['Approach: 405, ¾ MILE, CALL THE BALL', '405: Hornet ball 6.0', 'Paddles: Roger ball'],
      [],
    ])
    for (const call of flight.flat()) expect(call.length).toBeLessThanOrEqual(80) // the radio log's line
  })

  it('leaves COMMENCING to the pilot: a descent from the stack without it is not one Marshal hears', () => {
    const r = recovery('case3')
    expect(r.calls()).toEqual([]) // nothing to call before Marshal has answered
    r.step({ nm: 21, feet: 6000 })
    expect(r.calls()).toEqual(['COMMENCING, 29.92, STATE 6.0 — EARLY 390s'])
    expect([r.step({ nm: 18, feet: 5400 }), r.step({ nm: 16, feet: 4900 }), r.step({ nm: 6, feet: 1200, needles: { az: 0, gs: 0 } })]).toEqual([[], [], []])
    r.call('COMMENCING')
    expect(r.calls()).toEqual([]) // called once
    expect(r.step({ nm: 6, feet: 1200, dt: 0.5 })).toEqual([]) // Marshal answers a second after the call, and the penetration's calls wait on him
    expect(r.step({ nm: 6, feet: 1200, dt: 0.5 })).toEqual(['Marshal: 405, roger', 'Marshal: 405, SWITCH APPROACH, BUTTON 2', '405: CHECKING IN, STATE 6.0', 'Approach: 405, FINAL BEARING 356', '405: PLATFORM']) // already down: the penetration's calls follow his roger at once
  })

  // The watches run before the core's step readies the nav suite, so a fresh
  // flight's first frame has no variation yet, and its bearings would read true
  // against the magnetic BRC and the displays.
  // The pilot spends a recovery start's first seconds on the stick: Marshal answers MARSHAL_START into it, and the
  // push and its timer run from his answer.
  it('holds Marshal\'s answer to a recovery start a few seconds, the push running from it', () => {
    const wait = Number(/\nconst MARSHAL_START=(\d+(?:\.\d+)?);/.exec(source)?.[1])
    expect(wait).toBeGreaterThanOrEqual(2)
    const first = { case1: 'Marshal: 405, CASE I, BRC', case2: 'Marshal: 405, CASE II, BRC', case3: 'Marshal: 405, CASE III RECOVERY' }
    for (const start of ['case1', 'case2', 'case3'] as const) {
      const r = recovery(start, { started: 100 })
      expect(r.step({ nm: 21, feet: 6000, dt: wait - 0.25 }), start).toEqual([]) // the pilot on the stick
      expect([r.state().marshal?.push ?? null, r.timer.running], start).toEqual([null, ''])
      expect(r.step({ nm: 21, feet: 6000, dt: 0.25 })[0], start).toMatch(new RegExp(`^${first[start]}`))
    }
    const r = recovery('case3', { started: 100 })
    r.step({ nm: 21, feet: 6000, dt: wait })
    expect(r.state().marshal?.push).toBe(100 + wait + r.timer.cd.seconds) // from the answer, on a whole minute (12:01:29 and the wait, then 12:08)
    expect(r.timer.cd.seconds).toBe(Math.round(360 + (60 - ((29 + wait) % 60)) % 60))
  })

  it('answers once the nav suite is ready, whose variation turns the bearings', () => {
    for (const start of ['case1', 'case2', 'case3'] as const) {
      const r = recovery(start)
      expect(r.step({ nm: 21, feet: 6000, cold: true })).toEqual([])
      expect(r.step({ nm: 21, feet: 6000 })[0]).toMatch(/^Marshal: 405, CASE I/)
    }
  })

  it('pushes on a whole minute of Zulu time, at least six minutes out, and runs it on the CD timer', () => {
    const r = recovery('case3')
    r.step({ nm: 21, feet: 6000 })
    expect(r.timer).toEqual({ cd: { seconds: 390 }, shown: 'cd', running: 'cd' })
    expect(r.state().marshal?.push).toBe(101 + 390)
    expect(recovery('case3', { clock: Date.UTC(2026, 11, 15, 12, 0, 59) }).step({ nm: 21, feet: 6000 })[2]).toBe('Marshal: EXPECTED FINAL BEARING 356, EXPECTED APPROACH TIME 07')
    expect(recovery('case3', { clock: Date.UTC(2026, 11, 15, 12, 58, 44) }).step({ nm: 21, feet: 6000 })[2]).toBe('Marshal: EXPECTED FINAL BEARING 356, EXPECTED APPROACH TIME 05') // past the hour
    const zone = process.env.TZ
    process.env.TZ = 'Asia/Kathmandu' // a player 5:45 off Zulu hears the same minute
    try {
      expect(recovery('case3').step({ nm: 21, feet: 6000 })[2]).toBe('Marshal: EXPECTED FINAL BEARING 356, EXPECTED APPROACH TIME 08')
    } finally {
      if (zone === undefined) delete process.env.TZ
      else process.env.TZ = zone
    }
  })

  it('hears a commencement more than ten seconds off the push as early or late', () => {
    const late = recovery('case3')
    late.step({ nm: 21, feet: 6000 })
    late.step({ nm: 21, feet: 6000, dt: 420 })
    expect(late.call('COMMENCING')).toEqual(['405: COMMENCING, 29.92, STATE 6.0 — LATE 30s'])
    expect(late.step({ nm: 20.4, feet: 5900 })).toEqual(['Marshal: 405, roger'])
    const early = recovery('case3')
    early.step({ nm: 21, feet: 6000 })
    early.step({ nm: 21, feet: 6000, dt: 100 })
    expect(early.call('COMMENCING')).toEqual(['405: COMMENCING, 29.92, STATE 6.0 — EARLY 290s'])
    const onTime = recovery('case3')
    onTime.step({ nm: 21, feet: 6000 })
    onTime.step({ nm: 21, feet: 6000, dt: 380 })
    expect(onTime.call('COMMENCING')).toEqual(['405: COMMENCING, 29.92, STATE 6.0']) // ten seconds early is on time
  })

  it('asks for the needles only at the ACLS lock between 8 and 4 DME', () => {
    const r = commenced()
    r.step({ nm: 16, feet: 4900 })
    expect(r.step({ nm: 7, feet: 1200, needles: null })).toEqual([]) // no needles: the ILS off, or the gear up
    expect(r.step({ nm: 3.9, feet: 1000, needles: { az: 0, gs: 0 } })).toEqual([]) // locked inside 4 DME: too late to fly the needles down
    expect(r.needles({ az: 0.1, gs: -0.1 })).toBe('ON, on') // the glideslope's word begins the line, the localiser's follows a comma
    expect(r.needles({ az: 0.5, gs: 0.5 })).toBe('FLY DOWN, FLY RIGHT') // the bars below and right: fly to them
    expect(r.needles({ az: -0.3, gs: -0.3 })).toBe('FLY UP, FLY LEFT')
  })

  it('answers a ball in sight, and not a CLARA', () => {
    const r = commenced()
    r.step({ nm: 16, feet: 4900 })
    expect(r.step({ nm: 0.7, feet: 330, groove: 1300, lens: { lat: 0, along: 1300, dev: -1.5 } })).toEqual(['Approach: 405, ¾ MILE, CALL THE BALL', '405: Hornet Clara 6.0'])
  })

  it('gives the Case I and II starts the case, the BRC and the altimeter, then stays silent to the ball', () => {
    for (const [start, answer] of [['case1', 'Marshal: 405, CASE I, BRC 005, ALTIMETER 29.92'], ['case2', 'Marshal: 405, CASE II, BRC 005, ALTIMETER 29.92']] as const) {
      const r = recovery(start)
      expect(r.step({ nm: 3, feet: 800 })).toEqual([answer])
      expect(r.calls()).toEqual([]) // the Case II start is past the holding: nothing to commence
      expect(r.step({ nm: 0.5, feet: 800 })).toEqual([]) // up the starboard side, clean: no approach, no ball
      expect(r.step({ nm: 1.2, feet: 600 })).toEqual([]) // the downwind and the abeam: zip lip
      expect(r.step({ nm: 0.9, feet: 400, groove: 1500 })).toEqual([]) // in the groove, outside three quarters of a mile
      expect(r.step({ nm: 0.7, feet: 350, groove: 1300 })).toEqual(['405: Hornet ball 6.0', 'Paddles: Roger ball'])
      expect(r.step({ nm: 0.5, feet: 250, groove: 900 })).toEqual([])
    }
  })

  it('calls the ball on every pass, a recovery under way or not, once a pass', () => {
    const r = recovery('free', { tod: 'night' })
    expect(r.step({ nm: 0.7, feet: 330, groove: 1300 })).toEqual(['405: Hornet ball 6.0', 'Paddles: Roger ball']) // no Approach to prompt it
    expect(r.step({ nm: 0.5, feet: 250, groove: 900 })).toEqual([])
    r.step({ nm: 1.5, feet: 600 }) // the bolter, and around again
    expect(r.step({ nm: 0.7, feet: 330, groove: 1300 })).toEqual(['405: Hornet ball 6.0', 'Paddles: Roger ball'])
  })

  it("offers the check-in airborne inside the control area, giving the jet's radial, DME, angels and state", () => {
    const r = recovery('free')
    r.step({ nm: 30, feet: 12000 })
    expect(r.calls()).toEqual(['MARSHAL, 180 FOR 30, ANGELS 12, STATE 6.0'])
    r.step({ nm: 50.5, feet: 12000 })
    expect(r.calls()).toEqual([]) // outside the carrier control area
    r.step({ nm: 0, feet: 60, grounded: true })
    expect(r.calls()).toEqual([]) // on the deck
    r.step({ nm: 49, feet: 20000 })
    expect(r.call('MARSHAL')).toEqual(['405: MARSHAL, 180 FOR 49, ANGELS 20, STATE 6.0'])
    expect(r.calls()).toEqual([]) // checked in: no second check-in
    expect(r.step({ nm: 49, feet: 20000, dt: 0.5 })).toEqual([])
    expect(r.step({ nm: 49, feet: 20000, dt: 0.5 })).toEqual(['Marshal: 405, CASE I, BRC 005, ALTIMETER 29.92']) // a second after the call
    for (const call of r.calls()) expect(call.length).toBeLessThanOrEqual(80)
  })

  it('answers the check-in with the case the conditions give, and the holding fix in Cases II and III', () => {
    const answer = (tod: string, clouds: string) => {
      const r = recovery('free', { tod, clouds })
      r.step({ nm: 30, feet: 12000 })
      r.call('MARSHAL')
      return [r.step({ nm: 30, feet: 12000 }), r.state().marshal?.case, r.calls()]
    }
    const one = [['Marshal: 405, CASE I, BRC 005, ALTIMETER 29.92'], 1, []]
    expect(answer('day', 'none')).toEqual(one)
    expect(answer('day', 'cumulus')).toEqual(one) // fair-weather cumulus: no ceiling
    expect(answer('day', 'high_stratus')).toEqual(one) // a 6,000 ft ceiling is above Case I's 3,000
    expect(answer('day', 'mid_stratus')).toEqual([
      ['Marshal: 405, CASE II, BRC 005, ALTIMETER 29.92', 'Marshal: MARSHAL ON THE 176, 21, ANGELS 6', 'Marshal: EXPECTED APPROACH TIME 08'],
      2,
      ['COMMENCING, 29.92, STATE 6.0 — EARLY 389s'], // answered at 12:01:31 for 12:08
    ])
    const three = [
      [
        'Marshal: 405, CASE III RECOVERY, CV-1 APPROACH',
        'Marshal: MARSHAL ON THE 176, 21, ANGELS 6',
        'Marshal: EXPECTED FINAL BEARING 356, EXPECTED APPROACH TIME 08',
        'Marshal: APPROACH BUTTON 2, ALTIMETER 29.92',
      ],
      3,
      ['COMMENCING, 29.92, STATE 6.0 — EARLY 389s'],
    ]
    expect(answer('day', 'low_stratus')).toEqual(three) // a 300 ft ceiling
    expect(answer('night', 'none')).toEqual(three)
    expect(answer('night', 'cumulus')).toEqual(three)
  })

  it('flies Case II from the fix zip lip after the roger, to the ball', () => {
    const r = recovery('free', { clouds: 'mid_stratus' })
    r.step({ nm: 21, feet: 6000 })
    r.call('MARSHAL')
    r.step({ nm: 21, feet: 6000 })
    r.step({ nm: 21, feet: 6000, dt: 389 })
    expect(r.call('COMMENCING')).toEqual(['405: COMMENCING, 29.92, STATE 6.0'])
    expect(r.step({ nm: 20, feet: 5500 })).toEqual(['Marshal: 405, roger'])
    expect([r.step({ nm: 10, feet: 1200 }), r.step({ nm: 4, feet: 1200, needles: { az: 0, gs: 0 } })]).toEqual([[], []]) // no penetration calls, no needles
    expect(r.step({ nm: 0.7, feet: 350, groove: 1300 })).toEqual(['405: Hornet ball 6.0', 'Paddles: Roger ball'])
  })

  it('ends the recovery at the trap or on leaving the control area, and the jet checks in afresh', () => {
    const trap = recovery('case1')
    trap.step({ nm: 3, feet: 800 })
    trap.step({ nm: 0, feet: 60, trapped: true })
    expect([trap.state().marshal, trap.calls()]).toEqual([null, []]) // the hook can take a wire before the wheels are down
    trap.step({ nm: 10, feet: 3000 }) // shot off the catapult again
    expect(trap.calls()).toEqual(['MARSHAL, 180 FOR 10, ANGELS 3, STATE 6.0'])
    const away = recovery('case3')
    away.step({ nm: 21, feet: 6000 })
    away.step({ nm: 50.5, feet: 6000 })
    expect([away.state().marshal, away.calls()]).toEqual([null, []])
    away.step({ nm: 40, feet: 6000 })
    expect(away.calls()).toEqual(['MARSHAL, 180 FOR 40, ANGELS 6, STATE 6.0'])
  })

  it('is wired into the LSO watch, every spawn and the world step', () => {
    expect(source).toMatch(/\n\t\t\tif\(!ownship\.groove && lineup<5 && ownship\.speed<105\) ownship\.groove=true;\n\t\t\tif\(ownship\.groove && !ownship\.balled && s\.along<0\.75\*1852\)\{ ownship\.balled=true; ball_time\(\); \}/) // armed in the groove
    expect(source).toMatch(/\n\t\t\township\.pass=pass_start\(\); ownship\.waved=false; ownship\.groove=false; ownship\.balled=false;/) // a fresh pass
    expect(lift('reset_ownship')).toMatch(/ownship\.groove=false; ownship\.balled=false;/)
    expect(lift('reset_ownship')).toMatch(/\n\tmarshal=null;/)
    expect(source).toMatch(/function step_world\(dt\)\{[^\n]*\n\t[^\n]*marshal_watch\(\); picture_watch\(\);/)
    expect(source).toMatch(/st==="groove"\)\{(?:(?!st===")[\s\S])*?\n\t\t\} {3}\/\/ configured and in the groove, past Marshal/) // the groove start begins no recovery
  })
})

// The UFC BU display (25.4): the DDI's backup frequency control for comm 1 and comm 2.
describe('the UFC BU display', () => {
  const pb = (...buttons: number[]) => `for(const b of ${JSON.stringify(buttons)}) backup_press(b);`
  const drawn = (setup: string) => cockpit<{ legends: [number, string, boolean, boolean][]; text: [string, number, number][] }>(`${setup} const legends=[], text=[], ddi_legend=(x,b,label,on,boxed)=>legends.push([b,label,on,boxed]);
    const x=new Proxy({}, { get:(t,k)=>k==="fillText"?(s,px,py)=>text.push([String(s),px,py]):()=>{}, set:()=>true }); ddi_backup(x); return { legends, text };`)
  it('lays the keypad down the display\'s sides, the radios across its top, and ENT, CLR and OVRD', () => {
    const { legends } = drawn('')
    const at = (label: string) => legends.find((l) => l[1] === label)?.[0]
    expect(['1', '2', '3', '4', '5'].map(at)).toEqual([5, 4, 3, 2, 1]) // down the left
    expect(['6', '7', '8', '9', '0'].map(at)).toEqual([11, 12, 13, 14, 15]) // and the right
    expect(['COM1', 'COM2', 'OVRD', 'ENT', 'CLR'].map(at)).toEqual([6, 7, 10, 20, 16])
    expect(legends).toHaveLength(15)
    expect(legends.every((l) => l[2])).toBe(true); expect(legends.some((l) => l[3])).toBe(false)
  })
  it('shows nothing of a radio until COM1 or COM2 is pressed', () => {
    expect(drawn('').text).toEqual([])
  })
  it('shows the radio selected, the frequency it is working, and the scratchpad over them', () => {
    expect(drawn(pb(6)).text).toEqual([['', 256, 206], ['COM1', 256, 246], ['305.000', 256, 286]])
    expect(drawn(pb(7)).text).toEqual([['', 256, 206], ['COM2', 256, 246], ['305.000', 256, 286]])
    expect(drawn(pb(6, 5, 4, 3)).text[0]).toEqual(['123', 256, 206])
  })
  it('stores a keyed frequency with ENT as the mission computer\'s for the radio, and OVRD puts the radio on it, boxed', () => {
    const d = drawn(pb(6, 4, 12, 1, 3, 1, 15, 20)) // 2 7 5 3 5 0, ENT
    expect(d.text).toEqual([['', 256, 206], ['COM1', 256, 246], ['305.000', 256, 286]]) // stored, and the radio still on its own channel
    const over = drawn(pb(6, 4, 12, 1, 3, 1, 15, 20, 10))
    expect(over.text[2]).toEqual(['275.350', 256, 286])
    expect(over.legends.find((l) => l[1] === 'OVRD')?.[3]).toBe(true)
    expect(cockpit(`${pb(6, 4, 12, 1, 3, 1, 15, 20, 10)} return [uhf.one.stored,uhf.one.override,uhf.two.override,communication.tuned(uhf.one)];`)).toEqual([275350, true, false, 275350])
  })
  it('clears the scratchpad with CLR, and keeps an entry that is not a frequency', () => {
    expect(drawn(pb(6, 5, 4, 16)).text[0][0]).toBe('')
    expect(drawn(pb(6, 5, 4, 3, 20)).text[0][0]).toBe('123')
  })
  it('shows the guard frequency for the radio G XMT has on guard', () => {
    expect(drawn(pb(6) + ' uhf.panel.guard="one";').text[2][0]).toBe('243.000')
    expect(drawn(pb(7) + ' uhf.panel.guard="one";').text[2][0]).toBe('305.000')
  })
  it('takes no press off its pushbuttons, and redraws the UFC on one it takes', () => {
    expect(cockpit('return [backup_press(8),backup_press(17),ufc_dirty,backup_press(6),ufc_dirty];')).toEqual([false, false, false, true, true])
  })
  it('is on the SUPT menu at its pushbutton, with its own page', () => {
    expect(source).toMatch(/\[16,"UFC BU","backup"\]/)
    expect(source).toMatch(/backup:\{draw:ddi_backup,press:backup_press\}/)
  })
})

// The mission's IFF and COMM files on the MUMI display (figure 2-21).
describe('the MUMI display\'s IFF and COMM files', () => {
  it('reads the mission\'s codes back into the IFF', () => {
    expect(cockpit('squawk.transponder.codes.three="7700"; squawk.interrogator.codes.one="73"; const took=mumi_press(8); return [took,squawk.transponder.codes.three,squawk.interrogator.codes.one,loads,mumi.file];'))
      .toEqual([true, '1200', '11', ['IFF'], 'IFF'])
  })
  it('reads the mission\'s presets back into both radios, and redraws the UFC', () => {
    expect(cockpit('uhf.one.presets[0]=251000; uhf.two.presets[3]=251000; uhf.one.presets[9]=251000; const took=mumi_press(13); return [took,uhf.one.presets[0],uhf.two.presets[3],uhf.one.presets[9],ufc_dirty];'))
      .toEqual([true, 305000, 318500, 251000, true]) // a preset the mission does not carry keeps what was keyed
  })
  it('takes them in flight too, as the GPS files and unlike the waypoints', () => {
    expect(cockpit('return [mumi_press(8),mumi_press(13),mumi_press(5)];', { grounded: false })).toEqual([true, true, false])
  })
  it('reads neither from a memory unit that does not carry it', () => {
    expect(cockpit('squawk.transponder.codes.three="7700"; return [mumi_press(8),mumi_press(13),squawk.transponder.codes.three];', { files: ['WYPT', 'TCN'] })).toEqual([false, false, '7700'])
  })
  it('has them in every mission\'s memory unit', () => {
    const navigation = readFileSync(fileURLToPath(new URL('./navigation.ts', import.meta.url)), 'utf8')
    expect(navigation).toMatch(/'GPS ALM', 'IFF', 'COMM'\]/)
  })
})

// The APU accumulator (2.4.2.2, 2.7.4, the APU ACCUM procedure) and HYD ISOL.
describe('the APU accumulator', () => {
  const run = (body: string, o: Jet = {}) => cockpit<unknown>(body, o)
  it('is spent by the emergency gear extension, which raises APU ACCUM', () => {
    expect(run('const a=[apu_accumulator,accumulator_low()]; pit_press("gear.emergency",0); return [a,[apu_accumulator,accumulator_low()]];')).toEqual([[1, false], [0, true]])
  })
  it('recharges by itself on the wheels: ten seconds to put the caution out, twenty for a full charge', () => {
    expect(run('apu_accumulator=0; const r=[]; for(const t of [9.5,1,9,1]){ accumulator_step(t); r.push([Math.round(apu_accumulator*1000)/1000,accumulator_low()]); } return r;', { grounded: true }))
      .toEqual([[0.475, true], [0.525, false], [0.975, false], [1, false]])
  })
  it('does not recharge in flight with HYD ISOL at NORM', () => {
    expect(run('apu_accumulator=0; accumulator_step(30); return apu_accumulator;')).toBe(0)
  })
  it('recharges in flight while HYD ISOL is held at ORIDE, which a click holds for the twenty seconds', () => {
    expect(run('apu_accumulator=0; pit_press("hydraulic.isolate",0); const held=[isolate_held()]; for(let k=0;k<25;k++){ sim_time+=1; if(k===19) held.push(isolate_held()); accumulator_step(1); } held.push(isolate_held()); return [held,Math.round(apu_accumulator*1000)/1000];'))
      .toEqual([[true, true, false], 1])
    expect(run('apu_accumulator=0; pit_press("hydraulic.isolate",0); const low=[]; for(let k=1;k<=11;k++){ sim_time+=1; accumulator_step(1); if(k===9||k===11) low.push(accumulator_low()); } return low;')).toEqual([true, false]) // the caution out ten seconds in
  })
  it('does not recharge without hydraulic system 2', () => {
    expect(run('apu_accumulator=0; accumulator_step(30); return apu_accumulator;', { grounded: true, pump: false })).toBe(0)
  })
  it('is stepped each frame, and raises the DDI\'s APU ACCUM caution', () => {
    expect(source).toMatch(/\n\taccumulator_step\(dt\);/)
    expect(source).toMatch(/\n\tif\(accumulator_low\(\)\) captions\.push\("APU ACCUM"\);/)
  })
})

// The video record mode selector (2.13.8.7) and the RCDR ON light it drives.
describe('the video record mode selector', () => {
  it('goes up to MAN and down to AUTO from OFF', () => {
    expect(cockpit('const r=[taping]; for(const d of [1,1,-1,-1,-1,0]){ pit_press("recorder",d); r.push(taping); } return r;')).toEqual(['automatic', 'off', 'manual', 'off', 'automatic', 'automatic', 'off'])
  })
  it('records continuously at MAN, in a weapon\'s master mode at AUTO, never at OFF, and only on ac power', () => {
    const on = (taping: string, o: Jet = {}) => cockpit<boolean>(`taping=${JSON.stringify(taping)}; return recording();`, o)
    expect([on('manual'), on('automatic'), on('off')]).toEqual([true, false, false])
    expect([on('manual', { master: '9m' }), on('automatic', { master: '9m' }), on('off', { master: '9m' })]).toEqual([true, true, false])
    expect(on('manual', { ac: false })).toBe(false)
  })

})

// The headset's standing tones hold until the next call, so they are stepped
// with the jet (tones_update, beside cautions_update) and not by a drawn HUD:
// drawn, they froze in the display, chase, flypast and padlock views and
// played on through a crash.
describe('the headset\'s tones, stepped with the jet', () => {
  interface Step { crash?: number; master?: string; lockon?: boolean; tacan?: boolean; yaw?: number; alpha?: number; grounded?: boolean; view?: string; gear?: number; looking?: boolean; arm?: boolean }
  interface Heard { seeker: unknown[]; tacan: unknown[]; departure: unknown[]; pickle: unknown[]; boxed: boolean; keyed: number }
  const step = (o: Step = {}) => new Function('o', `const heard={}; const audio_seeker=(...a)=>{ heard.seeker=a; }, audio_tacan=(...a)=>{ heard.tacan=a; }, audio_departure=(...a)=>{ heard.departure=a; }, audio_pickle=(...a)=>{ heard.pickle=a; }, release_tone=()=>0.7;
    let crash_t=o.crash??0, master=o.master??"9m", seeker_now=null, hud_boxed=null, departure_drive=[0,0], growl_force=null, sim_time=10, glance=3;
    const cfg={ view:o.view??"chase" }, STATE={ omega:0, alpha:3 }, last_out=[0,(o.yaw??0)/57.2958,0,(o.alpha??0)/57.2958], ownship={ gear:o.gear??1, grounded:!!o.grounded };
    const target={ name:"bandit" }, hud_target=()=>target, hud_landing=()=>(ownship.gear??1)<0.02, seeker_look=()=>o.looking===false?{ line:null, quarry:null, lockon:false, drinking:0 }:{ line:{ x:0, y:0, z:-1 }, quarry:o.lockon?target:null, lockon:!!o.lockon, drinking:o.lockon?0.5:0 };
    const fed=()=>true, buses={ ac:true }, arms={ arm:o.arm??true }, tacan=()=>o.tacan?{ ident:"CVN" }:null, communication={ sounding:(ident,clock)=>{ heard.keyed=clock; return true; } }, uhf={ panel:{ volume:{ weapon:0.8, tacan:0.6 } } };
    ${lift('tones_update')} tones_update(); return { ...heard, boxed:hud_boxed===target };`)(o) as Heard
  const toned = (o: Step = {}) => { const { keyed: _, ...rest } = step(o); return rest }
  const loud = { lockon: true, tacan: true, yaw: 50, alpha: 40 }

  it('sound the lock tone, the TACAN ident, the departure tone and the release tone whatever the view, and box the target for the recorder', () => {
    for (const view of ['chase', 'ddi', 'flypast', 'weapon', 'hud']) {
      expect(toned({ ...loud, view })).toEqual({ seeker: [2, 0.5, 0.8], tacan: [true, 0.6], departure: [0.5, true], pickle: [0.7], boxed: true })
    }
    expect(step({ ...loud, lockon: false }).seeker).toEqual([1, 0, 0.8]) // the search growl
  })

  it('key the TACAN ident on the wall clock, not the world\'s, so time compression cannot step over its letters', () => {
    expect(step(loud).keyed).toBe(3) // glance, where the world's clock reads 10
  })

  it('silence all four at a crash', () => {
    const heard = step({ ...loud, crash: 1 })
    expect(heard.seeker[0]).toBe(0)
    expect(heard.tacan[0]).toBe(false)
    expect(heard.departure).toEqual([0, false])
    expect(heard.pickle).toEqual([0])
  })

  it('give the growl to a seeker that looks, and none to one that returns nothing: out of 9M, under the landing symbology, or with no round aboard', () => {
    expect(step({ ...loud, looking: false }).seeker[0]).toBe(0)
    expect(lift('tones_update')).toMatch(/audio_seeker\(dead\|\|!fed\(4,"a"\)\|\|!arms\.arm\|\|!seeker_now\.line\?0:/)
  })

  it('keep the seeker silent at MASTER ARM SAFE, growl and lock tone alike, and the other tones sounding (#268)', () => {
    const safe = step({ ...loud, arm: false })
    expect(safe.seeker[0]).toBe(0)
    expect(step({ ...loud, lockon: false, arm: false }).seeker[0]).toBe(0)
    expect([safe.tacan, safe.departure, safe.boxed]).toEqual([[true, 0.6], [0.5, true], true]) // the TACAN ident, the departure tone and the recorder's target go on
  })

  it('are stepped beside cautions_update and in the crash branch, and draw_hud only draws', () => {
    const fly = lift('fly_player')
    expect(fly).toMatch(/\n\t\tcautions_update\(dt\);[^\n]*\n\t\ttones_update\(\); baro_update\(\);/)
    expect(fly).toMatch(/if\(crash_t>0\|\|mission_done\)\{\n\t\ttones_update\(\);/)
    const hud = lift('draw_hud')
    for (const call of ['audio_seeker(', 'audio_tacan(', 'audio_departure(', 'audio_pickle(', 'hud_boxed=', 'seeker_look(', 'departure_drive=']) expect(hud).not.toContain(call)
  })
})

