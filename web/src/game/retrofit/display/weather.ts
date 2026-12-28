// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The weather pages: the three datalink services, the Stormscope and the radar, with
// their menus, their legends and the state of their receivers. No service sends anything
// here and neither sensor is fitted, so each page says what the real one says without data.
// (190-01717-10 Rev U, section 6.)

import { drag, found, home, panned, point, scale, tag, told } from '../chart'
import { apart } from '../../garmin/database'
import { bearing, box, type Context, D, decimals, FOOT, INK, line, MILE, put, shape, width, write } from '../paint'
import { airports, magnetic, type Suite } from '../suite'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import { altitude, distance, UNITS } from '../units'
import { foot, ground, list, pane } from './frame'
import { ringed } from './map'
import { plot } from './legs'
import { back, open, page, type Room, type Service, shut, type Sky, type Unit, view, visit } from './state'
import { type Choices, type Entries, FOOTER, menu, type Menus, opens, setting, STRIP, toggle } from './windows'

// ---- what each service has ----

type Row = [words: string, colour: string, mark?: 'line' | 'cross' | 'flag' | 'square' | 'barb' | 'ring']
interface Product { name: string; options?: string[]; filters?: string[]; levels?: number[]; stamp?: string; legend: Row[] }
const every = (from: number, to: number, by: number): number[] => Array.from({ length: Math.round((to - from) / by) + 1 }, (_, k) => from + k * by)
const RAIN: Row[] = [['≥ 55 DBZ', '#c80000'], ['≥ 45', '#ff3000'], ['≥ 40', '#ff9000'], ['≥ 30', '#ffe600'], ['≥ 20', '#00a000'], ['≥ 5', '#00e000']], TOPS: Row[] = [['70000 FT', '#f4f4f4'], ['45000 FT', '#b4b4b4'], ['25000 FT', '#808080'], ['5000 FT', '#4a4a4a']]
const FLAGS: Row[] = [['VFR', '#6fd3f0', 'flag'], ['MVFR', '#00e000', 'flag'], ['IFR', '#ffe600', 'flag'], ['LIFR', '#ff30ff', 'flag'], ['Unknown', '#9a9fa5', 'flag']]
const ADVICE: Row[] = [['Icing', '#00b8b8', 'line'], ['Turbulence', '#ffa630', 'line'], ['IFR', '#b400c8', 'line'], ['MTN OBSCR', '#d8006c', 'line'], ['Surface Winds', '#00e000', 'line']], GRAPHICAL: Row[] = [['Freezing Level', '#6464ff', 'line'], ['Icing', '#00b8b8', 'line'], ['IFR', '#b400c8', 'line'], ['LL Wind Shear', '#c07050', 'line'], ['MTN OBSCR', '#d8006c', 'line'], ['Surface Winds', '#00e000', 'line'], ['Turbulence', '#ffa630', 'line']]
const FROST: Row[] = [['SLD Threat', '#ff50a0'], ['Heavy', '#045068'], ['Moderate', '#1c6c9c'], ['Light', '#50a0b0'], ['Trace', '#98e8c0']], ROUGH: Row[] = [['Light', '#d8ff00'], ['Moderate', '#ffb000'], ['Severe', '#ff6000'], ['Extreme', '#e00000']], BARBS: Row[] = [['0 KT', INK.white, 'ring'], ['5 KT', INK.white, 'barb'], ['10 KT', INK.white, 'barb'], ['50 KT', INK.white, 'barb']]
const STRIKE: Row[] = [['Strike', INK.yellow, 'cross']], PILOTS: Row[] = [['Urgent', '#ffb000', 'square'], ['Routine', '#2070ff', 'square']], LIMITS: Row[] = [['TFR', INK.yellow, 'line'], ['Localized TFR', INK.yellow, 'square']], SIGNIFICANT: Row[] = [['SIGMET', '#ffe600', 'line']]
const PRODUCTS: Record<Service, Product[]> = {
  broadcast: [
    { name: 'NEXRAD', options: ['CONUS', 'Regional', 'Combined'], legend: RAIN }, { name: 'Cloud Tops', legend: TOPS }, { name: 'Lightning', legend: STRIKE }, { name: 'Icing', levels: every(2000, 24000, 2000), legend: FROST }, { name: 'Turbulence', levels: every(2000, 24000, 2000), legend: ROUGH },
    { name: 'Winds/Temps Aloft', stamp: 'Wind', levels: [1000, 1500, 2000, 3000, 6000, 9000, 12000, 15000, 18000, 24000, 30000, 34000, 39000, 45000, 53000], legend: BARBS }, { name: 'METAR', legend: FLAGS }, { name: 'PIREP', legend: PILOTS }, { name: 'SIGMET', legend: SIGNIFICANT }, { name: 'Center Weather Advisory', stamp: 'CWA', legend: [['CWA', '#ff9000', 'line']] },
    { name: 'G-AIRMET', options: ['Current (Auto)', 'All Forecasts'], filters: GRAPHICAL.map(([n]) => n), legend: GRAPHICAL }, { name: 'TFR', legend: LIMITS },
  ],
  sirius: [
    { name: 'NEXRAD', options: ['Composite (CONUS)', 'Base (Canada)', 'Base'], legend: RAIN }, { name: 'Lightning', legend: STRIKE }, { name: 'Echo Tops', legend: TOPS }, { name: 'Cloud Tops', legend: TOPS }, { name: 'METAR', legend: FLAGS }, { name: 'Cell Movement', legend: [['Cell', '#ffa630', 'square']] }, { name: 'AIRMET', filters: ADVICE.map(([n]) => n), legend: ADVICE }, { name: 'SIGMET', legend: SIGNIFICANT },
    { name: 'County Warnings', stamp: 'County', filters: ['Severe T-Storm', 'Tornado', 'Flooding'], legend: [['Severe T-Storm', '#ffe600', 'line'], ['Tornado', '#ff3000', 'line'], ['Flooding', '#00e000', 'line']] }, { name: 'Cyclone', legend: [['Track', INK.white, 'line']] }, { name: 'AIREP', legend: [['All AIREPs', '#00c000', 'square']] }, { name: 'PIREP', legend: PILOTS },
    { name: 'Surface Analysis', stamp: 'Surface', options: ['Current', '12 Hour', '24 Hour', '36 Hour', '48 Hour'], legend: [['Cold Front', '#3070ff', 'line'], ['Warm Front', '#ff3000', 'line'], ['Occluded', '#b400c8', 'line'], ['Isobar', '#9a9fa5', 'line']] }, { name: 'City Forecast', stamp: 'City', legend: [] }, { name: 'Winds Aloft', stamp: 'Wind', levels: every(0, 42000, 3000), legend: BARBS },
    { name: 'Icing', levels: [1000, 3000, 6000, ...every(9000, 30000, 3000)], legend: FROST }, { name: 'Turbulence', levels: every(21000, 45000, 3000), legend: ROUGH }, { name: 'Freezing Levels', stamp: 'Freezing', legend: [['2000 FT', '#60ff60', 'line'], ['8000 FT', '#6464ff', 'line'], ['14000 FT', '#ffa630', 'line'], ['20000 FT', '#ff30a0', 'line']] }, { name: 'TFR', legend: LIMITS },
  ],
  connext: [
    { name: 'PRECIP', legend: RAIN }, { name: 'Lightning', legend: STRIKE }, { name: 'IR Satellite', legend: TOPS }, { name: 'METAR', legend: FLAGS }, { name: 'AIRMET', filters: ADVICE.map(([n]) => n), legend: ADVICE }, { name: 'SIGMET', legend: SIGNIFICANT }, { name: 'PIREP', legend: PILOTS }, { name: 'Winds/Temps Aloft', stamp: 'Wind', levels: every(0, 45000, 3000), legend: BARBS }, { name: 'TFR', legend: LIMITS },
  ],
}
const TITLE: Record<Service, string> = { broadcast: 'FIS-B', sirius: 'SiriusXM', connext: 'Connext' }
const service = (u: Unit): Service => { const own = page(u).split('/')[1]; return own === 'sirius' || own === 'connext' ? own : 'broadcast' }
const sky = (u: Unit): Sky => u.setup.weather[service(u)]
const on = (o: Sky): Record<string, string> => o.views[o.view].products
export const chosen = (u: Unit): Product[] => { const p = on(sky(u)); return PRODUCTS[service(u)].filter((x) => p[x.name]) }
const level = (u: Unit): Product | undefined => chosen(u).find((p) => p.levels)

// ---- the page ----

export function weather(r: Room): Layout { // where each source is chosen
  const { u } = r, w = r.wide / 2 - 15, all: [string, string, string][] = [['FIS-B Weather', 'weather', 'weather/broadcast'], ['SiriusXM Weather', 'weather', 'weather/sirius'], ['Connext Weather', 'weather', 'weather/connext'], ['Stormscope', 'weather', 'weather/scope'], ['Weather Radar', 'weather', 'weather/radar']]
  return { widgets: [ground(r, 'Weather', 'weather'), ...all.map(([name, mark, to], i) => key(10 + (i % 2) * (w + 10), 46 + Math.floor(i / 2) * 142, w, 132, name, () => visit(u, to), { sign: mark, size: 20 })), ...foot(r, null)] }
}
function legends(c: Context, rows: Row[], w: number): void {
  rows.forEach(([name, colour, mark], i) => {
    const y = 34 + i * 20, x = w - 34
    write(c, name, 8, y, 13, INK.white)
    if (mark === 'line') { c.setLineDash([6, 3]); line(c, [[x - 6, y], [x + 24, y]], colour, 3); c.setLineDash([]) }
    else if (mark === 'cross') { line(c, [[x + 4, y], [x + 16, y]], colour, 3); line(c, [[x + 10, y - 6], [x + 10, y + 6]], colour, 3) }
    else if (mark === 'flag') shape(c, [[x + 2, y - 7], [x + 20, y - 7], [x + 20, y - 4], [x + 10, y - 4], [x + 6, y + 7]], colour)
    else if (mark === 'square') box(c, x + 5, y - 5, 10, 10, 0, colour, INK.white, 1)
    else if (mark === 'ring' || mark === 'barb') { c.beginPath(); c.arc(x, y, 3.5, 0, 7); c.fillStyle = colour; c.fill(); if (mark === 'barb') { line(c, [[x, y], [x + 24, y]], colour, 2); if (name.startsWith('50')) shape(c, [[x + 24, y], [x + 24, y - 8], [x + 17, y]], colour); else line(c, [[x + (name.startsWith('5') ? 19 : 24), y], [x + (name.startsWith('5') ? 21 : 28), y - (name.startsWith('5') ? 5 : 9)]], colour, 2) } }
    else box(c, x - 6, y - 9, 30, 18, 0, colour)
  })
}
export function datalink(r: Room): Layout {
  const { u, s, w, k } = r, own = service(u), o = sky(u), m = o.chart, base = view(u), name = `weather ${own} ${r.wide}`, ring = ringed(r.wide), room = u.setup.units, all = chosen(u), high = level(u), foot_ = FOOTER - 6
  const shown = { ...m, above: base.chart.above, shown: { ...base.chart.shown, terrain: false, obstacles: false, lines: false, airspaces: false, airways: false, traffic: false, vector: false, fuel: false, intercept: false }, reach: base.chart.reach, extended: base.chart.extended }
  const rows: [string, string, string][] = all.map((p) => [p.stamp ?? p.name, 'No Data', '#a8adb3']), tall = 26 + rows.length * 34
  const out: Widget[] = [zone(0, 0, r.wide, STRIP, { name: 'weather map', move: (x, y) => drag(m, k.sights[name], x, y), tap: (x, y) => point(m, k.sights[name], x, y), paint: (c) => {
    plot(c, k, s, w, shown, { key: name, x: 0, y: 0, w: r.wide, h: STRIP, ring: ring.r, middle: { x: ring.x, y: ring.y }, size: 16, units: room }, s.time)
    box(c, r.wide - 116, 3, 113, tall, 4, 'rgba(6,8,10,0.92)', '#59616a', 1)
    write(c, TITLE[own], r.wide - 60, 16, 16, INK.white, 'center')
    rows.forEach(([a, b, ink], i) => { const y = 38 + i * 34; line(c, [[r.wide - 112, y - 9], [r.wide - 7, y - 9]], '#59616a', 1); write(c, a, r.wide - 111, y, 14, ink); write(c, b, r.wide - 10, y + 15, 14, ink, 'right') })
    if (own === 'sirius') { box(c, r.wide / 2 - 105, ring.y + 40, 210, 34, 4, 'rgba(0,0,0,0.85)', INK.yellow, 1.2); write(c, 'Activation Required', r.wide / 2, ring.y + 58, 20, INK.yellow, 'center') }
    const t = told(s, w, m)
    if (t) { // the pointer's bearing and distance, and what is reported there (6-6)
      const thing = found(m, k.sights[name]).find((i) => i.kind === 'airport' || i.kind === 'heliport'), text = thing && all.some((p) => p.name === 'METAR') ? `${thing.name} METAR: No Data` : ''
      box(c, 0, foot_ - 26, text ? 380 : 190, 26, [0, 5, 0, 0], 'rgba(0,0,0,0.88)', '#59616a', 1)
      line(c, [[7, foot_ - 13], [23, foot_ - 13]], INK.white, 1.6); line(c, [[15, foot_ - 21], [15, foot_ - 5]], INK.white, 1.6)
      write(c, `${bearing(t.bearing)}°`, 34, foot_ - 12, 17, INK.white); put(c, distance(t.distance, room), 178, foot_ - 12, 17, INK.white, 'right')
      if (text) write(c, text, 196, foot_ - 12, 16, INK.white)
    }
  } }), zone(0, 0, 90, 88, { name: 'north', press: () => { m.up = 'north' } })]
  const lists = []
  if (o.legend) {
    const y = 200, h = foot_ - 30 - y, parts: Widget[] = []
    let at = 2
    for (const p of all.length ? all : PRODUCTS[own]) { const tall_ = 46 + p.legend.length * 20; if (!p.legend.length) continue; parts.push(zone(0, at, 152, tall_ - 4, { paint: (c) => { box(c, 0, 0, 152, tall_ - 4, 5, '#07090c', '#59616a', 1); write(c, p.name.length > 18 ? (p.stamp ?? p.name) : p.name, 76, 14, 14, INK.label, 'center'); legends(c, p.legend, 152) } })); at += tall_ }
    out.push(zone(2, y, 172, h, { name: 'legend', press: () => undefined, paint: (c) => box(c, 0, 0, 172, h, 6, 'rgba(4,6,8,0.95)', '#a9b4be', 1.6) }), key(98, y + h - 72, 70, 66, 'Close', () => { o.legend = false }, { size: 17, name: 'Close Legend' }))
    lists.push(list(`legend ${own}`, 6, y + 6, 166, h - 82, at, parts))
  }
  if (all.some((p) => p.name === 'NEXRAD' || p.name === 'PRECIP')) out.push(key(r.wide - 76, foot_ - 76, 70, 70, own === 'connext' ? 'PRECIP' : 'NEXRAD', null, { sign: 'right', size: 14 })) // it plays the last pictures, once there are three (6-12)
  out.push(...foot(r, 'menu:weather', [], () => { if (panned(m) || m.pointer) home(m); else back(u) }))
  if (high) { // the height that icing, turbulence and winds are shown for (6-6)
    const x = r.wide - 170, set = high.levels!, at = Math.max(0, set.findIndex((n) => n >= Math.round(u.level / FOOT))), go = (n: number) => () => { u.level = set[Math.min(set.length - 1, Math.max(0, at + n))] * FOOT }
    out.push(zone(x, FOOTER, 164, 77, { paint: (c) => { box(c, 0, 0, 164, 77, 7, '#07090c', INK.edge, 1.4); put(c, set[at] === 0 ? { text: 'Surface', unit: '' } : altitude(set[at] * FOOT, room), 82, 14, 16, INK.cyan, 'center'); write(c, 'WX ALT', 82, 64, 15, INK.white, 'center') } }), key(x + 6, FOOTER + 24, 60, 32, '', go(-1), { sign: 'down', name: 'WX ALT down' }), key(x + 98, FOOTER + 24, 60, 32, '', go(1), { sign: 'up', name: 'WX ALT up' }))
  }
  return { widgets: out, lists }
}
export const ranged = (u: Unit, s: Suite, clicks: number): void => scale(sky(u).chart, s, clicks)

// ---- the Stormscope and the radar ----

export const STORMS = [25, 50, 100, 200].map((n) => n * MILE)
export const SWEEPS = [10, 20, 40, 60, 80, 100, 120, 160].map((n) => n * MILE)
const label = (c: Context, text: string, w = 134): void => { box(c, 2, 2, w, 28, 5, '#0b0d0f', '#59616a', 1.2); shape(c, [[17, 6], [9, 17], [15, 17], [11, 26], [22, 13], [16, 13]], INK.yellow); write(c, text, w / 2 + 12, 17, 16, INK.white, 'center') }
export function scope(r: Room): Layout {
  const { u } = r, o = u.setup.scope, x = r.wide / 2, y = o.arc ? 470 : 380, ring = o.arc ? Math.min(330, r.wide * 0.56) : Math.min(210, r.wide * 0.37)
  return { widgets: [zone(0, 0, r.wide, STRIP, { name: 'scope', paint: (c) => {
    c.fillStyle = '#000'; c.fillRect(0, 0, r.wide, STRIP)
    label(c, 'Stormscope®', 144)
    box(c, r.wide - 76, 2, 72, 26, 4, '#0b0d0f', '#59616a', 1); write(c, 'HDG UP', r.wide - 40, 16, 14, INK.white, 'center')
    for (const n of [1, 0.5]) { c.beginPath(); c.arc(x, y, ring * n, o.arc ? -150 * D : 0, o.arc ? -30 * D : 7); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke(); tag(c, o.range * n, x - ring * n * 0.72, y - ring * n * 0.7, 14, UNITS) }
    if (o.arc) for (const a of [-60, 60]) line(c, [[x, y], [x + ring * Math.sin(a * D), y - ring * Math.cos(a * D)]], INK.white, 1.6)
    shape(c, [[x, y - 12], [x + 7, y + 9], [x, y + 4], [x - 7, y + 9]], '#dfe3e6')
    write(c, 'Lightning Failed', x, y - ring * 0.62, 26, INK.yellow, 'center', 600)
    box(c, r.wide - 240, FOOTER - 32, 236, 26, 4, '#0b0d0f', '#59616a', 1); write(c, 'Mode:', r.wide - 234, FOOTER - 18, 15, INK.label); write(c, o.strikes ? 'Strike' : 'Cell', r.wide - 184, FOOTER - 18, 17, INK.white); write(c, 'Rate:', r.wide - 108, FOOTER - 18, 15, INK.label); write(c, '___', r.wide - 58, FOOTER - 18, 17, INK.white)
  } }), key(5, FOOTER - 76, 78, 70, 'Clear Strikes', null, { size: 16 }), ...foot(r, 'menu:scope')] }
}
export function radar(r: Room): Layout {
  const { u, s } = r, o = u.antenna, x = r.wide / 2, y = 430, ring = Math.min(300, r.wide * 0.52), each = (r.wide - 100) / 3, name = (n: string, value: string, i: number, row: number): Widget => setting(90 + i * (each + 3), 470 + row * 84, each - 1, 78, n, value, null, { size: 16, large: 18 })
  const side = o.bearing === 0 ? '0°' : `${o.bearing < 0 ? 'Left' : 'Right'} ${Math.abs(o.bearing)}°`
  return { widgets: [zone(0, 0, r.wide, STRIP, { name: 'radar', paint: (c) => {
    c.fillStyle = '#000'; c.fillRect(0, 0, r.wide, STRIP)
    label(c, 'Radar', 104)
    box(c, r.wide - 132, 2, 128, 72, 4, '#0b0d0f', '#59616a', 1)
    ;[['GCS:', 'INOP'], ['WATCH:', 'Off'], ['TURB:', 'Off']].forEach(([a, b], i) => { write(c, a, r.wide - 126, 17 + i * 22, 15, INK.white); write(c, b, r.wide - 10, 17 + i * 22, 15, i ? INK.white : INK.yellow, 'right') })
    for (const n of [0.25, 0.5, 0.75, 1]) for (let a = -60; a <= 60; a += 4) { c.beginPath(); c.arc(x + ring * n * Math.sin(a * D), y - ring * n * Math.cos(a * D), 1.4, 0, 7); c.fillStyle = INK.white; c.fill() }
    for (const a of [-60, 60]) line(c, [[x, y], [x + ring * Math.sin(a * D), y - ring * Math.cos(a * D)]], INK.white, 2.4)
    for (const n of [0.25, 0.5, 0.75, 1]) put(c, { text: String(Math.round((o.range * n) / MILE)), unit: 'NM' }, Math.min(r.wide - 40, x + ring * n * Math.sin(60 * D) + 8), y - ring * n * 0.5 + 12, 14, INK.white)
    c.beginPath(); c.arc(x, y, ring + 8, -150 * D, -30 * D); c.strokeStyle = INK.white; c.lineWidth = 1.4; c.stroke()
    const heading = magnetic(s, s.flight.heading)
    for (let n = 0; n < 36; n++) { const a = Math.atan2(Math.sin(n * 10 * D - heading), Math.cos(n * 10 * D - heading)); if (Math.abs(a) > 60 * D) continue; const long = n % 3 ? 5 : 9; line(c, [[x + (ring + 8) * Math.sin(a), y - (ring + 8) * Math.cos(a)], [x + (ring + 8 + long) * Math.sin(a), y - (ring + 8 + long) * Math.cos(a)]], INK.white, 1.4); if (n % 3 === 0 && Math.abs(a) < 52 * D) write(c, `${String(n * 10 || 360).padStart(3, '0')}°`, x + (ring + 28) * Math.sin(a), y - (ring + 28) * Math.cos(a), 14, INK.white, 'center') }
    write(c, 'HDG', 10, y - ring * 0.82, 16, INK.white)
    shape(c, [[x, y - 10], [x + 6, y + 8], [x, y + 4], [x - 6, y + 8]], '#dfe3e6')
    write(c, 'Radar Fail', x, y - ring * 0.6, 28, INK.yellow, 'center', 600)
    box(c, 6, 474, 76, 162, 5, null, '#59616a', 1); box(c, 20, 468, 46, 14, 0, '#000'); write(c, 'Scale', 43, 476, 14, INK.white, 'center')
    ;['#ff00ff', '#ff0000', '#ffff00', '#00ff00'].forEach((colour, i) => box(c, 14, 492 + i * 34, 16, 34, 0, colour)); write(c, 'Heavy', 34, 526, 13, INK.white); write(c, 'Light', 34, 616, 13, INK.white)
  } }), toggle(90, 470, each - 1, 78, 'Show Bearing', false, null, { size: 16 }), name('Bearing', side, 1, 0), name('Tilt', `${decimals(o.tilt, 2)}°`, 2, 0), name('Mode', 'Off', 0, 1), name('Scan', 'Horizontal', 1, 1), name('Gain', 'Calibrated', 2, 1), ...foot(r, 'menu:radar')] }
}

// ---- the receivers' own pages ----

const field = (c: Context, name: string, value: string, x: number, y: number, right: number, ink: string = INK.white): void => { write(c, name, x, y, 15, INK.label); write(c, value, right, y, 16, ink, 'right') }
const framed = (c: Context, title: string, x: number, y: number, w: number, h: number): void => { box(c, x, y, w, h, 6, '#050709', '#59616a', 1.2); if (title) { const wide = width(c, title, 14) + 12; box(c, x + 14, y - 8, wide, 15, 0, '#050709'); write(c, title, x + 20, y, 14, INK.label) } }
const FEEDS = ['Cloud Tops', 'NEXRAD Regional', 'CWA', 'NOTAM/TFR', 'G-AIRMET', 'PIREP', 'Icing', 'SIGMET', 'Lightning', 'TAF', 'METAR', 'Turbulence', 'NEXRAD CONUS', 'Winds/Temp Aloft']
export function broadcast(r: Room): Layout { // the ADS-B receiver's: what it gets from the ground, and the traffic it watches (6-38, 7-18)
  const { u, s, w } = r, x = (r.wide - 492) / 2, f = s.flight, field_ = airports(s, w, 5 * MILE)[0], close = !!field_ && apart(f.place, field_.place) < 5 * MILE && f.place.altitude - field_.place.altitude < 1500 * FOOT, off = !s.receiving
  const state = (so: boolean): [string, string] => (off ? ['Off', INK.white] : so ? ['On', INK.green] : ['Available to Run', INK.white])
  return { widgets: [ground(r, 'ADS-B Status'), zone(x, 40, 492, 600, { paint: (c) => {
    framed(c, '', 0, 0, 492, 62); field(c, 'GPS:', 'External', 10, 18, 236); field(c, 'Version:', '____', 256, 18, 482); field(c, 'Last Uplink:', '___ MIN', 10, 44, 236); field(c, 'Serial Number:', '________', 256, 44, 482)
    framed(c, 'FIS-B Weather', 0, 78, 492, 300)
    FEEDS.forEach((n, i) => write(c, n, i % 2 ? 256 : 14, 104 + Math.floor(i / 2) * 25, 17, INK.white))
    line(c, [[8, 282], [484, 282]], '#59616a', 1); write(c, 'Legend', 100, 300, 15, INK.label, 'center'); write(c, 'Unavailable', 100, 320, 15, INK.grey, 'center'); write(c, 'Awaiting Data', 100, 340, 15, INK.white, 'center'); write(c, 'Data Available', 100, 360, 15, INK.green, 'center')
    framed(c, 'Traffic Application Status', 0, 396, 492, 150)
    ;[['Airborne (AIRB):', state(!f.grounded && !close)], ['Surface (SURF):', state(f.grounded || close)], ['Airborne Alerts (CSA):', state(!f.grounded)]].forEach(([n, v], i) => { write(c, n as string, 14, 428 + i * 42, 17, INK.label); write(c, v[0], 256, 428 + i * 42, 17, v[1]) })
  } }), key(x + 256, 330, 112, 80, 'Raw Text Reports', () => visit(u, 'broadcast/reports'), { size: 17 }), key(x + 374, 330, 108, 80, 'Radio Stations', () => visit(u, 'broadcast/stations'), { size: 17 }), ...foot(r, null)] }
}
const REPORTS = ['AIRMET', 'CWA', 'METAR', 'NOTAM/TFR', 'PIREP', 'SIGMET', 'TAF', 'Winds/Temps Aloft']
export function reports(r: Room): Layout {
  const x = 14, w = r.wide - 28, name = r.u.tab.reports ?? ''
  return { widgets: [ground(r, 'Raw Text Reports'), ...REPORTS.map((n, i) => key(x + (i % 2) * (w / 2 + 3), 44 + Math.floor(i / 2) * 74, w / 2 - 3, 68, n, () => { r.u.tab.reports = n }, { size: 18, chosen: n === name })), pane(x, 348, w, 290), words(r.wide / 2, 490, name ? `${name}\nNo Data` : 'Select a Product', 19, { align: 'center' }), ...foot(r, null)] }
}
export function stations(r: Room): Layout {
  const x = (r.wide - 492) / 2
  return { widgets: [ground(r, 'FIS-B Reception Status'), zone(x, 40, 492, 600, { paint: (c) => {
    framed(c, '', 120, 6, 252, 132); write(c, 'Current Report List', 246, 24, 17, INK.white, 'center')
    ;['NOTAM-TFR:', 'G-AIRMET:', 'SIGMET:', 'CWA:'].forEach((n, i) => { write(c, n, 138, 48 + i * 22, 16, INK.label); write(c, '__ of __', 354, 48 + i * 22, 16, INK.white, 'right') })
    write(c, 'Radio Station Info', 246, 166, 17, INK.white, 'center'); framed(c, '', 0, 184, 492, 410); write(c, 'No Stations Received', 246, 380, 20, INK.white, 'center')
  } }), ...foot(r, null)] }
}
const SUBSCRIBED = ['AIREP', 'METAR', 'AIRMET', 'NEXRAD: Base', 'Canada METAR', 'NEXRAD: Base CVRG', 'Canada TAF', 'NEXRAD: Composite', 'Canada Wind', 'NEXRAD: CMP CVRG', 'City Forecast', 'PIREP', 'Cloud Top', 'SIGMET', 'County Warning', 'Storm Cell', 'Cyclone', 'Surface Analysis', 'Echo Top', 'TAF', 'Freezing Level', 'TFR', 'Icing/SLD', 'Turbulence', 'Lightning', 'Winds Aloft']
const bars = (c: Context, x: number, y: number): void => { for (let k = 0; k < 3; k++) box(c, x + k * 13, y - 10 - k * 9, 11, 10 + k * 9, 0, null, INK.label, 1.4) }
export function sirius(r: Room): Layout {
  const x = (r.wide - 492) / 2
  return { widgets: [ground(r, 'GDL 69 Status'), zone(x, 40, 492, 606, { paint: (c) => {
    framed(c, '', 0, 0, 492, 104); write(c, 'Data ID', 12, 18, 16, INK.label); write(c, '________', 12, 40, 17, INK.white); bars(c, 150, 46); write(c, 'Audio ID', 256, 18, 16, INK.label); write(c, '________', 256, 40, 17, INK.white); bars(c, 396, 46)
    line(c, [[6, 58], [486, 58]], '#59616a', 1); write(c, 'Subscription Level', 12, 72, 15, INK.label); write(c, 'None', 12, 92, 16, INK.white); field(c, 'Version:', '____', 256, 72, 480); field(c, 'S/N:', '________', 256, 92, 480)
    framed(c, '', 0, 116, 492, 420); SUBSCRIBED.forEach((n, i) => write(c, n, i % 2 ? 256 : 14, 138 + Math.floor(i / 2) * 27, 17, INK.grey))
    box(c, 126, 300, 240, 40, 5, '#050709', INK.yellow, 1.4); write(c, 'Activation Required', 246, 321, 21, INK.yellow, 'center')
    framed(c, 'Legend', 0, 552, 492, 44); write(c, 'Unavailable', 90, 576, 16, INK.grey, 'center'); write(c, 'Subscribed', 246, 576, 16, INK.white, 'center'); write(c, 'Data Available', 402, 576, 16, INK.green, 'center')
  } }), ...foot(r, 'menu:sirius')] }
}
export function iridium(r: Room): Layout {
  const x = (r.wide - 492) / 2
  return { widgets: [ground(r, 'GSR 56 Status'), zone(x, 40, 492, 240, { paint: (c) => { framed(c, '', 0, 0, 492, 220); field(c, 'Status:', 'Not Connected', 14, 28, 300); write(c, 'Signal Strength:', 14, 72, 15, INK.label); bars(c, 262, 82); field(c, 'Version:', '____', 14, 120, 300); field(c, 'Serial Number:', '________', 14, 156, 300); field(c, 'Service:', 'Not Registered', 14, 192, 300) } }), ...foot(r, null)] }
}
const REGION = { position: 'Present Position', destination: 'Destination', plan: 'Flight Plan', waypoint: 'Waypoint' }
export function requests(r: Room): Layout { // what is asked of the Connext service, and how often (6-40 to 6-42)
  const { u, s } = r, o = u.request, x = 12, w = (r.wide - 30) / 2, room = u.setup.units, plan = s.navigator.plan
  const row = (k: keyof typeof REGION, i: number, off: boolean): Widget => toggle(x, 60 + i * 80, w, 74, REGION[k], o.region === k, off ? null : () => { o.region = k }, { size: 18 })
  return { widgets: [ground(r, 'Connext Settings'), words(x + 4, 46, 'Coverage Region', 16, { ink: INK.label }), row('position', 0, false), row('destination', 1, !plan.destination), row('plan', 2, !s.navigator.legs.length), row('waypoint', 3, false),
    words(x + w + 10, 46, 'Data Request', 16, { ink: INK.label }), setting(x + w + 6, 140, w, 74, 'Distance', distance(o.distance, room), o.region === 'plan' ? opens(r, 'entry:distance') : null), setting(x + w + 6, 220, w, 74, 'COV Diameter', distance(o.diameter, room), opens(r, 'entry:diameter')), setting(x + w + 6, 300, w, 74, 'Waypoint', o.waypoint || '_____', o.region === 'waypoint' ? opens(r, 'entry:region') : null),
    key(x + w + 6, 60, w, 74, 'Request Data', null, { size: 19 }), setting(x, 400, w, 74, 'Auto Request', o.automatic ? { text: String(o.automatic), unit: 'MIN' } : 'Off', opens(r, 'choice:automatic')), key(x + w + 6, 400, w, 74, 'Datalink Status', () => visit(u, 'weather/connext/status'), { size: 18 }), pane(x, 490, r.wide - 24, 74), words(x + 14, 527, 'Status:', 16, { ink: INK.label }), words(r.wide / 2, 527, 'No Datalink Connection', 19, { align: 'center' }), ...foot(r, null)] }
}

// ---- menus ----

const UP = { north: 'North Up', track: 'Track Up', heading: 'Heading Up' }
export const MENUS: Menus = {
  weather: (r) => {
    const { u } = r, own = service(u), o = sky(u), p = on(o), wide = Math.min(r.wide, 512), each = (wide - 34) / 3, all: Widget[] = [], put_ = (make: (x: number, y: number) => Widget) => { const i = all.length; all.push(make((i % 3) * (each + 5), Math.floor(i / 3) * 77)) }
    put_((x, y) => setting(x, y, each, 72, 'Map View', o.views[o.view].name, opens(r, 'choice:sky'), { size: 17 }))
    put_((x, y) => setting(x, y, each, 72, 'Map Orientation', UP[o.chart.up], opens(r, 'choice:heading'), { size: 16, large: 19 }))
    put_((x, y) => toggle(x, y, each, 72, 'Legend', o.legend, () => { o.legend = !o.legend }))
    if (own === 'connext') put_((x, y) => key(x, y, each, 72, 'Connext Settings', () => visit(u, 'weather/connext/settings'), { size: 17 }))
    put_((x, y) => key(x, y, each, 72, 'Datalink Status', () => visit(u, own === 'broadcast' ? 'system/broadcast' : `weather/${own}/status`), { size: 17 }))
    for (const q of PRODUCTS[own]) {
      const flip = () => { p[q.name] = p[q.name] ? '' : 'On'; if (p[q.name] && q.name === 'Cloud Tops') p['Echo Tops'] = ''; if (p[q.name] && q.name === 'Echo Tops') p['Cloud Tops'] = '' }
      if (q.options) put_((x, y) => setting(x, y, each, 72, q.name, p[q.name] || 'Off', opens(r, `choice:option/${q.name}`), { size: 17, large: (p[q.name] || 'Off').length > 12 ? 16 : 20 })); else put_((x, y) => toggle(x, y, each, 72, q.name, !!p[q.name], flip, { size: q.name.length > 14 ? 16 : 18 }))
      if (q.filters) put_((x, y) => key(x, y, each, 72, `${q.name} Settings`, p[q.name] ? opens(r, `menu:filters/${q.name}`) : null, { size: 16 }))
    }
    return menu(r, `${TITLE[own]} Weather Menu`, 520, [], { mark: 'weather', lists: [list(`menu ${own}`, 5, 40, wide - 8, 392, Math.ceil(all.length / 3) * 77, all)] })
  },
  filters: (r, name) => {
    const { u } = r, p = on(sky(u)), q = PRODUCTS[service(u)].find((x) => x.name === name)!, each = (Math.min(r.wide, 512) - 22) / 3
    return { ...menu(r, `${name} Settings`, 130 + Math.ceil(q.filters!.length / 3) * 78, q.filters!.map((n, i) => { const id = `${name} ${n}`, so = p[id] !== 'off'; return toggle(5 + (i % 3) * (each + 6), 42 + Math.floor(i / 3) * 78, each, 72, n, so, () => { p[id] = so ? 'off' : '' }, { size: 17 }) })), shut: () => shut(r.p) }
  },
  sky: (r) => { const w = 300, x = (r.wide - w) / 2, o = sky(r.u); return { shut: () => shut(r.p), widgets: [panel(x, 220, w, 260, { name: 'sheet', tint: '#050709', paint: (c) => { box(c, 0, 0, w, 260, 7, '#050709', INK.edge, 1.4); write(c, `Customize ${o.views[o.view].name}`, w / 2, 22, 19, INK.white, 'center') } }), key(x + 14, 264, w - 28, 62, 'Rename', opens(r, 'entry:sky'), { size: 20 }), key(x + 14, 332, w - 28, 62, 'Restore Defaults', () => { o.views[o.view] = { name: `${o.title} ${o.view + 1}`, products: {} }; shut(r.p) }, { size: 20 }), key(x + 14, 400, w - 28, 62, 'Close', () => shut(r.p), { size: 20 })] } },
  scope: (r) => {
    const o = r.u.setup.scope, w = (Math.min(r.wide, 512) - 28) / 4
    return menu(r, 'Stormscope Menu', 220, [words(5 + w, 48, 'View', 16, { align: 'center', ink: INK.label }), words(17 + 3 * w, 48, 'Mode', 16, { align: 'center', ink: INK.label }), key(5, 60, w, 72, '360°', () => { o.arc = false }, { size: 20, chosen: !o.arc }), key(11 + w, 60, w, 72, 'Arc', () => { o.arc = true }, { size: 20, chosen: o.arc }), key(17 + 2 * w, 60, w, 72, 'Cell', () => { o.strikes = false }, { size: 20, chosen: !o.strikes }), key(23 + 3 * w, 60, w, 72, 'Strike', () => { o.strikes = true }, { size: 20, chosen: o.strikes })])
  },
  radar: (r) => { const w = (Math.min(r.wide, 512) - 22) / 3; return menu(r, 'Radar Menu', 290, ['Horizontal Sector Scan', 'Vertical Sector Scan', 'Stabilization', 'WATCH Shading', 'Weather Alert', 'Turbulence Detection'].map((n, i) => (i < 2 ? setting(5 + i * (w + 6), 42, w, 74, n, 'Full', null, { size: 15 }) : toggle(5 + (i % 3) * (w + 6), 42 + Math.floor(i / 3) * 80, w, 74, n, false, null, { size: 17 })))) },
  sirius: (r) => menu(r, 'GDL 69 Menu', 210, [key(5, 42, 200, 76, 'Lock Activation', null, { size: 18 })]), // once it has been activated (6-34)
}
export const CHOICES: Choices = {
  sky: (r) => { const o = sky(r.u); return { title: 'Select a View', items: [...o.views.map((v, i) => ({ words: v.name, chosen: i === o.view, pick: () => { o.view = i } })), { words: 'Customize', pick: () => open(r.u, r.p, 'menu:sky') }] } },
  heading: ({ u }) => ({ title: 'Map Orientation', items: (Object.keys(UP) as (keyof typeof UP)[]).map((k) => ({ words: UP[k], chosen: sky(u).chart.up === k, pick: () => { sky(u).chart.up = k } })) }),
  option: ({ u }, name) => { const p = on(sky(u)), q = PRODUCTS[service(u)].find((x) => x.name === name)!; return { title: name, items: ['Off', ...q.options!].map((n) => ({ words: n, chosen: (p[name] || 'Off') === n, pick: () => { p[name] = n === 'Off' ? '' : n } })) } },
  automatic: ({ u }) => ({ title: 'Auto Request', items: [0, 5, 10].map((n) => ({ words: n ? '' : 'Off', value: n ? { text: String(n), unit: 'MIN' } : undefined, chosen: u.request.automatic === n, pick: () => { u.request.automatic = n } })) }),
}
const span = (title: string, get: (u: Unit) => number, set: (u: Unit, n: number) => void): Entries[string] => ({ u }) => ({ title, kind: 'number', now: String(Math.round(get(u) / MILE)), unit: 'NM', most: 3, accept: (t) => { const n = Number(t); if (!(n >= 10 && n <= 500)) return false; set(u, n * MILE) } })
export const ENTRIES: Entries = {
  distance: span('Distance', (u) => u.request.distance, (u, n) => { u.request.distance = n }), diameter: span('COV Diameter', (u) => u.request.diameter, (u, n) => { u.request.diameter = n }),
  region: ({ u, s, w }) => ({ title: 'Waypoint', kind: 'letters', now: u.request.waypoint, most: 6, hint: (t) => { const e = t ? w.database?.search(t, s.flight.place, undefined, 1)[0] : undefined; return { text: e?.identifier ?? t, words: e?.name ?? '' } }, accept: (t) => { const e = w.database?.named(t, s.flight.place)[0]; if (!e) return false; u.request.waypoint = e.identifier } }),
  sky: ({ u }) => { const v = sky(u).views[sky(u).view]; return { title: 'Map View Name', kind: 'letters', now: v.name, most: 12, accept: (t) => { if (!t.trim()) return false; v.name = t.trim() } } },
}
