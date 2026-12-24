// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The aircraft Air flies (claude/plans/air-j20.md, Groundwork). Each opens to
// players on its own: one not yet released is offered only in developer mode,
// ?developer=1. A match carries the aircraft it allows, which the server holds
// everyone to; only a developer's create form lists one not released.

import { airframe, STANDARD } from './airframes'

export { STANDARD }

// Aircraft is one entry of the catalogue. kind is its name on the wire, in the
// saved config and in the server's catalogue (world aircraft.go).
export interface Aircraft {
  kind: string
  name: string // the designation, the same in every language
  recorded: string // its name in a recording, as Tacview knows it
  released: boolean
  symbol: string // what a radar warning receiver draws for its radar
}

export const CATALOGUE: readonly Aircraft[] = [
  { kind: STANDARD, name: 'F/A-18C', recorded: 'FA-18C', released: airframe(STANDARD).released, symbol: '18' },
  { kind: 'f22', name: 'F-22A', recorded: 'F-22A', released: airframe('f22').released, symbol: '22' },
  { kind: 'su57', name: 'Su-57', recorded: 'Su-57', released: airframe('su57').released, symbol: '57' },
  { kind: 'f35a', name: 'F-35A', recorded: 'F-35A', released: airframe('f35a').released, symbol: '35' },
  { kind: 'f35c', name: 'F-35C', recorded: 'F-35C', released: airframe('f35c').released, symbol: '35' },
]

// developer reports whether this page may fly the aircraft not yet released:
// whether it was opened with ?developer=1, or the ?developer="1" the router
// writes. A gate apart from air-to-ground's (ground.ts) and the tanker's, so
// that opening one opens nothing of the others.
export function developer(search: string = window.location.search): boolean {
  return (new URLSearchParams(search).get('developer') ?? '').replace(/"/g, '') === '1'
}

// offered is the aircraft a page may choose from, in the catalogue's order.
export function offered(open: boolean = developer(), catalogue = CATALOGUE): Aircraft[] {
  return catalogue.filter((a) => open || a.released)
}

// choose is the aircraft a page flies for the one asked for: that one where it
// is offered, else the standard one. The saved choice is left as it was, so a
// page without developer mode does not lose it.
export function choose(kind: unknown, open: boolean = developer(), catalogue = CATALOGUE): string {
  return offered(open, catalogue).find((a) => a.kind === kind)?.kind ?? STANDARD
}

// armed reports whether an aircraft can bring a gun to a match, as the server
// reads it (aircraft.go armed).
export function armed(kind: string): boolean {
  return airframe(kind).gun !== null
}

// allowed is the aircraft a match's parameters allow, as the server reads them
// (aircraft.Allowed): those it lists that this build knows, else every released
// one, and of either only those with a gun where the match is of guns alone.
export function allowed(parameters: Record<string, unknown> | undefined, catalogue = CATALOGUE): Aircraft[] {
  const listed = Array.isArray(parameters?.aircraft) ? parameters.aircraft : []
  const open = parameters?.weapons === 'guns' ? catalogue.filter((a) => armed(a.kind)) : catalogue
  const known = open.filter((a) => listed.includes(a.kind))
  return known.length ? known : open.filter((a) => a.released)
}

// asked is the aircraft a join asks a match for: the one the player chose where
// the match allows it, else the match's first, as the join's dialog shows it.
export function asked(kind: string | undefined, parameters: Record<string, unknown> | undefined, catalogue = CATALOGUE): string {
  const list = allowed(parameters, catalogue)
  return (list.find((a) => a.kind === kind) ?? list[0]).kind
}

// closed reports whether a match lists an aircraft not open to players, one
// this build does not know among them: such a match is shown to developers
// alone.
export function closed(parameters: Record<string, unknown> | undefined, catalogue = CATALOGUE): boolean {
  const listed = Array.isArray(parameters?.aircraft) ? parameters.aircraft : []
  return listed.some((kind) => !catalogue.find((a) => a.kind === kind)?.released)
}

// symbol is what the warning receiver draws for an aircraft's radar; one this
// build does not know is drawn unknown.
export function symbol(kind: string | undefined, catalogue = CATALOGUE): string {
  return catalogue.find((a) => a.kind === (kind || STANDARD))?.symbol ?? 'U'
}

// recorded is the name a recording gives an aircraft, and identify is it read
// back: a name this build does not know is drawn as the standard aircraft.
export function recorded(kind: string | undefined, catalogue = CATALOGUE): string {
  return (catalogue.find((a) => a.kind === kind) ?? catalogue[0]).recorded
}
export function identify(name: string | undefined, catalogue = CATALOGUE): string {
  return catalogue.find((a) => a.recorded === name)?.kind ?? STANDARD
}

// title is an aircraft's designation, or the name it was asked by.
export function title(kind: string, catalogue = CATALOGUE): string {
  return catalogue.find((a) => a.kind === kind)?.name ?? kind
}
