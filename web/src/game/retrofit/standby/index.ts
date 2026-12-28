// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Garmin GI 275 as the standby attitude display: a round glass with one knob in two
// rings, which has its own sensors, its own altimeter setting and its own battery, and
// can be turned to every page the guide gives an ADI and multi-function unit without an
// engine wired to it. The page numbers are those of its pilot's guide (190-02246-01 Rev T).

import { follow, home, type Kit, panned, scale } from '../chart'
import { box, clamp, type Context, D, fall, FOOT, INCH, INK, write } from '../paint'
import { heading, ring, say, type Suite, unread, type World } from '../suite'
import { draw as put, holding, type Layout, touch as feel, type Widget, zone } from '../touch'
import * as adi from './attitude'
import * as needle from './course'
import * as dials from './dials'
import { flags, MIDDLE, press, rounded, TONE, warning } from './glass'
import * as maps from './maps'
import { options } from './options'
import { bar, inner, layout, type Menu, outer, push as enter, settle } from './sheet'
import { ALIGN, aligning, type At, begin, below, brightness as light, COUNT, FILL, type Focus, focused, headed, LASTS, LEVEL, mapped, measured, open, PAGES, type Page, radar, RATIO, REACHES, RINGS, sheet, SIZE, starting, STORMS, type Unit } from './state'
import { speak, system } from './system'
import * as sky from './traffic'

export const WIDE = SIZE, HIGH = SIZE
export type { Unit }
export const brightness = light

const PUSH = 0.8 // s the knob is held to open or shut the menu: a guess
const WAKE = 5 // s it is held to start on the battery alone (14)
const STUCK = 30 // s: a guess
const PASSING = 3 // s the bar of pages stands: a guess
const RAPID = { clicks: 4, time: 0.6 } // turned back this fast it goes straight to the ADI (8): a guess

export const fresh = (s: Suite, _w: World): Unit => begin(s) // on, and past its first page
const at = (u: Unit, s: Suite, w: World, k: Kit | null = null): At => ({ u, s, w, k })
export const menu = (x: At, name: string): Menu => options(x, name) ?? system(x, name) ?? { title: name, items: [] }

// ---- its power (14) ----

function wake(u: Unit, s: Suite): void {
  Object.assign(u, { powered: true, begun: s.time, aligned: 0, sheets: [], leaving: null, staying: false, lost: false, page: 'ADI', turned: -Infinity })
}
function sleep(u: Unit): void { Object.assign(u, { powered: false, sheets: [], leaving: null, lost: false, knob: null }); u.touching.finger = null }
// power is the aircraft's supply coming and going. Without it the unit runs on its battery; on the ground it counts down first, unless told to stay.
export function power(u: Unit, s: Suite, on: boolean): void {
  if (on === u.supplied) return
  u.supplied = on
  if (on) { if (!u.powered) wake(u, s); Object.assign(u, { leaving: null, staying: false, lost: false }); return }
  if (!u.powered) return
  u.lost = true
  u.leaving = s.flight.grounded ? s.time + COUNT : null
}

// ---- each frame ----

export function step(u: Unit, s: Suite, w: World, seconds: number): void {
  const x = at(u, s, w), f = s.flight
  if (u.supplied) u.charge = Math.min(LASTS, u.charge + (seconds * LASTS) / FILL)
  else if (u.powered) u.charge = Math.max(0, u.charge - seconds)
  if (u.powered && ((!u.supplied && u.charge <= 0) || (u.leaving !== null && s.time >= u.leaving))) sleep(u)
  const held = u.knob ? s.time - u.knob.since : 0
  if (!u.powered) {
    speak(x, 0, false)
    if (u.knob && !u.knob.used && held >= WAKE && u.charge > 0) { u.knob.used = true; wake(u, s) }
    return
  }
  if (aligning(u) && Math.abs(f.pitch) < 5 * D && Math.abs(f.roll) < 10 * D) u.aligned = Math.min(ALIGN, u.aligned + seconds) // only while it is held level (16)
  if (u.sync.baro) u.baro = { ...s.baro }
  if (u.sync.source) u.source = s.source
  u.altitude = measured(u, s)
  if (starting(u, s)) return
  settle(u, (name) => menu(x, name))
  holding(u.touching, () => face(x), s.time)
  if (u.knob && !u.knob.used && held >= PUSH) { u.knob.used = true; toggle(u) }
  if (u.close && u.sheets.length && s.time - u.used > u.close) u.sheets = []
  follow(u.charts.Map, s)

  // the decision height is said once on the way down, and again only from twenty feet above it (254)
  const h = radar(u, s), testing = s.time - u.tested.radar < 10
  if (h !== null && !testing) {
    if (f.grounded) u.stage = 'waiting'
    else if (h > u.decision.height + 20 * FOOT) u.stage = 'armed'
    else if (below(u, s) && u.stage === 'armed') { u.stage = 'called'; if (!u.decision.muted) say(s, 'Decision height') }
  }
  // the windows: the ground's stands until its alert is over, the traffic's comes with each new advisory (184, 203)
  if (!s.alerts.length) u.shut = ''
  const advised = s.receiving ? s.contacts.filter((n) => n.level === 'advisory').length : 0
  if (advised > u.window.advised && u.page !== 'Traffic') u.window.traffic = true
  if (!advised) u.window.traffic = false
  u.window.advised = advised
  u.silent = f.grounded || s.receiving ? 0 : u.silent + seconds
  speak(x, u.silent, !!u.knob && held > STUCK)
}
const toggle = (u: Unit): void => { if (u.sheets.length) u.sheets = []; else open(u, 'Menu') }

// ---- what stands on the glass ----

const alarm = (x: At): string => { const a = x.s.alerts[0]; return a ? `${a.level} ${a.threat}` : '' }
const window = (x: At): 'power' | 'terrain' | 'traffic' | null => (x.u.lost ? 'power' : x.s.alerts.length && !x.u.failed.position && x.u.page !== 'Terrain' && x.u.shut !== alarm(x) ? 'terrain' : x.u.window.traffic ? 'traffic' : null)
function goto(u: Unit, page: Page): void { u.page = page; u.sheets = []; u.window.traffic = false; u.picked = 0 }
function over(x: At, kind: 'power' | 'terrain' | 'traffic'): Layout {
  const { s, u } = x, back = (words: string, bright = false) => ({ label: words, size: 25, ink: INK.white, bright })
  if (kind === 'terrain') return { clear: true, widgets: [
    zone(0, 0, 0, 0, { name: 'window', words: s.alerts[0] ? maps.state(x)?.words : '', paint: (c) => maps.warned(c, x) }),
    press('Close', 40, 278, 128, 92, back('Close', true), () => { u.shut = alarm(x) }), press('Inhibit', 176, 278, 128, 92, back('Inhibit'), () => { s.terrain.inhibited = true; u.shut = alarm(x) }), press('Go to Terrain', 312, 278, 128, 92, back('Go to\nTerrain'), () => goto(u, 'Terrain')),
  ] }
  if (kind === 'traffic') return { clear: true, widgets: [
    zone(0, 0, 0, 0, { name: 'window', words: 'TRAFFIC', paint: (c) => { box(c, 95, 272, 290, 162, 3, '#363e44'); box(c, 108, 386, 264, 38, 0, TONE.yellow, INK.black, 2); write(c, 'TRAFFIC', MIDDLE, 406, 28, INK.black, 'center', 600) } }),
    press('Close', 105, 284, 132, 92, back('Close', true), () => { u.window.traffic = false }), press('Go to Traffic', 243, 284, 132, 92, back('Go to\nTraffic'), () => goto(u, 'Traffic')),
  ] }
  const left = u.leaving === null ? null : Math.max(0, Math.ceil(u.leaving - s.time)), words = left === null ? ['External power lost.'] : ['External power lost.', `Shutting down in ${left}`]
  return { clear: true, widgets: [
    zone(0, 0, 0, 0, { name: 'window', words: words.join(' '), paint: (c) => { box(c, 78, 150, 324, 196, 8, INK.black, TONE.edge, 2); words.forEach((t, k) => write(c, t, MIDDLE, (words.length > 1 ? 186 : 200) + k * 30, 25, INK.white, 'center')) } }),
    ...(left === null ? [press('OK', 176, 250, 128, 80, back('OK', true), () => { u.lost = false })] : [press('Stay On', 92, 250, 144, 80, back('Stay On', true), () => { Object.assign(u, { lost: false, leaving: null, staying: true }) }), press('Pwr Off', 244, 250, 144, 80, back('Pwr Off'), () => sleep(u))]),
  ] }
}
// own is a page's keys.
function own(x: At): Widget[] {
  const { s, u } = x, set = (f?: Focus) => () => { if (f) u.focus[u.page] = f; u.used = s.time }, turn = (f: Focus) => set(f)()
  switch (u.page) {
    case 'ADI': return adi.keys(x, turn, () => standard(u, s))
    case 'CDI': return needle.selectors(x, set('course'))
    case 'HSI': return needle.keys(x, 365, turn)
    case 'HSI Map': return maps.roses(x, turn)
    case 'Traffic': return sky.keys(x, set('range'))
    case 'Terrain': return maps.reach(x, set('range'))
    case 'MFD Data': return dials.data(x)
    case 'Lightning': return sky.strikes(x, set('range'))
    case 'Rad Alt': return dials.minimum(x)
    case 'XPDR': return dials.transponder(x)
  }
  return maps.keys(x, u.page, set('range'))
}
// face is the glass as it stands: what is drawn, and what a finger lands on.
export function face(x: At): Layout {
  const { s, u } = x
  if (!u.powered || starting(u, s)) return { widgets: [] }
  const m = sheet(u), up = window(x), base: Layout = m ? layout(x, menu(x, m.name)) : { widgets: own(x) }
  return up ? { ...base, over: over(x, up) } : base
}

// ---- drawing ----

function page(c: Context, x: At): void {
  const { u } = x
  if (u.page !== 'ADI') { c.fillStyle = INK.black; c.fillRect(0, 0, 480, 480) }
  switch (u.page) {
    case 'ADI': adi.paint(c, x); break
    case 'CDI': needle.dial(c, x); break
    case 'HSI': needle.compass(c, x); break
    case 'HSI Map': maps.rose(c, x); break
    case 'Traffic': sky.paint(c, x); break
    case 'Terrain': maps.ground(c, x); break
    case 'MFD Data': dials.backing(c); dials.overhead(c, x); break
    case 'Lightning': sky.storms(c, x); break
    case 'Rad Alt': dials.altimeter(c, x); break
    case 'XPDR': dials.backing(c); break
    default: maps.paint(c, x, u.page)
  }
}
const TURNS: Record<Focus, string> = { baro: 'BARO', heading: 'HDG', altitude: 'ALT', course: 'CRS', range: 'Range', decision: 'DH', level: 'WX ALT', keys: 'Select' }
// passing is the bar of pages that stands over the top while the large knob turns (8).
function passing(c: Context, u: Unit): void {
  c.fillStyle = fall(c, 0, 78, '#2c343c', '#0b0f13')
  c.fillRect(0, 0, 480, 78)
  c.fillStyle = TONE.edge
  c.fillRect(0, 77, 480, 1.6)
  write(c, u.page, MIDDLE, 24, 27, INK.white, 'center')
  const here = PAGES.indexOf(u.page)
  PAGES.forEach((_, k) => { c.beginPath(); c.arc(MIDDLE + (k - (PAGES.length - 1) / 2) * 13, 47, k === here ? 4.6 : 3.2, 0, 7); c.fillStyle = k === here ? TONE.bright : '#77828c'; c.fill() })
  write(c, `Knob: ${TURNS[focused(u)]}`, MIDDLE, 66, 15, TONE.label, 'center')
}
export function draw(c: Context, u: Unit, s: Suite, w: World, k: Kit): void {
  const x = at(u, s, w, k)
  c.save()
  c.fillStyle = INK.black
  c.fillRect(0, 0, SIZE, SIZE)
  c.scale(RATIO, RATIO)
  rounded(c)
  c.clip()
  if (starting(u, s)) { write(c, 'GARMIN', MIDDLE, 214, 62, INK.white, 'center', 700); write(c, 'GI 275', MIDDLE, 268, 27, TONE.label, 'center') }
  else if (u.powered) {
    const l = face(x), m = sheet(u)
    page(c, x)
    if (u.page === 'XPDR') { put(c, { widgets: own(x) }, u.touching, 480, 480); dials.answers(c, x) } else if (m) put(c, { widgets: own(x) }, u.touching, 480, 480)
    flags(c, x, u.page)
    if (m) {
      c.fillStyle = 'rgba(0, 0, 0, 0.84)'
      c.fillRect(0, 0, 480, 480)
      put(c, { ...l, over: null }, u.touching, 480, 480)
      bar(c, u, l)
      if (!l.widgets.some((n) => n.name === 'typed') && s.messages.some((n) => n.from === 'standby')) warning(c, 412, 356, 17, unread(s, 'standby') ? Math.floor(s.time * 2) % 2 === 0 : false)
    } else {
      if (u.page !== 'XPDR') put(c, { ...l, over: null }, u.touching, 480, 480)
      if (s.time - u.turned < PASSING && !(u.page === 'ADI' && adi.unusual(x))) passing(c, u)
    }
    if (l.over) put(c, l.over, u.touching, 480, 480)
  }
  c.restore()
}

// ---- the hands ----

export function touch(u: Unit, s: Suite, w: World, k: Kit, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way: number): void {
  if (!u.powered || starting(u, s)) return
  const p = at(u, s, w, k), left = x / RATIO, down = y / RATIO, before = u.touching.finger
  settle(u, (name) => menu(p, name))
  u.used = s.time
  if (phase === 'down') u.swipe = down > 372 ? down : null
  if (phase === 'move' && u.swipe !== null && u.swipe - down > 60 && !u.sheets.length && !face(p).over) { // up from the foot brings the menu (9)
    u.swipe = null
    u.touching.finger = null
    open(u, 'Menu')
  } else {
    if (phase === 'wheel' && !u.sheets.length) { zoom(u, s, -way); return }
    feel(u.touching, () => face(p), left, down, phase, way, s.time)
    if (phase === 'up' && before && !before.dragged && !before.held && !['map', 'targets', 'slider'].includes(before.name) && u.click > 0) ring(s, 'click')
  }
  if (phase === 'up') u.swipe = null
  settle(u, (name) => menu(p, name))
}

const stepped = (all: readonly number[], now: number, clicks: number): number => all[clamp(all.reduce((best, r, i) => (Math.abs(r - now) < Math.abs(all[best] - now) ? i : best), 0) + clicks, 0, all.length - 1)]
// zoom is the range of the page that is up: a click clockwise brings it closer (110, 172).
function zoom(u: Unit, s: Suite, clicks: number): void {
  if (mapped(u.page)) scale(u.charts[u.page], s, -clicks)
  else if (u.page === 'Traffic') u.traffic.range = stepped(RINGS, u.traffic.range, -clicks)
  else if (u.page === 'Terrain') u.terrain.chart.range = stepped(REACHES, u.terrain.chart.range, -clicks)
  else if (u.page === 'Lightning') u.storm.range = stepped(STORMS, u.storm.range, -clicks)
}
function standard(u: Unit, s: Suite): void { u.baro.standard = !u.baro.standard; if (u.sync.baro) s.baro = { ...u.baro } }
function barometer(u: Unit, s: Suite, clicks: number): void {
  const size = u.units.pressure === 'inches' ? INCH / 100 : 100, from = u.baro.standard ? 101325 : u.baro.pressure
  u.baro = { standard: false, pressure: clamp((Math.round(from / size) + clicks) * size, 28 * INCH, 31 * INCH) }
  if (u.sync.baro) s.baro = { ...u.baro }
}
const notch = (u: Unit): number => (u.units.altitude === 'feet' ? 100 * FOOT : 50) // a click of the altitude chosen
export function knob(u: Unit, s: Suite, w: World, about: string, clicks: number): void {
  if (!u.powered || starting(u, s) || !clicks) return
  const x = at(u, s, w), used = u.used
  u.used = s.time
  if (u.knob) u.knob.used = true
  if (window(x)) return
  settle(u, (name) => menu(x, name))
  const m = sheet(u)
  if (m) { if (about === 'outer') outer(u, menu(x, m.name), clicks); else inner(u, menu(x, m.name), clicks); return }
  if (about === 'outer') {
    u.spin = clicks < 0 && s.time - u.spin.since < RAPID.time ? { since: u.spin.since, clicks: u.spin.clicks - clicks } : { since: s.time, clicks: Math.max(0, -clicks) }
    goto(u, u.spin.clicks >= RAPID.clicks ? 'ADI' : PAGES[clamp(PAGES.indexOf(u.page) + clicks, 0, PAGES.length - 1)])
    u.turned = s.time
    return
  }
  if (u.page === 'ADI' && adi.unusual(x)) { u.used = used; return }
  switch (focused(u)) {
    case 'baro': if (!u.failed.air) barometer(u, s, clicks); break
    case 'heading': heading(s, clicks); break
    case 'altitude': { const size = notch(u); s.bugs.altitude = Math.max(-1000 * FOOT, (Math.round((s.bugs.altitude ?? u.altitude) / size) + clicks) * size); break }
    case 'course': needle.steer(x, clicks); break
    case 'range': zoom(u, s, clicks); break
    case 'decision': { const size = u.units.altitude === 'feet' ? 5 * FOOT : 2; u.decision.height = clamp((Math.round(u.decision.height / size) + clicks) * size, 0, 2500 * FOOT); u.stage = 'waiting'; break }
    case 'level': u.level = clamp(u.level + clicks * LEVEL.step, 0, LEVEL.most); break
    case 'keys': { const all = own(x); u.picked = clamp(u.picked + clicks, 0, all.length - 1); break }
  }
}
export function push(u: Unit, s: Suite, w: World, _key: string, down: boolean): void {
  if (down) { u.knob ??= { since: s.time, used: false }; return }
  const held = u.knob
  u.knob = null
  if (!held || held.used) return
  if (!u.powered) { if (u.supplied) wake(u, s); return } // on the battery alone it must be held
  if (starting(u, s)) return
  const x = at(u, s, w), up = window(x)
  u.used = s.time
  if (up) { over(x, up).widgets.find((n) => n.press)?.press!(); return } // the one edged in light
  settle(u, (name) => menu(x, name))
  const m = sheet(u)
  if (m) { enter(u, menu(x, m.name)); settle(u, (name) => menu(x, name)); return }
  switch (focused(u)) {
    case 'baro': if (!u.failed.air) standard(u, s); break
    case 'heading': s.bugs.heading = Math.round((((headed(u) ? s.flight.heading : s.flight.track) - s.variation) / D + 720) % 360) * D; break
    case 'altitude': s.bugs.altitude = Math.round(u.altitude / notch(u)) * notch(u); break
    case 'course': needle.direct(x); break
    case 'range': if (mapped(u.page) && panned(u.charts[u.page])) home(u.charts[u.page]); break
    case 'keys': own(x)[u.picked]?.press?.(); break
  }
}
