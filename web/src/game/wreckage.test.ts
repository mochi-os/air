// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Fires } from './fire'
import { broken, PIECES, SHARDS, shaped, taken, Wreckage, type Cut, type Shape } from './wreckage'

const seeded = (seed: number) => () => (seed = (seed * 16807) % 2147483647) / 2147483647
const still = { x: 0, y: 0, z: 0 }

// A jet of boxes, finely divided: a body along x, wings along z, a fin and tailplanes.
function jet(): Shape {
  const box = (x: number, y: number, z: number, long: number, tall: number, wide: number) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(long, tall, wide, 24, 4, 24), new THREE.MeshStandardMaterial({ color: 0x808890 }))
    mesh.position.set(x, y, z)
    mesh.updateMatrixWorld(true)
    return mesh
  }
  return shaped([box(1.5, 0, 0, 17, 1.6, 1.8), box(0, 0, 0, 4, 0.2, 12), box(-5, 0, 0, 2, 0.15, 7), box(-4, 1.8, 0, 3, 2.4, 0.2)], new THREE.Matrix4())!
}
const kept = (cuts: Cut[], x: number, y: number, z: number) => cuts.every((c) => c[0] * x + c[1] * y + c[2] * z + c[3] > 0)
const pose = (y = 1000, velocity = still) => ({ position: new THREE.Vector3(0, y, 0), quaternion: new THREE.Quaternion(), velocity })
const sea = () => ({ level: 0, water: true }), land = () => ({ level: 0, water: false })
const wreckage = (seed = 5) => {
  const scene = new THREE.Scene(), fires = new Fires(4000, seeded(seed + 1))
  return { scene, fires, wreck: new Wreckage(scene, fires, seeded(seed)) }
}

describe('how an aircraft breaks', () => {
  const shape = jet()
  it('leaves each place of it in one piece, or on its way between two, and none with more breaks than are drawn', () => {
    for (let seed = 1; seed < 40; seed++) {
      const parts = broken(shape.low, shape.high, seeded(seed))
      expect(Math.max(...parts.map((p) => p.cuts.length))).toBeLessThanOrEqual(6)
      for (const [x, y, z] of [[9, 0, 0], [1, 0, 0], [-6.5, 0, 0.3], [0, 0, 5.5], [0, 0, -5.5], [0, 0, 2.6], [-4.5, 2.8, 0.05]]) {
        const count = parts.filter((p) => kept(p.cuts, x, y, z)).length
        expect(count, `seed ${seed} at ${x},${y},${z}`).toBeGreaterThanOrEqual(1)
        expect(count, `seed ${seed} at ${x},${y},${z}`).toBeLessThanOrEqual(2)
      }
    }
  })
  it('gives back no wing it had lost already', () => {
    for (let seed = 1; seed < 20; seed++) {
      const parts = broken(shape.low, shape.high, seeded(seed), { left: true })
      expect(parts.some((p) => kept(p.cuts, 0, 0, -5.5))).toBe(false)
      expect(parts.some((p) => kept(p.cuts, 0, 0, 5.5))).toBe(true)
    }
  })
  it('takes no wings off what has none', () => {
    const parts = broken(new THREE.Vector3(-6, -1, -1.2), new THREE.Vector3(5, 2, 1.2), seeded(3))
    expect(parts.some((p) => p.role === 'wing' || p.role === 'tip')).toBe(false)
  })
  it('shares its skin out among the pieces', () => {
    const whole = taken(shape, []).area, shared = broken(shape.low, shape.high, seeded(7)).reduce((sum, p) => sum + taken(shape, p.cuts).area, 0)
    expect(shared / whole).toBeGreaterThan(0.85)
    expect(shared / whole).toBeLessThan(1.15)
  })
})

describe('what is left of it', () => {
  it('goes on the way it flew, its body falling faster than its wings', () => {
    const { wreck } = wreckage()
    wreck.aircraft(jet(), pose(6000, { x: 200, y: 0, z: 0 }), { engines: [{ at: new THREE.Vector3(-4, 0, 0), long: 4, wide: 1 }] })
    for (let t = 0; t < 12; t += 0.05) wreck.step(0.05, still, sea)
    const height = (role: string) => { const of = wreck.pieces.filter((p) => p.role === role); return of.reduce((sum, p) => sum + p.root.position.y, 0) / of.length }
    expect(height('engine')).toBeLessThan(height('wing') - 80)
    expect(height('middle')).toBeLessThan(height('wing') - 40)
    for (const p of wreck.pieces) expect(p.root.position.x).toBeGreaterThan(200)
  })
  it('falls the same however long the steps are', () => {
    const fallen = (step: number) => {
      const { wreck } = wreckage()
      wreck.aircraft(jet(), pose(6000, { x: 200, y: 0, z: 0 }))
      for (let t = 0; t < 10 - 1e-6; t += step) wreck.step(step, still, sea)
      return ['middle', 'wing'].map((role) => wreck.pieces.find((p) => p.role === role)!.root.position.y)
    }
    const slow = fallen(0.4), quick = fallen(1 / 60) // a frame held up is flown in shorter steps
    slow.forEach((y, k) => expect(Math.abs(y - quick[k])).toBeLessThan(4))
  })
  it('is lost in the sea with a splash, and off a ship\'s deck', () => {
    for (const under of [sea, () => ({ level: 0, water: false, deck: true })]) {
      const { scene, wreck, fires } = wreckage(), bare = scene.children.length
      wreck.aircraft(jet(), pose(40))
      for (let t = 0; t < 20; t += 0.05) { wreck.step(0.05, still, under); fires.step(0.05, still, () => 0) }
      expect(wreck.pieces.length).toBe(0)
      expect(scene.children.length).toBe(bare)
    }
  })
  it('lies where it fell on land for some minutes, and then goes', () => {
    const { wreck } = wreckage()
    wreck.aircraft(jet(), pose(40))
    for (let t = 0; t < 30; t += 0.05) wreck.step(0.05, still, land)
    expect(wreck.pieces.length).toBeGreaterThan(5)
    const at = wreck.pieces.map((p) => p.root.position.clone())
    for (const p of wreck.pieces) { expect(p.lies).toBe(true); expect(p.root.position.y).toBeLessThan(3) }
    for (let t = 0; t < 60; t += 0.5) wreck.step(0.5, still, land)
    wreck.pieces.forEach((p, i) => expect(p.root.position.distanceTo(at[i])).toBe(0))
    for (let t = 0; t < 240; t += 0.5) wreck.step(0.5, still, land)
    expect(wreck.pieces.length).toBe(0)
  })
  it('stays within its room, the oldest pieces making way', () => {
    const { wreck } = wreckage(), shape = jet()
    for (let k = 0; k < 12; k++) wreck.aircraft(shape, pose())
    expect(wreck.pieces.length).toBeLessThanOrEqual(PIECES)
    expect(wreck.shards.length).toBeLessThanOrEqual(SHARDS)
  })
  it('leaves nothing behind once cleared, and the model it was cut from whole', () => {
    const { scene, wreck } = wreckage(), bare = scene.children.length, shape = jet()
    wreck.aircraft(shape, pose())
    wreck.round(shape, pose(), true)
    wreck.clear()
    expect(scene.children.length).toBe(bare)
    expect(shape.geometry.attributes.position.count).toBeGreaterThan(100)
  })
  it('turns its ways with the engine\'s frame, whose move the scene gives its pieces', () => {
    const { wreck } = wreckage()
    wreck.aircraft(jet(), pose(1000, { x: 100, y: 0, z: 0 }))
    const piece = wreck.pieces[0], shard = wreck.shards[0], was = { x: piece.vx, z: piece.vz, at: piece.root.position.x, shard: shard.x }
    wreck.carry((p) => { p.x += 50 }, (p) => { const x = p.x; p.x = -p.z; p.z = x })
    expect(piece.vx).toBeCloseTo(-was.z); expect(piece.vz).toBeCloseTo(was.x)
    expect(piece.root.position.x).toBe(was.at)
    expect(shard.x).toBeCloseTo(was.shard + 50)
  })
})

describe('a missile', () => {
  it('loses its warhead\'s length, and leaves its nose and its motor', () => {
    const { wreck } = wreckage()
    wreck.round(jet(), pose(1000, { x: 600, y: 0, z: 0 }), true)
    const roles = wreck.pieces.map((p) => p.role)
    expect(roles.filter((r) => r === 'seeker').length).toBe(1)
    expect(roles.filter((r) => r === 'motor').length).toBeGreaterThanOrEqual(1)
    expect(wreck.pieces.find((p) => p.role === 'motor')!.burn).toBeGreaterThan(0)
  })
})
