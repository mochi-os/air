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
import { bounds, fit, fly, point, rings, type Fitted, type Points } from './cockpit'
import { carriage, clean, CONTACTS, rows, value, type Points as Places } from './lightning'

// The F-35's detailed cockpit (tools/f35/interior_build.py) as the game's own
// reader takes it. The build stays out of git until it ships, so a clone
// without it skips this; AIR_LIGHTNING_COCKPIT names another build's files,
// less their endings.
const at = process.env.AIR_LIGHTNING_COCKPIT ?? fileURLToPath(new URL('../assets/f35-cockpit-new', import.meta.url))
const HANDS = ['stick', 'throttle', 'seat'] // what a hand reaches round, which hides nothing from the pointer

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

describe.skipIf(!existsSync(`${at}.glb`))("the F-35's cockpit in the game's reader", () => {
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
    expect(points.cockpit.around!.every((n) => HANDS.some((h) => n.startsWith(`${h}_`)))).toBe(true)
  })

  it('fits the sun’s shadow to the cockpit alone, not to a button this jet lacks, taken away with its lamp', () => {
    const box = bounds(f.root)
    expect(f.root.getObjectByName('lamp_conversion_button')!.getWorldPosition(new THREE.Vector3()).y).toBeGreaterThan(10)
    expect([box.min.y, box.max.y].every((y) => y > -0.5 && y < 2)).toBe(true)
  })

  it('leaves no control out of the pointer’s reach, the head leaning as far as a shoulder strap lets it', () => {
    const lost: Record<string, string> = {}
    const eye = new THREE.Vector3().fromArray(points.cockpit.eye!)
    for (const name of Object.keys(points.cockpit.grips)) {
      const seen: string[] = []
      for (const lean of [[0, 0, 0], [0.12, -0.02, 0], [0.05, 0, -0.14], [0.05, 0, 0.14], [0.14, -0.06, -0.12], [0.14, -0.06, 0.12]]) {
        const c = new THREE.PerspectiveCamera(40, 1, 0.01, 20)
        c.position.copy(eye).add(new THREE.Vector3().fromArray(lean))
        const node = f.nodes.get(name)!
        c.lookAt(node.localToWorld(new THREE.Vector3().fromArray(points.cockpit.grips[name].centre)))
        c.updateMatrixWorld(true)
        const ring = rings(f.nodes, points, c, 800, 800).find((r) => r.name === name)
        const hit = ring && point(f, c, 800, 800, ring.x, ring.y)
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

  it('moves the stick, the throttle, the gear handle and the canopy the way the hand and the jet do', () => {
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
    expect(moved('stick_roll', 'cockpit.stick_pitch', 0, 1).x).toBeLessThan(-0.005) // back
    expect(moved('stick_roll', 'cockpit.stick_roll', 0, 1).z).toBeGreaterThan(0.005) // right
    expect(moved('throttle', 'cockpit.throttle', 0, 1).x).toBeGreaterThan(0.05) // forward opens it
    expect(moved('gear_handle', 'cockpit.gear_handle', 0, 1).y).toBeLessThan(-0.01) // down is 1
    expect(moved('pedal_left', 'cockpit.rudder', 0, -1).x * moved('pedal_right', 'cockpit.rudder', 0, -1).x).toBeLessThan(0) // one goes as the other comes
  })
})

describe('the F-35 as the game draws it', () => {
  const seat = (kind: string) => ({ kind, mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] })

  it('turns the rudders together for yaw and apart to brake, opens each bay by its side and hides its reflectors', () => {
    const jet = { surfaces: { stabL: 0, stabR: 0, rudder: 0.2 }, toe: 0.1, pressure: 0, bays: { left: 0.5 } }
    expect(value('rudder.left', jet)).toBeCloseTo(0.1, 9)
    expect(value('rudder.right', jet)).toBeCloseTo(0.3, 9)
    expect([value('bay.left', jet), value('bay.right', jet), value('reflectors', jet)]).toEqual([0.5, 0, 0])
    for (const drive of ['rudder', 'trailing.left', 'gear.main', 'nozzle', 'stores']) expect(value(drive, jet), drive).toBeUndefined()
  })

  it('hangs each missile from its launcher, and leaves the outer pylon there when its own has gone', () => {
    const points: Places = {
      hardpoints: {
        1: { parts: ['pylon_left'], rounds: { pylon_left: seat('aim9x') } },
        5: { parts: ['launcher_inner_left'], rounds: { launcher_inner_left: seat('aim120c') } },
      },
    }
    const parts = carriage(points)
    expect(parts['120c5']).toEqual({ parts: ['launcher_inner_left'], round: { part: 'launcher_inner_left', kind: 'aim120c' } })
    expect([parts['9x1'].round?.part, parts.rail1]).toEqual(['pylon_left', { parts: ['pylon_left'] }])
  })

  it('shows the pod its gun comes in while it hangs, and nothing there otherwise', () => {
    const parts = carriage({ hardpoints: { 6: { parts: ['pod'], rounds: {} } } })
    expect(parts).toEqual({ gpu86: { parts: ['pod'] }, gpu96: { parts: ['pod'] } })
    const jet = new THREE.Group()
    for (const name of ['airframe', 'pod', 'pylon_left']) jet.add(Object.assign(new THREE.Group(), { name }))
    expect(clean(jet).children.filter((node) => node.visible).map((node) => node.name)).toEqual(['airframe'])
  })

  // each built model's own points file, where this tree has one
  describe.skipIf(!Object.keys(rows).length)('from its points file', () => {
    it.each(Object.entries(rows))('%s has the shared cockpit as far behind its nose as the others, its origin allowed for', async (_, row) => {
      const cockpit = await row.cockpit?.()
      if (!cockpit) return
      const { station } = (row.exterior.points as unknown as { frame: { station: number } }).frame // inches aft of the nose's tip
      const own = (cockpit.points as unknown as { frame: { origin: { station: number } } }).frame.origin.station
      expect(cockpit.offset).toBeCloseTo((station - own) * 0.0254, 4)
      const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
      expect(engine).toMatch(/root\.position\.x=pit_module\?\.offset\?\?0;/)
      expect(engine).toMatch(/g\.userData\.eye=\{ x:eye\[0\]\+root\.position\.x,/)
    })

    it.each(Object.entries(rows))('%s stands over the physics\' contacts, with every light and one exit', (kind, row) => {
      const points = row.exterior.points.points as unknown as {
        gear: Record<string, { axle: number[]; radius: number }>
        lights: Record<string, unknown>
        nozzles: Record<string, { exit: number[] }>
        vapour: { canopy: number[][] }
      }
      for (const [leg, contact] of Object.entries(CONTACTS[kind])) {
        expect(points.gear[leg].axle[0], leg).toBeCloseTo(contact.attach[0], 3)
        expect(points.gear[leg].axle[2], leg).toBeCloseTo(contact.attach[2], 3)
        expect(points.gear[leg].radius, leg).toBeCloseTo(contact.radius, 3)
      }
      for (const name of [...row.lights.position, ...row.lights.strobe, row.lights.landing]) expect(points.lights, name).toHaveProperty(name)
      expect(points.nozzles.left.exit).toEqual(points.nozzles.right.exit)
      expect(points.vapour.canopy).toHaveLength(10)
    })
  })
})

// A wing torn off in a fight takes with it all that hangs outboard of where it
// parts (engine.ts shed_panels): its lamps, and its outer pylon. AIR_LIGHTNING_JETS
// names another folder to take the jets from.
describe.each(['f35a', 'f35c', 'f35b'])('%s with a wing torn off', (kind) => {
  const file = `${process.env.AIR_LIGHTNING_JETS ?? fileURLToPath(new URL('../assets', import.meta.url))}/${kind}-new`
  it.skipIf(!existsSync(`${file}.glb`))('loses what stands outboard of the tear', async () => {
    const { points } = JSON.parse(readFileSync(`${file}.json`, 'utf8')) as { points: Places & { sheds: Record<string, string>; lights: Record<string, { node: string }> } }
    const jet = await load(`${file}.glb`)
    for (const [side, station] of [['left', '1'], ['right', '11']]) {
      const torn = jet.getObjectByName(points.sheds[side])
      expect(torn, `${side} panel`).toBeDefined()
      const gone = new Set<string>()
      torn?.traverse((node) => gone.add(node.name))
      expect(gone).toContain(points.lights[`position_wing_${side}`].node)
      for (const part of points.hardpoints[station].parts) expect(gone, part).toContain(part)
      const kept = side === 'left' ? 'right' : 'left'
      expect([...gone].filter((name) => name.endsWith(kept))).toEqual([])
    }
  })
})
