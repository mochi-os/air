// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The way down (3-86 to 3-101): the VNAV Profile page, its menu, and the window that
// sets the altitude or the speed a waypoint is to be crossed at.

import type { Limit } from '../../garmin/database'
import { remaining, vertical as descent } from '../../garmin/guidance'
import { amend, DESTINATION, type Leg, route } from '../../garmin/plan'
import { clamp, D, FOOT, INK, KNOT, line, MILE, MINUTE, put, write } from '../paint'
import { here } from '../suite'
import { key, type Layout, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { apart, bind, flanks } from './editing'
import { choose, confirm, item, PAGE, quit, setting, type Sheet, slide } from './frame'
import { digits, number } from './keypad'
import { amount, measure } from './measures'
import { type Board, board, called } from './plans'
import { ask, type Bounding, type Desk, leave, type Page } from './state'

const RULES = [['At', 'at'], ['At or Above', 'above'], ['At or Below', 'below'], ['Between', 'between']] as const
const ruled = (rule: Limit['rule']): string => RULES.find((r) => r[1] === rule)![0]
const altitudes = (d: Desk) => (d.u.settings.units.altitude === 'feet' ? { unit: 'FT', size: FOOT } : { unit: 'M', size: 1 })
const speeds = (d: Desk) => ({ unit: units.speed(0, d.u.settings.units).unit, size: { nautical: KNOT, statute: 0.44704, metric: 1 / 3.6 }[d.u.settings.units.distance] })

// profile is the VNAV Profile page (3-87).
export function profile(d: Desk, p: Page): Sheet {
  const { u, s } = d, how = u.settings.vertical, set = u.settings.units, v = how.on ? descent(s.navigator, here(s)) : null, goal = v?.target, x = PAGE.x, w = PAGE.w, middle = x + w / 2, speed = Math.max(s.flight.speed, 1)
  const editing = !!goal && v!.descent < 50 * MILE, amended = (angle: number): void => { if (goal) change(d, goal.leg, angle) }
  if (p.ask === 'rate') return number(d, { title: 'VS Target', unit: 'FPM', most: 4, least: 100, top: 4000, under: 'Descent', done: (n) => amended(Math.atan2(n * MINUTE, speed)), shut: quit(d) })
  if (p.ask === 'angle') return number(d, { title: 'Flight Path Angle', unit: '°', places: 2, most: 3, least: 0.1, top: 6, under: 'Descent', done: (n) => amended(n * D), shut: quit(d) })
  if (p.ask === 'default') return how.steep ? number(d, { title: 'Flight Path Angle', unit: '°', places: 2, most: 3, least: 0.1, top: 6, done: (n) => { how.angle = n * D; reckoned(d) }, shut: () => ask(d, 'menu') }) : number(d, { title: 'VS Target', unit: 'FPM', most: 4, least: 100, top: 4000, done: (n) => { how.speed = n * MINUTE; reckoned(d) }, shut: () => ask(d, 'menu') })
  if (p.ask === 'height') return number(d, { title: 'Above Destination', unit: altitudes(d).unit, most: 5, top: 20000, done: (n) => { how.height = n * altitudes(d).size; arriving(d) }, shut: () => ask(d, 'menu') })
  const over = p.ask === 'menu' ? menu(d) : p.ask === 'type' ? choose(d, 'Select Constraint Type', RULES.slice(0, 3).map(([name, rule]) => [name, rule] as const), how.rule, (rule) => { how.rule = rule as 'at'; arriving(d); ask(d, 'menu') }, 470, () => ask(d, 'menu')) : null
  const figure = (at: number, name: string, value: units.Figure): Widget[] => [words(at, 296, name, 20, { align: 'center', ink: INK.label }), { ...words(at, 330, '', 28, { align: 'center' }), value }]
  const time = v ? (v.time !== null ? v.time : v.target.distance / speed) : null, bottom = !!v && v.time === null
  return {
    title: 'VNAV Profile', sign: 'descent', menu: () => ask(d, 'menu'), over,
    widgets: [
      words(middle, 66, 'Active VNAV Constraint', 20, { align: 'center', ink: INK.label }),
      zone(x + 150, 82, w - 300, 50, { name: `constraint ${goal?.leg.name ?? ''}`, paint: (c) => { write(c, goal?.leg.name || '______', (w - 300) / 2 - 90, 25, 30, INK.white, 'center'); put(c, units.altitude(goal?.altitude ?? null, set), (w - 300) / 2 + 100, 25, 28, INK.cyan, 'center') } }),
      setting(middle - 270, 150, 260, 104, 'VS Target', units.climb(goal ? -speed * Math.tan(goal.angle) : how.steep ? null : -how.speed, set), editing ? () => ask(d, 'rate', digits((speed * Math.tan(goal!.angle)) / MINUTE)) : null, { large: 30 }),
      setting(middle + 10, 150, 260, 104, 'Flight Path Angle', goal ? `-${digitsAt(goal.angle / D)}°` : '_.__°', editing ? () => ask(d, 'angle', digits(goal!.angle / D, 2)) : null, { large: 30 }),
      zone(x + 30, 272, w - 60, 2, { paint: (c) => line(c, [[0, 0], [w - 60, 0]], INK.edge, 1.4) }),
      ...figure(x + w * 0.2, 'VS Required', units.climb(v?.required ?? null, set)), ...figure(middle, bottom ? 'Time to BOD' : 'Time to TOD', { text: units.span(time), unit: '' }), ...figure(x + w * 0.8, 'Vertical Deviation', units.altitude(v && v.descent === 0 ? v.deviation : null, set)),
      key(middle - 270, 376, 260, 92, 'VNAV Enabled', () => enable(d), { lamp: how.on, size: 25 }), key(middle + 10, 376, 260, 92, 'Destination Descent', how.on ? () => { how.arrive = !how.arrive; arriving(d) } : null, { lamp: how.arrive, size: 25 }),
    ],
  }
}
const digitsAt = (degrees: number): string => { const n = String(Math.round(degrees * 100)).padStart(3, '0'); return `${n.slice(0, -2)}.${n.slice(-2)}` }
function menu(d: Desk): Layout {
  const how = d.u.settings.vertical, set = d.u.settings.units
  return slide(d, 'VNAV Profile Menu', [
    { name: 'Default Profile', columns: 2, high: 80, items: [item('Reference', () => { how.steep = !how.steep; reckoned(d) }, { value: how.steep ? 'Flight Path Angle' : 'VS Target', size: 20, large: 26 }), how.steep ? item('Flight Path Angle', () => ask(d, 'default', digits(how.angle / D, 2)), { value: `-${digitsAt(how.angle / D)}°`, size: 20, large: 26 }) : item('VS Target', () => ask(d, 'default', digits(how.speed / MINUTE)), { value: units.climb(-how.speed, set), size: 20, large: 26 })] },
    { name: 'Destination Descent', columns: 2, high: 80, items: [item('Type', () => ask(d, 'type'), { value: ruled(how.rule), size: 20, large: 26 }), item('Above DEST', () => ask(d, 'height', digits(how.height / altitudes(d).size)), { value: units.altitude(how.height, set), size: 20, large: 26 })] },
    { columns: 2, high: 74, items: [item('VNAV Enabled', () => enable(d), { lamp: how.on }), item('Destination Descent', how.on ? () => { how.arrive = !how.arrive; arriving(d) } : null, { lamp: how.arrive })] },
  ])
}
function enable(d: Desk): void {
  const how = d.u.settings.vertical, n = d.s.navigator
  how.on = !how.on
  if (!how.on) { bind(d); return }
  const held = new Map(route(n.plan).map((l) => [l.key, l.chosen]))
  n.legs = n.legs.map((l) => ({ ...l, chosen: held.get(l.key) ?? null }))
  arriving(d)
}
// reckoned has the paths the unit lays by itself follow the pilot's default (3-90).
export function reckoned(d: Desk): void {
  const how = d.u.settings.vertical
  d.s.navigator.unit.descent = how.steep ? how.angle : clamp(Math.atan2(how.speed, Math.max(d.s.flight.speed, 20)), 0.1 * D, 6 * D)
}
// arriving sets or clears the altitude the destination is come down to without an approach (3-89).
export function arriving(d: Desk): void {
  const { u, s } = d, how = u.settings.vertical, field = s.navigator.plan.destination
  if (how.arrive && field) { const altitude = field.place.altitude + how.height; if (u.landing?.altitude !== altitude || u.landing.rule !== how.rule) u.landing = { rule: how.rule, altitude } }
  else if (!how.arrive && u.landing) u.landing = null
  bind(d)
}
function change(d: Desk, l: Leg, angle: number): void {
  if (l.key === DESTINATION) { d.s.navigator.unit.descent = angle; return }
  const b = board(d, { name: 'plan', tab: '', ask: '', about: {} })
  b.set(amend(b.plan, l.key, { angle }))
}

// ---- a waypoint's altitude or speed ----

const standing = (d: Desk, b: Board, l: Leg): Limit | null => (l.key === DESTINATION && b.live ? d.u.landing : l.chosen) ?? null
function begun(d: Desk, b: Board, l: Leg, what: Bounding['what']): Bounding {
  const now = standing(d, b, l) ?? l.limit
  return what === 'speed' ? { key: l.key, what, rule: 'below', high: l.speed ?? 0, low: 0, offset: 0 } : { key: l.key, what, rule: now?.rule ?? 'at', high: now?.altitude ?? 0, low: now?.floor ?? 0, offset: 0 }
}
// constraint is the VNAV Options window of a waypoint (3-93, 3-99).
export function constraint(d: Desk, p: Page): Sheet {
  const { u } = d, b = board(d, p), l = route(b.plan).find((o) => o.key === p.about.key), what = (p.about.kind ?? 'altitude') as Bounding['what'], name = l ? called(d, l)[0] : ''
  if (!l) return { title: 'VNAV Options', widgets: [words(PAGE.x + PAGE.w / 2, 220, 'No Data', 26, { align: 'center', ink: INK.grey })] }
  if (u.bounding?.key !== l.key || u.bounding.what !== what) u.bounding = begun(d, b, l, what)
  const o = u.bounding, free = flanks(b.plan, l.key), high = what === 'altitude', set = high ? altitudes(d) : speeds(d), show = (v: number): units.Figure => (high ? units.altitude(v || null, u.settings.units) : units.speed(v || null, u.settings.units)), ground = l.key === DESTINATION ? (b.plan.destination?.place.altitude ?? 0) : null
  const done = (): void => { u.bounding = null; leave(d) }, asks = (which: 'high' | 'low') => number(d, { title: high ? 'Altitude Constraint' : 'Speed Constraint', unit: set.unit, most: high ? 5 : 3, top: high ? 60000 : 999, done: (n) => { o[which] = n * set.size }, shut: quit(d), under: high ? 'MSL' : 'IAS', keys: high && ground !== null ? [{ words: 'AGL', press: () => { o[which] = ground + Number(u.typed.text || 0) * set.size; quit(d)() } }] : high ? [{ words: 'Flight Level', press: () => { o[which] = Number(u.typed.text || 0) * 100 * FOOT; quit(d)() } }] : [] })
  if (p.ask === 'high' || p.ask === 'low') return asks(p.ask)
  if (p.ask === 'along') return amount(d, 'distance', { title: `Along Track Offset – ${name}`, most: 3, least: 1000, top: 200 * MILE, under: `${o.offset > 0 ? 'After' : 'Before'} ${name}`, keys: [{ words: 'Before', press: free.before ? () => { o.offset = -1 } : null, chosen: o.offset <= 0 }, { words: 'After', press: free.after ? () => { o.offset = 1 } : null, chosen: o.offset > 0 }], done: (n) => { o.offset = Math.sign(o.offset || -1) * n }, shut: quit(d) })
  const save = (): void => {
    const limit: Limit = { rule: o.rule, altitude: o.high, ...(o.rule === 'between' ? { floor: Math.min(o.low, o.high) } : {}) }
    if (!high) { b.set(amend(b.plan, l.key, { speed: o.high || undefined })); done(); return }
    const miles = Math.round(o.offset / measure(d, 'distance').size), moved = o.offset ? apart(b.plan, l.key, o.offset, `${l.name}${miles > 0 ? '+' : ''}${miles}`) : null
    if (o.offset && !moved) { p.about.name = 'Offset distance is longer than\nthe leg it lies on.'; ask(d, 'refused'); return }
    if (moved) { const added = moved.enroute.find((x) => !b.plan.enroute.some((y) => y.key === x.key))!; b.set(amend(moved, added.key, { chosen: limit })); done(); return }
    if (l.key === DESTINATION) { u.landing = limit; bind(d) } else b.set(amend(b.plan, l.key, { chosen: limit }))
    done()
  }
  const remove = (): void => { if (!high) b.set(amend(b.plan, l.key, { speed: undefined })); else if (l.key === DESTINATION) { u.landing = null; u.settings.vertical.arrive = false; bind(d) } else b.set(amend(b.plan, l.key, { chosen: null })); done() }
  const straight = (): void => { // everything between here and it is taken away, and the path laid from here to it (3-95)
    const way = d.s.navigator, all = route(b.plan), to = all.findIndex((o) => o.key === l.key), from = Math.max(0, all.findIndex((x) => x.key === way.active))
    let plan = b.plan
    for (const x of all.slice(from, to)) if (x.chosen) plan = amend(plan, x.key, { chosen: null })
    const far = Math.max(1, remaining(way, here(d.s), to) ?? 1), angle = clamp(Math.atan2(d.s.altitude - o.high, far), 0.1 * D, 6 * D)
    b.set(l.key === DESTINATION ? plan : amend(plan, l.key, { chosen: { rule: o.rule, altitude: o.high }, angle }))
    if (l.key === DESTINATION) { u.landing = { rule: o.rule, altitude: o.high }; way.unit.descent = angle; bind(d) }
    done()
  }
  const over = p.ask === 'type' ? choose(d, 'Select Constraint Type', RULES.slice(0, high ? 4 : 3), o.rule, (rule) => { o.rule = rule }) : p.ask === 'remove' ? confirm(d, `Remove ${high ? 'altitude' : 'speed'} constraint?`, remove) : p.ask === 'revert' ? confirm(d, 'Revert to published constraint?', () => { b.set(amend(b.plan, l.key, { chosen: l.limit ?? null, angle: null })); done() }) : p.ask === 'direct' ? confirm(d, `Activate VNAV Direct To ${name}?`, straight) : p.ask === 'refused' ? confirm(d, p.about.name ?? '', null) : null
  const x = PAGE.x + 60, w = PAGE.w - 120, half = (w - 12) / 2, stands = standing(d, b, l), own = high && !!l.limit && !!stands && (stands.altitude !== l.limit.altitude || stands.rule !== l.limit.rule)
  return {
    title: `VNAV Options – ${name}`, sign: 'descent', over, back: done,
    widgets: [
      setting(x, 60, half, 92, 'Type', ruled(o.rule), () => ask(d, 'type')), setting(x + half + 12, 60, half, 92, high ? (o.rule === 'between' ? 'Upper Altitude' : 'Altitude') : 'Airspeed', show(o.high), () => ask(d, 'high', o.high ? digits(o.high / set.size) : '')),
      ...(o.rule === 'between' ? [setting(x + half + 12, 162, half, 92, 'Lower Altitude', show(o.low), () => ask(d, 'low', o.low ? digits(o.low / set.size) : ''))] : []),
      setting(x, 162, half, 92, 'Along Track', { text: o.offset ? String(Math.round(o.offset / measure(d, 'distance').size)) : '___', unit: measure(d, 'distance').unit }, high && (free.before || free.after) ? () => { o.offset ||= free.before ? -1 : 1; ask(d, 'along') } : null),
      key(x, 264, half, 92, 'Revert Constraint', own ? () => ask(d, 'revert') : null, { size: 24 }), key(x + half + 12, 264, half, 92, 'Remove Constraint', (high ? stands : l.speed) ? () => ask(d, 'remove') : null, { size: 24 }),
      key(x, 366, half, 104, 'VNAV Direct To', high && b.live && o.high > 0 && o.high < d.s.altitude && d.s.navigator.legs.findIndex((y) => y.key === l.key) >= d.s.navigator.legs.findIndex((y) => y.key === d.s.navigator.active) ? () => ask(d, 'direct') : null, { size: 24, sign: 'direct' }), key(x + half + 12, 366, half, 104, 'Save', o.high > 0 ? save : null, { size: 28, sign: 'check' }),
    ],
  }
}
