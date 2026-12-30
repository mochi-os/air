// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a ship's damage looks like (claude/plans/air-defences.md, Damage), from her
// condition (condition.ts) and the regions of her file: the soot and the torn plate
// her materials wear, read from a coarse picture of her in three dimensions; the
// holes in her decks; and the smoke and flame of what burns in her. All of it follows
// from her condition and the time, so every player, and a replay, sees the same.
// In her own frame: x to the bow, y up from the water at rest, z to starboard, metres.
import { ALIGHT, type Blaze, type Harm } from './condition'

export interface Region {
  name: string
  prisms: { outline: [number, number][]; bottom: number; top: number }[]
  holds: string[]
}

type Point = [number, number, number]

// inside is whether a place in plan lies within an outline
export function inside(outline: readonly (readonly number[])[], x: number, z: number): boolean {
  let within = false
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const [ax, az] = outline[i]
    const [bx, bz] = outline[j]
    if (az > z !== bz > z && x < ax + ((bx - ax) * (z - az)) / (bz - az)) within = !within
  }
  return within
}

// Grid is which region each cell of a box round her belongs to, -1 for none
export interface Grid {
  low: Point
  size: Point
  counts: Point
  cells: Int16Array
  regions: number
}

export const CELL = 2.5 // m: a cell's side, or a little more

const volume = (r: Region) =>
  r.prisms.reduce((sum, p) => {
    let area = 0
    p.outline.forEach(([x, z], i) => {
      const [a, b] = p.outline[(i + 1) % p.outline.length]
      area += x * b - a * z
    })
    return sum + (Math.abs(area) / 2) * (p.top - p.bottom)
  }, 0)

// grid lays her regions out in cells, once a ship. A small region - a radar, a
// mast's head - takes every cell it touches from the larger one round it, and each
// runs two cells past itself, so that what stands on her skin still lies in it
export function grid(regions: readonly Region[]): Grid | null {
  const corners = regions.flatMap((r) => r.prisms.flatMap((p) => p.outline.flatMap(([x, z]): Point[] => [[x, p.bottom, z], [x, p.top, z]])))
  if (!corners.length) return null
  const low = [0, 1, 2].map((i) => corners.reduce((m, c) => Math.min(m, c[i]), Infinity) - 2 * CELL) as Point
  const high = [0, 1, 2].map((i) => corners.reduce((m, c) => Math.max(m, c[i]), -Infinity) + 2 * CELL) as Point
  const size = low.map((v, i) => high[i] - v) as Point
  const counts = size.map((v) => Math.max(1, Math.floor(v / CELL))) as Point
  const [nx, ny, nz] = counts
  const step = size.map((v, i) => v / counts[i])
  let cells = new Int16Array(nx * ny * nz).fill(-1)
  const order = regions.map((r, i) => ({ r, i, volume: volume(r) })).sort((a, b) => b.volume - a.volume)
  for (const { r, i, volume: whole } of order)
    for (const p of r.prisms) {
      const small = whole < 40 * CELL ** 3
      const xs = p.outline.map((q) => q[0])
      const zs = p.outline.map((q) => q[1])
      const range = (a: number, b: number, axis: number) => [Math.max(0, Math.floor((a - low[axis]) / step[axis])), Math.min(counts[axis] - 1, Math.floor((b - low[axis]) / step[axis]))]
      const [x0, x1] = range(Math.min(...xs), Math.max(...xs), 0)
      const [y0, y1] = range(p.bottom, p.top, 1)
      const [z0, z1] = range(Math.min(...zs), Math.max(...zs), 2)
      for (let z = z0; z <= z1; z++)
        for (let x = x0; x <= x1; x++) {
          if (!small && !inside(p.outline, low[0] + (x + 0.5) * step[0], low[2] + (z + 0.5) * step[2])) continue
          for (let y = y0; y <= y1; y++) cells[x + nx * (y + ny * z)] = i
        }
    }
  // the narrow end of a large region, a bow's tip, holds no cell's middle: it takes each cell it touches that none has
  for (const { r, i } of order)
    for (const p of r.prisms)
      for (const [k, [ax, az]] of p.outline.entries()) {
        const [bx, bz] = p.outline[(k + 1) % p.outline.length]
        const places = Math.ceil(Math.hypot(bx - ax, bz - az) / (CELL / 4)) + 1
        for (let n = 0; n < places; n++) {
          const x = Math.floor((ax + ((bx - ax) * n) / places - low[0]) / step[0])
          const z = Math.floor((az + ((bz - az) * n) / places - low[2]) / step[2])
          for (let y = Math.floor((p.bottom - low[1]) / step[1]); y <= Math.floor((p.top - low[1]) / step[1]); y++) if (cells[x + nx * (y + ny * z)] < 0) cells[x + nx * (y + ny * z)] = i
        }
      }
  for (let pass = 0; pass < 2; pass++) {
    const next = cells.slice()
    for (let z = 0; z < nz; z++)
      for (let y = 0; y < ny; y++)
        for (let x = 0; x < nx; x++) {
          const at = x + nx * (y + ny * z)
          if (cells[at] >= 0) continue
          // across her and along her before up and down, so that a deck's plate takes the space under it, not the sky's
          const beside = [z > 0 ? at - nx * ny : -1, z < nz - 1 ? at + nx * ny : -1, x > 0 ? at - 1 : -1, x < nx - 1 ? at + 1 : -1, y > 0 ? at - nx : -1, y < ny - 1 ? at + nx : -1]
          const found = beside.find((k) => k >= 0 && cells[k] >= 0)
          if (found !== undefined) next[at] = cells[found]
        }
    cells = next
  }
  return { low, size, counts, cells, regions: regions.length }
}

// stain is the picture her materials read: for each cell how far her plate is burnt
// and torn, and how hot she is there, a byte each. Soot rises from what burns
export function stain(g: Grid, harm: readonly Harm[]): Uint8Array {
  const [nx, ny, nz] = g.counts
  const n = g.cells.length
  let worn = new Float32Array(n)
  let hot = new Float32Array(n)
  for (let i = 0; i < n; i++) {
    const h = harm[g.cells[i]]
    if (!h) continue
    worn[i] = Math.max(h.wreck, Math.min(0.7, h.fire))
    hot[i] = h.fire
  }
  for (let z = 0; z < nz; z++)
    for (let y = 1; y < ny; y++)
      for (let x = 0; x < nx; x++) {
        const at = x + nx * (y + ny * z)
        if (g.cells[at] >= 0) worn[at] = Math.max(worn[at], worn[at - nx] * 0.7)
      }
  for (const [stride, count] of [[1, nx], [nx, ny], [nx * ny, nz]] as const) {
    const soften = (from: Float32Array) =>
      from.map((v, i) => {
        const place = Math.floor(i / stride) % count
        return v * 0.5 + (place > 0 ? from[i - stride] : v) * 0.25 + (place < count - 1 ? from[i + stride] : v) * 0.25
      })
    worn = soften(worn)
    hot = soften(hot)
  }
  const out = new Uint8Array(2 * n)
  for (let i = 0; i < n; i++) {
    out[2 * i] = Math.round(255 * worn[i])
    out[2 * i + 1] = Math.round(255 * hot[i])
  }
  return out
}

// roof is the top of what stands over a place in plan, or null beyond her sides
export function roof(regions: readonly Region[], x: number, z: number): { region: number; top: number } | null {
  let best: { region: number; top: number } | null = null
  regions.forEach((r, region) => {
    for (const p of r.prisms) if ((!best || p.top > best.top) && inside(p.outline, x, z)) best = { region, top: p.top }
  })
  return best
}

// Source is where fire comes out of her: the region that burns, the place, and how
// wide the opening is, metres
export interface Source {
  region: number
  at: Point
  wide: number
}

// vents is where each burning region's smoke comes out: through the holes over it;
// from its top, where that is open to the sky; or, for one with decks whole above it,
// out of her side, high up on it and never under water
export function vents(regions: readonly Region[], harm: readonly Harm[], holes: readonly (readonly number[])[]): Source[] {
  const out: Source[] = []
  regions.forEach((r, region) => {
    const fire = harm[region]?.fire ?? 0
    if (fire < ALIGHT || !r.prisms.length) return
    const over = holes.filter(([x, z]) => r.prisms.some((p) => inside(p.outline, x, z))).slice(-3)
    if (over.length) {
      for (const [x, z, radius] of over) out.push({ region, at: [x, roof(regions, x, z)?.top ?? 0, z], wide: Math.max(1.5, 1.6 * radius) })
      return
    }
    const top = r.prisms.reduce((a, b) => (b.top > a.top ? b : a))
    const xs = top.outline.map((p) => p[0])
    const [aft, fore] = [Math.min(...xs), Math.max(...xs)]
    const places = Math.max(1, Math.min(3, Math.round((fore - aft) / 30)))
    const wide = Math.min(6, Math.max(1, Math.cbrt(volume(r)) / 3))
    for (let k = 0; k < places; k++) {
      const x = aft + ((fore - aft) * (k + 0.5)) / places
      const across = crossings(top.outline, x)
      if (!across) continue
      const middle = (across[0] + across[1]) / 2
      if (roof(regions, x, middle)?.region === region) out.push({ region, at: [x, top.top, middle], wide })
      else if (top.top > 2) out.push({ region, at: [x, Math.max(2, top.top - 1.5), across[(region + k) % 2]], wide: wide * 0.7 })
    }
  })
  return out
}

// crossings is where an outline's sides stand at x: port, then starboard
function crossings(outline: readonly (readonly number[])[], x: number): [number, number] | null {
  let port = Infinity
  let starboard = -Infinity
  outline.forEach(([ax, az], i) => {
    const [bx, bz] = outline[(i + 1) % outline.length]
    if (ax > x === bx > x) return
    const z = az + ((bz - az) * (x - ax)) / (bx - ax)
    port = Math.min(port, z)
    starboard = Math.max(starboard, z)
  })
  return port <= starboard ? [port, starboard] : null
}

// chance is a number from 0 to 1 that goes with two whole numbers, the same every time
export function chance(a: number, b: number): number {
  let h = Math.imul(a ^ 0x9e3779b9, 0x85ebca6b) ^ Math.imul(b + 0x7f4a7c15, 0xc2b2ae35)
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d)
  h = Math.imul(h ^ (h >>> 13), 0x297a2d39)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}

// Puff is one billow of smoke, or one tongue of flame
export interface Puff {
  x: number
  y: number
  z: number
  wide: number // across, m
  shade: number // how light the smoke is, 0 soot to 1 white
  glow: number // how far the fire under it lights it, or how hot a flame is, 0 to 1
  alpha: number
  spin: number
  seed: number // its own, 0 to 1, the same as long as it lasts
  gone: number // how much of its time is over, 0 to 1
  wind?: { x: number; z: number } // what a flame leans on
}

export const SMOKE = 60 // s: how long a billow lasts

// crowd is how many fires' smoke hangs over a ship at a time, one at least: each comes in
// over its first twenty seconds, and goes as its last billow does
export function crowd(blazes: readonly (Blaze | null | undefined)[], time: number): number {
  let sum = 0
  for (const b of blazes) if (b) sum += Math.min(1, Math.max(0, (time - b.lit) / 20)) * Math.min(1, Math.max(0, 1 - (time - b.dark) / SMOKE))
  return Math.max(1, sum)
}
export const BILLOWS = 100 // of them from one source at once, at full detail
export const FLAME = 1.1 // s: a tongue's life
const TONGUES = 16

// smoke is a source's billows at a time. Each was let go at a whole step of the clock,
// from where the source was then (from, in the frame drawn in, null where she had
// already taken it under), and has since risen, spread, thinned and gone with the
// wind, which it takes a second or two to catch. Where many burn together (crowd) their
// smoke lies over itself, so each lets fewer go: the same ones every time, the rest faded out
export function smoke(source: Source, number: number, fire: number, blaze: Blaze, time: number, from: (time: number, at: Point) => Point | null, wind: { x: number; z: number }, detail: number, out: Puff[], many = 1): void {
  const share = 1.1 * many ** -0.4
  const every = SMOKE / Math.max(1, Math.round(BILLOWS * detail))
  const first = Math.max(Math.ceil((time - SMOKE) / every), Math.ceil(blaze.lit / every))
  const last = Math.min(Math.floor(time / every), Math.floor(blaze.dark / every))
  const strength = Math.sqrt(Math.max(ALIGHT, fire))
  const [here, before] = [from(last * every, source.at), from((last - 1) * every, source.at)]
  const gap = here && before ? Math.hypot(here[0] - before[0], here[2] - before[2]) : 0 // how far she steams between one billow and the next, which each must reach across from the first
  for (let k = first; k <= last; k++) {
    const age = time - k * every
    const seed = number * 131 + source.region
    const [a, b, c] = [chance(k, seed), chance(k, seed + 7919), chance(k, seed + 15838)]
    const kept = Math.min(1, 10 * (share - chance(k, seed + 23757)))
    if (kept <= 0) continue
    const at = from(k * every, [source.at[0] + (a - 0.5) * source.wide, source.at[1], source.at[2] + (b - 0.5) * source.wide])
    if (!at) continue
    const carried = age - 2 * (1 - Math.exp(-age / 2))
    const wander = 0.5 * age ** 0.75
    const left = 1 - age / SMOKE
    out.push({
      x: at[0] + wind.x * carried + wander * Math.sin(6.3 * b + 0.35 * age),
      y: at[1] + (6 + 4 * c) * strength * age ** 0.85,
      z: at[2] + wind.z * carried + wander * Math.cos(6.3 * c + 0.31 * age),
      wide: (Math.max(gap, source.wide * (1.5 + 0.7 * a) * (0.45 + 0.55 * Math.min(1, age / 2))) + (4.5 + 2 * b) * strength * age ** 0.8) / Math.sqrt(detail), // fewer of them are each wider, so that together they cover as much; no wider than the flames at first
      shade: 0.02 + 0.12 * (age / SMOKE) ** 0.8,
      glow: fire * Math.exp(-age / 0.8),
      alpha: kept * Math.min(1, age / 0.4) * left * Math.min(0.95, 0.5 + 0.55 * strength),
      spin: 6.3 * a + 0.12 * (c - 0.5) * age,
      seed: b,
      gone: age / SMOKE,
    })
  }
}

// Cloud is what rose from a region that went up at one blow: when, from where on the
// ship, and the kilograms that went with it
export interface Cloud {
  since: number
  at: Point
  charge: number
}

export const CLOUD = 100 // s: how long one hangs
const ROLLS = 150 // billows in one, at full detail

// cloud is a Cloud's billows at a time: all thrown up at once, those bound highest
// rolling out into a head and the rest strung out below it as the stem, lit by the fire
// for their first seconds, then dark, and thinning as the wind takes them off. It stands
// as high as film shows of ships whose magazines went, about 350 m from three tonnes, and
// grows as a burst does, with the cube root of the charge: a guess at best, for no
// measured one is published. at is where the region was when it went up, in the frame drawn in
export function cloud(one: Cloud, number: number, time: number, at: Point, wind: { x: number; z: number }, detail: number, out: Puff[]): void {
  const age = time - one.since
  if (age < 0 || age >= CLOUD) return
  const size = 24 * Math.cbrt(one.charge)
  const count = Math.max(1, Math.round(ROLLS * detail))
  const [up, open, left] = [1 - Math.exp(-age / 7), 1 - Math.exp(-age / 5), 1 - age / CLOUD]
  for (let k = 0; k < count; k++) {
    const seed = number * 131 + 90001
    const [a, b, c, d] = [chance(k, seed), chance(k, seed + 7919), chance(k, seed + 15838), chance(k, seed + 23757)]
    const head = k % 5 < 3 // three in five make the head, the rest the stem under it
    const reach = size * (head ? 0.27 * Math.sqrt(b) : 0.09 * Math.sqrt(b)) * (0.25 + 0.75 * open)
    const turn = 6.283 * a
    const high = head ? size * (0.72 + 0.2 * (2 * c - 1) * Math.sqrt(1 - b)) : size * 0.62 * c
    const roll = 0.02 * size * open // each still turning over as it hangs
    const carried = age - 2 * (1 - Math.exp(-age / 2))
    out.push({
      x: at[0] + reach * Math.cos(turn) + wind.x * carried + roll * Math.sin(6.3 * d + 0.4 * age),
      y: at[1] + high * up + roll * Math.cos(6.3 * a + 0.35 * age) + 0.35 * age,
      z: at[2] + reach * Math.sin(turn) + wind.z * carried + roll * Math.sin(6.3 * c + 0.3 * age),
      wide: (size * (0.05 + (head ? 0.16 : 0.12) * (0.6 + 0.8 * d) * open) * (1 + 0.5 * (age / CLOUD))) / Math.sqrt(detail),
      shade: (0.03 + 0.06 * d) * (1 + 1.6 * (age / CLOUD)),
      glow: Math.exp(-age / (0.8 + 1.4 * c)),
      alpha: 0.92 * Math.min(1, age / 0.25) * Math.min(1, 1.8 * left),
      spin: 6.3 * b + 0.16 * (c - 0.5) * age,
      seed: d,
      gone: age / CLOUD,
    })
  }
}

// flames is a source's tongues of fire at a time, each standing on the source where it is now, and leant over by the
// wind across it (wind, the ship's own way taken off)
export function flames(source: Source, number: number, fire: number, time: number, at: Point, wind: { x: number; z: number }, detail: number, out: Puff[]): void {
  const every = FLAME / Math.max(2, Math.round(TONGUES * detail * Math.max(0.35, fire)))
  for (let k = Math.ceil((time - FLAME) / every); k <= Math.floor(time / every); k++) {
    const age = time - k * every
    const seed = number * 131 + source.region + 40000
    const [a, b, c] = [chance(k, seed), chance(k, seed + 7919), chance(k, seed + 15838)]
    out.push({
      x: at[0] + (a - 0.5) * 0.7 * source.wide,
      y: at[1] - 0.05 * source.wide,
      z: at[2] + (b - 0.5) * 0.7 * source.wide,
      wide: source.wide * (0.75 + 0.5 * c) * (0.4 + 0.6 * fire),
      shade: 0,
      glow: 1,
      alpha: Math.min(1, age / 0.15, (FLAME - age) / 0.35),
      spin: 0,
      seed: c,
      gone: age / FLAME,
      wind,
    })
  }
}

// spray is the white water round a hull going down, at places along the waterline
// she has now, and over where she went for a while after
export function spray(edge: readonly Point[], number: number, strength: number, time: number, detail: number, out: Puff[]): void {
  if (strength <= 0 || !edge.length) return
  const life = 3
  const every = life / Math.max(1, Math.round(70 * detail))
  for (let k = Math.ceil((time - life) / every); k <= Math.floor(time / every); k++) {
    const age = time - k * every
    const [a, b, c] = [chance(k, number + 50021), chance(k, number + 60013), chance(k, number + 70001)]
    const at = edge[Math.min(edge.length - 1, Math.floor(a * edge.length))]
    out.push({
      x: at[0] + (b - 0.5) * 6,
      y: at[1] + 1 + 5 * strength * c * Math.sin((Math.PI * age) / life),
      z: at[2] + (c - 0.5) * 6,
      wide: 3 + 4 * b + 2 * age,
      shade: 1,
      glow: 0,
      alpha: 0.5 * strength * Math.min(1, age / 0.3) * (1 - age / life),
      spin: 6.3 * c,
      seed: b,
      gone: age / life,
    })
  }
}

// BREADTH is how far across a billow's picture is, as a share of the billow's width, for its
// smoke does not reach the edge of it. FLARE is the same for a tongue of flame
export const BREADTH = 1.45
export const FLARE = 2.9

// veil is how much of a lamp's light comes through the smoke before it, 1 none of it
// lost: each billow nearer the eye than the lamp takes its share from a line of sight
// that crosses it, less toward its edge
export function veil(puffs: readonly Puff[], eye: Point, lamp: Point): number {
  const [ux, uy, uz] = [lamp[0] - eye[0], lamp[1] - eye[1], lamp[2] - eye[2]]
  const reach = ux * ux + uy * uy + uz * uz
  let left = 1
  for (const p of puffs) {
    const [dx, dy, dz] = [p.x - eye[0], p.y - eye[1], p.z - eye[2]]
    const along = (dx * ux + dy * uy + dz * uz) / reach
    if (along <= 0 || along >= 1) continue
    const miss = (dx - along * ux) ** 2 + (dy - along * uy) ** 2 + (dz - along * uz) ** 2
    const radius = (BREADTH * p.wide) / 2
    if (miss >= radius * radius) continue
    left *= 1 - p.alpha * Math.min(1, 2 * (1 - Math.sqrt(miss) / radius))
    if (left < 0.01) return 0
  }
  return left
}

// WORN is how many holes her materials can draw at once
export const WORN = 64

// GRAIN is a side of the block of chances her torn and burnt paint is drawn from, which
// repeats. Worked out in her materials, they were a third of what the driver took to make
// each of her programs, half a second and more that held the game as she arrived.
export const GRAIN = 64
export function grain(): Uint8Array {
  const out = new Uint8Array(GRAIN ** 3)
  const from = (cell: number) => (((cell + GRAIN / 2) % GRAIN) - GRAIN / 2 + 65536) >>> 0 // the cells about her middle, then around again
  const spread = (cell: number) => (Math.imul(from(cell), 1664525) + 1013904223) >>> 0
  const row = Array.from({ length: GRAIN }, (_, cell) => spread(cell))
  for (let k = 0, at = 0; k < GRAIN; k++)
    for (let j = 0; j < GRAIN; j++)
      for (let i = 0; i < GRAIN; i++, at++) {
        let x = (row[i] + Math.imul(row[j], row[k])) >>> 0
        let y = (row[j] + Math.imul(row[k], x)) >>> 0
        let z = (row[k] + Math.imul(x, y)) >>> 0
        x ^= x >>> 16
        y ^= y >>> 16
        z ^= z >>> 16
        x = (x + Math.imul(y, z)) >>> 0
        out[at] = Math.round(((x >>> 8) / 16777215) * 255)
      }
  return out
}

// HEAD and PAINT go into the fragment shader of each of her materials (engine.ts
// ship_harm_receive): the first before its main, the second where her paint's colour
// is known and before the light falls on it. harm_burnt is left for the finish and
// harm_glow for the light it gives off. harm_matrix takes a place in the frame drawn in
// to hers, where harm_eye is the eye.
// Soot and tears lie where a noise in three dimensions stands over a level the cell's
// wear sets, so they grow outward from the same places as she is hurt further
export const HEAD = `precision highp sampler3D;
uniform float harm_on;
uniform sampler3D harm_map, harm_grain;
uniform mat4 harm_matrix;
uniform vec3 harm_low, harm_size, harm_eye;
uniform vec4 harm_holes[${WORN}];
uniform int harm_count;
uniform float harm_time, harm_deck;
float harm_burnt=0.0, harm_step=0.0;
vec3 harm_glow=vec3(0.0);
float harm_noise(vec3 p){ vec3 f=fract(p); return texture(harm_grain,(floor(p)+f*f*(3.0-2.0*f)+0.5)/${GRAIN}.0).r; }
float harm_sharp(float often){ return 1.0-smoothstep(0.35,1.0,harm_step*often); }   // how far a pixel, harm_step across, can show a noise so many times a metre
float harm_fine(vec3 p,float often){ return mix(0.5,harm_noise(p*often+often),harm_sharp(often)); }
float harm_tear(vec3 p){ return 0.62*harm_noise(p*0.3+17.0)+0.26*harm_fine(p,0.95)+0.12*harm_fine(p,3.1); }
vec3 harm_paint(vec3 paint,vec3 world){
	vec3 at=(harm_matrix*vec4(world,1.0)).xyz, face=normalize(cross(dFdx(at),dFdy(at))), way=normalize(at-harm_eye); if(dot(face,way)>0.0) face=-face;
	harm_step=max(length(dFdx(at)),length(dFdy(at)));
	vec3 stray=8.0*(vec3(harm_noise(at*0.21),harm_noise(at*0.21+31.0),harm_noise(at*0.21+67.0))-0.5); stray-=face*dot(stray,face);   // so that no region's own straight edge shows in her burns
	vec2 wear=texture(harm_map,(at+stray-face*0.8-harm_low)/harm_size).rg;
	float grain=0.5*harm_noise(at*0.16)+0.32*harm_fine(at,0.6)+0.18*harm_fine(at,2.4);
	float level=0.95-0.85*wear.r, soot=smoothstep(level,level+0.28,grain)*smoothstep(0.0,0.12,wear.r);
	bool deck=face.y>0.7&&abs(at.y-harm_deck)<1.5;
	float open=0.0, rim=0.0, deep=1.0, heat=wear.g;
	if(!deck&&wear.r>0.3){ float need=0.88-0.24*(wear.r-0.3)/0.7, tear=harm_tear(at); rim=smoothstep(need-0.035,need-0.01,tear); open=smoothstep(need-0.004,need+0.004,tear);
		deep=smoothstep(need-0.05,need+0.05,harm_tear(at+way*0.7)); }
	for(int i=0;i<harm_count;i++){ vec4 hole=harm_holes[i]; if(face.y<0.6||abs(at.y-hole.y)>1.5) continue;
		vec2 off=at.xz-hole.xz; float far=length(off), wide=hole.w; if(far>3.2*wide) continue;
		float edge=wide*(0.8+0.4*harm_noise(vec3(off/max(far,0.01)*2.6,hole.x)));
		soot=max(soot,1.0-smoothstep(edge,wide*(1.9+1.3*harm_noise(vec3(off/max(far,0.01)*3.7,hole.z))),far));
		rim=max(rim,1.0-smoothstep(edge*1.02,edge*1.16,far));
		if(far<edge){ open=1.0; vec2 run=way.xz; float a=max(dot(run,run),1e-5), b=dot(off,run), wall=(-b+sqrt(max(b*b-a*(far*far-wide*wide*1.3),0.0)))/a, fall=min(wall*-way.y,3.2)/3.2;
			deep=fall; heat=max(heat,wear.g)*(0.5+0.5*fall); } }
	vec3 scorched=mix(vec3(0.085,0.06,0.045),vec3(0.018,0.016,0.015),smoothstep(0.25,0.75,soot));
	vec3 colour=mix(paint,scorched,0.94*smoothstep(0.0,0.45,soot));
	colour=mix(colour,vec3(0.085,0.07,0.06),rim*(1.0-open)*(0.2+0.8*smoothstep(0.46,0.66,harm_fine(at,1.3))));   // bare metal here and there along a torn edge, never a line round it from afar
	colour=mix(colour,vec3(0.035)*(1.0-0.9*deep),open);
	float bed=smoothstep(0.34,0.78,0.6*harm_noise(at*0.21+vec3(0.0,harm_time*0.05,0.0))+0.4*harm_fine(at+vec3(0.0,harm_time*0.1,0.0),0.5));   // the fire lies in patches metres across, which show from as far as the hole does
	float ember=min(1.0,(0.12+2.2*bed*bed)*mix(0.16,smoothstep(0.52,0.86,harm_noise(vec3(at.x*0.9,at.y*0.9-harm_time*0.8,at.z*0.9))*0.7+0.3*harm_noise(at*3.0+vec3(0.0,harm_time*1.7,0.0))),harm_sharp(0.9)));
	harm_glow=mix(vec3(1.0,0.2,0.025),vec3(1.0,0.42,0.1),smoothstep(0.1,0.7,ember))*heat*(open*(0.02+0.98*ember)*deep+(1.0-open)*0.12*ember*soot);
	harm_burnt=max(max(soot,rim),open);
	return colour; }
`
export const PAINT = `if(harm_on>0.5) diffuseColor.rgb=harm_paint(diffuseColor.rgb,v_shadow_world);`
export const FINISH = `roughnessFactor=mix(roughnessFactor,0.95,harm_burnt); metalnessFactor*=1.0-harm_burnt;`
export const GLOW = `totalEmissiveRadiance+=harm_glow;`

// worn is a material's shaders with her damage in them, or null if three's chunks no
// longer carry the places it goes
export function worn(fragment: string): string | null {
  const places: [string, string][] = [
    ['#include <color_fragment>', PAINT],
    ['#include <metalnessmap_fragment>', FINISH],
    ['#include <emissivemap_fragment>', GLOW],
  ]
  let out = fragment
  for (const [place, text] of places) {
    if (!out.includes(place)) return null
    out = out.replace(place, `${place}\n${text}`)
  }
  return HEAD + out
}
