// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, type Place } from '../earth'
import { scan, sighting, threat, type Contact, type Other, type Own, type Rule, type Scan } from './traffic'

const D = DEGREE, MILE = 1852, FOOT = 0.3048
const here: Place = { latitude: 28 * D, longitude: 179.99 * D, altitude: 1000 }
const own: Own = { place: here, track: 0, heading: 0, speed: 60, climb: 0 }
const other = (bearing: number, miles: number, feet: number, track: number | null, speed = 60, climb = 0, altitude = true): Other => ({ identifier: 'X', place: { ...destination(here, bearing * D, miles * MILE), altitude: 1000 + feet * FOOT }, altitude, track: track === null ? null : track * D, speed, climb })
// the Cirrus's two levels (190-02955-03 Rev A, table 6-21)
const A: Rule = { time: 20, height: 600 * FOOT, range: 0.2 * MILE, silent: { time: 15, range: 0.2 * MILE } }
const B: Rule = { time: 30, height: 800 * FOOT, range: 0.55 * MILE, silent: { time: 15, range: 0.55 * MILE } }
const how: Scan = { rule: A, near: { range: 6 * MILE, height: 1200 * FOOT }, reach: { range: 22 * MILE, height: 10000 * FOOT }, most: 30 }

describe('traffic', () => {
  it('warns of one closing inside the time at a like height, and not of the same one going away', () => {
    // head on at 120 m/s together: 20 s is 1.3 miles
    expect(threat(own, other(0, 1.2, 0, 180), A)).toBe(true)
    expect(threat(own, other(0, 1.4, 0, 180), A)).toBe(false)
    expect(threat(own, other(0, 1.4, 0, 180), B)).toBe(true)
    expect(threat(own, other(0, 1.2, 0, 0, 90), A)).toBe(false)
    expect(threat(own, other(180, 1.2, 0, 180), A)).toBe(false)
  })
  it('lets one pass well above or below, unless it is coming to the same height in time', () => {
    expect(threat(own, other(0, 1.2, 700, 180), A)).toBe(false)
    expect(threat(own, other(0, 1.2, 700, 180), B)).toBe(true)
    expect(threat(own, other(0, 1.2, 700, 180, 60, -12), A)).toBe(true)
    expect(threat(own, other(0, 1.2, 700, 180, 60, 12), A)).toBe(false)
    expect(threat({ ...own, climb: 12 }, other(0, 1.2, 700, 180), A)).toBe(true)
  })
  it('warns of one alongside however it moves, and of one that says no height by time and range alone', () => {
    expect(threat(own, other(90, 0.15, 500, 0), A)).toBe(true)
    expect(threat(own, other(90, 0.25, 500, 0), A)).toBe(false)
    expect(threat(own, other(0, 1.2, 5000, 180, 60, 0, false), A)).toBe(false)
    expect(threat(own, other(0, 0.9, 5000, 180, 60, 0, false), A)).toBe(true)
  })
  it('sorts by threat, keeps an advisory eight seconds, and hears only so far', () => {
    const state = new Map<string, number>()
    const near = { ...other(0, 1.2, 0, 180), identifier: 'near' }, away = { ...near, track: 0, speed: 90 }
    const others = [{ ...other(45, 5, 300, 90), identifier: 'close' }, { ...other(45, 12, 300, 90), identifier: 'far' }, { ...other(45, 23, 0, 90), identifier: 'gone' }, { ...other(45, 5, 11000, 90), identifier: 'high' }]
    expect(scan(state, own, [...others, near], how, 100).map((c) => [c.identifier, c.level])).toEqual([['near', 'advisory'], ['close', 'near'], ['far', 'other']])
    expect(scan(state, own, [away], how, 107)[0].level).toBe('advisory')
    expect(scan(state, own, [away], how, 108.1)[0].level).toBe('near')
    expect(scan(state, own, Array.from({ length: 40 }, (_, k) => ({ ...near, identifier: `${k}` })), how, 200)).toHaveLength(30)
  })
  it('says where to look: by the clock from the nose, above or below, and in whole miles', () => {
    const from = (o: Other, heading = 0): Contact => scan(new Map(), { ...own, heading: heading * D }, [o], how, 0)[0]
    expect(sighting(from(other(1, 4.2, 900, 0)))).toEqual({ clock: 12, height: 'high', miles: 4 })
    expect(sighting(from(other(90, 0.8, -900, 0)))).toEqual({ clock: 3, height: 'low', miles: 0 })
    expect(sighting(from(other(90, 11, 100, 0), 90))).toEqual({ clock: 12, height: 'same', miles: 11 })
    expect(sighting(from(other(330, 3, 0, 0, 60, 0, false)))).toEqual({ clock: 11, height: null, miles: 3 })
    expect(from(other(0, 3, 0, 0, 60, 3)).trend).toBe(1)
    expect(from(other(0, 3, 0, 0, 60, -2)).trend).toBe(0)
    expect(from(other(181, 3, 0, 0)).relative).toBeLessThan(0)
  })
})
