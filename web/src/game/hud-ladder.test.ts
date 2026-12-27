// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as navigate from './navigation'
import * as THREE from 'three'

// The pitch ladder rotates about the velocity vector (NATOPS A1-F18AC-NFM-000,
// I-2-102), so the two are drawn from one flight path and the ladder hangs on
// the marker as it is drawn. engine.ts reaches for WebGL at module scope and
// cannot be imported, so it is read as text, as hud-stack.test.ts does. The
// behaviour itself is flown in claude/scripts/air/hudcheck.py parts C and D.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const conformal = source.slice(source.indexOf('if(flight_symbols){'), source.indexOf('// ---- E bracket'))

describe('the pitch ladder hangs on the velocity vector', () => {
  // The velocity vector marks the flight path over the sea, as the INS gives it, except on the wheels below 80 kt of
  // ground speed, where the real jet's is invalid and holds the horizon on the HUD's vertical centreline (VRS
  // Superbug's HUD, from NATOPS). The flight path over the sea aboard the moving carrier is mostly the ship's, so a
  // marker drawn on it swung with her and flashed at its limit in every taxi turn.
  const valid = /const VECTOR_VALID=[^;]*;/.exec(source)?.[0] ?? ''
  const body = (() => { const at = source.indexOf('function flight_path('); return at < 0 ? '' : source.slice(at, source.indexOf('\n// hud_limit', at)) })()
  type Jet = { fwd: THREE.Vector3; up: THREE.Vector3; vel_dir: THREE.Vector3; speed: number; velx?: number; vely?: number; velz?: number; grounded?: boolean; launching?: boolean }
  const path = (jet: Jet) => new Function('THREE', 'ownship', `${valid} function on_ground(){ return ownship.launching||!!ownship.grounded; } ${body} return flight_path(new THREE.Vector3());`)(THREE, jet) as THREE.Vector3
  // A jet heading north (-z), pitched and rolled by the given degrees, moving at v (x east, y up, z south).
  const jet = (v: [number, number, number], o: { pitch?: number; roll?: number; grounded?: boolean; launching?: boolean } = {}): Jet => {
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler((o.pitch ?? 0) * Math.PI / 180, 0, -(o.roll ?? 0) * Math.PI / 180, 'YXZ'))
    return { fwd: new THREE.Vector3(0, 0, -1).applyQuaternion(q), up: new THREE.Vector3(0, 1, 0).applyQuaternion(q), vel_dir: new THREE.Vector3(0, 0, -1),
      speed: Math.hypot(...v), velx: v[0], vely: v[1], velz: v[2], grounded: o.grounded, launching: o.launching }
  }
  const knots = 0.514444

  it('marks the flight path over the sea in the air, and the horizon on the centreline on the wheels below 80 kt', () => {
    expect(valid).toBe('const VECTOR_VALID=80*0.514444;')
    const flying = path(jet([20, -3, -60], { pitch: 5, roll: 30 }))
    expect(flying.toArray().map((c) => +c.toFixed(4))).toEqual(new THREE.Vector3(20, -3, -60).normalize().toArray().map((c) => +c.toFixed(4))) // drift and all
    // Parked aboard the carrier, the ship carrying the jet 3 m/s at 42° off its nose, on a deck pitched 1° and rolled 2°.
    const parked = jet([3 * Math.sin(0.733), 0.02, -3 * Math.cos(0.733)], { pitch: 1, roll: 2, grounded: true })
    const held = path(parked)
    expect(held.y).toBeCloseTo(0, 6) // on the horizon
    expect(held.dot(new THREE.Vector3().crossVectors(parked.fwd, parked.up))).toBeCloseTo(0, 6) // on the HUD's vertical centreline
    expect(held.dot(parked.fwd)).toBeGreaterThan(0.99) // ahead, not behind
    expect(held.length()).toBeCloseTo(1, 6)
    for (const speed of [0, 10, 40, 79.9]) {
      const rolling = path(jet([0, 0.3, -speed * knots], { pitch: 3, grounded: true }))
      expect(rolling.y, `${speed} kt`).toBeCloseTo(0, 6) // neither the 3° nose-up attitude nor the deck heaving 0.3 m/s lifts it
    }
    expect(path(jet([20 * knots, 20, -70 * knots], { grounded: true })).y).toBeCloseTo(0, 6) // ground speed is the level speed: 73 kt, 82 kt only with the climb counted
    expect(path(jet([0, 0.3, -50 * knots], { pitch: 3, launching: true })).y).toBeCloseTo(0, 6) // the catapult's stroke below 80 kt
    const fast = path(jet([0, -1, -80.5 * knots], { pitch: 3, grounded: true }))
    expect(fast.y).toBeCloseTo(-1 / Math.hypot(1, 80.5 * knots), 6) // a rollout or a stroke past 80 kt shows the path
    expect(path(jet([0, 0, 0], {})).toArray()).toEqual([0, 0, -1]) // no velocity: the nose
  })

  it('takes the HUD and its DDI repeat from the one flight path, and flashes the limited marker and ghost twice a second', () => {
    expect(conformal).toMatch(/const path=flight_path\(_hud_path\);/)
    expect(conformal).toMatch(/fpm=proj_dir\(path,_hud_fpm_raw\)/)
    expect(source).toMatch(/const path=flight_path\(_ddi_path\);/)
    expect(source).not.toMatch(/2-ownship\.speed/)
    const symbols = source.slice(source.indexOf('function hud_symbols('), source.indexOf('// ---- E bracket', source.indexOf('function hud_symbols(')))
    expect(symbols).toMatch(/if\(!fpm_limited\|\|\(glance\*4\)%2<1\)\{/)
    expect(symbols).toMatch(/if\(ghost&&\(!ghost_limited\|\|\(glance\*4\)%2<1\)\)\{/)
    expect(source).not.toMatch(/glance\*6/)
  })

  it('keeps the ghost for the NAV cage and not for the limit', () => {
    // I-2-102 item 10: at its limit the velocity vector flashes; the ghost is
    // drawn when the vector is caged and the true position is more than 2° from
    // the caged one. A ghost on every limited marker read as a cage that was
    // never selected.
    expect(source).toMatch(/if\(master==="120c"\)\{[^}]*\} else if\(master==="nav"\) caged=!caged;/)
    expect(conformal).toMatch(/const cage=master==="nav"\?caged:!pa;/)
    expect(conformal).toMatch(/if\(cage\)\{ _hud_caged\[0\]=bore\[0\]; _hud_caged\[1\]=truth\[1\]; fpm=_hud_caged; \}/)
    expect(conformal).toMatch(/if\(cage&&Math\.abs\(truth\[0\]-bore\[0\]\)>2\*ppd\)\{ ghost_limited=hud_limit\(truth,centre,8\*ppd,_hud_ghost\); ghost=_hud_ghost; \}/)
    expect(conformal).not.toMatch(/fpm_true/)
  })

  it('cages on the key in NAV, always in the A/A masters, never with the landing symbology', () => {
    // ED manual: "In A/A it is always caged"; the uncage key only toggles NAV.
    const line = /const cage=[^\n]*;/.exec(conformal)?.[0] ?? ''
    const cage = new Function('master', 'pa', 'caged', `${line} return cage;`) as (master: string, pa: boolean, caged: boolean) => boolean
    expect(cage('nav', false, true)).toBe(true)
    expect(cage('nav', false, false)).toBe(false)
    for (const master of ['gun', '9m', '120c']) {
      expect(cage(master, false, false)).toBe(true)
      expect(cage(master, false, true)).toBe(true)
      expect(cage(master, true, true)).toBe(false)
    }
  })

  it('centres the limit, the cage and the boresight symbols on the nose in both first-person views', () => {
    // The HUD view took the screen centre for the boresight, which is where the
    // head looks, and the head holds where it is left: a look 12° up clamped a
    // level flight path to the 10° ring and flashed it (#35).
    const line = /const bore=[^\n]*;/.exec(source)?.[0] ?? ''
    expect(line).toMatch(/^const bore=proj_dir\(ownship\.fwd,_hud_bore\)\|\|\(_hud_bore\[0\]=cx,_hud_bore\[1\]=cy,_hud_bore\);/)
    const bore = new Function('glass', 'proj_dir', 'ownship', 'cx', 'cy', `const _hud_bore=[0,0]; ${line} return bore;`) as (
      glass: object | null, proj_dir: (d: string) => number[] | null, ownship: { fwd: string }, cx: number, cy: number) => number[]
    const nose = (d: string) => (d === 'nose' ? [300, 500] : null)
    expect(bore(null, nose, { fwd: 'nose' }, 640, 380)).toEqual([300, 500])
    expect(bore({}, nose, { fwd: 'nose' }, 640, 380)).toEqual([300, 500])
    expect(bore(null, () => null, { fwd: 'nose' }, 640, 380)).toEqual([640, 380])
    expect(conformal).toMatch(/const centre=proj_dir\([^\n]*\)\|\|bore;/) // the limit's own centre, the optical centre, is found from the nose
  })

  it('references the ladder to the marker as drawn, limit included', () => {
    // On the unlimited flight path the ladder sat a crab angle's width to the
    // side of a marker held at its limit.
    expect(conformal.indexOf('fpm_limited=hud_limit(')).toBeGreaterThan(0)
    expect(conformal.indexOf('const marked=')).toBeGreaterThan(conformal.indexOf('fpm_limited=hud_limit('))
    expect(conformal).toMatch(/const marked=fpm\?/)
    expect(conformal).toMatch(/const ladFwd=_hud_level\.set\(marked\.x,0,marked\.z\)/)
  })
})

// NATOPS 2.13.4.8.11 item 13: the centre of the AOA bracket is the optimum
// approach AOA, and the bracket moves lower with respect to the velocity vector
// as AOA increases and higher as it decreases - a slow jet sees its marker ride
// high in the bracket. The section is run against a recording context.
describe('the AoA bracket rides the velocity vector', () => {
  const bracket = source.slice(source.indexOf('// ---- E bracket'), source.indexOf('// ---- ILS deviation bars'))
  const HH = 900, dpp = HH / 45, fpm = [400, 300]
  const offset = (aoa: number) => {
    const moves = new Function('aoa', `const fpm=[${fpm}], pa=true, HH=${HH}, hs=1, ownship={ grounded:false, aoa }, onspeed=()=>8.1;
      const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}};
      const moves=[]; const hctx=new Proxy({}, { get:(t,k)=>k==='moveTo'?(x,y)=>moves.push([x,y]):()=>{}, set:()=>true });
      ${bracket} return moves;`)(aoa) as [number, number][]
    expect(moves.length).toBe(2) // the bracket's open end, then its centre tick
    return moves[1][1] - fpm[1]
  }

  it('centres on the marker at the optimum approach AOA', () => {
    expect(bracket).toMatch(/^\/\/ ---- E bracket/)
    expect(offset(8.1)).toBeCloseTo(0, 9)
  })

  it('sits lower when slow and higher when fast, a degree of AOA to a degree of the HUD', () => {
    expect(offset(9.3)).toBeCloseTo(1.2 * dpp, 9) // canvas y runs down: positive is lower
    expect(offset(6.9)).toBeCloseTo(-1.2 * dpp, 9)
  })

  it('stops 3.5° off the marker', () => {
    expect(offset(20)).toBeCloseTo(3.5 * dpp, 9)
    expect(offset(0)).toBeCloseTo(-3.5 * dpp, 9)
  })
})

// NATOPS 2.13.4.8.11 item 13: when any two landing gear are down, Mach, g and
// peak g are deleted and the AOA bracket, extended horizon bar and waterline
// appear - the gear alone decides, at any airspeed. The section of draw_hud
// that sets the gate is run for a sequence of states, so any memory it keeps
// from frame to frame carries over as it does in flight.
describe('the landing symbology gate', () => {
  const start = source.indexOf('\tconst ppd=HH/camera.fov;'), end = source.indexOf('\tlet fpm=null;', start)
  const section = source.slice(start, end)
  const landing = /\nfunction hud_landing\(\)\{[^\n]*\n/.exec(source)?.[0]   // the gate's one-line helper, lifted with the section that calls it
  if (!landing) throw new Error('hud_landing not found in engine.ts')
  const gate = (states: { gear: number; speed: number }[]) => new Function('states', `const HH=900, camera={ fov:60 }, trim_law=()=>0, airframe=()=>({});
    let trim_manual=0, hud_pa=false;
    return states.map((s)=>{ const ownship={ gear:s.gear, cas:s.speed, speed:s.speed }; ${landing} ${section} return pa; });`)(states) as boolean[]

  it('is on whenever the gear is down and locked, at any airspeed', () => {
    expect(section).toMatch(/const pa=/)
    expect(gate([{ gear: 0, speed: 60 }])).toEqual([true])
    expect(gate([{ gear: 0, speed: 130 }])).toEqual([true]) // 253 knots
  })

  it('is off whenever the gear is not down and locked, including just after it comes up', () => {
    expect(gate([{ gear: 1, speed: 60 }])).toEqual([false])
    expect(gate([{ gear: 0.3, speed: 60 }])).toEqual([false]) // in transit
    expect(gate([{ gear: 0, speed: 70 }, { gear: 1, speed: 70 }])).toEqual([true, false]) // a bolter's climb-out
  })
})

// NATOPS 2.13.4.8.11 item 10: the velocity vector is limited to an 8° radius
// circle centred at the HUD optical centre, which item 2 puts 4° below the
// waterline. The code between the flight path and the cage is run with the
// nose along -z and an equidistant projection, so a screen pixel is a degree
// off the nose, y down.
describe('the velocity vector limit', () => {
  const from = conformal.indexOf('\n', conformal.indexOf('const path=flight_path(_hud_path);')) + 1
  const section = conformal.slice(from, conformal.indexOf('\tconst cage='))
  const held = /\nfunction hud_limit\(p,centre,rmax,out\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  const proj_dir = (d: THREE.Vector3) => [Math.atan2(d.x, -d.z) / (Math.PI / 180), -Math.atan2(d.y, Math.hypot(d.x, d.z)) / (Math.PI / 180)]
  const ownship = { fwd: new THREE.Vector3(0, 0, -1), up: new THREE.Vector3(0, 1, 0) }
  // the section finds the optical centre; the marker is held about it at 8° (draw_hud's 8*ppd), as draw_hud holds it
  const limit = new Function('THREE', 'ownship', 'proj_dir', 'bore', 'ppd', 'D2R', `const _hud_centre=new THREE.Vector3(), _hud_optical=[0,0]; ${section} ${held}
    return (p)=>{ const out=[0,0], limited=hud_limit(p,centre,8*ppd,out); return [out,limited]; };`)(
    THREE, ownship, proj_dir, [0, 0], 1, Math.PI / 180) as (p: number[]) => [number[], boolean]

  it('leaves an on-speed approach and a path 11° below the nose alone', () => {
    expect(held).not.toBe('')
    expect(conformal).toMatch(/fpm_limited=hud_limit\(fpm,centre,8\*ppd,_hud_marker\);/)
    expect(limit([0, 8.1])[1]).toBe(false)
    expect(limit([0, 11])[1]).toBe(false)
  })

  it('holds a path 5° above the nose, or 8° to the side of it, on the circle 8° from the optical centre', () => {
    for (const path of [[0, -5], [8, 0], [-8, 0]]) {
      const [held, limited] = limit(path)
      expect(limited, String(path)).toBe(true)
      expect(Math.hypot(held[0], held[1] - 4), String(path)).toBeCloseTo(8, 6)
    }
    expect(limit([0, -5])[0][1]).toBeCloseTo(-4, 6) // straight up from the centre, 4° above the nose
  })
})

// Figure 2-26: the waterline symbol is a W with level wings, the ghost velocity
// vector is the wings and tail without the circle, and the horizon bar, extended
// or not, ends in short downward ticks as the pitch lines end in ticks toward it.
describe('the HUD symbols as figure 2-26 draws them', () => {
  const record = () => {
    const paths: { points: number[][]; end: string; width: number; dash: number }[] = []
    let points: number[][] = [], width = 1, dash = 0
    const arcs: number[][] = []
    const hctx = new Proxy({}, { get: (_, k) => {
      if (k === 'beginPath') return () => { points = [] }
      if (k === 'moveTo' || k === 'lineTo') return (x: number, y: number) => points.push([k === 'moveTo' ? 0 : 1, x, y])
      if (k === 'arc') return (x: number, y: number, r: number) => arcs.push([x, y, r])
      if (k === 'setLineDash') return (d: number[]) => { dash = d.length }
      if (k === 'stroke' || k === 'fill') return () => paths.push({ points, end: String(k), width, dash })
      return () => {}
    }, set: (_, k, v) => { if (k === 'lineWidth') width = v; return true } })
    return { hctx, paths, arcs }
  }
  const section = (from: string, to: string) => {
    const start = source.indexOf(from), end = source.indexOf(to, start)
    if (start < 0 || end < 0) throw new Error(`${from} not found in engine.ts`)
    return source.slice(start, end)
  }

  // the waterline section against the navigation suite: aligned and navigating unless told otherwise
  const waterline = (pa: boolean, reference = 'auto', change: (nav: navigate.Navigation) => void = () => {}, time = 0) => {
    const c = record(), nav = navigate.fresh(1)
    navigate.ready(nav, { x: 0, z: 0 })
    change(nav)
    const left = new Function('hctx', 'pa', 'bore', 'hs', 'GR', 'navigate', 'nav', 'reference', 'fpm', 'ghost', 'glance',
      `${section('\t// ---- waterline symbol', '\t// ---- the velocity vector')} return { fpm, ghost };`)(c.hctx, pa, [100, 100], 1, 'g', navigate, nav, reference, [50, 60], [70, 60], time) as { fpm: number[] | null; ghost: number[] | null }
    return { paths: c.paths, ...left }
  }
  it('draws the waterline symbol as a W', () => {
    const [w] = waterline(true).paths
    expect(w.points.map(([, x, y]) => [x, y])).toEqual([[84, 100], [92, 100], [96, 107], [100, 100], [104, 107], [108, 100], [116, 100]])
  })

  it('keeps the velocity vector and draws no waterline up and away with the INS navigating', () => {
    const d = waterline(false)
    expect(d.paths).toEqual([])
    expect(d.fpm).toEqual([50, 60]); expect(d.ghost).toEqual([70, 60])
  })

  it('puts the waterline symbol in the velocity vector\'s place without INS attitude, or with ATT at STBY (2.13.4.8.13)', () => {
    for (const d of [waterline(false, 'stby'), waterline(false, 'auto', (nav) => { nav.ins.mode = 'off' })]) {
      expect(d.paths.length).toBe(1)
      expect(d.paths[0].points[0].slice(1)).toEqual([84, 100])
      expect(d.fpm).toBeNull(); expect(d.ghost).toBeNull()
    }
  })

  it('flashes the velocity vector slowly on air data velocities, and holds it steady on GPS ones', () => {
    const attitude = (nav: navigate.Navigation) => { nav.ins.mode = 'gyro' }
    const blind = (nav: navigate.Navigation) => { nav.ins.mode = 'gyro'; nav.gps.search = 500 }
    expect(waterline(false, 'auto', blind, 0.2).fpm).toEqual([50, 60])
    expect(waterline(false, 'auto', blind, 0.7).fpm).toBeNull()
    expect(waterline(false, 'auto', blind, 0.7).paths).toEqual([]) // no waterline: the attitude is still the INS's
    expect(waterline(false, 'auto', attitude, 0.7).fpm).toEqual([50, 60])
  })

  it('draws the ghost as the wings and tail without the circle, solid', () => {
    const c = record()
    new Function('hctx', 'fpm', 'ghost', 'fpm_limited', 'ghost_limited', 'cage', 'bore', 'hs', 'GR', 'glance', 'hud_ladder', 'hud_priority',
      `${section('\t// ---- the velocity vector, placed above', '\t// ---- the course line')}`)(c.hctx, [100, 100], [140, 100], false, false, true, [100, 80], 1, 'g', 0, {}, false)
    expect(c.arcs.map(([x, y]) => [x, y])).toEqual([[100, 100]])
    const ghost = c.paths.find(path => path.points.some(([, x]) => x > 125))
    expect(ghost?.points.map(([, x, y]) => [x, y])).toEqual([[134, 100], [126, 100], [146, 100], [154, 100], [140, 94], [140, 88]])
    expect(ghost?.dash).toBe(0)
  })

  it('dots the velocity vector\'s centre while the TDC is at the HUD (#21, the DCS guide)', () => {
    const c = record()
    new Function('hctx', 'fpm', 'ghost', 'fpm_limited', 'ghost_limited', 'cage', 'bore', 'hs', 'GR', 'glance', 'hud_ladder', 'hud_priority',
      `${section('\t// ---- the velocity vector, placed above', '\t// ---- the course line')}`)(c.hctx, [100, 100], null, false, false, true, [100, 80], 1, 'g', 0, {}, true)
    expect(c.arcs).toEqual([[100, 100, 6], [100, 100, 1.5]])
    expect(c.paths[c.paths.length - 1]?.end).toBe('fill')
  })

  it('ends the horizon bar in short downward ticks, extended or not, and the pitch lines toward the horizon', () => {
    const body = /\n(\t\tconst wide=[\s\S]*?\n\t\thctx\.restore\(\);) \}/.exec(source)?.[1] ?? ''
    expect(body).not.toBe('')
    const ends = (p: number, pa: boolean) => {
      const c = record()
      const D2R = Math.PI / 180
      // the ladder line's ends straight across the screen, so the local frame is the screen's
      const dir_at = (_f: unknown, _r: unknown, across: number, up: number) => [400 - across * 1000, 300 - up * 1000]
      new Function('hctx', 'pitch', 'pa', 'hs', 'GR', 'D2R', 'proj_dir', 'dir_at', 'ladFwd', 'rightH', `let horizon=null; const _pitch_dir=null, _pitch_left=[0,0], _pitch_right=[0,0], _pitch_horizon=[0,0]; for(const p of [pitch]){ const pr=p*D2R; ${body} }`)(
        c.hctx, p, pa, 1, 'g', D2R, (d: number[]) => d, dir_at, null, null)
      return c.paths.filter(path => path.points.length === 3).map(path => { const [, [, x1, y1], [, x2, y2]] = path.points; return [x2 - x1, y2 - y1] })
    }
    expect(ends(0, false)).toEqual([[0, 9], [0, 9]])
    expect(ends(0, true)).toEqual([[0, 9], [0, 9]])
    expect(ends(5, false)).toEqual([[0, 9], [0, 9]])
    expect(ends(-5, false)).toEqual([[0, -9], [0, -9]])
  })
})

