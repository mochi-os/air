// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { opens } from './airframes'
import { section } from './section'

// The gun's signature: a strobing tongue of flame at the port on frames a
// round leaves, a warm light on the nose, a gas streak riding the skin back
// over the canopy that fills in a tenth of a second and thins for a third,
// and one puff a round left in the air behind. The trigger the flight core
// sees for its recoil is the same answer fire_gun acts on, and follows the
// magazine. engine.ts cannot be imported (WebGL at module scope), so the
// functions are lifted out of the source and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')

// lift cuts one top-level function out of the source: from its head to the
// next line that starts at column 0 (the bodies are tab-indented).
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

// A seeded generator in Math.random's place, so the flicker and the spread
// are the same run to run.
function seeded(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

interface Rig {
  gas: number
  flash: { visible: boolean; scale: { x: number; y: number; z: number; set(x: number, y: number, z: number): void }; rotation: { x: number } }
  flame: { visible: boolean }
  bloom: { visible: boolean }
  plume: { visible: boolean; material: { opacity: number } }
  light: { intensity: number } | null
}
interface Jet {
  burst: number
  gun: Rig | null
}

function rig(light = true): Rig {
  return {
    gas: 0,
    flash: { visible: false, scale: { x: 1, y: 1, z: 1, set(x, y, z) { this.x = x; this.y = y; this.z = z } }, rotation: { x: 0 } },
    flame: { visible: true },
    bloom: { visible: false },
    plume: { visible: false, material: { opacity: 0 } },
    light: light ? { intensity: 0 } : null,
  }
}
const jet = (rigged = true, light = true): Jet => ({ burst: 0, gun: rigged ? rig(light) : null })

// effects builds gun_effects over stand-in jets: gun_rig hands back the jet's
// own rig (null for one whose model is not measured yet).
function effects(ownship: Jet, bandit: Jet, remotes: Map<number, Jet>) {
  const streaks = { offset: { x: 0 } }, blooms: number[] = [], cfg = { view: 'chase' }
  const run = new Function('gas_streaks', 'ownship', 'bandit', 'remotes', 'gun_rig', 'cfg', 'gun_port', 'fires', `const jets_all=()=>[...new Set([ownship,bandit,...remotes.values()])], gun_layers=()=>{};\n${lift('gun_effects')}\nreturn gun_effects;`)(
    streaks, ownship, bandit, remotes, (st: Jet) => st.gun, cfg, (st: Jet) => ({ x: st === ownship ? 1 : 2, y: 0, z: 0 }), { once: (x: number) => blooms.push(x) }) as (dt: number) => void
  return { run, streaks, blooms, cfg }
}
const dt = 1 / 60

describe('the muzzle flash, nose light and gas streak', () => {
  afterEach(() => vi.restoreAllMocks())

  it('stay dark and clear while the trigger is up', () => {
    const own = jet()
    const { run } = effects(own, jet(), new Map())
    for (let frame = 0; frame < 100; frame++) run(dt)
    expect(own.gun!.flash.visible).toBe(false)
    expect(own.gun!.gas).toBe(0)
    expect(own.gun!.plume.visible).toBe(false)
    expect(own.gun!.light!.intensity).toBe(0)
  })

  it('strobe the flame on most firing frames, light the nose with it, and fill the gas within a tenth of a second', () => {
    vi.spyOn(Math, 'random').mockImplementation(seeded(3))
    const own = jet()
    const { run } = effects(own, jet(), new Map())
    let lit = 0
    const sizes = new Set<number>()
    for (let frame = 0; frame < 200; frame++) {
      own.burst = 2
      run(dt)
      expect(own.burst).toBe(0) // consumed
      if (own.gun!.flash.visible) {
        lit++
        sizes.add(own.gun!.flash.scale.y)
        expect(own.gun!.flash.scale.x).not.toBe(own.gun!.flash.scale.y) // stretched and widened independently
        expect(own.gun!.light!.intensity).toBeGreaterThan(0)
      } else {
        expect(own.gun!.light!.intensity).toBe(0)
      }
      if (frame === 9) expect(own.gun!.gas).toBeGreaterThanOrEqual(0.9) // 0.15 s in
      expect(own.gun!.plume.material.opacity).toBeCloseTo(0.55 * own.gun!.gas, 6)
    }
    expect(lit).toBeGreaterThan(140) // most frames
    expect(lit).toBeLessThan(190) // not every frame: it strobes
    expect(sizes.size).toBeGreaterThan(20) // resized every lit frame
    expect(own.gun!.gas).toBe(1)
    expect(own.gun!.plume.visible).toBe(true)
  })

  it('thins the gas for a third of a second after the last round', () => {
    const own = jet()
    const { run } = effects(own, jet(), new Map())
    for (let frame = 0; frame < 30; frame++) { own.burst = 2; run(dt) }
    expect(own.gun!.gas).toBe(1)
    for (let frame = 0; frame < 12; frame++) run(dt) // 0.2 s
    expect(own.gun!.gas).toBeGreaterThan(0.2)
    expect(own.gun!.plume.visible).toBe(true)
    for (let frame = 0; frame < 28; frame++) run(dt) // 0.67 s in all
    expect(own.gun!.gas).toBeLessThan(0.02)
    expect(own.gun!.plume.visible).toBe(false)
    expect(own.gun!.flash.visible).toBe(false)
  })

  it('drives every jet in the match once a frame, the ownship, the bandit and the remotes, and skips one whose model is not measured', () => {
    vi.spyOn(Math, 'random').mockImplementation(seeded(5))
    const own = jet()
    const bandit = jet(true, false)
    const other = jet(true, false)
    const bare = jet(false)
    const remotes = new Map<number, Jet>([[1, bandit], [2, other], [3, bare]]) // the bandit also stands in as a remote
    const { run } = effects(own, bandit, remotes)
    bandit.burst = 3
    bare.burst = 3
    run(0.05)
    expect(bandit.gun!.gas).toBeCloseTo(0.5, 6) // once, not twice: dt/0.1 per frame
    expect(bandit.burst).toBe(0)
    expect(bare.burst).toBe(0)
    expect(own.gun!.gas).toBe(0)
    expect(other.gun!.gas).toBe(0)
    let lit = 0
    for (let frame = 0; frame < 20; frame++) { other.burst = 2; run(dt); if (other.gun!.flash.visible) lit++ }
    expect(lit).toBeGreaterThan(10)
    expect(own.gun!.flash.visible).toBe(false)
  })

  it('blooms over the clouds, and from its own seat over the nose instead', () => {
    vi.spyOn(Math, 'random').mockImplementation(() => 0.5)
    const own = jet(), bandit = jet(true, false)
    const { run, blooms, cfg } = effects(own, bandit, new Map())
    own.burst = bandit.burst = 2
    run(dt)
    expect([blooms, own.gun!.bloom.visible, bandit.gun!.bloom.visible]).toEqual([[1, 2], false, false])
    cfg.view = 'cockpit'
    own.burst = bandit.burst = 2
    run(dt)
    expect([blooms, own.gun!.bloom.visible, bandit.gun!.bloom.visible]).toEqual([[1, 2, 2], true, false])
    expect([own.gun!.flame.visible, bandit.gun!.flame.visible]).toEqual([false, true]) // end-on, the flame is a disc with a hard rim
  })

  it('runs the streaks aft', () => {
    const { run, streaks } = effects(jet(), jet(), new Map())
    run(0.1)
    expect(streaks.offset.x).toBeCloseTo(-0.5, 6)
  })

  it('is a flame with a hot core and a bloom facing every camera, and the nose light rides the ownship alone, above the skin', () => {
    expect(source).toMatch(/flame\.add\(new THREE\.Mesh\(flash_geo,flash_mat\),new THREE\.Mesh\(flash_core_geo,flash_core_mat\)\); flash\.add\(flame,bloom\);/)
    expect(source).toMatch(/bloom=new THREE\.Sprite\(flash_glow\), .*; bloom\.position\.x=0\.2; bloom\.scale\.set\(1\.1,1\.1,1\); bloom\.visible=false;/)
    expect(source).toMatch(/\n\tif\(st===ownship\)\{ light=new THREE\.PointLight\(0xffb060,0,5,2\); light\.position\.copy\(flash\.position\); light\.position\.y\+=0\.35; g\.add\(light\); \}/)
  })
})

describe('the gas streak over the skin', () => {
  const path = new Function(`${lift('plume_path')}\nreturn plume_path;`)() as (profile: { top: number[][] }) => { x: number; y: number; z: number; radius: number; alpha: number }[]

  it('lifts clear of the measured skin and swells aft, fading toward its tail', () => {
    const spine = path({ top: [[8, 0.1], [7.5, 0.2], [7, 0.5], [6.5, 0.9]] })
    expect(spine.map((p) => p.x)).toEqual([8, 7.5, 7, 6.5])
    expect(spine[0]).toEqual({ x: 8, y: 0.22, z: 0, radius: 0.14, alpha: 1 })
    expect(spine[3].y).toBeCloseTo(1.52, 6)
    expect(spine[3].radius).toBeCloseTo(0.69, 6)
    expect(spine[3].alpha).toBe(0) // gone at its end, which would show as a ring
    for (let i = 1; i < spine.length; i++) {
      expect(spine[i].radius).toBeGreaterThan(spine[i - 1].radius)
      expect(spine[i].alpha).toBeLessThan(spine[i - 1].alpha)
      expect(spine[i].y - spine[i].radius).toBeGreaterThan(0.1 + 0.4 * (i - 1) / 3 - 0.01) // never below the skin under it
    }
  })
})

describe('the trail behind the jet', () => {
  const flying = { velx: 200, vely: 0, velz: 0 }
  const port = { x: 1000, y: 500, z: -20 }
  interface Held { smoke: { last: number } | null; motor: { size: number; light: string } }
  const firing = (aloft = 0) => {
    const laid: { held: Held; fresh: boolean; at: number[] }[] = []
    const lay = (held: Held, _: boolean, ...at: number[]) => {
      laid.push({ held, fresh: !held.smoke, at: at.slice(0, 6) })
      held.smoke = { last: clock.now }
    }
    const clock = { now: 0 }
    const trail = new Function(
      'round_smoke', 'clock', 'trails',
      `const FLARE_TRAILS=160, grey_light='grey'; const smokes_held=new WeakMap();\n${lift('smoke_held')}\n${lift('GUN_SMOKE')}\n${lift('gun_trail').replace(/sim_time/g, 'clock.now')}\nreturn gun_trail;`
    )(lay, clock, { size: aloft }) as (st: unknown, port: unknown, fired: number, dt: number) => void
    return { trail, laid, clock }
  }

  it('is one thin grey thread from the port for as long as it fires, and a new one after a pause', () => {
    const { trail, laid, clock } = firing()
    const other = { ...flying }
    for (const [now, jet, fired] of [[0, flying, 2], [0.02, flying, 1], [0.03, flying, 0], [0.04, flying, 2], [0.05, other, 2], [1, flying, 2]] as const) {
      clock.now = now
      trail(jet, port, fired, dt)
    }
    expect(laid.map((l) => l.fresh)).toEqual([true, false, false, true, true])
    expect(laid[0].at).toEqual([1000, 500, -20, 200, 0, 0])
    expect(laid[0].held.motor.light).toBe('grey')
    expect(laid[0].held.motor.size).toBeLessThan(0.5)
  })

  it('is not begun with as many trails in the air as there may be', () => {
    const { trail, laid } = firing(160)
    trail(flying, port, 3, dt)
    expect(laid).toEqual([])
  })
})

describe('the port', () => {
  const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8'))
  const station = (fleet: object, st: object) =>
    new Function('fleet', 'fa18c_points', 'fleet_exterior', `const jet_kind=(kind)=>kind||'fa18c';\n${lift('point_of')}\n${lift('MUZZLE')}\n${lift('muzzle_at')}\n${lift('gun_station')}\nreturn gun_station;`)(fleet, points, EXTERIOR)(st) as { x: number; y: number; z: number }
  const EXTERIOR = { other: { muzzle: { x: 3, y: 0.5, z: 1.2 } }, unarmed: { muzzle: null } } // another aircraft's points file loaded, and one's without a gun

  // The model is hung in its true frame, so the points file's muzzle is where the port is drawn, the server's
  // rounds leave and the HUD's gun cross is laid from, before the mesh is measured and on a jet without it.
  it('is where the model was measured, and the points file\'s muzzle until it is', () => {
    const measured = { x: 8.1, y: -0.3, z: 0 }
    const fleet = { fa18c: { profile: { port: measured } }, bare: { profile: null } }
    const [x, y, z] = points.points.gun.muzzle
    expect(station(fleet, { group: { userData: { hasModel: 'fa18c' } } })).toBe(measured)
    expect(station(fleet, { group: { userData: { hasModel: 'bare' } } })).toEqual({ x, y, z })
    expect(station(fleet, { group: null })).toEqual({ x, y, z })
    expect(station(fleet, { aircraft: 'other', group: { userData: { hasModel: 'bare' } } }), 'its own').toBe(EXTERIOR.other.muzzle)
    expect(station(fleet, { aircraft: 'unarmed', group: null })).toEqual({ x, y, z })
    expect(x).toBeGreaterThan(8)   // the gun's port, ahead of the windscreen: not the old frame's 6.53 m
  })

  it('is measured from the mesh when the model loads, at the points file\'s muzzle aft of the radome tip', () => {
    expect(source).toMatch(/fleet\[kind\]=\{ profile:exterior_profile\(fleet_exterior\[kind\]\) \};/)
    expect(source).toMatch(/gun_profile\(x\.proto,\{ muzzle:box\.max\.x-muzzle\[0\] \}\);/)
    expect(source).toMatch(/const station=box\.max\.x-\(spec\.muzzle\|\|2\.4\), height=skin\(station\);/)
    expect(source).toMatch(/return \{ port:\{ x:station, y:height\+0\.04, z:0 \}, top, tip:box\.max\.x \};/)
  })

  // A gun on top of the nose is measured on the skin. One in a pod under the belly, off the centreline or under the
  // nose flashes at the points file's muzzle, with no gas streak over a skin it does not stand on.
  it('is on the skin for a gun on top of the nose alone, and at the muzzle for any other', () => {
    const profile = new Function('THREE', 'section', `${lift('gun_profile')}\n${lift('gun_light')}\n${lift('exterior_profile')}\nreturn exterior_profile;`)(THREE, section) as (x: object) => { port: { x: number; y: number; z: number }; top: number[][] | null; light?: { x: number; y: number; z: number } } | null
    const proto = new THREE.Group()
    proto.add(new THREE.Mesh(new THREE.BoxGeometry(16, 1, 2), new THREE.MeshBasicMaterial())) // its nose at x 8, its top at y 0.5
    const gun = (muzzle: number[], part?: string) => profile({ proto, points: { gun: { muzzle, part } }, muzzle: { x: muzzle[0], y: muzzle[1], z: muzzle[2] } })
    const nose = gun([6, 0.45, 0])!
    expect([nose.port.x, nose.port.y, nose.port.z].map((v) => +v.toFixed(6))).toEqual([6, 0.54, 0])
    expect(nose.top!.length).toBeGreaterThan(3)
    for (const [muzzle, part] of [[[1, -0.7, 0], 'pod'], [[3.5, 0.45, -1.4], undefined], [[7.8, -0.3, -0.06], undefined]] as [number[], string | undefined][]) {
      const other = gun(muzzle, part)!
      expect([other.port.x, other.port.y, other.port.z]).toEqual(muzzle)
      expect(other.top).toBeNull()
    }
    expect(profile({ proto, points: {}, muzzle: null })).toBeNull()
    // Its light stands clear of the skin: outside a gun buried in the jet, on the side it is buried least, and ahead of a pod's muzzle.
    const light = (muzzle: number[], part?: string) => { const l = gun(muzzle, part)!.light!; return [l.x, l.y, l.z].map((v) => +v.toFixed(3)) }
    expect(light([3.5, 0.3, -0.5])).toEqual([3.9, 0.85, -0.5]) // 0.2 m under the top
    expect(light([3.5, 0, 0.9])).toEqual([3.9, 0, 1.35]) // 0.1 m inside the starboard side
    expect(light([1, -0.7, 0], 'pod')).toEqual([1.4, -0.7, 0])
    expect(nose.light).toBeUndefined()
  })

  it('carries the flash and the light wherever it is, and the gas streak on the nose alone', () => {
    const fleet: Record<string, { profile: { port: object; top: number[][] | null; light?: object } }> = {
      nose: { profile: { port: { x: 8, y: 0.5, z: 0 }, top: [[8, 0.1], [7.5, 0.2], [7, 0.5], [6.5, 0.9]] } },
      pod: { profile: { port: { x: 1, y: -1.3, z: 0 }, top: null, light: { x: 1.4, y: -1.3, z: 0 } } },
    }
    const ownship = { group: new THREE.Group(), gun: null as null | { flash: THREE.Group; plume: THREE.Mesh | null; light: THREE.PointLight }, burst: 0 }
    const cfg = { view: 'chase' }
    const { rigged, effects: run } = new Function(
      'THREE', 'fleet', 'ownship', 'cfg',
      `const GUN_WITHIN=${/\bGUN_WITHIN=([\d.]+);/.exec(source)![1]}, flash_glow=undefined, flash_geo=undefined, flash_mat=undefined, flash_core_geo=undefined, flash_core_mat=undefined, flash_heart=undefined, gas_streaks={ offset:{ x:0 } }, layer_own_group=()=>{}, jets_all=()=>[ownship], LAYER_OWN=1, LAYER_PLUME=3;
       ${lift('soft')}\n${lift('gas_material')}\n${lift('gun_layers')}\n${lift('plume_path')}\n${lift('plume_geometry')}\n${lift('gun_rig')}\n${lift('gun_effects')}\nconst gun_port=()=>({ x:0, y:0, z:0 }), fires={ once(){} };\nreturn { rigged:gun_rig, effects:gun_effects };`,
    )(THREE, fleet, ownship, cfg) as { rigged: (st: object) => typeof ownship.gun; effects: (dt: number) => void }
    ownship.group.userData.hasModel = 'nose'
    const first = rigged(ownship)!
    expect(first.plume).toBeTruthy()
    expect(first.light.position.toArray()).toEqual([8, 0.85, 0])
    // Its gas is gone by the windscreen, as near the eye as its smoke is (GUN_SMOKE).
    const shader = { vertexShader: '', fragmentShader: '#include <alphamap_fragment>' }
    ;(first.plume!.material as THREE.Material).onBeforeCompile(shader as never, undefined as never)
    const [near, whole] = /smoothstep\(([\d.]+),([\d.]+),length\(vSoftLook\)\)/.exec(shader.fragmentShader)!.slice(1).map(Number), clear = Number(/\nconst GUN_SMOKE=\{[^\n]*clear:([\d.]+)/.exec(source)![1])
    expect([near, whole]).toEqual([0.2 * clear, clear])
    // Its flame and gas go over the clouds with the afterburners' flames, but from its own seat with the cockpit.
    const layers = (view: string) => { cfg.view = view; for (let frame = 0; frame < 20 && !(first.flash.visible && frame > 9); frame++) { ownship.burst = 2; run(dt) } return [...new Set([first.plume!, ...first.flash.children].map((o) => o.layers.mask))] }
    expect([layers('chase'), layers('cockpit'), layers('chase')]).toEqual([[1 << 3], [1 << 1], [1 << 3]])
    const hung = new Function('jets_all', `${lift('plumes_shown')}\nreturn plumes_shown();`) as (jets: () => object[]) => object[]
    expect(hung(() => [ownship])).toEqual([first.plume, first.flash])
    ownship.group.visible = false
    expect(hung(() => [ownship])).toEqual([])
    ownship.group.visible = true
    ownship.group.userData.hasModel = 'pod' // an aircraft swap: the old jet's rig goes with it
    const second = rigged(ownship)!
    expect(second.flash.position.toArray()).toEqual([1, -1.3, 0])
    expect(second.light.position.toArray()).toEqual([1.4, -1.3, 0])
    expect(second.plume).toBeNull()
    expect(ownship.group.children).toEqual([second.flash, second.light])
    let lit = 0
    for (let frame = 0; frame < 40; frame++) { ownship.burst = 2; run(dt); if (second.flash.visible) lit++ }
    expect(lit).toBeGreaterThan(20)
    // In the cockpit view the light of a gun behind the cockpit's wall is a twentieth of what lights the outside; that of one on top of the nose is the same in both.
    const strength = (view: string, model: string) => {
      const dice = vi.spyOn(Math, 'random').mockReturnValue(0.5)
      cfg.view = view
      ownship.group.userData.hasModel = model
      ownship.burst = 1
      run(dt)
      dice.mockRestore()
      return ownship.gun!.light.intensity
    }
    expect(['chase', 'cockpit'].map((view) => strength(view, 'pod'))).toEqual([24, 24 * 0.05])
    expect(['chase', 'cockpit'].map((view) => strength(view, 'nose'))).toEqual([24, 24])
  })

  // Single player flies the rounds in the wasm's battle from this pose; the server fires from the airframe's gun
  // position, the points file's muzzle, so the HUD's funnel and the tracers show where the rounds go.
  it('is where the single-player rounds leave, the points file\'s muzzle in the body frame', () => {
    const pose = new Function('THREE', 'fa18c_points', 'world_up', `const _body_right=new THREE.Vector3(), fleet_exterior={}, jet_kind=()=>'fa18c', cannon=(st)=>({ depression:st.depression });\n${lift('point_of')}\n${lift('MUZZLE')}\n${lift('muzzle_at')}\n${lift('battle_pose')}\nreturn battle_pose;`)(THREE, points, new THREE.Vector3(0, 1, 0)) as (st: object) => Record<'position' | 'forward' | 'up', { x: number; y: number; z: number }>
    const [x, y, z] = points.points.gun.muzzle
    const level = pose({ pos: { x: 10, y: 1000, z: -5 }, fwd: new THREE.Vector3(1, 0, 0), speed: 200 }).position
    expect(level.x).toBeCloseTo(10 + x, 9)
    expect(level.y).toBeCloseTo(1000 + y, 9)
    expect(level.z).toBeCloseTo(-5 + z, 9)
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.3, 0.8, 0.5, 'YZX')) // banked, climbing and turned
    const fwd = new THREE.Vector3(1, 0, 0).applyQuaternion(q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(q), right = new THREE.Vector3(0, 0, 1).applyQuaternion(q)
    const turned = pose({ pos: { x: 0, y: 0, z: 0 }, fwd, up, right, speed: 200 }).position
    const want = new THREE.Vector3(x, y, z).applyQuaternion(q)
    expect([turned.x, turned.y, turned.z].map((v, i) => v - want.getComponent(i)).every((d) => Math.abs(d) < 1e-9)).toBe(true)
    // and along the barrels: the nose's way, or below it by what they are set down
    const along = pose({ pos: { x: 0, y: 0, z: 0 }, fwd, up, right, speed: 200 }), lower = pose({ pos: { x: 0, y: 0, z: 0 }, fwd, up, right, speed: 200, depression: 0.041 })
    const vector = (v: { x: number; y: number; z: number }) => new THREE.Vector3(v.x, v.y, v.z)
    expect(vector(along.forward).distanceTo(fwd) + vector(along.up).distanceTo(up)).toBeLessThan(1e-12)
    expect([vector(lower.forward).angleTo(fwd), vector(lower.forward).dot(up), vector(lower.forward).dot(right), vector(lower.up).dot(vector(lower.forward))].every((v, i) => Math.abs(v - [0.041, -Math.sin(0.041), 0, 0][i]) < 1e-9)).toBe(true)
  })

  it('is where the tracers leave, the trail starts and the burst is recorded for the rig', () => {
    expect(source).toMatch(/const k=pool_spawn\(tracers\); if\(k<0\) break; const sp=gun_port\(st\);/)
    expect(source).toMatch(/\n\tspend\(fired\);\n\tst\.burst=\(st\.burst\|\|0\)\+fired; if\(fired>0\) gun_trail\(st,gun_port\(st\),fired,dt\);/)
    // The flash and gas for the burst run in the same frame, first thing in the shared visuals.
    expect(source).toMatch(/battle_volley\(0,battle_pose\(ownship\),fired,battle_tick,STRIKE\); \} \}\n\tvisuals\(dt\);/)
    expect(source).toMatch(/function visuals\(dt\)\{\n\tif\(presenting\) gun_effects\(framed\);/)
  })
})

describe('the trigger the core sees', () => {
  const trigger = (input: object, hold: boolean, ownship: object) =>
    new Function('input', 'weapons_hold', 'ownship', `const crash_t = 0, mission_done = false;\n${lift('lost')}\n${lift('trigger_own')}\nreturn trigger_own();`)(input, hold, ownship) as boolean
  const armed = { launching: false, gear: 1, rounds: 578 }

  it('is the button, with the weapons free, the gear up and rounds in the drum', () => {
    expect(trigger({ guns: true }, false, armed)).toBe(true)
    expect(trigger({ guns: false }, false, armed)).toBe(false)
    expect(trigger({ guns: true }, true, armed)).toBe(false)
    expect(trigger({ guns: true }, false, { ...armed, launching: true })).toBe(false)
    expect(trigger({ guns: true }, false, { ...armed, gear: 0.5 })).toBe(false)
    expect(trigger({ guns: true }, false, { ...armed, rounds: 0 })).toBe(false)
    expect(trigger({ guns: true }, false, { launching: false, gear: 1 })).toBe(false)
  })

  it('reaches the flight core in the controls sample, as flag bit 1024', () => {
    expect(source).toMatch(/starboard:secured\[1\]\|\|!!station_work\?\.stop, crank:cranking\(\)\|\|\(station_work\?\.crank\?\"port\":undefined\), mixture:station_work\?\.mixture\?\?undefined, straight:cfg\.turning===false&&propelled\(ownship\.aircraft\), fire:trigger_own\(\), steering, sequence:\+\+control_sequence \}/)
    // The trigger is read once into `pull` and used twice: the gun needs it,
    // and so does the burst boundary that resets the recorded near miss. It
    // must be the SAME read — `fired>0` is not a burst boundary, because at
    // 100 rounds/s a frame faster than 100 Hz often emits no whole round.
    expect(source).toMatch(/const pull=trigger_own\(\)/)
    expect(source).toMatch(/fire_gun\(ownship,MULTIPLAYER\?null:bandit,"own",dt,pull\)/)
    expect(bridge).toMatch(/\n {2}fire: boolean/)
    expect(bridge).toMatch(/\(controls\.starboard \? 512 : 0\) \|\n {4}\(controls\.fire \? 1024 : 0\) \|\n/) // ENG CRANK's two bits follow it (#133)
  })

  it("mirrors the bandit's belt into its core each frame", () => {
    expect(source).toMatch(/const one=bandit_step\(bandit\.rounds\|0\); if\(!one\) break;/)
    expect(bridge).toMatch(/export function bandit_step\(rounds: number\)/)
    expect(bridge).toMatch(/core\.bandit_step\(bandit_bytes, rounds\)/)
  })
})

describe('the BVR joust start', () => {
  // bvr_opening, joust_heading, joust_place and joust_drawn lifted with the
  // core's draw stubbed: the draw itself is Go (air.Draw), tested beside the
  // world server's spawn.
  type Opening = { altitude: [number, number]; speed: [number, number]; flank: [number, number]; apart: number; bearing?: number; pending?: boolean; drawn?: boolean }
  type Vec = { x: number; y: number; z: number }
  type Jet = { pos: Vec; fwd: Vec; speed: number; aircraft?: string }
  type Joust = {
    asked: [number, number][]
    sides: [string, boolean][]
    bvr_opening(): Opening
    joust_heading(side: number, draw: number): Vec
    joust_place(): void
    joust_drawn(): void
    set(o: Opening | null, side?: number): void
    draw(o: Opening | null): void
    derive(n: number): void
    start(): Opening | null
    ownship: Jet
    bandit: Jet
  }
  function start(search: string, drawn: Opening | null, multiplayer = false, block: typeof opens = opens) {
    return new Function(
      'THREE',
      'drawn',
      'MULTIPLAYER',
      'opens',
      `const DEV_MODE=true, NM=1852, location={ search:${JSON.stringify(search)} }, world_up=new THREE.Vector3(0,1,0);
       const asked=[], sides=[]; const joust_opening=(seed,aircraft,developer)=>{ asked.push(seed); sides.push([aircraft,developer]); return drawn; }, own_aircraft=()=>'j15t', ships_layout=()=>['match',true];
       let separation=111000; const bvr_separation=()=>separation; let joust_start=null, joust_side=1;
       const jet=()=>({ pos:new THREE.Vector3(), fwd:new THREE.Vector3(), q:new THREE.Quaternion(), vel_dir:new THREE.Vector3(), speed:0 });
       const ownship=jet(), bandit=jet();
       ${lift('bvr_opening')} ${lift('joust_end')} ${lift('joust_heading')} ${lift('joust_place')} ${lift('joust_drawn')}
       return { asked, sides, bvr_opening, joust_heading, joust_place, joust_drawn, ownship, bandit,
         set:(o,side=1)=>{ joust_start=o; joust_side=side; }, draw:(o)=>{ drawn=o; }, derive:(n)=>{ separation=n; }, start:()=>joust_start };`
    )(THREE, drawn, multiplayer, block) as Joust
  }
  const drawn: Opening = { altitude: [9000, 5000], speed: [250, 270], flank: [Math.PI / 6, -Math.PI / 12], apart: 120000 }
  const head: Opening = { altitude: [6096, 6096], speed: [272, 272], flank: [0, 0], apart: 111000, bearing: 0 }

  it('draws each joust from a fresh seed', () => {
    const s = start('', drawn)
    expect(s.bvr_opening()).toEqual({ ...drawn, drawn: true })
    expect(s.bvr_opening()).toEqual({ ...drawn, drawn: true })
    expect(s.asked.length).toBe(2)
    expect(s.asked[0]).not.toBe(s.asked[1])
    expect(s.sides).toEqual([['j15t', true], ['j15t', true]]) // the core keeps the start clear of the other side's destroyers, of those that sail
  })
  it('pins the classic head-on start with &opening=head, and falls back to it pending before the core boots', () => {
    expect(start('?opening=head', drawn).bvr_opening()).toEqual(head)
    expect(start('', null).bvr_opening()).toEqual({ ...head, pending: true })
  })
  it('draws the pinned head-on start again once the core derives its separation, never flying the stand-in figure', () => {
    const s = start('?opening=head', drawn)
    s.derive(0) // the core has not booted: no separation yet
    s.set(s.bvr_opening())
    expect(s.start()).toEqual({ ...head, apart: 91700, pending: true })
    s.joust_place()
    s.derive(111000) // the core is up
    s.joust_drawn()
    expect(s.start()).toEqual(head)
    expect([s.ownship.pos.x, s.bandit.pos.x]).toEqual([-55500, 55500])
    expect(s.asked).toEqual([]) // the pinned start is never drawn from a seed
  })
  // Each jet draws its own flank (#319): both turned the same way by the same
  // angle, the pilot knew where the bandit would be before he looked.
  it('turns each end its own flank off the line', () => {
    const s = start('', drawn)
    s.set(drawn)
    const east = s.joust_heading(1, 0), west = s.joust_heading(-1, 1)
    expect(east.x).toBeCloseTo(Math.cos(Math.PI / 6), 9)
    expect(east.z).toBeCloseTo(Math.sin(Math.PI / 6), 9)
    expect(west.x).toBeCloseTo(-Math.cos(-Math.PI / 12), 9) // toward the other end, turned its own 15 degrees the other way
    expect(west.z).toBeCloseTo(-Math.sin(-Math.PI / 12), 9)
    s.set(null)
    const merge = s.joust_heading(-1, 1) // the merge: nose to nose along the line
    expect([merge.x, merge.y, merge.z + 0]).toEqual([-1, 0, 0])
  })
  it('places the pilot on the first block, speed and flank and the bandit on the second, apart along the line', () => {
    const s = start('', drawn)
    s.set(drawn, -1)
    s.joust_place()
    expect([s.ownship.pos.x, s.ownship.pos.y, s.ownship.pos.z].map((v) => v + 0)).toEqual([60000, 9000, 0]) // + 0: the line's z, sin 0 times a side, is -0 at one end
    expect([s.bandit.pos.x, s.bandit.pos.y, s.bandit.pos.z].map((v) => v + 0)).toEqual([-60000, 5000, 0])
    expect(s.ownship.fwd.x).toBeCloseTo(-Math.cos(Math.PI / 6), 9) // the pilot on the first draw's flank and speed
    expect(s.ownship.fwd.z).toBeCloseTo(-Math.sin(Math.PI / 6), 9)
    expect(s.bandit.fwd.x).toBeCloseTo(Math.cos(-Math.PI / 12), 9) // the bandit on the second's
    expect(s.bandit.fwd.z).toBeCloseTo(Math.sin(-Math.PI / 12), 9)
    expect([s.ownship.speed, s.bandit.speed]).toEqual([250, 270])
    s.set(null)
    s.joust_place() // the merge ring: 1.5 nm either side at 15,000 ft
    expect([s.ownship.pos.x, s.ownship.pos.y, s.bandit.pos.x, s.bandit.pos.y, s.ownship.speed]).toEqual([-2778, 4572, 2778, 4572, 220])
  })
  it('starts each jet no higher and no faster than its own aircraft opens', () => {
    const slow = (kind: string | undefined, altitude: number, speed: number) => (kind === 'slow' ? { altitude: Math.min(altitude, 3000), speed: Math.min(speed, 60) } : { altitude, speed })
    const s = start('', drawn, false, slow)
    s.bandit.aircraft = 'slow'
    s.set(drawn)
    s.joust_place()
    expect([s.ownship.pos.y, s.ownship.speed, s.bandit.pos.y, s.bandit.speed]).toEqual([9000, 250, 3000, 60])
    s.set(null)
    s.joust_place()
    expect([s.ownship.pos.y, s.ownship.speed, s.bandit.pos.y, s.bandit.speed]).toEqual([4572, 220, 3000, 60])
  })
  // The pilot's end of a single-player BVR joust is the one nearer his
  // carrier (#250): the bandit started 11-16 nm from the boat in two of three
  // recorded fights. The core draws the line with that end first (world's
  // round/opening_test.go holds which it is), the end along the bearing. A
  // dogfight joust and a match keep the coin toss.
  it("starts the pilot at the core's first end in a single-player BVR joust, and tosses for it otherwise", () => {
    const end = (bvr: boolean, multiplayer = false, toss = 0.9, joust_start: object | null = { ...drawn, drawn: true }): number =>
      new Function('bvr', 'MULTIPLAYER', 'Math', 'joust_start', `${lift('joust_end')}
        return joust_end(bvr);`)(bvr, multiplayer, { random: () => toss }, joust_start)
    const s = start('', drawn)
    s.set({ ...drawn, bearing: 0.7 }, end(true))
    s.joust_place()
    expect(s.ownship.pos.x).toBeCloseTo(60000 * Math.cos(0.7), 6)
    expect(s.ownship.pos.z).toBeCloseTo(60000 * Math.sin(0.7), 6)
    expect([end(true), end(true, false, 0.1)]).toEqual([-1, -1]) // whatever the toss
    expect([end(true, false, 0.9, head), end(true, false, 0.1, head)]).toEqual([1, 1]) // the pinned line has him at its west end
    expect([end(false), end(false, false, 0.1)]).toEqual([-1, 1]) // a dogfight joust tosses
    expect([end(true, true), end(true, true, 0.1)]).toEqual([-1, 1]) // so does a match
    expect(lift('reset_ownship')).toContain('joust_start=bvr?bvr_opening():null; joust_side=joust_end(bvr);') // the start first: the end is picked along its line
  })
  // The line between the ends lies at the drawn bearing (#295): on one fixed
  // east-west line a single-player bandit always began due east of the pilot.
  it('lays a BVR joust along the drawn bearing, and the merge east-west', () => {
    const north = { ...drawn, bearing: Math.PI / 2 } // the line along +z
    const s = start('', north)
    s.set(north, 1)
    s.joust_place()
    expect(s.ownship.pos.x).toBeCloseTo(0, 6)
    expect(s.ownship.pos.z).toBeCloseTo(-60000, 6)
    expect(s.bandit.pos.x).toBeCloseTo(0, 6)
    expect(s.bandit.pos.z).toBeCloseTo(60000, 6)
    const heading = s.joust_heading(1, 0) // along the bearing, turned the pilot's flank
    expect(heading.x).toBeCloseTo(Math.cos(Math.PI / 2 + Math.PI / 6), 9)
    expect(heading.z).toBeCloseTo(Math.sin(Math.PI / 2 + Math.PI / 6), 9)
    s.set(null)
    s.joust_place() // the merge keeps its fixed east-west line, where the sun's place is fair
    expect([s.ownship.pos.x, s.ownship.pos.z, s.bandit.pos.x, s.bandit.pos.z].map((v) => v + 0)).toEqual([-2778, 0, 2778, 0])
  })
  it('draws the start the spawn could not once the core binds, and places both ends on it', () => {
    const s = start('', null)
    s.set(s.bvr_opening())
    s.joust_place()
    s.draw(drawn) // the core is up
    s.joust_drawn()
    expect(s.start()).toEqual({ ...drawn, drawn: true })
    expect([s.ownship.pos.x, s.ownship.pos.y, s.bandit.pos.x, s.bandit.pos.y]).toEqual([60000, 9000, -60000, 5000])
    const asked = s.asked.length
    s.joust_drawn() // drawn once: a start the core drew stands
    expect(s.asked.length).toBe(asked)
    const pinned = start('?opening=head', drawn)
    pinned.set(pinned.bvr_opening())
    pinned.joust_drawn()
    expect(pinned.start()).toEqual(head)
    const match = start('', drawn, true) // multiplayer: the world server placed the pair
    match.set({ ...head, pending: true })
    match.joust_drawn()
    expect(match.asked).toEqual([])
  })
  it('spawns a joust on joust_place, and draws a pending start before the core flies the spawn', () => {
    expect(lift('reset_ownship')).toContain('joust_start=bvr?bvr_opening():null; joust_side=joust_end(bvr); joust_place();')
    expect(lift('fly_player')).toContain('joust_drawn(); flight_active=true; flight_push();')
  })
})

describe('the joust hold in single player', () => {
  const merge = (start: boolean, calls = 1) =>
    new Function(
      'start',
      'calls',
      `let weapons_hold=start; let sim_time=9; let merge_events=[]; const notices=[]; const notice=(text)=>notices.push(text); const translate=(text)=>text;\n${lift('merge')}\nfor(let i=0;i<calls;i++) merge();\nreturn { hold: weapons_hold, notices, events: merge_events };`
    )(start, calls) as { hold: boolean; notices: string[]; events: string[] }

  it("opens once at the merge, with one FIGHT'S ON, and one recorded event", () => {
    expect(merge(true)).toEqual({
      hold: false,
      notices: ["FIGHT'S ON"],
      events: ['9.0|merge'],
    })
    expect(merge(true, 3)).toEqual({
      hold: false,
      notices: ["FIGHT'S ON"],
      events: ['9.0|merge'],
    })
    expect(merge(false)).toEqual({ hold: false, notices: [], events: [] })
  })

  // FIGHT'S ON is the dogfight start's hold opening: a BVR start has no hold,
  // in single player or a match, and announces nothing (the user, 2026-12-09).
  const released = (duel: string) =>
    new Function(
      'duel',
      `let weapons_hold=true; let sim_time=4; let merge_events=[]; const notices=[]; const notice=(text)=>notices.push(text); const translate=(text)=>text; const joust_duel=()=>duel;\n${lift('fight_on')}\nfight_on();\nreturn { hold: weapons_hold, notices, events: merge_events };`
    )(duel) as { hold: boolean; notices: string[]; events: string[] }

  it("announces a match's release with FIGHT'S ON at the merge, and records a BVR match's as its silent start", () => {
    expect(released('merge')).toEqual({ hold: false, notices: ["FIGHT'S ON"], events: ['4.0|merge'] })
    expect(released('bvr')).toEqual({ hold: false, notices: [], events: ['4.0|start'] })
    expect(source).toMatch(/case "fighton": fight_on\(\); break;/)
  })

  // A match's start shape is the welcome's: cfg.duel is the single player's
  // setting, which logged a spurious BVR start into a dogfight match, held
  // the weapons of a BVR match and freed a dogfight's before the merge.
  it("takes a match's start from the welcome, and leaves its start to the server's word", () => {
    const reset = lift('reset_ownship')
    expect(reset).toMatch(/\n\t\tconst bvr=joust_duel\(\)==="bvr";/)
    expect(reset).not.toContain('cfg.duel')
  })

  it("starts a single-player BVR joust weapons free with no FIGHT'S ON", () => {
    const reset = lift('reset_ownship')
    expect(reset).toContain('weapons_hold=!bvr;')
    expect(reset).toMatch(/\n\t\tif\(bvr&&!MULTIPLAYER\) merge_events\.push\(`\$\{sim_time\.toFixed\(1\)\}\|start`\); \}/)
    expect(reset).not.toContain('notice(translate("FIGHT\'S ON"))')
  })

  it("binds the bandit's brain by the same rule, and opens on its report before its rounds fly", () => {
    // The brain is told the hold when it is armed...
    expect(source).toMatch(/weapons: bandit_class\(\), hold: weapons_hold, air: weather\(\) \}\);/)
    expect(bridge).toMatch(/\n {2}hold\?: boolean/)
    // ...the bridge reads the brain's report of the merge...
    expect(bridge).toMatch(/\n {4}free: \(flags & 256\) !== 0,/)
    // ...and the client opens its own hold on it before a round of the brain's is flown.
    const loop = source.slice(source.indexOf('let step=null, pulled=false'))
    expect(loop).toMatch(/freed=freed\|\|one\.free;/)
    const opened = loop.indexOf('if(freed) merge();')
    expect(opened).toBeGreaterThan(0)
    expect(opened).toBeLessThan(loop.indexOf('launch_bandit_round(aimed,hunted);'))
    expect(opened).toBeLessThan(loop.indexOf('launch_bandit_heater();'))
    // The client's own crossing check opens it through the same door.
    expect(source).toMatch(/if\(ownBehind\|\|banditBehind\) merge\(\); \}/)
  })

  // The merge/FIGHT'S ON moment, recorded (#33 debrief): a debrief could
  // previously only infer it from geometry against the first 3/9 crossing.
  // All three places weapons go free must write the event, not just merge().
  it('records when weapons went free at all three release sites', () => {
    expect(source).toMatch(
      /notice\(translate\("FIGHT'S ON"\)\); merge_events\.push\(`\$\{sim_time\.toFixed\(1\)\}\|merge`\); \}/
    ) // merge(): an actual 3/9 crossing, SP or MP-triggered through the same function
    expect(source).toMatch(
      /if\(bvr&&!MULTIPLAYER\) merge_events\.push\(`\$\{sim_time\.toFixed\(1\)\}\|start`\); \}/
    ) // the BVR joust that never held at all
    expect(source).toMatch(
      /function fight_on\(\)\{ weapons_hold=false; if\(joust_duel\(\)==="bvr"\)\{ merge_events\.push\(`\$\{sim_time\.toFixed\(1\)\}\|start`\); return; \} notice\(translate\("FIGHT'S ON"\)\); merge_events\.push\(`\$\{sim_time\.toFixed\(1\)\}\|merge`\); \}/
    ) // MP: the server's own report of the merge, or of a BVR match's start
  })
})
