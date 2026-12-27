// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { Picture } from './radar'
import { ORDNANCE } from './stores'
import type { Contact } from './station'

// The ships a cockpit is told of (engine.ts station_ships, station_ship, station_select).
// engine.ts cannot be imported (WebGL at module scope), so the functions are lifted from
// its source and run against the radar's own picture of the sea.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start), end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const SHIPS = /const SHIPS="[^"]+";/.exec(source)?.[0] ?? 'throw new Error("SHIPS is not in engine.ts")'

type Told = { contacts: Contact[]; target: Contact | null }
interface Desk {
  told(contacts?: Partial<Contact>[]): Told
  choose(id: string): void
  select(weapon: string): void
  key(kinds: string[], entered: boolean): void // the weapon key, with these weapons aboard and A/G already entered or not
  picture: Picture
  nav: { designation: Record<string, unknown> | null }
  selected: () => string
}
// desk is a jet 1,000 m over the chart's middle flying north at 200 m/s, with two ships
// painted ahead: one 30 km north making 10 m/s east, one 40 km east.
function desk({ surface = true, silent = false, sea = 0 } = {}): Desk { // sea: how high the sea lies there on the chart's plane
  const picture = new Picture()
  while (picture.mode !== 'sea') picture.cycle()
  picture.bricks = [{ id: 'one', azimuth: 0, range: 30000, at: 0, x: 0, z: -30000 }, { id: 'two', azimuth: 1, range: 40000, at: 0, x: 40000, z: 0 }] as Picture['bricks']
  return new Function('picture', 'stores_ordnance', `
    const RADAR={ surface:${surface}, silent:()=>${silent}, picture }, ownship={ pos:{ x:0, y:1000, z:0 }, velx:0, vely:0, velz:-200, loadout:{} }, theatre={ charted:null }, HOME={ sea:()=>({ point:{ y:${sea} } }) }, nav={ designation:null, auto:true };
    const earth_placed=(r,x,y,z,out)=>Object.assign(out,{ x, y, z }), earth_vector=(r,v)=>v, map_fix=(x,z)=>({ x, z, elevation:0 }), CLASS={ yj83k:'ground', hammer:'ground', pl15:'radar' }, SURFACE=true, sms_delivery={ selected:'' }, delivery={ select:(state,lo,weapon)=>{ state.selected=weapon; }, weapons:()=>aboard }, loadout=()=>({}), set_master=(m)=>{ master=m; };
    let ddi_dirty=false, master='nav', aboard=[]; ${SHIPS}
    ${['ship_held', 'station_ships', 'station_ship', 'station_select', 'ship_search', 'ground_select'].map(lift).join('\n')}
    return { picture, nav, selected:()=>sms_delivery.selected, choose:station_ship, select:station_select, key:(kinds,entered)=>{ aboard=kinds; master=entered?'ag':'nav'; ground_select(); }, told:(contacts=[])=>{ const f={ contacts, target:contacts.find(c=>c.chosen)??null }; station_ships(f); return f; } };`)(picture, ORDNANCE) as Desk
}

describe('the ships a cockpit is told of', () => {
  it('are those the radar paints, where they lie, none of them the target until one is chosen', () => {
    const { contacts, target } = desk().told()
    expect(contacts.map((one) => [one.name, one.ship, one.kind, one.chosen, Math.round(one.north) + 0, Math.round(one.east) + 0, Math.round(one.range / 100)])).toEqual([['ship one', true, 'unknown', false, 30000, 0, 300], ['ship two', true, 'unknown', false, 0, 40000, 400]])
    expect(contacts[0].closure).toBeCloseTo(200, 0)
    expect(target).toBeNull()
  })
  it('lie on the sea, however far it is under the chart\'s plane', () => {
    const [one] = desk({ sea: -749 }).told().contacts
    expect(one.toward.y / -one.toward.z).toBeCloseTo(-1749 / 30000, 6)
    expect(one.range).toBeCloseTo(Math.hypot(30000, 1749), 3)
  })
  it('hold the one chosen as the target, in place of an aircraft, once and with her course', () => {
    const at = desk()
    at.choose('one')
    at.picture.track!.vx = 10
    const { contacts, target } = at.told([{ name: '7', chosen: true }])
    expect(contacts.map((one) => [one.name, one.chosen])).toEqual([['7', false], ['ship one', true], ['ship two', false]])
    expect(target).toMatchObject({ name: 'ship one', speed: 10, heading: Math.PI / 2 })
    expect(at.nav.designation).toEqual({ x: 0, z: -30000, elevation: 0, stage: 'tgt', sensor: 'radar' })
  })
  it('are none away from the sea, with the radar silent, or of one it does not hold', () => {
    for (const closed of [{ surface: false }, { silent: true }]) {
      const at = desk(closed)
      expect(at.told().contacts, JSON.stringify(closed)).toEqual([])
    }
    const quiet = desk({ silent: true }), at = desk()
    quiet.choose('one')
    at.choose('three')
    expect([quiet.picture.track, quiet.nav.designation, at.picture.track, at.nav.designation]).toEqual([null, null, null, null])
  })
  it('are looked for as the weapon key reaches an anti-ship missile, stepped to or selected already, and not for a bomb', () => {
    const mode = (kinds: string[], entered: boolean, already = '') => {
      const at = desk()
      if (already) at.select(already)
      while (at.picture.mode !== 'map') at.picture.cycle()
      at.key(kinds, entered)
      return [at.selected(), at.picture.mode]
    }
    expect(mode(['yj83k'], true)).toEqual(['yj83k', 'sea'])
    expect(mode(['yj83k'], false)).toEqual(['yj83k', 'sea'])
    expect(mode(['hammer', 'yj83k'], false, 'yj83k')).toEqual(['yj83k', 'sea']) // A/G entered on the missile selected there
    expect(mode(['yj83k', 'hammer'], true, 'yj83k')).toEqual(['hammer', 'map'])
  })
  it('are looked for as an anti-ship missile is chosen, and not for a bomb', () => {
    for (const [weapon, mode] of [['yj83k', 'sea'], ['hammer', 'map']] as const) {
      const at = desk()
      while (at.picture.mode !== 'map') at.picture.cycle()
      at.select(weapon)
      expect([at.selected(), at.picture.mode]).toEqual([weapon, mode])
    }
  })
})
