// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { aircraft, stroke, type Aircraft, type Motion } from '../cycle'

// The Litening pod's motion in the model viewer: its nose section rolling
// right round and back, and its turret looking out from its stow, on past
// ahead and home. Their paces, degrees a second, are guessed: no source found
// gives them.
const ROLL = 40
const PITCH = 30

export function motion(points: Aircraft): Motion {
  const travel = (joint: string) => {
    const keys = points.joints[joint].keys!
    return [keys[0][0], keys[keys.length - 1][0]] as const
  }
  return aircraft(points, { roll: stroke(...travel('nose'), ROLL), pitch: stroke(...travel('ball'), PITCH) })
}
