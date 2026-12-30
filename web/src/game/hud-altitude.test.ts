// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { figures, lacks, Turning } from './edge'

// The altitude box and what stacks on it. The vertical velocity sits one line
// above the box, right-justified so its last digit lands on the altitude's
// last digit, in the standard digit size (Chuck's guide p.339, the JHMCS
// repeat of the HUD symbology: 5110 over 6880), and only in NAV and the
// landing configuration (NATOPS 2.13.4.8 item 12). engine.ts reaches for
// WebGL at module scope and cannot be imported, so it is read as text.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

const altitude = /hctx\.fillText\(String\(shown\),(lx\+\d+),wly\+16\)/.exec(source)
const tail = /hctx\.fillText\(restStr,(lx\+\d+),wly\+17\)/.exec(source)
const vertical = /\n\tif\((.+?)\)\{ hctx\.font="(\d+)px 'Hornet Display', monospace"; hctx\.textAlign="(\w+)";[^\n]*\n\t\thctx\.fillText\(signed\(vs,10\),(lx\+\d+),(wly-\d+)\);/.exec(source)

describe('the vertical velocity over the altitude box', () => {
  it('is right-justified on the altitude digits, one line above the box, in the standard size', () => {
    expect(altitude?.[1]).toBe('lx+88')
    expect(tail?.[1]).toBe('lx+88')
    expect(vertical?.[3]).toBe('right')
    expect(vertical?.[4]).toBe('lx+88')
    expect(vertical?.[5]).toBe('wly-12')
    expect(Number(vertical?.[2])).toBe(13)
  })

  it('shows in NAV and the landing configuration only', () => {
    expect(vertical?.[1]).toBe('(master==="nav"||pa)&&!limited&&keep("VSI",3)') // and not in a mission computer's backup set on the helmet (2.21.15), nor rejected there by REJECT SETUP; no HUD reject level removes it
  })

  // On the deck and in level flight the velocity is a rounding error either
  // side of nothing: signed from the raw value it flickered between 0 and -0,
  // and alpha read -0.0 the same way.
  it('signs the vertical velocity and alpha from the rounded figure, so nothing reads -0', () => {
    const signed = /\nfunction signed\(value,step\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    const start = source.indexOf('\t// ---- vertical velocity above the altitude box'), end = source.indexOf('\t// ---- bank angle scale', start)
    expect(signed).not.toBe('')
    expect(start).toBeGreaterThan(0)
    const read = (fpm: number, aoa: number) => new Function('fpm', 'aoa', `const master="nav", pa=false, limited=false, keep=()=>true, lx=0, wly=0, ax=0, last_out=null, STATE={}, peak_g=1, text=[];
      const ownship={ vel_dir:{ y:fpm/196.85 }, speed:1, aoa, gload:1 }, hctx={ fillText:(s)=>text.push(String(s)) };
      ${signed}
      ${source.slice(start, end)} return text;`)(fpm, aoa) as string[]
    expect(read(-3, -0.04).slice(0, 2)).toEqual(['0', '\u03b1 0.0'])
    expect(read(4, 0.04).slice(0, 2)).toEqual(['0', '\u03b1 0.0'])
    expect(read(-6, -0.06).slice(0, 2)).toEqual(['-10', '\u03b1 -0.1'])
    expect(read(-480, 8.1).slice(0, 2)).toEqual(['-480', '\u03b1 8.1'])
    expect(read(1234, 12.25).slice(0, 2)).toEqual(['1230', '\u03b1 12.3'])
  })
})

// NATOPS 2.13.4.8.11 item 2: the airspeed and altitude box tops are the
// waterline. The instrument cluster is laid out about cx,cy with the waterline
// datum 4° above, and both first-person views move that datum onto the
// projected nose, so the cluster rides the airframe rather than the head. The
// HUD view's own game furniture - the heading scale against the window's top
// and the throttle gauge at its edge - stays in screen space. Each section is
// run against a canvas stand-in that tracks the transform.
describe('the instrument cluster rides the nose', () => {
  const HH = 720, cx = 640, cy = 360, ppdv = HH / 45
  const section = (from: string, to: string) => {
    const start = source.indexOf(from), end = source.indexOf(to, start)
    if (start < 0 || end < 0) throw new Error(`${from} not found in engine.ts`)
    return source.slice(start, end)
  }
  interface Canvas { hctx: object; point: (x: number, y: number) => number[]; moves: number[][]; rects: number[][]; fills: number[][]; words: [string, number, number][] }
  const canvas = (start = [1, 0, 0, 1, 0, 0]): Canvas => {
    let m = [...start]
    const stack: number[][] = [], moves: number[][] = [], rects: number[][] = [], fills: number[][] = [], words: [string, number, number][] = []
    const point = (x: number, y: number) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]
    const hctx = new Proxy({}, { get: (_, k) => {
      if (k === 'save') return () => stack.push([...m])
      if (k === 'restore') return () => { m = stack.pop() ?? m }
      if (k === 'translate') return (dx: number, dy: number) => { m[4] += m[0] * dx + m[2] * dy; m[5] += m[1] * dx + m[3] * dy }
      if (k === 'scale') return (sx: number, sy: number) => { m[0] *= sx; m[1] *= sx; m[2] *= sy; m[3] *= sy }
      if (k === 'getTransform') return () => ({ a: m[0], b: m[1], c: m[2], d: m[3], e: m[4], f: m[5] })
      if (k === 'setTransform') return (t: { a: number; b: number; c: number; d: number; e: number; f: number }) => { m = [t.a, t.b, t.c, t.d, t.e, t.f] }
      if (k === 'moveTo') return (x: number, y: number) => moves.push(point(x, y))
      if (k === 'strokeRect') return (x: number, y: number) => rects.push(point(x, y))
      if (k === 'fillRect') return (x: number, y: number, w: number, h: number) => fills.push([...point(x, y), w, h])
      if (k === 'fillText') return (s: string, x: number, y: number) => words.push([s, ...(point(x, y) as [number, number])])
      if (k === 'measureText') return (s: string) => ({ width: 7 * String(s).length })
      return () => {}
    }, set: () => true })
    return { hctx, point: (x, y) => point(x, y), moves, rects, fills, words }
  }
  const THREE = { MathUtils: { clamp: (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v)) } }

  it('puts the waterline datum on the projected nose in the HUD view and on the glass', () => {
    const opening = section('// ---- instrument furniture (#133)', '\tconst ppdv=HH/45;')
    for (const [glass, hs] of [[null, 1], [{}, 0.8]] as [object | null, number][]) {
      const c = canvas()
      new Function('hctx', 'glass', 'glass_clip', 'flight_symbols', 'bore', 'hs', 'cx', 'cy', 'HH', 'sym', `${opening} }`)(c.hctx, glass, () => {}, true, [300, 500], hs, cx, cy, HH, 1)
      const [x, y] = c.point(cx, cy - 4 * ppdv)
      expect([x, y], glass ? 'cockpit' : 'HUD view').toEqual([300, 500])
    }
  })

  it('keeps the HUD view\'s heading scale against the window\'s top edge, and the glass\'s on the layout', () => {
    const heading = section('\t// ---- heading scale:', '\t// ---- airspeed box')
    const run = (glass: object | null) => {
      const c = canvas([1, 0, 0, 1, -340, 156]) // the cluster's move onto the nose
      new Function('hctx', 'screen', 'glass', 'rej', 'aa', 'cx', 'cy', 'ppdv', 'GR', 'ownship', 'carrier_ols', 'THREE', 'master', 'nav', 'hud_steer', `const limited=false, worn=null, hold={ engaged:false, modes:{ attitude:false, select:false, barometric:false, radar:false, coupled:false }, source:"track", caution:-Infinity, flash:-Infinity }, link={ selected:false, five:null, six:null }, autopilot={ cue:()=>false, cautions:()=>[], advisories:()=>[] }, hud_link=()=>"", hud_coupled=()=>""; let coupled=""; const keep=(symbol,level)=>rej<level; ${/\nfunction hud_tape\([^\n]*\n/.exec(source)?.[0] ?? ''} ${heading}`)(
        c.hctx, { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }, glass, 0, false, cx, cy, ppdv, 'g', { fwd: { x: 0, z: -1 } }, false, THREE, 'nav', { magnetic: false, variation: 0 }, () => null)
      return c.moves[0] // the first tick, at the scale's left end
    }
    expect(run(null)).toEqual([cx - 15 * 7, 46])
    expect(run({})).toEqual([cx - 15 * 7 - 340, cy - 150 + 156])
  })

  it('keeps the HUD view\'s throttle gauge at the window\'s edge', () => {
    const gauge = section('\t// ---- throttle gauge:', '\t// ---- gear / hook status')
    const draw = (furnished: boolean, own: string | null = null, o: { travel?: number; power?: number; ground?: boolean; waiting?: boolean; load?: number; lever?: object } = {}) => {
      const c = canvas()
      new Function('hctx', 'furnished', 'cy', 'GR', 'ownship', 'pad_levers', 'own_aircraft', 'pit_station', 'airframe', 'edge_figures', 'edge_lacks', 'path_turn', 'on_ground', 'lever_wait', 'hud_lever', 'throttle_travel', `const last_out=null, sim_time=0, peak_g=7, test_active=false; ${gauge}`)(
        c.hctx, furnished, cy, 'g', { throttle: 1, burner: 1, spool: 1, stage: 1, speed: 200, aoa: 5, gload: o.load ?? 6, vel_dir: { x: 0, y: 0.1, z: -1 }, ...(o.power === undefined ? {} : { group: { userData: { exterior: { sound: () => ({ power: o.power }) } } } }) }, { throttle: o.lever ?? { armed: false, rest: 0.4 } },
        () => own ?? 'fa18c', own ? {} : null, airframe, figures, lacks, new Turning(), () => !!o.ground, !!o.waiting, (x: number, y: number) => c.words.push(['lever', x, y]), () => o.travel ?? 1)
      return c
    }
    for (const own of [null, 'typhoon', 'rafale']) { // whichever aircraft's own display stands in the middle
      expect(draw(true, own).rects[0], String(own)).toEqual([25, cy - 70])
      expect(draw(false, own).rects).toEqual([]) // the cockpit view, and the HUD view's clean and bare overlays (#260)
      expect(draw(false, own).words).toEqual([])
    }
    const said = (...how: Parameters<typeof draw>) => draw(...how).words.map(([word]) => word)
    expect(said(true)).toEqual(['THR', '161%', 'AB 5', '0.0°/s']) // the turn rate in a hard turn for every aircraft, the rest beside a display that leaves it out
    expect(said(true, null, { load: 1 })).toEqual(['THR', '161%', 'AB 5'])
    expect(said(true, 'typhoon')).toEqual(['THR', '150%', 'AB 5', 'α 5.0', 'VS 3940', 'MAX G 7.0', '0.0°/s'])
    expect(said(true, 'a10c').slice(0, 2)).toEqual(['THR', '100%']) // no reheat, whatever the lever's last quarter asks
    expect(said(true, 'sr22', { power: 0.62 })).toEqual(['THR', '62%', 'α 5.0', 'MAX G 7.0', '0.0°/s']) // its engine's power, whatever its propeller's speed; its own display shows its climb
    expect([draw(true, 'typhoon').moves.length, draw(true, 'sr22').moves.length]).toEqual([1, 0]) // no detent short of full power without an afterburner
    expect(draw(true, 'sr22', { travel: 0.5 }).fills).toEqual([[25, cy, 10, 70]]) // its lever half way, half the bar
    expect(said(true, 'typhoon', { ground: true })).toEqual(['THR', '150%', 'AB 5'])
    expect(said(true, 'typhoon', { waiting: true })[0]).toBe('lever') // the approach start's lever to be met, which the F/A-18C's own display says
    expect(said(true, null, { waiting: true })[0]).toBe('THR')
    // the H125's own display shows its power's limit: the gauge comes only for a stick's lever that has yet to take over
    expect([draw(true, 'h125').rects, said(true, 'h125')]).toEqual([[], ['MAX G 7.0', '0.0°/s']])
    expect(said(true, 'h125', { lever: { armed: true, last: 0.4 } })).toEqual(['MAX G 7.0', '0.0°/s'])
    expect(said(true, 'h125', { lever: { armed: false, seed: true } })).toEqual(['MAX G 7.0', '0.0°/s']) // a stick not heard from yet
    expect(said(true, 'h125', { lever: { armed: false, last: 0.4 }, power: 0.9 }).slice(0, 2)).toEqual(['THR', '90%'])
    expect(said(true, 'h125', { waiting: true })[0]).toBe('lever')
    expect(draw(true, 'typhoon').words.slice(3).map(([, x, y]) => [x, y - cy])).toEqual([[56, -58], [56, -38], [56, -18], [56, 2]])
    expect(draw(true).words.slice(3).map(([, x, y]) => [x, y - cy])).toEqual([[56, 2]]) // in one place, whatever stands above it
  })
})

// NATOPS 2.13.4.8.1 and figure 2-26 sheet 2: REJ 1 removes the airspeed and
// altitude boxes, and REJ 2 with it - the airspeed, the altitude and the
// altimeter setting under it stay at every reject level. The section is run
// against a recording canvas.
// The FPAS's climb airspeed prompt (2.3.1.1.8, figure 2-7): over the airspeed box, with CLIMB boxed on
// the FPAS display, in the NAV master mode and the reject switch at NORM; XXXX with no climb to be had.
describe('the climb airspeed prompt', () => {
  const start = source.indexOf('\t// ---- airspeed box (left)'), end = source.indexOf('\t// ---- altitude box (right)', start)
  const box = source.slice(start, end)
  const draw = (o: { climb?: boolean; master?: string; declutter?: number; prompt?: string } = {}) => new Function(`const GR='g', cx=640, ppdv=16, wly=344, master=${JSON.stringify(o.master ?? 'nav')}, rej=${o.declutter ?? 0}, limited=false, keep=(symbol,level)=>rej<level;
    const ownship={ cas:100, speed:100, gauges:{} }, nav={}, navigate={ required:()=>null, place:()=>null }, nav_sense=()=>({}), aiming=null;
    const fpas={ climb:${o.climb ?? true} }, fpas_climb=()=>(${o.prompt ?? '{ speed:260, rate:80, calibrated:150 }'});
    const text=[];
    const hctx=new Proxy({}, { get:(t,k)=>k==='fillText'?(s,x,y)=>text.push([String(s),x,y]):()=>{}, set:()=>true });
    ${box} return text;`)() as [string, number, number][]
  it('writes the climb airspeed in knots over the airspeed box', () => {
    expect(start).toBeGreaterThan(0)
    const ax = 640 - 4.2 * 16
    expect(draw()).toContainEqual(['292', ax - 8, 344 - 14]) // 150 m/s
    expect(draw({ prompt: 'null' })).toContainEqual(['XXXX', ax - 8, 344 - 14])
  })
  it('writes nothing without CLIMB, outside NAV or with the reject switch off NORM', () => {
    for (const o of [{ climb: false }, { master: 'gun' }, { declutter: 1 }, { declutter: 2 }]) {
      expect(draw(o).map(([t]) => t), JSON.stringify(o)).toEqual(['194'])
    }
  })
})

describe('the reject switch keeps the airspeed and altitude', () => {
  const start = source.indexOf('\t// ---- airspeed box (left)'), end = source.indexOf('\t// ---- target ranging data', start)
  const boxes = source.slice(start, end)
  const reading = /\nfunction altitude_reading\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  const draw = (declutter: number) => new Function('rej', `const limited=false, keep=(symbol,level)=>rej<level, GR='g', cx=640, ppdv=16, wly=344, alt_radar=false, sim_time=10, glance=10, RADAR={ sil:false }, baro_error=()=>0, radalt_inhibited=()=>RADAR.sil, master='gun';   // an A/A master: the groundspeed cue under the airspeed box is NAV's (navigation-cockpit.test.ts)
    const ownship={ cas:100, speed:100, pos:{ x:0, y:1000, z:0 } }, ground_height=()=>0, fpas={ climb:false }, aiming=null; ${reading}
    let baro_armed=false, baro_shown=8, baro_flash=false, baro_set=2992, baro_last=2992;   // the setting changed 2 s ago (baro_update's latch): the readout shows steadily
    const text=[], rects=[];
    const hctx=new Proxy({}, { get:(t,k)=>k==='fillText'?(s)=>text.push(String(s)):k==='strokeRect'?(x,y,w,h)=>rects.push([x,y,w,h]):k==='measureText'?(s)=>({ width:7*String(s).length }):()=>{}, set:()=>true });
    ${boxes} return { text, rects };`)(declutter) as { text: string[]; rects: number[][] }

  it('boxes them at NORM', () => {
    expect(start).toBeGreaterThan(0)
    const d = draw(0)
    expect(d.rects.length).toBe(2)
    for (const value of ['194', '3', '281', '29.92']) expect(d.text).toContain(value)
  })

  it('removes only the boxes at REJ 1 and REJ 2', () => {
    for (const declutter of [1, 2]) {
      const d = draw(declutter)
      expect(d.rects, `REJ ${declutter}`).toEqual([])
      for (const value of ['194', '3', '281', '29.92']) expect(d.text, `REJ ${declutter}`).toContain(value)
    }
  })
})

// NATOPS 2.13.4.8.1's list of what the reject switch removes names none of the
// weapons' ranging - the radar's range and closure, the AIM-120's launch zone,
// the 9M's range scale - so they stay at every reject level on the HUD (#148).
describe('the reject switch keeps the weapons\' ranging', () => {
  it('keeps the range and closure under the altitude box at REJ 1 and REJ 2', () => {
    const start = source.indexOf('\t// ---- target ranging data'), end = source.indexOf('\t// ---- vertical velocity', start)
    const block = source.slice(start, end)
    const text = (rej: number) => new Function(`const rej=${rej}, aa=true, boxed={}, rng=3000, vc=150, limited=false, GR='g', lx=700, wly=300, ppdv=20;
      const text=[]; const hctx=new Proxy({}, { get:(t,k)=>k==='fillText'?(s)=>text.push(String(s)):()=>{}, set:()=>true }); ${/\nfunction signed\(value,step\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''}
      ${block} return text;`)() as string[]
    expect(start).toBeGreaterThan(0)
    const norm = text(0)
    expect(norm).toContain('RDR')
    expect(norm).toContain('290V') // 150 m/s closing, to the nearest 10 knots
    expect([text(1), text(2)]).toEqual([norm, norm])
  })
  it('draws the AIM-120\'s launch zone at every HUD reject level', () => {
    const line = /\n\tif\(master==="120c"&&keep\("NIRD CIRCLE",\d\)&&!limited\) hud_launch_zone\([^\n]*\n/.exec(source)?.[0] ?? ''
    const drawn = (rej: number) => new Function(`const master='120c', worn=null, rej=${rej}, limited=false, keep=(symbol,level)=>rej<level, hctx={}, GR='g', cx=0, cy=0, ppdv=20, ax=0, lx=0, axes={}; let calls=0; const hud_launch_zone=()=>{ calls++; }; ${line} return calls;`)() as number
    expect(line).not.toBe('')
    expect([drawn(0), drawn(1), drawn(2)]).toEqual([1, 1, 1])
  })
  it('draws the 9M\'s NIRD at every reject level', () => {
    const line = /\n\tif\(master==="9m"&&keep\("NIRD CIRCLE",\d\)&&!limited\) heat_steering\([^\n]*\n/.exec(source)?.[0] ?? ''
    const drawn = (rej: number) => new Function(`const master='9m', worn=null, rej=${rej}, limited=false, keep=(symbol,level)=>rej<level, hctx={}, GR='g', cx=0, wly=0, ppdv=20; let calls=0; const heat_steering=()=>{ calls++; }; ${line} return calls;`)() as number
    expect(line).not.toBe('')
    expect([drawn(0), drawn(1), drawn(2)]).toEqual([1, 1, 1])
  })
})
