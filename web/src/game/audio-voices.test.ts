// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { credit } from './fate'
import {
  audio_battery,
  audio_departure,
  audio_enable,
  audio_fitted,
  audio_frame,
  audio_gesture,
  audio_listener,
  audio_parachute,
  audio_remote,
  audio_remote_drop,
  audio_reset,
  audio_rwr_paint,
  audio_servo,
} from './audio'
import type { Rhythm } from './buffet'

// The live voices of audio.ts against a stand-in Web Audio context: one that
// records each node it makes, and what was done to it. Node has no
// AudioContext, so the module's own build runs on this one.

class Param {
  value = 0
  setTargetAtTime(value: number) {
    this.value = value
    return this
  }
  setValueAtTime() {
    return this
  }
  linearRampToValueAtTime() {
    return this
  }
  exponentialRampToValueAtTime() {
    return this
  }
  cancelScheduledValues() {
    return this
  }
}

interface Made {
  kind: string
  loop?: boolean
  stopped: number
  disconnected: number
  fields?: Record<string, unknown>
}

const made: Made[] = []
let buffers = 0
let offline = 0

// node is one stand-in AudioNode: connect, disconnect, start and stop are
// counted, and any parameter it is asked for (gain, frequency, positionX...)
// is a Param made on first use.
function node(kind: string): unknown {
  const record: Made = { kind, stopped: 0, disconnected: 0 }
  made.push(record)
  const fields: Record<string, unknown> = {
    connect: (next: unknown) => next,
    disconnect: () => {
      record.disconnected++
    },
    start: () => {},
    stop: () => {
      record.stopped++
    },
  }
  record.fields = fields
  return new Proxy(fields, {
    get(target, key) {
      if (typeof key === 'symbol' || key === 'then') return undefined
      if (!(key in target)) target[key] = new Param()
      return target[key]
    },
    set(target, key, value) {
      if (key === 'loop') record.loop = value as boolean
      target[key as string] = value
      return true
    },
  })
}

class Context {
  state = 'running'
  currentTime = 0
  sampleRate = 8000
  destination = node('destination')
  listener: Record<string, unknown> = {
    positionX: new Param(),
    positionY: new Param(),
    positionZ: new Param(),
    forwardX: new Param(),
    forwardY: new Param(),
    forwardZ: new Param(),
    upX: new Param(),
    upY: new Param(),
    upZ: new Param(),
  }
  createGain = () => node('gain')
  createBiquadFilter = () => node('filter')
  createOscillator = () => node('oscillator')
  createPanner = () => node('panner')
  createWaveShaper = () => node('shaper')
  createDynamicsCompressor = () => node('compressor')
  createBufferSource = () => node('source')
  createBuffer(_channels: number, length: number, rate: number) {
    buffers++
    const data = new Float32Array(length)
    return { length, sampleRate: rate, numberOfChannels: 1, duration: length / rate, getChannelData: () => data }
  }
  decodeAudioData() {
    return Promise.reject(new Error('no recordings here'))
  }
  resume() {
    return Promise.resolve()
  }
  suspend() {
    return Promise.resolve()
  }
}

let context: Context
beforeAll(() => {
  const g = globalThis as unknown as Record<string, unknown>
  g.AudioContext = class extends Context {
    constructor() {
      super()
      context = this // eslint-disable-line @typescript-eslint/no-this-alias
    }
  }
  g.OfflineAudioContext = class {
    constructor() {
      offline++
    }
  }
  g.fetch = () => Promise.reject(new Error('offline'))
  audio_enable(true)
  audio_gesture()
})

afterEach(() => {
  vi.restoreAllMocks()
  audio_reset()
})

const sources = () => made.filter((m) => m.kind === 'source' && m.loop)

describe('the one-shots', () => {
  it('are filled into the live context’s buffers, with no offline context each', () => {
    expect(context).toBeDefined()
    expect(offline).toBe(0)
    expect(buffers).toBeGreaterThanOrEqual(18)
  })
})

describe("a remote jet's roar", () => {
  it('stops its looping source and lets every node of it go when dropped', () => {
    const before = made.length
    audio_remote('r1', 0, 1000, 0, 0, false)
    const voice = made.slice(before)
    const roar = voice.find((m) => m.kind === 'source' && m.loop)
    expect(roar, 'a looping source').toBeDefined()
    audio_remote_drop('r1')
    expect(roar!.stopped).toBe(1)
    expect(voice.filter((m) => m.disconnected > 0).map((m) => m.kind).sort()).toEqual(['filter', 'gain', 'gain', 'panner', 'source'])
  })

  it('is ended with every other by the reset a mission start and stop run', () => {
    const before = sources().length
    audio_remote('bandit', 0, 1000, 0, 0, true)
    audio_remote('r2', 500, 1000, 0, 0, false)
    const roars = sources().slice(before)
    expect(roars).toHaveLength(2)
    audio_reset()
    expect(roars.map((r) => r.stopped)).toEqual([1, 1])
    audio_remote('bandit', 0, 1000, 0, 0, true)
    expect(sources().length, 'the next mission builds its own voice').toBe(before + 3)
  })
})

describe("a jet's buffet", () => {
  const flown = { spool: 0.9, stage: 0, speed: 180, alpha: 2, wow: false, burn: 0, harm: [0, 0] as [number, number] }
  const set = (kind: string, field: string) => made.filter((m) => m.kind === kind).map((m) => (m.fields![field] as Param | undefined)?.value)
  const heard = (state: object) => {
    audio_frame({ ...flown, ...state })
    return { gains: set('gain', 'gain'), beats: set('oscillator', 'frequency'), hums: set('filter', 'frequency') }
  }

  it("follows the flight core's number, whatever the angle of attack", () => {
    const quiet = heard({ buffet: 0 })
    expect(heard({ buffet: 0, alpha: 30 })).toEqual(quiet)
    const loud = heard({ buffet: 0.8 }).gains
    const other = loud.flatMap((v, i) => (v === quiet.gains[i] ? [] : [v]))
    expect(other).toHaveLength(1)
    expect(other[0]).toBeCloseTo(0.72)
  })
  it('is told from the angle of attack in a recording, which has no such number', () => {
    const quiet = heard({}).gains
    expect(heard({ alpha: 26 }).gains.filter((v, i) => v !== quiet[i])).toEqual([0.9])
  })
  it('beats with its airframe, and hums where that has a hum', () => {
    const shake: Rhythm = { modes: [5, 9, 15], hum: 44 }
    const own = heard({ buffet: 1, shake })
    expect(own.beats).toContain(5)
    expect(own.hums).toContain(44)
    expect(own.gains).toContain(1.1)
    expect(heard({ buffet: 1 }).gains).not.toContain(1.1)
  })
})

describe("a piston engine's sound", () => {
  const flown = { spool: 0.9, stage: 0, speed: 80, alpha: 2, wow: false, burn: 0, harm: [0, 0] as [number, number] }
  const cruise = { speed: 260, power: 0.7, blades: 3 }

  it('is two loops of its own for a remote, which end with it', () => {
    const before = made.length
    audio_remote('r3', 0, 1000, 0, 0, false, cruise)
    audio_remote('r3', 0, 900, 0, 0, false, cruise)
    const voice = made.slice(before)
    expect(voice.filter((m) => m.kind === 'source' && m.loop)).toHaveLength(3) // the roar's too, silent
    audio_remote_drop('r3')
    for (const m of voice) expect(m.disconnected, m.kind).toBe(1)
    expect(voice.filter((m) => m.kind === 'source').map((m) => m.stopped)).toEqual([1, 1, 1])
  })

  const cruising = { rotor: 1, gas: 0.93, torque: 0.7, slap: 0, speed: 60, sink: 0, shake: 0, fire: 0.8 }
  it("is a helicopter's shafts, its air and what beats it, and its skids, which end with it", () => {
    const before = made.length
    audio_remote('r4', 0, 1000, 0, 0, false, undefined, cruising)
    audio_remote('r4', 0, 900, 0, 0, false, undefined, cruising)
    const voice = made.slice(before)
    expect(voice.filter((m) => m.kind === 'source' && m.loop)).toHaveLength(9) // the roar's too, silent
    audio_remote_drop('r4')
    for (const m of voice) expect(m.disconnected, m.kind).toBe(1)
    expect(voice.filter((m) => m.kind === 'source').every((m) => m.stopped === 1)).toBe(true)
  })

  it("is a helicopter's cabin besides for its own pilot, and a thump each time its skids are set down", () => {
    const ahead = (seconds: number) => { context.currentTime += seconds }
    const before = sources().length, rotors = (slide: number | null) => audio_frame({ ...flown, rotors: { ...cruising, slide } }), extra = () => sources().length - before, once = () => made.filter((m) => m.kind === 'source' && !m.loop).length, played = once(), thumps = () => once() - played
    rotors(null)
    expect(extra()).toBe(12)
    expect(thumps()).toBe(0)
    ahead(1)
    rotors(0)
    expect(thumps(), 'set down').toBe(1)
    rotors(null)
    ahead(0.1)
    rotors(0)
    expect(thumps(), 'a bounce').toBe(1)
    audio_frame(flown)
    rotors(0)
    expect(thumps(), 'one that stood there').toBe(1)
    expect(extra()).toBe(12)
  })

  it('is made once for the player, and again only for another propeller', () => {
    const before = sources().length
    audio_frame(flown)
    expect(sources().length, 'a jet has none').toBe(before)
    audio_frame({ ...flown, piston: cruise })
    audio_frame({ ...flown, piston: cruise })
    expect(sources().length).toBe(before + 2)
    audio_frame({ ...flown, piston: { ...cruise, blades: 4 } })
    const own = sources().slice(before)
    expect(own.map((m) => m.stopped)).toEqual([1, 1, 0, 0])
  })
})

describe("a light aircraft's cabin", () => {
  const flown = { spool: 0.9, stage: 0, speed: 60, alpha: 2, wow: false, burn: 0, harm: [0, 0] as [number, number], piston: { speed: 260, power: 0.7, blades: 4 } }
  const heard = { starter: false, flaps: true, fan: true, shaker: false }

  it('is four loops, made once', () => {
    audio_frame(flown)
    const before = sources().length
    audio_frame({ ...flown, heard })
    audio_frame({ ...flown, heard })
    expect(sources().length).toBe(before + 4)
  })
  it("has no jet's air conditioning, and a jet none of its motors", () => {
    const log: string[] = []
    ;(globalThis as any).dev_sounds = log
    audio_frame({ ...flown, piston: null })
    expect(log).toEqual(['ecs'])
    audio_frame({ ...flown, heard })
    expect(log).toEqual(['ecs', 'ecs-off'])
    delete (globalThis as any).dev_sounds
  })
  it('hears its parachute go: each part once, and again on the next flight', () => {
    const log: string[] = [], stages: [number, string][] = [[2, 'stretched'], [4.3, 'reefed'], [8, 'full']]
    ;(globalThis as any).dev_sounds = log
    const fall = () => { for (let t = 0; t < 12; t += 0.1) audio_parachute(t > 0 ? { seconds: t, torn: 0 } : null, stages, 8) }
    audio_parachute(null, stages, 8)
    expect(log).toEqual([])
    fall()
    expect(log).toEqual(['rocket', 'taut', 'opening', 'drop'])
    audio_reset()
    fall()
    expect(log).toHaveLength(8)
    delete (globalThis as any).dev_sounds
  })
})

// engine.ts cannot be imported (WebGL at module scope), so the functions that
// end the bandit are lifted from its source and run against stand-ins.
const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`) + 1
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

describe("the bandit's roar", () => {
  const ended = (name: string, call: string, joust = false) => {
    const dropped: string[] = []
    new Function(
      'dropped',
      'joust',
      'credit',
      `let has_enemy = true, traded = false, crash_t = 0, sim_time = 1, own_kills = 0
       const bandit = { group: { visible: true }, pos: { x: 0, y: 0, z: 0 } }, CREDIT = 60
       ${lift('bandit_decide')}
       const audio_remote_drop = (key) => dropped.push(key)
       const joust_pending = () => joust
       const recent = () => false, ship_called = () => ''
       const explosion_at = () => {}, flight_debris_lay = () => {}, feed = () => {}, opponent = () => '', notice = () => {}, translate = (s) => s
       const cfg = {}, BANDIT = 'bandit'
       ${lift(name)}
       ${call}`
    )(dropped, joust, credit)
    return dropped
  }
  it('goes with the bandit when it is destroyed', () => {
    expect(ended('bandit_destroy', 'bandit_destroy("missile")')).toEqual(['bandit'])
  })
  it('goes with the bandit when the fight stands down, and not while a joust is undecided', () => {
    expect(ended('stand_down', 'stand_down()')).toEqual(['bandit'])
    expect(ended('stand_down', 'stand_down()', true)).toEqual([])
  })
  it('and every other voice ends when a mission starts and when the engine stops', () => {
    const start = lift('start_mission')
    expect(start).toMatch(/\baudio_reset\(\)/)
    const stop = engine.slice(engine.indexOf('  function stop() {'), engine.indexOf('\n  }\n', engine.indexOf('  function stop() {')))
    expect(stop).toMatch(/\baudio_reset\(\)/)
  })
})

describe("a ship's gun", () => {
  it('winds up, sounds each burst, and winds down only after the last', () => {
    const count = () => made.filter((m) => m.kind === 'source')
    const before = count().length
    context.currentTime = 1000
    audio_battery('1 gun', 38, 75, 1715, 0, 0, 0) // heard 5 s on: wind up, burst, wind down
    expect(count().length).toBe(before + 3)
    const down = count()[before + 2]
    context.currentTime += 38 / 75
    audio_battery('1 gun', 38, 75, 1715, 0, 0, 0) // straight on from it
    expect(count().length).toBe(before + 5)
    expect(down.stopped).toBe(1)
    context.currentTime += 20
    audio_battery('1 gun', 38, 75, 1715, 0, 0, 0)
    expect(count().length).toBe(before + 8)
    audio_battery('1 other', 38, 75, 1715, 0, 0, 0) // another gun's own
    expect(count().length).toBe(before + 11)
    audio_reset()
    expect(count()[before + 7].stopped + count()[before + 10].stopped).toBe(2)
    context.currentTime = 0
  })
})

describe("the F/A-18C's own tones", () => {
  it('sound in it, and never in an aircraft that has its own warnings', () => {
    context.state = 'running'
    const tones = (on: boolean) => {
      context.currentTime += 10
      audio_fitted(on)
      const before = made.filter((m) => m.kind === 'oscillator').length
      audio_rwr_paint(1)
      return made.filter((m) => m.kind === 'oscillator').length - before
    }
    const set = vi.spyOn(Param.prototype, 'setTargetAtTime') as unknown as { mock: { calls: number[][] } }
    const yaw = (on: boolean) => {
      audio_fitted(on)
      audio_departure(1, false)
      return set.mock.calls[set.mock.calls.length - 1][0]
    }
    expect([tones(true), yaw(true)]).toEqual([1, 0.07])
    expect([tones(false), yaw(false)]).toEqual([0, 0])
    audio_fitted(true)
  })
})

describe('the flap whirr', () => {
  it('keeps its cadence on one clock, whichever the context was in when it last played', () => {
    const log: string[] = []
    ;(globalThis as unknown as { dev_sounds: string[] }).dev_sounds = log
    const page = vi.spyOn(performance, 'now')
    context.state = 'suspended' // sound off: the context stopped, its clock at zero
    context.currentTime = 0
    page.mockReturnValue(1_000_000) // twenty minutes into the page
    audio_servo(true)
    context.state = 'running' // sound back on: the context's clock starts from where it stopped
    context.currentTime = 1
    page.mockReturnValue(1_000_500)
    audio_servo(true)
    delete (globalThis as unknown as { dev_sounds?: string[] }).dev_sounds
    expect(log.filter((n) => n === 'servo')).toHaveLength(2)
  })
})

describe('the listener', () => {
  it('is placed with setPosition and setOrientation where it has no AudioParams', () => {
    const placed: unknown[][] = []
    const kept = context.listener
    context.listener = {
      setPosition: (...a: unknown[]) => placed.push(['position', ...a]),
      setOrientation: (...a: unknown[]) => placed.push(['orientation', ...a]),
    }
    audio_listener(1, 2, 3, 0, 0, -1, 0, 1, 0)
    context.listener = kept
    expect(placed).toEqual([
      ['position', 1, 2, 3],
      ['orientation', 0, 0, -1, 0, 1, 0],
    ])
  })
})
