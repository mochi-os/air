// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  type Arms,
  barrel,
  type Battery,
  CLOUD,
  due,
  type Fire,
  flies,
  floats,
  hovers,
  leaves,
  left,
  lids,
  opened,
  quiet,
  read,
  reel,
  shot,
  standing,
  stands,
  thrown,
  told,
  wound,
  written,
} from './arms'
import { MISSILES } from './missiles'
import { type Contract, read as ship_read } from './ship'

const arms = (more: Partial<Arms>): Arms => ({
  ship: 0,
  aim: [],
  launch: [],
  fire: [],
  burst: [],
  decoys: [],
  filled: [],
  struck: [],
  gone: [],
  ...more,
})
const aim = (
  time: number,
  train: number,
  elevation = 0,
  rates: [number, number] = [0, 0],
  mount = 'gun',
  lasts: [number, number] = [1, 1]
) => ({ mount, time, train, elevation, rates, lasts })
const heard = (
  now: number,
  more: Partial<Arms>,
  battery: Battery = quiet()
) => {
  told(battery, arms(more), now)
  return battery
}

describe('read', () => {
  it('takes the form the servers send', () => {
    const sent = {
      ship: 2,
      aim: [
        ['gun', 10, 40, 12, 20, -5, 0.25, 7],
        ['gun', 10, 40, 12, 20, -5], // as a recording from before a turn said how long it lasts
      ],
      launch: [
        ['cells_forward', 7, 11.5, 300, 17],
        ['cells_forward', 8, 12.5, 301], // as a recording from before it said which missile
      ],
      fire: [['gun', 12, 4, 0.7, 900]],
      burst: [[1, 2, 3, 13, 3]],
      decoys: [['decoy_port', 2, 14, 100, 60, 5, 17]],
      filled: [['launcher_bow', 612.5]],
      struck: [[16.25, 40.5, 12, -3.25]],
      gone: [['ceptor', 3]],
      radar: [15, 1, [0, 3], [3], 12700],
    }
    expect(read(JSON.parse(JSON.stringify(sent)))).toEqual({
      ship: 2,
      aim: [
        aim(10, 40, 12, [20, -5], 'gun', [0.25, 1]),
        aim(10, 40, 12, [20, -5]),
      ],
      launch: [
        { from: 'cells_forward', number: 7, time: 11.5, round: 300, kind: 17 },
        { from: 'cells_forward', number: 8, time: 12.5, round: 301 },
      ],
      fire: [{ mount: 'gun', time: 12, rounds: 4, rate: 0.7, speed: 900 }],
      burst: [{ at: [1, 2, 3], time: 13, charge: 3 }],
      decoys: [
        {
          from: 'decoy_port',
          number: 2,
          time: 14,
          at: [100, 60, 5],
          bloom: 17,
        },
      ],
      filled: [{ mount: 'launcher_bow', time: 612.5 }],
      struck: [{ time: 16.25, at: [40.5, 12, -3.25] }],
      gone: [['ceptor', 3]],
      radar: {
        time: 15,
        searching: true,
        followed: [0, 3],
        jammed: [3],
        hides: 12700,
      },
    })
    expect(read({ ship: 0 })).toEqual(arms({}))
  })

  it('refuses what is none, and leaves out rows that do not hold', () => {
    for (const bad of [
      null,
      1,
      'arms',
      [],
      {},
      { ship: -1 },
      { ship: 1.5 },
      { ship: '0' },
    ])
      expect(read(bad)).toBeNull()
    const got = read({
      ship: 0,
      aim: [
        ['gun', 1, 2, 3, 4],
        ['gun', 1, NaN, 3, 4, 5],
        [7, 1, 2, 3, 4, 5],
        ['', 1, 2, 3, 4, 5],
        null,
      ],
      launch: 'x',
      fire: [['gun', 1, '2', 3, 4]],
      burst: [[1, 2, 3, Infinity, 5]],
      filled: [['launcher_bow'], [3, 4], ['launcher_bow', '5']],
      struck: [[1, 2, 3], [1, 2, null, 4], ['gun', 1, 2, 3, 4], 5],
    })
    expect(got).toEqual(arms({}))
  })

  it('takes no word of her radars that does not hold, nor a slot that is none', () => {
    for (const bad of [1, 'on', [], [1, 1, [], []], [NaN, 1, [], [], 0], [1, 1, [], [], '9']])
      expect(read({ ship: 0, radar: bad })).toEqual(arms({}))
    expect(read({ ship: 0, radar: [1, 2, 'x', [1, -1, 1.5, '2'], -5] })!.radar).toEqual({ time: 1, searching: false, followed: [], jammed: [1], hides: 0 })
  })

  it('keeps the latest word of her radars, whatever order it comes in, and leaves it out of a recording', () => {
    const word = (time: number, searching: boolean) => ({ time, searching, followed: [], jammed: [], hides: 0 })
    const battery = heard(10, { radar: word(10, true) })
    expect(battery.radar?.searching).toBe(true)
    heard(12, { radar: word(12, false) }, battery)
    heard(12.1, { radar: word(11, true) }, battery)
    heard(13, {}, battery)
    expect(battery.radar).toEqual(word(12, false))
    expect(quiet().radar).toBeNull()
    expect(written([arms({ radar: word(12, false) })], 12)).not.toContain('radar')
  })

  it('holds every number within what it can be, and the lists within a length', () => {
    const got = read({
      ship: 0,
      fire: [
        ['gun', 0, 1e9, 1e9, 1e9],
        ['gun', 0, 5, 0, 0],
      ],
      burst: [[1e30, 0, 0, 0, 1e9]],
      struck: [[1, 1e30, -1e30, 3]],
      decoys: [['d', 1, 50, 0, 0, 0, 20]],
      gone: Array.from({ length: 5000 }, (_, k) => ['c', k]),
    })!
    expect(got.fire[0]).toMatchObject({ rounds: 10000, rate: 200, speed: 3000 })
    expect(got.fire[1].rate).toBeGreaterThan(0)
    expect(got.burst[0]).toMatchObject({ at: [1e7, 0, 0], charge: 1000 })
    expect(got.struck[0].at).toEqual([200, -200, 3])
    expect(got.decoys[0].bloom).toBeGreaterThan(50)
    expect(got.gone).toHaveLength(256)
  })
})

describe('stands', () => {
  it('rests until told, comes over smoothly, carries on for a second and then holds', () => {
    const battery = heard(100, { aim: [aim(100, 40, 10, [20, 0])] })
    expect(stands(quiet(), 'gun', 100)).toEqual([0, 0])
    expect(stands(battery, 'gun', 100)[0]).toBeCloseTo(0, 6)
    expect(stands(battery, 'gun', 100.25)).toEqual([45, 10])
    expect(stands(battery, 'gun', 100.75)[0]).toBeCloseTo(55, 6)
    expect(stands(battery, 'gun', 109)[0]).toBeCloseTo(60, 6)
    expect(stands(battery, 'launcher', 101)).toEqual([0, 0])
  })

  it('stops where a turn is told to end, each way by itself, and passes that by nothing', () => {
    const battery = heard(100, { aim: [aim(100, -14, 10)] }) // laid, and now going back to rest
    told(battery, arms({ aim: [aim(101, -14, 10, [100, -100], 'gun', [0.14, 0.1])] }), 101.05)
    const seen = Array.from({ length: 300 }, (_, k) => stands(battery, 'gun', 101.05 + k / 100))
    expect(Math.max(...seen.map(([train]) => train))).toBeLessThan(1e-9)
    expect(Math.min(...seen.map(([, elevation]) => elevation))).toBeGreaterThan(-1e-9)
    expect(seen[299][0]).toBeCloseTo(0, 9)
    expect(seen[299][1]).toBeCloseTo(0, 9)
  })

  it('never jumps as a correction comes in, whatever it is and however late', () => {
    const battery = quiet()
    let was = 0
    let most = 0
    for (let k = 0; k <= 600; k++) {
      const now = 100 + k / 100
      if (k % 50 === 0)
        told(
          battery,
          arms({
            aim: [
              aim(now - 0.12, 30 * Math.sin(k / 40), 0, [
                12 * Math.cos(k / 40),
                0,
              ]),
            ],
          }),
          now
        )
      const [train] = stands(battery, 'gun', now)
      if (k) most = Math.max(most, Math.abs(train - was))
      was = train
    }
    expect(most).toBeGreaterThan(0.1)
    expect(most).toBeLessThan(2.5) // degrees in a hundredth of a second: 30 degrees eased in over a quarter
  })

  it('leaves out a report overtaken by a newer one', () => {
    const battery = heard(100, { aim: [aim(100, 40)] })
    told(battery, arms({ aim: [aim(99.5, -90)] }), 100.1)
    expect(stands(battery, 'gun', 101)[0]).toBe(40)
  })
})

describe('lids', () => {
  const cell = (
    group: string,
    number: number,
    x: number,
    hinge: number | null = 90
  ) => ({
    group,
    number,
    pattern: 'p',
    position: [x, 10, 0] as [number, number, number],
    hinge,
    open: hinge === null ? null : 100,
  })
  const ship = {
    cells: [
      cell('forward', 1, 40),
      cell('forward', 2, 46),
      cell('ceptor', 1, 30, null),
    ],
    vents: [
      cell('forward', 1, 41),
      cell('forward', 2, 47),
      cell('after', 1, 45),
    ],
  }
  const launch = (from: string, number: number, time = 100) => ({
    from,
    number,
    time,
    round: 1,
  })

  it('open by the time the missile leaves, stand, and shut', () => {
    expect(
      [98.9, 99, 99.5, 100, 101.9, 103.5, 105, 106].map((t) => opened(100, t))
    ).toEqual([0, 0, 0.5, 1, 1, 0.5, 0, 0])
  })

  it('open the cell and the hatch of its group nearest it, and no other', () => {
    const battery = heard(98.5, { launch: [launch('forward', 2)] })
    expect([...lids(battery, ship, 99.5)]).toEqual([
      ['cells forward 2', 0.5],
      ['vents forward 2', 0.5],
    ])
    expect(lids(battery, ship, 98.6).size).toBe(0)
    expect(lids(battery, ship, 105.1).size).toBe(0)
  })

  it('stand as far open as the later of two launches has a hatch they share', () => {
    const shared = { cells: ship.cells, vents: [cell('forward', 1, 43)] }
    const battery = heard(98.5, {
      launch: [launch('forward', 1), launch('forward', 2, 103)],
    })
    expect(lids(battery, shared, 103).get('vents forward 1')).toBe(1)
    expect(lids(battery, shared, 104.9).get('cells forward 1')).toBeCloseTo(
      0.033,
      2
    )
  })

  it('lose a cover without a hinge as its missile leaves, for good, and to a newcomer too', () => {
    const battery = heard(99, { launch: [launch('ceptor', 1)] })
    expect(lids(battery, ship, 99.9).size).toBe(0)
    expect(lids(battery, ship, 100).get('cells ceptor 1')).toBe(1)
    expect(lids(battery, ship, 5000).get('cells ceptor 1')).toBe(1)
    expect(
      lids(heard(5000, { gone: [['ceptor', 1]] }), ship, 5000).get(
        'cells ceptor 1'
      )
    ).toBe(1)
  })

  it("take the covers off a launcher's tubes as their missiles leave, and put them on again once it is filled", () => {
    const [mouth, tube] = [
      [0, 10, 0] as [number, number, number],
      (n: number) => `cells launcher_port ${n}`,
    ]
    const armed = {
      ...ship,
      mounts: [
        { name: 'launcher_port', covers: 'port_covers', muzzles: [mouth, mouth, mouth] },
        { name: 'launcher', covers: 'covers', muzzles: [mouth, mouth, mouth] },
        { name: 'open', muzzles: [mouth] }, // one whose tubes have no covers
      ],
    }
    const off = (battery: Battery, now: number) => [
      ...lids(battery, armed, now).keys(),
    ]
    // told to a newcomer, then as it happens
    const battery = heard(90, { gone: [['launcher_port', 1]] })
    told(
      battery,
      arms({
        launch: [
          launch('launcher_port', 2),
          launch('launcher', 3),
          launch('open', 1),
          launch('ceptor', 1),
        ],
      }),
      99
    )
    expect(off(battery, 99.9)).toEqual([tube(1)])
    const all = ['cells ceptor 1', tube(1), tube(2), 'cells launcher 3']
    expect(off(battery, 100)).toEqual(all)
    expect(off(battery, 650)).toEqual(all)
    // filled, and in the same word its first missile since: the other launcher and the cell stay as they were
    told(
      battery,
      arms({
        filled: [{ mount: 'launcher_port', time: 700 }],
        launch: [launch('launcher_port', 3, 700)],
      }),
      700
    )
    expect(off(battery, 700)).toEqual([
      'cells ceptor 1',
      tube(3),
      'cells launcher 3',
    ])
    // the other filled, whose name begins the first's
    const other = heard(90, {
      gone: [
        ['launcher', 2],
        ['launcher_port', 1],
      ],
      launch: [launch('launcher', 3, 80), launch('launcher_port', 2, 80)],
    })
    told(other, arms({ filled: [{ mount: 'launcher', time: 700 }] }), 700)
    expect(off(other, 700)).toEqual([tube(1), tube(2)])
    expect(standing(battery, 0, 700).gone.sort()).toEqual([
      ['ceptor', 1],
      ['launcher', 3],
      ['launcher_port', 3],
      ['open', 1],
    ])
  })

  it('leave alone a launch from what is no cell of hers', () => {
    expect(
      lids(
        heard(99, { launch: [launch('launcher', 3), launch('forward', 9)] }),
        ship,
        100
      ).size
    ).toBe(0)
  })
})

describe('due', () => {
  const fire = (more: Partial<Fire> = {}): Fire => ({
    mount: 'gun',
    time: 100,
    rounds: 5,
    rate: 2,
    speed: 900,
    ...more,
  })
  const run = (battery: Battery, from: number, to: number, step = 1 / 60) => {
    const seen = { rounds: 0, launch: 0, thrown: 0, burst: 0, struck: 0, clouds: 0 }
    for (let t = from; t <= to; t += step) {
      const d = due(battery, t)
      seen.rounds += d.rounds.reduce((n, r) => n + r.count, 0)
      for (const k of ['launch', 'thrown', 'burst', 'struck', 'clouds'] as const)
        seen[k] += d[k].length
    }
    return seen
  }

  it('tells of every round of a burst once, whatever the frames', () => {
    for (const step of [1 / 144, 1 / 60, 1 / 13])
      expect(run(heard(99.9, { fire: [fire()] }), 99.9, 110, step).rounds).toBe(
        5
      )
    expect(
      run(heard(99.9, { fire: [fire({ rounds: 300, rate: 75 })] }), 99.9, 110)
        .rounds
    ).toBe(300)
    expect(
      [99.9, 100, 100.49, 100.5, 102, 200].map((t) => left(fire(), t))
    ).toEqual([0, 1, 1, 2, 5, 5])
    const battery = heard(99.9, { fire: [fire()] })
    const begun = [99.95, 100.01, 100.6, 101.2, 110].map((t) => due(battery, t).begun.length)
    expect(begun).toEqual([0, 1, 0, 0, 0]) // the burst itself is told once, as its first round leaves
    expect(shot(fire(), 99)).toBe(Infinity)
    expect(shot(fire(), 100.6)).toBeCloseTo(0.1, 6)
    expect(shot(fire(), 110)).toBeCloseTo(8, 6)
  })

  it('tells of what is heard a little late, and leaves out what is over', () => {
    const more = {
      fire: [fire()],
      launch: [{ from: 'c', number: 1, time: 100, round: 1 }],
      burst: [
        { at: [0, 0, 0] as [number, number, number], time: 100, charge: 3 },
      ],
      struck: [99.95, 100, 100.05].map((time) => ({
        time,
        at: [0, 10, 0] as [number, number, number],
      })),
      decoys: [
        {
          from: 'd',
          number: 1,
          time: 100,
          at: [0, 0, 0] as [number, number, number],
          bloom: 103,
        },
      ],
    }
    expect(run(heard(100.2, more), 100.2, 110)).toEqual({
      rounds: 5,
      launch: 1,
      thrown: 1,
      burst: 1,
      struck: 3,
      clouds: 1,
    })
    expect(run(heard(104, more), 104, 110)).toEqual({
      rounds: 0,
      launch: 0,
      thrown: 0,
      burst: 0,
      struck: 0,
      clouds: 1,
    }) // the cloud still hangs there
    expect(run(heard(103 + CLOUD, more), 103 + CLOUD, 200).clouds).toBe(0)
  })

  it('keeps no more than it needs', () => {
    const battery = quiet()
    for (let k = 0; k < 500; k++)
      told(
        battery,
        arms({ fire: [fire({ time: k })], aim: [aim(k, k % 90)] }),
        k
      )
    expect(battery.fire.length).toBeLessThan(70)
    expect(battery.laid.size).toBe(1)
  })
})

describe('a recording', () => {
  const cover = {
    group: 'c',
    number: 1,
    pattern: 'p',
    position: [0, 10, 0] as [number, number, number],
    hinge: null,
    open: null,
  }
  const hinged = { ...cover, number: 2, hinge: 90, open: 100 }
  const muzzles = [1, 2].map((x) => [x, 10, 0] as [number, number, number])
  const ship = {
    cells: [cover, hinged],
    vents: [],
    mounts: [{ name: 'm', covers: 'm_covers', muzzles }],
  }
  // a flight whose clock is 5000 s ahead of its recording's: what is told, and the recording's samples a second apart
  const story: [number, Partial<Arms>][] = [
    [5010.4, { aim: [aim(5010.3, 40, 10, [20, 0])] }],
    [
      5011.1,
      {
        aim: [aim(5011, 54, 10)],
        launch: [
          { from: 'c', number: 1, time: 5012.6, round: 1 },
          { from: 'c', number: 2, time: 5012.6, round: 2 },
        ],
      },
    ],
    [
      5011.9,
      {
        fire: [{ mount: 'gun', time: 5011.8, rounds: 3, rate: 2, speed: 900 }],
        decoys: [
          { from: 'd', number: 1, time: 5011.8, at: [1.04, 2, 3], bloom: 5014 },
        ],
      },
    ],
    [5013.2, { burst: [{ at: [4, 5, 6], time: 5013.2, charge: 3 }] }],
    [5013.6, { struck: [5013.55, 5013.6].map((time) => ({ time, at: [40, 12, -3] })) }],
    [5014.2, { launch: [{ from: 'm', number: 1, time: 5014.2, round: 3 }] }],
    [5015.2, { launch: [{ from: 'm', number: 2, time: 5015.2, round: 4 }] }],
    // filled, and a second later fired again: the replay hears of a launch before it comes
    [5017.2, { filled: [{ mount: 'm', time: 5017.2 }] }],
    [5018.1, { launch: [{ from: 'm', number: 1, time: 5018.1, round: 5 }] }],
  ]
  const record = () => {
    let next = 0
    const frames: { time: number; properties: Record<string, string> }[] = [
      { time: 0, properties: {} },
    ]
    for (let now = 5001; now <= 5020; now++) {
      const list: Arms[] = []
      for (; next < story.length && story[next][0] <= now; next++)
        list.push(arms(story[next][1]))
      const last = frames[frames.length - 1].properties // a property holds until it is written again
      frames.push({
        time: now - 5000,
        properties: list.length ? { Arms: written(list, now) } : last,
      })
    }
    return frames
  }

  // the flight itself as it had been told by a time
  const flown = (now: number) => {
    const live = quiet()
    for (const [at, a] of story) if (at <= now) told(live, arms(a), at)
    return live
  }

  it('says what was told, in the form it is told in, timed from its sample', () => {
    const said = JSON.parse(
      record().find((f) => f.properties.Arms)!.properties.Arms
    )
    expect(said).toEqual({
      ship: 0,
      at: 5011,
      aim: [['gun', -0.7, 40, 10, 20, 0, 1, 1]],
    })
    expect(read(said)).not.toBeNull()
  })

  it('shows her as the flight did, wherever it is wound to and as often', () => {
    const r = reel(record())
    const seen = (from: number, to: number) => {
      const sums = { rounds: 0, launch: 0, thrown: 0, burst: 0, struck: 0, clouds: 0 }
      for (let t = from; t <= to; t += 1 / 60) {
        const d = due(wound(r, t), t)
        sums.rounds += d.rounds.reduce((n, v) => n + v.count, 0)
        for (const k of ['launch', 'thrown', 'burst', 'struck', 'clouds'] as const)
          sums[k] += d[k].length
      }
      return sums
    }
    const all = { rounds: 3, launch: 5, thrown: 1, burst: 1, struck: 2, clouds: 1 }
    expect(seen(0, 20)).toEqual(all)
    expect(seen(0, 20)).toEqual(all) // wound back and shown again
    for (const t of [10.8, 11.5, 13, 19]) {
      expect(stands(wound(r, t), 'gun', t)[0]).toBeCloseTo(
        stands(flown(t + 5000), 'gun', t + 5000)[0],
        6
      )
    }
    for (const t of [11.7, 12.3, 12.7, 14.5, 16, 17.5, 19])
      expect(lids(wound(r, t), ship, t)).toEqual(
        new Map(
          [...lids(flown(t + 5000), ship, t + 5000)].map(([k, v]) => [
            k,
            expect.closeTo(v, 2),
          ])
        )
      )
    const tubes = (t: number) =>
      [...lids(wound(r, t), ship, t).keys()].filter((k) => k.includes(' m '))
    expect([14, 14.5, 16, 17.5, 19, 16].map((t) => tubes(t).length)).toEqual([
      0, 1, 2, 0, 1, 2,
    ])
    expect(lids(wound(r, 5), ship, 5).size).toBe(0)
    expect(lids(wound(r, 500), ship, 500).get('cells c 1')).toBe(1) // jumped to, long after
  })

  it('begins with how she stood', () => {
    const live = flown(5020)
    const first = standing(live, 3, 5013)
    expect(first).toMatchObject({
      ship: 3,
      aim: [{ train: 54 }],
      gone: [
        ['c', 1],
        ['c', 2],
      ],
      launch: [],
    })
    const r = reel([{ time: 0, properties: { Arms: written([first], 5013) } }])
    expect(stands(wound(r, 1), 'gun', 1)[0]).toBe(54)
    expect([...lids(wound(r, 1), ship, 1).keys()]).toEqual(['cells c 1']) // the hinged lid is long shut
    expect(standing(live, 3, 5012).gone).toEqual([])
  })

  it('passes over what does not read', () => {
    expect(
      reel([
        { time: 0, properties: { Arms: '{"ship":0,"aim":[["gun"' } },
        { time: 1, properties: { Arms: '7' } },
      ]).told
    ).toEqual([])
    expect(reel([]).told).toEqual([])
  })
})

describe('flies', () => {
  it('is a lob from the tube to where the cloud opens', () => {
    const decoy = { time: 100, bloom: 104 }
    const at = (now: number) => flies(decoy, [0, 10, 0], [200, 60, 40], now)
    expect(at(100)).toEqual([0, 10, 0])
    expect(at(104)).toEqual([200, 60, 40])
    expect(at(102)[1]).toBeCloseTo(35 + (9.81 / 8) * 16, 6)
    expect(at(90)).toEqual(at(100))
  })
})

describe('a decoy that hovers', () => {
  const row = ['nulka_port', 1, 100, 10, 50, 20, 104, 9, 0, -12, 55]
  const [decoy] = read({ ship: 0, decoys: [row] })!.decoys

  it('is read, and written as it was told', () => {
    expect(decoy.hover).toEqual({ way: [9, 0, -12], lasts: 55 })
    const now = 90
    const again = JSON.parse(written([arms({ decoys: [decoy] })], now)).decoys[0]
    expect(again).toEqual(['nulka_port', 1, 10, 10, 50, 20, 14, 9, 0, -12, 55])
    const [cloud] = read({ ship: 0, decoys: [row.slice(0, 7)] })!.decoys
    expect(cloud.hover).toBeUndefined()
  })

  it('rises straight, moves off, and is gone once its time is over', () => {
    expect(flies(decoy, [0, 10, 0], [10, 50, 20], 102)).toEqual([5, 30, 10])
    expect(hovers(decoy, 103.9)).toBeNull()
    expect(hovers(decoy, 104)).toEqual([10, 50, 20])
    expect(hovers(decoy, 114)).toEqual([100, 50, -100])
    expect(hovers(decoy, 160)).toBeNull()
    expect(hovers({ ...decoy, hover: undefined }, 114)).toBeNull()
  })

  it('is told from one that floats, which is kept while it does', () => {
    const [afloat] = read({
      ship: 0,
      decoys: [['float_port', 1, 100, 10, 0, 20, 101.3, 0, 0, 0, 10800]],
    })!.decoys
    const launchers = [
      { name: 'float_port', weapon: 'float', tubes: [] },
      { name: 'nulka_port', weapon: 'nulka', tubes: [] },
    ]
    expect(floats({ launchers }, afloat)).toBe(true)
    expect(floats({ launchers }, decoy)).toBe(false)
    const battery = quiet()
    told(battery, arms({ decoys: [decoy, afloat] }), 100)
    told(battery, arms({}), 7000)
    expect(battery.decoys.map((d) => d.from)).toEqual(['float_port'])
    expect(hovers(battery.decoys[0], 7000)).toEqual([10, 0, 20])
    // a recording begun long after still has it
    expect(standing(battery, 0, 7000).decoys).toHaveLength(1)
    expect(standing(battery, 0, 11000).decoys).toEqual([])
    told(battery, arms({}), 11000)
    expect(battery.decoys).toEqual([])
  })

  it('leaves no cloud', () => {
    const battery = quiet()
    told(battery, arms({ decoys: [decoy] }), 100)
    expect(due(battery, 100.1).thrown).toHaveLength(1)
    expect(due(battery, 105).clouds).toEqual([])
  })
})

// every ship's own points file, the newest build of it: her mounts as they stand in the model
const ships = ['ford', 'burke', 'fujian', 'type055', 'type45', 'wales'].flatMap(
  (key) => {
    const path = ['-new', '']
      .map((n) =>
        fileURLToPath(new URL(`../assets/${key}${n}.json`, import.meta.url))
      )
      .find(existsSync)
    return path
      ? [
          {
            key,
            ship: ship_read(JSON.parse(readFileSync(path, 'utf8')) as Contract),
          },
        ]
      : []
  }
)
describe.each(ships)('barrel of the $key', ({ ship }) => {
  const armed = ship.mounts.filter((m) => m.muzzles?.length)
  const flat = ([x, , z]: number[]) => Math.atan2(-z, x) * (180 / Math.PI) // degrees to port of the bow
  const off = (a: number, b: number) =>
    Math.abs(((((a - b + 180) % 360) + 360) % 360) - 180)

  it('stands where the model has it at rest', () => {
    for (const mount of armed) {
      mount.muzzles!.forEach((muzzle, k) =>
        barrel(ship.joints, mount, 0, 0, k)!.at.forEach(
          (v, i) => expect(v, mount.name).toBeCloseTo(muzzle[i], 2) // some ships' keys are rounded to a thousandth of a radian
        )
      )
      expect(
        off(flat(barrel(ship.joints, mount, 0, 0)!.way), mount.heading),
        mount.name
      ).toBeLessThan(0.03) // half a thousandth of a radian
    }
  })

  it('turns to port as it trains and points higher as it rises, its muzzle with it', () => {
    for (const mount of armed) {
      const [lift, turn] = [
        ship.joints[mount.elevation].keys,
        ship.joints[mount.train].keys,
      ]
      const up = Math.min(20, lift[lift.length - 1][0])
      const across = Math.min(30, turn[turn.length - 1][0])
      const rest = barrel(ship.joints, mount, 0, 0)!
      const raised = barrel(ship.joints, mount, 0, up)!
      expect(
        Math.asin(raised.way[1]) * (180 / Math.PI),
        mount.name
      ).toBeCloseTo((mount.laid ?? 0) + up, 0)
      expect(
        off(
          flat(barrel(ship.joints, mount, across, up)!.way),
          mount.heading + across
        ),
        mount.name
      ).toBeLessThan(0.2)
      const round = (b: typeof rest) =>
        flat(b.at.map((v, i) => v - mount.pivot[i]))
      expect(
        off(
          round(barrel(ship.joints, mount, across, up)!),
          round(raised) + across
        ),
        mount.name
      ).toBeLessThan(0.2)
      const reach = (b: typeof rest) =>
        Math.hypot(...b.at.map((v, i) => v - mount.trunnion[i]))
      expect(reach(raised), mount.name).toBeCloseTo(reach(rest), 3)
      expect(raised.at[1], mount.name).toBeGreaterThan(rest.at[1])
    }
  })

  it('finds where everything of hers leaves, and nothing that is not', () => {
    const battery = quiet()
    for (const { group, number, position } of ship.cells)
      expect(leaves(battery, ship, group, number, 0)?.at).toEqual(position)
    for (const { name, tubes } of ship.launchers)
      tubes.forEach((t, k) =>
        expect(leaves(battery, ship, name, k + 1, 0)).toEqual({
          at: t.position,
          way: t.direction,
        })
      )
    for (const mount of armed)
      expect(
        leaves(battery, ship, mount.name, mount.muzzles!.length, 0)?.way
      ).toBeDefined()
    expect(leaves(battery, ship, 'nothing', 1, 0)).toBeNull()
  })
})

describe('a round thrown out of its cell before its motor lights', () => {
  it('is told from one whose motor burns from the rail, by the records', () => {
    expect(thrown(MISSILES.hhq9.number)).toBe(true)
    expect(thrown(MISSILES.ceptor.number)).toBe(true)
    expect(thrown(MISSILES.aster30.number)).toBe(false)
    expect(thrown(MISSILES.rim162.number)).toBe(false)
    expect(thrown(MISSILES.hq10.number)).toBe(false) // hot out of her launcher's tube, where her HHQ-9 is thrown from its cell
    expect(thrown(MISSILES['120c'].number)).toBe(false)
    expect(thrown(0)).toBe(false)
    expect(thrown()).toBe(false)
  })
})

// engine.ts cannot be imported (WebGL at module scope)
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ??
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
describe('in the game', () => {
  it('has every ship, so that none of this is passed over', () => {
    expect(ships.map((s) => s.key)).toContain('ford')
    expect(ships.some((s) => s.ship.mounts.length)).toBe(true)
  })

  it('draws a cold launch as gas without a flame, and every other with one', () => {
    expect(source).toContain('lit=!arms_thrown(m.kind)')
    expect(source).toContain('if(age<0.35&&lit) muzzle_flash(l,cell?7:2.5);')
    expect(source).toContain('if(!launch_smoke(l,cell)) break;')
    expect(source).toContain('if(lit&&age<PLUMED) launch_light(l,cell,1-age/PLUMED); }') // in every picture, not in those a puff leaves in
  })

  it('is heard from the match and the core, given to a newcomer, drawn each frame, and kept in a recording and drawn from it', () => {
    expect(source).toMatch(/case "arms": .*else ship_armed\(e\.arms\); break;/)
    expect(source).toContain('for(const a of flight_arms()) ship_armed(a);')
    expect(source).toContain(
      'for(const a of net.welcome.spawn.ships?.arms??[]) ship_armed(a);'
    )
    expect(source).toContain('ship_conditions.clear(); ship_batteries.clear();')
    expect(source).toContain('ships_each(ship_works); ships_fight();')
    expect(source).toContain('ships_each(ship_fight);')
    expect(source).toContain('...ship_noted(), ...ship_arms_noted(), yaw:')
    expect(source).toContain('b.reel=t?arms_reel(t.frames):null;')
    expect(source).toContain(
      'playback?b.reel&&arms_wound(b.reel,playback_clock):ship_batteries.get(b.number)'
    )
  })
})
