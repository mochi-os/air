// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A ship so far off that she is a speck: some twenty pixels long, and still drawn
// in the hundreds of thousands of triangles of her distant model, most of them
// far smaller than a pixel. speck merges all the corners of a shape that fall in
// one cell of a grid, and drops every triangle that has none of its own left.
// The cells are a fraction of a pixel at the size she is drawn so (SPECK).

import * as THREE from 'three'

// SPECK is the grid's cells along a ship's length.
export const SPECK = 128

// The six ways a side can face, so that a deck and the hull below its edge keep
// their own light and paint where they share a corner.
const WAYS = 6
const STEP = 20000 // triangles between two rests

// speck answers a shape drawn in fewer triangles, on a grid of `cell`, in the
// shape's own units along each axis. It rests every STEP triangles, for a flight
// under way to take a few of them a frame.
export function* speck(shape: THREE.BufferGeometry, cell: THREE.Vector3): Generator<undefined, THREE.BufferGeometry> {
  const { position, color } = shape.attributes
  const count = position.count, index = shape.index, corners = index ? index.count : count, sizes = color ? color.itemSize : 0
  // a packed model's paint may share its array with other things (an interleaved attribute), which reads by name alone
  const tint = (i: number, j: number) => (j === 0 ? color.getX(i) : j === 1 ? color.getY(i) : j === 2 ? color.getZ(i) : color.getW(i))
  const box = new THREE.Box3()
  const place = new Float32Array(count * 3)
  for (let i = 0; i < count; i++) {
    const x = (place[3 * i] = position.getX(i)), y = (place[3 * i + 1] = position.getY(i)), z = (place[3 * i + 2] = position.getZ(i))
    box.min.x = Math.min(box.min.x, x); box.min.y = Math.min(box.min.y, y); box.min.z = Math.min(box.min.z, z)
    box.max.x = Math.max(box.max.x, x); box.max.y = Math.max(box.max.y, y); box.max.z = Math.max(box.max.z, z)
  }
  yield
  // each corner's cell, numbered as they are met
  const across = Math.floor((box.max.x - box.min.x) / cell.x) + 1, up = Math.floor((box.max.y - box.min.y) / cell.y) + 1
  const cells = new Map<number, number>(), of = new Uint32Array(count)
  for (let i = 0; i < count; i++) {
    const at = Math.floor((place[3 * i] - box.min.x) / cell.x) + across * (Math.floor((place[3 * i + 1] - box.min.y) / cell.y) + up * Math.floor((place[3 * i + 2] - box.min.z) / cell.z))
    let own = cells.get(at)
    if (own === undefined) cells.set(at, (own = cells.size))
    of[i] = own
  }
  yield
  // where each cell's corners lie on the whole, by the area of the sides that meet there; and how each of
  // the ways its sides face is turned and painted
  const n = cells.size, middle = new Float64Array(n * 4), turned = new Float64Array(n * WAYS * 3), paint = new Float64Array(n * WAYS * (sizes + 1))
  const kept: number[] = [], seen = new Set<number>()
  for (let k = 0, triangle = 0; k + 2 < corners; k += 3, triangle++) {
    if (triangle % STEP === STEP - 1) yield
    const a = index ? index.getX(k) : k, b = index ? index.getX(k + 1) : k + 1, c = index ? index.getX(k + 2) : k + 2
    const ux = place[3 * b] - place[3 * a], uy = place[3 * b + 1] - place[3 * a + 1], uz = place[3 * b + 2] - place[3 * a + 2]
    const vx = place[3 * c] - place[3 * a], vy = place[3 * c + 1] - place[3 * a + 1], vz = place[3 * c + 2] - place[3 * a + 2]
    const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, area = Math.sqrt(x * x + y * y + z * z)
    if (!(area > 0)) continue
    const [ax, ay, az] = [Math.abs(x), Math.abs(y), Math.abs(z)]
    const way = ax >= ay && ax >= az ? (x > 0 ? 0 : 1) : ay >= az ? (y > 0 ? 2 : 3) : z > 0 ? 4 : 5
    for (const i of [a, b, c]) {
      const own = of[i], side = own * WAYS + way, q = side * (sizes + 1)
      middle[4 * own] += area * place[3 * i]; middle[4 * own + 1] += area * place[3 * i + 1]; middle[4 * own + 2] += area * place[3 * i + 2]; middle[4 * own + 3] += area
      turned[3 * side] += x; turned[3 * side + 1] += y; turned[3 * side + 2] += z
      for (let j = 0; j < sizes; j++) paint[q + j] += area * tint(i, j)
      paint[q + sizes] += area
    }
    const [p, q, r] = [of[a], of[b], of[c]]
    if (p === q || q === r || r === p) continue
    // the same side laid again by the parts that share these cells is drawn once
    const least = Math.min(p, q, r), [i, j, l] = p === least ? [p, q, r] : q === least ? [q, r, p] : [r, p, q]
    const own = ((i * n + j) * n + l) * WAYS + way
    if (seen.has(own)) continue
    if (n < 1e5) seen.add(own) // past that the sum is no longer exact
    kept.push(p * WAYS + way, q * WAYS + way, r * WAYS + way)
  }
  yield
  const corner = new Map<number, number>(), order: number[] = []
  const laid = new Uint32Array(kept.length)
  for (let k = 0; k < kept.length; k++) {
    let own = corner.get(kept[k])
    if (own === undefined) { corner.set(kept[k], (own = order.length)); order.push(kept[k]) }
    laid[k] = own
  }
  const at = new Float32Array(order.length * 3), normal = new Float32Array(order.length * 3), shade = new Float32Array(order.length * sizes)
  order.forEach((side, k) => {
    const own = Math.floor(side / WAYS), weight = middle[4 * own + 3], q = side * (sizes + 1)
    const long = Math.hypot(turned[3 * side], turned[3 * side + 1], turned[3 * side + 2]) || 1
    for (let j = 0; j < 3; j++) {
      at[3 * k + j] = middle[4 * own + j] / weight
      normal[3 * k + j] = turned[3 * side + j] / long
    }
    for (let j = 0; j < sizes; j++) shade[sizes * k + j] = paint[q + j] / paint[q + sizes]
  })
  const out = new THREE.BufferGeometry()
  out.setAttribute('position', new THREE.BufferAttribute(at, 3))
  out.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
  if (sizes) out.setAttribute('color', new THREE.BufferAttribute(shade, sizes))
  out.setIndex(new THREE.BufferAttribute(order.length > 65535 ? laid : new Uint16Array(laid), 1))
  out.computeBoundingSphere()
  return out
}
