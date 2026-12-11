// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The input datagram's batch: the newest sample with the two before it, for
// loss tolerance. A QUIC datagram carries about 1,200 bytes until path MTU
// discovery lifts it, and one past the limit is not sent at all, so three
// copies of every field is all the room there is. What is almost always false
// is left out unless set, and what the session needs only the latest of rides
// the newest sample alone.

import { cbor_encode } from './cbor'
import { pack } from './mids'
import type { InputSample } from './net'

// A sample as the datagram carries it.
export type Queued = Record<string, unknown> & { sequence: number }
// DEPTH: the samples a datagram carries.
export const DEPTH = 3
// BUDGET: the bytes a datagram is held to where the transport reports no limit
// of its own (maxDatagramSize), about 90 bytes under the 1,200 a QUIC datagram
// carries before path MTU discovery. A fight's busiest datagram carries all
// DEPTH samples inside it; one with every rare level set as well does not, and
// sheds its oldest (datagram, #289). 1110 since the weapon view's round (#285),
// ruled 2026-12-11.
export const BUDGET = 1110

// queue adds a sample to the batch. solo, extinguish, onspeed, reverted, retract,
// spin, uncooled and unlocked go only when set, held only when fuel is, and track only when
// a TWS shot names a slot, a server reading their absence as false and none; the status goes packed, and the seeker's line while the
// helmet slaves it and the weapon view's round (-1 riding none), on the newest
// sample alone, which is the one the server reads them from. The round goes
// even as -1: the server keeps the last it was told through samples that do
// not carry it, which after a lost datagram are flown first.
export function queue(batch: Queued[], sample: InputSample, sequence: number): void {
  const { solo, extinguish, onspeed, reverted, retract, spin, uncooled, unlocked, held, visual, track, status, seeker, watched, ...rest } = sample
  for (const earlier of batch) {
    delete earlier.status
    delete earlier.seeker
    delete earlier.watched
  }
  const rare = { ...(solo ? { solo } : {}), ...(extinguish ? { extinguish } : {}), ...(onspeed ? { onspeed } : {}), ...(reverted ? { reverted } : {}), ...(retract ? { retract } : {}), ...(spin ? { spin } : {}), ...(uncooled ? { uncooled } : {}), ...(unlocked ? { unlocked } : {}), ...(held > 0 ? { held } : {}), ...(visual ? { visual } : {}), ...(track >= 0 ? { track } : {}) }
  batch.push({ ...rest, ...rare, status: pack(status), ...(seeker ? { seeker } : {}), watched, sequence })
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

// room is the datagram's size limit: what the transport reports, which path MTU
// discovery can raise, or BUDGET where it reports nothing.
export function room(reported: number | undefined): number {
  return typeof reported === 'number' && reported > 0 ? reported : BUDGET
}
