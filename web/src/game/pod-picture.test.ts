// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { lift } from './bending'
import * as Q from './pod-picture'

const D = Math.PI / 180

describe('the shaders in infrared', () => {
  // three's own lit shader, with the light and the haze worded as the engine's lit_compile leaves them
  const lit = THREE.ShaderLib.standard.fragmentShader
    .replace('#include <lights_fragment_begin>', 'float shadow_beam=1.0;\n#include <lights_fragment_begin>')
    .replace('#include <fog_fragment>', THREE.ShaderChunk.fog_fragment.replace('mix( gl_FragColor.rgb, fogColor, fogFactor )', 'mix( gl_FragColor.rgb, fogColor*1.0, fogFactor )'))
  it('put a lit material\'s heat after its haze, inside its main, once', () => {
    const out = Q.lit(lit)
    expect(out).toContain('uniform float u_heat;')
    expect(out.split('if(u_heat>0.0)').length).toBe(2)
    expect(out.indexOf('if(u_heat>0.0)')).toBeGreaterThan(out.indexOf('mix( gl_FragColor.rgb, fogColor'))
    expect(out.indexOf('if(u_heat>0.0)')).toBeLessThan(out.indexOf('#include <dithering_fragment>'))
    expect(out).toContain('*metalnessFactor')
    expect(out.replace(/uniform float u_heat;\n/, '').replace(/\n\tif\(u_heat>0\.0\)[\s\S]*?vec3\(heat_shown\); \}\n/, '')).toBe(lit) // nothing else is changed
  })
  it('leave a shader they do not know as it is', () => {
    const plain = lit.replace('float shadow_beam=1.0;\n', '')
    expect(Q.lit(plain)).toBe(plain)
    expect(Q.lit('void main(){ gl_FragColor=vec4(1.0); }')).toBe('void main(){ gl_FragColor=vec4(1.0); }')
  })
  it('end a shader that lights itself with what it shows of heat', () => {
    for (const kind of ['sky', 'sea', 'cloud', 'none'] as const) {
      const out = Q.shown('float f(){ return 1.0; } void main(){ gl_FragColor=vec4(f()); }', kind)
      expect(out, kind).toMatch(/gl_FragColor=vec4\(f\(\)\);\s+if\(u_heat>0\.0\)\{ gl_FragColor\.rgb=vec3\(.*\); \} \}$/)
    }
  })
})

describe('the level', () => {
  const flat = (grey: number, spread = 0) => { const out = new Uint8Array(4 * 61 * 400); for (let i = 0; i < out.length; i += 4) out[i] = grey + (Math.floor(i / 244) % 2 ? spread : -spread); return out }
  // what a scene of this grey shows as, by the finishing shader's sum
  const shows = (scene: number, level: Q.Level) => Math.min(255, Math.max(0, Math.round(((scene - level.middle) * level.gain + 0.45) * 255)))
  it('comes to rest with the picture\'s middle in the middle and its spread filled out', () => {
    for (const black of [false, true]) {
      let level: Q.Level = { middle: 0.4, gain: 1 }
      const seen = (at: Q.Level) => { const low = shows(0.1, at), high = shows(0.3, at), out = flat(0); for (let i = 0; i < out.length; i += 4) { const grey = Math.floor(i / 244) % 2 ? high : low; out[i] = black ? 255 - grey : grey }; return out }
      for (let i = 0; i < 60; i++) level = Q.automatic(seen(level), black, level)
      expect(level.middle, `${black}`).toBeCloseTo(0.2, 1)
      expect(shows(0.2, level)).toBeGreaterThan(90); expect(shows(0.2, level)).toBeLessThan(140)
      expect(level.gain).toBeGreaterThan(1.7); expect(level.gain).toBeLessThan(2.1)
    }
  })
  it('stays within its bounds for an empty picture', () => {
    let level: Q.Level = { middle: 0.4, gain: 1 }
    for (let i = 0; i < 50; i++) level = Q.automatic(flat(115), false, level)
    expect(level.gain).toBeCloseTo(3, 6); expect(Number.isFinite(level.middle)).toBe(true)
  })
  it('keeps a hot ship on a cool sea, and a dark one on a bright sea, off the ends of its range', () => {
    for (const [sea, ship, part] of [[0.15, 0.6, 0.55], [0.7, 0.3, 0.35]]) {
      let level: Q.Level = { middle: 0.4, gain: 1 }
      const scene = (at: Q.Level) => { const out = flat(0); for (let i = 0; i < out.length; i += 4) { const k = Math.floor(i / 244) % 20; out[i] = shows(k > 1 ? sea : k ? ship : part, at) } return out } // a tenth of it ship, in two greys
      for (let i = 0; i < 80; i++) level = Q.automatic(scene(level), false, level)
      const greys = [sea, ship, part].map((grey) => shows(grey, level))
      expect(Math.min(...greys), `${sea}`).toBeGreaterThan(0); expect(Math.max(...greys), `${sea}`).toBeLessThan(255)
      expect(Math.abs(greys[1] - greys[2]), `${sea}`).toBeGreaterThan(12) // and her parts apart
      expect(level.gain, `${sea}`).toBeGreaterThan(1)
      level = { middle: sea, gain: 3 } // as an empty sea leaves it: she comes into view, and shows within two seconds
      for (let i = 0; i < 20; i++) level = Q.automatic(scene(level), false, level)
      const soon = [ship, part].map((grey) => shows(grey, level))
      expect(Math.min(...soon), `${sea}`).toBeGreaterThan(0); expect(Math.max(...soon), `${sea}`).toBeLessThan(255)
    }
  })
  it('answers the page\'s own controls: more level brighter, more gain harder', () => {
    expect(Q.manual(0.5, 0.9).middle).toBeLessThan(Q.manual(0.5, 0.1).middle)
    expect(Q.manual(0.9, 0.5).gain).toBeGreaterThan(Q.manual(0.1, 0.5).gain)
  })
})

describe('the camera', () => {
  const eye = { x: 100, y: 6000, z: 50 }, look = new THREE.Vector3(1, -0.3, -0.5).normalize(), crown = new THREE.Vector3(0, 1, 0)
  crown.addScaledVector(look, -crown.dot(look)).normalize()
  it('has what it looks at under the cross as the air bends its light, and the crown up', () => {
    const camera = new THREE.PerspectiveCamera(), far = 18000
    Q.stand(camera, eye, look, crown, 1 * D, far)
    const at = new THREE.Vector3(eye.x, eye.y, eye.z).addScaledVector(look, far)
    const straight = at.clone().project(camera)
    at.y += lift(eye.y, look.y * far, far)
    const seen = at.project(camera)
    expect(Math.abs(seen.x)).toBeLessThan(1e-3); expect(Math.abs(seen.y)).toBeLessThan(1e-3)
    expect(Math.abs(straight.y)).toBeGreaterThan(0.005) // the bending is no nothing at this field
    expect(new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion).dot(crown)).toBeGreaterThan(0.999)
    expect([camera.fov, camera.aspect]).toEqual([expect.closeTo(1, 6), 1])
  })
  it('looks into the sky without a range', () => {
    const camera = new THREE.PerspectiveCamera()
    Q.stand(camera, eye, { x: 0, y: 0, z: -1 }, { x: 0, y: 1, z: 0 }, 4 * D, null)
    expect(new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion).z).toBeCloseTo(-1, 9)
  })
  it('counts a thing it looks at as near as it looks, and nothing it does not', () => {
    const camera = new THREE.PerspectiveCamera()
    Q.stand(camera, { x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: -1 }, { x: 0, y: 1, z: 0 }, 1 * D, 10000)
    const near = Q.nearer(camera, { x: 0, y: 0, z: -10000 }, 17, 60)
    // as many pixels in the pod's 512 as it would have in the eye's 1080 from there
    expect((17 * 1080) / (2 * near * Math.tan(30 * D))).toBeCloseTo((17 * Q.SIDE) / (2 * 10000 * Math.tan(0.5 * D)), 3)
    expect(near).toBeLessThan(400)
    expect(Q.nearer(camera, { x: 5000, y: 0, z: -10000 }, 17, 60)).toBe(Infinity)
    expect(Q.nearer(camera, { x: 0, y: 0, z: 10000 }, 17, 60)).toBe(Infinity)
  })
})
