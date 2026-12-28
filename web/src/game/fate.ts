// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How a life ended, turned into the words the pilot reads. The engine already
// knew the cause - crash_ownship records it and the recording carries it as
// Fate - but the banner said CRASHED for everything except an ejection, so
// being shot down by a missile read as flying into the ground.
//
// A pure function in its own module because engine.ts cannot be imported by a
// test (Lingui macros, THREE), which is why the old expression was never
// covered. Returns a HUD_MESSAGES key and, when one is known, the callsign to
// interpolate - so the whole sentence is one translatable string and a
// translator can put the name wherever their language needs it.

import { DISABLED, SUNK } from './condition'

// The fates that mean another aircraft's weapons did this: a missile, a fuel
// fire that a hit started, a pilot killed at the controls, or a multiplayer
// death whose mechanism the wire does not carry. What killed you matters less
// on the banner than WHO - the weapon is in the recording either way.
const BATTLE = new Set(['missile', 'fire', 'pilot', 'battle'])

export interface Demise {
  text: string // a HUD_MESSAGES key
  callsign?: string // interpolated into it when the text takes one
}

export function demise(
  fate: string | undefined,
  callsign: string,
  ejected: boolean
): Demise {
  if (ejected) return { text: 'EJECTED' }
  // Let down whole by the aircraft's own parachute, its pilot aboard.
  if (fate === 'parachute') return { text: 'DOWN BY PARACHUTE' }
  // Its own rounds or missile, in a match or mission open to air-to-ground:
  // nobody's kill, and nobody to name.
  if (fate === 'self') return { text: 'DESTROYED BY YOUR OWN WEAPON' }
  // A pilotless wreck is nobody's: whoever flew it is not the other party. A
  // jet the fight was already killing that rams one is its damager's kill,
  // and the banner names him as any battle death's does.
  if (fate === 'wreck') {
    return callsign
      ? { text: 'DESTROYED BY {callsign}', callsign }
      : { text: 'COLLIDED WITH A WRECK' }
  }
  if (fate === 'midair') {
    return callsign
      ? { text: 'COLLIDED WITH {callsign}', callsign }
      : { text: 'COLLIDED' }
  }
  if (fate && BATTLE.has(fate)) {
    // No callsign is reachable in multiplayer: the server credits a kill to the
    // last player to damage you within a minute, so a fire that burns longer
    // than that is nobody's.
    return callsign
      ? { text: 'DESTROYED BY {callsign}', callsign }
      : { text: 'DESTROYED' }
  }
  // sea, building, post, island, probe, the landing verdict, and an
  // unset fate: flown into something.
  return { text: 'CRASHED' }
}

export interface Line {
  text: string // a HUD_MESSAGES key
  values?: Record<string, string> // interpolated into it
}

// The same event told to everyone else, for the comms log: "A destroyed B",
// "B crashed". The banner tells the pilot who ended THEIR life and is gone in
// three seconds; this is the third-person record that outlives it and answers
// "where did the bandit go" for anyone who missed the moment.
//
// A death nobody is credited with reads as a crash. In multiplayer that is what
// the wire says - the server credits the last player to damage the victim
// within a minute, and offers no cause when nobody qualifies - so the feed
// reports the credit rather than guessing at a mechanism it was not told.
// Returns null when the victim has no name, since " crashed" is worse than
// silence.
export function report(
  fate: string | undefined,
  killer: string,
  victim: string
): Line | null {
  if (!victim) return null
  if (fate === 'self')
    return { text: '{victim} was destroyed by their own weapon', values: { victim } }
  if (fate === 'parachute')
    return { text: '{victim} came down by parachute', values: { victim } }
  if (fate === 'wreck') {
    return killer
      ? { text: '{killer} destroyed {victim}', values: { killer, victim } }
      : { text: '{victim} collided with a wreck', values: { victim } }
  }
  if (fate === 'midair' && killer) {
    return {
      text: '{victim} collided with {other}',
      values: { victim, other: killer },
    }
  }
  if (killer && fate && BATTLE.has(fate)) {
    return { text: '{killer} destroyed {victim}', values: { killer, victim } }
  }
  return { text: '{victim} crashed', values: { victim } }
}

// The same for a ship as her condition changes: who sank her or put her out of
// action, or that it came of nobody's hit. Null for a change that is neither,
// one already told included.
export function wrecked(
  was: number,
  status: number,
  killer: string,
  victim: string
): Line | null {
  if (!victim) return null
  if (was < SUNK && status >= SUNK)
    return killer
      ? { text: '{killer} sank {victim}', values: { killer, victim } }
      : { text: '{victim} sank', values: { victim } }
  if (was < DISABLED && status === DISABLED)
    return killer
      ? {
          text: '{killer} put {victim} out of action',
          values: { killer, victim },
        }
      : { text: '{victim} is out of action', values: { victim } }
  return null
}

// How long a jet's fall stays the kill of whoever last damaged it: the server
// credits a death to the last player to damage the jet within the minute, the
// sea included (world/games/air credit).
export const CREDIT = 60

// The single-player bandit's fates read differently from the ownship's in two
// places. Its "verdict" is the battle model judging the airframe dead, which
// is the player's kill, where the ownship's is a wrecked landing. And a bandit
// the pilot damaged inside the credit window that then meets the sea, a
// building or a mast is his kill, as a match names it; damaged is the seconds
// since he last hurt it, negative or absent if he never has. A bandit downed by
// its own weapon is nobody's kill, whoever hurt it before. The fate itself
// stays the mechanism, for the recording.
export function opponent(
  fate: string | undefined,
  damaged?: number
): string | undefined {
  if (fate === 'verdict') return 'battle'
  if (recent(damaged) && fallen(fate)) return 'battle'
  return fate
}

// Whether a jet the other side last hurt this many seconds ago is still that
// side's kill: inside the minute a match's credit gives, negative or absent
// for never.
export function recent(damaged?: number): boolean {
  return damaged !== undefined && damaged >= 0 && damaged < CREDIT
}

// A death by falling, not by anyone's weapon or a collision: the sea, the
// ground, a building or mast, the crash probe, the landing verdict and an
// ejection. Only these does the credit turn into another's kill; a weapon's
// own fate names it already.
function fallen(fate: string | undefined): boolean {
  return (
    fate !== 'midair' &&
    fate !== 'wreck' &&
    fate !== 'self' &&
    !(fate && BATTLE.has(fate))
  )
}

// The ownship's fate as the banner and the comms log tell it. A fall someone
// is credited with is theirs, as a match's death event says "battle" for one:
// the pilot the bandit hurt inside the minute who then meets the sea was shot
// down, not crashed. The fate itself stays the mechanism, for the recording,
// beside the killer it carries.
export function told(
  fate: string | undefined,
  killer: string
): string | undefined {
  return fate && killer && fallen(fate) ? 'battle' : fate
}

// The name the comms log credits with the single-player bandit's death, for
// its recording to carry as Killer beside the mechanism its Fate keeps: the
// pilot's callsign wherever report() reads "{killer} destroyed {victim}",
// empty where it reads a crash or a collision.
export function credit(
  fate: string | undefined,
  damaged: number | undefined,
  callsign: string
): string {
  return report(opponent(fate, damaged), callsign, 'BANDIT')?.values?.killer
    ? callsign
    : ''
}
