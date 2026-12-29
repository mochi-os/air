// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The ships at sea (claude/plans/air-ships.md): which sail, whose carrier each
// aircraft flies from and what she has for them; her model is kit.ts's. The list
// is fleet.json, which the flight core and the match server read too
// (world/games/air/ships, copied there by claude/scripts/air/ships.py), so a
// ship's number here is hers there.

import document from '../assets/fleet.json'

// Entry is one ship of the list. A destroyer names the carrier she belongs to,
// a carrier the aircraft that fly from her as their own, the guests that may
// start on her too, how many catapults she has and the takeoff runs there are on
// her deck, feet; markings is the image she wears where two ships share a model;
// short is her name on the map; a ship for developers sails only where the match,
// or single player's Development features, has them.
export interface Entry {
  key: string
  model: string
  markings?: string
  name: string
  short: string
  side: string
  carrier?: string
  aircraft?: string[]
  guests?: string[]
  catapults?: number
  runs?: number[]
  developer?: boolean
}

// Layout is which of the two places the groups lie in: free flight's, or a
// match's and a joust's.
export type Layout = 'free' | 'match'

interface Area {
  station: number[]
  heading: number
  reach: number
  back: number
  ships: { ship: string; ahead: number; starboard: number }[]
}

export const SHIPS = document.ships as Entry[]
const LAYOUTS = document.layouts as Record<Layout, Area[]>
const EAST = document.east as string[]

// sailing is the ships at sea in a layout, in the order of their numbers, as
// the core counts them (fleet.go Load).
export function sailing(layout: Layout, developer: boolean): Entry[] {
  return LAYOUTS[layout]
    .flatMap((area) => area.ships.map((s) => SHIPS.find((v) => v.key === s.ship)!))
    .filter((v) => developer || !v.developer)
}

// place is where a ship lies on the chart as a layout begins, on the course it
// is laid out on, that into the trade wind (steering.go offset).
export function place(layout: Layout, key: string): { x: number; z: number } {
  const area = LAYOUTS[layout].find((a) => a.ships.some((s) => s.ship === key))!
  const { ahead, starboard } = area.ships.find((s) => s.ship === key)!
  const [x, z] = area.station
  const cos = Math.cos(area.heading), sin = Math.sin(area.heading)
  return { x: x + ahead * cos + starboard * sin, z: z - ahead * sin + starboard * cos }
}

// home is the carrier an aircraft flies from as its own: its own navy's if she
// sails, or else the first of its side that does, or else the first of any
// (fleet.go Home).
export function home(aircraft: string, ships: Entry[]): Entry {
  const carriers = ships.filter((v) => !v.carrier)
  return carriers.find((v) => v.aircraft?.includes(aircraft)) ?? carriers.find((v) => v.side === side(aircraft)) ?? carriers[0] ?? SHIPS[0]
}

// decks is the carriers an aircraft can start on: its own, then each it is a
// guest of.
export function decks(aircraft: string, ships: Entry[]): Entry[] {
  const own = home(aircraft, ships)
  return [own, ...ships.filter((v) => v !== own && v.guests?.includes(aircraft))]
}

// deck is the one of them a pilot starts on: the one chosen, by her key, or
// else the aircraft's own.
export function deck(aircraft: string, ships: Entry[], chosen?: string): Entry {
  const all = decks(aircraft, ships)
  return all.find((v) => v.key === chosen) ?? all[0]
}

// side is the side an aircraft flies on (fleet.go Side).
export function side(aircraft: string): string {
  return EAST.includes(aircraft) ? 'east' : 'west'
}

// team is the team a side's ships belong to in a team match, whose walls stand
// each before its own carriers.
export function team(side: string): 'red' | 'blue' {
  return side === 'east' ? 'blue' : 'red'
}
