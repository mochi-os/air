// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A/A radar (#30): the APG-73 at game fidelity - a swept beam over truth
// positions with probabilistic paints, but real emission STATES: SIL, RWS
// (anonymous bricks), TWS (trackfiles), STT (one continuous track, the loudest
// thing a victim's RWR hears). Angles radians, ranges metres, azimuths relative
// to own heading.

import { airframe, REFLECTOR, signature as reflected, STANDARD, type Radar as Fitted } from './airframes'

export const NM = 1852

export type RadarTarget = {
  id: number | string
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  jamming?: boolean
  aircraft?: string // what it is, for its radar signature; none: the standard aircraft
  laden?: number // m²: what it carries outside adds to that
}
export type RadarOwn = { x: number; y: number; z: number; heading: number; aircraft?: string } // aircraft: whose radar it is
export type Brick = {
  id: number | string
  azimuth: number
  range: number
  at: number
  x: number // where the paint put the target, for the SA page's plan view
  z: number
  vx?: number // a GMT brick's motion over the ground, m/s
  vz?: number
}
export type Track = {
  id: number | string
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  at: number
  hits: number
}

export const FRAME = 2.5 // s: the longest frame TWS scans, so each trackfile is looked at least this often
// The EW pieces (#31): a jammer outside burnthrough or a target inside the
// clutter notch (notched: against the sea, too slow along the line of sight)
// starves the tracker, so the STT goes to MEMORY and breaks if the condition
// outlasts the window.
const BURNTHROUGH = 9000 // m — inside this the skin echo beats the jammer: the standard fighter's, to its own radar (burnthrough)
const NOTCH = 60 // m/s — radial speed under this sits in the clutter gate
const MEMORY = 4 // s — how long a track survives on memory before the lock drops
const BRICK_AGE = 12 // seconds an RWS paint stays on the format
const TRACK_AGE = 8 // seconds a TWS trackfile survives without a fresh paint
const HOLD = 1.15 // STT holds a lock out to this multiple of detection range

export const WIDTHS = [Infinity, 0.785, 0.349] // selectable azimuth half-widths: the radar's whole gimbal, ±45°, ±20°
export const BARS = [1, 2, 4, 6] // selectable bar counts, each bar one beam high
export const SCALES = [5, 10, 20, 40, 80, 160] // display range scales, nmi: the F/A-18C's APG-65/73 air-to-air scales, the HSI's too

// geometry resolves a target into the radar's frame: azimuth relative to own
// heading (the engine's bearing convention: atan2(dx, -dz)), elevation off
// the horizontal, slant range.
export function geometry(
  own: RadarOwn,
  target: { x: number; y: number; z: number }
) {
  const dx = (target.x - own.x)
  const dz = (target.z - own.z)
  const dy = target.y - own.y
  const horizontal = Math.hypot(dx, dz)
  let azimuth = Math.atan2(dx, -dz) - own.heading
  while (azimuth > Math.PI) azimuth -= 2 * Math.PI
  while (azimuth < -Math.PI) azimuth += 2 * Math.PI
  return {
    azimuth,
    elevation: Math.atan2(dy, horizontal || 1),
    range: Math.hypot(dx, dy, dz),
  }
}

// REACH: the longest slant range air-to-ground ranging measures, m. No public
// figure gives it: the CCIP gun reticle's range bar reads to 23,000 ft (the DCS
// guide), and a designated target is ranged well beyond that, so this is an
// estimate.
export const REACH = 20 * NM

// ranging is air-to-ground ranging (AGR): the slant range along line, a unit
// vector in the world, from own to where it first meets the surface (below says
// whether a point lies under the ground or the sea), found to under a metre. Null
// where the radar cannot range: the line further off the nose (a unit vector)
// than the antenna's gimbal, measured off the airframe so a steep dive still
// ranges, or no surface within reach.
export function ranging(
  own: RadarOwn,
  nose: { x: number; y: number; z: number },
  line: { x: number; y: number; z: number },
  below: (x: number, y: number, z: number) => boolean,
  reach: number = REACH
): number | null {
  const off = Math.acos(Math.max(-1, Math.min(1, nose.x * line.x + nose.y * line.y + nose.z * line.z)))
  return off > airframe(own.aircraft).radar.gimbal ? null : strike(own, line, below, reach)
}

// strike is how far along a line (a unit vector) from a point it first meets the
// surface, within reach, m; null where it does not, or the point is under it.
export function strike(
  own: { x: number; y: number; z: number },
  line: { x: number; y: number; z: number },
  below: (x: number, y: number, z: number) => boolean,
  reach: number
): number | null {
  const under = (t: number) => below(own.x + line.x * t, own.y + line.y * t, own.z + line.z * t)
  if (under(0)) return null
  let near = 0
  while (near < reach) {
    const far = Math.min(reach, near + Math.max(20, near * 0.01)) // 20 m steps, then a hundredth of the range: a ridge narrower than that is narrower than the beam
    if (under(far)) {
      let a = near
      let b = far
      while (b - a > 0.5) {
        const m = (a + b) / 2
        if (under(m)) b = m
        else a = m
      }
      return b
    }
    near = far
  }
  return null
}

// The ground picture (#24, #49): the A/G radar's modes, as the DCS F/A-18C guide
// gives them - NATOPS's public edition leaves them out. The mode button steps
// MAP, GMT, SEA and TA. MAP paints the ground's returns in eight levels over a
// PPI sector, the jet at its foot and the range scale at its top; GMT shows
// only what moves, each a brick; SEA filters the sea's clutter for ships and
// small islands, showing a ship as a brick; TA paints the terrain that rises
// through a clearance plane under the jet. GMT and SEA interleave with MAP, its
// ground under their bricks. Each sweeps the antenna across the sector,
// painting each column of the picture as the beam crosses it. From MAP the
// Doppler beam sharpened EXP1 sector and EXP2 patch, and EXP3's synthetic
// aperture patch, map a piece of the ground finer, a frame at a time. A brick
// can be tracked (GMTT, or a ship in SEA), and a point on the ground in MAP or
// SEA (FTT). Every mode sees the ground as it stands: the earth's curve, the
// terrain's height and slope, and the shadow higher ground throws.
export const SWATHS = [60, 45, 22.5, 10].map((d) => (d * Math.PI) / 180) // the sector's half-widths: the guide's 120°, 90°, 45° and 20°
export const MODES = ['map', 'gmt', 'sea', 'ta'] as const // the mode button's steps, in the guide's order
export type Mode = (typeof MODES)[number]
export const SEA = 80 // SEA's longest range scale, nmi, and the furthest it shows a ship interleaved with MAP's 160
export const GMT = 40 // GMT's longest range scale, nmi, interleaved or not
export const TA = [5, 10] // TA's range scales, nmi
export const COLUMNS = 64 // the picture's columns across the sector
export const ROWS = 64 // and its rows up the range scale
export const LEVELS = 8 // the picture's intensities, 0 dark (the guide's eight)
const BENT = (4 / 3) * 6371000 // the effective earth a radar's horizon bends round, m: four thirds of the real one, for the atmosphere's refraction
const SUB = 3 // samples a cell's depth is walked in for the shadows: the middle one is the cell's own return, and all three let a ridge narrower than the cell throw its shadow
const LEAD = 64 // the most samples the walk takes from the jet to an expanded patch's near edge
const SIGHT = 128 // the most samples a line of sight to a point is walked in
export const CREEP = 2.5 // m/s toward or away from the radar under which a mover hides in the ground's own clutter, from GMT and its track. No public figure: an estimate
export const GMTT = 10 * NM // the furthest GMTT holds its track: "effective out to about 10 nautical miles" (the DCS guide)
export const CLEARANCE = 1000 * 0.3048 // m under the jet: TA's clearance plane, the terrain rising through it painted. No public figure: an estimate
// The expanded modes, from MAP (the DCS guide): EXP1 a 45° sector and EXP2 a
// 12.6° patch, both out to 40 nm, EXP3 a square patch out to 30 nm whose side
// is a tenth of its range (the guide: "based on range", the fraction an
// estimate). Each is as deep as it is wide. The beam's 3.3° is sharpened by
// the Doppler spread across it, sharpen times the sine of the angle off the
// jet's track: EXP1's 19:1 (the 1999 combatsim.com APG-73 article), EXP2's
// in proportion to its narrower patch, EXP3's an estimate. Toward the track it
// sharpens nothing, and the picture smears across. A frame takes 3 s at the
// gimbal's edge, longer in proportion nearer the nose, up to 8 s; FAST takes a
// third of the time at a third of the sharpening.
export const EXPANDS = [
  { half: 0, reach: 0, sharpen: 1 },
  { half: (22.5 * Math.PI) / 180, reach: 40 * NM, sharpen: 19 },
  { half: (6.3 * Math.PI) / 180, reach: 40 * NM, sharpen: 67 },
  { half: Math.atan(0.05), reach: 30 * NM, sharpen: 400 },
]
export const SAR = 5.7 * NM // inside this EXP3 steps down to EXP2 (the DCS guide)
export const PATCH = 3 * NM // and inside this EXP2 or EXP3 to EXP1
const FRAMES = { least: 3, most: 8 } // s an EXP frame takes, at the gimbal's edge and nearest the nose (the DCS guide)

export type Area = 'sea' | 'land' | 'smooth' // the ground under a cell: smooth is a runway or apron
// Ground is the earth the picture is worked over: what the ground is at a
// point, and how high it stands over the sea, m (the sea's 0).
export interface Ground {
  area(x: number, z: number): Area
  height(x: number, z: number): number
}
export type Reflector = {
  id: number | string
  x: number
  y: number // its top's height over the sea, m
  z: number
  kind: 'building' | 'post' | 'ship' | 'jet' // a jet on the ground or a deck: in the air the A/A radar's
  vx?: number // its motion over the ground, m/s, what GMT sees
  vz?: number
  outline?: number[][] // its footprint's corners, [x, z]: painted cell by cell in an expanded picture, whose cells are finer than it
  hides?: number // m within which the standard fighter's radar sees a ship past her jamming of it, for one that jams this jet
}
// Window is where an expanded frame's cells lie on the ground: polar about
// the jet as the frame began, the bearing of their middle, their half-width
// and the ranges they span. Each column is a bearing, each row a range.
export type Window = { x: number; z: number; bearing: number; half: number; near: number; far: number }
// Hold is the radar's track on the ground: FTT on a point (no id), GMTT on a
// mover, or a ship in SEA, with where it is and how it moves over the ground.
export type Hold = { id: number | string | null; kind: 'ftt' | 'gmtt' | 'sea'; x: number; z: number; vx: number; vz: number; at: number }

// echo: the level a return paints at in mode, at the grazing angle the beam
// meets the ground at. MAP: the sea a low clutter, the land brighter as the
// beam steepens, a runway dark (smooth ground throws the beam on, not back),
// buildings, masts, jets and ships bright. SEA filters the sea out, leaving
// the land faint; a ship is its brick, not a return.
export function echo(kind: Area | Reflector['kind'], grazing: number, mode: 'map' | 'sea'): number {
  if (mode === 'sea') return kind === 'building' ? 3 : kind === 'land' || kind === 'post' ? 2 : kind === 'smooth' ? 1 : 0
  if (kind === 'sea') return grazing > 0.35 ? 2 : 1
  if (kind === 'land') return grazing > 0.35 ? 5 : grazing > 0.09 ? 4 : 3
  if (kind === 'smooth') return 0
  return kind === 'post' || kind === 'jet' ? 6 : 7
}

// rising: TA's level for a top seen standing at top over the sea from a jet
// at height: through the clearance plane dim, at or above the jet bright.
export function rising(top: number, height: number): number {
  return top >= height ? 7 : top >= height - CLEARANCE ? 4 : 0
}

// visible: whether a radar at own sees the point at x, y, z (y its height
// over the sea) over the four-thirds earth and the ground between, walked
// in samples no further apart than 200 m, up to SIGHT of them.
export function visible(own: { x: number; y: number; z: number }, x: number, y: number, z: number, ground: Ground): boolean {
  const dx = x - own.x
  const dz = z - own.z
  const range = Math.hypot(dx, dz)
  if (range < 1) return true
  const top = (y - (range * range) / (2 * BENT) - own.y) / range
  const n = Math.min(SIGHT, Math.max(8, Math.ceil(range / 200)))
  for (let i = 1; i < n; i++) {
    const r = (range * i) / n
    if ((ground.height(own.x + (dx * i) / n, own.z + (dz * i) / n) - (r * r) / (2 * BENT) - own.y) / r > top) return false
  }
  return true
}

// snow fills a column with a jammer's noise, over what the ground returns: its
// bearing shows and its range does not.
function snow(cells: Uint8Array, column: number, random: () => number): void {
  for (let row = 0; row < ROWS; row++) {
    const cell = column * ROWS + row
    cells[cell] = Math.max(cells[cell], Math.floor(random() * LEVELS))
  }
}

// inside: whether a point lies inside an outline of [x, z] corners.
function inside(x: number, z: number, outline: number[][]): boolean {
  let within = false
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const [xi, zi] = outline[i]
    const [xj, zj] = outline[j]
    if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) within = !within
  }
  return within
}

// turned: an angle brought within half a turn either way.
function turned(angle: number): number {
  while (angle > Math.PI) angle -= 2 * Math.PI
  while (angle < -Math.PI) angle += 2 * Math.PI
  return angle
}

// swept: whether the antenna crossed azimuth stepping from one azimuth to the
// next, half-open (from, to] so one crossing paints once.
function swept(azimuth: number, from: number, to: number): boolean {
  return (azimuth - from) * (azimuth - to) <= 0 && azimuth !== from
}

export class Picture {
  mode: Mode = 'map'
  interleaved = false // GMT's or SEA's bricks over MAP's ground
  expanded = 0 // the EXP selected from MAP, 1 to 3, or 0
  fast = false // EXP's FAST: a frame in a third of the time, at a third of the sharpening
  patch: { x: number; z: number } | null = null // where the EXP maps; null while it waits to be placed, over MAP or the EXP picture shown
  width = 0 // index into SWATHS
  scale = 20 // display range, nmi
  sweep = 0 // antenna azimuth, rad relative to heading
  direction = 1
  cells = new Uint8Array(COLUMNS * ROWS) // the levels painted, a column (left to right) of ROWS (out from the jet) after another
  window: Window | null = null // where an expanded picture's cells lie; null for the swept modes, whose cells lie off the jet's nose where it is now
  formed = false // an expanded frame is finished: the next is drawn aside and shown whole
  progress = 0 // how far the expanded frame being drawn has come, 0 to 1
  private draft = new Uint8Array(COLUMNS * ROWS)
  private next: Window | null = null
  bricks: Brick[] = [] // SEA's ships, GMT's movers
  private fitted: Fitted = airframe().radar // the jet's own radar, taken up each step
  track: Hold | null = null
  time = 0

  half(): number {
    return SWATHS[this.width]
  }
  scales(): number[] {
    if (this.mode === 'ta') return TA
    if (this.mode === 'gmt') return SCALES.filter((s) => s <= GMT)
    if (this.mode === 'sea' && !this.interleaved) return SCALES.filter((s) => s <= SEA)
    return SCALES
  }
  // clear forgets the picture and the bricks: what was painted at another
  // mode, width or scale is in the wrong place now.
  clear(): void {
    this.cells.fill(0)
    this.bricks = []
    this.window = null
    this.next = null
    this.formed = false
    this.progress = 0
  }
  private fit(): void {
    const scales = this.scales()
    if (!scales.includes(this.scale)) this.scale = scales[scales.length - 1]
  }
  // cycle steps the mode button on, MAP to GMT to SEA to TA and round again,
  // out of any EXP, interleave or track, the scale kept inside the new mode's.
  cycle(): void {
    this.mode = MODES[(MODES.indexOf(this.mode) + 1) % MODES.length]
    this.interleaved = false
    this.expanded = 0
    this.patch = null
    this.track = null
    this.fit()
    this.clear()
  }
  // interleave puts MAP's ground under GMT's or SEA's bricks, or takes it away.
  interleave(): boolean {
    if (this.mode !== 'gmt' && this.mode !== 'sea') return false
    this.interleaved = !this.interleaved
    this.fit()
    this.clear()
    return true
  }
  // expand selects an EXP from MAP, or the one selected again goes back to
  // MAP (the DCS guide). With a target it maps around it. From EXP3 either
  // other starts EXP1 on EXP3's patch. Otherwise it waits to be placed: over
  // the EXP picture shown, or over MAP, which goes on sweeping.
  expand(level: number, target: { x: number; z: number } | null = null): boolean {
    if (this.mode !== 'map' || !(level >= 1 && level <= 3)) return false
    if (level === this.expanded) {
      this.expanded = 0
      this.patch = null
      this.clear()
      return true
    }
    const from = this.expanded
    this.expanded = level
    if (target) this.patch = { x: target.x, z: target.z }
    else if (from === 3 && this.patch) this.expanded = 1
    else {
      this.patch = null
      if (!this.window) this.clear()
      return true
    }
    this.clear()
    return true
  }
  // place puts the EXP waiting to be placed on the ground at x, z, and starts
  // its first frame there.
  place(x: number, z: number): boolean {
    if (!this.expanded) return false
    this.patch = { x, z }
    this.clear()
    return true
  }
  // spread steps the sector through its widths, the widest after the narrowest.
  spread(): void {
    this.width = (this.width + 1) % SWATHS.length
    this.clear()
  }
  // zoom steps the range scale: in (direction < 0) down, out up, held inside
  // the mode's scales.
  zoom(direction: number): void {
    const scales = this.scales()
    const at = scales.indexOf(this.scale)
    const next = scales[Math.max(0, Math.min(scales.length - 1, at + Math.sign(direction)))]
    if (next === this.scale) return
    this.scale = next
    this.clear()
  }

  // step works the picture on: an EXP placed draws its frame, one waiting
  // over its own picture holds it, and otherwise the antenna sweeps on. A
  // track is followed every step. own is the jet, its y its height over the
  // sea; ground is the earth under it.
  step(dt: number, own: RadarOwn, ground: Ground, reflectors: Reflector[], random: () => number = Math.random): void {
    this.time += dt
    this.fitted = airframe(own.aircraft).radar
    this.bricks = this.bricks.filter((b) => this.time - b.at < BRICK_AGE)
    if (this.expanded && this.patch) this.form(dt, own, ground, reflectors, random)
    else if (!this.expanded || !this.window) this.scan(dt, own, ground, reflectors, random)
    this.follow(own, ground, reflectors)
  }

  // painting: what the swept modes paint the ground's cells with: MAP's
  // returns (MAP, or interleaved), SEA's, TA's, or nothing (GMT alone).
  private painting(): 'map' | 'sea' | 'ta' | null {
    if (this.mode === 'ta') return 'ta'
    if (this.mode === 'map' || this.interleaved) return 'map'
    return this.mode === 'sea' ? 'sea' : null
  }

  // scan sweeps the antenna on across the sector: each column it crosses is
  // painted afresh out to the range scale, with the reflectors in it painted
  // over, and in SEA or GMT the ships or movers it crosses left as bricks.
  private scan(dt: number, own: RadarOwn, ground: Ground, reflectors: Reflector[], random: () => number): void {
    const half = this.half()
    const reach = this.scale * NM
    const from = Math.max(-half, Math.min(half, this.sweep)) // a narrower sector chosen brings the antenna inside it
    let to = from + this.direction * this.fitted.sweep * dt
    if (to > half) {
      to = half
      this.direction = -1
    }
    if (to < -half) {
      to = -half
      this.direction = 1
    }
    const span = (2 * half) / COLUMNS
    const columns: Reflector[][] = Array.from({ length: COLUMNS }, () => [])
    for (const r of reflectors) {
      const c = Math.floor((geometry(own, r).azimuth + half) / span)
      if (c >= 0 && c < COLUMNS) columns[c].push(r)
    }
    const paint = this.painting()
    const noise = paint === 'ta' ? [] : reflectors.filter((r) => this.drowned(own, r) && this.heard(own, r, ground)).map((r) => geometry(own, r).azimuth)
    for (let c = 0; c < COLUMNS; c++) {
      const azimuth = -half + (c + 0.5) * span
      if (!swept(azimuth, from, to)) continue
      if (paint) this.walk(own, own.heading + azimuth, 0, reach, ground, paint, this.cells, c * ROWS, random)
      for (const r of columns[c]) this.reflect(own, c, r, reach, ground)
      if (paint && noise.some((a) => Math.abs(azimuth - a) <= Math.max(span, this.fitted.beam) / 2)) snow(this.cells, c, random)
    }
    this.sweep = to
  }

  // walk paints a column of cells from the ground along a bearing, from near
  // to far off the radar at origin (y its height over the sea): out from the
  // radar, a sample lower against the radar's horizontal than one before it
  // lies in that one's shadow - over the earth's curve and every rise - and a
  // cell is its middle sample's return, at the angle the beam meets the
  // ground's own slope; dark where the antenna cannot look down so far.
  private walk(origin: { x: number; y: number; z: number }, bearing: number, near: number, far: number, ground: Ground, paint: 'map' | 'sea' | 'ta', out: Uint8Array, offset: number, random: () => number): void {
    const sin = Math.sin(bearing)
    const cos = Math.cos(bearing)
    const fine = (far - near) / ROWS / SUB
    let peak = -Infinity
    if (near > 0) {
      const n = Math.min(LEAD, Math.ceil(near / fine))
      for (let i = 0; i < n; i++) {
        const r = (near * (i + 0.5)) / n
        peak = Math.max(peak, (ground.height(origin.x + sin * r, origin.z - cos * r) - (r * r) / (2 * BENT) - origin.y) / r)
      }
    }
    let last = NaN
    for (let row = 0; row < ROWS; row++) {
      let level = 0
      for (let s = 0; s < SUB; s++) {
        const r = near + (row * SUB + s + 0.5) * fine
        const x = origin.x + sin * r
        const z = origin.z - cos * r
        const h = ground.height(x, z)
        const drop = (r * r) / (2 * BENT)
        const tangent = (h - drop - origin.y) / r
        const seen = tangent >= peak
        if (seen) peak = tangent
        if (s === (SUB - 1) / 2 && seen) {
          const depression = Math.atan2(origin.y - h + drop, r)
          if (depression <= this.fitted.tilt) {
            if (paint === 'ta') level = rising(h - drop, origin.y)
            else {
              const grazing = Math.max(0, Math.min(Math.PI / 2, depression + Math.atan2(Number.isNaN(last) ? 0 : h - last, fine)))
              level = echo(ground.area(x, z), grazing, paint)
              if (paint === 'map' && level > 0) {
                const n = random()
                level = Math.max(0, Math.min(LEVELS - 1, level + (n < 0.15 ? -1 : n > 0.9 ? 1 : 0))) // speckled a level either way, as a real return is
              }
            }
          }
        }
        last = h
      }
      out[offset + row] = level
    }
  }

  // form draws the EXP's frame a column at a time over the frame's time, on
  // its patch as the frame began: shown as it is drawn until one is whole,
  // later frames drawn aside and shown whole. Under SAR's range EXP3 steps
  // down to EXP2, and under PATCH's either to EXP1. Past its reach or the
  // gimbal no frame is drawn, and the last stays.
  private form(dt: number, own: RadarOwn, ground: Ground, reflectors: Reflector[], random: () => number): void {
    const patch = this.patch!
    const dx = patch.x - own.x
    const dz = patch.z - own.z
    const range = Math.hypot(dx, dz)
    const level = this.expanded === 3 && range < SAR ? (range < PATCH ? 1 : 2) : this.expanded === 2 && range < PATCH ? 1 : this.expanded
    if (level !== this.expanded) {
      this.expanded = level
      this.clear()
    }
    const e = EXPANDS[level]
    const bearing = Math.atan2(dx, -dz)
    const off = Math.abs(turned(bearing - own.heading))
    if (range > e.reach || off > this.fitted.gimbal) return
    if (!this.next) this.next = { x: own.x, z: own.z, bearing, half: e.half, near: range * (1 - Math.tan(e.half)), far: range * (1 + Math.tan(e.half)) }
    if (!this.formed) this.window = this.next
    const time = Math.min(FRAMES.most, Math.max(FRAMES.least, (FRAMES.least * this.fitted.gimbal) / Math.max(off, 1e-3))) / (this.fast ? 3 : 1)
    const from = Math.floor(this.progress * COLUMNS)
    this.progress = Math.min(1, this.progress + dt / time)
    const to = this.progress >= 1 ? COLUMNS : Math.floor(this.progress * COLUMNS)
    const into = this.formed ? this.draft : this.cells
    for (let c = from; c < to; c++) this.column(own, c, this.next, e.sharpen / (this.fast ? 3 : 1), ground, reflectors, into, random)
    if (this.progress < 1) return
    if (this.formed) this.cells.set(this.draft)
    this.window = this.next
    this.formed = true
    this.next = null
    this.progress = 0
  }

  // column paints an expanded frame's column from where the frame began: the
  // bearings it resolves are its own, or where the Doppler cell is coarser,
  // the cell its bearing falls in - the cells are even in the cosine of the
  // angle off the jet's track, the beam over the sharpening apart, so they widen
  // toward the nose - and nearer the nose than that, the beam's own width.
  // The ground along the middle of those bearings, each reflector among them
  // and each cell inside a footprint bright over it.
  private column(own: RadarOwn, c: number, w: Window, sharpen: number, ground: Ground, reflectors: Reflector[], out: Uint8Array, random: () => number): void {
    const span = (2 * w.half) / COLUMNS
    const exact = w.bearing - w.half + (c + 0.5) * span
    const off = turned(exact - own.heading)
    const cell = this.fitted.beam / sharpen
    const n = Math.floor(Math.cos(off) / cell)
    const nearer = Math.acos(Math.min(1, (n + 1) * cell)) // the Doppler cell's edges, off the track either side
    const further = Math.acos(Math.max(-1, n * cell))
    let line = exact
    let width = span / 2
    if (further - nearer > this.fitted.beam) width = this.fitted.beam / 2
    else if (further - nearer > span) {
      line = own.heading + (Math.sign(off) || 1) * (nearer + further) / 2
      width = (further - nearer) / 2
    }
    const origin = { x: w.x, y: own.y, z: w.z }
    this.walk(origin, line, w.near, w.far, ground, 'map', out, c * ROWS, random)
    const depth = (w.far - w.near) / ROWS
    const sin = Math.sin(line)
    const cos = Math.cos(line)
    for (const r of reflectors) {
      const dx = r.x - w.x
      const dz = r.z - w.z
      const range = Math.hypot(dx, dz)
      const off = Math.abs(turned(Math.atan2(dx, -dz) - line))
      if (this.drowned(origin, r)) {
        if (off <= Math.max(width, this.fitted.beam / 2) && this.heard(origin, r, ground)) snow(out, c, random)
        continue
      }
      let size = 0 // how far its footprint reaches from it
      if (r.outline) for (const [x, z] of r.outline) size = Math.max(size, Math.hypot(x - r.x, z - r.z))
      if (off > width + (range > size ? Math.asin(size / range) : Math.PI) || range + size < w.near || range - size >= w.far) continue
      const grazing = Math.atan2(origin.y - r.y, range)
      if (grazing > this.fitted.tilt || !visible(origin, r.x, r.y, r.z, ground)) continue
      const level = echo(r.kind, grazing, 'map')
      if (range >= w.near && range < w.far && off <= width) {
        const cell = c * ROWS + Math.floor((range - w.near) / depth)
        out[cell] = Math.max(out[cell], level)
      }
      if (!r.outline) continue
      const first = Math.max(0, Math.floor((range - size - w.near) / depth))
      const last = Math.min(ROWS - 1, Math.floor((range + size - w.near) / depth))
      for (let row = first; row <= last; row++) {
        const reach = w.near + (row + 0.5) * depth
        if (inside(w.x + sin * reach, w.z - cos * reach, r.outline)) out[c * ROWS + row] = Math.max(out[c * ROWS + row], level)
      }
    }
  }

  // drowned: whether a ship's jamming hides her: seen past it only inside the
  // range at which this radar's echo from her beats it, which goes with the
  // square of how far the radar sees, as burnthrough does.
  private drowned(own: { x: number; z: number }, r: Reflector): boolean {
    if (!r.hides) return false
    const seen = this.fitted.range / airframe(STANDARD).radar.range
    return Math.hypot(r.x - own.x, r.z - own.z) > r.hides * seen * seen
  }

  // heard: whether a jammer's noise reaches the antenna: over the earth's curve
  // and the ground between, and no steeper under the jet than it looks.
  private heard(own: { x: number; y: number; z: number }, r: Reflector, ground: Ground): boolean {
    return Math.atan2(own.y - r.y, Math.hypot(r.x - own.x, r.z - own.z)) <= this.fitted.tilt && visible(own, r.x, r.y, r.z, ground)
  }

  // sees: whether the radar sees a reflector inside reach and the azimuth
  // limit, above the antenna's gimbal under the jet, over the earth's curve
  // and the ground between, and not hidden by her own jamming.
  private sees(own: RadarOwn, r: Reflector, reach: number, limit: number, ground: Ground): boolean {
    const range = Math.hypot(r.x - own.x, r.z - own.z)
    if (range >= reach || Math.atan2(own.y - r.y, range) > this.fitted.tilt || this.drowned(own, r)) return false
    return Math.abs(geometry(own, r).azimuth) <= limit && visible(own, r.x, r.y, r.z, ground)
  }

  // moving: whether GMT sees a reflector move, toward or away from the radar
  // at CREEP or more.
  private moving(own: RadarOwn, r: Reflector): boolean {
    const dx = r.x - own.x
    const dz = r.z - own.z
    const range = Math.hypot(dx, dz) || 1
    return Math.abs(((r.vx ?? 0) * dx + (r.vz ?? 0) * dz) / range) >= CREEP
  }

  // reflect paints a reflector in the column being swept: brighter than the
  // ground under it, or a brick, one to each: in SEA a ship's out to SEA's
  // longest scale, in GMT a mover's.
  private reflect(own: RadarOwn, column: number, r: Reflector, reach: number, ground: Ground): void {
    if (!this.sees(own, r, reach, this.half(), ground)) return
    const range = Math.hypot(r.x - own.x, r.z - own.z)
    if ((this.mode === 'sea' && r.kind === 'ship' && range < SEA * NM) || (this.mode === 'gmt' && this.moving(own, r))) {
      const g = geometry(own, r)
      this.bricks = this.bricks.filter((b) => b.id !== r.id)
      this.bricks.push({ id: r.id, azimuth: g.azimuth, range, at: this.time, x: r.x, z: r.z, ...(this.mode === 'gmt' ? { vx: r.vx ?? 0, vz: r.vz ?? 0 } : {}) })
      return
    }
    const paint = this.painting()
    if (!paint) return
    const cell = column * ROWS + Math.min(ROWS - 1, Math.floor((range / reach) * ROWS))
    const level = paint === 'ta' ? rising(r.y - (range * range) / (2 * BENT), own.y) : echo(r.kind, Math.atan2(own.y - r.y, range), paint)
    this.cells[cell] = Math.max(this.cells[cell], level)
  }

  // lock tracks what a brick shows, where the brick put it: a mover in GMT
  // (GMTT), a ship in SEA.
  lock(id: number | string): boolean {
    const brick = this.bricks.find((b) => b.id === id)
    if (!brick || (this.mode !== 'gmt' && this.mode !== 'sea')) return false
    this.track = { id, kind: this.mode === 'gmt' ? 'gmtt' : 'sea', x: brick.x, z: brick.z, vx: brick.vx ?? 0, vz: brick.vz ?? 0, at: this.time }
    return true
  }

  // fix tracks a point on the ground (FTT), in MAP or SEA, which see what
  // stands still.
  fix(x: number, z: number): boolean {
    if (this.mode !== 'map' && this.mode !== 'sea') return false
    this.track = { id: null, kind: 'ftt', x, z, vx: 0, vz: 0, at: this.time }
    return true
  }

  // follow keeps the track on what it tracks, lost once the radar cannot see
  // it: past the gimbal or the earth's curve, behind higher ground, gone, and
  // a ship past SEA's longest scale, a mover past GMTT's reach or slower
  // along the line than CREEP.
  private follow(own: RadarOwn, ground: Ground, reflectors: Reflector[]): void {
    const t = this.track
    if (!t) return
    if (t.kind === 'ftt') {
      const point: Reflector = { id: '', x: t.x, y: ground.height(t.x, t.z) + 1, z: t.z, kind: 'post' }
      if (!this.sees(own, point, Infinity, this.fitted.gimbal, ground)) this.track = null
      else t.at = this.time
      return
    }
    const r = reflectors.find((q) => q.id === t.id)
    if (!r || !this.sees(own, r, t.kind === 'gmtt' ? GMTT : SEA * NM, this.fitted.gimbal, ground) || (t.kind === 'gmtt' && !this.moving(own, r))) {
      this.track = null
      return
    }
    this.track = { ...t, x: r.x, z: r.z, vx: r.vx ?? 0, vz: r.vz ?? 0, at: this.time }
  }
}

// share is how far a radar sees the target, as a share of the range at which it
// sees the standard fighter abeam: its aircraft's signature at the aspect it
// flies, and what it carries outside. The standard fighter is largest abeam (1)
// and smallest nose or tail on (0.8); one near a standstill has no aspect to
// read, and takes a middle value. The server's flight.Signature Share.
export function share(
  own: RadarOwn,
  target: RadarTarget,
  signature = reflected(target.aircraft),
  laden = target.laden ?? 0
): number {
  const seen = aspect(own, target, signature)
  return laden > 0 ? (seen ** 4 + laden / REFLECTOR) ** 0.25 : seen
}

function aspect(own: RadarOwn, target: RadarTarget, signature: { beam: number; nose: number; tail: number; still: number }): number {
  const speed = Math.hypot(target.vx, target.vy, target.vz)
  if (speed < 20) return signature.still
  const dx = (target.x - own.x)
  const dy = target.y - own.y
  const dz = (target.z - own.z)
  const d = Math.hypot(dx, dy, dz) || 1
  const along = (target.vx * dx + target.vy * dy + target.vz * dz) / (speed * d)
  return signature.beam * (1 - (along < 0 ? signature.nose : signature.tail) * Math.abs(along))
}

// burnthrough is the range inside which the radar sees the target past its own
// jammer: BURNTHROUGH for the standard fighter and its radar. The jamming comes
// one way and the echo there and back, so it goes with the square of the range
// the target is seen at. The server's burnthrough (hunt.go).
export function burnthrough(own: RadarOwn, target: RadarTarget): number {
  const standard = airframe(STANDARD)
  const seen = (airframe(own.aircraft).radar.range / standard.radar.range) * (share(own, target) / share(own, target, standard.signature, 0))
  return BURNTHROUGH * seen * seen
}

const EARTH = 6371000 // m, the earth's radius
const CLUTTER = 0.35 // how much of its range a target seen against the sea loses to the clutter behind it
const EDGE = 0.005 // rad: the band either side of the horizon over which the sea comes in behind a target

// clutter is how far this target is seen against the sea, 0 to 1: its line of
// sight runs below the horizon, so the sea is behind it. The horizon sits
// further below level the higher the jet flies (2.5° at 20,000 ft), and a
// distant target sits lower for the earth's curve, which the engine's frame
// has (earth.ts); a jet at the same height, or a little below it at long
// range, has the sky behind it.
export function clutter(
  own: RadarOwn,
  target: RadarTarget
): number {
  const across = Math.hypot(target.x - own.x, target.z - own.z)
  const below = Math.atan2(own.y - target.y, across) // how far below level the line of sight runs: the frame is level under the jet and the earth curved, so a distant target already sits lower for the curve
  const horizon = Math.acos(EARTH / (EARTH + Math.max(0, own.y)))
  const t = Math.min(1, Math.max(0, (below - horizon + EDGE) / (2 * EDGE)))
  return t * t * (3 - 2 * t)
}

// notched reports a target in the clutter notch: seen against the sea, with
// its own speed along the line of sight inside NOTCH, so its return shares the
// sea's doppler cell. With the sky behind it nothing competes with its return,
// however it flies. The bots' radar, the datalink and the AMRAAM's seeker use
// the same (world/games/air/round Notched).
export function notched(
  own: RadarOwn,
  target: RadarTarget
): boolean {
  if (clutter(own, target) <= 0.5) return false
  const x = (target.x - own.x)
  const y = target.y - own.y
  const z = (target.z - own.z)
  const range = Math.hypot(x, y, z)
  return (
    range < 1 ||
    Math.abs((target.vx * x + target.vy * y + target.vz * z) / range) <= NOTCH
  )
}

// jammed: his jammer drowns his echo, which it does beyond burnthrough. With
// notched, what starves a tracker of its fix.
function jammed(own: RadarOwn, target: RadarTarget): boolean {
  return !!target.jamming && geometry(own, target).range > burnthrough(own, target)
}

// fixes: whether a lock on the target takes a fix this step - inside the
// gimbal and the hold range, and neither drowned by his jammer nor in the
// notch: the conditions step() breaks or starves a lock on.
export function fixes(own: RadarOwn, target: RadarTarget): boolean {
  const g = geometry(own, target)
  if (Math.abs(g.azimuth) > airframe(own.aircraft).radar.gimbal || g.range > HOLD * detect_range(own, target)) return false
  return !jammed(own, target) && !notched(own, target)
}

// detect_range: how far this target paints at all, this look - the edge past
// which no look paints, where the radar's own range, scaled the same way, is
// where half of them do.
export function detect_range(
  own: RadarOwn,
  target: RadarTarget
): number {
  const look = 1 - CLUTTER * clutter(own, target) // look-down: sea clutter behind a target below the horizon
  return (airframe(own.aircraft).radar.range * share(own, target) * look) / HALF
}

// HALF is where paint_probability gives even odds, as a fraction of the
// detection edge.
const HALF = 0.55 + (0.45 * (0.97 - 0.5)) / (0.97 - 0.15)

// paint_probability: certain close in, fading toward the detection edge.
export function paint_probability(range: number, detection: number): number {
  if (range >= detection) return 0
  if (range < 0.55 * detection) return 0.97
  return (
    0.97 - (0.97 - 0.15) * ((range - 0.55 * detection) / (0.45 * detection))
  )
}

// pick resolves a cursor position onto the nearest candidate within the snap
// radius, in display-normalised space (azimuth over the shown half-width,
// range over the shown scale) — the fat-finger capture logic.
export function pick(
  candidates: { id: number | string; azimuth: number; range: number }[],
  azimuth: number,
  range: number,
  half: number,
  scale: number
): number | string | null {
  let best: number | string | null = null
  let closest = 0.14 // snap radius in normalised display space
  for (const c of candidates) {
    const n = Math.hypot(
      (c.azimuth - azimuth) / (2 * half),
      (c.range - range) / scale
    )
    if (n < closest) {
      closest = n
      best = c.id
    }
  }
  return best
}

export class Radar {
  mode: 'rws' | 'tws' = 'rws'
  sil = false // the radar's own silence: SIL on its page, or the knob at STBY
  emcon = false // the UFC's EMCON, which silences it whatever SIL says (NATOPS 2.13.5.2)
  unpowered = false // no ac power on the aircraft (engine.ts power_step, #116)
  testing = false // in initiated BIT (avionics.ts): the set is not doing its work
  surface = false // in the air-to-ground modes (the A/G master mode, for developers): the set leaves the air, as the APG-73 does one or the other
  picture = new Picture() // the air-to-ground modes' picture
  width = 0 // index into WIDTHS
  bars = 2 // index into BARS: four
  bar = 0 // the bar this sweep scans, 0 the top
  scale = 40 // display range, nmi
  sweep = 0 // antenna azimuth, rad relative to heading
  elevation = 0 // the antenna's elevation off the horizontal, rad — the pilot slews it to sanitise high or low (±60° gimbal)
  centre = { azimuth: 0, elevation: 0 } // where the scan volume points this step: the nose at the antenna's elevation, or in TWS the L&S
  direction = 1
  bricks: Brick[] = []
  tracks: Track[] = []
  latent: Track[] = [] // RWS's latent TWS (#325): trackfiles built from its paints in the background, aged as TWS's are, for the format to show under the cursor; no L&S, lock, shot or picture reads them
  ls: number | string | null = null // launch & steering trackfile (TWS)
  stt: number | string | null = null // the hard lock
  acm: 'bst' | 'vacq' | 'hacq' | 'lacq' | 'wacq' | 'gacq' = 'bst' // armed ACM condition, used by the acquire flow; HACQ in VACQ's place while the helmet slaves the radar, and HACQ or LACQ from BST (helmet.ts); GACQ commanded by selecting the gun (#334)
  auto = false // the ACM condition is commanded: the radar runs the cone itself and locks the first target in it, until deselected
  memory = 0 // seconds the STT has coasted without real data (0 = tracking); MEM shows past zero
  strobes: number[] = [] // azimuths of jamming emitters this step (#31): bearing-only spokes, range unknown
  time = 0
  fitted: Fitted = airframe().radar // the jet's own radar, taken up each step
  // breakReason: why the STT dropped THIS step - 'lost' (target gone), 'gimbal'
  // (past its gimbal off the nose), 'range' (past HOLD), 'jam' or 'notch' (starved
  // past MEMORY). null on every other step, including a SIL break: a debrief
  // can already see SIL directly on the Radar channel, so this vocabulary
  // stays scoped to breaks a pilot could not otherwise explain.
  breakReason: string | null = null

  // half: the effective azimuth half-width — TWS trades volume for trackfiles
  // and never scans the whole gimbal.
  half(): number {
    const w = Math.min(WIDTHS[this.width], this.fitted.gimbal)
    return this.mode === 'tws' ? Math.min(w, WIDTHS[1]) : w
  }

  // count: the bars actually scanned — TWS drops bars until a frame fits
  // FRAME, as it caps the width, so its trackfiles keep updating.
  count(): number {
    const asked = BARS[this.bars]
    if (this.mode !== 'tws') return asked
    const sweep = (2 * this.half()) / this.fitted.sweep
    let n = 1
    for (const b of BARS) if (b <= asked && b * sweep <= FRAME) n = b
    return n
  }

  // frame: seconds to scan the volume once, each bar swept once — how often
  // any one target can be looked at.
  frame(): number {
    return (this.count() * 2 * this.half()) / this.fitted.sweep
  }

  // coverage: the scan's half-height, rad — the bars stacked a beam apart
  // either side of the centre.
  coverage(): number {
    return (this.count() * this.fitted.beam) / 2
  }

  // beam: the elevation the antenna points at in search, rad: the bar it is
  // scanning, stacked a beam apart about the scan's centre, the top bar first
  // (#327).
  beam(): number {
    const count = this.count()
    const bar = this.bar < count ? this.bar : 0 // a bar past a narrowed count is the top one, as step() takes it
    return this.centre.elevation + ((count - 1) / 2 - bar) * this.fitted.beam
  }

  // aim points the scan: TWS centres it on the L&S trackfile, carried on from
  // its last fix, in azimuth and elevation, so the target stays in a volume
  // narrow enough to update it; otherwise the nose at the antenna's elevation.
  private aim(own: RadarOwn): void {
    const track =
      this.mode === 'tws' && this.ls != null
        ? this.tracks.find((t) => t.id === this.ls)
        : undefined
    if (!track) {
      this.centre = { azimuth: 0, elevation: this.elevation }
      return
    }
    const age = this.time - track.at
    const g = geometry(
      own,
      {
        x: track.x + track.vx * age,
        y: track.y + track.vy * age,
        z: track.z + track.vz * age,
      })
    const reach = this.fitted.gimbal - this.half() // the scan's edge stays inside the gimbal
    this.centre = {
      azimuth: Math.max(-reach, Math.min(reach, g.azimuth)),
      elevation: Math.max(-this.fitted.tilt, Math.min(this.fitted.tilt, g.elevation)),
    }
  }

  // silent: the radar is not transmitting, from its own silence, from EMCON or
  // for want of ac power (#116).
  silent(): boolean {
    return this.sil || this.emcon || this.unpowered || this.testing
  }

  // emitter: the wire truth of what this radar is doing — 0 silent, 1 search,
  // 2 STT. What the other side's RWR reacts to (#28).
  emitter(): 0 | 1 | 2 {
    return this.silent() ? 0 : this.stt != null ? 2 : 1
  }

  step(
    dt: number,
    own: RadarOwn,
    targets: RadarTarget[],
    random: () => number = Math.random
  ): void {
    this.time += dt
    this.fitted = airframe(own.aircraft).radar
    this.breakReason = null // this step's cause, if a hard lock breaks below; cleared every step like memory
    this.bricks = this.bricks.filter((b) => this.time - b.at < BRICK_AGE)
    this.tracks = this.tracks.filter(
      (t) => this.time - t.at < TRACK_AGE || t.id === this.stt
    )
    this.latent = this.latent.filter((t) => this.time - t.at < TRACK_AGE)
    if (
      this.ls != null &&
      this.stt == null &&
      !this.tracks.some((t) => t.id === this.ls)
    )
      this.ls = null
    // Jamming strobes (#31): a radiating emitter shows as a bearing-only
    // spoke whatever the radar is doing — the jam arrives whether or not
    // the sweep is pointed at it, and SIL and EMCON stop the transmitter, not
    // the receiver. A set without power or in its BIT receives nothing.
    this.strobes = []
    if (!this.unpowered && !this.testing)
      for (const t of targets) {
        if (!t.jamming) continue
        const g = geometry(own, t)
        this.strobes.push(g.azimuth)
      }
    if (this.surface) {
      // no air search, no trackfile and no lock while it works the ground: the
      // air picture is gone, not frozen, when the pilot comes back to A/A
      this.stt = null
      this.ls = null
      this.tracks = []
      this.latent = []
      this.bricks = []
      this.memory = 0
      this.auto = false
      if (this.silent()) this.picture.track = null // a silent set tracks nothing on the ground either
      return
    }
    this.picture.track = null // nor once it is back in the air
    if (this.silent()) {
      this.stt = null // a silent radar tracks nothing — the picture freezes and ages
      return
    }
    this.aim(own)
    if (this.stt != null) {
      const target = targets.find((t) => t.id === this.stt)
      const g = target ? geometry(own, target) : null
      if (!target || !g) {
        this.stt = null // broken lock: back to search; the last trackfile remembers
        this.memory = 0
        this.breakReason = 'lost'
        return
      }
      if (Math.abs(g.azimuth) > this.fitted.gimbal) {
        this.stt = null
        this.memory = 0
        this.breakReason = 'gimbal'
        return
      }
      if (g.range > HOLD * detect_range(own, target)) {
        this.stt = null
        this.memory = 0
        this.breakReason = 'range'
        return
      }
      // MEMORY (#31): a starved tracker coasts on the track's last state (no
      // fix), the display says MEM, and the lock drops if the condition
      // outlasts the window.
      const drowned = jammed(own, target)
      if (drowned || notched(own, target)) {
        this.memory += dt
        if (this.memory > MEMORY) {
          this.stt = null
          this.memory = 0
          this.breakReason = drowned ? 'jam' : 'notch' // the condition AT EXPIRY: the one that finally starved it, not whichever opened the window
        }
        return
      }
      this.memory = 0
      this.fix(target) // the antenna stays on the target: a continuous track, and nothing else painted
      return
    }
    this.memory = 0
    const half = this.half()
    const count = this.count()
    if (this.bar >= count) this.bar = 0
    // Each sweep scans one bar, top to bottom, and the antenna steps a bar at
    // every turn: one frame sweeps every bar once.
    const level = this.beam()
    let az = this.sweep + this.direction * this.fitted.sweep * dt
    let turned = false
    if (az > this.centre.azimuth + half) {
      az = this.centre.azimuth + half
      this.direction = -1
      turned = true
    }
    if (az < this.centre.azimuth - half) {
      az = this.centre.azimuth - half
      this.direction = 1
      turned = true
    }
    for (const target of targets) {
      const g = geometry(own, target)
      const off = g.elevation - level
      if (off <= -this.fitted.beam / 2 || off > this.fitted.beam / 2) continue // this bar's slice, half-open so a target on a seam is in one bar
      if (Math.abs(g.azimuth - this.centre.azimuth) > half) continue
      // Half-open interval (previous, current]: consecutive frames partition
      // the sweep exactly, so one crossing is one detection roll and never a
      // cluster of duplicates.
      if (
        (g.azimuth - this.sweep) * (g.azimuth - az) > 0 ||
        g.azimuth === this.sweep
      )
        continue
      const detection = detect_range(own, target)
      if (g.range >= detection) continue
      if (random() > paint_probability(g.range, detection)) continue
      if (this.mode === 'rws') {
        this.paint({
          id: target.id,
          azimuth: g.azimuth,
          range: g.range,
          at: this.time,
          x: target.x,
          z: target.z,
        })
        this.fix(target, this.latent) // the same paint opens or freshens its latent trackfile (#325)
      } else this.fix(target)
    }
    this.sweep = az
    if (turned) this.bar = (this.bar + 1) % count
  }

  // paint records an RWS brick, keeping at most TWO per target — the current
  // paint plus one dimming predecessor, the real format's low HITS history:
  // a mover shows motion, never a formation. Aging still clears both, so the
  // lone stale brick of a departed target (the honest RWS lesson) survives.
  private paint(brick: Brick): void {
    const mine = this.bricks.filter((b) => b.id === brick.id)
    if (mine.length >= 2) {
      const oldest = mine.reduce((a, b) => (a.at <= b.at ? a : b))
      this.bricks.splice(this.bricks.indexOf(oldest), 1)
    }
    this.bricks.push(brick)
  }

  // fix opens or freshens target's trackfile in files: the trackfiles, or RWS's
  // latent ones.
  private fix(target: RadarTarget, files: Track[] = this.tracks): void {
    const existing = files.find((t) => t.id === target.id)
    if (existing) {
      existing.x = target.x
      existing.y = target.y
      existing.z = target.z
      existing.vx = target.vx
      existing.vy = target.vy
      existing.vz = target.vz
      existing.at = this.time
      existing.hits++
    } else
      files.push({
        id: target.id,
        x: target.x,
        y: target.y,
        z: target.z,
        vx: target.vx,
        vy: target.vy,
        vz: target.vz,
        at: this.time,
        hits: 1,
      })
  }

  // designate climbs the ladder onto a track: in TWS the first designation
  // makes it the L&S, designating the L&S again commands STT; RWS (no
  // trackfiles) goes straight to STT. A silent radar cannot lock.
  designate(id: number | string): boolean {
    if (this.silent()) return false
    if (this.mode === 'tws' && this.stt == null && this.ls !== id) {
      this.ls = id
      return true
    }
    this.ls = id
    this.stt = id
    return true
  }

  // lock is the ACM acquisition: straight to STT whatever the search mode —
  // the cone found him, so there is no trackfile ladder to climb. A silent
  // radar cannot lock.
  lock(id: number | string): boolean {
    if (this.silent()) return false
    this.ls = id
    this.stt = id
    return true
  }

  // undesignate steps down: STT back to search (L&S kept), then the L&S, gone.
  undesignate(): void {
    if (this.stt != null) this.stt = null
    else this.ls = null
  }

  // slew moves the antenna's elevation by steps of 5°, held inside the
  // antenna's own gimbal.
  slew(direction: number): void {
    this.elevation = Math.max(
      -this.fitted.tilt,
      Math.min(
        this.fitted.tilt,
        this.elevation + Math.sign(direction) * ((5 * Math.PI) / 180)
      )
    )
  }
}

// boresight: does this mission arm the ACM boresight condition and search at
// ten miles, rather than the wide free-flight setup? A merge joust is the
// close-in visual arena from the first frame, so the radar acquires whatever
// the pilot points at instead of making him work a trackfile ladder.
//
// It depends on the mission's SHAPE and nothing else. It used to carry a
// `&& !MULTIPLAYER` term, which took the setup away from a multiplayer joust -
// the same fight, against a person instead of a bot - so nothing acquired for
// the pilot, the display sat on the 40 nm scale through a knife fight, and
// Enter fell through to a boresight cone that is empty whenever the opponent
// is not in front of you. The exclusion reads as caution about auto-locking
// the nearest of many aircraft in a furball, but the ACM modes ARE the furball
// tool: they exist for the visual arena and take whatever enters the cone,
// because the pilot's aim is the selection.
export function boresight(task: string, duel: string): boolean {
  return task === 'joust' && duel !== 'bvr'
}
