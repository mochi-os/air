// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Departures, arrivals and approaches (3-139 to 3-174): the three keys of the Procedures
// page, the page each is set out on, the visual approaches the unit makes by itself, and
// the starting of an approach, of vectors to it and of the way out of one missed.

import { destination, geodesic, type Place } from '../../earth'
import type { Airport, Part, Procedure, Transition } from '../../garmin/database'
import { activate, adopt, direct as straight, resume, vectors } from '../../garmin/guidance'
import { amend, fresh, type Leg, load, type Loaded, type Plan } from '../../garmin/plan'
import { D, FOOT, INK, MILE } from '../paint'
import { here, tune } from '../suite'
import { key, type Layout, type Widget, words } from '../touch'
import * as units from '../units'
import { bind, loading, planned, revise } from './editing'
import { nearest, pick } from './finder'
import { choose, decide, grid, identity, list, PAGE, pop, quit, setting, type Sheet, well } from './frame'
import { digits, number } from './keypad'
import { preview } from './mapping'
import { amount, keyed } from './measures'
import { shown } from './patterns'
import { airport, ask, type Desk, go, leave, open, type Page, type Spot, spot } from './state'
import { naturally } from './words'

type Kind = Procedure['kind']
const NAMED: Record<Kind, string> = { departure: 'Departure', arrival: 'Arrival', approach: 'Approach' }
// brief is a procedure's name as this unit writes one: RNAV (GPS) Y RWY 03 is RNAV 03 Y.
export const brief = (name: string): string => name.replace(/ \(GPS\)/, '').replace(/^(.*?) ([A-Z]) RWY (\S+)$/, '$1 $3 $2').replace('RWY ', '')
// service is how an approach is guided, as the lists have it after its name (3-161, 3-162).
export const service = (o: Pick<Loaded, 'guidance' | 'vertical' | 'slope'>): string => (o.guidance === 'gps' ? `GPS ${o.vertical ? 'LPV' : o.slope !== null ? 'LNAV+V' : 'LNAV'}` : o.guidance === 'visual' ? '' : o.guidance === 'localiser' ? '' : o.slope !== null && o.guidance !== 'ils' ? `${o.guidance.toUpperCase()}+V` : '')
export const title = (o: Loaded): string => [brief(o.name), service(o)].filter(Boolean).join(' ') + (o.kind === 'approach' ? '' : o.transition ? `.${o.transition}` : '')

// ---- a visual approach ----

const STEEPEST = 4.5 * D, CLEAR = 30, CROSSING = 50 * FOOT // the steepest it will make a path, how far over the ground that must pass, and the height over the threshold: the first two are a guess
export interface Visual { procedure: Procedure; angle: number; length: number; caution: string; guided: boolean }
const ending = (a: Airport, runway: string) => a.runways.flatMap((r) => r.ends).find((e) => e.name === runway)
export const visuals = (a: Airport): string[] => a.runways.flatMap((r) => r.ends.map((e) => e.name)).sort(naturally)
// clear is whether a path down to a threshold passes over all the ground and every mast under it.
function clear(d: Desk, threshold: Place, bearing: number, angle: number, length: number): boolean {
  for (let away = 0.3 * MILE; away <= length; away += 0.1 * MILE) {
    const at = destination(threshold, bearing + Math.PI, away), path = threshold.altitude + CROSSING + away * Math.tan(angle), ground = d.w.relief?.at(at)
    if (ground && ground.height + CLEAR > path) return false
  }
  return !(d.w.database?.obstacles(threshold, length) ?? []).some((o) => { const g = geodesic(threshold, o.place), off = g.bearing - bearing - Math.PI, away = g.distance * Math.cos(off); return away > 0.3 * MILE && away < length && Math.abs(g.distance * Math.sin(off)) < 150 && o.place.altitude + CLEAR > threshold.altitude + CROSSING + away * Math.tan(angle) })
}
export function visual(d: Desk, a: Airport, runway: string, wanted: { angle: number; length: number } = d.u.visual): Visual | null {
  const end = ending(a, runway)
  if (!end) return null
  let { angle, length } = wanted, caution = '', guided = !!d.w.relief
  if (!guided) caution = 'No Vertical Guidance'
  else {
    while (angle < STEEPEST && !clear(d, end.place, end.bearing, angle, length)) angle = Math.min(STEEPEST, angle + 0.1 * D)
    while (length > MILE && !clear(d, end.place, end.bearing, angle, length)) length = Math.max(MILE, length - 0.5 * MILE)
    if (!clear(d, end.place, end.bearing, angle, length)) { guided = false; angle = wanted.angle; length = wanted.length; caution = 'No Vertical Guidance – Terrain Conflict' } else if (angle > wanted.angle + 1e-9 && length < wanted.length - 1) caution = 'Glidepath and Final Leg Changed'
    else if (angle > wanted.angle + 1e-9) caution = 'Glidepath Changed'
    else if (length < wanted.length - 1) caution = 'Final Leg Changed'
  }
  const from = { ...destination(end.place, end.bearing + Math.PI, length), altitude: 0 }, far = Math.round((length / MILE) * 10) / 10
  const parts: Part[] = [{ path: 'IF', name: `R${runway}-${far}`, place: from, role: 'final', limit: { rule: 'above', altitude: Math.round((end.place.altitude + CROSSING + length * Math.tan(angle)) / (10 * FOOT)) * 10 * FOOT } }, { path: 'TF', name: `RW${runway}`, place: end.place, role: 'missed' }]
  return { angle, length, caution, guided, procedure: { kind: 'approach', name: `VISUAL ${runway}`, runway, guidance: 'visual', slope: guided ? angle : null, crossing: CROSSING, vertical: false, minimum: null, transitions: [], parts, missed: [] } }
}

// ---- putting one in, and flying it ----

// loaded is a plan with a procedure in it. The path down its chart prints goes with its last leg, where the glidepath is reckoned from. Legs of a missed approach being flown are kept, on the way to the new one (3-150).
export function loaded(d: Desk, plan: Plan, a: Airport, o: Procedure, transition: Transition | null, runway = o.runway): Plan {
  const old = plan.approach, held = o.kind === 'approach' && d.s.navigator.missed && old ? { ...plan, approach: null, enroute: [...plan.enroute, ...old.missed.map((l) => ({ ...l, segment: 'enroute' as const, role: undefined }))] } : plan
  const made = load(held, a, o, transition, runway), end = o.kind === 'approach' ? made.approach!.legs[made.approach!.legs.length - 1] : null
  return end && o.slope !== null ? amend(made, end.key, { angle: o.slope }) : made
}
// ready has the plan itself be flown again where a direct-to had it laid aside.
function ready(d: Desk): Loaded | null {
  const { u, s } = d, plan = planned(d)
  if (u.aside || u.track) { u.aside = null; u.track = null; u.under = null; adopt(s.navigator, plan) }
  u.direct = null
  u.missing = false
  return plan.approach
}
// approaching starts the approach: straight to the first of its fixes, and on from there.
export function approaching(d: Desk): void {
  const o = ready(d), first = o?.legs.find((l) => l.place)
  if (!first) return
  straight(d.s.navigator, first.key, here(d.s))
  bind(d)
}
// vectored flies the final course as far out as it takes, for a controller's headings to meet (3-158).
export function vectored(d: Desk): void {
  const o = ready(d)
  if (!o || !vectors(d.s.navigator, here(d.s))) return
  if ((o.guidance === 'ils' || o.guidance === 'localiser') && d.u.settings.capture) d.s.source = 'nav1' // at once (3-160)
  bind(d)
}
// missing starts the missed approach: ahead of its point the final course is held to it first (3-153).
export function missing(d: Desk): void {
  const n = d.s.navigator, o = n.plan.approach, end = o?.legs[o.legs.length - 1], i = n.legs.findIndex((l) => l.key === n.active), at = n.legs.findIndex((l) => l.key === end?.key)
  if (!o?.missed.length || !end) return
  d.s.source = 'gps'
  if (i > at) return
  if (i < at) activate(n, end.key)
  if (n.suspended) resume(n)
  else d.u.missing = true
  bind(d)
}
// localiser is the frequency of a runway, put ready in the NAV window as its approach is loaded (3-159).
export function localiser(a: Airport, runway: string): number | null {
  const all = a.frequencies.filter((f) => f.use === 'ILS'), own = all.find((f) => f.name.toUpperCase().includes(runway.replace(/^0/, ''))) ?? (all.length === 1 ? all[0] : undefined)
  return own ? Math.round(own.value * 1000) * 1000 : null
}

// ---- the Procedures page ----

export function procedures(d: Desk, p: Page): Sheet {
  const plan = planned(d), n = d.s.navigator, o = plan.approach, x = PAGE.x + 60, w = PAGE.w - 120
  const row = (kind: Kind, y: number): Widget => {
    const l = plan[kind], way = !l ? '________________' : kind === 'departure' ? [`${l.airport}-${l.runway ? `RW${l.runway}` : 'ALL'}`, brief(l.name), l.transition].filter(Boolean).join('.') : kind === 'arrival' ? `${l.airport}-${[l.transition, brief(l.name), l.runway ? `RW${l.runway}` : 'NONE'].filter(Boolean).join('.')}` : `${l.airport}-${title(l)}`
    return setting(x, y, w, 88, NAMED[kind], way, () => open(d, 'procedure', { kind }), { large: 29 })
  }
  return {
    title: 'Procedures', sign: 'procedure', widgets: [
      row('departure', 52), row('arrival', 150), row('approach', 248),
      ...grid([{ words: 'Activate Approach', press: o ? () => start(d) : null }, { words: 'Activate Vectors to Final', press: o && o.legs.some((l) => l.role === 'final') ? () => start(d, true) : null }, { words: 'Activate Missed Approach', press: o?.missed.length && !d.u.aside && n.active !== null ? () => ask(d, 'missed') : null }], x, 352, w, 3, 118),
    ], over: starting(d, p) ?? (p.ask === 'missed' ? decide(d, 'Activate Missed Approach?', () => { missing(d); go(d, 'map') }, () => undefined) : null),
  }
}
// start asks before an approach is flown that GPS may not guide (3-159), and starts any other at once.
export function start(d: Desk, final = false): void {
  const o = planned(d).approach
  if (o && ['ils', 'localiser'].includes(o.guidance)) { ask(d, final ? 'unapproved final' : 'unapproved'); return }
  begun(d, final)
}
function begun(d: Desk, final: boolean): void { if (final) vectored(d); else approaching(d); go(d, 'map') }
export const starting = (d: Desk, p: Page): Layout | null => (p.ask !== 'unapproved' && p.ask !== 'unapproved final' ? null : pop('NOT APPROVED FOR GPS', 640, 260, (x, y, w, h) => ({ widgets: [
  words(x + w / 2, y + 26, 'GPS guidance is for monitoring only.', 25, { align: 'center' }), words(x + w / 2, y + 60, 'Activate approach?', 25, { align: 'center' }),
  key(x + w / 2 - 200, y + h - 76, 180, 70, 'Yes', () => begun(d, p.ask === 'unapproved final'), { size: 26 }), key(x + w / 2 + 20, y + h - 76, 180, 70, 'No', quit(d), { size: 26 }),
] }), quit(d)))

// ---- the page one is set out on ----

const VECTORS = 'VECTORS'
interface Setup { a: Airport | null; all: Procedure[]; same: Procedure[]; one: Procedure | null; transition: Transition | null; vectored: boolean; runways: string[]; seen: Visual | null }
function setup(d: Desk, p: Page, kind: Kind): Setup {
  const a = airport(d, p.about.spot ?? null), all = (a?.procedures ?? []).filter((o) => o.kind === kind), name = p.about.name ?? '', seen = a && name.startsWith('VISUAL ') ? visual(d, a, name.slice(7)) : null
  const same = all.filter((o) => o.name === name), one = seen?.procedure ?? same.find((o) => o.runway === p.tab) ?? same.find((o) => !o.runway) ?? same[0] ?? null
  const ends = a ? visuals(a) : [], runways = same.length > 1 || (same[0]?.runway ?? '') ? same.map((o) => o.runway).filter(Boolean) : one ? ends : []
  return { a, all, same, one, seen, runways: [...new Set(runways)].sort(naturally), vectored: p.about.source === VECTORS, transition: one?.transitions.find((t) => t.name === p.about.source) ?? null }
}
export function procedure(d: Desk, p: Page): Sheet {
  const { u } = d, kind = (p.about.kind ?? 'approach') as Kind, plan = planned(d), set = u.settings.units
  if (p.about.spot === undefined) { // the plan's own end first, then the nearest field that has one
    const own = kind === 'departure' ? plan.origin : plan.destination, near = nearest(d, ['airport', 'heliport']).find((o) => airport(d, o)?.procedures.some((q) => q.kind === kind)), now = plan[kind]
    p.about.spot = own ? spot(own) : (near ?? null)
    if (now && now.airport === p.about.spot?.name) { p.about.name = now.name; p.about.source = now.transition; p.tab = now.runway }
  }
  const o = setup(d, p, kind), { a, one } = o, change = (more: Partial<Page['about']>): void => { p.about = { ...p.about, ...more } }
  if (p.ask === 'airport') return pick(d, { title: 'Airport Identifier', sorts: ['airport', 'heliport', 'user'], done: (s: Spot) => { change({ spot: s, name: '', source: '' }); p.tab = ''; p.ask = ''; loading(d, s, () => undefined) }, leave: quit(d) })
  if (p.ask === 'angle') return number(d, { title: 'Approach Angle', unit: '°', places: 2, most: 3, least: 2, top: 4.5, done: (v) => { u.visual.angle = v * D }, shut: quit(d) })
  if (p.ask === 'length') return amount(d, 'distance', { title: 'Final Leg', most: 2, least: 1000, top: 25 * MILE, done: (v) => { u.visual.length = v }, shut: quit(d) })
  const laid = (base: Plan): Plan | null => (a && one ? loaded(d, base, a, one, o.transition, kind === 'approach' ? one.runway : p.tab || one.runway) : null)
  const put = (made: Plan): void => {
    revise(d, made)
    const found = a && one && ['ils', 'localiser'].includes(one.guidance) ? localiser(a, one.runway) : null
    if (found) tune(d.s, 'nav1', 'standby', found, `${a!.identifier} ILS`)
  }
  const optional = (one?.transitions.find((t) => t.name === p.about.source)?.parts ?? []).concat(one?.parts ?? []).some((q) => q.path === 'HF')
  const loads = (now: boolean, skip = false): void => {
    const made = laid(planned(d))
    if (!made) return
    const way = made.approach, kept = skip && way ? { ...made, approach: { ...way, legs: way.legs.filter((l: Leg) => l.path !== 'HF') } } : made
    put(kept)
    leave(d)
    if (!now) { open(d, 'plan'); return }
    if (o.vectored || o.seen) vectored(d)
    else approaching(d)
    go(d, 'map')
  }
  const wish = (now: boolean): void => { // what must be asked before it goes in
    p.about.index = now ? 1 : 0
    if (o.seen) ask(d, 'advisory')
    else if (now && one && ['ils', 'localiser'].includes(one.guidance)) ask(d, 'monitor')
    else if (optional && !o.vectored) ask(d, 'pattern')
    else loads(now)
  }
  if (p.ask === 'preview' && a && one) return shown(d, `${brief(one.name)} – ${a.identifier}`, preview(d, laid(fresh()) ?? fresh(), { x: PAGE.x + 4, y: 50, w: PAGE.w - 8, h: PAGE.h - 54, key: 'preview', ring: 150 }), `Load ${NAMED[kind]}`, () => { quit(d)(); wish(false) })
  const names = [...new Set(o.all.map((q) => q.name))].sort(naturally).map((name) => { const q = o.all.find((r) => r.name === name)!; return [[brief(name), kind === 'approach' ? service(q) : ''].filter(Boolean).join(' '), name] as const }), sights = kind === 'approach' && a ? visuals(a).map((r) => [`VISUAL ${r}`, `VISUAL ${r}`] as const) : []
  const shut = quit(d), now = p.about.index === 1
  const over = ((): Layout | null => {
    if (p.ask === 'procedure') return choose(d, `Select ${NAMED[kind]}`, [...names, ...sights], p.about.name ?? null, (name) => { change({ name, source: '' }); p.tab = '' }, 560)
    if (p.ask === 'transition' && one) return choose(d, 'Select Transition', [...(kind === 'approach' ? [[VECTORS, VECTORS] as const] : [['NONE', ''] as const]), ...one.transitions.map((t) => [t.name, t.name] as const)], p.about.source ?? '', (source) => change({ source }))
    if (p.ask === 'runway') return choose(d, 'Select Runway', [...(kind === 'arrival' ? [['NONE', ''] as const] : []), ...o.runways.map((r) => [`RW${r}`, r] as const)], p.tab, (r) => { p.tab = r })
    if (p.ask === 'advisory' && o.seen) return advisory(d, o.seen, now ? 'Activate' : 'Load', () => { shut(); loads(now) })
    if (p.ask === 'monitor') return pop('NOT APPROVED FOR GPS', 640, 260, (x, y, w, h) => ({ widgets: [words(x + w / 2, y + 26, 'GPS guidance is for monitoring only.', 25, { align: 'center' }), words(x + w / 2, y + 60, 'Activate approach?', 25, { align: 'center' }), key(x + w / 2 - 200, y + h - 76, 180, 70, 'Yes', () => { shut(); if (optional && !o.vectored) ask(d, 'pattern'); else loads(true) }, { size: 26 }), key(x + w / 2 + 20, y + h - 76, 180, 70, 'No', shut, { size: 26 })] }), shut)
    if (p.ask === 'pattern') return decide(d, 'Fly holding pattern?', () => loads(now), () => loads(now, true)) // 3-156
    return null
  })()
  const x = PAGE.x + 8, w = PAGE.w - 16, half = (w - 10) / 2, right = x + half + 10
  return {
    title: NAMED[kind], sign: 'procedure', over, widgets: [
      identity(d, x, 50, half, 92, p.about.spot ?? null, () => ask(d, 'airport'), { none: 'Airport' }),
      setting(right, 50, half, 92, NAMED[kind], one ? [brief(one.name), kind === 'approach' ? service(one) : ''].filter(Boolean).join(' ') : names.length || sights.length ? '________' : a ? 'None' : '________', names.length || sights.length ? () => ask(d, 'procedure') : null),
      ...(o.seen ? [setting(x, 152, half, 92, 'Approach Angle', `${digitsAt(u.visual.angle / D)}°`, () => ask(d, 'angle', digits(u.visual.angle / D, 2))), setting(right, 152, half, 92, 'Final Leg', units.distance(u.visual.length, set), () => ask(d, 'length', keyed(d, 'distance', u.visual.length)))]
        : [setting(x, 152, half, 92, 'Transition', one ? p.about.source || (kind === 'approach' ? '______' : 'NONE') : '______', one && (kind === 'approach' || one.transitions.length) ? () => ask(d, 'transition') : null), setting(right, 152, half, 92, 'Runway', kind === 'approach' ? (one ? (one.runway ? `RW${one.runway}` : 'ALL') : '____') : p.tab ? `RW${p.tab}` : one ? (kind === 'arrival' ? 'NONE' : '____') : '____', kind !== 'approach' && o.runways.length ? () => ask(d, 'runway') : null)]),
      ...(kind === 'approach' ? [key(right, 254, half, 92, 'Channel/ID', null, { size: 24 })] : []), key(x, 254, half, 92, 'Preview', one ? () => { u.charts.preview.middle = null; ask(d, 'preview') } : null, { sign: 'globe', size: 24 }),
      ...(kind === 'approach' ? [key(x, 368, half, 108, 'Load Approach', one && (o.transition || o.vectored || o.seen || !one.transitions.length) ? () => wish(false) : null, { size: 27 }), key(right, 368, half, 108, o.vectored || o.seen ? 'Activate VTF' : 'Load Approach & Activate', one && (o.transition || o.vectored || o.seen || !one.transitions.length) ? () => wish(true) : null, { size: 27 })]
        : [key(x + half / 2, 368, half + 10, 108, `Load ${NAMED[kind]}`, one && (kind === 'arrival' || p.tab || one.runway) ? () => loads(false) : null, { size: 27 })]),
    ],
  }
}
const digitsAt = (degrees: number): string => { const n = String(Math.round(degrees * 100)).padStart(3, '0'); return `${n.slice(0, -2)}.${n.slice(-2)}` }
// advisory is what the unit says of a visual approach before it takes one (3-170, 3-173).
export function advisory(d: Desk, o: Visual, name: string, done: () => void): Layout {
  const set = d.u.settings.units
  return pop('VISUAL APPROACH ONLY', 640, 330, (x, y, w, h) => ({ widgets: [
    ...['Guidance is advisory and may not provide', 'adequate clearance from terrain or', 'obstacles.'].map((r, i) => words(x + w / 2, y + 16 + i * 30, r, 23, { align: 'center' })), ...(o.caution ? [words(x + w / 2, y + 108, o.caution, 23, { align: 'center', ink: INK.yellow })] : []),
    ...(o.guided ? [words(x + 60, y + 144, 'Glidepath:', 21, { ink: INK.label }), words(x + 170, y + 144, `${digitsAt(o.angle / D)}°`, 24), words(x + w / 2 + 60, y + 144, 'TCH:', 21, { ink: INK.label }), { ...words(x + w / 2 + 116, y + 144, '', 24), value: units.altitude(CROSSING, set) }] : []),
    key(x + w / 2 - 100, y + h - 82, 200, 78, o.guided ? name : 'Load', done, { size: 27 }),
  ] }), quit(d))
}
// sights is the list the Visual key of the map opens: one is chosen, and flown at once (3-169, 3-171).
export function sights(d: Desk, p: Page): Sheet {
  const field = p.about.spot ? airport(d, p.about.spot) : d.s.navigator.plan.destination, all = field ? visuals(field) : [], w = PAGE.w - 200, x = PAGE.x + 100, chosen = field && p.about.name ? visual(d, field, p.about.name) : null
  return {
    title: `Activate Visual Approach – ${field?.identifier ?? '____'}`, widgets: [well(x - 8, 50, w + 16, 430), ...(all.length ? [] : [words(PAGE.x + PAGE.w / 2, 240, 'None', 25, { align: 'center', ink: INK.grey })])],
    lists: all.length ? [list(d, 'visuals', x, 56, w, 418, all.map((r, i) => key(2, i * 80 + 2, w - 14, 74, `VISUAL ${r}`, () => { p.about = { ...p.about, name: r }; ask(d, 'advisory') }, { size: 27 })))] : [],
    over: p.ask === 'advisory' && chosen && field ? advisory(d, chosen, 'Activate', () => { revise(d, loaded(d, planned(d), field, chosen.procedure, null)); vectored(d); go(d, 'map') }) : null,
  }
}
