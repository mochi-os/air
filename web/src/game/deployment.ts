// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An aircraft's own parachute as it is drawn (tools/sr22 parachute.py): how far
// its canopy has filled at a time since the pull. The model holds the filled
// canopy and a morph shape for each stage before it, so that a stage's share of
// the full width is the flight core's (world/games/air/flight/parachute.go).
import * as THREE from 'three'

// Layout is the model's own data, written beside it.
export interface Layout {
  stages: [number, string][] // s from the pull at which the canopy stands in each shape, "full" the last
  ground: string // the shape it lies in once it has come down
  riser: number // m, from where the straps meet to where the lines do
  lines: number // m, from there to the hem, filled
  radius: number // m, of the hem, filled
  height: number // m, from where the lines meet to the crown, filled
  lanyard: number // m, from the bag to the rocket
  bag: number // m, its length
  drawn: number // m, from where the lines meet to the crown, drawn out and not yet filling
}

// stage is how much of each shape the canopy stands in a time after the pull:
// between two stages, some of both.
export function stage(layout: Layout, seconds: number): Record<string, number> {
  const { stages } = layout
  const next = stages.findIndex(([at]) => at > seconds)
  if (next === 0) return { [stages[0][1]]: 1 }
  if (next < 0) return { [stages[stages.length - 1][1]]: 1 }
  const [[from, before], [to, after]] = [stages[next - 1], stages[next]]
  const share = (seconds - from) / (to - from)
  return { [before]: 1 - share, [after]: share }
}

// stand puts every part of a parachute in a mix of its shapes. The filled one
// is the model as it lies, so what the others leave is its.
export function stand(root: THREE.Object3D, shares: Record<string, number>): void {
  root.traverse((part) => {
    const { morphTargetDictionary: shapes, morphTargetInfluences: weights } = part as THREE.Mesh
    if (shapes && weights) for (const [name, index] of Object.entries(shapes)) weights[index] = shares[name] ?? 0
  })
}

// row stands a parachute out in all its stages side by side, for the model
// viewer: drawn out behind its rocket and bag, filling, full, and on the ground.
export function row(model: THREE.Object3D, layout: Layout): THREE.Group {
  const group = new THREE.Group(), apart = 2.6 * layout.radius
  const shapes = [...layout.stages.map(([, name]) => name), layout.ground]
  shapes.forEach((name, i) => {
    const one = model.clone(true)
    stand(one, { [name]: 1 })
    const drawn = i === 0
    for (const part of ['parachute_rocket', 'parachute_bag']) {
      const loose = one.getObjectByName(part)
      if (!loose) continue
      loose.visible = drawn
      loose.position.y = layout.riser + layout.drawn + (part === 'parachute_bag' ? 0 : layout.bag + layout.lanyard)
    }
    one.position.x = i * apart
    if (name === layout.ground) {
      one.rotation.x = -Math.PI / 2 // its own y level and its z up, as it lies
      one.traverse((part) => {
        if (part.name.startsWith('parachute_strap_')) part.visible = false
      })
    }
    group.add(one)
  })
  return group
}
