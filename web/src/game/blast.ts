// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The explosion scenario (&blast=, developer mode only): real bursts at chosen
// distances from the jet, one at a time and round again, so a pilot can hear a
// warhead close and far on demand instead of waiting for a fight to produce
// one. Each burst waits for the last one's report to arrive and die away: a
// burst 3 km off is heard nine seconds after its flash, and two reports
// overlapping would make neither one judgeable.
//
//   ?developer=1&task=free&blast=1                 the ladder below
//   ?developer=1&task=free&blast=20,600,death      a list of your own
//
// Entries are metres from the jet, 1 to BLAST_REACH, or `death`: a heater
// fusing beside the jet with the jet's own muffled fireball over it, which is
// what a pilot hears when a missile kills the jet, without the dying.

import { BLAST_REACH } from './audio'

// A burst's size (#44). What a burst throws up and how far it is heard grow
// with the cube root of its charge, as its blast does: eight times the charge
// carries the same overpressure twice as far. The burst drawn and heard for a
// missile's warhead is the size the others are scaled from: the AIM-9M's
// 9.4 kg, the charge world/games/air/battle/burst.go's lethal radius is for
// (heater). A burst of no stated charge is that size.
export const REFERENCE = 9.4 // kg

// magnitude is how many times the reference burst's size a burst of `charge`
// kilograms is: 1 for none, about 2.1 for a BLU-111's 89 kg.
export function magnitude(charge?: number): number {
  return charge !== undefined && Number.isFinite(charge) && charge > 0 ? Math.cbrt(charge / REFERENCE) : 1
}

// COLUMN is how high a burst on the surface throws its column, metres for each
// cube root of a kilogram of charge: earth and dust on land, spray at sea. No
// public source gives a contact burst's column; these are estimates from
// film of 500 lb bombs bursting on land and at sea, scaled as the blast is: a
// BLU-111's dust stands about 62 m and its spray about 54 m.
export const COLUMN = { ground: 14, water: 12 }

// column is that height for a burst of `charge` kilograms, metres.
export function column(surface: keyof typeof COLUMN, charge?: number): number {
  return COLUMN[surface] * Math.cbrt(REFERENCE) * magnitude(charge)
}

// RAISED is how high over the surface a bomb's burst in the air still raises
// it, metres for each multiple of the reference burst's size: one fuzed for
// proximity (EFUZ VT) bursts some 4 to 8 m up, and its blast throws the dust
// or the spray under it outward. No public source gives the height at which
// a bomb's blast stops lifting dust; 12 m a multiple is ours, 25 m for a
// BLU-111.
export const RAISED = 12

// raised is how much of a surface burst's skirt a burst of `charge` kilograms
// raises from `height` metres over the surface, 0 to 1: all of it on the
// surface, less with height, none from RAISED up.
export function raised(height: number, charge?: number): number {
  return Number.isFinite(height) ? Math.min(1, Math.max(0, 1 - height / (RAISED * magnitude(charge)))) : 0
}

export interface Blast {
  distance: number // metres from the jet
  death: boolean // the heater burst plus the jet's own fireball, at once
}

export const LADDER = '9,150,600,3000,death'
export const SOUND = 343 // m/s: a report arrives this long after its flash
const LENGTH = 2.2 // s: the explosion buffer, audio.ts bake()
const GAP = 2 // s of quiet between one report dying away and the next flash
const HEATER = 9 // m: a heater fusing close enough to kill

// blast_plan reads the URL's value: null when the scenario is off (absent, or
// nothing usable in it), the ladder for `1` or an empty value.
export function blast_plan(text: string | null): Blast[] | null {
  if (text === null) return null
  const source = text === '' || text === '1' ? LADDER : text
  const list: Blast[] = []
  for (const word of source.split(',')) {
    const entry = word.trim().toLowerCase()
    if (entry === 'death') {
      list.push({ distance: HEATER, death: true })
      continue
    }
    const distance = Number(entry)
    if (entry !== '' && Number.isFinite(distance) && distance >= 1 && distance <= BLAST_REACH)
      list.push({ distance, death: false })
  }
  return list.length ? list : null
}

// Blasts paces a plan on the mission clock: due() hands back the burst whose
// time has come, once, and schedules the next after the report has landed.
export class Blasts {
  private index = 0
  private at: number // mission seconds at which the next burst is due
  private fired = -1 // mission seconds of the last flash, -1 before the first
  private last: Blast | null = null
  private shown = 0 // the last burst's place in the plan, counting from 1

  constructor(
    private readonly list: Blast[],
    start: number
  ) {
    this.at = start
  }

  due(time: number): Blast | null {
    if (time < this.at) return null
    const blast = this.list[this.index]
    this.last = blast
    this.shown = this.index + 1
    this.fired = time
    this.index = (this.index + 1) % this.list.length
    this.at = time + blast.distance / SOUND + LENGTH + GAP
    return blast
  }

  // label is the developer HUD's line: which burst this is, and while its
  // report is still in the air, how long until it arrives. English, like the
  // HUD's other developer readouts, which no player sees.
  label(time: number): string {
    const count = this.list.length
    if (!this.last) return `blast in ${Math.max(0, Math.ceil(this.at - time))} s`
    const what = this.last.death
      ? `death: heater at ${this.last.distance} m and own fireball`
      : `${this.last.distance} m`
    const arrival = this.fired + this.last.distance / SOUND - time
    const report = arrival > 0 ? `, heard in ${Math.ceil(arrival * 10) / 10} s` : ''
    return `blast ${this.shown} of ${count}: ${what}${report}`
  }
}
