// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { type Lit, Shade } from './shade'

describe('the shadows a map throws', () => {
  // A chip handed anything but a compared depth picture where the shader reads
  // one draws nothing: with the Shadows setting off, Midway had no land.
  it('hand a material a compared depth picture before any is drawn, and with the shadows off', () => {
    const shade = new Shade()
    const shader: Lit = { uniforms: {}, fragmentShader: 'void main() {\ndirectLight.color*=shadow_beam;\n}' }
    shade.stand(new THREE.BufferGeometry(), [[0, 5, 0]])
    shade.compile(shader)
    const usable = () => {
      for (const map of ['shade_map', 'apron_map']) {
        const given = shader.uniforms[map].value as THREE.DepthTexture | null
        expect([given?.isDepthTexture, given?.compareFunction, (given?.version ?? 0) > 0]).toEqual([true, THREE.LessEqualCompare, true])
      }
    }
    usable()
    shade.follow({} as THREE.WebGLRenderer, new THREE.Vector3(0, 1, 0), new THREE.Matrix4(), false)
    usable()
    expect(shader.uniforms.shade_on.value).toBe(0)
    expect(shader.uniforms.apron_on.value).toBe(0)
  })

  // An aircraft that parked in a flight held it while the program that draws many as one was made.
  it('give what their pictures of many laid as one are drawn with, to be made ahead', () => {
    const shade = new Shade(), sample = shade.samples() as THREE.InstancedMesh, worn: THREE.Material[] = []
    shade.park([new THREE.InstancedMesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial(), 2)], [[0, 5, 0]])
    const renderer = { autoClear: true, getRenderTarget: () => null, setRenderTarget() {}, clear() {}, render: (scene: THREE.Scene) => { if (scene.children.length) worn.push(scene.overrideMaterial!) } } as unknown as THREE.WebGLRenderer
    shade.follow(renderer, new THREE.Vector3(0, 1, 0), new THREE.Matrix4(), true)
    expect(worn).toEqual([sample.material])
    expect(sample.isInstancedMesh).toBe(true)
  })

  it('read the apron for the land and the buildings, and not for a tree', () => {
    const compiled = (lift?: number) => {
      const shader: Lit = { uniforms: {}, fragmentShader: 'void main() {\ndirectLight.color*=shadow_beam;\n}' }
      new Shade().compile(shader, lift)
      return shader
    }
    expect(compiled().fragmentShader).toContain('apron_lit(world,n)')
    expect(Object.keys(compiled().uniforms)).toContain('apron_matrix')
    expect(compiled(9).fragmentShader).not.toContain('apron')
    expect(Object.keys(compiled(9).uniforms)).not.toContain('apron_map')
  })
})
