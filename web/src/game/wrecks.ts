// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Wreck parser for the snapshot (#185). A jet whose pilot is killed or ejects
// flies on pilotless as a wreck, and the server collides the living with it,
// so every client must draw it. The records arrive from an UNTRUSTED server as
// an opaque byte string, so their floats are checked here (the CBOR finite
// guard never sees floats packed inside a byte string) and the count capped.

export type Wreck = {
  number: number // the server's number for it, 1 to 255, kept for its life: one drawing per number
  position: [number, number, number] // its airframe's datum, in the server's world frame
  attitude: [number, number, number, number] // w, x, y, z
  velocity: [number, number, number] // m/s
  burn: [number, number] // each engine's fire, 0 to 1
  slot: number // the slot whose pilot was lost: true only the snapshot the number first appears in, as the slot may be someone else's later
}

// WRECK_MOST caps the wrecks drawn: the server sends no more than four.
export const WRECK_MOST = 4

// WRECK_STRIDE is the wire size of one wreck: its offset from the anchor
// f32x3, its attitude int16x4 (W, X, Y, Z over 32767), its velocity f32x3,
// each engine's fire u8 (over 255), the lost pilot's slot u8 and its number
// u8 - all little-endian, matching the server's derelicts.
export const WRECK_STRIDE = 36

// parseWrecks decodes the wrecks from their byte string, at their offsets from
// anchor, the first one's datum. A length that is not a whole number of
// records is a build or stride mismatch and yields none; a record with a
// non-finite float, or numbered 0 or as one already read, is dropped; at most
// WRECK_MOST are returned.
export function parseWrecks(
  records: Uint8Array,
  anchor: [number, number, number]
): Wreck[] {
  const list: Wreck[] = []
  if (records.byteLength % WRECK_STRIDE !== 0 || !anchor.every(Number.isFinite))
    return list
  const view = new DataView(records.buffer, records.byteOffset, records.byteLength)
  for (
    let base = 0;
    base + WRECK_STRIDE <= records.byteLength && list.length < WRECK_MOST;
    base += WRECK_STRIDE
  ) {
    const offset = [
      view.getFloat32(base, true),
      view.getFloat32(base + 4, true),
      view.getFloat32(base + 8, true),
    ]
    const velocity: [number, number, number] = [
      view.getFloat32(base + 20, true),
      view.getFloat32(base + 24, true),
      view.getFloat32(base + 28, true),
    ]
    if (!offset.every(Number.isFinite) || !velocity.every(Number.isFinite))
      continue
    const number = view.getUint8(base + 35)
    if (number === 0 || list.some((w) => w.number === number)) continue
    list.push({
      number,
      position: [anchor[0] + offset[0], anchor[1] + offset[1], anchor[2] + offset[2]],
      attitude: unit([
        view.getInt16(base + 12, true) / 32767,
        view.getInt16(base + 14, true) / 32767,
        view.getInt16(base + 16, true) / 32767,
        view.getInt16(base + 18, true) / 32767,
      ]),
      velocity,
      burn: [view.getUint8(base + 32) / 255, view.getUint8(base + 33) / 255],
      slot: view.getUint8(base + 34),
    })
  }
  return list
}

// unit scales an attitude to length one: each component crossed the wire in an
// int16, and a hostile all-zero one is the identity rather than nothing.
function unit(
  q: [number, number, number, number]
): [number, number, number, number] {
  const length = Math.hypot(q[0], q[1], q[2], q[3])
  if (!(length > 1e-6)) return [1, 0, 0, 0]
  return [q[0] / length, q[1] / length, q[2] / length, q[3] / length]
}
