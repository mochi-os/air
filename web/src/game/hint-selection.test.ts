// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// Which hint set coaches, and how a pilot gets INTO it (#204, #205). Both were
// reported the same way: a flight that earned coaching and got none. engine.ts
// cannot be imported (WebGL at module scope), so it is read as text, as
// hint-headings.test.ts and hud-catalogue.test.ts do.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts,
// so the pre-fix text never has to be swapped into the shared tree.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// The body of one top-level `function name(` up to the next one, so an
// assertion about hints_watch cannot be satisfied by hints_runway.
// Returns '' when the function is absent rather than throwing, so a missing
// function fails the assertions that depend on it one by one instead of
// collapsing the whole file into a collection error — which is what a negative
// control run against the pre-fix source produces.
function body(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) return ''
  const rest = source.slice(start + 1)
  const end = rest.search(/\nfunction \w+\(/)
  return end < 0 ? rest : rest.slice(0, end)
}

const watch = body('hints_watch')

describe('the arrival set follows the jet, not the Start selector (#204)', () => {

  it('does not choose the set from the mission start', () => {
    // The defect: `if(st!=="case1"&&st!=="case2"&&st!=="case3"){ hints_runway(st); return; }`
    // A carrier launch to an island landing took the runway branch on the deck
    // and the carrier branch nowhere, and was coached at neither end.
    expect(watch).not.toMatch(/st!=="case1"/)
  })

  it('measures both surfaces and hands the arrival to the nearer one', () => {
    expect(watch).toMatch(/ownship\.pos\.x-CARRIER\.x/)
    expect(watch).toMatch(/own\.x-ap\.start\.x/) // the field in the chart, from where the jet is there (homeward)
    expect(watch).toMatch(/field<=ship\s*\?|if\(field<=ship\)/)
  })

  it('still has a field to compare against when the map carries no airport', () => {
    expect(watch).toMatch(/:\s*Infinity/)
  })

  it('holds the recovery pattern off until the jet has left the ship it launched from', () => {
    // Without this a cat shot is told to break over the bow it just crossed —
    // the ship analogue of #196, where the arrival set armed during the
    // takeoff climb-out and told a departing pilot to lower the gear. The deck
    // is the LAUNCH set's, and it keeps it through the departure it coaches.
    expect(watch).toMatch(/\(st==="carrier"\|\|st==="deck"\)&&!ship_left\) return hints_launch\(ship\)/)
  })

  it('counts a departure flown clear of the field as having left it', () => {
    // The departure line asks for 350 knots on the runway heading, and flown low
    // and straight out that never climbs above the pattern or turns inside 6 NM.
    // The latch sat after the coaching-area return, so a jet that left that way
    // came back for the initial with its arrival set still held.
    const runway = body('hints_runway')
    const latch = runway.indexOf('field_left=true')
    const exit = runway.indexOf('if(range>6*1852||feet>3000){')
    expect(runway).toMatch(/\|\|range>6\*1852\|\|feet>3000\) field_left=true;/)
    expect(latch, 'the latch is set before the coaching-area return').toBeGreaterThan(0)
    expect(latch).toBeLessThan(exit)
  })

  it('re-arms that latch with the rest of the hint state on a restart', () => {
    expect(source).toMatch(/field_left=ship_left=false/)
    // A respawn onto the cat with the last shot's stroke still recorded would
    // raise the hand-off-stick line in the holdback.
    expect(source).toMatch(/field_left=ship_left=false; stroked=false; rising=null;/)
  })
})

describe('a mission that briefed no recovery still gets one (#204)', () => {
  const carrier = body('hints_carrier')

  it('exists as a set of its own', () => {
    expect(carrier).not.toBe('')
  })

  it('resolves a case for every start, defaulting to the visual pattern', () => {
    expect(carrier).toMatch(/const kase=\(st==="case2"\|\|st==="case3"\|\|st==="groove"\)\?st:"case1"/) // the groove start begins past the pattern (#133)
  })

  it('reads the resolved case in every branch, never the raw start', () => {
    // A deck launch, a runway departure and a free flight are all st values
    // that match no case, so a branch left on `st` is a branch that never runs
    // for them — which is how the deck-start bolter (#190) kept a line that
    // nothing could retire.
    for (const k of ['case1', 'case2', 'case3']) {
      expect(carrier, `${k} branch still keyed on st`).not.toMatch(
        new RegExp(`if\\(st==="${k}"`),
      )
      expect(carrier).toMatch(new RegExp(`kase==="${k}"`))
    }
  })
})

describe('the Case I pattern does not coach a departure', () => {
  const carrier = body('hints_carrier')

  it('opens the side, break and on-speed lines only at pattern height', () => {
    // Once the launch set hands a departing jet over, a climb-out on the ship's
    // course is nearer the ship than the island, and these three had no height
    // of their own: the climb-out was told to hold 800' and break.
    expect(carrier).toMatch(/const low=feet<1150;/)
    expect(carrier).toMatch(/if\(low&&along>-1400&&along<\d+&&fdot>0\.3&&!hinted\[HINT\.brk\]\) hint\(HINT\.side\)/)
    expect(carrier).toMatch(/if\(low&&fdot>0\.3&&along>SHIP\.length\/2\+1852&&lateral<1852\) hint\(HINT\.brk\)/)
    expect(carrier).toMatch(/if\(low&&down\) hint\(HINT\.donut\)/)
  })

  it('calls the break a mile past the bow, and still coaches the roll-out of a break flown short of it', () => {
    expect(carrier).toMatch(/along>SHIP\.length\/2\+1852/) // the bow stands half her length ahead of her middle, where along is measured from
    expect(carrier).toMatch(/if\(\(hinted\[HINT\.brk\]\|\|hinted\[HINT\.side\]\)&&fdot<-0\.7\) hint\(HINT\.roll,/)
  })

  it('calls the boards in and the power on as the break nears 250 knots, before the roll-out', () => {
    expect(carrier).toMatch(/if\(\(hinted\[HINT\.brk\]\|\|hinted\[HINT\.side\]\)&&kt<265&&fdot<0\.9&&!hinted\[HINT\.roll\]\) hint\(HINT\.steady\);/)
    expect(source).toMatch(/steady:"Boards in, throttle for 250 knots",/)
    expect(source).toMatch(/const CIRCUIT=\[HINT\.brk,HINT\.steady,/) // re-armed with the circuit by a bolter or a wave-off
    expect(source).toMatch(/HINT\.brk,HINT\.steady,HINT\.dirty/) // waits on the glass for the roll-out, as the break does
  })

  it('stops coaching the side once the jet is past the bow', () => {
    // A low departure ahead of the ship flies its course too.
    expect(carrier).toMatch(/along>-1400&&along<\d+&&fdot>0\.3/)
  })
})

describe('the break stands on the glass until the roll-out', () => {
  const runway = body('hints_runway')
  const carrier = body('hints_carrier')

  it('holds the roll-out and the dirty-up calls until the nose has come round', () => {
    // Keyed on the break alone, the field's roll-out call replaced the break
    // in the frame it fired, and a break flown below 285 knots lost its line
    // to the dirty-up call the same way, on both surfaces.
    expect(runway).toMatch(/if\(\(hinted\[HINT\.brk\]&&fdot<-0\.7\)\|\|circuit\) hint\(HINT\.downwind,/)
    // The roll-out line, carrying the downwind heading, is read for its five
    // seconds first: below 285 knots the dirty-up call took the slot in the
    // next frame, and the heading was never seen.
    expect(runway).toMatch(/if\(hinted\[HINT\.downwind\]&&kt<285&&!down&&\(hint_key!==HINT\.downwind\|\|glance-hint_since>=HINT_DWELL\)\) hint\(HINT\.dirty\);/)
    expect(carrier).toMatch(/if\(hinted\[HINT\.roll\]&&kt<285&&!down&&\(hint_key!==HINT\.roll\|\|glance-hint_since>=HINT_DWELL\)\) hint\(HINT\.form\);/)
  })

  it('retires only the lines a surface raised itself', () => {
    // The break and the 90 are one key in both patterns, and each surface's
    // 6 NM retirement took the other surface's break and 90 down every frame.
    expect(source).toMatch(/hint_rows=rows; hint_key=key; hint_since=glance; hint_set=hinting;/)
    expect(runway).toMatch(/^unction hints_runway\(st\)\{ hinting="runway";/)
    expect(carrier).toMatch(/^unction hints_carrier\(st\)\{ hinting="carrier";/)
    expect(body('hints_launch')).toMatch(/^unction hints_launch\(ship\)\{ hinting="launch";/)
    expect(watch).toMatch(/if\(ship>6\*1852&&hint_set!=="runway"\) hint_retire\(\.\.\.CIRCUIT,HINT\.side,\.\.\.LAUNCH\);/)
    expect(watch).toMatch(/if\(field>6\*1852&&hint_set==="runway"\) hint_retire\(\.\.\.RUNWAY\);/)
  })
})

describe('a go-around does not coach its own upwind as an overhead entry', () => {
  const runway = body('hints_runway')

  it('holds the initial off from the go-around until the crosswind turn', () => {
    // The go-around re-arms the pattern, and its upwind met the initial's
    // geometry passing 500 ft: a closed pattern was told to fly an initial and
    // then a break, which stood on the slot until the roll-out.
    expect(runway).toMatch(/runway_recoach\(\); upwind=true; return; \}/)
    expect(runway).toMatch(/if\(fdot<0\.5\) upwind=false;/)
    expect(runway).toMatch(/&&!hinted\[HINT\.brk\]&&!upwind\) hint\(HINT\.initial,/)
    expect(source).toMatch(/rising=null; upwind=false;/)
  })
})

describe('the Case III letdown is coached where the marshal procedure flies it', () => {
  const carrier = body('hints_carrier')

  it('reaches every Case III rung from outside the pattern', () => {
    // The commence is called at 20 NM, the platform at 5,000 ft and the
    // dirty-up at 10 NM. A range return ahead of the case3 branch - the 6 NM
    // guard the visual pattern needs - left every one of them unreachable.
    const branch = carrier.indexOf('kase==="case3"')
    expect(branch, 'no case3 branch').toBeGreaterThan(0)
    expect(carrier.slice(0, branch)).not.toMatch(/if\(range>[^)]*\)\s*return/)
  })

  it('still holds the visual pattern inside 6 NM', () => {
    expect(carrier).toMatch(/kase==="case1"&&range<=6\*1852/)
  })

  it('lets the commence line be read before the floor line takes the slot', () => {
    // At 4000 FPM the 5,800 ft floor is 3 s below the fix, and a jet already
    // under it at the fix raised both lines in one frame: Commencing was never
    // seen. The floor waits while Commencing is what the slot shows.
    expect(carrier).toMatch(/if\(marshal\.commenced&&feet<5800&&hint_key!==HINT\.push\)\s*hint\(HINT\.floor\)/)
  })

  it('coaches the bolter and wave-off pattern of the case that was briefed', () => {
    // P-816's Case III bolter/wave-off pattern climbs to 1,200 ft; the visual
    // pattern's is 600 ft. Both sites choose by the mission start, and both
    // Case III lines re-arm with the circuit for the next pass.
    expect(source).toMatch(/if\(mission_start\(\)==="case3"\) hint\(HINT\.abort,\{heading:ship_groove\(\)\}\); else hint\(HINT\.wave,\{heading:ship_groove\(\)\}\)/)
    expect(source).toMatch(/if\(mission_start\(\)==="case3"\) hint\(HINT\.miss,\{heading:ship_downwind\(\)\}\); else hint\(HINT\.bolt,\{heading:ship_downwind\(\)\}\)/)
    expect(source).toMatch(/const CIRCUIT=\[[^\]]*HINT\.abort[^\]]*HINT\.miss[^\]]*\]/)
    expect(source).toMatch(/abort:"Wave-off: [^"]*1200'/)
    expect(source).toMatch(/miss:"Bolter: [^"]*1200'[^"]*downwind/)
  })
})

describe('the catapult launch is coached, and owns the centre banner it replaced', () => {
  const launch = body('hints_launch')

  it('exists', () => {
    expect(launch).not.toBe('')
  })

  it('hands the deck start over on HALF flap, as the clean-up line assumes', () => {
    // NATOPS 8.2.5 charts launch trim for HALF flaps, the core latches HALF on
    // deck (flight/fcs.go halfleg), and the clean-up says "flaps auto" - a
    // switch left in AUTO on the cat read wrong on the legend and made that
    // line an instruction to do nothing.
    expect(source).toMatch(/flap_select=\(st==="case2"\|\|st==="groove"\|\|st==="final"\)\?2:wheels\?1:0;/)
    expect(source).toMatch(/\nfunction on_wheels\(st\)\{ return st==="carrier"\|\|st==="deck"\|\|st==="runway"\|\|st==="apron"; \}/) // HALF at every start on the wheels (#133)
  })

  it('walks the sequence: tension, salute, the shot, the clean-up, the departure', () => {
    for (const key of ['tension', 'salute', 'flyaway', 'positive', 'clearing', 'climb']) {
      expect(launch, `${key} never raised`).toMatch(new RegExp(`hint\\(HINT\\.${key}`))
    }
  })

  it('lets the run-up and shot lines follow the throttle both ways', () => {
    // The jet is handed over at military, so the shot line is spent at the
    // hookup, and a pilot who came off power and ran back up was left reading
    // the run-up instruction. Each line has to re-arm the other.
    expect(launch).toMatch(/ls===1\)\{\s*delete hinted\[HINT\.salute\]/)
    expect(launch).toMatch(/ls===2\)\{\s*delete hinted\[HINT\.tension\]/)
  })

  it('takes the deck lines down when the crew unhooks the jet without a shot', () => {
    // A tension abort or a taxi off the shuttle ends the hookup, and nothing
    // else retires "Hooked up" while the jet sits on the deck. The stroke ends
    // the hookup too and must not count: the flyaway line waits on the salute.
    expect(launch).toMatch(/hooked&&ls===0&&!ownship\.launching\)\{\s*hint_retire\(HINT\.tension,HINT\.salute\)/)
    // Forgotten as well as retired, so a jet that hooks up again is coached again.
    expect(launch).toMatch(/delete hinted\[HINT\.tension\];\s*delete hinted\[HINT\.salute\]/)
    // Latched from the core only: the spot-based reading before it runs, then
    // the core's free jet until weight-on-wheels, looked like an unhook at spawn.
    expect(launch).toMatch(/hooked=flight_active&&ls>0;/)
  })

  it('reads the run-up power off the same weight board the kneeboard does', () => {
    // NATOPS 8.2.7: MAX at and above 45,000 lb, pilot's choice below. A hint
    // that named one power for every weight would contradict the CAT line on
    // the kneeboard three inches away.
    expect(launch).toMatch(/gross_weight\(\)>=45000/)
  })

  it('takes the hand off the stick for the stroke and puts it back on a positive rate', () => {
    // NATOPS 8.2.8: throttles held, the stick left alone while the jet rotates
    // itself, the gear up once a positive rate of climb is established. The
    // old lines put the hand back on the stick first and the gear call last.
    expect(source).toMatch(/salute:"Hand off stick; press \{key\} to salute and launch"/)
    expect(source).toMatch(/flyaway:"Off the cat: hand off stick,/)
    expect(source).toMatch(/positive:"Positive rate: take stick, gear up, flaps auto"/)
  })

  it('keys the shot lines on the stroke and the climb rate, not a height above the deck', () => {
    // A military-power shot settles below the deck off the bow, and the old
    // deck + 50 ft and + 200 ft gates held the lines six and nine seconds late.
    expect(launch).not.toMatch(/CARRIER\.deckY/)
    expect(launch).toMatch(/if\(ownship\.launching\) stroked=true;/)
    expect(launch).toMatch(/if\(!ownship\.launching\) hint\(HINT\.flyaway\);/)
    expect(launch).toMatch(/\(ownship\.vely\?\?0\)>0\.508/)
    expect(launch).toMatch(/sim_time-rising>=1&&\(hint_key!==HINT\.flyaway\|\|glance-hint_since>=2\)\) hint\(HINT\.positive\)/)
  })

  it('shows the departure once clean, after the gear call has been read', () => {
    expect(launch).toMatch(/const clean=!handle_down\(ownship\)&&flap_select===0;/)
    expect(launch).toMatch(/hinted\[HINT\.positive\]&&clean&&\(hint_key!==HINT\.positive\|\|glance-hint_since>=3\)\) hint\(HINT\.clearing,\{side:cat_idx<2\?translate\("right"\):translate\("left"\)/)
  })

  it('ends the departure at 7 miles, or when the pilot leaves it', () => {
    // Each minimum read is the slot's age at the moment of the test: a single
    // age taken at the top of the set was the previous line's, and it took the
    // climb call down in the frame that raised it.
    expect(launch).not.toMatch(/const age=/)
    // P-816 Case I: 500' and 300 knots paralleling the ship's course to 7 DME.
    expect(launch).toMatch(/if\(ship>7\*1852\) hint\(HINT\.climb\);/)
    expect(launch).toMatch(/else if\(feet>3000\|\|course<0\)\{ hint_retire\(HINT\.clearing\); ship_left=true; \}/)
    expect(launch).toMatch(/if\(hinted\[HINT\.climb\]&&hint_key!==HINT\.climb\) ship_left=true;/)
    expect(launch).toMatch(/if\(!hinted\[HINT\.clearing\]&&\(ship>7\*1852\|\|feet>3000\)\)\{ hint_retire\(\.\.\.LAUNCH\); ship_left=true; \}/)
    expect(watch).not.toMatch(/ship_left=true/)
  })

  it('reads every line for five seconds unless it waits on the pilot', () => {
    // One standard display time, applied where every set is dispatched, so a
    // line with nothing to wait for cannot stand on the glass for minutes.
    expect(source).toMatch(/const HINT_DWELL=5;/)
    expect(watch).toMatch(/if\(hint_key!=null&&!WAITING\.has\(hint_key\)&&glance-hint_since>=HINT_DWELL\) hint_rows=hint_key=null;/)
    // The lines whose end the sets track from the pilot doing what they say.
    const waiting = source.match(/const WAITING=new Set\(\[([^\]]*)\]\)/)?.[1] ?? ''
    expect(waiting.split(',').map((key) => key.replace('HINT.', '')).sort()).toEqual(
      ['align', 'bar', 'battery', 'brk', 'cleanup', 'crank', 'depart', 'dirty', 'flyaway', 'form', 'left', 'lineup', 'positive', 'rollout', 'rotate', 'salute', 'steady', 'stop', 'tension'], // the cold start's steps wait on the pilot too (#133)
    )
  })

  it('coaches the rotation NATOPS monitors, not the launch trim setting', () => {
    // NATOPS 8.3.6: "monitor rotation of the aircraft to 12° nose up". The 16°
    // on the trim board (fa18c.go Control.Flyaway) is the stabilator setting,
    // which the FCS turns into a reference AOA of about 10°; the jet is never
    // held at 16° of pitch.
    expect(source).toMatch(/flyaway:"Off the cat: hand off stick, let jet rotate 12\\u00b0 nose up"/)
  })

  it('leaves the centre banner to a pilot who turned coaching off', () => {
    // The prompts moved to the coaching slot, but they are also the only thing
    // naming the key that fires the shot, so hints=off must still get them.
    expect(source).toMatch(/net_notice_t<=0&&cfg\.hints===false/)
  })

  it('retires its deck lines on leaving the ship', () => {
    // Nothing downstream replaces the clean-up line if the pilot never flies it (#189).
    expect(source).toMatch(/const LAUNCH=\[/)
    expect(watch).toMatch(/\.\.\.LAUNCH/)
  })
})

describe('the straight-in can reach the runway set (#205)', () => {
  const runway = body('hints_runway')

  it('has an entry that is on the axis, inbound, before the threshold and descending', () => {
    const straight = runway.match(/const straight=(.+)/)?.[1] ?? ''
    expect(straight, 'no straight-in entry').not.toBe('')
    expect(straight).toMatch(/fdot>0\.[5-9]/) // inbound on the runway heading
    expect(straight).toMatch(/along<-\d/) //     short of the threshold
    expect(straight).toMatch(/lateral</) //      on the centreline
    expect(straight).toMatch(/feet</) //         descending, not overflying
  })

  it('joins at the configuration rung rather than re-flying a pattern', () => {
    // The break, the downwind and the 90 do not exist on a straight-in, so the
    // entry has to hand straight to gear/flaps and on-speed.
    expect(runway).toMatch(/straight&&!hinted\[HINT\.initial\]&&!hinted\[HINT\.downwind\]/)
    expect(runway).toMatch(/hint\(HINT\.dirty\)/)
    expect(runway).toMatch(/hint\(HINT\.donut\)/)
  })

  it('reaches the final call without having flown the 90', () => {
    const groove = runway.match(/const groove=(.+)/)?.[1] ?? ''
    expect(groove, 'papi still gated on the 90 alone').not.toBe('')
    expect(groove).toMatch(/straight/)
  })

  it('reaches the touchdown call from an arrival that never got a final', () => {
    expect(runway).toMatch(/hinted\[HINT\.papi\]\|\|hinted\[HINT\.donut\]/)
  })
})

// The Case I/II visual pattern's radio script (#50), run as text against a
// stand-in jet. gearTarget is 0 with the handle DOWN: the pilot's DIRTY UP
// waits for the handle down below 250 knots, and the tower's reminder is for
// a jet still clean there.
describe('the visual pattern script', () => {
  const watch = body('pattern_watch')
  const handle = body('handle_down')
  const NM = 1852
  interface Step { kt: number; handle: 'up' | 'down'; nm: number; feet?: number }
  // Runs the steps in order through one pattern and returns the calls each made.
  const fly = (steps: Step[], start = { broke: false, told: false, dirty: false, downwind: false, ball: false }) =>
    new Function('steps', 'start', `const CARRIER={ x:0, z:0 }, cfg={ callsign:"701" }, running=true, translate=(t)=>t, said=[], radio=(t)=>said.push(t), call_the_ball=()=>said.push("BALL");
      const ownship={ pos:{ x:0, y:0, z:0 }, cas:0, gearTarget:1 }; let pattern={ ...start };
      f${handle} f${watch}
      return steps.map((s)=>{ said.length=0; ownship.cas=s.kt/1.9438; ownship.gearTarget=s.handle==="down"?0:1; ownship.pos.x=s.nm*${NM}; ownship.pos.y=(s.feet??600)/3.28084; pattern_watch(); return [...said]; });`)(steps, start) as string[][]
  const broke = { broke: true, told: false, dirty: false, downwind: false, ball: false }

  it('breaks inside 1.2 miles and not before', () => {
    expect(fly([{ kt: 350, handle: 'up', nm: 2 }, { kt: 350, handle: 'up', nm: 1 }])).toEqual([[], ['TOWER: BREAK WHEN READY']])
  })

  it('calls DIRTY UP with the handle down below 250 knots, and only then', () => {
    expect(fly([{ kt: 300, handle: 'down', nm: 1 }], broke)).toEqual([[]]) // still fast: no call either way
    expect(fly([{ kt: 240, handle: 'down', nm: 1 }], broke)).toEqual([['701: DIRTY UP']])
  })

  it('reminds a jet still clean below 250 knots once, and hears its DIRTY UP when the handle goes down', () => {
    expect(fly([{ kt: 240, handle: 'up', nm: 1 }, { kt: 230, handle: 'up', nm: 1 }, { kt: 220, handle: 'down', nm: 1 }], broke))
      .toEqual([['TOWER: BELOW 250 — GEAR AND FLAPS'], [], ['701: DIRTY UP']])
  })

  it('goes on to the downwind and the ball once dirty, with the handle lowered before slowing', () => {
    expect(fly([{ kt: 300, handle: 'down', nm: 1 }, { kt: 240, handle: 'down', nm: 1 }, { kt: 140, handle: 'down', nm: 0.9, feet: 600 }, { kt: 140, handle: 'down', nm: 0.5, feet: 400 }], broke))
      .toEqual([[], ['701: DIRTY UP'], ['TOWER: DOWNWIND 600 FEET'], ['BALL']])
  })

  it('holds the downwind and the ball back from a jet that never dirtied up', () => {
    expect(fly([{ kt: 240, handle: 'up', nm: 0.9, feet: 600 }, { kt: 200, handle: 'up', nm: 0.5, feet: 400 }], broke))
      .toEqual([['TOWER: BELOW 250 — GEAR AND FLAPS'], []])
  })

  it('reads the handle through the one predicate', () => {
    expect(handle).toMatch(/^unction handle_down\(st\)\{ return \(st\.gearTarget\?\?1\)<0\.5; \}/)
    expect(source.match(/gearTarget(?:\?\?[01]\))?\s*(?:<|>|>=)\s*0\.5/g)).toEqual(['gearTarget??1)<0.5']) // handle_down's own, and no other
  })
})

// A function's body as new Function can run it: the casts are the only
// TypeScript these bodies carry.
const script = (name: string) => body(name).replace(/\s+as\s+any\b/g, '')

describe('coaching is free flight\'s, and every departure start is coached', () => {
  // Raises each key through hint() in the given mission start, and returns the
  // keys that reached the slot and the one-shots spent.
  const raise = (start: string, keys: string[]) =>
    new Function('start', 'keys', `const cfg={ hints:true }, HINT={ stick:"stick", brk:"brk", bolt:"bolt" }, translate=(k)=>k, mission_start=()=>start, DEV_MODE=false, glance=0, hinting="runway";
      let hinted={}, hint_rows=null, hint_key=null, hint_since=0, hint_set=null; const slot=[];
      f${script('hint')}
      for(const key of keys){ hint(key); if(hint_key===key) slot.push(key); }
      return { slot, spent:Object.keys(hinted) };`)(start, keys) as { slot: string[]; spent: string[] }

  it('coaches in free flight', () => {
    expect(raise('air', ['brk', 'bolt', 'stick']).slot).toEqual(['brk', 'bolt', 'stick'])
  })

  it('shows a joust, and so every match, only the stick line, and spends none of the others', () => {
    // The pattern lines read a low turn over the field as a circuit, and a line
    // spent in the fight would be missing from a real approach afterwards.
    expect(raise('joust', ['brk', 'bolt', 'stick'])).toEqual({ slot: ['stick'], spent: ['stick'] })
  })

  // Runs hints_watch once from the given start, with the jet just off the ship's
  // bow and the field 20 km away, and returns the sets it handed the frame to.
  const handed = (start: string) =>
    new Function('start', `const cfg={ hints:true }, running=true, presenting=false, HINT={ stick:"stick", bar:"bar", side:"side" }, WAITING=new Set(), HINT_DWELL=5, glance=0,
      CARRIER={ x:0, z:0 }, airports=[{ start:{ x:20000, z:0 } }], _watch_home={}, homeward_into=(p)=>p, ownship={ pos:{ x:200, y:20, z:0 }, squish:0, launching:false },
      cold_start=false, bar_switch="extend", CIRCUIT=[], LAUNCH=[], RUNWAY=[], mission_start=()=>start, on_cat_spot=()=>-1;
      let hinted={}, hint_key=null, hint_rows=null, hint_since=0, hint_set=null, ship_left=false; const sets=[];
      const hint=()=>{}, hint_retire=()=>{}, hints_start=()=>false, read_gamepad=()=>null, pad_bindings=()=>[], unreachable=()=>"",
        hints_launch=()=>sets.push("launch"), hints_runway=()=>sets.push("runway"), hints_carrier=()=>sets.push("carrier");
      f${script('hints_watch')}
      hints_watch(); return sets;`)(start) as string[]

  it('hands a jet launched from the deck park to the launch set, as it does a catapult start', () => {
    // Handed to the recovery set instead, the jet just off the catapult is
    // inside 950 m of the ship and below the pattern, and is told to break.
    expect(handed('carrier')).toEqual(['launch'])
    expect(handed('deck')).toEqual(['launch'])
    expect(handed('air')).toEqual(['carrier'])
  })

  interface Frame { ground: boolean; kt: number; along: number; feet: number }
  // Flies hints_runway through the frames from the given start, along the
  // runway in use, and returns the lines each frame raised.
  const field = (start: string, frames: Frame[]) =>
    new Function('start', 'frames', `const HINT={ lineup:"lineup", rotate:"rotate", cleanup:"cleanup", depart:"depart", initial:"initial", brk:"brk", downwind:"downwind", dirty:"dirty", donut:"donut", numbers:"numbers", ninety:"ninety", papi:"papi", rollout:"rollout", around:"around" };
      const airports=[{ start:{ x:0, z:0 }, dir:{ x:1, z:0 }, sy:0 }], _runway_home={}, homeward_into=(p)=>p;
      const ownship={ pos:{ x:0, y:0, z:0 }, fwd:{ x:1, y:0, z:0 }, cas:0, speed:0 };
      let hinted={}, hinting=null, field_left=false, upwind=false, grounded=true; const said=[];
      const hint=(key)=>{ if(hinted[key]) return; hinted[key]=1; said.push(key); }, hint_retire=()=>{}, handle_down=()=>false, on_ground=()=>grounded, over_runway=()=>true,
        runway_heading=()=>"060", runway_reciprocal=()=>"240", runway_recoach=()=>{};
      f${script('hints_runway')}
      return frames.map((f)=>{ said.length=0; grounded=f.ground; ownship.cas=ownship.speed=f.kt/1.9438; ownship.pos.x=f.along; ownship.pos.y=f.feet/3.28084; hints_runway(start); return [...said]; });`)(start, frames) as string[][]
  // Stopped on the runway, the roll, the lift-off, and the climb-out through the
  // pattern's height band inside its 2,200 m box.
  const takeoff: Frame[] = [
    { ground: true, kt: 0, along: 200, feet: 0 },
    { ground: true, kt: 120, along: 800, feet: 0 },
    { ground: false, kt: 200, along: 1200, feet: 100 },
    { ground: false, kt: 290, along: 1600, feet: 700 },
    { ground: false, kt: 300, along: 2000, feet: 900 },
  ]

  it('coaches a jet taxied out from the apron through its takeoff, as it does one lined up on the runway', () => {
    const coached = [['lineup'], ['rotate'], ['cleanup'], ['depart'], []]
    expect(field('runway', takeoff)).toEqual(coached)
    expect(field('apron', takeoff)).toEqual(coached)
  })

  it('holds the arrival set off the climb-out, whose height and line meet the initial\'s window', () => {
    // A jet over the same ground that did not take off here is an arrival.
    expect(field('air', takeoff.slice(2)).flat()).toContain('initial')
    expect(field('apron', takeoff).flat()).not.toContain('initial')
  })
})

// hints_carrier flown: the jet stood where the line belongs and the lines it
// raised read back. The ship heads east (090), her centre at the origin, the
// angled deck's landing line running 9° to port of her hull: final course 081.
describe('the Case I final turn and the deck, flown', () => {
  const D2R = Math.PI / 180
  function rig() {
    const env: Record<string, any> = {
      hinting: '', hinted: {}, raised: [] as string[], hint_key: null, hint_since: 0, glance: 0, sim_time: 0, HINT_DWELL: 5,
      HINT: Object.fromEntries(['touch', 'stop', 'side', 'brk', 'steady', 'roll', 'form', 'donut', 'wing', 'abeam', 'arc', 'ninety', 'forty', 'needle', 'slope', 'push', 'floor', 'level', 'gate', 'check'].map((k) => [k, k])),
      CARRIER: { x: 0, z: 0 }, SHIP: { length: 332.6, landing: { line: [[-150, 18], [100, -22]] } },
      carrier_world: (lx: number, lz: number) => ({ x: lx, z: lz }),   // her bow at +x (east), starboard at +z (south)
      ownship: { pos: { x: 0, y: 0, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, cas: 72, touch: null, trapped: false, speed: 0 },
      grounded: false, gear: true, marshal: null,
      ship_downwind: () => 270, ship_groove: () => 81,
    }
    env.on_ground = () => env.grounded
    env.handle_down = () => env.gear
    env.hint = (key: string) => { if (env.hinted[key]) return; env.hinted[key] = 1; env.hint_key = key; env.hint_since = env.glance; env.raised.push(key) }
    env.hint_retire = (...keys: string[]) => { if (keys.includes(env.hint_key)) env.hint_key = null }
    const carrier = new Function('env', `with(env){ ${body('hints_carrier').replace(/^unction/, 'function')}; return hints_carrier; }`)(env)
    // Port of her centre `lateral` m, `along` m ahead of it, on compass
    // heading `heading`, at `feet`.
    const fly = (along: number, lateral: number, heading: number, feet: number) => {
      env.ownship.pos = { x: along, y: feet / 3.28084, z: -lateral }
      env.ownship.fwd = { x: Math.sin(heading * D2R), y: 0, z: -Math.cos(heading * D2R) }
      carrier('case1')
      return env.raised.at(-1)
    }
    return { env, fly }
  }

  it('starts the turn abeam her stern, not her middle', () => {
    const { env, fly } = rig()
    fly(0, 2200, 270, 600)
    expect(env.hinted.abeam).toBeUndefined() // abeam her middle: the old line's place
    fly(-120, 2200, 270, 600)
    expect(env.hinted.abeam).toBeUndefined() // still short of the stern, 166 m aft of her middle
    expect(fly(-200, 2200, 270, 600)).toBe('abeam')
  })

  it('calls the 135 and the 90 against the final approach course, not her hull', () => {
    const { env, fly } = rig()
    fly(-200, 2200, 270, 600)
    fly(-400, 2100, 230, 560)
    expect(env.hinted.arc).toBeUndefined() // 149° off the final course
    expect(fly(-500, 2000, 212, 540)).toBe('arc') // 131° off it
    // 200° is 110° off her hull, where the hull's 90 window had already
    // opened, but 119° off the final course: no 90 yet.
    fly(-700, 1700, 200, 500)
    expect(env.hinted.ninety).toBeUndefined()
    expect(fly(-900, 1300, 171, 450)).toBe('ninety') // 90° off the final course
  })

  it('calls MIL on the deck at the touchdown, and idle and the deck drill once the wire has held three seconds', () => {
    const { env } = rig()
    const carrier = () => {
      env.raised.length = 0
      new Function('env', `with(env){ ${body('hints_carrier').replace(/^unction/, 'function')}; return hints_carrier; }`)(env)('case1')
      return env.raised.at(-1)
    }
    env.grounded = true
    env.ownship.touch = { deck: true, t: 10 }
    env.sim_time = 10.2
    expect(carrier()).toBe('touch')
    env.ownship.trapped = true
    env.sim_time = 12.5
    expect(carrier()).toBeUndefined() // MIL held through the three seconds
    env.sim_time = 13.1
    expect(carrier()).toBe('stop')
    env.ownship.speed = 1 // rolled back on the wire, hook still down
    carrier()
    expect(env.hint_key).toBe('stop')
    env.ownship.trapped = false
    env.ownship.speed = 5 // hook up and taxiing clear
    carrier()
    expect(env.hint_key).toBeNull()
  })

  it('leaves a bolter airborne to its own line: no MIL call off the deck, no idle without the wire', () => {
    const { env, fly } = rig()
    env.ownship.touch = { deck: true, t: 10 }
    env.sim_time = 10.5
    fly(300, 0, 81, 100) // off the angled deck again inside the three seconds
    expect(env.hinted.touch).toBeUndefined()
    env.sim_time = 14
    fly(900, -100, 81, 300)
    expect(env.hinted.stop).toBeUndefined()
  })

  it('keeps the after-trap line until the jet taxis, and re-arms the turn and the deck lines with the circuit', () => {
    expect(source).toMatch(/HINT\.form,HINT\.stop\]\)/) // WAITING
    expect(source).toMatch(/const CIRCUIT=\[[^\]]*HINT\.abeam,HINT\.arc,HINT\.ninety,[^\]]*\]/)
    expect(source).toMatch(/const CIRCUIT=\[[^\]]*HINT\.touch,HINT\.stop[^\]]*\]/)
  })
})

describe('the recovery starts as the pre-flight leaves them', () => {
  it('sets the radar altitude index to 370 ft for a carrier recovery', () => {
    expect(source).toMatch(/law_index=st==="carrier"\?40:recovery_start\(\)\?370:200;/)
    expect(source).toMatch(/function recovery_start\(\)\{ const st=mission_start\(\); return st==="case1"\|\|st==="case2"\|\|st==="case3"\|\|st==="groove"; \}/)
  })

  it('opens the Case I and groove starts on the HSI\'s 10 NM scale', () => {
    expect(source).toMatch(/if\(st==="case1"\|\|st==="groove"\) hsi_state\.scale=10;/)
    expect(source).toMatch(/const HSI_SCALES=\[5,10,20,40,80,160\];/)
  })

  it('starts Case I 300 m to starboard of her wake, parallel to it', () => {
    const at = source.indexOf('else if(st==="case1"){')
    const block = source.slice(at, source.indexOf('else if(st==="case2"){', at))
    expect(block).toMatch(/const right=300;/)
    expect(block).toMatch(/ownship\.pos\.set\(O\.x-hx\*dist-hz\*right, 245, O\.z-hz\*dist\+hx\*right\);/) // starboard of a hull heading (hx,hz) is (-hz,hx)
    expect(block).toMatch(/ownship\.fwd\.set\(hx,0,hz\)/)
  })
})
