// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { type Carriage, flown } from './hang'
import { carriage, CONTACTS, type Jet, type Points, row, value } from './typhoon'

const D = Math.PI / 180
const jet = (slat: number, pressure: number, more: Partial<Jet> = {}): Jet => ({ surfaces: { stabL: 0, stabR: 0, rudder: 0, slat: slat * D }, toe: 0, pressure, ...more })

describe('value', () => {
  it('lowers the intakes’ lips with the slats, but not on a jet that stands', () => {
    expect(value('intake', jet(20, 5000))).toBeCloseTo(1)
    expect(value('intake', jet(10, 5000))).toBeCloseTo(0.5)
    expect(value('intake', jet(0, 40000))).toBe(0)
    expect(value('intake', jet(20, 0))).toBe(0)
    expect(value('intake', { toe: 0, pressure: 5000 })).toBe(0)
  })
  it('lets the braking parachute out as told', () => {
    expect(value('parachute', jet(0, 0))).toBe(0)
    expect(value('parachute', jet(0, 0, { parachute: 1 }))).toBe(1)
  })
  it('leaves the drives the engine knows to it', () => {
    for (const drive of ['canard.left', 'trailing.right', 'aileron.left', 'slat', 'rudder', 'speedbrake', 'gear.main', 'nozzle', 'load', 'hook', 'probe']) expect(value(drive, jet(5, 5)), drive).toBeUndefined()
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  it('shows each entry of a station’s by its name there', () => {
    const points = {
      hardpoints: {
        1: { parts: ['rail_1'], rounds: { rail_1: seat('asraam') } }, 3: { parts: ['pylon_3', 'rail_3'], rounds: { rail_3: seat('asraam') } },
        5: { parts: ['pylon_5', 'tank_5'] }, 9: { parts: [], rounds: { airframe: seat('meteor') } }, 10: { parts: [], rounds: { airframe: seat('meteor') } },
      },
    } as unknown as Points
    expect(carriage(points)).toEqual({
      rail1: { parts: ['rail_1'] }, asraam1: { round: { part: 'rail_1', kind: 'asraam' } },
      rail3: { parts: ['pylon_3', 'rail_3'] }, asraam3: { round: { part: 'rail_3', kind: 'asraam' } },
      pylon5: { parts: ['pylon_5'] }, tank5: { parts: ['tank_5'] },
      meteor9: { round: { part: 'airframe', kind: 'meteor' } }, '120c9': { round: { part: 'airframe', kind: 'aim120c' } },
      meteor10: { round: { part: 'airframe', kind: 'meteor' } }, '120c10': { round: { part: 'airframe', kind: 'aim120c' } },
    })
  })
})

describe('flown', () => {
  const round = (kind: string) => ({ round: { part: 'pylon', kind } }), carries = (...stores: string[]) => ({ 1: { fixture: 'pylon', stores } })
  const parts = { meteor5: round('meteor'), '120c5': round('aim120c'), asraam1: round('asraam'), gbu125: round('gbu12_plain') } as Carriage['parts']
  it('draws a round as the kind its jet carries, where its stations could hold two of a class', () => {
    expect([flown('120c', parts, '', carries('120c')), flown('120c', parts, '', carries('meteor')), flown('120c', parts, '120c5'), flown('120c', parts)]).toEqual(['aim120c', 'meteor', 'aim120c', 'meteor'])
    expect([flown('9m', parts, '', carries('asraam')), flown('9m', parts, '', carries('120c'))]).toEqual(['asraam', 'aim9m'])
  })
  it('knows a store whose own name ends in a number', () => {
    expect([flown('gbu12', parts, '', carries('gbu12')), flown('gbu12', parts, '', carries('', '120c'))]).toEqual(['gbu12_plain', 'gbu12'])
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as {
    gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number; static: number }>
    ground: number
    lights: Record<string, unknown>
    carriage: ReturnType<typeof carriage>
  }
  it('stands its wheels over the physics’ own contacts', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].axle[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].axle[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
      expect(points.gear[leg].axle[1] - points.gear[leg].radius + points.gear[leg].static, leg).toBeCloseTo(-row!.stance, 1)
    }
  })
  it('has every light the engine hangs something on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, ...row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
  })
  it('shows only parts it has, and answers every drive of its own', () => {
    const joints = row!.exterior.points.joints as Record<string, { motion: string; drive?: string }>
    for (const [name, entry] of Object.entries(points.carriage)) for (const part of entry.parts ?? []) expect(joints[part]?.motion, `${name} ${part}`).toBe('show')
    const own = new Set(Object.values(joints).flatMap((joint) => (joint.drive && ['intake', 'parachute'].includes(joint.drive) ? [joint.drive] : [])))
    expect([...own].sort()).toEqual(['intake', 'parachute'])
    for (const drive of own) expect(value(drive, jet(5, 5000)), drive).toBeTypeOf('number')
  })
})
