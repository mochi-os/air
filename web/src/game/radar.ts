// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A/A radar (#30): the APG-73 at game fidelity - a swept beam over truth
// positions with probabilistic paints, but real emission STATES: SIL, RWS
// (anonymous bricks), TWS (trackfiles), STT (one continuous track, the loudest
// thing a victim's RWR hears). Angles radians, ranges metres, azimuths relative
// to own heading.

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
}
export type RadarOwn = { x: number; y: number; z: number; heading: number }
export type Brick = {
  id: number | string
  azimuth: number
  range: number
  at: number
  x: number // where the paint put the target, for the SA page's plan view
  z: number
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

const SWEEP = 1.31 // antenna sweep rate, rad/s (~75°/s)
const BEAM = 0.0576 // one bar's height, rad (3.3°): the APG-65/73's beam
export const TILT = 1.047 // antenna elevation gimbal, rad (±60°)
export const FRAME = 2.5 // s: the longest frame TWS scans, so each trackfile is looked at least this often
// The EW pieces (#31): a jammer outside burnthrough or a target inside the
// clutter notch (notched: against the sea, too slow along the line of sight)
// starves the tracker, so the STT goes to MEMORY and breaks if the condition
// outlasts the window.
const BURNTHROUGH = 9000 // m — inside this the skin echo beats the jammer
const NOTCH = 60 // m/s — radial speed under this sits in the clutter gate
const MEMORY = 4 // s — how long a track survives on memory before the lock drops
const BASE = 55 * NM // beam-aspect range at which half the looks paint the game's one fighter, 44 nm nose-on: the APG-65/73's published 40-50 nm against a fighter
const BRICK_AGE = 12 // seconds an RWS paint stays on the format
const TRACK_AGE = 8 // seconds a TWS trackfile survives without a fresh paint
export const GIMBAL = 1.222 // STT gimbal limit off the nose, rad (±70°)
const HOLD = 1.15 // STT holds a lock out to this multiple of detection range

export const WIDTHS = [1.222, 0.785, 0.349] // selectable azimuth half-widths: ±70°, ±45°, ±20°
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
  if (off > GIMBAL) return null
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

// The ground picture (#24): the A/G radar's MAP and SEA modes, as the DCS F/A-18C
// guide gives them - NATOPS's public edition leaves them out. MAP paints the
// ground's returns in eight levels over a PPI sector, the jet at its foot and the
// range scale at its top; SEA filters the sea's clutter for ships and small
// islands, showing a ship as a brick it can track. Both sweep the antenna across
// the sector, painting each column of the picture as the beam crosses it.
export const SWATHS = [60, 45, 22.5, 10].map((d) => (d * Math.PI) / 180) // the sector's half-widths: the guide's 120°, 90°, 45° and 20°
export const SEA = 80 // SEA's longest range scale, nmi (MAP's is SCALES's 160)
export const COLUMNS = 64 // the picture's columns across the sector
export const ROWS = 64 // and its rows up the range scale
export const LEVELS = 8 // the picture's intensities, 0 dark (the guide's eight)
const BENT = (4 / 3) * 6371000 // the effective earth a radar's horizon bends round, m: four thirds of the real one, for the atmosphere's refraction

// horizon: how far a radar at height sees a top standing at top, m, both over
// the sea: the two distances to the horizon of the four-thirds earth.
export function horizon(height: number, top = 0): number {
  return Math.sqrt(2 * BENT * Math.max(0, height)) + Math.sqrt(2 * BENT * Math.max(0, top))
}

export type Area = 'sea' | 'land' | 'smooth' // the ground under a cell: smooth is a runway or apron
export type Reflector = {
  id: number | string
  x: number
  y: number // its top's height over the sea, m
  z: number
  kind: 'building' | 'post' | 'ship'
}

// echo: the level a return paints at in mode, at the grazing angle the beam
// meets the ground at. MAP: the sea a low clutter, the land brighter as the
// beam steepens, a runway dark (smooth ground throws the beam on, not back),
// buildings, masts and ships bright. SEA filters the sea out, leaving the
// land faint; a ship is its brick, not a return.
export function echo(kind: Area | Reflector['kind'], grazing: number, mode: 'map' | 'sea'): number {
  if (mode === 'sea') return kind === 'building' ? 3 : kind === 'land' || kind === 'post' ? 2 : kind === 'smooth' ? 1 : 0
  if (kind === 'sea') return grazing > 0.35 ? 2 : 1
  if (kind === 'land') return grazing > 0.35 ? 5 : grazing > 0.09 ? 4 : 3
  if (kind === 'smooth') return 0
  return kind === 'post' ? 6 : 7
}

// swept: whether the antenna crossed azimuth stepping from one azimuth to the
// next, half-open (from, to] so one crossing paints once.
function swept(azimuth: number, from: number, to: number): boolean {
  return (azimuth - from) * (azimuth - to) <= 0 && azimuth !== from
}

export class Picture {
  mode: 'map' | 'sea' = 'map'
  width = 0 // index into SWATHS
  scale = 20 // display range, nmi
  sweep = 0 // antenna azimuth, rad relative to heading
  direction = 1
  cells = new Uint8Array(COLUMNS * ROWS) // the levels painted, a column (left to right) of ROWS (out from the jet) after another
  bricks: Brick[] = [] // SEA's ships
  track: { id: number | string; x: number; z: number; at: number } | null = null // the ship SEA tracks, where it last saw her
  time = 0

  half(): number {
    return SWATHS[this.width]
  }
  scales(): number[] {
    return this.mode === 'sea' ? SCALES.filter((s) => s <= SEA) : SCALES
  }
  // clear forgets the picture and the bricks: what was painted at another
  // mode, width or scale is in the wrong place now.
  clear(): void {
    this.cells.fill(0)
    this.bricks = []
  }
  // swap changes MAP for SEA and back, keeping the scale inside the new mode's.
  swap(): void {
    this.mode = this.mode === 'map' ? 'sea' : 'map'
    const scales = this.scales()
    if (!scales.includes(this.scale)) this.scale = scales[scales.length - 1]
    this.track = null
    this.clear()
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

  // step sweeps the antenna on: each column it crosses is painted afresh from
  // area (what the ground is at a point), out to the range scale, the radar's
  // horizon and the antenna's gimbal under the jet, with the reflectors in it
  // painted over; in SEA a ship it crosses leaves a brick. own is the jet, its
  // y its height over the sea. A tracked ship is followed every step, and lost
  // past the gimbal, SEA's longest scale or the horizon.
  step(dt: number, own: RadarOwn, area: (x: number, z: number) => Area, reflectors: Reflector[], random: () => number = Math.random): void {
    this.time += dt
    this.bricks = this.bricks.filter((b) => this.time - b.at < BRICK_AGE)
    const half = this.half()
    const reach = this.scale * NM
    const from = Math.max(-half, Math.min(half, this.sweep)) // a narrower sector chosen brings the antenna inside it
    let to = from + this.direction * SWEEP * dt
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
    for (let c = 0; c < COLUMNS; c++) {
      const azimuth = -half + (c + 0.5) * span
      if (!swept(azimuth, from, to)) continue
      for (let row = 0; row < ROWS; row++) this.cells[c * ROWS + row] = this.sample(own, azimuth, ((row + 0.5) * reach) / ROWS, area, random)
      for (const r of columns[c]) this.reflect(own, c, r, reach)
    }
    this.sweep = to
    if (this.track) {
      const id = this.track.id
      const ship = reflectors.find((r) => r.id === id)
      if (!ship || !this.sees(own, ship, SEA * NM, GIMBAL)) this.track = null
      else this.track = { id, x: ship.x, z: ship.z, at: this.time }
    }
  }

  // sample is the level a cell's ground paints at: dark past the horizon or
  // under the antenna's gimbal, speckled in MAP as a real return is.
  private sample(own: RadarOwn, azimuth: number, range: number, area: (x: number, z: number) => Area, random: () => number): number {
    if (range > horizon(own.y)) return 0
    const grazing = Math.atan2(own.y, range)
    if (grazing > TILT) return 0
    const b = own.heading + azimuth
    const level = echo(area(own.x + Math.sin(b) * range, own.z - Math.cos(b) * range), grazing, this.mode)
    if (this.mode !== 'map' || level === 0) return level
    const n = random()
    return Math.max(0, Math.min(LEVELS - 1, level + (n < 0.15 ? -1 : n > 0.9 ? 1 : 0)))
  }

  // sees: whether the radar sees a reflector inside reach and the azimuth limit,
  // over the horizon and above the antenna's gimbal under the jet.
  private sees(own: RadarOwn, r: Reflector, reach: number, limit: number): boolean {
    const ground = Math.hypot(r.x - own.x, r.z - own.z)
    if (ground >= reach || ground > horizon(own.y, r.y)) return false
    if (Math.atan2(own.y - r.y, ground) > TILT) return false
    return Math.abs(geometry(own, r).azimuth) <= limit
  }

  // reflect paints a reflector in the column being swept: brighter than the
  // ground under it, or in SEA a ship's brick, one to a ship.
  private reflect(own: RadarOwn, column: number, r: Reflector, reach: number): void {
    if (!this.sees(own, r, reach, this.half())) return
    const ground = Math.hypot(r.x - own.x, r.z - own.z)
    if (this.mode === 'sea' && r.kind === 'ship') {
      const g = geometry(own, r)
      this.bricks = this.bricks.filter((b) => b.id !== r.id)
      this.bricks.push({ id: r.id, azimuth: g.azimuth, range: ground, at: this.time, x: r.x, z: r.z })
      return
    }
    const cell = column * ROWS + Math.min(ROWS - 1, Math.floor((ground / reach) * ROWS))
    this.cells[cell] = Math.max(this.cells[cell], echo(r.kind, Math.atan2(own.y - r.y, ground), this.mode))
  }

  // lock tracks the ship a SEA brick shows, where the brick put her.
  lock(id: number | string): boolean {
    const brick = this.bricks.find((b) => b.id === id) // bricks are SEA's alone: MAP paints its ships
    if (!brick) return false
    this.track = { id, x: brick.x, z: brick.z, at: this.time }
    return true
  }
}

// aspect_factor scales detection by the target's aspect: a beam-on fighter is
// the biggest reflector (1.0), nose/tail the smallest (0.8). A near-stationary
// target has no meaningful aspect — middle value.
export function aspect_factor(
  own: RadarOwn,
  target: RadarTarget
): number {
  const speed = Math.hypot(target.vx, target.vy, target.vz)
  if (speed < 20) return 0.85
  const dx = (target.x - own.x)
  const dy = target.y - own.y
  const dz = (target.z - own.z)
  const d = Math.hypot(dx, dy, dz) || 1
  const along = Math.abs(
    (target.vx * dx + target.vy * dy + target.vz * dz) / (speed * d)
  )
  return 1 - 0.2 * along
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

// jammed: his jammer drowns his echo, which it does beyond BURNTHROUGH. With
// notched, what starves a tracker of its fix.
export function jammed(own: RadarOwn, target: RadarTarget): boolean {
  return !!target.jamming && geometry(own, target).range > BURNTHROUGH
}

// fixes: whether a lock on the target takes a fix this step - inside the
// gimbal and the hold range, and neither drowned by his jammer nor in the
// notch: the conditions step() breaks or starves a lock on.
export function fixes(own: RadarOwn, target: RadarTarget): boolean {
  const g = geometry(own, target)
  if (Math.abs(g.azimuth) > GIMBAL || g.range > HOLD * detect_range(own, target)) return false
  return !jammed(own, target) && !notched(own, target)
}

// detect_range: how far this target paints at all, this look - the edge past
// which no look paints, where BASE, scaled the same way, is the range at
// which half of them do.
export function detect_range(
  own: RadarOwn,
  target: RadarTarget
): number {
  const look = 1 - CLUTTER * clutter(own, target) // look-down: sea clutter behind a target below the horizon
  return (BASE * aspect_factor(own, target) * look) / HALF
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
  picture = new Picture() // the air-to-ground modes' MAP and SEA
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
  // breakReason: why the STT dropped THIS step - 'lost' (target gone), 'gimbal'
  // (past ±70° off the nose), 'range' (past HOLD), 'jam' or 'notch' (starved
  // past MEMORY). null on every other step, including a SIL break: a debrief
  // can already see SIL directly on the Radar channel, so this vocabulary
  // stays scoped to breaks a pilot could not otherwise explain.
  breakReason: string | null = null

  // half: the effective azimuth half-width — TWS trades volume for trackfiles
  // and never scans the full ±70°.
  half(): number {
    const w = WIDTHS[this.width]
    return this.mode === 'tws' ? Math.min(w, WIDTHS[1]) : w
  }

  // count: the bars actually scanned — TWS drops bars until a frame fits
  // FRAME, as it caps the width, so its trackfiles keep updating.
  count(): number {
    const asked = BARS[this.bars]
    if (this.mode !== 'tws') return asked
    const sweep = (2 * this.half()) / SWEEP
    let n = 1
    for (const b of BARS) if (b <= asked && b * sweep <= FRAME) n = b
    return n
  }

  // frame: seconds to scan the volume once, each bar swept once — how often
  // any one target can be looked at.
  frame(): number {
    return (this.count() * 2 * this.half()) / SWEEP
  }

  // coverage: the scan's half-height, rad — the bars stacked a beam apart
  // either side of the centre.
  coverage(): number {
    return (this.count() * BEAM) / 2
  }

  // beam: the elevation the antenna points at in search, rad: the bar it is
  // scanning, stacked a beam apart about the scan's centre, the top bar first
  // (#327).
  beam(): number {
    const count = this.count()
    const bar = this.bar < count ? this.bar : 0 // a bar past a narrowed count is the top one, as step() takes it
    return this.centre.elevation + ((count - 1) / 2 - bar) * BEAM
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
    const reach = GIMBAL - this.half() // the scan's edge stays inside the gimbal
    this.centre = {
      azimuth: Math.max(-reach, Math.min(reach, g.azimuth)),
      elevation: Math.max(-TILT, Math.min(TILT, g.elevation)),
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
      if (this.silent()) this.picture.track = null // a silent set tracks no ship either
      return
    }
    this.picture.track = null // nor a ship once it is back in the air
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
      if (Math.abs(g.azimuth) > GIMBAL) {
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
    let az = this.sweep + this.direction * SWEEP * dt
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
      if (off <= -BEAM / 2 || off > BEAM / 2) continue // this bar's slice, half-open so a target on a seam is in one bar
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
  // ±60° antenna gimbal.
  slew(direction: number): void {
    this.elevation = Math.max(
      -TILT,
      Math.min(
        TILT,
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
