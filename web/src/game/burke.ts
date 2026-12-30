// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Arleigh Burke, Flight III: USS Ted Stevens (DDG-128), and USS Jack H. Lucas
// (DDG-125) and USS Jeremiah Denton (DDG-129) in marks of their own
// (claude/plans/air-burke.md).

import * as THREE from 'three'
import { shared } from './model'

// built is each model tools/burke has built, by its file's name, to its url.
const files = import.meta.glob<string>('../assets/burke{,-far}{,-new}.glb', {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// missiles is each long-range missile tools/burke/missiles has built, the
// Standard Missile 2 she fires and the Standard Missile 6, by its file's name, to
// its url, for the model viewer. Her Sea Sparrow is the Ford's (ford.ts).
const rounds = import.meta.glob<string>('../assets/{sm2,sm6}{,-far}{,-new}.glb', { query: '?url', import: 'default', eager: true })
export const missiles: Record<string, string> = Object.fromEntries(Object.entries(rounds).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// marks is what another ship of her class wears instead: the picture of the
// model's marks sheet, which carries the hull number, the name, the badge and
// the gun house's back, by its file's name, to its url. The model wears Ted
// Stevens' own.
const sheets = import.meta.glob<string>('../assets/burke-*.{ktx2,jpg}', { query: '?url', import: 'default', eager: true })
export const marks: Record<string, string> = Object.fromEntries(Object.entries(sheets).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// wear dresses a clone of the model in another ship's marks, and is done once
// their picture is there: until then the marks would draw black. The materials
// it changes are copied first, as every clone shares them.
export async function wear(ship: THREE.Object3D, url: string, renderer: THREE.WebGLRenderer): Promise<THREE.Object3D> {
  const load = (): Promise<THREE.Texture> => (url.includes('.ktx2') ? shared(renderer, (ktx2) => ktx2.loadAsync(url)) : new THREE.TextureLoader().loadAsync(url))
  const picture = await load().catch(() => {
    throw new Error('her marks did not load')
  })
  picture.colorSpace = THREE.SRGBColorSpace
  picture.flipY = false
  const copies = new Map<THREE.Material, THREE.Material>()
  ship.traverse((o) => {
    const mesh = o as THREE.Mesh
    const material = mesh.material as THREE.MeshStandardMaterial | undefined
    if (!mesh.isMesh || material?.name !== 'marks') return
    if (!copies.has(material)) {
      const copy = material.clone()
      if (material.map) {
        picture.anisotropy = material.map.anisotropy
        picture.wrapS = material.map.wrapS
        picture.wrapT = material.map.wrapT
      }
      copy.map = picture
      copies.set(material, copy)
    }
    mesh.material = copies.get(material)!
  })
  if (!copies.size) throw new Error('the model has no marks sheet')
  return ship
}
