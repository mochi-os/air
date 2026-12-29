// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a jet's engines sound like, from outside and from the seat. Outside, the
// exhaust roars, loudest some 40 degrees off the tail and lower in pitch the
// wider and slower the jet of gas is; past the speed where its waves run ahead
// of themselves it crackles; and the fan whines out of the intake, so that a jet
// whines as it comes and roars as it goes. In the seat what is left is what
// comes through the airframe: a rumble, the hum of the two shafts, and a trace
// of the fan. Pure but for the two that build voices, so the shapes are tested
// where no AudioContext exists.
import { coloured, laid, lines, looping, RATE, steepened } from './noise'

// Engine is what an engine's sound follows from.
export interface Engine {
  fan: number // turns a second of its low pressure shaft at full power
  blades: number // in its fan's first stage
  core: number // turns a second of its high pressure shaft
  width: number // m across its nozzle at full dry power
  dry: number // m/s its exhaust leaves at, at full dry power
  hot: number // and in full reheat; the same for one without
  hidden?: boolean // its fan is out of sight up a bent intake
  fans?: boolean // its fan moves most of its air, and makes most of its sound
}
// The F/A-18C's F404 is as NASA measured it (TM-1999-209529): its fan's 32 blades
// from the tone they make, and the speed of its exhaust. The others' exhausts are
// worked from their pressures and temperatures; a military engine's shaft speeds
// and blades are mostly guesses.
const ENGINES: Record<string, Engine> = {
  fa18c: { fan: 221, blades: 32, core: 280, width: 0.51, dry: 687, hot: 1030 }, // F404-GE-402
  f16c52: { fan: 173, blades: 34, core: 233, width: 0.65, dry: 715, hot: 1050 }, // F100-PW-229
  f16c52plus: { fan: 173, blades: 34, core: 233, width: 0.65, dry: 715, hot: 1050 },
  f22: { fan: 175, blades: 22, core: 250, width: 0.67, dry: 850, hot: 1165, hidden: true }, // F119-PW-100
  f35a: { fan: 158, blades: 22, core: 250, width: 0.75, dry: 770, hot: 1100, hidden: true }, // F135-PW-100
  f35b: { fan: 158, blades: 22, core: 250, width: 0.75, dry: 770, hot: 1100, hidden: true }, // F135-PW-600
  f35c: { fan: 158, blades: 22, core: 250, width: 0.75, dry: 770, hot: 1100, hidden: true },
  a10c: { fan: 123, blades: 28, core: 297, width: 1.1, dry: 265, hot: 265, fans: true }, // TF34-GE-100
  typhoon: { fan: 225, blades: 24, core: 300, width: 0.51, dry: 805, hot: 1140 }, // EJ200
  rafale: { fan: 243, blades: 25, core: 300, width: 0.49, dry: 790, hot: 1100, hidden: true }, // M88-2
  su57: { fan: 172, blades: 34, core: 225, width: 0.65, dry: 750, hot: 1090 }, // AL-41F1
  j15t: { fan: 170, blades: 34, core: 225, width: 0.67, dry: 675, hot: 1015 }, // WS-10
  j20: { fan: 170, blades: 34, core: 225, width: 0.67, dry: 675, hot: 1015, hidden: true },
  j35: { fan: 183, blades: 35, core: 259, width: 0.54, dry: 715, hot: 1020, hidden: true }, // as the RD-93
  kc30a: { fan: 55, blades: 34, core: 164, width: 2.1, dry: 340, hot: 340, fans: true }, // CF6-80E1
}
export const engine = (kind: string): Engine => ENGINES[kind] ?? ENGINES.fa18c

// Working is how hard an engine works: its thrust as a share of full dry power,
// its reheat's share, and its shafts' speed as a share of idle's, below it.
export interface Working {
  power: number
  reheat: number
  turning?: number
}

const clamp = (x: number, low = 0, high = 1) => Math.min(high, Math.max(low, x))
// along reads a curve given as points of it.
export function along(curve: readonly (readonly [number, number])[], x: number): number {
  if (x <= curve[0][0]) return curve[0][1]
  for (let i = 1; i < curve.length; i++) {
    const [a, from] = curve[i - 1]
    const [b, to] = curve[i]
    if (x <= b) return from + ((to - from) * (x - a)) / (b - a)
  }
  return curve[curve.length - 1][1]
}
const loudness = (level: number) => 10 ** (level / 20)

// exhaust is how fast the gas leaves, m/s: its thrust is its flow and its speed,
// and both rise together.
export function exhaust(e: Engine, w: Working): number {
  return e.dry * Math.sqrt(clamp(w.power, 0.06)) * clamp(w.turning ?? 1) + (e.hot - e.dry) * Math.sqrt(clamp(w.reheat))
}

// shaft is how fast the shafts turn, a share of full speed: an idle's near half.
export function shaft(w: Working): number {
  return (0.45 + 0.55 * clamp(w.power) ** 0.7) * clamp(w.turning ?? 1)
}

// roar is how loud the exhaust is where it is loudest, dB over the F/A-18C's one
// engine at full dry power: about the eighth power of a slow jet's speed, and
// less of a fast one's.
const REFERENCE = 687 // m/s
export function roar(e: Engine, w: Working): number {
  const u = Math.max(exhaust(e, w), 20) / REFERENCE
  return (u < 1 ? 78 : 25) * Math.log10(u) + 20 * Math.log10(e.width / 0.51)
}

// crackling is the share of the roar that has run up into shocks.
export const crackling = (speed: number): number => clamp((speed - 600) / 300)

// How loud the roar is by the angle off the nose, degrees and dB from its loudest:
// an F/A-18's one engine at a quarter of its thrust and at full dry power as NASA
// measured them, and in reheat as an F-35's (AIAA 2015-2375), whose loudest is
// nearer the side.
type Curve = readonly (readonly [number, number])[]
const SLOW: Curve = [[0, -18], [31, -17.6], [61, -16], [90, -13.2], [111, -9.3], [127, -5.7], [134, -4.2], [150, -0.3], [156, 0], [180, -6]]
const FULL: Curve = [[0, -16], [31, -15.4], [61, -14.6], [90, -12.9], [104, -11.2], [111, -8.7], [127, -2.3], [134, 0], [150, -1.6], [156, -2.9], [180, -9]]
const REHEAT: Curve = [[0, -15], [60, -12.2], [80, -11.9], [90, -10], [100, -6.7], [110, -0.7], [120, 0], [130, 0], [140, -2], [150, -4], [180, -10]]
export function lobe(e: Engine, w: Working, angle: number): number {
  const full = clamp((exhaust(e, w) - e.dry / 2) / (e.dry / 2))
  const slow = e.fans ? 0 : full
  const dry = along(SLOW, angle) + (along(FULL, angle) - along(SLOW, angle)) * slow
  return dry + (along(REHEAT, angle) - dry) * clamp(w.reheat)
}
// The fan's whine out of the intake; a fan that moves most of the air is heard
// from behind as well.
const FAN: Curve = [[0, 0], [45, 0], [70, -4], [90, -10], [120, -17], [180, -26]]
const FANS: Curve = [[0, 0], [45, 0], [70, -2], [90, -4], [120, -3], [150, -6], [180, -12]]
// How high the roar is pitched by the angle: brightest to the side, and a rumble
// close behind.
const PITCH: Curve = [[0, 2.6], [31, 2.6], [60, 4], [90, 5], [111, 3.2], [134, 1.85], [150, 1.1], [156, 0.6], [180, 0.45]]

export interface Outside {
  roar: number // gains, 1 for the F/A-18C's one engine at full dry power where it is loudest
  crackle: number
  hiss: number
  fan: number
  pitch: number // Hz the roar is strongest at
  whine: number // turns a second of the fan
}

// outside is an engine as it is heard from an angle off the nose, radians, flying
// at a speed: the air it flies through takes from the jet's.
export function outside(e: Engine, w: Working, bearing: number, speed: number): Outside {
  const angle = (bearing * 180) / Math.PI
  const u = Math.max(exhaust(e, w), 20)
  const aft = clamp((angle - 90) / 30)
  // flying takes from the lobe behind, and adds to what goes ahead (an F-35's flypast against its run-up)
  const flown = aft * (u > speed ? 45 * Math.log10(Math.max((u - 0.7 * speed) / u, 0.1)) : -45) + (1 - aft) * 5 * clamp(speed / 130)
  const level = SPREAD * roar(e, w) + lobe(e, w, angle) + flown + (e.fans ? 6 : 0) // its fan's own air, and its turbine
  const share = crackling(u) * (0.4 + 0.6 * clamp((angle - 60) / 50))
  const turning = shaft(w)
  // the jet drowns the fan of an engine near full power, but not one that moves most of its air
  const buried = e.fans ? 1 : 1 - clamp((turning - 0.8) / 0.12)
  return {
    roar: loudness(level) * Math.sqrt(1 - share),
    crackle: loudness(level) * Math.sqrt(share),
    hiss: loudness(SPREAD * roar(e, w) - 21 + flown),
    fan: buried * loudness((e.fans ? -28 : -12) + 45 * Math.log10(Math.max(turning, 0.05)) + along(e.fans ? FANS : FAN, angle) - (e.hidden ? 8 : 0)),
    pitch: ((0.2 * u) / (e.width * (1 + clamp(w.reheat) * (0.5 + 1.7 * aft)))) * along(PITCH, angle),
    whine: e.fan * turning,
  }
}
// The levels between an idle and full reheat are drawn together, as a recording's
// are, or an idling jet would not be heard at all.
const SPREAD = 0.75

// In the seat they are closer still: much of what comes through is the engine's
// own turning and shaking, which an idle has too.
const CARRIED = 0.5

export interface Inside {
  rumble: number // a gain
  muffle: number // Hz, what comes through to the cockpit
  burner: number // a gain
  hum: number // of the shafts
  whine: number // of the fan
  fan: number // turns a second
  core: number
}

// inside is an engine as it is heard in the seat. Faster than sound its roar is
// left behind, and only what the airframe carries comes forward.
export function inside(e: Engine, w: Working, mach = 0): Inside {
  const turning = shaft(w)
  const left = 1 - 0.45 * clamp((mach - 0.95) / 0.15)
  const loud = loudness(CARRIED * roar(e, w))
  return {
    rumble: left * loud,
    muffle: 160 + 420 * clamp(w.power),
    burner: left * loudness(CARRIED * roar(e, { power: 1, reheat: 1 })) * clamp(w.reheat) ** 0.5,
    hum: turning ** 3,
    whine: turning ** 2 * (e.hidden ? 0.5 : 1),
    fan: e.fan * turning,
    core: e.core * turning ** 0.5,
  }
}

// ---------------------------------------------------------------- the loops

export const LOUD = 0.2 // each loop's own strength, root mean square, so that a gain is a loudness
const ROARING = 350 // Hz the roar's loop is strongest at
const WHINE = 100 // turns a second the fan's loop is laid at

// haystack is a jet's own spectrum: how strong each pitch is, dB, for one whose
// octaves are loudest at the pitch given. The F404's at full dry power, 134
// degrees off the nose, whose octaves fall about 2, 6, 9 and 13 dB going up.
export function haystack(pitch: number, strongest: number): number {
  const x = Math.log2(pitch / strongest)
  return (x < 0 ? -1.2 * x * x + 1.5 * x : -0.3 * x * x - 2 * x) - 3 * x
}

export function roar_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => haystack(pitch, ROARING) - (pitch < 25 ? 30 : 0), LOUD, 11)
}

// crackle_shape is the same roar run up into shocks: each a front that rises at
// once and falls away slowly, the ragged tearing of a jet in reheat.
export function crackle_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => haystack(pitch, ROARING) - (pitch < 25 ? 30 : 0) - (pitch > 1600 ? 9 * Math.log2(pitch / 1600) : 0), LOUD, 12)
  steepened(d, 14)
}

export function hiss_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => haystack(pitch, 2500), LOUD, 13)
}

// fan_shape is a fan's whine: its blades' passing and the buzz between, since no
// two blades are quite alike and each turn repeats the difference.
export function fan_shape(d: Float32Array, blades: number): void {
  const tones: [number, number][] = []
  for (let k = 3; k <= blades * 2 + 6; k++) {
    const passing = k === blades ? 0 : k === 2 * blades ? -7 : null
    tones.push([k * WHINE, passing ?? -17 - 7 * Math.sin(k * 12.9898) ** 2 - 5 * Math.abs(Math.log2(k / (0.6 * blades)))])
  }
  lines(d, RATE, tones, LOUD, 14)
}

// lit_shape is the reheat catching: a soft heavy thump and the roar after it.
export const LIT = 0.7 // s
export function lit_shape(d: Float32Array, rate: number, random: () => number = Math.random): void {
  let low = 0
  let lower = 0
  for (let i = 0; i < d.length; i++) {
    const t = i / rate
    low += (random() * 2 - 1 - low) * 0.05
    lower += (low - lower) * 0.05
    const rise = Math.min(1, t / 0.012)
    d[i] = rise * (0.62 * Math.sin(2 * Math.PI * (30 * t + 1.1 * (1 - Math.exp(-t / 0.05)))) * Math.exp(-t / 0.13) + 5 * lower * Math.exp(-t / 0.2)) * Math.min(1, (LIT - t) / 0.1)
  }
}

// ---------------------------------------------------------------- the voices

const EASE = 0.06 // s, over which each setting is reached

interface Part {
  source: AudioBufferSourceNode
  gain: GainNode
}
function part(c: BaseAudioContext, name: string, fill: (d: Float32Array) => void, out: AudioNode): Part {
  const gain = c.createGain()
  gain.gain.value = 0
  gain.connect(out)
  return { source: looping(c, laid(c, name, fill), gain), gain }
}
function ease(p: AudioParam, value: number, time: number, over = EASE): void {
  p.setTargetAtTime(value, time, over)
}

// Aloud is one jet's engines heard from outside.
export interface Aloud {
  set: (w: Working | null, bearing: number, speed: number, bend: number, time: number) => void
  drop: () => void
}
export function aloud(c: BaseAudioContext, e: Engine, count: number, out: AudioNode): Aloud {
  const parts = {
    roar: part(c, 'roar', roar_shape, out),
    crackle: part(c, 'crackle', crackle_shape, out),
    hiss: part(c, 'hiss', hiss_shape, out),
    fan: part(c, `fan ${e.blades}`, (d) => fan_shape(d, e.blades), out),
  }
  const many = Math.sqrt(count)
  return {
    set(w, bearing, speed, bend, time) {
      const m = w && outside(e, w, bearing, speed)
      for (const name of ['roar', 'crackle', 'hiss', 'fan'] as const) ease(parts[name].gain.gain, m ? many * m[name] : 0, time)
      if (!m) return
      const pace = clamp((m.pitch / ROARING) * bend, 0.1, 8)
      ease(parts.roar.source.playbackRate, pace, time)
      ease(parts.crackle.source.playbackRate, pace, time)
      ease(parts.hiss.source.playbackRate, clamp(bend, 0.3, 3), time)
      ease(parts.fan.source.playbackRate, clamp((m.whine / WHINE) * bend, 0.02, 6), time)
    },
    drop() {
      for (const { source, gain } of Object.values(parts)) {
        source.stop()
        source.disconnect()
        gain.disconnect()
      }
    },
  }
}

// Aboard is the same engines heard from the seat: one ahead of the spine, two a
// little to either side.
export interface Aboard {
  set: (each: readonly Working[] | null, mach: number, time: number) => void
  drop: () => void
}
const ASIDE = 0.45 // how far to a side each of two is heard, of all the way
export function aboard(c: BaseAudioContext, e: Engine, count: number, out: AudioNode): Aboard {
  const sides = Array.from({ length: count }, (_, i) => {
    const place = c.createStereoPanner()
    place.pan.value = count > 1 ? (i ? ASIDE : -ASIDE) : 0
    place.connect(out)
    const muffle = c.createBiquadFilter()
    muffle.type = 'lowpass'
    muffle.connect(place)
    const deep = c.createBiquadFilter()
    deep.type = 'lowpass'
    deep.frequency.value = 170
    deep.connect(place)
    const top = c.createBiquadFilter()
    top.type = 'lowpass'
    top.frequency.value = 3800 // what a helmet lets by
    top.connect(place)
    const hum = c.createGain()
    hum.gain.value = 0
    hum.connect(place)
    const shafts = [0, 1].map((k) => {
      const tone = c.createOscillator()
      tone.type = 'sine'
      const share = c.createGain()
      share.gain.value = k ? 0.7 : 1
      tone.connect(share).connect(hum)
      tone.start()
      return { tone, share }
    })
    return { place, muffle, deep, top, hum, shafts, rumble: part(c, 'roar', roar_shape, muffle), burner: part(c, 'roar', roar_shape, deep), whine: part(c, `fan ${e.blades}`, (d) => fan_shape(d, e.blades), top) }
  })
  return {
    set(each, mach, time) {
      sides.forEach((s, i) => {
        const w = each?.[i]
        const m = w && inside(e, w, mach)
        // two of one kind are never quite in step, and beat
        const apart = i ? 1.006 : 1
        ease(s.rumble.gain.gain, m ? SEAT.rumble * m.rumble : 0, time)
        ease(s.burner.gain.gain, m ? SEAT.burner * m.burner : 0, time)
        ease(s.hum.gain, m ? SEAT.hum * m.hum : 0, time)
        ease(s.whine.gain.gain, m ? SEAT.whine * m.whine : 0, time)
        if (!m) return
        ease(s.muffle.frequency, m.muffle, time)
        ease(s.shafts[0].tone.frequency, m.fan * apart, time)
        ease(s.shafts[1].tone.frequency, m.core * apart, time)
        ease(s.whine.source.playbackRate, clamp((m.fan * apart) / WHINE, 0.02, 6), time)
      })
    },
    drop() {
      for (const s of sides) {
        for (const { source, gain } of [s.rumble, s.burner, s.whine]) {
          source.stop()
          source.disconnect()
          gain.disconnect()
        }
        for (const { tone, share } of s.shafts) {
          tone.stop()
          tone.disconnect()
          share.disconnect()
        }
        for (const node of [s.hum, s.muffle, s.deep, s.top, s.place]) node.disconnect()
      }
    },
  }
}
// How loud each part is in the seat, for one engine at full dry power.
const SEAT = { rumble: 0.5, burner: 0.45, hum: 0.012, whine: 0.02 }
