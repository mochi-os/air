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

// Where the camera stands: on the weapon looking where it goes, behind it with
// the weapon in the foreground, or beyond what it goes for, looking back at it.
export const VANTAGES = ['weapon', 'behind', 'target'] as const
export type Vantage = (typeof VANTAGES)[number]

export function vantage_next(vantage: Vantage): Vantage {
  return ring(VANTAGES, vantage) ?? 'weapon'
}

export function vantage_load(config: Record<string, unknown>): Vantage {
  const saved = config.vantage
  return typeof saved === 'string' && (VANTAGES as readonly string[]).includes(saved)
    ? (saved as Vantage)
    : 'weapon'
}

// A weapon of the pilot's in flight. key names it while it flies; age is how
// long it has flown, which orders the launches; aim is what it guides on (its
// target, or a decoy that has drawn it), null for nothing.
export interface Flying {
  key: string
  age: number
  position: Point
  velocity: Point
  aim: Point | null
}

// The weapon watched: its last state, the world time it went (null while it
// flies) and the view to return to.
export interface Watch extends Flying {
  ended: number | null
  back: string
}

// launches orders the weapons by launch, the oldest first.
function launches(list: readonly Flying[]): Flying[] {
  return [...list].sort((a, b) => b.age - a.age)
}

// oldest is the weapon flying longest, the one nearest its end.
export function oldest(list: readonly Flying[]): Flying | undefined {
  return launches(list)[0]
}

// newer is the weapon launched after the one named key, the newest going
// round to the oldest, and the oldest when key is not flying.
export function newer(list: readonly Flying[], key: string): Flying | undefined {
  const order = launches(list)
  const at = order.findIndex((f) => f.key === key)
  return at < 0 ? order[0] : order[(at + 1) % order.length]
}

export function watch_on(flying: Flying, back: string): Watch {
  return { ...flying, ended: null, back }
}

// follow carries the watch one frame on at world time now: the weapon's new
// state while it flies; held where it went for HOLD seconds once it has gone;
// then the oldest weapon still flying, or null for the view to go back to.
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
  const next = oldest(list)
  return next ? watch_on(next, watch.back) : null
}

// retake is the watch after a replay's seek: the weapon watched, at its state
// at the new time, while it flies then; else the oldest flying then; else null.
// follow cannot tell a seek back, which makes the weapon younger, from a pool
// slot reused, and the world time its hold counts in stands still while a
// replay is paused.
export function retake(watch: Watch, list: readonly Flying[]): Watch | null {
  const same = list.find((f) => f.key === watch.key) ?? oldest(list)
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
// kept level by the caller. With no aim, the view from the target is the view
// from behind.
export function vantage_place(
  vantage: Vantage,
  watch: Watch
): { eye: Point; look: Point } {
  const d = heading(watch),
    look = watch.aim ?? step(watch.position, d, 1000)
  let eye: Point
  let toward = look
  if (vantage === 'target' && watch.aim) {
    eye = step(step(watch.aim, d, BEYOND), { x: 0, y: 1, z: 0 }, RISE * 2)
    toward = watch.position
  } else if (vantage === 'weapon') {
    eye = step(watch.position, d, 2) // just ahead of its own nose
  } else {
    eye = step(step(watch.position, d, -BEHIND), { x: 0, y: 1, z: 0 }, RISE)
  }
  if (watch.ended !== null) {
    const back = along(eye, toward)
    if (back) eye = step(eye, back, -BACK)
  }
  return { eye, look: toward }
}
