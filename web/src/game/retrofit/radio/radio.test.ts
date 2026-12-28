// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeEach, describe, expect, it } from 'vitest'
import type { Heard } from '../../garmin/beacon'
import type { Kit } from '../chart'
import { D, MILE } from '../paint'
import { begin, step as advance, type Suite, type World } from '../suite'
import { flight, paper, place, profile, world } from '../testing'
import * as radio from './index'
import { count, cycle, date, off } from './state'

let w: World, s: Suite, u: radio.Unit, heard: Heard | null
const kit = null as unknown as Kit // it draws no charts
// run lets time go by, a tenth of a second at a time, with the station that is heard put where the test wants it.
function run(seconds: number): void {
  for (let t = 0; t < seconds - 1e-9; t += 0.1) { advance(s, s.flight, w, 0.1); if (heard) s.heard.nav2 = heard; radio.step(u, s, w, 0.1) }
}
const push = (key: string, seconds = 0): void => { radio.push(u, s, w, key, true); if (seconds) run(seconds); radio.push(u, s, w, key, false) }
const knob = (which: string, clicks: number): void => radio.knob(u, s, w, which, clicks)
const seen = (): string[] => { const p = paper(); radio.draw(p.c, u, s, w, kit); expect(p.depth()).toBe(0); expect(p.marks()).toBeGreaterThan(0); return p.words.map((x) => x.text) }
const shown = (): string => seen().join(' ')
const title = (): string => radio.page(u, s, w)?.title ?? ''
const tuned = () => s.radio.tuned
// station is a beacon heard on a magnetic radial, with the variation here 9 degrees east.
const station = (radial: number, more: Partial<Heard> = {}): Heard => ({ kind: 'VOR', identifier: 'UBG', place: s.flight.place, course: null, radial: (radial + 9) * D, distance: 26.6 * MILE, ranging: true, variation: 9 * D, slope: null, ...more })
// menu opens a page from a tab of the menu by its place in it.
const menu = (tab: number, item: number): void => { if (u.sheets.length) push('menu'); push('menu'); knob('outer', tab); knob('inner', item); push('knob') }

beforeEach(async () => {
  w = await world()
  heard = null
  s = begin(profile, flight({ place: place(28.12, -177.3, 1200) }), 'M-OCHI', w)
  u = radio.fresh(s, w)
  run(1)
})

describe('the second radio at home', () => {
  it('tunes the standby frequency with the two rings and brings it into use with its own key', () => {
    const before = tuned().com2.active
    tuned().com2.standby = 122800000
    knob('outer', 1)
    knob('inner', 4)
    expect(tuned().com2.standby).toBe(123900000)
    expect(tuned().com2.active).toBe(before)
    push('transfer')
    expect(tuned().com2).toEqual({ active: 123900000, standby: before })
    expect(shown()).toContain('123.900')
    expect(tuned().com1.active).not.toBe(123900000)
  })

  it('works the NAV after a push of the knob, and the COM again when it is let alone', () => {
    tuned().nav2.standby = 108000000
    push('knob')
    knob('inner', 3)
    expect(tuned().nav2.standby).toBe(108150000)
    push('transfer')
    expect(tuned().nav2.active).toBe(108150000)
    run(29)
    expect(u.focus).toBe('nav')
    run(2)
    expect(u.focus).toBe('com')
  })

  it('names whose frequency is tuned', () => {
    tuned().com2.active = 122900000
    tuned().com2.standby = 118325000
    run(1)
    expect(shown()).toContain('PMDY CTAF')
    expect(shown()).toContain('PMDY AWOS')
  })

  it('turns the volume up and down, and opens the squelch with a push', () => {
    s.radio.volume.com2 = 0.5
    knob('volume', 2)
    expect(s.radio.volume.com2).toBeCloseTo(0.6)
    expect(shown()).toContain('60%')
    const before = s.radio.squelch.com2
    push('volume')
    expect(s.radio.squelch.com2).toBe(!before)
    push('volume')
    expect(s.radio.squelch.com2).toBe(before)
  })

  it('goes off three seconds after it is turned past the detent, unless turned back', () => {
    s.radio.volume.com2 = 0
    knob('volume', -1)
    run(1)
    expect(shown()).toContain('Unit powering off in:')
    knob('volume', 1)
    run(4)
    expect(u.powered).toBe(true)
    knob('volume', -1)
    run(3.2)
    expect(u.powered).toBe(false)
    const p = paper()
    radio.draw(p.c, u, s, w, kit)
    expect(p.words).toEqual([])
    knob('inner', 3)
    push('menu')
    expect(u.sheets).toEqual([])
    knob('volume', 1)
    expect(shown()).toContain('GARMIN')
    run(radio.SPLASH + 0.2)
    expect(shown()).toContain('STBY')
  })

  it('tunes the emergency channel when the volume or the transfer key is held, and does not swap as well', () => {
    for (const key of ['volume', 'transfer']) {
      tuned().com2.active = 122800000
      const squelch = s.radio.squelch.com2
      radio.push(u, s, w, key, true)
      run(1)
      expect(shown()).toContain('Hold for 121.50')
      run(1)
      radio.push(u, s, w, key, false)
      expect(tuned().com2).toEqual({ active: 121500000, standby: 122800000 })
      expect(s.radio.squelch.com2).toBe(squelch)
    }
  })

  it('listens to the standby frequency while it is monitored, until the active one is heard', () => {
    push('monitor')
    expect(radio.hears(u, s).frequency).toBe(tuned().com2.standby)
    expect(seen()).toContain('MON')
    u.incoming.active = true
    expect(radio.listening(u)).toBe('active')
    expect(seen()).toContain('RX')
    push('monitor')
    u.incoming.active = false
    expect(radio.listening(u)).toBe('active')
  })

  it('transmits while its key is down, for thirty seconds at the most', () => {
    radio.push(u, s, w, 'talk', true)
    run(1)
    expect(radio.sending(u, s)).toBe(true)
    expect(seen()).toContain('TX')
    run(30)
    expect(radio.sending(u, s)).toBe(false)
    expect(s.messages.some((m) => /stuck/.test(m.words))).toBe(true)
    radio.push(u, s, w, 'talk', false)
    run(0.2)
    expect(s.messages.some((m) => /MIC/.test(m.words))).toBe(false)
  })

  it('shows a radio that has failed crossed out, and will not tune it', () => {
    u.failed.com = true
    const before = { ...tuned().com2 }
    knob('inner', 3)
    push('transfer')
    push('volume', 2)
    expect(tuned().com2).toEqual(before)
    seen()
  })
})

describe('the second radio with a station', () => {
  it('gives the way to it and how far, and its letters once they are made out', () => {
    heard = station(3)
    run(1)
    expect(shown()).toContain('183')
    expect(shown()).toContain('26.6')
    expect(shown()).not.toContain('UBG')
    run(9)
    expect(shown()).toContain('UBG')
    u.info = 'from'
    expect(shown()).toContain('003')
    u.info = 'off'
    expect(shown()).not.toContain('26.6')
  })

  it('shows how far off the course it is, on the side the course lies', () => {
    heard = station(0)
    s.course.nav2 = 182 * D
    run(0.1)
    const to = off(s)
    expect(to?.from).toBe(false)
    expect(Math.abs(to?.angle ?? 0) / D).toBeCloseTo(2)
    s.course.nav2 = 2 * D
    const from = off(s)
    expect(from?.from).toBe(true)
    // on the 000 radial with 002 set, the aircraft is left of course both going out and, with 178, coming in
    expect((from?.angle ?? 0) / D).toBeCloseTo(-2)
    s.course.nav2 = 178 * D
    expect((off(s)?.angle ?? 0) / D).toBeCloseTo(-2)
  })

  it('sets the course by the knob and straight to the station, unless the flight display has it', () => {
    heard = station(0)
    run(0.1)
    push('menu')
    knob('inner', 4)
    push('knob')
    expect(u.focus).toBe('course')
    s.course.nav2 = 100 * D
    knob('outer', 1)
    knob('inner', -2)
    expect(s.course.nav2 / D).toBeCloseTo(108)
    push('top')
    expect(s.course.nav2 / D).toBeCloseTo(180)
    s.course.nav2 = 192 * D
    expect(shown()).toContain('12°')
    s.source = 'nav2'
    knob('inner', 5)
    expect(s.course.nav2 / D).toBeCloseTo(192)
  })

  it('has no course to set on a localizer', () => {
    heard = station(0, { kind: 'LOC', identifier: 'IABC', course: 60 * D })
    run(0.1)
    push('menu')
    knob('inner', 4)
    push('knob')
    expect(u.focus).not.toBe('course')
    expect(shown()).toContain('LOC')
    expect(off(s)?.full).toBeCloseTo(2.5 * D)
  })

  it('turns the letters on and off from the volume, which it sets', () => {
    const before = s.radio.morse.nav2
    push('bottom')
    expect(u.focus).toBe('volume')
    s.radio.volume.nav2 = 0.5
    knob('outer', 1)
    knob('inner', 1)
    expect(s.radio.volume.nav2).toBeCloseTo(0.61)
    push('knob')
    expect(s.radio.morse.nav2).toBe(!before)
  })
})

describe('the timer', () => {
  beforeEach(() => { push('menu'); knob('inner', 5); push('knob') })
  it('counts up, stops and goes back to nought', () => {
    expect(u.focus).toBe('timer')
    push('bottom')
    run(65)
    expect(shown()).toContain('00:01:05')
    push('bottom')
    run(5)
    expect(shown()).toContain('00:01:05')
    push('top')
    expect(count(u.timer)).toBe(0)
  })

  it('counts down from what is set, tells the pilot, and goes on past nought', () => {
    knob('outer', 1)
    expect(shown()).toContain('DN')
    expect(u.timer.down).toBe(true)
    knob('inner', 1)
    knob('outer', 1)
    knob('inner', 10)
    push('knob')
    expect(u.timer.start % 60).toBe(10)
    u.timer.start = 10
    push('bottom')
    run(9)
    expect(s.messages.some((m) => /Timer/.test(m.words))).toBe(false)
    run(7)
    expect(s.messages.some((m) => m.words === 'Timer has expired.')).toBe(true)
    expect(shown()).toContain('-00:00:0')
  })
})

describe('finding a frequency', () => {
  it('opens when the knob is held, on the radio the knob works', () => {
    push('knob', 1.6)
    expect(title()).toBe('Select Frequency')
    expect(u.focus).toBe('com')
    push('top')
    push('knob')
    push('knob', 1.6)
    expect(u.focus).toBe('nav')
  })

  it('lists the nearest airport with how far and which way, and puts its frequency in standby', () => {
    push('knob', 1.6)
    knob('outer', 3)
    const p = radio.page(u, s, w)
    expect(p?.category).toBe('Nearest APT')
    expect(p?.item?.title).toBe('PMDY')
    expect((p?.item?.distance ?? 0) / MILE).toBeCloseTo(6.5, 0)
    push('knob')
    knob('inner', 1)
    const chosen = radio.page(u, s, w)?.item?.stations[0].frequency
    push('knob')
    expect(u.sheets).toEqual([])
    expect(tuned().com2.standby).toBe(chosen)
  })

  it('finds an airport by its letters', () => {
    push('knob', 1.6)
    knob('outer', 2)
    push('knob')
    for (const letter of 'PMDY') { knob('inner', letter.charCodeAt(0) - 64); knob('outer', 1) }
    expect(radio.page(u, s, w)?.item?.words).toBe('HENDERSON FLD')
    push('knob')
    expect(radio.page(u, s, w)?.item?.stations).toHaveLength(1)
    push('knob')
    expect([122900000, 118325000, 126200000]).toContain(tuned().com2.standby)
  })

  it('keeps a frequency of the pilot by a name, changes it and deletes it', () => {
    push('knob', 1.6)
    knob('outer', 1)
    push('knob')
    knob('inner', 1) // megahertz
    knob('outer', 2)
    push('knob')
    knob('inner', 1)
    push('knob')
    knob('outer', 1)
    push('knob')
    expect(s.radio.own).toEqual([{ band: 'com', frequency: 122500000, name: 'A' }])
    push('top')
    expect(title()).toBe('Edit User Frequency')
    knob('inner', 1)
    knob('outer', 3)
    push('knob')
    expect(s.radio.own).toEqual([{ band: 'com', frequency: 123500000, name: 'A' }])
    push('top')
    knob('outer', 4)
    push('knob')
    expect(title()).toBe('Confirm Delete')
    push('knob')
    expect(s.radio.own).toEqual([])
  })

  it('deletes every frequency of one band and leaves the other', () => {
    s.radio.own = [{ band: 'com', frequency: 122500000, name: 'A' }, { band: 'nav', frequency: 110000000, name: 'B' }]
    push('knob', 1.6)
    knob('outer', 1)
    push('top')
    knob('outer', 4)
    push('knob')
    knob('outer', 1)
    push('knob')
    knob('outer', -1)
    push('knob')
    expect(s.radio.own).toEqual([{ band: 'nav', frequency: 110000000, name: 'B' }])
  })

  it('says why it finds nothing without a database', () => {
    w = { ...w, database: null }
    push('knob', 1.6)
    knob('outer', 9)
    expect(shown()).toContain('No database')
    push('knob')
    run(0.1)
    expect(s.messages.some((m) => /Active DB/.test(m.words))).toBe(true)
  })
})

describe('its settings', () => {
  it('changes the spacing of the channels', () => {
    s.radio.spacing = 25000
    menu(1, 0)
    knob('outer', 1)
    knob('inner', -1)
    expect(s.radio.spacing).toBe(8330)
  })

  it('sets the squelch by hand with a push and back to automatic with another', () => {
    menu(1, 0)
    push('knob')
    knob('inner', 5)
    expect(u.threshold).toBeCloseTo(0.55)
    push('knob')
    expect(u.threshold).toBeNull()
  })

  it('gives the soft keys other work', () => {
    menu(1, 3)
    knob('inner', 2)
    push('top')
    expect(seen()).toContain('ICS')
    push('top')
    expect(title()).toBe('Intercom')
    u.keys = ['talk', 'blank']
    push('top')
    radio.push(u, s, w, 'top', true)
    expect(u.talking).toBe(true)
    radio.push(u, s, w, 'top', false)
    expect(u.talking).toBe(false)
    expect(radio.soft(u, s, w)[1]).toBeNull()
  })

  it('writes distances and bearings in the units chosen', () => {
    heard = station(3)
    run(0.1)
    menu(1, 4)
    knob('inner', 2)
    knob('outer', 1)
    knob('inner', 1)
    push('top')
    expect(u.units).toMatchObject({ distance: 'metric', angle: 'true' })
    expect(shown()).toContain('49.3')
    expect(shown()).toContain('192')
  })

  it('dims with the light on the panel and by the offset', () => {
    u.light = 0.2
    const before = radio.brightness(u)
    menu(2, 1)
    knob('outer', 2)
    knob('inner', 10)
    expect(radio.brightness(u)).toBeCloseTo(before + 0.05)
    radio.power(u, s, false)
    expect(radio.brightness(u)).toBe(0)
  })

  it('opens its messages from the key that flashes, and lets them go once read', () => {
    u.timer.told = true
    run(0.1)
    expect(radio.soft(u, s, w)[1]?.words).toBe('MSG')
    push('bottom')
    expect(shown()).toContain('Timer has expired.')
    push('bottom')
    expect(u.sheets).toEqual([])
  })

  it('names a database by its year and its number in it', () => {
    expect(cycle('2026-11-26')).toBe('2612')
    expect(cycle('2026-01-22')).toBe('2601')
    expect(date('2026-11-26')).toBe('26-NOV-26')
  })
})

describe('every page', () => {
  // each page, in the ways it can stand, with what the world lacks
  const stands: Record<string, () => void> = { 'in flight': () => undefined, 'on the ground': () => { s.flight = { ...s.flight, grounded: true } }, 'without a database': () => { w = { ...w, database: null } }, 'with a station': () => { heard = station(40) } }
  for (const [name, stand] of Object.entries(stands))
    it(`opens and answers every control ${name}`, () => {
      const controls: (() => void)[] = [() => knob('outer', 1), () => knob('outer', -1), () => knob('inner', 1), () => knob('inner', -1), () => push('knob'), () => push('top'), () => push('bottom'), () => push('menu'), () => push('monitor'), () => push('transfer'), () => push('volume'), () => knob('volume', 1)]
      const one = { band: 'com' as const, frequency: 122500000, name: 'A' }
      for (const sheet of radio.PAGES)
        for (let tab = 0; tab < 3; tab++)
          for (let at = 0; at < 8; at++)
            for (const control of controls) {
              s = begin(profile, s.flight, 'M-OCHI', w)
              s.radio.own = [one]
              u = radio.fresh(s, w)
              stand()
              run(0.1)
              const item = { title: 'PMDY', words: 'CTAF', distance: null, bearing: null, stations: [one] }
              radio.open(u, sheet, { tab: sheet === 'menu' || sheet === 'database' ? tab : tab % 2, at: 0, items: [item, item], entry: ['form', 'erase', 'purge'].includes(sheet) ? { frequency: 122500000, words: 'A', place: null, old: at % 2 ? one : null } : null })
              u.searched = { com: at % 7, nav: at % 5 }
              const rows = radio.page(u, s, w)?.rows.length ?? 0
              if (at && at >= Math.max(rows, sheet === 'find' ? 7 : 0)) continue
              u.sheets[0].at = sheet === 'find' ? 0 : at
              seen()
              control()
              run(0.1)
              seen()
            }
    })

  it('opens and answers every control at home, whatever the knob works', () => {
    for (const focus of ['com', 'nav', 'timer', 'course', 'volume'] as const)
      for (const control of [() => knob('outer', 1), () => knob('inner', 1), () => push('knob'), () => push('top'), () => push('bottom')]) {
        u = radio.fresh(s, w)
        u.focus = focus
        u.shows = focus === 'timer' ? 'timer' : focus === 'course' ? 'course' : 'frequency'
        control()
        run(0.1)
        seen()
      }
  })
})
