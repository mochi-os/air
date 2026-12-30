// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { jobs, muster } from './ahead'
import { airstream_shape } from './airstream'
import { haze, tables } from './atmosphere'
import { DEGREE, MIDWAY } from './earth'
import { JOBS, loop } from './jobs'
import { DAY, NIGHT } from './moon'
import { brown_shape, filled, laid, LENGTH, white_shape } from './noise'
import { shot, SHOTS } from './shots'
import { blowing, ROUGH, SIZES, TRADES } from './spectrum'
import { crackle_shape, engine, fan_shape, hiss_shape, roar_shape } from './turbofan'

const ships = vi.hoisted(() => ({ left: 0, asked: [] as unknown[][], drawn: 0 }))
vi.mock('./flight', () => ({ flight_ships_ahead: (...given: unknown[]) => (ships.asked.push(given), ships.left-- > 0) }))
vi.mock('./patterns', () => ({ rehearse: async () => void ships.drawn++ }))
vi.mock('./library', () => ({ later: (work: () => void) => work(), offscreen: () => null }))
vi.mock('../lib/developer', () => ({ developing: () => false }))

const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const named = (list: ReturnType<typeof jobs>, name: string) => list.filter((job) => job.name === name).map((job) => job.given)

// The menu asks the worker for what the flight will ask for, by the same name
// and with the same givens: one that differs is worked out twice, and waited for.
describe('what the menu has worked out ahead', () => {
  const day = jobs({ aircraft: 'fa18c', effects_quality: 2, tod: 'day' })

  it('is the air over Midway at the flight’s hour, and the day’s, which the engine starts with', () => {
    const over = (time: Date) => haze(MIDWAY.latitude * DEGREE, MIDWAY.longitude * DEGREE, time)
    expect(named(day, 'air')).toEqual([[over(DAY.time)]])
    expect(named(jobs({ aircraft: 'fa18c', effects_quality: 2, tod: 'night' }), 'air')).toEqual([[over(DAY.time)], [over(NIGHT.time)]])
    expect(source).toMatch(/let air_aerosol=aerosol_haze\(theatre\.frame\.latitude,theatre\.frame\.longitude,MOON_DAY\.time\);/)
    expect(JOBS.air).toBe(tables)
  })

  it('is the sea the trades raise, at the size the setting pays for, and its detail', () => {
    for (const quality of [0, 1, 2, 3] as const) expect(named(jobs({ aircraft: 'fa18c', effects_quality: quality, tod: 'day' }), 'waves')).toEqual([[blowing(TRADES), 1, SIZES[quality]]])
    expect(named(day, 'rough')).toEqual([[blowing(TRADES)]])
    expect(named(day, 'detail')).toEqual([[]])
    expect((JOBS.rough(blowing(TRADES)) as Float32Array).length).toBe(ROUGH.count * 4)
    // as the engine asks: the weather's wind through blowing, and the first seed
    expect(source).toMatch(/let wind=\{ \.\.\.TRADES \};/)
    expect(source).toMatch(/wind=blowing\(weather\(\)\.wind\)/)
    expect(source).toMatch(/new Waves\(wind,1,/)
    expect(source).toMatch(/prepared\("rough",\[wind\],/)
    expect(source).toMatch(/prepared\("detail",\[\],water_detail\)/)
    expect(readFileSync(fileURLToPath(new URL('./waves.ts', import.meta.url)), 'utf8')).toMatch(/prepared\('waves', \[wind, seed, size\], /)
    expect(readFileSync(fileURLToPath(new URL('./audio.ts', import.meta.url)), 'utf8')).toMatch(/arrive\(\s*'shot',\s*\[name\],/)
  })

  it('is every one-shot, and the loops of the jet flown', () => {
    expect(named(day, 'shot')).toEqual(Object.keys(SHOTS).map((name) => [name]))
    expect(named(day, 'loop').flat()).toEqual(['white', 'brown', 'airstream', 'roar', 'crackle', 'hiss', `fan ${engine('fa18c').blades}`])
    expect(named(jobs({ aircraft: 'typhoon', effects_quality: 2, tod: 'day' }), 'loop').flat()).toContain(`fan ${engine('typhoon').blades}`)
  })

  it('names nothing the worker does not know', () => {
    for (const { name } of day) expect(JOBS[name], name).toBeTypeOf('function')
    for (const name of Object.keys(SHOTS)) {
      const ears = shot(name)
      expect(ears, name).toHaveLength(SHOTS[name].ears ?? 1)
      for (const samples of ears) expect(samples.some((v) => v !== 0) && samples.every(Number.isFinite), name).toBe(true)
    }
  })
})

describe('the loops', () => {
  it('are the samples each is laid with, and a loop laid takes those filled ahead', () => {
    const blades = engine('fa18c').blades
    const shapes: Record<string, (d: Float32Array) => void> = {
      airstream: airstream_shape,
      roar: roar_shape,
      crackle: crackle_shape,
      hiss: hiss_shape,
      [`fan ${blades}`]: (d) => fan_shape(d, blades),
    }
    for (const [name, fill] of Object.entries(shapes)) {
      const own = new Float32Array(LENGTH)
      fill(own)
      expect(Buffer.compare(Buffer.from(loop(name).buffer), Buffer.from(own.buffer)), name).toBe(0)
    }
    for (const [name, fill] of [['white', white_shape], ['brown', brown_shape]] as const) {
      const own = new Float32Array(LENGTH) // random: alike in strength alone
      fill(own)
      const strength = (d: Float32Array) => Math.sqrt(d.reduce((sum, v) => sum + v * v, 0) / d.length)
      expect(strength(loop(name)) / strength(own), name).toBeCloseTo(1, 1)
    }
    const context = { createBuffer: (_: number, length: number) => { const d = new Float32Array(length); return { length, getChannelData: () => d } } } as unknown as BaseAudioContext
    const fill = vi.fn((d: Float32Array) => void d.fill(2))
    filled.set('roar', new Float32Array(LENGTH).fill(1))
    const buffer = laid(context, 'roar', fill)
    expect([buffer.getChannelData(0)[0], buffer.getChannelData(0)[LENGTH - 1], fill.mock.calls.length]).toEqual([1, 1, 0])
    expect(laid(context, 'hiss', fill).getChannelData(0)[0]).toBe(2)
    expect(filled.has('roar')).toBe(false)
  })
})

describe('the ships', () => {
  beforeEach(() => Object.assign(ships, { left: 3, asked: [], drawn: 0 }))
  it('are laid one a moment until all are, and then the patterns are drawn', () => {
    const waiting: (() => void)[] = []
    muster('free', () => false, (work) => waiting.push(work))
    for (let k = 1; waiting.length; k++) {
      expect(waiting).toHaveLength(1)
      waiting.shift()!()
      expect(ships.asked).toHaveLength(k)
      expect(ships.drawn).toBe(k === 4 ? 1 : 0)
    }
    expect(ships.asked).toEqual(Array(4).fill(['free', false]))
  })
  it('are a match’s for a joust, and none more once the player has moved on', () => {
    let stale = false
    muster('joust', () => stale, (work) => {
      if (ships.asked.length === 2) stale = true
      work()
    })
    expect(ships.asked).toEqual(Array(2).fill(['match', false]))
    expect(ships.drawn).toBe(0)
  })
})
