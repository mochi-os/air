// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { CATALOGUE, STANDARD, allowed, armed, asked, choose, closed, developer, identify, offered, recorded, suited, symbol, title, type Aircraft } from './aircraft'

// second is a catalogue with an aircraft players do not have yet.
const second: Aircraft[] = [...CATALOGUE.filter((a) => a.kind === STANDARD), { kind: 'second', name: 'Second', recorded: 'SECOND', released: false, symbol: '2' }]
const kinds = (list: Aircraft[]) => list.map((a) => a.kind)

describe('the aircraft', () => {
  it('opens the unreleased ones with ?developer=1 alone', () => {
    expect(['?developer=1', '?developer=%221%22', '?a=b&developer=1'].map((s) => developer(s))).toEqual([true, true, true])
    expect(['', '?developer=0', '?developer=', '?developer=10', '?aircraft=second'].map((s) => developer(s))).toEqual([false, false, false, false, false])
    expect(kinds(offered(false, second))).toEqual([STANDARD])
    expect(kinds(offered(true, second))).toEqual([STANDARD, 'second'])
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
    expect([STANDARD, 'f35a', 'f35c'].map(armed)).toEqual([true, true, false])
    expect(kinds(allowed({ weapons: 'guns', aircraft: ['f35a', 'f35c'] }))).toEqual(['f35a'])
    expect(kinds(allowed({ weapons: 'guns', aircraft: ['f35c'] }))).toEqual([STANDARD])
    expect(kinds(allowed({ weapons: 'fox2', aircraft: ['f35c'] }))).toEqual(['f35c'])
    expect(asked('f35c', { weapons: 'guns', aircraft: ['f35a', 'f35c'] })).toBe('f35a')
  })

  it('flies the standard aircraft for one with no gun in a joust of guns alone (#358)', () => {
    const gunless = CATALOGUE.filter((a) => !armed(a.kind)).map((a) => a.kind)
    expect(gunless).toEqual(['f35c', 'j35'])
    for (const kind of gunless) expect(['guns', 'fox2', 'open'].map((weapons) => suited(kind, weapons, true)), kind).toEqual([STANDARD, kind, kind])
    expect(suited('f22', 'guns', true)).toBe('f22')
    expect([suited('f22', 'open', false), suited(undefined, 'guns', false)]).toEqual([choose('f22', false), STANDARD]) // and only what the page is offered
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

  it('names each in a recording and reads it back', () => {
    for (const a of second) expect(identify(recorded(a.kind, second), second)).toBe(a.kind)
    expect([recorded(undefined, second), recorded('no such jet', second)]).toEqual(['FA-18C', 'FA-18C'])
    expect([identify(undefined, second), identify('J-10', second)]).toEqual([STANDARD, STANDARD])
  })

  it('has the standard aircraft released, and no kind twice', () => {
    expect(CATALOGUE.find((a) => a.kind === STANDARD)?.released).toBe(true)
    expect(new Set(kinds([...CATALOGUE])).size).toBe(CATALOGUE.length)
  })
})
