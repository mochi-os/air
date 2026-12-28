// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What goes on behind the SR22's and SR22T's panel (claude/plans/air-sr22.md, The
// cockpit in the game): the buses its two alternators and two batteries feed, the
// fuel in each wing and the valve between them, the oxygen, the ice protection's
// fluid, and how hot the engine runs. The flight core flies the engine; this works
// out what its gauges read from the core's speed and manifold pressure and from the
// cockpit's own switches, and gives the display unit its Flight.
//
// Which bus feeds what is the pilot's information manual's (44766-001, chapter 11 and
// each system's Power Source), and the fluid's rates and the valve's five gallons the
// manuals' too (sections 2 and 10). What each thing draws, how the temperatures come
// and go, and how fast the oxygen is used are ours: no manual gives them.
import type { Heard } from './cabin'
import { destination } from './earth'
import { STATE } from './flight'
import type * as unit from './perspective/flight'
import { indicated } from './perspective/unit'
import type { Flight } from './station'

export type Kind = 'sr22' | 'sr22t'

const D = Math.PI / 180, POUND = 0.45359237, KNOT = 1852 / 3600, PSI = 6894.757
const GALLON = 0.003785411784 // m³
const HOUR = (6 * POUND) / 3600 // kg/s of a gallon an hour, at the manual's 6 lb
const HORSE = 745.699872
const clamp = (x: number, low = 0, high = 1): number => Math.min(high, Math.max(low, x))
const along = (table: readonly (readonly [number, number])[], x: number): number => {
  const i = table.findIndex(([a]) => a >= x)
  if (i === 0) return table[0][1]
  if (i < 0) return table[table.length - 1][1]
  const [a, b] = [table[i - 1], table[i]]
  return a[1] + ((b[1] - a[1]) * (x - a[0])) / (b[0] - a[0])
}
const celsius = (f: number) => (f - 32) / 1.8
const fahrenheit = (c: number) => c * 1.8 + 32

// ---- the engine ----

// Piston is each engine as the flight core has it (world/games/air/aircraft/sr22
// piston.go, whose words these are): rad/s, W, N m and kg/J.
interface Piston { speed: number; power: number; pressure: number; back: number; heat: number; friction: number; dead: number; draw: number; idle: number; rich: number; deck: number }
export const PISTONS: Record<Kind, Piston> = {
  sr22: { speed: (2700 * Math.PI) / 30, power: 310 * HORSE, pressure: 1.4681, back: 0.3729, heat: 0.457, friction: 0.0376, dead: 200, draw: (23.7 * HOUR) / (310 * HORSE), idle: 1.5 * HOUR, rich: 1.117, deck: 0 },
  sr22t: { speed: (2500 * Math.PI) / 30, power: 315 * HORSE, pressure: 1.135, back: 0, heat: 1, friction: 0.25, dead: 150, draw: (23.3 * HOUR) / (315 * HORSE), idle: 1.5 * HOUR, rich: 1.43, deck: 36.5 / 29.92 / 0.98 },
}
const TURNS = 0.03 // the share of its rated speed at which a turning engine fires

export interface Work { power: number; flow: number; mixture: number } // the share of rated power it gives, kg/s, and its fuel over the best power's
// work is what the core's engine gives and burns, with its propeller at a share n of
// rated speed and m in the manifold, a share of sea level's; mixture 0 full rich to 1 cut off.
export function work(kind: Kind, n: number, m: number, pressure: number, temperature: number, mixture: number): Work {
  const e = PISTONS[kind], outside = pressure / 101325, omega = n * e.speed
  const best = (manifold: number, air: number, warmth: number) => n * ((e.pressure * manifold - e.back * air) / warmth ** e.heat - e.friction)
  const need = (power: number) => Math.hypot(e.draw * e.power * Math.max(power, 0), e.idle * clamp(n / 0.2))
  const warmth = (temperature / 288.15) * (e.deck > 0 ? Math.max(m / outside, 1) ** 0.19 : 1)
  const power = best(m, outside, warmth), level = e.deck > 0 ? power : best(m / Math.max(outside, 1e-3), 1, 1)
  const flow = need(level) * e.rich * (1 - clamp(mixture)), share = flow / Math.max(need(power), 1e-9)
  const burnt = share >= 1 ? (1 - 0.35 * (share - 1) ** 2) * clamp((2.8 - share) / 0.4) : share > 0.6 ? 1 - 2.6 * (1 - share) ** 2 : (1 - 2.6 * 0.16) * clamp((share - 0.5) / 0.1)
  const torque = ((power * e.power) / Math.max(omega, 1) + e.dead) * burnt - e.dead * clamp(omega / 2)
  return { power: (torque * omega) / e.power, flow, mixture: share }
}

// heat is where its temperatures and oil pressure settle: Fahrenheit and pounds a
// square inch, as the manual's own picture of its gauges has them (page 9-7: 390 at
// the heads, 1,500 in the exhaust, oil at 45 and 212).
export function heat(kind: Kind, run: Work | null, n: number, outside: number, airspeed: number): { head: number; exhaust: number; oil: number; pressure: number } {
  const air = fahrenheit(outside)
  const pressed = (22 + 28 * n) * clamp(n / 0.15)
  if (!run) return { head: air, exhaust: air, oil: air, pressure: pressed }
  const power = clamp(run.power, 0, 1.05), off = run.mixture - 0.87 // from the hottest mixture
  const peak = (kind === 'sr22t' ? 1450 : 1350) + (kind === 'sr22t' ? 280 : 200) * Math.sqrt(power)
  const exhaust = peak - ((off > 0 ? 1331 : 900) * off * off) / (Math.abs(off) + 0.05)
  const wash = Math.hypot(airspeed / KNOT, 45 * n)
  const head = air + 45 + 285 * power ** 0.6 * clamp(1 - 3 * (run.mixture - 0.95) ** 2, 0.8, 1) * (150 / Math.max(wash, 25)) ** 0.4
  return { head, exhaust, oil: Math.max(172, air + 20 + 0.35 * (head - air)), pressure: pressed }
}
const HEADS = [0, -12, -4, -21, -9, -16], EXHAUST = [0, -14, -38, -9, -30, -22] // F: how each cylinder stands off the hottest

// ---- the electrics ----

export type Bus = 'essential_1' | 'essential_2' | 'main_1' | 'main_2' | 'main_3' | 'non_essential' | 'conditioning_1' | 'conditioning_2' | 'constant'
// BUSES is which feeds each column of breakers, down to the row named.
const BUSES: Record<string, readonly (readonly [Bus, number])[]> = {
  a: [['main_1', 16]],
  b: [['essential_2', 8], ['essential_1', 16]],
  c: [['main_3', 5], ['main_2', 16]],
  d: [['non_essential', 7], ['constant', 9], ['conditioning_1', 11], ['conditioning_2', 16]],
}
export const bus = (breaker: string): Bus => BUSES[breaker[0]].find(([, last]) => Number(breaker.slice(1)) <= last)![0]

// Given is what stands to be read this frame.
export interface Given {
  kind: Kind
  flight: Flight
  at: (control: string) => number // where a control of the cockpit's own stands
  mixture: number // 0 full rich to 1 cut off
  flap: number // where the flap switch stands, 0, 0.5 or 1
  brake: boolean // the parking brake set
  engaged: boolean // the autopilot
  ice: boolean // Safe Return has turned the ice protection on
}
// LOADS is what each breaker's thing draws while it works, A.
const LOADS: Record<string, number | ((g: Given, s: Systems) => number)> = {
  a1: (g) => (g.engaged ? 2.5 : 0.2), a2: 0.1, a3: 1, a4: (g, s) => (flowing(g, s) ? 4 : 0) + (g.at('ice_light') ? 1.5 : 0), a5: (g) => 0.4 + 1.2 * g.at('dimmer'), a6: 0.5, a7: 0.8, a8: 1.2, a9: 1.2, a10: 1, a11: 1, a12: 1.6, a13: 0.1, a14: 0.5,
  b1: 0.3, b2: 0.3, b3: 0.3, b4: (g) => (g.at('ice_backup') ? 3 : 0), b5: (g) => (g.at('alternator_2') ? 1.6 : 0), b6: 0.8, b8: 0.9, b9: 0.9, b10: 4, b11: 2.5, b12: 1.5, b13: 1, b14: 0.6,
  c1: (g) => (g.engaged ? 0.9 : 0.1), c2: 0.3, c3: 0.2, c4: 0.6, c5: 0.8, c7: 1.2, c8: 0.2, c9: (g) => (pumping(g) ? 2.8 : 0), c10: 4, c11: 2.5, c12: 2, c13: 1, c14: 0.3, c15: (g) => (g.at('landing') ? 3.5 : 0),
  d1: 0, d2: (g) => (heated(g) ? 6 : 0), d3: (g) => (heated(g) ? 4 : 0), d4: (g) => (Math.abs(flaps(g) - g.flap) > 0.02 ? 6 : 0), d5: 1, d6: (g) => (g.at('strobe') ? 1.8 : 0), d7: 1.2, d8: 0.1, d9: 0.1, d10: (g) => (g.at('conditioning_on') ? 9 : 0), d11: (g) => (g.at('alternator_1') ? 1.6 : 0), d12: (g) => (g.at('conditioning_on') ? 3 : 0), d13: (g) => 7 * g.at('airflow'),
}
export const BREAKERS = Object.keys(LOADS)
const STARTER = 190 // A
const CELL = [11.7 * 3600, 7 * 3600] as const // A s each battery holds: lithium in front, lead and acid behind
const REST: readonly (readonly (readonly [number, number])[])[] = [[[0, 15], [0.08, 24.6], [0.5, 26.4], [1, 26.9]], [[0, 15], [0.1, 22.8], [0.5, 24.4], [1, 25.6]]] // V, by the share it holds
const INSIDE = [0.02, 0.06] as const // ohms
const LIVE = 18 // V: what the unit and the relays need

const pulled = (g: Given, breaker: string) => g.at(`breaker_${breaker}`) > 0.5
const pumping = (g: Given) => g.at('pump') !== 1
const heated = (g: Given) => g.flight.outside < 5 && !(g.flight.grounded && g.flight.airspeed < 10) // the avionics see to it
const flaps = (g: Given): number => {
  const angle = g.flight.own ? g.flight.own[STATE.trailing + 1] / D : 0
  return clamp(angle <= 16 ? angle / 32 : 0.5 + (angle - 16) / 39)
}

// ---- what it keeps ----

export interface Systems {
  running: boolean
  run: Work
  head: number // F, the hottest
  exhaust: number
  oil: { pressure: number; temperature: number } // psi, F
  charge: [number, number] // the share each battery holds
  volts: Record<Bus, number>
  power: unit.Power
  fuel: [number, number] // kg, left and right
  total: number // kg, the core's when last looked at
  tank: 0 | 1 // the one the valve stands at
  drawn: number // kg since it last moved
  oxygen: number // psi
  ice: number // m³
  most: number // s left of the fluid at its most
  flown: number
  turn: number // rad/s
  quickening: number
  last: { heading: number; airspeed: number } | null
}
const FULL = 8 * GALLON // m³ of fluid
const RATE = { normal: 3.2, high: 6.4, maximum: 12.8 } as const // gallons an hour
const DEAD: Record<Bus, number> = { essential_1: 0, essential_2: 0, main_1: 0, main_2: 0, main_3: 0, non_essential: 0, conditioning_1: 0, conditioning_2: 0, constant: 0 }

export const speed = (f: Flight): number => (f.own ? f.own[STATE.engine] : 0) // the propeller's, as a share of the rated
const manifold = (f: Flight): number => (f.own ? f.own[STATE.engine + 1] : 0)
const harm = (f: Flight): number => (f.own ? clamp(f.own[STATE.engine_harm]) : 0) // the share of its power a hit has cost it
const aboard = (f: Flight): number => (f.own ? f.own[STATE.fuel] : f.fuel.inside)
const pressed = (f: Flight): number => f.altitude - indicated(0, f.pressure * 100) // the pressure altitude, m
const thinned = (altitude: number): number => 101325 * (1 - altitude / 44330.77) ** 5.25588

function engine(s: Pick<Systems, 'fuel' | 'tank'>, g: Given): Work | null {
  const f = g.flight, n = speed(f)
  if (n < TURNS || g.mixture >= 1 || held(s, g) || aboard(f) <= 0) return null
  const run = work(g.kind, n, manifold(f), thinned(pressed(f)), f.outside + 273.15, g.mixture)
  return run.mixture > 0.5 ? run : null
}
// held is whether the engine is kept from firing: its magnetos grounded, the valve
// shut, or the tank it is at dry.
export function held(s: Pick<Systems, 'fuel' | 'tank'>, g: Given): boolean {
  return g.at('ignition') === 0 || shut(g) || s.fuel[s.tank] <= 0
}
const manual = (g: Given) => g.at('selector_cover') > 0.5
const shut = (g: Given) => manual(g) && (g.at('selector') === 0 || g.at('selector') === 3)

// settled is the aircraft as the pilot finds it: warm if it runs, at the air's own
// temperature if it does not, its tanks level.
export function settled(g: Given): Systems {
  const f = g.flight, half = aboard(f) / 2, side: [number, number] = [half, half]
  const run = engine({ fuel: side, tank: 0 }, g), at = heat(g.kind, run, speed(f), f.outside, f.airspeed)
  const s: Systems = {
    running: !!run && speed(f) > 0.15, run: run ?? { power: 0, flow: 0, mixture: 0 }, head: at.head, exhaust: at.exhaust, oil: { pressure: at.pressure, temperature: at.oil },
    charge: [0.96, 0.98], volts: { ...DEAD }, power: { essential: 0, main: [0, 0], batteries: [0, 0], alternators: [0, 0] },
    fuel: side, total: aboard(f), tank: 0, drawn: 0, oxygen: 1800, ice: FULL, most: 0, flown: 0, turn: 0, quickening: 0, last: null,
  }
  electrics(s, g, 0)
  return s
}

// cranking is whether the starter turns: its button in, with the magnetos on, the key
// in and its relay fed.
export const cranking = (s: Systems, g: Given): boolean =>
  g.at('ignition_start') > 0.5 && g.at('ignition') > 0 && g.at('starter_disable') < 0.5 && g.at('battery_1') > 0.5 && !pulled(g, 'd1') && s.volts.non_essential > LIVE / 2 && speed(g.flight) < 0.25

export const fed = (s: Systems, g: Given, breaker: string): boolean => !pulled(g, breaker) && s.volts[bus(breaker)] > LIVE

// electrics shares the load out: each alternator carries its own side of the control
// unit and the front battery what they cannot; the rear one holds up the essential
// buses when all else is gone.
function electrics(s: Systems, g: Given, dt: number): void {
  const on = [g.at('battery_1') > 0.5, g.at('battery_2') > 0.5], turning = (speed(g.flight) * PISTONS[g.kind].speed * 30) / Math.PI
  const rested = REST.map((table, i) => along(table, s.charge[i]))
  const relay = [on[0] && rested[0] > LIVE, on[1] && rested[1] > LIVE]
  // the field of each needs a battery, and is taken as fed as long as one of them is on
  const able = (switched: string, breaker: string, field: boolean, amperes: number) => (field && g.at(switched) > 0.5 && !pulled(g, breaker) ? amperes * clamp((turning - 600) / 1000) : 0)
  const most = [able('alternator_1', 'd11', relay[0], 100), able('alternator_2', 'b5', relay[0] || relay[1], 70)]
  const load: Record<Bus, number> = { ...DEAD }
  for (const breaker of BREAKERS) if (!pulled(g, breaker)) { const draws = LOADS[breaker]; load[bus(breaker)] += typeof draws === 'number' ? draws : draws(g, s) }
  const front = load.conditioning_1 + load.conditioning_2 + load.main_3 + (g.at('landing') ? 4 : 0) + (cranking(s, g) ? STARTER : 0)
  const essential = load.essential_1 + load.essential_2, back = load.main_1 + load.main_2 + load.non_essential + essential
  const charging = [relay[0] && most[0] > 0 ? 0.6 + 24 * (1 - s.charge[0]) : 0, relay[1] && most[0] + most[1] > 0 ? 0.3 + 10 * (1 - s.charge[1]) : 0]
  const second = Math.min(most[1], back + charging[1]), first = Math.min(most[0], front + charging[0] + (back + charging[1] - second))
  const short = Math.max(0, front + back + charging[0] + charging[1] - first - second)
  const alone = !relay[0] && first + second <= 0 // the rear battery holds the essential buses, and nothing else is fed
  const amperes = [alone ? 0 : charging[0] - short, alone ? (relay[1] ? -essential : 0) : charging[1]]
  const cell = rested.map((v, i) => v + Math.min(0, amperes[i]) * INSIDE[i])
  const ahead = first > 0 && short <= charging[0] ? 27.7 : relay[0] ? cell[0] : first > 0 ? 22 : 0
  const behind = second > 0 && most[1] >= back ? 28.7 : ahead > 0 ? ahead - 0.7 : second > 0 ? 22 : 0
  const core = Math.max(behind, relay[1] ? cell[1] - 0.3 : 0)
  s.volts = { conditioning_1: ahead, conditioning_2: ahead, main_3: ahead, main_1: behind, main_2: behind, non_essential: behind, essential_1: core, essential_2: core, constant: rested[0] }
  s.power = { essential: core, main: [ahead, behind], batteries: [amperes[0], amperes[1]], alternators: [first, second] }
  for (const i of [0, 1] as const) s.charge[i] = clamp(s.charge[i] + (amperes[i] * dt) / CELL[i])
}

// flowing is the rate the ice protection runs at, or null: the timer's two rates on
// the front pump's breaker, the second pump's own on its.
function flowing(g: Given, s: Systems): keyof typeof RATE | null {
  const main = g.at('ice_system') > 0.5 || g.ice
  if (s.ice <= 0) return null
  if (s.most > 0 && !pulled(g, 'a4')) return 'maximum'
  if (main && !pulled(g, 'a4')) return g.at('ice_flow') > 0.5 ? 'high' : 'normal'
  return g.at('ice_backup') > 0.5 && !pulled(g, 'b4') ? 'high' : null
}

// ---- a step ----

const TANK = 46 * 6 * POUND // kg each holds
const SHARE = 5 * 6 * POUND // kg burnt between the valve's changes

// tanks takes what has left the aircraft from the wing it came from: what the engine
// can have burnt from the one its valve is at, and a leak from both.
function tanks(s: Systems, g: Given, dt: number): void {
  const now = aboard(g.flight), gone = s.total - now
  s.total = now
  if (gone < 0 || gone > Math.max(5, 40 * dt)) { // filled, or another aircraft's
    s.fuel = [now / 2, now / 2]
    s.drawn = 0
    return
  }
  const burnt = Math.min(gone, 45 * HOUR * dt, s.fuel[s.tank]), sum = s.fuel[0] + s.fuel[1] - burnt
  s.fuel[s.tank] -= burnt
  s.drawn += burnt
  const rest = gone - burnt
  if (sum > 0) for (const i of [0, 1] as const) s.fuel[i] = clamp(s.fuel[i] * (1 - rest / sum), 0, TANK)
}
// valve moves the selector: by the pilot's hand with its cover up, by itself after
// five gallons with it down, and off a dry tank.
function valve(s: Systems, g: Given): void {
  if (manual(g)) {
    const at = g.at('selector')
    if (at === 1 || at === 2) s.tank = (at - 1) as 0 | 1
    s.drawn = 0
  } else if (fed(s, g, 'c3') && (s.drawn >= SHARE || s.fuel[s.tank] < 0.4) && s.fuel[1 - s.tank] > 0.4) {
    s.tank = (1 - s.tank) as 0 | 1
    s.drawn = 0
  }
}

const toward = (from: number, to: number, dt: number, lag: number): number => to + (from - to) * Math.exp(-dt / lag)
const around = (angle: number): number => angle - 2 * Math.PI * Math.round(angle / (2 * Math.PI))

// most is the ice protection's MAX button: both pumps for two minutes, and pressed again, not.
export const most = (s: Systems, g: Given): void => { s.most = s.most > 0 || pulled(g, 'a4') ? 0 : 120 }
export const breathing = (s: Systems, g: Given): boolean => g.at('oxygen') > 0.5 && fed(s, g, 'a5') && s.oxygen > 0

export function pass(s: Systems, g: Given, dt: number): void {
  if (dt <= 0) return
  const f = g.flight, n = speed(f)
  tanks(s, g, dt)
  valve(s, g)
  const run = engine(s, g), at = heat(g.kind, run, n, f.outside, f.airspeed)
  s.running = !!run && n > 0.15
  s.run = run ? { ...run, power: run.power * (1 - harm(f)) } : { power: 0, flow: 0, mixture: 0 }
  s.head = toward(s.head, at.head + (run ? 120 * harm(f) : 0), dt, run ? 90 : 240)
  s.exhaust = toward(s.exhaust, at.exhaust, dt, run ? 3 : 25)
  s.oil.temperature = toward(s.oil.temperature, at.oil, dt, run ? 260 : 1200)
  s.oil.pressure = toward(s.oil.pressure, (1 - harm(f)) * at.pressure + (n > 0.1 ? clamp((170 - s.oil.temperature) * 0.12, 0, 16) : 0), dt, 1.5)
  electrics(s, g, dt)
  const rate = flowing(g, s)
  if (rate) s.ice = Math.max(0, s.ice - ((RATE[rate] * GALLON) / 3600) * dt)
  s.most = Math.max(0, s.most - dt)
  if (breathing(s, g)) s.oxygen = Math.max(0, s.oxygen - (dt * 1800) / (6 * 3600)) // six hours for one, guessed
  if (!f.grounded) s.flown += dt
  if (s.last) {
    s.turn = toward(s.turn, around(f.heading - s.last.heading) / dt, dt, 0.25)
    s.quickening = toward(s.quickening, (f.airspeed - s.last.airspeed) / dt, dt, 1)
  }
  s.last = { heading: f.heading, airspeed: f.airspeed }
}

// ---- what the display unit is told ----

// WING is the body's angle to the air, degrees, at which the wing lifts nothing and
// at which it stalls, flaps up, half and full: the flight core's own.
export const WING = { nothing: [-2.7, -6, -9.5], stall: [21, 20.9, 20.7] } as const
// heard is what of it is heard in the cabin: the starter, the flaps' motor while they
// are on their way, the avionics' fans, and near the stall the stick's shaker and the
// airframe, shaking a little as the warning comes and hard past the stall. The levels are ours.
export function heard(s: Systems, g: Given, told: Pick<unit.Flight, 'lift' | 'stalling'>): Heard {
  return {
    starter: cranking(s, g), flaps: Math.abs(flaps(g) - g.flap) > 0.02 && fed(s, g, 'd4'), fan: fed(s, g, 'c7') || fed(s, g, 'd7'), shaker: told.stalling,
    buffet: clamp((told.lift - WARNS + 0.02) / 0.3, 0, 1),
  }
}

const WARNS = 0.88 // the share of the stall's angle at which the stall warning sounds

// placed is where the aircraft is, in radians as the unit counts them: the game gives degrees.
export const placed = (f: Flight) => ({ latitude: f.position.latitude * D, longitude: f.position.longitude * D, altitude: f.position.altitude })

// ---- the flight controls ----

// The sticks move the elevator and the ailerons by rods and cables, the trim's
// motors move where the springs rest them, and the air holds them back above
// 115 kt (world/games/air/aircraft/sr22 law.go, sr22.go).
const TRIM = 31 // the core's word for the elevator's rest, rad, trailing edge down positive
const THROW = { up: 25 * D, down: 15 * D, roll: 12.5 * D } // the elevator's trailing edge and the ailerons'
const reach = (airspeed: number): number => Math.min(1, ((115 * KNOT) / Math.max(airspeed, 1)) ** 2)

// trimmed is the trim as it is set: the elevator's rest, degrees nose up, and the
// ailerons', a share of the trim's travel right wing down.
export const trimmed = (f: Flight): { pitch: number; roll: number } => (f.own ? { pitch: -f.own[TRIM] / D, roll: f.own[STATE.bank] / (6 * D) } : { pitch: 0, roll: 0 })

// sticks is where the surfaces hold both sticks, shares of their travel, aft and
// to the right positive: the hand's and the trim's part together.
export function sticks(f: Flight): { aft: number; right: number } {
  if (!f.own) return f.stick
  const elevator = f.own[STATE.stabilator + 1], aileron = f.own[STATE.aileron + 1]
  return { aft: -elevator / (elevator < 0 ? THROW.up : THROW.down), right: -aileron / THROW.roll }
}

export function told(s: Systems, g: Given): unit.Flight {
  const f = g.flight, flap = flaps(g), kind = g.kind, n = speed(f)
  const by = (row: readonly number[]) => (flap <= 0.5 ? row[0] + (row[1] - row[0]) * flap * 2 : row[1] + (row[2] - row[1]) * (flap * 2 - 1))
  const nothing = by(WING.nothing), stall = by(WING.stall), moving = f.airspeed > 25 * KNOT && !f.grounded
  const lift = moving ? (f.alpha / D - nothing) / (stall - nothing) : 0
  const rate = flowing(g, s), kelvin = f.outside + 273.15, squeezed = Math.max(manifold(f) * 101325 / thinned(pressed(f)), 1)
  const here = placed(f)
  const omega = f.own ? Math.hypot(f.own[STATE.omega], f.own[STATE.omega + 1], f.own[STATE.omega + 2]) : 0
  return {
    time: f.day * 86400 + f.clock, place: here, position: fed(s, g, 'b11') || fed(s, g, 'c11'), pressure: pressed(f), setting: f.sea * 100, height: f.radar, grounded: f.grounded,
    pitch: f.pitch, roll: f.roll, heading: f.heading, turn: s.turn, slip: f.side, load: f.load,
    airspeed: f.airspeed, true: f.true, quickening: s.quickening, track: f.track, speed: f.groundspeed, climb: f.climb,
    lift, stalling: moving && lift > WARNS && fed(s, g, 'b3'), spinning: moving && lift > 1.1 && omega > 1.2,
    outside: f.outside, wind: { from: f.wind.from, speed: f.wind.speed }, flap, lever: g.flap,
    trim: f.own ? -f.own[TRIM] / (THROW.up * reach(f.airspeed)) : 0, trimming: fed(s, g, 'b1'),
    engine: {
      running: s.running, starter: cranking(s, g), power: clamp(s.run.power, 0, 1.2), speed: n * PISTONS[kind].speed, manifold: manifold(f) * 101325, flow: s.run.flow,
      heads: HEADS.map((off) => celsius(s.head + (off * (s.head - fahrenheit(f.outside))) / 340)), exhaust: EXHAUST.map((off) => celsius(s.exhaust + (s.running ? off : 0))),
      oil: { pressure: s.oil.pressure * PSI, temperature: celsius(s.oil.temperature) },
      induction: kind === 'sr22t' ? f.outside + 0.35 * kelvin * (squeezed ** 0.286 - 1) : f.outside + (g.at('induction') > 0.5 ? 15 : 2),
      pump: !pumping(g) || !fed(s, g, 'c9') ? 'off' : g.at('pump') === 2 ? 'boost' : s.oil.pressure < 10 || kind === 'sr22t' ? 'prime' : 'off',
      alternate: kind === 'sr22' && g.at('induction') > 0.5,
    },
    power: s.power,
    supplies: {
      fuel: [s.fuel[0], s.fuel[1]], selector: shut(g) ? 'off' : s.tank ? 'right' : 'left', automatic: !manual(g) && fed(s, g, 'c3'),
      oxygen: s.oxygen * PSI, breathing: breathing(s, g), ice: s.ice, protection: rate ?? 'off',
      endurance: { normal: lasts(s, 'normal'), high: lasts(s, 'high'), maximum: lasts(s, 'maximum') },
    },
    weight: f.weight, brake: g.brake, doors: { cabin: g.at('door_left_handle_inside') > 0.5 || g.at('door_right_handle_inside') > 0.5, baggage: false },
    heat: heated(g) && fed(s, g, 'd2'), hours: 214.6 + s.flown / 3600, flown: s.flown,
    others: f.contacts.filter((c) => c.speed > 15).map((c) => {
      const range = Math.hypot(c.north, c.east)
      return { identifier: c.name, place: { ...destination(here, Math.atan2(c.east, c.north), range), altitude: c.altitude }, altitude: true, track: c.heading, speed: c.speed, climb: 0 }
    }),
  }
}
const lasts = (s: Systems, rate: keyof typeof RATE): number => (s.ice / GALLON / RATE[rate]) * 3600
