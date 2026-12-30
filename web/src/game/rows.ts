// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The aircraft with a model of their own beside the F/A-18C, by kind, each its
// entry in the engine's table (engine.ts AIRCRAFT_MODELS) or null where this
// build has no model of it: what the setup pages picture (LoadoutPreview.tsx)
// and the menu downloads (needs.ts).
import { row as a10c } from './a10c'
import { row as h125 } from './h125'
import { rows as falcons } from './falcon'
import { row as j15t } from './j15t'
import { row as j20 } from './j20'
import { row as j35 } from './j35'
import { rows as lightnings } from './lightning'
import { row as rafale } from './rafale'
import { row as f22 } from './raptor'
import { rows as cirrus } from './sr22'
import type { Cockpit } from './station'
import { row as su57 } from './su57'
import { row as typhoon } from './typhoon'

export interface Row {
  exterior: { url: string; points: unknown }
  far?: string // its distant stages, where they are built
  drogue?: { url: string } // its braking parachute
  parachute?: { url: string } // its own, that it comes down under
  cockpit?: () => Promise<Cockpit | null> // null where it is not built
}

export const ROWS: Record<string, Row | null> = { ...lightnings, ...cirrus, ...falcons, f22, j15t, j20, j35, rafale, su57, a10c, h125, typhoon }
