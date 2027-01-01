// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'

const SIDES = [THREE.FrontSide, THREE.BackSide, THREE.DoubleSide] as const

// section is the triangles of a model that a plane across one of the world's axes
// cuts, where they stand, each seen from the sides it was: for rays that all lie in
// that plane, which meet the same surfaces as in the whole model, hundreds of
// thousands of triangles, in a small part of the time.
export function section(root: THREE.Object3D, axis: 'x' | 'y' | 'z', at: number): THREE.Group {
  root.updateMatrixWorld(true)
  const kept: Record<number, number[]> = { [THREE.FrontSide]: [], [THREE.BackSide]: [], [THREE.DoubleSide]: [] }
  const row = { x: 0, y: 1, z: 2 }[axis]
  const point = new THREE.Vector3()
  root.traverse((node) => {
    const mesh = node as THREE.Mesh
    const position = mesh.isMesh && (mesh.geometry.attributes.position as THREE.BufferAttribute | undefined)
    if (!position || !mesh.material) return
    const place = (i: number) => mesh.getVertexPosition(i, point).applyMatrix4(mesh.matrixWorld)
    // where a corner stands along the axis: of a shape nothing bends, without the rest of it
    const bent = (mesh as THREE.SkinnedMesh).isSkinnedMesh || mesh.morphTargetInfluences?.some((weight) => weight !== 0)
    const e = mesh.matrixWorld.elements
    const along = bent
      ? (i: number) => place(i).getComponent(row)
      : (i: number) => e[row] * position.getX(i) + e[row + 4] * position.getY(i) + e[row + 8] * position.getZ(i) + e[row + 12]
    const beyond = new Uint8Array(position.count) // which side of the plane each corner is on: 1 or 2, and 3 on it
    for (let i = 0; i < position.count; i++) {
      const off = along(i) - at
      beyond[i] = off < 0 ? 1 : off > 0 ? 2 : 3
    }
    // a model turned inside out by its placing keeps the faces it had
    const mirrored = mesh.matrixWorld.determinant() < 0
    const { index, groups, drawRange } = mesh.geometry
    const end = Math.min(index ? index.count : position.count, drawRange.start + drawRange.count)
    const parts = Array.isArray(mesh.material) ? groups.map((g) => ({ from: g.start, to: g.start + g.count, material: (mesh.material as THREE.Material[])[g.materialIndex ?? 0] })) : [{ from: 0, to: end, material: mesh.material }]
    for (const { from, to, material } of parts) {
      if (!material) continue
      const out = kept[material.side]
      for (let k = Math.max(from, drawRange.start); k + 2 < Math.min(to, end); k += 3) {
        const a = index ? index.getX(k) : k
        const b = index ? index.getX(k + 1) : k + 1
        const c = index ? index.getX(k + 2) : k + 2
        if ((beyond[a] | beyond[b] | beyond[c]) !== 3) continue
        for (const i of mirrored ? [a, c, b] : [a, b, c]) place(i).toArray(out, out.length)
      }
    }
  })
  const cut = new THREE.Group()
  for (const side of SIDES) {
    if (!kept[side].length) continue
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(kept[side]), 3))
    cut.add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ side })))
  }
  return cut
}
