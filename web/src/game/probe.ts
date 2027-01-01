// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An aircraft's refueling probe by itself, for the HUD view,
// which draws nothing else of the pilot's own aircraft.
import * as THREE from 'three'

import type { Posed } from './joints'

// Part is a mesh of the model that is the probe's, and the shape to draw it
// with: its own, or as much of it as is the probe's.
export interface Part {
  mesh: THREE.Mesh
  geometry: THREE.BufferGeometry
}

// AROUND is how far a fixed probe reaches from its tip, metres: back to its
// root, down and inboard, and as far again past the tip as its nozzle's rim.
const AROUND = new THREE.Box3(new THREE.Vector3(-1.4, -0.8, -0.3), new THREE.Vector3(0.1, 0.15, 0.15))

// shared keeps what was cut from each shape, which every copy of a model shares.
const shared = new WeakMap<THREE.BufferGeometry, THREE.BufferGeometry | null>()
function once(whole: THREE.BufferGeometry, find: () => THREE.BufferGeometry | null): THREE.BufferGeometry | null {
  if (!shared.has(whole)) shared.set(whole, find())
  return shared.get(whole)!
}

// parts are the probe's: what its stroke moves, but for its bay's doors, which
// would hang in the air apart from it, or, on an aircraft whose probe
// is fixed, the pieces of its skin that lie wholly about its tip.
export function parts(root: THREE.Object3D, posed: Posed[], tip?: readonly number[]): Part[] {
  const moved = new Set<THREE.Object3D>()
  for (const p of posed) if (p.joint.drive === 'probe' && !p.object.name.includes('door')) p.object.traverse((o) => moved.add(o))
  const meshes: THREE.Mesh[] = []
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh)
  })
  if (!moved.size) return tip ? fixed(root, meshes, new THREE.Vector3(...(tip as [number, number, number]))) : []
  const found: Part[] = []
  for (const mesh of meshes) {
    if (moved.has(mesh)) found.push({ mesh, geometry: mesh.geometry })
    else if ((mesh as THREE.SkinnedMesh).isSkinnedMesh) {
      const geometry = once(mesh.geometry, () => swung(mesh as THREE.SkinnedMesh, moved))
      if (geometry) found.push({ mesh, geometry })
    }
  }
  return found
}

// swung is as much of a skinned mesh as the bones given carry.
function swung(mesh: THREE.SkinnedMesh, bones: Set<THREE.Object3D>): THREE.BufferGeometry | null {
  const carrying = mesh.skeleton.bones.map((b) => bones.has(b))
  if (!carrying.includes(true)) return null
  const { skinIndex, skinWeight, position } = mesh.geometry.attributes as Record<string, THREE.BufferAttribute>
  const held = new Uint8Array(position.count)
  const bone = new THREE.Vector4()
  const weight = new THREE.Vector4()
  for (let i = 0; i < position.count; i++) {
    bone.fromBufferAttribute(skinIndex, i)
    weight.fromBufferAttribute(skinWeight, i)
    let most = 0
    for (let k = 1; k < 4; k++) if (weight.getComponent(k) > weight.getComponent(most)) most = k
    held[i] = carrying[bone.getComponent(most)] ? 1 : 0
  }
  return cut(mesh.geometry, (a, b, c) => !!(held[a] && held[b] && held[c]))
}

// fixed are the pieces of the meshes that lie wholly about the tip: a piece
// the skin runs on from, beyond there, is the aircraft's.
function fixed(root: THREE.Object3D, meshes: THREE.Mesh[], tip: THREE.Vector3): Part[] {
  root.updateMatrixWorld(true)
  const home = root.matrixWorld.clone().invert()
  const about = AROUND.clone().translate(tip)
  const found: Part[] = []
  for (const mesh of meshes) {
    const geometry = once(mesh.geometry, () => standing(mesh.geometry, home.clone().multiply(mesh.matrixWorld), about))
    if (geometry) found.push({ mesh, geometry })
  }
  return found
}

// standing is a shape's pieces that lie wholly in a box, the shape placed.
function standing(whole: THREE.BufferGeometry, place: THREE.Matrix4, about: THREE.Box3): THREE.BufferGeometry | null {
  const { index, attributes } = whole
  const position = attributes.position
  const at = new THREE.Vector3()
  const inside = new Uint8Array(position.count)
  for (let i = 0; i < position.count; i++) if (about.containsPoint(at.fromBufferAttribute(position, i).applyMatrix4(place))) inside[i] = 1
  if (!inside.includes(1)) return null
  // corners in one place are one corner, whatever their paint or normals
  const corners = new Map<string, number>()
  const over: number[] = [] // for each corner, another of its piece, or itself
  const corner = new Int32Array(position.count).fill(-1)
  const join = (i: number) => {
    if (corner[i] < 0) {
      const key = [position.getX(i), position.getY(i), position.getZ(i)].map((v) => Math.round(v * 1e5)).join(' ')
      corner[i] = corners.get(key) ?? over.push(over.length) - 1
      corners.set(key, corner[i])
    }
    return corner[i]
  }
  const piece = (n: number) => {
    while (over[n] !== n) n = over[n] = over[over[n]]
    return n
  }
  const leaving: number[] = [] // corners of triangles that reach out of the box
  const count = index ? index.count : position.count
  const from = (k: number) => (index ? index.getX(k) : k)
  for (let k = 0; k + 2 < count; k += 3) {
    const held = [from(k), from(k + 1), from(k + 2)].filter((i) => inside[i]).map(join)
    for (const n of held) over[piece(n)] = piece(held[0])
    if (held.length && held.length < 3) leaving.push(held[0])
  }
  const gone = new Set(leaving.map(piece))
  return cut(whole, (a, b, c) => !!(inside[a] && inside[b] && inside[c]) && !gone.has(piece(corner[a])))
}

// cut is a shape's triangles that are wanted, in its own corners, which the
// graphics card holds once for both; null with none of them. It goes when the
// whole shape does.
function cut(whole: THREE.BufferGeometry, wanted: (a: number, b: number, c: number) => boolean): THREE.BufferGeometry | null {
  const { index, attributes, groups } = whole
  const count = index ? index.count : attributes.position.count
  const from = (k: number) => (index ? index.getX(k) : k)
  const kept: number[] = []
  const geometry = new THREE.BufferGeometry()
  for (const { start, count: long, materialIndex } of groups.length ? groups : [{ start: 0, count, materialIndex: undefined }]) {
    const first = kept.length
    for (let k = start; k + 2 < Math.min(start + long, count); k += 3) {
      const three = [from(k), from(k + 1), from(k + 2)] as const
      if (wanted(...three)) kept.push(...three)
    }
    if (groups.length && kept.length > first) geometry.addGroup(first, kept.length - first, materialIndex)
  }
  if (!kept.length) return null
  for (const [name, attribute] of Object.entries(attributes)) geometry.setAttribute(name, attribute)
  geometry.setIndex(kept)
  geometry.boundingSphere = whole.boundingSphere
  geometry.boundingBox = whole.boundingBox
  whole.addEventListener('dispose', () => geometry.dispose())
  return geometry
}
