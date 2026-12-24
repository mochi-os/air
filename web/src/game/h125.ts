// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Airbus H125 (claude/plans/air-h125.md).
import type { Object3D } from 'three'

// built is each model tools/h125 has built, by its file's name, to its url: the
// helicopter and the cockpit its pilot sees. A build sits beside the game as
// h125-new.glb and h125-cockpit-new.glb until it ships, kept out of git, so a
// clone without one lists none.
const files = import.meta.glob<string>('../assets/h125{,-cockpit}-new.glb', { query: '?url', import: 'default', eager: true })
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// shown is a build as the model viewer shows it: standing with its rotors
// stopped, so its blades and not the discs they turn into.
export function shown(scene: Object3D): Object3D {
  const model = scene.clone(true)
  for (const name of ['rotor_main_disc', 'rotor_tail_disc']) {
    const disc = model.getObjectByName(name)
    if (disc) disc.visible = false
  }
  return model
}
