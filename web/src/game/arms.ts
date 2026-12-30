// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What a ship's weapons are seen to do (claude/plans/air-defences.md, What a client draws of
// her weapons): what the core, or a match's server, says of them, read and kept, and from it
// and the time how each mount stands, how far each lid is open, which rounds leave a gun, and
// where each decoy is. engine.ts poses the joints and draws the smoke and flame. Times are on
// the clock the ships steam by; angles in degrees as the joints take them, from rest.
import { schedule } from './joints'
import { type Cell, type Covered, type Kind, named } from './lids'
import { numbered } from './missiles'
import type { Launcher, Mount, Ship } from './ship'

type Point = [number, number, number]

export interface Aim {
  mount: string
  time: number
  train: number
  elevation: number
  rates: [train: number, elevation: number] // degrees a second at that time
  lasts: [train: number, elevation: number] // s each goes on so, and then stands
}

export interface Launch {
  from: string // a group of cells, or a mount
  number: number // the cell's, or the mount's muzzle counted from 1
  time: number
  round: number // the missile's number as its dart carries it
  kind?: number // and which missile it is (missiles.ts numbered); an older recording says none
}

export interface Fire {
  mount: string
  time: number
  rounds: number
  rate: number // rounds a second
  speed: number // m/s at the muzzle
}

export interface Burst {
  at: Point // chart metres
  time: number
  charge: number // kg of TNT
}

export interface Decoy {
  from: string
  number: number
  time: number
  at: Point // chart metres, where its cloud opens
  bloom: number // and when
  hover?: { way: Point; lasts: number } // one that then stays, or moves off by itself: its speed along the chart's axes, m/s, and for how long
}

// Struck is a jet's gun round that has gone into her: some of them, enough to show
export interface Struck {
  time: number
  at: Point // in her own frame, metres
}

// Signal is what a ship's radars and her jammer do from a time on, until the next
export interface Signal {
  time: number
  searching: boolean
  followed: number[] // the jets a radar of hers is locked on to, by slot
  jammed: number[] // and those she jams
  hides: number // m within which the standard fighter's radar sees her past that
}

export interface Arms {
  ship: number // hers in the core's fleet
  aim: Aim[]
  launch: Launch[]
  fire: Fire[]
  burst: Burst[]
  decoys: Decoy[]
  filled: { mount: string; time: number }[] // launchers whose tubes have all been filled again
  struck: Struck[]
  gone: [group: string, number: number][] // covers that have left and tubes that stand empty, told to a newcomer
  radar?: Signal
}

const MOST = 256 // of anything in one event
const FAR = 1e7
const LONG = 200 // m, farther than any ship reaches from her middle

const real = (v: unknown): v is number =>
  typeof v === 'number' && Number.isFinite(v)
const held = (v: number, low: number, high: number) =>
  Math.min(high, Math.max(low, v))
// rows are the lists of a field that begin with as many names, and then as many numbers, as asked
function rows(
  v: unknown,
  names: number,
  numbers: number
): { name: string; n: number[]; more: number[] }[] {
  if (!Array.isArray(v)) return []
  return v.slice(0, MOST).flatMap((r) => {
    if (!Array.isArray(r) || r.length < names + numbers) return []
    const n = r.slice(names, names + numbers)
    if (!n.every(real)) return []
    if (names && (typeof r[0] !== 'string' || !r[0] || r[0].length > 64))
      return []
    const more = r.slice(names + numbers) // what some carry past that
    return [
      {
        name: names ? (r[0] as string) : '',
        n: n as number[],
        more: more.every(real) ? (more as number[]) : [],
      },
    ]
  })
}

// signal is what is said of her radars, or null for something that is none
function signal(v: unknown): Signal | null {
  if (!Array.isArray(v) || v.length < 5) return null
  const [time, searching, followed, jammed, hides] = v as unknown[]
  if (!real(time) || !real(hides)) return null
  const slots = (list: unknown) =>
    Array.isArray(list)
      ? list.slice(0, MOST).filter((n) => Number.isInteger(n) && n >= 0)
      : []
  return {
    time,
    searching: searching === 1,
    followed: slots(followed),
    jammed: slots(jammed),
    hides: held(hides, 0, FAR),
  }
}

// read takes what is said of a ship's weapons as it comes from the core or over the network, or
// null for something that is none: every number is brought within what it can be
export function read(value: unknown): Arms | null {
  if (!value || typeof value !== 'object') return null
  const v = value as Record<string, unknown>
  if (!Number.isInteger(v.ship) || (v.ship as number) < 0) return null
  const place = (n: number[]) => n.map((k) => held(k, -FAR, FAR)) as Point
  const radar = signal(v.radar)
  return {
    ship: v.ship as number,
    aim: rows(v.aim, 1, 5).map(
      ({ name, n: [time, train, elevation, ...rates], more }) => ({
        mount: name,
        time,
        train: held(train, -360, 360),
        elevation: held(elevation, -180, 180),
        rates: rates.map((r) => held(r, -360, 360)) as [number, number],
        lasts: [0, 1].map((k) => held(more[k] ?? CARRIED, 0, CARRIED)) as [number, number], // an older recording says none
      })
    ),
    launch: rows(v.launch, 1, 3).map(
      ({ name, n: [number, time, round], more: [kind] }) => ({
        from: name,
        number,
        time,
        round,
        ...(kind !== undefined && { kind }),
      })
    ),
    fire: rows(v.fire, 1, 4).map(
      ({ name, n: [time, rounds, rate, speed] }) => ({
        mount: name,
        time,
        rounds: Math.round(held(rounds, 0, 10000)),
        rate: held(rate, 0.01, 200),
        speed: held(speed, 1, 3000),
      })
    ),
    burst: rows(v.burst, 0, 5).map(({ n: [x, y, z, time, charge] }) => ({
      at: place([x, y, z]),
      time,
      charge: held(charge, 0, 1000),
    })),
    decoys: rows(v.decoys, 1, 6).map(
      ({ name, n: [number, time, x, y, z, bloom], more }) => ({
        from: name,
        number,
        time,
        at: place([x, y, z]),
        bloom: Math.max(time + 0.1, bloom),
        ...(more.length >= 4 && {
          hover: {
            way: more.slice(0, 3).map((v) => held(v, -100, 100)) as Point,
            lasts: held(more[3], 0, AFLOAT),
          },
        }),
      })
    ),
    filled: rows(v.filled, 1, 1).map(({ name, n: [time] }) => ({
      mount: name,
      time,
    })),
    struck: rows(v.struck, 0, 4).map(({ n: [time, ...at] }) => ({
      time,
      at: at.map((k) => held(k, -LONG, LONG)) as Point,
    })),
    gone: rows(v.gone, 1, 1).map(({ name, n: [number] }) => [name, number]),
    ...(radar && { radar }),
  }
}

// Laid is a mount's last report, and how far off it she was seen to be laid when it came
interface Laid {
  aim: Aim
  since: number
  off: [train: number, elevation: number]
}

// Kept is a thing told of, and how much of it has been drawn: a gun's rounds, or 1 for the rest
type Kept<T> = T & { drawn?: number }

// Battery is what is kept of a ship's weapons
export interface Battery {
  laid: Map<string, Laid>
  launch: Kept<Launch>[]
  fire: Kept<Fire>[]
  burst: Kept<Burst>[]
  decoys: Kept<Decoy>[]
  struck: Kept<Struck>[]
  launched: Map<string, number> // when a missile last left each cell, or each tube of a launcher since it was filled
  gone: Set<string> // covers that had left before she was first told of
  radar: Signal | null // what was last said of her radars
}

export const quiet = (): Battery => ({
  laid: new Map(),
  launch: [],
  fire: [],
  burst: [],
  decoys: [],
  struck: [],
  launched: new Map(),
  gone: new Set(),
  radar: null,
})

const CARRIED = 1 // s a report's rates are carried on for, at most
const EASED = 0.25 // s a correction takes to come in
export const OPENING = 1 // s a lid takes to open, ending as the missile leaves: this and the next two are guesses
const HOLDING = 2 // s it then stands open
const SHUTTING = 3 // s it takes to shut
export const CLOUD = 40 // s a decoy's cloud is seen: a guess
const KEPT = 60 // s anything told of is kept
const AFLOAT = 4 * 3600 // s, more than any decoy floats, or hovers, for
const LATE = 0.5 // s: a flash or a round older than this when it is heard of is not drawn

// told adds what is said of her weapons at a time to what is kept
export function told(battery: Battery, arms: Arms, now: number): void {
  for (const aim of arms.aim) {
    const [train, elevation] = stands(battery, aim.mount, now)
    const [a, b] = carried(aim, now)
    const last = battery.laid.get(aim.mount)
    if (last && last.aim.time > aim.time) continue // overtaken on the way
    battery.laid.set(aim.mount, {
      aim,
      since: now,
      off: [train - a, elevation - b],
    })
  }
  // each its own, since what is drawn is marked on it, and a replay is told it again
  const fresh = <T extends { time: number }>(
    list: T[],
    more: T[],
    kept = (v: T) => now - v.time < KEPT
  ): T[] =>
    [...list.filter(kept), ...more.map((v) => ({ ...v }))].slice(-4 * MOST)
  battery.launch = fresh(battery.launch, arms.launch)
  battery.fire = fresh(battery.fire, arms.fire)
  battery.burst = fresh(battery.burst, arms.burst)
  battery.struck = fresh(battery.struck, arms.struck)
  battery.decoys = fresh(
    battery.decoys,
    arms.decoys,
    (v) => now - v.time < KEPT || !!hovers(v, now)
  )
  for (const l of arms.launch)
    battery.launched.set(named('cells', l.from, l.number), l.time)
  for (const [group, number] of arms.gone)
    battery.gone.add(named('cells', group, number))
  for (const { mount, time } of arms.filled) {
    const hers = (name: string) => name.split(' ')[1] === mount
    for (const [name, at] of battery.launched)
      if (hers(name) && at < time) battery.launched.delete(name)
    for (const name of battery.gone)
      if (hers(name)) battery.gone.delete(name)
  }
  if (arms.radar && !(battery.radar && battery.radar.time > arms.radar.time))
    battery.radar = arms.radar
}

function carried(
  { time, train, elevation, rates, lasts }: Aim,
  now: number
): [number, number] {
  const on = (k: 0 | 1) => rates[k] * held(now - time, 0, lasts[k])
  return [train + on(0), elevation + on(1)]
}

// stands is how a mount is laid at a time: train and elevation, both nought until it is first told of
export function stands(
  battery: Battery,
  mount: string,
  now: number
): [train: number, elevation: number] {
  const laid = battery.laid.get(mount)
  if (!laid) return [0, 0]
  const [train, elevation] = carried(laid.aim, now)
  const f = held((now - laid.since) / EASED, 0, 1)
  const left = 1 - f * f * (3 - 2 * f)
  return [train + laid.off[0] * left, elevation + laid.off[1] * left]
}

// opened is how far a lid is open for a missile that leaves at a time, 0 shut to 1
export function opened(launch: number, now: number): number {
  const t = now - launch
  if (t <= -OPENING || t >= HOLDING + SHUTTING) return 0
  if (t < 0) return 1 + t / OPENING
  return t <= HOLDING ? 1 : 1 - (t - HOLDING) / SHUTTING
}

// lids are the lids and hatches that stand open at a time, by name (lids.ts named): that of each
// cell a missile leaves, with the exhaust hatch of its group nearest it. A cover without a hinge
// goes as its missile leaves, and is gone from then on; those of a launcher's tubes are on again
// once it is filled
export function lids(
  battery: Battery,
  ship: { cells: Cell[]; vents: Cell[]; mounts?: Covered[] },
  now: number
): Map<string, number> {
  const out = new Map<string, number>()
  const open = (kind: Kind, cell: Cell, share: number) => {
    const name = named(kind, cell.group, cell.number)
    if (share > (out.get(name) ?? 0)) out.set(name, share)
  }
  for (const { from, number, time } of battery.launch) {
    const cell = ship.cells.find((c) => c.group === from && c.number === number)
    if (!cell || cell.hinge === null) continue
    const share = opened(time, now)
    if (!share) continue
    open('cells', cell, share)
    const off = (v: Cell) =>
      Math.hypot(
        v.position[0] - cell.position[0],
        v.position[2] - cell.position[2]
      )
    const vent = ship.vents
      .filter((v) => v.group === from)
      .sort((a, b) => off(a) - off(b))[0]
    if (vent) open('vents', vent, share)
  }
  if (battery.gone.size || battery.launched.size) {
    const bare = (group: string, number: number) => {
      const name = named('cells', group, number)
      const at = battery.launched.get(name)
      if (battery.gone.has(name) || (at !== undefined && now >= at))
        out.set(name, 1)
    }
    for (const { group, number, hinge } of ship.cells)
      if (hinge === null) bare(group, number)
    for (const { name, covers, muzzles } of ship.mounts ?? [])
      if (covers) muzzles?.forEach((_, i) => bare(name, i + 1))
  }
  return out
}

// left is how many rounds of a burst have left the gun by a time
export function left({ time, rounds, rate }: Fire, now: number): number {
  return now < time ? 0 : Math.min(rounds, Math.floor((now - time) * rate) + 1)
}

// shot is how long ago a gun's last round of a burst left, seconds, or Infinity before the first
export function shot(fire: Fire, now: number): number {
  const gone = left(fire, now)
  return gone ? now - fire.time - (gone - 1) / fire.rate : Infinity
}

// flies is where a decoy is on its way from its tube to where its cloud opens: a lob, up and over
// under gravity, met at both ends, or straight for one that hovers there. Both places in one frame, y up
export function flies(
  { time, bloom, hover }: Pick<Decoy, 'time' | 'bloom' | 'hover'>,
  from: Point,
  to: Point,
  now: number
): Point {
  const whole = bloom - time
  const f = held((now - time) / whole, 0, 1)
  const lob = hover ? 0 : (9.81 / 2) * whole * whole * f * (1 - f)
  return [
    from[0] + (to[0] - from[0]) * f,
    from[1] + (to[1] - from[1]) * f + lob,
    from[2] + (to[2] - from[2]) * f,
  ]
}

// floats reports whether a decoy is one that floats on the sea, by the launcher it left
export function floats(
  ship: { launchers: Launcher[] },
  { from }: Pick<Decoy, 'from'>
): boolean {
  return ship.launchers.find((l) => l.name === from)?.weapon === 'float'
}

// hovers is where a decoy that moves off by itself, or floats, is once it is out, chart metres,
// or null for one that is not yet, or no longer, or is a cloud
export function hovers(
  { at, bloom, hover }: Pick<Decoy, 'at' | 'bloom' | 'hover'>,
  now: number
): Point | null {
  const since = now - bloom
  if (!hover || since < 0 || since > hover.lasts) return null
  return at.map((v, i) => v + hover.way[i] * since) as Point
}

// Due is what has happened since it was last asked: the rounds that left each gun, the missiles
// and the decoys that left, the shells that burst, the jets' gun rounds that struck her, and the
// decoys whose clouds have opened, each told once. What is heard of late is left out, but for a cloud, which still hangs there
export interface Due {
  rounds: { fire: Fire; count: number }[]
  begun: Fire[] // the bursts whose first round has left
  launch: Launch[]
  thrown: Decoy[]
  burst: Burst[]
  struck: Struck[]
  clouds: Decoy[]
}

export function due(battery: Battery, now: number): Due {
  const out: Due = { rounds: [], begun: [], launch: [], thrown: [], burst: [], struck: [], clouds: [] }
  for (const fire of battery.fire) {
    const total = left(fire, now)
    const from = Math.max(fire.drawn ?? 0, left(fire, now - LATE))
    if (total > from) out.rounds.push({ fire, count: total - from })
    if (total > from && !fire.drawn) out.begun.push(fire)
    fire.drawn = Math.max(total, fire.drawn ?? 0)
  }
  const once = <T extends { time: number }>(list: Kept<T>[], to: T[]) => {
    for (const v of list) {
      if (v.drawn || now < v.time) continue
      v.drawn = 1
      if (now - v.time <= LATE) to.push(v)
    }
  }
  once(battery.launch, out.launch)
  once(battery.burst, out.burst)
  once(battery.struck, out.struck)
  once(battery.decoys, out.thrown)
  for (const decoy of battery.decoys) {
    if (decoy.drawn === 2 || decoy.hover || now < decoy.bloom) continue
    decoy.drawn = 2
    if (now - decoy.bloom < CLOUD) out.clouds.push(decoy)
  }
  return out
}

const RIGHT = Math.PI / 180
type Barrel = { at: Point; way: Point } // where a round leaves, and which way, in her own frame

// about turns a point about an axis through the middle of the frame, radians, as a joint does
function about(
  [x, y, z]: Point,
  [a, b, c]: readonly number[],
  angle: number
): Point {
  const cos = Math.cos(angle)
  const sin = Math.sin(angle)
  const k = (a * x + b * y + c * z) * (1 - cos)
  return [
    x * cos + (b * z - c * y) * sin + a * k,
    y * cos + (c * x - a * z) * sin + b * k,
    z * cos + (a * y - b * x) * sin + c * k,
  ]
}
const plus = (a: Point, b: Point): Point => [
  a[0] + b[0],
  a[1] + b[1],
  a[2] + b[2],
]
const less = (a: Point, b: Point): Point => [
  a[0] - b[0],
  a[1] - b[1],
  a[2] - b[2],
]

// barrel is where a round leaves a mount laid so, by its muzzle counted from 0, and which way
export function barrel(
  joints: Ship['joints'],
  mount: Mount,
  train: number,
  elevation: number,
  muzzle = 0
): Barrel | null {
  const [turns, lifts] = [joints[mount.train], joints[mount.elevation]]
  const from = mount.muzzles?.[muzzle % (mount.muzzles.length || 1)]
  if (!turns || !lifts || !from) return null
  const [a, b] = [schedule(turns.keys, train), schedule(lifts.keys, elevation)]
  const [heading, laid] = [mount.heading * RIGHT, (mount.laid ?? 0) * RIGHT]
  const way: Point = [
    Math.cos(laid) * Math.cos(heading),
    Math.sin(laid),
    -Math.cos(laid) * Math.sin(heading),
  ]
  const lifted = plus(
    mount.trunnion,
    about(less(from, mount.trunnion), lifts.axis, b)
  )
  return {
    at: plus(mount.pivot, about(less(lifted, mount.pivot), turns.axis, a)),
    way: about(about(way, lifts.axis, b), turns.axis, a),
  }
}

// thrown reports whether a round, by its kind's number, is thrown clear by gas before its motor lights, as a cold
// launch from a cell is (world/games/air/round/kind.go cold): its record's motor waits. Such a
// launch shows the gas that throws it and no flame at the cell, since the flame belongs to the
// motor, which lights where the round has reached by then
export function thrown(kind = 0): boolean {
  const motor = (numbered(kind)?.body as { motor?: { wait?: number }[] } | undefined)?.motor
  return (motor?.[0]?.wait ?? 0) > 0
}

// leaves is where something leaves one of a ship's cells, mounts or tubes, as it is told by name
// and number, and which way
export function leaves(
  battery: Battery,
  ship: Pick<Ship, 'joints' | 'cells' | 'mounts'> & { launchers: Launcher[] },
  from: string,
  number: number,
  now: number
): Barrel | null {
  const cell = ship.cells.find((c) => c.group === from && c.number === number)
  if (cell)
    return {
      at: [...cell.position] as Point,
      way: [...(cell.direction ?? [0, 1, 0])] as Point,
    }
  const mount = ship.mounts.find((m) => m.name === from)
  if (mount)
    return barrel(
      ship.joints,
      mount,
      ...stands(battery, from, now),
      Math.max(0, number - 1)
    )
  const tubes = ship.launchers.find((l) => l.name === from)?.tubes
  const tube = tubes?.[Math.max(0, number - 1) % tubes.length]
  return tube
    ? { at: [...tube.position] as Point, way: [...tube.direction] as Point }
    : null
}

// standing is how her weapons stand at a time, without what has been: each mount's last report,
// the decoys still out, and the cells and tubes whose missiles have left, whose covers are gone if
// they have no hinge
export function standing(battery: Battery, ship: number, now: number): Arms {
  const left = [...battery.launched].flatMap(([name, at]) =>
    at <= now ? [name] : []
  )
  const gone = [...new Set([...battery.gone, ...left])].map(
    (name): [string, number] => [name.split(' ')[1], Number(name.split(' ')[2])]
  )
  return {
    ship,
    aim: [...battery.laid.values()].map((l) => l.aim),
    launch: [],
    fire: [],
    burst: [],
    decoys: battery.decoys.filter((v) => hovers(v, now)),
    filled: [],
    struck: [],
    gone,
  }
}

// written is what was told of a ship's weapons since the last sample of a recording, in the form
// it is told in, its times counted from this sample. at, the time itself, keeps two samples that
// say the same apart
export function written(list: readonly Arms[], now: number): string {
  const tidy = (v: number, places: number) =>
    Math.round(v * 10 ** places) / 10 ** places
  const when = (time: number) => tidy(time - now, 3)
  const out = {
    ship: list[0]?.ship ?? 0,
    at: tidy(now, 2),
    aim: list.flatMap((a) =>
      a.aim.map((v) => [
        v.mount,
        when(v.time),
        ...[v.train, v.elevation, ...v.rates].map((n) => tidy(n, 2)),
        ...v.lasts.map((n) => tidy(n, 3)),
      ])
    ),
    launch: list.flatMap((a) =>
      a.launch.map((v) => [
        v.from,
        v.number,
        when(v.time),
        v.round,
        ...(v.kind === undefined ? [] : [v.kind]),
      ])
    ),
    fire: list.flatMap((a) =>
      a.fire.map((v) => [
        v.mount,
        when(v.time),
        v.rounds,
        tidy(v.rate, 3),
        tidy(v.speed, 1),
      ])
    ),
    burst: list.flatMap((a) =>
      a.burst.map((v) => [
        ...v.at.map((n) => tidy(n, 1)),
        when(v.time),
        tidy(v.charge, 2),
      ])
    ),
    decoys: list.flatMap((a) =>
      a.decoys.map((v) => [
        v.from,
        v.number,
        when(v.time),
        ...v.at.map((n) => tidy(n, 1)),
        when(v.bloom),
        ...(v.hover
          ? [...v.hover.way.map((n) => tidy(n, 2)), v.hover.lasts]
          : []),
      ])
    ),
    filled: list.flatMap((a) => a.filled.map((v) => [v.mount, when(v.time)])),
    struck: list.flatMap((a) =>
      a.struck.map((v) => [when(v.time), ...v.at.map((n) => tidy(n, 1))])
    ),
    gone: list.flatMap((a) => a.gone),
  }
  return JSON.stringify(
    Object.fromEntries(
      Object.entries(out).filter(([, v]) => !Array.isArray(v) || v.length)
    )
  )
}

// Reel is all a recording has of a ship's weapons, each thing at the time it was told of, and the
// battery as it stands at the time it was last wound to
export interface Reel {
  told: { time: number; arms: Arms }[]
  next: number
  at: number
  battery: Battery
}

const AHEAD = 1.5 // s before a missile leaves that its launch is told of

// reel reads it from the samples a recording has of her
export function reel(
  frames: readonly { time: number; properties: Record<string, string> }[]
): Reel {
  const list: Reel['told'] = []
  let text = ''
  for (const { time, properties } of frames) {
    const now = properties.Arms ?? ''
    if (!now || now === text) continue
    text = now
    let heard: Arms | null = null
    try {
      heard = read(JSON.parse(now))
    } catch {
      /* a line cut short says nothing */
    }
    if (!heard) continue
    const { ship } = heard
    const none = {
      ship,
      aim: [],
      launch: [],
      fire: [],
      burst: [],
      decoys: [],
      filled: [],
      struck: [],
      gone: [],
    }
    const later = <T extends { time: number }>(v: T): T => ({
      ...v,
      time: v.time + time,
    })
    const add = (at: number, arms: Partial<Arms>) =>
      list.push({ time: at, arms: { ...none, ...arms } })
    if (heard.gone.length) add(time, { gone: heard.gone })
    for (const v of heard.aim.map(later)) add(v.time, { aim: [v] })
    for (const v of heard.filled.map(later)) add(v.time, { filled: [v] })
    for (const v of heard.launch.map(later))
      add(v.time - AHEAD, { launch: [v] })
    for (const v of heard.fire.map(later)) add(v.time, { fire: [v] })
    for (const v of heard.burst.map(later)) add(v.time, { burst: [v] })
    for (const v of heard.struck.map(later)) add(v.time, { struck: [v] })
    for (const v of heard.decoys.map(later))
      add(v.time, { decoys: [{ ...v, bloom: v.bloom + time }] })
  }
  return {
    told: list.sort((a, b) => a.time - b.time),
    next: 0,
    at: -Infinity,
    battery: quiet(),
  }
}

// wound is the battery as a recording has it at a time, run on from where it last was, or from
// the start when that is later
export function wound(r: Reel, time: number): Battery {
  if (time < r.at) Object.assign(r, { next: 0, battery: quiet() })
  r.at = time
  for (; r.next < r.told.length && r.told[r.next].time <= time; r.next++) {
    told(r.battery, r.told[r.next].arms, r.told[r.next].time)
  }
  return r.battery
}
