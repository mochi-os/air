// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { SR22, SR22T } from '../cirrus'
import { acknowledge, calling, type Crew, type Level, type Look, type Messages, open, over, OWN, patience, quiet, raised, type Rule, shut, tell, waiting, watch } from './alert'
import { fresh } from './director'
import { reading } from './engine'
import type { Flight, Profile } from './flight'
import { FOOT, GALLON, KNOT, MINUTE } from './paint'
import { flight } from './testing'

const look = (o: Partial<Flight> = {}, more: Partial<Look> = {}, profile: Profile = SR22): Look => {
  const f = flight(o)
  return { flight: f, profile, read: reading(f, profile), director: fresh(), altitude: f.pressure, chosen: null, path: null, descent: null, idle: 0, rescue: 'off', unwatched: false, ...more }
}
const names = (crew: Crew) => raised(crew).map((r) => `${r.words} ${r.level}${r.fresh ? ' !' : ''}`)
const fake = (words: string, level: Level, on: { now: boolean }, after?: number): Rule => ({ words, text: words.toLowerCase(), level, when: () => on.now, after })
const kilograms = (gallons: number) => gallons * GALLON * SR22.density

describe('the crew alerts', () => {
  it('stand worst first, the latest on top, and those acknowledged under those that are not', () => {
    const on = [0, 1, 2, 3].map(() => ({ now: false }))
    const rules = [fake('A', 'advisory', on[0]), fake('B', 'caution', on[1]), fake('C', 'caution', on[2]), fake('W', 'warning', on[3])]
    const crew = quiet()
    on[0].now = on[1].now = true
    watch(crew, rules, look(), 0)
    expect(names(crew)).toEqual(['B caution !', 'A advisory !'])
    expect(calling(crew)).toBe('caution')
    acknowledge(crew)
    expect(names(crew)).toEqual(['B caution', 'A advisory !'])
    on[2].now = on[3].now = true
    watch(crew, rules, look(), 5)
    expect(names(crew)).toEqual(['W warning !', 'C caution !', 'B caution', 'A advisory !'])
    expect(calling(crew)).toBe('warning')
    acknowledge(crew)
    acknowledge(crew)
    acknowledge(crew)
    expect(calling(crew)).toBe(null)
    expect(names(crew)).toEqual(['W warning', 'C caution', 'B caution', 'A advisory'])
  })
  it('wait as long as their rule says, and outlast their cause by a moment', () => {
    const on = { now: true }
    const rules = [fake('B', 'caution', on, 20)]
    const crew = quiet()
    watch(crew, rules, look(), 0)
    watch(crew, rules, look(), 19)
    expect(names(crew)).toEqual([])
    watch(crew, rules, look(), 20)
    expect(names(crew)).toEqual(['B caution !'])
    on.now = false
    watch(crew, rules, look(), 21)
    expect(names(crew)).toEqual(['B caution !'])
    watch(crew, rules, look(), 22.1)
    expect(names(crew)).toEqual([])
    // A wait broken off starts again.
    on.now = true
    watch(crew, rules, look(), 30)
    on.now = false
    watch(crew, rules, look(), 45)
    on.now = true
    watch(crew, rules, look(), 46)
    watch(crew, rules, look(), 60)
    expect(names(crew)).toEqual([])
  })
  it('call again when they get worse, and not when they ease', () => {
    const [mild, bad] = [{ now: true }, { now: false }]
    const rules = [fake('F', 'caution', mild), fake('F', 'warning', bad)]
    const crew = quiet()
    watch(crew, rules, look(), 0)
    acknowledge(crew)
    bad.now = true
    watch(crew, rules, look(), 1)
    expect(names(crew)).toEqual(['F warning !'])
    acknowledge(crew)
    bad.now = false
    watch(crew, rules, look(), 2)
    expect(names(crew)).toEqual(['F caution'])
  })
})

describe('the aircraft’s own alerts', () => {
  const says = (l: Look, minutes = 0): string[] => {
    const crew = quiet()
    watch(crew, l.profile.alerts, l, 0)
    watch(crew, l.profile.alerts, l, minutes * 60)
    return raised(crew).map((r) => `${r.words} ${r.level}`)
  }
  it('are none in an ordinary cruise, for either', () => {
    expect(says(look({}, {}, SR22), 60)).toEqual([])
    expect(says(look({}, {}, SR22T), 60)).toEqual([])
  })
  it('follow the manual’s figures for fuel', () => {
    const f = flight()
    const with_ = (left: number, right: number) => says(look({ supplies: { ...f.supplies, fuel: [kilograms(left), kilograms(right)] } }))
    expect(with_(30, 21)).toEqual(['FUEL IMBALANCE advisory'])
    expect(with_(30, 19)).toEqual(['FUEL IMBALANCE caution'])
    expect(with_(30, 17)).toEqual(['FUEL IMBALANCE warning'])
    expect(with_(7, 6.9)).toEqual(['FUEL LOW TOTAL caution'])
    expect(with_(4, 4.5)).toEqual(['FUEL LOW TOTAL warning'])
    expect(with_(0.9, 8)).toEqual(['FUEL LOW LEFT warning', 'FUEL LOW TOTAL warning'])
  })
  it('ask for oxygen above 14,000 ft at once, and above 12,500 in the end', () => {
    expect(says(look({ pressure: 14500 * FOOT }))).toEqual(['OXYGEN REQUIRED caution'])
    expect(says(look({ pressure: 13000 * FOOT }), 30)).toEqual([])
    expect(says(look({ pressure: 13000 * FOOT }), 41)).toEqual(['OXYGEN REQUIRED warning'])
    const f = flight()
    expect(says(look({ pressure: 16000 * FOOT, supplies: { ...f.supplies, breathing: true } }), 60)).toEqual([])
  })
  it('know the turbocharged engine’s limits from the plain one’s', () => {
    const f = flight()
    const hard = { engine: { ...f.engine, manifold: 37 * 3386.389, exhaust: [960, 940], alternate: true } }
    expect(says(look(hard, {}, SR22T)).sort()).toEqual(['ALT AIR OPEN caution', 'MANIFOLD PRESSURE caution', 'TIT warning'])
    expect(says(look(hard, {}, SR22))).toEqual([])
    const fast = { engine: { ...f.engine, speed: (2600 * Math.PI) / 30 } }
    expect(says(look(fast, {}, SR22T), 1)).toEqual(['RPM warning'])
    expect(says(look(fast, {}, SR22), 1)).toEqual([])
  })
  it('tell a dead alternator by its current, its bus and at last its battery', () => {
    const power = { essential: 26, main: [24.2, 28.2] as [number, number], batteries: [-18, 1] as [number, number], alternators: [0, 30] as [number, number] }
    expect(says(look({ power }))).toEqual(['MAIN BUS 1 VOLTS caution'])
    expect(says(look({ power }), 0.4)).toEqual(['ALTERNATOR 1 CURRENT caution', 'MAIN BUS 1 VOLTS caution'])
    expect(says(look({ power }), 0.6)).toEqual(['ALTERNATOR 1 CURRENT caution', 'BATTERY 1 CURRENT caution', 'MAIN BUS 1 VOLTS caution'])
  })
  it('speak up for what is left set', () => {
    const f = flight()
    expect(says(look({ brake: true }))).toEqual(['PARK BRAKE caution'])
    expect(says(look({ outside: -2, heat: false }), 0.3)).toEqual(['PROBE HEAT OFF caution'])
    expect(says(look({ lever: 1, flap: 0.5, airspeed: 120 * KNOT }))).toEqual(['FLAPS AIRSPEED INHIBIT caution'])
    expect(says(look({ grounded: true, speed: 5, lever: 0, engine: { ...f.engine, power: 0.95, flow: (27 * GALLON * SR22.density) / 3600 } }))).toEqual(['TAKEOFF FLAPS caution'])
  })
})

describe('the unit’s own alerts', () => {
  const held = () => Object.assign(fresh(), { on: true, autopilot: true, lateral: 'GPS', vertical: 'ALT' })
  const says = (l: Look): string[] => {
    const crew = quiet()
    watch(crew, OWN, l, 0)
    watch(crew, OWN, l, 700)
    return raised(crew).map((r) => `${r.words} ${r.level}`)
  }
  it('ask a pilot who has gone quiet, sooner the thinner the air', () => {
    expect(patience(5000 * FOOT)).toBe(27 * 60)
    expect(patience(18000 * FOOT)).toBeCloseTo(20 * 60, 6)
    expect(patience(25000 * FOOT)).toBeCloseTo(5 * 60, 6)
    expect(patience(35000 * FOOT)).toBe(0)
    const at = (feet: number, idle: number) => says(look({ pressure: feet * FOOT }, { director: held(), idle }))
    expect(at(18000, 1190)).toEqual([])
    expect(at(18000, 1210)).toEqual(['ARE YOU ALERT? advisory'])
    expect(at(18000, 1270)).toEqual(['HYPOXIA ALERT caution'])
    expect(at(18000, 1330)).toEqual(['AUTO DESCENT warning'])
    expect(at(6000, 28 * 60 + 5)).toEqual(['ARE YOU ALERT? caution'])
    expect(at(6000, 29 * 60 + 5)).toEqual(['EMER AUTOLAND warning'])
    expect(says(look({}, { idle: 9999 }))).toEqual([]) // flying by hand
  })
  it('notice a climb away from the altitude chosen, and a course that will not be met', () => {
    const up = Object.assign(held(), { vertical: 'VS' })
    expect(says(look({ climb: 700 * MINUTE }, { director: up, altitude: 5000 * FOOT, chosen: 4000 * FOOT }))).toEqual(['ALTITUDE SEL advisory'])
    expect(says(look({ climb: 700 * MINUTE }, { director: up, altitude: 5000 * FOOT, chosen: 9000 * FOOT }))).toEqual([])
    const armed = Object.assign(held(), { lateral: 'HDG', waiting: 'GPS' })
    const path = { course: 0, across: 3000 }
    expect(says(look({ track: Math.PI / 6 }, { director: armed, path }))).toContain('COURSE SELECT advisory')
    expect(says(look({ track: -Math.PI / 6 }, { director: armed, path }))).not.toContain('COURSE SELECT advisory')
  })
})

describe('the messages', () => {
  it('flash until the list is opened, and go once they are over', () => {
    const m: Messages = {}
    expect(waiting(m)).toBe(null)
    tell(m, 'timer', 'TIMER EXPIRED', 'Timer 1 has expired.', 1)
    tell(m, 'rnp', 'UNABLE RNP', 'Estimated position error exceeds RNP.', 2)
    tell(m, 'timer', 'TIMER EXPIRED', 'Timer 1 has expired.', 3)
    expect(waiting(m)).toBe('new')
    expect(open(m).map((x) => x.title)).toEqual(['UNABLE RNP', 'TIMER EXPIRED'])
    expect(waiting(m)).toBe('some')
    over(m, 'rnp')
    expect(open(m).map((x) => x.title)).toEqual(['TIMER EXPIRED'])
    tell(m, 'gps', 'GPS', 'lost', 9)
    over(m, 'gps') // before it was read: it stays, greyed
    expect(open(m).map((x) => [x.title, x.live])).toEqual([['TIMER EXPIRED', true], ['GPS', false]])
    shut(m)
    expect(waiting(m)).toBe('some')
    expect(Object.keys(m)).toEqual(['timer'])
  })
})
