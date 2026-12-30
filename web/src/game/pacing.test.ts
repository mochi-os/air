// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { Hysteresis, Pacing, paid } from './pacing'

const BUDGET = 18 // ms: the governor lowers the scale past this mean

function fly(pacing: Pacing, lengths: number[], times = 1) {
  for (let k = 0; k < times; k++)
    for (const ms of lengths) pacing.record(ms / 1000)
}

describe('the frame record', () => {
  it('judges a backed-up GPU queue by its stalls, so the governor sees the overload', () => {
    // Measured on the Lunar Lake Arc: 4.4 ms frames broken by 260 ms stalls,
    // which the governor once read as a 7 ms mean.
    const pacing = new Pacing()
    fly(pacing, [...new Array(15).fill(4.4), 260], 12)
    expect(pacing.recent()!.mean).toBeGreaterThan(BUDGET)
    expect(1000 / pacing.readout().low).toBeLessThan(5)
  })

  it('reads the newest frames, not the slots at the end of the ring', () => {
    // Three seconds overloaded, then a second recovered: the ring's last slots
    // still hold the overload.
    const pacing = new Pacing()
    fly(pacing, [40], 180)
    fly(pacing, [8], 125)
    expect(pacing.recent()!.mean).toBeLessThan(BUDGET)
    expect(pacing.recent()!.spike).toBeLessThan(17.5)
  })

  it('dilutes a single shader-compile hitch across a second of frames', () => {
    const pacing = new Pacing()
    fly(pacing, [8], 180)
    fly(pacing, [400])
    fly(pacing, [8], 20)
    expect(pacing.recent()!.mean).toBeLessThan(BUDGET)
  })

  it('discards the settling second after a reset, so a compile frame and a resize are not judged as load', () => {
    const pacing = new Pacing()
    fly(pacing, [8], 180)
    pacing.reset()
    let judged = 0
    for (const ms of [817, 100, 67, ...new Array(260).fill(8)]) {
      pacing.record(ms / 1000)
      const recent = pacing.recent()
      if (recent) {
        judged++
        expect(recent.mean).toBeLessThan(BUDGET)
      }
    }
    expect(judged).toBeGreaterThan(100)
  })

  it('judges nothing until a full second has been recorded since the reset', () => {
    const pacing = new Pacing()
    fly(pacing, [8], 180)
    pacing.reset()
    fly(pacing, [8], 125 + 60)
    expect(pacing.recent()).toBeNull()
    fly(pacing, [8], 70)
    expect(pacing.recent()).not.toBeNull()
  })

  it('says it is settling for the second after a reset', () => {
    const pacing = new Pacing()
    expect(pacing.settling).toBe(false)
    fly(pacing, [8], 180)
    pacing.reset()
    expect(pacing.settling).toBe(true)
    fly(pacing, [8], 120)
    expect(pacing.settling).toBe(true)
    fly(pacing, [8], 6)
    expect(pacing.settling).toBe(false)
  })

  it('does not record a hidden or suspended page as a frame', () => {
    const pacing = new Pacing()
    fly(pacing, [8], 180)
    pacing.record(12)
    expect(pacing.recent()!.mean).toBeCloseTo(8, 6)
    expect(pacing.readout().average).toBeCloseTo(8, 6)
  })
})

describe('the hysteresis', () => {
  const judged = (hysteresis: Hysteresis, readouts: boolean[]) =>
    readouts.map((bad) => hysteresis.judge(bad))

  it('holds after its run of bad readouts and lets go after its run of clear ones', () => {
    const hysteresis = new Hysteresis(4, 12)
    expect(judged(hysteresis, [true, true, true])).toEqual([
      false,
      false,
      false,
    ])
    expect(hysteresis.judge(true)).toBe(true)
    expect(judged(hysteresis, new Array(11).fill(false))).toEqual(
      new Array(11).fill(true)
    )
    expect(hysteresis.judge(false)).toBe(false)
  })

  it('starts each run again when a readout breaks it', () => {
    const hysteresis = new Hysteresis(4, 12)
    expect(
      judged(hysteresis, [true, true, true, false, true, true, true])
    ).toEqual(new Array(7).fill(false))
    hysteresis.judge(true)
    expect(judged(hysteresis, [...new Array(11).fill(false), true])).toEqual(
      new Array(12).fill(true)
    )
    expect(judged(hysteresis, new Array(11).fill(false))).toEqual(
      new Array(11).fill(true)
    ) // the bad readout began the clear run again
  })

  it('lets go at once when reset', () => {
    const hysteresis = new Hysteresis(4, 12)
    judged(hysteresis, [true, true, true, true])
    hysteresis.reset()
    expect(hysteresis.held).toBe(false)
    expect(judged(hysteresis, [true, true, true])).toEqual([
      false,
      false,
      false,
    ])
  })
})

describe('the wiring', () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )

  it('records each frame at its real length, not the simulation step clamped at 50 ms', () => {
    expect(engine).toMatch(
      /function frame\(\)\{ const wall=clock\.getDelta\(\); let dt=Math\.min\(wall,0\.05\);/
    )
    expect(engine).toMatch(/refresh_perf\(wall\); dynamic_res\(wall\);/)
    expect(engine).toMatch(
      /const judged=pacing\.recent\(\); if\(!judged\) return;/
    )
  })

  it('settles the record when a mission starts and whenever the canvas is resized', () => {
    expect(engine).toMatch(
      /if\(!warm_step\(\)\)\{ draw_loading\(\); __raf=requestAnimationFrame\(frame\); return; \}\n\t+loading=false; pacing\.reset\(\);/
    )
    expect(engine).toMatch(
      /function apply_size\(\)\{[^\n]*\n\tconst faces=[^\n]*\n\tif\([^\n]*\) renderer\.setSize\([^\n]*\n[^\n]*; pacing\.reset\(\);/
    )
  })

  it('filters the sea detail at anisotropy 2, not the GPU maximum', () => {
    const detail = engine.slice(
      engine.indexOf('function build_water_detail'),
      engine.indexOf('const ocean_mat')
    )
    expect(detail).toMatch(
      /tex\.anisotropy=Math\.min\(2,renderer\.capabilities\.getMaxAnisotropy\(\)\);/
    )
  })
})

describe('what a drop of the scale buys', () => {
  it('pays when the frame shortens by a third of what the pixels taken away would save', () => {
    // 1.0 to 0.9 keeps 81% of the pixels: a frame all pixels goes from 25 ms to 20.25
    expect(paid(25, 20.25, 0.81)).toBe(true)
    expect(paid(25, 25 - (25 * 0.19) / 3 - 0.01, 0.81)).toBe(true)
    expect(paid(25, 25 - (25 * 0.19) / 3 + 0.01, 0.81)).toBe(false)
    // a frame spent on other work, and one the scene made longer meanwhile
    expect(paid(25, 24.2, 0.81)).toBe(false)
    expect(paid(25, 26, 0.81)).toBe(false)
  })
})

describe('the governor', () => {
  const source = readFileSync(
    process.env.AIR_ENGINE_SOURCE ??
      fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  const lift = (name: string) => {
    const start = source.search(new RegExp(`function ${name}\\(`))
    let depth = 0
    for (let i = source.indexOf('{', start); i < source.length; i++) {
      if (source[i] === '{') depth++
      else if (source[i] === '}' && --depth === 0)
        return source.slice(start, i + 1)
    }
    throw new Error(`${name} never closes`)
  }
  const state = (name: string) =>
    new RegExp(`^let ${name}=[^\\n]*`, 'm').exec(source)![0]

  // The governor run every half second on scripted frame readings (ms; null
  // while the record settles), with the scale each apply_size laid.
  function governor() {
    const cfg = { dyn_res: true, render_scale: 1 }
    const sizes: number[] = []
    const stored: Record<string, string> = {}
    let reading: number | null = 25
    const pacing = {
      recent: () => (reading === null ? null : { mean: reading, spike: reading }),
      reset() {},
    }
    const made = new Function(
      'cfg', 'pacing', 'apply_size', 'shellStorage', 'paid',
      `const running=true, MULTIPLAYER=false, playback=false, compression=1, graphics_verdict=null, loading=false, game_paused=false;
      ${state('dyn_cd')}
      ${state('dyn_trial')}
      ${lift('dyn_afresh')}
      ${lift('dynamic_res')}
      return { dynamic_res, dyn_afresh };`
    )(
      cfg,
      pacing,
      () => sizes.push(Math.round(cfg.render_scale * 100) / 100),
      {
        setItem: (k: string, v: string) => (stored[k] = v),
        removeItem: (k: string) => delete stored[k],
      },
      paid
    ) as { dynamic_res: (dt: number) => void; dyn_afresh: () => void }
    const run = (...readings: (number | null)[]) => {
      for (const r of readings) {
        reading = r
        made.dynamic_res(0.5)
      }
    }
    return { cfg, sizes, stored, run, afresh: made.dyn_afresh }
  }

  it('lowers the scale while each drop buys frame time', () => {
    const g = governor()
    g.run(25) // over budget: 1.0 to 0.9
    g.run(null, null, 20.5) // the record settles; 0.9 bought 18%, and the frame is still over: 0.8
    g.run(null, 17.5) // 0.8 bought 15%, and the frame is under the budget, short of the margin a climb waits for
    g.run(17.5, 17.5)
    expect(g.sizes).toEqual([0.9, 0.8])
    expect(g.cfg.render_scale).toBeCloseTo(0.8)
  })

  it('undoes a drop that bought too little and lowers no more, until something changes what a pixel costs', () => {
    const g = governor()
    g.run(25) // 1.0 to 0.9
    g.run(null, 24.2) // 0.9 bought 3%: back to 1.0
    expect(g.sizes).toEqual([0.9, 1])
    g.run(25, 26, 25, 25, 24, 26) // over budget, and the scale left where the player set it
    expect(g.sizes).toEqual([0.9, 1])
    expect(g.cfg.render_scale).toBe(1)
    // over budget with nothing left to lower is the machine's verdict, as at the floor
    g.run(...new Array(60).fill(25))
    expect(g.stored['air.performance']).toBe('1')
    // a resize, the settings or a new mission: the governor tries again
    g.afresh()
    g.run(25)
    expect(g.sizes).toEqual([0.9, 1, 0.9])
  })

  it('tries again once the frame grows a quarter longer, as it does flying into cloud', () => {
    const g = governor()
    g.run(25, null, 24.2) // 0.9 bought 3%: back to 1.0, and no lower
    g.run(31)
    expect(g.sizes).toEqual([0.9, 1])
    g.run(32)
    expect(g.sizes).toEqual([0.9, 1, 0.9])
  })

  it('judges a drop by a reading taken while it held', () => {
    const g = governor()
    g.run(25) // 1.0 to 0.9
    g.cfg.dyn_res = false // turned off before the record settled: nothing to judge
    g.run(null, 24.2)
    g.cfg.dyn_res = true
    g.run(24.2) // a fresh overload, not a failed drop: 0.9 to 0.8
    expect(g.sizes).toEqual([0.9, 0.8])
  })

  it('starts afresh on a resize, a settings change and a new mission', () => {
    expect(source).toMatch(/\nfunction size_afresh\(\)\{ dyn_afresh\(\); apply_size\(\); \}/)
    expect(source).toMatch(/addEventListener\("resize",size_afresh,\{ signal \}\);/)
    expect(source).toMatch(/\treset_ownship\(\); size_afresh\(\);\n/)
    expect(source).toMatch(/ {6}sanitize_cfg\(\)\n {6}size_afresh\(\)\n/)
  })
})
