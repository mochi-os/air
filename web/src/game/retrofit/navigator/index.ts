// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GTN 650Xi: a touch screen of 1182 by 524 dots with two knobs and two keys, which
// holds the flight plan, tunes COM 1 and NAV 1 and works the transponder. Everything it
// does is as the pilot's guide 190-02327-03 Rev H has it; the numbers in the comments
// are that guide's pages.

import { EMERGENCY } from '../channel'
import type { Kit } from '../chart'
import { type Context, INK } from '../paint'
import { dial, messages, type Suite, swap, tell, tune, type World } from '../suite'
import { draw as lay, HOLD, holding, type Layout, touch as finger } from '../touch'
import { warned } from './alerts'
import { alarm, around, scroll } from './bars'
import { moved, pretend } from './demo'
import { straight } from './direct'
import { heading, HIGH, PAGE, type Sheet, slate, WIDE } from './frame'
import { PAGES } from './pages'
import { slot, slots, visit } from './places'
import { prompted } from './prompts'
import { released } from './sketch'
import { advance, CHECKING, start } from './start'
import { begin, type Desk, go, home, tone, top, type Unit } from './state'
import { announce, watch } from './watch'

export { HIGH, WIDE }
export type { Unit }
// desk is what everything here works on: the aircraft's own suite, or the one demo mode makes believe with.
const desk = (u: Unit, s: Suite, w: World, k: Kit | null): Desk => ({ u, s: u.demo?.suite ?? s, w, k })

const NOWHERE: World = { database: null, relief: null, variation: () => 0 }
// fresh is a unit that has been on for a while: on its first page, nothing changed from the way it leaves the works.
export function fresh(s: Suite, w: World): Unit {
  const u = begin(s)
  watch(desk(u, s, w, null), 0)
  return u
}
// power is the aircraft's supply coming and going. The unit starts at its splash page; its settings, plans and waypoints are kept, and what was made for one flight is not.
export function power(u: Unit, s: Suite, on: boolean): void {
  if (u.on === on) return
  const practice = on && !!u.held.direct && s.flight.grounded // Direct To is held as the power comes on (10-2)
  u.on = on
  u.touching.finger = null
  u.held = {}
  u.known = {}
  u.prompt = ''
  if (!on) {
    u.demo = null
    for (const m of messages(s, 'navigator')) tell(s, 'navigator', m.name, false, m.title)
    return
  }
  u.demo = practice ? pretend(s) : null
  u.powered = s.time
  u.stage = practice ? 'demo' : 'splash'
  u.stack = [home()]
  u.own = u.own.filter((o) => !o.temporary)
  u.monitor = false
  u.knob = { ...u.knob, mode: u.settings.knob, turned: -Infinity }
  u.trip = { ...u.trip, reset: -Infinity, run: 0, departed: null, landed: null }
  u.watch = { ...u.watch, run: 0, since: null }
  for (const o of u.notices) if (o.done) announce(desk(u, s, NOWHERE, null), o) // until it is deleted (2-102)
}
// brightness is how light the glass is: its photocell sets it by the light there is, and the pilot moves it from there (2-99).
export const brightness = (u: Unit): number => (u.on ? Math.max(0.1, Math.min(1, 1 + u.settings.light)) : 0)

// sheet is the page that is up, and layout everything on the glass with it.
export const sheet = (d: Desk): Sheet => (d.u.stage === 'on' ? PAGES[top(d.u).name](d, top(d.u)) : start(d))
export function layout(d: Desk): Layout {
  const page = sheet(d)
  if (d.u.stage !== 'on' && d.u.stage !== 'fuel') return { widgets: page.widgets, lists: page.lists, over: page.over }
  const alert = warned(d) ?? prompted(d), onto = (l: Layout): Layout => ({ ...l, over: l.over ? onto(l.over) : alert })
  return around(d, alert ? { ...page, over: onto({ widgets: [], over: page.over }).over } : page)
}
export function step(u: Unit, own: Suite, w: World, seconds: number): void {
  if (!u.on) return
  moved(u, w, seconds)
  const d = desk(u, own, w, null), { s } = d
  if (u.stage === 'splash' && s.time - u.powered >= CHECKING) advance(d)
  watch(d, seconds)
  const tag = alarm(d)?.tag ?? ''
  if (tag !== u.alarm.tag) u.alarm = { tag, since: s.time }
  if (!s.alerts.length && !s.contacts.some((c) => c.level === 'advisory')) u.shut = u.silenced = ''
  holding(u.touching, () => layout(d), s.time)
  for (const [key, held] of Object.entries(u.held)) if (held && !held.done && s.time - held.since >= (LONG[key] ?? Infinity)) { held.done = true; long(d, key) }
  if (s !== own) own.sounds.push(...s.sounds.splice(0))
}
export function draw(c: Context, u: Unit, s: Suite, w: World, k: Kit): void {
  c.save()
  c.beginPath()
  c.rect(0, 0, WIDE, HIGH)
  c.clip()
  c.fillStyle = INK.black
  c.fillRect(0, 0, WIDE, HIGH)
  if (u.on) {
    const d = desk(u, s, w, k), page = sheet(d)
    if ((page.ground ?? 'slate') === 'slate') slate(c, PAGE.x - 2, 0, PAGE.w + 4, PAGE.h + 1)
    page.picture?.(c)
    if (page.title) heading(c, page.title, page.sign, PAGE.x, PAGE.w)
    lay(c, layout(d), u.touching, WIDE, HIGH)
  }
  c.restore()
}
export function touch(u: Unit, own: Suite, w: World, k: Kit, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way: number): void {
  if (!u.on) return
  const d = desk(u, own, w, k), { s } = d, before = u.touching.finger
  u.touched = s.time
  if (phase === 'wheel' && !layout(d).lists?.length && !layout(d).over && x > PAGE.x && x < PAGE.x + PAGE.w) { sheet(d).zoom?.(way); return }
  finger(u.touching, () => layout(d), x, y, phase, way, s.time)
  if (phase === 'up') released(d)
  if (phase === 'down' && !before && u.touching.finger?.name) tone(d)
}

// ---- the knobs and the keys ----

export function knob(u: Unit, own: Suite, w: World, ring: string, clicks: number): void {
  if (!u.on || !clicks) return
  const d = desk(u, own, w, null), { s } = d, nav = u.knob.mode === 'nav', radio = nav ? 'nav1' : 'com1'
  u.touched = s.time
  if (ring === 'volume') {
    s.radio.volume[radio] = Math.max(0, Math.min(1, Math.round(s.radio.volume[radio] * 100 + clicks * 2) / 100))
    u.loud = s.time
    return
  }
  if (ring !== 'outer' && ring !== 'inner') return
  u.knob.turned = s.time
  if (u.stage !== 'on') return
  if (u.knob.mode !== 'page') { dial(s, radio, ring === 'outer' ? 'large' : 'small', clicks); return }
  const page = sheet(d)
  if (page.turn && !page.over && (page.hint || ring === 'inner')) page.turn(ring, clicks)
  else if (ring === 'inner') {
    if (page.zoom && !page.over) page.zoom(-clicks)
    else roll(d, clicks)
  } else {
    const all = slots(d), now = slot(d), next = Math.max(0, Math.min(all.length - 1, now < 0 ? u.knob.slot : now + Math.sign(clicks)))
    u.knob.slot = next
    if (all[next] && next !== now) visit(d, all[next], true)
  }
}
const roll = (d: Desk, clicks: number): void => scroll(d, layout(d), clicks * 0.25)
const LONG: Record<string, number> = { knob: HOLD, home: HOLD, volume: 2 }
function long(d: Desk, key: string): void {
  const { u, s } = d
  if (key === 'knob' && u.knob.mode !== 'page') swap(s, u.knob.mode === 'nav' ? 'nav1' : 'com1') // 2-54
  if (key === 'home' && u.stage === 'on') go(d, 'needles') // 1-6
  if (key === 'volume') tune(s, 'com1', 'active', EMERGENCY) // 2-58
}
export function push(u: Unit, own: Suite, w: World, key: string, down: boolean): void {
  if (!u.on) { if (down) u.held[key] = { since: own.time, done: true }; else delete u.held[key]; return } // how it is started matters
  const d = desk(u, own, w, null), { s } = d
  if (down) {
    if (key === 'home' && u.held.knob) { u.held.knob.done = true; u.camera = s.time; return } // a picture of the screen, for which there is no card (1-18)
    u.held[key] = { since: s.time, done: false }
    return
  }
  const held = u.held[key]
  delete u.held[key]
  if (!held || held.done) return
  if (key === 'volume') {
    if (u.knob.mode === 'nav') s.radio.morse.nav1 = !s.radio.morse.nav1
    else s.radio.squelch.com1 = !s.radio.squelch.com1
    return
  }
  if (u.stage !== 'on') { if ((key === 'knob' || key === 'home') && u.stage !== 'demo') advance(d); return }
  if (key === 'home') go(d, 'home')
  else if (key === 'direct') { if (top(u).name !== 'direct') straight(d) }
  else if (key === 'knob') {
    const page = sheet(d)
    if (page.push && u.knob.mode === 'page' && !page.over) page.push()
    else { u.knob.mode = u.knob.mode === 'page' ? 'com' : u.knob.mode === 'com' ? 'nav' : 'page'; u.knob.turned = s.time }
  }
}
