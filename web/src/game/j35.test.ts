// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import sheet from './airframes.json'
import { flown } from './hang'
import { built, carriage, CONTACTS, type Points, row, value } from './j35'
import { missile, setup } from './stores'

describe('value', () => {
  it('opens each bay by its side, and leaves the drives the engine knows to it', () => {
    const jet = { toe: 0, pressure: 0, bays: { left: 0.5, right: 2 } }
    expect([value('bay.left', jet), value('bay.right', jet), value('bay.left', { toe: 0, pressure: 0 })]).toEqual([0.5, 1, 0])
    for (const drive of ['stabilator.left', 'slat', 'rudder', 'gear.main', 'nozzle', 'fold']) expect(value(drive, jet), drive).toBeUndefined()
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const points: Points = {
    hardpoints: {
      1: { parts: ['launcher_1', 'pylon_1'], rounds: { launcher_1: seat('pl15'), launcher_1_pl10: seat('pl10') } },
      2: { parts: ['launcher_2', 'pylon_2', 'rack_2'], rounds: { launcher_2: seat('pl15'), rack_2: seat('yj83k') } },
      5: { parts: [], rounds: { bay_5: seat('pl15e'), bay_5_pl10: seat('pl10') } },
    },
  }
  const parts = carriage(points)
  it('hangs each round on the launcher or the rack that holds it, under its pylon', () => {
    expect(parts.pl151).toEqual({ parts: ['launcher_1', 'pylon_1'], round: { part: 'launcher_1', kind: 'pl15' } })
    expect(parts.pl101).toEqual({ parts: ['launcher_1', 'pylon_1'], round: { part: 'launcher_1_pl10', kind: 'pl10' } })
    expect(parts.yj83k2).toEqual({ parts: ['pylon_2', 'rack_2'], round: { part: 'rack_2', kind: 'yj83k' } })
  })
  it('leaves the empty pylon with its launcher or its rack, and no rack where none hangs', () => {
    expect([parts.rail2, parts.rack2, parts.rack1]).toEqual([{ parts: ['launcher_2', 'pylon_2'] }, { parts: ['pylon_2', 'rack_2'] }, undefined])
  })
  it('puts the round whose fins fold in the bay, with no part of its own', () => {
    expect([parts.pl155, parts.pl105]).toEqual([
      { parts: [], round: { part: 'bay_5', kind: 'pl15e' } },
      { parts: [], round: { part: 'bay_5_pl10', kind: 'pl10' } },
    ])
    expect(parts.rail5).toBeUndefined()
  })
  it('flies a round from the bay with its fins out, as the one the pylons hang', () => {
    expect([flown('120c', parts, 'pl155'), flown('120c', parts, 'pl151'), flown('9m', parts, 'pl105')]).toEqual(['pl15', 'pl15', 'pl10'])
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as {
    gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number }>
    hook: { pivot: number[]; point: number[] }
    ground: number
    lights: Record<string, unknown>
    carriage: ReturnType<typeof carriage>
  }
  it("stands its legs over the physics' own contacts", () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].axle[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].axle[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
    }
  })
  it('lets its hook down to a deck: its point as it lies stowed, and one height for the ground', () => {
    const { hook, ground } = points
    const { axis, keys } = (row!.exterior.points as unknown as { joints: { hook: { axis: number[]; keys: number[][] } } }).joints.hook
    const lowered = (turn: number) => hook.pivot[1] + (hook.point[0] - hook.pivot[0]) * Math.sin(turn) + (hook.point[1] - hook.pivot[1]) * Math.cos(turn)
    expect([typeof ground, axis]).toEqual(['number', [0, 0, 1]])
    expect(hook.point[0]).toBeLessThan(hook.pivot[0] - 1)
    expect(Math.abs(lowered(0) - hook.pivot[1])).toBeLessThan(0.6)
    expect(Math.abs(lowered(keys[keys.length - 1][1]) - ground)).toBeLessThan(0.1)
  })
  it('hides each pylon, launcher and rack until a load shows it', () => {
    const { joints } = row!.exterior.points as unknown as { joints: Record<string, { motion: string; drive?: string }> }
    const hidden = Object.keys(joints).filter((name) => joints[name].motion === 'show' && joints[name].drive === 'stores')
    const hung = Object.values(points.carriage).flatMap((entry) => entry.parts ?? [])
    expect(hung.filter((name) => !hidden.includes(name))).toEqual([])
    // a round rides its seat, which must not stay hidden with nothing to show it
    for (const [name, entry] of Object.entries(points.carriage)) if (entry.round && hidden.includes(entry.round.part)) expect(entry.parts, name).toContain(entry.round.part)
  })
  it.skipIf(!built['j35-cockpit-new.glb'])('brings its own cockpit, lettered in Chinese first', async () => {
    const cockpit = await row!.cockpit()
    expect(cockpit?.model).toBe(built['j35-cockpit-new.glb'])
    expect(cockpit?.languages).toEqual(['chinese', 'english'])
  })
  it('has every light the engine hangs something on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
  })
  // every store and fixture its stations offer, once the catalogue has the jet
  const entry = (sheet.aircraft as unknown as Record<string, { stores: { stations: { fixtures: { hardware?: string[]; places?: Record<string, string[]>[] }[] }[] } } | undefined>).j35
  it.skipIf(!entry)('shows something for all its stations offer', () => {
    const names = entry!.stores.stations.flatMap((station) => station.fixtures.flatMap((fixture) => [...(fixture.hardware ?? []), ...(fixture.places ?? []).flatMap((place) => Object.values(place).flat())]))
    expect(names.length).toBeGreaterThan(12)
    expect(names.filter((name) => !points.carriage[name])).toEqual([])
  })
})

describe('the missiles it carries', () => {
  it('go by their own names, from the bay and from the pylons', () => {
    const { fox2, fox3 } = setup('j35').presets
    expect(['pl154', 'pl159'].map((entry) => missile(fox3, 'radar', entry, 'j35').name)).toEqual(['PL-15', 'PL-15'])
    expect(['pl105', 'pl108'].map((entry) => missile(fox3, 'heater', entry, 'j35').name)).toEqual(['PL-10', 'PL-10'])
    expect(['pl101', 'pl1012'].map((entry) => missile(fox2, 'heater', entry, 'j35').name)).toEqual(['PL-10', 'PL-10'])
  })
})
