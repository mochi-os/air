// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The views' options (#260, #263). A view's key pressed again steps its major
// option, and the same key with Shift its minor one: the HUD view's overlay is
// the first, the weapon view's weapon and the camera's place about it the
// second. The engine keys, draws and saves them; this is what they are.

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

// Where the camera stands: behind the weapon with it in the foreground, on it
// looking where it goes, or beyond what it goes for, looking back at it. The
// view opens behind it (#298): from on it the weapon itself is never in
// frame, and a target ten miles off is too small to see.
export const VANTAGES = ['behind', 'weapon', 'target'] as const
export type Vantage = (typeof VANTAGES)[number]

export function vantage_next(vantage: Vantage): Vantage {
  return ring(VANTAGES, vantage) ?? 'behind'
}

export function vantage_load(config: Record<string, unknown>): Vantage {
  const saved = config.vantage
  return typeof saved === 'string' && (VANTAGES as readonly string[]).includes(saved)
    ? (saved as Vantage)
    : 'behind'
}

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

// ENDURANCE is how long each round flies, by its designation, as known before
// the shot (#310): the AIM-120's thermal battery (world round.go Battery) and
// the AIM-9M's life (launch_missile in engine.ts).
export const ENDURANCE: Readonly<Record<string, number>> = {
  'AIM-120C': 100,
  'AIM-9M': 20,
}

// spent says a round has flown its whole endurance (#310): its guidance and
// fuse are dead, and it falls on harmless. It is read from the time of flight
// alone, which the pilot knows, never from the round's own state.
export function spent(weapon: { name?: string; age: number }): boolean {
  const life = ENDURANCE[weapon.name ?? '']
  return life !== undefined && weapon.age >= life
}

// A weapon of the pilot's in flight. key names it while it flies; age is how
// long it has flown, which orders the launches; aim is what it guides on (its
// target, or a decoy that has drawn it), null for nothing, and motion that
// point's velocity where it is known: what the camera frames. track is where
// the radar's trackfile has the jet it was fired at while the radar still holds
// it, and forecast the fire control's countdown for it (#309): what the
// caption and its box show. name is its designation.
export interface Flying {
  key: string
  age: number
  position: Point
  velocity: Point
  aim: Point | null
  motion?: Point | null
  track?: Point | null
  forecast?: Countdown | null
  name?: string
}

// The weapon watched: its last state, the world time it went (null while it
// flies), the view to return to, and whether the camera has closed in on its
// nose for the endgame (closing).
export interface Watch extends Flying {
  ended: number | null
  back: string
  close?: boolean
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
  return { ...flying, ended: null, back, close: false }
}

// CLOSE is how many seconds before it arrives the view from behind a weapon
// moves onto its nose for the endgame (#298); it goes back only once the
// arrival is LEAVE seconds off, so a closure that wavers about CLOSE does not
// swap the camera to and fro.
export const CLOSE = 3
export const LEAVE = 4

// arrival is the seconds until the weapon reaches what it guides on at the rate
// it closes now: Infinity with nothing to guide on or the range opening.
export function arrival(flying: Flying): number {
  const aim = flying.aim
  if (!aim) return Infinity
  const x = aim.x - flying.position.x,
    y = aim.y - flying.position.y,
    z = aim.z - flying.position.z,
    d = Math.hypot(x, y, z)
  if (d < 1e-6) return 0
  const m = flying.motion ?? { x: 0, y: 0, z: 0 }
  const rate = ((flying.velocity.x - m.x) * x + (flying.velocity.y - m.y) * y + (flying.velocity.z - m.z) * z) / d
  return rate > 0 ? d / rate : Infinity
}

// closing is whether a weapon in flight frames the endgame on its nose: inside
// CLOSE seconds of arrival, held to LEAVE once there. One that has gone keeps
// the framing it had (follow), so the burst is seen from where the endgame
// stood.
export function closing(watch: Watch): boolean {
  return arrival(watch) < (watch.close ? LEAVE : CLOSE)
}

// framing is the vantage the camera stands at this frame: on the weapon's nose
// in the endgame when the pilot watches from behind it; a pilot who chose the
// view from on it or from its target keeps it.
export function framing(vantage: Vantage, watch: Watch): Vantage {
  return vantage === 'behind' && watch.close ? 'weapon' : vantage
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
  if (same) {
    const next: Watch = { ...same, ended: null, back: watch.back, close: watch.close }
    return { ...next, close: closing(next) }
  }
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

// The camera's distances, in metres: behind the weapon and above the line, and
// beyond its target; and how far it stands back from where a weapon went, so
// the burst is in front of it rather than around it.
export const BEHIND = 15
export const RISE = 3
export const BEYOND = 30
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

// vantage_place is the camera's eye and the point it looks at, the horizon
// kept level by the caller, and the point a zoom holds still on the screen
// (#308): the weapon, or where it went, in the view from behind it, which
// frames it in the foreground below what it goes for; null where the look
// already falls on it (from its target) or the view is its own (on it). With
// no aim, the view from the target is the view from behind.
export function vantage_place(
  vantage: Vantage,
  watch: Watch
): { eye: Point; look: Point; anchor: Point | null } {
  const d = heading(watch),
    look = watch.aim ?? step(watch.position, d, 1000)
  let eye: Point
  let toward = look
  let anchor: Point | null = null
  if (vantage === 'target' && watch.aim) {
    eye = step(step(watch.aim, d, BEYOND), { x: 0, y: 1, z: 0 }, RISE * 2)
    toward = watch.position
  } else if (vantage === 'weapon') {
    eye = step(watch.position, d, 2) // just ahead of its own nose
  } else {
    eye = step(step(watch.position, d, -BEHIND), { x: 0, y: 1, z: 0 }, RISE)
    anchor = watch.position
  }
  if (watch.ended !== null) {
    const back = along(eye, toward)
    if (back) eye = step(eye, back, -BACK)
  }
  return { eye, look: toward, anchor }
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
