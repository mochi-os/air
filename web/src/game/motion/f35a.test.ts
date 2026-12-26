// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { type Aircraft } from '../cycle'
import { motion as f35a, SLAT, SURFACES } from './f35a'
import { motion as f35b, NOZZLE, VANE } from './f35b'
import { AILERON, motion as f35c } from './f35c'

const DEGREE = Math.PI / 180
const local = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const core = local('../../../../../../world/games/air/aircraft/f35/')

describe("the F-35s' motion", () => {
  it.skipIf(!existsSync(core))("moves the surfaces and the lift system through the flight core's throws at its rates", () => {
    const [common, variants] = ['f35.go', 'variants.go'].map((file) => readFileSync(core + file, 'utf8'))
    const read = (source: string, name: string) => {
      const [, number, unit] = source.match(new RegExp(`${name.replace(/\./g, '\\.')}(?:: | = )([\\d.]+)( \\* deg)?`))!
      return Number(number) * (unit ? DEGREE : 1)
    }
    const control = (name: string) => read(common, `Control.${name}`)
    // the core's Down is the tailplane's trailing edge up (flight/airframe.go Throw)
    const want = {
      stabilator: [-control('Throw.Down'), control('Throw.Up'), control('Rate.Stabilator')],
      trailing: [-control('Throw.Trailing.Up'), control('Throw.Trailing.Down'), control('Rate.Trailing')],
      rudder: [-control('Throw.Rudder'), control('Throw.Rudder'), control('Rate.Rudder')],
    }
    for (const [name, ends] of Object.entries(want)) {
      const { low, high, rate } = SURFACES[name as keyof typeof SURFACES]
      ;[low, high, rate].forEach((value, i) => expect(value, name).toBeCloseTo(ends[i], 9))
    }
    expect(SLAT.limit).toBeCloseTo(read(common, 'Recovery'), 9)
    expect(SLAT.rate).toBeCloseTo(control('Rate.Slat'), 9)
    expect(-AILERON.low).toBeCloseTo(read(variants, 'Control.Throw.Aileron.Up'), 9)
    expect(AILERON.high).toBeCloseTo(read(variants, 'Control.Throw.Aileron.Down'), 9)
    expect(AILERON.rate).toBeCloseTo(control('Rate.Aileron'), 9)
    const [fan, nozzle] = ['Fan', 'Nozzle'].map((name) => variants.match(new RegExp(`l\\.${name} = .*`))![0])
    expect([VANE.least, VANE.most, VANE.rate].map((v) => v * DEGREE)).toEqual(['Least', 'Most', 'Rate'].map((name) => expect.closeTo(read(fan, name), 9)))
    expect([NOZZLE.most, NOZZLE.rate].map((v) => v * DEGREE)).toEqual(['Most', 'Rate'].map((name) => expect.closeTo(read(nozzle, name), 9)))
    expect(NOZZLE.swing * DEGREE).toBeCloseTo(read(variants, 'Swing'), 9)
  })

  it('turns the fan only behind open doors, the thrust only once the fan is driven, and each no faster than it can', () => {
    const jet = f35b({ joints: {} })
    const read = (part: string) => jet.value(`lift.${part}`, '')!
    const ends = { doors: [1, 0], vane: [180, 0], nozzle: [180, 0], swing: [90, -90] }
    let last = { fan: read('fan'), vane: read('vane'), nozzle: read('nozzle'), swing: read('swing') }
    for (let i = 0; i < 120 * 60; i++) {
      jet.step(1 / 120)
      const now = { fan: read('fan'), vane: read('vane'), nozzle: read('nozzle'), swing: read('swing') }
      if (now.fan !== last.fan) expect(read('doors')).toBeCloseTo(1, 6)
      if (now.nozzle > 0) expect(now.fan).not.toBe(last.fan)
      if (now.swing !== 0) expect(now.nozzle).toBeGreaterThan(45)
      expect(Math.abs(now.vane - last.vane) * 120).toBeLessThan(VANE.rate + 0.1)
      for (const part of ['nozzle', 'swing'] as const) expect(Math.abs(now[part] - last[part]) * 120).toBeLessThan(NOZZLE.rate + 0.1)
      for (const [part, end] of Object.entries(ends)) [end[0], end[1]] = [Math.min(end[0], read(part)), Math.max(end[1], read(part))]
      last = now
    }
    const reached = { doors: [0, 1], vane: [VANE.least, VANE.most], nozzle: [0, NOZZLE.most], swing: [-NOZZLE.swing, NOZZLE.swing] }
    for (const [part, end] of Object.entries(reached)) end.forEach((value, i) => expect(ends[part as keyof typeof ends][i], part).toBeCloseTo(value, 0))
  })

  it("folds the F-35C's wings only with the ailerons faired", () => {
    const jet = f35c({ joints: {} })
    let folded = 0
    for (let i = 0; i < 60 * 60; i++) {
      jet.step(1 / 60)
      const fold = jet.value('fold', '')!
      folded = Math.max(folded, fold)
      if (fold > 0) for (const side of ['left', 'right']) expect(jet.value(`aileron.${side}`, '')).toBe(0)
    }
    expect(folded).toBe(1)
  })

  for (const [name, motion] of Object.entries({ f35a, f35b, f35c })) {
    const model = local(`../../assets/${name}-new.json`)
    it(`reads the ${name} the same in half seconds as in frames`, () => {
      const [whole, frames] = [motion({ joints: {} }), motion({ joints: {} })]
      for (let i = 0; i < 43; i++) whole.step(0.5)
      for (let i = 0; i < 1290; i++) frames.step(1 / 60)
      for (const drive of ['bay.left', 'gun', 'slat', 'stabilator.left', 'trailing.right', 'rudder.left', ...(name === 'f35b' ? ['lift.doors', 'lift.vane', 'lift.nozzle'] : [])])
        expect(frames.value(drive, ''), drive).toBeCloseTo(whole.value(drive, '')!, 6)
    })

    it.skipIf(!existsSync(model))(`moves every drive of the ${name} but what is fitted to it, within its joints' travel`, () => {
      const points = JSON.parse(readFileSync(model, 'utf8')) as Aircraft
      const jet = motion(points)
      const ends: Record<string, [number, number]> = {}
      let met = false
      for (let i = 0; i < 60 * 60; i++) {
        jet.step(1 / 60)
        met ||= jet.value('bay.left', '')! > 1e-6 && ['main', 'nose', 'doors'].some((part) => jet.value(`gear.${part}`, '')! > 1e-6)
        for (const { drive } of Object.values(points.joints)) {
          const value = drive && jet.value(drive, '')
          if (!drive || value === undefined) continue
          const [low, high] = ends[drive as string] ?? [value, value]
          ends[drive] = [Math.min(low, value as number), Math.max(high, value as number)]
        }
      }
      expect(met, 'the gear moving behind an open bay').toBe(false)
      for (const [joint, { drive, keys }] of Object.entries(points.joints)) {
        if (!drive || !keys) continue
        if (['stores', 'reflectors'].includes(drive)) {
          expect(ends[drive], joint).toBeUndefined()
          continue
        }
        const [low, high] = ends[drive]
        expect(low, joint).toBeGreaterThanOrEqual(keys[0][0] - 1e-9)
        expect(high, joint).toBeLessThanOrEqual(keys[keys.length - 1][0] + 1e-9)
        if (!/^(oleo|wheel|steering|bar)/.test(drive)) expect(high - low, joint).toBeGreaterThan(0.1)
      }
    })
  }
})
