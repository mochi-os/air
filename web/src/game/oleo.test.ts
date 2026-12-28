// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import points from '../assets/fa18c.json'
import { flatten, oleo, REACH, type Rise, stroke } from './oleo'

// settle runs the correction to convergence and returns where the tyre bottom
// ends up. `bottom` is measured off the posed node, so it carries the offset
// already - the loop reproduces that by re-measuring each step.
const settle = (rest: number, ground: number, steps = 200) => {
  let lift = 0
  for (let i = 0; i < steps; i++) lift = oleo(rest + lift, ground, lift, 1 / 60)
  return { lift, bottom: rest + lift }
}

describe('oleo', () => {
  // The reported defect: a strut compressing drags the rigid drawn wheel under
  // the runway. At the 14 cm the screenshot measured, the correction must lift
  // the tyre back onto the surface, not merely reduce the burial.
  it('lifts a buried wheel onto the surface', () => {
    const { lift, bottom } = settle(-0.14, 0)
    expect(lift).toBeGreaterThan(0)
    expect(bottom).toBeCloseTo(0, 6)
  })

  // The static rest pose measured for #203: the drawn nose floats 2.8 cm and
  // the drawn mains 5.2 cm above the surface, because the drawn gear is
  // shorter than the physics strut. Both must come down onto it.
  it('seats a floating wheel, nose and main alike', () => {
    expect(settle(0.028, 0).bottom).toBeCloseTo(0, 6)
    expect(settle(0.052, 0).bottom).toBeCloseTo(0, 6)
    expect(settle(0.028, 0).lift).toBeLessThan(0)
  })

  // Per-leg is the whole point: one shared scrub cannot seat both, because the
  // physics sinks the mains about 4.6 cm deeper than the nose.
  it('gives each leg its own offset', () => {
    expect(settle(0.028, 0).lift).not.toBeCloseTo(settle(0.052, 0).lift, 3)
  })

  it('follows the surface under the wheel, not a fixed plane', () => {
    expect(settle(18.4, 18.5).bottom).toBeCloseTo(18.5, 6) // a carrier deck
  })

  // Airborne the gear draws as authored - the correction is a ground effect.
  it('retires the correction once the wheel is flying', () => {
    let lift = -0.05
    for (let i = 0; i < 200; i++) lift = oleo(40, 0, lift, 1 / 60)
    expect(lift).toBe(0)
  })

  it('retires the correction where there is no surface', () => {
    let lift = 0.05
    for (let i = 0; i < 200; i++) lift = oleo(1, -1e8, lift, 1 / 60)
    expect(lift).toBe(0)
  })

  // A terrain sample that misreads must not stretch the gear across the map.
  // The bound is deliberately tight: a wheel visibly off its own oleo is a
  // worse artefact than one a centimetre out of place.
  it('cannot displace a wheel further than its reach', () => {
    let lift = 0
    for (let i = 0; i < 500; i++) lift = oleo(-50, 0, lift, 1 / 60)
    expect(lift).toBeLessThanOrEqual(0.25)
  })

  // The nose leg rests at its length in flight, its static stroke beyond its
  // length on the ground, so a loaded nose wheel stands that far plus a little
  // through the surface. Given its stroke to fully in (the points file's full)
  // it comes all the way up; the default alone strands it a stroke short; and
  // a wheel deeper than the stroke stops at it, the oleo fully in.
  it('seats a leg standing out by its static stroke when given its full stroke', () => {
    const { full, static: standing } = points.points.gear.nose
    const below = -(standing + 0.02)
    let lift = 0
    for (let i = 0; i < 600; i++) lift = oleo(below + lift, 0, lift, 1 / 60, full)
    expect(lift).toBeCloseTo(-below, 6)
    let short = 0
    for (let i = 0; i < 600; i++) short = oleo(below + short, 0, short, 1 / 60)
    expect(short).toBeCloseTo(REACH, 6)
    let deep = 0
    for (let i = 0; i < 600; i++) deep = oleo(-(full + 0.07) + deep, 0, deep, 1 / 60, full)
    expect(deep).toBeCloseTo(full, 6)
  })

  // Rotation: the wheel climbs away from the runway. The caller stops seating
  // an unloaded strut, which reaches oleo as "no plane", and the offset must
  // slew out fast enough not to be seen - 5 cm at 3 m/s is under 20 ms.
  it('retires a standing offset in milliseconds once the strut unloads', () => {
    let lift = -0.05
    let ticks = 0
    while (lift !== 0 && ticks < 600) {
      lift = oleo(1, -1e9, lift, 1 / 60)
      ticks++
    }
    expect(lift).toBe(0)
    expect(ticks / 60).toBeLessThan(0.05)
  })

  // An unloaded strut on the ground (low 0): the flight model's strut has let
  // go, but the drawn one still has its stroke to extend. Its wheel rides the
  // surface as the jet climbs, never through it, and hangs at full extension
  // once clear; a wheel over the surface is never drawn down onto it.
  it('lets an unloaded wheel ride the surface up as its strut extends, then hang', () => {
    let lift = 0.33
    let jet = 0 // how far the jet has climbed since the strut let go
    const authored = -0.33 // the wheel's bottom at full extension, at the start
    for (let i = 0; i < 120; i++) {
      jet += 1.2 / 60 // climbing at 1.2 m/s
      lift = oleo(authored + jet + lift, 0, lift, 1 / 60, 0.388, 3, 0)
      expect(authored + jet + lift).toBeGreaterThan(-1e-9) // never through the runway
    }
    expect(lift).toBe(0) // the stroke run out: hanging at its length in flight
    expect(oleo(0.1, 0, 0, 1 / 60, 0.388, 3, 0)).toBe(0) // above the surface: not dragged down to it
    expect(oleo(0.1, 0, 0, 1 / 60, 0.388)).toBeLessThan(0) // what low 0 prevents: a loaded strut's seat
  })

  // Slewed, so a step in the surface under the wheel does not pop the tyre.
  it('slews rather than jumping', () => {
    expect(Math.abs(oleo(-0.4, 0, 0, 1 / 60))).toBeLessThanOrEqual(3 / 60 + 1e-9)
  })

  it('lands exactly on the target instead of hunting', () => {
    let lift = 0
    for (let i = 0; i < 400; i++) lift = oleo(0.03 + lift, 0, lift, 1 / 60)
    expect(oleo(0.03 + lift, 0, lift, 1 / 60)).toBe(lift)
  })
})

// The constants live on the wheel spec in engine.ts and mirror fa18c.go.
const NOSE = { strut: 4.5e5, tyre: 9.0e5, travel: 0.45, limit: 0.008 }
const MAIN = { strut: 9e5, tyre: 1.17e6, travel: 0.5, limit: 0.048 }

describe('flatten', () => {
  // The anchors the tyre stiffnesses were derived from. Static depths are the
  // measured rest pose: nose 0.0318 m, mains 0.0780 m at 15,769 kg.
  it('gives the published main deflection at its measured static load', () => {
    expect(flatten(0.078, MAIN.strut, MAIN.tyre, MAIN.travel)).toBeCloseTo(0.06, 2)
  })

  // The nose carries ~9% of the weight, so it uses only a fraction of its own
  // 4.9 cm rated figure - it must not flatten like a main.
  it('leaves the nose well inside its rated deflection', () => {
    const nose = flatten(0.0318, NOSE.strut, NOSE.tyre, NOSE.travel)
    expect(nose).toBeGreaterThan(0.005)
    expect(nose).toBeLessThan(0.049)
    expect(nose).toBeLessThan(flatten(0.078, MAIN.strut, MAIN.tyre, MAIN.travel))
  })

  // No separate schedule: as the wing takes the weight through the takeoff
  // roll the strut extends, and the tyre rounds out with it.
  it('eases off as the strut unloads through the roll', () => {
    const rolling = [0.0324, 0.025, 0.018, 0.0061].map((d) =>
      flatten(d, NOSE.strut, NOSE.tyre, NOSE.travel),
    )
    for (let i = 1; i < rolling.length; i++) expect(rolling[i]).toBeLessThan(rolling[i - 1])
  })

  it('is flat on the ground with no load, and never negative', () => {
    expect(flatten(0, MAIN.strut, MAIN.tyre, MAIN.travel)).toBe(0)
    expect(flatten(-0.2, MAIN.strut, MAIN.tyre, MAIN.travel)).toBe(0)
  })

  // A touchdown transient runs depth far past static; the physics stops
  // carrying load at Travel*3, and the drawn tyre must stop there too rather
  // than flattening without limit.
  it('stops at the physics bottoming-out clamp', () => {
    const bottomed = flatten(MAIN.travel * 3, MAIN.strut, MAIN.tyre, MAIN.travel)
    expect(flatten(50, MAIN.strut, MAIN.tyre, MAIN.travel)).toBe(bottomed)
  })

  // A tyre is linear only over its working range, and past the cap it cannot
  // flatten further however hard the strut presses. Both wheels sit ON their cap
  // at rest, so without it they would draw their full physical deflection.
  it('stops at the wheel cap however hard the strut presses', () => {
    expect(flatten(0.119, MAIN.strut, MAIN.tyre, MAIN.travel, MAIN.limit)).toBe(MAIN.limit)
    expect(flatten(5, MAIN.strut, MAIN.tyre, MAIN.travel, MAIN.limit)).toBe(MAIN.limit)
    expect(flatten(5, NOSE.strut, NOSE.tyre, NOSE.travel, NOSE.limit)).toBe(NOSE.limit)
  })

  // The caps are a VISUAL calibration set below the physical deflection, so at
  // the jet's real resting loads they are what governs. The depths are the
  // measured equilibrium (main 0.079, nose 0.027) and match the flight model's
  // own Go figures; uncapped they would draw 6.1 cm and 1.3 cm.
  it('governs at the resting loads, sitting below the physical deflection', () => {
    expect(flatten(0.079, MAIN.strut, MAIN.tyre, MAIN.travel)).toBeCloseTo(0.061, 3)
    expect(flatten(0.079, MAIN.strut, MAIN.tyre, MAIN.travel, MAIN.limit)).toBe(MAIN.limit)
    expect(flatten(0.027, NOSE.strut, NOSE.tyre, NOSE.travel)).toBeCloseTo(0.0135, 4)
    expect(flatten(0.027, NOSE.strut, NOSE.tyre, NOSE.travel, NOSE.limit)).toBe(NOSE.limit)
  })

  it('yields nothing without usable constants', () => {
    expect(flatten(0.078, MAIN.strut, 0, MAIN.travel)).toBe(0)
    expect(flatten(NaN, MAIN.strut, MAIN.tyre, MAIN.travel)).toBe(0)
  })
})

// engine.ts cannot be imported (WebGL at module scope), so the wiring is
// asserted against its source.
describe('oleo wiring', () => {
  const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

  it('drives every drawn leg through oleo', () => {
    expect(source).toMatch(/import\s*\{[^}]*\boleo\b[^}]*\}\s*from\s*'\.\/oleo'/)
    expect(source).toMatch(/\boleo\(/)
  })

  // The strut constants are a deliberate second copy of flight/fa18c.go's
  // Gear.{Nose,Left,Right}. If they drift, the drawn tyre flattens against a
  // load the physics is not carrying. Each leg's contact stands under the
  // points file's axle, in the true frame, lowered below the drawn tyre's
  // static bottom by what its strut takes at rest (world aircraft/fa18c
  // points_test.go holds that against the core's rest).
  it('mirrors the physics strut constants on the wheel spec', () => {
    expect(source).toMatch(/\bflatten\(/)
    const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8'))
    const server = ((path: URL) => (existsSync(path) ? readFileSync(path, 'utf8') : null))(new URL('../../../../../world/games/air/aircraft/fa18c/fa18c.go', import.meta.url))
    const names: Record<string, string> = { nose: 'Nose', left: 'Left', right: 'Right' }
    for (const leg of ['nose', 'left', 'right']) {
      const found = new RegExp(`\\b${leg}:\\{ attach:\\[([-\\d.]+),([-\\d.]+),([-\\d.]+)\\]`).exec(source)
      expect(found, `${leg} contact`).not.toBeNull()
      const [x, y, z] = found!.slice(1).map(Number)
      const { axle, radius } = points.points.gear[leg]
      expect(x).toBeCloseTo(axle[0], 4)
      expect(z).toBeCloseTo(axle[2], 4)
      const compression = axle[1] - radius - y // what the strut takes at rest
      expect(compression, `${leg} strut at rest`).toBeGreaterThan(0.03)
      expect(compression, `${leg} strut at rest`).toBeLessThan(0.1)
      if (server) {   // the monorepo: the server's own numbers, where they are beside it
        const go = new RegExp(`Gear\\.${names[leg]} = flight\\.Strut\\{Attach: flight\\.Vec3\\{X: ([-\\d.]+), Y: ([-\\d.]+)(?:, Z: ([-\\d.]+))?\\}`).exec(server)
        expect(go, `fa18c.go Gear.${names[leg]}`).not.toBeNull()
        expect([x, y, z]).toEqual([Number(go![1]), Number(go![2]), Number(go![3] ?? 0)])
      }
    }
    // Both mains, not just whichever the edit anchor happened to match.
    expect(source.match(/limit:0\.048/g)?.length).toBe(2)
    expect(source).toMatch(/limit:0\.008/)
  })

  // `radius` on the contacts is the REAL tyre's size (30x11.5 mains, 22x6.6 nose); the drawn tyre is the model's,
  // whose radius the build measures off its own mesh into the points file. Seating on the real size drove every
  // drawn wheel 8-13 mm into the runway (the old model's measured 4.924 m against a 5.000 m runway).
  it('seats on the drawn tyre\'s radius from the points file, not the real-world tyre size', () => {
    expect(source).toMatch(/legs\.push\(\{ leg, wheel, oleo, radius:point\.radius,/)
    expect(source).toMatch(/oleo\(_exterior_wheel\.y-l\.radius,/)
    expect(source).not.toMatch(/oleo\([^,]*spin[^,]*\.radius,/)
  })

  // getWorldPosition refreshes ANCESTORS only: the wheels' world places are read after the whole group's matrices
  // are brought up to date for the pose just set.
  it('refreshes the jet\'s matrices before reading where its wheels are', () => {
    expect(source).toMatch(/if\(legs\.length\)\{ g\.updateMatrixWorld\(true\);\n\t\tfor\(const l of legs\)\{ l\.wheel\.getWorldPosition\(_exterior_wheel\);/)
  })

  // The wheel is translated relative to its strut, so seating one that is NOT
  // carrying weight onto the surface pulls the tyre visibly off its own oleo.
  // Proximity is not contact: through rotation the wheel sits inches above the
  // runway with the strut unloaded, and the first cut dragged it down there for
  // as long as it stayed within reach. Only a loaded strut presses its tyre
  // into the surface; an unloaded one rides the bare surface with its lift
  // floored at nought, held up by it as its strut extends, never drawn down.
  it('seats only a loaded strut, never a wheel merely near the ground', () => {
    expect(source).toMatch(/const depth=under>-1e8\?under-c\.y:0; l\.depth=depth;\n\t+if\(depth>0&&surface>-1e8\) plane=surface-flatten\(depth,l\.strut,l\.tyre,l\.travel,l\.limit\);\n\t+else if\(surface>-1e8\)\{ plane=surface; low=0; \} \}\n\t+else l\.depth=0;/)
    expect(source).toMatch(/let plane=-1e9, low=-l\.reach;/) // gear moving or no contact: no plane, so it hangs at full extension
  })

  // Each drawn leg seats within its own reach: its stroke from its length in
  // flight to fully in, from the points file, so the nose, which the model
  // rests 16 in out at its length in flight, can come up onto the deck, and
  // no leg is pushed past what its drawn parts allow (a main shock absorber's
  // can sliding off its body). A points file without it falls back to the
  // default bound on a bad terrain sample plus the leg's static stroke.
  it('gives each drawn leg its own reach, its stroke to fully in', () => {
    expect(source).toMatch(/const top=point\.full!==undefined\?point\.full:REACH\/r\+\(point\.static\|\|0\)/)
    expect(source).toMatch(/reach:rises\[rises\.length-1\]\.height\|\|REACH/)
    expect(source).toMatch(/return l\?stroke\(l\.rises,l\.lift\):0/)
    expect(source).toMatch(/oleo\(_exterior_wheel\.y-l\.radius,plane,l\.lift,dt,l\.reach,PACE,low\)/)
  })

  // The fixed squat scrub is what this replaces: one clip fraction for all
  // three legs, blind to load, which is why the mains and the nose could never
  // both be seated. Its return would silently re-introduce the defect.
  it('no longer poses the gear from a fixed squat constant', () => {
    expect(source).not.toMatch(/squat\s*\*\s*\(?\s*st\.squish/)
  })

  // The runtime floor clamp used the single global GEAR (2.46 m) while the
  // spawn used the per-aircraft stance (2.57 m) - 11 cm apart, four times the
  // rest-pose margin, so wherever the clamp governed it pulled the origin
  // below what the drawn model needs.
  it('rests the jet on the per-aircraft stance, not the global GEAR', () => {
    expect(source).not.toMatch(/ownship\.pos\.y\s*=\s*Math\.max\(ownship\.pos\.y\s*,\s*g\s*\+\s*GEAR\)/)
    expect(source).toMatch(/function stance_of\b/)
  })
})

// The wheels roll at the jet's speed over what they roll on (#148): aboard a ship
// under way that is its speed over the deck, read as its travel in the deck's
// frame, so a jet held on the catapult or parked keeps still wheels. deck_spot and
// the spin block are lifted from engine.ts and run against a ship that steams and
// turns, a second at 60 frames.
describe('wheel spin (#148)', () => {
  const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const spotfn = /\nfunction deck_spot\(p\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  const block = /\n\t\{ const rolling=\(st===ownship\)[^\n]*\n[^\n]*\n[^\n]*\n\t\tst\.wheelDist=[^\n]*\n/.exec(source)?.[0] ?? ''
  // roll: how far the wheels turn (metres of tread) with the ship at `way` m/s turning at `turn` rad/s and the jet
  // at `fore(t)` fore-aft, `lat` lateral on its deck; `ashore` rolls it at `way` on a runway far from the ship instead.
  const roll = (o: { way: number; turn?: number; fore?: (t: number) => number; lat?: number; ashore?: boolean; remote?: boolean }): number => {
    if (!spotfn || !block) throw new Error('deck_spot or the wheel spin block not found in engine.ts')
    return new Function('o', `const wrap_axis=(v)=>v, CARRIER={ x:0, z:0 }, hand={ CARRIER }, ship_under=(x,z)=>Math.abs(x-CARRIER.x)<200&&Math.abs(z-CARRIER.z)<200?hand:null;
      let CARRIER_C=1, CARRIER_S=0, yaw=0;
      ${spotfn}
      const jet={ pos:{ x:0, y:21, z:0 }, squish:1, speed:0, gear:0 }, ownship=o.remote?{}:jet, st=jet, dt=1/60;
      const fore=o.fore||(()=>-60), lat=o.lat??10;
      const place=(t)=>{ if(o.ashore){ jet.pos.x=5000+o.way*t; jet.pos.y=5; jet.pos.z=0; return; }
        const f=fore(t); jet.pos.x=CARRIER.x+f*CARRIER_C+lat*CARRIER_S; jet.pos.z=CARRIER.z-f*CARRIER_S+lat*CARRIER_C; };
      place(0);
      for(let i=1;i<=60;i++){ const t=i*dt, x=jet.pos.x, z=jet.pos.z;
        yaw+=(o.turn||0)*dt; CARRIER_C=Math.cos(yaw); CARRIER_S=Math.sin(yaw); CARRIER.x+=o.way*dt*CARRIER_C; CARRIER.z-=o.way*dt*CARRIER_S;
        place(t); jet.speed=Math.hypot(jet.pos.x-x,jet.pos.z-z)/dt;   // its speed over the water, as the core reports it
        ${block} }
      return jet.wheelDist;`)(o) as number
  }

  it('keeps the wheels still on a jet held on the catapult of a ship steaming at 28 kt', () => {
    expect(roll({ way: 14.4 })).toBeLessThan(0.01) // 14.4 m of tread a second before
  })

  it('and on a ship turning under it, the jet well off the centreline', () => {
    expect(roll({ way: 15.4, turn: 0.022, lat: 25 })).toBeLessThan(0.01)
  })

  it('and on another jet parked on the deck', () => {
    expect(roll({ way: 14.4, remote: true })).toBeLessThan(0.01)
  })

  it('rolls them at the jet\'s speed over the deck down the catapult stroke, not with the ship\'s way added', () => {
    expect(roll({ way: 14.4, fore: (t) => -90 + 15 * t * t })).toBeCloseTo(15, 1) // 30 m/s² for a second: 15 m down the deck, less the first frame, which has no spot before it
  })

  it('rolls them at the jet\'s speed over the ground ashore', () => {
    expect(roll({ way: 20, ashore: true })).toBeCloseTo(20, 6)
  })
})

// A main leg's arm hangs near straight down and swings toward level, so its
// wheel rises faster and faster: the F/A-18C's, 74 degrees for each unit.
describe('stroke', () => {
  const height = (drive: number) => 0.5 * (Math.cos(0.25) - Math.cos(0.25 + 1.284 * drive))
  const rises: Rise[] = Array.from({ length: 33 }, (_, i) => {
    const drive = (points.points.gear.left.full * i) / 32
    return { drive, height: height(drive) }
  })

  it('is the drive that stands the wheel at the height asked for', () => {
    for (const drive of [0.1, 0.4, points.points.gear.left.static, 1])
      expect(stroke(rises, height(drive))).toBeCloseTo(drive, 3)
    expect(stroke(rises, -0.1)).toBe(0)
    expect(stroke(rises, 9)).toBeCloseTo(points.points.gear.left.full, 9)
  })

  it('leaves the wheel still on the surface, where one rate hunts about it', () => {
    const ground = height(points.points.gear.left.static)
    const last = (drive: (lift: number) => number) => {
      let lift = 0
      const seen: number[] = []
      for (let i = 0; i < 300; i++) {
        lift = oleo(height(drive(lift)), ground, lift, 1 / 60, height(points.points.gear.left.full))
        if (i >= 240) seen.push(height(drive(lift)) - ground)
      }
      return Math.max(...seen.map(Math.abs))
    }
    expect(last((lift) => stroke(rises, lift))).toBeLessThan(0.001)
    const rate = height(0.1) / 0.1
    expect(last((lift) => Math.max(0, lift) / rate)).toBeGreaterThan(0.02)
  })
})
