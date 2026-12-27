// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// RWR (#28): the ALR-67 at game fidelity - a passive, bearing-only receiver. A
// search radar is heard as periodic paints as its sweep crosses us, an STT on
// us is continuous, an STT on someone else is silence; contacts age off when
// the paints stop. The feeds are #30's emitters, and a missile is heard only
// when its own seeker wakes, about ten miles out.
//
// A threat actively engaging us (#241) is the set's third state after search
// and lock: an STT on us guiding a round of his in flight, or a round's own
// seeker on us. The ALR-67 flashes its symbol and its category light and
// sounds the fast warble for it; a lock is the critical band, the light steady
// and the slow warble; a new emitter or a threat moving to another band is the
// single short tone.

export const NM = 1852

export type RwrEmitter = {
  id: number | string
  x: number
  z: number
  nosex: number // his horizontal nose direction, normalised — the scan cone's axis
  nosez: number
  mode: 1 | 2 // search / STT
  locked: boolean // STT with US as the target
  guiding?: boolean // that STT is guiding a round of his in flight at us (#241)
  launched?: number // how many radar rounds he has fired at us, a running count (#257): a rise while his STT holds us is a launch the set hears
  symbol?: string // what the set shows for it, where it is no jet
}
export type RwrContact = {
  id: number | string
  bearing: number
  locked: boolean
  missile?: boolean
  engaged?: boolean // actively engaging us: guiding a round at us, or a round's own seeker (#241)
  launched?: number // his launch count when last heard (#257)
  symbol?: string
  at: number
}

// SHIP is the symbol of a ship's radar: a guess, no public source showing the ALR-67's.
export const SHIP = 'S'
const MAST = 25 // m over the sea a ship's radars stand: a guess
const HORIZON = 4122 // a radar is heard to this times the sum of the square roots of both heights, m: four thirds of the earth

// ships_heard is each ship's radars as the set hears them: they look all round, so
// she always faces us, out to where the sea hides them. y is the height over it.
export function ships_heard(
  own: { x: number; y: number; z: number },
  ships: { id: string; x: number; z: number; searching: boolean; locked: boolean }[]
): RwrEmitter[] {
  const reach = HORIZON * (Math.sqrt(MAST) + Math.sqrt(Math.max(0, own.y)))
  return ships.flatMap((s) => {
    const dx = own.x - s.x
    const dz = own.z - s.z
    const range = Math.hypot(dx, dz) || 1
    if ((!s.searching && !s.locked) || range > reach) return []
    return [{ id: s.id, x: s.x, z: s.z, nosex: dx / range, nosez: dz / range, mode: s.locked ? 2 : 1, locked: s.locked, symbol: SHIP }]
  })
}

// band is the azimuth indicator's ring a contact is drawn in: 0 a search
// paint, 1 a radar locked on, 2 a missile's seeker.
export function band(c: { locked: boolean; missile?: boolean }): number {
  return c.missile ? 2 : c.locked ? 1 : 0
}

// NEAR is how far a symbol moves between a recording's samples and is still
// the same symbol: a jet crossing at 10 km moves under 2 degrees a sample.
const NEAR = (10 * Math.PI) / 180

// arrived counts the symbols a replay's step brings (#221): each of the
// recorded picture with no symbol of the same band within NEAR of it at the
// last step, matched one to one, which is what the live set's single short
// tone announces (heard: a new symbol, or one moved to another band). The
// recording names no emitter, so a symbol is known by its band and where it
// sits.
export function arrived(
  before: { band: number; bearing: number }[],
  after: { band: number; bearing: number }[]
): number {
  const left = [...before]
  let count = 0
  for (const s of after) {
    let best = -1
    let gap = NEAR
    left.forEach((b, k) => {
      if (b.band !== s.band) return
      const d = Math.abs(Math.atan2(Math.sin(b.bearing - s.bearing), Math.cos(b.bearing - s.bearing)))
      if (d <= gap) {
        gap = d
        best = k
      }
    })
    if (best < 0) count++
    else left.splice(best, 1)
  }
  return count
}

// RwrSeeker is an active missile seeker painting us — the round's own radar,
// not its shooter's. Bearing is all a receiver gets.
export type RwrSeeker = { id: number | string; x: number; z: number }

// RwrMotion is a position and a velocity in world metres and metres a second.
export type RwrMotion = {
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
}

// live reports whether a contact is still being heard as it was last heard
// (#248): within half a second for a radar, a second for a seeker - the
// windows the warnings count by. The symbol stays up for AGE after its last
// paint, but only a live lock is ringed, flashes or sits in the lock band: a
// radar that dropped its lock, or died, otherwise went on reading as locked
// and engaging for eight seconds after its tones and its light had stopped.
export function live(c: RwrContact, time: number): boolean {
  return time - c.at < (c.missile ? 1.0 : 0.5)
}

// incoming reports whether a radar round is a threat to us, judged as the
// world server's bots judge one: its seeker painting us (phase 1 or 2: active
// or pitbull; a loose round, 3, has nothing in its seeker and flies ballistic)
// and the round still closing, its velocity relative to ours along the line to
// us. One that has gone by flies on until its battery dies, and warning of it
// told the pilot to keep defending a round that had missed. A loose round's
// warning also set the jammer radiating, which drew the round back onto us
// through its home-on-jam (#221).
export function incoming(
  phase: number,
  round: RwrMotion,
  own: RwrMotion
): boolean {
  if (phase !== 1 && phase !== 2) return false
  const dx = own.x - round.x
  const dy = own.y - round.y
  const dz = own.z - round.z
  return (
    (round.vx - own.vx) * dx +
      (round.vy - own.vy) * dy +
      (round.vz - own.vz) * dz >
    0
  )
}

// RwrRound is a round as single player's pool holds it: its slot, whether it
// is flying and whether it is the bandit's, its seeker phase, and its position
// and velocity.
export type RwrRound = {
  slot: number
  active: boolean
  enemy: boolean
  phase?: number
  px: number
  py: number
  pz: number
  vx: number
  vy: number
  vz: number
}

// threats is single player's third voice: the bandit's rounds that are
// incoming, each painting us from where it is.
export function threats(
  rounds: RwrRound[],
  own: RwrMotion
): RwrSeeker[] {
  const seekers: RwrSeeker[] = []
  for (const m of rounds) {
    if (!m.active || !m.enemy) continue
    if (
      !incoming(
        m.phase ?? 0,
        { x: m.px, y: m.py, z: m.pz, vx: m.vx, vy: m.vy, vz: m.vz },
        own
      )
    )
      continue
    seekers.push({ id: 'bandit-round-' + m.slot, x: m.px, z: m.pz })
  }
  return seekers
}

const CONE = 0.342 // cos 70°: his scan half-width — outside it his sweep never touches us
const REACH = 60 * NM // one-way listening range: a receiver hears further than the radar sees
const REVISIT = 2.2 // his sweep's revisit floor, seconds; jitter rides on top
const JITTER = 1.6
const AGE = 8 // seconds a contact survives without a fresh paint

// toward is the bearing from the jet to a point, both in the engine's frame (x
// east, z south): radians clockwise from north. One reading for every voice -
// the seeker's once had its own, and drew the symbol off by twice the jet's
// distance south of the frame's anchor.
function toward(own: { x: number; z: number }, x: number, z: number): number {
  return Math.atan2(x - own.x, own.z - z)
}

export class Rwr {
  contacts: RwrContact[] = []
  paints = 0 // cumulative search paints — the harness's cadence probe
  time = 0
  private next = new Map<number | string, number>() // per-emitter: when his sweep next crosses us

  reset(): void {
    this.contacts = []
    this.next.clear()
    this.time = 0
    this.paints = 0
  }

  // step returns how many symbols appeared or moved to another band, or
  // launched at us from a lock (#257), which is what the single short tone
  // announces (#241), and whether a seeker paints us.
  step(
    dt: number,
    own: { x: number; z: number },
    emitters: RwrEmitter[],
    random: () => number = Math.random,
    seekers: RwrSeeker[] = []
  ): { fresh: number; missile: boolean } {
    this.time += dt
    let fresh = 0
    // Active seekers first: a round hunting US is the loudest thing the
    // receiver will ever hear, and it owns its own symbol rather than
    // colouring the shooter's.
    for (const s of seekers) {
      const bearing = toward(own, s.x, s.z)
      const existing = this.contacts.find((c) => c.id === s.id)
      if (existing) {
        existing.bearing = bearing
        existing.at = this.time
      } else {
        this.contacts.push({
          id: s.id,
          bearing,
          locked: true,
          missile: true,
          engaged: true, // a round's own seeker on us engages us whoever launched it
          at: this.time,
        })
        fresh++
      }
    }
    for (const e of emitters) {
      if (e.mode === 2 && !e.locked) continue // his antenna is on someone else
      const dx = e.x - own.x
      const dz = e.z - own.z
      const range = Math.hypot(dx, dz) || 1
      const bearing = toward(own, e.x, e.z)
      if (e.locked) {
        fresh += this.heard(e.id, bearing, true, !!e.guiding, e.launched ?? 0, e.symbol)
        continue
      }
      const facing = (-dx * e.nosex + -dz * e.nosez) / range // him toward us, against his nose
      if (facing < CONE || range > REACH) continue
      const due = this.next.get(e.id) ?? 0
      if (this.time < due) continue
      this.next.set(e.id, this.time + REVISIT + random() * JITTER)
      this.paints++
      fresh += this.heard(e.id, bearing, false, false, e.launched ?? 0, e.symbol)
    }
    this.contacts = this.contacts.filter((c) => this.time - c.at < AGE)
    return { fresh, missile: this.warned() }
  }

  // warned: an active seeker is painting us right now.
  warned(): boolean {
    return this.contacts.some((c) => c.missile && live(c, this.time))
  }

  // engaging: a threat is actively engaging us right now (#241) - an STT on us
  // guiding a round, held as a lock is, or a seeker, held as warned() holds one.
  engaging(): boolean {
    return this.contacts.some((c) => c.engaged && live(c, this.time))
  }

  // live is the module's live() at the set's own clock: what the pictures ask.
  live(c: RwrContact): boolean {
    return live(c, this.time)
  }

  // heard refreshes an emitter's contact, or adds it. It answers 1 for a new
  // symbol, one moved between the search and lock bands, or a launch at us
  // from his lock (#257), which the single short tone announces, and 0
  // otherwise. A launch is a rise in his count: one already engaging us, his
  // first round still guided, makes no other change the ear could catch, and
  // the warble already running for it cannot rise. A count that falls is a
  // new jet behind the same symbol, and only resets it.
  private heard(
    id: number | string,
    bearing: number,
    locked: boolean,
    engaged = false,
    launched = 0,
    symbol?: string
  ): number {
    const existing = this.contacts.find((c) => c.id === id)
    if (existing) {
      const moved = existing.locked !== locked
      const fired = locked && launched > (existing.launched ?? 0)
      existing.bearing = bearing
      existing.locked = locked
      existing.engaged = engaged
      existing.launched = launched
      existing.at = this.time
      return moved || fired ? 1 : 0
    }
    this.contacts.push({ id, bearing, locked, engaged, launched, at: this.time, ...(symbol && { symbol }) })
    return 1
  }

  locked(): boolean {
    return this.contacts.some((c) => c.locked && live(c, this.time))
  }

  // alarm is the set's state for its tones and its category light: 2 while a
  // threat engages us, 1 while one only locks us, 0 otherwise.
  alarm(): 0 | 1 | 2 {
    return this.engaging() ? 2 : this.locked() ? 1 : 0
  }
}
