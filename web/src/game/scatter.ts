// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The clouds' jitter. Each ray through a cloud starts part of a step in, and
// neighbouring rays and successive frames start at different parts, so that the
// steps average away. What is left of them takes the pattern's own shape. A
// lattice such as interleaved gradient noise averages best, but it leaves
// stripes: wherever the picture's movement keeps step with the pattern's change
// from frame to frame they add up rather than average out, and the inside of a
// cloud looked like woven cloth. This pattern has no lattice to leave.

/**
 * Every value from 0 to 1 once, in even steps, over a square of the given side
 * that repeats: values close to each other lie far apart, with no direction or
 * spacing favoured (blue noise, by Ulichney's void and cluster method).
 */
export function scatter(side: number): Float32Array {
  const count = side * side
  const order = new Float32Array(count)
  const heat = new Float64Array(count)
  const taken = new Uint8Array(count)
  const reach = 8
  const bell: number[] = []
  for (let y = -reach; y <= reach; y++)
    for (let x = -reach; x <= reach; x++)
      bell.push(Math.exp(-(x * x + y * y) / 4.5))

  // Take a cell, or give it back, and warm or cool those about it.
  const put = (at: number, sign: 1 | -1) => {
    taken[at] = sign > 0 ? 1 : 0
    const row = Math.floor(at / side)
    const column = at % side
    let k = 0
    for (let y = -reach; y <= reach; y++)
      for (let x = -reach; x <= reach; x++)
        heat[
          ((row + y + side) % side) * side + ((column + x + side) % side)
        ] += sign * bell[k++]
  }
  // The most crowded cell of those taken, or the emptiest of those free.
  const find = (want: 0 | 1) => {
    let best = -1
    for (let k = 0; k < count; k++)
      if (
        taken[k] === want &&
        (best < 0 || (want ? heat[k] > heat[best] : heat[k] < heat[best]))
      )
        best = k
    return best
  }

  // A tenth of the cells at random, moved about until they lie evenly.
  let seed = 1
  let placed = 0
  while (placed < count / 10) {
    seed = (seed * 16807) % 2147483647
    if (taken[seed % count]) continue
    put(seed % count, 1)
    placed++
  }
  for (;;) {
    const from = find(1)
    put(from, -1)
    const to = find(0)
    put(to, 1)
    if (to === from) break
  }

  // Those rank from the last that would be missed down; the rest follow, each
  // in the largest gap left.
  const held = taken.slice()
  const warm = heat.slice()
  for (let k = placed - 1; k >= 0; k--) {
    const at = find(1)
    put(at, -1)
    order[at] = k
  }
  taken.set(held)
  heat.set(warm)
  for (let k = placed; k < count; k++) {
    const at = find(0)
    put(at, 1)
    order[at] = k
  }
  return order.map((k) => (k + 0.5) / count)
}
