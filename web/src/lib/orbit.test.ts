// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// The setup pages' picture of an aircraft: which side is seen, that all of it
// shows however it is turned, and which way a drag takes it.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { aim, outline, pivot, turned, type View } from './orbit'

// a jet of points, its nose along +x and its right wing along +z: a round
// fuselage, a swept wing and a fin, five thousand of them
const JET: number[] = []
for (let k = 0; k < 5000; k++) {
  const [a, b] = [(k % 71) / 70, (k % 73) / 72]
  if (k % 3 === 0) JET.push(10 * a - 5, 0.5 * Math.cos(6.283 * b), 0.5 * Math.sin(6.283 * b))
  else if (k % 3 === 1) JET.push(1 - 3 * a, -0.2, 7 * b - 3.5)
  else JET.push(-3 - 2 * a, 2.5 * b, 0)
}
const camera = () => new THREE.PerspectiveCamera(8, 2.9, 10, 300)
const seen = (from: THREE.PerspectiveCamera, x: number, y: number, z: number) => {
  from.updateMatrixWorld(true)
  return new THREE.Vector3(x, y, z).project(from)
}
// the edges of all of the jet in the picture, whose own run from -1 to 1
const edges = (from: THREE.PerspectiveCamera) => {
  const box = new THREE.Box3()
  for (let i = 0; i < JET.length; i += 3) box.expandByPoint(seen(from, JET[i], JET[i + 1], JET[i + 2]))
  return box
}
const START: View = { azimuth: 30, elevation: -8 }

describe('the picture of an aircraft', () => {
  const points = outline(JET)
  const about = pivot(camera(), points)

  it('is seen from behind, its left wing on the left', () => {
    for (const azimuth of [0, 30, -30, 60]) {
      const from = camera()
      aim(from, about, { azimuth, elevation: -8 })
      expect(seen(from, 0, 0, -3.5).x, `${azimuth}`).toBeLessThan(seen(from, 0, 0, 3.5).x)
      expect(seen(from, -5, 0, 0).z, `${azimuth}`).toBeLessThan(seen(from, 5, 0, 0).z) // the tail the nearer
    }
    const from = camera()
    aim(from, about, START)
    expect(from.position.z).toBeGreaterThan(0) // from its right side
    expect(from.position.y).toBeLessThan(0) // and below
  })

  it('turns about the middle of the jet at one distance, all of it showing from every side a drag reaches', () => {
    expect(points.length).toBeLessThanOrEqual(200)
    let most = 0
    for (let azimuth = -180; azimuth < 180; azimuth += 15)
      for (const down of [-900, -20, 0, 20, 900]) {
        const from = camera()
        aim(from, about, turned({ azimuth, elevation: 0 }, 0, down, 600))
        const { min, max } = edges(from)
        const name = `${azimuth} ${down}`
        const reach = Math.max(-min.x, max.x, -min.y, max.y)
        expect(reach, name).toBeLessThan(0.96)
        most = Math.max(most, reach)
        const middle = seen(from, 0, 1, 0) // of its length, its span, and from its belly to the top of its fin
        expect(Math.hypot(middle.x, middle.y), name).toBeLessThan(0.01)
        expect(from.position.distanceTo(new THREE.Vector3(0, 1, 0)), name).toBeCloseTo(about.distance, 1)
      }
    expect(most).toBeGreaterThan(0.92) // no further off than that takes
  })
})

describe('a drag', () => {
  it('takes what is nearest with it, right, left, down and up', () => {
    // the point of a ball nearest the camera, before and after
    const ball: number[] = []
    for (let k = 0; k < 4000; k++) {
      const [y, round] = [1 - (2 * k + 1) / 4000, k * 2.399963]
      ball.push(Math.sqrt(1 - y * y) * Math.cos(round), y, Math.sqrt(1 - y * y) * Math.sin(round))
    }
    const shape = pivot(camera(), outline(ball))
    for (const view of [START, { azimuth: 170, elevation: 20 }, { azimuth: -90, elevation: 0 }]) {
      const from = camera()
      aim(from, shape, view)
      const near = from.position.clone().normalize()
      const at = (across: number, down: number) => {
        aim(from, shape, turned(view, across, down, 600))
        return seen(from, near.x, near.y, near.z)
      }
      expect(at(20, 0).x).toBeGreaterThan(0.02)
      expect(at(-20, 0).x).toBeLessThan(-0.02)
      expect(at(0, 20).y).toBeLessThan(-0.1)
      expect(at(0, -20).y).toBeGreaterThan(0.1)
    }
  })

  it('goes once round for the width of the box, and tilts no further than 30 degrees', () => {
    expect(turned(START, 340, 0, 340)).toEqual({ azimuth: 30 - 360, elevation: -8 })
    expect(turned(START, 0, 17, 340)).toEqual({ azimuth: 30, elevation: 10 })
    expect(turned(START, 0, 900, 340).elevation).toBe(30)
    expect(turned(START, 0, -900, 340).elevation).toBe(-30)
  })
})
