// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { carriage, CONTACTS, type Jet, type Points, row, value, vector } from './raptor'

const degrees = (n: number) => (n * Math.PI) / 180
const jet = (stabL: number, stabR: number, pressure = 0, rudder = 0, toe = 0): Jet => ({
  surfaces: { stabL: degrees(stabL), stabR: degrees(stabR), rudder: degrees(rudder) },
  toe: degrees(toe),
  pressure,
})

// The same cases as the flight core's TestNozzles (f22_test.go), so that what is
// drawn is what flies.
describe('vector', () => {
  it.each([
    [-10, 0, -9],
    [-10, 1e5, -2.97],
    [-30, 0, -20],
    [30, 0, 20],
    [0, 0, 0],
  ])('tailplanes at %d degrees and %d Pa', (tail, pressure, want) => {
    expect(vector(jet(tail, tail, pressure))).toBeCloseTo(degrees(want), 4)
  })
  it('stays put as the tailplanes roll the jet', () => {
    expect(vector(jet(11, -11))).toBeCloseTo(0, 9)
  })
  it('stands straight where a jet sends no surfaces', () => {
    expect(vector({ toe: 0, pressure: 0 })).toBe(0)
  })
})

describe('value', () => {
  it('turns the rudders together for yaw and apart to brake', () => {
    expect(value('rudder.left', jet(0, 0, 0, 10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.right', jet(0, 0, 0, 10))).toBeCloseTo(degrees(10), 9)
    expect(value('rudder.left', jet(0, 0, 0, 0, -15))).toBeCloseTo(degrees(15), 9)
    expect(value('rudder.right', jet(0, 0, 0, 0, -15))).toBeCloseTo(degrees(-15), 9)
    expect(value('rudder.left', jet(0, 0, 0, 25, -15))).toBeCloseTo(degrees(30), 9)
  })
  it('opens each bay and runs out each launcher by its name', () => {
    const open: Jet = { ...jet(0, 0), bays: { 'main.left': 0.5, 'side.right': 1 }, launchers: { '4': 0.25, '1': 2 } }
    expect(value('bay.main.left', open)).toBe(0.5)
    expect(value('bay.side.right', open)).toBe(1)
    expect(value('bay.side.left', open)).toBe(0)
    expect(value('launcher.3', open)).toBe(0.25)
    expect(value('launcher.side.left', open)).toBe(1)
  })
  it('leaves the drives the engine knows to it', () => {
    for (const drive of ['stabilator.left', 'slat', 'rudder', 'gear.main', 'nozzle', 'load']) expect(value(drive, jet(5, 5)), drive).toBeUndefined()
  })
})

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const points: Points = {
    hardpoints: {
      1: { parts: ['launcher_side_left'], rounds: { launcher_side_left: seat('aim9x') } },
      4: { parts: ['launcher_main_3'], rounds: { launcher_main_3: seat('aim120c') } },
    },
  }
  it('puts each station\'s missile on its own launcher', () => {
    const parts = carriage(points)
    expect(parts['120c4']).toEqual({ parts: ['launcher_main_3'], round: { part: 'launcher_main_3', kind: 'aim120c' } })
    expect(parts['9x1'].round?.part).toBe('launcher_side_left')
    expect(['aim9x', 'aim9m']).toContain(parts['9x1'].round?.kind)
    expect(parts['120c1']).toBeUndefined()
  })
  it('shows a pylon and its tank under each wing', () => {
    const parts = carriage(points)
    expect([parts.pylon9, parts.tank9, parts.pylon10, parts.tank10].map((p) => p.parts)).toEqual([['pylon_left'], ['tank_left'], ['pylon_right'], ['tank_right']])
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as {
    gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number }>
    lights: Record<string, unknown>
    nozzles: Record<string, { exit: number[]; hinge: number[] }>
    sheds: Record<'left' | 'right', string>
  }
  it('stands its legs over the physics\' own contacts', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].axle[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].axle[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
    }
  })
  it('has every light and nozzle the engine hangs something on', () => {
    for (const name of [...row!.lights.position, ...row!.lights.strobe, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
    for (const side of ['left', 'right']) expect(points.nozzles[side].hinge).toHaveLength(3)
  })
  // engine.ts's shed_panels hides the node the points file names, and with it all that rides there.
  it('parts with a wing\'s outer half and all that goes with it, and with nothing else', () => {
    const file = readFileSync(fileURLToPath(new URL('../assets/f22-new.glb', import.meta.url)))
    const nodes = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString()).nodes as { name: string; mesh?: number; children?: number[] }[]
    for (const side of ['left', 'right'] as const) {
      const torn = nodes.findIndex((node) => node.name === points.sheds[side])
      expect(nodes[torn]?.mesh, points.sheds[side]).toBeTypeOf('number')
      const drawn: string[] = []
      const walk = (index: number): void => {
        if (nodes[index].mesh !== undefined) drawn.push(nodes[index].name)
        nodes[index].children?.forEach(walk)
      }
      walk(torn)
      expect(drawn.sort()).toEqual(['aileron', 'flap_leading_outer', 'flaperon_outer', 'pylon', 'tank', 'wing_outer'].map((part) => `${part}_${side}`))
    }
  })
})
