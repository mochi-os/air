// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Where everything shown stands. three walks the whole scene each time it is
// drawn, several times a frame, and works out the place of every object in it.
// Most of them are hidden: the full models of ships drawn from afar, the jets'
// distant models, the cockpit from outside. place does it once and passes those by.

import * as THREE from 'three'

const plain = THREE.Object3D.prototype.updateMatrixWorld

// place sets the world matrix of an object and of everything shown under it, as
// three's updateMatrixWorld does. What is hidden keeps the one it had until it
// is shown, when it is placed afresh with all it holds: whoever reads the place
// of something hidden asks for it (updateWorldMatrix). A bone has no look of its
// own, and what rides on it may be shown, so it is always placed.
export function place(object: THREE.Object3D, force = false): void {
  if (object.updateMatrixWorld !== plain) {
    object.updateMatrixWorld(force) // one with a way of its own, a skinned mesh or a camera
    return
  }
  if (object.matrixAutoUpdate) object.updateMatrix()
  if (object.matrixWorldNeedsUpdate || force) {
    if (object.parent) object.matrixWorld.multiplyMatrices(object.parent.matrixWorld, object.matrix)
    else object.matrixWorld.copy(object.matrix)
    object.matrixWorldNeedsUpdate = false
    force = true
  }
  for (const child of object.children) {
    if (!child.visible && !(child as THREE.Bone).isBone) {
      if (force) child.matrixWorldNeedsUpdate = true
    } else if (child.matrixWorldAutoUpdate || force) place(child, force)
  }
}
