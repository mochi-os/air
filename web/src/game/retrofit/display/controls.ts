// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight display's controls: the heading, altitude, climb, course, pressure and
// airspeed the pilot sets. Each is worked by turning the knob, by pushing it to match
// what is flown now, or by its own small menu and a keypad.
// (190-01717-10 Rev U, 3-9, 3-12 to 3-14, 3-39 to 3-47.)

import { observe } from '../../garmin/guidance'
import { turned } from '../../garmin/path'
import { bearing, clamp, D, FOOT, INCH, INK, KNOT, MINUTE } from '../paint'
import { heading, height, needle, press, set, setting as pressure, type Suite, turn, type World } from '../suite'
import { key, type Layout, type Widget, words } from '../touch'
import { altitude, pressure as pressed } from '../units'
import { type Control, open, type Room, type Unit } from './state'
import { type Choices, type Entries, setting, sheet, toggle } from './windows'

const ORDER: readonly Control[] = ['heading', 'altitude', 'climb', 'course', 'setting', 'airspeed']
export const LABEL: Record<Control, string> = { heading: 'HDG', altitude: 'ALT', climb: 'VS', course: 'CRS', setting: 'BARO', airspeed: 'IAS' }
export const REVERT = 10 // s after which the knob goes back to the heading (3-12)
export const controls = (u: Unit): Control[] => ORDER.filter((o) => (o !== 'climb' || u.fitted.climb) && (o !== 'airspeed' || u.fitted.airspeed))
export function choose(u: Unit, which: Control): void { // the knob is put to a control, whose menu comes up
  u.control = { which, used: u.clock, open: true }
}
export function along(u: Unit, clicks: number): void {
  const all = controls(u), at = all.indexOf(u.control.which)
  choose(u, all[(((at + clicks) % all.length) + all.length) % all.length])
}
const used = (u: Unit): void => { u.control.used = u.clock }
export const magnet = (s: Suite): number => turned(s.flight.heading - s.variation)
// station is the receiver a course is set for: the needle's, or the first while it shows the satellites'.
export const station = (s: Suite): 'nav1' | 'nav2' => (s.source === 'nav2' ? 'nav2' : 'nav1')

// change is the inner knob on a control.
export function change(u: Unit, s: Suite, which: Control, clicks: number, fine = false): void {
  used(u)
  const round = (now: number, size: number) => (clicks > 0 ? Math.floor(now / size + 1e-6) : Math.ceil(now / size - 1e-6)) * size + clicks * size
  if (which === 'heading') { heading(s, clicks); u.reference = u.clock }
  else if (which === 'altitude') { // coarse by 500 ft, or by 1,000 above the transition altitude (3-9)
    const now = (s.bugs.altitude ?? Math.round(s.altitude / FOOT / 100) * 100 * FOOT) / FOOT, size = u.setup.knob === 'push' || fine ? 100 : now * FOOT >= u.setup.transition.altitude ? 1000 : 500, next = round(now, size)
    s.bugs.altitude = next < -1000 ? null : Math.min(next, 99000) * FOOT
  } else if (which === 'climb') s.bugs.climb = clamp(round((s.bugs.climb ?? 0) / MINUTE, 100), -4000, 4000) * MINUTE
  else if (which === 'airspeed') s.bugs.airspeed = clamp(Math.round((s.bugs.airspeed ?? s.flight.airspeed) / KNOT) + clicks, 20, 300) * KNOT
  else if (which === 'course') {
    if (s.source === 'gps' && s.navigator.observed !== null) observe(s.navigator, (Math.round((s.navigator.observed - s.variation) / D) + clicks) * D + s.variation)
    else turn(s, station(s), clicks)
  } else {
    const unit = u.setup.units.pressure === 'inches' ? 'inches' : 'hectopascals'
    if (!s.baro.standard) press(s, clicks, unit)
    else { const size = unit === 'inches' ? INCH / 100 : 100; s.baro.pressure = clamp((Math.round(s.baro.pressure / size) + clicks) * size, 28 * INCH, 31 * INCH) } // the setting to go back to
  }
}
export function standard(s: Suite, on: boolean): void { s.baro.standard = on }
// direct turns the course to the station received (3-63).
export function direct(s: Suite): void {
  const which = station(s), h = s.heard[which]
  if (h?.kind === 'VOR') s.course[which] = Math.round(turned(h.radial + Math.PI - h.variation) / D) * D
}
// match is a push of the knob: the control takes what is flown now, and the pressure goes between standard and the pilot's.
export function match(u: Unit, s: Suite, which: Control): void {
  used(u)
  if (which === 'heading') { s.bugs.heading = Math.round(magnet(s) / D) * D; u.reference = u.clock }
  else if (which === 'altitude') { if (u.setup.knob === 'push') s.bugs.altitude = Math.round(s.altitude / FOOT / 10) * 10 * FOOT }
  else if (which === 'climb') s.bugs.climb = Math.round(s.flight.climb / MINUTE / 50) * 50 * MINUTE
  else if (which === 'airspeed') s.bugs.airspeed = Math.round(s.flight.airspeed / KNOT) * KNOT
  else if (which === 'course') direct(s)
  else standard(s, !s.baro.standard)
}

// ---- minimums ----

// colder is a height above a cold field, corrected so that it clears what it should: the usual rule for cold air.
export function colder(altitude_: number, field: number, celsius: number): number {
  const over = Math.max(0, altitude_ - field) / FOOT, low = 15 - (0.00198 * field) / FOOT
  if (celsius >= low) return altitude_
  return altitude_ + ((over * (15 - (celsius + (0.00198 * field) / FOOT))) / (273 + celsius + (0.00198 * field) / FOOT - 0.5 * 0.00198 * (over + field / FOOT))) * FOOT
}
export const compensated = (u: Unit): boolean => u.compensation !== null && u.compensation.temperature !== null
// lower puts the minimums where they are set, corrected for the cold where that is chosen.
export function lower(u: Unit, s: Suite, altitude_: number): void {
  const field = s.navigator.plan.destination
  if (u.compensation) {
    u.compensation.altitude = altitude_
    altitude_ = field && u.compensation.temperature !== null ? colder(altitude_, field.place.altitude, u.compensation.temperature) : altitude_
  }
  s.minimum = { ...s.minimum, altitude: altitude_, stage: 'waiting' }
}
export const minimum = (u: Unit, s: Suite): number => u.compensation?.altitude ?? s.minimum.altitude
function source(r: Room, kind: 'off' | 'altitude' | 'height' | 'cold'): void {
  const { u, s } = r, was = minimum(u, s), field = s.navigator.plan.destination
  u.compensation = kind === 'cold' && field ? { altitude: was, temperature: null, airport: field.identifier } : null
  s.minimum = { kind: kind === 'cold' ? 'altitude' : kind, altitude: was, stage: 'waiting' }
  if (kind === 'cold') open(u, r.p, 'entry:temperature')
}
export const basis = (u: Unit, s: Suite): string => (s.minimum.kind === 'off' ? 'Off' : u.compensation ? 'TEMP COMP' : s.minimum.kind === 'altitude' ? 'BARO' : 'RAD ALT')

// ---- the small menu a control opens over the locater bar ----

export function drawer(r: Room, x: number, y: number): Widget[] {
  const { u, s } = r, which = u.control.which, w = 330, h = 118, room = u.setup.units
  const at = (n: number) => x + 8 + n * 106, entry = (name: string) => () => { used(u); open(u, r.p, `entry:${name}`) }
  const value = (n: number, label: string, text: string, tint: string, press_: (() => void) | null) => setting(at(n), y + 40, 100, 72, label, text, press_, { size: 16, tint })
  const plain = (n: number, label: string, press_: (() => void) | null, more: Partial<Widget> = {}) => key(at(n), y + 40, 100, 72, label, press_, { size: 18, ...more })
  const title = { heading: 'Heading', altitude: 'Altitude', climb: 'Vertical Speed', course: 'Course', setting: 'BARO', airspeed: 'Airspeed' }[which], out: Widget[] = [sheet(x, y, w, h, title)]
  const sync = () => match(u, s, which)
  if (which === 'heading') out.push(plain(0, 'HDG\nSYNC', sync), value(1, 'HDG', `${bearing(s.bugs.heading)}°`, INK.cyan, entry('heading')))
  else if (which === 'altitude') {
    const can = s.minimum.kind === 'altitude'
    out.push(plain(0, 'MINS\nSYNC', can ? () => { used(u); s.bugs.altitude = Math.round(s.minimum.altitude / FOOT / 10) * 10 * FOOT } : null), value(1, 'ALT', s.bugs.altitude === null ? '_____' : altitude(s.bugs.altitude, { ...room, altitude: 'feet' }).text, INK.cyan, entry('altitude')))
  } else if (which === 'climb') out.push(plain(0, 'VS\nSYNC', sync), value(1, 'VS', s.bugs.climb === null ? '____' : String(Math.round(s.bugs.climb / MINUTE)), INK.cyan, entry('climb')))
  else if (which === 'airspeed') out.push(plain(0, 'SPD\nSYNC', sync), value(1, 'IAS', s.bugs.airspeed === null ? '___' : String(Math.round(s.bugs.airspeed / KNOT)), INK.cyan, entry('airspeed')))
  else if (which === 'course') {
    const own = station(s), n = needle(s, own), name = `${n.localiser ? 'LOC' : 'VOR'}${own === 'nav1' ? 1 : 2}`
    if (s.source === 'gps') {
      const g = needle(s, 'gps')
      if (s.navigator.observed !== null) out.push(value(1, 'GPS1 OBS', `${bearing(g.course)}°`, INK.magenta, entry('observed')))
      else out.push(words(at(1) + 50, y + 56, 'GPS1\nAUTO', 16, { align: 'center', ink: INK.label }), words(at(1) + 50, y + 97, g.name ? `${bearing(g.course)}°` : '___°', 20, { align: 'center', ink: INK.magenta }))
      out.push(value(2, `${name}\nPRESET`, `${bearing(s.course[own])}°`, INK.cyan, entry('course')))
    } else out.push(plain(0, 'Direct\nCRS', s.heard[own]?.kind === 'VOR' ? sync : null), value(1, name, `${bearing(n.course)}°`, INK.cyan, n.localiser && s.heard[own]?.course !== null ? null : entry('course')))
  } else out.push(toggle(at(0), y + 40, 100, 72, 'STD BARO', s.baro.standard, sync, { size: 17 }), value(1, s.baro.standard ? 'PRESET' : 'BARO', pressed(s.baro.pressure, room).text, INK.cyan, entry('setting')))
  return out
}

// ---- keypads and lists ----

const whole = (text: string) => Number(text.replace(/[^0-9.-]/g, ''))
const angle = (text: string): number | null => { const n = whole(text); return Number.isFinite(n) && n >= 0 && n <= 360 ? turned(n * D) : null }
export const ENTRIES: Entries = {
  heading: ({ u, s }) => ({ title: 'HDG', kind: 'number', now: bearing(s.bugs.heading), unit: '°', most: 3, accept: (t) => { const a = angle(t); if (a === null) return false; s.bugs.heading = a; u.reference = u.clock; used(u) } }),
  altitude: ({ u, s }) => ({ title: 'ALT', kind: 'number', now: s.bugs.altitude === null ? '_____' : String(Math.round(s.bugs.altitude / FOOT)), unit: 'FT', most: 5, signed: true, accept: (t) => { const n = whole(t); if (!Number.isFinite(n) || t.includes('_') || n < -1000 || n > 99000) return false; s.bugs.altitude = n * FOOT; used(u) } }),
  climb: ({ u, s }) => ({ title: 'VS', kind: 'number', now: s.bugs.climb === null ? '____' : String(Math.round(s.bugs.climb / MINUTE)), unit: 'FPM', most: 4, signed: true, accept: (t) => { const n = whole(t); if (t.includes('_') || Math.abs(n) > 4000) return false; s.bugs.climb = n * MINUTE; used(u) } }),
  airspeed: ({ u, s }) => ({ title: 'IAS', kind: 'number', now: s.bugs.airspeed === null ? '___' : String(Math.round(s.bugs.airspeed / KNOT)), unit: 'KT', most: 3, accept: (t) => { const n = whole(t); if (t.includes('_') || n < 20 || n > 300) return false; s.bugs.airspeed = n * KNOT; used(u) } }),
  course: ({ u, s }) => ({ title: `${needle(s, station(s)).localiser ? 'LOC' : 'VOR'}${station(s) === 'nav1' ? 1 : 2}`, kind: 'number', now: bearing(s.course[station(s)]), unit: '°', most: 3, accept: (t) => { const a = angle(t); if (a === null) return false; s.course[station(s)] = a; used(u) } }),
  observed: ({ u, s }) => ({ title: 'GPS1 OBS', kind: 'number', now: bearing((s.navigator.observed ?? 0) - s.variation), unit: '°', most: 3, accept: (t) => { const a = angle(t); if (a === null) return false; used(u); return observe(s.navigator, a + s.variation) } }),
  setting: ({ u, s }) => {
    const inches = u.setup.units.pressure === 'inches', f = pressed(s.baro.pressure, u.setup.units)
    return { title: s.baro.standard ? 'PRESET' : 'BARO', kind: 'number', now: f.text, unit: f.unit, most: 4, places: inches ? 2 : 0, accept: (t) => {
      const n = whole(t) * (inches ? INCH : 100)
      if (!(n >= 28 * INCH - 1 && n <= 31 * INCH + 1)) return false
      if (s.baro.standard) s.baro.pressure = n; else set(s, n)
      used(u)
    } }
  },
  minimums: (r) => {
    const { u, s } = r, field = s.navigator.plan.destination, room = { ...u.setup.units, altitude: 'feet' as const }
    return { title: 'MINS', kind: 'number', now: s.minimum.kind === 'off' ? '_____' : String(Math.round(minimum(u, s) / FOOT)), unit: 'FT', most: 5, signed: true,
      beside: [
        setting(26, 146, 106, 72, 'Minimums', basis(u, s), () => open(u, r.p, 'choice:minimums'), { size: 16, large: 17 }),
        ...(u.compensation ? [setting(82, 222, 74, 76, 'Dest\nTemp', u.compensation.temperature === null ? '___°C' : `${u.compensation.temperature}°C`, () => open(u, r.p, 'entry:temperature'), { size: 14, large: 16 }), words(340, 244, field?.identifier ?? '', 16, { align: 'center' }), words(340, 270, compensated(u) ? `${altitude(s.minimum.altitude, room).text}FT` : '_____FT', 16, { align: 'center', ink: INK.magenta })] : []),
      ],
      accept: (t) => { const n = whole(t); if (t.includes('_') || n < -1000 || n > 25000) return false; if (s.minimum.kind === 'off') s.minimum.kind = 'altitude'; lower(u, s, n * FOOT) } }
  },
  temperature: ({ u, s }) => ({ title: 'TEMP at DEST', kind: 'number', now: String(u.compensation?.temperature ?? 0), unit: '°C', most: 2, signed: true, accept: (t) => { const n = whole(t); if (!u.compensation || n < -70 || n > 60) return false; u.compensation.temperature = n; lower(u, s, u.compensation.altitude) } }),
}
export const CHOICES: Choices = {
  minimums: (r) => ({ title: 'Select Source', items: (['off', 'altitude', 'cold', 'height'] as const).map((k) => ({ words: { off: 'OFF', altitude: 'BARO', cold: 'TEMP COMP', height: 'RAD ALT' }[k], chosen: basis(r.u, r.s) === { off: 'Off', altitude: 'BARO', cold: 'TEMP COMP', height: 'RAD ALT' }[k], off: k === 'cold' && !r.s.navigator.plan.destination, pick: () => source(r, k) })) }),
}
export function drawn(r: Room, x: number, y: number): Layout['widgets'] { return r.u.control.open ? drawer(r, x, y) : [] }

// ---- what goes on by itself ----

const above = 280 * FOOT
// watch keeps what follows from the settings: the knob's return to the heading, the altitude's and the pressure's alerts, and minimums that belong to a destination (3-41, 3-44 to 3-47).
export function watch(u: Unit, s: Suite, w: World): void {
  void w
  if (u.clock - u.control.used > REVERT && (u.control.open || u.control.which !== 'heading')) u.control = { which: 'heading', used: u.clock, open: false }
  const a = s.bugs.altitude, off = a === null ? Infinity : Math.abs(s.altitude - a), t = u.altitude, put = (near: 'far' | 'near' | 'met', strayed: boolean) => { u.altitude = { near, since: u.clock, strayed } }
  if (off > 1000 * FOOT) { if (t.near !== 'far') put('far', false) }
  else if (t.near === 'met') { if (off > 200 * FOOT) { put('near', true); s.sounds.push({ ring: 'altitude' }) } }
  else if (off <= 200 * FOOT) put('met', false)
  else if (t.near === 'far') put('near', false)
  const p = u.pressure, limit = u.setup.transition.altitude
  if (!u.setup.transition.alert || s.flight.grounded) u.pressure = { since: null, above: s.baro.standard }
  else {
    const wrong = s.baro.standard ? s.altitude < limit - above : s.altitude > limit + above
    if (wrong && p.since === null) u.pressure = { since: u.clock, above: s.baro.standard }
    else if (!wrong && p.since !== null && p.above !== s.baro.standard) u.pressure = { since: null, above: s.baro.standard }
    else if (!wrong && p.since !== null && (p.above ? s.altitude > limit - 200 * FOOT : s.altitude < limit + 200 * FOOT)) u.pressure = { since: null, above: s.baro.standard }
  }
  const c = u.compensation, field = s.navigator.plan.destination?.identifier ?? ''
  if (c && field !== c.airport) { // another field, or none: the minimums are not its own
    u.compensation = null
    s.minimum = field ? { ...s.minimum, kind: 'off', stage: 'waiting' } : { ...s.minimum, kind: 'altitude', altitude: c.altitude }
  }
}
// density is the height in the standard atmosphere where the air is as thin (3-80).
export function density(s: Suite): number {
  const pressure_ = s.flight.pressure, kelvin = s.flight.outside + 273.15, ratio = (288.15 - 0.0065 * pressure_) / 288.15
  return (1 - (ratio ** 5.25588 / (kelvin / 288.15)) ** 0.234969) * (288.15 / 0.0065)
}
export const offset = (s: Suite): number => height(pressure(s))
