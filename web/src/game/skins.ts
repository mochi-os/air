// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A model whose moving parts are the bones of a few skinned meshes, so that it
// draws in few calls (tools/f35 pack.py): copied with a skeleton of its own.
import type * as THREE from 'three'
import { clone } from 'three/examples/jsm/utils/SkeletonUtils.js'

import { local } from './cockpit'

// REACH is how far a bone may carry a part past the model at rest, metres: a
// leg let down, a door swung open.
export const REACH = 3

// copy is a model of its own from a shared one, any model: its bones move its
// own meshes alone, which skin in its frame, not the world's (cockpit.ts
// local). A skinned mesh keeps the bounds of its rest, grown by REACH: read off
// its bones, they would be a pass over every corner for each jet.
export function copy(root: THREE.Object3D): THREE.Object3D {
  const meshes: THREE.SkinnedMesh[] = []
  const skinned = (o: THREE.Object3D) => {
    if ((o as THREE.SkinnedMesh).isSkinnedMesh) meshes.push(o as THREE.SkinnedMesh)
  }
  root.traverse(skinned)
  if (!meshes.length) return root.clone(true)
  meshes.length = 0
  const own = clone(root)
  own.traverse(skinned)
  for (const mesh of meshes) {
    const { geometry } = mesh
    if (!geometry.boundingBox) geometry.computeBoundingBox()
    if (!geometry.boundingSphere) geometry.computeBoundingSphere()
    mesh.boundingBox = geometry.boundingBox!.clone().expandByScalar(REACH)
    mesh.boundingSphere = geometry.boundingSphere!.clone()
    mesh.boundingSphere.radius += REACH
  }
  local(own)
  return own
}
