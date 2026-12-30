// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What the menu has worked out ahead of a flight, while the player chooses it, so
// that the loading page waits on less: the sounds, the sea and the air its
// settings call for, in a worker (prepared.ts), and the ships, in the flight core.
import type { MissionConfig } from '../lib/config'
import { developing } from '../lib/developer'
import { haze } from './atmosphere'
import { DEGREE, MIDWAY } from './earth'
import { flight_ships_ahead } from './flight'
import { later, offscreen } from './library'
import { DAY, NIGHT } from './moon'
import { filled } from './noise'
import { rehearse } from './patterns'
import { prepare, type Job } from './prepared'
import { SHOTS } from './shots'
import { blowing, SIZES, TRADES } from './spectrum'
import { engine } from './turbofan'

export type Setting = Pick<MissionConfig, 'aircraft' | 'effects_quality' | 'tod'>

// jobs lists them, the first needed first.
export function jobs({ aircraft, effects_quality, tod }: Setting): Job[] {
  const loop = (name: string): Job => ({ name: 'loop', given: [name], take: (samples: Float32Array) => filled.set(name, samples) })
  const air = ({ time }: { time: Date }): Job => ({ name: 'air', given: [haze(MIDWAY.latitude * DEGREE, MIDWAY.longitude * DEGREE, time)] })
  const wind = blowing(TRADES)
  return [
    ...['white', 'brown', 'airstream'].map(loop),
    ...Object.keys(SHOTS).map((name) => ({ name: 'shot', given: [name] })),
    air(DAY),
    { name: 'detail', given: [] },
    { name: 'waves', given: [wind, 1, SIZES[effects_quality]] },
    { name: 'rough', given: [wind] },
    ...(tod === 'night' ? [air(NIGHT)] : []),
    ...['roar', 'crackle', 'hiss', `fan ${engine(aircraft).blades}`].map(loop),
  ]
}

// ahead begins them.
export function ahead(setting: Setting): void {
  prepare(jobs(setting))
}

// muster has the core lay the ships a task's flight sails, once it is in: one
// whenever the browser has a moment, as each holds the page while it is laid,
// until all are or stale says to stop. The graphics card's part comes after
// (patterns.ts), so that it takes nothing from them.
export function muster(task: MissionConfig['task'], stale: () => boolean, idle: (work: () => void) => void = later): void {
  idle(() => {
    if (stale()) return
    if (flight_ships_ahead(task === 'joust' ? 'match' : 'free', developing())) muster(task, stale, idle)
    else void rehearse(offscreen)
  })
}
