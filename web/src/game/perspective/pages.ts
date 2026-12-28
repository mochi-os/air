// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The touch controllers' pages, but for those about the route (route.ts): the
// three home screens, radios, maps' and displays' settings, systems,
// checklists, performance and utilities. After the pilot's guide
// (190-02955-03 Rev A), its captures and its order of buttons. A service that
// needs a subscription or a telephone is drawn as an aircraft without shows it.

import * as alerts from './alert'
import { ahead, burden, datum, degrees, FIELDS, hour } from './pane'
import { back, body, choices, choose, column, confirm, type Desk, go, last, number, pair, pane, type Screen, SCREENS, tab, tabs, tell, wrapped } from './desk'
import { type System } from './engine'
import { clamp, clock, decimals, far, FOOT, GALLON, INK, KNOT, MILE, POUND } from './paint'
import * as perform from './perform'
import * as radios from './radio'
import { key, type Layout, panel, slider, type Widget, words } from './touch'
import { type Chart, type Feature, finished, LAYOUTS, lists, minimum, navigate, observe, profile, proven, type Settings, split, type Timer, type Unit } from './unit'

const grid = (cols: readonly number[], rows: readonly number[], w: number, h: number, keys: readonly (Widget | null)[]): Widget[] => keys.flatMap((k, i) => (k ? [{ ...k, x: cols[i % cols.length], y: rows[Math.floor(i / cols.length)], w, h }] : []))
const tile = (name: string, icon: string, press: (() => void) | null, more: Partial<Widget> = {}): Widget => key(0, 0, 0, 0, name, press, { icon, size: 16, ...more })

// ---- the three homes ----

// show puts a feature on the pane being controlled; touched again, its settings open.
function show(x: Desk, feature: Feature, settings: string | null = null): void {
  const p = pane(x)
  if (p.feature === feature) { if (settings) go(x, settings); return }
  p.feature = feature
  p.pointer = p.marked = p.middle = null
  if (feature === 'traffic') p.chart.range = 6 * MILE
  else if (p.chart.range < 0.6 * MILE) p.chart.range = 25 * MILE
}
const flying = (x: Desk): Layout => {
  const now = pane(x).feature, on = (f: Feature) => ({ bright: now === f })
  const systems = ['status', 'engine', 'electrical', 'ice'].includes(now)
  return {
    title: 'MFW Home',
    widgets: [
      ...grid([22, 168, 314, 460], [38, 146, 254], 138, 102, [
        tile('Map', 'map', () => show(x, 'map', 'map settings'), on('map')), tile('Traffic', 'traffic', () => show(x, 'traffic', 'traffic settings'), on('traffic')),
        tile('SiriusXM Weather', 'weather', () => show(x, 'weather', 'weather settings'), on('weather')), tile('TAWS', 'terrain', () => show(x, 'terrain', 'terrain settings'), on('terrain')),
        tile('Flight Plan Information', 'times', () => show(x, 'plan', 'flight plan'), on('plan')), tile('Flight Plan', 'plan', () => go(x, 'flight plan')), tile('PROC', 'procedure', () => go(x, 'procedures')), tile('Charts', 'chart', null),
        tile('Aircraft Systems', 'systems', () => go(x, 'systems'), { bright: systems }), tile('Checklist', 'checklist', () => { show(x, 'checklist'); go(x, 'checklist') }, on('checklist')),
        tile('Services', 'services', () => go(x, 'services')), tile('Utilities', 'tools', () => go(x, 'utilities')),
      ]),
      ...grid([95, 241, 387], [362], 138, 102, [tile('PERF', 'performance', () => go(x, 'performance')), tile('Waypoint Info', 'waypoint', () => go(x, 'waypoints')), tile('Nearest', 'nearest', () => go(x, 'nearest'))]),
    ],
  }
}
const POINTED = [['Off', 'off'], ['NAV1', 'nav1'], ['NAV2', 'nav2'], ['GPS', 'gps'], ['Best Glide', 'glide'], ['WPT', 'fix']] as const
const primary = (x: Desk): Layout => {
  const u = x.u, n = u.navigator, held = n.suspended && n.observed === null, s = u.settings
  const bearing = (i: 0 | 1) => key(107 + i * 140, 148, 126, 104, `Bearing ${i + 1}`, () => choose(x, `Bearing ${i + 1}`, choices(POINTED, u.pointers[i], (v) => { u.pointers[i] = v })), { icon: i ? 'double' : 'bearing', value: POINTED.find((o) => o[1] === u.pointers[i])![0], size: 16 })
  return {
    title: 'PFW Home',
    widgets: [
      key(107, 39, 126, 104, 'Nav Source', () => navigate(u), { value: u.source.toUpperCase() }),
      key(247, 39, 126, 104, held ? 'SUSP' : 'OBS', u.source !== 'gps' || n.active === null ? null : () => observe(u), { icon: 'rose', lamp: held || n.observed !== null }), bearing(0), bearing(1),
      panel(387, 39, 124, 213), words(449, 56, 'Scroll CAS', 15, { align: 'center' }), key(395, 72, 108, 84, 'Up', null, { icon: 'up', size: 14 }), key(395, 162, 108, 84, 'Down', null, { icon: 'down', size: 14 }),
      ...grid([35, 175, 315, 455], [258], 128, 104, [tile('Speed Bugs', 'bugs', () => go(x, 'speed bugs')), tile('Timers', 'timer', () => go(x, 'timers')), tile('Minimums', 'minimums', () => go(x, 'minimums')), tile('Traffic Map', 'rose', () => { s.layout = s.layout === 'inset traffic' ? 'off' : 'inset traffic' }, { lamp: s.layout === 'inset traffic', off: u.split })]),
      ...grid([107, 247, 387], [366], 126, 104, [tile('PFD Map Settings', 'mapped', () => go(x, 'primary map')), tile('Sensors', 'sensors', () => go(x, 'primary sensors')), tile('PFD Settings', 'display', () => go(x, 'primary settings'))]),
    ],
  }
}
const say = (u: Unit, set: radios.Set, which: 'active' | 'standby') => radios.spoken(u.radio.tuned[set][which], u.radio.spacing, set[0] === 'n' ? 'nav' : 'com')
// dialled is what has been typed of a frequency, its point in place.
const dialled = (t: string): string => { const all = t.length > 3 ? `${t.slice(0, 3)}.${t.slice(3)}` : t; return `${all}${'_'.repeat(Math.max(0, 6 - all.length))}` }
export function dial(x: Desk, digit: string): void {
  const e = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false })
  if (e.fresh) e.text = ''
  e.fresh = e.refused = false
  if (e.text.length < (x.u.radio.spacing === 8330 ? 6 : 5)) e.text += digit
}
// tune takes the figures typed, or what is in standby where none are, into a radio.
export function tune(x: Desk, set: radios.Set, where: 'active' | 'standby'): boolean {
  const e = x.c.entry, r = x.u.radio, kind = set[0] === 'n' ? 'nav' : 'com'
  if (!e || e.fresh || !e.text) { if (where === 'active') radios.swap(r, set); return true }
  const n = radios.typed(kind, e.text, r.spacing)
  if (n === null) { e.refused = true; return false }
  radios.put(r, set, where, n)
  x.c.entry = null
  return true
}
const digits = (left: number, topmost: number, step: number, down: number, size: number, press: (d: string) => void, most = 9): Widget[] =>
  Array.from({ length: 10 }, (_, i) => { const n = (i + 1) % 10, col = i === 9 ? 1 : i % 3; return { kind: 'round', x: left + col * step, y: topmost + Math.floor(i / 3) * down, w: size, h: size, words: String(n), off: n > most, press: () => press(String(n)) } as Widget })
const radio = (x: Desk): Layout => {
  const u = x.u, r = u.radio, out: Widget[] = [], six = (i: number) => 38 + i * 72.5
  const coded = { standby: 'STBY', on: 'ON', altitude: u.flight.grounded ? 'GND' : 'ALT' }[r.mode], ident = radios.identifying(r, u.time)
  out.push(key(8, six(0), 94, 68, 'XPDR IDENT', r.mode === 'standby' ? null : () => radios.identify(r, u.time), { size: 16, ink: ident ? INK.bright : INK.white }))
  out.push(key(8, six(1), 94, 68, coded, () => go(x, 'transponder'), { value: r.code, size: 15, tint: r.mode === 'standby' || u.flight.grounded ? INK.white : INK.bright }))
  const mine = x.side === 0 ? 'pilot' : 'copilot'
  out.push(key(8, six(2), 94, 68, `${x.side ? 'Copilot' : 'Pilot'} Isolate`, () => { const v = !(r.links.copilot || r.links[x.side ? 'cabin' : 'passengers']); r.links.copilot = v; r.links[x.side ? 'cabin' : 'passengers'] = v }, { size: 15, lamp: !r.links.copilot && !r.links[x.side ? 'cabin' : 'passengers'] }))
  out.push(key(8, six(3), 94, 68, `${x.side ? 'Copilot' : 'Pilot'} Music 1`, () => radios.listen(r, 'music'), { size: 15, lamp: r.heard.music }))
  out.push(key(8, six(4), 94, 68, 'Intercom', () => go(x, 'intercom', { about: mine }), { size: 16 }), key(8, six(5), 94, 68, 'Audio & Radios', () => go(x, 'audio'), { size: 16 }))
  const station = (set: 'com1' | 'com2', y: number) => {
    const typing = r.tuning === set && x.c.entry && !x.c.entry.fresh
    out.push(panel(108, y, 148, 126, { bright: r.tuning === set }), key(112, y + 4, 140, 56, set.toUpperCase(), () => { r.tuning = set; go(x, 'find frequency', { about: set }) }, { size: 13, large: 23, value: u.time - x.c.volume < 2 && r.tuning === set ? `${Math.round(r.volume[set] * 100)}%` : say(u, set, 'active'), tint: r.talk === set ? INK.bright : INK.white }))
    out.push(key(112, y + 65, 140, 57, 'STBY', () => { r.tuning = set; x.c.entry = null }, { size: 13, large: 23, value: typing ? dialled(x.c.entry!.text) : say(u, set, 'standby'), tint: typing && x.c.entry!.refused ? INK.amber : r.tuning === set ? INK.cyan : INK.white, bright: r.tuning === set }))
  }
  station('com1', 38)
  station('com2', 346)
  for (const [i, name] of ['MIC', 'MON'].entries()) {
    const talking = (set: 'com1' | 'com2') => (i ? r.heard[set] : r.talk === set)
    out.push(panel(108, 170 + i * 87, 148, 84))
    for (const [j, set] of (['com1', 'com2'] as const).entries()) out.push(key(112 + j * 71, 174 + i * 87, 69, 76, `${name}\n${j + 1}`, i ? () => radios.listen(r, set) : () => radios.speak(r, set), { size: 16, lamp: talking(set), off: i > 0 && r.talk === set ? false : undefined }))
  }
  out.push(key(268, 38, 100, 72, 'Find', () => go(x, 'find frequency', { about: r.tuning }), { icon: 'find', size: 16 }), key(508, 38, 100, 72, 'BKSP', () => { const e = x.c.entry; if (e) e.text = e.text.slice(0, -1) }, { icon: 'erase', size: 16 }))
  out.push(...digits(286, 112, 108, 91, 88, (d) => dial(x, d)))
  out.push(key(268, 398, 100, 74, 'Play', null, { icon: 'play', size: 16 }), key(508, 398, 100, 74, 'XFER', () => { tune(x, r.tuning, 'active') }, { icon: 'swap', size: 16 }))
  const typing = !!x.c.entry && !x.c.entry.fresh
  return { title: 'NAV / COM Home', widgets: out, enter: typing ? { words: 'Enter', press: () => { tune(x, r.tuning, 'standby') } } : undefined, cancel: typing }
}

// ---- radios ----

const USE: Record<string, string> = { ATIS: 'ATIS', TOWER: 'TOWER', GROUND: 'GROUND', CTAF: 'CTAF', UNICOM: 'UNICOM', APPROACH: 'APPROACH', DEPARTURE: 'DEPARTURE', CLEARANCE: 'CLEARANCE', ASOS: 'ASOS', AWOS: 'AWOS', ILS: 'ILS' }
SCREENS.transponder = (x) => {
  const r = x.u.radio, e = x.c.entry, typed = e && !e.fresh ? e.text : null, mode = (m: typeof r.mode, words_: string, i: number) => key(20, 50 + i * 84, 130, 76, words_, () => { r.mode = m }, { lamp: r.mode === m, size: 18 })
  const accept = (): void => { if (typed !== null && radios.squawk(r, typed)) back(x); else if (e) e.refused = true }
  return {
    title: 'Transponder', cancel: typed !== null, enter: { words: 'Enter', press: typed === null ? null : accept },
    widgets: [mode('altitude', 'Altitude Reporting', 0), mode('on', 'On', 1), mode('standby', 'Standby', 2), key(20, 310, 130, 72, 'VFR', () => { r.code = radios.VFR; x.c.entry = null }, { value: radios.VFR }), key(20, 392, 130, 76, 'IDENT', r.mode === 'standby' ? null : () => radios.identify(r, x.u.time), { lamp: radios.identifying(r, x.u.time) }),
      panel(230, 42, 200, 46, { tint: '#5b6266' }), words(330, 65, (typed ?? r.code).padEnd(4, '_').split('').join(' '), 27, { align: 'center', ink: e?.refused ? INK.amber : INK.cyan }), key(500, 40, 104, 66, 'BKSP', () => { if (e) e.text = e.text.slice(0, -1) }, { icon: 'erase', size: 16 }),
      ...digits(200, 98, 100, 93, 86, (d) => { const n = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false }); if (n.fresh) n.text = ''; n.fresh = n.refused = false; if (n.text.length < 4) n.text += d }, 7)],
  }
}
const SOURCES: readonly (readonly [string, radios.Source])[] = [['COM1', 'com1'], ['COM2', 'com2'], ['NAV1', 'nav1'], ['NAV2', 'nav2'], ['DME', 'dme'], ['Marker', 'marker'], ['Recorder', 'recorder'], ['Music', 'music'], ['Speaker', 'speaker'], ['Clicks', 'clicks']]
SCREENS.audio = (x) => {
  const u = x.u, r = u.radio
  const rows = SOURCES.map(([name, source], i) => ({
    high: 74, widgets: (y: number): Widget[] => {
      const set = source.startsWith('com') || source.startsWith('nav') ? (source as radios.Set) : null, picked = x.c.row === i
      const out: Widget[] = [...(picked ? [panel(2, y + 1, 584, 72, { bright: true })] : [])]
      if (source === 'com1' || source === 'com2') out.push(key(8, y + 6, 78, 62, name, () => { x.c.row = i; r.tuning = source; radios.listen(r, source) }, { size: 15, lamp: r.heard[source] }), key(90, y + 6, 70, 62, 'MIC', () => { x.c.row = i; radios.speak(r, source) }, { size: 15, lamp: r.talk === source }))
      else out.push(key(8, y + 6, 152, 62, name, () => { x.c.row = i; if (set) r.tuning = set; radios.listen(r, source) }, { size: 16, lamp: r.heard[source] }))
      out.push(slider(168, y + 6, 206, 62, r.volume[source], (s) => { x.c.row = i; r.volume[source] = Math.round(s * 100) / 100 }))
      if (set) out.push(key(382, y + 6, 196, 62, '', () => { x.c.row = i; r.tuning = set; go(x, 'frequency', { about: set }) }, { size: 13, large: 20, value: say(u, set, 'active'), under: say(u, set, 'standby'), tint: r.talk === set ? INK.bright : INK.white }))
      else if (source === 'dme') out.push(key(382, y + 6, 196, 62, r.ranging.toUpperCase(), () => choose(x, 'DME Tuning', choices([['NAV1', 'nav1'], ['NAV2', 'nav2'], ['HOLD', 'hold']] as const, r.ranging, (v) => radios.pair(r, v))), { size: 15, value: decimals(r.paired / 1e6, 2), tint: INK.white }))
      else if (source === 'marker') out.push(key(382, y + 6, 196, 62, 'High Sense', () => { r.sensitive = !r.sensitive }, { size: 16, lamp: r.sensitive }))
      else if (source === 'music') out.push(key(382, y + 6, 196, 62, 'Mute Settings', () => go(x, 'mute'), { size: 16 }))
      return out
    },
  }))
  const names = ['Pilot', 'Copilot', 'Pass']
  return { title: 'Audio & Radios', widgets: [...names.map((n, i) => ({ kind: 'tab', x: 8 + i * 112, y: 36, w: 108, h: 48, words: n, chosen: tab(x, 'audio', names) === n, press: () => { x.c.tab.audio = n } }) as Widget), body(6, 86, 604, 388), words(272, 98, 'Volume', 14, { align: 'center' }), words(486, 98, 'Control', 14, { align: 'center' })], list: column('audio', 12, 108, 592, 362, rows) }
}
SCREENS.mute = (x) => ({ title: 'Music Mute Settings', widgets: [panel(80, 100, 456, 250), ...(['Intercom', 'Radio Inputs', 'Aural Alerts'] as const).map((n, i) => key(110 + (i % 2) * 206, 130 + Math.floor(i / 2) * 106, 190, 92, n, () => { x.c.tab[`mute ${n}`] = x.c.tab[`mute ${n}`] === 'off' ? 'on' : 'off' }, { lamp: x.c.tab[`mute ${n}`] !== 'off' }))] })
SCREENS.intercom = (x) => {
  const r = x.u.radio, seat = (name: string, source: 'pilot' | 'copilot' | 'passengers', px: number, py: number) => key(px, py, 130, 110, `${name} Volume`, () => go(x, 'volume', { about: source }), { icon: 'person', size: 16 })
  const link = (which: keyof typeof r.links, name: string, px: number, py: number) => key(px, py, 180, 58, name, () => { r.links[which] = !r.links[which] }, { lamp: r.links[which], size: 15 })
  return { title: 'Intercom', widgets: [seat('Pilot', 'pilot', 40, 60), seat('Copilot', 'copilot', 446, 60), seat('Pass', 'passengers', 243, 340), link('copilot', 'Pilot – Copilot', 218, 86), link('passengers', 'Pilot – Pass', 40, 236), link('cabin', 'Copilot – Pass', 396, 236)] }
}
SCREENS.volume = (x, p) => {
  const r = x.u.radio, s = p.about as radios.Source
  return { title: `${{ pilot: 'Pilot', copilot: 'Copilot', passengers: 'Pass' }[s as 'pilot']} Intercom Settings`, widgets: [panel(100, 90, 416, 300), words(308, 120, 'Volume', 19, { align: 'center' }), slider(140, 144, 336, 72, r.volume[s], (v) => { r.volume[s] = Math.round(v * 100) / 100 }), words(308, 254, 'Squelch', 19, { align: 'center' }), key(238, 280, 140, 72, 'Auto', () => { x.c.tab[`squelch ${s}`] = x.c.tab[`squelch ${s}`] === 'off' ? 'on' : 'off' }, { lamp: x.c.tab[`squelch ${s}`] !== 'off' })] }
}
// a radio's keypad
SCREENS.frequency = (x, p) => {
  const set = p.about as radios.Set, u = x.u, e = x.c.entry, typing = !!e && !e.fresh
  return {
    title: `${set.toUpperCase()} Frequency`, cancel: true, enter: { words: 'Enter', press: () => { if (tune(x, set, 'standby')) back(x) } },
    widgets: [key(14, 40, 130, 74, 'Active', () => { radios.swap(u.radio, set) }, { value: say(u, set, 'active'), tint: INK.bright, size: 15 }), key(14, 120, 130, 74, 'Find', () => go(x, 'find frequency', { about: set }), { icon: 'find' }), key(14, 394, 130, 76, 'XFER', () => { if (tune(x, set, 'active')) back(x) }, { icon: 'swap' }),
      panel(210, 42, 220, 46, { tint: '#5b6266' }), words(320, 65, typing ? dialled(e!.text) : say(u, set, 'standby'), 27, { align: 'center', ink: e?.refused ? INK.amber : INK.cyan }), key(500, 40, 104, 66, 'BKSP', () => { if (e) e.text = e.text.slice(0, -1) }, { icon: 'erase', size: 16 }), ...digits(182, 98, 100, 93, 86, (d) => dial(x, d))],
  }
}
interface Found { name: string; frequency: number }
const airports = (x: Desk, which: string): Found[] => {
  const n = x.u.navigator.plan, base = x.w.database, field = which === 'Dest' ? [n.destination] : which === 'Flight Plan' ? [n.origin, n.destination] : (base?.nearest(x.u.flight.place, ['airport'], 5) ?? []).map((f) => f.record)
  return field.flatMap((a) => (a && 'frequencies' in a ? a.frequencies.map((f) => ({ name: `${a.identifier} ${USE[f.use] ?? f.use}${f.name && f.use === 'ILS' ? ` ${f.name}` : ''}`, frequency: Math.round(f.value * 1e6) })) : []))
}
SCREENS['find frequency'] = (x, p) => {
  const set = p.about as radios.Set, r = x.u.radio, kind = set[0] === 'n' ? 'nav' : 'com', names = ['Recent', 'Nearest', 'Dest', 'Flight Plan', 'Favorite'], now = tab(x, 'find frequency', names)
  const fits = (f: Found) => radios.legal(kind, f.frequency, r.spacing) || radios.legal(kind, f.frequency, 8330)
  const beacons = kind === 'nav' && now === 'Nearest' ? (x.w.database?.nearest(x.u.flight.place, ['vor'], 10) ?? []).map((f) => ({ name: f.record.identifier, frequency: Math.round((f.record as { frequency: number }).frequency * 1e6) })) : []
  const list: Found[] = now === 'Recent' ? r.recent.filter((s) => s.band === kind) : now === 'Favorite' ? r.favourites.filter((s) => s.band === kind) : [...beacons, ...airports(x, now).filter(fits)]
  const rows = list.map((f) => ({ high: 68, widgets: (y: number): Widget[] => [key(6, y + 3, now === 'Favorite' ? 390 : 462, 62, f.name || '', () => go(x, 'load frequency', { about: set, key: f.frequency, choices: [{ words: f.name, press: () => undefined }] }), { value: radios.spoken(f.frequency, r.spacing, kind), size: 15 }), ...(now === 'Favorite' ? [key(402, y + 3, 66, 62, '✕', () => { r.favourites = r.favourites.filter((s) => s !== f) }, { size: 24 })] : [])] }))
  return { title: `Find ${set.toUpperCase()} Frequency`, widgets: [...tabs(x, 'find frequency', names), body(108, 36, 502, 438), ...(rows.length ? [] : [words(360, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column(`frequencies ${now}`, 118, 42, 484, 426, rows) }
}
SCREENS['load frequency'] = (x, p) => {
  const r = x.u.radio, set = p.about as radios.Set, kind = set[0] === 'n' ? 'nav' : 'com', f = p.key!, name = p.choices?.[0]?.words ?? ''
  const load = (s: radios.Set, where: 'active' | 'standby') => () => { radios.put(r, s, where, f, name); back(x); if (last(x)?.name === 'find frequency') back(x) }
  const known = r.favourites.some((s) => s.band === kind && s.frequency === f)
  return {
    title: 'Load Frequency', widgets: [panel(60, 44, 496, 424), words(308, 72, `Load ${radios.spoken(f, r.spacing, kind)} ${name} to:`, 18, { align: 'center' }), ...([1, 2] as const).flatMap((n) => { const s = `${kind}${n}` as radios.Set, at = 90 + (n - 1) * 226; return [panel(at, 100, 210, 240), words(at + 105, 122, s.toUpperCase(), 17, { align: 'center' }), key(at + 30, 144, 150, 86, 'Active', load(s, 'active'), { icon: 'swap' }), key(at + 30, 242, 150, 86, 'Standby', load(s, 'standby'))] }),
      key(90, 356, 150, 90, `Monitor ${set.toUpperCase()}`, () => { r.heard[set] = true; back(x) }), key(252, 356, 274, 90, known ? 'Remove from Favorites' : 'Add to Favorites', () => { r.favourites = known ? r.favourites.filter((s) => !(s.band === kind && s.frequency === f)) : [...r.favourites, { band: kind, frequency: f, name }] }, { icon: 'star' })],
  }
}

// ---- maps ----

const span = (m: number): string => (m < 0.4 * MILE ? `${Math.round(m / FOOT)}FT` : `${Number(decimals(m / MILE, 2))}NM`)
const NEAR = [1.5, 2.5, 5, 7.5, 10, 15, 25, 50, 75, 100, 150, 250, 500, 1000].map((m) => m * MILE)
const ranges = (x: Desk, name: string, now: number, set: (m: number) => void): void => choose(x, `${name} Range`, choices(NEAR.map((m) => [span(m), m] as const), NEAR.find((m) => Math.abs(m - now) < 1) ?? now, set))
type Shown = keyof Chart['shown']
const ORIENT = [['Heading Up', 'heading'], ['Track Up', 'track'], ['North Up', 'north']] as const
const TERRAIN = [['Off', 'off'], ['Absolute', 'absolute'], ['Relative', 'relative'], ['Absolute + Relative', 'both']] as const
const INSETS = [['Off', 'off'], ['VSD', 'profile'], ['Flight Plan Text', 'plan'], ['Flight Plan Progress', 'progress']] as const
const ALONG = [['Auto', 'automatic'], ['Flight Plan', 'plan'], ['Track', 'track']] as const
// setting is a row: a switch or a value on the left, and what more there is to set of it on the right.
interface Row { name: string; lamp?: boolean; value?: string; press: (() => void) | null; more?: { words: string; press: (() => void) | null } }
const setting = (rows: readonly Row[]) => rows.map((r) => ({ high: 80, widgets: (y: number): Widget[] => [key(6, y + 4, r.more ? 180 : 356, 72, r.name, r.press, { lamp: r.lamp, value: r.value, size: 16 }), ...(r.more ? [key(192, y + 4, 170, 72, '', r.more.press, { value: r.more.words })] : [])] }))
function mapped(x: Desk, h: Chart, title: string, name: string): Layout {
  const own = name === 'primary map', names = own ? ['Sensor', 'Aviation', 'Land', 'Other'] : ['Sensor', 'Inset Window', 'Aviation', 'Land', 'Other'], now = tab(x, name, names)
  const bare = own && !['inset', 'rose'].includes(x.u.settings.layout) // no map yet to lay anything on
  const layer = (label: string, l: Shown): Row => ({ name: label, lamp: !!h.shown[l], press: () => { h.shown[l] = !h.shown[l] }, more: { words: span(h.reach[l] ?? 1000 * MILE), press: () => ranges(x, label, h.reach[l] ?? 1000 * MILE, (m) => { h.reach[l] = m }) } })
  const toggle = (label: string, l: Shown): Row => ({ name: label, lamp: !!h.shown[l], press: () => { h.shown[l] = !h.shown[l] } })
  const none = (label: string): Row => ({ name: label, lamp: false, press: null })
  const rows: Record<string, Row[]> = {
    Sensor: [{ name: 'Traffic', lamp: h.shown.traffic, press: () => { h.shown.traffic = !h.shown.traffic }, more: { words: 'Settings', press: () => go(x, 'traffic settings') } }, { name: 'Terrain', value: TERRAIN.find((t) => t[1] === h.terrain)![0], press: () => choose(x, 'Map Terrain Displayed', choices(TERRAIN, h.terrain, (v) => { h.terrain = v })), more: { words: 'Settings', press: () => go(x, 'terrain settings') } }, none('Graphical METARs'), none('NEXRAD'), none('Datalink Lightning')],
    'Inset Window': [{ name: 'Inset Window', value: INSETS.find((i) => i[1] === h.inset)![0], press: () => choose(x, 'Inset Window', choices(INSETS, h.inset, (v) => { h.inset = v })) }, { name: 'VSD Mode', value: ALONG.find((i) => i[1] === h.along)![0], press: h.inset === 'profile' ? () => choose(x, 'VSD Mode', choices(ALONG, h.along, (v) => { h.along = v })) : null }],
    Aviation: [layer('Airways', 'airways'), layer('Airspaces', 'airspaces'), { name: 'Airports', lamp: h.shown.large || h.shown.medium || h.shown.small, press: () => { const v = !(h.shown.large || h.shown.medium || h.shown.small); h.shown.large = h.shown.medium = h.shown.small = v }, more: { words: 'Settings', press: () => choose(x, 'Airport Settings', ([['Large Airport', 'large'], ['Medium Airport', 'medium'], ['Small Airport', 'small'], ['Heliport', 'heliport']] as const).map(([n, l]) => ({ words: n, value: span(h.reach[l] ?? 0), press: () => ranges(x, n, h.reach[l] ?? 0, (m) => { h.reach[l] = m; h.shown[l] = true }) }))) } },
      layer('VOR', 'vor'), layer('INT', 'fix'), layer('NDB', 'ndb'), layer('Runways', 'runways'), toggle('Missed Approach', 'missed'), none('SafeTaxi')],
    Land: [layer('Point Obstacles', 'obstacles'), layer('Wire Obstacles', 'lines'), none('Roads'), none('Railroad'), none('Cities'), none('State/Province')],
    Other: [{ name: 'Auto Zoom', lamp: h.automatic, press: () => { h.automatic = !h.automatic; h.held = null }, more: { words: 'Settings', press: () => go(x, 'zoom settings') } }, { name: 'North Up Above', lamp: h.above !== null, press: () => { h.above = h.above === null ? 1000 * MILE : null }, more: { words: span(h.above ?? 1000 * MILE), press: () => ranges(x, 'North Up Above', h.above ?? 1000 * MILE, (m) => { h.above = m }) } },
      { name: 'Track Vector', lamp: h.shown.vector, press: () => { h.shown.vector = !h.shown.vector }, more: { words: h.vector < 120 ? `${h.vector} seconds` : `${h.vector / 60} minutes`, press: () => choose(x, 'Track Vector', choices([['30 seconds', 30], ['60 seconds', 60], ['2 minutes', 120], ['5 minutes', 300], ['10 minutes', 600], ['20 minutes', 1200]] as const, h.vector as 60, (v) => { h.vector = v })) } },
      toggle('Wind Vector', 'wind'), toggle('Field of View', 'sight'), layer('LAT/LON Lines', 'grid'), toggle('Fuel RNG (RSV)', 'fuel'), toggle('Glide Range Ring', 'glide'), toggle('SEL ALT Arc', 'intercept')],
  }
  return {
    title, widgets: [
      key(8, 40, 128, 84, 'Orientation', () => choose(x, 'Map Orientation', choices(ORIENT, h.up, (v) => { h.up = v })), { value: ORIENT.find((o) => o[1] === h.up)![0] }),
      own ? key(8, 130, 128, 84, 'Layout', () => choose(x, 'PFD Map Layout', choices(LAYOUTS.filter(([, v]) => !x.u.split || !v.startsWith('inset')), x.u.settings.layout, (v) => { x.u.settings.layout = v })), { value: LAYOUTS.find((l) => l[1] === x.u.settings.layout)![0], off: x.u.split || x.u.backup }) : key(8, 130, 128, 84, 'Map Sync', () => choose(x, 'Map Sync', choices([['Off', 'off'], ['Onside', 'onside'], ['All', 'all']] as const, (x.c.tab.sync ?? 'off') as 'off', (v) => { x.c.tab.sync = v; if (v !== 'off') for (const q of x.u.panes) if (v === 'all' || q !== x.u.panes[0]) q.chart = { ...q.chart, up: h.up, range: h.range, detail: h.detail } })), { value: { off: 'Off', onside: 'Onside', all: 'All' }[x.c.tab.sync ?? 'off'] ?? 'Off' }),
      key(8, 220, 128, 110, 'Map Detail', () => go(x, 'detail', { about: name }), { value: ['Most', 'DCLTR 1', 'DCLTR 2', 'Least'][h.detail] }),
      ...tabs(x, name, names, 142, 90, 38, 82), body(234, 36, 376, 438),
    ], list: column(`${name} ${now}`, 238, 40, 368, 430, setting(bare ? rows[now].map((r) => ({ ...r, press: null, more: r.more && { ...r.more, press: null } })) : rows[now])),
  }
}
SCREENS['zoom settings'] = (x) => {
  const s = x.u.settings.zoom, row = (i: number, name: string, k: 'most' | 'least' | 'hold', most: number) => key(108, 70 + i * 110, 400, 96, name, () => number(x, name, s[k], 'MIN', 3, [0, most], (n) => { s[k] = n }), { value: `${s[k]} MIN`, size: 18 })
  return { title: 'Auto Zoom Settings', widgets: [row(0, 'Auto Zoom Max Look Fwd', 'most', 999), row(1, 'Auto Zoom Min Look Fwd', 'least', 99), row(2, 'Auto Zoom Time Out', 'hold', 99)] }
}
SCREENS['map settings'] = (x) => mapped(x, pane(x).chart, 'Map Settings', 'map settings')
SCREENS['primary map'] = (x) => mapped(x, x.u.inset.chart, 'PFD Map Settings', 'primary map')
SCREENS.detail = (x, p) => {
  const h = p.about === 'primary map' ? x.u.inset.chart : pane(x).chart, set = (n: number) => { h.detail = clamp(n, 0, 3) as Chart['detail'] }
  return { title: 'Map Detail Settings', widgets: [panel(218, 40, 180, 430), key(238, 50, 140, 70, '', h.detail > 0 ? () => set(h.detail - 1) : null, { icon: 'up' }), words(308, 142, 'Most', 18, { align: 'center' }), panel(278, 160, 60, 200), ...[0, 1, 2, 3].map((n) => key(280, 162 + n * 49, 56, 47, '', () => set(n), { chosen: h.detail === n })), words(308, 378, 'Least', 18, { align: 'center' }), key(238, 394, 140, 70, '', h.detail < 3 ? () => set(h.detail + 1) : null, { icon: 'down' })] }
}
SCREENS['traffic settings'] = (x) => {
  const s = x.u.settings
  const HEIGHT = [['Unrestricted', 'all'], ['Above', 'above'], ['Normal', 'normal'], ['Below', 'below']] as const, MOTION = [['Absolute', 'absolute'], ['Relative', 'relative'], ['Off', 'none']] as const
  return { title: 'Traffic Settings', widgets: [
    panel(20, 44, 280, 110), words(160, 62, 'TAS Mode', 16, { align: 'center' }), key(30, 76, 126, 70, 'Operate', () => { s.standby = false }, { lamp: !s.standby }), key(164, 76, 126, 70, 'Standby', () => { s.standby = true }, { lamp: s.standby }),
    key(316, 44, 280, 52, 'ADS-B Display', () => { x.c.tab.broadcast = x.c.tab.broadcast === 'off' ? 'on' : 'off' }, { lamp: x.c.tab.broadcast !== 'off' }), key(316, 102, 280, 52, 'Test', s.standby ? () => x.u.sounds.push({ say: 'Traffic system test passed' }) : null),
    key(20, 170, 280, 84, 'Altitude Range', () => choose(x, 'Altitude Range', choices(HEIGHT, s.height, (v) => { s.height = v })), { value: HEIGHT.find((h) => h[1] === s.height)![0] }), key(316, 170, 280, 84, 'Motion Vector', () => choose(x, 'Motion Vector', choices(MOTION, s.motion, (v) => { s.motion = v })), { value: MOTION.find((h) => h[1] === s.motion)![0] }),
    key(20, 270, 280, 84, 'ADS-B Status', () => go(x, 'broadcast')), key(316, 270, 280, 84, 'Flight ID', () => tell(x, x.u.name), { value: x.u.name }),
    key(20, 370, 280, 84, 'Target Selection', () => { x.u.target = { on: !x.u.target.on, name: null } }, { lamp: x.u.target.on }),
  ] }
}
SCREENS.broadcast = (x) => ({ title: 'ADS-B Status', widgets: [body(60, 50, 496, 330), ...([['Traffic Application', 'On'], ['Airborne', x.u.flight.grounded ? 'Surface' : 'On'], ['ADS-B In', 'Available'], ['Targets', String(x.u.contacts.length)], ['Flight ID', x.u.name]] as const).flatMap(([n, v], i) => [words(90, 90 + i * 58, n, 19), words(526, 90 + i * 58, v, 20, { align: 'right', ink: INK.cyan })])] })
SCREENS['terrain settings'] = (x) => {
  const s = x.u.settings, h = pane(x).chart
  return { title: 'TAWS Settings', widgets: [key(108, 60, 400, 90, 'TAWS Inhibit', () => { s.quiet = !s.quiet }, { lamp: s.quiet }), key(108, 166, 400, 90, 'Show Aviation Data', () => { h.shown.plan = !h.shown.plan }, { lamp: h.shown.plan }), key(108, 272, 400, 90, 'TAWS Test', x.u.flight.speed < 30 * KNOT ? () => proven(x.u) : null, { lamp: x.u.terrain.state === 'test' })] }
}
SCREENS['approach settings'] = (x) => {
  const q = x.u.settings.settled, called = x.u.unsettled?.words ?? '', glide = q.glide || called.startsWith('GLIDE')
  return { title: 'Stabilized APPR Settings', widgets: [
    panel(40, 48, 536, 180), words(308, 74, 'Stabilized Approach Wind Data', 18, { align: 'center' }), ...['APT', 'Time', 'Wind', 'METAR\nBRG/DIS'].flatMap((n, i) => [words(110 + i * 132, 118, n, 16, { align: 'center' }), words(110 + i * 132, 182, ['_____', '__:__UTC', '___°/__KT', '___°/__NM'][i], 16, { align: 'center' })]),
    key(218, 250, 180, 82, 'Wind Inhibit', () => { q.wind = !q.wind }, { lamp: q.wind }), key(60, 356, 230, 82, 'Flap Override', () => { q.flaps = !q.flaps }, { lamp: q.flaps }), key(326, 356, 230, 82, 'GS/GP Inhibit', glide ? () => { q.glide = !q.glide } : null, { lamp: q.glide }),
  ] }
}
SCREENS['weather settings'] = (x) => ({ title: 'SiriusXM Weather Settings', widgets: [...['NEXRAD', 'Radar Coverage', 'Echo Tops', 'Cloud Tops', 'Datalink Lightning', 'Storm Cell Movement', 'SIGMETs', 'AIRMETs', 'METARs', 'Freezing Level', 'Winds Aloft', 'Icing Potential'].map((n, i) => key(14 + (i % 3) * 198, 44 + Math.floor(i / 3) * 88, 192, 82, n, null, { lamp: false })), key(14, 400, 588, 68, 'SiriusXM Info', () => go(x, 'subscription'))] })

// ---- systems, checklists, performance ----

const PAGES: readonly (readonly [string, System])[] = [['Status & Info', 'status'], ['Engine & Fuel', 'engine'], ['Electrical Power', 'electrical'], ['Ice Protection', 'ice']]
SCREENS.systems = (x) => ({ title: 'Aircraft Systems', widgets: PAGES.map(([n, s], i) => key(60 + (i % 2) * 256, 90 + Math.floor(i / 2) * 150, 240, 134, n, () => show(x, s), { size: 21, bright: pane(x).feature === s })) })
SCREENS.checklist = (x) => {
  const u = x.u, c = u.checklist, names = ['CAS', 'Checklist'], now = tab(x, 'checklist', names) === 'CAS' && x.c.tab.checklist === undefined ? 'Checklist' : tab(x, 'checklist', names)
  const cas = alerts.raised(u.crew), of = (text: string) => lists(u).findIndex((l) => l.name.toUpperCase().includes(text))
  const rows = now === 'CAS' ? cas.map((a) => ({ high: 62, widgets: (y: number) => [key(6, y + 3, 356, 56, a.words, of(a.words) < 0 ? () => undefined : () => { c.list = of(a.words); c.item = 0 }, { align: 'left' as const, size: 17, ink: a.level === 'warning' ? INK.red : a.level === 'caution' ? INK.amber : INK.white })] }))
    : lists(u).map((l, i) => ({ high: 58, widgets: (y: number) => [key(6, y + 3, 356, 52, l.name, () => { c.list = i; c.item = l.items.findIndex((_, k) => !c.done[`${i}.${k}`]); if (c.item < 0) c.item = 0; show(x, 'checklist') }, { align: 'left' as const, size: 18, chosen: c.list === i, ink: finished(u, i) ? INK.bright : INK.white })] }))
  return { title: 'Checklist', widgets: [...tabs(x, 'checklist', names).map((t) => ({ ...t, chosen: t.words === now })), body(108, 36, 378, 438), ...(rows.length ? [] : [words(297, 240, 'None', 19, { align: 'center', ink: INK.grey })]), key(494, 388, 114, 84, 'Checklist Options', () => choose(x, 'Checklist Options', [{ words: 'Clear Current Checklist', press: () => { for (const k of Object.keys(c.done)) if (k.startsWith(`${c.list}.`)) delete c.done[k]; c.item = 0 } }, { words: 'Clear All Checklists', press: () => { c.done = {}; c.item = 0 } }]), { size: 16 })], list: column(`checklist ${now}`, 112, 40, 370, 430, rows) }
}
SCREENS.performance = (x) => ({ title: 'PERF', widgets: ([['Weight and Balance', 'loading'], ['Initial Fuel', 'fuel'], ['Takeoff Data', 'takeoff'], ['Landing Data', 'landing'], ['Speed Bugs', 'speed bugs'], ['Minimums', 'minimums']] as const).map(([n, to], i) => key(60 + (i % 2) * 256, 56 + Math.floor(i / 2) * 134, 240, 120, n, () => { if (to === 'loading') show(x, 'weight'); go(x, to) }, { size: 20 })) })
SCREENS.loading = (x) => {
  const u = x.u, l = u.load, b = burden(u), names = ['Empty Weight', 'Aircraft Loading', 'Fuel'], now = tab(x, 'loading', names), a = u.profile.balance, line_ = (i: number, n: string, v: string): Widget[] => [words(130, 74 + i * 52, n, 18), words(590, 74 + i * 52, v, 20, { align: 'right', ink: INK.white })]
  const put = (i: number, n: string, k: 'front' | 'rear' | 'baggage', most: number) => key(126, 48 + i * 80, 466, 74, n, () => number(x, n, l[k], 'LB', 3, [0, most], (v) => { l[k] = v }), { value: `${Math.round(l[k])}LB` })
  return { title: 'Weight and Balance', widgets: [...tabs(x, 'loading', names, 8, 100, 38, 96), body(112, 36, 498, 438), ...(now === 'Empty Weight' ? [...line_(0, 'Basic Empty Weight', `${a.empty.weight}LB`), ...line_(1, 'Basic Empty STA', `${decimals(a.empty.arm, 1)}IN`)]
    : now === 'Aircraft Loading' ? [put(0, 'Pilot and Front Passenger', 'front', 600), put(1, 'Rear Passengers', 'rear', 600), put(2, 'Baggage', 'baggage', 130), ...line_(5, 'Zero Fuel Weight', `${Math.round(b.dry)}LB`), ...line_(6, 'CG', `${decimals(b.dryArm, 1)}IN`)]
      : [...line_(0, 'Fuel on Board', datum(u, x.w, 'FOB')), ...line_(1, 'Fuel Weight', `${Math.round(b.gross - b.dry)}LB`), ...line_(2, 'Aircraft Weight', `${Math.round(b.gross)}LB`), ...line_(3, 'Center of Gravity', `${decimals(b.arm, 1)}IN`), words(361, 330, b.inside ? 'CG Within Limits' : 'CG or Weight Out of Limits', 19, { align: 'center', ink: b.inside ? INK.bright : INK.amber })])] }
}
const gallons = (u: Unit, kilograms: number) => decimals(kilograms / u.profile.density / GALLON, 0)
SCREENS.fuel = (x) => { // what is in the tanks is weighed by the aircraft itself: the totalizer starts from it
  const u = x.u, now = u.flight.supplies.fuel[0] + u.flight.supplies.fuel[1]
  return { title: 'Initial Fuel', widgets: [panel(20, 44, 576, 400), key(50, 64, 200, 84, 'Initial Fuel', null, { value: `${gallons(u, now + u.trip.used)}GAL` }), ...pair(150, 184, 'Fuel Used', `${gallons(u, u.trip.used)}GAL`), ...pair(150, 264, 'Remaining Fuel', `${gallons(u, now)}GAL`), ...pair(150, 344, 'Fuel Added', '0GAL'), key(320, 330, 240, 90, 'FOB SYNC', () => { u.trip.used = 0 })] }
}
const wind = (x: Desk, bearing: number): perform.Wind => perform.wind(x.u.flight, bearing)
const ways = (x: Desk, which: 'origin' | 'destination') => {
  const a = x.u.navigator.plan[which] ?? (x.u.flight.grounded || which === 'destination' ? ((x.w.database?.nearest(x.u.flight.place, ['airport'], 1)[0]?.record as { runways?: unknown } | undefined) as Unit['navigator']['plan']['origin'] ?? null) : null)
  return { airport: a, ends: (a?.runways ?? []).flatMap((r) => r.ends.map((e) => ({ runway: r, end: e, ...wind(x, e.bearing) }))) }
}
const distance = (which: 'takeoff' | 'landing'): Screen => (x) => {
  const u = x.u, f = u.flight, { airport, ends } = ways(x, which === 'takeoff' ? 'origin' : 'destination'), wanted = x.c.tab[which] ?? u.navigator.plan[which === 'takeoff' ? 'departure' : 'approach']?.runway
  const e = ends.find((n) => n.end.name === wanted) ?? [...ends].sort((a, b) => b.head - a.head)[0], feet = (m: number) => `${Math.round(m / FOOT)}FT`
  const need = e ? perform.need(f, u.profile, which, e.end.bearing, e.end.place.altitude, which === 'landing' ? (ahead(u)?.time ?? 0) : 0) : null
  return { title: which === 'takeoff' ? 'Takeoff Data' : 'Landing Data', widgets: [
    key(20, 44, 280, 80, 'Airport', () => go(x, 'waypoint', { waypoint: airport ?? undefined }), { value: airport?.identifier ?? '____', off: !airport }), key(316, 44, 280, 80, 'Runway', ends.length ? () => choose(x, 'Select Runway', ends.map((n) => ({ words: `RW${n.end.name}   ${feet(n.runway.length)} x ${feet(n.runway.width)}`, value: `${n.head >= 0 ? '▲' : '▼'} ${Math.round(Math.abs(n.head) / KNOT)}KT   ${n.cross >= 0 ? '◀' : '▶'} ${Math.round(Math.abs(n.cross) / KNOT)}KT`, chosen: n === e, press: () => { x.c.tab[which] = n.end.name } }))) : null, { value: e ? `RW${e.end.name}` : '____' }),
    body(20, 136, 576, 336), ...(e && need ? [['Runway Available', feet(e.runway.length)], ['Aircraft Weight', `${Math.round(need.weight / POUND)}LB`], ['Wind', `${e.head >= 0 ? 'Head' : 'Tail'} ${Math.round(Math.abs(e.head) / KNOT)}KT   ${e.cross >= 0 ? 'Right' : 'Left'} ${Math.round(Math.abs(e.cross) / KNOT)}KT`], ['Temperature', `${Math.round(need.warm)}°C`], [which === 'takeoff' ? 'Takeoff Roll' : 'Landing Roll', feet(need.roll)], ['Over 50FT Obstacle', feet(need.obstacle)]] : []).flatMap(([n, v], i) => [words(44, 166 + i * 50, n, 18), words(572, 166 + i * 50, v, 20, { align: 'right', ink: i === 5 && need && e && need.obstacle > e.runway.length ? INK.amber : INK.cyan })]),
  ] }
}
SCREENS.takeoff = distance('takeoff')
SCREENS.landing = distance('landing')
SCREENS['speed bugs'] = (x) => {
  const u = x.u, all = profile(u).speeds, names = ['General', 'Takeoff', 'Landing'], now = tab(x, 'speed bugs', names), of = all.filter((s) => s.group === now.toLowerCase())
  const on = of.length > 0 && of.every((s) => u.bugs.includes(s.name)), flip = (name: string) => { u.bugs = u.bugs.includes(name) ? u.bugs.filter((n) => n !== name) : [...u.bugs, name] }
  const rows = of.map((s) => ({ high: 78, widgets: (y: number): Widget[] => [key(6, y + 4, 200, 70, s.name, () => flip(s.name), { lamp: u.bugs.includes(s.name), size: 20 }), key(214, y + 4, 200, 70, '', () => number(x, s.name, s.speed, 'KT', 3, [20, 300], (v) => { u.speeds[s.name] = v }), { value: `${Math.round(s.speed)}KT`, tint: u.speeds[s.name] === undefined ? INK.white : INK.cyan })] }))
  return { title: 'Speed Bugs', widgets: [...tabs(x, 'speed bugs', names), body(108, 36, 432, 340), key(108, 388, 210, 84, 'All On', () => { u.bugs = [...new Set([...u.bugs, ...of.map((s) => s.name)])] }, { lamp: on }), key(326, 388, 214, 84, 'Restore All Defaults', () => { u.speeds = {}; u.bugs = u.profile.speeds.filter((s) => s.group === 'general').map((s) => s.name) }, { size: 17 })], list: column(`bugs ${now}`, 112, 40, 424, 330, rows) }
}
SCREENS.minimums = (x) => {
  const u = x.u, m = u.minimums, e = x.c.entry, typed = e && !e.fresh ? e.text : null, KIND = [['Off', 'off'], ['Baro', 'baro'], ['Temp Comp', 'temperature']] as const
  const accept = () => { if (typed) { m.altitude = Number(typed) * FOOT; if (m.kind === 'off') m.kind = 'baro' } m.stage = 'waiting'; back(x) }
  return { title: 'Minimums', cancel: true, enter: { words: 'Enter', press: accept }, widgets: [
    key(14, 44, 150, 84, 'Minimums', () => choose(x, 'Minimums', choices(KIND, m.kind, (v) => { m.kind = v; m.stage = 'waiting' })), { value: KIND.find((k) => k[1] === m.kind)![0] }), key(14, 136, 150, 84, 'Temp at Destination', m.kind === 'temperature' ? () => choose(x, 'Temp at Destination', choices(Array.from({ length: 16 }, (_, i) => [`${-50 + i * 5}°C`, -50 + i * 5] as const), Math.round(m.temperature / 5) * 5, (v) => { m.temperature = v })) : null, { value: `${Math.round(m.temperature)}°C`, size: 15 }),
    ...(m.kind === 'temperature' ? pair(89, 260, 'Comp Altitude', `${Math.round(minimum(u) / FOOT)}FT`, { ink: INK.magenta }) : []), key(14, 388, 150, 84, 'Approach Minimum', u.navigator.plan.approach?.minimum != null ? () => { m.altitude = u.navigator.plan.approach!.minimum!; x.c.entry = null; if (m.kind === 'off') m.kind = 'baro' } : null, { value: u.navigator.plan.approach?.minimum != null ? `${Math.round(u.navigator.plan.approach.minimum / FOOT)}FT` : '____', size: 15 }),
    panel(230, 42, 200, 46, { tint: '#5b6266' }), words(330, 65, `${typed ?? Math.round(m.altitude / FOOT)}FT`, 27, { align: 'center', ink: INK.cyan }), key(500, 40, 104, 66, 'BKSP', () => { if (e) e.text = e.text.slice(0, -1) }, { icon: 'erase', size: 16 }),
    ...digits(200, 98, 100, 93, 86, (d) => { const n = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false }); if (n.fresh) n.text = ''; n.fresh = false; if (n.text.length < 5) n.text += d })] }
}

// ---- the flight display's own ----

SCREENS['primary settings'] = (x) => {
  const u = x.u, s = u.settings, names = ['PFD', 'General'], now = tab(x, 'primary settings', names)
  const flip = (name: string, k: 'pathways' | 'locator' | 'signs' | 'wires' | 'compass' | 'metric'): Row => ({ name, lamp: s[k], press: () => { s[k] = !s[k] } })
  const pick = <T extends string | number | boolean>(name: string, list: readonly (readonly [string, T])[], value: T, set: (v: T) => void): Row => ({ name, value: list.find((o) => o[1] === value)?.[0] ?? String(value), press: () => choose(x, name, choices(list, value, set)) })
  const rows: Record<string, Row[]> = {
    PFD: [pick('SVT Mode', [['Auto', 'automatic'], ['Flight', 'flight'], ['Off', 'off']] as const, s.vision, (v) => { s.vision = v }), flip('Pathways', 'pathways'), flip('Horizon Heading', 'compass'), flip('Airport Signs', 'signs'), flip('Runway Locator', 'locator'), flip('Wires', 'wires'), { name: 'Flight Director', value: 'Single Cue', press: null },
      pick('Wind', [['Off', 0], ['Option 1', 1], ['Option 2', 2], ['Option 3', 3]] as const, s.wind, (v) => { s.wind = v }), pick('AOA', [['Auto', 'automatic'], ['On', 'on'], ['Off', 'off']] as const, s.attack, (v) => { s.attack = v }), flip('Meters', 'metric'), pick('Baro Units', [['IN', false], ['HPA', true]] as const, s.hectopascals, (v) => { s.hectopascals = v })],
    General: [pick('Time Format', [['UTC', 'zulu'], ['Local 12hr', 'twelve'], ['Local 24hr', 'twenty']] as const, s.clock, (v) => { s.clock = v }), pick('Time Offset', Array.from({ length: 27 }, (_, i) => [`${i - 12 < 0 ? '-' : '+'}${String(Math.abs(i - 12)).padStart(2, '0')}:00`, i - 12] as const), s.offset, (v) => { s.offset = v }), pick('COM Channel Spacing', [['25.0 kHz', 25000], ['8.33 kHz', 8330]] as const, u.radio.spacing, (v) => { u.radio.spacing = v })],
  }
  return { title: 'PFD Settings', widgets: [key(8, 388, 96, 84, 'PFD Mode', () => split(u, !u.split), { value: u.split ? 'Split' : 'Full', size: 15 }), ...tabs(x, 'primary settings', names), body(108, 36, 376, 438)], list: column(`primary settings ${now}`, 112, 40, 368, 430, setting(rows[now])) }
}
const status = (x: Desk): (readonly [string, string])[] => {
  const f = x.u.flight
  return [['Status', '3D DIFF'], ['SBAS', 'WAAS'], ['EPU', '0.02NM'], ['HFOM', '7FT'], ['VFOM', '10FT'], ['Position', degrees(f.place.latitude, 'latitude')], ['', degrees(f.place.longitude, 'longitude')], ['Time', hour(x.u, f.time)], ['Altitude', `${Math.round(f.place.altitude / FOOT)}FT GSL`], ['Ground Speed', `${decimals(f.speed / KNOT, 1)}KT`], ['Track', f.speed > 2 ? datum(x.u, x.w, 'TRK') : '___°']]
}
const sensors = (title: string): Screen => (x) => {
  const names = ['ADC', 'AHRS', 'GPS'], now = tab(x, 'sensors', names), at = (i: number, n: string, on: boolean) => key(130, 60 + i * 96, 220, 86, n, () => { x.c.tab[now] = n }, { lamp: on })
  const lines = status(x)
  return { title, widgets: [...tabs(x, 'sensors', names), body(108, 36, 502, 438), ...(now === 'GPS' ? lines.flatMap(([n, v], i) => [words(130, 60 + i * 38, n, 17), words(590, 60 + i * 38, v, 18, { align: 'right', ink: INK.cyan })]) : now === 'ADC' ? [at(0, 'ADC1', true)] : [at(0, 'AHRS1', (x.c.tab.AHRS ?? 'AHRS1') === 'AHRS1'), at(1, 'AHRS2', x.c.tab.AHRS === 'AHRS2')])] }
}
SCREENS['primary sensors'] = sensors('PFD Sensors')
SCREENS.sensors = sensors('Sensors')

// ---- utilities ----

SCREENS.utilities = (x) => ({ title: 'Utilities', widgets: ([['Trip Planning', () => { show(x, 'trip'); go(x, 'trip') }], ['Minimums', () => go(x, 'minimums')], ['Trip Statistics', () => go(x, 'statistics')], ['Timers', () => go(x, 'timers')], ['Scheduled Messages', () => go(x, 'schedule')], ['Sensors', () => go(x, 'sensors')], ['Initialization', () => go(x, 'initialization')], ['Documents', null], ['Screen Cleaning', () => go(x, 'cleaning')], ['Avionics Settings', () => go(x, 'settings')], ['System Status', () => go(x, 'status')], ['Crew Profile', null]] as const).map(([n, press], i) => key(14 + (i % 3) * 198, 44 + Math.floor(i / 3) * 108, 192, 100, n, press, { size: 19 })) })
const table = (title: string, rows: readonly (readonly [string, string])[], more: Widget[] = []): Layout => ({ title, widgets: [body(40, 40, 536, more.length ? 340 : 432), ...rows.flatMap(([n, v], i) => [words(64, 66 + i * (more.length ? 48 : 52), n, 18), words(552, 66 + i * (more.length ? 48 : 52), v, 20, { align: 'right', ink: INK.cyan })]), ...more] })
SCREENS.trip = (x) => table('Trip Planning', ['DEST', 'DTG', 'ENR', 'LDG', 'FOD', 'EOD', 'END', 'DNALT'].map((n) => [FIELDS[n], datum(x.u, x.w, n)] as const))
SCREENS.statistics = (x) => {
  const t = x.u.trip
  return table('Trip Statistics', [['Trip Odometer', `${far(t.distance)}NM`], ['Odometer', `${far(t.total)}NM`], ['Average Groundspeed', t.moving > 0 ? `${Math.round(t.distance / t.moving / KNOT)}KT` : '___KT'], ['Maximum Groundspeed', `${Math.round(t.fastest / KNOT)}KT`], ['Time Airborne', clock(t.air)], ['Departure Time', t.departed === null ? '__:__' : hour(x.u, t.departed)]], [key(208, 392, 200, 78, 'Reset', () => choose(x, 'Reset', [{ words: 'Trip Odometer', press: () => { t.distance = t.moving = 0 } }, { words: 'Odometer', press: () => { t.total = 0 } }, { words: 'Maximum Groundspeed', press: () => { t.fastest = 0 } }, { words: 'All', press: () => { Object.assign(t, { distance: 0, total: 0, moving: 0, fastest: 0, air: 0 }) } }]))])
}
SCREENS.timers = (x) => ({ title: 'Timers', widgets: [body(8, 36, 600, 438), ...x.u.timers.flatMap((t, i) => [key(18, 50 + i * 112, 470, 102, t.words, () => go(x, 'timer', { key: i }), { size: 20 }), words(478, 101 + i * 112, clock(t.count), 24, { align: 'right', ink: t.running ? INK.bright : INK.white }), key(496, 50 + i * 112, 102, 102, t.running ? 'Stop' : 'Start', () => toggle(t))])] })
const toggle = (t: Timer): void => { if (!t.running && !t.up && t.count <= 0) t.count = t.from; t.running = !t.running }
SCREENS.timer = (x, p) => {
  const t = x.u.timers[p.key ?? 0]
  return { title: 'Edit Timer', widgets: [
    key(188, 48, 240, 84, 'Time', () => { x.c.pages.push({ name: 'ask', ask: { title: 'Timer', kind: 'figures', text: '', most: 6, unit: '', read: (v) => v.padStart(6, '0').replace(/(..)(..)(..)/, '$1:$2:$3'), done: (v) => { const n = v.padStart(6, '0'), s = Number(n.slice(0, 2)) * 3600 + Number(n.slice(2, 4)) * 60 + Number(n.slice(4)); t.from = t.count = s; if (s > 0) t.up = false; return true } } }); x.c.entry = { text: '', at: 0, fresh: true, refused: false } }, { value: clock(t.count) }),
    panel(208, 144, 200, 180), words(308, 162, 'Count', 16, { align: 'center' }), key(220, 178, 176, 66, 'Up', () => { t.up = true }, { lamp: t.up }), key(220, 250, 176, 66, 'Down', () => { t.up = false }, { lamp: !t.up }),
    key(24, 190, 160, 90, 'Reset', () => { t.running = false; t.count = t.up ? 0 : t.from }), key(432, 190, 160, 90, t.running ? 'Stop' : 'Start', () => toggle(t)), key(60, 350, 496, 90, 'Timer Expired Message', null, { value: `${t.words} has expired.` }),
  ] }
}
SCREENS.schedule = (x) => {
  const u = x.u, rows = u.notices.map((n, i) => ({ high: 80, widgets: (y: number): Widget[] => [key(6, y + 4, 330, 72, n.words, () => confirm(x, `Delete "${n.words}"?`, () => { u.notices.splice(i, 1) }), { size: 18, tint: INK.cyan }), words(352, y + 40, n.every > 0 ? 'Periodic' : 'One Time', 17), words(584, y + 40, Number.isFinite(n.next) ? clock(n.next - u.time) : 'Expired', 20, { align: 'right', ink: INK.cyan })] }))
  const add = () => { go(x, 'ask', { ask: { title: 'Message', kind: 'letters', text: '', most: 20, unit: '', done: (t) => { if (!t.trim()) return false; choose(x, 'Remind In', [5, 10, 15, 20, 30, 45, 60, 90, 120].map((m) => ({ words: `${m} minutes`, press: () => choose(x, 'Type', [{ words: 'One Time', press: () => { u.notices.push({ words: t.trim(), every: 0, next: u.time + m * 60 }) } }, { words: 'Periodic', press: () => { u.notices.push({ words: t.trim(), every: m * 60, next: u.time + m * 60 }) } }]) }))); return true } } }); x.c.entry = { text: '', at: 0, fresh: true, refused: false } }
  rows.push({ high: 84, widgets: (y) => [key(6, y + 4, 580, 76, 'Add Message', add, { size: 20 })] })
  return { title: 'Scheduled Messages', widgets: [body(8, 36, 600, 438)], list: column('schedule', 12, 40, 592, 430, rows) }
}
SCREENS.initialization = (x) => {
  const u = x.u, tasks: readonly (readonly [string, () => void])[] = [['Database Status', () => go(x, 'status')], ['Weight and Balance', () => { show(x, 'weight'); go(x, 'loading') }], ['Initial Fuel', () => go(x, 'fuel')], ['Active Flight Plan', () => go(x, 'flight plan')], ['Takeoff Data', () => go(x, 'takeoff')], ['Checklist', () => { show(x, 'checklist'); go(x, 'checklist') }]]
  return { title: 'Initialization', widgets: [...tasks.map(([n, press], i) => key(24 + (i % 2) * 290, 46 + Math.floor(i / 2) * 110, 278, 100, n, press, { size: 20 })), key(24, 388, 278, 84, 'Reset Init', () => confirm(x, 'Resetting Init clears: Weight Balance Data, Active Flight Plan, Checklists', () => { u.load = { front: 200, rear: 0, baggage: 0 }; u.checklist = { list: 0, item: 0, done: {} }; u.navigator.plan = { ...u.navigator.plan, origin: null, destination: null, departure: null, enroute: [], arrival: null, approach: null }; u.navigator.legs = []; u.navigator.stretches = []; u.navigator.active = null })), key(314, 388, 278, 84, 'Accept Init', () => { x.c.pages = [] })] }
}
SCREENS.status = (x) => { const s = x.w.database?.source; return table('Database Status', [['Navigation', s?.effective ? `${s.effective} – ${s.expires}` : 'Not Available'], ['Terrain', x.w.relief ? 'Available' : 'Not Available'], ['Obstacle', s?.effective ? `${s.effective} – ${s.expires}` : 'Not Available'], ['Charts', 'Not Available'], ['Source', s?.origin || '____'], ['Airframe', x.u.name], ['Model', x.u.profile.name]]) }
SCREENS.cleaning = (x) => ({ title: 'Screen Cleaning', widgets: [panel(60, 100, 496, 260), words(308, 150, wrapped('Touch input will be turned off while the screen is cleaned. Press any knob or softkey to turn it on again.', 44), 20, { align: 'center' }), key(208, 270, 200, 74, 'Start', () => { x.c.cleaning = true })] })
SCREENS.settings = (x) => {
  const u = x.u, s: Settings = u.settings, names = ['System', 'Units', 'Alerts', 'MFD Fields', 'Audio'], now = tab(x, 'settings', names)
  const rows: Record<string, Row[]> = {
    System: [{ name: 'Flight Director', value: 'Single Cue', press: null }, { name: 'COM Channel Spacing', value: u.radio.spacing === 25000 ? '25.0 kHz' : '8.33 kHz', press: () => choose(x, 'Select COM Spacing', choices([['8.33 kHz', 8330], ['25.0 kHz', 25000]] as const, u.radio.spacing, (v) => { u.radio.spacing = v })) }, { name: 'Nearest Airport Runway Surface', value: s.runway.hard ? 'Hard Only' : 'Hard/Soft', press: () => { s.runway.hard = !s.runway.hard } }, { name: 'Nearest Airport MIN RWY Length', value: `${Math.round(s.runway.length / FOOT)}FT`, press: () => number(x, 'MIN RWY Length', s.runway.length / FOOT, 'FT', 5, [0, 25000], (v) => { s.runway.length = v * FOOT }) }],
    Units: [{ name: 'Temperature', value: s.celsius ? 'Celsius (°C)' : 'Fahrenheit (°F)', press: () => { s.celsius = !s.celsius } }, { name: 'Baro', value: s.hectopascals ? 'Hectopascals' : 'Inches', press: () => { s.hectopascals = !s.hectopascals } }, { name: 'Nav Angle', value: 'Magnetic (°)', press: null }, { name: 'Distance and Speed', value: 'Nautical (NM, KT)', press: null }, { name: 'Fuel', value: 'Gallons (GAL, GPH)', press: null }],
    Alerts: [{ name: 'Airspace Alert ALT Buffer', value: `${Math.round(s.buffer / FOOT)}FT`, press: () => choose(x, 'Airspace Alert ALT Buffer', choices([0, 200, 500, 1000, 1500, 2000].map((f) => [`${f}FT`, f] as const), Math.round(s.buffer / FOOT), (v) => { s.buffer = v * FOOT })) }, { name: 'Arrival Alert', lamp: s.arrival !== null, press: () => { s.arrival = s.arrival === null ? MILE : null }, more: { words: `${decimals((s.arrival ?? MILE) / MILE, 1)}NM`, press: () => choose(x, 'Arrival Alert', choices([0.5, 1, 2, 5, 10, 25].map((m) => [`${decimals(m, 1)}NM`, m * MILE] as const), s.arrival ?? MILE, (v) => { s.arrival = v })) } }, { name: 'Stabilized APPR Inhibit', lamp: s.settled.all, press: () => { s.settled.all = !s.settled.all }, more: { words: 'Settings', press: () => go(x, 'approach settings') } }, { name: 'SurfaceWatch Inhibit', lamp: s.unwatched, press: () => { s.unwatched = !s.unwatched } }],
    'MFD Fields': s.fields.map((f, i) => ({ name: `Field ${i + 1}`, value: f, press: () => choose(x, `Select MFD Data Bar Field ${i + 1}`, Object.entries(FIELDS).map(([k, n]) => ({ words: `${k} – ${n}`, chosen: k === f, press: () => { s.fields[i] = k } }))) })),
    Audio: [{ name: 'Audio Alert Voice', value: s.voice === 'female' ? 'Female' : 'Male', press: () => { s.voice = s.voice === 'female' ? 'male' : 'female' } }, { name: 'Touch Clicks', lamp: u.radio.heard.clicks, press: () => radios.listen(u.radio, 'clicks') }],
  }
  return { title: 'Avionics Settings', widgets: [...tabs(x, 'settings', names), body(108, 36, 376, 438)], list: column(`settings ${now}`, 112, 40, 368, 430, setting(rows[now])) }
}

// ---- messages and services ----

SCREENS.notifications = (x) => {
  const list = alerts.open(x.u.messages), cas = alerts.raised(x.u.crew), names = ['System Messages', 'Phone', 'Connext'], now = tab(x, 'notifications', names)
  const rows = now !== names[0] ? [] : [...cas.map((a) => ({ title: a.words, text: a.text, ink: a.level === 'warning' ? INK.red : a.level === 'caution' ? INK.amber : INK.white })), ...list.map((m) => ({ title: m.title, text: m.text, ink: m.live ? INK.white : INK.grey }))].map((m) => { const text = wrapped(m.text, 50), n = text.split('\n').length, high = 48 + n * 20; return { high, widgets: (y: number): Widget[] => [panel(4, y + 2, 480, high - 4), words(16, y + 20, m.title, 18, { ink: m.ink }), words(16, y + 42, text, 15, { ink: m.ink })] } })
  return { title: 'Notifications', widgets: [...tabs(x, 'notifications', names), body(108, 36, 502, 438), ...(rows.length ? [] : [words(360, 240, 'None', 19, { align: 'center', ink: INK.grey })])], list: column(`notifications ${now}`, 114, 42, 490, 426, rows) }
}
SCREENS.services = (x) => ({ title: 'Services', widgets: ([['Phone', 'telephone'], ['SMS Text Messaging', 'telephone'], ['Contacts', 'telephone'], ['Music', 'subscription'], ['SiriusXM Info', 'subscription'], ['Networks & Pairing', 'network']] as const).map(([n, to], i) => key(60 + (i % 2) * 256, 56 + Math.floor(i / 2) * 134, 240, 120, n, () => go(x, to, { about: n }), { size: 20 })) })
const absent = (title: string, text: string): Layout => ({ title, widgets: [panel(60, 120, 496, 220), words(308, 200, wrapped(text, 42), 20, { align: 'center' })] })
SCREENS.telephone = (_, p) => absent(p.about ?? 'Phone', 'No phone is paired, and the satellite transceiver is not registered.')
SCREENS.subscription = () => ({ title: 'SiriusXM Info', widgets: [panel(20, 44, 280, 100), words(160, 64, 'Data Radio', 17, { align: 'center' }), words(40, 104, 'Signal Strength', 16), words(284, 104, 'NONE', 17, { align: 'right' }), panel(20, 154, 280, 100), words(160, 174, 'Audio Radio', 17, { align: 'center' }), words(40, 214, 'Signal Strength', 16), words(284, 214, 'NONE', 17, { align: 'right' }), panel(20, 264, 280, 100), words(160, 284, 'Service Class', 17, { align: 'center' }), words(160, 324, 'Not Activated', 18, { align: 'center' }), panel(316, 44, 280, 420), words(456, 64, 'Weather Products', 17, { align: 'center' }), ...['NEXRAD', 'Radar Coverage', 'Echo Tops', 'Cloud Tops', 'Lightning', 'SIGMETs', 'AIRMETs', 'METARs'].flatMap((n, i) => [words(336, 104 + i * 44, n, 17, { ink: INK.dim }), panel(556, 94 + i * 44, 22, 22)])] })
SCREENS.network = () => absent('Networks & Pairing', 'External WiFi, LTE and Bluetooth: Not Connected')

export const HOMES = { map: flying, primary, radio }
export const NAMES: Record<string, string> = USE
export { wind }
