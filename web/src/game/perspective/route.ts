// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The touch controllers' pages about the route: the flight plan and all that
// is done to it, direct-to, holds, procedures, waypoints and what is nearest.
// After the pilot's guide (190-02955-03 Rev A), section 5.

import { destination, geodesic, type Place } from '../earth'
import { type Airport, type Airspace, inside, type Procedure, type Threshold, type Transition } from '../garmin/database'
import * as guide from '../garmin/guidance'
import * as plans from '../garmin/plan'
import { turned } from '../garmin/path'
import { ask, back, body, choices, choose, column, confirm, type Desk, go, home, KINDS, last, mark, number, pair, pane, SCREENS, seek, tab, tabs, take, tell, title, toward, until } from './desk'
import { bearing, clock, D, decimals, far, FOOT, INK, KNOT, MILE } from './paint'
import { degrees, hour } from './pane'
import * as radios from './radio'
import { key, type Layout, panel, type Widget, words } from './touch'
import { direct, type Draft, edit, filed, fly, here, magnetic, nearest, restore, ROLE, type Spot, type Unit } from './unit'
import { NAMES, wind } from './pages'

const three = (u: Unit, course: number): string => bearing(magnetic(u, course))
const feet = (m: number): string => String(Math.round(m / FOOT))
const back2 = (x: Desk, name: string): void => { if (last(x)?.name === name) back(x) }

// ---- the plan ----

// Book is one of the two plans, and how it is changed.
interface Book { plan: plans.Plan; standby: boolean; set: (p: plans.Plan) => void }
const book = (x: Desk, which = ''): Book => (which === 'standby' ? { plan: x.u.standby, standby: true, set: (p) => { x.u.standby = p } } : { plan: filed(x.u), standby: false, set: (p) => edit(x.u, p) })
const put = (plan: plans.Plan, s: Spot, before: number | null): plans.Plan => ('kind' in s ? plans.insert(plan, s, before) : plans.point(plan, s.identifier, s.place, before))
// after is what an enroute leg put in behind another stands before: null is last.
const after = (plan: plans.Plan, leg: number): number | null => { const i = plan.enroute.findIndex((l) => l.key === leg); return i < 0 ? (plan.enroute[0]?.key ?? null) : (plan.enroute[i + 1]?.key ?? null) }
const field = (x: Desk, name: string, pick: (a: Airport) => void): void => seek(x, name, (s) => { if ('runways' in s) pick(s); else tell(x, `${s.identifier} is not an airport.`) })
// spot is a leg's own waypoint, from the database where it is there.
const spot = (x: Desk, l: plans.Leg): Spot | null => {
  if (!l.place) return null
  const e = x.w.database?.named(l.name, l.place)[0], w = e && geodesic({ ...e, altitude: 0 }, l.place).distance < 200 ? x.w.database!.waypoint(e) : null
  return w ?? { identifier: l.name, place: l.place }
}
// alone is a runway without a published procedure: a departure of its threshold, or the straight visual approach the unit makes for it.
function alone(kind: 'departure' | 'approach', end: Threshold): Procedure {
  const none = { runway: end.name, vertical: false, minimum: null, transitions: [], missed: [] }, name = `RW${end.name}`
  if (kind === 'departure') return { ...none, kind, name, guidance: '', slope: null, crossing: null, parts: [{ path: 'IF', name, place: end.place }] }
  const slope = end.slope || 3 * D, crossing = end.crossing ?? 50 * FOOT, out = (miles: number): Place => ({ ...destination(end.place, end.bearing + Math.PI, miles * MILE), altitude: 0 })
  const limit = { rule: 'above' as const, altitude: end.place.altitude + crossing + 2.5 * MILE * Math.tan(slope) }
  return { ...none, kind, name: `VISUAL ${end.name}`, guidance: 'visual', slope, crossing, parts: [{ path: 'IF', name: 'STRGHT', place: out(5), role: 'initial' }, { path: 'TF', name: 'FINAL', place: out(2.5), role: 'final', limit }, { path: 'TF', name, place: end.place, role: 'missed' }] }
}
const ends = (a: Airport | null) => (a?.runways ?? []).flatMap((r) => r.ends.map((e) => ({ runway: r, end: e })))
const strip = (x: Desk, a: Airport, pick: (e: Threshold) => void): void => choose(x, 'Select Runway', ends(a).map(({ runway, end }) => { const w = wind(x, end.bearing); return { words: `${end.name}   ${feet(runway.length)} x ${feet(runway.width)}FT   ${/ASP|CON|PEM|BIT/.test(runway.surface) ? 'Hard' : 'Soft'}`, value: `${w.head >= 0 ? '▼' : '▲'} ${Math.round(Math.abs(w.head) / KNOT)}KT   ${w.cross >= 0 ? '◀' : '▶'} ${Math.round(Math.abs(w.cross) / KNOT)}KT`, press: () => pick(end) } }))

const TALL = 72
// list is a plan's lines as they stand on the screen: headings, legs with their altitudes, and what adds to it.
function list(x: Desk, b: Book, chosen: number | string | null) {
  const u = x.u, n = u.navigator, plan = b.plan, live = !b.standby && !u.away, rows: { high: number; widgets: (y: number) => Widget[] }[] = [], which = b.standby ? 'standby' : ''
  const legs = live ? n.legs : plans.route(plan), trip = new Map(live ? guide.trip(n, here(u)).map((t) => [t.leg.key, t.distance]) : []), down = new Map(live ? guide.targets(n, here(u)).map((t) => [t.leg.key, t.angle]) : [])
  const options = (name: string, more = {}) => () => { if (/ options$/.test(last(x)?.name ?? '')) back(x); go(x, name, { about: which, ...more }) }
  const head = (name: string, press: (() => void) | null, value?: string, on = false) => { rows.push({ high: TALL, widgets: (y) => [key(0, y + 2, 488, TALL - 4, name, press, { size: 20, ink: name.startsWith('Add') ? INK.white : INK.cyan, value, tint: INK.white, chosen: on })] }) }
  let behind: { row: number } | null = null
  const line = (l: plans.Leg, index: number, off = false) => {
    const i = legs.findIndex((m) => m.key === l.key), from = legs[i - 1], active = !b.standby && (off || live) && l.key === n.active, ink = active ? INK.magenta : INK.white
    const own = off ? guide.remaining(n, here(u), index) : active ? (trip.get(l.key) ?? null) : from?.place && l.place ? geodesic(from.place, l.place).distance : null
    const angle = down.get(l.key), holds = l.path[0] === 'H', heading = l.path[0] === 'V'
    const s = l.place && !holds ? spot(x, l) : null, under = l.role ? ROLE[l.role] : l.airway || (s ? title(s) : '')
    const before = behind
    behind = { row: rows.length }
    const lead = active && !off && before && rows.length - before.row === 1
    rows.push({
      high: TALL, widgets: (y): Widget[] => [
        ...(active ? [{ kind: 'path', x: 4, y: y - TALL / 2, w: 0, h: 0, ink: INK.magenta, points: lead ? [[12, 0], [2, 0], [2, TALL], [12, TALL]] : [[-2, TALL], [12, TALL]] } as Widget] : []),
        key(20, y + 2, 202, TALL - 4, holds ? `HOLD ${l.distance ? `${far(l.distance)}NM` : clock(l.time ?? 60, false)}` : heading ? `hdg ${three(u, l.course ?? 0)}°` : '', off ? () => undefined : options('waypoint options', { key: l.key }), { size: 14, align: 'left', value: l.name || 'manseq', under: holds || heading ? undefined : under.slice(0, 22), tint: active ? INK.magenta : INK.cyan, ink: active ? INK.magenta : INK.white, chosen: chosen === l.key }),
        ...(s && !holds && !heading ? [{ kind: 'mark', x: 202, y: y + 24, w: 0, h: 0, icon: mark(l.kind === 'runway' ? { kind: 'runway' } : s), size: 18 } as Widget] : []),
        key(226, y + 2, 112, TALL - 4, '', holds ? null : () => climb(x, off ? { plan: n.plan, standby: false, set: (p) => guide.adopt(n, p) } : b, l), { value: l.chosen ? `${feet(l.chosen.altitude)}FT` : '_____FT', size: 15, tint: l.chosen && !l.angle && l.segment !== 'enroute' ? INK.white : INK.cyan }),
        words(486, y + 22, angle === undefined ? '_.__°' : `-${decimals(angle / D, 2)}°`, 17, { align: 'right', ink: angle !== undefined && l.angle !== null ? INK.cyan : INK.white }), words(486, y + 50, own === null ? '____NM' : `${far(own)}NM`, 17, { align: 'right', ink }),
      ],
    })
  }
  if (!b.standby && u.away) { head('Offroute Direct To', null); n.legs.forEach((l, i) => line(l, i, true)); behind = null }
  const section = (l: plans.Loaded | null, kind: 'departure' | 'arrival' | 'approach') => { if (!l) return; head(`${kind[0].toUpperCase()}${kind.slice(1)} – ${l.airport}-${l.name}${l.transition ? `.${l.transition}` : ''}`, options('procedure options', { about: `${which}/${kind}` }), undefined, chosen === kind); l.legs.forEach((m, i) => line(m, i)) }
  if (plan.origin) head(`Origin – ${plan.origin.identifier}`, options('origin options'), plan.departure ? undefined : 'Select Runway', chosen === 'origin')
  else head('Add Origin', () => field(x, 'Origin', (a) => b.set(plans.depart(book(x, which).plan, a))))
  if (plan.departure) section(plan.departure, 'departure')
  else if (plan.origin) line(plans.route({ ...plan, enroute: [], arrival: null, approach: null, destination: null })[0], 0)
  head('Enroute', () => choose(x, 'Enroute Options', [{ words: 'Remove Enroute', off: !plan.enroute.length, press: () => b.set({ ...book(x, which).plan, enroute: [] }) }]))
  plan.enroute.forEach((l, i) => line(l, i))
  head('Add Waypoint or Route', () => add(x, which, null))
  if (plan.destination) head(`Destination – ${plan.destination.identifier}`, options('destination options'), undefined, chosen === 'destination')
  else head('Add Destination', () => field(x, 'Destination', (a) => b.set(plans.arrive(book(x, which).plan, a))))
  section(plan.arrival, 'arrival')
  section(plan.approach, 'approach')
  if (plan.approach?.missed.length) { head('Missed Approach', () => tell(x, 'The missed approach is flown when the go-around button is pressed or its first leg is activated.')); plan.approach.missed.forEach((m, i) => line(m, i)) }
  if (!plan.approach && plan.destination) line(plans.route({ ...plan, enroute: [], origin: null, departure: null, arrival: null })[0], 0)
  return rows
}
// add puts a waypoint in before a leg, or last.
const add = (x: Desk, which: string, before: number | null): void => seek(x, 'Waypoint', (s) => { const b = book(x, which); b.set(put(b.plan, s, before)) })
const climb = (x: Desk, b: Book, l: plans.Leg): void => {
  const set = (chosen: plans.Leg['chosen']) => { const now = b.standby ? book(x, 'standby') : b; now.set(plans.amend(b.standby ? now.plan : b.plan, l.key, { chosen, angle: null })) }
  ask(x, { title: 'Enter Altitude', kind: 'figures', text: l.chosen ? feet(l.chosen.altitude) : '', most: 5, unit: 'FT', done: (t) => { if (!t || Number(t) > 50000) return false; set({ rule: 'at', altitude: Number(t) * FOOT }); return true }, modes: [{ words: 'MSL', chosen: true, press: () => undefined }, { words: 'Remove', off: !l.chosen, press: () => { back(x); set(null) } }] })
}
function sheet(x: Desk, b: Book, name: string, chosen: number | string | null, over: Widget[] = []): Layout {
  const u = x.u, plan = b.plan, narrow = over.length > 0, top = 38, step = 88, left = (i: number, words_: string, press: (() => void) | null, icon?: string) => key(8, top + i * step, 96, step - 6, words_, press, { size: 16, icon })
  const names = `${plan.origin?.identifier ?? '______'} / ${plan.destination?.identifier ?? '______'}`
  const rows = list(x, b, chosen)
  const side = b.standby
    ? [left(0, 'Activate Standby', plans.route(plan).length ? () => confirm(x, 'Activate the standby flight plan in place of the active one?', () => { const old = filed(u); u.away = null; u.navigator.active = null; u.navigator.start = null; edit(u, plan); u.standby = old; guide.begin(u.navigator); until(x, 'flight plan') }) : null), left(1, 'PROC', () => go(x, 'procedures', { about: 'standby' })), left(2, 'Active Flight Plan', () => until(x, 'flight plan')), left(3, 'VNAV', null), left(4, 'Flight Plan Options', () => go(x, 'flight plan options', { about: 'standby' }))]
    : [left(0, '', () => straight(x, null), 'direct'), left(1, 'PROC', () => go(x, 'procedures')), left(2, 'Standby Flight Plan', () => go(x, 'standby')), left(3, 'VNAV', () => go(x, 'descent')), left(4, 'Flight Plan Options', () => go(x, 'flight plan options'))]
  return {
    title: name, widgets: [...side, words(118, 46, names, 17), ...(narrow ? over : [words(394, 46, 'ALT', 15, { align: 'center' }), words(604, 46, 'FPA / DIS', 15, { align: 'right' })])],
    list: column(`plan ${b.standby}`, 112, 58, narrow ? 122 : 498, 416, rows),
  }
}
SCREENS['flight plan'] = (x) => sheet(x, book(x), 'Active Flight Plan', null)
SCREENS.standby = (x) => sheet(x, book(x, 'standby'), 'Standby Flight Plan', null)
type Option = readonly [string, (() => void) | null, Partial<Widget>?]
const options = (list_: readonly (Option | null)[]): Widget[] => list_.flatMap((o, i) => (o ? [key(242 + (i % 3) * 124, 38 + Math.floor(i / 3) * 88, 120, 82, o[0], o[1], { size: 16, ...o[2] })] : []))
// done closes a menu once what it holds is chosen.
const done = (x: Desk, f: () => void) => () => { back(x); f() }

SCREENS['waypoint options'] = (x, p) => {
  const b = book(x, p.about), u = x.u, l = plans.find(b.plan, p.key!)
  if (!l) { back(x); return sheet(x, b, 'Active Flight Plan', null) }
  const own = b.plan.enroute.some((m) => m.key === l.key), s = l.place ? spot(x, l) : null, hold = l.path === 'HM', name = l.name || 'manseq', next = plans.route(b.plan)
  const origin = l.key === plans.ORIGIN || l.segment === 'departure', before = own ? l.key : origin ? (b.plan.enroute[0]?.key ?? null) : null, which = p.about ?? ''
  const airways = own && l.place && !hold ? [...new Set((x.w.database?.ways(l.place, 100) ?? []).filter((w) => geodesic(w.from, l.place!).distance < 50 || geodesic(w.to, l.place!).distance < 50).map((w) => w.airway))] : []
  return sheet(x, b, 'Waypoint Options', l.key, options([
    [`Insert Before ${name}`, own && !hold ? done(x, () => add(x, which, l.key)) : null], [`Insert After ${name}`, (own || origin) && !hold ? done(x, () => add(x, which, own ? after(b.plan, l.key) : before)) : null], ['Insert Heading Leg', own && !hold ? done(x, () => number(x, 'Heading', Math.round(magnetic(u, u.flight.heading) / D) % 360 || 360, '°', 3, [1, 360], (v) => { const now = book(x, which); now.set(plans.head(now.plan, turned(v * D + u.variation), after(now.plan, l.key))) })) : null],
    [name, !b.standby && s ? done(x, () => straight(x, s, l.key)) : null, { icon: 'direct', ink: INK.cyan }], ['Activate Leg to Waypoint', !b.standby && next.findIndex((m) => m.key === l.key) > 0 ? done(x, () => confirm(x, `Activate Leg to ${name}?`, () => { fly(u, l.key) })) : null], ['Along Track Waypoint', own && l.place && !hold ? done(x, () => choose(x, 'Along Track Waypoint', (['Before', 'After'] as const).map((side) => ({ words: `${side} ${name}`, press: () => number(x, 'Offset Distance', 5, 'NM', 3, [1, 500], (v) => { const now = book(x, which), out = plans.offset(now.plan, l.key, (side === 'Before' ? -v : v) * MILE, `${name}${side === 'Before' ? '-' : '+'}${v}`); if (out) now.set(out); else tell(x, 'That is past the next waypoint.') }) })))) : null],
    ['Load Airway', airways.length ? done(x, () => choose(x, 'Select Airway', airways.map((a) => ({ words: a, press: () => airway(x, which, l, a) })))) : null], [hold ? 'Edit Hold' : 'Hold at Waypoint', l.place ? done(x, () => circle(x, which, l)) : null], ['Waypoint Info', s ? done(x, () => go(x, 'waypoint', { waypoint: s })) : null],
    [hold ? 'Remove Hold' : 'Remove WPT(s)', l.segment === 'missed' && !hold ? null : done(x, () => confirm(x, `Remove ${hold ? 'Hold' : name}?`, () => { const now = book(x, which); now.set(plans.remove(now.plan, l.key)) }))], ['Exit Hold', !b.standby && hold && u.navigator.active === l.key && u.navigator.suspended ? done(x, () => guide.resume(u.navigator)) : null], null,
  ]))
}
function airway(x: Desk, which: string, l: plans.Leg, name: string): void {
  void x.w.database?.airway(name).then((a) => {
    if (!a) return
    choose(x, `${name} Exit`, a.fixes.filter((f) => f.identifier !== l.name).map((f) => ({ words: f.identifier, press: () => { const b = book(x, which), out = plans.follow(b.plan, l.key, a, f.identifier); if (out) b.set(out) } })))
  })
}
SCREENS['origin options'] = (x, p) => {
  const b = book(x, p.about), a = b.plan.origin, which = p.about ?? ''
  return sheet(x, b, 'Origin Options', 'origin', options([
    ['Select Origin Airport', done(x, () => field(x, 'Origin', (n) => { const now = book(x, which); now.set(plans.depart(now.plan, n)) }))], ['Waypoint Info', a ? done(x, () => go(x, 'waypoint', { waypoint: a })) : null], null,
    ['Select Departure Runway', a && a.runways.length ? done(x, () => strip(x, a, (e) => { const now = book(x, which); now.set(plans.load(now.plan, a, alone('departure', e))) })) : null], ['Takeoff Data', done(x, () => go(x, 'takeoff'))], null,
    ['Select Departure', a?.procedures.some((q) => q.kind === 'departure') ? done(x, () => select(x, 'departure', a, which)) : null], null, null, ['Remove Origin Airport', a ? done(x, () => { const now = book(x, which); now.set(plans.depart(now.plan, null)) }) : null], null, null,
  ]))
}
SCREENS['destination options'] = (x, p) => {
  const b = book(x, p.about), a = b.plan.destination, which = p.about ?? ''
  return sheet(x, b, 'Destination Options', 'destination', options([
    ['Select Destination Airport', done(x, () => field(x, 'Destination', (n) => { const now = book(x, which); now.set(plans.arrive(now.plan, n)) }))], ['Waypoint Info', a ? done(x, () => go(x, 'waypoint', { waypoint: a })) : null], null,
    ['Select Arrival Runway', a && a.runways.length ? done(x, () => strip(x, a, (e) => { const now = book(x, which); now.set(plans.load(now.plan, a, alone('approach', e))) })) : null], ['Landing Data', done(x, () => go(x, 'landing'))], null,
    ['Select Arrival', a?.procedures.some((q) => q.kind === 'arrival') ? done(x, () => select(x, 'arrival', a, which)) : null], ['Select Approach', a ? done(x, () => select(x, 'approach', a, which)) : null], null, ['Remove Destination Airport', a ? done(x, () => { const now = book(x, which); now.set(plans.arrive(now.plan, null)) }) : null], null, null,
  ]))
}
const airborne = (u: Unit) => !u.flight.grounded
const approach = (x: Desk): (() => void) | null => { const l = filed(x.u).approach?.legs.find((m) => m.path !== 'IF' || m.place); return l && airborne(x.u) ? () => { restore(x.u); guide.direct(x.u.navigator, l.key, here(x.u)); x.u.source = 'gps' } : null }
const vectors = (x: Desk): (() => void) | null => (filed(x.u).approach && airborne(x.u) ? () => { restore(x.u); guide.vectors(x.u.navigator, here(x.u)); x.u.source = 'gps' } : null)
const missed = (x: Desk): (() => void) | null => { const l = filed(x.u).approach?.missed[0]; return l && airborne(x.u) ? () => { fly(x.u, l.key) } : null }
SCREENS['procedure options'] = (x, p) => {
  const [which, kind] = p.about!.split('/') as [string, Procedure['kind']], b = book(x, which), a = kind === 'departure' ? b.plan.origin : b.plan.destination, name = `${kind[0].toUpperCase()}${kind.slice(1)}`, close = (f: (() => void) | null) => f && done(x, f)
  return sheet(x, b, `${name} Options`, kind, options([
    [`Select ${name}`, a ? done(x, () => select(x, kind, a, which)) : null], [`Remove ${name}`, done(x, () => { const now = book(x, which); now.set(plans.unload(now.plan, kind)) })], null,
    ...(kind === 'approach' && !b.standby ? ([['Activate Approach', close(approach(x))], ['Activate Vectors-to-Final', close(vectors(x))], ['Activate Missed Approach', close(missed(x))], ['Minimums', done(x, () => go(x, 'minimums'))]] as Option[]) : []),
  ]))
}
SCREENS['flight plan options'] = (x, p) => {
  const b = book(x, p.about), u = x.u, any = plans.route(b.plan).length > 0, n = `${b.plan.origin?.identifier ?? b.plan.enroute[0]?.name ?? '______'} / ${b.plan.destination?.identifier ?? b.plan.enroute[b.plan.enroute.length - 1]?.name ?? '______'}`
  const cells: Option[] = [
    ['Map Settings', done(x, () => go(x, 'map settings'))], [b.standby ? 'Copy to Active' : 'Copy to Standby', any ? done(x, () => { if (b.standby) edit(u, b.plan); else u.standby = b.plan }) : null], ['Store', any ? done(x, () => { u.catalogue = [...u.catalogue.filter((q) => q.name !== n), { ...b.plan, name: n }]; tell(x, `Flight Plan ${n} stored.`) }) : null],
    ['Flight Plan Catalog', done(x, () => go(x, 'catalogue'))], ['Delete Flight Plan', any ? done(x, () => confirm(x, `Delete ${b.standby ? 'Standby' : 'Active'} Flight Plan?`, () => { if (!b.standby) { u.away = null; u.navigator.active = null; u.navigator.start = null } b.set(plans.fresh()) })) : null], ['Invert', any ? done(x, () => confirm(x, 'Invert Flight Plan?', () => b.set(plans.invert(b.plan)))) : null],
    ['Hold at P.POS', !b.standby && airborne(u) ? done(x, () => circle(x, 'here', null)) : null], ['Display FPL Legs', done(x, () => { pane(x).feature = 'plan' })], ['Edit Data Fields', done(x, () => { x.c.tab.settings = 'MFD Fields'; go(x, 'settings') })],
  ]
  return { ...sheet(x, b, 'Flight Plan Options', null), over: { title: 'Flight Plan Options', widgets: [panel(106, 38, 404, 316), ...cells.map(([w, press], i) => key(114 + (i % 3) * 130, 48 + Math.floor(i / 3) * 100, 126, 92, w, press, { size: 17 }))] } }
}
SCREENS.catalogue = (x) => {
  const u = x.u, rows = u.catalogue.map((q) => ({ high: 70, widgets: (y: number): Widget[] => [key(6, y + 4, 580, 62, q.name, () => choose(x, q.name, [{ words: 'Activate', press: () => { u.away = null; u.navigator.active = null; u.navigator.start = null; edit(u, q); guide.begin(u.navigator); until(x, 'flight plan') } }, { words: 'Copy to Standby', press: () => { u.standby = q } }, { words: 'Invert and Activate', press: () => { u.away = null; u.navigator.active = null; edit(u, plans.invert(q)); guide.begin(u.navigator); until(x, 'flight plan') } }, { words: 'Delete', press: () => { u.catalogue = u.catalogue.filter((r) => r !== q) } }]), { value: `${plans.route(q).length} Waypoints`, size: 19 })] }))
  return { title: 'Flight Plan Catalog', widgets: [body(8, 36, 600, 438), ...(rows.length ? [] : [words(308, 240, 'No Stored Flight Plans', 19, { align: 'center', ink: INK.grey })])], list: column('catalogue', 12, 40, 592, 430, rows) }
}
// descent is the vertical path down to the next altitude of the plan.
SCREENS.descent = (x) => {
  const u = x.u, v = guide.vertical(u.navigator, here(u)), t = v?.target, rate = (m: number) => `${Math.round(m / FOOT * 60)}FPM`
  const rows: [string, string][] = [['Active VNAV Waypoint', t ? `${t.leg.name}  ${feet(t.altitude)}FT` : '_____'], ['Time to TOD', v ? (v.time === null ? 'In Descent' : clock(v.time, false)) : '__:__'], ['FPA', t ? `-${decimals(t.angle / D, 2)}°` : '_.__°'], ['VS TGT', v ? rate(v.path) : '____FPM'], ['VS REQ', v ? rate(v.required) : '____FPM'], ['V DEV', v && (v.time ?? 0) < 60 ? `${feet(v.deviation)}FT` : '____FT']]
  const slant = t && t.distance > 0 ? Math.atan2(u.altitude - t.altitude, t.distance) : 0
  const alter = (angle: number) => { if (t) edit(u, plans.amend(filed(u), t.leg.key, { angle })) }
  return { title: 'VNAV', widgets: [body(150, 38, 456, 436), ...rows.flatMap(([n, w], i) => [words(172, 74 + i * 70, n, 19), words(584, 74 + i * 70, w, 21, { align: 'right', ink: i ? INK.white : INK.magenta })]),
    key(10, 38, 132, 88, 'Enable VNAV', () => { u.profileOn = !u.profileOn }, { lamp: u.profileOn }), key(10, 134, 132, 88, 'VNAV', t && slant > 0.2 * D && slant < 6 * D ? () => confirm(x, `Descend from here to ${feet(t.altitude)}FT at ${t.leg.name}, at ${decimals(slant / D, 2)}°?`, () => { alter(slant); u.profileOn = true }) : null, { icon: 'direct', size: 16 }),
    key(10, 230, 132, 88, 'Flight Path Angle', t ? () => choose(x, 'Flight Path Angle', choices([1.5, 2, 2.5, 3, 3.5, 4, 5, 6].map((a) => [`-${decimals(a, 2)}°`, a] as const), Math.round((t.angle / D) * 2) / 2, (a) => alter(a * D))) : null, { size: 16 })] }
}

// ---- holds ----

const WAYS = ['NORTH', 'NORTHEAST', 'EAST', 'SOUTHEAST', 'SOUTH', 'SOUTHWEST', 'WEST', 'NORTHWEST']
const draft = (more: Partial<Draft>): Draft => ({ spot: null, key: null, course: null, altitude: null, hold: null, name: '', mode: 'here', radial: 0, distance: 0, ...more })
const inbound = (h: NonNullable<Draft['hold']>): number => (h.outbound ? turned(h.course + Math.PI) : h.course)
const shaped = (h: NonNullable<Draft['hold']>): plans.Hold => ({ course: inbound(h), turn: h.turn, ...(h.timed ? { time: h.time } : { distance: h.distance }) })
function circle(x: Desk, which: string, l: plans.Leg | null, onto: Draft | null = null): void {
  const b = book(x, which), legs = plans.route(b.plan), i = l ? legs.findIndex((m) => m.key === l.key) : -1, lead = legs[i - 1]?.place, there = l && (l.path === 'HM' ? l : legs[i + 1]?.path === 'HM' && legs[i + 1].name === l.name ? legs[i + 1] : null)
  const place = l?.place ?? onto?.spot?.place ?? null, course = there?.course ?? (onto && place ? geodesic(x.u.flight.place, place).bearing : lead && place ? geodesic(lead, place).bearing : x.u.flight.track)
  go(x, 'hold', { about: which, key: l?.key, draft: onto ?? draft({ spot: l?.place ? { identifier: l.name, place: l.place } : { identifier: 'PPOS-H', place: { ...x.u.flight.place, altitude: 0 } }, key: there?.key ?? null }) })
  const d = last(x)!.draft!
  d.hold ??= { turn: there?.turn ?? 'right', outbound: false, course, timed: there?.distance === undefined, time: there?.time ?? 60, distance: there?.distance ?? 4 * MILE, until: null }
}
SCREENS.hold = (x, p) => {
  const u = x.u, d = p.draft!, h = d.hold!, name = d.spot?.identifier ?? '', which = p.about ?? '', now = p.key === undefined && which !== 'direct'
  const load = () => {
    if (h.until !== null) { const wait = h.until - u.flight.time; u.notices.push({ words: `EFC ${name}`, every: 0, next: u.time + Math.max(0, wait) }) }
    if (which === 'direct') { back(x); return }
    back(x)
    if (now) { direct(u, d.spot!, { hold: shaped(h) }); return }
    const b = book(x, which), out = plans.hold(b.plan, p.key!, shaped(h))
    if (out) b.set(out)
  }
  const side = WAYS[Math.round(turned(magnetic(u, inbound(h)) + Math.PI) / (45 * D)) % 8]
  return {
    title: which === 'direct' ? 'Direct To Hold' : 'Hold at Waypoint', enter: { words: now ? 'Activate' : 'Load Hold', press: load }, cancel: true,
    widgets: [
      key(36, 92, 142, 78, 'Turn', () => { h.turn = h.turn === 'right' ? 'left' : 'right' }, { value: h.turn === 'right' ? 'Right' : 'Left' }),
      panel(208, 40, 182, 214), words(299, 58, 'Direction', 17, { align: 'center' }), key(222, 76, 154, 78, '', () => { h.outbound = !h.outbound; h.course = turned(h.course + Math.PI) }, { value: h.outbound ? 'Outbound' : 'Inbound' }), key(222, 166, 154, 78, 'Course', () => number(x, 'Course', Math.round(magnetic(u, h.course) / D) || 360, '°', 3, [0, 360], (v) => { h.course = turned(v * D + u.variation) }), { value: `${three(u, h.course)}°` }),
      panel(402, 40, 182, 214), words(493, 58, 'Leg Length', 17, { align: 'center' }), key(416, 76, 154, 78, '', () => { h.timed = !h.timed }, { value: h.timed ? 'Time' : 'Distance' }),
      key(416, 166, 154, 78, h.timed ? 'Leg Time' : 'Leg Distance', () => (h.timed ? choose(x, 'Leg Time', choices([60, 90, 120, 180, 240, 300].map((s) => [clock(s, false), s] as const), h.time, (v) => { h.time = v })) : number(x, 'Leg Distance', h.distance / MILE, 'NM', 2, [1, 50], (v) => { h.distance = v * MILE })), { value: h.timed ? clock(h.time, false) : `${far(h.distance)}NM` }),
      panel(20, 268, 576, 38, { tint: '#14181a' }), words(308, 287, `Hold ${side} of ${name}`, 19, { align: 'center' }),
      key(160, 316, 296, 74, 'Expect Further Clearance', () => ask(x, { title: 'Expect Further Clearance', kind: 'figures', text: '', most: 4, unit: 'UTC', read: (t) => { const v = t.padStart(4, '_'); return `${v.slice(0, 2)}:${v.slice(2)}` }, done: (t) => { const m = Number(t.slice(-2)), o = Number(t.slice(0, -2)); if (t.length < 3 || m > 59 || o > 23) return false; const day = Math.floor(u.flight.time / 86400) * 86400; let at = day + o * 3600 + m * 60; if (at < u.flight.time) at += 86400; h.until = at; return true } }), { value: h.until === null ? '__:__UTC' : hour(u, h.until) }),
      key(36, 400, 200, 74, `Cancel Hold at ${name}`, d.key !== null && !now ? () => { back(x); const b = book(x, which); b.set(plans.remove(b.plan, d.key!)) } : null, { size: 17 }),
    ],
  }
}

// ---- direct to ----

export function straight(x: Desk, s: Spot | null, leg: number | null = null): void {
  const u = x.u, l = u.navigator.legs.find((m) => m.key === u.navigator.active), is = s ?? (l?.place ? spot(x, l) : null)
  x.c.tab['direct to'] = 'Waypoint'
  go(x, 'direct to', { draft: draft({ spot: is, key: s ? leg : null }) })
}
SCREENS['direct to'] = (x, p) => {
  const u = x.u, d = p.draft!, names = ['Waypoint', 'Flight Plan', 'Nearest', 'Recent'], now = tab(x, 'direct to', names), s = d.spot
  const choose_ = (w: Spot, leg: number | null = null) => { Object.assign(d, draft({ spot: w, key: leg })); x.c.tab['direct to'] = 'Waypoint' }
  const side = tabs(x, 'direct to', names, 8, 104, 38, 106)
  if (now !== 'Waypoint') {
    const found_: { s: Spot; leg: number | null }[] = now === 'Flight Plan' ? plans.route(filed(u)).filter((l) => l.place && l.path[0] !== 'H').map((l) => ({ s: spot(x, l)!, leg: l.key })) : now === 'Nearest' ? nearest(u, x.w).map((n) => ({ s: n.airport, leg: null })) : u.recent.flatMap((n) => { const w = known(x, n); return w ? [{ s: w, leg: null }] : [] })
    const rows = found_.map((f) => line(x, f.s, () => choose_(f.s, f.leg)))
    return { title: 'Direct To', widgets: [...side, body(112, 36, 498, 438), ...(rows.length ? [] : [words(361, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column(`direct ${now}`, 118, 42, 486, 426, rows) }
  }
  const t = s ? toward(x, s.place) : null, held = d.hold, away = u.away !== null || (u.navigator.start !== null && !u.navigator.start.vectors)
  const how = () => ({ key: d.key, altitude: d.altitude, hold: held ? shaped(held) : null, ...(d.course === null ? {} : { course: d.course }) })
  return { title: 'Direct To', widgets: [
    ...side, body(112, 36, 498, 438), key(124, 46, 222, 78, '', () => seek(x, 'Waypoint', (w) => choose_(w)), { value: s?.identifier ?? '_____', size: 26, align: 'left', under: s ? title(s).slice(0, 26) : undefined }), ...(s ? [{ kind: 'mark', x: 324, y: 70, w: 0, h: 0, icon: mark(s), size: 22 } as Widget] : []),
    ...(t ? [...pair(420, 66, 'BRG', `${bearing(t.bearing)}°`), { kind: 'mark', x: 460, y: 88, w: 0, h: 0, icon: t.arrow, size: 26 } as Widget, ...pair(544, 66, 'DIS', `${far(t.distance)}NM`)] : []),
    key(124, 142, 232, 84, 'VNAV Altitude', s ? () => ask(x, { title: 'VNAV Altitude', kind: 'figures', text: d.altitude === null ? '' : feet(d.altitude), most: 5, unit: 'FT', done: (v) => { d.altitude = v ? Number(v) * FOOT : null; return Number(v) <= 50000 } }) : null, { value: d.altitude === null ? '_____FT' : `${feet(d.altitude)}FT` }), key(364, 142, 232, 84, 'VNAV Offset', null, { value: '0NM' }),
    key(124, 236, 232, 84, 'Course', s ? () => number(x, 'Course', Math.round((d.course === null ? t!.bearing : magnetic(u, d.course)) / D) || 360, '°', 3, [0, 360], (v) => { d.course = turned(v * D + u.variation) }) : null, { value: t ? `${bearing(d.course === null ? t.bearing : magnetic(u, d.course))}°` : '___°' }), key(364, 236, 232, 84, 'Hold', s ? () => circle(x, 'direct', null, d) : null, { value: held ? `${three(u, inbound(held))}°` : '___°' }),
    key(124, 376, 150, 86, 'Remove', away ? () => { if (u.away) restore(u); else guide.begin(u.navigator); home(x) } : null, { icon: 'direct', size: 16 }), key(284, 376, 150, 86, 'Insert in Flight Plan', s ? () => insert(x, s) : null, { size: 17 }), key(444, 376, 152, 86, `Activate ${s?.identifier ?? ''}`, s ? () => { direct(u, s, how()); home(x) } : null, { icon: 'direct', size: 16, bright: true }),
  ] }
}
// insert puts a waypoint into the plan, before a leg the pilot picks.
function insert(x: Desk, s: Spot): void {
  const plan = filed(x.u)
  const place = (before: number | null) => () => { edit(x.u, put(filed(x.u), s, before)); until(x, 'flight plan') }
  if (!plan.enroute.length) place(null)()
  else choose(x, `Insert ${s.identifier}`, [...plan.enroute.map((l) => ({ words: `Before ${l.name || 'manseq'}`, press: place(l.key) })), { words: 'At the End', press: place(null) }])
}
const known = (x: Desk, name: string): Spot | null => { const own = x.u.fixes.find((f) => f.identifier === name); if (own) return own; const e = x.w.database?.named(name, x.u.flight.place)[0]; return e ? x.w.database!.waypoint(e) : null }

// ---- procedures ----

const KIND = { departure: 'Departure', arrival: 'Arrival', approach: 'Approach' } as const
function select(x: Desk, kind: Procedure['kind'], a: Airport, which: string): void {
  const load = (procedure: Procedure) => go(x, 'procedure', { about: which, procedure: { airport: a, procedure, transition: procedure.transitions[0] ?? null, runway: procedure.runway } })
  const list_ = a.procedures.filter((q) => q.kind === kind).map((q) => ({ words: q.name, press: () => load(q) }))
  if (kind === 'approach') list_.push(...ends(a).map(({ end }) => ({ words: `VISUAL ${end.name}`, press: () => load(alone('approach', end)) })))
  choose(x, `Select ${KIND[kind]}`, list_)
}
SCREENS.procedures = (x, p) => {
  const b = book(x, p.about), plan = b.plan, which = p.about ?? '', active = u_active(x)
  const pick = (kind: Procedure['kind'], y: number, a: Airport | null) => key(14, y, 286, 92, KIND[kind], () => { const near = a ?? nearest(x.u, x.w)[0]?.airport; if (a) select(x, kind, a, which); else field(x, `${KIND[kind]} Airport`, (n) => select(x, kind, n, which)); void near }, { value: plan[kind] ? `${plan[kind]!.airport}-${plan[kind]!.name}` : '_____', size: 18 })
  const run = (y: number, name: string, f: (() => void) | null, on: boolean) => key(316, y, 286, 92, name, b.standby || !f ? null : () => { f(); home(x) }, { lamp: on, size: 18 })
  return { title: 'Procedures', widgets: [pick('departure', 44, plan.origin), pick('arrival', 144, plan.destination), pick('approach', 244, plan.destination), run(44, 'Activate Approach', approach(x), active === 'approach'), run(144, 'Activate Vectors-to-Final', vectors(x), active === 'vectors'), run(244, 'Activate Missed Approach', missed(x), active === 'missed'), key(14, 344, 286, 92, 'Minimums', () => go(x, 'minimums'), { size: 18 }), key(316, 344, 286, 92, 'Landing Data', () => go(x, 'landing'), { size: 18 })] }
}
const u_active = (x: Desk): string => { const n = x.u.navigator, l = n.legs.find((m) => m.key === n.active); return !l ? '' : n.start?.vectors && l.segment === 'approach' ? 'vectors' : l.segment }
SCREENS.procedure = (x, p) => {
  const q = p.procedure!, u = x.u, which = p.about ?? '', kind = q.procedure.kind, b = book(x, which), out = plans.load(plans.fresh(), q.airport, q.procedure, q.transition, q.runway)[kind]!
  const load = (then: (() => void) | null) => () => { b.set(plans.load(book(x, which).plan, q.airport, q.procedure, q.transition, q.runway)); then?.(); until(x, which === 'standby' ? 'standby' : 'flight plan') }
  const rows = [...out.legs, ...out.missed].map((l, i, all) => ({ high: 34, widgets: (y: number): Widget[] => [words(10, y + 17, `${l.name || 'manseq'} ${l.role ? ROLE[l.role] : l.path[0] === 'H' ? 'hold' : ''}`, 17, { ink: i < out.legs.length ? INK.cyan : INK.grey }), words(300, y + 17, l.chosen ? `${feet(l.chosen.altitude)}FT` : l.limit ? `${feet(l.limit.altitude)}FT` : '', 16, { align: 'right' }), words(284 + 90, y + 17, all[i - 1]?.place && l.place && l.path[0] !== 'H' ? `${far(geodesic(all[i - 1].place!, l.place).distance)}NM` : '', 16, { align: 'right' })] }))
  const serves = q.procedure.runway === '' && kind !== 'approach' && q.airport.runways.length > 0
  return { title: `${KIND[kind]} Selection`, widgets: [
    key(10, 40, 200, 74, 'Airport', () => field(x, 'Airport', (a) => { back2(x, 'procedure'); select(x, kind, a, which) }), { value: q.airport.identifier }), key(10, 120, 200, 82, KIND[kind], () => { back(x); select(x, kind, q.airport, which) }, { value: q.procedure.name, size: 15 }),
    key(10, 208, 200, 74, 'Transition', q.procedure.transitions.length ? () => choose(x, 'Select Transition', [...q.procedure.transitions.map((t: Transition) => ({ words: t.name, chosen: t === q.transition, press: () => { q.transition = t } })), ...(kind === 'approach' ? [{ words: 'VECTORS', chosen: q.transition === null, press: () => { q.transition = null } }] : [])]) : null, { value: q.transition?.name ?? (kind === 'approach' ? 'VECTORS' : 'NONE') }),
    ...(kind === 'approach' ? [key(10, 288, 200, 74, 'Minimums', () => go(x, 'minimums'), { value: u.minimums.kind === 'off' ? 'Off' : `${feet(u.minimums.altitude)}FT` })] : [key(10, 288, 200, 74, 'Runway', serves ? () => strip(x, q.airport, (e) => { q.runway = e.name }) : null, { value: q.runway ? `RW${q.runway}` : 'ALL' })]),
    ...(kind === 'approach' && q.procedure.guidance === 'ils' ? [key(10, 368, 200, 74, 'Primary Frequency', null, { value: ils(q.airport, q.procedure) })] : []),
    body(218, 40, 390, 330), words(413, 56, 'Sequence', 16, { align: 'center' }), key(218, 380, 190, 90, `Load ${KIND[kind]}`, load(null), { size: 18, bright: kind !== 'approach' }), key(418, 380, 190, 90, 'Load & Activate', kind === 'approach' && which !== 'standby' && airborne(u) ? load(() => (q.transition || !q.procedure.transitions.length ? approach(x)?.() : vectors(x)?.())) : null, { size: 18, bright: true }),
  ], list: column('sequence', 222, 72, 382, 294, rows) }
}
const ils = (a: Airport, q: Procedure): string => { const f = a.frequencies.find((g) => g.use === 'ILS' && (g.name.includes(q.runway) || !g.name)); return f ? decimals(f.value, 2) : '___.__' }

// ---- waypoints ----

// line is a waypoint in a list: its name, the way to it, and what more there is to say.
function line(x: Desk, s: Spot, press: () => void, more: ((y: number) => Widget[]) | null = null) {
  const t = toward(x, s.place), w = more ? 214 : 270
  return { high: 78, widgets: (y: number): Widget[] => [key(4, y + 3, w, 72, '', press, { value: s.identifier, under: title(s).slice(0, more ? 21 : 28), align: 'left', size: 21 }), { kind: 'mark', x: w - 18, y: y + 24, w: 0, h: 0, icon: mark(s), size: 18 }, { kind: 'mark', x: w + 52, y: y + 22, w: 0, h: 0, icon: t.arrow, size: 26 }, words(w + 52, y + 54, `${bearing(t.bearing)}°`, 18, { align: 'center' }), words(more ? 372 : 470, y + 39, `${far(t.distance)}NM`, 18, { align: 'right' }), ...(more ? more(y) : [])] }
}
const KNOWN = [['Airport', 'airport', 'airport'], ['Intersection', 'fix', 'fix'], ['VOR', 'vor', 'vor'], ['NDB', 'ndb', 'ndb']] as const
SCREENS.waypoints = (x) => ({ title: 'Waypoint Info', widgets: [...KNOWN.map(([n, kind, icon], i) => key(24 + (i % 2) * 290, 46 + Math.floor(i / 2) * 134, 278, 124, n, () => { const near = x.w.database?.nearest(x.u.flight.place, [kind], 1)[0]?.record; if (near) go(x, 'waypoint', { waypoint: near }); else seek(x, n, (s) => go(x, 'waypoint', { waypoint: s })) }, { icon, size: 20 })), key(24, 314, 278, 124, 'User WPT', x.u.fixes.length ? () => choose(x, 'User Waypoints', x.u.fixes.map((f) => ({ words: f.identifier, value: f.words, press: () => go(x, 'waypoint', { waypoint: f }) }))) : null, { icon: 'point', size: 20 }), key(314, 314, 278, 124, 'Create WPT', () => create(x), { icon: 'point', size: 20 })] })
const lines = (l: readonly (readonly [string, string])[], x: number, right: number, y: number, step: number): Widget[] => l.flatMap(([n, v], i) => [words(x, y + i * step, n, 17), words(right, y + i * step, v, 18, { align: 'right', ink: INK.cyan })])
SCREENS.waypoint = (x, p) => {
  const u = x.u, s = p.waypoint
  if (!s) return { title: 'Airport Information', widgets: [key(24, 44, 330, 82, '', () => seek(x, 'Airport', (w) => { p.waypoint = w }), { value: '_____', size: 26, align: 'left' })] }
  const t = toward(x, s.place), kind = 'kind' in s ? s.kind : 'point', plan = (): void => insert(x, s)
  const menu = () => choose(x, 'Waypoint Options', [{ words: `Direct To ${s.identifier}`, press: () => straight(x, s) }, { words: 'Insert in Flight Plan', press: plan }, ...('runways' in s ? [{ words: 'Set as Destination', press: () => edit(u, plans.arrive(filed(u), s)) }, { words: 'Set as Origin', press: () => edit(u, plans.depart(filed(u), s)) }] : []), { words: 'Show On Map', press: () => { const q = pane(x); q.feature = 'map'; q.middle = q.pointer = s.place } }, ...(kind === 'point' && u.fixes.some((f) => f.identifier === s.identifier) ? [{ words: 'Delete Waypoint', press: () => { u.fixes = u.fixes.filter((f) => f.identifier !== s.identifier); back2(x, 'waypoint') } }] : [])])
  const top = (w: number, left: number): Widget[] => [key(left, 40, w, 76, '', () => seek(x, 'Waypoint', (n) => { p.waypoint = n }), { value: s.identifier, under: title(s).slice(0, 26), size: 26, align: 'left' }), { kind: 'mark', x: left + w - 24, y: 64, w: 0, h: 0, icon: mark(s), size: 22 }, key(left + w + 8, 40, 130, 76, 'Waypoint Options', menu, { size: 17 })]
  const place = [degrees(s.place.latitude, 'latitude'), degrees(s.place.longitude, 'longitude')]
  if (!('runways' in s)) {
    const near = kind === 'fix' || kind === 'point' ? x.w.database?.nearest(s.place, ['vor', 'ndb'], 1)[0] : x.w.database?.nearest(s.place, ['airport'], 1)[0], beacon = 'frequency' in s ? s : null
    return { title: `${kind === 'point' ? 'User Waypoint' : KINDS[kind]} Information`, widgets: [body(108, 124, 400, 348), ...top(262, 108), words(308, 150, place.join('   '), 18, { align: 'center' }), ...pair(210, 190, 'BRG', `${bearing(t.bearing)}°`), { kind: 'mark', x: 256, y: 212, w: 0, h: 0, icon: t.arrow, size: 26 }, ...pair(400, 190, 'DIS', `${far(t.distance)}NM`),
      ...(near ? [words(308, 262, `Nearest ${KINDS[near.record.kind]}`, 16, { align: 'center' }), ...lines([[near.record.identifier, `${bearing(magnetic(u, near.bearing + (kind === 'fix' || kind === 'point' ? Math.PI : 0)))}°   ${far(near.distance)}NM`]], 170, 446, 292, 30)] : []),
      ...(beacon ? [key(148, 330, 320, 76, 'Frequency', beacon.kind === 'vor' ? () => go(x, 'load frequency', { about: 'nav1', key: Math.round(beacon.frequency * 1e6), choices: [{ words: beacon.identifier, press: () => undefined }] }) : null, { value: beacon.kind === 'ndb' ? decimals(beacon.frequency, 1) : decimals(beacon.frequency, 2) })] : [])] }
  }
  const names = ['Info', 'Freqs', 'Weather', 'Runways', 'Proc', 'Charts'], now = tab(x, 'airport', names), side = tabs(x, 'airport', names, 8, 96, 40, 68, ['Charts'])
  const all = body(108, 122, 500, 350)
  if (now === 'Info') return { title: `Airport Information – ${s.identifier}`, widgets: [...side, all, ...top(262, 108), words(358, 148, s.city, 18, { align: 'center' }), ...pair(230, 190, 'BRG', `${bearing(t.bearing)}°`), { kind: 'mark', x: 276, y: 212, w: 0, h: 0, icon: t.arrow, size: 26 }, ...pair(480, 190, 'DIS', `${far(t.distance)}NM`), words(358, 262, place.join('   '), 18, { align: 'center' }), ...pair(230, 316, 'Elev', `${feet(s.place.altitude)}FT`), ...pair(480, 316, 'Access', s.private ? 'PRIVATE' : 'PUBLIC'), ...pair(230, 396, 'Variation', `${decimals(Math.abs(s.variation / D), 0)}°${s.variation >= 0 ? 'E' : 'W'}`), ...pair(480, 396, 'Region', s.region)] }
  const rows = now === 'Freqs' ? s.frequencies.map((f) => ({ high: 70, widgets: (y: number): Widget[] => [key(8, y + 4, 474, 62, NAMES[f.use] ?? f.use, radios.legal(f.use === 'ILS' ? 'nav' : 'com', Math.round(f.value * 1e6), 8330) ? () => go(x, 'load frequency', { about: f.use === 'ILS' ? 'nav1' : u.radio.tuning, key: Math.round(f.value * 1e6), choices: [{ words: `${s.identifier} ${NAMES[f.use] ?? f.use}`, press: () => undefined }] }) : null, { value: decimals(f.value, 3) })] }))
    : now === 'Runways' ? s.runways.map((r) => ({ high: 122, widgets: (y: number): Widget[] => { const [a, b] = r.ends, best = wind(x, a.bearing).head >= wind(x, b.bearing).head ? a : b, w = wind(x, best.bearing); return [panel(8, y + 4, 474, 114), words(245, y + 26, r.ends.map((e) => e.name).join('-'), 23, { align: 'center' }), words(245, y + 54, `${feet(r.length)} x ${feet(r.width)}FT`, 17, { align: 'center' }), words(40, y + 88, `RW${best.name}   ${w.head >= 0 ? '▼' : '▲'} ${Math.round(Math.abs(w.head) / KNOT)}KT   ${w.cross >= 0 ? '◀' : '▶'} ${Math.round(Math.abs(w.cross) / KNOT)}KT`, 17), words(460, y + 88, `${r.surface}${r.lit ? ' / Lights' : ''}`, 16, { align: 'right' })] } }))
      : now === 'Proc' ? (['departure', 'arrival', 'approach'] as const).flatMap((kind_) => s.procedures.filter((q) => q.kind === kind_).map((q) => ({ high: 66, widgets: (y: number): Widget[] => [key(8, y + 3, 474, 60, KIND[kind_], () => go(x, 'procedure', { procedure: { airport: s, procedure: q, transition: q.transitions[0] ?? null, runway: q.runway } }), { value: q.name, size: 15 })] }))) : []
  return { title: `Airport ${{ Freqs: 'Frequencies', Weather: 'Weather', Runways: 'Runways', Proc: 'Procedures' }[now]} – ${s.identifier}`, widgets: [...side, all, ...top(262, 108), ...(rows.length ? [] : [words(358, 290, now === 'Weather' ? 'METAR Not Available' : 'None', 19, { align: 'center', ink: INK.grey })])], list: column(`airport ${now}`, 112, 126, 492, 342, rows) }
}
// create makes a waypoint of the pilot's own: here, where the pointer is, or by its bearing and distance from another.
function create(x: Desk): void {
  const u = x.u, at = pane(x).pointer
  let n = 1
  while (u.fixes.some((f) => f.identifier === `USR${String(n).padStart(3, '0')}`)) n++
  go(x, 'create', { draft: draft({ name: `USR${String(n).padStart(3, '0')}`, spot: { identifier: at ? 'MAP' : 'P.POS', place: { ...(at ?? u.flight.place), altitude: 0 } }, distance: 5 * MILE }) })
}
SCREENS.create = (x, p) => {
  const u = x.u, d = p.draft!, off = d.mode === 'radial', from = d.spot!, place = off ? { ...destination(from.place, d.radial, d.distance), altitude: 0 } : from.place
  const words_ = off ? `${from.identifier}/${three(u, d.radial)}/${Math.round(d.distance / MILE)}` : `${degrees(place.latitude, 'latitude').slice(0, 4).replace(/\s/g, '')} ${degrees(place.longitude, 'longitude').slice(0, 4)}`
  return { title: 'Create User Waypoint', cancel: true, enter: { words: 'Create', press: () => { u.fixes = [...u.fixes.filter((f) => f.identifier !== d.name), { identifier: d.name, place, words: words_ }]; back(x) } }, widgets: [
    key(26, 44, 240, 88, '', () => ask(x, { title: 'Waypoint Name', kind: 'letters', text: d.name, most: 6, unit: '', done: (t) => { if (!/^[A-Z0-9]{1,6}$/.test(t)) return false; d.name = t; return true } }), { value: d.name, size: 28, align: 'left' }), { kind: 'mark', x: 236, y: 88, w: 0, h: 0, icon: 'point', size: 22 },
    key(282, 44, 306, 88, 'Mode', () => choose(x, 'Mode', [{ words: 'P.POS', chosen: d.mode === 'here', press: () => { d.mode = 'here'; d.spot = { identifier: 'P.POS', place: { ...u.flight.place, altitude: 0 } } } }, { words: 'RAD/DIS', chosen: off, press: () => { d.mode = 'radial'; const v = x.w.database?.nearest(u.flight.place, ['vor', 'ndb', 'airport'], 1)[0]?.record; if (v) d.spot = v } }]), { value: off ? 'RAD/DIS' : from.identifier }),
    panel(26, 150, 562, 160), ...(off ? [key(40, 180, 170, 96, 'REF', () => seek(x, 'Reference', (s) => { d.spot = s }), { value: from.identifier }), key(222, 180, 170, 96, 'RAD', () => number(x, 'Radial', Math.round(magnetic(u, d.radial) / D) || 360, '°', 3, [0, 360], (v) => { d.radial = turned(v * D + u.variation) }), { value: `${three(u, d.radial)}°` }), key(404, 180, 170, 96, 'DIS', () => number(x, 'Distance', d.distance / MILE, 'NM', 3, [0, 500], (v) => { d.distance = v * MILE }), { value: `${far(d.distance)}NM` })] : []),
    ...(off ? [] : [words(307, 212, degrees(place.latitude, 'latitude'), 23, { align: 'center', ink: INK.cyan }), words(307, 248, degrees(place.longitude, 'longitude'), 23, { align: 'center', ink: INK.cyan })]), panel(26, 330, 562, 88), words(307, 354, 'Comment', 16, { align: 'center' }), words(307, 390, words_, 21, { align: 'center', ink: INK.cyan }),
  ] }
}
SCREENS.insert = (x, p) => { x.c.pages.pop(); insert(x, p.waypoint!); return SCREENS[last(x)!.name](x, last(x)!) }
SCREENS['create new'] = (x) => { x.c.pages.pop(); create(x); return SCREENS.create(x, last(x)!) }
SCREENS.find = (x, p) => {
  const u = x.u, names = ['Recent', 'Nearest', 'Flight Plan', 'User', 'Search'], now = tab(x, 'find', names), pick = (s: Spot) => { back(x); back2(x, 'seek'); p.pick?.(s) }
  const list_: Spot[] = now === 'Recent' ? u.recent.flatMap((n) => { const w = known(x, n); return w ? [w] : [] }) : now === 'Nearest' ? (x.w.database?.nearest(u.flight.place, ['airport', 'vor', 'ndb', 'fix'], 25) ?? []).map((f) => f.record) : now === 'Flight Plan' ? plans.route(filed(u)).flatMap((l) => (l.path[0] !== 'H' && l.place ? [spot(x, l)!] : [])) : now === 'User' ? u.fixes : []
  if (now === 'Search') {
    const text = p.about && p.about !== 'Find' ? p.about : '', out = text ? (x.w.database?.titled(text, u.flight.place, 40) ?? []) : []
    const rows = out.map((e) => ({ high: 66, widgets: (y: number): Widget[] => [key(4, y + 3, 476, 60, e.name, () => take(x, e, pick), { value: e.identifier, size: 16 })] }))
    return { title: 'Find', widgets: [...tabs(x, 'find', names), body(108, 36, 502, 438), key(118, 44, 480, 66, 'Search by Facility Name or City', () => ask(x, { title: 'Name or City', kind: 'letters', text, most: 16, unit: '', done: (t) => { p.about = t; return true } }), { value: text || '_____', size: 15 })], list: column('find Search', 114, 116, 490, 352, rows) }
  }
  const rows = list_.map((s) => line(x, s, () => pick(s)))
  return { title: 'Find', widgets: [...tabs(x, 'find', names), body(108, 36, 502, 438), ...(rows.length ? [] : [words(360, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column(`find ${now}`, 114, 42, 490, 426, rows) }
}

// ---- nearest ----

SCREENS.nearest = (x) => ({ title: 'Nearest', widgets: ([['Airport', 'nearest airport', 'airport'], ['INT', 'nearest fix', 'fix'], ['VOR', 'nearest vor', 'vor'], ['NDB', 'nearest ndb', 'ndb'], ['User', 'nearest user', 'point'], ['Airspace', 'nearest airspace', 'rose']] as const).map(([n, to, icon], i) => key(60 + (i % 2) * 256, 50 + Math.floor(i / 2) * 138, 240, 124, n, () => go(x, to), { icon, size: 20 })) })
const heads = (a: string, b: string): Widget[] => [words(20, 46, a, 16), words(280, 46, 'BRG', 16, { align: 'center' }), words(378, 46, 'DIS', 16, { align: 'right' }), words(500, 46, b, 16, { align: 'center' })]
const best = (a: Airport): string => { const has = (g: string) => a.procedures.some((q) => q.kind === 'approach' && q.guidance === g); return has('ils') ? 'ILS' : has('localiser') ? 'LOC' : has('gps') ? 'RNAV' : has('vor') ? 'VOR' : has('ndb') ? 'NDB' : 'VFR' }
SCREENS['nearest airport'] = (x) => ({ title: 'Nearest Airport', widgets: [...heads('Airport', 'APPR/RWY')], list: column('nearest airport', 10, 60, 598, 414, nearest(x.u, x.w).map((n) => line(x, n.airport, () => go(x, 'waypoint', { waypoint: n.airport }), (y) => [words(490, y + 24, best(n.airport), 18, { align: 'center' }), words(490, y + 52, n.runway ? `${feet(n.runway.length)}FT` : '', 18, { align: 'center' })]))) })
for (const [kind, name] of [['vor', 'VOR'], ['ndb', 'NDB'], ['fix', 'INT']] as const)
  SCREENS[`nearest ${kind}`] = (x) => ({ title: `Nearest ${name}`, widgets: heads(name, kind === 'fix' ? '' : 'Frequency'), list: column(`nearest ${kind}`, 10, 60, 598, 414, (x.w.database?.nearest(x.u.flight.place, [kind], 25) ?? []).map((f) => line(x, f.record, () => go(x, 'waypoint', { waypoint: f.record }), (y) => ('frequency' in f.record ? [key(424, y + 3, 150, 72, '', f.record.kind === 'vor' ? () => go(x, 'load frequency', { about: 'nav1', key: Math.round((f.record as { frequency: number }).frequency * 1e6), choices: [{ words: f.record.identifier, press: () => undefined }] }) : null, { value: decimals(f.record.frequency, kind === 'vor' ? 2 : 1), tint: INK.white })] : [])))) })
SCREENS['nearest user'] = (x) => ({ title: 'Nearest User', widgets: [...heads('User Waypoint', ''), ...(x.u.fixes.length ? [] : [words(308, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column('nearest user', 10, 60, 598, 414, [...x.u.fixes].sort((a, b) => geodesic(x.u.flight.place, a.place).distance - geodesic(x.u.flight.place, b.place).distance).map((f) => line(x, f, () => go(x, 'waypoint', { waypoint: f }), () => []))) })
// Status is where an airspace stands to the flight: in it, ahead within ten minutes, or close by.
function status(x: Desk, a: Airspace): { words: string; order: number } | null {
  const f = x.u.flight, ground = a.grounded ? (x.w.relief?.at(f.place)?.height ?? 0) : 0, buffer = x.u.settings.buffer
  const level = (h: number) => h >= a.floor + ground - buffer && h <= a.ceiling + buffer
  if (!level(x.u.altitude)) return null
  if (inside(f.place, a.ring)) return { words: 'Inside of airspace', order: 0 }
  if (f.speed > 10) for (let t = 15; t <= 600; t += 15) if (inside(destination(f.place, f.track, f.speed * t), a.ring)) return { words: `${clock(t, false)} Ahead`, order: t }
  const close = Math.min(...a.ring.map((p) => geodesic(f.place, p).distance))
  return close < 2 * MILE ? { words: 'Within 2NM of airspace', order: 1000 } : null
}
const CLASS = (c: string) => (c.length === 1 ? `CL ${c}` : c.toUpperCase())
SCREENS['nearest airspace'] = (x) => {
  const near = (x.w.database?.airspaces(x.u.flight.place, 60 * MILE) ?? []).flatMap((a) => { const s = status(x, a); return s ? [{ a, s }] : [] }).sort((a, b) => a.s.order - b.s.order)
  const high = (h: number, a: Airspace) => (h <= 0 ? 'Surface' : `${feet(h)}FT ${a.grounded ? 'agl' : 'msl'}`)
  return { title: 'Nearest Airspace', widgets: [words(20, 46, 'Airspace', 16), words(460, 46, 'Status', 16, { align: 'center' }), ...(near.length ? [] : [words(308, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column('nearest airspace', 10, 60, 598, 414, near.map(({ a, s }) => ({ high: 78, widgets: (y: number): Widget[] => [key(4, y + 3, 300, 72, a.name, () => choose(x, a.name, [{ words: CLASS(a.class), value: `${high(a.ceiling, a)} to ${high(a.floor, a)}`, press: () => undefined }]), { under: CLASS(a.class), align: 'left', size: 17 }), words(450, y + 39, s.words, 18, { align: 'center' })] }))) }
}
