// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The pilot's units, which each display is set to by itself, and how a value is
// written in them: its figures and its unit apart, since the units are lettered
// smaller. A value there is none of is written as dashes or lines, never left out.

import { bearing, clamp, decimals, FOOT, GALLON, INCH, KNOT, MILE, MINUTE, POUND } from '../garmin/draw'
import { turned } from '../garmin/path'

export interface Units {
  angle: 'magnetic' | 'true' | 'user'
  offset: number // the pilot's own variation, east positive, where the angle is 'user'
  distance: 'nautical' | 'statute' | 'metric' // speeds too
  altitude: 'feet' | 'metres' // climb too
  pressure: 'inches' | 'hectopascals' | 'millibars'
  temperature: 'celsius' | 'fahrenheit'
  wind: 'nautical' | 'statute' | 'metric' | 'metres'
  fuel: 'gallons' | 'imperial' | 'litres' | 'pounds' | 'kilograms'
}
export const UNITS: Units = { angle: 'magnetic', offset: 0, distance: 'nautical', altitude: 'feet', pressure: 'hectopascals', temperature: 'celsius', wind: 'nautical', fuel: 'kilograms' }

// Figure is a value as it is written.
export interface Figure { text: string; unit: string }
const none = (text: string, unit: string): Figure => ({ text, unit })
const LONG = { nautical: [MILE, 'NM'], statute: [1609.344, 'SM'], metric: [1000, 'KM'] } as const
const FAST = { nautical: [KNOT, 'KT'], statute: [0.44704, 'MPH'], metric: [1 / 3.6, 'KPH'], metres: [1, 'M/S'] } as const

// distance is to a tenth below a hundred, and whole beyond.
export function distance(metres: number | null, u: Units): Figure {
  const [size, unit] = LONG[u.distance]
  if (metres === null) return none('__._', unit)
  const n = metres / size
  return { text: n < 99.95 ? decimals(Math.max(0, n), 1) : String(Math.round(n)), unit }
}
// near is a short length: feet or metres under a tenth of the larger unit, as a map's scale writes them.
export function near(metres: number, u: Units): Figure {
  const [size, unit] = LONG[u.distance]
  if (metres >= size * 0.29) return { text: String(Number(decimals(metres / size, 1))), unit }
  return u.distance === 'metric' ? { text: String(Math.round(metres)), unit: 'M' } : { text: String(Math.round(metres / FOOT)), unit: 'FT' }
}
export function speed(rate: number | null, u: Units): Figure {
  const [size, unit] = FAST[u.distance]
  return rate === null ? none('___', unit) : { text: String(Math.round(rate / size)), unit }
}
export function wind(rate: number | null, u: Units): Figure {
  const [size, unit] = FAST[u.wind]
  return rate === null ? none('__', unit) : { text: String(Math.round(rate / size)), unit }
}
export function altitude(metres: number | null, u: Units): Figure {
  const unit = u.altitude === 'feet' ? 'FT' : 'M'
  return metres === null ? none('_____', unit) : { text: String(Math.round(u.altitude === 'feet' ? metres / FOOT : metres)), unit }
}
export function climb(rate: number | null, u: Units): Figure {
  const unit = u.altitude === 'feet' ? 'FPM' : 'M/S'
  return rate === null ? none('____', unit) : { text: u.altitude === 'feet' ? String(Math.round(rate / MINUTE)) : decimals(rate, 1), unit }
}
export function pressure(pascals: number | null, u: Units): Figure {
  if (u.pressure === 'inches') return { text: pascals === null ? '__.__' : decimals(pascals / INCH, 2), unit: 'IN' }
  return { text: pascals === null ? '____' : String(Math.round(pascals / 100)), unit: u.pressure === 'millibars' ? 'MB' : 'HPA' }
}
export function temperature(celsius: number | null, u: Units): Figure {
  const unit = u.temperature === 'celsius' ? '°C' : '°F'
  return celsius === null ? none('___', unit) : { text: String(Math.round(u.temperature === 'celsius' ? celsius : celsius * 1.8 + 32)), unit }
}
const HELD = { gallons: [GALLON, 'GAL'], imperial: [0.00454609, 'IG'], litres: [0.001, 'LT'], pounds: [POUND, 'LB'], kilograms: [1, 'KG'] } as const
// fuel is an amount of fuel of a density, kg/m³: by volume or by weight.
export function fuel(mass: number | null, density: number, u: Units): Figure {
  const [size, unit] = HELD[u.fuel]
  if (mass === null) return none('___', unit)
  const n = Math.max(0, u.fuel === 'pounds' || u.fuel === 'kilograms' ? mass / size : mass / density / size)
  return { text: n < 99.95 ? decimals(n, 1) : String(Math.round(n)), unit }
}
// north is what an angle is measured from: how far east of true.
export const north = (variation: number, u: Units): number => (u.angle === 'magnetic' ? variation : u.angle === 'user' ? u.offset : 0)
// angle is a true bearing written in the pilot's angle: 001 to 360, with a T after a true one.
export function angle(bearing_: number | null, variation: number, u: Units): Figure {
  const unit = u.angle === 'magnetic' ? '°' : u.angle === 'true' ? '°T' : '°U'
  return bearing_ === null ? none('___', unit) : { text: bearing(turned(bearing_ - north(variation, u))), unit }
}
export const joined = (f: Figure): string => `${f.text}${f.unit}`

// span is a time left: minutes and seconds under an hour, else hours and minutes.
export function span(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds)) return '__:__'
  const s = Math.max(0, Math.round(seconds)), two = (n: number) => String(n).padStart(2, '0')
  return s < 3600 ? `${two(Math.floor(s / 60))}:${two(s % 60)}` : `${two(clamp(Math.floor(s / 3600), 0, 99))}+${two(Math.floor(s / 60) % 60)}`
}
// hour is a time of day: UTC, or local by its offset in hours, on a clock of 24 hours or of 12.
export function hour(time: number, how: { kind: 'utc' | 'local' | 'twelve'; offset: number }, seconds = false): Figure {
  const t = Math.floor(time + (how.kind === 'utc' ? 0 : how.offset * 3600)), h = ((Math.floor(t / 3600) % 24) + 24) % 24, two = (n: number) => String(n).padStart(2, '0')
  const rest = `:${two(((Math.floor(t / 60) % 60) + 60) % 60)}${seconds ? `:${two(((t % 60) + 60) % 60)}` : ''}`
  return how.kind === 'twelve' ? { text: `${h % 12 || 12}${rest}`, unit: h < 12 ? 'AM' : 'PM' } : { text: `${two(h)}${rest}`, unit: how.kind === 'utc' ? 'UTC' : 'LCL' }
}
// place is a latitude and longitude in one of the forms a pilot may choose.
export type Form = 'minutes' | 'seconds' | 'degrees'
export function place(at: { latitude: number; longitude: number }, form: Form = 'minutes'): [string, string] {
  const one = (radians: number, sides: string, wide: number): string => {
    const a = (Math.abs(radians) * 180) / Math.PI, side = sides[radians < 0 ? 1 : 0]
    if (form === 'degrees') return `${side} ${decimals(a, 5).padStart(wide + 6, '0')}°`
    const unit = form === 'minutes' ? 1000 : 60 * 10, whole = Math.round(a * 60 * unit), degrees = Math.floor(whole / (60 * unit)), left = whole - degrees * 60 * unit // rounded first, so that 60 minutes never shows
    if (form === 'minutes') return `${side} ${String(degrees).padStart(wide, '0')}°${decimals(left / 1000, 3).padStart(6, '0')}'`
    return `${side} ${String(degrees).padStart(wide, '0')}°${String(Math.floor(left / 600)).padStart(2, '0')}'${decimals((left % 600) / 10, 1).padStart(4, '0')}"`
  }
  return [one(at.latitude, 'NS', 2), one(at.longitude, 'EW', 3)]
}
