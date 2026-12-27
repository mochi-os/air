// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { credit, demise, opponent, recent, report, told, wrecked } from './fate'

// Reported from live testing: shot down twice by the bandit's missiles, nowhere
// near the ground, and the banner read CRASHED both times. The engine knew - it
// records the cause and writes it to the recording - and then showed the pilot
// the one word that contradicted it.
describe('demise', () => {
  it('names the killer for every battle-damage death', () => {
    for (const fate of ['missile', 'fire', 'pilot', 'battle']) {
      expect(demise(fate, 'BANDIT', false)).toEqual({
        text: 'DESTROYED BY {callsign}',
        callsign: 'BANDIT',
      })
    }
  })

  // A wreck's pilot is gone, and he is never the other party: the name the
  // banner is given for a wreck is the damager the server credits with a jet
  // already alight, or with its pilot dead, that rammed one.
  it('names nobody for a wreck itself, and the damager credited with a jet the fight was killing', () => {
    expect(demise('wreck', '', false)).toEqual({ text: 'COLLIDED WITH A WRECK' })
    expect(demise('wreck', 'BANDIT', false)).toEqual({ text: 'DESTROYED BY {callsign}', callsign: 'BANDIT' })
    expect(demise('wreck', '', true)).toEqual({ text: 'EJECTED' })
  })

  it('names the other aircraft in a midair', () => {
    expect(demise('midair', 'BANDIT', false)).toEqual({
      text: 'COLLIDED WITH {callsign}',
      callsign: 'BANDIT',
    })
  })

  it('still says what happened when nobody is credited', () => {
    // Multiplayer: the server credits a kill to the last player to damage you
    // within a minute, so a longer fire is nobody's. The banner must not read
    // "DESTROYED BY " with an empty name.
    expect(demise('fire', '', false)).toEqual({ text: 'DESTROYED' })
    expect(demise('battle', '', false)).toEqual({ text: 'DESTROYED' })
    expect(demise('midair', '', false)).toEqual({ text: 'COLLIDED' })
  })

  it('calls flying into something a crash, killer or not', () => {
    for (const fate of [
      'sea',
      'building',
      'post',
      'island',
      'probe',
      'verdict',
      'nonesuch',
    ]) {
      expect(demise(fate, 'BANDIT', false)).toEqual({ text: 'CRASHED' })
    }
  })

  it('treats an unset fate as a crash rather than inventing a killer', () => {
    expect(demise(undefined, 'BANDIT', false)).toEqual({ text: 'CRASHED' })
  })

  it('reports an ejection as an ejection whatever ended the jet', () => {
    // The seat fires before the airframe is gone, so a fate is usually set too.
    for (const fate of ['missile', 'sea', 'midair', undefined]) {
      expect(demise(fate, 'BANDIT', true)).toEqual({ text: 'EJECTED' })
    }
  })
})

// The comms-log feed. The "KILL" banner is easy to miss when busy, and then
// nothing on screen says where the bandit went; these lines merge into the chat
// log and outlive it.
describe('report', () => {
  it('names both aircraft when someone is credited', () => {
    expect(report('battle', 'NUMAN', 'CHRIS')).toEqual({
      text: '{killer} destroyed {victim}',
      values: { killer: 'NUMAN', victim: 'CHRIS' },
    })
  })

  it('accepts every battle fate the banner does', () => {
    for (const fate of ['missile', 'fire', 'pilot', 'battle']) {
      expect(report(fate, 'NUMAN', 'CHRIS')?.text).toBe(
        '{killer} destroyed {victim}'
      )
    }
  })

  it('reports an uncredited death as a crash', () => {
    // Multiplayer: the server credits the last player to damage the victim
    // within a minute and says nothing when nobody qualifies. Naming a killer
    // there would be an invention.
    expect(report('battle', '', 'CHRIS')).toEqual({
      text: '{victim} crashed',
      values: { victim: 'CHRIS' },
    })
  })

  it('calls flying into something a crash even when someone shot at you', () => {
    for (const fate of [
      'sea',
      'building',
      'post',
      'island',
      'probe',
      'verdict',
    ]) {
      expect(report(fate, 'NUMAN', 'CHRIS')).toEqual({
        text: '{victim} crashed',
        values: { victim: 'CHRIS' },
      })
    }
  })

  it('names both jets in a midair', () => {
    expect(report('midair', 'BANDIT', 'CHRIS')).toEqual({
      text: '{victim} collided with {other}',
      values: { victim: 'CHRIS', other: 'BANDIT' },
    })
  })

  it('reports a collision with a wreck, naming the credited damager as the killer', () => {
    expect(report('wreck', '', 'CHRIS')).toEqual({
      text: '{victim} collided with a wreck',
      values: { victim: 'CHRIS' },
    })
    expect(report('wreck', 'BANDIT', 'CHRIS')).toEqual({
      text: '{killer} destroyed {victim}',
      values: { killer: 'BANDIT', victim: 'CHRIS' },
    })
    expect(report('wreck', '', '')).toBeNull()
  })

  it('words every line in the catalogue the canvas translates with', () => {
    const canvas = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')
    for (const text of [demise('wreck', '', false).text, report('wreck', '', 'CHRIS')!.text])
      expect(canvas, text).toContain(`'${text}': msg`)
  })

  it('says nothing at all when the victim has no name', () => {
    // A roster entry that has not arrived must not print " crashed".
    expect(report('battle', 'NUMAN', '')).toBeNull()
    expect(report('sea', '', '')).toBeNull()
  })
})

describe('wrecked', () => {
  it('names who sank a ship or put her out of action, or nobody, and says nothing of any other change', () => {
    const says = (was: number, status: number, killer = 'Ann') => wrecked(was, status, killer, 'Ford')
    expect(says(0, 1)).toEqual({ text: '{killer} put {victim} out of action', values: { killer: 'Ann', victim: 'Ford' } })
    expect(says(0, 1, '')).toEqual({ text: '{victim} is out of action', values: { victim: 'Ford' } })
    for (const was of [0, 1]) {
      for (const status of [2, 3]) {
        expect(says(was, status)?.text).toBe('{killer} sank {victim}')
        expect(says(was, status, '')?.text).toBe('{victim} sank')
      }
    }
    for (const [was, status] of [[0, 0], [1, 1], [2, 2], [2, 3], [3, 3]]) expect(says(was, status)).toBeNull()
    expect(wrecked(0, 2, 'Ann', '')).toBeNull()
  })
  it('says only what the catalogue has words for', () => {
    const catalogue = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')
    for (const killer of ['Ann', '']) for (const status of [1, 2]) expect(catalogue).toContain(`'${wrecked(0, status, killer, 'Ford')!.text}': msg(`)
  })
})

describe('opponent', () => {
  it('reads the bandit verdict as the kill it is', () => {
    // The same token on the ownship is a wrecked landing, and stays a crash.
    expect(report(opponent('verdict'), 'CHRIS', 'BANDIT')?.text).toBe(
      '{killer} destroyed {victim}'
    )
    expect(report('verdict', 'CHRIS', 'CHRIS')?.text).toBe('{victim} crashed')
  })

  it('leaves every other fate alone', () => {
    for (const fate of [
      'sea',
      'building',
      'post',
      'island',
      'fire',
      'midair',
      undefined,
    ]) {
      expect(opponent(fate)).toBe(fate)
      expect(opponent(fate, -1), 'never damaged').toBe(fate)
    }
  })

  it('credits the pilot with a bandit he shot up that then meets the sea, inside the minute a match gives', () => {
    // A bandit his gun leaves uncontrollable can fall for most of a minute
    // before the sea takes it, and the fall is still his kill.
    for (const fate of ['sea', 'ground', 'building', 'post', 'island']) {
      expect(report(opponent(fate, 43.5), 'CHRIS', 'BANDIT')?.text, fate).toBe(
        '{killer} destroyed {victim}'
      )
      expect(opponent(fate, 0), fate).toBe('battle')
      expect(opponent(fate, 60), `${fate}: a minute on, the sea's own`).toBe(fate)
      expect(opponent(fate), `${fate}: never damaged`).toBe(fate)
    }
    for (const fate of ['fire', 'pilot', 'missile', 'midair', 'wreck'])
      expect(opponent(fate, 5), `${fate} names itself`).toBe(fate)
  })
})

// The comms log credited the pilot with a bandit he shot up that then fell
// into the sea, but its recording kept only Fate=sea, so a debrief read
// "flew into the sea" for his kill. The recording now carries the name the
// log gave, by the same rule.
describe('credit', () => {
  it('names the pilot exactly where the comms log does', () => {
    const fates = ['sea', 'ground', 'building', 'post', 'island', 'fire', 'pilot', 'missile', 'verdict', 'midair', 'wreck', undefined]
    for (const fate of fates)
      for (const damaged of [undefined, -1, 0, 14.7, 59.9, 60, 300]) {
        const credited = report(opponent(fate, damaged), 'CHRIS', 'BANDIT')?.text === '{killer} destroyed {victim}'
        expect(credit(fate, damaged, 'CHRIS'), `${fate} ${damaged}`).toBe(credited ? 'CHRIS' : '')
      }
  })

  it('credits the sea inside the minute and no later', () => {
    expect(credit('sea', 14.7, 'Little Nellie')).toBe('Little Nellie')
    expect(credit('sea', 60, 'Little Nellie')).toBe('')
    expect(credit('sea', -1, 'Little Nellie')).toBe('')
    expect(credit('pilot', -1, 'Little Nellie')).toBe('Little Nellie')
    expect(credit('midair', 5, 'Little Nellie')).toBe('')
  })

  it('of a ship whose guns hurt the bandit last is hers, and no kill of the pilot', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const start = engine.indexOf('\nfunction bandit_decide(')
    const decide = engine.slice(start, engine.indexOf('\n// own_hunter', start))
    const run = (shot: number, why: string) =>
      new Function(
        'credit',
        `let sim_time = 100, crash_t = 0, traded = false, own_kills = 0
         const CREDIT = 60, BANDIT = 'Bandit', cfg = { callsign: 'Ace' }, told = []
         const bandit = { harm: { shot: ${shot}, shooter: 131, damaged: ${shot} } }
         const recent = (age) => age >= 0 && age < CREDIT, ship_called = (n) => (n === 131 ? 'HMS Prince of Wales' : '')
         const feed = (weapon, killer) => told.push(killer), opponent = () => 'fire', notice = (s) => told.push(s), translate = (s) => s
         ${decide}
         bandit_decide(${JSON.stringify(why)})
         return [bandit.killer, own_kills, ...told]`
      )(credit)
    expect(run(2, 'pilot')).toEqual(['HMS Prince of Wales', 0, 'HMS Prince of Wales'])
    expect(run(-1, 'pilot')).toEqual(['Ace', 1, 'Ace', 'KILL'])
  })

  it('is what the bandit recording carries, set wherever its fate is', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    expect(engine).toMatch(/function bandit_decide\(why\)\{[^\n]*\n\tconst self=[^\n]*\n\tbandit\.fate=[^\n]*\n\tconst ship=[^\n]*\n\tbandit\.killer=ship\|\|credit\(bandit\.fate,bandit\.harm\?\.damaged,/)
    expect(engine).toMatch(/function bandit_destroy\(why\)\{ bandit_decide\(why\);/)
    expect(engine).toMatch(/\n\tif\(h\.killed\) bandit_decide\("pilot"\);/)
    expect(engine).toMatch(/bandit\.fate=undefined;[^\n]*bandit\.killer=undefined;/)
    expect(engine).toMatch(/fate:bandit\.fate,intact:!bandit\.fated,\.\.\.\(bandit\.killer\?\{killer:bandit\.killer\}:\{\}\)/)
  })
})

// An ejection was recorded as Fate=pilot, so the debrief and the game-over
// panel read a pilot who punched out as a pilot killed: the seat names its own
// fate, which the recording and the panel carry.
describe('the ejection', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const canvas = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')
  it('ends the life with the fate "eject"', () => {
    const branch = /else if\(ch===key_of\("eject"\)[\s\S]*?crash_ownship\(([^)]*)\); \}/.exec(engine)
    expect(branch?.[1]).toBe('"eject",""') // a match's ends at the server's kill, whose eject event gives the fate (net_event)
  })
  it('reads as Ejected on the game-over panel', () => {
    expect(canvas).toMatch(/over\.fate === 'eject' \? \(\s*<Trans>Ejected<\/Trans>/)
  })
})

// In a match or mission open to air-to-ground a jet's own rounds and missile
// bursts can down it: nobody's kill, and nobody's name on the banner.
describe('death by your own weapon', () => {
  const canvas = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')

  it('names nobody, whoever else the engine has to hand', () => {
    expect(demise('self', 'BANDIT', false)).toEqual({ text: 'DESTROYED BY YOUR OWN WEAPON' })
    expect(demise('self', '', true)).toEqual({ text: 'EJECTED' })
  })

  it('reads in the comms log as its own line, crediting nobody', () => {
    expect(report('self', 'BANDIT', 'CHRIS')).toEqual({
      text: '{victim} was destroyed by their own weapon',
      values: { victim: 'CHRIS' },
    })
  })

  it("is not the pilot's kill even inside the minute after he hurt the bandit", () => {
    expect(opponent('self', 5)).toBe('self')
    expect(credit('self', 5, 'CHRIS')).toBe('')
  })

  it('is worded in the catalogue the canvas translates with', () => {
    for (const text of [demise('self', '', false).text, report('self', '', 'CHRIS')!.text])
      expect(canvas, text).toContain(`'${text}': msg`)
  })

  it('reads as its own end on the game-over panel, as a missile does', () => {
    expect(canvas).toMatch(/over\.fate === 'self' \? \(\s*<Trans>Destroyed by your own weapon<\/Trans>/)
    expect(canvas).toMatch(/over\.fate === 'battle' \|\| over\.fate === 'missile' \? \(\s*<Trans>Shot down<\/Trans>/) // battle: a ship's shell
  })
})

// #576: a pilot the bandit shot up who then met the sea was recorded and
// announced with no killer, though a match credits the last player to damage a
// jet inside the minute whatever ended it. The engine names the bandit from the
// battle model's clock, and the banner and comms log read the fall through
// told(), as a match's death event says "battle".
describe('a fall the bandit is credited with', () => {
  it('reads as shot down when someone is named, and as a crash when nobody is', () => {
    for (const fate of ['sea', 'building', 'post', 'island', 'probe', 'verdict']) {
      expect(demise(told(fate, 'BANDIT'), 'BANDIT', false), fate).toEqual({
        text: 'DESTROYED BY {callsign}',
        callsign: 'BANDIT',
      })
      expect(report(told(fate, 'BANDIT'), 'BANDIT', 'CHRIS')?.text, fate).toBe('{killer} destroyed {victim}')
      expect(told(fate, ''), `${fate}: nobody credited`).toBe(fate)
      expect(demise(told(fate, ''), '', false), fate).toEqual({ text: 'CRASHED' })
    }
  })

  it('leaves a weapon, a collision and its own weapon naming themselves', () => {
    for (const fate of ['missile', 'fire', 'pilot', 'battle', 'midair', 'wreck', 'self'])
      expect(told(fate, 'BANDIT'), fate).toBe(fate)
    expect(told(undefined, 'BANDIT')).toBe(undefined)
  })

  it('keeps an ejection an ejection on the banner', () => {
    expect(demise(told('eject', 'BANDIT'), 'BANDIT', true)).toEqual({ text: 'EJECTED' })
  })

  it('lasts the minute a match gives', () => {
    expect(recent(0)).toBe(true)
    expect(recent(59.9)).toBe(true)
    expect(recent(60)).toBe(false)
    expect(recent(-1)).toBe(false)
    expect(recent(undefined)).toBe(false)
  })
})
