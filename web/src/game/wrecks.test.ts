// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it, vi } from 'vitest'
import { parseWrecks, WRECK_MOST, WRECK_STRIDE } from './wrecks'

// net.ts reaches @mochi/web for the lobby client; the snapshot decode never does.
vi.mock('@mochi/web', () => ({ createAppClient: () => ({}) }))
const { Net } = await import('./net')

// wreck packs one record as the server's derelicts does: offset f32x3,
// attitude int16x4 (W, X, Y, Z), velocity f32x3, the fires u8x2, the lost
// pilot's slot u8 and the wreck's number u8, little-endian.
function wreck(
  offset: [number, number, number],
  attitude: [number, number, number, number],
  velocity: [number, number, number],
  burn: [number, number],
  slot: number,
  number: number
): Uint8Array {
  const b = new Uint8Array(WRECK_STRIDE)
  const v = new DataView(b.buffer)
  offset.forEach((n, i) => v.setFloat32(i * 4, n, true))
  attitude.forEach((n, i) => v.setInt16(12 + i * 2, Math.round(n * 32767), true))
  velocity.forEach((n, i) => v.setFloat32(20 + i * 4, n, true))
  v.setUint8(32, Math.round(burn[0] * 255))
  v.setUint8(33, Math.round(burn[1] * 255))
  v.setUint8(34, slot)
  v.setUint8(35, number)
  return b
}

function concat(parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of parts) {
    out.set(p, at)
    at += p.length
  }
  return out
}

const level: [number, number, number, number] = [1, 0, 0, 0]
const anchor: [number, number, number] = [-5000000, 2000000, 3000000]

describe('parseWrecks', () => {
  it('reads each wreck at its offset from the anchor, with its attitude, velocity, fires, slot and number', () => {
    const half = Math.SQRT1_2
    const out = parseWrecks(
      concat([
        wreck([0, 0, 0], level, [200, -5, 10], [1, 0], 3, 7),
        wreck([1200, -40, 300], [half, 0, half, 0], [150, -20, 0], [0, 0.4], 12, 255),
      ]),
      anchor
    )
    expect(out).toHaveLength(2)
    expect(out[0]).toEqual({ number: 7, position: anchor, attitude: [1, 0, 0, 0], velocity: [200, -5, 10], burn: [1, 0], slot: 3 })
    expect(out[1].number).toBe(255)
    expect(out[1].slot).toBe(12)
    expect(out[1].position).toEqual([anchor[0] + 1200, anchor[1] - 40, anchor[2] + 300])
    ;[half, 0, half, 0].forEach((n, i) => expect(out[1].attitude[i]).toBeCloseTo(n, 4))
    expect(out[1].velocity).toEqual([150, -20, 0])
    expect(out[1].burn[1]).toBeCloseTo(0.4, 2)
  })

  it('keeps an attitude of unit length, and takes a hostile zero one as level', () => {
    const [skewed, zero] = parseWrecks(
      concat([wreck([0, 0, 0], [0.6, 0.6, 0.6, 0], [0, 0, 0], [0, 0], 1, 1), wreck([0, 0, 0], [0, 0, 0, 0], [0, 0, 0], [0, 0], 1, 2)]),
      anchor
    )
    expect(Math.hypot(...skewed.attitude)).toBeCloseTo(1, 9)
    expect(zero.attitude).toEqual([1, 0, 0, 0])
  })

  it('reads none from a block that is not whole records: a build that disagrees on the stride', () => {
    const one = wreck([0, 0, 0], level, [0, 0, 0], [0, 0], 1, 1)
    expect(parseWrecks(one.slice(0, 34), anchor)).toEqual([]) // the 34-byte records of a server before the slot and number
    expect(parseWrecks(concat([one, one.slice(0, 20)]), anchor)).toEqual([])
    expect(parseWrecks(new Uint8Array(0), anchor)).toEqual([])
  })

  it('drops a wreck with a non-finite float, and reads none against a non-finite anchor', () => {
    const out = parseWrecks(
      concat([
        wreck([NaN, 0, 0], level, [0, 0, 0], [0, 0], 1, 1),
        wreck([0, 0, 0], level, [0, Infinity, 0], [0, 0], 1, 2),
        wreck([0, 0, 0], level, [0, 0, 0], [0, 0], 1, 3),
      ]),
      anchor
    )
    expect(out.map((w) => w.number)).toEqual([3])
    expect(parseWrecks(wreck([0, 0, 0], level, [0, 0, 0], [0, 0], 1, 3), [NaN, 0, 0])).toEqual([])
  })

  it('drops a wreck numbered 0, which no wreck is, and a second one under a number already read', () => {
    const out = parseWrecks(
      concat([
        wreck([0, 0, 0], level, [0, 0, 0], [0, 0], 1, 0),
        wreck([0, 0, 0], level, [0, 0, 0], [0, 0], 2, 9),
        wreck([5, 0, 0], level, [0, 0, 0], [0, 0], 3, 9),
      ]),
      anchor
    )
    expect(out.map((w) => [w.number, w.slot])).toEqual([[9, 2]])
  })

  it('reads at most WRECK_MOST', () => {
    const many = Array.from({ length: 6 }, (_, i) => wreck([i, 0, 0], level, [0, 0, 0], [0, 0], i, i + 1))
    expect(parseWrecks(concat(many), anchor).map((w) => w.number)).toEqual([1, 2, 3, 4].slice(0, WRECK_MOST))
  })
})

// The snapshot carries the wrecks whole, every time: the newest one says which
// there are.
describe('a match session reading the wrecks', () => {
  const session = () => new Net({} as WebTransport, {})
  const feed = (s: InstanceType<typeof Net>, tick: number, wrecks?: Uint8Array, at: unknown = anchor) =>
    (s as unknown as { handle(m: Record<string, unknown>): void }).handle({ kind: 'snapshot', tick, acknowledged: 0, ...(wrecks ? { wrecks, anchor: at } : {}) })
  const one = (number: number) => wreck([10, 0, 0], level, [100, 0, 0], [0, 0], 5, number)

  it('holds the newest snapshot’s wrecks, at the tick it placed them', () => {
    const s = session()
    feed(s, 300, concat([one(1), one(2)]))
    expect([s.wrecks.map((w) => w.number), s.wrecksTick]).toEqual([[1, 2], 300])
    expect(s.wrecks[0].position).toEqual([anchor[0] + 10, anchor[1], anchor[2]])
    feed(s, 303, one(2)) // wreck 1 splashed
    expect(s.wrecks.map((w) => w.number)).toEqual([2])
  })

  it('takes no word on them from a snapshot older than the one it holds', () => {
    const s = session()
    feed(s, 303, one(2))
    feed(s, 300, concat([one(1), one(2)])) // a datagram overtaken on the way
    expect([s.wrecks.map((w) => w.number), s.wrecksTick]).toEqual([[2], 303])
  })

  // The shatter rides the reliable stream and the snapshots the datagrams: one
  // sent before the ram can arrive after the event, still holding the wreck.
  it('lets a wreck a ram broke up go at once, and no older snapshot bring it back', () => {
    const s = session()
    const event = (tick: number, wreck: number) =>
      (s as unknown as { handle(m: Record<string, unknown>): void }).handle({ kind: 'event', tick, event: { kind: 'shatter', wreck, position: [0, 0, 0] } })
    feed(s, 300, concat([one(1), one(2)]))
    event(305, 1)
    expect(s.wrecks.map((w) => w.number)).toEqual([2])
    feed(s, 303, concat([one(1), one(2)])) // sent before the ram, arriving after it
    expect([s.wrecks.map((w) => w.number), s.wrecksTick]).toEqual([[2], 303])
    feed(s, 306, concat([one(1), one(2)])) // past the ram: a 1 now is a new wreck under the number
    expect(s.wrecks.map((w) => w.number)).toEqual([1, 2])
  })

  it('keeps no shatter of a number no wreck has, and none for longer than two seconds of snapshots', () => {
    const s = session()
    const event = (tick: unknown, wreck: unknown) =>
      (s as unknown as { handle(m: Record<string, unknown>): void }).handle({ kind: 'event', tick, event: { kind: 'shatter', wreck } })
    const held = () => (s as unknown as { shattered: Map<number, number> }).shattered.size
    feed(s, 300, one(1))
    for (let n = 0; n < 5000; n++) event(300, n + 256)
    for (const n of [0, -1, 1.5, 'x']) event(300, n)
    expect(held()).toBe(0)
    for (let n = 1; n <= 255; n++) event(1e15, n) // a server saying they came far ahead
    expect(held()).toBe(255)
    feed(s, 420, one(1))
    expect(s.wrecks).toEqual([])
    feed(s, 421, one(1))
    expect([s.wrecks.map((w) => w.number), held()]).toEqual([[1], 0])
  })

  it('holds none from a server that sends none, or sends them with no anchor', () => {
    const s = session()
    feed(s, 300, one(1))
    feed(s, 303)
    expect(s.wrecks).toEqual([])
    feed(s, 306, one(1), [1, 2])
    expect(s.wrecks).toEqual([])
  })
})
