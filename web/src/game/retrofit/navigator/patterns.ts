// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Holds and search patterns as the pilot sets them out (3-117 to 3-121, 3-137, 3-138):
// each has its page of figures and, behind the Preview key, the pattern on a map.

import { geodesic, type Place } from '../../earth'
import { read } from '../../garmin/guidance'
import { at, length, type Piece } from '../../garmin/path'
import { fresh, gather, type Plan, point, route } from '../../garmin/plan'
import { D, INK, MILE } from '../paint'
import { here } from '../suite'
import { group, key, panel, words } from '../touch'
import * as units from '../units'
import { after, fly, holding, KINDS, MOST, searched } from './editing'
import { written } from './fields'
import { choose, identity, PAGE, quit, setting, type Sheet } from './frame'
import { clock, number } from './keypad'
import { type Preview, preview } from './mapping'
import { amount, keyed } from './measures'
import { type Board, board, lies, timed } from './plans'
import { ask, type Desk, type Holding, leave, type Page, type Searching } from './state'
import { day, midnight } from './words'

const AREA = { x: PAGE.x + 4, y: 50, w: PAGE.w - 8, h: PAGE.h - 54 }
// degrees is an angle as the keypad takes one, magnetic or true as the pilot has it.
export const degrees = (d: Desk, angle: number): string => { const n = Math.round(((((angle - units.north(d.s.variation, d.u.settings.units)) / D) % 360) + 360) % 360); return String(n || 360) }
export const bearing = (d: Desk, title: string, done: (angle: number) => void, shut: () => void, keys: { words: string; press: () => void }[] = []): Sheet => number(d, { title, unit: d.u.settings.units.angle === 'true' ? '°T' : '°', most: 3, least: 0, top: 360, keys, shut, done: (v) => done(v * D + units.north(d.s.variation, d.u.settings.units)) })

// ahead is the way a waypoint is come to, for a hold's first course.
function ahead(d: Desk, b: Board, key: number | null | undefined, place: Place): number {
  const all = route(b.plan), i = all.findIndex((l) => l.key === key), before = all[i - 1]?.place, r = b.live && key === d.s.navigator.active ? read(d.s.navigator, here(d.s)) : null, n = d.s.navigator, k = b.live ? n.legs.findIndex((l) => l.key === key) : -1
  const own = k > 0 ? n.stretches[k].own : null
  return r?.course ?? (own ? headed(own) : before ? geodesic(before, place).arrival : geodesic(d.s.flight.place, place).arrival)
}
const headed = (piece: Piece): number => at(piece, length(piece)).course

export function hold(d: Desk, p: Page): Sheet {
  const { u, s } = d, b = board(d, p), spot = p.about.spot, there = route(b.plan).find((l) => l.key === p.about.key), straight = p.about.name === 'direct', set = u.settings
  if (!spot) return { title: 'Hold At Waypoint', widgets: [words(PAGE.x + PAGE.w / 2, 220, 'No Data', 26, { align: 'center', ink: INK.grey })] }
  const own = there?.path === 'HM' ? there : undefined
  const h: Holding = (p.about.hold ??= own ? { course: own.course ?? 0, inbound: true, turn: own.turn ?? 'right', timed: !own.distance, time: own.time ?? 60, distance: own.distance ?? 4 * MILE, expected: u.expected } : { course: ahead(d, b, p.about.key, spot.place), inbound: true, turn: 'right', timed: true, time: 60, distance: 4 * MILE, expected: null })
  const angle = (): string => units.joined(units.angle(h.course, s.variation, set.units)), side = lies(d, h.inbound ? h.course : h.course + Math.PI, spot.name)
  const load = (): void => {
    leave(d)
    if (straight) { const under = u.stack[u.stack.length - 1]; under.about = { ...under.about, hold: h }; return }
    const plan = p.about.key != null ? holding(b.plan, p.about.key, h) : null
    if (plan) { b.set(plan); u.expected = h.expected }
  }
  if (p.ask === 'course') return bearing(d, 'Hold Course', (v) => { h.course = v }, quit(d))
  if (p.ask === 'time') return clock(d, { title: 'Leg Time', done: (v) => { h.time = Math.max(6, Math.min(600, Math.round(v / 60))) }, shut: quit(d) })
  if (p.ask === 'distance') return amount(d, 'distance', { title: 'Leg Distance', places: 1, most: 3, least: 900, top: 99.9 * MILE, done: (v) => { h.distance = v }, shut: quit(d) })
  if (p.ask === 'expected') return clock(d, { title: 'Expect Further Clearance', day: true, keys: [{ words: 'None', press: () => { h.expected = null; quit(d)() } }], shut: quit(d), done: (v) => {
    const offset = set.clock.kind === 'utc' ? 0 : set.clock.offset * 3600, now = s.flight.time + offset, today = midnight(day(now)) + v
    h.expected = (today < now ? today + 86400 : today) - offset
  } })
  if (p.ask === 'preview') return shown(d, side, preview(d, looks(spot.name, spot.place, h), { ...AREA, key: 'preview', ring: 150 }), 'Load Hold', load)
  const x = PAGE.x + 8, w = PAGE.w - 16, third = (w - 40) / 3
  return {
    title: 'Hold At Waypoint', sign: 'hold',
    widgets: [
      identity(d, x, 50, 330, 72, spot), panel(x + 338, 50, w - 338, 72, { tint: INK.black }), words(x + 338 + (w - 338) / 2, 86, side, 25, { align: 'center' }),
      group(x, 138, w, 114, 'Direction', { size: 18 }), setting(x + 10, 156, third, 86, 'Course', angle(), () => ask(d, 'course', degrees(d, h.course))), setting(x + 20 + third, 156, third, 86, 'Direction', h.inbound ? 'Inbound' : 'Outbound', () => { h.inbound = !h.inbound; h.course += Math.PI }), setting(x + 30 + third * 2, 156, third, 86, 'Turn', h.turn === 'left' ? 'Left Turn' : 'Right Turn', () => { h.turn = h.turn === 'left' ? 'right' : 'left' }),
      group(x, 268, w * 0.66, 114, 'Leg Length', { size: 18 }), setting(x + 10, 286, third - 6, 86, 'Leg Type', h.timed ? 'Time' : 'Distance', () => { h.timed = !h.timed }), h.timed ? setting(x + 14 + third, 286, third - 6, 86, 'Leg Time', timed(h.time), () => ask(d, 'time', timed(h.time).replace(':', ''))) : setting(x + 14 + third, 286, third - 6, 86, 'Leg Distance', units.distance(h.distance, set.units), () => ask(d, 'distance', keyed(d, 'distance', h.distance, 1))),
      setting(x + w * 0.66 + 10, 278, w * 0.34 - 10, 104, 'Expect Further Clearance', written(d, h.expected), () => ask(d, 'expected'), { size: 19 }),
      key(x, 392, w / 2 - 6, 88, 'Preview', () => { u.charts.preview.middle = null; ask(d, 'preview') }, { sign: 'globe', size: 24 }), key(x + w / 2 + 6, 392, w / 2 - 6, 88, 'Load Hold', load, { size: 27 }),
    ],
  }
}
const looks = (name: string, place: Place, h: Holding): Plan => { const alone = point(fresh(), name, place); return holding(alone, alone.enroute[0].key, h) ?? alone }
// shown is a pattern on a map of its own, with the key that takes it.
export function shown(d: Desk, title: string, view: Preview, name: string, take: (() => void) | null, extra: ReturnType<typeof key>[] = []): Sheet {
  return { title, sign: 'globe', picture: view.picture, zoom: view.zoom, back: quit(d), widgets: [view.hand, ...extra, key(PAGE.x + PAGE.w / 2 - 130, PAGE.h - 76, 260, 70, name, take, { size: 26 })] }
}

export function search(d: Desk, p: Page): Sheet {
  const { u, s } = d, b = board(d, p), spot = p.about.spot, straight = p.about.name === 'direct', old = !straight && p.about.name ? p.about.name : null, set = u.settings.units
  if (!spot) return { title: 'Search and Rescue Patterns', widgets: [words(PAGE.x + PAGE.w / 2, 220, 'No Data', 26, { align: 'center', ink: INK.grey })] }
  const o: Searching = (p.about.search ??= { kind: 'parallel', track: s.flight.track, turn: 'right', length: 2 * MILE, spacing: 0.5 * MILE, count: 10 }), round = o.kind === 'orbit', sector = o.kind === 'sector', square = o.kind === 'square'
  const load = (now: boolean): void => {
    leave(d)
    if (straight) { const under = u.stack[u.stack.length - 1]; under.about = { ...under.about, search: o }; return }
    const base = old ? gather(b.plan, old) : b.plan, last = old ? (route(b.plan).filter((l) => l.pattern === old).pop()?.key ?? null) : null, next = old ? (last === null ? null : after(b.plan, last)) : p.about.key != null ? after(base, p.about.key) : null
    const plan = searched(d, base, { ...o }, { name: spot.name, place: spot.place }, next)
    if (route(plan).length > MOST) return
    b.set(plan)
    const first = plan.enroute.find((l) => l.pattern && !b.plan.enroute.some((x) => x.key === l.key))
    if (now && first && p.about.index === undefined) fly(d, first.key)
  }
  if (p.ask === 'track') return bearing(d, 'Initial Track', (v) => { o.track = v }, quit(d))
  if (p.ask === 'length') return amount(d, 'distance', { title: round || sector ? 'Radius' : 'Leg Length', places: 1, most: 3, least: 180, top: 99.9 * MILE, done: (v) => { o.length = v }, shut: quit(d) })
  if (p.ask === 'spacing') return amount(d, 'distance', { title: 'Track Spacing', places: 1, most: 3, least: 180, top: 99.9 * MILE, done: (v) => { o.spacing = v }, shut: quit(d) })
  if (p.ask === 'count') return number(d, { title: 'Leg Count', most: 2, least: 1, top: sector ? 3 : 40, done: (v) => { o.count = v }, shut: quit(d) })
  if (p.ask === 'preview') return shown(d, `${KINDS[o.kind]} – ${spot.name}`, preview(d, searched(d, fresh(), o, spot, null), { ...AREA, key: 'preview', ring: 150 }), 'Load Pattern', () => load(false))
  const x = PAGE.x + 8, w = PAGE.w - 16, third = (w - 16) / 3, col = (i: number): number => x + i * (third + 8), far = (v: number) => units.distance(v, set), may = straight || b.plan.enroute.length + 2 < MOST
  return {
    title: 'Search and Rescue Patterns', sign: 'ladder',
    over: p.ask === 'kind' ? choose(d, 'Select SAR Pattern', (Object.keys(KINDS) as Searching['kind'][]).map((k) => [KINDS[k], k] as const), o.kind, (k) => { o.kind = k; if (k === 'sector') o.count = 1; else if (o.count < 2) o.count = 10 }) : null,
    widgets: [
      words(x + 6, 68, 'Initial Waypoint:', 20, { ink: INK.label }), words(x + 170, 68, spot.name, 25),
      setting(col(0), 88, third, 94, 'SAR Pattern', KINDS[o.kind], () => ask(d, 'kind')), setting(col(1), 88, third, 94, 'Initial Track', units.angle(o.track, s.variation, set), () => ask(d, 'track', degrees(d, o.track))), setting(col(2), 88, third, 94, round ? 'Turn Direction' : 'Initial Turn Direction', o.turn === 'left' ? 'Left' : 'Right', () => { o.turn = o.turn === 'left' ? 'right' : 'left' }),
      setting(col(0), 192, third, 94, round || sector ? 'Radius' : 'Leg Length', square ? '__._NM' : far(o.length), square ? null : () => ask(d, 'length', keyed(d, 'distance', o.length, 1))), setting(col(1), 192, third, 94, 'Track Spacing', round || sector ? '__._NM' : far(o.spacing), round || sector ? null : () => ask(d, 'spacing', keyed(d, 'distance', o.spacing, 1))), setting(col(2), 192, third, 94, 'Leg Count', round ? '__' : String(o.count), round ? null : () => ask(d, 'count', String(o.count))),
      key(col(0), 300, third, 176, 'Preview', () => { u.charts.preview.middle = null; ask(d, 'preview') }, { sign: 'globe', size: 26 }), key(col(1), 300, third, 176, 'Load Pattern', may ? () => load(false) : null, { size: 26 }), key(col(2), 300, third, 176, 'Load Pattern & Activate', may && !straight && p.about.index === undefined ? () => load(true) : null, { size: 26 }),
    ],
  }
}
