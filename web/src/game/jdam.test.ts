// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import * as jdam from './jdam'

describe('the GPS weapons power and alignment', () => {
  it('knows the JDAMs for GPS weapons and the plain bombs for none', () => {
    expect(['gbu38', 'gbu32', 'gbu31', 'gbu54'].map(jdam.guided)).toEqual([true, true, true, true])
    expect(['blu111', 'gbu12', 'bsu86', 'blu110', 'blu117', '', '9m'].map(jdam.guided)).toEqual([false, false, false, false, false, false, false])
  })

  it('powers the kind selected, starts again on a new selection and takes the power off for anything else', () => {
    const kit = jdam.fresh()
    expect(jdam.power(kit, 'gbu38', 100)).toBe(true)
    expect([kit.powered, kit.since]).toEqual(['gbu38', 100])
    expect(jdam.power(kit, 'gbu38', 160)).toBe(false) // still selected: its timing runs on
    expect(jdam.running(kit, 160)).toBe(60)
    expect(jdam.power(kit, 'gbu32', 200)).toBe(true) // another kind: its own warm-up
    expect([kit.powered, jdam.running(kit, 200)]).toEqual(['gbu32', 0])
    expect(jdam.power(kit, 'blu111', 300)).toBe(true) // a plain bomb: no power
    expect([kit.powered, jdam.running(kit, 900), jdam.warm(kit, 900), jdam.timing(kit, 900)]).toEqual(['', 0, false, ''])
    expect(jdam.power(kit, '', 300)).toBe(false)
  })

  it('closes the display format and forgets the quantity stations when the power changes', () => {
    const kit = jdam.fresh()
    jdam.power(kit, 'gbu38', 0)
    kit.display = true
    kit.page = 'quantity'
    jdam.pick(kit, 2)
    jdam.power(kit, '', 10)
    expect([kit.display, kit.page, kit.quantity]).toEqual([false, '', []])
  })

  it('counts TIMING down from 10:00 and takes it off at 7:30, when the weapon may be released', () => {
    const kit = jdam.fresh()
    jdam.power(kit, 'gbu38', 50)
    expect(jdam.timing(kit, 50)).toBe('10:00')
    expect(jdam.timing(kit, 51)).toBe('9:59')
    expect(jdam.timing(kit, 95)).toBe('9:15')
    expect([jdam.timing(kit, 199.5), jdam.warm(kit, 199.5)]).toEqual(['7:31', false])
    expect([jdam.timing(kit, 200), jdam.warm(kit, 200)]).toEqual(['', true])
  })

  it('reads the alignment 10 to 7 UNST, 6 to 3 MARG, then 2 and 1 GOOD on the times of the count', () => {
    const kit = jdam.fresh()
    expect(jdam.quality(kit, 500)).toEqual({ figure: 10, word: 'UNST' }) // unpowered
    jdam.power(kit, 'gbu31', 0)
    const at = (t: number) => jdam.quality(kit, t)
    expect([0, 12, 23, 34, 44.9].map((t) => at(t).figure)).toEqual([10, 9, 8, 7, 7])
    expect([0, 44.9].map((t) => at(t).word)).toEqual(['UNST', 'UNST'])
    expect([45, 57, 68, 79, 89.9].map((t) => at(t).figure)).toEqual([6, 5, 4, 3, 3])
    expect([45, 89.9].map((t) => at(t).word)).toEqual(['MARG', 'MARG'])
    expect([90, 114.9, 115, 600].map((t) => at(t))).toEqual([{ figure: 2, word: 'GOOD' }, { figure: 2, word: 'GOOD' }, { figure: 1, word: 'GOOD' }, { figure: 1, word: 'GOOD' }])
  })
})

describe('the GPS weapons missions and targets', () => {
  const designation = { x: 1000, z: -2000, elevation: 30, stage: 'tgt' }

  it('starts each station pre-planned on PP1 and toggles it to TOO and back', () => {
    const kit = jdam.fresh()
    expect([jdam.mode(kit, 2), jdam.mission(kit, 2)]).toEqual(['pp', 0])
    expect(jdam.toggle(kit, 2)).toBe(true)
    expect([jdam.mode(kit, 2), jdam.mode(kit, 8)]).toEqual(['too', 'pp']) // one station's mode alone
    jdam.toggle(kit, 2)
    expect(jdam.mode(kit, 2)).toBe('pp')
    expect(jdam.toggle(kit, 0)).toBe(false) // no priority station
  })

  it('sends a TOO station to the designated target, and nowhere with none or an offset aimpoint awaiting its offset', () => {
    const kit = jdam.fresh()
    jdam.toggle(kit, 3)
    expect(jdam.target(kit, 3, designation)).toEqual({ x: 1000, z: -2000, elevation: 30 })
    expect(jdam.target(kit, 3, null)).toBeNull()
    expect(jdam.target(kit, 3, { ...designation, stage: 'oap' })).toBeNull()
    expect(jdam.target(kit, 0, designation)).toBeNull()
  })

  it('sends a PP station to its own mission once that has a position and an elevation, whatever is designated', () => {
    const kit = jdam.fresh()
    expect(jdam.target(kit, 2, designation)).toBeNull() // PP1 not entered
    expect(jdam.place(kit, 0, 500, 600)).toBe(true)
    expect([jdam.valid(kit.missions[0]), jdam.target(kit, 2, designation)]).toEqual([false, null]) // no elevation yet
    expect(jdam.raise(kit, 0, 12)).toBe(true)
    expect(jdam.valid(kit.missions[0])).toBe(true)
    expect(jdam.target(kit, 2, designation)).toEqual({ x: 500, z: 600, elevation: 12 })
    expect(jdam.assign(kit, 8, 3)).toBe(true)
    expect(jdam.target(kit, 8, designation)).toBeNull() // PP4 not entered
    jdam.place(kit, 3, 7, 8)
    jdam.raise(kit, 3, 0)
    expect([jdam.target(kit, 8, null), jdam.target(kit, 2, null)]).toEqual([{ x: 7, z: 8, elevation: 0 }, { x: 500, z: 600, elevation: 12 }])
  })

  it('refuses a mission that is not one of the six, and an entry that is no number', () => {
    const kit = jdam.fresh()
    expect([jdam.assign(kit, 2, 6), jdam.assign(kit, 2, -1), jdam.assign(kit, 2, 1.5), jdam.assign(kit, 0, 1)]).toEqual([false, false, false, false])
    expect([jdam.place(kit, 6, 1, 1), jdam.place(kit, 0, NaN, 1), jdam.raise(kit, 0, null), jdam.raise(kit, 9, 1)]).toEqual([false, false, false, false])
    expect(kit.missions.every((m) => !jdam.valid(m))).toBe(true)
  })

  it('erases every mission and keeps ERASE boxed five seconds', () => {
    const kit = jdam.fresh()
    jdam.place(kit, 0, 1, 2)
    jdam.raise(kit, 0, 3)
    expect(jdam.erasing(kit, 40)).toBe(false)
    jdam.erase(kit, 40)
    expect([kit.missions.length, kit.missions.some((m) => jdam.valid(m))]).toEqual([6, false])
    expect([jdam.erasing(kit, 40), jdam.erasing(kit, 44.9), jdam.erasing(kit, 45)]).toEqual([true, true, false])
  })
})

describe('the GPS weapons quantity release', () => {
  it('boxes up to four stations and unboxes one pressed again', () => {
    const kit = jdam.fresh()
    expect([2, 3, 7, 8].map((s) => jdam.pick(kit, s))).toEqual([true, true, true, true])
    expect(jdam.pick(kit, 5)).toBe(false) // a fifth
    expect(jdam.pick(kit, 3)).toBe(true)
    expect(kit.quantity).toEqual([2, 7, 8])
  })

  it('releases the priority station first, then the boxed stations still carrying the weapon, in the release order', () => {
    const kit = jdam.fresh()
    expect(jdam.salvo(kit, 3, [2, 8, 3, 7])).toEqual([3]) // none boxed: the priority station alone
    jdam.pick(kit, 7)
    jdam.pick(kit, 2)
    jdam.pick(kit, 3)
    expect(jdam.salvo(kit, 3, [2, 8, 3, 7])).toEqual([3, 2, 7])
    expect(jdam.salvo(kit, 3, [8, 3, 7])).toEqual([3, 7]) // station 2's gone
    expect(jdam.salvo(kit, 8, [2, 8, 3, 7])).toEqual([8, 2, 3, 7]) // an unboxed priority station still goes first
    expect(jdam.salvo(kit, 0, [2, 8])).toEqual([])
    expect(jdam.salvo(kit, 5, [2, 8])).toEqual([]) // the priority station carries none
  })
})

describe('the GPS weapons range status', () => {
  it('counts TMR down to the zone, reads IN ZONE within half a second of the point and nothing past it', () => {
    expect(jdam.range(null)).toEqual({ word: '', left: 0 })
    expect(jdam.range(30)).toEqual({ word: 'TMR', left: 29.5 })
    expect(jdam.range(0.51).word).toBe('TMR')
    expect([0.5, 0, -0.5].map((go) => jdam.range(go).word)).toEqual(['IN ZONE', 'IN ZONE', 'IN ZONE'])
    expect(jdam.range(-0.51)).toEqual({ word: '', left: 0 })
    expect(jdam.range(NaN).word).toBe('')
  })

  it('tells the stores format the seconds, 99 at most, and the HUD minutes and seconds inside ten minutes', () => {
    expect(jdam.told(jdam.range(30))).toBe('30 TMR')
    expect(jdam.told(jdam.range(500))).toBe('99 TMR')
    expect(jdam.told(jdam.range(0))).toBe('IN ZONE')
    expect(jdam.told(jdam.range(null))).toBe('')
    expect(jdam.shown(jdam.range(75.5))).toBe('1:15 TMR')
    expect(jdam.shown(jdam.range(599.5))).toBe('9:59 TMR') // the count starts at 9:59
    expect([jdam.shown(jdam.range(600)), jdam.shown(jdam.range(700))]).toEqual(['', ''])
    expect(jdam.shown(jdam.range(0.2))).toBe('IN ZONE')
  })

  it('offers the electrical fuzing a JDAM with a DSU-33 has: OFF, INST and VT1 on pushbuttons 5, 3 and 2', () => {
    expect(jdam.FUZES).toEqual([['off', 'OFF', 5], ['instant', 'INST', 3], ['proximity', 'VT1', 2]])
  })
})
