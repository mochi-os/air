// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The weather pages (5-3 to 5-52): FIS-B, SiriusXM, Connext and the Stormscope. Air sends
// none of them any weather, so each opens on its own map with its products to choose from,
// and says of every one that there is no data.

import { geodesic } from '../../earth'
import { box, type Context, craft, D, FOOT, INK, line, MILE, shape, within, write } from '../paint'
import { home, scale } from '../chart'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { disc, picture } from './icons'
import { pick } from './finder'
import { choose, item, list, PAGE, quit, setting, type Sheet, slide, toggle } from './frame'
import { type Area, chart, hand } from './mapping'
import { amount, keyed } from './measures'
import { ask, type Desk, type Page, type Source } from './state'

interface Product { name: string; short?: string; forms?: string[] } // one with no forms is on or off
interface Feed { title: string; sign: string; label: string; products: Product[]; levels: number[] } // levels: ft
const steps = (from: number, to: number, by: number): number[] => Array.from({ length: Math.floor((to - from) / by) + 1 }, (_, i) => from + i * by)
export const FEEDS: Record<Exclude<Source, 'storm'>, Feed> = {
  broadcast: { title: 'FIS-B Weather', sign: 'antenna', label: 'FIS-B', levels: steps(2000, 24000, 2000), products: [
    { name: 'NEXRAD', forms: ['Off', 'CONUS', 'Regional', 'Combined'] }, { name: 'Cloud Tops' }, { name: 'Icing' }, { name: 'Turbulence' }, { name: 'Wind/Temp Aloft', short: 'Winds Aloft' }, { name: 'Lightning' }, { name: 'METAR' }, { name: 'PIREP' }, { name: 'SIGMET' }, { name: 'Center WX Advisory', short: 'CWA' }, { name: 'G-AIRMET', forms: ['Off', 'Current (Auto)', 'All Forecasts'] },
  ] },
  satellite: { title: 'SiriusXM Weather', sign: 'satellite', label: 'SiriusXM', levels: steps(0, 42000, 3000), products: [
    { name: 'NEXRAD' }, { name: 'Echo Tops' }, { name: 'Cloud Tops' }, { name: 'Icing' }, { name: 'Turbulence' }, { name: 'Winds Aloft' }, { name: 'City Forecast' }, { name: 'Surface Analysis' }, { name: 'Lightning' }, { name: 'METAR' }, { name: 'Cell Movement' }, { name: 'AIREP PIREP' }, { name: 'County Warnings' }, { name: 'SIGMET AIRMET' }, { name: 'Freezing Level' }, { name: 'Cyclone' }, { name: 'Forecast Period', forms: ['Current', '12 Hour', '24 Hour', '36 Hour', '48 Hour'] },
  ] },
  connext: { title: 'Connext Weather', sign: 'link', label: 'Connext', levels: steps(0, 45000, 3000), products: [{ name: 'PRECIP' }, { name: 'IR Satellite' }, { name: 'Winds Aloft' }, { name: 'Lightning' }, { name: 'METAR' }, { name: 'PIREP' }, { name: 'SIGMET AIRMET' }] },
}
const FILTERS = ['Freezing Level', 'Icing', 'IFR', 'LL Wind Shear', 'Mountain Obscuration', 'Surface Winds', 'Turbulence']
const REPORTS = ['CWA', 'METAR', 'NOTAM', 'PIREP', 'SIGMET', 'TAF', 'Winds/Temps Aloft', 'Unavailable Products']
const LEVELLED = ['Icing', 'Turbulence', 'Winds Aloft', 'Wind/Temp Aloft']
const WAYS = { north: 'North Up', track: 'Track Up', heading: 'Heading Up' } as const

// weather is the page of the source it was opened for.
export function weather(d: Desk, p: Page): Sheet {
  const source = p.about.source ?? 'broadcast'
  if (source === 'storm') return storm(d, p)
  const { u, s } = d, from = source as Exclude<Source, 'storm'>, feed = FEEDS[from], o = u.outlook[from], m = u.charts[from], area: Area = { x: PAGE.x, y: 0, w: PAGE.w, h: PAGE.h }, panned = m.middle !== null
  if (p.tab) return SHEETS[p.tab as keyof typeof SHEETS](d, p, from)
  const on = (q: Product): boolean => !!o.shown[q.name] && o.shown[q.name] !== 'Off' && q.name !== 'Forecast Period'
  const active = o.enabled ? [{ name: 'TFR' }, ...feed.products.filter(on)] : [], levelled = feed.products.some((q) => LEVELLED.includes(q.name) && on(q)), left = (name: string) => (): void => { p.tab = name; p.ask = '' }
  const chosen = p.ask.startsWith('form ') ? feed.products.find((q) => q.name === p.ask.slice(5)) : null
  const over = ((): Layout | null => {
    if (chosen) return choose(d, `Select ${chosen.name}`, chosen.forms!.map((f) => [f, f] as const), o.shown[chosen.name] ?? chosen.forms![0], (f) => { o.shown[chosen.name] = f })
    if (p.ask === 'way') return choose(d, 'Select Orientation', (['north', 'track', 'heading'] as const).map((k) => [WAYS[k], k] as const), m.up, (k) => { m.up = k })
    if (p.ask === 'filters') return slide(d, 'G-AIRMET Filters', [{ columns: 4, high: 84, items: FILTERS.map((f) => { const name = `Filter ${f}`; return item(f, () => { o.shown[name] = o.shown[name] === 'Off' ? 'On' : 'Off' }, { lamp: o.shown[name] !== 'Off', size: 21 }) }) }])
    if (p.ask !== 'menu') return null
    return slide(d, `${feed.title} Menu`, [
      { columns: 4, high: 68, items: feed.products.map((q) => (q.forms ? item(q.name, () => ask(d, `form ${q.name}`), { value: o.shown[q.name] ?? q.forms[0], size: 19, large: 21 }) : item(q.name, () => { if (on(q)) delete o.shown[q.name]; else o.shown[q.name] = 'On' }, { lamp: on(q), size: 21 }))) },
      { columns: 4, high: 68, items: [
        ...(from === 'broadcast' ? [item('G-AIRMET Filters', (o.shown['G-AIRMET'] ?? 'Off') === 'Off' ? null : () => ask(d, 'filters'), { size: 21 })] : []), item('Orientation', () => ask(d, 'way'), { value: WAYS[m.up], size: 19, large: 22 }),
        ...(from === 'connext' ? [item('Connext Settings', left('settings'), { size: 21 })] : []), ...(from === 'broadcast' ? [item('Datalink Status', left('status'), { size: 21 })] : []), item('Legend', left('legend'), { size: 21 }),
      ] },
    ])
  })()
  const beside: Widget[] = [zone(PAGE.x + PAGE.w - 170, 4, 166, 36 + active.length * 40, { name: 'products', paint: (c) => {
    box(c, 0, 0, 166, 36 + active.length * 40, 5, 'rgba(6,8,12,0.88)', INK.edge, 1)
    write(c, feed.label, 83, 18, 20, INK.white, 'center')
    active.forEach((q, i) => { const name = 'short' in q && q.short ? q.short : q.name; write(c, name, 8, 46 + i * 40, 17, INK.grey); write(c, 'No Data', 20, 64 + i * 40, 16, INK.grey) })
  } })]
  if (levelled) {
    const x = PAGE.x + 250, y = PAGE.h - 92, by = (way: number) => (): void => { o.level = Math.max(0, Math.min(feed.levels.length - 1, o.level + way)) }
    beside.push(panel(x, y - 4, 214, 94, { tint: INK.panel, name: 'level' }), words(x + 107, y + 10, `${units.joined(units.altitude(feed.levels[o.level] * FOOT, u.settings.units))}`, 20, { align: 'center', ink: INK.cyan }), key(x + 4, y + 24, 101, 62, '', o.level ? by(-1) : null, { sign: 'down', name: 'level down' }), key(x + 109, y + 24, 101, 62, '', o.level < feed.levels.length - 1 ? by(1) : null, { sign: 'up', name: 'level up' }))
  }
  if (from === 'broadcast') { const forms = feed.products[0].forms!, now = o.shown.NEXRAD ?? 'Off'; beside.push(key(PAGE.x + 6, PAGE.h - 88, 130, 82, 'NEXRAD', () => { o.shown.NEXRAD = forms[(forms.indexOf(now) + 1) % forms.length] }, { value: now, size: 20, large: 22, name: 'radar' })) } // 5-14
  const far = panned && m.pointer ? geodesic(s.flight.place, m.pointer) : null
  if (far) beside.push(zone(PAGE.x + 250, PAGE.h - (levelled ? 144 : 48), 260, 44, { name: 'banner', paint: (c) => { box(c, 0, 0, 260, 44, 5, 'rgba(4,6,10,0.92)', INK.edge, 1); write(c, units.joined(units.angle(far.bearing, s.variation, u.settings.units)), 70, 22, 24, INK.white, 'center'); write(c, units.joined(units.distance(far.distance, u.settings.units)), 180, 22, 24, INK.white, 'center') } }))
  return {
    ground: 'black', menu: () => ask(d, 'menu'), over, zoom: (way) => scale(m, s, way), back: panned ? () => home(m) : undefined, widgets: [hand(d, m, from, area), title(feed.title, feed.sign), ...beside],
    picture: (c) => void chart(c, d, { ...m, vector: 0, shown: { ...m.shown, terrain: true, obstacles: false, lines: false, airspaces: false, airways: false, traffic: false, ndb: false, fix: false } }, { ...area, key: from, ring: 200, middle: { x: PAGE.w / 2, y: 240 }, bands: [], compass: 'off', north: { x: 50, y: 76 }, size: 19 }),
  }
}
const title = (name: string, sign: string): Widget => zone(PAGE.x + 4, 4, 228, 34, { name: 'title', paint: (c) => { box(c, 0, 0, 228, 34, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); picture(c, sign, 20, 17, 25); write(c, name, 42, 17, 21, INK.white) } })

// ---- what else a source has ----

type Extra = (d: Desk, p: Page, from: Exclude<Source, 'storm'>) => Sheet
const X = PAGE.x + 8, WIDTH = PAGE.w - 16
const back = (p: Page, to = '') => (): void => { p.tab = to; p.ask = '' }
const none = (y: number, text = 'No Data'): Widget => words(PAGE.x + PAGE.w / 2, y, text, 25, { align: 'center', ink: INK.grey })
// The colours and signs of the products, as the legend has them (5-11).
const RADAR = [['≥ 55', '#ff0000'], ['≥ 50', '#ff6a00'], ['≥ 45', '#ffa800'], ['≥ 40', '#ffd800'], ['≥ 30', '#ffff00'], ['≥ 20', '#009a00'], ['≥ 5', '#00d400']] as const
const FLAGS = [['VFR', '#00d8ff'], ['Marginal VFR', '#00d000'], ['IFR', '#ffff00'], ['Low IFR', '#ff2020'], ['Unknown', '#9aa2aa']] as const
const GRADES = [['Light', '#7fd0ff'], ['Moderate', '#ffff00'], ['Severe', '#ff8000'], ['Extreme', '#ff0000']] as const
const flag = (c: Context, x: number, y: number, ink: string): void => shape(c, [[x - 10, y - 11], [x + 10, y - 11], [x, y + 11]], ink)
const spark = (c: Context, x: number, y: number, r: number): void => shape(c, [[x + r * 0.3, y - r], [x - r * 0.7, y + r * 0.2], [x - r * 0.05, y + r * 0.2], [x - r * 0.35, y + r], [x + r * 0.7, y - r * 0.25], [x + r * 0.05, y - r * 0.25]], INK.yellow, INK.black, 1)
const legend: Extra = (d, p, from) => {
  const feed = FEEDS[from], o = d.u.outlook[from], w = WIDTH - 12, rows: Widget[] = []
  let y = 0
  const part = (name: string, all: readonly (readonly [string, (c: Context, x: number, y: number) => void])[]): void => {
    rows.push(words(w / 2, y + 20, name, 23, { align: 'center', ink: INK.key }))
    y += 40
    all.forEach(([text, paint]) => { rows.push(zone(w / 2 - 200, y, 400, 32, { name: `${name} ${text}`, paint: (c) => { write(c, text, 20, 16, 22, INK.white); paint(c, 340, 16) } })); y += 33 })
    y += 14
  }
  const block = (ink: string) => (c: Context, x: number, y: number): void => { c.fillStyle = ink; c.fillRect(x - 24, y - 16, 48, 33) }
  part('TFR', [['TFR', (c, x, y) => line(c, [[x - 24, y], [x + 24, y]], '#ffb000', 4)], ['Localized TFR', (c, x, y) => box(c, x - 9, y - 9, 18, 18, 0, null, '#ffb000', 3)]])
  for (const q of feed.products) {
    if (!o.shown[q.name] || o.shown[q.name] === 'Off') continue
    if (q.name === 'NEXRAD' || q.name === 'PRECIP') part(`${q.name}  DBZ`, [...RADAR.map(([text, ink]) => [text, block(ink)] as const), ['No Coverage', block('#6a4a68')]])
    else if (q.name === 'METAR') part('METAR', FLAGS.map(([text, ink]) => [text, (c, x, y) => flag(c, x, y, ink)]))
    else if (q.name === 'Lightning') part('Lightning', [['Strike', (c, x, y) => spark(c, x, y, 14)]])
    else if (q.name === 'Icing') part('Icing', [['Trace', block('#b9e4ff')], ['Light', block('#5fb0ff')], ['Moderate', block('#1f5fe0')], ['Heavy', block('#0a2a90')], ['SLD Threat', block('#ff5fc0')]])
    else if (q.name === 'Turbulence') part('Turbulence', GRADES.map(([text, ink]) => [text, block(ink)]))
    else if (q.name.includes('PIREP')) part('PIREP', [['Routine', (c, x, y) => disc(c, x, y, 9, null, '#00d8ff', 3)], ['Urgent', (c, x, y) => disc(c, x, y, 9, null, '#ffb000', 3)]])
    else if (q.name !== 'Forecast Period') part(q.name, [['Area or value', (c, x, y) => line(c, [[x - 24, y], [x + 24, y]], '#ff8a3a', 4)]])
  }
  return { title: `${feed.title} – Legend`, sign: feed.sign, back: back(p), widgets: [panel(X, 48, WIDTH, 432, { tint: INK.black, name: 'well' })], lists: [list(d, 'legend', X + 6, 54, w, 420, rows, y)] }
}
// status is what has come in of each FIS-B product, and the key that shuts them off (5-40).
const status: Extra = (d, p, from) => {
  const o = d.u.outlook[from], w = WIDTH - 200, all = ['NEXRAD CONUS', 'NEXRAD Regional', 'Cloud Tops', 'Icing', 'Turbulence', 'Winds/Temps Aloft', 'Lightning', 'METAR', 'TAF', 'PIREP', 'SIGMET', 'CWA', 'G-AIRMET', 'NOTAM-TFR']
  return {
    title: 'FIS-B Product Status', sign: 'antenna', back: back(p), menu: () => ask(d, 'menu'), over: p.ask === 'menu' ? slide(d, 'Datalink Weather Menu', [{ columns: 2, high: 92, items: [item('Raw Text Reports', () => { p.tab = 'reports'; p.ask = '' }), item('Radio Stations', () => { p.tab = 'stations'; p.ask = '' })] }]) : null,
    widgets: [panel(X, 50, w, 430, { tint: INK.black, name: 'well' }), toggle(X + w + 8, 50, 192, 110, 'Enabled', o.enabled, () => { o.enabled = !o.enabled }, { size: 25 })],
    lists: [list(d, 'status', X + 6, 56, w - 12, 418, all.map((name, i) => zone(4, i * 44, w - 30, 44, { name, paint: (c) => { write(c, name, 12, 22, 22, INK.white); write(c, o.enabled ? 'Awaiting Data' : 'Unavailable', w - 50, 22, 21, INK.grey, 'right'); line(c, [[0, 43], [w - 30, 43]], INK.dim, 1) } })))],
  }
}
const reports: Extra = (d, p) => {
  const one = REPORTS.find((name) => name === p.ask)
  if (one) return { title: `Raw Text – ${one}`, sign: 'antenna', back: quit(d), widgets: [panel(X, 50, WIDTH, 430, { tint: INK.black, name: 'well' }), none(260, one === 'Unavailable Products' ? 'No Unavailable Products' : 'No Reports Available')] }
  return { title: 'Raw Text Reports', sign: 'antenna', back: back(p, 'status'), widgets: REPORTS.map((name, i) => key(X + 80 + (i % 2) * 325, 66 + Math.floor(i / 2) * 102, 315, 92, name, () => ask(d, name), { size: 25 })) }
}
const stations: Extra = (d, p) => {
  void d
  return { title: 'FIS-B Reception Status', sign: 'antenna', back: back(p, 'status'), widgets: [words(PAGE.x + PAGE.w / 2, 62, 'Current Report List', 22, { align: 'center' }), panel(X + 200, 80, WIDTH - 400, 150, { tint: INK.black, name: 'list' }), ...['NOTAM-TFR:', 'G-AIRMET:', 'SIGMET:', 'CWA:'].flatMap((name, i) => [words(X + 220, 100 + i * 35, name, 21, { ink: INK.label }), words(X + WIDTH - 220, 100 + i * 35, '0 of 0', 22, { align: 'right' })]), words(PAGE.x + PAGE.w / 2, 252, 'Radio Station Info', 22, { align: 'center' }), panel(X, 270, WIDTH, 210, { tint: INK.black, name: 'well' }), none(374, 'No Radio Stations Received')] }
}
// settings is Connext's own: what its requests would be for. It has no satellite telephone to send them by.
const settings: Extra = (d, p) => {
  const o = d.u.outlook.connext.region, third = (WIDTH - 20) / 3, at = (i: number, row: number): [number, number, number, number] => [X + i * (third + 10), 60 + row * 106, third, 96]
  if (p.ask === 'spot') return pick(d, { leave: quit(d), done: (q) => { o.spot = q; p.ask = '' } })
  if (p.ask === 'far') return amount(d, 'distance', { title: 'Distance', most: 3, least: 10 * MILE, top: 500 * MILE, shut: quit(d), done: (v) => { o.far = v } })
  if (p.ask === 'wide') return amount(d, 'distance', { title: 'COV Diameter', most: 3, least: 10 * MILE, top: 500 * MILE, shut: quit(d), done: (v) => { o.wide = v } })
  const page = p.ask === 'region'
  if (page) return { title: 'Connext – Coverage Region', sign: 'link', back: quit(d), widgets: [
    toggle(...at(0, 0), 'Present Position', o.place, () => { o.place = !o.place }), toggle(...at(1, 0), 'Destination', o.end, () => { o.end = !o.end }), toggle(...at(2, 0), 'Flight Plan', o.route, () => { o.route = !o.route }),
    setting(...at(0, 1), 'Distance', units.distance(o.far || null, d.u.settings.units), () => ask(d, 'far', keyed(d, 'distance', o.far))), setting(...at(1, 1), 'Waypoint', o.spot?.name ?? '______', () => ask(d, 'spot')), setting(...at(2, 1), 'COV Diameter', units.distance(o.wide, d.u.settings.units), () => ask(d, 'wide', keyed(d, 'distance', o.wide))),
  ] }
  return { title: 'Connext Settings', sign: 'link', back: back(p), widgets: [
    key(...at(0, 0), 'Coverage Region', () => ask(d, 'region'), { size: 24 }), key(...at(1, 0), 'Request Data', null, { size: 24 }), setting(...at(2, 0), 'Auto Request', 'Off', null), key(...at(0, 1), 'Connext Registration', null, { size: 23 }),
    panel(X, 290, WIDTH, 190, { tint: INK.black, name: 'state' }), words(PAGE.x + PAGE.w / 2, 316, 'Datalink Status', 22, { align: 'center', ink: INK.key }), words(X + 30, 366, 'Transceiver:', 22, { ink: INK.label }), words(X + 214, 366, 'GSR 56 Not Connected', 24), words(X + 30, 416, 'Signal Strength:', 22, { ink: INK.label }), words(X + 214, 416, '____', 24),
  ] }
}
const SHEETS = { legend, status, reports, stations, settings }

// ---- the Stormscope ----

const FAR = [25, 50, 100, 200].map((n) => n * MILE)
function storm(d: Desk, p: Page): Sheet {
  const { u, s } = d, m = u.charts.storm, o = u.outlook.storm, arc = !!u.arcs.storm, cell = o.shown.Mode === 'Cell', x0 = PAGE.w / 2, y0 = arc ? 420 : 240, ring = arc ? 380 : 212, next = (way: number): void => { const i = FAR.findIndex((r) => r >= m.range * 0.999); m.range = FAR[Math.max(0, Math.min(FAR.length - 1, (i < 0 ? FAR.length - 1 : i) + way))] }
  return {
    ground: 'black', menu: () => ask(d, 'menu'), zoom: next,
    over: p.ask === 'menu' ? slide(d, 'Stormscope Menu', [{ name: 'View', columns: 2, high: 76, items: [item('360°', () => { u.arcs.storm = false }, { chosen: !arc }), item('Arc', () => { u.arcs.storm = true }, { chosen: arc })] }, { name: 'Mode', columns: 2, high: 76, items: [item('Cell', () => { o.shown.Mode = 'Cell' }, { chosen: cell }), item('Strike', () => { o.shown.Mode = 'Strike' }, { chosen: !cell })] }]) : null,
    picture: (c) => {
      c.save(); c.translate(PAGE.x, 0)
      within(c, 0, 0, PAGE.w, PAGE.h, () => {
        for (const share of [1, 0.5]) {
          c.beginPath(); c.arc(x0, y0, ring * share, arc ? -150 * D : 0, arc ? -30 * D : 7); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke()
          const f = units.distance(m.range * share, u.settings.units), a = (arc ? -52 : -45) * D, x = x0 + ring * share * Math.sin(a), y = y0 - ring * share * Math.cos(a)
          box(c, x - 40, y - 13, 80, 26, 3, INK.black, INK.white, 1.2); write(c, `${Math.round(Number(f.text) * 10) / 10}${f.unit}`, x, y, 19, INK.white, 'center')
        }
        for (let k = arc ? -2 : 0; k < (arc ? 3 : 12); k++) { const a = k * 30 * D; line(c, [[x0 + ring * Math.sin(a), y0 - ring * Math.cos(a)], [x0 + (ring - 12) * Math.sin(a), y0 - (ring - 12) * Math.cos(a)]], INK.white, 2) }
        c.translate(x0, y0); craft(c, 34, s.profile.rotor)
      })
      c.restore()
    },
    widgets: [
      title('Stormscope', 'storm'), zone(PAGE.x + 4, 42, 100, 30, { name: 'way', paint: (c) => { box(c, 0, 0, 100, 30, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'HDG UP', 50, 15, 19, INK.white, 'center') } }),
      zone(PAGE.x + PAGE.w - 170, 4, 166, 104, { name: 'rate', paint: (c) => { box(c, 0, 0, 166, 104, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, cell ? 'CELL' : 'STRIKE', 83, 20, 22, INK.white, 'center'); write(c, 'Strike Rate', 83, 50, 18, INK.label, 'center'); write(c, '___', 83, 80, 24, INK.white, 'center') } }),
      key(PAGE.x + PAGE.w - 170, PAGE.h - 92, 166, 86, 'Clear Strikes', null, { size: 23 }), words(PAGE.x + PAGE.w / 2, 110, 'No Data', 26, { align: 'center', ink: INK.grey }),
    ],
  }
}
