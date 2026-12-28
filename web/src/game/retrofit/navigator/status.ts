// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the System page tells of the unit itself: its versions and databases, the
// satellites it hears, the units it is joined to, and its links to a telephone or
// tablet, of which this aircraft has none (2-13, 2-32, 2-113 to 2-120).

import { D, INK, line, write } from '../paint'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { item, label, list, PAGE, pop, quit, setting, type Sheet, slide, tabs, toggle } from './frame'
import { position } from './grid'
import { written } from './fields'
import { disc } from './icons'
import { signal } from './signal'
import { bases, VERSION } from './start'
import { ask, type Desk, open, type Page } from './state'

const X = PAGE.x + 8, WIDTH = PAGE.w - 16

// ---- the unit and its databases ----

const PARTS = [['Serial Number', '4K8000650'], ['System ID', '65012500A'], ['Main Software', VERSION], ['GPS/WAAS Software', '5.2'], ['COM Software', '2.21'], ['NAV Software', '6.03']] as const // the versions but the first are a guess
export function status(d: Desk, p: Page): Sheet {
  const grounded = d.s.flight.grounded, tab = p.tab || 'Active', half = 300, x = X + half + 8, w = WIDTH - half - 8, side = 96, inner = w - side - 14, all = bases(d)
  const over = ((): Layout | null => {
    if (p.ask === 'menu') return slide(d, 'System Status Menu', [{ columns: 3, high: 92, items: [item('Database Updates', grounded ? () => { quit(d)(); open(d, 'updates') } : null), item('Database SYNC', null, { lamp: false }), item('Database Preferences', null)] }])
    if (p.ask === 'rights') return pop('Copyrights', 600, 250, () => ({ widgets: [words(PAGE.x + PAGE.w / 2, 210, `${d.w.database?.source.origin ?? 'Navigation data'}`, 24, { align: 'center' }), words(PAGE.x + PAGE.w / 2, 250, d.w.database ? `Effective ${d.w.database.source.effective || '--------'}` : 'Not Available', 22, { align: 'center', ink: INK.label })] }), quit(d))
    return null
  })()
  const rows = tab !== 'Active' ? [] : all.flatMap((b, i): Widget[] => {
    const y = i * 92, ink = b.state === 'old' ? INK.yellow : INK.white
    return [words(inner / 2 - 8, y + 18, `${b.name} Database`, 22, { align: 'center', ink: b.state === 'old' ? INK.yellow : INK.key }), ...label(10, y + 48, 'Cycle:', b.state === 'none' ? '________' : b.cycle, 72, 21), ...label(10, y + 74, 'Expires:', b.state === 'none' ? '________' : b.ends, 88, 21), ...(b.state === 'none' ? [words(inner - 26, y + 74, 'Not Present', 19, { align: 'right', ink })] : []), zone(4, y + 90, inner - 24, 2, { name: `line ${i}`, paint: (c) => line(c, [[0, 0], [inner - 24, 0]], INK.edge, 1) })]
  })
  if (tab === 'Active') rows.push(key(8, all.length * 92 + 8, inner - 32, 62, 'View Copyrights', () => ask(d, 'rights'), { size: 23 }))
  return {
    title: 'System – Status', sign: 'chip', menu: () => ask(d, 'menu'), over, widgets: [
      panel(X, 50, half, 430, { tint: INK.black, name: 'unit' }), words(X + half / 2, 74, 'System Info', 23, { align: 'center', ink: INK.key }), ...PARTS.flatMap(([name, value], i) => [words(X + 14, 108 + i * 62, name, 19, { ink: INK.label }), words(X + 14, 134 + i * 62, value, 24)]),
      panel(x + side + 6, 50, w - side - 6, 430, { tint: INK.black, name: 'databases' }), ...tabs([{ name: 'Active' }, { name: 'Standby' }, { name: 'SYNC' }], tab, (name) => { p.tab = name }, x, 54, side, 300),
      ...(tab === 'Active' ? [] : [words(x + side + 6 + (w - side - 6) / 2, 260, tab === 'Standby' ? 'No standby databases found' : 'Database SYNC is Off', 23, { align: 'center' })]),
    ], lists: tab === 'Active' ? [list(d, 'databases', x + side + 12, 56, inner, 418, rows)] : [],
  }
}
// updates is the page databases are loaded from a card on: there is no card, and it opens only on the ground (2-16).
export function updates(d: Desk, p: Page): Sheet {
  const all = p.tab === 'all', w = WIDTH - 200, rows = all ? bases(d).flatMap((b, i) => [key(2, i * 72 + 2, w - 24, 66, '', null, { name: `base ${b.name}` }), words(20, i * 72 + 23, b.name, 23, { ink: b.state === 'good' ? INK.white : INK.yellow }), words(20, i * 72 + 49, b.state === 'none' ? 'Not Available' : `${b.cycle}${b.ends === 'None' ? '' : `, Current until ${b.ends}`}`, 18, { ink: INK.label })]) : []
  return {
    title: 'Database Updates', sign: 'chip', widgets: [
      panel(X, 50, w, 430, { tint: INK.black, name: 'well' }), ...(all ? [] : [words(X + w / 2, 240, 'No recommended databases available. Press Show All', 21, { align: 'center' }), words(X + w / 2, 272, 'button to see exhaustive list.', 21, { align: 'center' })]),
      toggle(X + w + 8, 50, 192, 100, 'Show All', all, () => { p.tab = all ? '' : 'all' }), key(X + w + 8, 160, 192, 100, 'Select All', null, { size: 24 }), key(X + w + 8, 270, 192, 100, 'WiFi Info', null, { size: 24, value: 'Offline' }), key(X + w + 8, 380, 192, 100, 'Start', null, { size: 26 }),
    ], lists: all ? [list(d, 'updates', X + 6, 56, w - 12, 418, rows)] : [],
  }
}

// ---- the satellites ----

// Heard is one satellite: its number, where it stands in the sky, and how strongly it is heard, 0 to 1.
interface Heard { number: number; bearing: number; height: number; strength: number; fixed: boolean }
const ORBIT = 26560000, EARTH = 6371000, STAR = 7.2921159e-5 // m, m and rad/s: the satellites' and the ground's round
// sky is the satellites over a place at a time: the constellation as it is set out, six planes of four and a few spares, each going round in half a day. SBAS stands still over the equator.
export function sky(d: Desk): Heard[] {
  const { latitude, longitude } = d.s.flight.place, time = d.s.flight.time, out: Heard[] = [], up = [Math.cos(latitude) * Math.cos(longitude), Math.cos(latitude) * Math.sin(longitude), Math.sin(latitude)], east = [-Math.sin(longitude), Math.cos(longitude), 0], north = [-Math.sin(latitude) * Math.cos(longitude), -Math.sin(latitude) * Math.sin(longitude), Math.cos(latitude)]
  const see = (number: number, at: number[], fixed: boolean): void => {
    const to = at.map((v, i) => v - up[i] * EARTH), far = Math.hypot(...to), dot = (a: number[]): number => a.reduce((n, v, i) => n + v * to[i], 0) / far, height = Math.asin(dot(up))
    if (height > 5 * D) out.push({ number, bearing: Math.atan2(dot(east), dot(north)), height, strength: Math.min(1, 0.35 + 0.65 * Math.sin(height)), fixed })
  }
  for (let k = 0; k < 28; k++) {
    const plane = k % 6, along = (k * 137.5 * D + plane * 15 * D + 2 * STAR * (time % 86164)), node = plane * 60 * D - STAR * (time % 86164), tilt = 55 * D, x = Math.cos(along), y = Math.sin(along) * Math.cos(tilt), z = Math.sin(along) * Math.sin(tilt)
    see(k + 1, [ORBIT * (x * Math.cos(node) - y * Math.sin(node)), ORBIT * (x * Math.sin(node) + y * Math.cos(node)), ORBIT * z], false)
  }
  for (const [name, all] of [['WAAS', [[131, -117], [133, -129], [135, -125]]], ['EGNOS', [[123, 31.5], [136, 5]]], ['MSAS', [[129, 145], [137, 145]]], ['GAGAN', [[127, 55], [128, 83]]]] as const) if (d.u.settings.satellites[name]) for (const [number, at] of all) see(number, [42164000 * Math.cos(at * D), 42164000 * Math.sin(at * D), 0], true)
  return out.sort((a, b) => a.number - b.number).slice(0, 15)
}
export function satellites(d: Desk, p: Page): Sheet {
  const { u, s } = d, f = s.flight, set = u.settings, got = signal(d), all = got.position ? sky(d) : [], aided = got.aided, [one, two] = position(f.place, set.form), size = (m: number) => units.altitude(m, set.units), feet = 82, x = X + 266, w = WIDTH - 266
  const names = ['WAAS', 'EGNOS', 'MSAS', 'GAGAN'] as const
  return {
    title: 'System – GPS Status', sign: 'satellite',
    over: p.ask === 'providers' ? pop('SBAS Providers', 460, 330, () => ({ widgets: names.map((k, i) => toggle(PAGE.x + PAGE.w / 2 - 210 + (i % 2) * 214, 150 + Math.floor(i / 2) * 112, 206, 104, k, set.satellites[k], () => { set.satellites[k] = !set.satellites[k] }, { size: 26 })) }), quit(d)) : null,
    widgets: [
      zone(X, 50, 258, 258, { name: 'sky', paint: (c) => {
        c.fillStyle = INK.black; c.fillRect(0, 0, 258, 258)
        for (const r of [60, 118]) disc(c, 129, 129, r, null, INK.white, 1.6)
        line(c, [[14, 40], [14, 14]], INK.white, 1.8); line(c, [[9, 21], [14, 13], [19, 21]], INK.white, 1.8); write(c, 'N', 14, 52, 16, INK.white, 'center')
        for (const o of all) { const r = 118 * (1 - o.height / (90 * D)), px = 129 + r * Math.sin(o.bearing), py = 129 - r * Math.cos(o.bearing); c.fillStyle = INK.green; c.fillRect(px - 14, py - 9, 28, 18); write(c, String(o.number).padStart(2, '0'), px, py, o.number > 99 ? 14 : 17, INK.black, 'center', 700) }
      } }),
      panel(x, 50, w, 258, { tint: INK.black, name: 'fix' }), words(x + 14, 72, !got.position ? 'Searching Sky' : aided ? '3D Diff Nav' : '3D Nav', 24, { ink: got.position && !got.doubtful ? INK.green : INK.yellow }), key(x + w - 176, 56, 168, 76, 'SBAS Providers', () => ask(d, 'providers'), { size: 21 }),
      ...([['EPU', size(aided ? 6 : 12)], ['HDOP', '0.9'], ['HFOM', size(aided ? 1.4 : 5)], ['VFOM', size(aided ? 2.2 : 8)]] as const).flatMap(([name, value], i) => label(x + 14, 104 + i * 27, name, value, feet, 22)),
      ...([['Position', `${one}  ${two}`], ['Time', units.joined(written(d, f.time))], ['Altitude', units.joined(units.altitude(f.place.altitude, set.units))], ['GS', units.joined(units.speed(f.speed, set.units))], ['Track', units.joined(units.angle(f.speed > 2 ? f.track : null, s.variation, set.units))]] as const).slice(0, 2).flatMap(([name, value], i) => label(x + 14, 224 + i * 29, name, value, 100, 22)),
      ...([['ALT', units.altitude(f.place.altitude, set.units)], ['GS', units.speed(f.speed, set.units)], ['TRK', units.angle(f.speed > 2 ? f.track : null, s.variation, set.units)]] as const).flatMap(([name, value], i) => label(x + 14 + i * 172, 284, name, value, 48, 22)),
      zone(X, 316, WIDTH, 164, { name: 'strengths', paint: (c) => {
        const wide = WIDTH / 15
        c.fillStyle = INK.black; c.fillRect(0, 0, WIDTH, 164)
        for (const y of [30, 60, 90]) line(c, [[0, y], [WIDTH, y]], INK.dim, 1)
        line(c, [[0, 132], [WIDTH, 132]], INK.grey, 1)
        all.forEach((o, i) => { const h = 118 * o.strength, px = i * wide + 6; c.fillStyle = INK.green; c.fillRect(px, 131 - h, wide - 12, h); if (aided) write(c, 'D', px + (wide - 12) / 2, 119, 18, INK.black, 'center', 700); write(c, String(o.number).padStart(2, '0'), px + (wide - 12) / 2, 149, 20, INK.white, 'center') })
      } }),
    ],
  }
}

// ---- the units round it ----

export function equipment(d: Desk, p: Page): Sheet {
  void p
  const { s } = d, on = (so: boolean): [string, string] => (so ? ['Connected', INK.green] : ['Not Connected', INK.grey]), w = WIDTH
  const all: [string, [string, string]][] = [['G500H TXi Flight Display', on(true)], ['GTX 345R Transponder', on(true)], ['ADS-B In Receiver', on(true)], ['Radar Altimeter', on(s.flight.height !== null)], ['AHRS / Heading', on(true)], ['Air Data Computer', on(true)], ['Fuel Flow', on(true)], ['Flight Stream 510', on(false)], ['GDL 69 SiriusXM', on(false)], ['GSR 56 Iridium', on(false)], ['WX-500 Stormscope', on(false)], ['GCO 14 CO Detector', on(false)]]
  return { title: 'System – External LRUs', sign: 'boxes', widgets: [panel(X, 50, w, 430, { tint: INK.black, name: 'well' })], lists: [list(d, 'equipment', X + 6, 56, w - 12, 418, all.flatMap(([name, [state, ink]], i): Widget[] => [zone(2, i * 52 + 2, w - 34, 48, { name, paint: (c) => { disc(c, 24, 24, 8, ink); write(c, name, 48, 24, 23, INK.white); write(c, state, w - 54, 24, 21, ink, 'right'); line(c, [[0, 50], [w - 34, 50]], INK.dim, 1) } })]))] }
}

// ---- the links ----

export function connext(_: Desk, p: Page): Sheet {
  const pairs = p.tab === 'devices', x = X + 150, w = WIDTH - 300
  if (pairs) return { title: 'Paired Devices', sign: 'link', back: () => { p.tab = '' }, widgets: [panel(X, 50, WIDTH, 300, { tint: INK.black, name: 'well' }), words(PAGE.x + PAGE.w / 2, 200, 'No Paired Devices', 25, { align: 'center', ink: INK.grey }), key(x, 366, w, 100, 'Remove', null, { size: 26 })] }
  return {
    title: 'System – Connext Setup', sign: 'link', widgets: [
      panel(X, 50, WIDTH, 112, { tint: INK.black, name: 'state' }), ...label(X + 20, 84, 'Flight Stream:', 'Not Connected', 160, 23), ...label(X + 20, 126, 'Pairing Mode:', 'Off', 160, 23),
      setting(X, 172, WIDTH / 2 - 4, 98, 'Bluetooth Name', '________', null, { large: 25 }), key(X + WIDTH / 2 + 4, 172, WIDTH / 2 - 4, 98, 'Manage Paired Devices', () => { p.tab = 'devices' }, { size: 25 }), toggle(X, 278, WIDTH / 2 - 4, 98, 'Flight Plan Import', false, null), toggle(X + WIDTH / 2 + 4, 278, WIDTH / 2 - 4, 98, 'Databases', false, null), toggle(X, 384, WIDTH / 2 - 4, 96, 'Phone/SMS', false, null), key(X + WIDTH / 2 + 4, 384, WIDTH / 2 - 4, 96, 'WiFi Info', null, { size: 22, value: 'Offline' }),
    ],
  }
}
