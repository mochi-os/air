// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import type { Ship } from './ship'
import { type Seen, shadowless, step, still, turning } from './works'

const TURN = 2 * Math.PI
const degrees = (v: number) => (v * Math.PI) / 180
const laid = (drive: string) => ({
  motion: 'rotate',
  axis: [0, 1, 0],
  drive,
  keys: [
    [-35, degrees(-35)],
    [35, degrees(35)],
  ],
})
// A destroyer 180 m long with two radars, one a sort that turns inside its dome, two propellers turning
// opposite ways, a rudder, a fin, and a gun and a door that are nothing of this
const ship = {
  length: 180,
  radars: [
    { name: 'radar_mast', turn: 'radar_mast_turn', rate: -24 },
    { name: 'radar_dome', turn: null, rate: 10 },
  ],
  joints: {
    radar_mast_turn: {
      motion: 'rotate',
      axis: [0, 1, 0],
      drive: 'turns made, without end',
      keys: [
        [0, 0],
        [1, -TURN],
      ],
      rate: -24,
    },
    propeller_port_turn: {
      motion: 'rotate',
      axis: [1, 0, 0],
      drive: 'turns made, without end',
      keys: [
        [0, 0],
        [1, -TURN],
      ],
      rate: 120,
    },
    propeller_starboard_turn: {
      motion: 'rotate',
      axis: [1, 0, 0],
      drive: 'turns made, without end',
      keys: [
        [0, 0],
        [1, TURN],
      ],
      rate: 120,
    },
    rudder_port: {
      ...laid('degrees from midships, positive turns her to port'),
      pace: 3,
    },
    stabiliser_port: {
      ...laid('degrees from rest, positive rolls her to starboard'),
      pace: 10,
    },
    gun_train: laid('degrees from rest, positive to port'),
    hangar_door: {
      motion: 'scale',
      axis: [0, 1, 0],
      drive: 'opened, 0 to 1',
      keys: [
        [0, 1],
        [1, 0.1],
      ],
    },
  },
} as unknown as Ship & { length: number }

// a ship steaming at a speed, m/s, and turning to port, radians a second, from a time, seen every frame for some seconds
function sail(o: {
  speed?: number
  turn?: number
  from?: number
  seconds?: number
  works?: ReturnType<typeof still>
  dead?: boolean
  out?: string[]
  step?: number
}) {
  const {
    speed = 0,
    turn = 0,
    from = 100,
    seconds = 20,
    works = still(),
    dead,
    out,
    step: each = 1 / 60,
  } = o
  const at: Seen = { time: from, x: 5000, z: -3000, heading: 3 }
  let values = {} as Record<string, number>
  let most = 0
  for (let k = 0; k <= Math.round(seconds / each); k++) {
    const was = values.rudder_port
    values = step(ship, works, { ...at }, dead, out)
    if (was !== undefined)
      most = Math.max(most, Math.abs(values.rudder_port - was))
    at.time = from + (k + 1) * each
    at.heading += turn * each
    at.x += Math.cos(at.heading) * speed * each
    at.z -= Math.sin(at.heading) * speed * each
  }
  return { works, values, most }
}

describe('step', () => {
  it('has a radar look the same way for everyone at one time, whenever they came and however time ran', () => {
    const value = sail({ from: 100, seconds: 21 }).values.radar_mast_turn
    expect(value).toBeCloseTo(-TURN * (((121 * 24) / 60) % 1), 6)
    expect(sail({ from: 119, seconds: 2 }).values.radar_mast_turn).toBeCloseTo(
      value,
      6
    )
    const works = sail({ from: 300, seconds: 5 }).works // a replay wound back
    expect(
      sail({ from: 119, seconds: 2, works }).values.radar_mast_turn
    ).toBeCloseTo(value, 6)
  })

  it('turns her propellers with her speed, each its own way, and not when she lies still', () => {
    const turns = (speed: number) => {
      const works = sail({ speed, seconds: 2 }).works
      const was = works.turned.propeller_port_turn
      step(ship, works, { ...works.seen!, time: works.time! + 0.05 })
      return ((works.turned.propeller_port_turn - was + 1) % 1) / 0.05
    }
    expect(turns(15.4)).toBeCloseTo(2, 2) // 120 turns a minute at 30 kt
    expect(turns(7.7)).toBeCloseTo(1, 2)
    expect(turns(0)).toBeCloseTo(0, 6)
    const { values } = sail({ speed: 10 })
    expect(values.propeller_port_turn).toBeLessThan(0)
    expect(values.propeller_starboard_turn).toBeCloseTo(
      -values.propeller_port_turn,
      6
    )
  })

  it('lays her rudder to the side she turns to, by how tight she turns, and at its own pace', () => {
    const port = sail({ speed: 14, turn: 14 / 700 }) // round a circle of 700 m
    expect(port.values.rudder_port).toBeCloseTo(
      degrees((35 * 2 * 180) / 700),
      2
    )
    expect(port.most).toBeLessThanOrEqual(degrees(3 / 60) + 1e-9)
    expect(sail({ speed: 14, turn: -14 / 700 }).values.rudder_port).toBeCloseTo(
      -port.values.rudder_port,
      3
    )
    expect(sail({ speed: 14, turn: 14 / 90 }).values.rudder_port).toBeCloseTo(
      degrees(35),
      6
    ) // hard over, and no further
    expect(sail({ speed: 14 }).values.rudder_port).toBeCloseTo(0, 6)
    expect(
      sail({ speed: 14, seconds: 20, works: port.works, from: 125 }).values
        .rudder_port
    ).toBeCloseTo(0, 6)
  })

  it('works her fins against the sea while she steams', () => {
    const works = still()
    const swing = Array.from(
      { length: 60 },
      (_, k) =>
        sail({ speed: 15, from: 100 + k, seconds: 1, works }).values
          .stabiliser_port
    )
    expect(Math.max(...swing)).toBeGreaterThan(degrees(4))
    expect(Math.min(...swing)).toBeLessThan(degrees(-4))
    expect(Math.max(...swing.map(Math.abs))).toBeLessThan(degrees(9.1))
    expect(Math.abs(sail({ speed: 0 }).values.stabiliser_port)).toBeCloseTo(
      0,
      6
    )
  })

  it('stops what is broken or without power where it stood', () => {
    const { works, values } = sail({ speed: 14, turn: 14 / 700 })
    const held = sail({
      speed: 14,
      from: 120.1,
      works,
      out: ['radar_mast', 'steering'],
    }).values
    expect(held.radar_mast_turn).toBe(values.radar_mast_turn)
    expect(held.rudder_port).toBe(values.rudder_port)
    expect(
      sail({ speed: 0, from: 141, works, dead: true }).values.radar_mast_turn
    ).toBe(values.radar_mast_turn)
    expect(
      sail({ from: 162, works, out: ['radar_dome'] }).values.radar_mast_turn
    ).not.toBe(values.radar_mast_turn)
  })

  it('takes a jump in a replay for no speed of hers', () => {
    const { works } = sail({ speed: 14 })
    for (const time of [900, 20]) {
      step(ship, works, { time, x: 90000, z: 0, heading: 0 })
      expect(works.speed).toBeCloseTo(14, 1)
    }
    step(ship, works, { time: 21, x: 90008, z: 0, heading: 0 })
    expect(works.speed).toBeCloseTo(8, 6)
  })

  it('moves nothing else of hers', () => {
    expect(Object.keys(sail({ speed: 14 }).values).sort()).toEqual([
      'propeller_port_turn',
      'propeller_starboard_turn',
      'radar_mast_turn',
      'rudder_port',
      'stabiliser_port',
    ])
    expect(turning(ship).sort()).toEqual([
      'propeller_port_turn',
      'propeller_starboard_turn',
      'radar_mast_turn',
    ])
    expect(shadowless(ship)).toHaveLength(5)
    expect(
      step({ joints: {}, radars: [] }, still(), {
        time: 0,
        x: 0,
        z: 0,
        heading: 0,
      })
    ).toEqual({})
  })
})

// engine.ts cannot be imported (WebGL at module scope)
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ??
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
describe('in the game', () => {
  it('is done each frame for every ship drawn in full, on the clock of the flight or its replay, and never has her shadow drawn again', () => {
    expect(source).toContain('ships_each(ship_works);')
    expect(source).toMatch(
      /function ship_works\(b\)\{ if\(!carrier_model\?\.visible\|\|carrier_far\?\.far\|\|/
    )
    expect(source).toContain(
      'time:playback?playback_clock:carrier_time, x:CARRIER.x'
    )
    expect(source).toMatch(
      /for\(const name of works_shadowless\(SHIP\)\) grp\.getObjectByName\(name\)\?\.traverse\(o=>\{ o\.userData\.shadowless=true; \}\);/
    )
    expect(source).toContain(
      'if(o.userData.shadowless){ d.now.fill(0,k,k+=16); continue; }'
    )
  })
})
