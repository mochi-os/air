// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { kit } from './chart'
import { go } from './navigator/state'
import { hush, say } from './suite'
import { flight, make, place, profile, world } from './testing'
import * as whole from './whole'

const map = await world(), ON: whole.Supply = { display: true, navigator: true, standby: true, radio: true, audio: true, transponder: true }
const start = () => { const w = whole.begin(profile, flight(), 'M-OCHI', map, kit(make)); whole.step(w, flight(), ON, 0.1); return w }

describe('the five units together', () => {
  it('draws every map in with the wheel turned away from the pilot, and out toward him', () => {
    const w = start()
    w.standby.page = 'Map'
    go({ u: w.navigator, s: w.suite, w: w.world, k: w.kit }, 'map')
    const ranges = () => [w.display.setup.views[w.display.setup.view].chart.range, w.navigator.chart.range, w.standby.charts.Map.range]
    const roll = (way: number) => { for (const name of ['display', 'navigator', 'standby'] as const) whole.touch(w, name, whole.FACES[name].width * 0.3, whole.FACES[name].height * 0.5, 'wheel', way) }
    const first = ranges()
    roll(1)
    ranges().forEach((range, i) => expect(range, `${i}`).toBeLessThan(first[i]))
    roll(-1)
    expect(ranges()).toEqual(first)
  })
  it('hears no aircraft without the transponder, and shows no plan without the navigator', () => {
    const near = { identifier: 'N1', place: place(28.31, -177.4, 1000), altitude: true, track: 0, speed: 50, climb: 0 }, w = start(), f = flight({ others: [near] })
    whole.step(w, f, ON, 1)
    expect(w.suite.contacts.length).toBe(1)
    whole.step(w, f, { ...ON, transponder: false, navigator: false }, 1)
    expect(w.suite.contacts.length).toBe(0)
    expect([whole.brightness(w, 'navigator'), whole.brightness(w, 'display') > 0]).toEqual([0, true])
  })
  it('passes on what is said and what is hushed, and nothing the audio panel keeps from the pilot', () => {
    const w = start()
    whole.sounds(w)
    say(w.suite, 'Traffic')
    say(w.suite, 'Two hundred')
    hush(w.suite, 'Traffic')
    expect(whole.sounds(w)).toEqual([{ say: 'Two hundred' }, { hush: 'Traffic' }])
    expect(whole.sounds(w)).toEqual([])
  })
})
