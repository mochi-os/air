// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'

import { drop, fall, follow, hang, heard, LIES, lie, shares, streamed, told, type Layout } from './drogue'
import { STATE } from './flight'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

const layout: Layout = { stages: [[0.7, 'drawn'], [0.95, 'mouth'], [1.25, 'half'], [1.6, 'full']], ground: 'ground', strap: 3.455, lines: 5.643, radius: 1.936, crown: 10.351, drawn: 11.751 }
const SHAPES = ['drawn', 'mouth', 'half', 'ground']
function model() {
  const root = new THREE.Group(), cloth = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial())
  cloth.name = 'parachute_cloth'
  cloth.morphTargetDictionary = Object.fromEntries(SHAPES.map((name, k) => [name, k]))
  cloth.morphTargetInfluences = SHAPES.map(() => 0)
  root.add(cloth)
  return root
}
const weights = (root: THREE.Object3D) => (root.getObjectByName('parachute_cloth') as THREE.Mesh).morphTargetInfluences!
// hem is the lowest point of the filled canopy's edge over the ground, its line made fast at a height
const hem = (way: THREE.Vector3, height: number) => height + way.y * (layout.strap + Math.sqrt(layout.lines ** 2 - layout.radius ** 2)) - layout.radius * Math.hypot(way.x, way.z)

describe('a braking parachute', () => {
  it('is read from the core where the third engine would be, and from a recording as it was written', () => {
    const state = new Float64Array(STATE.stage + 1)
    expect(streamed(state)).toEqual({ seconds: 0, gone: false })
    state[STATE.engine + 4] = 3.456
    expect(streamed(state)).toEqual({ seconds: 3.456, gone: false })
    state[STATE.engine + 5] = 1
    expect(heard(told(streamed(state)))).toEqual({ seconds: 3.46, gone: true })
    expect([heard(undefined), heard(''), heard('0|0')]).toEqual([null, null, null])
  })
  it('fills smoothly between a recording\'s samples, and goes where they do', () => {
    const at = (seconds: number, gone = false) => ({ seconds, gone })
    let one = follow(null, at(0.8), 0.02)
    expect(one).toEqual(at(0.8))
    for (let k = 0; k < 4; k++) one = follow(one, at(0.8), 0.02)
    expect(one!.seconds).toBeCloseTo(0.88)
    expect(follow(one, at(0.9), 0.01)).toEqual(at(0.9))
    expect(follow(one, at(20), 0.02)).toEqual(at(20)) // the replay moved on
    expect(follow(at(20), at(0.8), 0.02)).toEqual(at(0.8)) // and back
    expect(follow(one, at(4, true), 0.02)).toEqual(at(4, true))
    expect(follow(one, null, 0.02)).toBeNull()
  })
  it('stands in each shape at its time, and in shares of two between', () => {
    expect(shares(layout, 0.2)).toEqual({ drawn: 1 })
    expect(shares(layout, 1.1).mouth).toBeCloseTo(0.5)
    expect(shares(layout, 1.1).half).toBeCloseTo(0.5)
    expect(shares(layout, 60)).toEqual({ full: 1 })
  })
  it('is paid out astern from where it is made fast, its top up', () => {
    const root = model(), way = new THREE.Vector3(-1, 0, 0)
    hang(root, layout, [-5.68, -0.02, 0], 0, way)
    expect(root.visible).toBe(false)
    hang(root, layout, [-5.68, -0.02, 0], 0.2, way)
    expect(root.scale.y).toBeGreaterThan(0.3)
    expect(root.scale.y).toBeLessThan(0.7)
    expect(weights(root)).toEqual([1, 0, 0, 0])
    hang(root, layout, [-5.68, -0.02, 0], 5, way)
    root.updateMatrixWorld(true)
    const crown = root.localToWorld(new THREE.Vector3(0, layout.crown, 0)), top = root.localToWorld(new THREE.Vector3(1, 0, 0))
    expect(crown.toArray().map((v) => Math.round(v * 100) / 100)).toEqual([-16.03, -0.02, 0])
    expect(top.y - root.position.y).toBeCloseTo(1)
    expect(weights(root)).toEqual([0, 0, 0, 0])
  })
  it('trails the air, sinks as it slows, and never goes through the ground', () => {
    const settled = (speed: number, height: number, side = 0) => {
      const way = new THREE.Vector3()
      for (let k = 0; k < 300; k++) lie(way, layout, new THREE.Vector3(-speed, 0, side), height, 10, 1 / 60)
      return way
    }
    const fast = settled(70, 2.5)
    expect(fast.x).toBeCloseTo(-1, 2)
    expect(Math.abs(fast.y)).toBeLessThan(0.02)
    expect(settled(12, 200).y).toBeLessThan(-0.2) // high up, it hangs well below its line
    for (const speed of [70, 30, 12, 5]) for (const height of [2.5, 1.5, 0.8]) expect(hem(settled(speed, height), height), `${speed} m/s, ${height} m`).toBeGreaterThan(0)
    const crosswind = settled(40, 2.5, 8)
    expect(Math.atan2(crosswind.z, -crosswind.x)).toBeCloseTo(Math.atan2(8, 40), 2)
    expect(settled(12, 0.8).length()).toBeCloseTo(1)
  })
  it('falls to the runway behind the jet once it is let go, lies there, and is cleared away', () => {
    const jet = new THREE.Group(), root = model(), way = new THREE.Vector3(-1, 0, 0)
    jet.position.set(100, 12.4, 50)
    jet.add(root)
    hang(root, layout, [-5.68, -0.02, 0], 12, way)
    const one = drop(root, layout, 12, new THREE.Vector3(20, 0, 0))
    expect(one.root.position.x).toBeCloseTo(94.32)
    expect(one.root).not.toBe(root)
    const lowest = () => one.root.position.y + new THREE.Vector3(0, 1, 0).applyQuaternion(one.root.quaternion).y * 8.755 - layout.radius * (1 - THREE.MathUtils.smoothstep(one.since, 0, 1.4))
    let seen = true
    for (let k = 0; k < 60 * 5; k++) {
      seen = fall(one, { x: 0, y: 0, z: 0 }, () => 10, 1 / 60)
      expect(lowest(), `${one.since} s`).toBeGreaterThan(10 - 0.15)
    }
    expect(seen).toBe(true)
    expect(one.root.position.y).toBe(10)
    expect(one.root.position.x - 94.32).toBeGreaterThan(2)
    expect(one.root.position.x - 94.32).toBeLessThan(25)
    expect(weights(one.root)[SHAPES.indexOf('ground')]).toBe(1)
    expect(weights(root)).toEqual([0, 0, 0, 0]) // the jet's own is its next life's
    expect(fall(one, { x: 0, y: 0, z: 0 }, () => 10, LIES)).toBe(false)
  })
})
