// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The input datagram's batch: the newest sample with the two before it, for
// loss tolerance. A datagram past the transport's limit is not sent at all, so
// each sample's controls go packed (#294): a fixed record, not a map of named
// fields, whose names were three quarters of every datagram, so a fight's
// busiest datagram ran past the 1,024 bytes Chrome reports. What the session
// needs only the latest of rides the newest sample alone.

import { cbor_encode } from './cbor'
import { pack } from './mids'
import type { InputSample } from './net'

// A sample as the datagram carries it.
export type Queued = Record<string, unknown> & { sequence: number }
// DEPTH: the samples a datagram carries.
export const DEPTH = 3
// BUDGET: the bytes a datagram is held to where the transport reports no limit
// of its own (maxDatagramSize, room): the 1,024 Chrome reports, under the 1,200
// a QUIC datagram carries before path MTU discovery. A fight's busiest datagram
// is well inside it; one past it sheds its oldest samples (datagram, #289).
export const BUDGET = 1024

// The packed controls (#294), little-endian: the AXES as float64s, exactly as
// the prediction flew them, so the server applies the same values; the external
// tank switches, the nosewheel steering, the flaps and the slot a TWS shot names
// (-1 none) a byte each; then the SWITCHES a bit each, in their order. The world
// server's air.go record, axes and switches must match, in the same release.
export const AXES = ['pitch', 'roll', 'yaw', 'throttle', 'speedbrake', 'reheat', 'trim', 'lean', 'held'] as const
export const SWITCHES = ['brake', 'bypass', 'retract', 'emergency', 'mechanical', 'spin', 'uncooled', 'reset', 'onspeed', 'reverted', 'unlocked', 'gear', 'hook', 'probe', 'eject', 'override', 'dump', 'port', 'starboard', 'fire', 'flare', 'chaff', 'missile', 'radar', 'visual', 'jammer', 'solo', 'extinguish', 'crank', 'parachute', 'idle', 'automatic'] as const
export const CONTROLS = AXES.length * 8 + 5 + 4

// controls packs a sample's controls as that record.
export function controls(sample: InputSample): Uint8Array {
  const bytes = new Uint8Array(CONTROLS)
  const view = new DataView(bytes.buffer)
  AXES.forEach((name, k) => view.setFloat64(k * 8, Number.isFinite(sample[name]) ? sample[name] : 0, true))
  const at = AXES.length * 8
  const step = (v: number, low: number, high: number) => (Number.isFinite(v) ? Math.max(low, Math.min(high, Math.round(v))) : 0)
  view.setInt8(at, step(sample.wing, -1, 1))
  view.setInt8(at + 1, step(sample.centre, -1, 1))
  view.setInt8(at + 2, step(sample.steering, -1, 1))
  view.setUint8(at + 3, step(sample.flap, 0, 2))
  view.setInt8(at + 4, Number.isInteger(sample.track) && sample.track >= 0 && sample.track <= 127 ? sample.track : -1)
  let bits = 0
  SWITCHES.forEach((name, k) => {
    if (sample[name]) bits |= 1 << k
  })
  view.setUint32(at + 5, bits >>> 0, true)
  return bytes
}

// queue adds a sample to the batch: its sequence, the steps the core flew it
// for and its packed controls, the bay doors' switch where it is off AUTO, a
// piston engine's mixture where it is off full rich, the setting that a
// propeller only pulls where it is so, and a
// bomb release it carries (#36), which stays on every copy, as its controls do,
// since the server takes it once with its sample; and on the newest sample alone, which is the one the server reads
// them from, the status packed, the seeker's line while the helmet slaves it
// and the weapon view's round (-1 riding none). The round goes even as -1: the
// server keeps the last it was told through samples that do not carry it,
// which after a lost datagram are flown first.
export function queue(batch: Queued[], sample: InputSample, sequence: number): void {
  for (const earlier of batch) {
    delete earlier.status
    delete earlier.seeker
    delete earlier.watched
  }
  const { status, seeker, watched, steps, release, bays, mixture, straight } = sample
  batch.push({ sequence, steps, controls: controls(sample), ...(bays ? { bays } : {}), ...(release ? { release } : {}), ...(mixture > 0 ? { mixture } : {}), ...(straight ? { straight } : {}), status: pack(status), ...(seeker ? { seeker } : {}), watched })
  if (batch.length > DEPTH) batch.shift()
}

// datagram encodes the batch for one datagram of at most limit bytes: every
// sample when they fit, else the newest that do, down to the newest alone. A
// datagram past the limit is not sent at all, so the earlier samples' cover for
// a lost datagram gives way to the newest, which carries the status and the
// round the weapon view rides.
export function datagram(batch: Queued[], limit: number): Uint8Array {
  let from = 0
  let bytes = cbor_encode({ kind: 'input', inputs: batch })
  while (bytes.length > limit && from < batch.length - 1) {
    from++
    bytes = cbor_encode({ kind: 'input', inputs: batch.slice(from) })
  }
  return bytes
}

// room is the datagram's size limit: what the transport reports, or BUDGET where
// it reports nothing usable. The report is a hard limit: a datagram over it is
// dropped unsent with no error (WebTransport writeDatagrams), so it is never
// overridden, even where Chrome 141 reports 1,024 and sends 1,221-byte
// datagrams; there a datagram over 1,024 sheds its oldest sample rather than
// risk a browser that enforces the figure it reports losing every one.
export function room(reported: number | undefined): number {
  return typeof reported === 'number' && Number.isFinite(reported) && reported > 0 ? reported : BUDGET
}
