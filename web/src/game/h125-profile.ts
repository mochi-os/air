// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125 as its Garmin units are set up for it (claude/plans/air-h125.md). The
// speeds that may not be passed are the certificate's (EASA.R.008 issue 19, page 37):
// 155 kt with power and 125 without, 3 kt less for each 1,000 ft and never under 65.
// The certificate prints that fall for the engine off; with power on it is taken to be
// the same. The best climb is the AS350 B3's flight test figure and the glide the
// AS350 B2's flight manual's, no other having been found. The lists are ours, in the
// order EASA's evaluation report starts the engine (page 18), and are not a flight
// manual's.
import type { Checklist, Profile } from './retrofit/flight'

const FOOT = 0.3048, KNOT = 1852 / 3600
const COLD = -20 // C, below which 20 kt more come off
const never = (altitude: number, outside: number, at: number): number => Math.max(65, at - (3 * Math.max(0, altitude)) / (1000 * FOOT) - (outside < COLD ? 20 : 0))

const LISTS: readonly Checklist[] = [
  { name: 'Before starting engine', items: [['Seat belts', 'FASTENED'], ['Doors', 'LATCHED'], ['Fuel lever', 'FORWARD, GUARDED'], ['Rotor brake', 'RELEASED'], ['Twist grip', 'IDLE'], ['Collective', 'DOWN'], ['Hydraulic switch', 'ON, GUARDED'], ['Battery', 'ON'], ['Warning lights', 'TEST'], ['Fire warning', 'TEST'], ['Fuel quantity', 'CHECK']] },
  { name: 'Starting engine', items: [['Rotor area', 'CLEAR'], ['Anticollision light', 'ON'], ['Engine switch', 'ON'], ['T4', 'BELOW 760 C'], ['Oil pressure', 'RISING'], ['Generator', 'ON'], ['Avionics', 'ON'], ['Horn', 'ON'], ['Pitot heat', 'ON']] },
  { name: 'Hydraulic check', items: [['Hydraulic switch', 'OFF'], ['HYD2', 'FLASHING'], ['ACCU TST', 'PRESS'], ['Pedals', 'HEAVY'], ['Hydraulic switch', 'ON, GUARDED'], ['HYD2', 'OUT']] },
  { name: 'Before takeoff', items: [['Twist grip', 'FLIGHT'], ['Rotor', '386 RPM'], ['Warning lights', 'OUT'], ['Altimeter', 'SET'], ['Flight plan', 'CHECK'], ['Hover', 'CHECK POWER']] },
  { name: 'Before landing', items: [['Seat belts', 'FASTENED'], ['Wind', 'CHECK'], ['Landing area', 'CLEAR'], ['Landing light', 'AS NEEDED'], ['Power margin', 'CHECK']] },
  { name: 'Shutdown', items: [['Collective', 'DOWN'], ['Twist grip', 'IDLE'], ['Cool down', '30 SECONDS'], ['Engine switch', 'OFF'], ['Rotor brake', 'BELOW 170 RPM'], ['Avionics', 'OFF'], ['Generator', 'OFF'], ['Battery', 'OFF']] },
  { name: 'Engine failure', items: [['Collective', 'DOWN'], ['Speed', '65 KT'], ['Rotor', '320 TO 430 RPM'], ['Into wind', 'TURN'], ['Flare', 'AT 65 FT'], ['Collective', 'CUSHION']] },
  { name: 'Hydraulic failure', items: [['Speed', '40 TO 60 KT'], ['Movements', 'SMALL'], ['Landing', 'RUN ON, 10 KT']] },
  { name: 'Governor failure', items: [['Collective', 'SMOOTH'], ['Torque', 'HOLD WITHIN LIMITS'], ['Land', 'AS SOON AS POSSIBLE']] },
].map((l) => ({ name: l.name, items: l.items.map(([ask, answer]) => ({ ask, answer })) }))

export const H125: Profile = {
  name: 'H125', rotor: true,
  tape: {
    least: 20,
    // the red hatching stands from the speed the engine off allows
    marks: (altitude, outside) => { const on = never(altitude, outside, 155), off = never(altitude, outside, 125); return [{ from: 20, to: off, colour: 'green' }, { from: off, to: on, colour: 'yellow' }] },
    never: (altitude, outside) => never(altitude, outside, 155),
  },
  speeds: [{ name: 'Best climb', label: 'Y', speed: 65 }, { name: 'Autorotation', label: 'AR', speed: 65 }, { name: 'Cruise', label: 'C', speed: 127 }],
  glide: { ratio: 3.28, speed: 65 },
  fuel: { density: 787, capacity: 425, reserve: 20 * 60 },
  weight: { empty: 1303, most: 2370 },
  lists: LISTS,
}
export const gliding = (altitude: number, outside: number): number => never(altitude, outside, 125) * KNOT // m/s: the most without power

// The speeds never to be passed in standard air, kt, with power on and off: the speeds reference's (speeds.ts).
const still = (at: number) => (altitude: number): number => Math.round(never(altitude, 15 - 0.0065 * Math.max(0, altitude), at))
export const LIMITS = { on: still(155), off: still(125) }
