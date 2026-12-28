// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  DEVIATIONS,
  ONSPEED,
  SEGMENTS,
  WAVEOFFS,
  pass_down,
  pass_grade,
  pass_ramp,
  pass_sample,
  pass_start,
  pass_wire,
  points,
  remarks,
  segment_of,
  tally,
  terms,
  type Pass,
} from './lso'
import ford from '../assets/ford.json'
import { airframe } from './airframes'
import { type Contract, layout } from './ship'

// A pass flown from the start to the wire with the given deviations per
// segment: [glideslope °, lateral m (+ left), alpha °, settle m/s]. A segment
// left out is flown clean and on speed.
function flown(
  deviations: Partial<
    Record<'X' | 'IM' | 'IC' | 'AR', [number, number, number, number?]>
  >
): Pass {
  const pass = pass_start()
  const middle = { X: 1500, IM: 900, IC: 400, AR: 150 } as const
  for (const [segment, along] of Object.entries(middle) as [
    'X' | 'IM' | 'IC' | 'AR',
    number,
  ][]) {
    const [glideslope, lateral, alpha, settle] = deviations[segment] ?? [
      0,
      0,
      ONSPEED,
      0,
    ]
    pass_sample(pass, along, glideslope, lateral, alpha, settle ?? 0)
  }
  return pass
}

const soft = { sink: 3, bank: 0, short: -12 }
const grade = (pass: Pass, night = false) =>
  pass_grade(pass, soft, false, 'trap', night).grade

describe('segment_of', () => {
  it('names the parts of the groove by distance short of the touchdown', () => {
    expect(segment_of(1900)).toBeNull()
    expect(segment_of(1500)).toBe('X')
    expect(segment_of(900)).toBe('IM')
    expect(segment_of(400)).toBe('IC')
    expect(segment_of(150)).toBe('AR')
    expect(segment_of(20)).toBeNull()
  })
})

describe('the write-up', () => {
  it('keeps the worst of each kind in each segment, not the average', () => {
    const pass = pass_start()
    pass_sample(pass, 400, 0.1, 0.5, ONSPEED)
    pass_sample(pass, 350, -0.5, 3, ONSPEED)
    pass_sample(pass, 300, 0.2, 1, ONSPEED)
    expect(pass.segments.IC).toEqual({
      glideslope: -0.5,
      lineup: 3,
      speed: 0,
      settle: 0,
    })
    expect(remarks(pass)).toBe('(LO) (LUL) IC')
  })

  it('judges lineup as an angle far out and in metres in close', () => {
    const pass = pass_start()
    pass_sample(pass, 1500, 0, 30, ONSPEED) // 30 m at 1,500 m is 1.1°: a little
    pass_sample(pass, 400, 0, 6, ONSPEED) // 6 m in close is a lot
    expect(remarks(pass)).toBe('(LUL) X · _LUL_ IC')
  })

  it('writes three sizes: a little in parentheses, plain, and a lot underlined', () => {
    expect(
      remarks(
        flown({
          X: [0.5, 0, ONSPEED],
          IM: [0.8, 0, ONSPEED],
          IC: [1.2, 0, ONSPEED],
        })
      )
    ).toBe('(H) X · H IM · _H_ IC')
    expect(
      remarks(flown({ IC: [0, -2.5, ONSPEED], AR: [0, 4, ONSPEED] }))
    ).toBe('(LUR) IC · LUL AR')
    expect(remarks(flown({}))).toBe('')
  })

  it('writes slow as SLO and keeps S for a settle, which it watches only in close', () => {
    expect(
      remarks(flown({ IM: [0, 0, ONSPEED + 0.8], IC: [0, 0, ONSPEED - 1.2] }))
    ).toBe('(SLO) IM · F IC')
    expect(
      remarks(
        flown({
          X: [0, 0, ONSPEED, 3],
          IC: [0, 0, ONSPEED, 1.2],
          AR: [0, 0, ONSPEED, 2],
        })
      )
    ).toBe('(S) IC · S AR')
    expect(remarks(flown({ IC: [0, 0, ONSPEED, -3] }))).toBe('') // sinking slower than the slope is no settle
  })

  it('judges the speed about the on-speed angle of the jet that flies the pass', () => {
    const pass = pass_start(), own = airframe('f35c').approach!.alpha
    pass_sample(pass, 400, 0, 0, own, 0, own)
    expect(remarks(pass)).toBe('')
    pass_sample(pass, 300, 0, 0, own + 1.2, 0, own)
    expect(remarks(pass)).toBe('SLO IC')
  })

  it("reads the ramp's glideslope from the hook at the round-down, not the lens geometry", () => {
    // Inside 250 m the hook's angle magnifies centimetres into degrees: what
    // the lens geometry reads there is not written up
    expect(remarks(flown({ AR: [-2.5, 0, ONSPEED] }))).toBe('')
    const pass = flown({})
    pass_ramp(pass, -0.5) // half a metre low over the round-down
    expect(remarks(pass)).toBe('(LO) AR')
    pass_ramp(pass, 1.6)
    expect(remarks(pass)).toBe('_H_ AR')
  })

  // The log explains each abbreviation on hover, so it reads a write-up back
  // into them: every code the LSO writes, at the size he wrote it, and
  // nothing between them but spaces and the segments' separators.
  it('reads back every abbreviation it writes, at the size it was written', () => {
    const shown = (text: string) =>
      terms(text)
        .map((part) =>
          typeof part === 'string'
            ? part
            : part.size === 'little'
              ? '(' + part.code + ')'
              : part.size === 'lot'
                ? '_' + part.code + '_'
                : part.code
        )
        .join('')
    // a little, plain and a lot of each kind: glideslope degrees, lineup far
    // out in degrees and in close in metres, alpha off on-speed, settle m/s,
    // and the hook's height at the round-down in metres
    const sizes = [
      { g: 0.5, deg: 1.3, m: 2.5, a: 0.9, s: 1.3, r: 0.5 },
      { g: 0.8, deg: 2, m: 4, a: 1.3, s: 2, r: 1 },
      { g: 1.2, deg: 3, m: 6, a: 2, s: 3, r: 2 },
    ]
    const seen = new Set<string>()
    for (const sign of [1, -1])
      for (const { g, deg, m, a, s, r } of sizes) {
        const far = (along: number) => sign * Math.tan((deg * Math.PI) / 180) * along
        const alpha = ONSPEED + sign * a
        const pass = flown({
          X: [sign * g, far(1500), alpha],
          IM: [sign * g, far(900), alpha],
          IC: [sign * g, sign * m, alpha, s],
          AR: [0, sign * m, alpha, s],
        })
        pass_ramp(pass, sign * r)
        pass_wire(pass, sign * m)
        for (const text of [remarks(pass), pass_grade(pass, soft, false, 'own').remarks]) {
          expect(shown(text)).toBe(text)
          for (const part of terms(text))
            if (typeof part === 'string') expect(part, text).toMatch(/^(\s+|·)$/)
            else seen.add(part.code + ' ' + part.size)
        }
      }
    for (const code of DEVIATIONS)
      for (const size of ['little', 'plain', 'lot']) expect(seen, `${code} ${size}`).toContain(code + ' ' + size)
    for (const code of [...SEGMENTS, 'OWO']) expect(seen, code).toContain(code + ' plain')
    expect(terms(pass_grade(flown({}), soft, false, 'foul').remarks)).toEqual([{ code: 'WOFD', size: 'plain' }])
    expect(WAVEOFFS).toEqual(['OWO', 'WOFD'])
    expect(terms('(LO) XYZ IC')).toEqual([{ code: 'LO', size: 'little' }, ' ', 'XYZ', ' ', { code: 'IC', size: 'plain' }]) // a word not the LSO's stays as it is
  })
})

describe('the grade', () => {
  it('grades the approach, not the wire', () => {
    const pass = flown({})
    pass_wire(pass, 0.5)
    expect(grade(pass)).toBe('OK') // whatever wire it caught
  })

  it('gives OK for one little deviation before the ramp, FAIR for two or a plain one, NO GRADE for a lot', () => {
    expect(grade(flown({ IC: [0.5, 0, ONSPEED] }))).toBe('OK')
    expect(
      grade(flown({ X: [0.5, 0, ONSPEED], IM: [0, 0, ONSPEED + 0.8] }))
    ).toBe('FAIR')
    expect(grade(flown({ IM: [0.8, 0, ONSPEED] }))).toBe('FAIR')
    expect(grade(flown({ IM: [1.2, 0, ONSPEED] }))).toBe('NO-GRADE')
    expect(grade(flown({ IC: [0, 0, ONSPEED + 1.6] }))).toBe('NO-GRADE')
  })

  it('gives FAIR for a little at the ramp or in the wires, NO GRADE for plain, CUT for a lot', () => {
    expect(grade(flown({ AR: [0, 2.5, ONSPEED] }))).toBe('FAIR')
    expect(grade(flown({ AR: [0, 4, ONSPEED] }))).toBe('NO-GRADE')
    expect(grade(flown({ AR: [0, 0, ONSPEED + 2] }))).toBe('CUT')
    const low = flown({})
    pass_ramp(low, -0.8) // low over the round-down: into the 1 wire
    expect(grade(low)).toBe('NO-GRADE')
    const wide = flown({})
    pass_wire(wide, -6)
    expect(grade(wide)).toBe('CUT')
  })

  it('cuts a settle at the ramp, a hard, banked or short touchdown, and a trap through a wave-off', () => {
    expect(grade(flown({ AR: [0, 0, ONSPEED, 1.2] }))).toBe('FAIR') // a little settle
    expect(grade(flown({ AR: [0, 0, ONSPEED, 2] }))).toBe('CUT')
    expect(
      pass_grade(flown({}), { sink: 7.5, bank: 0, short: -12 }, false, 'trap')
        .grade
    ).toBe('CUT')
    expect(
      pass_grade(flown({}), { sink: 3, bank: 0.15, short: -12 }, false, 'trap')
        .grade
    ).toBe('CUT')
    expect(
      pass_grade(flown({}), { sink: 3, bank: 0, short: 5 }, false, 'trap').grade
    ).toBe('CUT')
    expect(
      pass_grade(flown({}), { sink: 3, bank: 0, short: 4 }, false, 'trap').grade
    ).toBe('OK')
    expect(pass_grade(flown({}), soft, true, 'trap').grade).toBe('CUT')
  })

  it('keeps the perfect pass for a clean one at night', () => {
    expect(grade(flown({}), true)).toBe('PERFECT')
    expect(grade(flown({}))).toBe('OK')
    expect(grade(flown({ X: [0.5, 0, ONSPEED] }), true)).toBe('OK')
  })

  it('writes a bolter and the wave-offs up without grading them', () => {
    expect(
      pass_grade(flown({ IC: [0.5, 0, ONSPEED] }), null, false, 'bolter')
    ).toEqual({ grade: 'BOLTER', remarks: '(H) IC' })
    expect(
      pass_grade(flown({ IC: [-0.8, 0, ONSPEED] }), null, true, 'waveoff')
    ).toEqual({ grade: 'WAVE OFF', remarks: 'LO IC' })
    expect(
      pass_grade(flown({ IC: [0.8, 0, ONSPEED] }), null, false, 'own')
    ).toEqual({ grade: 'WAVE OFF', remarks: 'OWO · H IC' })
    expect(pass_grade(flown({}), null, false, 'own')).toEqual({
      grade: 'WAVE OFF',
      remarks: 'OWO',
    })
  })

  it("writes a foul deck wave-off up as the deck's, nothing in the pass against the pilot", () => {
    expect(
      pass_grade(flown({ IC: [-1.2, 0, ONSPEED] }), null, true, 'foul')
    ).toEqual({ grade: 'WAVE OFF', remarks: 'WOFD' })
  })
})

describe('the points', () => {
  it('scores each grade as the training command does, and does not count a foul deck', () => {
    expect(points('PERFECT', '')).toBe(5)
    expect(points('OK', '(H) X')).toBe(4)
    expect(points('FAIR', '')).toBe(3)
    expect(points('BOLTER', '')).toBe(2.5)
    expect(points('NO-GRADE', '')).toBe(2)
    expect(points('WAVE OFF', 'OWO')).toBe(2)
    expect(points('WAVE OFF', 'LO IC')).toBe(1)
    expect(points('CUT', '')).toBe(0)
    expect(points('WAVE OFF', 'WOFD')).toBeNull()
    expect(points('', '')).toBeNull()
  })

  it('tallies a sortie: the passes that count, the traps, and the points of those that score', () => {
    const t = tally([
      { grade: 'BOLTER', remarks: '(H) IC', wire: 0 },
      { grade: 'WAVE OFF', remarks: 'WOFD', wire: 0 },
      { grade: 'WAVE OFF', remarks: 'LO IC', wire: 0 },
      { grade: 'OK', remarks: '', wire: 2 },
    ])
    expect(t).toEqual({ passes: 3, traps: 1, points: 7.5, scored: 3 })
  })
})

// The waveoff in the cockpit (#123): the lens's waveoff lights are the LSO's, lit
// for every waveoff he calls, flashing in phase with the call; PADDLES says it on
// the radio once as the call begins; the flashing WAVE OFF banner is HUD-view
// furniture only. engine.ts cannot be imported (WebGL at module scope), so its
// lines are read as text.
describe('a landing without a wire', () => {
  const down = (over: Partial<Parameters<typeof pass_down>[0]>, night = false) => {
    const { grade, remarks: text } = pass_down({ rolling: false, left: 0, past: 0, sink: 1.9, bank: 0, ...over }, night)
    return text ? `${grade} ${text}` : grade
  }
  it('is graded by how far off its spot it came down, written up only to the side', () => {
    expect([0, 1.6, 3.2, 5].map((left) => down({ left }))).toEqual(['OK', 'OK (LUL)', 'FAIR LUL', 'NO-GRADE _LUL_'])
    expect([-1, -2, 3.5, 9].map((past) => down({ past }))).toEqual(['OK', 'OK', 'FAIR', 'NO-GRADE'])
    expect(down({ left: -3.2 })).toBe('FAIR LUR')
    expect([down({}, true), down({ left: 1.6 }, true)]).toEqual(['PERFECT', 'OK (LUL)'])
  })
  it('is held along the deck to a rolling landing\'s aim, far less closely than to a spot', () => {
    expect([5, 20, -20, 40, 80].map((past) => down({ rolling: true, past }))).toEqual(['OK', 'OK (H)', 'OK (LO)', 'FAIR H', 'NO-GRADE _H_'])
    expect(down({ rolling: true, left: 3 })).toBe('OK (LUL)')
  })
  it('is marked down for coming down hard, and cut for a crash or a wing down', () => {
    expect([2.7, 3.5, 5, 7.5].map((sink) => down({ sink }))).toEqual(['OK (S)', 'FAIR S', 'NO-GRADE _S_', 'CUT _S_'])
    expect(down({ bank: 0.2 })).toBe('CUT')
  })
  // The engine's half: which landing it was, and what it is held to
  const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const rest = (ship: object, at: { x: number; z: number; came: number; speed?: number }) => {
    const begun = source.indexOf('\nfunction deck_rest(){')
    return new Function('SHIP', 'at', 'pass_down', `
      let marshal={}; const passes=[], notes=[], hand={ SHIP }, cfg={ tod:"day" }, ownship={ settled:false, pos:{ x:at.x, y:20, z:at.z }, touch:{ sink:1.9, bank:0, fa:at.came } };
      const footing_speed=()=>at.speed??0, ship_under=()=>hand, with_ship=(b,f)=>f(b), carrier_fore_aft=(x)=>x, carrier_lateral=(x,z)=>z, mains_fore_aft=()=>at.x-1, notice=(s)=>notes.push(s), grade_text=(s)=>s;
      ${source.slice(begun, source.indexOf('\n// grade_text is', begun))}
      deck_rest(); return passes.length?[ownship.grade, ownship.remarks, passes[0].aboard, notes.length].join(' '):'';`)(ship, at, pass_down) as string
  }
  it('is closed by the engine once the jet stands still on her deck, against the nearest spot or the aim it rolled from', () => {
    const spotted = { spots: [{ centre: [57, -9.5] }, { centre: [13, -9.5] }], landing: { wires: [], touchdown: [-34, -9.5] } }
    expect(rest(spotted, { x: 14, z: -9.5, came: 13, speed: 2 })).toBe('') // it moves with her deck, and still rolls over it
    expect(rest(spotted, { x: 14, z: -9.5, came: 13 })).toBe('OK  true 1')
    expect(rest(spotted, { x: 14, z: -13, came: 13 })).toBe('FAIR LUL true 1') // to port of it
    expect(rest(spotted, { x: 40, z: -9.5, came: 0 })).toBe('FAIR H true 1') // rolled 39 m, down 34 m past the aim
    expect(rest({ landing: { wires: [1, 2] } }, { x: 14, z: 3, came: 13 })).toBe('OK  true 1') // the Ford has no spots marked
    expect(rest({ ...spotted, ungraded: true }, { x: 14, z: -9.5, came: 13 })).toBe('') // a ship whose landings are not graded
  })
  it('writes only what the log can explain, and counts as boarding', () => {
    for (const rolling of [false, true]) for (const left of [-9, 9]) for (const past of [-90, 90])
      expect(terms(pass_down({ rolling, left, past, sink: 5, bank: 0 }).remarks).every((t) => typeof t !== 'string' || !t.trim())).toBe(true)
    expect(tally([{ grade: 'OK', remarks: '', wire: 0, aboard: true }, { grade: 'WAVE OFF', remarks: 'OWO', wire: 0 }])).toMatchObject({ passes: 2, traps: 1 })
  })
})

describe('the waveoff', () => {
  const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lights = /\n\to\.wavePts\.visible = [^\n]*\n/.exec(source)?.[0] ?? ''
  const call = /\n\t\t\tif\(wave\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const banner = /\n\tif\(crash_t<=0 && ownship\.waving[^\n]*\n/.exec(source)?.[0] ?? ''

  it('lights the lens\'s waveoff lights for every waveoff the LSO calls, flashing in phase with it', () => {
    expect(lights).not.toBe('')
    const shown = (waving: boolean, since: number) => new Function('waving', 'since', `const o={ wavePts:{ visible:false } }, low=false;
      const ownship={ waving, wavet:1, groove:true }, sim_time=1+since/1000;
      ${lights} return o.wavePts.visible;`)(waving, since) as boolean
    expect(shown(true, 100)).toBe(true)    // a waveoff on lineup, on glideslope: the lens is not low
    expect(shown(true, 300)).toBe(false)   // the dark half of the flash
    expect(shown(true, 500)).toBe(true)
    expect(shown(false, 100)).toBe(false)
  })

  it('has PADDLES call it on the radio once, as the call begins', () => {
    expect(call).not.toBe('')
    const run = (frames: number) => new Function('frames', `const comms=[], ownship={ waving:false, waved:false }, wave=true, deck_closed=false;
      const sim_time=1, radio=(text)=>comms.push(text), translate=(t)=>t, pass_end=()=>{}, mission_start=()=>'carrier';
      for(let i=0;i<frames;i++){ const calling=ownship.waving; ownship.waving=false;   // as the watch steps it: the call cleared, and judged against the last step's
        ${call}
      }
      return comms;`)(frames) as string[]
    expect(run(1)).toEqual(['Paddles: WAVE OFF'])
    expect(run(5)).toEqual(['Paddles: WAVE OFF'])
  })

  it('ends the pass as a foul deck when the ship has closed it, and as the pilot\'s wave-off when not', () => {
    const ended = (closed: boolean) => new Function('closed', `const ended=[], ownship={ waving:false, waved:false }, wave=true, deck_closed=closed;
      const sim_time=1, radio=()=>{}, translate=(t)=>t, pass_end=(e)=>ended.push(e), mission_start=()=>'case1', calling=false;
      ${call}
      return ended;`)(closed) as string[]
    expect(ended(true)).toEqual(['foul'])
    expect(ended(false)).toEqual(['waveoff'])
  })

  it('flashes the WAVE OFF banner in the HUD view only', () => {
    expect(banner).not.toBe('')
    const drawn = (view: string, told = true) => new Function('view', 'told', `const shown=[], crash_t=0, net_notice_t=0, cfg={ view }, ownship={ waving:true, wavet:1 };
      const sim_time=1.1, translate=(t)=>t, hud_message=(t)=>shown.push(t), messages_shown=()=>told;
      ${banner}
      return shown;`)(view, told) as string[]
    expect(drawn('hud')).toEqual(['WAVE OFF'])
    expect(drawn('cockpit')).toEqual([])
    expect(drawn('hud', false)).toEqual([]) // the HUD view's bare overlay (#260) shows no messages
  })
})

// The engine's side of the book: where the lens puts the hook down, the
// hook's height over the round-down, the pilot's own wave-off and the
// perfect pass on the HUD. engine.ts cannot be imported, so its lines are
// read as text.
describe("the engine's book", () => {
  const source = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  const line = (pattern: RegExp) => pattern.exec(source)?.[0] ?? ''

  it('aims the hook halfway between the wire before the target and the target', () => {
    // a deck whose wires cross a landing line laid straight aft at these places
    const aimed = (at: number[], target: number) =>
      layout({
        ...(ford as unknown as Contract),
        landing: {
          ...(ford as unknown as Contract).landing,
          line: [[-150, 0], [0, 0]],
          target,
          wires: at.map((x, i) => ({ number: i + 1, ends: [[x, 19, 15], [x, 19, -15]] })),
        },
      } as unknown as Contract).landing.touchdown
    expect(aimed([-107, -95, -82], 2)[0]).toBeCloseTo(-101, 6) // the Ford: between the 1 and 2 wires
    expect(aimed([-115.6, -103.9, -92.2, -80.5], 3)[0]).toBeCloseTo(-98.05, 6) // a four-wire deck: between the 2 and 3
    expect(aimed([-107, -95, -82], 1)[0]).toBeCloseTo(-107, 6) // a target with no wire before it is the aim itself
  })

  it("reads the ramp's glideslope once, as the hook crosses the round-down", () => {
    const book = line(
      /\n\t\t\tif\(\(ownship\.hook\?\?0\)>0\.5\)\{ const book=[\s\S]*?ownship\.closing=\{ along:s\.along, t:sim_time \}; \}\n/
    )
    expect(book).not.toBe('')
    const fly = (height: number) =>
      new Function(
        'height',
        `const ramps=[], samples=[], onspeed=()=>8.1, D2R=Math.PI/180, GROOVE={ slope:3.5 }, hook_ride=()=>({ below:4, aft:9 }), carrier_ols={ ramp:57 };
        const pass_start=()=>({}), pass_sample=(...a)=>samples.push(a[5]), pass_ramp=(b,m)=>ramps.push(m);
        const ownship={ hook:1, vely:-4, aoa:8.1, pass:null, closing:null }; let sim_time=0;
        for(let along=120; along>=30; along-=1.2){ sim_time+=1.2/70;
          const hook=along+9, dev=Math.atan2(hook*Math.tan(3.5*D2R)+height, hook)*180/Math.PI-3.5, s={ along, dev, lat:0 };
          ${book} }
        return { ramps, samples };`
      )(height) as { ramps: number[]; samples: number[] }
    const low = fly(-0.6)
    expect(low.ramps).toHaveLength(1)
    expect(low.ramps[0]).toBeCloseTo(-0.6, 6)
    expect(fly(0.3).ramps[0]).toBeCloseTo(0.3, 6)
    // 4 m/s down at 70 m/s closing is the 3.5 degree slope's own rate: no settle
    expect(Math.max(...low.samples.slice(1))).toBeCloseTo(
      4 - 70 * Math.tan((3.5 * Math.PI) / 180),
      6
    )
  })

  it("ends a pass flown past the touchdown, never down and never waved off, as the pilot's own wave-off", () => {
    const reset = line(
      /\n\t\tif\(s\.along>2500 \|\| s\.along<-70\)\{[^\n]*\n[^\n]*\n/
    )
    expect(reset).not.toBe('')
    const ended = (state: Record<string, boolean>, along = -80) =>
      new Function(
        'state',
        'along',
        `const ended=[], pass_end=(e)=>ended.push(e), pass_start=()=>({}), s={ along };
        const ownship={ groove:true, ended:false, grounded:false, ...state };
        ${reset} return { ended, ownship };`
      )(state, along) as { ended: string[]; ownship: Record<string, unknown> }
    expect(ended({}).ended).toEqual(['own'])
    expect(ended({}).ownship.ended).toBe(false) // and the next pass starts fresh
    expect(ended({ ended: true }).ended).toEqual([]) // a bolter or a wave-off already ended it
    expect(ended({ grounded: true }).ended).toEqual([])
    expect(ended({ groove: false }).ended).toEqual([]) // never in the groove: not a pass
    expect(ended({}, 2600).ended).toEqual([]) // a pass starting far out
  })

  it('shows the perfect pass on the HUD as OK underlined', () => {
    const start = source.indexOf('function grade_text(')
    const text = source.slice(start, source.indexOf('\n', start))
    const shown = new Function(
      'grade',
      `const translate=(t)=>t; ${text} return grade_text(grade);`
    )
    expect(shown('PERFECT')).toBe('O\u0332K\u0332')
    expect(shown('FAIR')).toBe('FAIR')
  })

  // A ramp strike is the main wheels coming down on the ramp, aft of its
  // stripe's forward edge, where the Ford's deck rounds down to the stern. A
  // touchdown on the landing area short of the wires is the LSO's to grade:
  // the verdict that once ended the pass 27 m into it, at a line laid for an
  // older ship, destroyed a jet that met the deck 21 m forward of the ramp.
  it("judges a ramp strike where the main wheels met the Ford's ramp, and lets a touchdown short of the wires live", () => {
    const mains = line(/\nfunction mains_fore_aft\(\)\{[\s\S]*?\}\)\); \}\n/)
    const verdict = line(/\nfunction verdict\(out\)\{[\s\S]*?\n\}\n/)
    const left = /left:\{ attach:\[([^\]]+)\]/.exec(source)?.[1]
    const right = /right:\{ attach:\[([^\]]+)\]/.exec(source)?.[1]
    for (const [name, text] of [['mains_fore_aft', mains], ['verdict', verdict], ['the left main', left], ['the right main', right]])
      expect(text, name).toBeTruthy()
    const ship = layout(ford as unknown as Contract)
    const pitch = (5 * Math.PI) / 180 // on speed down the slope
    const [x, y] = (left as string).split(',').map(Number)
    const aft = x * Math.cos(pitch) - y * Math.sin(pitch) // the mains' fore-aft from the centre of gravity
    // lands runs the verdict over a deck touchdown at 860 fpm, wings level,
    // heading up the ship with the mains at fore-aft `at`; it answers the
    // crashes it called and the main wheels' fore-aft the LSO is handed
    const lands = (at: number) =>
      new Function(
        'SHIP',
        'at',
        `const crashes=[], THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(b,Math.max(a,v)) } }, STATE={ touch:1, extension:5 };
        const out=[0, 1, 4.4, 0, 3, 1], c=Math.cos(${pitch}), s=Math.sin(${pitch});
        const AIRCRAFT_MODELS={ fa18c:{ contacts:{ left:{ attach:[${left}] }, right:{ attach:[${right}] } } } }, own_aircraft=()=>"fa18c";
        const ownship={ pos:{ x:at-(${aft}), y:20, z:0 }, fwd:{ x:c, y:s, z:0 }, up:{ x:-s, y:c, z:0 }, right:{ x:0, y:0, z:1 }, speed:64, group:{ position:{ copy:()=>{} } } };
        const carrier_fore_aft=(x,z)=>x, airframe=()=>({}), gentle=()=>false, sim_time=0, datum=()=>({}), touch_record=()=>{}, hand={ SHIP }, ship_under=()=>hand, with_ship=(b,f)=>f(b), abandoned=()=>false, crash_ownship=(why)=>crashes.push(why);
        ${mains}${verdict}
        verdict(out); return { crashes, fa:ownship.touch.fa };`
      )(ship, at) as { crashes: string[]; fa: number }
    expect(ship.landing.ramp).toBeCloseTo(-160.709, 3)
    const flown = lands(-140.3) // the recorded landing: 32 m short of the 1 wire, 21 m forward of the ramp
    expect(flown.crashes).toEqual([])
    expect(flown.fa).toBeCloseTo(-140.3, 6) // the LSO's short is the main wheels', as it says
    expect(lands(ship.landing.ramp + 0.3).crashes).toEqual([]) // just forward of the ramp
    expect(lands(ship.landing.ramp - 0.3).crashes).toEqual(['verdict']) // on it, the centre of gravity still forward of the line
    expect(lands(-165).crashes).toEqual(['verdict']) // the stern met from below, at the deck's edge
  })

  // The Su-57 sits higher at the tail: flared to 15.1 degrees it landed whole, and was destroyed for the F/A-18C's 14.9.
  it('strikes a tail at the angle its own jet meets the runway', () => {
    const verdict = line(/\nfunction verdict\(out\)\{[\s\S]*?\n\}\n/)
    const struck = (kind: string, pitch: number) =>
      new Function(
        'airframe',
        'pitch',
        `const crashes=[], THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(b,Math.max(a,v)) } }, STATE={ touch:1, extension:5 }, TYRES=100;
        const ownship={ borne:0, pos:{}, fwd:{ x:0, y:Math.sin(pitch*Math.PI/180), z:0 }, speed:64, group:{ position:{ copy:()=>{} } } }, own_aircraft=()=>'', sim_time=9;
        const gentle=()=>false, datum=()=>({}), touch_record=()=>{}, abandoned=()=>false, crash_ownship=(why)=>crashes.push(why), tyres_burst=()=>{};
        ${verdict}
        verdict([0, 1, 2, 0, 1, 1]); return crashes.length>0;`
      )(() => airframe(kind), pitch) as boolean
    expect([14.8, 15.1].map((pitch) => struck('fa18c', pitch))).toEqual([false, true])
    expect([15.1, 15.9, 16.1].map((pitch) => struck('su57', pitch))).toEqual([false, false, true])
  })

  // A touchdown is a landing once the wheels have been off the runway for a second. A Typhoon taking off at 230 kt
  // skipped on it at 0.05 m/s, and was destroyed as a jet that had landed too fast for its tyres.
  it('bursts the main tyres of a jet that lands too fast, and lets a skip on the take-off run be', () => {
    const verdict = line(/\nconst TYRES=[^\n]*\n[\s\S]*?\nfunction verdict\(out\)\{[\s\S]*?\n\}\n/)
    const touches = (o: { speed: number; off: number; sink?: number; kind?: number }) =>
      new Function('o', `const THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(b,Math.max(a,v)) } }, STATE={ touch:1, extension:5, gear_harm:6 }, crashes=[]; let words=[0,1,o.sink??0.05,0,o.kind??1,1,0,0,0.6];
        const flight_get=()=>[...words], flight_set=(w)=>{ words=w; }, sim_time=100, ownship={ borne:100-o.off, pos:{}, fwd:{ x:1, y:0.09, z:0 }, speed:o.speed, group:{ position:{ copy:()=>{} } } }, own_aircraft=()=>'fa18c', airframe=()=>({}), gentle=()=>false, datum=()=>({}), touch_record=()=>{}, abandoned=()=>false, crash_ownship=(why)=>crashes.push(why);
        ${verdict}
        verdict(words); return { crashes, harm:words.slice(6) };`)(o) as { crashes: string[]; harm: number[] }
    const whole = [0, 0, 0.6], lost = ['verdict'] // the right leg wounded already
    expect(touches({ speed: 118.5, off: 0.05 })).toEqual({ crashes: [], harm: whole }) // his skip
    expect(touches({ speed: 118.5, off: 5, sink: 2 })).toEqual({ crashes: [], harm: [0, 0.5, 0.6] })
    expect(touches({ speed: 118.5, off: Infinity, sink: 2 }).harm).toEqual([0, 0.5, 0.6]) // a flight begun in the air
    expect(touches({ speed: 100, off: 5, sink: 2 })).toEqual({ crashes: [], harm: whole })
    expect(touches({ speed: 60, off: 0.05, kind: 2 }).crashes).toEqual([]) // on grass
    expect(touches({ speed: 60, off: 5, kind: 2 }).crashes).toEqual(lost)
    expect(touches({ speed: 70, off: 0.05, sink: 16 }).crashes).toEqual(lost) // too hard, however short the hop
    expect(source).toContain('\tprev_wow=ownship.grounded; if(prev_wow) ownship.borne=sim_time;')
    expect(source).toContain('ownship.grounded=false; ownship.borne=-Infinity; ownship.touch=null;')
  })

  // The write-up is the log's, which explains its shorthand: on the screen
  // the trap's notice gives the grade and the wire, and PADDLES says nothing
  // of it over the radio.
  it('keeps the write-up for the log and the recording, off the radio', () => {
    const end = line(/\nfunction pass_end\(ending\)\{[\s\S]*?\n\treturn g\.grade; \}\n/)
    expect(end).not.toBe('')
    const pass = flown({ IC: [-0.8, 4, ONSPEED + 1.3, 0] })
    const ends = (ungraded: boolean) => new Function(
      'pass',
      'pass_grade',
      'ungraded',
      `const radios=[], passes=[], radio=(t)=>radios.push(t), comm=radio, pass_start=()=>pass, pass_wire=()=>{};
      const ownship={ pass, touch:null, waved:false, wire:2, grade:"OK", remarks:"" }, carrier_ols=null, cfg={ tod:"day" }, SHIP={ landing:{ wires:[-107] }, ungraded };
      ${end} const grade=pass_end("bolter"); return { grade, radios, passes, remarks:ownship.remarks, left:ownship.grade, ended:ownship.ended };`
    )(pass, pass_grade, ungraded) as { grade: string; radios: string[]; passes: { remarks: string }[]; remarks: string; left: string; ended: boolean }
    const run = ends(false)
    expect(run.grade).toBe('BOLTER')
    expect(run.remarks).toBe('LO LUL SLO IC')
    expect(run.passes.map((p) => p.remarks)).toEqual(['LO LUL SLO IC'])
    expect(run.radios).toEqual([])
    // on a ship whose landings are not graded the pass is over, and nothing of it is kept, an earlier ship's grade included
    expect(ends(true)).toEqual({ grade: '', radios: [], passes: [], remarks: '', left: '', ended: true })
  })
})

// The LSO's wave-off call is made once for each wave-off, at its onset: the
// engine's watch over a pass (step_world) is cut out of its source and stepped
// against stand-ins, a pass flown hook up inside 1,200 m - a mandatory call
// that holds as long as the hook stays up.
describe("the LSO's wave-off call", () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const start = engine.indexOf('\tif(carrier_ols && !ownship.trapped')
  const close = '} else { ownship.waving=false; ownship.groove=false; }'
  const watch = engine.slice(start, engine.indexOf(close, start) + close.length)
  it('is cut out of the engine whole', () => {
    expect(start).toBeGreaterThan(0)
    expect(watch).toContain('Paddles')
  })
  it('is made once while the wave-off holds, not every step, and again for a new one', () => {
    const calls: string[] = []
    const ownship = { trapped: false, hook: 0, gear: 0, grounded: false, speed: 70, vely: -3, aoa: 8.1, pos: {}, groove: true, waving: false, waved: false, wavet: -1 }
    const world = new Function(
      'ownship',
      'calls',
      `const carrier_ols = { ramp: 0 }, GROOVE = { slope: 3.5 }, D2R = Math.PI / 180, hook_ride = () => ({ below: 4, aft: 9 }), deck_closed = false
       const abandoned = () => false // a pilot in his jet (midair.test.ts has the one who left)
       let sim_time = 0
       const ols_dev = () => ({ along: 900, lat: 0, dist: 900, dev: 0 })
       const onspeed = () => 8.1, pass_start = () => ({}), pass_end = () => {}, pass_sample = () => {}, pass_ramp = () => {}
       const radio = (line) => calls.push(line), translate = (s) => s, mission_start = () => 'case1'
       const ball_time = () => {} // the pilot's ball call (communication-cockpit.test.ts)
       return (dt) => { sim_time += dt; ${watch} }`
    )(ownship, calls) as (dt: number) => void
    for (let k = 0; k < 120; k++) world(1 / 60) // two seconds of a wave-off that holds
    expect(calls).toEqual(['Paddles: WAVE OFF'])
    expect(ownship.wavet).toBeCloseTo(1 / 60, 9) // stamped at the onset: the lights blink from there
    ownship.hook = 1 // hook down: the call ends
    world(1 / 60)
    expect(ownship.waving).toBe(false)
    ownship.hook = 0 // and up again: a new call
    world(1 / 60)
    expect(calls).toHaveLength(2)
  })
})
