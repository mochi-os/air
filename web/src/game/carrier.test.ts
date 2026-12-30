// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import ford from '../assets/ford.json'
import { kit } from './kit'
import { repack, split, strip, textures } from './model'
import { type Contract, foul, layout } from './ship'

// The carrier's deck layout lives in one file beside its model, which its build
// writes (tools/ford/build.py) and engine.ts reads through ship.ts: the
// catapults the jet flies, the wires it catches, the lens and lights it sees and
// the deck the model paints are one set of numbers. engine.ts cannot be imported
// (WebGL at module scope), so its pieces are read as text.
const source = readFileSync(
  fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
const ship = layout(ford as unknown as Contract)

// a function of engine.ts by name, to run with stand-ins
function lift(name: string): string {
  const start = source.search(new RegExp(`function\\*? ${name}\\(`))
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  let depth = 0
  for (let i = source.indexOf('{', start); i < source.length; i++) {
    if (source[i] === '{') depth++
    else if (source[i] === '}' && --depth === 0)
      return source.slice(start, i + 1) + '\n'
  }
  throw new Error(`${name} never closes`)
}

// what the flight core and the world server read of her: the shape written from
// her ship file by claude/scripts/air/ships.py
const shaped = fileURLToPath(
  new URL('../../../../../world/games/air/ships/ford.json', import.meta.url)
)
const served = existsSync(shaped) // the world's own repository is not beside the app's everywhere
const shape = (served ? JSON.parse(readFileSync(shaped, 'utf8')) : {}) as {
  deck: { height: number; outline: [number, number][] }
  catapults: { x: number; z: number; heading: number; stroke: number; speed: number }[]
  landing: { wires: { ends: [number, number, number][] }[] }
  island: unknown
  vehicles: unknown[]
}

describe("the carrier's ship file", () => {
  it('is what the engine flies and draws, with no copy of its numbers in the engine', () => {
    expect(source).toMatch(/\nlet SHIP=ship_kit\("ford"\);/)
    expect(kit('ford')).toMatchObject(ship)
    expect(source).not.toMatch(/from '\.\.\/assets\/(ford|fujian|wales|burke|type45|type055)/)
    const numbers = [
      ...ford.catapults.flatMap((c) => [
        c.x,
        c.z,
        c.heading,
        c.deflector.x,
        c.deflector.z,
      ]),
      ...ford.landing.line.flat(),
      ...ford.landing.wires.flatMap((w) => [
        w.x,
        ...w.ends.flatMap((e) => [e[0], e[2]]),
      ]),
      ford.lens.position[0],
      ford.lens.position[2],
    ]
      .map(String)
      .filter(
        (n) =>
          n.includes('.') && n.replace(/\D/g, '').replace(/^0+/, '').length >= 4
      ) // long enough not to turn up by chance
    expect(numbers.length).toBeGreaterThan(15)
    for (const n of numbers)
      expect(source, n).not.toMatch(
        new RegExp(`(?<![\\d.])${n.replace('.', '\\.')}(?![\\d])`)
      )
  })

  it.runIf(served)('gives the flight core each catapult as it stands in the file', () => {
    expect(shape.catapults).toHaveLength(ford.catapults.length)
    ford.catapults.forEach((want, i) => {
      const { x, z, heading, stroke, speed } = want
      expect(shape.catapults[i]).toMatchObject({ x, z, heading, stroke, speed })
    })
    expect(shape.deck).toEqual({ height: ship.deck, outline: ship.outline })
  })

  // inside: whether a point lies within a plan polygon (even-odd, as the
  // flight core's Aboard reads its deck)
  const inside = ([x, z]: number[], outline: number[][]) => {
    let odd = false
    for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
      const [xi, zi] = outline[i]
      const [xj, zj] = outline[j]
      if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi)
        odd = !odd
    }
    return odd
  }

  it.runIf(served)("gives the flight core every elevator's platform as deck, the deck's outline otherwise as the file has it", () => {
    const deck = shape.deck.outline
    expect(ford.elevators).toHaveLength(3)
    for (const e of ford.elevators) {
      const [mx, mz] = [0, 1].map(
        (k) => e.outline.reduce((sum, q) => sum + q[k], 0) / e.outline.length
      )
      expect(inside([mx, mz], ford.deck.outline), `elevator ${e.number}`).toBe(
        false
      )
      // its middle, and each corner drawn 0.1 m in towards it
      for (const [x, z] of [[mx, mz], ...e.outline]) {
        const d = Math.hypot(mx - x, mz - z) || 1
        const q = [x + ((mx - x) * 0.1) / d, z + ((mz - z) * 0.1) / d]
        expect(inside(q, deck), `elevator ${e.number} at ${q}`).toBe(true)
      }
    }
    // every corner a corner of the deck or of a platform, and the deck's
    // kept in their order
    const corners = [...ford.deck.outline, ...ford.elevators.flatMap((e) => e.outline)]
    for (const p of deck)
      expect(corners.some((q) => q[0] === p[0] && q[1] === p[1]), `${p}`).toBe(true)
    const kept = ford.deck.outline.filter((q) =>
      deck.some((p) => p[0] === q[0] && p[1] === q[1])
    )
    expect(kept).toEqual(deck.filter((p) => ford.deck.outline.some((q) => q[0] === p[0] && q[1] === p[1])))
    expect(kept.length).toBe(ford.deck.outline.length - 2 * ford.elevators.length)
    // and no side crossing another
    const cross = (a: number[], b: number[], c: number[], d: number[]) => {
      const turn = (p: number[], q: number[], r: number[]) =>
        Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))
      return turn(a, b, c) * turn(a, b, d) < 0 && turn(c, d, a) * turn(c, d, b) < 0
    }
    const n = deck.length
    for (let i = 0; i < n; i++)
      for (let j = i + 2; j < n; j++) {
        if (i === 0 && j === n - 1) continue
        expect(
          cross(deck[i], deck[(i + 1) % n], deck[j], deck[(j + 1) % n]),
          `${deck[i]} - ${deck[(i + 1) % n]} across ${deck[j]} - ${deck[(j + 1) % n]}`
        ).toBe(false)
      }
  })

  it('runs each wire between the sheaves the file measures, across the landing line', () => {
    expect(shape.landing.wires).toHaveLength(ford.landing.wires.length)
    ford.landing.wires.forEach((wire, i) => {
      expect(shape.landing.wires[i].ends).toEqual(wire.ends)
      const [a, b] = wire.ends.map(([x, , z]) => ({ x, z }))
      // the pendant crosses the line where the file says, along it from the ramp
      const [[ax, az], [bx, bz]] = ford.landing.line
      const crossing = ship.landing.wires[i]
      const z = az + ((crossing - ax) * (bz - az)) / (bx - ax)
      const t = (crossing - a.x) / (b.x - a.x)
      expect(a.z + (b.z - a.z) * t).toBeCloseTo(z, 6)
    })
    expect(ship.landing.target).toBe(2)
  })

  it("raises each catapult's own blast deflector through its keys, its struts following it", () => {
    expect(source).toMatch(
      /carrier_jbds=SHIP\.catapults\.map\(\(_,i\)=>\(\{ joint:`catapult_\$\{i\+1\}_deflector`, followers:SHIP\.followers\[`catapult_\$\{i\+1\}_deflector`\]\?\?\[\], time:0 \}\)\);/
    )
    // in real time along its keys, seconds into its raise, and back along them to lower
    // the catapult our jet is hooked to: spotted, or in its stroke
    expect(source).toMatch(/const active=!own\?-1:ownship\.launching\?cat_idx:on_cat_spot\(\);\n\tfor\(let i=0;i<carrier_jbds\.length;i\+\+\)\{ const j=carrier_jbds\[i\];\n\t\tconst keys=SHIP\.joints\[j\.joint\]\.keys, up=keys\[keys\.length-1\]\[0\], tgt=i===active\?up:0;/)
    expect(source).toMatch(/j\.time=THREE\.MathUtils\.clamp\(j\.time\+THREE\.MathUtils\.clamp\(tgt-j\.time,-dt,dt\),0,up\);/)
    expect(source).toMatch(/const angle=joints_schedule\(keys,j\.time\);/)
    expect(source).not.toMatch(/import \{[^}]*TRAVEL[^}]*\} from '\.\/ship'/)
    expect(source).toMatch(
      /for\(const f of j\.followers\) ship_joint\(f,joints_schedule\(SHIP\.joints\[f\]\.keys,angle\)\);/
    )
    for (const [i] of ship.catapults.entries()) {
      const name = `catapult_${i + 1}_deflector`
      expect(ship.joints[name], name).toBeDefined()
      expect(ship.followers[name], name).toEqual([`${name}_crank`, `${name}_rod`])
      const keys = ship.joints[name].keys
      expect(keys[keys.length - 1][0], name).toBeCloseTo(3.7)   // the measured raise, in seconds
    }
  })

  it('draws every group of the lights the file gives, in a colour and a group the engine knows', () => {
    expect(source).toMatch(
      /for\(const \[name,g\] of Object\.entries\(SHIP\.lights\|\|\{\}\)\)\{/
    )
    const colours = /const COLOURS=\{ ([^}]*) \};/.exec(source)?.[1] ?? ''
    expect(Object.keys(ford.lights).length).toBeGreaterThan(5)
    for (const [name, g] of Object.entries(ford.lights)) {
      expect(colours, name).toContain(`${g.colour}:`)
      expect(
        ['recovery', 'outline', 'navigation', 'flood', 'beacon', 'status'],
        name
      ).toContain(g.kind)
      expect(g.positions.length, name).toBeGreaterThan(0)
    }
    // a beacon or status light turns green too
    expect(colours).toContain('green:')
    // the lens's own lights where the file measures them
    expect(ford.lens.lights.datum.length).toBe(20)
    expect(source).toMatch(/const datumPts=ols_points\(placed\(lens\.lights\.datum\),0x35e06a,7\);/)
    expect(source).toMatch(/const wavePts=ols_points\(placed\(lens\.lights\.waveoff\),0xff2a1e,7\);/)
  })

  it('draws a beacon or status light green where its green lamps stand, or at its red ones', () => {
    expect(source).toMatch(
      /if\(signal\) sets\.green=\[glow_points\(laid\(g\.green\?\?g\.positions,0\),COLOURS\.green,size\)\];/
    )
  })

  it('lays the drop line on its pole, none in its gap, and the beacons and status lights where the facts put them', () => {
    // the pole (tools/ford facts.json layout.transom.drop): x -165.3, z 7.45,
    // 16.4 down to 11.65 and 9.0 down to 2.2; the lamps 0.15 m aft of its face
    const drop = ford.lights.drop.positions
    expect(drop.length).toBe(9)
    for (const [x, y, z] of drop) {
      expect(x).toBeCloseTo(-165.6, 6)
      expect(z).toBeCloseTo(7.45, 6)
      expect((y >= 11.65 && y <= 16.4) || (y >= 2.2 && y <= 9.0), `${y}`).toBe(
        true
      )
    }
    // a red and a green globe on each of the island's forward, port and aft
    // faces, within its footprint
    const beacon = ford.lights.beacon as {
      positions: number[][]
      green: number[][]
      colour: string
      kind: string
    }
    expect([beacon.kind, beacon.colour]).toEqual(['beacon', 'red'])
    expect(beacon.green.length).toBe(beacon.positions.length)
    expect(beacon.positions.length).toBe(3)
    beacon.positions.forEach(([x, y, z], i) => {
      const [gx, gy, gz] = beacon.green[i]
      expect(Math.hypot(gx - x, gy - y, gz - z)).toBeLessThan(0.9)
      expect(
        x > -103 && x < -80 && z > 19 && z < 34 && y > ford.deck.height
      ).toBe(true)
    })
    // the status lights, placed by rule: the LSO's windscreen and the port
    // deck edge abeam the lens, lit red and green where they stand
    const status = ford.lights.status as {
      positions: number[][]
      green?: number[][]
      colour: string
      kind: string
    }
    expect([status.kind, status.colour, status.green]).toEqual([
      'status',
      'red',
      undefined,
    ])
    expect(status.positions.length).toBe(2)
    for (const [, , z] of status.positions) expect(z).toBeLessThan(-35)
  })

  it("leaves the deck's vehicles out of the deck and the island, and gives the core their prisms and the island's", () => {
    // a tractor's roof is no deck to taxi onto, nor part of the island's box
    expect(lift('build_deck_grid')).toMatch(/grp\.traverse\(o=>\{ if\(o\.isMesh&&o\.geometry\.attributes\.position\) meshes\.push\(o\); \}\);\n\tfor\(const o of meshes\)\{\n\t\tif\(\/\^vehicles\(_\\d\+\)\?\$\/\.test\(o\.name\)\) continue;/)
    expect(shape.vehicles).toEqual(ford.vehicles)
    expect(shape.island).toEqual(ford.island)
  })

  it("parks the deck's vehicles on her deck, clear of the landing area, the catapults' tracks, the parked start's taxi lane and the deck forward of it", () => {
    expect(ship.vehicles.length).toBeGreaterThan(0)
    // the lane the parked start taxis forward through, its wings folded
    // (8.6 m), from behind the spot to 20 m past the island's forward end
    const spot = ship.parking!
    const island = Math.max(
      ...ford.island.prisms.flatMap((p) => p.outline.map((q) => q[0]))
    )
    const lane = {
      x: [spot.x - 10, island + 20],
      z: [spot.z - 4.3, spot.z + 4.3],
    }
    const track = ([x, z]: number[]) =>
      Math.min(
        ...ship.catapults.map((c) => {
          const h = (c.heading * Math.PI) / 180
          const [dx, dz] = [Math.cos(h), -Math.sin(h)]
          const t = Math.max(
            0,
            Math.min(c.stroke, (x - c.x) * dx + (z - c.z) * dz)
          )
          return Math.hypot(x - (c.x + dx * t), z - (c.z + dz * t))
        })
      )
    for (const v of ship.vehicles) {
      const xs = v.outline.map((q) => q[0])
      const zs = v.outline.map((q) => q[1])
      for (const q of v.outline) {
        expect(inside(q, ship.outline), `${v.kind} at ${q}`).toBe(true)
        expect(
          foul(ship, { dark: false, closed: false, aboard: q }),
          `${v.kind} at ${q}`
        ).toBe(false)
        expect(track(q), `${v.kind} at ${q}`).toBeGreaterThan(20)
      }
      const overlaps =
        Math.min(...xs) < lane.x[1] &&
        Math.max(...xs) > lane.x[0] &&
        Math.min(...zs) < lane.z[1] &&
        Math.max(...zs) > lane.z[0]
      expect(overlaps, `${v.kind} at ${v.outline}`).toBe(false)
      // nor forward of the lane's end, where jets taxi to the catapults
      expect(Math.max(...xs), `${v.kind} at ${v.outline}`).toBeLessThan(
        lane.x[1]
      )
    }
  })

  it('lights each group as ship.ts lit says for the deck, every frame', () => {
    const papi = lift('papi_ship')
    expect(papi).toMatch(
      /const deck=_papi_deck; deck\.closed=deck_closed; deck\.aboard=null;\n\tif\(on\)\{ _papi_aboard\[0\]=carrier_fore_aft\(p\.x,p\.z\); _papi_aboard\[1\]=carrier_lateral\(p\.x,p\.z\); deck\.aboard=_papi_aboard; \}/
    )
    expect(papi).toMatch(
      /for\(const l of ship_lights\)\{ const c=ship_lit\(l\.group,SHIP,deck\); for\(const k in l\.sets\) for\(const m of l\.sets\[k\]\) m\.visible=k===c; \}/
    )
    expect(lift('update_papi')).toMatch(/_papi_deck\.dark=dark; _papi_jet=p; _papi_pilot=hand; ships_each\(papi_ship\);/) // every ship's, each by her own deck
  })

  it("has the jet aboard from where it stands, so a deck start's first frame is lit, and switches the floods' spotlights by intensity", () => {
    // the smoothed weight-on-wheels signal begins at 0 at a deck start: the
    // floods lit a few frames late, and a spotlight joining the scene then
    // recompiled every lit material, a stall of most of a second
    const papi = lift('papi_ship')
    expect(papi).toMatch(/on=under>-1e8 && p\.y-under<4;/)
    expect(papi).not.toMatch(/squish/)
    // one pair for every ship, on the deck of the one the pilot is by: a light is paid for by every material in the scene
    const scene = new THREE.Scene()
    const lamps = new Function(
      'THREE', 'ship_lit', 'SHIP',
      `${/\nconst floods=[^\n]*/.exec(source)![0]}
      let ship_floods=[], carrier_rig=null; ${lift('floods_frame')}
      return { floods, aboard:(rig,list,deck)=>{ carrier_rig=rig; ship_floods=list; floods_frame(deck); } };`
    )(THREE, (g: { lit: boolean; colour: string }, _: unknown, deck: { dark: boolean }) => (deck.dark && g.lit ? g.colour : null), {}) as {
      floods: THREE.SpotLight[]
      aboard(rig: THREE.Object3D, list: unknown[], deck: { dark: boolean }): void
    }
    const usual = lamps.floods[0].angle
    const rig = [new THREE.Group(), new THREE.Group()]
    scene.add(...rig)
    const banks = (x: number, lit: boolean) => [0, 1].map((k) => ({ at: [x, 40, k], aim: [x, 20, k], colour: 0xd8fff0, group: { lit, colour: 'green' } }))
    const spots = () => { const found: THREE.Object3D[] = []; scene.traverse((o) => { if ((o as THREE.Light).isLight && o.visible) found.push(o) }); return found.length }
    lamps.aboard(rig[0], banks(5, false), { dark: true })
    expect([spots(), lamps.floods[0].intensity]).toEqual([2, 0]) // in the scene all night, though nobody is aboard
    lamps.aboard(rig[0], banks(5, true), { dark: true })
    expect([spots(), lamps.floods[0].intensity]).toEqual([2, 320])
    lamps.aboard(rig[1], banks(9, true), { dark: true })
    expect([spots(), lamps.floods[1].position.x, lamps.floods[1].parent === rig[1]]).toEqual([2, 9, true])
    lamps.aboard(rig[0], banks(5, true).map((f, k) => ({ ...f, spread: k ? undefined : 1 })), { dark: true }) // as wide as her file says, else as the engine's own
    expect(lamps.floods.map((f) => f.angle)).toEqual([1, usual])
    lamps.aboard(rig[1], banks(9, true), { dark: true })
    expect(lamps.floods.map((f) => f.angle)).toEqual([usual, usual])
    lamps.aboard(rig[1], [], { dark: true }) // a destroyer has none, and leaves the pair where it is
    expect([spots(), lamps.floods[1].intensity]).toEqual([2, 0])
  })

  it('shows no spotlight by day', () => {
    expect(lift('floods_frame')).toMatch(/s\.visible=deck\.dark;/)
  })

  it("never draws the lens's cut lights, which the LSO lights only without the radio", () => {
    expect(source).not.toMatch(/placed\(lens\.lights\.cut\)|cutPts/)
    const viewer = readFileSync(
      fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)),
      'utf8'
    )
    expect(viewer).toMatch(/points\(l\.lights\.datum,/)
    expect(viewer).not.toMatch(/l\.lights\.cut/)
  })

  it('lays its deflectors across their tracks and its elevators along the deck edge', () => {
    for (const c of ford.catapults) {
      const h = (c.heading * Math.PI) / 180
      const across =
        (c.deflector.x - c.x) * Math.sin(h) +
        (c.deflector.z - c.z) * Math.cos(h)
      expect(Math.abs(across)).toBeLessThan(c.deflector.width / 2)
      expect(c.deflector.x).toBeLessThan(c.x)
    }
    for (const e of ship.elevators) {
      expect(e.aft).toBeLessThan(e.forward)
      expect([1, -1]).toContain(e.side)
    }
    const [[ax], [bx]] = ford.landing.line
    expect(ax).toBeLessThan(bx)
    for (const [x, z] of ford.deck.outline) {
      expect(x).toBeGreaterThanOrEqual(ford.texture.x[0])
      expect(x).toBeLessThanOrEqual(ford.texture.x[1])
      expect(z).toBeGreaterThanOrEqual(ford.texture.z[0])
      expect(z).toBeLessThanOrEqual(ford.texture.z[1])
    }
  })

  it('finds the deck within 2 m of her bow and of her stern whatever her heading', () => {
    // a deck ending 166.29 m either side of her middle and 30 m out, where the ship stands at x 100, z -50
    const height = new Function(
      'heading',
      'x',
      'z',
      `const CARRIER={ x:100, z:-50, deckY:18.27 }, CARRIER_C=Math.cos(heading), CARRIER_S=Math.sin(heading), carrier_model={}, SHIP={ carrier:"" }, hand={ CARRIER }, home=hand, sailing=[hand], with_ship=(b,f)=>f(b), ship_take=()=>{};
      let _ground_kind="";
      ${lift('carrier_fore_aft')}${lift('carrier_lateral')}
      const deck_y_at=(m,x,z,f)=>Math.abs(carrier_fore_aft(x,z))<=166.29&&Math.abs(carrier_lateral(x,z))<30?18.27:f;
      const deck_plane=()=>18.27;   // level on her heading
      const land_height=()=>-1e9, theatre={}, earth_placed=(turn,x,y,z,out)=>Object.assign(out,{ x, y, z }), _ground_home={}, _ground_chart={};
      ${lift('ship_under')}${lift('deck_height')}${lift('ground_height')}
      return ground_height(x,z);`
    ) as (heading: number, x: number, z: number) => number
    for (const heading of [0, Math.PI / 2, Math.PI, (3 * Math.PI) / 2])
      for (const along of [164.5, -164.5]) {
        // carrier_world: her frame to the world's
        const x = 100 + along * Math.cos(heading)
        const z = -50 - along * Math.sin(heading)
        expect(height(heading, x, z), `${heading} ${along}`).toBe(18.27)
      }
  })

  it("poses the model's own parts by their joints: a slide along its axis, a turn about it", async () => {
    const THREE = await import('three')
    const pose = new Function(
      'THREE',
      'SHIP',
      'root',
      `const _jointAxis=new THREE.Vector3(), _jointTurn=new THREE.Quaternion(), carrier_model=null;
      ${lift('ship_joint')}${lift('ship_joint_max')}
      return { pose:(name,value)=>ship_joint(name,value,root), most:ship_joint_max };`
    )
    const root = new THREE.Group()
    const shuttle = new THREE.Object3D(),
      deflector = new THREE.Object3D()
    shuttle.name = 'catapult_1_shuttle'
    deflector.name = 'catapult_1_deflector'
    shuttle.position.set(40, 18.3, 5)
    root.add(shuttle, deflector)
    const joints = {
      catapult_1_shuttle: {
        motion: 'slide',
        axis: [0.99, 0, -0.1],
        keys: [
          [0, 0],
          [1, 90],
        ],
      },
      catapult_1_deflector: {
        motion: 'rotate',
        axis: [0, 0, 1],
        keys: [
          [0, 0],
          [1, 0.8727],
        ],
      },
    }
    const { pose: set, most } = pose(THREE, { joints }, root)
    expect(most('catapult_1_shuttle')).toBe(90)
    set('catapult_1_shuttle', 10)
    const along = new THREE.Vector3(0.99, 0, -0.1).normalize()
    expect(shuttle.position.x).toBeCloseTo(40 + 10 * along.x, 9)
    expect(shuttle.position.z).toBeCloseTo(5 + 10 * along.z, 9)
    set('catapult_1_shuttle', 0) // back to its rest, not further along
    expect(shuttle.position.toArray()).toEqual([40, 18.3, 5])
    set('catapult_1_deflector', most('catapult_1_deflector'))
    const tip = new THREE.Vector3(-1, 0, 0).applyQuaternion(
      deflector.quaternion
    )
    expect(tip.y).toBeCloseTo(-Math.sin(0.8727), 6)
    set('missing', 3) // a part the model lacks is left alone
  })

  it("slides the hooked catapult's shuttle under the nose wheel along its track, the others at battery, and raises the manned catapults' control station", () => {
    const set: Record<string, number> = {}
    const run = new Function(
      'set', 'cat_idx',
      `const THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(Math.max(v,a),b) } }, D2R=Math.PI/180;
      const carrier_shuttles=[{ joint:'catapult_1_shuttle', cat:{ x:40, z:5, heading:5 } }, { joint:'catapult_3_shuttle', cat:{ x:-20, z:-20, heading:0 } }];
      const ownship={ launching:false, pos:{ x:37, z:4.6 }, fwd:{ x:Math.cos(5*D2R), z:-Math.sin(5*D2R) } }, on_cat_spot=()=>cat_idx;
      const AIRCRAFT_MODELS={ fa18c:{ nose:5.3 } }, own_aircraft=()=>'fa18c', carrier_fore_aft=(x,z)=>x, carrier_lateral=(x,z)=>z;
      const ship_joint=(name,value)=>{ set[name]=value; }, ship_joint_max=(name)=>name==='catapult_console_bow'?1.3:name==='catapult_console_waist'?0.7:90;
      const datum=(st)=>st.pos;   // the jet's datum (#188): this stand-in has no centre of mass off it
      ${lift('update_shuttles')} update_shuttles();`
    )
    run(set, 0)
    const h = (5 * Math.PI) / 180
    const wheel = [37 + Math.cos(h) * 5.3, 4.6 - Math.sin(h) * 5.3]
    const travel = (wheel[0] - 40) * Math.cos(h) - (wheel[1] - 5) * Math.sin(h)
    expect(travel).toBeGreaterThan(2) // the nose wheel 2 m on from battery
    expect(set.catapult_1_shuttle).toBeCloseTo(travel, 9)
    expect(set.catapult_3_shuttle).toBe(0)
    expect(set.catapult_console_bow).toBe(1.3)
    expect(set.catapult_console_waist).toBe(0) // the waist's stays down
    const waist: Record<string, number> = {}
    run(waist, 3) // hooked to catapult 4
    expect(waist.catapult_console_waist).toBe(0.7)
    expect(waist.catapult_console_bow).toBe(0)
  })

  it("reads a material's surface map, and whether it carries the occlusion too", () => {
    const image = (n: number) => ({ bytes: new Uint8Array([n]), mime: 'image/png' })
    const parts = {
      bin: new Uint8Array([0, 1, 2]),
      json: {
        materials: [
          {
            name: 'hull',
            pbrMetallicRoughness: {
              baseColorTexture: { index: 0 },
              metallicRoughnessTexture: { index: 1 },
            },
            occlusionTexture: { index: 2 },
          },
          {
            name: 'deck',
            pbrMetallicRoughness: {
              baseColorTexture: { index: 0 },
              metallicRoughnessTexture: { index: 1 },
            },
            occlusionTexture: { index: 0 },
          },
          {
            name: 'net',
            pbrMetallicRoughness: { baseColorTexture: { index: 0 } },
            occlusionTexture: { index: 0 },
          },
        ],
        // two textures naming one image, as the exporter may write them
        textures: [
          { source: 0 },
          { extensions: { KHR_texture_basisu: { source: 1 } } },
          { source: 1 },
        ],
        images: [
          { bufferView: 0, mimeType: 'image/png' },
          { bufferView: 1, mimeType: 'image/png' },
        ],
        bufferViews: [
          { byteOffset: 1, byteLength: 1 },
          { byteOffset: 2, byteLength: 1 },
        ],
      },
    }
    const images = textures(parts)
    expect(images.hull).toMatchObject({
      base: image(1),
      normal: null,
      surface: image(2),
      occluded: true,
    })
    expect(images.deck.occluded).toBe(false) // an occlusion image of its own
    expect(images.net.surface).toBeNull()
    expect(images.net.occluded).toBe(false)
  })

  it("gives each of the model's textured materials its own image, by name", () => {
    const bytes = readFileSync(
      fileURLToPath(new URL('../assets/ford.glb', import.meta.url))
    )
    const images = textures(split(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))) as Record<string, any>
    // the lettering and the nets wear their colour alone; every weathered group
    // a surface map too, and all but the flat paints a normal map
    const flat = ['boot', 'deck', 'panels', 'rafts', 'rails', 'rooms', 'shade', 'signals', 'underside']
    const shaped = [
      'arms', 'bottom', 'chocks', 'coamings', 'corrosion', 'deflectors', 'domes', 'exhausts', 'fittings', 'gallery', 'hawse',
      'hull', 'island', 'masts', 'mounts', 'propellers', 'sheaves', 'soot', 'tackle', 'trim', 'vehicles',
    ]
    expect(Object.keys(images).sort()).toEqual(['lettering', 'net', ...flat, ...shaped].sort())
    const head = (src: { bytes: Uint8Array }) =>
      Array.from(src.bytes.slice(0, 8))
    const ktx2 = [0xab, 0x4b, 0x54, 0x58, 0x20, 0x32, 0x30, 0xbb] // «KTX 20»
    const png = [137, 80, 78, 71, 13, 10, 26, 10]
    // each image is what its type says; the packing leaves those under 50 kB
    // as they are (texswap.py)
    type Image = { mime: string; bytes: Uint8Array } | null
    for (const [name, { base, normal, surface }] of Object.entries<{ base: Image; normal: Image; surface: Image }>(images))
      for (const image of [base, normal, surface])
        if (image) expect(head(image), name).toEqual(image.mime === 'image/ktx2' ? ktx2 : png)
    for (const name of ['deck', 'lettering', 'domes', 'hull', 'island', 'bottom', 'gallery', 'masts', 'mounts', 'panels', 'rafts', 'vehicles'])
      expect(images[name].base.mime, name).toBe('image/ktx2')
    for (const name of ['domes', 'hull', 'island'])
      expect(images[name].normal.mime, name).toBe('image/ktx2')
    for (const name of [...flat, ...shaped]) {
      expect(images[name].surface?.mime, name).toMatch(/^image\/(ktx2|png)$/)
      expect(images[name].occluded, name).toBe(true)
    }
    for (const name of shaped)
      expect(images[name].normal?.bytes.length, name).toBeGreaterThan(0)
    for (const name of flat) expect(images[name].normal, name).toBeNull()
    for (const name of ['lettering', 'net'])
      expect([images[name].normal, images[name].surface], name).toEqual([null, null])
    expect(head(images.net.base)).toEqual(png)
    expect(images.net.base.bytes[25]).toBe(6) // the nets' holes: an image with alpha (IHDR colour type RGBA)
    expect(images.deck.base.bytes.length).not.toBe(
      images.lettering.base.bytes.length
    )
  })

  it("glazes the deck's vehicles: see-through panes over a cab, not opaque glass", () => {
    const bytes = readFileSync(
      fileURLToPath(new URL('../assets/ford.glb', import.meta.url))
    )
    const { json } = split(
      bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
    )
    const mesh = json.meshes.find(
      (m: { name: string }) => m.name === 'vehicles'
    )
    const used = mesh.primitives.map(
      (p: { material: number }) => json.materials[p.material]
    )
    const names = used.map((m: { name: string }) => m.name)
    expect(names).toContain('pane')
    expect(names).toContain('rooms')
    const pane = used.find((m: { name: string }) => m.name === 'pane')
    expect(pane.alphaMode).toBe('BLEND')
    expect(pane.pbrMetallicRoughness.baseColorFactor[3]).toBeLessThan(1)
  })

  it('reads the installed model as the engine does: decoded, every joint a node, the vehicles and walkways known by their meshes', async () => {
    // packed (tools/ford/pack.py) its geometry is meshopt-compressed and its parts merged, and the
    // deck grid tells the vehicles and the island's walkways by the names the loader gives their
    // meshes: with either part taken away, what the grid reads of the rest must not change
    const THREE = await import('three')
    const { GLTFLoader } = await import('three/examples/jsm/loaders/GLTFLoader.js')
    const { MeshoptDecoder } = await import('three/examples/jsm/libs/meshopt_decoder.module.js')
    const bytes = readFileSync(
      fileURLToPath(new URL('../assets/ford.glb', import.meta.url))
    )
    const parts = split(
      bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
    )
    strip(parts.json)
    const loader = new GLTFLoader()
    loader.setMeshoptDecoder(MeshoptDecoder)
    const gltf = await new Promise<{ scene: InstanceType<typeof THREE.Group> }>((resolve, reject) =>
      loader.parse(repack(parts.json, parts.bin), '', resolve, reject)
    )
    const scene = gltf.scene
    scene.updateMatrixWorld(true)
    for (const joint of Object.keys(ford.joints))
      expect(scene.getObjectByName(joint), joint).toBeTruthy()
    const grid = new Function(
      'THREE',
      `const SHIP={}, CARRIER={ x:0, z:0 }, CARRIER_C=1, CARRIER_S=0; let deck_grid=null; const DECK_STEP=9;
      ${lift('carrier_fore_aft')}${lift('carrier_lateral')}${lift('ramp_rise')}${lift('build_deck_grid')}
      return (grp)=>{ let steps=0; for(const step=build_deck_grid(grp, ${ford.deck.height}); !step.next().done;) steps++; return { ...deck_grid, steps }; };`
    )(THREE)
    const whole = grid(scene)
    expect(whole.steps).toBeGreaterThan(100) // a few faces at a time, for a ship that arrives in flight
    expect(whole.island.top).toBeGreaterThan(ford.deck.height + 4)
    for (const name of ['vehicles', 'island_details']) {
      const part = scene.getObjectByName(name)
      expect(part, name).toBeTruthy()
      const above = part!.parent!
      above.remove(part!)
      const without = grid(scene)
      above.add(part!)
      expect(without.island, name).toEqual(whole.island)
      expect(without.mast, name).toEqual(whole.mast)
      if (name === 'vehicles')
        expect(Array.from(without.data)).toEqual(Array.from(whole.data))
    }
  })

  it("draws her far off from her own far model: one call and one for its own deck, coloured in their vertices, as long and tall as what they stand in for", async () => {
    // engine.ts swaps it in past CARRIER_LIMIT for the full model's meshes outside CARRIER_KEEP (tools/ford/far.py)
    const THREE = await import('three')
    const { GLTFLoader } = await import('three/examples/jsm/loaders/GLTFLoader.js')
    const { MeshoptDecoder } = await import('three/examples/jsm/libs/meshopt_decoder.module.js')
    const parse = (name: string) => {
      const bytes = readFileSync(fileURLToPath(new URL(`../assets/${name}`, import.meta.url)))
      const parts = split(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))
      strip(parts.json)
      const loader = new GLTFLoader()
      loader.setMeshoptDecoder(MeshoptDecoder)
      return new Promise<{ scene: InstanceType<typeof THREE.Group> }>((resolve, reject) =>
        loader.parse(repack(parts.json, parts.bin), '', resolve, reject)
      )
    }
    const keep = new RegExp(/CARRIER_KEEP=\/(.+?)\/[,;]/.exec(source)![1])
    const full = (await parse('ford.glb')).scene
    const far = (await parse('ford-far.glb')).scene
    full.updateMatrixWorld(true)
    far.updateMatrixWorld(true)
    const meshes: InstanceType<typeof THREE.Mesh>[] = []
    far.traverse((o) => { if ((o as InstanceType<typeof THREE.Mesh>).isMesh) meshes.push(o as InstanceType<typeof THREE.Mesh>) })
    expect(meshes.length).toBe(2)
    for (const mesh of meshes) {
      expect(mesh.geometry.attributes.color).toBeTruthy()
      expect((mesh.material as InstanceType<typeof THREE.MeshStandardMaterial>).vertexColors).toBe(true)
    }
    // the deck, which the full model keeps drawing, and the rest of her
    const box = (scene: InstanceType<typeof THREE.Group>, deck: boolean) => {
      const out = new THREE.Box3()
      scene.traverse((o) => {
        if (!(o as InstanceType<typeof THREE.Mesh>).isMesh) return
        let kept = false
        for (let p: InstanceType<typeof THREE.Object3D> | null = o; p; p = p.parent) kept ||= keep.test(p.name || '')
        if (kept === deck) out.union(new THREE.Box3().setFromObject(o, true))
      })
      return out
    }
    // within a pixel where it is nearest: her ship file's far size times STAGE_MARGIN reference pixels
    const pixel = kit('ford')!.length / ((ford as unknown as { stages: { far: number } }).stages.far * Number(/STAGE_MARGIN=([\d.]+)/.exec(source)![1]))
    expect(pixel).toBeGreaterThan(1)
    for (const deck of [false, true]) {
      const [stood, drawn] = [box(full, deck), box(far, deck)]
      for (const axis of ['x', 'y'] as const) {
        expect(Math.abs(drawn.min[axis] - stood.min[axis]), `${axis} ${deck}`).toBeLessThan(pixel)
        expect(Math.abs(drawn.max[axis] - stood.max[axis]), `${axis} ${deck}`).toBeLessThan(pixel)
      }
    }
  })

  it('labels each of her wires in the banner and the match log, and none she lacks', () => {
    const wires = new Set(ford.landing.wires.map((_, i) => i + 1))
    for (const file of ['../components/GameCanvas.tsx', '../components/MatchLog.tsx']) {
      const text = readFileSync(fileURLToPath(new URL(file, import.meta.url)), 'utf8')
      const labelled = new Set([...text.matchAll(/`(\d+) wire`/g)].map((m) => Number(m[1])))
      expect(labelled, file).toEqual(wires)
    }
  })

  it("reads a ski-jump's ramp to its lip, not the plating under it, and still no island", async () => {
    const THREE = await import('three')
    const grid = (ramp: object | undefined) => new Function(
      'THREE',
      'SHIP',
      `const CARRIER={ x:0, z:0 }, CARRIER_C=1, CARRIER_S=0; let deck_grid=null; const DECK_STEP=9;
      ${lift('carrier_fore_aft')}${lift('carrier_lateral')}${lift('ramp_rise')}${lift('build_deck_grid')}
      return (grp)=>{ for(const step=build_deck_grid(grp, 18); !step.next().done;); return deck_grid; };`
    )(THREE, { ramp })
    const sheet = (x: number[], y: number[], z: number[]) => {
      const geometry = new THREE.PlaneGeometry(x[1] - x[0], z[1] - z[0]).rotateX(-Math.PI / 2)
      const at = geometry.attributes.position
      for (let i = 0; i < at.count; i++) at.setY(i, at.getX(i) < 0 ? y[0] : y[1])
      return new THREE.Mesh(geometry.translate((x[0] + x[1]) / 2, 0, (z[0] + z[1]) / 2))
    }
    const root = new THREE.Group()
    root.add(sheet([-100, 75], [18, 18], [-20, 20]), sheet([75, 135.4], [18, 24], [-16.2, -2.8]), sheet([75, 135], [17, 17], [-16, -3]), sheet([20, 40], [30, 30], [10, 20]))
    root.updateMatrixWorld(true)
    const at = (g: { data: Float32Array; W: number; cell: number; minFa: number; minLat: number }, fa: number, lat: number) =>
      g.data[Math.floor((lat - g.minLat) / g.cell) * g.W + Math.floor((fa - g.minFa) / g.cell)]
    const read = grid({ lane: [-16, -3], profile: [[75, 0], [135, 6]] })(root)
    for (const fa of [80, 100, 120, 134]) expect(at(read, fa, -9), String(fa)).toBeCloseTo(18 + (6 * (fa - 75)) / 60.4, 0)
    expect(at(read, 30, 15)).toBe(18) // the deck under a roof 12 m over it
    expect(at(grid(undefined)(root), 120, -9)).toBe(17) // without the ramp's profile: the plating
  })

  it("measures the island's crash box and mast top from its body, not the walkways and antennas standing off it", async () => {
    const THREE = await import('three')
    const grid = new Function(
      'THREE',
      `const SHIP={}, CARRIER={ x:0, z:0 }, CARRIER_C=1, CARRIER_S=0; let deck_grid=null; const DECK_STEP=9;
      ${lift('carrier_fore_aft')}${lift('carrier_lateral')}${lift('ramp_rise')}${lift('build_deck_grid')}
      return (grp)=>{ for(const step=build_deck_grid(grp, 18); !step.next().done;); return deck_grid; };`
    )(THREE)
    const block = (name: string, x: number[], y: number[], z: number[]) => {
      const geometry = new THREE.BoxGeometry(
        x[1] - x[0],
        y[1] - y[0],
        z[1] - z[0]
      )
      geometry.translate(
        (x[0] + x[1]) / 2,
        (y[0] + y[1]) / 2,
        (z[0] + z[1]) / 2
      )
      const mesh = new THREE.Mesh(geometry)
      mesh.name = name
      return mesh
    }
    const root = new THREE.Group()
    // the island's body to y 40, a walkway 1.1 m off its port face 12 m up and its
    // railing, in two materials, which the glTF loader makes a group of that name
    // holding a mesh for each, numbered; a whip over it
    const details = new THREE.Group()
    details.name = 'island_details'
    details.add(
      block('island_details_1', [-90, -85], [30, 30.2], [18.9, 20]),
      block('island_details_2', [-90, -85], [30.2, 31.3], [18.9, 19])
    )
    root.add(
      block('island', [-100, -80], [18, 40], [20, 35]),
      details,
      block('island_details', [-94.1, -94], [40, 60], [30, 30.1])
    )
    root.updateMatrixWorld(true)
    const g = grid(root)
    expect(g.island.minLat).toBeCloseTo(20, 6)
    expect(g.island.top).toBeCloseTo(40, 6)
    expect(g.mast.y).toBeCloseTo(40, 6)
  })

  it('gives a cut-out material a shadow that cuts the same holes, and every other the shared one', async () => {
    const THREE = await import('three')
    const carrier_depth = new THREE.MeshDepthMaterial()
    const shadow = new Function(
      'carrier_depth',
      `${lift('carrier_shadow')} return carrier_shadow;`
    )(carrier_depth)
    const plain = new THREE.MeshStandardMaterial()
    expect(shadow(plain)).toBe(carrier_depth)
    const map = new THREE.Texture()
    const net = new THREE.MeshStandardMaterial({ map, alphaTest: 0.5 })
    const cut = shadow(net)
    expect(cut).not.toBe(carrier_depth)
    expect(cut.map).toBe(map)
    expect(cut.alphaTest).toBe(0.5)
    expect(cut.onBeforeCompile).toBe(carrier_depth.onBeforeCompile)
  })
})

// The deck crew's turnaround after a trap, and the airfield's after a full
// stop, are single player's: in a match the server holds the rounds and the
// fuel and rearms only at a spawn, so a client that refilled itself showed a
// load the server did not have. engine.ts cannot be imported (WebGL at module
// scope), so the end of sync_core is cut out of its source and run against
// stand-ins.
describe('the turnaround after a stop', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const sync = engine.slice(engine.indexOf('\nfunction sync_core('))
  const start = sync.indexOf('\tif(!MULTIPLAYER&&ownship.trapped')
  const tail = sync.slice(start, sync.indexOf('\n}\n', start))
  const footing = /\nfunction footing_speed\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(engine)?.[0] ?? ''
  const serviced = (multiplayer: boolean, trapped: boolean, own: object = {}) => {
    const ownship = { trapped, turned: false, taxied: false, flown: !trapped, grounded: true, speed: 0, pos: {}, rounds: 0, msl: 0, amraam: 0, flares: 0, chaff: 0, loadout: {}, ...own }
    const fuel: number[] = []
    new Function(
      'ownship',
      'fuel',
      'MULTIPLAYER',
      `const wire = ${trapped ? 0 : -1}
       let prev_wire = wire
       const notice = () => {}, translate = (s) => s
       const belt = () => 578, magazine = () => 2, stores_amraams = () => [1, 2], loadout = () => ({}), dispenser_fill = (st) => { st.flares = 60; st.chaff = 60 }
       const rearm_order = () => {}, update_rails = () => {}, STATE = { fuel: 0 }, FUEL = () => 4900, external_fill = () => {}
       const flight_get = () => [0], flight_set = (b) => fuel.push(b[0]), on_strip = () => !ownship.lifted, flight_footing = () => ({ x: ownship.lifted ? 13 : 0, y: 0, z: 0 }), abandoned = () => false, deck_rest = () => { ownship.settled = true }
       ${footing}
       ${tail}`
    )(ownship, fuel, multiplayer)
    return { rounds: ownship.rounds, fuel }
  }
  it('rearms and refuels a jet trapped or stopped on a strip in single player', () => {
    expect(start).toBeGreaterThan(0)
    expect(footing).not.toBe('')
    expect(serviced(false, true)).toEqual({ rounds: 578, fuel: [4900] })
    expect(serviced(false, false)).toEqual({ rounds: 578, fuel: [4900] })
  })
  it('rearms and refuels a jet with powered lift that stands still on a ship under way', () => {
    const landed = { lifted: {}, touch: { deck: true }, settled: false, speed: 13, velx: 13, vely: 0, velz: 0 }
    expect(serviced(false, false, landed)).toEqual({ rounds: 578, fuel: [4900] })
    expect(serviced(true, false, landed)).toEqual({ rounds: 0, fuel: [] })
    expect(serviced(false, false, { ...landed, velx: 16 })).toEqual({ rounds: 0, fuel: [] }) // still rolling over her deck
    expect(serviced(false, false, { ...landed, touch: { deck: false } })).toEqual({ rounds: 0, fuel: [] }) // down on a field, off its strips
  })
  it('grades a landing only after a flight: not a start on a ship 20 km off, whose deck is posed after the jet as the frame moves onto them', () => {
    const line = /\n\tif\(ownship\.lifted && !ownship\.grounded\)[^\n]*/.exec(sync)?.[0] ?? ''
    expect(line).not.toBe('')
    const settled = (altitude: number) => {
      const ownship = { lifted: {}, grounded: false, settled: true, altitude, pos: { y: altitude } }
      new Function('ownship', 'CARRIER', line)(ownship, { deckY: 19.4 - 31, height: 19.4 })
      return ownship.settled
    }
    expect(settled(21.3)).toBe(true)
    expect(settled(29)).toBe(true)
    expect(settled(30)).toBe(false)
  })
  it('grants nothing in a match', () => {
    expect(serviced(true, true)).toEqual({ rounds: 0, fuel: [] })
    expect(serviced(true, false)).toEqual({ rounds: 0, fuel: [] })
  })
})

// The engine draws the carrier from its model and its ship file alone (ship.ts
// missing): no stand-in wires, shuttles, lens housing, mast or arms for a ship
// lacking what the Ford's file carries, which never ran and had rotted unseen.
describe('the deck aids, drawn from the model and the file alone', () => {
  const aids = /\nfunction build_carrier_deck_aids\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  it('lays each wire between its measured sheaves, and builds no shuttle, housing, mast or arm of its own', () => {
    expect(aids).not.toBe('')
    expect(aids).toMatch(/for\(const ends of SHIP\.landing\?\.ends\?\?\[\]\)\{\n\t\tconst a=carrier_world\(ends\[0\]\[0\],ends\[0\]\[2\]\), b=carrier_world\(ends\[1\]\[0\],ends\[1\]\[2\]\);/)
    for (const gone of ['sheaveMat', 'shuttleMat', 'rigged', 'dspread', 'SHIP.ols.model', 'if(!lens)', 'const strut', 'const house', 'const mast']) expect(aids, gone).not.toContain(gone)
    expect(lift('update_shuttles')).not.toContain('s.home')
  })
  it("aims the one pair of spotlights from her deck's own floods, and draws a second group (HMS Prince of Wales's side lamps) as lamps alone", () => {
    expect(aids).toMatch(/if\(name==="flood"\) for\(const \[q,t\] of g\.wash\?\.map\(w=>\[w\.from,carrier_world\(w\.aim\[0\],w\.aim\[2\]\)\]\)\?\?\[\[high,ld\],\[low,bw\]\]\)\{[^\n]*ship_floods\.push\(/)
    expect(aids.match(/ship_floods\.push\(/g)).toHaveLength(1)
    expect(aids).toContain('spread:g.wash?.[ship_floods.length]?.spread')
    for (const ship of ['ford', 'fujian', 'wales']) {
      const file = fileURLToPath(new URL(`../assets/${ship}.json`, import.meta.url))
      if (!existsSync(file)) continue // a model in progress is not in the repository
      const { deck, lights } = JSON.parse(readFileSync(file, 'utf8')) as Pick<Contract, 'deck' | 'lights'>
      const top = typeof deck.height === 'number' ? deck.height : Math.max(...deck.height.map(([, y]) => y))
      const flood = lights!.flood
      expect(flood.kind, ship).toBe('flood')
      // a lamp low on a wall throws a sliver of light along the deck: a wash comes from a lamp well over it
      if (flood.wash) expect(flood.wash.length, ship).toBe(2)
      for (const { from } of flood.wash ?? []) {
        expect(flood.positions, ship).toContainEqual(from)
        expect(from[1] - top, ship).toBeGreaterThan(5)
      }
    }
  })
  it('leaves the ships to the flight core, which reads them from files of its own', () => {
    const world = lift('flight_world')
    expect(world).not.toMatch(/wires:|catapults:|SHIP\./)
    expect(world).toMatch(/ships:/)
  })
})
