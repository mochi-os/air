// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Amounts as the pilot keys them, in the units he has chosen, and as the unit keeps them.

import { FOOT, INCH, KNOT, MILE } from '../paint'
import { digits, type Number as Asked, number } from './keypad'
import type { Sheet } from './frame'
import type { Desk } from './state'

export type Measure = 'distance' | 'altitude' | 'speed' | 'pressure'
export const measure = (d: Desk, which: Measure): { unit: string; size: number; places: number } => {
  const u = d.u.settings.units
  switch (which) {
    case 'distance': return { nautical: { unit: 'NM', size: MILE, places: 0 }, statute: { unit: 'SM', size: 1609.344, places: 0 }, metric: { unit: 'KM', size: 1000, places: 0 } }[u.distance]
    case 'speed': return { nautical: { unit: 'KT', size: KNOT, places: 0 }, statute: { unit: 'MPH', size: 0.44704, places: 0 }, metric: { unit: 'KPH', size: 1 / 3.6, places: 0 } }[u.distance]
    case 'altitude': return u.altitude === 'feet' ? { unit: 'FT', size: FOOT, places: 0 } : { unit: 'M', size: 1, places: 0 }
    case 'pressure': return u.pressure === 'inches' ? { unit: 'IN', size: INCH, places: 2 } : { unit: u.pressure === 'millibars' ? 'MB' : 'HPA', size: 100, places: 0 }
  }
}
// amount is the keypad for one; least, top and what done is given are in metres, metres a second or pascals.
export function amount(d: Desk, which: Measure, o: Asked): Sheet {
  const m = measure(d, which)
  return number(d, { ...o, unit: m.unit, places: o.places ?? m.places, least: o.least === undefined ? undefined : o.least / m.size, top: o.top === undefined ? undefined : o.top / m.size, done: (v) => o.done(v * m.size) })
}
// keyed is the text such a keypad starts with.
export const keyed = (d: Desk, which: Measure, value: number, places?: number): string => { const m = measure(d, which); return digits(value / m.size, places ?? m.places) }
