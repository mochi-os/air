// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What bursts and burns, and the smoke it leaves: each kind of burst is a
// recipe of puffs, which this moves through the air and hands to billow.ts to
// be drawn. A warhead cracks: a white flash, hot fragments and a ball of dirty
// grey smoke. Fuel rolls up orange and closes over in black, and what it blows
// apart falls burning. A bomb throws up earth, or a tall white column of water.
// A fire burns where it stands or trails from what carries it, and its smoke
// rises, leans on the wind and thins. Lengths are metres, times seconds.
import type { Billows, Name } from './billow'
import { SHEETS, played, sheet_of } from './billow'

export interface Way {
  x: number
  y: number
  z: number
}

export interface Puff {
  after?: number // seconds until it begins
  life: number
  x: number
  y: number
  z: number
  vx?: number
  vy?: number
  vz?: number
  drag?: number // how much of its speed through the air it loses, a second
  lift?: number // m/s² up, as long as it is hot
  cool?: number // how fast that heat goes, a second
  sway?: number // m/s² of the air's own turning about
  wide: number // across when it begins,
  grown?: number // when it has swollen,
  swell?: number // as fast as this, s,
  creep?: number // and how it goes on spreading, m/s
  sheet?: Name // the simulation it is a picture of, or else one of the two of smoke
  kind?: 'billow' | 'spark' | 'glare'
  from?: number // the part of the sheet it plays, 0..1,
  to?: number
  over?: number // in so many seconds, or as many as it lives,
  round?: boolean // or round and round
  axis?: Way // what it stands along, or else it is turned any way
  tint?: readonly [number, number, number]
  hides?: number // how solid it is, 0..1
  rise?: number // seconds to come up,
  tail?: number // and the share of its life in which it goes
  heat?: number
  shutter?: number // seconds a spark streaks over
  least?: number // the least of its range a glare spans
}

// Glow is a light a burst or a fire gives: what stands about it is lit by it.
export interface Glow {
  x: number
  y: number
  z: number
  reach: number // m at which it is a quarter as strong
  strong: number
  white: number // 0 the orange of fire, 1 white
  steady?: boolean // what burns on, not a flash
  share?: number // how much of a fire's light it throws far off, if it is small for how bright it is
}

// Star is something burning too bright for the eye to take, from any distance:
// a flare, a rocket motor.
interface Star {
  x: number
  y: number
  z: number
  wide: number // m the glare spans about it, or so much of its range
  least: number
  strong: number
  tint: readonly [number, number, number]
  back?: Way // where its flame reaches to from it, m
  thick?: number
}

type Glare = Pick<Star, 'wide' | 'least' | 'strong' | 'tint'>

// Foil is a bundle of chaff in the air, its glints worked out from their number.
interface Foil {
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  size: number
  age: number
  life: number
  seed: number
}
// MOTOR_GLARE is how wide a fighter's missile's flame shines, m: the view that
// follows a round keeps it off what the round goes for.
export const MOTOR_GLARE = 3.2
// dice is a number from 0 to 1 of a glint's own: its bundle's, which it is and what it is for.
const dice = (seed: number, which: number, what: number): number => { const s = Math.sin(seed * 0.0127 + which * 127.1 + what * 311.7) * 43758.5453; return s - Math.floor(s) }
const GLINTS = 170 // of a jet's bundle, about a quarter of them flashing at once; a ship's holds twice as many

interface Flash extends Glow {
  age: number
  after: number
  life: number
  vx: number
  vy: number
  vz: number
}

// Piece is something burning as it flies, shedding flame and smoke on its way.
interface Piece {
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  age: number
  life: number
  drag: number
  size: number
  due: number // m it has gone since it last left a puff
  left?: object // the smoke it has laid behind it
}

const SOOT = [0.047, 0.043, 0.04] as const // burnt fuel's smoke
const GREY = [0.14, 0.132, 0.125] as const // a warhead's
const WHITE = [0.8, 0.79, 0.77] as const // a big rocket motor's
export const EARTH = [0.138, 0.126, 0.107] as const
export const SPRAY = [0.86, 0.9, 0.94] as const
const GRAVITY = 9.81
const FIELDS = ['age', 'after', 'life', 'x', 'y', 'z', 'vx', 'vy', 'vz', 'drag', 'lift', 'cool', 'sway', 'wide', 'grown', 'swell', 'creep', 'sheet', 'from', 'to', 'over', 'round', 'ax', 'ay', 'az', 'turn', 'spin', 'r', 'g', 'b', 'hides', 'rise', 'tail', 'heat', 'shutter', 'least', 'seed'] as const
type Field = (typeof FIELDS)[number]
const SPARK = -2, GLARE = -1
const ROLLED = 0.3 // how far through its sheet a puff of smoke begins: before then it is the ball the simulation let go

const mix = (a: number, b: number, t: number) => a + (b - a) * t
const clamp = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high)

export class Fires {
  readonly held: Record<Field, Float32Array>
  count = 0
  limit: number // how many it may hold, by the graphics settings
  readonly glows: Glow[] = [] // this frame's, the strongest first
  beacon?: Glow // the one that throws the most light far off
  readonly pieces: Piece[] = []
  thread?: (piece: Piece) => void // lays the thin smoke of a thrown bit, or it is left in puffs
  private readonly flashes: Flash[] = []
  private readonly burning: Glow[] = [] // what burns on, since the last step
  private readonly stars: Star[] = [] // the brightest of it, to be drawn until the next
  private stale = 0 // how many of those the last step has had
  private readonly brief: Star[] = [] // and what is drawn once
  private readonly foil: Foil[] = []
  private stepping = false
  day = 1 // how strongly the sun lights a thing that faces it
  night = 0 // how dark it is, to 1: an eye opened to it is dazzled by the more

  constructor(readonly room: number, private readonly random: () => number = Math.random) {
    this.held = Object.fromEntries(FIELDS.map((f) => [f, new Float32Array(room)])) as Record<Field, Float32Array>
    this.limit = room
  }

  private spread(size = 1): number {
    return (this.random() - 0.5) * 2 * size
  }

  // puff lets one go. A full sky takes the one nearest its end instead of the
  // newest: what has just burst shows, whatever still hangs about.
  puff(p: Puff): number {
    const h = this.held
    let k = this.count
    if (k >= this.limit) {
      let least = Infinity
      for (let i = 0; i < 24; i++) {
        const at = Math.floor(this.random() * this.count), left = h.life[at] - h.age[at] + h.after[at]
        if (left < least) { least = left; k = at }
      }
      if (least > p.life) return -1
    } else this.count++
    h.age[k] = 0; h.after[k] = p.after ?? 0; h.life[k] = p.life
    h.x[k] = p.x; h.y[k] = p.y; h.z[k] = p.z
    h.vx[k] = p.vx ?? 0; h.vy[k] = p.vy ?? 0; h.vz[k] = p.vz ?? 0
    h.drag[k] = p.drag ?? 1.5; h.lift[k] = p.lift ?? 0; h.cool[k] = p.cool ?? 0.5; h.sway[k] = p.sway ?? 0
    h.wide[k] = p.wide; h.grown[k] = p.grown ?? p.wide; h.swell[k] = p.swell ?? 0.5; h.creep[k] = p.creep ?? 0
    h.sheet[k] = p.kind === 'spark' ? SPARK : p.kind === 'glare' ? GLARE : sheet_of(p.sheet ?? (this.random() < 0.5 ? 'billow' : 'cloud'))
    h.from[k] = p.from ?? (p.sheet ? 0 : ROLLED); h.to[k] = p.to ?? 1; h.over[k] = p.over ?? p.life; h.round[k] = p.round ? 1 : 0
    h.ax[k] = p.axis?.x ?? 0; h.ay[k] = p.axis?.y ?? 0; h.az[k] = p.axis?.z ?? 0
    h.turn[k] = this.random() * 2 * Math.PI; h.spin[k] = this.spread(0.12)
    const [r, g, b] = p.tint ?? GREY
    h.r[k] = r; h.g[k] = g; h.b[k] = b; h.hides[k] = p.hides ?? 1; h.rise[k] = p.rise ?? 0; h.tail[k] = p.tail ?? 0.5
    h.heat[k] = p.heat ?? 0; h.shutter[k] = p.shutter ?? 0.03; h.least[k] = p.least ?? 0; h.seed[k] = this.random() * 100
    return k
  }

  // flash lights what is about a burst, going as it goes.
  flash(x: number, y: number, z: number, reach: number, strong: number, life: number, white = 0, after = 0, moving: Way = { x: 0, y: 0, z: 0 }): void {
    this.flashes.push({ x, y, z, reach, strong, white, life, after, age: 0, vx: moving.x, vy: moving.y, vz: moving.z })
  }

  // glare is the light of a burst too bright for the eye to take.
  private glare(x: number, y: number, z: number, wide: number, strong: number, life: number, tint: readonly [number, number, number], after = 0, moving?: Way): void {
    this.puff({ kind: 'glare', least: 0.007 * Math.min(strong, 4), x, y, z, vx: moving?.x, vy: moving?.y, vz: moving?.z, wide, grown: wide * 0.6, swell: life, life, after, tint, heat: strong, drag: 1, tail: 1 })
  }

  private sparks(x: number, y: number, z: number, many: number, slow: number, fast: number, size: number, life: number, moving: Way, heat = 1.6): void {
    for (let i = 0; i < many; i++) {
      const up = this.spread(), turn = this.random() * 2 * Math.PI, flat = Math.sqrt(1 - up * up), speed = mix(slow, fast, this.random() ** 2)
      this.puff({ kind: 'spark', x, y, z, vx: moving.x + flat * Math.cos(turn) * speed, vy: moving.y + up * speed, vz: moving.z + flat * Math.sin(turn) * speed, drag: 1.6 + this.random() * 2, lift: -GRAVITY, cool: 0, wide: size * (0.5 + this.random()), life: life * (0.35 + 0.65 * this.random()), heat: heat * (0.7 + 0.5 * this.random()), tail: 0.6, shutter: 0.035 })
    }
  }

  // warhead is a missile's or a shell's: over at once, but for the smoke it leaves.
  warhead(x: number, y: number, z: number, scale = 1, moving: Way = { x: 0, y: 0, z: 0 }): void {
    const slow = Math.sqrt(scale)
    this.glare(x, y, z, 110 * scale, 5, 0.09 * slow, [1, 0.95, 0.85])
    this.glare(x, y, z, 45 * scale, 1.2, 0.3 * slow, [1, 0.6, 0.25], 0.03)
    this.flash(x, y, z, 14 * scale, 24, 0.16 * slow, 1)
    this.sparks(x, y, z, Math.round(70 * Math.min(slow, 2)), 40, 320, 0.22 * slow, 0.9 * slow, moving)
    for (let i = 0; i < 2; i++)
      this.puff({ sheet: 'crack', x: x + this.spread(0.8) * scale, y: y + this.spread(0.8) * scale, z: z + this.spread(0.8) * scale, vx: moving.x, vy: moving.y, vz: moving.z, drag: 2.2, wide: (i ? 15 : 20) * scale, grown: (i ? 19 : 25) * scale, swell: 0.5 * slow, creep: 1.1 * scale, life: (i ? 7 : 5) * slow, over: 2.6 * slow, tint: GREY, heat: 1.3, sway: 0.4, tail: 0.75 })
    for (let i = 0; i < 9; i++) {
      const turn = this.random() * 6.28, up = this.spread(), out = (2 + 7 * this.random()) * scale
      this.puff({ after: 0.12 * slow, x, y, z, vx: moving.x + Math.cos(turn) * out * 3, vy: moving.y + up * out * 3, vz: moving.z + Math.sin(turn) * out * 3, drag: 3, wide: 6 * scale, grown: (12 + 8 * this.random()) * scale, swell: 0.7 * slow, creep: 0.9 * scale, life: (8 + 9 * this.random()) * slow, tint: GREY, hides: 0.35 + 0.35 * this.random(), sway: 0.7, rise: 0.15, tail: 0.85 })
    }
  }

  // fuel is a tank of it going up, or an aircraft: the ball rolls on the way
  // the aircraft was going, rises, and closes over in its own smoke.
  fuel(x: number, y: number, z: number, scale = 1, moving: Way = { x: 0, y: 0, z: 0 }, pieces = 3 + Math.floor(3 * this.random())): void {
    const slow = Math.sqrt(scale), up = { x: 0, y: 1, z: 0 }
    this.glare(x, y, z, 150 * scale, 4, 0.14 * slow, [1, 0.85, 0.6], 0, moving)
    this.glare(x, y, z, 95 * scale, 0.7, 2.0 * slow, [1, 0.42, 0.12], 0.05, moving)
    this.flash(x, y, z, 26 * scale, 16, 0.25 * slow, 1, 0, moving)
    this.flash(x, y + 4 * scale, z, 34 * scale, 7, 2.4 * slow, 0, 0.05, moving)
    this.sparks(x, y, z, Math.round(60 * Math.min(slow, 2)), 20, 190, 0.3 * slow, 1.6 * slow, moving, 1.3)
    for (let i = 0; i < 3; i++) {
      const late = i * 0.09 * slow, off = i ? 5 * scale : 0
      this.puff({ sheet: i % 2 ? 'blaze' : 'fuel', after: late, x: x + this.spread(off), y: y + this.spread(off * 0.6), z: z + this.spread(off), vx: moving.x * (1 - 0.18 * i), vy: moving.y * (1 - 0.18 * i), vz: moving.z * (1 - 0.18 * i), drag: 1.5, lift: 3.2, cool: 0.5, wide: [40, 32, 28][i] * scale, grown: [46, 38, 33][i] * scale, swell: 1.2 * slow, creep: 0.9 * scale, axis: up, life: (6.5 + i) * slow, over: 5.2 * slow, tint: SOOT, heat: 1.25 - 0.1 * i, sway: 0.5, tail: 0.5 })
    }
    for (let i = 0; i < 18; i++) { // its smoke, where the ball has rolled to by then
      const turn = this.random() * 6.28, out = 13 * scale * Math.sqrt(this.random()), k = 0.5 + 0.5 * this.random(), after = (0.7 + 0.9 * this.random()) * slow, on = (1 - Math.exp(-1.5 * after)) / 1.5
      this.puff({ after, x: x + moving.x * on + Math.cos(turn) * out, y: y + moving.y * on + (4 + 11 * this.random()) * scale, z: z + moving.z * on + Math.sin(turn) * out, vx: moving.x * 0.3 * k, vy: moving.y * 0.2 + 5 * scale, vz: moving.z * 0.3 * k, drag: 0.9, lift: 1.4, cool: 0.35, wide: (12 + 6 * this.random()) * scale, grown: (22 + 18 * this.random()) * scale, swell: 3.5 * slow, creep: 0.9 * scale, life: (20 + 26 * this.random()) * slow, tint: SOOT, hides: 0.55 + 0.3 * this.random(), sway: 0.8, rise: 0.7 * slow, tail: 0.8 })
    }
    for (let i = 0; i < pieces; i++) this.piece(x, y, z, moving, (10 + 48 * this.random() ** 1.5) * slow, (0.3 + 0.8 * this.random() ** 2) * slow)
  }

  // piece flings one burning thing out.
  piece(x: number, y: number, z: number, moving: Way, speed: number, size: number): void {
    const up = this.spread(), turn = this.random() * 6.28, flat = Math.sqrt(1 - up * up)
    this.pieces.push({ x, y, z, vx: moving.x + flat * Math.cos(turn) * speed, vy: moving.y + up * speed * 0.7 + 4, vz: moving.z + flat * Math.sin(turn) * speed, age: 0, life: 3.5 + 7 * this.random(), drag: 0.12 + 0.25 * this.random(), size, due: 0 })
  }

  // earth is a burst on the land, its column standing to a height.
  earth(x: number, y: number, z: number, top: number, scale = 1): void {
    const slow = Math.sqrt(scale), up = { x: 0, y: 1, z: 0 }
    this.glare(x, y + 2 * scale, z, 130 * scale, 5, 0.1 * slow, [1, 0.92, 0.78])
    this.glare(x, y + 2 * scale, z, 60 * scale, 1, 0.35 * slow, [1, 0.5, 0.18], 0.04)
    this.flash(x, y + 3 * scale, z, 24 * scale, 26, 0.22 * slow, 1)
    this.sparks(x, y + scale, z, Math.round(50 * Math.min(slow, 2)), 30, 220, 0.25 * slow, 1.1 * slow, { x: 0, y: 25, z: 0 })
    this.puff({ sheet: 'crack', x, y: y + 2.5 * scale, z, wide: 20 * scale, grown: 25 * scale, swell: 0.4, drag: 2, life: 1.6 * slow, over: 2.6 * slow, tint: EARTH, heat: 1.6, tail: 0.8 })
    // The simulated burst reaches nine tenths of its picture's height, the drops thrown out of it seven.
    for (let i = 0; i < 2; i++) {
      this.puff({ sheet: 'earth', x, y, z, wide: (top / 0.9 / SHEETS.earth.tall) * (i ? 0.8 : 1), creep: 0.5 * scale, axis: up, drag: 0.6, life: (11 + 5 * i) * slow, over: 4.5 * slow, tint: EARTH, heat: 1.2, rise: 0, tail: 0.8, sway: 0.15 })
      this.puff({ sheet: 'spout', x: x + this.spread(1.5) * scale, y, z: z + this.spread(1.5) * scale, wide: (top * (i ? 1.05 : 1.35)) / 0.7 / SHEETS.spout.tall, axis: up, drag: 0, life: Math.sqrt(top / 60) * 7, tint: [EARTH[0] * 0.55, EARTH[1] * 0.55, EARTH[2] * 0.55], tail: 0.3 })
    }
    this.skirt(x, y, z, scale, 1, EARTH, (14 + 8 * this.random()) * slow)
    for (let i = 0; i < 7; i++) {
      const h = (i + this.random()) / 7
      this.puff({ after: (0.8 + this.random()) * slow, x: x + this.spread(5) * scale, y: y + top * (0.12 + 0.56 * h), z: z + this.spread(5) * scale, vy: 1.5, drag: 0.8, wide: 9 * scale, grown: (16 + 8 * h) * scale, swell: 4 * slow, creep: 0.9 * scale, life: (18 + 16 * this.random()) * slow, tint: EARTH, hides: 0.8, rise: 1.2, tail: 0.9, sway: 0.6 })
    }
  }

  // spout is a burst in the sea: the water it throws up stands to a height,
  // falls back in and leaves its mist on the wind.
  spout(x: number, y: number, z: number, top: number, scale = 1): void {
    const slow = Math.sqrt(scale), up = { x: 0, y: 1, z: 0 }, falls = Math.sqrt(top / 60) * 8
    this.glare(x, y + scale, z, 70 * scale, 2.5, 0.07 * slow, [1, 0.97, 0.9])
    this.flash(x, y + 2 * scale, z, 16 * scale, 14, 0.12 * slow, 1)
    for (let i = 0; i < 3; i++)
      this.puff({ sheet: 'spout', after: i * 0.05 * slow, x: x + this.spread(i * 1.2) * scale, y: y - 0.3 * scale, z: z + this.spread(i * 1.2) * scale, wide: (top * [1, 0.8, 0.55][i]) / 0.7 / SHEETS.spout.tall * [1, 1.15, 1.5][i], axis: up, drag: 0, life: falls * [1, 0.95, 0.85][i], tint: SPRAY, tail: 0.3 })
    this.skirt(x, y, z, scale, 1, SPRAY, 6 * slow, 34, 0.4)
    for (let i = 0; i < 9; i++) { // the water heaped about its foot
      const turn = i * 2.4, out = 5 * scale * Math.sqrt(i / 9)
      this.puff({ after: 0.05 * i * slow, x: x + Math.cos(turn) * out, y: y + 1.5 * scale, z: z + Math.sin(turn) * out, drag: 0, wide: 6 * scale, grown: (13 + 5 * this.random()) * scale, swell: 0.8 * slow, creep: 0.8 * scale, life: falls * (0.7 + 0.5 * this.random()), tint: SPRAY, hides: 0.6, rise: 0.1, tail: 0.8, sway: 0.3 })
    }
    for (let i = 0; i < 9; i++) {
      const h = this.random()
      this.puff({ after: falls * (0.3 + 0.3 * this.random()), x: x + this.spread(4) * scale, y: y + top * (0.1 + 0.6 * h), z: z + this.spread(4) * scale, vy: -2.5, drag: 0.4, wide: 8 * scale, grown: 17 * scale, swell: 2.5 * slow, creep: 1.1 * scale, life: (6 + 6 * this.random()) * slow, tint: SPRAY, hides: 0.5, rise: 0.8, tail: 0.9, sway: 0.5 })
    }
  }

  // splash is what a thing falling into the sea throws up, top metres high: a spout with no fire in it.
  splash(x: number, y: number, z: number, top: number): void {
    const up = { x: 0, y: 1, z: 0 }, falls = Math.sqrt(top / 60) * 8
    for (let i = 0; i < 2; i++)
      this.puff({ sheet: 'spout', after: i * 0.06, x: x + this.spread(0.04) * top, y: y - 0.02 * top, z: z + this.spread(0.04) * top, wide: (top * [0.8, 0.5][i]) / 0.7 / SHEETS.spout.tall * [1, 1.4][i], axis: up, drag: 0, life: falls * [1, 0.85][i], tint: SPRAY, tail: 0.35 })
    this.skirt(x, y, z, top / 26, 1, SPRAY, 0.9 * falls, 7)
  }

  // skirt is the dust or spray a blast drives out along the ground or the sea:
  // a low cloud over all of the ground it has crossed, thickest at its edge.
  skirt(x: number, y: number, z: number, scale: number, share: number, tint: readonly [number, number, number], life: number, many = 28, hides = 0.6): void {
    const n = Math.round(many * share), drag = 2.6
    for (let i = 0; i < n; i++) {
      const turn = i * 2.4 + this.spread(0.5), far = Math.sqrt((i + 0.5) / n), out = (3 + 15 * far * (0.85 + 0.3 * this.random())) * scale * share, wide = (0.75 + 0.5 * this.random()) * scale
      this.puff({ x, y: y + 1.2 * scale, z, vx: Math.cos(turn) * out * drag, vy: 1 + 2 * this.random(), vz: Math.sin(turn) * out * drag, drag, wide: 7 * wide, grown: (18 - 4 * far) * wide, swell: 0.5 * Math.sqrt(scale), creep: 0.8 * scale, life: life * (0.5 + 0.5 * this.random()), tint, hides: hides * (0.6 + 0.4 * this.random()), rise: 0.08, tail: 0.92, sway: 0.4 })
    }
  }

  // trail is a fire carried through the air: its flames stream back along the
  // way it came, and its smoke hangs where it left it. owing is how far it had
  // gone since its last puff, or anything where nothing kept count; it answers
  // what that is now. slows is how much of its speed what it burns on loses each
  // second, so that its flames neither run ahead of it nor fall behind.
  trail(x: number, y: number, z: number, moving: Way, size: number, dt: number, air: Way = { x: 0, y: 0, z: 0 }, owing = -1, flame = 1, soot: readonly [number, number, number] = SOOT, slows?: number, smokes = 1): number {
    const vx = moving.x - air.x, vy = moving.y - air.y, vz = moving.z - air.z, speed = Math.hypot(vx, vy, vz)
    const gap = Math.max(0.75 * size, speed * 0.008), back = speed > 1 ? { x: -vx / speed, y: -vy / speed + 0.02, z: -vz / speed } : { x: 0, y: 1, z: 0 }
    let gone = (owing < 0 ? this.random() * gap : owing) + speed * dt
    this.burning.push({ x, y, z, reach: 6 * size, strong: 2.6 * flame * (0.75 + 0.25 * this.random()), white: 0, steady: true })
    while (gone >= gap) {
      gone -= gap
      if (smokes <= 0) continue
      const s = speed > 0.01 ? (gone + this.random() * 0.6 * gap) / speed : 0, px = x - moving.x * s, py = y - moving.y * s, pz = z - moving.z * s, k = 0.7 + 0.6 * this.random()
      this.puff({ x: px + this.spread(0.5) * size, y: py + this.spread(0.5) * size, z: pz + this.spread(0.5) * size, vx: air.x + vx * 0.12, vy: air.y + vy * 0.12 + 0.6, vz: air.z + vz * 0.12, drag: 2.5, lift: 0.5, cool: 0.4, wide: Math.max(2.4 * size, 2.6 * gap) * k, grown: Math.max(8.5 * size, 3.4 * gap) * k, swell: 0.7, creep: 0.8 * Math.sqrt(size), life: (3 + 9 * this.random()) * Math.sqrt(size), tint: soot, hides: (0.4 + 0.35 * this.random()) * smokes, rise: 0.08, tail: 0.95, sway: 1.1 })
    }
    if (flame > 0.01 && this.random() < dt * 24) {
      const long = size * (2.4 + 1.4 * this.random()) * flame
      const lead = this.stepping ? 0 : dt // the step still to come carries it on by as much
      this.puff({ sheet: 'flame', x: x - moving.x * lead, y: y - moving.y * lead, z: z - moving.z * lead, vx: moving.x, vy: moving.y, vz: moving.z, drag: slows ?? (speed > 60 ? 0.35 : 0.1), wide: long * 1.1, grown: long * 1.25, swell: 0.2, axis: back, from: this.random() * 0.6, to: 1, over: 4.5, round: true, life: 0.16 + 0.1 * this.random(), tint: soot, heat: 0.8, rise: 0.03, tail: 0.5 })
    }
    return gone
  }

  // stand is a fire that burns where it is, for a stretch of time: strong is
  // its size across, and its smoke goes up and off on the wind.
  stand(x: number, y: number, z: number, size: number, dt: number, air: Way, flame = 1, soot: readonly [number, number, number] = SOOT): void {
    this.burning.push({ x, y: y + size, z, reach: 5 * size, strong: 2.6 * flame * (0.7 + 0.3 * this.random()), white: 0, steady: true })
    if (flame > 0.01 && this.random() < dt * 9) {
      const lean = { x: air.x * 0.035, y: 1, z: air.z * 0.035 }, k = 0.75 + 0.5 * this.random()
      this.puff({ sheet: 'flame', x: x + this.spread(0.28) * size, y: y - 0.05 * size, z: z + this.spread(0.28) * size, wide: 3 * size * k * flame, axis: lean, drag: 0, from: this.random() * 0.9, to: 1, over: 6, round: true, life: 0.7 + 0.5 * this.random(), tint: soot, heat: 0.85, rise: 0.15, tail: 0.35 })
    }
    if (this.random() < dt * 3.2) {
      const k = 0.8 + 0.4 * this.random()
      this.puff({ x: x + this.spread(0.3) * size, y: y + (0.5 + 0.9 * flame) * size, z: z + this.spread(0.3) * size, vx: air.x * 0.3, vy: 3 + 1.6 * Math.sqrt(size), vz: air.z * 0.3, drag: 0.5, lift: 2.6, cool: 0.12, wide: 1.1 * size * k, grown: 3.6 * size * k, swell: 6, creep: 0.35 * Math.sqrt(size), life: 26 + 22 * this.random(), tint: soot, hides: 0.95, rise: 0.35, tail: 0.8, sway: 0.8 })
    }
  }

  // flare is a decoy flare as it falls: one light too fierce to look at. left is
  // how much of it has still to burn: it takes half a second to come to its full
  // heat, well clear of the jet by then. Its smoke is a trail (trail.ts).
  flare(x: number, y: number, z: number, left: number): void {
    const strong = Math.min(1, 6 * left) * (0.85 + 0.3 * this.random()), caught = Math.min(1, 8 * (1 - left))
    this.burning.push({ x, y, z, reach: 26, strong: 7 * strong * Math.max(0.04, caught * caught), white: 1, steady: true, share: 0.07 })
    this.stars.push({ x, y, z, wide: 7, least: 0.013, strong: 2.6 * strong * (0.4 + 0.6 * caught), tint: [1, 0.93, 0.84] })
  }

  // motor is a rocket motor burning at a round's tail, for the next picture
  // alone: a flame as long as it is told, and a glare over it that shows the
  // round for miles.
  motor(x: number, y: number, z: number, back: Way, size = 1, strong = 1): void {
    const flick = 0.85 + 0.3 * this.random()
    this.brief.push({ x, y, z, wide: MOTOR_GLARE * size, least: 0.005 * Math.sqrt(size), strong: 1.7 * flick * strong, tint: [1, 0.84, 0.6], back: { x: back.x * flick, y: back.y * flick, z: back.z * flick }, thick: 0.34 * size })
  }

  // glow lights what stands about a place until the next step; star is a light
  // seen itself until then, and flash one drawn in the next picture alone.
  glow(x: number, y: number, z: number, reach: number, strong: number, white = 1): void {
    if (this.burning.length < 64) this.burning.push({ x, y, z, reach, strong, white, steady: true }) // taken at each step, which a held game does not make
  }
  star(x: number, y: number, z: number, glare: Glare): void {
    this.stars.push({ x, y, z, ...glare })
  }
  once(x: number, y: number, z: number, glare: Glare): void {
    this.brief.push({ x, y, z, ...glare })
  }

  // launch is a missile's smoke where it leaves a ship: thrown up out of a cell
  // to roll away over her deck, or back out of a tube's open end.
  launch(x: number, y: number, z: number, way: Way, cell: boolean, air: Way): void {
    const speed = cell ? 7 + 17 * this.random() : -(12 + 20 * this.random()), wide = cell ? 11 : 5, k = 0.7 + 0.6 * this.random()
    this.puff({ x: x + this.spread(0.7), y: y + 0.6 + this.random(), z: z + this.spread(0.7), vx: way.x * speed + this.spread(wide), vy: way.y * speed + this.spread(wide * 0.4), vz: way.z * speed + this.spread(wide), drag: 1.3, wide: (cell ? 2.6 : 1.6) * k, grown: (cell ? 15 : 8) * k, swell: 2.2, creep: cell ? 0.7 : 0.5, life: (cell ? 9 : 5) + 9 * this.random(), tint: WHITE, hides: 0.85, lift: 0.5, rise: 0.05, tail: 0.85, sway: 0.5 + 0.02 * Math.hypot(air.x, air.z) })
  }

  // lights is the cloud a round's motor leaves where it lights: thin, and drawn
  // out along its way from a little behind it until its trail takes over. For a
  // missile it is a metre across and swells to three; size is a smaller one's
  // share of that, though its smoke lasts nearly as long.
  lights(x: number, y: number, z: number, moving: Way, air: Way, size = 1): void {
    const speed = Math.hypot(moving.x, moving.y, moving.z) || 1, way = { x: moving.x / speed, y: moving.y / speed, z: moving.z / speed }
    for (let i = 0; i < 10; i++) {
      const on = (i * 0.8 - 1.5 + 0.3 * this.random()) * size, k = (0.75 + 0.5 * this.random()) * size, out = 2.5 * size, slip = 0.03 * speed * this.random()
      this.puff({ x: x + way.x * on, y: y + way.y * on, z: z + way.z * on, vx: air.x + way.x * slip + this.spread(out), vy: air.y + way.y * slip + this.spread(out), vz: air.z + way.z * slip + this.spread(out), drag: 2, lift: 0.4, wide: 1.3 * k, grown: 3 * k, swell: 0.5, creep: 0.6 * size, life: (1.3 + 1.2 * this.random()) * Math.sqrt(size), tint: WHITE, hides: 0.3, rise: 0.03, tail: 0.95, sway: 0.5 })
    }
  }

  // struck is a cannon shell bursting on a skin: a wink of cloud a metre or two
  // across, and two thin wisps left behind.
  struck(x: number, y: number, z: number, moving: Way): void {
    for (let i = 0; i < 3; i++)
      this.puff({ x: x + this.spread(0.5), y: y + this.spread(0.5), z: z + this.spread(0.5), vx: moving.x * 0.9 + this.spread(2.5), vy: moving.y * 0.9 + this.spread(2.5), vz: moving.z * 0.9 + this.spread(2.5), drag: 2.5, wide: i ? 0.4 : 0.8, grown: i ? 1.6 : 2, swell: i ? 0.5 : 0.15, creep: 0.4, life: i ? 0.6 + 0.5 * this.random() : 0.3, tint: i ? [0.6, 0.59, 0.56] : WHITE, hides: i ? 0.22 : 0.5, rise: 0.02, tail: 0.95, sway: 0.8 })
  }

  // chaff is a bundle of foil bursting open: a cloud of glints that spreads,
  // turns over in the light and is lost, next to nothing from far off. Only a
  // ship's round, larger than a jet's bundle, bursts with a puff of smoke.
  chaff(x: number, y: number, z: number, moving: Way, size = 1, age = 0): void {
    if (this.foil.length >= 24) this.foil.shift()
    this.foil.push({ x, y, z, vx: moving.x, vy: moving.y, vz: moving.z, size, age, life: 3.2 + 3 * size, seed: Math.floor(1e6 * this.random()) })
    for (let i = 0; size > 1 && i < 6; i++)
      this.puff({ x, y, z, vx: moving.x + this.spread(26), vy: moving.y + this.spread(26), vz: moving.z + this.spread(26), drag: 4, wide: 1.2 * size, grown: 9 * size, swell: 0.7, creep: 0.8, life: 2.4 + size, tint: [0.72, 0.72, 0.74], hides: 0.11, rise: 0.1, tail: 0.95 })
  }

  // step moves everything on. level answers where the sea or the ground lies.
  step(dt: number, air: Way, level: (x: number, z: number) => number): void {
    const h = this.held
    this.stars.splice(0, this.stale); this.stale = this.stars.length
    for (const f of this.foil) {   // it stops in the air almost at once, and sinks
      const k = Math.exp(-4 * dt)
      f.vx = air.x + (f.vx - air.x) * k; f.vy = air.y - 0.5 + (f.vy - air.y + 0.5) * k; f.vz = air.z + (f.vz - air.z) * k
      f.x += f.vx * dt; f.y += f.vy * dt; f.z += f.vz * dt; f.age += dt
    }
    while (this.foil.length && this.foil[0].age > this.foil[0].life) this.foil.shift()
    for (let k = 0; k < this.count; k++) {
      if (h.after[k] > 0) { h.after[k] -= dt; if (h.after[k] > 0) continue; h.after[k] = 0 }
      const age = (h.age[k] += dt)
      if (age >= h.life[k]) { this.drop(k--); continue }
      const keep = Math.exp(-h.drag[k] * dt), hot = h.lift[k] * Math.exp(-h.cool[k] * age), sway = h.sway[k], q = h.seed[k]
      h.vx[k] = air.x + (h.vx[k] - air.x) * keep + (sway ? sway * Math.sin(q + age * 0.7) * dt : 0)
      h.vy[k] = air.y + (h.vy[k] - air.y) * keep + (hot + (sway ? 0.5 * sway * Math.sin(q * 1.7 + age * 0.9) : 0)) * dt
      h.vz[k] = air.z + (h.vz[k] - air.z) * keep + (sway ? sway * Math.cos(q * 0.71 + age * 0.55) * dt : 0)
      if (h.drag[k] === 0) continue   // it stands
      h.x[k] += h.vx[k] * dt; h.y[k] += h.vy[k] * dt; h.z[k] += h.vz[k] * dt
      if (h.sheet[k] === SPARK && h.y[k] < level(h.x[k], h.z[k])) this.drop(k--)
    }
    for (let i = this.flashes.length - 1; i >= 0; i--) {
      const f = this.flashes[i]
      if (f.after > 0) { f.after -= dt; continue }
      f.age += dt
      if (f.age >= f.life) { this.flashes.splice(i, 1); continue }
      const slow = Math.exp(-1.5 * f.age); f.x += f.vx * slow * dt; f.y += f.vy * slow * dt; f.z += f.vz * slow * dt
    }
    this.stepping = true
    for (let i = this.pieces.length - 1; i >= 0; i--) {
      const p = this.pieces[i], speed = Math.hypot(p.vx - air.x, p.vy - air.y, p.vz - air.z), keep = 1 / (1 + p.drag * 0.02 * speed * dt)
      p.age += dt
      p.vx = air.x + (p.vx - air.x) * keep; p.vy = air.y + (p.vy - air.y) * keep - GRAVITY * dt; p.vz = air.z + (p.vz - air.z) * keep
      p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt
      const left = 1 - p.age / p.life, landed = p.y < level(p.x, p.z)
      if (left <= 0 || landed) { this.pieces.splice(i, 1); continue }
      p.due = this.trail(p.x, p.y, p.z, { x: p.vx, y: p.vy, z: p.vz }, p.size * (0.55 + 0.45 * left), dt, air, p.due, Math.min(1, 2.5 * left), SOOT, undefined, this.thread ? 0 : 1)
      this.thread?.(p)
    }
    this.stepping = false
    this.shine()
  }

  private drop(k: number): void {
    const last = --this.count
    if (k !== last) for (const f of FIELDS) this.held[f][k] = this.held[f][last]
  }

  private shine(): void {
    this.glows.length = 0
    for (const f of this.flashes) if (f.after <= 0) {
      const left = 1 - f.age / f.life
      this.glows.push({ x: f.x, y: f.y, z: f.z, reach: f.reach, white: f.white, strong: f.strong * left * left })
    }
    this.glows.push(...this.burning.splice(0))
    const power = (g: Glow): number => g.strong * g.reach * g.reach * (g.share ?? 1)
    this.beacon = this.glows.reduce<Glow | undefined>((most, g) => (most && power(most) >= power(g) ? most : g), undefined)
    this.glows.sort((a, b) => b.strong * b.reach - a.strong * a.reach)
    if (this.glows.length > 8) this.glows.length = 8
  }

  // lit is the light the bursts and fires cast on a place: which way the
  // strongest there lies, as strong as it is, and whether it is white.
  lit(x: number, y: number, z: number, out: [number, number, number, number]): void {
    let best = 0.02
    out[0] = out[1] = out[2] = out[3] = 0
    for (const g of this.glows) {
      const dx = g.x - x, dy = g.y - y, dz = g.z - z, far = Math.sqrt(dx * dx + dy * dy + dz * dz), here = g.strong / (1 + (3 * far * far) / (g.reach * g.reach))
      if (here <= best) continue
      best = here
      const soft = here / Math.max(far, 0.25 * g.reach)
      out[0] = dx * soft; out[1] = dy * soft; out[2] = dz * soft; out[3] = g.white
    }
  }

  // draw hands every puff in the air to be drawn. dim is how much daylight there is at a height.
  draw(to: Billows, dim: (y: number) => number = () => 1): void {
    const h = this.held, lamp: [number, number, number, number] = [0, 0, 0, 0]
    if (this.day > 0.02) for (const f of this.foil) {
      const reach = f.size * 11 * (1 - Math.exp(-1.6 * f.age)) + 0.7 * f.age, left = Math.min(1, 3 * (1 - f.age / f.life)), lit = this.day * dim(f.y)
      for (let i = 0; i < GLINTS * Math.min(2, f.size); i++) {
        const phase = 2 * Math.PI * dice(f.seed, i, 1), shine = Math.max(0, Math.sin(f.age * (9 + 14 * dice(f.seed, i, 2)) + phase)) ** 10   // a strip turning over flashes as it faces the sun
        if (shine < 0.04) continue
        const own = 0.3 + 0.7 * dice(f.seed, i, 3) ** 2, turn = 2 * Math.PI * dice(f.seed, i, 4), up = 2 * dice(f.seed, i, 5) - 1, level = Math.sqrt(1 - up * up), out = reach * Math.sqrt(dice(f.seed, i, 6)), sinks = dice(f.seed, i, 7)
        to.glare(f.x + Math.cos(turn) * level * out, f.y + up * out * 0.8 - 0.3 * f.age * f.age * sinks, f.z + Math.sin(turn) * level * out, (0.14 + 0.2 * own) * Math.sqrt(f.size), 1, 1, 1, 6 * own * shine * left * lit, 0.0004 + 0.0004 * own, true)   // a ship's strips are the larger
      }
    }
    for (const s of [...this.stars, ...this.brief.splice(0)]) {
      if (s.back) to.streak(s.x, s.y, s.z, s.thick ?? 0.3, -s.back.x, -s.back.y, -s.back.z, 14, 9.5, 5, 1)
      to.glare(s.x, s.y, s.z, s.wide, s.tint[0], s.tint[1], s.tint[2], s.strong, s.least)
    }
    for (let k = 0; k < this.count; k++) {
      if (h.after[k] > 0) continue
      const age = h.age[k], through = age / h.life[k], x = h.x[k], y = h.y[k], z = h.z[k], sheet = h.sheet[k]
      const wide = h.wide[k] + (h.grown[k] - h.wide[k]) * (1 - Math.exp(-age / h.swell[k])) + h.creep[k] * age
      const here = Math.min(1, h.rise[k] > 0 ? age / h.rise[k] : 1) * clamp((1 - through) / h.tail[k], 0, 1)
      if (sheet === GLARE) { to.glare(x, y, z, wide * (1 + this.night), h.r[k], h.g[k], h.b[k], h.heat[k] * here * here * (1 + this.night), h.least[k]); continue }
      if (sheet === SPARK) { const s = h.shutter[k]; to.spark(x, y, z, wide, h.vx[k] * s, h.vy[k] * s, h.vz[k] * s, h.heat[k] * (1 - 0.55 * through), here); continue }
      const own = SHEETS_BY[sheet], part = age / h.over[k]
      const frame = h.round[k] ? around(own.frames, h.from[k] + part) : played(own, mix(h.from[k], h.to[k], Math.min(part, 1)))
      const day = dim(y); this.lit(x, y, z, lamp)
      to.add(x, y, z, wide, sheet, frame, h.turn[k] + h.spin[k] * age, h.r[k] * day, h.g[k] * day, h.b[k] * day, h.hides[k] * here, h.heat[k], lamp[0], lamp[1], lamp[2], lamp[3], h.ax[k], h.ay[k], h.az[k], h.seed[k])
    }
  }

  // carry hands every place and way to be moved, as the engine's frame is.
  carry(moved: (p: Way) => void, turned: (p: Way) => void): void {
    const h = this.held, p = { x: 0, y: 0, z: 0 }
    const through = (x: Float32Array, y: Float32Array, z: Float32Array, act: (p: Way) => void) => {
      for (let k = 0; k < this.count; k++) { p.x = x[k]; p.y = y[k]; p.z = z[k]; act(p); x[k] = p.x; y[k] = p.y; z[k] = p.z }
    }
    through(h.x, h.y, h.z, moved); through(h.vx, h.vy, h.vz, turned); through(h.ax, h.ay, h.az, turned)
    for (const o of [...this.stars, ...this.burning, ...this.foil]) moved(o)
    for (const o of this.foil) { const v = { x: o.vx, y: o.vy, z: o.vz }; turned(v); o.vx = v.x; o.vy = v.y; o.vz = v.z }
    for (const o of this.stars) if (o.back) turned(o.back)
    for (const o of [...this.pieces, ...this.flashes]) {
      moved(o); const v = { x: o.vx, y: o.vy, z: o.vz }; turned(v); o.vx = v.x; o.vy = v.y; o.vz = v.z
    }
  }

  clear(): void {
    this.count = 0; this.pieces.length = 0; this.flashes.length = 0; this.burning.length = 0; this.stars.length = 0; this.brief.length = 0; this.foil.length = 0; this.stale = 0; this.glows.length = 0
  }
}

const SHEETS_BY = Object.values(SHEETS)

// around is the frame of a sheet that goes round, its last running on into its
// first (tools/fire has them meet).
export const around = (frames: number, part: number): number => (Math.abs(part) % 1) * frames
