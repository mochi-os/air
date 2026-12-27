// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { PATTERN_FRAGMENT } from './foam'
import { FRAGMENT } from './ocean'

const engine = readFileSync(
  fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)

describe('the foam pattern', () => {
  it('tiles seamlessly: every lattice wraps on its period', () => {
    expect(PATTERN_FRAGMENT).toMatch(/cell=mod\(cell,period\);/)
    expect(PATTERN_FRAGMENT).toMatch(/vec2 cell=mod\(ip\+o,span\);/)
    expect(engine).toMatch(
      /wrapS:THREE\.RepeatWrapping, wrapT:THREE\.RepeatWrapping/
    )
  })
})

describe('the foam on the sea', () => {
  const sea = FRAGMENT({
    shadow: '',
    atmosphere: '',
    sky: '',
    clock: '',
    wake: '',
  })
  const smoothstep = (a: number, b: number, x: number) => {
    const t = Math.min(Math.max((x - a) / (b - a), 0), 1)
    return t * t * (3 - 2 * t)
  }

  it('breaks the cover up by the pattern where a pixel resolves the lace, and shows its mean beyond', () => {
    expect(sea).toMatch(/float mask=mix\(cover\*0\.62,lace,fine\);/)
    const m =
      /float lace=smoothstep\(([\d.]+),([\d.]+),cover\)\*mix\(([\d.]+),([\d.]+),smoothstep\(([\d.]+),([\d.]+),grain\+([\d.]+)\*cover\)\)/.exec(
        sea
      )
    expect(m, 'the lace').not.toBeNull()
    const [thin, full, clear, white, low, high, reach] = m!.slice(1).map(Number)
    const lace = (cover: number, grain: number) =>
      smoothstep(thin, full, cover) *
      (clear + (white - clear) * smoothstep(low, high, grain + reach * cover))
    for (const grain of [0, 0.5, 1]) expect(lace(0, grain)).toBe(0) // no foam where the waves laid none
    for (const grain of [0.2, 0.4, 0.6])
      expect(lace(0.4, grain)).toBeLessThan(lace(0.8, grain)) // it thins as it dies
    expect(lace(1, 0.7)).toBeGreaterThan(0.8) // a fresh crest is white where its bubbles lie thick
    expect(lace(1, 0.3)).toBeLessThan(0.5) // and shows the water through where they lie thin
    for (let cover = 0; cover < 1; cover += 0.1)
      expect(lace(cover + 0.1, 0.5) - lace(cover, 0.5)).toBeLessThan(0.2) // an edge is soft: nowhere a step
  })

  it('peppers no sea seen from the air: a cap fades with its distance, and the wake does not', () => {
    const m = /float caps=max\(foamed\.r,spill\)\*\(1\.0-([\d.]+)\*smoothstep\(([\d.]+),([\d.]+),dist\)\)/.exec(sea)
    expect(m, 'the fade').not.toBeNull()
    const [share, near, far] = m!.slice(1).map(Number)
    const left = (distance: number) => 1 - share * smoothstep(near, far, distance)
    expect(left(300)).toBe(1)
    expect(left(2000)).toBeLessThan(0.15)
  })

  it('is laid by the waves that break, the short crests under the eye and the ship', () => {
    expect(sea).toMatch(
      /foamed=rolling<1\.0\?slopes\(u_breakers,0,v_flat\+torn,ox,oy\)\.rg\*\(1\.0-rolling\)/
    )
    expect(sea).toMatch(
      /cover=clamp\(max\(max\(caps,surf\*1\.25\),wake_foam\),0\.0,1\.0\)/
    )
  })

  it('is lit by the sun and the sky, and by the hour', () => {
    expect(sea).toMatch(
      /vec3 white=[^;]*\*\(sun\*\([^;]*dot\(N,L\)[^;]*\+dome\+u_flare_colour\*flares\)\*0\.3183;/
    )
    expect(sea).toMatch(
      /col=mix\(col,white,clamp\(mask,0\.0,0\.96\)\);\s*col\*=hour;/
    )
    expect(sea).toMatch(/vec3 sun=u_beam\*max\(L\.y,0\.0\)\*level,/)
  })

  it('is whiter than the shallows by night as by day: only the open sea is lifted for the eye the moon adapts', () => {
    const lay = engine.match(
      /function sea_hour\(p\)\{ const u=ocean_mat\.uniforms; (.*?) \}\n/
    )
    expect(lay, 'sea_hour').not.toBeNull()
    const night = Number(engine.match(/night:\{.*?sea:([\d.]+)/)![1])
    const run = new Function('p', 'u', 'DEEP', lay![1])
    const share =
      /reflectance=reflectance\*mix\(1\.0,1\.0\/\(u_glitter\*u_glitter\),smoothstep\(([\d.]+),([\d.]+),bed\.g\)\)\+bed\*/.exec(
        sea
      )
    expect(share, 'the shallows').not.toBeNull()
    const [low, high] = share!.slice(1).map(Number) // the bed that shows, over which the lift goes
    const given = (sea: number) => {
      const u = {
        u_body: { value: 0.42 },
        u_reflectance: { value: new THREE.Vector3() },
        u_glitter: { value: 0 },
      }
      run({ sea }, u, new THREE.Color(0x103359))
      expect(u.u_glitter.value).toBeCloseTo(Math.sqrt(sea), 9) // the moon's glitter with it
      return (bed: number[]) =>
        bed.map(
          (v, k) =>
            u.u_reflectance.value.getComponent(k) *
              (1 + (1 / sea - 1) * smoothstep(low, high, bed[1])) +
            v
        )
    }
    const deep = new THREE.Color(0x103359).toArray()
    given(1)([0, 0, 0]).forEach((v, k) => expect(v).toBeCloseTo(0.42 * deep[k], 9))
    given(night)([0, 0, 0]).forEach((v, k) =>
      expect(v).toBeCloseTo(night * 0.42 * deep[k], 9)
    )
    for (const v of given(night)([0.3, 0.5, 0.5])) expect(v).toBeLessThan(0.6) // the brightest shallows, under foam's 0.74
  })
})
