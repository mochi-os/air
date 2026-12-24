// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the client must know of an aircraft before the flight core has loaded,
// or for a jet it only draws: its stations and what they take, its fuel, its gun,
// its countermeasures, how high and fast a match may open it, its radar and how large it stands to another's. airframes.json is written from the world server's own catalogue
// (world/games/air/aircraft/sheet_test.go), whose test fails when the two part.
import data from './airframes.json'
import type { Stages } from './lift'

// STANDARD is the aircraft flown where none is named, or one that is named
// cannot be.
export const STANDARD = 'fa18c'

// Class is what a store is for: a fuel tank, an infrared or a radar missile, or
// an air-to-ground store.
export type Class = 'fuel' | 'heater' | 'radar' | 'ground'

// Slot is what one station carries: a fixture, and a store id for each of its
// places, "" for an empty one. Loadout is a slot for each station, by its
// number as a string: the shape the saved config and the wire carry.
export interface Slot {
  fixture: string
  stores: string[]
}
export type Loadout = Record<string, Slot>

// Fixture is what hangs on a station and holds its stores. Each place gives,
// for a store id it takes, the catalogue entries that store attaches: the store
// first, then any hardware that comes with it.
export interface Fixture {
  name: string // "" for a bare station
  hardware?: string[] // the entries it attaches itself
  places?: Record<string, string[]>[] // in the order their stores leave
  ejector?: boolean // throws a radar missile clear, where a rail lets it slide off
  ground?: boolean // carries air-to-ground stores alone
  leaves?: string // the fixture a jettison of this one leaves on the station: the pylon a rack hangs on
}

// Station is one hard point, or one bay. The first fixture is its default.
export interface Station {
  fixtures: Fixture[]
  fixed?: boolean // throws nothing off: a wingtip rail
}

export interface Stations {
  stations: Station[] // in number order, from station 1
  heaters: number[][] // the infrared missiles' firing order: rings of stations, a round from each in turn until the ring is empty
  radars: number[][] // the radar missiles'
  fits: Record<string, Record<string, { fixture: string; stores: string[] | null }>> // what a bot carries, by the match's weapons
  standard: Record<string, { fixture: string; stores: string[] | null }>
}

export interface Gun {
  rounds: number
  rate: number // rounds a second
  muzzle: number // m/s
  drag: number // m, the drag length at sea level
  door: number // s its door takes to open before it fires
  store: string // the entry it comes on, "" for one built in
}

// Radar is an aircraft's air-to-air radar (world/games/air/flight/radar.go).
export interface Radar {
  range: number // m: where half its looks paint the standard fighter abeam
  gimbal: number // rad: the most its beam turns off the nose in azimuth, and its widest scan's half-width
  tilt: number // rad: and in elevation
  beam: number // rad: the beam's height, one bar of its scan
  sweep: number // rad/s along a bar
}

// Signature is how large an aircraft stands to a radar, as the range it is seen
// at (world/games/air/flight/radar.go).
export interface Signature {
  beam: number // abeam: a share of the range at which the standard fighter is seen abeam
  nose: number // the share of that lost flying straight at the radar; below zero, gained
  tail: number // and flying straight away from it
  still: number // the share seen at near a standstill
}

// REFLECTOR is the area the standard fighter returns a pulse with abeam, m².
export const REFLECTOR = 3 / 0.8 ** 4

export interface Airframe {
  released: boolean
  fuel: number // kg, internal
  gun: Gun | null
  cartridges: number // the flares and chaff its dispensers hold between them
  start: { altitude: number; speed: number } // the most height (m) and speed (m/s) a flight opens it at; 0 is no limit
  carrier: boolean
  hook: boolean
  refuel: '' | 'probe' | 'receptacle'
  engines?: number // given for a jet with one
  lift?: Stages // powered lift, worked by the hook's lever: how long its conversion's stages take
  stores: Stations
  breaks?: Partial<Record<'left' | 'right', { surface: number; stations: number[] }>> // a wing's outer half when it breaks off: its surface, whose bit a match's poses carry it by, and the stations that go with it
  radar: Radar
  signature: Signature
  echoes: Record<string, number> // m²: what each entry its stations attach adds to the signature, those that add any
}

const sheets = data as unknown as { aircraft: Record<string, Airframe>; stores: Record<string, Class> }

// CLASS is every store's class, by its loadout id.
export const CLASS = sheets.stores

// known reports whether this build has an aircraft of a name.
export function known(kind: unknown): kind is string {
  return typeof kind === 'string' && Object.prototype.hasOwnProperty.call(sheets.aircraft, kind)
}

// airframe is an aircraft's sheet; one this build does not know is read as the
// standard aircraft, as it is drawn.
export function airframe(kind: string = STANDARD): Airframe {
  return sheets.aircraft[known(kind) ? kind : STANDARD]
}

// opens is the height and speed a flight opens an aircraft at, asked for these:
// each no more than its own, as the world server's Airframe.Opens gives.
export function opens(kind: string | undefined, altitude: number, speed: number): { altitude: number; speed: number } {
  const { start } = airframe(kind)
  return {
    altitude: start.altitude > 0 ? Math.min(altitude, start.altitude) : altitude,
    speed: start.speed > 0 ? Math.min(speed, start.speed) : speed,
  }
}
