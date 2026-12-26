// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What an aircraft's own cockpit reads its fuel, a weight and a distance in
// (airframes.json units), for what the game shows a player outside it. The
// flight is in kilograms and metres, and the fuel a player sets is kept, and
// sent to a match, in pounds, whatever the aircraft.
import { airframe } from './airframes'

const POUND = 1 / 2.2046 // kg, as the server reads a join's fuel (world games/air/stores.go)

// MASS is each unit's kilograms: a gallon is the US one, of avgas, 6 lb.
export const MASS = { lb: POUND, kg: 1, gal: 6 * POUND }

// METRES is each unit's metres, and WRITTEN how a distance in it is lettered.
export const METRES = { nm: 1852, km: 1000 }
export const WRITTEN = { nm: 'NM', km: 'km' }

export interface Units {
  fuel: keyof typeof MASS
  weight: 'lb' | 'kg'
  distance: keyof typeof METRES
}

// Tank is how a player sets an aircraft's internal fuel: in its fuel unit, by
// steps of so many, from the least a flight starts on to all it holds.
export interface Tank {
  unit: Units['fuel']
  step: number
  least: number
  most: number
}

const LIGHT = 2000 * POUND // kg: a light aircraft's tank holds less, and is counted finer
const STEPS = { lb: [100, 10], kg: [50, 5], gal: [1, 1] }

export function tank(kind?: string): Tank {
  const { fuel, units } = airframe(kind), light = fuel < LIGHT, unit = units.fuel, step = STEPS[unit][light ? 1 : 0]
  const least = (light ? fuel / 8 : 1500 * POUND) / MASS[unit] / step
  return { unit, step, least: Math.ceil(least - 1e-6) * step, most: Math.round(fuel / MASS[unit] / step) * step }
}

// gauged is a fuel kept in pounds as the player sets it, and pounds the other
// way.
export function gauged(fuel: number, kind?: string): number {
  const { unit, step } = tank(kind)
  return Math.round((fuel * POUND) / MASS[unit] / step) * step
}
export function pounds(fuel: number, kind?: string): number {
  return Math.round((fuel * MASS[tank(kind).unit]) / POUND)
}
