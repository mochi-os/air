// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import data from './airframes.json'
import { type Condition, HORNET, quarter, raised, voice_queue, voice_step } from './voice'
import { voice, VOICES } from './voices'
import lines from './voices.json'

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const engine = readFileSync(at('./engine.ts'), 'utf8')
const spoken = lines as Record<string, { lines: Record<string, string> }>

// heard is what a jet's voice says and when, at 10 Hz, its calls a second long.
function heard(kind: string, end: number, on: (time: number) => Condition[]): [number, string][] {
  const queue = voice_queue(VOICES[kind].calls)
  const said: [number, string][] = []
  for (let tick = 0; tick <= end * 10; tick++) {
    const time = tick / 10
    voice_step(queue, time, time, new Set(on(time)), (condition) => {
      said.push([time, queue.calls.find((call) => call.on.includes(condition))!.say])
      return 1
    })
  }
  return said
}

describe("each jet's voice", () => {
  it('is its own, for every jet but those whose cockpits give their own warnings', () => {
    expect(Object.keys(VOICES).sort()).toEqual(Object.keys(data.aircraft).filter((kind) => !['h125', 'sr22', 'sr22t'].includes(kind)).sort())
  })

  it('has a line and a recording for every call, and no line that nothing says', () => {
    const said: Record<string, Set<string>> = {}
    for (const [kind, { calls, speakers }] of Object.entries(VOICES))
      for (const speaker of Object.values(speakers).filter(Boolean)) {
        for (const { say } of calls) {
          ;(said[speaker] ??= new Set()).add(say)
          expect(spoken[speaker].lines[say], `${kind}: ${speaker}/${say}`).toBeTruthy()
          expect(existsSync(at(`../assets/voice/${speaker}/${say}.mp3`)), `${speaker}/${say}.mp3`).toBe(true)
        }
      }
    for (const [speaker, names] of Object.entries(said)) {
      expect(Object.keys(spoken[speaker].lines).sort(), speaker).toEqual([...names].sort())
      expect(readdirSync(at(`../assets/voice/${speaker}`)).map((file) => file.slice(0, -4)).sort(), speaker).toEqual([...names].sort())
    }
  })

  it('sets each call off by conditions no other call has, a pull-up first', () => {
    for (const [kind, { calls }] of Object.entries(VOICES)) {
      const on = calls.flatMap((call) => call.on)
      expect(new Set(on).size, kind).toBe(on.length)
      expect(calls[0].on, kind).toContain('PULL UP')
    }
  })

  it('speaks the language its cockpit is shown in, and its own where it has no other', () => {
    expect(voice('j20', 'chinese').recordings['PULL UP']).toMatch(/voice\/chinese\/pull-up/)
    expect(voice('j20', 'english').recordings['PULL UP']).toMatch(/voice\/chinese-english\/pull-up/)
    expect(voice('su57', 'russian').recordings.BINGO).toMatch(/voice\/russian\/bingo/)
    expect(voice('fa18c', 'english').recordings['ROLL LEFT']).toMatch(/voice\/roll-left/)
    expect(voice('unknown', 'english').calls).toBe(HORNET)
    for (const [kind, { calls }] of Object.entries(VOICES)) for (const language of ['english', 'russian', 'chinese'] as const) for (const { on } of calls) for (const condition of on) expect(voice(kind, language).recordings[condition], `${kind} ${language} ${condition}`).toBeTruthy()
  })
})

describe('what sets a voice off', () => {
  it('is any red light on the F-16, a second and a half on, and again for the next', () => {
    expect(heard('f16c52', 30, (t) => ['ENGINE LEFT', ...(t >= 10 ? (['FLIGHT CONTROLS'] as Condition[]) : [])])).toEqual([[1.5, 'warning'], [11.5, 'warning']])
    expect(heard('f16c52', 30, (t) => (t < 1.4 ? ['ENGINE LEFT'] : []))).toEqual([])
  })

  it("is an amber light for the F-16's CAUTION, unless it is reset within seven seconds", () => {
    expect(heard('f16c52', 30, () => ['CAUTION'])).toEqual([[7, 'caution']])
    expect(heard('f16c52', 30, (t) => (t < 6.5 ? ['CAUTION'] : []))).toEqual([])
  })

  it('is either side for a jet of one engine, said once', () => {
    expect(heard('f35a', 30, () => ['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT'])).toEqual([[0, 'engine-fire']])
    expect(heard('f22', 30, () => ['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT']).map(([, say]) => say)).toEqual(['engine-fire-left', 'engine-fire-right'])
  })

  it('goes on while a radar tracks a Chinese jet, a missile taking its turn first', () => {
    expect(heard('j20', 12, () => ['TRACKED'])).toEqual([[0, 'tracked'], [5, 'tracked'], [10, 'tracked']])
    expect(heard('j20', 3, () => ['TRACKED', 'MISSILE LEFT'])[0]).toEqual([0, 'missile'])
    expect(heard('j35', 3, () => ['MISSILE LEFT'])[0]).toEqual([0, 'missile-left'])
  })

  it('is what a caution row has words for in that jet', () => {
    expect(raised('FLAMEOUT', HORNET)).toEqual(['ENGINE LEFT', 'ENGINE RIGHT'])
    expect(raised('FLAMEOUT', VOICES.f22.calls)).toEqual(['FLAMEOUT'])
    expect(raised('FLAMEOUT', VOICES.typhoon.calls)).toEqual(['ENGINE LEFT', 'ENGINE RIGHT'])
    expect(raised('FUEL LO', VOICES.f16c52.calls)).toEqual([]) // an amber light like any other
    expect([raised('AUTO PILOT', VOICES.a10c.calls), raised('AUTO PILOT', HORNET), raised('CANOPY', HORNET)]).toEqual([['AUTOPILOT'], [], []])
  })

  it('is a missile by the side it comes from', () => {
    expect([0, 0.7, 1.6, -1.6, 3, -3, 2 * Math.PI + 1.6].map(quarter)).toEqual(['MISSILE AHEAD', 'MISSILE AHEAD', 'MISSILE RIGHT', 'MISSILE LEFT', 'MISSILE BEHIND', 'MISSILE BEHIND', 'MISSILE RIGHT'])
  })
})

describe('what the engine tells the voices of other jets', () => {
  const block = /\nconst heard_from=new Map\(\);[^]*?active\.add\("AUTOPILOT"\); \}\n/.exec(engine)![0]
  const tell = () => {
    const scope = {
      ownship: { fwd: { x: 0, z: -1 }, chaff: 30, flares: 30, throttle: 0.8, speedbrake: 0, speed: 200, external: 0 } as Record<string, unknown>,
      alarm: { lock: false, engaged: false }, RWR: { contacts: [] as object[], live: () => true }, RADAR: { stt: null as number | null }, tanks: [1],
    }
    const more = new Function('scope', 'raised', 'quarter', 'calls', `with (scope) { const voice={ calls }, rwr_alarm=()=>alarm, dispenser_lit=()=>false, stalling=()=>false, dispenser_programme=()=>({}), suite={}, cfg={}, loadout=()=>({}), stores_tanked=()=>tanks, airframe=()=>({ cartridges:60 }), countermeasures={ advisories:()=>[], split:()=>({ chaff:30, flare:30 }) }; ${block} return voice_more; }`)(scope, raised, quarter, VOICES.a10c.calls)
    return { scope, on: (captions: string[] = []) => { const active = new Set<string>(); more(active, captions); return [...active] } }
  }

  it('is who tracks it, and where a missile was first heard from', () => {
    const { scope, on } = tell()
    expect(on()).toEqual([])
    scope.alarm = { lock: true, engaged: false }
    expect(on()).toEqual(['TRACKED'])
    scope.alarm = { lock: true, engaged: true }
    const missile = { id: 7, bearing: 1.6, engaged: true }
    scope.RWR.contacts = [missile]
    expect(on()).toEqual(['MISSILE RIGHT'])
    missile.bearing = 3
    expect(on()).toEqual(['MISSILE RIGHT'])
    scope.RWR.contacts = []
    expect(on()).toEqual([])
    scope.RWR.contacts = [missile]
    expect(on()).toEqual(['MISSILE BEHIND'])
  })

  it('is its own lock, its decoys gone, its tanks run dry on it and its brakes out at full power', () => {
    const { scope, on } = tell()
    scope.RADAR.stt = 0
    scope.ownship.flares = 0
    scope.ownship.external = 900
    expect(on()).toEqual(['LOCK', 'DECOYS OUT'])
    scope.ownship.external = 0
    expect(on()).toEqual(['LOCK', 'DECOYS OUT', 'TANKS EMPTY'])
    scope.tanks = []
    Object.assign(scope.ownship, { speedbrake: 1, throttle: 1, speed: 70 })
    expect(on(['AUTO PILOT'])).toEqual(['LOCK', 'DECOYS OUT', 'SPEED BRAKES', 'AUTOPILOT'])
  })
})
