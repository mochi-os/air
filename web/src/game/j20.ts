// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20 (claude/plans/air-j20.md) while it is made: what tools/j20 has built,
// by file name, kept out of git beside the game's models, so a clone without it
// lists none.
import type { Object3D } from 'three'

const urls = import.meta.glob<string>(['../assets/j20-new.glb', '../assets/j20-cockpit-new.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// clean is the jet as it flies with nothing hung outside: its wing pylons, their
// racks, rails and tanks stand hidden until a load shows them.
export function clean(scene: Object3D): Object3D {
  const jet = scene.clone(true)
  jet.traverse((node) => {
    if (/^(pylon|rack|rail|tank)_\d+[ab]?$/.test(node.name)) node.visible = false
  })
  return jet
}
