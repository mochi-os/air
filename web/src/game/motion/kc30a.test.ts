// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import type { Aircraft } from '../cycle'
import { motion } from './kc30a'

// The points file is built and kept out of git: without one its limits go unread.
const [points = { joints: {} }] = Object.values(import.meta.glob<Aircraft>('../../assets/kc30a-new.json', { import: 'default', eager: true }))
const BOOM = ['pitch', 'roll', 'extend', 'nozzle.pitch', 'nozzle.yaw', 'rudder.left', 'rudder.right'].map((name) => `boom.${name}`)

describe("the KC-30A's motion in the model viewer", () => {
  it('works the boom through its travel only once it is lowered, and stows it again', () => {
    const m = motion(points)
    const read = (drive: string) => m.value(drive, '') as number
    const least: Record<string, number> = {}, most: Record<string, number> = {}
    let stows = 0
    let out = false
    for (let t = 0; t < 130; t += 1 / 60) {
      m.step(1 / 60)
      const [pitch, roll, extend] = BOOM.map(read)
      if (roll !== 0 || extend !== 0) expect(pitch).toBeGreaterThan(0.35)
      if (out && pitch === 0) stows++
      out = pitch > 0
      for (const drive of BOOM) {
        least[drive] = Math.min(least[drive] ?? 0, read(drive))
        most[drive] = Math.max(most[drive] ?? 0, read(drive))
      }
      expect([read('stowed.left'), read('stowed.right')]).toEqual([1, 1])
    }
    expect(stows).toBeGreaterThanOrEqual(1)
    // the ends of its travel, as near as a frame falls to each
    for (const [reached, end] of [[most['boom.pitch'], 0.96], [least['boom.roll'], -0.3], [most['boom.roll'], 0.3], [most['boom.extend'], 6.4]]) expect(reached).toBeCloseTo(end, 2)
    for (const { drive, keys } of Object.values(points.joints))
      if (drive?.startsWith('boom.') && keys) {
        expect(least[drive], drive).toBeGreaterThanOrEqual(keys[0][0])
        expect(most[drive], drive).toBeLessThanOrEqual(keys[keys.length - 1][0])
      }
  })

  it('turns the ruddervators the way that moves the boom', () => {
    const m = motion(points)
    const read = (drive: string) => m.value(drive, '') as number
    let last = { pitch: 0, roll: 0 }
    const seen = { starboard: 0, port: 0, down: 0, up: 0 }
    for (let t = 0; t < 70; t += 1 / 60) {
      m.step(1 / 60)
      const now = { pitch: read('boom.pitch'), roll: read('boom.roll') }
      const [left, right] = [read('boom.rudder.left'), read('boom.rudder.right')]
      const [pitched, rolled] = [now.pitch - last.pitch, now.roll - last.roll]
      if (rolled > 0) seen.starboard = Math.max(seen.starboard, left - right)
      if (rolled < 0) seen.port = Math.max(seen.port, right - left)
      if (now.pitch > 0.76 && pitched > 0) seen.down = Math.min(seen.down, left)
      if (now.pitch > 0.6 && pitched < 0) seen.up = Math.max(seen.up || -1, left)
      last = now
    }
    expect(seen.starboard).toBeGreaterThan(0.3)
    expect(seen.port).toBeGreaterThan(0.3)
    expect(seen.down).toBeLessThan(-0.55)
    expect(seen.up).toBeGreaterThan(-0.3)
  })

  it('rolls with one aileron up as the other goes down, and takes every surface to both ends of its travel', () => {
    const range = (low: number, high: number) => [[low, 0], [high, 1]]
    const joints = points.joints.flap_inner_left
      ? points.joints
      : Object.fromEntries(Object.entries({ slat: range(0, 0.4), flap: range(0, 0.56), 'aileron.left': range(-0.436332, 0.436332), 'aileron.right': range(-0.436332, 0.436332), trim: range(-0.2, 0.035) }).map(([drive, keys]) => [drive, { motion: 'rotate', axis: [0, 0, 1], drive, keys }]))
    const surfaces = Object.values(joints).filter(({ drive }) => /^(slat|flap|spoiler|aileron|elevator|rudder|trim|reverser|gear)/.test(drive ?? ''))
    const m = motion({ ...points, joints } as Aircraft)
    const seen: Record<string, [number, number]> = {}
    for (let t = 0; t < 40; t += 1 / 60) {
      m.step(1 / 60)
      expect(m.value('aileron.left', '')).toBeCloseTo(-(m.value('aileron.right', '') as number), 9)
      for (const { drive } of surfaces) {
        const now = m.value(drive as string, '') as number
        const [low, high] = (seen[drive as string] ??= [now, now])
        seen[drive as string] = [Math.min(low, now), Math.max(high, now)]
      }
    }
    expect(surfaces.length).toBeGreaterThan(4)
    for (const { drive, keys } of surfaces) {
      const share = (keys![keys!.length - 1][0] - keys![0][0]) / 50
      expect(Math.abs(seen[drive as string][0] - keys![0][0]), drive).toBeLessThan(share)
      expect(Math.abs(seen[drive as string][1] - keys![keys!.length - 1][0]), drive).toBeLessThan(share)
    }
  })
})
