// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the Perspective Touch+ is told of the SR22 G7+ and SR22T G7+ it is fitted
// to: the marks on its tapes and gauges, the speeds beside them, and the
// checklists. Marks and speeds are the flight manuals' (44765-001 and 44767-001,
// sections 2 and 4) and the gauges' ranges the unit's own guide's
// (190-02955-03 Rev A, pages 144 to 149). What raises each alert is the manuals'
// (sections 3 and 3A). The checklists follow the manuals'
// procedures in our own words, and keep to what this aircraft can do here.
// Design: claude/plans/air-sr22.md.

import type { Level, Look, Rule } from './perspective/alert'
import type { Gauge, Mark, Name, Profile, Speed } from './perspective/flight'

const FOOT = 0.3048, KNOT = 1852 / 3600
type Band = [number, number, Mark['colour']]
const gauge = (name: string, least: number, most: number, bands: Band[], limits: number[] = [], judge: [number, number, 'caution' | 'warning'][] = []): Gauge => ({
  name, least, most, limits,
  marks: bands.map(([from, to, colour]) => ({ from, to, colour })),
  judge: judge.map(([from, to, level]) => ({ from, to, level })),
})
const along = (table: readonly (readonly [number, number])[], x: number): number => {
  const i = table.findIndex(([a]) => a >= x)
  if (i === 0) return table[0][1]
  if (i < 0) return table[table.length - 1][1]
  const [a, b] = [table[i - 1], table[i]]
  return a[1] + ((b[1] - a[1]) * (x - a[0])) / (b[0] - a[0])
}

const both = {
  power: gauge('% Power', 0, 100, [[0, 100, 'green']]),
  heads: gauge('CHT °F', 100, 500, [[240, 420, 'green'], [420, 460, 'yellow']], [460], [[420, 460, 'caution'], [460, Infinity, 'warning']]),
  pressure: gauge('Oil PSI', 0, 100, [[10, 30, 'yellow'], [30, 60, 'green'], [60, 100, 'yellow']], [10, 100], [[-Infinity, 10, 'warning'], [10, 30, 'caution'], [60, 100, 'caution'], [100, Infinity, 'warning']]),
  temperature: gauge('Oil °F', 75, 250, [[100, 240, 'green']], [240], [[-Infinity, 100, 'caution'], [240, Infinity, 'warning']]),
  battery: gauge('Bat 1', -80, 80, [[-80, -4, 'yellow'], [-4, 80, 'green']], [], [[-Infinity, -4, 'caution']]),
  alternator: gauge('Alt', 0, 100, [[0, 2, 'yellow'], [2, 100, 'green']], [], [[-Infinity, 2, 'caution']]),
  fuel: gauge('Fuel Gal', 0, 46, [[0, 14, 'yellow'], [14, 46, 'green']], [0], [[-Infinity, 0.1, 'warning'], [0.1, 14, 'caution']]),
  oxygen: gauge('Oxy PSI', 0, 2000, [[0, 400, 'red'], [400, 800, 'yellow'], [800, 2000, 'green']], [], [[-Infinity, 400, 'warning'], [400, 800, 'caution']]),
  ice: gauge('IPS Gal', 0, 8, [[0, 0.5, 'red'], [0.5, 1, 'yellow'], [1, 8, 'green']], [], [[-Infinity, 0.5, 'warning'], [0.5, 1, 'caution']]),
}
const speeds = (rate: number, rotate: number): Speed[] => [
  { name: 'Vx', label: 'X', speed: 88, group: 'general' },
  { name: 'Vy', label: 'Y', speed: rate, group: 'general' },
  { name: 'Vglide', label: 'G', speed: 92, group: 'general' },
  { name: 'Vo', label: 'O', speed: 140, group: 'general' },
  { name: 'Vrotate', label: 'R', speed: rotate, group: 'takeoff' },
]

// Each manual's takeoff distances and first climb (section 5) as one curve apiece: the distance at 3,600 lb and sea level on a standard day, times powers of the weight, the pressure and the temperature. Within 2% of the tables from sea level to 10,000 ft and 0 to 50 C at 3,600 lb. Landing is the full flap table, which both share.
type Curve = [number, number, number, number] // ft; and the powers of weight, pressure and temperature
const reach = (roll: Curve, obstacle: Curve, climb: Curve): Profile['distances'] => (weight, pressure, temperature) => {
  const at = ([base, heavy, thin, hot]: Curve) => base * (weight / 1632.93) ** heavy * (pressure / 101325) ** -thin * ((temperature + 273.15) / 288.15) ** hot
  return { roll: at(roll) * FOOT, obstacle: at(obstacle) * FOOT, gradient: at(climb), landing: { roll: at([1178, 0, 1, 1]) * FOOT, obstacle: at([2535, 0, 0.67, 0.7]) * FOOT } }
}

// The aircraft from above, off our own model.
const OUTLINE = [[-2.33, 0], [-2.33, 0.17], [-2.3, 0.22], [-2.28, 0.44], [-2.22, 0.49], [-1.92, 0.56], [-0.83, 0.63], [-0.45, 0.63], [-0.37, 0.72], [-0.28, 3.07], [-0.31, 3.3], [-0.31, 3.46], [-0.21, 5.56], [-0.16, 5.68], [-0.04, 5.76], [0.08, 5.8], [0.33, 5.83], [0.55, 5.83], [0.59, 5.8], [0.56, 5.62], [0.62, 5.1], [0.77, 3.68], [1.09, 0.74], [1.25, 0.63], [1.39, 0.54], [1.67, 0.49], [2.79, 0.2], [3.3, 0.12], [3.63, 0.1], [3.69, 0.14], [3.82, 1.54], [3.89, 1.9], [3.94, 1.94], [4.07, 1.97], [4.34, 1.98], [4.41, 1.95], [4.37, 1.83], [4.46, 0.16], [4.49, 0.07], [4.49, 0]] as const

const LISTS = [
  { name: 'Before starting engine', items: [['Seats, belts', 'SECURE'], ['CAPS pin', 'REMOVE'], ['Doors', 'LATCHED'], ['Parking brake', 'SET'], ['Bat 1, Bat 2', 'ON'], ['Fuel quantity', 'CHECK']] },
  { name: 'Starting engine', items: [['Strobe lights', 'ON'], ['Mixture', 'RICH'], ['Power lever', 'OPEN 1/4 IN'], ['Fuel pump', 'PRIME, THEN BOOST'], ['Propeller area', 'CLEAR'], ['Ignition', 'START'], ['Oil pressure', 'CHECK'], ['Alternators 1, 2', 'ON'], ['Avionics', 'ON']] },
  { name: 'Before takeoff', items: [['Doors', 'LATCHED'], ['CAPS pin', 'OUT'], ['Flight controls', 'FREE, CORRECT'], ['Fuel selector', 'FULLER TANK'], ['Fuel pump', 'BOOST'], ['Flaps', '50%'], ['Trim', 'TAKEOFF'], ['Magnetos', 'CHECK AT 1700 RPM'], ['Altimeter', 'SET'], ['Flight plan', 'CHECK'], ['Autopilot', 'OFF']] },
  { name: 'Takeoff', items: [['Brakes', 'RELEASE'], ['Power lever', 'FULL'], ['Engine gauges', 'CHECK'], ['Rotate', '73 KT'], ['Flaps, 85 kt', 'UP']] },
  { name: 'Climb', items: [['Climb power', 'SET'], ['Mixture', 'TOP OF GREEN'], ['Engine gauges', 'CHECK'], ['Fuel pump', 'BOOST']] },
  { name: 'Cruise', items: [['Fuel pump', 'AS NEEDED'], ['Power', 'SET'], ['Mixture', 'LEAN'], ['Fuel balance', 'CHECK']] },
  { name: 'Descent', items: [['Altimeter', 'SET'], ['Lights', 'AS NEEDED'], ['Fuel', 'CHECK'], ['Mixture', 'AS NEEDED']] },
  { name: 'Before landing', items: [['Seats, belts', 'SECURE'], ['Fuel pump', 'BOOST'], ['Mixture', 'FULL RICH'], ['Flaps', 'AS NEEDED'], ['Autopilot', 'AS NEEDED']] },
  { name: 'Go-around', items: [['Autopilot', 'DISCONNECT'], ['Power lever', 'FULL'], ['Flaps', '50%'], ['Airspeed', '80 KT'], ['Clear of obstacles, flaps', 'UP']] },
  { name: 'Shutdown', items: [['Fuel pump', 'OFF'], ['Power lever', 'IDLE'], ['Mixture', 'CUTOFF'], ['All switches', 'OFF'], ['Magnetos', 'OFF'], ['CAPS pin', 'IN']] },
  { name: 'Engine failure in flight', items: [['Best glide', '92 KT'], ['Mixture', 'AS NEEDED'], ['Fuel selector', 'OTHER TANK'], ['Fuel pump', 'BOOST'], ['Alternate air', 'ON'], ['Ignition', 'CHECK BOTH'], ['If it stays stopped', 'CAPS OR LAND']] },
  { name: 'CAPS', items: [['Airspeed', 'SLOWEST POSSIBLE'], ['Mixture', 'CUTOFF'], ['CAPS handle', 'PULL, BOTH HANDS'], ['Under canopy: mixture', 'CUTOFF'], ['Fuel selector', 'OFF'], ['Fuel pump', 'OFF'], ['Bat, alternators', 'OFF'], ['Before touching down', 'BRACE']] },
].map((l) => ({ name: l.name, items: l.items.map(([ask, answer]) => ({ ask, answer })) }))

// The alerts. Where a manual names one but not what sets it off, the figure is ours and says so.
const PSI = 6894.757
const rule = (words: string, text: string, level: Level, when: (l: Look) => boolean, after = 0): Rule => ({ words, text, level, when, after })
const going = (l: Look) => l.flight.engine.running
const flying = (l: Look) => !l.flight.grounded
const uneven = (l: Look) => Math.abs(l.read.fuel[0] - l.read.fuel[1])
const thin = (l: Look, feet: number) => l.flight.pressure > feet * FOOT && !l.flight.supplies.breathing
const bottle = (l: Look) => l.flight.supplies.oxygen / PSI
const iced = (l: Look) => l.flight.supplies.protection !== 'off'
const past = (l: Look, name: Name, level: Level) => l.read[name].some((x) => l.profile.gauges[name].judge.some((j) => j.level === level && x > j.from && x <= j.to))
const ALERTS: readonly Rule[] = [
  rule('CHT', 'Cylinder head temperature is high.', 'warning', (l) => past(l, 'heads', 'warning')),
  rule('CHT', 'Cylinder head temperature is high.', 'caution', (l) => past(l, 'heads', 'caution')),
  rule('RPM', 'Check engine RPM.', 'warning', (l) => past(l, 'speed', 'warning'), 1),
  rule('OIL PRESSURE', 'Oil pressure is out of range.', 'warning', (l) => going(l) && past(l, 'pressure', 'warning'), 10), // ours: what a start is given to raise it
  rule('OIL PRESSURE', 'Oil pressure is out of range.', 'caution', (l) => going(l) && l.read.speed[0] >= 1000 && l.read.pressure[0] > 10 && l.read.pressure[0] <= 30),
  rule('OIL TEMP', 'Oil temperature is high.', 'warning', (l) => past(l, 'temperature', 'warning')),
  rule('STARTER ENGAGED', 'Starter is engaged.', 'caution', (l) => l.flight.engine.starter && !going(l), 15), // ours
  rule('STARTER ENGAGED', 'Starter is engaged.', 'warning', (l) => l.flight.engine.starter && going(l), 3), // ours
  rule('FUEL FLOW', 'Check fuel flow.', 'warning', (l) => l.flight.engine.power > 0.85 && l.read.flow[0] < 0.7 * l.profile.green(l.flight.pressure, l.flight.engine.power), 2), // ours
  rule('ESSENTIAL BUS VOLTS', 'Check essential power bus voltage.', 'warning', (l) => l.flight.power.essential <= 24.4 || l.flight.power.essential > 32),
  rule('MAIN BUS 1 VOLTS', 'Check main power bus 1 voltage.', 'warning', (l) => l.flight.power.main[0] > 32),
  rule('MAIN BUS 1 VOLTS', 'Check main power bus 1 voltage.', 'caution', (l) => l.flight.power.main[0] <= 24.4),
  rule('MAIN BUS 2 VOLTS', 'Check main power bus 2 voltage.', 'warning', (l) => l.flight.power.main[1] > 32),
  rule('MAIN BUS 2 VOLTS', 'Check main power bus 2 voltage.', 'caution', (l) => l.flight.power.main[1] <= 24.4),
  rule('ALTERNATOR 1 CURRENT', 'Check alternator 1 current.', 'caution', (l) => l.flight.power.alternators[0] < 2, 20),
  rule('ALTERNATOR 2 CURRENT', 'Check alternator 2 current.', 'caution', (l) => l.flight.power.alternators[1] < 2, 20),
  rule('BATTERY 1 CURRENT', 'Check battery 1 current.', 'caution', (l) => l.flight.power.batteries[0] < -4, 30),
  rule('FUEL LOW LEFT', 'Left fuel tank is nearly empty.', 'warning', (l) => l.read.fuel[0] <= 1),
  rule('FUEL LOW RIGHT', 'Right fuel tank is nearly empty.', 'warning', (l) => l.read.fuel[1] <= 1),
  rule('FUEL LOW TOTAL', 'Total fuel quantity is low.', 'warning', (l) => l.read.fuel[0] + l.read.fuel[1] <= 9),
  rule('FUEL LOW TOTAL', 'Total fuel quantity is low.', 'caution', (l) => l.read.fuel[0] + l.read.fuel[1] <= 14),
  rule('FUEL IMBALANCE', 'Fuel quantity imbalance has been detected.', 'warning', (l) => uneven(l) > 12),
  rule('FUEL IMBALANCE', 'Fuel quantity imbalance has been detected.', 'caution', (l) => uneven(l) > 10),
  rule('FUEL IMBALANCE', 'Fuel quantity imbalance has been detected.', 'advisory', (l) => uneven(l) > 8),
  rule('FUEL PUMP OFF', 'Fuel pump is turned off.', 'caution', (l) => going(l) && l.flight.engine.pump === 'off' && flying(l)),
  rule('FUEL PUMP OFF', 'Fuel pump is turned off.', 'advisory', (l) => going(l) && l.flight.engine.pump === 'off'),
  rule('FUEL VALVE OFF', 'Fuel valve is in the off position.', 'advisory', (l) => l.flight.supplies.selector === 'off'),
  rule('OXYGEN REQUIRED', 'Oxygen usage is required.', 'warning', (l) => thin(l, 12500), 2400),
  rule('OXYGEN REQUIRED', 'Oxygen usage is required.', 'caution', (l) => thin(l, 14000)),
  rule('OXYGEN QTY LOW', 'Oxygen quantity is low.', 'warning', (l) => l.flight.pressure >= 10000 * FOOT && bottle(l) <= 400),
  rule('OXYGEN QTY LOW', 'Oxygen quantity is low.', 'caution', (l) => l.flight.pressure >= 10000 * FOOT && bottle(l) <= 800),
  rule('OXYGEN QTY LOW', 'Oxygen quantity is low.', 'advisory', (l) => bottle(l) <= 800),
  rule('OXYGEN ON', 'Oxygen system is left on after shutdown.', 'advisory', (l) => l.flight.supplies.breathing && !going(l) && l.flight.grounded),
  rule('IPS FLUID LOW', 'IPS fluid quantity is low.', 'warning', (l) => l.read.ice[0] <= 0.5 && iced(l)),
  rule('IPS FLUID LOW', 'IPS fluid quantity is low.', 'caution', (l) => l.read.ice[0] <= 1 && iced(l)),
  rule('IPS FLUID LOW', 'IPS fluid quantity is low.', 'advisory', (l) => l.read.ice[0] <= 1),
  rule('IPS SPEED HIGH', 'Airspeed is too high for ice protection.', 'caution', (l) => iced(l) && flying(l) && (l.flight.airspeed > 177 * KNOT || l.flight.true > 204 * KNOT)),
  rule('IPS SPEED LOW', 'Airspeed is too low for ice protection.', 'caution', (l) => iced(l) && flying(l) && l.flight.airspeed < 95 * KNOT),
  rule('IPS TEMP LOW', 'Temperature is too low for ice protection.', 'caution', (l) => iced(l) && l.flight.outside < -34),
  rule('FLAPS ICE', 'Full flaps prohibited in icing conditions.', 'warning', (l) => iced(l) && l.flight.lever > 0.75),
  rule('FLAPS AIRSPEED INHIBIT', 'Flaps motion inhibited.', 'caution', (l) => l.flight.lever > l.flight.flap + 0.02 && l.flight.airspeed > l.profile.flaps[l.flight.lever > 0.75 ? 1 : 0] * KNOT),
  rule('FLAPS CLIMB', 'Flaps not set for enroute climb.', 'advisory', (l) => flying(l) && l.flight.lever > 0 && l.flight.climb > 300 * FOOT / 60 && (l.flight.height ?? Infinity) > 1000 * FOOT, 10), // ours
  rule('TAKEOFF FLAPS', 'Flaps not in takeoff configuration.', 'caution', (l) => l.flight.grounded && going(l) && l.flight.engine.power > 0.6 && l.flight.speed < 50 * KNOT && Math.abs(l.flight.lever - 0.5) > 0.1), // ours
  rule('PARK BRAKE', 'Parking brake is set.', 'caution', (l) => l.flight.brake && (flying(l) || l.flight.speed > 2 || (going(l) && l.flight.engine.power > 0.5))), // ours
  rule('PROBE HEAT OFF', 'Probe heat is required.', 'caution', (l) => l.flight.outside <= 5 && !l.flight.heat && (flying(l) || going(l)), 15),
  rule('SPIN SPIN SPIN', 'Spin entry detected - initiate recovery.', 'warning', (l) => l.flight.spinning),
  rule('STALL', 'Stall warning.', 'warning', (l) => l.flight.stalling && flying(l)),
]
const BLOWN: readonly Rule[] = [
  rule('MANIFOLD PRESSURE', 'Check manifold pressure.', 'warning', (l) => past(l, 'manifold', 'warning')),
  rule('MANIFOLD PRESSURE', 'Check manifold pressure.', 'caution', (l) => past(l, 'manifold', 'caution')),
  rule('TIT', 'Turbine inlet temperature is high.', 'warning', (l) => past(l, 'exhaust', 'warning')),
  rule('ALT AIR OPEN', 'Alternate air door is open.', 'caution', (l) => l.flight.engine.alternate),
]

const common = {
  tape: { slowest: 74, white: [64, 110] as const },
  flaps: [150, 110] as const,
  protect: { slow: [85, 80, 75] as const, fast: [185, 150, 110] as const },
  change: [80, 185] as const,
  tanks: 46 * 6 * 0.45359237,
  density: 719, // the manual's 6 lb a gallon
  lists: LISTS,
  outline: OUTLINE,
  glide: 8.8, // page 3-8
  // pages 2-13 and 6-13; the empty weight and its arm are ours: each aircraft's own are on its own sheet
  balance: { envelope: [[2100, 137.8], [2700, 139.1], [3600, 143.2], [3600, 148.1], [2100, 148.1]] as const, empty: { weight: 2380, arm: 139.6 }, arms: { front: 143.5, rear: 180, baggage: 208, fuel: 154.9 }, most: 3600, dry: 3400 },
}
const sheet = (g: Partial<Record<Name, Gauge>>) => ({ ...both, ...g }) as Record<Name, Gauge>

// the fuel flow each altitude's full power is set to, US gallons an hour (44765-001, page 4-16)
const TARGET = [[0, 27.1], [1000, 26.2], [2000, 25.1], [3000, 24.3], [4000, 23.6], [5000, 22.8], [6000, 22.1], [7000, 21.4], [8000, 20.5], [9000, 19.9], [10000, 19.5], [11000, 18.8], [12000, 18.4], [13000, 17.9], [14000, 17.5], [15000, 16.9], [16000, 16.7], [17000, 16.2], [17500, 16.1]] as const

export const SR22: Profile = {
  ...common,
  name: 'SR22',
  speeds: speeds(108, 73),
  limits: () => ({ normal: 176, never: 205 }),
  gauges: sheet({
    flow: gauge('FFlow GPH', 10, 30, [[10, 30, 'green']]),
    manifold: gauge('MAP inHg', 10, 35, [[15, 29.5, 'green']]),
    speed: gauge('RPM', 0, 3000, [[500, 2700, 'green']], [2700], [[2700, Infinity, 'warning']]),
    exhaust: gauge('EGT °F', 1000, 1600, [[1000, 1600, 'green']]),
  }),
  green: (altitude) => along(TARGET, altitude / FOOT),
  alerts: ALERTS,
  turbocharged: false,
  distances: reach([1082, 2.12, 2.72, 2.15], [1868, 2.53, 2.61, 1.98], [775, -1.55, -2.55, -1.22]),
}
export const SR22T: Profile = {
  ...common,
  name: 'SR22T',
  speeds: speeds(103, 77),
  // both limits come down in a straight line from 17,500 ft to 25,000
  limits: (altitude) => {
    const share = Math.min(1, Math.max(0, (altitude / FOOT - 17500) / 7500))
    return { normal: 176 - 26 * share, never: 205 - 30 * share }
  },
  gauges: sheet({
    flow: gauge('FFlow GPH', 10, 45, [[10, 45, 'green']]),
    manifold: gauge('MAP inHg', 10, 40, [[15, 36.5, 'green'], [36.5, 37.5, 'yellow']], [37.5], [[36.5, 37.5, 'caution'], [37.5, Infinity, 'warning']]),
    speed: gauge('RPM', 0, 3000, [[500, 2550, 'green']], [2550], [[2550, Infinity, 'warning']]),
    exhaust: gauge('TIT °F', 1000, 1800, [[1000, 1750, 'green']], [1750], [[1750, Infinity, 'warning']]),
  }),
  green: (_, power) => Math.max(18, 36 * power), // the manual says only that it follows the engine: the flow this engine is set to
  alerts: [...ALERTS, ...BLOWN],
  turbocharged: true,
  distances: reach([1517, 4.74, 1.79, 2.15], [2080, 4.13, 1.68, 2.04], [1270, -1.14, -2.28, -0.7]),
}
