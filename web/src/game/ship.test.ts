// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { aim, type Any, type Contract, type Deck, deflectors, followers, foul, glide, HOOK, layout, lit, meatball, missing, raising, read, STATIONS, starts, stations, surface, view } from './ship'

// A small deck: a landing line angled to port, one wire whose pendant runs
// between sheaves 16 m to port and 18 to starboard of where it crosses the
// line, a port elevator in its notch in the deck's edge, a housed lens, the
// catapult's shuttle and blast deflector joints and a hull 30 m across at the
// stern
const contract: Contract = {
  deck: {
    height: 18.27,
    outline: [
      [-100, -30],
      [-62, -30],
      [-60, -20],
      [-40, -20],
      [-38, -30],
      [100, -30],
      [100, 30],
      [-100, 30],
    ],
  },
  catapults: [
    {
      x: 40,
      z: 5,
      heading: 2,
      stroke: 90,
      speed: 100,
      deflector: { x: 30, z: 5, width: 10, depth: 4, heading: 0 },
    },
  ],
  landing: {
    line: [
      [-90, 0],
      [10, -10],
    ],
    wires: [
      {
        number: 1,
        x: 30,
        ends: [
          [-61.6, 18.35, -13.0 - 15.9],
          [-58.0, 18.35, -13.0 + 18.0],
        ],
      },
    ],
    target: 1,
    ramp: -87,
  },
  lens: {
    position: [-20, 18.9, -28],
    facing: [-1, 0, 0],
    cells: 12,
    pitch: 0.165,
    lights: { datum: [], cut: [], waveoff: [] },
    housed: true,
  },
  joints: {
    catapult_1_shuttle: { motion: 'slide', axis: [1, 0, 0], drive: 'the launch', keys: [[0, 0], [1, 90]] },
    catapult_1_deflector: { motion: 'rotate', axis: [0, 0, 1], drive: 'the launch', keys: [[0, 0], [2, 0.87]] },
  },
  elevators: [
    {
      number: 3,
      side: 'port',
      outline: [
        [-60, -20],
        [-40, -20],
        [-38, -30],
        [-62, -30],
      ],
    },
  ],
  texture: { x: [-110, 110], z: [-35, 35] },
  hull: {
    draught: 11.5,
    screws: { lateral: [6, 13], diameter: 6.4 },
    entrance: 13.5,
    waterline: {
      stern: -90,
      stem: 95,
      half: [
        [-90, 15],
        [0, 15],
        [80, 5],
      ],
    },
  },
}

describe('layout', () => {
  const read = layout(contract)

  it('keeps the deck, the catapults and their deflectors, and the end speed a shot is capped at', () => {
    expect(read.deck).toBe(18.27)
    expect(read.catapults[0]).toEqual({
      x: 40,
      z: 5,
      heading: 2,
      stroke: 90,
      speed: 100,
      deflector: { x: 30, z: 5, width: 10, depth: 4, heading: 0 },
    })
  })

  it('finds where each pendant crosses the landing line, and keeps its ends', () => {
    // the line runs z = -(x + 90) / 10; the pendant from (-61.6, -28.9) to (-58, 5)
    const t =
      (-28.9 + (-61.6 + 90) / 10) /
      (-28.9 + (-61.6 + 90) / 10 - (5 + (-58 + 90) / 10))
    expect(read.landing.wires[0]).toBeCloseTo(-61.6 + 3.6 * t, 6)
    expect(read.landing.ends).toEqual([contract.landing.wires[0].ends])
    expect(read.landing.span).toBeCloseTo(Math.hypot(3.6, 33.9), 6)
    expect(read.landing.target).toBe(1)
    expect(read.landing.ramp).toBe(-87) // the ramp stripe's forward edge, where the touchdown verdict's ramp begins
  })

  it('passes the lights, the lens and the parking spot through', () => {
    const lights = {
      centreline: {
        positions: [[-80, 18.27, -1] as [number, number, number]],
        colour: 'white',
        kind: 'recovery',
      },
    }
    const parked = layout({
      ...contract,
      lights,
      parking: { x: -70, z: 20, heading: 0 },
    })
    expect(parked.lights).toEqual(lights)
    expect(parked.lens).toEqual(contract.lens)
    expect(parked.parking).toEqual({ x: -70, z: 20, heading: 0 })
    expect(read.lights).toEqual({})
    expect(read.parking).toBeUndefined()
    expect(read.joints).toEqual(contract.joints)
  })

  // inside: whether a point lies within a plan polygon (even-odd, as the
  // flight core's Aboard reads its deck)
  const inside = ([x, z]: number[], outline: number[][]) => {
    let odd = false
    for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
      const [xi, zi] = outline[i]
      const [xj, zj] = outline[j]
      if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) odd = !odd
    }
    return odd
  }

  it("stands a wheel on the elevator's platform: its notch in the deck's outline closed", () => {
    expect(read.outline).toEqual([
      [-100, -30],
      [-62, -30],
      [-38, -30],
      [100, -30],
      [100, 30],
      [-100, 30],
    ])
    expect(inside([-50, -25], contract.deck.outline)).toBe(false)
    expect(inside([-50, -25], read.outline)).toBe(true)
  })

  it("joins a platform standing out past the deck's edge, and the gaps beside it in its well, whichever way round its corners run", () => {
    const deck: [number, number][] = [
      [-100, -30],
      [100, -30],
      [100, 30],
      [20.3, 30],
      [18, 20],
      [-2, 20],
      [-4.3, 30],
      [-100, 30],
    ]
    const platform: [number, number][] = [
      [-2, 20],
      [18, 20],
      [20, 30.2],
      [-4, 30.2],
    ]
    const joined = [
      [-100, -30],
      [100, -30],
      [100, 30],
      [20.3, 30],
      [20, 30.2],
      [-4, 30.2],
      [-4.3, 30],
      [-100, 30],
    ]
    for (const outline of [platform, [...platform].reverse(), [...platform.slice(2), ...platform.slice(0, 2)]]) {
      const out = surface(deck, [{ number: 2, side: 'starboard', outline }])
      expect(out).toEqual(joined)
      for (const q of [[8, 25], [8, 30.1], [19.9, 29.9], [-3.9, 29.9]]) expect(inside(q, out), `${q}`).toBe(true)
    }
    expect(inside([8, 25], deck)).toBe(false)
    expect(surface(deck, [])).toEqual(deck)
  })

  it('joins every outboard corner of a platform of more than four, wherever the outline begins', () => {
    const deck: [number, number][] = [
      [-100, -30],
      [100, -30],
      [100, 30],
      [20.3, 30],
      [18, 20],
      [-2, 20],
      [-4.3, 30],
      [-100, 30],
    ]
    const platform: [number, number][] = [
      [-2, 20],
      [18, 20],
      [20, 30.2],
      [8, 31],
      [-4, 30.2],
    ]
    const joined = [
      [-100, -30],
      [100, -30],
      [100, 30],
      [20.3, 30],
      [20, 30.2],
      [8, 31],
      [-4, 30.2],
      [-4.3, 30],
      [-100, 30],
    ]
    // the last a platform whose inboard corners are its outline's last and first
    for (const outline of [platform, [...platform].reverse(), [...platform.slice(3), ...platform.slice(0, 3)], [...platform.slice(1), platform[0]]]) {
      expect(surface(deck, [{ number: 2, side: 'starboard', outline }])).toEqual(joined)
      // the outline beginning at the notch's second corner, and ending at its first
      expect(surface([...deck.slice(5), ...deck.slice(0, 5)], [{ number: 2, side: 'starboard', outline }])).toEqual([...joined.slice(7), ...joined.slice(0, 7)])
    }
  })

  it("refuses a platform that does not close a notch in the deck's outline", () => {
    const square: [number, number][] = [
      [-100, -30],
      [100, -30],
      [100, 30],
      [-100, 30],
    ]
    expect(() => layout({ ...contract, deck: { height: 18.27, outline: square } })).toThrow(
      "elevator 3's platform does not close a notch in the deck's outline"
    )
    // its inboard corners both corners of the deck, but not one side of a notch
    const apart: [number, number][] = [
      [-100, -30],
      [-60, -20],
      [-62, -30],
      [-38, -30],
      [-40, -20],
      [100, -30],
      [100, 30],
      [-100, 30],
    ]
    expect(() => surface(apart, contract.elevators)).toThrow("elevator 3's platform")
    // its inboard corners a notch's, but not one side of the platform
    const crossed: [number, number][] = [
      [-60, -20],
      [-38, -30],
      [-40, -20],
      [-62, -30],
    ]
    expect(() => surface(contract.deck.outline, [{ number: 3, side: 'port', outline: crossed }])).toThrow("elevator 3's platform")
    // a corner the platform shares with the deck written differently, the
    // other the deck's first
    const moved = contract.elevators[0].outline.map(([x, z]) => [x, x === -40 ? -20.0001 : z] as [number, number])
    const first = [...contract.deck.outline.slice(2), ...contract.deck.outline.slice(0, 2)]
    expect(surface(first, contract.elevators)).toHaveLength(6)
    expect(() => surface(first, [{ number: 3, side: 'port', outline: moved }])).toThrow("elevator 3's platform")
  })

  it('takes the lens from its position and the elevators by their outboard sides', () => {
    expect(read.ols).toEqual({ x: -20, z: -28 })
    expect(read.elevators).toEqual([{ aft: -62, forward: -38, side: -1 }])
  })

  // The engine draws a ship from its model and this file alone, with no
  // procedural stand-in for a part the file lacks: a file without them is
  // refused where it is read, naming each.
  it('refuses a ship file without its housed lens, its ramp, a wire\'s ends, or a catapult\'s shuttle or deflector joint', () => {
    expect(missing(contract)).toEqual([])
    const { lens: _lens, ...lensless } = contract
    expect(missing(lensless as unknown as Contract)).toEqual(['lens'])
    expect(missing({ ...contract, lens: { ...contract.lens, housed: false } })).toEqual(['lens.housed'])
    const { ramp: _ramp, ...rampless } = contract.landing
    expect(missing({ ...contract, landing: rampless } as unknown as Contract)).toEqual(['landing.ramp'])
    const open = { ...contract, landing: { ...contract.landing, wires: [{ number: 1, x: 30 }] } }
    expect(missing(open as unknown as Contract)).toEqual(['landing.wires[0].ends'])
    expect(missing({ ...contract, joints: {} })).toEqual(['joints.catapult_1_shuttle', 'joints.catapult_1_deflector'])
    expect(() => layout({ ...contract, joints: { catapult_1_shuttle: contract.joints.catapult_1_shuttle } })).toThrow('the ship file lacks joints.catapult_1_deflector')
  })

  it("passes the deck's vehicles through as the core collides with them, and none where the file has none", () => {
    const tractor = {
      kind: 'tractor',
      outline: [
        [38.5, 9.0],
        [41.5, 9.0],
        [41.5, 11.0],
        [38.5, 11.0],
      ] as [number, number][],
      top: 20.6,
    }
    expect(layout({ ...contract, vehicles: [tractor] }).vehicles).toEqual([
      tractor,
    ])
    expect(read.vehicles).toEqual([])
  })

  it('gives the waterline at evenly spaced stations, closing to nothing at the stem', () => {
    const w = read.waterline!
    expect([w.stern, w.stem, w.sides.length]).toEqual([-90, 95, STATIONS])
    expect(w.sides[0]).toEqual([-15, 15])
    expect(w.sides[STATIONS - 1]).toEqual([-0, 0])
    // the station nearest x 80 lies between it and the stem, tapering from 5 to 0
    const step = 185 / (STATIONS - 1)
    const i = Math.ceil((80 + 90) / step)
    const x = -90 + i * step
    expect(w.sides[i][1]).toBeCloseTo((5 * (95 - x)) / 15, 6)
    expect(read.draught).toBe(11.5)
    expect(read.entrance).toBe(13.5)
    expect(read.screws).toEqual({ lateral: [6, 13], diameter: 6.4 })
  })

  it('stands the catapult control stations up by their last key, along their axes, and nothing else', () => {
    const raised = stations({
      catapult_console_bow: { motion: 'slide', axis: [0, 1, 0], drive: '', keys: [[0, 0], [1, 0.72]] },
      catapult_console_waist: { motion: 'slide', axis: [0, 1, 0], drive: '', keys: [[0, 0], [1, 0.67]] },
      catapult_1_shuttle: { motion: 'slide', axis: [1, 0, 0], drive: '', keys: [[0, 0], [1, 90]] },
      catapult_1_deflector: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [1, 0.87]] },
    })
    expect(raised).toEqual({ catapult_console_bow: [0, 0.72, 0], catapult_console_waist: [0, 0.67, 0] })
  })

  it('groups the joints that follow another by the joint they follow, in name order, and lays them out', () => {
    const joints = {
      catapult_1_deflector: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [1, 0.87]] },
      catapult_1_deflector_rod: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [0.87, -0.4]], follows: 'catapult_1_deflector' },
      catapult_1_deflector_crank: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [0.87, 1.2]], follows: 'catapult_1_deflector' },
      catapult_2_deflector_crank: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [0.87, 1.2]], follows: 'catapult_2_deflector' },
      catapult_1_shuttle: { motion: 'slide', axis: [1, 0, 0], drive: '', keys: [[0, 0], [1, 90]] },
    } as Contract['joints']
    const groups = {
      catapult_1_deflector: ['catapult_1_deflector_crank', 'catapult_1_deflector_rod'],
      catapult_2_deflector: ['catapult_2_deflector_crank'],
    }
    expect(followers(joints!)).toEqual(groups)
    expect(layout({ ...contract, joints }).followers).toEqual(groups)
    expect(layout(contract).followers).toEqual({})
  })

  it("poses every blast deflector seconds into its raise, its struts through their keys on its angle, and nothing else", () => {
    const joints = {
      catapult_1_deflector: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [0.5, 0.2], [1.5, 0.8]] },
      catapult_1_deflector_crank: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [0.8, 1.6]], follows: 'catapult_1_deflector' },
      catapult_2_deflector: { motion: 'rotate', axis: [0, 0, 1], drive: '', keys: [[0, 0], [1, 0.8]] },
      catapult_1_shuttle: { motion: 'slide', axis: [1, 0, 0], drive: '', keys: [[0, 0], [1, 90]] },
      catapult_console_bow: { motion: 'slide', axis: [0, 1, 0], drive: '', keys: [[0, 0], [1, 0.72]] },
    } as Contract['joints']
    const ship = layout({ ...contract, joints })
    expect(deflectors(ship, 0)).toEqual({ catapult_1_deflector: 0, catapult_1_deflector_crank: 0, catapult_2_deflector: 0 })
    const half = deflectors(ship, 0.5)
    expect(half.catapult_1_deflector).toBeCloseTo(0.2)
    expect(half.catapult_1_deflector_crank).toBeCloseTo(0.4)   // its keys at the panel's 0.2
    expect(half.catapult_2_deflector).toBeCloseTo(0.4)
    expect(deflectors(ship, 1.5)).toEqual({ catapult_1_deflector: 0.8, catapult_1_deflector_crank: 1.6, catapult_2_deflector: 0.8 })
    expect(raising(ship)).toBe(1.5)   // the slowest deflector's raise, not the shuttle's or the console's travel
    expect(raising(layout(contract))).toBe(2) // the fixture's one deflector
  })
})

describe('meatball', () => {
  // The fixture's one wire is its target: the touchdown where it crosses the
  // landing line. An eye placed along the approach (aft along the line), to
  // its side and up.
  const ship = layout(contract)
  const [aft, forward] = ship.landing.line
  const x = ship.landing.wires[0]
  const z =
    aft[1] + ((forward[1] - aft[1]) * (x - aft[0])) / (forward[0] - aft[0])
  const length = Math.hypot(aft[0] - forward[0], aft[1] - forward[1])
  const a = [(aft[0] - forward[0]) / length, (aft[1] - forward[1]) / length]
  const eye = (
    along: number,
    across: number,
    height: number
  ): [number, number, number] => [
    x + a[0] * along - a[1] * across,
    height,
    z + a[1] * along + a[0] * across,
  ]
  // the jet's height that puts the hook (HOOK under it and aft) a number of
  // degrees off the 3.5° glideslope
  const on = (along: number, off = 0) =>
    ship.deck + HOOK.below + Math.tan(((3.5 + off) * Math.PI) / 180) * (along + HOOK.aft)
  const travel = (12 * 0.165) / 2

  it('centres the ball on the datum for a hook on the glideslope, the datum lit', () => {
    const seen = meatball(ship, eye(800, 0, on(800)))
    expect(seen.lit).toBe(true)
    expect(seen.ball?.height).toBeCloseTo(18.9, 6)
    expect(seen.ball?.low).toBe(false)
  })

  it('takes the ball to the column end at 0.8°, and turns it red past 0.7° low', () => {
    expect(meatball(ship, eye(800, 0, on(800, 0.4))).ball?.height).toBeCloseTo(
      18.9 + travel / 2,
      6
    )
    expect(meatball(ship, eye(800, 0, on(800, 2))).ball?.height).toBeCloseTo(
      18.9 + travel,
      6
    )
    const low = meatball(ship, eye(800, 0, on(800, -0.75))).ball
    expect(low?.low).toBe(true)
    expect(low?.height).toBeCloseTo(18.9 - (travel * 0.75) / 0.8, 6)
    expect(meatball(ship, eye(800, 0, on(800, -0.65))).ball?.low).toBe(false)
  })

  it('lights the datum only in the wedge astern, and shows the ball only on an approach', () => {
    expect(
      meatball(ship, eye(800, 800 * Math.tan((39 * Math.PI) / 180), 200)).lit
    ).toBe(true)
    expect(
      meatball(ship, eye(800, 800 * Math.tan((41 * Math.PI) / 180), 200)).lit
    ).toBe(false)
    expect(meatball(ship, eye(-300, 0, 200))).toEqual({
      lit: false,
      ball: null,
    }) // ahead of the touchdown
    expect(meatball(ship, eye(30, 0, 25)).ball).toBeNull() // within 40 m
    expect(meatball(ship, eye(6000, 0, 400))).toEqual({ lit: true, ball: null }) // past 5 km, inside 7
    expect(meatball(ship, eye(800, 0, ship.deck - 1)).ball).toBeNull() // under the deck
  })
})

// The pilot's lens in the game is drawn by the engine (update_ols), from the
// same rule meatball draws the viewer's by: ship.ts view. engine.ts cannot be
// imported, so the two functions are lifted from its source and run against a
// stand-in lens.
describe("the pilot's lens", () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lift = (name: string) => {
    const start = engine.indexOf(`\nfunction ${name}(`) + 1
    expect(start, name).toBeGreaterThan(0)
    return engine.slice(start, engine.indexOf('\n}\n', start) + 3) // both close on a line of their own
  }
  // shown flies the engine's lens for an eye `along` astern of a touchdown at
  // the origin (the approach from the south), `across` it, `above` the deck
  const shown = (along: number, across: number, above: number, climb = 0, ride?: { below: number; aft: number }) => {
    const points = () => ({ visible: false, geometry: { attributes: { position: { setY(_: number, y: number) { this.y = y }, y: 0, needsUpdate: false }, color: { setXYZ(_: number, _r: number, g: number) { this.g = g }, g: 0, needsUpdate: false } } } })
    const o = { tdx: 0, tdz: 0, apx: 0, apz: 1, dy: 20, datumY: 18.9, travel: 1, datumPts: points(), ballPts: points(), wavePts: points() }
    new Function('carrier_ols', 'ownship', 'ship_glide', 'ship_view', 'hook_ride', 'THREE', 'sim_time', `${lift('ols_dev')}${lift('update_ols')} update_ols({ x: ${across}, y: ${20 + above}, z: ${along} })`)(
      o, { vely: climb, waving: false }, glide, view, () => ride, {}, 0)
    return { lit: o.datumPts.visible, ball: o.ballPts.visible ? o.ballPts.geometry.attributes.position.y - 18.9 : null, red: o.ballPts.geometry.attributes.color.g < 0.5 }
  }
  const on = (along: number, off = 0) => HOOK.below + Math.tan(((3.5 + off) * Math.PI) / 180) * (along + HOOK.aft)
  it('shows what view shows: the wedge at 40° exactly, the ball and its red', () => {
    expect(shown(800, 800 * Math.tan((39.99 * Math.PI) / 180), 200).lit).toBe(true)
    expect(shown(800, 800 * 0.8395, 200).lit, 'past 40°, where a second copy of the rule read 0.84').toBe(false)
    expect(shown(800, 0, on(800)).ball).toBeCloseTo(0, 6)
    expect(shown(800, 0, on(800, 0.4)).ball).toBeCloseTo(0.5, 6)
    expect([shown(800, 0, on(800, -0.75)).red, shown(800, 0, on(800, -0.65)).red]).toEqual([true, false])
    expect(glide(on(800, 0.4), 800)).toBeCloseTo(0.4, 9)
  })
  it("is set for the hook of the jet that flies it, by the aircraft's sheet", () => {
    const { claw } = airframe('f35c')
    const height = claw!.below + Math.tan((3.5 * Math.PI) / 180) * (800 + claw!.aft) // its hook on the slope
    expect(shown(800, 0, height, 0, claw).ball).toBeCloseTo(0, 6)
    expect(Math.abs(shown(800, 0, height).ball!), 'as the F/A-18C it stands off the datum').toBeGreaterThan(0.02)
    expect(engine).toContain('function hook_ride(){ return airframe(own_aircraft()).claw||SHIP_HOOK; }')
    expect(airframe('fa18c').claw, "the F/A-18C's own is HOOK").toBeUndefined()
  })
  it('takes the ball away from a jet climbing off the approach', () => {
    expect(shown(800, 0, on(800), 5).ball).toBeNull()
    expect(shown(800, 0, on(800), 5).lit).toBe(true)
  })
})

describe('HOOK', () => {
  // The hook the wires catch is the flight core's: the points file's pivot
  // and length, hung at a fixed angle below the fuselage, carried by the
  // jet's position at its on-speed pitch of 5° down the slope.
  it("is the flight core's hook point, from the jet's position, on-speed", () => {
    const { pivot, point } = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8')).points.hook
    const core = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/flight/carrier.go', import.meta.url)), 'utf8')
    const hung = core.match(/tip := m\.Airframe\.Hook\.Position\.Add\(Vec3\{X: (-?[\d.]+) \* m\.Airframe\.Hook\.Length, Y: (-?[\d.]+) \* m\.Airframe\.Hook\.Length\}\)/)
    expect(hung, "carrier.go's hook tip").not.toBeNull()
    const length = Math.hypot(point[0] - pivot[0], point[1] - pivot[1], point[2] - pivot[2])
    const x = pivot[0] + Number(hung![1]) * length,
      y = pivot[1] + Number(hung![2]) * length,
      pitch = (5 * Math.PI) / 180
    expect(HOOK.below).toBeCloseTo(-(x * Math.sin(pitch) + y * Math.cos(pitch)), 1)
    expect(HOOK.aft).toBeCloseTo(-(x * Math.cos(pitch) - y * Math.sin(pitch)), 1)
  })
})

describe('lit', () => {
  // The fixture's landing line runs from (-90, 0) to (10, -10): a point a
  // distance along it and across it, to starboard
  const ship = layout(contract)
  const [[ax, az], [bx, bz]] = ship.landing.line
  const length = Math.hypot(bx - ax, bz - az)
  const [ux, uz] = [(bx - ax) / length, (bz - az) / length]
  const at = (along: number, across: number): [number, number] => [
    ax + ux * along - uz * across,
    az + uz * along + ux * across,
  ]
  const deck = (d: Partial<Deck>): Deck => ({
    dark: true,
    closed: false,
    aboard: null,
    ...d,
  })
  const group = (kind: string, colour: string) => ({
    positions: [],
    colour,
    kind,
  })

  it('lights the recovery aids at night while the deck is open, and puts them out when it closes', () => {
    const recovery = group('recovery', 'white')
    expect(lit(recovery, ship, deck({}))).toBe('white')
    expect(lit(recovery, ship, deck({ closed: true }))).toBeNull()
    expect(lit(recovery, ship, deck({ aboard: at(50, 0) }))).toBe('white') // foul only: lit
    expect(lit(recovery, ship, deck({ dark: false }))).toBeNull()
    for (const kind of ['recovery', 'outline', 'navigation', 'flood', 'beacon', 'status'] as const) expect(lit(group(kind, 'red'), ship, deck({ dead: true, aboard: [60, 20] })), kind).toBeNull() // no power, no light
  })

  it('burns the outline and the navigation lights all night, open or closed', () => {
    for (const kind of ['outline', 'navigation']) {
      expect(lit(group(kind, 'blue'), ship, deck({ closed: true }))).toBe(
        'blue'
      )
      expect(lit(group(kind, 'blue'), ship, deck({ dark: false }))).toBeNull()
    }
  })

  it('lights the floods only at night with the jet aboard', () => {
    const flood = group('flood', 'green')
    expect(lit(flood, ship, deck({ aboard: [60, 20] }))).toBe('green')
    expect(lit(flood, ship, deck({}))).toBeNull()
    expect(lit(flood, ship, deck({ dark: false, aboard: [60, 20] }))).toBeNull()
  })

  it('shows the beacons and the status lights green on a clear deck and red on a foul one, by day too', () => {
    for (const kind of ['beacon', 'status']) {
      const signal = group(kind, 'red')
      expect(lit(signal, ship, deck({ dark: false }))).toBe('green')
      expect(lit(signal, ship, deck({ closed: true }))).toBe('red')
      expect(lit(signal, ship, deck({ dark: false, aboard: at(50, 0) }))).toBe(
        'red'
      )
      expect(lit(signal, ship, deck({ aboard: [60, 20] }))).toBe('green') // aboard, off the landing area
    }
  })

  it("fouls the deck with the jet within the landing area's 40 ft of the line, between its ends", () => {
    expect(foul(ship, deck({ aboard: at(50, 12.1) }))).toBe(true)
    expect(foul(ship, deck({ aboard: at(50, -12.1) }))).toBe(true)
    expect(foul(ship, deck({ aboard: at(50, 12.3) }))).toBe(false)
    expect(foul(ship, deck({ aboard: at(1, 0) }))).toBe(true)
    expect(foul(ship, deck({ aboard: at(-1, 0) }))).toBe(false) // aft of the ramp
    expect(foul(ship, deck({ aboard: at(length + 1, 0) }))).toBe(false) // past the line's forward end
    expect(foul(ship, deck({ closed: true }))).toBe(true)
    expect(foul(ship, deck({}))).toBe(false)
  })

  it('lights no group of a kind it does not know', () => {
    expect(lit(group('parking', 'white'), ship, deck({}))).toBeNull()
  })
})

// A deck landed on without wires, as HMS Prince of Wales's file has one: a row
// of light pairs in the runway, 4 m apart, its ends marked by one more each
describe('a deck without wires or catapults', () => {
  const pair = (x: number, limit = false) => [-10, -8].map((z) => ({ ...(limit ? { limit } : {}), position: [x, 20, z] as [number, number, number] }))
  const file: Any = {
    deck: { height: 20, outline: [[-100, -30], [100, -30], [100, 30], [-100, 30]] },
    takeoff: { line: [[-100, -9], [100, -9]], starts: [{ name: 'start_350', x: 20, foot: 40, lip: 80 }, { name: 'start_850', x: -90, foot: 150, lip: 190 }] },
    rolling: { line: [[-100, -9], [60, -9]], angle: 7, aim: [-34, -9], stop: 60, lights: [...pair(-20, true), ...[-24, -28, -32, -36, -40, -44].flatMap((x) => pair(x)), ...pair(-48, true)] },
    lights: { runway: { positions: [...pair(-90), ...pair(-36), ...pair(50)].map((l) => l.position), colour: 'white', kind: 'recovery' } },
    indicators: [{ name: 'indicator_aft', position: [-90, 20, -30], facing: [-1, 0, 0] }],
  }
  const ship = read(file)
  const astern: [number, number, number] = [-2000, 260, -9]
  const deck = (d: Partial<Deck>): Deck => ({ dark: false, closed: false, aboard: null, eye: astern, aim: -34, ...d })
  // where along her a light shows, day or night, for the deck
  const shown = (d: Deck, kind = 'aim') => Object.values(ship.lights).filter((l) => l.kind === kind && lit(l, ship, d)).map((l) => l.positions[0][0]).sort((a, b) => a - b)

  it('starts a jet without a hook at the runs, shortest first, and one with a hook at the catapults', () => {
    expect(starts(ship, false)).toEqual([{ x: 20, z: -9, heading: 0 }, { x: -90, z: -9, heading: 0 }])
    expect(starts(ship, true)).toEqual([])
    const ford = { catapults: [{ x: 48, z: -0.6, heading: 1.6, stroke: 90, speed: 80 }] }
    expect(starts(ford, false)).toBe(ford.catapults) // no run marked on her deck
    const [angled] = starts({ catapults: [], takeoff: { line: [[-100, 0], [100, -200]], starts: [{ name: 'a', x: 0, lip: 100 }] } }, false)
    expect(angled).toEqual({ x: 0, z: -100, heading: 45 }) // to port, as a catapult's
  })

  it('finds where the path down meets a deck that has sunk, risen, trimmed or listed', () => {
    const at = (l: Partial<{ sink: number; trim: number; list: number }>) => aim(file.rolling!, { sink: 0, trim: 0, list: 0, ...l })
    const slope = Math.tan((7 * Math.PI) / 180)
    expect(at({})).toBeCloseTo(-34, 9)
    expect(at({ sink: 1 })).toBeCloseTo(-34 + 1 / slope, 9) // further forward on a deck that has sunk
    expect(at({ sink: -1 })).toBeCloseTo(-34 - 1 / slope, 9)
    for (const l of [{ trim: 0.02 }, { list: 0.05 }, { sink: 2, trim: -0.03, list: -0.04 }]) {
      const x = at(l), { sink = 0, trim = 0, list = 0 } = l as { sink?: number; trim?: number; list?: number }
      expect(-(sink + trim * x + list * -9), JSON.stringify(l)).toBeCloseTo(slope * (-34 - x), 9) // the deck's height there is the path's
    }
  })

  it('lights the pair the path meets, two when it falls between them, and always the ends', () => {
    expect(shown(deck({ aim: -36 }))).toEqual([-48, -36, -20])
    expect(shown(deck({ aim: -35.1 }))).toEqual([-48, -36, -20])
    expect(shown(deck({ aim: -34 }))).toEqual([-48, -36, -32, -20])
    expect(shown(deck({ aim: -32.9 }))).toEqual([-48, -32, -20])
    expect(shown(deck({ aim: 30 }))).toEqual([-48, -24, -20]) // past the row: its last
    expect(shown(deck({ aim: -90 }))).toEqual([-48, -44, -20])
    for (const l of Object.values(ship.lights).filter((l) => l.kind === 'aim')) expect(l.positions).toHaveLength(2)
  })

  it('shows them by day and night to a jet astern, while the deck is open and clear of it', () => {
    expect(shown(deck({ dark: true }))).toEqual(shown(deck({})))
    for (const d of [{ closed: true }, { aboard: [0, 0] as [number, number] }, { dead: true }, { eye: [200, 60, -9] as [number, number, number] }, { eye: [-20000, 900, -9] as [number, number, number] }, { eye: undefined }])
      expect(shown(deck(d)), JSON.stringify(d)).toEqual([])
  })

  it("gives the runway's lights in the row to a takeoff alone, so that only the row guides a landing", () => {
    expect(ship.lights.runway.positions.map((p) => p[0])).toEqual([-90, -90, 50, 50])
    expect(shown(deck({ dark: true }), 'lane')).toEqual([])
    expect(shown(deck({ dark: true, aboard: [0, -9] }), 'lane')).toEqual([-36])
    expect(shown(deck({ aboard: [0, -9] }), 'lane')).toEqual([])
    expect(file.lights!.runway.positions).toHaveLength(6) // the file's own is left as it was
  })

  it("shows a glide path indicator green on its path, amber above and red below, abeam to astern", () => {
    const from = (degrees: number, bearing = 180) => {
      const r = 1000, a = (bearing * Math.PI) / 180
      return lit(ship.lights.indicator_aft, ship, deck({ eye: [-90 + r * Math.cos(a), 20 + r * Math.tan((degrees * Math.PI) / 180), -30 + r * Math.sin(a)] }))
    }
    expect([1, 2.4, 2.6, 3, 3.4, 3.6, 7.9, 8.1].map((d) => from(d))).toEqual(['red', 'red', 'green', 'green', 'green', 'amber', 'amber', null])
    expect([from(3, 95), from(3, -95), from(3, 85), from(3, 0)]).toEqual(['green', 'green', null, null])
  })
})
