// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// The canards on the client: the joints they drive, and a recording's surfaces
// and damage, with them and from before them. engine.ts is one closure, so its
// functions are lifted out of the source.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const lift = (name: string) => {
  const start = engine.indexOf(`\nfunction ${name}(`)
  expect(start, name).toBeGreaterThan(-1)
  const next = /\n(?:function|const|let|\/\/)/.exec(engine.slice(start + 1))
  return engine.slice(start, start + 1 + (next?.index ?? engine.length))
}
const STATE = { element: 0, gear_harm: 40, jam: 43, canard_jam: 60 }
const turn = Math.PI / 180

describe('the canards', () => {
  const drive = (surfaces: unknown, name: string) =>
    new Function('s', 'name', `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(b,Math.max(a,v))}}, _pose={ st:{}, s, x:{}, down:0, toe:0, hook:0, open:0, load:0 };
      ${lift('exterior_value')}
      return exterior_value(name,name);`)(surfaces, name)

  it('each turn their own joint', () => {
    const s = { canardL: 0.2, canardR: -0.3, stabL: 1, stabR: 1 }
    expect([drive(s, 'canard.left'), drive(s, 'canard.right')]).toEqual([0.2, -0.3])
  })
  it('stand level where a jet sends none', () => {
    expect([drive(null, 'canard.left'), drive({ stabL: 1 }, 'canard.right')]).toEqual([0, 0])
  })
})

describe('a recording', () => {
  const surfaces = (text: string) => new Function('p', `const D2R=Math.PI/180; ${lift('playback_surfaces')}
      return playback_surfaces(p);`)({ Surfaces: text })
  const damage = (values: number[], words: number[]) => new Function('p', 'words', 'STATE', `${lift('playback_damage')}
      return playback_damage(p,words);`)({ Damage: values.join('|') }, words, STATE)

  it('gives the canards back', () => {
    expect(surfaces('1|2|3|4|5|6|7|8|9|10|-11')).toMatchObject({ trailingL: 7 * turn, toe: 9 * turn, canardL: 10 * turn, canardR: -11 * turn })
  })
  it('from before the canards reads as it did, with them level', () => {
    expect(surfaces('1|2|3|4|5|6|7|8|9')).toMatchObject({ trailingL: 7 * turn, trailingR: 8 * turn, toe: 9 * turn, canardL: 0, canardR: 0 })
    expect(surfaces('1|2|3|4|5|6')).toMatchObject({ trailingL: 3 * turn, trailingR: 4 * turn, toe: undefined, canardL: 0, canardR: 0 })
    expect(surfaces('1|2|3|4|5|6|7|8|9|10')).toBeNull()
  })
  it('carries the canards\' jams behind the others', () => {
    const flown: number[] = new Array(70).fill(0)
    flown[STATE.element + 3] = 0.5; flown[STATE.gear_harm + 1] = 0.8; flown[STATE.jam + 7] = 0.2; flown[STATE.canard_jam] = 1; flown[STATE.canard_jam + 1] = 0.4
    const out = new Function('words', 'STATE', `${lift('damage_words')}
      return damage_words(words);`)(flown, STATE) as number[]
    expect(out.length).toBe(53)
    const back: number[] = new Array(70).fill(0)
    expect(damage(out, back)).toBe(true)
    expect(back).toEqual(flown)
  })
  it('from before the canards clears their jams', () => {
    const words: number[] = new Array(70).fill(1)
    expect(damage(new Array(51).fill(0), words)).toBe(true)
    expect([words[STATE.jam], words[STATE.canard_jam], words[STATE.canard_jam + 1]]).toEqual([0, 0, 0])
    expect(damage(new Array(52).fill(0), words)).toBe(false)
  })
})
