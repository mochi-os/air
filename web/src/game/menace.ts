// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The single-player menace wire: every round in the air, declared to the
// bandit's brain once a frame. The client flies the rounds, so it is the only
// source of truth the brain has for them.

import type { Sent } from './flight'
import { MISSILES, type Missile } from './missiles'

export const MENACE_STRIDE = 12 // words per round, as the core's air.Stride
export const MENACE_MOST = 84 // seven rounds; the brain needs the picture, not the census

// Phase sentinels for the eighth word. A radar round carries its real guidance
// phase (0 and up); a heater has none, so the slot carries its fate instead.
export const MENACE_HEATER = -1 // still guiding
export const MENACE_BEATEN = -2 // seduced onto a flare, or gimballed off and ballistic

export interface Round {
  active?: boolean
  enemy?: boolean
  target?: unknown
  record: Missile // which missile it is
  phase?: number
  loose?: boolean
  blind?: number
  life?: number // its time left; at or below zero it is spent (#302)
  shot?: number // the launches its pool slot has flown, this one included
  flew?: number // seconds since its launch
  motor?: boolean // whether its motor burns
  px: number
  py: number
  pz: number
  vx: number
  vy: number
  vz: number
}

// phase names what the eighth word says about this round. BEATEN is
// load-bearing: the stubs the brain builds from this wire carry loose/blind at
// zero, so without it the bandit breaks for every round the player's flares
// have already defeated.
export function phase(round: Round): number {
  if (round.record.radar) return round.phase ?? 0
  return round.loose || (round.blind ?? 0) > 0 ? MENACE_BEATEN : MENACE_HEATER
}

// words builds the declaration: position, velocity, shooter (0 the player, 1
// the bandit), phase, number, age, which missile it is and whether its motor
// burns. The number names the
// round for as long as it flies, from its pool slot and the launches that slot
// has flown, so the brain keys its picture of each round, and its notice of each
// heater, to that round alone; the age dates its launch (#313). Only rounds that concern the bandit are declared — its
// own, and the player's aimed at it — and none that is spent: its time run
// out, it falls with its fuse safe (#302). Declared, a spent heater read as
// merely beaten, which only the top tiers let go, and a spent AMRAAM as a
// Loose round with a full battery, whose fuse is live.
export function words(
  rounds: Round[],
  bandit: unknown,
  most: number = MENACE_MOST
): number[] {
  const out: number[] = []
  for (let slot = 0; slot < rounds.length; slot++) {
    const round = rounds[slot]
    if (!round.active || (round.life ?? Infinity) <= 0) continue
    if (round.target !== bandit && !round.enemy) continue
    if (out.length + MENACE_STRIDE > most) break
    out.push(
      round.px,
      round.py,
      round.pz,
      round.vx,
      round.vy,
      round.vz,
      round.enemy ? 1 : 0,
      phase(round),
      (round.shot ?? 0) * rounds.length + slot,
      round.flew ?? 0,
      round.record.number,
      round.motor ? 1 : 0
    )
  }
  return out
}

// declared adds to the declaration the ships' missiles going for the bandit (1
// to the core), each as a radar round of the player's: the ships that send one
// after the bandit are on the player's side.
export function declared(
  out: number[],
  sent: Sent[],
  most: number = MENACE_MOST
): number[] {
  for (const one of sent) {
    const record = MISSILES[one.store]
    if (one.target !== 1 || one.spent || !record || out.length + MENACE_STRIDE > most) continue
    out.push(
      ...one.position,
      ...one.velocity,
      0,
      one.seeker,
      one.number,
      one.age,
      record.number,
      one.burning ? 1 : 0
    )
  }
  return out
}
