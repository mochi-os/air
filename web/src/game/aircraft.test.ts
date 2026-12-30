// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { afterEach, describe, expect, it } from 'vitest'
import { develop } from '../lib/developer'
import { CATALOGUE, STANDARD, allowed, armed, asked, choose, closed, developer, fights, identify, offered, planned, propelled, propellers, recorded, rival, spoken, suited, symbol, title, type Aircraft } from './aircraft'

// second is a catalogue with an aircraft players do not have yet.
const second: Aircraft[] = [...CATALOGUE.filter((a) => a.kind === STANDARD), { kind: 'second', name: 'Second', recorded: 'SECOND', released: false, symbol: '2' }]
const kinds = (list: Aircraft[]) => list.map((a) => a.kind)

describe('the aircraft', () => {
  afterEach(() => develop(false))

  it('opens the unreleased ones with Development features alone', () => {
    const open = [false, true, false].map((setting) => {
      develop(setting)
      return [developer(), offered().length === CATALOGUE.length]
    })
    expect(open).toEqual([[false, false], [true, true], [false, false]])
    expect(kinds(offered(false, second))).toEqual([STANDARD])
    expect(kinds(offered(true, second))).toEqual([STANDARD, 'second'])
  })

  it('lists the ones still being made with Development features alone, each until it is in the catalogue (#369)', () => {
    expect(planned(false)).toEqual([])
    const few = CATALOGUE.filter((a) => a.kind === STANDARD), listed = planned(true, few).map((a) => a.kind)
    expect(listed.length).toBeGreaterThan(0)
    expect(planned(true).filter((p) => CATALOGUE.some((a) => a.kind === p.kind))).toEqual([])
    const [first, ...rest] = listed
    expect(planned(true, [...few, { ...second[1], kind: first }]).map((a) => a.kind)).toEqual(rest)
    expect(choose(first, true, few)).toBe(STANDARD) // and none can be flown before then
  })

  it('knows the ones with a propeller, and offers their setting where one may be flown', () => {
    expect(CATALOGUE.map((a) => a.kind).filter((kind) => propelled(kind))).toEqual(['sr22', 'sr22t'])
    expect(propellers(true)).toBe(true)
    expect(propellers(false)).toBe(CATALOGUE.some((a) => a.released && a.propeller))
  })
  it('flies a saved choice only where the page is offered it', () => {
    expect(choose('second', true, second)).toBe('second')
    expect(choose('second', false, second)).toBe(STANDARD)
    for (const kind of [undefined, null, '', 'no such jet', 7, {}]) expect(choose(kind, true, second)).toBe(STANDARD)
  })

  it("reads a match's list as the server does", () => {
    expect(kinds(allowed(undefined, second))).toEqual([STANDARD])
    expect(kinds(allowed({ aircraft: 'second' }, second))).toEqual([STANDARD])
    expect(kinds(allowed({ aircraft: [] }, second))).toEqual([STANDARD])
    expect(kinds(allowed({ aircraft: ['no such jet', 4] }, second))).toEqual([STANDARD])
    expect(kinds(allowed({ aircraft: ['second'] }, second))).toEqual(['second'])
    expect(kinds(allowed({ aircraft: ['second', STANDARD, 'second'] }, second))).toEqual([STANDARD, 'second'])
  })

  it('leaves an aircraft with no gun out of a match of guns alone', () => {
    expect([STANDARD, 'f35a', 'f35c', 'f35b', 'j35'].map(armed)).toEqual([true, true, true, true, false])
    expect(kinds(allowed({ weapons: 'guns', aircraft: ['f35a', 'j35'] }))).toEqual(['f35a'])
    expect(kinds(allowed({ weapons: 'guns', aircraft: ['j35'] }))).toEqual([STANDARD])
    expect(kinds(allowed({ weapons: 'fox2', aircraft: ['j35'] }))).toEqual(['j35'])
    expect(asked('j35', { weapons: 'guns', aircraft: ['f35a', 'j35'] })).toBe('f35a')
  })

  it('flies the standard aircraft for one with no gun in a joust of guns alone (#358)', () => {
    const gunless = CATALOGUE.filter((a) => !armed(a.kind)).map((a) => a.kind)
    expect(gunless).toEqual(['j20', 'j35', 'sr22', 'sr22t', 'h125'])
    for (const kind of gunless) expect(['guns', 'fox2', 'open'].map((weapons) => suited(kind, weapons, true)), kind).toEqual([STANDARD, kind, kind])
    expect(suited('f22', 'guns', true)).toBe('f22')
    expect([suited('f22', 'open', false), suited(undefined, 'guns', false)]).toEqual([choose('f22', false), STANDARD]) // and only what the page is offered
  })

  it('never flies the bandit in an aircraft with nothing to fight with', () => {
    const unarmed = CATALOGUE.filter((a) => !fights(a.kind)).map((a) => a.kind)
    expect(unarmed).toEqual(['sr22', 'sr22t', 'h125']) // the H125's one station holds its sling hook
    for (const kind of unarmed) {
      expect(['guns', 'fox2', 'open'].map((weapons) => rival(kind, weapons, true)), kind).toEqual([STANDARD, STANDARD, STANDARD])
      expect(suited(kind, 'fox2', true)).toBe(kind) // the player may
    }
    expect([rival('f22', 'guns', true), rival('j35', 'guns', true), rival('j35', 'fox2', true)]).toEqual(['f22', STANDARD, 'j35'])
  })

  it('asks a match for the one chosen where it is allowed, else for its first', () => {
    expect(asked('second', { aircraft: ['second', STANDARD] }, second)).toBe('second')
    expect(asked('second', undefined, second)).toBe(STANDARD)
    expect(asked(STANDARD, { aircraft: ['second'] }, second)).toBe('second')
    expect(asked(undefined, {}, second)).toBe(STANDARD)
  })

  it('closes a match that lists an aircraft players do not have, or this build does not know', () => {
    expect([undefined, {}, { aircraft: [] }, { aircraft: [STANDARD] }].map((p) => closed(p, second))).toEqual([false, false, false, false])
    expect([['second'], [STANDARD, 'second'], ['no such jet']].map((aircraft) => closed({ aircraft }, second))).toEqual([true, true, true])
  })

  it("draws each radar's symbol, and an unknown aircraft's as unknown", () => {
    expect([undefined, '', STANDARD, 'second', 'no such jet'].map((kind) => symbol(kind, second))).toEqual(['18', '18', '18', '2', 'U'])
    expect([title(STANDARD), title('no such jet')]).toEqual(['F/A-18C Hornet', 'no such jet'])
  })

  it('is called by its common name on the radio, or its designation where it has none', () => {
    expect([STANDARD, 'f35a', 'f35b', 'f35c', 'a10c', 'f16c52plus', 'j15t', 'j35'].map((kind) => spoken(kind))).toEqual(['Hornet', 'Lightning', 'Lightning', 'Lightning', 'Thunderbolt', 'Fighting Falcon', 'Flying Shark', 'J-35'])
  })

  it('names each in a recording and reads it back', () => {
    for (const a of second) expect(identify(recorded(a.kind, second), second)).toBe(a.kind)
    for (const a of CATALOGUE) expect(identify(recorded(a.kind))).toBe(a.kind)
    expect([recorded(undefined, second), recorded('no such jet', second)]).toEqual(['FA-18C', 'FA-18C'])
    expect([identify(undefined, second), identify('J-10', second)]).toEqual([STANDARD, STANDARD])
    expect([recorded('kc30a', second), identify('KC-30A', second)]).toEqual(['KC-30A', 'kc30a']) // the tanker, which no list offers
  })

  it('has the standard aircraft released, and no kind twice', () => {
    expect(CATALOGUE.find((a) => a.kind === STANDARD)?.released).toBe(true)
    expect(new Set(kinds([...CATALOGUE])).size).toBe(CATALOGUE.length)
  })
})
