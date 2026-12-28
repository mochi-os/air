// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the display's tests share: the unit in a helicopter over Midway, time going by, a
// finger on either side of the glass, and a flight plan with an approach.

import { type Kit, kit } from '../chart'
import type { Flight } from '../flight'
import { D } from '../paint'
import { begin, step as advance, type Suite, type World } from '../suite'
import { flight, make, type Page, paper, type Paper, place, poke, profile, see, tap } from '../testing'
import type { Airport } from '../../garmin/database'
import { adopt, activate } from '../../garmin/guidance'
import { arrive, fresh as empty, load } from '../../garmin/plan'
import * as display from './index'
import { type Half, page, type Room, type Unit, wide } from './state'

export interface Bench {
  u: Unit
  s: Suite
  w: World
  k: Kit
  map: Page // a finger on each side
  flight: Page
  run: (seconds: number, each?: number) => void
  draw: () => Paper
  on: (side: Half, ...path: string[]) => void // touches each of these in turn
  text: (side?: Half) => string // every word on a side
  open: (...trail: string[]) => void // a page by its name
  page: () => string
  hold: (key: string, seconds: number) => void
}
export function bench(w: World, o: Partial<Flight> = {}): Bench {
  const s = begin(profile, flight({ place: place(28.12, -177.3, 1200), ...o }), 'M-OCHI', w), k = kit(make), u = display.fresh(s, w)
  const room = (half: Half): Room => ({ u, s, w, k, p: u[half], wide: half === 'map' ? wide(u) : display.WIDE - wide(u) })
  const side = (half: Half): Page => ({ touching: u[half].touching, layout: () => display.layout(room(half), half), now: () => u.clock })
  const b: Bench = {
    u, s, w, k, map: side('map'), flight: side('flight'),
    run: (seconds, each = 0.1) => { for (let t = 0; t < seconds - 1e-9; t += each) { advance(s, s.flight, w, each); display.step(u, s, w, each) } },
    draw: () => { const p = paper(); display.draw(p.c, u, s, w, k); return p },
    on: (half, ...path) => { for (const words of path) tap(side(half), words) },
    text: (half = 'map') => see(side(half).layout()),
    open: (...trail) => { u.trail = ['home', ...trail.filter((t) => t !== 'home')]; u.map.windows = [] },
    page: () => page(u),
    hold: (key, seconds) => { display.push(u, s, w, key, true); b.run(seconds); display.push(u, s, w, key, false) },
  }
  b.run(0.2)
  return b
}
export const touching = (b: Bench, half: Half): Page => (half === 'map' ? { ...b.map, touching: b.u.map.touching } : { ...b.flight, touching: b.u.flight.touching })
export { poke }

// approach loads the satellite approach to Midway's runway 06, with the leg to the runway flown.
export function approach(b: Bench): Airport {
  const d = b.w.database!, field = d.waypoint(d.named('PMDY')[0]) as Airport, way = field.procedures[0]
  adopt(b.s.navigator, load(arrive(empty(''), field), field, way, way.transitions[0], way.runway))
  activate(b.s.navigator, b.s.navigator.legs.find((l) => l.role === 'missed')!.key)
  return field
}
export const FINAL: Partial<Flight> = { place: place(28.155, -177.515, 1550), pressure: 1550 * 0.3048, height: 1500 * 0.3048, heading: 66 * D, track: 68 * D, airspeed: 46.3, true: 47.3, speed: 45.3, climb: -2.6, pitch: -2 * D }
