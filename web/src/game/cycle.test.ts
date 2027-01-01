// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import fa18c_points from '../assets/fa18c.json'
import { aircraft, engine, fa18c, faired, flight, nozzle, ship, spin, stroke, type Ship } from './cycle'

const DEGREE = Math.PI / 180
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// after reads a mover after stepping it some seconds in one step, and in
// frames of a sixtieth of a second, which must agree
function after(mover: { step: (s: number) => void; readonly value: number }, seconds: number): number {
  mover.step(seconds)
  return mover.value
}

// framed steps a fresh mover in frames of a sixtieth of a second for some
// seconds, returning what it read after each
function framed(mover: { step: (s: number) => void; readonly value: number }, seconds: number): number[] {
  const out: number[] = []
  for (let i = 0; i < Math.round(seconds * 60); i++) {
    mover.step(1 / 60)
    out.push(mover.value)
  }
  return out
}

// drives lists the drives a points file's joints and morphs read
function drives(joints: Record<string, { drive?: string; morphs?: Record<string, { drive: string }> }>): Set<string> {
  const out = new Set<string>()
  for (const j of Object.values(joints)) {
    if (j.drive) out.add(j.drive)
    for (const m of Object.values(j.morphs ?? {})) out.add(m.drive)
  }
  return out
}

describe('stroke', () => {
  it('runs from rest to the high end at its pace, back to the low end and on', () => {
    expect(after(stroke(-1, 2, 0.5), 3.9)).toBeCloseTo(1.95, 9)
    expect(after(stroke(-1, 2, 0.5), 4)).toBeCloseTo(2, 9)
    expect(after(stroke(-1, 2, 0.5), 5)).toBeCloseTo(1.5, 9)
    expect(after(stroke(-1, 2, 0.5), 10)).toBeCloseTo(-1, 9)
    expect(after(stroke(-1, 2, 0.5), 12)).toBeCloseTo(0, 9)
    expect(Math.min(...framed(stroke(-1, 2, 0.5), 30))).toBeCloseTo(-1, 1)
    expect(Math.max(...framed(stroke(-1, 2, 0.5), 30))).toBeCloseTo(2, 1)
  })
  it('reads the same stepped in frames as in one step', () => {
    const read = framed(stroke(-1, 2, 0.7), 7)
    expect(read[read.length - 1]).toBeCloseTo(after(stroke(-1, 2, 0.7), 7), 9)
  })
  it('turns back within one step that passes an end', () => {
    const m = stroke(0, 1, 1)
    m.step(1.25)
    expect(m.value).toBeCloseTo(0.75, 9)
    m.step(1)
    expect(m.value).toBeCloseTo(0.25, 9)
  })
  it('starts from the end nearest rest when rest is outside its travel', () => {
    expect(stroke(2, 3, 1).value).toBe(2)
    expect(stroke(-3, -2, 1).value).toBe(-2)
  })
  it('moves at a pace that depends on where it stands and which way it goes, changing it at its stops', () => {
    const pace = (v: number, rising: boolean) => (rising ? 1 : v > 0.5 ? 0.25 : 1)
    const m = stroke(0, 1, pace, [0.5])
    m.step(1)
    expect(m.value).toBe(1)
    m.step(1)
    expect(m.value).toBeCloseTo(0.75, 9)
    expect(after(stroke(0, 1, pace, [0.5]), 3.25)).toBeCloseTo(0.25, 9)
    expect(after(stroke(0, 1, pace, [0.5]), 3.5)).toBeCloseTo(0, 9)
  })
})

describe('a flight', () => {
  // the F/A-18C's timeline (tools/fa18c facts layout.motion sequence, doors and extension)
  const LINE = {
    up: { nose: [0, 0.5525], main: [0.2125, 0.85], doors: [0.85, 1] },
    down: { doors: [0, 0.04], nose: [0.04, 0.83], main: [0.04, 1] },
  }
  const GROUND = ['oleo.nose', 'oleo.left', 'oleo.right', 'steering', 'bar', 'wheel.nose', 'wheel.left', 'wheel.right'] as const
  // frames of a fresh flight over some seconds: each drive's value after each
  const frames = (seconds: number) => {
    const movers = flight(LINE)
    const out: Record<string, number>[] = []
    for (let i = 0; i < Math.round(seconds * 60); i++) {
      for (const m of Object.values(movers)) m.step(1 / 60)
      out.push(Object.fromEntries(Object.entries(movers).map(([drive, m]) => [drive, m.value])))
    }
    return out
  }
  const run = frames(30)
  // the first frame's time from `from` at which a test holds, s
  const when = (test: (f: Record<string, number>) => boolean, from = 0) => (run.findIndex((f, i) => i >= from * 60 && test(f)) + 1) / 60
  it('moves nothing that needs weight on the wheels, the whole cycle', () => {
    for (let i = 0; i < run.length; i++) for (const drive of GROUND) expect(run[i][drive], `${drive} at frame ${i}`).toBe(0)
  })
  it('lowers the gear as the footage shows: the doors open first, then both legs together, the nose down first, all in 5 s', () => {
    expect(when((f) => f['gear.doors'] === 1)).toBeCloseTo(0.2, 1)
    const legs = when((f) => f['gear.nose'] > 0)
    expect(when((f) => f['gear.main'] > 0)).toBeCloseTo(legs, 9)
    for (const f of run.slice(0, Math.round(legs * 60) - 1)) expect(f['gear.nose'] + f['gear.main']).toBe(0)
    expect(when((f) => f['gear.nose'] === 1)).toBeCloseTo(0.83 * 5, 1)
    expect(when((f) => f['gear.main'] === 1)).toBeCloseTo(5, 1)
  })
  it('raises it as the photos show: the nose leg first, the mains after, the doors last, in 5 s from the handle', () => {
    // down 5 s and held 1 s: the handle goes up at 6 s
    expect(when((f) => f['gear.nose'] < 1, 5.5)).toBeCloseTo(6 + 1 / 60, 2)
    expect(when((f) => f['gear.main'] < 1, 5.5)).toBeCloseTo(6 + 0.2125 * 5, 1)
    expect(when((f) => f['gear.doors'] < 1, 5.5)).toBeGreaterThan(when((f) => f['gear.main'] === 0, 5.5) - 1e-9)
    expect(when((f) => f['gear.doors'] === 0, 5.5)).toBeCloseTo(11, 1)
  })
  it('turns from down straight to up, and from stowed straight to down: no touchdown between', () => {
    const down = when((f) => f['gear.main'] === 1)
    const up = when((f) => f['gear.nose'] < 1, down)
    expect(up - down).toBeCloseTo(1, 1)
    const stowed = when((f) => f['gear.doors'] === 0, up)
    expect(when((f) => f['gear.doors'] > 0, stowed) - stowed).toBeCloseTo(1, 1)
    for (let i = Math.round(down * 60); i < Math.round(up * 60) - 1; i++) for (const m of ['doors', 'nose', 'main']) expect(run[i][`gear.${m}`]).toBe(1)
  })
  it('reads the same stepped in one go as in frames', () => {
    const movers = flight(LINE)
    for (const m of Object.values(movers)) m.step(8.3)
    for (const m of ['doors', 'nose', 'main']) expect(movers[`gear.${m}`].value, m).toBeCloseTo(run[Math.round(8.3 * 60) - 1][`gear.${m}`], 2)
  })
})

describe('engine', () => {
  it('opens the nozzles at idle, closes them by military power and opens them with the reheat', () => {
    expect(nozzle(0.06, 0)).toBe(0)
    expect(nozzle(0.7, 0)).toBe(1)
    expect(nozzle(1, 1)).toBe(0)
    const m = engine(6)
    framed(m, 6)
    expect(m.value).toBe(0)
    const full = framed(m, 6)
    expect(Math.max(...full)).toBeGreaterThan(0.9)
    expect(full[full.length - 1]).toBeLessThan(0.02)
  })
  it('poses the nozzles as the engine does', () => {
    expect(source).toContain('const open=Math.max(clamp((0.7-spool)/0.55,0,1),clamp(stage,0,1));')
    expect(source).toContain('case "nozzle": return 1-open;')
  })
})

// The model viewer offers the Motion button for the F/A-18C (user,
// 2026-11-13), and for a bomb whose tail opens (the BSU-86's): nothing drives
// the missiles' or the Ford's parts there
describe('the viewer', () => {
  it('offers motion for fa18c.glb, a bomb whose tail opens, a ship and an aircraft with a motion of its own', () => {
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    expect(viewer).toContain("file: 'fa18c.glb',")
    expect(viewer).toContain('{(chosen === MOTION.file || opening(chosen) || vessel(chosen) || flying(chosen)) && loaded && (')
    expect(viewer).toContain("if (!current || !loaded || !moving || chosen !== MOTION.file) return")
  })
})

// The F/A-18C's drives that move nothing of their own: the loadout shows and
// hides the stores (the viewer's Stores button), and the BRU-32s' braces close
// on the store it hangs, so the cycle leaves them alone.
const STILL = new Set(['stores', 'braces.2', 'braces.3', 'braces.5', 'braces.7', 'braces.8'])

describe('the F/A-18C', () => {
  const joints = (fa18c_points as unknown as { joints: Record<string, { drive?: string; keys?: number[][] }> }).joints
  it('moves every drive its joints read but the loadout', () => {
    const motion = fa18c()
    for (const drive of drives(joints)) {
      if (STILL.has(drive)) expect(motion.value(drive, '')).toBeUndefined()
      else expect(motion.value(drive, ''), drive).toBeTypeOf('number')
    }
  })
  it("keeps each mechanism within its joints' travel and takes it from end to end", () => {
    for (const drive of ['gear.doors', 'gear.nose', 'gear.main', 'speedbrake', 'canopy', 'probe', 'fold', 'hook', 'scoop', 'cabin', 'nozzle', 'load']) {
      const keys = Object.values(joints).find((j) => j.drive === drive)!.keys!
      const low = keys[0][0]
      const high = keys[keys.length - 1][0]
      const read: number[] = []
      const motion = fa18c()
      for (let i = 0; i < 60 * 30; i++) {
        motion.step(1 / 60)
        read.push(motion.value(drive, '')!)
      }
      expect(Math.min(...read), drive).toBeCloseTo(low, 1)
      expect(Math.max(...read), drive).toBeCloseTo(high, 1)
    }
  })
  // read is a drive of a fresh motion after some seconds
  const read = (drive: string, seconds: number) => {
    const motion = fa18c()
    motion.step(seconds)
    return motion.value(drive, '')!
  }
  it('runs the gear and the mechanisms at their stroke times', () => {
    const { seconds, canopy } = (fa18c_points as unknown as { motion: { seconds: Record<string, number>; canopy: { unlatch: number; fall: number; lock: number } } }).motion
    const { gear } = (fa18c_points as unknown as { motion: { gear: Record<'down', Record<'doors' | 'nose' | 'main', number[]>> } }).motion
    for (const m of ['doors', 'nose', 'main'] as const) expect(read(`gear.${m}`, gear.down[m][1] * 5 + 0.05), m).toBeCloseTo(1, 9)
    expect(read('speedbrake', 2.5)).toBeCloseTo(1, 9)
    for (const drive of ['probe', 'hook', 'scoop', 'cabin']) {
      expect(read(drive, seconds[drive] / 2), drive).toBeCloseTo(0.5, 9)
      expect(read(drive, seconds[drive]), drive).toBeCloseTo(1, 9)
    }
    // the fold after the ailerons' stroking and fairing (faired)
    const motion = fa18c()
    let start = 0
    while (motion.value('fold', '') === 0) {
      motion.step(1 / 600)
      start += 1 / 600
    }
    expect(read('fold', start + seconds.fold / 2)).toBeCloseTo(0.5, 2)
    expect(read('fold', start + seconds.fold)).toBeCloseTo(1, 2)
    expect(read('canopy', seconds.canopy)).toBeCloseTo(1, 9)
    expect(read('canopy', seconds.canopy + canopy.fall)).toBeCloseTo(canopy.unlatch, 9)
    expect(read('canopy', seconds.canopy + canopy.fall + canopy.lock)).toBeCloseTo(0, 9)
  })
  it("moves the gear at the pace the engine draws the gear of a jet the core doesn't fly", () => {
    expect(source).toContain('const GEAR_RATE=0.2;')
    expect(source).toContain('const line=(x.motion||MOTION).gear;')
    expect(source).toContain('gear_advance(line,st.mechanisms,lowering,dt,1/GEAR_RATE)')
    expect(read('gear.main', 0.2 + 4.8 / 2)).toBeCloseTo(0.5, 2)
  })
  it('times the canopy as the engine does', () => {
    expect(source).toContain('rate=(st.canopyTarget??0)>=st.canopy||!c?1/taken("canopy"):st.canopy>c.unlatch?(1-c.unlatch)/c.fall:c.unlatch/c.lock;')
  })
  it('moves the flight controls through their throws at their rate limits', () => {
    const rate = 40 * DEGREE
    expect(read('stabilator.left', 0.183 / rate)).toBeCloseTo(0.183, 9)
    expect(read('stabilator.right', (2 * 0.183 + 0.42) / rate)).toBeCloseTo(-0.42, 9)
    expect(read('aileron.left', 0.45)).toBeCloseTo(45 * DEGREE, 9)
    expect(read('aileron.right', 1.15)).toBeCloseTo(-25 * DEGREE, 9)
    expect(read('trailing.left', 2.5)).toBeCloseTo(45 * DEGREE, 9)
    expect(read('trailing.right', (45 + 45 + 8) / 18)).toBeCloseTo(-8 * DEGREE, 9)
    expect(read('slat', (25 * DEGREE) / 0.6)).toBeCloseTo(25 * DEGREE, 9)
    expect(read('rudder', 0.4)).toBeCloseTo(30 * DEGREE, 9)
    expect(read('rudder', 1.2)).toBeCloseTo(-30 * DEGREE, 9)
  })
  it("slews the nosewheel's steering as the engine does", () => {
    expect(source).toContain('st.steer=(st.steer??0)+THREE.MathUtils.clamp(target-(st.steer??0),-0.4*dt,0.4*dt);')
  })
  it('swings the hook through its travel each way at the game\'s rate, once it is down', () => {
    const { swing, seconds } = (fa18c_points as unknown as { motion: { swing: number; seconds: { swing: number; hook: number } } }).motion
    expect(read('swing', seconds.hook + seconds.swing)).toBeCloseTo(swing * DEGREE, 9)
    expect(read('swing', seconds.hook + 3 * seconds.swing)).toBeCloseTo(-swing * DEGREE, 9)
    // the rate is the points file's, whatever it holds
    const slower = structuredClone(fa18c_points) as unknown as { motion: { seconds: { swing: number; hook: number } } }
    slower.motion.seconds.swing = 2
    const motion = fa18c(slower as unknown as Parameters<typeof fa18c>[0])
    motion.step(seconds.hook + 2)
    expect(motion.value('swing', '')).toBeCloseTo(swing * DEGREE, 9)
  })
  it('swings the hook only while it is down: stowed or moving, a swing takes its point through the nozzles', () => {
    const { seconds } = (fa18c_points as unknown as { motion: { seconds: { swing: number; hook: number } } }).motion
    const motion = fa18c()
    let swung = 0
    for (let i = 0; i < Math.round((2 * seconds.hook + 4 * seconds.swing) * 2 * 60); i++) {
      motion.step(1 / 60)
      const hook = motion.value('hook', '')!
      const swing = motion.value('swing', '')!
      if (hook < 1) expect(swing, `swing at hook ${hook}`).toBe(0)
      else swung = Math.max(swung, Math.abs(swing))
    }
    expect(swung).toBeGreaterThan(0)
  })
  it('folds the wings only with the ailerons faired at neutral, as the flight core holds them once the handle is unlocked (NATOPS 2.11)', () => {
    const motion = fa18c()
    let low = 0
    let high = 0
    let folded = 0
    let spread = 0
    for (let i = 0; i < 60 * 60; i++) {
      motion.step(1 / 60)
      const fold = motion.value('fold', '')!
      const left = motion.value('aileron.left', '')!
      const right = motion.value('aileron.right', '')!
      if (fold > 0) {
        expect(left, `aileron.left at fold ${fold}`).toBe(0)
        expect(right, `aileron.right at fold ${fold}`).toBe(0)
      }
      low = Math.min(low, left)
      high = Math.max(high, left)
      folded = Math.max(folded, fold)
      if (folded === 1 && fold === 0) spread++
    }
    // the ailerons still go through their throws, and the wings fold and spread again
    expect(low).toBeCloseTo(-25 * DEGREE, 9)
    expect(high).toBeCloseTo(45 * DEGREE, 9)
    expect(folded).toBe(1)
    expect(spread).toBeGreaterThan(0)
  })
})

describe('faired', () => {
  const throw_ = { low: -25 * DEGREE, high: 45 * DEGREE, rate: 100 * DEGREE }
  // the ailerons stroke 0 -> 45 (0.45 s) -> -25 (1.15) -> 45 (1.85) -> -25
  // (2.55) and rise again, so at 3 s they stand at 20 deg and fair in 0.2 s
  const at = (seconds: number) => {
    const wings = faired(8, throw_, 3, 1)
    wings.fold.step(seconds)
    return [wings.fold.value, wings.aileron.value]
  }
  it('strokes the ailerons with the wings spread, then fairs them at their rate before the fold', () => {
    expect(at(0.45)).toEqual([0, expect.closeTo(45 * DEGREE, 9)])
    expect(at(3)[1]).toBeCloseTo(20 * DEGREE, 9)
    expect(at(3.1)).toEqual([0, expect.closeTo(10 * DEGREE, 9)])
    expect(at(3.2)).toEqual([0, 0])
  })
  it('folds and spreads in its own seconds, holds folded, and lets the ailerons go once spread', () => {
    expect(at(3.2 + 4)).toEqual([expect.closeTo(0.5, 9), 0])
    expect(at(3.2 + 8)).toEqual([1, 0])
    expect(at(3.2 + 8 + 1 + 4)).toEqual([expect.closeTo(0.5, 9), 0])
    expect(at(3.2 + 8 + 1 + 8)).toEqual([0, 0])
    expect(at(3.2 + 8 + 1 + 8 + 0.45)).toEqual([0, expect.closeTo(45 * DEGREE, 9)])
  })
  it('reads the same stepped in one go as in frames', () => {
    const one = faired(8, throw_, 3, 1)
    const frames = faired(8, throw_, 3, 1)
    one.fold.step(25)
    for (let i = 0; i < 25 * 60; i++) frames.fold.step(1 / 60)
    expect(frames.fold.value).toBeCloseTo(one.fold.value, 6)
    expect(frames.aileron.value).toBeCloseTo(one.aileron.value, 6)
  })
})

describe('an aircraft', () => {
  const points = {
    joints: {
      leg: { motion: 'rotate' as const, drive: 'gear.main', keys: [[0, 0], [1, 1.6]] },
      door: { motion: 'rotate' as const, drive: 'canopy', keys: [[0, 0], [1, 0.7]] },
      flap: { motion: 'rotate' as const, drive: 'trailing.left', keys: [[-3.142, -3.142], [3.142, 3.142]] },
      wheel: { motion: 'rotate' as const, drive: 'wheel.left', keys: [[-3.142, -3.142], [3.142, 3.142]] },
      pylon: { motion: 'show' as const, drive: 'stores', keys: [[0, 0], [1, 1]] },
      wing: { motion: 'morph' as const, morphs: { bent: { drive: 'load', keys: [[-3, -1], [9, 1]] } } },
    },
    motion: {
      gear: { up: { nose: [0, 0.7], main: [0, 0.8], doors: [0.8, 1] }, down: { doors: [0, 0.2], nose: [0.2, 0.9], main: [0.2, 1] } },
      seconds: { canopy: 8, gear: 6 },
    },
  }
  it("moves each drive at its file's time, or through its keys, and holds the loadout and what moves only on the ground", () => {
    const motion = aircraft(points)
    motion.step(6)
    expect(motion.value('gear.main', '')).toBeCloseTo(1, 6)
    expect(motion.value('canopy', '')).toBeCloseTo(6 / 8, 9)
    expect(motion.value('wheel.left', '')).toBe(0)
    expect(motion.value('stores', '')).toBeUndefined()
    let [least, most, bent] = [Infinity, -Infinity, -Infinity]
    for (let i = 0; i < 600; i++) {
      motion.step(1 / 60)
      least = Math.min(least, motion.value('trailing.left', '')!)
      most = Math.max(most, motion.value('trailing.left', '')!)
      bent = Math.max(bent, motion.value('load', '')!)
    }
    expect(least).toBeCloseTo(-20 * DEGREE, 1)
    expect(most).toBeCloseTo(20 * DEGREE, 1)
    expect(bent).toBeCloseTo(9, 0)
  })
  it("takes the aircraft's own movers before any of these", () => {
    const motion = aircraft(points, { 'trailing.left': stroke(0, 1, 1), 'gear.main': stroke(0, 1, 0.1), 'wheel.left': spin(1) })
    motion.step(0.5)
    expect(motion.value('trailing.left', '')).toBeCloseTo(0.5, 9)
    expect(motion.value('gear.main', '')).toBeCloseTo(0.05, 9)
    expect(motion.value('wheel.left', '')).toBeCloseTo(0.5, 9)
  })
})

describe('a ship', () => {
  const turn = { motion: 'rotate' as const, axis: [0, 1, 0] }
  const points: Ship = {
    joints: {
      gun_train: { ...turn, drive: 'degrees from rest, positive to port', keys: [[-170, -2.967], [170, 2.967]] },
      gun_elevation: { ...turn, drive: 'degrees from rest, positive up', keys: [[-29, -0.506], [51, 0.89]] },
      tubes_train: { ...turn, drive: 'degrees from rest, positive to port', keys: [[-100, -1.745], [100, 1.745]] },
      radar_turn: { ...turn, drive: 'turns made, without end', keys: [[0, 0], [1, -6.283]] },
      door: { motion: 'scale', axis: [0, 1, 0], drive: 'opened, 0 to 1', keys: [[0, 1], [1, 0.06]] },
      strut: { ...turn, drive: 'follows door', keys: [[0.06, 2], [1, 0]] },
    },
    // facing aft at rest, where a wall 40 degrees high stands from 150 round to -150, and clear everywhere else
    mounts: [
      {
        name: 'gun',
        weapon: 'gun_127',
        train: 'gun_train',
        elevation: 'gun_elevation',
        heading: 180,
        laid: 14,
        clear: Array.from({ length: 73 }, (_, i) => i * 5 - 180).map((b) => [b, Math.abs(b) < 150 ? -15 : 40]),
      },
    ],
    radars: [{ turn: 'radar_turn', rate: -30 }],
  }
  const read = (motion: ReturnType<typeof ship>, name: string) => motion.value('', name)!

  it('moves every joint through its whole travel', () => {
    const motion = ship(points)
    const seen = Object.fromEntries(Object.keys(points.joints).map((name) => [name, [Infinity, -Infinity]]))
    for (let i = 0; i < 60 * 60; i++) {
      motion.step(1 / 60)
      for (const [name, ends] of Object.entries(seen)) {
        ends[0] = Math.min(ends[0], read(motion, name))
        ends[1] = Math.max(ends[1], read(motion, name))
      }
    }
    for (const [name, [low, high]] of Object.entries(seen)) {
      const keys = points.joints[name].keys!
      const ends = name === 'strut' ? [0.06, 1] : [keys[0][0], keys[1][0]]
      const slack = (ends[1] - ends[0]) / 50
      expect(low, name).toBeLessThan(ends[0] + slack)
      expect(high, name).toBeGreaterThan(ends[1] - slack)
    }
  })
  it('keeps a gun below what its back would strike, lowering it in time at its own pace', () => {
    const railed = (b: number) => b >= 50 && b <= 110
    const mounts = [{ ...points.mounts![0], clear: points.mounts![0].clear!.map(([b, lowest]) => (railed(b) ? [b, lowest, 30] : [b, lowest])) }]
    const motion = ship({ ...points, mounts })
    let last = read(motion, 'gun_elevation')
    let [highest, beside] = [-Infinity, -Infinity]
    for (let i = 0; i < 60 * 60; i++) {
      motion.step(1 / 60)
      const bearing = ((read(motion, 'gun_train') + 180 + 540) % 360) - 180
      const up = read(motion, 'gun_elevation')
      if (railed(bearing)) highest = Math.max(highest, up + 14)
      else beside = Math.max(beside, up + 14)
      if (i) expect(Math.abs(up - last)).toBeLessThanOrEqual(20 / 60 + 1e-9)
      last = up
    }
    expect(highest).toBeLessThanOrEqual(30 + 1e-9)
    expect(highest).toBeGreaterThan(29)
    expect(beside).toBeGreaterThan(60)
  })
  it('keeps a gun above what stands in its way, raising it in time at its own pace', () => {
    const motion = ship(points)
    let last = read(motion, 'gun_elevation')
    for (let i = 0; i < 60 * 60; i++) {
      motion.step(1 / 60)
      const bearing = ((read(motion, 'gun_train') + 180 + 540) % 360) - 180
      const up = read(motion, 'gun_elevation')
      if (Math.abs(bearing) >= 150) expect(up + 14).toBeGreaterThanOrEqual(40 - 1e-9)
      if (i) expect(Math.abs(up - last)).toBeLessThanOrEqual(20 / 60 + 1e-9)
      last = up
    }
  })
  it('turns a radar at its rate, whichever way its sign says', () => {
    const motion = ship(points)
    motion.step(0.5)
    expect(read(motion, 'radar_turn')).toBeCloseTo(0.25, 9)
  })
  it('turns a propeller without end at half its rate, and a radar that carries a rate too still at the whole of its own', () => {
    const drive = 'turns made, without end'
    const motion = ship({
      ...points,
      joints: { ...points.joints, radar_turn: { ...points.joints.radar_turn, rate: 30 }, propeller_port_turn: { ...turn, drive, keys: [[0, 0], [1, -6.283]], rate: 120 } },
    })
    motion.step(0.25)
    expect(read(motion, 'propeller_port_turn')).toBeCloseTo(0.25, 9)
    expect(read(motion, 'radar_turn')).toBeCloseTo(0.125, 9)
    motion.step(1)
    expect(read(motion, 'propeller_port_turn')).toBeCloseTo(0.25, 9)
  })
  it('turns a rudder at its own pace, and at the usual one where the file gives none', () => {
    const rudder = { ...turn, drive: 'degrees from midships, positive turns her to port', keys: [[-35, -0.611], [35, 0.611]] as [number, number][] }
    const motion = ship({ joints: { rudder_port: { ...rudder, pace: 3 }, rudder_starboard: rudder } })
    motion.step(1)
    expect(read(motion, 'rudder_port')).toBeCloseTo(3, 9)
    expect(read(motion, 'rudder_starboard')).toBeCloseTo(30, 9)
  })
})
