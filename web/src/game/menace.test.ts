// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, it, expect } from 'vitest'
import {
  phase,
  words,
  type Round,
  MENACE_STRIDE,
  MENACE_MOST,
  MENACE_HEATER,
  MENACE_BEATEN,
} from './menace'
import { MISSILES } from './missiles'

const bandit = { name: 'bandit' }

function round(over: Partial<Round> = {}): Round {
  return {
    active: true,
    target: bandit,
    record: MISSILES['9m'],
    px: 1,
    py: 2,
    pz: 3,
    vx: 4,
    vy: 5,
    vz: 6,
    ...over,
  }
}

describe('phase', () => {
  it('marks a guiding heater live', () => {
    expect(phase(round())).toBe(MENACE_HEATER)
  })

  // The whole point of the sentinel: the brain reads it to decide whether a
  // round is worth abandoning the fight for. Both flags mean beaten — seduced
  // onto a flare (blind), or gimballed off and gone ballistic (loose).
  it('marks a heater seduced onto a flare beaten', () => {
    expect(phase(round({ blind: 1.5 }))).toBe(MENACE_BEATEN)
  })

  it('marks a heater gone ballistic beaten', () => {
    expect(phase(round({ loose: true }))).toBe(MENACE_BEATEN)
  })

  // blind counts down to zero and the round is then flagged loose; a zero must
  // not read as beaten on its own.
  it('does not call a heater beaten on a spent blind timer alone', () => {
    expect(phase(round({ blind: 0 }))).toBe(MENACE_HEATER)
  })

  // A radar round carries its real guidance phase, and its fate rides on that
  // phase rather than on these flags — the sentinels must never displace it.
  it('passes a radar round its guidance phase', () => {
    expect(phase(round({ record: MISSILES['120c'], phase: 2 }))).toBe(2)
    expect(phase(round({ record: MISSILES['120c'], phase: 0 }))).toBe(0)
    expect(phase(round({ record: MISSILES['120c'] }))).toBe(0)
  })

  it('keeps a radar round on its phase even when its flags are set', () => {
    expect(
      phase(round({ record: MISSILES['120c'], phase: 3, loose: true, blind: 1.5 }))
    ).toBe(3)
  })
})

describe('words', () => {
  it('declares one record per round', () => {
    const out = words([round({ shot: 1, flew: 2.5 })], bandit)
    expect(out).toEqual([1, 2, 3, 4, 5, 6, 0, MENACE_HEATER, 1, 2.5, MISSILES['9m'].number, 0])
    expect(out.length).toBe(MENACE_STRIDE)
  })

  // The brain keys its picture of a round, and its notice of a heater, by the
  // number (#313): two rounds in the air must never share one, nor a slot's
  // next launch the number of the round it flew before.
  it('numbers each round by its pool slot and launch', () => {
    const pool = [
      round({ shot: 3, flew: 4 }),
      round({ active: false, shot: 7 }),
      round({ shot: 3, flew: 1 }),
    ]
    const out = words(pool, bandit)
    expect(out[8]).toBe(3 * pool.length + 0)
    expect(out[MENACE_STRIDE + 8]).toBe(3 * pool.length + 2)
    expect(out[9]).toBe(4)
    expect(out[MENACE_STRIDE + 9]).toBe(1)
    const again = words([round({ shot: 4 }), pool[1], pool[2]], bandit)
    expect(again[8]).not.toBe(out[8])
  })

  it('marks the bandit its own shots', () => {
    expect(words([round({ enemy: true, target: null })], bandit)[6]).toBe(1)
  })

  it('declares nothing that does not concern the bandit', () => {
    expect(words([round({ active: false })], bandit)).toEqual([])
    expect(
      words([round({ target: { name: 'someone else' } })], bandit)
    ).toEqual([])
  })

  // A spent round falls with its fuse safe: declared, a heater read as merely
  // beaten (which only the top tiers let go) and an AMRAAM as a Loose round
  // with a full battery.
  it('declares no round whose time has run out', () => {
    for (const kind of ['9m', '120c']) {
      const record = MISSILES[kind]
      expect(words([round({ record, life: 0, loose: true })], bandit), kind).toEqual([])
      expect(words([round({ record, life: -2, enemy: true, target: null })], bandit), kind).toEqual([])
      expect(words([round({ record, life: 0.5 })], bandit).length, kind).toBe(MENACE_STRIDE)
    }
    expect(words([round({ record: MISSILES['120c'], life: Infinity, phase: 1 })], bandit)[7], 'an AMRAAM before its first step').toBe(1)
  })

  // The bandit judges a round's reach, gimbal and battery by which missile it
  // is: a J-15T's PL-15 read as an AIM-120C is met too late.
  it('says which missile each round is, by the number its record carries', () => {
    const out = words(['pl10', 'pl15', '9m'].map((name) => round({ record: MISSILES[name] })), bandit)
    expect([0, 1, 2].map((k) => out[k * MENACE_STRIDE + 10])).toEqual([MISSILES.pl10.number, MISSILES.pl15.number, MISSILES['9m'].number])
    expect([0, 1, 2].map((k) => out[k * MENACE_STRIDE + 7]), 'a PL-10 is a heater, a PL-15 a radar round').toEqual([MENACE_HEATER, 0, MENACE_HEATER])
  })

  // A round closing slowly with its motor still burning is not spent.
  it('says whether each motor burns', () => {
    const out = words([round({ motor: true }), round({ motor: false })], bandit)
    expect([out[11], out[MENACE_STRIDE + 11]]).toEqual([1, 0])
  })

  it('caps the declaration rather than growing without bound', () => {
    const many = Array.from({ length: 20 }, () => round())
    expect(words(many, bandit).length).toBe(MENACE_MOST)
    expect(MENACE_MOST / MENACE_STRIDE).toBe(7)
  })

  it('carries the beaten sentinel through to the wire', () => {
    const out = words([round(), round({ loose: true })], bandit)
    expect(out[7]).toBe(MENACE_HEATER)
    expect(out[MENACE_STRIDE + 7]).toBe(MENACE_BEATEN)
  })
})
