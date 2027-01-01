// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import sheet from './airframes.json'
import { type Joint, rig } from './joints'
import { parts } from './probe'

const files = import.meta.glob<{ joints?: Record<string, Joint>; points: { probe?: number[] } }>('../assets/*.json', { eager: true, import: 'default' })

const joints: Record<string, Joint> = {
  probe_arm: { motion: 'rotate', axis: [0, 0, 1], drive: 'probe', keys: [[0, 0], [1, 1]] },
  probe: { motion: 'rotate', axis: [0, 0, 1], drive: 'probe', keys: [[0, 0], [1, 1]] },
  probe_door: { motion: 'rotate', axis: [1, 0, 0], drive: 'probe', keys: [[0, 0], [1, 1]] },
  hook: { motion: 'rotate', axis: [0, 0, 1], drive: 'hook', keys: [[0, 0], [1, 1]] },
}
const named = <T extends THREE.Object3D>(object: T, name: string): T => Object.assign(object, { name })
const box = (name: string) => named(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1)), name)

describe('the probe by itself', () => {
  it('is the meshes its stroke moves, and what hangs on them, without its bay\'s doors', () => {
    const root = new THREE.Group(),
      probe = box('probe')
    probe.add(box('brace'), box('door'))
    root.add(box('airframe'), probe, box('probe_door'), box('hook'))
    const found = parts(root, rig(root, joints))
    expect(found.map((p) => p.mesh.name)).toEqual(['probe', 'brace', 'door'])
    for (const { mesh, geometry } of found) expect(geometry).toBe(mesh.geometry)
  })

  it('is as much of a skinned mesh as its bones carry, in the same corners', () => {
    const root = new THREE.Group(),
      bones = ['probe_door', 'probe', 'probe_arm'].map((name) => named(new THREE.Bone(), name)),
      geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(Array.from({ length: 27 }, (_, i) => i), 3))
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute([0, 0, 0, 1, 1, 1, 2, 2, 2].flatMap((bone) => [0, bone, 0, 0]), 4))
    geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(Array(9).fill([0.1, 0.9, 0, 0]).flat(), 4))
    geometry.setIndex([0, 1, 2, 3, 4, 5, 6, 7, 8])
    geometry.addGroup(0, 6, 0)
    geometry.addGroup(6, 3, 1)
    const mesh = named(new THREE.SkinnedMesh(geometry), 'moving')
    root.add(...bones, mesh)
    mesh.bind(new THREE.Skeleton(bones))
    const [only, ...rest] = parts(root, rig(root, joints))
    expect([only.mesh, rest]).toEqual([mesh, []])
    expect(Array.from(only.geometry.index!.array)).toEqual([3, 4, 5, 6, 7, 8])
    expect(only.geometry.groups).toEqual([{ start: 0, count: 3, materialIndex: 0 }, { start: 3, count: 3, materialIndex: 1 }])
    expect(only.geometry.attributes.position).toBe(geometry.attributes.position)
  })

  it('is the pieces wholly about its tip where it is fixed, never the skin they stand on', () => {
    const tube = new THREE.BoxGeometry(1, 0.1, 0.1).translate(-0.5, 0, 0).toNonIndexed(),
      skin = new THREE.BoxGeometry(6, 1, 1).translate(-3, -1, 0).toNonIndexed(),
      joined = new THREE.BufferGeometry()
    joined.setAttribute('position', new THREE.Float32BufferAttribute([...skin.attributes.position.array, ...tube.attributes.position.array], 3))
    const root = new THREE.Group(),
      mesh = named(new THREE.Mesh(joined), 'airframe')
    mesh.position.set(7, 1, 0.5)
    root.add(mesh, box('hook'))
    root.position.set(4000, 900, -50) // wherever it flies
    const [only, ...rest] = parts(root, rig(root, joints), [7, 1, 0.5])
    expect([only.mesh, rest]).toEqual([mesh, []])
    expect(Array.from(only.geometry.index!.array)).toEqual(Array.from({ length: 36 }, (_, i) => 36 + i))
  })

  it('is nothing on an aircraft with none', () => {
    const root = new THREE.Group()
    root.add(box('airframe'), box('hook'))
    expect(parts(root, rig(root, joints))).toEqual([])
  })

  it('can be found on every aircraft that refuels by one', () => {
    const kinds = Object.entries(sheet.aircraft as Record<string, { refuel?: string }>).filter(([, a]) => a.refuel === 'probe').map(([kind]) => kind)
    expect(kinds.length).toBeGreaterThan(8)
    for (const kind of kinds) {
      const file = files[`../assets/${kind}.json`]
      expect(Object.values(file.joints ?? {}).some((j) => j.drive === 'probe') || !!file.points.probe, kind).toBe(true)
    }
  })
})
