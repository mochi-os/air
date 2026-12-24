// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The registration a player has on their aircraft: set beside the callsign, told
// to everyone in the match's roster, and drawn on each player's aircraft that
// carries one (lettering.ts).
export const REGISTRATION = 'M-OCHI' // a player's who has set none
export const LONGEST = 10 // the longest registration kept; the world server keeps the same (world games/air registration)

// tidy is what a registration may hold of what was typed: capital letters A to
// Z, digits and hyphens.
export function tidy(typed: string): string {
  return typed
    .toUpperCase()
    .replace(/[^A-Z0-9-]/g, '')
    .slice(0, LONGEST)
}

// registered is the registration an aircraft shows: its player's, or the
// standing one where they have set none, or none is known.
export function registered(set: unknown): string {
  return (typeof set === 'string' && tidy(set)) || REGISTRATION
}

// wear keeps the registration the player's own aircraft was last painted with, and
// worn answers it, for a cockpit that names the aircraft.
let own = REGISTRATION
export function wear(set: unknown): void {
  own = registered(set)
}
export const worn = (): string => own
