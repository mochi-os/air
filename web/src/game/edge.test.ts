// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { figures, lacks, Turning } from './edge'

const heading = (degrees: number) => ({
  x: Math.sin((degrees * Math.PI) / 180),
  y: 0,
  z: -Math.cos((degrees * Math.PI) / 180),
})

describe('the turn rate', () => {
  it('reads a steady turn in degrees a second, whichever way and at any frame rate', () => {
    for (const [rate, frames] of [
      [14.2, 60],
      [-14.2, 144],
      [3, 30],
      [28, 60],
    ]) {
      const turning = new Turning()
      for (let k = 0; k <= 3 * frames; k++)
        turning.step(heading((rate * k) / frames), 1, k / frames)
      expect(turning.rate, `${rate} at ${frames}`).toBeCloseTo(
        Math.abs(rate),
        2
      )
    }
  })

  it('counts a pull straight up as it does a level turn', () => {
    const turning = new Turning()
    for (let k = 0; k <= 180; k++)
      turning.step(
        { x: Math.cos(k * 0.005), y: Math.sin(k * 0.005), z: 0 },
        1,
        k / 60
      )
    expect(turning.rate).toBeCloseTo((0.005 * 60 * 180) / Math.PI, 2)
  })

  it('holds while the world is paused, and starts again after a gap, a step back or a new life elsewhere', () => {
    const turning = new Turning()
    for (let k = 0; k <= 180; k++) turning.step(heading(k / 6), 1, k / 60)
    expect(turning.step(heading(30), 1, 3)).toBeCloseTo(10, 2)
    expect(turning.step(heading(31), 1, 9)).toBe(0) // the edge hidden for six seconds
    for (let k = 1; k <= 180; k++)
      turning.step(heading(31 + k / 6), 1, 9 + k / 60)
    expect(turning.step(heading(200), 1, 4)).toBe(0) // a replay moved back
    for (let k = 1; k <= 180; k++)
      turning.step(heading(200 + k / 6), 1, 4 + k / 60)
    expect(turning.step(heading(20), 1, 7 + 1 / 60)).toBeCloseTo(10, 1) // turned about in one frame
  })

  it('is hard from 8 degrees a second or 4 g, and until a second has passed under 6 and 3', () => {
    const fly = (legs: [rate: number, load: number, seconds: number][]) => {
      const turning = new Turning()
      let way = 0,
        time = 0
      return legs.map(([rate, load, seconds]) => {
        const shown: boolean[] = []
        for (let k = 0; k < seconds * 60; k++) {
          way += rate / 60
          time += 1 / 60
          turning.step(heading(way), load, time)
          shown.push(turning.hard)
        }
        return [shown[0], shown[shown.length - 1]]
      })
    }
    expect(
      fly([
        [3, 1.1, 3],
        [7, 2, 3],
      ])
    ).toEqual([
      [false, false],
      [false, false],
    ]) // a turn on course, and one in the circuit
    expect(fly([[10, 3, 3]])).toEqual([[false, true]])
    expect(fly([[5, 6, 1]])).toEqual([[true, true]]) // six g at twice the speed of sound turns slowly
    expect(fly([[5, -4, 1]])).toEqual([[true, true]])
    expect(
      fly([
        [10, 3, 3],
        [7, 2, 5],
      ])
    ).toEqual([
      [false, true],
      [true, true],
    ]) // eased a little, still up
    expect(
      fly([
        [10, 3, 3],
        [0, 1, 0.9],
        [0, 1, 1],
      ])
    ).toEqual([
      [false, true],
      [true, true],
      [true, false],
    ])
  })
})

describe("the figures at the HUD view's edge", () => {
  const flown = { turn: 14.24, alpha: 5.16, climb: -2.44, peak: 7.24 }

  it("give the turn alone beside the F/A-18C's display, which has the rest", () => {
    expect(figures(flown, null)).toEqual(['', '', '', '14.2°/s'])
    expect(figures({ ...flown, turn: null }, null)).toEqual(['', '', '', ''])
  })

  it("add what an aircraft's own display leaves out", () => {
    expect(figures(flown, 'typhoon')).toEqual([
      'α 5.2',
      'VS -480',
      'MAX G 7.2',
      '14.2°/s',
    ])
    expect(figures(flown, 'rafale')).toEqual([
      'VS -480',
      'MAX G 7.2',
      '',
      '14.2°/s',
    ])
    expect(figures(flown, 'f16c52')).toEqual([
      'α 5.2',
      'VS -480',
      '',
      '14.2°/s',
    ])
    expect(figures(flown, 'f35b')).toEqual(['', '', '', '14.2°/s'])
    // the J-20's own head-up display now writes the angle of attack and the
    // climb itself, so the edge is left with the most g alone
    expect(figures(flown, 'j20')).toEqual(['MAX G 7.2', '', '', '14.2°/s'])
  })

  it('keep the most g back until 4, and read nothing as -0', () => {
    expect(
      figures({ turn: 0, alpha: -0.04, climb: -0.01, peak: 3.9 }, 'typhoon')
    ).toEqual(['α 0.0', 'VS 0', '', '0.0°/s'])
  })

  it('know which displays show the autopilot and the automatic throttle', () => {
    expect(
      (['autopilot', 'autothrottle'] as const).map((part) =>
        ['typhoon', 'j15t', 'rafale', 'a10c'].filter((kind) =>
          lacks(kind, part)
        )
      )
    ).toEqual([
      ['typhoon', 'rafale', 'a10c'],
      ['typhoon', 'a10c'],
    ])
  })

  it("leaves the throttle gauge out for the H125, whose own display shows its power's limit", () => {
    expect(
      ['typhoon', 'sr22', 'h125'].filter((kind) => lacks(kind, 'throttle'))
    ).toEqual(['typhoon', 'sr22'])
  })
})
