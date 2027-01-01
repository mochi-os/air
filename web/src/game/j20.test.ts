// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { carriage, CONTACTS, type Points, row, value } from './j20'
import type { Jet } from './raptor'

const degrees = (n: number) => (n * Math.PI) / 180
const jet = (rudder = 0, toe = 0, bays: Jet['bays'] = {}): Jet => ({ surfaces: { stabL: 0, stabR: 0, rudder: degrees(rudder) }, toe: degrees(toe), pressure: 0, bays })

describe('value', () => {
  it('turns the fins whole, together for yaw and apart to brake, no further than their throw', () => {
    expect(value('rudder.left', jet(10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.right', jet(10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.left', jet(10, -20))).toBeCloseTo(degrees(25), 9)
    expect(value('rudder.right', jet(10, -20))).toBeCloseTo(degrees(-10), 9)
  })
  it('opens each bay by its name', () => {
    const open = jet(0, 0, { main: 0.5, 'left.door': 2 })
    expect(value('bay.main', open)).toBe(0.5)
    expect(value('bay.left.door', open)).toBe(1)
    expect(value('bay.left.rail', open)).toBe(0)
  })
  it('opens the parachutes’ lid as told and leaves the drives the engine knows to it', () => {
    expect(value('parachute', jet())).toBe(0)
    expect(value('parachute', { ...jet(), parachute: 3 })).toBe(1)
    for (const drive of ['canard.left', 'slat', 'rudder', 'trailing.left', 'aileron.right', 'gear.main', 'nozzle', 'load', 'probe']) expect(value(drive, jet()), drive).toBeUndefined()
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const parts = carriage({
    hardpoints: {
      3: { parts: ['bay_left_rail'], rounds: { bay_left_rail: seat('pl10') } },
      4: { parts: [], rounds: { body: seat('pl15') } },
      10: { parts: ['pylon_10', 'rack_10', 'rail_10a', 'rail_10b', 'tank_10'], rounds: { rail_10a: seat('pl15'), rail_10b: seat('pl15') } },
    },
  } as unknown as Points)
  it('names each entry of its stations with the parts it shows and the round it holds', () => {
    expect(parts).toEqual({
      pl103: { parts: ['bay_left_rail'], round: { part: 'bay_left_rail', kind: 'pl10' } },
      pl154: { parts: [], round: { part: 'body', kind: 'pl15' } },
      pylon10: { parts: ['pylon_10'] },
      tank10: { parts: ['tank_10'] },
      rack10: { parts: ['pylon_10', 'rack_10', 'rail_10a', 'rail_10b'] },
      pl1510a: { round: { part: 'rail_10a', kind: 'pl15' } },
      pl1510b: { round: { part: 'rail_10b', kind: 'pl15' } },
    })
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as { gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number; loaded: number }>; lights: Record<string, unknown> }
  it('stands its legs over the physics\' own contacts, its tyres flattened as the photos show', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      const { attach, radius, limit } = CONTACTS[leg], drawn = points.gear[leg]
      expect(drawn.axle[0], leg).toBeCloseTo(attach[0], 3)
      expect(drawn.axle[2], leg).toBeCloseTo(attach[2], 3)
      expect(drawn.radius, leg).toBeCloseTo(radius, 3)
      expect(drawn.radius - drawn.loaded, leg).toBeCloseTo(limit, 3)
    }
  })
  it('gives its distant models the gloss and the metal their colours are made for', () => {
    expect(row!.shine).toEqual({ roughness: 0.62, metalness: 0.4 }) // the means of its skin's surface map
  })
  it('has every light the engine hangs something on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
  })
  it('answers every drive of its own', () => {
    const own = Object.values(row!.exterior.points.joints as Record<string, { drive?: string }>).flatMap((j) => (j.drive && /^(rudder|bay|parachute)/.test(j.drive) ? [j.drive] : []))
    expect(new Set(own).size).toBe(8)
    for (const drive of own) expect(value(drive, jet()), drive).toBeTypeOf('number')
  })
  it('shows every part a station names', () => {
    const joints = row!.exterior.points.joints as Record<string, unknown>
    const shown = Object.values(carriage(row!.exterior.points.points)).flatMap((entry) => entry.parts ?? [])
    expect(shown.length).toBeGreaterThan(20)
    for (const part of shown) expect(joints, part).toHaveProperty(part)
  })
  it('names every store part for the distant stages', () => {
    // stages_stores gathers points.stores into the far model's loadout group; a store part left off the list hangs on its root and draws on every medium and far frame
    const joints = row!.exterior.points.joints as Record<string, { motion?: string; drive?: string }>
    const stores = Object.keys(joints).filter((name) => joints[name].motion === 'show' && joints[name].drive === 'stores')
    expect(stores.length).toBeGreaterThan(0)
    expect(new Set((points as unknown as { stores?: string[] }).stores ?? [])).toEqual(new Set(stores))
  })
})
