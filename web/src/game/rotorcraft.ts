// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a turbine helicopter sounds like: what turns with a shaft, each a loop played as
// fast as that shaft turns (the rotors, their gears, the turbine and its compressor); the
// broad rush of the air and the fire, which each blade beats; what shakes, scrapes, ticks
// and hums; the thump of its skids; and the warnings that sound for as long as their cause
// does. The tones, and how the parts stand to each other in the cabin and outside, are
// measured on two recordings of an AS350 (tools/h125/sound.py); what neither holds is a
// guess: the skids, the shaking, the rotor's brake, the igniters and the horn. Pure, so the
// shapes are tested where no AudioContext exists.

// Rotorcraft is what of one is heard: its shafts' speeds as shares of their rated ones,
// its torque as a share of its most, and how hard its blades meet their own wakes, 0 to
// 1, as they do in a descent under power.
export interface Rotorcraft {
  rotor: number
  gas: number
  torque: number
  slap: number
  speed: number // m/s, through the air
  sink: number // m/s, downwards
  shake: number // how hard its rotor shakes it, 0 to 1
  fire: number // how hot its gas burns, 0 unlit to 1
  slide?: number | null // m/s its skids slide at over what they stand on, null off it
  cabin?: Cabin | null // what only its own cabin hears
}
export interface Cabin { power: boolean; pump: boolean; spark: boolean; brake: boolean } // its avionics fed, its fuel pump on, its igniters firing, its rotor's brake on
// Turns are the shafts' rated speeds, turns a second, and the rotors' blades.
export interface Turns { main: number; tail: number; gas: number; blades: { main: number; tail: number } }
export const H125: Turns = { main: 386 / 60, tail: 2022 / 60, gas: 52110 / 60, blades: { main: 3, tail: 2 } }

// chance is a number from 0 to 1 that hangs on n alone, so a loop is always the same one.
function chance(n: number): number {
  let h = Math.imul(n + 1, 0x9e3779b1)
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b)
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}

// Loop is one voice: how long it lasts at its shaft's rated speed, s, whole turns so
// that it repeats without a stumble, and what fills it.
export interface Loop { length: number; fill: (d: Float32Array) => void }
export type Voice = 'main' | 'tail' | 'gears' | 'gas' | 'compressor' | 'air' | 'shake' | 'scrape' | 'spark' | 'hum' | 'pump'
export const RATE = 24000 // samples a second, in every loop: nothing in them is higher than half of it
export const LEVEL = 0.2 // each loop's own, root mean square, so that a gain is a loudness
const COLD = 0.25 // of the gas generator's rated speed, where the compressor's loop was measured

// Each tone is how many times its shaft's turn it sounds, and how loud beside the others, dB.
type Tones = readonly (readonly [number, number])[]
// The main gearbox's: the 99 is a mesh, with its second and third.
const GEARS: Tones = [[26.6, 0], [99, 0.5], [147.4, -4], [198, -8.5], [261.2, -5.5], [297, -16], [411, -18], [614, -21]]
// The compressor's blades, 11 to a turn, over the shaft's own turn.
const GAS: Tones = [[1, -11], [2.3, -14], [3.1, -10], [5, -15], [11, 0]]
// What is heard of it at a start, from a sixth of its speed to a quarter.
const START: Tones = [[1, -6], [18.7, -4], [37.4, 0], [53, -7], [56, -5], [59.4, -10]]

export function loops(t: Turns): Record<Voice, Loop> {
  return {
    // each main blade pushes the air down as it passes, slowly for its size; no two quite alike
    main: {
      length: 12 / t.main,
      fill: (d) => {
        const every = d.length / (12 * t.blades.main)
        for (let i = 0; i < d.length; i++) {
          const passed = Math.floor(i / every), x = i / every - passed, y = x > 0.5 ? x - 1 : x
          d[i] = -[1, 0.93, 0.97, 0.95, 0.99][passed % t.blades.main] * y * Math.exp(-(y * y) / 0.02)
        }
        level(d)
      },
    },
    // the tail's first three tones are as loud as each other, and its next fall away
    tail: { length: 64 / t.tail, fill: (d) => tones(d, 64 * t.blades.tail, [[1, 0], [2, 1], [3, 1], [4, -5], [5, -8], [6, -12]]) },
    gears: { length: 10 / t.main, fill: (d) => tones(d, 10, GEARS) },
    gas: { length: 1200 / t.gas, fill: (d) => tones(d, 1200, GAS) },
    compressor: { length: 600 / (t.gas * COLD), fill: (d) => tones(d, 600, START) },
    // as much in each octave, as the cabin and the apron both have it from 250 to 1,000 Hz
    air: {
      length: 5,
      fill: (d) => {
        const kept = [0, 0, 0], start = Math.floor(d.length / 4)
        for (let i = -start; i < d.length; i++) { // settled before it begins
          const n = chance(i + 700000) * 2 - 1
          kept[0] = 0.99765 * kept[0] + n * 0.099046
          kept[1] = 0.963 * kept[1] + n * 0.2965164
          kept[2] = 0.57 * kept[2] + n * 1.0526913
          if (i >= 0) d[i] = kept[0] + kept[1] + kept[2] + n * 0.1848
        }
        level(d)
      },
    },
    // the airframe's own low shudder, and all that is loose in the cabin with each jolt
    shake: {
      length: 24 / t.main,
      fill: (d) => {
        const jolts = 24 * t.blades.main, every = d.length / jolts
        let low = 0, rattle = 0, last = 0
        for (let i = 0; i < d.length; i++) {
          const n = chance(i + 900000) * 2 - 1, jolt = Math.floor(i / every), hard = 0.35 + 0.65 * chance(jolt + 40), into = i / every - jolt
          low += (n - low) * 0.012
          rattle += (n - rattle) * 0.12
          last += (rattle - last) * 0.04
          d[i] = hard * (12 * low * Math.sin(Math.PI * into) + 0.5 * Math.sin(2 * Math.PI * into) + 1.6 * (rattle - last) * Math.exp(-into * 5))
        }
        level(d)
      },
    },
    // metal dragged over a hard surface: grit, and a few notes that come and go
    scrape: {
      length: 3,
      fill: (d) => {
        let high = 0, low = 0
        for (let i = 0; i < d.length; i++) {
          const n = chance(i + 1300000) * 2 - 1, at = i / d.length, grip = 0.6 + 0.4 * Math.sin(2 * Math.PI * 7 * at) * Math.sin(2 * Math.PI * 19 * at + 1)
          high += (n - high) * 0.51
          low += (high - low) * 0.1
          d[i] = grip * (high - low + 0.05 * Math.sin(2 * Math.PI * 1860 * at) + 0.04 * Math.sin(2 * Math.PI * 4470 * at + 1) + 0.02 * Math.sin(2 * Math.PI * 6930 * at + 2))
        }
        level(d)
      },
    },
    // the igniters, six sparks a second between them
    spark: {
      length: 1,
      fill: (d) => {
        for (let i = 0; i < d.length; i++) {
          const beat = (i / d.length) * 6 + 0.02, after = ((beat % 1) * d.length) / 6 / d.length // s since the last
          d[i] = (0.5 + 0.5 * chance(Math.floor(beat))) * (chance(i + 1700000) * 2 - 1) * Math.exp(-after * 900)
        }
        for (let i = d.length - 1, n = 0; n < 20; i--, n++) d[i] *= n / 20
        level(d, 0.03)
      },
    },
    // what stands on with the power before a start: two low notes a little apart, and two higher
    hum: { length: 2, fill: (d) => tones(d, 1, [[221, -6], [227, 0]]) },
    pump: { length: 2, fill: (d) => tones(d, 1, [[227, -8], [1442, -9], [2274, 0], [6044, -8]]) },
  }
}
// tones fills a loop of so many turns with sounds that repeat a whole number of times in it.
function tones(d: Float32Array, turns: number, parts: Tones): void {
  parts.forEach(([times, loud], n) => {
    const rate = (2 * Math.PI * Math.round(times * turns)) / d.length, much = 10 ** (loud / 20), from = 2 * Math.PI * chance(n + 60)
    for (let i = 0; i < d.length; i++) d[i] += much * Math.sin(rate * i + from)
  })
  level(d)
}
// level takes a loop to its loudness, about nothing, its end eased into its beginning,
// where the noise in it would click.
function level(d: Float32Array, loud = LEVEL): void {
  const n = Math.min(Math.floor(d.length / 8), 240), end = d.length - n, step = d[0] - d[d.length - 1]
  let sum = 0, square = 0
  for (let i = 0; i < n; i++) d[end + i] += step * ((i + 1) / (n + 1)) ** 2
  for (const v of d) sum += v
  for (const v of d) square += (v - sum / d.length) ** 2
  const scale = loud / Math.sqrt(square / d.length || 1)
  for (let i = 0; i < d.length; i++) d[i] = (d[i] - sum / d.length) * scale
}

// beat is one main blade after another gone by, 0 to 1: how the rush rises with each, as
// the recording from the apron has it.
export const beat = (t: Turns): Loop => ({
  length: 12 / t.main,
  fill: (d) => {
    const every = d.length / (12 * t.blades.main)
    for (let i = 0; i < d.length; i++) { const x = (i / every) % 1, y = x > 0.5 ? x - 1 : x; d[i] = Math.exp(-(y * y) / 0.0169) }
  },
})
// thump is the skids set down, s long: the legs' give, and the cabin's answer.
export const THUMP = 0.45
export function thump(d: Float32Array): void {
  let grit = 0
  for (let i = 0; i < d.length; i++) {
    const t = (i / d.length) * THUMP
    grit += (chance(i + 2100000) * 2 - 1 - grit) * 0.23
    d[i] = 0.62 * Math.sin(2 * Math.PI * (52 * t - 22 * t * t)) * Math.exp(-t * 11) + 0.22 * Math.sin(2 * Math.PI * 131 * t) * Math.exp(-t * 22) + 0.5 * grit * Math.exp(-t * 38)
  }
  for (let i = 0; i < 20; i++) { d[i] *= i / 20; d[d.length - 1 - i] *= i / 20 }
}

// Mix is how it all sounds at a moment. pace: the loops' playing speed; gain: how loud each
// is but the air, which is loud by steady and, with each blade gone by, by beaten more, and
// dull past bright, Hz; muffle: Hz, what the cabin or the air lets through of the whole.
export interface Mix { pace: Record<Voice, number>; gain: Record<Exclude<Voice, 'air'>, number>; air: { steady: number; beaten: number; bright: number }; muffle: number }
const FAST = 57 // m/s, the cruise of the recording that tells the wind from the rest, a guess
export function mix(s: Rotorcraft, outside: boolean): Mix {
  const rotor = Math.max(0, s.rotor), gas = Math.max(0, s.gas), torque = clamp(s.torque), slap = clamp(s.slap), turning = Math.min(1.2, rotor ** 3), cabin = outside ? null : s.cabin
  const gears = Math.min(1.2, rotor ** 2) * (0.6 + 0.4 * torque)
  // the air: what the rotor drives down, the fire's roar, and the wind along the cabin
  const wash = Math.min(1.2, rotor ** 1.5) * (outside ? 0.36 : 0.19) * (0.7 + 0.3 * torque), apart = clamp((0.75 - rotor) / 0.5) // a slow rotor's blades are heard one by one
  const burning = clamp(s.fire) * gas * (outside ? 0.09 : 0.1), wind = Math.min(2, (Math.max(0, s.speed) / FAST) ** 2) * (outside ? 0.04 : 0.26)
  const steady = Math.hypot(wash * (1 - apart) * (outside ? 0.87 : 1), burning, wind), high = steady ? wind / steady : 0
  const slide = Math.max(0, s.slide ?? 0), dragged = slide > 0.3 ? 0.35 * clamp(slide / 6) ** 0.6 : 0, braked = cabin?.brake && rotor > 0.004 ? 0.015 + 0.04 * clamp(rotor * 3) : 0
  return {
    pace: { main: rotor, tail: rotor, gears: rotor, gas, compressor: gas / COLD, air: 1, shake: 1, scrape: dragged > braked ? 0.7 + 0.3 * clamp(slide / 8) : 1.6, spark: 1, hum: 1, pump: 1 },
    gain: {
      main: turning * (0.15 + 0.23 * torque + 0.21 * slap) * (outside ? 0.55 : 1),
      tail: turning * (0.7 + 0.3 * torque) * (outside ? 0.095 : 0.15),
      gears: gears * (outside ? 0.013 : 0.15),
      gas: clamp((gas - 0.3) / 0.3) * (outside ? 0.034 : 0.03),
      compressor: clamp((gas - 0.02) / 0.1) * clamp((0.55 - gas) / 0.25) * (outside ? 0.055 : 0.065),
      shake: outside ? 0 : clamp(s.shake) * 0.5,
      scrape: Math.max(dragged, braked),
      spark: cabin?.spark ? 0.4 : 0,
      hum: cabin?.power ? 0.018 : 0,
      pump: cabin?.pump ? 0.035 : 0,
    },
    air: { steady, beaten: wash * ((outside ? 0.57 + 0.9 * slap : 0.06 + 0.3 * slap) + 1.6 * apart), bright: outside ? 2500 : 1950 + 950 * high * high },
    muffle: outside ? 8000 : 6500,
  }
}
const clamp = (x: number) => Math.min(1, Math.max(0, x))

// buffers holds each loop once made, for every helicopter heard.
const buffers = new WeakMap<BaseAudioContext, Map<string, AudioBuffer>>()
function buffered(c: BaseAudioContext, name: string, { length, fill }: Loop): AudioBuffer {
  let held = buffers.get(c)
  if (!held) buffers.set(c, (held = new Map()))
  let buffer = held.get(name)
  if (!buffer) {
    buffer = c.createBuffer(1, Math.round(RATE * length), RATE)
    fill(buffer.getChannelData(0))
    held.set(name, buffer)
  }
  return buffer
}

// Voiced is one rotorcraft being heard: set to what it sounds like now, from inside or
// out, or to silence, and dropped once it is gone. bend is the Doppler shift. One only ever
// heard from outside has none of its cabin's voices.
export interface Voiced { set: (sound: Rotorcraft | null, outside: boolean, time: number, bend?: number) => void; drop: () => void }
const EASE = 0.06 // s, over which each setting is reached
const WITHIN: ReadonlySet<Voice> = new Set(['shake', 'spark', 'hum', 'pump'])
const APART = 0.6 // s off its skids before setting them down is heard again
export function voiced(c: BaseAudioContext, turns: Turns, out: AudioNode, cabin = true): Voiced {
  const filter = (to: AudioNode) => { const f = c.createBiquadFilter(); f.type = 'lowpass'; f.connect(to); return f }
  const gained = (to: AudioNode | AudioParam) => { const g = c.createGain(); g.gain.value = 0; g.connect(to as AudioNode); return g }
  const played = (name: string, loop: Loop, to: AudioNode) => { const source = c.createBufferSource(); source.buffer = buffered(c, name, loop); source.loop = true; source.connect(to); source.start(); return source }
  const muffle = filter(out), rush = gained(muffle), bright = filter(rush), beaten = gained(rush.gain), beating = played('beat', beat(turns), beaten)
  const parts = (Object.entries(loops(turns)) as [Voice, Loop][]).filter(([name]) => cabin || !WITHIN.has(name)).map(([name, loop]) => {
    const gain = name === 'air' ? null : gained(muffle)
    return { name, gain, source: played(name, loop, gain ?? bright) }
  })
  let sank = 0, off = Number.NEGATIVE_INFINITY, stood: boolean | null = null // how fast it last sank, since when it has been off its skids, and whether it stood on them
  // landed sounds the skids as they are set down, by how hard.
  const landed = (sound: Rotorcraft, time: number) => {
    if (sound.slide === undefined) return
    const stands = sound.slide !== null
    if (stands && stood === false && time - off > APART) {
      const source = c.createBufferSource(), gain = c.createGain()
      source.buffer = buffered(c, 'thump', { length: THUMP, fill: thump })
      gain.gain.value = 0.15 + 0.6 * clamp(sank / 2.5)
      source.connect(gain).connect(muffle)
      source.start()
    }
    if (!stands && stood !== false) off = time
    if (!stands) sank = Math.max(0, sound.sink)
    stood = stands
  }
  return {
    set: (sound, outside, time, bend = 1) => {
      const m = sound && mix(sound, outside), turn = (p: AudioParam, to: number) => p.setTargetAtTime(to, time, EASE)
      if (sound) landed(sound, time)
      else stood = null
      for (const { name, source, gain } of parts) {
        if (gain) turn(gain.gain, m && name !== 'air' ? m.gain[name] : 0)
        if (m) turn(source.playbackRate, m.pace[name] * bend)
      }
      turn(rush.gain, m ? m.air.steady : 0)
      turn(beaten.gain, m ? m.air.beaten : 0)
      if (!m) return
      turn(beating.playbackRate, m.pace.main * bend)
      turn(bright.frequency, m.air.bright)
      turn(muffle.frequency, m.muffle)
    },
    drop: () => {
      for (const source of [beating, ...parts.map((p) => p.source)]) { source.stop(); source.disconnect() }
      for (const node of [beaten, rush, bright, muffle, ...parts.map((p) => p.gain)]) node?.disconnect()
    },
  }
}

// ---- what goes on warning ----

export type Alarm = 'low' | 'high' | 'over'
// TONES are the horn, steady for a slow rotor and broken for a fast one, and the steady
// note past the engine's most: pitch, Hz, how often it breaks each second, and a gain.
export const TONES: Readonly<Record<Alarm, { pitch: number; breaks: number; gain: number }>> = {
  low: { pitch: 310, breaks: 0, gain: 0.16 },
  high: { pitch: 310, breaks: 3, gain: 0.16 },
  over: { pitch: 660, breaks: 0, gain: 0.1 },
}
// sounding is how loud an alarm is at a moment of the game's clock, s.
export const sounding = (alarm: Alarm | null, time: number): number => {
  if (!alarm) return 0
  const { breaks, gain } = TONES[alarm]
  return breaks && (time * breaks) % 1 >= 0.5 ? 0 : gain
}

// Layout is where a flight state's words lie that a helicopter's drive uses (flight.ts STATE).
export interface Layout { engine: number; rundown: number; stabilator: number }
// Running is a drive at rest on its feet with the lever down and the engine governed, as the
// flight core settles to it: shares of the rated speeds, the air through the rotors in m/s, the
// exhaust's heat in kelvin and the torque as a share of the most, in the core's own order
// (helicopter.go turning).
interface Running { gas: number; turbine: number; rotor: number; inflow: { mean: number; aft: number; side: number }; heat: number; torque: number; governor: number; tail: { inflow: number; twisting: number }; collective: [number, number] } // collective: the blades' angle with the lever down and up, radians
const RUNNING: ReadonlyMap<string, Running> = new Map([
  ['h125', { gas: 0.7644, turbine: 1, rotor: 1, inflow: { mean: 2.377, aft: 2.98, side: -0.615 }, heat: 835.2, torque: 0.193, governor: 0.7548, tail: { inflow: 9.89, twisting: 0.081 }, collective: [0.5 * (Math.PI / 180), 15 * (Math.PI / 180)] }],
])
// running puts a helicopter's drive in a state that is being composed: already turning, or
// `cold`, stopped with its governor set as it was left. A jet's words, its spool in each
// engine's place, would start it with its rotor stopped and its engine out. False, and nothing
// written, for an aircraft that is no helicopter.
export function running(kind: string, words: Float64Array | number[], layout: Layout, cold = false): boolean {
  const r = RUNNING.get(kind)
  if (!r) return false
  const drive = [r.gas, r.turbine, r.rotor, r.inflow.mean, r.inflow.aft, r.inflow.side, r.heat, r.torque]
  for (let i = 0; i < drive.length; i++) words[layout.engine + i] = cold ? 0 : drive[i]
  for (let slot = 0; slot < 4; slot++) words[layout.rundown + slot] = slot ? 0 : r.governor
  words[layout.stabilator] = cold ? 0 : r.tail.inflow
  words[layout.stabilator + 1] = cold ? 0 : r.tail.twisting
  return true
}

// rotorcraft is whether an aircraft is a helicopter: its one engine's words are followed by its
// rotors' own, where a jet's second engine has its.
export const rotorcraft = (kind: string): boolean => RUNNING.has(kind)

// lever is where the collective lever stands in a state, 0 to 1, by the blades it holds:
// what a flight begun trimmed is handed over with, as a jet's is read off its engine's speed. Null for an aircraft that is no helicopter.
export function lever(kind: string, words: ArrayLike<number>, layout: { trailing: number }): number | null {
  const r = RUNNING.get(kind)
  return r ? clamp((words[layout.trailing] - r.collective[0]) / (r.collective[1] - r.collective[0])) : null
}

// told is a helicopter's drive for a recording, and taken gives it back to the words a replay
// reads: its engine and rotors, the governor, the harm to each part of the drive and the plate's
// lean to the side, which no other channel holds. Null for an aircraft that is no helicopter, and
// false, nothing written, for a recording that has none.
type Drive = { engine: number; engine_harm: number; rundown: number; flap: number }
const places = (l: Drive): number[] => [l.engine, l.engine + 1, l.rundown, ...[2, 3, 4, 5, 6, 7].map((i) => l.engine + i), ...[0, 1, 2, 3].map((i) => l.engine_harm + i), l.flap]
export const told = (kind: string, words: ArrayLike<number>, layout: Drive): number[] | null => (rotorcraft(kind) ? places(layout).map((i) => words[i] || 0) : null)
export function taken(channel: string | undefined, words: Float64Array | number[], layout: Drive): boolean {
  const values = (channel ?? '').split('|').map(Number), at = places(layout)
  if (values.length !== at.length || !values.every(Number.isFinite)) return false
  at.forEach((i, k) => { words[i] = values[k] })
  return true
}
