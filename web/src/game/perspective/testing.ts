// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the tests share: a quiet cruise at 3,000 ft to start from, and a hand on the touch controllers.

import { bar, desk, down, layout, up } from './controller'
import type { Context, Make } from '../garmin/map'
import type { Flight } from './flight'
import { D, FOOT, INCH, KNOT, PSI } from './paint'
import type { Kit } from './pane'
import { furthest, type Layout, top, type Widget } from './touch'
import type { Unit, World } from './unit'

export const flight = (o: Partial<Flight> = {}): Flight => ({
  time: 1734441546, place: { latitude: 0.68, longitude: -1.65, altitude: 3000 * FOOT }, position: true, pressure: 3000 * FOOT, setting: 29.92 * INCH, height: 2000 * FOOT, grounded: false,
  trim: 0, trimming: true, pitch: 0, roll: 0, heading: 250 * D, turn: 0, slip: 0, load: 1, airspeed: 110 * KNOT, true: 115 * KNOT, quickening: 0, track: 250 * D, speed: 115 * KNOT, climb: 0, lift: 0.3, stalling: false, spinning: false, outside: 9, wind: { from: 290 * D, speed: 12 * KNOT }, flap: 0, lever: 0,
  engine: { running: true, starter: false, power: 0.65, speed: 2500 * Math.PI / 30, manifold: 28 * INCH, flow: 19 * 0.00378541 * 719 / 3600, heads: [204, 201, 199, 203, 202, 200], exhaust: [843, 830, 816, 838, 822, 825], oil: { pressure: 45 * PSI, temperature: 100 }, induction: 12, pump: 'boost', alternate: false },
  power: { essential: 28.5, main: [28.4, 28.5], batteries: [1, 1], alternators: [20, 9] },
  supplies: { fuel: [22 * 2.7216, 22 * 2.7216], selector: 'left', automatic: false, oxygen: 1001 * PSI, breathing: false, ice: 8.1 * 0.00378541, protection: 'off', endurance: { normal: 4740, high: 2340, maximum: 1140 } }, weight: 3200 * 0.45359237, brake: false, doors: { cabin: false, baggage: false }, heat: true, hours: 42.3, flown: 1210, others: [], ...o,
})

// ---- a hand on a touch controller ----

// see is every word a controller's page shows, as one text.
export function see(u: Unit, w: World, side: 0 | 1 = 0): string {
  const l = layout(desk(u, w, null, side)), read = (m: Layout): string[] => [m.title, ...m.widgets.concat(m.list?.widgets ?? []).flatMap((x) => [x.words ?? '', x.value ?? '', x.under ?? '']), ...(m.enter ? [m.enter.words] : []), ...(m.over ? read(m.over) : [])]
  return read(l).filter(Boolean).join(' | ')
}
// touch presses the thing that says these words, on the page or its button bar, scrolling a list to it. NTH picks among several.
export function touch(u: Unit, w: World, say: string, side: 0 | 1 = 0, nth = 0, k: Kit | null = null): void {
  const x = desk(u, w, k, side), l = layout(x), front = top(l), says = (m: Widget) => !!(m.press || m.slide) && !m.off && [m.words, m.value, m.icon].some((t) => t?.replace(/\n/g, ' ') === say)
  const listed = (front.list?.widgets ?? []).filter(says), fixed = [...front.widgets.filter(says), ...bar(x, l).filter(says)], all = [...listed.map((m) => ({ m, list: true })), ...fixed.map((m) => ({ m, list: false }))], hit = all[nth]
  if (!hit) throw new Error(`nothing says "${say}" to touch on: ${see(u, w, side)}`)
  let px = hit.m.x + hit.m.w / 2, py = hit.m.y + hit.m.h / 2
  if (hit.list) {
    const s = front.list!
    x.c.scroll[s.name] = Math.max(0, Math.min(furthest(s), py - s.h / 2))
    px = Math.min(px + s.x, s.x + s.w - 6)
    py += s.y - x.c.scroll[s.name]
  }
  down(u, w, k, side, px, py)
  up(u, w, k, side, px, py)
}

// ---- something to draw on ----

// paper is a canvas that keeps the words written on it and refuses what is not a number, or a state saved and never put back.
export interface Paper { c: Context; words: { text: string; size: number }[]; depth: () => number }
export function paper(): Paper {
  const words: Paper['words'] = [], held: Record<string, unknown> = { font: '10px sans', globalAlpha: 1 }
  let depth = 0
  const size = () => Number(/([\d.]+)px/.exec(String(held.font))?.[1] ?? 10)
  const own: Record<string, (...a: never[]) => unknown> = {
    save: () => { depth++ }, restore: () => { if (--depth < 0) throw new Error('restored more often than saved') },
    measureText: (text: string) => ({ width: text.length * size() * 0.55 }), createLinearGradient: () => ({ addColorStop: () => undefined }), createRadialGradient: () => ({ addColorStop: () => undefined }),
    createImageData: (width: number, height: number) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }), getTransform: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }),
    fillText: (text: string, x: number, y: number) => { if (!Number.isFinite(x + y)) throw new Error(`"${text}" written nowhere`); words.push({ text, size: size() }) },
  }
  const c = new Proxy(held, {
    get: (_, name: string) => own[name] ?? (name in held ? held[name] : (...a: unknown[]) => { for (const n of a) if (typeof n === 'number' && !Number.isFinite(n)) throw new Error(`${name} given ${a.join(', ')}`) }),
    set: (_, name: string, value) => { if (typeof value === 'number' && !Number.isFinite(value)) throw new Error(`${name} set to ${value}`); held[name] = value; return true },
  })
  return { c: c as unknown as Context, words, depth: () => depth }
}
export const make: Make = () => ({ canvas: {} as CanvasImageSource, context: paper().c })
