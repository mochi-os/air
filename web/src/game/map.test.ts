// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { FILES, MAP, PICTURES } from './map'

const at = (path: string) => fileURLToPath(new URL(`../../public/${path}`, import.meta.url))

describe("the map's files, which the menu fetches ahead by name", () => {
  it('are all there are, and all the engine reads', () => {
    expect([...FILES].sort()).toEqual(readdirSync(at(MAP)).filter((name) => /\.(json|bin|ktx2|png|jpg)$/.test(name)).sort())
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const map = JSON.parse(readFileSync(at(MAP + 'map.json'), 'utf8')), land = JSON.parse(readFileSync(at(MAP + 'land.json'), 'utf8'))
    const body = engine.slice(engine.indexOf('async function generate_world(){'), engine.indexOf('home_adopt(()=>build_land('))
    const read = [...body.matchAll(/(?:read|picture|file)\("([^"]+)"/g)].map((m) => m[1])
    const named = [...map.airfields.map((code: string) => `${code}.json`), ...land.tiles.flatMap((tile: { ground: string; cover: string }) => [tile.ground, tile.cover])]
    expect([...new Set([...read, ...named])].sort()).toEqual([...FILES].sort())
  })

  it('and the pictures of fire and smoke are there', () => {
    expect(PICTURES).toHaveLength(2)
    for (const path of PICTURES) expect(existsSync(at(path)), path).toBe(true)
  })
})
