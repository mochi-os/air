// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The rockets in a pod (claude/plans/air-ground.md): the pod's own model is empty,
// and its points file says where a rocket stands in each tube, in the order they
// fire. The flight, the setup's preview and the model viewer all fill it here.
import * as THREE from 'three'

export interface Tube {
  number: number
  place: number[]
}

// FRONT is how far ahead of a rocket's centre of gravity the part of it seen from a
// pod's face begins, m: its fuze and its warhead's shoulder. Behind that the tube
// hides it, but for the seal over its motor's mouth at the pod's tail.
export const FRONT = 0.5

// Piece is what shows of a rocket in its tube: the triangles of its body wholly ahead
// of FRONT, and its seal whole. Both wear the one paint.
interface Piece {
  points: number[][] // each corner's place, normal and texture coordinates
  index: number[]
  material: THREE.Material
}
function shown(rocket: THREE.Object3D): Piece | null {
  const body = rocket.getObjectByName('body') as THREE.Mesh | undefined
  const seal = rocket.getObjectByName('seal') as THREE.Mesh | undefined
  if (!body?.isMesh || !seal?.isMesh) return null
  const out: Piece = { points: [], index: [], material: body.material as THREE.Material }
  for (const mesh of [body, seal]) {
    const { position, normal, uv } = mesh.geometry.attributes
    const index = mesh.geometry.index
    const count = index ? index.count : position.count
    const kept = new Map<number, number>()
    for (let k = 0; k + 2 < count; k += 3) {
      const corners = [k, k + 1, k + 2].map((at) => (index ? index.getX(at) : at))
      if (mesh === body && corners.some((at) => position.getX(at) < FRONT)) continue
      for (const at of corners) {
        if (!kept.has(at)) {
          kept.set(at, out.points.length)
          out.points.push([position.getX(at), position.getY(at), position.getZ(at), normal.getX(at), normal.getY(at), normal.getZ(at), uv.getX(at), uv.getY(at)])
        }
        out.index.push(kept.get(at)!)
      }
    }
  }
  return out
}

// load is every tube's rocket as one geometry, the last to fire first, so that
// however many are left are its first ones: laid once for each rocket model, and
// drawn that far in by a geometry for each count, kept.
const loads = new WeakMap<THREE.Object3D, { whole: THREE.BufferGeometry; each: number; material: THREE.Material; counts: THREE.BufferGeometry[] }>()
function load(rocket: THREE.Object3D, tubes: Tube[]) {
  const made = loads.get(rocket)
  if (made) return made
  const one = shown(rocket)
  if (!one) return null
  const size = one.points.length
  const positions = new Float32Array(3 * size * tubes.length)
  const normals = new Float32Array(3 * size * tubes.length)
  const uvs = new Float32Array(2 * size * tubes.length)
  const index = new Uint32Array(one.index.length * tubes.length)
  ;[...tubes].sort((a, b) => b.number - a.number).forEach(({ number, place }, at) => {
    const cos = Math.cos(number * 2.4), sin = Math.sin(number * 2.4) // each loaded at a roll of its own
    one.points.forEach(([x, y, z, i, j, k, u, v], n) => {
      const to = at * size + n
      positions.set([x + place[0], y * cos - z * sin + place[1], y * sin + z * cos + place[2]], 3 * to)
      normals.set([i, j * cos - k * sin, j * sin + k * cos], 3 * to)
      uvs.set([u, v], 2 * to)
    })
    one.index.forEach((n, k) => (index[at * one.index.length + k] = at * size + n))
  })
  const whole = new THREE.BufferGeometry()
  whole.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  whole.setAttribute('normal', new THREE.BufferAttribute(normals, 3))
  whole.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
  whole.setIndex(new THREE.BufferAttribute(index, 1))
  whole.computeBoundingSphere()
  whole.computeBoundingBox()
  const out = { whole, each: one.index.length, material: one.material, counts: [] as THREE.BufferGeometry[] }
  loads.set(rocket, out)
  return out
}

// fill stands the rockets a pod has left in its tubes, from the rocket's own model:
// the pod's piece takes one mesh, named `rockets`, or loses it when it is empty.
export function fill(pod: THREE.Object3D, rocket: THREE.Object3D, tubes: Tube[], left: number): void {
  const old = pod.getObjectByName('rockets')
  if (old) old.removeFromParent()
  const all = left > 0 ? load(rocket, tubes) : null
  if (!all) return
  const count = Math.min(left, tubes.length)
  let geometry = all.counts[count]
  if (!geometry) {
    geometry = all.counts[count] = new THREE.BufferGeometry()
    for (const [name, attribute] of Object.entries(all.whole.attributes)) geometry.setAttribute(name, attribute)
    geometry.setIndex(all.whole.index)
    geometry.boundingSphere = all.whole.boundingSphere
    geometry.boundingBox = all.whole.boundingBox
    geometry.setDrawRange(0, count * all.each)
  }
  const mesh = new THREE.Mesh(geometry, all.material)
  mesh.name = 'rockets'
  pod.add(mesh)
}
