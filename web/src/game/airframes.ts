// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the client must know of an aircraft before the flight core has loaded,
// or for a jet it only draws: its stations and what they take, its fuel, its gun,
// its countermeasures, how high and fast a match may open it, its radar and how large it stands to another's. airframes.json is written from the world server's own catalogue
// (world/games/air/aircraft/sheet_test.go), whose test fails when the two part.
import data from './airframes.json'
import type { Rhythm } from './buffet'
import type { Stages } from './lift'
import type { Units } from './units'

// STANDARD is the aircraft flown where none is named, or one that is named
// cannot be.
export const STANDARD = 'fa18c'

// Class is what a store is for: a fuel tank, an infrared or a radar missile, or
// an air-to-ground store.
export type Class = 'fuel' | 'heater' | 'radar' | 'ground'

// Slot is what one station carries: a fixture, and a store id for each of its
// places, "" for an empty one. Loadout is a slot for each station, by its
// number as a string: the shape the saved config and the wire carry. spent is how
// many each place's store, one that lets what it holds go one at a time, has let
// go: none where it is missing. jammed marks a rack a hit has jammed: nothing it
// holds leaves it, and it still leaves its pylon with all of it.
export interface Slot {
  fixture: string
  stores: string[]
  spent?: number[]
  jammed?: boolean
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
  captive?: boolean // carries its store without letting it go
  leaves?: string // the fixture a jettison of this one leaves on the station: the pylon a rack hangs on
  gun?: boolean // the pod the jet's gun comes in, which a match of guns alone always hangs
  alike?: boolean // its places take one store between them
  jammer?: boolean // the pod the jet's jammer comes in, without which it has none
  sole?: boolean // a jet carries one of this name, whichever station takes it: a targeting pod
  whole?: boolean // goes with what it holds, however that is thrown off: a tank's pylon with the charges in its own top
}

// Station is one hard point, or one bay. The first fixture is its default.
export interface Station {
  fixtures: Fixture[]
  fixed?: boolean // throws nothing off: a wingtip rail
  blocks?: number[] // the stations left bare while it carries anything, for want of room
}

export interface Stations {
  stations: Station[] // in number order, from station 1
  heaters: number[][] // the infrared missiles' firing order: rings of stations, a round from each in turn until the ring is empty
  radars: number[][] // the radar missiles'
  fits: Record<string, Record<string, { fixture: string; stores: string[] | null }>> // what a bot carries, by the match's weapons
  standard: Record<string, { fixture: string; stores: string[] | null }>
}

// Bay is one weapon bay (world/games/air/bays/bays.go), moved by bays.ts.
export interface Bay {
  name: string // its drives are bay.<name>.*
  stations: number[] // the stations inside it
  open: number // s its doors take to open
  shut: number // s they take to shut
  extend?: number // s its launcher takes to swing out past the open doors, and back; none for a round that drops from inside
  over?: boolean // the doors shut again while the launcher stands outside
  echo: number // m² the open bay adds to the radar signature
}

export interface Gun {
  rounds: number
  rate: number // rounds a second
  muzzle: number // m/s
  drag: number // m, the drag length at sea level
  depression?: number // rad its barrels point below the nose, none for along it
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

// Infrared is a passive infrared search sensor's field, rad off the nose each way it
// sees, and the seconds it takes to sweep it (world/games/air/flight/infrared.go).
export interface Infrared {
  left: number
  right: number
  up: number
  down: number
  sweep: number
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

// Parachute is an aircraft's own, which its eject control pulls (world/games/air/flight/parachute.go).
export interface Parachute {
  full: number // s from the pull until it has filled
  sink: number // m/s, the hardest it lets the aircraft down whole
  // where its straps meet, m from the datum, forward, up and right: on its short
  // rear strap, and once that has let out
  short: [number, number, number]
  long: [number, number, number]
  cut: number // s from the pull, when the rear strap lets go
  drop: number // s it takes
}

export interface Airframe {
  released: boolean
  fuel: number // kg, internal
  units: Units // what its cockpit reads each in
  gun: Gun | null
  cartridges: number // the flares and chaff its dispensers hold between them
  start: { altitude: number; speed: number } // the most height (m) and speed (m/s) a flight opens it at; 0 is no limit
  carrier: boolean
  hook: boolean
  approach?: { alpha: number; flap: number } // how it is flown to land, degrees: its on-speed angle of attack, and the least its flaps are down for the automatic throttle to hold it
  flaps?: boolean // its pilot sets the flaps; without, the flight computer lowers them with the wheels, or there are none
  claw?: { below: number; aft: number } // where the hook's point rides on a carrier's glideslope, as ship.ts HOOK, which is the F/A-18C's; none for a jet that does not land on one
  rollout?: boolean // it has a braking parachute
  tail?: number // degrees nose up at which its tail meets the runway; 14.9 without one
  shake?: Rhythm // how it shakes in buffet; the usual rhythm without one
  load?: boolean // with the stick released it holds 1 g, which the pitch trim adds to in flight
  elevator?: boolean // its pitch trim sets the elevator, and so the speed it holds
  refuel: '' | 'probe' | 'receptacle'
  seat: boolean // the eject control fires the pilot's seat
  parachute?: Parachute // or pulls this
  engines?: number // given for a jet with one
  pump?: number // the engine, counted from 1, whose pump works its legs and wheel brakes; none for the last one's
  boost?: number // what full reheat adds, as a share of its dry thrust; none without one
  dry?: boolean // no afterburner: the throttle's whole travel is its power
  lift?: Stages // powered lift, worked by the hook's lever: how long its conversion's stages take
  bays?: Bay[] // in the order a pose's bits name them; none for an aircraft that carries everything outside
  stores: Stations
  across: number[] // m: how far off the centreline each station, from station 1, hangs what it carries furthest out, port negative
  breaks?: Partial<Record<'left' | 'right', { surface: number; stations: number[] }>> // a wing's outer half when it breaks off: its surface, whose bit a match's poses carry it by, and the stations that go with it
  radar: Radar
  infrared?: Infrared[] // its passive infrared search sensors, none for most
  signature: Signature
  echoes: Record<string, number> // m²: what each entry its stations attach adds to the signature, those that add any
}

const sheets = data as unknown as { aircraft: Record<string, Airframe>; stores: Record<string, Class>; tankers: Record<string, Signature> }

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

// signature is how large an aircraft stands to a radar, a tanker's included,
// which nobody flies and so has no sheet.
export function signature(kind: string = STANDARD): Signature {
  return sheets.tankers[kind] ?? airframe(kind).signature
}

// ABOARD is every start aboard the carrier or in her pattern.
const ABOARD = ['carrier', 'deck', 'groove', 'case1', 'case2', 'case3', 'landing']

// aboard reports whether a start is one of the carrier's.
export function aboard(start: string): boolean {
  return ABOARD.includes(start)
}

// ashore is the start a flight opens an aircraft at, asked for this one: one
// that does not work from the carrier takes Midway's runway in place of a start
// of hers, and one that lands on her without a hook her takeoff run in place of
// an approach to her wires.
export function ashore<T extends string>(start: T, kind?: string): T | 'runway' {
  if (!aboard(start)) return start
  const { carrier, hook } = airframe(kind)
  if (!carrier) return 'runway'
  return hook || start === 'deck' ? start : ('carrier' as T) // the approaches are flown to her wires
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
