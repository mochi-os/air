// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeEach, describe, expect, it } from 'vitest'
import { begin, step as advance, type Suite, type World } from '../suite'
import { flight, profile, world } from '../testing'
import * as audio from './index'
import { heed } from './voice'

let w: World, s: Suite, u: audio.Unit
// run lets time go by, a tenth of a second at a time.
function run(seconds: number, before: () => void = () => undefined): void {
  for (let t = 0; t < seconds - 1e-9; t += 0.1) { advance(s, s.flight, w, 0.1); before(); audio.step(u, s, w, 0.1) }
}
const press = (key: string, seconds = 0): void => { audio.push(u, s, w, key, true); if (seconds) run(seconds); audio.push(u, s, w, key, false) }
const lit = (): string[] => Object.entries(audio.lamps(u, s)).filter(([, on]) => on).map(([name]) => name).sort()
const spoken = (): string[] => s.sounds.map((x) => ('say' in x ? x.say : 'ring' in x ? x.ring : `no ${x.hush}`))
beforeEach(async () => {
  w = await world()
  s = begin(profile, flight(), 'M-OCHI', w)
  u = audio.fresh(s, w)
  run(3)
  s.sounds = []
})

describe('the audio panel', () => {
  it('lights every lamp for two seconds as it is powered, then shows what was left', () => {
    audio.power(u, s, false)
    expect(lit()).toEqual([])
    audio.power(u, s, true)
    expect(lit()).toEqual([...audio.KEYS].sort())
    press('nav_1')
    run(2.1)
    expect(lit()).toEqual(['com_1', 'copilot', 'marker', 'microphone_1', 'passengers', 'pilot'])
  })

  it('leaves the pilot on COM 1 alone when it has no power', () => {
    press('microphone_2')
    press('nav_1')
    audio.power(u, s, false)
    const all = audio.hears(u, s)
    expect(Object.entries(all).filter(([, v]) => v > 0).map(([k]) => k)).toEqual(['com_1'])
    audio.push(u, s, w, 'talk', true)
    expect(audio.speaks(u, 'pilot').radio).toBe(1)
    expect(Object.values(audio.aloud(u, s)).every((v) => v === 0)).toBe(true)
  })

  it('selects a radio to speak on with its receiver, and keeps only those added by their own keys', () => {
    press('microphone_2')
    expect(lit()).toContain('com_2')
    expect(lit()).not.toContain('com_1')
    press('com_1')
    expect(audio.hears(u, s)).toMatchObject({ com_1: 0.6, com_2: 0.6, com_3: 0 })
    run(1)
    press('microphone_3')
    expect(lit()).toEqual(expect.arrayContaining(['com_1', 'com_3', 'microphone_3']))
    expect(lit()).not.toContain('com_2')
  })

  it('mutes the other radios while the one he speaks on is heard, until told not to', () => {
    press('com_2')
    u.incoming[1] = true
    expect(audio.hears(u, s)).toMatchObject({ com_1: 0.6, com_2: 0 })
    press('com_2', 2.1)
    expect(spoken()).toContain('Mute monitored COM on primary COM reception disabled')
    expect(lit()).toContain('com_2') // the long press was not a short one too
    expect(audio.hears(u, s).com_2).toBe(0.6)
  })

  it('gives the pilot the lower radio and the copilot the higher with two microphone keys together', () => {
    run(1)
    audio.push(u, s, w, 'microphone_3', true)
    run(1)
    press('microphone_1')
    audio.push(u, s, w, 'microphone_3', false)
    expect(lit()).toEqual(expect.arrayContaining(['com_1', 'com_3', 'microphone_1', 'microphone_3']))
    audio.push(u, s, w, 'talk', true)
    audio.push(u, s, w, 'converse', true)
    expect(audio.speaks(u, 'pilot').radio).toBe(1)
    expect(audio.speaks(u, 'copilot').radio).toBe(3)
    audio.push(u, s, w, 'converse', false)
    audio.push(u, s, w, 'talk', false)
    run(1)
    press('microphone_3')
    expect(lit()).not.toContain('microphone_1')
    run(1)
    press('microphone_1') // one finger, one after the other
    press('microphone_2')
    expect(u.transmitter).toEqual([1, 2])
    expect(audio.hears(u, s).com_2).toBe(0)
    expect(audio.hears(u, s, 'copilot').com_2).toBe(0.6)
  })

  it('flashes the microphone about once a second while speaking, and hears nothing on that radio', () => {
    audio.push(u, s, w, 'talk', true)
    let changes = 0, was = audio.lamps(u, s).microphone_1
    run(4, () => { const now = audio.lamps(u, s).microphone_1; if (now !== was) changes++; was = now })
    expect(changes).toBeGreaterThanOrEqual(7)
    expect(changes).toBeLessThanOrEqual(9)
    expect(audio.hears(u, s).com_1).toBe(0)
  })

  it('lets a station be heard once it is received, chosen and its letters are asked for', () => {
    press('nav_1')
    s.heard.nav1 = null
    expect(audio.hears(u, s).nav_1).toBe(0)
    s.heard.nav1 = { kind: 'VOR' } as never
    expect(audio.hears(u, s).nav_1).toBe(0)
    s.radio.morse.nav1 = true
    expect(audio.hears(u, s).nav_1).toBe(0.5)
  })

  it('mutes the marker heard at the first press, and drops it at the second', () => {
    s.heard.marker = 'O'
    expect(audio.hears(u, s).marker).toBeGreaterThan(0)
    press('marker')
    expect(audio.hears(u, s).marker).toBe(0)
    expect(lit()).toContain('marker')
    s.heard.marker = 'M'
    audio.step(u, s, w, 0.1)
    expect(audio.hears(u, s).marker).toBeGreaterThan(0) // the next is heard again
    press('marker')
    press('marker')
    expect(lit()).not.toContain('marker')
    const seen = new Set<string>()
    for (let t = 0; t < 3; t += 0.03) { s.time += 0.03; if (audio.lamps(u, s).middle) seen.add('on'); else seen.add('off') }
    expect([...seen].sort()).toEqual(['off', 'on']) // its own lamp blinks all the same
    expect(audio.lamps(u, s).outer).toBe(false)
  })

  it('shares the intercom among those whose lamps are lit', () => {
    expect(audio.hears(u, s)).toMatchObject({ copilot: 0.7, passengers: 0.7 })
    press('pilot')
    expect(audio.hears(u, s)).toMatchObject({ copilot: 0, passengers: 0, com_1: 0.6 })
    expect(audio.hears(u, s, 'copilot')).toMatchObject({ passengers: 0.7, com_1: 0.6 })
    press('passengers')
    expect(audio.hears(u, s, 'passengers')).toMatchObject({ com_1: 0, copilot: 0, passengers: 0.7 })
    expect(audio.speaks(u, 'pilot').intercom).toEqual([])
  })

  it('makes the copilot a passenger at a long press, whose key then does nothing', () => {
    press('copilot', 2.1)
    expect(spoken()).toContain('Copilot configured as passenger')
    expect(lit()).not.toContain('copilot')
    press('copilot')
    expect(lit()).not.toContain('copilot')
    press('passengers')
    expect(audio.hears(u, s).copilot).toBe(0)
    press('copilot', 2.1)
    expect(lit()).toContain('copilot')
  })

  it('mutes the passengers during reception when asked', () => {
    u.incoming[1] = true
    expect(audio.hears(u, s).passengers).toBe(0.7)
    press('passengers', 2.1)
    expect(audio.hears(u, s).passengers).toBe(0)
  })

  it('puts the radios on the cabin speaker, but for while he speaks, and the alerts always', () => {
    expect(audio.aloud(u, s)).toMatchObject({ com_1: 0, alerts: 1 })
    press('speaker')
    expect(audio.aloud(u, s).com_1).toBeCloseTo(0.36)
    audio.push(u, s, w, 'talk', true)
    expect(audio.aloud(u, s)).toMatchObject({ com_1: 0, alerts: 1 })
  })

  it('addresses the passengers after a long press on the speaker key', () => {
    press('speaker', 2.1)
    audio.push(u, s, w, 'talk', true)
    expect(audio.speaks(u, 'pilot')).toMatchObject({ radio: null, address: true })
    const seen = new Set<boolean>()
    run(1, () => seen.add(audio.lamps(u, s).speaker))
    expect(seen.size).toBe(2)
    audio.push(u, s, w, 'talk', false)
    press('speaker')
    expect(u.address).toBe(false)
    expect(lit()).not.toContain('speaker')
    run(1)
    press('microphone_1')
    press('microphone_2')
    press('speaker', 2.1)
    audio.push(u, s, w, 'talk', true)
    audio.push(u, s, w, 'converse', true)
    expect(audio.speaks(u, 'pilot').radio).toBe(1)
    expect(audio.speaks(u, 'copilot').address).toBe(true)
  })

  it('sets each volume where the cursor stands, which goes out by itself', () => {
    audio.knob(u, s, w, 'inner', 2)
    expect(u.volume.pilot).toBeCloseTo(0.8)
    expect(audio.scale(u, s)).toBeCloseTo(0.8)
    run(6)
    expect(u.cursor).toBeNull()
    audio.knob(u, s, w, 'outer', 4)
    audio.knob(u, s, w, 'inner', -20)
    expect(u.volume.speaker).toBe(0)
    audio.push(u, s, w, 'push', true)
    audio.push(u, s, w, 'push', false)
    expect(u.cursor).toBeNull()
    press('squelch')
    audio.knob(u, s, w, 'outer', -1)
    expect(u.cursor).toMatchObject({ at: 'pilot' })
    audio.knob(u, s, w, 'outer', -1)
    expect(u.cursor).toMatchObject({ at: 'squelch' })
    press('squelch')
    expect(u.cursor).toBeNull()
  })

  it('shares the telephone and the music in blue', () => {
    press('push')
    expect(audio.colours(u, s)).toMatchObject({ pilot: 'blue', copilot: 'blue', passengers: 'blue' })
    press('pilot')
    expect(audio.colours(u, s).pilot).toBeNull()
    expect(u.distribution.telephone).toEqual({ pilot: false, copilot: true, passengers: true })
    expect(u.shared.pilot).toBe(true)
    audio.knob(u, s, w, 'outer', 1)
    press('copilot')
    expect(u.distribution.music.copilot).toBe(false)
    press('nav_1')
    expect(u.cursor).toBeNull()
    expect(lit()).toContain('nav_1')
    press('push')
    run(11)
    expect(u.cursor).toBeNull()
  })

  it('hears nothing of what has nothing connected, and mutes what has while the radio is heard', () => {
    press('telephone')
    press('music')
    press('com_3')
    expect(lit()).toEqual(expect.arrayContaining(['telephone', 'music', 'com_3']))
    expect(audio.hears(u, s)).toMatchObject({ telephone: 0, music: 0, com_3: 0 })
    u.connected.music = true
    expect(audio.hears(u, s).music).toBe(0.5)
    u.incoming[1] = true
    expect(audio.hears(u, s).music).toBe(0)
    press('music', 2.1)
    expect(audio.hears(u, s).music).toBe(0.5)
    s.sounds = [{ say: 'Traffic' }]
    audio.step(u, s, w, 0.1)
    expect(audio.hears(u, s).music).toBe(0) // always during an alert
  })

  it('keeps two and a half minutes of what was received, and plays back the latest first', () => {
    press('play')
    expect(spoken()).toEqual(['fail'])
    for (const seconds of [100, 40, 30]) { u.incoming[1] = true; run(seconds); u.incoming[1] = false; run(1) }
    expect(u.recorder.blocks.map((b) => Math.round(b.length))).toEqual([30, 40])
    press('play')
    expect(u.recorder.playing).toMatchObject({ at: 0 })
    expect(audio.hears(u, s).recorder).toBeGreaterThan(0)
    press('play')
    expect(u.recorder.playing).toMatchObject({ at: 1 })
    press('marker')
    expect(u.recorder.playing).toBeNull()
    expect(lit()).toContain('marker')
    press('play')
    u.incoming[1] = true
    run(0.2)
    expect(u.recorder.playing).toBeNull()
    audio.power(u, s, false)
    expect(u.recorder.blocks).toEqual([])
  })

  it('sets the radios about the head by their numbers with 3D audio', () => {
    expect(Object.values(audio.bearings(u)).every((x) => x === 0)).toBe(true)
    press('pilot', 2.1)
    expect(spoken()).toEqual(['3D audio left', '3D audio right'])
    expect(audio.bearings(u).com_1).toBe(0)
    press('com_2')
    expect(audio.bearings(u).com_1).toBeLessThan(0)
    expect(audio.bearings(u).com_2).toBeGreaterThan(0)
    press('com_3')
    expect(audio.bearings(u).com_2).toBe(0)
  })

  it('does as it is told, and says when it did not understand', () => {
    const tell = (words: string) => { s.sounds = []; audio.push(u, s, w, 'command', true); audio.utter(u, words); audio.push(u, s, w, 'command', false); return spoken() }
    expect(tell('MIC two')).toEqual(['pass'])
    expect(u.transmitter).toEqual([2])
    expect(tell('Split COM one, three')).toEqual(['pass'])
    expect(u.transmitter).toEqual([1, 3])
    expect(tell('Disable monitored COM mute')).toEqual(['Monitored mute disabled'])
    expect(tell('Copilot is pass')).toEqual(['Copilot is passenger'])
    expect(tell('Speaker volume up')).toEqual(['pass'])
    expect(u.volume.speaker).toBeCloseTo(0.75)
    expect(tell('Distribute music to pilot and passenger')).toEqual(['pass'])
    expect(u.distribution.music).toEqual({ pilot: true, copilot: false, passengers: true })
    expect(tell('Three-D audio')).toEqual(['3D audio left', '3D audio right'])
    expect(tell('P-A')).toEqual(['pass'])
    expect(u.address).toBe(true)
    expect(tell('Make me a cup of tea')).toEqual(['fail'])
    expect(tell('')).toEqual(['fail'])
  })

  it('knows every phrase of the guide', () => {
    const phrases = ['COM one', 'MIC one', 'COM one MIC', 'COM two', 'MIC two', 'COM two MIC', 'COM three', 'MIC three', 'COM three MIC', 'Split COM', 'Split COM one, two', 'Split one, two', 'Split COM one, three', 'Split one, three', 'Split COM two, three', 'Split two, three', 'Monitored COM mute', 'Mute Monitored COM', 'Disable monitored COM mute', 'Monitored COM mute disable', 'Disable mute monitored COM', 'Mute monitored COM disable', 'AUX', 'Auxiliary', 'NAV one', 'NAV two', 'NAV',
      'Telephone', 'Phone', 'Jack', ...['telephone', 'phone', 'jack', 'MUSIC', 'passenger', 'pass'].flatMap((x) => [`${x} mute`, `mute ${x}`, `Disable ${x} mute`, `Mute ${x} disable`, `${x} mute disable`, `Disable mute ${x}`]), 'MUSIC', 'Pilot', 'Copilot', 'Passenger', 'Pass', 'Copilot is passenger', 'Copilot is pass', 'Copilot is crew',
      ...['Manual', 'Man'].flatMap((x) => [`${x} squelch`, `${x} squelch threshold up`, `${x} squelch volume up`, `${x} squelch threshold down`, `${x} squelch volume down`]), 'Speaker', 'P - A', 'Marker', 'Mute marker', 'Marker mute', 'Play', 'Read back', 'Say again', 'Cursor off', 'Cursor cancel', 'Cancel cursor',
      ...['Speaker', 'pilot', 'copilot', 'passenger', 'pass', 'marker', 'aux', 'auxiliary', 'telephone', 'phone', 'jack', 'music'].flatMap((x) => [`${x} volume up`, `${x} volume down`, `${x} volume`]), ...['telephone', 'phone', 'jack', 'music'].flatMap((x) => [`Distribute ${x} to all`, `Distribute ${x} none`, `Distribute ${x} to pilot copilot pass`]), 'Three-D audio', 'Standard audio']
    expect(phrases.filter((x) => !heed(x))).toEqual([])
    expect(['COM four', 'Split COM two, two', 'Distribute music to the dog', 'mute speaker', 'cabin volume up'].filter((x) => heed(x))).toEqual([])
  })

  it('takes every key, short and long, and every knob, from new', () => {
    for (const key of [...audio.KEYS, 'push', 'play', 'talk', 'converse', 'command'])
      for (const seconds of [0, 2.2]) {
        u = audio.fresh(s, w)
        run(2.1)
        const before = JSON.stringify([audio.colours(u, s), u])
        audio.push(u, s, w, key, true)
        if (seconds) run(seconds)
        audio.push(u, s, w, key, false)
        for (const ring of ['outer', 'inner']) audio.knob(u, s, w, ring, 1)
        expect(JSON.stringify([audio.colours(u, s), u])).not.toBe(before)
        for (const who of ['pilot', 'copilot', 'passengers'] as const) expect(Object.values(audio.hears(u, s, who)).every((x) => x >= 0 && x <= 1)).toBe(true)
      }
  })
})
