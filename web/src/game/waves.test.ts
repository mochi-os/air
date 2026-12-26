// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import type * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { CASCADES, SIZES } from './spectrum'
import { FRAGMENT } from './ocean'
import { WAKE } from './wake'
import { BREAKING, EVOLVE, FFT, REPEAT, Waves } from './waves'

const sizes = [...new Set(SIZES)]

// The FFT pass's own index and twiddle lines, run as JavaScript: the GLSL's integer
// division truncates, and the rest is the same syntax once the types are dropped
function butterfly(size: number): (
  o: number,
  stage: number
) => { j: number; angle: number; sign: number } {
  const pass = FFT(size)
  const body = pass.slice(
    pass.indexOf('int span=1<<u_stage;'),
    pass.indexOf('o_first=a0+s*ta')
  )
  const lines = body
    .split(/;\s*/)
    .filter((line) =>
      /^(int|float) (span|block|q|r|m|j|angle|s)=/.test(line.trim())
    )
  const script = lines
    .map((line) =>
      line
        .trim()
        .replace(/^(int|float) /, 'let ')
        .replace(/float\(/g, '(')
        .replace(/\/\(2\*span\)/, '/(2*span)|0')
        .replace(/q\/span/, 'q/span|0')
    )
    .join(';\n')
  expect(
    lines.length,
    'the pass computes span, block, q, r, m, j, angle and its sign'
  ).toBe(8)
  return new Function(
    'o',
    'u_stage',
    `${script};\nreturn { j, angle, sign: s }`
  ) as never
}

// One axis of N points through the passes as the strip runs them: inputs j and
// j + N/2, the second turned by the twiddle, added or taken away
function transform(re: number[], im: number[]): [number[], number[]] {
  const n = re.length
  const pass = butterfly(n)
  let a = [re.slice(), im.slice()]
  for (let stage = 0; stage < Math.log2(n); stage++) {
    const b = [new Array(n).fill(0), new Array(n).fill(0)]
    for (let o = 0; o < n; o++) {
      const { j, angle, sign } = pass(o, stage)
      const c = Math.cos(angle),
        s = Math.sin(angle)
      const xr = a[0][j + n / 2] * c - a[1][j + n / 2] * s,
        xi = a[0][j + n / 2] * s + a[1][j + n / 2] * c
      b[0][o] = a[0][j] + sign * xr
      b[1][o] = a[1][j] + sign * xi
    }
    a = b
  }
  return [a[0], a[1]]
}

describe('the transform', () => {
  it("is the inverse DFT, in natural order, with the shader's own butterflies", () => {
    for (const n of sizes) {
      const re = Array.from(
        { length: n },
        (_, k) => Math.sin(k * 1.7) + 0.3 * Math.cos(k * 0.11)
      )
      const im = Array.from({ length: n }, (_, k) => Math.cos(k * 0.53) - 0.2)
      const [gr, gi] = transform(re, im)
      for (const x of [0, 1, 37, n / 2, n - 1]) {
        let wr = 0,
          wi = 0
        for (let k = 0; k < n; k++) {
          const t = (2 * Math.PI * k * x) / n
          wr += re[k] * Math.cos(t) - im[k] * Math.sin(t)
          wi += re[k] * Math.sin(t) + im[k] * Math.cos(t)
        }
        expect(gr[x]).toBeCloseTo(wr, 6)
        expect(gi[x]).toBeCloseTo(wi, 6)
      }
    }
  })

  it('reads the half tile of its own size', () => {
    for (const n of sizes) expect(FFT(n)).toContain(`ivec2(base+j+${n / 2},p.y):ivec2(p.x,j+${n / 2})`)
  })
})

// A renderer that records what it is asked to draw
function recorder() {
  const log: {
    target: unknown
    material: THREE.ShaderMaterial
    uniforms: Record<string, unknown>
    clear: boolean
  }[] = []
  let target: unknown = 'canvas'
  const renderer = {
    autoClear: true,
    getRenderTarget: () => target,
    setRenderTarget: (t: unknown) => {
      target = t
    },
    render: (room: THREE.Scene) => {
      const mesh = room.children[0] as THREE.Mesh
      const material = mesh.material as THREE.ShaderMaterial
      const uniforms: Record<string, unknown> = {}
      for (const [k, v] of Object.entries(material.uniforms))
        uniforms[k] = v.value
      log.push({ target, material, uniforms, clear: renderer.autoClear })
    },
  }
  return { renderer: renderer as unknown as THREE.WebGLRenderer, log }
}

const trades = { speed: 12.9, direction: 0.29, fetch: 200000 }

describe('a step of the sea', () => {
  // the passes one step draws: the evolution, the transform along each axis, each cascade's finish, and the foam
  const passes = (size: number) => 1 + 2 * Math.log2(size) + CASCADES.length + 1

  it.each(sizes)('evolves, transforms along each axis, finishes each cascade and lays the foam, without clearing, on a tile of %i', (size) => {
    const waves = new Waves(trades, 1, size)
    waves.update(recorder().renderer, 10) // its first, with the foam's run-up
    const { renderer, log } = recorder()
    waves.update(renderer, 10.5)
    const stages = Math.log2(size)
    expect(log.length).toBe(passes(size))
    expect(log[0].uniforms.u_time).toBe(10.5)
    for (let k = 0; k < 2 * stages; k++) {
      expect(log[1 + k].uniforms.u_stage).toBe(k % stages)
      expect(log[1 + k].uniforms.u_axis).toBe(k < stages ? 0 : 1)
      expect(
        log[1 + k].target,
        'each pass writes the target the last one did not'
      ).not.toBe(log[k].target)
      expect(
        log[1 + k].uniforms.u_first,
        'and reads what the last one wrote'
      ).toBe((log[k].target as THREE.WebGLMultipleRenderTargets).texture[0])
    }
    for (let c = 0; c < CASCADES.length; c++)
      expect(log[1 + 2 * stages + c].uniforms.u_cascade).toBe(c)
    const foam = log[log.length - 1]
    expect(foam.uniforms.u_step, 'the foam ages by the time gone').toBeCloseTo(0.5, 9)
    expect((foam.target as THREE.WebGLRenderTarget).texture, 'and is the foam the sea is handed').toBe(waves.breakers)
    expect(foam.uniforms.u_was, 'laid over what was there').not.toBe(waves.breakers)
    expect(
      log.every((pass) => !pass.clear),
      'every pass writes every texel'
    ).toBe(true)
    expect(renderer.autoClear).toBe(true)
    expect(renderer.getRenderTarget()).toBe('canvas')
  })

  it('starts with the foam a sea already has, and does nothing while the clock stands still', () => {
    const waves = new Waves(trades, 1, 128)
    const first = recorder()
    waves.update(first.renderer, 10)
    const steps = first.log.length / passes(128)
    expect(steps).toBe(25)
    const clock = first.log.filter((pass) => pass.uniforms.u_choppy !== undefined).map((pass) => pass.uniforms.u_time as number)
    expect(clock[0]).toBeCloseTo(2, 9)
    expect(clock[clock.length - 1]).toBe(10)
    const still = recorder()
    waves.update(still.renderer, 10)
    expect(still.log.length).toBe(0)
  })
})

describe('the breaking sea', () => {
  // the surface's squeeze past which it breaks, by the wind
  const threshold = (speed: number) => {
    const { renderer, log } = recorder()
    new Waves({ speed, direction: 0.29, fetch: 200000 }, 1, 128).update(renderer, 10)
    return log[log.length - 1].uniforms.u_break as number
  }

  it('breaks more of itself the harder the wind blows, as the whitecaps counted at sea', () => {
    expect(BREAKING(12) / BREAKING(6)).toBeCloseTo(2 ** 3.41, 6)
    expect(BREAKING(3)).toBeLessThan(5e-5)
  })

  it('breaks little of itself in the trades, and no more of itself in a gale than leaves the caps apart', () => {
    expect(BREAKING(12.9)).toBeGreaterThan(0.0012)
    expect(BREAKING(12.9)).toBeLessThan(0.0035)
    expect(BREAKING(25)).toBeLessThan(0.0045)
    expect(BREAKING(25)).toBeGreaterThanOrEqual(BREAKING(12.9))
  })

  it('breaks only where the surface is squeezed well past flat', () => {
    for (const speed of [5, 12.9, 20]) {
      expect(threshold(speed), `${speed} m/s`).toBeLessThan(0.85)
      expect(threshold(speed), `${speed} m/s`).toBeGreaterThan(0.3)
    }
  })

  it('reads the breaking crests at one length whatever the grid, so every effects setting has its whitecaps', () => {
    const lengths = [...new Set(SIZES)].map((size) => {
      const { renderer, log } = recorder()
      new Waves(trades, 1, size).update(renderer, 10)
      return (CASCADES[1] / size) * 2 ** (log[log.length - 1].uniforms.u_level as number)
    })
    for (const length of lengths) expect(length).toBeCloseTo(lengths[0], 9)
  })
})

// Time compression runs the sea's clock for days. Each wave's frequency is
// whole cycles in REPEAT, so the clock wraps there without a seam and a phase
// never outgrows a float.
describe('the sea\'s clock', () => {
  it('wraps every REPEAT seconds, the sea there exactly as it was', () => {
    const { renderer, log } = recorder()
    new Waves({ speed: 12.9, direction: 0.29, fetch: 200000 }, 1, 128).update(renderer, 7 * REPEAT + 10)
    const clock = log.filter((pass) => pass.uniforms.u_choppy !== undefined).map((pass) => pass.uniforms.u_time as number)
    expect(clock[clock.length - 1]).toBeCloseTo(10, 9)
    const w = /float w=sqrt\(9\.81\*kl\+7\.4e-5\*kl\*kl\*kl\); w=floor\(w\*([\d.e-]+)\+0\.5\)\*([\d.e-]+);/.exec(EVOLVE(256))
    expect(w, 'the dispersion rounded to whole cycles').not.toBeNull()
    for (const k of [0.003, 0.05, 1, 30]) {
      const exact = Math.sqrt(9.81 * k + 7.4e-5 * k ** 3), rounded = Math.floor(exact * Number(w![1]) + 0.5) * Number(w![2])
      const cycles = (rounded * REPEAT) / (2 * Math.PI)
      expect(Math.abs(cycles - Math.round(cycles)), `k ${k}`).toBeLessThan(1e-6)
      expect(Math.abs(rounded - exact), `k ${k}`).toBeLessThanOrEqual(Math.PI / REPEAT + 1e-12) // the longest swell runs a few per cent slow at most
    }
  })
  it('is wrapped by the sea\'s own period, which REPEAT divides', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const period = Number(/\nconst SEA_PERIOD=(\d+);/.exec(engine)?.[1])
    expect(period % REPEAT).toBe(0)
    expect(engine).toMatch(/function sea_advance\(seconds\)\{ const u=ocean_mat\.uniforms\.u_time; u\.value=\(u\.value\+seconds\)%SEA_PERIOD; \}/)
    expect(engine).not.toMatch(/u_time\.value\+=/) // every advance of the sea's clock wraps
    const shaders = WAKE + FRAGMENT({ shadow: '', atmosphere: '', sky: '', clock: '', wake: '' })
    expect(shaders).toMatch(/u_time\*sea_drift\(/)
    expect(shaders).not.toMatch(/u_time\*(?!sea_drift\()/) // every drift rounded: u_time*sea_drift(vec2(...))
  })
})
