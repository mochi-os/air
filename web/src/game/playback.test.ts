// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { acmi, metres, position, type Recorded, type Sample, SPLASH_KIND, WRECK_KIND } from './acmi'
import { between, EARTH, HOME, point, vector } from './earth'
import { deaths, items, number, parse, type Playback, type Pose, released, scene as world } from './playback'

// The tests lay their jets on Midway's chart, and a recording keeps the world frame, Earth-centred:
// outward carries a chart point into it as the engine does before writing, inward back as a replay does.
const outward = between(HOME, EARTH), inward = between(EARTH, HOME)
const scene = (p: Playback, time: number): Pose[] =>
  world(p, time).map((pose) => {
    const at = point(inward, pose), v = vector(inward, { x: pose.vx, y: pose.vy, z: pose.vz })
    return { ...pose, x: at.x, y: at.y, z: at.z, vx: v.x, vy: v.y, vz: v.z }
  })

// Recordings are made by the recorder's own writer, so a change on either side
// that parts them fails here.
const jet = (over: Partial<Recorded> = {}): Recorded => ({
  id: 1,
  x: 0,
  y: 500,
  z: 0,
  roll: 0,
  pitch: 0,
  yaw: 90,
  name: 'FA-18C',
  label: 'Viper',
  colour: 'Blue',
  kind: 'Air+FixedWing',
  ...over,
})
const record = (samples: Sample[], match?: Record<string, string>) =>
  acmi(
    samples.map((sample) => ({ ...sample, objects: sample.objects.map((o) => ({ ...o, ...point(outward, o) })) })),
    new Date('2026-09-25T10:00:00Z'),
    'Mochi Air: flight',
    match
  )

describe('metres', () => {
  it('is position undone', () => {
    for (const [x, z] of [
      [0, 0],
      [12345.6, -9876.5],
      [-120000, 80000],
    ]) {
      const p = position(point(outward, { x, y: 1000, z }))
      const back = point(inward, metres(p.longitude, p.latitude, p.altitude, true))
      expect(back.x).toBeCloseTo(x, 6)
      expect(back.y).toBeCloseTo(1000, 6)
      expect(back.z).toBeCloseTo(z, 6)
    }
  })
})

describe('parse', () => {
  it('reads back every sample where the recorder wrote it, and the header', () => {
    const text = record(
      [
        {
          time: 0,
          objects: [
            jet({ x: 1000, y: 300, z: -2000, roll: -10, pitch: 5, yaw: 70 }),
          ],
        },
        {
          time: 0.1,
          objects: [
            jet({ x: 1008, y: 301, z: -2003, roll: -12, pitch: 5.5, yaw: 71 }),
          ],
        },
      ],
      { start: 'case1', tod: 'dusk' }
    )
    const p = parse(text)
    expect(p.times).toEqual([0, 0.1])
    expect(p.duration).toBeCloseTo(0.1, 6)
    expect(p.own).toBe(1)
    expect(p.information.Match_start).toBe('case1')
    expect(p.information.Match_tod).toBe('dusk')
    expect(p.information.Title).toBe('Mochi Air: flight')
    const [pose] = scene(p, 0)
    // Seven decimal places of a degree is about a centimetre; altitude and the angles are written to 0.1.
    expect(pose.x).toBeCloseTo(1000, 1)
    expect(pose.z).toBeCloseTo(-2000, 1)
    expect(pose.y).toBeCloseTo(300, 1)
    expect(pose.roll).toBeCloseTo(-10, 1)
    expect(pose.pitch).toBeCloseTo(5, 1)
    expect(pose.yaw).toBeCloseTo(70, 1)
    expect(pose.properties.Name).toBe('FA-18C')
    expect(pose.properties.Pilot).toBe('Viper')
  })

  // A backslash escapes the character after it, in this reader and in
  // TacView's. A multiplayer callsign ending in one escaped the comma after it,
  // and the pilot's colour vanished into his name in every recording of the
  // match.
  it("keeps a callsign's trailing backslash out of the property after it", () => {
    const p = parse(record([{ time: 0, objects: [jet({ label: 'x\\' })] }]))
    const [pose] = scene(p, 0)
    expect(pose.properties.Pilot).toBe('x\\')
    expect(pose.properties.Color).toBe('Blue')
    expect(pose.properties.Type).toBe('Air+FixedWing')
  })

  it('reads a header value back as it was written, backslash and all', () => {
    const p = parse(
      record([{ time: 0, objects: [jet()] }], { world: 'Back\\slash \\' })
    )
    expect(p.information.Match_world).toBe('Back\\slash \\')
    expect(p.information.Title).toBe('Mochi Air: flight')
  })

  it('reads every text back exactly as it was written, whatever it holds', () => {
    const p = parse(
      record(
        [{ time: 0, objects: [jet({ label: 'a\\b\\\\c\\', data: { radio: ['x\\y, z; \\w'] } })] }],
        { world: 'C:\\maps\\\\midway' }
      )
    )
    const [pose] = scene(p, 0)
    expect(pose.properties.Pilot).toBe('a\\b\\\\c\\')
    expect(p.information.Match_world).toBe('C:\\maps\\\\midway')
    expect(items(p.tracks.get(1)!.frames[0].properties.Radio)).toEqual(['x\\y, z; \\w'])
  })

  // Before the writer escaped its backslashes it wrote them single, and the
  // three sequences it now writes are the only ones a replay reads as escapes.
  it('keeps the lone backslashes of a recording written before the escaping', () => {
    const now = record([{ time: 0, objects: [jet()] }], { world: 'w' })
    for (const written of ['0,Title=Mochi Air: flight\n', '0,Match_world=w\n', ',Pilot=Viper,'])
      expect(now).toContain(written)
    const old = now
      .replace('0,Title=Mochi Air: flight\n', '0,Title=C:\\Users\\flight\n')
      .replace('0,Match_world=w\n', '0,Match_world=\\\\host\\share\n')
      .replace(',Pilot=Viper,', ',Pilot=Vi\\per,')
    const p = parse(old)
    expect(p.information.Title).toBe('C:\\Users\\flight')
    expect(p.information.Match_world).toBe('\\host\\share') // a doubled one reads as the escape it is today
    expect(scene(p, 0)[0].properties.Pilot).toBe('Vi\\per')
  })

  it('carries a property the writer suppressed forward to the samples that did not repeat it', () => {
    const data = { gear: 0, flaps: 2, trim: 0, hook: 1 }
    const text = record(
      [0, 0.1, 0.2, 0.3].map((time) => ({ time, objects: [jet({ data })] }))
    )
    // Written once, on the first sample.
    expect(text.match(/Gear=/g)?.length).toBe(1)
    expect(text.match(/Hook=1/g)?.length).toBe(1)
    const p = parse(text)
    const [late] = scene(p, 0.3)
    expect(number(late.properties, 'Gear', 1)).toBe(0)
    expect(number(late.properties, 'Flaps', 0)).toBe(2)
    expect(number(late.properties, 'Hook', 0)).toBe(1)
  })

  it('reads the sensor picture as the recorder writes it, whole: a lock or a box left out has gone', () => {
    const sensed = [
      { radar: 'stt', lock: 0x1b, target: 0x1b },
      { radar: 'stt', lock: 0x1b, target: 0x1b }, // unchanged: not written
      { radar: 'rws', target: 0x1b }, // the lock dropped, the box held
      { radar: 'rws' }, // the box gone
      { radar: 'rws' },
    ]
    const text = record(sensed.map((d, i) => ({ time: i / 10, objects: [jet({ data: { gear: 0, ...d } })] })))
    expect(text.match(/Lock=1b/g)?.length).toBe(1) // in hex, as every object reference
    const p = parse(text)
    const at = (time: number) => {
      const [pose] = scene(p, time)
      return [pose.properties.Radar, pose.properties.Lock, pose.properties.Target, pose.properties.Gear]
    }
    expect(at(0.1)).toEqual(['stt', '1b', '1b', '0'])
    expect(at(0.2)).toEqual(['rws', undefined, '1b', '0'])
    expect(at(0.3)).toEqual(['rws', undefined, undefined, '0'])
    expect(at(0.4)).toEqual(['rws', undefined, undefined, '0'])
  })

  it('writes the speed brake only as it moves, and reads it back blended between samples', () => {
    const board = [0, 0, 0.4, 0.8, 1, 1, 1]
    const text = record(
      board.map((speedbrake, k) => ({
        time: k / 10,
        objects: [jet({ data: { speedbrake } })],
      }))
    )
    // Written on the first sample and on each that moved, not while it rests.
    expect(text.match(/SpeedBrake=/g)?.length).toBe(4)
    const p = parse(text)
    const at = (t: number) =>
      number(scene(p, t)[0].properties, 'SpeedBrake', -1)
    expect(at(0.05)).toBe(0)
    expect(at(0.25)).toBeCloseTo(0.6, 5)
    expect(at(0.55)).toBe(1) // carried forward from the sample that last wrote it
  })

  it('writes what shakes the seat only as it changes, and reads it back blended between samples', () => {
    const shaking = [0, 0, 0.4, 0.8, 0.8, 0.8]
    const text = record(shaking.map((buffet, k) => ({ time: k / 10, objects: [jet({ data: { buffet, tremor: buffet / 2 } })] })))
    expect([text.match(/Buffet=/g)?.length, text.match(/Tremor=/g)?.length]).toEqual([3, 3])
    const p = parse(text)
    const at = (channel: string, t: number) => number(scene(p, t)[0].properties, channel, -1)
    expect(at('Buffet', 0.05)).toBe(0)
    expect(at('Buffet', 0.25)).toBeCloseTo(0.6, 5)
    expect(at('Tremor', 0.25)).toBeCloseTo(0.3, 5)
    expect(at('Buffet', 0.45)).toBe(0.8)
    expect(scene(parse(record([{ time: 0, objects: [jet({ data: {} })] }])), 0)[0].properties.Buffet).toBeUndefined()
  })

  it('raises a message on its own sample only, and carries the loadout', () => {
    const stores = JSON.stringify({ '1': { fixture: 'rail', stores: ['9m'] } })
    const p = parse(
      record([
        {
          time: 0,
          objects: [
            jet({
              data: {
                radio: ['#8fd0ff Tower, 701; ready \\ out'],
                notice: ['BINGO FUEL', 'FUEL LO'],
                stores,
              },
            }),
          ],
        },
        {
          time: 0.1,
          objects: [jet({ data: { stores } })],
        },
      ])
    )
    const [first, second] = p.tracks.get(1)!.frames
    expect(items(first.properties.Radio)).toEqual([
      '#8fd0ff Tower, 701; ready \\ out',
    ])
    expect(items(first.properties.Notice)).toEqual(['BINGO FUEL', 'FUEL LO'])
    expect(second.properties.Radio).toBeUndefined()
    expect(second.properties.Notice).toBeUndefined()
    expect(JSON.parse(second.properties.Stores)).toEqual(JSON.parse(stores))
    expect(items(undefined)).toEqual([])
    expect(items('')).toEqual([])
  })

  it('follows the first aircraft when the recording has no own jet', () => {
    const text = record([
      {
        time: 0,
        objects: [
          jet({ id: 0x2c, kind: 'Weapon+Missile', name: 'AIM-9M' }),
          jet({ id: 0x0b, colour: 'Red' }),
        ],
      },
    ])
    expect(parse(text).own).toBe(0x0b)
  })

  it('is empty for text that holds no samples, and skips a line it cannot read', () => {
    expect(parse('').duration).toBe(0)
    expect(scene(parse(''), 3)).toEqual([])
    expect(parse('not a recording\nat all').tracks.size).toBe(0)
    const text = record([{ time: 0, objects: [jet()] }]).replace(
      '#0\n',
      '#0\nzz,T=||\n,,,\n'
    )
    expect(parse(text).tracks.size).toBe(1)
    // A Windows line ending is still a line ending.
    expect(
      parse(
        record([{ time: 0, objects: [jet()] }]).replace(/\n/g, '\r\n')
      ).tracks.get(1)?.frames[0].properties.Name
    ).toBe('FA-18C')
  })
})

describe('scene', () => {
  const two = (a: Partial<Recorded>, b: Partial<Recorded>) =>
    parse(
      record([
        { time: 0, objects: [jet(a)] },
        { time: 0.1, objects: [jet(b)] },
      ])
    )

  it('interpolates between samples, and gives the velocity the samples imply', () => {
    const p = two({ x: 0, y: 100, z: 0 }, { x: 20, y: 101, z: -10 })
    const [pose] = scene(p, 0.05)
    expect(pose.x).toBeCloseTo(10, 1)
    expect(pose.y).toBeCloseTo(100.5, 1)
    expect(pose.z).toBeCloseTo(-5, 1)
    expect(pose.vx).toBeCloseTo(200, 0)
    expect(pose.vy).toBeCloseTo(10, 0)
    expect(pose.vz).toBeCloseTo(-100, 0)
  })

  it('turns through north the short way, for the heading and the bank alike', () => {
    const [pose] = scene(
      two({ yaw: 358, roll: 179 }, { yaw: 2, roll: -179 }),
      0.05
    )
    expect(pose.yaw).toBeCloseTo(0, 0)
    expect(Math.abs(pose.roll)).toBeCloseTo(180, 0)
  })

  it('flies on across the antimeridian, where the old world wrapped', () => {
    const [pose] = scene(two({ x: 249990 }, { x: 250010 }), 0.05)
    expect(pose.x).toBeCloseTo(250000, 1)
    expect(pose.vx).toBeCloseTo(200, 0)
  })

  it('reads a recording from the flat world onto the curved sea at the heights it had', () => {
    // No Earth line: degrees about the point the flat world was projected
    // about (28.2072 N 177.3735 W, where the map's (0, 0) was hung then) at
    // 111,320 m to the degree, the height the flat world's y. 20 km out the
    // sea lies 31 m under the level.
    const text = [
      'FileType=text/acmi/tacview',
      'FileVersion=2.2',
      '0,ReferenceTime=2026-09-25T10:00:00Z',
      '#0',
      `1,T=${-177.3735 + 20000 / (111320 * Math.cos((28.2072 * Math.PI) / 180))}|28.2072|500|0|0|90,Name=FA-18C`,
    ].join('\n')
    const [pose] = scene(parse(text), 0)
    expect(pose.x).toBeCloseTo(20000, -1)
    expect(pose.y).toBeCloseTo(500 - 31.4, 0)
    expect(pose.z).toBeCloseTo(0, -1)
  })

  it('gives a steady velocity through the writer’s rounding, and one that carries across a sample', () => {
    // A 4.73 m/s climb at 70 m/s, sampled at 10 Hz: the writer rounds altitude
    // to a decimetre, so the step between two samples reads 4 or 5 m/s by turns.
    const climb = parse(
      record(
        Array.from({ length: 40 }, (_, k) => ({
          time: k / 10,
          objects: [jet({ x: 70 * (k / 10), y: 300 + 4.73 * (k / 10) })],
        }))
      )
    )
    let previous: number | null = null
    let jump = 0
    for (let t = 0.5; t < 3.4; t += 1 / 60) {
      const [pose] = scene(climb, t)
      expect(pose.vy).toBeGreaterThan(4.53)
      expect(pose.vy).toBeLessThan(4.93)
      expect(pose.vx).toBeCloseTo(70, 0)
      if (previous !== null) jump = Math.max(jump, Math.abs(pose.vy - previous))
      previous = pose.vy
    }
    // Frame to frame the vertical speed moves by hundredths, not the metre a second a raw difference steps by.
    expect(jump).toBeLessThan(0.1)
    // Either side of a sample the velocity is the same.
    const [early] = scene(climb, 1.9999)
    const [late] = scene(climb, 2.0001)
    expect(Math.abs(early.vy - late.vy)).toBeLessThan(0.01)
  })

  it('never fits a velocity across the gap where an object was not recorded', () => {
    const bandit = (x: number) => jet({ id: 2, x, colour: 'Red' })
    const p = parse(
      record([
        { time: 0, objects: [jet(), bandit(0)] },
        { time: 0.1, objects: [jet(), bandit(10)] },
        { time: 0.2, objects: [jet(), bandit(20)] },
        { time: 0.3, objects: [jet()] },
        { time: 0.4, objects: [jet()] },
        { time: 0.5, objects: [jet(), bandit(5000)] },
        { time: 0.6, objects: [jet(), bandit(5010)] },
      ])
    )
    const at = (t: number) => scene(p, t).find((pose) => pose.id === 2)!
    expect(at(0.2).vx).toBeCloseTo(100, 0)
    expect(at(0.5).vx).toBeCloseTo(100, 0)
  })

  it('blends the channels a replay reads as quantities, and leaves a switch where it was', () => {
    const p = parse(
      record([
        {
          time: 0,
          objects: [
            jet({ data: { aoa: 5, beta: -2, yawrate: 10, g: 1, flaps: 0 } }),
          ],
        },
        {
          time: 0.1,
          objects: [
            jet({ data: { aoa: 7, beta: 4, yawrate: 30, g: 2, flaps: 2 } }),
          ],
        },
      ])
    )
    const [pose] = scene(p, 0.05)
    expect(number(pose.properties, 'AOA', 0)).toBeCloseTo(6, 5)
    expect(number(pose.properties, 'Beta', 0)).toBeCloseTo(1, 5)
    expect(number(pose.properties, 'YawRate', 0)).toBeCloseTo(20, 5)
    expect(number(pose.properties, 'G', 0)).toBeCloseTo(1.5, 5)
    expect(number(pose.properties, 'Flaps', -1)).toBe(0)
  })

  it('blends the external tanks, and carries one that held still', () => {
    const p = parse(
      record([
        {
          time: 0,
          objects: [jet({ data: { fuel: 2000, pylon: 1000, centre: 600 } })],
        },
        {
          time: 0.1,
          objects: [jet({ data: { fuel: 1990, pylon: 1000, centre: 580 } })],
        },
      ])
    )
    const [pose] = scene(p, 0.05)
    expect(number(pose.properties, 'FuelWeight', 0)).toBeCloseTo(1995, 5)
    expect(number(pose.properties, 'FuelWeight2', -1)).toBeCloseTo(1000, 5)
    expect(number(pose.properties, 'FuelWeight3', 0)).toBeCloseTo(590, 5)
  })

  it('blends the control surfaces number by number, and the hands on the controls', () => {
    const d = Math.PI / 180
    const p = parse(
      record([
        {
          time: 0,
          objects: [
            jet({
              data: { surfaces: [0, 0, 10 * d, 10 * d, -4 * d, 0], stick: 0 },
            }),
          ],
        },
        {
          time: 0.1,
          objects: [
            jet({
              data: {
                surfaces: [4 * d, 4 * d, 20 * d, 20 * d, 4 * d, 0],
                stick: 0.5,
              },
            }),
          ],
        },
      ])
    )
    const [pose] = scene(p, 0.05)
    expect(pose.properties.Surfaces.split('|').map(Number)).toEqual([
      2, 2, 15, 15, 0, 0,
    ])
    expect(number(pose.properties, 'Stick', -1)).toBeCloseTo(0.25, 5)
  })

  it('shows an object only while it is recorded, and marks its last sample', () => {
    const missile = { id: 0x80, kind: 'Weapon+Missile', name: 'AIM-9M' }
    const p = parse(
      record([
        { time: 0, objects: [jet()] },
        { time: 0.1, objects: [jet(), jet(missile)] },
        { time: 0.2, objects: [jet(), jet({ ...missile, x: 50 })] },
        { time: 0.3, objects: [jet()] },
      ])
    )
    const ids = (t: number) =>
      scene(p, t)
        .map((pose) => pose.id)
        .sort((a, b) => a - b)
    expect(ids(0.05)).toEqual([1])
    expect(ids(0.15)).toEqual([1, 0x80])
    expect(ids(0.25)).toEqual([1, 0x80])
    expect(ids(0.35)).toEqual([1])
    const last = scene(p, 0.2).find((pose) => pose.id === 0x80)!
    expect(last.final).toBe(true)
    // and how long ago it was last seen, until the next sample is without it
    const since = (t: number) => scene(p, t).find((pose) => pose.id === 0x80)!.since
    expect([since(0.15), since(0.2)]).toEqual([0, 0])
    expect(since(0.27)).toBeCloseTo(0.07, 9)
    expect(scene(p, 0.1).find((pose) => pose.id === 0x80)!.final).toBe(false)
    // Past the end the recording holds its last sample.
    expect(scene(p, 9).map((pose) => pose.id)).toEqual([1])
  })

  it("reads a bomb's end back with its fate, and whether it burst in the air on a jet it struck (#44)", () => {
    const bomb = (id: number, aloft: boolean) => jet({ id, kind: 'Weapon+Bomb', name: 'BLU-111', label: '', round: { shooter: 1, fate: 'burst', ...(aloft ? { aloft } : {}) } })
    const p = parse(record([{ time: 0, objects: [jet(), bomb(0x200001, true), bomb(0x200002, false)] }]))
    const end = (id: number) => scene(p, 0).find((pose) => pose.id === id)!.properties
    expect([end(0x200001).Fate, end(0x200001).Aloft]).toEqual(['burst', '1'])
    expect([end(0x200002).Fate, end(0x200002).Aloft]).toEqual(['burst', undefined])
  })

  it('reads how far a falling store stands open between samples, held to its end, and its motor as a switch', () => {
    const bomb = (round: object) => jet({ id: 0x200001, kind: 'Weapon+Bomb', name: 'AGM-88', label: '', round: { shooter: 1, ...round } })
    const p = parse(record([{ open: 0 }, { open: 0.5, motor: true }, { open: 1, motor: false }, { fate: 'burst' }].map((round, k) => ({ time: k / 10, objects: [bomb(round)] }))))
    const read = (time: number) => { const { properties } = scene(p, time)[0]; return [number(properties, 'Open', NaN), properties.Motor] }
    expect([read(0.05), read(0.15), read(0.25), read(0.3)]).toEqual([[0.25, undefined], [0.75, '1'], [1, '0'], [1, '0']])
  })
})

describe('released', () => {
  it('names what one jet let go as bombs after one moment and by another', () => {
    const bomb = (id: number, name: string, shooter: number, kind = 'Weapon+Bomb') => jet({ id, kind, name, label: '', round: { shooter } })
    const one = bomb(0x200001, 'BLU-111', 1), two = bomb(0x200002, 'Zuni', 1), theirs = bomb(0x200003, 'Mk 82', 18), missile = bomb(300, 'AIM-9M', 1, 'Weapon+Missile')
    const p = parse(record([[], [one], [one, two, theirs, missile]].map((falling, k) => ({ time: k / 10, objects: [jet(), jet({ id: 18 }), ...falling] }))))
    expect(released(p, 1, 0, 0.2)).toEqual(['BLU-111', 'Zuni'])
    expect([released(p, 1, 0, 0.1), released(p, 1, 0.1, 0.2), released(p, 1, 0.2, 0.3)]).toEqual([['BLU-111'], ['Zuni'], []])
    expect(released(p, 18, 0, 0.2)).toEqual(['Mk 82'])
  })
})

describe('the deaths in a recording', () => {
  const down = { fate: 'battle', killer: 'VIPER', intact: false }
  // each object's data in each of the samples a tenth of a second apart, null where it is not in one
  const flown = (objects: Record<number, (Recorded['data'] | null)[]>, kind = 'Air+FixedWing') =>
    parse(
      record(
        Array.from({ length: Math.max(...Object.values(objects).map((l) => l.length)) }, (_, k) => ({
          time: k / 10,
          objects: Object.entries(objects).flatMap(([id, lives]) => (lives[k] ? [jet({ id: +id, kind, x: 100 * k, data: lives[k] ?? undefined })] : [])),
        }))
      )
    )
  const told = (p: Playback) => deaths(p).map((d) => [d.id, d.time, d.properties.Fate])

  it('are each aircraft’s every life’s, in the order they happened and where', () => {
    const up = { struck: 0 }
    const p = flown({ 1: [up, up, down, null, null, up, up, { ...down, fate: 'wreck' }], 17: [up, { ...down, fate: 'midair' }, null, up, up, up], 18: [up, up, up, up] })
    expect(told(p)).toEqual([[17, 0.1, 'midair'], [1, 0.2, 'battle'], [1, 0.7, 'wreck']])
    const first = point(inward, deaths(p)[1])
    expect([first.x, first.y, first.z]).toEqual([expect.closeTo(200, 0), expect.closeTo(500, 0), expect.closeTo(0, 0)])
    expect([0.15, 0.25, 0.55].map((t) => scene(p, t).find((o) => o.id === 1)!.over)).toEqual([false, true, false]) // a life's last sample
  })
  // The wreck that claimed a life is written beside its Fate, and goes with
  // it: the pilot's next life is no wreck's doing.
  it('keep the wreck that claimed a life with that life alone', () => {
    const up = { struck: 0 }
    const p = flown({ 1: [up, { ...down, killer: '', wreck: 5 }, null, null, up, up] })
    expect(deaths(p).map((d) => d.properties.Wreck)).toEqual(['5'])
    expect(scene(p, 0.5).find((o) => o.id === 1)!.properties).not.toHaveProperty('Wreck')
  })
  it('are none where the recording does not say one was: a jet that went out of range, or one still flying at the end', () => {
    const up = { struck: 0 }
    expect(told(flown({ 1: [up, up, up], 17: [up, null, up, up] }))).toEqual([])
  })
  it('are no missile’s, wreck’s or splash’s', () => {
    expect(told(flown({ 128: [{ struck: 0 }, { fate: 'fuse' }, null] }, 'Weapon+Missile'))).toEqual([])
    for (const kind of [WRECK_KIND, SPLASH_KIND, 'Sea+Watercraft+AircraftCarrier']) expect(told(flown({ 5: [{ struck: 0 }, { fate: 'shatter' }, null] }, kind))).toEqual([])
  })
})
