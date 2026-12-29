// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Su-57's head-up display (claude/plans/air-su57.md, Cockpit), in Russian or in
// English. Its layout is measured on Zvezda's film of Sukhoi's own bench and
// simulator (part 3), whose field fills the 30 by 20 degrees published for a wide
// Russian one. As on Russia's fighters the horizon and the pitch scale stay upright
// and the jet's own shape banks over them, at a scale of their own: only the nose's
// cross, the flight path, the target's ring and the weapon's aim lie on the world.
// The films show no missile's symbols: the range scale, the shot cues and the
// search lines are guessed after the Su-27's.
//
// Pure: the engine says how the jet stands and gives a pen. Places are the tangents
// of angles off the jet's nose, x to starboard and y up, so the engine lays them on
// the glass over the world and cuts them at FIELD's edges.

import { long, write } from './su57-letters'
import { compass, mode, rise, store, word, type State } from './su57-screens'

const D = Math.PI / 180
const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)
const t = (degrees: number) => Math.tan(degrees * D)

// SYMBOL is how far under the nose the jet's shape stands, degrees: the
// simulator's frames put it 5 to 6 under the nose's cross, and the bench's 3.7 by
// the glass's edges. FIELD is what the glass can show, tangents.
const SYMBOL = -4.5
export const FIELD = { left: t(-15), right: t(15), bottom: t(-15.3), top: t(4.7) }

// LEGIBLE says how the HUD view enlarges it (Symbols): most of its figures' height,
// and the jet's shape, which stays put.
export const LEGIBLE = { letter: t(0.6), middle: t(SYMBOL) }

// Place is where something in the world lies: tangents off the nose.
export interface Place { x: number; y: number }
// Sight is what the head-up display reads beside the screens' own state.
export interface Sight {
  path: Place | null // the way the jet flies; null where it is too slow to have one
  thrust: number // the lever: a share of full dry thrust, and past 1 in reheat, to 2
  phase: 'takeoff' | 'landing' | null // with the wheels down
  target: Place | null // the chosen contact
  aim: Place | null // where the missile's seeker looks, or where the gun's rounds will be
}

// Pen draws one line through points, x and y in turn, in tangents.
export type Pen = (points: number[]) => void

const WORDS = { takeoff: ['ВЗЛ', 'T/O'], landing: ['ПОС', 'LDG'], load: ['ny', 'G'], seconds: ['с', 's'], reheat: ['ПФ', 'AB'], dry: ['М', 'MIL'] } as const

// draw puts one frame of it. The pen draws it scale times larger than life about
// LEGIBLE's middle, so what lies on the world is brought in by as much and keeps its place.
export function draw(pen: Pen, s: State, seen: Sight, scale = 1): void {
  const world = (p: Place): Place => ({ x: p.x / scale, y: LEGIBLE.middle + (p.y - LEGIBLE.middle) / scale })
  const sight = { ...seen, path: seen.path && world(seen.path), target: seen.target && world(seen.target), aim: seen.aim && world(seen.aim) }, nose = world({ x: 0, y: 0 })
  const russian = s.language === 'ru', say = (key: keyof typeof WORDS) => WORDS[key][russian ? 0 : 1]
  // line and text take degrees from the jet's shape, which fix the symbols on the glass
  const line = (...points: number[]) => pen(points.map((v, i) => (i % 2 ? t(SYMBOL + v) : t(v))))
  const text = (words: string, x: number, y: number, size: number, align: 'left' | 'centre' | 'right' = 'left') => {
    const start = x - long(words) * size * { left: 0, centre: 0.5, right: 1 }[align]
    write(words, size, (points) => line(...points.map((v, i) => (i % 2 ? y - size / 2 + v : start + v))))
  }
  const box = (x: number, y: number, w: number, h: number) => line(x - w / 2, y - h / 2, x + w / 2, y - h / 2, x + w / 2, y + h / 2, x - w / 2, y + h / 2, x - w / 2, y - h / 2)
  // arc and mark lie on the world: about a place, radius in degrees, bearings clockwise from the top
  const arc = (at: Place, radius: number, from = 0, to = 360) => {
    const steps = Math.max(2, Math.ceil(Math.abs(to - from) / 12))
    pen(Array.from({ length: steps + 1 }, (_, i) => (from + ((to - from) * i) / steps) * D).flatMap((way) => [at.x + t(radius) * Math.sin(way), at.y + t(radius) * Math.cos(way)]))
  }
  const mark = (at: Place, ...points: number[]) => pen(points.map((v, i) => (i % 2 ? at.y : at.x) + v * D))
  const fight = s.mode === 'near_air' || s.mode === 'far_air' || s.mode === 'intercept', chosen = s.contacts.find((k) => k.chosen)

  // the heading, tens of degrees
  line(-3.35, 7.5, 3.35, 7.5)
  line(0, 7.9, 0, 6.7)
  const now = compass(s.heading), first = Math.ceil((s.heading / D - 19.5) / 5)
  for (let i = first; i * 5 <= s.heading / D + 19.5; i++) {
    const x = (i * 5 - s.heading / D) * 0.17
    line(x, 7.5, x, i % 2 ? 7.72 : 7.82)
    if (i % 2 === 0 && Math.abs(x) < 2.95 && Math.abs(x) > 0.2) text(String((((i / 2) % 36) + 36) % 36).padStart(2, '0'), x, 8.35, 0.6, 'centre')
  }
  if (Math.abs(now / 10 - Math.round(now / 10)) < 0.12) text(String(Math.round(now / 10) % 36).padStart(2, '0'), (Math.round(now / 10) * 10 - now) * 0.17, 8.35, 0.6, 'centre')

  // the speed and the height, each under the one asked for in its box
  if (s.command.speed !== null) {
    box(-6.45, 7.5, 2.5, 1.04)
    text(String(Math.round(s.command.speed * 3.6)), -5.45, 7.5, 0.6, 'right')
  }
  text(String(Math.round(s.airspeed * 3.6)), -5.4, 6.55, 0.7, 'right')
  text(`${word(s, 'mach')}${s.mach.toFixed(2)}`, -5.4, 5.6, 0.6, 'right') // i18n-format-ok: the jet's own display
  if (s.command.altitude !== null) {
    box(5.8, 7.7, 2.3, 0.98)
    text(String(Math.round(s.command.altitude)), 6.7, 7.7, 0.6, 'right')
  }
  text(String(Math.round(s.altitude / 10) * 10), 7.2, 6.75, 0.7, 'right')
  if (s.radar !== null) text(`${s.radar < 100 ? Math.round(s.radar) : Math.round(s.radar / 10) * 10}${russian ? 'Р' : 'R'}`, 7.8, 5.85, 0.55, 'right')
  if (sight.phase || s.mode === 'near_air') {
    text(`α ${(s.alpha / D).toFixed(1)}`, -5.4, 4.6, 0.55, 'right') // i18n-format-ok: the jet's own display
    text(`${say('load')} ${s.load.toFixed(1)}`, -5.4, 3.75, 0.55, 'right') // i18n-format-ok: the jet's own display
  }

  // the pitch scale and the horizon on it, and the jet's shape banked over them
  const pitch = s.pitch / D, level = (v: number) => (v - pitch) * 0.1235
  for (let v = Math.ceil((pitch - 27) / 5) * 5; v <= pitch + 27; v += 5) {
    line(3.7, level(v), v % 10 ? 4.3 : 4.7, level(v))
    if (v % 10 === 0) text(String(v), 5.0, level(v), 0.5)
  }
  if (Math.abs(level(0)) < 3.4) line(-3.6, level(0), 3.6, level(0))
  const [sin, cos] = [Math.sin(s.roll), Math.cos(s.roll)]
  const bank = (...points: number[]) => line(...points.map((v, i) => (i % 2 ? v * cos - points[i - 1] * sin : v * cos + points[i + 1] * sin)))
  for (const a of [-1, 1]) {
    bank(a * 0.33, 0, a * 0.95, 0, a * 1.13, -0.35, a * 1.31, 0, a * 2.86, 0)
    for (const angle of [30, 60]) line(a * 2.9 * Math.cos(angle * D), -2.9 * Math.sin(angle * D), a * 3.3 * Math.cos(angle * D), -3.3 * Math.sin(angle * D))
  }
  bank(0, 0.5, 0, 1.95)
  line(-0.06, 0, 0.06, 0)
  line(0, -2.9, 0, -3.3)

  // the climb, m/s
  for (const v of [-30, -20, -10, -5, 0, 5, 10, 20, 30]) {
    const [x, y] = [7.75 + 1.5 * Math.sin(rise(v)), 1.5 * Math.cos(rise(v))]
    line(x - 0.05, y, x + 0.05, y)
  }
  const climb = rise(s.climb)
  line(7.75, 0, 7.75 + 1.4 * Math.sin(climb), 1.4 * Math.cos(climb))
  text(String(Math.round(Math.abs(s.climb))), 7.6, s.climb < 0 ? -2.2 : 2.2, 0.5, 'centre')

  // the lever, and where the route goes
  const lever = 0.5 + 1.9 * within(sight.thrust / 2, 0, 1)
  line(-7.35, 2.4, -7.55, 2.4, -7.55, 0.5, -7.35, 0.5)
  line(-7.75, lever, -7.35, lever)
  if (sight.thrust >= 0.99) text(say(sight.thrust > 1.01 ? 'reheat' : 'dry'), -8.2, 1.45, 0.65, 'right')
  if (s.steer) {
    const { number, range, time, off } = s.steer, far = `${range < 995 ? (range / 1000).toFixed(1) : Math.round(range / 1000)} ${word(s, 'kilometres')}` // i18n-format-ok: the jet's own display
    if (time < 1000) text(`${Math.round(time)}${say('seconds')}`, -8, 0, 0.5, 'right')
    text(`${word(s, 'waypoint')} ${number}`, -8.2, -4.85, 0.55, 'right')
    if (!fight) text(far, -6.35, -5.8, range < 99_500 ? 0.6 : 0.5, 'right') // three figures, clear of the mode's words
    if (!fight && !sight.phase) {
      line(-5.7, -5.85, -5.7, -6.2, 5.7, -6.2, 5.7, -5.85)
      for (let i = -14; i <= 14; i++) line(i * 0.38, -6.2, i * 0.38, i % 5 ? -6.03 : -5.85)
      for (let i = -3; i <= 3; i++) text(i ? (Math.abs(i) / 2).toFixed(1) : '0', i * 1.9, -5.5, 0.42, 'centre') // i18n-format-ok: the jet's own display
      const x = within(off / 1000, -1.5, 1.5) * 3.8
      line(x, -6.28, x - 0.25, -6.7, x + 0.25, -6.7, x, -6.28)
    }
  }
  if (sight.phase) text(say(sight.phase), -8.2, -4, 0.65, 'right')
  text(mode(s), -10.4, -5.8, 0.65)

  // what lies on the world: the nose's cross, and the way the jet flies
  mark(nose, -0.28, -0.28, 0.28, 0.28)
  mark(nose, -0.28, 0.28, 0.28, -0.28)
  if (sight.path) {
    arc(sight.path, 0.48)
    mark(sight.path, 0, 0.48, 0, 1.1)
    for (const a of [-1, 1]) mark(sight.path, a * 0.48, 0, a * 1.1, 0)
  }
  const surface = s.mode === 'far_surface' || s.mode === 'near_surface'
  if (!fight && !surface && !(s.weapon === 'gun' && s.armed)) return

  // the weapon and how many are left
  if (s.weapon) {
    text(store(s, s.weapon), 7.6, -4.85, 0.6, 'right')
    text(String(s.weapon === 'gun' ? s.gun : s.rounds.filter((r) => r.name === s.weapon).length), 7.6, -5.8, 0.65, 'right')
    if (!s.armed) line(4.2, -5.3, 7.8, -5.3) // struck through while the master switch is off
  }
  if (surface && s.weapon !== 'gun') {
    if (s.launch) text(word(s, 'launch'), 0, -4.6, 0.9, 'centre')
    return
  }
  if (sight.aim && s.weapon) {
    if (s.weapon === 'gun') {
      arc(sight.aim, 0.35)
      mark(sight.aim, -0.06, 0, 0.06, 0)
    } else arc(sight.aim, 1.6)
  }
  if (!chosen || !sight.target) {
    // the close fight's upright search: what crosses between these is taken
    if (s.mode === 'near_air' && s.scan.on) for (const a of [-1.5, 1.5]) pen([t(a) / scale, FIELD.bottom, t(a) / scale, FIELD.top])
    return
  }
  // the target's ring, held at the glass's edge while the target is off it: its hand
  // goes round with the range as a clock's, 12 km to a turn
  const far = Math.hypot(chosen.north, chosen.east, chosen.altitude - s.altitude), edge = t(1.5)
  const at = { x: within(sight.target.x, FIELD.left + edge, FIELD.right - edge), y: within(sight.target.y, FIELD.bottom + edge, FIELD.top - edge) }
  const off = at.x !== sight.target.x || at.y !== sight.target.y
  if (off) {
    const way = Math.atan2(sight.target.x - at.x, sight.target.y - at.y)
    mark(at, 0.4 * Math.sin(way), 0.4 * Math.cos(way), 1.3 * Math.sin(way), 1.3 * Math.cos(way))
    arc(at, 0.4)
  } else {
    arc(at, 1.2)
    for (const way of [0, 90, 180, 270]) mark(at, 1.2 * Math.sin(way * D), 1.2 * Math.cos(way * D), 0.75 * Math.sin(way * D), 0.75 * Math.cos(way * D))
    mark(at, -0.05, 0, 0.05, 0)
    if (!chosen.ranged) return // the infrared sensor has its way alone
    const turn = Math.min(far / 12000, 1) * 360
    if (turn < 360) {
      arc(at, 1.05, 0, turn)
      mark(at, 0.85 * Math.sin(turn * D), 0.85 * Math.cos(turn * D), 1.35 * Math.sin(turn * D), 1.35 * Math.cos(turn * D))
    }
    const words = far < 99500 ? (far / 1000).toFixed(1) : String(Math.round(far / 1000)), size = 0.55 // i18n-format-ok: the jet's own display
    const start = at.x - (long(words) * size * D) / 2
    write(words, size * D, (points) => pen(points.map((v, i) => (i % 2 ? at.y + 1.4 * D + v : start + v))))
  }
  if (!chosen.ranged || !s.zone || s.zone.most <= 0 || s.weapon === 'gun') return
  // the range: the target's mark on a scale that ends a quarter past the longest shot
  const top = s.zone.most * 1.25, up = (m: number) => -3.6 + 7.2 * within(m / top, 0, 1)
  line(-4.9, -3.6, -4.9, 3.6)
  for (const m of [s.zone.least, s.zone.sure, s.zone.most]) line(-4.9, up(m), m === s.zone.sure ? -4.35 : -4.55, up(m))
  const y = up(far)
  line(-5.35, y + 0.22, -4.98, y, -5.35, y - 0.22)
  if (!s.armed) return
  if (far < s.zone.least) {
    // too close: break away
    line(-2.6, -2.6, 2.6, 2.6)
    line(-2.6, 2.6, 2.6, -2.6)
    text(word(s, 'close'), 0, -4.6, 0.9, 'centre')
  } else if (far < s.zone.most) text(word(s, 'launch'), 0, -4.6, 0.9, 'centre')
}
