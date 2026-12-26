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
import { BORE, FIELD } from './a10c-hud'
import { fit, fly, point, rings, type Fitted, type Points } from './cockpit'

// The A-10C's detailed cockpit (tools/a10/cockpit) as the game's own reader takes
// it. The build stays out of git until it ships, so a clone without it skips
// this; AIR_A10C_COCKPIT names another build's files, less their endings.
const at = process.env.AIR_A10C_COCKPIT ?? fileURLToPath(new URL('../assets/a10c-cockpit-new', import.meta.url))
const HANDS = ['stick', 'throttle', 'seat', 'eject', 'ejection'] // what a hand reaches round, which hides nothing from the pointer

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

describe.skipIf(!existsSync(`${at}.glb`))("the A-10C's cockpit in the game's reader", () => {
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
        c.lookAt(f.nodes.get(name)!.localToWorld(new THREE.Vector3().fromArray(points.cockpit.grips[name].centre)))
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
    expect(lost).toEqual({})
  }, 300_000)

  it('shows the pilot the head-up display’s glass from its foot to its top, the gun’s cross on it', () => {
    const eye = new THREE.Vector3().fromArray(points.cockpit.eye!), barred: string[] = []
    const [glass, solid] = [true, false].map((clear) => still({ ...f, meshes: f.meshes.filter((mesh) => (mesh.name === 'combiner') === clear) }))
    const middle = (FIELD.top + FIELD.bottom) / 2, cross = -Math.tan(BORE), tall = 0.004 // the cross's upper arm
    for (const [up, right] of [[FIELD.top, FIELD.left], [FIELD.top, 0], [FIELD.top, FIELD.right], [cross + tall, 0], [cross, 0], [middle, FIELD.left * 0.7], [middle, 0], [middle, FIELD.right * 0.7], [FIELD.bottom + 0.003, 0]]) {
      const ray = new THREE.Raycaster(eye, new THREE.Vector3(1, up, right).normalize(), 0.05), far = ray.intersectObjects(glass, false)[0]?.distance ?? 0
      ray.far = far
      const met = ray.intersectObjects(solid, false)[0]
      if (!far || met) barred.push(`${right.toFixed(3)}, ${up.toFixed(3)}: ${met ? `something at ${met.distance.toFixed(3)}` : 'no glass'}`)
    }
    expect(barred).toEqual([])
  })

  it('moves the stick, the throttles, the gear handle and the pedals the way the hand does', () => {
    // each drive at its far end, and how a point on the control it moves has gone: forward, up, starboard, in metres
    const moved = (joint: string, drive: string, from: number, to: number, spot = [0, 0.3, 0]): THREE.Vector3 => {
      const place = (value: number): THREE.Vector3 => {
        fly(f, { [drive]: value })
        f.root.updateMatrixWorld(true)
        return f.nodes.get(joint)!.localToWorld(new THREE.Vector3().fromArray(points.cockpit.grips[joint]?.centre ?? spot))
      }
      const a = place(from), b = place(to)
      place(from)
      return b.sub(a)
    }
    expect(moved('stick_roll', 'cockpit.pitch', 0, 1).x).toBeLessThan(-0.05) // back lifts the nose
    expect(moved('stick_roll', 'cockpit.roll', 0, 1).z).toBeGreaterThan(0.04) // right
    for (const side of ['left', 'right']) expect(moved(`throttle_${side}`, `cockpit.throttle_${side}`, 0, 1).x).toBeGreaterThan(0.05) // forward opens it
    expect(moved('gear', 'cockpit.gear', 0, 1).y).toBeGreaterThan(0.01) // up is 1
    expect(moved('pedal_left', 'cockpit.rudder', 0, -1).x * moved('pedal_right', 'cockpit.rudder', 0, -1).x).toBeLessThan(0) // one goes as the other comes
  })
})
