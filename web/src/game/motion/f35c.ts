// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35C's motion in the model viewer: the F-35A's, with its own ailerons,
// and its wings folding only with them faired
import { faired, type Aircraft, type Motion } from '../cycle'
import { lightning } from './f35a'

const DEGREE = Math.PI / 180

// world aircraft/f35 variants.go Control.Throw.Aileron, f35.go Control.Rate.Aileron
export const AILERON = { low: -25 * DEGREE, high: 30 * DEGREE, rate: 100 * DEGREE }
const FOLD = 8 // s: an estimate, where the points file times none

export function motion(points: Aircraft): Motion {
  const wings = faired(points.motion?.seconds?.fold ?? FOLD, AILERON)
  return lightning(points, { fold: wings.fold, 'aileron.left': wings.aileron, 'aileron.right': wings.aileron })
}
