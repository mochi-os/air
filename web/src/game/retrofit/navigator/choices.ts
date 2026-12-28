// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The pilot's own settings on the System page: alerts, units, sounds, the light behind
// the glass, the field in the right strip and the knob's shortcuts (2-95 to 2-101).

import { D, decimals, INK, MILE } from '../paint'
import { group, key, panel, type Widget, words, zone } from '../touch'
import * as units from '../units'
import type { Field } from './fields'
import { choose, grid, item, PAGE, quit, setting, type Sheet, slide, toggle } from './frame'
import { digits, number } from './keypad'
import { fielding, titled } from './map'
import { amount, keyed } from './measures'
import { place, PLACES } from './places'
import { ask, type Desk, type Page, type Settings, SLOTS } from './state'

const X = PAGE.x + 14, WIDTH = PAGE.w - 28

// ---- the alerts ----

const NAMES: Record<keyof Settings['alerts'], string> = { b: 'Class B/TMA/AWY', c: 'Class C/CTA', d: 'Class A/D', restricted: 'Restricted', military: 'MOA (Military)', other: 'Other' }
export function alerts(d: Desk, p: Page): Sheet {
  const { u } = d, set = u.settings, third = (WIDTH - 20) / 3
  if (p.ask === 'buffer') return amount(d, 'altitude', { title: 'Altitude Buffer', most: 4, top: 1500, shut: quit(d), done: (v) => { set.buffer = v } })
  if (p.ask === 'near') return amount(d, 'distance', { title: 'Arrival Proximity', places: 1, most: 4, top: 99.9 * MILE, shut: quit(d), done: (v) => { set.arrival.distance = v } })
  return {
    title: 'System – Alerts', sign: 'bell', widgets: [
      group(X - 6, 60, WIDTH + 12, 128, 'Airport', { size: 20 }), toggle(X + 6, 82, third, 92, 'Arrival', set.arrival.on, () => { set.arrival.on = !set.arrival.on }), setting(X + 16 + third, 82, third, 92, 'Proximity', units.distance(set.arrival.distance, set.units), set.arrival.on ? () => ask(d, 'near', keyed(d, 'distance', set.arrival.distance, 1)) : null),
      group(X - 6, 212, WIDTH + 12, 268, 'Airspace', { size: 20 }), ...grid((Object.keys(NAMES) as (keyof Settings['alerts'])[]).map((k) => item(NAMES[k], () => { set.alerts[k] = !set.alerts[k] }, { lamp: set.alerts[k], size: 21 })), X + 6, 232, WIDTH - 12, 3, 74, 8),
      setting(X + 6, 396, third - 4, 76, 'Altitude Buffer', units.altitude(set.buffer, set.units), () => ask(d, 'buffer', keyed(d, 'altitude', set.buffer)), { size: 19, large: 24 }), setting(X + 12 + third, 396, third - 4, 76, 'Popup Priority', set.priority === 'pilot' ? 'Pilot' : 'Copilot', () => { set.priority = set.priority === 'pilot' ? 'copilot' : 'pilot' }, { size: 19, large: 24 }),
    ],
  }
}

// ---- the units ----

const CHOICES = {
  altitude: ['Altitude / Vertical Speed', { feet: 'Feet (ft/fpm)', metres: 'Meters (m/mps)' }], distance: ['Distance / Speed', { nautical: 'Nautical Miles (NM/kt)', statute: 'Statute Miles (sm/mph)', metric: 'Kilometers (km/kph)' }],
  fuel: ['Fuel', { gallons: 'Gallons (gal)', imperial: 'Imperial Gallons (Ig)', kilograms: 'Kilograms (kg)', litres: 'Liters (lt)', pounds: 'Pounds (lb)' }], angle: ['NAV Angle', { magnetic: 'Magnetic (°)', true: 'True (°T)', user: 'User (°U)' }],
  pressure: ['Pressure', { inches: 'Inches in Mercury (in)', hectopascals: 'Hectopascals (hPa)', millibars: 'Millibars (mb)' }], temperature: ['Temperature', { celsius: 'Celsius (°C)', fahrenheit: 'Fahrenheit (°F)' }],
} as const
export const FORMS: Record<Settings['form'], string> = { degrees: 'LAT/LON DD.D°', minutes: "LAT/LON DD°MM.M'", seconds: `LAT/LON DD°MM'SS"`, military: 'MGRS', mercator: 'UTM', swiss: 'Swiss Grid', irish: 'Irish Grid', british: 'British National Grid' }
export function measured(d: Desk, p: Page): Sheet {
  const set = d.u.settings, u = set.units as unknown as Record<string, string>, asked = p.ask, which = CHOICES[asked as keyof typeof CHOICES] as readonly [string, Record<string, string>] | undefined, side = set.units.offset
  if (p.ask === 'offset') { const west = p.about.name === 'west'; return number(d, { title: 'Magnetic Variation', unit: west ? '°W' : '°E', most: 3, least: 0, top: 179, keys: [{ words: west ? 'East' : 'West', press: () => { p.about = { ...p.about, name: west ? 'east' : 'west' } } }], shut: quit(d), done: (n) => { set.units.offset = (west ? -n : n) * D } }) }
  return {
    title: 'System – Units', sign: 'ruler',
    over: which ? choose(d, `Select ${which[0]}`, Object.entries(which[1]).map(([k, name]) => [name, k] as const), u[asked], (k) => { u[asked] = k }, 520) : p.ask === 'form' ? choose(d, 'Select Position Format', (Object.keys(FORMS) as Settings['form'][]).map((k) => [FORMS[k], k] as const), set.form, (k) => { set.form = k }, 520) : null,
    widgets: grid([
      ...(['altitude', 'distance', 'fuel'] as const).map((k) => item(CHOICES[k][0], () => ask(d, k), { value: (CHOICES[k][1] as Record<string, string>)[u[k]], size: 20, large: 23 })),
      item('Magnetic Variation', set.units.angle === 'user' ? () => { p.about = { ...p.about, name: side < 0 ? 'west' : 'east' }; ask(d, 'offset', digits(Math.abs(side) / D)) } : null, { value: set.units.angle === 'user' ? `${Math.round(Math.abs(side) / D)}°${side < 0 ? 'W' : 'E'}` : `${Math.round(Math.abs(d.s.variation) / D)}°${d.s.variation < 0 ? 'W' : 'E'}`, size: 20, large: 26 }),
      ...(['angle'] as const).map((k) => item(CHOICES[k][0], () => ask(d, k), { value: CHOICES[k][1][set.units.angle], size: 20, large: 24 })),
      item('Position Format', () => ask(d, 'form'), { value: FORMS[set.form], size: 20, large: 23 }),
      ...(['pressure', 'temperature'] as const).map((k) => item(CHOICES[k][0], () => ask(d, k), { value: (CHOICES[k][1] as Record<string, string>)[u[k]], size: 20, large: 23 })),
    ], X, 58, WIDTH, 3, 126, 12),
  }
}

// ---- the sounds ----

export function audio(d: Desk, p: Page): Sheet {
  const { u, s } = d, set = u.settings, x = PAGE.x + 150, w = PAGE.w - 300, level = Math.round(set.click * 100)
  const by = (way: number) => (): void => { set.click = Math.max(0, Math.min(1, (level + way * 5) / 100)) }
  return {
    title: 'System – Audio', sign: 'speaker', turn: (_, clicks) => by(clicks)(), over: p.ask === 'calls' ? slide(d, 'Voice Callouts', [{ columns: 1, high: 96, items: [item('Altitude Callouts', () => ask(d, 'heights'))] }]) : p.ask === 'heights' ? slide(d, 'Altitude Callouts', [{ columns: 5, high: 92, items: [500, 400, 300, 200, 100, 50, 40, 30, 20, 10].map((h) => item(`${h} ft`, h >= 100 || s.flight.height !== null ? () => { s.terrain.calls = s.terrain.calls.includes(h) ? s.terrain.calls.filter((o) => o !== h) : [...s.terrain.calls, h] } : null, { lamp: s.terrain.calls.includes(h) })) }]) : null,
    widgets: [
      group(x - 14, 84, w + 28, 164, 'Click Volume', { size: 22 }), key(x, 112, 110, 118, '', by(-1), { sign: 'left', name: 'click less' }), key(x + w - 110, 112, 110, 118, '', by(1), { sign: 'right', name: 'click more' }),
      panel(x + 118, 112, w - 236, 118, { tint: INK.black, name: 'level', paint: (c) => {
        const wide = w - 236 - 60, at = (n: number): number => 30 + wide * n, wedge = (n: number, ink: string): void => { c.beginPath(); c.moveTo(30, 104); c.lineTo(at(n), 104); c.lineTo(at(n), 104 - 82 * n); c.closePath(); c.fillStyle = ink; c.fill() }
        wedge(1, '#3a4048')
        if (set.click > 0) wedge(set.click, INK.cyan)
      } }), words(x + 138, 146, `${level}%`, 30, { ink: INK.cyan }),
      key(x, 290, w, 100, 'Voice Callouts', () => ask(d, 'calls'), { size: 28 }),
    ],
  }
}

// ---- the light ----

export function light(d: Desk): Sheet {
  const { u } = d, set = u.settings, by = (way: number) => (): void => { set.light = Math.max(-0.9, Math.min(0.5, Math.round((set.light + way * 0.05) * 200) / 200)) }, middle = PAGE.x + PAGE.w / 2, w = 460, shades = 11, wide = PAGE.w / shades
  return {
    title: 'System – Backlight', sign: 'light', turn: (_, clicks) => by(clicks)(), widgets: [
      words(middle, 130, 'Level', 22, { align: 'center', ink: INK.label }), words(middle, 170, `${Math.round(Math.max(0.1, Math.min(1, 1 + set.light)) * 100)}%`, 40, { align: 'center' }), key(middle - w / 2, 220, 110, 110, '', by(-1), { sign: 'left', name: 'light less' }), key(middle + w / 2 - 110, 220, 110, 110, '', by(1), { sign: 'right', name: 'light more' }),
      panel(middle - w / 2 + 116, 220, w - 232, 110, { tint: INK.black, name: 'offset' }), words(middle, 248, 'Manual Offset', 20, { align: 'center', ink: INK.label }), words(middle, 292, `${set.light < 0 ? '-' : '+'}${decimals(Math.abs(set.light) * 100, 1)}%`, 34, { align: 'center', ink: INK.cyan }),
      zone(PAGE.x, 396, PAGE.w, 88, { name: 'greys', paint: (c) => { for (let k = 0; k < shades; k++) { const n = Math.round((k / (shades - 1)) * 255); c.fillStyle = `rgb(${n}, ${n}, ${n})`; c.fillRect(k * wide, 0, wide + 1, 88) } } }),
    ],
  }
}

// ---- the strip and the knob ----

export function strip(d: Desk, p: Page): Sheet { // the one field outside the map that this unit has: in its right strip (3-47)
  const set = d.u.settings
  return {
    title: 'System – User Fields', sign: 'fields', over: p.ask === 'field' ? fielding(d, set.side, (f: Field) => { set.side = f }) : null,
    widgets: [setting(PAGE.x + 200, 150, PAGE.w - 400, 130, 'User Field 1', titled(set.side), () => ask(d, 'field'), { size: 24, large: 30 }), key(PAGE.x + 200, 300, PAGE.w - 400, 100, 'Restore Defaults', () => { set.side = 'arrivals' }, { size: 26 })],
  }
}
const named = (code: string): string => (code === 'OFF' ? 'Off' : place(code)?.title ?? code)
export function slots(d: Desk, p: Page): Sheet {
  const set = d.u.settings, at = Number(p.ask.slice(5)), wide = (WIDTH - 20) / 3
  const keys: Widget[] = set.slots.map((code, i) => setting(X + (i % 3) * (wide + 10), 58 + Math.floor(i / 3) * 132, wide, 122, `Knob Slot ${i + 1}`, named(code), i === 0 || i === 8 ? null : () => ask(d, `slot ${i}`), { size: 22, large: 25 }))
  return {
    title: 'System – Page Shortcuts', sign: 'slots', menu: () => ask(d, 'menu'), widgets: keys,
    over: p.ask === 'menu' ? slide(d, 'Page Shortcuts Menu', [{ columns: 2, high: 96, items: [item('Restore Defaults', () => { set.slots = [...SLOTS]; quit(d)() })] }])
      : p.ask.startsWith('slot ') ? choose(d, `Select Page for Slot ${at + 1}`, [...Object.keys(PLACES).filter((k) => k !== 'NAV' && k !== 'NRST').map((k) => [`${k} - ${named(k)}`, k] as const), ['OFF - Do Not Display', 'OFF'] as const], set.slots[at], (k) => { set.slots = set.slots.map((o, i) => (i === at ? k : k !== 'OFF' && o === k ? 'OFF' : o)) }, 600) : null,
  }
}
