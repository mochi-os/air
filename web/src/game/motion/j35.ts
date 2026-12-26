// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The J-35's motion in the model viewer (cycle.ts): its surfaces through their
// throws at their rates (world aircraft/j35/j35.go Control.Throw, Control.Slat
// and Control.Rate), and each weapon bay open and shut in its own times.
import { aircraft, faired, stroke, type Aircraft, type Motion, type Mover } from '../cycle'

const DEGREE = Math.PI / 180

type Points = Aircraft & { motion: { seconds: Record<string, number>; bay: Record<'left' | 'right', { open: number; shut: number }> } }

export function motion(points: Points): Motion {
  const { seconds, bay } = points.motion
  const doors = ({ open, shut }: { open: number; shut: number }): Mover => stroke(0, 1, (_value, rising) => 1 / (rising ? open : shut))
  // 35 deg down and 25 up at 100 deg/s, neutral while the wings fold
  const wings = faired(seconds.fold, { low: -25 * DEGREE, high: 35 * DEGREE, rate: 100 * DEGREE })
  // trailing edge down 12 deg and up 24, at 45 deg/s
  const tailplane = () => stroke(-0.42, 0.21, 45 * DEGREE)
  // 35 deg down and 20 up at 40 deg/s
  const flap = () => stroke(-20 * DEGREE, 35 * DEGREE, 40 * DEGREE)
  return aircraft(points, {
    fold: wings.fold,
    'aileron.left': wings.aileron,
    'aileron.right': wings.aileron,
    'stabilator.left': tailplane(),
    'stabilator.right': tailplane(),
    'trailing.left': flap(),
    'trailing.right': flap(),
    slat: stroke(0, 25 * DEGREE, 0.6),
    rudder: stroke(-30 * DEGREE, 30 * DEGREE, 80 * DEGREE),
    'bay.left': doors(bay.left),
    'bay.right': doors(bay.right),
  })
}
