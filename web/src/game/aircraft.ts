// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The aircraft Air flies (claude/plans/air-j20.md, Groundwork). Each opens to
// players on its own: one not yet released is offered only with Development
// features on (lib/developer.ts). A match carries the aircraft it allows where its creator left
// any out, and the server holds everyone to them; only a developer's create
// page offers one not released.

import { developing } from '../lib/developer'
import { rotorcraft } from './rotorcraft'
import { airframe, STANDARD } from './airframes'

export { STANDARD }

// Aircraft is one entry of the catalogue. kind is its name on the wire, in the
// saved config and in the server's catalogue (world aircraft.go).
export interface Aircraft {
  kind: string
  name: string // the designation, the common name of one that has one, and how a version of its own flies from a ship, the same in every language
  recorded: string // its name in a recording, as Tacview knows it
  released: boolean
  symbol: string // what a radar warning receiver draws for its radar
  propeller?: boolean // it has one, whose turning effects a player may turn off (Inputs.Straight)
  lettered?: boolean // its cockpit is lettered in its own language, and in English for a player who asks (station.ts Cockpit.languages)
}

export const CATALOGUE: readonly Aircraft[] = [
  { kind: STANDARD, name: 'F/A-18C Hornet', recorded: 'FA-18C', released: airframe(STANDARD).released, symbol: '18' },
  { kind: 'f22', name: 'F-22A Raptor', recorded: 'F-22A', released: airframe('f22').released, symbol: '22' },
  { kind: 'f16c52', name: 'KF-16C Block 52 Fighting Falcon', recorded: 'F-16C-52', released: airframe('f16c52').released, symbol: '16' },
  { kind: 'f16c52plus', name: 'F-16C Block 52+ Fighting Falcon', recorded: 'F-16C-52+', released: airframe('f16c52plus').released, symbol: '16' },
  { kind: 'j20', name: 'J-20', recorded: 'J-20', released: airframe('j20').released, symbol: '20', lettered: true },
  { kind: 'su57', name: 'Su-57 Felon', recorded: 'Su-57', released: airframe('su57').released, symbol: '57', lettered: true },
  { kind: 'j15t', name: 'J-15T Flying Shark', recorded: 'J-15T', released: airframe('j15t').released, symbol: '15', lettered: true },
  { kind: 'f35a', name: 'F-35A Lightning II', recorded: 'F-35A', released: airframe('f35a').released, symbol: '35' },
  { kind: 'f35c', name: 'F-35C Lightning II CATOBAR', recorded: 'F-35C', released: airframe('f35c').released, symbol: '35' },
  { kind: 'f35b', name: 'F-35B Lightning II V/STOL', recorded: 'F-35B', released: airframe('f35b').released, symbol: '35' },
  { kind: 'j35', name: 'J-35', recorded: 'J-35', released: airframe('j35').released, symbol: 'J35', lettered: true },
  { kind: 'rafale', name: 'Rafale EH', recorded: 'Rafale', released: airframe('rafale').released, symbol: 'RF' },
  { kind: 'typhoon', name: 'Typhoon FGR4', recorded: 'Typhoon', released: airframe('typhoon').released, symbol: 'EF' },
  { kind: 'a10c', name: 'A-10C Thunderbolt II', recorded: 'A-10C', released: airframe('a10c').released, symbol: 'A10' },
  { kind: 'sr22', name: 'SR22', recorded: 'SR22', released: airframe('sr22').released, symbol: 'U', propeller: true }, // no radar: a warning receiver never hears one
  { kind: 'sr22t', name: 'SR22T', recorded: 'SR22T', released: airframe('sr22t').released, symbol: 'U', propeller: true },
  { kind: 'h125', name: 'H125', recorded: 'H125', released: airframe('h125').released, symbol: 'U' }, // no radar either
]

// developer reports whether this page may fly the aircraft not yet released:
// whether Development features is on. A gate apart from air-to-ground's
// (ground.ts) and the tanker's, so that opening one opens nothing of the others.
export function developer(): boolean {
  return developing()
}

// offered is the aircraft a page may choose from, in the catalogue's order.
export function offered(open: boolean = developer(), catalogue = CATALOGUE): Aircraft[] {
  return catalogue.filter((a) => open || a.released)
}

// Planned is an aircraft being made for players to fly, which this build cannot
// fly yet.
export interface Planned {
  kind: string // the name its entry in the catalogue will have
  name: string
  gun: boolean
}

const PLANNED: readonly Planned[] = [
  { kind: 'f16c52', name: 'KF-16C Block 52 Fighting Falcon', gun: true },
  { kind: 'f16c52plus', name: 'F-16C Block 52+ Fighting Falcon', gun: true },
  { kind: 'h125', name: 'H125', gun: false },
  { kind: 'sr22', name: 'SR22', gun: false },
  { kind: 'sr22t', name: 'SR22T', gun: false },
  { kind: 'typhoon', name: 'Typhoon FGR4', gun: true },
]

// planned is those a page lists, greyed, beside the ones it offers (#369): with
// Development features on, each until its entry in the catalogue takes its place.
export function planned(open: boolean = developer(), catalogue = CATALOGUE): Planned[] {
  return open ? PLANNED.filter((p) => !catalogue.some((a) => a.kind === p.kind)) : []
}

// lettered reports whether a page may fly an aircraft whose cockpit is lettered
// in its own language.
export function lettered(open: boolean = developer(), catalogue = CATALOGUE): boolean {
  return offered(open, catalogue).some((a) => a.lettered)
}

// helicopters reports whether a page may fly one.
export function helicopters(open: boolean = developer(), catalogue = CATALOGUE): boolean {
  return offered(open, catalogue).some((a) => rotorcraft(a.kind))
}

// propelled is whether an aircraft has a propeller, and propellers whether a
// page may fly one.
export const propelled = (kind: string, catalogue = CATALOGUE): boolean => !!catalogue.find((a) => a.kind === kind)?.propeller
export function propellers(open: boolean = developer(), catalogue = CATALOGUE): boolean {
  return offered(open, catalogue).some((a) => a.propeller)
}

// choose is the aircraft a page flies for the one asked for: that one where it
// is offered, else the standard one. The saved choice is left as it was, so a
// page without Development features does not lose it.
export function choose(kind: unknown, open: boolean = developer(), catalogue = CATALOGUE): string {
  return offered(open, catalogue).find((a) => a.kind === kind)?.kind ?? STANDARD
}

// armed reports whether an aircraft can bring a gun to a match, as the server
// reads it (aircraft.go armed).
export function armed(kind: string): boolean {
  return airframe(kind).gun !== null
}

// suited is the aircraft single player flies for the one asked for in a fight of
// these weapons: the one a page flies (choose), or the standard one where that
// brings no gun to a fight of guns alone (#358).
export function suited(kind: unknown, weapons: string, open: boolean = developer(), catalogue = CATALOGUE): string {
  const chosen = choose(kind, open, catalogue)
  return weapons === 'guns' && !armed(chosen) ? STANDARD : chosen
}

// fights reports whether an aircraft has anything to fight another with, a gun
// or a station that fires a missile, as the server reads it (aircraft.go
// Fights). One with neither is flown by players alone, never by the bandit or a
// match's bots.
export function fights(kind: string): boolean {
  const { gun, stores } = airframe(kind)
  return gun !== null || stores.heaters.length + stores.radars.length > 0
}

// rival is the aircraft single player's bandit flies for the one asked for: as
// the player's (suited), or the standard one for one that cannot fight.
export function rival(kind: unknown, weapons: string, open: boolean = developer(), catalogue = CATALOGUE): string {
  const flown = suited(kind, weapons, open, catalogue)
  return fights(flown) ? flown : STANDARD
}

// ruled is the weapons class a match's parameters set, as the server's Create
// reads it: the class they name, else the one the missiles boolean of an old
// client meant.
export function ruled(parameters: Record<string, unknown> | undefined): 'guns' | 'fox2' | 'open' {
  const weapons = parameters?.weapons
  if (weapons === 'guns' || weapons === 'fox2' || weapons === 'open') return weapons
  return parameters?.missiles === true ? 'open' : 'guns'
}

// allowed is the aircraft a match's parameters allow, as the server reads them
// (aircraft.Allowed): those it lists that this build knows, else every released
// one, and of either only those with a gun where the match is of guns alone.
export function allowed(parameters: Record<string, unknown> | undefined, catalogue = CATALOGUE): Aircraft[] {
  const listed = Array.isArray(parameters?.aircraft) ? parameters.aircraft : []
  const open = ruled(parameters) === 'guns' ? catalogue.filter((a) => armed(a.kind)) : catalogue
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
// The tanker, which nobody flies and no list offers, has its own.
const TANKER = { kind: 'kc30a', recorded: 'KC-30A' }
export function recorded(kind: string | undefined, catalogue = CATALOGUE): string {
  if (kind === TANKER.kind) return TANKER.recorded
  return (catalogue.find((a) => a.kind === kind) ?? catalogue[0]).recorded
}
export function identify(name: string | undefined, catalogue = CATALOGUE): string {
  return catalogue.find((a) => a.recorded === name)?.kind ?? (name === TANKER.recorded ? TANKER.kind : STANDARD)
}

// title is an aircraft's name, or the kind it was asked by.
export function title(kind: string, catalogue = CATALOGUE): string {
  return catalogue.find((a) => a.kind === kind)?.name ?? kind
}

// spoken is what a pilot calls an aircraft on the radio, the same in every
// language: its common name, "Lightning" for the F-35C Lightning II CATOBAR, or
// its designation where it has none.
export function spoken(kind: string, catalogue = CATALOGUE): string {
  const name = title(kind, catalogue)
  return /\d\S* (\D+?)(?: II\b.*)?$/.exec(name)?.[1] ?? name
}
