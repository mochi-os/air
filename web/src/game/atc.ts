// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Approach Power Compensator (#202): the carrier-landing autothrottle closes
// the alpha loop through the throttle, so the pilot flies glideslope and lineup
// with the stick alone. Engine-side: it modulates the throttle INPUT into the
// flight core, so the wasm ABI and multiplayer input protocol are untouched.
// Dependency-free so the law is unit testable.

// On-speed alpha in DEGREES (the airframe's Control.Onspeed): the F/A-18C's
// 8.1°, another jet's from its sheet (airframes.ts `approach`).
export const ATC_ONSPEED = 8.1

// Throttle authority: never below a spool floor, never past MIL — the real ATC
// does not command afterburner; a waveoff is the pilot slamming past it.
export const ATC_LEAST = 0.12
export const ATC_MOST = 1.0

// Law gains. The power carried integrates the alpha error (slow = high alpha =
// add power) and stays within the levers' own range; the levers stand off it by
// the error itself. Kept apart, because levers that were their own integrator
// lost at the idle stop what a fast jet's low alpha had taken off, and its alpha
// coming up to on-speed then ran them to MIL: the jet ballooned. The load factor
// above 1 g takes power off, which steadies the climb and sink that alpha alone
// does not show (NATOPS 2.1.2.1).
const GAIN_CARRIED = 0.16 // throttle/s per degree of alpha error
const GAIN_ERROR = 0.6 // throttle per degree of alpha error
const GAIN_LOAD = 0.6 // throttle/s per g
const LEVER = 6 // throttle/s: a spike (gust, catapult, state snap) must not slam the levers

// atc_step returns the next throttle command holding on-speed alpha, and the
// power carried with it. Alpha in degrees; load the load factor in the vertical
// plane, g (1 level, and in a level turn); throttle 0..1 (idle..MIL).
export function atc_step(
  throttle: number,
  carried: number,
  alpha: number,
  load: number,
  dt: number,
  onspeed = ATC_ONSPEED
): [throttle: number, carried: number] {
  const within = (value: number) =>
    Math.min(ATC_MOST, Math.max(ATC_LEAST, value))
  const error = alpha - onspeed
  const power = within(
    carried + (error * GAIN_CARRIED - (load - 1) * GAIN_LOAD) * dt
  )
  const travel = within(power + error * GAIN_ERROR) - throttle
  return [
    within(
      throttle + Math.max(-LEVER * dt, Math.min(LEVER * dt, travel))
    ),
    power,
  ]
}

// Cruise mode (NATOPS 2.1.2.2): with the FLAP switch at AUTO the same button
// holds the true airspeed of the moment of engagement. The throttle integrates
// again: the speed error commands a throttle rate and the acceleration damps it,
// over the same flight idle to MIL range.
const CRUISE_ERROR = 0.02 // throttle/s per knot below the engaged airspeed
const CRUISE_ACCEL = 0.08 // throttle/s per knot/s of acceleration

// cruise_step returns the next throttle command holding the engaged airspeed.
// speed and target in knots true, accel in knots/second; throttle 0..1 (idle..MIL).
export function cruise_step(
  throttle: number,
  speed: number,
  target: number,
  accel: number,
  dt: number
): number {
  const rate = Math.max(-20, Math.min(20, accel)) // a spike (a state snap, a catapult) must not slam the levers
  const command =
    throttle + ((target - speed) * CRUISE_ERROR - rate * CRUISE_ACCEL) * dt
  return Math.min(ATC_MOST, Math.max(ATC_LEAST, command))
}
