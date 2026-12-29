// Mochi Air app: How buffet and rough air shake the pilot's eye
// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Rhythm is how an airframe shakes: the frequencies of its own that a pilot
// feels, the slowest first, and one too quick to be seen, which is heard.
export interface Rhythm {
  modes: [number, number, number] // Hz
  hum?: number // Hz
}

// USUAL is the rhythm of an airframe that gives none of its own.
export const USUAL: Rhythm = { modes: [6, 9, 14] }

// REACH is the furthest the eye is ever moved, in metres. The F/A-18C's cockpit
// has had what no eye within 10 mm of the seat's own can see taken out of it.
export const REACH = 0.009

const SWING = 0.004 // m: what the hardest shaking moves the eye up and down, as a root mean square
const ACROSS = 0.4 // sideways, as a share of that
const ALONG = 0.2 // and forward and back
const DAMPING = 0.1 // of each mode, which sets how long it keeps its beat

// shares is how much of the shaking each mode has, as shares of its variance:
// the quickest at its onset, the slowest at its hardest (US patent 4030208).
export function shares(strength: number): [number, number, number] {
  const deep = Math.min(1, Math.max(0, (strength - 0.1) / 0.7))
  return [deep * deep, 2 * deep * (1 - deep), (1 - deep) * (1 - deep)]
}

// pace is the beat it keeps, in Hz: its modes' own, by their shares.
export function pace(strength: number, rhythm: Rhythm = USUAL): number {
  return shares(strength).reduce((sum, share, i) => sum + share * rhythm.modes[i], 0)
}

// sound is what is heard of an airframe's own buffet and of rough air: a rumble
// at the shake's beat, and from half strength, since the fins shake last, the
// hum of what twists too fast to be felt, 3 dB under it at the hardest.
export function sound(own: number, rough: number, rhythm: Rhythm = USUAL): { rumble: number; beat: number; hum: number } {
  const strength = Math.max(own, rough)
  return { rumble: strength * 0.9, beat: pace(strength, rhythm), hum: rhythm.hum ? Math.max(0, own - 0.5) * 2.2 : 0 }
}

// Offset is where the shaking has the eye, in metres from its place.
export interface Offset {
  up: number
  side: number
  fore: number
}

// Shaking moves the eye as the airframe's modes would, each a random swing
// about its own frequency. What it draws does not depend on how often it is
// asked: each step is as far as the time since the last takes it.
export class Shaking {
  private swings = Array.from({ length: 9 }, () => [0, 0])
  private offset: Offset = { up: 0, side: 0, fore: 0 }

  constructor(private random: () => number = Math.random) {}

  // step carries it on by some seconds, at a strength of 0 to 1. The strength
  // tells at once, so that a vortex's knock is not lost.
  step(seconds: number, strength: number, rhythm: Rhythm = USUAL): Offset {
    const share = shares(strength).map(Math.sqrt)
    const axes = [0, 0, 0]
    this.swings.forEach((swing, i) => {
      const turn = 2 * Math.PI * rhythm.modes[i % 3] * seconds
      const kept = Math.exp(-DAMPING * turn)
      const fresh = Math.sqrt(1 - kept * kept)
      // two normal numbers from two even ones (Box and Muller)
      const size = fresh * Math.sqrt(-2 * Math.log(1 - this.random()))
      const angle = 2 * Math.PI * this.random()
      const [x, y] = swing
      swing[0] = kept * (x * Math.cos(turn) - y * Math.sin(turn)) + size * Math.cos(angle)
      swing[1] = kept * (x * Math.sin(turn) + y * Math.cos(turn)) + size * Math.sin(angle)
      axes[Math.floor(i / 3)] += swing[0] * share[i % 3]
    })
    const size = Math.min(1, Math.max(0, strength)) * SWING
    const [up, side, fore] = [axes[0] * size, axes[1] * size * ACROSS, axes[2] * size * ALONG]
    const far = Math.hypot(up, side, fore) / REACH
    const within = far > 0 ? Math.tanh(far) / far : 1
    this.offset.up = up * within
    this.offset.side = side * within
    this.offset.fore = fore * within
    return this.offset
  }
}
