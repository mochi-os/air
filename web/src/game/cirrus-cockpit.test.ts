// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { beforeAll, describe, expect, it } from 'vitest'
import { DETENT, fit, fly, point, press, release, rings, shaft, turn, wheel, type Fitted, type Points, type Ring } from './cockpit'

// The SR22's detailed cockpit (tools/sr22/cockpit_build.py) as the game's own
// reader takes it. The build stays out of git until it ships, so a clone
// without it skips this; AIR_CIRRUS_COCKPIT names another build's files, less
// their endings.
const at = process.env.AIR_CIRRUS_COCKPIT ?? ['', '-new'].map((end) => fileURLToPath(new URL(`../assets/sr22-cockpit${end}`, import.meta.url))).find((file) => existsSync(`${file}.glb`)) ?? ''
// what lies under each cover
const COVERED: Record<string, string[]> = { parachute_cover_inside: ['parachute_handle', 'parachute_pin'], selector_cover: ['selector', 'selector_lift'] }
// what the pilot's own seat cannot reach or see: the copilot's stick, pedals, door and seat, and what lies behind
const AWAY = /^(stick_right_|pedal_copilot_|door_right_|seat_right_|task_rear_)/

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
  return (await new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length) as ArrayBuffer, '')).scene
}

describe.skipIf(!existsSync(`${at}.glb`))("the SR22's cockpit in the game's reader", () => {
  let points: Points
  let f: Fitted
  beforeAll(async () => {
    points = JSON.parse(readFileSync(`${at}.json`, 'utf8')) as Points
    f = fit(await load(`${at}.glb`), points, () => new THREE.MeshBasicMaterial(), () => new THREE.MeshBasicMaterial())
  }, 60000)

  it('takes every joint, skinned mesh, legend and lamp', () => {
    expect([...f.nodes.keys()].sort()).toEqual(Object.keys(points.joints).sort())
    for (const mesh of ['panels', 'panels_shell', 'panels_seat', 'screens', 'lenses']) expect((f.root.getObjectByName(mesh) as THREE.SkinnedMesh)?.isSkinnedMesh, mesh).toBe(true)
    expect([...f.legends.keys()].sort()).toEqual([...new Set(points.cockpit.legends.map((l) => l.group))].sort())
    expect([...f.lamps.keys()].sort()).toEqual(Object.keys(points.cockpit.lamps!).sort())
  })

  // where a control's ring lands: its grip's middle, on what it rides
  const middle = (name: string): THREE.Vector3 => {
    const grip = points.cockpit.grips[name]
    const node = (grip.on && (f.nodes.get(grip.on) ?? f.root.getObjectByName(grip.on))) || f.nodes.get(name)!
    return node.localToWorld(new THREE.Vector3().fromArray(grip.centre))
  }

  it('gives a ring to every control a hand sets, and to none the flight moves', () => {
    for (const [name, c] of Object.entries(points.joints)) if (c.drive && !name.startsWith('variant_')) expect(!!points.cockpit.grips[name], name).toBe(!c.flown)
  })

  it('leaves none of the pilot’s controls out of the pointer’s reach, the head leaning as far as a belt lets it', () => {
    const lost: Record<string, string> = {}
    const eye = new THREE.Vector3().fromArray(points.cockpit.eye!)
    const leans = [[0, 0, 0], [0.12, -0.02, 0], [0.05, 0, -0.14], [0.05, 0, 0.14], [0.2, -0.1, -0.12], [0.2, -0.1, 0.12], [0.25, -0.15, 0.25], [0.1, 0, 0.3]]
    for (const name of Object.keys(points.cockpit.grips)) {
      if (AWAY.test(name)) continue
      const cover = Object.entries(COVERED).find(([, under]) => under.includes(name))?.[0] // what lies under a cover is reached with it open
      fly(f, Object.fromEntries(Object.keys(COVERED).map((c) => [`cockpit.${c}`, c === cover ? 1 : 0])))
      f.root.updateMatrixWorld(true)
      const seen: string[] = []
      for (const lean of leans) {
        const c = new THREE.PerspectiveCamera(40, 1, 0.01, 20)
        c.position.copy(eye).add(new THREE.Vector3().fromArray(lean))
        c.lookAt(middle(name))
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
    expect(lost).toEqual({})
  }, 120000)

  it('moves the stick, the levers, the pedals and the parachute’s handle the way the hand does', () => {
    // each drive at its far end, and how the grip it carries has moved: forward, up, starboard, in metres
    const moved = (joint: string, drive: string, from: number, to: number): THREE.Vector3 => {
      const place = (value: number): THREE.Vector3 => {
        fly(f, { [`cockpit.${drive}`]: value })
        f.root.updateMatrixWorld(true)
        return points.cockpit.grips[joint] ? middle(joint) : f.nodes.get(joint)!.localToWorld(new THREE.Vector3(0, 0.1, 0))
      }
      const a = place(from)
      const b = place(to)
      place(points.joints[drive].rest ?? 0)
      return b.sub(a)
    }
    for (const side of ['left', 'right']) {
      expect(moved(`stick_${side}_talk`, `stick_${side}_pitch`, 0, 1).x, side).toBeLessThan(-0.005) // back for nose up
      expect(moved(`stick_${side}_talk`, `stick_${side}_roll`, 0, 1).z, side).toBeGreaterThan(0.005) // right
    }
    expect(moved('power_goaround', 'power', 0, 1).x).toBeGreaterThan(0.04) // forward opens it: read at the button on its head, since the flight moves the lever and it has no ring
    expect(moved('mixture', 'mixture', 0, 1).x).toBeGreaterThan(0.04) // and enriches
    expect(moved('pedal_left', 'pedal_left', 0, 1).x).toBeGreaterThan(0.03)
    expect(moved('parachute_handle', 'parachute_handle', 0, 1).y).toBeLessThan(-0.1) // pulled down
    expect(moved('parachute_cover_inside', 'parachute_cover_inside', 0, 1).y).toBeLessThan(-0.03) // swings down open
    expect(moved('selector_cover', 'selector_cover', 0, 1).y).toBeGreaterThan(0.03) // lifts
    expect(moved('flap', 'flap', 0, 2).y).toBeLessThan(-0.003) // down for more
  })

  it('turns each knob without stops a detent a notch of the wheel, over its push too, and goes on round', () => {
    // the engine's own function, its wires each a note of what they were told
    const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const text = /\nfunction pit_new_wheel\(f,r,n\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    const endless = Object.keys(points.joints).filter((name) => points.joints[name].endless)
    const told: [string, number][] = []
    const wires = Object.fromEntries(Object.keys(points.joints).map((name) => [name, endless.includes(name) ? { act: (way: number) => told.push([name, way]) } : { press: () => told.push([name, 0]) }]))
    const turned = new Function('pit_shaft', 'pit_roll', 'pit_turn', 'pit_work', 'pit_new_spring', 'pit_wiring', `${text} return pit_new_wheel`)(shaft, wheel, turn, press, () => release(f), () => wires) as (f: Fitted, r: Ring, n: number) => boolean
    const ring = (name: string): Ring => ({ name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() }) as Ring
    const pushes: Record<string, string> = {
      altitude_push: 'altitude', barometer_push: 'barometer', checklist_push: 'checklist', heading_push: 'heading',
      controller_left_push: 'controller_left_inner', controller_left_lower_push: 'controller_left_lower',
      controller_right_push: 'controller_right_inner', controller_right_lower_push: 'controller_right_lower',
    }
    expect(endless).toHaveLength(11)
    expect(Object.keys(points.joints).filter((name) => points.joints[name].momentary && shaft(points, name) !== name).sort()).toEqual(Object.keys(pushes).sort())
    for (const [over, knob] of [...endless.map((name) => [name, name]), ...Object.entries(pushes)]) {
      const drive = points.joints[knob].drive!, before = f.values[drive] ?? 0
      told.length = 0
      expect(turned(f, ring(over), 1), over).toBe(true)
      expect(told, over).toEqual([[knob, 1]])
      expect(f.values[drive], over).toBeCloseTo((before + DETENT) % 1, 9)
      for (let k = 1; k < 24; k++) turned(f, ring(over), 1)
      expect(Math.cos(2 * Math.PI * (f.values[drive] - before)), over).toBeCloseTo(1, 9) // a whole turn, and no stop in it
      for (let k = 0; k < 3; k++) turned(f, ring(over), -1)
      expect(told.slice(-3), over).toEqual(Array(3).fill([knob, -1]))
      expect(f.values[drive], over).toBeGreaterThanOrEqual(0)
    }
    expect(turned(f, ring('stick_left_disconnect'), 1)).toBe(false) // a button of its own leaves the wheel to the view
  })

  it('flies every step of a frame on the hands read for it, never on what the autopilot left there', () => {
    const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const text = /\nlet hands_own=null;\nfunction hands_taken[\s\S]*?\nfunction station_hands\(dt\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    expect(source).toContain('{ read_input(dt); hands_own=null; }')
    const input = { pitch: 0, roll: 0, yaw: 0, trim: 0, lean: 0 }, asked: number[][] = []
    const station = {
      trim: (pitch: number, roll: number) => { asked.push([pitch, roll]); return { pitch: -0.4, roll: 0.2 } }, // the autopilot running the trim itself
      hands: () => ({ pitch: 0.1, roll: -0.1, yaw: 0.2, whole: false, lever: null, flap: null, brake: null }),
    }
    const game = new Function('input', 'pit_station', 'THREE', `const ownship={}, flight_now=null, station_fill=()=>{}; let station_work=null, flap_select=0; ${text} return { step:station_hands, read:(v)=>{ Object.assign(input,v); hands_own=null; } }`)(input, station, THREE) as { step: (dt: number) => void; read: (v: Partial<typeof input>) => void }
    for (const [trim, lean] of [[0, 0], [1, -1], [0, 0]]) {
      asked.length = 0
      game.read({ pitch: 0.3, roll: 0.2, yaw: 0.1, trim, lean })
      for (let k = 0; k < 4; k++) game.step(1 / 60) // fifteen frames a second
      expect(asked).toEqual(Array(4).fill([trim, lean]))
      expect(input.pitch).toBeCloseTo(0.4, 9)
      expect(input.roll).toBeCloseTo(0.1, 9)
      expect(input.yaw).toBeCloseTo(0.3, 9)
      expect([input.trim, input.lean]).toEqual([-0.4, 0.2])
    }
  })

  it('opens with every control where a parked aircraft has it', () => {
    for (const [name, c] of Object.entries(points.joints)) {
      const rest = c.rest ?? 0, keys = c.keys!
      expect(rest, name).toBeGreaterThanOrEqual(keys[0][0])
      expect(rest, name).toBeLessThanOrEqual(keys[keys.length - 1][0])
    }
  })
})
