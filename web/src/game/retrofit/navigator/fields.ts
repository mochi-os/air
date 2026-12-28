// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The data a pilot may put in the map's corners, on the Default NAV page and in the
// strip on the right (3-43 to 3-47): what each is called and what it reads.

import { geodesic, type Place } from '../../earth'
import { read, trip, type Trip, vertical } from '../../garmin/guidance'
import { signed } from '../../garmin/path'
import { clamp, D, FOOT, KNOT, MILE, type Context, line, shape, INK, put, write } from '../paint'
import { shown } from '../channel'
import { here, setting } from '../suite'
import * as units from '../units'
import type { Figure } from '../units'
import { position } from './grid'
import type { Desk, Stopwatch } from './state'

// FIELDS is every field, with its label and its name in the list.
export const FIELDS = {
  waypoint: ['ACTV WPT', 'Active Waypoint'], height: ['AGL', 'AGL'], bearing: ['BRG', 'BRG'], monoxide: ['CO LVL', 'CO Monitor'], airport: ['DIS/BRG APT', 'D/B APT'], distance: ['DIS', 'DIS'], remaining: ['DIS to Dest', 'DIS to Dest'], track: ['DTK', 'DTK'], safe: ['ESA', 'ESA'],
  arrival: ['ETA', 'ETA'], landing: ['ETA at Dest', 'ETA at Dest'], time: ['ETE', 'ETE'], arrivals: ['ETE to Dest', 'ETE to Dest'], flight: ['FLT ID', 'FLT ID'], flow: ['Fuel Flow', 'Fuel Flow'], speed: ['GS', 'GS'], level: ['GSL', 'GSL'], timer: ['TIMER', 'Generic Timer'], sector: ['MSA', 'MSA'], radio: ['NAV', 'NAV/COM'],
  static: ['OAT', 'OAT (static)'], total: ['TAT', 'OAT (total)'], position: ['POS', 'Position'], radar: ['RAD ALT', 'RAD ALT'], error: ['TKE', 'TKE'], heading: ['TRK', 'TRK'], clock: ['TIME', 'Time'], seconds: ['TIME', 'Time with seconds'], descent: ['TOD', 'Time to TOD'], trip: ['TRIP', 'Trip Timer'],
  station: ['VOR/LOC', 'VOR/LOC'], required: ['VSR', 'VSR'], wind: ['Wind', 'Wind'], across: ['XTK', 'XTK'], none: ['', 'OFF'],
} as const
export type Datum = keyof typeof FIELDS
// A corner of the map may hold a key instead: something to do, or a page to open.
export const DEEDS = { needle: 'CDI', off: 'DIS/BRG WPT', stopwatch: 'Generic Timer', observe: 'OBS/Suspend', scene: 'On Scene', inhibit: 'Terrain Inhibit', reduce: 'RP Mode' } as const
export type Deed = keyof typeof DEEDS
export type Field = Datum | `deed ${Deed}` | `page ${string}`

export const total = (w: Stopwatch, now: number): number => { // s shown by a stopwatch
  const run = w.run + (w.since === null ? 0 : now - w.since)
  return w.up ? run : Math.max(0, w.preset - run)
}
export const aloft = (d: Desk): number => { // s on the trip timer
  const t = d.u.trip
  return t.when === 'power' ? d.s.time - Math.max(d.u.powered, t.reset) : t.run + (t.departed === null ? 0 : Math.max(0, (t.landed ?? d.s.flight.time) - t.departed))
}
// goal is the end of the trip: the missed approach point of an approach, or the last waypoint (3-44).
export function goal(d: Desk): Trip | null {
  const ahead = trip(d.s.navigator, here(d.s)).filter((t) => t.leg.segment !== 'missed')
  return ahead.reverse().find((t) => t.leg.place) ?? null
}
export function safe(d: Desk, place: Place = d.s.flight.place): number | null { // the highest ground and mast within 10 NM, and 1,000 ft: 2,000 where that is above 5,000 ft (a guess at the unit's own reckoning)
  let highest = -Infinity
  for (let k = 0; k < 36; k++) for (const reach of [0, 0.33, 0.66, 1]) {
    const at = d.w.relief?.at({ ...place, latitude: place.latitude + (reach * 10 * MILE * Math.cos(k * 10 * D)) / 6371008, longitude: place.longitude + (reach * 10 * MILE * Math.sin(k * 10 * D)) / (6371008 * Math.cos(place.latitude)) })
    if (at) highest = Math.max(highest, at.height)
  }
  for (const o of d.w.database?.obstacles(place, 10 * MILE) ?? []) highest = Math.max(highest, o.place.altitude)
  if (highest === -Infinity) return null
  return Math.ceil((highest + (highest > 5000 * FOOT ? 2000 : 1000) * FOOT) / (100 * FOOT)) * 100 * FOOT
}
export const written = (d: Desk, time: number | null): Figure => (time === null ? { text: '__:__', unit: d.u.settings.clock.kind === 'utc' ? 'UTC' : 'LCL' } : units.hour(time, d.u.settings.clock))

// value is what a field reads now. An arrow is an angle on the map, up being the map's own way.
export function value(d: Desk, field: Datum): { label: string; figure: Figure; ink?: string; arrow?: number } {
  const { s, u } = d, set = u.settings, f = s.flight, r = read(s.navigator, here(s)), one = (text: string, unit = ''): Figure => ({ text, unit }), label = FIELDS[field][0]
  const angle = (a: number | null) => units.angle(a, s.variation, set.units)
  const figure = ((): Figure => {
    switch (field) {
      case 'waypoint': return one(r?.leg.name || '______')
      case 'height': { const ground = d.w.relief?.at(f.place); return units.altitude(ground ? f.place.altitude - ground.height : null, set.units) }
      case 'bearing': return angle(r?.bearing ?? null)
      case 'monoxide': return one('___', 'PPM')
      case 'airport': { const at = s.navigator.plan.destination; if (!at) return one('__._', 'NM'); const g = geodesic(f.place, at.place); return one(`${units.distance(g.distance, set.units).text}${units.distance(g.distance, set.units).unit} ${units.joined(angle(g.bearing))}`) }
      case 'distance': return units.distance(r?.distance ?? null, set.units)
      case 'remaining': return units.distance(goal(d)?.distance ?? null, set.units)
      case 'track': return angle(r?.course ?? null)
      case 'safe': return units.altitude(safe(d), set.units)
      case 'arrival': return written(d, r?.time == null ? null : f.time + r.time)
      case 'landing': { const t = goal(d)?.time; return written(d, t == null ? null : f.time + t) }
      case 'time': return one(units.span(r?.time ?? null))
      case 'arrivals': return one(units.span(goal(d)?.time ?? null))
      case 'flight': return one(s.transponder.flight || '________')
      case 'flow': { const flow = units.fuel(f.fuel.flow * 3600, s.profile.fuel.density, set.units); return one(flow.text, set.units.fuel === 'gallons' ? 'GPH' : `${flow.unit}/H`) }
      case 'speed': return units.speed(f.speed, set.units)
      case 'level': return units.altitude(f.place.altitude, set.units)
      case 'timer': return one(clock(total(u.watch, s.time)))
      case 'sector': return units.altitude(safe(d), set.units)
      case 'radio': { const nav = u.knob.mode !== 'nav', t = nav ? s.radio.tuned.nav1 : s.radio.tuned.com1; return one(shown(nav ? 'nav' : 'com', t.active, s.radio.spacing)) }
      case 'static': return units.temperature(f.outside, set.units)
      case 'total': return units.temperature(f.outside + (f.true * f.true) / 2009, set.units)
      case 'position': return one(position(f.place, set.form).join(' '))
      case 'radar': return units.altitude(f.height, set.units)
      case 'error': return r && f.speed > 2 ? one(String(Math.round(Math.abs(signed(f.track - r.course)) / D)), `°${signed(f.track - r.course) < 0 ? 'L' : 'R'}`) : one('___', '°')
      case 'heading': return angle(f.speed > 2 ? f.track : null)
      case 'clock': return units.hour(f.time, set.clock)
      case 'seconds': return units.hour(f.time, set.clock, true)
      case 'descent': { const v = set.vertical.on ? vertical(s.navigator, here(s)) : null; return one(units.span(v?.time ?? null)) }
      case 'trip': return one(clock(aloft(d)))
      case 'station': { const h = s.heard.nav1; return !h ? one('______') : h.kind === 'LOC' ? one(h.identifier) : one(`${h.identifier} ${units.joined(angle(h.radial + Math.PI))}`) }
      case 'required': { const v = set.vertical.on ? vertical(s.navigator, here(s)) : null; return units.climb(v?.required ?? null, set.units) }
      case 'wind': return f.true < 30 * KNOT ? units.wind(null, set.units) : f.wind.speed <= 2.5 * KNOT ? one('Wind Calm') : units.wind(f.wind.speed, set.units)
      case 'across': return r ? { ...units.distance(Math.abs(r.across), set.units), unit: units.distance(0, set.units).unit + (r.across < 0 ? ' L' : ' R') } : units.distance(null, set.units)
      case 'none': return one('')
    }
  })()
  const name = field === 'radio' ? (u.knob.mode === 'nav' ? 'COM' : 'NAV') : label
  return { label: name, figure, arrow: field === 'wind' && f.true >= 30 * KNOT && f.wind.speed > 2.5 * KNOT ? f.wind.from + Math.PI : undefined }
}
export const clock = (seconds: number): string => {
  const n = Math.floor(clamp(seconds, 0, 359999)), two = (x: number) => String(x).padStart(2, '0')
  return `${two(Math.floor(n / 3600))}:${two(Math.floor(n / 60) % 60)}:${two(n % 60)}`
}
// field writes one with its label over it, in a place that wide, from its middle and top. up is the way the map lies.
export function field(c: Context, d: Desk, which: Datum, x: number, y: number, wide: number, size: number, up = 0, label: string = INK.white): void {
  const v = value(d, which)
  if (which === 'none') return
  write(c, v.label, x, y, size * 0.55, label, 'center')
  const long = v.figure.text.length + v.figure.unit.length * 0.6, fit = Math.min(size, wide / (Math.max(3, long) * 0.6)), over = v.arrow === undefined ? 0 : size * 0.5
  put(c, v.figure, x - over, y + size * 0.95, fit, v.ink ?? INK.white, 'center')
  if (v.arrow !== undefined) {
    c.save()
    c.translate(x + (long * fit * 0.6) / 2 + size * 0.2, y + size * 0.95)
    c.rotate(v.arrow - up)
    line(c, [[0, size * 0.42], [0, -size * 0.3]], INK.white, 2.6)
    shape(c, [[0, -size * 0.48], [size * 0.18, -size * 0.12], [-size * 0.18, -size * 0.12]], INK.white)
    c.restore()
  }
}
export const pressure = (d: Desk): number => setting(d.s)
