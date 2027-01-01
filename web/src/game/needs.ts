// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a flight needs, by the settings in hand, which the menu fetches and
// parses ahead of Fly in the order given: what is drawn from its first frame,
// then what every flight runs on, then what is far off. No aircraft, ship or
// weapon is named here: each is what the settings, the fleet and the loadout
// make it.

import type { MissionConfig } from '../lib/config'
import { weapons_of } from '../lib/config'
import { developing } from '../lib/developer'
import aim120c_url from '../assets/aim120c.glb?url'
import aim9m_url from '../assets/aim9m.glb?url'
import cockpit_url from '../assets/fa18c-cockpit.glb?url'
import far_url from '../assets/fa18c-far.glb?url'
import standard_url from '../assets/fa18c.glb?url'
import flight_url from '../assets/flight.wasm?url'
import rounds_url from '../assets/rounds-far.glb?url'
import { rival, suited } from './aircraft'
import { aboard, airframe, ashore } from './airframes'
import { deck, sailing } from './fleet'
import { flight_parked } from './flight'
import { available as ground } from './ground'
import { built, needed, rounds, type Carriage } from './hang'
import { kit, takes } from './kit'
import type { Item } from './library'
import { FILES, PICTURES, address } from './map'
import { Parked, light, type Stand } from './parked'
import { ROWS, type Row } from './rows'
import { granted, normalize } from './stores'
import * as tanker from './tanker'

// Need is a file: one the library parses, a ship's or any other model, or one
// kept as its bytes.
export type Need = Item & { raw?: boolean }

export type Setting = Pick<MissionConfig, 'aircraft' | 'opponent' | 'task' | 'duel' | 'start' | 'ship' | 'stores'>

// drawn is the entry of an aircraft with a model of its own in this build. One
// without is drawn as the standard one, cockpit and all (engine.ts jet_kind).
const drawn = (kind: string): Row | null => ROWS[kind] ?? null

// airplane is what an aircraft is drawn from outside.
function airplane(kind: string): string[] {
  const row = drawn(kind)
  if (!row) return [standard_url]
  return [row.exterior.url, row.drogue?.url, row.parachute?.url].filter((url) => url !== undefined)
}

// weapons is each round the loadout hangs on the aircraft, and what a pod holds.
function weapons({ stores, ...config }: Setting, kind: string): string[] {
  const row = drawn(kind)
  const { carriage } = (row?.exterior.points as { points: { carriage: Carriage['parts'] } } | undefined)?.points ?? {}
  const loadout = granted(normalize(stores, kind), weapons_of(config), ground(), kind)
  const kinds = Object.entries(loadout).flatMap(([station, slot]) => rounds(Number(station), slot, carriage && { aircraft: kind, parts: carriage }).flatMap((round) => needed(round.kind)))
  return [...new Set(kinds)].flatMap((one) => (one === 'aim9m' ? [aim9m_url] : one === 'aim120c' ? [aim120c_url] : built[one] ? [built[one].url] : []))
}

// parked is the aircraft standing where the flight starts, on the airfield (ship
// '') or a ship's deck, once the flight core is in to say which.
function parked(ship: string): string[] {
  const stands = flight_parked('midway') as Stand[]
  return new Parked(stands, ship).names.flatMap((name) => light(name) ?? [])
}

// needs lists them, the first needed first.
export async function needs(config: Setting): Promise<Need[]> {
  const joust = config.task === 'joust'
  const rule = weapons_of(config)
  const own = suited(config.aircraft, rule)
  const row = drawn(own)
  const start = joust ? 'joust' : tanker.starts(ashore(config.start, own), own)
  const ships = sailing(joust ? 'match' : 'free', developing())
  const field = ['runway', 'apron', 'final'].includes(start)
  const whole = aboard(start) // she is under him, or ahead of him, as the flight opens
  const carrier = kit(deck(own, ships, whole ? config.ship : undefined).key)
  const refuels = !joust && tanker.available()
  const cockpit = row ? (await row.cockpit?.())?.model : cockpit_url
  const { carrier: naval, hook } = airframe(own)

  const model = (urls: (string | undefined)[]): Need[] => urls.flatMap((url) => (url ? [{ url }] : []))
  const raw = (urls: (string | undefined)[]): Need[] => urls.flatMap((url) => (url ? [{ url, raw: true }] : []))
  const files = FILES.map(address)
  const drawing = (url: string) => /\.(ktx2|png|jpg)$/.test(url)
  const vessel: Need[] = carrier ? [{ url: carrier.url, ship: true }] : []

  const list = [
    ...model([...airplane(own), ...weapons(config, own), ...(joust ? airplane(rival(config.opponent, rule)) : []), cockpit]),
    ...(whole ? vessel : []),
    ...(refuels && tanker.sees(start) ? model([tanker.built['kc30a.glb'], tanker.built['drogue.glb'], tanker.built['kc30a-far.glb']]) : []),
    ...raw([flight_url, ...files.filter((url) => !drawing(url))]),
    ...[...files.filter(drawing), ...PICTURES].map((url) => ({ url, picture: true })),
    ...model(whole ? parked(carrier?.key ?? '') : field ? parked('') : []),
    ...raw(ships.map(({ key }) => kit(key)?.far)),
    ...(refuels ? model([tanker.built['kc30a-far.glb']]) : []),
    ...raw([row ? row.far : far_url, rounds_url]),
    ...(!whole && carrier && naval && takes(carrier, hook) ? vessel : []),
  ]
  return list.filter((need, at) => list.findIndex(({ url }) => url === need.url) === at)
}
