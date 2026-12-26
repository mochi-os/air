// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The model viewer's motion (/air/models): every moving part of the F/A-18C
// driven back and forth through its whole travel without end, each at the
// pace the game moves it. Where nothing in the game sets a pace - the part
// follows the jet's state (a wheel the ground, the wing its lift) or no game
// code drives it yet - the pace is an estimate, marked as one where it is set.
import fa18c_points from '../assets/fa18c.json'
import { advance, settled, type Timeline } from './gear'
import { roll, schedule, type Joint } from './joints'

const DEGREE = Math.PI / 180

// A drive's value as it moves, stepped by the seconds that pass
export interface Mover {
  readonly value: number
  step(seconds: number): void
}

// A model's motion: every mover stepped together, and each joint's drive
// value (undefined holds the joint, as joints.ts pose reads it)
export interface Motion {
  step(seconds: number): void
  value(drive: string, name: string): number | undefined
}

// stroke moves a drive from its rest (0, or the end nearest it) to high, back
// to low and on without end, at a pace in units a second: one number, or one
// for where it stands and which way it is going, which changes only at the
// stops given
export function stroke(
  low: number,
  high: number,
  pace: number | ((value: number, rising: boolean) => number),
  stops: number[] = []
): Mover {
  const rate = typeof pace === 'number' ? () => pace : pace
  let value = Math.min(Math.max(0, low), high)
  let rising = value < high
  return {
    get value() {
      return value
    },
    step(seconds: number) {
      let left = seconds
      // a step that reaches a stop goes on at the pace beyond it, and one
      // that reaches an end turns back, for what is left of it
      for (let legs = 0; left > 0 && legs < 4 + 2 * stops.length; legs++) {
        const speed = rate(value, rising)
        if (!(speed > 0)) return
        const end = rising ? high : low
        const ahead = stops.filter((s) => (rising ? s > value && s < end : s < value && s > end))
        const next = ahead.length ? (rising ? Math.min(...ahead) : Math.max(...ahead)) : end
        const need = Math.abs(next - value) / speed
        if (need > left) {
          value += (rising ? speed : -speed) * left
          return
        }
        value = next
        left -= need
        if (next === end) rising = !rising
      }
    },
  }
}

// The F/A-18C's drives that move only with weight on its wheels, its gear's
// mechanisms (gear.ts), and the seconds the gear holds at each end:
// estimates, long enough to see each pose
const GROUND = ['oleo.nose', 'oleo.left', 'oleo.right', 'steering', 'bar', 'wheel.nose', 'wheel.left', 'wheel.right'] as const
const MECHANISMS = ['doors', 'nose', 'main'] as const
const HOLD = { down: 1, stowed: 1 }
const GEAR = 5 // s each way on HYD 2 (flight/events.go)
const STEP = 1 / 120 // s: the longest step the sequence takes at once

// still holds a drive at its rest
const still: Mover = {
  get value() {
    return 0
  },
  step() {},
}

// flight runs the gear down and up without end, as the engine draws a jet's
// in the air: the handle down for the stroke and a hold, then up for the
// stroke and a hold, each mechanism moving in its sequence (gear.ts: the
// doors, then both legs together, down; the nose leg, the mains, then the
// doors, up). Every oleo stays at its length in flight, the nosewheel
// straight, the launch bar up and the wheels still: the engine seats a leg,
// steers, lowers the bar and rolls the wheels only with weight on the wheels
// (engine.ts exterior_pose, update_anim), which the viewer's jet never has; a
// touchdown and taxi between the gear's strokes read as the gear going in and
// out part way.
export function flight(timeline: Timeline, stroke = GEAR): Record<string, Mover> {
  const lowered = stroke + HOLD.down
  const cycle = lowered + stroke + HOLD.stowed
  let clock = 0
  const state = settled(timeline, 0)
  const out: Record<string, Mover> = Object.fromEntries(GROUND.map((drive) => [drive, still]))
  MECHANISMS.forEach((name, i) => {
    out[`gear.${name}`] = {
      get value() {
        return state[name]
      },
      // the first steps the handle and the sequence for all three, in steps no
      // longer than STEP and none across the handle's move
      step:
        i > 0
          ? () => {}
          : (seconds: number) => {
              let left = seconds
              while (left > 1e-12) {
                const at = clock % cycle
                const chunk = Math.min(left, STEP, at < lowered ? lowered - at : cycle - at)
                advance(timeline, state, at < lowered, chunk, stroke)
                clock += chunk
                left -= chunk
              }
            },
    }
  })
  return out
}

// The F404's spool and reheat as the flight core runs them (world
// flight/propulsion.go): the core follows the throttle with a 1.0 s time
// constant spooling up and 0.6 s down, and its reheat lights (whole, the
// throttle at its stop) once the core passes 0.85 and follows with 0.5 s.
// Idle is a throttle of 0.06.
const SPOOL = { up: 1.0, down: 0.6, stage: 0.5, idle: 0.06, lit: 0.85 }

// nozzle is the drive the exhaust nozzles' petals take from the spool and the
// reheat stage, as the engine poses them (engine.ts exterior_pose): open at
// idle, closed by military power, opening again with the reheat; the drive is
// how far they are closed
export function nozzle(spool: number, stage: number): number {
  const clamp = (v: number) => Math.min(Math.max(v, 0), 1)
  return 1 - Math.max(clamp((0.7 - spool) / 0.55), clamp(stage))
}

// engine moves the nozzles through the throttle slammed from idle to full
// reheat and back, held at each end for some seconds (an estimate: as long as
// the spool takes to settle), the spool and the reheat following it as the
// core's do
export function engine(hold: number): Mover {
  let spool = SPOOL.idle
  let stage = 0
  let clock = 0
  let full = false
  return {
    get value() {
      return nozzle(spool, stage)
    },
    step(seconds: number) {
      // in slices no longer than the shortest time constant's tenth, so a
      // long frame cannot overshoot
      let left = seconds
      while (left > 0) {
        const dt = Math.min(left, 0.05, hold - clock)
        const target = full ? 1 : SPOOL.idle
        spool += ((target - spool) * dt) / (target < spool ? SPOOL.down : SPOOL.up)
        const lit = full && spool > SPOOL.lit ? 1 : 0
        stage += ((lit - stage) * dt) / SPOOL.stage
        clock += dt
        left -= dt
        if (clock >= hold) {
          clock = 0
          full = !full
        }
      }
    },
  }
}

// hooked runs the hook down, swings it to each stop and back while it is
// down, and raises it, without end: the engine swings the shank only on a
// wire, the hook down, and stowed a swing would take its point through the
// nozzles. The hook strokes in its own seconds; the swing reaches either stop
// from the centre in its own (fa18c.json motion.seconds.swing)
function hooked(hook: number, swing: number, seconds: number): { hook: Mover; swing: Mover } {
  const legs = [hook, seconds, 2 * seconds, seconds, hook]
  const cycle = legs.reduce((a, b) => a + b, 0)
  let clock = 0
  // the leg the clock stands in, and how far through it
  const at = (): [number, number] => {
    let t = clock % cycle
    let leg = 0
    while (leg < legs.length - 1 && t >= legs[leg]) t -= legs[leg++]
    return [leg, t / legs[leg]]
  }
  return {
    hook: {
      get value() {
        const [leg, share] = at()
        return leg === 0 ? share : leg === 4 ? 1 - share : 1
      },
      step(seconds: number) {
        clock += seconds
      },
    },
    swing: {
      get value() {
        const [leg, share] = at()
        return leg === 1 ? swing * share : leg === 2 ? swing * (1 - 2 * share) : leg === 3 ? -swing * (1 - share) : 0
      },
      // the hook's step moves both
      step() {},
    },
  }
}

// faired runs the wings spread while the ailerons stroke through their throws,
// then brings the ailerons to neutral at their rate, folds the wings, holds
// them folded, spreads them and lets the ailerons go again, without end: the
// flight core fairs both ailerons at neutral once the fold handle leaves LOCK
// and keeps them there until the wings are spread and locked (NATOPS 2.11),
// and a raised aileron folded with its panel would sweep into the flap. The
// wings fold and spread in their own seconds; the time spread and the time
// folded are estimates, long enough to see each
export function faired(
  fold: number,
  aileron: { low: number; high: number; rate: number },
  spread = 3,
  folded = 1
): { fold: Mover; aileron: Mover } {
  let swinging = stroke(aileron.low, aileron.high, aileron.rate)
  let phase: 'spread' | 'fairing' | 'folding' | 'folded' | 'spreading' = 'spread'
  let clock = 0 // seconds into a timed phase
  let angle = 0 // the ailerons' angle once swinging stops
  let wing = 0
  return {
    fold: {
      get value() {
        return wing
      },
      step(seconds: number) {
        let left = seconds
        // each pass uses time or changes phase; the bound only guards the loop
        for (let legs = 0; left > 1e-12 && legs < 100000; legs++) {
          if (phase === 'spread') {
            // in slices: a stroke turns at most a few times in one step
            const used = Math.min(left, spread - clock, 0.05)
            swinging.step(used)
            clock += used
            left -= used
            if (clock >= spread) {
              angle = swinging.value
              phase = 'fairing'
            }
          } else if (phase === 'fairing') {
            const used = Math.min(left, Math.abs(angle) / aileron.rate)
            angle -= Math.sign(angle) * aileron.rate * used
            left -= used
            if (Math.abs(angle) < 1e-12) {
              angle = 0
              phase = 'folding'
            }
          } else if (phase === 'folding' || phase === 'spreading') {
            const rising = phase === 'folding'
            const used = Math.min(left, (rising ? 1 - wing : wing) * fold)
            wing += ((rising ? 1 : -1) * used) / fold
            left -= used
            if (rising ? wing >= 1 - 1e-12 : wing <= 1e-12) {
              wing = rising ? 1 : 0
              clock = 0
              phase = rising ? 'folded' : 'spread'
              if (!rising) swinging = stroke(aileron.low, aileron.high, aileron.rate)
            }
          } else {
            const used = Math.min(left, folded - clock)
            clock += used
            left -= used
            if (clock >= folded) phase = 'spreading'
          }
        }
      },
    },
    aileron: {
      get value() {
        return phase === 'spread' ? swinging.value : angle
      },
      // the fold's step moves both
      step() {},
    },
  }
}

// by builds a motion from movers keyed by drive
function by(movers: Record<string, Mover>): Motion {
  return {
    step(seconds: number) {
      for (const m of Object.values(movers)) m.step(seconds)
    },
    value(drive: string) {
      return movers[drive]?.value
    },
  }
}

type Points = {
  motion: {
    seconds: Record<'canopy' | 'probe' | 'bar' | 'fold' | 'hook' | 'scoop' | 'cabin' | 'swing', number>
    swing: number
    canopy: { unlatch: number; fall: number; lock: number }
    gear: Timeline
  }
}

// fa18c drives every joint of our F/A-18C (fa18c.json): the gear down and
// up, with everything that moves only on the ground still (flight), its
// other mechanisms at their stroke times, its flight controls through their
// throws at their rate limits (world aircraft/fa18c/fa18c.go Control.Throw
// and Control.Rate), and its other passive parts at estimated paces
export function fa18c(points: Points = fa18c_points as unknown as Points): Motion {
  const { seconds, canopy } = points.motion
  const stroked = (s: number) => stroke(0, 1, 1 / s)
  // the hook's sideways travel each way (fa18c.json motion.swing) at the
  // game's own rate, its time from centre to either stop
  // (motion.seconds.swing), and only with the hook down
  const hook = hooked(seconds.hook, points.motion.swing * DEGREE, seconds.swing)
  // 45 deg down and 25 up at 100 deg/s, faired at neutral while the wings fold
  const wings = faired(seconds.fold, { low: -25 * DEGREE, high: 45 * DEGREE, rate: 100 * DEGREE })
  return by({
    ...flight(points.motion.gear),
    speedbrake: stroke(0, 1, 0.4), // 2.5 s to full travel (Control.Rate.Brake)
    // the canopy's stroke as the engine times it (engine.ts update_anim):
    // opening at one pace, closing its fall and its slide forward to lock
    // each at its own
    canopy: stroke(
      0,
      1,
      (v, rising) => (rising ? 1 / seconds.canopy : v > canopy.unlatch ? (1 - canopy.unlatch) / canopy.fall : canopy.unlatch / canopy.lock),
      [canopy.unlatch]
    ),
    probe: stroked(seconds.probe),
    fold: wings.fold,
    hook: hook.hook,
    scoop: stroked(seconds.scoop),
    cabin: stroked(seconds.cabin),
    // +10.5 deg trailing edge down, -24 up, at 40 deg/s
    'stabilator.left': stroke(-0.42, 0.183, 40 * DEGREE),
    'stabilator.right': stroke(-0.42, 0.183, 40 * DEGREE),
    'aileron.left': wings.aileron,
    'aileron.right': wings.aileron,
    // 45 deg down and 8 up at 18 deg/s
    'trailing.left': stroke(-8 * DEGREE, 45 * DEGREE, 18 * DEGREE),
    'trailing.right': stroke(-8 * DEGREE, 45 * DEGREE, 18 * DEGREE),
    // the leading edges to their 25 deg limit at 0.6 rad/s (Control.Slat.Limit)
    slat: stroke(0, 25 * DEGREE, 0.6),
    rudder: stroke(-30 * DEGREE, 30 * DEGREE, 75 * DEGREE),
    nozzle: engine(6),
    // the wing's bend through its whole -3 to 7.5 g at 5 g/s: an estimate
    // (it follows the lift)
    load: stroke(-3, 7.5, 5),
    swing: hook.swing,
  })
}

// spin turns a drive round and round, in radians a second
export function spin(rate: number): Mover {
  let angle = 0
  return {
    get value() {
      return angle
    },
    step(seconds: number) {
      angle = roll(angle + rate * seconds)
    },
  }
}

// What an aircraft's motion reads of its points file
export interface Aircraft {
  joints: Record<string, Joint>
  motion?: { gear?: Timeline; seconds?: Record<string, number> }
}

// How an aircraft moves what neither its own motion nor its points file times:
// all estimates. A surface's keys only pass its angle on, so they hold no throw.
const THROW = { angle: 20 * DEGREE, rate: 40 * DEGREE }
const STROKE = 3 // s from one end of a drive's keys to the other
const LOAD = 5 // g a second

// aircraft drives the joints of any aircraft of ours by its points file, for
// its own file in motion/ to build on: the gear in its sequence (flight), the
// nozzles by the throttle, each drive its file times (motion.seconds) at that
// time, and any other through its keys. own are the movers that aircraft gives
// itself, by drive, in place of these: its surfaces' throws and rates, and
// whatever must wait for something else to move (a bay's launchers for its
// doors, a wing's fold for its ailerons). The loadout stays as it hangs.
export function aircraft(points: Aircraft, own: Record<string, Mover> = {}): Motion {
  const { gear, seconds = {} } = points.motion ?? {}
  const movers = { ...(gear ? flight(gear, seconds.gear) : {}), ...own }
  const drives: Record<string, number[][]> = {}
  for (const { drive, keys, morphs } of Object.values(points.joints))
    for (const read of [{ drive, keys }, ...Object.values(morphs ?? {})]) if (read.drive && read.keys?.length) drives[read.drive] ??= read.keys
  for (const [drive, keys] of Object.entries(drives)) {
    if (movers[drive] || drive === 'stores') continue
    const [low, high] = [keys[0][0], keys[keys.length - 1][0]]
    if ((GROUND as readonly string[]).includes(drive)) movers[drive] = still
    else if (drive === 'nozzle') movers[drive] = engine(6)
    else if (drive === 'load') movers[drive] = stroke(low, high, LOAD)
    else if (high - low > 6) movers[drive] = stroke(-THROW.angle, THROW.angle, THROW.rate)
    else movers[drive] = stroke(low, high, (high - low) / (seconds[drive] ?? STROKE))
  }
  return by(movers)
}

// What a ship's motion reads of her points file (claude/plans/air-defences.md,
// Points file)
interface Mount {
  name: string
  weapon?: string
  train: string
  elevation: string
  heading: number
  laid?: number
  clear?: number[][]
}
export interface Ship {
  // rate: how fast a propeller turns, turns a minute at her best speed, whose
  // way round its keys give; pace: how fast a rudder or a fin turns, degrees a second
  joints: Record<string, Joint & { rate?: number; pace?: number }>
  mounts?: Mount[]
  directors?: Mount[]
  radars?: { turn: string | null; rate: number }[]
}

// How fast a gun trains and elevates, degrees a second, by its weapon: the
// 5-inch Mk 45 and the Phalanx as published (tools/burke/facts.json, gun and
// phalanx), the 4.5-inch Mk 8 at its Mod 0's rate (navweaps.com) and the 30 mm
// DS30M (weaponsystems.net), the Chinese eleven-barrel 30 mm at the Type 730's
// rates, the seven-barrel gun before it (Wikipedia, Close-in weapon system,
// comparison table), the rest an estimate
const SLEW: Record<string, [number, number]> = { gun_127: [30, 20], gun_114: [42, 38], gun_20: [115, 115], phalanx: [115, 115], cannon_30: [55, 55], gun_30: [100, 100] }
const ESTIMATE: [number, number] = [30, 20]
const DOOR = { travel: 10, hold: 2 } // s each way, and at each end: an estimate, long enough to see each pose
// The share of her best speed's turns a propeller is shown at: at the whole of
// them its blades pass too fast for a screen to show which way they go
const AHEAD = 0.5

// ship moves every joint of a ship by her points file: each gun and director
// through its whole train and elevation, held above the lowest line clear of
// her own structure and below the highest it can lay to there without striking
// it (clear), moving ahead of each at its own pace; each radar
// round and round at its rate; each part that follows another with it; and
// every door, lift and the like open and shut together. None is named here.
export function ship(points: Ship): Motion {
  const { joints } = points
  const values: Record<string, () => number> = {}
  const movers: Mover[] = []
  const travel = (name: string) => {
    const keys = joints[name]?.keys ?? [[0, 0]]
    return [keys[0][0], keys[keys.length - 1][0]]
  }
  const moved = (name: string, pace: number) => {
    const [low, high] = travel(name)
    const mover = stroke(low, high, pace)
    movers.push(mover)
    values[name] = () => mover.value
    return mover
  }
  let clock = 0

  for (const mount of [...(points.mounts ?? []), ...(points.directors ?? [])]) {
    const [train, elevation] = SLEW[mount.weapon ?? ''] ?? ESTIMATE
    const across = moved(mount.train, train)
    const up = moved(mount.elevation, elevation)
    const high = travel(mount.elevation)[1]
    values[mount.elevation] = () => {
      const bearing = mount.heading + across.value
      let least = -Infinity
      let most = high
      for (const [at, lowest, highest = Infinity] of mount.clear ?? []) {
        // measured every 5 degrees or closer, so each holds that far to either side
        const off = Math.max(0, Math.abs(((((bearing - at + 180) % 360) + 360) % 360) - 180) - 5)
        const ahead = (off * elevation) / train
        least = Math.max(least, lowest - (mount.laid ?? 0) - ahead)
        most = Math.min(most, highest - (mount.laid ?? 0) + ahead)
      }
      return Math.min(most, Math.max(up.value, least))
    }
  }
  for (const { turn, rate } of points.radars ?? [])
    // the joint's keys say which way it turns, whatever the rate's sign
    if (turn) values[turn] = () => ((clock * Math.abs(rate)) / 60) % 1
  for (const [name, { drive, rate }] of Object.entries(joints))
    if (rate && drive?.startsWith('turns made') && !values[name]) values[name] = () => ((clock * Math.abs(rate) * AHEAD) / 60) % 1
  for (const [name, joint] of Object.entries(joints)) {
    if (values[name]) continue
    const [low, high] = travel(name)
    const [, leader] = joint.drive?.match(/^follows (\w+)/) ?? []
    if (leader) values[name] = () => (joints[leader]?.keys ? schedule(joints[leader].keys, values[leader]?.() ?? 0) : 0)
    else if (joint.drive?.startsWith('degrees')) moved(name, joint.pace ?? ESTIMATE[0])
    else
      values[name] = () => {
        const { travel: each, hold } = DOOR
        const t = clock % (2 * (each + hold))
        const open = t < each + hold ? Math.min(1, t / each) : Math.max(0, 1 - (t - each - hold) / each)
        return low + (high - low) * open
      }
  }
  return {
    step(seconds: number) {
      clock += seconds
      for (const m of movers) m.step(seconds)
    },
    value(_drive: string, name: string) {
      return values[name]?.()
    },
  }
}
