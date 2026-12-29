// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { HORNET, MESSAGES, raised, SPOKEN, voice_queue, voice_step, type Message } from './voice'

// The voice alert system (NATOPS A1-F18AC-NFM-000 2.17.3, GPWS 2.17.5). The
// queue is imported; the caution tone's hand-over to the voice and the GPWS
// gear-up landing condition live in engine.ts, which cannot be imported (WebGL
// at module scope), so they are read as text and run against stand-ins, as
// hud-status.test.ts does.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const tool = readFileSync(fileURLToPath(new URL('../../../tools/voice.py', import.meta.url)), 'utf8')
const tail = /\n\tcaution_list=rows;\n[\s\S]*?\n\tvoice_step\(voice,sim_time,glance,active,audio_voice\); \}\n/.exec(source)?.[0] ?? ''
const constants = ['DDI_CAPTIONS', 'relight', 'BATTERY_VOICES'].map((n) => new RegExp(`\\nconst ${n}=[^\\n]*\\n`).exec(source)?.[0] ?? '').join('')
const ground = /\n\t\t\t\{ const slow=\(ownship\.cas\?\?ownship\.speed\)<102\.9;[\s\S]*?gpws\.waveoff\)>60; \}\n/.exec(source)?.[0] ?? ''

const LENGTH: Record<Message, number> = { 'PULL UP': 1.3, POWER: 1.3, 'ROLL LEFT': 1.7, 'ROLL RIGHT': 1.7, 'ENGINE FIRE LEFT': 2.8, 'ENGINE FIRE RIGHT': 2.7, 'CHECK GEAR': 1.7, ALTITUDE: 1.7, 'FLIGHT CONTROLS': 2.6, 'ENGINE LEFT': 2.1, 'ENGINE RIGHT': 2, 'FUEL LOW': 1.6, BINGO: 1.1 }

// Runs the queue at 10 Hz of the world's clock from 0 to end seconds, with the
// messages each time has on, and returns what started when; rate is the time
// compression, the world's seconds to a wall second.
function listen(end: number, on: (time: number) => Message[], rate = 1): [number, Message][] {
  const queue = voice_queue(), heard: [number, Message][] = []
  for (let tick = 0; tick <= end * 10; tick++) {
    const time = tick / 10
    voice_step(queue, time, time / rate, new Set(on(time)), (message) => { heard.push([time, message as Message]); return LENGTH[message as Message] })
  }
  return heard
}
const between = (time: number, from: number, to: number) => time >= from && time < to

describe('the voice alert queue', () => {
  it('announces a message once when its condition comes on, with no reset', () => {
    expect(listen(100, () => ['FUEL LOW'])).toEqual([[0, 'FUEL LOW']])
    expect(listen(100, (t) => (t >= 12 ? ['ENGINE LEFT'] : []))).toEqual([[12, 'ENGINE LEFT']])
  })

  it('announces again only after the condition has been gone for 5 seconds and returns', () => {
    const flicker = listen(60, (t) => (between(t, 10.1, 14.9) ? [] : ['ENGINE RIGHT'])) // gone 4.8 s
    expect(flicker).toEqual([[0, 'ENGINE RIGHT']])
    const recurs = listen(60, (t) => (between(t, 10.1, 15.5) ? [] : ['ENGINE RIGHT'])) // gone 5.4 s
    expect(recurs).toEqual([[0, 'ENGINE RIGHT'], [15.5, 'ENGINE RIGHT']])
  })

  it('never interrupts a message: a higher priority one waits for it and a short gap', () => {
    const heard = listen(20, (t) => (t >= 1 ? ['FUEL LOW', 'ENGINE FIRE LEFT'] : ['FUEL LOW']))
    expect(heard[0]).toEqual([0, 'FUEL LOW'])
    expect(heard[1][1]).toBe('ENGINE FIRE LEFT')
    expect(heard[1][0]).toBeGreaterThanOrEqual(1.6)
    expect(heard[1][0]).toBeLessThan(2.1)
  })

  it('takes the waiting messages in priority order, the fires left before right', () => {
    const heard = listen(29, (t) => (t < 0.5 ? ['BINGO'] : ['BINGO', 'FUEL LOW', 'ENGINE RIGHT', 'ENGINE FIRE RIGHT', 'ENGINE FIRE LEFT']))
    expect(heard.map(([, message]) => message)).toEqual(['BINGO', 'ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT', 'ENGINE RIGHT', 'FUEL LOW'])
  })

  it('drops a waiting message whose condition clears before its turn, and says it if it returns', () => {
    const heard = listen(40, (t) => ['ENGINE FIRE LEFT', ...(between(t, 1, 2) || t >= 20 ? ['FLIGHT CONTROLS' as Message] : [])])
    expect(heard).toEqual([[0, 'ENGINE FIRE LEFT'], [20, 'FLIGHT CONTROLS']])
  })

  it('repeats BINGO every 30 seconds and CHECK GEAR every 8 while their conditions hold', () => {
    expect(listen(100, () => ['BINGO']).map(([time]) => time)).toEqual([0, 30, 60, 90])
    expect(listen(30, () => ['CHECK GEAR']).map(([time]) => time)).toEqual([0, 8, 16, 24])
    expect(listen(100, (t) => (t < 40 ? ['BINGO'] : [])).map(([time]) => time)).toEqual([0, 30]) // refuelled
  })

  it('plays each message out at its own length while the world runs fast, its repeats on the world\'s clock', () => {
    const fast = listen(120, () => ['BINGO'], 64) // 1.1 s of BINGO and the gap are 90 s of the world at 64x
    expect(fast.map(([time]) => time)).toHaveLength(2)
    expect(fast[1][0]).toBeGreaterThanOrEqual(64 * (LENGTH.BINGO + 0.3) - 1e-9); expect(fast[1][0]).toBeLessThan(64 * (LENGTH.BINGO + 0.3) + 0.2) // the first 10 Hz tick after it
    expect(listen(30, () => ['BINGO'], 0.25).map(([time]) => time)).toEqual([0, 30]) // slow motion: the repeat is the world's 30 s, two minutes of the pilot's
    const waiting = listen(300, (t) => (t >= 1 ? ['FUEL LOW', 'ENGINE FIRE LEFT'] : ['FUEL LOW']), 16)
    expect(waiting[1][1]).toBe('ENGINE FIRE LEFT')
    expect(waiting[1][0]).toBeGreaterThanOrEqual(16 * (LENGTH['FUEL LOW'] + 0.3) - 1e-9) // FUEL LOW is never cut short
    expect(waiting[1][0]).toBeLessThan(16 * (LENGTH['FUEL LOW'] + 0.3) + 0.2)
    const late = listen(300, (t) => (t >= 41 ? ['FUEL LOW', 'ENGINE FIRE LEFT'] : t >= 40 ? ['FUEL LOW'] : []), 16) // the world 40 s in, the pilot 2.5 s
    expect(late.map(([, message]) => message)).toEqual(['FUEL LOW', 'ENGINE FIRE LEFT'])
    expect(late[1][0]).toBeGreaterThanOrEqual(40 + 16 * (LENGTH['FUEL LOW'] + 0.3) - 1e-9)
    expect(late[1][0]).toBeLessThan(40 + 16 * (LENGTH['FUEL LOW'] + 0.3) + 0.2)
  })
})

describe('the messages', () => {
  it('are raised by cautions and warnings the engine shows', () => {
    const flameouts = source.includes('captions.push(FLAMEOUT_CAPTIONS[e])') && source.includes('FLAMEOUT_CAPTIONS=["L FLAMEOUT","R FLAMEOUT"]') // the per-engine FLAMEOUT captions
    for (const key of Object.keys(SPOKEN)) expect(new RegExp(`push\\("${key}"[,)]`).test(source) || (flameouts && /^[LR] FLAMEOUT$/.test(key)), key).toBe(true)
    expect(SPOKEN.FLAMEOUT).toEqual(['ENGINE LEFT', 'ENGINE RIGHT'])
    expect(SPOKEN['FUEL LO']).toEqual(['FUEL LOW']) // BINGO speaks from its own row, beside FUEL LO
  })

  it('put the GPWS recovery calls ahead of every other cue (NATOPS 2.17.4.3.1, 2.17.5.4)', () => {
    expect(MESSAGES.slice(0, 4)).toEqual(['PULL UP', 'POWER', 'ROLL LEFT', 'ROLL RIGHT'])
  })

  it('repeat a GPWS recovery call back to back while the warning holds, and stop when it clears', () => {
    const heard = listen(8, (t) => (t < 5 ? ['PULL UP'] : []))
    expect(heard.map(([time]) => time)).toEqual([0, 1.6, 3.2, 4.8])
    expect(heard.every(([, message]) => message === 'PULL UP')).toBe(true)
  })

  it('rank ALTITUDE, the low-altitude warnings\' call, after the GPWS call and ahead of the cautions (NATOPS 2.17.3)', () => {
    expect(MESSAGES.indexOf('ALTITUDE')).toBe(MESSAGES.indexOf('CHECK GEAR') + 1)
    expect(MESSAGES.indexOf('ALTITUDE')).toBeLessThan(MESSAGES.indexOf('FLIGHT CONTROLS'))
  })

  it('each have a recording, generated by tools/voice.py speaking the message twice', () => {
    for (const message of MESSAGES) {
      const name = message.toLowerCase().replace(/ /g, '-')
      const entry = new RegExp(`"${name}": \\(\\("([^"]+)", "([^"]+)"\\), [\\d.]+, [\\d.]+\\)`).exec(tool)
      expect(entry, message).not.toBeNull()
      const said = (text: string) => text.replace(/[.,!]/g, '').toUpperCase()
      expect([said(entry![1]), said(entry![2])], message).toEqual([message, message])
      expect(existsSync(fileURLToPath(new URL(`../assets/voice/${name}.mp3`, import.meta.url))), `${name}.mp3`).toBe(true)
    }
  })
})

type Row = [string, string, boolean]
interface Moment { rows: Row[]; ready: boolean; dt?: number; rate?: number; gear?: boolean; altitude?: boolean; call?: string; test?: boolean; captions?: string[]; battery?: boolean; grounded?: boolean; rpm?: number; reset?: boolean; essential?: boolean; fire?: boolean; start?: boolean }
interface Result { tones: string[]; lamp: boolean; active: string[] }
// Runs cautions_update's tail once per moment, and returns each moment's tones,
// the MASTER CAUTION lamp and the messages handed to the queue. The fuel is under
// FUEL LO and BINGO as its rows say, except for a FUEL LO a FLBIT raised (test).
// The DDI's captions are the rows' own, as cautions_update maps them, unless the
// moment names them (the flameouts and the generators come from the core); the
// moment also sets the battery, the wheels, both engines' rpm and a MASTER
// CAUTION press (reset), and a fresh jet's first step (start).
function cautions(moments: Moment[]): Result[] {
  if (!tail) throw new Error('cautions_update tail not found in engine.ts')
  const run = new Function('raised', 'HORNET', 'moments', `let caution_keys=new Set(), voice_active=new Set(), caution_lamp=false, caution_start=false, bingo_nag=0, caution_toned=-1e9, caution_free=-1e9, caution_list=[], sim_time=0, glance=0, ready=false, tones=[], active_passed=[], altitude_called=-Infinity;
    const voice={ calls:HORNET }, gpws={gear:false, call:""}, ownship={ grounded:false, gauges:{} }; ${constants}
    let buses={ ac:true, essential:true }, firetest=false; const fed=()=>true; const fire_testing=()=>firetest;
    const audio_caution=()=>{ tones.push("caution"); return 0.5; }, audio_voiced=(c)=>ready&&c!=="CAUTION", audio_voice=()=>0;
    const voice_step=(queue,time,wall,set)=>{ active_passed=[...set]; };
    function cautions_update(rows,test,m,dt){ const low=!test&&rows.some((r)=>r[0]==="FUEL LO"), below=!test&&rows.some((r)=>r[0]==="BINGO"||r[0]==="FUEL LO");
      const captions=m.captions??rows.map((r)=>DDI_CAPTIONS[r[0]]).filter(Boolean), battery=!!m.battery; ${tail}
    return moments.map((m)=>{ ready=m.ready; gpws.gear=!!m.gear; gpws.call=m.call??""; tones=[]; const dt=m.dt??1/60; sim_time+=dt; glance+=dt/(m.rate??1); if(m.altitude) altitude_called=sim_time;
      ownship.grounded=!!m.grounded; ownship.gauges={ rpmL:m.rpm??0, rpmR:m.rpm??0 }; if(m.reset) caution_lamp=false; if(m.start){ caution_keys.clear(); caution_start=true; }
      buses={ ac:!m.battery, essential:m.essential??true }; firetest=!!m.fire;
      cautions_update(m.rows,!!m.test,m,dt); return { tones, lamp:caution_lamp, active:active_passed }; });`)
  return run(raised, HORNET, moments) as Result[]
}
const row = (key: string, red = false): Row => [key, key, red]

describe('the voice alerts on the panel systems (#17, #116)', () => {
  it('hands both fire calls to the queue through a fire and bleed air test, on the batteries too (2.14.5, 2.17.3)', () => {
    expect(cautions([{ rows: [], ready: true, fire: true }])[0].active).toEqual(['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT'])
    expect(cautions([{ rows: [], ready: true, fire: true, battery: true }])[0].active).toEqual(['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT'])
    expect(cautions([{ rows: [], ready: true }])[0].active).toEqual([])
  })

  it('says nothing with the essential bus dead', () => {
    expect(cautions([{ rows: [row('L ENG FIRE', true)], ready: true, fire: true, battery: true, essential: false }])[0].active).toEqual([])
  })
})

describe('the voice takes over from the caution tone', () => {
  it('announces a voiced caution in place of the master caution tone, and still lights the lamp', () => {
    const [voiced] = cautions([{ rows: [row('FUEL LO'), row('BINGO')], ready: true }])
    expect(voiced.tones).toEqual([])
    expect(voiced.lamp).toBe(true)
    expect(voiced.active.sort()).toEqual(['BINGO', 'FUEL LOW'])
  })

  it('gives a FIRE warning its voice alone, with no tone and no MASTER CAUTION (2.17.2.1, 2.17.3)', () => {
    const [fire] = cautions([{ rows: [row('L ENG FIRE', true)], ready: true }])
    expect(fire.tones).toEqual([])
    expect(fire.lamp).toBe(false)
    expect(fire.active).toEqual(['ENGINE FIRE LEFT'])
    const [unready] = cautions([{ rows: [row('R ENG FIRE', true)], ready: false }])
    expect(unready.tones).toEqual([]) // no warning tone behind a voice that cannot play
  })

  it('calls both ENGINE FIRE voices, left first, for the fuel fire that lights both FIRE lights (2.14.1)', () => {
    const [fire] = cautions([{ rows: [row('FUEL FIRE', true)], ready: true }])
    expect(fire.active).toEqual(['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT'])
    expect(fire.tones).toEqual([])
  })

  it('tones a caution with no voice, alongside a voiced one', () => {
    const [both] = cautions([{ rows: [row('CANOPY'), row('FCS')], ready: true }])
    expect(both.tones).toEqual(['caution'])
    expect(both.active).toEqual(['FLIGHT CONTROLS'])
  })

  it('lights MASTER CAUTION for the jet\'s cautions only, not for the game\'s damage cues (2.17.2.1)', () => {
    const [damage] = cautions([{ rows: [row('FUEL LEAK'), row('STRUCTURE'), row('R GEAR', true)], ready: true }])
    expect(damage).toMatchObject({ tones: [], lamp: false })
    const [flameout] = cautions([{ rows: [], captions: ['L FLAMEOUT'], ready: true }])
    expect(flameout.lamp).toBe(true)
    expect(flameout.tones).toEqual([]) // its ENGINE LEFT voice replaces the tone
    expect(cautions([{ rows: [], captions: ['L FLAMEOUT'], ready: false }])[0].tones).toEqual(['caution'])
  })

  it('lights MASTER CAUTION with its tone for one generator off the line (2.5.1.1)', () => {
    const [gen] = cautions([{ rows: [], captions: ['R GEN'], ready: true }])
    expect(gen).toMatchObject({ tones: ['caution'], lamp: true })
  })

  it('on the battery lights MASTER CAUTION with no tone, and keeps only the FIRE voices (2.5.1.1, 2.17.3)', () => {
    const [dual] = cautions([{ rows: [row('L ENG FIRE', true), row('FUEL LO'), row('BINGO')], battery: true, ready: true, gear: true, altitude: true }])
    expect(dual.lamp).toBe(true)
    expect(dual.tones).toEqual([])
    expect(dual.active).toEqual(['ENGINE FIRE LEFT'])
    expect(cautions([{ rows: [], battery: true, ready: true }])[0]).toMatchObject({ lamp: true, tones: [] }) // the dual failure alone
    const minute = cautions(Array.from({ length: 3700 }, () => ({ rows: [row('BINGO')], battery: true, ready: false })))
    expect(minute.flatMap((m) => m.tones)).toEqual([]) // nor the BINGO repeat
  })

  // 2.17.2.1: with weight on wheels and a caution still present, a reset MASTER
  // CAUTION comes back on with its tone when both engines are run up past about
  // 80% rpm, or once both have sat below 80% for 60 s.
  it('re-lights a reset MASTER CAUTION on the run-up, or after a minute at idle, on the wheels', () => {
    const idle = (n: number, extra: Partial<Moment> = {}): Moment[] => Array.from({ length: n }, () => ({ rows: [row('CANOPY')], ready: true, grounded: true, rpm: 70, ...extra }))
    const runup = cautions([...idle(1), ...idle(1, { reset: true }), ...idle(310), ...idle(1, { rpm: 85 })]) // past the tone's 5 s spacing
    expect(runup[1].lamp).toBe(false)
    expect(runup[311].lamp).toBe(false)
    expect(runup[312]).toMatchObject({ lamp: true, tones: ['caution'] })
    const sat = cautions([...idle(1), ...idle(1, { reset: true }), ...idle(3700)])
    const back = sat.findIndex((m, i) => i > 1 && m.lamp)
    expect(back).toBeGreaterThan(3500) // a minute at idle, from the start of the idle
    expect(back).toBeLessThan(3620)
    expect(sat[back].tones).toEqual(['caution'])
    const airborne = cautions([...idle(1, { grounded: false }), ...idle(1, { grounded: false, reset: true }), ...idle(10, { grounded: false }), ...idle(3700, { grounded: false, rpm: 85 })])
    expect(airborne.slice(2).some((m) => m.lamp)).toBe(false)
    const clean = cautions([{ rows: [], ready: true, grounded: true, rpm: 70 }, { rows: [], ready: true, grounded: true, rpm: 85 }])
    expect(clean[1]).toMatchObject({ lamp: false, tones: [] }) // no caution, nothing to re-light or tone
    expect(source).toMatch(/\n\tflbit=-Infinity;[^\n]*relight\.low=sim_time; relight\.high=false; relight\.sat=false;/) // a fresh jet starts its idle minute afresh
  })

  // NATOPS 2.17.2.1: another caution sounds the tone only once about 5 s have
  // passed since the previous one, reset or not; and a caution that clears and
  // recurs inside 5 s of the first tone stays quiet. The harness steps 1/60 s
  // per moment, so 306 moments are 5.1 s, clear of the boundary. The keys are cautions with no voice
  // (FCS and the engine ones would be spoken, and the voice replaces the tone).
  const hold = (rows: Row[], n: number): Moment[] => Array.from({ length: n }, () => ({ rows, ready: true }))
  const toned = (results: Result[]) => results.map((r, i) => (r.tones.includes('caution') ? i : -1)).filter((i) => i >= 0)

  it('lets a second caution inside 5 s ride the first tone, and sounds again for one 5 s on', () => {
    const results = cautions([
      ...hold([row('PROBE UNLK')], 60),
      ...hold([row('PROBE UNLK'), row('CANOPY')], 246),
      ...hold([row('PROBE UNLK'), row('CANOPY'), row('WING UNLK')], 60),
    ])
    expect(toned(results)).toEqual([0, 306]) // the third caution lands 5.1 s after the first tone
    expect(results[60].lamp).toBe(true) // the quiet second caution still lights MASTER CAUTION
  })

  it('does not re-tone a caution that clears and recurs inside 5 s, and does after', () => {
    const results = cautions([...hold([row('CANOPY')], 60), ...hold([], 60), ...hold([row('CANOPY')], 60), ...hold([], 126), ...hold([row('CANOPY')], 60)])
    expect(toned(results)).toEqual([0, 306]) // recurs at 2 s: quiet; recurs at 5.1 s: tones
  })

  // A parked jet's folded wings raise WING UNLK from its first step, which the
  // game steps as the loading page goes.
  it('lights the lamp without the tone for what a flight starts with, and tones what comes after', () => {
    const folded = row('WING UNLK')
    const parked = cautions([{ rows: [folded], ready: true, start: true }, ...hold([folded], 60), ...hold([folded, row('CANOPY')], 60)])
    expect(parked[0]).toMatchObject({ lamp: true, tones: [] })
    expect(toned(parked)).toEqual([61]) // the canopy, a second on: no quiet spell is owed to a tone that never sounded
    const running = cautions([{ rows: [folded], ready: true, grounded: true, rpm: 90, start: true }, ...hold([folded], 60)])
    expect(toned(running)).toEqual([]) // nor by the run-up's re-light, with both engines already up
    const again = cautions([...hold([folded], 400), { rows: [folded], ready: true, reset: true }, { rows: [folded], ready: true, start: true }, ...hold([folded], 60)])
    expect(toned(again)).toEqual([0]) // a fresh jet with the caution the last one had
    expect(again[400].lamp).toBe(false)
    expect(again[401].lamp).toBe(true)
    expect(source).toMatch(/\nfunction reset_ownship\(\)\{[\s\S]*?\n\tcaution_keys\.clear\(\); caution_start=true;[\s\S]*?\n\}/)
  })

  it('falls back to the tone while the recording is not ready', () => {
    const [caution] = cautions([{ rows: [row('FCS')], ready: false }])
    expect(caution.tones).toEqual(['caution'])
    expect(caution.active).toEqual([])
  })

  it('repeats BINGO as a tone only when the voice cannot', () => {
    const minute = (ready: boolean) => cautions(Array.from({ length: 3700 }, () => ({ rows: [row('BINGO')], ready })))
    expect(minute(false).flatMap((m) => m.tones)).toEqual(['caution', 'caution', 'caution']) // the new caution, then 30 s and 60 s
    expect(minute(true).flatMap((m) => m.tones)).toEqual([])
  })

  it('counts the BINGO repeat in seconds, whatever the frame rate', () => {
    const minute = cautions(Array.from({ length: 7400 }, () => ({ rows: [row('BINGO')], ready: false, dt: 1 / 120 })))
    expect(minute.flatMap((m) => m.tones)).toEqual(['caution', 'caution', 'caution']) // 61.7 s at 120 fps: the new caution, then 30 s and 60 s
  })

  it('plays the tone out whole before the next while the world runs fast', () => {
    const fast = cautions(Array.from({ length: 3700 }, () => ({ rows: [row('BINGO')], ready: false, rate: 64 }))) // 61.7 s of the world in under a second
    expect(fast.flatMap((m) => m.tones)).toEqual(['caution', 'caution']) // the 30 s repeat waits for the first tone's half second, and the 60 s one moves past the end
  })

  it('says FUEL LOW alone for a FLBIT above bingo, and does not repeat BINGO for it', () => {
    const [tested] = cautions([{ rows: [row('FUEL LO')], ready: true, test: true }])
    expect(tested.active).toEqual(['FUEL LOW'])
    expect(tested.lamp).toBe(true)
    const minute = cautions(Array.from({ length: 3700 }, () => ({ rows: [row('FUEL LO')], ready: false, test: true })))
    expect(minute.flatMap((m) => m.tones)).toEqual(['caution']) // the new caution's tone, and no BINGO repeat
    const [real] = cautions([{ rows: [row('FUEL LO'), row('BINGO')], ready: true }])
    expect(real.active).toEqual(['FUEL LOW', 'BINGO'])
  })

  it('hands CHECK GEAR to the queue while the GPWS condition holds', () => {
    const [due, clear] = cautions([{ rows: [], ready: true, gear: true }, { rows: [], ready: true, gear: false }])
    expect(due.active).toEqual(['CHECK GEAR'])
    expect(clear.active).toEqual([])
  })

  it('hands the GPWS recovery call to the queue while the warning makes it', () => {
    const [due, clear] = cautions([{ rows: [], ready: true, call: 'ROLL LEFT' }, { rows: [], ready: true }])
    expect(due.active).toEqual(['ROLL LEFT'])
    expect(clear.active).toEqual([])
  })

  it('hands ALTITUDE to the queue for a second after a low-altitude warning calls it, so it is spoken once', () => {
    const quiet: Moment = { rows: [], ready: true }
    const results = cautions([{ ...quiet, altitude: true }, ...Array.from({ length: 70 }, () => quiet)])
    expect(results[0].active).toEqual(['ALTITUDE'])
    expect(results[50].active).toEqual(['ALTITUDE'])
    expect(results[70].active).toEqual([])
  })
})

interface Sample { agl: number; sink: number; cas: number; gear?: number; grounded?: boolean; flying?: boolean }
// Flies the GPWS block at 10 Hz from 0 to end seconds and returns CHECK GEAR's
// state at each whole second.
function gpws(end: number, at: (time: number) => Sample): boolean[] {
  if (!ground) throw new Error('GPWS block not found in engine.ts')
  const run = new Function('end', 'at', `const gpws={wheels:-Infinity,waveoff:-Infinity,climb:-1,gear:false}, out=[];
    for(let tick=0;tick<=end*10;tick++){ const sim_time=tick/10, s=at(sim_time), agl=s.agl, sink=s.sink, flying=s.flying??!s.grounded;
      const ownship={cas:s.cas, speed:s.cas, gear:s.gear??1, grounded:!!s.grounded};
      ${ground}
      if(tick%10===0) out.push(gpws.gear); }
    return out;`)
  return run(end, at) as boolean[]
}
const KNOTS = 0.5144
const approach = (sample: Partial<Sample> = {}): Sample => ({ agl: 120, sink: 3, cas: 140 * KNOTS, gear: 1, ...sample })
const cruise: Sample = { agl: 1500, sink: 0, cas: 300 * KNOTS }

describe('the GPWS CHECK GEAR condition', () => {
  const launched = (time: number) => time < 5 // on the wheels for the first five seconds

  it('holds descending below 150 ft under 200 knots with the gear up, over a minute after the wheels', () => {
    const state = gpws(100, (t) => (launched(t) ? { ...cruise, agl: 0, cas: 0, grounded: true } : t < 90 ? cruise : approach()))
    expect(state[95]).toBe(true)
    expect(state[89]).toBe(false)
  })

  it('stays quiet within a minute of the wheels', () => {
    const state = gpws(60, (t) => (launched(t) ? { ...cruise, agl: 0, cas: 0, grounded: true } : t < 50 ? cruise : approach()))
    expect(state[55]).toBe(false)
  })

  it('needs the gear not down and locked, under 200 knots, descending, below 150 ft, and flying', () => {
    const after = (sample: Sample) => gpws(100, (t) => (t < 90 ? cruise : sample))[95]
    expect(after(approach())).toBe(true)
    expect(after(approach({ gear: 0.5 }))).toBe(true) // still travelling
    expect(after(approach({ gear: 0.01 }))).toBe(false) // down and locked
    expect(after(approach({ cas: 210 * KNOTS }))).toBe(false)
    expect(after(approach({ sink: 0 }))).toBe(false)
    expect(after(approach({ agl: 160 }))).toBe(false)
    expect(after(approach({ flying: false }))).toBe(false)
  })

  it('counts a minute from a waveoff: a 1,000 fpm climb held 5 s below 500 ft and 200 knots', () => {
    const waveoff = (climb: Partial<Sample>, seconds: number) => (t: number) =>
      t < 100 ? cruise : t < 100 + seconds ? { ...approach(), sink: -6, agl: 300, ...climb } : t < 130 ? cruise : approach()
    expect(gpws(170, waveoff({}, 6))[135]).toBe(false) // under a minute since the waveoff
    expect(gpws(170, waveoff({}, 6))[168]).toBe(true) // over a minute
    expect(gpws(170, waveoff({}, 4))[135]).toBe(true) // too short to be a waveoff
    expect(gpws(170, waveoff({ agl: 600 }, 6))[135]).toBe(true) // above 500 ft
    expect(gpws(170, waveoff({ sink: -4 }, 6))[135]).toBe(true) // under 1,000 fpm
    const twice = (t: number) => (between(t, 100, 104) || between(t, 110, 114) ? { ...approach(), sink: -6, agl: 300 } : t < 130 ? cruise : approach())
    expect(gpws(170, twice)[135]).toBe(true) // two short climbs are not one long one
  })
})
