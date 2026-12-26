// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Aster 30's motion in the model viewer (cycle.ts aircraft): its tail fins
// steering, and by turns its booster's fins folding and opening and the
// booster drawn away and back. The times are estimates, to be seen by.
import { aircraft, type Aircraft, type Motion, type Mover } from '../cycle'

const STROKE = 3 // s each way
const HOLD = 1 // and at each end
const TURN = 2 * (STROKE + HOLD) // s one of the two moves for, while the other rests

// out is how far a part is from its rest, 0 to 1, moving in its own turn
function out(first: number): Mover {
  let clock = 0
  return {
    get value() {
      const t = (clock % (2 * TURN)) - first
      if (t < 0 || t > TURN) return 0
      return Math.max(0, Math.min(1, t / STROKE, (TURN - HOLD - t) / STROKE))
    },
    step(seconds: number) {
      clock += seconds
    },
  }
}

export function motion(points: Aircraft): Motion {
  const fold = out(0)
  // the fins rest open, at 1
  const open: Mover = {
    get value() {
      return 1 - fold.value
    },
    step: fold.step,
  }
  return aircraft(points, { open, part: out(TURN) })
}
