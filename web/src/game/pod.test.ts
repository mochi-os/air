// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import {
  field,
  fresh,
  hidden,
  hold,
  looks,
  mark,
  sense,
  slave,
  slew,
  step,
  TURN,
  WARM,
  zoom,
  coded,
  CODE,
  type Own,
  type Pod,
  type Sight,
  type Thing,
  type Vector,
  type World,
  prism,
} from './pod'

const D = Math.PI / 180
const every = <T>(value: T): T[] => Array.from({ length: 72 }, () => value)
// a pod under the middle of a jet that hides everything above 20 degrees up, and
// laden, everything above 10 degrees down
const sight: Sight = {
  middle: [2, -1, 0],
  forward: [1, 0, 0],
  up: [0, 1, 0],
  pivot: [1, 0, 0],
  pitch: [-150, 5],
  fields: {
    infrared: { wide: 4, narrow: 1 },
    television: { wide: 3.5, narrow: 1 },
  },
  hidden: {
    step: 5,
    clean: every([[20, 90]] as const),
    laden: every([[-10, 90]] as const),
  },
}
// a jet flying north, level, 3 km up; roll in radians, right wing down
function jet(change: Partial<Own> & { roll?: number } = {}): Own {
  const { roll = 0, ...rest } = change,
    s = Math.sin(roll),
    c = Math.cos(roll)
  return {
    position: { x: 0, y: 3000, z: 0 },
    forward: { x: 0, y: 0, z: -1 },
    up: { x: s, y: c, z: 0 },
    right: { x: c, y: -s, z: 0 },
    laden: false,
    switch: 'on',
    shut: false,
    laser: 'safe',
    trigger: false,
    ...rest,
  }
}
// flat ground at sea level, with whatever stands on it
function ground(
  things: Thing[] = [],
  clear: World['clear'] = () => true
): World {
  return {
    things,
    clear,
    meet: (from, toward) =>
      toward.y >= 0
        ? null
        : {
            x: from.x - (toward.x * from.y) / toward.y,
            y: 0,
            z: from.z - (toward.z * from.y) / toward.y,
          },
  }
}
const target: Vector = { x: 0, y: 0, z: -6000 }
const apart = (a: Vector, b: Vector): number =>
  Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)
// a pod warmed up and turned to the target
function ready(world = ground(), own = jet()): Pod {
  const pod = fresh()
  slave(pod, { place: target })
  step(pod, sight, own, world, WARM)
  for (let i = 0; i < 100; i++) step(pod, sight, own, world, 0.05)
  return pod
}
const truck = (change: Partial<Thing> = {}): Thing => ({
  id: 'truck',
  position: { ...target },
  velocity: { x: 10, y: 0, z: 0 },
  size: 5,
  ...change,
})

describe('the targeting pod', () => {
  it('warms up before it works, and stands by on its switch', () => {
    const pod = fresh(),
      world = ground()
    step(pod, sight, jet({ switch: 'off' }), world, 100)
    expect(pod.power).toBe('off')
    step(pod, sight, jet({ switch: 'standby' }), world, WARM / 2)
    expect(pod.power).toBe('warming')
    step(pod, sight, jet({ switch: 'standby' }), world, WARM / 2)
    expect(pod.power).toBe('standby')
    step(pod, sight, jet(), world, 0.1)
    expect(pod.power).toBe('operating')
    step(pod, sight, jet({ switch: 'off' }), world, 0.1)
    step(pod, sight, jet(), world, 0.1)
    expect(pod.power).toBe('warming')
  })

  it('shows nothing until something sends it somewhere, nor while its head is shut in', () => {
    const pod = fresh(),
      world = ground()
    step(pod, sight, jet(), world, WARM)
    expect(looks(pod)).toBe(false)
    expect(mark(pod)).toBeNull()
    slave(pod, { place: target })
    step(pod, sight, jet(), world, 0.1)
    expect(looks(pod)).toBe(true)
    step(pod, sight, jet({ shut: true }), world, 0.1)
    expect(looks(pod)).toBe(false)
    expect(pod.range).toBeNull()
  })

  it('sees as wide as its camera, its field and its zoom make it', () => {
    const pod = ready(),
      world = ground(),
      wide = () => {
        step(pod, sight, jet(), world, 0.01)
        return pod.field / D
      }
    expect(wide()).toBeCloseTo(4)
    sense(pod, 'television')
    expect(wide()).toBeCloseTo(3.5)
    field(pod, true)
    expect(wide()).toBeCloseTo(1)
    zoom(pod, 2)
    expect(wide()).toBeCloseTo(0.5)
    zoom(pod, 9)
    expect(wide()).toBeCloseTo(0.5)
  })

  it('turns to what it follows no faster than its head can', () => {
    const pod = fresh(),
      world = ground()
    slave(pod, { toward: { x: 1, y: 0, z: 0 } }) // off the right wing
    step(pod, sight, jet(), world, WARM - 0.5)
    step(pod, sight, jet(), world, 0.5)
    expect(pod.bearing).toBeCloseTo(TURN * 0.5)
    for (let i = 0; i < 40; i++) step(pod, sight, jet(), world, 0.05)
    expect(pod.bearing).toBeCloseTo(90 * D)
  })

  it('gives the place under its cross and the range to it, from its own eye', () => {
    const pod = ready()
    expect(apart(mark(pod)!, target)).toBeLessThan(0.01)
    expect(pod.eye).toEqual({ x: 0, y: 2999, z: -3 })
    expect(pod.range).toBeCloseTo(Math.hypot(2999, 5997), 3)
    expect(pod.bearing).toBeCloseTo(0)
    expect(pod.elevation).toBeCloseTo(-Math.atan2(2999, 5997))
  })

  it('keeps to the ground it looks at as the jet flies on and rolls', () => {
    const pod = ready(),
      world = ground()
    expect(hold(pod, 'area', world)).toBe(true)
    for (let i = 0; i < 100; i++)
      step(
        pod,
        sight,
        jet({ position: { x: i * 5, y: 3000, z: -i * 10 }, roll: i * 0.3 * D }),
        world,
        0.05
      )
    expect(apart(pod.place!, target)).toBeLessThan(0.01)
    expect(pod.look!.x * (target.x - pod.eye.x)).toBeGreaterThan(0)
    expect(apart(world.meet(pod.eye, pod.look!)!, target)).toBeLessThan(0.1)
  })

  it('leaves what it follows when the control moves it, and then keeps to the ground there', () => {
    const pod = ready(),
      world = ground()
    slew(pod, 1, 0)
    for (let i = 0; i < 20; i++) step(pod, sight, jet(), world, 0.05)
    slew(pod, 0, 0)
    expect(pod.hold).toBe('place')
    const place = mark(pod)!
    expect(place.x).toBeGreaterThan(100) // to the right, which is east
    for (let i = 0; i < 20; i++)
      step(
        pod,
        sight,
        jet({ position: { x: 0, y: 3000, z: -i * 10 } }),
        world,
        0.05
      )
    expect(apart(mark(pod)!, place)).toBeLessThan(0.01)
  })

  it('moves the picture up as well as across, and slower in the narrow field', () => {
    const moved = (narrow: boolean) => {
      const pod = ready(),
        world = ground()
      field(pod, narrow)
      step(pod, sight, jet(), world, 0.01)
      slew(pod, 0, 1)
      for (let i = 0; i < 20; i++) step(pod, sight, jet(), world, 0.05)
      return pod.elevation + Math.atan2(2999, 5997)
    }
    expect(moved(false)).toBeGreaterThan(1 * D)
    expect(moved(false) / moved(true)).toBeCloseTo(4, 1)
  })

  it('takes the thing nearest its cross and follows it, its box the size it looks', () => {
    const one = truck(),
      other = truck({ id: 'other', position: { x: 60, y: 0, z: -6000 } }),
      world = ground([other, one]),
      pod = ready(world)
    field(pod, true)
    expect(hold(pod, 'point', world)).toBe(true)
    expect(pod.held).toBe('truck')
    for (let i = 0; i < 100; i++) {
      one.position.x += 0.5
      step(pod, sight, jet(), world, 0.05)
    }
    expect(pod.place!.x).toBeCloseTo(50)
    expect(pod.half!.x).toBeCloseTo(
      Math.tan(Math.atan2(5, pod.range!)) / Math.tan(0.5 * D),
      3
    )
  })

  it('has nothing to hold where nothing is near its cross, or the thing is behind something', () => {
    const pod = ready()
    expect(
      hold(
        pod,
        'point',
        ground([truck({ position: { x: 400, y: 0, z: -6000 } })])
      )
    ).toBe(false)
    expect(
      hold(
        pod,
        'point',
        ground([truck()], () => false)
      )
    ).toBe(false)
    expect(pod.hold).toBe('slave')
  })

  it('goes on as the thing was moving when it is hidden, and takes it up again', () => {
    const one = truck(),
      hides = { now: false },
      world = ground([one], () => !hides.now),
      pod = ready(world)
    hold(pod, 'point', world)
    const drive = (steps: number) => {
      for (let i = 0; i < steps; i++) {
        one.position.x += 0.5
        step(pod, sight, jet(), world, 0.05)
      }
    }
    drive(10)
    hides.now = true
    one.velocity.x = 0 // unseen, so the pod cannot know
    drive(40)
    expect(pod.coasting).toBe(true)
    expect(pod.place!.x).toBeCloseTo(25)
    hides.now = false
    drive(1)
    expect(pod.coasting).toBe(false)
    expect(pod.place!.x).toBeCloseTo(one.position.x)
  })

  it('does not take up a thing that shows again far from where it looks', () => {
    const one = truck(),
      hides = { now: false },
      world = ground([one], () => !hides.now),
      pod = ready(world)
    hold(pod, 'point', world)
    step(pod, sight, jet(), world, 0.05)
    hides.now = true
    step(pod, sight, jet(), world, 0.05)
    one.position.x = -900
    hides.now = false
    step(pod, sight, jet(), world, 0.05)
    expect(pod.coasting).toBe(true)
  })

  it('cannot see through the jet, whose stores hide more, nor past its head’s reach', () => {
    expect(hidden(sight, false, 0, 15 * D)).toBe(false)
    expect(hidden(sight, false, 0, 25 * D)).toBe(true)
    expect(hidden(sight, true, 0, 0)).toBe(true)
    expect(hidden(sight, false, 180 * D, 0)).toBe(true) // dead astern, 180 degrees off its nose
    expect(hidden(sight, false, 180 * D, -45 * D)).toBe(false)
    expect(hidden(sight, false, -5 * D, -20 * D)).toBe(false)
    const one = {
      ...sight,
      hidden: {
        ...sight.hidden,
        clean: every<[number, number][]>([]).map((_, i) =>
          i === 71 ? ([[-90, 90]] as [number, number][]) : []
        ),
      },
    }
    expect(hidden(one, false, -5 * D, -20 * D)).toBe(true) // the list for 5 degrees left is the last
    expect(hidden(one, false, 5 * D, -20 * D)).toBe(false)
  })

  it('marks nothing while the jet is in its way, and keeps to its place meanwhile', () => {
    const pod = ready(),
      world = ground()
    hold(pod, 'area', world)
    step(pod, sight, jet({ roll: 180 * D }), world, 0.05)
    expect(pod.masked).toBe(true)
    expect(mark(pod)).toBeNull()
    step(pod, sight, jet({ roll: 180 * D }), world, 0.05)
    expect(pod.coasting).toBe(true)
    step(pod, sight, jet(), world, 0.05)
    step(pod, sight, jet(), world, 0.05)
    expect(pod.coasting).toBe(false)
    expect(apart(mark(pod)!, target)).toBeLessThan(0.01)
  })

  it('has its range from the laser only while that fires, armed and unmasked', () => {
    const pod = ready(),
      world = ground(),
      fires = (change: Parameters<typeof jet>[0]) => {
        step(pod, sight, jet(change), world, 0.01)
        return [pod.laser.firing, pod.measured]
      }
    expect(fires({ trigger: true })).toEqual([false, false])
    expect(fires({ laser: 'armed' })).toEqual([false, false])
    expect(fires({ laser: 'armed', trigger: true })).toEqual([true, true])
    expect(fires({ laser: 'training', trigger: true })).toEqual([true, true])
    expect(fires({ laser: 'armed', trigger: true, roll: 180 * D })).toEqual([
      false,
      false,
    ])
  })

  it('keeps its picture upright, and says which way north lies on it', () => {
    const pod = ready()
    expect(pod.north).toBeCloseTo(0)
    for (const roll of [0, 40 * D, -70 * D]) {
      step(pod, sight, jet({ roll }), ground(), 0.01)
      expect(pod.crown.y).toBeGreaterThan(0.8)
      expect(pod.north).toBeCloseTo(0, 1)
    }
    const east = fresh()
    slave(east, { place: { x: 6000, y: 0, z: 0 } })
    step(east, sight, jet(), ground(), WARM)
    for (let i = 0; i < 60; i++) step(east, sight, jet(), ground(), 0.05)
    expect(east.north).toBeCloseTo(-90 * D, 1) // looking east, north is to the left
  })

  it('looks straight down without its picture spinning', () => {
    const pod = fresh()
    slave(pod, { place: { x: 0, y: 0, z: -3 } })
    step(pod, sight, jet(), ground(), WARM)
    for (let i = 0; i < 60; i++) step(pod, sight, jet(), ground(), 0.05)
    expect(pod.look!.y).toBeCloseTo(-1)
    expect(pod.crown.z).toBeCloseTo(-1) // its top the way the jet goes
  })
})

describe('a line of sight against a building', () => {
  const box = [[-10, -110], [10, -110], [10, -90], [-10, -90]] // 20 m square, 100 m to the north
  const north = { x: 0, y: 0, z: -1 }
  it('stops at its wall, below its top', () => {
    expect(prism({ x: 0, y: 5, z: 0 }, north, box, 12, 1000)).toBeCloseTo(90)
    expect(prism({ x: 0, y: 15, z: 0 }, north, box, 12, 1000)).toBeNull() // over it
    expect(prism({ x: 30, y: 5, z: 0 }, north, box, 12, 1000)).toBeNull() // beside it
    expect(prism({ x: 0, y: 5, z: 0 }, { x: 0, y: 0, z: 1 }, box, 12, 1000)).toBeNull() // behind
    expect(prism({ x: 0, y: 5, z: 0 }, north, box, 12, 80)).toBeNull() // past the reach
  })
  it('stops at its roof from above', () => {
    const down = { x: 0, y: -1, z: 0 }
    expect(prism({ x: 0, y: 112, z: -100 }, down, box, 12, 1000)).toBeCloseTo(100)
    expect(prism({ x: 0, y: 112, z: -80 }, down, box, 12, 1000)).toBeNull()
    const slant = { x: 0, y: -Math.SQRT1_2, z: -Math.SQRT1_2 }
    expect(prism({ x: 0, y: 112, z: 0 }, slant, box, 12, 1000)).toBeCloseTo(100 * Math.SQRT2)
  })
})

// The laser code pairs a spot with the weapons allowed to take it: a weapon
// takes light from its own pilot, or from any wingman holding one on the code it
// left the jet on. Both halves of the game check the same rule, so this must
// agree with world battle.Codes exactly - a code one side takes and the other
// refuses would pair a weapon here and not on the server, and the browser's copy
// would then fly a path the server never flies.
describe('a laser code', () => {
  it('is four digits, the first a 1 and the rest 1 to 8, since the sets read them as octal', () => {
    expect(coded(CODE)).toBe(true)
    expect(coded(1111)).toBe(true) // the lowest
    expect(coded(1788)).toBe(true) // the highest
    expect(coded(1234)).toBe(true)
  })
  it('is not a code with a zero or a nine in it, nor one outside the four digits', () => {
    for (const code of [1088, 1608, 1680, 1988, 1698, 1689, 0, 1, 688, 2688, 11688, -1688]) {
      expect(coded(code), `${code}`).toBe(false)
    }
  })
  it('is not anything that is not a whole number at all, which is how a bad event arrives', () => {
    for (const code of [1688.5, NaN, Infinity, -Infinity, '1688', null, undefined, {}]) {
      expect(coded(code as never), `${String(code)}`).toBe(false)
    }
  })
})
