// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

import { PISTONS } from './cirrus-systems'
import { SIZE, STATE } from './flight'
import { centroid } from './model'
import { rest } from './lift'
import { ROWS } from './rows'
import { advance, clean, CONTACTS, ENGINES, rows, running, SHEDS, sound, value } from './sr22'
import { setup } from './stores'

const still = { surfaces: null, toe: 0, pressure: 0, bays: null, launchers: null, gun: 0, receptacle: 0 } as unknown as Parameters<typeof value>[1]
const at = (name: string) => fileURLToPath(new URL(`../assets/${name}`, import.meta.url))
interface Core { init: (given: string) => string; set: (state: Uint8Array) => string | undefined; frame: (input: Uint8Array, output: Uint8Array) => string }
interface Go { importObject: WebAssembly.Imports; run: (instance: WebAssembly.Instance) => Promise<void> }
async function core(): Promise<Core> {
  const held = globalThis as unknown as { Go: new () => Go; air_flight?: Core }
  if (!held.air_flight) {
    createRequire(import.meta.url)(at('wasm_exec.js'))
    const go = new held.Go(), { instance } = await WebAssembly.instantiate(readFileSync(at('flight.wasm')), go.importObject)
    void go.run(instance)
    while (!held.air_flight) await new Promise((next) => setTimeout(next, 5))
  }
  return held.air_flight
}

const own = ['wheel.nose', 'wheel.left', 'wheel.right', 'oleo.nose', 'oleo.left', 'oleo.right'] // read as any aircraft's

// rolling is the core's state on the ground at a speed ahead, m/s, heading
// anywhere, and a rate of turn, rad/s, positive to port.
function rolling(speed: number, turn: number, heading = 0): Float64Array {
  const words = new Float64Array(SIZE)
  words[STATE.wow] = 1
  words[STATE.attitude] = Math.cos(heading / 2)
  words[STATE.attitude + 2] = Math.sin(heading / 2)
  words[STATE.velocity] = speed * Math.cos(heading)
  words[STATE.velocity + 2] = -speed * Math.sin(heading)
  words[STATE.omega + 1] = turn
  return words
}

describe('the SR22 as the game draws it', () => {
  it('keeps its shine in its distant models, and leaves the others theirs', () => {
    const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    const paint = /\nfunction far_paint\([^\n]*/.exec(engine)?.[0] ?? ''
    const loads = /\nasync function init_far_model[\s\S]*?\bconst body=([^,\n]+),/.exec(engine)?.[1] ?? ''
    const occlude = /\nfunction ship_occlude\([\s\S]*?\n\treturn material; \}/.exec(engine)?.[0] ?? ''
    const laid = (spec: object) => new Function('THREE', 'spec', `const occlude_receivers = new WeakSet();${paint}${occlude}\n return ${loads}`)(THREE, spec) as THREE.MeshStandardMaterial
    for (const row of Object.values(rows)) expect(laid(row)).toMatchObject({ vertexColors: true, roughness: 0.27, metalness: 0 })
    expect(laid({})).toMatchObject({ vertexColors: true, roughness: 0.7, metalness: 0.1 })
    // the sky's light dimmed by the share of it their colours carry (tools/sr22/far.py)
    const shader = { fragmentShader: THREE.ShaderLib.physical.fragmentShader } as THREE.WebGLProgramParametersWithUniforms
    laid({}).onBeforeCompile(shader, null as never)
    expect(shader.fragmentShader).toContain('reflectedLight.indirectDiffuse*=vColor.a;')
  })

  it('reads its paint inside the part of a pixel each face covers', () => {
    const material = new THREE.MeshStandardMaterial(), plain = material.customProgramCacheKey()
    let before = 0
    material.onBeforeCompile = () => void before++
    centroid(material)
    const { vertexShader, fragmentShader } = THREE.ShaderLib.physical
    const shader = { vertexShader, fragmentShader } as THREE.WebGLProgramParametersWithUniforms
    material.onBeforeCompile(shader, null as never)
    expect(before).toBe(1)
    expect(material.customProgramCacheKey()).not.toBe(plain)
    for (const [text, chunk] of [[shader.vertexShader, 'uv_pars_vertex'], [shader.fragmentShader, 'uv_pars_fragment']] as const) {
      expect(text).not.toContain(`#include <${chunk}>`)
      // every picture's place, in both stages alike: a pair that differs does not link
      expect(text.match(/^\s*centroid varying vec2 v\w*Uv;/gm)?.length).toBe(THREE.ShaderChunk[chunk].match(/^\s*varying vec2 v\w*Uv;/gm)?.length)
      expect(text).not.toMatch(/^\s*varying vec2 v\w*Uv;/m)
    }
    for (const row of Object.values(rows)) expect(row.centroid).toBe(true)
    const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    expect(engine).toMatch(/proto\.add\(skins_copy\(stocked\.scene\)\);[^\n]*\n\tif\(spec\.centroid\)\{[^\n]*o\.material\.map\) painted\.add\(o\.material\); \}\); painted\.forEach\(model_centroid\); \}/)
  })

  it('moves its tail as one, its rudder without toe, and no flap or aileron nobody moved', () => {
    const surfaces = { stabL: 0.1, stabR: 0.2, rudder: 0.3, aileronL: -0.1, aileronR: 0.1, trailingL: 0.4, trailingR: 0.4 }
    const jet = { ...still, surfaces, toe: 0.2 }
    expect(value('elevator', jet)).toBeCloseTo(0.15, 9)
    expect(['rudder', 'aileron.left', 'aileron.right', 'trailing.left', 'trailing.right'].map((drive) => value(drive, jet))).toEqual([0.3, -0.1, 0.1, 0.4, 0.4])
    expect(['elevator', 'rudder', 'aileron.left', 'trailing.right', 'propeller.speed', 'parachute'].map((drive) => value(drive, still))).toEqual([0, 0, 0, 0, 0, 0])
    for (const drive of own) expect(value(drive, jet), drive).toBeUndefined()
  })

  it('turns the propeller at the core’s speed, its pitch over the fine stop', () => {
    const words = new Float64Array(SIZE)
    words[STATE.engine] = 0.5
    words[STATE.rundown] = ENGINES.sr22.low + 0.1
    const moving = advance('sr22', undefined, words, 0.001)
    expect(moving.speed).toBeCloseTo((1350 * Math.PI) / 30, 6)
    expect(moving.angle).toBeCloseTo(moving.speed * 0.001, 9)
    expect(moving.pitch).toBeCloseTo(0.1, 9)
    for (let i = 0; i < 100; i++) advance('sr22', moving, words, 0.016)
    const drawn = value('propeller', { ...still, moving })!
    expect(Math.abs(drawn)).toBeLessThanOrEqual(Math.PI)
    expect(Math.cos(drawn)).toBeCloseTo(Math.cos(moving.speed * 1.601), 6)
    expect(advance('sr22t', undefined, null, 0.016).speed).toBeGreaterThan(200) // one flown elsewhere cruises
  })

  it('is heard as its engine runs, and silent of exhaust out of fuel or shot dead', () => {
    const words = new Float64Array(SIZE)
    words[STATE.engine] = 0.9
    words[STATE.engine + 1] = 0.8
    words[STATE.fuel] = 100
    expect(sound('sr22', words)).toEqual({ speed: 0.9 * ENGINES.sr22.speed, power: expect.closeTo(0.72, 9), blades: 3 })
    expect(sound('sr22t', words).power).toBeLessThan(0.72) // its full pressure is over the sea's
    words[STATE.engine_harm] = 1
    expect(sound('sr22', words).power).toBe(0)
    words[STATE.engine_harm] = 0
    words[STATE.fuel] = 0
    expect(sound('sr22', words)).toMatchObject({ power: 0, blades: 3 })
    expect(sound('sr22t', null)).toMatchObject({ blades: 4, power: 0.7 })
  })

  it('has its engine as the flight core does', () => {
    const go = readFileSync('../../../world/games/air/aircraft/sr22/piston.go', 'utf8'), [natural, boosted] = go.split('var boosted = ')
    const of = (text: string, name: string) => Number(new RegExp(`\\b${name}: *([\\d.]+),`).exec(text)?.[1])
    const turned = (list: string) => boosted.split('\n').map((line) => /^\te\.([\w., ]+?) = (.*?)(?: \/\/.*)?$/.exec(line)).find((m) => m?.[1].split(/, (?:e\.)?/).includes(list))
    const own = (name: string) => { const m = turned(name)!; return m[2].split(', ')[m[1].split(/, (?:e\.)?/).indexOf(name)] }
    for (const [name, key] of [['Pressure', 'pressure'], ['Back', 'back'], ['Heat', 'heat'], ['Friction', 'friction'], ['Dead', 'dead'], ['Rich', 'rich']] as const) {
      expect(PISTONS.sr22[key], `sr22 ${name}`).toBe(of(natural, name))
      expect(PISTONS.sr22t[key], `sr22t ${name}`).toBe(Number(own(name)))
    }
  })

  // Put on the runway as the engine puts it, by its own lines, and flown on the game's own core.
  it.runIf(existsSync(at('flight.wasm'))).each(['sr22', 'sr22t'])('has the %s idling from the moment it stands on the runway, and stopped when cold and dark', async (kind) => {
    const push = /\n\t(\{ const spool=cold_start[^\n]*\n[^\n]*\n)[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*rotor_running[^\n]*(\n\tif\(ownship\.speed<1\) piston_running[^\n]*)/.exec(readFileSync('src/game/engine.ts', 'utf8'))
    expect(push).toBeTruthy()
    const compose = new Function('STATE', 'IDLE', 'cold_start', 'ownship', 'airframe', 'engine_rest', 'piston_running', 'b', push![1] + push![2])
    const c = await core(), words = new Float64Array(SIZE), input = new Float64Array(17), out = new Float64Array(SIZE + 16)
    const turning = (cold: boolean) => {
      const shore = [[-4000, -2000], [4000, -2000], [4000, 2000], [-4000, 2000]].map(([x, z]) => ({ x, z }))
      expect(c.init(JSON.stringify({ aircraft: kind, environment: { seed: 1 }, world: { sea: -100, fields: [{ strips: [{ a: { x: -3000 }, b: { x: 3000 }, width: 46 }], coast: shore }] } }))).toBe('')
      words.fill(0)
      words[STATE.position + 1] = 1.6
      words[STATE.attitude] = words[STATE.extension] = 1
      words[STATE.fuel] = 200
      words[STATE.ship] = words[STATE.catapult] = words[STATE.wire] = -1
      compose(STATE, 0.06, cold, { aircraft: kind, speed: 0, throttle: 0 }, () => ({ engines: 1 }), rest, running, words)
      c.set(new Uint8Array(words.buffer))
      const seen: number[] = []
      for (let pass = 1; pass <= 150; pass++) {
        input[6] = pass
        input[7] = 8
        expect(c.frame(new Uint8Array(input.buffer), new Uint8Array(out.buffer))).toBe('')
        seen.push((out[STATE.engine] * ENGINES[kind].speed * 30) / Math.PI)
      }
      return seen
    }
    const idle = turning(false)
    expect(Math.min(...idle)).toBeGreaterThan(600) // the manuals' check: 600 to 750 rpm
    expect(Math.max(...idle)).toBeLessThan(750)
    expect(Math.max(...turning(true))).toBeLessThan(5)
    expect(running('fa18c', words, STATE)).toBe(false)
  })

  it('lets the nosewheel trail through a turn either way, on any heading, and straightens it in the air', () => {
    for (const heading of [0, 1, -2.5]) {
      expect(advance('sr22', undefined, rolling(5, -0.5, heading), 0.016).castor, 'to starboard').toBeCloseTo(Math.atan2(1.03, 5), 6)
      expect(advance('sr22', undefined, rolling(5, 0.5, heading), 0.016).castor, 'to port').toBeCloseTo(-Math.atan2(1.03, 5), 6)
      expect(advance('sr22', undefined, rolling(-2, -0.5, heading), 0.016).castor, 'pushed back').toBeCloseTo(-Math.atan2(1.03, 2), 6)
    }
    const turned = advance('sr22', undefined, rolling(5, -0.5), 0.016)
    const held = turned.castor
    expect(advance('sr22', turned, rolling(0, 0), 0.016).castor).toBe(held)
    const flying = rolling(50, -0.5)
    flying[STATE.wow] = 0
    expect(advance('sr22', turned, flying, 0.016).castor).toBe(0)
  })

  it('stands in the viewer with its blades and not their disc', () => {
    const scene = new THREE.Group()
    for (const name of ['propeller_blades', 'propeller_disc']) scene.add(Object.assign(new THREE.Object3D(), { name }))
    const aircraft = clean(scene)
    expect(['propeller_blades', 'propeller_disc'].map((name) => aircraft.getObjectByName(name)!.visible)).toEqual([true, false])
    expect(scene.children.every((child) => child.visible)).toBe(true)
  })

  it('keeps its gear down wherever the gear control last stood', () => {
    const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    const down = new Function(`${/^function handle_down\(st\)\{.*$/m.exec(engine)![0]}\nreturn handle_down`)() as (st: unknown) => boolean
    const flown = (gearTarget: number, fixed?: boolean) => down({ gearTarget, group: { userData: { exterior: { fixed } } } })
    expect([flown(1, true), flown(0, true), flown(1), flown(0), down({ gearTarget: 1 })]).toEqual([true, true, false, true, false])
    for (const row of Object.values(rows)) expect(row.fixed).toBe(true)
  })

  // each built model's own files, where this tree has them
  describe.skipIf(!Object.keys(rows).length)('from its built files', () => {
    it.each(Object.keys(rows))('%s is in the table the setup page pictures and the menu downloads, carrying nothing, seen from its own angle', (kind) => {
      expect(ROWS[kind]?.exterior.url).toBe(rows[kind].exterior.url)
      const { joints, preview } = rows[kind].exterior.points as unknown as { joints: Record<string, { drive: string; keys: number[][] }>; preview?: { azimuth: number; elevation: number } }
      expect(setup(kind).presets.fox3).toEqual({}) // no station's hardpoint is looked for
      expect(preview).toEqual({ azimuth: expect.any(Number), elevation: expect.any(Number) })
      expect(['propeller_blades', 'propeller_disc'].map((name) => [joints[name].drive, joints[name].keys[0]])).toEqual([['propeller.speed', [0, 1]], ['propeller.speed', [0, 0]]]) // stopped, its blades alone
    })
    it.each(Object.entries(rows))('%s has every part, lamp and leg the game asks for, and no drive the game does not know', (kind, row) => {
      const { joints, points } = row.exterior.points as unknown as {
        joints: Record<string, { drive: string }>
        points: { gear: Record<string, { axle: number[]; radius: number; full: number }>; lights: Record<string, { node?: string }>; ground: number }
      }
      const path = [kind, `${kind}-new`].map((name) => fileURLToPath(new URL(`../assets/${name}.glb`, import.meta.url))).find((file) => existsSync(file))!
      expect(path).toBeTruthy()
      const file = readFileSync(path)
      const names = (JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString('utf8')) as { nodes: { name: string }[] }).nodes.map((node) => node.name)
      for (const name of [...Object.keys(joints), ...Object.values(SHEDS), 'registration']) expect(names, name).toContain(name)
      for (const { drive } of Object.values(joints)) if (!own.includes(drive)) expect(value(drive, still), drive).toBeTypeOf('number')
      for (const name of [...row.lights.position, ...row.lights.strobe, ...row.lights.landing]) expect(points.lights, name).toHaveProperty(name)
      for (const [name, light] of Object.entries(points.lights)) if (light.node) expect(Object.values(SHEDS), name).toContain(light.node)
      for (const [leg, contact] of Object.entries(CONTACTS)) {
        const drawn = points.gear[leg]
        expect(drawn.axle[0], leg).toBeCloseTo(contact.attach[0], 3)
        expect(drawn.radius, leg).toBeCloseTo(contact.radius, 4)
        expect(drawn.full, leg).toBeCloseTo(contact.travel, 4)
        expect(Math.abs(drawn.axle[1] - drawn.radius - contact.attach[1]), leg).toBeLessThan(0.02) // the tyre's foot, its leg unloaded, is where the core's leg first meets the ground
      }
      expect(Math.abs(row.stance + points.ground)).toBeLessThan(0.02)
    })
  })
})
