// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'

import PHRASES from './phrases.json'
import { counted, cut, place, recording, spelled, strip } from './voice'

const clips = (words: string) => cut(words).clips
const said = (words: string) => clips(words).map((c) => PHRASES.find((p) => recording(p) === c))
describe('the voice', () => {
  it('has a file of its own for each phrase', () => {
    expect(new Set(PHRASES.map(recording)).size).toBe(PHRASES.length)
    expect(recording("Don't sink")).toBe('dont-sink')
    expect(recording("One o'clock")).toBe('one-oclock')
  })
  it('cuts what is said into the longest it has', () => {
    expect(said('Terrain ahead, pull up; terrain ahead, pull up')).toEqual(['Terrain ahead, pull up', 'Terrain ahead, pull up'])
    expect(said('Obstacle, obstacle; pull up, pull up')).toEqual(['Obstacle, obstacle', 'Pull up, pull up'])
    expect(said("Traffic, eleven o'clock, same altitude, more than ten miles")).toEqual(['Traffic', "Eleven o'clock", 'Same altitude', 'More than ten miles'])
    expect(said("Traffic, twelve o'clock, high, two miles")).toEqual(['Traffic', "Twelve o'clock", 'High', 'Two', 'Miles'])
    expect(cut('high above nobody')).toEqual({ clips: ['high'], lost: ['above', 'nobody'] })
  })
  it('counts, spells and names', () => {
    expect([7, 14, 20, 45, 100, 118, 183].map(counted)).toEqual(['seven', 'fourteen', 'twenty', 'forty five', 'one hundred', 'one hundred eighteen', 'one hundred eighty three'])
    expect(spelled('M-OCHI')).toBe('mike oscar charlie hotel india')
    expect(spelled('N1XZ')).toBe('november one x-ray zulu')
    expect([strip('06'), strip('24L'), strip('9C')]).toEqual(['zero six', 'two four left', 'nine center'])
    expect(place({ name: 'HENDERSON FLD', identifier: 'PMDY' })).toBe('Henderson Field')
    expect(place({ name: 'ELSEWHERE', identifier: 'PHNL' })).toBe('papa hotel november lima')
  })
  it('has every word it counts and spells with', () => {
    for (let n = 1; n < 1000; n++) expect(cut(counted(n)).lost, String(n)).toEqual([])
    const letters = PHRASES.slice(PHRASES.indexOf('Alfa'), PHRASES.indexOf('Zulu') + 1).map(recording)
    expect(letters.map((word) => word[0]).join('')).toBe('abcdefghijklmnopqrstuvwxyz')
    expect(clips(spelled('ABCDEFGHIJKLMNOPQRSTUVWXYZ'))).toEqual(letters)
    for (const c of '0123456789') expect(clips(spelled(c)).length, c).toBe(1)
  })
})
