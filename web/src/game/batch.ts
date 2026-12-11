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

import { pack } from './mids'
import type { InputSample } from './net'

// A sample as the datagram carries it.
export type Queued = Record<string, unknown> & { sequence: number }
// DEPTH: the samples a datagram carries.
export const DEPTH = 3
// BUDGET: the bytes the encoded datagram must stay within, clear of the limit.
// Read by the tests alone, which hold a full datagram of DEPTH samples to it.
// 1110 since the weapon view's round (#285), ruled 2026-12-11: about 90 bytes
// under the datagram's 1,200.
export const BUDGET = 1110

// queue adds a sample to the batch. solo, extinguish, onspeed, reverted, retract,
// spin, uncooled and unlocked go only when set, held only when fuel is, and track only when
// a TWS shot names a slot, a server reading their absence as false and none; the status goes packed, and the seeker's line while the
// helmet slaves it and the weapon view's round while it rides one, on the
// newest sample alone, which is the one the server reads them from.
export function queue(batch: Queued[], sample: InputSample, sequence: number): void {
  const { solo, extinguish, onspeed, reverted, retract, spin, uncooled, unlocked, held, visual, track, status, seeker, watched, ...rest } = sample
  for (const earlier of batch) {
    delete earlier.status
    delete earlier.seeker
    delete earlier.watched
  }
  const rare = { ...(solo ? { solo } : {}), ...(extinguish ? { extinguish } : {}), ...(onspeed ? { onspeed } : {}), ...(reverted ? { reverted } : {}), ...(retract ? { retract } : {}), ...(spin ? { spin } : {}), ...(uncooled ? { uncooled } : {}), ...(unlocked ? { unlocked } : {}), ...(held > 0 ? { held } : {}), ...(visual ? { visual } : {}), ...(track >= 0 ? { track } : {}) }
  batch.push({ ...rest, ...rare, status: pack(status), ...(seeker ? { seeker } : {}), ...(watched >= 0 ? { watched } : {}), sequence })
  if (batch.length > DEPTH) batch.shift()
}
