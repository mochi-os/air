// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A ship's condition (claude/plans/air-defences.md, Damage): what the core, or a
// match's server, says has become of her, read, kept as it changes, written into a
// recording and read back out of one. What is drawn from it is damage.ts's.

// The least a region burns for it to be drawn alight
export const ALIGHT = 0.05
const HOLES = 64
const NAMES = 64
const COUNTS = 256
const KEYS = 4096 // more than an hour's, at one a second

export const AFLOAT = 0
export const DISABLED = 1 // a carrier out of action
export const SUNK = 2 // lost, and going down
export const UNDER = 3 // the sea is over all of her

// Harm is one region's: how far it is wrecked, alight and flooded, 0 to 1
export interface Harm {
  wreck: number
  fire: number
  flooding: number
}

// Key is how she lies at a time on the session's clock: the sea, in her own frame,
// stands at sink + trim·x + list·z, so trim is bow down and list starboard down
export type Key = [time: number, sink: number, trim: number, list: number]

export interface Condition {
  ship: number // hers in the core's fleet
  status: number
  since: number // when it came to that, on the session's clock
  by: number // the slot of the pilot whose hit brought it to that, -1 for nobody
  hits: number
  way: number // the share of her best speed she has left
  holes: [x: number, z: number, radius: number][] // in her decks
  out: string[] // what her regions hold that no longer works
  closed: string[] // the catapults, wires, runs and spots nothing may use
  heeled: boolean
  regions: Harm[] // in the order of her file's
  lie: Key[]
  counts: [slot: number, hits: number, disabled: number, sunk: number][] // what each player has done to her
}

const number = (v: unknown, low: number, high: number, other: number): number => (typeof v === 'number' && Number.isFinite(v) ? Math.min(high, Math.max(low, v)) : other)
const rows = (v: unknown, size: number, most: number): number[][] =>
  Array.isArray(v) ? v.slice(0, most).filter((r): r is number[] => Array.isArray(r) && r.length >= size && r.slice(0, size).every((n) => typeof n === 'number' && Number.isFinite(n))) : []
const names = (v: unknown): string[] => (Array.isArray(v) ? v.slice(0, NAMES).filter((n): n is string => typeof n === 'string' && n.length > 0 && n.length <= 64) : [])

// read takes a condition as it comes from the core or over the network, or null for
// something that is none: every number is brought within what it can be
export function read(value: unknown): Condition | null {
  if (!value || typeof value !== 'object') return null
  const v = value as Record<string, unknown>
  if (!Number.isInteger(v.ship) || (v.ship as number) < 0) return null
  const status = number(v.status, AFLOAT, UNDER, AFLOAT)
  return {
    ship: v.ship as number,
    status: Math.round(status),
    since: number(v.since, -1e9, 1e9, 0),
    by: Number.isInteger(v.by) ? (v.by as number) : -1,
    hits: number(v.hits, 0, 1e6, 0),
    way: number(v.way, 0, 1, 1),
    holes: rows(v.holes, 3, HOLES).map(([x, z, radius]) => [number(x, -400, 400, 0), number(z, -100, 100, 0), number(radius, 0, 30, 0)]),
    out: names(v.out),
    closed: names(v.closed),
    heeled: v.heeled === true,
    regions: rows(v.regions, 3, 256).map(([wreck, fire, flooding]) => ({ wreck: number(wreck, 0, 1, 0), fire: number(fire, 0, 1, 0), flooding: number(flooding, 0, 1, 0) })),
    lie: rows(v.lie, 4, KEYS)
      .map(([time, sink, trim, list]): Key => [time, number(sink, -50, 500, 0), number(trim, -20, 20, 0), number(list, -20, 20, 0)])
      .sort((a, b) => a[0] - b[0]),
    counts: rows(v.counts, 4, COUNTS).map(([slot, hits, disabled, sunk]) => [slot, hits, disabled, sunk]),
  }
}

// merge is her condition after a change: all of the newer but her lie, of which a
// change brings only the keys added since the last
export function merge(last: Condition | null, next: Condition): Condition {
  if (!last?.lie.length) return next
  const from = next.lie.length ? next.lie[0][0] : Infinity
  return { ...next, lie: [...last.lie.filter((k) => k[0] < from), ...next.lie].slice(-KEYS) }
}

// lies is how she lies at a time: level before the first key, between two as far
// from one to the other as the time is, and as the last has her after it
export function lies(lie: Key[], time: number): { sink: number; trim: number; list: number } {
  if (!lie.length || time < lie[0][0]) return { sink: 0, trim: 0, list: 0 }
  let low = 0
  let high = lie.length - 1
  while (low < high) {
    const middle = (low + high + 1) >> 1
    if (lie[middle][0] <= time) low = middle
    else high = middle - 1
  }
  const a = lie[low]
  const b = lie[low + 1]
  const f = b && b[0] > a[0] ? (time - a[0]) / (b[0] - a[0]) : 0
  const at = (i: number) => a[i] + (b ? (b[i] - a[i]) * f : 0)
  return { sink: at(1), trim: at(2), list: at(3) }
}

// ridden is how a recorded ship lies at a time: a smooth curve through the samples,
// which are a second apart while the waves carry her up and down in eight or more
export function ridden(lie: Key[], time: number): { sink: number; trim: number; list: number } {
  const n = lie.length
  let low = 0
  let high = n - 1
  while (low < high) {
    const middle = (low + high + 1) >> 1
    if (lie[middle][0] <= time) low = middle
    else high = middle - 1
  }
  const a = lie[low]
  const b = lie[low + 1]
  if (!b || time <= a[0]) return { sink: a[1], trim: a[2], list: a[3] }
  const span = b[0] - a[0]
  const f = (time - a[0]) / span
  const g = 1 - f
  const before = lie[low - 1] ?? a
  const after = lie[low + 2] ?? b
  const at = (i: number) => {
    const u = ((b[i] - before[i]) / (b[0] - before[0])) * span
    const v = ((after[i] - a[i]) / (after[0] - a[0])) * span
    return g * g * (1 + 2 * f) * a[i] + f * f * (1 + 2 * g) * b[i] + g * g * f * u - f * f * g * v
  }
  return { sink: at(1), trim: at(2), list: at(3) }
}

// rode is a recorded ship's own lies, sample by sample, none in a recording made
// before the waves moved her
export function rode(frames: readonly { time: number; properties: Record<string, string> }[]): Key[] {
  const out: Key[] = []
  for (const { time, properties } of frames) {
    const [sink, trim, list] = (properties.Lie ?? '').split('|').map(Number)
    if (properties.Lie && [sink, trim, list].every(Number.isFinite)) out.push([time, sink, trim, list])
  }
  return out
}

// Lean is how far she is raised over the sea at her own origin, and the turn from
// her frame to a level one with her bow the same way (x to the bow, y up, z to
// starboard)
export interface Lean {
  rise: number
  turn: { x: number; y: number; z: number; w: number }
}

// lean is the pose a lie gives her: the sea's plane in her frame made level
export function lean({ sink, trim, list }: { sink: number; trim: number; list: number }): Lean {
  const l = Math.hypot(1, trim, list)
  const up = [-trim / l, 1 / l, -list / l]
  const f = Math.hypot(1 - up[0] * up[0], up[0] * up[1], up[0] * up[2])
  const bow = [(1 - up[0] * up[0]) / f, (-up[0] * up[1]) / f, (-up[0] * up[2]) / f]
  const side = [bow[1] * up[2] - bow[2] * up[1], bow[2] * up[0] - bow[0] * up[2], bow[0] * up[1] - bow[1] * up[0]]
  // the three are the rows of the turn's matrix, whose quaternion is
  const w = Math.sqrt(1 + bow[0] + up[1] + side[2]) / 2 // up never turns past level, so this is never near nothing
  return { rise: -sink / l, turn: { w, x: (side[1] - up[2]) / (4 * w), y: (bow[2] - side[0]) / (4 * w), z: (up[0] - bow[1]) / (4 * w) } }
}

// turned is a point of hers in the level frame over the sea: her origin's own place
// taken as 0, 0
export function turned(l: Lean, [x, y, z]: readonly number[]): [number, number, number] {
  const { x: a, y: b, z: c, w } = l.turn
  const tx = 2 * (b * z - c * y)
  const ty = 2 * (c * x - a * z)
  const tz = 2 * (a * y - b * x)
  return [x + w * tx + b * tz - c * ty, y + w * ty + c * tx - a * tz + l.rise, z + w * tz + a * ty - b * tx]
}

// dark is whether her lights and radio aids are dead: lost, or without power
export function dark(c: Condition | null): boolean {
  return !!c && (c.status >= SUNK || c.out.includes('machinery'))
}

// shut is whether she takes and launches no one: out of action, lost or heeled over
export function shut(c: Condition | null): boolean {
  return !!c && (c.status >= DISABLED || c.heeled)
}

// Toll is what one pilot has done to the ships, each kind counted by itself: carriers
// he put out of action, carriers and destroyers he sank, and his hits on the ships he
// did neither to
export interface Toll {
  disabled: number
  carriers: number
  destroyers: number
  hits: number
}

export function toll(conditions: Iterable<Condition>, slot: number, carrier: (ship: number) => boolean): Toll {
  const out = { disabled: 0, carriers: 0, destroyers: 0, hits: 0 }
  for (const c of conditions)
    for (const [who, hits, disabled, sunk] of c.counts) {
      if (who !== slot) continue
      if (disabled) out.disabled++
      if (sunk) out[carrier(c.ship) ? 'carriers' : 'destroyers']++
      if (!disabled && !sunk) out.hits += hits
    }
  return out
}

// Blaze is when a region was set alight and when it burnt out, on whatever clock its
// changes are timed by: before all time for a fire already burning when she was first
// heard of, and never for one still alight
export interface Blaze {
  lit: number
  dark: number
}

// kindle carries each region's fire over a change at a time. Without a last
// condition she was first heard of as she is, unless fresh says it is her first harm
export function kindle(blazes: Blaze[], next: Condition, time: number, fresh: boolean): Blaze[] {
  return next.regions.map((r, i) => {
    const was = blazes[i] ?? { lit: Infinity, dark: -Infinity }
    const alight = was.lit <= time && was.dark > time
    if (r.fire >= ALIGHT) return alight ? was : { lit: fresh ? time : -Infinity, dark: Infinity }
    return alight ? { lit: was.lit, dark: time } : was
  })
}

// blown is the regions that went up between two conditions: wrecked much further at
// one blow than any single hit wrecks one
export function blown(last: Condition | null, next: Condition): number[] {
  return next.regions.flatMap((r, i) => (r.wreck - (last?.regions[i]?.wreck ?? 0) >= 0.5 ? [i] : []))
}

// written is a condition for a recording: the lie's keys after a time only, each
// timed from the sample it is written on, so that the reader needs no clock but the
// recording's
export function written(c: Condition, after: number, now: number): string {
  const tidy = (v: number, places: number) => Math.round(v * 10 ** places) / 10 ** places
  return JSON.stringify({
    ...c,
    since: tidy(c.since - now, 1),
    regions: c.regions.map((r) => [r.wreck, r.fire, r.flooding]),
    lie: c.lie.filter((k) => k[0] > after).map(([time, sink, trim, list]) => [tidy(time - now, 2), tidy(sink, 2), tidy(trim, 4), tidy(list, 4)]),
  })
}

// Change is a ship's condition from a time in a recording on
export interface Change {
  time: number
  condition: Condition
  blazes: Blaze[]
}

// changes reads the conditions a recording's samples of a ship carry, each whole,
// its times on the recording's clock
export function changes(frames: readonly { time: number; properties: Record<string, string> }[]): Change[] {
  const out: Change[] = []
  let text = ''
  for (const { time, properties } of frames) {
    const now = properties.Condition ?? ''
    if (!now || now === text) continue
    text = now
    let heard: Condition | null = null
    try {
      heard = read(JSON.parse(now))
    } catch {
      /* a line cut short says nothing */
    }
    if (!heard) continue
    const next = { ...heard, since: heard.since + time, lie: heard.lie.map(([t, ...rest]): Key => [t + time, ...rest]) }
    const last = out[out.length - 1]
    out.push({ time, condition: merge(last?.condition ?? null, next), blazes: kindle(last?.blazes ?? [], next, time, !!last || time > frames[0].time) })
  }
  return out
}

// changed is the change that holds at a time, or null before the first
export function changed(list: Change[], time: number): Change | null {
  let found: Change | null = null
  for (const c of list) {
    if (c.time > time) break
    found = c
  }
  return found
}
