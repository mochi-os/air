// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { arrival, dulled, type Heard, type Place, speed, Track } from './hearing'

const C = speed(0)
const EAR = { x: 0, y: 0, z: 0 }

// flown listens at an ear, sixty times a second, to something flying straight along x.
function flown(pace: number, from: number, aside: number, seconds: number, ear: (t: number) => Place = () => EAR, moving: Place = EAR): { t: number; x: number; heard: Heard | null }[] {
  const track = new Track()
  const looks = []
  for (let i = 0; i <= seconds * 60; i++) {
    const t = i / 60
    const x = from + pace * t
    track.note(t, { x, y: 0, z: aside }, { x: pace, y: 0, z: 0 }, { x: 1, y: 0, z: 0 }, [t])
    looks.push({ t, x, heard: track.heard(t, ear(t), moving) })
  }
  return looks
}

describe('sound on its way', () => {
  it('comes from where its maker was when it left', () => {
    for (const { t, heard } of flown(200, -3000, 400, 25)) {
      expect(heard).not.toBeNull()
      expect(Math.abs(C * (t - heard!.time) - heard!.distance), `${t}`).toBeLessThan(0.5)
      expect(heard!.at.x).toBeCloseTo(-3000 + 200 * heard!.time, 0)
      expect(heard!.state[0]).toBeCloseTo(Math.max(heard!.time, 0), 1) // and as it was then
    }
    const abeam = flown(200, -3000, 1000, 16).find((l) => l.x >= 0)!
    expect(abeam.heard!.at.x).toBeLessThan(-650) // three seconds and more behind the jet that is seen
  })

  it('is raised in pitch coming and lowered going, by the two’s motion', () => {
    const looks = flown(170, -4000, 30, 45)
    expect(looks[200].heard!.bend).toBeCloseTo(C / (C - 170), 1)
    expect(looks[looks.length - 1].heard!.bend).toBeCloseTo(C / (C + 170), 1)
    // side by side at one speed nothing is bent
    const beside = flown(200, 0, 50, 4, (t) => ({ x: 200 * t, y: 0, z: 0 }), { x: 200, y: 0, z: 0 })
    expect(beside[beside.length - 1].heard!.bend).toBeCloseTo(1, 2)
  })

  it('leaves it ahead while it comes and behind once it has gone', () => {
    const looks = flown(150, -2000, 50, 30)
    expect(looks[60].heard!.bearing).toBeLessThan(0.1)
    expect(looks[looks.length - 1].heard!.bearing).toBeGreaterThan(3)
  })

  it('is not there before something faster than sound has gone by, and starts with its boom, once', () => {
    const looks = flown(1.5 * C, -3000, 300, 14)
    const first = looks.findIndex((l) => l.heard)
    expect(looks[first].x).toBeGreaterThan(300) // past the ear already: along the cone's edge
    expect(looks[first].x).toBeLessThan(450)
    expect(looks[first].heard!.boom).toBeCloseTo(1.5, 1)
    expect(looks.filter((l) => l.heard?.boom)).toHaveLength(1)
    expect(flown(0.95 * C, -3000, 300, 14).filter((l) => l.heard?.boom)).toHaveLength(0)
  })

  it('has no boom for one already past, nor for an ear put elsewhere', () => {
    expect(flown(1.5 * C, 3000, 300, 3).filter((l) => l.heard?.boom)).toHaveLength(0)
    const track = new Track()
    let booms = 0
    for (let i = 0; i < 600; i++) {
      const x = 500 * (i / 60)
      track.note(i / 60, { x, y: 0, z: 0 }, { x: 500, y: 0, z: 0 }, { x: 1, y: 0, z: 0 }, [])
      const ahead = i % 200 < 100
      if (i % 100 === 0) track.cut()
      if (track.heard(i / 60, { x: x + (ahead ? 400 : -400), y: 0, z: 0 }, { x: 500, y: 0, z: 0 })?.boom) booms++
    }
    expect(booms).toBe(0)
  })

  it('starts afresh for one put elsewhere, and in a time gone back', () => {
    const track = new Track()
    track.note(10, EAR, EAR, { x: 1, y: 0, z: 0 }, [])
    track.note(10.02, { x: 9000, y: 0, z: 0 }, EAR, { x: 1, y: 0, z: 0 }, [])
    expect(track.heard(10.02, { x: 8900, y: 0, z: 0 }, EAR)!.distance).toBeCloseTo(100)
    track.note(2, { x: 9000, y: 0, z: 0 }, EAR, { x: 1, y: 0, z: 0 }, [])
    expect(track.heard(2, { x: 8900, y: 0, z: 0 }, EAR)!.distance).toBeCloseTo(100)
  })

  it('never reaches an ear outrunning it, until that slows', () => {
    const track = new Track()
    for (let i = 0; i <= 120; i++) track.note(i / 60, EAR, EAR, { x: 1, y: 0, z: 0 }, [])
    expect(track.heard(2, { x: 300, y: 0, z: 0 }, { x: 400, y: 0, z: 0 })).toBeNull()
    const slow = track.heard(2, { x: 300, y: 0, z: 0 }, { x: 200, y: 0, z: 0 })!
    expect(slow.bend).toBeCloseTo(1 - 200 / C, 2)
    expect(slow.boom).toBe(0)
  })

  it('goes with the world into another frame', () => {
    const track = new Track()
    for (let i = 0; i < 60; i++) track.note(i / 60, { x: 100 * (i / 60), y: 0, z: 300 }, { x: 100, y: 0, z: 0 }, { x: 1, y: 0, z: 0 }, [])
    const before = track.heard(1, EAR, EAR)!
    const moved = (p: Place) => ({ x: p.x - 4000, y: p.y + 1, z: p.z + 70 })
    track.carry(moved, (p) => p)
    const after = track.heard(1, moved(EAR), EAR)!
    expect(after.distance).toBeCloseTo(before.distance, 3)
    expect(after.bearing).toBeCloseTo(before.bearing, 5)
  })
})

describe('a sound’s arrival', () => {
  const at = (x: number, going: number) => arrival({ x, y: 0, z: 0 }, { x: going, y: 0, z: 0 }, 340)
  it('is sooner for an ear flying to it and later for one flying away', () => {
    expect(at(3400, 0)).toBeCloseTo(10)
    expect(at(3400, 340 * 0.7)).toBeCloseTo(10 / 1.7)
    expect(at(-3400, 340 * 0.7)).toBeCloseTo(10 / 0.3)
  })
  it('never comes to one outrunning it, but one flying at it meets it', () => {
    expect(at(-1000, 400)).toBeNull()
    expect(at(1000, 400)).toBeCloseTo(1000 / 740)
    expect(at(0, 400)).toBe(0)
    expect(at(1000, 340)).toBeCloseTo(1000 / 680, 3)
    expect(at(-1000, 340)).toBeNull()
  })
})

describe('the air', () => {
  it('takes the top off a sound, the more the farther it comes', () => {
    let last = Infinity
    for (const distance of [10, 100, 300, 1000, 3000, 10000]) {
      const top = dulled(distance)
      expect(top).toBeLessThanOrEqual(last)
      last = top
    }
    expect(dulled(100)).toBeGreaterThan(4000)
    expect(dulled(3000)).toBeLessThan(800)
  })
  it('carries it slower where it is colder', () => {
    expect(speed(0)).toBeCloseTo(340.3, 1)
    expect(speed(11000)).toBeCloseTo(295.1, 1)
    expect(speed(15000)).toBe(speed(11000))
  })
})
