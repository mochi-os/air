// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { SHIPS } from './fleet'
import { carried, climb, FULL, FUNNELS, haze, KINDS, load, NEAR, Shimmer, type Haze } from './funnel'
import { kit } from './kit'

const steaming =
  (speed: number) =>
  (time: number, at: [number, number, number]): [number, number, number] => [at[0] + speed * time, at[1], at[2]]
const breath = (model: string, speed: number, time: number, detail = 1, mouth = 0): Haze[] => {
  const out: Haze[] = []
  haze(FUNNELS[model].drive, FUNNELS[model].mouths[mouth], 3, load(speed), time, steaming(speed), { x: -6, z: 4 }, detail, out)
  return out
}
const hidden = (puffs: Haze[]) => puffs.reduce((sum, p) => sum + p.alpha, 0)
// how thick the plume is so far along it, seen from the side: each breath half as thick half its breadth from its middle
const through = (puffs: Haze[], at: Haze) => puffs.reduce((sum, p) => sum + p.alpha * Math.exp(-2.77 * (Math.hypot(p.x - at.x, p.z - at.z) / p.wide) ** 2), 0)

describe('the funnels', () => {
  it('has every ship at sea but the Ford, each mouth on her', () => {
    expect([...new Set(SHIPS.map((v) => v.model))].filter((model) => !FUNNELS[model])).toEqual(['ford'])
    for (const v of SHIPS)
      for (const mouth of FUNNELS[v.model]?.mouths ?? [])
        for (const at of [mouth.from, mouth.to]) {
          const waterline = kit(v.key)!.waterline!
          expect(at[0]).toBeGreaterThan(waterline.stern)
          expect(at[0]).toBeLessThan(waterline.stem)
          expect(at[1]).toBeGreaterThan(10)
        }
  })

  it('lays the same haze at the same time, and each breath moves on without a jump', () => {
    expect(breath('fujian', FULL, 100.3)).toEqual(breath('fujian', FULL, 100.3))
    const [a, b] = [breath('fujian', FULL, 100.31), breath('fujian', FULL, 100.33)]
    for (const p of a.slice(1, -1)) {
      const nearest = Math.min(...b.map((q) => Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z)))
      expect(nearest).toBeLessThan(1)
    }
  })

  it('leaves the mouth, climbs, and is gone with the wind before it ends', () => {
    const [mouth, at] = [FUNNELS.fujian.mouths[0], steaming(FULL)(50.01, [0, 0, 0])]
    const puffs = breath('fujian', FULL, 50.01)
    const newest = puffs[puffs.length - 1]
    expect(newest.gone).toBeLessThan(0.02)
    expect(Math.hypot(newest.x - at[0] - mouth.from[0], newest.y - mouth.from[1], newest.z - mouth.from[2])).toBeLessThan(12)
    expect(puffs[0].y).toBeGreaterThan(newest.y + 20)
    expect(puffs[0].alpha).toBeLessThan(0.05 * newest.alpha + 0.002)
    expect(climb(0)).toBe(0)
    expect(carried(0)).toBe(0)
  })

  it('is thicker the harder she is driven, and a gas turbine is fainter than boilers', () => {
    expect(load(0)).toBe(0)
    expect(load(FULL)).toBe(1)
    expect(load(2 * FULL)).toBe(1)
    expect(hidden(breath('fujian', FULL, 80))).toBeGreaterThan(3 * hidden(breath('fujian', 2.6, 80)))
    expect(KINDS.turbine.full).toBeLessThan(0.3 * KINDS.boiler.full)
  })

  it('is one plume, as thick at every detail and with no gaps along it', () => {
    const along = [1, 0.8, 0.4, 0.2].map((detail) => {
      const puffs = breath('fujian', FULL, 80, detail)
      const thick = puffs.filter((p) => p.gone > 0.1 && p.gone < 0.4).map((p) => through(puffs, p))
      thick.slice(1).forEach((t, k) => expect(Math.abs(t / thick[k] - 1)).toBeLessThan(0.35)) // thinning steadily, with no knots
      return thick.reduce((sum, t) => sum + t, 0) / thick.length
    })
    expect(Math.max(...along) / Math.min(...along)).toBeLessThan(1.25)
    expect(along[0]).toBeGreaterThan(0.1)
    expect(along[0]).toBeLessThan(KINDS.boiler.full)
  })

  it('reaches across from one breath to the next at every detail', () => {
    for (const detail of [0.2, 0.4, 1])
      for (const speed of [0, FULL]) {
        const puffs = breath('burke', speed, 60.2, detail).filter((p) => p.gone > 0.15)
        puffs.slice(1).forEach((p, k) => expect(Math.hypot(p.x - puffs[k].x, p.z - puffs[k].z)).toBeLessThan(1.5 * p.wide))
      }
  })
})

describe('the shimmer', () => {
  const view = new THREE.PerspectiveCamera(60, 2, 0.5, 5000)
  view.position.set(0, 40, 200)
  view.updateMatrixWorld()
  const drawn = (at: [number, number, number], picture: THREE.WebGLRenderTarget | null = null) => {
    const seen = { copies: [] as number[][], made: [] as number[][], reads: [] as number[][], renders: 0, merges: [] as number[][] }
    const renderer = {
      autoClear: true,
      copyFramebufferToTexture: (corner: THREE.Vector2, copy: THREE.Texture) => seen.copies.push([corner.x, corner.y, copy.image.width, copy.image.height]),
      initTexture: (copy: THREE.Texture) => seen.made.push([copy.image.width, copy.image.height]),
      render: (scene: THREE.Scene) => {
        const u = ((scene.children[0] as THREE.Mesh).material as THREE.ShaderMaterial).uniforms
        seen.renders++
        seen.reads.push([...u.u_ends.value.toArray(), ...u.u_corner.value.toArray(), ...u.u_size.value.toArray(), u.u_frame.value.image.width])
      },
    } as unknown as THREE.WebGLRenderer
    const shimmer = new Shimmer()
    shimmer.add(FUNNELS.wales.mouths[0], at, { x: -15, z: 0 }, 1, view.position)
    shimmer.draw(renderer, view, 10, 3840, 1920, picture && { picture, merge: (low?: THREE.Vector2, high?: THREE.Vector2) => seen.merges.push([seen.renders, ...low!.toArray(), ...high!.toArray()]) })
    return seen
  }

  it('copies only the part of the frame it stands in, and reads a picture without a copy', () => {
    const { copies, made, reads, renders } = drawn([0, 38, -200])
    expect(renders).toBe(1)
    expect(copies).toHaveLength(1)
    const [x, y, wide, tall] = copies[0]
    expect(copies[0].every(Number.isInteger)).toBe(true)
    expect(Math.max(wide, tall)).toBeLessThan(400)
    expect(x).toBeGreaterThan(1920 - 400) // about the mouth, in the middle of the view
    expect(x + wide).toBeLessThan(1920 + 400)
    expect(made).toEqual([[1024, 1024]]) // the copy's own size, whatever part of it is filled
    expect(reads).toEqual([[x + 0.5, y + 0.5, x + wide - 0.5, y + tall - 0.5, x, y, 1024, 1024, 1024]]) // and nothing read beyond that part
    const merged = drawn([0, 38, -200], new THREE.WebGLRenderTarget(3840, 1920))
    expect(merged.copies).toEqual([])
    expect(merged.merges).toEqual([[0, x, y, x + wide, y + tall]]) // merged once, before it is read
    expect(merged.reads).toEqual([[x + 0.5, y + 0.5, x + wide - 0.5, y + tall - 0.5, 0, 0, 3840, 1920, 3840]])
    expect(drawn([0, 38, 400], new THREE.WebGLRenderTarget(3840, 1920)).merges).toEqual([]) // nothing to draw: nothing merged
  })

  it('draws nothing of a funnel far off or behind the eye', () => {
    expect(drawn([0, 38, 200 - NEAR - 10]).renders).toBe(0)
    expect(drawn([0, 38, 400]).renders).toBe(0)
  })

  it('copies no more than it stands in where that is past the small copy', () => {
    const { copies, made, reads } = drawn([0, 38, 178])
    expect(made).toEqual([[3840, 1920]])
    const [x, y, wide, tall] = copies[0]
    expect(Math.max(wide, tall)).toBeGreaterThan(1024)
    expect(wide * tall).toBeLessThan(0.7 * 3840 * 1920)
    expect(reads[0]).toEqual([x + 0.5, y + 0.5, x + wide - 0.5, y + tall - 0.5, x, y, 3840, 1920, 3840])
  })

  it('copies up to the edges of the screen and none of what lies off it', () => {
    const [x, y, wide, tall] = drawn([25, 26, 178]).copies[0] // over the bottom right corner
    expect([x + wide, y]).toEqual([3840, 0])
    const [left, bottom, , high] = drawn([-22, 50, 178]).copies[0] // and the top left
    expect([left, bottom + high]).toEqual([0, 1920])
    expect(x).toBeGreaterThan(1920)
    expect(tall).toBeLessThan(1920)
  })

  it('reads the frame no further than the part of it that is copied, in both its shaders', () => {
    const shaders: string[] = []
    new Shimmer().scene.traverse((o) => {
      const m = (o as THREE.Mesh).material as THREE.ShaderMaterial | undefined
      if (m) shaders.push(m.fragmentShader)
    })
    expect(shaders).toHaveLength(3)
    for (const shader of shaders) expect(shader).toMatch(/texture2D\(u_frame,\(clamp\(gl_FragCoord\.xy\+push,u_ends\.xy,u_ends\.zw\)-u_corner\)\/u_size\)/)
  })
})
