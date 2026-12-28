// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Where the names of the marks on the map go, so that each can be read.

export interface Mark {
  x: number
  y: number
  half: number // half the mark's width, px
  name: string
  large: boolean // named before the others, and always
}
type Box = [left: number, top: number, right: number, bottom: number]

const RISE = 8 // px a line of the map's 10 px type stands over its baseline
const FALL = 2 // and falls below it
const GAP = 4 // px between a mark and its name

// placed is where each mark's name goes, its middle and its baseline: above,
// below, right or left of it, the first of these clear of every mark and of the
// names already placed. Where none is, a large mark's goes above it all the
// same, and any other's is left out: null.
export function placed(marks: Mark[], width: (name: string) => number): ({ x: number; y: number } | null)[] {
  const taken: Box[] = marks.map((m) => [m.x - m.half, m.y - m.half, m.x + m.half, m.y + m.half])
  const box = (x: number, y: number, wide: number): Box => [x - wide / 2, y - RISE, x + wide / 2, y + FALL]
  const clear = (a: Box) => taken.every((b) => a[2] <= b[0] || a[0] >= b[2] || a[3] <= b[1] || a[1] >= b[3])
  const out: ({ x: number; y: number } | null)[] = marks.map(() => null)
  for (const large of [true, false])
    marks.forEach((m, i) => {
      if (m.large !== large) return
      const wide = width(m.name)
      const above = { x: m.x, y: m.y - m.half - GAP }
      const beside = m.half + GAP + wide / 2
      const level = m.y + (RISE - FALL) / 2
      const places = [above, { x: m.x, y: m.y + m.half + GAP + RISE }, { x: m.x + beside, y: level }, { x: m.x - beside, y: level }]
      const at = places.find((p) => clear(box(p.x, p.y, wide))) ?? (large ? above : undefined)
      if (!at) return
      out[i] = at
      taken.push(box(at.x, at.y, wide))
    })
  return out
}
