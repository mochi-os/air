// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeAll, describe, expect, it } from 'vitest'
import type { Context } from '../../garmin/map'
import { Relief } from '../../garmin/terrain'
import type { World } from '../suite'
import { paper, place, world } from '../testing'
import { bench } from './bench'
import { scene } from './vision'

const PAD = place(28.2, -177.38), HIGH = 5 // m, an island 4 km across in the sea
let island: World
beforeAll(async () => {
  const relief = new Relief((p) => (Math.hypot(p.latitude - PAD.latitude, (p.longitude - PAD.longitude) * Math.cos(PAD.latitude)) * 6371008.8 < 2000 ? { height: HIGH, water: false } : { height: 0, water: true }))
  for (let level = 0; level < 3; level++) while (relief.fill(PAD, 30000 * 4 ** level, level, 100000));
  island = { ...(await world()), relief }
}, 60000)

// looked is the colour the outlook shows down its middle from well under the horizon to its foot, by the last shape drawn over each place, or null for the sea or land behind them all.
function looked(over: number, pitch: number): (string | null)[] {
  const b = bench(island, { place: { ...PAD, altitude: HIGH + over }, pitch, heading: 0.3, speed: 0, grounded: true }), shapes: { colour: string; points: [number, number][] }[] = []
  let points: [number, number][] = []
  const plain = paper().c as unknown as Record<string, unknown>
  const c = new Proxy(plain, { get: (held, name: string) => name === 'beginPath' ? () => { points = [] } : name === 'moveTo' || name === 'lineTo' ? (x: number, y: number) => { points.push([x, y]) } : name === 'fill' ? () => { shapes.push({ colour: String(held.fillStyle), points }) } : held[name] })
  scene(c as unknown as Context, b.k, b.s, island, 246, 206, 573, { headings: false, signs: false, wide: 512, high: 768 })
  const inside = (p: [number, number][], x: number, y: number) => p.reduce((odd, [ax, ay], i) => { const [bx, by] = p[(i + 1) % p.length]; return ay > y !== by > y && x < ax + ((y - ay) * (bx - ax)) / (by - ay) ? !odd : odd }, false)
  return [320, 400, 500, 600, 700, 760].map((y) => shapes.reduce<string | null>((last, s) => (inside(s.points, 246.3, y) ? s.colour : last), null))
}

describe('the outlook', () => {
  it('shows the ground it stands on down to the foot of the picture, on an island in the sea', () => {
    for (const over of [1.5, 0, -2, 4, 20, 100]) for (const pitch of [0, -0.1, 0.1]) expect(looked(over, pitch).filter((colour) => colour === null || colour === '#0a1c96').length, `sea seen from ${over} m over it, pitched ${pitch}`).toBe(0)
  })
})
