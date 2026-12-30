// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { describe, expect, it } from 'vitest'
import { speck } from './speck'

function whole(work: ReturnType<typeof speck>): { shape: THREE.BufferGeometry; rests: number } {
  for (let rests = 0; ; rests++) {
    const { done, value } = work.next()
    if (done) return { shape: value, rests }
  }
}
const triangles = (g: THREE.BufferGeometry) => (g.index ? g.index.count : g.attributes.position.count) / 3
// a hull 100 m long in half-metre squares, its deck painted dark and its sides light, the corners' colours in four parts as a far model's are
function hull(): THREE.BufferGeometry {
  const g = new THREE.BoxGeometry(100, 12, 20, 200, 24, 40), n = g.attributes.position.count, paint = new Uint8Array(n * 4)
  for (let i = 0; i < n; i++) paint.set(g.attributes.normal.getY(i) > 0.5 ? [51, 51, 51, 255] : [204, 204, 204, 153], 4 * i)
  g.deleteAttribute('uv')
  g.setAttribute('color', new THREE.BufferAttribute(paint, 4, true))
  return g
}
const CELL = new THREE.Vector3(2.3, 2.3, 2.3)

describe('speck', () => {
  it('draws a hull in a small part of its triangles, no corner moved by more than a cell, and closed as it was', () => {
    const g = hull(), { shape } = whole(speck(g, CELL)), at = shape.attributes.position
    expect(triangles(shape)).toBeLessThan(triangles(g) / 15)
    expect(triangles(shape)).toBeGreaterThan(500)
    shape.computeBoundingBox()
    g.computeBoundingBox()
    for (const end of ['min', 'max'] as const) for (const axis of ['x', 'y', 'z'] as const) expect(Math.abs(shape.boundingBox![end][axis] - g.boundingBox![end][axis])).toBeLessThan(2.3)
    // every edge has one side to its left and one to its right
    const edges = new Map<string, number>(), key = (i: number) => [at.getX(i), at.getY(i), at.getZ(i)].map((v) => v.toFixed(3)).join()
    for (let k = 0; k < shape.index!.count; k += 3)
      for (let e = 0; e < 3; e++) {
        const [p, q] = [key(shape.index!.getX(k + e)), key(shape.index!.getX(k + ((e + 1) % 3)))]
        edges.set(`${p} ${q}`, (edges.get(`${p} ${q}`) ?? 0) + 1)
      }
    for (const [edge, n] of edges) expect(edges.get(edge.split(' ').reverse().join(' ')), edge).toBe(n)
  })

  it('keeps the way each side faces, and its own paint where the deck meets the sides', () => {
    const { shape } = whole(speck(hull(), CELL)), { normal, color, position } = shape.attributes
    let deck = 0, sides = 0
    for (let i = 0; i < normal.count; i++) {
      const up = normal.getY(i) > 0.9
      if (up) deck++
      else sides++
      const [shade, open] = up ? [0.2, 1] : [0.8, 0.6]
      expect(color.getX(i)).toBeCloseTo(shade, 2)
      expect(color.getW(i)).toBeCloseTo(open, 2)
      // outwards
      expect(normal.getX(i) * position.getX(i) + normal.getY(i) * position.getY(i) + normal.getZ(i) * position.getZ(i)).toBeGreaterThan(0)
    }
    expect(deck).toBeGreaterThan(100)
    expect(sides).toBeGreaterThan(100)
  })

  it('reads paint that shares its array with a gap, as a packed ship\'s three parts do', () => {
    const plain = hull(), packed = hull(), paint = plain.attributes.color, n = paint.count, array = new Uint8Array(n * 4)
    for (let i = 0; i < n; i++) array.set([paint.getX(i) * 255, paint.getY(i) * 255, paint.getZ(i) * 255, 7], 4 * i)
    packed.setAttribute('color', new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(array, 4), 3, 0, true))
    const [want, got] = [whole(speck(plain, CELL)).shape.attributes.color, whole(speck(packed, CELL)).shape.attributes.color]
    expect([got.itemSize, got.count]).toEqual([3, want.count])
    for (let i = 0; i < got.count; i += 7) expect([got.getX(i), got.getY(i), got.getZ(i)]).toEqual([want.getX(i), want.getY(i), want.getZ(i)].map((v) => expect.closeTo(v, 5)))
  })

  it('drops what is finer than a cell, and lays a side that parts share once', () => {
    const aerial = new THREE.BoxGeometry(0.1, 0.4, 0.1).translate(0.3, 7, 0.2), g = hull()
    aerial.deleteAttribute('uv')
    aerial.setAttribute('color', new THREE.BufferAttribute(new Uint8Array(24 * 4).fill(255), 4, true))
    const plain = triangles(whole(speck(g, CELL)).shape)
    // the same hull twice over, and the aerial on it
    expect(triangles(whole(speck(mergeGeometries([g, g.clone(), aerial]), CELL)).shape)).toBeLessThan(plain * 1.05)
  })

  it('measures a cell along each axis in the shape\'s own units, as a model packed into whole numbers has them', () => {
    const g = hull(), at = g.attributes.position, packed = new Uint16Array(at.count * 3)
    for (let i = 0; i < at.count; i++) packed.set([(at.getX(i) + 50) * 100, (at.getY(i) + 6) * 100, (at.getZ(i) + 10) * 100], 3 * i)
    const same = whole(speck(g, CELL)).shape
    g.setAttribute('position', new THREE.BufferAttribute(packed, 3))
    const shape = whole(speck(g, CELL.clone().multiplyScalar(100))).shape
    expect(Math.abs(triangles(shape) / triangles(same) - 1)).toBeLessThan(0.02)
    expect(shape.attributes.position.getX(0) / 100 - 50).toBeCloseTo(same.attributes.position.getX(0), 1)
  })

  it('rests as it goes, so that a flight under way can take it a little at a time', () => {
    const g = hull(), { rests } = whole(speck(g, CELL))
    expect(triangles(g)).toBeGreaterThan(20000)
    expect(rests).toBeGreaterThanOrEqual(3 + Math.floor(triangles(g) / 20000))
  })
})
