// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { describe, expect, it } from 'vitest'

import airframes from './airframes.json'
import { type Carriage, falls, flown, type Hardpoint, rounds, seat as seated } from './hang'
import { bays, type Joint, pose, rig, stow } from './joints'
import { copy } from './skins'
import { entries, jettison, outcomes } from './stores'
import { carriage, CONTACTS, type Jet, type Points, row, value } from './typhoon'

// asset is where a model's files are, less their endings: the finished one's where there is one.
const asset = (name: string): string => {
  const [finished, made] = [name, `${name}-new`].map((file) => fileURLToPath(new URL(`../assets/${file}`, import.meta.url)))
  return existsSync(`${finished}.glb`) ? finished : made
}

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
  const hook = { top: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] } // where a pylon holds a bomb by its lugs
  const points = {
    hardpoints: {
      1: { parts: ['rail_1'], rounds: { rail_1: seat('asraam') } }, 3: { parts: ['pylon_3', 'rail_3'], rounds: { rail_3: seat('asraam') }, store: hook },
      5: { parts: ['pylon_5', 'tank_5'] }, 7: { parts: ['pylon_7'], store: hook }, 9: { parts: [], rounds: { airframe: seat('meteor') } }, 10: { parts: [], rounds: { airframe: seat('meteor') } },
      13: { parts: ['pylon_13'], store: { kind: 'litening', ...hook } },
    },
  } as unknown as Points
  it('shows each entry of a station’s by its name there', () => {
    expect(carriage(points)).toEqual({
      rail1: { parts: ['rail_1'] }, asraam1: { round: { part: 'rail_1', kind: 'asraam' } },
      rail3: { parts: ['pylon_3', 'rail_3'] }, 'pylon-small3': { parts: ['pylon_3'] }, asraam3: { round: { part: 'rail_3', kind: 'asraam' } },
      paveway43: { round: { part: 'pylon_3', kind: 'paveway4' } }, pylon7: { parts: ['pylon_7'] }, paveway47: { round: { part: 'pylon_7', kind: 'paveway4' } },
      pylon5: { parts: ['pylon_5'] }, tank5: { parts: ['tank_5'] },
      meteor9: { round: { part: 'airframe', kind: 'meteor' } }, '120c9': { round: { part: 'airframe', kind: 'aim120c' } },
      meteor10: { round: { part: 'airframe', kind: 'meteor' } }, '120c10': { round: { part: 'airframe', kind: 'aim120c' } },
      'pylon-middle13': { parts: ['pylon_13'] }, litening13: { round: { part: 'pylon_13', kind: 'litening-british' } },
    })
  })
  it('drops a tank with its pylon, however it is thrown off, and a launcher without the one it hangs from', () => {
    const jet = { aircraft: 'typhoon', parts: carriage(points) }, tank = { fixture: 'pylon', stores: ['tank'] }, missile = { fixture: 'rail', stores: ['asraam'] }
    const left = (station: number, slot: typeof tank, what: 'stores' | 'rack') => entries(station, jettison({ [station]: slot }, station, what, 'typhoon')[station], 'typhoon')
    expect(entries(5, tank, 'typhoon').flatMap((name) => falls(5, tank, name, jet)).sort()).toEqual(['pylon_5', 'tank_5'])
    expect([left(5, tank, 'stores'), left(5, tank, 'rack')]).toEqual([[], []])
    expect(falls(3, missile, 'rail3', jet)).toEqual(['rail_3'])
    expect(left(3, missile, 'rack')).toEqual(['pylon-small3'])
  })
  it('drops a bomb from under its pylon, which stays', () => {
    const jet = { aircraft: 'typhoon', parts: carriage(points) }, bomb = { fixture: 'pylon', stores: ['paveway4'] }
    for (const [station, pylon, part] of [[3, 'pylon-small3', 'pylon_3'], [7, 'pylon7', 'pylon_7']] as const) {
      expect(entries(station, bomb, 'typhoon')).toEqual([pylon, `paveway4${station}`])
      expect(rounds(station, bomb, jet)).toEqual([{ name: `paveway4${station}`, part, kind: 'paveway4' }])
      for (const what of ['stores', 'rack'] as const) expect(entries(station, jettison({ [station]: bomb }, station, what, 'typhoon')[station], 'typhoon'), `${station} ${what}`).toEqual([pylon])
    }
  })
  it('hangs the targeting pod in its own colours from the centreline’s pylon, which stays', () => {
    const jet = { aircraft: 'typhoon', parts: carriage(points) }, pod = { fixture: 'litening', stores: [] }
    expect(entries(13, pod, 'typhoon')).toEqual(['pylon-middle13', 'litening13'])
    expect(rounds(13, pod, jet)).toEqual([{ name: 'litening13', part: 'pylon_13', kind: 'litening-british' }])
    expect(seated(points.hardpoints[13] as Hardpoint, rounds(13, pod, jet)[0])).toEqual({ kind: 'litening-british', mount: hook.top, forward: hook.forward, up: hook.up })
    for (const [what, left] of [['stores', ['pylon-middle13', 'litening13']], ['rack', ['pylon-middle13']]] as const) expect(entries(13, jettison({ 13: pod }, 13, what, 'typhoon')[13], 'typhoon'), what).toEqual(left)
  })
  it('offers no pylon without what it carries', () => {
    const offered = (station: number) => outcomes(station, true, 'typhoon').filter((one) => !one.hidden).map((one) => one.id)
    expect([3, 5, 7, 13].map(offered)).toEqual([['', 'rail:', 'rail:asraam', 'pylon:paveway4'], ['', 'pylon:tank'], ['', 'pylon:paveway4'], ['', 'litening:']])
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
    sheds: Record<'left' | 'right', string>
    strips: Record<'left' | 'right', number[]>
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
  // engine.ts's shed_panels hides the node the points file names, and with it all that rides there.
  it('parts with a wing’s outer half and all that goes with it, and with nothing else', () => {
    const file = readFileSync(`${asset('typhoon')}.glb`)
    const nodes = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString()).nodes as { name: string; mesh?: number; children?: number[] }[]
    const pylons = { left: ['pylon_4', 'rail_2', 'rail_4'], right: ['pylon_3', 'rail_1', 'rail_3'] }
    for (const side of ['left', 'right'] as const) {
      const torn = nodes.findIndex((node) => node.name === points.sheds[side])
      expect(nodes[torn]?.mesh, points.sheds[side]).toBeTypeOf('number')
      const drawn: string[] = []
      const walk = (index: number): void => {
        if (nodes[index].mesh !== undefined) drawn.push(nodes[index].name)
        nodes[index].children?.forEach(walk)
      }
      walk(torn)
      expect(drawn.sort()).toEqual([...['flaperon_outer', 'pod', 'slat_outer', 'wing_outer'].map((part) => `${part}_${side}`), ...pylons[side]].sort())
      const stations = airframes.aircraft.typhoon.breaks[side].stations.map(String)
      expect([...new Set(pylons[side].map((part) => part.slice(-1)))].sort(), 'the stations the game takes with it').toEqual(stations)
    }
    expect(points.strips).toEqual({ left: [4, 4], right: [12, 4] })
  })
})

const distant = `${asset('typhoon-far')}.glb`
describe.skipIf(!row || !existsSync(distant))('the distant stages', () => {
  it('have every part the engine shows, and no other, which would hang on the jet whatever it carries', () => {
    const file = readFileSync(distant)
    const names = (JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString()).nodes as { name?: string }[]).flatMap((node) => node.name ?? [])
    expect(row!.far).toContain('typhoon-far')
    expect(names.sort()).toEqual(['airframe', 'burner', 'down', 'far', 'up', ...(row!.exterior.points.points.stores as string[])].sort())
  })
  it("have the paint's own gloss, without which they go dull as they take over", () => {
    expect(row!.shine).toEqual({ roughness: 0.62, metalness: 0 })
  })
})

// The packed jet as the game's own reader takes it. AIR_TYPHOON names another
// build's files, less their endings.
const packed = process.env.AIR_TYPHOON ?? asset('typhoon')
describe.skipIf(!existsSync(`${packed}.glb`))('the packed jet', () => {
  const { joints, points } = JSON.parse(existsSync(`${packed}.json`) ? readFileSync(`${packed}.json`, 'utf8') : '{}') as { joints: Record<string, Joint>; points: { ground: number } }
  // load reads it without its pictures, which node cannot decode
  const load = async (): Promise<THREE.Object3D> => {
    const file = readFileSync(`${packed}.glb`), long = file.readUInt32LE(12)
    const document = JSON.parse(file.subarray(20, 20 + long).toString('utf8'))
    document.materials = document.materials.map((m: { name: string }) => ({ name: m.name }))
    for (const name of ['images', 'textures', 'samplers']) delete document[name]
    const text = Buffer.from(JSON.stringify(document)), head = Buffer.alloc(20)
    const body = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, ' ')]), rest = file.subarray(20 + long)
    ;[0x46546c67, 2, 20 + body.length + rest.length, body.length, 0x4e4f534a].forEach((word, i) => head.writeUInt32LE(word, i * 4))
    const whole = Buffer.concat([head, body, rest])
    const loader = new GLTFLoader()
    loader.setMeshoptDecoder(MeshoptDecoder)
    return copy((await loader.parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length) as ArrayBuffer, '')).scene)
  }
  // lowest is how far down a mesh reaches as its joints stand, metres
  const lowest = (jet: THREE.Object3D, mesh: THREE.Mesh): number => {
    jet.updateMatrixWorld(true)
    const at = new THREE.Vector3()
    let low = Infinity
    for (let i = 0; i < mesh.geometry.attributes.position.count; i++) low = Math.min(low, mesh.localToWorld(mesh.getVertexPosition(i, at)).y)
    return low
  }

  it('leaves its legs and their bays out while the doors are shut, and lets the legs down to the ground', async () => {
    const jet = await load(), posed = rig(jet, joints), list = bays(jet, posed)
    const wells = jet.getObjectByName('wells') as THREE.SkinnedMesh
    const meshes: THREE.Mesh[] = []
    jet.traverse((node) => {
      if ((node as THREE.Mesh).isMesh) meshes.push(node as THREE.Mesh)
    })
    const shown = (node: THREE.Object3D | null): boolean => !node || (node.visible && shown(node.parent))
    const drawn = (): THREE.Mesh[] => meshes.filter(shown)
    for (const leg of ['gear_nose_strut', 'gear_left_strut', 'gear_right_strut', 'gear_left_wheel']) expect(wells.skeleton.bones.map((bone) => bone.name), leg).toContain(leg)
    const all = drawn().length
    stow(list, () => 0)
    expect(drawn(), 'the doors shut').toHaveLength(all - 1)
    expect(drawn()).not.toContain(wells)
    stow(list, (drive) => (drive === 'gear.doors' ? 0.1 : 0))
    expect(drawn(), 'the doors ajar').toContain(wells)
    expect(lowest(jet, wells)).toBeGreaterThan(points.ground + 0.5)
    pose(posed, (drive) => (drive.startsWith('gear.') ? 1 : drive === 'oleo.nose' ? 0.3 : drive.startsWith('oleo.') ? 0.34 : undefined))
    expect(lowest(jet, wells)).toBeCloseTo(points.ground, 1)
  }, 60_000)

  it('moves its other parts as the bones of one mesh, so that it draws in few calls', async () => {
    const jet = await load()
    const drawn = jet.getObjectsByProperty('isMesh', true) as THREE.Mesh[]
    expect(drawn.length).toBeLessThan(60) // 140 with every part a mesh of its own
    expect(drawn.reduce((sum, mesh) => sum + mesh.geometry.index!.count / 3, 0)).toBeLessThan(600_000) // 804,563 with every face
    const moving = jet.getObjectsByProperty('isSkinnedMesh', true) as THREE.SkinnedMesh[]
    const bones = new Set(moving.flatMap((mesh) => mesh.skeleton.bones.map((bone) => bone.name)))
    for (const name of ['airbrake', 'canard_left', 'rudder', 'nozzle_left_petal_1', 'gear_nose_door', 'hook', 'probe_arm']) expect(bones, name).toContain(name)
    // a plain copy leaves the mesh on the bones it was copied from
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    expect(/Object\.entries\(typhoon\.built\)[^]*?prepare:[^]*?\n {4}\}/.exec(viewer)?.[0]).toMatch(/const model = skinned\(gltf\.scene\)/)
  }, 60_000)
})
