// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Airbus H125 (claude/plans/air-h125.md).
import { Group, type Object3D } from 'three'

// built is each model tools/h125 has built, by its file's name, to its url: the
// helicopter, the cockpit its pilot sees and its distant stages. A build sits
// beside the game as h125-new.glb, h125-cockpit-new.glb and h125-far-new.glb
// until it ships, kept out of git, so a clone without one lists none.
const files = import.meta.glob<string>('../assets/h125{,-cockpit,-far}-new.glb', { query: '?url', import: 'default', eager: true })
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// shown is a build as the model viewer shows it: standing with its rotors
// stopped, so its blades and not the discs they turn into, and without the sling
// hook unless it is asked for, as it is optional; its distant stages side by side.
export function shown(scene: Object3D, sling = false): Object3D {
  const model = scene.clone(true)
  const hide = (root: Object3D, ...names: string[]) => {
    for (const name of names) {
      const part = root.getObjectByName(name)
      if (part) part.visible = false
    }
  }
  hide(model, 'rotor_main_disc', 'rotor_tail_disc', 'disc', ...(sling ? [] : ['sling']))
  if (!model.getObjectByName('blades')) return model
  const last = model.clone(true) // its distant stages stand in one place: the last goes beside the nearer, to port
  hide(model, 'far')
  hide(last, 'airframe', 'sling')
  last.position.z -= 14
  const both = new Group()
  both.add(model, last)
  return both
}
