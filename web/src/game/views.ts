// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { MISSILES } from './missiles'
import { identity } from './stores'

// The views' options (#260, #263). A view's key pressed again steps its major
// option, and the same key with Shift its minor one: the HUD view's overlay
// and the weapon view's weapon are majors; the weapon view has no minor, its
// camera one place (#315). The engine keys, draws and saves them; this is what
// they are.

export interface Point {
  x: number
  y: number
  z: number
}

// ---- the HUD view's overlay
// What the HUD view draws over the world, from most to least: the SA panel
// with the edge display (the throttle, the status and caution lists, the
// stores counters), the edge display alone, the HUD with only its passing
// messages (the centre banners, the radio and chat lines, the coaching), and
// nothing but the world outside.
export const OVERLAYS = ['full', 'edge', 'clean', 'bare'] as const
export type Overlay = (typeof OVERLAYS)[number]

export type Part = 'panel' | 'edge' | 'messages' | 'symbology'

// overlay_next is the overlay after this one, the last going round to the first.
export function overlay_next(overlay: Overlay): Overlay {
  return OVERLAYS[(OVERLAYS.indexOf(overlay) + 1) % OVERLAYS.length]
}

// overlay_kept is the overlay a later flight opens with: any but the bare
// view, which would start it with no airspeed or gear on the screen, and is
// kept as the clean HUD.
export function overlay_kept(overlay: Overlay): Overlay {
  return overlay === 'bare' ? 'clean' : overlay
}

// overlay_load reads the saved overlay. A config from before it has only the
// SA panel's own switch, which the I key worked (#236), its displays from the
// cycle before that reading as on: the overlay with the panel, or without.
export function overlay_load(config: Record<string, unknown>): Overlay {
  const saved = config.overlay
  if (typeof saved === 'string' && (OVERLAYS as readonly string[]).includes(saved))
    return overlay_kept(saved as Overlay)
  const repeater = config.repeater
  return typeof repeater === 'string' &&
    ['sa', 'left', 'right', 'center', 'rwr'].includes(repeater)
    ? 'full'
    : 'edge'
}

// overlay_shows says whether the HUD view draws this part at this overlay.
export function overlay_shows(overlay: Overlay, part: Part): boolean {
  switch (part) {
    case 'panel':
      return overlay === 'full'
    case 'edge':
      return overlay === 'full' || overlay === 'edge'
    default:
      return overlay !== 'bare'
  }
}

// declutter_load reads the HUD's saved reject switch: NORM 0, REJ 1, REJ 2.
export function declutter_load(config: Record<string, unknown>): number {
  const saved = config.declutter
  return saved === 1 || saved === 2 ? saved : 0
}

// ring is the entry after current in order, the last going round to the
// first, and the first for one not in it.
export function ring<T>(order: readonly T[], current: T): T | undefined {
  if (!order.length) return undefined
  return order[(order.indexOf(current) + 1) % order.length]
}

// ---- the weapon view
// HOLD is how long the view stays on a weapon that has gone, in seconds of the
// world's time: a hit's fireball, its debris and its soot last five to six.
export const HOLD = 5

// A fire control's forecast for one of its rounds in flight (#309): seconds
// left until its seeker goes active and until it arrives, -1 for either it
// never comes to (world round.Predict).
export interface Countdown {
  active: number
  impact: number
}

// countdown words a forecast for the view's caption as the Hornet's
// post-launch cue does (#309): the seconds to active while the seeker has yet
// to go active, then the seconds to go, and nothing once the forecast arrival
// has passed or without a forecast. The datalink only talks to the round, so
// this, and never the seeker's state, is what a pilot knows of it. ACT and TTG
// are the HUD's own legends, untranslated like SHOOT.
export function countdown(forecast: Countdown | null | undefined): string {
  if (!forecast) return ''
  if (forecast.active > 0) return Math.ceil(forecast.active) + ' ACT'
  if (forecast.impact > 0) return Math.ceil(forecast.impact) + ' TTG'
  return ''
}

// spent says a round has flown its whole battery (#310): its guidance and
// fuse are dead, and it falls on harmless. It is read from the time of flight
// alone, which the pilot knows, against how long its missile's battery serves
// (missiles.ts), never from the round's own state.
export function spent(weapon: { name?: string; age: number }): boolean {
  const id = identity(weapon.name)
  const battery = id === undefined ? undefined : MISSILES[id]?.battery
  return battery !== undefined && weapon.age >= battery
}

// A weapon of the pilot's in flight. key names it while it flies; age is how
// long it has flown, which orders the launches; aim is what it guides on (its
// target, or a decoy that has drawn it), null for nothing: what the camera
// frames. track is where the radar's trackfile has the jet it was fired at
// while the radar still holds it, and forecast the fire control's countdown
// for it (#309): what the caption and its box show. name is its designation.
export interface Flying {
  key: string
  age: number
  position: Point
  velocity: Point
  aim: Point | null
  track?: Point | null
  forecast?: Countdown | null
  name?: string
}

// The weapon watched: its last state, the world time it went (null while it
// flies), and the view to return to.
export interface Watch extends Flying {
  ended: number | null
  back: string
}

// launches orders the weapons by launch, the oldest first.
function launches(list: readonly Flying[]): Flying[] {
  return [...list].sort((a, b) => b.age - a.age)
}

// standing ranks a weapon for the view to take up (#312), from what the
// cockpit knows of it: 0 one still expected to arrive, an AIM-120 whose
// forecast arrival is yet to come or a round with no forecast and its
// endurance left; 1 an AIM-120 the fire control forecasts a miss for (-1), or
// whose forecast arrival has passed (0); 2 one past its endurance, falling
// harmless. Never the seeker's state, as with the caption (#309).
function standing(weapon: Flying): number {
  if (spent(weapon)) return 2
  if (weapon.forecast && !(weapon.forecast.impact > 0)) return 1
  return 0
}

// foremost is the weapon the view takes up (#312): the oldest of those still
// expected to arrive, the one nearest its end; failing any, the oldest
// forecast to miss; then the oldest spent. The oldest outright would be a
// round that missed and flies on to the end of its battery.
export function foremost(list: readonly Flying[]): Flying | undefined {
  let best: Flying | undefined
  for (const weapon of launches(list)) if (!best || standing(weapon) < standing(best)) best = weapon
  return best
}

// newer is the weapon launched after the one named key, the newest going
// round to the oldest, and the foremost when key is not flying.
export function newer(list: readonly Flying[], key: string): Flying | undefined {
  const order = launches(list)
  const at = order.findIndex((f) => f.key === key)
  return at < 0 ? foremost(list) : order[(at + 1) % order.length]
}

export function watch_on(flying: Flying, back: string): Watch {
  return { ...flying, ended: null, back }
}

// follow carries the watch one frame on at world time now: the weapon's new
// state while it flies; held where it went for HOLD seconds once it has gone;
// then the foremost weapon still flying, or null for the view to go back to.
// A key flying again younger than the watch is a new weapon in the old one's
// place (a pool slot reused), not the one watched.
export function follow(
  watch: Watch,
  list: readonly Flying[],
  now: number
): Watch | null {
  const same = watch.ended === null
    ? list.find((f) => f.key === watch.key && f.age + 0.5 >= watch.age)
    : undefined
  if (same) return { ...same, ended: null, back: watch.back }
  if (watch.ended === null) return { ...watch, ended: now }
  if (now - watch.ended < HOLD) return watch
  const next = foremost(list)
  return next ? watch_on(next, watch.back) : null
}

// retake is the watch after a replay's seek: the weapon watched, at its state
// at the new time, while it flies then; else the foremost flying then; else null.
// follow cannot tell a seek back, which makes the weapon younger, from a pool
// slot reused, and the world time its hold counts in stands still while a
// replay is paused.
export function retake(watch: Watch, list: readonly Flying[]): Watch | null {
  const same = list.find((f) => f.key === watch.key) ?? foremost(list)
  return same ? watch_on(same, watch.back) : null
}

// The camera's distances, in metres: behind the weapon and above the line it
// flies (#315), which sets the weapon some 6 degrees below a look on what it
// goes for and keeps its flame (a 3.2 m glow at the nozzle) off that look's
// centre; and how far it stands back from where a weapon went, so the burst
// is in front of it rather than around it.
export const BEHIND = 25
export const RISE = 2.5
export const BACK = 60

function along(a: Point, b: Point): Point | null {
  const x = b.x - a.x,
    y = b.y - a.y,
    z = b.z - a.z,
    d = Math.hypot(x, y, z)
  return d > 1e-6 ? { x: x / d, y: y / d, z: z / d } : null
}

function step(p: Point, d: Point, s: number): Point {
  return { x: p.x + d.x * s, y: p.y + d.y * s, z: p.z + d.z * s }
}

// heading is the way the weapon looks: at what it guides on, else along its
// flight path.
function heading(watch: Flying): Point {
  const toward = watch.aim && along(watch.position, watch.aim)
  if (toward) return toward
  return along({ x: 0, y: 0, z: 0 }, watch.velocity) ?? { x: 1, y: 0, z: 0 }
}

// vantage is the camera's eye and the point it looks at, the horizon kept
// level by the caller, and the point a zoom holds still on the screen (#308):
// behind the weapon and above its line, looking at what it goes for, or along
// its path with nothing, the weapon in the foreground below the centre and in
// frame through the endgame and the burst (#315), the zoom held on it or on
// where it went. The eye cannot stand on the line from the weapon to its aim,
// where the weapon and its flame would cover what it goes for.
export function vantage(watch: Watch): { eye: Point; look: Point; anchor: Point } {
  const d = heading(watch),
    look = watch.aim ?? step(watch.position, d, 1000)
  let eye = step(step(watch.position, d, -BEHIND), { x: 0, y: 1, z: 0 }, RISE)
  if (watch.ended !== null) {
    const back = along(eye, look)
    if (back) eye = step(eye, back, -BACK)
  }
  return { eye, look, anchor: watch.position }
}

// foreground is how far ahead, m, a view from a cockpit starts to be drawn: `least`,
// which holds the depth of what is far, or just short of the nearest ground the view
// takes in, `height` m under an eye that sits low. fall is how far a metre along the
// view, up it and to its right each goes down or up; field is the view's height,
// radians, and aspect its width over that.
export function foreground(height: number, fall: { along: number; up: number; right: number }, field: number, aspect: number, least: number): number {
  const steep = fall.along + Math.tan(field / 2) * (Math.abs(fall.up) + aspect * Math.abs(fall.right))
  return steep <= 0 ? least : Math.min(least, Math.max(0.3, (0.9 * height) / steep))
}

// anchored is the point to look at from eye so that a zoom of magnification
// (the image's scale against 1x) holds anchor where it sits on the screen at
// 1x looking at look (#308): the scene grows about the weapon rather than
// about the screen's centre, which would carry the weapon off the frame. On a
// pinhole camera a point at angle a off the line of sight sits at tan(a) over
// the tangent of the half-field, so the look turns toward the anchor until the
// anchor is atan(tan(a) / magnification) off it, in the plane of the two.
export function anchored(eye: Point, look: Point, anchor: Point, magnification: number): Point {
  const u = along(eye, look),
    w = along(eye, anchor)
  if (!u || !w || magnification === 1) return look
  const a = Math.acos(Math.min(1, Math.max(-1, u.x * w.x + u.y * w.y + u.z * w.z)))
  if (a < 1e-9) return look
  const b = Math.atan(Math.tan(a) / magnification),
    s = Math.sin(a),
    p = Math.sin(a - b) / s,
    q = Math.sin(b) / s,
    reach = Math.hypot(look.x - eye.x, look.y - eye.y, look.z - eye.z)
  return step(eye, { x: w.x * p + u.x * q, y: w.y * p + u.y * q, z: w.z * p + u.z * q }, reach)
}
