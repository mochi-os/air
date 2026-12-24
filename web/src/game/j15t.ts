// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-15T and its missiles (claude/plans/air-j15t.md) while they are made:
// what tools/j15t has built, by file name, kept out of git beside the game's
// models, so a clone without them lists none.
import type { Object3D } from 'three'

const urls = import.meta.glob<string>(['../assets/j15t-new.glb', '../assets/j15t-*-new.glb', '../assets/pl10-new.glb', '../assets/pl15-new.glb', '../assets/yj83k-new.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// clean is a model as it flies with nothing hung under its wings: the pylons,
// launchers and racks stand hidden until a load shows them, and the holdback
// until the catapult takes the jet.
export function clean(scene: Object3D): Object3D {
  const model = scene.clone(true)
  model.traverse((node) => {
    if (/^((pylon|launcher|rack|ejector)_\d+|holdback)$/.test(node.name)) node.visible = false
  })
  return model
}
