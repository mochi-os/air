// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The second radio's pages. Each is laid out as rows the cursor goes down and what the
// knobs and the soft keys do on it, and the same list is what is drawn, so that the two
// cannot differ (190-02766-02 Rev C; pages by their printed numbers).

import { type Band, EMERGENCY, legal, turned } from '../channel'
import { clamp, decimals } from '../paint'
import { messages, read, type Station, type Suite, tune, unread, type World } from '../suite'
import { CATEGORIES, identified, looked, MOST } from './find'
import { cycle, date, type Entry, external, type Focus, idle, type Item, type Sheet, sheet, SHORTCUTS, type Unit, written } from './state'

export interface Row {
  kind: 'button' | 'choice' | 'level' | 'text' | 'toggle' | 'digits'
  name: string // beside it, or on it where it is a button
  words?: string // its value
  share?: number // a level's
  mark?: number // where its usual setting is
  before?: boolean // there is another choice that way
  after?: boolean
  lit?: boolean
  chosen?: boolean // of several, the one in force
  off?: boolean
  turn?: (clicks: number) => void
  press?: () => void
}
export interface Soft { words: string; press: () => void; hold?: (down: boolean) => void }
export interface Page {
  kind: 'menu' | 'display' | 'list' | 'find' | 'form' | 'ask' | 'window' | 'notes' | 'record' | 'intercom' | 'wireless'
  title: string
  count?: string
  category?: string
  before?: boolean // there is another category that way
  after?: boolean
  item?: Item | null
  error?: string | null
  tabs?: readonly string[]
  rows: Row[]
  legend: [string, string] // what the outer ring and the inner knob do
  outer?: (clicks: number) => void
  inner?: (clicks: number) => void
  press?: () => void
  keys?: [Soft | null, Soft | null]
}

// ---- moving about ----

export const open = (u: Unit, name: string, more: Partial<Sheet> = {}): void => { u.sheets.push(sheet(name, more)) }
export const back = (u: Unit): void => { u.sheets.pop() }
export const home = (u: Unit, focus: Focus = 'com'): void => { u.sheets = []; u.focus = focus; u.timer.digits = null }
const band = (x: Sheet): Band => (x.tab === 1 ? 'nav' : 'com') // of a search and what it opens
const turn = (at: number, clicks: number, count: number): number => clamp(at + clicks, 0, Math.max(0, count - 1))
const round = (at: number, clicks: number, count: number): number => (((at + clicks) % count) + count) % count
// choice is a row that steps through some values, an arrow at each side there is more.
function choice<T>(name: string, all: readonly (readonly [T, string])[], now: T, set: (x: T) => void): Row {
  const at = Math.max(0, all.findIndex(([x]) => x === now)), move = (to: number) => set(all[clamp(to, 0, all.length - 1)][0])
  return { kind: 'choice', name, words: all[at][1], before: at > 0, after: at < all.length - 1, turn: (clicks) => move(at + clicks), press: () => move(at + 1 < all.length ? at + 1 : 0) }
}
const enabled = (name: string, now: boolean, set: (x: boolean) => void): Row => choice(name, [[false, 'Disabled'], [true, 'Enabled']], now, set)
const percent = (share: number): string => `${Math.round(share * 100)}%`
const stepped = (share: number, clicks: number, least = 0, most = 1): number => clamp(Math.round(share * 100 + clicks) / 100, least, most)
const button = (name: string, press: (() => void) | null, more: Partial<Row> = {}): Row => ({ kind: 'button', name, press: press ?? undefined, off: press === null, ...more })
const text = (name: string, words: string): Row => ({ kind: 'text', name, words })

// ---- finding ----

export const find = (u: Unit, which: Band): void => { home(u, which); u.found.time = -Infinity; open(u, 'find', { tab: which === 'nav' ? 1 : 0 }) }
// take puts a station found in the standby window, or asks which of several (3-17).
function take(u: Unit, s: Suite, which: Band, item: Item): void {
  if (item.stations.length > 1) { open(u, 'choose', { tab: which === 'nav' ? 1 : 0, items: item.stations.map((x) => ({ ...item, words: x.name, stations: [x] })) }); return }
  const x = item.stations[0]
  tune(s, which === 'com' ? 'com2' : 'nav2', 'standby', x.frequency, item.words && item.title ? `${item.title} ${x.name}` : item.title)
  home(u, which)
}
const LETTERS = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
const spun = (words: string, place: number, clicks: number, wide: number): string => {
  const all = words.padEnd(wide, ' ').split('')
  all[place] = LETTERS[round(Math.max(0, LETTERS.indexOf(all[place])), clicks, LETTERS.length)]
  return all.join('').trimEnd()
}
function finding(u: Unit, s: Suite, w: World, x: Sheet): Page {
  const which = band(x), all = CATEGORIES[which], category = all[u.searched[which]], f = looked(u, s, w, which)
  const user = category === 'User' && f.items.length < MOST, count = f.items.length + (user ? 1 : 0), at = turn(x.at, 0, count), item = f.items[at] ?? null
  const page: Page = {
    kind: 'find', title: /Nearest|Database/.test(category) ? 'Select Waypoint' : 'Select Frequency', category, before: u.searched[which] > 0, after: u.searched[which] < all.length - 1, count: count ? `${at + 1} of ${count}` : '', error: f.error, item, rows: [], legend: ['Category', 'Freq'],
    outer: (clicks) => { u.searched[which] = turn(u.searched[which], clicks, all.length); x.at = 0; x.entry = null }, inner: (clicks) => { x.at = turn(at, clicks, count) },
    press: () => { if (item) take(u, s, which, item); else if (user && !f.error) open(u, 'form', { tab: x.tab, entry: { frequency: which === 'com' ? EMERGENCY : 108000000, words: '', place: null, old: null } }) },
  }
  if (category === 'User' && item) page.keys = [{ words: 'Edit', press: () => open(u, 'form', { tab: x.tab, entry: { frequency: item.stations[0].frequency, words: item.title, place: null, old: item.stations[0] } }) }, { words: 'Back', press: () => back(u) }]
  if (category !== 'Database' || f.error || !w.database) return page
  // an identifier is written a letter at a time: a push begins it, and another looks it up
  const e = x.entry, database = w.database, match = e?.words ? identified(database, s, which, e.words) : null
  page.count = ''
  page.item = match
  page.rows = [{ kind: 'digits', name: '', words: e?.words ?? '' }]
  page.press = () => { if (!e) x.entry = { frequency: 0, words: '', place: 0, old: null }; else if (match) take(u, s, which, match); else x.entry = null }
  if (!e) { page.inner = () => page.press?.(); return page }
  page.legend = ['Position', 'Edit']
  page.outer = (clicks) => { e.place = turn(e.place ?? 0, clicks, 5) }
  page.inner = (clicks) => { e.words = spun(e.words, e.place ?? 0, clicks, 5) }
  page.keys = [{ words: 'Home', press: () => home(u) }, { words: 'Cancel', press: () => { x.entry = null } }]
  return page
}
function choosing(u: Unit, s: Suite, x: Sheet): Page {
  const item = x.items[turn(x.at, 0, x.items.length)]
  return { kind: 'find', title: 'Select Frequency', count: `${x.at + 1} of ${x.items.length}`, category: '', item, error: null, rows: [], legend: ['', 'Freq'], inner: (clicks) => { x.at = turn(x.at, clicks, x.items.length) }, press: () => take(u, s, band(x), item) }
}
// form is a user's frequency being written or changed (3-23, 3-24).
function form(u: Unit, s: Suite, x: Sheet): Page {
  const e = x.entry as Entry, which = band(x), leave = () => { back(u); u.found.time = -Infinity }
  const save = () => {
    const now: Station = { band: which, frequency: e.frequency, name: e.words || written(which, e.frequency) }, at = e.old ? s.radio.own.findIndex((o) => o.band === which && o.frequency === e.old?.frequency && o.name === e.old?.name) : -1
    if (at >= 0) s.radio.own[at] = now; else s.radio.own.push(now)
    leave()
  }
  const [whole, rest] = written(which, e.frequency).split('.'), dial = (ring: 'large' | 'small') => (clicks: number) => { e.frequency = turned(which, legal(which, e.frequency, s.radio.spacing) ? e.frequency : e.frequency - (e.frequency % 25000), s.radio.spacing, ring, clicks) }
  const naming = e.place !== null
  const rows: Row[] = [{ kind: 'digits', name: '', words: whole, turn: dial('large') }, { kind: 'digits', name: '', words: rest, turn: dial('small') }, { kind: 'digits', name: 'name', words: e.words, press: () => { e.place = naming ? null : 0 }, turn: (clicks) => { if (e.place === null) e.place = 0; e.words = spun(e.words, e.place, clicks, 10) } }, button('Save', save)]
  if (e.old) rows.push(button('Delete', () => open(u, 'erase', { tab: x.tab, at: 1, entry: { ...e } })))
  return {
    kind: 'form', title: e.old ? 'Edit User Frequency' : 'Add User Frequency', rows, legend: naming ? ['Position', 'Edit'] : ['Field', 'Adjust'],
    ...(naming ? { outer: (clicks: number) => { e.place = turn(e.place ?? 0, clicks, 10) } } : {}), keys: [{ words: 'Home', press: () => home(u) }, { words: 'Cancel', press: leave }],
  }
}
function erasing(u: Unit, s: Suite, x: Sheet): Page { // (3-25)
  const e = x.entry as Entry, which = band(x), done = () => { u.sheets = u.sheets.slice(0, 1); u.found.time = -Infinity; u.sheets[0].at = 0 }
  return { kind: 'ask', title: 'Confirm Delete', category: `Delete ${written(which, e.old?.frequency ?? e.frequency)}?`, legend: ['Field', 'Push Select'], rows: [button('Cancel', () => back(u)), button('Delete', () => { s.radio.own = s.radio.own.filter((o) => !(o.band === which && o.frequency === e.old?.frequency && o.name === e.old?.name)); done() }), button('Delete All Frequencies', () => open(u, 'purge', { tab: x.tab, at: 1 }))] }
}
function purging(u: Unit, s: Suite, x: Sheet): Page {
  const which = band(x)
  return { kind: 'window', title: `Delete all ${which.toUpperCase()} User Frequencies?`, legend: ['', ''], rows: [button('Delete All', () => { s.radio.own = s.radio.own.filter((o) => o.band !== which); u.sheets = u.sheets.slice(0, 1); u.sheets[0].at = 0; u.found.time = -Infinity }), button('Cancel', () => back(u))] }
}

// ---- the menu ----

const TABS = ['Display', 'Setup', 'System'] as const
function menu(u: Unit, s: Suite, x: Sheet): Page {
  const go = (name: string) => () => open(u, name), base = { title: '', tabs: TABS, outer: (clicks: number) => { x.tab = turn(x.tab, clicks, 3); x.at = 0 }, legend: ['Tab', 'Item'] as [string, string] }
  if (x.tab === 0) { // (2-16)
    const info = (name: string, to: Unit['info']): Row => button(name, () => { u.info = to; home(u) }, { chosen: u.info === to })
    // the course scale and the timer take the same place, so that one puts the other out (2-15)
    const shows = (name: string, to: Unit['shows']): Row => button(name, () => { u.shows = to; home(u, to === 'timer' ? 'timer' : to === 'course' && !external(s) && s.heard.nav2?.kind !== 'LOC' ? 'course' : 'com') }, { chosen: u.shows === to })
    const rows = [info('Off', 'off'), info('To', 'to'), info('From', 'from'), shows('Freq', 'frequency'), shows('CDI', 'course'), shows('TMR', 'timer')]
    return { ...base, kind: 'display', rows, inner: (clicks) => { x.at = turn(x.at, clicks, rows.length) } }
  }
  const rows = x.tab === 1
    ? [button('COM Settings', go('com')), button('Intercom', go('intercom')), button('ICS Settings', go('seats')), button('Softkey Settings', go('keys')), button('Units', go('units')), button('Bluetooth', go('wireless'))]
    : [button('Messages', go('messages')), button('Backlight', go('backlight')), button('Database', go('database')), button('System Info', go('information')), button('COM Status', go('status'))]
  return { ...base, kind: 'menu', rows, inner: (clicks) => { x.at = turn(x.at, clicks, rows.length) } }
}
function settings(u: Unit, s: Suite, x: Sheet): Page { // (3-2)
  const manual = u.threshold !== null
  return {
    kind: 'list', title: 'COM Settings', legend: ['Item', x.at ? 'Adjust' : manual ? 'Push Auto' : 'Push Manual'], rows: [
      { kind: 'level', name: 'COM Squelch', words: manual ? percent(u.threshold ?? 0) : 'Auto', share: manual ? (u.threshold ?? 0) : undefined, mark: 0.5, turn: manual ? (clicks) => { u.threshold = stepped(u.threshold ?? 0.5, clicks) } : () => { u.threshold = 0.5 }, press: () => { u.threshold = manual ? null : 0.5 } },
      choice('COM Spacing', [[8330, '8.33 kHz'], [25000, '25 kHz']] as const, s.radio.spacing, (v) => { s.radio.spacing = v }),
      choice('Sidetone Volume', [[false, 'Fixed+Offset'], [true, 'Link to COM']] as const, u.sidetone.linked, (v) => { u.sidetone.linked = v }),
      { kind: 'level', name: 'Sidetone Offset', words: percent(u.sidetone.offset), share: 0.5 + u.sidetone.offset * 2, turn: (clicks) => { u.sidetone.offset = stepped(u.sidetone.offset, clicks, -0.25, 0.25) }, press: () => { u.sidetone.offset = 0 } },
      enabled('3D COM', u.spatial.com, (v) => { u.spatial.com = v }), enabled('COM Mutes ICS', u.mutes.intercom, (v) => { u.mutes.intercom = v }), enabled('COM Mutes Music', u.mutes.music, (v) => { u.mutes.music = v }),
    ],
  }
}
const LEVEL = (share: number | null): string => (share === null ? 'AUTO' : percent(share))
function intercom(u: Unit): Page { // (7-3, 7-4)
  const quiet = (seat: 'pilot' | 'copilot'): Row => ({ kind: 'level', name: seat, words: LEVEL(u.intercom.squelch[seat]), turn: (clicks) => { const now = u.intercom.squelch[seat]; u.intercom.squelch[seat] = now === null ? (clicks > 0 ? 0 : null) : now === 0 && clicks < 0 ? null : stepped(now, clicks) }, press: () => { u.intercom.squelch[seat] = u.intercom.squelch[seat] === null ? 0.5 : null } })
  return { kind: 'intercom', title: 'Intercom', legend: ['Field', 'Adjust'], rows: [{ kind: 'level', name: 'Volume', words: percent(u.intercom.volume), turn: (clicks) => { u.intercom.volume = stepped(u.intercom.volume, clicks) }, press: () => { u.intercom.volume = 0.5 } }, quiet('pilot'), quiet('copilot'), { kind: 'toggle', name: 'NAV', lit: u.intercom.morse, press: () => { u.intercom.morse = !u.intercom.morse }, turn: (clicks) => { u.intercom.morse = clicks > 0 } }] }
}
const seats = (u: Unit): Page => ({ kind: 'list', title: 'Intercom Settings', legend: ['Item', 'Adjust'], rows: [enabled('3D Intercom', u.spatial.intercom, (v) => { u.spatial.intercom = v }), enabled('ICS Mutes Music', u.mutes.talk, (v) => { u.mutes.talk = v }), choice('Cockpit Noise', [['normal', 'Normal'], ['high', 'High']] as const, u.noise, (v) => { u.noise = v })] })
const keys = (u: Unit): Page => ({ kind: 'list', title: 'Softkey Settings', legend: ['Key', 'Adjust'], rows: [choice('Top Key', SHORTCUTS, u.keys[0], (v) => { u.keys[0] = v }), choice('Bottom Key', SHORTCUTS, u.keys[1], (v) => { u.keys[1] = v })] })
const units = (u: Unit): Page => ({ kind: 'list', title: 'Units', legend: ['Item', 'Adjust'], rows: [choice('Distance', [['nautical', 'Nautical Miles'], ['statute', 'Statute Miles'], ['metric', 'Kilometers']] as const, u.units.distance, (v) => { u.units.distance = v }), choice('NAV Angle', [['magnetic', 'Magnetic'], ['true', 'True']] as const, u.units.angle as 'magnetic' | 'true', (v) => { u.units.angle = v })] })
// wireless is the page for a telephone, with none about to be found (2-12 to 2-14).
function wireless(u: Unit): Page {
  const on = u.wireless.on, rows = [enabled('Interface', on, (v) => { u.wireless = { on: v, pairing: false } })]
  if (on) rows.push(button(u.wireless.pairing ? 'Stop Pairing' : 'Pair New Device', () => { u.wireless.pairing = !u.wireless.pairing }))
  return { kind: 'wireless', title: 'Bluetooth', legend: ['Item', 'Adjust'], rows, category: !on ? 'Bluetooth Disabled' : u.wireless.pairing ? 'Pairing Mode Activated\nGNC 215' : 'Device Not Connected' }
}
const backlight = (u: Unit): Page => ({ kind: 'list', title: 'Backlight', legend: ['Item', 'Adjust'], rows: [text('Source', 'Photocell'), text('Level', `${Math.round(u.light * 100)} %`), { kind: 'choice', name: 'Offset', words: `- ${decimals(u.offset * 100, 1)}% +`, turn: (clicks) => { u.offset = clamp(Math.round(u.offset * 200 + clicks) / 200, -0.5, 0.5) }, press: () => { u.offset = 0 } }] })
const STORES = ['Active', 'Stby', 'Update'] as const
function store(w: World, x: Sheet): Page { // (2-9 to 2-11)
  const source = w.database?.source
  const rows: Row[] = x.tab === 2 ? [button('Start DB Update', null)] : x.tab === 1 || !source ? [text('', 'No Valid Database')] : [text('Cycle:', cycle(source.effective)), text('Region:', '____'), text('Eff Date:', date(source.effective)), text('Exp Date:', date(source.expires)), ...source.origin.split(', ').map((line) => text('', line))]
  return { kind: 'record', title: 'Database Information', tabs: STORES, rows, legend: ['Tab', 'Scroll'], outer: (clicks) => { x.tab = turn(x.tab, clicks, 3); x.at = 0 }, inner: (clicks) => { x.at = turn(x.at, clicks, rows.length) } }
}
const information = (): Page => ({ kind: 'list', title: 'System Info', legend: ['Item', ''], rows: [text('Serial Number', '000000000'), text('System ID', '000000000000'), text('SW Version', '2.30')] })
const status = (): Page => ({ kind: 'list', title: 'COM Status', legend: ['', ''], rows: [text('RX Noise', '0'), text('TX Power', '10 W')] })
function notes(u: Unit, s: Suite, x: Sheet): Page { // (10-2)
  const all = messages(s, 'radio'), done = () => { read(s, 'radio'); back(u) }
  return { kind: 'notes', title: 'Messages', legend: ['', 'Scroll'], rows: all.map((m) => text('', m.words || m.title)), inner: (clicks) => { x.at = turn(x.at, clicks, all.length) }, keys: [{ words: 'Home', press: () => { read(s, 'radio'); home(u) } }, { words: all.length ? 'MSG' : 'Back', press: done }] }
}

// page is the page that is open, or null at home.
export function page(u: Unit, s: Suite, w: World): Page | null {
  const x = u.sheets[u.sheets.length - 1]
  if (!x) return null
  switch (x.name) {
    case 'find': return finding(u, s, w, x)
    case 'choose': return choosing(u, s, x)
    case 'form': return form(u, s, x)
    case 'erase': return erasing(u, s, x)
    case 'purge': return purging(u, s, x)
    case 'menu': return menu(u, s, x)
    case 'com': return settings(u, s, x)
    case 'intercom': return intercom(u)
    case 'seats': return seats(u)
    case 'keys': return keys(u)
    case 'units': return units(u)
    case 'wireless': return wireless(u)
    case 'backlight': return backlight(u)
    case 'database': return store(w, x)
    case 'information': return information()
    case 'status': return status()
    default: return notes(u, s, x)
  }
}
// PAGES is every page there is, by the names above.
export const PAGES = ['find', 'choose', 'form', 'erase', 'purge', 'menu', 'com', 'intercom', 'seats', 'keys', 'units', 'wireless', 'backlight', 'database', 'information', 'status', 'messages'] as const

// ---- the soft keys ----

function shortcut(u: Unit, which: 0 | 1): Soft | null { // (2-19)
  const nav = u.focus === 'nav' || (u.focus === 'volume')
  switch (u.keys[which]) {
    case 'find': return { words: nav ? 'Find\nNAV' : 'Find\nCOM', press: () => find(u, nav ? 'nav' : 'com') }
    case 'volume': return { words: 'NAV\nVOL', press: () => { u.focus = u.focus === 'volume' ? 'com' : 'volume' } }
    case 'intercom': return { words: 'ICS', press: () => open(u, 'intercom') }
    case 'talk': return { words: 'PTT', press: () => undefined, hold: (down) => { u.talking = down } }
    case 'blank': return null
  }
}
// soft is what the two keys beside the screen do now.
export function soft(u: Unit, s: Suite, w: World): [Soft | null, Soft | null] {
  const p = page(u, s, w), t = u.timer
  let out: [Soft | null, Soft | null]
  if (p) out = p.keys ?? [{ words: 'Home', press: () => home(u) }, { words: 'Back', press: () => back(u) }]
  else if (u.focus === 'timer') {
    out = t.digits !== null
      ? [{ words: 'Cancel', press: () => { t.digits = null; t.entry = t.start } }, { words: 'Start', press: () => { set(u); t.running = true } }]
      : [{ words: 'Reset', press: () => { Object.assign(t, { running: false, elapsed: 0, told: false }) } }, t.running ? { words: 'Stop', press: () => { t.running = false } } : { words: 'Start', press: () => { t.running = true } }]
  } else if (u.focus === 'course') out = [s.heard.nav2?.kind === 'VOR' ? { words: 'Direct\nCRS', press: () => direct(s) } : shortcut(u, 0), shortcut(u, 1)]
  else out = [shortcut(u, 0), shortcut(u, 1)]
  if (!p && messages(s, 'radio').length) out[1] = { words: 'MSG', press: () => open(u, 'messages') }
  return out
}
export const flashing = (s: Suite): boolean => unread(s, 'radio') && s.time % 1 >= 0.6
// set takes the countdown as it was dialled.
export function set(u: Unit): void { const t = u.timer; Object.assign(t, { start: t.entry, digits: null, elapsed: 0, told: false }) }
// direct sets the course straight to the station (4-11).
function direct(s: Suite): void {
  const h = s.heard.nav2
  if (h) s.course.nav2 = (Math.round(((h.radial + Math.PI - h.variation) * 180) / Math.PI) * Math.PI) / 180 % (2 * Math.PI)
}

// ---- the dual knob ----

const tuning = (u: Unit): 'com2' | 'nav2' | null => (u.focus === 'com' ? 'com2' : u.focus === 'nav' ? 'nav2' : null)
export function rotate(u: Unit, s: Suite, w: World, ring: 'outer' | 'inner', clicks: number, dial: (which: 'com2' | 'nav2', ring: 'large' | 'small', clicks: number) => void): void {
  const p = page(u, s, w), x = u.sheets[u.sheets.length - 1]
  if (p) {
    if (ring === 'outer') { if (p.outer) p.outer(clicks); else x.at = turn(x.at, clicks, p.rows.length) } else if (p.inner) p.inner(clicks); else p.rows[turn(x.at, 0, p.rows.length)]?.turn?.(clicks)
    return
  }
  const which = tuning(u), t = u.timer
  if (which) { if (!u.failed[which === 'com2' ? 'com' : 'nav']) dial(which, ring === 'outer' ? 'large' : 'small', clicks); u.turned = s.time } else if (u.focus === 'volume') s.radio.volume.nav2 = stepped(s.radio.volume.nav2, ring === 'outer' ? clicks * 10 : clicks) // (4-2)
  else if (u.focus === 'course') { if (!external(s)) s.course.nav2 = ((Math.round((s.course.nav2 * 180) / Math.PI) + (ring === 'outer' ? 10 : 1) * clicks + 720) % 360) * (Math.PI / 180) } else if (t.digits !== null) {
    if (ring === 'outer') t.digits = turn(t.digits, clicks, 3)
    else { const size = [3600, 60, 1][t.digits], most = t.digits === 0 ? 24 : 60, now = Math.floor(t.entry / size) % most; t.entry += (round(now, clicks, most) - now) * size }
  } else if (ring === 'outer') { if (idle(t)) t.down = clicks > 0 } else if (t.down && idle(t)) { t.digits = 1; t.entry = t.start; rotate(u, s, w, ring, clicks, dial) }
}
export function confirm(u: Unit, s: Suite, w: World): void {
  const p = page(u, s, w), x = u.sheets[u.sheets.length - 1]
  if (p) { if (p.press) p.press(); else { const row = p.rows[turn(x.at, 0, p.rows.length)]; if (row && !row.off) row.press?.() } return }
  if (u.focus === 'volume') { s.radio.morse.nav2 = !s.radio.morse.nav2; return } // the station's letters (4-2)
  if (u.focus === 'timer' && u.timer.digits !== null) { set(u); return }
  const order = around(u, s)
  u.focus = order[(order.indexOf(u.focus) + 1) % order.length]
}
// around is what a push of the knob goes round at home: the COM, the course or the timer where one is shown, and the NAV (1-18).
export const around = (u: Unit, s: Suite): Focus[] => ['com', ...(u.shows === 'timer' ? (['timer'] as const) : u.shows === 'course' && !external(s) && s.heard.nav2?.kind !== 'LOC' ? (['course'] as const) : []), 'nav']
