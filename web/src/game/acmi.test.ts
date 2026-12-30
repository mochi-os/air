// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import {
  acmi,
  conceal,
  position,
  Recorder,
  MIDWAY,
  type Recorded,
  type Sample,
  stamp,
  channels,
  airspeed,
  rwr_read,
  rwr_text,
  type Heard,
} from './acmi'
import { EARTH, HOME, between, point } from './earth'
import { SHIPS } from './fleet'
import { parse, scene } from './playback'
import { glide, HOOK } from './ship'
import { guidance, identity, written } from './stores'

// engine.ts cannot be imported (WebGL at module scope): the recorder's engine
// half is read from its source, and lift cuts one top-level function out of it.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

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

// chart carries a point of Midway's chart into the world frame, Earth-centred, where a recording is kept.
const chart = (p: { x: number; y: number; z: number }) => point(between(HOME, EARTH), p)

describe('position', () => {
  it('places the chart\'s origin at the map reference, on the sea', () => {
    const p = position(chart({ x: 0, y: 0, z: 0 }))
    expect(p.latitude).toBeCloseTo(MIDWAY.latitude, 9)
    expect(p.longitude).toBeCloseTo(MIDWAY.longitude, 9)
    expect(p.altitude).toBeCloseTo(0, 6)
  })

  it('moves north for -z and east for +x, along the ellipsoid', () => {
    expect(position(chart({ x: 0, y: 0, z: -110880 })).latitude).toBeCloseTo(MIDWAY.latitude + 1, 2) // a degree of latitude at 28 degrees north is 110.86 km
    expect(position(chart({ x: 1000, y: 0, z: 0 })).longitude).toBeGreaterThan(MIDWAY.longitude)
  })

  it('writes the height over the curved sea, not over the frame\'s level', () => {
    expect(position(chart({ x: 100000, y: 0, z: 0 })).altitude).toBeCloseTo(785, -1) // the level of the frame at Midway stands 785 m over the sea 100 km out
    expect(position(chart({ x: 0, y: 6000, z: 0 })).altitude).toBeCloseTo(6000, 6)
  })

  it('crosses the antimeridian into the eastern hemisphere', () => {
    expect(position(chart({ x: -400000, y: 0, z: 0 })).longitude).toBeGreaterThan(176) // Midway lies 2.6 degrees east of the line: 4.1 degrees west of it is 178.5 east
  })
})

describe('acmi', () => {
  it('writes a header TacView accepts', () => {
    const text = acmi(
      [{ time: 0, objects: [jet()] }],
      new Date('2026-07-27T14:32:00Z'),
      'Joust'
    )
    const lines = text.split('\n')
    expect(lines[0]).toBe('FileType=text/acmi/tacview')
    expect(lines[1]).toBe('FileVersion=2.2')
    expect(text).toContain('0,ReferenceTime=2026-07-27T14:32:00Z')
  })

  it('declares object properties once, then only the transform', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet()] },
        { time: 0.1, objects: [jet({ y: 510 })] },
      ],
      new Date('2026-07-27T14:32:00Z'),
      'Joust'
    )
    // The delta format is the whole point: repeating Name/Pilot every frame
    // multiplies file size for no information.
    expect(text.match(/Name=FA-18C/g)).toHaveLength(1)
    expect(text).toContain('#0.1')
  })

  it('re-declares when a property changes', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet({ mode: 'press' })] },
        { time: 0.1, objects: [jet({ mode: 'defense' })] },
      ],
      new Date('2026-07-27T14:32:00Z'),
      'Joust'
    )
    expect(text).toContain('Doctrine=press')
    expect(text).toContain('Doctrine=defense')
  })

  it('writes the standard flight-data properties TacView graphs', () => {
    const text = acmi(
      [
        {
          time: 0,
          objects: [
            jet({
              data: {
                aoa: 8.1,
                beta: -2.345,
                g: 1.02,
                tas: 220,
                ias: 205,
                mach: 0.64,
              },
            }),
          ],
        },
      ],
      new Date('2026-07-27T14:32:00Z'),
      'Joust'
    )
    expect(text).toContain('AOA=8.1')
    expect(text).toContain('Beta=-2.35')
    expect(text).toContain('G=1.02')
    expect(text).toContain('TAS=220')
    expect(text).toContain('IAS=205')
    expect(text).toContain('Mach=0.64')
  })

  it('repeats flight data every sample — it is not identity, it changes', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet({ data: { aoa: 8.1 } })] },
        { time: 0.1, objects: [jet({ data: { aoa: 9.4 } })] },
      ],
      new Date('2026-07-27T14:32:00Z'),
      'Joust'
    )
    expect(text).toContain('AOA=8.1')
    expect(text).toContain('AOA=9.4')
  })

  it('carries the control-law channels when a developer build supplies them', () => {
    const text = acmi(
      [
        {
          time: 0,
          objects: [jet({ data: { stick: -0.42, stabilator: 3.75 } })],
        },
      ],
      new Date(),
      'Joust'
    )
    expect(text).toContain('Stick=-0.42')
    expect(text).toContain('Stabilator=3.75')
  })

  it('omits flight data entirely when none is supplied', () => {
    const text = acmi([{ time: 0, objects: [jet()] }], new Date(), 'Joust')
    expect(text).not.toContain('AOA=')
    expect(text).not.toContain('Stick=')
  })

  it('omits the doctrine channel when absent', () => {
    const text = acmi([{ time: 0, objects: [jet()] }], new Date(), 'Joust')
    expect(text).not.toContain('Doctrine=')
  })
})

describe('conceal', () => {
  // Every build records the bot's hand, for the developers a player lets read
  // their recordings; the player's own download leaves it out.
  const flown = acmi(
    [
      {
        time: 0,
        objects: [
          jet({ id: 2, mode: 'press', data: { decision: '12|press|3.0|neutral|0.410|press:0.410/lag:0.300', demand: '6.1|5.2|5.0|0.80', notice: ['FIGHT\'S ON, gun, heater'] } }),
        ],
      },
      { time: 0.1, objects: [jet({ id: 2, mode: 'press', data: { forecast: '12|his|60|420' } })] },
      { time: 0.2, objects: [jet({ id: 2, mode: 'press', data: { bypass: '14|rebuild|70|80' } })] },
    ],
    new Date('2026-07-27T14:32:00Z'),
    'Joust'
  )

  it('is fed by the engine in every build, a player\'s as well as a developer\'s', () => {
    const notes = new Function(
      'DEV_MODE',
      'bandit_brain',
      'bandit_journal',
      'journal_notes',
      `${lift('bandit_notes')} return bandit_notes();`
    )(false, {}, () => ({ decisions: [] }), () => ({ decision: '12|press' }))
    expect(notes).toEqual({ decision: '12|press' })
    expect(lift('recording_sample')).toContain('add(bandit,2,"Bandit","Red",bandit_brain?(') // the doctrine, ungated
  })

  it('records the bot channels a concealed copy then leaves out', () => {
    for (const channel of ['Doctrine=', 'Decision=', 'Forecast=', 'Bypass=', 'Demand='])
      expect(flown, channel).toContain(channel)
    const hidden = conceal(flown)
    for (const channel of ['Doctrine=', 'Decision=', 'Forecast=', 'Bypass=', 'Demand='])
      expect(hidden, channel).not.toContain(channel)
  })

  it('keeps every other field, a comma escaped inside free text included', () => {
    const hidden = conceal(flown)
    expect(hidden).toContain('Name=FA-18C')
    expect(hidden).toContain('Pilot=Viper')
    expect(hidden).toContain('Notice=FIGHT\'S ON\\, gun\\, heater')
    expect(hidden.split('\n').slice(0, 3)).toEqual(flown.split('\n').slice(0, 3)) // the header
    expect(hidden.match(/^#/gm)).toEqual(flown.match(/^#/gm)) // every frame
  })

  it('reads an escaped comma as part of its value, not a field boundary', () => {
    // Free text naming a channel stays text: only a real field is concealed.
    expect(conceal('2,Notice=said\\,Doctrine=press,Bypass=1')).toBe('2,Notice=said\\,Doctrine=press')
  })

  it('drops a line left holding nothing but its id', () => {
    expect(conceal('#0.2\n2,Bypass=14|rebuild|70|80\n#0.3\n-2')).toBe('#0.2\n#0.3\n-2')
    expect(conceal('2,T=1|2|3,Bypass=14|rebuild|70|80')).toBe('2,T=1|2|3')
  })
})

describe('Recorder', () => {
  it('samples at the configured rate', () => {
    const r = new Recorder(600, 10)
    for (let i = 0; i < 100; i++) r.add(i * 0.01, [jet()]) // 100 Hz offered
    expect(r.length).toBeGreaterThan(8)
    expect(r.length).toBeLessThan(12) // ~10 Hz kept
  })

  it('keeps the WHOLE flight by default — a debrief wants the takeoff too', () => {
    const r = new Recorder()
    for (let i = 0; i < 2000; i++) r.add(i * 0.2, [jet()]) // 400 s of flight
    expect(r.length).toBe(2000) // nothing discarded, however long the sortie runs
  })

  it('drops samples older than the window when one is set', () => {
    const r = new Recorder(5, 10)
    for (let i = 0; i < 2000; i++) r.add(i * 0.1, [jet()])
    expect(r.length).toBeLessThanOrEqual(52) // 5 s at 10 Hz, plus the boundary
  })

  it('re-bases time so a rolled buffer starts at zero', () => {
    const r = new Recorder(5, 10) // an explicit window, so the buffer rolls
    for (let i = 0; i < 200; i++) r.add(i * 0.1, [jet()])
    const text = r.render(new Date('2026-07-27T14:32:00Z'), 'Joust')
    expect(text).toContain('#0\n')
    expect(text).not.toContain('#19.9')
  })

  it('renders nothing when empty', () => {
    expect(new Recorder().render(new Date(), 'x')).toBe('')
  })
  it('carries fuel every sample and rounds only when they change', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet({ data: { fuel: 4900, rounds: 578 } })] },
        { time: 0.1, objects: [jet({ data: { fuel: 4880.4, rounds: 578 } })] },
        { time: 0.2, objects: [jet({ data: { fuel: 4860, rounds: 520 } })] },
      ],
      new Date('2026-07-29T00:00:00Z'),
      'debrief'
    )
    const lines = text.split('\n').filter((l) => l.startsWith('1,T='))
    expect(lines).toHaveLength(3)
    // FuelWeight is the standard ACMI name, so TacView plots it unaided.
    expect(lines[0]).toContain('FuelWeight=4900')
    expect(lines[1]).toContain('FuelWeight=4880.4')
    expect(lines[2]).toContain('FuelWeight=4860')
    // Rounds hold still for whole minutes: written on change, not every sample.
    expect(lines[0]).toContain('Rounds=578')
    expect(lines[1]).not.toContain('Rounds=')
    expect(lines[2]).toContain('Rounds=520')
  })
  it('carries the external tanks as ACMI tanks 2 and 3, written when they change', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet({ data: { fuel: 4900, pylon: 1400, centre: 1000 } })] },
        { time: 0.1, objects: [jet({ data: { fuel: 4900, pylon: 1400, centre: 999.5 } })] },
        { time: 0.2, objects: [jet({ data: { fuel: 4900, pylon: 1400, centre: 999.5 } })] },
      ],
      new Date('2026-07-29T00:00:00Z'),
      'debrief'
    )
    const lines = text.split('\n').filter((l) => l.startsWith('1,T='))
    expect(lines[0]).toContain('FuelWeight2=1400')
    expect(lines[0]).toContain('FuelWeight3=1000')
    expect(lines[1]).not.toContain('FuelWeight2=') // a full tank holds still
    expect(lines[1]).toContain('FuelWeight3=999.5')
    expect(lines[2]).not.toContain('FuelWeight3=')
    for (const line of lines) expect(line).toContain('FuelWeight=4900') // the internal tanks every sample, as before
  })
  it("records both jets' external tanks from their own core state", () => {
    expect(source).toMatch(/fuel:out\[STATE\.fuel\]\|\|0, pylon:out\[STATE\.wing\]\|\|0, centre:out\[STATE\.centre\]\|\|0,/)
    expect(source).toMatch(/fuel:bandit_words\[STATE\.fuel\]\|\|0, pylon:bandit_words\[STATE\.wing\]\|\|0, centre:bandit_words\[STATE\.centre\]\|\|0,/)
  })

  // The bandit's gun on the same channel as mine, so a debrief can tell a
  // bandit that shot and missed from one that never fired.
  it("records each aircraft's rounds independently", () => {
    const text = acmi(
      [
        {
          time: 0,
          objects: [
            jet({ data: { rounds: 578 } }),
            jet({
              id: 2,
              label: 'Bandit',
              colour: 'Red',
              data: { rounds: 578 },
            }),
          ],
        },
        {
          time: 0.1,
          objects: [
            jet({ data: { rounds: 520 } }),
            jet({
              id: 2,
              label: 'Bandit',
              colour: 'Red',
              data: { rounds: 578 },
            }),
          ],
        },
        {
          time: 0.2,
          objects: [
            jet({ data: { rounds: 520 } }),
            jet({
              id: 2,
              label: 'Bandit',
              colour: 'Red',
              data: { rounds: 549 },
            }),
          ],
        },
      ],
      new Date('2026-08-05T00:00:00Z'),
      'debrief'
    )
    const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
    const his = text.split('\n').filter((l) => l.startsWith('2,T='))
    expect(mine[1]).toContain('Rounds=520')
    expect(his[1]).not.toContain('Rounds=') // his counter held while mine moved: the suppression is per aircraft
    expect(his[2]).toContain('Rounds=549')
    expect(mine[2]).not.toContain('Rounds=')
  })
})

it('battle channels are delta-suppressed and the fate is written once', () => {
  const at = (time: number, struck: number, fate?: string): Sample => ({
    time,
    objects: [
      {
        id: 1,
        x: 0,
        y: 1000,
        z: 0,
        roll: 0,
        pitch: 0,
        yaw: 0,
        name: 'FA-18C',
        label: 'P',
        colour: 'Blue',
        kind: 'Air+FixedWing',
        data: { struck, burning: false, thrust: 0, ...(fate ? { fate } : {}) },
      },
    ],
  })
  const text = acmi(
    [at(0, 0), at(0.1, 0), at(0.2, 7), at(0.3, 7), at(0.4, 7, 'pilot')],
    new Date(0),
    't'
  )
  const struck = text.split('\n').filter((l) => l.includes('Struck='))
  expect(struck).toHaveLength(3) // 0, the step to 7, and the fate line (the channel group rewrites on any change)
  expect(struck[1]).toContain('Struck=7')
  expect(text.split('\n').filter((l) => l.includes('Fate=pilot'))).toHaveLength(
    1
  )
})

// #103: the whole-airframe element total and the wing loss the aero flies are
// different numbers. They used to be one channel, named Wing, carrying the
// total — so a recording could show heavy damage while saying nothing about
// whether the wing the flight model reads was touched, and the 2026-09-06
// joust could not be attributed from its recording alone.
it('records the structural total and the wing loss as separate channels', () => {
  const at = (time: number, structure: number, wing: number): Sample => ({
    time,
    objects: [
      {
        id: 2,
        x: 0,
        y: 1000,
        z: 0,
        roll: 0,
        pitch: 0,
        yaw: 0,
        name: 'FA-18C',
        label: 'Bandit',
        colour: 'Red',
        kind: 'Air+FixedWing',
        data: { struck: 0, structure, wing },
      },
    ],
  })
  const lines = acmi(
    [at(0, 0, 0), at(0.1, 8.71, 0), at(0.2, 9.21, 0.6)],
    new Date(0),
    't'
  ).split('\n')
  expect(lines.filter((l) => l.includes('Structure=8.71'))).toHaveLength(1)
  expect(lines.filter((l) => l.includes('Structure=9.21'))).toHaveLength(1)
  expect(lines.filter((l) => l.includes('Wing=0.6'))).toHaveLength(1)
  // The heavily-damaged sample with an untouched wing must say so: that is the
  // distinction one channel could not express.
  const wounded = lines.find((l) => l.includes('Structure=8.71'))
  expect(wounded).toContain('Wing=0')
  expect(wounded).not.toContain('Wing=8.71')
})

// Single player's time compression rides the ownship as Compression=, written
// at the start and on each change, so a replay can follow it and a debrief can
// tell a compressed cruise from a fight.
it('records the time compression once at the start and again on each change', () => {
  const jet = (compression: number): Sample['objects'][number] => ({
    id: 1, x: 0, y: 1000, z: 0, roll: 0, pitch: 0, yaw: 0, name: 'FA-18C', label: 'P', colour: 'Blue', kind: 'Air+FixedWing',
    data: { compression },
  })
  const text = acmi([1, 1, 4, 4, 64, 0.25, 1].map((rate, k) => ({ time: k / 10, objects: [jet(rate)] })), new Date(0), 't')
  const written = text.split('\n').filter((l) => l.startsWith('1,T=')).map((l) => /Compression=([\d.]+)/.exec(l)?.[1] ?? null)
  expect(written).toEqual(['1', null, '4', null, '64', '0.25', '1'])
})

// Missiles are their own objects and the ownship carries the HUD's cue and
// its stores count (#33 debrief). Before this a fight won with six 9Ms
// recorded two structural wounds on the bandit and nothing else, and the
// debrief called them self-inflicted.
it('records a missile as its own object with seeker, closest approach, and a once-written fate', () => {
  const jet = (missiles: number, cue: string): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { missiles, cue },
  })
  const round = (
    seeker: string,
    least: number,
    fate?: string
  ): Sample['objects'][number] => ({
    id: 164,
    x: 50,
    y: 1000,
    z: -200,
    roll: 0,
    pitch: 2,
    yaw: 355,
    name: 'AIM-9M',
    label: '9M',
    colour: 'Blue',
    kind: 'Weapon+Missile',
    round: {
      shooter: 1,
      target: 2,
      seeker,
      least,
      ...(fate
        ? {
            fate,
            killed: true,
            burst: 6.24,
            closure: 641,
            when: 0.38,
            off: { ahead: 3.1, above: -2.0, right: 4.9 },
          }
        : {}),
    },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(6, '')] },
      { time: 0.1, objects: [jet(6, '9m')] },
      { time: 0.2, objects: [jet(5, '9m'), round('track', 900)] },
      { time: 0.3, objects: [jet(5, ''), round('lure', 400)] },
      { time: 0.4, objects: [jet(5, ''), round('track', 12, 'fuse')] },
    ],
    new Date(0),
    't'
  )
  const lines = text.split('\n')
  const mine = lines.filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Missiles=6')
  expect(mine[0]).toContain('Cue=') // the empty cue is written once so a reader knows the channel exists
  expect(mine[1]).toContain('Cue=9m')
  expect(mine[2]).toContain('Missiles=5') // the launch is a stores step, like a gun burst is a Rounds step
  expect(mine[2]).not.toContain('Cue=') // unchanged cue: suppressed
  expect(mine[3]).toContain('Cue=') // the cue dropped: written
  const shots = lines.filter((l) => l.startsWith('a4,T=')) // 164 in hex
  expect(shots).toHaveLength(3)
  expect(shots[0]).toContain('Type=Weapon+Missile')
  expect(shots[0]).toContain('Parent=1')
  expect(shots[0]).toContain('LockedTarget=2')
  expect(shots[0]).toContain('Seeker=track')
  expect(shots[1]).toContain('Seeker=lure')
  expect(shots[1]).not.toContain('Parent=') // identity written once
  expect(shots[2]).toContain('Fate=fuse')
  expect(shots[2]).toContain('Killed=1')
  expect(shots[2]).toContain('Least=12')
  // The burst record (#58): the fuse's CONTINUOUS miss, closure, exact time,
  // and the body-frame miss vector — written once, with the fate.
  expect(shots[2]).toContain('Burst=6.2')
  expect(shots[2]).toContain('Closure=641')
  expect(shots[2]).toContain('When=0.38')
  expect(shots[2]).toContain('Off=3.1|-2|4.9')
  expect(lines.filter((l) => l.includes('Fate=fuse'))).toHaveLength(1)
  expect(lines.filter((l) => l.includes('Burst='))).toHaveLength(1)
})

// Whether the shooter's own radar still held an AMRAAM's trackfile THIS step
// (#33 debrief): a shot that goes long could be an unsupported seeker giving
// up, or the shooter losing the track first - those read identically without
// this. Heaters never carry it (no midcourse phase to lose).
it("records an AMRAAM's midcourse support, and its loss mid-flight", () => {
  const round = (
    seeker: string,
    support?: boolean
  ): Sample['objects'][number] => ({
    id: 165,
    x: 0,
    y: 1000,
    z: -300,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'AIM-120C',
    label: '120C',
    colour: 'Blue',
    kind: 'Weapon+Missile',
    round: {
      shooter: 1,
      target: 2,
      seeker,
      ...(support !== undefined ? { support } : {}),
    },
  })
  const text = acmi(
    [
      { time: 0, objects: [round('midcourse', true)] },
      { time: 0.1, objects: [round('midcourse', true)] }, // unchanged: suppressed
      { time: 0.2, objects: [round('midcourse', false)] }, // the shooter lost the track
      { time: 0.3, objects: [round('active', false)] }, // Seeker changed too, but Support stays written every step it is defined
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('a5,T='))
  expect(mine[0]).toContain('Support=1')
  expect(mine[1]).not.toContain('Support=') // unchanged: suppressed with the rest of the combined guide
  expect(mine[2]).toContain('Support=0')
  expect(mine[3]).toContain('Support=0')
  expect(mine[3]).toContain('Seeker=active')
})

// The motor's burn (#205): a replay draws a round's flame from it, so it is
// written while the motor burns and as it burns out, on the round's own object.
it("records whether a round's motor still burns, and when it burns out", () => {
  const round = (motor?: boolean, sustaining?: boolean): Sample['objects'][number] => ({
    id: 167,
    x: 0,
    y: 1000,
    z: -300,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'AIM-9M',
    label: '9M',
    colour: 'Blue',
    kind: 'Weapon+Missile',
    round: {
      shooter: 1,
      target: 2,
      seeker: 'track',
      ...(motor !== undefined ? { motor } : {}),
      ...(sustaining !== undefined ? { sustaining } : {}),
    },
  })
  const text = acmi(
    [
      { time: 0, objects: [round(true)] },
      { time: 0.1, objects: [round(true)] }, // unchanged: suppressed
      { time: 0.2, objects: [round(false)] }, // burnt out
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('a7,T='))
  expect(mine[0]).toContain('Motor=1')
  expect(mine[1]).not.toContain('Motor=')
  expect(mine[2]).toContain('Motor=0')
  const old = acmi([{ time: 0, objects: [round()] }], new Date(0), 't')
  expect(old).not.toContain('Motor=') // a round that does not say writes nothing
  // A ducted rocket's stage is the same channel's: 1 its boost, 2 sustaining, 0 out.
  const ducted = [round(true, false), round(true, true), round(true, true), round(false, false)]
  const stages = acmi(ducted.map((one, n) => ({ time: n / 10, objects: [one] })), new Date(0), 't')
  expect(stages.match(/Motor=\d/g)).toEqual(['Motor=1', 'Motor=2', 'Motor=0'])
})

it('never writes Support for a heater, which has no midcourse phase to lose', () => {
  const text = acmi(
    [
      {
        time: 0,
        objects: [
          {
            id: 166,
            x: 0,
            y: 1000,
            z: -300,
            roll: 0,
            pitch: 0,
            yaw: 0,
            name: 'AIM-9M',
            label: '9M',
            colour: 'Blue',
            kind: 'Weapon+Missile',
            round: { shooter: 1, target: 2, seeker: 'track' },
          },
        ],
      },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('a6,T='))
  expect(mine[0]).not.toContain('Support=')
})

// The pilot's own acquire/undesignate presses, when they actually land (#33
// debrief): a debrief could tell a shot never got a real lock, but not why -
// this is the same journalled-event encoding as the bandit's Decision channel,
// so several landings between two kept samples join with ';' rather than
// losing all but the last.
it('records a landed acquire/undesignate press once, and several between samples joined', () => {
  const jet = (input?: string): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { input },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(undefined)] },
      { time: 0.1, objects: [jet('160.8|acquire|ls')] },
      { time: 0.2, objects: [jet(undefined)] }, // no press landed this sample: field absent, not repeated
      {
        time: 0.3,
        objects: [jet('161.0|acquire|stt;161.4|undesignate|break')],
      }, // two landings between samples
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).not.toContain('Input=')
  expect(mine[1]).toContain('Input=160.8|acquire|ls')
  expect(mine[2]).not.toContain('Input=') // nothing landed: not repeated from the prior sample
  expect(mine[3]).toContain('Input=161.0|acquire|stt;161.4|undesignate|break')
})

// Why the ownship's own hard lock broke, when it did (#33 debrief): the
// automatic, physics-driven counterpart to Input - a lock can drop with no
// press at all, so it rides its own channel. Same journalled-event encoding.
it('records a hard-lock break once, and several between samples joined', () => {
  const jet = (broke?: string): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { break: broke },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(undefined)] },
      { time: 0.1, objects: [jet('204.3|gimbal')] },
      { time: 0.2, objects: [jet(undefined)] }, // no break this sample: field absent, not repeated
      { time: 0.3, objects: [jet('210.1|notch;214.6|range')] }, // two breaks between samples
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).not.toContain('Break=')
  expect(mine[1]).toContain('Break=204.3|gimbal')
  expect(mine[2]).not.toContain('Break=') // nothing broke: not repeated from the prior sample
  expect(mine[3]).toContain('Break=210.1|notch;214.6|range')
})

// What the screen showed and what changed it (#70): the view, its zoom, a
// reset, the padlock and the map, each with its source. Same journalled-event
// encoding as Input.
it('records a view change once, and several between samples joined', () => {
  const jet = (view?: string): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { view },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet('0.0|view|hud|start;0.0|zoom|1.38|start')] },
      { time: 0.1, objects: [jet(undefined)] }, // nothing changed: field absent, not repeated
      { time: 0.2, objects: [jet('3.2|zoom|1.62|wheel')] },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('View=0.0|view|hud|start;0.0|zoom|1.38|start')
  expect(mine[1]).not.toContain('View=')
  expect(mine[2]).toContain('View=3.2|zoom|1.62|wheel')
})

// When weapons went free, and why (#33 debrief): removes the need to infer
// the merge from geometry against the first 3/9 crossing. Same encoding.
it('records when weapons went free, merge or a BVR start with no hold', () => {
  const jet = (merge?: string): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { merge },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet('0.0|start')] },
      { time: 0.1, objects: [jet(undefined)] }, // not repeated
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Merge=0.0|start')
  expect(mine[1]).not.toContain('Merge=')
})

// The g-limit override switch and its cost (#33 debrief): the switch is
// delta-suppressed (a cockpit position, held rarely), Stress is written every
// sample like G/AOA (a debrief reads its trace, not its steps) - together
// they answer "did the pilot override, and did g then accrue overstress" even
// though the exact shed margin isn't recorded (it needs battle-package wing
// health that never reaches the client).
it('records the g-limit override switch on change, and Stress every sample', () => {
  const jet = (
    override?: boolean,
    stress?: number
  ): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { override, stress },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(false, 0)] },
      { time: 0.1, objects: [jet(false, 0)] }, // Override unchanged: suppressed
      { time: 0.2, objects: [jet(true, 0.4)] }, // override held: switch AND rising stress
      { time: 0.3, objects: [jet(true, 1.1)] }, // switch unchanged, but Stress still written every sample
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Override=0')
  expect(mine[0]).toContain('Stress=0')
  expect(mine[1]).not.toContain('Override=') // unchanged: suppressed
  expect(mine[1]).toContain('Stress=0') // still written: not delta-suppressed
  expect(mine[2]).toContain('Override=1')
  expect(mine[2]).toContain('Stress=0.4')
  expect(mine[3]).not.toContain('Override=') // still held: suppressed
  expect(mine[3]).toContain('Stress=1.1') // the trace keeps moving
})

it('wires the override switch and Stress from the flight core into the recorded sample', () => {
  expect(source).toMatch(
    /stress:out\[STATE\.stress\]\|\|0,\s*\/\/ \(#33 debrief\)/
  )
  expect(source).toMatch(
    /override:\(last_out\?\.\[STATE\.paddle\]\?\?0\)>0\.5\|\|own_aircraft\(\)!=="fa18c"&&!!\(last_controls&&last_controls\.override\),/
  )
})

// YawRate (#33 debrief): the raw rate departure_drive proxies its tone from,
// promoted to a real recorded channel - honestly documented as NOT a
// departure flag (the flight model's real departure signature is sideslip,
// which is never exposed to the client). Written every sample like AOA/G.
it('records yaw rate every sample, real-world sign (nose right positive)', () => {
  const jet = (yawrate?: number): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { yawrate },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(12.3)] },
      { time: 0.1, objects: [jet(12.3)] }, // unchanged, but still written: not delta-suppressed
      { time: 0.2, objects: [jet(-40.7)] },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('YawRate=12.3')
  expect(mine[1]).toContain('YawRate=12.3')
  expect(mine[2]).toContain('YawRate=-40.7')
})

it('records what shakes the seat from the core, for a replay to shake it with', () => {
  expect(source).toContain('buffet:out[STATE.buffet]||0, tremor:out[STATE.tremor]||0,')
})

it('wires yaw rate with the real-world sign, negated from the raw wasm state', () => {
  expect(source).toMatch(
    /yawrate:-\(out\[STATE\.omega\+1\]\|\|0\)\*57\.29578,/
  )
})

// The bot's tier rides on its own object, so a debrief judges its plays in
// context without decoding the mission title (which named the tier only for
// jousts). Declared once, like the other identity properties.
it("writes a bot's skill tier once, on the object", () => {
  const bandit = (): Sample['objects'][number] => ({
    id: 2,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'Bandit',
    colour: 'Red',
    kind: 'Air+FixedWing',
    skill: 'expert',
  })
  const text = acmi(
    [
      { time: 0, objects: [bandit()] },
      { time: 0.1, objects: [bandit()] },
    ],
    new Date(0),
    't'
  )
  const lines = text.split('\n').filter((l) => l.startsWith('2,T='))
  expect(lines[0]).toContain('Skill=expert')
  expect(lines[1]).not.toContain('Skill=')
})

// The wider channel set (#33 debrief, 2026-08-15): countermeasures, the hand
// on the throttle, the sensor picture, and the match block in the header.
it('records flares, throttle, the sensor picture, and the match rules', () => {
  const jet = (
    flares: number,
    radar: string,
    lock: number | undefined,
    target: number | undefined
  ): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: {
      flares,
      chaff: flares - 20,
      throttle: 0.85,
      burner: 0.4,
      radar,
      ...(lock !== undefined ? { lock } : {}),
      rwrlock: false,
      rwrmissile: lock !== undefined,
      jammer: 'receive',
      ...(target !== undefined ? { target } : {}),
    },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(40, 'rws', undefined, undefined)] },
      { time: 0.1, objects: [jet(40, 'rws', undefined, undefined)] },
      { time: 0.2, objects: [jet(39, 'stt', 2, 2)] },
      { time: 0.3, objects: [jet(39, 'stt', 2, 2)] },
    ],
    new Date(0),
    't',
    {
      task: 'joust',
      bandit: 'expert',
      weapons: 'fox2',
      cheats: 'invulnerable',
      empty: '',
    }
  )
  const lines = text.split('\n')
  expect(lines.filter((l) => l.startsWith('0,Match_'))).toEqual([
    '0,Match_task=joust',
    '0,Match_bandit=expert',
    '0,Match_weapons=fox2',
    '0,Match_cheats=invulnerable',
  ])
  const mine = lines.filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Flares=40')
  expect(mine[0]).toContain('Chaff=20') // its own magazine, its own channel (#43)
  expect(mine[0]).toContain('Throttle=0.85')
  expect(mine[0]).toContain('Afterburner=0.4')
  expect(mine[0]).toContain('Radar=rws')
  expect(mine[0]).toContain('RwrMissile=0')
  expect(mine[1]).not.toContain('Flares=') // held: suppressed
  expect(mine[1]).not.toContain('Chaff=')
  expect(mine[1]).not.toContain('Radar=') // sensor group unchanged: suppressed
  expect(mine[1]).toContain('Throttle=0.85') // throttle is written every sample
  expect(mine[2]).toContain('Flares=39') // the dispense is a step
  expect(mine[2]).toContain('Chaff=19')
  expect(mine[2]).toContain('Radar=stt')
  expect(mine[2]).toContain('Lock=2')
  expect(mine[2]).toContain('Target=2')
  expect(mine[2]).toContain('RwrMissile=1')
  expect(mine[3]).not.toContain('Radar=')
})

// The scan's volume (#47): where the antenna pointed and how many bars it
// swept, in the sensor group, so a target the bars never covered reads as
// that and not as a radar that failed to see it.
it('records the antenna elevation and bars with the sensor picture', () => {
  const jet = (antenna: number, bars: number): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { radar: 'tws', antenna, bars },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet(0, 2)] },
      { time: 0.1, objects: [jet(0, 2)] },
      { time: 0.2, objects: [jet(-4, 2)] },
      { time: 0.3, objects: [jet(-4, 4)] },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Antenna=0')
  expect(mine[0]).toContain('Bars=2')
  expect(mine[1]).not.toContain('Antenna=') // unchanged: suppressed with the group
  expect(mine[2]).toContain('Antenna=-4') // the antenna alone moving writes the group
  expect(mine[3]).toContain('Bars=4')
  expect(lift('recording_sample')).toContain('antenna:Math.round(RADAR.centre.elevation/D2R), bars:RADAR.count()') // the engine records the scan it flew
})

// The jammer and the RWR as the replay draws them back: the ECM knob and
// whether the set radiated ride in the sensor group; the RWR's contacts ride
// on their own channel, since every turn moves their bearings.
it('records the ECM knob, whether the jammer radiated and the RWR contacts', () => {
  const jet = (jammer: string, radiating: boolean, rwr: Heard[]): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { radar: 'tws', jammer, radiating, rwr },
  })
  const east = { bearing: Math.PI / 2, locked: true, missile: false, age: 0 }
  const south = { bearing: Math.PI, locked: false, missile: false, age: 3.2 }
  const text = acmi(
    [
      { time: 0, objects: [jet('receive', false, [])] },
      { time: 0.1, objects: [jet('transmit', false, [east])] },
      { time: 0.2, objects: [jet('transmit', true, [east])] },
      { time: 0.3, objects: [jet('transmit', true, [east, south])] },
      { time: 0.4, objects: [jet('transmit', true, [east, south])] },
      { time: 0.5, objects: [jet('transmit', false, [])] },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Jammer=receive')
  expect(mine[0]).toContain('Radiating=0')
  expect(mine[0]).toContain('Rwr=') // no contacts yet: written once, empty
  expect(mine[1]).toContain('Jammer=transmit')
  expect(mine[1]).toContain('Rwr=90l')
  expect(mine[2]).toContain('Radiating=1')
  expect(mine[2]).not.toContain('Rwr=') // unchanged: suppressed
  expect(mine[3]).toContain('Rwr=90l;180@3')
  expect(mine[3]).not.toContain('Jammer=') // the sensor group unchanged
  expect(mine[4]).not.toContain('Rwr=')
  expect(mine[5]).toMatch(/Rwr=(,|$)/) // the contacts gone: an empty field
  expect(rwr_read('90l;180@3;270m')).toEqual([
    { bearing: Math.PI / 2, locked: true, missile: false, engaged: false, age: 0 },
    { bearing: Math.PI, locked: false, missile: false, engaged: false, age: 3 },
    { bearing: (3 * Math.PI) / 2, locked: false, missile: true, engaged: false, age: 0 },
  ])
  expect(rwr_text(rwr_read('90l;180@3;270m'))).toBe('90l;180@3;270m')
  // A threat engaging us (#241) is an e after the lock and missile letters,
  // and a recording from before it reads none engaged.
  expect(rwr_text([{ bearing: Math.PI / 2, locked: true, missile: false, engaged: true, age: 0 }, { bearing: Math.PI, locked: true, missile: true, engaged: true, age: 1 }])).toBe('90le;180lme@1')
  expect(rwr_read('90le;180lme@1').map((c) => c.engaged)).toEqual([true, true])
  expect(rwr_read('90l;270m').map((c) => c.engaged)).toEqual([false, false])
  const sample = lift('recording_sample') // the engine records the knob, the set and the display
  expect(sample).toContain('rwrlock:RWR.locked(), rwrmissile:RWR.warned(), rwrengaged:RWR.engaging(), jammer:suite.jammer, radiating:jammer_loud()')
  expect(sample).toContain('rwr:RWR.contacts.map(c=>({ bearing:c.bearing, locked:c.locked, missile:!!c.missile, engaged:!!c.engaged, age:RWR.time-c.at, ...(!c.missile&&rwr_sign(c)!==aircraft_symbol(STANDARD)?{ symbol:rwr_sign(c) }:{}) }))')
})

// The set's engagement warning rides the sensor group beside the lock and
// missile warnings (#241), for a replay and a debrief to read back.
it('records the RWR engagement warning with the sensor group', () => {
  const jet = (rwrengaged: boolean): Sample['objects'][number] => ({
    id: 1, x: 0, y: 1000, z: 0, roll: 0, pitch: 0, yaw: 0, name: 'FA-18C', label: 'P', colour: 'Blue', kind: 'Air+FixedWing',
    data: { radar: 'tws', rwrlock: true, rwrmissile: false, rwrengaged },
  })
  const mine = acmi([{ time: 0, objects: [jet(false)] }, { time: 0.1, objects: [jet(true)] }], new Date(0), 't').split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('RwrLock=1,RwrMissile=0,RwrEngaged=0')
  expect(mine[1]).toContain('RwrEngaged=1')
})

it('records the DISPENSER switch and the DISP light with the sensor group', () => {
  const jet = (dispenser: string, dispensing: boolean): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { radar: 'tws', dispenser, dispensing },
  })
  const text = acmi(
    [
      { time: 0, objects: [jet('on', false)] },
      { time: 0.1, objects: [jet('on', true)] },
      { time: 0.2, objects: [jet('on', true)] },
      { time: 0.3, objects: [jet('bypass', false)] },
    ],
    new Date(0),
    't'
  )
  const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
  expect(mine[0]).toContain('Dispenser=on')
  expect(mine[0]).toContain('Dispensing=0')
  expect(mine[1]).toContain('Dispensing=1') // a programme running
  expect(mine[2]).not.toContain('Dispens') // unchanged: the group suppressed
  expect(mine[3]).toContain('Dispenser=bypass')
  expect(mine[3]).toContain('Dispensing=0')
  expect(lift('recording_sample')).toContain('dispenser:suite.dispenser, dispensing:dispenser_lit()') // the engine records the switch and the light
})

// A flight saves itself every minute (#16), so the recorder renders the same
// growing flight again and again. It converts only the samples added since
// its last render, keeping the writer's delta state between renders - and the
// file must be the very one a full rebuild writes, at every render.
describe('rendering a recording as it grows', () => {
  const flight = (count: number, from = 0): Sample[] =>
    Array.from({ length: count }, (_, k) => {
      const t = (from + k) / 8 // exact in binary: every sample clears the recorder's 10 Hz gate
      return {
        time: t,
        objects: [
          jet({
            x: 100 * t,
            data: {
              flares: 40 - Math.floor(t / 3), // steps now and then: delta-suppressed between
              radar: t < 4 ? 'rws' : 'tws',
              antenna: Math.round(Math.sin(t)),
              bars: 2,
              throttle: 0.8,
            },
          }),
        ],
      }
    })
  const full = (samples: Sample[]) => {
    const base = samples[0].time
    return acmi(samples.map((s) => ({ time: s.time - base, objects: s.objects })), new Date(0), 't', { task: 'joust' })
  }
  it('writes at every render exactly what a full rebuild writes', () => {
    const recorder = new Recorder()
    const samples = flight(100)
    samples.forEach((s, k) => {
      recorder.add(s.time, s.objects)
      if (k % 23 === 22) expect(recorder.render(new Date(0), 't', { task: 'joust' })).toBe(full(samples.slice(0, k + 1)))
    })
    expect(recorder.render(new Date(0), 't', { task: 'joust' })).toBe(full(samples))
  })
  it('converts each sample once: a render writes only the samples added since the last', () => {
    const recorder = new Recorder()
    const samples = flight(20)
    for (const s of samples) recorder.add(s.time, s.objects)
    const first = recorder.render(new Date(0), 't')
    samples[0].objects[0].x = 99999 // were the written samples converted again, the file would move
    expect(recorder.render(new Date(0), 't')).toBe(first)
  })
  it('starts afresh after a clear', () => {
    const recorder = new Recorder()
    for (const s of flight(20)) recorder.add(s.time, s.objects)
    recorder.render(new Date(0), 't')
    recorder.clear()
    const next = flight(15, 100)
    for (const s of next) recorder.add(s.time, s.objects)
    expect(recorder.render(new Date(0), 't', { task: 'joust' })).toBe(full(next))
  })
  it('writes the match block afresh each render', () => {
    const recorder = new Recorder()
    for (const s of flight(10)) recorder.add(s.time, s.objects)
    recorder.render(new Date(0), 't', { task: 'joust' })
    expect(recorder.render(new Date(0), 't', { task: 'joust', bandit: 'expert' })).toContain('0,Match_bandit=expert')
  })
  // The whole flight is kept as text: once render has written a sample, its
  // every aircraft's full record is never read again, and holding it grew the
  // recorder by a sample a frame under time compression for the whole sortie.
  it('lets a whole-flight sample go once render has written it', () => {
    const recorder = new Recorder()
    const held = () =>
      (recorder as unknown as { samples: Sample[] }).samples.length
    const samples = flight(30)
    for (const s of samples.slice(0, 20)) recorder.add(s.time, s.objects)
    expect(held()).toBe(20)
    recorder.render(new Date(0), 't', { task: 'joust' })
    expect(held()).toBe(0)
    expect(recorder.length).toBe(20) // still the flight's own count
    for (const s of samples.slice(20)) recorder.add(s.time, s.objects)
    expect(held()).toBe(10)
    expect(recorder.render(new Date(0), 't', { task: 'joust' })).toBe(full(samples))
    expect(held()).toBe(0)
    expect(recorder.length).toBe(30)
  })
  it('starts again when a windowed recorder drops its first samples', () => {
    const recorder = new Recorder(5)
    const samples = flight(120)
    samples.forEach((s, k) => {
      recorder.add(s.time, s.objects)
      if (k === 40) recorder.render(new Date(0), 't', { task: 'joust' })
    })
    const kept = samples.filter((s) => s.time >= samples[samples.length - 1].time - 5)
    expect(recorder.render(new Date(0), 't', { task: 'joust' })).toBe(full(kept))
  })
})

// Afterburner is the name the format defines; a Mochi-only Reheat reads as
// stone cold to every other ACMI tool.
it('records the burner as the standard Afterburner property, never Reheat', () => {
  const bandit = (burner: number): Sample['objects'][number] => ({
    id: 2,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'Bandit',
    colour: 'Red',
    kind: 'Air+FixedWing',
    data: { burner, spool: 1 },
  })
  const text = acmi(
    [
      { time: 0, objects: [bandit(0.99)] },
      { time: 0.1, objects: [bandit(0)] },
    ],
    new Date(0),
    't'
  )
  const lines = text.split('\n').filter((l) => l.startsWith('2,T='))
  expect(lines[0]).toContain('Afterburner=0.99')
  expect(lines[1]).toContain('Afterburner=0') // written every sample, like the ownship's
  expect(text).not.toContain('Reheat=')
  expect(lines[0]).toContain('Spool=1') // a deliberate Mochi extension, and not a duplicate of the burner
})

// A comma separates ACMI properties and a newline separates records, so an
// unescaped value writes structure rather than text. The world server's clean()
// already drops every rune below 32, so a newline cannot survive the join path -
// but the comma does, and a multiplayer pilot's label reaches the object line
// straight off the wire (engine.ts add(st, 10+slot, st.name || net.names.get(slot))).
describe('field escaping', () => {
  const emit = (over: Partial<Recorded>, title = 'Fight') =>
    acmi(
      [{ time: 0, objects: [jet(over)] }],
      new Date('2026-01-01T00:00:00Z'),
      title
    )

  // The object's property record: `1,T=<transform>,Name=...,Pilot=...`. Parsed
  // into properties rather than searched as text - an escaped comma leaves the
  // injected `Type=Ground+Static` visible INSIDE the pilot's name, which is the
  // intended outcome, so a substring search would report a defect that is a fix.
  const properties = (text: string) => {
    const line = text.split('\n').find((l) => l.startsWith('1,T=')) ?? ''
    const found = new Map<string, string[]>()
    for (const pair of line.split(',').slice(2)) {
      const at = pair.indexOf('=')
      const key = pair.slice(0, at)
      found.set(key, [...(found.get(key) ?? []), pair.slice(at + 1)])
    }
    return found
  }

  it('keeps an injected property out of a pilot name', () => {
    const found = properties(emit({ label: 'x,Type=Ground+Static,Color=Red' }))
    // One Type and one Color, each the recorder's own value. Unescaped, the
    // name supplied a second of each - and they land BEFORE the legitimate
    // pair, so a last-wins parser reports the object as it really is while an
    // ordinary one reads a ground target.
    expect(found.get('Type')).toEqual(['Air+FixedWing'])
    expect(found.get('Color')).toEqual(['Blue'])
    // The text survives where it belongs: inside the pilot's name.
    expect(found.get('Pilot')).toEqual(['x Type=Ground+Static Color=Red'])
  })

  it('emits one record, not two, for a name carrying a newline', () => {
    // Unreachable through the join path - clean() drops every rune below 32 -
    // but the recorder must not rest on a guarantee made in another repo.
    const text = emit({ label: 'x\n1,T=0|0|0|0|0|0,Name=Ghost' })
    expect(text.split('\n').filter((l) => l.startsWith('1,T='))).toHaveLength(1)
    expect(properties(text).get('Pilot')).toEqual([
      'x 1 T=0|0|0|0|0|0 Name=Ghost',
    ])
  })

  it('escapes every recorded string field, not only the wire-fed one', () => {
    // The enums are safe today because they are enums. Routing them anyway is
    // the point: "escape the untrusted ones" is the rule that left nine of
    // eleven sites raw.
    for (const over of [
      { label: 'a,b' },
      { name: 'a,b' },
      { kind: 'a,b' },
      { mode: 'a,b' },
      { skill: 'a,b' },
      { registration: 'a,b' },
    ] as Partial<Recorded>[]) {
      const line =
        emit(over)
          .split('\n')
          .find((l) => l.startsWith('1,T=')) ?? ''
      expect(line).not.toContain('a,b')
      expect(line).toContain('a b')
    }
  })

  it('escapes the header fields too', () => {
    const text = emit({}, 'Joust,Category=Naval')
    expect(text.split('\n').find((l) => l.startsWith('0,Title='))).toBe(
      '0,Title=Joust Category=Naval'
    )
  })
})

describe('stamp', () => {
  // Everything a fight is, minus what each case is about.
  const fight = {
    multiplayer: false,
    mode: 'joust',
    duel: 'bvr',
    bandit: 'superhuman',
    weapons: 'fox2',
    start: 'air',
    clouds: 'none',
    tod: 'day',
    world: 'https://mochi-os.org:4433',
    callsign: 'Little Nellie',
    cheats: { invulnerable: false, fuel: true },
    effects: 2,
    version: 41,
    stick: 'Turtle Beach VelocityOne Flightstick (10f5:7013)',
    mapping: '',
    axes: 10,
    buttons: 24,
    unreachable: '',
  }

  // #152: a degraded stick flies on its good axes while its hat and trigger
  // send nothing. Recorded, "was the stick healthy?" is a grep rather than a
  // debrief and a code audit - and it survives the replug that fixes the
  // stick and erases the evidence.
  it('records the device the sortie was flown on', () => {
    const { match } = stamp(fight)
    expect(match.stick).toContain('VelocityOne')
    expect(match.axes).toBe('10')
    expect(match.buttons).toBe('24')
    expect(match.mapping).toBe('direct') // no browser remap
    expect(match.unreachable).toBe('')
  })

  it('names the browser remap when there is one', () => {
    expect(stamp({ ...fight, mapping: 'standard' }).match.mapping).toBe(
      'standard'
    )
  })

  it('carries the bindings the device cannot reach', () => {
    const { match } = stamp({
      ...fight,
      axes: 4,
      buttons: 17,
      unreachable: 'fire,weapon',
    })
    expect(match.unreachable).toBe('fire,weapon')
    expect(match.axes).toBe('4')
  })

  // A keyboard flight has no device, and a row of zeroes would read as a pad
  // reporting nothing at all. acmi() drops empty values, so these vanish.
  it('writes nothing about a device when there is none', () => {
    const { match } = stamp({ ...fight, stick: '', axes: 0, buttons: 0 })
    expect(match.stick).toBe('')
    expect(match.mapping).toBe('')
    expect(match.axes).toBe('')
    expect(match.buttons).toBe('')
  })

  it('names a single-player joust by the bandit it was flown against', () => {
    const { kind, match } = stamp(fight)
    expect(kind).toBe('joust-superhuman')
    expect(match.task).toBe('joust')
    expect(match.duel).toBe('bvr')
    expect(match.bandit).toBe('superhuman')
    expect(match.multiplayer).toBe(0)
    expect(match.world).toBe('') // a single-player flight has no server, whatever the menu last held
  })

  it("records a single-player BVR joust's drawn start, and no other fight's", () => {
    const opening = '9000|5000|250|270|30|-12|120000|45'
    expect(stamp({ ...fight, opening }).match.opening).toBe(opening)
    expect(stamp({ ...fight, multiplayer: true, mode: 'joust', opening }).match.opening).toBe('')
    expect(stamp({ ...fight, mode: 'free', opening }).match.opening).toBe('')
    expect(stamp(fight).match.opening).toBe('') // a merge, or a BVR joust flown before the draw: acmi() drops it
    expect(source).toMatch(/opening:\(cfg\.duel==="bvr"&&joust_start\)\?\[joust_start\.altitude\[0\],joust_start\.altitude\[1\],joust_start\.speed\[0\],joust_start\.speed\[1\],joust_start\.flank\[0\]\/D2R,joust_start\.flank\[1\]\/D2R,joust_start\.apart,\(joust_start\.bearing\|\|0\)\/D2R\]/) // each end's own speed and flank (#319), the line's bearing last (#295)
  })

  it('names a multiplayer match by the mode the SERVER says it is', () => {
    // The engine forces cfg.task="joust" for every multiplayer session and
    // cfg.duel/cfg.bandit are the player's last single-player settings, so
    // this used to record a furball against a person as "joust-ace" (#171).
    const { kind, match } = stamp({
      ...fight,
      multiplayer: true,
      mode: 'furball',
      weapons: 'guns',
    })
    expect(kind).toBe('furball')
    expect(match.task).toBe('furball')
    expect(match.multiplayer).toBe(1)
    expect(match.world).toBe('https://mochi-os.org:4433')
  })

  it('claims no bandit and no duel shape in a multiplayer match — there is neither', () => {
    const { match } = stamp({ ...fight, multiplayer: true, mode: 'furball' })
    expect(match.bandit).toBe('') // acmi() omits an empty field, so the header carries no Match_bandit at all
    expect(match.duel).toBe('')
  })

  it('carries the multiplayer weapons rule, which the header used to leave blank', () => {
    expect(
      stamp({ ...fight, multiplayer: true, mode: 'furball', weapons: 'guns' })
        .match.weapons
    ).toBe('guns')
    expect(
      stamp({ ...fight, multiplayer: true, mode: 'teams', weapons: 'open' })
        .match.weapons
    ).toBe('open')
  })

  it('keeps a multiplayer joust a joust, and still names no bandit', () => {
    const { kind, match } = stamp({
      ...fight,
      multiplayer: true,
      mode: 'joust',
    })
    expect(kind).toBe('joust')
    expect(match.task).toBe('joust')
    expect(match.bandit).toBe('')
  })

  it('falls back to a furball when the welcome named no mode', () => {
    expect(stamp({ ...fight, multiplayer: true, mode: '' }).kind).toBe(
      'furball'
    )
  })

  it('records only the cheats that were ON', () => {
    expect(stamp(fight).match.cheats).toBe('fuel')
    expect(stamp({ ...fight, cheats: undefined }).match.cheats).toBe('')
  })

  it('writes a free flight as a flight, with no duel and no bandit', () => {
    const { kind, match } = stamp({ ...fight, mode: 'free' })
    expect(kind).toBe('flight')
    expect(match.task).toBe('free')
    expect(match.duel).toBe('')
    expect(match.bandit).toBe('')
  })

  it('carries the day\u2019s wind, and nothing when there is none', () => {
    expect(stamp({ ...fight, wind: '070/25' }).match.wind).toBe('070/25')
    const header = (wind?: string) =>
      acmi(
        [],
        new Date('2026-09-26T12:00:00Z'),
        'Mochi Air: flight',
        stamp({ ...fight, wind }).match
      ).split('\n')
    expect(header('070/25')).toContain('0,Match_wind=070/25')
    expect(header().join('\n')).not.toContain('Match_wind')
  })

  it('carries the LSO\u2019s write-up of every pass, and nothing when none was flown', () => {
    const passes = 'BOLTER LO IC | NO-GRADE (LUL) IC · (LO)(LUL) IW 1 wire'
    expect(stamp({ ...fight, passes }).match.passes).toBe(passes)
    expect(stamp(fight).match.passes).toBe('')
    const lines = acmi([], new Date('2026-09-24T12:00:00Z'), 'Mochi Air: flight', stamp({ ...fight, mode: 'free', passes }).match).split('\n')
    expect(lines).toContain('0,Match_passes=' + passes)
    expect(
      acmi(
        [],
        new Date('2026-09-24T12:00:00Z'),
        'Mochi Air: flight',
        stamp({ ...fight, mode: 'free' }).match
      )
    ).not.toContain('Match_passes')
  })
})

describe('true airspeed', () => {
  // The core's own standard atmosphere: a = sqrt(1.4 x 287.053 x T), T falling
  // 6.5 K per km from 288.15 K to the tropopause at 11 km.
  it('is Mach times the speed of sound the core flew in', () => {
    expect(airspeed(1, 0)).toBeCloseTo(340.294, 2)
    expect(airspeed(0.8, 4572)).toBeCloseTo(0.8 * Math.sqrt(1.4 * 287.053 * (288.15 - 0.0065 * 4572)), 6) // a joust's 15,000 ft
    expect(airspeed(1, 11000)).toBeCloseTo(295.07, 1)
    expect(airspeed(1, 15000)).toBeCloseTo(airspeed(1, 11000), 9) // isothermal above it
    expect(airspeed(1, -40)).toBeCloseTo(airspeed(1, 0), 9) // the core clamps a jet below the sea to it
  })

  it('records whether each round killed in every build, not only a developer\'s', () => {
    // The warhead's verdict is what Killed says. Copied only under DEV_MODE,
    // every shipped recording read Killed=0 whatever the round did.
    for (const name of ['step_guided', 'step_missiles']) {
      const body = lift(name)
      expect(body.match(/m\.killed=(?:own|verdict)\.kill/g), name).toHaveLength(2)
      expect(body, name).not.toMatch(/if\(DEV_MODE\)\{[^}]*m\.killed=(?:own|verdict)\.kill/)
    }
  })

  it('is what the engine records for the pilot and the bandit, not their speed over the ground', () => {
    const sample = lift('recording_sample')
    expect(sample).toMatch(/tas:own==="death"\?undefined:airspeed\(out\[STATE\.mach\]\|\|0,ownship\.pos\.y\)/)
    expect(sample).toMatch(/tas:airspeed\(bandit_words\[STATE\.mach\]\|\|0,bandit\.pos\.y\)/)
    expect(sample).not.toMatch(/tas:[^,]*\.speed/)
  })
})

describe('what a replay draws is recorded', () => {
  const lines = (data: Recorded['data'][]) =>
    acmi(
      data.map((d, k) => ({ time: k / 10, objects: [jet({ data: d })] })),
      new Date('2026-09-26T10:00:00Z'),
      'Mochi Air: flight'
    )
      .split('\n')
      .filter((line) => line.startsWith('1,'))
  const count = (text: string[], channel: string) =>
    text.filter((line) => line.includes(`,${channel}=`)).length

  it('writes a state on the sample it changes and not while it holds', () => {
    const steady = {
      surfaces: [0.02, 0.02, 0, 0, 0, 0],
      master: 'gun',
      declutter: 0,
      heaters: 2,
      amraams: 0,
      catapult: -1,
      stroke: -1,
      wire: 0,
      waving: false,
      lights: false,
      canopy: 0,
      fold: 0,
      probe: 0,
      bays: 0,
      damage: new Array(51).fill(0),
    }
    const text = lines([
      steady,
      steady,
      { ...steady, master: 'aim9', lights: true, heaters: 1 },
      { ...steady, master: 'aim9', lights: true, heaters: 1 },
    ])
    for (const channel of [
      'Surfaces',
      'Declutter',
      'Amraams',
      'Catapult',
      'Stroke',
      'Wire',
      'Waving',
      'Canopy',
      'Fold',
      'Probe',
      'Bays',
      'Damage',
    ])
      expect(count(text, channel), channel).toBe(1)
    for (const channel of ['Master', 'Lights', 'Heaters'])
      expect(count(text, channel), channel).toBe(2)
    expect(text[2]).toContain(',Master=aim9')
    expect(text[2]).toContain(',Lights=1')
    expect(text[0]).toContain(',Surfaces=1|1|0|0|0|0') // degrees, whole
    expect(text[0]).toContain(`,Damage=${new Array(51).fill(0).join('|')}`)
  })

  it('writes the pedal every sample, like the stick', () => {
    const text = lines([{ pedal: 0.2 }, { pedal: 0.2 }, { pedal: -0.1 }])
    expect(count(text, 'Pedal')).toBe(3)
  })

  it('writes a message on the sample it was raised on, escaped, and the ejection once', () => {
    const text = lines([
      { radio: ['#8fd0ff Tower, 701, ready'], notice: ['BINGO FUEL'] },
      {},
      { eject: true },
      { eject: true },
    ])
    expect(text[0]).toContain(',Radio=#8fd0ff Tower\\, 701\\, ready')
    expect(text[0]).toContain(',Notice=BINGO FUEL')
    expect(count(text, 'Radio')).toBe(1)
    expect(count(text, 'Eject')).toBe(1)
  })

  // A pull the server's kill overtook leaves the seat unfired: held, the 1
  // read as an ejection to the death and past it.
  it('writes the seat clearing, and a later life’s ejection again', () => {
    const text = lines([{ eject: true }, { eject: true }, {}, {}, { eject: true }])
    expect(text.map((line) => /,Eject=(\d)/.exec(line)?.[1] ?? null)).toEqual(
      ['1', null, '0', null, '1']
    )
  })
})

describe('a multiplayer remote is recorded, not just tracked (#163/#164)', () => {
  // In the first human-versus-human match the opponent emptied all 578 rounds
  // and put rounds into the player, and the recording carried neither: a
  // remote was written as position and attitude alone, so the debrief reported
  // "no Rounds channel - cannot tell whether it fired" and "rounds taken 0"
  // for a pilot who had been hit.
  it('carries what he shot and what landed on him', () => {
    const out = channels({ spent: 578, struck: 14, speed: 240 })
    expect(out.rounds).toBe(578)
    expect(out.struck).toBe(14)
  })

  it('carries his true airspeed, so it need not be derived from position', () => {
    // #161: a track with no TAS is finite-differenced, and its extremes are
    // fiction - 2,812 kt over frames whose recorded truth never passed 656.
    const out = channels({ speed: 243.7 })
    expect(out.tas).toBeCloseTo(243.7, 3)
  })

  it('reports an unfired, unhurt jet as zero rather than omitting the channels', () => {
    // An absent channel and a zero are different claims: a debrief must be
    // able to say "he did not shoot", not merely "I cannot tell".
    const out = channels({})
    expect(out.rounds).toBe(0)
    expect(out.struck).toBe(0)
    expect(out.burning).toBe(false)
    expect(out.leak).toBe(0)
  })

  // #164: the two channels a debrief CANNOT reconstruct from the pose stream.
  // #44 measured debrief.py's derived nose disagreeing with the recorded AOA by
  // up to 80 degrees, which is why these are sent rather than inferred.
  it('carries his alpha and his g, which cannot be derived', () => {
    const out = channels({ aoa: 14, g: 6.4 })
    expect(out.aoa).toBe(14)
    expect(out.g).toBeCloseTo(6.4, 3)
  })

  it('carries his sideslip, and reads it as none when the wire says nothing', () => {
    expect(channels({ beta: -7 }).beta).toBe(-7)
    expect(channels({}).beta).toBe(0)
  })

  it('carries his speed brake, so a replay can draw it, and reads it stowed when the wire says nothing', () => {
    expect(channels({ speedbrake: 1 }).speedbrake).toBe(1)
    expect(channels({}).speedbrake).toBe(0)
  })

  it('reports a wings-level jet as zero alpha and one g rather than omitting them', () => {
    // Same rule as rounds/struck above: an absent channel and a zero are
    // different claims. A remote whose pose predates the widening reads 0.
    const out = channels({})
    expect(out.aoa).toBe(0)
    expect(out.g).toBe(0)
  })

  it('keeps a negative g and a negative alpha, which a pushover produces', () => {
    const out = channels({ aoa: -4, g: -1.2 })
    expect(out.aoa).toBe(-4)
    expect(out.g).toBeCloseTo(-1.2, 3)
  })

  it('reads burning off either engine fire, as the ownship does', () => {
    expect(channels({ burn: [0, 0.4] }).burning).toBe(true)
    expect(channels({ burning: true }).burning).toBe(true)
    expect(channels({ burn: [0, 0] }).burning).toBe(false)
  })

  it('names his radar mode from the emitter byte', () => {
    expect(channels({}, { mode: 0, target: -1 }).radar).toBe('sil')
    expect(channels({}, { mode: 1, target: -1 }).radar).toBe('rws')
    expect(channels({}, { mode: 2, target: 3 }).radar).toBe('stt')
    expect(channels({}).radar).toBe('sil') // no emitter report is silence, not a guess
  })

  it('records his lock only when it is on us', () => {
    // The emitter byte names one slot. Recording his lock on a third party
    // would be a claim about a fight this client cannot see.
    expect(channels({}, { mode: 2, target: 3 }, 3).lock).toBe(1)
    expect(channels({}, { mode: 2, target: 5 }, 3).lock).toBeUndefined()
    expect(channels({}, { mode: 2, target: 3 }).lock).toBeUndefined()
  })

  it('is written through the recorder onto his own object line', () => {
    // End to end: the mapping reaches the file as the delta-suppressed battle
    // block, on the remote's object, not the ownship's.
    const text = acmi(
      [
        {
          time: 0,
          objects: [
            jet({
              id: 11,
              label: 'Chris',
              data: channels({ spent: 120, struck: 3, speed: 250 }),
            }),
          ],
        },
        {
          time: 0.1,
          objects: [
            jet({
              id: 11,
              label: 'Chris',
              data: channels({ spent: 245, struck: 3, speed: 251 }),
            }),
          ],
        },
      ],
      new Date(0),
      'Mochi Air: furball'
    )
    expect(text).toContain('Rounds=120')
    expect(text).toContain('Rounds=245') // the step IS the burst
    expect(text).toContain('Struck=3')
    expect(text).toMatch(/TAS=25[01]/)
  })
})

// The gun's near miss (#33 debrief). Struck counts what connected, so a burst
// that hits is fully described and a burst that misses said nothing at all —
// which is backwards, because the miss is the one a pilot learns from.
describe('a burst that misses is recorded, not just one that hits', () => {
  const jet = (
    graze?: number,
    miss?: { ahead: number; above: number; right: number }
  ): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data: { rounds: 500, ...(graze !== undefined ? { graze, miss } : {}) },
  })
  const flown = (samples: (Sample['objects'][number] | undefined)[]) =>
    acmi(
      samples.map((o, n) => ({ time: n * 0.1, objects: o ? [o] : [] })),
      new Date(0),
      't'
    )
      .split('\n')
      .filter((l) => l.startsWith('1,T='))

  it('writes the gap and the direction it went past', () => {
    const mine = flown([jet(4.2, { ahead: 1.5, above: -4, right: 0.6 })])
    expect(mine[0]).toContain('Graze=4.2')
    expect(mine[0]).toContain('Miss=1.5|-4|0.6')
  })

  it('writes it again only when the burst gets closer', () => {
    const mine = flown([
      jet(9, { ahead: 0, above: -9, right: 0 }),
      jet(9, { ahead: 0, above: -9, right: 0 }),
      jet(3, { ahead: 0, above: -3, right: 0 }),
    ])
    expect(mine[0]).toContain('Graze=9')
    expect(mine[1]).not.toContain('Graze=') // unchanged: suppressed, like every other channel
    expect(mine[2]).toContain('Graze=3')
    expect(mine[2]).toContain('Miss=0|-3|0')
  })

  it('clears when the burst ends, so the next one starts clean', () => {
    // Without this a reader takes the last burst's miss as the current one,
    // which is worse than no channel: it is a wrong answer with no warning.
    const mine = flown([jet(4, { ahead: 0, above: -4, right: 0 }), jet()])
    expect(mine[0]).toContain('Graze=4')
    expect(mine[1]).toContain('Graze=')
    expect(mine[1]).not.toContain('Graze=4')
  })

  it('records a graze as zero rather than dropping the channel', () => {
    // Zero is a real reading: the round touched the skin. It must not be
    // confused with "no burst", which is why the two are written differently.
    const mine = flown([jet(0, { ahead: 0.2, above: 0, right: 1.1 })])
    expect(mine[0]).toContain('Graze=0')
    expect(mine[0]).toContain('Miss=0.2|0|1.1')
  })

  it('ships outside developer builds', () => {
    // The line the recorder already draws: fuel and rounds ship because "what
    // did that fight cost me" is a debrief question every pilot asks, while
    // the control-law channels and the bot's doctrine stay behind DEV_MODE.
    // "Why did I miss" belongs with the former, and nothing here exposes an
    // internal. Nothing in acmi.ts gates it, and this says so out loud.
    const mine = flown([jet(4, { ahead: 0, above: -4, right: 0 })])
    expect(mine[0]).toContain('Graze=4')
  })
})

// Why a lock broke (task: the seeker's frame-rate artefact). Seeker=loose says
// THAT it went ballistic; without Reason a debrief cannot tell a seeker the
// target out-turned from one that lost its own picture, which is how five
// locks broken at half the real ceiling read as five ordinary misses.
describe('a missile records why its lock broke', () => {
  const round = (
    seeker: string,
    reason?: string,
    rate?: number
  ): Sample['objects'][number] => ({
    id: 164,
    x: 0,
    y: 1000,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'AIM-9M',
    label: '9M',
    colour: 'Red',
    kind: 'Weapon+Missile',
    round: { shooter: 2, target: 1, seeker, reason, rate },
  })
  const flown = (samples: Sample['objects'][number][]) =>
    acmi(
      samples.map((o, n) => ({ time: n * 0.1, objects: [o] })),
      new Date(0),
      't'
    )
      .split('\n')
      .filter((l) => l.startsWith('a4,T='))

  it('writes the reason and the rate the seeker measured, once', () => {
    const mine = flown([
      round('track'),
      round('loose', 'rate', 0.4127),
      round('loose', 'rate', 0.4127),
    ])
    expect(mine[0]).not.toContain('Reason=')
    expect(mine[1]).toContain('Seeker=loose')
    expect(mine[1]).toContain('Reason=rate')
    expect(mine[1]).toContain('Rate=0.413')
    expect(mine[2]).not.toContain('Reason=') // unchanged: suppressed
  })

  it('writes a reason with no rate for a cold launch', () => {
    const mine = flown([round('loose', 'cold')])
    expect(mine[0]).toContain('Reason=cold')
    expect(mine[0]).not.toContain('Rate=')
  })
})

// The recorder says in advance whether it will keep a sample, so a caller that
// drains something to build one (the bandit's decision journal) drains only
// on a frame that is kept. Before this, recording_sample() built every frame
// and the recorder kept one in eight: the journal lost the other seven.
it('a sample is due once per interval, and add keeps exactly the due ones', () => {
  const recorder = new Recorder(0, 8)
  expect(recorder.due(0)).toBe(true)
  recorder.add(0, [])
  expect(recorder.due(0.05)).toBe(false)
  expect(recorder.due(0.1)).toBe(false)
  expect(recorder.due(0.125)).toBe(true)
  recorder.add(0.05, [])
  recorder.add(0.1, [])
  expect(recorder.length).toBe(1)
  recorder.add(0.125, [])
  expect(recorder.length).toBe(2)
  expect(recorder.due(0.2)).toBe(false)
  expect(recorder.due(0.25)).toBe(true)
})

// A match's core starts at time 0 with the jet where this client put it, and
// takes the match's clock and the server's place for it with the first
// correction. The samples are taken inside sync_core, before the frame's
// ships_pose, so the ships' clock has to be moved there first.
describe('the opening of a match recording', () => {
  const VERSION = 7
  const block = () => {
    const frame = lift('net_frame')
    const [from, to] = [frame.indexOf('\tconst predicting='), frame.indexOf('\t} else {\n\t\tconst own=net.own();')]
    expect([from > 0, to > from]).toEqual([true, true])
    return frame.slice(from, to) + '\t}'
  }
  // A match flown a frame at a time: the step reads the jet back and then poses
  // the ships, as fly_player does, and the server's word is taken after it.
  const match = (model: number, multiplayer = true) =>
    new Function(
      'THREE',
      `const MULTIPLAYER=${multiplayer}, STATE={ time:0 }, _v=new THREE.Vector3(), render_offset=new THREE.Vector3(), c=null, sequence=0, crash_t=0, flight_active=true;
       const ownship={ pos:new THREE.Vector3(0,4572,0), q:new THREE.Quaternion(), group:new THREE.Group() }, kept=[];
       let carrier_time=0, clock=0, height=4572, marked_steps=0, word=null;
       const net=${multiplayer} ? { cored:true, welcome:{ spawn:{ model:${model} } }, correction(){ const w=word; word=null; return w; } } : null;
       const flight_version=()=>${VERSION}, flight_mark=()=>{}, flight_get=()=>[clock], presented=(o)=>o.pos, ships_pose=(t)=>{ carrier_time=t; };
       const flight_ack=(sequence,core)=>{ [clock,height]=core; return 0; };
       ${/\nlet reconciled=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('recording_held')}
       const sync_core=()=>{ ownship.pos.y=height; if(!recording_held()) kept.push([+carrier_time.toFixed(2),height]); };
       const correct=()=>{ ${block()} };
       return { kept, frame(told){ clock+=0.02; sync_core(); ships_pose(clock); word=told?{ sequence:1, core:told }:null; if(net) correct(); } };`
    )(THREE) as { kept: number[][]; frame(told?: number[]): void }

  it("waits for the server's first correction, and opens on the match's clock and the server's place", () => {
    const flown = match(VERSION)
    flown.frame()
    flown.frame()
    expect(flown.kept).toEqual([])
    flown.frame([146, 39])
    flown.frame()
    expect(flown.kept).toEqual([
      [146, 39],
      [146, 39],
    ])
  })

  it('does not wait on a server flying another model, which never corrects this one, nor in single player', () => {
    for (const flown of [match(VERSION + 1), match(VERSION, false)]) {
      flown.frame()
      flown.frame()
      expect(flown.kept).toEqual([
        [0, 4572],
        [0.02, 4572],
      ])
    }
  })

  it('is asked of every sample, and again of each mission', () => {
    expect(lift('recording_sample')).toMatch(/^function recording_sample\(\)\{\n\tif\([^\n]*\|\|recording_held\(\)\) return;\n/)
    expect(source).toMatch(/recorder\.clear\(\); ships_written=-Infinity; own_missed=true; reconciled=false;/)
  })
})

// The ownship's death in the recording. The core is not stepped through the
// crash and crash_ownship hides the jet and zeroes its speed, so a recorder
// that kept sampling it wrote the same still airframe at 0 kt for three
// seconds, which the debrief read as the pilot's slowest moment. It is written
// once, on the first kept sample after the death, and not again that life.
describe("the ownship's death in the recording", () => {
  // A stand-in for the two globals own_record reads, driven as the engine
  // drives them: crash_ownship starts a death, a respawn ends it.
  const life = () =>
    new Function(
      `let crash_t=0, own_written=false, own_missed=true;\n${lift('own_record')}\nreturn { record:own_record, crash:()=>{ crash_t=3; own_written=false }, respawn:()=>{ crash_t=0 } };`
    )() as { record(due: boolean): string; crash(): void; respawn(): void }

  it('writes a flying jet every sample, its death once, and nothing after', () => {
    const own = life()
    expect([own.record(true), own.record(false)]).toEqual(['alive', 'alive'])
    own.crash()
    // Samples the recorder will drop do not count: the death is written on the first KEPT one.
    expect([own.record(false), own.record(false), own.record(true)]).toEqual([
      'death',
      'death',
      'death',
    ])
    expect([own.record(true), own.record(false), own.record(true)]).toEqual([
      'gone',
      'gone',
      'gone',
    ])
    own.respawn()
    expect(own.record(true)).toBe('alive')
    own.crash()
    expect([own.record(true), own.record(true)]).toEqual(['death', 'gone']) // a second life's death is written too
  })

  // A replay reads the end of a life from the first sample without the jet, and
  // a tab hidden through the wait takes none.
  it('leaves the jet out of at least one sample between two lives', () => {
    const own = life()
    own.crash()
    expect(own.record(true)).toBe('death')
    own.respawn()
    expect([own.record(false), own.record(true), own.record(true)]).toEqual([
      'gone',
      'gone',
      'alive',
    ])
  })

  it('is wired where the engine samples and where the jet dies', () => {
    expect(source).toMatch(/function crash_ownship\(why,killer,intact=false,wreck=0\)\{ if\(lost\(\)\) return; crash_t=3\.0; own_written=false;/)
    const sample = lift('recording_sample')
    expect(sample).toMatch(/const due=recorder\.due\(sim_time\);[^\n]*\n\tif\(!due\) return;[^\n]*\n\tconst own=own_record\(due\);/)
    expect(sample).toMatch(/tas:own==="death"\?undefined:airspeed\(out\[STATE\.mach\]\|\|0,ownship\.pos\.y\)/)
    expect(sample).toMatch(/\n\tif\(own!=="gone"\) add\(ownship,1,/)
    expect(source).toContain('recorder.clear(); ships_written=-Infinity; own_missed=true;') // a fresh recording opens on the jet
  })

  it('leaves the zeroed speed out of the death sample, so the file keeps the last true reading', () => {
    const text = acmi(
      [
        { time: 0, objects: [jet({ data: { tas: 120 } })] },
        { time: 0.125, objects: [jet({ data: { fate: 'missile' } })] },
      ],
      new Date(0),
      't'
    )
    const lines = text.split('\n').filter((l) => l.startsWith('1,'))
    expect(lines[0]).toContain('TAS=120')
    expect(lines[1]).toContain('Fate=missile')
    expect(lines[1]).not.toContain('TAS=')
  })

  // A death a wreck claimed keeps its own mechanism in Fate and names the wreck
  // beside it; a death no wreck claimed names none.
  it('names the wreck that claimed a death beside its Fate', () => {
    const line = (data: Record<string, unknown>) =>
      acmi([{ time: 0, objects: [jet({ data })] }], new Date(0), 't').split('\n').find((l) => l.startsWith('1,')) ?? ''
    expect(line({ fate: 'eject', wreck: 7 })).toMatch(/Fate=eject[^\n]*,Wreck=7/)
    expect(line({ fate: 'eject' })).not.toContain('Wreck=')
    expect(line({ fate: 'eject', wreck: 0 })).not.toContain('Wreck=')
  })
})

// A round's motor burning on the rail (the store fire): the debrief reads which
// round burned and for how long, and a replay draws the fire at its station.
describe('a store fire is recorded', () => {
  const at = (time: number, cooking: string): Sample => ({
    time,
    objects: [
      {
        id: 1,
        x: 0,
        y: 1000,
        z: 0,
        roll: 0,
        pitch: 0,
        yaw: 0,
        name: 'FA-18C',
        label: 'P',
        colour: 'Blue',
        kind: 'Air+FixedWing',
        data: { struck: 3, burning: false, thrust: 0, cooking },
      },
    ],
  })

  it('writes the burning rounds when they change, and clears them', () => {
    const text = acmi(
      [at(0, ''), at(0.1, '9m9'), at(0.2, '9m9'), at(0.3, '')],
      new Date(0),
      't'
    )
    const lines = text.split('\n').filter((l) => l.includes('Cooking='))
    expect(lines).toHaveLength(3)
    expect(lines[1]).toContain('Cooking=9m9')
    expect(lines[2]).toMatch(/Cooking=(,|$)/)
  })

  it('carries a remote jet\'s burning rounds', () => {
    expect(channels({ cooking: ['9m2a', '120c4'] }).cooking).toBe('9m2a+120c4')
    expect(channels({}).cooking).toBe('')
  })
})

// A match's own AIM-120s fly on the server, and the client knows them only by
// their darts: the recording carries each under its launch number, so a
// replay's weapon view can ride it, with the seeker state and the target the
// server sends of his own rounds (#298).
describe("a match's own AIM-120s", () => {
  const recorded = (darts: Record<string, unknown>[], late = 0, slots: number[] = []) =>
    new Function(
      'darts',
      'late',
      'slots',
      `const list=[], net={ slot:3, darts, dartsAt:performance.now()-late }, theatre={ inward:null };
       const earth_point=(r,p)=>p, earth_vector=(r,v)=>v, DART_OBJECT=1048576;   // no degrees: the engine has none at module scope (#283)
       const remotes=new Map(slots.map((slot)=>[slot,{}])), ownship={}, dart_key=(n)=>n, dart_fired=new Map([[12,{ words:{ name:'Meteor', label:'METEOR' } }]]);
       const words_of=(words)=>words||{ name:'AIM-120C', label:'120C' };
       ${lift('DART_SEEKERS')}
       ${lift('darts_record')}
       darts_record(list,1); return list;`
    )(darts, late, slots) as Recorded[]
  const dart = (number: number, shooter: number, radar = true) => ({ position: [1000, 3000, 0], velocity: [300, 0, 0], shooter, radar, burning: true, number })
  it('are written from their darts, his alone and radar rounds alone, each under its number', () => {
    const list = recorded([dart(7, 3), dart(8, 5), dart(9, 3, false)])
    expect(list.map((o) => o.id)).toEqual([1048576 + 7])
    expect(list[0]).toMatchObject({ kind: 'Weapon+Missile', name: 'AIM-120C', label: '120C', yaw: 90, pitch: 0, round: { shooter: 1, motor: true } })
    expect(recorded([dart(12, 3)])[0]).toMatchObject({ name: 'Meteor', label: 'METEOR' }) // written as our own shot was
  })
  it('carry the seeker state and the jet each goes for, under the id that jet is recorded by', () => {
    const own = (extra: Record<string, unknown>) => ({ ...dart(7, 3), ...extra })
    const rounds = (darts: Record<string, unknown>[], slots: number[]) => recorded(darts, 0, slots).map((o) => o.round)
    expect(rounds([own({ seeker: 2, target: 5 })], [5])).toEqual([{ shooter: 1, motor: true, seeker: 'pitbull', target: 15 }])
    expect(rounds([own({ seeker: 3, target: 5 })], [])).toEqual([{ shooter: 1, motor: true, seeker: 'loose' }]) // a jet the client has not drawn
    expect(rounds([own({ seeker: 1, chaff: true, target: -1 })], [5])).toEqual([{ shooter: 1, motor: true, seeker: 'active' }]) // on chaff, active to the channel
    expect(rounds([own({ seeker: 3, reason: 'gimbal', target: -1 })], [])).toEqual([{ shooter: 1, motor: true, seeker: 'loose', reason: 'gimbal' }]) // gone loose, and why (#345)
  })
  it('are left out once the dart set is a second old', () => {
    expect(recorded([dart(7, 3)], 1500)).toEqual([])
  })
  it('are written with their parent, target, motor and seeker', () => {
    const line = acmi(
      [{ time: 0, objects: [{ id: 1048583, x: 0, y: 3000, z: 0, roll: 0, pitch: 0, yaw: 90, name: 'AIM-120C', label: '120C', colour: 'Blue', kind: 'Weapon+Missile', round: { shooter: 1, motor: true, seeker: 'pitbull', target: 15 } }] }],
      new Date(0),
      't'
    ).split('\n').find((l) => l.startsWith('100007,')) ?? ''
    expect(line).toContain('Parent=1')
    expect(line).toContain('LockedTarget=f')
    expect(line).toContain('Motor=1')
    expect(line).toContain('Seeker=pitbull')
  })
  // An AIM-120 gone loose is recorded as loose (#298): the channel read
  // "pitbull" for it, the phase test taking 3 for past 2.
  it("record a single player's AIM-120 gone loose as loose, and each seeker's state", () => {
    const bandit = { group: { visible: true } }
    const own = { group: { visible: true } }
    const word = (m: Record<string, unknown>, drawn = bandit, crash = 0) => new Function('m', 'bandit', 'ownship', 'crash_t', `${lift('seeing')}\n${lift('seeker_word')}\nreturn seeker_word(m);`)(m, drawn, own, crash) as string
    expect([0, 1, 2, 3, undefined].map((phase) => word({ kind: '120c', phase }))).toEqual(['midcourse', 'active', 'pitbull', 'loose', 'midcourse'])
    const heater = (extra: Record<string, unknown>) => ({ kind: '9m', loose: false, blind: 0, ...extra })   // as launch_missile lays one
    expect([word(heater({ target: bandit })), word(heater({ target: bandit, blind: 1 })), word(heater({ target: bandit, loose: true }))]).toEqual(['track', 'lure', 'loose'])
    // A 9M with nothing to hold is lost, not tracking (#298): fired with no target, or the bandit no longer drawn
    const gone = { group: { visible: false } }
    expect([word(heater({ target: null })), word(heater({ target: gone }), gone)]).toEqual(['loose', 'loose'])
    // the bandit's 9M on the pilot's jet holds him while he flies, and has nothing once he has crashed, though his jet is still drawn
    expect([word(heater({ target: own })), word(heater({ target: own }), bandit, 1.5)]).toEqual(['track', 'loose'])
    expect(lift('recording_sample')).toContain('\t\tconst seeker=seeker_word(m);')
  })
  it('are written on every sample of a match', () => {
    expect(lift('recording_sample')).toContain('\n\tif(MULTIPLAYER&&net) darts_record(list,recorded(ownship));')
  })
})

// The ships fire missiles of their own, and a recording holds each as it holds a
// jet's, so that a replay flies it from her launch smoke to its burst: single
// player's as its core tells them, a match's by the darts its server sends.
describe("the ships' missiles", () => {
  const recorded = (sent: Record<string, unknown>[], match = false, late = 0) =>
    new Function(
      'sent',
      'MULTIPLAYER',
      'late',
      'stores_written',
      `const list=[], theatre={ inward:null }, net=MULTIPLAYER?{ darts:sent, dartsAt:performance.now()-late }:null, ship_sent=MULTIPLAYER?[]:sent;
       const earth_point=(r,p)=>({ x:p.x+10000, y:p.y, z:p.z }), earth_vector=(r,v)=>v;   // the server's frame lies ten kilometres along from the engine's
       const FLEET=[{ key:'stevens' },{ key:'ford' },{ key:'zhuhai' }], sailing=[{ number:0, SHIP:{ key:'ford', side:'west' } },{ number:1, SHIP:{ key:'stevens', side:'west' } },{ number:2, SHIP:{ key:'zhuhai', side:'east' } }], home=sailing[0];
       let SHIP=home.SHIP; const with_ship=(b,f)=>{ const was=SHIP; SHIP=b.SHIP; try{ return f(b); } finally{ SHIP=was; } };
       ${/\nconst SHIP_OBJECT=[^\n]*\n/.exec(source)![0]}
       ${lift('ship_object')}
       ${lift('DART_SEEKERS')}
       ${/\nconst SHOT_OBJECT=[^\n]*\n/.exec(source)![0]}
       ${lift('shots_record')}
       shots_record(list); return list;`
    )(sent, match, late, written) as Recorded[]
  const shot = (over: Record<string, unknown> = {}) => ({ ship: 0, number: 0x8005, store: 'rim162', position: [1000, 300, 0], velocity: [300, 0, 0], burning: true, seeker: 0, target: 0, ...over })
  it('are each written under her number and their own, as hers, and name the jet they go for', () => {
    const list = recorded([shot(), shot({ ship: 1, number: 0x8001, store: 'rim116', seeker: 2, target: 1, burning: false }), shot({ ship: 2, number: 0x8002, store: 'hhq9', seeker: 3, target: 4 }), shot({ ship: 9 })])
    expect(list.map((o) => o.id)).toEqual([4194304 + 5, 4194304 + 32768 + 1, 4194304 + 65536 + 2]) // and none of a ship that is not at sea
    expect(list[0]).toMatchObject({ kind: 'Weapon+Missile', name: 'RIM-162', label: 'ESSM', colour: 'Blue', x: 1000, y: 300, z: 0, yaw: 90, pitch: 0 })
    expect(list[1]).toMatchObject({ name: 'RIM-116', colour: 'Blue' })
    expect(list[2]).toMatchObject({ name: 'HHQ-9', colour: 'Red' })
    const ship = Number(/\bSHIP_OBJECT=(\d+)/.exec(source)![1])
    expect(list.map((o) => o.round)).toEqual([
      { shooter: 3, motor: true, seeker: 'midcourse', target: 1 }, // the Ford keeps the 3 she had as the only ship
      { shooter: ship, motor: false, seeker: 'pitbull', target: 2 },
      { shooter: ship + 2, motor: true, seeker: 'loose' }, // after a drone, which no recording holds
    ])
  })
  it("are a match's darts from a ship, carried on to now, until the set is a second old", () => {
    const dart = (over: Record<string, unknown> = {}) => ({ ...shot(), shooter: -1, target: -1, ...over })
    const list = recorded([dart(), dart({ shooter: 3, ship: -1, number: 7 })], true, 500)
    expect(list.map((o) => o.id)).toEqual([4194304 + 5]) // a jet's is not hers
    expect(list[0].round).toEqual({ shooter: 3, motor: true }) // its seeker and its target are not sent
    expect(list[0].x).toBeGreaterThan(11000 + 140)
    expect(list[0].x).toBeLessThan(11000 + 200)
    expect(recorded([dart()], true, 1500)).toEqual([])
  })
  it('come back from a recording as the missiles they were', () => {
    const at = (x: number) => chart({ x, y: 300, z: 0 })
    const text = acmi([0, 0.1].map((time, k) => ({ time, objects: recorded([shot()]).map((o) => ({ ...o, ...at(1000 + 30 * k) })) })), new Date(0), 't')
    const [pose] = scene(parse(text), 0.05)
    expect(pose.id).toBe(4194304 + 5)
    expect(pose.properties).toMatchObject({ Type: 'Weapon+Missile', Parent: '3', LockedTarget: '1', Motor: '1', Seeker: 'midcourse' })
    expect([identity(pose.properties.Name), guidance(pose.properties.Name)]).toEqual(['rim162', 'radar'])
  })
  it('are written on every sample, in a match and alone', () => {
    expect(lift('recording_sample')).toMatch(/\n\tshots_record\(list\);/)
  })
})

// Two objects under one id are one object to a replay and to Tacview, so each
// kind a match's recording carries has a range of its own: the ownship, the
// bandit and the Ford below 10, every other ship SHIP_OBJECT past her place in the
// fleet, another pilot's jet 10 past his slot (seven
// bits on the wire), a missile MISSILE_OBJECT past its pool slot × 64 and its
// shot, a wreck one of 4096 past WRECK_OBJECT, and a splash past SPLASH_OBJECT.
describe('the recorded ids', () => {
  const constant = (name: string) => Number(new RegExp(`\\b${name}=(\\d+)[;,]`).exec(source)?.[1])
  it('give the jets, the missiles, the wrecks and the splashes ranges of their own', () => {
    expect(source).toContain('return { id:10+slot, label:')
    expect(source).toContain('list.push({ id:MISSILE_OBJECT+k*64+(m.shot%64), ')
    expect(source).toContain('recorded:WRECK_OBJECT+(wreck_count++%4096)')
    expect(source).toContain('id:SPLASH_OBJECT+splash_count++')
    expect(source).toContain('list.push({ id:DART_OBJECT+d.number, ')
    expect(source).toContain('list.push({ id:SHOT_OBJECT+one.ship*SHOTS+one.number%SHOTS, ')
    const pool = constant('MSL_MAX'), ship = constant('SHIP_OBJECT'), missile = constant('MISSILE_OBJECT'), wreck = constant('WRECK_OBJECT'), splash = constant('SPLASH_OBJECT'), dart = constant('DART_OBJECT')
    const bomb = constant('BOMB_OBJECT'), shot = constant('SHOT_OBJECT'), shots = constant('SHOTS')
    for (const value of [pool, ship, missile, wreck, splash, dart, bomb, shot, shots]) expect(Number.isInteger(value)).toBe(true)
    const ranges = [[1, 3], [10, 10 + 127], [ship, ship + SHIPS.length - 1], [missile, missile + (pool - 1) * 64 + 63], [wreck, wreck + 4095], [splash, dart - 1], [dart, dart + 65535], [bomb, shot - 1], [shot, shot + 128 * shots - 1]] // a match's splashes stay far short of a million
    for (let k = 1; k < ranges.length; k++) expect(ranges[k][0], `range ${k}`).toBeGreaterThan(ranges[k - 1][1])
  })
})

// The landing channels: the path flown against the ball or the PAPI, each
// touchdown, and whether the ATC held the throttle.
describe('landing', () => {
  const jet = (data: Sample['objects'][number]['data']): Sample['objects'][number] => ({
    id: 1,
    x: 0,
    y: 100,
    z: 0,
    roll: 0,
    pitch: 0,
    yaw: 0,
    name: 'FA-18C',
    label: 'P',
    colour: 'Blue',
    kind: 'Air+FixedWing',
    data,
  })

  it('writes the approach every sample, clears it once on leaving, and writes a touchdown and the ATC on change', () => {
    const on = { surface: 'carrier', along: 1398.4, deviation: 0.083, right: -0.44 }
    const text = acmi(
      [
        { time: 0, objects: [jet({ approach: on, autothrottle: false })] },
        { time: 0.1, objects: [jet({ approach: { ...on, along: 1350.6 }, autothrottle: true })] },
        { time: 0.2, objects: [jet({ autothrottle: true, touchdown: '0.15|carrier|3.21|1.4|-11.8|0.6' })] },
        { time: 0.3, objects: [jet({ autothrottle: false })] },
      ],
      new Date(0),
      't'
    )
    const mine = text.split('\n').filter((l) => l.startsWith('1,T='))
    expect(mine[0]).toContain('Approach=carrier|1398|0.08|-0.4') // every sample on the approach
    expect(mine[1]).toContain('Approach=carrier|1351|0.08|-0.4')
    expect(mine[2]).toMatch(/Approach=(,|$)/) // off it: cleared once with an empty field
    expect(mine[3]).not.toContain('Approach=') // and not again
    expect(mine[2]).toContain('Touchdown=0.15|carrier|3.21|1.4|-11.8|0.6')
    expect(mine[3]).not.toContain('Touchdown=')
    expect(mine[0]).toContain('Autothrottle=0')
    expect(mine[1]).toContain('Autothrottle=1')
    expect(mine[2]).not.toContain('Autothrottle=') // unchanged: suppressed
    expect(mine[3]).toContain('Autothrottle=0')
  })

  // The two frames' signs, against a jet placed by hand: the debrief reads
  // these numbers as truth, and a flipped sign reads as a coherent wrong pass.
  const frames = (carrier: object | null, airport: object | null, p: { x: number; y: number; z: number }, shift = 0) =>
    new Function(
      'carrier_ols', 'airports', 'ship_glide', 'PAPI_AT', 'TAKEOFF_AT', 'PAPI_LIFT', 'FINAL', 'D2R', 'p', 'earth_point', 'earth_vector', 'theatre',
      `const hook_ride = () => undefined\n${lift('ols_dev')}}\n${lift('runway_aim')}\n${lift('landing_frames')}\nreturn landing_frames(p);` // ols_dev closes on a line of its own, which lift leaves out
    )(carrier, airport ? [airport] : [], glide, 320, 55, 0.75, { slope: 3 }, Math.PI / 180, p, (_: unknown, v: { x: number }) => ({ ...v, x: v.x + shift }), (_: unknown, v: object) => ({ ...v }), {}) as {
      surface: string; along: number; deviation: number; right: number; dx: number; dz: number
    }[]

  it("reads the carrier's frame as the LSO does: along short of the lens's touchdown, deviation + high, right + right", () => {
    // the ship heading north (-z): the approach axis points aft, +z; the jet a kilometre astern, 10 m east of the line
    const o = { tdx: 0, tdz: 0, apx: 0, apz: 1, dy: 20 }
    const [a] = frames(o, null, { x: 10, y: 20 + HOOK.below + Math.tan((3.5 * Math.PI) / 180) * (1000 + HOOK.aft), z: 1000 })
    expect(a.surface).toBe('carrier')
    expect(a.along).toBeCloseTo(1000, 6)
    expect(a.deviation).toBeCloseTo(0, 6) // the hook on the lens's slope
    expect(a.right).toBeCloseTo(10, 6) // flying north, east is right
    expect(a.dx).toBeCloseTo(0, 6)
    expect(a.dz).toBe(-1) // flown up the approach, against the axis
    const [high] = frames(o, null, { x: 10, y: 120, z: 1000 }) // 100 m over the deck a kilometre out: 5.5 degrees
    expect(high.deviation).toBeGreaterThan(0)
  })

  it("reads the runway's frame on the PAPI's 3 degrees from its lights at the touchdown", () => {
    // landing north (-z) from a takeoff spot at the origin: the PAPI's touchdown 265 m up the runway; the jet 1 km short, 5 m west
    const ap = { dir: { x: 0, z: -1 }, start: { x: 0, z: 0 }, sy: 2.2 }
    const [a] = frames(null, ap, { x: -5, y: 0.75 + Math.tan((3 * Math.PI) / 180) * 1000, z: -265 + 1000 })
    expect(a.surface).toBe('runway')
    expect(a.along).toBeCloseTo(1000, 6)
    expect(a.deviation).toBeCloseTo(0, 6)
    expect(a.right).toBeCloseTo(-5, 6) // west of the line, landing north: left
    const [low] = frames(null, ap, { x: 0, y: 20, z: 735 })
    expect(low.deviation).toBeLessThan(0)
    // the frame flown settled 500 m west of the chart the field is laid in: the field stands 500 m east in it
    const [moved] = frames(null, ap, { x: 495, y: 0.75 + Math.tan((3 * Math.PI) / 180) * 1000, z: -265 + 1000 }, 500)
    expect(moved.along).toBeCloseTo(1000, 6)
    expect(moved.right).toBeCloseTo(-5, 6)
  })

  it('is fed by the engine, the touchdown recorded before the verdict can end the flight', () => {
    expect(lift('recording_sample')).toContain('approach:approach_now(), autothrottle:atc_on, ...(due&&touch_events.length?{touchdown:touch_events.splice(0).join(";")}:{})')
    const verdict = lift('verdict')
    expect(verdict.indexOf('touch_record(')).toBeGreaterThan(0)
    expect(verdict.indexOf('touch_record(')).toBeLessThan(verdict.indexOf('return die()'))
  })
})
