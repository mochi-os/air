// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The pages a pilot may put on the locater bar, open first or reach from the map's
// corners (2-89, 2-95, 3-44): the letters each goes by, its name and where it leads.

import type { Name } from './pages'
import { type About, type Desk, go, open, top } from './state'

export interface Way { title: string; page: Name; tab?: string; about?: About }
export const PLACES: Record<string, Way> = {
  APT: { title: 'Waypoint Info - Airport', page: 'waypoint', about: { kind: 'airport' } }, CHK: { title: 'Checklist', page: 'checklist' }, CNXT: { title: 'Connext Weather', page: 'weather', about: { source: 'connext' } }, E6B: { title: 'DALT/TAS/Winds', page: 'air' }, EMRG: { title: 'Emergency', page: 'emergency' },
  FIS: { title: 'FIS-B Weather', page: 'weather', about: { source: 'broadcast' } }, FPL: { title: 'Flight Plan', page: 'plan' }, FUEL: { title: 'Fuel Planning', page: 'fuel' }, LTNG: { title: 'Stormscope', page: 'weather', about: { source: 'storm' } }, MAP: { title: 'Map', page: 'map' }, NAV: { title: 'Default Navigation', page: 'needles' },
  NRST: { title: 'Nearest Airport', page: 'near', about: { kind: 'airport' } }, PROC: { title: 'Procedure', page: 'procedures' }, SXM: { title: 'SiriusXM Weather', page: 'weather', about: { source: 'satellite' } }, TERR: { title: 'Terrain', page: 'terrain' }, TIME: { title: 'Flight Timers', page: 'timers' }, TRFC: { title: 'Traffic', page: 'traffic' },
  TRIP: { title: 'Trip Planning', page: 'trip' }, VNAV: { title: 'VNAV', page: 'vertical' }, VOR: { title: 'Waypoint Info - VOR', page: 'waypoint', about: { kind: 'vor' } },
}
// FURTHER are those that may be opened first or from a corner of the map, and not from the bar.
export const FURTHER: Record<string, Way> = {
  home: { title: 'Home', page: 'home' }, descent: { title: 'VCALC', page: 'descent' }, sources: { title: 'Weather', page: 'sources' }, approach: { title: 'Approach', page: 'procedure', about: { kind: 'approach' } }, arrival: { title: 'Arrival', page: 'procedure', about: { kind: 'arrival' } }, departure: { title: 'Departure', page: 'procedure', about: { kind: 'departure' } },
  light: { title: 'Backlight', page: 'light' }, nearest: { title: 'Nearest', page: 'nearest' }, notices: { title: 'Scheduled Messages', page: 'notices' }, services: { title: 'Services', page: 'services' }, utilities: { title: 'Utilities', page: 'utilities' }, own: { title: 'User Frequencies', page: 'frequencies' }, waypoints: { title: 'Waypoint Information', page: 'waypoints' },
}
export const place = (code: string): Way | null => PLACES[code] ?? FURTHER[code] ?? null
export function visit(d: Desk, code: string, fresh = false): void {
  const to = place(code)
  if (!to) return
  if (fresh) go(d, to.page, { ...to.about }, to.tab ?? '')
  else open(d, to.page, { ...to.about }, to.tab ?? '')
}
// slots are the shortcuts on the bar in their order, those turned off left out.
export const slots = (d: Desk): string[] => d.u.settings.slots.filter((code) => PLACES[code])
// slot is which of them the page shown is, or none.
export function slot(d: Desk): number {
  const p = top(d.u)
  return slots(d).findIndex((code) => { const to = PLACES[code]; return to.page === p.name && (!to.about || (to.about.kind === p.about.kind && to.about.source === p.about.source)) })
}
