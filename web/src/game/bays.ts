// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An aircraft's weapon bays as they stand, moved by the world server's own rule
// (world/games/air/bays/bays.go), which this must match: single player holds its
// rounds to them, and a match's other jets are drawn by them from the one bit a
// bay that a pose carries.
import { airframe, STANDARD, type Bay } from './airframes'
import { departed, entries, sequence, type Rails } from './stores'

// LINGER is how long a bay stands open after it was last called for, s.
export const LINGER = 1.5

// State is how one bay stands: how far its doors are open and its launcher is
// out, 0 to 1 each, and how much longer it is called for, s.
export interface State {
  door: number
  rail: number
  call: number
}

const slide = (from: number, to: number, most: number) => from + Math.max(-most, Math.min(most, to - from))
const span = (seconds: number, whole: number) => (whole > 0 ? seconds / whole : 1)

// step moves one bay on. A launcher moves only past doors that stand fully
// open, both ways, so a call or its end part way through turns each back from
// where it stands.
export function step(bay: Bay, s: State, seconds: number, called = s.call > 0) {
  const toward = (open: boolean) => (open ? slide(s.door, 1, span(seconds, bay.open)) : slide(s.door, 0, span(seconds, bay.shut)))
  const extend = bay.extend ?? 0
  s.call = Math.max(0, s.call - seconds)
  if (extend <= 0) {
    s.door = toward(called)
    return
  }
  const out = called ? 1 : 0
  if (s.rail === out) {
    s.door = toward(called && !bay.over)
    return
  }
  s.door = toward(true)
  if (s.door >= 1) s.rail = slide(s.rail, out, seconds / extend)
}

// Rounds is the stations a jet's missiles hang on, in the order they leave:
// those already away and those still aboard.
export interface Rounds {
  gone: number[]
  left: number[]
}

export function rounds(st: Rails): Rounds {
  const found: Rounds = { gone: [], left: [] }
  const order = sequence(st), at = new Map<string, number>()
  for (const [station, slot] of Object.entries(st.loadout ?? {})) for (const name of entries(Number(station), slot, st.aircraft)) at.set(name, Number(station))
  for (const [names, count] of [[order.heaters, st.msl], [order.amraams, st.amraam]] as const) {
    const away = departed(names, count)
    names.forEach((name, i) => at.has(name) && (i < away ? found.gone : found.left).push(at.get(name)!))
  }
  return found
}

export class Bays {
  readonly states: State[]
  // launchers is how far each station's own launcher is out, by its number, for
  // a bay with several: the next round's goes out with the bay's rail, and that
  // of a round which leaves while it is out. Both stay out till the rail goes in.
  readonly launchers: Record<string, number> = {}
  private readonly out: { stations: Set<number>; left: number[] }[]
  // drawn is each bay's drives by the name past "bay.": its doors under its own
  // name and <name>.door, its launcher under <name>.rail, 0 to 1.
  readonly drawn: Record<string, number> = {}
  // order is the pilot's switch for the doors: 1 holds every bay open, -1 keeps
  // each shut whatever a round calls for, 0 leaves them to the rounds.
  order = 0

  constructor(
    readonly list: readonly Bay[],
    readonly kind: string = STANDARD
  ) {
    this.states = list.map(() => ({ door: 0, rail: 0, call: 0 }))
    this.out = list.map(() => ({ stations: new Set<number>(), left: [] }))
    this.draw()
  }

  // stroke finds which launchers of a bay are out. After a jump past a whole
  // opening (a recording's) the round it opened for is taken to have left.
  private stroke(at: number, jump: boolean, jet: () => Rounds) {
    const bay = this.list[at], out = this.out[at], { rail } = this.states[at]
    if (jump || rail <= 0) out.stations.clear()
    if (rail > 0) {
      const { gone, left } = jet(), inside = (list: number[]) => list.filter((station) => bay.stations.includes(station))
      const held = inside(left), last = inside(gone).pop()
      if (out.stations.size) out.left.filter((station) => !held.includes(station)).forEach((station) => out.stations.add(station))
      else {
        const first = jump ? (last ?? held[0]) : held[0]
        if (first !== undefined) out.stations.add(first)
      }
      out.left = held
    }
    for (const station of bay.stations) this.launchers[station] = out.stations.has(station) ? rail : 0
  }

  private draw() {
    this.list.forEach(({ name }, at) => {
      const { door, rail } = this.states[at]
      this.drawn[name] = this.drawn[`${name}.door`] = door
      this.drawn[`${name}.rail`] = rail
    })
  }

  // of is the bay a station lies in, or -1 for one outside.
  of(station: number): number {
    return this.list.findIndex((bay) => bay.stations.includes(station))
  }

  // ready reports whether a round on a station can leave now: it hangs outside,
  // or its bay stands open with its launcher out.
  ready(station: number): boolean {
    const at = this.of(station)
    if (at < 0) return true
    return this.order >= 0 && ((this.list[at].extend ?? 0) > 0 ? this.states[at].rail : this.states[at].door) >= 1
  }

  // delay is how long the bay a station lies in takes from shut to ready, s; 0
  // for a station outside.
  delay(station: number): number {
    const bay = this.list[this.of(station)]
    return bay ? bay.open + (bay.extend ?? 0) : 0
  }

  // barred reports whether the switch keeps the bay a station lies in shut.
  barred(station: number): boolean {
    return this.order < 0 && this.of(station) >= 0
  }

  // wanted reports whether a bay is to stand open: held so by the switch, or
  // called for where the switch leaves it to the rounds.
  private wanted(at: number): boolean {
    return this.order > 0 || (this.order === 0 && this.states[at].call > 0)
  }

  // call asks for the bay a station lies in, and holds it open.
  call(station: number) {
    const at = this.of(station)
    if (at >= 0 && this.order >= 0) this.states[at].call = LINGER
  }

  // heed is a pose's word on which bays are called for: each is, until a pose
  // says otherwise.
  heed(bits: number) {
    this.states.forEach((s, at) => (s.call = (bits >> at) & 1 ? Infinity : 0))
  }

  // step moves every bay on, and each station's launcher where the jet's rounds
  // are given.
  step(seconds: number, jet?: () => Rounds) {
    this.list.forEach((bay, at) => {
      step(bay, this.states[at], seconds, this.wanted(at))
      if (jet) this.stroke(at, seconds > LINGER, jet)
    })
    this.draw()
  }

  // called is a bit for each bay called for, by a round or the switch, the first
  // the lowest.
  called(): number {
    return this.states.reduce((bits, _, at) => (this.wanted(at) ? bits | (1 << at) : bits), 0)
  }

  // echo is what the open bays add to the aircraft's radar signature now, m².
  echo(): number {
    return this.list.reduce((total, bay, at) => total + bay.echo * this.states[at].door, 0)
  }
}

// bays is an aircraft's own, all shut.
export const bays = (kind: string = STANDARD): Bays => new Bays(airframe(kind).bays ?? [], kind)
