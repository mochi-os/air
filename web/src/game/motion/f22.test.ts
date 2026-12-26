// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { type Aircraft } from '../cycle'
import { motion, SLAT, SURFACES } from './f22'

const DEGREE = Math.PI / 180
const local = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const core = local('../../../../../../world/games/air/aircraft/f22/f22.go')
const model = local('../../assets/f22-new.json')
const BAYS = ['main.left', 'main.right', 'side.left', 'side.right']
const LAUNCHERS = { main: ['1', '2', '3', '4', '5', '6'], side: ['side.left', 'side.right'] }

describe("the F-22's motion", () => {
  it('opens a pair of bays at a time, each launcher going out and back only past doors that stand open', () => {
    const f22 = motion({ joints: {} })
    const read = (drive: string) => f22.value(drive, '')!
    const reached = new Set<string>()
    for (let i = 0; i < 60 * 60; i++) {
      f22.step(1 / 60)
      const doors = Object.fromEntries(BAYS.map((name) => [name, read(`bay.${name}`)]))
      expect(doors['main.left']).toBe(doors['main.right'])
      expect(doors['side.left']).toBe(doors['side.right'])
      expect(Math.min(doors['main.left'], doors['side.left'])).toBe(0)
      for (const [pair, names] of Object.entries(LAUNCHERS)) {
        const out = names.filter((name) => read(`launcher.${name}`) > 0)
        if (out.length) expect(doors[`${pair}.left`]).toBe(1)
        expect(out.length).toBeLessThanOrEqual(2) // one a side
        for (const name of names) if (read(`launcher.${name}`) === 1) reached.add(`launcher.${name}`)
      }
      for (const name of BAYS) if (doors[name] === 1) reached.add(`bay.${name}`)
    }
    expect(reached.size).toBe(BAYS.length + 8)
  })

  it('runs the bays and the gun door the same stepped in one go as in frames', () => {
    const [whole, frames] = [motion({ joints: {} }), motion({ joints: {} })]
    whole.step(7.5)
    for (let i = 0; i < 450; i++) frames.step(1 / 60)
    for (const drive of ['bay.main.left', 'launcher.2', 'launcher.5', 'bay.side.right', 'gun']) expect(frames.value(drive, '')).toBeCloseTo(whole.value(drive, '')!, 6)
  })

  it('turns the nozzles with the tailplanes, to their limit', () => {
    const f22 = motion({ joints: {} })
    let most = 0
    for (let i = 0; i < 600; i++) {
      f22.step(1 / 60)
      const [tail, nozzle] = [f22.value('stabilator.left', '')!, f22.value('vector.left', '')!]
      expect(nozzle).toBeCloseTo(Math.max(-20 * DEGREE, Math.min(20 * DEGREE, 0.9 * tail)), 6)
      most = Math.max(most, Math.abs(nozzle))
    }
    expect(most).toBeCloseTo(20 * DEGREE, 6)
  })

  it.skipIf(!existsSync(core))("moves the surfaces through the flight core's throws at its rates", () => {
    const source = readFileSync(core, 'utf8')
    const number = (name: string) => Number(source.match(new RegExp(`c\\.${name.replace(/\./g, '\\.')} = ([\\d.]+)`))![1])
    // the core's Down is the tailplane's trailing edge up (flight/airframe.go Throw)
    expect(SURFACES).toEqual({
      stabilator: { low: -number('Throw.Down'), high: number('Throw.Up'), rate: number('Rate.Stabilator') },
      aileron: { low: -number('Throw.Aileron.Up'), high: number('Throw.Aileron.Down'), rate: number('Rate.Aileron') },
      trailing: { low: -number('Throw.Trailing.Up'), high: number('Throw.Trailing.Down'), rate: number('Rate.Trailing') },
      rudder: { low: -number('Throw.Rudder'), high: number('Throw.Rudder'), rate: number('Rate.Rudder') },
    })
    expect(SLAT).toEqual({ limit: Number(source.match(/c\.Slat = .*Limit: (\d+)/)![1]), rate: number('Rate.Slat') })
  })

  it.skipIf(!existsSync(model))("moves every drive of the model but the loadout, within its joints' travel", () => {
    const points = JSON.parse(readFileSync(model, 'utf8')) as Aircraft
    const f22 = motion(points)
    const ends: Record<string, [number, number]> = {}
    for (let i = 0; i < 60 * 60; i++) {
      f22.step(1 / 60)
      for (const { drive } of Object.values(points.joints)) {
        if (!drive || drive === 'stores') continue
        const value = f22.value(drive, '')!
        const [low, high] = ends[drive] ?? [value, value]
        ends[drive] = [Math.min(low, value), Math.max(high, value)]
      }
    }
    for (const [name, { drive, keys }] of Object.entries(points.joints)) {
      if (!drive || drive === 'stores' || !keys) continue
      const [low, high] = ends[drive]
      expect(low, name).toBeGreaterThanOrEqual(keys[0][0] - 1e-9)
      expect(high, name).toBeLessThanOrEqual(keys[keys.length - 1][0] + 1e-9)
      if (!/^(oleo|wheel|steering)/.test(drive)) expect(high - low, name).toBeGreaterThan(0.1)
    }
  })
})
