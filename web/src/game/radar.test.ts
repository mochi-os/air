// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import {
  Radar,
  NM,
  boresight,
  geometry,
  share,
  burnthrough,
  fixes,
  clutter,
  notched,
  detect_range,
  paint_probability,
  pick,
  WIDTHS,
  BARS,
  REACH,
  ranging,
  Picture,
  SWATHS,
  SEA,
  COLUMNS,
  ROWS,
  visible,
  rising,
  echo,
  MODES,
  GMT,
  TA,
  CREEP,
  GMTT,
  CLEARANCE,
  EXPANDS,
  SAR,
  PATCH,
  type Ground,
  type Hold,
  type Reflector,
  type RadarTarget,
} from './radar'
import data from './airframes.json'
import { airframe, REFLECTOR, STANDARD, type Airframe } from './airframes'

const GIMBAL = airframe().radar.gimbal // ±70°

// curved is a target's height in the jet's frame for an altitude, z metres out
// along it: the engine's frame is level under the jet and the earth falls
// away below it (earth.ts), as the server's tests place theirs.
const curved = (altitude: number, z: number) => altitude - (z * z) / (2 * 6371000)
const always = () => 0 // random() below every probability: every crossing paints
const never = () => 1

// A jet 15 nmi dead ahead of a north-facing ownship (heading 0, north = -z),
// co-altitude, crossing left-to-right (beam aspect).
const own = { x: 0, y: 3000, z: 0, heading: 0 }
const beam = { id: 7, x: 0, y: 3000, z: -15 * NM, vx: 250, vy: 0, vz: 0 }

function swept(radar: Radar, targets: RadarTarget[] = [beam], seconds = 4, random = always) {
  for (let i = 0; i < seconds * 60; i++)
    radar.step(1 / 60, own, targets, random)
}

// breakReason is transient - reset at the top of every step, exactly like
// memory - because the engine reads it immediately after each real step
// (radar_step in engine.ts). swept() runs many steps per call, so checking
// breakReason only after a whole batch can land on a LATER step that already
// cleared it. This steps one frame at a time until the lock actually drops,
// so a test can read the reason at the instant it was set.
function stepUntilBroken(radar: Radar, targets: RadarTarget[], cap = 600) {
  for (let i = 0; i < cap && radar.stt != null; i++)
    radar.step(1 / 60, own, targets, always)
}

describe('geometry', () => {
  it('puts a target east of a north-facing jet at +90° azimuth', () => {
    const g = geometry(own, { x: 5 * NM, y: 3000, z: 0 })
    expect(g.azimuth).toBeCloseTo(Math.PI / 2, 5)
    expect(g.range).toBeCloseTo(5 * NM, 0)
  })
  it('reads elevation off the horizontal', () => {
    const g = geometry(own, { x: 0, y: 3000 + 9260, z: -9260 })
    expect(g.elevation).toBeCloseTo(Math.PI / 4, 3)
  })
})

describe('detection', () => {
  it('sees a beam target further than a nose-on one', () => {
    const nose = { ...beam, vx: 0, vz: 250 } // running straight at us
    expect(detect_range(own, beam)).toBeGreaterThan(
      detect_range(own, nose)
    )
    expect(share(own, nose)).toBeCloseTo(0.8, 2)
  })
  it('paints half its looks at the published range: 44 nm nose-on, 55 nm beam-on', () => {
    // At 20,000 ft, the same height, the sky behind each (the earth's curve
    // puts them below level, well above the horizon's dip).
    const own = { x: 0, y: 6096, z: 0, heading: 0 }
    const nose = { id: 7, x: 0, y: curved(6096, 44 * NM), z: -44 * NM, vx: 0, vy: 0, vz: 272 }
    const side = { id: 8, x: 0, y: curved(6096, 55 * NM), z: -55 * NM, vx: 272, vy: 0, vz: 0 }
    expect(clutter(own, nose)).toBe(0)
    expect(clutter(own, side)).toBe(0)
    expect(paint_probability(44 * NM, detect_range(own, nose))).toBeCloseTo(0.5, 3)
    expect(paint_probability(55 * NM, detect_range(own, side))).toBeCloseTo(0.5, 3)
    const radar = new Radar()
    for (let i = 0; i < 8 * 60; i++)
      radar.step(1 / 60, own, [nose], () => 0.49)
    expect(radar.bricks.some((b) => b.id === 7)).toBe(true) // a look at even odds paints
  })
  it('pays the look-down penalty only for a target seen against the sea, below the horizon', () => {
    const at = (y: number, z: number) => detect_range(own, { ...beam, y: curved(y, z), z })
    const clear = at(3000, -15 * NM)
    expect(at(2999, -15 * NM)).toBeCloseTo(clear, 6) // a metre below at 15 nm: sky behind it
    expect(at(2900, -40 * NM)).toBeCloseTo(at(3000, -40 * NM), 6) // a hundred metres below at 40 nm: the sky still
    expect(at(500, -15 * NM)).toBeCloseTo(clear * 0.65, 0) // far below, against the sea
    expect(at(3000, -60 * NM)).toBeCloseTo(at(3000, -15 * NM) * 1, 6) // level but far: the earth's curve is still above the horizon's dip
    const low = { x: 0, y: 300, z: 0, heading: 0 } // at 1,000 ft the horizon is 62 km off
    expect(clutter(low, { ...beam, y: curved(300, -130000), z: -130000 })).toBeGreaterThan(0.5) // a jet level with us past twice that is under it, for the earth's curve: the sea behind
    expect(clutter(low, { ...beam, y: curved(300, -20000), z: -20000 })).toBe(0) // 20 km out, the sky
    // Descending through the horizon line the penalty comes in smoothly: no
    // step anywhere between a jet level with us and one on the sea.
    let last = at(3000, -15 * NM)
    for (let y = 3000; y >= 0; y -= 10) {
      const now = at(y, -15 * NM)
      expect(now).toBeLessThanOrEqual(last + 1e-6)
      expect(last - now).toBeLessThan(0.05 * clear) // ten metres at a time: never the whole penalty at once
      last = now
    }
  })
  it('paints surely close in, marginally at the edge, never beyond', () => {
    expect(paint_probability(10 * NM, 40 * NM)).toBeCloseTo(0.97, 2)
    expect(paint_probability(39 * NM, 40 * NM)).toBeLessThan(0.25)
    expect(paint_probability(41 * NM, 40 * NM)).toBe(0)
  })
})

describe('search', () => {
  it('RWS paints a brick when the sweep crosses the target', () => {
    const radar = new Radar()
    swept(radar)
    expect(radar.bricks.length).toBeGreaterThan(0)
    expect(radar.bricks[0].id).toBe(7)
    expect(Math.abs(radar.bricks[0].azimuth)).toBeLessThan(0.05)
  })
  it('records where each paint put the target, for the SA page', () => {
    const radar = new Radar()
    swept(radar)
    expect([radar.bricks[0].x, radar.bricks[0].z]).toEqual([beam.x, beam.z])
  })
  it('never paints outside the selected azimuth width', () => {
    const radar = new Radar()
    radar.width = 2 // ±20°
    const flanker = { ...beam, x: -12 * NM, z: -8 * NM } // ~56° left
    swept(radar, [flanker])
    expect(radar.bricks.length).toBe(0)
  })
  it('never paints outside the elevation band', () => {
    const radar = new Radar()
    const high = { ...beam, z: -5 * NM, y: 3000 + 5 * NM } // ~45° up
    swept(radar, [high])
    expect(radar.bricks.length).toBe(0)
  })
  it('slewing the band finds a high target the level scan cannot', () => {
    const high = { ...beam, z: -8 * NM, y: 3000 + 8 * NM * Math.tan(0.35) } // ~20° up at 8 nmi
    const radar = new Radar()
    swept(radar, [high])
    expect(radar.bricks.length).toBe(0) // invisible to the level band
    for (let i = 0; i < 4; i++) radar.slew(1) // +20°
    expect(radar.elevation).toBeCloseTo(0.349, 2)
    swept(radar, [high], radar.frame() + 1) // a frame: the bar holding it is swept once
    expect(radar.bricks.length).toBeGreaterThan(0)
  })
  it('the slew respects the antenna gimbal', () => {
    const radar = new Radar()
    for (let i = 0; i < 40; i++) radar.slew(-1)
    expect(radar.elevation).toBeCloseTo(-1.047, 3)
    for (let i = 0; i < 80; i++) radar.slew(1)
    expect(radar.elevation).toBeCloseTo(1.047, 3)
  })
  it('a failed roll leaves nothing', () => {
    const radar = new Radar()
    swept(radar, [beam], 4, never)
    expect(radar.bricks.length).toBe(0)
  })
  it('one sweep crossing paints exactly one brick', () => {
    // ±20° at 75°/s: up 0→20 in 0.27 s, the down pass crosses the bore at 0.53
    // s, the next up pass at 1.07 s. One crossing, one brick.
    const radar = new Radar()
    radar.width = 2
    radar.bars = 0 // one bar: every sweep looks at the target's elevation
    swept(radar, [beam], 0.9)
    expect(radar.bricks.length).toBe(1)
    swept(radar, [beam], 0.3)
    expect(radar.bricks.length).toBe(2)
  })
  it('a target never shows more than two paints — motion, not a formation', () => {
    const radar = new Radar()
    radar.width = 2 // fast passes: many crossings in the window
    radar.bars = 0
    swept(radar, [beam], 6)
    expect(radar.bricks.filter((b) => b.id === 7).length).toBe(2)
  })
  it('bricks age off the format', () => {
    const radar = new Radar()
    radar.bars = 0
    swept(radar, [beam], 2)
    const painted = radar.bricks.length
    expect(painted).toBeGreaterThan(0)
    swept(radar, [], 13)
    expect(radar.bricks.length).toBe(0)
  })
})

describe('bars', () => {
  // looks counts the detection rolls a scan makes: one per look at a target
  // inside the volume and its detection range.
  function looks(radar: Radar, target: RadarTarget, seconds: number) {
    let n = 0
    swept(radar, [target], seconds, () => {
      n++
      return 0
    })
    return n
  }
  it('sweeps each bar once a frame, so more bars look less often', () => {
    const one = new Radar()
    one.bars = 0
    const four = new Radar()
    expect(BARS[four.bars]).toBe(4) // the default
    expect(four.frame()).toBeCloseTo((4 * 2 * GIMBAL) / 1.31, 6)
    expect(looks(one, beam, 60)).toBe(32) // a crossing every sweep, two a frame
    expect(looks(four, beam, 60)).toBe(8) // one a frame
  })
  it('covers a beam per bar, stacked about the antenna', () => {
    const up = (degrees: number) => ({
      ...beam,
      y: 3000 + 15 * NM * Math.tan((degrees * Math.PI) / 180),
    })
    const one = new Radar()
    one.bars = 0
    const four = new Radar()
    expect(four.coverage()).toBeCloseTo((4 * 3.3 * Math.PI) / 180 / 2, 3)
    expect(looks(one, up(1.5), 20)).toBeGreaterThan(0)
    expect(looks(one, up(2), 20)).toBe(0) // past half a beam
    expect(looks(four, up(6.4), 20)).toBeGreaterThan(0)
    expect(looks(four, up(7), 20)).toBe(0) // past two beams
    expect(looks(four, up(-6.4), 20)).toBeGreaterThan(0)
  })
  it('keeps an RWS brick on the format through the longest frame', () => {
    const radar = new Radar()
    radar.bars = 3 // six bars at ±70°
    swept(radar, [beam], radar.frame() + 1)
    for (let i = 0; i < 40 * 60; i++) {
      radar.step(1 / 60, own, [beam], always)
      expect(radar.bricks.length).toBeGreaterThan(0)
    }
  })
})

describe('TWS', () => {
  it('builds one trackfile per target and refreshes it', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    swept(radar, [beam], 6)
    expect(radar.tracks.length).toBe(1)
    expect(radar.tracks[0].hits).toBeGreaterThan(1)
    expect(radar.tracks[0].vx).toBe(250)
  })
  it('caps the scan width — the volume trade is real', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    radar.width = 0 // asks ±70°
    expect(radar.half()).toBe(WIDTHS[1]) // gets ±45°
  })
  it('drops bars until a frame fits, so every trackfile updates', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    radar.bars = 3 // asks six
    expect(radar.count()).toBe(2) // ±45°: two bars, 2.4 s
    radar.width = 2
    expect(radar.count()).toBe(4) // ±20°: four bars, 2.1 s
    for (const width of [0, 1, 2])
      for (const bars of [0, 1, 2, 3]) {
        radar.width = width
        radar.bars = bars
        expect(radar.frame()).toBeLessThanOrEqual(2.5)
      }
    radar.mode = 'rws'
    radar.width = 0
    expect(radar.count()).toBe(6) // RWS scans what it is asked
  })
  it('centres the scan on the L&S, so a trackfile off the nose keeps updating', () => {
    // 5 nm ahead, crossing right and climbing: 34° off the nose and 11° up
    // after 25 s, past a ±20° four-bar scan on the nose at the antenna's level.
    const flown = (radar: Radar, designate: boolean) => {
      radar.mode = 'tws'
      radar.width = 2
      const at = (t: number) => ({ ...beam, x: 250 * t, y: 3000 + 85 * t, z: -5 * NM, vx: 250, vy: 85, vz: 0 })
      for (let i = 0; i < 25 * 60; i++) {
        radar.step(1 / 60, own, [at(i / 60)], always)
        if (designate && i === 3 * 60) radar.designate(7)
      }
      return radar
    }
    const radar = flown(new Radar(), true)
    expect(radar.ls).toBe(7)
    expect(radar.time - radar.tracks[0].at).toBeLessThan(2.5) // looked at within a frame
    expect(radar.centre.azimuth).toBeCloseTo(Math.atan2(250 * 25, 5 * NM), 1)
    expect(radar.centre.elevation).toBeCloseTo(Math.atan2(85 * 25, Math.hypot(250 * 25, 5 * NM)), 1)
    const free = flown(new Radar(), false) // no L&S: the scan stays on the nose, and the trackfile ages out
    expect(free.tracks.length).toBe(0)
  })
  it('carries the L&S on from its last fix while no paint refreshes it', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    radar.width = 2
    radar.tracks.push({ id: 7, x: 0, y: 3000, z: -5 * NM, vx: 250, vy: 0, vz: 0, at: 0, hits: 1 })
    radar.designate(7)
    swept(radar, [], 4, never) // four seconds without a look: the fix is 1,000 m behind the target now
    expect(radar.centre.azimuth).toBeCloseTo(Math.atan2(1000, 5 * NM), 3)
  })
  it('holds the scan inside the gimbal, and RWS on the nose', () => {
    const wide = { ...beam, x: 15 * NM * Math.sin(1.0), z: -15 * NM * Math.cos(1.0), vx: 0, vz: 250 } // 57° right
    const radar = new Radar()
    radar.mode = 'tws'
    radar.width = 1 // ±45°: the centre can reach 25°
    radar.tracks.push({ ...wide, vy: 0, at: 0, hits: 1 })
    radar.designate(7)
    swept(radar, [wide], 0.1)
    expect(radar.centre.azimuth).toBeCloseTo(GIMBAL - WIDTHS[1], 6)
    radar.mode = 'rws'
    swept(radar, [wide], 0.1)
    expect(radar.centre).toEqual({ azimuth: 0, elevation: 0 })
  })
  it('stales a trackfile that stops painting, and the L&S dies with it', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    swept(radar, [beam], 4)
    radar.designate(7)
    expect(radar.ls).toBe(7)
    swept(radar, [], 9)
    expect(radar.tracks.length).toBe(0)
    expect(radar.ls).toBe(null)
  })
})

// The antenna's elevation (#327), which the attack format's caret shows: the
// bar being scanned, the top one first, stepping down a beam at each turn.
describe('the antenna elevation', () => {
  const D = Math.PI / 180
  it('points at the bar it is scanning, a beam apart about the antenna, top bar first', () => {
    for (const [bars, tilt] of [[2, 0], [1, 10], [3, -20], [0, 30]] as const) {
      const radar = new Radar()
      radar.bars = bars
      radar.elevation = tilt * D
      swept(radar, [], 0.05) // aims the scan
      const count = radar.count(), seen: number[] = []
      for (let k = 0; k < count; k++) {
        seen.push(radar.beam())
        const direction = radar.direction
        while (radar.direction === direction) radar.step(1 / 60, own, [], always) // to the next turn
      }
      const want = Array.from({ length: count }, (_, k) => tilt * D + ((count - 1) / 2 - k) * 3.3 * D)
      seen.forEach((elevation, k) => expect(elevation, `${BARS[bars]} bars at ${tilt}°, bar ${k}`).toBeCloseTo(want[k], 3))
      expect(radar.beam(), 'round again to the top bar').toBeCloseTo(want[0], 3)
    }
  })
  it('takes the top bar when fewer bars are scanned than the bar it was on', () => {
    const radar = new Radar()
    radar.bars = 3
    radar.bar = 4
    radar.bars = 1 // two bars
    expect(radar.beam()).toBeCloseTo(radar.centre.elevation + 1.65 * D, 4)
  })
})

// Latent TWS (#325): RWS builds trackfiles from its paints in the background,
// for the format to show under the cursor, and leaves everything else as RWS:
// the scan, the ladder, and the trackfiles the L&S, the shots and the picture
// read.
describe('latent TWS', () => {
  it('builds a latent trackfile from each RWS paint, freshened by the next, and no trackfile', () => {
    const radar = new Radar()
    radar.bars = 0
    let paints = 0
    swept(radar, [beam], 6, () => (paints++, 0))
    expect(radar.latent.length).toBe(1)
    const file = radar.latent[0]
    expect([file.id, file.x, file.y, file.z, file.vx, file.vy, file.vz]).toEqual([7, beam.x, beam.y, beam.z, 250, 0, 0])
    expect(paints).toBeGreaterThan(1)
    expect(file.hits).toBe(paints) // one per paint
    expect(file.at).toBe(Math.max(...radar.bricks.map((b) => b.at))) // its newest paint
    expect([radar.tracks, radar.ls, radar.stt]).toEqual([[], null, null])
  })
  it('ages a latent trackfile as TWS ages its trackfiles', () => {
    const rws = new Radar()
    rws.bars = 0
    const tws = new Radar()
    tws.mode = 'tws'
    tws.bars = 0
    swept(rws, [beam], 4)
    swept(tws, [beam], 4)
    const latent = rws.latent[0].at, filed = tws.tracks[0].at
    for (let i = 0; i < 10 * 60; i++) {
      rws.step(1 / 60, own, [], always)
      tws.step(1 / 60, own, [], always)
      expect(rws.latent.length).toBe(rws.time - latent < 8 ? 1 : 0)
      expect(tws.tracks.length).toBe(tws.time - filed < 8 ? 1 : 0) // the same eight seconds
    }
    expect(rws.latent).toEqual([])
  })
  it('scans as RWS does: the full width and bars asked, on the nose, however many latent trackfiles it holds', () => {
    const off = { ...beam, id: 8, x: 15 * NM * Math.sin(0.5), z: -15 * NM * Math.cos(0.5), vx: 0, vz: 250 }
    const radar = new Radar()
    radar.bars = 3
    swept(radar, [beam, off], radar.frame() + 1)
    expect(radar.latent.map((t) => t.id).sort()).toEqual([7, 8])
    expect([radar.half(), radar.count(), radar.frame()]).toEqual([GIMBAL, 6, (6 * 2 * GIMBAL) / 1.31])
    expect(radar.centre).toEqual({ azimuth: 0, elevation: 0 })
  })
  it('climbs no ladder on them: an RWS designation locks straight away, and TWS builds none', () => {
    const radar = new Radar()
    radar.bars = 0
    swept(radar, [beam], 6)
    expect(radar.latent.length).toBe(1)
    expect(radar.designate(7)).toBe(true)
    expect([radar.ls, radar.stt]).toEqual([7, 7])
    const tws = new Radar()
    tws.mode = 'tws'
    swept(tws, [beam], 6)
    expect([tws.tracks.length, tws.latent.length]).toEqual([1, 0])
  })
  it('keeps none in the air-to-ground modes', () => {
    const radar = new Radar()
    radar.bars = 0
    swept(radar, [beam], 6)
    radar.surface = true
    swept(radar, [beam], 0.1)
    expect(radar.latent).toEqual([])
  })
})

// Another aircraft's radar and signature: `small` stands at 0.05 m² nose on, 5
// abeam and 20 tail on, and its radar reaches half as far again as the
// standard one, turning 40° off its nose.
describe('an aircraft with its own radar and signature', () => {
  const sheets = (data as unknown as { aircraft: Record<string, Airframe> }).aircraft
  const root = (area: number) => (area / REFLECTOR) ** 0.25
  beforeAll(() => {
    const standard = sheets[STANDARD]
    const signature = { beam: root(5), nose: 1 - (0.05 / 5) ** 0.25, tail: 1 - (20 / 5) ** 0.25, still: 0.4 }
    sheets.small = { ...standard, signature, radar: { ...standard.radar, range: standard.radar.range * 1.5, gimbal: (40 * Math.PI) / 180 } }
  })
  afterAll(() => {
    delete sheets.small
  })
  const nose = (span: number, aircraft?: string, laden = 0): RadarTarget => ({ id: 7, x: 0, y: 3000, z: -span, vx: 0, vy: 0, vz: 250, aircraft, laden })

  it('is seen at the fourth root of what it returns, and what it carries outside adds to that', () => {
    const standard = detect_range(own, nose(20000))
    const seen = (t: RadarTarget) => detect_range(own, t) / standard
    expect(seen(nose(20000, 'fa18c'))).toBe(1)
    expect(seen(nose(20000, 'small'))).toBeCloseTo((0.05 / 3) ** 0.25, 9)
    expect(seen(nose(20000, 'small', 1))).toBeCloseTo((1.05 / 3) ** 0.25, 9)
    expect(share(own, { ...nose(20000, 'small'), vx: 250, vz: 0 })).toBeCloseTo(root(5), 9)
    expect(share(own, { ...nose(20000, 'small'), vz: -250 })).toBeCloseTo(root(20), 9)
    expect(share(own, { ...nose(20000, 'small'), vz: 0 })).toBe(0.4)
  })
  it('sees as far as its own radar reaches', () => {
    expect(detect_range({ ...own, aircraft: 'small' }, nose(20000)) / detect_range(own, nose(20000))).toBeCloseTo(1.5, 9)
  })
  it('hides behind its jammer to the square of the range it is seen at', () => {
    expect(burnthrough(own, nose(20000))).toBe(9000)
    expect(burnthrough(own, nose(20000, 'small'))).toBeCloseTo(9000 * Math.sqrt(0.05 / 3), 6)
    expect(burnthrough({ ...own, aircraft: 'small' }, nose(20000))).toBeCloseTo(9000 * 2.25, 6)
    const jamming = (span: number) => fixes(own, { ...nose(span, 'small'), jamming: true })
    const edge = 9000 * Math.sqrt(0.05 / 3)
    expect([jamming(edge * 0.99), jamming(edge * 1.01)]).toEqual([true, false])
  })
  it('turns its beam no further than its own gimbal, and scans no wider', () => {
    const flown = { ...own, aircraft: 'small' }
    const at = (degrees: number): RadarTarget => ({ ...nose(0), x: 10000 * Math.sin((degrees * Math.PI) / 180), z: -10000 * Math.cos((degrees * Math.PI) / 180) })
    expect([fixes(own, at(45)), fixes(flown, at(45)), fixes(flown, at(35))]).toEqual([true, false, true])
    const radar = new Radar()
    radar.step(1 / 60, flown, [])
    expect(radar.half()).toBeCloseTo((40 * Math.PI) / 180, 9)
    radar.lock(7)
    radar.step(1 / 60, flown, [at(45)])
    expect([radar.stt, radar.breakReason]).toEqual([null, 'gimbal'])
  })
})

// The server's bots fly the same radar (world games/air/hunt.go, extent and
// probability), and the two must agree on where a jet paints: a client that
// saw a bandit past the bot's edge, or short of it, fought a different radar
// from the one the bot was flying. Worked here from the server's own formula,
// in its own terms, so either side's drift fails: where the monorepo has
// hunt.go beside this app its text is held to the same formula too.
describe("the detection edge the server's bots hold", () => {
  const radar_base = 55 * 1852, radar_clutter = 0.35, earth = 6371000, edge = 0.005
  const radar_half = 0.55 + (0.45 * (0.97 - 0.5)) / (0.97 - 0.15)
  type Point = { x: number; y: number; z: number }
  const aspect = (line: number[], velocity: number[]) => {
    const speed = Math.hypot(velocity[0], velocity[1], velocity[2])
    if (speed < 20) return 0.85
    return 1 - (0.2 * Math.abs(velocity[0] * line[0] + velocity[1] * line[1] + velocity[2] * line[2])) / speed
  }
  const sea = (own: Point, target: Point) => {
    const across = Math.hypot(target.x - own.x, target.z - own.z)
    const below = Math.atan2(own.y - target.y, across)
    const horizon = Math.acos(earth / (earth + Math.max(0, own.y)))
    const t = Math.max(0, Math.min(1, (below - horizon + edge) / (2 * edge)))
    return t * t * (3 - 2 * t)
  }
  const extent = (own: Point, target: RadarTarget) => {
    const d = [target.x - own.x, target.y - own.y, target.z - own.z], span = Math.hypot(d[0], d[1], d[2])
    return (radar_base * aspect(d.map((c) => c / span), [target.vx, target.vy, target.vz]) * (1 - radar_clutter * sea(own, target))) / radar_half
  }
  const probability = (span: number, detection: number) => {
    if (span >= detection) return 0
    if (span < 0.55 * detection) return 0.97
    return 0.97 - ((0.97 - 0.15) * (span - 0.55 * detection)) / (0.45 * detection)
  }
  const high = { x: 0, y: 6096, z: 0, heading: 0 }
  const at = (z: number, y: number, v: [number, number, number]): RadarTarget => ({ id: 1, x: 0, y: curved(y, z), z, vx: v[0], vy: v[1], vz: v[2] })
  const cases: [string, RadarTarget][] = [
    ['beam', at(-40 * NM, 6096, [272, 0, 0])],
    ['nose', at(-40 * NM, 6096, [0, 0, 272])],
    ['tail', at(-40 * NM, 6096, [0, 0, -272])],
    ['quartering', at(-40 * NM, 6096, [192, 0, 192])],
    ['still', at(-40 * NM, 6096, [5, 0, 0])],
    ['the horizon behind', at(-20000, 5221, [272, 0, 0])],
    ['the sea behind', at(-15 * NM, 300, [0, 0, 272])],
  ]

  it('is where the server puts it, for every aspect and look', () => {
    const looks = cases.map(([, t]) => sea(high, t))
    expect(looks.some((s) => s > 0.05 && s < 0.95), 'a look against the horizon band').toBe(true)
    expect(looks.some((s) => s === 1) && looks.some((s) => s === 0)).toBe(true)
    for (const [name, target] of cases) {
      const server = extent(high, target), client = detect_range(high, target)
      expect(Math.abs(client - server) / server, name).toBeLessThan(1e-12)
      for (const share of [0.3, 0.55, 0.7, 0.9, 0.999, 1.001, 1.2])
        expect(paint_probability(share * server, client), `${name} at ${share}`).toBeCloseTo(probability(share * server, server), 12)
    }
  })

  it('reaches 54.5 nm nose-on in clear sky, 68 nm beam-on', () => {
    expect(detect_range(high, cases[1][1]) / NM).toBeCloseTo(54.5, 1)
    expect(detect_range(high, cases[0][1]) / NM).toBeCloseTo(68.1, 1)
  })

  const hunt = fileURLToPath(new URL('../../../../../world/games/air/hunt.go', import.meta.url))
  it.skipIf(!existsSync(hunt))("matches the formula the server flies", () => {
    const text = readFileSync(hunt, 'utf8') + readFileSync(fileURLToPath(new URL('../../../../../world/games/air/flight/radar.go', import.meta.url)), 'utf8')
    for (const line of [
      'const Baseline = 55 * 1852.0',
      'radar_clutter = 0.35',
      'const radar_half = 0.55 + 0.45*(0.97-0.5)/(0.97-0.15)',
      'return radar.Range * share * (1 - radar_clutter*sea) / radar_half',
      'var Standard = Signature{Beam: 1, Nose: 0.2, Tail: 0.2, Still: 0.85}',
      'share = s.Beam * (1 - loss*math.Abs(along)/speed)',
      'if span < 0.55*detection {\n\t\treturn 0.97',
      'return 0.97 - (0.97-0.15)*(span-0.55*detection)/(0.45*detection)',
    ])
      expect(text, line).toContain(line)
  })
})

// A HOT target: closing fast, radial velocity far above the clutter notch - the
// geometry where a tracker holds. The crossing `beam` target above has the sky
// behind it, so nothing shares its doppler; flown low, the sea behind it, it
// sits IN the notch, which since #31 puts an STT on it into MEMORY.
const hot = { id: 7, x: 0, y: 3000, z: -15 * NM, vx: 0, vy: 0, vz: 250 }
const low = { ...beam, y: 300 }

describe('STT', () => {
  it('tracks a hot target continuously and paints nothing else', () => {
    const radar = new Radar()
    radar.designate(7) // RWS: straight to STT
    expect(radar.stt).toBe(7)
    const other = { ...hot, id: 9, x: 2 * NM }
    swept(radar, [hot, other], 3)
    expect(radar.tracks.find((t) => t.id === 7)?.hits).toBeGreaterThan(100)
    expect(radar.tracks.find((t) => t.id === 9)).toBeUndefined()
    expect(radar.bricks.length).toBe(0)
  })

  it('a beaming target against the sea coasts in MEMORY, then the lock drops (#31)', () => {
    const radar = new Radar()
    radar.designate(7)
    swept(radar, [low], 2) // in the notch: no fresh data, the track coasts
    expect(radar.stt).toBe(7)
    expect(radar.memory).toBeGreaterThan(1)
    expect(radar.tracks.find((t) => t.id === 7)?.hits ?? 0).toBeLessThan(10)
    expect(radar.breakReason).toBe(null) // still coasting: not broken yet
    stepUntilBroken(radar, [low]) // the memory window (4 s) expires
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe('notch')
  })

  it('a beaming target with the sky behind it stays tracked (#97)', () => {
    const radar = new Radar()
    radar.designate(7)
    swept(radar, [beam], 6) // past the 4 s memory window: a starved lock would have dropped
    expect(radar.stt).toBe(7)
    expect(radar.memory).toBe(0)
    expect(radar.tracks.find((t) => t.id === 7)?.hits).toBeGreaterThan(300)
    const above = { ...beam, y: 3500, z: -500, vx: 30, vz: -50 } // a slow jet close above: #97's lock
    expect(notched(own, above)).toBe(false)
    expect(notched(own, low)).toBe(true)
    expect(notched(own, { ...low, vx: 0, vz: 250 })).toBe(false) // low but flying at us: out of the notch
  })

  it('a jammer outside burnthrough steals the gate; inside, the echo wins (#31)', () => {
    const radar = new Radar()
    radar.designate(7)
    const far = { ...hot, jamming: true } // 15 nmi: well outside 9 km burnthrough
    swept(radar, [far], 2)
    expect(radar.memory).toBeGreaterThan(1)
    stepUntilBroken(radar, [far])
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe('jam')
    radar.designate(7)
    const near = { ...hot, z: -4000, jamming: true } // 4 km: burnt through
    swept(radar, [near], 2)
    expect(radar.stt).toBe(7)
    expect(radar.memory).toBe(0)
  })

  it('range past the tracker\'s hold multiple breaks the lock, labeled range', () => {
    const radar = new Radar()
    radar.designate(7)
    swept(radar, [beam], 1)
    expect(radar.stt).toBe(7)
    const far = { ...beam, z: -90 * NM } // dead ahead still (azimuth 0, no gimbal break), past HOLD * detect_range (~78 nmi at best aspect)
    radar.step(1 / 60, own, [far], always)
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe('range')
  })

  it('a radiating emitter draws a bearing-only strobe (#31)', () => {
    const radar = new Radar()
    radar.step(
      1 / 60,
      own,
      [{ ...beam, x: 5 * NM, jamming: true }],
      always
    )
    expect(radar.strobes.length).toBe(1)
    expect(radar.strobes[0]).toBeGreaterThan(0) // off to the right, bearing only
    radar.step(1 / 60, own, [beam], always)
    expect(radar.strobes.length).toBe(0)
  })
  it('keeps receiving the strobe with the transmitter silent, and none without power or in BIT', () => {
    const radar = new Radar()
    const jammer = { ...beam, x: 5 * NM, jamming: true }
    radar.step(1 / 60, own, [jammer], always)
    const right = radar.strobes[0]
    radar.sil = true
    radar.step(1 / 60, { ...own, heading: Math.PI / 2 }, [jammer], always) // turned east, toward it
    expect(radar.strobes.length).toBe(1)
    expect(radar.strobes[0]).toBeLessThan(right) // it moved toward the nose as the jet turned
    radar.step(1 / 60, own, [beam], always)
    expect(radar.strobes, 'the jammer stopped').toEqual([])
    radar.sil = false
    radar.emcon = true
    radar.step(1 / 60, own, [jammer], always)
    expect(radar.strobes.length).toBe(1)
    radar.emcon = false
    radar.unpowered = true
    radar.step(1 / 60, own, [jammer], always)
    expect(radar.strobes).toEqual([])
    radar.unpowered = false
    radar.testing = true
    radar.step(1 / 60, own, [jammer], always)
    expect(radar.strobes).toEqual([])
  })
  it('breaks past the gimbal and returns to search', () => {
    const radar = new Radar()
    radar.designate(7)
    const behind = { ...beam, x: 0, z: 10 * NM } // dead six
    radar.step(1 / 60, own, [behind], always)
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe('gimbal')
  })
  it('breaks when the target disappears, labeled lost', () => {
    const radar = new Radar()
    radar.designate(7)
    radar.step(1 / 60, own, [], always)
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe('lost')
  })
})

describe('emission', () => {
  // SIL is a deliberate mode change the Radar channel already shows directly
  // (#33 debrief): breakReason stays scoped to breaks a pilot could not
  // otherwise explain, so a SIL break must not also claim this vocabulary.
  it('SIL breaks the lock, stops painting, and reports silent, with no breakReason', () => {
    const radar = new Radar()
    radar.designate(7)
    expect(radar.emitter()).toBe(2)
    radar.sil = true
    radar.step(1 / 60, own, [beam], always)
    expect(radar.stt).toBe(null)
    expect(radar.breakReason).toBe(null)
    expect(radar.emitter()).toBe(0)
    const bricks = radar.bricks.length
    swept(radar, [beam], 2)
    expect(radar.bricks.length).toBe(bricks) // frozen: nothing new
  })
  it('is silent while it is in initiated BIT', () => {
    const radar = new Radar()
    radar.testing = true
    expect(radar.silent()).toBe(true); expect(radar.emitter()).toBe(0)
    radar.testing = false
    expect(radar.silent()).toBe(false)
  })
  it('EMCON silences it whatever SIL says: no lock, no paint, silent on the wire', () => {
    const radar = new Radar()
    radar.designate(7)
    radar.emcon = true
    expect(radar.silent()).toBe(true)
    expect(radar.emitter()).toBe(0)
    radar.step(1 / 60, own, [beam], always)
    expect(radar.stt).toBe(null)
    expect(radar.designate(7)).toBe(false)
    expect(radar.lock(7)).toBe(false)
    const bricks = radar.bricks.length
    swept(radar, [beam], 2)
    expect(radar.bricks.length).toBe(bricks)
    radar.emcon = false
    expect(radar.silent()).toBe(false)
    expect(radar.lock(7)).toBe(true)
  })
  it('a silent radar refuses to designate', () => {
    const radar = new Radar()
    radar.sil = true
    expect(radar.designate(7)).toBe(false)
    expect(radar.stt).toBe(null)
  })
  it('searching reports 1', () => {
    expect(new Radar().emitter()).toBe(1)
  })
})

describe('ladder', () => {
  it('TWS: first designation is the L&S, the second commands STT', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    radar.designate(7)
    expect(radar.ls).toBe(7)
    expect(radar.stt).toBe(null)
    radar.designate(7)
    expect(radar.stt).toBe(7)
  })
  it('undesignate steps down one rung at a time', () => {
    const radar = new Radar()
    radar.mode = 'tws'
    swept(radar, [beam], 4)
    radar.designate(7)
    radar.designate(7)
    radar.undesignate()
    expect(radar.stt).toBe(null)
    expect(radar.ls).toBe(7)
    radar.undesignate()
    expect(radar.ls).toBe(null)
  })
})

describe('pick', () => {
  it('snaps to the nearest candidate inside the capture radius', () => {
    const candidates = [
      { id: 1, azimuth: 0.1, range: 20 * NM },
      { id: 2, azimuth: -0.4, range: 30 * NM },
    ]
    expect(pick(candidates, 0.12, 21 * NM, GIMBAL, 40 * NM)).toBe(1)
  })
  it('captures nothing in empty space', () => {
    const candidates = [{ id: 1, azimuth: 0.9, range: 35 * NM }]
    expect(pick(candidates, -0.9, 5 * NM, GIMBAL, 40 * NM)).toBe(null)
  })
})

// The ACM boresight condition: which missions arm it. A multiplayer joust used
// to be excluded, so nothing acquired the opponent for the pilot and the radar
// searched at 40 nm through a knife fight - the same fight the single-player
// version gets boresight for.
describe('boresight', () => {
  it('arms for a merge joust', () => {
    expect(boresight('joust', 'merge')).toBe(true)
  })

  it('does not arm for a BVR joust, which searches wide by design', () => {
    expect(boresight('joust', 'bvr')).toBe(false)
  })

  it('does not arm for anything that is not a joust', () => {
    for (const task of ['free', 'carrier', 'runway', '']) {
      expect(boresight(task, 'merge'), task).toBe(false)
    }
  })

  it('depends on the mission shape alone, so multiplayer reads the same as single player', () => {
    // The whole defect: the caller ANDed in !MULTIPLAYER, and a joust against a
    // person stopped being a joust as far as the radar was concerned. The rule
    // takes no such argument, so a caller cannot reintroduce it here.
    expect(boresight.length).toBe(2)
    expect(boresight('joust', 'merge')).toBe(boresight('joust', 'merge'))
  })
})

// Air-to-ground ranging (AGR): the slant range along the line the mission
// computer points the radar, to where it first meets the ground or the sea.
describe('air-to-ground ranging', () => {
  const north = { x: 0, y: 0, z: -1 } // the nose, level and heading north
  const down = (degrees: number) => ({ x: 0, y: -Math.sin((degrees * Math.PI) / 180), z: -Math.cos((degrees * Math.PI) / 180) }) // a line ahead, that far below the horizon
  const flat = (_x: number, y: number) => y <= 0 // the sea, or level ground at its height

  it('measures the slant range to the ground along its line, to under a metre', () => {
    expect(ranging(own, north, down(30), flat)).toBeCloseTo(6000, 0) // 3,000 m up, 30° down
    expect(Math.abs(ranging(own, north, down(45), flat)! - 3000 * Math.SQRT2)).toBeLessThan(1)
  })

  it('stops at the first ground the line meets: a ridge short of the point', () => {
    const ridge = (_x: number, y: number, z: number) => y <= 0 || (z < -2000 && z > -2400 && y <= 2500)
    const r = ranging(own, north, down(20), ridge)!
    expect(r).toBeLessThan(3000 / Math.sin((20 * Math.PI) / 180)) // short of where the line meets the plain
    expect(Math.abs(r * Math.cos((20 * Math.PI) / 180) - 2000)).toBeLessThan(1) // on the ridge's near face
  })

  it('ranges in a steep dive: the gimbal is measured off the nose, not the horizon', () => {
    const dive = down(70) // the nose 70° down, and the line along it
    expect(ranging(own, dive, dive, flat)).toBeCloseTo(3000 / Math.sin((70 * Math.PI) / 180), 0)
    expect(ranging(own, north, down(80), flat), 'level, 80° below the nose: past the gimbal').toBeNull()
  })

  it('cannot range behind or into the sky, or past its reach', () => {
    expect(ranging(own, north, { x: 0, y: -0.6, z: 0.8 }, flat), 'behind the jet').toBeNull()
    expect(ranging(own, north, down(-10), flat), 'above the horizon').toBeNull()
    expect(ranging({ ...own, y: 9000 }, north, down(1), flat), 'a grazing line meets the sea past its reach').toBeNull()
    expect(REACH).toBe(20 * NM)
    expect(ranging(own, north, down(30), flat, 5000), 'a shorter reach').toBeNull()
  })

  it('cannot range from under the surface', () => {
    expect(ranging({ ...own, y: -5 }, north, down(30), flat)).toBeNull()
  })
})

// In the air-to-ground modes the set leaves the air: one or the other, as the
// APG-73 is.
describe('the air-to-ground modes', () => {
  it('drop the air picture: no search, no trackfile and no lock, and no ACM condition commanded', () => {
    const radar = new Radar()
    radar.designate(7)
    swept(radar, [beam], 1)
    expect(radar.stt).toBe(7)
    radar.auto = true
    radar.surface = true
    swept(radar, [beam], 2)
    expect([radar.stt, radar.ls, radar.tracks, radar.bricks, radar.auto]).toEqual([null, null, [], [], false])
    expect(radar.emitter(), 'still transmitting, on the ground').toBe(1)
    radar.surface = false
    swept(radar, [beam], 4)
    expect(radar.bricks.length, 'back in A/A it searches again').toBeGreaterThan(0)
  })
})

// The ground picture (#24): MAP and SEA, as the DCS F/A-18C guide gives them.
describe('the ground picture', () => {
  const high = { x: 0, y: 3000, z: 0, heading: 0 }
  const flat = (area: 'land' | 'sea'): Ground => ({ area: () => area, height: () => 0 })
  const land = flat('land')
  const sea = flat('sea')
  // hill: flat land with a hill 4 km to 5.2 km ahead of the jet at the origin, its face rising 1 in 2 to a 500 m
  // top, its back a cliff
  const hill: Ground = { area: () => 'land', height: (_x, z) => (-z < 4000 ? 0 : -z < 5000 ? (-z - 4000) / 2 : -z < 5200 ? 500 : 0) }
  const low = { x: 0, y: 1000, z: 0, heading: 0 }
  const even = () => 0.5 // random() that speckles nothing
  const column = (p: Picture, c: number) => Array.from(p.cells.slice(c * ROWS, (c + 1) * ROWS))
  const painted = (p: Picture) => Array.from({ length: COLUMNS }, (_, c) => c).filter((c) => column(p, c).some((v) => v > 0))
  const building = (z: number, kind: Reflector['kind'] = 'building', x = 0, y = 20): Reflector => ({ id: kind, x, y, z, kind })
  const mover = (id: string, z: number, vz: number, x = 0, vx = 0): Reflector => ({ id, x, y: 2, z, kind: 'jet', vx, vz })
  const hold = (kind: Hold['kind'] = 'sea'): Hold => ({ id: 'ship', kind, x: 0, z: 0, vx: 0, vz: 0, at: 0 })
  const at = (off: number, range: number) => ({ x: range * Math.sin(off), z: -range * Math.cos(off) }) // a point off the nose of a jet at the origin heading 0

  it('sees as far as the four-thirds earth lets it, to a top standing over the sea further', () => {
    expect(visible(high, 0, 0, -220000, sea)).toBe(true)
    expect(visible(high, 0, 0, -232000, sea), 'past the 225.8 km horizon at 3000 m').toBe(false)
    expect(visible(high, 0, 20, -240000, sea), 'a 20 m top, seen 18.4 km further').toBe(true)
    expect(visible(high, 0, 20, -250000, sea)).toBe(false)
  })

  it('sees nothing behind higher ground', () => {
    expect(visible(low, 0, 0, -3000, hill), 'short of the hill').toBe(true)
    expect(visible(low, 0, 0, -8000, hill), 'behind it').toBe(false)
    expect(visible(low, 0, 0, -8000, land)).toBe(true)
    expect(visible(low, 0, 700, -8000, hill), 'a top standing over the line past its crest').toBe(true)
  })

  it('paints MAP in eight levels: the sea low, land brighter as the beam steepens, a runway dark, buildings, masts, jets and ships bright', () => {
    expect([echo('sea', 0.05, 'map'), echo('sea', 0.5, 'map')]).toEqual([1, 2])
    expect([echo('land', 0.05, 'map'), echo('land', 0.2, 'map'), echo('land', 0.5, 'map')]).toEqual([3, 4, 5])
    expect([echo('smooth', 0.5, 'map'), echo('post', 0.1, 'map'), echo('jet', 0.1, 'map'), echo('building', 0.1, 'map'), echo('ship', 0.1, 'map')]).toEqual([0, 6, 6, 7, 7])
  })

  it('sees the ground as it stands: a slope facing the jet bright, the ground and a building behind a hill in its shadow', () => {
    const picture = (ground: Ground) => {
      const p = new Picture()
      p.scale = 10
      p.step(0.1, low, ground, [building(-7000)], even)
      return column(p, 32)
    }
    const c = picture(hill)
    const f = picture(land)
    expect(c.slice(14, 17), 'the hill\'s face, 4.2 to 4.8 km out').toEqual([5, 5, 5])
    expect(f.slice(14, 17), 'flat ground as far out').toEqual([4, 4, 4])
    expect(c.slice(18, 35).every((v) => v === 0), 'its shadow, to 10.3 km').toBe(true)
    expect(f.slice(18, 35).every((v) => v > 0)).toBe(true)
    expect(f[24], 'the building 7 km out').toBe(7)
    expect(c.slice(36), 'clear of the shadow, as if flat').toEqual(f.slice(36))
  })

  it('filters the sea out in SEA, leaving the land faint and a ship to its brick', () => {
    expect([echo('sea', 0.5, 'sea'), echo('smooth', 0.5, 'sea'), echo('land', 0.5, 'sea'), echo('post', 0.5, 'sea'), echo('building', 0.5, 'sea'), echo('ship', 0.5, 'sea')]).toEqual([0, 1, 2, 2, 3, 0])
  })

  it('paints each column the sweep crosses, and only those, from the ground under it out to the range scale', () => {
    const p = new Picture()
    p.scale = 10
    p.step(0.1, high, land, [], even) // 0 to 0.131 rad: the columns centred 0.016, 0.049, 0.082 and 0.115 rad right of the nose
    expect(painted(p)).toEqual([32, 33, 34, 35])
    const c = column(p, 33)
    expect(c.slice(0, 6), 'under the antenna\'s 60° gimbal, below the jet').toEqual([0, 0, 0, 0, 0, 0])
    expect(c.slice(6, 28).every((v) => v === 5), 'steeper than 20°').toBe(true)
    expect(c.slice(28).every((v) => v === 4)).toBe(true)
    expect(p.sweep).toBeCloseTo(0.131, 6)
    p.step(0.1, high, land, [], even)
    expect(painted(p), 'the next step paints on from where the last left off').toEqual([32, 33, 34, 35, 36, 37, 38, 39])
  })

  it('turns at the sector\'s edge, and brings the antenna inside a narrower sector chosen', () => {
    const p = new Picture()
    p.step(1, high, land, [], even)
    expect([p.sweep, p.direction]).toEqual([SWATHS[0], -1])
    p.width = 3
    p.step(0.01, high, land, [], even)
    expect(p.sweep).toBeCloseTo(SWATHS[3] - 0.0131, 6)
  })

  it('paints nothing past the radar horizon', () => {
    const p = new Picture()
    p.scale = 40
    p.step(0.1, { ...high, y: 100 }, land, [], even)
    const c = column(p, 33)
    expect(c[35]).toBeGreaterThan(0) // 41.1 km out, inside the 41.2 km horizon at 100 m
    expect(c.slice(36).every((v) => v === 0)).toBe(true)
  })

  it('speckles MAP\'s returns a level either way, as a real return is, but not SEA\'s', () => {
    const level = (mode: 'map' | 'sea', n: number) => {
      const p = new Picture()
      p.mode = mode
      p.scale = 10
      p.step(0.1, high, land, [], () => n)
      return column(p, 33)[40]
    }
    expect([level('map', 0.1), level('map', 0.5), level('map', 0.95)]).toEqual([3, 4, 5])
    expect([level('sea', 0.1), level('sea', 0.95)]).toEqual([2, 2])
  })

  it('paints buildings and masts over the ground in the column swept, inside the range scale', () => {
    const p = new Picture()
    p.scale = 10
    p.step(0.1, high, sea, [building(-5000), building(-30000, 'post'), building(-6000, 'post', 3000), building(-500, 'post')], even)
    expect(p.cells[32 * ROWS + 17], 'the building dead ahead, 5 km out').toBe(7)
    expect(p.cells[32 * ROWS + 16]).toBe(2)
    expect(Array.from(p.cells).filter((v) => v === 6), 'the mast past the scale, the one in a column not yet swept, and the one under the antenna\'s gimbal').toEqual([])
  })

  it('shows a ship as a brick in SEA, one to a ship, and lets it age away', () => {
    const p = new Picture()
    p.mode = 'sea'
    p.scale = 10
    const ship = building(-5000, 'ship')
    p.step(0.1, high, sea, [ship], even)
    expect(p.bricks).toHaveLength(1)
    expect(p.bricks[0]).toMatchObject({ id: 'ship', x: 0, z: -5000 })
    expect(p.bricks[0].range).toBeCloseTo(5000, 6)
    expect(Array.from(p.cells).every((v) => v === 0), 'the sea filtered, and the ship a brick, not a return').toBe(true)
    for (let t = 0; t < 2; t += 0.1) p.step(0.1, high, sea, [ship], even)
    expect(p.bricks, 'painted again on the next pass, still one').toHaveLength(1)
    for (let t = 0; t < 12.1; t += 0.1) p.step(0.1, high, sea, [], even)
    expect(p.bricks).toEqual([])
  })

  // A ship's jammer (claude/plans/air-defences.md): she is seen past it only inside
  // the range her echo beats it at, and gives away her bearing.
  it('shows noise along the bearing of a ship that jams it, and no ship, until near enough to see past it', () => {
    const picture = (z: number, hides: number | undefined, mode: 'sea' | 'map' | 'gmt' | 'ta' = 'sea', aircraft?: string) => {
      const p = new Picture()
      p.mode = mode
      p.scale = 20
      p.step(0.1, { ...high, aircraft }, sea, [{ ...building(z, 'ship'), hides, vz: 15 }], even)
      return p
    }
    const hidden = picture(-20000, 12000)
    expect(hidden.bricks).toEqual([])
    expect(painted(hidden), 'her column, and the one the beam reaches too').toContain(32)
    expect(painted(hidden).every((c) => c <= 33)).toBe(true)
    expect(column(hidden, 32).every((v) => v === 4), 'from the jet out to the scale: her range does not show').toBe(true)
    expect(picture(-11000, 12000).bricks, 'inside it').toHaveLength(1)
    expect(painted(picture(-11000, 12000))).toEqual([])
    for (const hides of [undefined, 0]) expect(picture(-20000, hides).bricks, 'not jamming').toHaveLength(1)
    expect(column(picture(-20000, 12000, 'map'), 32)).not.toContain(7)
    expect(picture(-20000, 12000, 'gmt').bricks).toEqual([])
    expect(column(picture(-20000, 12000, 'ta'), 32).every((v) => v === 0), 'no noise over the terrain').toBe(true)
    const under = new Picture()
    under.mode = 'sea'
    under.scale = 40
    under.step(0.1, { ...high, y: 100 }, sea, [{ ...building(-65000, 'ship'), hides: 12000 }], even)
    expect(painted(under), 'under the horizon').toEqual([])
  })

  it('loses the ship it tracks once she jams, and hides her in an expanded picture', () => {
    const ship = building(-20000, 'ship')
    const p = new Picture()
    p.mode = 'sea'
    p.scale = 20
    p.step(0.1, high, sea, [ship], even)
    expect(p.lock('ship')).toBe(true)
    p.step(0.1, high, sea, [{ ...ship, hides: 25000 }], even)
    expect(p.track, 'near enough to see past it').not.toBeNull()
    p.step(0.1, high, sea, [{ ...ship, hides: 12000 }], even)
    expect(p.track).toBeNull()
    const expanded = (hides: number) => {
      const e = new Picture()
      e.expand(1)
      e.place(0, -20000)
      e.step(60, high, sea, [{ ...ship, hides }], even)
      return Array.from(e.cells)
    }
    expect(expanded(0)).toContain(7)
    expect(expanded(12000)).not.toContain(7)
    expect(expanded(12000)).toContain(4)
  })

  it('tracks the ship a SEA brick shows, follows her, and loses her past the gimbal, SEA\'s longest scale or the horizon', () => {
    const tracked = (moved: Reflector, own = high) => {
      const p = new Picture()
      p.mode = 'sea'
      p.scale = 10
      p.step(0.1, high, sea, [building(-5000, 'ship')], even)
      expect(p.lock('ship')).toBe(true)
      p.step(0.1, own, sea, [moved], even)
      return p.track
    }
    expect(tracked(building(-5200, 'ship', 300))).toMatchObject({ id: 'ship', kind: 'sea', x: 300, z: -5200 })
    expect(tracked(building(-100, 'ship', 5000)), '89° off the nose').toBeNull()
    expect(tracked(building(-81 * NM, 'ship')), 'past 80 nm').toBeNull()
    expect(tracked(building(-65000, 'ship'), { ...high, y: 100 }), 'under the horizon').toBeNull()
    const p = new Picture()
    expect(p.lock('ship'), 'nothing to lock with no brick').toBe(false)
    expect(p.track).toBeNull()
  })

  it('steps its mode MAP, GMT, SEA, TA and round, each inside its own scales, out of any EXP, interleave or track, and forgets the picture when any changes', () => {
    const p = new Picture()
    const dirty = () => {
      p.cells[5] = 3
      p.bricks = [{ id: 1, azimuth: 0, range: 1, at: 0, x: 0, z: 0 }]
    }
    const clean = () => p.cells[5] === 0 && p.bricks.length === 0
    expect(MODES).toEqual(['map', 'gmt', 'sea', 'ta'])
    p.scale = 160
    p.track = hold('ftt')
    p.expand(1, { x: 0, z: -9000 })
    dirty()
    p.cycle()
    expect([p.mode, p.scale, p.track, p.expanded, p.patch, clean()]).toEqual(['gmt', GMT, null, 0, null, true])
    expect(p.scales(), 'GMT to 40 nm').toEqual([5, 10, 20, 40])
    expect(p.interleave()).toBe(true)
    expect(p.scales(), 'GMT/MAP as well').toEqual([5, 10, 20, 40])
    p.cycle()
    expect([p.mode, p.interleaved, p.scale]).toEqual(['sea', false, 40])
    p.zoom(1)
    expect(p.scales()).toEqual([5, 10, 20, 40, 80])
    dirty()
    p.zoom(1)
    expect([p.scale, clean()], 'at the top of SEA\'s scales already: unchanged').toEqual([SEA, false])
    p.interleave()
    p.zoom(1)
    expect([p.scale, clean()], 'SEA/MAP maps to 160 nm').toEqual([160, true])
    p.interleave()
    expect(p.scale, 'and SEA alone brings it back').toBe(SEA)
    p.zoom(-1)
    expect([p.scale, clean()]).toEqual([40, true])
    p.cycle()
    expect([p.mode, p.scale, p.scales()]).toEqual(['ta', 10, TA])
    p.zoom(-1)
    expect(p.scale).toBe(5)
    p.cycle()
    expect([p.mode, p.scale]).toEqual(['map', 5])
    const widths = [p.width]
    for (let i = 0; i < 4; i++) {
      dirty()
      p.spread()
      widths.push(p.width)
      expect(clean()).toBe(true)
    }
    expect(widths).toEqual([0, 1, 2, 3, 0])
    expect(SWATHS.map((w) => Math.round((2 * w * 180) / Math.PI))).toEqual([120, 90, 45, 20])
  })

  it('tracks nothing on the ground once the set is silent or back in the air', () => {
    const radar = new Radar()
    radar.surface = true
    radar.picture.track = hold()
    radar.step(0.1, own, [])
    expect(radar.picture.track, 'mapping, it keeps her').not.toBeNull()
    radar.sil = true
    radar.step(0.1, own, [])
    expect(radar.picture.track).toBeNull()
    radar.sil = false
    radar.picture.track = hold('gmtt')
    radar.surface = false
    radar.step(0.1, own, [])
    expect(radar.picture.track).toBeNull()
  })

  it('shows in GMT only what moves toward or away from it at CREEP or more, a brick carrying its motion, over no ground', () => {
    const p = new Picture()
    p.mode = 'gmt'
    p.scale = 10
    p.step(0.1, high, land, [mover('closing', -5000, CREEP), mover('creeping', -6000, CREEP - 0.1), mover('crossing', -7000, 0, 0, 30), mover('parked', -8000, 0), building(-9000)], even)
    expect(p.bricks.map((b) => b.id)).toEqual(['closing'])
    expect(p.bricks[0]).toMatchObject({ x: 0, z: -5000, vx: 0, vz: CREEP })
    expect(Array.from(p.cells).every((v) => v === 0), 'GMT alone paints no ground, nor what stands still').toBe(true)
    const q = new Picture()
    q.scale = 10
    q.step(0.1, high, land, [mover('closing', -5000, CREEP)], even)
    expect([q.bricks, q.cells[32 * ROWS + 17]], 'MAP paints a mover as a jet, not a brick').toEqual([[], 6])
  })

  it('interleaves MAP\'s ground under GMT\'s or SEA\'s bricks, a ship past 80 nm painted, not a brick', () => {
    const p = new Picture()
    expect(p.interleave(), 'not in MAP').toBe(false)
    p.mode = 'gmt'
    p.scale = 10
    expect(p.interleave()).toBe(true)
    p.step(0.1, high, land, [mover('closing', -5000, 5)], even)
    expect(p.bricks.map((b) => b.id)).toEqual(['closing'])
    expect(column(p, 33).slice(6, 28).every((v) => v === 5), 'the ground').toBe(true)
    expect(p.cells[32 * ROWS + 17], 'the mover its brick, not over the ground').toBe(5)
    const q = new Picture()
    q.mode = 'sea'
    q.interleave()
    q.scale = 160
    q.step(0.1, high, sea, [{ ...building(-20000, 'ship'), id: 'near' }, { ...building(-100 * NM, 'ship'), id: 'far' }], even)
    expect(q.bricks.map((b) => b.id)).toEqual(['near'])
    expect(q.cells[32 * ROWS + 40], 'the ship 100 nm out').toBe(7)
    q.mode = 'ta'
    expect(q.interleave(), 'not in TA').toBe(false)
  })

  it('paints in TA the terrain rising through the clearance plane under the jet, brightest as high as the jet', () => {
    expect([rising(0, 1000), rising(1000 - CLEARANCE - 1, 1000), rising(1000 - CLEARANCE, 1000), rising(999, 1000), rising(1000, 1000), rising(1200, 1000)]).toEqual([0, 0, 4, 4, 7, 7])
    const picture = (y: number) => {
      const p = new Picture()
      p.mode = 'ta'
      p.scale = 10
      p.step(0.1, { ...low, y }, hill, [building(-3000, 'post', 0, 800)], even)
      return column(p, 32)
    }
    const high700 = picture(700)
    expect(high700.slice(14, 18), 'the face under 395 m dark, its 500 m top through the plane').toEqual([0, 0, 0, 4])
    expect(high700[10], 'the 800 m mast over the jet').toBe(7)
    expect(high700.filter((_, i) => i !== 10 && i !== 17), 'the flat ground, and the ground behind the hill').toEqual(Array(62).fill(0))
    const high450 = picture(450)
    expect(high450.slice(14, 18), 'from 450 m: the face from 145 m up through the plane, its top over the jet').toEqual([0, 4, 4, 7])
  })

  it('tracks a GMT brick\'s mover (GMTT), following it, and loses it past 10 nm, slower than CREEP along the line, or behind higher ground', () => {
    const tracked = (moved: Reflector, ground: Ground = land) => {
      const p = new Picture()
      p.mode = 'gmt'
      p.scale = 10
      p.step(0.1, low, land, [mover('m', -3000, -5)], even)
      expect(p.lock('m')).toBe(true)
      expect(p.track).toMatchObject({ id: 'm', kind: 'gmtt', x: 0, z: -3000, vx: 0, vz: -5 })
      p.step(0.1, low, ground, [moved], even)
      return p.track
    }
    expect(tracked(mover('m', -3200, -5, 100, 1))).toMatchObject({ id: 'm', kind: 'gmtt', x: 100, z: -3200, vx: 1, vz: -5 })
    expect(GMTT).toBe(10 * NM)
    expect(tracked(mover('m', -9.5 * NM, -5))).not.toBeNull()
    expect(tracked(mover('m', -10.5 * NM, -5)), 'past 10 nm').toBeNull()
    expect(tracked(mover('m', -3200, -2)), 'slower than CREEP').toBeNull()
    expect(tracked(mover('m', -3200, 0, 0, 30)), 'crossing').toBeNull()
    expect(tracked(mover('m', -7000, -5))).not.toBeNull()
    expect(tracked(mover('m', -7000, -5), hill), 'behind the hill').toBeNull()
    expect(tracked(mover('n', -3200, -5)), 'gone').toBeNull()
    const p = new Picture()
    p.mode = 'gmt'
    expect(p.lock('m'), 'nothing to lock with no brick').toBe(false)
  })

  it('tracks a point on the ground in MAP or SEA (FTT), and loses it past the gimbal or behind higher ground', () => {
    const tracked = (x: number, z: number, ground: Ground, own = low) => {
      const p = new Picture()
      expect(p.fix(x, z)).toBe(true)
      expect(p.track).toMatchObject({ id: null, kind: 'ftt', x, z, vx: 0, vz: 0 })
      p.step(0.1, own, ground, [], even)
      return p.track
    }
    expect(tracked(0, -4000, hill)).toMatchObject({ kind: 'ftt', x: 0, z: -4000 })
    expect(tracked(0, -8000, land)).not.toBeNull()
    expect(tracked(0, -8000, hill), 'behind the hill').toBeNull()
    expect(tracked(0, -4000, land, { ...low, heading: 1.3 }), '74° off the nose').toBeNull()
    const p = new Picture()
    p.mode = 'sea'
    expect(p.fix(0, -4000)).toBe(true)
    for (const mode of ['gmt', 'ta'] as const) {
      p.mode = mode
      p.track = null
      expect(p.fix(0, -4000), mode).toBe(false)
      expect(p.track).toBeNull()
    }
  })

  describe('EXP', () => {
    const half = (n: number) => (2 * EXPANDS[n].half) / COLUMNS // a column's width
    const forms = (p: Picture, time: number, own = high, ground: Ground = land, reflectors: Reflector[] = []) => {
      p.step(time - 0.01, own, ground, reflectors, even)
      const early = p.formed
      p.step(0.02, own, ground, reflectors, even)
      return !early && p.formed
    }

    it('selects EXP1, EXP2 or EXP3 from MAP: on a target, or waiting to be placed while MAP sweeps on; the one selected again goes back to MAP, and from EXP3 either other starts EXP1 on its patch', () => {
      const p = new Picture()
      p.mode = 'gmt'
      expect(p.expand(1), 'not in GMT').toBe(false)
      p.mode = 'map'
      expect(p.expand(4)).toBe(false)
      expect(p.expand(2)).toBe(true)
      expect([p.expanded, p.patch]).toEqual([2, null])
      p.step(0.1, high, land, [], even)
      expect([painted(p).length > 0, p.window], 'MAP sweeps on under it').toEqual([true, null])
      expect(p.expand(2)).toBe(true)
      expect(p.expanded).toBe(0)
      const target = at(Math.PI / 4, 10 * NM)
      p.expand(3, target)
      expect([p.expanded, p.patch]).toEqual([3, target])
      p.expand(2)
      expect([p.expanded, p.patch]).toEqual([1, target])
      expect(p.place(1, 2)).toBe(true)
      expect(p.patch).toEqual({ x: 1, z: 2 })
      p.expand(1)
      expect(p.place(1, 2), 'nothing to place in MAP').toBe(false)
    })

    it('draws a frame a column at a time over the patch as the frame began, in 3 s at the gimbal\'s edge, longer in proportion nearer the nose up to 8 s, and a third of that FAST', () => {
      const time = (off: number, fast = false) => {
        const p = new Picture()
        p.expand(1, at(off, 10 * NM))
        p.fast = fast
        return p
      }
      expect(forms(time(GIMBAL - 0.01), 3 * GIMBAL / (GIMBAL - 0.01))).toBe(true)
      expect(forms(time(Math.PI / 4), (3 * GIMBAL) / (Math.PI / 4))).toBe(true)
      expect(forms(time(Math.PI / 4, true), GIMBAL / (Math.PI / 4))).toBe(true)
      expect(forms(time(0.3), 8)).toBe(true)
      expect(forms(time(0.3, true), 8 / 3)).toBe(true)
      const p = time(Math.PI / 4)
      const frame = (3 * GIMBAL) / (Math.PI / 4)
      p.step(frame / 2, high, land, [], even)
      expect(painted(p), 'half the frame, half the columns').toEqual(Array.from({ length: 32 }, (_, c) => c))
      const range = 10 * NM
      const h = EXPANDS[1].half
      expect(p.window).toMatchObject({ x: 0, z: 0, half: h })
      expect(p.window!.bearing).toBeCloseTo(Math.PI / 4, 9)
      expect([p.window!.near, p.window!.far].map((v) => Math.round(v))).toEqual([Math.round(range * (1 - Math.tan(h))), Math.round(range * (1 + Math.tan(h)))])
      p.step(frame, { ...high, x: 1000 }, land, [], even) // its time now the jet's angle to the patch from there
      expect([p.formed, p.window!.x], 'drawn from where the frame began').toEqual([true, 0])
      p.step(1, { ...high, x: 1000 }, land, [], even)
      expect(p.window!.x, 'the frame shown, until the next is done').toBe(0)
      p.step(frame, { ...high, x: 1000 }, land, [], even)
      expect(p.window!.x, 'the next frame from where it began').toBe(1000)
    })

    it('steps EXP3 down to EXP2 inside 5.7 nm and either to EXP1 inside 3 nm, and maps nothing past 40 nm, EXP3\'s 30 nm or the gimbal', () => {
      const level = (n: number, range: number, off = Math.PI / 4) => {
        const p = new Picture()
        p.expand(n, at(off, range))
        p.step(0.1, high, land, [], even)
        return [p.expanded, p.window !== null]
      }
      expect([SAR, PATCH]).toEqual([5.7 * NM, 3 * NM])
      expect(level(3, 6 * NM)).toEqual([3, true])
      expect(level(3, 5 * NM)).toEqual([2, true])
      expect(level(3, 2.5 * NM)).toEqual([1, true])
      expect(level(2, 5 * NM)).toEqual([2, true])
      expect(level(2, 2.5 * NM)).toEqual([1, true])
      expect(level(1, 2.5 * NM)).toEqual([1, true])
      expect(level(3, 29 * NM)).toEqual([3, true])
      expect(level(3, 31 * NM)).toEqual([3, false])
      expect(level(2, 39 * NM)).toEqual([2, true])
      expect(level(1, 41 * NM)).toEqual([1, false])
      expect(level(1, 10 * NM, 1.3), '74° off the nose').toEqual([1, false])
    })

    it('smears a frame across its Doppler cell near the nose, where the spread sharpens little, and not well off it', () => {
      const columns = (off: number, level = 2) => {
        const p = new Picture()
        p.expand(level, at(off, 10 * NM))
        p.step(8.1, high, sea, [{ id: 'post', ...at(off + half(level) / 4, 10 * NM), y: 20, kind: 'post' }], even)
        return Array.from({ length: COLUMNS }, (_, c) => c).filter((c) => column(p, c).includes(6))
      }
      const run = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => from + i)
      expect(columns(Math.PI / 4)).toEqual([32])
      expect(columns(0.04), '2.3° off the nose: the cell 1.1° to 2.6° across 8 columns').toEqual(run(26, 33))
      expect(columns(0.01), 'against the nose: 0° to 1.1°, the columns right of it').toEqual(run(29, 33))
      expect(columns(0.05, 1), 'EXP1 3° off the nose: a cell wider than the beam, the beam\'s own 3.3° across 0.7° columns').toEqual(run(30, 33))
    })

    it('paints a building\'s footprint cell by cell in EXP3, whose cells are finer than it', () => {
      const target = at(Math.PI / 4, 10 * NM)
      const middle = at(Math.PI / 4 + half(3) / 4, 10 * NM) // inside a column, not on its edge
      const square = (side: number) => [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [middle.x + (a * side) / 2, middle.z + (b * side) / 2])
      const bright = (outline?: number[][]) => {
        const p = new Picture()
        p.expand(3, target)
        p.step(8.1, high, sea, [{ id: 'b', ...middle, y: 20, kind: 'building', ...(outline ? { outline } : {}) }], even)
        return Array.from(p.cells).filter((v) => v === 7).length
      }
      expect(bright(), 'a point').toBe(1)
      const cells = bright(square(120))
      expect(cells, 'a 120 m square in 29 m cells').toBeGreaterThanOrEqual(12)
      expect(cells).toBeLessThanOrEqual(25)
    })

    it('draws each frame after the first aside and shows it whole once done, and an EXP selected over its picture waits there, holding it', () => {
      const target = at(Math.PI / 4, 10 * NM)
      const frame = (3 * GIMBAL) / (Math.PI / 4)
      const p = new Picture()
      p.expand(2, target)
      expect(forms(p, frame, high, sea)).toBe(true)
      const first = Array.from(p.cells)
      const post: Reflector = { id: 'post', ...target, y: 20, kind: 'post' }
      p.step(frame * 0.75, high, sea, [post], even)
      expect(Array.from(p.cells), 'three quarters of the next drawn, unseen').toEqual(first)
      p.step(frame * 0.25 + 0.01, high, sea, [post], even)
      expect(Array.from(p.cells)).toContain(6)
      const held = Array.from(p.cells)
      p.expand(1)
      expect([p.expanded, p.patch, p.window !== null]).toEqual([1, null, true])
      p.step(1, high, land, [], even)
      expect(Array.from(p.cells), 'neither swept over nor cleared').toEqual(held)
      p.place(target.x, target.z)
      expect([p.patch, p.window, painted(p)]).toEqual([target, null, []])
    })
  })
})
