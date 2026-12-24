// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import { REACH, copy } from './skins'

// jet is a body with one skinned mesh of two parts, a leg and a door, each on its bone
function jet(): THREE.Group {
  const root = new THREE.Group()
  const body = new THREE.Mesh(new THREE.BoxGeometry(4, 1, 1))
  body.name = 'airframe'
  const leg = new THREE.Bone(),
    door = new THREE.Bone()
  leg.name = 'leg'
  door.name = 'door'
  leg.position.set(1, 0, 0)
  door.position.set(-1, 0, 0)
  root.add(body, leg, door)
  root.updateMatrixWorld(true)
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([1, 0, 0, 2, 0, 0, 1, 0, 1, -1, 0, 0, -2, 0, 0, -1, 0, 1], 3))
  geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute([0, 0, 0, 1, 1, 1].flatMap((bone) => [bone, 0, 0, 0]), 4))
  geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(Array(6).fill([1, 0, 0, 0]).flat(), 4))
  const mesh = new THREE.SkinnedMesh(geometry)
  mesh.name = 'moving'
  root.add(mesh)
  mesh.bind(new THREE.Skeleton([leg, door]))
  return root
}
const moving = (root: THREE.Object3D) => root.getObjectByName('moving') as THREE.SkinnedMesh
const place = (root: THREE.Object3D, corner: number) => {
  root.updateMatrixWorld(true)
  return moving(root).getVertexPosition(corner, new THREE.Vector3()).toArray().map((v) => +v.toFixed(6) + 0)
}

describe('a model drawn as skinned meshes', () => {
  it('is copied with bones of its own', () => {
    const root = jet(),
      one = copy(root),
      other = copy(root)
    one.getObjectByName('leg')!.rotation.z = -Math.PI / 2
    expect(place(one, 1)).toEqual([1, -1, 0])
    expect(place(one, 4)).toEqual([-2, 0, 0]) // the door, which has not moved
    expect(place(other, 1)).toEqual([2, 0, 0])
    expect(place(root, 1)).toEqual([2, 0, 0])
  })
  it('skins in its own frame, however far off it flies', () => {
    const one = copy(jet())
    one.position.set(90000, 9000, -70000)
    one.getObjectByName('leg')!.rotation.z = -Math.PI / 2
    one.updateMatrixWorld(true)
    const { skeleton } = moving(one)
    skeleton.update()
    expect(Math.max(...Array.from(skeleton.boneMatrices!, Math.abs))).toBeLessThan(5)
  })
  it('keeps bounds that hold its parts wherever they swing', () => {
    const one = copy(jet()),
      mesh = moving(one)
    one.getObjectByName('leg')!.rotation.z = -Math.PI / 2
    for (let corner = 0; corner < 6; corner++) {
      const at = new THREE.Vector3(...place(one, corner))
      expect(mesh.boundingSphere!.containsPoint(at)).toBe(true)
      expect(mesh.boundingBox!.containsPoint(at)).toBe(true)
    }
    expect(mesh.boundingSphere!.radius).toBeCloseTo(mesh.geometry.boundingSphere!.radius + REACH)
    expect(moving(copy(one)).boundingSphere!.radius).toBeCloseTo(mesh.boundingSphere!.radius)
  })
  it('copies a model without bones as it is', () => {
    const root = new THREE.Group()
    root.add(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1)))
    const one = copy(root)
    expect(one).not.toBe(root)
    expect((one.children[0] as THREE.Mesh).geometry).toBe((root.children[0] as THREE.Mesh).geometry)
  })
})
