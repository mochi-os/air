// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The system pages: the unit and its databases, what is connected to it, its setting up,
// its units, its light, the crew's profiles, the wireless link and the logs; and the
// advisories, with what raises them.
// (190-01717-10 Rev U, 2-9 to 2-39, 2-53 to 2-62, 5-3 to 5-5, 11-2 to 11-15.)

import { box, clamp, type Context, decimals, FOOT, INK, line, MILE, shape, sign, write } from '../paint'
import { messages, read, type Suite, tell, type World } from '../suite'
import { furthest, group, key, type Layout, type List, scrolled, type Widget, words, zone } from '../touch'
import { altitude, type Figure, type Units } from '../units'
import { chosen as tabbed, foot, framed, ground, list, pane, tabs } from './frame'
import { offset } from './menus'
import { databases, until, VERSION } from './power'
import { activate, back, copied, open, type Room, setup as defaults, type Unit, visit } from './state'
import { type Choices, type Entries, menu, type Menus, opens, type Questions, setting, toggle } from './windows'

const RULE = '#59616a', NAME = 'GDU 1'

// ---- the way in ----

const PAGES: [string, string, string][] = [['System\nStatus', 'system', 'status'], ['External\nLRUs', 'dial', 'connected'], ['Setup', 'utilities', 'setup'], ['Units', 'swap', 'units'], ['Backlight', 'display', 'backlight'], ['Crew Profile', 'person', 'crew'], ['Flight Stream', 'antenna', 'stream'], ['Logs', 'book', 'logs']]
export function system(r: Room): Layout {
  const across = r.wide > 600 ? 5 : 4, each = 116, gap = (r.wide - across * each) / (across + 1)
  return framed(r, 'System', PAGES.map(([name, mark, to], i) => key(gap + (i % across) * (each + gap), 48 + Math.floor(i / across) * 142, each, 124, name, () => visit(r.u, `system/${to}`), { sign: mark, size: 17, large: 50 })), [], null, [], 'system')
}

// ---- the unit and its databases ----

const TABS = ['Active', 'Standby', 'DB SYNC']
export function status(r: Room): Layout {
  const { u, s, w } = r, tab = tabbed(u, 'databases', TABS), left = 108, top = 150, inner = r.wide - left - 6, high = 498, lists: List[] = []
  const out: Widget[] = [zone(6, 40, r.wide - 12, 102, { name: 'unit', paint: (c) => {
    box(c, 0, 0, r.wide - 12, 100, 6, '#0b0d10', RULE, 1.3)
    ;[['Serial Number:', '________'], ['Software Version:', VERSION], ['System ID:', '________']].forEach(([n, v], i) => { write(c, n, 12, 20 + i * 30, 17, INK.label); write(c, v, r.wide - 26, 20 + i * 30, 17, INK.white, 'right') })
  } }), ...tabs(r, 'databases', TABS, top + 2, 250, left - 4), pane(left, top, inner, high)]
  if (tab !== 'Active') { // the one navigator beside it is the only unit there is to share with, and it holds the same
    const said = tab === 'Standby' ? 'No standby databases found' : u.setup.synchronised ? 'Database SYNC complete' : 'Database SYNC inactive'
    out.push(words(left + inner / 2, top + 200, said, 20, { align: 'center' }))
  } else {
    const held = databases(w, s.flight.time), each = 66
    lists.push(list('databases', left + 8, top + 10, inner - 14, high - 104, held.length * each, held.flatMap((d, i): Widget[] => [
      words(10, i * each + 16, `${d.name} Database`, 18, { ink: d.fault ? INK.yellow : INK.white }), ...(d.kept ? [words(10, i * each + 42, d.cycle ? `Cycle: ${d.cycle}` : 'Installed', 16, { ink: INK.label }), ...(d.expires ? [words(inner - 40, i * each + 42, until(d), 16, { align: 'right', ink: d.fault ? INK.yellow : INK.white })] : [])] : [words(inner - 40, i * each + 42, d.fault, 16, { align: 'right', ink: INK.yellow })]),
      zone(0, i * each + 59, inner - 24, 2, { name: `rule ${i}`, paint: (c) => line(c, [[0, 1], [inner - 24, 1]], RULE, 1) }),
    ])))
    out.push(key(left + 40, top + high - 84, inner - 80, 72, 'View Copyrights', () => visit(u, 'system/copyrights'), { size: 20 }))
  }
  return framed(r, 'System Status', out, lists, 'menu:status', [], 'system')
}
export function copyrights(r: Room): Layout {
  const of = r.w.database?.source.origin, all: [string, string][] = [...(of ? [['Navigation, Obstacle/HOT', of] as [string, string]] : []), ...(r.w.relief ? [['Terrain', 'Open elevation data'] as [string, string]] : [])]
  return framed(r, 'Copyrights', [pane(6, 40, r.wide - 12, 606), ...(all.length ? [] : [words(r.wide / 2, 300, 'No databases installed', 20, { align: 'center' })]), ...all.flatMap(([n, by], i): Widget[] => [words(20, 70 + i * 110, n, 19), words(20, 98 + i * 110, broken(by, r.wide > 600 ? 70 : 46), 16, { ink: INK.label })])], [], null, [], 'system')
}
const broken = (text: string, most: number): string => { const out: string[] = ['']; for (const w of text.split(' ')) if (out[out.length - 1].length + w.length > most) out.push(w); else out[out.length - 1] += `${out[out.length - 1] ? ' ' : ''}${w}`; return out.join('\n') }
export function update(r: Room): Layout { // no card is ever put in and nothing newer is ever sent, so there is nothing to choose (2-12 to 2-14)
  const { u } = r, all = !!u.ticks.all
  return framed(r, 'Database Update', [pane(6, 40, r.wide - 12, 520), words(r.wide / 2, 280, all ? 'No databases found' : 'No recommended databases available.\nPress Show All button to see exhaustive list', 18, { align: 'center' }),
    key(10, 568, 120, 78, 'Select All', null, { size: 18 }), key(136, 568, 120, 78, 'Show All', () => { u.ticks.all = !all }, { size: 18, lamp: all })], [], null, [(x, y) => key(x, y, 70, 77, 'Start', null, { sign: 'in', size: 17 })], 'system')
}

// ---- what is connected ----

// PARTS is each unit the display hears from, whether it is there, and the page that tells more of it.
const PARTS: [string, string, boolean, string?][] = [
  ['ADC 1', 'Air data', true], ['AHRS 1', 'Attitude and heading', true], ['GMU 1', 'Magnetometer', true], ['GPS 1', 'GTN 650Xi', true], ['NAV 1', 'GTN 650Xi', true], ['NAV 2', 'GNC 215', true], ['Transponder', 'GTX 345R', true, 'system/broadcast'], ['Radar Altimeter', 'GRA 55', true],
  ['SiriusXM Receiver', 'GDL 69A', false, 'weather/sirius/status'], ['Connext Datalink', 'GSR 56', false, 'weather/connext/status'], ['Flight Stream', 'Flight Stream 510', false, 'system/stream'], ['Lightning Detector', 'WX-500', false], ['Weather Radar', 'GWX', false],
]
export function connected(r: Room): Layout {
  const { u, w } = r, inner = r.wide - 26, each = 68
  return framed(r, 'External LRUs', [pane(6, 40, r.wide - 12, 606)], [list('parts', 13, 48, r.wide - 26, 590, PARTS.length * each, PARTS.flatMap(([name, model, there, more], i): Widget[] => {
    const y = i * each, live = there && (name !== 'GPS 1' || !!w.database)
    return [zone(0, y, inner - 16, each - 4, { name: `part ${name}`, paint: (c) => {
      box(c, 0, 0, inner - 16, each - 4, 6, '#07090c', RULE, 1.2)
      if (live) { line(c, [[14, 33], [22, 42], [38, 22]], INK.green, 5) } else { line(c, [[15, 22], [36, 43]], INK.red, 5); line(c, [[36, 22], [15, 43]], INK.red, 5) }
      write(c, name, 54, 22, 19, INK.white); write(c, live ? model : `${model} – Not Connected`, 54, 46, 15, INK.label)
    } }), ...(more ? [key(inner - 122, y + 4, 100, each - 12, 'More Info', () => visit(u, more), { size: 17, name: `More Info ${name}` })] : [])]
  }))], null, [], 'system')
}

// ---- its setting up ----

const FORMS = { twelve: '12 hour', local: '24 hour', utc: 'UTC' }, SURFACES = { any: 'Any', firm: 'Hard/Soft', hard: 'Hard Only', water: 'Water' }
const STARTS: [string, string][] = [['home', 'Home'], ['map', 'Map'], ['traffic', 'Traffic'], ['terrain', 'Terrain'], ['charts', 'Charts'], ['plan', 'Flight Plan'], ['weather/broadcast', 'Weather'], ['waypoint', 'Waypoint Info'], ['emergency', 'Emergency']]
const SHORT: [string, string][] = [['weather/broadcast', 'FIS-B'], ['weather/sirius', 'SiriusXM'], ['weather/connext', 'Connext'], ['weather/scope', 'Stormscope'], ['weather/radar', 'Radar']]
const wedge = (share: number) => (c: Context): void => { shape(c, [[0, 46], [130, 46], [130, 4]], '#33383e'); if (share > 0) shape(c, [[0, 46], [130 * share, 46], [130 * share, 46 - 42 * share]], INK.cyan) }
const named = (all: [string, string][], to: string): string => all.find(([n]) => n === to)?.[1] ?? ''
export function setup(r: Room): Layout {
  const { u } = r, o = u.setup, w = (r.wide - 44) / 2, right = 24 + w, click = (by: number) => () => { o.click = clamp(Math.round((o.click + by) * 10) / 10, 0, 1) }
  return framed(r, 'Setup', [
    group(8, 40, r.wide - 16, 118, 'Date/Time'), setting(16, 62, w, 84, 'Time Format', FORMS[o.clock.form], opens(r, 'choice:form')), setting(right, 62, w, 84, 'Local Offset', offset(o.clock.offset), o.clock.form === 'utc' ? null : opens(r, 'entry:offset')),
    group(8, 170, r.wide - 16, 118, 'Nearest Airport Criteria'), setting(16, 192, w, 84, 'Runway Surface', SURFACES[o.criteria.surface], opens(r, 'choice:surface')), setting(right, 192, w, 84, 'Min Runway Length', altitude(o.criteria.length, o.units), opens(r, 'entry:length')),
    setting(16, 304, w, 84, 'Startup Page', named(STARTS, o.start), opens(r, 'choice:start')), setting(right, 304, w, 84, 'WX Shortcut', named(SHORT, o.shortcut), opens(r, 'choice:shortcut')),
    key(16, 398, w, 84, 'Inhibit CO Alerts', null, { lamp: o.carbon, size: 18 }), // there is no carbon monoxide detector to be heard from
    group(8, 498, r.wide - 16, 118, 'Click Volume'), key(24, 520, 84, 84, '', o.click > 0 ? click(-0.1) : null, { sign: 'left', name: 'Quieter' }), key(r.wide - 108, 520, 84, 84, '', o.click < 1 ? click(0.1) : null, { sign: 'right', name: 'Louder' }),
    words(r.wide / 2 - 78, 542, `${Math.round(o.click * 100)}%`, 20, { ink: INK.cyan }), zone(r.wide / 2 - 65, 552, 130, 50, { name: 'loudness', paint: wedge(o.click) }),
  ], [], null, [], 'utilities')
}

// ---- its units ----

type Kind = 'pressure' | 'distance' | 'altitude' | 'angle' | 'temperature' | 'wind'
const KINDS: Record<Kind, { title: string; all: Record<string, string> }> = {
  altitude: { title: 'Altitude', all: { feet: 'Feet (FT)', metres: 'Meters (M)' } }, pressure: { title: 'BARO Pressure', all: { inches: 'Inches (IN)', hectopascals: 'Hectopascals (HPA)', millibars: 'Millibars (MB)' } },
  distance: { title: 'Distance', all: { nautical: 'Nautical (NM)', statute: 'Statute (MI)', metric: 'Metric (KM)' } }, angle: { title: 'NAV Angle', all: { magnetic: 'Magnetic (°)', true: 'True (°T)', user: 'User (°U)' } },
  temperature: { title: 'Temperature', all: { celsius: 'Celsius (°C)', fahrenheit: 'Fahrenheit (°F)' } }, wind: { title: 'Wind Speed', all: { nautical: 'Nautical (KT)', statute: 'Statute (MPH)', metric: 'Metric (KPH)', metres: 'Metric (M/S)' } },
}
export function units(r: Room): Layout {
  const o = r.u.setup.units, w = r.wide - 32
  return framed(r, 'System Units', (Object.entries(KINDS) as [Kind, (typeof KINDS)[Kind]][]).map(([k, n], i) => setting(16, 48 + i * 90, w, 82, n.title, k === 'angle' && o.angle === 'user' ? `User (${offsetted(o.offset)})` : n.all[o[k]], opens(r, `choice:unit/${k}`), { size: 19, large: 21 })), [], null, [], 'system')
}
const offsetted = (radians: number): string => `${Math.round(Math.abs(radians) * (180 / Math.PI))}°${radians < 0 ? 'W' : 'E'}`

// ---- its light ----

export function backlight(r: Room): Layout {
  const { u } = r, o = u.setup, move = (by: number) => () => { o.light = clamp(Math.round((o.light + by) * 1000) / 1000, -0.95, 0) }, x = r.wide / 2
  return framed(r, 'Backlight', [
    words(x, 130, 'Level', 21, { align: 'center', ink: INK.label }), words(x, 168, `${Math.round(clamp(1 + o.light, 0.05, 1) * 100)}%`, 30, { align: 'center' }),
    group(x - 170, 220, 340, 130, 'Manual Offset'), key(x - 156, 246, 90, 90, '', o.light > -0.95 ? move(-0.05) : null, { sign: 'left', name: 'Dimmer' }), key(x + 66, 246, 90, 90, '', o.light < 0 ? move(0.05) : null, { sign: 'right', name: 'Brighter' }),
    words(x, 291, `${o.light > 0 ? '+' : ''}${decimals(o.light * 100, 1)}%`, 23, { align: 'center', ink: INK.cyan }),
  ], [], null, [], 'display')
}

// ---- the crew ----

const MOST = 10 // profiles, with the default one (2-36)
export function crew(r: Room): Layout {
  const { u } = r, left = 6, w = r.wide - 126, x = r.wide - 112, own = u.marked, each = 72, full = u.profiles.length >= MOST
  const beside: [string, (() => void) | null][] = own < 0 ? [['New\nProfile', full ? null : opens(r, 'entry:profile/new')], ['Import\nProfile', full ? null : opens(r, 'question:card')]]
    : [['Activate', own === u.active ? null : () => { activate(u, own); u.marked = -1 }], ['Rename', own ? opens(r, 'entry:profile/rename') : null], ['Reset\nProfile', opens(r, 'question:reset')], ['Delete', own ? opens(r, 'question:delete') : null], ['Export', null], ['Cancel', () => { u.marked = -1 }]] // there is no card to write one to
  return framed(r, 'Manage Crew Profiles', [pane(left, 40, w, 606), ...beside.map(([name, press], i) => key(x, 646 - (beside.length - i) * 84, 106, 78, name, press, { size: 18 }))], [list('crew', left + 7, 48, w - 14, 590, u.profiles.length * each, u.profiles.flatMap((p, i): Widget[] => [
    key(0, i * each, w - 30, each - 4, p.name, () => { u.marked = u.marked === i ? -1 : i }, { size: 21, ink: i === u.active ? INK.green : INK.white, chosen: u.marked === i, name: `profile ${p.name}` }),
    ...(i === u.active ? [zone(8, i * each + 10, 48, 48, { name: 'active', paint: (c) => sign(c, 'person', 24, 24, 34) })] : []),
  ]))], null, [], 'utilities')
}

// ---- the wireless link and the logs ----

export function stream(r: Room): Layout {
  const w = r.wide - 16
  return framed(r, 'Flight Stream 510 – Setup', [
    group(8, 44, w, 140, 'Information'), zone(8, 60, w, 120, { name: 'link', paint: (c) => [['Version:', '____'], ['SW Part Number:', '____'], ['Status:', 'Not Detected']].forEach(([n, v], i) => { write(c, n, 14, 24 + i * 34, 18, INK.label); write(c, v, w - 14, 24 + i * 34, 18, INK.white, 'right') }) }),
    group(8, 202, w, 118, 'Features'), key(r.wide / 2 - 90, 224, 180, 84, 'Databases', null, { lamp: false, size: 19 }),
    group(8, 338, w, 118, 'Connections'), key(16, 360, (w - 24) / 2, 84, 'Bluetooth Setup', null, { size: 19 }), key(24 + (w - 24) / 2, 360, (w - 24) / 2, 84, 'WiFi Setup', null, { size: 19 }),
  ], [], null, [], 'antenna')
}
export function logs(r: Room): Layout {
  const w = (r.wide - 44) / 2
  return framed(r, 'Logs', [key(16, 52, w, 90, 'Aircraft Log', () => visit(r.u, 'system/hours'), { size: 20 }), key(28 + w, 52, w, 90, 'Exceedances', null, { size: 20 }), key(16, 154, r.wide - 32, 90, 'Export Data Log', null, { size: 20 }), // the engine's gauges are not on this display, and there is no card to write to
    words(r.wide / 2, 290, 'No SD card detected', 18, { align: 'center', ink: INK.label })], [], null, [], 'book')
}
const lasted = (seconds: number): Figure => ({ text: decimals(seconds / 3600, 1), unit: 'HRS' })
export function hours(r: Room): Layout {
  const { u, s } = r, rows: [string, Figure][] = [['This Flight', lasted(s.flight.flown)], ['Airframe Total', lasted(u.flown)]]
  return framed(r, 'Aircraft Log', [pane(6, 40, r.wide - 12, 220), ...rows.map(([n, f], i): Widget => zone(20, 56 + i * 60, r.wide - 40, 50, { name: n, paint: (c) => { write(c, n, 0, 25, 19, INK.label); write(c, `${f.text} ${f.unit}`, r.wide - 44, 25, 20, INK.white, 'right') } }))], [], null, [], 'book')
}

// ---- advisories ----

// advise raises what the unit finds wrong by itself: databases missing, near their end or past it, and no ground to draw (11-4, 11-7).
const SOON = 7 * 86400 // s before its end that a database is told of: a guess
export function advise(s: Suite, w: World): void {
  const say = (name: string, so: boolean, title: string, text: string) => tell(s, 'display', name, so, title, text), of = w.database?.source, last = of ? Date.UTC(...(of.expires.split('-').map((n, i) => Number(n) - (i === 1 ? 1 : 0)) as [number, number, number])) / 1000 : NaN
  const near = Number.isFinite(last) && s.flight.time > last - SOON, all = near ? databases(w, s.flight.time) : []
  for (const [i, name] of [[0, 'Navigation'], [2, 'Obstacle']] as const) { say(name, !w.database || near, w.database ? `${NAME} ${name} database expires on ${all[i]?.expires ?? ''}` : `${NAME} ${name} database unavailable.`, w.database ? 'Update the database' : 'Contact a dealer for support') }
  say('Terrain', !w.relief, `${NAME} Terrain database unavailable.`, 'Contact a dealer for support')
  say('vision', !w.relief, 'SVT Disabled.', 'Outside terrain database coverage area')
}
export function advisories(r: Room): Layout {
  const { u, s } = r, all = messages(s, 'display'), each = 78, wide = r.wide - 26, held = list('advisories', 13, 48, wide, 590, all.length * each, all.map((m, i) => zone(0, i * each, wide - 14, each, { name: `advisory ${m.name}`, words: m.title, paint: (c) => {
    broken(m.title, r.wide > 600 ? 70 : 48).split('\n').slice(0, 2).forEach((t, k) => write(c, t, 8, 18 + k * 21, 18, m.read ? INK.label : INK.white))
    write(c, m.words, 8, 60, 15, INK.label); line(c, [[0, each - 2], [wide - 14, each - 2]], RULE, 1)
  } }))), at = scrolled(u.map.touching, held), most = furthest(held), move = (by: number) => () => { u.map.touching.scroll.advisories = clamp(at + by, 0, most) }
  // the key that opened the list acknowledges it all and closes it (11-2)
  const done = () => { read(s, 'display'); back(u) }
  return { widgets: [ground(r, 'Advisory', 'advisory'), pane(6, 40, r.wide - 12, 606), ...(all.length ? [] : [words(r.wide / 2, 300, 'No Advisories', 20, { align: 'center' })]), ...foot(r, null, [(x, y) => key(x + 60, y, 70, 77, 'Up', at > 0 ? move(-each) : null, { sign: 'up', size: 17 }), (x, y) => key(x + 60, y, 70, 77, 'Down', at < most ? move(each) : null, { sign: 'down', size: 17 })]).map((k) => (k.words === 'Advisory' ? { ...k, press: done } : k))], lists: [held] }
}

// ---- their windows ----

export const MENUS: Menus = {
  status: (r) => {
    const { u, s } = r, o = u.setup, w = (Math.min(r.wide, 512) - 40) / 3
    return menu(r, 'System Status Menu', 214, [toggle(10, 46, w, 78, 'Database\nSYNC', o.synchronised, () => { if (o.synchronised) { o.synchronised = o.streaming = false } else open(u, r.p, 'question:synchronise') }), toggle(20 + w, 46, w, 78, 'Chart\nStreaming', o.streaming, o.synchronised ? () => { o.streaming = !o.streaming } : null), key(30 + 2 * w, 46, w, 78, 'Update', s.flight.grounded ? () => { u.ticks.all = false; visit(u, 'system/update') } : null, { size: 20 })])
  },
}
export const CHOICES: Choices = {
  surface: ({ u }) => ({ title: 'Runway Surface', items: (Object.keys(SURFACES) as (keyof typeof SURFACES)[]).map((n) => ({ words: SURFACES[n], chosen: u.setup.criteria.surface === n, pick: () => { u.setup.criteria.surface = n } })) }),
  start: ({ u }) => ({ title: 'Startup Page', items: STARTS.map(([to, n]) => ({ words: n, chosen: u.setup.start === to, pick: () => { u.setup.start = to } })) }),
  shortcut: ({ u }) => ({ title: 'WX Shortcut', items: SHORT.map(([to, n]) => ({ words: n, chosen: u.setup.shortcut === to, pick: () => { u.setup.shortcut = to } })) }),
  unit: (r, k) => { const o = r.u.setup.units, kind = KINDS[k as Kind]; return { title: kind.title, items: Object.entries(kind.all).map(([n, text]) => ({ words: text, chosen: o[k as Kind] === n, pick: () => { r.u.setup.units = { ...o, [k]: n } as Units; if (n === 'user') open(r.u, r.p, 'entry:variation') } })) } },
}
const taken = (u: Unit, name: string): boolean => u.profiles.some((p) => p.name.toUpperCase() === name.toUpperCase())
export const ENTRIES: Entries = {
  length: ({ u }) => { const metric = u.setup.units.altitude === 'metres'; return { title: 'Minimum Runway Length', kind: 'number', now: String(Math.round(u.setup.criteria.length / (metric ? 1 : FOOT))), unit: metric ? 'M' : 'FT', most: 5, accept: (t) => { const metres = Number(t) * (metric ? 1 : FOOT); if (metres > 5 * MILE) return false; u.setup.criteria.length = metres } } },
  variation: ({ u }) => ({ title: 'User Angle Offset', kind: 'number', now: String(Math.round((u.setup.units.offset * 180) / Math.PI)), unit: '°', most: 3, signed: true, accept: (t) => { const n = Number(t); if (Math.abs(n) > 179) return false; u.setup.units = { ...u.setup.units, offset: (n * Math.PI) / 180 } } }),
  profile: (r, how) => ({
    title: 'Crew Profile Name', kind: 'letters', now: how === 'rename' ? (r.u.profiles[r.u.marked]?.name ?? '') : '', most: 16,
    accept: (t) => {
      const { u } = r, name = t.trim(), own = u.profiles[u.marked]
      if (!name) return false
      if (taken(u, name) && !(how === 'rename' && own?.name === name)) { open(u, r.p, 'question:taken'); return }
      if (how === 'rename') { if (own) own.name = name; return }
      u.profiles = [...u.profiles, { name, setup: copied(u.setup) }]
      open(u, r.p, 'question:created')
    },
  }),
}
export const QUESTIONS: Questions = {
  synchronise: ({ u }) => ({ title: 'Database SYNC', words: 'Enable Database SYNC? Standby databases may be overwritten.', keys: [{ words: 'OK', press: () => { u.setup.synchronised = true } }, { words: 'Cancel', press: () => undefined }] }),
  created: ({ u }) => ({ title: 'New Profile', words: `${u.profiles[u.profiles.length - 1].name} is added to the list.`, keys: [{ words: 'Activate', press: () => activate(u, u.profiles.length - 1) }, { words: 'Close', press: () => undefined }] }),
  taken: () => ({ title: 'Crew Profile', words: 'This name is already in use. Enter a different profile name.', keys: [{ words: 'OK', press: () => undefined }] }),
  card: () => ({ title: 'No Profiles Found', words: 'The SD card does not contain any importable profiles.', keys: [{ words: 'OK', press: () => undefined }] }),
  reset: (r) => ({ title: 'Reset Profile', words: `Return the settings of ${r.u.profiles[r.u.marked]?.name ?? ''} to their defaults?`, keys: [{ words: 'OK', press: () => { const { u } = r, own = defaults(r.s); if (u.marked === u.active) u.setup = own; if (u.profiles[u.marked]) u.profiles[u.marked].setup = own; u.marked = -1 } }, { words: 'Cancel', press: () => undefined }] }),
  delete: ({ u }) => ({ title: 'Delete Profile', words: `Delete ${u.profiles[u.marked]?.name ?? ''}?`, keys: [{ words: 'OK', press: () => { const at = u.marked; if (at < 1) return; if (at === u.active) activate(u, 0); u.profiles = u.profiles.filter((_, i) => i !== at); if (u.active > at) u.active--; u.marked = -1 } }, { words: 'Cancel', press: () => undefined }] }),
}
