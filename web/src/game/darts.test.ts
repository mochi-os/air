// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, it, expect } from 'vitest'
import { parseDarts, DART_STRIDE, DART_MOST } from './darts'
import { MISSILES } from './missiles'

// dart packs one record: position f32x3, velocity f32x3, shooter u8, flags
// u8, number u16 (LE), target u8 (0xff for none), which missile it is u8. A
// shooter given with RADAR is an AIM-120C's, any other an AIM-9M's.
const RADAR = 0x100
function dart(
  position: [number, number, number],
  velocity: [number, number, number],
  shooter: number,
  flags = 0,
  number = 0,
  target = 0xff,
  missile = MISSILES[shooter & RADAR ? '120c' : '9m'].number
): Uint8Array {
  const b = new Uint8Array(DART_STRIDE)
  const v = new DataView(b.buffer)
  position.forEach((n, i) => v.setFloat32(i * 4, n, true))
  velocity.forEach((n, i) => v.setFloat32(12 + i * 4, n, true))
  v.setUint8(24, shooter & 0xff)
  v.setUint8(25, flags)
  v.setUint16(26, number, true)
  v.setUint8(28, target)
  v.setUint8(29, missile)
  return b
}

function concat(list: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(list.length * DART_STRIDE)
  list.forEach((d, i) => out.set(d, i * DART_STRIDE))
  return out
}

describe('parseDarts', () => {
  it('tells a ship that fired a round from a jet in a slot', () => {
    const out = parseDarts(concat([dart([1, 2, 3], [4, 5, 6], 0x80 | 3), dart([1, 2, 3], [4, 5, 6], 127), dart([1, 2, 3], [4, 5, 6], 5, 2)]))
    expect(out.map((d) => [d.shooter, d.ship])).toEqual([[-1, 3], [127, -1], [-1, -1]])
  })

  it('decodes well-formed darts', () => {
    const out = parseDarts(
      concat([dart([1, 2, 3], [4, 5, 6], 7), dart([8, 9, 10], [11, 12, 13], 2)])
    )
    expect(out).toEqual([
      {
        position: [1, 2, 3],
        velocity: [4, 5, 6],
        shooter: 7,
        ship: -1,
        store: '9m',
        radar: false,
        burning: false,
        sustaining: false,
        number: 0,
        target: -1,
        seeker: 0,
        chaff: false,
        reason: '',
        spent: false,
        stale: false,
      },
      {
        position: [8, 9, 10],
        velocity: [11, 12, 13],
        shooter: 2,
        ship: -1,
        store: '9m',
        radar: false,
        burning: false,
        sustaining: false,
        number: 0,
        target: -1,
        seeker: 0,
        chaff: false,
        reason: '',
        spent: false,
        stale: false,
      },
    ])
  })

  it("reads the round's own number, which names its RWR symbol (#253)", () => {
    const out = parseDarts(concat([dart([1, 2, 3], [4, 5, 6], 7 | RADAR, 1, 4471), dart([8, 9, 10], [11, 12, 13], 2, 0, 9)]))
    expect(out.map((d) => d.number)).toEqual([4471, 9])
    expect(DART_STRIDE).toBe(30) // world air.go dart_record, in the same release
  })

  it("reads what the weapon view shows of his own AIM-120: its target, seeker phase and chaff hold (#298)", () => {
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], RADAR, 1 | (2 << 2), 4, 9),
        dart([1, 2, 3], [4, 5, 6], RADAR, 1 | (1 << 2) | 16, 5, 0),
        dart([1, 2, 3], [4, 5, 6], RADAR, 3 << 2, 6),
      ])
    )
    expect(out.map((d) => [d.target, d.seeker, d.chaff, d.burning])).toEqual([
      [9, 2, false, true],
      [0, 1, true, true],
      [-1, 3, false, false],
    ])
  })

  it("reads why his own AIM-120's seeker went loose, from bits 6-7 with bit 4 as the third (#345)", () => {
    const loose = (cause: number) => 1 | (3 << 2) | ((cause & 3) << 6) | (((cause >> 2) & 1) << 4)
    const read = (causes: number[]) => parseDarts(concat(causes.map((cause, k) => dart([1, 2, 3], [4, 5, 6], RADAR, loose(cause), k))))
    const out = [...read([0, 1, 2, 3]), ...read([4, 5, 6, 7])] // two frames: one holds DART_MOST
    expect(out.map((d) => [d.reason, d.chaff])).toEqual([
      ['', false],
      ['chaff', false],
      ['stale', false],
      ['lost', false],
      ['gimbal', false],
      ['battery', false],
      ['flare', false],
      ['rate', false],
    ])
    // the same bits on a round still guiding are a chaff hold and nothing else
    const other = parseDarts(concat([dart([1, 2, 3], [4, 5, 6], RADAR, 1 | (1 << 2) | 16 | (1 << 6), 9)]))
    expect(other.map((d) => [d.reason, d.chaff])).toEqual([['', true]])
  })

  it("reads his own AIM-120's lost datalink from the target byte's high bit, and the slot from the rest (#346)", () => {
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], RADAR, 1, 4, 0x80 | 9),
        dart([1, 2, 3], [4, 5, 6], RADAR, 1, 5, 0x80 | 0),
        dart([1, 2, 3], [4, 5, 6], RADAR, 1, 6, 9),
        dart([1, 2, 3], [4, 5, 6], RADAR, 1, 7, 0xff),
      ])
    )
    expect(out.map((d) => [d.target, d.stale])).toEqual([
      [9, true],
      [0, true],
      [9, false],
      [-1, false],
    ])
  })

  it('reads a round whose time has run out, on any round (#302)', () => {
    const out = parseDarts(concat([dart([1, 2, 3], [4, 5, 6], RADAR | 5, 32 | (3 << 2), 7), dart([1, 2, 3], [4, 5, 6], 5, 0, 8)]))
    expect(out.map((d) => d.spent)).toEqual([true, false])
  })

  it('reads which missile each round is from its last byte, and drops one it has no record of', () => {
    const named = (missile: number) => dart([1, 2, 3], [4, 5, 6], 7, 0, 0, 0xff, missile)
    const out = parseDarts(concat([named(MISSILES['120c'].number), named(MISSILES.pl10.number), named(MISSILES.pl15.number), named(0), named(250), dart([8, 9, 10], [11, 12, 13], 127)]))
    expect(out.map((d) => [d.shooter, d.store, d.radar])).toEqual([
      [7, '120c', true],
      [7, 'pl10', false],
      [7, 'pl15', true],
      [127, '9m', false],
    ])
  })

  it('reads a stray as nobody’s: a round the slot’s present jet did not fire (#290)', () => {
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], 7 | RADAR, 2),
        dart([8, 9, 10], [11, 12, 13], 7 | RADAR, 3),
        dart([14, 15, 16], [17, 18, 19], 7 | RADAR, 1),
      ])
    )
    expect(out.map((d) => [d.shooter, d.radar, d.burning])).toEqual([
      [-1, true, false],
      [-1, true, true],
      [7, true, true],
    ])
  })

  it('reads whether the motor still burns from the flags byte', () => {
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], 7 | RADAR, 1),
        dart([8, 9, 10], [11, 12, 13], 3, 0),
        dart([8, 9, 10], [11, 12, 13], 4, 0xfe), // only bit 0 says it
      ])
    )
    expect(out.map((d) => d.burning)).toEqual([true, false, false])
  })

  it("reads a ducted rocket's stage from the high bit of the missile's number", () => {
    const meteor = MISSILES.meteor.number
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], 1, 1, 0, 0xff, meteor), // its boost
        dart([1, 2, 3], [4, 5, 6], 2, 1, 0, 0xff, meteor | 0x80), // sustaining
        dart([1, 2, 3], [4, 5, 6], 3, 0, 0, 0xff, meteor | 0x80), // burnt out: nothing sustains
      ])
    )
    expect(out.map((d) => [d.store, d.burning, d.sustaining])).toEqual([
      ['meteor', true, false],
      ['meteor', true, true],
      ['meteor', false, false],
    ])
  })

  it('drops any dart with a non-finite float (NaN/Inf from an opaque byte string)', () => {
    const out = parseDarts(
      concat([
        dart([1, 2, 3], [4, 5, 6], 1),
        dart([NaN, 0, 0], [0, 0, 0], 2), // bad position
        dart([0, 0, 0], [Infinity, 0, 0], 3), // bad velocity
        dart([9, 9, 9], [1, 1, 1], 4),
      ])
    )
    expect(out.map((d) => d.shooter)).toEqual([1, 4])
  })

  it('caps the result at DART_MOST even if the server packs more', () => {
    const many = concat(
      Array.from({ length: DART_MOST + 5 }, (_, i) =>
        dart([i, 0, 0], [0, 0, 0], i)
      )
    )
    const out = parseDarts(many)
    expect(out.length).toBe(DART_MOST)
  })

  it('yields nothing on a stride mismatch (byte length not a whole number of records)', () => {
    expect(parseDarts(new Uint8Array(DART_STRIDE + 3))).toEqual([])
    expect(parseDarts(new Uint8Array(7))).toEqual([])
  })

  it('yields nothing for an empty missile block', () => {
    expect(parseDarts(new Uint8Array(0))).toEqual([])
  })
})
