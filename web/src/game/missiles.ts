// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What each guided missile is: how it flies, what its seeker sees, when its
// fuse and battery serve it, and how far its warhead reaches. missiles.json is
// written from the world server's own records (world/games/air/round/kind.go),
// whose test fails when the two part, so single player and a match fly one
// missile. A part a missile lacks is absent, never zero.
import data from './missiles.json'

// Simple is the AIM-9M's own flight law, which the engine flies (step_missiles)
// as the server does (air.go pursue). Every other shape of missile is a Body,
// flown by the flight core.
export interface Simple {
  boost: number // s its motor burns
  thrust: number // m/s² it gives
  drag: number // per metre: the speed lost is this times its square
  coast: number // s it flies on, spent, before its timed fuse
  pull: number // m/s² it turns at, at 600 m/s and above
  gain: number // proportional navigation's
}

export interface Infrared {
  range: number // m its seeker sees a tailpipe from, square on
  nose: number // the share of that it sees a cold jet's nose from
  burner: number // the share a full afterburner adds to the nose's
  cone: number // cosine of how far off the nose it is taken without a sight to slave it
  field: number // cosine of the circle it sees without turning
  gimbal: number // cosine of how far off its path it turns
  track: number // rad/s it turns at
  reject: number // how often a flare works, beside one against a seeker that rejects none
  blind: number // s it stares at a flare that took it
}

export interface Radar {
  activation: number // m from its target at which it wakes
  terminal: number // m within which it can hold a fighter by itself
  gimbal: number // cosine of how far off its path it looks
  field: number // cosine of the circle a VISUAL shot searches
  passive?: boolean // it only listens: an anti-radiation round, given a bearing to what its target radiates and never a range, so terminal is 0 and it holds no track of its own
}

export interface Missile {
  name: string // its store id (stores.ts)
  number: number // its name on the wire: a dart's, and the bandit's menace
  simple?: Simple
  body?: object // the core's alone
  guidance?: object // the core's alone
  infrared?: Infrared
  radar?: Radar
  battery: number // s of guided flight
  fuse: number // m from its target at which it bursts
  arming: number // s after its launch before it can
  warhead: number // how far it reaches beside the AIM-9M's
}

export const MISSILES = data as unknown as Record<string, Missile>

// FIRST is the missile each class began with, which a round nothing names is
// taken for: one from a jet whose stores are not known.
const FIRST = { heater: '9m', radar: '120c' } as const

// missile is a store's record, where it is a missile of the class wanted.
export function missile(id: string | undefined, wanted: keyof typeof FIRST): Missile {
  const own = id !== undefined && Object.prototype.hasOwnProperty.call(MISSILES, id) ? MISSILES[id] : undefined
  return own?.[wanted === 'radar' ? 'radar' : 'infrared'] ? own : MISSILES[FIRST[wanted]]
}

// numbered is the record a number on the wire names, undefined for none.
export function numbered(number: number): Missile | undefined {
  return Object.values(MISSILES).find((each) => each.number === number)
}

// boost is how long a missile's first burn lasts from its launch, s, by its
// store id: one that leaves on a booster lets it fall as that ends.
export function boost(id: string): number {
  const body = MISSILES[id]?.body as { motor?: { wait?: number; fuel: number; flow: number }[] } | undefined
  const first = body?.motor?.[0]
  return first ? (first.wait ?? 0) + first.fuel / first.flow : 0
}

// reach is how far off a seeker sees a jet: its full range square at a
// tailpipe, and what the plume shows round the jet from its nose. tail is the
// cosine between the line to the jet and the way it points, lit its
// afterburner, 0 to 1.
export function reach(seeker: Infrared, tail: number, lit: number): number {
  const floor = seeker.nose + seeker.burner * Math.min(1, Math.max(0, lit))
  return seeker.range * (floor + (1 - floor) * Math.max(0, tail))
}

// angle is the angle a record's cosine stands for, radians. The records keep
// cosines to a few places, of angles written in whole or half degrees.
export function angle(cosine: number): number {
  return (Math.round((Math.acos(cosine) * 360) / Math.PI) * Math.PI) / 360
}
