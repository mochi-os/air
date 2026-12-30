// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The one-shots: what is heard once each time it happens, by name, each the
// samples that fill it. A flight needs all of them at hand, so they are filled
// ahead of it, off the page's own thread where they can be (prepared.ts). Pure,
// so the shapes are tested where no AudioContext exists.
import { LENGTHS, SHAPES } from './cabin'
import { RATE } from './noise'
import { BOOM, boom_shape, detonation_shape, lasts, type Medium, ROLL, roll_shape, SIZES, SPLASH, splash_shape } from './report'
import { LIT, lit_shape } from './turbofan'

// The MASTER CAUTION tone, NATOPS 2.17.2.1: 0.8 s in all - a 0.25 s sound, a
// 0.15 s sound of higher pitch, then one repetition of the pair. The manual
// gives no frequencies, so the lower note keeps the 1 kHz the beep had and the
// higher sits a fifth above it. Steady notes with 8 ms edges against clicks;
// the amplitude holds the beep's measured loudness (mixcheck's frozen RMS) so
// the alert family keeps its ordering under the law and warning tones. Pure,
// so the shape is tested where no AudioContext exists.
export const CAUTION_LENGTH = 0.8
export const CAUTION_NOTES: readonly (readonly [number, number, number])[] = [
  [0, 0.25, 1000],
  [0.25, 0.15, 1500],
  [0.4, 0.25, 1000],
  [0.65, 0.15, 1500],
] // [start s, length s, Hz]
export function caution_shape(d: Float32Array, r: number): void {
  const edge = 0.008 * r
  for (const [at, length, hz] of CAUTION_NOTES) {
    const start = Math.floor(at * r)
    const n = Math.floor(length * r)
    for (let i = 0; i < n && start + i < d.length; i++) {
      const env = Math.min(1, i / edge, (n - i) / edge)
      d[start + i] += Math.sin((i / r) * 2 * Math.PI * hz) * env * 0.19
    }
  }
}

// decay is the exponential envelope every baked shot is shaped with: sample i
// at `rate`, falling to 1/e after t seconds.
function decay(i: number, rate: number, t: number): number {
  return Math.exp(-i / (rate * t))
}

// burst_shape fills a loop with a slower gun's shots, each heard on its own
// and felt through the airframe: a crack, the breech's knock and a rumble
// that has not died when the next goes. The loop holds whole shots
// (burst_length), so it repeats without a stumble.
export function burst_shape(d: Float32Array, r: number, rate: number): void {
  const every = d.length / Math.max(1, Math.round((d.length / r) * rate))
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const since = i % every
    const white = Math.random() * 2 - 1
    low = (low + 0.06 * white) / 1.06
    d[i] =
      white * 0.45 * decay(since, r, 0.003) +
      Math.sin((since / r) * 2 * Math.PI * 75) * 0.36 * decay(since, r, 0.012) +
      low * 1.8 * (0.25 + 0.75 * decay(since, r, 0.018))
  }
}

// stream_shape fills a burst with a fast gun's shots as they are heard outside
// it (a ship's close-in gun): each a hard crack over a thump, near enough
// together to run into one tearing buzz at the rate it fires. The burst holds
// whole shots, so the next follows it without a stumble.
export function stream_shape(d: Float32Array, r: number, rate: number): void {
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const since = i % (r / rate)
    const white = Math.random() * 2 - 1
    low = (low + 0.08 * white) / 1.08
    d[i] =
      white * 0.75 * decay(since, r, 0.0022) +
      Math.sin((since / r) * 2 * Math.PI * 110) * 0.4 * decay(since, r, 0.006) +
      low * 1.5 * (0.45 + 0.55 * decay(since, r, 0.005))
  }
}

// cluster_shape is a gun with turning barrels from inside its own jet: its shots
// run into one deep tearing roar felt through the airframe, a pulse comb at its
// rate over heavy noise with a rumble riding it, not countable pops.
export function cluster_shape(d: Float32Array, r: number, rate: number): void {
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const white = Math.random() * 2 - 1
    low = (low + 0.06 * white) / 1.06
    const beat = Math.sin((i / r) * 2 * Math.PI * rate)
    d[i] = (low * 2.6 + white * 0.35) * (0.55 + 0.45 * Math.max(0, beat)) * 0.75 + beat * 0.18
  }
}

// The warhead itself. This opened on 30 ms of noise at 1.2 over a low rumble
// at 3.2 decaying across 0.7 s: by energy the rumble was six times the crack
// and twenty times its length, so a heater fusing 9 m off the canopy arrived
// as a rumble with a tick on the front, and the pilot it killed reported a
// crash with no crack (recording 01a0c91b, 2026-09-22). Kilograms of high
// explosive at nine metres is an impulse first: the crack carries the
// buffer's energy and its peak, and a thump follows it through the structure.
// The rumble stays at 3.2 because it is all a distant burst is made of: the
// play-time lowpass closes toward 180 Hz past 150 m and removes the crack, so
// cutting the rumble to make room for the crack made every far burst about
// 3 dB quieter on a small speaker. The crack and thump are sized to leave the
// peak inside the headroom with the rumble at full strength. `random` is the
// noise source, so a test can draw the same buffer twice.
export function blast_shape(
  d: Float32Array,
  rate: number,
  random: () => number = Math.random
): void {
  detonation_shape(d, rate, 1, 'air', random)
}

// The near pass, the shot itself: a round that MISSES must not sound like one
// that fused. This opened on a 12 ms white transient at 1.4, which is an
// impulsive crack, which is what a warhead sounds like — and a pilot duly
// reported hearing a missile "detonate not far from me" about a pair that
// passed at 43 and 48 m and never armed (recording 01a0b090, 2026-09-17).
// Nothing in that fight fused at all. What a pass actually gives the ear is
// doppler: a rush that swells, sweeps DOWN through the moment of closest
// approach, and recedes. So there is no transient, and the sweep is baked into
// the buffer, because play() can only hang a STATIC filter on a shot.
export function flyby_shape(d: Float32Array, rate: number): void {
  void rate // the shape is a function of position through the buffer, not of the sample rate
  let last = 0
  let slow = 0
  for (let i = 0; i < d.length; i++) {
    const position = i / d.length
    // The pass sits at 30% of the buffer: everything before it is approach.
    const swell =
      position < 0.3
        ? Math.sin((position / 0.3) * Math.PI * 0.5)
        : Math.exp(-(position - 0.3) * 4.2)
    // Doppler on a noise band: a one-pole's coefficient IS its brightness, so
    // sweeping the coefficient through the pass is the pitch falling. Swept,
    // rather than decayed away from an attack, which is what reads as a crack.
    const bright = 0.06 + 0.69 / (1 + Math.exp((position - 0.32) * 14))
    const white = Math.random() * 2 - 1
    last = last + (white - last) * bright
    slow = slow + (last - slow) * 0.01 // shed the rumble: this should read as air, not thunder
    // 0.95 keeps the worst peak near 0.88 and the mean near 0.82 over repeated
    // renders. The old shot peaked at 2.16 and clipped hard, and that clipping
    // was itself part of the crack; the level it lost here is given back in
    // flyby_voice, where it can be set against range rather than by accident.
    d[i] = (last - slow) * swell * 0.95
  }
}

export const SPINUP = 0.4 // s the barrels take to wind up, a guess

// Shot is one of them: how long it lasts, s, and what fills it at a rate, samples
// a second; for each ear apart where there are two.
export interface Shot {
  length: number
  fill: (d: Float32Array, rate: number) => void
  rate?: number // SAMPLES unless it says
  ears?: number
}
export const SAMPLES = 48000 // a second

export const SHOTS: Record<string, Shot> = {
  gun: { length: 0.5, fill: (d, r) => cluster_shape(d, r, 100) },
  // Trigger release: the rotary cluster winds down — a falling whir under a
  // fading rumble.
  gunspin: {
    length: 0.7,
    fill: (d, r) => {
      let phase = 0
      for (let i = 0; i < d.length; i++) {
        const f = 95 - 65 * (i / d.length)
        phase += (2 * Math.PI * f) / r
        const comb = 0.5 + 0.5 * Math.max(0, Math.sin(phase))
        d[i] =
          ((Math.random() * 2 - 1) * 0.3 +
            Math.sin((i / r) * 2 * Math.PI * 55) * 0.25) *
          comb *
          decay(i, r, 0.35)
      }
    },
  },
  // Before the first round the cluster winds up: the same whir, rising.
  spinup: {
    length: SPINUP,
    fill: (d, r) => {
      let phase = 0
      for (let i = 0; i < d.length; i++) {
        const f = 25 + 75 * (i / d.length)
        phase += (2 * Math.PI * f) / r
        const comb = 0.5 + 0.5 * Math.max(0, Math.sin(phase))
        d[i] = ((Math.random() * 2 - 1) * 0.3 + Math.sin(phase) * 0.25) * comb * (i / d.length)
      }
    },
  },
  // Rounds striking us: a metallic clank cluster.
  hit: {
    length: 0.25,
    fill: (d, r) => {
      for (const [f, a] of [
        [2100, 0.5],
        [3400, 0.3],
        [820, 0.6],
      ] as [number, number][])
        for (let i = 0; i < d.length; i++)
          d[i] += Math.sin((i / r) * 2 * Math.PI * f) * decay(i, r, 0.03) * a
      for (let i = 0; i < r * 0.01; i++)
        d[i] += (Math.random() * 2 - 1) * decay(i, r, 0.004) * 0.8
    },
  },
  // Explosion: a crack and a thump into a long low rumble; shaped in
  // blast_shape (distance shaping at play time).
  explosion: { length: lasts(1, 'air'), fill: blast_shape },
  // The same come round after it, for each ear its own.
  roll: { length: ROLL, fill: roll_shape, ears: 2 },
  boom: { length: BOOM, fill: boom_shape },
  splash: { length: SPLASH, fill: splash_shape },
  lit: { length: LIT, fill: lit_shape },
  // Missile away: a bandpass whoosh sweeping down with a rumble tail.
  launch: {
    length: 1.4,
    fill: (d, r) => {
      let last = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        last = last + (white - last) * (0.35 - 0.28 * (i / d.length))
        d[i] = last * decay(i, r, 0.6) * 0.9
      }
    },
  },
  // Flare pop.
  flare: {
    length: 0.3,
    fill: (d, r) => {
      for (let i = 0; i < d.length; i++)
        d[i] = (Math.random() * 2 - 1) * decay(i, r, 0.05) * 0.5
    },
  },
  // Missile flyby (#80): a round passing close without fusing — a rush that
  // swells, sweeps down through the closest approach and recedes. Shaped in
  // flyby_shape.
  flyby: { length: 1.1, fill: flyby_shape },
  // Catapult: holdback clunk, building rumble, end clunk.
  catapult: {
    length: 2.6,
    fill: (d, r) => {
      const clunk = (at: number, f: number, a: number) => {
        const base = Math.floor(at * r)
        for (let i = 0; i < r * 0.15 && base + i < d.length; i++)
          d[base + i] +=
            Math.sin((i / r) * 2 * Math.PI * f) * decay(i, r, 0.04) * a
      }
      clunk(0, 70, 1.0)
      let last = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        last = (last + 0.02 * white) / 1.02
        d[i] += last * 3 * Math.min(1, (i / d.length) * 1.6) * 0.8
      }
      clunk(2.3, 55, 1.1)
    },
  },
  // Trap: from the cockpit an arrestment is deceleration — airframe groan in
  // waves and a rattling tyre screech — not a wire's guitar string.
  trap: {
    length: 1.6,
    fill: (d, r) => {
      let low = 0
      let phase = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        low = (low + 0.05 * white) / 1.05
        phase += (2 * Math.PI * (85 - 35 * (i / d.length))) / r
        const groan =
          Math.sin(phase) * (0.55 + 0.45 * Math.sin((i / r) * 2 * Math.PI * 7.3))
        d[i] = low * 3.0 * decay(i, r, 0.5) + groan * decay(i, r, 0.3) * 0.28
        if (i < r * 1.1)
          d[i] +=
            white *
            (0.3 + 0.25 * Math.sin((i / r) * 2 * Math.PI * 13)) *
            decay(i, r, 0.4) *
            0.5
      }
    },
  },
  // Touchdown: a thump and a tyre chirp.
  touchdown: {
    length: 0.5,
    fill: (d, r) => {
      for (let i = 0; i < d.length; i++) {
        d[i] += Math.sin((i / r) * 2 * Math.PI * 55) * decay(i, r, 0.09) * 1.0
        if (i < r * 0.06)
          d[i] += (Math.random() * 2 - 1) * decay(i, r, 0.02) * 0.45
      }
    },
  },
  // Actuator servo: a soft falling whine for gear/flap/hook travel.
  // The trailing-edge actuator, repeated through the travel the way the gear
  // pump is (#193). It used to be a single 1.8 s glide at CONSTANT amplitude:
  // no attack, no decay, so the buffer ended at full level on an arbitrary
  // phase and the last sample was a step — the click the pilot reported. An
  // electric screw actuator under air load is a strained whirr, not a tone, so
  // the harmonics are rough and there is broadband noise riding them.
  servo: {
    length: 0.5,
    fill: (d, r) => {
      for (let i = 0; i < d.length; i++) {
        const env = Math.min(1, i / (r * 0.04)) * Math.min(1, (d.length - i) / (r * 0.06))
        const f = 300 + 30 * Math.sin((i / r) * 2 * Math.PI * 7) // the load beats as the surface runs
        const whirr =
          Math.sin((i / r) * 2 * Math.PI * f) * 0.5 +
          Math.sin((i / r) * 2 * Math.PI * f * 1.97) * 0.3 +
          Math.sin((i / r) * 2 * Math.PI * f * 0.5) * 0.25
        d[i] = (whirr + (Math.random() * 2 - 1) * 0.3) * env * 0.085
      }
    },
  },
  // Gear cycle (#88): the hydraulic pump pulse repeated through the transit,
  // the hard downlock thunk (played three times, staggered — nose and mains
  // lock at different moments), and the softer double door thump that ends a
  // retraction. Up and down genuinely differ in the real jet.
  pump: {
    length: 0.55,
    fill: (d, r) => {
      for (let i = 0; i < d.length; i++) {
        const env = Math.min(1, i / (r * 0.05)) * decay(i, r, 0.4)
        const hum =
          Math.sin((i / r) * 2 * Math.PI * 84) * 0.5 +
          Math.sin((i / r) * 2 * Math.PI * 173) * 0.35
        d[i] = (hum + (Math.random() * 2 - 1) * 0.22) * env * 0.24 // the transit pump was inaudible under the engine floor (#88 mix audit)
      }
    },
  },
  lock: {
    length: 0.28,
    fill: (d, r) => {
      let low = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        low = (low + 0.09 * white) / 1.09
        d[i] =
          low * 5.2 * decay(i, r, 0.05) +
          Math.sin((i / r) * 2 * Math.PI * 62) * decay(i, r, 0.09) * 0.5
      }
    },
  },
  door: {
    length: 0.34,
    fill: (d, r) => {
      let low = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        low = (low + 0.07 * white) / 1.07
        const second = i > r * 0.16 ? decay(i - r * 0.16, r, 0.05) : 0
        d[i] = low * (2.6 * decay(i, r, 0.05) + 2.0 * second)
      }
    },
  },
  // Ejection: canopy bang, rocket roar, wind tail.
  eject: {
    length: 2.0,
    fill: (d, r) => {
      let last = 0
      for (let i = 0; i < d.length; i++) {
        const white = Math.random() * 2 - 1
        if (i < r * 0.05) d[i] += white * decay(i, r, 0.015) * 1.3
        if (i > r * 0.08 && i < r * 0.7) d[i] += white * 0.6
        last = (last + 0.04 * white) / 1.04
        if (i >= r * 0.6) d[i] += last * 2.5 * decay(i - r * 0.6, r, 0.5)
      }
    },
  },
  // Master caution: the NATOPS tone (caution_shape).
  caution: { length: CAUTION_LENGTH, fill: caution_shape },
  // Gear warning horn: a slow insistent low beep (looped while active).
  horn: {
    length: 1.0,
    fill: (d, r) => {
      for (let i = 0; i < r * 0.55; i++)
        d[i] =
          Math.sin((i / r) * 2 * Math.PI * 250) *
          Math.min(1, i / (r * 0.01), (r * 0.55 - i) / (r * 0.02)) *
          0.3
    },
  },
  // Radar-altimeter low-altitude warning: an urgent descending whoop, twice.
  law: {
    length: 0.9,
    fill: (d, r) => {
      const whoop = (at: number) => {
        const base = Math.floor(at * r)
        let phase = 0
        for (let i = 0; i < r * 0.3 && base + i < d.length; i++) {
          phase += (2 * Math.PI * (1500 - 950 * (i / (r * 0.3)))) / r
          d[base + i] +=
            Math.sin(phase) *
            Math.min(1, i / (r * 0.008), (r * 0.3 - i) / (r * 0.02)) *
            0.42
        }
      }
      whoop(0)
      whoop(0.42)
    },
  },
}
// An aircraft's own parachute (cabin.ts).
for (const [name, fill] of Object.entries(SHAPES)) SHOTS[name] = { length: LENGTHS[name as keyof typeof LENGTHS], fill }
// Every burst, by what it goes off in and its size, but the one that is the explosion.
export const blast = (size: number, medium: Medium): string => (size === 1 && medium === 'air' ? 'explosion' : `burst ${medium} ${size}`)
for (const size of SIZES)
  for (const medium of ['air', 'ground', 'sea', 'ship'] as const)
    SHOTS[blast(size, medium)] ??= { length: lasts(size, medium), fill: (d, r) => detonation_shape(d, r, size, medium), rate: RATE }

// shot is one's samples, for each ear.
export function shot(name: string): Float32Array<ArrayBuffer>[] {
  const { length, fill, rate = SAMPLES, ears = 1 } = SHOTS[name]
  return Array.from({ length: ears }, () => {
    const samples = new Float32Array(Math.ceil(rate * length))
    fill(samples, rate)
    return samples
  })
}
