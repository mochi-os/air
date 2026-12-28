// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { SR22 } from '../cirrus'
import { destination, type Place } from '../earth'
import { type Airport, Database } from '../garmin/database'
import midway from '../garmin/midway.json'
import * as plans from '../garmin/plan'
import { read } from '../garmin/records'
import { bar, desk, down, draw, layout, move, strike, up, work } from './controller'
import { SCREENS } from './desk'
import { D, FOOT, MILE } from './paint'
import { draw as show, kit, type Kit } from './pane'
import { flight, make, paper, see, touch } from './testing'
import { again, furthest, HIGH, type Layout, named, SCREEN, top, type Widget } from './touch'
import { begin, direct, edit, step, type Unit, type World } from './unit'

const FIELD: Place = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }
const database = new Database(read(midway))
const world = async (): Promise<World> => { await database.load(FIELD); return { database, relief: null, variation: () => 10 * D } }
// a flight under way to Midway, twenty miles out, with traffic about and an approach loaded
function away(w: World): Unit {
  const place = { ...destination(FIELD, 200 * D, 20 * MILE), altitude: 3000 * FOOT }, airport = w.database!.within(FIELD, MILE, ['airport'])[0].record as Airport
  const f = flight({ place, pressure: place.altitude, setting: 101325, heading: 20 * D, track: 20 * D, others: [{ identifier: 'N1', place: { ...destination(place, 1, 4 * MILE), altitude: place.altitude }, altitude: true, track: 1, speed: 60, climb: 0 }] })
  const u = begin(SR22, f, 'M-OCHI', w), way = airport.procedures.find((p) => p.name === 'RNAV (GPS) RWY 6')!
  edit(u, plans.load(plans.arrive(plans.depart(plans.fresh(), airport), airport), airport, way, way.transitions[0] ?? null))
  const leg = u.navigator.legs[0]
  direct(u, { identifier: leg.name, place: leg.place! }, { key: leg.key })
  u.fixes = [{ kind: 'point', identifier: 'HOME', name: 'HOME', region: '', place: destination(FIELD, 1, 5 * MILE) } as unknown as Unit['fixes'][number]]
  step(u, f, w, 0.25)
  return u
}

type Step = { side: 0 | 1; mode: Unit['controllers'][0]['mode']; pointing?: boolean; touches: string[] }
const front = (l: Layout) => top(l)
const live = (l: Layout): { name: string; w: Widget; listed: boolean }[] => {
  const f = front(l), on = (w: Widget) => !!(w.press || w.slide || w.move) && !w.off
  return [...f.widgets.filter(on).map((w) => ({ name: named(w), w, listed: false })), ...(f.list?.widgets ?? []).filter((w) => on(w) && w.x < f.list!.w - 6).map((w) => ({ name: `list ${named(w)}`, w, listed: true }))]
}
// hand touches the thing of this name with a finger, on the glass.
function hand(u: Unit, w: World, side: 0 | 1, name: string, k: Kit | null = null): void {
  const x = desk(u, w, k, side), l = layout(x), f = front(l), hit = live(l).find((n) => n.name === name) ?? bar(x, l).filter((b) => b.press && !b.off).map((b) => ({ name: named(b), w: b, listed: false })).find((n) => n.name === name)
  if (!hit) throw new Error(`"${name}" is not there to touch`)
  let px = hit.w.x + hit.w.w / 2, py = hit.w.y + hit.w.h / 2
  if (hit.listed) { const s = f.list!; x.c.scroll[s.name] = Math.max(0, Math.min(furthest(s), py - s.h / 2)); px = Math.min(px + s.x, s.x + s.w - 6); py += s.y - x.c.scroll[s.name] }
  down(u, w, k, side, px, py)
  up(u, w, k, side, px, py)
}
const digest = (u: Unit): string => { const seen = new WeakSet(); return JSON.stringify(u, (k, v) => { if (k === 'idle' || k === 'touch' || k === 'sights' || k === 'profile') return undefined; if (typeof v === 'function') return 'f'; if (v instanceof Set) return [...v]; if (v instanceof Map) return [...v.keys()]; if (v && typeof v === 'object') { if (seen.has(v)) return undefined; seen.add(v) } return v }) }

// keys that find things already as they would put them: the backspace with nothing typed, a mode or a microphone already chosen
const ALREADY = new Set(['STBY', 'MIC\n1', 'MON\n1', 'BKSP erase', 'All On', 'Restore All Defaults', 'Altitude Reporting', 'VFR', 'Up', 'Reset', 'Operate'])

describe('the touch controllers', () => {
  it('open every page by touch, each within the glass, and nothing lit is dead', async () => {
    const w = await world(), faults = new Set<string>(), visited = new Map<string, Step>(), queue: Step[] = []
    for (const [side, mode] of [[0, 'primary'], [0, 'map'], [0, 'radio'], [1, 'map']] as const) queue.push({ side, mode, touches: [] })
    queue.push({ side: 0, mode: 'map', pointing: true, touches: [] })
    let k = kit(make)
    const reach = (s: Step): Unit => {
      const u = away(w)
      k = kit(make)
      u.controllers[s.side].mode = s.mode
      if (s.pointing) { show(paper().c, u, w, k); work(u, w, k, s.side, 'lower_push', 1); show(paper().c, u, w, k) }
      for (const t of s.touches) hand(u, w, s.side, t, k)
      return u
    }
    const place = (u: Unit, side: 0 | 1) => { const c = u.controllers[side], p = c.pages[c.pages.length - 1]; return `${c.pages.length ? '' : `${c.mode} ${u.panes[u.selected].feature}`}${p?.name ?? ''}${p && c.tab[p.name] ? `/${c.tab[p.name]}` : ''}${p?.about && p.name !== 'confirm' ? `:${p.about}` : ''}${p?.name === 'seek' || p?.name === 'ask' ? p.ask?.title : ''}` }
    while (queue.length) {
      const s = queue.shift()!
      let u: Unit
      try { u = reach(s) } catch (e) { faults.add(`${s.touches.join(' > ')}: ${(e as Error).message}`); continue }
      const here = place(u, s.side)
      if (visited.has(here)) continue
      visited.set(here, s)
      const x = desk(u, w, k, s.side), l = layout(x), f = front(l), canvas = paper()
      try { draw(canvas.c, u, w, k, s.side) } catch (e) { faults.add(`${here} cannot be drawn: ${(e as Error).message}`) }
      if (canvas.depth()) faults.add(`${here} leaves the canvas ${canvas.depth()} deep`)
      if (canvas.words.some((t) => /undefined|NaN|null|\[object/.test(t.text))) faults.add(`${here} says ${canvas.words.find((t) => /undefined|NaN|null|\[object/.test(t.text))!.text}`)
      const wide = f.list ? f.list.w : 0
      for (const one of live(l)) {
        const b = one.w, over = one.listed ? b.x < -0.5 || b.x + b.w > wide + 0.5 : b.x < -0.5 || b.y < -0.5 || b.x + b.w > SCREEN + 0.5 || b.y + b.h > HIGH + 0.5
        // a list shown narrow beside a window of choices is cut at its edge, as the real one is
        if (over && !(one.listed && here.includes('options'))) faults.add(`${here}: ${one.name} runs off its place`)
      }
      const same = live(l), flat = same.filter((a) => a.w.kind !== 'pad')
      flat.forEach((a, i) => flat.slice(i + 1).forEach((b) => { if (a.listed === b.listed && a.w.x < b.w.x + b.w.w - 1 && b.w.x < a.w.x + a.w.w - 1 && a.w.y < b.w.y + b.w.h - 1 && b.w.y < a.w.y + a.w.h - 1) faults.add(`${here}: ${a.name} lies over ${b.name}`) }))
      const names = [...new Set([...same.filter((n) => n.w.press).map((n) => n.name), ...bar(x, l).filter((b) => b.press && !b.off).map(named)])]
      // the keypad's and the keyboard's own keys are tried by the tests of what they enter
      for (const name of here.startsWith('ask') || here.startsWith('seek') ? [] : names) {
        const v = reach(s), before = digest(v)
        try { hand(v, w, s.side, name, k) } catch (e) { faults.add(`${here}: ${name}: ${(e as Error).message}`); continue }
        if (digest(v) === before && !same.find((n) => n.name === name)?.w.chosen && !ALREADY.has(name.split(' ').slice(1, -2).join(' ').trim())) faults.add(`${here}: ${name} does nothing`)
        if (!visited.has(place(v, s.side))) queue.push({ ...s, touches: [...s.touches, name] })
      }
    }
    expect([...faults].slice(0, 40)).toEqual([])
    const opened = new Set([...visited.keys()].map((k) => k.split(/[:/]/)[0]))
    expect(Object.keys(SCREENS).filter((k) => ![...opened].some((o) => o === k || o.startsWith(k)))).toEqual([])
    expect(again(layout(desk(away(w), w, null, 0)), 'nothing')).toBeNull()
  }, 120000)
  const typed = (u: Unit, w: World, words: string) => { for (const l of words) expect(strike(u, w, null, 0, l)).toBe(true) }
  const pass = (u: Unit, w: World, seconds: number) => { for (let t = 0; t < seconds - 0.05; t += 0.1) step(u, u.flight, w, 0.1) }
  it('fly direct to a waypoint typed in, and refuse one that is not known', async () => {
    const w = await world(), u = away(w)
    u.away = null
    touch(u, w, 'direct')
    touch(u, w, u.controllers[0].pages[0].draft?.spot?.identifier ?? '_____')
    typed(u, w, 'QQQQQ')
    strike(u, w, null, 0, 'Enter')
    expect(u.controllers[0].entry?.refused).toBe(true)
    for (let i = 0; i < 5; i++) strike(u, w, null, 0, 'Backspace')
    typed(u, w, 'ekuzy')
    strike(u, w, null, 0, 'Enter')
    expect(see(u, w)).toContain('Activate EKUZY')
    touch(u, w, 'Activate EKUZY')
    expect(u.navigator.legs.find((l) => l.key === u.navigator.active)?.name).toBe('EKUZY')
    expect(u.controllers[0].pages).toEqual([])
  })
  it('set a minimum from the keypad', async () => {
    const w = await world(), u = away(w)
    u.controllers[0].mode = 'primary'
    touch(u, w, 'Minimums')
    for (const l of ['5', '0', '0', 'Enter']) touch(u, w, l)
    expect([u.minimums.kind, Math.round(u.minimums.altitude / FOOT), u.controllers[0].pages.length]).toEqual(['baro', 500, 0])
  })
  it('tune a radio by the knobs and by the keypad, and change it over by the key or a long push', async () => {
    const w = await world(), u = away(w), com = () => u.radio.tuned.com1, was = com().active
    u.controllers[0].mode = 'radio'
    u.radio.tuning = 'com1'
    com().standby = 121500000
    work(u, w, null, 0, 'upper', 1)
    work(u, w, null, 0, 'inner', 1)
    expect([Math.floor(com().standby / 1e6), com().standby % 1e6 > 500000]).toEqual([122, true])
    for (const l of ['1', '1', '8', '3', '2', '5', 'Enter']) touch(u, w, l)
    expect(com().standby).toBe(118325000)
    touch(u, w, 'XFER')
    expect(com()).toEqual({ active: 118325000, standby: was })
    work(u, w, null, 0, 'push', 1)
    pass(u, w, 1.5)
    work(u, w, null, 0, 'push', 0)
    expect(com()).toEqual({ active: was, standby: 118325000 })
    work(u, w, null, 0, 'push', 1)
    work(u, w, null, 0, 'push', 0) // a short one goes to the other radio
    expect(u.radio.tuning).toBe('com2')
  })
  it('put the four-figure code in by the knobs, none of its figures over 7', async () => {
    const w = await world(), u = away(w)
    u.controllers[0].mode = 'radio'
    touch(u, w, '1200')
    work(u, w, null, 0, 'inner', -2) // 1 to 0 to 7
    work(u, w, null, 0, 'upper', 1)
    work(u, w, null, 0, 'inner', 5)
    work(u, w, null, 0, 'push', 1)
    work(u, w, null, 0, 'push', 0)
    expect(u.radio.code).toBe('7700')
  })
  it('go to their modes by the softkeys, and the map\'s range follows the lower knob', async () => {
    const w = await world(), u = away(w)
    work(u, w, null, 0, 'softkey_1', 1)
    expect(u.controllers[0].mode).toBe('primary')
    work(u, w, null, 0, 'softkey_2', 1)
    expect(u.controllers[0].mode).toBe('map')
    const p = u.panes[u.selected].chart, was = p.range
    work(u, w, null, 0, 'lower', 1)
    expect(p.range).toBeGreaterThan(was)
    work(u, w, null, 0, 'lower', -1)
    expect(p.range).toBe(was)
  })
  it('scroll a list under a finger without pressing what it touched first', async () => {
    const w = await world(), u = away(w)
    touch(u, w, 'Flight Plan')
    const x = desk(u, w, null, 0), list = top(layout(x)).list!, at = { x: list.x + 60, y: list.y + 200 }, pages = u.controllers[0].pages.length
    expect(furthest(list)).toBeGreaterThan(100)
    down(u, w, null, 0, at.x, at.y)
    for (let i = 1; i <= 10; i++) move(u, w, null, 0, at.x, at.y - i * 10)
    up(u, w, null, 0, at.x, at.y - 100)
    expect([u.controllers[0].scroll[list.name], u.controllers[0].pages.length]).toEqual([100, pages])
    down(u, w, null, 0, at.x, at.y)
    move(u, w, null, 0, at.x, at.y + 400) // no further than its beginning
    up(u, w, null, 0, at.x, at.y + 400)
    expect(u.controllers[0].scroll[list.name]).toBe(0)
  })
  it('are not touched while the glass is cleaned, until a knob is turned', async () => {
    const w = await world(), u = away(w)
    u.controllers[0].pages = [{ name: 'cleaning' }]
    touch(u, w, 'Start')
    down(u, w, null, 0, 300, 100)
    expect(u.controllers[0].touch).toBeNull()
    work(u, w, null, 0, 'lower', 1)
    expect(u.controllers[0].cleaning).toBe(false)
  })
  it('leave the left one the standby instruments in display backup, and the right one the rest', async () => {
    const w = await world(), u = away(w)
    u.backup = true
    work(u, w, null, 0, 'lower', 3)
    expect(u.sensed / 3386.389).toBeCloseTo(29.92 + 0.03, 1)
    work(u, w, null, 0, 'lower_push', 1)
    expect(u.sensed).toBe(101325)
    down(u, w, null, 0, 300, 100)
    expect(u.controllers[0].touch).toBeNull()
    down(u, w, null, 1, 300, 100)
    expect(u.controllers[1].touch).not.toBeNull()
  })
})
