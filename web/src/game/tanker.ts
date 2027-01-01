// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The KC-30A tanker and its drogue (claude/plans/air-kc30a.md), for developers
// only until they are opened to every player.

import { developing } from '../lib/developer'
import { airframe, opens } from './airframes'

// available reports whether this page may show or use the tanker: whether
// Development features is on. Its own gate, apart from air-to-ground's
// (ground.ts), so opening either opens nothing of the other.
export function available(): boolean {
  return developing()
}

// VOICE is the crew's recordings (tools/voices) by name.
export const VOICE: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>('../assets/voice/tanker/*.mp3', { query: '?url&no-inline', import: 'default', eager: true })).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1, -4), url])
)

// meets reports whether a start is one of free flight's by the tanker: close
// behind it, some way back and catching it up, or far off with it to be found;
// and sees whether the tanker is near enough in it to be seen in full at once.
export function meets(start: string): boolean {
  return sees(start) || start === 'distant'
}
export function sees(start: string): boolean {
  return start === 'tanker' || start === 'closing'
}

// joins reports whether free flight may start an aircraft by the tanker: one
// that can take its fuel, and starts is the start a flight opens it at, asked
// for this one: in the air over Midway in place of by a tanker it may not use.
export function joins(kind?: string): boolean {
  return available() && airframe(kind).refuel !== ''
}
export function starts<T extends string>(start: T, kind?: string): T | 'air' {
  return meets(start) && !joins(kind) ? 'air' : start
}

// apart is where a start off the tanker puts an aircraft against it, as the
// flight core takes it (world wasm/tanker.go tanker_apart; m, m/s, and rad to
// the left of the tanker's nose): 2 nautical miles behind, 1,000 ft below and 50
// kt too fast; or AFAR nautical miles off on any side, at the height and speed of
// free flight's start in the air, pointing at least 60 degrees away from it.
export const AFAR = 30
const MILE = 1852
export interface Apart { distance: number; bearing: number; heading?: number; altitude?: number; speed?: number; below?: number; faster?: number }
export function apart(start: string, kind: string, chance: () => number = Math.random): Apart | null {
  if (start === 'closing') return { distance: 2 * MILE, bearing: Math.PI, below: 1000 * 0.3048, faster: 50 * 0.514444 }
  if (start !== 'distant') return null
  const bearing = chance() * 2 * Math.PI
  const off = ((1 + 2 * chance()) * Math.PI) / 3
  return { distance: AFAR * MILE, bearing, heading: bearing + Math.PI + (chance() < 0.5 ? off : -off), ...opens(kind, 3048, 220) }
}

// hail is the crew's first call to a pilot who starts far off: how they fly
// (world tanker Altitude and Speed), and the bearing he finds them on, which he
// gives as his own displays count it, to the nearest ten degrees; with the
// recordings that say it.
export const STATION = { altitude: 20000, speed: 275 } // ft, and kt indicated
export function hail(bearing: number): { key: string; values: { altitude: number; speed: number; bearing: string; distance: number }; spoken: string[] } {
  const round = String((Math.round(bearing / 10) * 10) % 360 || 360).padStart(3, '0')
  return {
    key: 'AT {altitude}, {speed}, BEARING {bearing} FROM YOU, {distance}',
    values: { ...STATION, bearing: round, distance: AFAR },
    spoken: [`at-${STATION.altitude}-feet-${STATION.speed}-knots`, `bearing-${round}-${AFAR}-miles`],
  }
}

// built is each model tools/kc30a has built, by its file's name, to its url. A
// rebuild sits beside the game's as <name>-new.glb, out of git, for the model
// viewer alone.
const files = import.meta.glob<string>('../assets/{kc30a,kc30a-far,drogue}{,-new}.glb', {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// data is each one's points file, by its name in the same way.
const beside = import.meta.glob<unknown>('../assets/{kc30a,drogue}.json', { import: 'default', eager: true })
export const data: Record<string, unknown> = Object.fromEntries(Object.entries(beside).map(([path, points]) => [path.slice(path.lastIndexOf('/') + 1), points]))
