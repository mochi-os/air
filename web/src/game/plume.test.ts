import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import {
  PLUME, SHAPE, diamonds, drive, emission, envelope, field, geometry, glow, handover, heat, increment, intensity, mach, material, point_material, radius,
  rig, shared, temperature, violet,
} from './plume'

const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const lift = (name: string) => {
  const start = source.indexOf(`\nfunction ${name}(`)
  expect(start, name).toBeGreaterThan(0)
  let depth = 0, i = source.indexOf('{', start)
  for (; i < source.length; i++) { if (source[i] === '{') depth++; else if (source[i] === '}' && --depth === 0) break }
  return source.slice(start, i + 1)
}

// the light across the plume, side on, at s diameters aft of the exit: the emission summed
// through it, metres of gas
function side(s: number, stage: number, m: number): [number, number, number] {
  const d = 2 * radius(stage), n = 200, light: [number, number, number] = [0, 0, 0]
  for (let k = 0; k < n; k++) { const y = -1 + (2 * (k + 0.5)) / n, e = emission(s, Math.abs(y), stage, m); for (let i = 0; i < 3; i++) light[i] += e[i] * (2 / n) * d }
  return light
}
const NIGHT: [number, number, number] = [0.01, 0.012, 0.02], DAY: [number, number, number] = [0.72, 0.84, 1.02]

describe('the afterburner flame field (plume.ts)', () => {
  it('opens the exit from its military to its maximum radius with the reheat stage (tm100159)', () => {
    expect(radius(0)).toBeGreaterThanOrEqual(0.23); expect(radius(0)).toBeLessThanOrEqual(0.242)
    expect(radius(1)).toBeGreaterThanOrEqual(0.327); expect(radius(1)).toBeLessThanOrEqual(0.344)
    expect(radius(0.5)).toBeCloseTo((radius(0) + radius(1)) / 2, 6)
    expect(radius(2)).toBe(radius(1))
  })

  it('heats the exit gas to 3750 R at maximum and 3400 R at partial reheat (tm88273)', () => {
    expect(heat(1)).toBeCloseTo(3750 / 1.8, 0)
    expect(heat(0.75)).toBeCloseTo(3400 / 1.8, 0)
    for (let s = 0; s < 1; s += 0.05) expect(heat(s + 0.05)).toBeGreaterThan(heat(s))
  })

  it('lays the exit hottest in a ring near its edge, coolest at the centre, nothing outside it', () => {
    expect(field(0, 0)[0]).toBeCloseTo(PLUME.centre, 3)
    expect(field(0, PLUME.ring)[0]).toBeCloseTo(1, 3)
    expect(field(0, 0.62)[0]).toBeLessThan(0.01)
    expect(temperature(0, 0, 1, 0.5)).toBeCloseTo(PLUME.air + PLUME.centre * (heat(1) - PLUME.air), 0)
    // mixed out downstream: the centre and the ring alike by `mixed`, the axis cooling by `cool`
    // along the core and as (core/s)^decay past it
    const mean = (PLUME.centre + 1) / 2
    expect(field(PLUME.mixed, 0)[0]).toBeCloseTo(mean * (1 - PLUME.cool * PLUME.mixed / PLUME.core), 3)
    expect(field(PLUME.core, 0)[0]).toBeCloseTo(mean * (1 - PLUME.cool), 3)
    expect(field(2 * PLUME.core, 0)[0]).toBeCloseTo(mean * (1 - PLUME.cool) / 2 ** PLUME.decay, 3)
    expect(field(-0.1, 0)[0]).toBe(0)
  })

  it('stands the shock diamonds a spacing apart on the axis, strong at low speed and almost gone near Mach 0.87', () => {
    const peaks: number[] = []
    let last = -1, rising = false
    for (let s = 0; s < PLUME.core; s += 0.01) {
      const t = temperature(s, 0, 1, 0.3)
      if (t < last && rising) peaks.push(s - 0.01)
      rising = t > last; last = t
    }
    expect(peaks.length).toBeGreaterThanOrEqual(2)
    expect(peaks[0]).toBeCloseTo(PLUME.first, 1)
    expect(peaks[1] - peaks[0]).toBeCloseTo(PLUME.spacing, 1)
    expect(diamonds(0.3)).toBeCloseTo(PLUME.amplitude, 6)
    expect(diamonds(0.87)).toBeCloseTo(PLUME.amplitude * PLUME.floor, 6)
    const swing = (m: number) => temperature(peaks[0], 0, 1, m) - temperature(peaks[0] + PLUME.spacing / 2, 0, 1, m)
    expect(swing(0.3)).toBeGreaterThan(5 * swing(0.95))
  })

  it('cools its light from yellow-white to orange to red as the gas cools', () => {
    const ratio = (t: number) => { const g = glow(t); return g[1] / g[0] }
    expect(glow(2083)[0]).toBeCloseTo(1, 6)
    expect(ratio(2083)).toBeGreaterThan(ratio(1700)); expect(ratio(1700)).toBeGreaterThan(ratio(1300))
    expect(glow(1150)[0]).toBeLessThan(2e-4)
    expect(violet(1)).toBeGreaterThan(violet(0.2))
  })

  it('runs longer and brighter with each reheat zone', () => {
    const shows = (stage: number) => { let s = 0; while (side(s, stage, 0.6)[0] > 0.05 && s < 20) s += 0.05; return s }
    const lengths = [0.2, 0.4, 0.6, 0.8, 1].map(shows)
    for (let i = 1; i < lengths.length; i++) expect(lengths[i]).toBeGreaterThan(lengths[i - 1])
    const whole = [0.2, 0.4, 0.6, 0.8, 1].map(s => intensity(s, 0.6, 2 * radius(s)).light[0])
    for (let i = 1; i < whole.length; i++) expect(whole[i]).toBeGreaterThan(whole[i - 1])
    expect(intensity(1, 0.6, 2).light[0] / intensity(1, 0.6, 1).light[0]).toBeCloseTo(8, 6)
  })

  it('adds the same light by day and at night, the day sky leaving only its hottest gas showing', () => {
    const exit = side(0.3, 1, 0.3), tail = side(5, 1, 0.3)
    const night = (l: [number, number, number]) => increment(NIGHT, l, 1.18)[0] * 255, day = (l: [number, number, number]) => increment(DAY, l, 1.05)[0] * 255
    expect(night(exit)).toBeGreaterThan(200)
    expect(night(tail)).toBeGreaterThan(60)
    expect(day(exit)).toBeGreaterThan(15)
    expect(day(tail)).toBeLessThan(8)
    expect(increment(DAY, [0, 0, 0], 1.05)).toEqual([0, 0, 0])
  })

  // US Navy photos of F/A-18s at maximum reheat on the catapult (M 0.2): by day the flame adds
  // 0.8 times the sky's red just past the nozzles seen 30° off its axis, through about twice the
  // side-on gas; at dusk, against a sky about a tenth as bright, it shows to 6.6 De, 3.5 times the
  // sky's red at its 3.47 De diamond, 1.4 times at its 5.87 De one and 0.3 times at 6.47 De, each
  // diamond 1.5-2.3 times its troughs and the last, at 5.87 De, still over them, its blue 0.22 of
  // its red and its green 0.35 mid-flame, the flame about 1 De wide to 3.5 De and 0.4 De at 5.9
  // (the light read through the camera's sRGB curve, the lengths through its view's
  // foreshortening: ±50% on the light, ±30% the rest). At night (011218-N-8391L-025) the camera
  // saturates it to 6.3 De, and even so it has faded by 8.
  it('matches the photos of maximum reheat by day and at dusk', () => {
    const red = (s: number) => side(s, 1, 0.2)[0], dusk = DAY[0] / 10
    expect(red(0.3) / DAY[0]).toBeGreaterThan(0.4); expect(red(0.3) / DAY[0]).toBeLessThan(1.2)
    expect(red(3.4) / dusk).toBeGreaterThan(1.75); expect(red(3.4) / dusk).toBeLessThan(5.25)
    expect(red(5.9) / dusk).toBeGreaterThan(0.7); expect(red(5.9) / dusk).toBeLessThan(2.1)
    expect(red(6.5) / dusk).toBeLessThan(0.75)
    expect(red(7.5) / dusk).toBeLessThan(0.15)
    for (const s of [2.7, 4]) {
      const l = side(s, 1, 0.2)
      expect(l[2] / l[0], `${s}`).toBeGreaterThan(0.15); expect(l[2] / l[0], `${s}`).toBeLessThan(0.29)
      expect(l[1] / l[0], `${s}`).toBeGreaterThan(0.25); expect(l[1] / l[0], `${s}`).toBeLessThan(0.46)
    }
    for (const [peak, trough] of [[2.15, 2.775], [3.4, 4.025], [4.65, 5.275]]) {
      expect(red(peak) / red(trough), `${peak}`).toBeGreaterThan(1.3); expect(red(peak) / red(trough), `${peak}`).toBeLessThan(3)
    }
    expect(red(5.9)).toBeGreaterThan(red(5.275)); expect(red(5.9)).toBeGreaterThan(1.5 * red(6.3))
    // saturated white at 6.3 De and gone into the deck behind by 8.1: a fall past the camera's
    // whole range in every colour, ~30 times
    const lit = side(6.3, 1, 0.2), gone = side(8.1, 1, 0.2)
    for (let i = 0; i < 3; i++) expect(lit[i] / gone[i], `${i}`).toBeGreaterThan(30)
    // the side-on width out to half the axis's red, De
    const width = (s: number) => {
      const chord = (h: number) => { let l = 0; for (let k = 0; k < 100; k++) { const y = -1.2 + (2.4 * (k + 0.5)) / 100; l += emission(s, Math.hypot(h, y), 1, 0.2)[0] } return l }
      const c = chord(0); let h = 0; while (h < 1.5 && chord(h) > c / 2) h += 0.01; return 2 * h
    }
    expect(width(1)).toBeGreaterThan(0.75); expect(width(1)).toBeLessThan(1.25)
    expect(width(3.5)).toBeGreaterThan(0.6)
    expect(width(5.9)).toBeGreaterThan(0.25); expect(width(5.9)).toBeLessThan(0.6)
  })

  it('bounds every gas that can be seen inside its envelope, a convex solid', () => {
    const { length, radii } = SHAPE
    const at = (s: number) => { for (let i = 1; i < radii.length; i++) if (s <= radii[i][0]) { const [a, ra] = radii[i - 1], [b, rb] = radii[i]; return ra + (rb - ra) * (s - a) / (b - a) } return 0 }
    for (let s = 0; s <= length + 1; s += 0.1) {
      for (let q = 0; q <= 1.5; q += 0.02) {
        if (q <= at(s) && s <= length) continue
        expect(temperature(s, q, 1, 0.3), `${s} ${q}`).toBeLessThan(PLUME.visible)
      }
    }
    for (let i = 1; i < radii.length - 1; i++) {
      const [a, b, c] = [radii[i - 1], radii[i], radii[i + 1]]
      expect((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])).toBeLessThan(1e-9)
    }
    expect(envelope().length).toBe(length)
    // its faces turned outward, so the side the eye meets is the front
    const g = geometry(), p = g.getAttribute('position'), index = g.index!
    for (let t = 0; t < index.count; t += 3) {
      const [a, b, c] = [0, 1, 2].map(k => new THREE.Vector3().fromBufferAttribute(p, index.getX(t + k)))
      const n = b.clone().sub(a).cross(c.clone().sub(a)); if (n.lengthSq() < 1e-12) continue
      const m = a.clone().add(b).add(c).multiplyScalar(1 / 3)
      if (m.x < 0.01) expect(n.x).toBeLessThan(0); else expect(n.dot(new THREE.Vector3(0, m.y, m.z))).toBeGreaterThan(0)
    }
  })

  it('reads the flight Mach in the standard atmosphere', () => {
    expect(mach(340.3, 0)).toBeCloseTo(1, 3)
    expect(mach(295.1, 11000)).toBeCloseTo(1, 2)
    expect(mach(295.1, 15000)).toBeCloseTo(1, 2)
  })
})

describe("a jet's flames (plume.ts rig and drive)", () => {
  const exits = [new THREE.Vector3(-6.5, 0, -0.48), new THREE.Vector3(-6.5, 0, 0.48)]
  const make = () => rig(shared(), 'vec3 shown(vec3 c,float e){ return c; }', exits, 3)

  it('runs each flame aft from its exit on its own layer, lit by its own engine', () => {
    const r = make()
    drive(r, [1, 0], 0.5, true, 100)
    expect(r.flames[0].visible).toBe(true); expect(r.flames[1].visible).toBe(false)
    expect(r.flames[0].layers.mask).toBe(1 << 3); expect(r.point.layers.mask).toBe(1 << 3)
    const tip = new THREE.Vector3(SHAPE.length, 0, 0).applyEuler(r.flames[0].rotation).multiplyScalar(r.flames[0].scale.x).add(r.flames[0].position)
    expect(tip.x).toBeLessThan(exits[0].x - 1)
    expect(r.flames[0].scale.x).toBeCloseTo(2 * radius(1), 6)
    const u = (r.flames[0].material as THREE.ShaderMaterial).uniforms
    expect(u.u_peak.value).toBeCloseTo(heat(1), 3); expect(u.u_amp.value).toBeCloseTo(diamonds(0.5), 6)
    expect(r.point.visible).toBe(true)
    expect(r.light[0]).toBeCloseTo(intensity(1, 0.5, 2 * radius(1)).light[0], 1)
    expect(r.centre.x).toBeLessThan(exits[0].x); expect(r.centre.z).toBeCloseTo(exits[0].z, 6)
    drive(r, [0, 0], 0.5, true, 100)
    expect(r.flames.some(m => m.visible)).toBe(false); expect(r.point.visible).toBe(false); expect(r.light).toEqual([0, 0, 0])
  })

  it('hands the flame from its mesh to a point as it shrinks on screen, and draws no mesh at the lowest effects', () => {
    const r = make(), length = SHAPE.length * 2 * radius(1)
    drive(r, [1, 1], 0.5, true, (PLUME.handover[1] + 1) / length)
    expect((r.flames[0].material as THREE.ShaderMaterial).uniforms.u_weight.value).toBe(1)
    drive(r, [1, 1], 0.5, true, (PLUME.handover[0] - 1) / length)
    expect(r.flames.some(m => m.visible)).toBe(false); expect(r.point.visible).toBe(true)
    drive(r, [1, 1], 0.5, false, 1000)
    expect(r.flames.some(m => m.visible)).toBe(false); expect(r.point.visible).toBe(true)
    expect(handover(PLUME.handover[0])).toBe(0); expect(handover(PLUME.handover[1])).toBe(1)
  })
})

describe('the flames in the engine', () => {
  type Jet = { group: THREE.Group; speed: number; reheats?: number[] }
  const run = (cfg: Record<string, unknown>, jets: { own: Jet; bandit: Jet; remotes: Jet[] }) => {
    const nozzle_light = new THREE.PointLight(0xff9a50, 0, 60, 2), camera = new THREE.PerspectiveCamera(45, 1, 1, 1000)
    camera.position.set(0, 2, 40)
    const fn = new Function('THREE', 'plume_rig', 'plume_drive', 'plume_frame', 'plume_mach', 'nozzle_light', 'camera', 'cfg', 'ownship', 'bandit', 'remotes', 'fa18c_points',
      `const LAYER_PLUME=3, TONE='vec3 shown(vec3 c,float e){ return c; }';
      function burners(st){ return st===ownship?(ownship.reheats||[0,0]):(st.reheats||[st.reheat??0,st.reheat??0]); }
      ${source.match(/\nconst _plume_at=[^\n]*/)![0]}
      ${lift('plumes_frame')}
      plumes_frame(); return nozzle_light;`)
    const frame = shared(); frame.u_scale.value = 1000
    const points = { points: { nozzles: { left: { exit: [-6.5, 0, -0.48] }, right: { exit: [-6.5, 0, 0.48] } } } }
    return fn(THREE, rig, drive, frame, mach, nozzle_light, camera, cfg, jets.own, jets.bandit, new Map(jets.remotes.map((j, i) => [i, j])), points) as THREE.PointLight
  }
  const jet = (reheats: number[], at = new THREE.Vector3()) => { const g = new THREE.Group(); g.userData.flames = true; g.position.copy(at); return { group: g, speed: 100, reheats } }

  it("lights each jet's flames from its own engines, and the ownship's throw light from behind its tail", () => {
    const own = jet([1, 1], new THREE.Vector3(10, 5, 0)), remote = jet([0.6, 0])
    remote.speed = 250   // its own flight Mach sets its diamonds: M 0.73 at sea level
    const bandit = { group: new THREE.Group(), speed: 0 }
    const light = run({ afterburner: true, effects_quality: 2 }, { own, bandit, remotes: [remote] })
    const r = remote.group.userData.plume
    expect(r.flames[0].visible).toBe(true); expect(r.flames[1].visible).toBe(false)
    expect(r.flames[0].material.uniforms.u_amp.value).toBeCloseTo(diamonds(mach(250, 0)), 6)
    expect(own.group.userData.plume.flames[0].material.uniforms.u_amp.value).toBeCloseTo(diamonds(mach(100, 5)), 6)
    expect(diamonds(mach(250, 0))).toBeLessThan(0.5 * diamonds(mach(100, 5)))
    expect(light.intensity).toBeGreaterThan(0)
    expect(light.color.r).toBeGreaterThan(light.color.g); expect(light.color.g).toBeGreaterThan(light.color.b)
    expect(light.position.x).toBeLessThan(10 - 6.5); expect(light.position.y).toBeCloseTo(5, 3)
    own.group.rotation.y = Math.PI   // the jet turned about: the light still behind its tail
    const turned = run({ afterburner: true, effects_quality: 2 }, { own, bandit, remotes: [] })
    expect(turned.position.x).toBeGreaterThan(10 + 6.5)
  })

  it('draws one flame for a jet with one engine, as wide as that engine is', () => {
    const own = jet([1, 0]), bandit = { group: new THREE.Group(), speed: 0 }
    own.group.userData.exterior = { flame: 1.5, points: { nozzles: { left: { exit: [-5, 0, 0] }, right: { exit: [-5, 0, 0] } } } }
    run({ afterburner: true, effects_quality: 2 }, { own, bandit, remotes: [] })
    const r = own.group.userData.plume
    expect(r.flames).toHaveLength(1)
    expect(r.flames[0].scale.x).toBeCloseTo(1.5 * 2 * radius(1), 6)
  })

  it('draws nothing with the afterburner setting off, and no meshes at the lowest effects setting', () => {
    const own = jet([1, 1]), bandit = { group: new THREE.Group(), speed: 0 }
    const off = run({ afterburner: false, effects_quality: 2 }, { own, bandit, remotes: [] })
    expect(own.group.userData.plume.root.visible).toBe(false); expect(off.intensity).toBe(0)
    run({ afterburner: true, effects_quality: 0 }, { own, bandit, remotes: [] })
    expect(own.group.userData.plume.flames.some((m: THREE.Mesh) => m.visible)).toBe(false)
    expect(own.group.userData.plume.point.visible).toBe(true)
    own.group.visible = false
    const hidden = run({ afterburner: true, effects_quality: 2 }, { own, bandit, remotes: [] })
    expect(own.group.userData.plume.root.visible).toBe(false); expect(hidden.intensity).toBe(0)
  })

  // u_fog carries the air's aerosol as the lit materials' fog does (engine.ts fog_toward), not a
  // FogExp2 density per metre: squared over the distance that blacked out every flame past ~30 m
  it('dims each flame and its point through the air between, as the lit materials\' haze does', () => {
    const frame = shared(), flame = material(frame, '').fragmentShader, point = point_material(frame, '').fragmentShader
    for (const f of [flame, point]) {
      expect(f).toContain('float at_fog(float low, float high, float aerosol)')
      expect(f).not.toMatch(/u_fog\s*\*\s*u_fog/)
    }
    expect(flame).toMatch(/exp\(-at_fog\(cameraPosition\.y\/1000\.0,v_height\/1000\.0,u_fog\)\*hit\*u_metres\/1000\.0\)/)
    expect(point).toMatch(/exp\(-at_fog\(cameraPosition\.y\/1000\.0,v_height\/1000\.0,u_fog\)\*v_far\/1000\.0\)/)
    for (const v of [material(frame, '').vertexShader, point_material(frame, '').vertexShader]) expect(v).toMatch(/v_height=\(modelMatrix\*vec4\(position,1\.0\)\)\.y;/)
  })

  it('draws the flames in the world pass and leaves them out of the clouds’ depth', () => {
    expect(source).toMatch(/camera\.layers\.set\(0\); if\(!pit\) camera\.layers\.enable\(LAYER_OWN\); camera\.layers\.enable\(LAYER_PLUME\);/)
    expect(source).toMatch(/scene\.overrideMaterial=depth_override; camera\.layers\.disable\(LAYER_PLUME\); renderer\.setRenderTarget\(rt\); renderer\.render\(scene,camera\);\n\t\tscene\.overrideMaterial=null; camera\.layers\.enable\(LAYER_PLUME\);/)
    expect(lift('visuals')).toMatch(/if\(!presenting\) return;\n\tplumes_frame\(\);/)
    expect(lift('jet_owned')).toMatch(/plume\.flames\.map\(m=>m\.material\),plume\.point\.material,plume\.point\.geometry/)
  })
})
