// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { type Layout, row, stage, stand } from './deployment'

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
