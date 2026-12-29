// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The bending of light (bending.ts), against rays traced here through the standard atmosphere, and the published
// lift of a body on the horizon.
import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { LIFTED, bent, flattened, horizon, lift, seen } from './bending'

const EARTH = 6371000, DEGREE = Math.PI / 180
const thinned = (z: number) => (z < 11000 ? (1 - 2.25577e-5 * z) ** 4.2559 : 0.29707 * Math.exp(-(z - 11000) / 6341.6)) // the standard atmosphere's density over sea level's
const index = (z: number) => 1 + 2.771e-4 * thinned(Math.max(z, 0)) // in visible light
const slope = (z: number) => index(Math.max(z, 1) + 0.5) - index(Math.max(z, 1) - 0.5)

// traced follows the ray seen at an elevation from a height for a length, and gives how far it has gone round the earth and where it is then.
function traced(height: number, elevation: number, length: number, until: (z: number) => boolean = () => false) {
  const STEPS = 4000, d = length / STEPS
  let z = height, way = elevation, round = 0
  const turn = (z: number, way: number) => Math.cos(way) * (1 / (EARTH + z) + slope(z) / index(z))
  for (let i = 0; i < STEPS && !until(z); i++) {
    const zm = z + (Math.sin(way) * d) / 2, wm = way + (turn(z, way) * d) / 2
    round += (Math.cos(wm) / (EARTH + zm)) * d
    z += Math.sin(wm) * d
    way += turn(zm, wm) * d
  }
  const x = (EARTH + z) * Math.sin(round), y = (EARTH + z) * Math.cos(round) - (EARTH + height)
  return { z, way, round, x, y, away: Math.hypot(x, y) }
}

describe('the bending of light', () => {
  it('lifts what is seen as a traced ray does, to a sixtieth of a degree', () => {
    for (const [height, elevation, length] of [[30, 0, 30000], [30, 0.05, 60000], [300, -0.45, 60000], [3000, -1.5, 150000], [3000, 0, 100000], [9000, -2, 200000], [12192, -3.3, 350000], [12192, 0, 200000], [15000, -1, 200000]]) {
      const to = traced(height, elevation * DEGREE, length), where = `${height} m ${elevation} degrees ${length} m`
      const up = Math.atan2(to.y + lift(height, to.y, to.away), to.x) / DEGREE
      expect(Math.abs(up - elevation), where).toBeLessThan(1 / 60)
      expect(Math.atan2(to.y, to.x) / DEGREE, where).toBeLessThan(elevation) // a straight line to it runs lower
    }
  })

  it("sets the sea's horizon where the ray that grazes the sea comes from", () => {
    for (const height of [3, 30, 300, 3000, 12192, 18288]) {
      const far = traced(0, 0, 1.3 * horizon(height), (z) => z >= height) // from the horizon up to the eye, the same ray turned about
      expect(horizon(height) / (EARTH * far.round), `${height} m`).toBeCloseTo(1, 1.7)
    }
    expect(horizon(12192) / 1852).toBeCloseTo(230, -0.5) // 213 nm in a straight line
  })

  it('lifts the sun on the horizon by 33 to 35 minutes of arc from the sea, and more from high up, where its light comes in and goes out again', () => {
    expect(bent(0, 0) / DEGREE * 60).toBeGreaterThan(32)
    expect(bent(0, 0) / DEGREE * 60).toBeLessThan(35)
    expect((bent(45 * DEGREE, 0) / DEGREE) * 60).toBeCloseTo(0.98, 1) // the almanacs'
    expect((bent(10 * DEGREE, 0) / DEGREE) * 60).toBeCloseTo(5.3, 0)
    for (const [height, elevation] of [[0, 0], [0, 0.5], [0, 5], [3000, 0], [3000, -1.5], [12192, 0], [12192, -3.2], [12192, 2]]) {
      const out = traced(height, elevation * DEGREE, 1.6e6, (z) => z > 90000)
      const true_ = out.way - out.round // its last way, against the eye's level
      expect(Math.abs(elevation * DEGREE - true_ - bent(elevation * DEGREE, height)) / DEGREE * 60, `${height} m ${elevation} degrees`).toBeLessThan(2)
    }
  })

  it('shows the sun where its light comes from, flattened as it sets, and a high one hardly moved', () => {
    const at = (elevation: number) => ({ x: Math.cos(elevation * DEGREE) * 0.6, y: Math.sin(elevation * DEGREE), z: Math.cos(elevation * DEGREE) * 0.8 })
    const up = (elevation: number, height: number) => Math.asin(seen(at(elevation), height).y) / DEGREE
    for (const height of [2, 3000, 12192]) for (const elevation of [-0.5, 0, 1, 10, 60]) {
      const to = seen(at(elevation), height), from = up(elevation, height)
      expect(from - bent(from * DEGREE, height) / DEGREE).toBeCloseTo(elevation, 5)
      expect(Math.hypot(to.x, to.y, to.z)).toBeCloseTo(1, 9)
      expect(to.x / to.z).toBeCloseTo(0.75, 9) // straight up from where it is
    }
    expect(up(60, 2) - 60).toBeLessThan(0.02)
    expect(up(-0.5, 2)).toBeGreaterThan(0) // set, and still in sight
    expect((up(0, 2) - up(-0.53, 2)) / 0.53).toBeCloseTo(0.85, 1) // nearly a sixth less high than wide
    expect(up(-20, 2)).toBeCloseTo(-19.4, 0) // one long set goes on down, never back up
    expect(seen({ x: 0, y: 1, z: 0 }, 100)).toEqual({ x: 0, y: 1, z: 0 })
  })

  it('flattens the sea the clouds stand over by the same share as it lifts it', () => {
    for (const [height, away] of [[300, 40000], [3000, 80000], [12192, 80000]]) {
      const fall = (away * away) / (2 * EARTH)
      expect(flattened(height, 0, away) * fall).toBeCloseTo(lift(height, -height - fall, away), 6)
    }
  })

  it('moves everything the game draws in the world alike: whatever sets a place from the view has it bent', () => {
    const near = ['cockpit', 'glazing', 'mirror', 'halo', 'model', 'trees', 'globe'] // the cockpit's own, the viewer's room, and pictures drawn once
    for (const name of ['billow', 'condensation', 'ocean', 'plume', 'trail']) {
      expect(near).not.toContain(name)
      const text = readFileSync(new URL(`./${name}.ts`, import.meta.url), 'utf8')
      const places = text.match(/gl_Position ?= ?projectionMatrix ?\* ?(\w+); ?(.{0,12})/g) ?? []
      expect(places.length, name).toBeGreaterThan(0)
      for (const place of places) expect(place, name).toContain('${LIFTED(')
    }
    expect(THREE.ShaderChunk.project_vertex).toContain('gl_Position = projectionMatrix * mvPosition;') // the line engine.ts adds it to
    expect(THREE.ShaderLib.sprite.vertexShader).toContain('gl_Position = projectionMatrix * mvPosition;') // and the sprites'
    expect(LIFTED('mvPosition')).toContain('projectionMatrix[3][3]==0.0') // never a shadow's camera
  })
})
