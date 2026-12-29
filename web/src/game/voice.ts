// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The voice alert system (NATOPS A1-F18AC-NFM-000 2.17.3). A message announces
// once when its condition comes on and needs no reset; it announces again only
// after the condition has been gone for 5 seconds and returns. A message that
// has started is never interrupted, so a higher priority one waits for it to
// finish. BINGO repeats every 30 seconds while the fuel stays below bingo
// (2.2.10.4, MC OFP 19C), the GPWS CHECK GEAR call every 8 seconds while the
// jet stays in the gear-up landing condition (2.17.5.4), and the GPWS recovery
// calls back to back until the warning clears (2.17.4.3.1).

// Every message, highest priority first. The GPWS recovery calls come first,
// having priority over all other cues (2.17.4.3.1, 2.17.5.4); NATOPS orders the
// fire warnings (2.14.1: ENGINE FIRE LEFT, then RIGHT); ALTITUDE is a warning
// (2.17.3), the single call of the secondary radar and barometric low-altitude
// warnings (2.12.5.2, 2.12.5.3); the cautions follow the severity of what they
// announce.
export const MESSAGES = [
  'PULL UP',
  'POWER',
  'ROLL LEFT',
  'ROLL RIGHT',
  'ENGINE FIRE LEFT',
  'ENGINE FIRE RIGHT',
  'CHECK GEAR',
  'ALTITUDE',
  'FLIGHT CONTROLS',
  'ENGINE LEFT',
  'ENGINE RIGHT',
  'FUEL LOW',
  'BINGO',
] as const
export type Message = (typeof MESSAGES)[number]

// Condition is what can set a jet's voice off: a message of the F/A-18C's, or
// what only other jets speak of (voices.ts). FLAMEOUT is every engine stopped,
// for a jet that says so in place of naming each; CAUTION any caution with no
// words of its own; TRACKED a radar locked on us, and the MISSILEs one guiding
// at us or a missile's own seeker, by the side it is first heard from.
export type Condition =
  | Message
  | 'FLAMEOUT'
  | 'CAUTION'
  | 'AUTOPILOT'
  | 'SPEED BRAKES'
  | 'SPEED LOW'
  | 'TANKS EMPTY'
  | 'DISPENSING'
  | 'DECOYS LOW'
  | 'DECOYS OUT'
  | 'LOCK'
  | 'TRACKED'
  | 'MISSILE AHEAD'
  | 'MISSILE BEHIND'
  | 'MISSILE LEFT'
  | 'MISSILE RIGHT'

// Call is one thing a voice says: the conditions that set it off, each in one
// call only, the recording, how many seconds after it starts it is said again
// while one lasts, if it is, and how long one must have lasted first.
export interface Call {
  on: readonly Condition[]
  say: string
  repeat?: number
  delay?: number
}

// The caution and warning rows that raise each message, and the DDI captions
// whose voice replaces the master caution tone. FLAMEOUT is both engines flamed
// out, so both ENGINE calls; a fuel fire lights both FIRE lights, so both ENGINE
// FIRE calls, left first (2.14.1). The FCS row is a jammed control surface,
// which the jet shows as AIL OFF, RUD OFF or FLAPS OFF, all voiced FLIGHT
// CONTROLS (2.8.4.6). FUEL LO says FUEL LOW alone: BINGO keeps its own row
// beside it, so its voice and repeat come from there.
export const SPOKEN: Record<string, readonly Message[]> = {
  'L ENG FIRE': ['ENGINE FIRE LEFT'],
  'R ENG FIRE': ['ENGINE FIRE RIGHT'],
  'FUEL FIRE': ['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT'],
  'L FLAMEOUT': ['ENGINE LEFT'],
  'R FLAMEOUT': ['ENGINE RIGHT'],
  FCS: ['FLIGHT CONTROLS'],
  'L ENG': ['ENGINE LEFT'],
  'R ENG': ['ENGINE RIGHT'],
  FLAMEOUT: ['ENGINE LEFT', 'ENGINE RIGHT'],
  'FUEL LO': ['FUEL LOW'],
  BINGO: ['BINGO'],
}

const REPEAT: Partial<Record<Message, number>> = { BINGO: 30, 'CHECK GEAR': 8, 'PULL UP': 0, POWER: 0, 'ROLL LEFT': 0, 'ROLL RIGHT': 0 }
// HORNET is the F/A-18C's own calls, a recording for each message.
export const HORNET: readonly Call[] = MESSAGES.map((message) => ({ on: [message], say: message.toLowerCase().replace(/ /g, '-'), repeat: REPEAT[message] }))

// raised is what a caution row or a DDI caption sets off in a voice: the
// conditions of its own that the voice has calls for. It is asked every step, so
// each answer is kept.
const answers = new WeakMap<readonly Call[], Map<string, readonly Condition[]>>()
export function raised(key: string, calls: readonly Call[]): readonly Condition[] {
  let known = answers.get(calls)
  if (!known) answers.set(calls, (known = new Map()))
  let own = known.get(key)
  if (!own) {
    const has = (condition: Condition) => calls.some((call) => call.on.includes(condition))
    if (key === 'FLAMEOUT' && has('FLAMEOUT')) own = ['FLAMEOUT']
    else if (key === 'AUTO PILOT' && has('AUTOPILOT')) own = ['AUTOPILOT']
    else own = (SPOKEN[key] ?? []).filter(has)
    known.set(key, own)
  }
  return own
}

// quarter is the side a missile comes from by its bearing off the nose, radians,
// positive to the right.
export function quarter(bearing: number): Condition {
  const off = Math.atan2(Math.sin(bearing), Math.cos(bearing))
  if (Math.abs(off) <= Math.PI / 4) return 'MISSILE AHEAD'
  if (Math.abs(off) >= (3 * Math.PI) / 4) return 'MISSILE BEHIND'
  return off > 0 ? 'MISSILE RIGHT' : 'MISSILE LEFT'
}

const CLEAR = 5 // seconds a condition must be gone before it announces again
const GAP = 0.3 // seconds of silence after a message before the next starts

interface Heard {
  spoken: number // when its call last started, -Infinity while armed
  seen: number // when the condition was last on
  since: number // when it came on, Infinity while it is off
}
interface Queue {
  calls: readonly Call[] // highest priority first
  until: number // the wall time the call playing ends, with its gap
  heard: Map<Condition, Heard>
}

export function voice_queue(calls: readonly Call[] = HORNET): Queue {
  return {
    calls,
    until: -Infinity,
    heard: new Map(calls.flatMap((call) => call.on).map((condition) => [condition, { spoken: -Infinity, seen: -Infinity, since: Infinity }])),
  }
}

// voice_step advances the queue to time (seconds of the world's clock) with
// the conditions that are on, and starts the call due, if any: speak plays the
// one a condition sets off and returns its length in seconds. A call plays out
// at its own length on the wall clock (wall, seconds), whatever the time
// compression, so the queue is busy until then; its repeats and the 5 s
// clearing run on the world's clock, and a call whose condition has gone by the
// queue's turn is not spoken. A call several conditions set off is said again
// as another of them comes on.
export function voice_step(
  queue: Queue,
  time: number,
  wall: number,
  active: ReadonlySet<Condition>,
  speak: (condition: Condition) => number
): Condition | null {
  for (const [condition, heard] of queue.heard) {
    if (active.has(condition)) {
      heard.since = Math.min(heard.since, time)
      heard.seen = time
    } else {
      heard.since = Infinity
      if (time - heard.seen >= CLEAR) heard.spoken = -Infinity
    }
  }
  if (wall < queue.until) return null
  for (const { on, repeat, delay = 0 } of queue.calls) {
    let due: Condition | undefined
    for (const condition of on) {
      if (!active.has(condition)) continue
      const { spoken, since } = queue.heard.get(condition) as Heard
      if (time - since < delay) continue
      if (spoken === -Infinity || (repeat !== undefined && time - spoken >= repeat)) due ??= condition
    }
    if (!due) continue
    for (const condition of on) if (active.has(condition)) (queue.heard.get(condition) as Heard).spoken = time
    queue.until = wall + speak(due) + GAP
    return due
  }
  return null
}
