// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, geodesic, type Place } from '../earth'
import { ahead, at, begin, between, clip, corner, curve, finish, into, join, length, near, out, signed, straight, turned, type Piece, type State } from './path'

const D = DEGREE
const spot = (latitude: number, longitude: number, altitude = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude })
const far = (a: Place, b: Place) => geodesic(a, b).distance
const MIDWAY = spot(28.2, -177.38)
const PLACES = [MIDWAY, spot(0, 180), spot(-45, 10), spot(71, -179.9), spot(-82, 60)]

// joined holds a run of pieces to one path: each begins where the one before ended, going the same way.
function joined(from: State | null, pieces: Piece[], slack = 0.02, bend = 0.002) {
  let last = from
  for (const piece of pieces) {
    expect(length(piece)).toBeGreaterThanOrEqual(0)
    const start = begin(piece)
    if (last) {
      expect(far(last.place, start.place)).toBeLessThan(slack)
      expect(Math.abs(signed(start.course - last.course))).toBeLessThan(bend)
    }
    last = finish(piece)
  }
  return last as State
}

describe('the shapes of a path', () => {
  it('finds a place against a line to a centimetre, however long the line or far off the place', () => {
    for (const from of PLACES)
      for (const bearing of [0.3, 2, 4.5])
        for (const [along, across] of [[0, 0], [5000, 200], [80000, -3000], [900000, 40000], [-20000, 1500]]) {
          const line = out(from, bearing, 1e6)
          const on = at(line, along)
          const place = ahead(on.place, on.course + Math.PI / 2, across)
          const n = near(line, place)
          expect(Math.abs(n.along - along)).toBeLessThan(0.02)
          expect(Math.abs(Math.abs(n.across) - Math.abs(across))).toBeLessThan(Math.max(0.02, Math.abs(across) * 0.003)) // the sphere's length for the ellipsoid's
          if (across) expect(Math.sign(n.across)).toBe(Math.sign(across))
        }
  })

  it('measures a line from its own beginning, and one that ends at a fix from before it', () => {
    const line = into(MIDWAY, 1.1, 20000)
    expect(length(line)).toBe(20000)
    expect(far(finish(line).place, MIDWAY)).toBeLessThan(0.001)
    expect(Math.abs(signed(finish(line).course - 1.1))).toBeLessThan(1e-9)
    expect(near(line, MIDWAY).along).toBeCloseTo(20000, 1)
    expect(near(line, begin(line).place).along).toBeCloseTo(0, 1)
  })

  it('turns right with a positive sweep, its centre on that side, and left with a negative one', () => {
    for (const place of PLACES)
      for (const sweep of [1.2, -2.5, 3.6, -5]) {
        const from = { place, course: 0.7 }
        const arc = curve(from, sweep, 1500)
        joined(from, [arc])
        expect(Math.abs(signed(finish(arc).course - 0.7 - sweep))).toBeLessThan(0.003) // meridians close together toward a pole
        const outside = near(arc, ahead(at(arc, 1000).place, at(arc, 1000).course - Math.sign(sweep) * (Math.PI / 2), 100))
        expect(Math.sign(outside.across)).toBe(-Math.sign(sweep))
        expect(Math.abs(outside.across)).toBeCloseTo(100, 0)
        expect(outside.along).toBeCloseTo(1000, 0)
      }
  })

  it('counts a place before an arc as before it, and one past its end as past', () => {
    const arc = curve({ place: MIDWAY, course: 0 }, Math.PI / 2, 2000)
    expect(near(arc, destination(MIDWAY, Math.PI, 300)).along).toBeLessThan(0)
    expect(near(arc, ahead(finish(arc).place, finish(arc).course, 300)).along).toBeGreaterThan(length(arc))
  })

  it('clips either end of a piece', () => {
    for (const piece of [out(MIDWAY, 1, 5000), curve({ place: MIDWAY, course: 1 }, -2, 3000)]) {
      const cut = clip(piece, 400, 900)
      expect(length(cut)).toBeCloseTo(length(piece) - 1300, 3)
      expect(far(begin(cut).place, at(piece, 400).place)).toBeLessThan(0.01)
      expect(far(finish(cut).place, at(piece, length(piece) - 900).place)).toBeLessThan(0.01)
    }
  })

  it('turns toward a place and runs to it, the shorter way or the way it is told', () => {
    for (const place of PLACES)
      for (let k = 0; k < 24; k++)
        for (const distance of [9000, 60000, 700000]) {
          const from = { place, course: 1 }, to = destination(place, (k * Math.PI) / 12, distance)
          const pieces = straight(from, to, 1200)
          expect(far(joined(from, pieces).place, to)).toBeLessThan(0.02)
          expect(pieces.length === 1 || Math.abs((pieces[0] as { sweep: number }).sweep) < Math.PI + 0.3).toBe(true)
          for (const side of ['left', 'right'] as const) {
            const told = straight(from, to, 1200, side)
            joined(from, told)
            if (told.length > 1) expect(Math.sign((told[0] as { sweep: number }).sweep)).toBe(side === 'left' ? -1 : 1)
          }
        }
  })

  it('reaches a place inside its turn by turning away from it', () => {
    const from = { place: MIDWAY, course: 0 }
    const to = destination(MIDWAY, Math.PI / 2, 1500)
    const pieces = straight(from, to, 1200)
    expect((pieces[0] as { sweep: number }).sweep).toBeLessThan(0)
    expect(far(joined(from, pieces).place, to)).toBeLessThan(0.02)
  })

  it('joins a course from anywhere and any way round, onto the line and along it', () => {
    for (const place of PLACES) {
      const line = into(place, 2.2, 60000)
      for (const across of [0, 80, -900, 4000, -15000])
        for (let k = 0; k < 16; k++)
          for (const side of [null, 'left', 'right'] as const) {
            const on = at(line, 20000)
            const from = { place: ahead(on.place, on.course + Math.PI / 2, across), course: turned(on.course + (k * Math.PI) / 8) }
            const { pieces, along } = join(from, line, 1100, side)
            if (!pieces.length) continue
            const end = joined(from, pieces, 1.05, 0.001) // a run between the turns shorter than a metre is left out
            expect(far(end.place, ahead(line.origin, line.bearing, along))).toBeLessThan(0.05)
            expect(Math.abs(signed(end.course - near(line, end.place).course))).toBeLessThan(0.001)
            expect(Math.abs(near(line, end.place).across)).toBeLessThan(0.05)
          }
    }
  })

  it('closes on a far course at 45 degrees and on a near one more gently', () => {
    const line = into(MIDWAY, 0, 60000), on = at(line, 10000)
    const from = (across: number) => ({ place: ahead(on.place, Math.PI / 2, across), course: 0 })
    const wide = join(from(8000), line, 1000).pieces, close = join(from(200), line, 1000).pieces
    expect(wide).toHaveLength(3)
    expect((wide[0] as { sweep: number }).sweep / D).toBeCloseTo(-45, 1)
    expect(close).toHaveLength(2)
    expect(Math.abs((close[0] as { sweep: number }).sweep / D)).toBeCloseTo(Math.acos(1 - 200 / 2000) / D, 1) // two equal turns that move 200 m between them
  })

  it('begins a turn ahead of a fix and ends it past: line to line, line to arc and arc to line', () => {
    const fix = MIDWAY
    for (const angle of [-110, -60, -10, 5, 45, 90, 119]) {
      const a = into(fix, 0.5, 30000), b = out(fix, 0.5 + angle * D, 30000)
      const c = corner(a, b, 1300)!
      expect(c.before).toBeCloseTo(1300 * Math.tan((Math.abs(angle) * D) / 2), 0)
      expect(c.after).toBeCloseTo(c.before, 0)
      joined(null, [clip(a, 0, c.before), c.arc, clip(b, c.after, 0)], 0.1)
    }
    const centre = destination(fix, 0, 18520)
    const round = { kind: 'arc', centre, radius: 18520, start: geodesic(centre, fix).bearing, sweep: 1 } as const // leaves the fix going west
    const inbound = into(fix, 0, 20000), onto = corner(inbound, round, 1300)!
    joined(null, [clip(inbound, 0, onto.before), onto.arc, clip(round, onto.after, 0)], 0.1)
    const end = finish(round), away = out(end.place, end.course + Math.PI / 2, 20000)
    const off = corner(round, away, 1300)!
    joined(null, [clip(round, 0, off.before), off.arc, clip(away, off.after, 0)], 0.1)
    expect(Math.abs(off.before - off.after)).toBeGreaterThan(20) // an arc and a line are not cut alike
  })

  it('flies over a fix where a turn ahead of it has no room or is too sharp', () => {
    const a = into(MIDWAY, 0, 1000), b = out(MIDWAY, Math.PI / 2, 30000)
    expect(corner(a, b, 1300)).toBeNull()
    expect(corner(into(MIDWAY, 0, 30000), out(MIDWAY, 125 * D, 30000), 1300)).toBeNull()
    expect(corner(into(MIDWAY, 0, 30000), b, 1300, 1200)).toBeNull()
  })

  it('draws the line between two places the short way across the 180th meridian', () => {
    const line = between(spot(28, 179.5), spot(28, -179.5))
    expect(length(line)).toBeLessThan(100000)
    expect(Math.abs(Math.abs(at(line, length(line) / 2).place.longitude) - Math.PI)).toBeLessThan(1e-6)
  })
})
