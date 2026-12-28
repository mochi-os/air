// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What each page's Options menu holds, and the menus under it: the ADI's (37, 41 to 49,
// 270), the needle's (53 to 59), the maps' (111 to 132), the weather's (169 to 171), the
// lightning's (173), the ground's (180), the traffic's (190 to 200) and the radar
// altimeter's (255).

import type { Airport, Airspace, Beacon, Waypoint } from '../../garmin/database'
import { geodesic } from '../../earth'
import { RANGES, type Chart } from '../chart'
import { clamp, D, decimals, FOOT, KNOT, MILE, write } from '../paint'
import { awareness } from '../suite'
import { altitude, distance, type Figure, joined, near, place, speed } from '../units'
import { course, direct, steer } from './course'
import { DATA, datum } from './dials'
import { field } from './attitude'
import { MIDDLE, TONE } from './glass'
import { choice, type Item, lamp, type Menu, row } from './sheet'
import { type At, back, FIELDS, type Mapped, open, plan, settings, skies, SKIES, SOURCES, titled, type Unit, written } from './state'
import { FILTERS } from './traffic'
import { ADVISED, COUNTY, FORECASTS, HOURS, LEGEND, PRODUCTS, type Service, SOURCES as PICTURES, TIMED } from './weather'

const VECTORS = [0, 30, 60, 120, 300, 600, 1200] as const // s (129)
const ahead = (s: number): string => (s === 0 ? 'Off' : s < 120 ? `${s} sec` : `${s / 60} min`)
const DETAIL: readonly string[] = ['Most', '', '', 'Least']
const go = (x: At, name: string, sheet = name): Item => ({ name, act: () => open(x.u, sheet) })
const pick = (x: At, name: string, value: Figure | string, sheet: string, turn?: (clicks: number) => void): Item => ({ name, value, act: () => open(x.u, sheet), turn })
const grey = (name: string, more: Partial<Item> = {}): Item => ({ name, act: null, ...more })
const flip = (list: string[], name: string): string[] => (list.includes(name) ? list.filter((n) => n !== name) : [...list, name])
const step = <T>(all: readonly T[], now: T, clicks: number): T => all[clamp(all.indexOf(now) + clicks, 0, all.length - 1)]
const restore = (act: () => void): Item => ({ name: 'Restore Defaults', act })

// ---- how far out a thing is still drawn ----

const LAYERS: Record<string, keyof Chart['reach']> = { 'Large APT': 'large', 'Medium APT': 'medium', 'Small APT': 'small', Heliports: 'heliport', VOR: 'vor', NDB: 'ndb', Intersections: 'fix', Obstacles: 'obstacles', Wires: 'lines' }
const REACH = RANGES.filter((r) => r >= 0.5 * MILE && r <= 500 * MILE)
function ranged(u: Unit, name: string): { now: number; set: (metres: number) => void } {
  const m = u.charts.Map, layer = LAYERS[name], one = name in u.skies.kinds ? u.skies.kinds[name] : ({ 'Private APT': u.strips, 'VOR Compass': u.roses, 'Runway EXT': u.extension, 'ALT Labels': u.skies } as Record<string, { reach: number }>)[name]
  if (layer) return { now: m.reach[layer] ?? 0, set: (v) => { m.reach[layer] = v } }
  if (one) return { now: one.reach, set: (v) => { one.reach = v } }
  if (name === 'AutoZoom Min') return { now: m.automatic.least, set: (v) => { m.automatic.least = Math.min(v, m.automatic.most) } }
  if (name === 'AutoZoom Max') return { now: m.automatic.most, set: (v) => { m.automatic.most = Math.max(v, m.automatic.least) } }
  const road = name === 'High Airways' ? 'high' : 'low'
  return { now: u.airways.Map.reach[road], set: (v) => { u.airways.Map.reach[road] = v } }
}
const within = (name: string): readonly number[] => (name.startsWith('AutoZoom') ? RANGES : REACH)
const closestTo = (all: readonly number[], now: number): number => all.reduce((best, r) => (Math.abs(r - now) < Math.abs(best - now) ? r : best))
const reach = (x: At, name: string): Item => { const r = ranged(x.u, name), all = within(name); return pick(x, name.startsWith('AutoZoom') ? name : `${name} RNG`, near(r.now, x.u.units), `Range:${name}`, (clicks) => r.set(step(all, closestTo(all, r.now), clicks))) }
const pair = (x: At, name: string, lit: boolean, set: () => void): Item[] => [lamp(name, lit, set), reach(x, name)]

// ---- the pieces several pages share ----

const layer = (m: Chart, name: string, ...all: (keyof Chart['shown'])[]): Item => { const lit = !!m.shown[all[0]]; return lamp(name, lit, () => { for (const l of all) m.shown[l] = !lit }) }
const CEILINGS = [3000, 5000, 10000, 18000]
const airy = (x: At, which: 'show' | 'card'): string => (x.u.skies[which] === 'Below' ? `Below ${joined(altitude(x.u.skies.ceiling, x.u.units))}` : x.u.skies[which])
function rain(u: Unit, page: 'Map' | 'HSI Map', name: string): Item { return lamp(name === 'METARs' ? 'METAR' : name, u.layers[page].includes(name), () => { u.layers[page] = flip(u.layers[page], name) }) }
const sirius = (u: Unit, page: Mapped): boolean => u.radar[page] !== 'FIS-B'
const pointers = (x: At): Item[] => x.u.pointers.flatMap((p, k): Item[] => {
  const own = k ? 'nav2' : 'nav1', words = p.source === 'gps' ? `GPS${k + 1}` : `NAV${k + 1}`
  return [lamp(`Bearing ${k + 1}`, p.on, () => { p.on = !p.on }), { name: `Bearing ${k + 1} Source`, value: words, act: () => { p.source = (p.source === 'gps' ? own : 'gps') as never } }]
})
const needles = (x: At): Item[] => {
  const { u } = x, c = course(x)
  return [
    lamp('CDI/VDI Preview', u.preview, () => { u.preview = !u.preview }), lamp('LOC CDI Prompting', u.prompting, () => { u.prompting = !u.prompting }),
    { name: 'CRS Options', act: c.free ? () => open(u, 'CRS Options') : null }, go(x, 'Misc. Field', 'Misc. Field:HSI'),
  ]
}
const SURFACES: readonly [RegExp, string][] = [[/^(ASP|BIT|MAC|TAR)/i, 'Asphalt'], [/^(CON|PEM)/i, 'Concrete'], [/^(TURF|GRASS|SOD)/i, 'Turf'], [/^GR/i, 'Gravel'], [/^(DIRT|EARTH|CLAY|SAND)/i, 'Dirt'], [/^WAT/i, 'Water']]
const paved = (surface: string): string => SURFACES.find(([like]) => like.test(surface))?.[1] ?? (surface ? surface[0].toUpperCase() + surface.slice(1).toLowerCase() : '____')
const waypoint = (record: unknown): Waypoint => record as Waypoint

const MENUS: Record<string, (x: At, of: string) => Menu> = {
  Range: ({ u }, name) => { const r = ranged(u, name), all = within(name); return choice(u, `${name}${name.startsWith('AutoZoom') ? '' : ' RNG'}`, all, closestTo(all, r.now), r.set, (v) => joined(near(v, u.units))) },

  // ---- the ADI ----
  'ADI Options': (x) => ({ title: 'ADI Options', items: [go(x, 'Airspeeds'), go(x, 'Minimums'), go(x, 'NAV Options'), lamp(`${x.u.units.altitude === 'feet' ? 'Meters' : 'Feet'} Overlay`, x.u.overlay, () => { x.u.overlay = !x.u.overlay }), pick(x, 'ADI ACFT Symbol', x.u.symbol, 'ADI ACFT Symbol'), go(x, 'Terrain SVT'), go(x, 'Misc. Field', 'Misc. Field:ADI'), go(x, 'Sensors')] }),
  Airspeeds: ({ u, s }) => {
    const labels = [...new Set(s.profile.speeds.map((v) => v.label))]
    return { title: 'Airspeeds', items: [
      { name: 'All On', act: u.speeds.off.length ? () => { u.speeds.off = [] } : null }, { name: 'All Off', act: u.speeds.off.length < labels.length ? () => { u.speeds.off = labels } : null },
      ...s.profile.speeds.map((v): Item => { const now = u.speeds.set[v.label] ?? v.speed; return { name: v.label, lamp: !u.speeds.off.includes(v.label), beside: speed(now * KNOT, u.units), act: () => { u.speeds.off = flip(u.speeds.off, v.label) }, turn: (clicks) => { u.speeds.set[v.label] = clamp(now + clicks, 20, 200) } } }),
      restore(() => { u.speeds = { off: [], set: {} } }),
    ] }
  },
  Minimums: (x) => {
    const { s, u } = x, m = s.minimum, on = m.kind !== 'off', turn = (clicks: number) => { s.minimum = { ...m, altitude: clamp((Math.round(m.altitude / FOOT / 10) + clicks) * 10 * FOOT, 0, 16000 * FOOT), stage: 'waiting' } }
    return { title: 'Minimums', items: [
      lamp('Altitude Minimum Bug', on, () => { s.minimum = { ...m, kind: on ? 'off' : u.minimums, stage: 'waiting' } }),
      { name: 'Alt Min Source', value: (on ? m.kind : u.minimums) === 'altitude' ? 'Baro' : 'Radar', act: () => { u.minimums = (on ? m.kind : u.minimums) === 'altitude' ? 'height' : 'altitude'; if (on) s.minimum = { ...m, kind: u.minimums, stage: 'waiting' } } },
      { name: 'Alt Min Value', value: altitude(m.altitude, u.units), act: () => open(u, 'Alt Min Value'), turn },
    ] }
  },
  'Alt Min Value': ({ s, u }) => ({ title: `Alt Min (${u.units.altitude === 'feet' ? 'ft' : 'm'})`, pad: { kind: 'figures', most: 5, now: altitude(s.minimum.altitude, u.units).text, enter: (text) => { const v = Number(text) * (u.units.altitude === 'feet' ? FOOT : 1); if (v > 16000 * FOOT) return false; s.minimum = { ...s.minimum, altitude: v, stage: 'waiting' }; return true } } }),
  'NAV Options': ({ u }) => ({ title: 'NAV Options', items: [lamp('CRS Devs', u.deviations, () => { u.deviations = !u.deviations })] }),
  'ADI ACFT Symbol': ({ u }) => choice(u, 'ADI ACFT Symbol', ['Standard', 'Chevron'] as const, u.symbol, (v) => { u.symbol = v }),
  'Terrain SVT': (x) => ({ title: 'Terrain SVT', items: [{ name: 'Synthetic Terrain', lamp: x.u.vision.on, act: x.w.relief ? () => { x.u.vision.on = !x.u.vision.on } : null }, go(x, 'Settings', 'SVT Settings')] }),
  'SVT Settings': ({ u }) => ({ title: 'SVT Settings', items: [lamp('Horizon Headings', u.vision.headings, () => { u.vision.headings = !u.vision.headings }), lamp('Airport Signs', u.vision.signs, () => { u.vision.signs = !u.vision.signs })] }),
  'Misc. Field': (x, of) => {
    const { u } = x, page = of as 'ADI' | 'HSI'
    return { title: 'Misc. Field', items: [
      ...FIELDS.map((name): Item => ({ name: name === 'G Meter' ? 'G\nMeter' : name, lamp: u.field[page] === name, beside: field(x, name) ?? '', act: () => { u.field[page] = u.field[page] === name ? null : name } })),
      { name: 'Wind Format', value: ['Components', 'Arrow and Speed', 'Direction and Speed'][u.wind - 1], act: () => open(u, 'Wind Format') },
    ] }
  },
  'Wind Format': ({ u }) => choice(u, 'Wind Format', [1, 2, 3] as const, u.wind, (v) => { u.wind = v }, (v) => ['Components', 'Arrow and Speed', 'Direction and Speed'][v - 1]),
  Sensors: (x) => ({ title: 'Sensors', items: [pick(x, 'AHRS', 'AHRS 1', 'AHRS'), pick(x, 'ADC', 'ADC 1', 'ADC')] }), // its own, the only ones wired to it
  AHRS: ({ u }) => choice(u, 'AHRS', ['AHRS 1'], 'AHRS 1', () => {}),
  ADC: ({ u }) => choice(u, 'ADC', ['ADC 1'], 'ADC 1', () => {}),

  // ---- the needle ----
  'CDI Options': (x) => ({ title: 'CDI Options', items: needles(x).slice(1, 3) }),
  'HSI Options': (x) => ({ title: 'HSI Options', items: [...pointers(x), ...needles(x)] }),
  'CRS Options': (x) => { // the course while the pilot may set it (54)
    const c = course(x), title = x.u.source === 'gps' ? 'OBS' : 'CRS'
    return { title: 'CRS Options', items: [{ name: title, value: written(x.u, x.s, c.bearing, true), act: () => open(x.u, 'Course'), turn: (clicks) => steer(x, clicks) }, { name: 'Center CDI', act: () => { direct(x); back(x.u) } }] }
  },
  Course: (x) => { const now = Number(written(x.u, x.s, course(x).bearing, true).text); return { title: 'Course (°)', pad: { kind: 'figures', most: 3, now: String(now).padStart(3, '0'), enter: (text) => { const to = Number(text); if (to > 360) return false; steer(x, Math.round(((to - now + 540) % 360) - 180)); return true } } } },
  'CDI Source': (x) => choice(x.u, 'CDI Source', SOURCES, x.u.source, (v) => { x.u.source = v; if (x.u.sync.source) x.s.source = v }, (v) => titled(x.s, v)),

  // ---- the maps ----
  'HSI Map Options': (x) => ({ title: 'HSI Map Options', items: [go(x, 'Map Options', 'Chart:HSI Map'), go(x, 'Traffic Options'), ...pointers(x), ...needles(x)] }),
  'Map Options': (x) => {
    const { u } = x, m = u.charts.Map
    return { title: 'Map Options', items: [
      lamp('Topo', m.topography, () => { m.topography = !m.topography }), lamp('Terrain', m.terrain, () => { m.terrain = !m.terrain }), layer(m, 'Traffic', 'traffic'), rain(u, 'Map', 'NEXRAD'), lamp('Weather Legend', u.legend, () => { u.legend = !u.legend }),
      go(x, 'Map Options', 'Chart:Map'), go(x, 'Aviation Options'), go(x, 'Land Options'), go(x, 'Weather Options', 'Weather Options:Map'),
      restore(() => { const now = u.charts.Map.range, base = settings(); u.charts.Map = { ...plan('Map'), range: now }; for (const k of ['skies', 'strips', 'roses', 'extension'] as const) Object.assign(u, { [k]: base[k] }); u.airways.Map = base.airways.Map; u.layers.Map = []; u.legend = true }),
    ] }
  },
  Chart: (x, of) => {
    const { u } = x, page = of as 'Map' | 'HSI Map', m = u.charts[page], detail = pick(x, 'Map Detail', ['Most', 'High', 'Medium', 'Least'][m.detail], `Map Detail:${page}`), vector = pick(x, 'Track Vector', ahead(m.vector), `Track Vector:${page}`), ring = lamp('Range Ring', m.ring, () => { m.ring = !m.ring })
    if (page === 'Map') return { title: 'Map Options', items: [
      lamp('AutoZoom', m.automatic.on, () => { m.automatic.on = !m.automatic.on; m.held = null }), reach(x, 'AutoZoom Min'), reach(x, 'AutoZoom Max'), layer(m, 'LAT/LON Lines', 'grid'), pick(x, 'Orientation', { north: 'North Up', track: 'Track Up', heading: 'Heading Up' }[m.up], 'Orientation'),
      layer(m, 'Selected ALT Range Arc', 'intercept'), vector, ring, detail, restore(() => { const base = plan('Map'); Object.assign(m, { automatic: base.automatic, held: null, up: base.up, vector: base.vector, ring: base.ring, detail: base.detail }); m.shown = { ...m.shown, grid: false, intercept: false } }),
    ] }
    const roads = u.airways['HSI Map']
    return { title: 'Map Options', items: [
      ring, detail, pick(x, 'Airspaces', airy(x, 'card'), 'Show Airspaces:card'), pick(x, 'Airways', roads.low && roads.high ? 'All' : roads.low ? 'Low' : roads.high ? 'High' : 'Off', 'Airways:HSI Map'), layer(m, 'OBST/Wire', 'obstacles', 'lines'), lamp('Terrain', m.terrain, () => { m.terrain = !m.terrain }), lamp('Topo', m.topography, () => { m.topography = !m.topography }),
      vector, layer(m, 'Traffic', 'traffic'), lamp('Weather Legend', u.legend, () => { u.legend = !u.legend }), go(x, 'Weather Options', 'Weather Options:HSI Map'),
      restore(() => { const now = m.range; u.charts['HSI Map'] = { ...plan('HSI Map'), range: now }; u.skies.card = 'All'; u.airways['HSI Map'] = settings().airways['HSI Map']; u.layers['HSI Map'] = [] }),
    ] }
  },
  'Map Detail': ({ u }, of) => { const m = u.charts[of as Mapped]; return { title: 'Map Detail', slide: { words: '', share: 1 - m.detail / 3, step: 1 / 3, set: (share) => { m.detail = Math.round((1 - share) * 3) as Chart['detail'] }, upright: DETAIL } } },
  'Track Vector': ({ u }, of) => { const m = u.charts[of as Mapped]; return choice<number>(u, 'Track Vector', VECTORS, m.vector, (v) => { m.vector = v }, ahead) },
  Orientation: ({ u }) => choice(u, 'Orientation', ['north', 'track', 'heading'] as const, u.charts.Map.up, (v) => { u.charts.Map.up = v }, (v) => ({ north: 'North Up', track: 'Track Up', heading: 'Heading Up' })[v]),
  Airways: ({ u }, of) => { const roads = u.airways[of as 'Map']; return choice(u, 'Airways', ['Off', 'All', 'High', 'Low'], roads.low && roads.high ? 'All' : roads.low ? 'Low' : roads.high ? 'High' : 'Off', (v) => { roads.low = v === 'All' || v === 'Low'; roads.high = v === 'All' || v === 'High'; u.charts[of as 'Map'].shown.airways = v !== 'Off' }) },
  'Show Airspaces': (x, of) => { const which = of as 'show' | 'card', k = x.u.skies, below = CEILINGS.map((feet) => `Below ${joined(altitude(feet * FOOT, x.u.units))}`); return choice(x.u, 'Airspaces', ['Off', 'All', ...below], airy(x, which), (v) => { const n = below.indexOf(v); k[which] = n < 0 ? (v as 'Off') : 'Below'; if (n >= 0) k.ceiling = CEILINGS[n] * FOOT }) },
  'Aviation Options': (x) => {
    const { u } = x, m = u.charts.Map, k = u.skies, roads = u.airways.Map, any = !!(m.shown.large || m.shown.medium || m.shown.small), road = (which: 'low' | 'high') => () => { roads[which] = !roads[which]; m.shown.airways = roads.low || roads.high }
    return { title: 'Aviation Opts', items: [
      lamp('Airports', any, () => { m.shown.large = m.shown.medium = m.shown.small = !any }), go(x, 'Airport Options'), layer(m, 'Heliports', 'heliport'), reach(x, 'Heliports'),
      lamp('Airspaces', k.show !== 'Off', () => { k.show = k.show === 'Off' ? 'All' : 'Off' }), go(x, 'Airspace Options'), pick(x, 'Airways', roads.low && roads.high ? 'All' : roads.low ? 'Low' : roads.high ? 'High' : 'Off', 'Airways:Map'),
      ...pair(x, 'Low Airways', roads.low, road('low')), ...pair(x, 'High Airways', roads.high, road('high')), layer(m, 'VOR', 'vor', 'dme'), reach(x, 'VOR'), ...pair(x, 'VOR Compass', u.roses.on, () => { u.roses.on = !u.roses.on }), layer(m, 'NDB', 'ndb'), reach(x, 'NDB'), layer(m, 'Intersections', 'fix'), reach(x, 'Intersections'),
      grey('VRP', { lamp: false }), ...pair(x, 'Runway EXT', u.extension.on, () => { u.extension.on = !u.extension.on }), grey('SafeTaxi', { lamp: false }), grey('TFR', { lamp: false }),
      restore(() => { const base = plan('Map'), from = settings(); for (const l of ['large', 'medium', 'small', 'heliport', 'vor', 'dme', 'ndb', 'fix', 'airways'] as const) { m.shown[l] = base.shown[l]; m.reach[l] = base.reach[l] } u.skies = { ...skies(), card: k.card }; u.strips = from.strips; u.roses = from.roses; u.extension = from.extension; u.airways.Map = from.airways.Map }),
    ] }
  },
  'Airport Options': (x) => { const { u } = x, m = u.charts.Map; return { title: 'Airport Options', items: [layer(m, 'Large APT', 'large'), reach(x, 'Large APT'), layer(m, 'Medium APT', 'medium'), reach(x, 'Medium APT'), layer(m, 'Small APT', 'small'), reach(x, 'Small APT'), ...pair(x, 'Private APT', u.strips.on, () => { u.strips.on = !u.strips.on })] } },
  'Airspace Options': (x) => {
    const { u } = x, k = u.skies
    return { title: 'Airspace Opts', items: [
      pick(x, 'Show Airspaces', airy(x, 'show'), 'Show Airspaces:show'), lamp('Smart Airspaces', k.smart, () => { k.smart = !k.smart }), ...pair(x, 'ALT Labels', k.labels, () => { k.labels = !k.labels }),
      ...SKIES.flatMap((name) => pair(x, name, k.kinds[name].on, () => { k.kinds[name].on = !k.kinds[name].on })), restore(() => { u.skies = { ...skies(), card: k.card } }),
    ] }
  },
  'Land Options': (x) => {
    const m = x.u.charts.Map
    return { title: 'Land Options', items: [
      ...['Cities', 'Roads', 'Railroads', 'Rivers/Lakes', 'State Borders'].map((name) => grey(name, { lamp: false })), layer(m, 'Obstacles', 'obstacles'), reach(x, 'Obstacles'), layer(m, 'Wires', 'lines'), reach(x, 'Wires'),
      restore(() => { const base = plan('Map'); for (const l of ['obstacles', 'lines'] as const) { m.shown[l] = base.shown[l]; m.reach[l] = base.reach[l] } }),
    ] }
  },
  'Weather Options': (x, of) => {
    const { u } = x, page = of as 'Map' | 'HSI Map', satellite = sirius(u, page)
    return { title: 'Weather Opts', items: [
      { name: 'Datalink Weather', value: satellite ? 'SiriusXM' : 'FIS-B', act: () => { u.radar[page] = satellite ? 'FIS-B' : 'Composite' } }, rain(u, page, 'NEXRAD'), { name: 'NEXRAD Source', value: satellite ? u.radar[page] : undefined, act: satellite ? () => { u.radar[page] = u.radar[page] === 'Base' ? 'Composite' : 'Base' } : null },
      ...(page === 'Map' ? [rain(u, page, 'METARs')] : []), rain(u, page, 'Lightning'), rain(u, page, 'Stormscope'), { name: 'Stormscope Mode', value: u.storm.mode, act: () => { u.storm.mode = u.storm.mode === 'Cell' ? 'Strike' : 'Cell' } }, restore(() => { u.layers[page] = []; u.radar[page] = 'FIS-B' }),
    ] }
  },

  // ---- what lies under a finger (134, 135) ----
  Info: (x) => {
    const { s, u, w } = x, subject = u.subject
    if (!subject) return { title: 'Info', items: [] }
    if (subject.kind === 'airspace') { const a = subject.record as Airspace; return { title: 'Info - Airspace', items: [row('Name', a.name), row('Class', a.class.length === 1 ? `Class ${a.class}` : a.class[0].toUpperCase() + a.class.slice(1)), row('Status', '____'), row('Controlling Agency', '____'), row('Ceiling', altitude(a.ceiling, u.units)), row('Floor', a.floor <= 0 ? 'Surface' : { ...altitude(a.floor, u.units), unit: `${altitude(a.floor, u.units).unit}${a.grounded ? ' AGL' : ''}` })] } }
    const p = waypoint(subject.record), g = geodesic(s.flight.place, p.place), items: Item[] = [row('Bearing', written(u, s, u.failed.position ? null : g.bearing)), row('Distance', distance(u.failed.position ? null : g.distance, u.units)), row('Coordinates', place(p.place).join('\n'))]
    if ('runways' in p) return { title: `Info - ${p.identifier}`, items: [go(x, 'General Info'), go(x, 'Runways'), go(x, 'Frequencies'), ...items] }
    const about = w.database?.nearest(p.place, ['airport'], 1, 200 * MILE)[0], title = p.kind === 'fix' ? 'INT' : p.kind.toUpperCase()
    if ('frequency' in p) items.push(row('Name', p.name || '____'), row('Frequency', p.kind === 'ndb' ? decimals((p as Beacon).frequency, 1) : decimals((p as Beacon).frequency, 2)), row('Station DECL', `${Math.abs(Math.round(p.variation / D))}° ${p.variation < 0 ? 'W' : 'E'}`), row('DME', p.ranging ? 'Yes' : 'No'))
    if (about) items.push(row('Nearest Airport', `${about.record.identifier}\n${joined(distance(about.distance, u.units))} ${written(u, s, about.bearing).text}°`))
    return { title: `Info - ${title}`, items: [row('Identifier', p.identifier), ...items] }
  },
  'General Info': ({ u }) => { const a = u.subject?.record as Airport; return { title: 'General Info', items: [row('Identifier', a.identifier), row('Name', a.name || '____'), row('City', a.city || '____'), row('Region', a.region || '____'), row('Elevation', altitude(a.place.altitude, u.units)), row('Usage', a.private ? 'Private' : 'Public'), row('Coordinates', place(a.place).join('\n'))] } },
  Runways: ({ u }) => { const a = u.subject?.record as Airport; return { title: 'Runways', items: [...a.runways.map((r) => row(r.ends.map((e) => e.name).join('-'), `${joined({ text: altitude(r.length, u.units).text, unit: '' })} x ${joined(altitude(r.width, u.units))}\n${paved(r.surface)}${r.lit ? ', Lighted' : ''}`)), ...a.pads.map((p) => row(p.name, `${altitude(p.length, u.units).text} x ${joined(altitude(p.width, u.units))}`))] } },
  Frequencies: ({ u }) => { const a = u.subject?.record as Airport; return { title: 'Frequencies', items: a.frequencies.map((f, k) => row(a.frequencies.findIndex((o) => o.use === f.use) === k ? f.use : `${f.use} ${k + 1}`, decimals(f.value, 3))) } },

  // ---- the weather ----
  'SXM WX Options': (x) => ({ title: 'SXM WX Options', items: [go(x, 'Layers', 'Layers:SXM WX'), go(x, 'Legend', 'WX Legend:SXM WX'), pick(x, 'NEXRAD Source', x.u.radar['SXM WX'], 'NEXRAD Source:SXM WX'), go(x, 'Datalink Status')] }),
  'FIS-B WX Options': (x) => ({ title: 'FIS-B WX Options', items: [go(x, 'Layers', 'Layers:FIS-B WX'), go(x, 'Legend', 'WX Legend:FIS-B WX'), pick(x, 'NEXRAD Source', x.u.radar['FIS-B WX'], 'NEXRAD Source:FIS-B WX')] }),
  Layers: (x, of) => {
    const { u } = x, service = of as Service, product = (name: string): Item => lamp(name, u.layers[service].includes(name), () => { u.layers[service] = flip(u.layers[service], name) })
    return { title: 'Layers', items: PRODUCTS[service].flatMap((name): Item[] => [product(name), ...(name === 'AIRMETs' ? [go(x, 'AIRMET Settings', 'AIRMET Setup')] : name === 'G-AIRMETs' ? [pick(x, 'G-AIRMET Forecast', u.advice.forecast, 'Forecast:forecast')] : name === 'County Warnings' ? [go(x, 'County Warning Settings', 'County Setup')] : [])]).concat(service === 'SXM WX' ? [pick(x, 'Surface Analysis', u.advice.surface, 'Forecast:surface'), pick(x, 'City Forecast', u.advice.city, 'Forecast:city')] : []) }
  },
  'AIRMET Setup': ({ u }) => ({ title: 'AIRMET Setup', items: ADVISED.map((name) => lamp(name, !u.advice.off.includes(name), () => { u.advice.off = flip(u.advice.off, name) })) }),
  'County Setup': ({ u }) => ({ title: 'County Setup', items: COUNTY.map((name) => lamp(name, !u.advice.off.includes(name), () => { u.advice.off = flip(u.advice.off, name) })) }),
  Forecast: ({ u }, of) => (of === 'forecast' ? choice(u, 'Forecast', FORECASTS, u.advice.forecast, (v) => { u.advice.forecast = v }) : choice(u, 'Forecast', HOURS, u.advice[of as 'surface' | 'city'], (v) => { u.advice[of as 'surface' | 'city'] = v })),
  'NEXRAD Source': ({ u }, of) => choice(u, 'NEXRAD Source', PICTURES[of as Service], u.radar[of as Service], (v) => { u.radar[of as Service] = v }),
  'WX Legend': ({ u }, of) => {
    const on = [...PRODUCTS[of as Service].filter((name) => u.layers[of as Service].includes(name)), ...(of === 'SXM WX' ? [u.advice.surface === 'Off' ? '' : 'Surface Analysis', u.advice.city === 'Off' ? '' : 'City Forecast'].filter(Boolean) : [])]
    return { title: 'WX Legend', items: on.flatMap((name): Item[] => [{ name, ink: TONE.label }, ...(LEGEND[name] ?? []).map(([words, swatch]): Item => ({ name: words, swatch }))]) }
  },
  'Time Stamps': ({ u }, of) => ({ title: 'Time Stamps', items: u.layers[of as Service].map((name): Item => ({ name: `${TIMED[name] ?? name}\nNo Data`, ink: '#8b939c', left: true })) }),
  'Datalink Status': () => ({ title: 'Datalink Status', text: '', paint: (c) => { // no receiver answers, so there is no name to give and every product is out of reach (171)
    write(c, 'Data ID', MIDDLE - 30, 84, 20, TONE.label, 'center'); write(c, '_______', MIDDLE - 30, 106, 20, '#ffffff', 'center')
    write(c, 'Subscription Level', 112, 142, 18, TONE.label); write(c, 'None', 112, 166, 20, '#ffffff')
    write(c, 'Version: ____', 288, 142, 18, TONE.label); write(c, 'S/N: ____', 288, 166, 18, TONE.label)
    PRODUCTS['SXM WX'].forEach((name, k) => write(c, TIMED[name] ?? name, k % 2 ? 254 : 112, 194 + (k >> 1) * 21, 16.5, '#7f878f'))
    write(c, 'Unavailable', 112, 392, 16.5, '#7f878f'); write(c, 'Subscribed', 214, 392, 16.5, '#ffffff'); write(c, 'Available', 308, 392, 16.5, TONE.green)
  } }),

  // ---- the lightning, the ground and the traffic ----
  'Lightning Options': ({ u }) => ({ title: 'Lightning Opts', items: [{ name: 'View', value: u.storm.view === 'full' ? '360°' : 'Arc', act: () => { u.storm.view = u.storm.view === 'full' ? 'arc' : 'full' } }, { name: 'Mode', value: u.storm.mode, act: () => { u.storm.mode = u.storm.mode === 'Cell' ? 'Strike' : 'Cell' } }] }),
  'Terrain Options': ({ s, u, w }) => {
    const t = u.terrain, slow = s.flight.speed < 30 * KNOT, testing = awareness(s, w) === 'TER TEST'
    return { title: 'Terrain Options', items: [
      { name: 'View', value: t.view === 'full' ? '360°' : 'Arc', act: () => { t.view = t.view === 'full' ? 'arc' : 'full' } }, lamp('Flight Plan', t.plan, () => { t.plan = !t.plan }), lamp('Legend', t.legend, () => { t.legend = !t.legend }),
      { name: 'Terrain Inhibit', lamp: s.terrain.inhibited, act: w.relief ? () => { s.terrain.inhibited = !s.terrain.inhibited } : null }, { name: 'Terrain Test', act: w.relief && slow && !testing ? () => { s.terrain.tested = s.time; u.sheets = []; u.page = 'Terrain' } : null },
    ] }
  },
  'Traffic Options': (x) => {
    const { s, u } = x, t = u.traffic
    return { title: 'Traffic Options', items: [
      pick(x, 'Altitude Filter', t.filter, 'Altitude Filter'), pick(x, 'Motion Vector', { absolute: 'Absolute', relative: 'Relative', none: 'Off' }[t.motion], 'Motion Vector'), pick(x, 'Vector Duration', ahead(t.seconds), 'Vector Duration'), lamp('Traffic Grouping', t.grouping, () => { t.grouping = !t.grouping }), lamp('ADS-B Display', t.display, () => { t.display = !t.display }),
      { name: 'Traffic Status', value: s.receiving ? 'Operate' : 'Standby', act: () => { s.receiving = !s.receiving } }, { name: 'Traffic Test', act: s.flight.grounded || !s.receiving ? () => { u.tested.traffic = s.time; u.sheets = []; u.page = 'Traffic' } : null },
    ] }
  },
  'Altitude Filter': ({ u }) => choice(u, 'Altitude Filter', FILTERS, u.traffic.filter, (v) => { u.traffic.filter = v }),
  'Motion Vector': ({ u }) => choice(u, 'Motion Vector', ['absolute', 'relative', 'none'] as const, u.traffic.motion, (v) => { u.traffic.motion = v }, (v) => ({ absolute: 'Absolute', relative: 'Relative', none: 'Off' })[v]),
  'Vector Duration': ({ u }) => choice<number>(u, 'Vector Duration', [30, 60, 120, 300], u.traffic.seconds, (v) => { u.traffic.seconds = v }, ahead),

  // ---- the radar altimeter and the six fields ----
  'Rad Alt Options': ({ s, u }) => ({ title: 'Rad Alt Opts', items: [lamp('RA Mute', u.decision.muted, () => { u.decision.muted = !u.decision.muted }), { name: 'Test', act: s.flight.grounded ? () => { u.tested.radar = s.time; u.sheets = [] } : null }] }),
  'Decision Height': ({ u }) => ({ title: `DH (${u.units.altitude === 'feet' ? 'ft' : 'm'})`, pad: { kind: 'figures', most: 4, now: altitude(u.decision.height, u.units).text, enter: (text) => { const v = Number(text) * (u.units.altitude === 'feet' ? FOOT : 1); if (v > 2500 * FOOT) return false; u.decision.height = v; return true } } }),
  Box: (x, of) => { const k = Number(of); return { ...choice(x.u, `Field ${k + 1}`, DATA, x.u.boxes[k] as (typeof DATA)[number], (v) => { x.u.boxes[k] = v }), items: DATA.map((name): Item => ({ name, value: datum(x, name), chosen: x.u.boxes[k] === name, act: () => { x.u.boxes[k] = name; back(x.u) } })) } },
}
export function options(x: At, name: string): Menu | null {
  const [head, ...of] = name.split(':')
  return MENUS[head]?.(x, of.join(':')) ?? null
}
