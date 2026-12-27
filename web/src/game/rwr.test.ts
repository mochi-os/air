// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { Rwr, NM, SHIP, incoming, ships_heard, threats, live, arrived, band } from './rwr'

const own = { x: 0, z: 0 }
const steady = () => 0 // no jitter: his sweep revisits every 2.2 s exactly

// An emitter 12 nmi due north, nose pointing south — straight at us: we sit on
// the axis of his scan cone.
const facing = {
  id: 3,
  x: 0,
  z: -12 * NM,
  nosex: 0,
  nosez: 1,
  mode: 1 as const,
  locked: false,
}

function run(rwr: Rwr, emitters: Parameters<Rwr['step']>[2], seconds: number) {
  let fresh = 0
  for (let i = 0; i < seconds * 60; i++)
    fresh += rwr.step(1 / 60, own, emitters, steady).fresh
  return fresh
}

describe('search paints', () => {
  it('are periodic — his sweep, not a steady stare', () => {
    const rwr = new Rwr()
    const fresh = run(rwr, [facing], 9)
    // paints at 0, 2.2, 4.4, 6.6, 8.8 — five crossings, ONE symbol, ONE chirp
    expect(rwr.paints).toBe(5)
    expect(rwr.contacts.length).toBe(1)
    expect(fresh).toBe(1)
    expect(rwr.contacts[0].bearing).toBeCloseTo(0, 5) // due north
    expect(rwr.contacts[0].locked).toBe(false)
  })
  it('silence outside his scan cone — a radar pointed away cannot light us', () => {
    const rwr = new Rwr()
    const away = { ...facing, nosez: -1 } // nose north: we are behind him
    run(rwr, [away], 9)
    expect(rwr.paints).toBe(0)
    expect(rwr.contacts.length).toBe(0)
  })
  it('silence beyond the listening range', () => {
    const rwr = new Rwr()
    const far = { ...facing, z: -70 * NM }
    run(rwr, [far], 5)
    expect(rwr.paints).toBe(0)
  })
})

describe('lock', () => {
  it('an STT on us is continuous, one chirp on appearance', () => {
    const rwr = new Rwr()
    const stt = { ...facing, mode: 2 as const, locked: true }
    const fresh = run(rwr, [stt], 2)
    expect(fresh).toBe(1)
    expect(rwr.locked()).toBe(true)
    expect(rwr.time - rwr.contacts[0].at).toBeLessThan(0.05) // painted this frame, not periodically
  })
  it('an STT on someone else is silence', () => {
    const rwr = new Rwr()
    const other = { ...facing, mode: 2 as const, locked: false }
    run(rwr, [other], 5)
    expect(rwr.contacts.length).toBe(0)
  })
  // The ALR-67's single short tone marks a new emitter or a threat moved to
  // another band (#241): a lock breaking moves it out of the critical band.
  it('a broken lock demotes to periodic paints, one short tone for the move between bands', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...facing, mode: 2 as const, locked: true }], 1)
    const fresh = run(rwr, [facing], 1)
    expect(fresh).toBe(1) // same symbol, a band further out
    expect(rwr.contacts[0].locked).toBe(false)
    expect(rwr.locked()).toBe(false)
    expect(run(rwr, [facing], 5)).toBe(0) // its later paints are the same band: no tone
  })
  it('a search radar that locks moves into the lock band with one short tone', () => {
    const rwr = new Rwr()
    expect(run(rwr, [facing], 1)).toBe(1) // the new emitter
    expect(run(rwr, [{ ...facing, mode: 2 as const, locked: true }], 1)).toBe(1) // the move
    expect(run(rwr, [{ ...facing, mode: 2 as const, locked: true }], 2)).toBe(0)
  })
})

// A threat actively engaging us (#241): an STT on us guiding a round of his,
// or a round's own seeker. The set flashes it and sounds the fast warble.
describe('engagement', () => {
  const guiding = { ...facing, mode: 2 as const, locked: true, guiding: true }
  it('an STT guiding a round at us engages us, and the alarm rises from the lock to the engagement', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...facing, mode: 2 as const, locked: true }], 1)
    expect(rwr.alarm()).toBe(1)
    expect(rwr.engaging()).toBe(false)
    expect(run(rwr, [guiding], 1)).toBe(0) // still the lock band: the flash and the fast warble say it, not the short tone
    expect(rwr.contacts[0].engaged).toBe(true)
    expect(rwr.engaging()).toBe(true)
    expect(rwr.alarm()).toBe(2)
  })
  it('falls back to the lock once he stops guiding, and to nothing once his lock goes', () => {
    const rwr = new Rwr()
    run(rwr, [guiding], 1)
    run(rwr, [{ ...facing, mode: 2 as const, locked: true }], 1)
    expect(rwr.engaging()).toBe(false)
    expect(rwr.alarm()).toBe(1)
    run(rwr, [], 1)
    expect(rwr.alarm()).toBe(0)
  })
  it('guiding a round at someone else is no engagement of us: his lock is not on us', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...facing, mode: 2 as const, locked: false, guiding: true }], 2)
    expect(rwr.contacts).toHaveLength(0)
    expect(rwr.alarm()).toBe(0)
  })
  it("a round's own seeker on us engages us, and goes as warned() does", () => {
    const rwr = new Rwr()
    rwr.step(1 / 60, own, [], steady, [{ id: 'm1', x: 0, z: -6 * NM }])
    expect(rwr.contacts[0].engaged).toBe(true)
    expect(rwr.alarm()).toBe(2)
    for (let i = 0; i < 90; i++) rwr.step(1 / 60, own, [], steady)
    expect(rwr.engaging()).toBe(false)
    expect(rwr.alarm()).toBe(0)
  })
})

// A launch at us from his lock (#257): his running count of radar rounds fired
// at us rises, and the set sounds the single short tone for it - even while it
// already warbles fast for his first round, where nothing else changes.
describe('launch', () => {
  const guiding = { ...facing, mode: 2 as const, locked: true, guiding: true }
  it('a second round from a shooter already engaging us sounds the short tone', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...guiding, launched: 1 }], 1) // his first round, guided: the fast warble
    expect(rwr.alarm()).toBe(2)
    expect(run(rwr, [{ ...guiding, launched: 1 }], 1)).toBe(0) // nothing new
    expect(run(rwr, [{ ...guiding, launched: 2 }], 1)).toBe(1) // the second leaves his rail: one tone, once
  })
  it('a round fired from no lock on us is not heard, and the lock that follows sounds once, for its band', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...facing, launched: 0 }], 3) // his search paints
    expect(run(rwr, [{ ...facing, launched: 1 }], 3)).toBe(0) // a round fired on his trackfile: the set hears no guidance
    expect(run(rwr, [{ ...facing, mode: 2 as const, locked: true, launched: 1 }], 1)).toBe(1) // his lock: the move to the lock band, not a launch as well
  })
  it('a count that falls is another jet behind the symbol: no tone, and its next launch sounds', () => {
    const rwr = new Rwr()
    run(rwr, [{ ...guiding, launched: 3 }], 1)
    expect(run(rwr, [{ ...guiding, launched: 0 }], 1)).toBe(0)
    expect(run(rwr, [{ ...guiding, launched: 1 }], 1)).toBe(1)
  })
})

describe('aging', () => {
  it('a contact whose paints stop ages off the ring', () => {
    const rwr = new Rwr()
    run(rwr, [facing], 1)
    expect(rwr.contacts.length).toBe(1)
    run(rwr, [], 9)
    expect(rwr.contacts.length).toBe(0)
  })
  it('a re-appearing threat chirps again', () => {
    const rwr = new Rwr()
    run(rwr, [facing], 1)
    run(rwr, [], 9) // gone
    const fresh = run(rwr, [facing], 1)
    expect(fresh).toBe(1)
  })
})

// The third voice (#27 phase 2d): an active seeker. The Hornet has no
// missile warner and the AIM-120's motor is reduced-smoke, so the launch
// itself is silent — the receiver learns of the shot when the round's OWN
// radar wakes and starts painting.
// The engine's frame follows the jet and re-anchors only 4 km out, so the jet
// is rarely at the origin: each voice's bearing must be read from where he is.
describe('bearings away from the frame origin', () => {
  const far = { x: 1500, z: 3000 } // the jet 3 km south and 1.5 km east of the anchor
  it("draws an active seeker where it is, not mirrored through the anchor", () => {
    const rwr = new Rwr()
    rwr.step(1 / 60, far, [], steady, [{ id: 'm1', x: far.x, z: far.z - 2000 }]) // 2 km due north of him
    expect(rwr.contacts[0].bearing).toBeCloseTo(0, 6)
    rwr.step(1 / 60, far, [], steady, [{ id: 'm1', x: far.x + 2000, z: far.z }]) // then due east
    expect(rwr.contacts[0].bearing).toBeCloseTo(Math.PI / 2, 6)
  })
  it("draws an emitter where it is", () => {
    const rwr = new Rwr()
    rwr.step(1 / 60, far, [{ ...facing, locked: true, mode: 2, x: far.x, z: far.z - 12 * NM }], steady)
    expect(rwr.contacts[0].bearing).toBeCloseTo(0, 6)
  })
})

describe('missile warning', () => {
  it('an active seeker raises MISSILE, distinct from a lock', () => {
    const rwr = new Rwr()
    const seeker = [{ id: 'm1', x: 0, z: -6 * NM }]
    expect(rwr.warned()).toBe(false)
    const first = rwr.step(1 / 60, own, [], steady, seeker)
    expect(first.fresh).toBe(1) // one chirp as the symbol appears
    expect(first.missile).toBe(true)
    expect(rwr.warned()).toBe(true)
    const contact = rwr.contacts.find((c) => c.id === 'm1')
    expect(contact?.missile).toBe(true)
    expect(contact?.locked).toBe(true) // continuous, like an STT — it is staring at us
  })

  it('goes quiet when the seeker stops painting — the round is gone or blind', () => {
    const rwr = new Rwr()
    rwr.step(1 / 60, own, [], steady, [{ id: 'm1', x: 0, z: -6 * NM }])
    expect(rwr.warned()).toBe(true)
    for (let i = 0; i < 90; i++) rwr.step(1 / 60, own, [], steady) // 1.5 s of silence
    expect(rwr.warned()).toBe(false)
  })

  // The single-player feed: the bandit's rounds, judged as the server's bots
  // judge them. We fly north at 250 m/s; a round 6 nmi ahead flies south at 900.
  const jet = { x: 0, y: 5000, z: 0, vx: 0, vy: 0, vz: -250 }
  const ahead = { x: 0, y: 5000, z: -6 * NM, vx: 0, vy: 0, vz: 900 }
  it('a round whose seeker is awake and still closing is incoming', () => {
    expect(incoming(1, ahead, jet)).toBe(true) // active
    expect(incoming(2, ahead, jet)).toBe(true) // pitbull
  })
  it('a round that has gone by is not, whatever its seeker', () => {
    const past = { ...ahead, z: 2000 } // 2 km behind us, still flying south
    expect(incoming(1, past, jet)).toBe(false)
    expect(incoming(3, past, jet)).toBe(false) // loose: ballistic after the miss
  })
  it('a round still in midcourse is silent: its own radar is not on yet', () => {
    expect(incoming(0, ahead, jet)).toBe(false)
  })
  it('a loose round paints no one, even closing: nothing in its seeker, ballistic (#221)', () => {
    expect(incoming(3, ahead, jet)).toBe(false)
  })
  it('judges the closure relative to us: a round we outrun is not closing', () => {
    const chasing = { x: 0, y: 5000, z: 3000, vx: 0, vy: 0, vz: -200 } // behind us, slower than we fly
    expect(incoming(1, chasing, jet)).toBe(false)
    expect(incoming(1, { ...chasing, vz: -400 }, jet)).toBe(true)
  })

  it("feeds the receiver the bandit's incoming rounds from the pool, and nothing else", () => {
    const round = (slot: number, more: object) => ({
      slot,
      active: true,
      enemy: true,
      phase: 1,
      px: 0,
      py: 5000,
      pz: -6 * NM,
      vx: 0,
      vy: 0,
      vz: 900,
      ...more,
    })
    const pool = [
      round(0, {}), // the bandit's, awake and closing
      round(1, { pz: 2000 }), // the bandit's, gone by
      round(2, { enemy: false }), // ours
      round(3, { active: false }), // an idle pool slot
      round(4, { phase: undefined }), // a heater: no seeker phase
    ]
    expect(threats(pool, jet)).toEqual([
      { id: 'bandit-round-0', x: 0, z: -6 * NM },
    ])
  })
  it('the warning clears once the round has gone by', () => {
    const rwr = new Rwr()
    const round = {
      slot: 0,
      active: true,
      enemy: true,
      phase: 2,
      px: 0,
      py: 5000,
      pz: -1000,
      vx: 0,
      vy: 0,
      vz: 900,
    }
    rwr.step(1 / 60, own, [], steady, threats([round], jet))
    expect(rwr.warned()).toBe(true)
    const past = { ...round, phase: 3, pz: 1500 } // through the fuse window and out behind us, ballistic
    for (let i = 0; i < 90; i++)
      rwr.step(1 / 60, own, [], steady, threats([past], jet))
    expect(rwr.warned()).toBe(false)
  })

  // live (#248): one window for every warning and every picture.
  it('hears a radar as live for half a second and a seeker for a second', () => {
    const at = 10
    expect(live({ id: 1, bearing: 0, locked: true, at }, at + 0.4)).toBe(true)
    expect(live({ id: 1, bearing: 0, locked: true, at }, at + 0.6)).toBe(false)
    expect(live({ id: 2, bearing: 0, locked: true, missile: true, at }, at + 0.9)).toBe(true)
    expect(live({ id: 2, bearing: 0, locked: true, missile: true, at }, at + 1.1)).toBe(false)
  })
  it('a lock alone is never a missile warning', () => {
    const rwr = new Rwr()
    rwr.step(1 / 60, own, [{ ...facing, mode: 2, locked: true }], steady)
    expect(rwr.locked()).toBe(true)
    expect(rwr.warned()).toBe(false)
  })
})

describe('a ship\'s radars', () => {
  const ship = { id: 'ship:burke', x: 0, z: -20000, searching: true, locked: false }
  const high = { x: 0, y: 3000, z: 0 }
  it('are heard searching from every side, under a symbol of their own', () => {
    for (const [x, z] of [[0, -20000], [20000, 0], [-14000, 14000]]) {
      const rwr = new Rwr()
      run(rwr, ships_heard(high, [{ ...ship, x, z }]), 3)
      expect(rwr.contacts).toHaveLength(1)
      expect(rwr.contacts[0]).toMatchObject({ id: 'ship:burke', symbol: SHIP, locked: false })
      expect(rwr.alarm()).toBe(0)
    }
  })
  it('warn of a lock while one follows us, and are still while they are off or follow another', () => {
    const rwr = new Rwr()
    run(rwr, ships_heard(high, [{ ...ship, searching: false, locked: true }]), 1)
    expect(rwr.alarm()).toBe(1)
    expect(rwr.contacts[0].symbol).toBe(SHIP)
    expect(ships_heard(high, [{ ...ship, searching: false }])).toEqual([])
  })
  it('are heard no further than the sea hides them, a low jet the sooner', () => {
    const far = (z: number, y: number) => ships_heard({ ...high, y }, [{ ...ship, z: -z }]).length
    expect([far(40000, 30), far(45000, 30), far(45000, 3000)]).toEqual([1, 0, 1]) // 43.2 km at 30 m
    expect(far(10000, -5)).toBe(1)
  })
})

// A replay's RWR knows each symbol only by its band and where it sits (#221).
describe('the symbols a replay step brings', () => {
  const D = Math.PI / 180
  const at = (b: number, degrees: number) => ({ band: b, bearing: degrees * D })
  it('counts a new symbol and one moved to another band, not one that moved a little', () => {
    expect(arrived([], [at(0, 90)])).toBe(1)
    expect(arrived([at(0, 90)], [at(0, 92)])).toBe(0)
    expect(arrived([at(0, 90)], [at(1, 90)])).toBe(1) // locked on
    expect(arrived([at(1, 90)], [at(0, 90)])).toBe(1) // and back to search
  })
  it('counts a symbol that replaces another in the same band, which a count of each band cannot see', () => {
    expect(arrived([at(0, 90)], [at(0, 200)])).toBe(1)
  })
  it('matches one to one across north and among neighbours', () => {
    expect(arrived([at(0, 359)], [at(0, 2)])).toBe(0)
    expect(arrived([at(0, 90)], [at(0, 91), at(0, 92)])).toBe(1) // two where one was
    expect(arrived([at(0, 90), at(0, 95)], [at(0, 91), at(0, 96)])).toBe(0)
  })
  it('bands a contact as the indicator draws it', () => {
    expect([band({ locked: false }), band({ locked: true }), band({ locked: true, missile: true })]).toEqual([0, 1, 2])
  })
})
