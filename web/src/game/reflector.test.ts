// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { VERTEX } from './ocean'
import { ball, INFLATES, Reflectors, SUNK, SWELL, WIDE, width } from './reflector'

const sea = { uniforms: Object.fromEntries(['u_displacement0', 'u_displacement1', 'u_displacement2', 'u_laid', 'u_size', 'u_mesh'].map((name) => [name, { value: name }])), middle: () => ({ x: 3, z: 4 }) }

describe('the floating decoy', () => {
  it('is a ball of twenty sides and thirty ribs, a metre across, that faces outward', () => {
    const shape = ball()
    const at = shape.getAttribute('position')
    const normal = shape.getAttribute('normal')
    expect(at.count / 3).toBe(20 + 30 * 12)
    shape.computeBoundingSphere()
    expect(shape.boundingSphere!.radius * 2).toBeCloseTo(1, 1)
    const [a, b, c] = [0, 1, 2].map(() => new THREE.Vector3())
    for (let i = 0; i < 60; i += 3) {
      ;[a, b, c].forEach((v, k) => v.fromBufferAttribute(at, i + k))
      const face = b.clone().sub(a).cross(c.clone().sub(a))
      expect(face.dot(a)).toBeGreaterThan(0)
      expect(face.dot(new THREE.Vector3().fromBufferAttribute(normal, i))).toBeGreaterThan(0)
    }
  })

  it('falls folded, and inflates once it is on the sea', () => {
    expect(width(-1)).toBe(width(0))
    expect(width(0)).toBeLessThan(1)
    expect(width(INFLATES / 2)).toBeGreaterThan(width(0))
    expect(width(INFLATES)).toBe(WIDE)
    expect(width(3600)).toBe(WIDE)
  })

  it('lies in the water by a tenth, and goes when it is told of no more', () => {
    const scene = new THREE.Scene()
    const all = new Reflectors(scene, sea)
    all.open()
    all.place({ x: 10, y: 0, z: 20 }, 600, 1)
    all.place({ x: 50, y: 7, z: 20 }, -1, 2)
    all.close()
    expect(scene.children.map((m) => m.visible)).toEqual([true, true])
    const [afloat, falling] = scene.children
    expect(afloat.position.x).toBe(10)
    expect(afloat.position.y).toBeCloseTo(WIDE * (0.5 - SUNK), 9)
    expect(falling.position.y).toBe(7)
    expect(afloat.userData.own.u_afloat.value).toBe(1)
    expect(falling.userData.own.u_afloat.value).toBeGreaterThan(0)
    expect(falling.userData.own.u_afloat.value).toBeLessThan(0.5)
    all.open()
    all.place({ x: 10, y: 0, z: 20 }, 601, 1)
    all.close()
    expect(scene.children.map((m) => m.visible)).toEqual([true, false])
  })

  it('is moved by the waves as the sea is', () => {
    const scene = new THREE.Scene()
    let lit = 0
    const plain = THREE.MeshStandardMaterial.prototype.onBeforeCompile
    THREE.MeshStandardMaterial.prototype.onBeforeCompile = () => void lit++
    const mesh = new Reflectors(scene, sea).samples() as THREE.Mesh
    const shader = { uniforms: {} as Record<string, THREE.IUniform>, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: '' }
    ;(mesh.material as THREE.Material).onBeforeCompile(shader as never, null as never)
    THREE.MeshStandardMaterial.prototype.onBeforeCompile = plain
    expect(lit).toBe(1) // the scene's light goes on first
    expect(shader.vertexShader).toContain(SWELL)
    expect(shader.vertexShader).toContain('transformed+=inverse(stands)')
    // the sea's own uniforms, so that a change of its waves reaches what floats on them
    for (const name of Object.keys(sea.uniforms)) expect(shader.uniforms[name]).toBe(sea.uniforms[name as keyof typeof sea.uniforms])
    mesh.onBeforeRender(null as never, scene, null as never, mesh.geometry, mesh.material as THREE.Material, null as never)
    expect(shader.uniforms.u_middle.value).toEqual(new THREE.Vector2(3, 4))
    // the waves read where and as finely as the sea's mesh reads them (ocean.ts)
    const [reads, spacing] = ['textureLod(map,(AT+u_laid[c])/LENGTHS[c],log2(max(2.0*u_size*gap/LENGTHS[c],1.0))).xyz', 'gap=max(u_mesh.x*ring,u_mesh.y*ring)']
    expect(VERTEX).toContain(reads.replace('AT', 'position.xz'))
    expect(SWELL).toContain(reads.replace('AT', 'at'))
    for (const text of [VERTEX, SWELL]) expect(text).toContain(spacing)
    for (const text of [VERTEX, SWELL]) expect(text.match(/cascade\(u_displacement\d/g)).toHaveLength(3)
  })
})
