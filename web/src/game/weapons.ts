// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Shared ordnance helpers (#27). Each round ships as its own GLB named by
// designation, our own build (tools/missiles; claude/plans/air-fa18c.md #9),
// in its own frame: x forward, y toward its lugs, true metres, the origin at
// its centre of gravity. A round on its launcher hangs by its points file
// (hang.ts); a round in flight is drawn by a holder that the engine places at
// the round's position and turns so its x axis points along the flight.
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { KINDS } from './hang'

// holder makes the object a flying round is drawn by: the fallback (a plain
// dart) until dress gives it the round's own model.
export function holder(fallback: THREE.Object3D): THREE.Group {
  const group = new THREE.Group()
  group.add(fallback)
  group.userData.fallback = fallback
  return group
}

// dress shows a holder's round as its kind's model ('9m', '120c', as the sim
// names it): a clone of the loaded prototype, in the model's own frame, which
// prepare sees once before it is shown. The same kind again changes nothing,
// so it can run every frame. With no prototype loaded yet the holder shows its
// fallback and dress returns false, for the caller to fetch the model.
export function dress(
  group: THREE.Object3D,
  kind: string,
  prototypes: Record<string, THREE.Object3D | undefined>,
  prepare?: (model: THREE.Object3D) => void
): boolean {
  const name = KINDS[kind] ?? kind
  if (group.userData.round === name) return true
  const fallback = group.userData.fallback as THREE.Object3D | undefined
  const shown = group.userData.model as THREE.Object3D | undefined
  if (shown) group.remove(shown)
  group.userData.model = undefined
  group.userData.round = undefined
  const prototype = prototypes[name]
  if (!prototype) {
    if (fallback) fallback.visible = true
    return false
  }
  const model = prototype.clone(true)
  prepare?.(model)
  group.add(model)
  group.userData.model = model
  group.userData.round = name
  if (fallback) fallback.visible = false
  return true
}

// The rounds drawn whole: the game moves none of their parts, hung or in flight
// (their points files' joints, a fin's or a rolleron's, are driven by nothing).
export const WHOLE = new Set(['aim9m', 'aim9x', 'aim120c'])

// joined draws a model whose parts stay where they were built in as few pieces
// as its paints allow. Each piece is a draw of its own, in the shadow map too, and
// the builds lay a round out by part and by finish, an AIM-9M in 34, though all of
// them wear one sheet and one surface map. Parts whose materials draw alike are
// laid into one mesh, in the model's own frame; its glass, which is drawn in two
// passes, stays as it is. The geometry it was given is left alone: other clones of
// the model share it.
export function joined(model: THREE.Object3D): void {
  model.updateMatrixWorld(true)
  const back = model.matrixWorld.clone().invert()
  const alike = new Map<string, THREE.Mesh[]>()
  model.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh || (mesh as THREE.SkinnedMesh).isSkinnedMesh || Array.isArray(mesh.material)) return
    if (mesh.userData.reflection || mesh.material.userData.glass || Object.keys(mesh.geometry.morphAttributes).length) return
    const key = look(mesh.material) + Object.entries(mesh.geometry.attributes).map(([name, a]) => `${name} ${a.itemSize} ${a.array.constructor.name} ${a.normalized}`).sort().join() + !!mesh.geometry.index
    alike.set(key, [...(alike.get(key) ?? []), mesh])
  })
  for (const meshes of alike.values()) {
    if (meshes.length < 2) continue
    const laid = meshes.map((mesh) => {
      const place = back.clone().multiply(mesh.matrixWorld)
      if (place.determinant() <= 0) throw new Error(`${mesh.name}: a mirrored part cannot be joined`)
      return mesh.geometry.clone().applyMatrix4(place)
    })
    const whole = new THREE.Mesh(mergeGeometries(laid), meshes[0].material)
    whole.name = 'whole'
    for (const mesh of meshes) emptied(mesh)
    model.add(whole)
  }
}

// emptied takes a mesh out of its model, a plain node of its name standing in its
// place where other parts ride it.
function emptied(mesh: THREE.Mesh): void {
  if (mesh.children.length) {
    const node = new THREE.Group()
    node.name = mesh.name
    node.applyMatrix4(mesh.matrix)
    node.add(...mesh.children)
    mesh.parent?.add(node)
  }
  mesh.removeFromParent()
}

// look says how a material draws: two that say the same differ in name alone. Its
// textures are named, not written out.
const NAMED = { textures: new Proxy({}, { get: (_, uuid) => ({ uuid }) }), images: {}, shapes: {}, skeletons: {}, animations: {}, nodes: {} } as unknown as Parameters<THREE.Material['toJSON']>[0]
function look(material: THREE.Material): string {
  return JSON.stringify({ ...material.toJSON(NAMED), uuid: '', name: '' }) + material.customProgramCacheKey()
}

// motor_seen is how much of a burning motor's light shows at a range, m: all of
// it as far as the first of these, none past the second. The game's figures: a
// rocket's flame reads as a bright point across a few miles of daylight, not
// across a beyond-visual-range fight.
export const MOTOR_SEEN: [number, number] = [4000, 16000]
export function motor_seen(range: number): number {
  const [near, gone] = MOTOR_SEEN
  return Math.min(1, Math.max(0, (gone - range) / (gone - near)))
}
