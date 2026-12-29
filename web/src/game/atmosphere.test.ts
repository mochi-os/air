// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import {
  baking,
  between,
  climatology,
  CLEAR,
  extinction,
  haze,
  medium,
  mist,
  MIST,
  MIST_HEIGHT,
  sphere,
  AIR,
  FOG,
  GROUND,
  radiance,
  SCATTERING,
  sunlight,
  tables,
  optical,
  transmittance,
  TRANSMITTANCE,
} from './atmosphere'
import { LIFTED } from './bending'
import { DEGREE, tangent } from './earth'
import { DAY as MOON_DAY, NIGHT as MOON_NIGHT, OBSERVER } from './moon'
import { FACETS, FRAGMENT } from './ocean'
import { moon as sky_moon, seen as sky_seen } from './sky'

// The sea's own shader, without the shared pieces the engine puts in it.
const sea = FRAGMENT({ shadow: '', atmosphere: '', sky: '', clock: '', wake: '' })

// The measured aerosol over Midway at the day's moment, the month's mean.
const midway = climatology(
  OBSERVER.latitude * DEGREE,
  OBSERVER.longitude * DEGREE,
  MOON_DAY.time
)
const air = tables(midway)
const noon: [number, number, number] = [0, 0.866, 0.5]
const luminance = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
// The standard normal's inverse distribution (Acklam), for fixed quasi-random draws.
const normal = (u: number) => {
  const a = [2.50662823884, -18.61500062529, 41.39119773534, -25.44106049637],
    b = [-8.4735109309, 23.08336743743, -21.06224101826, 3.13082909833]
  const q = u - 0.5
  if (Math.abs(q) < 0.42) { const r = q * q; return (q * (((a[3] * r + a[2]) * r + a[1]) * r + a[0])) / ((((b[3] * r + b[2]) * r + b[1]) * r + b[0]) * r + 1) }
  const r = Math.log(-Math.log(q > 0 ? 1 - u : u))
  const c = [0.3374754822726147, 0.9761690190917186, 0.1607979714918209, 0.0276438810333863, 0.0038405729373609, 0.0003951896511919, 0.0000321767881768, 0.0000002888167364, 0.0000003960315187]
  let x = c[8]; for (let i = 7; i >= 0; i--) x = x * r + c[i]
  return q > 0 ? x : -x
}

describe('the transmittance table', () => {
  it('passes what the vertical optical depths of the air say, from the sea straight up', () => {
    // Rayleigh 8 km, the aerosol's own depth, ozone a 15 km tent: blue loses most
    const up = transmittance(air.optical, GROUND, 1)
    expect(up[0]).toBeCloseTo(
      Math.exp(-(5.802e-3 * 8 + 0.65e-3 * 15 + midway)),
      2
    )
    expect(up[2]).toBeCloseTo(
      Math.exp(-(33.1e-3 * 8 + 0.085e-3 * 15 + midway)),
      2
    )
    expect(up[0]).toBeGreaterThan(up[1])
    expect(up[1]).toBeGreaterThan(up[2])
  })

  it('is nothing below the horizon, where the ray meets the sea', () => {
    expect(transmittance(air.optical, GROUND + 1, -0.5)).toEqual([
      0, 0, 0,
    ])
  })

  it('reddens and dims the sun as it sinks', () => {
    const high = sunlight(air, 10, noon)
    const low = sunlight(air, 10, [0, 0.05, 0.9987])
    expect(luminance(low)).toBeLessThan(luminance(high) * 0.6)
    expect(low[0] / low[2]).toBeGreaterThan((high[0] / high[2]) * 2)
  })
})

describe('the sky', () => {
  it('is blue away from the sun, paler and brighter toward the horizon, and whitens toward the sun, where the aerosol scatters forward', () => {
    const away = radiance(air, [0, 0.5, -0.866], 10, noon, midway) // 30 degrees up, opposite the sun
    const horizon = radiance(air, [0, 0.02, -1], 10, noon, midway)
    const near = radiance(air, [0, 1, 0], 10, noon, midway) // overhead: 30 degrees from the noon sun
    expect(away[2] / away[0]).toBeGreaterThan(2.5)
    expect(horizon[2] / horizon[0]).toBeLessThan(away[2] / away[0])
    expect(luminance(horizon)).toBeGreaterThan(luminance(away) * 1.5)
    expect(near[2] / near[0]).toBeLessThan((away[2] / away[0]) * 0.7)
  })

  it('darkens overhead as the jet climbs out of the air', () => {
    const low = radiance(air, [0, 1, 0], 100, noon, midway)
    const high = radiance(air, [0, 1, 0], 12000, noon, midway)
    expect(luminance(high)).toBeLessThan(luminance(low) * 0.5)
  })

  it('brightens toward the sun, where the aerosols scatter forward', () => {
    const toward = radiance(air, [0, 0.5, 0.866], 10, noon, midway)
    const away = radiance(air, [0, 0.5, -0.866], 10, noon, midway)
    expect(luminance(toward)).toBeGreaterThan(luminance(away) * 1.5)
  })
})

// The aerosol is measured, its optical depth at 550 nm over the place and month
// (tools/aerosol.py bakes NASA's MERRA-2 into aerosol.ts), and the model holds
// exactly that depth in its column.
describe('the aerosol', () => {
  const at = (latitude: number, longitude: number, time: Date) =>
    climatology(latitude * DEGREE, longitude * DEGREE, time)
  const middle = (year: number, month: number) => {
    const days = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
    return new Date(Date.UTC(year, month, 1) + (days / 2) * 86400000)
  }

  it('is the optical depth the column holds: its extinction integrates to it from the sea up', () => {
    let column = 0
    for (let h = 0.005; h < 60; h += 0.01)
      column +=
        (medium(h, 0.145).extinction[1] - medium(h, 0).extinction[1]) * 0.01
    expect(column).toBeCloseTo(0.145, 3)
    // in a 2 km scale height: part of it aloft over the marine layer, as in the spring's Asian outflow
    expect(
      medium(0, 0.145).extinction[1] - medium(0, 0).extinction[1]
    ).toBeCloseTo(0.145 / 2, 6)
    expect(
      medium(2, 0.145).extinction[1] - medium(2, 0).extinction[1]
    ).toBeCloseTo((0.145 / 2) * Math.exp(-1), 6)
  })

  it("flies a clearer day than the month's mean: a jet 10 km off at 500 ft keeps 55% of its contrast, where the mean leaves 45%", () => {
    const place = [
      OBSERVER.latitude * DEGREE,
      OBSERVER.longitude * DEGREE,
    ] as const
    expect(CLEAR).toBe(0.7)
    expect(haze(...place, MOON_DAY.time)).toBeCloseTo(CLEAR * midway, 12)
    const contrast = (aerosol: number, feet: number, km: number) =>
      Math.exp(-extinction(feet / 3281, feet / 3281, aerosol) * km)
    const flown = haze(...place, MOON_DAY.time)
    expect(contrast(midway, 500, 10)).toBeCloseTo(0.45, 2)
    expect(contrast(flown, 500, 10)).toBeCloseTo(0.55, 2)
    expect(contrast(midway, 5000, 20)).toBeCloseTo(0.41, 2)
    expect(contrast(flown, 5000, 20)).toBeCloseTo(0.5, 2)
  })

  it("is MERRA-2's over Midway: March's 0.145 at the day's moment, September's half April's", () => {
    expect(midway).toBeGreaterThan(0.12)
    expect(midway).toBeLessThan(0.17)
    expect(
      at(OBSERVER.latitude, OBSERVER.longitude, middle(2020, 8))
    ).toBeLessThan(
      at(OBSERVER.latitude, OBSERVER.longitude, middle(2020, 3)) * 0.6
    )
  })

  it('lies the right way round on the earth: the Sahara dusty in July, the South Pacific clean', () => {
    expect(at(20, 0, middle(2020, 6))).toBeGreaterThan(0.35)
    expect(at(-30, -130, middle(2020, 6))).toBeLessThan(0.1)
  })

  it("is each month its mean at the month's middle, and halfway between two on the first", () => {
    const april = middle(2021, 3),
      march = middle(2021, 2)
    const first = at(35, 140, new Date(Date.UTC(2021, 3, 1)))
    expect(first).toBeCloseTo((at(35, 140, march) + at(35, 140, april)) / 2, 3)
  })

  it('joins across the antimeridian and the turn of the year', () => {
    expect(at(28, 179.99, MOON_DAY.time)).toBeCloseTo(
      at(28, -179.99, MOON_DAY.time),
      3
    )
    expect(at(30, 150, new Date(Date.UTC(2020, 11, 31, 23)))).toBeCloseTo(
      at(30, 150, new Date(Date.UTC(2021, 0, 1, 1))),
      3
    )
  })

  it('bakes the same tables a slice at a time, a row or a texel each', () => {
    const steps = baking(0.1)
    let count = 0
    let step = steps.next()
    while (!step.done) {
      count++
      step = steps.next()
    }
    expect(count).toBe(TRANSMITTANCE.height + SCATTERING * SCATTERING)
    const whole = tables(0.1)
    expect(step.value.optical).toEqual(whole.optical)
    expect(step.value.scattering).toEqual(whole.scattering)
  })
})

// What the air between the eye and a point takes, from the transmittance table
// (between) or its integral (extinction, FOG), against the air itself.
describe('the air between two points', () => {
  // The light passed along a ray from r, at mu, for t km, by marching the air.
  const marched = (r: number, mu: number, t: number) => {
    const depth = [0, 0, 0],
      steps = 20000,
      dt = t / steps
    for (let i = 0; i < steps; i++) {
      const s = (i + 0.5) * dt
      const e = medium(
        Math.sqrt(r * r + s * s + 2 * r * mu * s) - GROUND,
        midway
      ).extinction
      for (let c = 0; c < 3; c++) depth[c] += e[c] * dt
    }
    return depth.map((d) => Math.exp(-d))
  }
  const near = (a: number[], b: number[], tolerance: number) =>
    a.forEach((v, c) =>
      expect(
        Math.abs(v - b[c]),
        `channel ${c}: ${v} against ${b[c]}`
      ).toBeLessThan(tolerance)
    )

  it('passes what the air along a rising ray takes', () => {
    near(
      between(air.optical, GROUND + 1.4, 0.1, 20),
      marched(GROUND + 1.4, 0.1, 20),
      0.01
    )
    near(
      between(air.optical, GROUND + 9, 0.02, 80),
      marched(GROUND + 9, 0.02, 80),
      0.01
    )
  })

  it('passes what the air along a ray down to the sea takes, read from the sea back', () => {
    for (const [height, mu] of [
      [1.4, -0.05],
      [1.4, -0.3],
      [12, -0.1],
    ]) {
      const r = GROUND + height,
        t = sphere(r, mu, GROUND)[0]
      expect(t).toBeGreaterThan(0)
      near(between(air.optical, r, mu, t), marched(r, mu, t), 0.015)
    }
  })

  it("has the shaders' at_between do what between() does, line for line", () => {
    const body =
      /vec3 at_between\(float r, float mu, float t\)\{([\s\S]*?)\}`?$/m.exec(
        AIR
      )
    expect(body, 'at_between in AIR').not.toBeNull()
    const js = body![1]
      .replace(/\b(float|bool|vec3) /g, 'let ')
      .replace(/vec3\(([^()]*)\)/g, '$1')
      .replace(/\b(sqrt|max|exp|abs)\(/g, 'Math.$1(')
      .replace(/AT_GROUND/g, String(GROUND))
    const channel = (c: number) =>
      new Function('at_optical', 'clamp', `return (r, mu, t) => {${js}}`)(
        (r: number, mu: number) => optical(air.optical, r, mu)[c],
        (v: number, a: number, b: number) => Math.min(Math.max(v, a), b)
      ) as (r: number, mu: number, t: number) => number
    for (const [r, mu, t] of [
      [GROUND + 1.4, 0.1, 20],
      [GROUND + 1.4, -0.05, sphere(GROUND + 1.4, -0.05, GROUND)[0]],
      [GROUND + 12, -0.1, 50],
      [GROUND + 3, -0.03, 4],
      [GROUND + 3, -0.03, 250],
    ])
      for (let c = 0; c < 3; c++)
        expect(channel(c)(r, mu, t)).toBeCloseTo(
          between(air.optical, r, mu, t)[c],
          9
        )
  })

  it('passes what the air along a ray skimming over the horizon takes', () => {
    near(
      between(air.optical, GROUND + 1.4, -0.015, 60),
      marched(GROUND + 1.4, -0.015, 60),
      0.015
    )
  })

  it('passes no less just over the horizon than beside it, near the eye and past the lowest point', () => {
    for (const height of [0.02, 0.3, 1.5, 3, 8]) {
      const r = GROUND + height,
        horizon = -Math.sqrt(1 - (GROUND / r) ** 2)
      for (const above of [0.001, 0.004, 0.01, -horizon, 0.03])
        for (const t of [2, 4, 12, 30, 90])
          near(
            between(air.optical, r, horizon + above, t),
            marched(r, horizon + above, t),
            0.02
          )
    }
  })

  it("is extinction(): the mean of the air's extinction between two heights, whatever the slant", () => {
    const luminance3 = (c: number[]) =>
      0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    for (const [low, high] of [
      [0, 4],
      [1, 2.5],
      [3, 0.5],
    ]) {
      let sum = 0
      const steps = 4000,
        a = Math.min(low, high),
        b = Math.max(low, high)
      for (let i = 0; i < steps; i++)
        sum += luminance3(
          medium(a + ((i + 0.5) * (b - a)) / steps, midway).extinction
        )
      expect(extinction(low, high, midway)).toBeCloseTo(sum / steps, 5)
    }
    expect(extinction(1, 1, midway)).toBeCloseTo(
      luminance3(medium(1, midway).extinction),
      6
    )
  })

  it("has the lit materials' fog (FOG's at_fog) take what extinction() says and the sea mist's own mean, number for number", () => {
    const js = FOG.replace(
      'float at_fog(float low, float high, float aerosol){',
      'return (low, high, aerosol) => {'
    )
      .replace(/float /g, 'let ')
      .replace(/\b(max|min|exp)\(/g, 'Math.$1(')
    const fog = new Function(js)() as (
      low: number,
      high: number,
      aerosol: number
    ) => number
    for (const [low, high] of [
      [0, 4],
      [1.4, 0],
      [5, 5],
      [0.2, 0.2005],
    ]) {
      let spray = 0
      for (let i = 0; i < 4000; i++)
        spray += (MIST * Math.exp(-(low + ((high - low) * (i + 0.5)) / 4000) / MIST_HEIGHT)) / 4000
      expect(fog(low, high, midway)).toBeCloseTo(
        extinction(low, high, midway) + spray,
        5
      )
    }
  })

  it('lays the sea mist along any sight as its marched spray does, the shader line for line', () => {
    const tail = /float at_tail\(float x\)\{([\s\S]*?)\}\n/.exec(AIR)![1]
    const body = /float at_mist\(float r, float mu, float t\)\{([\s\S]*?)\}\n\/\/ between/.exec(AIR)![1]
    const js = (text: string) => text.replace(/float /g, 'let ').replace(/\b(sqrt|max|exp|abs)\(/g, 'Math.$1(')
      .replace(/AT_GROUND/g, String(GROUND)).replace(/AT_MIST_HEIGHT/g, String(MIST_HEIGHT)).replace(/AT_MIST/g, String(MIST))
    const shader = new Function(`const at_tail = (x) => {${js(tail)}}; return (r, mu, t) => {${js(body)}}`)() as typeof mist
    for (const height of [0.005, 0.03, 0.15, 1.5]) {
      const r = GROUND + height, horizon = -Math.sqrt(1 - (GROUND / r) ** 2)
      for (const mu of [horizon - 0.1, horizon - 0.002, horizon + 0.0005, 0, 0.02, 0.4])
        for (const far of [1, 8, 60]) {
          const sea = sphere(r, mu, GROUND)[0], t = sea > 0 ? Math.min(far, sea * 0.999) : far
          let depth = 0
          for (let i = 0; i < 8000; i++) {
            const s = ((i + 0.5) * t) / 8000
            depth += (Math.exp(-(Math.sqrt(r * r + s * s + 2 * r * mu * s) - GROUND) / MIST_HEIGHT) * t) / 8000
          }
          expect(Math.abs(mist(r, mu, t) - Math.exp(-MIST * depth))).toBeLessThan(0.006)
          expect(shader(r, mu, t)).toBeCloseTo(mist(r, mu, t), 3)
        }
    }
  })
})

describe('the wiring', () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  const numbers = (text: string) =>
    (text.match(/-?\d+\.\d+/g) || []).map((n) => Number(n))

  it("shows the sky through the land's own curve, number for number", () => {
    const shown = engine.slice(
      engine.indexOf('vec3 shown_tone(vec3 v){'),
      engine.indexOf('vec3 unshown(vec3 colour,')
    )
    const land = engine.slice(
      engine.indexOf('vec3 rrtodt(vec3 v){'),
      engine.indexOf('vec3 srgb(vec3 c){')
    )
    expect(numbers(land).length).toBeGreaterThan(20)
    for (const n of numbers(land))
      expect(numbers(shown), `the cloud pass's ${n}`).toContain(n)
    expect(engine).toMatch(
      /renderer\.toneMapping=THREE\.ACESFilmicToneMapping;/
    )
  })

  it('has the dome, the sea and the clouds read the one sky-view table', () => {
    expect(engine).toMatch(
      /vec3 d=normalize\(v_dir\); vec3 col=sky_dome\(d,normalize\(u_sun\),u_dip,u_ovc,u_ovct,u_ovcw,u_sun_col,u_exposure,max\(length\(fwidth\(d\)\),1\.0e-5\)\);/
    )
    expect(engine).toMatch(
      /vec3 skybg=sky_dome\(far,uSun,uDip,uOvc,uOvcT,uOvcW,uSunCol,uExposure,blur\);/
    )
    expect(sea).toMatch(
      /vec3 c=at_sky\(normalize\(d\),normalize\(u_sun\)\)\*u_illuminance;/
    )
    expect(engine).toMatch(
      /sky_view_render\(camera\.position\.y\); {3}\/\/ the sky from this height/
    )
    expect(engine).toMatch(
      /function mirror_bake\(\)\{\n\tsky_view_render\(camera\.position\.y\);/
    )
  })

  it("fogs the lit materials to the sky's own horizon, each frame", () => {
    expect(engine).toMatch(
      /scene\.fog\.color\.setRGB\(r\[0\]\*e,r\[1\]\*e,r\[2\]\*e\); scene\.fog\.density=air_aerosol; \}/
    )
    expect(engine).toMatch(
      /const r=sky_radiance\(air_tables,\[f\.x\*k,0\.03,f\.z\*k\],view\.position\.y,\[sun_dir\.x,sun_dir\.y,sun_dir\.z\],air_aerosol\)/
    )
    // each pass's own view: the world's camera, and the mirrors' rear view for their pass
    expect(engine).toMatch(/\n\tfog_toward\(camera\);\n/)
    expect(engine).toMatch(/_mirror_fog\.copy\(scene\.fog\.color\); fog_toward\(cam\);/)
  })

  it("hazes the lit materials by the air's own extinction between the eye's height and theirs, over the distance", () => {
    const start = engine.indexOf('{ const chunk=THREE.ShaderChunk,')
    const block = engine.slice(
      start,
      engine.indexOf('\n', engine.indexOf('swap("project_vertex"', start))
    )
    const chunks: Record<string, string> = { ...THREE.ShaderChunk }
    new Function('THREE', 'AIR_FOG', 'LIFTED', block)({ ShaderChunk: chunks }, FOG, LIFTED)
    expect(chunks.project_vertex).toContain(`gl_Position = projectionMatrix * mvPosition; ${LIFTED('mvPosition')}`) // and the air bends their light, whatever three draws
    expect(chunks.fog_vertex).toContain(
      'vFogDepth = length( mvPosition.xyz ); vFogHeight = cameraPosition.y + ( vec4( mvPosition.xyz, 0.0 ) * viewMatrix ).y;'
    )
    expect(chunks.fog_pars_vertex).toContain('varying float vFogHeight;')
    expect(chunks.fog_pars_fragment).toContain('varying float vFogHeight;')
    expect(chunks.fog_pars_fragment).toContain(
      'float at_fog(float low, float high, float aerosol)'
    )
    expect(chunks.fog_fragment).toContain(
      'float fogFactor = 1.0 - exp( - at_fog( cameraPosition.y / 1000.0, vFogHeight / 1000.0, fogDensity ) * vFogDepth / 1000.0 );'
    )
    expect(chunks.fog_fragment).toContain(
      'mix( gl_FragColor.rgb, fogColor, fogFactor )'
    ) // the night's patch still finds its line
    expect(THREE.ShaderChunk.fog_fragment).toContain('fogDensity * fogDensity') // the test worked on a copy
    expect(start).toBeLessThan(
      engine.indexOf(
        '.replace("#include <fog_fragment>",THREE.ShaderChunk.fog_fragment'
      )
    ) // swapped before the night's patch reads it
  })

  it('hazes the sea through the air between it and the eye, in linear light, becoming the far sea the dome draws past its rim', () => {
    expect(sea).toMatch(
      /float off; vec3 way=at_straight\(normalize\(v_seen-cameraPosition\),off\);[^\n]*\n\t*if\(dist>70000\.0\) col=mix\(col,sea_far\(way,L\)\*hour,smoothstep\(70000\.0,112000\.0,dist\)\);\n\t*gl_FragColor=vec4\(shown\(sea_air\(way,dist\/1000\.0,col,L,u_cloud_flat,u_shadow_hour\),u_exposure\),1\.0\); \}$/
    )
    expect(engine).toMatch(
      /return mix\(mist,own\*at_between\(AT_GROUND\+u_altitude,d\.y,t\)\+air,at_mist\(AT_GROUND\+u_altitude,d\.y,t\)\); \}/
    )
    expect(engine).toMatch(
      /vec3 col=shown\(sea>0\.0\?sea_air\(d,sea,sea_far\(d,sun\),sun,0\.0,1\.0\):at_sky\(d,sun\)\*u_illuminance\+moon,exposure\);/
    )
    expect(engine).not.toMatch(/u_fog_density|seafog|fog\*0\.88/)
  })

  it('hazes the clouds by what the air between the eye and each sample takes, under a sky with sun in it', () => {
    expect(engine).toMatch(
      /float hz=mix\(1\.0-dot\(at_between\(AT_GROUND\+u_altitude,level,ts\/1000\.0\),vec3\(0\.2126,0\.7152,0\.0722\)\)\*at_mist\(AT_GROUND\+u_altitude,level,ts\/1000\.0\),clamp\(1\.0-exp\(-ts\*ts\*1\.5e-9\),0\.0,0\.985\),uFlat\*uOvc\);/
    )
  })

  it("bakes the air over the place flown in the hour's month: at once for the hour, a slice a frame as the frame moves", () => {
    expect(engine).toMatch(
      /let air_aerosol=aerosol_haze\(theatre\.frame\.latitude,theatre\.frame\.longitude,MOON_DAY\.time\);\nlet air_tables=atmosphere_tables\(air_aerosol\);/
    )
    expect(engine).toMatch(
      /function air_wanted\(\)\{ return aerosol_haze\(theatre\.frame\.latitude,theatre\.frame\.longitude,\(tod_preset===TOD\.night\?MOON_NIGHT:MOON_DAY\)\.time\); \}/
    )
    expect(engine).toMatch(
      /function apply_time_of_day\(t\)\{ const p=TOD\[t\]\|\|TOD\.day; tod_preset=p; air_settle\(true\);/
    )
    expect(engine).toMatch(
      /moment_light\(tod_preset\); moon_place\(tod_preset\); air_settle\(false\); light_settle\(false\); \}/
    )
    expect(engine).toMatch(
      /\tsun_see\(false\); air_step\(\);[^\n]*\n\tsky_view_render\(camera\.position\.y\);/
    )
    expect(engine).toMatch(/u_aerosol:\{value:air_aerosol\}/)
  })

  it('holds the aerosol within its tolerance, bakes at once for the hour, and slices a bake over frames that the newest replaces', () => {
    const lift = (name: string) => {
      const start = engine.indexOf(`function ${name}(`)
      expect(start, name).toBeGreaterThan(0)
      const rest = engine.slice(start)
      return rest.slice(0, /\n(?=\S)/.exec(rest.slice(1))!.index + 1)
    }
    const limits = /const AIR_CHANGE=([\d.]+), AIR_SLICE=([\d.]+);/.exec(engine)
    expect(limits).not.toBeNull()
    let want = 0.1,
      clock = 0,
      whole = 0
    const texture = () => ({
      image: { data: null as unknown },
      needsUpdate: false,
    })
    const uniforms = {
      u_aerosol: { value: 0.1 },
      u_optical: { value: texture() },
      u_scattering: { value: texture() },
    }
    const baked = (a: number) => ({ optical: [a], scattering: [a] })
    const air = new Function(
      'air_wanted',
      'atmosphere_tables',
      'atmosphere_baking',
      'air_halves',
      'atmosphere_uniforms',
      'performance',
      `let air_aerosol=0.1, air_tables=null, air_bake=null; const AIR_CHANGE=${limits![1]}, AIR_SLICE=${limits![2]};
      ${lift('air_apply')}\n${lift('air_settle')}\n${lift('air_step')}
      return { settle:air_settle, step:air_step, aerosol:()=>air_aerosol, baking:()=>air_bake&&air_bake.aerosol }`
    )(
      () => want,
      (a: number) => {
        whole++
        return baked(a)
      },
      function* (a: number) {
        yield
        yield
        yield
        return baked(a)
      },
      (data: number[]) => data,
      uniforms,
      { now: () => (clock += 1) } // each look at the clock a millisecond on: two steps fit a frame's slice
    )
    want = 0.1015 // inside the tolerance: nothing baked
    air.settle(true)
    air.settle(false)
    expect([whole, air.baking()]).toEqual([0, null])
    want = 0.2 // the hour set: at once
    air.settle(true)
    expect([whole, air.aerosol(), uniforms.u_aerosol.value]).toEqual([
      1, 0.2, 0.2,
    ])
    expect([
      uniforms.u_optical.value.image.data,
      uniforms.u_scattering.value.needsUpdate,
    ]).toEqual([[0.2], true])
    want = 0.3 // the frame moved on: a slice a frame, three steps over two frames
    air.settle(false)
    air.step()
    expect([air.aerosol(), air.baking()]).toEqual([0.2, 0.3])
    air.settle(false) // the same aerosol asked for again: the bake under way goes on
    air.step()
    expect([air.aerosol(), air.baking()]).toEqual([0.3, null])
    want = 0.4
    air.settle(false)
    air.step()
    want = 0.5 // moved on again before it finished: the newest replaces it, from its start
    air.settle(false)
    air.step()
    expect([air.aerosol(), air.baking()]).toEqual([0.3, 0.5])
    air.step()
    expect([air.aerosol(), air.baking()]).toEqual([0.5, null])
    expect(whole).toBe(1)
    want = 0.5
    air.settle(false)
    want = 0.6
    air.settle(true) // the hour set over a slice under way
    expect([air.aerosol(), air.baking()]).toEqual([0.6, null])
  })

  it('lights the sky by the hour', () => {
    expect(engine).toMatch(/\tday: {2}\{ sky:4\.5, sun:/)
    expect(engine).toMatch(/\tnight:\{ sky:0\.1, sun:/)
    expect(engine).toMatch(
      /atmosphere_uniforms\.u_exposure\.value=p\.exp; atmosphere_uniforms\.u_illuminance\.value=p\.sky;/
    )
  })
})

describe("the sea's reflection", () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  const shader = engine.slice(engine.indexOf('const TONE='))
  // A GLSL mat3 from its source, column by column, as m[row][column].
  function matrix(name: string) {
    const m = new RegExp(`const mat3 ${name}=mat3\\(([^)]*)\\);`).exec(shader)
    expect(m, `${name} in SKY_SHOWN`).not.toBeNull()
    const v = m![1].split(',').map(Number)
    expect(v).toHaveLength(9)
    return [0, 1, 2].map((r) => [0, 1, 2].map((c) => v[c * 3 + r]))
  }
  const times = (m: number[][], v: number[]) =>
    m.map((row) => row[0] * v[0] + row[1] * v[1] + row[2] * v[2])
  const inm = matrix('inm'), outm = matrix('outm'), outi = matrix('outi'), ini = matrix('ini')
  const fit = (v: number) =>
    (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.432951) + 0.238081)
  const clamp = (v: number) => Math.min(Math.max(v, 0), 1)
  // shown() and unshown() as the shader writes them, on the source's own matrices.
  const shown = (colour: number[], exposure: number) =>
    times(outm, times(inm, colour.map((c) => (c * exposure) / 0.6)).map(fit))
      .map(clamp)
      .map((c) => (c < 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055))
  const unshown = (colour: number[], exposure: number) => {
    const c = colour.map(clamp).map((c) => (c < 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    const v = times(outi, c).map(clamp).map((y) => {
      const a = 1 - 0.983729 * y, b = 0.0245786 - 0.432951 * y, k = -(0.000090537 + 0.238081 * y)
      return (-b + Math.sqrt(b * b - 4 * a * k)) / (2 * a)
    })
    return times(ini, v).map((x) => (Math.max(x, 0) * 0.6) / exposure)
  }

  it('undoes the curve the sky is shown through', () => {
    for (const [m, n] of [[outi, outm], [ini, inm]])
      for (let r = 0; r < 3; r++)
        for (let c = 0; c < 3; c++)
          expect(m[r][0] * n[0][c] + m[r][1] * n[1][c] + m[r][2] * n[2][c]).toBeCloseTo(r === c ? 1 : 0, 5)
    expect(shader).toMatch(
      /vec3 a=1\.0-0\.983729\*y, b=0\.0245786-0\.4329510\*y, k=-\(0\.000090537\+0\.238081\*y\);/
    )
    expect(shader).toMatch(/vec3 shown_tone\(vec3 v\)\{ vec3 a=v\*\(v\+0\.0245786\)-0\.000090537; vec3 b=v\*\(0\.983729\*v\+0\.4329510\)\+0\.238081;/)
    // Light the screen can show comes back exactly; a colour past the display's gamut or white is clipped by shown() and cannot.
    for (const light of [[0.01, 0.01, 0.01], [0.02, 0.04, 0.07], [0.05, 0.1, 0.2], [0.2, 0.2, 0.2], [0.3, 0.35, 0.5], [1.2, 1.0, 0.8]]) {
      const display = shown(light, 1.05)
      for (const c of display) { expect(c).toBeGreaterThan(0); expect(c).toBeLessThan(1) }
      const back = unshown(display, 1.05)
      for (let i = 0; i < 3; i++) expect(back[i] / light[i]).toBeCloseTo(1, 3)
    }
  })

  it("bakes the sky the cockpit and the mirrors reflect as its own light, the dome's display undone through the curve", () => {
    const bake = /fragmentShader:sky_mat\.fragmentShader\.replace\("([^"]+)","([^"]+)"\)/.exec(engine)
    expect(bake).not.toBeNull()
    const [, from, to] = bake!
    // the dome's own shader writes what the bake replaces, once, and carries unshown()
    const dome = engine.slice(engine.indexOf('const sky_mat = new THREE.ShaderMaterial('), engine.indexOf('const sky = new THREE.Mesh('))
    expect(dome.split(from).length - 1).toBe(1)
    expect(dome).toContain('`+SKY_SHOWN+`')
    expect(to).toBe('gl_FragColor=vec4(unshown(col*u_blackout,u_exposure),1.0);')
    expect(engine).toContain('u_exposure),1.0);").replace(SKY_GRAIN,"") });')   // and without the grain laid for the screen's levels
    // undoing the sRGB alone leaves the curve's saturation in the light: a dim
    // clear sky (CIE D150 in linear sRGB) taken back that way comes out bluer
    // than any daylight, through the curve as it went in
    const sky = [0.073, 0.1, 0.167]
    const srgb = (c: number) => (c < 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    const display = shown(sky, 1.05), wrong = display.map(srgb), right = unshown(display, 1.05)
    expect(wrong[0] / wrong[1]).toBeLessThan(0.66)
    expect(wrong[2] / wrong[1]).toBeGreaterThan(1.85)
    for (let i = 0; i < 3; i++) expect(right[i] / sky[i]).toBeCloseTo(1, 3)
  })

  it('adds the sky to the water in linear light, not as displayed colours', () => {
    expect(sea).toMatch(/vec3 water=reflectance\*falling\*0\.3183;/)
    expect(sea).toMatch(/vec3 col=mix\(water,sky,F\);/)
    expect(sea.match(/\bshown\(/g)).toHaveLength(1) // to the display once, at the last
    expect(sea).not.toMatch(/unshown\(/)
  })

  it('gives a ray reflected down the next wave: its water, and some of the sky that mirrors in turn', () => {
    expect(sea).toMatch(/above=sky_light\(vec3\(R\.x,abs\(R\.y\)\+0\.02,R\.z\)\), sky=mix\(mix\(water,above,0\.35\),above,aloft\)/)
    expect(sea).toMatch(/aloft=clear_of\(up,length\(R\.xz\)/)
    expect(sea).toMatch(/float up=max\(R\.y,0\.0\)|, up=max\(R\.y,0\.0\)/)
  })

  it('turns to the facets the eye sees: how much of the patch they show it, and their mean slope, at every angle', () => {
    const start = FACETS.indexOf('out float shows){') + 'out float shows){'.length, end = FACETS.indexOf('return normalize(', start)
    expect(FACETS.slice(end)).toMatch(/^return normalize\(vec3\(lean\+V\.xz\*\(variance\*P\),1\.0\)\.xzy\); \}/)
    const mills = /float mills\(float t\)\{ return ([^;]+); \}/.exec(FACETS)
    expect(mills).not.toBeNull()
    // in the plane the eye looks along: rise and run are its direction's, lean the patch's slope toward it
    const facets = new Function('rise', 'run', 'lean', 'variance', `const { max, min, sqrt, exp } = Math, clamp = (v, a, b) => min(max(v, a), b), mills = (t) => ${mills![1]}; let shows;
      ${FACETS.slice(start, end).replace(/dot\(lean,V\.xz\)/g, 'lean*run').replace(/length\(V\.xz\)/g, 'run').replace(/V\.y/g, 'rise').replace(/\bfloat /g, 'let ')}
      return { shows, slope: lean + run * variance * P };`) as (rise: number, run: number, lean: number, variance: number) => { shows: number; slope: number }
    for (const variance of [0.002, 0.01, 0.05])
      for (const degrees of [3, 8, 20, 45, 80])
        for (const lean of [-0.15, 0, 0.1]) {
          const rise = Math.sin((degrees * Math.PI) / 180), run = Math.cos((degrees * Math.PI) / 180)
          let shows = 0, slope = 0
          const n = 20000
          for (let i = 0; i < n; i++) {
            const tilt = lean + normal((i + 0.5) / n) * Math.sqrt(variance), seen = Math.max(rise + tilt * run, 0) / n
            shows += seen; slope += seen * tilt
          }
          if (shows < 1e-3) continue // turned away: nothing of it is drawn
          const got = facets(rise, run, lean, variance), where = `${degrees} degrees, lean ${lean}, variance ${variance}`
          expect(got.shows / shows, where).toBeGreaterThan(0.93)
          expect(got.shows / shows, where).toBeLessThan(1.07)
          expect(Math.abs(got.slope - slope / shows), where).toBeLessThan(0.02)
        }
  })
})

describe("the sun's glint", () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  // lift cuts one top-level function out of the source, keeping its closing brace.
  function lift(name: string): string {
    const start = engine.indexOf(`function ${name}(`)
    expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
    const rest = engine.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    if (!end) return rest
    const cut = end.index + 1
    return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut)
  }
  // A scalar GLSL function's body, run as JavaScript: its vectors as {x, y}.
  function body(name: string, names: string[]) {
    const m = new RegExp(`float ${name}\\([^)]*\\)\\{ (.*?;) \\}`).exec(sea + FACETS)
    expect(m, `${name} in the sea's shader`).not.toBeNull()
    return new Function(...names, m![1].replace(/\bfloat /g, 'let ').replace(/\b(exp|sqrt|min|max|pow)\(/g, 'Math.$1(')
      .replace('dot(miss*miss,1.0/variance)', '(miss.x*miss.x/variance.x+miss.y*miss.y/variance.y)')
      .replace(/\bmills\(/g, '__mills(')) as (...values: unknown[]) => number
  }
  const upright = (x: number) => Math.exp(-0.5 * x * x) / Math.sqrt(2 * Math.PI)
  // the share of a standard normal past x, by its own integral
  const past = (x: number) => { let sum = 0; const n = 4000, top = 10; for (let i = 0; i < n; i++) sum += upright(x + ((i + 0.5) / n) * top) * (top / n); return sum }

  it("reflects the beam by Cox-Munk's slope density, which integrates to one, split along the weather's wind", () => {
    const leaned = body('leaned', ['miss', 'variance'])
    for (const variance of [{ x: 0.0413, y: 0.0278 }, { x: 0.004, y: 0.003 }, { x: 0.02, y: 0.02 }]) {
      let sum = 0
      const step = 0.004
      for (let x = -1.5; x <= 1.5; x += step)
        for (let y = -1.5; y <= 1.5; y += step) sum += leaned({ x, y }, variance) * step * step
      expect(sum, JSON.stringify(variance)).toBeCloseTo(1, 3)
    }
    expect(sea).toMatch(/vec2 winded\(vec2 v\)\{ return vec2\(dot\(v,u_downwind\),dot\(v,vec2\(-u_downwind\.y,u_downwind\.x\)\)\); \}/)
    expect(sea).toMatch(/float density=leaned\(winded\(aim-lean\),hidden\+0\.0006\)/)
  })

  it("takes the sea's roughness from the weather's wind, by day and by night", () => {
    const slopes = (wind: { x: number; z: number }) => {
      const square = { x: 0, y: 0, set(x: number, y: number) { this.x = x; this.y = y } }
      new Function('weather', 'downwind', 'atmosphere_uniforms', 'apply_waves', `${lift('apply_wind')}\napply_wind();`)(
        () => ({ wind }), { value: { set() {} } }, { u_mean_square: { value: square } }, () => {})
      return square
    }
    // Cox-Munk's mean square slopes, 3.16e-3 U along the wind and 0.003 + 1.92e-3 U across it, at the trades and in a calm
    const speed = Math.hypot(12.12, 4.41)
    expect(slopes({ x: -12.12, z: 4.41 }).x).toBeCloseTo(3.16e-3 * speed, 2)
    expect(slopes({ x: -12.12, z: 4.41 }).y).toBeCloseTo(0.003 + 1.92e-3 * speed, 9)
    expect(slopes({ x: 0, z: 0 }).y).toBeCloseTo(0.003, 9)
    expect(slopes({ x: 0, z: 0 }).x).toBeGreaterThan(0) // no slope variance is a division by nothing
    expect(engine).toMatch(/u_mean_square:\{value:new THREE\.Vector2\(0\.041,0\.028\)\}/)
  })

  it("widens the reflection and the glint by the slopes a pixel cannot show, whatever it can", () => {
    expect(sea).toMatch(/vec2 hidden=max\(u_mean_square-kept,vec2\(0\.0012\)\)/)
    expect(sea).toMatch(/kept\+=held\(print\)\*share\.x\*share\.x;/)   // of the near sea's waves
    const far = /kept\+=vec2\(([\d.]+),([\d.]+)\)\*dot\(steep\*steep,vec3\(octave_kept\(0,print\),octave_kept\(1,print\),octave_kept\(2,print\)\)\)\*share\.y\*share\.y;/.exec(sea)
    expect(far, "and of the far sea's").not.toBeNull()
    // whose slopes along their texture's own axis and across it are the texture's
    const data = detail(), c = Math.cos(0.29), s = Math.sin(0.29)
    let along = 0, across = 0
    for (let i = 0; i < data.length; i += 4) { const x = (data[i] / 255) * 2 - 1, z = (data[i + 1] / 255) * 2 - 1; along += (c * x + s * z) ** 2; across += (c * z - s * x) ** 2 }
    expect((along * 4) / data.length).toBeCloseTo(Number(far![1]), 2)
    expect((across * 4) / data.length).toBeCloseTo(Number(far![2]), 2)
    expect(sea).toMatch(/share=vec2\(1\.0-rolling,rolling\)\*whole;/)
  })

  it('hides no more of a ray than Smith says other waves stand before', () => {
    const mills = body('mills', ['t'])
    for (const x of [0, 0.5, 1, 2, 3]) expect(mills(x) * upright(x) / past(x), `t ${x}`).toBeCloseTo(1, 1)
    const clear = body('clear_of', ['rise', 'run', 'deviation', '__mills'])
    for (const degrees of [1, 5, 15, 40]) {
      const rise = Math.sin((degrees * Math.PI) / 180), run = Math.cos((degrees * Math.PI) / 180), deviation = 0.187
      const n = rise / (run * deviation)
      const smith = 1 / (1 + upright(n) / n - past(n))
      expect(clear(rise, run, deviation, mills), `${degrees} degrees up`).toBeCloseTo(smith, 1)
    }
    expect(clear(1, 0, 0.187, mills)).toBe(1)
  })

  it('adds the glint to the sea in linear light, from the hour\'s own beam', () => {
    expect(sea).toMatch(
      /col\+=u_beam\*u_glitter\*level\*\(1\.0-u_cloud_flat\)\*fresnel\(max\(dot\(H,V\),0\.0\)\)\*density\*tilt\*tilt\/\(4\.0\*max\(shows,0\.03\)\)\*clear_of\(/
    )
    expect(sea).toMatch(/tilt=1\.0\+dot\(aim,aim\);/)
    expect(engine).toMatch(/ocean_mat\.uniforms\.u_beam\.value\.copy\(sun\.color\)\.multiplyScalar\(p\.sunI\);/)
  })

  it('gathers it on a few of the pixel\'s own facets where the setting pays for them, as much light as before', () => {
    expect(sea).toMatch(/if\(u_facets>0&&density>0\.02\)\{[^\n]*density=0\.0;[^\n]*\n\t*for\(int i=0;i<u_facets;i\+\+\)/)
    expect(sea).toMatch(/density\+=leaned\(winded\(own-leant\*steeper\),finer\)\/float\(u_facets\);/)
  })

  // the ripples' texture as the engine bakes it
  const detail = () => {
    const THREE = { DataTexture: function (this: { image: { data: Uint8Array } }, data: Uint8Array) { this.image = { data } }, RGBAFormat: 0, RepeatWrapping: 0, LinearFilter: 0, LinearMipmapLinearFilter: 0 }
    return (new Function('THREE', 'renderer', `${lift('build_water_detail')}\nreturn build_water_detail();`)(
      THREE, { capabilities: { getMaxAnisotropy: () => 2 } }) as { image: { data: Uint8Array } }).image.data
  }

  it('bakes the ripples from their tables as a cosine or sine per wave per texel made them', () => {
    // the digest of the texture made with Math.cos and Math.sin of each wave's phase at each texel
    expect(createHash('sha256').update(detail()).digest('hex')).toBe('2988de75654a6ea6e9371350810ac65165e643169e787199f6c13c7e35b98576')
  })
})

describe('the sun', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const shader = engine.slice(engine.indexOf('const SKY_SHOWN='), engine.indexOf('const sky_mat'))

  it('is drawn its own size, 0.53 degrees across, with a pixel-soft edge', () => {
    const m = /float a=length\(cross\(from,u_sun_place\)\), disc=dot\(from,u_sun_place\)>0\.0&&sea<=0\.0\?1\.0-smoothstep\(([\d.]+)-blur,\1\+blur,a\):0\.0;/.exec(shader)
    expect(m, 'the disc in sky_dome').not.toBeNull()
    expect(shader).toMatch(/return col\+suncol\*u_sun_tint\*1\.4\*disc\*u_sun_disc; \}/)   // by night the slot holds the moon's face instead
    const radius = Number(m![1])
    expect(Math.asin(radius) * 2 * (180 / Math.PI)).toBeCloseTo(0.533, 2)   // the sun's mean angular diameter from the Earth
    // The disc against the angle from the sun, as the shader draws it, at a pixel of 0.09 degrees.
    const smooth = (a: number, b: number, x: number) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t) }
    const disc = (degrees: number, blur: number) => {
      const r = (degrees * Math.PI) / 180
      return Math.cos(r) > 0 ? 1 - smooth(radius - blur, radius + blur, Math.sin(r)) : 0
    }
    const pixel = (0.0885 * Math.PI) / 180
    expect(disc(0, pixel)).toBe(1)
    expect(disc(0.15, pixel)).toBe(1)
    expect(disc(0.27, pixel)).toBeGreaterThan(0.3)
    expect(disc(0.27, pixel)).toBeLessThan(0.7)
    expect(disc(0.45, pixel)).toBe(0)
    expect(disc(180, pixel)).toBe(0)
  })

  it('takes each pixel\'s angle outside any branch, where its derivatives hold', () => {
    expect(engine).toMatch(/vec3 ray=normalize\(fp\.xyz\/fp\.w-uCamPos\); float blur=max\(length\(fwidth\(ray\)\),1\.0e-5\);/)
  })

  it('draws no glow of its own: the air\'s is in the sky, and its reflection is the glint', () => {
    const dome = shader.slice(shader.indexOf('vec3 sky_dome('), shader.indexOf('}`;'))
    expect(dome.length).toBeGreaterThan(200)
    expect(dome, 'a power of the angle to the sun is a drawn glow').not.toMatch(/pow\(/)
    expect(engine).not.toMatch(/pow\(s,14\.0\)\*0\.07/)
  })
})

describe("the sun's glare", () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const pass = engine.slice(engine.indexOf('const glare_mat='), engine.indexOf('function glare_render('))
  const linear = (hex: number) => [16, 8, 0].map((shift) => { const c = ((hex >> shift) & 255) / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4 })
  const luma = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
  const smooth = (a: number, b: number, x: number) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t) }

  it("lays the CIE's veil over the view for a young pilot, from the sun's own beam: white near the sun, fading over tens of degrees", () => {
    const cie = /vec3 veil=u_veil\*\(10\.0\/\(angle\*angle\*angle\)\+\(5\.0\/\(angle\*angle\)\+([\d.]+)\/angle\)\*([\d.]+)\+([\d.]+)\)\*seen;/.exec(pass)
    expect(cie, 'the CIE 146:2002 glare equation').not.toBeNull()
    const pigment = 0.5, age = 25
    expect(Number(cie![1])).toBeCloseTo(0.1 * pigment, 9)
    expect(Number(cie![2])).toBeCloseTo(1 + (age / 62.5) ** 4, 4)
    expect(Number(cie![3])).toBeCloseTo(0.0025 * pigment, 9)
    const hold = /float angle=max\(degrees\(atan\(length\(cross\(ray,u_sun\)\),dot\(ray,u_sun\)\)\),([\d.]+)\);/.exec(pass)
    expect(hold, 'the angle, held at the disc').not.toBeNull()
    expect(pass).toContain('angle=sqrt(angle*angle+u_core*u_core);')   // the sun's own angle by day, when u_core is 0 (moon_place)
    expect(Number(hold![1])).toBeCloseTo((Math.asin(0.004651) * 180) / Math.PI, 2)
    expect(engine).toContain('if(day) glare_mat.uniforms.u_veil.value.copy(sun_glare); else')   // by day the veil's source is the sun's own beam (sun_air)
    // Against white paint under the same day light (TOD.day): the beam, and flat ground's light over pi.
    const day = /\tday: {2}\{ sky:[\d.]+, sun:\[([\d.]+),([\d.]+),([\d.]+)\], sunCol:(0x[0-9a-f]+), sunI:([\d.]+),.*?hs:(0x[0-9a-f]+),.*?hi:([\d.]+),\s*ac:(0x[0-9a-f]+),\s*ai:([\d.]+),/.exec(engine)
    expect(day, 'TOD.day').not.toBeNull()
    const [x, y, z] = [1, 2, 3].map((i) => Number(day![i])), up = y / Math.hypot(x, y, z)
    const beam = Number(day![5]) * luma(linear(Number(day![4])))
    const paint = (beam * up + Number(day![7]) * luma(linear(Number(day![6]))) + Number(day![9]) * luma(linear(Number(day![8])))) / Math.PI
    const spread = (t: number) => 10 / t ** 3 + (5 / t ** 2 + Number(cie![1]) / t) * Number(cie![2]) + Number(cie![3])
    const veil = (degrees: number) => (beam * spread(degrees)) / paint
    expect(veil(6)).toBeGreaterThan(0.45)
    expect(veil(6)).toBeLessThan(0.65)
    expect(veil(10)).toBeCloseTo(0.185, 1)
    expect(veil(20)).toBeLessThan(0.06)
    expect(veil(30)).toBeLessThan(0.03)
    expect(spread(10) / (10 / 10 ** 2), 'a third under Holladay at 10 degrees').toBeLessThan(0.75)
  })

  it("takes the glare by the share of the sun's light the cloud before it passes, and away where the jet or the canopy hides its disc", () => {
    const share = /vec4 cloud=u_clouded>0\.5\?texture2D\(u_cloud,p\/u_size\):vec4\(0\.0,0\.0,0\.0,1\.0\);\s*float through=max\(cloud\.a-([\d.]+),0\.0\)\/([\d.]+);/.exec(pass)
    expect(share, "the cloud's share in lit()").not.toBeNull()
    expect(Number(share![1])).toBeGreaterThanOrEqual(Number(/if\(t>t1\|\|tr<([\d.]+)\) break;/.exec(engine)![1]))   // thick cloud, where the march stops, passes nothing
    expect(Number(share![1]) + Number(share![2])).toBeCloseTo(1, 9)   // and a clear sky all of it
    const m = /if\(u_sun_disc>0\.5\)\{ vec3 c=f\/\(cloud\.rgb\+min\(u_disc\*u_sun_tint\*1\.4,vec3\(1\.0\)\)\*cloud\.a\); return through\*smoothstep\(([\d.]+),([\d.]+),min\(c\.r,min\(c\.g,c\.b\)\)\); \}/.exec(pass)
    expect(m, 'the day branch of lit()').not.toBeNull()
    // a pixel over the disc, behind a cloud of a light (premultiplied, as displayed) and a transmittance
    const lit = (pixel: number[], cloud = 0, passes = 1) => {
      const expected = linear(0xfff3da).map((c) => cloud + Math.min(c * 1.4, 1) * passes)
      return (Math.max(passes - Number(share![1]), 0) / Number(share![2])) * smooth(Number(m![1]), Number(m![2]), Math.min(...pixel.map((c, i) => c / 255 / expected[i])))
    }
    expect(lit([255, 255, 255])).toBe(1)   // the day's disc, unhidden
    expect(lit([163, 166, 179])).toBe(0)   // the bright haze beside it
    const behind = (passes: number) => { const cloud = 0.85 * (1 - passes), pixel = Math.round(255 * (cloud + passes)); return lit([pixel, pixel, pixel], cloud, passes) }
    for (const [passes, want] of [[0.9, 0.9], [0.5, 0.485], [0.1, 0.072]]) expect(behind(passes)).toBeCloseTo(want, 2)   // wisps, thin to thick: the glare sinks with the light they pass
    expect(behind(0.03)).toBe(0)   // thick cloud
    expect(lit([120, 122, 125], 0.2, 0.75)).toBe(0)   // a jet behind a wisp, before the sun
    expect(engine).toContain('glare_mat.uniforms.u_cloud.value=rt_hist[hist_write].texture; glare_mat.uniforms.u_clouded.value=1;')   // the clouds the frame was drawn with
    expect(engine).toContain('} else { glare_mat.uniforms.u_clouded.value=0; vapour_surfaces();')   // and none when it was drawn without
    expect(pass).toMatch(/float disc=0\.2\*\(lit\(u_at\)\+lit\(u_at\+vec2\(u_radius\*0\.5,0\.0\)\)\+lit\(u_at-vec2\(u_radius\*0\.5,0\.0\)\)\+lit\(u_at\+vec2\(0\.0,u_radius\*0\.5\)\)\+lit\(u_at-vec2\(0\.0,u_radius\*0\.5\)\)\);/)
    expect(engine).toMatch(/u\.u_inside\.value=ahead\?THREE\.MathUtils\.smoothstep\(Math\.min\(x,w-x,y,h-y\),0\.0,u\.u_radius\.value\*3\.0\):0\.0;/)
  })

  it('comes on smoothly as the sun nears the screen: off it, the clouds\' shadow map says whether it is hidden', () => {
    expect(pass).toMatch(/float open=clear\(\), seen=mix\(open,u_shadow_deck\.z>0\.0\?min\(open,disc\):disc,u_inside\)\*smoothstep\(-0\.174,0\.174,dot\(u_forward,u_sun\)\);/)
    expect(pass).toContain('if(u_shadow_deck.z>0.0){ float below=cloud_shadow_below(u_eye); return below<1.0?exp(-15.0*below):0.0; }')   // none beneath a deck, and none to see from halfway up inside it
    expect(pass).toMatch(/if\(u_shadow_patch\.w<=0\.0\) return 1\.0;/)
    expect(pass).toMatch(/return mix\(open,1\.0,smoothstep\(u_shadow_deck\.x,u_shadow_deck\.y,u_eye\.y\)\); \}/)
    // the ground point whose sun line runs through the eye, by the shadow map's own projection
    const ground = 'u_shadow_sun.xz*(world.y/max(u_shadow_sun.y,0.05))'
    expect(engine).toContain(ground)
    expect(pass).toContain(ground.replace(/world/g, 'u_eye'))
    expect(engine).toMatch(/u_sun:\{value:sun_dir\}, u_disc:\{value:col_sundisc\}, \.\.\.cloud_shadow_uniforms,/)
    expect(engine).toMatch(/camera\.getWorldDirection\(u\.u_forward\.value\);/)
  })

  it('adds it in linear light, as the change it makes, over everything drawn', () => {
    expect(pass).toMatch(/vec3 col=frame\+shown\(base\+veil,u_exposure\)-shown\(base,u_exposure\);/)
    expect(pass).toMatch(/vec3 base=unshown\(frame,u_exposure\);/)
    expect(pass).toContain('col+=grain(gl_FragCoord.xy+vec2(47.0,17.0))*smoothstep(0.0,1.0/255.0,col-frame);')   // spread over the screen's levels only where it adds light: black stays black
    expect(engine).toMatch(/renderer\.render\(scene,cockpit_cam\); renderer\.autoClear=true;\n(?:\t\t[^\n]*\n)*\t\}\n\tif\(!glare_off\) glare_render\(\);\n\}/)   // every frame, last: after the cockpit pass and its own bookkeeping (the detailed cockpit's cost and its sun put back, #302)
  })
})

// The moon (#90) at the hour's fixed moment: its face added to the sky's light before the tone,
// placed and lit by moon_place from moon.ts, with the glare's source set to match.
describe('the moon', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const shader = engine.slice(engine.indexOf('const MOON='), engine.indexOf('const sky_mat'))
  function lift(name: string): string {
    const start = engine.indexOf(`function ${name}(`)
    expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
    const rest = engine.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    if (!end) return rest
    const cut = end.index + 1
    return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut)
  }
  // moon_place run against stand-ins for the uniforms it sets
  function place(hour: 'day' | 'night') {
    const gain = /const MOON_NIGHT_GAIN=([\d.]+);/.exec(engine)
    expect(gain, 'MOON_NIGHT_GAIN').not.toBeNull()
    const v = () => new THREE.Vector3()
    const atmosphere = { u_moon: { value: null }, u_moon_dir: { value: v() }, u_moon_right: { value: v() }, u_moon_up: { value: v() }, u_moon_gain: { value: v() }, u_moon_radius: { value: 0 }, u_sun_disc: { value: -1 } }
    const glare = { uniforms: { u_moon_mean: { value: new THREE.Color() }, u_veil: { value: new THREE.Color() }, u_core: { value: -1 } } }
    const ocean = { uniforms: { u_beam: { value: new THREE.Color(2.4, 2.2, 1.9) } } }
    const glow = /const MOON_GLOW=([\d.]+), MOON_GLOW_CORE=([\d.]+);/.exec(engine)
    expect(glow, 'MOON_GLOW').not.toBeNull()
    const TOD = { day: { sky: 4.5 }, night: { sky: 0.1 } }
    const sun = new THREE.Vector3(0, 0.866, 0.5).normalize()
    const theatre = { frame: tangent(OBSERVER.latitude * DEGREE, OBSERVER.longitude * DEGREE) } // the engine's frame over where the moments were seen from
    new Function('THREE', 'TOD', 'MOON_DAY', 'MOON_NIGHT', 'MOON_NIGHT_GAIN', 'MOON_GLOW', 'MOON_GLOW_CORE', 'atmosphere_uniforms', 'moon_faces', 'sun_place', 'glare_mat', 'sun_glare', 'sky_moon', 'sky_seen', 'theatre',
      `const _moon_up=new THREE.Vector3();\n${lift('moon_place')}\nmoon_place(TOD.${hour});`)(
      THREE, TOD, MOON_DAY, MOON_NIGHT, Number(gain![1]), Number(glow![1]), Number(glow![2]), atmosphere, { day: 'day face', night: 'night face' }, sun, glare, ocean.uniforms.u_beam.value, sky_moon, sky_seen, theatre)
    return { u: atmosphere, glare: glare.uniforms, beam: ocean.uniforms.u_beam.value, sun, gain: Number(gain![1]), glow: Number(glow![1]), core: Number(glow![2]) }
  }

  it('is dimmed and reddened, and the sun before it, by the air it stands low in: none at the slot the hours are set for, all once it has set', () => {
    const made = tables(haze(OBSERVER.latitude, OBSERVER.longitude, MOON_DAY.time))
    const air = (hour: 'day' | 'night', elevation: number, height = 100) => {
      const u = { u_sun_tint: { value: new THREE.Color() } }, veil = new THREE.Color(), beam = new THREE.Color(2.4, 2.2, 1.9), glare = new THREE.Color()
      const TOD = { day: { sun: [0, 0.866, 0.5] }, night: {} }, e = elevation * DEGREE
      new Function('TOD', 'tod_preset', 'air_tables', 'air_sunlight', 'camera', 'sun_dir', 'sun_left', 'sun_glare', 'sun_beam', 'atmosphere_uniforms', 'glare_mat', 'MOON_GLOW', `${lift('sun_air')}\nsun_air();`)(
        TOD, TOD[hour], made, sunlight, { position: { y: height } }, { x: 0, y: Math.sin(e), z: Math.cos(e) }, new THREE.Color(), glare, beam, u, { uniforms: { u_veil: { value: veil } } }, 0.0033)
      return { veil: veil.toArray(), glare: glare.toArray(), tint: u.u_sun_tint.value.toArray(), beam: beam.toArray() }
    }
    const noon = air('day', 60), low = air('day', 5), rim = air('day', 0), set = air('day', -2)
    noon.veil.forEach((v, i) => expect(v).toBeCloseTo(noon.beam[i], 4))
    noon.tint.forEach((v) => expect(v).toBeCloseTo(1, 4))
    expect(noon.glare).toEqual(noon.veil) // the glass's beam and the glare's are one
    expect(air('day', 80).veil).toEqual(noon.beam) // never more than the hour was set for
    expect(low.veil[0]).toBeLessThan(noon.veil[0])
    expect(rim.veil[0]).toBeLessThan(low.veil[0] / 3)
    for (const at of [low, rim]) { expect(at.tint[0]).toBe(1); expect(at.tint[1]).toBeLessThan(1); expect(at.tint[2]).toBeLessThan(at.tint[1]) }
    expect(set.veil).toEqual([0, 0, 0])
    expect(air('night', 60).veil[0]).toBeCloseTo(0.0033, 6)
    expect(air('night', 0).veil[0]).toBeLessThan(0.0033 / 5)
  })

  it("adds its light to the sky's before the tone, through the air in front of it", () => {
    expect(shader).toContain(
      'vec3 moon=moon_light(from,blur)*at_transmittance(AT_GROUND+u_altitude,max(d.y,0.0));'
    )
    expect(shader).toContain(
      'vec3 col=shown(sea>0.0?sea_air(d,sea,sea_far(d,sun),sun,0.0,1.0):at_sky(d,sun)*u_illuminance+moon,exposure);'
    )
    expect(shader).toContain(
      '`+TONE+`\n\t`+MOON+`'
    )
  })

  it("lays the face on the sky by the image's right and up, a disc its own size, read at the mip a pixel resolves", () => {
    expect(shader).toContain('vec2 p=vec2(dot(d,u_moon_right),dot(d,u_moon_up))/u_moon_radius;')
    expect(shader).toContain('float edge=(1.0-smoothstep(1.0-blur/u_moon_radius,1.0+blur/u_moon_radius,length(p)))*step(0.0,dot(d,u_moon_dir));')
    expect(shader).toContain('float lod=log2(max(blur*${MOON_SIZE}.0/(2.0*u_moon_radius),1.0));')
    expect(shader).toContain('return textureLod(u_moon,clamp(p*0.5+0.5,0.0,1.0),lod).rgb*u_moon_gain*edge; }')
    expect(engine).toContain('t.colorSpace=THREE.SRGBColorSpace;')   // the images are sRGB-encoded linear light
  })

  it("puts the noon's crescent where it stood, at its true light against the sky, beside the sun's disc", () => {
    const { u, glare } = place('day')
    expect(u.u_moon.value).toBe('day face')
    expect(u.u_sun_disc.value).toBe(1)
    expect(u.u_moon_radius.value).toBe(MOON_DAY.radius)
    for (const [got, want] of [[u.u_moon_dir.value, MOON_DAY.direction], [u.u_moon_up.value, MOON_DAY.up], [u.u_moon_right.value, MOON_DAY.right]] as const)
      got.toArray().forEach((c, i) => expect(c).toBeCloseTo(want[i], 5))
    expect(u.u_moon_gain.value.x).toBeCloseTo(MOON_DAY.scale * 4.5, 9)   // radiance per unit sun light, in the sky table's units
    expect(glare.u_core.value).toBe(0)   // held level only at its disc
  })

  it('puts the full moon in the slot the night is lit from, shown as an adapted eye sees it, with a glow that leaves its disc and its seas to be seen', () => {
    const { u, glare, sun, gain, glow, core } = place('night')
    expect(u.u_moon.value).toBe('night face')
    expect(u.u_sun_disc.value).toBe(0)
    expect(u.u_moon_dir.value.toArray()).toEqual(sun.toArray())
    expect(Math.abs(u.u_moon_up.value.dot(sun))).toBeLessThan(1e-9)   // the frame squared to the slot, 0.1 degrees from the moment's own place
    expect(u.u_moon_right.value.distanceTo(new THREE.Vector3().crossVectors(sun, u.u_moon_up.value))).toBeLessThan(1e-9)
    expect(u.u_moon_gain.value.x).toBe(gain)
    const mean = MOON_NIGHT.mean * gain
    expect(glare.u_moon_mean.value.r).toBeCloseTo(mean, 9)
    expect(glare.u_core.value).toBe(core)
    const veil = (degrees: number) => { const a = Math.hypot(Math.max(degrees, 0.27), core); return glow * (10 / a ** 3 + (5 / a ** 2 + 0.05 / a) * 1.0256 + 0.00125) }
    expect(veil(0)).toBeLessThan(mean / 5)   // under the disc's own light
    expect(veil(0.27) / veil(0)).toBeCloseTo(1, 2)   // level across it, so its edge stays its own
    expect(veil(1)).toBeGreaterThan(20 * mean * Math.PI * MOON_NIGHT.radius ** 2 * 15)   // and many times the glow of a disc no brighter than the screen's
  })

  it('is placed with every hour', () => {
    expect(engine).toContain('atmosphere_uniforms.u_illuminance.value=p.sky; moon_place(p);')
  })

  it('tells the night moon unhidden by its own mean light: its seas pass, a jet across it does not', () => {
    const pass = engine.slice(engine.indexOf('const glare_mat='), engine.indexOf('function glare_render('))
    const m = /return through\*smoothstep\(([\d.]+),([\d.]+),dot\(f,vec3\(1\.0\)\)\/dot\(cloud\.rgb\+shown\(u_moon_mean,u_exposure\)\*cloud\.a,vec3\(1\.0\)\)\); \}/.exec(pass)
    expect(m, 'the night branch of lit()').not.toBeNull()
    const smooth = (a: number, b: number, x: number) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t) }
    const lit = (ratio: number) => smooth(Number(m![1]), Number(m![2]), ratio)
    expect(lit(1)).toBe(1)
    expect(lit(0.8)).toBe(1)   // its darkest seas, as the tone shows them at the night's gain
    expect(lit(0.1)).toBe(0)   // a jet or the canopy frame
  })
})
