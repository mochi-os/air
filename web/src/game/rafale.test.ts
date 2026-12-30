// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { falls, flown, rounds } from './hang'
import { carriage, CONTACTS, row } from './rafale'
import { entries, jettison } from './stores'

describe('carriage', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const parts = carriage({
    hardpoints: {
      1: { parts: [], rounds: { rail_left: seat('mica') } },
      3: { parts: ['launcher_middle_left', 'pylon_middle_left'], rounds: { launcher_middle_left: seat('mica') }, store: { top: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] } },
      4: { parts: ['pylon_inner_left', 'tank_inner_left'] },
      5: { parts: ['ejector_rear_left'], rounds: { ejector_rear_left: seat('meteor') } },
      8: { parts: ['pylon_centre', 'tank_centre'] },
    },
  })
  it('hangs a MICA on a wingtip, whose rail never comes off, and on a pylon\'s rail', () => {
    expect(parts['mica-infrared1']).toEqual({ round: { part: 'rail_left', kind: 'mica-infrared' } })
    expect(parts['mica-radar3']).toEqual({ round: { part: 'launcher_middle_left', kind: 'mica-radar' } })
    expect(parts.rail3).toEqual({ parts: ['launcher_middle_left', 'pylon_middle_left'] })
    expect(parts.rail1).toBeUndefined()
  })
  it('shows a pylon with and without its tank, the middle line\'s the smaller', () => {
    expect([parts.pylon4, parts.tank4, parts.pylon8, parts['tank-small8']]).toEqual([{ parts: ['pylon_inner_left'] }, { parts: ['tank_inner_left'] }, { parts: ['pylon_centre'] }, { parts: ['tank_centre'] }])
  })
  it('hangs the triple rack from the middle pylon alone, a HAMMER at each of its places', () => {
    expect([parts['pylon-small3'], parts.at7303]).toEqual([{ parts: ['pylon_middle_left'] }, { round: { part: 'pylon_middle_left', kind: 'at730' } }])
    expect(['a', 'b', 'c'].map((letter) => parts[`hammer3${letter}`].round?.rack)).toEqual((['centre', 'left', 'right'] as const).map((side) => ({ name: 'at7303', kind: 'at730', side })))
    const slot = { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] }
    expect(rounds(3, slot, { aircraft: 'rafale', parts }).map((round) => round.kind)).toEqual(['at730', 'hammer', 'hammer', 'hammer']) // the rack before what it holds
  })
  it('keeps every pylon in a jettison: a launcher, a rack and a tank fall without it', () => {
    const jet = { aircraft: 'rafale', parts }, one = (fixture: string, ...stores: string[]) => ({ fixture, stores })
    expect(falls(3, one('rail', 'mica-infrared'), 'rail3', jet)).toEqual(['launcher_middle_left'])
    expect(falls(3, one('at730', 'hammer', 'hammer', 'hammer'), 'pylon-small3', jet)).toEqual(['pylon_middle_left'])
    expect(falls(4, one('pylon', 'tank'), 'tank4', jet)).toEqual(['tank_inner_left'])
    for (const [station, slot, left] of [[3, one('rail', 'mica-infrared'), 'pylon-small3'], [3, one('at730', 'hammer', 'hammer', 'hammer'), 'pylon-small3'], [4, one('pylon', 'tank'), 'pylon4'], [8, one('pylon', 'tank-small'), 'pylon8']] as const)
      expect(entries(station, jettison({ [station]: slot }, station, 'rack', 'rafale')[station], 'rafale')).toEqual([left])
  })
  it('hangs a SCALP from an inner pylon, and none from the middle line\'s', () => {
    expect(parts.scalp4).toEqual({ round: { part: 'pylon_inner_left', kind: 'scalp' } })
    expect(parts.scalp8).toBeUndefined()
  })
  it('hangs a Meteor or a radar MICA on the fuselage\'s ejector', () => {
    for (const kind of ['meteor', 'mica-radar']) expect(parts[`${kind}5`], kind).toEqual({ parts: ['ejector_rear_left'], round: { part: 'ejector_rear_left', kind } })
    expect(parts['mica-infrared5']).toBeUndefined()
  })
  it('flies each round as the missile it left as, and as a Meteor where only its kind is known', () => {
    expect(['mica-radar3', 'mica-radar5', 'meteor5', undefined].map((entry) => flown('120c', parts, entry))).toEqual(['mica-radar', 'mica-radar', 'meteor', 'meteor'])
    expect([flown('9m', parts), flown('9m', parts, 'meteor5')]).toEqual(['mica-infrared', 'mica-infrared'])
  })
})

// The built model's own points file, where this tree has one.
describe.skipIf(!row)('the built model', () => {
  const points = row?.exterior.points.points as unknown as {
    gear: Record<'nose' | 'left' | 'right', { axle: number[]; radius: number }>
    lights: Record<string, unknown>
    hardpoints: Record<string, { parts: string[] }>
    stores: string[]
    carriage: ReturnType<typeof carriage>
    sheds: Record<'left' | 'right', string>
  }
  it('stands its legs over the physics\' own contacts', () => {
    for (const leg of ['nose', 'left', 'right'] as const) {
      expect(points.gear[leg].axle[0], leg).toBeCloseTo(CONTACTS[leg].attach[0], 3)
      expect(points.gear[leg].axle[2], leg).toBeCloseTo(CONTACTS[leg].attach[2], 3)
      expect(points.gear[leg].radius, leg).toBeCloseTo(CONTACTS[leg].radius, 3)
    }
  })
  it('has every light the engine hangs something on', () => {
    for (const name of [...row!.lights.position, row!.lights.landing]) expect(points.lights, name).toHaveProperty(name)
  })
  it('shows every store part it has with some store', () => {
    const shown = new Set(Object.values(points.carriage).flatMap((entry) => entry.parts ?? []))
    expect([...shown].sort()).toEqual([...points.stores].sort())
  })
  it('moves its parts by drives the engine answers', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const start = engine.indexOf('function exterior_value(')
    const answers = new Set([...engine.slice(start, engine.indexOf('\nfunction ', start + 1)).matchAll(/case "([\w.]+)":/g)].map((m) => m[1]))
    const drives = new Set(Object.values(row!.exterior.points.joints as Record<string, { drive?: string }>).flatMap((j) => (j.drive && j.drive !== 'stores' ? [j.drive] : [])))
    expect(drives).toContain('canard.left')
    expect([...drives].filter((drive) => !answers.has(drive))).toEqual([])
  })
  // engine.ts's shed_panels hides the node the points file names, and with it all that rides there.
  it('parts with a wing\'s outer half and all that goes with it, and with nothing else', () => {
    const file = readFileSync(fileURLToPath(new URL('../assets/rafale.glb', import.meta.url)))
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
      expect(drawn.sort()).toEqual(['elevon_outer', 'launcher_middle', 'pylon_middle', 'rail', 'slat_middle', 'slat_outer', 'wing_outer'].map((part) => `${part}_${side}`))
    }
  })
})
