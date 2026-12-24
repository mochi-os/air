// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import hornet from '../assets/fa18c-cockpit.json'
import { controls, type Handles, LAMPS, lit, ORDERS, pressed, SAME, type Told } from './j35cockpit'
import type { Wire } from './station'

interface Joint { positions?: number; keys: number[][]; motion: string }
interface Legend { text: string; at: number[]; joint: string }
interface Built { joints: Record<string, Joint>; cockpit: { legends: Legend[]; lamps: Record<string, unknown> } }
const files = import.meta.glob<Built>('../assets/j35-cockpit-new.json', { import: 'default', eager: true })
const built = Object.values(files)[0] // kept out of git, so a clone has none
const theirs = hornet.joints as unknown as Record<string, Joint>

// a switch the game holds at a position
function held(at: number): { wire: Wire; at: () => number } {
  let now = at
  return { wire: { read: () => now, set: (value) => { now = value } }, at: () => now }
}

describe('the controls', () => {
  it('turn a switch lettered the other way up', () => {
    const battery = held(1), arm = held(1)
    const mine = controls({ wires: { battery: battery.wire, master_arm: arm.wire } })
    expect([mine.battery.read?.(), mine.master_arm.read?.()]).toEqual([1, 0]) // off, safe
    mine.battery.set?.(2)
    mine.master_arm.set?.(1)
    expect([battery.at(), arm.at()]).toEqual([0, 0]) // on, armed
  })

  it('leave out what the game has not', () => {
    expect(controls({ wires: {} })).toEqual({})
  })

  it('name each control once', () => {
    const names = [...SAME, ...Object.keys(ORDERS)]
    expect(new Set(names).size).toBe(names.length)
  })

  it('work every one of the F/A-18C’s positions that they name', () => {
    for (const [name, order] of Object.entries(ORDERS)) {
      const count = theirs[name].positions ?? 0
      expect(order.every((at) => at >= 0 && at < count), name).toBe(true)
    }
  })

  it.skipIf(!built)('match the cockpit as it is built', () => {
    for (const name of [...SAME, 'lights_test', 'standby_attitude_cage', 'throttle_dispense', 'upfront_direction']) expect(built.joints[name], name).toBeDefined()
    for (const [name, order] of Object.entries(ORDERS)) expect(built.joints[name]?.positions, name).toBe(order.length)
    // one held to be the same has as many positions, a knob that stops sooner excepted
    for (const name of SAME) {
      const mine = built.joints[name].positions
      if (mine && !name.startsWith('sensor_')) expect(theirs[name].positions, name).toBe(mine)
    }
  })
})

describe('a button for a switch', () => {
  it('goes round its positions and shows in while it is away from rest', () => {
    const finder = held(1)
    const button = pressed(finder.wire, 1, [1, 0, 2])
    const seen: number[][] = []
    for (let k = 0; k < 3; k++) {
      button.press?.()
      seen.push([finder.at(), button.read?.() ?? -1])
    }
    expect(seen).toEqual([[0, 1], [2, 1], [1, 0]])
  })

  it('that only shows what the keys do has no press', () => {
    expect(pressed({ read: () => 2 }, 1, [1]).press).toBeUndefined()
    expect(pressed({ read: () => 2 }, 1, [1]).read?.()).toBe(1)
  })
})

describe('the lamps', () => {
  const told = (change: Partial<Told> = {}, hook = 0): Told => ({
    time: 0, lights: { instrument: 0, console: 0, warning: 1, night: false, test: false }, power: { battery: true, main: true }, caution: false, cautions: [],
    mode: 'navigation', gear: 0, grounded: false, alarm: '', auxiliary: 0, drive: (name) => (name === 'hook' ? hook : 0), ...change,
  })
  const up: Handles = { gear: false, hook: false, secured: false, receiver: false }

  it('are dark in clean flight, and without power', () => {
    expect(lit(told(), up)).toEqual([])
    expect(lit(told({ power: { battery: false, main: false }, caution: true }), up)).toEqual([])
  })

  it('warn while the gear travels, and show each leg that is down', () => {
    const lowered = { ...up, gear: true }
    expect(lit(told({ gear: 0.5 }), lowered)).toEqual(['gear_warning'])
    expect(lit(told({ gear: 1 }), lowered)).toEqual(['gear_left', 'gear_nose', 'gear_right'])
    expect(lit(told({ gear: 0.5 }), up)).toEqual(['gear_warning'])
    const folded = told({ gear: 1, cautions: [{ name: 'gear_left', level: 'warning' }] })
    expect(lit(folded, lowered)).toEqual(['gear_nose', 'gear_right', 'gear_warning'])
  })

  it('flash the gear’s where the wheels are forgotten', () => {
    expect([0.1, 0.9].map((time) => lit(told({ alarm: 'gear', time }), up))).toEqual([['gear_warning'], []])
  })

  it('show the hook until it stands where its handle does, and on the deck', () => {
    const lowered = { ...up, hook: true }
    expect(lit(told({}, 0.4), lowered)).toEqual(['hook_light'])
    expect(lit(told({}, 1), lowered)).toEqual([])
    expect(lit(told({ grounded: true }, 1), lowered)).toEqual(['hook_light'])
  })

  it('light a fire’s own side, the bottle once a button is in, and the mode in use', () => {
    const burning = told({ caution: true, mode: 'gun', cautions: [{ name: 'engine_fire_right', level: 'warning' }] })
    expect(lit(burning, { ...up, secured: true })).toEqual(['extinguisher', 'fire_right', 'master_caution', 'mode_air'])
    expect(lit(told({ mode: 'ground' }), { ...up, receiver: true })).toEqual(['mode_ground', 'threat_power'])
  })

  it('show the auxiliary power unit once it is up to speed', () => {
    expect([0.9, 1].map((auxiliary) => lit(told({ auxiliary }), up))).toEqual([[], ['auxiliary_ready']])
  })

  it('all light on the test', () => {
    const lights = { instrument: 0, console: 0, warning: 1, night: false, test: true }
    expect(lit(told({ lights }), up)).toEqual([...LAMPS])
  })

  it.skipIf(!built)('are the ones the cockpit is built with', () => {
    expect(Object.keys(built.cockpit.lamps).sort()).toEqual([...LAMPS].sort())
  })
})
