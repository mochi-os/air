// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Map page (3-4 to 3-47): the chart with a field in each corner, the menu of what
// lies over it, its setup in six tabs, what a touch on it tells, and the choosing of
// the corners' fields.

import { geodesic } from '../../earth'
import type { Airspace, Obstacle } from '../../garmin/database'
import { observe, read, resume, suspend } from '../../garmin/guidance'
import type { Item, Layer, View } from '../../garmin/map'
import type { Leg } from '../../garmin/plan'
import { chart as fresh, found, home as centred, RANGES, scale as zoom, told } from '../chart'
import { box, type Context, FOOT, INK, MILE, write } from '../paint'
import { here } from '../suite'
import { key, type Layout, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { type Datum, type Deed, DEEDS, clock, type Field, field, FIELDS, total } from './fields'
import { pick } from './finder'
import { choose, item, list, PAGE, pane, quit, type Sheet, slide, tabs } from './frame'
import { mark } from './icons'
import { type Area, type Badge, badges, chart, hand, ladder, scale as ruler, sort, status } from './mapping'
import { FURTHER, place, PLACES, visit } from './places'
import { sketched, sketching } from './sketch'
import { ask, type Desk, entered, mapping, open, owned, type Page, remember, settings, type Space, type Spot, spot, top } from './state'
import { naturally } from './words'

const AREA: Area = { x: PAGE.x - 2, y: 0, w: PAGE.w + 4, h: PAGE.h + 1 }
const CORNER = { w: 172, h: 76 }
const corners = [[AREA.x, 0], [AREA.x + AREA.w - CORNER.w, 0], [AREA.x, AREA.h - CORNER.h], [AREA.x + AREA.w - CORNER.w, AREA.h - CORNER.h]] as const

// ---- keys that do something from a corner ----

// deed is one of the keys a corner may hold (3-44): its name, whether it is lit, and what it does.
export function deed(d: Desk, what: Deed): { words: string; value?: string; lamp?: boolean; press: (() => void) | null } {
  const { u, s } = d, n = s.navigator
  switch (what) {
    case 'needle': return { words: 'CDI', value: s.source === 'gps' ? 'GPS' : 'VLOC', press: () => { s.source = s.source === 'gps' ? 'nav1' : 'gps' } }
    case 'off': {
      const g = u.measure ? geodesic(s.flight.place, u.measure.place) : null
      return { words: u.measure ? `DIS/BRG ${u.measure.name}` : 'DIS/BRG WPT', value: g ? `${units.joined(units.distance(g.distance, u.settings.units))} ${units.joined(units.angle(g.bearing, s.variation, u.settings.units))}` : '______', press: () => ask(d, 'measure') }
    }
    case 'stopwatch': return { words: 'Generic Timer', value: clock(total(u.watch, s.time)), press: () => { u.watch = u.watch.since === null ? { ...u.watch, since: s.time } : { ...u.watch, run: u.watch.run + s.time - u.watch.since, since: null } } }
    case 'observe': return n.suspended ? { words: 'Unsuspend', press: () => resume(n) } : n.legs.find((l) => l.key === n.active)?.segment === 'approach' ? { words: 'Suspend', press: () => suspend(n) } : { words: 'OBS', lamp: n.observed !== null, press: n.active === null || s.source !== 'gps' ? null : () => { observe(n, n.observed === null ? (read(n, here(s))?.course ?? null) : null) } }
    case 'scene': return { words: 'On Scene', lamp: s.scene, press: () => { s.scene = !s.scene } }
    case 'inhibit': return { words: 'HTerrain Inhibit', lamp: s.terrain.inhibited, press: () => { s.terrain.inhibited = !s.terrain.inhibited } }
    case 'reduce': return { words: 'RP Mode', lamp: s.terrain.reduced, press: () => { s.terrain.reduced = !s.terrain.reduced } }
  }
}
// corner is a field or key as it stands on the map or on the Default NAV page. up is the way the map lies, for the wind's arrow.
export function corner(d: Desk, which: Field, x: number, y: number, w: number, h: number, up = 0, ground = 'rgba(8,11,16,0.62)'): Widget[] {
  const [kind, name] = which.split(' ') as [string, string | undefined]
  if (which === 'none') return []
  if (kind === 'deed') { const k = deed(d, name as Deed); return [key(x + 3, y + 3, w - 6, h - 6, k.words, k.press, { value: k.value, lamp: k.lamp, size: 19, large: 23, name: `deed ${name}` })] }
  if (kind === 'page') { const to = place(name!); return to ? [key(x + 3, y + 3, w - 6, h - 6, to.title, () => visit(d, name!), { size: 21, name: `page ${name}` })] : [] }
  return [zone(x, y, w, h, { name: `field ${which}`, paint: (c) => { c.fillStyle = ground; c.fillRect(0, 0, w, h); field(c, d, which as Datum, w / 2, h * 0.2, w - 12, h * 0.48, up) } })]
}
export const titled = (which: Field): string => {
  const [kind, name] = which.split(' ')
  return kind === 'deed' ? DEEDS[name as Deed] : kind === 'page' ? (place(name)?.title ?? '') : FIELDS[which as Datum][1]
}
// fielding is the window a corner's field is chosen in, by its three tabs (3-42).
export function fielding(d: Desk, now: Field, done: (f: Field) => void, bottom = false): Layout {
  const p = top(d.u), tab = p.about.name ?? 'Data', x = PAGE.x + 6, y = 6, w = PAGE.w - 12, h = PAGE.h - 12, side = 118, set = (f: Field) => (): void => { quit(d)(); done(f) }
  const all = (Object.keys(FIELDS) as Datum[]).filter((k) => k !== 'none').map((k) => [FIELDS[k][1], k] as [string, Field])
  const pages = [...Object.keys(PLACES), ...Object.keys(FURTHER).filter((k) => k !== 'home')].map((k) => [place(k)!.title, `page ${k}`] as [string, Field])
  const options = (tab === 'Data' || bottom ? all : tab === 'Function' ? (Object.keys(DEEDS) as Deed[]).map((k) => [DEEDS[k], `deed ${k}`] as [string, Field]) : pages.sort((a, b) => naturally(a[0], b[0]))).concat([['OFF', 'none']])
  const wide = (w - side - 46) / 3, keys = options.map(([name, value], i) => key(4 + (i % 3) * (wide + 6), 4 + Math.floor(i / 3) * 70, wide, 64, name, set(value), { size: 21, chosen: value === now, name: `field ${value}` }))
  return {
    shut: quit(d), widgets: [
      { kind: 'panel', x, y, w, h, tint: '#05070a', name: 'window', paint: (c) => write(c, 'Select User Field', w / 2, 24, 25, INK.white, 'center') }, pane(x + side, y + 46, w - side - 8, h - 54),
      ...tabs((bottom ? ['Data'] : ['Data', 'Function', 'Page']).map((name) => ({ name })), bottom ? 'Data' : tab, (name) => { p.about = { ...p.about, name }; delete d.u.touching.scroll.fields }, x + 4, y + 48, side - 4, bottom ? 100 : 300),
    ], lists: [list(d, 'fields', x + side + 9, y + 55, w - side - 26, h - 72, keys)],
  }
}

// ---- the page ----

export function map(d: Desk, p: Page): Sheet {
  const { u, s } = d, m = u.chart, how = u.mapping, set = u.settings
  if (u.sketch) return sketching(d, AREA)
  if (p.ask === 'measure') return pick(d, { title: 'Waypoint Identifier', done: (o) => { u.measure = o; p.ask = '' }, leave: quit(d) })
  const panned = m.middle !== null, setting = p.ask === 'corners' || p.ask.startsWith('corner '), up = d.k?.sights.map?.view.up ?? 0, bar = { x: AREA.x + 194, y: AREA.h - 68, w: AREA.w - 388, h: 62 }
  const over = ((): Layout | null => {
    if (p.ask === 'menu') return menu(d)
    if (p.ask.startsWith('corner ')) { const i = Number(p.ask.slice(7)); return fielding(d, set.corners[i], (f) => { set.corners = set.corners.map((o, k) => (k === i ? f : o)); p.ask = 'corners' }) }
    return null
  })()
  const badge: Badge[] = [
    ...(m.shown.obstacles && m.detail < 2 && m.range <= (m.reach.obstacles ?? 0) ? [{ sign: 'mast' as const, out: !d.w.database }] : []), ...(m.shown.lines && m.detail < 2 && m.range <= (m.reach.lines ?? 0) ? [{ sign: 'wire' as const, out: !d.w.database }] : []),
    ...(m.terrain ? [{ sign: 'terrain' as const, out: !d.w.relief }] : []), ...(m.shown.traffic && m.range <= (m.reach.traffic ?? 0) ? [{ sign: 'traffic' as const, out: !s.receiving }] : []), ...(how.rain ? [{ sign: 'rain' as const, out: true }] : []), ...(how.storm ? [{ sign: 'storm' as const, out: true }] : []),
  ]
  const widgets: Widget[] = [hand(d, m, 'map', AREA, setting)]
  if (!panned || setting) {
    set.corners.forEach((which, i) => {
      if (i === 2 && how.scale && !setting) return // the colours' scale stands in its place (3-45)
      const [x, y] = corners[i]
      if (setting) widgets.push(key(x + 3, y + 3, CORNER.w - 6, CORNER.h - 6, titled(which), () => ask(d, `corner ${i}`), { size: 22, ink: INK.cyan, name: `corner ${i}` }))
      else widgets.push(...corner(d, which, x, y, CORNER.w, CORNER.h, up))
    })
    if (setting) widgets.push(key(PAGE.x + PAGE.w / 2 - 210, AREA.h - 72, 200, 66, 'Restore Defaults', () => { set.corners = settings().corners }, { size: 22 }), key(PAGE.x + PAGE.w / 2 + 10, AREA.h - 72, 200, 66, 'Done', () => { p.ask = '' }, { size: 24 }))
    else widgets.push(zone(bar.x, bar.y, bar.w, bar.h, { name: 'status', press: () => open(d, 'plan'), paint: (c) => status(c, d, 0, 0, bar.w, bar.h) }), zone(bar.x, bar.y - 34, 220, 30, { name: 'overlays', paint: (c) => badges(c, badge, 0, 0) }))
    const goal = s.navigator.plan.destination, near = goal && geodesic(s.flight.place, goal.place).distance <= how.selector
    if (!setting && near && !s.flight.grounded) widgets.push(key(AREA.x + 4, AREA.h - CORNER.h - 84, 150, 78, 'Visual', () => open(d, 'visual'), { sign: 'procedure', size: 20, lamp: s.navigator.plan.approach?.guidance === 'visual' })) // 3-10
  } else widgets.push(...banner(d))
  return {
    ground: 'black', widgets, over, menu: () => ask(d, 'menu'), zoom: (way) => zoom(m, s, way), back: panned && !setting ? () => centred(m) : setting ? quit(d) : undefined,
    picture: (c) => {
      const sight = chart(c, d, m, { ...AREA, key: 'map', ring: 186, middle: { x: AREA.w / 2, y: 236 }, compass: how.ring, north: { x: 40, y: CORNER.h + 44 }, range: false })
      if (!sight) return
      c.save(); c.translate(AREA.x, 0)
      scaled(c, d, sight.view)
      if (how.scale && !panned) ladder(c, d, 4, AREA.h - 226, 218)
      c.restore()
    },
  }
}
const scaled = (c: Context, d: Desk, v: View): void => ruler(c, d, v, d.u.chart, { x: AREA.w - 20, y: AREA.h - (d.u.chart.middle ? 96 : CORNER.h + 14) }, 19)

// ---- what a touch on it tells ----

// spotted is a thing on the map as a waypoint, where it is one.
export function spotted(d: Desk, i: Item | undefined): Spot | null {
  const r = i?.record as { own?: string; identifier?: string; place?: Spot['place']; key?: number } | undefined
  if (!i || !r) return null
  if (r.own !== undefined) { const o = d.u.own.find((x) => x.name === r.own); return o ? owned(o) : null }
  if (i.points.length !== 1 || ['obstacle', 'traffic', 'line', 'airway', 'airspace', 'leg'].includes(i.kind)) return null
  if ('segment' in r) { const l = i.record as Leg, e = d.w.database?.named(l.name, l.place ?? null)[0]; return e && l.place && geodesic(entered(e).place, l.place).distance < 3000 ? { ...entered(e), place: l.place } : l.place ? { kind: 'point', name: l.name, title: '', region: '', place: l.place } : null }
  return spot(i.record as Parameters<typeof spot>[0])
}
// banner is along the foot while the map has been touched or moved: how far the pointer is, which way, and what lies under it (3-30).
function banner(d: Desk): Widget[] {
  const { u, s } = d, m = u.chart, set = u.settings.units, all = found(m, d.k?.sights.map), first = all[0], p = spotted(d, first), t = told(s, d.w, m), y = AREA.h - 82, x = AREA.x, h = 80, space = first?.kind === 'airspace' ? (first.record as Airspace) : null, mast = first?.kind === 'obstacle' ? (first.record as Obstacle) : null
  const figures: Widget[] = [
    zone(x, y - 4, AREA.w, h + 6, { name: 'banner', paint: (c) => { c.fillStyle = 'rgba(4,6,10,0.92)'; c.fillRect(0, 0, AREA.w, h + 6); write(c, mast ? 'Obstacle' : space ? space.name.slice(0, 26) : first?.kind === 'traffic' ? 'Traffic' : 'Pan Mode', 330, 17, 21, INK.white, 'center') } }),
    words(x + 174, y + 36, 'BRG:', 17, { ink: INK.label }), { ...words(x + 218, y + 36, '', 21), value: units.angle(t ? t.bearing + s.variation : null, s.variation, set) }, words(x + 316, y + 36, 'DIS:', 17, { ink: INK.label }), { ...words(x + 356, y + 36, '', 21), value: units.distance(t?.distance ?? null, set) },
    ...(mast ? [words(x + 174, y + 64, 'MSL:', 17, { ink: INK.label }), { ...words(x + 218, y + 64, '', 21), value: units.altitude(mast.place.altitude, set) }, words(x + 316, y + 64, 'AGL:', 17, { ink: INK.label }), { ...words(x + 356, y + 64, '', 21), value: units.altitude(mast.height, set) }]
      : [words(x + 174, y + 64, 'ETE:', 17, { ink: INK.label }), { ...words(x + 218, y + 64, '', 21), value: units.span(t?.time ?? null) }, words(x + 316, y + 64, 'ELEV:', 17, { ink: INK.label }), { ...words(x + 366, y + 64, '', 21), value: units.altitude(t?.height ?? null, set) }]),
  ]
  const create = (): void => open(d, 'create', { spot: m.pointer ? { kind: 'point', name: '', title: '', region: '', place: { ...m.pointer, altitude: t?.height ?? 0 } } : null })
  const info = p ? key(x + 494, y, 212, h - 2, 'Waypoint Info', () => { remember(u, p); open(d, 'waypoint', { kind: kindred(p), spot: p }) }, { size: 17, name: `info ${p.name}`, paint: (c) => { write(c, p.name, 122, 52, 28, INK.cyan, 'center'); mark(c, d, p, 56, 52, 26) }, align: 'center', value: ' ', large: 24 })
    : space ? key(x + 494, y, 212, h - 2, 'Airspace Info', () => open(d, 'airspace', { name: space.identifier }), { size: 23 }) : key(x + 494, y, 212, h - 2, 'Map Pointer', m.pointer ? create : null, { size: 18, value: 'Create Waypoint', large: 22 })
  return [...figures, key(x + 4, y, 164, h - 2, 'Graphically Edit FPL', () => { sketched(d) }, { size: 21 }), info, key(x + 712, y, 100, h - 2, 'Next', all.length > 1 ? () => { m.chosen = (m.chosen + 1) % all.length } : null, { size: 23 })]
}
export const kindred = (p: Spot): string => (p.kind === 'heliport' || p.kind === 'runway' ? 'airport' : p.kind === 'dme' ? 'vor' : p.kind === 'point' ? 'user' : p.kind)

// ---- its menu ----

const AIRWAYS = ['off', 'low', 'high', 'all'] as const
const DETAIL = ['Most', 'High', 'Medium', 'Least']
function menu(d: Desk): Layout {
  const { u } = d, m = u.chart, how = u.mapping, next = AIRWAYS[(AIRWAYS.indexOf(how.airways) + 1) % 4]
  const sheet = slide(d, 'Map Menu', [
    { name: 'Map Overlays', columns: 4, high: 88, items: [
      item('TOPO', () => { m.topography = !m.topography }, { lamp: m.topography }), item('Terrain', () => { m.terrain = !m.terrain; if (m.terrain) how.rain = false }, { lamp: m.terrain }), item('Traffic', () => { m.shown.traffic = !m.shown.traffic }, { lamp: !!m.shown.traffic }), item('NEXRAD', () => { how.rain = !how.rain; if (how.rain) m.terrain = false }, { lamp: how.rain }),
      item('Stormscope', () => { how.storm = !how.storm }, { lamp: how.storm }), item('Airways', () => { how.airways = next }, { value: how.airways[0].toUpperCase() + how.airways.slice(1), size: 20, large: 26 }),
    ] },
    { columns: 3, high: 88, items: [item('Map Setup', () => { quit(d)(); open(d, 'mapping', {}, 'Map') }, { sign: 'mapped' }), item('Change User Fields', () => { centred(m); ask(d, 'corners') }), item('Restore Defaults', () => restore(d))] },
  ])
  // the slider of how much is drawn stands beside the keys (3-49)
  const keys = sheet.lists![0], room = 116
  sheet.lists = [{ ...keys, w: keys.w - room, widgets: keys.widgets.map((w) => ({ ...w, x: 8 + ((w.x - 8) * (keys.w - room - 24)) / (keys.w - 24), w: (w.w * (keys.w - room - 24)) / (keys.w - 24) })) }]
  const x = keys.x + keys.w - room, y = keys.y + 6, h = keys.h - 16
  return { ...sheet, widgets: [...sheet.widgets, words(x + 52, y + 8, 'Map Detail', 17, { align: 'center' }), words(x + 52, y + 32, DETAIL[m.detail], 20, { align: 'center', ink: INK.cyan }), zone(x + 14, y + 48, 76, h - 60, { name: 'detail', tap: (_, down) => { m.detail = Math.max(0, Math.min(3, Math.floor(down / ((h - 60) / 4)))) as 0 | 1 | 2 | 3 }, paint: (c) => {
    box(c, 0, 0, 76, h - 60, 5, '#0a0d11', INK.edge, 1.6)
    const from = (m.detail * (h - 60)) / 4, shade = c.createLinearGradient(0, from, 0, h - 60)
    shade.addColorStop(0, '#29d5ea'); shade.addColorStop(1, '#0b3fd0')
    c.fillStyle = shade; c.fillRect(4, from + 4, 68, h - 68 - from)
    for (let k = 1; k < 4; k++) { c.fillStyle = INK.edge; c.fillRect(0, (k * (h - 60)) / 4, 76, 1.4) }
  } })] }
}
function restore(d: Desk): void { // everything over the map as it leaves the works, its range kept
  const { u } = d, was = fresh(u.chart.range)
  u.chart = { ...was, extended: true }
  u.mapping = mapping()
}

// ---- its setup ----

const near = (metres: number, d: Desk): string => (metres === Infinity ? 'Unlimited' : metres <= 0 ? 'Off' : units.joined(units.near(metres, d.u.settings.units)))
const far = (d: Desk, most: number, off = true): (readonly [string, number])[] => [...(off ? [['Off', 0] as const] : []), ...RANGES.filter((r) => r <= most * MILE * 1.001).map((r) => [near(r, d), r] as const)]
interface Row { name: string; value?: string; lamp?: boolean; press?: (() => void) | null; options?: readonly (readonly [string, unknown])[]; now?: unknown; done?: (v: never) => void }
const TABS = { Map: 'globe', Aviation: 'waypoint', Airspace: 'airspace', Land: 'city', Traffic: 'traffic', Weather: 'weather' }
const lengths = [[0, 'Off'], [30, '30 SEC'], [60, '60 SEC'], [120, '2 MIN'], [300, '5 MIN'], [600, '10 MIN'], [1200, '20 MIN']] as const
const SPACES: readonly (readonly [Space, string])[] = [['b', 'Class B/TMA/AWY Range'], ['c', 'Class C/CTA Range'], ['d', 'Class A/D Range'], ['restricted', 'Restricted Range'], ['military', 'MOA (Military) Range'], ['other', 'Other Range']]
function setup(d: Desk, tab: string): Row[] {
  const { u } = d, m = u.chart, how = u.mapping, was = fresh(m.range), usual = mapping()
  const range = (name: string, now: number, done: (v: number) => void, most = 1000, off = true): Row => ({ name, value: near(now, d), options: far(d, most, off), now, done: done as (v: never) => void })
  const layer = (name: string, layers: Layer[], most = 1000): Row => range(name, m.shown[layers[0]] ? (m.reach[layers[0]] ?? Infinity) : 0, (v) => { for (const l of layers) { m.shown[l] = v > 0; if (v > 0) m.reach[l] = v } }, most)
  const flag = (name: string, lamp: boolean, press: () => void): Row => ({ name, lamp, press }), pickOne = <T>(name: string, options: readonly (readonly [string, T])[], now: T, done: (v: T) => void): Row => ({ name, value: options.find((o) => o[1] === now)?.[0] ?? '', options, now, done: done as (v: never) => void })
  switch (tab) {
    case 'Map': return [
      pickOne('Orientation', [['North Up', 'north'], ['Track Up', 'track'], ['Heading Up', 'heading']] as const, m.up, (v) => { m.up = v }), range('North Up Above', m.above ?? 0, (v) => { m.above = v || null }), range('Visual APPR Selector', how.selector, (v) => { how.selector = v }, 25),
      flag('Auto Zoom', m.automatic.on, () => { m.automatic.on = !m.automatic.on; m.held = null }), range('Auto Zoom Min', m.automatic.least, (v) => { m.automatic.least = v; m.automatic.most = Math.max(v, m.automatic.most) }, 500, false), range('Auto Zoom Max', m.automatic.most, (v) => { m.automatic.most = v; m.automatic.least = Math.min(v, m.automatic.least) }, 500, false),
      pickOne('Track Vector', lengths.map(([v, name]) => [name, v] as const), m.vector, (v) => { m.vector = v }), pickOne('Constraints', [['Off', 'off'], ['Selected Only', 'selected'], ['Next & Selected', 'next'], ['All', 'all']] as const, how.constraints, (v) => { how.constraints = v }),
      { name: 'Glide Range Ring', value: 'Fixed Wing Only', press: null }, pickOne('NAV Range Ring', [['Off', 'off'], ['On', 'on'], ['Enhanced', 'enhanced']] as const, how.ring, (v) => { how.ring = v }), flag('Fuel Range Ring', !!m.shown.fuel, () => { m.shown.fuel = !m.shown.fuel; m.reach.fuel = Infinity }),
      m.shown.fuel ? pickOne('Fuel Reserve Time', [0, 10, 15, 20, 30, 45, 60, 90, 120].map((v) => [v ? `${v} MIN` : 'None', v * 60] as const), how.reserve, (v) => { how.reserve = v }) : { name: 'Fuel Reserve Time', value: `${Math.round(how.reserve / 60)} MIN`, press: null },
      flag('TOPO Scale', how.scale, () => { how.scale = !how.scale }), layer('Point Obstacle Range', ['obstacles'], 25), layer('HOT Line Range', ['lines'], 25), flag('Selected ALT Range Arc', !!m.shown.intercept, () => { m.shown.intercept = !m.shown.intercept }),
      { name: 'Restore Defaults', press: () => { u.chart = { ...m, up: was.up, above: was.above, automatic: was.automatic, vector: was.vector, shown: { ...m.shown, fuel: false, intercept: true, obstacles: true, lines: true }, reach: { ...m.reach, obstacles: was.reach.obstacles, lines: was.reach.lines } }; Object.assign(how, { selector: usual.selector, constraints: usual.constraints, ring: usual.ring, reserve: usual.reserve, scale: usual.scale }) } },
    ]
    case 'Aviation': return [
      flag('Heliports', !!m.shown.heliport, () => { m.shown.heliport = !m.shown.heliport }), { name: 'SafeTaxi', value: 'No Database', press: null }, flag('Runway Extensions', m.extended, () => { m.extended = !m.extended }), layer('Intersection Range', ['fix'], 100), layer('NDB Range', ['ndb'], 250), layer('VOR Range', ['vor', 'dme'], 500), range('VRP Range', how.visual, (v) => { how.visual = v }, 50),
      range('User Waypoint Range', how.own, (v) => { how.own = v }, 250), range('Airway Range', m.reach.airways ?? 0, (v) => { m.reach.airways = v }, 500), flag('TFR', how.temporary, () => { how.temporary = !how.temporary }),
      { name: 'Restore Defaults', press: () => { m.extended = true; m.shown = { ...m.shown, heliport: true, fix: true, ndb: true, vor: true, dme: true }; m.reach = { ...m.reach, fix: was.reach.fix, ndb: was.reach.ndb, vor: was.reach.vor, dme: was.reach.dme, airways: was.reach.airways }; Object.assign(how, { visual: usual.visual, own: usual.own, temporary: true }) } },
    ]
    case 'Airspace': return [
      range('Airspace Label Range', how.labels, (v) => { how.labels = v }, 100), flag('Smart Airspace', how.smart, () => { how.smart = !how.smart }), pickOne('Show Airspaces', [['All', Infinity], ...[5000, 10000, 12500, 18000].map((f) => [`Below ${units.joined(units.altitude(f * FOOT, u.settings.units))}`, f * FOOT] as const)], how.below, (v) => { how.below = v }),
      ...SPACES.map(([space, name]) => range(name, how.spaces[space], (v) => { how.spaces[space] = v }, 250)), { name: 'Restore Defaults', press: () => Object.assign(how, { labels: usual.labels, smart: true, below: Infinity, spaces: usual.spaces }) },
    ]
    case 'Land': { // the unit's land database has no roads or towns here: its settings are kept, and show nothing
      const level = (name: string, which: 'road' | 'city' | 'river'): Row => pickOne(name, ['Off', 'Low', 'Medium', 'High'].map((v) => [v, v] as const), how.land[which], (v) => { how.land[which] = v })
      return [level('Road Detail', 'road'), level('City Detail', 'city'), flag('State/Province Names', how.land.names, () => { how.land.names = !how.land.names }), level('River/Lake Detail', 'river'), { name: 'Restore Defaults', press: () => { how.land = usual.land } }]
    }
    case 'Traffic': return [layer('Traffic Range', ['traffic'], 100), pickOne('Traffic Type', [['All Traffic', 'all'], ['Alerts & Advisories', 'advisories'], ['Alerts Only', 'alerts']] as const, how.traffic, (v) => { how.traffic = v }), { name: 'Restore Defaults', press: () => { how.traffic = 'all'; m.shown.traffic = true; m.reach.traffic = was.reach.traffic } }]
    default: return [{ name: 'Weather Source', value: 'FIS-B', press: null }, ...['METAR', 'Lightning', 'Cell Movement', 'Cloud Tops'].map((name) => ({ name, value: 'No Data', press: null })), { name: 'Connext Settings', press: null }]
  }
}
export function maps(d: Desk, p: Page): Sheet {
  const x = PAGE.x, y = 50, h = 430, side = 126, inner = { x: x + side + 12, y: y + 9, w: PAGE.w - side * 2 - 24, h: h - 18 }, rows = setup(d, p.tab), row = rows.find((r) => p.ask === `choose ${r.name}`), names = Object.keys(TABS) as (keyof typeof TABS)[]
  const set = (name: string): void => { p.tab = name; delete d.u.touching.scroll.setup }
  const keys = rows.map((r, i) => key(2, i * 84 + 2, inner.w - 14, 78, r.name, r.options ? () => ask(d, `choose ${r.name}`) : (r.press ?? null), { value: r.value, lamp: r.lamp, size: 22, large: 27 }))
  return {
    title: 'Map Setup', sign: 'mapped', widgets: [
      pane(x + side, y, PAGE.w - side * 2, h), ...tabs(names.slice(0, 4).map((name) => ({ name })), p.tab, set, x + 2, y + 2, side, h - 4), ...tabs(names.slice(4).map((name) => ({ name })), p.tab, set, x + PAGE.w - side, y + 2, side - 2, (h - 4) / 2, 'right'),
    ], lists: [list(d, 'setup', inner.x, inner.y, inner.w, inner.h, keys)], over: row?.options ? choose(d, `Select ${row.name}`, row.options as readonly (readonly [string, never])[], row.now as never, (v) => row.done?.(v)) : null,
  }
}

// ---- an airspace ----

export function airspace(d: Desk, p: Page): Sheet {
  const { u, s } = d, a = d.w.database?.airspaces(d.u.chart.middle ?? s.flight.place, 200 * MILE).find((o) => o.identifier === p.about.name) ?? d.w.database?.airspaces(s.flight.place, 200 * MILE).find((o) => o.identifier === p.about.name), set = u.settings.units
  if (!a) return { title: 'Airspace Info', sign: 'airspace', widgets: [words(PAGE.x + PAGE.w / 2, 220, 'No Data', 26, { align: 'center', ink: INK.grey })] }
  const bound = a.ring.reduce((b, q) => ({ n: Math.max(b.n, q.latitude), s: Math.min(b.s, q.latitude), e: Math.max(b.e, q.longitude), w: Math.min(b.w, q.longitude) }), { n: -9, s: 9, e: -9, w: 9 }), middle = { latitude: (bound.n + bound.s) / 2, longitude: (bound.e + bound.w) / 2, altitude: 0 }, reach = Math.max(...a.ring.map((q) => geodesic(middle, q).distance), MILE), m = u.charts.preview
  const NAMES: Record<string, string> = { b: 'Class B/TMA/AWY', c: 'Class C/CTA', d: 'Class A/D', restricted: 'Restricted', prohibited: 'Prohibited', military: 'MOA (Military)', other: 'Other' }, edge = Math.min(...a.ring.map((q) => geodesic(s.flight.place, q).distance)), area = { x: PAGE.x + 330, y: 50, w: PAGE.w - 336, h: 430 }
  return {
    title: a.name, sign: 'airspace', widgets: [
      { kind: 'panel', x: PAGE.x + 6, y: 50, w: 318, h: 430, tint: INK.black }, ...([['Type', a.class.length < 3 ? `Class ${a.class}` : NAMES[sort(a)]], ['Ceiling', units.joined(units.altitude(a.ceiling, set))], ['Floor', a.floor <= 0 ? 'Surface' : `${units.joined(units.altitude(a.floor, set))}${a.grounded ? ' AGL' : ''}`], ['Boundary', units.joined(units.distance(edge, set))]] as const).flatMap(([name, value], i) => [words(PAGE.x + 22, 82 + i * 72, name, 19, { ink: INK.label }), words(PAGE.x + 22, 112 + i * 72, value, 25)]),
      key(PAGE.x + 18, 396, 294, 74, 'Frequencies', null, { size: 24 }), zone(area.x, area.y, area.w, area.h, { paint: (c) => box(c, 0, 0, area.w, area.h, 5, null, '#b9d3ee', 3) }),
    ],
    picture: (c) => { chart(c, d, { ...m, range: reach, middle, up: 'north' }, { ...area, key: 'space', ring: 170, north: { x: 44, y: 36 } }) },
  }
}
