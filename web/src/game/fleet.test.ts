// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import list from '../assets/fleet.json'
import sheets from './airframes.json'
import { deck, decks, home, place, sailing, SHIPS, side, team } from './fleet'
import { kit, takes } from './kit'

const served = fileURLToPath(new URL('../../../../../world/games/air/ships/fleet.json', import.meta.url))

describe('the ships at sea', () => {
  const keys = (layout: 'free' | 'match', developer: boolean) => sailing(layout, developer).map((v) => v.key)

  it('are numbered group by group in the order of the layout, as the core numbers them', () => {
    const all = ['ford', 'stevens', 'lucas', 'denton', 'wales', 'defender', 'fujian', 'zhuhai', 'anqing', 'dongguan'] // the core's: world's ships/fleet_test.go
    expect(keys('free', true)).toEqual(all)
    expect(keys('match', true)).toEqual(all)
  })

  it('leave out one still for developers, whatever the layout, and always include a carrier', () => {
    const open = SHIPS.filter((v) => !v.developer).map((v) => v.key)
    for (const layout of ['free', 'match'] as const) expect(keys(layout, false).sort()).toEqual([...open].sort())
    expect(sailing('free', false).some((v) => !v.carrier)).toBe(true)
  })

  it('never have a destroyer sail without the carrier she belongs to', () => {
    for (const developer of [false, true])
      for (const layout of ['free', 'match'] as const) {
        const at = keys(layout, developer)
        for (const v of sailing(layout, developer)) if (v.carrier) expect(at, v.key).toContain(v.carrier)
      }
  })

  it('lie where the core lays them as a layout begins', () => {
    // world's ships/station_test.go, from claude/plans/air-defences.md
    const ruled = { ford: [-24880, -5510], stevens: [-28627, -10191], lucas: [-27643, -20882], denton: [-14622, -9956], wales: [-12024, -20830], defender: [-17287, -23714], fujian: [-56750, -45310], zhuhai: [-54698, -39672], anqing: [-50847, -44266], dongguan: [-47559, -37598] }
    for (const [key, [x, z]] of Object.entries(ruled)) expect(Math.hypot(place('free', key).x - x, place('free', key).z - z), key).toBeLessThan(20)
    expect(place('match', 'ford')).toEqual({ x: 23840, z: 35610 })
  })

  it.runIf(existsSync(served))('are the list the flight core and the match server read', () => {
    expect(list).toEqual(JSON.parse(readFileSync(served, 'utf8')))
  })
})

describe('the carrier an aircraft flies from', () => {
  it("is its own navy's where she sails, or else the first of its side, or else the first of any", () => {
    const all = sailing('free', true)
    const own = Object.fromEntries(['fa18c', 'f35c', 'f35b', 'j15t', 'j35'].map((aircraft) => [aircraft, home(aircraft, all).key]))
    expect(own).toEqual({ fa18c: 'ford', f35c: 'ford', f35b: 'wales', j15t: 'fujian', j35: 'fujian' })
    expect(['sr22', 'rafale', 'j20', 'su57'].map((aircraft) => home(aircraft, all).key)).toEqual(['ford', 'ford', 'fujian', 'fujian'])
    const without = all.filter((v) => v.key !== 'fujian')
    expect(['j15t', 'su57'].map((aircraft) => home(aircraft, without).key)).toEqual(['ford', 'ford'])
    expect(home('j15t', all.filter((v) => v.key !== 'ford')).key).toBe('fujian')
    expect(home('fa18c', all.filter((v) => v.key !== 'ford')).key).toBe('wales') // never a destroyer
  })

  it('is the first of those it can start on, and the one the pilot chose of them', () => {
    const all = sailing('free', true), keys = (aircraft: string, ships = all) => decks(aircraft, ships).map((v) => v.key)
    expect(Object.fromEntries(['fa18c', 'f35c', 'f35b', 'j15t'].map((aircraft) => [aircraft, keys(aircraft)]))).toEqual({ fa18c: ['ford'], f35c: ['ford'], f35b: ['wales', 'ford'], j15t: ['fujian'] })
    expect(['ford', 'wales', 'fujian', undefined].map((chosen) => deck('f35b', all, chosen).key)).toEqual(['ford', 'wales', 'wales', 'wales'])
    expect(deck('fa18c', all, 'wales').key).toBe('ford') // she has no catapult for it
    expect(keys('f35b', all.filter((v) => v.key !== 'wales'))).toEqual(['ford']) // once, where she is its own for want of the other
    expect(deck('f35b', all.filter((v) => v.key !== 'ford'), 'ford').key).toBe('wales') // nor on one that does not sail
  })

  it('has a run on the deck of each carrier it is a guest of', () => {
    for (const v of SHIPS) for (const aircraft of v.guests ?? []) {
      const { carrier, hook } = sheets.aircraft[aircraft as keyof typeof sheets.aircraft] as { carrier?: boolean; hook?: boolean }
      expect([carrier, hook, v.runs?.length], `${aircraft} on ${v.key}`).toEqual([true, false, 1])
      expect(v.aircraft).not.toContain(aircraft)
    }
    expect(SHIPS.flatMap((v) => v.guests ?? [])).toEqual(['f35b'])
  })

  it('names only aircraft the game has, each on one carrier of its own side', () => {
    const named = SHIPS.flatMap((v) => (v.aircraft ?? []).map((aircraft) => [aircraft, v.side]))
    expect(new Set(named.map(([aircraft]) => aircraft)).size).toBe(named.length)
    for (const [aircraft, of] of named) {
      expect(Object.keys(sheets.aircraft), aircraft).toContain(aircraft)
      expect(side(aircraft), aircraft).toBe(of)
    }
  })

  it("puts each side's ships in the team whose wall stands before them", () => {
    expect([team('west'), team('east')]).toEqual(['red', 'blue'])
    expect([side('fa18c'), side('su57')]).toEqual(['west', 'east'])
  })
})

describe('a ship as the engine draws and flies her', () => {
  const built = SHIPS.map((v) => ({ entry: v, ship: kit(v.key) })).filter((v) => v.ship)

  it('has the Ford in every build, and answers null for a ship this one has no model of', () => {
    expect(kit('ford')).toMatchObject({ key: 'ford', name: 'USS Gerald R. Ford', short: 'Ford', side: 'west', carrier: '', length: 332.6, tacan: { channel: 74, band: 'X' }, icls: 11 })
    expect(kit('titanic')).toBeNull()
    expect(kit('ford')).toBe(kit('ford')) // read once: the engine tells ships apart by it
  })

  it('carries what the list says of her, and the catapults and takeoff runs the menu is told', () => {
    for (const { entry, ship } of built) {
      expect(ship, entry.key).toMatchObject({ key: entry.key, name: entry.name, short: entry.short, side: entry.side, carrier: entry.carrier ?? '' })
      expect(ship!.catapults.length, entry.key).toBe(entry.catapults ?? 0)
      expect((ship!.takeoff?.starts ?? []).map((s) => Math.round(s.lip / 0.3048)), entry.key).toEqual(entry.runs ?? [])
      expect(ship!.length, entry.key).toBeGreaterThan(100)
      expect(ship!.beam, entry.key).toBeGreaterThan(15)
      expect(ship!.ungraded, entry.key).toBe(['wales', 'fujian'].includes(entry.key)) // the user's ruling: no landing on either is graded
    }
  })

  it('gives each carrier radio aids of her own, on channels no other uses, and a destroyer none', () => {
    const carriers = built.filter((v) => !v.entry.carrier)
    for (const { entry, ship } of built) expect(!!ship!.tacan, entry.key).toBe(!entry.carrier)
    const own = (read: (v: (typeof carriers)[number]) => unknown) => carriers.map(read).filter((v) => v !== undefined)
    for (const list of [own((v) => v.ship!.tacan!.channel), own((v) => v.ship!.icls), own((v) => v.ship!.ident), carriers.flatMap((v) => v.ship!.channels!)])
      expect(new Set(list).size).toBe(list.length)
  })

  it('takes a jet with a hook on wires, and one that lands without on a deck with a takeoff run', () => {
    const wires = { landing: { wires: [{}] } } as unknown as Parameters<typeof takes>[0]
    const run = { takeoff: {} } as unknown as Parameters<typeof takes>[0]
    expect([takes(wires, true), takes(wires, false), takes(run, true), takes(run, false), takes({} as Parameters<typeof takes>[0], true)]).toEqual([true, false, false, true, false])
    expect(takes(kit('ford')!, true)).toBe(true)
  })
})
