// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import * as condensation from './condensation'
import { air, Trail } from './trail'
import { humidity, shows, vapour, type Flight } from './vapour'

const cruise: Flight = { alpha: 3, g: 1, speed: 180, mach: 0.55 }
// The vortices' points, the drawn model's (fa18c.json vapour): what engine.ts reads.
const POINTS = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8')).points
const VAPOUR = POINTS.vapour

describe('the sky', () => {
  it('is moist under its cloud, saturated in it and dry above it', () => {
    expect(humidity('cumulus', 0)).toBeCloseTo(0.75, 6)
    expect(humidity('cumulus', 300)).toBeGreaterThan(0.75)
    expect(humidity('cumulus', 1000)).toBeCloseTo(0.98, 6)
    expect(humidity('cumulus', 5000)).toBeCloseTo(0.35, 6)
    expect(humidity('low_stratus', 400)).toBe(1)
  })

  it('never quite saturates in a clear sky, and is dry at a joust’s 15,000 ft', () => {
    expect(humidity('none', 1800)).toBeCloseTo(0.85, 6)
    expect(humidity('none', 4572)).toBeCloseTo(0.35, 6)
    expect(humidity('no such preset', 0)).toBeCloseTo(0.75, 6)
  })
})

describe('condensation', () => {
  it('needs both a strong enough flow and moist enough air', () => {
    expect(shows(0, 1)).toBe(0)
    expect(shows(1, 0.35)).toBe(0) // dry air aloft: nothing, however hard the pull
    expect(shows(1, 0.75)).toBeGreaterThan(0.5) // moist air low down: a strong core shows
    expect(shows(0.2, 0.75)).toBeLessThan(shows(1, 0.75))
    expect(shows(0.5, 0.75)).toBeLessThan(shows(0.5, 0.98))
  })
})

describe('the vapour a jet shows', () => {
  it('shows nothing cruising, or parked', () => {
    const v = vapour(cruise, 0.98, 500)
    expect(v.lex + v.tips + v.flaps + v.collar + v.wing + v.film).toBe(0)
    const parked = vapour({ alpha: 30, g: 1, speed: 0, mach: 0 }, 1, 0)
    expect(parked.lex + parked.tips).toBe(0)
  })

  it('draws the LEX ropes at high alpha, and the tip streamers at high lift', () => {
    const pulling = vapour(
      { alpha: 22, g: 6, speed: 150, mach: 0.45 },
      0.75,
      300
    )
    expect(pulling.lex).toBeGreaterThan(0.5)
    expect(pulling.tips).toBeGreaterThan(0.5)
    expect(pulling.collar).toBe(0)
  })

  it('draws the flap edges slow at high lift, as on approach, and not fast', () => {
    const approach = vapour(
      { alpha: 8.1, g: 1.2, speed: 70, mach: 0.21 },
      0.98,
      150
    )
    expect(approach.flaps).toBeGreaterThan(0.3)
    const fast = vapour({ alpha: 12, g: 7, speed: 200, mach: 0.6 }, 0.98, 150)
    expect(fast.flaps).toBe(0)
  })

  it('draws the transonic cloud around Mach 1 low down, and loses it well above', () => {
    const below = vapour({ alpha: 2, g: 1, speed: 300, mach: 0.88 }, 0.75, 100)
    const near = vapour({ alpha: 2, g: 1, speed: 330, mach: 0.97 }, 0.75, 100)
    const beyond = vapour({ alpha: 2, g: 1, speed: 420, mach: 1.25 }, 0.75, 100)
    expect(below.collar).toBe(0)
    expect(near.collar).toBeGreaterThan(0.5)
    expect(beyond.collar).toBe(0)
    expect(near.edge).toBeGreaterThan(below.edge) // the shock stands further aft
  })

  it('lays a film over the wings in a hard pull in wet air, and none cruising or in dry air', () => {
    const pull = vapour({ alpha: 14, g: 7, speed: 170, mach: 0.5 }, 0.9, 300)
    expect(pull.film).toBeGreaterThan(0.4)
    expect(vapour(cruise, 0.95, 300).film).toBe(0)
    expect(
      vapour({ alpha: 14, g: 7, speed: 170, mach: 0.5 }, 0.35, 4572).film
    ).toBe(0)
  })

  it('puts the sheet over the wing at a lower Mach under g', () => {
    const level = vapour({ alpha: 3, g: 1, speed: 290, mach: 0.86 }, 0.75, 100)
    const pulling = vapour(
      { alpha: 8, g: 5, speed: 290, mach: 0.86 },
      0.75,
      100
    )
    expect(pulling.wing).toBeGreaterThan(level.wing)
    expect(pulling.wing).toBeGreaterThan(0.2)
  })

  it('shows nothing in the dry air aloft', () => {
    const v = vapour(
      { alpha: 24, g: 7, speed: 180, mach: 0.97 },
      humidity('none', 4572),
      4572
    )
    expect(v.lex + v.tips + v.collar + v.wing).toBe(0)
  })
})

// engine.ts cannot be imported (WebGL at module scope): what draws the vapour
// is lifted out of its source and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
// lift cuts one top-level function out of the source: from its head to the
// next line that starts at column 0 (the bodies are tab-indented).
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

interface Vector {
  x: number
  y: number
  z: number
}
interface Jet {
  velx: number
  vely: number
  velz: number
  fwd: Vector
  up: Vector
  pos: Vector
  right: Vector
  aoa?: number
  gload?: number
  mach?: number
  vapour: {
    gone: { vx: number; vy: number; vz: number; g: number; primed: boolean }
  }
}
const D2R = Math.PI / 180
const STATE = { alpha: 0, nz: 1, mach: 2 }
const sound = (y: number) => Math.sqrt(1.4 * 287.053 * (288.15 - 0.0065 * y))
function jet(speed: number, alpha: number, extra: Partial<Jet> = {}): Jet {
  // level, nose along +x, flying alpha below the nose
  return {
    velx: speed * Math.cos(alpha * D2R),
    vely: -speed * Math.sin(alpha * D2R),
    velz: 0,
    fwd: { x: 1, y: 0, z: 0 },
    up: { x: 0, y: 1, z: 0 },
    pos: { x: 0, y: 300, z: 0 },
    right: { x: 0, y: 0, z: 1 },
    vapour: { gone: { vx: 0, vy: 0, vz: 0, g: 1, primed: false } },
    ...extra,
  }
}
function flight_for(
  others: {
    ownship?: object
    bandit?: object
    words?: number[] | null
    out?: number[] | null
  } = {}
) {
  return new Function(
    'ownship',
    'bandit',
    'bandit_words',
    'last_out',
    'STATE',
    'airspeed',
    'presented',
    'world_up',
    'D2R',
    'vapour_force',
    `${lift('vapour_flight')}\nreturn vapour_flight;`
  )(
    others.ownship ?? {},
    others.bandit ?? {},
    others.words ?? null,
    others.out ?? null,
    STATE,
    (m: number, y: number) => m * sound(y),
    (st: Jet) => st.pos,
    { x: 0, y: 1, z: 0 },
    D2R,
    null
  ) as (st: Jet, dt: number) => Flight
}

describe("what each jet's vapour is drawn for", () => {
  it("reads a remote's alpha and g off its pose, and its Mach from its speed", () => {
    const f = flight_for()(jet(250, 3, { aoa: 17, gload: 6.5 }), 1 / 60)
    expect(f.alpha).toBe(17)
    expect(f.g).toBe(6.5)
    expect(f.mach).toBeCloseTo(250 / sound(300), 6)
    expect(f.speed).toBeCloseTo(250, 6)
  })

  it("reads a replay's recorded Mach, and its alpha from its motion where the recording has none", () => {
    const f = flight_for()(
      jet(200, 11, { aoa: NaN, gload: NaN, mach: 0.93 }),
      1 / 60
    )
    expect(f.alpha).toBeCloseTo(11, 6)
    expect(f.mach).toBe(0.93)
  })

  it('reads the load factor from how the velocity turns when nothing carries it', () => {
    // a level turn at 5 g: banked so the lift is along the up axis, the
    // velocity turning at g*sqrt(n^2-1)/v
    const n = 5,
      v = 200,
      bank = Math.acos(1 / n),
      rate = (9.81 * Math.sqrt(n * n - 1)) / v
    const st = jet(v, 0, { aoa: NaN, gload: NaN })
    const flight = flight_for()
    let f: Flight = flight(st, 0)
    for (let k = 0; k <= 120; k++) {
      const heading = (rate * k) / 60
      st.velx = v * Math.cos(heading)
      st.velz = v * Math.sin(heading)
      st.vely = 0
      // up: tilted toward the centre of the turn (+z side of the velocity)
      const inward = { x: -Math.sin(heading), z: Math.cos(heading) }
      st.up = {
        x: inward.x * Math.sin(bank),
        y: Math.cos(bank),
        z: inward.z * Math.sin(bank),
      }
      st.fwd = { x: Math.cos(heading), y: 0, z: Math.sin(heading) }
      f = flight(st, 1 / 60)
    }
    expect(f.g).toBeCloseTo(n, 1)
  })

  it("reads the pilot's and the bandit's from their cores", () => {
    const ownship = jet(180, 2, { aoa: 21, gload: 7.2 })
    const own = flight_for({ ownship, out: [0, 0, 0.61] })(ownship, 1 / 60)
    expect([own.alpha, own.g, own.mach]).toEqual([21, 7.2, 0.61])
    const bandit = jet(180, 2)
    const theirs = flight_for({ bandit, words: [19 * D2R, 6.1, 0.58] })(
      bandit,
      1 / 60
    )
    expect(theirs.alpha).toBeCloseTo(19, 6)
    expect([theirs.g, theirs.mach]).toEqual([6.1, 0.58])
  })
})

describe("each jet's vapour", () => {
  interface Stand extends Jet {
    group: THREE.Group
    flight: Flight
    tanker?: boolean
    trails?: Record<string, Trail>
    vapour: Jet['vapour'] & Rig
  }
  interface Rig {
    volume: THREE.Mesh
    haze: THREE.ShaderMaterial
    cores: THREE.Mesh[]
    rows: condensation.Row[]
    shows: { volume: boolean; ropes: boolean }
    drawn: string[]
    light: THREE.Color
    turn: { pitch: number; yaw: number; roll: number }
  }
  interface Air {
    scene: THREE.Scene
    camera: THREE.PerspectiveCamera
    jets: Stand[]
    drawn: { layers: number; clear: boolean; shown: THREE.Object3D[] }[]
    run(dt: number): void
    pass(view: THREE.PerspectiveCamera, what: object, seen?: object | null, clouds?: object | null, bare?: boolean): void
    near(): THREE.Group[]
    place(points: object, wing: object): Record<string, unknown> | null
    crash(t: number): void
    clouds(name: string, hour: number): void
    light(y?: number): THREE.Color
  }
  const fast: Flight = { alpha: 3, g: 1.5, speed: 330, mach: 0.98 }, pull: Flight = { alpha: 24, g: 7, speed: 200, mach: 0.6 }, slow: Flight = { alpha: 32, g: 2.2, speed: 95, mach: 0.28 }
  const stand = (flight: Flight, extra: Partial<Stand> = {}): Stand => ({ ...jet(flight.speed, 0), group: new THREE.Group(), flight, vapour: null as never, ...extra })
  const HELD = ['trails', 'trail_of', 'trail_wind', '_trail_way', 'trail_lay', 'vapour_place', 'VAPOUR_HORNET', 'vapour_time', 'vapour_humid', '_vapour_turn', 'VAPOUR_NEAR', 'vapour_near', 'air_pass',
    'vapour_rig', 'vapours', 'vapour_drop', 'vapour_swing', 'vapour_ropes', 'vapour_lines', 'vapour_flash', '_vapour_light', 'vapour_light', 'vapour_effects', '_vapour_view']
  function engine(jets: Stand[]): Air {
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(45, 16 / 9, 3, 130000), drawn: Air['drawn'] = []
    camera.position.set(0, 300, 25); camera.updateMatrixWorld()
    const renderer = { autoClear: true, render: (from: THREE.Scene, view: THREE.Camera) => drawn.push({ layers: view.layers.mask, clear: renderer.autoClear, shown: from.children.filter((o) => o.visible) }) }
    const made = new Function('THREE', 'condensation', 'Trail', 'trail_air', 'air_scene', 'camera', 'renderer', 'jets', 'vapour_show', 'humidity', 'fa18c_points', 'body_offset', 'D2R',
      `const ownship=jets[0], scene={ fog:null }, cfg={ clouds:"none" }, CLOUDS={ none:null, deck:{ flat:1, base:100, top:700 } }, sun_dir=new THREE.Vector3(0.5,0.8,0.33), contrail_light=new THREE.Color(1,1,1), LAYER_OWN=1;
      const cloud_shadow_uniforms={ u_shadow_hour:{ value:1 } }, cloud_mat={ uniforms:{ tNoise:{ value:"noise" } } }, flight_wind=()=>({ x:3, y:0, z:-7 }), presented=st=>st.pos, frame_height=()=>900, point_of=([x,y,z])=>({ x, y, z }), jets_all=()=>jets, vapour_flight=st=>st.flight;
      let sim_time=0, crash_t=0;\n${HELD.map(lift).join('\n')}
      vapour_humid=0.95;
      return { run:dt=>{ sim_time+=dt; vapour_effects(dt); }, pass:(view,what,...rest)=>air_pass(view,1600,900,what,...rest), near:vapour_near, place:vapour_place, crash:t=>{ crash_t=t; }, light:vapour_light,
        clouds:(name,hour)=>{ cfg.clouds=name; cloud_shadow_uniforms.u_shadow_hour.value=hour; } };`)(
      THREE, condensation, Trail, air, scene, camera, renderer, jets, vapour, humidity, { points: POINTS },
      (st: Stand, x: number, y: number, z: number, out: THREE.Vector3) => out.set(st.pos.x + x, st.pos.y + y, st.pos.z + z), D2R)
    return { ...made, scene, camera, jets, drawn }
  }

  it('is drawn for the pilot, the bandit and every remote, each by its own flight, and for no tanker', () => {
    const [own, bandit, remote, tanker] = [stand(pull), stand(cruise), stand(fast), stand(fast, { tanker: true })], w = engine([own, bandit, remote, tanker])
    w.run(1 / 60)
    expect(own.vapour.drawn).toEqual(['lex', 'wing'])
    expect([own.vapour.shows.ropes, own.vapour.shows.volume]).toEqual([true, true])
    expect(bandit.vapour.drawn).toEqual([])
    expect([bandit.vapour.shows.ropes, bandit.vapour.shows.volume]).toEqual([false, false])
    expect(remote.vapour.drawn).toEqual(['collar', 'canopy', 'wing'])
    expect(remote.vapour.shows).toEqual({ volume: true, ropes: false })
    expect(tanker.vapour).toBeNull()
    expect(own.vapour.rows[5].z).toBeGreaterThan(0) // the starboard rope's rows left to read
  })

  it('is hidden on a jet that is not flying, and let go of with one that has left', () => {
    const own = stand(pull), other = stand(fast), w = engine([own, other])
    w.run(1 / 60)
    const { volume, cores } = other.vapour
    other.group.visible = false; w.crash(1); w.run(1 / 60)
    for (const st of [own, other]) expect([st.vapour.drawn, st.vapour.shows]).toEqual([[], { volume: false, ropes: false }])
    w.jets.pop(); w.run(1 / 60)
    expect([volume, ...cores].map((o) => o.parent)).toEqual([null, null, null])
    expect(other.vapour).toBeNull()
  })

  it('stands the shock further aft, and deepens and widens the cloud, nearer Mach 1', () => {
    const own = stand({ ...fast, mach: 0.94 }), w = engine([own])
    w.run(1 / 60)
    const cone = own.vapour.haze.uniforms.uCone.value as THREE.Vector3, early = cone.clone()
    own.flight = { ...fast, mach: 0.99 }; w.run(1 / 60)
    expect(cone.x).toBeLessThan(early.x - 1)
    expect(cone.y).toBeGreaterThan(early.y)
    expect(cone.z).toBeGreaterThan(early.z)
  })

  it('leaves a line off each wingtip and flap edge in the air, which ends when the lift does', () => {
    const own = stand(slow), w = engine([own])
    for (let k = 0; k < 60; k++) { own.pos.x += own.velx / 60; w.run(1 / 60) }
    const { tips, flaps } = own.trails!
    for (const line of [tips, flaps]) { expect(line.marks).toBeGreaterThan(25); expect([line.mark().wind.x, line.mark().wind.z]).toEqual([3, -7]) }
    expect(tips.mark().half.z).toBeCloseTo(VAPOUR.tip[2], 6)
    expect(tips.mark().middle.x - own.pos.x).toBeCloseTo(VAPOUR.tip[0], 3)
    own.flight = cruise; w.run(1 / 60)
    expect([tips.open, tips.mark().port]).toEqual([false, 0])
    const laid = tips.marks; w.run(1); expect(tips.marks).toBe(laid)
  })

  it("lays the ropes along the path a turning jet has flown: how it turns for each metre is read from its airframe", () => {
    const own = stand(pull), w = engine([own]), rate = 0.35 // radians a second, nose up
    for (let k = 1; k <= 120; k++) { own.group.quaternion.setFromAxisAngle(new THREE.Vector3(0, 0, 1), (rate * k) / 60); w.run(1 / 60) }
    expect(own.vapour.turn.pitch).toBeCloseTo(rate / 200, 5)
    expect(own.vapour.turn.yaw).toBeCloseTo(0, 6)
    expect(own.vapour.turn.roll).toBeCloseTo(0, 6)
    const last = own.vapour.rows[condensation.ROWS - 1], straight = condensation.row({ ...last }, VAPOUR.lex[0] - last.x, 1, 1, Math.tan(12 * D2R), -60, { x: VAPOUR.lex[0], y: VAPOUR.lex[1], z: VAPOUR.lex[2] }, condensation.core(VAPOUR), { pitch: 0, yaw: 0, roll: 0 })
    expect(last.y).toBeGreaterThan(straight.y + 0.2)
  })

  it('flashes over the wings in a hard pull, never wholly gone and never in a step', () => {
    const flash = new Function('THREE', `${lift('vapour_flash')}\nreturn vapour_flash;`)(THREE) as (time: number, phase: number) => number
    const seen = Array.from({ length: 3000 }, (_, k) => flash(k / 60, 1))
    expect(Math.min(...seen)).toBeGreaterThanOrEqual(0.3)
    expect(Math.min(...seen)).toBeLessThan(0.4)
    expect(Math.max(...seen)).toBeGreaterThan(0.95)
    for (let k = 1; k < seen.length; k++) expect(Math.abs(seen[k] - seen[k - 1])).toBeLessThan(0.25)
  })

  it('is as grey as the day under a deck, and black there at night', () => {
    const w = engine([stand(cruise)]), level = (y?: number) => w.light(y).r
    expect(level(300)).toBe(1)
    w.clouds('deck', 1)
    expect([level(800), +level(50).toFixed(2)]).toEqual([1, 0.62])
    expect(level(650)).toBeGreaterThan(level(400))
    w.clouds('deck', 0.054)
    expect(level(50)).toBeLessThan(0.003) // times the night's own 0.27: nothing on any screen
    expect(level(800)).toBe(1)
  })

  it("wears its own aircraft's points, and one whose points name no canopy or wing leaves its lines alone", () => {
    const w = engine([stand(cruise)])
    const whole = w.place(POINTS, { weight: 1, area: 1 })!, light = w.place({ ...POINTS, vapour: { tip: [0, 1, 5] } }, {})!
    expect([whole.at, light.at, light.tip, light.flap]).toEqual([VAPOUR, null, { x: 0, y: 1, z: 5 }, null])
    expect(w.place({ ...POINTS, vapour: undefined }, {})).toBeNull()
  })

  describe('the pass that draws it', () => {
    function flown() {
      const own = stand(fast), other = stand(pull), w = engine([own, other])
      other.pos.y = 320; other.group.position.set(0, 320, 0); own.group.position.set(0, 300, 0)
      for (const st of [own, other]) st.group.updateMatrixWorld()
      for (let k = 0; k < 6; k++) w.run(1 / 60)
      return { own, other, w }
    }
    const EVERY = { trails: true, others: true, own: true }

    it('shows what is asked for and nothing else, where its jet stands, on the view as it is', () => {
      const { own, other, w } = flown()
      w.camera.layers.enable(1); const mask = w.camera.layers.mask
      w.pass(w.camera, EVERY); w.pass(w.camera, { own: true }); w.pass(w.camera, { trails: true, others: true })
      const line = other.trails!.tips.mesh, [all, mine, rest] = w.drawn.map((d) => new Set(d.shown))
      expect(all).toEqual(new Set([own.vapour.volume, other.vapour.volume, ...other.vapour.cores, line]))
      expect(mine).toEqual(new Set([own.vapour.volume]))
      expect(rest).toEqual(new Set([other.vapour.volume, ...other.vapour.cores, line]))
      expect(w.drawn.every((d) => d.layers === 1 && !d.clear)).toBe(true)
      expect(w.camera.layers.mask).toBe(mask)
      expect(other.vapour.volume.matrixWorld.elements[13]).toBe(320)
    })

    it('draws nothing at all where there is nothing to show', () => {
      const w = engine([stand(cruise)]); w.run(1 / 60); w.pass(w.camera, EVERY)
      expect(w.drawn).toEqual([])
    })

    it("holds it to the view's own surfaces and clouds", () => {
      const { w } = flown(), seen = { depthTexture: 'depth' }
      w.pass(w.camera, EVERY, seen, { through: 'through', stands: 'stands' }, true)
      expect([air.tSurface.value, air.uSurface.value.toArray(), air.uBare.value]).toEqual(['depth', [1 / 1600, 1 / 900, 3, 130000], 1])
      expect([air.tVeil.value, air.tVeiled.value, air.uVeil.value.toArray()]).toEqual(['through', 'stands', [1 / 1600, 1 / 900, 1]])
      w.clouds('deck', 1); w.pass(w.camera, EVERY, seen, { through: 'through', stands: 'stands' }, true)
      expect(air.uVeil.value.z).toBe(4) // a deck hides what is close sooner
      w.pass(w.camera, EVERY)
      expect([air.tSurface.value, air.uSurface.value.toArray(), air.uBare.value, air.tVeil.value, air.uVeil.value.z]).toEqual([null, [0, 0, 0, 0], 0, null, 0])
    })

    it('has the depth of the jets it stands on drawn for it under a clear sky, while it is near and ahead', () => {
      const { own, other, w } = flown(), near = () => w.near()
      w.camera.layers.enable(1)
      expect(near()).toEqual([own.group, other.group])
      w.camera.layers.disable(1); expect(near()).toEqual([other.group]) // the cockpit view's world pass draws no jet of the pilot's
      const away = (st: Stand, z: number) => { st.group.position.z = z; st.group.updateMatrixWorld() }
      away(other, -200); expect(near()).toEqual([]) // a sheet's steps are smaller than a cloud's
      w.camera.layers.enable(1)
      away(own, -200); expect(near()).toEqual([own.group])
      away(own, -450); expect(near()).toEqual([])
      away(own, 80); expect(near()).toEqual([])
    })
  })

  it("comes over each view's clouds: after they are laid in the frame, over the pilot's own jet, and in the mirrors", () => {
    const frame = lift('render_frame'), order = (...parts: string[]) => { let at = -1; for (const p of parts) { const next = frame.indexOf(p, at + 1); expect(next, p).toBeGreaterThan(at); at = next } }
    order('renderer.render(comp_scene,fs_cam)', 'air_pass(camera,rt.width,rt.height,{ trails:true, others:true, own:!pit },rt,', 'renderer.render(scene,camera); frame_size(_buf); air_pass(camera,_buf.x,_buf.y,{ trails:true, others:true, own:!pit },vapour_seen);', 'renderer.render(scene,cockpit_cam)', 'air_pass(cockpit_cam,_buf.x,_buf.y,{ own:true })')
    expect(source.match(/air_pass\((?:cam|mirror\.camera),MIRROR_WIDTH,MIRROR_HEIGHT,\{ trails:true, others:true \}/g)).toHaveLength(2)
  })
})

describe('the engine', () => {
  it("draws every jet's vapour in the shared frame, the replay's included", () => {
    expect(source).toMatch(
      /\tcontrail_effects\(\);[^\n]*\n\tif\(presenting\) vapour_effects\(framed\);/
    )
  })

  it("draws a replay's jets from their recorded alpha, g and Mach", () => {
    expect(source).toMatch(
      /st\.aoa=n\("AOA",NaN\); st\.gload=n\("G",NaN\); st\.mach=n\("Mach",NaN\);/
    )
  })

  it("lays every remote's wake in the pilot's core from its pose", () => {
    expect(source).toMatch(
      /if\(pose\.alive\) wakes\.push\(\{ slot, position:pose\.position, attitude:pose\.attitude, velocity:\[st\.velx,st\.vely,st\.velz\], g:pose\.g\|\|1 \}\);/
    )
    expect(source).toMatch(
      /\tflight_wake_shed\(wakes\);\n\tfor\(const slot of \[\.\.\.remotes\.keys\(\)\]\) if\(!seen\.has\(slot\)\) remote_drop\(slot\);/
    )
  })
})

describe("the puffs' shader", () => {
  // make_points as the engine runs it; THREE's own points shaders stand in
  // for the renderer, which hands the hook its shaders before expanding any
  // #include.
  const make_points = new Function(
    'THREE',
    'scene',
    'attenuate',
    `${lift('make_points')}\nreturn make_points;`
  )(THREE, { add: () => {} }, (material: THREE.PointsMaterial) => material) as (
    max: number,
    size: number,
    additive: boolean,
    tex: null,
    sized: boolean
  ) => THREE.Points
  const stock = THREE.ShaderLib.points
  function compile(vertex = stock.vertexShader, fragment = stock.fragmentShader) {
    const shader = { vertexShader: vertex, fragmentShader: fragment }
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    try {
      const material = make_points(4, 1, false, null, true).material as THREE.PointsMaterial
      material.onBeforeCompile(shader as never, null as never)
      return { shader, warnings: warn.mock.calls.map((call) => String(call[0])) }
    } finally {
      warn.mockRestore()
    }
  }

  it('turns each puff by its spin, and still grows and fades it, warning of nothing', () => {
    const { shader, warnings } = compile()
    expect(shader.fragmentShader).not.toContain('#include <map_particle_fragment>')
    expect(shader.fragmentShader).toContain(
      'pc=mat2(cs,-sn,sn,cs)*pc; vec2 uv=(uvTransform*vec3(pc+0.5,1)).xy;'
    )
    expect(shader.fragmentShader).not.toContain('gl_PointCoord.x, 1.0 - gl_PointCoord.y')
    expect(shader.fragmentShader).toContain('diffuseColor *= texture2D( map, uv );') // the texture is read through the turned uv
    expect(shader.vertexShader).toContain('gl_PointSize = size * grow;')
    expect(shader.fragmentShader).toContain('opacity * vFade')
    expect(warnings).toEqual([])
  })

  it('names only the effect it lost when a token moves', () => {
    const vertex = stock.vertexShader,
      fragment = stock.fragmentShader
    expect(compile(vertex.replace('gl_PointSize = size;', 'gl_PointSize = size ;')).warnings).toEqual([
      expect.stringMatching(/sized-particle growth OFF$/),
    ])
    const faded = fragment.replace(
      'vec4 diffuseColor = vec4( diffuse, opacity );',
      'vec4 diffuseColor = vec4(diffuse, opacity);'
    )
    expect(compile(vertex, faded).warnings).toEqual([expect.stringMatching(/sized-particle fade OFF$/)])
    const moved = fragment.replace('#include <map_particle_fragment>', '#include <map_particle_moved>')
    expect(compile(vertex, moved).warnings).toEqual([expect.stringMatching(/sized-particle spin OFF$/)])
  })
})
