// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

// The landing light on a carrier recovery. A Hornet flies the approach with
// every exterior light on except the taxi/landing light (NATOPS
// A1-F18AC-NFM-000 8.3.9); lit, its beam flooded the whole ship from 0.2 NM.
// engine.ts cannot be imported (WebGL at module scope), so it is read as text,
// and the two start functions are evaluated.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// The body of one top-level `function name(` up to the next one; '' when the
// function is absent, so a negative control fails assertion by assertion.
function body(name: string): string {
  const start = source.indexOf(`\nfunction ${name}(`)
  if (start < 0) return ''
  const rest = source.slice(start + 1)
  const end = rest.slice(1).search(/\nfunction \w+\(/)
  return end < 0 ? rest : rest.slice(0, end + 1)
}

// recovery_start() through the real mission_start(), for a given mission config.
function recovery(config: { task: string; start: string }): boolean | undefined {
  const functions = body('mission_start') + '\n' + body('recovery_start')
  if (!body('recovery_start')) return undefined
  return new Function('cfg', `const tanker_starts=(start)=>start, own_aircraft=()=>'fa18c';\n${functions}\nreturn recovery_start();`)(config) as boolean
}

describe('the landing light stays dark on a carrier recovery', () => {
  it('treats every Case start as a recovery', () => {
    for (const start of ['case1', 'case2', 'case3']) {
      expect(recovery({ task: 'free', start }), start).toBe(true)
    }
  })

  it('reads the legacy landing start as the Case II it now opens', () => {
    expect(recovery({ task: 'free', start: 'landing' })).toBe(true)
  })

  it('leaves the runway, deck, free-flight and joust starts alone', () => {
    for (const start of ['runway', 'carrier', 'air']) {
      expect(recovery({ task: 'free', start }), start).toBe(false)
    }
    expect(recovery({ task: 'joust', start: 'case3' }), 'a joust starts at the merge whatever the selector says').toBe(false)
  })

  it('spawns with the LDG/TAXI switch OFF on a recovery, and ON after dark otherwise', () => {
    const line = /\n\texterior\.landing=cfg\.tod!=="day"&&!recovery_start\(\);[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const spawn = (tod: string, recovering: boolean) => new Function('tod', 'recovering', `const cfg={ tod }, exterior={ landing:null }, recovery_start=()=>recovering; ${line} return exterior.landing;`)(tod, recovering) as boolean
    expect([spawn('night', false), spawn('dusk', false), spawn('day', false)]).toEqual([true, true, false])
    expect(spawn('night', true)).toBe(false)
  })
})

// The exterior lights each frame (NATOPS 2.6.1): the master switch (the L key,
// ownship.lights) powers the position lights at the POSITION knob's level and the
// strobes as the STROBE switch sets them; the landing/taxi light answers only its
// own switch, the gear handle and the gear. update_aircraft_lights is run whole
// against stand-ins, the cockpit lights already built.
interface Point { visible: boolean; material: { opacity: number }; userData?: { spare: boolean } }
interface Frame { pos: Point[]; strobe: Point[]; landing: Point[]; spot: boolean; dark: boolean; flood: number; chart: number }
interface Jet { lights?: boolean; gear?: number; gearTarget?: number; at?: number; exterior?: Record<string, unknown>; view?: string; lighting?: Record<string, number>; spare?: string[] }
function frame(jet: Jet): Frame {
  const update = body('update_aircraft_lights')
  if (!update) throw new Error('update_aircraft_lights not found in engine.ts')
  return new Function('jet', `const sim_time=(jet.at??0)/1000, instrument_backlight=()=>{}, cfg={ view:jet.view||"hud" }, lighting={ flood:0, consoles:0, chart:0, ...jet.lighting };
    const seat_lamps=()=>{}, cockpit_flood={ position:{ set(){} }, intensity:0 }, console_lights=[], chart_light={ intensity:0 }, DESIGN_EYE={ x:4.8, y:0.86 };
    const exterior={ position:1, formation:1, strobe:"bright", landing:false, ...jet.exterior };
    const v=()=>{ const o={ copy(){ return o; }, addScaledVector(){ return o; } }; return o; }, point=()=>({ visible:false, material:{ opacity:1 } });
    const ownship={ lights:!!jet.lights, gear:jet.gear??1, gearTarget:jet.gearTarget??1, group:{ userData:{} }, pos:v(), fwd:v(), up:v() }, datum=(st)=>st.pos;
    const aircraft_lights={ pos:[point(),point(),point(),point(),point(),point(),point()], strobe:[point(),point()], landing:[point()], spot:{ visible:true, intensity:7, position:v() }, spotTarget:{ position:v() }, nose:{ x:4.6, y:-1.2 } };
    ${body('handle_down')} ${body('strobing')}
    for(const name of jet.spare??[]) aircraft_lights[name].at(-1).userData={ spare:true };
    ${update} update_aircraft_lights();
    return { pos:aircraft_lights.pos, strobe:aircraft_lights.strobe, landing:aircraft_lights.landing, spot:aircraft_lights.spot.intensity>0, dark:!aircraft_lights.spot.visible, flood:cockpit_flood.intensity, chart:chart_light.intensity };`)(jet) as Frame
}
const shown = (points: Point[]) => points.map((p) => (p.visible ? p.material.opacity : 0))

describe('the cockpit\'s floods and chart light', () => {
  it('light the panel from the flood level and the lap from the chart level, in the cockpit view alone', () => {
    const lit = frame({ view: 'cockpit', lighting: { flood: 1, chart: 1 } })
    expect([lit.flood, lit.chart]).toEqual([0.12, 0.05])
    expect([frame({ view: 'cockpit', lighting: { flood: 0, chart: 1 } }).chart, frame({ view: 'cockpit', lighting: { flood: 0, chart: 0.5 } }).chart]).toEqual([0.05, 0.025])
    const hud = frame({ view: 'hud', lighting: { flood: 1, chart: 1 } })
    expect([hud.flood, hud.chart]).toEqual([0, 0])
  })
})

describe('the exterior lights', () => {
  it('show all seven position lights at the POSITION knob\'s level under the master switch', () => {
    expect(shown(frame({ lights: true }).pos)).toEqual([1, 1, 1, 1, 1, 1, 1])
    expect(shown(frame({ lights: true, exterior: { position: 0.5 } }).pos)).toEqual(Array(7).fill(0.5))
    expect(shown(frame({ lights: true, exterior: { position: 0 } }).pos)).toEqual(Array(7).fill(0))
    expect(shown(frame({ lights: false }).pos)).toEqual(Array(7).fill(0))
  })

  it('flash the two red strobes at BRT, dimmer at DIM, not at OFF or with the master off', () => {
    expect(shown(frame({ lights: true, at: 20 }).strobe)).toEqual([1, 1]) // in the flash
    expect(shown(frame({ lights: true, at: 500 }).strobe)).toEqual([0, 0]) // between flashes
    expect(shown(frame({ lights: true, at: 20, exterior: { strobe: 'dim' } }).strobe)).toEqual([0.35, 0.35])
    expect(shown(frame({ lights: true, at: 20, exterior: { strobe: 'off' } }).strobe)).toEqual([0, 0])
    expect(shown(frame({ lights: false, at: 20 }).strobe)).toEqual([0, 0])
  })

  it('leave dark a light the aircraft has no lamp for, a flashing one as a steady one', () => {
    const one = frame({ lights: true, at: 20, spare: ['pos', 'strobe'] }) // the F-16's one flash, on its fin
    expect([shown(one.pos), shown(one.strobe)]).toEqual([[1, 1, 1, 1, 1, 1, 0], [1, 0]])
  })

  it('light the landing light with LDG/TAXI ON, the handle DN and the gear down, the master switch aside (2.6.1.5)', () => {
    const down = { gear: 0, gearTarget: 0 }
    expect(frame({ ...down, exterior: { landing: true } }).spot).toBe(true)
    expect(frame({ ...down, lights: true, exterior: { landing: false } }).spot).toBe(false)
    expect(frame({ gear: 0, gearTarget: 1, exterior: { landing: true } }).spot).toBe(false) // the handle UP, the gear not yet moving
    expect(frame({ gear: 0.5, gearTarget: 0, exterior: { landing: true } }).spot).toBe(false) // still travelling
    expect(shown(frame({ ...down, exterior: { landing: true } }).landing)).toEqual([1])
  })

  // three makes every lit material's program again for another count of lights: the beam coming on held the game for seconds.
  it('keep the landing light\'s beam in the scene while it is off, dark, and out of the cockpit\'s own pass', () => {
    for (const jet of [{ gear: 0, gearTarget: 0, exterior: { landing: true } }, { gear: 1, gearTarget: 1 }, { gear: 0, gearTarget: 0, exterior: { landing: false } }]) expect(frame(jet).dark, JSON.stringify(jet)).toBe(false)
    const line = /\n\tconst spot=(new THREE\.SpotLight[^\n]*?;(?: spot\.[^\n;]*;)*)/.exec(body('build_aircraft_lights'))?.[1] ?? ''
    const spot = new Function('THREE', 'LAYER_OWN', `const spot=${line} return spot;`)(THREE, 1) as THREE.SpotLight
    expect([spot.visible, spot.intensity, spot.castShadow, spot.layers.mask]).toEqual([true, 0, false, 1])
  })

  it('hang the white tail light, the strobes, the fold and LEX pairs and the landing light at the points file\'s lights, on the parts that carry them', () => {
    expect(body('position_aircraft_lights')).toMatch(/if\(aircraft_lights&&x\) exterior_lights\(x\);/)
    const hang = body('exterior_lights')
    expect(hang).toMatch(/hang\(L\.pos\[0\],"position_fold_left"\); hang\(L\.pos\[1\],"position_fold_right"\); hang\(L\.pos\[2\],"position_tail"\);/)
    expect(hang).toMatch(/hang\(L\.pos\[3\],"position_lex_left"\); hang\(L\.pos\[4\],"position_lex_right"\);/)
    expect(hang).toMatch(/hang\(L\.strobe\[0\],"strobe_left"\); hang\(L\.strobe\[1\],"strobe_right"\); hang\(L\.landing\[0\],"landing"\);/)
    expect(hang).toMatch(/const node=\(l\.node&&x\.object\.getObjectByName\(l\.node\)\)\|\|x\.object/) // riding the folding wing or the nose strut where the points file says
    const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8')).points.lights as Record<string, { position: number[] }>
    for (const name of ['position_fold_left', 'position_fold_right', 'position_tail', 'position_lex_left', 'position_lex_right', 'strobe_left', 'strobe_right', 'landing'])
      expect(points[name]?.position, name).toHaveLength(3)
    // two red strobes where there were three white, and red, green, white, then the red and green pairs
    const build = body('build_aircraft_lights')
    expect(build.match(/strobe:\[[^\n]*/)?.[0].match(/mk\(0xff2020/g)?.length).toBe(2)
    expect(build.match(/pos:\[[\s\S]*?\],/)?.[0].match(/mk\(0x(\w+)/g)).toEqual(['mk(0xff2020', 'mk(0x20ff20', 'mk(0xffffff', 'mk(0xff2020', 'mk(0x20ff20', 'mk(0xff2020', 'mk(0x20ff20'])
  })

  it('light the ownship\'s formation strips on the FORMATION knob under the master switch, and other jets\' but the bandit\'s after dark', () => {
    const block = /\n\tif\(g\.userData\.glow&&g\.userData\.glow\.length\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(block).not.toBe('')
    const glow = (own: boolean, lights: boolean, formation: number, tod = 'night', other: 'mate' | 'bandit' | 'fallen' = 'mate') => new Function('own', 'lights', 'formation', 'tod', 'other', `${/\nfunction jet_lit\([^\n]*\n/.exec(source)![0]} const ownship={ lights }, bandit={}, st=own?ownship:other==="bandit"?bandit:{ fell:other==="fallen"?3:0 }, exterior={ formation }, cfg={ tod };
      const mm={ emissiveIntensity:-1, userData:{ glowmax:4 } }, g={ userData:{ glow:[mm] } }; ${block} return mm.emissiveIntensity;`)(own, lights, formation, tod, other) as number
    expect([glow(true, true, 1), glow(true, true, 0.5), glow(true, false, 1)]).toEqual([4, 2, 0])
    expect([glow(false, false, 0, 'night'), glow(false, true, 1, 'day')]).toEqual([4, 0])
    expect([glow(false, true, 1, 'night', 'bandit'), glow(false, true, 1, 'night', 'fallen')]).toEqual([0, 0])
  })

  it('replay the recorded master switch, the panel being the viewer\'s', () => {
    expect(source).toMatch(/const lights=n\("Lights",-1\); if\(lights>=0\) ownship\.lights=lights>0;/)
  })
})
