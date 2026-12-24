// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import { OUTLINES, SHARE, SQUARE, triangles, write } from './chinese'
import { fills, glyph, lay, span, strokes } from './legends'

const area = (t: number[]) => ((t[2] - t[0]) * (t[5] - t[1]) - (t[3] - t[1]) * (t[4] - t[0])) / 2

describe('the Chinese characters', () => {
  it('has every one the cockpits and their displays use', () => {
    // as tools/chinese.py gathers them
    const root = new URL('../../../', import.meta.url)
    const files = ['j20', 'j35', 'j15t'].flatMap((name) => {
      const folder = new URL(`tools/${name}/`, root)
      const made = existsSync(folder) ? readdirSync(folder).filter((f) => f === 'interior.json' || f.endsWith('.py')).map((f) => new URL(f, folder)) : []
      const drawn = readdirSync(new URL('web/src/game/', root)).filter((f) => f.startsWith(name) && f.endsWith('.ts') && !f.includes('.test.')).map((f) => new URL(`web/src/game/${f}`, root))
      return [...made, ...drawn]
    })
    const used = new Set(files.flatMap((f) => readFileSync(f, 'utf8').match(/[\u4e00-\u9fff]/g) ?? []))
    expect([...used].filter((c) => !(c in OUTLINES)).join('')).toBe('')
  })

  it('cuts each into triangles that cover what its outlines hold, holes left out', () => {
    for (const [character, rings] of Object.entries(OUTLINES)) {
      const net = rings.reduce((sum, r) => {
        let a = 0
        for (let i = 0; i < r.length; i += 2) a += r[i] * r[(i + 3) % r.length] - r[(i + 2) % r.length] * r[i + 1]
        return sum + a / 2
      }, 0)
      const covered = triangles(character).reduce((sum, t) => sum + area(t), 0)
      expect(covered / Math.abs(net), character).toBeCloseTo(1, 2)
    }
  })
})

describe('a legend in Chinese', () => {
  it('stands its squares side by side about its middle, level with the capitals', () => {
    expect(span('起落架')).toBeCloseTo(3 * SQUARE)
    expect(strokes('起落架')).toEqual([])
    const drawn = fills('起落架')
    const xs = drawn.flatMap((t) => [t[0], t[2], t[4]]), ys = drawn.flatMap((t) => [t[1], t[3], t[5]])
    expect(Math.min(...xs)).toBeGreaterThan(-1.5 * SQUARE)
    expect(Math.max(...xs)).toBeLessThan(1.5 * SQUARE)
    expect(Math.min(...ys)).toBeGreaterThan(-SQUARE / 2)
    expect(Math.max(...ys)).toBeLessThan(SQUARE / 2)
    expect((Math.min(...ys) + Math.max(...ys)) / 2).toBeCloseTo(0, 1)
  })

  it('takes digits beside them, in strokes', () => {
    expect(strokes('燃油2')).toHaveLength(strokes('2').length)
    expect(span('燃油2')).toBeCloseTo(2 * SQUARE + glyph('2').width)
  })

  it('is laid facing the pilot', () => {
    const legend = { text: '油', at: [0, 0, 0], right: [0, 0, 1], up: [0, 1, 0], height: 0.004, group: 'panel', joint: 'panel' }
    const { positions, indices } = lay([legend], () => new THREE.Vector3(), () => 0)
    const at = (i: number) => new THREE.Vector3().fromArray(positions, i * 3)
    const normal = new THREE.Vector3(0, 0, 1).cross(new THREE.Vector3(0, 1, 0)) // across × up, toward the pilot
    for (let i = 0; i < indices.length; i += 3) {
      const [a, b, c] = [at(indices[i]), at(indices[i + 1]), at(indices[i + 2])]
      expect(b.sub(a).cross(c.sub(a)).dot(normal)).toBeGreaterThan(-1e-15)
    }
    expect(indices.length).toBeGreaterThan(30)
  })
})

describe('write', () => {
  const paper = () => {
    const words: [string, number][] = [], xs: number[] = []
    const on = {
      font: '', textAlign: 'start' as CanvasTextAlign, textBaseline: 'top' as CanvasTextBaseline,
      save: () => undefined, restore: () => undefined, beginPath: () => undefined, closePath: () => undefined, fill: () => undefined,
      moveTo: (x: number) => { xs.push(x) },
      lineTo: (x: number) => { xs.push(x) },
      measureText: (t: string) => ({ width: t.length * 6 }) as TextMetrics,
      fillText: (t: string, x: number) => { words.push([t, x]) },
    }
    return { on, words, xs }
  }

  it('sets Chinese and the font’s own letters in one line', () => {
    const { on, words, xs } = paper()
    expect(write(on, '油量 42', 100, 50, 10, 'monospace')).toBeCloseTo(2 * 10 * SHARE + 18)
    expect(words).toEqual([[' 42', 100 + 2 * 10 * SHARE]])
    expect(Math.min(...xs)).toBeGreaterThanOrEqual(100)
    expect(Math.max(...xs)).toBeLessThanOrEqual(100 + 2 * 10 * SHARE)
  })

  it('ends at x where it is set to the right', () => {
    const { on, words } = paper()
    write(on, '油42', 100, 50, 10, 'monospace', 'right')
    expect(words[0][1]).toBeCloseTo(88)
  })
})
