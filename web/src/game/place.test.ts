// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { place } from './place'

// A ship's rig: a hull shown, a full model hidden with a part of its own that
// never moves in it, and a skinned mesh on a bone.
function scene() {
  const world = new THREE.Scene(), rig = new THREE.Group(), hull = new THREE.Mesh(), full = new THREE.Group(), mast = new THREE.Mesh(), lamp = new THREE.Mesh()
  mast.position.set(0, 5, 0)
  mast.matrixAutoUpdate = false // laid once, as a model's fixed parts are
  mast.updateMatrix()
  mast.matrixWorldNeedsUpdate = false
  lamp.position.set(0, 1, 0)
  full.visible = false
  world.add(rig); rig.add(hull, full); full.add(mast); mast.add(lamp)
  return { world, rig, hull, full, mast, lamp }
}
const at = (o: THREE.Object3D) => new THREE.Vector3().setFromMatrixPosition(o.matrixWorld).toArray()

describe('place', () => {
  it('places what is shown just as three does', () => {
    const [mine, theirs] = [scene(), scene()]
    for (const s of [mine, theirs]) {
      s.full.visible = true
      s.rig.position.set(100, 2, -40)
      s.rig.rotation.y = 0.7
      s.hull.position.set(3, 0, 1)
    }
    place(mine.world)
    theirs.world.updateMatrixWorld()
    for (const name of ['rig', 'hull', 'full', 'mast', 'lamp'] as const) expect(mine[name].matrixWorld.toArray(), name).toEqual(theirs[name].matrixWorld.toArray())
  })

  it('passes by what is hidden, and places it whole once it is shown, though none of it has moved since', () => {
    const s = scene()
    s.rig.position.set(100, 0, 0)
    place(s.world)
    expect(at(s.hull)).toEqual([100, 0, 0])
    expect(at(s.lamp)).toEqual([0, 0, 0]) // left as it was
    s.full.visible = true
    place(s.world)
    expect(at(s.mast)).toEqual([100, 5, 0])
    expect(at(s.lamp)).toEqual([100, 6, 0])
  })

  it("places a fixed part that was hidden while the ship it is on moved, and leaves it be while she lies still", () => {
    const s = scene()
    s.full.visible = true
    place(s.world)
    s.mast.visible = false
    s.rig.position.set(0, 0, 50)
    s.rig.matrixAutoUpdate = s.full.matrixAutoUpdate = false
    s.rig.updateMatrix()
    place(s.world)
    place(s.world) // a frame in which nothing above it moves
    s.mast.visible = true
    place(s.world)
    expect(at(s.mast)).toEqual([0, 5, 50])
  })

  it('places a hidden bone, whose skin may be shown', () => {
    const world = new THREE.Scene(), bone = new THREE.Bone(), tip = new THREE.Bone()
    bone.add(tip); world.add(bone)
    bone.visible = false
    bone.position.set(1, 0, 0); tip.position.set(1, 0, 0)
    place(world)
    expect(at(tip)).toEqual([2, 0, 0])
  })

  it('leaves an object with a way of its own to it', () => {
    const world = new THREE.Scene(), camera = new THREE.PerspectiveCamera()
    world.add(camera)
    camera.position.set(0, 0, 9)
    place(world)
    expect(new THREE.Vector3().setFromMatrixPosition(camera.matrixWorldInverse).toArray()).toEqual([0, 0, -9]) // three's camera keeps its inverse there
  })
})
