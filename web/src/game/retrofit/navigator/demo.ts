// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Demo mode (10-2 to 10-5): with Direct To held as the power comes on, on the ground, the
// unit flies a make-believe aircraft of its own. The real one's plan, radios and warnings
// are left alone: the demonstration has a whole suite to itself.

import { destination, type Place } from '../../earth'
import { steer, vertical } from '../../garmin/guidance'
import { signed } from '../../garmin/path'
import { clamp, D, FOOT, INK, KNOT, MINUTE, write } from '../paint'
import { begin, here, type Suite, step, type World } from '../suite'
import { key, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { pick } from './finder'
import { choose, HIGH, item, grid, PAGE, plain, quit, setting, type Sheet, WIDE } from './frame'
import { picture } from './icons'
import { clock, coordinates, date, digits, number } from './keypad'
import { amount, keyed } from './measures'
import { bearing } from './patterns'
import { ask, type Demo, type Desk, type Page, type Unit } from './state'
import { dated, day, midnight } from './words'

const STANDARD = 101325 // Pa
export function pretend(s: Suite): Demo {
  const flight = { ...s.flight, setting: STANDARD, pressure: s.flight.place.altitude, wind: { from: 0, speed: 0 }, speed: 0, true: 0, airspeed: 0, climb: 0, pitch: 0, roll: 0, turn: 0, others: [] }
  const suite = begin(s.profile, flight, s.callsign, { database: null, relief: null, variation: () => s.variation })
  suite.time = s.time
  return { suite, mode: 'plan', scale: 1, fix: 'aided', limits: { plain: 20, aided: 8, vertical: 12 } }
}
// moved flies it on: along the plan, down its path too, or straight ahead.
export function moved(u: Unit, w: World, seconds: number): void {
  const o = u.demo
  if (!o) return
  const s = o.suite, f = s.flight, long = seconds * o.scale, most = 3 * D * long, way = o.mode === 'manual' || f.true < 1 ? null : steer(s.navigator, here(s)), track = f.track + (way ? clamp(signed(way.course - f.track), -most, most) : 0)
  const v = o.mode === 'vertical' && f.true > 1 ? vertical(s.navigator, here(s)) : null, climb = v ? (v.descent > 0 ? 0 : clamp(v.path - v.deviation / 20, -2000 * MINUTE, 0)) : f.climb
  const ground = w.relief?.at(f.place)?.height ?? 0, altitude = Math.max(ground, f.place.altitude + climb * long), place: Place = { ...destination(f.place, track, f.true * long), altitude }
  step(s, { ...f, time: f.time + long, place, pressure: altitude, track, heading: track, speed: f.true, airspeed: f.true, climb, height: null, grounded: f.true < 15 && altitude <= ground + 1, flown: f.flown + long }, w, seconds)
}

// caution is what comes up before the splash page (10-2).
export function caution(on: () => void): Sheet {
  return { ground: 'black', widgets: [
    zone(0, 0, WIDE, HIGH, { paint: (c) => {
      plain(c, 0, 0, WIDE, HIGH)
      write(c, 'GARMIN', WIDE / 2, 110, 84, INK.white, 'center', 700)
      picture(c, 'demo', WIDE / 2, 330, 66)
    } }), words(WIDE / 2, 214, 'Demo mode is active.', 30, { align: 'center', ink: INK.yellow }), words(WIDE / 2, 256, 'Do not use for navigation.', 30, { align: 'center', ink: INK.yellow }), key(WIDE / 2 - 120, 400, 240, 76, 'Continue', on, { size: 28 }),
  ] }
}

// ---- its setup (10-4) ----

const MODES = { plan: 'Flight Plan', vertical: 'Flight Plan + Vertical', manual: 'Manual' } as const
const FIXES = { none: 'No Solution', plain: '3D Navigation', aided: '3D Differential' } as const
export function demo(d: Desk, p: Page): Sheet {
  const o = d.u.demo, { s } = d, f = s.flight, set = d.u.settings, shut = quit(d)
  if (!o) return { title: 'Demo Setup', sign: 'demo', widgets: [words(PAGE.x + PAGE.w / 2, 250, 'Demo mode is not active.', 26, { align: 'center' })] }
  const change = (how: Partial<typeof f>): void => { s.flight = { ...f, ...how } }, moveto = (at: { latitude: number; longitude: number }): void => { s.navigator.start = null; change({ place: { ...f.place, latitude: at.latitude, longitude: at.longitude } }) }
  const lift = (altitude: number): void => change({ place: { ...f.place, altitude }, pressure: altitude }), local = set.clock.kind === 'utc' ? 0 : set.clock.offset * 3600, today = midnight(day(f.time + local))
  switch (p.ask) {
    case 'spot': return pick(d, { leave: shut, done: (q) => { shut(); moveto(q.place) } })
    case 'place': return coordinates(d, { title: 'Coordinates', shut, done: (latitude, longitude) => { shut(); moveto({ latitude, longitude }) } })
    case 'speed': return amount(d, 'speed', { title: 'Airspeed', most: 3, top: 999 * KNOT, shut, done: (v) => change({ true: v, speed: v }) })
    case 'altitude': return amount(d, 'altitude', { title: 'Altitude', most: 5, top: 50000 * FOOT, shut, done: lift })
    case 'climb': return number(d, { title: 'Vertical Speed', unit: 'FPM', most: 4, least: -6000, top: 6000, negative: true, shut, done: (v) => change({ climb: v * MINUTE }) })
    case 'track': return bearing(d, 'Track', (v) => change({ track: v, heading: v }), shut)
    case 'plain': case 'aided': case 'vertical': { const which = p.ask; return number(d, { title: NAMED[which], unit: 'm', most: 5, top: 99999, shut, done: (v) => { o.limits[which] = v } }) }
    case 'date': return date(d, { title: 'Date', shut, done: (v) => change({ time: midnight(v) + (f.time + local - today) - local }) })
    case 'time': return clock(d, { title: 'Time', day: true, shut, done: (v) => change({ time: today + v - local }) })
  }
  const over = p.ask === 'mode' ? choose(d, 'Select Track Mode', (['plan', 'vertical', 'manual'] as const).map((k) => [MODES[k], k] as const), o.mode, (k) => { o.mode = k })
    : p.ask === 'fix' ? choose(d, 'Select Solution', (['none', 'plain', 'aided'] as const).map((k) => [FIXES[k], k] as const), o.fix, (k) => { o.fix = k })
      : p.ask === 'scale' ? choose(d, 'Select Time Scale', [1, 2, 5, 10, 20].map((k) => [`${k}x`, k] as const), o.scale, (k) => { o.scale = k }) : null
  const wide = (PAGE.w - 24 - 20) / 3, at = (i: number): [number, number, number, number] => [PAGE.x + 12 + (i % 3) * (wide + 10), 62 + Math.floor(i / 3) * 122, wide, 112], open = (name: string) => (): void => { p.tab = name; p.ask = '' }
  const spot = (i: number): Widget => key(...at(i), 'Waypoint', () => ask(d, 'spot'), { size: 25 }), place = (i: number): Widget => key(...at(i), 'Coordinates', () => ask(d, 'place'), { size: 25 }), mode = (i: number): Widget => setting(...at(i), 'Track Mode', MODES[o.mode], () => ask(d, 'mode'), { large: 24 })
  const speed = (i: number): Widget => setting(...at(i), 'Airspeed', units.speed(f.true, set.units), () => ask(d, 'speed', keyed(d, 'speed', f.true)), { large: 30 }), altitude = (i: number): Widget => setting(...at(i), 'Altitude', units.altitude(f.place.altitude, set.units), () => ask(d, 'altitude', keyed(d, 'altitude', f.place.altitude)), { large: 30 })
  const level = (i: number, which: 'plain' | 'aided' | 'vertical'): Widget => setting(...at(i), NAMED[which], { text: String(Math.round(o.limits[which])), unit: 'm' }, () => ask(d, which, String(Math.round(o.limits[which]))), { large: 30 })
  if (p.tab === 'gps') return { title: 'Demo Setup – GPS', sign: 'demo', back: open(''), over, widgets: [setting(...at(0), 'Solution', FIXES[o.fix], () => ask(d, 'fix'), { large: 24 }), place(1), spot(2), level(3, 'plain'), level(4, 'aided'), level(5, 'vertical')] }
  if (p.tab === 'nav') return { title: 'Demo Setup – NAV', sign: 'demo', back: open(''), over, widgets: [
    speed(0), setting(...at(1), 'Vertical Speed', units.climb(f.climb, set.units), () => ask(d, 'climb', digits(f.climb / MINUTE)), { large: 30 }), altitude(2), mode(3), setting(...at(4), 'Track', units.angle(f.track, s.variation, set.units), o.mode === 'manual' ? () => ask(d, 'track') : null, { large: 30 }), setting(...at(5), 'Time Scale', `${o.scale}x`, () => ask(d, 'scale'), { large: 30 }),
  ] }
  if (p.tab === 'clock') return { title: 'Demo Setup – Date/Time', sign: 'demo', back: open(''), over, widgets: [setting(...at(0), 'Date', dated(day(f.time + local)), () => ask(d, 'date'), { large: 30 }), setting(...at(1), 'Time', units.hour(f.time, set.clock), () => ask(d, 'time'), { large: 30 })] }
  return { title: 'Demo Setup', sign: 'demo', over, widgets: [spot(0), place(1), speed(2), altitude(3), mode(4), ...grid([item('GPS', open('gps'), { sign: 'satellite' }), item('NAV', open('nav'), { sign: 'dial' }), item('Date/Time', open('clock'), { sign: 'date' })], PAGE.x + 12, 306, PAGE.w - 24, 3, 112, 10).map((k) => ({ ...k, size: 27 }))] }
}
const NAMED = { plain: 'HPL FD', aided: 'HPL WAAS', vertical: 'VPL WAAS' } as const
