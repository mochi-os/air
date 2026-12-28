// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How well the unit knows where it is. Air's satellites are always enough, so there is
// something to doubt only where demo mode has been told so (10-5).

import { D, MILE } from '../paint'
import type { Desk } from './state'

export interface Signal { position: boolean; aided: boolean; doubtful: boolean; vertical: boolean } // aided: by SBAS; doubtful: the protection level is past the alert limit; vertical: good enough for LPV
const LIMIT = { oceanic: 4, enroute: 2, departure: 1, terminal: 1, missed: 1, approach: 0.3 } // NM
const STEEP = 50 // m: the vertical alert limit of LPV
export function signal(d: Desk): Signal {
  const o = d.u.demo
  if (!o) return { position: true, aided: served(d), doubtful: false, vertical: true }
  const position = o.fix !== 'none', aided = o.fix === 'aided'
  return { position, aided, doubtful: position && (aided ? o.limits.aided : o.limits.plain) > LIMIT[d.s.navigator.phase] * MILE, vertical: aided && o.limits.vertical <= STEEP }
}
// served says whether one of the providers that are on covers a place, about as each does (2-117).
export function served(d: Desk): boolean {
  const { latitude, longitude } = d.s.flight.place, a = latitude / D, o = longitude / D, on = d.u.settings.satellites
  return (on.WAAS && a > 7 && a < 72 && o > -170 && o < -50) || (on.EGNOS && a > 25 && a < 72 && o > -32 && o < 42) || (on.MSAS && a > 20 && a < 50 && o > 120 && o < 155) || (on.GAGAN && a > 5 && a < 40 && o > 60 && o < 100)
}
