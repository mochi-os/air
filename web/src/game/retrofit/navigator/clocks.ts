// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight timers and the pilot's own reminders (2-93, 2-102).

import { box, INK } from '../paint'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { aloft, clock as counted, total, written } from './fields'
import { choose, confirm, item, list, PAGE, quit, setting, type Sheet, slide, trimmed } from './frame'
import { clock, date, letters } from './keypad'
import { ask, type Desk, type Notice, open, type Page, leave, type Unit } from './state'
import { dated, day, midnight } from './words'

// ---- the timers ----

// stopwatch starts it, stops it, and puts it back to nothing or to its preset.
export function stopwatch(d: Desk, how: 'start' | 'stop' | 'reset'): void {
  const w = d.u.watch, now = d.s.time
  if (how === 'reset') { w.run = 0; if (w.since !== null) w.since = now } else if (how === 'start') { w.since ??= now } else if (w.since !== null) { w.run += now - w.since; w.since = null }
}
export function timers(d: Desk, p: Page): Sheet {
  const { u, s } = d, w = u.watch, kind = p.tab || 'Generic', x = PAGE.x + 60, wide = PAGE.w - 120, half = (wide - 10) / 2, middle = PAGE.x + PAGE.w / 2
  if (p.ask === 'preset') return clock(d, { title: 'Timer Preset', seconds: true, shut: quit(d), done: (v) => { w.preset = v; w.run = 0; if (w.since !== null) w.since = s.time } })
  const face = (text: string, under: string): Widget[] => [zone(x, 154, wide, 124, { name: 'face', paint: (c) => box(c, 0, 0, wide, 124, 6, INK.black, INK.edge, 1.4) }), words(middle, 208, text, 66, { align: 'center' }), words(middle, 258, under, 20, { align: 'center', ink: INK.label })]
  const which = setting(x, 54, wide, 90, 'Timer', kind === 'Generic' ? 'Generic' : 'Trip/Departure', () => { p.tab = kind === 'Generic' ? 'Trip' : 'Generic' }, { large: 29 })
  if (kind !== 'Generic') {
    const t = u.trip
    return { title: 'Utilities – Flight Timers', sign: 'timer', widgets: [which, ...face(counted(aloft(d)), `Departure Time: ${units.joined(written(d, t.departed))}`), setting(x, 290, half, 90, 'Criteria', t.when === 'power' ? 'Power On' : 'In Air', () => { t.when = t.when === 'power' ? 'air' : 'power' }, { large: 28 }), key(x + half + 10, 290, half, 90, 'Reset Timer', () => { if (t.when === 'power') t.reset = s.time; else { t.run = 0; t.landed = null; t.departed = s.flight.grounded ? null : s.flight.time } }, { size: 27 })] }
  }
  return {
    title: 'Utilities – Flight Timers', sign: 'timer', widgets: [
      which, ...face(counted(total(w, s.time)), w.up ? 'Count Up' : 'Count Down'), setting(x, 290, half, 90, 'Direction', w.up ? 'Up' : 'Down', () => { w.up = !w.up; w.run = 0; if (w.since !== null) w.since = s.time }, { large: 28 }), setting(x + half + 10, 290, half, 90, 'Timer Preset', counted(w.preset), w.up ? null : () => ask(d, 'preset', '')),
      key(x, 390, half, 90, w.since === null ? 'Start' : 'Stop', () => stopwatch(d, w.since === null ? 'start' : 'stop'), { size: 29, ink: w.since === null ? INK.green : INK.amber }), key(x + half + 10, 390, half, 90, 'Reset Timer', () => stopwatch(d, 'reset'), { size: 27 }),
    ],
  }
}

// ---- the reminders ----

const TYPES: Record<Notice['kind'], string> = { once: 'One Time', periodic: 'Periodic', event: 'Event' }
const local = (d: Desk): number => (d.u.settings.clock.kind === 'utc' ? 0 : d.u.settings.clock.offset * 3600)
const next = (u: Unit): number => u.notices.reduce((n, o) => Math.max(n, o.name), 0) + 1
const left = (d: Desk, o: Notice): string => { const at = written(d, o.at); return o.kind === 'event' ? `${dated(day(o.at + local(d)))} ${at.text} ${at.unit}` : o.done ? 'Expired' : counted(Math.max(0, o.at - d.s.flight.time)) }
export function notices(d: Desk, p: Page): Sheet {
  const { u, s } = d, all = [...u.notices].sort((a, b) => Number(b.done) - Number(a.done) || a.at - b.at), one = u.notices.find((o) => o.name === p.about.index), w = PAGE.w - 28
  const over = ((): Layout | null => {
    if (!one) return null
    if (p.ask === 'options') return slide(d, trimmed(one.words || 'Scheduled Message', 40), [{ columns: 3, high: 92, items: [item('Edit Message', () => { quit(d)(); open(d, 'notice', { index: one.name }) }), item('Reset Timer', one.kind === 'event' ? null : () => { one.at = s.flight.time + one.period; one.done = false; quit(d)() }), item('Delete Message', () => ask(d, 'erase'))] }])
    if (p.ask === 'erase') return confirm(d, 'Delete scheduled message?', () => { u.notices = u.notices.filter((o) => o !== one) })
    return null
  })()
  return {
    title: 'Scheduled Messages', sign: 'note', over, widgets: [key(PAGE.x + 6, 50, PAGE.w - 12, 70, 'Create Scheduled Message', () => open(d, 'notice', {}), { size: 26 }), panel(PAGE.x + 6, 128, PAGE.w - 12, 352, { tint: INK.black, name: 'well' }), ...(all.length ? [] : [words(PAGE.x + PAGE.w / 2, 290, 'No Scheduled Messages', 25, { align: 'center', ink: INK.grey })])],
    lists: all.length ? [list(d, 'notices', PAGE.x + 14, 134, w, 340, all.flatMap((o, i) => [key(2, i * 82 + 2, w - 14, 76, '', () => { p.about = { index: o.name }; ask(d, 'options') }, { name: `notice ${o.words}` }), words(18, i * 82 + 27, trimmed(o.words, 46), 24, { ink: o.done ? INK.yellow : INK.white }), words(18, i * 82 + 57, TYPES[o.kind], 18, { ink: INK.label }), words(w - 28, i * 82 + 57, left(d, o), 20, { align: 'right' })]))] : [],
  }
}
// notice is where one is written, or changed.
export function notice(d: Desk, p: Page): Sheet {
  const { u, s } = d, old = u.notices.find((o) => o.name === p.about.index)
  if (!u.noted || p.about.source !== 'begun') { u.noted = old ? { ...old } : { name: next(u), kind: 'once', words: '', period: 1800, at: Math.ceil(s.flight.time / 60) * 60 + 3600, done: false }; p.about = { ...p.about, source: 'begun' } }
  const o = u.noted, now = midnight(day(o.at + local(d))), x = PAGE.x + 60, w = PAGE.w - 120, half = (w - 10) / 2
  switch (p.ask) {
    case 'words': return { ...letters(d, { title: 'Message', most: 40, words: true, done: (text) => { o.words = text; quit(d)() } }), back: quit(d) }
    case 'period': return clock(d, { title: 'Timer', seconds: true, shut: quit(d), done: (v) => { o.period = Math.max(1, v) } })
    case 'time': return clock(d, { title: 'Time', day: true, shut: quit(d), done: (v) => { o.at = now + v - local(d) } })
    case 'date': return date(d, { title: 'Date', shut: quit(d), done: (v) => { o.at = midnight(v) + (o.at + local(d) - now) - local(d) } })
  }
  const save = (): void => { const made = { ...o, at: o.kind === 'event' ? o.at : s.flight.time + o.period, done: false }; u.notices = old ? u.notices.map((n) => (n === old ? made : n)) : [...u.notices, made]; u.noted = null; leave(d) }
  return {
    title: old ? 'Edit Scheduled Message' : 'Create Scheduled Message', sign: 'note', over: p.ask === 'kind' ? choose(d, 'Select Type', (['once', 'periodic', 'event'] as const).map((k) => [TYPES[k], k] as const), o.kind, (k) => { o.kind = k }) : null,
    widgets: [
      setting(x, 60, w, 92, 'Type', TYPES[o.kind], () => ask(d, 'kind'), { large: 28 }), setting(x, 162, w, 92, 'Message', o.words ? trimmed(o.words, 44) : '________________', () => ask(d, 'words', o.words), { large: 26 }),
      ...(o.kind === 'event' ? [setting(x, 264, half, 92, 'Date', dated(day(o.at + local(d))), () => ask(d, 'date'), { large: 28 }), setting(x + half + 10, 264, half, 92, 'Time', written(d, o.at), () => ask(d, 'time'), { large: 28 })] : [setting(x, 264, w, 92, 'Timer', counted(o.period), () => ask(d, 'period'), { large: 28 })]),
      key(x + w / 2 - 130, 378, 260, 98, old ? 'Save' : 'Create', o.words ? save : null, { size: 28 }),
    ],
  }
}
