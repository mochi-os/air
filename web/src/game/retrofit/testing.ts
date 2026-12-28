// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the units' tests share: a flight along the lake shore at Midway's height above
// the sea and a thousand feet more, the world about it, a canvas that keeps what is
// written on it, and a finger.

import { Database } from '../garmin/database'
import type { Context, Make } from '../garmin/map'
import midway from '../garmin/midway.json'
import { read } from '../garmin/records'
import { Relief } from '../garmin/terrain'
import type { Flight, Profile } from './flight'
import { D, FOOT, KNOT } from './paint'
import { type World } from './suite'
import { find, furthest, type Layout, scrolled, top, touch, type Touching, type Widget } from './touch'

export const place = (latitude: number, longitude: number, feet = 0) => ({ latitude: latitude * D, longitude: longitude * D, altitude: feet * FOOT })
export const flight = (o: Partial<Flight> = {}): Flight => ({
  time: 1766570400, place: place(28.3, -177.4, 1000), pressure: 1000 * FOOT, setting: 101325, height: 1000 * FOOT, grounded: false, pitch: 0, roll: 0, heading: 250 * D, turn: 0, slip: 0, load: 1,
  airspeed: 110 * KNOT, true: 112 * KNOT, quickening: 0, track: 250 * D, speed: 115 * KNOT, climb: 0, outside: 13, wind: { from: 40 * D, speed: 5 * KNOT }, fuel: { mass: 300, flow: 0.045 }, weight: 1900, flown: 600, others: [], ...o,
})
export const profile: Profile = {
  name: 'Test', rotor: true, tape: { least: 20, marks: () => [{ from: 0, to: 155, colour: 'green' }], never: () => 155 }, speeds: [{ name: 'Best climb', label: 'Y', speed: 65 }], glide: { ratio: 4.3, speed: 65 },
  fuel: { density: 790, capacity: 426, reserve: 1200 }, weight: { empty: 1300, most: 2250 }, lists: [{ name: 'Before start', items: [{ ask: 'Seat belts', answer: 'Fastened' }, { ask: 'Fuel lever', answer: 'Forward' }] }],
}
// world is Midway's fields and beacons with flat sea round them, or ground of a height, m.
export async function world(ground: ((place: { latitude: number; longitude: number }) => number) | null = null): Promise<World> {
  const database = new Database(read(midway)), at = place(28.2, -177.38)
  await database.load(at, 60 * 1852)
  const relief = new Relief((p) => (ground ? { height: ground(p), water: false } : { height: 0, water: true }))
  while (relief.fill(at, 30000, 0, 100000));
  return { database, relief, variation: () => 9 * D }
}

// ---- something to draw on ----

// paper is a canvas that keeps the words written on it, and refuses what is not a number and a state put back that was never saved.
export interface Paper { c: Context; words: { text: string; size: number; colour: string }[]; depth: () => number; marks: () => number }
export function paper(): Paper {
  const words: Paper['words'] = [], held: Record<string, unknown> = { font: '10px sans', globalAlpha: 1 }
  let depth = 0, marks = 0
  const size = () => Number(/([\d.]+)px/.exec(String(held.font))?.[1] ?? 10), shade = () => ({ addColorStop: () => undefined })
  const own: Record<string, (...a: never[]) => unknown> = {
    save: () => { depth++ }, restore: () => { if (--depth < 0) throw new Error('restored more often than saved') },
    measureText: (text: string) => ({ width: text.length * size() * 0.55 }), createLinearGradient: shade, createRadialGradient: shade, createConicGradient: shade, fill: () => { marks++ }, stroke: () => { marks++ }, fillRect: () => { marks++ },
    createImageData: (width: number, height: number) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }), getTransform: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }),
    fillText: (text: string, x: number, y: number) => { if (!Number.isFinite(x + y)) throw new Error(`"${text}" written nowhere`); words.push({ text, size: size(), colour: String(held.fillStyle) }) },
  }
  const c = new Proxy(held, {
    get: (_, name: string) => own[name] ?? (name in held ? held[name] : (...a: unknown[]) => { for (const n of a) if (typeof n === 'number' && !Number.isFinite(n)) throw new Error(`${name} given ${a.join(', ')}`) }),
    set: (_, name: string, value) => { if (typeof value === 'number' && !Number.isFinite(value)) throw new Error(`${name} set to ${value}`); held[name] = value; return true },
  })
  return { c: c as unknown as Context, words, depth: () => depth, marks: () => marks }
}
export const make: Make = () => ({ canvas: {} as CanvasImageSource, context: paper().c })

// ---- a finger on a page ----

export interface Page { touching: Touching; layout: () => Layout; now: () => number }
const written = (w: Widget): string[] => [w.words ?? '', typeof w.value === 'string' ? w.value : w.value ? `${w.value.text}${w.value.unit}` : '', w.name ?? '', w.sign ?? ''].filter(Boolean)
// see is every word a page shows, the window over it first, as one text.
export const see = (l: Layout): string => [...(l.over ? [see(l.over)] : []), ...l.widgets.flatMap(written), ...(l.lists ?? []).flatMap((s) => s.widgets.flatMap(written))].join(' | ')
const live = (w: Widget): boolean => !w.off && !!(w.press || w.tap || w.slide || w.hold)
// lit is everything on the front page a finger can work.
export const lit = (l: Layout): { widget: Widget; list: string }[] => [...top(l).widgets.filter(live).map((widget) => ({ widget, list: '' })), ...(top(l).lists ?? []).flatMap((s) => s.widgets.filter(live).map((widget) => ({ widget, list: s.name })))]
function at(p: Page, widget: Widget, list: string): [number, number] {
  const s = (top(p.layout()).lists ?? []).find((x) => x.name === list)
  let x = widget.x + widget.w / 2, y = widget.y + widget.h / 2
  if (s) {
    p.touching.scroll[s.name] = Math.max(0, Math.min(furthest(s), y - s.h / 2))
    x = Math.min(x + s.x, s.x + s.w - 6)
    y += s.y - scrolled(p.touching, s)
  }
  return [x, y]
}
// tap puts a finger on the nth thing of the front page that says these words, scrolling a list to it, and lifts it.
export function tap(p: Page, words: string, nth = 0): void {
  const hit = lit(p.layout()).filter((x) => written(x.widget).some((t) => t.replace(/\n/g, ' ') === words))[nth]
  if (!hit) throw new Error(`nothing says "${words}" to touch on: ${see(p.layout())}`)
  poke(p, hit.widget, hit.list)
}
export function poke(p: Page, widget: Widget, list: string): void {
  const [x, y] = at(p, widget, list), under = find(p.layout(), p.touching, x, y).widget
  if (!under || (under.name ?? under.words) !== (widget.name ?? widget.words)) throw new Error(`"${widget.name ?? widget.words}" is covered by "${under?.name ?? under?.words}"`)
  touch(p.touching, p.layout, x, y, 'down', 0, p.now())
  touch(p.touching, p.layout, x, y, 'up', 0, p.now())
}
