// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { opposite } from '../lib/config'

// A physical lever that has lost its control - the keyboard or ATC took the
// throttle, or the stick dropped out for a frame - takes it back softly, where it
// meets the setting. Reported on short final: once the lever had lost control,
// small corrections did nothing and the first large one jumped the throttle.
// engine.ts cannot be imported (WebGL at module scope), so pad_lever() is read as
// text and run against a stand-in stick, as trim-law.test.ts does.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const code = /\nfunction pad_lever\([\s\S]*?\n\treturn [^\n]*\}\n/.exec(source)?.[0] ?? ''

// One lever on axis 0, released: step(travel, current) is one frame at that lever
// travel (0..1) with the control set to `current`, returning what the lever commands.
function released() {
  if (!code) throw new Error('pad_lever() not found in engine.ts')
  const run = new Function(`const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}}; const pad_levers={};
    ${code}
    const pad={axes:[0]};
    return { step:(travel,current)=>{ pad.axes[0]=travel*2-1; return pad_lever(pad,"0","lever",current); },
             release:()=>{ if(pad_levers.lever){ pad_levers.lever.armed=false; pad_levers.lever.rest=undefined; } } };`)
  return run() as { step: (travel: number, current: number) => number | null; release: () => void }
}

describe('a lever that lost its control takes it back softly', () => {
  it('takes effect on a small correction where it already meets the setting', () => {
    const lever = released()
    expect(lever.step(0.4, 0.4)).toBeNull() // first sight after the release: nothing commanded yet
    const took = lever.step(0.407, 0.4) // a 0.7% nudge - far under the old 7.5% sweep
    expect(took).not.toBeNull()
    expect(Math.abs((took ?? 0) - 0.4)).toBeLessThan(0.02) // and no jump
  })

  it('ignores a lever parked away from the setting, however far it is moved short of it', () => {
    const lever = released()
    expect(lever.step(0.2, 0.6)).toBeNull()
    expect(lever.step(0.25, 0.6)).toBeNull()
    expect(lever.step(0.45, 0.6)).toBeNull() // a 25% sweep that still stops short: the old rule armed and snapped here
  })

  it('takes over as it moves through the setting, at the setting', () => {
    const lever = released()
    lever.step(0.5, 0.6)
    let took: number | null = null
    for (let travel = 0.5; travel <= 0.7 && took === null; travel += 0.04) took = lever.step(travel, 0.6) // 4% a frame: steps over the 1% window at 0.58 -> 0.62
    expect(took).not.toBeNull()
    expect(Math.abs((took ?? 0) - 0.6)).toBeLessThan(0.045) // within one frame's movement of the setting
  })

  it('never hands the control to a parked lever that ATC drives the setting past', () => {
    const lever = released()
    lever.step(0.5, 0.45)
    for (let current = 0.45; current <= 0.56; current += 0.005) expect(lever.step(0.5, current)).toBeNull()
  })

  it('does not take over on a phantom-centre jump over the setting', () => {
    const lever = released()
    expect(lever.step(0.5, 0.3)).toBeNull() // a reconnected stick reporting its phantom centre
    expect(lever.step(0.2, 0.3)).toBeNull() // the real position arrives, far past the setting in one frame
  })

  it('passes each lever the setting it would command, in its own travel units', () => {
    expect(source).toContain('pad_lever(pad,bind.axes.throttle,"throttle",1-throttle_travel())')
    expect(source).toContain('pad_lever(pad,bind.axes.speedbrake,"speedbrake",ownship.speedbrakeTarget??0)')
  })
})

// The pit's levers stand where a physical lever would (NATOPS 2.1.1.7.2): the dry
// range to the MIL detent over the first three quarters of their travel and the
// afterburner zones over the last, so MIL and MAX no longer look the same.
describe('the throttle levers', () => {
  const body = /\nfunction throttle_travel\(\)\{[^\n]*\}\n/.exec(source)?.[0] ?? ''
  const travel = (throttle: number, burner: number, dry = false) =>
    new Function('ownship', 'throttle_dry', 'THREE', `${body} return throttle_travel();`)({ throttle, burner }, () => dry, { MathUtils: { clamp: (v: number, a: number, b: number) => Math.min(Math.max(v, a), b) } }) as number

  it('run the whole of their travel to full power with no afterburner', () => {
    expect([0, 0.5, 1].map((throttle) => travel(throttle, 0, true))).toEqual([0, 0.5, 1])
  })

  it('run from IDLE through the MIL detent into MAX', () => {
    expect(body).not.toBe('')
    expect(travel(0, 0)).toBe(0)
    expect(travel(0.5, 0)).toBeCloseTo(0.375)
    expect(travel(1, 0)).toBe(0.75)
    expect(travel(1, 0.5)).toBeCloseTo(0.875)
    expect(travel(1, 1)).toBe(1)
  })

  it('turn each lever through its whole travel, OFF to MAX, from its own gauge', () => {
    expect(source).toMatch(/v\["cockpit\.throttle_left"\]=g\.throttleL; v\["cockpit\.throttle_right"\]=g\.throttleR;/) // the cockpit's levers, flown from their own gauges (pit_new_light)
    const joints = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')).joints as Record<string, { drive: string; keys: number[][] }>
    const off = Number(/\nconst THROTTLE_OFF=(-?[\d.]+);/.exec(source)?.[1])
    for (const side of ['left', 'right']) {
      const keys = joints[`throttle_${side}`].keys
      expect(joints[`throttle_${side}`].drive).toBe(`cockpit.throttle_${side}`)
      expect([keys[0][0], keys[keys.length - 1][0]], side).toEqual([off, 1])   // the gauge's OFF at the aft stop, MAX at the forward
      expect(keys.every((k, i) => i === 0 || k[1] > keys[i - 1][1]), side).toBe(true)   // forward all the way
    }
    expect(source).toContain('throttleL:secured[0]?THROTTLE_OFF:throttle_travel(), throttleR:secured[1]?THROTTLE_OFF:throttle_travel(),')
  })
})

// The afterburner lockout (NATOPS 2.1.1.7.2, #118): with weight on the wheels and
// the launch bar extended or the hook down, the throttles stop at MIL. The keys
// pass it with a second push straight after the first (the finger lifts raised),
// a physical lever only at its forward stop (the 32 lb that forces it).
describe('the afterburner lockout', () => {
  const state = /\nconst lockout=\{[^\n]*\nfunction locked_out\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const keys = /\n\tconst advancing=keys\.has\(key_of\("throttle\.up"\)\);\n[\s\S]*?\n\tif\(up>0\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  type Throttle = { frame(held: boolean, dt: number): number; pull(): void }
  const throttle = (w: { bar?: number; hook?: number; ground?: boolean }) => {
    if (!state || !keys) throw new Error('the lockout not found in engine.ts')
    return new Function('w', `const keys=new Set(), key_of=(a)=>a, ownship={ throttle:1, burner:0, bar:w.bar??0, hook:w.hook??0 }; let sim_time=0, glance=0;
      const on_ground=()=>w.ground??true, throttle_ramp=(key,held,dt)=>held?dt:0, throttle_dry=()=>false; ${state}
      return { frame(held,dt){ if(held) keys.add("throttle.up"); else keys.delete("throttle.up"); sim_time+=dt; glance+=dt; ${keys} return ownship.burner; }, pull(){ ownship.burner=0; } };`)(w) as Throttle
  }
  const hold = (t: Throttle, seconds: number, held = true) => { let b = 0; for (let i = 0; i < seconds * 10; i++) b = t.frame(held, 0.1); return b }

  it('lets the keys through MIL with nothing extended, and in the air whatever is down', () => {
    expect(hold(throttle({}), 1)).toBeGreaterThan(0.5)
    expect(hold(throttle({ hook: 1, ground: false }), 1)).toBeGreaterThan(0.5)
  })

  it('holds the keys at MIL with the launch bar or the hook down until a second push straight after the first', () => {
    for (const w of [{ bar: 1 }, { hook: 1 }]) {
      const t = throttle(w)
      expect(hold(t, 1), JSON.stringify(w)).toBe(0)
      hold(t, 0.3, false)
      expect(hold(t, 1), JSON.stringify(w)).toBeGreaterThan(0.5) // pushed again within half a second: through the detent
      const slow = throttle(w)
      hold(slow, 1); hold(slow, 0.8, false)
      expect(hold(slow, 1), JSON.stringify(w)).toBe(0) // too late: the lifts dropped back
    }
  })

  it('drops the finger lifts back once the levers come back to MIL', () => {
    const t = throttle({ bar: 1 })
    hold(t, 1); hold(t, 0.3, false)
    expect(hold(t, 1)).toBeGreaterThan(0.5)
    t.pull(); hold(t, 1, false)
    expect(hold(t, 1)).toBe(0)
  })

  it('takes a physical lever into the burner range only at its forward stop while the lockout is out', () => {
    expect(source).toMatch(/\n\t\t\t\tthrottle_lever\(lever\);/) // by the same rule as the touch slider's
    expect(source).toMatch(/ownship\.burner=locked_out\(\)&&power<0\.99\?0:THREE\.MathUtils\.clamp\(\(power-0\.75\)\/0\.25,0,1\);/)
    const out = (w: { bar?: number; burner?: number; ground?: boolean }) => new Function('w', `const ownship={ bar:w.bar??0, hook:0, burner:w.burner??0 }, on_ground=()=>w.ground??true; ${state} return locked_out();`)(w) as boolean
    expect(out({ bar: 1 })).toBe(true)
    expect(out({ bar: 1, burner: 0.2 })).toBe(false) // past the detent there is nothing to hold
    expect(out({ bar: 1, ground: false })).toBe(false)
    expect(out({})).toBe(false)
  })
})

// A secured engine's lever goes over its finger lift to OFF, 4° aft of IDLE
// (NATOPS 2.1.1.7.2, #34): the gauge the lever's rig entry turns it by.
describe('the throttle at OFF', () => {
  it('stands a secured engine\'s lever aft of IDLE', () => {
    const off = Number(/\nconst THROTTLE_OFF=(-?[\d.]+);/.exec(source)?.[1])
    expect(off).toBeCloseTo(-0.1)
    expect(off * 40).toBeCloseTo(-4) // degrees of the 40° IDLE-to-MAX clip
  })
})


// The airborne carrier starts and the runway final begin trimmed on their
// approach. A bound lever used to set the power at the start from wherever it
// was parked, so a short lever had to find the setting blind while the jet
// settled or ballooned: the groove starts of one morning began between 12% and
// 41% of MIL against the 34% the trim had set. There the lever now takes the
// throttle only by being moved through the trimmed power, as pad_lever gives a
// control back after ATC or the keys.
describe('an approach start keeps its trimmed power until the lever meets it', () => {
  const lever = /\nfunction pad_lever\([\s\S]*?\n\treturn travel; \}[^\n]*\n/.exec(source)?.[0] ?? ''
  const seed = /\nfunction approach_start\(\)\{[\s\S]*?\nfunction throttle_from_lever\(\)\{[\s\S]*?\n\tthrottle_lever\(power\); \}\n/.exec(source)?.[0] ?? ''
  const set = /\nfunction throttle_lever\([\s\S]*?\n\t[^\n]*\}[^\n]*\n/.exec(source)?.[0] ?? ''
  type Start = { lever_wait: boolean; armed: boolean; throttle: number; step(travel: number): number | null }
  // The spawn at `start` with the lever at `travel` (raw, 1 = idle) and the
  // trim's power `trimmed`, of MIL; step moves the lever and returns the power
  // it commands, of MIL, or null while it does not hold the throttle.
  const spawn = (start: string, travel: number, trimmed = 0.34) => {
    if (!seed || !lever) throw new Error('throttle_from_lever() or pad_lever() not found in engine.ts')
    return new Function('start', 'travel', 'trimmed', `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}}; const pad_levers={};
      const pad={axes:[travel*2-1]}, read_gamepad=()=>pad, pad_bindings=()=>({axes:{throttle:"0"}}), mission_start=()=>start, locked_out=()=>false;
      const ownship={ throttle:trimmed, burner:0 };
      const throttle_dry=()=>false, own_aircraft=()=>"fa18c", rotorcraft=()=>false;
      ${set}
      ${seed}
      ${lever}
      throttle_from_lever();
      return { get lever_wait(){ return lever_wait; }, get armed(){ return !!pad_levers.throttle?.armed; }, get throttle(){ return ownship.throttle; },
        step(t){ pad.axes[0]=t*2-1; const p=pad_lever(pad,"0","throttle",1-Math.min(1,ownship.throttle)*0.75); if(p===null) return null; lever_wait=false; ownship.throttle=Math.min(1,(1-p)/0.75); return ownship.throttle; } };`)(start, travel, trimmed) as Start
  }

  it('keeps the trimmed power on the groove, Case I, II and III and the final, the lever parked at idle', () => {
    for (const start of ['groove', 'case1', 'case2', 'case3', 'final']) {
      const s = spawn(start, 1)
      expect(s.throttle, start).toBe(0.34)
      expect(s.armed, start).toBe(false)
      expect(s.lever_wait, start).toBe(true)
    }
  })

  it('still takes the lever at every other start', () => {
    for (const start of ['air', 'runway', 'apron', 'carrier', 'deck', 'joust']) {
      const s = spawn(start, 1)
      expect(s.throttle, start).toBe(0)
      expect(s.armed, start).toBe(true)
      expect(s.lever_wait, start).toBe(false)
    }
  })

  it('hands the lever the throttle as it moves through the trimmed power, without a jump', () => {
    const s = spawn('groove', 1)
    let took: number | null = null
    for (let travel = 1; travel >= 0.6 && took === null; travel -= 0.02) took = s.step(travel) // advancing from idle, 2% a frame
    expect(took).not.toBeNull()
    expect(Math.abs((took ?? 0) - 0.34)).toBeLessThan(0.03) // within one frame's movement of the trim
    expect(s.lever_wait).toBe(false)
  })

  it('holds the trim against a lever moved short of it', () => {
    const s = spawn('final', 1)
    for (let travel = 1; travel >= 0.8; travel -= 0.02) expect(s.step(travel)).toBeNull() // 20% of travel, still aft of the 25% the trim stands at
    expect(s.throttle).toBe(0.34)
  })

  it('seeds at the spawn before the core trims the power, and clears the wait as the lever takes over', () => {
    const spawned = source.indexOf('\tthrottle_from_lever();   // a connected stick')
    expect(spawned).toBeGreaterThan(0)
    expect(source.indexOf('\tflight_push();', spawned)).toBeGreaterThan(spawned) // flight_push then sets the trim's power over the spawn default
    expect(source).toContain('if(p!==null){ const lever=1-p; lever_wait=false;')
  })
})

// A stick reports an axis it has sent nothing for yet at its exact centre, and a
// lever parked before the stick was seen sends nothing until it moves. Seeded and
// armed on that phantom, a BVR joust held 67% of MIL for 69 s with the lever full
// forward (#348). The spawn power now stands until the lever's first report, which
// sets the power as a reading at the spawn would have.
describe('an untouched lever at the start', () => {
  const lever = /\nfunction pad_lever\([\s\S]*?\n\treturn travel; \}[^\n]*\n/.exec(source)?.[0] ?? ''
  const seed = /\nfunction approach_start\(\)\{[\s\S]*?\nfunction throttle_from_lever\(\)\{[\s\S]*?\n\tthrottle_lever\(power\); \}\n/.exec(source)?.[0] ?? ''
  const set = /\nfunction throttle_lever\([\s\S]*?\n\t[^\n]*\}[^\n]*\n/.exec(source)?.[0] ?? ''
  const frame = /\n\t\t\{ const yielded=test_active\|\|sim_time<test_idle[\s\S]*?\n\t\t\t\tthrottle_lever\(lever\);[^\n]*\n/.exec(source)?.[0] ?? ''
  const keys = /\n\tif\(throttling&&pad_levers\.throttle\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  type Start = { armed: boolean; seed: boolean; throttle: number; burner: number; step(axis: number): void; keyboard(): void }
  // A joust spawned at `spawned` of MIL with the throttle lever's raw axis at
  // `axis` (exactly 0 is the phantom; -1 is full forward, MAX).
  const spawn = (axis: number, spawned = 0.85) => {
    if (!lever || !seed || !frame || !keys) throw new Error('the throttle lever code not found in engine.ts')
    return new Function('axis', 'spawned', `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}}; const pad_levers={};
      const pad={axes:[axis]}, bind={axes:{throttle:"0"}}, read_gamepad=()=>pad, pad_bindings=()=>bind, mission_start=()=>"joust", locked_out=()=>false;
      const test_active=false, sim_time=10, test_idle=0, ownship={ throttle:spawned, burner:0 };
      const throttle_travel=()=>(ownship.burner??0)>0?0.75+0.25*ownship.burner:Math.min(1,ownship.throttle??0)*0.75;
      const throttle_dry=()=>false, own_aircraft=()=>"fa18c", rotorcraft=()=>false;
      ${set}
      ${seed}
      ${lever}
      throttle_from_lever();
      return { get armed(){ return !!pad_levers.throttle?.armed; }, get seed(){ return !!pad_levers.throttle?.seed; },
        get throttle(){ return ownship.throttle; }, get burner(){ return ownship.burner; },
        step(a){ pad.axes[0]=a; ${frame} },
        keyboard(){ const throttling=true; ${keys} ownship.throttle=0.5; } };`)(axis, spawned) as Start
  }

  it('keeps the spawn power while the lever reports its phantom centre', () => {
    const s = spawn(0)
    expect(s.throttle).toBe(0.85) // not the 0.67 the phantom commands
    expect(s.armed).toBe(false)
    expect(s.seed).toBe(true)
    for (let i = 0; i < 60; i++) s.step(0)
    expect(s.throttle).toBe(0.85)
  })

  it('takes the lever\'s first report as its position, full forward to MAX', () => {
    const s = spawn(0)
    s.step(0)
    s.step(-1) // the lever full forward, reported for the first time
    expect(s.throttle).toBe(1)
    expect(s.burner).toBe(1)
    expect(s.armed).toBe(true)
    expect(s.seed).toBe(false)
  })

  it('hands the keyboard the throttle, leaving the lever to earn it back', () => {
    const s = spawn(0)
    s.keyboard()
    s.step(-1) // the lever's first report, after the keys took the throttle
    expect(s.throttle).toBe(0.5)
    expect(s.armed).toBe(false)
  })

  it('cancels the wait when ATC engages, and draws no lever on the gauge while it waits', () => {
    expect(source).toContain('if(pad_levers.throttle){ pad_levers.throttle.armed=false; pad_levers.throttle.rest=undefined; pad_levers.throttle.seed=false; } } else atc_flash=glance;')
    expect(source).toContain('if(lever&&!lever.armed&&!lever.seed&&lever.last!==undefined){')
  })
})

// A helicopter's collective is pulled up for power, where a throttle is pushed
// forward, so the stick's throttle axis is read the other way round in one while
// the setting is on. A lever parked where a jet idles then stands at the top of
// the collective, so there it waits to be moved through the collective's setting.
describe("a helicopter's collective on the stick's throttle", () => {
  const read = (pattern: RegExp) => pattern.exec(source)?.[0] ?? ''
  const lever = read(/\nfunction pad_lever\([\s\S]*?\n\treturn travel; \}[^\n]*\n/)
  const seed = read(/\nfunction approach_start\(\)\{[\s\S]*?\nfunction throttle_from_lever\(\)\{[\s\S]*?\n\tthrottle_lever\(power\); \}\n/)
  const set = read(/\nfunction throttle_lever\([\s\S]*?\n\t[^\n]*\}[^\n]*\n/)
  const frame = read(/\n\t\t\{ const yielded=test_active\|\|sim_time<test_idle[\s\S]*?\n\t\t\t\tthrottle_lever\(lever\);[^\n]*\n/)
  const bindings = read(/\nfunction pad_bindings\([\s\S]*?\n\tpad_resolved=\{[^\n]*\n/)
  type Flight = { armed: boolean; lever_wait: boolean; throttle: number; cfg: { collective?: boolean }; step(axis: number): number }
  // A flight begun with the collective or throttle at `held` and the stick's
  // throttle axis at `axis`, -1 full forward; step moves it and answers with the power.
  const begin = (aircraft: string, axis: number, held: number, collective?: boolean) => {
    if (!lever || !seed || !set || !frame || !bindings) throw new Error('the throttle lever code not found in engine.ts')
    return new Function('aircraft', 'axis', 'held', 'collective', 'opposite', `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}}; const pad_levers={};
      const pad={id:"stick",mapping:"",axes:[axis]}, cfg={collective}, UNSET={}, deviceDefaults=()=>({axes:{throttle:"0"},buttons:{}}), read_gamepad=()=>pad, mission_start=()=>"runway", locked_out=()=>false;
      const own_aircraft=()=>aircraft, rotorcraft=(kind)=>kind==="h125", throttle_dry=()=>true, test_active=false, sim_time=10, test_idle=0, ownship={ throttle:held, burner:0 };
      const throttle_travel=()=>ownship.throttle;
      let pad_resolved=null;
      ${bindings}
      ${set}
      ${seed}
      ${lever}
      throttle_from_lever();
      return { cfg, get armed(){ return !!pad_levers.throttle?.armed; }, get lever_wait(){ return lever_wait; }, get throttle(){ return ownship.throttle; },
        step(a){ pad.axes[0]=a; const bind=pad_bindings(pad); ${frame} return ownship.throttle; } };`)(aircraft, axis, held, collective, opposite) as Flight
  }

  it('raises the collective as the lever is pulled back, and with the setting off as it is pushed forward', () => {
    const flight = begin('h125', -1, 0) // forward: down
    expect([flight.armed, flight.throttle]).toEqual([true, 0])
    expect(flight.step(-0.5)).toBeCloseTo(0.25)
    expect(flight.step(1)).toBeCloseTo(1)
    const off = begin('h125', 1, 0, false)
    expect(off.step(0.5)).toBeCloseTo(0.25)
  })

  it('leaves the throttle of every other aircraft as it is bound', () => {
    expect(begin('fa18c', 1, 0.85).throttle).toBe(0)
    expect(begin('fa18c', -1, 0).throttle).toBe(1)
  })

  it('waits for a lever parked up, until it has been put down', () => {
    const flight = begin('h125', 1, 0) // where a jet idles
    expect([flight.armed, flight.lever_wait, flight.throttle]).toEqual([false, true, 0])
    for (let axis = 1; axis > -0.88; axis -= 0.04) expect(flight.step(axis)).toBe(0)
    expect(flight.lever_wait).toBe(true)
    expect(flight.step(-0.96)).toBeCloseTo(0.02) // an end stop that reads short
    expect([flight.armed, flight.lever_wait]).toEqual([true, false])
    expect(flight.step(-0.8)).toBeCloseTo(0.1)
  })

  it('waits in the air until the lever meets the collective it was trimmed at', () => {
    const flight = begin('h125', -1, 0.5)
    expect([flight.lever_wait, flight.throttle]).toEqual([true, 0.5])
    let axis = -1
    for (; axis < 0.3 && !flight.armed; axis += 0.04) flight.step(axis)
    expect(flight.armed).toBe(true)
    expect(Math.abs(flight.throttle - 0.5)).toBeLessThan(0.03)
  })

  it('does not jump when the setting is changed in flight', () => {
    const flight = begin('h125', -1, 0)
    flight.step(-0.95)
    expect(flight.step(-0.6)).toBeCloseTo(0.2)
    flight.cfg.collective = false
    expect(flight.step(-0.6)).toBeCloseTo(0.2)
    expect(flight.armed).toBe(false)
  })
})

// While the lever has not taken over, the HUD reads THR where ATC would, with an
// arrow the way to move it to meet the power.
describe('the HUD lever cue', () => {
  const body = /\nfunction hud_lever\(x,y\)\{[\s\S]*?hctx\.fill\(\); \}\n/.exec(source)?.[0] ?? ''
  const apex = (gap: number) => {
    if (!body) throw new Error('hud_lever() not found in engine.ts')
    const points: number[][] = []
    const hctx = { measureText: () => ({ width: 20 }), fillText: () => {}, beginPath: () => {}, closePath: () => {}, fill: () => {},
      moveTo: (x: number, y: number) => points.push([x, y]), lineTo: (x: number, y: number) => points.push([x, y]) }
    new Function('hctx', 'pad_levers', `${body} hud_lever(0,100);`)(hctx, { throttle: { gap } })
    return points[2][1] - (points[0][1] + points[1][1]) / 2 // the arrow's point against its base, + down the screen
  }

  it('points up for a lever short of the power and down for one past it', () => {
    expect(apex(0.2)).toBeLessThan(0)
    expect(apex(-0.2)).toBeGreaterThan(0)
  })

  it('shows only while an approach start waits on a lever the stick reports, ATC and NWS first', () => {
    const atc = source.indexOf('hctx.fillText(steering>0?"NWS HI":"NWS",column,cy+7.2*ppdv-17-raised);')
    const cue = source.indexOf('else if(!limited&&lever_wait&&!test_active&&pad_levers.throttle?.rest!==undefined) hud_lever(column,cy+7.2*ppdv-17-raised);')
    expect(atc).toBeGreaterThan(0)
    expect(cue).toBeGreaterThan(atc)
  })
})

// The throttle keys landing (landing_configured): a press steps the levers 1% of the dry range, where a tap at the
// ramp's half range a second was some 5%; held past THROTTLE_HOLD they ramp as ever, so a wave-off still runs them up.
describe('the throttle keys landing', () => {
  const ramp = /\nconst THROTTLE_STEP=[^\n]*\nconst throttle_pressed=[^\n]*\nfunction throttle_ramp\([\s\S]*?\n\treturn [^\n]*\n/.exec(source)?.[0] ?? ''
  const drive = /\n\tconst up=throttle_ramp\([^\n]*\n\tif\(up>0\)\{[^\n]*\n\tif\(down>0\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  type Keys = { frame(key: '' | 'up' | 'down', dt: number): number }
  const levers = (landing: boolean, throttle = 0.3) => {
    if (!ramp || !drive) throw new Error('the throttle keys not found in engine.ts')
    return new Function('landing', 'throttle', `const keys=new Set(), key_of=(a)=>a, lockout={ lifted:false }, locked_out=()=>false, landing_configured=()=>landing, throttle_dry=()=>false, ownship={ throttle, burner:0 }; let glance=0;
      ${ramp}
      return { frame(key,dt){ keys.clear(); if(key) keys.add("throttle."+key); glance+=dt; const advancing=keys.has("throttle.up"); ${drive} return ownship.throttle; } };`)(landing, throttle) as Keys
  }
  // press holds a key for some seconds at 60 frames a second, then lets it go for a frame
  const press = (k: Keys, key: 'up' | 'down', seconds: number) => { for (let i = 0; i < Math.round(seconds * 60); i++) k.frame(key, 1 / 60); return k.frame('', 1 / 60) }

  it('steps the levers 1% of the dry range a press, up and down', () => {
    const k = levers(true)
    expect(press(k, 'up', 0.1)).toBeCloseTo(0.31, 6)
    expect(press(k, 'up', 0.25)).toBeCloseTo(0.32, 6) // a slower press is still one step
    expect(press(k, 'down', 0.05)).toBeCloseTo(0.31, 6)
  })
  it('ramps them once a key is held past THROTTLE_HOLD, for a wave-off', () => {
    expect(press(levers(true), 'up', 1.3)).toBeCloseTo(0.3 + 0.01 + 0.5, 1)
    expect(press(levers(true), 'up', 3)).toBe(1)
  })
  it('ramps them from the first frame as ever when not landing', () => {
    expect(press(levers(false), 'up', 0.1)).toBeCloseTo(0.35, 6)
  })
  it('takes the step from the landing configuration the padlock and the recorder use', () => {
    expect(source).toContain('function landing_configured(){ return !on_ground()&&!ownship.trapped&&handle_down(ownship); }')
    expect(source).toContain('function approach_now(){ if(!landing_configured()) return undefined;')
    expect(source).toContain('function look_landing(){ if(!landing_configured()) return null;')
  })
})
