// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import { section } from './section'

// Rays cast through a model's section meet what they meet in the whole of it.
describe('the section of a model', () => {
  // a model of every kind of part one is made of: turned, scaled, mirrored, seen from one side, the other or both,
  // with and without an index, in groups of materials, a part of its list drawn, and bent by bones
  const model = () => {
    const root = new THREE.Group()
    const seen = (side: THREE.Side) => new THREE.MeshBasicMaterial({ side })
    const add = (geometry: THREE.BufferGeometry, material: THREE.Material | THREE.Material[], place: (o: THREE.Object3D) => void) => {
      const mesh = new THREE.Mesh(geometry, material)
      place(mesh)
      root.add(mesh)
    }
    add(new THREE.SphereGeometry(1, 40, 30), seen(THREE.FrontSide), (o) => (o.position.set(0.3, 0.2, 0.1), o.scale.set(3, 0.6, 0.7), o.rotation.set(0.2, 0.4, 0.1)))
    add(new THREE.TorusGeometry(1.4, 0.3, 14, 40).toNonIndexed(), seen(THREE.FrontSide), (o) => (o.scale.set(1, 1, -1), o.rotation.set(1.3, 0.1, 0)))
    add(new THREE.SphereGeometry(0.5, 20, 16), seen(THREE.BackSide), (o) => o.position.set(-2, 1.2, 0))
    add(new THREE.PlaneGeometry(1.5, 1.5, 3, 3), seen(THREE.DoubleSide), (o) => (o.position.set(2.6, 1.4, 0.2), o.rotation.set(1.2, 0.3, 0)))
    add(new THREE.BoxGeometry(1, 0.5, 1), [THREE.FrontSide, THREE.BackSide, THREE.DoubleSide, THREE.BackSide, THREE.BackSide, THREE.FrontSide].map(seen), (o) => (o.position.set(-3, 0, 0.1), o.rotation.set(0.1, 0.5, 0.3)))
    const part = new THREE.SphereGeometry(0.7, 20, 16)
    part.setDrawRange(300, 600)
    add(part, seen(THREE.DoubleSide), (o) => o.position.set(0.5, 2.2, 0))
    const swept = new THREE.SphereGeometry(0.6, 20, 16)
    swept.morphAttributes.position = [new THREE.Float32BufferAttribute(Float32Array.from(swept.attributes.position.array, (v, i) => v + (i % 3 === 2 ? 0.5 : 0.1)), 3)]
    add(swept, seen(THREE.FrontSide), (o) => (o.position.set(-0.4, -1.6, -0.3), ((o as THREE.Mesh).morphTargetInfluences![0] = 0.8)))
    const bent = new THREE.BoxGeometry(2, 0.3, 0.6, 8, 1, 1)
    const count = bent.attributes.position.count
    bent.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(count * 4), 4))
    bent.setAttribute('skinWeight', new THREE.Float32BufferAttribute(Float32Array.from({ length: count * 4 }, (_, i) => (i % 4 ? 0 : 1)), 4))
    const skinned = new THREE.SkinnedMesh(bent, seen(THREE.FrontSide))
    const bone = new THREE.Bone()
    skinned.add(bone)
    skinned.bind(new THREE.Skeleton([bone]))
    skinned.position.set(1, -2, 0)
    bone.rotation.z = 0.4
    bone.position.y = 0.3
    root.add(skinned)
    root.rotation.set(0.05, 0.1, 0.02)
    root.updateMatrixWorld(true)
    return root
  }
  const met = (ray: THREE.Raycaster, of: THREE.Object3D) => ray.intersectObject(of, true).map((hit) => hit.distance)

  for (const [axis, at, across] of [['z', 0, 'x'], ['x', 0.4, 'z']] as const)
    it(`meets every ray in the plane at ${axis} ${at} as the whole does`, () => {
      const root = model()
      const cut = section(root, axis, at)
      const ray = new THREE.Raycaster()
      let hits = 0
      for (let k = 0; k < 160; k++) {
        const from = new THREE.Vector3(0, 6, 0)
        from[axis] = at
        from[across] = -4 + k * 0.05013
        const way = new THREE.Vector3(0, -1, 0)
        way[across] = (k % 5) * 0.21 - 0.4 // some aslant, in the plane
        ray.set(from, way.normalize())
        const whole = met(ray, root)
        const few = met(ray, cut)
        expect(few, `ray ${k}`).toHaveLength(whole.length)
        few.forEach((distance, i) => expect(distance, `ray ${k}`).toBeCloseTo(whole[i], 4))
        hits += whole.length
      }
      expect(hits).toBeGreaterThan(60)
    })

  // Every corner of an airframe worked out as if it were bent held the flight for a tenth of a second as the jet came.
  it('works out in full only the corners it keeps, and those of a shape that is bent', () => {
    const root = model(), read = vi.spyOn(THREE.Mesh.prototype, 'getVertexPosition'), skinned = vi.spyOn(THREE.SkinnedMesh.prototype, 'getVertexPosition')
    section(root, 'z', 50)
    const names = new Set([...read.mock.contexts, ...skinned.mock.contexts].map((mesh) => ((mesh as THREE.SkinnedMesh).isSkinnedMesh ? 'boned' : (mesh as THREE.Mesh).morphTargetInfluences ? 'swept' : 'plain')))
    vi.restoreAllMocks()
    expect([...names].sort()).toEqual(['boned', 'swept'])
  })

  it('holds few of its triangles, and none of a model the plane misses', () => {
    const root = model()
    const triangles = (o: THREE.Object3D) => {
      let n = 0
      o.traverse((node) => {
        const mesh = node as THREE.Mesh
        if (mesh.isMesh) n += (mesh.geometry.index ?? mesh.geometry.attributes.position).count / 3
      })
      return n
    }
    expect(triangles(section(root, 'z', 0))).toBeLessThan(triangles(root) / 5)
    expect(section(root, 'z', 50).children).toEqual([])
  })
})
