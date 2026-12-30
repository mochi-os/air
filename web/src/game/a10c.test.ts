// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'

import { advance, carriage, CONTACTS, FLAP, value, type Moving, type Points as Jet } from './a10c'
import { airframe } from './airframes'
import { STATE } from './flight'
import { built, closed, flown, grip, pose, rounds, seat, type Hardpoint, type Kind } from './hang'
import { entries, jams, matches, normalize, outcome, outcomes, permitted, put, setup, type Slot } from './stores'

// flight.ts asks it for one function, and the package needs a page
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

const local = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const core = local('../../../../../world/games/air/aircraft/a10c/a10c.go')
const model = ['../assets/a10c.json', '../assets/a10c-new.json'].map(local).find(existsSync) ?? ''

const words = (spool: number) => {
  const out = new Float64Array(160)
  out[STATE.engine] = out[STATE.engine + 2] = spool
  return out
}

describe.skipIf(!existsSync(core))('the A-10C against its flight core', () => {
  const source = readFileSync(core, 'utf8')
  it('stands on the legs the core presses', () => {
    for (const [name, leg] of Object.entries(CONTACTS)) {
      const line = source.match(new RegExp(`a\\.Gear\\.${name[0].toUpperCase()}${name.slice(1)} = (.*)`))![1]
      const read = (key: string) => Number(line.match(new RegExp(`${key}: (-?[\\d.e]+)`))![1])
      expect([read('X'), read('Y'), read('Z')], name).toEqual(leg.attach)
      expect([read('Travel'), read('Stiffness')], name).toEqual([leg.travel, leg.strut])
    }
  })
  it('has its flaps’ whole travel', () => {
    expect((Number(source.match(/c\.Throw\.Trailing\.Down = (\d+) \* degree/)![1]) * Math.PI) / 180).toBeCloseTo(FLAP)
  })
  it.skipIf(!existsSync(model))('loses each wing at the strip the core breaks it at', () => {
    const edges = source.match(/edges := \[\]float64\{(.*)\}/)![1].split(',').map((edge: string) => edge.trim())
    const wing = edges.length - 1, broken = edges.indexOf('crank')
    const others = 3 + 3 + 1 // the tailplane's, the fin's and the brake's
    const { points, joints } = JSON.parse(readFileSync(model, 'utf8')) as { points: { sheds: Record<string, string>; strips: Record<string, number[]> }; joints: Record<string, { parent?: string }> }
    expect(points.strips).toEqual({ left: [broken, wing - broken], right: [wing + others + broken, wing - broken] })
    // all that hangs on a wing goes with it: its aileron rides the node named
    for (const side of ['left', 'right']) expect(points.sheds[side]).toBe(`wing_${side}`)
    expect(Object.keys(joints).some((name) => /^aileron_/.test(name))).toBe(true)
  })
})

describe('the A-10C’s own drives', () => {
  const surfaces = { stabL: 0.2, stabR: 0.2, rudder: 0.1, slat: 0.5, aileronL: -0.3, aileronR: 0.3, trailingL: FLAP / 2 }
  it('read the flight core’s words', () => {
    const at = (drive: string) => value(drive, { surfaces, receptacle: 0.4 })
    expect(['elevator', 'rudder', 'aileron.left', 'aileron.right', 'slat', 'receptacle'].map(at)).toEqual([0.2, 0.1, -0.3, 0.3, 0.5, 0.4])
    expect(at('flap')).toBeCloseTo(0.5)
    expect(at('elevator_tab')).toBeLessThan(0) // against its elevator
  })
  it('stand neutral in a jet that sends none, and leave the rest to the engine', () => {
    for (const drive of ['elevator', 'elevator_tab', 'rudder', 'aileron.left', 'flap', 'slat', 'fan.left', 'gun', 'receptacle']) expect(Math.abs(value(drive, {})!), drive).toBe(0)
    for (const drive of ['gear.nose', 'wheel.left', 'oleo.nose', 'canopy', 'speedbrake', 'load']) expect(value(drive, {}), drive).toBeUndefined()
  })
  it.skipIf(!existsSync(model))('keep to every joint’s travel, and reach every drive the model has', () => {
    const joints = Object.values((JSON.parse(readFileSync(model, 'utf8')) as { joints: Record<string, { drive?: string; keys?: number[][] }> }).joints)
    let moving: Moving | undefined
    const engine = /^(gear|oleo|wheel|steering|canopy|speedbrake|load)/
    for (let k = 0; k < 600; k++) {
      moving = advance(moving, words(1), 1 / 60, undefined, 1174 - k)
      for (const { drive, keys } of joints) {
        if (!drive || !keys || engine.test(drive)) continue
        const at = value(drive, { surfaces, moving })!
        expect(at, drive).toBeGreaterThanOrEqual(keys[0][0])
        expect(at, drive).toBeLessThanOrEqual(keys[keys.length - 1][0])
      }
    }
  })
  it('turn the fans with their engines, and the barrels while rounds go', () => {
    let m = advance(undefined, words(0.5), 0.01, undefined, 1174)
    expect(m.fans[0]).toBeGreaterThan(0)
    expect(m.barrels).toBe(0)
    // 65 rounds a second on a 240 Hz screen: most frames see none go
    let spent = 1174
    for (let k = 0; k < 480; k++) m = advance(m, words(0), 1 / 240, undefined, (spent = 1174 + Math.floor((k * 65) / 240)))
    const full = m.turning
    expect(full).toBeCloseTo((65 * 2 * Math.PI) / 7)
    const fan = m.fans[0]
    for (let k = 0; k < 100; k++) m = advance(m, words(0), 0.01, undefined, spent)
    expect(m.turning).toBe(0)
    expect(m.fans[0]).toBe(fan)
  })
})

// A clone lacks the models still kept out of git, and so do these tests there.
const UNFINISHED: Kind[] = ['lau117', 'lau88', 'bsu49', 'mk82', 'mk84', 'gbu10_plain', 'gbu12_plain', 'gbu31_plain', 'gbu38_plain', 'gbu54_plain']
describe.skipIf(!existsSync(model) || UNFINISHED.some((name) => !built[name]))('the A-10C’s stores', () => {
  const read = () => JSON.parse(readFileSync(model, 'utf8')) as { points: Jet }
  const jet = existsSync(model) ? read().points : ({ hardpoints: {} } as Jet)
  const parts = carriage(jet), wear = { aircraft: 'a10c', parts }
  const hung = (station: number, slot: Slot) => rounds(station, slot, wear)
  const at = (station: number, slot: Slot) => hung(station, slot).map((round) => seat(jet.hardpoints[station] as unknown as Hardpoint, round)!)

  it('are drawn, every one of them, wherever it goes', () => {
    const missed: string[] = []
    airframe('a10c').stores.stations.forEach((station, k) => {
      for (const fixture of station.fixtures)
        for (const name of [...(fixture.hardware ?? []), ...(fixture.places ?? []).flatMap((place) => Object.values(place).map(([entry]) => entry))]) {
          const round = parts[name]?.round
          if (!round || round.part !== `pylon_${k + 1}` || (round.kind !== 'aim9m' && !built[round.kind])) missed.push(name)
        }
    })
    expect(missed).toEqual([])
    expect(Object.keys(parts).length).toBeGreaterThan(150)
  })
  it('have a seat each, on their own station', () => {
    const missed = airframe('a10c').stores.stations.flatMap((station, k) =>
      station.fixtures.flatMap((fixture) => [...(fixture.hardware ?? []), ...(fixture.places ?? []).flatMap((place) => Object.values(place).map(([entry]) => entry))]).filter((name) => {
        try {
          return !seat(jet.hardpoints[k + 1] as unknown as Hardpoint, { name, ...parts[name].round! })?.mount.every(Number.isFinite)
        } catch {
          return true // a store its jet has no seat for stops the whole game from loading
        }
      })
    )
    expect(missed).toEqual([])
  })
  it('hang three to a rack, one beneath it and one on each shoulder', () => {
    const rack = { fixture: 'ter9a', stores: ['mk82', 'gbu12', 'bsu49'] }
    expect(hung(4, rack).map((round) => [round.name, round.kind, round.rack?.side])).toEqual([['ter9a4', 'ter9a', undefined], ['mk824a', 'mk82', 'centre'], ['gbu124b', 'gbu12_plain', 'left'], ['bsu494c', 'bsu49', 'right']])
    const [top, middle, port, starboard] = at(4, rack).map((one) => one.mount)
    expect(middle[1]).toBeLessThan(port[1] - 0.2)
    expect(middle[2]).toBeCloseTo(top[2], 2)
    expect(port[2]).toBeLessThan(top[2] - 0.1)
    expect(starboard[2]).toBeGreaterThan(top[2] + 0.1)
  })
  it('hang the Sidewinders on the outsides of their launcher, the outboard one first', () => {
    const pair = { fixture: 'twin', stores: ['9m', '9m'] }
    const sides = (station: number) => at(station, pair).map((one) => one.mount[2])
    const [port, first, second] = sides(1), [starboard, outer, inner] = sides(11)
    expect([first < port, second > port, outer > starboard, inner < starboard]).toEqual([true, true, true, true])
  })
  it('hang one Maverick from its single launcher, and three round its triple one, the outboard the first to go', () => {
    const three = { fixture: 'lau88', stores: ['agm65d', 'agm65g', 'agm65l'] }
    expect(hung(3, { fixture: 'lau117', stores: ['agm65h'] }).map((round) => [round.kind, round.rack?.side])).toEqual([['lau117', undefined], ['agm65h', 'centre']])
    expect([3, 9].map((station) => hung(station, three).map((round) => round.rack?.side))).toEqual([[undefined, 'left', 'centre', 'right'], [undefined, 'right', 'centre', 'left']])
  })
  it('jam only with the pod on', () => {
    const pod = normalize({ 1: { fixture: 'alq184', stores: [] } }, 'a10c')
    expect([jams(pod, 'a10c'), jams(normalize({}, 'a10c'), 'a10c'), jams(normalize({}))]).toEqual([true, false, true])
    expect(hung(1, pod[1]).map((round) => round.kind)).toEqual(['alq184'])
  })
  it('take one targeting pod, on 2 or 10, offered where air-to-ground is open', () => {
    const slot = { fixture: 'litening', stores: [] }, offered = (station: number, ground: boolean) => outcomes(station, ground, 'a10c').filter((o) => o.id === 'litening:').map((o) => !o.hidden)
    for (const station of [2, 10]) {
      expect([offered(station, true), offered(station, false)]).toEqual([[true], [false]])
      expect(hung(station, slot).map((round) => round.kind)).toEqual(['litening-right'])
    }
    for (const station of [1, 3, 4, 5, 6, 7, 8, 9, 11]) expect(offered(station, true), String(station)).toEqual([])
    const moved = put(normalize({ 10: slot }, 'a10c'), 2, slot, 'a10c')
    expect([moved[2].fixture, moved[10].fixture]).toEqual(['litening', ''])
  })
  it('close each brace of the rack on its own store, the middle one’s too', () => {
    const rack = new THREE.Group(), turned = (name: string) => rack.getObjectByName(name)!.quaternion.angleTo(new THREE.Quaternion())
    for (const name of Object.keys(built.ter9a!.points.joints!)) rack.add(Object.assign(new THREE.Object3D(), { name }))
    grip(rack, 4, { fixture: 'ter9a', stores: ['cbu87', 'gbu12', ''] }, wear)
    const open = turned('pads_right_outer'), wide = turned('pads_centre_outer'), narrow = turned('pads_left_outer')
    expect(new Set([open, wide, narrow].map((angle) => angle.toFixed(3))).size).toBe(3)
  })
  it('have every pylon’s pads screwed down on whatever hangs there, within their travel', () => {
    const doc = JSON.parse(readFileSync(model, 'utf8')) as { points: Jet; joints: Record<string, { morphs?: Record<string, { drive: string; keys: number[][] }> }> }
    airframe('a10c').stores.stations.forEach((station, k) => {
      const travel = Object.fromEntries(Object.values(doc.joints[`pylon_${k + 1}`].morphs!).map(({ drive, keys }) => [drive, keys.map(([at]) => at)]))
      for (const fixture of station.fixtures.filter((f) => f.name)) // nothing hung, nothing to bear on
        for (const id of new Set((fixture.places ?? [{ '': [''] }]).flatMap((place) => Object.keys(place)))) {
          const set = closed(k + 1, { fixture: fixture.name, stores: [id] }, doc.points.hardpoints[k + 1] as unknown as Hardpoint), where = `${k + 1} ${fixture.name} ${id}`
          expect(Object.keys(set).sort(), where).toEqual(['after', 'after.tilt', 'fore', 'fore.tilt'].map((pair) => `${k + 1}.${pair}`))
          for (const [pair, value] of Object.entries(set)) {
            expect(value, where).toBeGreaterThanOrEqual(Math.min(...travel[`braces.${pair}`]))
            expect(value, where).toBeLessThanOrEqual(Math.max(...travel[`braces.${pair}`]))
          }
        }
    })
  })
  it('go on a triple rack in one type alone, which the first of them settles', () => {
    const rack = (...stores: string[]) => normalize({ 4: { fixture: 'ter9a', stores } }, 'a10c')[4]
    expect(rack('gbu12', 'cbu87', 'gbu12')).toEqual({ fixture: 'ter9a', stores: ['gbu12', '', 'gbu12'] })
    expect(rack('', 'cbu87', 'mk82')).toEqual({ fixture: 'ter9a', stores: ['', 'cbu87', ''] })
    for (const { slot } of outcomes(4, true, 'a10c')) if (slot.fixture === 'ter9a') expect(rack(...slot.stores)).toEqual(slot)
    expect(outcomes(4, true, 'a10c').filter((o) => o.slot.fixture === 'ter9a').length).toBe(1 + 5 * 7) // empty, and each of five stores on one place, two or three
    expect(outcomes(3, true, 'a10c').some((o) => o.slot.fixture === 'lau88' && new Set(o.slot.stores.filter(Boolean)).size > 1)).toBe(true) // Mavericks of any type go together
  })
  it('leave the middle station and the two beside it no room for both: the last chosen stays', () => {
    const bomb = { fixture: 'pylon', stores: ['mk82'] }, tank = { fixture: 'pylon', stores: ['tank'] }, bare = { fixture: '', stores: [] }
    const beside = put(put(put(normalize({}, 'a10c'), 5, bomb, 'a10c'), 7, bomb, 'a10c'), 4, tank, 'a10c')
    expect([beside[5], beside[7]]).toEqual([bomb, bomb])
    const middle = put(beside, 6, tank, 'a10c')
    expect([middle[4], middle[5], middle[6], middle[7]]).toEqual([tank, bare, tank, bare])
    expect(put(middle, 7, bomb, 'a10c')).toEqual({ ...middle, 6: bare, 7: bomb })
    expect(put(middle, 5, bare, 'a10c')).toEqual(middle) // nothing put there takes nothing off
    expect(normalize({ 5: bomb, 6: tank }, 'a10c')).toEqual(put(normalize({}, 'a10c'), 6, tank, 'a10c'))
    expect(permitted(put(middle, 7, bomb, 'a10c'), 'open', 'a10c')).toBe(true)
  })
  it('are all offered by the setup, and known again by what they are', () => {
    for (let station = 1; station <= 11; station++)
      for (const { id, slot } of outcomes(station, true, 'a10c')) {
        expect(entries(station, slot, 'a10c').length > 0 || slot.fixture === 'pylon' || id === '', id).toBe(true)
        expect(outcome(station, slot, 'a10c')).toBe(id)
      }
  })
  it('make a Strike load of bombs that need no guidance, flown whole where air-to-ground is open', () => {
    const { presets, fuel, full } = setup('a10c'), strike = presets.strike
    expect(Object.values(strike).flatMap((slot: Slot) => slot.stores.filter(Boolean)).sort()).toEqual(['9m', '9m', 'cbu87', 'cbu87', 'lau131', 'lau131', ...Array(6).fill('mk82')])
    expect([strike[1].fixture, fuel.strike]).toEqual(['alq184', full])
    expect(permitted(strike, 'open', 'a10c')).toBe(true)
    expect(permitted(strike, 'open', 'a10c', false)).toBe(false)
    expect([matches(strike, 'a10c'), setup('su57').presets.strike]).toEqual(['strike', undefined])
  })
  it('fly as they hang: the Air Force’s guided bombs without the Navy’s coat', () => {
    expect([flown('gbu12', parts, 'gbu123'), flown('gbu31', parts), flown('mk82', parts), flown('9m', parts)]).toEqual(['gbu12_plain', 'gbu31_plain', 'mk82', 'aim9m'])
  })
  const nodes = (file: string) => {
    const glb = readFileSync(file)
    return (JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString('utf8')) as { nodes: { name?: string; scale?: number[] }[] }).nodes
  }
  // one whose tail or wings open as it falls, or whose rockets have gone, is another shape from then on: with no distant model of that, or no
  // size for it, it would be drawn whole at any range
  it('each have a distant model, open as well where they open, and the size it takes over at', () => {
    const lacking: string[] = [], seen = new Set<string>()
    for (const kind of new Set([...Object.values(parts).map(({ round }) => round?.kind), 'agm65e'])) {      // the AGM-65E, which it does not carry, too
      const far = [`../assets/${kind}-far.glb`, `../assets/${kind}-far-new.glb`].map(local).find(existsSync)
      if (!kind || !far) continue
      const { stages, joints } = JSON.parse(readFileSync([`../assets/${kind}.json`, `../assets/${kind}-new.json`].map(local).find(existsSync)!, 'utf8')) as { stages?: Record<string, number>; joints?: Record<string, { drive?: string }> }
      const names = nodes(far).map(({ name }) => name), opens = names.includes(`${kind}_open`) || Object.values(joints ?? {}).some(({ drive }) => drive === 'open')
      if (!names.includes(kind) || !stages?.far) lacking.push(kind)
      if (opens && (!names.includes(`${kind}_open`) || !stages?.open)) lacking.push(`${kind}_open`)
      if (opens) seen.add(kind)
    }
    expect(lacking).toEqual([])
    expect([...seen].sort()).toEqual(['bsu49', 'cbu103', 'cbu105', 'cbu87', 'cbu97', 'gbu10_plain', 'gbu12_plain', 'lau131', 'lau131-apkws'])
  })
  it.skipIf(!existsSync(local('../assets/bsu49-new.glb')))('open the ballute behind its bomb', () => {
    const root = new THREE.Group(), { points } = built.bsu49!
    // each part as its model rests, the ballute packed
    for (const { name, scale } of nodes(local('../assets/bsu49-new.glb'))) {
      const part = Object.assign(new THREE.Object3D(), { name })
      part.scale.fromArray(scale ?? [1, 1, 1])
      root.add(part)
    }
    const size = (open: number) => (pose(root, points, 'open', open), root.getObjectByName('ballute')!.scale.toArray())
    const [shut, half, full] = [size(0), size(0.5), size(1)]
    for (const [size_, times] of [[shut, 0.001], [half, 0.5005], [full, 1], [size(0), 0.001]] as const) for (const way of size_) expect(way).toBeCloseTo(times, 6)
  })
})
