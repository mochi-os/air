// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Each ship of the fleet (fleet.ts) as the engine draws and flies her: her ship
// file, her models and her radio aids. Apart from the list, since the menu reads
// that and has no use for the files.

import { SHIPS } from './fleet'
import { type Any, read, type Ship } from './ship'

// Aids is a carrier's radio aids: her TACAN and its ident (ACP 113), shown
// beside the HUD's slant range, her landing aid's channel where she has one,
// and her tower, approach, marshal and landing signal officer frequencies, kHz,
// the first four comm presets of the mission load. All are plausible values, not
// a real hull's: none is published.
export interface Aids {
  ident: string
  tacan: { channel: number; band: 'X' | 'Y' }
  icls?: number
  channels: number[]
}

const AIDS: Record<string, Aids> = {
  ford: { ident: 'GF', tacan: { channel: 74, band: 'X' }, icls: 11, channels: [305000, 262500, 275800, 318500] },
  fujian: { ident: 'FJ', tacan: { channel: 58, band: 'X' }, icls: 5, channels: [308500, 265250, 279400, 321750] },
  wales: { ident: 'PW', tacan: { channel: 41, band: 'X' }, channels: [312250, 268750, 283600, 325500] },
}

// LENGTHS is each model's length overall, metres, which her size on the screen
// is judged by; the Ford's is her flight deck's, end to end.
const LENGTHS: Record<string, number> = { ford: 332.6, fujian: 320, wales: 284, type45: 152.4, type055: 180, burke: 155.3 }

// BEAMS is each model's greatest breadth, metres, a carrier's across her flight
// deck: the width of the outline a radar sees her by.
const BEAMS: Record<string, number> = { ford: 78, fujian: 78, wales: 73, type45: 21.2, type055: 20, burke: 20 }

// UNGRADED are the ships whose landings are given no grade: no source says how
// the Royal Navy marks one, nor what earns each of the Chinese navy's points
const UNGRADED = ['wales', 'fujian']

// Kit is a ship as the engine draws and flies her: her ship file read, her
// model, her distant model and the image of her own markings where another ship
// wears the model's, with her aids where she is a carrier.
export type Kit = Ship &
  Partial<Aids> & {
    key: string
    name: string
    short: string
    side: string
    carrier: string // the key of the carrier a destroyer belongs to, empty for a carrier
    url: string
    far?: string
    markings?: string
    length: number
    beam: number
    stages?: Record<string, number>
    ungraded: boolean // no landing on her is graded
  }

// The files: a model that has shipped by its name, one still being made beside
// it as <name>-new, kept out of git, so a clone without it has no such ship.
const files = import.meta.glob<Any>('../assets/{ford,fujian,wales,type45,type055,burke}{,-new}.json', { import: 'default', eager: true })
const models = import.meta.glob<string>('../assets/{ford,fujian,wales,type45,type055,burke}{,-far}{,-new}.glb', { query: '?url', import: 'default', eager: true })
const images = import.meta.glob<string>('../assets/{ford,fujian,wales,type45,type055,burke}-*.{ktx2,jpg}', { query: '?url', import: 'default', eager: true })

function found<T>(list: Record<string, T>, name: string, kind: string): T | undefined {
  return list[`../assets/${name}.${kind}`] ?? list[`../assets/${name}-new.${kind}`]
}

const kits = new Map<string, Kit | null>()

// kit is a ship by her key, null where this build has no model of her.
export function kit(key: string): Kit | null {
  if (kits.has(key)) return kits.get(key)!
  const entry = SHIPS.find((v) => v.key === key)
  const file = entry && found(files, entry.model, 'json')
  const url = entry && found(models, entry.model, 'glb')
  const made: Kit | null =
    entry && file && url
      ? {
          ...read(file),
          ...AIDS[entry.key],
          key: entry.key,
          name: entry.name,
          short: entry.short,
          side: entry.side,
          carrier: entry.carrier ?? '',
          url,
          far: found(models, `${entry.model}-far`, 'glb'),
          markings: entry.markings && (found(images, `${entry.model}-${entry.markings}`, 'ktx2') ?? found(images, `${entry.model}-${entry.markings}`, 'jpg')),
          length: LENGTHS[entry.model],
          beam: BEAMS[entry.model],
          stages: file.stages as Record<string, number> | undefined,
          ungraded: UNGRADED.includes(entry.key),
        }
      : null
  kits.set(key, made)
  return made
}

// takes reports whether a ship can take a jet back: wires for one with a hook,
// a takeoff run and landing spots for one that lands without.
export function takes(ship: Pick<Ship, 'landing' | 'takeoff'>, hook: boolean): boolean {
  return hook ? !!ship.landing?.wires.length : !!ship.takeoff
}
