// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The Cirrus SR22T's motion in the model viewer: the SR22's, with its own
// propeller's stops (world aircraft/sr22 piston.go boosted)
import type { Aircraft, Motion } from '../cycle'
import { cirrus } from './sr22'

const DEGREE = Math.PI / 180

export const motion = (points: Aircraft): Motion =>
  cirrus(points, (35 - 14.8) * DEGREE)
