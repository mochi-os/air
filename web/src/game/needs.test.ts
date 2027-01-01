// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { develop } from '../lib/developer'
import { FILES, PICTURES, address } from './map'
import { needs, type Setting } from './needs'
import { PRESETS, normalize } from './stores'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback, isInShell: () => false, initShellBridge: async () => ({}), shellGet: async () => null }))

// The page the menu is, which the map's and the fire's files are beside.
vi.hoisted(() => vi.stubGlobal('window', { location: { href: 'http://localhost/air/free' } }))

// A build with every ship, the tanker and some of the aircraft: a clone of the
// source has none.
vi.mock('./rows', () => {
  const row = (name: string, more = {}) => ({ exterior: { url: `${name}.glb` }, far: `${name}-far.glb`, cockpit: async () => ({ model: `${name}-cockpit.glb` }), ...more })
  return { ROWS: { j20: row('j20'), f16c52: row('f16c52', { drogue: { url: 'f16c52-drogue.glb' } }), j15t: row('j15t'), f35b: row('f35b'), sr22t: row('sr22t', { parachute: { url: 'sr22t-parachute.glb' }, cockpit: async () => null }) } }
})
vi.mock('./kit', async (original) => ({
  ...(await original<typeof import('./kit')>()),
  kit: (key: string) => ({ key, url: `${key}.glb`, far: `${key}-far.glb`, ...(key === 'wales' ? { takeoff: {} } : key === 'ford' || key === 'fujian' ? { landing: { wires: [1, 2, 3] } } : {}) }),
}))
vi.mock('./tanker', async (original) => ({ ...(await original<typeof import('./tanker')>()), built: { 'kc30a.glb': 'kc30a.glb', 'drogue.glb': 'drogue.glb', 'kc30a-far.glb': 'kc30a-far.glb' } }))
const stands = vi.hoisted(() => ({ list: [] as unknown[] }))
vi.mock('./flight', async (original) => ({ ...(await original<typeof import('./flight')>()), flight_parked: () => stands.list }))
vi.mock('./parked', () => ({
  Parked: class {
    constructor(private readonly all: { name: string; ship: string }[], private readonly ship: string) {}
    get names() {
      return [...new Set(this.all.filter((s) => s.ship === this.ship).map((s) => s.name))]
    }
  },
  light: (name: string) => `${name}-parked.glb`,
}))

const setting = (aircraft: string, start: string, more: Partial<Setting> = {}): Setting => ({ aircraft, start, opponent: 'fa18c', task: 'free', duel: 'merge', ship: '', stores: normalize({}, aircraft), ...more }) as Setting
// A file of the source's own by its name: the address a test's run gives one is not a build's.
const named = async (of: Setting) => (await needs(of)).map(({ url }) => url.replace(/^.*\/assets\//, ''))
const SHIPS = ['ford', 'stevens', 'lucas', 'denton', 'wales', 'defender', 'fujian', 'zhuhai', 'anqing', 'dongguan']
const FAR = SHIPS.map((key) => `${key}-far.glb`)
const drawing = (url: string) => /\.(ktx2|png|jpg)$/.test(url)
const EVERY = ['flight.wasm', ...FILES.map(address).filter((url) => !drawing(url)), ...FILES.map(address).filter(drawing), ...PICTURES]

describe('what the menu fetches ahead of a flight', () => {
  beforeEach(() => {
    develop(true)
    stands.list = []
  })
  afterEach(() => develop(false))

  it('for a start in the air is his aircraft and its cockpit, what every flight runs on, everything far off, and his own ship last', async () => {
    expect(await named(setting('j20', 'air'))).toEqual(['j20.glb', 'j20-cockpit.glb', ...EVERY, ...FAR, 'kc30a-far.glb', 'j20-far.glb', 'rounds-far.glb']) // which lands on no ship
    expect(await named(setting('j15t', 'air'))).toEqual(['j15t.glb', 'j15t-cockpit.glb', ...EVERY, ...FAR, 'kc30a-far.glb', 'j15t-far.glb', 'rounds-far.glb', 'fujian.glb'])
    expect((await named(setting('f35b', 'air'))).slice(-1)[0]).toBe('wales.glb') // without a hook
    expect((await named(setting('fa18c', 'runway'))).slice(-1)[0]).toBe('ford.glb')
  })

  it('for a start aboard has that ship in full straight after the aircraft, his own or the one he chose, and once', async () => {
    const own = await named(setting('j15t', 'carrier'))
    expect(own.slice(0, 3)).toEqual(['j15t.glb', 'j15t-cockpit.glb', 'fujian.glb'])
    expect(own.filter((url) => SHIPS.some((key) => url === `${key}.glb`))).toEqual(['fujian.glb'])
    const guest = await named(setting('f35b', 'case1', { ship: 'ford' }))
    expect(guest).toContain('ford.glb')
    expect(guest).not.toContain('wales.glb')
    const air = await named(setting('f35b', 'air', { ship: 'ford' })) // the choice counts aboard alone
    expect(air).toContain('wales.glb')
    expect(air).not.toContain('ford.glb')
    expect((await needs(setting('j15t', 'carrier'))).filter(({ ship }) => ship).map(({ url }) => url)).toEqual(['fujian.glb'])
  })

  it('for a start behind the tanker has her in full, and her far model alone otherwise; none for a player without her', async () => {
    const behind = await named(setting('fa18c', 'tanker'))
    expect(behind.slice(behind.indexOf('fa18c-cockpit.glb') + 1, behind.indexOf('flight.wasm'))).toEqual(['kc30a.glb', 'drogue.glb', 'kc30a-far.glb'])
    expect(await named(setting('fa18c', 'closing'))).toEqual(behind)
    for (const start of ['air', 'distant']) {
      const far = await named(setting('fa18c', start))
      expect([far.includes('kc30a.glb'), far.includes('kc30a-far.glb')], start).toEqual([false, true])
    }
    develop(false)
    expect((await named(setting('fa18c', 'air'))).some((url) => url.includes('kc30a'))).toBe(false)
    expect(await named(setting('j20', 'tanker', { task: 'joust' }))).not.toContain('kc30a-far.glb')
  })

  it('has the rounds the loadout hangs, and no others', async () => {
    const rounds = async (stores: Setting['stores'], more: Partial<Setting> = {}) => (await named(setting('fa18c', 'air', { stores, ...more }))).filter((url) => url === 'aim9m.glb' || url === 'aim120c.glb')
    expect(await rounds(PRESETS.gun)).toEqual([])
    expect(await rounds(PRESETS.fox2)).toEqual(['aim9m.glb'])
    expect((await rounds(PRESETS.fox3)).sort()).toEqual(['aim120c.glb', 'aim9m.glb'].sort())
    expect(await rounds(PRESETS.fox3, { task: 'joust', duel: 'guns' })).toEqual([]) // what the fight allows, not what was last fitted
  })

  it('has the bandit where one flies, but not its cockpit, and each file once', async () => {
    const joust = await named(setting('j20', 'air', { task: 'joust', opponent: 'f16c52' }))
    expect(joust.slice(0, 4)).toEqual(['j20.glb', 'f16c52.glb', 'f16c52-drogue.glb', 'j20-cockpit.glb'])
    expect(joust).not.toContain('f16c52-cockpit.glb')
    expect((await named(setting('j20', 'air', { task: 'joust', opponent: 'sr22t' })))[1]).toBe('fa18c.glb') // which cannot fight: the standard one flies for it
    const twins = await named(setting('j20', 'air', { task: 'joust', opponent: 'j20' }))
    expect(twins.filter((url) => url === 'j20.glb')).toHaveLength(1)
    expect(await named(setting('j20', 'air', { opponent: 'f16c52' }))).not.toContain('f16c52.glb') // nobody flies against him
  })

  it('has no cockpit for an aircraft flown from its HUD, and the standard aircraft for one this build has no model of', async () => {
    const own = await named(setting('sr22t', 'runway'))
    expect(own.slice(0, 3)).toEqual(['sr22t.glb', 'sr22t-parachute.glb', 'flight.wasm'])
    for (const kind of ['fa18c', 'rafale']) {
      const list = await named(setting(kind, 'air'))
      expect([list[0], list.includes('fa18c-cockpit.glb'), list.includes('fa18c-far.glb')], kind).toEqual(['fa18c.glb', true, true])
    }
  })

  it('has the aircraft parked where he starts, once the flight core can say which', async () => {
    stands.list = [{ name: 'sr22', ship: '' }, { name: 'h125', ship: '' }, { name: 'j15t', ship: 'fujian' }]
    const parked = async (start: string) => (await named(setting('j15t', start))).filter((url) => url.endsWith('-parked.glb'))
    expect(await parked('runway')).toEqual(['sr22-parked.glb', 'h125-parked.glb'])
    expect(await parked('carrier')).toEqual(['j15t-parked.glb'])
    expect(await parked('air')).toEqual([])
  })

  it('leaves to the parser only what is a model or a picture, and says which', async () => {
    const list = await needs(setting('j15t', 'tanker'))
    for (const { url, raw, picture } of list.map((need) => ({ ...need, url: need.url.replace(/^.*\/assets\//, '') }))) expect([!!raw, !!picture], url).toEqual(drawing(url) ? [false, true] : [!/^(j15t|j15t-cockpit|kc30a|drogue|kc30a-far|fujian)\.glb$/.test(url), false])
  })

  it('names no aircraft but the standard one, and no ship', () => {
    const source = readFileSync(fileURLToPath(new URL('./needs.ts', import.meta.url)), 'utf8')
    expect([...source.matchAll(/assets\/([\w-]+)\./g)].map((m) => m[1]).sort()).toEqual(['aim120c', 'aim9m', 'fa18c', 'fa18c-cockpit', 'fa18c-far', 'flight', 'rounds-far'])
  })
})
