// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import type { Parachute } from './airframes'
import { apex, aside, drift, type Fixing, hang, type Layout, rigged, ripped, row, slung, stage, stand, struck } from './deployment'

const layout: Layout = {
  stages: [[2, 'stretched'], [4.3, 'reefed'], [5.7, 'opening'], [7.05, 'half'], [8, 'full']],
  ground: 'ground', riser: 5.8, lines: 17.8, radius: 6.3, height: 23, lanyard: 2.7, bag: 0.9, drawn: 28,
}

// a canopy with the model's shapes, and its rocket and bag
function model() {
  const cloth = new THREE.Mesh(new THREE.BufferGeometry())
  cloth.name = 'parachute_canopy'
  cloth.morphTargetDictionary = { stretched: 0, reefed: 1, opening: 2, half: 3, ground: 4 }
  cloth.morphTargetInfluences = [0, 0, 0, 0, 0]
  const loose = ['parachute_rocket', 'parachute_bag', 'parachute_strap_aft'].map((name) => Object.assign(new THREE.Object3D(), { name }))
  return new THREE.Group().add(cloth, ...loose)
}
const weights = (root: THREE.Object3D) => (root.getObjectByName('parachute_canopy') as THREE.Mesh).morphTargetInfluences

describe('a parachute as it fills', () => {
  it('goes from each stage to the next, and stays full', () => {
    expect(stage(layout, 0)).toEqual({ stretched: 1 })
    expect(stage(layout, 2)).toEqual({ stretched: 1, reefed: 0 })
    expect(stage(layout, 5).reefed).toBeCloseTo(0.5, 6)
    expect(stage(layout, 5).opening).toBeCloseTo(0.5, 6)
    expect(stage(layout, 8)).toEqual({ full: 1 })
    expect(stage(layout, 600)).toEqual({ full: 1 })
    for (let t = 0; t < 10; t += 0.1) expect(Object.values(stage(layout, t)).reduce((a, b) => a + b, 0)).toBeCloseTo(1, 9)
  })

  it('takes the shapes it is told and drops the rest', () => {
    const one = model()
    stand(one, { reefed: 0.25, opening: 0.75 })
    expect(weights(one)).toEqual([0, 0.25, 0.75, 0, 0])
    stand(one, { full: 1 })
    expect(weights(one)).toEqual([0, 0, 0, 0, 0])
  })

  it('stands in a row for the viewer, the rocket and bag with the one drawn out alone', () => {
    const stock = model(), shown = row(stock, layout)
    expect(shown.children.map(weights)).toEqual([[1, 0, 0, 0, 0], [0, 1, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 1, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 1]])
    expect(shown.children.map((one) => one.getObjectByName('parachute_rocket')?.visible)).toEqual([true, false, false, false, false, false])
    expect(new Set(shown.children.map((one) => one.position.x)).size).toBe(6)
    expect(weights(stock)).toEqual([0, 0, 0, 0, 0]) // the library's own is left as it was
  })
})

// the SR22's figures (world/games/air/aircraft/sr22, tools/sr22), rounded
const held: Parachute = { full: 8, sink: 10, short: [-1.4, 0.8, 0], long: [-0.8, 2.9, 0], cut: 8, drop: 1 }
const fixing: Fixing = {
  rocket: [-2.4, 0.8, 0],
  straps: { left: [1, 0.4, -0.6], right: [1, 0.4, 0.6], aft: [-2, 0.55, 0] },
  lip: [-2.2, 0.84, 0],
  channel: [[1, 0.4, 0.6], [0.1, 0.1, 0.63], [-0.9, 0.3, 0.61], [-1.8, 0.65, 0.43], [-2.4, 0.72, 0.18]].map(([x, y, z]) => ({ at: [x, y, z], out: [0, 0, 1] })),
}

// a whole one, hung on an aircraft
function whole() {
  const one = model()
  one.getObjectByName('parachute_strap_aft')!.removeFromParent()
  for (const name of ['parachute_riser', 'parachute_strap_left', 'parachute_strap_right', 'parachute_strap_aft']) one.add(Object.assign(new THREE.Mesh(new THREE.BufferGeometry()), { name }))
  return rigged(one, fixing)
}
const up = new THREE.Vector3(0, 1, 0)
const ends = (root: THREE.Object3D, side: string) => {
  const pieces = root.getObjectByName(`parachute_strap_${side}`) as THREE.InstancedMesh, at = new THREE.Matrix4()
  return Array.from({ length: pieces.count }, (_, i) => {
    pieces.getMatrixAt(i, at)
    return [new THREE.Vector3(0, 0, 0).applyMatrix4(at), new THREE.Vector3(0, 1, 0).applyMatrix4(at)]
  })
}
const near = (a: THREE.Vector3, b: THREE.Vector3 | readonly number[], slack: number, what: string) =>
  expect(a.distanceTo(b instanceof THREE.Vector3 ? b : new THREE.Vector3(...b)), what).toBeLessThan(slack)

describe('a parachute on its aircraft', () => {
  const trail = (seconds: number) => new THREE.Vector3(-1, 0.1, 0).lerp(up, Math.min(Math.max((seconds - 5) / 5, 0), 1)).normalize()

  it('stays out of sight until it is pulled', () => {
    const root = whole()
    expect(root.visible).toBe(false)
    hang(root, layout, held, fixing, 0, 0, up)
    expect(root.visible).toBe(false)
    hang(root, layout, held, fixing, 0.1, 0, up)
    expect(root.visible).toBe(true)
  })

  it('holds the aircraft by all three straps all the way down, each unbroken from its fixing to where they meet', () => {
    const root = whole()
    for (let seconds = 0.1; seconds < 14; seconds += 0.1) {
      hang(root, layout, held, fixing, seconds, 0, trail(seconds))
      const meet = root.getObjectByName('parachute_riser')!.position
      for (const [side, foot] of Object.entries(fixing.straps)) {
        const strap = root.getObjectByName(`parachute_strap_${side}`)!
        expect(strap.visible, `${side} at ${seconds}`).toBe(side === 'aft' || seconds >= 2)
        if (!strap.visible) continue
        const pieces = ends(root, side)
        near(pieces[0][0], foot, 0.011, `${side} foot at ${seconds}`)
        near(pieces[pieces.length - 1][1], meet, 1e-6, `${side} top at ${seconds}`)
        for (let i = 1; i < pieces.length; i++) near(pieces[i][0], pieces[i - 1][1], 1e-6, `${side} joint ${i} at ${seconds}`)
      }
    }
  })

  it('leads the forward straps round the cabin while the rear one is short, and straight once it has let out', () => {
    const root = whole()
    hang(root, layout, held, fixing, 6, 0, trail(6))
    ends(root, 'right').forEach(([from], i) => near(from, fixing.channel[i].at, 0.011, `along the skin ${i}`))
    ends(root, 'left').forEach(([from], i) => near(from, new THREE.Vector3(...fixing.channel[i].at).multiply(new THREE.Vector3(1, 1, -1)), 0.011, `and to port ${i}`))
    hang(root, layout, held, fixing, 12, 0, up)
    for (const side of ['left', 'right']) {
      const pieces = ends(root, side), line = pieces[pieces.length - 1][1].clone().sub(pieces[0][0]).normalize()
      for (const [from, to] of pieces) expect(to.clone().sub(from).normalize().dot(line)).toBeCloseTo(1, 6)
    }
    near(root.getObjectByName('parachute_riser')!.position, held.long, 1e-6, 'where the flight core has its pull')
  })

  it('brings the rear strap out through the opening, never the roof ahead of it', () => {
    const root = whole()
    for (const seconds of [1, 3, 6, 8.5, 12]) {
      hang(root, layout, held, fixing, seconds, 0, trail(seconds))
      const [[, bend]] = ends(root, 'aft')
      if (apex(held, fixing, seconds, 2, trail(seconds)).y > fixing.lip[1]) expect(bend.x, `at ${seconds}`).toBeLessThan(fixing.lip[0])
    }
  })

  it('lets the rocket go, and streams what has torn', () => {
    const root = whole(), seen = (name: string) => root.getObjectByName(name)!.visible
    hang(root, layout, held, fixing, 1.5, 0, up)
    expect([seen('parachute_rocket'), seen('parachute_bag'), seen('parachute_canopy')]).toEqual([true, true, true])
    hang(root, layout, held, fixing, 5, 0, up)
    expect([seen('parachute_rocket'), seen('parachute_bag')]).toEqual([false, false])
    hang(root, layout, held, fixing, 20, 0.75, up)
    expect(weights(root)).toEqual([0.75, 0, 0, 0, 0])
  })

  it('lies down beside the aircraft, off the wind and over neither the cabin nor the tail', () => {
    for (const wind of [new THREE.Vector3(1, 0, 0.1), new THREE.Vector3(-1, 0, -0.1), new THREE.Vector3(0, 0, 1)]) {
      const root = whole()
      hang(root, layout, held, fixing, 30, 0, wind.clone().normalize(), { seconds: 10, up, height: 0.95 })
      const canopy = root.getObjectByName('parachute_canopy')!
      expect(canopy.position.y).toBeCloseTo(-0.95, 6) // its lines meet on the ground
      expect(new THREE.Vector3(0, 0, 1).applyQuaternion(canopy.quaternion).y).toBeCloseTo(1, 6)
      const along = up.clone().applyQuaternion(canopy.quaternion)
      expect(Math.abs(along.y)).toBeLessThan(1e-6)
      expect(along.z * wind.z).toBeGreaterThan(0)
      expect(Math.abs(along.x)).toBeLessThan(0.36)
      expect(weights(root)).toEqual([0, 0, 0, 0, 1])
    }
  })

  it('follows the air and not the aircraft’s nose', () => {
    const level = new THREE.Quaternion(), down = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), -Math.PI / 2) // its nose to the ground
    near(drift(new THREE.Vector3(), 50, 0, 0, level, 0.01), [-1, 0, 0], 1e-6, 'flying')
    near(drift(new THREE.Vector3(), 0, -8, 0, level, 0.01), [0, 1, 0], 1e-6, 'coming down level')
    near(drift(new THREE.Vector3(), 0, -8, 0, down, 0.01), [-1, 0, 0], 1e-6, 'nose down')
    near(drift(new THREE.Vector3(), 0, 0, 0, down, 0.01), [-1, 0, 0], 1e-6, 'in still air')
    const eased = drift(new THREE.Vector3(-1, 0, 0), 0, -8, 0, level, 0.05)
    expect(eased.y).toBeGreaterThan(0)
    expect(eased.y).toBeLessThan(0.5)
    expect(eased.length()).toBeCloseTo(1, 6)
  })

  it('reads another’s as torn only when it is full and falling too fast', () => {
    expect([ripped(held, 5, 80), ripped(held, 60, 8.6), ripped(held, 60, 10)]).toEqual([0, 0, 0])
    expect(ripped(held, 60, 20)).toBeCloseTo(0.75, 6)
  })

  it('swings the chase camera aside only while it streams astern', () => {
    expect([aside(held, 0), aside(held, 13)]).toEqual([0, 0])
    expect(aside(held, 4)).toBeGreaterThan(1)
  })

  it('is read back from a recording', () => {
    expect([slung('12.5|0.25'), slung('3|0'), slung('0|0'), slung(undefined), slung('')]).toEqual([{ seconds: 12.5, torn: 0.25 }, { seconds: 3, torn: 0 }, null, null, null])
  })

  it('leaves nothing of its own behind', () => {
    const root = whole(), group = new THREE.Group().add(root)
    let freed = 0
    root.traverse((part) => (part as THREE.InstancedMesh).isInstancedMesh && (part as THREE.InstancedMesh).addEventListener('dispose', () => freed++))
    struck(root)
    struck(null)
    expect([group.children.length, freed]).toEqual([0, 3])
  })
})
