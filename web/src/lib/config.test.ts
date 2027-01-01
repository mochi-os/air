// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { KEY_DEFAULTS } from '../game/keys'
import { FUEL, PRESETS, granted, matches, normalize } from '../game/stores'
import {
  type MissionConfig,
  DEFAULT_CONFIG,
  FRESH,
  SHARED,
  answered,
  arm,
  fight_of,
  rearm,
  start_of,
  TAB_FIELDS,
  opposite,
  CHATTER,
  HOLD,
  LEVELS,
  PHANTOM,
  assign,
  bindings,
  caught,
  detector,
  deviceDefaults,
  slot,
  profileBindings,
  profileFor,
  reaches,
  rebind,
  settle,
  succeed,
  unreachable,
  seedStart,
  engaged,
  weapons_of,
} from './config'

describe('seedStart', () => {
  it('seeds a recovery fuel state for every pattern case', () => {
    for (const start of ['case1', 'case2', 'case3'] as const) {
      expect(seedStart(DEFAULT_CONFIG, start).fuel).toBe(4500)
    }
  })
  it('seeds a recovery fuel state for the approach starts, and leaves their weather alone (#133)', () => {
    const night = { ...DEFAULT_CONFIG, tod: 'night' as const }
    for (const start of ['groove', 'final', 'tanker', 'closing', 'distant'] as const) {
      expect(seedStart(night, start)).toMatchObject({ fuel: 4500, tod: 'night' })
    }
  })
  it("seeds the loaded preset's fuel back for the launch starts", () => {
    for (const [name, fuel] of Object.entries(FUEL)) {
      const light = seedStart(
        { ...DEFAULT_CONFIG, stores: structuredClone(PRESETS[name]) },
        'case1'
      )
      for (const start of ['air', 'runway', 'apron', 'carrier', 'deck'] as const) {
        expect(seedStart(light, start).fuel).toBe(fuel)
      }
    }
  })
  it("seeds full internal for a fit of the player's own", () => {
    const own = normalize({ 1: { fixture: 'rail', stores: ['9m'] } })
    expect(matches(own)).toBe('')
    expect(seedStart({ ...DEFAULT_CONFIG, stores: own }, 'air').fuel).toBe(
      10800
    )
  })
  it('loads a fuel for every stores preset', () => {
    expect(Object.keys(FUEL).sort()).toEqual(Object.keys(PRESETS).sort())
  })
  it('defaults to the fuel of the preset its stores carry', () => {
    expect(DEFAULT_CONFIG.fuel).toBe(FUEL[matches(DEFAULT_CONFIG.stores)])
  })
  it('seeds the case weather alongside the fuel', () => {
    expect(seedStart(DEFAULT_CONFIG, 'case1')).toMatchObject({
      tod: 'day',
      clouds: 'none',
    })
    expect(seedStart(DEFAULT_CONFIG, 'case2')).toMatchObject({
      tod: 'day',
      clouds: 'mid_stratus',
    }) // the cases must NOT share a deck: 500 ft is a Case III ceiling
    expect(seedStart(DEFAULT_CONFIG, 'case3')).toMatchObject({
      tod: 'night',
      clouds: 'low_stratus',
    })
  })
  it('leaves weather alone for the launch starts', () => {
    const night = { ...DEFAULT_CONFIG, tod: 'night' as const }
    expect(seedStart(night, 'air').tod).toBe('night')
  })
})

// The config's shipped-key invariants (#116): a key read by the engine and
// shipped as a Settings switch was once absent from both the MissionConfig
// interface and DEFAULT_CONFIG, and nothing caught it: the interface carries a
// catch-all index signature, and engine.ts opens with @ts-nocheck.
describe('DEFAULT_CONFIG', () => {
  it('no longer carries the Distance LOD switch (#3): distance stages and spotting dots are the same for every player', () => {
    expect(DEFAULT_CONFIG).not.toHaveProperty('lod')
    expect(TAB_FIELDS.graphics).not.toContain('lod')
  })

  it('starts ready, on runway 06 into the trades (#133)', () => {
    expect(DEFAULT_CONFIG.cold).toBe(false)
    expect(DEFAULT_CONFIG.end).toBe('06')
  })

  it('no longer carries the flight hints switch: the game coaches nothing', () => {
    expect(DEFAULT_CONFIG).not.toHaveProperty('hints')
    expect(TAB_FIELDS.general).not.toContain('hints')
  })

  it('holds no undefined value', () => {
    // An undefined default is not a harmless gap. Reset assigns it,
    // JSON.stringify drops the key, and config/save upserts only what arrives —
    // so the stored row keeps its old value while the UI shows the default.
    const dropped = Object.keys(DEFAULT_CONFIG).filter(
      (key) => (DEFAULT_CONFIG as Record<string, unknown>)[key] === undefined
    )
    expect(dropped).toEqual([])
    expect(
      Object.keys(JSON.parse(JSON.stringify(DEFAULT_CONFIG)))
    ).toHaveLength(Object.keys(DEFAULT_CONFIG).length)
  })

  it('has a default for every field a Settings tab can reset', () => {
    // This is the gate that would have caught #116 where it was introduced,
    // rather than at the far end of a save round-trip.
    const missing: string[] = []
    for (const [tab, fields] of Object.entries(TAB_FIELDS)) {
      for (const field of fields) {
        if ((DEFAULT_CONFIG as Record<string, unknown>)[field] === undefined)
          missing.push(`${tab}.${field}`)
      }
    }
    expect(missing).toEqual([])
  })
})

describe('opposite', () => {
  it('reads an axis the other way round, and leaves an unbound one unbound', () => {
    expect(['5', '-5', '0', '-0', ''].map(opposite)).toEqual(['-5', '5', '-0', '0', ''])
  })
})

// An imported joystick profile is the one place arbitrary JSON reaches the
// stored bindings. It failed open: `typeof null === 'object'` passed the guard,
// spreading null is legal, and the player was told "Profile saved" while their
// button map was discarded (#120).
describe('profileBindings', () => {
  // The standard gamepad, NOT the generic joystick: the generic profile carries
  // the fewest default bindings, so a partial-map assertion against it is
  // nearly vacuous.
  const defaults = deviceDefaults('pad', 'standard')

  it('refuses null maps that pass a typeof test', () => {
    expect(
      profileBindings({ air: 'joystick', axes: null, buttons: null }, defaults)
    ).toBeNull()
  })

  it('refuses arrays, which are also typeof object', () => {
    expect(
      profileBindings({ air: 'joystick', axes: [], buttons: [] }, defaults)
    ).toBeNull()
  })

  it('refuses anything that is not a joystick profile', () => {
    expect(profileBindings(null, defaults)).toBeNull()
    expect(profileBindings('a string', defaults)).toBeNull()
    expect(profileBindings({ axes: {}, buttons: {} }, defaults)).toBeNull()
    expect(
      profileBindings({ air: 'keyboard', axes: {}, buttons: {} }, defaults)
    ).toBeNull()
  })

  it('merges a partial button map over the defaults rather than replacing it', () => {
    // The reachable half: an export predating a binding carries no entry for
    // it. Adopting the map wholesale left that action unbound on a file that is
    // perfectly valid.
    expect(Object.keys(defaults.buttons).length).toBeGreaterThan(1) // or the loop below asserts nothing
    const bindings = profileBindings(
      { air: 'joystick', axes: {}, buttons: { fire: '9' } },
      defaults
    )
    expect(bindings?.buttons.fire).toBe('9')
    for (const action of Object.keys(defaults.buttons)) {
      if (action !== 'fire')
        expect(bindings?.buttons[action]).toBe(defaults.buttons[action])
    }
  })

  it('merges a partial axis map over the defaults, as it always did', () => {
    const bindings = profileBindings(
      { air: 'joystick', axes: { pitch: '4' }, buttons: {} },
      defaults
    )
    expect(bindings?.axes.pitch).toBe('4')
    expect(bindings?.axes.roll).toBe(defaults.axes.roll)
  })

  it('keeps every binding a full profile declares', () => {
    const axes = { ...defaults.axes, yaw: '5' }
    const buttons = { ...defaults.buttons, fire: '2' }
    expect(
      profileBindings({ air: 'joystick', axes, buttons }, defaults)
    ).toEqual({ axes, buttons })
  })

  it('brings back the holds a profile exported (#322)', () => {
    const buttons = { ...defaults.buttons, acquire: '11:hold', 'radar.mode': '3,4:hold' }
    const exported = JSON.parse(JSON.stringify({ air: 'joystick', version: 1, axes: defaults.axes, buttons }))
    expect(profileBindings(exported, defaults)?.buttons).toEqual(buttons)
  })

  // A hand-written profile says "pitch": 1. Imported unchecked, the number
  // reached the Joystick tab, whose startsWith and replace threw on every
  // render, on every device signed in to the account.
  it('reads a whole number as its binding, so the tab gets text', () => {
    const bindings = profileBindings(
      { air: 'joystick', axes: { pitch: 4, yaw: -2 }, buttons: { fire: 9 } },
      defaults
    )
    expect(bindings?.axes.pitch).toBe('4')
    expect(bindings?.axes.yaw).toBe('-2')
    expect(bindings?.buttons.fire).toBe('9')
  })

  it('leaves an action at its default where the file holds no binding for it', () => {
    const bindings = profileBindings(
      {
        air: 'joystick',
        axes: { pitch: '4', roll: null, yaw: 1.5, throttle: 'up', look: [3] },
        buttons: { fire: '2', gear: true, hook: '3,x' },
      },
      defaults
    )
    expect(bindings?.axes.pitch).toBe('4')
    for (const action of ['roll', 'yaw', 'throttle', 'look'])
      expect(bindings?.axes[action], action).toBe(defaults.axes[action])
    expect(bindings?.buttons.fire).toBe('2')
    for (const action of ['gear', 'hook'])
      expect(bindings?.buttons[action], action).toBe(defaults.buttons[action])
    for (const value of [
      ...Object.values(bindings!.axes),
      ...Object.values(bindings!.buttons),
    ])
      expect(typeof value).toBe('string')
  })

  it('refuses a file none of whose bindings can be read', () => {
    expect(
      profileBindings(
        { air: 'joystick', axes: { pitch: null }, buttons: { fire: {} } },
        defaults
      )
    ).toBeNull()
  })

  it('does not alias the defaults it merged over', () => {
    const bindings = profileBindings(
      { air: 'joystick', axes: {}, buttons: {} },
      defaults
    )
    bindings!.buttons.fire = 'edited'
    expect(deviceDefaults('generic').buttons.fire).not.toBe('edited')
  })
})

// #152: a binding the device cannot reach is dropped in silence at the read,
// so nothing downstream may hand one out or fail to flag one.
describe('profileFor and the standard remap', () => {
  const stick = 'Turtle Beach VelocityOne Flightstick (10f5:7013)'

  it('gives a raw-HID stick its own profile when the browser has not remapped it', () => {
    expect(profileFor(stick, '').name).toBe(
      'Turtle Beach VelocityOne Flightstick'
    )
  })

  // RESOLVED 2026-09-15: the raw map stands aside once the browser has
  // remapped the pad. Remapped it reports 4 axes / 17 buttons, and the
  // VelocityOne map's throttle (-5), speedbrake (-6), castle pair (8/9), look
  // pair (3/4) and TRIGGER (17 of 0..16) all point past the end - three
  // working axes and no way to shoot. The standard map is written against
  // that layout and flies and fires.
  it('stands the raw map aside once the browser reports the standard layout', () => {
    expect(profileFor(stick, 'standard').name).toBe('Standard gamepad')
  })

  it('hands out only indices a standard pad reports', () => {
    expect(unreachable(deviceDefaults(stick, 'standard'), 4, 17)).toBe('')
  })

  // What the raw map WOULD have cost on such a pad - the reason for the above.
  it('would have left the raw map unable to shoot', () => {
    const raw = deviceDefaults(stick, '') // the profile an unmapped pad gets
    expect(reaches(raw.buttons.fire, 17)).toBe(false) // fire = 17, indices 0..16
    expect(reaches(raw.axes.throttle, 4)).toBe(false) // throttle = -5
    expect(reaches(raw.axes.weapon, 4, true)).toBe(false) // castle pair = 8/9
    expect(reaches(raw.axes.pitch, 4)).toBe(true) // ...while the basics land
  })

  it('still names the generic profile for an unknown stick', () => {
    expect(profileFor('No Name Stick', '').name).toBe('Generic joystick')
  })
})

// #152: what the recording carries, so "was the stick healthy?" is a grep.
describe('unreachable', () => {
  const healthy = {
    axes: { pitch: '1', roll: '0', look: '3', weapon: '8' },
    buttons: { fire: '17', gear: '0' },
  }

  it('says nothing when the device reports everything bound', () => {
    expect(unreachable(healthy, 10, 24)).toBe('')
  })

  it('names what a standard remap cannot reach, sorted', () => {
    // 4 axes / 17 buttons: fire is index 17 of 0..16; weapon is the castle
    // pair at 8/9; and look is a pair too, at 3/4 - axis 4 does not exist on a
    // 4-axis pad, so the ministick's vertical half is gone. pitch and roll,
    // both single and low, still land.
    expect(unreachable(healthy, 4, 17)).toBe('fire,look,weapon')
  })

  it('counts a pair as needing both halves', () => {
    // 9 axes has index 8 but not 9, so the castle pair is short by one.
    expect(unreachable({ axes: { weapon: '8' }, buttons: {} }, 9, 24)).toBe(
      'weapon'
    )
    expect(unreachable({ axes: { weapon: '8' }, buttons: {} }, 10, 24)).toBe('')
  })

  it('ignores unbound actions', () => {
    expect(
      unreachable({ axes: { zoom: '', trim: '' }, buttons: { hook: '' } }, 0, 0)
    ).toBe('')
  })
})

describe('reaches', () => {
  it('passes an unbound action', () => {
    expect(reaches('', 0)).toBe(true)
  })
  it('counts the index, not the sense prefix', () => {
    expect(reaches('-5', 6)).toBe(true)
    expect(reaches('-5', 5)).toBe(false)
  })
  it('needs both halves of a pair', () => {
    expect(reaches('8', 10, true)).toBe(true)
    expect(reaches('8', 9, true)).toBe(false) // 9 has axis 8 but not 9
    expect(reaches('8', 9)).toBe(true) // ...which a single axis does not need
  })
  it('needs every index a multi-button binding lists', () => {
    expect(reaches('2,3', 4)).toBe(true)
    expect(reaches('2,17', 4)).toBe(false)
  })

  // The zoom thumbwheel's half-axis form (engine.ts): "N+" reads N AND N+1,
  // and the engine parses it with parseInt. Judging it with Number gives NaN,
  // which fell through the non-finite guard and called an unreachable binding
  // fine - silent in exactly the direction #152 exists to end.
  it('reads the half-axis wheel form as the engine does', () => {
    expect(reaches('5+', 7)).toBe(true) // 7 axes: 5 and 6 both present
    expect(reaches('5+', 6)).toBe(false) // 6 axes: 5 present, 6 is not
    expect(reaches('5+', 4)).toBe(false) // neither
  })
  it('keeps the sense prefix off the wheel index too', () => {
    expect(reaches('-5+', 7)).toBe(true)
    expect(reaches('-5+', 6)).toBe(false)
  })
  it("reads a button's hold as that button (#322)", () => {
    expect(reaches('15:hold', 16)).toBe(true)
    expect(reaches('15:hold', 15)).toBe(false)
    expect(reaches('3,16:hold', 16)).toBe(false)
    expect(unreachable({ axes: {}, buttons: { acquire: '11:hold', fire: '7' } }, 4, 11)).toBe('acquire')
  })

  it('still treats a plain index as a single axis', () => {
    expect(reaches('5', 6)).toBe(true) // ...which "5+" would refuse
  })
})

// The Joystick tab reads its saved maps through bindings, so an account that
// already holds a number, or worse, renders rather than throwing.
describe('bindings', () => {
  it('keeps the forms the engine reads', () => {
    expect(
      bindings({
        a: '',
        b: '3',
        c: '-5',
        d: '5+',
        e: '-5+',
        f: '2,17',
        g: ' 2, 17 ',
      })
    ).toEqual({
      a: '',
      b: '3',
      c: '-5',
      d: '5+',
      e: '-5+',
      f: '2,17',
      g: '2,17',
    })
  })

  it('is how the Joystick tab reads a stick it has saved', () => {
    const settings = readFileSync(
      fileURLToPath(
        new URL('../components/SettingsDialog.tsx', import.meta.url)
      ),
      'utf8'
    )
    expect(settings).toMatch(/\.\.\.bindings\(saved\?\.axes\)/)
    expect(settings).toMatch(/= bindings\(saved\?\.buttons, true\)/)
  })

  it("keeps a button's hold in a button map, and nowhere else (#322)", () => {
    expect(bindings({ acquire: '15:hold', look: '15', both: '3,15:hold', spaced: ' 16 :hold' }, true)).toEqual({ acquire: '15:hold', look: '15', both: '3,15:hold', spaced: '16:hold' })
    expect(bindings({ acquire: '15:hold', a: '-5', b: '5+', c: '15:held', d: ':hold' }, true)).toEqual({ acquire: '15:hold' }) // a button has no sense and no wheel half
    expect(bindings({ pitch: '1:hold' })).toEqual({}) // an axis has no hold
  })

  it('drops what is not a binding', () => {
    expect(
      bindings({
        a: null,
        b: true,
        c: 1.5,
        d: 'pitch',
        e: '3,',
        f: {},
        g: [1],
        h: '--3',
      })
    ).toEqual({})
    expect(bindings(null)).toEqual({})
    expect(bindings([1, 2])).toEqual({})
  })
})

// A stick button's click and its hold (#322): "15" names the press, or the
// click once a hold is bound to the button, and "15:hold" the hold.
describe("a stick button's click and hold", () => {
  it('reads a binding part as its button and whether it is the hold, none for an empty part', () => {
    expect(slot('15')).toEqual({ index: 15, hold: false })
    expect(slot(' 15:hold ')).toEqual({ index: 15, hold: true })
    expect(slot('').index).toBeNaN() // never button 0
    expect(slot(':hold').index).toBeNaN()
  })

  it('binds a click and a hold of one button to two controls, each taking its own slot from the rest', () => {
    const base = { 'look.target': '15', gear: '7' }
    expect(assign(base, 'acquire', '15:hold')).toEqual({ 'look.target': '15', gear: '7', acquire: '15:hold' })
    expect(assign({ ...base, acquire: '15:hold' }, 'hook', '15')).toEqual({ 'look.target': '', gear: '7', acquire: '15:hold', hook: '15' })
    expect(assign({ ...base, acquire: '15:hold' }, 'hook', '15:hold')).toEqual({ 'look.target': '15', gear: '7', acquire: '', hook: '15:hold' })
    expect(assign({ chaff: '2,7', gear: '7' }, 'hook', '7')).toEqual({ chaff: '2', gear: '', hook: '7' }) // one button out of a list
  })

  it('takes a button a hold is bound to from the levels on it, and a level the holds on its button', () => {
    expect(assign({ fire: '17', 'brake.wheel': '17' }, 'acquire', '17:hold')).toEqual({ fire: '', 'brake.wheel': '', acquire: '17:hold' })
    expect(assign({ acquire: '17:hold', 'look.target': '17' }, 'fire', '17')).toEqual({ acquire: '', 'look.target': '', fire: '17' })
    expect(assign({ acquire: '17:hold' }, 'fire', '17:hold')).toEqual({ acquire: '', fire: '17' }) // a level takes the press
  })

  it('leaves a control its partner on the button they share', () => {
    expect(assign({ 'brake.wheel': '17' }, 'fire', '17')).toEqual({ 'brake.wheel': '17', fire: '17' })
    expect(assign({ 'trim.down': '12', gear: '12' }, 'antenna.down', '12')).toEqual({ 'trim.down': '12', gear: '', 'antenna.down': '12' })
    expect(assign({ 'antenna.up': '13' }, 'trim.up', '13')).toEqual({ 'antenna.up': '13', 'trim.up': '13' })
  })

  it('unbinds a control without touching the rest', () => {
    expect(assign({ fire: '17', acquire: '15:hold' }, 'acquire', '')).toEqual({ fire: '17', acquire: '' })
  })

  it("is the Joystick tab's binding, and its Detect's: a press held past the hold time binds the hold, where the control takes one", () => {
    expect(caught('acquire', 15, HOLD - 1)).toBe('15')
    expect(caught('acquire', 15, HOLD)).toBe('15:hold')
    expect(caught('fire', 17, 2000)).toBe('17') // a level takes no hold
    for (const level of ['fire', 'release', 'brake.wheel', 'trim.up', 'look.up', 'zoom.in']) expect(LEVELS.has(level), level).toBe(true)
    for (const press of ['acquire', 'radar.undesignate', 'look.target', 'radar.mode', 'radar.bars']) expect(LEVELS.has(press), press).toBe(false)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings).toContain('store(axes, assign(buttons, action, value))')
    expect(settings).toContain('const read = detector(name, baseline.buttons)') // Detect reads the live stick through detector, whose own test is below
    expect(settings).toMatch(/bind\.current = setButton\n[\s\S]*if \(found === undefined\) return\n\s*clearInterval\(timer\)\n\s*bind\.current\(name, found\)/) // and binds through the latest render's setter, not the one it began with
    expect(settings).toContain('(p) => p?.id === padId && p.connected && p.axes.length >= 2') // off the stick the tab lists
    expect(settings).toMatch(/\{!LEVELS\.has\(id\) && \(\n\s*<SelectItem value=\{`\$\{option\}:hold`\}>\n\s*<Trans>Button \{i\} hold<\/Trans>/) // a level's picker offers no hold
  })

  it("parts Detect's click from its hold at HOLD to the read, not at the 120 ms poll: a release just inside it is the click, a hold just past it the hold", () => {
    // Read every 8 ms as the Joystick tab does, from a press at 3 ms.
    const run = (action: string, up: number, baseline: boolean[] = [false, false, false]) => {
      const read = detector(action, baseline)
      for (let now = 0; now < 2000; now += 8) {
        const found = read(now, [false, now >= 3 && now < up, false])
        if (found !== undefined) return { found, now }
      }
      return undefined
    }
    const next = (t: number) => Math.ceil(t / 8) * 8 // the first read at or after t
    expect(run('acquire', 3 + HOLD - 10)).toEqual({ found: '1', now: next(3 + HOLD - 10) }) // let go 10 ms short: the click, seen on the next read
    expect(run('acquire', 3 + HOLD + 20)?.found).toBe('1:hold') // still down 20 ms past it: the hold
    expect(run('acquire', 3 + HOLD + 20)!.now).toBe(next(next(3) + HOLD)) // and called on the first read HOLD after the read that saw the press
    expect(run('fire', 3 + HOLD + 20)).toEqual({ found: '1', now: 8 }) // a level binds on the press
    expect(run('acquire', 3 + HOLD + 20, [false, true, false])).toBeUndefined() // a button down when Detect began is not the one pressed
  })

  it("reads through the thumbwheel's bounce at every phase of its 8 ms poll: a hold that chatters on the press is the hold, and a button down when Detect began counts once let go past its phantom (#318)", () => {
    const run = (down: (t: number) => boolean, phase: number, baseline = [false, false, false]) => {
      const read = detector('acquire', baseline)
      for (let now = phase; now < 2000; now += 8) {
        const found = read(now, [false, down(now), false])
        if (found !== undefined) return found
      }
      return undefined
    }
    // As recorded: the press chattering on 0-2, off 2-4, on 4-6, off 6-10 ms, then held, and let go.
    const pressed = (until: number) => (t: number) => (t >= 0 && t < 2) || (t >= 4 && t < 6) || (t >= 10 && t < until)
    for (let phase = -7; phase <= 0; phase++) {
      expect(run(pressed(10 + HOLD + 100), phase), `held, read from ${phase} ms`).toBe('1:hold')
      expect(run(pressed(186), phase), `clicked, read from ${phase} ms`).toBe('1')
      expect(run((t) => t >= 0 && t < 12, phase), `tapped for 12 ms, read from ${phase} ms`).toBe('1') // let go inside CHATTER, and still up past it: a click
    }
    expect(CHATTER).toBeGreaterThan(10) // past the 10 ms the press chatters for
    // Down when Detect began, let go at 50 with its phantom from 52 to 74, and pressed again at 300: that press is the one.
    const again = (t: number) => t < 50 || (t >= 52 && t < 74) || t >= 300
    for (let phase = -7; phase <= 0; phase++) expect(run(again, phase, [false, true, false]), `read from ${phase} ms`).toBe('1:hold')
    const bounced = (t: number) => t < 50 || t >= 52 // let go for 2 ms: its release's bounce, never a press
    for (let phase = -7; phase <= 0; phase++) expect(run(bounced, phase, [false, true, false]), `read from ${phase} ms`).toBeUndefined()
    expect(PHANTOM).toBeGreaterThan(24) // past the 24 ms the phantom ends by
  })
})

// The default keys put two controls on Enter and two on Space on purpose
// (keys.test.ts pins which). A rebind took the chord from every other control
// holding it, so putting Acquire target back on Enter after moving it away
// left the catapult's Launch unbound, and Fire weapon back on Space left a
// replay's Pause unbound.
// A layout saved before the padlock view went (#262) and the option keys came
// (#260): rebind had freed a chord by writing 'None' on its holder, which the
// renamed control no longer is, and the new defaults could land on a chord the
// player already used, so one key fired two controls.
describe('settle', () => {
  it("carries the padlock view's key to the weapon view and drops the retired controls", () => {
    expect(settle({ 'view.padlock': 'KeyP' })).toMatchObject({ 'view.weapon': 'KeyP' })
    const freed = settle({ 'view.chase': 'Digit6', 'view.padlock': 'None' })
    expect(freed['view.weapon']).toBe('None') // 6 went to the chase view, and stays its alone
    expect(settle({ 'view.padlock': 'None' })).toEqual({}) // a cleared padlock key is not the weapon view's: it keeps 6
    expect('view.padlock' in freed).toBe(false)
    expect('repeater' in settle({ repeater: 'KeyR' })).toBe(false)
    expect(settle({ 'view.padlock': 'KeyP', 'view.weapon': 'KeyK' })['view.weapon']).toBe('KeyK') // a binding of its own wins
  })
  // rebind wrote None on the control whose default the repeater took; with the
  // repeater's key dropped, nothing holds that default any more.
  it("gives a control back the default key a retired control had taken from it", () => {
    expect(settle({ repeater: 'KeyK', altitude: 'None' })).toEqual({})
    expect(settle({ repeater: 'KeyK', altitude: 'None', gear: 'KeyK' })).toEqual({ altitude: 'None', gear: 'KeyK' }) // another holds it now
    expect(settle({ altitude: 'None' })).toEqual({ altitude: 'None' }) // a key the player cleared himself stays cleared
  })
  it('leaves a newer default unbound where the player holds its chord for another control', () => {
    const kept = settle({ dump: 'Shift+Digit1' })
    expect(kept['option.cockpit']).toBe('None')
    expect(kept.dump).toBe('Shift+Digit1')
    expect(settle({ dump: 'Shift+Digit1' })['option.hud']).toBeUndefined() // the other new defaults stay
  })
  it('leaves the range keys unbound on a zoom the player saved on − or =, and the zoom on a Shift chord he holds (#329)', () => {
    expect(settle({})).toEqual({}) // a player who never rebound the zoom takes −/= for the range and Shift for the zoom
    expect(settle({ 'zoom.in': 'Equal', 'zoom.out': 'Minus' })).toEqual({ 'zoom.in': 'Equal', 'zoom.out': 'Minus', 'range.up': 'None', 'range.down': 'None' })
    expect(settle({ 'zoom.out': 'Equal' })).toEqual({ 'zoom.out': 'Equal', 'range.down': 'None' }) // − stays the range's, Shift+= the zoom's
    expect(settle({ 'view.reset': 'Shift+Equal', dump: 'Shift+Minus' })).toEqual({ 'view.reset': 'Shift+Equal', dump: 'Shift+Minus', 'zoom.in': 'None', 'zoom.out': 'None' })
    expect(settle({ 'look.up': 'Shift+ArrowUp', gear: 'KeyI' })).toEqual({ 'look.up': 'Shift+ArrowUp', gear: 'KeyI', 'tdc.up': 'None', 'radar.bars': 'None' }) // the cursor keys and the bars (#324, #318)
  })
  it('is laid on every config the engine takes, a visitor\'s cache included, as well as on a load', () => {
    const engine = readFileSync(fileURLToPath(new URL('../game/engine.ts', import.meta.url)), 'utf8')
    const sanitize = engine.slice(engine.indexOf('function sanitize_cfg(){'), engine.indexOf('\nlet dev_cursor'))
    expect(engine).toContain("import { deviceDefaults, opposite, unreachable, settle as keys_settle, succeed as sticks_succeed, slot as pad_slot, HOLD as PAD_HOLD, LEVELS as PAD_LEVELS, CHATTER as PAD_CHATTER, PHANTOM as PAD_PHANTOM, weapons_of } from '../lib/config'") // earth.ts has a settle of its own
    expect(sanitize).toContain('\n\tif(cfg.keys&&typeof cfg.keys==="object") cfg.keys=keys_settle(cfg.keys);')
    expect(sanitize).toContain('\n\tif(cfg.sticks&&typeof cfg.sticks==="object") cfg.sticks=sticks_succeed(cfg.sticks); }')
    expect(sanitize).toContain('\n\tdelete cfg.vantage;') // the weapon view's camera choice, retired with its key (#315)
  })
  it("counts a key only of a control's own name, never one an object inherits", () => {
    expect(settle({ constructor: 'Shift+Digit1' } as Record<string, string>)['option.cockpit']).toBeUndefined()
  })
  it('keeps the pairs the defaults share, and a layout with no collision as it was', () => {
    expect(settle({ launch: 'Enter' })).toEqual({ launch: 'Enter' })
    expect(settle({ pause: 'Space' })).toEqual({ pause: 'Space' })
    expect(settle({ gear: 'KeyH', hook: 'None' })).toEqual({ gear: 'KeyH', hook: 'None' })
    expect(settle({})).toEqual({})
  })
  // The weapon view's camera key (#315) retired with no successor: a layout
  // saved with it loads with no binding of it, and the key it held goes back
  // to a control rebind took it from.
  it("drops the weapon view's camera key, and gives back a default it had taken", () => {
    expect(settle({ 'option.weapon': 'KeyK' })).toEqual({})
    expect(settle({ 'option.weapon': 'None', 'view.chase': 'Shift+Digit6' })).toEqual({ 'view.chase': 'Shift+Digit6' })
    expect(settle({ 'option.weapon': 'KeyK', altitude: 'None' })).toEqual({}) // K is the altitude switch's again
    expect(settle({ 'option.weapon': 'KeyK', altitude: 'None', gear: 'KeyK' })).toEqual({ altitude: 'None', gear: 'KeyK' })
    expect(succeed({ pad: { axes: {}, buttons: { 'option.weapon': '4', fire: '0' } } }).pad.buttons).toEqual({ fire: '0' })
    expect(profileBindings({ air: 'joystick', axes: {}, buttons: { 'option.weapon': 5, fire: 0 } }, { axes: {}, buttons: {} })?.buttons).toEqual({ fire: '0' })
  })
  it('carries a stick button on the display repeater to the HUD view, which steps its overlay', () => {
    const stick = { axes: { pitch: '1' }, buttons: { repeater: '4', fire: '0' } }
    expect(succeed({ pad: stick }).pad.buttons).toEqual({ 'view.hud': '4', fire: '0' })
    expect(succeed({ pad: { ...stick, buttons: { repeater: '4', 'view.hud': '6' } } }).pad.buttons).toEqual({ 'view.hud': '6' })
    expect(succeed({ pad: { axes: {}, buttons: { fire: '0' } } }).pad).toEqual({ axes: {}, buttons: { fire: '0' } })
    expect(succeed({ pad: null } as unknown as Parameters<typeof succeed>[0]).pad).toBeNull()
    const imported = profileBindings({ air: 'joystick', axes: {}, buttons: { repeater: 5 } }, { axes: {}, buttons: {} })
    expect(imported?.buttons).toEqual({ 'view.hud': '5' }) // a profile exported before the repeater went
  })
})

describe('rebind', () => {
  it('names exactly the pairs the defaults share', () => {
    const byChord = new Map<string, string[]>()
    for (const [action, chord] of Object.entries(KEY_DEFAULTS))
      if (chord !== 'None')
        byChord.set(chord, [...(byChord.get(chord) ?? []), action])
    const shared = [...byChord.values()]
      .filter((actions) => actions.length > 1)
      .map((actions) => actions.sort().join('/'))
      .sort()
    expect(SHARED.map((pair) => [...pair].sort().join('/')).sort()).toEqual(
      shared
    )
  })

  it("leaves a control's partner on the chord they share", () => {
    const away = rebind({}, 'acquire', 'KeyQ').keys
    const back = rebind(away, 'acquire', 'Enter')
    expect(back.keys.launch ?? KEY_DEFAULTS.launch).toBe('Enter')
    expect(back.keys.acquire ?? KEY_DEFAULTS.acquire).toBe('Enter')
    expect(back.taken).toEqual([])

    const fire = rebind(rebind({}, 'fire', 'KeyK').keys, 'fire', 'Space')
    expect(fire.keys.pause ?? KEY_DEFAULTS.pause).toBe('Space')
    expect(fire.taken).not.toContain('pause')
  })

  it('takes the chord from any other control, and says so', () => {
    const moved = rebind({}, 'gear', 'KeyH')
    expect(moved.keys.gear).toBe('KeyH')
    expect(moved.keys.hook).toBe('None')
    expect(moved.taken).toEqual(['hook'])
  })

  it('takes the radio from the key that types its character, and from no other', () => {
    const uk = rebind({}, 'chat', 'IntlBackslash', '\\') // the key left of Z on a UK board types \
    expect([uk.keys.radio, uk.taken]).toEqual(['None', ['radio']])
    expect(rebind({}, 'chat', 'Backslash', '#').taken).toEqual([]) // the # in the Backslash place leaves it
    expect(rebind({}, 'chat', 'Shift+IntlBackslash', '|').taken).toEqual([])
    expect(rebind({}, 'chat', 'Minus').taken).toEqual(['range.up']) // an AltGr chord the tab passes no character for
    expect(rebind({}, 'chat', 'NumpadEnter', 'Enter').taken).toEqual([]) // a key's name is no character binding: acquire keeps Enter
  })

  it('names every control it unbinds, both of a pair included', () => {
    const moved = rebind({}, 'hook', 'Space')
    expect(moved.keys.fire).toBe('None')
    expect(moved.keys.pause).toBe('None')
    expect([...moved.taken].sort()).toEqual(['fire', 'pause'])
  })

  it('is what the Keys tab does with a captured chord, naming all it took', () => {
    const settings = readFileSync(
      fileURLToPath(
        new URL('../components/SettingsDialog.tsx', import.meta.url)
      ),
      'utf8'
    )
    expect(settings).toMatch(/= rebind\(overrides, arming, chord, typed\)/)
    expect(settings).toMatch(/const typed =\n(?:\s+\/\/[^\n]*\n)?\s+e\.altKey \|\| e\.ctrlKey \|\| e\.metaKey \|\| e\.getModifierState\('AltGraph'\) \? undefined : e\.key\n/) // past the lint note on the modifier's name
    expect(settings).toMatch(/const told = next\.taken\.filter\(/) // all it took that the tab offers (keys.test.ts)
    expect(settings).toMatch(/\{ from: told, chord \}/)
    expect(settings).toMatch(/formatList\(named\.map\(/)
  })

  it('clears an override that puts a control back on its default', () => {
    expect(rebind({ gear: 'KeyQ' }, 'gear', 'KeyG').keys).not.toHaveProperty(
      'gear'
    )
  })
})

// Each start remembers the loadout it was last armed with (#293): a change of
// start puts that start's in hand and keeps the one in hand for the start it
// was armed for; a start never armed takes its preset.
describe('the loadout each start keeps', () => {
  it('starts a new player in free flight on the gun-only preset, with the dogfight on Fox 2 and BVR on Fox 3 to come', () => {
    expect([DEFAULT_CONFIG.task, DEFAULT_CONFIG.armed, matches(DEFAULT_CONFIG.stores), DEFAULT_CONFIG.fuel]).toEqual(['free', 'free', 'gun', FUEL.gun])
    expect(FRESH).toEqual({ free: 'gun', guns: 'gun', merge: 'fox2', bvr: 'fox3' })
  })
  it('names the start single player and a match arm for', () => {
    expect([start_of({ task: 'free', duel: 'bvr' }), start_of({ task: 'joust', duel: 'guns' }), start_of({ task: 'joust', duel: 'merge' }), start_of({ task: 'joust', duel: 'bvr' })]).toEqual(['free', 'guns', 'merge', 'bvr'])
    // a match's engagement is read back from what its creator's choice set (#359), whatever its type
    for (const mode of ['furball', 'joust', 'teams']) for (const duel of ['guns', 'merge', 'bvr'] as const) expect(fight_of({ mode, parameters: engaged(mode, duel) }), `${mode} ${duel}`).toBe(duel)
    expect(engaged('joust', 'bvr')).toEqual({ weapons: 'open', missiles: true, start: 'bvr' })
    expect(engaged('teams', 'merge')).toEqual({ weapons: 'fox2', missiles: true, spaced: false })
    expect(engaged('furball', 'guns')).toEqual({ weapons: 'guns', missiles: false })
    // one made before them: every weapon from a merge is the missile dogfight, and no rule is guns alone, as the server has it
    expect([fight_of({ mode: 'joust', parameters: { weapons: 'open' } }), fight_of({ mode: 'teams', parameters: { missiles: true } }), fight_of({ mode: 'furball', parameters: {} })]).toEqual(['merge', 'merge', 'guns'])
  })
  it('sets a joust\u2019s weapons by its engagement, and free flight\u2019s by none (#358)', () => {
    for (const [duel, weapons] of [['guns', 'guns'], ['merge', 'fox2'], ['bvr', 'open']] as const) {
      expect(weapons_of({ task: 'joust', duel }), duel).toBe(weapons)
      expect(weapons_of({ task: 'free', duel }), duel).toBe('open')
      expect(matches(granted(PRESETS[FRESH[start_of({ task: 'joust', duel })]], weapons, true)), duel).toBe(FRESH[start_of({ task: 'joust', duel })]) // each starts on a loadout it flies whole
    }
    expect(weapons_of({ task: 'joust', duel: 'wvr' as MissionConfig['duel'] })).toBe('fox2') // one it does not know is the dogfight, as start_of reads it
  })
  it('puts a start\u2019s own loadout in hand and keeps the one it held, the presets for starts never armed', () => {
    const mine = { 1: { fixture: 'rail', stores: ['9m'] } } as MissionConfig['stores']
    const free = { ...DEFAULT_CONFIG, stores: mine, fuel: 4000, chaff: 7 }
    const dogfight = arm(free, 'merge')
    expect([dogfight.armed, matches(dogfight.stores), dogfight.fuel, dogfight.chaff]).toEqual(['merge', 'fox2', FUEL.fox2, null])
    expect(dogfight.loadouts.free).toEqual({ stores: mine, fuel: 4000, chaff: 7 })
    const bvr = arm({ ...dogfight, fuel: 5000 }, 'bvr')
    expect([matches(bvr.stores), bvr.fuel]).toEqual(['fox3', FUEL.fox3])
    expect(bvr.loadouts.merge?.fuel).toBe(5000) // the dogfight keeps what was set while it was in hand
    const back = arm(bvr, 'free')
    expect([back.stores, back.fuel, back.chaff]).toEqual([mine, 4000, 7])
    expect(back.stores).not.toBe(bvr.loadouts.free?.stores) // a copy: an edit in hand leaves the kept one alone
    expect(arm(back, 'free')).toBe(back) // armed for it already: nothing to do
    expect(PRESETS.fox3).toEqual(structuredClone(PRESETS.fox3)) // the presets themselves untouched
  })
  it('arms a save from before #293 for its own task, keeping its loadout in hand', () => {
    const legacy = { ...DEFAULT_CONFIG, task: 'joust' as const, duel: 'bvr' as const, stores: structuredClone(PRESETS.fox2), fuel: 7000, armed: undefined }
    const same = arm(legacy, 'bvr')
    expect([same.armed, matches(same.stores), same.fuel]).toEqual(['bvr', 'fox2', 7000])
    const free = arm(legacy, 'free')
    expect(free.loadouts.bvr).toEqual({ stores: PRESETS.fox2, fuel: 7000, chaff: null })
  })
  // A change of start puts its loadout in hand, once config/load has answered:
  // an arm before it is an edit the load lays over the saved kept loadouts.
  it('arms an editor’s start only once the config has loaded, and only when another start is in hand', () => {
    const free = { ...DEFAULT_CONFIG, fuel: 4000 }
    expect(rearm(free, false, 'merge')).toBeNull() // the cache or the defaults: nothing is written
    const dogfight = rearm(free, true, 'merge')
    expect(dogfight).toEqual(arm(free, 'merge'))
    expect([dogfight?.armed, dogfight?.loadouts.free?.fuel]).toEqual(['merge', 4000])
    expect(rearm(dogfight!, true, 'merge')).toBeNull() // in hand already: no edit, so the editor's effect settles
    expect(rearm(free, true, 'free')).toBeNull()
    const legacy = { ...DEFAULT_CONFIG, task: 'joust' as const, duel: 'bvr' as const, armed: undefined }
    expect(rearm(legacy, false, 'bvr')).toBeNull()
    expect(rearm(legacy, true, 'bvr')).toEqual({ ...legacy, armed: 'bvr' }) // a save from before #293 is marked for its own task once
  })
})

// The recordings question (sharing) is asked beside each Fly until the player
// has answered it: flying with it shown answers it as shown.
describe('the recordings question', () => {
  it('is answered as allowed by flying, and an answer already given stands', () => {
    const unasked = { ...DEFAULT_CONFIG, sharing: undefined }
    expect(answered(unasked)).toEqual({ ...unasked, sharing: true })
    expect(unasked.sharing).toBeUndefined() // a new config, not an edit in place
    const refused = { ...DEFAULT_CONFIG, sharing: false }
    expect(answered(refused)).toBe(refused) // flying never turns a no into a yes
    const allowed = { ...DEFAULT_CONFIG, sharing: true }
    expect(answered(allowed)).toBe(allowed)
    expect(answered(DEFAULT_CONFIG).sharing).toBe(true) // a new player's config holds no answer
  })
})
