// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the touch controllers' pages share: moving between them, the keypad,
// the keyboard and the windows that ask, and how a waypoint is named.

import { geodesic, type Place } from '../earth'
import type { Entry as Named } from '../garmin/database'
import { INK } from './paint'
import type { Kit } from './pane'
import { type Layout, type List, key, panel, type Widget, words } from './touch'
import { type Ask, type Choice, type Controller, magnetic, type Page, type Pane, type Spot, type Unit, type World } from './unit'

export interface Desk { u: Unit; w: World; k: Kit | null; c: Controller; side: 0 | 1 }
export type { Spot }
export type Screen = (x: Desk, p: Page) => Layout

export const pane = (x: Desk): Pane => x.u.panes[x.u.selected]
export const last = (x: Desk): Page | null => x.c.pages[x.c.pages.length - 1] ?? null
export function go(x: Desk, name: string, more: Partial<Page> = {}): void {
  x.c.pages.push({ name, ...more })
  x.c.entry = null
  x.c.row = -1
}
export function back(x: Desk): void {
  x.c.pages.pop()
  x.c.row = -1
  const p = last(x)
  x.c.entry = p?.ask ? { text: '', at: 0, fresh: true, refused: false } : null
}
export function home(x: Desk): void {
  x.c.pages = []
  x.c.entry = null
  x.c.row = -1
}
// until goes back to a page already open, or opens it.
export function until(x: Desk, name: string): void {
  const i = x.c.pages.findIndex((p) => p.name === name)
  if (i < 0) { home(x); go(x, name) } else { x.c.pages = x.c.pages.slice(0, i + 1); x.c.entry = null; x.c.row = -1 }
}
export function ask(x: Desk, a: Ask): void {
  go(x, 'ask', { ask: a })
  x.c.entry = { text: '', at: 0, fresh: true, refused: false }
}
// number asks for one, within bounds.
export function number(x: Desk, title: string, now: number, unit: string, most: number, bounds: [number, number], done: (n: number) => void): void {
  ask(x, { title, kind: 'figures', text: String(Math.round(now)), most, unit, done: (t) => { const n = Number(t); if (t === '' || !(n >= bounds[0] && n <= bounds[1])) return false; done(n); return true } })
}
export const choose = (x: Desk, title: string, choices: Choice[]): void => go(x, 'choose', { about: title, choices })
// choices are the usual ones: a value each, the present one marked.
export const choices = <T>(list: readonly (readonly [string, T])[], now: T, set: (value: T) => void): Choice[] => list.map(([name, value]) => ({ words: name, chosen: value === now, press: () => set(value) }))
export const confirm = (x: Desk, question: string, yes: () => void): void => go(x, 'confirm', { about: question, choices: [{ words: 'OK', press: yes }, { words: 'Cancel', press: () => undefined }] })
export const tell = (x: Desk, what: string): void => go(x, 'confirm', { about: what, choices: [{ words: 'OK', press: () => undefined }] })

// seek asks for a waypoint by name, and hands over the one meant: where several share it, the pilot chooses.
export function seek(x: Desk, title: string, pick: (s: Spot) => void): void {
  go(x, 'seek', { about: title, pick, ask: { title, kind: 'letters', text: '', most: 6, unit: '', done: (t) => found(x, t, pick) } })
  x.c.entry = { text: '', at: 0, fresh: true, refused: false }
}
export function found(x: Desk, name: string, pick: (s: Spot) => void): boolean {
  const own = x.u.fixes.find((f) => f.identifier === name)
  if (own) { pick(own); return true }
  const list = x.w.database?.named(name, x.u.flight.place) ?? []
  if (!list.length) return false
  if (list.length === 1) take(x, list[0], pick)
  else go(x, 'choose', { about: 'Select Waypoint', choices: list.map((e) => ({ words: `${e.identifier} – ${KINDS[e.kind]}`, value: e.name || e.region, press: () => take(x, e, pick) })) })
  return true
}
export function take(x: Desk, e: Named, pick: (s: Spot) => void): void {
  const now = x.w.database?.waypoint(e)
  if (now) pick(now)
  else void x.w.database?.record(e).then((w) => { if (w) pick(w) })
}
export const KINDS: Record<string, string> = { airport: 'Airport', heliport: 'Heliport', vor: 'VOR', dme: 'DME', ndb: 'NDB', fix: 'Intersection' }
// guess is what the letters typed so far would come to: the nearest whose name begins with them.
export const guess = (x: Desk, text: string): Named | null => (text ? (x.w.database?.search(text, x.u.flight.place, undefined, 1)[0] ?? null) : null)

export const mark = (s: Spot | { kind?: string }): string => ({ airport: 'airport', heliport: 'open', vor: 'vor', dme: 'vor', ndb: 'ndb', fix: 'fix', runway: 'fix', point: 'point' })[('kind' in s && s.kind) || 'point'] ?? 'point'
export const title = (s: Spot): string => ('name' in s ? s.name : '')
// toward is a waypoint's bearing and distance from here, and the arrow that points at it on the nose-up screen.
export function toward(x: Desk, place: Place): { bearing: number; distance: number; arrow: string } {
  const g = geodesic(x.u.flight.place, place)
  return { bearing: magnetic(x.u, g.bearing), distance: g.distance, arrow: `arrow:${g.bearing - x.u.flight.heading}` }
}

// ---- laying out ----

// column stacks rows into a list that scrolls. Each row lays itself out from its top.
export function column(name: string, x: number, y: number, w: number, h: number, rows: readonly { high: number; widgets: (y: number) => Widget[] }[]): List {
  const out: Widget[] = []
  let at = 0
  for (const r of rows) { out.push(...r.widgets(at)); at += r.high }
  return { name, x, y, w, h, high: at, widgets: out }
}
// tabs stand down the left side (or the right), the one open the lightest.
export function tabs(x: Desk, name: string, list: readonly string[], at = 8, w = 96, y = 38, h = 80, off: readonly string[] = []): Widget[] {
  const now = tab(x, name, list)
  return list.map((words_, i) => ({ kind: 'tab', x: at, y: y + i * (h + 4), w, h, words: words_, chosen: words_ === now, off: off.includes(words_), press: () => { x.c.tab[name] = words_; x.c.row = -1 } }) as Widget)
}
export const tab = (x: Desk, name: string, list: readonly string[]): string => (list.includes(x.c.tab[name]) ? x.c.tab[name] : list[0])
export const body = (x: number, y: number, w: number, h: number): Widget => panel(x, y, w, h, { bright: true })
// pair is a label with its value under it, or beside it.
export const pair = (x: number, y: number, name: string, value: string, more: Partial<Widget> = {}): Widget[] => [words(x, y, name, 15, { align: 'center', ink: INK.white }), words(x, y + 22, value, 19, { align: 'center', ...more })]

export const SCREENS: Record<string, Screen> = {
  // a list of choices, or of keys to press, in a window
  choose: (x, p) => {
    const list = p.choices ?? [], high = Math.min(5.5, list.length) * 66 + 8
    const rows = list.map((o) => ({ high: 66, widgets: (y: number) => [key(6, y + 4, 408, 60, o.words, o.off ? null : () => { back(x); o.press() }, { value: o.value, chosen: o.chosen, size: 19 })] }))
    return { title: p.about ?? '', widgets: [panel(94, 40, 428, high + 8)], list: column(`choose ${p.about}`, 98, 44, 420, high, rows) }
  },
  confirm: (x, p) => {
    const list = p.choices ?? []
    return { title: '', widgets: [panel(70, 90, 476, 270), words(308, 150, wrapped(p.about ?? '', 40), 20, { align: 'center' }), ...list.map((o, i) => key(list.length === 1 ? 228 : 110 + i * 210, 264, 170, 72, o.words, () => { back(x); o.press() }, { size: 21 }))] }
  },
  ask: (x, p) => entry(x, p.ask!, null),
  seek: (x, p) => entry(x, p.ask!, guess(x, x.c.entry?.text ?? '')),
}
export const wrapped = (text: string, wide: number): string => {
  const out: string[] = ['']
  for (const word of text.split(' ')) if (out[out.length - 1] && `${out[out.length - 1]} ${word}`.length > wide) out.push(word); else out[out.length - 1] += `${out[out.length - 1] ? ' ' : ''}${word}`
  return out.join('\n')
}

export function type(x: Desk, a: Ask, letter: string): void {
  const e = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false })
  if (e.fresh) e.text = ''
  e.fresh = e.refused = false
  if (e.text.length < a.most) e.text += letter
}
export function erase(x: Desk, a: Ask): void {
  const e = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false })
  e.text = (e.fresh ? a.text : e.text).slice(0, -1)
  e.fresh = e.refused = false
}
export function enter(x: Desk, a: Ask): void {
  const e = x.c.entry, p = last(x)
  const text = !e || e.fresh ? a.text : p?.name === 'seek' ? (x.u.fixes.some((f) => f.identifier === e.text) ? e.text : (guess(x, e.text)?.identifier ?? e.text)) : e.text
  // the page goes first: what is done with the value may open the next one
  const pages = x.c.pages, kept = [...pages]
  back(x)
  if (a.done(text)) return
  x.c.pages = kept
  x.c.entry = { text: e && !e.fresh ? e.text : '', at: 0, fresh: !e || e.fresh, refused: true }
}
const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
function entry(x: Desk, a: Ask, guessed: Named | null): Layout {
  const e = x.c.entry, text = !e || e.fresh ? a.text : e.text, seen = a.read ? a.read(text) : text
  const out: Widget[] = [], accept = { words: 'Enter', press: () => enter(x, a) }
  if (a.kind === 'figures') {
    out.push(panel(150, 42, 270, 46, { tint: '#5b6266' }), words(285, 65, `${seen || '_'}${a.unit}`, 27, { align: 'center', ink: e?.refused ? INK.amber : INK.cyan }))
    out.push(key(500, 40, 104, 66, 'BKSP', () => erase(x, a), { icon: 'erase', size: 16 }))
    for (let n = 1; n <= 10; n++) { const k = n === 10 ? 0 : n, col = n === 10 ? 1 : (n - 1) % 3, row = Math.floor((n - 1) / 3); out.push({ kind: 'round', x: 160 + col * 100, y: 98 + row * 93, w: 86, h: 86, words: String(k), press: () => type(x, a, String(k)) }) }
    ;(a.modes ?? []).forEach((m, i) => out.push(key(500, 150 + i * 84, 104, 76, m.words, m.off ? null : m.press, { lamp: !!m.chosen, size: 16 })))
    return { title: a.title, widgets: out, enter: accept, cancel: true }
  }
  const figures = x.c.tab.keyboard === 'figures'
  out.push(panel(8, 38, 260, 46, { tint: '#5b6266' }), words(18, 61, `${text}`, 26, { ink: e?.refused ? INK.amber : INK.cyan }))
  if (guessed && e && !e.fresh) out.push(words(18 + text.length * 17.5 + 4, 61, guessed.identifier.slice(text.length), 26, { ink: '#9fb4b6' }), words(276, 52, guessed.name.slice(0, 26), 15), words(276, 73, KINDS[guessed.kind], 13, { ink: INK.cyan }))
  else out.push(words(276, 61, e?.refused ? 'No Match' : a.title, 17, { ink: e?.refused ? INK.amber : INK.white }))
  const press = (t: string) => () => type(x, a, t)
  const cells: Widget[] = []
  const put = (i: number, words_: string, press_: () => void, more: Partial<Widget> = {}) => cells.push(key(8 + (i % 6) * 101, 92 + Math.floor(i / 6) * 76, 96, 71, words_, press_, { size: 25, ...more }))
  if (figures) '1234567890-/'.split('').forEach((t, i) => put(i, t, press(t)))
  else { put(0, 'A', press('A')); put(1, 'B', press('B')); LETTERS.slice(2).split('').forEach((t, i) => put(i + 6, t, press(t))) }
  put(figures ? 24 : 2, 'Space', press(' '), { size: 17 })
  put(figures ? 25 : 4, figures ? 'ABC…' : '123…', () => { x.c.tab.keyboard = figures ? 'letters' : 'figures' }, { size: 19 })
  put(figures ? 26 : 5, 'BKSP', () => erase(x, a), { icon: 'erase', size: 15 })
  if (last(x)?.name === 'seek') put(figures ? 27 : 3, 'Find', () => go(x, 'find', { pick: last(x)?.pick, about: 'Find' }), { icon: 'find', size: 15 })
  return { title: a.title, widgets: [...out, ...cells], enter: accept, cancel: true }
}
