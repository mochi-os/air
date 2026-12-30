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

// The lamps the scene holds from the start, dark until something burns: a light added for each burst changed the scene's
// count of lights, and a new count recompiles every lit material in view.
describe('what a burst lights', () => {
  const run = (glows: object[], body = '', night = 0, first = '') => {
    const added: { intensity: number; distance: number; tint?: string; at?: string }[] = []
    return new Function(
      'added', 'glows', 'night',
      `class PointLight { constructor(c, i) { this.intensity = i; this.color = { setRGB: () => {} }; this.position = { set: () => {} } } }
       const THREE = { PointLight }, scene = { add: (o) => added.push(o) }, fires = { glows, get beacon() { return glows[0] } }, flare_lamps = [{ flare: null }, { flare: null }], flare_colour = 'flare', blaze_colour = 'blaze', BLAST_CLOUD = 0.12, BLAST_NIGHT = 1200, BLAST_SEA = 8, FLARE_NEAR = 0.35, flare_dark = () => night;
       const four = () => ({ x: 0, y: 0, z: 0, w: 0, set(x, y, z, w) { Object.assign(this, { x, y, z, w }) } });
       const cloud_mat = { uniforms: { uBlast: { value: four() }, uBlastColour: { value: { setRGB: (...c) => { cloud_mat.colour = c } } } } }, ocean_mat = { uniforms: { u_flares: { value: [four(), four()] }, u_flare_colour: { value: null } } };
       ${/\nconst blast_lights=[^\n]*\n/.exec(source)?.[0] ?? ''} const blast_held = [];
       const gun = { light: { intensity: 0, distance: 5, color: 'gold', position: { clone: () => 'port' } } }, cfg = { view: 'chase' }, ownship = { gun, group: { visible: true, localToWorld: (at) => at + ' in the world' } };
       PointLight.prototype.place = function () { const l = this; l.color.copy = (c) => { l.tint = c }; l.position.copy = (p) => { l.at = p } }; for (const l of added) l.place();
       ${lift('gun_shine')}
       ${lift('blasts_shine')}
       ${first} blasts_shine(); ${body}
       return { lit: added.map((l) => l.intensity), free: blast_lights.length, gun: added.filter((l) => l.tint === 'gold' && l.intensity).map((l) => [l.at, l.intensity, l.distance]), sea: ocean_mat.uniforms.u_flares.value.map((v) => v.w), cloud: cloud_mat.uniforms.uBlast.value.w, colour: ocean_mat.uniforms.u_flare_colour.value }`
    )(added, glows, night) as { lit: number[]; free: number; gun: unknown[][]; sea: number[]; cloud: number; colour: string }
  }
  const glow = (strong: number, more = {}) => ({ x: 0, y: 100, z: 0, reach: 10, strong, white: 0, steady: false, ...more })
  it('lights the lamps the scene already holds, the strongest first, and adds none', () => {
    const seen = run([glow(5), glow(4), glow(3), glow(2)])
    expect(seen.lit.sort((a, b) => a - b)).toEqual([300, 400, 500])
    expect(seen.free).toBe(0)
  })
  it('lights what stands beside a motor with its share alone, and the sea and the clouds with the whole', () => {
    const seen = run([glow(5, { near: 0.1 })])
    expect([Math.max(...seen.lit), seen.sea[0]]).toEqual([50, 500])
    expect(seen.cloud).toBeCloseTo(500 * 0.12, 6)
    expect(Math.max(...run([glow(5, { near: 0.1 })], '', 1).lit) / 500).toBeCloseTo(0.5, 2) // by night the eye is open to it
    const [near, big] = [/, MOTOR_NEAR=([.\d]+);/, /\bkh58:\{ size:([.\d]+)/].map((r) => Number(r.exec(source)![1]))
    expect((near * 5 * (8 * big) ** 2) / 6 ** 2).toBeLessThan(2.5) // a 60 kN motor's 6 m off, about the day sun's 2.4
  })
  it('hands them back dark when nothing burns', () => {
    const seen = run([glow(5), glow(4)], 'glows.length = 0; blasts_shine();')
    expect([seen.lit, seen.free, seen.sea, seen.cloud]).toEqual([[0, 0, 0], 3, [0, 0], 0])
  })
  // The gun's own light shines in the cockpit view alone, or the outside views would have another count of lights.
  it("lights the pilot's jet about his firing gun with one of them, before any fire takes it, as the outside views see it", () => {
    const firing = 'gun.light.intensity = 24;'
    expect(run([], '', 0, firing)).toMatchObject({ gun: [['port in the world', 24, 5]], free: 2 })
    expect(run([1, 2, 3, 4].map((k) => glow(k)), '', 0, firing)).toMatchObject({ gun: [['port in the world', 24, 5]], free: 0 })
    expect(run([], '')).toMatchObject({ gun: [], free: 3 }) // not firing
    expect(run([], 'gun.light.intensity = 0; blasts_shine();', 0, firing)).toMatchObject({ gun: [], free: 3, lit: [0, 0, 0] })
    expect(run([], '', 0, firing + ' cfg.view = "cockpit";')).toMatchObject({ gun: [], free: 3 }) // its own light is there
    expect(run([], '', 0, firing + ' ownship.group.visible = false;')).toMatchObject({ gun: [], free: 3 }) // the HUD's view shows no jet to light
    expect(run([], '', 0, firing + ' blast_lights.length = 0;')).toMatchObject({ gun: [] }) // all of them taken
  })
  it('leaves a lamp for a burst when only fires burn on', () => {
    expect(run([1, 2, 3, 4].map((k) => glow(k, { steady: true }))).free).toBe(1)
  })
  it('lights the sea and the clouds with the strongest, in its own colour', () => {
    expect(run([glow(5), glow(4)])).toMatchObject({ sea: [500, 400], cloud: 500 * 0.12, colour: 'blaze' })
    expect(run([glow(5, { white: 1 })]).colour).toBe('flare')
    expect(run([glow(5)], '', 1).cloud).toBeCloseTo(500 * 0.12 * 1200, 6) // which a moonlit night is dark enough to show from far off
    expect(run([glow(5, { share: 0.07 })], '', 1).cloud).toBeCloseTo(500 * 0.12 * 1200 * 0.07, 6)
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
      const line = new RegExp(`"${store}": +\\{[^\\n]*Charge: ([0-9.]+)`).exec(bombs)
      expect(charge, store).toBe(line ? Number(line[1]) : undefined) // a rocket pod is no charge itself
    }
  })
})

describe('the engine draws a burst its size and kind', () => {
  type Call = [string, ...unknown[]]
  // explosion_at with the bursts it lets go (fire.ts) written down in place of drawn.
  const burst = (kind: string | undefined, charge: number | undefined, y = 10, { under = null as unknown, jet = null as object | null, land = -1e9, deck = false } = {}) => {
    const seen = { sounds: [] as unknown[][], calls: [] as Call[], blazes: [] as unknown[][], pieces: 0, asked: [] as unknown[][] }
    new Function(
      'seen', 'blast_magnitude', 'blast_column', 'under', 'jet', 'SPRAY', 'EARTH',
      `const ownship={ pos:{ x:0, y:0, z:0 } }, spawn_report={ burst:0 }, theatre={ frame:{ sea:()=>({ point:{ y:-4 } }) } }; let _ground_kind='stale';
       const field=()=>new Proxy({}, { set:()=>true }), debris=new Proxy({}, { get:()=>field() }), pool_spawn=()=>seen.pieces++;
       const fires=new Proxy({}, { get:(_, name)=>(...a)=>seen.calls.push([name, ...a]) }), audio_explosion=(...a)=>seen.sounds.push(a), blaze_lay=(...a)=>seen.blazes.push(a), wreck_throw=()=>false;
       const ground_height=()=>{ _ground_kind=${deck}?'deck':'ground'; return ${land}; }, surface_under=()=>${land}>-1e8?${land}:-4, burst_under=(...a)=>{ seen.asked.push(a); return under; };
       ${/\nconst MISSILE_SPLASH=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('way_of')}
${lift('explosion_at')}
       explosion_at(100, ${y}, 0, ${JSON.stringify(kind)}, ${charge}, jet);`
    )(seen, magnitude, column, under, jet, 'spray', 'earth')
    return seen
  }
  const s = magnitude(89)

  it("bursts a missile's warhead in the air, and throws up the sea a little way where one meets it", () => {
    const air = burst(undefined, undefined, 300)
    expect(air.calls).toEqual([['warhead', 100, 300, 0, 1]])
    expect(air.sounds[0].slice(4)).toEqual([false, 1, 'air', 304]) // and how high over what would send it back
    expect(air.pieces).toBe(9)
    const sea = burst(undefined, undefined, 0.2)
    expect(sea.calls).toEqual([['spout', 100, -4, 0, 14, 0.6]])
    expect(sea.pieces).toBe(0)
  })

  it("throws up the land under a bomb's burst, or the sea where it lies there, to its charge's column", () => {
    const land = burst('ground', 89, 1.5)
    expect(land.calls).toEqual([['earth', 100, 1.5, 0, column('ground', 89), s]]) // not the sea, for all its height under 2 m
    expect(land.sounds[0].slice(4, 7)).toEqual([false, s, 'ground'])
    expect(land.pieces).toBe(Math.round(9 * s))
    const sea = burst('water', 89, 0.2)
    expect(sea.calls).toEqual([['spout', 100, -4, 0, column('water', 89), s]])
    expect(sea.sounds[0].slice(4, 7)).toEqual([false, s, 'sea'])
    expect(burst('ground', 89, 20, { land: 20, deck: true }).sounds[0].slice(4)).toEqual([false, s, 'ship', 0])
    expect(sea.pieces).toBe(0) // its column is all it throws: nothing burns at sea
    expect(burst('air', 89, 1).calls).toEqual([['warhead', 100, 1, 0, s]])
  })

  it("raises the surface's skirt under a bomb's burst low in the air, and looks under no other burst", () => {
    const low = burst('air', 89, 6, { under: { level: 0.5, water: false, share: 0.7 } })
    expect(low.asked).toEqual([[100, 6, 0, 89]])
    expect(low.calls).toEqual([['warhead', 100, 6, 0, s], ['skirt', 100, 0.5, 0, s, 0.7, 'earth', 9 * Math.sqrt(s)]])
    expect(burst('air', 89, 6, { under: { level: 0, water: true, share: 1 } }).calls[1][6]).toBe('spray')
    const cases: [string | undefined, number | undefined, number][] = [['ground', 89, 1.5], ['water', 89, 0.2], ['air', undefined, 6], [undefined, undefined, 300], ['own', undefined, 6]]
    for (const [kind, charge, y] of cases) expect(burst(kind, charge, y, { under: { level: 0, water: false, share: 1 } }).asked, String(kind)).toEqual([])
  })

  it('blows a jet up with its fuel, the fireball rolling on as the jet flew', () => {
    const jet = { velx: 200, vely: -10, velz: 30 }
    const air = burst('air', undefined, 3000, { jet })
    expect(air.calls).toEqual([['fuel', 100, 3000, 0, 1, { x: 200, y: -10, z: 30 }, 9]])
    expect(air.blazes).toEqual([])
    expect(burst('air', undefined, 3000, { jet: { told: { velocity: { x: 1, y: 2, z: 3 } } } }).calls[0][5]).toEqual({ x: 1, y: 2, z: 3 }) // a drone or a tanker, as its own flight tells it
    expect(burst('own', undefined, 3000).calls[0].slice(0, 6)).toEqual(['fuel', 100, 3000, 0, 1, { x: 0, y: 0, z: 0 }])
  })

  it('leaves a jet that comes down burning where it lies, on land and on the sea, but not on a deck', () => {
    const jet = { velx: 200, vely: -60, velz: 0 }
    const land = burst('ground', undefined, 30, { jet, land: 30 })
    expect(land.calls).toEqual([['fuel', 100, 33, 0, 1, { x: 70, y: 0, z: 0 }, 6]])
    expect(land.blazes).toEqual([[100, 0, false, jet]])
    const sea = burst('water', undefined, -4, { jet })
    expect(sea.calls.map((c) => c[0])).toEqual(['fuel', 'spout'])
    expect(sea.blazes).toEqual([[100, 0, true, jet]])
    expect(burst('ground', undefined, 20, { jet, land: 20, deck: true }).blazes).toEqual([])
  })

  // How long a fire lasts for a jet that came down on the sea, or on land, in seconds, chance taken at its middle.
  const lasts = (jet: object, water = true, chance = 0.5) =>
    new Function(
      'jet',
      `const bandit={ velx:0, vely:-80, velz:100 }, bandit_words=[400, 100, 0], STATE={ fuel:0, wing:1, centre:2 }, STANDARD='fa18c', blazes=[], BLAZES=12, sim_time=50;
       const Math=Object.assign(Object.create(globalThis.Math), { random:()=>${chance} }), airframe=(kind)=>({ fuel:{ fa18c:4900, sr22:250 }[kind] }), jet_named=(st)=>st.aircraft||STANDARD, surface_under=()=>0;
       ${/\nconst TANKER_ABOARD=[^\n]*\n/.exec(source)?.[0] ?? ''}
       ${lift('way_of')}
${lift('blaze_fuel')}
${lift('blaze_long')}
${lift('blaze_lay')}
       blaze_lay(0, 0, ${water}, jet==='bandit'?bandit:jet); return blazes[0].until-50;`
    )(jet) as number

  it('burns on the sea for as long as the fuel left and the way the jet hit give it', () => {
    const steep = { velx: 60, vely: -250, velz: 0 }, usual = { velx: 100, vely: -80, velz: 0 }, shallow = { velx: 120, vely: -10, velz: 0 }
    const within = (seconds: number, least: number, most: number) => { expect(seconds).toBeGreaterThanOrEqual(least); expect(seconds).toBeLessThanOrEqual(most) }
    within(lasts({ ...steep, fuel: 2450 }), 20, 40) // most of it goes up in the fireball
    within(lasts({ ...usual, fuel: 400 }), 20, 40) // little left to burn
    within(lasts({ ...usual, fuel: 2450 }), 60, 120)
    within(lasts({ ...shallow, fuel: 4900 }), 180, 240)
    within(lasts({ ...usual, tanker: true, told: { velocity: { x: 100, y: -80, z: 0 } } }), 180, 240)
    for (const chance of [0, 1]) { within(lasts({ ...shallow, fuel: 12000, external: 4000 }, true, chance), 20, 240); within(lasts({ ...steep, fuel: 0 }, true, chance), 20, 240) }
    expect(lasts({ ...shallow, fuel: 3000, external: 1900 })).toBeCloseTo(lasts({ ...shallow, fuel: 4900 }), 6) // its outside tanks count
    expect(lasts(usual)).toBeCloseTo(lasts({ ...usual, fuel: 2450 }), 6) // a jet whose fuel nobody told of has half its tanks
    expect(lasts({ ...usual, aircraft: 'sr22' })).toBeCloseTo(lasts({ ...usual, fuel: 125 }), 6)
    expect(lasts('bandit' as unknown as object)).toBeCloseTo(lasts({ ...usual, fuel: 500 }), 6) // the bandit's own count
    within(lasts({ ...steep, fuel: 100 }, false), 240, 360) // ashore its wreck burns on, whatever it carried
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

})

describe("the smoke pool's puffs", () => {
  it('are handed on to be drawn: as wide in metres as they have grown, thinner and paler as they go, dark where no day comes', () => {
    const drawn = (life: number, day = 1) =>
      new Function(
        'life',
        `const PUFF=${/\nconst PUFF=(\d+);/.exec(source)![1]}; ${/\nconst PALE=[^\n]*\n/.exec(source)?.[0]} let row=null; const billows={ clear(){}, add:(...a)=>{ row=a; }, count:1 }, color={ r:1, g:1, b:1 }, sun={ intensity:3 }, hemi={ intensity:1 }, camera={ position:{ y:0 } };
         const fires={ draw(){}, lit(){} }, smoke_light={ copy(){ return this; }, multiplyScalar(){} }, soot_light=smoke_light, grey_light=smoke_light, flare_dark=()=>0, vapour_light=()=>0, sheet_of=()=>0, billow_played=()=>0, BILLOWS={}, _billow_lamp=[0,0,0,0], billows_day=()=>${day};
         const smoke={ activeList:[0], active:[1], life:[life], ttl:[10], px:[5], py:[6], pz:[7], sz:[0.5], gr:[0.2], spin:[0], seed:[0], r:[0.2], g:[0.2], b:[0.2] };
         ${lift('billows_fill')} billows_fill(); return { at:row.slice(0,3), wide:row[3], shade:row[7], hides:row[10] };`
      )(life) as { at: number[]; wide: number; shade: number; hides: number }
    const [young, old] = [drawn(9), drawn(4)]
    expect([young.at, young.wide, old.wide]).toEqual([[5, 6, 7], expect.closeTo(40 * 0.7, 9), expect.closeTo(40 * 1.7, 9)])
    expect(old.shade).toBeGreaterThan(young.shade)
    expect(old.hides).toBeLessThan(young.hides)
    expect(drawn(4, 0).shade).toBe(0)
  })
})

describe("a damaged engine's smoke", () => {
  it('is a thread from its exhaust, one for each engine, thicker the worse the damage', () => {
    const laid: { held: { motor: { thick: number } }; at: number[]; thick: number }[] = []
    const smokes = new Function(
      'round_smoke',
      `const FLARE_TRAILS=160, trails={ size:0 }, soot_light='soot', smokes_held=new WeakMap(); ${lift('smoke_held')} ${/\nconst ENGINE_SMOKE=[^\n]*\n/.exec(source)![0]} ${lift('engine_smoke')} return engine_smoke;`
    )((held: { motor: { thick: number } }, _: boolean, ...at: number[]) => laid.push({ held, at: at.slice(0, 3), thick: held.motor.thick })) as (...a: unknown[]) => void
    const jet = {}, at = { x: 100, y: 50, z: 0 }
    smokes(at, 0.2, 200, 0, 0, 0.02, jet)
    smokes(at, 0.9, 200, 0, 0, 0.02, jet)
    smokes(at, 0.9, 200, 0, 0, 0.02, jet, 1, 'other')
    smokes(at, 0.9, 200, 0, 0, 0, jet)
    expect(laid.map((l) => l.at)).toEqual([[93, 50, 0], [93, 50, 0], [99, 50, 0]])
    expect(laid[1].held).toBe(laid[0].held)
    expect(laid[2].held).not.toBe(laid[0].held)
    expect(laid[1].thick).toBeGreaterThan(2 * laid[0].thick)
  })
})

describe('a fire on a jet', () => {
  // Black billows drawn thin show each its own outline: a small fire smokes in one trail, as a gun and an engine do.
  it('smokes in one thin trail while it is small, wider as it grows, and in black billows once it has taken hold', () => {
    const billows: boolean[] = [], threads: number[] = []
    const burn = new Function(
      'fires', 'round_smoke',
      `const FLARE_TRAILS=160, trails={ size:0 }, soot_light='soot', smokes_held=new WeakMap(), flight_wind=()=>({ x:0, y:0, z:0 }); ${lift('smoke_held')} ${/\nconst FIRE_SMOKE=[^\n]*\n/.exec(source)![0]} ${lift('burn_trail')} return burn_trail;`
    )({ trail: (...a: unknown[]) => billows.push(a[11] as boolean) }, (held: { motor: { size: number } }) => threads.push(held.motor.size)) as (...a: unknown[]) => void
    const jet = {}, fire = (strong: number, dt = 0.02) => burn({ x: 0, y: 500, z: 0 }, strong, 200, 0, 0, dt, jet)
    fire(0.01); fire(0.5, 0)
    expect([billows, threads]).toEqual([[], []])
    fire(0.09); fire(0.3)
    expect(billows).toEqual([false, false])
    expect(threads[1]).toBeGreaterThan(1.3 * threads[0])
    fire(0.35); fire(1)
    expect(billows.slice(2)).toEqual([true, true])
    expect(threads).toHaveLength(2)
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
