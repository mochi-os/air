// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { beforeAll, describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { fit, fly, point, rings, type Fitted, type Points } from './cockpit'
import { carriage, CONTACTS, parked, rows, value, type Points as Places } from './falcon'
import { built, seat } from './hang'

// The F-16's detailed cockpit (tools/f16/cockpit) as the game's own reader takes
// it. The build stays out of git until it ships, so a clone without it skips
// this; AIR_FALCON_COCKPIT names another build's files, less their endings.
const at = process.env.AIR_FALCON_COCKPIT ?? fileURLToPath(new URL('../assets/f16-cockpit-new', import.meta.url))
const model = (kind: string): string => [kind, `${kind}-new`].map((name) => fileURLToPath(new URL(`../assets/${name}.glb`, import.meta.url))).find(existsSync)!
const HANDS = ['stick', 'throttle', 'seat', 'armrest'] // what a hand reaches round, which hides nothing from the pointer

// load reads a model without its pictures, which node cannot decode.
async function load(path: string): Promise<THREE.Group> {
  const file = readFileSync(path)
  const long = file.readUInt32LE(12)
  const document = JSON.parse(file.subarray(20, 20 + long).toString('utf8'))
  document.materials = document.materials.map((m: { name: string }) => ({ name: m.name }))
  delete document.images
  delete document.textures
  delete document.samplers
  const text = Buffer.from(JSON.stringify(document))
  const head = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, ' ')])
  const rest = file.subarray(20 + long)
  const start = Buffer.alloc(20)
  start.writeUInt32LE(0x46546c67, 0)
  start.writeUInt32LE(2, 4)
  start.writeUInt32LE(20 + head.length + rest.length, 8)
  start.writeUInt32LE(head.length, 12)
  start.writeUInt32LE(0x4e4f534a, 16)
  const whole = Buffer.concat([start, head, rest])
  return (await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length) as ArrayBuffer, '')).scene
}

// still is the cockpit's meshes as they stand, in pieces by part and place: a
// sight line then skins nothing and passes over what it comes nowhere near.
function still(f: Fitted): THREE.Object3D[] {
  const out: THREE.Object3D[] = [], v = new THREE.Vector3()
  f.root.updateMatrixWorld(true)
  for (const mesh of f.meshes as THREE.SkinnedMesh[]) {
    const { position, skinIndex } = mesh.geometry.attributes, index = mesh.geometry.index!, pieces = new Map<string, { places: number[]; bones: number[] }>()
    const world: number[] = []
    for (let i = 0; i < position.count; i++) world.push(...mesh.getVertexPosition(i, v).applyMatrix4(mesh.matrixWorld).toArray())
    for (let i = 0; i < index.count; i += 3) {
      const bone = skinIndex?.getX(index.getX(i)) ?? 0, first = index.getX(i) * 3
      const name = [bone, ...world.slice(first, first + 3).map((n) => Math.floor(n / 0.12))].join()
      const piece = pieces.get(name) ?? pieces.set(name, { places: [], bones: [] }).get(name)!
      for (let k = 0; k < 3; k++) {
        const at = index.getX(i + k) * 3
        piece.places.push(world[at], world[at + 1], world[at + 2])
        piece.bones.push(bone, 0, 0, 0)
      }
    }
    for (const { places, bones } of pieces.values()) {
      const geometry = new THREE.BufferGeometry()
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(places, 3))
      geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(bones, 4))
      out.push(Object.assign(new THREE.Mesh(geometry, mesh.material), { isSkinnedMesh: mesh.isSkinnedMesh, skeleton: mesh.skeleton }))
    }
  }
  return out
}

describe.skipIf(!existsSync(`${at}.glb`))("the F-16's cockpit in the game's reader", () => {
  let points: Points
  let f: Fitted
  beforeAll(async () => {
    points = JSON.parse(readFileSync(`${at}.json`, 'utf8')) as Points
    f = fit(await load(`${at}.glb`), points, () => new THREE.MeshBasicMaterial(), () => new THREE.MeshBasicMaterial())
  })

  it('takes every joint, skinned mesh, legend and lamp', () => {
    expect([...f.nodes.keys()].sort()).toEqual(Object.keys(points.joints).sort())
    for (const mesh of ['panels', 'panels_shell', 'panels_seat', 'screens', 'lenses']) expect((f.root.getObjectByName(mesh) as THREE.SkinnedMesh)?.isSkinnedMesh, mesh).toBe(true)
    expect([...f.legends.keys()].sort()).toEqual([...new Set(points.cockpit.legends.map((l) => l.group))].sort())
    expect([...f.lamps.keys()].sort()).toEqual(Object.keys(points.cockpit.lamps!).sort())
    expect(points.cockpit.around!.every((n) => HANDS.some((h) => n.startsWith(`${h}_`) || n === h))).toBe(true)
  })

  it('leaves no control out of the pointer’s reach, the head leaning as far as a shoulder strap lets it', () => {
    const lost: Record<string, string> = {}
    const eye = new THREE.Vector3().fromArray(points.cockpit.eye!), g = { ...f, meshes: still(f) }
    for (const name of Object.keys(points.cockpit.grips)) {
      const seen: string[] = []
      for (const lean of [[0, 0, 0], [0.12, -0.02, 0], [0.05, 0, -0.14], [0.05, 0, 0.14], [0.14, -0.06, -0.12], [0.14, -0.06, 0.12]]) {
        const c = new THREE.PerspectiveCamera(40, 1, 0.01, 20)
        c.position.copy(eye).add(new THREE.Vector3().fromArray(lean))
        const node = f.nodes.get(name)!
        c.lookAt(node.localToWorld(new THREE.Vector3().fromArray(points.cockpit.grips[name].centre)))
        c.updateMatrixWorld(true)
        const ring = rings(f.nodes, points, c, 800, 800).find((r) => r.name === name)
        const hit = ring && point(g, c, 800, 800, ring.x, ring.y)
        if (hit?.name === name) {
          seen.length = 0
          break
        }
        seen.push(hit?.name ?? 'nothing')
      }
      if (seen.length) lost[name] = seen.join(', ')
    }
    // a guarded switch answers once its guard is up
    for (const name of Object.keys(lost)) if (points.joints[`${name}_guard`]) delete lost[name]
    expect(lost).toEqual({})
  })

  it('moves the stick, the throttle, the gear handle and the pedals the way the hand does', () => {
    // each drive at its far end, and how the grip it carries has moved: forward, up, starboard, in metres
    const moved = (joint: string, drive: string, from: number, to: number): THREE.Vector3 => {
      const place = (value: number): THREE.Vector3 => {
        fly(f, { [drive]: value })
        f.root.updateMatrixWorld(true)
        const grip = points.cockpit.grips[joint]
        return f.nodes.get(joint)!.localToWorld(grip ? new THREE.Vector3().fromArray(grip.centre) : new THREE.Vector3(0, 0.2, 0))
      }
      const a = place(from)
      const b = place(to)
      place(from)
      return b.sub(a)
    }
    // the side stick answers force and barely moves: a sixteenth of an inch or so
    expect(moved('stick_roll', 'cockpit.pitch', 0, 1).x).toBeLessThan(-0.0005) // back
    expect(moved('stick_roll', 'cockpit.roll', 0, 1).z).toBeGreaterThan(0.0005) // right
    expect(moved('throttle', 'cockpit.throttle', 0, 1).x).toBeGreaterThan(0.05) // forward opens it
    expect(moved('gear', 'cockpit.gear', 0, 1).y).toBeGreaterThan(0.01) // up is 1
    expect(moved('pedal_left', 'cockpit.rudder', 0, -1).x * moved('pedal_right', 'cockpit.rudder', 0, -1).x).toBeLessThan(0) // one goes as the other comes
  })
})

describe('the F-16 as the game draws it', () => {
  const spot = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })
  const places: Places = {
    stores: [],
    gear: {},
    conformal: ['conformal_left', 'conformal_right'],
    hardpoints: {
      1: { parts: ['rail_1'], rounds: { rail_1: spot('aim9m'), rail_1_aim120c: spot('aim120c') } },
      2: { parts: ['pylon_2', 'rail_2'], rounds: { rail_2: spot('aim9m'), rail_2_aim120c: spot('aim120c') } },
      4: { parts: ['pylon_4', 'tank_4'] },
      5: { parts: ['pylon_5', 'tank_5'] },
    },
  }

  it('opens the receptacle as asked, and leaves what the F/A-18C also has to the engine', () => {
    const jet = { toe: 0, pressure: 0, receptacle: 0.4 }
    expect(value('receptacle', jet)).toBe(0.4)
    for (const drive of ['rudder', 'slat', 'trailing.left', 'gear.main', 'nozzle', 'stores']) expect(value(drive, jet), drive).toBeUndefined()
  })

  it('seats each kind on its own node, and leaves the launcher or pylon there when its store has gone', () => {
    const parts = carriage(places)
    expect(parts['120c1']).toEqual({ parts: [], round: { part: 'rail_1_aim120c', kind: 'aim120c' } })
    expect(parts['9m2']).toEqual({ parts: ['pylon_2', 'rail_2'], round: { part: 'rail_2', kind: 'aim9m' } })
    expect([parts.rail1, parts.rail2, parts.pylon4, parts.tank4, parts.pylon5, parts.belly5]).toEqual([undefined, { parts: ['pylon_2', 'rail_2'] }, { parts: ['pylon_4'] }, { parts: ['tank_4'] }, { parts: ['pylon_5'] }, { parts: ['tank_5'] }])
    expect(parts.conformal12).toEqual({ parts: ['conformal_left', 'conformal_right'] })
  })

  // each built model's own points file, where this tree has one
  describe.skipIf(!Object.keys(rows).length)('from its points file', () => {
    const read = (row: (typeof rows)[string]) =>
      row.exterior.points.points as unknown as Places & {
        gear: Record<string, { axle: number[]; radius: number; static: number }>
        lights: Record<string, unknown>
        nozzles: Record<string, { exit: number[] }>
        vapour: { canopy: number[][] }
      }

    it.each(Object.entries(rows))("%s stands over the physics' contacts, with every light and one exit", (kind, row) => {
      const points = read(row)
      for (const [leg, contact] of Object.entries(CONTACTS[kind])) {
        expect(points.gear[leg].axle[0], leg).toBeCloseTo(contact.attach[0], 3)
        expect(points.gear[leg].axle[2], leg).toBeCloseTo(contact.attach[2], 3)
        expect(points.gear[leg].radius, leg).toBeCloseTo(contact.radius, 3)
      }
      for (const name of [...row.lights.position, ...row.lights.strobe, row.lights.landing]) expect(points.lights, name).toHaveProperty(name)
      expect(points.nozzles.left.exit).toEqual(points.nozzles.right.exit)
      expect(points.vapour.canopy).toHaveLength(10)
    })

    // every store and rack the server's stations offer there is drawn, on the pylon or on what hangs from it
    it.skipIf(!built.mk84 || !built.gbu31_plain || !built.ter9a || !built.agm65g || !built.lau117 || !built.cbu87 || !built.cbu105).each(Object.entries(rows))('%s hangs each bomb, rack and Maverick its middle stations offer', (kind, row) => {
      const points = read(row)
      const parts = carriage(points)
      const hung: string[] = []
      for (const station of ['3', '7'])
        for (const { name, places = [] } of airframe(kind).stores.stations[Number(station) - 1].fixtures) {
          if (!name || name === 'launcher') continue // nothing hung, or the HARM's, below
          const rack = name === 'pylon' ? undefined : { name: `${name}${station}`, kind: name }
          if (rack) expect(parts[rack.name], rack.name).toEqual({ round: { part: `pylon_${station}`, kind: name } })
          for (const place of places)
            for (const [code, [entry]] of Object.entries(place)) {
              const { round } = parts[entry]
              expect(round, entry).toMatchObject({ part: `pylon_${station}`, kind: code.startsWith('gbu') ? `${code}_plain` : code, ...(rack && { rack }) })
              const at = seat(points.hardpoints[station] as never, { name: '', ...round! })!
              expect(at.forward[0], entry).toBeGreaterThan(0.99)
              expect(at.mount[1], entry).toBeLessThan(rack ? -0.5 : -0.35)
              hung.push(entry)
            }
        }
      expect(hung.filter((entry) => entry.startsWith('agm65g'))).toEqual(kind === 'f16c52' ? ['agm65g3d', 'agm65g7d'] : [])
      expect(hung.filter((entry) => entry.startsWith('cbu'))).toEqual(kind === 'f16c52' ? ['cbu1053', 'cbu873', 'cbu1057', 'cbu877'] : [])
      expect(hung).toHaveLength(kind === 'f16c52' ? 30 : 24)
      const [left, right] = ['b', 'c'].map((letter) => seat(points.hardpoints[3] as never, { name: '', ...parts[`gbu123${letter}`].round! })!.mount[2])
      expect(right - left).toBeCloseTo(0.32422, 3) // to port, then to starboard
    })

    it.skipIf(!built.agm88).each(Object.entries(rows))('%s hangs a HARM on its own launcher, nose first and clear of the pylon', (_, row) => {
      const points = read(row)
      const parts = carriage(points)
      for (const station of ['3', '7']) {
        expect(parts[`launcher${station}`]).toEqual({ parts: [`pylon_${station}`, `rail_${station}`] })
        expect(parts[`rail${station}`]).toBeUndefined()
        const { round, parts: shown } = parts[`agm88${station}`]
        expect([round, shown]).toEqual([{ part: `rail_${station}`, kind: 'agm88' }, [`pylon_${station}`, `rail_${station}`]])
        const at = seat(points.hardpoints[station] as never, { name: '', ...round! })!
        expect(at.forward[0]).toBeGreaterThan(0.99)
        expect(at.mount[1]).toBeLessThan(-0.6)
      }
    })

    // engine.ts's shed_panels hides the node the points file names, and with it all that rides there
    it.each(Object.entries(rows))("%s parts with a wing's outer piece and all that goes with it, and with nothing else", (kind, row) => {
      const { sheds, lights, hardpoints } = read(row) as unknown as { sheds: Record<string, string>; lights: Record<string, { node?: string }>; hardpoints: Record<string, { parts: string[] }> }
      const file = readFileSync(model(kind))
      const nodes = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString()).nodes as { name: string; mesh?: number; children?: number[] }[]
      for (const [side, stations] of [['left', ['1', '2', '3']], ['right', ['9', '8', '7']]] as const) {
        const torn = nodes.findIndex((node) => node.name === sheds[side])
        expect(nodes[torn]?.mesh, side).toBeTypeOf('number')
        const drawn: string[] = []
        const walk = (index: number): void => {
          if (nodes[index].mesh !== undefined) drawn.push(nodes[index].name)
          nodes[index].children?.forEach(walk)
        }
        walk(torn)
        const parts = stations.flatMap((station) => hardpoints[station].parts)
        expect(drawn.sort()).toEqual([...['wing', 'flap_leading', 'flaperon'].map((part) => `${part}_outer_${side}`), ...parts].sort())
        expect(drawn).toContain(lights[`position_tip_${side}`].node)
      }
    })

    it.each(Object.entries(rows))('%s has a node for every part and seat its stations name, and stands on its tyres', async (kind, row) => {
      const points = read(row)
      const scene = await load(model(kind))
      const parts = carriage(points)
      for (const [name, { parts: shown, round }] of Object.entries(parts))
        for (const part of [...(shown ?? []), ...(round ? [round.part] : [])]) expect(scene.getObjectByName(part), `${name}: ${part}`).toBeDefined()
      for (const [station, point] of Object.entries(points.hardpoints))
        for (const [kept, { kind: missile }] of Object.entries(point.rounds ?? {})) {
          const slot = Object.values(parts).find((p) => p.round?.part === kept)?.round
          if (missile === 'agm88' && !built.agm88) continue // a clone without the HARM's model hangs none
          expect(slot, `${station}: ${kept}`).toBeDefined()
          expect(seat(point as never, { name: '', ...slot! }), `${station}: ${kept}`).toBeDefined()
        }
      const jet = parked(scene, row.exterior.points)
      jet.updateMatrixWorld(true)
      for (const [leg, contact] of Object.entries(CONTACTS[kind])) {
        const low = new THREE.Box3().setFromObject(jet.getObjectByName(`gear_${leg}_wheel`)!, true).min.y
        const pressed = contact.attach[1] - low // the strut's give under the parked jet
        expect(pressed, leg).toBeLessThan(0)
        expect(pressed, leg).toBeGreaterThan(-0.08)
      }
    })
  })
})
