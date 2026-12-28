// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's main menu and its System menu (13 to 37, 55, 56, 139, 276, 277): messages,
// units, databases, setup, crew profiles, the battery, the receiver, wireless, and the
// keypads for the transponder's code and flight ID. Also what it has messages about.

import { box, type Context, D, decimals, FOOT, INK, line, write } from '../paint'
import { identify, messages, read, squawk, tell, unread, VFR } from '../suite'
import { fitted } from '../touch'
import { altitude, hour, place, speed } from '../units'
import { MODES } from './dials'
import { MIDDLE, press, TONE, warning } from './glass'
import { choice, type Item, lamp, type Menu, row } from './sheet'
import { activate, type At, back, create, FILL, LASTS, located, MOST, open, type Page, share, type Unit, written } from './state'

const go = (x: At, name: string, sheet = name): Item => ({ name, act: () => open(x.u, sheet) })
const pick = (x: At, name: string, value: string, sheet: string, turn?: (clicks: number) => void): Item => ({ name, value, act: () => open(x.u, sheet), turn })
const NAMED: Partial<Record<Page, string>> = { ADI: 'ADI Options', CDI: 'CDI Options', HSI: 'HSI Options', 'HSI Map': 'HSI Map Options', Traffic: 'Traffic Options', Terrain: 'Terrain Options', Map: 'Map Options', Lightning: 'Lightning Options', 'Rad Alt': 'Rad Alt Options', 'SXM WX': 'SXM WX Options', 'FIS-B WX': 'FIS-B WX Options' }
// NAME is what it calls itself to a telephone, and NUMBER its own number: both a guess.
const NAME = 'GI 275-0275', NUMBER = '0275-0001'

const CLOSING = [0, 30, 60, 120, 300] as const // s
const closing = (s: number): string => (s === 0 ? 'Off' : s < 60 ? `${s} sec` : `${s / 60} min`)
const OFFSETS = 14
const offset = (n: number): string => `${n < 0 ? '−' : n > 0 ? '+' : ''}${Math.abs(n)} HR`
const FORMATS = { utc: 'UTC', local: '24 Hour', twelve: '12 Hour' } as const
const DATABASES = ['Navigation', 'Obstacle', 'Terrain', 'Basemap', 'SafeTaxi'] as const
type Held = (typeof DATABASES)[number]
// held is a database of the unit's: what there is of it and when it runs out.
export function held(x: At, name: Held): { there: boolean; expires: string; effective: string; origin: string; old: boolean } {
  const from = x.w.database?.source, there = name === 'Terrain' ? x.w.relief !== null : name === 'Navigation' || name === 'Obstacle' ? !!from : false, own = name === 'Terrain' ? undefined : from
  return { there, expires: there ? (own?.expires ?? '') : '', effective: there ? (own?.effective ?? '') : '', origin: there ? (own?.origin ?? '') : '', old: there && over(own?.expires, x.s.flight.time) }
}
const LEFT = 108
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
const dated = (date: string): string => { const [year, month, day] = date.split('-'); return day ? `${day}-${MONTHS[Number(month) - 1] ?? '___'}-${year.slice(2)}` : date }
// switched is the sign on the Power Off key (15).
const switched = (c: Context): void => { c.beginPath(); c.arc(129, 64, 13, -60 * D, 240 * D); c.strokeStyle = INK.white; c.lineWidth = 3; c.stroke(); line(c, [[129, 45], [129, 62]], INK.white, 3) }
// day counts the days of a date from the first of 1970, as the flight's clock does its seconds.
const day = (date: string): number => { const [year, month, of] = date.split('-').map(Number); return 367 * year - Math.floor((7 * (year + Math.floor((month + 9) / 12))) / 4) + Math.floor((275 * month) / 9) + of - 719574 }
const over = (date: string | undefined, now: number): boolean => !!date && now / 86400 >= day(date) + 1 // good through its last day

const confirm = (title: string, question: string, words: string, act: () => void): Menu => ({ title, items: [{ name: question }, { name: words, act }], start: 1 })
const named = (title: string, now: string, act: (name: string) => boolean): Menu => ({ title, pad: { kind: 'letters', most: 8, now, enter: act } })

const MENUS: Record<string, (x: At, of: string) => Menu> = {
  Menu: (x) => {
    const { s, u } = x, name = NAMED[u.page], fresh = unread(s, 'standby')
    return { title: 'Menu', items: [
      { name: 'Messages', over: messages(s, 'standby').length ? (c) => warning(c, 222, 46, 20, !fresh || Math.floor(s.time * 2) % 2 === 0) : undefined, act: () => { open(u, 'Messages'); read(s, 'standby') } }, ...(name ? [go(x, name)] : []), { name: '', sign: 'direct', act: null }, go(x, 'System'), pick(x, 'Backlight', u.backlight.automatic ? 'Auto' : `${Math.round(u.backlight.level * 100)}%`, 'Backlight', (clicks) => dim(u, u.backlight.level + clicks * 0.05)),
    ] }
  },
  Backlight: ({ u }) => ({ title: 'Backlight', slide: { words: u.backlight.automatic ? 'Auto' : `${Math.round(u.backlight.level * 100)}%`, share: u.backlight.automatic ? 1 : u.backlight.level, step: 0.05, set: (share) => dim(u, share) }, extra: [press('Auto', 178, 336, 124, 70, { label: 'Auto', lamp: u.backlight.automatic, size: 24 }, () => { u.backlight = { automatic: true, level: 1 } })] }),

  // ---- the messages (13, 287) ----
  Messages: (x) => ({ title: 'Messages', items: messages(x.s, 'standby').map((m) => ({ name: m.title, ink: INK.white, act: () => open(x.u, `Description:${m.name}`) })) }),
  Description: ({ s }, of) => { const m = messages(s, 'standby').find((n) => n.name === of); return { title: 'Description', text: m ? `${m.title}\n\n${m.words}` : 'This message is no longer active.' } },

  // ---- the system ----
  System: (x) => {
    const { u } = x, off: Item = { name: 'Power Off', value: ' ', over: switched, act: () => { u.powered = false; u.sheets = []; u.leaving = null } }
    return { title: 'System', items: [
      ...(u.supplied ? [] : [off]), go(x, 'Units'), go(x, 'Databases'), go(x, 'Setup'), go(x, 'Crew Profile'), go(x, 'Battery'), ...(u.supplied ? [off] : []), go(x, 'VFR GPS'), go(x, 'CDI Source'), { name: 'Wireless', act: u.supplied ? () => open(u, 'Wireless') : null },
      go(x, 'External LRUs'), { name: 'Voice Callouts', act: null }, go(x, 'Info', 'Information'), go(x, 'Export Logs'),
    ] }
  },
  Units: (x) => {
    const n = x.u.units
    return { title: 'Units', items: [
      pick(x, 'BARO Pressure', { inches: 'inHg', hectopascals: 'hPa', millibars: 'mb' }[n.pressure], 'BARO Pressure'), pick(x, 'Altitude', n.altitude === 'feet' ? 'Feet' : 'Meters', 'Altitude'), pick(x, 'Distance', n.distance === 'metric' ? 'Kilometers' : 'Nautical Miles', 'Distance'), { name: 'Fuel Computer', value: 'Not Available', act: null },
      pick(x, 'Nav Angle', { magnetic: 'Magnetic (°)', true: 'True (°T)', user: 'User (°U)' }[n.angle], 'Nav Angle'), { name: 'User Mag Var', value: `${Math.abs(Math.round(n.offset / D))}° ${n.offset < 0 ? 'W' : 'E'}`, act: n.angle === 'user' ? () => open(x.u, 'User Mag Var') : null }, pick(x, 'Temperature', n.temperature === 'celsius' ? 'Celsius (°C)' : 'Fahrenheit (°F)', 'Temperature'),
    ] }
  },
  'BARO Pressure': ({ u }) => choice(u, 'BARO Pressure', ['inches', 'hectopascals', 'millibars'] as const, u.units.pressure, (v) => { u.units.pressure = v }, (v) => ({ inches: 'inHg', hectopascals: 'hPa', millibars: 'mb' })[v]),
  Altitude: ({ u }) => choice(u, 'Altitude', ['feet', 'metres'] as const, u.units.altitude, (v) => { u.units.altitude = v }, (v) => (v === 'feet' ? 'Feet' : 'Meters')),
  Distance: ({ u }) => choice(u, 'Distance', ['nautical', 'metric'] as const, u.units.distance === 'metric' ? 'metric' : 'nautical', (v) => { u.units.distance = u.units.wind = v }, (v) => (v === 'metric' ? 'Kilometers' : 'Nautical Miles')),
  'Nav Angle': ({ u }) => choice(u, 'Nav Angle', ['magnetic', 'true', 'user'] as const, u.units.angle, (v) => { u.units.angle = v }, (v) => ({ magnetic: 'Magnetic (°)', true: 'True (°T)', user: 'User (°U)' })[v]),
  'User Mag Var': ({ u }) => ({ title: 'Mag Var (+E −W)', pad: { kind: 'figures', most: 3, signed: true, now: String(Math.round(u.units.offset / D)), enter: (text) => { const n = Number(text); if (Math.abs(n) > 180) return false; u.units.offset = n * D; return true } } }),
  Temperature: ({ u }) => choice(u, 'Temperature', ['celsius', 'fahrenheit'] as const, u.units.temperature, (v) => { u.units.temperature = v }, (v) => (v === 'celsius' ? 'Celsius (°C)' : 'Fahrenheit (°F)')),

  // ---- the databases (31 to 37) ----
  Databases: (x) => ({ title: 'Databases', items: [go(x, 'Show Active DBs', 'Active DBs'), go(x, 'Show Sync Progress', 'Sync Progress'), pick(x, 'DB Sync Options', x.u.copying, 'DB Sync Options'), go(x, 'Update')] }),
  'Active DBs': (x) => ({ title: 'Databases', start: 1, items: [{ name: 'Active DBs' }, ...DATABASES.map((name): Item => { const d = held(x, name), ink = d.old ? TONE.yellow : d.there ? INK.white : '#8b939c'; return { name, value: d.there ? `Units are Synced${d.expires ? `\n${d.old ? 'Expired' : 'Expires'} ${dated(d.expires)}` : ''}` : 'Not Available', ink, tint: ink, act: () => open(x.u, `Database:${name}`) } })] }),
  Database: (x, of) => { // all that is known of one, in a box of its own (32)
    const d = held(x, of as Held)
    return { title: 'Databases', text: '', paint: (c) => {
      write(c, 'Active DBs', MIDDLE, 61, 24, INK.white, 'center')
      box(c, LEFT, 78, 270, 340, 0, INK.black, INK.white, 1.6)
      const rows: [string, number][] = [[`${of} DB`, 24], ...((d.there ? [[d.effective ? `Effective ${dated(d.effective)}` : 'Active', 22], [d.expires ? `Expires ${dated(d.expires)}` : '', 22], ['', 12], ['In sync across:', 22], ['Standby ADI', 22], ['', 12], [d.origin ? 'Source' : '', 22]] : [['', 12], ['Not Available', 22]]) as [string, number][]), ...(d.there && d.origin ? fitted(c, d.origin, 250, 17, 5).lines.map((l): [string, number] => [l, 17]) : [])]
      let y = 100
      for (const [words, size] of rows) { if (words) write(c, words, MIDDLE + 3, y, size, d.old && words.startsWith('Expires') ? TONE.yellow : INK.white, 'center'); y += words ? size * 1.18 : size * 0.8 }
    } }
  },
  'Sync Progress': () => ({ title: 'Sync Progress', items: [] }),
  'DB Sync Options': ({ u }) => choice(u, 'DB Sync Options', ['Disabled', 'Enabled', 'GI 275 Only'] as const, u.copying, (v) => { u.copying = v }),
  Update: () => ({ title: 'Update', items: [{ name: 'Update Using USB', act: null }, { name: 'Update Using Connext', act: null }] }), // there is nothing to take them from

  // ---- setup ----
  Setup: (x) => ({ title: 'Setup', items: [go(x, 'SYNC Control'), go(x, 'Airport Criteria', 'Airport Setup'), go(x, 'Date / Time'), pick(x, 'Clk Vol', `${Math.round(x.u.click * 100)}%`, 'Clk Vol', (clicks) => { x.u.click = Math.min(1, Math.max(0, Math.round((x.u.click + clicks * 0.05) * 100) / 100)) }), go(x, 'Timeouts')] }),
  'SYNC Control': (x) => ({ title: 'SYNC Control', items: [go(x, 'Standby SYNC'), { name: 'Side SYNC', act: null }] }), // one side has all there is
  'Standby SYNC': ({ s, u }) => ({ title: 'Stdby SYNC', items: [lamp('BARO', u.sync.baro, () => { u.sync.baro = !u.sync.baro; if (u.sync.baro) u.baro = { ...s.baro } }), lamp('CDI Source', u.sync.source, () => { u.sync.source = !u.sync.source; if (u.sync.source) u.source = s.source })] }),
  'Airport Setup': (x) => ({ title: 'Airport Setup', items: [pick(x, 'Runway Surface', x.u.criteria.surface, 'Runway Surface'), pick(x, `Runway Length (${x.u.units.altitude === 'feet' ? 'ft' : 'm'})`, altitude(x.u.criteria.length, x.u.units).text, 'Runway Length', (clicks) => { x.u.criteria.length = Math.max(0, Math.min(9900 * FOOT, x.u.criteria.length + clicks * 100 * FOOT)) })] }),
  'Runway Surface': ({ u }) => choice(u, 'Runway Surface', ['Any', 'Hard Only', 'Hard/Soft'] as const, u.criteria.surface, (v) => { u.criteria.surface = v }),
  'Runway Length': ({ u }) => ({ title: `Runway (${u.units.altitude === 'feet' ? 'ft' : 'm'})`, pad: { kind: 'figures', most: 5, now: altitude(u.criteria.length, u.units).text, enter: (text) => { const n = Number(text) * (u.units.altitude === 'feet' ? FOOT : 1); if (n > 25000 * FOOT) return false; u.criteria.length = n; return true } } }),
  'Date / Time': (x) => ({ title: 'Date / Time', items: [go(x, 'Time Options'), { name: 'Set Date', act: null }, { name: 'Set Time', act: null }] }), // the satellites give both (21)
  'Time Options': (x) => ({ title: 'Time Options', items: [pick(x, 'Time Format', FORMATS[x.u.clock.kind], 'Time Format'), { name: 'Time Offset', value: offset(x.u.clock.offset), act: x.u.clock.kind === 'utc' ? null : () => open(x.u, 'Time Offset'), turn: x.u.clock.kind === 'utc' ? undefined : (clicks) => { x.u.clock.offset = Math.max(-OFFSETS, Math.min(OFFSETS, x.u.clock.offset + clicks)) } }] }),
  'Time Format': ({ u }) => choice(u, 'Time Format', ['twelve', 'local', 'utc'] as const, u.clock.kind, (v) => { u.clock.kind = v }, (v) => FORMATS[v]),
  'Time Offset': ({ u }) => ({ title: 'Time Offset', pad: { kind: 'figures', most: 2, signed: true, now: `${u.clock.offset < 0 ? '-' : ''}${String(Math.abs(u.clock.offset)).padStart(2, '0')}`, enter: (text) => { const n = Number(text); if (Math.abs(n) > OFFSETS) return false; u.clock.offset = n; return true } } }),
  'Clk Vol': ({ u }) => ({ title: 'Clk Vol', slide: { words: `${Math.round(u.click * 100)}%`, share: u.click, step: 0.05, set: (share) => { u.click = Math.round(share * 100) / 100 } } }),
  Timeouts: (x) => ({ title: 'Timeouts', items: [pick(x, 'Menu Timeout', closing(x.u.close), 'Menu Timeout')] }),
  'Menu Timeout': ({ u }) => choice<number>(u, 'Menu Timeout', CLOSING, u.close, (v) => { u.close = v }, closing),

  // ---- the crew's profiles (20, 21) ----
  'Crew Profile': (x) => ({ title: 'Crew Profile', items: [
    ...Object.keys(x.u.profiles.kept).map((name): Item => ({ name, value: name === x.u.profiles.active ? 'Active' : undefined, act: () => open(x.u, `Profile:${name}`) })),
    { name: 'New', act: Object.keys(x.u.profiles.kept).length < MOST ? () => open(x.u, 'New Profile') : null }, { name: 'Import', act: null },
  ] }),
  'New Profile': (x) => named('Profile Name', '', (name) => { if (name in x.u.profiles.kept) return false; open(x.u, `Create:${name}`); return true }),
  Create: (x, name) => confirm('Crew Profile', 'New crew profile will be created with the current system settings.', 'Create/Act', () => { create(x.u, name); back(x.u) }),
  Profile: (x, name) => {
    const { u } = x, on = name === u.profiles.active, fixed = name === 'Default'
    return { title: name, items: [{ name: 'Activate', act: on ? null : () => { activate(u, name); back(u) } }, { name: 'Rename', act: on || fixed ? null : () => open(u, `Rename:${name}`) }, { name: 'Copy', act: Object.keys(u.profiles.kept).length < MOST ? () => open(u, `Copy:${name}`) : null }, { name: 'Delete', act: fixed || on ? null : () => open(u, `Delete:${name}`) }, { name: 'Export', act: null }] }
  },
  Rename: (x, from) => named('Profile Name', from, (name) => { const kept = x.u.profiles.kept; if (name !== from && name in kept) return false; x.u.profiles.kept = Object.fromEntries(Object.entries(kept).map(([n, v]) => [n === from ? name : n, v])); back(x.u); return true }),
  Copy: (x, from) => named('Profile Name', '', (name) => { const kept = x.u.profiles.kept; if (name in kept) return false; kept[name] = structuredClone(kept[from]); back(x.u); return true }),
  Delete: (x, name) => confirm('Crew Profile', `Delete ${name}?`, 'OK', () => { delete x.u.profiles.kept[name]; back(x.u); back(x.u) }),

  // ---- the battery and the receiver (14, 17) ----
  Battery: ({ s, u }) => {
    const n = share(u), full = n >= 0.999, minutes = Math.ceil(((1 - n) * FILL) / 60), volts = 3 + 0.44 * Math.sqrt(n), amps = !u.supplied ? -0.95 : full ? 0 : 0.5
    return { title: 'Battery', items: [row('Remaining Charge', `${decimals(n * 100, 1)}%`), row('Time To Full', !u.supplied ? 'Not Charging' : full ? 'Fully Charged' : `${minutes} Minutes`), row('Minimum Backup Time', `${LASTS / 60} Minutes`), { name: `${decimals(Math.min(55, Math.max(5, s.flight.outside + 14)), 1)}C, ${decimals(volts, 3)}V, ${decimals(amps, 2)}A`, value: !u.supplied ? 'Discharging' : full ? 'Fully Charged' : 'Charging' }] }
  },
  'VFR GPS': (x) => {
    const { s, u } = x, on = located(u), f = s.flight
    return { title: 'VFR GPS', items: [row('GPS Solution', on ? '3D Diff Nav' : 'Lost Satellite Reception'), go(x, 'GPS Signal Strength', 'GPS Signal'), row('Position', on ? place(f.place).join('\n') : '____'), row('Time', hour(f.time, u.clock, true)), row('GPS ALT', altitude(on ? f.place.altitude : null, u.units)), row('GS', speed(on ? f.speed : null, u.units)), row('Track', written(u, s, on && f.speed > 2 ? f.track : null))] }
  },
  'GPS Signal': () => ({ title: 'GPS Signal', text: '', paint: (c) => { // Air does not say which satellites are up, so no bar has come up under any (18)
    line(c, [[116, 330], [364, 330]], TONE.label, 2)
    for (let k = 0; k < 12; k++) { line(c, [[126 + k * 20.5, 330], [126 + k * 20.5, 336]], TONE.label, 1.6); write(c, '__', 126 + k * 20.5, 348, 15, '#8b939c', 'center') }
    for (const k of [1, 2, 3, 4]) line(c, [[116, 330 - k * 55], [364, 330 - k * 55]], '#2c343b', 1.2)
  } }),

  // ---- the wireless (26 to 30, 36) ----
  Wireless: (x) => ({ title: 'Wireless', items: [go(x, 'Pair a Device', 'Pair Device'), row('Bluetooth Name', NAME), go(x, 'Bluetooth Devices'), pick(x, 'SSID', x.u.wireless.name, 'SSID'), pick(x, 'Password', x.u.wireless.password, 'Password'), go(x, 'Connext Features')] }),
  'Pair Device': () => ({ title: 'Pair Device', text: `Please remain on this page while pairing your Bluetooth device.\n\n${NAME}` }),
  'Bluetooth Devices': () => ({ title: 'Devices', items: [] }),
  SSID: ({ u }) => ({ title: 'SSID', pad: { kind: 'letters', small: true, most: 8, now: u.wireless.name, enter: (text) => { u.wireless.name = text; return true } } }),
  Password: ({ u }) => ({ title: 'Password', pad: { kind: 'letters', small: true, most: 8, now: u.wireless.password, enter: (text) => { if (text.length < 8) return false; u.wireless.password = text; return true } } }),
  'Connext Features': ({ u }) => ({ title: 'Connext', items: [lamp('Database Update', u.wireless.update, () => { u.wireless.update = !u.wireless.update })] }),

  'External LRUs': ({ s, u }) => ({ title: 'External LRUs', items: ([['GPS 1', located(u)], ['NAV 1', true], ['NAV 2', true], ['Traffic', s.receiving], ['Rad Alt', s.flight.height !== null || !s.flight.grounded], ['XPDR 1', s.transponder.mode !== 'standby']] as const).map(([name, on]) => row(name, on ? 'Online' : 'Standby')) }),
  Information: (x) => ({ title: 'Info', items: [row('System ID', NUMBER), row('Unit Type', 'Standby ADI'), row('Attitude', x.u.failed.attitude ? 'Fail' : 'Internal'), row('Air Data', x.u.failed.air ? 'Fail' : 'Internal')] }),
  'Export Logs': (x) => ({ title: 'Export Logs', items: [pick(x, 'Export Log Filter', x.u.logs, 'Export Log Filter'), { name: 'Start Export', act: null }] }),
  'Export Log Filter': ({ u }) => choice(u, 'Export Log Filter', ['All', 'New'] as const, u.logs, (v) => { u.logs = v }),

  // ---- the transponder's keypads (269, 277) ----
  'XPDR Entry': ({ s, u }) => {
    const set = (code: string): boolean => { const was = s.transponder.code; if (!squawk(s, code)) return false; if (code !== was) { u.code = was; u.previous = true } return true }
    return { title: 'XPDR Entry', pad: { kind: 'octal', most: 4, now: s.transponder.code, enter: set, more: [{ name: 'ENT + ID', act: (code) => { if (!set(code)) return false; identify(s); return true } }, { name: 'VFR', act: () => set(VFR) }] } }
  },
  'XPDR Mode': ({ s, u }) => choice(u, 'XPDR Mode', ['standby', 'on', 'altitude'] as const, s.transponder.mode, (v) => { s.transponder.mode = v }, (v) => MODES[v]),
  'Flight ID': ({ s }) => ({ title: 'Flight ID', pad: { kind: 'letters', most: 7, now: s.transponder.flight, enter: (text) => { s.transponder.flight = text; return true } } }),
}
function dim(u: Unit, level: number): void { u.backlight = { automatic: false, level: Math.min(1, Math.max(0.05, Math.round(level * 100) / 100)) } }
export function system(x: At, name: string): Menu | null {
  const [head, ...of] = name.split(':')
  return MENUS[head]?.(x, of.join(':')) ?? null
}

// ---- what it has to say (287 to 291) ----

export function speak(x: At, silent: number, stuck: boolean): void {
  const { s, u, w } = x, say = (name: string, so: boolean, title: string, words: string) => tell(s, 'standby', name, u.powered && so, title, words)
  say('battery', !u.supplied, 'System is in Battery Mode', 'The system is operating in battery mode.')
  say('wireless', !u.supplied, 'USB and WiFi Unavailable', 'On the internal battery the unit saves energy by turning these functions off.')
  say('power', !u.supplied && !s.flight.grounded, 'External power lost.', 'The aircraft no longer supplies the unit.')
  say('navigation', held(x, 'Navigation').old, 'Navigation database expired', 'The database is about to expire or has expired.')
  say('terrain', !w.relief || !w.database, 'Terrain not available due to databases', 'The navigation, obstacle or terrain database is corrupted or unavailable.')
  say('gps', u.failed.position, 'GPS 1 inoperative', 'The GPS source has failed, or its data is not received.')
  say('attitude', u.failed.attitude || u.failed.heading, 'AHRS 1 MISSING', 'AHRS data from one or more units is missing.')
  say('air', u.failed.air, 'ADC 1 MISSING', 'ADC data from one or more units is missing.')
  say('traffic', silent > 60, 'Traffic system in standby', 'The traffic device has been in standby for more than 60 seconds while in the air.')
  say('knob', stuck, 'Key stuck: Key knob is stuck', 'The knob is held down.')
}
