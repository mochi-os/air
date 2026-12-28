// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The two touch controllers under the displays: which page each shows, its
// button bar and label bar, and what its touchscreen, knobs and softkeys do.
// After section 1 of the pilot's guide (190-02955-03 Rev A).

import type { Waypoint } from '../garmin/database'
import { type Context, type Item, pick, project, under } from '../garmin/map'
import * as alerts from './alert'
import { attitude, tape } from './basic'
import { type Desk, enter, erase, go, home, last, back, mark, pane, SCREENS, type } from './desk'
import { box, clamp, decimals, fall, figure, FOOT, INCH, INK, KNOT, line, shape, width, within, write } from './paint'
import type { Kit } from './pane'
import { HOMES, tune } from './pages'
import * as radios from './radio'
import * as rescues from './rescue'
import { straight } from './route'
import { again, BAR, draw as screen, find, furthest, HIGH, key, named, type Layout, panel, paint, SCREEN, slider, top, type Widget, WIDE, words } from './touch'
import { aim, centre, check, type Controller, course, range, scroll, split, type Unit, type World } from './unit'

export const desk = (u: Unit, w: World, k: Kit | null, side: 0 | 1): Desk => ({ u, w, k, c: u.controllers[side], side })
const MAPS = new Set(['map', 'traffic', 'terrain', 'weather'])

// ---- the map's pointer ----

const sight = (x: Desk) => x.k?.sights[`pane${x.u.selected}`] ?? null
function point(x: Desk): void {
  const p = pane(x)
  if (p.pointer) { p.pointer = p.middle = p.marked = null; if (last(x)?.name === 'pointer') back(x); return }
  if (!MAPS.has(p.feature)) return
  p.pointer = { ...(p.middle ?? x.u.flight.place), altitude: 0 }
  go(x, 'pointer')
}
// nudge moves the pointer by dots of the display, and carries the map along once it nears an edge.
function nudge(x: Desk, dx: number, dy: number): void {
  const p = pane(x), s = sight(x)
  if (!p.pointer || !s) return
  const v = s.view, q = project(v, p.pointer), to = { x: q.x + dx, y: q.y + dy }, edge = 40
  const over = { x: to.x - clamp(to.x, edge, v.width - edge), y: to.y - clamp(to.y, edge, v.height - edge) }
  p.pointer = { ...under(v, to.x, to.y), altitude: 0 }
  if (over.x || over.y || p.middle) p.middle = over.x || over.y ? { ...under(v, v.width / 2 + over.x, v.height / 2 + over.y), altitude: 0 } : p.middle
  x.c.tab.item = '0'
}
const items = (x: Desk): Item[] => { const p = pane(x), s = sight(x); if (!p.pointer || !s) return []; const q = project(s.view, p.pointer); return pick(s.items, q.x, q.y) }
const POINTS = new Set(['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix'])
SCREENS.pointer = (x) => {
  const p = pane(x), near = items(x), at = near.length ? Number(x.c.tab.item ?? 0) % near.length : 0, item = near[at] ?? null, real = item && POINTS.has(item.kind) ? (item.record as Waypoint) : null
  const here = p.pointer ? { identifier: 'MAPWPT', place: p.pointer } : null, to = real ?? here
  const button = (i: number, w: string, press: (() => void) | null, more: Partial<Widget> = {}) => key(14 + i * 118, 42, 112, 76, w, press, { size: 17, ...more })
  const turn = (by: number) => () => { x.c.tab.item = String((at + by + near.length) % near.length) }
  return { title: 'Map Pointer Control', widgets: [
    button(0, '', to ? () => straight(x, to) : null, { icon: 'direct' }), button(1, 'Info', real ? () => go(x, 'waypoint', { waypoint: real }) : item?.kind === 'airspace' ? () => go(x, 'nearest airspace') : null), button(2, 'Insert in FPL', to ? () => go(x, 'insert', { waypoint: to }) : null), button(3, 'Create WPT', here ? () => go(x, 'create new') : null), button(4, 'BRG / DIS', p.pointer ? () => { p.marked = p.marked ? null : p.pointer } : null, { lamp: p.marked !== null }),
    ...(item ? [key(14, 126, 92, 66, 'Prev', near.length > 1 ? turn(-1) : null, { size: 15 }), panel(112, 126, 392, 66), words(130, 159, item.name || 'Airspace', 21, { ink: INK.cyan }), ...(real ? [{ kind: 'mark', x: 480, y: 159, w: 0, h: 0, icon: mark(real), size: 22 } as Widget] : []), key(510, 126, 92, 66, 'Next', near.length > 1 ? turn(1) : null, { size: 15 })] : []),
    { kind: 'pad', x: 14, y: item ? 200 : 126, w: 588, h: item ? 270 : 344, words: 'Touchpad', move: (a, b) => nudge(x, a * 1.6, b * 1.6) },
  ] }
}

// ---- which page ----

// saved is the screen while Safe Return flies, over the whole glass: whose aircraft it is, and a microphone to speak to the controller with (page 696).
const saving = (u: Unit): boolean => rescues.flying(u) && u.rescue!.phase !== 'warning'
function saved(x: Desk): Layout {
  const u = x.u, r = u.radio, t = rescues.told(u), speaking = !u.rescue?.goal || t?.under === 'Informing Air Traffic Control', talking = !speaking && !!x.c.touch?.name && !x.c.touch.name.includes('slider')
  const say = speaking ? 'Informing Air Traffic Control\nPlease Wait' : talking ? 'Radio Transmission Active' : 'Touch and Hold to Speak\nwith Air Traffic Control'
  return { title: '', widgets: [
    key(264, 252, 274, 216, '', speaking ? null : () => undefined, { icon: 'microphone', chosen: talking, bright: !speaking }),
    words(400, speaking || !talking ? 170 : 188, say, 31, { align: 'center' }),
    words(743, 128, 'Volume', 23, { align: 'center' }), slider(702, 144, 82, 232, r.volume[r.talk], (s) => { r.volume[r.talk] = Math.round(s * 100) / 100 }, { stands: true }), words(792, 442, 'Volume Knob', 23, { align: 'right' }),
  ] }
}
function heading(c: Context, u: Unit): void {
  c.fillStyle = '#101314'
  c.fillRect(0, 0, WIDE, HIGH)
  c.fillStyle = fall(c, 0, 76, '#c9ced1', '#8b9499')
  c.fillRect(0, 0, WIDE, 76)
  shape(c, [[196, 76], [612, 76], [586, 124], [222, 124]], INK.black, '#8b9499', 2)
  box(c, 106, 10, 594, 60, 12, INK.black, '#e4e8ea', 3)
  write(c, rescues.told(u)?.banner ?? 'EMERGENCY AUTOLAND ACTIVE', 403, 40, 36, INK.yellow, 'center', 600)
  const first = 'Your Aircraft ID is:', a = width(c, first, 24), b = width(c, u.name, 26)
  write(c, first, 403 - (a + b + 8) / 2, 100, 24, INK.white)
  write(c, u.name, 403 - (a + b + 8) / 2 + a + 8, 100, 26, INK.cyan)
}
const over = (): Layout => ({ title: 'Safe Return', widgets: [panel(50, 90, 516, 290), words(308, 170, 'EMERGENCY AUTOLAND DEACTIVATED', 24, { align: 'center', ink: INK.yellow }), words(308, 260, 'Press the button overhead\nto activate it again if needed.', 21, { align: 'center' })] })
export function layout(x: Desk): Layout {
  const u = x.u, p = last(x)
  if (saving(u)) return saved(x)
  if (u.rescue?.phase === 'over' && rescues.picture(u)) return over()
  const make = p && SCREENS[p.name]
  if (!p || !make) return HOMES[x.c.mode](x)
  if (p.name !== 'choose' && p.name !== 'confirm' && p.name !== 'ask') return make(x, p)
  // a window opens over the page it was called from
  const i = x.c.pages.length - 2, beneath = x.c.pages[i], from = beneath && SCREENS[beneath.name] ? SCREENS[beneath.name](x, beneath) : HOMES[x.c.mode](x)
  if (p.name === 'ask') return make(x, p)
  return { ...from, enter: undefined, over: make(x, p) }
}

// ---- its bars ----

const pressable = (l: Layout) => top(l)
export function bar(x: Desk, l: Layout): Widget[] {
  const u = x.u, front = pressable(l), out: Widget[] = [], put = (y: number, w: string, name: string, press: (() => void) | null, more: Partial<Widget> = {}) => out.push(key(SCREEN + 4, y, 84, 64, w, press, { icon: name, size: 15, ...more }))
  if (saving(u)) return out
  const p = last(x), typing = l.cancel && x.c.entry && !p?.ask
  if (p || typing) put(4, l.cancel ? 'Cancel' : 'Back', l.cancel ? 'cancel' : 'back', () => { if (typing && !p) x.c.entry = null; else leave(x) })
  if (p) put(72, 'Home', 'home', () => { leave(x); home(x) })
  const crew = alerts.calling(u.crew), new_ = alerts.waiting(u.messages) === 'new', flash = u.time % 1 < 0.5
  const press = () => { if (crew) alerts.acknowledge(u.crew); if (p?.name === 'notifications') back(x); else go(x, 'notifications') }
  put(162, crew === 'warning' ? 'WARN' : crew === 'caution' ? 'CAUT' : 'MSG', crew ? 'speech' : 'message', press, crew ? { ink: crew === 'warning' ? INK.red : INK.amber, chosen: false, bright: flash } : { bright: new_ && flash })
  if (x.c.mode === 'primary') put(230, u.split ? 'Full' : 'Split', u.split ? 'full' : 'half', () => split(u, !u.split))
  else if (x.c.mode === 'map') put(230, u.full ? 'Half' : 'Full', u.full ? 'half' : 'full', () => { u.full = !u.full; if (u.full && u.selected === 0) u.selected = 1 })
  const list = front.list, most = list ? furthest(list) : 0
  if (l.enter) put(410, l.enter.words, 'enter', l.enter.press, { bright: true })
  else if (list && most > 0) {
    const at = clamp(x.c.scroll[list.name] ?? 0, 0, most), by = list.h * 0.85
    put(342, 'Up', 'up', at > 0 ? () => { x.c.scroll[list.name] = clamp(at - by, 0, most) } : null)
    put(410, 'Down', 'down', at < most ? () => { x.c.scroll[list.name] = clamp(at + by, 0, most) } : null)
  } else if (!p && x.c.mode === 'map') put(410, '', 'direct', () => straight(x, null), { bright: true })
  return out
}
// leave closes a page and, with the pointer's, the pointer.
function leave(x: Desk): void {
  if (last(x)?.name === 'pointer') { const p = pane(x); p.pointer = p.middle = p.marked = null }
  back(x)
}
interface Knobs { upper: string[]; lower: string[] }
function knobs(x: Desk): Knobs {
  const u = x.u, r = u.radio, p = last(x), feature = pane(x).feature
  if (p?.ask) return { upper: p.ask.kind === 'letters' ? ['Cursor /', 'Letter', 'Push: Enter'] : ['Cursor /', 'Digit', 'Push: Enter'], lower: [] }
  const volume = [`${r.tuning.toUpperCase()}`, 'Volume', r.tuning[0] === 'c' ? 'Push: SQ' : 'Push: ID']
  if (x.c.mode === 'radio') return { upper: [`${r.tuning.toUpperCase()} Freq`, 'Push: 1–2', 'Hold: ⇄'], lower: volume }
  if (x.c.mode === 'primary') return { upper: u.source !== 'gps' || u.navigator.observed !== null ? ['CRS', 'Push: CTR'] : [], lower: u.split || u.settings.layout !== 'off' ? ['–Range+'] : volume }
  return { upper: ['Pane'], lower: feature === 'checklist' ? ['Scroll', 'Push: ✓'] : MAPS.has(feature) ? ['–Range+', pane(x).pointer ? 'Push: Pan' : 'Push:', pane(x).pointer ? 'Off' : 'Pan'] : feature === 'plan' ? ['Scroll'] : [] }
}
const MODES = [['PFW', 'primary'], ['MFW', 'map'], ['NAV\nCOM', 'radio']] as const
const allowed = (x: Desk, mode: Controller['mode']) => mode !== 'map' || x.side === 0 || x.u.backup // only the left one drives the map display

export function draw(c: Context, u: Unit, w: World, k: Kit | null, side: 0 | 1): void {
  c.save()
  c.lineJoin = 'round'
  if (u.backup && side === 0) { standby(c, u); c.restore(); return }
  const x = desk(u, w, k, side), l = layout(x), touched = x.c.touch?.name ?? null
  if (saving(u)) { heading(c, u); for (const one of l.widgets) paint(c, one, touched === named(one)); c.restore(); return }
  within(c, 0, 0, SCREEN, HIGH, () => screen(c, l, x.c.scroll, touched))
  c.fillStyle = fall(c, 0, HIGH, '#27404c', '#1a2b34')
  c.fillRect(SCREEN, 0, BAR - SCREEN, HIGH)
  for (const b of bar(x, l)) paint(c, b, `bar ${b.y}` === touched)
  labels(c, x)
  if (x.c.cleaning) { c.fillStyle = 'rgba(0,0,0,0.75)'; c.fillRect(0, 0, WIDE, HIGH); write(c, 'Screen Cleaning', WIDE / 2, 210, 30, INK.white, 'center'); write(c, 'Press any knob or softkey to end', WIDE / 2, 260, 20, INK.cyan, 'center') }
  c.restore()
}
function labels(c: Context, x: Desk): void {
  const u = x.u, g = c.createLinearGradient(BAR, 0, WIDE, 0)
  g.addColorStop(0, '#6d8f9f'); g.addColorStop(1, '#4f7283')
  c.fillStyle = g
  c.fillRect(BAR, 0, WIDE - BAR, HIGH)
  for (const y of [110, 376]) line(c, [[BAR, y], [WIDE, y]], '#22343d', 1.6)
  const middle = (BAR + WIDE) / 2, { upper, lower } = knobs(x)
  const text = (lines: string[], y: number) => lines.forEach((t, i) => write(c, t, middle, y + (i - (lines.length - 1) / 2) * 20, t.length > 9 ? 14 : 16, INK.black, 'center', 600))
  if (upper[0] === 'Pane') {
    write(c, 'Pane', middle, 34, 16, INK.black, 'center', 600)
    // one mark for each place a pane can stand: grey where none does, and the one controlled lit
    const there = [u.split, !u.full || u.selected !== 2, !u.full]
    there.forEach((on, i) => box(c, middle - 34 + i * 24, 52, 20, 26, 2, u.selected === i ? '#23e5e5' : on ? '#101416' : 'rgba(16,20,22,0.25)', '#101416', 1))
  } else text(upper, 55)
  text(lower, 428)
  MODES.forEach(([name, mode], i) => {
    const y = 198 + i * 77, on = x.c.mode === mode
    if (!allowed(x, mode)) return
    if (on) box(c, BAR + 10, y - 19, 56, 38, 3, INK.black)
    name.split('\n').forEach((t, j, all) => write(c, t, BAR + 38, y + (j - (all.length - 1) / 2) * 15, all.length > 1 ? 15 : 18, on ? INK.white : INK.black, 'center', 600))
    shape(c, [[WIDE - 4, y], [WIDE - 21, y - 11], [WIDE - 21, y + 11]], on ? INK.bright : '#101416')
  })
}

// ---- the standby flight display ----

// standby is what the left controller shows in place of its pages while the displays back each other up: airspeed, attitude and
// altitude from the standby sensors, with a setting and units of its own (figure 1-20).
function standby(c: Context, u: Unit): void {
  const f = u.flight, speed = f.airspeed / KNOT, height = f.pressure - 44330.77 * (1 - (u.sensed / 101325) ** 0.1902632), metres = u.metric
  attitude(c, f, { x: 92, y: 0, w: 496, h: HIGH }, { x: 340, y: 241, degree: 8.8, radius: 199, size: 1 })
  tape(c, { x: 0, y: 0, w: 92, h: HIGH }, 241, Math.max(speed, 20), { minor: 5, major: 10, high: 7.8, size: 24, right: false, least: 20, roll: 1, blank: speed < 20 })
  tape(c, { x: 588, y: 0, w: BAR - 588, h: HIGH }, 241, metres ? height : height / FOOT, metres ? { minor: 10, major: 50, high: 1.56, size: 24, right: true, roll: 5 } : { minor: 20, major: 100, high: 0.78, size: 24, right: true, roll: 20 })
  if (metres) write(c, 'M', 600, 20, 17, INK.cyan)
  box(c, 588, 448, BAR - 588, 33, 0, '#15191b', '#8b9396', 1)
  figure(c, u.settings.hectopascals ? String(Math.round(u.sensed / 100)) : decimals(u.sensed / INCH, 2), u.settings.hectopascals ? 'HPA' : 'IN', 648, 465, 23, INK.cyan, 'center')
  const g = c.createLinearGradient(BAR, 0, WIDE, 0), middle = BAR + 36
  g.addColorStop(0, '#6d8f9f'); g.addColorStop(1, '#4f7283')
  c.fillStyle = g
  c.fillRect(BAR, 0, WIDE - BAR, HIGH)
  const label = (words_: string[], y: number) => words_.forEach((t, k) => write(c, t, middle, y + (k - (words_.length - 1) / 2) * 17, 15, INK.black, 'center', 600))
  for (const [words_, y] of [[['ALT', 'Units'], 198], [['BARO', 'Units'], 352]] as const) { label([...words_], y); shape(c, [[WIDE - 4, y], [WIDE - 17, y - 9], [WIDE - 17, y + 9]], '#101416') }
  label(['BARO', 'Push:', 'STD'], 428)
}

// ---- what a hand does ----

// slid is how far along a slider a finger is.
const slid = (w: Widget, x: number, y: number): number => clamp(w.stands ? 1 - (y - 7) / (w.h - 14) : (x - 7) / (w.w - 14), 0, 1)
const REACH = 9 // dots a finger strays before it is dragging and no longer pressing
// down, move and up are a finger on the glass, or the mouse, at the screen's own dots.
export function down(u: Unit, w: World, k: Kit | null, side: 0 | 1, px: number, py: number): void {
  const x = desk(u, w, k, side)
  u.idle = u.time
  if (x.c.cleaning || (u.backup && side === 0)) return
  const l = layout(x), whole = saving(u)
  let name = ''
  if (!whole && px >= SCREEN && px < BAR) { const b = bar(x, l).find((q) => px >= q.x && px <= q.x + q.w && py >= q.y && py <= q.y + q.h && !q.off); if (b) name = `bar ${b.y}` }
  else if (whole || px < SCREEN) {
    const hit = find(l, x.c.scroll, px, py)
    name = hit?.name ?? ''
    if (hit?.widget.slide) hit.widget.slide(slid(hit.widget, hit.x, hit.y))
  }
  x.c.touch = { x: px, y: py, from: { x: px, y: py }, began: u.time, name, scrolled: false }
}
export function move(u: Unit, w: World, k: Kit | null, side: 0 | 1, px: number, py: number): void {
  const x = desk(u, w, k, side), t = x.c.touch
  if (!t) return
  const l = layout(x), front = top(l), widget = t.name ? again(l, t.name) : null, dx = px - t.x, dy = py - t.y
  t.x = px
  t.y = py
  const list = front.list, held = t.name.startsWith('list ') ? list : null
  if (widget?.slide) { widget.slide(slid(widget, px - widget.x - (held?.x ?? 0), py - widget.y)); return }
  if (widget?.move) { widget.move(dx, dy); return }
  if (!t.scrolled && Math.hypot(px - t.from.x, py - t.from.y) < REACH) return
  if (list && furthest(list) > 0 && t.from.x >= list.x && t.from.x <= list.x + list.w && t.from.y >= list.y && t.from.y <= list.y + list.h) {
    // the first dots of a drag count too
    x.c.scroll[list.name] = clamp(clamp(x.c.scroll[list.name] ?? 0, 0, furthest(list)) - (t.scrolled ? dy : py - t.from.y), 0, furthest(list))
    t.scrolled = true
    t.name = ''
  }
}
export function up(u: Unit, w: World, k: Kit | null, side: 0 | 1, px: number, py: number): void {
  const x = desk(u, w, k, side), t = x.c.touch
  x.c.touch = null
  if (!t || !t.name || t.scrolled) return
  const l = layout(x)
  const click = (press: () => void) => { if (u.radio.heard.clicks) u.sounds.push({ ring: 'click' }); press() }
  if (t.name.startsWith('bar ')) { const b = bar(x, l).find((q) => `bar ${q.y}` === t.name); if (b?.press && px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h) click(b.press); return }
  const hit = find(l, x.c.scroll, px, py)
  if (hit?.name === t.name && hit.widget.press) click(hit.widget.press)
}

const FIRST = 'K', ALL = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', FIGURES = '0123456789'
// spin is a value entered by the knobs: the large one moves along it, and the small one turns the character there.
function spin(x: Desk, letters: boolean, start: string, most: number, ring: 'upper' | 'inner', clicks: number): void {
  const e = (x.c.entry ??= { text: '', at: 0, fresh: true, refused: false }), all = letters ? ALL : FIGURES
  if (e.fresh) { e.text = letters ? '' : start; e.at = 0; e.fresh = false }
  e.refused = false
  if (ring === 'upper') { e.at = clamp(e.at + Math.sign(clicks), 0, Math.min(most - 1, e.text.length)); return }
  const now = e.text[e.at], i = now === undefined ? (letters ? all.indexOf(FIRST) : 0) : all.indexOf(now) + clicks
  e.text = `${e.text.slice(0, e.at)}${all[((i % all.length) + all.length) % all.length]}${letters ? '' : e.text.slice(e.at + 1)}`
}
const HOLD = 1 // s a knob is held in to change the frequencies over

// work is one of a controller's own controls. A push is given as it goes in (clicks 1) and as it comes out (clicks 0).
export function work(u: Unit, w: World, k: Kit | null, side: 0 | 1, control: string, clicks: number): void {
  const x = desk(u, w, k, side), c = x.c, r = u.radio
  u.idle = u.time
  if (u.backup && side === 0) {
    if (control === 'lower') u.sensed = clamp(Math.round(u.sensed / (u.settings.hectopascals ? 100 : INCH / 100) + clicks) * (u.settings.hectopascals ? 100 : INCH / 100), 27.5 * INCH, 32 * INCH)
    else if (control === 'lower_push' && clicks) u.sensed = 101325
    else if (control === 'softkey_1' && clicks) u.metric = !u.metric
    else if (control === 'softkey_3' && clicks) u.settings.hectopascals = !u.settings.hectopascals
    return
  }
  const letting = (control === 'push' || control === 'lower_push' || control.startsWith('softkey')) && clicks === 0
  if (c.cleaning) { if (!letting) c.cleaning = false; return }
  if (control.startsWith('softkey_')) {
    if (letting) return
    const mode = MODES[Number(control.slice(8)) - 1]?.[1]
    if (!mode || !allowed(x, mode) || rescues.flying(u)) return
    while (c.pages.length) leave(x)
    c.entry = null
    c.mode = mode
    return
  }
  const p = last(x), volume = (by: number) => { r.volume[r.tuning] = clamp(Math.round((r.volume[r.tuning] + by * 0.02) * 100) / 100, 0, 1); c.volume = u.time }
  if (saving(u)) { if (control === 'lower') r.volume[r.talk] = clamp(r.volume[r.talk] + clicks * 0.02, 0, 1); return }
  if (control === 'upper' || control === 'inner') {
    if (p?.ask) spin(x, p.ask.kind === 'letters', p.ask.text, p.ask.most, control, clicks)
    else if (p?.name === 'transponder') { spin(x, false, r.code, 4, control, clicks); if (c.entry) c.entry.text = c.entry.text.replace(/[89]/g, clicks > 0 ? '0' : '7') }
    else if (c.mode === 'radio') { c.entry = null; radios.turn(r, r.tuning, control === 'upper' ? 'large' : 'small', clicks) }
    else if (c.mode === 'primary') course(u, clicks)
    else {
      const there = ([0, 1, 2] as const).filter((i) => (i === 0 ? u.split : !u.full || u.selected === i)), at = there.indexOf(u.selected)
      u.selected = there[clamp(at + Math.sign(clicks), 0, there.length - 1)] ?? u.selected
    }
    return
  }
  if (control === 'push') {
    if (clicks) { c.held = u.time; return }
    const long = c.held !== null && u.time - c.held >= HOLD
    c.held = null
    if (p?.ask) enter(x, p.ask)
    else if (p?.name === 'transponder') { if (c.entry && !c.entry.fresh && radios.squawk(r, c.entry.text)) back(x) }
    else if (c.mode === 'radio') {
      if (long) radios.swap(r, r.tuning)
      else if (c.entry && !c.entry.fresh) tune(x, r.tuning, 'standby')
      else r.tuning = ({ com1: 'com2', com2: 'com1', nav1: 'nav2', nav2: 'nav1' } as const)[r.tuning]
    } else if (c.mode === 'primary') centre(u)
    else if (pane(x).pointer) point(x)
    return
  }
  if (control === 'lower') {
    const p_ = c.mode !== 'primary' ? pane(x) : u.settings.layout === 'off' ? u.panes[0] : u.inset
    if (c.mode === 'radio' || (c.mode === 'primary' && !u.split && u.settings.layout === 'off')) volume(clicks)
    else if (p_.feature === 'checklist') scroll(u, clicks)
    else if (p_.feature === 'traffic' && u.target.on && u.target.name) aim(u, clicks)
    else if (p_.feature === 'plan') p_.row = Math.max(0, p_.row + clicks)
    else range(u, p_, clicks)
    return
  }
  if (control === 'lower_push') {
    if (letting) return
    if (c.mode === 'radio' || (c.mode === 'primary' && !u.split)) { if (r.tuning === 'com1' || r.tuning === 'com2') r.squelch[r.tuning] = !r.squelch[r.tuning]; else radios.listen(r, r.tuning) }
    else if (c.mode === 'map') { const what = pane(x).feature; if (what === 'checklist') check(u); else if (what === 'traffic' && u.target.on) { if (u.target.name) u.target.name = null; else aim(u, 0) } else point(x) }
  }
}
// strike is a key of the keyboard while a page asks for words or figures.
export function strike(u: Unit, w: World, k: Kit | null, side: 0 | 1, letter: string): boolean {
  const x = desk(u, w, k, side), a = last(x)?.ask
  if (!a) return false
  if (letter === 'Enter') enter(x, a)
  else if (letter === 'Backspace') erase(x, a)
  else if (letter === 'Escape') back(x)
  else if (a.kind === 'figures' ? /^\d$/.test(letter) : /^[a-z0-9 \-/]$/i.test(letter)) type(x, a, letter.toUpperCase())
  else return false
  return true
}
