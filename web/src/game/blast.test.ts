// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { BLAST_REACH } from './audio'
import { blast_plan, Blasts, column, LADDER, magnitude, raised, RAISED, REFERENCE, SOUND } from './blast'
import { ORDNANCE } from './stores'

// engine.ts cannot be imported (WebGL at module scope): the scenario's engine
// half is read from its source, and lift cuts one top-level function out.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

describe('the explosion scenario reads its plan from the URL', () => {
  it('is off unless asked for', () => {
    expect(blast_plan(null)).toBeNull()
  })

  it('flies the ladder, close to far and then a death, for 1 or an empty value', () => {
    const ladder = [
      { distance: 9, death: false },
      { distance: 150, death: false },
      { distance: 600, death: false },
      { distance: 3000, death: false },
      { distance: 9, death: true },
    ]
    expect(blast_plan('1')).toEqual(ladder)
    expect(blast_plan('')).toEqual(ladder)
    expect(blast_plan(LADDER)).toEqual(ladder)
  })

  it('takes a list of its own and drops what no burst can be', () => {
    expect(blast_plan(' 20, 600 ,Death')).toEqual([
      { distance: 20, death: false },
      { distance: 600, death: false },
      { distance: 9, death: true },
    ])
    // Nothing closer than a metre, nothing past where a burst is heard at all.
    expect(blast_plan(`abc,0,-5,,${BLAST_REACH + 1},${BLAST_REACH}`)).toEqual([
      { distance: BLAST_REACH, death: false },
    ])
    expect(blast_plan('abc,0')).toBeNull()
  })
})

describe('the scenario paces its bursts so each report is heard alone', () => {
  it('starts on time and waits for each report to land and die away', () => {
    const blasts = new Blasts(blast_plan('9,3000,death')!, 3)
    expect(blasts.due(2.9)).toBeNull()
    expect(blasts.due(3)).toEqual({ distance: 9, death: false })
    expect(blasts.due(3.1)).toBeNull() // once only
    // The next flash waits for this report's flight, the buffer's 2.2 s and a
    // 2 s gap: a burst 3 km off is heard almost nine seconds after its flash.
    const second = 3 + 9 / SOUND + 2.2 + 2
    expect(blasts.due(second - 0.01)).toBeNull()
    expect(blasts.due(second)).toEqual({ distance: 3000, death: false })
    const third = second + 3000 / SOUND + 2.2 + 2
    expect(blasts.due(third - 0.01)).toBeNull()
    expect(blasts.due(third)).toEqual({ distance: 9, death: true })
    // Round again, for as long as the pilot wants to listen.
    expect(blasts.due(third + 9 / SOUND + 4.2)).toEqual({ distance: 9, death: false })
  })

  it('tells the pilot which burst this is and when its report lands', () => {
    const blasts = new Blasts(blast_plan('600,death')!, 3)
    expect(blasts.label(0.5)).toBe('blast in 3 s')
    blasts.due(3)
    expect(blasts.label(3)).toBe('blast 1 of 2: 600 m, heard in 1.8 s')
    expect(blasts.label(3 + 600 / SOUND + 0.1)).toBe('blast 1 of 2: 600 m')
    blasts.due(20)
    expect(blasts.label(20.5)).toBe('blast 2 of 2: death: heater at 9 m and own fireball')
  })
})

describe('the engine sets the scenario off for real', () => {
  // A stand-in jet at the origin, nose along +x and right wing along +z, and a
  // stand-in explosion_at that records where each burst went and what kind.
  const fired = (blast: { distance: number; death: boolean }) => {
    const bursts: (number | string | undefined)[][] = []
    const ownship = { pos: { x: 0, y: 0, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 } }
    new Function('ownship', 'explosion_at', 'blast', `${lift('blast_fire')}\nblast_fire(blast);`)(
      ownship,
      (x: number, y: number, z: number, kind?: string) =>
        bursts.push([Math.round(x * 10) / 10, y, Math.round(z * 10) / 10, kind]),
      blast
    )
    return bursts
  }

  it('places a burst ahead of the nose and thirty degrees right, at its distance', () => {
    expect(fired({ distance: 600, death: false })).toEqual([[519.6, 0, 300, undefined]])
  })

  it("plays a death as the heater's burst and the jet's own muffled fireball", () => {
    expect(fired({ distance: 9, death: true })).toEqual([
      [7.8, 0, 4.5, undefined],
      [0, 0, 0, 'own'],
    ])
  })

  it('reads the plan at each mission start and paces it on that mission', () => {
    expect(source).toMatch(/\n\tblast_list=blast_plan\(devq\.get\("blast"\)\); blasts=null;/)
    expect(source).toMatch(
      /if\(blast_list\)\{ if\(!blasts\) blasts=new Blasts\(blast_list,sim_time\+3\); const b=blasts\.due\(sim_time\); if\(b\) blast_fire\(b\); \}/
    )
    expect(source).toMatch(/if\(blasts\) hctx\.fillText\(blasts\.label\(sim_time\), 14, 82\);/)
  })
})

// The fireball at range (#92, #183): held to a floor that is the larger of 1.3° of sky and BOOM_PIXELS of the
// view's 1080 reference pixels out to 4 km, and drawn from a sharp level of the atlas so a small one keeps its
// colour and alpha instead of averaging into a pale disc.
describe('the fireball at range', () => {
  const constant = (name: string) => (new RegExp(`\\nconst ${name}=[^\\n]*\\n`).exec(source) ?? [''])[0]
  const floor = (fov: number, reach: number) =>
    new Function('fov', 'reach', `const D2R=Math.PI/180, camera={ fov }; ${constant('BOOM_PIXELS')} ${lift('boom_floor')} return boom_floor(reach);`)(fov, reach) as number
  const pixels = (fov: number, reach: number) => (floor(fov, reach) * 1080) / (2 * reach * Math.tan((fov * Math.PI) / 360)) // reference pixels across
  it('is never under 1.3° of sky, the floor that governs in a narrow view', () => {
    expect(floor(40, 800) / 800).toBeCloseTo(0.0227, 6)
    expect(floor(30, 2500) / 2500).toBeCloseTo(0.0227, 6)
  })
  it('is never under 32 reference pixels, the floor that governs in the wide view the game flies', () => {
    expect(pixels(60, 800)).toBeCloseTo(32, 6)
    expect(pixels(60, 2500)).toBeCloseTo(32, 6)
    expect(pixels(75, 1500)).toBeCloseTo(32, 6)
    expect(pixels(30, 800)).toBeGreaterThan(32) // where 1.3° is the larger, it holds
  })
  it('shrinks honestly past 4 km', () => {
    expect(floor(60, 8000)).toBeCloseTo(floor(60, 4000), 9)
  })
  it('sizes each flipbook card by it every frame', () => {
    expect(lift('update_transient_fx')).toContain('f.mesh.scale.setScalar(Math.max(f.size*(1+.5*t),boom_floor(camera.position.distanceTo(f.mesh.position))));')
  })
  it('samples the atlas at its natural level, held at the sharp one', () => {
    const material = new Function(`const THREE={ ShaderMaterial:function(o){ return o; }, DoubleSide:2 }; ${constant('BOOM_SHARP')} ${lift('boom_material')} return boom_material(null);`)() as { fragmentShader: string }
    expect(constant('BOOM_SHARP')).toContain('const BOOM_SHARP=3;')
    expect(material.fragmentShader).toContain('return min(log2(max(max(length(dFdx(t)),length(dFdy(t))),1.0)),3.0); }')
    expect(material.fragmentShader).toContain('vec2 t=v*vec2(textureSize(map,0))/5.0;')
    expect(material.fragmentShader).toContain('return textureLod(map,vec2((v.x+mod(f,5.0))/5.0,(floor(f/5.0)+1.0-v.y)/5.0),l); }')
    expect(material.fragmentShader).not.toContain('texture2D(')
  })
})

// A blast's flash light is one of a few the scene holds from the start, dark
// until a blast takes one: a light added for each blast changed the scene's
// count of lights, and a new count recompiles every lit material in view.
describe("a blast's flash", () => {
  const run = (body: string) => {
    const added: unknown[] = []
    const world = new Function(
      'added',
      `class PointLight { constructor(c, i) { this.intensity = i; this.color = { setHex: () => {} }; this.position = { set: () => {} } } }
       const THREE = { PointLight }, scene = { add: (o) => added.push(o), remove: () => {} }
       const cfg = { effects_quality: 2 }, boom_texture = () => ({ then: () => {} }), soot_queue = [], sim_time = 0, camera = {}
       const transient_fx = [];
       ${/\nconst blast_lights=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('transient_blast')}${lift('update_transient_fx')}
       ${body}`
    )
    return world(added) as { added: number; lit: number[]; free: number }
  }
  it('lights a light the scene already holds, and adds none', () => {
    const seen = run(`const at = added.length; transient_blast(0, 100, 0, false)
      return { added: added.length - at, lit: added.map((l) => l.intensity), free: blast_lights.length }`)
    expect(seen.added).toBe(0)
    expect(seen.lit.filter((i) => i > 0)).toEqual([38])
  })
  it('hands it back dark when the blast is over, and goes without one when every light is lit', () => {
    const seen = run(`for (let k = 0; k < 4; k++) transient_blast(0, 100, 0, false)
      const lit = added.map((l) => l.intensity), crowded = blast_lights.length
      update_transient_fx(1)
      return { added: crowded, lit, free: blast_lights.length }`)
    expect(seen.added, 'all three taken by the first three blasts').toBe(0)
    expect(seen.lit).toEqual([38, 38, 38])
    expect(seen.free).toBe(3)
  })
})

// A burst's size (#44): what it throws and how far it is heard grow with the
// cube root of its charge, from the missile warhead's burst every other is
// scaled from.
describe("a burst's size by its charge", () => {
  const world = (name: string) => readFileSync(fileURLToPath(new URL(`../../../../../world/games/air/${name}`, import.meta.url)), 'utf8')

  it("is a missile warhead's for no charge or the warhead's own, and grows with the cube root of the charge", () => {
    for (const charge of [undefined, 0, -5, Number.NaN, REFERENCE]) expect(magnitude(charge), String(charge)).toBe(1)
    expect(magnitude(8 * REFERENCE)).toBeCloseTo(2, 12)
    expect(magnitude(89)).toBeCloseTo(2.116, 3) // the BLU-111
  })

  it("raises the surface under a bomb's burst low in the air: all of a surface burst's skirt at the surface, none from 25 m up for a BLU-111", () => {
    expect(RAISED * magnitude(89)).toBeCloseTo(25.4, 1)
    expect(raised(0, 89)).toBe(1)
    expect(raised(-2, 89)).toBe(1) // a burst reckoned a little under the surface is on it
    expect(raised(20 * 0.3048, 89)).toBeCloseTo(0.76, 2) // EFUZ VT's nominal 20 ft
    expect(raised(RAISED * magnitude(89), 89)).toBe(0)
    expect(raised(300, 89)).toBe(0)
    expect(raised(6, 8 * 89) > raised(6, 89)).toBe(true) // a bigger burst reaches further down
    for (const height of [Number.NaN, Number.POSITIVE_INFINITY]) expect(raised(height, 89), String(height)).toBe(0)
  })

  it("throws a BLU-111's dust about 62 m and its spray about 54 m", () => {
    expect(column('ground', 89)).toBeCloseTo(62.5, 1)
    expect(column('water', 89)).toBeCloseTo(53.6, 1)
    expect(column('ground', 8 * 89) / column('ground', 89)).toBeCloseTo(2, 12)
  })

  it("scales from the warhead the damage model's blast is for, and sizes each store by the charge the server bursts it with", () => {
    expect(REFERENCE).toBe(Number(/\n\theater\s*=\s*([0-9.]+)/.exec(world('battle/burst.go'))?.[1]))
    const bombs = world('battle/bomb.go')
    for (const [store, { charge }] of Object.entries(ORDNANCE)) {
      const line = new RegExp(`"${store}": \\{[^\\n]*Charge: ([0-9.]+)`).exec(bombs)
      expect(charge, store).toBe(line ? Number(line[1]) : undefined) // a rocket pod is no charge itself
    }
  })
})

describe('the engine draws a burst its size and kind', () => {
  interface Pool {
    [field: string]: number[]
  }
  const pool = (): Pool => Object.fromEntries(['px', 'py', 'pz', 'vx', 'vy', 'vz', 'ttl', 'life', 'sz', 'gr', 'r', 'g', 'b', 'paling'].map((f) => [f, [] as number[]]))
  interface Seen {
    sounds: unknown[][]
    flashes: unknown[][]
    dust: unknown[][]
    columns: unknown[][]
    asked: unknown[][]
    skirts: unknown[][]
    smoke: Pool
    debris: Pool
    soot: { scale: number; at: number }[]
  }
  // explosion_at with its stages stood in for: what it sizes, and which surface stage it raises.
  const burst = (kind: string | undefined, charge: number | undefined, y = 10, under: unknown = null): Seen => {
    const seen: Seen = { sounds: [], flashes: [], dust: [], columns: [], asked: [], skirts: [], smoke: pool(), debris: pool(), soot: [] }
    new Function(
      'seen',
      'blast_magnitude',
      'under',
      `const ownship={ pos:{ x:0, y:0, z:0 } }, cfg={ effects_quality:2 }, sim_time=0, spawn_report={ burst:0 }, soot_queue=seen.soot;
       const smoke=seen.smoke, debris=seen.debris, count=new Map(), pool_spawn=(p)=>{ const k=count.get(p)??0; count.set(p,k+1); return k; };
       const audio_explosion=(...a)=>seen.sounds.push(a), transient_blast=(...a)=>seen.flashes.push(a), dust_burst=(...a)=>seen.dust.push(a), column_burst=(...a)=>seen.columns.push(a);
       const burst_under=(...a)=>{ seen.asked.push(a); return under; }, skirt_burst=(...a)=>seen.skirts.push(a);
       ${lift('explosion_at')}
       explosion_at(100, ${y}, 0, ${JSON.stringify(kind)}, ${charge});`
    )(seen, magnitude, under)
    return seen
  }
  const s = magnitude(89)

  it("leaves a missile's burst as it was", () => {
    const seen = burst(undefined, undefined, 300)
    expect(seen.flashes).toEqual([[100, 300, 0, false, 1, false]])
    expect(seen.sounds[0].slice(4)).toEqual([false, 1])
    expect([seen.dust, seen.columns]).toEqual([[], []])
    expect([seen.smoke.sz[0], seen.smoke.gr[0]]).toEqual([0.45, 2.6]) // the first fire puff
    expect(seen.debris.px.length).toBe(9)
    expect(seen.soot).toEqual([{ x: 100, y: 300, z: 0, at: 0.7, scale: 1 }])
  })

  it("sizes a bomb's burst on the ground by its charge and raises its dust", () => {
    const seen = burst('ground', 89, 1.5)
    expect(seen.flashes).toEqual([[100, 1.5, 0, false, s, true]]) // not the sea, for all its height under 2 m
    expect(seen.sounds[0].slice(4)).toEqual([false, s])
    expect(seen.dust).toEqual([[100, 1.5, 0, 89, s]])
    expect(seen.columns).toEqual([])
    expect(seen.smoke.sz[0]).toBeCloseTo(0.45 * s, 12)
    expect(seen.smoke.gr[0]).toBeCloseTo(2.6 * Math.sqrt(s), 12) // grown over a life the root of its size, it ends its size
    expect(seen.debris.px.length).toBe(Math.round(9 * s))
    expect(seen.soot[0].scale).toBe(s)
  })

  it("raises a bomb's column at sea, and nothing off the surface for a burst on a jet in the air", () => {
    const sea = burst('water', 89, 0.2)
    expect([sea.flashes[0][3], sea.dust, sea.columns]).toEqual([true, [], [[100, 0, 89, s]]])
    expect([sea.smoke.px.length, sea.debris.px.length, sea.soot.length]).toEqual([0, 0, 0]) // its column is all it throws: nothing burns at sea
    const splash = burst(undefined, undefined, 0.2) // a missile's burst on the sea keeps its own splash
    expect([splash.smoke.px.length, splash.debris.px.length]).toEqual([36, 9])
    const air = burst('air', 89, 1)
    expect([air.flashes[0][3], air.flashes[0][5], air.dust, air.columns]).toEqual([false, false, [], []])
  })

  it("raises the surface's skirt under a bomb's burst low in the air, and looks under no other burst", () => {
    const low = burst('air', 89, 6, { level: 0.5, water: false, share: 0.7 })
    expect(low.asked).toEqual([[100, 6, 0, 89]])
    expect(low.skirts).toEqual([[100, 0.5, 0, false, s, 0.7]])
    expect([low.dust, low.columns]).toEqual([[], []]) // no column: nothing is dug out
    expect([low.flashes[0][5], low.soot.length, low.debris.px.length]).toEqual([false, 1, Math.round(9 * s)]) // its fireball, soot and fragments as any burst in the air
    const high = burst('air', 89, 300)
    expect([high.asked.length, high.skirts]).toEqual([1, []])
    const cases: [string | undefined, number | undefined, number][] = [['ground', 89, 1.5], ['water', 89, 0.2], ['air', undefined, 6], [undefined, undefined, 300], ['own', undefined, 6]]
    for (const [kind, charge, y] of cases) {
      const seen = burst(kind, charge, y, { level: 0, water: false, share: 1 })
      expect([seen.asked, seen.skirts], String(kind)).toEqual([[], []])
    }
  })

  // burst_under with the land, the deck or the open sea under the burst, the sea 4 m under the frame's level there.
  const under = (land: number, surface: string, y: number) =>
    new Function(
      'blast_raised',
      `let _ground_kind='stale'; const ground_height=()=>{ _ground_kind=${JSON.stringify(surface)}; return ${land}; }, theatre={ frame:{ sea:()=>({ point:{ y:-4 } }) } };
       ${lift('burst_under')}
       return burst_under(100, ${y}, 0, 89);`
    )(raised)

  it('finds what lies under a low burst, the land or the sea where it lies there, and nothing over a deck or from high up', () => {
    const land = under(30, 'ground', 36.1)
    expect([land.level, land.water]).toEqual([30, false])
    expect(land.share).toBeCloseTo(raised(6.1, 89), 12)
    const sea = under(-1e9, '', 2.1)
    expect([sea.level, sea.water]).toEqual([-4, true])
    expect(sea.share).toBeCloseTo(raised(6.1, 89), 12)
    expect(under(20, 'deck', 26)).toBeNull()
    expect(under(30, 'ground', 330)).toBeNull()
    expect(under(-1e9, '', 300)).toBeNull()
  })

  // The surface stages, lifted with the pools they spawn into.
  const surface = (name: string, call: string) => {
    const smoke = pool(), debris = pool()
    new Function(
      'smoke',
      'debris',
      'blast_column',
      `const count=new Map(), pool_spawn=(p)=>{ const k=count.get(p)??0; count.set(p,k+1); return k; }, theatre={ frame:{ sea:()=>({ point:{ y:-4 } }) } }, spawn_report={ soot:0 };
       ${/\nconst SMOKE_DRAG=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${/\nconst PUFF=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift(name)}
       ${call}`
    )(smoke, debris, column)
    return { smoke, debris }
  }
  const slow = -60 * Math.log(0.96)

  it('throws the dust to its column, with a skirt along the ground and clods on their arcs', () => {
    const { smoke, debris } = surface('dust_burst', 'dust_burst(100, 3, 0, 89, ' + s + ');')
    const climbs = smoke.vy.slice(0, 24).map((v) => v / slow) // the column's puffs, by the height each climbs
    expect(Math.max(...climbs)).toBeLessThanOrEqual(column('ground', 89))
    expect(Math.min(...climbs)).toBeGreaterThanOrEqual(0.2 * column('ground', 89))
    expect(smoke.vy.slice(24).every((v) => v <= 1.5)).toBe(true) // the skirt hugs the ground
    expect(smoke.r.every((r, i) => r < 0.3 && r > smoke.g[i] && smoke.g[i] > smoke.b[i])).toBe(true) // earth-brown, darker than the ground it rises from
    expect(smoke.paling.length === smoke.r.length && smoke.paling.every((p) => p <= 0.2)).toBe(true) // and earth still as it thins
    const runs = smoke.vx.slice(24).map((v, i) => Math.hypot(v, smoke.vz[24 + i]) / slow)
    expect(Math.min(...runs)).toBeGreaterThanOrEqual(8 * s - 1e-9) // and runs out along it 17-30 m
    expect(Math.max(...runs)).toBeLessThanOrEqual(14 * s + 1e-9)
    const wide = smoke.sz.map((z) => z * 40) // the metres each puff spans at its birth
    expect(Math.min(...wide)).toBeGreaterThanOrEqual(5 * s - 1e-9)
    expect(Math.max(...wide)).toBeLessThanOrEqual(9 * s + 1e-9)
    expect(debris.px.length).toBe(Math.round(8 * s))
    expect(smoke.py.every((y) => y === 3.5)).toBe(true)
  })

  it('stands the spray on the sea where it lies there, to its column', () => {
    const { smoke, debris } = surface('column_burst', 'column_burst(100, 0, 89, ' + s + ');')
    expect(smoke.py.every((y) => y === -3.7)).toBe(true) // the sea 4 m under the frame's level there
    expect(Math.max(...smoke.vy.map((v) => v / slow))).toBeLessThanOrEqual(column('water', 89))
    expect(Math.max(...smoke.sz.slice(0, 24).map((z) => z * 40))).toBeLessThanOrEqual(7 * s + 1e-9) // a narrow core, 8-15 m across at its birth
    expect(debris.px.length).toBe(Math.round(10 * s)) // and the spray falls back
    expect(debris.vy.every((v) => (v * v) / (2 * 9.8) <= column('water', 89) + 1e-9)).toBe(true) // no higher than it stood
    expect(debris.py.every((y) => y === -3.7)).toBe(true)
  })

  // skirt_burst with its pool and the flash ring it lays, as update_transient_fx takes it.
  const skirt = (water: boolean, share: number, quality = 2) => {
    const smoke = pool(), rings: { reach: number; y: number }[] = []
    new Function(
      'smoke',
      'rings',
      `const count=new Map(), pool_spawn=(p)=>{ const k=count.get(p)??0; count.set(p,k+1); return k; }, cfg={ effects_quality:${quality} };
       const THREE={ Mesh:function(){ return { position:{ set(x,y,z){ this.y=y; } }, rotation:{} }; }, RingGeometry:function(){}, MeshBasicMaterial:function(){}, DoubleSide:2 };
       const scene={ add(){} }, transient_fx={ push(f){ rings.push({ reach:f.reach, y:f.mesh.position.y }); } };
       ${/\nconst SMOKE_DRAG=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${/\nconst PUFF=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('skirt_burst')}
       skirt_burst(100, 3, 0, ${water}, ${s}, ${share});`
    )(smoke, rings)
    return { smoke, rings }
  }

  it("blows a low burst's skirt out along the surface by its share, dust on land and spray at sea, and stands no column", () => {
    const land = skirt(false, 0.75)
    expect(land.smoke.px.length).toBe(12) // three quarters of a surface burst's sixteen
    expect(land.smoke.vy.every((v) => v <= 1.5)).toBe(true) // it hugs the ground: nothing climbs
    expect(land.smoke.py.every((y) => y === 3.5)).toBe(true)
    const runs = land.smoke.vx.map((v, i) => Math.hypot(v, land.smoke.vz[i]) / slow)
    expect(Math.min(...runs)).toBeGreaterThanOrEqual(8 * s * 0.75 - 1e-9) // run out less far than a surface burst's, by its share
    expect(Math.max(...runs)).toBeLessThanOrEqual(14 * s * 0.75 + 1e-9)
    expect(land.smoke.r.every((r, i) => r < 0.3 && r > land.smoke.g[i] && land.smoke.g[i] > land.smoke.b[i])).toBe(true) // earth
    expect(land.smoke.paling.length === 12 && land.smoke.paling.every((p) => p <= 0.2)).toBe(true)
    expect(land.rings.length).toBe(1)
    expect(land.rings[0].reach).toBeCloseTo(1.3 * s * 0.75, 12)
    expect(land.rings[0].y).toBeCloseTo(3.15, 12)
    const sea = skirt(true, 1)
    expect([sea.smoke.px.length, sea.smoke.r[0], sea.smoke.b[0], sea.smoke.paling.length]).toEqual([16, 0.88, 0.98, 0]) // pale spray
    expect(sea.rings[0].y).toBeCloseTo(3.12, 12)
    const plain = skirt(false, 1, 0) // low effects: the puffs without the flash's ring
    expect([plain.smoke.px.length, plain.rings]).toEqual([16, []])
  })

  it("grows a bomb's soot over a life the root of its size, so the cloud ends its size", () => {
    const { smoke } = surface('soot_burst', 'soot_burst(0, 0, 0, ' + s + ');')
    expect(smoke.px.length).toBe(Math.round(9 * s))
    expect(Math.max(...smoke.gr)).toBeLessThanOrEqual(0.8 * Math.sqrt(s))
    expect(Math.min(...smoke.gr)).toBeGreaterThanOrEqual(0.45 * Math.sqrt(s))
  })

  it("sizes each puff in metres by the smoke pool's own points", () => {
    expect(source).toContain('sm_pts=make_points(SM_MAX,70,')
    expect(Number(/\nconst PUFF=(\d+);/.exec(source)?.[1])).toBeCloseTo(70 * Math.tan(Math.PI / 6), 0) // 70 points a unit, tan 30° of a metre each
  })

  it("climbs each puff by the smoke pool's own drag", () => {
    expect(source).toMatch(/\nconst SMOKE_DRAG=0\.96, SMOKE_SLOW=-60\*Math\.log\(SMOKE_DRAG\);/)
    expect(lift('visuals')).toContain('update_pool_ballistic(smoke,dt,-0.5,0.96,false,air)')
  })

  // The flash, lifted with a scene of its own.
  const flash = (body: string) => {
    const added: { intensity?: number; position?: { y: number }; reach?: number }[] = []
    return new Function(
      'added',
      `class PointLight { constructor(c, i) { this.intensity = i; this.color = { setHex: () => {} }; this.position = { set: () => {} } } }
       class Mesh { constructor() { this.position = { y: 0, set: (x, y) => { this.position.y = y; } }; this.rotation = {}; this.scale = { setScalar: (v) => { this.scale.value = v; } }; this.material = { dispose(){} }; this.geometry = { dispose(){} }; } }
       const THREE = { PointLight, Mesh, MeshBasicMaterial: function(){ return { dispose(){} }; }, RingGeometry: function(){}, DoubleSide: 2 }, scene = { add: (o) => added.push(o), remove: () => {} }
       const cfg = { effects_quality: 2 }, boom_texture = () => ({ then: () => {} }), theatre = { frame: { sea: () => ({ point: { y: -4 } }) } }, camera = {}, soot_queue = [], sim_time = 0
       const transient_fx = [];
       ${/\nconst blast_lights=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('transient_blast')}${lift('update_transient_fx')}
       ${body}`
    )(added)
  }

  it("lights the flash and runs the shock's ring out across the ground as far as the burst's size", () => {
    const seen = flash(`transient_blast(0, 3, 0, false, ${s}, true)
      const ring = transient_fx.find((f) => f.mesh), light = transient_fx.find((f) => f.light)
      const lit = light.light.intensity, at = ring.mesh.position.y
      update_transient_fx(0.35 / 2)
      return { lit, at, reach: ring.reach, scale: ring.mesh.scale.value, faded: light.light.intensity }`)
    expect(seen.lit).toBeCloseTo(38 * s, 12)
    expect(seen.at).toBeCloseTo(3.15, 12)
    expect(seen.reach).toBeCloseTo(1.3 * s, 12)
    expect(seen.scale).toBeCloseTo(15 * 1.3 * s, 12) // half its life: 3 + 12 m, times its reach
    expect(seen.faded).toBeCloseTo(38 * s * (1 - 0.35 / 2 / 0.34), 12) // its own fade, from its own flash
  })

  it('lays the ring of spray on the sea where it lies there', () => {
    const seen = flash(`transient_blast(0, -4, 0, true, ${s}, false)
      const ring = transient_fx[0]; return { at: ring.mesh.position.y, reach: ring.reach, lit: ring.light.intensity }`)
    expect(seen.at).toBeCloseTo(-3.88, 12)
    expect(seen.reach).toBe(s)
    expect(seen.lit).toBeCloseTo(14 * s, 12)
  })
})

describe("a puff's colour as it thins", () => {
  // A pool with one puff half through its life, drawn: the red it is drawn in, and the paling a slot it left takes again.
  const drawn = (paling?: number) =>
    new Function(
      'paling',
      `${/\nconst PALE=[^\n]*\n/.exec(source)?.[0] ?? ''} ${lift('pool')} ${lift('pool_spawn')} ${lift('flush_points')}
       const p=pool(2); if(paling!==undefined) p.paling=new Float32Array(2);
       const k=pool_spawn(p); p.r[k]=p.g[k]=p.b[k]=.2; p.sz[k]=1; p.ttl[k]=10; p.life[k]=5; if(paling!==undefined) p.paling[k]=paling;
       const array=(n)=>({ array:new Float32Array(n) }), pts={ userData:{ sized:true }, geometry:{ attributes:{ position:array(6), color:array(6), grow:array(2), fade:array(2), spin:array(2) }, setDrawRange(){} } };
       flush_points(p,pts);
       p.active[k]=0; p.next=k; const again=pool_spawn(p);
       return { red: pts.geometry.attributes.color.array[0], again: again===k&&p.paling?p.paling[k]:undefined };`
    )(paling) as { red: number; again: number | undefined }

  it('goes toward the haze as far as its own paling says, and the next puff in its slot takes the default again', () => {
    expect(source).toContain('\nsmoke.paling=new Float32Array(SM_MAX);')
    expect(drawn().red).toBeCloseTo(0.2 + (0.62 - 0.2) * 0.5 * 0.75, 6) // half its life on, three quarters of the default way
    const dust = drawn(0.15)
    expect(dust.red).toBeCloseTo(0.2 + (0.62 - 0.2) * 0.5 * 0.15, 6)
    expect(dust.again).toBe(0.75)
  })
})

describe('the pieces a burst throws', () => {
  const ballistic = new Function('smoke', 'round_length', `const STILL={ x:0, y:0, z:0 }; ${lift('update_pool_ballistic')} return update_pool_ballistic;`)(null, () => 1) as (
    p: unknown,
    dt: number,
    grav: number,
    drag: number
  ) => void
  const left = (x: number, y: number) => {
    const p = { activeList: [0], active: [1], px: [x], py: [y], pz: [0], vx: [0], vy: [0], vz: [0], life: [9], ttl: [9], pos: [0], seed: [1] }
    ballistic(p, 1e-6, 0, 0)
    return p.active[0] === 1
  }
  it('go into the sea where it lies, which falls away under the frame away from its anchor', () => {
    expect(left(0, -0.01)).toBe(false)
    expect(left(8000, -4)).toBe(true) // the sea 5 m under the frame's level, 8 km out
    expect(left(8000, -5.1)).toBe(false)
  })
})
