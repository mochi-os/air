// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Billows, SHEETS, played, sheet_of } from './billow'
import { Fires, MOTOR_GLARE, around } from './fire'

const still = { x: 0, y: 0, z: 0 }
const chance = (seed = 7) => () => (seed = (seed * 16807) % 2147483647) / 2147483647
const fresh = (room = 4000) => new Fires(room, chance())
const run = (fires: Fires, seconds: number, air = still, level = -1e9, dt = 1 / 60) => {
  for (let t = 0; t < seconds - 1e-9; t += dt) fires.step(dt, air, () => level)
}
// what is drawn: each billow's twenty numbers
const drawn = (fires: Fires) => {
  const billows = new Billows(8000)
  fires.draw(billows)
  billows.sort({ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: -1 })
  const words = (billows.mesh.geometry.getAttribute('place') as THREE.InterleavedBufferAttribute).data.array as Float32Array
  return Array.from({ length: billows.count }, (_, k) => [...words.subarray(k * 20, k * 20 + 20)])
}

describe('the pictures of the bursts', () => {
  it('lie one after another, as many as the packed pictures hold', () => {
    let next = 0
    for (const [name, s] of Object.entries(SHEETS)) {
      expect(s.first, name).toBe(next)
      next += s.frames
    }
    for (const part of ['shape', 'light']) {
      const path = fileURLToPath(new URL(`../../public/effects/billow-${part}.ktx2`, import.meta.url))
      if (!existsSync(path)) throw new Error(`${part}: not packed`)
      const head = readFileSync(path).subarray(0, 80)
      expect([head.readUInt32LE(20), head.readUInt32LE(24), head.readUInt32LE(32)], part).toEqual([256, 256, next]) // width, height, layers
    }
  })

  it('play from their first frame to their last, quickest at first, and one that goes round never stops', () => {
    const { frames } = SHEETS.fuel
    expect([played(SHEETS.fuel, 0), played(SHEETS.fuel, 1), played(SHEETS.fuel, 9)]).toEqual([0, frames - 1, frames - 1])
    expect(played(SHEETS.fuel, 0.1)).toBeGreaterThan(0.2 * (frames - 1))
    expect(around(40, 1.25)).toBeCloseTo(10, 9)
  })
})

describe('the cloud a motor leaves as it lights', () => {
  const lit = (size?: number) => {
    const fires = fresh()
    fires.lights(0, 0, 0, { x: 200, y: 0, z: 0 }, still, size)
    const puffs = (after: number) => (run(fires, after), drawn(fires))
    return { early: puffs(0.05), late: puffs(0.6) }
  }
  const reach = (puffs: number[][]) => puffs.map(([x, , , wide]) => [x - wide / 2, x + wide / 2]).sort((a, b) => a[0] - b[0])
  it('is a few thin metres drawn out along its way, whole, never a ball that would hide the jet', () => {
    const { early, late } = lit()
    const along = reach(early)
    expect(Math.max(...along.map((s) => s[1])) - along[0][0]).toBeGreaterThan(6)
    along.reduce((end, [from, to]) => (expect(from).toBeLessThan(end), Math.max(end, to)), along[0][1])
    for (const [, , , wide, , , , hides] of late) {
      expect(wide).toBeLessThan(6)
      expect(hides).toBeLessThan(0.5)
    }
  })
  it('is as much smaller for a smaller motor', () => {
    const wide = (size?: number) => Math.max(...lit(size).late.map((p) => p[3]))
    expect(wide(0.3)).toBeLessThan(0.5 * wide())
  })
})

describe('the smoke of a fire on a jet', () => {
  it('is thin when the fire is small, and hides what is behind it when it is great', () => {
    const solid = (smokes: number) => {
      const fires = fresh()
      fires.trail(0, 500, 0, { x: 200, y: 0, z: 0 }, 2, 0.5, still, 0, 0, undefined, undefined, smokes)
      run(fires, 0.3)
      return Math.max(...drawn(fires).map((p) => p[7]))
    }
    expect(solid(1)).toBeGreaterThan(0.4)
    expect(solid(0.2)).toBeCloseTo(0.2 * solid(1), 5)
  })
})

describe('what draws them', () => {
  // WebGL2 promises sixteen vertex attributes, and Chrome counts the three that three.js declares though they go
  // unused: with one more, nothing at all is drawn on some cards.
  it('asks for no more vertex attributes than every card has', () => {
    const { vertexShader } = new Billows(1).mesh.material
    const own = [...vertexShader.matchAll(/attribute \w+ ([^;]+);/g)].flatMap((m) => m[1].split(','))
    expect(own.length + 3).toBeLessThanOrEqual(16)
  })

  it('takes the furthest first', () => {
    const billows = new Billows(8)
    for (const z of [-50, -3000, -7, -400]) billows.add(0, 0, z, 1, 0, 0, 0, 1, 1, 1, 1, 0)
    billows.sort({ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: -1 })
    const place = billows.mesh.geometry.getAttribute('place')
    expect([0, 1, 2, 3].map((k) => place.getZ(k))).toEqual([-3000, -400, -50, -7])
    expect(billows.mesh.geometry.instanceCount).toBe(4)
  })
})

describe('what bursts', () => {
  const kinds: [string, (f: Fires) => void][] = [
    ['a warhead', (f) => f.warhead(0, 500, 0)],
    ['fuel', (f) => f.fuel(0, 500, 0, 1, { x: 200, y: 0, z: 0 })],
    ['earth', (f) => f.earth(0, 0, 0, 62, 2.1)],
    ['the sea', (f) => f.spout(0, 0, 0, 54, 2.1)],
  ]
  it.each(kinds)('%s flashes at once, is all finite numbers, and is gone within two minutes', (_name, let_go) => {
    const fires = fresh()
    let_go(fires)
    run(fires, 1 / 60)
    expect(fires.glows[0].strong).toBeGreaterThan(5)
    expect(fires.glows[0].white).toBe(1)
    for (const seconds of [0.2, 1, 5]) {
      run(fires, seconds)
      const seen = drawn(fires)
      expect(seen.length).toBeGreaterThan(0)
      expect(seen.flat().every(Number.isFinite)).toBe(true)
    }
    run(fires, 120)
    expect([fires.count, fires.pieces.length, fires.glows.length]).toEqual([0, 0, 0])
  })

  it('goes on the way a jet was going, its fireball and its smoke with it, slowed by the air', () => {
    const fires = fresh()
    fires.fuel(0, 500, 0, 1, { x: 200, y: 0, z: 0 }, 0)
    run(fires, 3)
    const smoke = drawn(fires).filter((w) => w[8] >= 0)
    for (const w of smoke) {
      expect(w[0]).toBeGreaterThan(50)
      expect(w[0]).toBeLessThan(200)
    }
  })

  it("stands a bomb's column as high as it is told", () => {
    for (const sheet of ['earth', 'spout'] as const) {
      const fires = fresh()
      if (sheet === 'earth') fires.earth(0, 0, 0, 60, 2)
      else fires.spout(0, 0, 0, 60, 2)
      run(fires, 0.3)
      const share = sheet === 'earth' ? 0.9 : 0.7 // how much of its picture's height it fills
      const top = Math.max(...drawn(fires).filter((w) => w[8] === sheet_of(sheet)).map((w) => w[3] * SHEETS[sheet].tall * share))
      expect(top).toBeGreaterThan(54)
      expect(top).toBeLessThan(75)
    }
  })

  it('keeps within its room, giving up what is nearest its end', () => {
    const fires = fresh(300)
    for (let i = 0; i < 40; i++) { fires.fuel(i * 40, 500, 0); run(fires, 0.1) }
    expect(fires.count).toBeLessThanOrEqual(300)
    fires.limit = 100
    fires.clear()
    for (let i = 0; i < 10; i++) fires.warhead(0, 500, 0)
    expect(fires.count).toBe(100)
  })
})

describe('what burns', () => {
  // How much smoke a jet leaves goes by how far it flies, not by how many frames were drawn on the way.
  it.each([30, 60, 144])('leaves as much smoke behind it at %i frames a second', (rate) => {
    const fires = fresh(), moving = { x: 200, y: 0, z: 0 }
    let owing = 0, left = 0
    const puff = fires.puff.bind(fires)
    fires.puff = (p) => { if (!p.sheet) left++; return puff(p) }
    for (let i = 0; i < 2 * rate; i++) owing = fires.trail((i * 200) / rate, 500, 0, moving, 2, 1 / rate, still, owing)
    const apart = 1.6 // m between its puffs, at 200 m/s
    expect(Math.abs(left - 400 / apart)).toBeLessThanOrEqual(2)
  })

  it('leans its smoke on the wind, and lights what is about it', () => {
    const fires = fresh(), wind = { x: 12, y: 0, z: 0 }
    for (let i = 0; i < 20 * 30; i++) { fires.stand(0, 0, 0, 8, 1 / 30, wind); fires.step(1 / 30, wind, () => 0) }
    const smoke = drawn(fires).filter((w) => w[1] > 30)
    expect(smoke.length).toBeGreaterThan(3)
    expect(smoke.every((w) => w[0] > 20)).toBe(true)
    const lamp: [number, number, number, number] = [0, 0, 0, 0]
    fires.lit(0, 30, 0, lamp)
    expect(lamp[1]).toBeLessThan(-0.05) // from under it
    expect(lamp[3]).toBe(0) // orange
  })

  // What is drawn without a sheet: a glare, whose sheet is -1, and a streak, -2.
  const lights = (fires: Fires) => drawn(fires).filter((w) => w[8] < 0)
  it("burns a decoy flare as one light that lights what is about it, and is dark once it is out", () => {
    const fires = fresh()
    for (let i = 0; i < 60; i++) { fires.flare(0, 500 - (i * 40) / 60, 0, 1 - i / 120); fires.step(1 / 60, still, () => -1e9) }
    expect(lights(fires)).toHaveLength(1)
    expect([fires.glows.length, fires.glows[0].white]).toEqual([1, 1])
    const caught = fires.glows[0].strong
    fires.flare(0, 500, 0, 1); fires.step(1 / 60, still, () => -1e9)
    expect(fires.glows[0].strong).toBeLessThan(0.1 * caught) // as it leaves the jet
    expect(fires.count).toBe(0) // its smoke is a trail's, laid by the engine
    fires.step(1 / 60, still, () => -1e9)
    expect([lights(fires).length, fires.glows.length]).toEqual([0, 0])
  })

  it('lights the clouds by what throws the most light, which a flare does not for all its glare', () => {
    const fires = fresh()
    fires.flare(0, 500, 0, 0.6)
    fires.stand(0, 0, 0, 8, 1 / 60, still)
    fires.step(1 / 60, still, () => -1e9)
    expect([fires.glows[0].white, fires.beacon?.white]).toEqual([1, 0])
    fires.step(1 / 60, still, () => -1e9)
    expect(fires.beacon).toBeUndefined()
  })

  it('leaves the smoke of a thrown bit to its thread, where there is one', () => {
    const left = (thread?: Fires['thread']) => {
      const fires = fresh()
      fires.thread = thread
      fires.piece(0, 500, 0, { x: 80, y: 0, z: 0 }, 20, 0.5)
      run(fires, 1)
      return fires.count
    }
    let laid = 0
    const flames = left(() => { laid++ })
    expect(laid).toBeGreaterThan(50)
    expect(flames).toBeLessThan(10) // its flames alone
    expect(left()).toBeGreaterThan(40)
  })

  it("draws a motor's flame and its glare in the next picture alone, dimmed as it is told", () => {
    const fires = fresh()
    fires.motor(5, 500, 0, { x: -2, y: 0, z: 0 }, 1, 1)
    fires.motor(5, 500, 0, { x: -2, y: 0, z: 0 }, 1, 0)
    const [first, second] = lights(fires).filter((w) => w[8] === -1).map((w) => ({ wide: w[3], strong: w[7] * w[11] })).sort((a, b) => b.strong - a.strong)
    expect([first.wide, second.strong]).toEqual([expect.closeTo(MOTOR_GLARE, 5), 0])
    expect(first.strong).toBeGreaterThan(1)
    expect(drawn(fires)).toEqual([])
  })

  it('shows chaff as glints that spread and are gone in seconds, and by night not at all', () => {
    const fires = fresh()
    fires.day = 1
    fires.chaff(0, 500, 0, { x: 200, y: 0, z: 0 })
    expect(fires.count).toBe(0) // foil, and no smoke
    const seen: number[] = [], spread: number[] = []
    for (let i = 0; i < 8; i++) { run(fires, 0.5); const now = lights(fires); seen.push(now.length); spread.push(Math.max(0, ...now.map((w) => Math.abs(w[2])))) }
    expect(Math.max(...seen)).toBeGreaterThan(3)
    expect(spread[3]).toBeGreaterThan(spread[0])
    expect(Math.max(...drawn(fires).map((w) => w[0]))).toBeLessThan(120) // it stops in the air almost at once
    fires.day = 0
    expect(lights(fires)).toEqual([])
    fires.day = 1
    run(fires, 5)
    expect([lights(fires).length, fires.count]).toEqual([0, 0])
  })

  // Every glint is drawn no smaller than so much of the view. A cloud of them far off, each as bright as it is close
  // by, ran together into a white patch brighter than the ship that threw it.
  it('has the glints of chaff alone grow fainter as they are drawn larger, and a flare stay as bright', () => {
    const fades = (act: (fires: Fires) => void) => {
      const fires = fresh()
      fires.day = 1
      act(fires)
      return [...new Set(lights(fires).map((w) => w[13]))]
    }
    expect(fades((fires) => { fires.chaff(0, 500, 0, still, 3); run(fires, 1) })).toEqual([1])
    expect(fades((fires) => fires.once(0, 0, 0, { wide: 1, least: 0.001, strong: 2, tint: [1, 1, 1] }))).toEqual([0])
    expect(new Billows(1).mesh.material.vertexShader).toContain('float own=place.w/wide; vTint.a=tint.a*(lamp.y>0.5?own*own:1.0);')
  })

  it("goes with the game's frame when that is moved", () => {
    const fires = fresh()
    fires.fuel(10, 20, 30, 1, { x: 100, y: 0, z: 0 })
    run(fires, 0.2)
    const before = drawn(fires).map((w) => w[0]).sort((a, b) => a - b), piece = { ...fires.pieces[0] }
    fires.carry((p) => { p.x += 1000 }, (p) => { const { x } = p; p.x = p.z; p.z = -x })
    const after = drawn(fires).map((w) => w[0]).sort((a, b) => a - b)
    after.forEach((x, k) => expect(x).toBeCloseTo(before[k] + 1000, 1))
    expect(fires.pieces[0].x).toBeCloseTo(piece.x + 1000, 6)
    expect(fires.pieces[0].vz).toBeCloseTo(-piece.vx, 6)
  })
})
