// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Garmin GDU 1060 with the G500H TXi's software: the map side at the left and the
// flight display at the right of one screen, two knobs under it, one to a side, and the
// power key. What a finger, a knob or a key does goes from here to the page it is on.
// (190-01717-10 Rev U, 1-3, 1-9 to 1-23, 2-2 to 2-6.)

import type { Kit } from '../chart'
import { clamp, type Context, line, within } from '../paint'
import type { Suite, World } from '../suite'
import { find, holding, type Layout, draw as paint, touch as finger, touching } from '../touch'
import { follow } from '../chart'
import { along, change, match, watch } from './controls'
import { advise, alerted, CHOICES, ENTRIES, forget, listen, MENUS, paged, QUESTIONS, shortcut, zoom } from './pages'
import { options, rise, start, starting } from './power'
import { primary } from './primary'
import { choose as guide, reach } from './rose'
import { clear, fresh as made, type Half, open, type Room, shut, type Unit, wide } from './state'
import { steady } from './steady'
import { accept, choice, type Entry, keypad, question, turns } from './windows'

export type { Unit } from './state'
export const WIDE = 1280, HIGH = 768 // the face in dots
export const fresh = (s: Suite, w: World): Unit => { void w; return made(s) }
export { start } from './power'
// still lets go of whatever is held, touched or open, as the unit goes off and as it comes on.
function still(u: Unit): void { Object.assign(u, { held: [], finger: null, borrowed: false, control: { which: 'heading', used: u.clock, open: false }, pattern: null }); for (const p of [u.map, u.flight]) { clear(p); p.touching = touching() } }
// anew starts it. Its setup is kept, but not minimums, nor a reference speed changed for one flight (3-32, 3-45).
function anew(u: Unit, s: Suite): void {
  start(u)
  u.compensation = null
  s.minimum = { ...s.minimum, kind: 'off', stage: 'waiting' }
  for (const v of s.profile.speeds) if (u.setup.speeds[v.label]) u.setup.speeds[v.label].speed = v.speed
}
// power is the aircraft's supply coming and going. The unit starts by itself as the supply comes, with its setup kept,
// and stays off with it on where its own key put it off (2-2, 2-6).
export function power(u: Unit, s: Suite, on: boolean): void {
  if (u.supplied === on) return
  u.supplied = on
  still(u)
  if (on) anew(u, s); else u.power = { stage: 'off', since: u.clock }
}
// brightness is how strongly the glass shines, from dark at nought to one: its own light follows the cabin's, by as much more or less as the pilot has set.
export const brightness = (u: Unit): number => (!u.supplied || u.power.stage === 'off' ? 0 : clamp(1 + u.setup.light, DIMMEST, 1))
const DIMMEST = 0.05 // the least it can be set to, so that it can still be found

const room = (u: Unit, s: Suite, w: World, k: Kit, half: Half): Room => ({ u, s, w, k, p: u[half], wide: half === 'map' ? wide(u) : WIDE - wide(u) })
// entered is the keypad open on a side, if one is on top.
function entered(r: Room): Entry | null {
  const name = r.p.windows[r.p.windows.length - 1]
  if (!name?.startsWith('entry:')) return null
  const [which, ...detail] = name.slice(6).split('/')
  return ENTRIES[which]?.(r, detail.join('/')) ?? null
}
function windowed(r: Room, half: Half, name: string): Layout | null {
  const [kind, rest] = [name.slice(0, name.indexOf(':')), name.slice(name.indexOf(':') + 1)], [which, ...more] = rest.split('/'), detail = more.join('/')
  if (kind === 'menu') return MENUS[half][which]?.(r, detail) ?? null
  if (kind === 'choice') return CHOICES[which] ? choice(r, CHOICES[which](r, detail)) : null
  if (kind === 'entry') return ENTRIES[which] ? keypad(r, ENTRIES[which](r, detail)) : null
  return QUESTIONS[which] ? question(r, QUESTIONS[which](r, detail)) : null
}
// layout is a side as it stands: its page, the windows opened over it one on another, and an alert's window over all.
export function layout(r: Room, half: Half): Layout {
  const under = half === 'map' ? paged(r) : primary(r)
  let last = under
  for (const name of r.p.windows) { const next = windowed(r, half, name); if (!next) continue; last.over = next; last = next }
  const alert = half === 'map' ? alerted(r) : null
  if (alert) last.over = alert
  return under
}
const whole = (u: Unit): boolean => u.power.stage !== 'running'
// first is the page it starts with, over the whole glass.
export const first = (u: Unit, s: Suite, w: World, k: Kit): Layout => starting({ ...room(u, s, w, k, 'flight'), wide: WIDE })

export function step(u: Unit, s: Suite, w: World, seconds: number): void {
  u.clock += seconds
  for (const h of u.held) {
    const time = u.clock - h.since
    if (h.done || h.turned) continue
    if (h.key === 'left' && time > 1) { u.borrowed = !u.borrowed; h.done = true } // the left knob goes over to the flight display, and back (1-21)
    if (h.key === 'power' && time > 4 && u.power.stage !== 'off') { u.power = { stage: 'off', since: u.clock }; h.done = true }
  }
  if (u.power.stage === 'off') return
  rise(u, s, w)
  const f = s.flight
  if (!f.grounded) { u.flown += seconds; u.extreme.least = Math.min(u.extreme.least, f.load); u.extreme.most = Math.max(u.extreme.most, f.load) }
  watch(u, s, w)
  steady(u, s)
  forget(u, s)
  listen(u)
  advise(s, w)
  if (s.navigator.phase !== u.phase) { u.phase = s.navigator.phase; if (u.phase === 'missed' && s.source !== 'gps') guide(s, 'gps') } // the needle goes back to the satellites (3-64)
  for (const [name, on] of [['terrain', !!s.alerts[0]], ['traffic', s.contacts.some((t) => t.level === 'advisory')]] as const) if (!on) u.warned[name] = -Infinity; else if (u.warned[name] === -Infinity) u.warned[name] = u.clock
  // a localiser just received turns the course to its own (3-65)
  for (const n of ['nav1', 'nav2'] as const) { const h = s.heard[n]; if (h?.course != null && u.slewed !== `${n} ${h.identifier}` && s.source === n) { u.slewed = `${n} ${h.identifier}`; guide(s, n) } }
  if (u.setup.timeout) for (const p of [u.map, u.flight]) if (p.windows.length && !p.windows.some((n) => n.startsWith('entry:')) && !p.touching.finger && u.clock - p.used > u.setup.timeout) clear(p)
  for (const v of u.setup.views) follow(v.chart, s)
}
// Fingers kept still are looked at as the screen is drawn, since only then is it known what they are on.
export function draw(c: Context, u: Unit, s: Suite, w: World, k: Kit): void {
  c.fillStyle = '#000'
  c.fillRect(0, 0, WIDE, HIGH)
  if (u.power.stage === 'off') return
  if (whole(u)) { paint(c, first(u, s, w, k), u.flight.touching, WIDE, HIGH); return }
  const left = wide(u)
  for (const half of ['map', 'flight'] as const) {
    const r = room(u, s, w, k, half), at = half === 'map' ? 0 : left
    if (!r.wide) continue
    holding(r.p.touching, () => layout(r, half), u.clock)
    within(c, at, 0, r.wide, HIGH, () => { c.translate(at, 0); paint(c, layout(r, half), r.p.touching, r.wide, HIGH) })
  }
  if (left) line(c, [[left, 0], [left, HIGH]], '#6f7a85', 2)
  const press = u.held.find((h) => h.key === 'power' && u.clock - h.since > 1)
  if (press) options(c, 4 - (u.clock - press.since))
}

export function touch(u: Unit, s: Suite, w: World, k: Kit, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way: number): void {
  if (u.power.stage === 'off') return
  if (whole(u)) { finger(u.flight.touching, () => first(u, s, w, k), x, y, phase, way, u.clock); return }
  const left = wide(u), half: Half = phase === 'down' || phase === 'wheel' || !u.finger ? (x < left ? 'map' : 'flight') : u.finger, r = room(u, s, w, k, half), at = half === 'map' ? x : x - left
  r.p.used = u.clock
  if (phase === 'wheel') { // it scrolls a list, or stands for two fingers on a map
    const l = layout(r, half)
    if (find(l, r.p.touching, at, y).list) finger(r.p.touching, () => layout(r, half), at, y, phase, way, u.clock)
    else if (l.over) return
    else if (half === 'map') zoom(r, way > 0 ? 1 : -1)
    else if (u.setup.rose.map) reach(u, way > 0 ? 1 : -1)
    return
  }
  if (phase === 'down') u.finger = half
  finger(r.p.touching, () => layout(r, half), at, y, phase, way, u.clock)
  if (phase === 'up') u.finger = null
}

// scroll moves the list on top of a side, where one is.
function scroll(r: Room, half: Half, clicks: number): boolean {
  let l = layout(r, half)
  while (l.over) l = l.over
  const list = l.lists?.[0]
  if (!list) return false
  r.p.touching.scroll[list.name] = clamp((r.p.touching.scroll[list.name] ?? 0) + clicks * 74, 0, Math.max(0, list.high - list.h))
  return true
}
export function knob(u: Unit, s: Suite, w: World, ring: string, clicks: number): void {
  if (whole(u) || !clicks) return
  const [side, part] = ring.split('_'), half: Half = side === 'right' || u.borrowed || u.split === 'full' ? 'flight' : 'map', r = room(u, s, w, BLANK, half), e = entered(r), outer = part === 'outer', held = u.held.find((h) => h.key === side)
  r.p.used = u.clock
  if (held) held.turned = true
  if (e) turns(u, e, outer, clicks)
  else if (r.p.windows.length && scroll(r, half, clicks)) return
  else if (half === 'flight') { if (outer) along(u, clicks); else { u.control.open = true; change(u, s, u.control.which, clicks, !!held) } } else if (outer) shortcut(r, clicks)
  else if (!zoom(r, -clicks)) scroll(r, half, clicks) // clockwise draws the map in
}
const BLANK: Kit = { make: () => { throw new Error('a knob draws nothing') }, pictures: {}, sights: {} }
export function push(u: Unit, s: Suite, w: World, key: string, down: boolean): void {
  if (!u.supplied) return
  if (down) { if (!u.held.some((h) => h.key === key)) u.held = [...u.held, { key, since: u.clock, turned: false, done: false }]; return }
  const h = u.held.find((x) => x.key === key)
  u.held = u.held.filter((x) => x.key !== key)
  if (!h || h.done || h.turned) return
  if (key === 'power') {
    if (u.power.stage === 'off') { still(u); anew(u, s) } else if (!whole(u) && u.clock - h.since < 1) { const p = u.split === 'full' ? u.flight : u.map; if (p.windows.includes('menu:display')) shut(p); else open(u, p, 'menu:display') }
    return
  }
  if (whole(u)) return
  const half: Half = key === 'right' || u.borrowed || u.split === 'full' ? 'flight' : 'map', r = room(u, s, w, BLANK, half), e = entered(r)
  r.p.used = u.clock
  if (e) accept(r, e); else if (half === 'flight') match(u, s, u.control.which)
}
