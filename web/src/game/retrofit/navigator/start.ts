// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What comes up as the unit is switched on (2-2 to 2-8): the splash page while it looks
// for new databases, what is installed, the fuel aboard, and the instrument panel's
// self-test, with the values the other instruments should be showing. Each waits for
// Continue; the first goes on by itself.

import { box, D, INK, line, shape, write } from '../paint'
import { key, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { caution } from './demo'
import { grid, heading, HIGH, item, label, PAGE, plain, setting, type Sheet, well, WIDE } from './frame'
import { digits, number } from './keypad'
import { place } from './places'
import { ask, type Desk, go, top } from './state'
import { day, sortable } from './words'

export const CHECKING = 8 // s the splash page stands by itself (a guess)
export const VERSION = '21.11' // the software the guide describes, as its cover lists it
export function advance(d: Desk): void {
  const { u } = d
  u.stage = u.stage === 'splash' ? 'databases' : u.stage === 'databases' ? 'panel' : u.stage === 'fuel' ? 'databases' : 'on'
  if (u.stage !== 'on') return
  const first = place(u.settings.start)
  go(d, first?.page ?? 'home', { ...first?.about }, first?.tab)
}
const proceed = (d: Desk): Widget => key(WIDE / 2 - 120, 400, 240, 76, 'Continue', () => advance(d), { size: 28 })

// Base is one of the databases held: its name, its cycle, and the day it runs out.
export interface Base { name: string; cycle: string; ends: string; state: 'good' | 'old' | 'none' }
const known = (text: string): string => text || '--------'
export function bases(d: Desk): Base[] {
  const source = d.w.database?.source, old = !!source?.expires && source.expires < sortable(day(d.s.flight.time))
  return [
    { name: 'Navigation', cycle: source ? known(source.effective) : 'Not Available', ends: known(source?.expires ?? ''), state: !source ? 'none' : old ? 'old' : 'good' },
    { name: 'Terrain', cycle: d.w.relief ? 'Installed' : 'Not Available', ends: 'None', state: d.w.relief ? 'good' : 'none' }, { name: 'Obstacles', cycle: source ? known(source.effective) : 'Not Available', ends: known(source?.expires ?? ''), state: !source ? 'none' : old ? 'old' : 'good' },
    { name: 'Basemap', cycle: d.w.relief ? 'Installed' : 'Not Available', ends: 'None', state: d.w.relief ? 'good' : 'none' }, { name: 'SafeTaxi', cycle: 'Not Available', ends: '--------', state: 'none' },
  ]
}
export const shelfmarks = (d: Desk, x: number, y: number, w: number, high = 44): Widget[] => bases(d).flatMap((b, i) => [
  words(x, y + i * high, b.name, 23), words(x + w * 0.34, y + i * high, b.cycle, 21, { ink: b.state === 'old' ? INK.yellow : b.state === 'none' ? INK.grey : INK.white }), words(x + w, y + i * high, `Expires ${b.ends}`, 21, { align: 'right', ink: b.state === 'old' ? INK.yellow : b.state === 'none' ? INK.grey : INK.white }),
])
function splash(d: Desk): Sheet {
  const whole = (d.s.time - d.u.powered) / CHECKING
  return {
    ground: 'black', widgets: [zone(0, 0, WIDE, HIGH, { paint: (c) => {
      plain(c, 0, 0, WIDE, HIGH)
      write(c, 'GARMIN', WIDE / 2, 130, 84, INK.white, 'center', 700)
      shape(c, [[WIDE / 2 + 158, 72], [WIDE / 2 + 178, 100], [WIDE / 2 + 138, 100]], '#2f9bff')
      write(c, 'GTN 650Xi', WIDE / 2, 216, 40, INK.white, 'center')
      write(c, `System Software Version ${VERSION}`, WIDE / 2, 262, 23, INK.grey, 'center')
      write(c, 'Checking for Databases...', WIDE / 2, 320, 27, INK.white, 'center')
      box(c, WIDE / 2 - 200, 348, 400, 14, 4, '#11161b', INK.edge, 1.4)
      if (whole > 0) box(c, WIDE / 2 - 198, 350, 396 * Math.min(1, whole), 10, 3, '#1fa9d0')
    } }), proceed(d)],
  }
}
function databases(d: Desk): Sheet {
  const old = bases(d).some((b) => b.state !== 'good' && b.name !== 'SafeTaxi')
  return {
    ground: 'black', widgets: [
      zone(0, 0, WIDE, HIGH, { paint: (c) => { plain(c, 0, 0, WIDE, HIGH); heading(c, 'Databases', undefined, 0, WIDE, 28) } }), well(60, 56, WIDE - 120, 316), words(84, 88, `GTN 650Xi  Main Software ${VERSION}`, 22, { ink: INK.grey }), ...shelfmarks(d, 84, 142, WIDE - 168),
      ...(old ? [key(60, 400, 240, 76, 'Fuel Setup', () => { d.u.stage = 'fuel' }, { size: 26 })] : []), proceed(d),
    ],
  }
}

// ---- the fuel ----

export const tank = (d: Desk): number => d.s.profile.fuel.capacity
export const weighed = (d: Desk): { unit: string; mass: (n: number) => number; shown: (mass: number) => number } => { // the pilot's unit of fuel
  const set = d.u.settings.units, density = d.s.profile.fuel.density, one = units.fuel(1000, density, set), per = Number(one.text) / 1000
  return { unit: one.unit, mass: (n) => n / per, shown: (mass) => mass * per }
}
export function fuel(d: Desk): Sheet {
  const { u, s } = d, p = top(u), scale = weighed(d), density = s.profile.fuel.density, set = u.settings.units, shut = (): void => { p.ask = '' }, amount = (mass: number) => units.fuel(mass, density, set)
  const enter = (title: string, most: number, done: (mass: number) => void, keys: { words: string; press: () => void }[] = []): Sheet => ({ ...number(d, { title, unit: scale.unit, places: 1, most: 5, top: scale.shown(most), done: (n) => done(scale.mass(n)), shut, keys }), back: shut })
  if (p.ask === 'aboard') return enter('Fuel on Board', tank(d), (m) => { u.fuel.mass = m; u.fuel.sensors = false }, [{ words: 'Full', press: () => { shut(); u.fuel.mass = u.preset.full; u.fuel.sensors = false } }, { words: 'Tabs', press: () => { shut(); u.fuel.mass = u.preset.tabs; u.fuel.sensors = false } }])
  if (p.ask === 'flow') return enter('Fuel Flow', tank(d) * 2, (m) => { u.fuel.flow = m / 3600; u.fuel.sensors = false })
  if (p.ask === 'full') return enter('Fuel Full Capacity', tank(d), (m) => { u.preset.full = m; u.preset.tabs = Math.min(u.preset.tabs, m) })
  if (p.ask === 'tabs') return enter('Fuel Tab Capacity', u.preset.full, (m) => { u.preset.tabs = m })
  if (p.ask === 'empty') return enter('Zero Fuel Weight', s.profile.weight.most, (m) => { u.fuel.empty = m })
  const flow = amount(u.fuel.sensors ? s.flight.fuel.flow * 3600 : u.fuel.flow * 3600), put = (what: string, value: number) => () => ask(d, what, digits(scale.shown(value), 1))
  return {
    title: 'Fuel Setup', sign: 'pump', widgets: [
      setting(PAGE.x + 60, 70, 330, 90, 'Fuel on Board', amount(aboard(d)), put('aboard', aboard(d))), setting(PAGE.x + 424, 70, 330, 90, 'Fuel Flow', { ...flow, unit: `${flow.unit}/H` }, put('flow', u.fuel.flow * 3600)),
      setting(PAGE.x + 60, 176, 330, 90, 'Fuel Full Capacity', amount(u.preset.full), put('full', u.preset.full)), setting(PAGE.x + 424, 176, 330, 90, 'Fuel Tab Capacity', amount(u.preset.tabs), put('tabs', u.preset.tabs)),
      ...grid([item('Full', () => { u.fuel.mass = u.preset.full; u.fuel.sensors = false }), item('Tabs', () => { u.fuel.mass = u.preset.tabs; u.fuel.sensors = false }), item('Use Sensor Data', () => { u.fuel.sensors = !u.fuel.sensors }, { lamp: u.fuel.sensors })], PAGE.x + 60, 282, 694, 3, 84, 14),
      setting(PAGE.x + 60, 382, 694, 84, 'Zero Fuel Weight', units.fuel(u.fuel.empty, density, { ...set, fuel: set.fuel === 'pounds' ? 'pounds' : 'kilograms' }), put('empty', u.fuel.empty)),
    ],
    back: u.stage === 'fuel' ? () => { u.stage = 'databases' } : undefined,
  }
}
// aboard is the fuel the planning goes by: the aircraft's own gauge, or what the pilot has set less what has been burnt since.
export const aboard = (d: Desk): number => (d.u.fuel.sensors ? d.s.flight.fuel.mass : d.u.fuel.mass)

// ---- the self-test ----

function panel(d: Desk): Sheet { // the values the panel is driven to, by which each instrument is checked (2-8)
  const set = d.u.settings.units, rows = [['Course Deviation', 'Half Left'], ['TO/FROM Flag', 'TO'], ['Vertical Deviation', 'Half Up'], ['Bearing', `${units.angle(135 * D, 0, { ...set, angle: 'magnetic' }).text}°`], ['Distance', '10.0 NM'], ['ETE', '4 MIN'], ['Desired Track', '150°'], ['Ground Speed', '150 KT'], ['Selected OBS', '315°'], ['Annunciators', 'All On'], ['HTAWS', 'Not Available'], ['GPS', 'Valid']]
  return {
    ground: 'black', widgets: [
      zone(0, 0, WIDE, HIGH, { paint: (c) => { plain(c, 0, 0, WIDE, HIGH); heading(c, 'Instrument Panel Self-Test', undefined, 0, WIDE, 28); line(c, [[WIDE / 2, 80], [WIDE / 2, 370]], INK.edge, 1.4) } }),
      ...rows.flatMap(([name, value], i) => label(90 + Math.floor(i / 6) * 530, 86 + (i % 6) * 50, name, value, 270, 25)), key(60, 400, 240, 76, 'Fuel Setup', () => { d.u.stage = 'fuel' }, { size: 26 }), proceed(d),
    ],
  }
}
export function start(d: Desk): Sheet {
  switch (d.u.stage) {
    case 'demo': return caution(() => { d.u.stage = 'splash'; d.u.powered = d.s.time })
    case 'splash': return splash(d)
    case 'databases': return databases(d)
    case 'fuel': return fuel(d)
    default: return panel(d)
  }
}
