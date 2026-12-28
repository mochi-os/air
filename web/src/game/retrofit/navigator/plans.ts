// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Flight Plan page (3-78 to 3-127), and the same page on a plan of the catalogue:
// each leg with its three columns, what a touch on a waypoint, an airway, a search or a
// procedure offers, and the menu.

import { geodesic } from '../../earth'
import type { Limit } from '../../garmin/database'
import { read, type Reading, resume, targets, type Trip, trip } from '../../garmin/guidance'
import { at, length } from '../../garmin/path'
import { amend, arrive, DESTINATION, gather, invert, type Leg, type Loaded, ORIGIN, type Plan, remove, route, unload } from '../../garmin/plan'
import { box, type Context, D, FOOT, INK, line, MILE, put as inked, shape, width, write } from '../paint'
import { here } from '../suite'
import { key, type Layout, type Widget, words, zone } from '../touch'
import type { Figure } from '../units'
import * as units from '../units'
import { comment } from './catalogue'
import { after, apart, clear, empty, flanks, fly, MOST, parallel, planned, put, replace, revise } from './editing'
import { safe, written } from './fields'
import { named, pick } from './finder'
import { choose, confirm, HEAD, identity, item, list, PAGE, pop, quit, setting, type Sheet, slide, trimmed } from './frame'
import { kindred } from './map'
import { icon } from './icons'
import { DIRECT, role } from './mapping'
import { number } from './keypad'
import { amount, keyed, measure } from './measures'
import { missing, start, starting, title } from './procedures'
import { ask, type Desk, open, type Page, remember, type Settings, type Spot, top } from './state'

// Board is the plan a page works on: the active one, or one of the catalogue by its place there.
export interface Board { plan: Plan; set: (plan: Plan) => void; live: boolean }
export function board(d: Desk, p: Page): Board {
  const i = p.about.index
  if (i === undefined) return { plan: planned(d), set: (plan) => revise(d, plan), live: !d.u.aside }
  return { plan: d.u.catalogue[i] ?? planned(d), set: (plan) => { if (d.u.catalogue[i]) d.u.catalogue[i] = plan }, live: false }
}
export const spotted = (d: Desk, l: Leg): Spot | null => (l.place ? named(d, { kind: l.kind, name: l.name, title: '', region: l.region, place: l.place } as Spot) : null)
const POINTS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
// lies is which side of its fix a hold lies: out along the way it comes in from (3-118).
export const lies = (d: Desk, course: number, name: string): string => `Hold ${POINTS[Math.round((((course + Math.PI - d.s.variation) / D + 720) % 360) / 45) % 8]} of ${name}`
export const timed = (seconds: number): string => `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(Math.round(seconds) % 60).padStart(2, '0')}`
// called is what a leg goes by in the list, and the line under it.
export function called(d: Desk, l: Leg): [string, string] {
  if (l.path[0] === 'H') return [l.name, `Hold ${l.path === 'HF' ? 'Entry' : l.distance ? units.joined(units.distance(l.distance, d.u.settings.units)) : timed(l.time ?? 60)}`]
  if (l.place) return [l.name || 'MAPWPT', '']
  const kind = l.path.slice(1)
  if (kind === 'A' && l.limit) return [units.joined(units.altitude(l.limit.altitude, d.u.settings.units)), 'Climb on course']
  if (l.path[0] === 'V' || kind === 'M') return [`HDG ${units.joined(units.angle(l.course ?? 0, d.s.variation, d.u.settings.units))}`, '']
  return [l.name || (kind === 'I' ? 'INTRCPT' : kind === 'D' ? 'DME' : 'RADIAL'), '']
}
const NAMED = { departure: 'Departure', arrival: 'Arrival', approach: 'Approach' } as const
export const ends = (plan: Plan): string => {
  const all = route(plan).filter((l) => l.segment !== 'missed' && l.place), name = (a: string | undefined, l: Leg | undefined) => a ?? l?.name ?? '______'
  return `${name(plan.origin?.identifier, all[0])} / ${name(plan.destination?.identifier, all.length > 1 ? all[all.length - 1] : undefined)}`
}

// ---- its columns ----

export type Column = Settings['columns'][number]
const COLUMNS: Record<Column, [string, string]> = { altitude: ['ALT', 'Altitude Constraint'], total: ['CUM', 'Cumulative Distance'], distance: ['DIS', 'Distance'], track: ['DTK', 'Desired Track'], safe: ['ESA', 'En Route Safe Altitude'], arrival: ['ETA', 'Est. Time of Arrival'], time: ['ETE', 'Est. Time En Route'], speed: ['SPD', 'Speed Constraint'], none: ['None', 'No Data Field'] }
interface Times { board: Board; legs: Leg[]; reading: Reading | null; ahead: Map<number, Trip>; from: number; aims: ReturnType<typeof targets> }
function times(d: Desk, b: Board): Times {
  const n = d.s.navigator, at = here(d.s), live = b.live
  return { board: b, legs: route(b.plan), reading: live ? read(n, at) : null, ahead: new Map(live ? trip(n, at).map((t) => [t.leg.key, t]) : []), from: live ? n.legs.findIndex((l) => l.key === n.active) : -1, aims: live ? targets(n, at) : [] }
}
// crossing is the altitude a waypoint will be passed at, by the path down to the next one that sets one.
function crossing(d: Desk, t: Times, l: Leg): number | null {
  const own = t.ahead.get(l.key), aim = own && t.aims.find((a) => a.distance >= own.distance - 1)
  if (!own || !aim) return null
  const past = t.aims[t.aims.indexOf(aim) - 1]?.altitude ?? d.s.altitude
  return Math.min(past, aim.altitude + (aim.distance - own.distance) * Math.tan(aim.angle))
}
export interface Mark { figure: Figure; under?: Figure; rule: Limit['rule'] | null; ink: string; own: boolean; bad: boolean; cold: boolean }
const alike = (a: Limit | null | undefined, b: Limit | null | undefined): boolean => a?.rule === b?.rule && Math.abs((a?.altitude ?? 0) - (b?.altitude ?? 0)) < 1 && Math.abs((a?.floor ?? 0) - (b?.floor ?? 0)) < 1
// altitude is what the ALT column holds, by the unit's own order of what counts (3-92).
export function altitude(d: Desk, t: Times, l: Leg): Mark {
  const set = d.u.settings.units, chosen = l.key === DESTINATION && t.board.live ? d.u.landing : l.chosen, on = d.u.settings.vertical.on, first = t.aims[0]
  const past = t.legs.findIndex((o) => o.role === 'final'), i = t.legs.findIndex((o) => o.key === l.key), own = t.ahead.get(l.key), none = { figure: units.altitude(null, set), rule: null, ink: INK.white, own: false, bad: false, cold: false }
  if (chosen) {
    const rise = own && chosen.rule !== 'above' && chosen.rule !== 'between' && chosen.altitude > d.s.altitude + 30, steep = own && own.distance > 0 && (d.s.altitude - chosen.altitude) / own.distance > Math.tan(6 * D) && first?.leg.key === l.key
    return { figure: units.altitude(chosen.altitude, set), under: chosen.rule === 'between' ? units.altitude(chosen.floor ?? 0, set) : undefined, rule: chosen.rule, ink: !on ? INK.white : first?.leg.key === l.key ? INK.magenta : INK.cyan, own: !alike(chosen, l.limit) && !(d.u.cold !== null && l.segment === 'approach'), bad: on && (!!rise || !!steep || (past >= 0 && i > past)), cold: d.u.cold !== null && l.segment === 'approach' }
  }
  const guess = on ? crossing(d, t, l) : null
  if (guess !== null && !l.limit) return { ...none, figure: units.altitude(Math.round(guess / (100 * FOOT)) * 100 * FOOT, set) }
  return l.limit ? { ...none, figure: units.altitude(l.limit.altitude, set), under: l.limit.rule === 'between' ? units.altitude(l.limit.floor ?? 0, set) : undefined, rule: l.limit.rule } : none
}
// marked writes an altitude or a speed with its bars, and a pencil where the pilot set it.
export function marked(c: Context, m: Mark, w: number, h: number, size = 23): void {
  const y = h / 2, text = units.joined(m.figure), wide = Math.max(60, width(c, text, size) * 0.96), x = w / 2, up = size * 0.78, two = m.under ? size * 0.62 : 0
  inked(c, m.figure, x, y - two, size, m.ink, 'center')
  if (m.under) inked(c, m.under, x, y + two, size, m.ink, 'center')
  if (m.rule === 'at' || m.rule === 'below' || m.rule === 'between') line(c, [[x - wide / 2, y - up - two], [x + wide / 2, y - up - two]], m.ink, 2)
  if (m.rule === 'at' || m.rule === 'above' || m.rule === 'between') line(c, [[x - wide / 2, y + up + two], [x + wide / 2, y + up + two]], m.ink, 2)
  if (m.bad) for (const k of [1, -1]) line(c, [[x - wide / 2, y - up * k], [x + wide / 2, y + up * k]], m.ink, 2)
  if (m.own) { line(c, [[w - 10, h - 24], [w - 20, h - 11]], '#8fc7ea', 5); shape(c, [[w - 22, h - 13], [w - 17, h - 9], [w - 24, h - 6]], INK.white) }
  if (m.cold) for (let k = 0; k < 3; k++) { const a = (k * Math.PI) / 3; line(c, [[w - 16 - 8 * Math.cos(a), h - 16 - 8 * Math.sin(a)], [w - 16 + 8 * Math.cos(a), h - 16 + 8 * Math.sin(a)]], '#bfe6ff', 2) }
}
export const paced = (d: Desk, l: Leg): Mark => ({ figure: units.speed(l.speed ?? null, d.u.settings.units), rule: l.speed ? 'below' : null, ink: INK.white, own: false, bad: false, cold: false })
function figure(d: Desk, t: Times, l: Leg, c: Column): Figure | null {
  const set = d.u.settings.units, i = t.legs.findIndex((o) => o.key === l.key), own = t.ahead.get(l.key), n = d.s.navigator, k = t.board.live ? n.legs.findIndex((o) => o.key === l.key) : -1, before = t.legs[i - 1], active = k >= 0 && k === t.from
  const straight = before?.place && l.place ? geodesic(before.place, l.place) : null, long = k > 0 ? n.stretches[k].pieces.reduce((sum, o) => sum + length(o), 0) : (straight?.distance ?? null), distance = active ? (t.reading?.distance ?? null) : i === 0 || long === 0 ? null : long
  switch (c) {
    case 'distance': return units.distance(distance, set)
    case 'total': return units.distance(t.board.live ? (own?.distance ?? null) : t.legs.slice(1, i + 1).reduce((sum, o, j) => sum + (o.place && t.legs[j].place ? geodesic(t.legs[j].place!, o.place).distance : 0), 0) || null, set)
    case 'track': { const line = k > 0 ? n.stretches[k].own : null; return units.angle(active ? (t.reading?.course ?? null) : line ? at(line, 0).course : l.path[0] === 'H' ? (l.course ?? null) : (straight?.bearing ?? null), d.s.variation, set) }
    case 'safe': return units.altitude(l.place ? safe(d, l.place) : null, set)
    case 'arrival': return written(d, own?.time == null ? null : d.s.flight.time + own.time)
    case 'time': return { text: units.span(own && distance !== null && d.s.flight.speed > 10 ? distance / d.s.flight.speed : null), unit: '' }
    default: return null
  }
}

// ---- the list ----

const GUTTER = 26, NAME = 286, ROW = 78, BAR = 78
interface Row { high: number; leg?: Leg; make: (y: number) => Widget[] }
// lines is the plan as the page lists it: headers over procedures, airways and searches, a row for each leg, and Add Waypoint.
function lines(d: Desk, p: Page, b: Board, wide: number): Row[] {
  const { u } = d, t = times(d, b), out: Row[] = [], columns = u.settings.columns.filter((c) => c !== 'none'), each = (wide - GUTTER - NAME - 10) / Math.max(1, columns.length), active = b.live ? d.s.navigator.active : null
  const about = (what: string, l: Leg) => () => { top(u).about = { ...top(u).about, key: l.key }; ask(d, what) }
  const header = (name: string, press: () => void, extra?: { words: string; press: (() => void) | null }): Row => ({ high: 66, make: (y) => [key(GUTTER, y, wide - GUTTER - (extra ? 156 : 4), 60, name, press, { size: 20, name: `header ${name.split('\n')[0]}`, paint: (c) => { const rows = name.split('\n'), w = wide - GUTTER - (extra ? 156 : 4); rows.forEach((r, k) => write(c, trimmed(r, 58), w / 2, 30 + (k - (rows.length - 1) / 2) * 24, 20, INK.key, 'center')) } }), ...(extra ? [key(wide - 152, y, 148, 60, extra.words, extra.press, { size: 21 })] : [])] })
  const row = (l: Leg, first: boolean): Row => ({
    high: ROW, leg: l, make: (y) => {
      const live = l.key === active, spot = spotted(d, l), [name, under] = called(d, l), shown = l.path[0] === 'H' || !spot ? { kind: 'point', name, title: under, region: '', place: l.place ?? d.s.flight.place } as Spot : { ...spot, title: spot.title }
      const label = u.track && l.segment === 'enroute' && l.path === 'TF' && b.live ? '-p' : role(l), ink = live ? INK.magenta : INK.cyan
      const cells = columns.map((c, i): Widget => {
        const x = GUTTER + NAME + 6 + i * each
        if (c === 'altitude' || c === 'speed') {
          const mark = c === 'altitude' ? altitude(d, t, l) : paced(d, l), may = l.path[0] !== 'H' && !!l.place && l.key !== ORIGIN
          return key(x, y, each - 6, ROW - 6, '', may ? () => { top(u).about = { ...top(u).about, key: l.key }; open(d, 'constraint', { key: l.key, kind: c, index: p.about.index }) } : null, { name: `${c} ${name}`, value: ' ', paint: (cc) => marked(cc, mark, each - 6, ROW - 6) })
        }
        const f = figure(d, t, l, c)
        return zone(x, y, each - 6, ROW - 6, { name: `${c} ${name}`, paint: (cc) => { if (f) inked(cc, f, each - 22, (ROW - 6) / 2, 25, live ? INK.magenta : INK.white, 'right') } })
      })
      const ident = identity(d, GUTTER, y, NAME, ROW - 6, shown, about('leg', l), { ink, name: `leg ${name}` }), paint = ident.paint!
      const holds = l.path[0] === 'H'
      return [
        ident.press ? { ...ident, paint: (c: Context) => { if (holds || !spot) { if (under) write(c, under, 12, 15, 18, INK.white); write(c, name, 12, under ? 46 : 36, 29, holds || live ? ink : INK.white) } else paint(c); if (label) write(c, label, NAME - 50, 26, 20, INK.white, 'right'); if (holds) { const x = NAME - 26; c.beginPath(); c.roundRect(x - 8, 10, 16, 32, 8); c.strokeStyle = INK.white; c.lineWidth = 2.4; c.stroke() } } } as Widget : ident,
        zone(0, y - ROW / 2, GUTTER, ROW, { paint: (c) => {
          if (!live) return
          const n = d.s.navigator, foot = ROW - 6
          if (n.start && !n.start.vectors) { line(c, [[3, foot], [16, foot]], INK.magenta, 3); shape(c, [[24, foot], [14, foot - 7], [14, foot + 7]], INK.magenta); write(c, 'D', 9, foot, 18, INK.magenta, 'center', 700); return }
          if (!first) line(c, [[GUTTER - 2, 0], [6, 0], [6, foot], [14, foot]], INK.magenta, 3.4)
          else line(c, [[2, foot], [14, foot]], INK.magenta, 3.4)
          shape(c, [[GUTTER - 1, foot], [13, foot - 7], [13, foot + 7]], INK.magenta)
        } }), ...cells,
      ]
    },
  })
  const loaded = (o: Loaded, all: readonly Leg[]): void => {
    out.push(header(`${NAMED[o.kind]} – ${o.airport}\n${title(o)}`, () => { top(u).about = { ...top(u).about, kind: o.kind }; ask(d, 'procedure') }, { words: 'APT Info', press: () => { const a = o.kind === 'departure' ? b.plan.origin : b.plan.destination; if (a) open(d, 'waypoint', { kind: 'airport', spot: { kind: a.kind, name: a.identifier, title: a.name, region: a.region, place: a.place } }) } }))
    for (const l of all) out.push(row(l, t.legs[0] === l))
  }
  const add: Row = { high: ROW, make: (y) => [key(GUTTER, y, NAME, ROW - 6, 'Add Waypoint', t.legs.length < MOST ? () => { top(u).about = { ...top(u).about, key: null }; ask(d, 'add') } : null, { size: 25 })] }
  if (b.plan.departure) loaded(b.plan.departure, b.plan.departure.legs)
  else if (b.plan.origin) out.push(row(t.legs[0], true))
  const way = b.plan.enroute
  for (let i = 0; i < way.length; i++) {
    const l = way[i], name = l.pattern || l.airway, same = (o: Leg | undefined): boolean => !!o && (l.pattern ? o.pattern === l.pattern : !o.pattern && o.airway === l.airway)
    if (!name || same(way[i - 1])) { if (!name || !shut(d, b, l)) out.push(row(l, t.legs[0] === l)); else if (!same(way[i + 1])) out.push(row(l, false)); continue }
    const run = way.slice(i).findIndex((o) => !same(o)), last = way[run < 0 ? way.length - 1 : i + run - 1], closed = shut(d, b, l)
    out.push(header(`${l.pattern ? `SAR – ${l.pattern}` : `Airway – ${l.airway}.${last.name}`}${closed ? ' (collapsed)' : ''}`, about(l.pattern ? 'pattern' : 'airway', l)))
    if (!closed || last === l) out.push(row(l, t.legs[0] === l))
  }
  if (b.plan.arrival || b.plan.approach) {
    out.push(add)
    if (b.plan.arrival) loaded(b.plan.arrival, b.plan.arrival.legs)
    if (b.plan.approach) loaded(b.plan.approach, [...b.plan.approach.legs, ...b.plan.approach.missed])
    else if (b.plan.destination) out.push(row(t.legs[t.legs.length - 1], false))
  } else {
    if (b.plan.destination) out.push(row(t.legs[t.legs.length - 1], t.legs.length === 1))
    out.push(add)
  }
  return out
}
// shut is whether an airway or a search shows only its end. An airway that is being flown never does.
function shut(d: Desk, b: Board, l: Leg): boolean {
  if (l.pattern) return !!d.u.folded[l.pattern]
  const on = b.live && b.plan.enroute.find((o) => o.key === d.s.navigator.active)
  return d.u.collapsed && !(on && on.airway === l.airway)
}

// ---- the pages ----

export const plan = (d: Desk, p: Page): Sheet => legs(d, p)
export const stored = (d: Desk, p: Page): Sheet => legs(d, p)
function legs(d: Desk, p: Page): Sheet {
  const { u, s } = d, b = board(d, p), live = p.name === 'plan', wide = PAGE.w - 8, n = s.navigator
  if (p.ask === 'add' || p.ask === 'before' || p.ask === 'after') {
    const now = p.about.key ?? null, before = p.ask === 'add' || now === null ? (b.plan.approach || b.plan.arrival ? DESTINATION : null) : p.ask === 'before' ? now : after(b.plan, now)
    return pick(d, { title: 'Waypoint Identifier', done: (o) => { p.ask = ''; b.set(put(d, b.plan, o, before)) }, leave: quit(d) })
  }
  const asking = asked(d, p, b)
  if (asking && 'ground' in asking) return asking as Sheet
  const rows = lines(d, p, b, wide - 6), out: Widget[] = [], aside = live && u.aside ? n.legs.find((l) => l.key === n.active) : null, from = HEAD + 34 + (aside ? BAR : 0)
  let y = 2, active = -1
  for (const r of rows) { if (r.leg && r.leg.key === n.active && b.live) active = y; out.push(...r.make(y)); y += r.high }
  const high = PAGE.h - from - 4, columns = u.settings.columns.filter((c) => c !== 'none'), each = (wide - 6 - GUTTER - NAME - 10) / Math.max(1, columns.length)
  if (live && u.settings.follow && active >= 0 && s.time - u.touched > 10) u.touching.scroll.plan = Math.max(0, active - ROW)
  const widgets: Widget[] = [
    zone(PAGE.x + 2, HEAD, wide + 2, PAGE.h - HEAD - 2, { name: 'plan', paint: (c) => {
      box(c, 0, 0, wide + 2, PAGE.h - HEAD - 2, 6, INK.black, '#5a6572', 2)
      write(c, ends(b.plan), 14, 17, 23, INK.white)
      columns.forEach((k, i) => write(c, COLUMNS[k][0], GUTTER + NAME + 8 + (i + 0.5) * each, 17, 18, INK.label, 'center'))
    } }),
  ]
  if (aside) widgets.push(zone(PAGE.x + 6, HEAD + 34, wide - 6, BAR - 6, { name: `direct ${aside.name}`, paint: (c) => { // 3-133
    box(c, 0, 0, wide - 6, BAR - 6, 4, '#0b1118', INK.magenta, 1.6)
    DIRECT(c, 40, 36, INK.magenta, 24)
    write(c, aside.name, 84, 36, 30, INK.magenta)
    const r = read(n, here(s))
    if (r) { inked(c, units.angle(r.course, s.variation, u.settings.units), wide - 190, 36, 26, INK.magenta, 'right'); inked(c, units.distance(r.distance, u.settings.units), wide - 30, 36, 26, INK.magenta, 'right') }
  } }))
  return {
    title: live ? 'Active Flight Plan' : 'Edit Catalog Flight Plan', sign: 'plan', widgets, lists: [list(d, 'plan', PAGE.x + 6, from, wide - 4, high, out, y + 2)], menu: () => ask(d, live ? 'menu' : 'own'), over: asking as Layout | null,
  }
}

// ---- what is asked over it ----

function asked(d: Desk, p: Page, b: Board): Layout | Sheet | null {
  const { u, s } = d, n = s.navigator, k = p.about.key ?? null, l = k === null ? undefined : route(b.plan).find((o) => o.key === k), live = p.name === 'plan', set = u.settings, index = p.about.index
  switch (p.ask) {
    case 'menu': return menu(d, b)
    case 'own': return slide(d, 'Flight Plan Menu', [{ columns: 3, high: 92, items: [item('Preview', empty(b.plan) ? null : () => { quit(d)(); open(d, 'preview', { index }) }, { sign: 'plan' }), item('Comment', () => ask(d, 'comment', b.plan.name)), item('Edit Data Fields', () => ask(d, 'columns'))] }])
    case 'comment': return comment(d, index ?? -1)
    case 'delete': return confirm(d, 'Delete all waypoints in the\nactive flight plan?', () => clear(d))
    case 'invert': return confirm(d, 'Invert active flight plan?', () => { const way = invert(b.plan); u.aside = null; replace(d, way) })
    case 'store': return confirm(d, u.catalogue.length < 99 ? 'Flight plan stored in the catalog.' : 'Catalog is full.\nDelete a flight plan first.', null)
    case 'parallel': return beside(d, p)
    case 'refused': return confirm(d, p.about.name ?? '', null)
    case 'offset': return amount(d, 'distance', { title: 'Parallel Track Offset', most: 2, least: 1000, top: 99.5 * MILE, done: (v) => { u.aiming.distance = v; ask(d, 'parallel') }, shut: () => ask(d, 'parallel') })
    case 'columns': return pop('Edit Data Fields', 640, 250, (x, y, w) => ({ widgets: [...set.columns.map((c, i) => setting(x + i * (w / 3) + 3, y + 6, w / 3 - 6, 80, `Column ${i + 1}`, COLUMNS[c][0], () => ask(d, `column ${i}`))), key(x + w / 2 - 130, y + 98, 260, 70, 'Restore Defaults', () => { set.columns = ['altitude', 'track', 'distance'] }, { size: 23 })] }), quit(d))
    case 'column 0': case 'column 1': case 'column 2': {
      const i = Number(p.ask.slice(7)), all = (Object.keys(COLUMNS) as Column[]).filter((c) => c !== 'speed' || set.speeds)
      return choose(d, `Select Column ${i + 1}`, all.map((c) => [c === 'none' ? 'None' : `${COLUMNS[c][0]} – ${COLUMNS[c][1]}`, c] as const), set.columns[i], (c) => { set.columns = set.columns.map((o, j) => (j === i ? c : o)); ask(d, 'columns') }, 540, () => ask(d, 'columns'))
    }
    case 'cold': return chill(d, b)
    case 'temperature': return number(d, { title: 'Destination Temperature', unit: set.units.temperature === 'celsius' ? '°C' : '°F', most: 3, least: -99, top: 199, negative: true, done: (v) => { const t = set.units.temperature === 'celsius' ? v : ((v - 32) * 5) / 9; warm(d, b, t); ask(d, 'cold') }, shut: () => ask(d, 'cold') })
    case 'leg': return l ? options(d, p, b, l) : null
    case 'activate': return l ? activating(d, b, l) : null
    case 'remove': return l ? confirm(d, l.path[0] === 'H' ? 'Remove Holding Pattern?' : `Remove ${called(d, l)[0]}?`, () => b.set(drop(b.plan, l))) : null
    case 'exit': return confirm(d, `Exit Hold at ${l?.name ?? ''}?`, () => resume(n))
    case 'along': return l ? along(d, p, b, l) : null
    case 'airway': return l ? slide(d, 'Airway Options', [{ columns: 3, high: 84, items: [item('Collapse All Airways', () => { u.collapsed = !u.collapsed }, { lamp: u.collapsed }), item('Select Airway', () => { const all = route(b.plan), i = all.findIndex((o) => o.key === l.key); quit(d)(); open(d, 'airway', { key: all[i - 1]?.key ?? null, index, source: l.airway, name: l.airway }) }), item('Remove Airway', () => ask(d, 'unairway'))] }]) : null
    case 'unairway': return l ? confirm(d, `Remove airway ${l.airway} from flight plan?`, () => b.set(unway(b.plan, l))) : null
    case 'pattern': return l ? slide(d, 'Search & Rescue Options', [{ columns: 4, high: 84, items: [item('Collapse Search Pattern', () => { u.folded[l.pattern] = !u.folded[l.pattern] }, { lamp: !!u.folded[l.pattern], size: 21 }), item('Insert Before', () => ask(d, 'before')), item('Select Pattern', () => { quit(d)(); const all = route(b.plan), i = all.findIndex((o) => o.pattern === l.pattern); open(d, 'pattern', { key: all[i - 1]?.key ?? null, index, name: l.pattern, spot: { kind: 'point', name: l.pattern.split(' – ')[1] ?? '', title: '', region: '', place: l.place! }, search: u.searches[l.pattern] ?? null }) }), item('Remove Pattern', () => ask(d, 'unpattern'))] }]) : null
    case 'unpattern': return l ? confirm(d, 'Remove Search & Rescue pattern?', () => b.set(gather(b.plan, l.pattern))) : null
    case 'procedure': {
      const kind = (p.about.kind ?? 'approach') as Loaded['kind'], name = NAMED[kind], o = b.plan[kind]
      const approach = kind === 'approach' && live ? [item('Activate Approach', () => { quit(d)(); start(d) }), item('Activate Vectors to Final', () => { quit(d)(); start(d, true) }), item('Activate Missed Approach', o?.missed.length && b.live ? () => { quit(d)(); missing(d) } : null)] : []
      return o ? slide(d, `${name} Options`, [{ columns: approach.length ? 3 : 2, high: 84, items: [...approach, item(`Select ${name}`, live ? () => { quit(d)(); open(d, 'procedure', { kind }) } : null), item(`Remove ${name}`, () => ask(d, 'unload'))] }]) : null
    }
    case 'unload': { const kind = (p.about.kind ?? 'approach') as Loaded['kind'], o = b.plan[kind]; return o ? confirm(d, `Remove ${o.name}\nfrom flight plan?`, () => b.set(unload(b.plan, kind))) : null }
    default: return starting(d, p)
  }
}
export const drop = (plan: Plan, l: Leg): Plan => (l.key === DESTINATION ? arrive(plan, null) : remove(plan, l.key))
const unway = (plan: Plan, l: Leg): Plan => {
  const i = plan.enroute.findIndex((o) => o.key === l.key), run = plan.enroute.slice(i).findIndex((o) => o.airway !== l.airway), end = run < 0 ? plan.enroute.length : i + run
  return { ...plan, enroute: plan.enroute.filter((_, j) => j < i || j >= end) }
}
// bare is a plan as the catalogue takes it: without the altitudes and speeds set in it (3-86).
export const bare = (plan: Plan): Plan => {
  const strip = (all: Leg[]): Leg[] => all.map((l) => ({ ...l, chosen: null })), loaded = (o: Loaded | null) => o && { ...o, legs: strip(o.legs), missed: strip(o.missed) }
  return { ...plan, enroute: strip(plan.enroute), departure: loaded(plan.departure), arrival: loaded(plan.arrival), approach: loaded(plan.approach) }
}
function menu(d: Desk, b: Board): Layout {
  const { u } = d, none = empty(b.plan), set = u.settings, go = (what: string) => () => ask(d, what)
  return slide(d, 'Flight Plan Menu', [{ columns: 4, high: 92, items: [
    item('Catalog', () => { quit(d)(); open(d, 'catalogue') }), item('Store', none ? null : () => { if (u.catalogue.length < 99) u.catalogue.push(bare(b.plan)); ask(d, 'store') }), item('Invert', none ? null : go('invert')), item('Delete', none ? null : go('delete')),
    u.track ? item('Remove PTK', () => { quit(d)(); parallel(d, null) }) : item('Parallel Track', none ? null : go('parallel')), item('VNAV', () => { quit(d)(); open(d, 'vertical') }), item('Edit Data Fields', go('columns')), item('Temperature COMP', b.plan.approach ? go('cold') : null, { lamp: u.cold !== null }),
    item('Auto Scroll', () => { set.follow = !set.follow }, { lamp: set.follow }), item('Collapse All Airways', b.plan.enroute.some((l) => l.airway) ? () => { u.collapsed = !u.collapsed } : null, { lamp: u.collapsed }),
  ] }])
}
function options(d: Desk, p: Page, b: Board, l: Leg): Layout {
  const { u, s } = d, n = s.navigator, own = l.segment === 'enroute' || l.key === ORIGIN || l.key === DESTINATION, inside = b.plan.enroute.some((o) => o.key === l.key), holds = l.path[0] === 'H', index = p.about.index, spot = spotted(d, l), all = route(b.plan), i = all.findIndex((o) => o.key === l.key), full = all.length >= MOST, live = p.name === 'plan', free = flanks(b.plan, l.key)
  const leave = (then: () => void) => () => { quit(d)(); then() }, going = b.live && n.active === l.key
  if (holds) return slide(d, `Hold Options – ${l.name}`, [{ columns: 3, high: 84, items: [
    going ? item('Exit Hold', n.suspended ? () => ask(d, 'exit') : null) : item('Hold Activate', live ? () => ask(d, 'activate') : null), item('Edit Hold', l.path === 'HM' && l.segment !== 'missed' ? leave(() => open(d, 'hold', { key: l.key, index, spot })) : null), item('Remove', () => ask(d, 'remove')),
  ] }])
  return slide(d, `Waypoint Options – ${called(d, l)[0]}`, [{ columns: 4, high: 84, items: [
    item('Activate Leg', live && i > 0 ? () => ask(d, 'activate') : null, { size: 22 }), item('Insert Before', full || !own || (l.key === ORIGIN && !!b.plan.departure) ? null : () => ask(d, 'before'), { size: 22 }), item('Insert After', full || !own ? null : () => ask(d, 'after'), { size: 22 }), item('Along Track', full || (!free.before && !free.after) ? null : () => { p.about.name = free.before ? 'before' : 'after'; ask(d, 'along') }, { size: 22 }),
    item('Hold at Waypoint', !spot || (l.segment === 'missed') ? null : leave(() => open(d, 'hold', { key: l.key, index, spot })), { size: 22 }), item('Load Procedure', live ? leave(() => open(d, 'procedures')) : null, { size: 22 }), item('Load Airway', inside && !!spot ? leave(() => open(d, 'airway', { key: l.key, index })) : null, { size: 22 }), item('Load SAR', !full && own && spot ? leave(() => open(d, 'pattern', { key: l.key, index, spot })) : null, { size: 22 }),
    item('Waypoint Info', spot ? leave(() => { remember(u, spot); open(d, 'waypoint', { kind: kindred(spot), spot }) }) : null, { size: 22 }), item('Fly Over Waypoint', inside && l.path === 'TF' ? () => b.set(amend(b.plan, l.key, { overfly: !l.overfly })) : null, { lamp: !!l.overfly, size: 21 }), item('Remove', () => ask(d, 'remove'), { size: 22 }),
  ] }])
}
// activating asks before a leg is made the one flown, with the leg drawn (3-112).
function activating(d: Desk, b: Board, l: Leg): Layout {
  const all = route(b.plan), i = all.findIndex((o) => o.key === l.key), before = called(d, all[i - 1] ?? l)[0], holds = l.path[0] === 'H'
  return pop(holds ? 'Activate Hold?' : 'Activate Leg?', 560, 270, (x, y, w, h) => ({ widgets: [
    zone(x, y, w, 100, { paint: (c) => {
      if (holds) { c.beginPath(); c.roundRect(w / 2 - 80, 22, 160, 50, 25); c.strokeStyle = INK.magenta; c.lineWidth = 4; c.stroke(); write(c, l.name, w / 2, 48, 26, INK.magenta, 'center'); return }
      write(c, before, w * 0.2, 50, 30, INK.white, 'center'); line(c, [[w * 0.38, 50], [w * 0.58, 50]], INK.magenta, 4); shape(c, [[w * 0.63, 50], [w * 0.57, 40], [w * 0.57, 60]], INK.magenta); write(c, called(d, l)[0], w * 0.8, 50, 30, INK.magenta, 'center')
    } }), key(x + w / 2 - 200, y + h - 78, 190, 72, 'Activate', () => { quit(d)(); fly(d, l.key) }, { size: 26 }), key(x + w / 2 + 10, y + h - 78, 190, 72, 'Cancel', quit(d), { size: 26 }),
  ] }), quit(d))
}
// along asks how far before or after a waypoint one is to be put on the way (3-116).
function along(d: Desk, p: Page, b: Board, l: Leg): Sheet {
  const back = p.about.name !== 'after', free = flanks(b.plan, l.key), { size } = measure(d, 'distance')
  return amount(d, 'distance', {
    title: `Along Track Offset – ${l.name}`, most: 3, least: 1000, top: 200 * MILE, under: `${back ? 'Before' : 'After'} ${l.name}`, keys: [{ words: 'Before', press: free.before ? () => { p.about.name = 'before' } : null, chosen: back }, { words: 'After', press: free.after ? () => { p.about.name = 'after' } : null, chosen: !back }], shut: () => undefined,
    done: (v) => {
      const made = apart(b.plan, l.key, back ? -v : v, `${l.name}${back ? '-' : '+'}${Math.round(v / size)}`)
      if (made) { p.ask = ''; b.set(made) } else d.u.typed.wrong = 'Offset distance is longer than\nthe leg it lies on.'
    },
  })
}
function beside(d: Desk, p: Page): Layout {
  const { u } = d, a = u.aiming, now = d.s.navigator.legs.find((l) => l.key === d.s.navigator.active)
  return pop('Parallel Track', 600, 330, (x, y, w, h) => ({ widgets: [
    setting(x + 10, y + 10, w / 2 - 16, 90, 'Offset', { text: String(Math.round(a.distance / measure(d, 'distance').size)), unit: measure(d, 'distance').unit }, () => ask(d, 'offset', keyed(d, 'distance', a.distance))), setting(x + w / 2 + 6, y + 10, w / 2 - 16, 90, 'Direction', a.side === 'left' ? 'Left' : 'Right', () => { a.side = a.side === 'left' ? 'right' : 'left' }),
    words(x + w / 2, y + 130, now ? `${now.name || ''}-p` : '', 22, { align: 'center', ink: INK.magenta }),
    icon(x + w / 2 - 110, y + h - 100, 220, 94, 'Activate', 'parallel', () => { const why = parallel(d, { ...a }); if (why) { p.about.name = why; ask(d, 'refused') } else p.ask = '' }, { size: 26 }),
  ] }), quit(d))
}
// chill is the page that raises the approach's altitudes in cold air (3-96).
function chill(d: Desk, b: Board): Layout {
  const { u } = d, set = u.settings.units, final = b.plan.approach?.legs.find((l) => l.role === 'final'), high = final?.limit?.altitude ?? null, column = (x: number, y: number, name: string, value: Figure | string, ink: string = INK.white): Widget[] => [words(x, y, name, 19, { align: 'center', ink: INK.label }), { ...words(x, y + 32, '', 25, { align: 'center' }), value, tint: ink }]
  return pop('Destination Temperature Compensation', 640, 330, (x, y, w, h) => ({ widgets: [
    ...column(x + w / 2, y + 12, 'Destination', b.plan.destination?.identifier ?? '____'), ...column(x + w * 0.18, y + 88, 'FAF', final?.name ?? '_____'), ...column(x + w * 0.48, y + 88, 'FAF ALT', units.altitude(high, set)), ...column(x + w * 0.8, y + 88, 'FAF COMP ALT', units.altitude(high === null || u.cold === null ? null : raised(b.plan, high, u.cold), set), INK.magenta),
    key(x + 20, y + h - 92, w / 2 - 30, 86, 'Temperature Compensation', () => { if (u.cold === null) ask(d, 'temperature'); else warm(d, b, null) }, { lamp: u.cold !== null, size: 23 }), setting(x + w / 2 + 10, y + h - 92, w / 2 - 30, 86, 'TEMP at DEST', units.temperature(u.cold, set), () => ask(d, 'temperature')),
  ] }), quit(d))
}
// raised is an altitude over a field as it must be flown by the altimeter in air of a temperature at the field: by the ICAO's rule for cold air, and never lowered in warm.
export function raised(plan: Plan, high: number, celsius: number): number {
  const field = plan.destination?.place.altitude ?? 0, over = Math.max(0, high - field), usual = 15 - 0.0065 * field
  return high + Math.max(0, (over * (usual - celsius)) / (273.15 + celsius - 0.00325 * over))
}
function warm(d: Desk, b: Board, celsius: number | null): void {
  d.u.cold = celsius
  const way = b.plan.approach
  if (!way) return
  const cold = d.u.cold
  b.set({ ...b.plan, approach: { ...way, legs: way.legs.map((l) => (!l.chosen || !l.limit ? l : { ...l, chosen: cold === null ? l.limit : { ...l.limit, altitude: raised(b.plan, l.limit.altitude, cold) } })) } })
}
