// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { airframe, type Loadout } from './airframes'
import { flown, parts as shown, rounds, type Hardpoint } from './hang'
import { carriage, CONTACTS, type Jet, type Points, row, value } from './j15t'
import { schedule, type Keys } from './joints'

const jet = (held?: boolean): Jet => ({ toe: 0, pressure: 0, held })

describe('value', () => {
  it('shows the holdback while the catapult has the jet, and only then', () => {
    expect(value('holdback', jet(true))).toBe(1)
    expect(value('holdback', jet(false))).toBe(0)
    expect(value('holdback', jet())).toBe(0)
  })
  it('leaves the drives the engine knows to it', () => {
    for (const drive of ['stabilator.left', 'canard.left', 'slat', 'rudder', 'fold', 'gear.main', 'nozzle', 'stores']) expect(value(drive, jet()), drive).toBeUndefined()
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const parts = carriage({
    hardpoints: {
      1: { parts: [], rounds: { rail_1: seat('pl10') } },
      3: { parts: ['launcher_3', 'pylon_3', 'rack_3'], rounds: { launcher_3: seat('pl15'), rack_3: seat('yj83k') } },
      5: { parts: ['ejector_5'], rounds: { ejector_5: seat('pl15') } },
    },
  } as unknown as Points)
  it('hangs each missile on the part that carries its kind, under its own pylon', () => {
    expect(parts).toEqual({
      pl101: { round: { part: 'rail_1', kind: 'pl10' } },
      launcher3: { parts: ['pylon_3', 'launcher_3'] },
      rack3: { parts: ['pylon_3', 'rack_3'] },
      pl153: { round: { part: 'launcher_3', kind: 'pl15' } },
      yj83k3: { round: { part: 'rack_3', kind: 'yj83k' } },
      ejector5: { parts: ['ejector_5'] },
      pl155: { round: { part: 'ejector_5', kind: 'pl15' } },
    })
  })
  it('flies them as themselves, whichever class the round is', () => {
    expect(flown('9m', parts)).toBe('pl10')
    expect(flown('120c', parts)).toBe('pl15')
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const document = row?.exterior.points as unknown as {
    joints: Record<string, { drive?: string; motion: string; keys: Keys }>
    motion: { gear: Record<'up' | 'down', Record<string, number[]>>; fold: { lowered: number; by: number } }
    points: {
      gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number; full: number }>
      lights: Record<string, unknown>
      stores: string[]
      hardpoints: Record<string, Hardpoint & { parts: string[] }>
    }
  }
  const { joints, motion, points } = document ?? {}
  it('stands its legs over the physics\' own contacts', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].axle[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].axle[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
      expect(points.gear[leg].full, leg).toBe(CONTACTS[leg].travel)
    }
  })
  it('parts a torn wing at its fold', () => {
    const { sheds, strips } = points as unknown as { sheds: Record<string, string>; strips: Record<string, number[]> }
    for (const side of ['left', 'right']) {
      expect(joints[sheds[side]].drive, side).toBe('fold')
      expect(strips[side][1], side).toBe(4)
    }
  })
  it('has every light the engine hangs one on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
  })
  it('hangs what every loadout the server knows for it carries', () => {
    const parts = carriage(points as unknown as Points)
    const { fits } = airframe('j15t').stores
    expect(Object.keys(fits)).toContain('open')
    for (const [name, loadout] of Object.entries(fits as unknown as Record<string, Loadout>)) {
      let missiles = 0
      for (const [station, slot] of Object.entries(loadout)) {
        const hung = { aircraft: 'j15t', parts }
        const carried = rounds(Number(station), slot, hung)
        expect(carried.length, `${name} ${station}`).toBe(slot.stores.filter(Boolean).length)
        for (const part of shown(Number(station), slot, false, hung)) expect(points.stores, part).toContain(part)
        for (const round of carried) expect(points.hardpoints[station].rounds[round.part]?.kind, round.name).toBe(round.kind)
        missiles += carried.length
      }
      expect(missiles, name).toBe({ guns: 0, fox2: 4, open: 12 }[name])
    }
  })
  it('hides each part a load shows until one does', () => {
    expect(points.stores).toHaveLength(20)
    for (const name of points.stores) expect(joints[name], name).toMatchObject({ motion: 'show', drive: 'stores' })
  })
  it('opens the gear\'s doors before a leg moves and shuts them after', () => {
    for (const leg of ['nose', 'main']) {
      expect(motion.gear.down[leg][0]).toBeGreaterThanOrEqual(motion.gear.down.doors[1])
      expect(motion.gear.up.doors[0]).toBeGreaterThanOrEqual(motion.gear.up[leg][1])
    }
  })
  it('folds the wings and tailplanes only once the flaps are down', () => {
    const folding = Object.entries(joints).filter(([, joint]) => joint.drive === 'fold')
    expect(folding.map(([name]) => name).sort()).toEqual(['tailplane_left', 'tailplane_right', 'wing_left', 'wing_right'])
    for (const [name, joint] of folding) {
      expect(schedule(joint.keys, motion.fold.by), name).toBe(0)
      expect(Math.abs(schedule(joint.keys, 1)), name).toBeGreaterThan(1)
    }
  })
})
