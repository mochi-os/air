// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { quiet, read, told } from './arms'

// What the pilot's warning receiver is given of the ships' radars, and the ships of his
// (engine.ts ship_radars, ships_standing). engine.ts cannot be imported (WebGL at module scope).
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const lift = (name: string): string => {
  const start = source.indexOf(`\nfunction ${name}(`)
  if (start < 0) throw new Error(`${name} is not in engine.ts`)
  const rest = source.slice(start + 1)
  const end = /\n(?=\S)/.exec(rest)
  return end ? rest.slice(0, end.index + 1) : rest
}

// fleet is two ships at sea, the first with her radars told of as given, and the pilot's jet in the air or on a deck
const fleet = (radar: unknown[] | null, o: { multiplayer?: boolean; under?: boolean; aboard?: number } = {}) => {
  const battery = quiet()
  if (radar) told(battery, read({ ship: 4, radar })!, 0)
  return new Function(
    'battery',
    `const MULTIPLAYER=${!!o.multiplayer}, net=MULTIPLAYER?{ slot:3 }:null, ship_batteries=new Map([[4,battery]]), ownship={ pos:{ x:0, z:0 } };
     const sailing=[{ number:4, key:"burke", x:100, z:200, under:${!!o.under} },{ number:5, key:"ford", x:300, z:400 }];
     let hand, SHIP, CARRIER; const ships_each=(f)=>{ for(const b of sailing){ hand=b; SHIP={ key:b.key }; CARRIER={ x:b.x, z:b.z }; f(b); } };
     const aboard=()=>${o.aboard !== undefined}, ship_under=()=>sailing[${o.aboard ?? 0}];
     ${['ship_radars', 'ship_signal', 'ship_quarry'].map(lift).join('\n')}
     return ship_radars();`
  )(battery)
}

describe('the ships\' radars', () => {
  it('are given to the warning receiver from where each ship is, once they have been told of', () => {
    expect(fleet([1, 1, [], [], 0])).toEqual([{ id: 'ship:burke', x: 100, z: 200, searching: true, locked: false }])
    expect(fleet(null)).toEqual([])
  })
  it('are locked on the pilot by his number: 0 alone, his slot in a match', () => {
    const locked = (followed: number[], multiplayer: boolean) => fleet([1, 0, followed, [], 0], { multiplayer })[0].locked
    expect([locked([0], false), locked([1], false), locked([3], true), locked([0], true)]).toEqual([true, false, true, false])
  })
  it('are not heard from a ship gone under, nor from the deck the jet stands on, but are from the next ship\'s', () => {
    expect(fleet([1, 1, [], [], 0], { under: true })).toEqual([])
    expect(fleet([1, 1, [], [], 0], { aboard: 0 })).toEqual([])
    expect(fleet([1, 1, [], [], 0], { aboard: 1 })).toHaveLength(1)
  })
  it('reach the receiver each step, and a cockpit as no aircraft\'s', () => {
    expect(lift('rwr_step')).toContain('emitters.push(...ships_heard({ x:ownship.pos.x, y:theatre.frame.altitude(ownship.pos), z:ownship.pos.z },ship_radars()));')
    expect(source).toContain('airborne:c.symbol!==RWR_SHIP,')
  })
})

describe('the jets\' radars', () => {
  it('are told to the ships: the pilot\'s and the bandit\'s', () => {
    const standing = (emitter: number, bandit: number) =>
      new Function(`const cfg={ task:"joust" }, weapons_hold=false, jammer_loud=()=>false, bandit={}, RADAR={ emitter:()=>${emitter} }, bandit_emitter=${bandit};
        ${lift('ships_standing')} return ships_standing(true);`)()
    expect(standing(1, 0)).toEqual({ war: true, flying: true, loud: false, answered: false, radar: true, hunted: false })
    expect(standing(0, 2)).toMatchObject({ radar: false, hunted: true })
  })
})
