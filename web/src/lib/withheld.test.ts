// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What a release leaves out: that the list names every ground-attack and
// anti-ship weapon the game has and nothing else, that a build puts their models
// in the folder the release's zip excludes, and that a copy without them says so.
import { randomBytes } from 'crypto'
import { mkdtempSync, rmSync, writeFileSync } from 'fs'
import { tmpdir } from 'os'
import path from 'path'
import { build, type Rollup } from 'vite'
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { apart } from '../../apart'
import { sizes } from '../../sizes'
import { CATALOGUE } from '../game/aircraft'
import file from '../game/airframes.json'
import { built, KINDS } from '../game/hang'
import { ORDNANCE } from '../game/stores'
import { held, hold, present } from './held'
import { FOLDER, STORES, withheld } from './withheld'

const airframes = file as unknown as { stores: Record<string, string>; aircraft: Record<string, { stores: { stations: { fixtures: { name: string; ground?: boolean }[] }[] } }> }

describe('the list', () => {
  it("has every store the server grants only for air-to-ground, what each holds, and what only they hang from", () => {
    const ground = Object.keys(airframes.stores).filter((id) => airframes.stores[id] === 'ground')
    expect(ground.length).toBeGreaterThan(30)
    const held = Object.values(ORDNANCE).flatMap((store) => store.holds?.store ?? [])
    expect(held).toContain('hydra70')
    const fixtures = Object.values(airframes.aircraft).flatMap((a) => a.stores.stations.flatMap((s) => s.fixtures))
    const racks = [...new Set(fixtures.filter((f) => f.ground && f.name in KINDS && f.name !== 'litening').map((f) => f.name))] // the targeting pod stays
    expect(racks).toContain('bru33')
    expect([...ground, ...Object.keys(ORDNANCE), ...held, ...racks].filter((id) => !withheld(KINDS[id] ?? id))).toEqual([])
  })

  it('leaves in every other model a jet hangs or a ship fires, and names nothing the game has not', () => {
    const kept = ['aim9m', 'aim9x', 'aim120c', 'pl10', 'pl15', 'pl15e', 'r77m', 'r74m2', 'mica-infrared', 'mica-radar', 'meteor', 'asraam', 'rim162', 'rim116', 'sm2', 'sm6', 'hhq9', 'hq10']
    const carried = ['litening-left', 'litening-right', 'litening-pylon', 'tank600', 'lau105', 'alq184']
    const own = ['scalp', 'litening-british'] // drawn by their jet's own table, not by their name in a loadout
    expect([...kept, ...carried].filter(withheld)).toEqual([])
    expect([...Object.keys(built), ...Object.values(KINDS)].filter((kind) => !withheld(kind) && !kept.includes(kind) && !carried.includes(kind))).toEqual([])
    expect(STORES.filter((name) => !Object.values(KINDS).includes(name as never) && !own.includes(name))).toEqual([])
  })

  it('has no aircraft', () => {
    expect(CATALOGUE.map((a) => a.kind).filter(withheld)).toEqual([])
  })

  it('knows a model of one by its file, and not one whose name only starts the same', () => {
    for (const name of ['mk82.glb', 'agm84d-far.glb', 'gbu10_plain-far.glb', 'gbu54_plain-new.glb', 'lau131-apkws-far.glb', 'gbu12-1.glb', 'litening-british.glb', 'litening-british-far.glb', 'litening-british-1.glb']) expect(withheld(name), name).toBe(true)
    for (const name of ['lau105.glb', 'mk8.glb', 'rounds-far.glb', 'fa18c.glb', 'aim9m.glb', 'kc30a-parked.glb', 'sr22.glb', 'sr22t-far.glb', 'h125-parked.glb', 'litening-left.glb', 'litening-right-far.glb', 'litening-1.glb']) expect(withheld(name), name).toBe(false)
  })
})

describe('a build', () => {
  let folder: string
  let assets: string[]
  let code: string
  beforeAll(async () => {
    folder = mkdtempSync(path.join(tmpdir(), 'air-apart-'))
    const models = { 'agm84d': 3000, 'gbu12-far': 100, 'fa18c': 3000, 'aim9m': 100 }
    for (const [name, length] of Object.entries(models)) writeFileSync(path.join(folder, `${name}.glb`), randomBytes(length))
    writeFileSync(path.join(folder, 'agm84d.mp3'), randomBytes(100))
    writeFileSync(
      path.join(folder, 'main.js'),
      [...Object.keys(models).flatMap((name) => ['url', 'parts'].map((query) => `${name}.glb?${query}`)), 'agm84d.mp3?url&no-inline'].map((name, i) => `import file_${i} from './${name}'\nconsole.log(file_${i})`).join('\n')
    )
    const { output } = (await build({
      root: folder,
      base: './', // as the app's
      configFile: false,
      logLevel: 'silent',
      plugins: [sizes(1500), apart()],
      build: { write: false, minify: false, assetsInlineLimit: 0, rollupOptions: { input: path.join(folder, 'main.js') } },
    })) as Rollup.RollupOutput
    assets = output.filter((file) => file.type === 'asset').map((file) => file.fileName)
    code = output.filter((file) => file.type === 'chunk').map((file) => file.code).join('\n')
  }, 60_000)
  afterAll(() => rmSync(folder, { recursive: true, force: true }))

  it('puts their models in a folder of their own, the parts of a large one too, and nothing else', () => {
    const names = (list: string[]) => list.map((name) => name.replace(/-[\w-]{8}(\.\w+)$/, '$1')).sort()
    const apart = assets.filter((name) => name.startsWith(`assets/${FOLDER}/`))
    expect(names(apart)).toEqual([`assets/${FOLDER}/agm84d-1.glb`, `assets/${FOLDER}/agm84d-2.glb`, `assets/${FOLDER}/gbu12-far.glb`])
    expect(names(assets.filter((name) => !apart.includes(name)))).toEqual(['assets/agm84d.mp3', 'assets/aim9m.glb', 'assets/fa18c-1.glb', 'assets/fa18c-2.glb'])
  })

  it('gives each the address it is at, which says that it is apart', () => {
    const shipped = assets.filter((name) => name.endsWith('.glb'))
    for (const name of shipped) expect(code, name).toContain(name.replace('assets/', ''))
    vi.stubEnv('DEV', false)
    hold(false)
    expect(shipped.filter((name) => present(`https://example.org/air/${name}`)).length).toBe(3)
    vi.unstubAllEnvs()
    hold(false)
  })
})

describe('a copy', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    hold(false) // the tests' own answer: the source has them all
  })

  it('has them where the server says so, and always where it runs from the source', () => {
    expect([held(), present('/air/assets/withheld/mk82.glb')]).toEqual([true, true])
    vi.stubEnv('DEV', false)
    for (const answer of [false, true, false]) {
      hold(answer)
      expect([held(), present('/air/assets/withheld/mk82.glb'), present('/air/assets/fa18c.glb')]).toEqual([answer, answer, true])
    }
  })
})
