// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's moving parts (h125.ts): held to the flight core's own flapping, and to
// its built model's joints where tools/h125 has built one.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { MeshStandardMaterial, Object3D, Vector3 } from 'three'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { STATE } from './flight'
import { ROTORS, row, shown, sound, still } from './h125'
import { advance, FEET, MAIN, PRESSED, TAIL, value } from './h125-rotors'
import { pose, rig, type Joint } from './joints'
import { cover, turning } from './rotorcraft-disc'

// FLIGHTS are the core's words in five flights, and how it flapped the blades in each
// (world/games/air/aircraft/h125, stepped once from the words).
const FLIGHTS: [string, Record<number, number>, [number, number, number]][] = [
  ['hover', { 1: 600.00003, 4: 8e-05, 6: 0.99945, 7: 0.02924, 8: 0.00045, 9: 0.01541, 14: 0.88566, 15: 1, 16: 1, 17: 9.60183, 18: 0.01298, 19: -0.00835, 20: 965.97377, 21: 0.5792, 27: -0.00042, 28: -0.00123, 121: 0.11788, 122: 0.1987 }, [0.0354, 0.0011, -0.0006]],
  ['cruise', { 1: 599.99996, 3: 61.99986, 4: -5e-05, 5: -0.00293, 6: 0.99936, 7: 0.02214, 8: -0.00035, 9: -0.02804, 10: -0.00049, 11: 1e-05, 14: 0.90632, 15: 1.00001, 16: 1.00001, 17: 1.63392, 18: 2.66051, 19: 0.2809, 20: 993.8949, 21: 0.66837, 27: 0.02801, 28: -0.15679, 121: 0.15428, 122: 0.0683 }, [0.0385, 0.0659, -0.0061]],
  ['slow', { 1: 600.0, 3: 19.99997, 4: -2e-05, 5: -1e-05, 6: 0.99979, 7: 0.01202, 8: 0.00045, 9: 0.01645, 10: -0.00011, 11: 0.00075, 12: -3e-05, 14: 0.85469, 15: 1.0, 16: 1.0, 17: 5.32843, 18: 6.32779, 19: 0.19158, 20: 925.99095, 21: 0.45527, 27: 0.02984, 28: -0.0424, 121: 0.10317, 122: 0.11522 }, [0.0415, 0.0165, -0.0069]],
  ['pulling and rolling', { 1: 600.69946, 3: 43.85852, 4: 3.1044, 5: 1.51018, 6: 0.98028, 7: 0.16818, 8: -0.00059, 9: 0.10371, 10: 0.69367, 11: 0.0509, 12: 0.69779, 14: 0.8524, 15: 0.99282, 16: 0.99282, 17: 3.88556, 18: 8.36685, 19: 4.08703, 20: 918.08978, 21: 0.44398, 27: 0.07242, 28: 0.03747, 121: 0.10184, 122: 0.05009 }, [0.0670, -0.0207, -0.0242]],
  ['over the other way, slipping', { 1: 606.54035, 3: 40.31923, 4: 5.45124, 5: 4.90658, 6: 0.97725, 7: -0.02626, 8: -0.20931, 9: -0.02208, 10: -0.71413, 11: -0.34472, 12: -0.63116, 14: 0.83446, 15: 1.00353, 16: 1.00353, 17: 0.85503, 18: -1.67587, 19: -3.7326, 20: 905.4024, 21: 0.38638, 27: -0.03097, 28: -0.15668, 121: 0.10184, 122: 0.19146 }, [0.0073, 0.0464, 0.0136]],
]
const state = (given: Record<number, number> = {}): Float64Array => {
  const words = new Float64Array(256) // more than the core has
  words[STATE.attitude] = 1
  for (const [i, v] of Object.entries(given)) words[Number(i)] = v
  return words
}
const COLD = state({ [STATE.trailing]: 0.5 * Math.PI / 180 })

describe('the rotor', () => {
  it.each(FLIGHTS)('flaps as the flight core has it: %s', (_, given, [cone, aft, side]) => {
    const { drives } = advance(undefined, state(given), 0)
    const sag = (9.80665 * MAIN.weight) / (MAIN.beat * drives['rotor.main.speed'] ** 2) // the blades' weight, which the model draws
    expect(Math.abs(drives['rotor.cone'] - cone - sag) * MAIN.radius).toBeLessThan(0.025) // m, at the tip
    expect(Math.abs(drives['rotor.tilt.fore'] - aft)).toBeLessThan(0.012)
    expect(Math.abs(drives['rotor.tilt.side'] - side)).toBeLessThan(0.012)
  })
  it('turns clockwise from above at 386 rpm, its tail at 2,022', () => {
    let moving = advance(undefined, state(FLIGHTS[0][1]), 0)
    for (let i = 0; i < 60; i++) moving = advance(moving, state(FLIGHTS[0][1]), 1 / 60)
    const turned = (speed: number) => ((speed + Math.PI) % (2 * Math.PI)) - Math.PI
    expect(moving.main).toBeCloseTo(turned(386 / 60 * 2 * Math.PI), 5)
    expect(moving.tail).toBeCloseTo(turned(2022 / 60 * 2 * Math.PI), 5)
    expect(moving.drives['rotor.main.speed']).toBeCloseTo(MAIN.speed)
    expect(moving.drives['rotor.tail.speed']).toBeCloseTo(TAIL.speed)
  })
  it('stands still with the engine off, its blades unbent but for their sag', () => {
    const { drives } = advance(undefined, COLD, 1)
    for (const drive of ['rotor.main', 'rotor.main.speed', 'rotor.tail', 'rotor.tail.speed', 'rotor.cone', 'rotor.flap.1', 'rotor.flap.2', 'rotor.flap.3', 'rotor.lag.1', 'slip']) expect(drives[drive]).toBeCloseTo(0, 6)
  })
  it('shows a blade that comes round to the port side the pitch the stick gives it there', () => {
    const words = state({ [STATE.engine + 2]: 1, [STATE.trailing]: 0.1, [STATE.slat]: 0.02, [STATE.flap]: -0.05 })
    const moving = advance({ main: Math.PI / 2, tail: 0, drives: {} }, words, 0)
    expect(moving.drives['rotor.pitch.1']).toBeCloseTo(0.1 - MAIN.still - 0.05, 6)
  })
  it('draws one flown elsewhere as in a cruise', () => {
    const { drives } = advance(undefined, null, 0.01)
    expect(drives['rotor.main.speed']).toBeCloseTo(MAIN.speed)
    expect(drives['rotor.cone']).toBeGreaterThan(0.02)
  })
})

describe('the skids', () => {
  it('hang in flight, stand where they were drawn, and give under more, each on its own', () => {
    const at = (clear?: number[], words: Float64Array | null = state()) => { const { drives } = advance(undefined, words, 0, clear); return [drives['skid.left'], drives['skid.right']].map((slid) => slid / Math.hypot(1, 0.35)) }
    expect(at()[0]).toBeCloseTo(-PRESSED, 6)
    expect(at()[1]).toBeCloseTo(-PRESSED, 6)
    expect(at([0, -0.02])[0]).toBeCloseTo(0, 6)
    expect(at([0, -0.02])[1]).toBeCloseTo(0.02, 6)
    expect(at([0.02, 5], null)[0]).toBeCloseTo(-0.02, 6)
    expect(at([0.02, 5], null)[1]).toBeCloseTo(-PRESSED, 6)
    expect(at([-1, 0])[0]).toBeCloseTo(0.28, 6)
  })
})

describe('the string on the windscreen', () => {
  const going = (across: number, along = 40) => advance(undefined, state({ [STATE.velocity]: along, [STATE.velocity + 2]: across, [STATE.engine + 2]: 1 }), 0).drives.slip
  it('streams to port as the aircraft slides to starboard, and hangs with no wind on it', () => {
    expect(going(8)).toBeCloseTo(-Math.atan2(8, 40), 6)
    expect(going(-8)).toBeGreaterThan(0.1)
    expect(going(2, 2)).toBeCloseTo(0, 6)
    expect(going(5, -20)).toBeCloseTo(0, 6)
  })
})

describe('what is heard', () => {
  it('slaps in a gentle descent under power, and in no other flight', () => {
    const slap = (speed: number, climb: number, torque = 0.4) => sound(state({ [STATE.mach]: speed / 340, [STATE.velocity + 1]: climb, [STATE.engine]: 0.9, [STATE.engine + 2]: 1, [STATE.engine + 7]: torque })).slap
    expect(slap(32, -3)).toBe(1)
    for (const quiet of [slap(32, 0), slap(62, -3), slap(0, -3), slap(32, -12), slap(32, -3, 0)]) expect(quiet).toBe(0)
  })
  it('is a cruise from one flown elsewhere, whose skids are not known of', () => {
    expect(sound(null)).toMatchObject({ rotor: 1, slap: 0, speed: 0 })
    expect(sound(null).slide).toBeUndefined()
  })
  it('takes the wind from the air, the shaking from the rotor and the fire from its heat', () => {
    expect(sound(state({ [STATE.mach]: 0.2, [STATE.velocity]: 5, [STATE.velocity + 1]: -3, [STATE.buffet]: 0.4, [STATE.engine + 6]: 1000 }))).toMatchObject({ speed: 68, sink: 3, shake: 0.4, fire: 1, slide: null })
    expect(sound(state({ [STATE.engine + 6]: 295 })).fire).toBe(0)
  })
  it("scrapes by how fast its skids slide over what they stand on, a ship's deck included", () => {
    const on = (speed: number, footing?: () => { x: number; z: number }) => sound(state({ [STATE.wow]: 1, [STATE.velocity]: speed }), footing).slide
    expect(on(14, () => ({ x: 14, z: 0 }))).toBe(0)
    expect(on(3, () => ({ x: 0, z: 4 }))).toBe(5)
    expect(on(14)).toBe(0)
    expect(sound(state({ [STATE.velocity]: 14 }), () => ({ x: 0, z: 0 })).slide).toBeNull()
  })
})

// the built model, whose parts these drives turn
const file = fileURLToPath(new URL('../assets/h125.glb', import.meta.url))
interface Node { name: string; children?: number[]; translation?: [number, number, number]; mesh?: number }
function tree(): Object3D {
  const raw = readFileSync(file), { nodes, scenes } = JSON.parse(raw.subarray(20, 20 + raw.readUInt32LE(12)).toString()) as { nodes: Node[]; scenes: { nodes: number[] }[] }
  const made = nodes.map((n) => {
    const o = new Object3D()
    o.name = n.name
    if (n.translation) o.position.set(...n.translation)
    return o
  })
  nodes.forEach((n, i) => n.children?.forEach((c) => made[i].add(made[c])))
  const whole = new Object3D()
  whole.add(...scenes[0].nodes.map((i) => made[i]))
  return whole
}
describe.runIf(row && existsSync(file))('the built model', () => {
  const joints = () => (row!.exterior.points as unknown as { joints: Record<string, Joint> }).joints
  const at = (o: Object3D) => o.getWorldPosition(new Vector3())
  it('has every joint, and each of its drives a setting, but for what the loadout hangs', () => {
    const model = tree(), { drives } = advance(undefined, state(FLIGHTS[1][1]), 0)
    for (const [name, joint] of Object.entries(joints())) {
      expect(model.getObjectByName(name), name).toBeDefined()
      for (const drive of [joint.drive, ...Object.values(joint.morphs ?? {}).map((m) => m.drive)]) if (drive && drive !== 'stores') expect(value(drive, { moving: { main: 0, tail: 0, drives } }), `${name} ${drive}`).toBeTypeOf('number')
    }
    expect(value('gear.nose', { moving: { main: 0, tail: 0, drives } })).toBeUndefined()
    expect(Object.entries(joints()).filter(([, joint]) => joint.drive === 'stores').map(([name]) => name)).toEqual(['sling']) // hang.ts shows it
  })
  it('keeps each pitch rod on the plate, whatever the stick asks and wherever the rotor stands', () => {
    const model = tree(), parts = rig(model, joints()), plate = model.getObjectByName('swashplate_rotating')!
    const rods = [1, 2, 3].map((n) => model.getObjectByName(`pitch_rod_${n}`)!)
    const feet = rods.map((rod) => {
      const foot = new Object3D()
      plate.add(foot)
      foot.position.copy(at(rod).sub(at(plate)))
      return foot
    })
    let least = Infinity, most = -Infinity
    for (const main of [0, 0.7, 2, 4, 5.5])
      for (const [collective, aft, side] of [[0.03, 0, 0], [0.25, 0, 0], [0.12, 0.2, 0], [0.12, 0, -0.2], [0.2, -0.12, 0.15]]) {
        const moving = advance({ main, tail: 0, drives: {} }, state({ [STATE.engine + 2]: 1, [STATE.trailing]: collective, [STATE.slat]: aft, [STATE.flap]: side }), 0)
        pose(parts, (drive) => value(drive, { moving }))
        model.updateMatrixWorld(true)
        rods.forEach((rod, n) => {
          const gap = at(rod).distanceTo(at(feet[n]))
          expect(gap, `rod ${n + 1} at ${main}, ${collective} ${aft} ${side}`).toBeLessThan(0.009)
          least = Math.min(least, at(rod).y)
          most = Math.max(most, at(rod).y)
        })
      }
    expect(most - least).toBeGreaterThan(0.04) // they did move
  })
  it('stands on its skids: under FEET lies the bottom of each, as high as the drive says', () => {
    const { joints: all } = row!.exterior.points as unknown as { joints: Record<string, { axis: number[] }> }
    for (const side of ['left', 'right']) expect(all[`skid_${side}`].axis[1]).toBeCloseTo(1 / Math.hypot(1, 0.35), 3)
    const { points } = row!.exterior.points as unknown as { points: { ground: number[] } }
    expect(points.ground[1]).toBeCloseTo(FEET[0][1], 2)
  })
  it('has its paint read inside each face, so that its colours stay apart when it is a few pixels long', () => {
    expect(row!.centroid).toBe(true)
  })
  it('shows its blades standing and the discs turning, and in the viewer the blades', () => {
    const model = tree(), parts = rig(model, joints()), there = (name: string) => model.getObjectByName(name)!.visible
    const show = (words: Float64Array) => { const moving = advance(undefined, words, 0); pose(parts, (drive) => value(drive, { moving })); return moving }
    expect(still(show(COLD))).toBe(true) // which its distant stages go by
    expect(['rotor_main_blades', 'rotor_main_disc', 'rotor_tail_blades', 'rotor_tail_disc'].map(there)).toEqual([true, false, true, false])
    expect([still(show(state(FLIGHTS[1][1]))), still()]).toEqual([false, false])
    expect(['rotor_main_blades', 'rotor_main_disc', 'rotor_tail_blades', 'rotor_tail_disc'].map(there)).toEqual([false, true, false, true])
    expect(shown(tree()).getObjectByName('rotor_main_disc')!.visible).toBe(false)
  })
  it('shows the sling hook in the viewer only when asked', () =>
    expect([shown(tree()), shown(tree(), true)].map((m) => m.getObjectByName('sling')?.visible ?? 'none')).toEqual(tree().getObjectByName('sling') ? [false, true] : ['none', 'none']))
  it('puts the tip of the disc where the blades have flapped to', () => {
    const points = (row!.exterior.points as unknown as { points: { rotors: { main: { hub: number[]; axis: number[]; radius: number } } } }).points.rotors.main
    const model = tree(), parts = rig(model, joints()), disc = model.getObjectByName('rotor_main_disc')!, hub = new Vector3(...points.hub), mast = new Vector3(...points.axis)
    const moving = advance({ main: 0, tail: 0, drives: {} }, state(FLIGHTS[3][1]), 0), { drives } = moving
    pose(parts, (drive) => value(drive, { moving }))
    for (const n of [1, 2, 3]) {
      const blade = model.getObjectByName(`rotor_main_blade_${n}_pitch`)!, tip = new Object3D(), rim = new Object3D()
      const turn = (2 * Math.PI * (n - 1)) / 3, out = new Vector3(-Math.cos(turn), 0, -Math.sin(turn))
      out.addScaledVector(mast, -out.dot(mast)).normalize()
      blade.add(tip)
      disc.add(rim)
      tip.position.copy(out).multiplyScalar(points.radius - MAIN.hinge)
      rim.position.copy(out).multiplyScalar(points.radius).addScaledVector(mast, drives['rotor.cone'] * (points.radius - MAIN.hinge))
      model.updateMatrixWorld(true)
      const high = (o: Object3D) => at(o).sub(hub).dot(mast)
      expect(Math.abs(high(tip) - high(rim)), `blade ${n}`).toBeLessThan(0.06)
      expect(Math.abs(high(tip))).toBeGreaterThan(0.1)
    }
  })
  it.each([['main', 'rotor_main_disc', ['rotor_main_blade_1_pitch', 'rotor_main_blade_2_pitch', 'rotor_main_blade_3_pitch']], ['tail', 'rotor_tail_disc', ['rotor_tail_blade_1', 'rotor_tail_blade_2']]] as const)('catches the blades where they are: %s', (which, name, blades) => {
    const model = tree(), rotor = ROTORS[which]
    Object.assign(model.getObjectByName(name)!, { isMesh: true, material: new MeshStandardMaterial() })
    const parts = rig(model, joints()), disc = turning(model, name, rotor)!, first = new Vector3(...rotor.first)
    model.updateMatrixWorld(true)
    const tips = blades.map((blade, n) => { // a point out along each as it stands before they turn
      const tip = new Object3D(), out = first.clone().applyAxisAngle(new Vector3(...rotor.axis).normalize(), (2 * Math.PI * n) / rotor.blades)
      const hub = model.getObjectByName(name)!.getWorldPosition(new Vector3())
      model.getObjectByName(blade)!.attach(tip)
      tip.position.copy(model.getObjectByName(blade)!.worldToLocal(out.multiplyScalar(0.7).add(hub)))
      return tip
    })
    for (const turn of [0, 0.4, 1.9, -2.6]) {
      const moving = { main: which === 'main' ? turn : 0, tail: which === 'tail' ? turn : 0, drives: { 'rotor.main': which === 'main' ? turn : 0, 'rotor.tail': which === 'tail' ? turn : 0 } as Record<string, number> }
      pose(parts, (drive) => value(drive, { moving }) ?? 0)
      model.updateMatrixWorld(true)
      disc.turn(turn, 1e-6, 1 / 60)
      for (const tip of tips) {
        const behind = disc.behind(model.getObjectByName(name)!.worldToLocal(at(tip))), period = (2 * Math.PI) / rotor.blades
        expect([cover(0.03, behind, 0.001, rotor.blades), cover(0.03, behind + period / 2, 0.001, rotor.blades)], `${tip.parent!.name} at ${turn}`).toEqual([1, 0])
      }
    }
  })
  it('names lamps the points file has', () => {
    const lights = (row!.exterior.points as unknown as { points: { lights: Record<string, unknown> } }).points.lights
    for (const name of Object.values(row!.lights).flat()) expect(lights, name).toHaveProperty(name)
  })
})
