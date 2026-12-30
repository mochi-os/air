// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { cloud_patterns, foam_pattern, rehearse } from './patterns'

// A renderer that notes what it is asked to draw, and to what.
type Drawn = { size: number; layer?: number; volume: boolean; kind: object; program: string; mode?: number; z?: number }
function stand() {
  const drawn: Drawn[] = []
  const compiled: { target: object; program: string }[] = []
  let target: THREE.WebGLRenderTarget | null = null
  let layer: number | undefined
  const state = { lost: false, disposed: false, waits: 0 }
  const kind = (t: THREE.WebGLRenderTarget) => ({ space: t.texture.colorSpace, type: t.texture.type, format: t.texture.format, samples: t.samples })
  const of = (scene: THREE.Scene) => (scene.children[0] as THREE.Mesh).material as THREE.ShaderMaterial
  const program = (m: THREE.ShaderMaterial) => JSON.stringify([m.vertexShader, m.fragmentShader, m.glslVersion, m.defines])
  const renderer = {
    capabilities: { getMaxAnisotropy: () => 16 },
    getRenderTarget: () => target,
    setRenderTarget: (to: THREE.WebGLRenderTarget | null, at?: number) => ([target, layer] = [to, at]),
    render: (scene: THREE.Scene) => {
      const m = of(scene)
      drawn.push({ size: target!.width, layer, volume: 'isWebGL3DRenderTarget' in target!, kind: kind(target!), program: program(m), mode: m.uniforms.uMode?.value, z: m.uniforms.uZ?.value })
    },
    compile: (scene: THREE.Scene) => compiled.push({ target: kind(target!), program: program(of(scene)) }),
    getContext: () => ({ fenceSync: () => ({}), flush() {}, isContextLost: () => false, getSyncParameter: () => (++state.waits % 2 ? 0 : 1), SIGNALED: 1 }),
    forceContextLoss: () => (state.lost = true),
    dispose: () => (state.disposed = true),
  }
  return { renderer: renderer as unknown as THREE.WebGLRenderer, drawn, compiled, state, target: () => target }
}

describe('the patterns drawn once for a flight', () => {
  const game = stand()
  const clouds = cloud_patterns(game.renderer)
  const slices = game.drawn.splice(0)
  const foam = foam_pattern(game.renderer)

  it('are the clouds’ three, each a slice at a time through its middle', () => {
    expect(clouds.map((t) => (t.image as { width: number; depth: number }).depth)).toEqual([128, 64, 64])
    for (const t of clouds) expect([t.wrapS, t.wrapT, (t as THREE.Data3DTexture).wrapR, t.minFilter, t.magFilter]).toEqual([THREE.RepeatWrapping, THREE.RepeatWrapping, THREE.RepeatWrapping, THREE.LinearFilter, THREE.LinearFilter])
    const want = [128, 64, 64].flatMap((size, mode) => Array.from({ length: size }, (_, layer) => ({ size, layer, mode, z: (layer + 0.5) / size })))
    expect(slices.map(({ size, layer, mode, z }) => ({ size, layer, mode, z }))).toEqual(want)
    const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    expect(source).toMatch(/\[cloud_mat\.uniforms\.tNoise\.value,cloud_mat\.uniforms\.tDetail\.value,trail_air\.tSmooth\.value\]=cloud_patterns\(renderer\);/)
  })

  it('and the foam’s, a tiling sheet, with what was being drawn to left as it was', () => {
    expect(game.drawn).toHaveLength(1)
    expect(game.drawn[0]).toMatchObject({ size: 1024, volume: false })
    expect([foam.wrapS, foam.wrapT, foam.generateMipmaps, foam.anisotropy]).toEqual([THREE.RepeatWrapping, THREE.RepeatWrapping, true, 2])
    expect(game.target()).toBeNull()
  })

  // The browser finds the program again only if it is the same to the letter, which three makes it by the material
  // and the kind of target it draws to.
  it('are rehearsed in the menu once, small, with the programs the flight draws them with', async () => {
    const menu = stand()
    await rehearse(() => menu.renderer)
    const looks = ({ program, kind, volume }: Drawn) => ({ program, kind, volume })
    expect(menu.drawn.map(looks)).toEqual([slices[0], game.drawn[0]].map(looks))
    expect(menu.compiled).toEqual(menu.drawn.map(({ kind, program }) => ({ target: kind, program })))
    for (const { size } of menu.drawn) expect(size).toBeLessThanOrEqual(4)
    expect(menu.state).toMatchObject({ lost: true, disposed: true })
    await rehearse(() => {
      throw new Error('again')
    })
  })
})
