// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The radio's pages (2-39 to 2-64): the panel a standby frequency is entered on, the
// lists behind its Find key, the pilot's own frequencies, and how both radios are set up.

import { geodesic } from '../../earth'
import type { Airport, Frequency } from '../../garmin/database'
import { type Band, LEAST, shown, type Spacing, steps, TOP } from '../channel'
import { INK } from '../paint'
import { type Set, type Station, swap, tune } from '../suite'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import { nearest, planned } from './finder'
import { confirm, grid, heading, identity, item, list, off, PAGE, pane, plain, pop, setting, type Sheet, slide, spin, tabs, toggle } from './frame'
import { icon } from './icons'
import { entry, letters, put, round, rub } from './keypad'
import { airport, ask, type Desk, leave, open, type Page, record, type Spot, top, typed } from './state'

const MOST = 15 // the pilot's own frequencies (2-59)
const digits = (frequency: number): string => String(Math.round(frequency / 1000))
// complete is the first frequency there is that begins with the figures typed, with or without its leading 1 (2-51).
export function complete(band: Band, text: string, spacing: Spacing): number | null {
  if (!text) return null
  const all = steps(band, spacing)
  for (const start of [text, `1${text}`]) for (let whole = LEAST[band]; whole < TOP[band]; whole += 1000000) for (const step of all) if (digits(whole + step).startsWith(start)) return whole + step
  return null
}
const set = (band: Band): Set => (band === 'com' ? 'com1' : 'nav1')
export const written = (d: Desk, o: { band: Band; frequency: number }): string => shown(o.band, o.frequency, d.s.radio.spacing)

// ---- a frequency met on any page ----

// offer asks where to put a frequency that has been touched, active or standby (2-56).
export function offer(d: Desk, station: Station): void { top(d.u).about = { ...top(d.u).about, station }; ask(d, 'station') }
export function offers(d: Desk, stations: Station[]): void { top(d.u).about = { ...top(d.u).about, stations }; ask(d, 'stations') }
export function offered(d: Desk): Layout | null {
  const p = top(d.u), { station, stations } = p.about
  if (p.ask === 'stations' && stations) return slide(d, 'Frequencies', [{ columns: 1, high: 64, items: stations.map((x) => item(`${x.name}   ${written(d, x)}`, () => offer(d, x), { size: 26 })) }])
  if (p.ask !== 'station' || !station) return null
  const load = (where: 'active' | 'standby') => (): void => { tune(d.s, set(station.band), where, station.frequency, station.name); p.ask = '' }, name = station.band.toUpperCase()
  return pop(`${station.name ? `${station.name}  ` : ''}${written(d, station)}`, 560, 220, (x, y, w, h) => ({ widgets: [key(x + 4, y + 8, w / 2 - 8, h - 14, `${name}\nActive`, load('active'), { size: 28 }), key(x + w / 2 + 4, y + 8, w / 2 - 8, h - 14, `${name}\nStandby`, load('standby'), { size: 28 })] }), () => { p.ask = '' })
}
export const station = (f: Frequency, name: string): Station => ({ band: f.value < 118 ? 'nav' : 'com', frequency: Math.round(f.value * 1000) * 1000, name: `${name} ${f.use}` })
export const stations = (a: Airport): Station[] => a.frequencies.filter((f) => f.value >= 108 && f.value < 137).map((f) => station(f, a.identifier))
// channel is a key with a frequency on it and whose it is.
export const channel = (d: Desk, x: number, y: number, w: number, h: number, o: Station): Widget => key(x, y, w, h, o.name.split(' ').slice(1).join(' ') || o.name, () => offer(d, o), { value: written(d, o), size: 18, large: 27, name: `frequency ${o.name} ${o.frequency}` })

// ---- the panel ----

function tuner(d: Desk, p: Page, band: Band): Sheet {
  const { u, s } = d, t = u.typed, which = set(band), title = `${band.toUpperCase()} Standby`
  if (t.finding) return finder(d, p, band)
  const now = complete(band, t.text, s.radio.spacing), standby = s.radio.tuned[which].standby, all = shown(band, now ?? standby, s.radio.spacing), full = t.text.startsWith('1') && complete(band, t.text, s.radio.spacing) !== null && digits(now ?? 0).startsWith(t.text) ? t.text : `1${t.text}`
  const count = now === null ? 0 : full.length + (full.length > 3 ? 1 : 0), long = shown(band, standby, s.radio.spacing).replace('.', '').length
  const strike = (figure: string) => (): void => {
    if (t.fresh) { t.text = ''; t.at = 0; t.fresh = false }
    if (t.text.length < long && complete(band, t.text + figure, s.radio.spacing) !== null) { t.doubt = false; put(d, figure, long) } else t.doubt = true
  }
  const take = (): void => { if (now !== null) tune(s, which, 'standby', now); u.typed = typed() }
  const enter = (): void => { if (t.doubt && now !== null) { ask(d, 'confirm', t.text); u.typed.fresh = false } else { take(); leave(d) } }
  const x = PAGE.x
  return {
    ground: 'black', first: { words: 'Find', sign: 'lens', press: () => { t.finding = true; t.tab = band === 'com' ? 'Nearest Airports' : 'Nearest VOR' } }, push: enter, hint: u.knob.mode === 'page' ? 'Psh Enter' : undefined,
    over: p.ask === 'confirm' ? confirm(d, `Confirm ${all}`, () => { take(); leave(d) }) : offered(d),
    widgets: [
      zone(x, 0, PAGE.w, PAGE.h, { name: 'panel', paint: (c) => { plain(c, 0, 0, PAGE.w, PAGE.h); heading(c, title, undefined, 0, PAGE.w) } }),
      entry(x + 170, 48, 330, 62, count ? all.slice(0, count) : all, count ? all.slice(count) : '', 0, count === 0, 44, s.time, undefined, 'center', '#20262c'), key(x + 520, 46, 140, 66, 'Backspace', () => { rub(d); t.doubt = false }, { sign: 'erase', size: 19 }),
      ...['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'].map((f, i) => round(x + 110 + (i % 5) * 148, 186 + Math.floor(i / 5) * 116, 50, f, strike(f))),
      ...(band === 'com' ? [toggle(x + 60, 378, 210, 96, 'Monitor', u.monitor, () => { u.monitor = !u.monitor })] : []),
      icon(x + 302, 378, 210, 96, 'XFER', 'swap', () => { take(); swap(s, which) }, { size: 24 }), key(x + 544, 378, 210, 96, 'Enter', enter, { size: 26, sign: 'enter' }),
    ],
  }
}
export const com = (d: Desk, p: Page): Sheet => tuner(d, p, 'com')
export const nav = (d: Desk, p: Page): Sheet => tuner(d, p, 'nav')

// ---- behind the Find key ----

const TABS = { com: ['Nearest Airports', 'Nearest FSS & ARTCC', 'Recent', 'Flight Plan', 'User'], nav: ['Nearest VOR', 'Nearest Airports', 'Recent', 'Flight Plan', 'User'] }
export const heardBy = (d: Desk, p: Spot, band: Band): Station[] => {
  const field = airport(d, p)
  if (field) return stations(field).filter((o) => o.band === band)
  const beacon = record(d, p)
  return beacon?.kind === 'vor' && band === 'nav' ? [{ band: 'nav', frequency: Math.round(beacon.frequency * 1000) * 1000, name: `${beacon.identifier} VOR` }] : []
}
function finder(d: Desk, p: Page, band: Band): Sheet {
  const { u, s } = d, t = u.typed, x = PAGE.x, y = 48, h = 432, side = 138, inner = { x: x + side + 12, y: y + 8, w: PAGE.w - side - 24, h: h - 16 }, wide = inner.w - 12, high = 78
  const place = (spots: readonly Spot[]): Widget[] => spots.map((o) => ({ o, all: heardBy(d, o, band) })).filter((r) => r.all.length).flatMap(({ o, all }, i) => {
    const g = geodesic(s.flight.place, o.place), at = i * (high + 6) + 2
    return [
      identity(d, 2, at, 230, high, o), ...off(d, 246, at + high / 2, g.distance, g.bearing, 22, 96),
      all.length > 1 ? key(wide - 176, at, 170, high, 'Multiple FREQ', () => offers(d, all), { size: 23, name: `multiple ${o.name}` }) : channel(d, wide - 176, at, 170, high, all[0]),
    ]
  })
  const said = (o: Station, i: number, edit: boolean): Widget[] => [
    panel(2, i * (high + 6) + 2, wide - (edit ? 290 : 182), high, { tint: INK.black, name: `station ${i}` }), words(18, i * (high + 6) + 2 + high / 2, o.name || '_______', 26), key(wide - (edit ? 282 : 176), i * (high + 6) + 2, 170, high, written(d, o), () => offer(d, o), { size: 28, name: `station ${o.name} ${o.frequency}` }),
    ...(edit ? [key(wide - 106, i * (high + 6) + 2, 100, high, 'Edit', () => { u.stack.push({ name: 'frequency', tab: '', ask: '', about: { index: s.radio.own.indexOf(o), station: { ...o } } }) }, { size: 24, name: `edit ${o.name}` })] : []),
  ]
  const own = s.radio.own.filter((o) => o.band === band)
  const rows = ((): Widget[] => {
    switch (t.tab) {
      case 'Nearest Airports': return place(nearest(d, ['airport', 'heliport']))
      case 'Nearest VOR': return place(nearest(d, ['vor']))
      case 'Flight Plan': return place(planned(d))
      case 'Recent': return s.radio.recent.filter((o) => o.band === band).slice(0, 20).flatMap((o, i) => said(o, i, false))
      case 'User': return [key(2, 2, wide - 8, 66, 'Add User Frequency', () => { if (s.radio.own.length >= MOST) ask(d, 'full'); else open(d, 'frequency', { index: -1, station: { band, frequency: s.radio.tuned[set(band)].standby, name: '' } }) }, { size: 25 }), ...own.flatMap((o, i) => said(o, i, true)).map((w) => ({ ...w, y: w.y + 72 }))]
      default: return []
    }
  })()
  const none = !rows.length ? [words(inner.x + inner.w / 2, inner.y + 110, t.tab === 'Nearest FSS & ARTCC' || !d.w.database ? 'No Data' : 'No Frequencies', 25, { align: 'center', ink: INK.grey })] : []
  return {
    title: `Find ${band.toUpperCase()} Frequency`, sign: 'lens', back: () => { t.finding = false },
    widgets: [pane(x + side, y, PAGE.w - side - 2, h), ...tabs(TABS[band].map((name) => ({ name })), t.tab, (name) => { t.tab = name; delete u.touching.scroll.stations }, x + 2, y + 2, side, h - 4), ...none],
    lists: rows.length ? [list(d, 'stations', inner.x, inner.y, inner.w, inner.h, rows)] : [],
    over: p.ask === 'full' ? confirm(d, 'Unable to create user frequency\nMaximum number reached', null) : offered(d),
  }
}
// frequency is where one of the pilot's own is named and set (2-59).
export function frequency(d: Desk, p: Page): Sheet {
  const { u, s } = d, o = p.about.station ?? { band: 'com' as Band, frequency: 118e6, name: '' }, index = p.about.index ?? -1, change = (more: Partial<Station>): void => { p.about = { ...p.about, station: { ...o, ...more } }; p.ask = '' }
  if (p.ask === 'name') return { ...letters(d, { title: 'Name', most: 7, words: true, done: (name) => change({ name }) }), back: () => { p.ask = '' } }
  if (p.ask === 'value') {
    const text = u.typed.text, now = complete(o.band, text, s.radio.spacing) ?? o.frequency, long = shown(o.band, now, s.radio.spacing).length - 1
    const x = PAGE.x, base = u.typed.fresh ? '' : text, enter = (): void => change({ frequency: now })
    return {
      ground: 'black', back: () => { p.ask = '' }, push: enter, hint: 'Num Entry / Psh Enter', widgets: [
        zone(x, 0, PAGE.w, PAGE.h, { name: 'panel', paint: (c) => { plain(c, 0, 0, PAGE.w, PAGE.h); heading(c, 'Frequency', undefined, 0, PAGE.w) } }), entry(x + 170, 48, 330, 62, shown(o.band, now, s.radio.spacing), '', 0, true, 44, s.time, undefined, 'center'), key(x + 520, 46, 140, 66, 'Backspace', () => rub(d), { sign: 'erase', size: 19 }),
        ...['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'].map((f, i) => round(x + 110 + (i % 5) * 148, 186 + Math.floor(i / 5) * 116, 50, f, base.length < long && complete(o.band, base + f, s.radio.spacing) !== null ? () => put(d, f, long) : null)), key(x + 544, 378, 210, 96, 'Enter', enter, { size: 26, sign: 'enter' }),
      ],
    }
  }
  const save = (): void => {
    if (!o.name) { u.typed.wrong = ''; ask(d, 'nameless'); return }
    s.radio.own = index < 0 ? [...s.radio.own, o] : s.radio.own.map((x, i) => (i === index ? o : x))
    back()
  }
  const back = (): void => { leave(d); u.typed = { ...typed(), finding: true, tab: 'User' } }
  const over = p.ask === 'delete' ? confirm(d, 'Delete this user frequency?', () => { s.radio.own = s.radio.own.filter((_, i) => i !== index); back() }) : p.ask === 'nameless' ? confirm(d, 'Enter a name for this frequency.', null) : null
  return {
    title: 'Edit Frequency', sign: 'antenna', over, back,
    widgets: [setting(PAGE.x + 110, 70, 594, 100, 'Name', o.name || '_______', () => ask(d, 'name', o.name)), setting(PAGE.x + 110, 184, 594, 100, 'Frequency', written(d, o), () => ask(d, 'value', digits(o.frequency).slice(0, 6))), key(PAGE.x + 110, 310, index < 0 ? 594 : 290, 96, 'Save', save, { size: 27, sign: 'check' }), ...(index < 0 ? [] : [icon(PAGE.x + 414, 310, 290, 96, 'Delete', 'bin', () => ask(d, 'delete'), { size: 27 })])],
  }
}
// frequencies is the page of the pilot's own, reached from a corner of the map (3-46).
export function frequencies(d: Desk): Sheet {
  top(d.u).name = 'com'
  d.u.typed = { ...typed(), finding: true, tab: 'User' }
  return com(d, top(d.u))
}

// ---- the setup ----

export function radio(d: Desk): Sheet {
  const { u, s } = d, set = u.settings, x = PAGE.x + 14, w = PAGE.w - 28, half = (w - 12) / 2
  return {
    title: 'System – Setup COM / NAV', sign: 'antenna', 
    widgets: [
      ...grid([
        item('COM Channel Spacing', () => { s.radio.spacing = s.radio.spacing === 8330 ? 25000 : 8330 }, { value: s.radio.spacing === 8330 ? '8.33 kHz' : '25.0 kHz', size: 22, large: 27 }), item('Reverse Frequency Lookup', () => { set.lookup = !set.lookup }, { lamp: set.lookup, size: 24 }),
        item('Knob Control Default', () => { set.knob = set.knob === 'page' ? 'com' : 'page'; u.knob.mode = set.knob }, { value: set.knob === 'page' ? 'Page Navigation' : 'COM Radio', size: 22, large: 27 }), item('Knob Control Radios', null, { value: 'Local', size: 22, large: 27 }),
      ], x, 54, w, 2, 100, 12),
      { kind: 'frame', x, y: 284, w, h: 180, words: 'COM Sidetone', size: 20 }, toggle(x + 14, 312, half - 14, 134, 'Link to COM VOL', set.sidetone.linked, () => { set.sidetone.linked = !set.sidetone.linked }),
      ...spin(x + half + 14, 330, half - 16, 96, 'Offset', `${set.sidetone.offset > 0 ? '+' : ''}${set.sidetone.offset}%`, (way) => { set.sidetone.offset = Math.max(-25, Math.min(25, set.sidetone.offset + way)) }),
    ],
  }
}
