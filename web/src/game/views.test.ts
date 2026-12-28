// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import aim9m from '../assets/aim9m.json'
import aim120c from '../assets/aim120c.json'
import { MOTOR_GLARE } from './fire'
import { MISSILES } from './missiles'
import {
  BACK,
  BEHIND,
  HOLD,
  RISE,
  anchored,
  countdown,
  declutter_load,
  spent,
  follow,
  foreground,
  foremost,
  newer,
  overlay_kept,
  overlay_load,
  overlay_next,
  overlay_shows,
  retake,
  ring,
  vantage,
  watch_on,
  type Flying,
  type Overlay,
} from './views'

// The HUD view's overlay (#260): its key pressed again steps from the SA
// panel with the edge display, to the edge display, the HUD alone and the
// world alone, and round again.
describe("the HUD view's overlay", () => {
  it('steps full, edge, clean, bare and round', () => {
    const seen: Overlay[] = []
    let o: Overlay = 'full'
    for (let i = 0; i < 5; i++) {
      seen.push(o)
      o = overlay_next(o)
    }
    expect(seen).toEqual(['full', 'edge', 'clean', 'bare', 'full'])
  })

  it('draws the panel only at full, the edge to edge, and the HUD and its messages to clean', () => {
    const table = (['full', 'edge', 'clean', 'bare'] as Overlay[]).map((o) =>
      (['panel', 'edge', 'messages', 'symbology'] as const).map((p) => overlay_shows(o, p))
    )
    expect(table).toEqual([
      [true, true, true, true],
      [false, true, true, true],
      [false, false, true, true],
      [false, false, false, false],
    ])
  })

  it('keeps every overlay for the next flight but the bare one, which it keeps as the clean HUD', () => {
    expect((['full', 'edge', 'clean', 'bare'] as Overlay[]).map(overlay_kept)).toEqual(['full', 'edge', 'clean', 'clean'])
  })

  it('reads the saved overlay, a bare one as clean, and a config from before it by the SA panel switch', () => {
    expect(overlay_load({ overlay: 'clean', repeater: 'sa' })).toBe('clean')
    expect(overlay_load({ overlay: 'bare' })).toBe('clean')
    for (const repeater of ['sa', 'left', 'right', 'center', 'rwr']) expect(overlay_load({ repeater })).toBe('full')
    for (const repeater of [undefined, '', 'radar', 'toString', 3]) expect(overlay_load({ repeater })).toBe('edge')
    expect(overlay_load({ overlay: 'loud' })).toBe('edge') // nothing it knows: a new player's, without the panel
  })
})

describe("the HUD's saved reject switch", () => {
  it('reads NORM, REJ 1 and REJ 2, and NORM for anything else', () => {
    expect([0, 1, 2, 3, -1, '2', undefined, null].map((declutter) => declutter_load({ declutter }))).toEqual([0, 1, 2, 0, 0, 0, 0, 0])
  })
})

describe('ring', () => {
  it('steps to the next, round to the first, and starts at the first for one not in it', () => {
    expect(ring(['a', 'b', 'c'], 'a')).toBe('b')
    expect(ring(['a', 'b', 'c'], 'c')).toBe('a')
    expect(ring(['a', 'b', 'c'], 'z')).toBe('a')
    expect(ring([], 'a')).toBeUndefined()
  })
})

// The weapon view (#263)
const at = (x: number, y = 0, z = 0) => ({ x, y, z })
function round(key: string, age: number, aim: { x: number; y: number; z: number } | null = at(1000)): Flying {
  return { key, age, position: at(0), velocity: at(300), aim }
}

describe('which weapon the view rides', () => {
  const list = [round('m2', 1.5), round('m0', 6), round('d7', 3)]
  it('enters on the one flying longest when the cockpit knows nothing against any', () => {
    expect(foremost(list)?.key).toBe('m0')
    expect(foremost([])).toBeUndefined()
  })
  it('steps to the next newer, the newest going round to the oldest, and to the oldest from one not flying', () => {
    expect(newer(list, 'm0')?.key).toBe('d7')
    expect(newer(list, 'd7')?.key).toBe('m2')
    expect(newer(list, 'm2')?.key).toBe('m0')
    expect(newer(list, 'gone')?.key).toBe('m0')
  })
  // #312: the oldest outright may be a round that missed and flies on to the
  // end of its battery; the view enters on the oldest the cockpit still
  // expects to arrive, by the fire control's forecast and the time of flight.
  const amraam = (key: string, age: number, impact: number | null): Flying => ({ ...round(key, age), name: 'AIM-120C', forecast: impact === null ? null : { active: 0, impact } })
  const heater = (key: string, age: number): Flying => ({ ...round(key, age), name: 'AIM-9M' })
  it('enters on the oldest still expected to arrive, past an AIM-120 forecast to miss or past its forecast arrival (#312)', () => {
    expect(foremost([amraam('m0', 40, -1), amraam('m1', 30, 0), amraam('m2', 12, 18), amraam('m3', 6, 25)])?.key).toBe('m2')
    expect(foremost([amraam('m0', 40, -1), heater('m1', 3)])?.key).toBe('m1') // a 9M tells the cockpit nothing against it
    expect(foremost([amraam('m0', 40, 0), amraam('m1', 8, null)])?.key).toBe('m1') // nor does a round fired with no trackfile
  })
  it('falls back on the oldest forecast to miss, and on the oldest spent only when nothing else flies (#312)', () => {
    expect(foremost([heater('m0', 21), amraam('m1', 15, 0), amraam('m2', 18, -1)])?.key).toBe('m2') // below even an older spent 9M
    expect(foremost([heater('m0', 21), heater('m1', 25)])?.key).toBe('m1')
    expect(foremost([heater('m0', 21), heater('m1', 4)])?.key).toBe('m1') // the spent one falls on harmless
  })
  it('steps in launch order still, and from one not flying to the foremost (#312)', () => {
    const fired = [amraam('m0', 40, -1), amraam('m1', 10, 20)]
    expect(newer(fired, 'gone')?.key).toBe('m1')
    expect(newer(fired, 'm1')?.key).toBe('m0') // the forecast miss is a step away, not out of reach
  })
  it('takes up the foremost once the hold is over, and after a seek (#312)', () => {
    const fired = [amraam('m1', 40, -1), amraam('m2', 10, 20)]
    const gone = follow(watch_on(round('m0', 50), 'hud'), fired, 10)!
    expect(follow(gone, fired, 10 + HOLD)?.key).toBe('m2')
    expect(retake(watch_on(round('m0', 50), 'hud'), fired)?.key).toBe('m2')
  })
})

describe('following the weapon', () => {
  it('takes its new state while it flies', () => {
    const w = watch_on(round('m0', 1), 'hud')
    const next = follow(w, [{ ...round('m0', 1.1), position: at(30) }], 10)
    expect(next).toMatchObject({ key: 'm0', age: 1.1, position: at(30), ended: null, back: 'hud' })
  })
  it('holds where it went for HOLD seconds, then takes up the oldest still flying', () => {
    const w = watch_on({ ...round('m0', 4), position: at(900) }, 'chase')
    const gone = follow(w, [round('m1', 2), round('m2', 3)], 10)!
    expect(gone).toMatchObject({ key: 'm0', ended: 10, position: at(900), back: 'chase' })
    expect(follow(gone, [round('m1', 2), round('m2', 3)], 10 + HOLD - 0.01)).toBe(gone)
    expect(follow(gone, [round('m1', 2), round('m2', 3)], 10 + HOLD)).toMatchObject({ key: 'm2', ended: null, back: 'chase' })
  })
  it('gives the view back once the hold is over with none in flight', () => {
    const gone = follow(watch_on(round('m0', 4), 'cockpit'), [], 20)!
    expect(follow(gone, [], 20 + HOLD)).toBeNull()
  })
  it('takes a younger round in the same slot for a new one, not the one watched', () => {
    const w = watch_on(round('m3', 9), 'hud')
    expect(follow(w, [round('m3', 0.2)], 5)).toMatchObject({ key: 'm3', ended: 5, age: 9 })
  })
})

// The weapon view's one camera (#315): behind the weapon and above its line,
// looking at what it goes for, the weapon in the foreground some 6 degrees
// below the centre and its flame clear of that centre.
type P = { x: number; y: number; z: number }
// angle is the angle at from between a and b
function angle(from: P, a: P, b: P): number {
  const u = [a.x - from.x, a.y - from.y, a.z - from.z],
    v = [b.x - from.x, b.y - from.y, b.z - from.z]
  return Math.acos(Math.min(1, (u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) / (Math.hypot(...u) * Math.hypot(...v))))
}
describe("the weapon view's camera place", () => {
  const D = Math.PI / 180
  const w = watch_on({ key: 'm0', age: 2, position: at(0, 1000, 0), velocity: at(0, 0, 300), aim: at(1000, 1000, 0) }, 'hud')
  it('stands behind the weapon and above its line, looking at what it guides on, the zoom held on the weapon', () => {
    expect(vantage(w)).toEqual({ eye: at(-BEHIND, 1000 + RISE, 0), look: at(1000, 1000, 0), anchor: at(0, 1000, 0) })
  })
  it('looks along its flight path with nothing to guide on', () => {
    expect(vantage({ ...w, aim: null })).toEqual({ eye: at(0, 1000 + RISE, -BEHIND), look: at(0, 1000, 1000), anchor: at(0, 1000, 0) })
  })
  it('frames the weapon some 6 degrees below the centre, whatever the range to what it goes for', () => {
    for (const range of [300, 1000, 10000, 40000]) {
      const place = vantage({ ...w, aim: at(range, 1000, 0) })
      const below = angle(place.eye, place.look, place.anchor) / D
      expect(below, `${range} m`).toBeGreaterThan(5)
      expect(below, `${range} m`).toBeLessThan(6)
      expect(place.anchor.y, 'below the line of sight').toBeLessThan(place.eye.y + ((place.look.y - place.eye.y) * (place.anchor.x - place.eye.x)) / (place.look.x - place.eye.x))
    }
  })
  // The motor's glare is drawn as a square turned to the eye, about the nozzle: from behind, its top edge must stay below
  // the centre, or it covers what the weapon goes for.
  const flame = MOTOR_GLARE
  it("keeps either round's flame off the centre of the look", () => {
    expect(flame).toBeGreaterThan(0)
    for (const [name, exit] of [['AIM-9M', aim9m.points.exit[0]], ['AIM-120C', aim120c.points.exit[0]]] as const)
      for (const range of [300, 1000, 10000]) {
        const place = vantage({ ...w, aim: at(range, 1000, 0) })
        const nozzle = at(exit, 1000, 0) // the weapon flies along +x toward what it goes for
        const reach = Math.hypot(nozzle.x - place.eye.x, nozzle.y - place.eye.y, nozzle.z - place.eye.z)
        const clear = (angle(place.eye, place.look, nozzle) - Math.atan(flame / 2 / reach)) / D
        expect(clear, `${name} at ${range} m`).toBeGreaterThan(1)
      }
  })
  it('stands back from where a weapon went, the burst in front of it and the zoom held on it', () => {
    const held = vantage({ ...w, ended: 3 })
    expect(held.eye.x).toBeCloseTo(-BEHIND - BACK, 1)
    expect(held.look).toEqual(at(1000, 1000, 0))
    expect(held.anchor).toEqual(at(0, 1000, 0))
  })
})

// The zoom from behind the weapon (#308): the field narrows about the weapon,
// not about the point it goes for, so the weapon keeps its place on the screen
// and grows there. The engine divides the view's 45 degrees by the zoom.
describe("the weapon view's zoom from behind", () => {
  const D = Math.PI / 180
  const w = watch_on({ key: 'm0', age: 2, position: at(0, 1000, 0), velocity: at(300, 0, 0), aim: at(1000, 1000, 0) }, 'hud')
  const place = vantage(w)
  const off = angle(place.eye, place.look, place.anchor) // the weapon below the line of sight at 1x, about atan(RISE / BEHIND)
  // screen is where a point at angle a off the line of sight sits, as a share
  // of the half-height, at zoom z
  const screen = (a: number, z: number) => Math.tan(a) / Math.tan((22.5 / z) * D)
  it('holds the weapon where it sits at 1x, inside the frame, at every zoom', () => {
    expect(off).toBeCloseTo(Math.atan(RISE / BEHIND), 2)
    for (const z of [0.6, 1.5, 2, 3, 4]) {
      const magnification = Math.tan(22.5 * D) / Math.tan((22.5 / z) * D)
      const look = anchored(place.eye, place.look, place.anchor, magnification)
      const a = angle(place.eye, look, place.anchor)
      expect(screen(a, z), `zoom ${z}`).toBeCloseTo(screen(off, 1), 6)
      expect(screen(a, z)).toBeLessThan(1)
      expect(look.z, 'in the plane of the eye, the look and the weapon').toBeCloseTo(0, 9)
      expect(look.y, 'turned toward the weapon below when zooming in, away when out').toSatisfy((y: number) => (z > 1 ? y < place.look.y : y > place.look.y))
    }
  })
  it('leaves the look alone at 1x, and keeps its distance', () => {
    expect(anchored(place.eye, place.look, place.anchor, 1)).toBe(place.look)
    const look = anchored(place.eye, place.look, place.anchor, 4)
    expect(Math.hypot(look.x - place.eye.x, look.y - place.eye.y, look.z - place.eye.z)).toBeCloseTo(
      Math.hypot(place.look.x - place.eye.x, place.look.y - place.eye.y, place.look.z - place.eye.z), 6)
  })
  it('without the zoom held on it the weapon would leave the frame: at 4x, the zoom\'s limit, it is on the edge', () => {
    expect(screen(off, 4)).toBeGreaterThan(0.98)
  })
})

// The endgame (#315): the camera stays behind the weapon to the burst, the
// weapon in frame below what it goes for, and frames the burst from there
// pulled back, where it moved onto the weapon's nose in the last seconds.
describe("the weapon view's endgame", () => {
  it('stays behind the weapon in the last seconds before it arrives', () => {
    const out = (seconds: number) => at(300 * seconds) // aim this many seconds ahead of a round closing at 300 m/s
    let w = watch_on(round('m0', 1), 'hud')
    for (const [k, seconds] of [3.3, 2.7, 1, 0.2].entries()) {
      w = follow(w, [{ ...round('m0', 1.1 + k / 10), aim: out(seconds) }], 1 + k / 10)!
      const place = vantage(w)
      expect(place.eye, `${seconds} s off`).toEqual(at(-BEHIND, RISE, 0))
      expect(place.anchor).toEqual(at(0))
    }
  })
  it('frames the burst from behind where it went, pulled back', () => {
    const near = { ...round('m0', 1), aim: at(600) }
    const w = follow(watch_on(near, 'hud'), [{ ...near, age: 1.1 }], 1)!
    const gone = follow(w, [], 2)!
    expect(gone).toMatchObject({ ended: 2 })
    expect(vantage(gone).eye.x).toBeCloseTo(-BEHIND - BACK, 1)
  })
})

// The weapon view's countdown (#309): the Hornet's own post-launch cue, the
// seconds to active and then to go, from the fire control's forecast.
describe("the weapon view's countdown", () => {
  it('counts to active, then to go, and says nothing once the round should have arrived', () => {
    expect(countdown({ active: 12.2, impact: 40 })).toBe('13 ACT')
    expect(countdown({ active: 0, impact: 33.1 })).toBe('34 TTG') // already inside its seeker's range
    expect(countdown({ active: -1, impact: 20 })).toBe('20 TTG')
    expect(countdown({ active: 0, impact: 0 })).toBe('')
    expect(countdown({ active: 3, impact: -1 })).toBe('3 ACT')
    expect(countdown({ active: -1, impact: -1 })).toBe('') // it never arrives
    expect(countdown(null)).toBe('')
    expect(countdown(undefined)).toBe('')
  })
})

// A round that has flown its whole endurance is spent (#310): its battery or
// life gone, it falls harmless, and the pilot knows it from the clock alone.
describe("a cockpit's view of the ground close by", () => {
  const D = Math.PI / 180
  // how far off the ground is, along the view's middle, at the foot of a view so far down: what must not be cut
  const foot = (height: number, down: number, field: number) => (height / Math.sin((down + field / 2) * D)) * Math.cos((field / 2) * D)
  const start = (height: number, down: number, field = 58, aspect = 1.7) => foreground(height, { along: Math.sin(down * D), up: Math.cos(down * D), right: 0 }, field * D, aspect, 3)
  it('starts short of the ground a low eye looks down on, however far it looks down', () => {
    for (const height of [1.5, 2, 3]) for (const down of [0, 15, 40, 60]) {
      expect(start(height, down), `${height} m up, ${down} down`).toBeLessThan(foot(height, down, 58))
      expect(start(height, down)).toBeGreaterThan(0.5 * height)
    }
    expect(foot(2, 15, 58)).toBeLessThan(3) // which the usual start cuts away
  })
  it('starts where it does for every other view once the eye is high, or looks up', () => {
    for (const down of [0, 15, 40, 60]) expect(start(5, down)).toBe(3)
    expect(start(2, -60)).toBe(3)
  })
  it('sees the ground nearer still with its head on one side, and never starts behind the eye', () => {
    expect(foreground(2, { along: 0.26, up: 0.68, right: 0.68 }, 58 * D, 1.7, 3)).toBeLessThan(start(2, 15))
    for (const height of [0, -5]) expect(start(height, 40)).toBe(0.3)
  })
})

describe('a spent round', () => {
  it('is one that has flown its whole battery or life, by its time of flight', () => {
    expect(spent({ name: 'AIM-120C', age: 99.9 })).toBe(false)
    expect(spent({ name: 'AIM-120C', age: 100 })).toBe(true)
    expect(spent({ name: 'AIM-9M', age: 19.9 })).toBe(false)
    expect(spent({ name: 'AIM-9M', age: 20 })).toBe(true)
    for (const [name, id] of [['PL-15', 'pl15'], ['PL-10', 'pl10'], ['Meteor', 'meteor'], ['MICA IR', 'mica-infrared']]) {
      const { battery } = MISSILES[id] // each by its own
      expect([battery - 0.1, battery].map((age) => spent({ name, age })), name).toEqual([false, true])
    }
    expect(spent({ name: 'GBU-12', age: 500 }), 'a store with no known endurance').toBe(false)
    expect(spent({ age: 500 })).toBe(false)
  })
})
