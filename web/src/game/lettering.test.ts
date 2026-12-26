// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { GLYPHS, HIGH, fitted, letter, long } from './lettering'
import { LONGEST } from './registration'

describe('a registration on a face', () => {
  it('lies at full size until it runs out of room, then just fits', () => {
    expect(fitted('M-OCHI', 4.75).size).toBe(1)
    const long = fitted('W'.repeat(LONGEST), 4.75)
    expect(long.size).toBeLessThan(0.5)
    expect(long.width * long.size).toBeCloseTo(4.75, 6)
  })
})

describe('the letters', () => {
  it('has every one a registration may hold', () => {
    for (const ch of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-') expect(GLYPHS[ch], ch).toBeDefined()
  })

  it('keeps to the proportions of registration marks', () => {
    for (const [ch, [wide]] of Object.entries(GLYPHS)) {
      if (!'I1MW'.includes(ch)) expect(wide / HIGH, ch).toBeCloseTo(2 / 3, 6)
      expect(wide, ch).toBeLessThanOrEqual(HIGH)
    }
    expect(GLYPHS.I[0] / HIGH).toBeCloseTo(1 / 6, 6)
    expect(long('OC') - 2 * long('O')).toBeCloseTo(long('O') / 4, 6)
  })

  it('rounds no corner past the middle of what it joins', () => {
    for (const [ch, [, ...lines]] of Object.entries(GLYPHS)) {
      for (const line of lines) {
        const reach = line.map(([x, y, round = 0], i) => {
          if (!round) return 0
          const a = Math.atan2(line[i - 1][1] - y, line[i - 1][0] - x), b = Math.atan2(line[i + 1][1] - y, line[i + 1][0] - x)
          return round / Math.tan(Math.acos(Math.cos(a - b)) / 2)
        })
        for (let i = 1; i < line.length; i++) {
          const run = Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1])
          expect(reach[i - 1] + reach[i], `${ch} corner ${i}`).toBeLessThanOrEqual(run + 1e-9)
        }
      }
    }
  })
})

describe('letter', () => {
  const drawn: { width: number; height: number; lines: number }[] = []
  beforeEach(() => {
    drawn.length = 0
    vi.stubGlobal('document', {
      createElement: () => {
        const canvas = { width: 0, height: 0, lines: 0, getContext: () => pen }
        const pen = { fillRect() {}, translate() {}, scale() {}, save() {}, restore() {}, rect() {}, clip() {}, beginPath() {}, moveTo() {}, stroke() {}, lineTo: () => canvas.lines++, arcTo: () => canvas.lines++ }
        drawn.push(canvas)
        return canvas
      },
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  // a face 4.75 capitals long and 1.2 high, as the SR22's is, beside its skin
  function model() {
    const finish = new THREE.MeshStandardMaterial({ name: 'registration', transparent: true, opacity: 0, color: 0x18181b })
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 1, 1, 0], 3))
    geometry.setAttribute('uv', new THREE.Float32BufferAttribute([-2.375, -0.6, 2.375, -0.6, 2.375, 0.6], 2))
    const skin = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ name: 'paint' })), face = new THREE.Mesh(geometry, finish)
    return { root: new THREE.Group().add(skin, face), skin, face, finish }
  }

  it("shows a registration on its own face alone, and leaves the library's finish as it was", () => {
    const { root, skin, face, finish } = model(), plain = skin.material
    expect(letter(root, 'M-OCHI')).toBe(true)
    const paint = face.material as THREE.MeshStandardMaterial
    expect(skin.material).toBe(plain)
    expect([finish.opacity, finish.alphaMap]).toEqual([0, null])
    expect([paint.opacity, paint.transparent, paint.depthWrite, paint.color.getHex()]).toEqual([1, true, false, 0x18181b])
    expect(drawn).toHaveLength(1)
    expect(drawn[0].lines).toBeGreaterThan(10)
  })

  it('lays the picture about the middle of the face, a capital a capital high', () => {
    const { root, face } = model()
    letter(root, 'M-OCHI')
    const map = (face.material as THREE.MeshStandardMaterial).alphaMap!
    map.updateMatrix()
    const at = (x: number, y: number) => new THREE.Vector2(x, y).applyMatrix3(map.matrix).toArray()
    expect(at(0, 0)).toEqual([0.5, 0.5])
    const [left, foot] = at(-long('M-OCHI') / 2, -0.5), [right, top] = at(long('M-OCHI') / 2, 0.5)
    expect((right - left) * (drawn[0].width / drawn[0].height)).toBeCloseTo(long('M-OCHI') * (top - foot), 1) // undistorted
    expect(left).toBeGreaterThan(0)
    expect(at(-2.375, 0)[0]).toBeLessThan(0) // the face runs past the picture, whose edge is blank
  })

  it('puts a new one in place of the old, and lets the old go', () => {
    const { root, face } = model()
    letter(root, 'M-OCHI')
    const old = face.material as THREE.MeshStandardMaterial, gone = vi.fn()
    old.alphaMap!.addEventListener('dispose', gone)
    old.addEventListener('dispose', gone)
    letter(root, 'G-ABCD')
    expect(gone).toHaveBeenCalledTimes(2)
    expect(face.material).not.toBe(old)
  })

  it('answers that a model without a face for one took none', () => {
    const { root, face } = model()
    root.remove(face)
    expect(letter(root, 'M-OCHI')).toBe(false)
    expect(drawn).toHaveLength(0)
  })
})
