// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { aboard } from './airframes'
import { deck, SHIPS, team } from './fleet'
import { takes } from './kit'
import { placed } from './labels'

// How the engine keeps several ships at sea: which, whose the pilot is by, and
// where the full-screen map shows them. engine.ts cannot be imported (WebGL at
// module scope), so its functions are lifted from its text.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const found = new RegExp(`\\n((?:async )?function ${name}\\([\\s\\S]*?\\n)(?=\\S)`).exec(source)
  if (!found) throw new Error(`no function ${name} in engine.ts`)
  return found[1]
}
const line = (pattern: RegExp) => pattern.exec(source)![0]

interface Berth { SHIP: { key: string; carrier: string; side: string; short: string }; CARRIER: { x: number; z: number; deckY: number }; number: number; recording: unknown; carrier_rig: { visible: boolean } }
const berth = (key: string, x = 0, z = 0): Berth => {
  const entry = SHIPS.find((v) => v.key === key)!
  return { SHIP: { key, carrier: entry.carrier ?? '', side: entry.side, short: entry.short, ...(entry.carrier ? {} : key === 'wales' ? { takeoff: {} } : { landing: { wires: [{}] } }) }, CARRIER: { x, z, deckY: 20 }, number: -1, recording: {}, carrier_rig: { visible: true } }
}

describe('the ships put to sea', () => {
  const set = (keys: string[], aircraft: string, missing: string[] = [], flight: { ship?: string; start?: string; task?: string; multiplayer?: boolean; playback?: boolean } = {}) => new Function('berths', 'keys', 'FLEET', 'ship_deck', 'aircraft', 'start_aboard', 'flight', `
    const MULTIPLAYER=!!flight.multiplayer, playback=flight.playback?{}:null, cfg=flight;
    let sailing=[], home=null, hand=null, carrier_rig=null; const loaded=[];
    const berth=(key)=>berths.get(key)||null, own_aircraft=()=>aircraft, ship_take=(b)=>{ hand=b; carrier_rig=b.carrier_rig; }, ship_load=()=>loaded.push(home.SHIP.key);
    const WAKE_SHIPS=10, WAKE_ROW=1, WAKE_TRAIL=1, wake_picture=(w,h)=>({ image:{ height:h }, dispose(){} }), ocean_mat={ uniforms:{ u_wake_ships:{ value:3 }, u_wakes:{ value:wake_picture(1,1) }, u_trail:{ value:wake_picture(1,1) } } };
    const tanker_starts=(start)=>start;
    ${line(/\nfunction mission_start\(\)[^\n]*/)} ${line(/\nfunction ship_chosen\(\)[^\n]*/)}
    ${lift('ships_set')} ships_set(keys);
    return { sailing:sailing.map(b=>[b.SHIP.key,b.number]), home:home.SHIP.key, hand:hand.SHIP.key, loaded, shown:carrier_rig.visible, rows:ocean_mat.uniforms.u_wakes.value.image.height };`)(
    new Map(SHIPS.filter((v) => !missing.includes(v.key)).map((v) => [v.key, berth(v.key)])), keys, SHIPS, deck, aircraft, aboard, flight) as { sailing: [string, number][]; home: string; hand: string; loaded: string[]; shown: boolean; rows: number }

  it("keep the core's numbers, give the pilot his own carrier, and lay a row of wake for each", () => {
    const all = ['ford', 'stevens', 'fujian', 'zhuhai']
    expect(set(all, 'j15t')).toEqual({ sailing: [['ford', 0], ['stevens', 1], ['fujian', 2], ['zhuhai', 3]], home: 'fujian', hand: 'fujian', loaded: ['fujian'], shown: true, rows: 4 })
    expect(set(all, 'fa18c').home).toBe('ford')
  })
  it('take the carrier the pilot chose for his own on a start aboard her, and on no other flight', () => {
    const all = ['ford', 'wales', 'fujian']
    const own = (flight: Parameters<typeof set>[3], aircraft = 'f35b') => set(all, aircraft, [], flight).home
    for (const start of ['carrier', 'deck']) expect([own({ ship: 'ford', start }), own({ ship: 'wales', start }), own({ start })], start).toEqual(['ford', 'wales', 'wales'])
    for (const flight of [{ start: 'runway' }, { start: 'air' }, { start: 'carrier', task: 'joust' }, { start: 'carrier', multiplayer: true }, { start: 'carrier', playback: true }])
      expect(own({ ship: 'ford', ...flight }), JSON.stringify(flight)).toBe('wales')
    expect(own({ ship: 'wales', start: 'carrier' }, 'fa18c')).toBe('ford')
    expect(set(all, 'f35b', [], { ship: 'ford', start: 'carrier' })).toMatchObject({ hand: 'ford', loaded: ['ford'], shown: true })
  })
  it('leave a ship this build has no model of undrawn, her number kept for her', () => {
    expect(set(['ford', 'stevens', 'fujian'], 'fa18c', ['stevens']).sailing).toEqual([['ford', 0], ['fujian', 2]])
    expect(set(['ford', 'fujian'], 'j15t', ['fujian']).home).toBe('ford') // nothing to start from but the Ford
  })
  it("are a match's as the server sends them, and single player's by its task", () => {
    const layout = (o: { multiplayer?: boolean; sent?: object; task?: string; developer?: boolean; search?: string }) =>
      new Function('o', `const MULTIPLAYER=!!o.multiplayer, net={ welcome:{ spawn:{ ships:o.sent } } }, cfg={ task:o.task??"free" }, DEV_MODE=!!o.developer, window={ location:{ search:o.search??"" } };
        ${lift('ships_layout')} return ships_layout();`)(o)
    expect(layout({ multiplayer: true, sent: { layout: 'match', developer: true } })).toEqual(['match', true])
    expect(layout({ multiplayer: true })).toEqual(['match', false])
    expect(layout({ task: 'joust' })).toEqual(['match', false])
    expect(layout({ task: 'free', developer: true })).toEqual(['free', true])
    expect(layout({ task: 'recovery', developer: true, search: '?ships=released' })).toEqual(['free', false])
  })
})

describe('the ship a pilot is by', () => {
  const NM = 1852
  // near flies past the ships from one place to the next and gives the ship in hand at each
  const near = (places: { x: number; ship?: number }[], hook = true, own = 'ford', shut = '') => {
    const ships = [berth('ford', 0), berth('stevens', 3000), berth('fujian', 60 * NM), berth('wales', -20 * NM)].map((b) => ({ ...b, shut: b.SHIP.key === shut }))
    ships.forEach((b, i) => (b.number = i))
    return new Function('sailing', 'places', 'hook', 'own', 'ship_takes', `
      let last_out=[-1], playback=null, marshal={}, hand=null, passes=0; const STATE={ ship:0 }, ownship={ pos:{ x:0, z:0 }, waving:true, groove:true };
      const home=sailing.find(b=>b.SHIP.key===own), own_aircraft=()=>"", airframe=()=>({ carrier:hook }), ship_take=(b)=>{ hand=b; }; hand=home;
      ${line(/\nconst HAIL=[^\n]*/)}
      ${lift('ship_near')}
      return places.map(p=>{ ownship.pos.x=p.x; last_out=[p.ship??-1]; ship_near(); return hand.SHIP.key; });`)(ships, places, hook, own, takes) as string[]
  }
  it('is his own until he comes within ten miles of another he can land on, and again once he has left her', () => {
    expect(near([{ x: 0 }, { x: 45 * NM }, { x: 51 * NM }, { x: 60 * NM }, { x: 49 * NM }, { x: 47 * NM }])).toEqual(['ford', 'ford', 'fujian', 'fujian', 'fujian', 'ford'])
  })
  it('is never a destroyer, nor a deck his jet cannot land on', () => {
    expect(near([{ x: 3000 }, { x: 3000, ship: 1 }])).toEqual(['ford', 'ford'])
    expect(near([{ x: -20 * NM }])).toEqual(['ford']) // the Prince of Wales, without wires
    expect(near([{ x: -20 * NM }], false)).toEqual(['wales'])
  })
  it('is not another whose deck is shut by what has hit her', () => {
    expect(near([{ x: 60 * NM }], true, 'ford', 'fujian')).toEqual(['ford'])
    expect(near([{ x: 60 * NM }], true, 'ford', 'wales')).toEqual(['fujian'])
  })
  it('is the one whose deck the core has him on, whatever the distances', () => {
    expect(near([{ x: 0, ship: 2 }, { x: 0 }])).toEqual(['fujian', 'ford'])
  })
})

describe("a ski-jump's ramp", () => {
  const profile = [[70, 0], [80, 0.1], [100, 1], [130, 6]]
  const rise = (fa: number, lat: number, ramp: object | undefined = { lane: [-16, -3], profile }) =>
    new Function('SHIP', `${lift('ramp_rise')} return ramp_rise(${fa},${lat});`)({ ramp }) as number
  it('stands over the deck by its profile inside its lane, and nowhere else', () => {
    expect([70, 75, 80, 90, 130].map((fa) => rise(fa, -9))).toEqual([0, 0.05, 0.1, 0.55, 6].map((v) => expect.closeTo(v, 9)))
    expect([rise(69, -9), rise(131, -9), rise(100, -16.1), rise(100, -2.9)]).toEqual([0, 0, 0, 0])
    expect([rise(100, -16), rise(100, -3)]).toEqual([1, 1])
  })
  it('is none on a flat deck', () => {
    expect(new Function('SHIP', `${lift('ramp_rise')} return ramp_rise(100,-9);`)({})).toBe(0)
  })
})

describe('the ships on the full-screen map', () => {
  // the ships' part of draw_map, over a map of so many pixels a metre
  const part = /\n\tconst teams=MULTIPLAYER[\s\S]*?(?=\n\t\/\/ contacts:)/.exec(source)![0]
  const drawn = (scale: number, mode = '', multiplayer = false, harm: Record<string, object> = {}) => {
    const ships = [berth('ford', 0), berth('stevens', 3000), berth('fujian', 60000), berth('zhuhai', 63000)].map((b) => ({ ...b, ...harm[b.SHIP.key] }))
    return new Function('sailing', 'ship_team', 's', 'names_placed', `const drawn=[], names=[], faint=[], MULTIPLAYER=${multiplayer}, net={ welcome:{ spawn:{ mode:${JSON.stringify(mode)} } } };
      const mctx={ fillStyle:"", measureText(text){ return { width:6*text.length }; }, fillRect(x,y,w){ drawn.push([x+w/2,w,this.fillStyle]); }, fillText(text){ names.push(text); faint.push(this.globalAlpha); } }, engine=(p)=>({ x:p.x*s, y:p.z*s, seen:p.x<70000 });
      ${part} return { marks:drawn, names, faint, after:mctx.globalAlpha };`)(ships, team, scale, placed) as { marks: [number, number, string][]; names: string[]; faint: number[]; after: number }
  }
  it('are all there and named, a carrier large and a destroyer smaller, whose name is left out only where it cannot stand clear', () => {
    const far = drawn(0.001)
    expect(far.marks.map(([x, w]) => [Math.round(x), w])).toEqual([[3, 6], [63, 6], [0, 10], [60, 10]]) // the carriers over their escorts
    expect(far.names).toEqual(['Ted Stevens', 'Zhuhai', 'Ford', 'Fujian'])
    expect(drawn(0).names).toEqual(['Ted Stevens', 'Zhuhai', 'Ford', 'Fujian'])
    expect(drawn(0.03).names).toEqual(['Ted Stevens', 'Zhuhai', 'Ford', 'Fujian'])
  })
  it('leave the map when lost, and stay on it dimmed when out of action', () => {
    const d = drawn(0.03, '', false, { stevens: { lost: true }, fujian: { out: true } })
    expect(d.names).toEqual(['Zhuhai', 'Ford', 'Fujian'])
    expect(d.faint).toEqual([1, 1, 0.4])
    expect(d.after).toBe(1) // what is drawn after them is not dimmed
  })
  it("wear their team's colour in a team match, and one colour otherwise", () => {
    const ink = (d: ReturnType<typeof drawn>) => d.marks.map(([, , colour]) => colour)
    expect(ink(drawn(0.001))).toEqual(Array(4).fill('#ffd27a'))
    expect(ink(drawn(0.001, 'ffa', true))).toEqual(Array(4).fill('#ffd27a'))
    expect(ink(drawn(0.001, 'teams', true))).toEqual(['#ff5a48', '#5a86ff', '#ff5a48', '#5a86ff'])
  })
})

describe('the ships in the engine', () => {
  it('are mustered as a mission starts, and put where a recording has them for a replay', () => {
    expect(lift('start_mission')).toContain('if(!playback) ships_muster();')
    expect(lift('playback_arm')).toMatch(/\n\tships_recorded\(\); \}/)
  })
  it('leave nothing hidden behind a name of its own: no function binds one the ships are kept under', () => {
    // hsi_chart once called the chart's own place `home`, and read the pilot's carrier off it
    const shadowed = [...source.matchAll(/\n(?:async )?function ([a-z_]+)\([\s\S]*?\n(?=\S)/g)].filter(([text]) => {
      const bound = /(?:const|let|var|,) ?(home|hand|sailing)=/.exec(text)?.[1]
      return bound && new RegExp(`\\b${bound}\\.(SHIP|CARRIER|carrier_|number|recording|find|filter)`).test(text)
    })
    expect(shadowed.map(([, name]) => name)).toEqual([])
  })
})
