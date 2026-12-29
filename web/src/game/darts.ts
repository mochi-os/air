// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Missile "dart" parser for the poses datagram. The records arrive from
// an UNTRUSTED server as an opaque byte string, so float fields are validated
// here (the CBOR finite guard never sees floats packed inside a byte string)
// and the record count is capped.
import { numbered } from './missiles'

export type Dart = {
  position: [number, number, number]
  velocity: [number, number, number]
  shooter: number // the firing slot, or -1 for a stray (its pilot gone, the slot's present jet did not fire it) and for a ship's
  ship: number // the number of the ship that fired it, or -1
  store: string // which missile it is, by its store id
  radar: boolean // radar-guided (#27), rather than a heat-seeker
  burning: boolean // the motor still burns: the flame drawn at its nozzle
  sustaining: boolean // and it is a ducted rocket's past its boost: a smaller flame and thinner smoke
  number: number // the round's own name (its launch count, low 16 bits): what keeps one RWR symbol per round as it closes (#253)
  // What the weapon view shows of the recipient's own AIM-120 (#298), sent on
  // no other round: the slot it goes for (-1 for none), its seeker's phase
  // (0 midcourse, 1 active, 2 pitbull, 3 loose) and a chaff hold.
  target: number
  seeker: number
  chaff: boolean
  reason: string // why its seeker went loose (#345), one of REASONS, '' while it guides or on any other round
  stale: boolean // its datalink lost two seconds and more (#346), the HUD's LOST: on his own AIM-120 with a target only
  spent: boolean // its time has run out (#302), on every round: it falls with its seeker dead, and no warning receiver answers it
}

// REASONS are why a round's seeker goes loose (#345), as the round core's
// Reasons name them and number them from 1: the wasm bridge's word 20 and a
// dart's cause. It reached the chaff cloud it held, arrived active at an
// estimate nothing occupies, lost its target from the truth in pitbull, was
// beaten by the target past its look cone, or ran out of battery; and a
// heat-seeker's reached the flare it held, or its target crossed faster than it
// turns.
export const REASONS = ['chaff', 'stale', 'lost', 'gimbal', 'battery', 'flare', 'rate']

// DART_MOST caps the rendered darts: the server sends the nearest six, so a
// hostile server that packs more must not grow the render/dead-reckoning work.
export const DART_MOST = 6

// DART_STRIDE is the wire size of one dart: position f32x3, velocity f32x3,
// shooter u8 (its high bit a ship's number in the fleet, as slots stop at 127), flags u8 (bit 0 the motor
// burning, bit 1 a stray: a round the slot's present jet did not fire, its
// pilot gone; bits 2-3 the seeker's phase and bit 4 a chaff hold, on his own
// AIM-120s only; bit 5 its time run out; once its seeker is loose, bits 6-7 with
// bit 4 as the third say why, its REASONS number, #345), number u16, target u8 (0xff for none, and on every round
// not his own AIM-120; its high bit his round's datalink lost, #346, as the
// server's slots stop at 127), which missile it is u8 (its record's number,
// missiles.ts; its high bit that the motor burning is a ducted rocket's past its
// boost) — all little-endian, matching the server's dart_record.
export const DART_STRIDE = 30

// parseDarts decodes darts from the missile byte string. A length that is not a
// whole number of records is a build/stride mismatch and yields no darts (show
// nothing rather than garbage); any dart with a non-finite float, or of a missile
// this client has no record of, is dropped; at most DART_MOST are returned.
export function parseDarts(missiles: Uint8Array): Dart[] {
  const list: Dart[] = []
  if (missiles.byteLength % DART_STRIDE !== 0) return list
  const view = new DataView(
    missiles.buffer,
    missiles.byteOffset,
    missiles.byteLength
  )
  for (
    let base = 0;
    base + DART_STRIDE <= missiles.byteLength && list.length < DART_MOST;
    base += DART_STRIDE
  ) {
    const position: [number, number, number] = [
      view.getFloat32(base, true),
      view.getFloat32(base + 4, true),
      view.getFloat32(base + 8, true),
    ]
    const velocity: [number, number, number] = [
      view.getFloat32(base + 12, true),
      view.getFloat32(base + 16, true),
      view.getFloat32(base + 20, true),
    ]
    if (!position.every(Number.isFinite) || !velocity.every(Number.isFinite))
      continue
    const record = numbered(view.getUint8(base + 29) & 0x7f)
    if (!record) continue
    const from = view.getUint8(base + 24)
    const flags = view.getUint8(base + 25)
    list.push({
      position,
      velocity,
      shooter: flags & 2 || from & 0x80 ? -1 : from, // a stray is nobody's: the newcomer in its slot did not fire it
      ship: from & 0x80 ? from & 0x7f : -1,
      store: record.name,
      radar: record.radar !== undefined,
      burning: (flags & 1) !== 0,
      sustaining: (flags & 1) !== 0 && (view.getUint8(base + 29) & 0x80) !== 0,
      number: view.getUint16(base + 26, true),
      target: view.getUint8(base + 28) === 0xff ? -1 : view.getUint8(base + 28) & 0x7f,
      seeker: (flags >> 2) & 3,
      chaff: ((flags >> 2) & 3) !== 3 && (flags & 16) !== 0, // a loose seeker holds no cloud: there bit 4 is the reason's third bit
      reason: ((flags >> 2) & 3) === 3 ? REASONS[(((flags >> 6) & 3) | (((flags >> 4) & 1) << 2)) - 1] ?? '' : '',
      spent: (flags & 32) !== 0,
      stale: view.getUint8(base + 28) !== 0xff && (view.getUint8(base + 28) & 0x80) !== 0,
    })
  }
  return list
}
