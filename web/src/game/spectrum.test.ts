// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  amplitudes,
  bands,
  blowing,
  CASCADES,
  peak,
  rough,
  ROUGH,
  SIZES,
  slopes,
  SWELL,
  variance,
  type Wind,
} from './spectrum'
import { REPEAT } from './waves'

const trades: Wind = { speed: 12.9, direction: 2.79, fetch: 200000 }
const calm: Wind = { ...trades, speed: 0 }
const sizes = [...new Set(SIZES)]
const total = (table: Float32Array) => table[ROUGH.count * 4 - 4] + table[ROUGH.count * 4 - 3]

describe('the spectrum', () => {
  it('builds the sea a 25 kt trade wind raises over the open ocean', () => {
    // Beaufort 6: large waves of 3 to 4 m beside the swell, the peak near 8.5 s
    for (const size of sizes) {
      const height = 4 * Math.sqrt(variance(trades, size) - variance(calm, size))
      expect(height).toBeGreaterThan(3)
      expect(height).toBeLessThan(4.5)
    }
    const period = (2 * Math.PI) / peak(trades)
    expect(period).toBeGreaterThan(7.5)
    expect(period).toBeLessThan(9.5)
  })

  it('leaves a calm its swell alone', () => {
    const height = 4 * Math.sqrt(variance(calm, 128))
    expect(height).toBeGreaterThan(0.9 * SWELL.height)
    expect(height).toBeLessThan(1.1 * SWELL.height)
    expect(slopes(calm, 128).slice(1).every((s) => s < 1e-6)).toBe(true)
  })

  it('leaves the ripples too short to draw a share of the slopes Cox and Munk measured, at any wind', () => {
    // 0.003 + 5.12e-3 U in all, of which what the wind blows along is a little the more
    for (const speed of [5, 9, 12.9, 18]) {
      const table = rough({ ...trades, speed })
      const measured = 0.003 + 5.12e-3 * speed
      expect(total(table) / measured, `${speed} m/s`).toBeGreaterThan(0.5)
      expect(total(table) / measured, `${speed} m/s`).toBeLessThan(0.95)
      expect(table[ROUGH.count * 4 - 4]).toBeGreaterThan(table[ROUGH.count * 4 - 3])
    }
  })

  it('gives each wavenumber to exactly one cascade', () => {
    for (const size of sizes) {
      const limits = bands(size)
      expect(limits[0][0]).toBe(0)
      for (let c = 1; c < CASCADES.length; c++)
        expect(limits[c][0]).toBeCloseTo(limits[c - 1][1], 12)
      for (let c = 0; c < CASCADES.length; c++)
        expect(limits[c][1]).toBeLessThan((Math.PI * size) / CASCADES[c])
    }
  })

  it("lays the foam's two tiles to meet at the longer one's edge", () => {
    expect(CASCADES[0] % CASCADES[1]).toBe(0)
  })

  it("draws amplitudes whose sea holds the spectrum's variance, and pairs each with the conjugate of its opposite", () => {
    for (const size of sizes) {
      const table = amplitudes(trades, 1, size)
      const width = size * CASCADES.length
      // each wavevector's wave is 2 Re(h0 e^(i(kx - wt))): variance 2|h0|^2
      let sum = 0
      for (let i = 0; i < size * width; i++)
        sum += 2 * (table[i * 4] ** 2 + table[i * 4 + 1] ** 2)
      expect(sum / variance(trades, size)).toBeGreaterThan(0.85)
      expect(sum / variance(trades, size)).toBeLessThan(1.15)
      let paired = 0
      for (let c = 0; c < CASCADES.length; c++)
        for (const [x, y] of [
          [3, 70],
          [66, 65],
          [100, 17],
          [size / 2 + 1, size / 2 - 40],
        ]) {
          const o = (y * width + c * size + x) * 4
          const m = ((size - y) * width + c * size + (size - x)) * 4
          expect(table[o + 2]).toBe(table[m])
          expect(table[o + 3] + table[m + 1]).toBe(0)
          if (table[m] !== 0) paired++
        }
      expect(paired).toBeGreaterThan(4) // not every pair looked at lies outside its cascade's band
    }
  })

  it('lays the long waves the ships ride where the flight core has them, on every grid', () => {
    // world/games/air/sea, waves_test.go holds the core's to the same heights
    const wind: Wind = { speed: 12.9, direction: Math.atan2(Math.cos((70 * Math.PI) / 180), -Math.sin((70 * Math.PI) / 180)), fetch: 200000 }
    for (const size of sizes) {
      const table = amplitudes(wind, 1, size)
      const step = (2 * Math.PI) / CASCADES[0]
      const height = (x: number, z: number, t: number) => {
        let sum = 0
        for (let j = 0; j < size; j++)
          for (let i = 0; i < size; i++) {
            const kx = (i - size / 2) * step, kz = (j - size / 2) * step, k = Math.hypot(kx, kz)
            const o = (j * size * CASCADES.length + i) * 4
            const w = (Math.floor((Math.sqrt(9.81 * k + 7.4e-5 * k ** 3) * REPEAT) / (2 * Math.PI) + 0.5) * 2 * Math.PI) / REPEAT
            const phase = kx * x + kz * z - w * t
            sum += 2 * (table[o] * Math.cos(phase) - table[o + 1] * Math.sin(phase))
          }
        return sum
      }
      expect(height(0, 0, 0)).toBeCloseTo(-1.52232, 3)
      expect(height(100, -250, 40)).toBeCloseTo(-1.34288, 3)
      expect(height(-24880, -5510, 3600)).toBeCloseTo(1.32248, 3)
      expect(height(1234.5, 678.9, 100000)).toBeCloseTo(-1.88965, 3)
    }
  })

  it("tables the slopes of the waves longer than a length, which each cascade's own come to", () => {
    const table = rough(trades)
    const at = (k: number) => {
      const i = (Math.log(k / ROUGH.low) / Math.log(ROUGH.high / ROUGH.low)) * (ROUGH.count - 1)
      const a = Math.floor(i), f = i - a
      const sum = (n: number) => table[n * 4] + table[n * 4 + 1]
      return sum(a) * (1 - f) + sum(a + 1) * f
    }
    for (let i = 1; i < ROUGH.count; i++) expect(table[i * 4]).toBeGreaterThanOrEqual(table[i * 4 - 4])
    const limits = bands(256)
    let sum = 0
    slopes(trades, 256).forEach((s, c) => {
      sum += s
      expect(sum / at(limits[c][1]), `down to cascade ${c}`).toBeGreaterThan(0.85)
      expect(sum / at(limits[c][1]), `down to cascade ${c}`).toBeLessThan(1.15)
    })
  })
})

describe('the wiring', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  // lift cuts one top-level function out of the source, keeping its closing brace.
  function lift(name: string): string {
    const start = engine.indexOf(`function ${name}(`)
    expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
    const rest = engine.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    if (!end) return rest
    const cut = end.index + 1
    return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut)
  }
  // apply_waves against stand-ins: the setting, the weather's wind, the sea's material and Waves.
  function sea() {
    const made: { wind: Wind; size: number; gone: boolean }[] = []
    const uniforms: Record<string, { value: unknown }> = Object.fromEntries(
      ['u_displacement0', 'u_displacement1', 'u_displacement2', 'u_derivative0', 'u_derivative1', 'u_derivative2', 'u_derivative3', 'u_rough', 'u_size', 'u_facets'].map((k) => [k, { value: null }]))
    const state = { cfg: { effects_quality: 2 } as { effects_quality?: number }, wind: { x: -12.12, z: 4.41 } }
    class Stand {
      displacement = ['d0', 'd1', 'd2', 'd3']; derivative = ['s0', 's1', 's2', 's3']; own: { wind: Wind; size: number; gone: boolean }
      constructor(readonly wind: Wind, _seed: number, readonly size: number) { this.own = { wind, size, gone: false }; made.push(this.own) }
      dispose() { this.own.gone = true }
    }
    const THREE = { DataTexture: class { constructor(readonly data: unknown, readonly width: number) {} dispose() {} } }
    const run = new Function('cfg', 'weather', 'ocean_mat', 'Waves', 'WAVE_SIZES', 'spectrum_rough', 'ROUGH', 'air_halves', 'THREE', 'blowing', 'prepared', `let waves=null;\n${lift('apply_waves')}\nreturn apply_waves;`)(
      state.cfg, () => ({ wind: state.wind }), { uniforms }, Stand, SIZES, (wind: Wind) => wind.speed, ROUGH, (v: unknown) => v, THREE, blowing, (_: string, __: unknown[], make: () => unknown) => make()) as () => void
    return { run, made, uniforms, state }
  }

  it('draws the spectrum at every effects setting, on the tile that setting pays for', () => {
    const { run, made, uniforms, state } = sea()
    const facets = []
    for (const q of [0, 1, 2, 3]) {
      state.cfg.effects_quality = q; run(); run()
      expect(uniforms.u_size.value).toBe(SIZES[q])
      facets.push(uniforms.u_facets.value)
    }
    expect(facets).toEqual([0, 0, 2, 4])   // Low and Medium pay for none of the glint's own reads
    expect(made.map((m) => m.size)).toEqual(sizes)   // made once for each size, not each time the settings are applied
    expect(made.map((m) => m.gone)).toEqual([true, false])   // the one it replaced lets its textures go
    expect(uniforms.u_displacement2.value).toBe('d2')
    expect(uniforms.u_derivative3.value).toBe('s3')
    expect(engine).toMatch(/function apply_effects\(\)\{[^\n]*effects_limits\(\); apply_waves\(\);/)
  })

  it("raises the sea the weather's wind blows, running toward 250 degrees, and another when it changes", () => {
    const { run, made, state } = sea(); run()
    const wind = made[0].wind
    expect(wind.speed).toBeCloseTo(Math.hypot(12.12, 4.41), 9)
    expect(wind.fetch).toBe(200000)
    const bearing = ((Math.atan2(Math.cos(wind.direction), -Math.sin(wind.direction)) * 180) / Math.PI + 360) % 360   // x east, z south
    expect(bearing).toBeCloseTo(250, 0)
    state.wind = { x: 0, z: 0 }; run()
    expect(made).toHaveLength(2)
    expect(made[1].wind.speed).toBe(0)
    expect(made[0].gone).toBe(true)
  })

  it('steps the waves and their foam once a frame, and hands the sea the foam as it stands', () => {
    expect(engine).toMatch(/function sea_step\(\)\{ if\(!waves\) return; waves\.update\(renderer,ocean_mat\.uniforms\.u_time\.value\); ocean_mat\.uniforms\.u_breakers\.value=waves\.breakers; \}/)
    // once in the frame that draws the world, and once in the head-down view, which draws none but the targeting pod's
    const apart = /\nfunction pod_apart\([\s\S]*?\n(?=\S)/.exec(engine)![0]
    expect(apart).toContain('sea_step();')
    expect(engine.replace(apart, '').match(/\bsea_step\(\);/g)).toHaveLength(1)
  })
})
